#!/usr/bin/env python3
"""HSL saturation rows in Shooting Menu 1 (E-M1 Mark III 1.6).

  python3 tools/patch_hsl_menu.py IN.BIN OUT.BIN [--version 0x17xx]

Appends 12 rows to Shooting Menu 1, one per colour sector, bound to
MODE_COLOR_CREATOR_2_VIVID_SET1_1..12 (0x399..0x3a4).  Each row uses the
menu's stock row editor and the setting's own validator for its range - no new
editor code and no Color Creator code.

Data model (read in work/main_runtime.bin, base 0x60021020):
  page records at 0x611ca8d8, 8 B each {u16 variant, u16 count, u32 row list}
  record 0: {0, 7, 0x611ca818} rows (0xd1d, 0x6f, 0xa, 0x10d, 0x22, 0xcc1, 0x1dd)
  record 1: {11, 7, 0x611ca826} the same page for variant 11
            (0x6f replaced by 0x647)

Both lists are relocated to free blob-B tail space and get the 12 rows
appended; counts go 7 -> 19.  The row labels come from each setting's own
label binding, so 0x399.. show whatever the firmware calls them.

Every byte is checked before writing.  Not camera-tested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import modcore  # noqa: E402

BASE = 0x60021020
REC0 = 0x611CA8D8
STOCK0 = (0xd1d, 0x6f, 0xa, 0x10d, 0x22, 0xcc1, 0x1dd)
STOCK1 = (0xd1d, 0x647, 0xa, 0x10d, 0x22, 0xcc1, 0x1dd)
NEW_A, NEW_B = 0x612DD600, 0x612DD640
SAT0, NNEW = 0x399, 12


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch(main):
    img = bytearray(modcore.runtime_image(main))
    h = lambda a: struct.unpack_from("<H", img, a - BASE)[0]  # noqa: E731
    u = lambda a: struct.unpack_from("<I", img, a - BASE)[0]  # noqa: E731
    check((h(REC0), h(REC0 + 2), u(REC0 + 4)) == (0, 7, 0x611CA818), "record 0 differs")
    check((h(REC0 + 8), h(REC0 + 10), u(REC0 + 12)) == (11, 7, 0x611CA826), "record 1 differs")
    check(struct.unpack_from("<7H", img, 0x611CA818 - BASE) == STOCK0, "row list 0 differs")
    check(struct.unpack_from("<7H", img, 0x611CA826 - BASE) == STOCK1, "row list 1 differs")
    check(set(img[NEW_A - BASE:NEW_A - BASE + 2 * 2 * (7 + NNEW)]) == {0xff}, "target area is not free")
    new_a = STOCK0 + tuple(SAT0 + k for k in range(NNEW))
    new_b = STOCK1 + tuple(SAT0 + k for k in range(NNEW))
    struct.pack_into("<%dH" % len(new_a), img, NEW_A - BASE, *new_a)
    struct.pack_into("<%dH" % len(new_b), img, NEW_B - BASE, *new_b)
    struct.pack_into("<I", img, REC0 - BASE + 4, NEW_A)
    struct.pack_into("<H", img, REC0 - BASE + 2, 7 + NNEW)
    struct.pack_into("<I", img, REC0 + 8 - BASE + 4, NEW_B)
    struct.pack_into("<H", img, REC0 + 8 - BASE + 2, 7 + NNEW)
    print("  Shooting Menu 1: 7 -> %d rows (0x399..0x3a4), lists %#x / %#x"
          % (7 + NNEW, NEW_A, NEW_B))
    return modcore.rebuild_main(main, bytes(img))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    plains[0] = patch(plains[0])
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
    print("wrote %s  sha256 %s  version %#06x"
          % (dst, hashlib.sha256(out).hexdigest(), struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
