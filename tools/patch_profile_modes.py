#!/usr/bin/env python3
"""
patch_profile_modes.py - enable the hidden Color Profile (SCP value 54 / 0x36) and
Monochrome Profile (SCP value 57 / 0x39) Picture Modes on the E-M1 Mark III 1.6.
EXPERIMENTAL: verified statically and in the OM-Emu emulator, NOT on a camera.

  python3 tools/patch_profile_modes.py IN.BIN OUT.BIN [--version 0x1720] [--low]
                                        [--gate-code] [--labels] [--report]

IN.BIN must be the official E-M1 Mark III 1.6 firmware.

What it changes (all checked byte-for-byte before writing):

  1. Validator record of 0x6f MODE_COLORTONE at 0x604da7bc: list/alt pointers
     point at new copies and the byte count goes 0x680 -> 0x700. The new main
     list is the 26 stock 64-byte entries + Color Profile (pipeline 11) and
     Monochrome Profile (12), copied from the stock dial-less list DIAL_NON
     (0x385). The new alt list is the 26 stock GUI values + 0x36 (54) and
     0x39 (57). This is what turns a stored GUI value into a pipeline type:
     0x602dc11c searches the alt list and returns the index, index 0 is
     skipped by the picture-mode loader.
  2. canSettingValue jump table (blob A): the entries for GUI 0x36 and 0x39 at
     0x60b7db34 / 0x60b7db40 point at the "reject" stub 0x608d7865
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
     0x611cfbc0 reads ONOFF == 1. Entries 24/25 are {0x36, 0x40e} and
     {0x39, 0x411}; 0x40e/0x411 are not user-accessible on this body and read
     0. They are pointed at 0x2f5 MODE_SET5_Q instead, whose validator domain
     is exactly {1}. --gate-code patches the branch at 0x60df9007
     (BNE skip -> BNE keep) instead, which keeps every value present in the
     toggle table regardless of its ONOFF.

  4. Ring visibility (blob B): the SCP Picture Mode picker ring is built by
     0x60df721e from the 41-record variant table 0x611cedb8 (20 B each). The
     table is copied to the reference-free blob-B tail at 0x612dcd20 with two
     more records ({0x36,0x40e,0x36}, {0x39,0x411,0x39}), and inside the builder
     the six hard-coded 41 counts become 43 and the five table references point
     at the new table. Without this the values are mapped correctly but never
     appear in the picker. --no-ring skips it.

  5. Picker names (blob B): the picker and the SCP PM cell read the 68-record PM
     text list B at 0x611ec244 through two {list, count} descriptor copies at
     0x611ef13c/0x611ef140 and 0x611ef1a4/0x611ef1a8. 0x36 has no row there
     (blank name) while 0x39 already has one. The list is copied to 0x600d9c00
     with one more row {0x36, 4, sid 0xabd "Color Profile 1"} and both
     descriptor copies are repointed (count 0x44 -> 0x45).
     --no-picker-names skips it.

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
NON_LIST, NON_ALT = 0x604C3DF4, 0x604AEFC4
N_STOCK, ELEM = 26, 64
STOCK_MODES = [7, 1, 2, 3, 4, 5, 6, 8, 10, 9, 100, 101, 102, 103, 104, 105,
               106, 107, 108, 109, 119, 120, 121, 122, 123, 124]
STOCK_ALT = [7, 0, 1, 2, 5, 3, 6, 0x14, 0x1c, 0x15, 8, 9, 10, 11, 12, 13, 14,
             15, 16, 17, 18, 19, 0x1a, 0x1b, 0x3c, 0x3f]
NEW_GUI = [0x36, 0x39]                      # 54 Color Profile, 57 Monochrome Profile
NEW_LIST, NEW_ALT = 0x600D7000, 0x600D7700
FREE_LO, FREE_HI = 0x600D6FF0, 0x600D7800
if "--low" in sys.argv:
    NEW_LIST, NEW_ALT = 0x600D6400, 0x600D6B00
    FREE_LO, FREE_HI = 0x600D63F0, 0x600D6B80

# 2. canSettingValue (blob A) and its per-value support table
ACCEPT_SITES = (0x60B7DB34, 0x60B7DB40)
ACCEPT_STOCK, ACCEPT_NEW = 0x608D7865, 0x608D7861
SUPPORT_TAB, SUPPORT_N = 0x60496250, 53
SUPPORT_ENTRY = 8                            # {u32 GUI value, u16 returned setting, u16 0}
SUPPORT_PTR_SITE = 0x602D8750                # MOV 0x60496250,a0
SUPPORT_PTR_STOCK = bytes.fromhex("fcd050624960")
SUPPORT_BOUND_SITE = 0x602D8763              # CMP 53,d3
SUPPORT_BOUND_STOCK = bytes.fromhex("af35")
SUPPORT_NEW_TAB = 0x600D6900
SUPPORT_NEW = ((0x36, 0x2F5), (0x39, 0x2F5))  # GUI value -> always-1 setting

# 3. ONOFF filter (blob B)
TOGGLES = 0x611CFBC0
TOGGLE_ROWS = ((24, 0x36, 0x40E), (25, 0x39, 0x411))
TOGGLE_NEW_ONOFF = 0x2F5                      # MODE_SET5_Q, validator domain {1}
GATE_SITE = 0x60DF9007
GATE_STOCK, GATE_NEW = bytes.fromhex("c906"), bytes.fromhex("c902")

# optional labels (blob B)
PM_LIST = 0x6129F4C4
LABEL_ROWS = {30: (0x39, 0x48B, 0xAC8), 31: (0x3A, 0x48B, 0xAC9), 32: (0x3B, 0x48B, 0xACA)}

# 4. ring visibility (blob B): the PM picker ring is built by 0x60df721e from the
# 41-record variant table 0x611cedb8 (20 B each). Extend the table and the six
# hard-coded counts and five table references inside the builder, in place.
RING_TABLE, RING_N = 0x611CEDB8, 41
RING_TABLE_NEW = 0x612DCD20              # reference-free blob-B tail
RING_NEW = ((0x36, 0x40E, 0x36, 0, 0),   # value, ONOFF, gui, variant, callback
            (0x39, 0x411, 0x39, 0, 0))
RING_FUNC = 0x60DF721E
NZ = lambda a: struct.pack("<I", a)      # noqa: E731
RING_EDITS = [  # (address, stock bytes, new bytes)
    (0x60DF744E, "9f29", "9f2b"),                 # MOV 41,a3
    (0x60DF7462, "8029", "802b"),                 # MOV 41,d0 item count
    (0x60DF7556, "8029", "802b"),                 # MOV 41,d0 log arg
    (0x60DF76AF, "af29", "af2b"),                 # CMP 41,d3 loop bound
    (0x60DF76C6, "8029", "802b"),                 # MOV 41,d0 reverse count
    (0x60DF775E, "8a29", "8a2b"),                 # MOV 41,d2 reverse index
    (0x60DF75B2, "fcd3b8ed1c61", "fcd3" + NZ(RING_TABLE_NEW).hex()),
    (0x60DF7705, "fcddb8ed1c61", "fcdd" + NZ(RING_TABLE_NEW).hex()),
    (0x60DF7729, "fcd2b8ed1c61", "fcd2" + NZ(RING_TABLE_NEW).hex()),
    (0x60DF77E5, "fca5b8ed1c61", "fca5" + NZ(RING_TABLE_NEW).hex()),
    (0x60DF77F0, "fca5c0ed1c61", "fca5" + NZ(RING_TABLE_NEW + 8).hex()),
]

# 5. picker names (blob B + plain space): the picker and the SCP PM cell read the
# 68-record PM text list B at 0x611ec244 through two {list, count} descriptor
# copies. 0x36 has no row (blank name) and 0x39 already has one. The list is
# relocated with one more row and both descriptor copies are repointed.
TEXT_B, TEXT_B_N = 0x611EC244, 68
TEXT_B_NEW = 0x600D9C00
TEXT_B_DESCS = ((0x611EF13C, 0x611EF140), (0x611EF1A4, 0x611EF1A8))
TEXT_B_COUNT_STOCK, TEXT_B_COUNT_NEW = 0x44, 0x45
TEXT_B_NEW_REC = (0x36, 4, 0xABD, 0x611E78F4)  # {value, type 4, sid "Color Profile 1", cond}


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
    non = [bytes(m[off(NON_LIST) + ELEM * k:off(NON_LIST) + ELEM * (k + 1)]) for k in range(N_STOCK)]
    non_alt = list(struct.unpack_from("<%dI" % N_STOCK, m, off(NON_ALT)))
    new_entries = []
    for gui in NEW_GUI:
        k = non_alt.index(gui)
        e = non[k]
        check(e[0] in (11, 12) and set(e[1:]) == {0},
              "DIAL_NON entry for GUI %#x is not a plain pipeline %d entry" % (gui, e[0]))
        new_entries.append(e)
    check([e[0] for e in new_entries] == [11, 12], "DIAL_NON pipelines are not 11/12")
    check(set(m[off(FREE_LO):off(FREE_HI)]) == {0xff}, "target area is not free 0xff padding")
    new_list = b"".join(stock + new_entries)
    new_alt = struct.pack("<%dI" % (N_STOCK + len(NEW_GUI)), *(STOCK_ALT + NEW_GUI))
    m[off(NEW_LIST):off(NEW_LIST) + len(new_list)] = new_list
    m[off(NEW_ALT):off(NEW_ALT) + len(new_alt)] = new_alt
    rec = bytearray(STOCK_REC)
    struct.pack_into("<IIH", rec, 4, NEW_LIST, NEW_ALT, len(new_list))
    m[off(REC):off(REC) + 20] = rec
    print("  validator: 0x6f now %d entries, GUI %s -> pipeline 11/12"
          % (N_STOCK + len(NEW_GUI), " ".join("%#x" % g for g in NEW_GUI)))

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
    print("  canSettingValue: %d entries 0x36/0x39 -> accept; blob A %#x -> %#x"
          % (len(ACCEPT_SITES), asz, len(ca)))

    # ---------------------------------------------------------- 3. blob B
    bsz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    g = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(g)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + bsz]),
          "blob B does not recompress identically")
    for row, gui, onoff in TOGGLE_ROWS:
        o = TOGGLES - BLOB_B + 8 * row
        check(struct.unpack_from("<II", g, o) == (gui, onoff), "toggle entry %d differs" % row)
        if "--gate-code" not in sys.argv:
            struct.pack_into("<I", g, o + 4, TOGGLE_NEW_ONOFF)
    if "--gate-code" in sys.argv:
        o = GATE_SITE - BLOB_B
        check(bytes(g[o:o + 2]) == GATE_STOCK, "ONOFF branch differs")
        g[o:o + 2] = GATE_NEW
        print("  ONOFF filter: branch at %#x %s -> %s" % (GATE_SITE, GATE_STOCK.hex(), GATE_NEW.hex()))
    else:
        print("  ONOFF filter: toggle entries 24/25 -> ONOFF %#x" % TOGGLE_NEW_ONOFF)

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
        print("  ring: %d -> %d records at %#x, %d builder sites (GUI 0x36/0x39 visible)"
              % (RING_N, RING_N + len(RING_NEW), RING_TABLE_NEW, len(RING_EDITS)))

    # --------------------------------------- 5. picker names (blob B + plain)
    if "--no-picker-names" not in sys.argv:
        rows = [bytes(g[TEXT_B - BLOB_B + 12 * k:TEXT_B - BLOB_B + 12 * (k + 1)])
                for k in range(TEXT_B_N)]
        check(all(struct.unpack_from("<I", r)[0] != TEXT_B_NEW_REC[0] for r in rows),
              "text list B already has a row for GUI 0x36")
        new_rows = b"".join(rows + [struct.pack("<IHHI", *TEXT_B_NEW_REC)])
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
              % (TEXT_B_N + 1, TEXT_B_NEW, len(TEXT_B_DESCS)))
    if "--labels" in sys.argv:
        for row, (val, old_sid, new_sid) in sorted(LABEL_ROWS.items()):
            o = PM_LIST - BLOB_B + 12 * row
            v, typ, sid, cond = struct.unpack_from("<IHHI", g, o)
            check((v, typ, sid) == (val, 4, old_sid), "PM row %d differs" % row)
            struct.pack_into("<H", g, o + 6, new_sid)
        print("  labels: PM rows 30-32 -> Monochrome Profile 1-3")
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
    check((rec[:4], nb) == (STOCK_REC[:4], 0x700), "validator record did not take")
    alt = list(struct.unpack_from("<28I", main, off(ap)))
    check(alt[-2:] == NEW_GUI, "new GUI values missing from the alt list")
    check([main[off(lp) + 64 * k] for k in (26, 27)] == [11, 12], "new pipeline entries differ")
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
    if "--no-ring" not in sys.argv:
        for addr, old, new in RING_EDITS:
            o = addr - BLOB_B
            check(bytes(g[o:o + len(new) // 2]) == bytes.fromhex(new), "ring site %#x did not take" % addr)
        check([struct.unpack_from("<IIIII", g, RING_TABLE_NEW - BLOB_B + 20 * (RING_N + j))
               for j in range(len(RING_NEW))] == list(RING_NEW), "ring records did not take")
        print("  ring: %d records, %d builder sites OK" % (RING_N + len(RING_NEW), len(RING_EDITS)))
    if "--no-picker-names" not in sys.argv:
        check(struct.unpack_from("<IHHI", main, off(TEXT_B_NEW) + 12 * TEXT_B_N) == TEXT_B_NEW_REC,
              "text list B row did not take")
        for ptr, cnt in TEXT_B_DESCS:
            check(struct.unpack_from("<I", g, ptr - BLOB_B)[0] == TEXT_B_NEW,
                  "text list B pointer did not take")
            check(struct.unpack_from("<I", g, cnt - BLOB_B)[0] == TEXT_B_COUNT_NEW,
                  "text list B count did not take")
    print("  verify: record %s, alt tail %s, pipelines 11/12 OK"
          % (rec.hex(" "), [hex(v) for v in alt[-2:]]))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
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
