#!/usr/bin/env python3
"""Color Profile rows on menu page D1 (E-M1 Mark III 1.6).

  python3 tools/patch_profile_menu.py IN.BIN OUT.BIN [--version 0x1600] [--report]

IN.BIN must be the official OLY_E_139_1600_0000_0000.BIN (modcore.verify_stock).

What it does
------------
* Locates D1 in the Custom Menu by its label, not by an assumed address: it
  scans the whole main image for the 20-byte page record whose title GUI
  record is {type 4, sid 0xb74} ("D1. Disp/.../PC"), keeps the records whose
  page id is in the Custom tab's page list 0x611ca85e and whose condition and
  row pointer are real image addresses, and byte-checks all five stock rows of
  each.  On stock 1.6 there are three copies: 0x611b39f8 (row-detail lookup
  table 0x611b391c), 0x611e17c8 (the TFT menu model table 0x611e16ec, whose
  pointer the menu object holds at +0x2354 - the copy the drawn page reads)
  and 0x6120b0c8 (a third copy, table 0x6120b0a8).  All three are repointed.
* Relocates D1's detail row list into main-block 0xff padding and appends 37
  rows:
    - "Color Profiles" (setting 0x386, property 0xf6b1): a 3-entry picker
      {Color Profile 1, 2, 3} -> values 1, 2, 3.
    - 36 channel rows, profile n (1..3) x channel i (0..11), setting
      0x399 + 12*(n-1) + i (property 0xf6fa[12*(n-1)+i]): each is an
      11-entry picker -5..+5, i.e. the stock -5..+5 value domain.
* Composes tools/patch_color_profile_defaults.py (onoff + entry sync): when
  0x386 is written the selected preset is copied to the active mirror
  0x38d..0x398 (property 0xf6ea) and 0x40e..0x410 are forced to 1.  That is
  the "entering a profile writes the selector and the ONOFFs" behaviour:
  with this menu there is no separate profile page, picking the profile is
  the entry action.  Lab-verified in this build: 0x386 = 2 -> 0x38d/0x38e
  take profile 2's values and 0x40e..0x410 stay 1.
* --lab-json PATH writes an E-M1 III Mod Builder pack (mods.json) for
  OM-Emu --patch PATH#profile_menu, with a stock anchor over the edits.

Known limit (lab, E139, 1.6): D1 draws at most five rows.  The menu object at
0x61b11ff0 (class vtable 0x611cb4f4) holds the visible id list: count at +0x48
and a u16 id array at +0x50.  At D1 it is [0xd04,0xce6,0xd1b,0x13e7,0x13a4,1,0,0]
- the five D1 ids followed by template words - and the five ids are a direct
copy of the boot template at 0x6027db7e (changing ring word 4 changes visible
slot 4).  The count (5) is written once when the page opens; the page record's
n only bounds the row-id search at draw time (n=2 shows 2 rows, n=0 none,
n>=5 five - verified), it does not raise the visible count.  No page-table,
descriptor-list or ring edit raises it (all three tables and the ring were
tried in the image), so showing more than five rows needs the boot builder of
that window patched in code.  The row's picker is likewise not driven by the
row's option list: the picker reads the option-value RAM hash (id -> values),
which has no record for 0x386 on stock, so OK shows only the help text.
`--visible SLOT=ID` replaces one template word (default: none), which is the
only data-only way to make an appended row draw today (the stock row in that
slot is lost).

Why the rows are flat, not a 3-level tree
-----------------------------------------
The stock menu framework has no nested-page field for a row: a row's target is
a value-editor descriptor (T2 map {setting, -> {min,max}}) or, on the Custom
Menu, a code-built page factory.  A row-local option list only produces a
one-level picker (lab: Art LV Mode's mode1/mode2 picker comes from the row list
at +24).  A genuine Color Profiles -> Profile n -> channels tree therefore
needs a new pending/factory *function*, not data; that is the lifted PEN-F
editor route (docs/PENF_EDITOR_PORT.md), which is not integrated in this build.
This tool keeps the requested grouping by ordering: the selector first, then
profile 1's 12 channels, profile 2's, profile 3's.

Mirror mapping: the composed hook uses the direct mapping
    0x38d+i = preset[idx*12+i],  idx = sel < 2 ? 0 : (sel == 2 ? 1 : 2)
(the port's patch_color_profile_defaults.py:1 live-view packer match), not the
(8+r) mod 12 rotation.  The rotation exists because the lifted PEN-F editor
binds its rows to preset indices 10..21; here each profile's channel i is
bound to preset index 12*(n-1)+i, so identity preserves the channel order.

Extending with Hue / Lightness later
-----------------------------------
The rows are plain {setting id, picker list} records.  Hue and Lightness are
the same shape one property group further on: hue presets start at 0x3a5 and
lightness at 0x3b1 (per profile, 12 each, property map 0xf6fb/0xf6fc).  Append
them exactly like the saturation rows - one row per channel per profile plus a
shared 11-entry picker list - and extend the profile-sync hook's index range if
they should also reach the active mirror.  No structure changes are needed.

Not camera-tested.  Lab (OM-Emu E139, 1.6): the hook passes; every D1 page
record is repointed to 42 rows; with `--visible 4=0x386` the Color Profiles row
draws on D1 (frame 5bce7583753aaa74, its help "Sets the saturation." on OK);
without it D1 keeps its five stock rows (frame 24351f78680d29a6) because the
visible window count is fixed at five.

Picker findings (2026-12-23, E139 1.6)
--------------------------------------
The option-value hash was located on this body (it is the settings descriptor
registry): 128 bucket heads at 0x62119a40, 1422 nodes {-> record, -> next} at
0x62119c40 (8 B each), built once at boot by 0x602dc744 from the 1422 x 20 B
static table 0x604da438 {u16 id, u16 0x80, -> values, 0, u16 size, u16 elem,
u32 kind}.  The builder's only caller is 0x602db595
(`call 0x602dc744,[d2,a2,a3],12; clr d0; ret [],4`); nodes append at the chain
tail, so bucket 0x386 & 127 = 6 is headed by the node of table record 164
(0x6211a160).  The lookup is 0x602dc79b (by id) / 0x602dc7c5 (by id and key).

0x386 already has a stock record, 0x604debf0: values {0,1,2,3} (u8), kind
0x101.  So the empty picker is NOT a missing option record.  The picker is a
page: a row id opens one only through the per-id UI tables (page records,
controllers, submenu entries), and D1 rows reach their pages that way (e.g.
0x13e7 opens the Monitor/Speaker checkbox page at 0x60fcb5d8's table entry);
the option record alone does not create one.  The row's +24 option list only
feeds the value column and the generic row handler 0x60e0e09d ->
0x60e08efa, which accepts entry kinds {1,2,5,6,7,8,9,10,11} for picker
processing but not kind 4.  Prepending a shadow record with kind-5 8-bit text
values breaks SET: the scalar setter reads the record's values as the
descriptor list (NavError "not in the descriptor list").  A working 3-option
picker therefore needs a new page/controller binding for 0x386 (or the
lifted PEN-F editor), not just data.
"""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw        # noqa: E402
import modcore      # noqa: E402
import patch_color_profile_defaults as defaults  # noqa: E402

