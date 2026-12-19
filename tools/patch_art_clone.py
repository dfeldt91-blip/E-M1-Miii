#!/usr/bin/env python3
"""Make every ART filter run the Pale & Light Color I profile (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_clone.py IN.BIN OUT.BIN [--version 0x1715]

The image job constructor 0x603807d0 copies a 32-byte source struct into the
job and recomposes the ART key `01 VV MM 00` into `job+0x2c2c`.  Every later
stage (chain dispatch, tone hash, colour/matrix/coefficient/register switches)
keys on that identity.  This patch hooks the copy (0x6038090c) and, for ART
codes 0x64..0x7c only, rewrites the copied identity to Pale & Light Color I:

    source +8  = 0x01
    source +9  = 0x01     (variant I)
    source +10 = 0x66     (Pale & Light Color)
    source +21 = 0x01     (the variant byte the chain reads at job+25)
    job+8      = 0x00660101

The original key word is saved at ORIG (default 0x600dfe00) for later
per-filter work.  Non-ART jobs are untouched.  Nothing else of the source
struct (drive, quality, flags, ...) is changed.

The stub lives in main-block padding at STUB (default 0x600df000), which the
ART Gradation patch leaves free.  Stock only unless --no-stock-check is given;
every stock byte is checked, all block checksums are rebuilt.  Nothing is
flashed.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modcore   # noqa: E402
import olyfw     # noqa: E402
import patch_aspect  # noqa: E402

BASE = 0x60021020
SITE = 0x6038090c
SITE_STOCK = bytes.fromhex("f046f84201")   # movbu (a2),d1 ; movbu (1,a2),d0
BACK = 0x60380914
STUB = 0x600df000
ORIG = 0x600dfe00
STUB_END = 0x600e0000

# Picture Mode validator (setting 0x6f).
VALIDATOR_REC = 0x604da7bc
VALIDATOR_MAIN = 0x604bc4f4
VALIDATOR_ALT = 0x604ae834
VALIDATOR_COUNT = 26
VALIDATOR_ELEM = 0x40
VALIDATOR_STOCK = bytes.fromhex("6f008000f4c44b6034e84a6080064000")
ART_GUIS = {0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f,
            0x10, 0x11, 0x12, 0x13, 0x1a, 0x1b, 0x3c, 0x3f}
CLONE_GUI = 0x0a
CLONE_CODE = 0x66

STUB_SRC = """
movbu (a2),d1
cmp 1,d1
bne 1f
movbu (2,a2),d0
cmp 0x64,d0
blt 1f
cmp 0x7d,d0
bge 1f
mov (a2),d0
mov d0,(ORIG)
mov 0x00660101,d0
mov d0,(4,a3)
mov 1,d0
movbu d0,(a2)
movbu d0,(1,a2)
mov 0x66,d0
movbu d0,(2,a2)
mov 1,d0
movbu d0,(21,a3)
1:
movbu (a2),d1
movbu (1,a2),d0
movhu (2,a2),d3
jmp BACK
"""


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch(main, version=None, alias=False):
    img = bytearray(modcore.runtime_image(main))
    o = lambda a: a - BASE  # noqa: E731
    if alias:
        check(bytes(img[o(VALIDATOR_REC):o(VALIDATOR_REC) + len(VALIDATOR_STOCK)]) == VALIDATOR_STOCK,
              "the 0x6f validator record differs")
        changed = 0
        for i in range(VALIDATOR_COUNT):
            alt = struct.unpack_from("<I", img, o(VALIDATOR_ALT) + 4 * i)[0]
            if alt in ART_GUIS:
                struct.pack_into("<I", img, o(VALIDATOR_MAIN) + VALIDATOR_ELEM * i, CLONE_CODE)
                struct.pack_into("<I", img, o(VALIDATOR_ALT) + 4 * i, CLONE_GUI)
                changed += 1
        check(changed == 16, "aliased %d ART validator entries, expected 16" % changed)
        print("  aliased %d ART picture modes to GUI %#x (code %#x)" %
              (changed, CLONE_GUI, CLONE_CODE))
        return modcore.rebuild_main(main, img)
    check(bytes(img[o(SITE):o(SITE) + len(SITE_STOCK)]) == SITE_STOCK,
          "identity copy at %#x differs" % SITE)
    check(bytes(img[o(STUB):o(STUB) + 0x200]) == b"\xff" * 0x200,
          "stub area %#x is not free" % STUB)
    check(bytes(img[o(ORIG):o(ORIG) + 4]) == b"\xff" * 4, "ORIG cell %#x is not free" % ORIG)
    code = patch_aspect.assemble_syms(STUB_SRC, STUB,
                                      {"ORIG": ORIG, "BACK": BACK})
    check(STUB + len(code) < ORIG and ORIG + 4 <= STUB_END, "stub overlaps the ORIG cell")
    img[o(STUB):o(STUB) + len(code)] = code
    jmp = patch_aspect.assemble_syms("jmp STUB", SITE, {"STUB": STUB})
    check(len(jmp) == 5, "jump is not 5 bytes")
    img[o(SITE):o(SITE) + 5] = jmp
    print("  clone stub %#x (%d bytes), hook %#x, original key at %#x" %
          (STUB, len(code), SITE, ORIG))
    return modcore.rebuild_main(main, img)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    no_stock = "--no-stock-check" in argv
    alias = "--alias" in argv
    version = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    fw = open(src, "rb").read()
    if not no_stock:
        check(len(fw) == modcore.STOCK_SIZE, "not the official 1.6 file size")
        check(hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256, "not the official 1.6 file")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    main_block = patch(blocks[0]["plain"], alias=alias)
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and version is not None:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tail, 16, version)
        out += olyfw.build_block(bytes(head), main_block if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    open(dst, "wb").write(out)
    again = olyfw.unpack_blocks(out)
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
