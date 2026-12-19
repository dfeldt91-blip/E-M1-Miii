#!/usr/bin/env python3
"""Make the Delete button act as the Menu button (E-M1 Mark III 1.6).

  python3 tools/patch_delete_to_menu.py IN.BIN OUT.BIN [--version 0x16xx]

Live View's menu state machine (SS_MENU_LV) has no handler for
EVT_KEY_DELETE_ON, while EVT_KEY_MENU_ON enters the main menu from it.  The
camera's key translator scans the raw key code -> EV table at 0x60b7b6f0
(blob A) and hands the EV id on; this patch maps Delete's press/release EVs to
Menu's:

  0x02000084  EV_PRESS_DEL_KEY   0x54 -> 0x48  EV_PRESS_MENU_KEY
  0x02010084  EV_RELEASE_DEL_KEY 0x55 -> 0x49  EV_RELEASE_MENU_KEY

The entries are found by code inside the table and every value is checked
first.  Blob A is unpacked, edited and repacked (it recompresses identically);
all block checksums are rebuilt and verified.

Side effect: Delete becomes a second Menu button in every mode, so in playback
it opens the menu instead of the erase screen.  The 1.6 image has a single
shared key table, so this cannot be limited to Live View by a data edit.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_A_OFF, BLOB_A_RT = 0x7e1fe0, 0x60803000
BLOB_B_OFF = 0xc4afe0
XLAT = 0x60b7b6f0
PRESS_DEL, RELEASE_DEL = 0x02000084, 0x02010084
PRESS_MENU, RELEASE_MENU = 0x02000089, 0x02010089
EV_PRESS_DEL, EV_RELEASE_DEL = 0x54, 0x55
EV_PRESS_MENU, EV_RELEASE_MENU = 0x48, 0x49


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def xlat_rows(gui):
    """[(offset in gui, raw code, EV id)] of the 0-terminated table."""
    rows, o = [], XLAT - BLOB_A_RT
    while struct.unpack_from("<I", gui, o)[0]:
        rows.append((o,) + struct.unpack_from("<II", gui, o))
        o += 8
    check(len(rows) > 100, "key -> EV table looks empty")
    return rows


def one(rows, code):
    hit = [r for r in rows if r[1] == code]
    check(len(hit) == 1, "raw code %#x appears %d times in the table" % (code, len(hit)))
    return hit[0]


def patch_main(main):
    m = bytearray(main)
    check(struct.unpack_from("<4s", m, BLOB_A_OFF)[0] == b"olyc", "no olycompress header at %#x" % BLOB_A_OFF)
    csz = struct.unpack_from("<I", m, BLOB_A_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_A_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 + csz]),
          "blob A does not recompress identically")

    rows = xlat_rows(gui)
    p_del, r_del = one(rows, PRESS_DEL), one(rows, RELEASE_DEL)
    p_menu, r_menu = one(rows, PRESS_MENU), one(rows, RELEASE_MENU)
    check(p_del[2] == EV_PRESS_DEL, "Delete press is EV %#x, not %#x" % (p_del[2], EV_PRESS_DEL))
    check(r_del[2] == EV_RELEASE_DEL, "Delete release is EV %#x, not %#x" % (r_del[2], EV_RELEASE_DEL))
    check(p_menu[2] == EV_PRESS_MENU, "Menu press is EV %#x, not %#x" % (p_menu[2], EV_PRESS_MENU))
    check(r_menu[2] == EV_RELEASE_MENU, "Menu release is EV %#x, not %#x" % (r_menu[2], EV_RELEASE_MENU))

    struct.pack_into("<I", gui, p_del[0] + 4, EV_PRESS_MENU)
    struct.pack_into("<I", gui, r_del[0] + 4, EV_RELEASE_MENU)
    print("  Delete %#x/%#x: EV %#x/%#x -> Menu's %#x/%#x"
          % (PRESS_DEL, RELEASE_DEL, EV_PRESS_DEL, EV_RELEASE_DEL, EV_PRESS_MENU, EV_RELEASE_MENU))

    c = olycompress.pack(bytes(gui))
    check(BLOB_A_OFF + 32 + len(c) <= BLOB_B_OFF, "recompressed blob A does not fit")
    old_end = BLOB_A_OFF + 32 + csz
    m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_A_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_A_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_A_OFF + 16, len(c))
    check(olycompress.unpack(m, BLOB_A_OFF) == bytes(gui), "recompressed blob does not decode to the edit")
    print("  blob A %#x -> %#x bytes" % (csz, len(c)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch_main(blocks[0]["plain"])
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
    print("wrote %s  sha256 %s  version %#06x"
          % (dst, hashlib.sha256(out).hexdigest(), struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
