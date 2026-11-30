#!/usr/bin/env python3
"""Build a one-new-entry Art Filter visibility diagnostic (E-M1 Mark III 1.6).

  python3 tools/patch_art_new_entry.py IN.BIN OUT.BIN [--version 0x1808]

This adds exactly one named entry, NEW ENTRY, in the unused Soft Focus II slot
(job key 0x01020065). It reuses the proven primary chain 0x6038497a and the
Bleach Bypass I curve 0x603df36e, so the look is monochrome and no variant-III
secondary-range patch is needed.

It starts from the v3 insertion logic in tools/patch_art_clones.py, fixes its
normal Picture Mode record format (stock rows there are type-4 text records,
not type-3 icon records), then also extends the SCP/Live-Control resources that
v3 did not touch:

  * second SCP icon pair   0x611ecf28 / 0x611ed1a4  (row 0x611efc08)
  * SCP label lists        0x611ec244 / 0x611ecc28 / 0x611ed420
  * Live Control icons     0x611fb39c / 0x611fb738  (row 0x611fe03c)

It also extends the hidden 1-based SID enumerator at `0x61067a6c` and its loop
bound at `0x60d78d81`; without those, the GUI rejects selection index 48 and
cannot resolve a new name. Finally it relocates and extends the hidden 32-entry
Art value enumerator at `0x611cdeec` and the 37-entry setting->SCP map at
`0x611c22b8`, raising their counts to 33 and 38.

This is a diagnostic, not a finished look pack: its purpose is to answer one
question — does a genuinely new named Art Filter row become visible when every
known parallel resource list and the hidden SID enumerator are extended? The
stock 32 names and 54/64/75 stock rows are preserved; only one row is added to
each list.

The input must be the official 1.6 firmware. Nothing here flashes anything.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import patch_art_clones as pc  # noqa: E402

BLOB_B = pc.BLOB_B

CLONE = dict(
    name="NEW ENTRY", code=0x65, variant=2,
    sv=0x005a001, sid=0xf1f, pmv=0x00000902, scp=0x00020009,
    curve=0x603df36e, chain_table="prim", chain_resid=0x0102005a,
    chain_handler=pc.PRIM_CHAIN_HANDLER,
    pmi=0x1158, si=0x1158, li=0x1132, bg=0x014a,
)

# The one added entry is variant II, so the secondary-chain upper bound must
# stay at its stock value. patch_main_tables() still performs its full dispatch
# self-check with the unchanged range.
pc.CLONES = [CLONE]
pc.N = 1
pc.SEC_CHAIN_UPPER_NEW = pc.SEC_CHAIN_UPPER_STOCK

# Resource addresses that v3 patched elsewhere, or that need no change.
SCP_TEXT_HEAD = 0x611e78f4
LC_ICON_COND = 0x611faf48

SECOND_SMALL = 0x611ecf28
SECOND_LARGE = 0x611ed1a4
SECOND_COUNT = 0x35
SECOND_ROW = 0x611efc08
SECOND_PTR_A = 0x611efc14
SECOND_PTR_B = 0x611efc18
SECOND_CNT = 0x611efc1c

TEXT_244 = 0x611ec244
TEXT_244_COUNT = 0x44
TEXT_244_DESCS = (0x611ef13c, 0x611ef1a4)

TEXT_CC28 = 0x611ecc28
TEXT_CC28_COUNT = 0x40
TEXT_CC28_DESC = 0x611ef2a8

TEXT_D420 = 0x611ed420
TEXT_D420_COUNT = 0x2a
TEXT_D420_DESC = 0x611efc34

LC_SMALL = 0x611fb39c
LC_LARGE = 0x611fb738
LC_COUNT = 0x4b
LC_DESC = 0x611fe03c

# Hidden 1-based SID enumerator consumed by 0x60d78d72. Stock accepts indices
# 1..47: 16 normal profiles plus 31 named Art Filters. ART BKT is not in this
# table, so the first new named Art entry is index 48.
SID_ENUM_BASE = 0x61067a6c
SID_ENUM_INDEX = 48
SID_ENUM_BOUND = 0x60d78d81
SID_ENUM_BOUND_STOCK = 0x2f

# Hidden 32-entry Art enumerator and 37-entry setting->SCP map. Both tables end
# against other data, so they must be relocated, not extended in place.
ART_ENUM_BASE = 0x611cdeec
ART_ENUM_COUNT = 32
ART_ENUM_REF_SITES = (
    0x60df8cec, 0x60df8d4b, 0x60dfbcb6, 0x60dfbd58,
    0x60dfbdee, 0x60dfbed8, 0x60dfc0d6,
)
ART_ENUM_COUNT_SITES = (0x60dfbcdb, 0x60dfbe7c, 0x60dfc0e9)

SET_MAP_BASE = 0x611c22b8
SET_MAP_COUNT = 37
SET_MAP_REF_SITES = (
    0x60deb657, 0x60deb7a1, 0x60deb7f4, 0x60debc7a, 0x60debcb9,
    0x60debd02, 0x60debd45, 0x60dec2ce, 0x60dec5bc,
)
SET_MAP_COUNT_SITE = 0x60deb8b5

# Diagnostic-only values for the new row. 0x160 is MODE_COLORTONE_DAYDREAM_ONOFF
# (legacy Pale & Light), not a free id: it sits between Soft Focus 0x15f and
# Light Tone 0x161 and has an on/off validator at 0x604dcdf4. It was chosen only
# because it was absent from the stock hidden Art enumerator; it is not a clean
# independent setting. The SCP pair/family index are copied from Soft Focus.
NEW_SETTING_ID = 0x160
NEW_SCP_LOW = 0x45
NEW_SCP_PAIR = 0x4e0045
NEW_FAMILY_INDEX = 0x45


def rec(value, typ, field, cond):
    return struct.pack("<IHHI", value, typ, field, cond)


def patch_extra_gui(gui, end):
    """Append one row to the SCP/Live-Control lists v3 did not extend."""
    gui = bytearray(gui)
    alloc = pc.GuiAlloc(gui)
    alloc.a = end
    ranges = []

    def u16(a):
        return struct.unpack_from("<H", gui, a - BLOB_B)[0]

    def u32(a):
        return struct.unpack_from("<I", gui, a - BLOB_B)[0]

    def relocate(old, count, make_record):
        length = count * 12
        raw = bytes(gui[old - BLOB_B:old - BLOB_B + length])
        pc.check(len(raw) == length, "short read at %#x" % old)
        new = alloc.take(length + 12)
        data = bytearray(raw) + make_record()
        pc.check(len(data) == length + 12, "bad extra record at %#x" % old)

        # Rebase pointers inside the copied block. All appended rows use
        # absolute condition pointers, so this normally only rebases the base
        # pointer embedded in stock rows.
        for p in range(0, len(data) - 3, 4):
            v = struct.unpack_from("<I", data, p)[0]
            if old <= v < old + length:
                struct.pack_into("<I", data, p, new + (v - old))
        alloc.put(new, data)
        ranges.append((old, new, length))
        print("  extra GUI %#010x -> %#010x (+1 row)" % (old, new))
        return new

    c = CLONE
    new_second_small = relocate(
        SECOND_SMALL, SECOND_COUNT,
        lambda: rec(c["scp"], 3, c["si"], SCP_TEXT_HEAD))
    new_second_large = relocate(
        SECOND_LARGE, SECOND_COUNT,
        lambda: rec(c["scp"], 3, c["li"], SCP_TEXT_HEAD))

    new_text_244 = relocate(
        TEXT_244, TEXT_244_COUNT,
        lambda: rec(c["pmv"], 4, c["sid"], SCP_TEXT_HEAD))
    new_text_cc28 = relocate(
        TEXT_CC28, TEXT_CC28_COUNT,
        lambda: rec(c["scp"], 4, c["sid"], SCP_TEXT_HEAD))
    new_text_d420 = relocate(
        TEXT_D420, TEXT_D420_COUNT,
        lambda: rec(c["scp"], 4, c["sid"], SCP_TEXT_HEAD))

    new_lc_small = relocate(
        LC_SMALL, LC_COUNT,
        lambda: rec(c["scp"], 3, c["si"], LC_ICON_COND))
    new_lc_large = relocate(
        LC_LARGE, LC_COUNT,
        lambda: rec(c["scp"], 3, c["li"], LC_ICON_COND))

    # Rebase every aligned pointer in blob B that still points into an old list.
    nref = 0
    for i in range(0, len(gui) - 3, 4):
        v = struct.unpack_from("<I", gui, i)[0]
        nv = v
        for old, new, length in ranges:
            if old <= v < old + length:
                nv = new + (v - old)
                break
        if nv != v:
            struct.pack_into("<I", gui, i, nv)
            nref += 1
    print("  extra GUI: %d pointers rebased" % nref)

    # Descriptor pointers are written explicitly; the rebase loop above then
    # leaves them alone because they already point into the new copies.
    struct.pack_into("<II", gui, SECOND_PTR_A - BLOB_B,
                     new_second_small, new_second_large)
    struct.pack_into("<I", gui, SECOND_CNT - BLOB_B, SECOND_COUNT + 1)
    for desc in TEXT_244_DESCS:
        struct.pack_into("<II", gui, desc - BLOB_B,
                         new_text_244, TEXT_244_COUNT + 1)
    struct.pack_into("<II", gui, TEXT_CC28_DESC - BLOB_B,
                     new_text_cc28, TEXT_CC28_COUNT + 1)
    struct.pack_into("<II", gui, TEXT_D420_DESC - BLOB_B,
                     new_text_d420, TEXT_D420_COUNT + 1)
    struct.pack_into("<HHII", gui, LC_DESC - BLOB_B,
                     0x6f, LC_COUNT + 1, new_lc_small, new_lc_large)

    # Static proof: counts and appended rows round-trip, and no aligned
    # pointer in blob B still references any relocated list.
    pc.check(u32(SECOND_CNT) == SECOND_COUNT + 1,
             "second SCP count did not round-trip")
    for desc in TEXT_244_DESCS:
        pc.check(u32(desc) == new_text_244 and u32(desc + 4) == TEXT_244_COUNT + 1,
                 "text244 descriptor %#x did not round-trip" % desc)
    pc.check(u32(TEXT_CC28_DESC) == new_text_cc28 and
             u32(TEXT_CC28_DESC + 4) == TEXT_CC28_COUNT + 1,
             "textcc28 descriptor did not round-trip")
    pc.check(u32(TEXT_D420_DESC) == new_text_d420 and
             u32(TEXT_D420_DESC + 4) == TEXT_D420_COUNT + 1,
             "textd420 descriptor did not round-trip")
    pc.check(u16(LC_DESC + 2) == LC_COUNT + 1 and
             u32(LC_DESC + 4) == new_lc_small and
             u32(LC_DESC + 8) == new_lc_large,
             "Live Control descriptor did not round-trip")

    expected = [
        (new_second_small, SECOND_COUNT, rec(c["scp"], 3, c["si"], SCP_TEXT_HEAD)),
        (new_second_large, SECOND_COUNT, rec(c["scp"], 3, c["li"], SCP_TEXT_HEAD)),
        (new_text_244, TEXT_244_COUNT,
         rec(c["pmv"], 4, c["sid"], SCP_TEXT_HEAD)),
        (new_text_cc28, TEXT_CC28_COUNT,
         rec(c["scp"], 4, c["sid"], SCP_TEXT_HEAD)),
        (new_text_d420, TEXT_D420_COUNT,
         rec(c["scp"], 4, c["sid"], SCP_TEXT_HEAD)),
        (new_lc_small, LC_COUNT, rec(c["scp"], 3, c["si"], LC_ICON_COND)),
        (new_lc_large, LC_COUNT, rec(c["scp"], 3, c["li"], LC_ICON_COND)),
    ]
    for base, count, want in expected:
        got = bytes(gui[base - BLOB_B + count * 12:
                        base - BLOB_B + (count + 1) * 12])
        pc.check(got == want, "appended row at %#x did not round-trip" % base)

    stale = 0
    for i in range(0, len(gui) - 3, 4):
        v = struct.unpack_from("<I", gui, i)[0]
        for old, _new, length in ranges:
            if old <= v < old + length:
                stale += 1
                break
    pc.check(stale == 0, "%d stale pointers to extra old lists" % stale)

    print("  extra GUI: alloc end %#x" % alloc.a)
    return bytes(gui), alloc.a


def fix_normal_pm_row(gui, end):
    """Turn the v3 normal-PM icon row into a stock-format text row.

    The 64 stock rows at 0x6129f4c4 are {value, type=4, sid, cond}; their
    values are PM-style (gui<<8)|variant and their field is a language sid.
    patch_art_clones.py inserts type=3/icon records there, which a text-row
    enumerator can legitimately ignore. The three Live Control lists do use
    type=3, so only the relocated normal-PM record is rewritten here.
    """
    gui = bytearray(gui)
    c = CLONE
    hits = []
    for o in range(0, len(gui) - 11, 4):
        v, typ, field, cond = struct.unpack_from("<IHHI", gui, o)
        if (v, typ, field) == (c["pmv"], 3, c["pmi"]) and \
                pc.ALLOC <= cond < end:
            hits.append(o)
    pc.check(len(hits) == 1,
             "expected one relocated normal-PM row, found %d" % len(hits))
    o = hits[0]
    struct.pack_into("<HH", gui, o + 4, 4, c["sid"])
    v, typ, field, cond = struct.unpack_from("<IHHI", gui, o)
    pc.check((v, typ, field, cond) == (c["pmv"], 4, c["sid"], cond),
             "normal-PM row did not round-trip")
    print("  normal PM row %#010x -> type 4 sid %#x" % (BLOB_B + o, c["sid"]))
    return bytes(gui), end


def patch_hidden_sid_enumerator(gui):
    """Extend the GUI's hidden index -> SID table and its 1-based bound."""
    gui = bytearray(gui)
    c = CLONE
    u16 = lambda a: struct.unpack_from("<H", gui, a - BLOB_B)[0]

    # The bound is the immediate byte of CMP 47,d0 at 0x60d78d80.
    pc.check(bytes(gui[SID_ENUM_BOUND - 1 - BLOB_B:
                       SID_ENUM_BOUND + 1 - BLOB_B]) ==
             bytes([0xa0, SID_ENUM_BOUND_STOCK]),
             "hidden SID enumerator bound instruction differs")
    pc.check(u16(SID_ENUM_BASE + 2 * 47) == 0x0d11,
             "hidden SID enumerator stock tail differs")
    pc.check(u16(SID_ENUM_BASE + 2 * SID_ENUM_INDEX) == 0,
             "hidden SID enumerator slot 48 is not free")
    pc.check(all(u16(SID_ENUM_BASE + 2 * i) != c["sid"]
                 for i in range(1, SID_ENUM_INDEX)),
             "new SID already exists in hidden enumerator")

    struct.pack_into("<H", gui, SID_ENUM_BASE + 2 * SID_ENUM_INDEX - BLOB_B,
                     c["sid"])
    gui[SID_ENUM_BOUND - BLOB_B] = SID_ENUM_INDEX

    pc.check(u16(SID_ENUM_BASE + 2 * SID_ENUM_INDEX) == c["sid"] and
             gui[SID_ENUM_BOUND - BLOB_B] == SID_ENUM_INDEX,
             "hidden SID enumerator did not round-trip")
    print("  hidden SID %#010x -> index %d sid %#x, bound %#x" %
          (SID_ENUM_BASE + 2 * SID_ENUM_INDEX, SID_ENUM_INDEX,
           c["sid"], SID_ENUM_INDEX))
    return bytes(gui)


