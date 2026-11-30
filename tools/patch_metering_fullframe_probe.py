#!/usr/bin/env python3
"""DIAGNOSTIC: force the real metering geometry buffer to the full-frame row.

  python3 tools/patch_metering_fullframe_probe.py IN.BIN OUT.BIN [--version 0x1f02]

This is deliberately NOT Spot Highlight-only. It patches the geometry selector
itself so every call to 0x6042c600 enters the static category-5 path:

  6042c61a  8a 04  MOV 4,d2   ->  8a 05  MOV 5,d2
  6042c61e  c8 5d  BEQ 0x6042c67b -> ca 5d  BRA 0x6042c67b

With d2=5, 0x6042c67f stores category 5, 0x6042c680 does not take the special
dynamic category-4 branch, and 0x6042c75a copies 16 bytes from
0x6054b4c8 + 5*16 = 0x6054b518:

  hs=0x006c  vs=0x0032  hw=0x1458  vw=0x0f48  (5208x3912)

This changes sampled exposure geometry, not the visual spot circle or AEL mark.
It affects ALL metering paths that pass through 0x6042c600 and disables the
per-type category dispatch, so it is a proof/diagnostic build, not a final mod.

Camera result expected if this path is active: metering behavior should differ
from stock in every mode. If it still behaves exactly like stock, the active
live-view metering path does not consume this geometry buffer.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
STOCK_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"

FORCE_CAT = 0x6042c61a         # MOV 4,d2
SKIP_TYPE = 0x6042c61e         # BEQ 0x6042c67b
CAT5_ROW = 0x6054b518          # full-frame hs/vs/hw/vw
CAT_TABLE = 0x6054bb64
CAT5_HANDLER = 0x6042cf07


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(addr):
    return addr - BASE


def patch_main(main):
    m = bytearray(main)

    check(bytes(m[off(FORCE_CAT):off(FORCE_CAT) + 2]) == b"\x8a\x04",
          "0x6042c61a is not MOV 4,d2")
    check(bytes(m[off(SKIP_TYPE):off(SKIP_TYPE) + 2]) == b"\xc8\x5d",
          "0x6042c61e is not BEQ 0x6042c67b")
    check(struct.unpack_from("<4H", m, off(CAT5_ROW)) == (0x006c, 0x0032, 0x1458, 0x0f48),
          "category-5 geometry is not the full-frame row")
    check(struct.unpack_from("<I", m, off(CAT_TABLE + 4 * 5))[0] == CAT5_HANDLER,
          "category-5 adjustment handler differs")

    m[off(FORCE_CAT) + 1] = 0x05   # MOV 4,d2 -> MOV 5,d2
    m[off(SKIP_TYPE)] = 0xca       # BEQ -> BRA, same target

    diffs = [i + BASE for i, (a, b) in enumerate(zip(main, m)) if a != b]
    check(diffs == [FORCE_CAT + 1, SKIP_TYPE],
          "expected exactly two changed bytes at %#x and %#x" % (FORCE_CAT + 1, SKIP_TYPE))
    print("  instruction %#x, byte %#x: %02x -> %02x (MOV 4,d2 -> MOV 5,d2)" %
          (FORCE_CAT, FORCE_CAT + 1, main[off(FORCE_CAT + 1)], m[off(FORCE_CAT + 1)]))
    print("  %#x: %02x -> %02x (BEQ -> BRA 0x6042c67b)" %
          (SKIP_TYPE, main[off(SKIP_TYPE)], m[off(SKIP_TYPE)]))
    print("  all 0x6042c600 calls now copy full-frame row %#x" % CAT5_ROW)
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == STOCK_SHA256,
          "input is not the official E-M1 Mark III 1.6 firmware")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    plains[0] = patch_main(plains[0])

    ver = None
    if "--version" in argv:
        i = argv.index("--version")
        check(i + 1 < len(argv), "--version needs a value")
        ver = int(argv[i + 1], 0)

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))

    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" %
          (dst, hashlib.sha256(out).hexdigest(),
           struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
