#!/usr/bin/env python3
"""Remove one ART filter family from the camera UI (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_remove.py IN.BIN OUT.BIN \
      [--gui 0x0e] [--version 0x1715]

Removes every row of one ART family (default 0x0e, Diorama I/II) from the same
tables patch_art_prune.py maintains, compacting each list in place:

  * ART select screen roster 0x611cdeec (32 x 16 B) and entry table
    0x60fb8738 (32 x 28 B), with the four / three CMP bounds;
  * main Picture Mode list 0x6129f4c4 (descriptor count 0x6129f83c);
  * selection map 0x6129f8b4 (CMP bound 0x60eca403);
  * the three Live Control PM lists (descriptor counts);
  * the two SCP Picture Mode icon lists (master count 0x611ef284);
  * the PM option list 0x611c9ef2 (count 0x611ca400) that the Picture Mode
    Settings model copies at boot.

The Picture Mode validator (0x6f) is deliberately left intact: the SCP sub
dial walks its main records, and removing an entry makes the dial wrap at the
hole. It is not needed for hiding the filter from the menus.

The Picture Mode Settings row loop is also hooked (stub at 0x600df100): a row
whose setting id is no longer in the row table is skipped instead of drawn as
an empty row.

Name lists, language strings, validators of the removed filter and its image
settings stay in place: the filter keeps its job key and look but cannot be
selected from the UI. Stock only; refuses a non-1.6 input, a bad block
checksum, or unexpected bytes. Nothing is flashed.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw     # noqa: E402
import modcore   # noqa: E402

BASE = 0x60021020

# ART select screen
ART_ROSTER = 0x611cdeec
ART_ROSTER_COUNT = 32
ART_ROSTER_STRIDE = 16
ART_ENTRY_TABLE = 0x60fb8738
ART_ENTRY_STRIDE = 28
BOUND_SITES = [0x60dfbcdb, 0x60dfbe7c, 0x60dfbf02, 0x60dfc0e9]
BOUND_STOCK = bytes([0xaf, 0x20])   # cmp 32,d3
ENTRY_BOUND_SITES = [0x60d49f6b, 0x60d49fe3, 0x60d4a05c]
ENTRY_BOUND_STOCK = bytes([0xaa, 0x1f])   # cmp 31,d2

# Picture Mode tables
MAIN_PM_ROWS = 0x6129f4c4
MAIN_PM_COUNT = 64
MAIN_PM_DESC = 0x6129f83c
SEL_MAP = 0x6129f8b4
SEL_MAP_COUNT = 42
SEL_MAP_BOUND = 0x60eca403
SEL_MAP_BOUND_STOCK = bytes([0xaf, 0x2a])   # cmp 42,d3
LIVE_PM = (0x611aeddc, 0x6120628c, 0x61287a40)
LIVE_COUNT = 54
LIVE_DESC_DELTA = 0x93c
SCP_MASTER = 0x611ef284
SCP_ICON_LISTS = (0x611ec718, 0x611ec9a0)
SCP_COUNT = 54
RING_ROSTER = 0x611cedb8
RING_COUNT = 41
RING_COUNT_SITES = (0x60df744e, 0x60df7462, 0x60df7556, 0x60df76af, 0x60df775e)  # mov/cmp 41
RING_COUNT_STOCK = bytes([0x29])              # low byte of the 2-byte MOV
SCP2_MASTER = 0x611efc10                      # {0x22, small, large, count}
SCP2_ICON_LISTS = (0x611ecf28, 0x611ed1a4)
SCP2_COUNT = 53
# Custom menu D1 -> Picture Mode Settings: 40 rows {setting id, type, label, cond}
# and a 40-row map, described at 0x612660e8 (rows count at +2) and 0x61266a20.
PM_SET_ROWS = 0x61265b44
PM_SET_MAP = 0x61266740
PM_SET_COUNT = 40
PM_SET_ROWS_COUNT_SITE = 0x612660ea
PM_SET_MAP_COUNT_SITE = 0x61266a22
PM_SET_ROW_STRIDE = 12
PM_SET_MAP_STRIDE = 8
# The PM option list the Picture Mode Settings model copies at boot:
# 40 x u16 at 0x611c9ef2, count at 0x611ca400. The model's per-item update
# queries every id of this list against the row table above.
PM_OPT_LIST = 0x611c9ef2
PM_OPT_COUNT = 40
PM_OPT_COUNT_SITE = 0x611ca400
ROW_STRIDE = 12
PM_SET_MAP_STRIDE = 8
ROW_FMT = "<IHHI"

# Code: a Picture Mode Settings row whose setting id is no longer in the row
# table is skipped instead of drawn as an empty row. After the row lookup
# 0x60e08efa returns (call at 0x60eb45a6), d3 holds the index its scan reached in
# the id list: the matching row index, or the list count when nothing matched
# (the lookup restores d2/d3 itself, so no found flag of its own is visible
# here). The 8 bytes at 0x60eb45ad are redirected to a stub: on a miss it jumps
# to the loop continue block 0x60eb4645, otherwise it replays the five
# overwritten instructions, does the virtual call at 0x60eb45b5 itself (a1 =
# method) and resumes at 0x60eb45ba. Jumps use mov target,aN / jmp (aN): a0 is
# dead on the miss path, a1 after the call.
# The validator keeps its 26 entries (the SCP dial walks them). Diorama's main
# record is repointed at the previous entry so the slot still resolves but
# applies a neighbour instead: no wrap at the hole and no Diorama.
VALIDATOR_REC = 0x604da7bc
VALIDATOR_MAIN = 0x604bc4f4
VALIDATOR_ALT = 0x604ae834
VALIDATOR_COUNT = 26
VALIDATOR_ELEM = 0x40

DEFAULT_GUI = 0x0e   # Diorama I/II


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def pm_gui(v):
    """GUI of a Picture Mode list value (variant<<8 | GUI for multi-variant rows)."""
    return v if v <= 0xff else (v >> 8) & 0xff


def scp_gui(v):
    """GUI of an SCP icon row (variant << 16 | GUI)."""
    return v & 0xffff


def compact(img, base, count, keep, stride=ROW_STRIDE):
    """Keep rows of the list at BASE in place, return the new count."""
    rows = [bytes(img[base - BASE + stride * i:base - BASE + stride * (i + 1)])
            for i in range(count)]
    kept = [r for r in rows if keep(struct.unpack_from("<I", r, 0)[0])]
    check(len(kept) < count, "list %#x has nothing to remove" % base)
    for i, r in enumerate(kept):
        o = base - BASE + stride * i
        img[o:o + stride] = r
    return len(kept)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    gui = int(argv[argv.index("--gui") + 1], 0) if "--gui" in argv else DEFAULT_GUI
    version = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None

    fw = open(src, "rb").read()
    check(len(fw) == modcore.STOCK_SIZE, "not the official 1.6 file size")
    check(hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256, "not the official 1.6 file")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    img = bytearray(modcore.runtime_image(blocks[0]["plain"]))

    # ART roster + entry table.
    fam = None
    for i in range(12):
        g, f = struct.unpack_from("<II", img, 0x611d6a44 - BASE + 8 * i)
        if g == gui:
            fam = f
    check(fam is not None, "GUI %#x has no family-map entry" % gui)
    roster = [struct.unpack_from("<4I", img, ART_ROSTER - BASE + ART_ROSTER_STRIDE * i)
              for i in range(ART_ROSTER_COUNT)]
    names = {r[3] for r in roster if r[2] == fam}
    check(names, "no roster rows for family %#x" % fam)
    kept = [i for i in range(ART_ROSTER_COUNT) if roster[i][2] != fam]
    check(len(kept) < ART_ROSTER_COUNT, "roster has nothing to remove")
    for j, i in enumerate(kept):
        o = ART_ROSTER - BASE + ART_ROSTER_STRIDE * j
        img[o:o + ART_ROSTER_STRIDE] = img[ART_ROSTER - BASE + ART_ROSTER_STRIDE * i:
                                          ART_ROSTER - BASE + ART_ROSTER_STRIDE * (i + 1)]
    n = len(kept)
    for site in BOUND_SITES:
        check(bytes(img[site - BASE:site - BASE + 2]) == BOUND_STOCK,
              "bound site %#x is %s, not cmp 32,d3" % (site, bytes(img[site - BASE:site - BASE + 2]).hex()))
        img[site - BASE + 1] = n
    print("  ART roster          %d -> %d rows (family %#x)" % (ART_ROSTER_COUNT, n, fam))

    kept_entries = [i for i in range(ART_ROSTER_COUNT)
                    if struct.unpack_from("<I", img, ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * i)[0] not in names]
    check(len(kept_entries) < ART_ROSTER_COUNT, "entry table has nothing to remove")
    for j, i in enumerate(kept_entries):
        o = ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * j
        img[o:o + ART_ENTRY_STRIDE] = img[ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * i:
                                          ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * (i + 1)]
    for site in ENTRY_BOUND_SITES:
        check(bytes(img[site - BASE:site - BASE + 2]) == ENTRY_BOUND_STOCK,
              "entry bound site %#x differs" % site)
        img[site - BASE + 1] = len(kept_entries) - 1
    print("  ART entry table     %d -> %d rows" % (ART_ROSTER_COUNT, len(kept_entries)))

    # Main Picture Mode list.
    n = compact(img, MAIN_PM_ROWS, MAIN_PM_COUNT, lambda v: pm_gui(v) != gui)
    w0 = struct.unpack_from("<I", img, MAIN_PM_DESC - BASE)[0]
    check(w0 == MAIN_PM_COUNT << 16, "main PM descriptor count differs")
    struct.pack_into("<I", img, MAIN_PM_DESC - BASE, n << 16)
    print("  main PM rows        %d -> %d" % (MAIN_PM_COUNT, n))

    # Selection map.
    n = compact(img, SEL_MAP, SEL_MAP_COUNT, lambda v: pm_gui(v) != gui, stride=8)
    check(bytes(img[SEL_MAP_BOUND - BASE:SEL_MAP_BOUND - BASE + 2]) == SEL_MAP_BOUND_STOCK,
          "selection-map bound differs")
    img[SEL_MAP_BOUND - BASE + 1] = n
    print("  selection map       %d -> %d" % (SEL_MAP_COUNT, n))

    # Live Control PM lists.
    for base in LIVE_PM:
        n = compact(img, base, LIVE_COUNT, lambda v: pm_gui(v) != gui)
        desc = base + LIVE_DESC_DELTA
        sid, count, lst, extra, n2, second = struct.unpack_from("<HHIHHI", img, desc - BASE)
        check((sid, count, lst, extra) == (0x6f, LIVE_COUNT, base, 0x010d),
              "Live PM descriptor %#x differs" % desc)
        struct.pack_into("<H", img, desc - BASE + 2, n)
        print("  live PM %#010x    %d -> %d" % (base, LIVE_COUNT, n))

    # SCP Picture Mode icon lists.
    ident, small, large, count = struct.unpack_from("<4I", img, SCP_MASTER - BASE)
    check((ident, small, large, count) == (0x22, SCP_ICON_LISTS[0], SCP_ICON_LISTS[1], SCP_COUNT),
          "SCP master record differs")
    for base in SCP_ICON_LISTS:
        n = compact(img, base, SCP_COUNT, lambda v: scp_gui(v) != gui)
        print("  SCP icons %#010x  %d -> %d" % (base, SCP_COUNT, n))
    struct.pack_into("<I", img, SCP_MASTER - BASE + 12, n)

    # SCP picker ring roster and its second icon-table pair.
    n = compact(img, RING_ROSTER, RING_COUNT, lambda v: pm_gui(v) != gui, stride=20)
    for site in RING_COUNT_SITES:
        check(img[site - BASE + 1:site - BASE + 2] == RING_COUNT_STOCK,
              "ring count site %#x differs" % site)
        img[site - BASE + 1] = n
    print("  SCP ring roster     %d -> %d rows" % (RING_COUNT, n))
    ident, small, large, count = struct.unpack_from("<4I", img, SCP2_MASTER - BASE)
    check((ident, small, large, count) == (0x22, SCP2_ICON_LISTS[0], SCP2_ICON_LISTS[1], SCP2_COUNT),
          "second SCP master record differs")
    for base in SCP2_ICON_LISTS:
        n = compact(img, base, SCP2_COUNT, lambda v: scp_gui(v) != gui)
        print("  SCP icons 2 %#010x %d -> %d" % (base, SCP2_COUNT, n))
    struct.pack_into("<I", img, SCP2_MASTER - BASE + 12, n)

    # Custom menu D1 -> Picture Mode Settings: the family's ONOFF rows and map.
    onoff = {r[1] for r in roster if r[2] == fam}
    n = compact(img, PM_SET_ROWS, PM_SET_COUNT, lambda v: v not in onoff, stride=PM_SET_ROW_STRIDE)
    check(struct.unpack_from("<H", img, PM_SET_ROWS_COUNT_SITE - BASE)[0] == PM_SET_COUNT,
          "Picture Mode Settings row count differs")
    struct.pack_into("<H", img, PM_SET_ROWS_COUNT_SITE - BASE, n)
    n2 = compact(img, PM_SET_MAP, PM_SET_COUNT, lambda v: v not in onoff, stride=PM_SET_MAP_STRIDE)
    check(n2 == n, "map kept %d rows, rows kept %d" % (n2, n))
    check(struct.unpack_from("<H", img, PM_SET_MAP_COUNT_SITE - BASE)[0] == PM_SET_COUNT,
          "Picture Mode Settings map count differs")
    struct.pack_into("<H", img, PM_SET_MAP_COUNT_SITE - BASE, n2)
    print("  Picture Mode Settings %d -> %d rows (ONOFF %s)" % (PM_SET_COUNT, n, ", ".join("%#x" % s for s in sorted(onoff))))

    # PM option list: the model's item list, so no unresolved row is queried at all.
    vals = [struct.unpack_from("<H", img, PM_OPT_LIST - BASE + 2 * i)[0] for i in range(PM_OPT_COUNT)]
    kept = [v for v in vals if v not in onoff]
    check(len(kept) < PM_OPT_COUNT, "PM option list has nothing to remove")
    for i, v in enumerate(kept):
        struct.pack_into("<H", img, PM_OPT_LIST - BASE + 2 * i, v)
    check(struct.unpack_from("<I", img, PM_OPT_COUNT_SITE - BASE)[0] == PM_OPT_COUNT,
          "PM option count differs")
    struct.pack_into("<I", img, PM_OPT_COUNT_SITE - BASE, len(kept))
    print("  PM option list      %d -> %d entries" % (PM_OPT_COUNT, len(kept)))


    # Repoint Diorama's validator main record at the previous entry.
    alts = [struct.unpack_from("<I", img, VALIDATOR_ALT - BASE + 4 * i)[0]
            for i in range(VALIDATOR_COUNT)]
    check(alts.count(gui) == 1, "validator has %d entries for GUI %#x" % (alts.count(gui), gui))
    idx = alts.index(gui)
    check(idx > 0, "Diorama is validator entry 0")
    o = VALIDATOR_MAIN - BASE + VALIDATOR_ELEM * idx
    prev = bytes(img[o - VALIDATOR_ELEM:o])
    img[o:o + VALIDATOR_ELEM] = prev
    print("  PM validator        entry %d (GUI %#x) now uses entry %d's record" % (idx, gui, idx - 1))

    main = modcore.rebuild_main(blocks[0]["plain"], img)
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and version is not None:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tail, 16, version)
        out += olyfw.build_block(bytes(head), main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    open(dst, "wb").write(out)
    again = olyfw.unpack_blocks(out)
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