def patch_hidden_art_tables(gui, end):
    """Relocate/extend the hidden Art value enumerator and setting->SCP map."""
    gui = bytearray(gui)
    c = CLONE
    alloc = pc.GuiAlloc(gui)
    alloc.a = end

    def u32(a):
        return struct.unpack_from("<I", gui, a - BLOB_B)[0]

    art_len = ART_ENUM_COUNT * 16
    map_len = SET_MAP_COUNT * 16
    art_raw = bytes(gui[ART_ENUM_BASE - BLOB_B:
                        ART_ENUM_BASE - BLOB_B + art_len])
    map_raw = bytes(gui[SET_MAP_BASE - BLOB_B:
                        SET_MAP_BASE - BLOB_B + map_len])
    pc.check(len(art_raw) == art_len and len(map_raw) == map_len,
             "short read from hidden Art tables")

    # Last stock Art row is ART BKT; the setting map ends with Instant Film.
    pc.check(struct.unpack_from("<4I", art_raw, 31 * 16) == (3, 1, 3, 3),
             "hidden Art enumerator tail differs")
    pc.check(struct.unpack_from("<4I", map_raw, 36 * 16) ==
             (0x3f05a0, 0xdc00db, 0xffffffff, 0xdb),
             "setting->SCP map tail differs")

    art_new = alloc.take(art_len + 16)
    map_new = alloc.take(map_len + 16)
    art_record = struct.pack("<4I", NEW_SCP_LOW, NEW_SETTING_ID,
                             NEW_FAMILY_INDEX, c["sv"])
    map_record = struct.pack("<4I", (0x09 << 16) | NEW_SETTING_ID,
                             NEW_SCP_PAIR, NEW_FAMILY_INDEX, c["sv"])
    alloc.put(art_new, art_raw + art_record)
    alloc.put(map_new, map_raw + map_record)

    for a in ART_ENUM_REF_SITES:
        pc.check(u32(a) == ART_ENUM_BASE,
                 "hidden Art enumerator xref %#x differs" % a)
        struct.pack_into("<I", gui, a - BLOB_B, art_new)
    for a in SET_MAP_REF_SITES:
        pc.check(u32(a) == SET_MAP_BASE,
                 "setting->SCP map xref %#x differs" % a)
        struct.pack_into("<I", gui, a - BLOB_B, map_new)

    for a in ART_ENUM_COUNT_SITES:
        pc.check(bytes(gui[a - BLOB_B:a - BLOB_B + 2]) == b"\xaf\x20",
                 "hidden Art count at %#x differs" % a)
        gui[a - BLOB_B + 1] = 0x21
    pc.check(bytes(gui[SET_MAP_COUNT_SITE - BLOB_B:
                       SET_MAP_COUNT_SITE - BLOB_B + 2]) == b"\xaf\x25",
             "setting->SCP count differs")
    gui[SET_MAP_COUNT_SITE - BLOB_B + 1] = 0x26

    pc.check(bytes(gui[art_new - BLOB_B + art_len:
                       art_new - BLOB_B + art_len + 16]) == art_record,
             "appended Art record did not round-trip")
    pc.check(bytes(gui[map_new - BLOB_B + map_len:
                       map_new - BLOB_B + map_len + 16]) == map_record,
             "appended setting->SCP record did not round-trip")
    for a in ART_ENUM_REF_SITES:
        pc.check(u32(a) == art_new, "hidden Art xref %#x did not round-trip" % a)
    for a in SET_MAP_REF_SITES:
        pc.check(u32(a) == map_new, "setting map xref %#x did not round-trip" % a)
    for a in ART_ENUM_COUNT_SITES:
        pc.check(bytes(gui[a - BLOB_B:a - BLOB_B + 2]) == b"\xaf\x21",
                 "hidden Art count %#x did not round-trip" % a)
    pc.check(bytes(gui[SET_MAP_COUNT_SITE - BLOB_B:
                       SET_MAP_COUNT_SITE - BLOB_B + 2]) == b"\xaf\x26",
             "setting->SCP count did not round-trip")

    stale = 0
    pat_art = struct.pack("<I", ART_ENUM_BASE)
    pat_map = struct.pack("<I", SET_MAP_BASE)
    o = gui.find(pat_art)
    while o >= 0:
        stale += 1
        o = gui.find(pat_art, o + 1)
    o = gui.find(pat_map)
    while o >= 0:
        stale += 1
        o = gui.find(pat_map, o + 1)
    pc.check(stale == 0, "%d stale hidden table references" % stale)

    print("  hidden Art enum %#010x -> %#010x (+1 record, count 33)" %
          (ART_ENUM_BASE, art_new))
    print("  setting->SCP map %#010x -> %#010x (+1 record, count 38)" %
          (SET_MAP_BASE, map_new))
    print("  hidden tables: alloc end %#x" % alloc.a)
    return bytes(gui), alloc.a


_orig_patch_gui = pc.patch_gui


def _patch_gui(gui):
    gui, end = _orig_patch_gui(gui)
    gui, end = patch_extra_gui(gui, end)
    gui = patch_hidden_sid_enumerator(gui)
    gui, end = patch_hidden_art_tables(gui, end)
    return fix_normal_pm_row(gui, end)


pc.patch_gui = _patch_gui


def main(argv):
    return pc.main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
