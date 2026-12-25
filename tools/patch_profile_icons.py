#!/usr/bin/env python3
"""
patch_profile_icons.py - bind stock icons to the Color Profile Picture Mode
entries on the E-M1 Mark III 1.6.

  python3 tools/patch_profile_icons.py IN.BIN OUT.BIN [--version 0x1720]
                                       [--first 0x612e6800]
                                       [--no-live-control] [--report]

IN.BIN must be the official E-M1 Mark III 1.6 firmware.

Why the entries are blank in stock builds: the PM strip and the PM cells read the
SCP icon lists, and those carry PEN-F picture ids for the profile entries. The
first SCP icon table row 0x1b (descriptor 0x611ef118, small list 0x611eb5b4 /
large list 0x611ebbe4, 0x39 rows) has rows for GUI 0x15 (Color Creator,
0xd5e/0xd70) and 0x39..0x3b, but no rows at all for 0x36..0x38; 0x39..0x3b carry
0x1155/0x10fb, 0x1102/0x10fc, 0x1103/0x10fd. The other SCP icon lists (A
0x611ec718/0x611ec9a0, B 0x611ecf28/0x611ed1a4, Live Control
0x611fb39c/0x611fb738) repeat the same PEN-F ids (0x1154/0x10f8, 0x1155/0x10fb,
...). In the E-M1 block 1 every one of those PEN-F ids is a stub descriptor
{format 1, w=0, h=0, depth 16, size 0, data 0} (D): 0x1154 0xa3aadac0, 0x1155
0xa3aadad4, 0x1102 0xa3a9a494, 0x1103 0xa3a9a4a8, 0x10f8 0xa3a9a3cc, 0x10fb
0xa3a9a408, 0x10fc 0xa3a9a41c, 0x10fd 0xa3a9a430. The genuine pictures exist
only in the PEN-F resource (OLY_E_122_3101, block 1, same icon id space) - that
is the resource to port for the creator preview/LV icon.

The big preview icon is NOT one of these icon-list rows (X): rebinding a normal
row in list 0x1b (0x324 -> 0x326 at 0x611eb5f6), in list 0x1d
(0x611eb8ea/0x611ebf1a) or in the background-id map 0x6129f9ec leaves the picker
frame byte-identical (74d1350b / 634354c1). It is a separate 50x38 picture drawn
at (651,106) by the GUI list viewer (draw 0x60cfa464, branch 0x60cfa92e,
caller 0x60cf2583); for the appended profile rows that draw is skipped entirely.
Its lookup table is still unidentified (I), so this tool binds the strip only.

This tool binds stock E-M1 icons instead of inventing artwork (each target is
decoded from block 1's format-14 icon table before writing):

  GUI 0x36..0x38 Color Profile 1-3 -> 0x326 / 0x226 (stock Custom PM tile: square with C)

Custom is Picture Mode GUI 6, an ordinary square PM tile in the same lists, so
the Color Profile entries match the stock Picture Mode look. The Monochrome
Profile rows (0x39..0x3b) are left stock: the Color Profile port no longer
enables those Picture Modes.

What it changes (all in blob B):
  * first SCP table row 0x1b: three rows (0x36..0x38) are appended with the
    color icon; the 0x39..0x3b rows stay stock. The 0x39-row small/large lists
    are relocated to NEW_FIRST (free 0xff padding) and the descriptor
    pointers/count (0x39 -> 0x3c) are updated. The old lists stay in place,
    unreferenced.
  * SCP icon lists A (0x611ec718/0x611ec9a0) and B (0x611ecf28/0x611ed1a4):
    the 0x36 and 0x39 rows rebound in place.
  * Live Control PM row (0x611fb39c/0x611fb738, 75 rows): the color rows
    0x36..0x38 rebound in place, unless --no-live-control.

Every edit is byte-checked: row value/type, the exact old icon id, the new id
decoding from block 1, and at the end every changed blob byte is accounted for
(reverting the edits and clearing the relocated area must reproduce the stock
blob byte for byte). Blob B is recompressed and must decode back to the edit.

Composition: patch_profile_modes.py edits disjoint bytes of blob B (ring roster
/ text list), so either order works; for the combined build in
patch_color_profile_full.py call icons.patch_main(main) next to
modes.patch_main(main) (it owns the final blob-B recompression), and override
NEW_FIRST if the relocated lists would collide with the editor lift. NEW_FIRST
(default 0x612dd100, clear of patch_profile_modes' 44/47-record ring) can be
overridden from the CLI with --first ADDR or by
assigning the module global before calling patch_main(). The CLI refuses to run
twice (the stock rows are gone after the first run).
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF = 0x60C6C000, 0xC4AFE0
BLOB_END = 0x612F1000
ELEM = 12

# SCP picture-mode icon rows (small, large), 12-byte records.
SCP_LISTS = ((0x611EC718, 0x611EC9A0), (0x611ECF28, 0x611ED1A4))
LIVE_CTRL = (0x611FB39C, 0x611FB738)
LIVE_CTRL_N = 75

# GUI value -> (small old, large old, small new, large new)
COLOR_ICON = (0x326, 0x226)          # Custom Picture Mode (square with C)
BINDINGS = {
    0x36: (0x1154, 0x10F8) + COLOR_ICON,
    0x37: (0x10FF, 0x10F9) + COLOR_ICON,
    0x38: (0x1100, 0x10FA) + COLOR_ICON,
}
SCP_EXPECT = (0x36,)                # the only color profile row in the SCP icon lists

# first SCP table row 0x1b (the PM picker's icon list pair)
FIRST_SMALL, FIRST_LARGE, FIRST_DESC = 0x611EB5B4, 0x611EBBE4, 0x611EF118
FIRST_DESC_STOCK = struct.pack("<HHIII", 0x1B, 0, FIRST_SMALL, FIRST_LARGE, 0x39)
FIRST_COND = 0x611E78F4
FIRST_VALUES = (0x7, 0x0, 0x1, 0x2, 0x5, 0x3, 0x6, 0x14, 0x1C, 0x15, 0x39, 0x3A, 0x3B,
                0x8, 0xA, 0xC, 0xD, 0xE, 0xF, 0x11, 0x12, 0x13, 0x1A, 0x1B, 0x3C,
                0x801, 0x802, 0x9, 0xA01, 0xA02, 0xB, 0xC01, 0xC02, 0xD01, 0xD02,
                0xD03, 0xE01, 0xE02, 0xF01, 0xF02, 0x10, 0x1101, 0x1102, 0x1201,
                0x1202, 0x1301, 0x1302, 0x1A01, 0x1A02, 0x1A03, 0x1B01, 0x1B02,
                0x1B03, 0x3C01, 0x3C02, 0x3F, 0x13F5)
FIRST_ADD = (0x36, 0x37, 0x38)       # rows appended with COLOR_ICON
# Free blob-B tail after patch_profile_modes' ring.  The ring grew from 41 to
# 44 records (47 with --all), so it now ends at 0x612dd090 (0x612dd0cc): the old
# 0x612dd080 default sat 0x10 bytes inside its last record.  0x612dd100 keeps
# 0x70 clear of the 44-record ring and 0x34 of the 47-record one, and the
# 60-row list pair (0x5a0) still ends well before the modes name tables at
# 0x612e2000.
NEW_FIRST = 0x612DD100

# Block 1 format-14 icon table (same constants as patch_xpan_icon.py).
B1_FLASH, BLOB0_OFF, BLOB0_RAM = 0x42400020, 0x7E0, 0xA303D000
BLOB69_OFF, BLOB69_RAM = 0x9F11E0, 0xA373D000


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def _row(g, base, k):
    return struct.unpack_from("<IHHI", g, base - BLOB_B + ELEM * k)


def _edit_list(g, small, large, bindings, name, expect, limit=None):
    """Rebind BINDINGS rows of one {small, large} icon list pair. Returns edits."""
    edits, seen = [], {}
    k = 0
    while limit is None or k < limit:
        vs, ts, is_, _ = _row(g, small, k)
        vl, tl, il, _ = _row(g, large, k)
        if ts != 3 or tl != 3 or vs != vl:
            break
        if vs in bindings:
            os_, ol_, ns, nl = bindings[vs]
            check(is_ == os_ and il == ol_,
                  "%s row for GUI %#x has icons %#x/%#x, expected %#x/%#x"
                  % (name, vs, is_, il, os_, ol_))
            check(vs not in seen, "%s: GUI %#x appears twice" % (name, vs))
            seen[vs] = True
            edits += [(small - BLOB_B + ELEM * k + 6, is_, ns),
                      (large - BLOB_B + ELEM * k + 6, il, nl)]
        k += 1
    check(set(seen) == set(expect),
          "%s: profile rows %s not all present (found %s)"
          % (name, " ".join("%#x" % v for v in sorted(expect)),
             " ".join("%#x" % v for v in sorted(seen))))
    for o, old, new in edits:
        struct.pack_into("<H", g, o, new)
    return edits


def _patch_first(g):
    """Relocate the 0x1b icon list pair and append the color rows 0x36..0x38."""
    desc_o = FIRST_DESC - BLOB_B
    check(bytes(g[desc_o:desc_o + 16]) == FIRST_DESC_STOCK, "first SCP table row 0x1b differs")
    n = 0x39
    small = [bytearray(g[FIRST_SMALL - BLOB_B + ELEM * k:FIRST_SMALL - BLOB_B + ELEM * (k + 1)])
             for k in range(n)]
    large = [bytearray(g[FIRST_LARGE - BLOB_B + ELEM * k:FIRST_LARGE - BLOB_B + ELEM * (k + 1)])
             for k in range(n)]
    check([struct.unpack_from("<I", r)[0] for r in small] == list(FIRST_VALUES),
          "first SCP table 0x1b values differ")
    check([struct.unpack_from("<I", r)[0] for r in large] == list(FIRST_VALUES),
          "first SCP table 0x1b large values differ")
    check(all(struct.unpack_from("<H", r, 4)[0] == 3 for r in small + large),
          "first SCP table 0x1b has a non-icon row")
    edits = []
    for k, v in enumerate(FIRST_VALUES):
        if v in BINDINGS:
            os_, ol_, ns, nl = BINDINGS[v]
            for rows, base, old, new in ((small, FIRST_SMALL, os_, ns),
                                         (large, FIRST_LARGE, ol_, nl)):
                got = struct.unpack_from("<H", rows[k], 6)[0]
                check(got == old, "first SCP table row %#x has icon %#x, expected %#x"
                      % (v, got, old))
                edits.append((base - BLOB_B + ELEM * k + 6, old, new))
                struct.pack_into("<H", rows[k], 6, new)
    for v in FIRST_ADD:
        check(v not in FIRST_VALUES, "first SCP table already has row %#x" % v)
        small.append(struct.pack("<IHHI", v, 3, COLOR_ICON[0], FIRST_COND))
        large.append(struct.pack("<IHHI", v, 3, COLOR_ICON[1], FIRST_COND))
    new_small, new_large = b"".join(small), b"".join(large)
    size = len(new_small) + len(new_large)
    check(set(g[NEW_FIRST - BLOB_B:NEW_FIRST - BLOB_B + size]) == {0xFF},
          "first-table relocation area is not free 0xff padding")
    g[NEW_FIRST - BLOB_B:NEW_FIRST - BLOB_B + len(new_small)] = new_small
    g[NEW_FIRST - BLOB_B + len(new_small):NEW_FIRST - BLOB_B + size] = new_large
    for eo, old, new in edits:
        struct.pack_into("<H", g, eo, new)
    desc = struct.pack("<HHIII", 0x1B, 0, NEW_FIRST, NEW_FIRST + len(new_small), len(small))
    g[desc_o:desc_o + 16] = desc
    print("  first SCP table 0x1b: %d -> %d rows at %#x (0x36..0x38 added)"
          % (n, len(small), NEW_FIRST))
    return edits, size


def patch_main(main, live_control=True):
    """Main block -> main block with the profile icons bound in blob B."""
    m = bytearray(main)
    bsz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    stored = bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + bsz])
    g0 = olycompress.unpack(m, BLOB_B_OFF)
    check(olycompress.pack(g0) == stored, "blob B does not recompress identically")
    g = bytearray(g0)
    edits = []
    for small, large in SCP_LISTS:
        edits += _edit_list(g, small, large, BINDINGS, "SCP icon list %#x" % small, SCP_EXPECT)
        print("  SCP icon list %#x/%#x: %d rows rebound" % (small, large, 2))
    if live_control:
        check(struct.unpack_from("<H", g, 0x611FE03E - BLOB_B)[0] == LIVE_CTRL_N,
              "Live Control PM row count differs")
        edits += _edit_list(g, LIVE_CTRL[0], LIVE_CTRL[1], BINDINGS, "Live Control",
                            tuple(BINDINGS), limit=LIVE_CTRL_N)
        print("  Live Control PM row %#x/%#x: 6 rows rebound" % LIVE_CTRL)
    first_edits, first_size = _patch_first(g)
    # every changed byte must be one of the edits or the relocated area
    back = bytearray(g)
    for o, old, _ in edits + first_edits:
        struct.pack_into("<H", back, o, old)
    back[FIRST_DESC - BLOB_B:FIRST_DESC - BLOB_B + 16] = g0[FIRST_DESC - BLOB_B:FIRST_DESC - BLOB_B + 16]
    back[NEW_FIRST - BLOB_B:NEW_FIRST - BLOB_B + first_size] = b"\xff" * first_size
    check(bytes(back) == g0, "blob changed outside the accounted edits")
    c = olycompress.pack(bytes(g))
    check(len(c) <= off(BLOB_END) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + bsz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < bsz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(bytes(m), BLOB_B_OFF) == bytes(g),
          "recompressed blob B does not decode to the edit")
    print("  blob B %#x -> %#x" % (bsz, len(c)))
    return bytes(m)


def check_icons(block1):
    """Require every bound icon to be a real format-14 picture in block 1."""
    blobs = [(BLOB0_RAM, olycompress.unpack(block1, BLOB0_OFF)),
             (BLOB69_RAM, olycompress.unpack(block1, BLOB69_OFF))]
    table = struct.unpack_from("<I", blobs[0][1], 16)[0]

    def at(a, n):
        for ram, data in blobs:
            if ram <= a and a + n <= ram + len(data):
                return data[a - ram:a - ram + n]
        return None

    ids = sorted({i for b in BINDINGS.values() for i in b[2:]})
    for i in ids:
        p = struct.unpack("<I", at(table + 4 * i, 4))[0]
        desc = at(p, 24)
        check(desc is not None, "icon %#x descriptor is outside the loaded icon blobs" % i)
        f, w, h, depth, _, size, dp, _ = struct.unpack("<4HIIII", desc)
        check(f == 14 and depth == 8 and 0 <= p - (dp + size) < 4,
              "icon %#x is not a format-14 picture (fmt %d)" % (i, f))
        check((w, h) == (50, 38) or (w, h) == (64, 48),
              "icon %#x is %dx%d, not a PM icon size" % (i, w, h))
        check(at(dp, size) is not None, "icon %#x picture data is not loaded" % i)
        print("  icon %#x: %dx%d, %d bytes OK" % (i, w, h, size))


def main(argv):
    global NEW_FIRST
    args = [a for a in argv if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__)
        return 1
    if "--first" in argv:
        pos = argv.index("--first")
        check(pos + 1 < len(argv), "--first needs an address")
        NEW_FIRST = int(argv[pos + 1], 0)
        check(0x60C6C000 <= NEW_FIRST < 0x612F1000, "--first must be inside blob B")
        args = [a for i, a in enumerate(argv) if not a.startswith("--") and i != pos + 1]
    src, dst = args[0], args[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390 and b0["info"]["flags"] == 0x100,
          "first block is not the E-M1 III main code block")
    if len(blocks) > 1:
        check_icons(blocks[1]["plain"])
    new_main = patch_main(b0["plain"], "--no-live-control" not in argv)
    ver = None
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
        check(0 < ver <= 0x9999 and all(((ver >> s) & 0xf) <= 9 for s in (0, 4, 8, 12)),
              "--version must be BCD, e.g. 0x1720")
    out = bytearray()
    for i, b in enumerate(blocks):
        plain = new_main if i == 0 else b["plain"]
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            check(struct.unpack_from("<H", head, 16)[0] == struct.unpack_from("<H", tail, 16)[0],
                  "main block head/tail versions differ")
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    if "--report" in argv:
        print("  file bytes changed: %d" % sum(1 for x, y in zip(fw, out) if x != y))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
