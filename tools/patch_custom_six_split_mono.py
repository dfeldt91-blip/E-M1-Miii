#!/usr/bin/env python3
"""Experimental true-mono hook for the Custom six-slot split (version 0x3403).

  python3 tools/patch_custom_six_split_mono.py IN.BIN OUT.BIN [--version 0x3403]

This starts from tools/patch_custom_six_split.py (the boot-safe but
camera-negative all-colour `0x3402` build) and adds a render-only selector hook:

  * 0x603def82: 5-byte JMP to a stub at 0x600db000
  * 0x600db000: 159-byte stub, verified all-0xff in official 1.6

The stub reads main `0x6f` and `0xd3` through the camera-proven getter
`0x602ca6a5`. When `0x6f == 6` (Custom) and `0xd3` is 2, 5 or 3, it rewrites the
pipeline selector key to `5` and the filter to 0, 2 or 1, then jumps directly to
`0x603defc5`. Other values restore the original selector state and resume at
the stock addresses.

Camera result: boots cleanly with the six labels and independent settings, but
all six slots still render in colour. This build is camera-negative; do not use
it for the intended colour/mono split. The hook bytes were correct, so
`0x603def82` is not the effective image-render dispatch for Custom pipeline
`11`, or the rewritten key/filter is not consumed by the renderer. The original
risks (gate bypass, object mutation, getter calls, no mono SCP cells on GUI 2/5)
remain documented. See docs/CUSTOM_SIX_SPLIT_MONO.md.

The user alone flashes the output file. This tool only writes a firmware file.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_custom_six_split as base  # noqa: E402

BASE = modcore.BASE

HOOK_SITE = 0x603def82
HOOK_STOCK = bytes.fromhex("a50bc936f8")
HOOK_JMP = bytes.fromhex("dc7ec0cfff")
STUB_ADDR = 0x600db000
STUB_LEN = 159
STUB_BYTES = bytes.fromhex(
    "f8fec0422046244a284e2c433047344b384f3cf8fefc2c6f00dd8cf61e000004f8fe04"
    "a006c956f8fefc2cd300dd78f61e000004f8fe04a002c90508ca12a005c9072e0200ca09"
    "a003c9322e01005f3c00f85308f853092c0500f8730a88f8730cca02582059245a285b2c"
    "5c305d345e385f3cf8fe40dc4f3f3000582059245a285b2c5c305d345e385f3cf8fe40"
    "a50bc807dc283f3000f8060cdcef3e3000"
)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_hook(img):
    check(bytes(img[HOOK_SITE - BASE:HOOK_SITE - BASE + 5]) == HOOK_STOCK,
          "pipeline selector hook site differs")
    check(set(img[STUB_ADDR - BASE:STUB_ADDR - BASE + STUB_LEN]) == {0xff},
          "pipeline hook stub area is not free")
    img[STUB_ADDR - BASE:STUB_ADDR - BASE + STUB_LEN] = STUB_BYTES
    img[HOOK_SITE - BASE:HOOK_SITE - BASE + 5] = HOOK_JMP
    print("  pipeline hook: %#x -> stub %#x (%d B)" % (HOOK_SITE, STUB_ADDR, STUB_LEN))


def verify_hook(img):
    check(HOOK_JMP == b"\xdc" + struct.pack("<i", STUB_ADDR - HOOK_SITE),
          "pipeline hook JMP has the wrong displacement")
    check(bytes(img[HOOK_SITE - BASE:HOOK_SITE - BASE + 5]) == HOOK_JMP,
          "pipeline hook JMP was not written")
    check(bytes(img[STUB_ADDR - BASE:STUB_ADDR - BASE + STUB_LEN]) == STUB_BYTES,
          "pipeline hook stub was not written")
    check(bytes(img[base.pl.SITE - BASE:base.pl.SITE - BASE + 5]) == base.pl.JMP,
          "six-look colour hook was changed")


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
    version = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x3403
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    modcore.verify_stock(fw)
    img = bytearray(base.patch_image(blocks[0]["plain"]))
    patch_hook(img)
    verify_hook(img)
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
    verify_output(dst, bytes(img), version)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