BASE = 0x60021020

# ---------------------------------------------------------------- D1 location
# The three D1 page records are found by content, not by address: 20-byte
# {u16 page id, u16 n, u32 title {type 4, sid 0xb74}, u32 cond, u32 rows, u32 extra}
# Verified stock copies (page id 0xcd8, 5 rows):
#   0x611b39f8  table 0x611b391c (row-detail lookup; reads the list at draw)
#   0x611e17c8  table 0x611e16ec (TFT menu model; object +0x2354 points here)
#   0x6120b0c8  table 0x6120b0a8 (third copy)
D1_TITLE_SID = 0xB74                     # "D1. Disp/@A001@/PC"
PAGE_TITLE_TYPE = 4
TAB_LIST, TAB_N = 0x611CA85E, 22          # Custom tab page list (u16 page ids)
COND = 0x611AC538
STOCK_D1_ROWS = ((0xD04, 0x50), (0xCE6, 0x95), (0xD1B, 0xCC), (0x13E7, 0xBD6), (0x13A4, 0x975))
# visible-row window template: the menu object copies it word by word; its
# length is fixed by the boot builder (see the docstring)
VISIBLE = 0x6027DB7E
STOCK_WINDOW = (0xD04, 0xCE6, 0xD1B, 0x13E7, 0x13A4)

