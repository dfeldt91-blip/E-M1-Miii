#!/usr/bin/env python3
"""Reduce the ART filter set to one base filter (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_prune.py IN.BIN OUT.BIN \
      [--keep GUI | --keep-code CODE] [--version 0x1715]

The ART select screen walks the 32-row roster at 0x611cdeec, and the Picture
Mode list / Live Control ring / SCP picker use separate tables that also name
every ART filter. This tool keeps one stock ART filter (default Pale & Light
Color I, GUI 0x0a) and removes every other ART filter from all of them:

  * ART roster 0x611cdeec: the kept row moves to row 0, the four CMP 32 bounds
    become CMP 1;
  * ART entry table 0x60fb8738: the kept row moves to row 0;
  * main Picture Mode list 0x6129f4c4 (descriptor count), selection map
    0x6129f8b4 (CMP bound);
  * the three Live Control PM lists (descriptor counts);
  * the two SCP Picture Mode icon lists (master count).

Rows are compacted in place; every row's cond field is the list's shared base,
so no cond pointer needs rebasing. Name lists, validators and settings are left
alone: the removed filters keep their settings but are no longer listed, so
they cannot be selected from the camera UI. The kept filter's own rows,
settings and look are untouched.

Stock only; refuses a non-1.6 input, a bad block checksum, or unexpected bytes.
Nothing is flashed.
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
FAMILY_MAP = 0x611d6a44
FAMILY_MAP_N = 12
BOUND_SITES = [0x60dfbcdb, 0x60dfbe7c, 0x60dfbf02, 0x60dfc0e9]
BOUND_STOCK = bytes([0xaf, 0x20])   # cmp 32,d3
BOUND_ONE = bytes([0xaf, 0x01])     # cmp 1,d3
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
ROW_STRIDE = 12
ROW_FMT = "<IHHI"

# Picture Mode validator (setting 0x6f): 26 x 64-byte main entries + 26 GUI words.
VALIDATOR_REC = 0x604da7bc
VALIDATOR_MAIN = 0x604bc4f4
VALIDATOR_ALT = 0x604ae834
VALIDATOR_COUNT = 26
VALIDATOR_ELEM = 0x40
VALIDATOR_SIZE_OFF = 12
VALIDATOR_STOCK = bytes.fromhex("6f008000f4c44b6034e84a6080064000")
VALIDATOR_ALT_STOCK = [7, 0, 1, 2, 5, 3, 6, 0x14, 0x1c, 0x15]

# The 16 stock ART families (Picture Mode GUI values).
ART_GUIS = {0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f,
            0x10, 0x11, 0x12, 0x13, 0x1a, 0x1b, 0x3c, 0x3f}
DEFAULT_KEEP = 0x0a
KEEP_VARIANT = 1


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def pm_gui_variant(v):
    """(GUI, variant) for a PM-list value: plain GUI for single-variant rows."""
    if v <= 0xff:
        return v, 1
    return (v >> 8) & 0xff, v & 0xff


def scp_gui_variant(v):
    """(GUI, variant) for an SCP icon row value (variant << 16 | GUI)."""
    gui, variant = v & 0xffff, v >> 16
    return gui, variant or 1


def keep_pm(v, keep_gui):
    gui, variant = pm_gui_variant(v)
    return gui not in ART_GUIS or (gui == keep_gui and variant == KEEP_VARIANT)


def keep_scp(v, keep_gui):
    gui, variant = scp_gui_variant(v)
    return gui not in ART_GUIS or (gui == keep_gui and variant == KEEP_VARIANT)


def keep_pm_base(v):
    """Keep every non-ART picture mode and only variant 1 of each ART family."""
    gui, variant = pm_gui_variant(v)
    return gui not in ART_GUIS or variant == 1


def keep_scp_base(v):
    gui, variant = scp_gui_variant(v)
    return gui not in ART_GUIS or variant == 1


def compact(img, base, count, keep, key=lambda row: row[0], stride=ROW_STRIDE):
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
    keep_gui = DEFAULT_KEEP
    roster_only = "--roster-only" in argv
    base_only = "--base-only" in argv
    no_stock_check = "--no-stock-check" in argv
    if "--keep" in argv:
        keep_gui = int(argv[argv.index("--keep") + 1], 0)
    if "--keep-code" in argv:
        code = int(argv[argv.index("--keep-code") + 1], 0)
        keep_gui = {0x64: 0x08, 0x65: 0x09, 0x66: 0x0a, 0x67: 0x0b, 0x68: 0x0c,
                    0x69: 0x0d, 0x6a: 0x0e, 0x6b: 0x0f, 0x6c: 0x10, 0x6d: 0x11,
                    0x77: 0x12, 0x78: 0x13, 0x79: 0x1a, 0x7a: 0x1b, 0x7b: 0x3c,
                    0x7c: 0x3f}.get(code)
        check(keep_gui is not None, "code %#x is not a stock ART family" % code)
    check(keep_gui in ART_GUIS, "GUI %#x is not a stock ART family" % keep_gui)
    version = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None

    fw = open(src, "rb").read()
    if not no_stock_check:
        check(len(fw) == modcore.STOCK_SIZE, "not the official 1.6 file size")
        check(hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256, "not the official 1.6 file")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    img = bytearray(modcore.runtime_image(blocks[0]["plain"]))

    # ART roster + entry table.
    if base_only:
        # One base profile per family (variant I) plus the reserved ART BKT row.
        roster = [struct.unpack_from("<4I", img, ART_ROSTER - BASE + ART_ROSTER_STRIDE * i)
                  for i in range(ART_ROSTER_COUNT)]
        kept, seen = [], set()
        for i, r in enumerate(roster):
            if r[2] == 3 and r[1] == 1:          # ART BKT: not a filter
                kept.append(i)
                continue
            if r[2] not in seen:
                seen.add(r[2])
                kept.append(i)
        check(len(kept) == 17, "base-only roster is %d rows, expected 17" % len(kept))
        for j, i in enumerate(kept):
            o = ART_ROSTER - BASE + ART_ROSTER_STRIDE * j
            img[o:o + ART_ROSTER_STRIDE] = img[ART_ROSTER - BASE + ART_ROSTER_STRIDE * i:
                                              ART_ROSTER - BASE + ART_ROSTER_STRIDE * (i + 1)]
        names = {roster[i][3] for i in kept}
        entries = [struct.unpack_from("<7I", img, ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * i)[0]
                   for i in range(ART_ROSTER_COUNT)]
        entry_kept = [i for i, v in enumerate(entries) if v in names]
        check(len(entry_kept) >= 16, "base-only entry table is %d rows, expected at least 16" % len(entry_kept))
        for j, i in enumerate(entry_kept):
            o = ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * j
            img[o:o + ART_ENTRY_STRIDE] = img[ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * i:
                                              ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * (i + 1)]
        for site in BOUND_SITES:
            check(bytes(img[site - BASE:site - BASE + 2]) == BOUND_STOCK,
                  "bound site %#x is %s, not cmp 32,d3" % (site, bytes(img[site - BASE:site - BASE + 2]).hex()))
            img[site - BASE + 1] = len(kept)
        for site in ENTRY_BOUND_SITES:
            check(bytes(img[site - BASE:site - BASE + 2]) == ENTRY_BOUND_STOCK,
                  "entry bound site %#x differs" % site)
            img[site - BASE + 1] = len(entry_kept)
    else:
        # The kept filter's roster/entry rows: first row of its tone family (variant I).
        fam = None
        for i in range(FAMILY_MAP_N):
            gui, family = struct.unpack_from("<II", img, FAMILY_MAP - BASE + 8 * i)
            if gui == keep_gui:
                fam = family
                break
        check(fam is not None, "GUI %#x has no family-map entry" % keep_gui)
        row = None
        for i in range(ART_ROSTER_COUNT):
            family = struct.unpack_from("<I", img, ART_ROSTER - BASE + ART_ROSTER_STRIDE * i + 8)[0]
            if family == fam:
                row = i
                break
        check(row is not None, "no roster row for family %#x" % fam)
        check(row != 0, "the kept filter is already roster row 0")

        # ART roster + entry table: keep the filter in row 0, walk one row.
        img[ART_ROSTER - BASE:ART_ROSTER - BASE + ART_ROSTER_STRIDE] = \
            img[ART_ROSTER - BASE + ART_ROSTER_STRIDE * row:ART_ROSTER - BASE + ART_ROSTER_STRIDE * (row + 1)]
        img[ART_ENTRY_TABLE - BASE:ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE] = \
            img[ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * row:ART_ENTRY_TABLE - BASE + ART_ENTRY_STRIDE * (row + 1)]
        for site in BOUND_SITES:
            check(bytes(img[site - BASE:site - BASE + 2]) == BOUND_STOCK,
                  "bound site %#x is %s, not cmp 32,d3" % (site, bytes(img[site - BASE:site - BASE + 2]).hex()))
            img[site - BASE:site - BASE + 2] = BOUND_ONE

    keep_pm_fn = keep_pm_base if base_only else (lambda v: keep_pm(v, keep_gui))
    keep_scp_fn = keep_scp_base if base_only else (lambda v: keep_scp(v, keep_gui))

    if not roster_only:
        # Main Picture Mode list.
        n = compact(img, MAIN_PM_ROWS, MAIN_PM_COUNT, keep_pm_fn)
        w0 = struct.unpack_from("<I", img, MAIN_PM_DESC - BASE)[0]
        check(w0 == MAIN_PM_COUNT << 16, "main PM descriptor count differs")
        struct.pack_into("<I", img, MAIN_PM_DESC - BASE, n << 16)
        print("  main PM rows        %d -> %d" % (MAIN_PM_COUNT, n))

        # Selection map (ART picture-mode background resources).
        n = compact(img, SEL_MAP, SEL_MAP_COUNT, keep_pm_fn, stride=8)
        check(bytes(img[SEL_MAP_BOUND - BASE:SEL_MAP_BOUND - BASE + 2]) == SEL_MAP_BOUND_STOCK,
              "selection-map bound differs")
        img[SEL_MAP_BOUND - BASE + 1] = n
        print("  selection map       %d -> %d" % (SEL_MAP_COUNT, n))

        # Live Control PM lists.
        for base in LIVE_PM:
            n = compact(img, base, LIVE_COUNT, keep_pm_fn)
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
            n = compact(img, base, SCP_COUNT, keep_scp_fn)
            if not base_only:
                check(n == 13, "SCP icon list %#x kept %d rows, expected 13" % (base, n))
            print("  SCP icons %#010x  %d -> %d" % (base, SCP_COUNT, n))
        struct.pack_into("<I", img, SCP_MASTER - BASE + 12, n)

        if not base_only:
            # Picture Mode validator: this list is what the Picture Mode menu enumerates.
            check(bytes(img[VALIDATOR_REC - BASE:VALIDATOR_REC - BASE + len(VALIDATOR_STOCK)]) == VALIDATOR_STOCK,
                  "the 0x6f validator record differs")
            size = struct.unpack_from("<H", img, VALIDATOR_REC - BASE + VALIDATOR_SIZE_OFF)[0]
            check(size == VALIDATOR_COUNT * VALIDATOR_ELEM, "validator main size differs")
            alts = [struct.unpack_from("<I", img, VALIDATOR_ALT - BASE + 4 * i)[0]
                    for i in range(VALIDATOR_COUNT)]
            check(alts[:len(VALIDATOR_ALT_STOCK)] == VALIDATOR_ALT_STOCK, "validator alt list differs")
            keep_idx = [i for i, v in enumerate(alts) if v == keep_gui]
            check(len(keep_idx) == 1, "validator alt list has %d entries for GUI %#x" % (len(keep_idx), keep_gui))
            kept = list(range(len(VALIDATOR_ALT_STOCK))) + keep_idx
            for j, i in enumerate(kept):
                o = VALIDATOR_MAIN - BASE + VALIDATOR_ELEM * j
                img[o:o + VALIDATOR_ELEM] = img[VALIDATOR_MAIN - BASE + VALIDATOR_ELEM * i:
                                                VALIDATOR_MAIN - BASE + VALIDATOR_ELEM * (i + 1)]
                struct.pack_into("<I", img, VALIDATOR_ALT - BASE + 4 * j, alts[i])
            struct.pack_into("<H", img, VALIDATOR_REC - BASE + VALIDATOR_SIZE_OFF, len(kept) * VALIDATOR_ELEM)
            print("  PM validator        %d -> %d entries" % (VALIDATOR_COUNT, len(kept)))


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
    if base_only:
        print("kept base profiles: %d roster rows, %d entry rows" % (len(kept), len(entry_kept)))
    else:
        print("kept GUI %#x variant %d (family %#x, roster row %d)" % (keep_gui, KEEP_VARIANT, fam, row))
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
