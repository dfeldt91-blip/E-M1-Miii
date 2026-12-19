#!/usr/bin/env python3
"""Live-view refresh of ART Gradation (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_gradation_lv.py IN.BIN OUT.BIN [--stub ADDR] [--version 0x1715]

Why: with an ART filter active, changing Gradation updates the photo but not
live view (owner camera test). The still path builds a fresh image job per
shot and reads the Gradation property `0x8eb9/0` into the job; the live-view
job (built at LV start / filter change, run by the MVR_IMG tasks on CPU2) is
not rebuilt when the setting changes, so its `job+1797` byte stays stale.

What: the tone-curve selector `0x603df05c` is shared by every image path and
reads only `job+1797` at `0x603df14e`. This patch replaces the selector's
prologue (`0x603df05c`, 8 bytes) with a jump to a stub that, for ART filter
keys only (picture-mode code `0x64-0x6d`, `0x77-0x7c` at `job+10`),
re-reads the Gradation property `0x8eb9/0` (getter `0x6005fa9c`) and writes
it back to `job+1797` before the stock selector continues. Every path that
applies tone per frame - including live view - then follows the current
setting even when its job was built earlier. Non-ART keys take the stock
prologue unchanged and never call the getter.

Background: docs/ART_GRADATION_LIVEVIEW.md.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
SITE = 0x603df05c
SITE_STOCK = bytes.fromhex("47048f08f153f1ed")     # mov a1,(4,sp); mov 8,d3; add a0,d3; mov d3,a1
BACK = 0x603df064
GETTER = 0x6005fa9c
GETTER_STOCK = bytes.fromhex("8782b000c9")          # mov d1,d3; mov d0,d2; cmp 0,a0; beq
TONEREAD = 0x603df14e
TONEREAD_STOCK = bytes.fromhex("fa40050710")        # movbu (1797,a0),d0; extb d0
STUB = 0x600d9000
FREE_LO = 0x600d24f0                                 # usable padding (docs/FINDINGS.md)
FREE_END = 0x600e0000                                # 0x600e0800+ is boot RAM
# Areas that other Gradation patches own for their stubs: a redirected
# Gradation read (0x603df14e) is accepted when its target falls in one of them.
OWNED_STUB_AREAS = [
    (FREE_LO, FREE_END),        # main-block padding: art_gradation, frame switch, this patch
    (0x612ec000, 0x612f1000),    # blob-B tail: per-filter storage (tools/patch_art_gradation_per_filter.py)
]

# For ART keys: read the live Gradation property and store it into job+1797.
# Otherwise redo the stock prologue and continue. The getter is an ordinary
# callee (d0/d1/a0/a1 caller-saved); a0 (job) and a1 (caller's a1) are kept on
# our frame across it.
STUB_SRC = """movbu (10,a0),d0
cmp 0x64,d0
blt 1f
cmp 0x6e,d0
blt 2f
cmp 0x77,d0
blt 1f
cmp 0x7d,d0
bge 1f
2:
add -8,sp
mov a0,(4,sp)
mov a1,(0,sp)
clr d0
mov 0x8eb9,d0
mov 0,a0
clr d1
call getter, [d2,d3], 12
mov (4,sp),a0
mov (0,sp),a1
add 8,sp
movbu d0,(1797,a0)
1:
mov a1,(4,sp)
mov 8,d3
add a0,d3
mov d3,a1
jmp 0x10000
"""


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def build_stub(at):
    """Assemble the stub; the final jmp is filled in by hand.

    GNU as encodes a constant jmp operand as the displacement itself, while the
    MN103 CPU computes the target from the instruction's own address, so the
    displacement is BACK - jmp_address.
    """
    import patch_aspect
    code = patch_aspect.assemble_syms(STUB_SRC, at, {"getter": GETTER})
    check(len(code) >= 5 and code[-5] == 0xDC, "stub does not end in jmp d32")
    disp = BACK - (at + len(code) - 5)
    check(-(1 << 31) <= disp < (1 << 31), "jmp displacement out of range")
    return code[:-4] + struct.pack("<i", disp)


def patch(main):
    m = bytearray(main)
    o = lambda a: a - BASE  # noqa: E731
    check(bytes(m[o(SITE):o(SITE) + len(SITE_STOCK)]) == SITE_STOCK,
          "selector prologue at %#x differs" % SITE)
    check(bytes(m[o(GETTER):o(GETTER) + len(GETTER_STOCK)]) == GETTER_STOCK,
          "property getter at %#x differs" % GETTER)
    # The Gradation read is the other patch family's hook site (art_gradation,
    # per-filter storage): accept stock or a jump into one of their stub areas
    # so this patch composes with them.
    tone = bytes(m[o(TONEREAD):o(TONEREAD) + 5])
    if tone == TONEREAD_STOCK:
        pass
    elif tone[0] in (0xCC, 0xDC):
        disp = struct.unpack_from("<h" if tone[0] == 0xCC else "<i", tone, 1)[0]
        tgt = TONEREAD + disp
        check(any(lo <= tgt < hi for lo, hi in OWNED_STUB_AREAS),
              "Gradation read at %#x jumps to %#x, outside the known stub areas" % (TONEREAD, tgt))
    else:
        check(False, "Gradation read at %#x is neither stock nor a jump" % TONEREAD)
    code = build_stub(STUB)
    check(set(m[o(STUB):o(STUB) + len(code)]) == {0xFF}, "stub area %#x is not free" % STUB)
    check(STUB + len(code) <= FREE_END, "stub does not fit")
    m[o(STUB):o(STUB) + len(code)] = code
    disp = STUB - SITE           # see build_stub: the CPU adds the instruction address
    jmp = b"\xdc" + struct.pack("<i", disp)
    m[o(SITE):o(SITE) + 5] = jmp
    m[o(SITE) + 5:o(SITE) + len(SITE_STOCK)] = b"\xcb" * (len(SITE_STOCK) - 5)
    print("  selector %#x -> jmp %#x; stub %#x (%d bytes)" % (SITE, STUB, STUB, len(code)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch(blocks[0]["plain"])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                 struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    # --stub ADDR relocates the stub (must be 0xff padding in block 0)
    if "--stub" in sys.argv:
        STUB = int(sys.argv[sys.argv.index("--stub") + 1], 0)
        del sys.argv[sys.argv.index("--stub"):sys.argv.index("--stub") + 2]
    sys.exit(main(sys.argv[1:]))
