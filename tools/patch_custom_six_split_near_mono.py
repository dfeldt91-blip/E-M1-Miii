#!/usr/bin/env python3
"""Data-only near-mono Custom six-slot build (version 0x3404).

  python3 tools/patch_custom_six_split_near_mono.py IN.BIN OUT.BIN [--version 0x3404]

This starts from the official 1.6 base and applies the boot-safe six-slot engine
from tools/patch_custom_six_split.py, then makes one data-only change inside the
existing camera-proven CODE6 path:

  * gmap[3]: 05 -> 03, so Custom GUI 3 uses look row 3
  * gmap[5]: 04 -> 03, so Custom GUI 5 uses look row 3
  * row 3 saturation sectors 0..11: 0x00 -> 0xfb (signed -5)

No hook is added at 0x603def82. CODE6, the six GUI values, labels, SCP/remap/detail
virtual IDs, registry records and the seven main Picture Mode profiles are
otherwise unchanged.

This is near-mono, not true Mono pipeline: the HSL colour engine is driven to
minimum saturation, but the mono SCP cells and EXIF pipeline are not forced.
Camera result: only minimal colour when Saturation is not -2; not monochrome.
The user explicitly rejected this route. Do not use this builder or reflash its
output. Only true pipeline-5 Monotone work continues. See
docs/CUSTOM_SIX_SPLIT_NEAR_MONO.md. The user alone flashes the output file.
"""
import hashlib
import struct
import sys

import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_custom_six_split as base  # noqa: E402
import patch_looks as pl  # noqa: E402

BASE = modcore.BASE

GMAP = 0x600d5a8c
GMAP_BEFORE = bytes.fromhex("0102030500040000")
GMAP_AFTER = bytes.fromhex("0102030300030000")
SAT3 = 0x600d5b78
SAT3_BEFORE = bytes(12)
SAT3_AFTER = b"\xfb" * 12
HOOK_SITE = 0x603def82
HOOK_STOCK = bytes.fromhex("a50bc936f8")
OLD_STUB = 0x600db000

check = base.check


def patch_near_mono(img):
    check(bytes(img[GMAP - BASE:GMAP - BASE + 8]) == GMAP_BEFORE,
          "six-look gmap differs")
    check(bytes(img[SAT3 - BASE:SAT3 - BASE + 12]) == SAT3_BEFORE,
          "look row 3 saturation differs")
    check(bytes(img[HOOK_SITE - BASE:HOOK_SITE - BASE + 5]) == HOOK_STOCK,
          "0x603def82 hook site differs")
    check(set(img[OLD_STUB - BASE:OLD_STUB - BASE + 159]) == {0xff},
          "old 0x3403 stub area is not free")
    check(bytes(img[pl.SITE - BASE:pl.SITE - BASE + 5]) == pl.JMP,
          "CODE6 hook differs")
    img[GMAP - BASE:GMAP - BASE + 8] = GMAP_AFTER
    img[SAT3 - BASE:SAT3 - BASE + 12] = SAT3_AFTER
    print("  near-mono: gmap GUI 3/5 -> row 3, row-3 saturation -5")


def verify_near_mono(img):
    check(bytes(img[GMAP - BASE:GMAP - BASE + 8]) == GMAP_AFTER,
          "near-mono gmap was not written")
    check(bytes(img[SAT3 - BASE:SAT3 - BASE + 12]) == SAT3_AFTER,
          "near-mono saturation was not written")
    check(bytes(img[HOOK_SITE - BASE:HOOK_SITE - BASE + 5]) == HOOK_STOCK,
          "0x603def82 hook was added")
    check(set(img[OLD_STUB - BASE:OLD_STUB - BASE + 159]) == {0xff},
          "old 0x3403 stub was reused")
    check(bytes(img[pl.SITE - BASE:pl.SITE - BASE + 5]) == pl.JMP,
          "CODE6 hook changed")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    version = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x3404
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    modcore.verify_stock(fw)
    img = bytearray(base.patch_image(blocks[0]["plain"]))
    patch_near_mono(img)
    verify_near_mono(img)
    new_main = modcore.rebuild_main(blocks[0]["plain"], bytes(img))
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
    base.verify_output(dst, bytes(img), version)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