# ---------------------------------------------------------------- new rows
PROF_SEL = 0x386                         # profile selector, property 0xf6b1
SAT0, NSETS, NCH = 0x399, 3, 12           # saturation presets, property 0xf6fa[0..35]
SECTOR_SID = (0xACC, 0xACD, None, 0xACE, 0xACF, None, 0xAD0, None, 0xAD1, None, 0xAD2, 0xAD3)
# firmware sector order: Yellow, Orange, Orange-Red, Red, Magenta, Violet, Blue,
# Blue-Cyan, Cyan, Green-Cyan, Green, Yellow-Green  (None = new string below)
CP_SIDS = (0xABD, 0xABE, 0xABF)           # "Color Profile 1..3"

# ---------------------------------------------------------------- new home
DATA = 0x600D8010                        # main-block 0xff padding, below 0x600d9000
ROWS = DATA
PROF_OPT = ROWS + 42 * 36                 # 3 x 12
CH_OPT = PROF_OPT + 3 * 12                # 11 x 12
LABELS = CH_OPT + 11 * 12                 # ASCII "-5".."+5"
DATA_END = LABELS + 11 * 4
FREE_HI = 0x600D9000

# ---------------------------------------------------------------- language
LANG_SEC, LANG_TAB, LANG_RAM = 0x223C00, 0x32C9C, 0xa402b560
LANG_RUN = 0x36A90                       # verified zero run after the trailer
EMPTY_STR = 8
NEW_SIDS = (
    (0xF59, "Color Profiles"),
    (0xF5A, "Orange-Red"),
    (0xF5B, "Violet"),
    (0xF5C, "Blue-Cyan"),
    (0xF5D, "Green-Cyan"),
    (0xF5E, "Sets the saturation."),
)
SID_PROFILES, SID_HELP = 0xF59, 0xF5E
SECTOR_NEW = {2: 0xF5A, 5: 0xF5B, 7: 0xF5C, 9: 0xF5D}


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def u16(img, a):
    return struct.unpack_from("<H", img, off(a))[0]


def u32(img, a):
    return struct.unpack_from("<I", img, off(a))[0]


def label(sid):
    """type-4 label entry inside a menu row: {u16 type 4, u16 sid, u32 cond}."""
    return struct.pack("<HHI", 4, sid, COND)


