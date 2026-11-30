#!/usr/bin/env python3
"""patch_ifinish_full_mono_v7.py - i-Finish -> Monochrome II, variant-key route.

  python3 tools/patch_ifinish_full_mono_v7.py IN.BIN OUT.BIN \
      [--version 0x2200] [--report]

E-M1 Mark III 1.6 only. Builds on v6 (parameter descriptor + five live GUI IDs)
and additionally changes the two duplicate snapshot/job key conversions so GUI
value 7 maps to variant 0 instead of Art variant 2:

  0x60e71bd9: 80 02 -> 80 00
  0x60e72843: 80 02 -> 80 00

This is a two-byte immediate edit inside two existing instructions, not code
injection. No new code, hook, chain or dispatch table is added.

v6 camera result: the Monotone option lists appeared but the values had no
effect, Contrast stayed -1, and Gradation/colour filters did nothing. Static
trace explains this as GUI 7 storing settings under Art variant 2 while the
patched Monotone pipeline reads variant 0. v7 tests making both use variant 0.

No EXIF patch. Restore official 1.6 before any camera test; the user flashes.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_ifinish_full_mono_v3 as v3  # noqa: E402
import patch_ifinish_full_mono_v4 as v4  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B_OFF, BLOB_END, off, off_b, check, patch_validator, patch_lang,
)
from patch_ifinish_full_mono_v5 import patch_gui_ids  # noqa: E402

# Full, unique context: MOV (64,a0),d0; CMP 7,d0; BNE +6; MOV 2,d0; BRA +3.
VARIANT_CTX = bytes.fromhex("f80040a007c9068002")
VARIANT_SITES = (0x60e71bd2, 0x60e7283c)
IMMEDIATE_OFF = 8  # offset of the 0x02 operand inside VARIANT_CTX


def patch_variant_key(gui):
    found = []
    start = 0
    while True:
        i = bytes(gui).find(VARIANT_CTX, start)
        if i < 0:
            break
        found.append(i + 0x60c6c000)
        start = i + 1

    check(found == list(VARIANT_SITES),
          "variant-key contexts differ from stock: %r" % [hex(x) for x in found])

    for site in VARIANT_SITES:
        o = off_b(site)
        check(bytes(gui[o:o + len(VARIANT_CTX)]) == VARIANT_CTX,
              "variant-key context at %#x differs" % site)
        imm = o + IMMEDIATE_OFF
        check(gui[imm] == 0x02,
              "variant key at %#x is not 2: %#x" % (site + IMMEDIATE_OFF, gui[imm]))
        gui[imm] = 0x00
        check(bytes(gui[o:o + len(VARIANT_CTX)])
              == VARIANT_CTX[:-1] + b"\x00",
              "variant key at %#x did not round-trip" % site)
        print("  variant %#x: MOV 2,d0 -> MOV 0,d0" % (site + IMMEDIATE_OFF))
    return gui


def patch_blob_b_v7(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress",
          "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    v3.patch_scp_descriptors(gui)
    v3.patch_menus(gui)
    v4.patch_param_descriptor(gui)
    patch_gui_ids(gui)
    patch_variant_key(gui)

    c = olycompress.pack(bytes(gui))
    check(len(c) <= off(BLOB_END) - (BLOB_B_OFF + 32),
          "recompressed blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    main = bytearray(main)
    main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        main[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", main, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(bytes(main), BLOB_B_OFF) == bytes(gui),
          "recompressed blob B does not decode")
    print("  blob B %#x -> %#x" % (csz, len(c)))
    return bytes(main)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390
          and b0["info"]["flags"] == 0x100,
          "first block is not the E-M1 III main code block")

    ver = 0x2200
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2200")

    new_main = patch_blob_b_v7(patch_validator(b0["plain"]))
    new_b1 = patch_lang(blocks[1]["plain"])

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            check(struct.unpack_from("<H", head, 16)[0]
                  == struct.unpack_from("<H", tail, 16)[0],
                  "main block head/tail versions differ")
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        plain = new_main if i == 0 else (new_b1 if i == 1 else b["plain"])
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"]) for b in again)
    check(rebuilt == out, "output round trip failed")

    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s  version %#x"
          % (dst, hashlib.sha256(out).hexdigest(), ver))
    if "--report" in argv:
        diff = [i for i in range(len(fw)) if fw[i] != out[i]]
        print("  file bytes changed: %d" % len(diff))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
