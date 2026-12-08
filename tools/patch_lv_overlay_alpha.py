#!/usr/bin/env python3
"""Live view overlay transparency (EXPERIMENTAL, E-M1 Mark III 1.6).

  python3 tools/patch_lv_overlay_alpha.py IN.BIN OUT.BIN [--level 50] [--version 0x1622]

The live-view overlay (icons, marks and text drawn over the live view) is
painted by the neutral entries of GUI palette 6 listed in ENTRIES: white 4,
grey anti-aliasing 5/6, the black shadows 16-18, a grey detail 28 and the
white/grey text 22-24 (the battery percentage uses 22; 22 is also the UI's
normal white text, so it softens too).  Scaling only the white entry leaves the
shadows and edges opaque (a hard outline), so this tool scales the alpha byte of
all of them by the same factor.  The OSD uses A >> 3, so 50 % is about half of
31.  Emulator check: entry 4 paints 8,586 white pixels of the shooting screen,
5/6/28 the grey edges, 16-18 the shadows and 22 the percentage digits.

Levels: off (no change), 25, 50, 75 (per cent transparency).
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
ENTRIES = {                        # palette index -> stock ARGB in GUI palette 6 (the neutral ramp)
    4: 0xFFFEFEFE, 5: 0xFFAAAAAA, 6: 0xFF555555, 11: 0xFA45474D, 12: 0xFA2E2F33,
    16: 0xFF000000, 17: 0x88000000, 18: 0x44000000, 22: 0xFAFFFFFF, 23: 0xCCA7A7A7,
    24: 0xAA626262, 25: 0xFAAAAAAA, 26: 0xCC707070, 27: 0xBB464646, 28: 0xFA555555,
    29: 0xCC383838, 39: 0xFFFFFFFF, 42: 0x99767676, 43: 0xDDE9E9E9, 44: 0xFFEBEAEB,
    48: 0xBB595959, 49: 0xBBD6D6D6, 55: 0xEE787878, 56: 0xAAA7A7A7, 57: 0xFF373737,
    60: 0xBB3D3C3E, 61: 0xFF585858, 62: 0xFF6D6D6D, 63: 0xFF808080, 64: 0xFF909090,
    65: 0xFFD4D4D4, 66: 0xFFE6E6E6, 80: 0xFF828282, 90: 0xAAD5D5D5,
}
COLORS = 0x6115C3A8
LEVELS = {"off": None, "25": 25, "50": 50, "75": 75}


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_at(img, base, level):
    """IMG: bytearray of the run-time main image.  Returns the new ARGB values (or None)."""
    level = str(level)
    check(level in LEVELS, "level must be one of: " + ", ".join(LEVELS))
    pct = LEVELS[level]
    out = {}
    for idx, stock in ENTRIES.items():
        o = COLORS - base + 4 * idx
        got = struct.unpack_from("<I", img, o)[0]
        check(got == stock, "palette 6 entry %d is %#x, expected %#x" % (idx, got, stock))
        if pct is None:
            continue
        a = (stock >> 24) & 0xFF
        na = int(round(a * (100 - pct) / 100.0))
        new = (na << 24) | (stock & 0xFFFFFF)
        struct.pack_into("<I", img, o, new)
        out[idx] = new
    return out or None


def patch(main, level):
    import modcore
    img = bytearray(modcore.runtime_image(main))
    new = patch_at(img, BASE, level)
    print("  live view overlay: %s (%s)" % (level, "unchanged" if new is None else
                                            ", ".join("%d:%#x" % kv for kv in sorted(new.items()))))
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
