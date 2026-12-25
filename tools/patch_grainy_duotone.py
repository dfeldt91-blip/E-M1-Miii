#!/usr/bin/env python3
"""Grainy Film duotone: black stays black, highlights go one saturated hue.

  python3 tools/patch_grainy_duotone.py IN.BIN OUT.BIN [--hue DEG] [--version 0x1600]
  python3 tools/patch_grainy_duotone.py IN.BIN --report

The monochrome toning stage adds a constant Cb/Cr to every pixel, so black
pixels become dark tinted instead of staying black. This patch instead uses
the colour matrix stage 0x603dbf28, which is multiplicative: black in -> black
out.

The matrix branch is shared by Pop Art I/II (compares at 0x603dbf47 and
0x603dbf4f, table 0x6051affc). The patch repoints those two compares to
Grainy Film I/II (same art keys with code 0x68) and writes a duotone matrix
there: output = luma * hue RGB. With the default hue 0 (red) the result is
R' = 0.299R + 0.587G + 0.114B, G' = B' = 0: a black-and-red image.

Pop Art loses its (mild, +6% saturation) matrix because it no longer matches
the repointed compares; nothing else uses the table.

Not camera-tested. The matrix is a parameter stage; whether the Grainy grain
chain preserves its chroma is the open question the camera test answers.
"""
import colorsys
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
CMP = [(0x603dbf47, 0x01010064, 0x01010068),   # Pop Art I -> Grainy Film I
       (0x603dbf4f, 0x01020064, 0x01020068)]   # Pop Art II -> Grainy Film II
MATRIX = 0x6051affc
STOCK_MATRIX = struct.pack("<9h", 273, -14, -3, -7, 266, -3, -7, -14, 277)
LUMA = (0.299, 0.587, 0.114)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def duotone(hue):
    r, g, b = colorsys.hsv_to_rgb((hue % 360.0) / 360.0, 1.0, 1.0)
    rgb = (r, g, b)
    return struct.pack("<9h", *[int(round(256 * rgb[k] * LUMA[j]))
                               for k in range(3) for j in range(3)])


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    src = argv[0]
    report = "--report" in argv
    dst = None if report else (argv[1] if len(argv) > 1 else None)
    check(report or dst, "no output file")
    hue = float(argv[argv.index("--hue") + 1]) if "--hue" in argv else 0.0
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    m = bytearray(blocks[0]["plain"])
    for site, old, new in CMP:
        o = site - BASE
        want = b"\xfc\xcb" + struct.pack("<I", old)
        check(bytes(m[o:o + 6]) == want,
              "compare at %#x is %s, expected %s" % (site, bytes(m[o:o + 6]).hex(), want.hex()))
    check(bytes(m[MATRIX - BASE:MATRIX - BASE + 18]) == STOCK_MATRIX,
          "colour matrix differs from stock")
    mat = duotone(hue)
    vals = struct.unpack("<9h", mat)
    print("  duotone hue %g: matrix %s" % (hue, " ".join("%d" % v for v in vals)))
    for site, old, new in CMP:
        print("  %#x: key %#010x -> %#010x (Grainy Film)" % (site, old, new))
    if report:
        return 0
    for site, old, new in CMP:
        struct.pack_into("<I", m, site - BASE + 2, new)
    m[MATRIX - BASE:MATRIX - BASE + 18] = mat
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), bytes(m) if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" % (
        dst, hashlib.sha256(out).hexdigest(),
        struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
