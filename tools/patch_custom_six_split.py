#!/usr/bin/env python3
"""Custom six-slot 3-colour / 3-monochrome prototype (E-M1 Mark III 1.6).

  python3 tools/patch_custom_six_split.py IN.BIN OUT.BIN [--version 0x3402]

This repurposes the six existing entries in the stock Custom slot's own `0xd3`
base-mode / look picker. It does NOT add a seventh entry, a new main Picture
Mode, a new virtual SID, or a registry record.

Layout in Custom's menu order (`0xd3` GUI values `{7,0,1,2,5,3}`):

  * three colour entries: keep distinct stock colour compounds
    `{7,0}`, `{1,0}`, `{2,0}` and use the same neutral look-table recipe;
  * three mono entries: use distinct Monotone compounds
    `{5,0}`, `{5,2}`, `{5,1}`.

All six existing per-GUI SCP/remap/detail virtual IDs remain untouched, so no
write path is invented. The camera-proven six-look engine from
`tools/patch_looks.py --looks` is used unchanged; only the `0xd3` validator
compounds for the two converted mono slots are changed.

Camera result: boots with the six expected labels, but all six slots render in
colour because the six-look engine's pipeline 11 overrides the `0xd3` base
compound. Do not use this build for the intended colour/mono split. The first
unsafe seventh-entry builds are `0x3400` and `0x3401`; do not reuse them. See
docs/CUSTOM_SIX_SPLIT.md, docs/CUSTOM_SEVEN_PROTOTYPE.md and
docs/CUSTOM_SEVEN_PROTOTYPE_V2.md. The user alone flashes the output file. This
tool only writes a firmware file.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_looks as pl  # noqa: E402

BASE = modcore.BASE

D3_LIST = 0x604bcb74
D3_ALT = 0x604ae89c
REC_D3 = 0x604da7d0

# Menu order is the proven six-entry order from patch_looks.py.
STOCK_COMPOUND = {
    7: (7, 0),
    0: (1, 0),
    1: (2, 0),
    2: (3, 0),
    5: (4, 0),
    3: (5, 1),
}
NEW_COMPOUND = dict(STOCK_COMPOUND)
NEW_COMPOUND[2] = (5, 0)   # Muted slot -> Monotone variant, filter 0
NEW_COMPOUND[5] = (5, 2)   # Portrait slot -> Monotone variant, filter 2

LABELS = ("Natural", "Natural 2", "Natural 3", "Mono", "Mono 2", "Mono 3")
RECIPE = "provia"          # zeroed neutral HSL recipe, repeated in all six rows
ALIASES = tuple("__split_%d" % i for i in range(6))


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def u32(img, a):
    return struct.unpack_from("<I", img, a - BASE)[0]


def patch_validator(img):
    """Change only the two colour slots that become Monotone variants."""
    stock_alt = struct.pack("<6I", *pl.MENU_ORDER)
    check(bytes(img[D3_ALT - BASE:D3_ALT - BASE + 24]) == stock_alt,
          "0xd3 ALT list differs")
    check(bytes(img[REC_D3 - BASE:REC_D3 - BASE + 20]) == pl.REC_D3_STOCK,
          "0xd3 validator record differs")
    for i, gui in enumerate(pl.MENU_ORDER):
        a = D3_LIST - BASE + 64 * i
        got = struct.unpack_from("<II", img, a)
        want_stock = STOCK_COMPOUND[gui]
        check(got == want_stock,
              "0xd3 entry %d (GUI %d) differs: %r" % (i, gui, got))
        want_new = NEW_COMPOUND[gui]
        if want_new != want_stock:
            struct.pack_into("<II", img, a, *want_new)
    print("  validator: GUI 2 %r -> %r, GUI 5 %r -> %r" %
          (STOCK_COMPOUND[2], NEW_COMPOUND[2],
           STOCK_COMPOUND[5], NEW_COMPOUND[5]))


def verify_validator(img):
    for i, gui in enumerate(pl.MENU_ORDER):
        a = D3_LIST - BASE + 64 * i
        got = struct.unpack_from("<II", img, a)
        check(got == NEW_COMPOUND[gui],
              "0xd3 entry %d (GUI %d) is %r" % (i, gui, got))
    check(bytes(img[D3_ALT - BASE:D3_ALT - BASE + 24]) ==
          struct.pack("<6I", *pl.MENU_ORDER), "0xd3 ALT list changed")


def patch_image(main):
    original_looks = pl.LOOKS
    table = dict(original_looks)
    for alias, name in zip(ALIASES, LABELS):
        check(alias not in table, "temporary look alias %s already exists" % alias)
        table[alias] = dict(original_looks[RECIPE], name=name)
    pl.LOOKS = table
    try:
        img = bytearray(modcore.runtime_image(main))
        names = pl.apply6(img, BASE, ALIASES)
        check(tuple(names) == LABELS, "six-look engine returned unexpected labels")
    finally:
        pl.LOOKS = original_looks
    patch_validator(img)
    verify_validator(img)
    return bytes(img)


def verify_output(out, expected_img, version):
    fw = olyfw.read(out)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "output block checksum failed")
    check(struct.unpack_from("<H", blocks[0]["head"], 16)[0] == version,
          "output version differs")
    check(modcore.runtime_image(blocks[0]["plain"]) == expected_img,
          "output runtime image differs from expected")
    check(blocks[0]["info"]["model"] == modcore.MODEL_ID, "model id changed")
    print("  verified: %d blocks, checksums OK, version %#06x" % (len(blocks), version))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    version = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x3402
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    modcore.verify_stock(fw)
    img = patch_image(blocks[0]["plain"])
    new_main = modcore.rebuild_main(blocks[0]["plain"], img)
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tail, 16, version)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    verify_output(dst, img, version)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
