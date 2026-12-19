#!/usr/bin/env python3
"""Base ART filter + clones from one declarative spec (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_base_filter.py IN.BIN OUT.BIN [--version 0x17a0]
                                                          [--allow-unproven-cell]

The spec at the bottom of this file (FILTER) is the whole description of the
filter: one shared CELLS layout, one identity template and a list of CLONES that
may only change name/icon/variant and their parameter VALUES.  A clone that
tries to carry its own cell list is refused; a cell whose (slot, setting id,
picture mode) combination is not in the measured rendering matrix of
docs/ART_TONE_SLOTS.md is refused unless --allow-unproven-cell is given (then it
is printed as a warning).  A future filter is a new spec entry, not new code.

What is emitted for the spec in this file:

  * identity: a new named ART entry per clone, using unused variants of the
    Grainy Film family (the only ART mode whose slot-22/23 mono formatter draws
    a title/value).  The entries are built with the roster extension of
    tools/patch_art_menu_add.py (six name lists, ART roster, ART entry table,
    three Live PM lists, SCP icon/text lists, main PM list, selection map,
    English name string);
  * cells: slot 21 (Art Effect) gets a tone-table entry per clone subtype;
    slot 22 gets setting 0x1cc with its property remapped to Gradation
    (0x8eb9/0) and its direct-function record redirected to the Gradation
    editor; slot 23 keeps the mono-colour cell;
  * values: each clone's per-filter Gradation slot (patch_art_gradation_per_filter
    storage) is seeded from the spec;
  * params: the two clone keys get a zero colour A/B table and an identity
    matrix through small stubs (the tone curve stays on the stock normal
    Contrast path, the chain on the generic handler 0x60384ec7);
  * gradation: the 25-option Gradation list (stock 4 + 19 designed + Custom1/2)
    is installed by tools/patch_art_gradation.py as composed by the per-filter
    storage patch.

All edits are stock-byte checked.  Blob B is recompressed with olycompress and
decoded back, every block checksum is rebuilt, and a firmware that is not the
official 1.6 file is refused.

Lab status (OM-Emu E139): see docs/ART_BASE_FILTER.md.  Nothing was flashed.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modcore  # noqa: E402
import olycompress  # noqa: E402
import olyfw  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF, BLOB_B_END = 0x60c6c000, 0xc4afe0, 0x612f1000

# ---------------------------------------------------------------- spec
# One shared CELLS layout: every clone gets exactly this set.  Each cell:
#   slot         SCP template row (18..23)
#   role         what the cell is for
#   setting      the setting id the SCP fill writes into that slot
#   property     [property id, index] the cell value is read from (None: leave)
#   direct       direct-function record the OK handler must find for SETTING:
#                {"setting": editor setting id, "editor": editor class}
#   label        where the title text comes from
#   options      where the picker's option list comes from
CELLS = [
    {"slot": 21, "role": "effect", "setting": 0x172, "property": None,
     "direct": {"setting": 0x172, "editor": 0x44},
     "label": "art_effect_name_map", "options": "stock"},
    {"slot": 22, "role": "gradation", "setting": 0x1cc, "property": [0x8eb9, 0],
     "direct": {"setting": 0x69, "editor": 0x17},
     "label": "block2_name", "options": "gradation_25"},
    {"slot": 23, "role": "mono_color", "setting": 0x1ce, "property": None,
     "direct": {"setting": 0x1ce, "editor": 0x19},
     "label": "block2_name", "options": "stock"},
]

FILTER = {
    "id": "base",
    "title": "Base ART filter",
    # The host family is the measured mono-cell mode.  A clone is an unused
    # variant of it, so no clone can change the cell set (the family's fill
    # code decides slots 21..23).
    "identity": {
        "host_code": 0x68,          # Grainy Film
        "gui": 0x0c,
        "family": 0x16b,
        "icon_small": 0x1165,       # stock neutral icon (Gentle Sepia)
        "icon_large": 0x113f,
        "clones": [
            {"id": "base_a", "name": "Base I", "variant": 3,
             "values": {"gradation_index": 0}},     # Normal
            {"id": "base_b", "name": "Base II", "variant": 4,
             "values": {"gradation_index": 2}},     # High Key
        ],
    },
    # Shared layout.  Clones carry VALUES only; the invariant check below
    # refuses a clone with a "cells" key.
    "cells": CELLS,
    "params": {
        "curve": "normal_contrast",
        "colour_a": "zero",
        "colour_b": "zero",
        "matrix": "identity",
        "coefficient": "stock",
        "register": "stock",
    },
    "chain": {"dispatch": "generic", "modules": []},
}

# ---------------------------------------------------------------- rendering matrix
# Measured (docs/ART_TONE_SLOTS.md sections 5/6/7): (slot, setting id, mode class)
# -> does the cell draw a title and/or a value?  Anything not listed is unknown.
MODE_CLASS = {0x68: "Grainy"}     # host code -> mode class used by the matrix
RENDER_MATRIX = [
    # slot 21 is the ART effect cell: title from the art effect name map + picker.
    {"slot": 21, "setting": 0x172, "mode": "ART", "renders": True,
     "what": "title (art effect name map) + art effect picker, ART_TONE_SLOTS 4/5"},
    # slot 22 draws only in the mono-class Grainy Film mode.
    {"slot": 22, "setting": 0x1cc, "mode": "Grainy", "renders": True,
     "what": "Color Filter title/value + picker, ART_TONE_SLOTS 5/6.1"},
    {"slot": 22, "setting": 0x69, "mode": "ART", "renders": False,
     "what": "blank: the formatter is slot/mode bound, ART_TONE_SLOTS 6.1"},
    {"slot": 22, "setting": 0x1cc, "mode": "Pop Art", "renders": False,
     "what": "blank in Pop Art, ART_TONE_SLOTS 6.1"},
    # slot 23 is the second mono cell in Grainy Film.
    {"slot": 23, "setting": 0x1ce, "mode": "Grainy", "renders": True,
     "what": "Monochrome Color title/value + picker, ART_TONE_SLOTS 5/6.1"},
]

# ---------------------------------------------------------------- addresses
# Composed tools own:
#   patch_art_gradation            0x600dc000-0x600df000 (main padding)
#   patch_art_gradation_per_filter 0x612ec000-0x612f1000 (blob B tail)
#   patch_art_gradation_scp        0x612e0000-0x612e0100 stub, 0x612e0100 list
#   patch_art_menu_add             0x612dcd20-0x612e0000 (blob B tail)
# This tool owns 0x612e2000-0x612ec000 in the blob-B tail.
STUB_AREA = 0x612e4000
TONE_TAB, TITLE_TAB = 0x612e2000, 0x612e2200
TONE_SITE, TONE_SITE_STOCK, TONE_BOUND = 0x60e07cb6, bytes.fromhex("fcd068661d61"), 0x60e07cc8
TITLE_SITE, TITLE_SITE_STOCK, TITLE_BOUND = 0x60e1a716, bytes.fromhex("fcd04c341f61"), 0x60e1a73c
SCP_STUB = 0x612e0000
DIRECT_LIST = 0x612e0100                 # relocated by patch_art_gradation_scp
PROP_MAP = 0x604e4d90
COLOUR_HASH, COLOUR_HASH_N = 0x6053d884, 128
COLOUR_BRANCH = 0x603dbf6b               # BRA 0x603dbf88
COLOUR_BRANCH_STOCK = bytes.fromhex("ca1d")
MATRIX_BACK = 0x603dbfb8
COLOUR_BACK = 0x603dd438
PER_FILTER_TABLE = 0x612ec010           # patch_art_gradation_per_filter


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def extend_scp_text(tail, entries):
    """SCP panel-text rows for the clones, on top of the 25 Gradation rows."""
    import patch_art_menu_add as pma
    img = tail.img
    n = len(entries)
    text, cnt = struct.unpack_from("<II", img, pma.SCP_TEXT_HOLDER - BASE)
    check(cnt == 25, "SCP text list count %d, expected the 25 Gradation rows" % cnt)
    rows = [pma.get(img, text + 12 * k, 12) for k in range(cnt)]
    check([pma.parse_rec(r, 0)[0] for r in rows[:4]] == [3, 1, 2, 0], "SCP text rows differ")
    c = pma.parse_rec(rows[0], 0)[3]
    for j in range(n):
        rows.append(pma.rec(25 + j, 4, 0x47, c))
    new = tail.alloc(len(rows) * 12, 4, "SCP panel text list")
    tail.put(new, b"".join(rows))
    pma.edit(tail, pma.SCP_TEXT_HOLDER, struct.pack("<II", new, cnt + n),
             struct.pack("<II", text, cnt))


def g(addr):
    return addr - BASE


def bo(addr):
    return addr - BLOB_B


# ---------------------------------------------------------------- spec checks
def validate_spec(spec, allow_unproven=False):
    ident, cells = spec["identity"], spec["cells"]
    clones = ident["clones"]
    check(len(clones) >= 2, "the spec needs at least two clones")
    check(len({c["id"] for c in clones}) == len(clones), "clone ids are not unique")
    check(len({c["variant"] for c in clones}) == len(clones), "clone variants are not unique")
    for c in clones:
        check("cells" not in c,
              "clone %r carries its own cell list; the layout is shared (one CELLS list)" % c["id"])
        check(c["variant"] >= 1, "clone %r has no variant" % c["id"])
        for v in (c.get("values") or {}).values():
            check(isinstance(v, int), "clone %r values must be integers" % c["id"])
    seen = set()
    for cell in cells:
        check(cell["slot"] not in seen, "cell slot %d is listed twice" % cell["slot"])
        seen.add(cell["slot"])
        key = (cell["slot"], cell["setting"],
               "ART" if cell["slot"] == 21 else MODE_CLASS.get(ident["host_code"], "ART"))
        row = next((r for r in RENDER_MATRIX if r["slot"] == cell["slot"]
                    and r["setting"] == cell["setting"] and r["mode"] == key[2]), None)
        if row is None:
            msg = ("cell slot %d setting %#x in mode %s is not in the measured rendering "
                   "matrix (docs/ART_TONE_SLOTS.md)" % key)
            if not allow_unproven:
                check(False, msg + "; --allow-unproven-cell accepts it as a warning")
            print("  WARNING: " + msg)
        elif not row["renders"]:
            check(False, "cell slot %d setting %#x would render blank: %s"
                  % (cell["slot"], cell["setting"], row["what"]))
        else:
            print("  cell slot %d setting %#x: %s" % (cell["slot"], cell["setting"], row["what"]))


# ---------------------------------------------------------------- blob helper
def blob_edit(m, fn):
    """Run fn(gui) on the unpacked blob B of main block M and write it back."""
    check(bytes(m[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(bytes(m), BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    fn(gui)
    cg = olycompress.pack(bytes(gui))
    check(len(cg) <= (BLOB_B_END - BASE) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < csz:
        m[BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(cg))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(bytes(m), BLOB_B_OFF) == bytes(gui), "blob B does not decode to the edit")
    return csz, len(cg)


# ---------------------------------------------------------------- main patch
def patch(main, block1, allow_unproven=False):
    validate_spec(FILTER, allow_unproven)
    import patch_aspect
    import patch_art_gradation_per_filter as per
    import patch_art_gradation_scp as pgs
    import patch_art_menu_add as pma

    ident, cells = FILTER["identity"], FILTER["cells"]
    clones = ident["clones"]

    # 1) per-filter Gradation storage; it composes patch_art_gradation (25 options).
    check(bytes(main[g(0x603df14e):g(0x603df14e) + 5]) == bytes.fromhex("fa40050710"),
          "tone-selector read at 0x603df14e differs from stock")
    m = bytearray(per.patch(bytes(main)))

    # 2) the named entries: unused variants of the host family, so every clone
    #    gets the same fill-routine cell set.  pma.patch's pieces are called one
    #    by one because its SCP-text step expects the stock 4-row list while the
    #    Gradation patch has already extended it to 25.
    raw = [{"id": c["id"], "name": c["name"], "code": ident["host_code"],
            "variant": c["variant"], "icon_small": ident["icon_small"],
            "icon_large": ident["icon_large"]} for c in clones]
    img = bytearray(modcore.runtime_image(bytes(m)))
    entries = pma.resolve_entries(img, raw)
    pma.assign_sids(block1, entries)
    for e in entries:
        check(e["family"] == ident["family"],
              "clone %r resolved to family %#x, not the spec's %#x"
              % (e["id"], e["family"], ident["family"]))
    gui = bytearray(olycompress.unpack(bytes(m), BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32
                                                   + struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]]),
          "blob B does not recompress identically")
    tail = pma.Tail(gui, img)
    pma.extend_name_lists(tail, entries)
    pma.extend_art_roster(tail, entries)
    pma.extend_art_entry_table(tail, entries)
    pma.extend_live_pm(tail, entries)
    extend_scp_text(tail, entries)
    pma.extend_main_pm(tail, entries)
    for at, end, what in tail.ranges:
        print("  tail %-44s %#010x..%#010x (%#6x)" % (what, at, end, end - at))
    m = bytearray(modcore.rebuild_main(bytes(m), img))
    m = bytearray(pgs.patch(bytes(m)))
    clone_by_id = {c["id"]: c for c in clones}
    sub = {e["id"]: e["name_value"] - ident["family"] * 1000 for e in entries}   # subtype 3,4...
    for e in entries:
        print("  clone %-8s %-20r key %#010x subtype %d name value %#x SID %#x"
              % (e["id"], e["name"], 0x01000000 | (e["variant"] << 16) | e["code"],
                 sub[e["id"]], e["name_value"], e["sid"]))

    # 3) cells, values and parameter stubs inside blob B.
    prop_off = g(PROP_MAP + 4 * cells[1]["setting"])
    check(struct.unpack_from("<HH", m, prop_off) == (0xdd61, 0),
          "property map for setting %#x differs" % cells[1]["setting"])
    check(bytes(m[g(COLOUR_BRANCH):g(COLOUR_BRANCH) + 2]) == COLOUR_BRANCH_STOCK,
          "matrix branch at %#x differs" % COLOUR_BRANCH)

    def edit(gui):
        check(bytes(gui[bo(TONE_SITE):bo(TONE_SITE) + len(TONE_SITE_STOCK)]) == TONE_SITE_STOCK,
              "slot-21 table reference at %#x differs" % TONE_SITE)
        check(bytes(gui[bo(TONE_BOUND):bo(TONE_BOUND) + 2]) == bytes.fromhex("aa2d"),
              "slot-21 table bound at %#x differs" % TONE_BOUND)
        check(bytes(gui[bo(TITLE_SITE):bo(TITLE_SITE) + len(TITLE_SITE_STOCK)]) == TITLE_SITE_STOCK,
              "title table reference at %#x differs" % TITLE_SITE)
        check(bytes(gui[bo(TITLE_BOUND):bo(TITLE_BOUND) + 2]) == bytes.fromhex("af1f"),
              "title table bound at %#x differs" % TITLE_BOUND)
        # 3a) slot-21 tone table: one entry per clone subtype -> the effect id.
        n_tone = 45
        tone = bytearray(gui[bo(0x611d6668):bo(0x611d6668) + 8 * n_tone])
        check(struct.unpack_from("<IHH", tone, 8 * 10) == (0x16d0001, 0x176, 0),
              "slot-21 table differs from stock")
        check(set(gui[bo(TONE_TAB):bo(TONE_TAB) + 8 * (n_tone + len(clones))]) == {0xff},
              "tone-table target %#x is not free" % TONE_TAB)
        for i, c in enumerate(clones):
            tone += struct.pack("<IHH", ident["family"] << 16 | sub[c["id"]],
                                cells[0]["setting"], 0)
        gui[bo(TONE_TAB):bo(TONE_TAB) + len(tone)] = tone
        gui[bo(TONE_SITE):bo(TONE_SITE) + 2] = b"\xfc\xd0"
        struct.pack_into("<I", gui, bo(TONE_SITE) + 2, TONE_TAB)
        gui[bo(TONE_BOUND) + 1] = n_tone + len(clones)

        # 3b) title table, same entries.
        n_title = 31
        title = bytearray(gui[bo(0x611f344c):bo(0x611f344c) + 8 * n_title])
        check(struct.unpack_from("<IHH", title, 0) == (0x16a0001, 0x171, 0),
              "title table differs from stock")
        check(set(gui[bo(TITLE_TAB):bo(TITLE_TAB) + 8 * (n_title + len(clones))]) == {0xff},
              "title-table target %#x is not free" % TITLE_TAB)
        for c in clones:
            title += struct.pack("<IHH", ident["family"] << 16 | sub[c["id"]],
                                 cells[0]["setting"], 0)
        gui[bo(TITLE_TAB):bo(TITLE_TAB) + len(title)] = title
        gui[bo(TITLE_SITE):bo(TITLE_SITE) + 2] = b"\xfc\xd0"
        struct.pack_into("<I", gui, bo(TITLE_SITE) + 2, TITLE_TAB)
        gui[bo(TITLE_BOUND) + 1] = n_title + len(clones)

        # 3c) direct-function record of the Gradation cell's setting: point it
        #     at the Gradation editor.  The list is the relocated copy.
        found = 0
        for k in range(228):
            r = struct.unpack_from("<6I", gui, bo(DIRECT_LIST) + 24 * k)
            if r[0] == cells[1]["setting"]:
                check(r == (cells[1]["setting"], 0x1b, cells[1]["setting"], 0x42, 0x18, 0),
                      "direct record for %#x differs from stock" % cells[1]["setting"])
                struct.pack_into("<6I", gui, bo(DIRECT_LIST) + 24 * k,
                                 cells[1]["setting"], 0x1b, cells[1]["direct"]["setting"],
                                 0x42, cells[1]["direct"]["editor"], 0)
                found += 1
        check(found == 1, "direct record for %#x: %d found (expected 1)" % (cells[1]["setting"], found))

        # 3d) per-clone values: seed the per-filter Gradation slots.
        for c in clones:
            packed = 1 + c["values"].get("gradation_index", 0)
            slot = (ident["host_code"] - 0x59) * 256 + c["variant"]
            at = PER_FILTER_TABLE + 2 * slot
            check(gui[bo(at):bo(at) + 2] == b"\0\0", "per-filter slot %d is not empty" % slot)
            struct.pack_into("<H", gui, bo(at), packed)
            print("  value clone %-8s per-filter slot %d (%#x) = %d"
                  % (c["id"], slot, at, packed))

        # 3e) effect stub: our clones get the Gradation setting in slot 22
        #     (the stock write and the slot-23/21 blocks still run after it).
        src = SCP_STUB_SRC % {"sub_lo": min(sub.values()), "sub_hi": max(sub.values()),
                              "slot22": cells[1]["setting"]}
        code = patch_aspect.assemble_syms(src, SCP_STUB, {"back": 0x60e07c00})
        check(len(code) <= 0x2d, "SCP stub does not fit the Gradation stub's footprint")
        check(set(gui[bo(SCP_STUB) + 0x2d:bo(SCP_STUB) + 0x100]) == {0xff},
              "SCP stub tail after %#x is not free" % (SCP_STUB + 0x2d))
        gui[bo(SCP_STUB):bo(SCP_STUB) + len(code)] = code
        print("  SCP stub %#x (%d bytes): clones subtype %d..%d -> slot 22 %#x"
              % (SCP_STUB, len(code), min(sub.values()), max(sub.values()),
                 cells[1]["setting"]))

        # 3f) neutral colour A/B and matrix for the clone keys.
        keys = [0x01000000 | (c["variant"] << 16) | ident["host_code"] for c in clones]
        zero = STUB_AREA + 0x100
        ident_m = STUB_AREA + 0x120
        check(set(gui[bo(zero):bo(zero) + 12]) == {0xff}, "zero colour table target is not free")
        check(set(gui[bo(ident_m):bo(ident_m) + 18]) == {0xff}, "identity matrix target is not free")
        gui[bo(zero):bo(zero) + 12] = b"\0" * 12
        gui[bo(ident_m):bo(ident_m) + 18] = struct.pack("<9h", 0x100, 0, 0, 0, 0x100, 0, 0, 0, 0x100)
        col = STUB_AREA + 0x140
        col_code = patch_aspect.assemble_syms(
            "mov zero,d2\nmov zero,d0\njmp back\n", col,
            {"zero": zero, "back": COLOUR_BACK})
        mat = STUB_AREA + 0x180
        body = ""
        for k in keys:
            body += "cmp %#x,d3\nbeq 1f\n" % k
        body += "jmp stock\n1:\nmov a3,a0\nmov ident,a1\njmp back\n"
        mat_code = patch_aspect.assemble_syms(body, mat,
                                              {"stock": 0x603dbf88, "ident": ident_m,
                                               "back": MATRIX_BACK})
        for at, code_, what in ((col, col_code, "colour"), (mat, mat_code, "matrix")):
            check(set(gui[bo(at):bo(at) + len(code_)]) == {0xff},
                  "%s stub target %#x is not free" % (what, at))
            gui[bo(at):bo(at) + len(code_)] = code_
        for k in keys:                       # open-addressing insert, as the firmware probes
            idx = (k - 11) & (COLOUR_HASH_N - 1)
            while struct.unpack_from("<I", gui, g(COLOUR_HASH) + 8 * idx)[0] != 0:
                idx = (idx + 1) % COLOUR_HASH_N
            struct.pack_into("<II", gui, g(COLOUR_HASH) + 8 * idx, k, col)
        print("  params: colour A/B zero at %#x, identity matrix at %#x, stubs %#x/%#x, %d hash entries"
              % (zero, ident_m, col, mat, len(keys)))

    csz, nsz = blob_edit(m, edit)

    # main-block edits: the Gradation cell's property, and the matrix branch.
    struct.pack_into("<HH", m, prop_off, cells[1]["property"][0], cells[1]["property"][1])
    jmp = patch_aspect.assemble_syms("jmp stub", COLOUR_BRANCH, {"stub": STUB_AREA + 0x180})
    check(len(jmp) == 5, "matrix branch jump is not 5 bytes")
    m[g(COLOUR_BRANCH):g(COLOUR_BRANCH) + 5] = jmp

    print("  cells: %s" % ", ".join("%d=%#x" % (c["slot"], c["setting"]) for c in cells))
    print("  property map %#x: %#x/%d -> %#x/%d"
          % (PROP_MAP + 4 * cells[1]["setting"], 0xdd61, 0, cells[1]["property"][0],
             cells[1]["property"][1]))
    print("  blob B: %#x -> %#x compressed bytes" % (csz, nsz))
    return bytes(m)


SCP_STUB_SRC = """mov (12,sp),a0
mov 0xc80,d2
mov (24,sp),d1
cmp 12,d1
bne 1f
mov (32,sp),d0
cmp %(sub_lo)d,d0
blt 1f
cmp %(sub_hi)d,d0
bgt 1f
mov %(slot22)#x,d3
1:
movhu d3,(44,a0)
jmp back
"""


# ---------------------------------------------------------------- top level
def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    allow = "--allow-unproven-cell" in argv
    fw = olyfw.read(src)
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch(blocks[0]["plain"], blocks[1]["plain"], allow)
    import patch_art_gradation as pag
    new_b1 = pag.label_block1(blocks[1]["plain"])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else new_b1 if i == 1 else b["plain"],
                                 bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x"
          % (dst, hashlib.sha256(out).hexdigest(),
             struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