def locate_d1(img, stock=True):
    """Every 20-byte D1 page record in the image, ascending.

    A record is kept when its title word is {type 4, sid 0xb74}, its page id is
    in the Custom tab list, its n is 1..0x40 and its condition and row pointer
    are image addresses (the inline {page id, title, cond, next page id} lists
    fail the row-pointer test).  Stock has three; each starts with the same
    five descriptor rows.
    """
    page_ids = [u16(img, TAB_LIST + 2 * j) for j in range(TAB_N)]
    title = (D1_TITLE_SID << 16) | PAGE_TITLE_TYPE
    hi = BASE + len(img)
    recs = []
    for a in range(0, len(img) - 20, 4):
        pid, n = struct.unpack_from("<HH", img, a)
        if struct.unpack_from("<I", img, a + 4)[0] != title:
            continue
        cond, rows = struct.unpack_from("<II", img, a + 8)
        if pid not in page_ids or not 1 <= n <= 0x40:
            continue
        if not (BASE <= cond < hi and BASE <= rows < hi):
            continue
        recs.append(BASE + a)
    check(recs, "no D1 page record (title sid %#x) found" % D1_TITLE_SID)
    if stock:
        check(len(recs) == 3, "D1 page records found: %s (expected 3)" % [hex(r) for r in recs])
        for a in recs:
            check(u16(img, a) == 0xCD8 and u16(img, a + 2) == len(STOCK_D1_ROWS),
                  "D1 record %#x is not page 0xcd8 with %d rows" % (a, len(STOCK_D1_ROWS)))
            rows = u32(img, a + 12)
            for j, (sid, tsid) in enumerate(STOCK_D1_ROWS):
                r = rows + 36 * j
                check(u16(img, r) == sid and u16(img, r + 10) == tsid,
                      "D1 record %#x row %d is not %#x/%#x" % (a, j, sid, tsid))
    return recs


