#!/usr/bin/env python3
"""
patch_color_profile_wheel.py - add the Color Profile / Mono Profile wheel kinds to
the E-M1 Mark III 1.6 C3D colour wheel.

  python3 tools/patch_color_profile_wheel.py IN.BIN OUT.BIN [--version 0x1600]

The C3D colour-wheel module (0x60c7c080..0x60c7e358) selects its renderer from a
6-row kind table at 0x612afc88, 8-byte rows {u16 kind, u16 pad, u32 type}:

  0x612afc88  f8 ff 00 00 00 00 00 00   -8  -> type 0
  0x612afc90  f4 ff 00 00 01 00 00 00   -12 -> type 1
  0x612afc98  f5 ff 00 00 02 00 00 00   -11 -> type 2
  0x612afca0  f6 ff 00 00 03 00 00 00   -10 -> type 3
  0x612afca8  ea ff 00 00 06 00 00 00   -22 -> type 6
  0x612afcb0  eb ff 00 00 07 00 00 00   -21 -> type 7

The PEN-F kind table (0x60fb0c2c) also has -23 -> 5 (Monochrome Profile) and
-20 -> 4 (Color Profile). The E-M1 III's renderer for type 4 (state 4,
0x60c7cbe8) loads the same two texture sheets (1024x512 + 512x512) as PEN-F's
Color Profile renderer, so type 4 is the Color Profile wheel.

The table has no room to grow in place (a string ends right before it and
0x612afcb8 is read as a word after it), so this patch relocates the table to
0x6164c000 (plain main area, verified 0xff at runtime), writes the 8 rows and
repoints both references:

  0x60ed6aba  fc d3 88 fc 2a 61   ADD 0x612afc88,a3  ->  ADD 0x6164c000,a3
  0x60ed6b89  fc d3 88 fc 2a 61   ADD 0x612afc88,a3  ->  ADD 0x6164c000,a3
  0x60ed6b6d  a5 06              CMP 6,d1 (scan bound)     -> CMP 8,d1
  0x60ed6c87  aa 06              CMP 6,d2 (teardown bound) -> CMP 8,d2

Lab check (OM-Emu E139, runtime overlay): calling the kind dispatcher
0x60ed6a97 with d0=0xffec (-20) reaches the type-4 vtable method
(stop at 0x60ed6b5d with d0=4) and returns normally.  Not camera-tested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import modcore  # noqa: E402

BASE = 0x60021020
KIND_TABLE = 0x612AFC88
NEW_TABLE = 0x6164C000
ROWS = ((0xFFF8, 0), (0xFFF4, 1), (0xFFF5, 2), (0xFFF6, 3), (0xFFEA, 6), (0xFFEB, 7),
        (0xFFE9, 5), (0xFFEC, 4))
EDITS = (
    (0x60ED6ABA, bytes.fromhex("fcd388fc2a61"), bytes.fromhex("fcd300c06461")),  # ADD 0x612afc88,a3
    (0x60ED6B89, bytes.fromhex("fcd388fc2a61"), bytes.fromhex("fcd300c06461")),  # ADD 0x612afc88,a3
    (0x60ED6B6D, bytes.fromhex("a506"), bytes.fromhex("a508")),                # CMP 6,d1 -> CMP 8,d1
    (0x60ED6C87, bytes.fromhex("aa06"), bytes.fromhex("aa08")),                # CMP 6,d2 -> CMP 8,d2
)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch(main):
    img = bytearray(modcore.runtime_image(main))
    off = lambda a: a - BASE  # noqa: E731
    old = b"".join(struct.pack("<HHI", k & 0xFFFF, 0, t) for k, t in
                   ((0xFFF8, 0), (0xFFF4, 1), (0xFFF5, 2), (0xFFF6, 3), (0xFFEA, 6), (0xFFEB, 7)))
    check(img[off(KIND_TABLE):off(KIND_TABLE) + len(old)] == old, "kind table differs from stock")
    check(img[off(KIND_TABLE) + len(old):off(KIND_TABLE) + len(old) + 8] == bytes.fromhex("5b47554920417070"),
          "the string after the kind table differs from stock")
    for addr, o, n in EDITS:
        check(img[off(addr):off(addr) + len(o)] == o,
              "bytes at %#x differ: %s" % (addr, img[off(addr):off(addr) + len(o)].hex()))
    new = b"".join(struct.pack("<HHI", k & 0xFFFF, 0, t) for k, t in ROWS)
    check(set(img[off(NEW_TABLE):off(NEW_TABLE) + len(new)]) == {0xFF},
          "destination %#x is not free" % NEW_TABLE)
    img[off(NEW_TABLE):off(NEW_TABLE) + len(new)] = new
    for addr, o, n in EDITS:
        img[off(addr):off(addr) + len(n)] = n
    print("  wheel kind table -> %#x: -8/-12/-11/-10/-22/-21 kept, -23->5, -20->4" % NEW_TABLE)
    print("  dispatcher immediates and both scan bounds (6 -> 8) patched")
    return modcore.rebuild_main(main, bytes(img))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    try:
        modcore.verify_stock(fw)
    except modcore.BuildError as e:
        sys.exit("refusing to patch: %s" % e)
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
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                  struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
