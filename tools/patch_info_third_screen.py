#!/usr/bin/env python3
"""Third live-view INFO page (FAILED EXPERIMENT, E-M1 Mark III 1.6).

DO NOT FLASH OUTPUT FROM THIS SCRIPT. Camera test 2026-11-28: both the full and data-only
variants wedge the GUI into a blank exposure-scale-only live view and require a battery pull.

  python3 tools/patch_info_third_screen.py IN.BIN OUT.BIN [--data-only]

This is a draft build, not a camera-tested mod. It extends the normal MODE_RECINFO
(0x1c) INFO cycle with a ninth value and, unless --data-only is given, routes that
value to a distinct stock Rec_Info_Viewer pattern.

Stock 0x1c cycle (8 entries):
  raw  = [0x01, 0x00, 0x11, 0x12, 0x0a, 0x10, 0x0d, 0x13]
  GUI  = [0x04, 0x03, 0x13, 0x14, 0x0d, 0x12, 0x10, 0x15]

New ninth entry:
  raw  = 0x14 (unused by the stock 0x1c list)
  GUI  = 22   (0x16; the viewer already has cases for this value)

Renderer hook:
  The final raw-GUI -> +0xc08 override at 0x60e51bcb handles GUI 22 by setting
  +0xc08 = 46, which has no draw entry in the viewer's table. The hook redirects
  that case to a small stub which sets:
    +0xc04 = 0    draw gate: draw every method
    +0xc0c = 26   (0x1a; a key in the viewer pattern/draw tables)
    +0xc08 = 26   the logged pattern
  Pattern 26 has entries in both 0x6122f834 (draw dispatch) and 0x6122f74c
  (d2 = 10), so it should render through an existing stock method instead of
  collapsing into the ordinary live-view OSD. This does NOT add new text or a
  settings UI yet: it is a distinct screen for validating the cycle extension.

Free space used (all 0xff in stock 1.6, before blob A):
  0x607f2000  9 x 64-byte validator value records
  0x607f2240  9 x u32 validator GUI values
  0x607f2300  18-byte renderer stub

WARNING: untested on camera. Build only; do not flash without accepting the risk.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modcore  # noqa: E402
import olyfw  # noqa: E402

BASE = modcore.BASE

# 0x1c validator and its stock contents.
REC = 0x604DA6E0
REC_STOCK = bytes.fromhex("1c008000" "34ba4b60" "88e74a60" "00024000" "00060000")
OLD_VALS, OLD_ALT = 0x604BBA34, 0x604AE788
OLD_RAW = [0x01, 0x00, 0x11, 0x12, 0x0A, 0x10, 0x0D, 0x13]
OLD_GUI = [0x04, 0x03, 0x13, 0x14, 0x0D, 0x12, 0x10, 0x15]
N_OLD, ELEM = 8, 64

# New data and hand-assembled stub.
NEW_VALS, NEW_ALT, STUB = 0x607F2000, 0x607F2240, 0x607F2300
RAW_NEW, GUI_NEW, PATTERN = 0x14, 22, 26
HOOK, RESUME = 0x60E51BCB, 0x60E51BE8
HOOK_STOCK = bytes.fromhex("802eca1b80")       # mov 46,d0; bra RESUME; mov 10,d0


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(addr):
    return addr - BASE


def jmp32(at, target):
    """MN103 dc JMP: 5 bytes, 32-bit signed displacement from the instruction address."""
    rel = target - at
    check(-(1 << 31) <= rel < (1 << 31), "JMP out of range")
    return b"\xdc" + struct.pack("<i", rel)


# mov d3,a0; clr d0; mov d0,(3076,a0); mov 26,d0; mov d0,(3084,a0); jmp RESUME
STUB_CODE = bytes.fromhex("f1ec00fa10040c801afa100c0c") + jmp32(STUB + 13, RESUME)
check(len(STUB_CODE) == 18, "stub length")


def patch_image(img, renderer=True):
    """Edit the expanded runtime image in place."""
    check(bytes(img[off(REC):off(REC) + 20]) == REC_STOCK, "0x1c validator record differs")
    raw = [struct.unpack_from("<I", img, off(OLD_VALS + ELEM * k))[0] for k in range(N_OLD)]
    gui = list(struct.unpack_from("<%dI" % N_OLD, img, off(OLD_ALT)))
    check(raw == OLD_RAW, "0x1c raw values differ")
    check(gui == OLD_GUI, "0x1c GUI values differ")
    check(RAW_NEW not in raw, "new raw value is already in the cycle")
    check(GUI_NEW not in gui, "new GUI value is already in the cycle")

    for addr, size in ((NEW_VALS, ELEM * (N_OLD + 1)), (NEW_ALT, 4 * (N_OLD + 1)),
                       (STUB, len(STUB_CODE))):
        check(set(img[off(addr):off(addr) + size]) == {0xFF}, "area %#x not free" % addr)

    values = bytes(img[off(OLD_VALS):off(OLD_VALS) + ELEM * N_OLD])
    values += struct.pack("<I", RAW_NEW) + bytes(ELEM - 4)
    alts = bytes(img[off(OLD_ALT):off(OLD_ALT) + 4 * N_OLD])
    alts += struct.pack("<I", GUI_NEW)

    img[off(NEW_VALS):off(NEW_VALS) + len(values)] = values
    img[off(NEW_ALT):off(NEW_ALT) + len(alts)] = alts
    struct.pack_into("<II", img, off(REC) + 4, NEW_VALS, NEW_ALT)
    struct.pack_into("<H", img, off(REC) + 12, ELEM * (N_OLD + 1))

    if renderer:
        check(bytes(img[off(HOOK):off(HOOK) + len(HOOK_STOCK)]) == HOOK_STOCK,
              "renderer hook site differs")
        img[off(HOOK):off(HOOK) + 5] = jmp32(HOOK, STUB)
        img[off(STUB):off(STUB) + len(STUB_CODE)] = STUB_CODE
    return img


def main(argv):
    if len(argv) < 2 or "--help" in argv:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    renderer = "--data-only" not in argv

    fw = olyfw.read(src)
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")

    stock_img = modcore.runtime_image(blocks[0]["plain"])
    img = bytearray(stock_img)
    patch_image(img, renderer)

    edits = modcore.diff(stock_img, bytes(img))
    print("runtime edits:")
    for addr, data in edits:
        print("  %#08x  %d bytes  %s" % (addr, len(data), data[:16].hex(" ")))

    main_block = modcore.rebuild_main(blocks[0]["plain"], img)
    out = bytearray()
    for i, b in enumerate(blocks):
        out += olyfw.build_block(b["head"], main_block if i == 0 else b["plain"], b["tail"])
    check(len(out) == len(fw), "output size changed")

    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    check(modcore.runtime_image(again[0]["plain"]) == bytes(img), "rebuilt image differs")
    print("wrote %s  sha256 %s  mode %s" % (
        dst, hashlib.sha256(out).hexdigest(), "renderer" if renderer else "data-only"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
