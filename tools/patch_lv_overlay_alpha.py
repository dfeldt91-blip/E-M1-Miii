#!/usr/bin/env python3
"""Live view overlay transparency (EXPERIMENTAL, E-M1 Mark III 1.6).

  python3 tools/patch_lv_overlay_alpha.py IN.BIN OUT.BIN [--level 50] [--version 0x1622]

The white live-view overlay (icons, marks and text drawn over the live view) is
GUI palette 6 entry 4 at 0x6115c3b8, stock ARGB 0xfffefefe.  This tool keeps the
colour and lowers its alpha byte: 25 % transparency gives 0xc0 (75 % opacity),
50 % gives 0x80, 75 % gives 0x40.  The OSD uses A >> 3, so 0x80 is about half of
31.  Emulator check: that one entry paints all 8,586 white pixels of the
shooting screen.

Levels: off (no change), 25, 50, 75 (per cent transparency).
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
ENTRY, STOCK = 0x6115C3B8, 0xFFFEFEFE
LEVELS = {"off": None, "25": 0xC0, "50": 0x80, "75": 0x40}


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_at(img, base, level):
    """IMG: bytearray of the run-time main image.  Returns the new ARGB (or None)."""
    level = str(level)
    check(level in LEVELS, "level must be one of: " + ", ".join(LEVELS))
    alpha = LEVELS[level]
    o = ENTRY - base
    got = struct.unpack_from("<I", img, o)[0]
    check(got == STOCK, "overlay entry is %#x, expected %#x" % (got, STOCK))
    if alpha is None:
        return None
    new = (alpha << 24) | (STOCK & 0xFFFFFF)
    struct.pack_into("<I", img, o, new)
    return new


def patch(main, level):
    import modcore
    img = bytearray(modcore.runtime_image(main))
    new = patch_at(img, BASE, level)
    print("  live view overlay: %s (%s)" % (level, "unchanged" if new is None else "%#x" % new))
    return modcore.rebuild_main(main, img)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    level = argv[argv.index("--level") + 1] if "--level" in argv else "50"
    new_main = patch(blocks[0]["plain"], level)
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
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
