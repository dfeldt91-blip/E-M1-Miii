#!/usr/bin/env python3
"""Use 16 frames instead of 8 for tripod High Res Shot (EXPERIMENTAL).
  python3 tools/patch_hires_frames.py IN.BIN OUT.BIN [--version 0x1623]

The High Res take payload handler 0x602b8052 sets the frame count:
  0x602b809d  if 0x6211078c (High Res) == 1:
  0x602b80ad    MOV 8,d1  ; 0x62111208 = 8     (tripod)
  0x602b80b5    if 0x6211078d (handheld) != 0:
  0x602b80b8      MOV 16,d0 ; 0x62111208 = 16  (handheld, unchanged)

The frame loop 0x602bd87c (and its twin 0x602bea47) stops when the counter
0x621107a6 reaches 0x62111208, and the pixel-shift ring is 16 slots
(0x602bd8cd: 0x621107a8 = 16 - counter). So tripod can use all 16 slots:
4 averaged frames per Bayer phase instead of 2, for lower noise.

This does NOT change the output size: the tripod shift grid is still 2x2
half-pixel steps (10368x7776 output). It is a quality change only.

Not camera-tested. If the tripod ASIC sequence only produces 8 dump events,
the take never reaches its new limit and the shot will not finish; restore
the stock firmware if so.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
COUNT = 0x602b80ad          # MOV 8,d1 -> MOV 16,d1
HANDHELD = 0x602b80b8       # MOV 16,d0 (unchanged, checked)
RING = 0x602bd8cd           # MOV 16,d1 (ring constant, unchanged)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def patch_main(main):
    m = bytearray(main)
    check(m[off(COUNT):off(COUNT) + 2] == b"\x85\x08", "tripod frame count instruction differs")
    check(m[off(HANDHELD):off(HANDHELD) + 2] == b"\x80\x10", "handheld frame count instruction differs")
    check(m[off(RING):off(RING) + 2] == b"\x85\x10", "pixel-shift ring constant differs")
    m[off(COUNT):off(COUNT) + 2] = b"\x85\x10"   # MOV 16,d1
    print("  High Res tripod frame count 8 -> 16 (0x%08x)" % COUNT)
    print("  handheld stays 16, ring constant 16 unchanged")
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    plains[0] = patch_main(plains[0])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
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
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                  struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
