#!/usr/bin/env python3
"""
patch_profile_modes.py - enable the hidden Color Profile Picture Mode (SCP value
54 / 0x36) on the E-M1 Mark III 1.6.
EXPERIMENTAL: verified statically and in the OM-Emu emulator, NOT on a camera.

  python3 tools/patch_profile_modes.py IN.BIN OUT.BIN [--version 0x1720] [--low]
                                        [--gate-code] [--labels] [--report] [--all]

The default enables Color Profile 1/2/3 (54/55/56, GUI 0x36/0x37/0x38): the
Color Profile port is color-only, so Monochrome Profile is not enabled by
default. --all still enables all six profile Picture Modes (Color Profile 1-3 =
54-56, Mono Profile 1-3 = 57-59) as an explicit standalone option. Values with
no ONOFF filter row (0x37/0x38 by default, plus 0x3a/0x3b with --all) also need
the two accept-marker instructions of the ONOFF gate patched (see item 3).

IN.BIN must be the official E-M1 Mark III 1.6 firmware.

What it changes (all checked byte-for-byte before writing):

  1. Validator record of 0x6f MODE_COLORTONE at 0x604da7bc: list/alt pointers
     point at new copies and the byte count goes 0x680 -> 0x700. The new main
     list is the 26 stock 64-byte entries + one entry per enabled GUI value
     (Color Profile pipeline 11, Monochrome 12), copied from the stock dial
     lists. The new alt list is the 26 stock GUI values + the enabled ones
     (default 0x36 = 54). This is what turns a stored GUI value into a pipeline type:
     0x602dc11c searches the alt list and returns the index, index 0 is
     skipped by the picture-mode loader.
  2. canSettingValue jump table (blob A): the entries for the enabled GUI
     values (0x36 at 0x60b7db34, 0x39 at 0x60b7db40, ...) point at the "reject" stub 0x608d7865
     (CLR d0). They are pointed at the "accept" stub 0x608d7861 (MOV 1,d0),
     like the entries for the stock modes.
     The deeper support check 0x602d8742 maps a GUI value to an ONOFF setting
     through the 53-entry table at 0x60496250; 0x36/0x39 are absent, so it
     returns the group id 0xc80 (value 0) and canSettingValue rejects them.
     The table is relocated to 0x600d6900 with the two entries added
     ({0x36, 0x2f5}, {0x39, 0x2f5}), the table pointer at 0x602d8750 is
     repointed and the loop bound at 0x602d8763 goes 53 -> 55.
  3. ONOFF filter (blob B): the Picture Mode list builder keeps a value only
     when its {GUI value, ONOFF setting} entry in the 26-entry table at
     0x611cfbc0 reads ONOFF == 1. The rows of the enabled values (24 =
     {0x36, 0x40e}, 25 = {0x39, 0x411}) carry ONOFF settings that are not
     user-accessible on this body and read 0. They are pointed at 0x2f5
     MODE_SET5_Q instead, whose validator domain is exactly {1}. A value with
     no row at all (0x37/0x38 by default, 0x3a/0x3b with --all) keeps the
     accept marker's initial value, so the two marker instructions
     (0x60df8fd4 forward, 0x60df914c reverse) are initialized to 0 ("accept").
     --gate-code patches the branch at 0x60df9007 (BNE skip -> BNE keep)
     instead, which keeps every value present in the toggle table regardless
     of its ONOFF.

  4. Ring visibility (blob B): the SCP Picture Mode picker ring is built by
     0x60df721e from the 41-record variant table 0x611cedb8 (20 B each). The
     table is copied to the reference-free blob-B tail at 0x612dcd20 with one
     more record per enabled value ({GUI, 0x2f5, GUI, 0, 0}; 0x2f5 is the
     always-on setting, because the modes' stock ONOFFs are rejected by the
     builder), and inside the
     builder the six hard-coded 41 counts become 41 + the added records and the
     five table references point at the new table. Without this the values are
     mapped correctly but never appear in the picker. --no-ring skips it.

  5. Picker names (blob B): the picker and the SCP PM cell read the 68-record PM
     text list B at 0x611ec244 through two {list, count} descriptor copies at
     0x611ef13c/0x611ef140 and 0x611ef1a4/0x611ef1a8. 0x36-0x38 have no rows
     there (blank name; 0x39-0x3b already have rows). The list is copied to
     0x600d9c00 with one row per enabled value that is missing
     ({value, 4, sid, cond}) and both descriptor copies are repointed
     (count 0x44 -> 0x44 + rows).
     --no-picker-names skips it.

(4b) PM name table: the 41-entry {u32 pm, u32 string} table at 0x612cfe70,
parallel to the ring roster and read through two {list, count} descriptor
copies at 0x612d0dd4/0x612d0e34, is relocated to 0x612e2000 with the new ring
entries appended. This table is not the SCP cell's text source (watchpoints:
never read), so it changes nothing on screen; it is kept consistent.

(4c) PM cell name and picker title: the cell's iconed name comes from the
69-entry {u32 PM value, u32 string id} array at 0x611f2454 (Natural =
{1, 0xcbf} "@A0C6@Natural") through the lookup 0x60e08ec6. The array is
relocated to 0x612e2800 with one entry per enabled value appended (plain
0xabd.. Color Profile and 0xac5.. Monochrome Profile strings), the three
array references and their count 69 are repointed, and the hard-coded
base-PM gate at 0x60e1b34a ({7,0,1,2,5,3,6}) is replaced by a range test
(<= 7 or 0x36..0x3b) so the profile values reach the lookup. Without this
the cell SID stays 0 for 0x36..0x3b and the cell draws blank.
--no-cell-names skips it.

The dial-adjustable sub-parameter of the Picture Mode cell (Sharpness / Contrast /
Saturation / Gradation, resolved per PM from 0x611d6500/0x611d6578/0x611d65f0/
0x611d6800) has no correct mapping for 54/57: Color Profile saturation is a
12-value block, not a scalar. It stays a no-op rather than writing one wrong value.

--labels (optional, cosmetic): the three normal-Picture-Mode rows with GUI
values 0x39/0x3a/0x3b are labelled "@A082@Vintage" (sid 0x48b, shared by exactly
those three rows). They are repointed to the stock "Monochrome Profile 1-3"
strings 0xac8/0xac9/0xaca. Note 0x3a/0x3b are not enabled by this patch (only
0x39 is), so the default is off.

--low puts the new validator lists at 0x600d6400/0x600d6b00 instead of
0x600d7000/0x600d7700, for stacking on other patches that use the high area.

Not in scope: the Color/Mono Profile preset editor. The E-M1 III has no editor
screen, and the SET1/2/3 preset selector does not reach JPEG capture anyway (the
imgpro builder reads MODE_COLOR_CREATOR_2_VIVID_1..12 and the mono
level/granular/shading directly). The modes render with those stored values.

Every edit is inside data the boot loads (base-section padding, blob A and
blob B). Blob A and blob B are recompressed and must decode back to the edit.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_A, BLOB_A_OFF = 0x60803000, 0x7E1FE0
BLOB_B, BLOB_B_OFF = 0x60C6C000, 0xC4AFE0
BLOB_END = 0x612F1000

# 1. validator
REC = 0x604DA7BC
STOCK_REC = bytes.fromhex("6f008000f4c44b6034e84a608006400000060000")
LIST, ALT = 0x604BC4F4, 0x604AE834
N_STOCK, ELEM = 26, 64
STOCK_MODES = [7, 1, 2, 3, 4, 5, 6, 8, 10, 9, 100, 101, 102, 103, 104, 105,
               106, 107, 108, 109, 119, 120, 121, 122, 123, 124]
STOCK_ALT = [7, 0, 1, 2, 5, 3, 6, 0x14, 0x1c, 0x15, 8, 9, 10, 11, 12, 13, 14,
             15, 16, 17, 18, 19, 0x1a, 0x1b, 0x3c, 0x3f]
NEW_GUI = [0x36, 0x37, 0x38, 0x39, 0x3A, 0x3B] if "--all" in sys.argv \
          else [0x36]                      # default: ONE Color Profile entry (54); profile 1/2/3 chosen with 0x386
# 64-byte validator entries come from the stock dial lists: DIAL_NON for 54/57
# (kept from the verified subset), DIAL_COLOR_CREATOR_2 / DIAL_MONOCHROME_CREATOR
# for the other four ({11,2},{11,3},{12,2},{12,3}).
NON_LIST, NON_ALT = 0x604C3DF4, 0x604AEFC4
CC2_LIST, CC2_ALT = 0x604C3BF4, 0x604AEFA4
MONO_LIST, MONO_ALT = 0x604C3CF4, 0x604AEFB4
PROFILE_SRC = {0x36: (NON_LIST, NON_ALT, 26), 0x39: (NON_LIST, NON_ALT, 26),
               0x37: (CC2_LIST, CC2_ALT, 4), 0x38: (CC2_LIST, CC2_ALT, 4),
               0x3A: (MONO_LIST, MONO_ALT, 4), 0x3B: (MONO_LIST, MONO_ALT, 4)}
PROFILE_PIPE = {0x36: 11, 0x37: 11, 0x38: 11, 0x39: 12, 0x3A: 12, 0x3B: 12}
NEW_LIST, NEW_ALT = 0x600D7000, 0x600D7700
FREE_LO, FREE_HI = 0x600D6FF0, 0x600D7800
ALT_LO, ALT_HI = None, None
if "--low" in sys.argv:
    NEW_LIST, NEW_ALT = 0x600D6400, 0x600D6B00
    FREE_LO, FREE_HI = 0x600D63F0, 0x600D6B80
# Each added GUI value grows the main list by 64 B but the alt list by only 4 B.
# With three or more added values the main list would run into the preferred
# alt slot, so the alt list moves to the free area just before it (same slot
# --all has always used).
LIST_LEN = (N_STOCK + len(NEW_GUI)) * ELEM
ALT_LEN = (N_STOCK + len(NEW_GUI)) * 4
if NEW_LIST + LIST_LEN > NEW_ALT:
    if "--low" in sys.argv:
        # no known-free slot before the low list: place the alt list after it
        # and widen the checked window (the runtime check refuses if not free)
        NEW_ALT = NEW_LIST + LIST_LEN
        FREE_HI = max(FREE_HI, NEW_ALT + ALT_LEN)
    else:
        NEW_ALT = 0x600D6E80
        ALT_LO, ALT_HI = NEW_ALT, NEW_ALT + ALT_LEN

# 2. canSettingValue (blob A) and its per-value support table
ACCEPT_SITES = tuple(0x60B7DB34 + 4 * (g - 0x36) for g in NEW_GUI)
ACCEPT_STOCK, ACCEPT_NEW = 0x608D7865, 0x608D7861
SUPPORT_TAB, SUPPORT_N = 0x60496250, 53
SUPPORT_ENTRY = 8                            # {u32 GUI value, u16 returned setting, u16 0}
SUPPORT_PTR_SITE = 0x602D8750                # MOV 0x60496250,a0
SUPPORT_PTR_STOCK = bytes.fromhex("fcd050624960")
SUPPORT_BOUND_SITE = 0x602D8763              # CMP 53,d3
SUPPORT_BOUND_STOCK = bytes.fromhex("af35")
SUPPORT_NEW_TAB = 0x600D6900
SUPPORT_NEW = tuple((g, 0x2F5) for g in NEW_GUI)  # GUI value -> always-1 setting

# 3. ONOFF filter (blob B)
TOGGLES = 0x611CFBC0
# ONOFF rows that exist in the stock toggle table (24 = 0x36, 25 = 0x39)
ALL_TOGGLE_ROWS = ((24, 0x36, 0x40E), (25, 0x39, 0x411))
# only the rows of the GUI values this build enables
TOGGLE_ROWS = tuple(r for r in ALL_TOGGLE_ROWS if r[1] in NEW_GUI)
# A candidate without a toggle row keeps the accept marker's initial value, so
# when any enabled value lacks a row the two markers are initialized to
# "accept" (this is what --all has always needed).
NEEDS_GATE_MARKS = any(g not in [r[1] for r in ALL_TOGGLE_ROWS] for g in NEW_GUI)
TOGGLE_NEW_ONOFF = 0x2F5                      # MODE_SET5_Q, validator domain {1}
GATE_SITE = 0x60DF9007
GATE_STOCK, GATE_NEW = bytes.fromhex("c906"), bytes.fromhex("c902")
# the two accept markers: initialize them to 0 ("accept") instead of 1
GATE_MARKS = ((0x60DF8FD4, "9f01", "9f00"),   # forward pass MOV 0x1,a3
              (0x60DF914C, "8001", "8000"))   # reverse pass MOV 0x1,d0

# optional labels (blob B)
PM_LIST = 0x6129F4C4
LABEL_ROWS = {30: (0x39, 0x48B, 0xAC8), 31: (0x3A, 0x48B, 0xAC9), 32: (0x3B, 0x48B, 0xACA)}

# 4. ring visibility (blob B): the PM picker ring is built by 0x60df721e from the
# 41-record variant table 0x611cedb8 (20 B each). Extend the table and the six
# hard-coded counts and five table references inside the builder, in place.
RING_TABLE, RING_N = 0x611CEDB8, 41
RING_TABLE_NEW = 0x612DCD20              # reference-free blob-B tail
# The added records carry 0x2f5 MODE_SET5_Q as their ONOFF, the same always-1
# setting the toggle rows are pointed at: the builder drops a record whose
# ONOFF is not user-accessible (0x40e.. read 1 but are rejected there).
RING_ONOFF_NEW = 0x2F5
RING_NEW = tuple((g, RING_ONOFF_NEW, g, 0, 0) for g in NEW_GUI)  # value, ONOFF, gui, variant, callback
RING_FUNC = 0x60DF721E
NZ = lambda a: struct.pack("<I", a)      # noqa: E731
RING_N_NEW = RING_N + len(RING_NEW)
# count immediates (0x29 = 41 records) at six builder sites, then the five table refs
RING_COUNT_SITES = [(0x60DF744E, "9f"), (0x60DF7462, "80"), (0x60DF7556, "80"),
                    (0x60DF76AF, "af"), (0x60DF76C6, "80"), (0x60DF775E, "8a")]
RING_EDITS = ([(addr, pre + "29", pre + "%02x" % RING_N_NEW) for addr, pre in RING_COUNT_SITES]
              + [
    (0x60DF75B2, "fcd3b8ed1c61", "fcd3" + NZ(RING_TABLE_NEW).hex()),
    (0x60DF7705, "fcddb8ed1c61", "fcdd" + NZ(RING_TABLE_NEW).hex()),
    (0x60DF7729, "fcd2b8ed1c61", "fcd2" + NZ(RING_TABLE_NEW).hex()),
    (0x60DF77E5, "fca5b8ed1c61", "fca5" + NZ(RING_TABLE_NEW).hex()),
    (0x60DF77F0, "fca5c0ed1c61", "fca5" + NZ(RING_TABLE_NEW + 8).hex()),
])

# 4b. PM cell names (blob B): the Picture Mode SCP cell and the picker title read
# a 41-entry {u32 pm value, u32 string id} table at 0x612cfe70 through two
# {list, count 0x29} descriptor copies at 0x612d0dd4 and 0x612d0e34.  The table
# is parallel to the 41-record ring roster (record 9 = 0x15 -> 0x4f6 "Color
# Creator"); with the ring extended the added entries read past the table into
# the next list, which is why the added PM values draw no name.
NAME_TABLE, NAME_N = 0x612CFE70, 41
NAME_TABLE_NEW = 0x612E2000              # reference-free blob-B tail
NAME_DESCS = ((0x612D0DD4, 0x612D0DD8), (0x612D0E34, 0x612D0E38))
NAME_SID = {0x36: 0xABD, 0x37: 0xABE, 0x38: 0xABF,
            0x39: 0xAC5, 0x3A: 0xAC6, 0x3B: 0xAC7}

# 4c. PM cell name / picker title (blob B): the SCP Picture Mode cell and the
# picker title take the iconed name from the {u32 PM value, u32 string id} array
# at 0x611f2454 (69 entries) through the 8-byte-record lookup 0x60e08ec6,
# called from three sites (0x60e1b374 base PMs, 0x60e1b432 creator, 0x60e1c214
# Art).  The base-PM site first gates the lookup with a hard-coded list
# {7,0,1,2,5,3,6} (0x60e1b34a..0x60e1b366), so 0x36..0x3b never reach it and
# the cell SID stays 0 (blank).  The array is extended and the gate widened.
CELL_TAB, CELL_N = 0x611F2454, 69
CELL_TAB_NEW = 0x612E2800            # reference-free blob-B tail
# plain (no @picture@ token): the iconed variants 0xac0.. reference PEN-F Color
# Profile artwork that this body does not have, so they draw an unrelated stock icon
CELL_ICON_SID = NAME_SID
# immediate of MOV 0x611f2454,a1 at the three call sites
CELL_BASES = (0x60E1B36E, 0x60E1B426, 0x60E1C20E)
# immediate of MOV 69,d1 at the same three sites
CELL_COUNTS = (0x60E1B373, 0x60E1B431, 0x60E1C213)
CELL_GATE = 0x60E1B34A
CELL_GATE_STOCK = bytes.fromhex("5808a007c81aa000c816a001c812a002c80ea005c80aa003c806a006c927")
# d0 <= 7 -> accept (stock set; 4 has no array entry so the lookup no-ops),
# 0x36..0x3b -> accept, anything else -> the old skip target 0x60e1b38d.
# The tail after the JMP is never executed (zero-filled).
CELL_GATE_NEW = bytes.fromhex("5808a007c71aa036c03ba03bc137cc1000" + "00" * 11)

# 5. picker names (blob B + plain space): the picker and the SCP PM cell read the
# 68-record PM text list B at 0x611ec244 through two {list, count} descriptor
# copies. 0x36 has no row (blank name) and 0x39 already has one. The list is
# relocated with one more row and both descriptor copies are repointed.
TEXT_B, TEXT_B_N = 0x611EC244, 68
TEXT_B_NEW = 0x600D9C00
TEXT_B_DESCS = ((0x611EF13C, 0x611EF140), (0x611EF1A4, 0x611EF1A8))
TEXT_B_COUNT_STOCK = 0x44
# {value, type 4, string id, cond} rows missing from text list B (0x39-0x3b exist)
TEXT_B_NEW_RECS = tuple((g, 4, {0x36: 0xABD, 0x37: 0xABE, 0x38: 0xABF}[g], 0x611E78F4)
                        for g in NEW_GUI if g in (0x36, 0x37, 0x38))
TEXT_B_COUNT_NEW = TEXT_B_COUNT_STOCK + len(TEXT_B_NEW_RECS)


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_main(main):
    m = bytearray(main)

    # ---------------------------------------------------------- 1. validator
    check(m[off(REC):off(REC) + 20] == STOCK_REC, "validator record of 0x6f differs from stock")
    stock = [bytes(m[off(LIST) + ELEM * k:off(LIST) + ELEM * (k + 1)]) for k in range(N_STOCK)]
    check([e[0] for e in stock] == STOCK_MODES, "stock Picture Mode list differs")
    check(list(struct.unpack_from("<%dI" % N_STOCK, m, off(ALT))) == STOCK_ALT,
          "stock GUI value list differs")
    new_entries = []
    for gui in NEW_GUI:
        src, src_alt, src_n = PROFILE_SRC[gui]
        entries = [bytes(m[off(src) + ELEM * k:off(src) + ELEM * (k + 1)]) for k in range(src_n)]
        alt = list(struct.unpack_from("<%dI" % src_n, m, off(src_alt)))
        check(gui in alt, "GUI %#x is not in the source list %#x" % (gui, src_alt))
        e = entries[alt.index(gui)]
        check(e[0] == PROFILE_PIPE[gui] and set(e[8:]) == {0},
              "source entry for GUI %#x is not a plain pipeline %d entry" % (gui, PROFILE_PIPE[gui]))
        new_entries.append(e)
    check(set(m[off(FREE_LO):off(FREE_HI)]) == {0xff}, "target area is not free 0xff padding")
    if ALT_LO is not None:
        check(set(m[off(ALT_LO):off(ALT_HI)]) == {0xff}, "alt-list area is not free 0xff padding")
    new_list = b"".join(stock + new_entries)
    new_alt = struct.pack("<%dI" % (N_STOCK + len(NEW_GUI)), *(STOCK_ALT + NEW_GUI))
    m[off(NEW_LIST):off(NEW_LIST) + len(new_list)] = new_list
    m[off(NEW_ALT):off(NEW_ALT) + len(new_alt)] = new_alt
    rec = bytearray(STOCK_REC)
    struct.pack_into("<IIH", rec, 4, NEW_LIST, NEW_ALT, len(new_list))
    m[off(REC):off(REC) + 20] = rec
    print("  validator: 0x6f now %d entries, GUI %s -> pipeline %s"
          % (N_STOCK + len(NEW_GUI), " ".join("%#x" % g for g in NEW_GUI),
             "/".join(str(PROFILE_PIPE[g]) for g in NEW_GUI)))

    # ---------------------------------------- 2a. support table (main data)
    sup = [bytes(m[off(SUPPORT_TAB) + SUPPORT_ENTRY * k:off(SUPPORT_TAB) + SUPPORT_ENTRY * (k + 1)])
           for k in range(SUPPORT_N)]
    check(bytes(m[off(SUPPORT_PTR_SITE):off(SUPPORT_PTR_SITE) + 6]) == SUPPORT_PTR_STOCK,
          "support-table pointer instruction differs")
    check(bytes(m[off(SUPPORT_BOUND_SITE):off(SUPPORT_BOUND_SITE) + 2]) == SUPPORT_BOUND_STOCK,
          "support-table loop bound differs")
    new_sup = b"".join(sup + [struct.pack("<IHH", v, s, 0) for v, s in SUPPORT_NEW])
    check(set(m[off(SUPPORT_NEW_TAB - 16):off(SUPPORT_NEW_TAB + len(new_sup))]) == {0xff},
          "support-table target area is not free 0xff padding")
    m[off(SUPPORT_NEW_TAB):off(SUPPORT_NEW_TAB) + len(new_sup)] = new_sup
    struct.pack_into("<I", m, off(SUPPORT_PTR_SITE) + 2, SUPPORT_NEW_TAB)
    m[off(SUPPORT_BOUND_SITE) + 1] = SUPPORT_N + len(SUPPORT_NEW)
    print("  support table: %d -> %d entries at %#x (GUI %s)"
          % (SUPPORT_N, SUPPORT_N + len(SUPPORT_NEW), SUPPORT_NEW_TAB,
             " ".join("%#x" % v for v, _ in SUPPORT_NEW)))

    # ---------------------------------------------------------- 2. blob A
    asz = struct.unpack_from("<I", m, BLOB_A_OFF + 16)[0]
    a = bytearray(olycompress.unpack(m, BLOB_A_OFF))
    check(olycompress.pack(bytes(a)) == bytes(m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 + asz]),
          "blob A does not recompress identically")
    for site in ACCEPT_SITES:
        o = site - BLOB_A
        check(struct.unpack_from("<I", a, o)[0] == ACCEPT_STOCK,
              "canSettingValue entry at %#x differs" % site)
        struct.pack_into("<I", a, o, ACCEPT_NEW)
    ca = olycompress.pack(bytes(a))
    check(len(ca) <= BLOB_B_OFF - (BLOB_A_OFF + 32), "blob A does not fit")
    old_end = BLOB_A_OFF + 32 + asz
    m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 + len(ca)] = ca
    if len(ca) < asz:
        m[BLOB_A_OFF + 32 + len(ca):old_end] = b"\xff" * (old_end - BLOB_A_OFF - 32 - len(ca))
    struct.pack_into("<I", m, BLOB_A_OFF + 16, len(ca))
    check(olycompress.unpack(m, BLOB_A_OFF) == bytes(a), "recompressed blob A does not decode to the edit")
    print("  canSettingValue: %d entries %s -> accept; blob A %#x -> %#x"
          % (len(ACCEPT_SITES), "/".join("%#x" % g for g in NEW_GUI), asz, len(ca)))

    # ---------------------------------------------------------- 3. blob B
    bsz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    g = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(g)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + bsz]),
          "blob B does not recompress identically")
    if "--gate-code" in sys.argv:
        o = GATE_SITE - BLOB_B
        check(bytes(g[o:o + 2]) == GATE_STOCK, "ONOFF branch differs")
        g[o:o + 2] = GATE_NEW
        print("  ONOFF filter: branch at %#x %s -> %s" % (GATE_SITE, GATE_STOCK.hex(), GATE_NEW.hex()))
    else:
        for row, gui, onoff in TOGGLE_ROWS:
            o = TOGGLES - BLOB_B + 8 * row
            check(struct.unpack_from("<II", g, o) == (gui, onoff), "toggle entry %d differs" % row)
            struct.pack_into("<I", g, o + 4, TOGGLE_NEW_ONOFF)
        if NEEDS_GATE_MARKS:
            for addr, old, new in GATE_MARKS:
                o = addr - BLOB_B
                check(bytes(g[o:o + len(old) // 2]) == bytes.fromhex(old), "gate marker at %#x differs" % addr)
                g[o:o + len(new) // 2] = bytes.fromhex(new)
            print("  ONOFF filter: toggle rows %s -> %#x, accept markers at %s -> every ring value accepted"
                  % ("/".join(str(r) for r, _, _ in TOGGLE_ROWS) or "none",
                     TOGGLE_NEW_ONOFF, ", ".join("%#x" % a for a, _, _ in GATE_MARKS)))
        else:
            print("  ONOFF filter: toggle entries %s -> ONOFF %#x"
                  % ("/".join(str(r) for r, _, _ in TOGGLE_ROWS), TOGGLE_NEW_ONOFF))

    # ------------------------------------------- 4. ring visibility (blob B)
    if "--no-ring" not in sys.argv:
        ring = [bytes(g[RING_TABLE - BLOB_B + 20 * k:RING_TABLE - BLOB_B + 20 * (k + 1)])
                for k in range(RING_N)]
        new_ring = b"".join(ring + [struct.pack("<IIIII", *r) for r in RING_NEW])
        check(set(g[RING_TABLE_NEW - BLOB_B:RING_TABLE_NEW - BLOB_B + len(new_ring)]) == {0xff},
              "ring-table target area is not free")
        g[RING_TABLE_NEW - BLOB_B:RING_TABLE_NEW - BLOB_B + len(new_ring)] = new_ring
        for addr, old, new in RING_EDITS:
            o = addr - BLOB_B
            check(bytes(g[o:o + len(old) // 2]) == bytes.fromhex(old), "ring builder site %#x differs" % addr)
            g[o:o + len(new) // 2] = bytes.fromhex(new)
        print("  ring: %d -> %d records at %#x, %d builder sites (GUI %s visible)"
              % (RING_N, RING_N_NEW, RING_TABLE_NEW, len(RING_EDITS),
                 "/".join("%#x" % g for g in NEW_GUI)))

    # --------------------------------------- 4b. PM cell names (blob B)
    if "--no-ring" not in sys.argv:
        names = [bytes(g[NAME_TABLE - BLOB_B + 8 * k:NAME_TABLE - BLOB_B + 8 * (k + 1)])
                 for k in range(NAME_N)]
        # the table is parallel to the ring roster by position: row 0 i-Enhance,
        # row 9 Color Creator, row 40 Placame; Art rows hold a display id, not
        # the ring's variant-composite value, so only these spot checks are exact.
        check([struct.unpack_from("<II", r) for r in names[:1]] == [(0x7, 0x91)]
              and struct.unpack_from("<II", names[9]) == (0x15, 0x4F6)
              and struct.unpack_from("<II", names[40]) == (0x3F, 0xD11),
              "PM name table rows differ from stock")
        check(all(struct.unpack_from("<I", r, 4)[0] for r in names),
              "PM name table has an empty string id")
        new_names = b"".join(names + [struct.pack("<II", g, NAME_SID[g]) for g in NEW_GUI])
        check(set(g[NAME_TABLE_NEW - BLOB_B:NAME_TABLE_NEW - BLOB_B + len(new_names)]) == {0xff},
              "PM name table target area is not free")
        g[NAME_TABLE_NEW - BLOB_B:NAME_TABLE_NEW - BLOB_B + len(new_names)] = new_names
        for ptr, cnt in NAME_DESCS:
            check(struct.unpack_from("<I", g, ptr - BLOB_B)[0] == NAME_TABLE,
                  "PM name table pointer at %#x differs" % ptr)
            check(struct.unpack_from("<I", g, cnt - BLOB_B)[0] == NAME_N,
                  "PM name table count at %#x differs" % cnt)
            struct.pack_into("<I", g, ptr - BLOB_B, NAME_TABLE_NEW)
            struct.pack_into("<I", g, cnt - BLOB_B, NAME_N + len(NEW_GUI))
        print("  PM cell names: %d -> %d entries at %#x, %d descriptor copies"
              % (NAME_N, NAME_N + len(NEW_GUI), NAME_TABLE_NEW, len(NAME_DESCS)))

    # --------------------------------------- 5. picker names (blob B + plain)
    if "--no-picker-names" not in sys.argv:
        rows = [bytes(g[TEXT_B - BLOB_B + 12 * k:TEXT_B - BLOB_B + 12 * (k + 1)])
                for k in range(TEXT_B_N)]
        for rec in TEXT_B_NEW_RECS:
            check(all(struct.unpack_from("<I", r)[0] != rec[0] for r in rows),
                  "text list B already has a row for GUI %#x" % rec[0])
            rows.append(struct.pack("<IHHI", *rec))
        new_rows = b"".join(rows)
        check(set(m[off(TEXT_B_NEW):off(TEXT_B_NEW) + len(new_rows)]) == {0xff},
              "text list B target area is not free")
        m[off(TEXT_B_NEW):off(TEXT_B_NEW) + len(new_rows)] = new_rows
        for ptr, cnt in TEXT_B_DESCS:
            check(struct.unpack_from("<I", g, ptr - BLOB_B)[0] == TEXT_B,
                  "text list B pointer at %#x differs" % ptr)
            check(struct.unpack_from("<I", g, cnt - BLOB_B)[0] == TEXT_B_COUNT_STOCK,
                  "text list B count at %#x differs" % cnt)
            struct.pack_into("<I", g, ptr - BLOB_B, TEXT_B_NEW)
            struct.pack_into("<I", g, cnt - BLOB_B, TEXT_B_COUNT_NEW)
        print("  picker names: text list B -> %d rows at %#x, %d descriptor copies"
              % (TEXT_B_N + len(TEXT_B_NEW_RECS), TEXT_B_NEW, len(TEXT_B_DESCS)))
    if "--labels" in sys.argv:
        for row, (val, old_sid, new_sid) in sorted(LABEL_ROWS.items()):
            o = PM_LIST - BLOB_B + 12 * row
            v, typ, sid, cond = struct.unpack_from("<IHHI", g, o)
            check((v, typ, sid) == (val, 4, old_sid), "PM row %d differs" % row)
            struct.pack_into("<H", g, o + 6, new_sid)
        print("  labels: PM rows 30-32 -> Monochrome Profile 1-3")
    # ---------------------------------------- 4c. PM cell name (blob B)
    if "--no-cell-names" not in sys.argv:
        cell = [bytes(g[CELL_TAB - BLOB_B + 8 * k:CELL_TAB - BLOB_B + 8 * (k + 1)])
                for k in range(CELL_N)]
        check([struct.unpack_from("<II", r) for r in cell[:4]]
              == [(0x7, 0xCA9), (0x0, 0xCBE), (0x1, 0xCBF), (0x2, 0xCAF)],
              "PM cell name array differs from stock")
        check(all(struct.unpack_from("<I", r, 4)[0] for r in cell),
              "PM cell name array has an empty string id")
        new_cell = b"".join(cell + [struct.pack("<II", gui, CELL_ICON_SID[gui]) for gui in NEW_GUI])
        check(set(g[CELL_TAB_NEW - BLOB_B:CELL_TAB_NEW - BLOB_B + len(new_cell)]) == {0xff},
              "PM cell name target area is not free")
        g[CELL_TAB_NEW - BLOB_B:CELL_TAB_NEW - BLOB_B + len(new_cell)] = new_cell
        for addr in CELL_BASES:
            o = addr - BLOB_B
            check(struct.unpack_from("<I", g, o)[0] == CELL_TAB,
                  "PM cell name base at %#x differs" % addr)
            struct.pack_into("<I", g, o, CELL_TAB_NEW)
        for addr in CELL_COUNTS:
            o = addr - BLOB_B
            check(g[o] == CELL_N, "PM cell name count at %#x differs" % addr)
            g[o] = CELL_N + len(NEW_GUI)
        o = CELL_GATE - BLOB_B
        check(bytes(g[o:o + len(CELL_GATE_STOCK)]) == CELL_GATE_STOCK,
              "PM cell name gate differs from stock")
        g[o:o + len(CELL_GATE_NEW)] = CELL_GATE_NEW
        print("  PM cell names: %d -> %d entries at %#x, %d base sites, gate 0x36..0x3b"
              % (CELL_N, CELL_N + len(NEW_GUI), CELL_TAB_NEW, len(CELL_BASES)))
    cb = olycompress.pack(bytes(g))
    check(len(cb) <= off(BLOB_END) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + bsz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cb)] = cb
    if len(cb) < bsz:
        m[BLOB_B_OFF + 32 + len(cb):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(cb))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(cb))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(g), "recompressed blob B does not decode to the edit")
    print("  blob B %#x -> %#x" % (bsz, len(cb)))
    return bytes(m)


def verify(main):
    """Re-read the patched main block and check every intended edit."""
    rec = main[off(REC):off(REC) + 20]
    lp, ap, nb = struct.unpack_from("<IIH", rec, 4)
    n_new = len(NEW_GUI)
    check((rec[:4], nb) == (STOCK_REC[:4], 0x680 + 64 * n_new), "validator record did not take")
    alt = list(struct.unpack_from("<%dI" % (N_STOCK + n_new), main, off(ap)))
    check(alt[-n_new:] == NEW_GUI, "new GUI values missing from the alt list")
    check([main[off(lp) + 64 * (N_STOCK + j)] for j in range(n_new)]
          == [PROFILE_PIPE[g] for g in NEW_GUI], "new pipeline entries differ")
    check(struct.unpack_from("<I", main, off(SUPPORT_PTR_SITE) + 2)[0] == SUPPORT_NEW_TAB,
          "support-table pointer did not take")
    check(main[off(SUPPORT_BOUND_SITE) + 1] == SUPPORT_N + len(SUPPORT_NEW),
          "support-table bound did not take")
    check([struct.unpack_from("<IHH", main, off(SUPPORT_NEW_TAB) + 8 * (SUPPORT_N + j))
           for j in range(len(SUPPORT_NEW))]
          == [(v, s, 0) for v, s in SUPPORT_NEW], "support-table entries did not take")
    a = olycompress.unpack(main, BLOB_A_OFF)
    check(all(struct.unpack_from("<I", a, s - BLOB_A)[0] == ACCEPT_NEW for s in ACCEPT_SITES),
          "canSettingValue entries did not take")
    g = olycompress.unpack(main, BLOB_B_OFF)
    if "--gate-code" in sys.argv:
        check(bytes(g[GATE_SITE - BLOB_B:GATE_SITE - BLOB_B + 2]) == GATE_NEW, "gate branch did not take")
    else:
        check(all(struct.unpack_from("<I", g, TOGGLES - BLOB_B + 8 * r + 4)[0] == TOGGLE_NEW_ONOFF
                  for r, _, _ in TOGGLE_ROWS), "toggle entries did not take")
        if NEEDS_GATE_MARKS:
            check(all(bytes(g[addr - BLOB_B:addr - BLOB_B + 2]) == bytes.fromhex(new)
                      for addr, _, new in GATE_MARKS), "gate accept markers did not take")
    if "--no-ring" not in sys.argv:
        for addr, old, new in RING_EDITS:
            o = addr - BLOB_B
            check(bytes(g[o:o + len(new) // 2]) == bytes.fromhex(new), "ring site %#x did not take" % addr)
        check([struct.unpack_from("<IIIII", g, RING_TABLE_NEW - BLOB_B + 20 * (RING_N + j))
               for j in range(len(RING_NEW))] == list(RING_NEW), "ring records did not take")
        print("  ring: %d records, %d builder sites OK" % (RING_N + len(RING_NEW), len(RING_EDITS)))
    if "--no-picker-names" not in sys.argv:
        check([struct.unpack_from("<IHHI", main, off(TEXT_B_NEW) + 12 * (TEXT_B_N + j))
               for j in range(len(TEXT_B_NEW_RECS))] == list(TEXT_B_NEW_RECS),
              "text list B rows did not take")
        for ptr, cnt in TEXT_B_DESCS:
            check(struct.unpack_from("<I", g, ptr - BLOB_B)[0] == TEXT_B_NEW,
                  "text list B pointer did not take")
            check(struct.unpack_from("<I", g, cnt - BLOB_B)[0] == TEXT_B_COUNT_NEW,
                  "text list B count did not take")
    if "--no-cell-names" not in sys.argv:
        check([struct.unpack_from("<II", g, CELL_TAB_NEW - BLOB_B + 8 * (CELL_N + j))
               for j in range(len(NEW_GUI))]
              == [(gui, CELL_ICON_SID[gui]) for gui in NEW_GUI], "PM cell name rows did not take")
        for addr in CELL_BASES:
            check(struct.unpack_from("<I", g, addr - BLOB_B)[0] == CELL_TAB_NEW,
                  "PM cell name base did not take")
        for addr in CELL_COUNTS:
            check(g[addr - BLOB_B] == CELL_N + len(NEW_GUI), "PM cell name count did not take")
        check(bytes(g[CELL_GATE - BLOB_B:CELL_GATE - BLOB_B + len(CELL_GATE_NEW)]) == CELL_GATE_NEW,
              "PM cell name gate did not take")
        print("  PM cell names: %d entries, %d base sites, gate OK"
              % (CELL_N + len(NEW_GUI), len(CELL_BASES)))
    print("  verify: record %s, alt tail %s, pipelines %s OK"
          % (rec.hex(" "), [hex(v) for v in alt[-n_new:]],
             "/".join(str(PROFILE_PIPE[g]) for g in NEW_GUI)))



def patch_pm7(main, name_sid=0xABD):
    """v0x2500 in-place repurpose of PM 7 (i-Enhance) as Color Profile (pipeline 11).
    No tables are relocated and no new Picture Mode value is added."""
    m = bytearray(main)
    off = lambda a: a - BASE  # noqa: E731
    # 1. Picture Mode validator main list: PM 7 entry is index 0.
    alt = list(struct.unpack_from("<%dI" % N_STOCK, m, off(ALT)))
    check(alt[0] == 0x7, "stock Picture Mode alt list does not start with 7")
    e = off(LIST)
    check(struct.unpack_from("<I", m, e)[0] == 0x7,
          "stock Picture Mode list entry 0 is not PM 7")
    check(all(x == 0 for x in struct.unpack_from("<15I", m, e + 4)),
          "stock PM 7 entry has unexpected fields")
    struct.pack_into("<I", m, e, 11)       # pipeline 11 = Color Profile
    print("  PM 7 pipeline: 7 (i-Enhance) -> 11 (Color Profile)")
    # 2. PM display names in blob B: replace i-Enhance SIDs with 0xABD.
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    g = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(g)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    def go(a):
        return a - BLOB_B
    check(struct.unpack_from("<2I", g, go(NAME_TABLE)) == (0x7, 0x91),
          "PM name table row 0 is not i-Enhance")
    struct.pack_into("<I", g, go(NAME_TABLE) + 4, name_sid)
    check(struct.unpack_from("<2I", g, go(CELL_TAB)) == (0x7, 0xCA9),
          "PM cell name row 0 is not i-Enhance")
    struct.pack_into("<I", g, go(CELL_TAB) + 4, name_sid)
    v, typ, sid, cond = struct.unpack_from("<IHHI", g, go(TEXT_B))
    check((v, typ, sid) == (0x7, 4, 0x91), "picker text row 0 is not i-Enhance")
    struct.pack_into("<H", g, go(TEXT_B) + 6, name_sid)
    cg = olycompress.pack(bytes(g))
    check(len(cg) <= (BLOB_END - BASE) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < csz:
        m[BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(cg))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(bytes(m), BLOB_B_OFF) == bytes(g),
          "recompressed blob B does not decode to the edit")
    print("  PM 7 names: i-Enhance 0x91/0xca9 -> Color Profile 0x%x" % name_sid)
    return bytes(m)

def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    if "--all" in argv and "--low" in argv:
        print("refusing: --all and --low cannot be combined (the support table and the 32-entry list would overlap)")
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390 and b0["info"]["flags"] == 0x100,
          "first block is not the E-M1 III main code block")
    new_main = patch_main(b0["plain"])
    verify(new_main)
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
        diff = sum(1 for x, y in zip(fw, out) if x != y)
        print("  file bytes changed: %d" % diff)
    print("  main block version: %#06x" % struct.unpack_from("<H", again[0]["head"], 16)[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