def mods_claims(mods_path):
    claims = []
    if not os.path.exists(mods_path):
        return claims
    with open(mods_path) as fh:
        doc = json.load(fh)
    for mod in doc.get("mods", []):
        for edit in mod.get("edits", []):
            block, addr, hexs = edit[:3]
            if block == 0:
                a = int(addr, 0)
                claims.append((a, a + len(hexs) // 2, mod.get("id", "?")))
    return claims


def build_main(main, visible=()):
    img0 = bytearray(modcore.runtime_image(main))
    recs0 = locate_d1(img0)
    stock_rows = u32(img0, recs0[0] + 12)
    check(set(img0[off(DATA):off(FREE_HI)]) == {0xFF},
          "data area %#x..%#x is not free 0xff padding" % (DATA, FREE_HI))
    here = os.path.dirname(os.path.abspath(__file__))
    for lo, hi, who in mods_claims(os.path.join(here, "..", "builder", "mods.json")):
        check(hi <= DATA or lo >= FREE_HI, "data area overlaps mods.json edit %s %#x..%#x" % (who, lo, hi))

    # the composed hook first: its stub sits in main-block padding below our data
    main2 = defaults.patch(main, onoff=True, entry=True)
    stub_end = defaults.STUB + len(defaults.STUB_BYTES)
    check(stub_end <= DATA, "defaults stub %#x..%#x overlaps data at %#x" % (defaults.STUB, stub_end, DATA))
    img = bytearray(modcore.runtime_image(main2))
    recs = locate_d1(img, stock=False)
    check(recs == recs0, "D1 page records moved under the defaults hook")
    for a in recs:
        check(bytes(img[off(a):off(a) + 20]) == bytes(img0[off(a):off(a) + 20]),
              "D1 record %#x changed under the defaults hook" % a)
    check(set(img[off(DATA):off(FREE_HI)]) == {0xFF},
          "the defaults hook touched our data area")

    # ------------------------------------------------------------ option lists
    prof = [struct.pack("<IHHI", n, 4, CP_SIDS[n - 1], COND) for n in (1, 2, 3)]
    img[off(PROF_OPT):off(PROF_OPT) + 3 * 12] = b"".join(prof)
    pos = LABELS
    ch = []
    for v in range(-5, 6):
        lab = ("%+d" % v if v else "0").encode() + b"\0"
        img[off(pos):off(pos) + len(lab)] = lab
        ch.append(struct.pack("<IHHI", v & 0xFFFFFFFF, 1, EMPTY_STR, pos))
        pos += (len(lab) + 3) & ~3
    check(pos <= LABELS + 11 * 4, "ASCII labels overflow their slot")
    img[off(CH_OPT):off(CH_OPT) + 11 * 12] = b"".join(ch)

    # ------------------------------------------------------------ rows
    def row(sid, n, title, help_sid, lst):
        # 36-byte menu row: id/n, 0, title, help, list, 0, list2
        return (struct.pack("<HH", sid, n) + b"\0" * 4 + label(title) + label(help_sid)
                + struct.pack("<III", lst, 0, 0))

    rows = [bytes(img[off(stock_rows) + 36 * j:off(stock_rows) + 36 * (j + 1)]) for j in range(5)]
    rows.append(row(PROF_SEL, 3, SID_PROFILES, SID_HELP, PROF_OPT))
    for s in range(NSETS):
        for c in range(NCH):
            rows.append(row(SAT0 + 12 * s + c, 11, SECTOR_SID[c] or SECTOR_NEW[c], SID_HELP, CH_OPT))
    check(len(rows) == 42, "row count %d" % len(rows))
    check(len(b"".join(rows)) == 36 * len(rows), "row size")
    img[off(ROWS):off(ROWS) + 36 * len(rows)] = b"".join(rows)

    # ------------------------------------------------------------ visible window
    for slot, sid in visible:
        check(0 <= slot < len(STOCK_WINDOW), "visible slot %d out of range" % slot)
        a = VISIBLE + 2 * slot
        check(u16(img, a) == STOCK_WINDOW[slot],
              "visible slot %d is %#x, expected %#x" % (slot, u16(img, a), STOCK_WINDOW[slot]))
        check(sid in [u16(img, ROWS + 36 * k) for k in range(len(rows))],
              "visible id %#x is not one of the new rows" % sid)
        struct.pack_into("<H", img, off(a), sid)
        print("  visible window slot %d: %#x -> %#x (the stock row is replaced; the window count is fixed)"
              % (slot, STOCK_WINDOW[slot], sid))

    # ------------------------------------------------------------ repoint D1
    for a in recs:
        old_n, old_rows = u16(img, a + 2), u32(img, a + 12)
        struct.pack_into("<H", img, off(a) + 2, len(rows))
        struct.pack_into("<I", img, off(a) + 12, ROWS)
        print("  D1 page record %#x (page %#x): %d -> %d rows, list %#x -> %#x"
              % (a, u16(img, a), old_n, len(rows), old_rows, ROWS))
    return modcore.rebuild_main(main2, bytes(img))


def patch_lang(block1):
    b = bytearray(block1)
    o = LANG_SEC
    check(set(b[o + LANG_RUN:o + LANG_RUN + 0x150]) == {0}, "language zero run is not free")
    pos = LANG_RUN
    for sid, text in NEW_SIDS:
        ptr = struct.unpack_from("<I", b, o + LANG_TAB + 4 * sid)[0] if sid <= 0xF58 else 0
        check(not (LANG_RAM <= ptr < LANG_RAM + 0x36C00), "sid %#x already points into the section" % sid)
        enc = text.encode("utf-16-le") + b"\0\0"
        check(pos % 2 == 0 and pos + len(enc) <= LANG_RUN + 0x150, "no room for %r" % text)
        b[o + pos:o + pos + len(enc)] = enc
        struct.pack_into("<I", b, o + LANG_TAB + 4 * sid, LANG_RAM + pos)
        pos += (len(enc) + 3) & ~3
    return bytes(b)


def verify(main, block1):
    img = modcore.runtime_image(main)
    recs = locate_d1(img, stock=False)
    for a in recs:
        check(u16(img, a + 2) == 42 and u32(img, a + 12) == ROWS,
              "D1 record %#x repoint did not take" % a)
    check(set(img[off(DATA):off(DATA) + 36 * 42]) != {0xFF}, "rows not written")
    check(u16(img, ROWS) == 0xD04 and u16(img, ROWS + 36 * 5) == PROF_SEL, "row order differs")
    check(u16(img, ROWS + 36 * 6) == SAT0 and u16(img, ROWS + 36 * 41) == SAT0 + 35, "channel rows differ")
    for k in range(11):
        v = struct.unpack_from("<I", img, off(CH_OPT) + 12 * k)[0]
        check(v == (k - 5) & 0xFFFFFFFF, "channel option %d differs" % k)
    check(u32(img, defaults.PROP_SITE) != 0x1e838697, "defaults hook not installed")
    for sid, text in NEW_SIDS:
        if sid <= 0xF58:
            continue
        ptr = struct.unpack_from("<I", block1, LANG_SEC + LANG_TAB + 4 * sid)[0]
        check(ptr >= LANG_RAM, "sid %#x did not take" % sid)
        o = LANG_SEC + ptr - LANG_RAM
        got = block1[o:o + 2 * len(text)].decode("utf-16-le")
        check(got == text, "sid %#x text differs" % sid)
    print("  verify: %d D1 records -> 42 rows at %#x, pickers %#x/%#x, %d language sids"
          % (len(recs), ROWS, PROF_OPT, CH_OPT, len(NEW_SIDS)))


def runs(a, b):
    """[(start, end)] exact runs where two byte strings differ (equal length)."""
    check(len(a) == len(b), "run compare on different lengths")
    out, i, n = [], 0, len(a)
    while i < n:
        if a[i] != b[i]:
            j = i
            while j < n and a[j] != b[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def write_lab_json(path, mid, stock_main, new_main, stock_b1, new_b1):
    """An E-M1 III Mod Builder pack (mods.json) the OM-Emu lab takes as --patch FILE#ID.

    Block-0 addresses are run-time addresses with both blobs expanded; block-1
    addresses are offsets into the resource block.  stock_sha256 is the sha256
    of the stock bytes under the edits in their order, as the lab's reader
    wants.
    """
    simg, nimg = modcore.runtime_image(stock_main), modcore.runtime_image(new_main)
    edits, anchor = [], b""
    for a, b in runs(simg, nimg):
        edits.append([0, "0x%x" % (BASE + a), nimg[a:b].hex()])
        anchor += simg[a:b]
    for a, b in runs(stock_b1, new_b1):
        edits.append([1, "0x%x" % a, new_b1[a:b].hex()])
        anchor += stock_b1[a:b]
    doc = {"format": 1,
           "firmware": {"name": "OLY_E_139_1600_0000_0000.BIN", "sha256": modcore.STOCK_SHA256,
                        "size": modcore.STOCK_SIZE},
           "mods": [{"id": mid, "title": "Color Profiles on D1",
                     "description": "Color Profiles entry on menu page D1 with 3 profile pickers and "
                                    "36 saturation channel pickers; profile select syncs the mirror and ONOFFs.",
                     "camera": "not camera-tested", "requires": [],
                     "stock_sha256": hashlib.sha256(anchor).hexdigest(), "edits": edits}]}
    with open(path, "w") as fh:
        json.dump(doc, fh, indent=1)
    print("  lab pack %s#%s: %d edits, anchor %s" % (path, mid, len(edits), doc["mods"][0]["stock_sha256"][:16]))


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__)
        return 1
    src, dst = args[0], args[1]
    fw = olyfw.read(src)
    try:
        modcore.verify_stock(fw)
    except modcore.BuildError as e:
        sys.exit("refusing to patch: %s" % e)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    visible = []
    for i, a in enumerate(argv):
        if a == "--visible":
            slot, sid = argv[i + 1].split("=")
            visible.append((int(slot, 0), int(sid, 0)))
    plains[0] = build_main(plains[0], visible)
    plains[1] = patch_lang(plains[1])
    verify(plains[0], plains[1])
    if "--lab-json" in argv:
        write_lab_json(argv[argv.index("--lab-json") + 1],
                       argv[argv.index("--lab-id") + 1] if "--lab-id" in argv else "profile_menu",
                       blocks[0]["plain"], plains[0], blocks[1]["plain"], plains[1])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))
    check(len(out) == len(fw), "size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    if "--report" in argv:
        print("  file bytes changed: %d" % sum(1 for x, y in zip(fw, out) if x != y))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
