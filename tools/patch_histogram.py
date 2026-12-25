#!/usr/bin/env python3
"""Move the live-view histogram to the right edge of the OSD plane.
  python3 tools/patch_histogram.py IN.BIN OUT.BIN [--version 0x1624]

The LV histogram is drawn by the OSD code in blob B. The request builder
0x60cfb2a3 (runtime; blob B is loaded at 0x60c6c000) packs the histogram
rectangle into the request the draw loop consumes:

  0x60cfb41d  MOVHU (38,SP),d0   ; x from the stack slot
  0x60cfb427  ADD a2,d0          ; ... plus the widget's own x
  0x60cfb429  MOVHU d0,(a0)      ; request +4 = x

The request was read at runtime (OM-Emu): x 227, y 358, w 266, h 49 on a
1152x768 OSD plane. The two edits below force x = 886 = 1152 - 266, i.e. the
histogram flush with the right edge; y, w and h are untouched.

  0x60cfb41d  f8 bc 26 -> 2c 76 03   MOV 0x376,d0
  0x60cfb427  f1 58    -> 28 00      ADD 0,d0

The first edit is a fixed 886, so it assumes the histogram's width stays 266
(the stock widget); a different width would need a different constant.
Blob B is LZ4-compressed (olycompress); the patch decompresses it, edits,
recompresses, and requires the result to fit in the space before 0x612f1000.

Not camera-tested. Lab check: with the two instructions poked in an E139
OM-Emu session, the request at the send site read x 886, y 358, w 266, h 49.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF = 0x60c6c000, 0xc4afe0
EDITS = (
    (0x60cfb41d, bytes.fromhex("f8bc26"), bytes.fromhex("2c7603")),  # MOVHU (38,SP),d0 -> MOV 0x376,d0
    (0x60cfb427, bytes.fromhex("f158"), bytes.fromhex("2800")),     # ADD a2,d0 -> ADD 0,d0
)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_main(main):
    m = bytearray(main)
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    for addr, old, new in EDITS:
        o = addr - BLOB_B
        check(gui[o:o + len(old)] == old, "instruction at %#x differs: %s" % (addr, gui[o:o + len(old)].hex()))
        gui[o:o + len(new)] = new
    c = olycompress.pack(bytes(gui))
    limit = (0x612f1000 - BASE) - (BLOB_B_OFF + 32)
    check(len(c) <= limit, "recompressed blob B does not fit (%d > %d)" % (len(c), limit))
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):BLOB_B_OFF + 32 + csz] = b"\xff" * (csz - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(bytes(m), BLOB_B_OFF) == bytes(gui), "blob B does not decode to the edit")
    print("  LV histogram x -> 886 (right edge of 1152), y/w/h unchanged")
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
