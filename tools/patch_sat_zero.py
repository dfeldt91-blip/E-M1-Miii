#!/usr/bin/env python3
"""Make Picture Mode Saturation -2 = zero saturation (E-M1 Mark III 1.6).

  python3 tools/patch_sat_zero.py IN.BIN OUT.BIN [--version 0x16A0]

Stock: the per-mode Saturation setting (job +1798, signed -2..+2) selects a
saturation parameter pair from table 0x6053ca9c (11 entries, 2 x u16 each,
values 141..422, 282 = neutral for base 0) via 0x603de2a2..0x603de30c:
  index = base[mode_class] + saturation + 5, clamped 0..10  (base table 0x6051b2de)
So -2 gives a low-but-not-zero value (226 for base 0). This patch makes -2
return (0,0) = zero saturation, leaving -1/0/+1/+2 stock.

Hook: 0x603de2d3 (normal path) reads saturation; if it is -2, return 0,0.

Camera test: set Picture Mode Saturation to -2 and shoot a colourful scene;
it should render desaturated/mono-like compared to -1. Confirm -1/0/+1/+2
still differ as before.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
SITE = 0x603de2d3
SITE_STOCK = bytes.fromhex("14fa440607")          # extbu d0 ; movbu (1798,a0),d1
BACK = 0x603de2d8                                  # after the two replaced instructions
RET_ZERO = 0x603de304                              # stores d3/d1 to out ptrs, RETF
STUB = 0x600d6ac0                                  # free 0xff padding (after sharp_off stub at 0x600d6a40)

SRC = """extbu d0
movbu (1798,a0),d1
mov d1,d3
extb d3
add 2,d3
cmp 0,d3
bne normal
clr d3
clr d1
jmp ret_zero
normal:
jmp back"""


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch(main):
    import patch_aspect
    m = bytearray(main)
    o = lambda a: a - BASE  # noqa: E731
    check(bytes(m[o(SITE):o(SITE) + 5]) == SITE_STOCK, "saturation read at %#x differs" % SITE)
    stub = patch_aspect.assemble_syms(SRC, STUB, {"back": BACK, "ret_zero": RET_ZERO})
    check(len(stub) <= 0x40 and m[o(STUB):o(STUB) + len(stub)] == b"\xff" * len(stub), "stub space not free")
    jmp = patch_aspect.assemble_syms("jmp stub", SITE, {"stub": STUB})
    check(len(jmp) == 5, "jump is not 5 bytes")
    m[o(STUB):o(STUB) + len(stub)] = stub
    m[o(SITE):o(SITE) + 5] = jmp
    print("  saturation -2 -> zero (stub %d B at %#x, hook %#x)" % (len(stub), STUB, SITE))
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
    sys.exit(main(sys.argv[1:]))
