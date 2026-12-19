#!/usr/bin/env python3
"""Add N fully new ART Filter menu entries (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_menu_add.py IN.BIN OUT.BIN \
      [--plan PLAN.json | --entries IDENTITIES.json] [--version 0x1715]

PLAN is the JSON written by `tools/art_roster.py plan` (its `keys.allocated`,
`subsystems.name_lists/language/icons` edits are read; a plan that asks for a
new Art GUI byte is refused).  IDENTITIES is a simpler document:

  {"filters": [
     {"name": "Pop Art III", "code": "0x64", "variant": 3,
      "icon_small": "0x1156", "icon_large": "0x1130",
      "setting": "0x414", "background": "0x148"},
     ...]}

or a bare JSON list of such objects.  `code`/`variant` may also be given as
`"key": "0x01030064"`.  Without a plan the tool adds one Pop Art III.

Each entry is an unused (code, variant) of a stock ART family whose Art GUI is
in the 12-entry Art map, so the Gradation SCP stub already resolves its tone
cell to 0x69 and the shared 0x69 direct-function record opens the picker.
Every entry gets:

  * its own English name string (one SID from a verified-empty pool, written
    into the 74-byte language gap and then the zero area after the trailer);
  * a name record in all six name lists (lists relocated, conds rebased);
  * a row in the ART roster table 0x611cdeec (the table the ART screen builds
    its walk array from) and in the ART entry table 0x60fb8738;
  * a Live PM row in each of the three copies, an SCP icon row in both icon
    lists, an SCP panel-text row, a main PM row and a selection-map entry.

All tables are relocated into the reference-free blob-B tail below
0x612e0000; the Gradation SCP patch's 0x612e0000..0x612e2000 range is reserved
and never touched.  The Gradation cell/picker edits are composed from
tools/patch_art_gradation_scp.py.  Every stock byte relied on is checked before
writing, blob B is recompressed and decoded back, and every block checksum is
rebuilt.
"""
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modcore  # noqa: E402
import olycompress  # noqa: E402
import olyfw  # noqa: E402
import patch_art_gradation_scp as ags  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF = 0x60c6c000, 0xc4afe0

# ---------------------------------------------------------------- identity
GUI_BY_CODE = {0x64: 0x08, 0x65: 0x09, 0x66: 0x0a, 0x67: 0x0b, 0x68: 0x0c,
               0x69: 0x0d, 0x6a: 0x0e, 0x6b: 0x0f, 0x6c: 0x10, 0x6d: 0x11,
               0x77: 0x12, 0x78: 0x13, 0x79: 0x1a, 0x7a: 0x1b, 0x7b: 0x3c,
               0x7c: 0x3f}
STOCK_VARIANTS = {}                       # code -> stock variant count, filled from art_filter_dump
ART_MAP = 0x611d6a44                     # 12 x {u32 GUI, u32 family}
ART_MAP_N = 12
DEFAULT_NAME = "Pop Art III"

# English SIDs documented as empty and unreferenced (docs/ART_FILTER_MENU.md).
SID_POOL = (0x4a0, 0x640, 0xf1e, 0xf1f, 0xf20, 0xf21, 0xf2c, 0xf2d, 0xf2e, 0xf2f)

# ---------------------------------------------------------------- blob B resources
NAME_LISTS = (0x60fb73c8, 0x60fb84a4, 0x60fb8eec, 0x611d799c, 0x61238578, 0x612470f4)
NAME_COUNT = 32                          # name records before the setting rows
NAME_REC = 12
NAME1_DESC = 0x60fb8628                   # {list, count 32, 0}; the ART screen's label source
NAME4_DESC = NAME_LISTS[4] - 0x20
NAME5_DESC = NAME_LISTS[5] - 0x20
SETTINGS_TABLE = 0x61185140               # 19 descriptors; [0] list 4, [16] list 5

LIVE_PM = (0x611aeddc, 0x6120628c, 0x61287a40)
LIVE_DESC_DELTA = 0x93c
LIVE_COUNT = 54

SCP_MASTER = 0x611ef284                  # {id 0x22, small, large, count 54}
SCP_SMALL = 0x611ec718
SCP_LARGE = 0x611ec9a0
SCP_TEXT = 0x611eb26c
SCP_TEXT_HOLDER = 0x611ef038            # {text list, count 4}

MAIN_PM_DESC = 0x6129f83c                # entry 0 {0x00400000, 0x6129f4a4, rows, sublist}
MAIN_PM_ROWS = 0x6129f4c4
MAIN_PM_COND = 0x6129f4a0
MAIN_PM_COUNT = 64
SEL_MAP = 0x6129f8b4
SEL_MAP_COUNT = 42
SEL_MAP_ADD = 0x60eca3d8                 # fc d0 b4 f8 29 61  ADD 0x6129f8b4,a0
SEL_MAP_ADD_STOCK = bytes.fromhex("fcd0b4f82961")
SEL_MAP_BOUND = 0x60eca403               # af 2a  CMP 42,d3
SEL_MAP_BOUND_STOCK = bytes.fromhex("af2a")

ART_ROSTER = 0x611cdeec                # 32 x {family key, setting id, family, name value}
ART_ROSTER_STRIDE = 16
ART_ROSTER_COUNT = 32

ART_ENTRY_TABLE = 0x60fb8738             # 28-byte rows scanned by the ART screen
ART_ENTRY_STRIDE = 28
ART_FN_LO, ART_FN_HI = 0x60d49e00, 0x60d4a700   # the ART select-screen code that scans it

# ---------------------------------------------------------------- language section
LANG_SEC = 0x223c00
LANG_TAB = 0x32c9c
LANG_RAM = 0xa402b560
LANG_TRAILER = "OlympusLanguage_enutft"
LANG_GAP = (0x36a00, 0x36a4a)
LANG_POST = ((0x36a78, 0x36a8a), (0x36a8e, 0x36be0))   # zero runs after the trailer

# ---------------------------------------------------------------- allocation
ALLOC_BASE = 0x612dcd20                 # inside the reference-free run 0x612dcd17..
GRADATION_TAIL = (0x612e0000, 0x612e2000)  # owned by patch_art_gradation_scp


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def rec(value, typ, field, cond):
    return struct.pack("<IHHI", value, typ, field, cond)


def parse_rec(data, off):
    return struct.unpack_from("<IHHI", data, off)


class Tail:
    """Bump allocator in the unpacked blob B tail; refuses anything but 0xff and
    never enters the Gradation patch's reserved range.  Writes reach both the
    unpacked blob and the expanded runtime image."""

    def __init__(self, gui, img, at=ALLOC_BASE):
        self.gui, self.img, self.at, self.ranges = gui, img, at, []

    def alloc(self, size, align, what):
        at = (self.at + align - 1) // align * align
        end = at + size
        check(end <= GRADATION_TAIL[0],
              "%s does not fit below the Gradation patch's reserved tail (%#x)" % (what, GRADATION_TAIL[0]))
        off = at - BLOB_B
        check(set(self.gui[off:off + size]) == {0xff}, "%s target %#x is not free" % (what, at))
        self.at = end
        self.ranges.append((at, end, what))
        return at

    def put(self, at, data):
        o = at - BLOB_B
        check(set(self.gui[o:o + len(data)]) == {0xff}, "write at %#x is not into free bytes" % at)
        self.gui[o:o + len(data)] = data
        self.img[at - BASE:at - BASE + len(data)] = data


def edit(tail, addr, data, stock):
    """Replace STOCK with DATA at runtime ADDR in both blob B and the image."""
    o = addr - BASE
    check(bytes(tail.img[o:o + len(stock)]) == stock, "stock bytes at %#x differ" % addr)
    tail.img[o:o + len(data)] = data
    g = addr - BLOB_B
    check(bytes(tail.gui[g:g + len(stock)]) == stock, "stock blob bytes at %#x differ" % addr)
    tail.gui[g:g + len(data)] = data


def get(img, addr, n):
    o = addr - BASE
    return bytes(img[o:o + n])


# ================================================================ plan loading

def parse_key(value):
    if isinstance(value, int):
        return value & 0xff, (value >> 16) & 0xff
    s = str(value).strip()
    if s.lower().startswith("0x"):
        v = int(s, 16)
        return v & 0xff, (v >> 16) & 0xff
    if "/" in s:
        code, variant = s.split("/", 1)
        return int(code, 0), int(variant, 0)
    raise SystemExit("bad key %r (use 0x01030064 or code/variant)" % value)


def parse_id(value, default=None):
    if value is None:
        return default
    return int(str(value), 0) if isinstance(value, str) else int(value)


def load_plan(path):
    doc = json.load(open(path))
    out = []
    if isinstance(doc, dict) and "subsystems" in doc and "keys" in doc:
        keys = {e["entry"]: e["key"] for e in (doc["keys"].get("allocated") or [])}
        names = {e["entry"]: e["text"] for e in (doc["subsystems"].get("language") or {}).get("edits", [])
                 if e.get("op") == "new_string"}
        icons = {e["entry"]: e.get("from") for e in (doc["subsystems"].get("icons") or {}).get("edits", [])}
        for e in (doc["subsystems"].get("validator") or {}).get("edits", []):
            if e.get("op") in ("append_main", "append_alt"):
                check(False, "the plan asks for a new Art GUI byte; this mutator only adds "
                             "unused variants of stock ART families")
        for eid, key in keys.items():
            code, variant = parse_key(key)
            out.append({"id": eid, "name": names.get(eid), "code": code, "variant": variant,
                        "icon": icons.get(eid)})
    elif isinstance(doc, dict) and ("filters" in doc or "identities" in doc):
        out = list(doc.get("filters") or doc.get("identities"))
    elif isinstance(doc, list):
        out = doc
    else:
        raise SystemExit("%s: not an art_roster plan or an identities list" % path)
    check(out, "the plan has no entries")
    return out


# ================================================================ stock lookups

def art_family(img, gui):
    for k in range(ART_MAP_N):
        g, fam = struct.unpack_from("<II", img, ART_MAP - BASE + 8 * k)
        if g == gui:
            return fam
    return None


def stock_variant_rows(rows, gui):
    """Indices of type-3 rows that carry a variant of GUI (value gui<<8|1..3,
    or the plain gui for single-variant families)."""
    idx = [i for i, r in enumerate(rows)
           if (parse_rec(r, 0)[0] >> 8) == gui and (parse_rec(r, 0)[0] & 0xff) in (1, 2, 3)]
    if not idx:
        idx = [i for i, r in enumerate(rows) if parse_rec(r, 0)[0] == gui]
    return idx


def resolve_entries(img, raw):
    """Fill GUI, family, icon, setting, background for each raw identity."""
    entries = []
    seen = set()
    for i, r in enumerate(raw):
        name = r.get("name")
        check(isinstance(name, str) and name, "entry %d has no name" % i)
        if r.get("key") is not None:
            code, variant = parse_key(r["key"])
        else:
            code, variant = parse_id(r.get("code")), parse_id(r.get("variant"))
        check(code in GUI_BY_CODE, "entry %d: code %r is not a stock ART code" % (i, code))
        gui = GUI_BY_CODE[code]
        fam = art_family(img, gui)
        check(fam is not None, "entry %d: Art GUI %#x is not in the Gradation Art map" % (i, gui))
        check((code, variant) not in seen, "entry %d: key %#x/%d is used twice" % (i, code, variant))
        seen.add((code, variant))
        check(1 <= variant <= 0xff, "entry %d: variant %d is not a byte" % (i, variant))

        # stock rows of this family, read from the original lists
        live = [get(img, LIVE_PM[0] + 12 * k, 12) for k in range(LIVE_COUNT)]
        scp = [get(img, SCP_SMALL + 12 * k, 12) for k in range(54)]
        roster = [get(img, ART_ROSTER + ART_ROSTER_STRIDE * k, ART_ROSTER_STRIDE)
                  for k in range(ART_ROSTER_COUNT)]
        fam_rows = [struct.unpack("<4I", x) for x in roster if struct.unpack("<4I", x)[2] == fam]
        check(fam_rows, "entry %d: no roster row for family %#x" % (i, fam))
        setting = parse_id(r.get("setting"), fam_rows[0][1])

        live_v = [k for k in stock_variant_rows(live, gui)]
        scp_v = [k for k in stock_variant_rows(scp, gui)]
        check(live_v and scp_v, "entry %d: no stock Live PM/SCP row for GUI %#x" % (i, gui))
        icon_small = parse_id(r.get("icon_small"),
                             parse_rec(scp[scp_v[0]], 0)[2])
        icon_large = parse_id(r.get("icon_large"), None)
        if r.get("icon"):
            icon_small = parse_id(str(r["icon"]).split(":")[-1], icon_small)

        entries.append({"id": r.get("id", "entry%d" % i), "name": name,
                        "code": code, "variant": variant, "gui": gui, "family": fam,
                        "setting": setting, "icon_small": icon_small,
                        "icon_large": icon_large, "background": parse_id(r.get("background"))})

    # per-family subtype numbering continues the stock run
    for fam in sorted({e["family"] for e in entries}):
        stock = [struct.unpack("<4I", get(img, ART_ROSTER + ART_ROSTER_STRIDE * k, ART_ROSTER_STRIDE))
                 for k in range(ART_ROSTER_COUNT)]
        n = sum(1 for x in stock if x[2] == fam)
        for e in [x for x in entries if x["family"] == fam]:
            n += 1
            e["name_value"] = fam * 1000 + n
    return entries


def assign_sids(block1, entries):
    sec = LANG_SEC
    used = set()
    for i, e in enumerate(entries):
        check(i < len(SID_POOL), "only %d verified-empty English SIDs are available" % len(SID_POOL))
        sid = SID_POOL[i]
        check(sid not in used, "SID %#x allocated twice" % sid)
        used.add(sid)
        p = u32(block1, sec + LANG_TAB + 4 * sid) - LANG_RAM
        check(0 <= p < len(block1) - sec, "SID %#x pointer is outside the section" % sid)
        o = sec + p
        check(block1[o:o + 2] == b"\0\0", "SID %#x is not an empty string" % sid)
        e["sid"] = sid


# ================================================================ name lists

def extend_name_lists(tail, entries):
    img = tail.img
    n = len(entries)
    for i, base in enumerate(NAME_LISTS):
        if i == 1:
            stock = [get(img, base + 4 + NAME_REC * k, NAME_REC) for k in range(NAME_COUNT)]
            for k, r in enumerate(stock):
                v, t, f, c = parse_rec(r, 0)
                check(t == 4 and c == base, "name list 1 record %d differs" % k)
            check(parse_rec(stock[0], 0)[:3] == (0x58611, 4, 0xa75), "name list 1 first record differs")
            lst, cnt, z1, z2 = struct.unpack_from("<IHHI", img, NAME1_DESC - BASE)
            check((lst, cnt, z1, z2) == (base + 4, NAME_COUNT, 0, 0), "name descriptor %#x differs" % NAME1_DESC)
            nb = tail.alloc(4 + (NAME_COUNT + n) * NAME_REC, 4, "name list 1 names")
            tail.put(nb, b"\0\0\0\0")
            for k, r in enumerate(stock):
                v, t, f, c = parse_rec(r, 0)
                tail.put(nb + 4 + NAME_REC * k, rec(v, t, f, nb))
            for j, e in enumerate(entries):
                tail.put(nb + 4 + NAME_REC * (NAME_COUNT + j), rec(e["name_value"], 4, e["sid"], nb))
            edit(tail, NAME1_DESC, struct.pack("<IHHI", nb + 4, NAME_COUNT + n, 0, 0),
                 struct.pack("<IHHI", base + 4, NAME_COUNT, 0, 0))
            continue

        stock = [get(img, base + 4 + NAME_REC * k, NAME_REC) for k in range(52)]
        for k, r in enumerate(stock):
            v, t, f, c = parse_rec(r, 0)
            check(t == 4 and c == base, "name list %d record %d differs" % (i, k))
        check(parse_rec(stock[0], 0)[:3] == (0x58611, 4, 0xa75), "name list %d first record differs" % i)
        new = stock[:NAME_COUNT] + [rec(e["name_value"], 4, e["sid"], 0) for e in entries] + stock[NAME_COUNT:]
        if i in (4, 5):
            desc = NAME4_DESC if i == 4 else NAME5_DESC
            slot = 0 if i == 4 else 16
            check(u32(img, SETTINGS_TABLE + 4 * slot - BASE) == desc,
                  "settings table entry %d differs" % slot)
            at = tail.alloc(0x20 + 4 + len(new) * NAME_REC, 4,
                            "name list %d descriptor + names" % i)
            desc_new, list_new = at, at + 0x20
            tail.put(desc_new, get(img, desc, 0x20))
            edit(tail, SETTINGS_TABLE + 4 * slot, struct.pack("<I", desc_new), struct.pack("<I", desc))
        else:
            list_new = tail.alloc(4 + len(new) * NAME_REC, 4, "name list %d names" % i)
        tail.put(list_new, b"\0\0\0\0")
        for k, r in enumerate(new):
            v, t, f, c = parse_rec(r, 0)
            tail.put(list_new + 4 + NAME_REC * k, rec(v, t, f, list_new))


# ================================================================ ART roster

def extend_art_roster(tail, entries):
    """0x611cdeec: {family key, setting id, family, name value}.  The ART screen
    builds its walk array from it; rows are inserted into their family run."""
    img = tail.img
    stock = [struct.unpack("<4I", get(img, ART_ROSTER + ART_ROSTER_STRIDE * k, ART_ROSTER_STRIDE))
             for k in range(ART_ROSTER_COUNT)]
    check(stock[0] == (0x46, 0x414, 0x16a, 0x58611), "roster row 0 differs")
    check(stock[1] == (0x46, 0x415, 0x16a, 0x58612), "roster row 1 differs")
    check(stock[31] == (0x3, 0x1, 0x3, 0x3), "roster row 31 differs")
    queue = {}
    for e in entries:
        fam = e["family"]
        last = max(k for k, r in enumerate(stock) if r[2] == fam)
        pos = last + 1 + len(queue.get(fam, []))
        queue.setdefault(fam, []).append((pos, struct.pack("<4I", 0x46, e["setting"], fam, e["name_value"])))
    queued = sorted(x for items in queue.values() for x in items)
    rows = []
    for k, r in enumerate(stock):
        rows.append(struct.pack("<4I", *r))
        rows.extend(row for pos, row in queued if pos == k + 1)
    check(len(rows) == ART_ROSTER_COUNT + len(entries), "roster row count differs")

    new = tail.alloc(len(rows) * ART_ROSTER_STRIDE, 4, "ART roster table (%d rows)" % len(rows))
    tail.put(new, b"".join(rows))
    sites = []
    needle = struct.pack("<I", ART_ROSTER)
    o = 0
    while True:
        o = bytes(img).find(needle, o)
        if o < 0:
            break
        sites.append(BASE + o)
        o += 1
    check(len(sites) == 7, "ART roster table immediates: found %d, expected 7" % len(sites))
    for a in sites:
        check(get(img, a - 2, 1) == b"\xfc", "unexpected instruction before roster immediate at %#x" % a)
        edit(tail, a, struct.pack("<I", new), needle)
    for a in (0x60dfbcdb, 0x60dfbe7c, 0x60dfbf02, 0x60dfc0e9):
        check(get(img, a, 2) == bytes.fromhex("af20"), "roster scan bound at %#x differs" % a)
        edit(tail, a + 1, bytes([0x20 + len(entries)]), b"\x20")


# ================================================================ ART entry table

def extend_art_entry_table(tail, entries):
    img = tail.img
    stock = [get(img, ART_ENTRY_TABLE + ART_ENTRY_STRIDE * k, ART_ENTRY_STRIDE)
             for k in range(ART_ROSTER_COUNT)]
    check(struct.unpack("<7I", stock[0]) == (0x58611, 0x171, 0xffffffff, 0xffffffff, 0x61, 1, 0x31),
          "ART entry table row 0 differs")
    check(struct.unpack("<7I", stock[1]) == (0x58612, 0x363, 0xffffffff, 0xffffffff, 0x62, 2, 0x32),
          "ART entry table row 1 differs")
    check(struct.unpack("<7I", stock[30])[:2] == (0x3, 0xffffffff), "ART entry table row 30 differs")
    queue = {}
    for e in entries:
        fam = e["family"]
        last = max(k for k in range(31) if struct.unpack("<I", stock[k][:4])[0] // 1000 == fam)
        tpl = struct.unpack("<7I", stock[last])
        pos = last + 1 + len(queue.get(fam, []))
        queue.setdefault(fam, []).append(
            (pos, struct.pack("<7I", e["name_value"], tpl[1], 0xffffffff, 0xffffffff, tpl[4], tpl[5], tpl[6])))
    queued = sorted(x for items in queue.values() for x in items)
    rows = []
    for k in range(ART_ROSTER_COUNT):
        rows.append(stock[k])
        rows.extend(row for pos, row in queued if pos == k + 1)
    check(len(rows) == ART_ROSTER_COUNT + len(entries), "ART entry row count differs")

    new = tail.alloc(len(rows) * ART_ENTRY_STRIDE, 4, "ART entry table (%d rows)" % len(rows))
    tail.put(new, b"".join(rows))
    sites = []
    needle = struct.pack("<I", ART_ENTRY_TABLE)
    o = ART_FN_LO - BASE
    while True:
        o = bytes(img).find(needle, o, ART_FN_HI - BASE)
        if o < 0:
            break
        sites.append(BASE + o)
        o += 1
    check(len(sites) == 8, "ART entry table immediates: found %d, expected 8" % len(sites))
    for a in sites:
        op = get(img, a - 2, 2)
        check(op[0] == 0xfc and op[1] in (0xd0, 0xd2),
              "unexpected instruction before ART table immediate at %#x" % a)
        edit(tail, a, struct.pack("<I", new), needle)
    bounds = []
    o = ART_FN_LO - BASE
    while True:
        o = bytes(img).find(bytes.fromhex("aa1f"), o, ART_FN_HI - BASE)
        if o < 0:
            break
        bounds.append(BASE + o)
        o += 1
    check(len(bounds) == 3, "CMP 31,d2 bounds: found %d, expected 3" % len(bounds))
    for a in bounds:
        edit(tail, a + 1, bytes([0x1f + len(entries)]), b"\x1f")


# ================================================================ Live Control PM

def extend_live_pm(tail, entries):
    img = tail.img
    n = len(entries)
    for base in LIVE_PM:
        desc = base + LIVE_DESC_DELTA
        sid, count, lst, extra, n2, second = struct.unpack_from("<HHIHHI", img, desc - BASE)
        check((sid, count, lst, extra, n2, second) == (0x6f, LIVE_COUNT, base, 0x010d, 6, base + 0x288),
              "Live PM descriptor %#x differs" % desc)
        rows = [get(img, base + 12 * k, 12) for k in range(LIVE_COUNT)]
        for e in entries:
            gui = e["gui"]
            idx = stock_variant_rows(rows, gui)
            check(idx, "Live PM has no row for GUI %#x" % gui)
            tpl = parse_rec(rows[idx[-1]], 0)
            rows.insert(idx[-1] + 1, rec((gui << 8) | e["variant"], 3, tpl[2], tpl[3]))
        new = tail.alloc(len(rows) * 12, 4, "Live PM list %#x" % base)
        tail.put(new, b"".join(rows))
        edit(tail, desc, struct.pack("<HHIHHI", 0x6f, LIVE_COUNT + n, new, extra, n2, second),
             struct.pack("<HHIHHI", sid, count, lst, extra, n2, second))


# ================================================================ SCP icons/text

def extend_scp(tail, entries):
    img = tail.img
    n = len(entries)
    ident, small, large, count = struct.unpack_from("<4I", img, SCP_MASTER - BASE)
    check((ident, small, large, count) == (0x22, SCP_SMALL, SCP_LARGE, 54), "SCP master record differs")
    new_ptr = {}
    for base, which in ((small, "small"), (large, "large")):
        rows = [get(img, base + 12 * k, 12) for k in range(count)]
        check(all(parse_rec(r, 0)[1] == 3 for r in rows), "SCP icon list %#x differs" % base)
        for e in entries:
            gui = e["gui"]
            idx = stock_variant_rows(rows, gui)
            check(idx, "SCP icon list has no row for GUI %#x" % gui)
            tpl = parse_rec(rows[idx[-1]], 0)
            icon = e["icon_small"] if which == "small" else (
                e["icon_large"] if e["icon_large"] is not None else tpl[2])
            rows.insert(idx[-1] + 1, rec((e["variant"] << 16) | gui, 3, icon, tpl[3]))
        new = tail.alloc(len(rows) * 12, 4, "SCP icon list %#x" % base)
        tail.put(new, b"".join(rows))
        new_ptr[which] = new
    edit(tail, SCP_MASTER, struct.pack("<4I", ident, new_ptr["small"], new_ptr["large"], count + n),
         struct.pack("<4I", ident, small, large, count))

    text, cnt = struct.unpack_from("<II", img, SCP_TEXT_HOLDER - BASE)
    check((text, cnt) == (SCP_TEXT, 4), "SCP text holder differs")
    rows = [get(img, text + 12 * k, 12) for k in range(cnt)]
    check([parse_rec(r, 0)[0] for r in rows] == [3, 1, 2, 0], "SCP text rows differ")
    c = parse_rec(rows[0], 0)[3]
    check(all(parse_rec(r, 0)[1] == 4 and parse_rec(r, 0)[3] == c for r in rows),
          "SCP text record format differs")
    for j in range(n):
        rows.append(rec(4 + j, 4, 0x47, c))       # placeholder text for the new values
    new = tail.alloc(len(rows) * 12, 4, "SCP panel text list")
    tail.put(new, b"".join(rows))
    edit(tail, SCP_TEXT_HOLDER, struct.pack("<II", new, cnt + n), struct.pack("<II", text, cnt))


# ================================================================ main PM + map

def extend_main_pm(tail, entries):
    img = tail.img
    n = len(entries)
    w0, w1, w2, w3 = struct.unpack_from("<4I", img, MAIN_PM_DESC - BASE)
    check((w0, w1, w2, w3) == (MAIN_PM_COUNT << 16, 0x6129f4a4, MAIN_PM_ROWS, 0x6129f7c4),
          "main PM descriptor entry 0 differs")
    rows = [get(img, MAIN_PM_ROWS + 12 * k, 12) for k in range(MAIN_PM_COUNT)]
    check(all(parse_rec(r, 0)[1] == 4 and parse_rec(r, 0)[3] == MAIN_PM_COND for r in rows),
          "main PM rows differ")
    check(u32(img, MAIN_PM_COND - BASE) == 0, "main PM base header differs")
    for e in entries:
        gui = e["gui"]
        idx = stock_variant_rows(rows, gui)
        check(idx, "main PM has no row for GUI %#x" % gui)
        rows.insert(idx[-1] + 1, rec((gui << 8) | e["variant"], 4, e["sid"], MAIN_PM_COND))
    new = tail.alloc(len(rows) * 12, 4, "main PM rows")
    tail.put(new, b"".join(rows))
    edit(tail, MAIN_PM_DESC, struct.pack("<4I", (MAIN_PM_COUNT + n) << 16, w1, new, w3),
         struct.pack("<4I", w0, w1, w2, w3))

    entries_map = [struct.unpack_from("<II", img, SEL_MAP - BASE + 8 * k) for k in range(SEL_MAP_COUNT)]
    check(entries_map[0] == (0x0801, 0x148), "selection map first entry differs")
    check(get(img, SEL_MAP_ADD, 6) == SEL_MAP_ADD_STOCK, "selection map ADD site differs")
    check(get(img, SEL_MAP_BOUND, 2) == SEL_MAP_BOUND_STOCK, "selection map CMP site differs")
    new_map = tail.alloc((SEL_MAP_COUNT + n) * 8, 4, "selection map")
    tail.put(new_map, b"".join(struct.pack("<II", k, v) for k, v in entries_map))
    for j, e in enumerate(entries):
        pm = (e["gui"] << 8) | e["variant"]
        check(all(k != pm for k, _ in entries_map), "selection map already has %#x" % pm)
        bg = e["background"]
        if bg is None:
            bg = next((v for k, v in entries_map if (k >> 8) == e["gui"]), 0x148)
        tail.put(new_map + 8 * (SEL_MAP_COUNT + j), struct.pack("<II", pm, bg))
    edit(tail, SEL_MAP_ADD + 2, struct.pack("<I", new_map), struct.pack("<I", SEL_MAP))
    edit(tail, SEL_MAP_BOUND + 1, bytes([SEL_MAP_COUNT + n]), bytes([SEL_MAP_COUNT]))


# ================================================================ language

def patch_language(block1, entries):
    d = bytearray(block1)
    sec = LANG_SEC
    t = sec + d[sec:].find(LANG_TRAILER.encode("utf-16le"))
    check(t == sec + 0x36a4a, "language trailer moved (%#x)" % (t - sec))
    runs = [(sec + a, sec + b) for a, b in (LANG_GAP,) + LANG_POST]
    used = []
    for e in entries:
        raw = e["name"].encode("utf-16le") + b"\0\0"
        at = None
        for lo, hi in runs:
            for p in range(lo + (lo & 1), hi - len(raw) + 1, 2):
                if any(p < u_end and u_start < p + len(raw) for u_start, u_end in used):
                    continue
                if all(c == 0 for c in d[p:p + len(raw)]):
                    at = p
                    break
            if at is not None:
                break
        check(at is not None, "no room for %r in the language gap/trailer area" % e["name"])
        d[at:at + len(raw)] = raw
        used.append((at, at + len(raw)))
        struct.pack_into("<I", d, sec + LANG_TAB + 4 * e["sid"], LANG_RAM + at - sec)
        e["lang_offset"] = at - sec
        p = u32(d, sec + LANG_TAB + 4 * e["sid"]) - LANG_RAM
        check(bytes(d[sec + p:sec + p + len(raw)]) == raw, "language string %r did not round-trip" % e["name"])
    return bytes(d)


# ================================================================ capacity

def tail_bytes(n):
    """Exact blob-B tail cost of N entries with the layout in this tool."""
    return (3 * (4 + (52 + n) * NAME_REC) + (4 + (32 + n) * NAME_REC)
            + 2 * (0x20 + 4 + (52 + n) * NAME_REC)
            + (ART_ROSTER_COUNT + n) * ART_ROSTER_STRIDE
            + (ART_ROSTER_COUNT + n) * ART_ENTRY_STRIDE
            + 3 * (LIVE_COUNT + n) * 12 + 2 * (54 + n) * 12
            + (4 + n) * 12 + (MAIN_PM_COUNT + n) * 12 + (SEL_MAP_COUNT + n) * 8)


def max_entries():
    cap = GRADATION_TAIL[0] - ALLOC_BASE
    n = 0
    while tail_bytes(n + 1) <= cap:
        n += 1
    return n


# ================================================================ top level

def patch(main, entries):
    img = bytearray(modcore.runtime_image(main))
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + u32(main, BLOB_B_OFF + 16)],
          "blob B does not recompress identically")

    for base in NAME_LISTS:
        sids = {parse_rec(gui, base - BLOB_B + 4 + NAME_REC * k)[2] for k in range(NAME_COUNT)}
        check(not (sids & {e["sid"] for e in entries}), "a chosen SID is already in name list %#x" % base)

    tail = Tail(gui, img)
    extend_name_lists(tail, entries)
    extend_art_roster(tail, entries)
    extend_art_entry_table(tail, entries)
    extend_live_pm(tail, entries)
    extend_scp(tail, entries)
    extend_main_pm(tail, entries)

    check(img[BLOB_B - BASE:BLOB_B - BASE + len(gui)] == bytes(gui), "blob B image copy differs")
    for at, end, what in tail.ranges:
        check(img[at - BASE:end - BASE] == gui[at - BLOB_B:end - BLOB_B],
              "edit %s did not reach the runtime image" % what)
        print("  tail %-44s %#010x..%#010x (%#6x)" % (what, at, end, end - at))
    print("  tail allocated %#x bytes, %#010x..%#010x; Gradation patch reserved %#x..%#x"
          % (tail.at - ALLOC_BASE, ALLOC_BASE, tail.at, GRADATION_TAIL[0], GRADATION_TAIL[1]))

    new_main = modcore.rebuild_main(main, img)
    return ags.patch(new_main)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    plan = argv[argv.index("--plan") + 1] if "--plan" in argv else None
    idents = argv[argv.index("--entries") + 1] if "--entries" in argv else None
    fw = olyfw.read(src)
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")

    img = modcore.runtime_image(blocks[0]["plain"])
    if plan or idents:
        raw = load_plan(plan or idents)
    else:
        raw = [{"name": DEFAULT_NAME, "code": 0x64, "variant": 3}]
    entries = resolve_entries(img, raw)
    assign_sids(blocks[1]["plain"], entries)
    for e in entries:
        print("  entry %-10s %-20r key %#010x GUI %#04x family %#x name value %#x SID %#x"
              % (e["id"], e["name"], 0x01000000 | (e["variant"] << 16) | e["code"],
                 e["gui"], e["family"], e["name_value"], e["sid"]))
    print("  capacity: %d entries by blob-B tail; %d verified-empty SIDs; %d stock ART codes"
          % (max_entries(), len(SID_POOL), len(STOCK_VARIANTS)))

    new_main = patch(blocks[0]["plain"], entries)
    new_b1 = patch_language(blocks[1]["plain"], entries)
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
    check(all(b["stored"] == b["calc"] for b in olyfw.unpack_blocks(bytes(out))),
          "output checksum check failed")
    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s  %d new entries" % (dst, hashlib.sha256(out).hexdigest(), len(entries)))
    return 0


def _stock_variants():
    import art_filter_dump as afd
    for code, _name, nv in afd.FILTERS:
        STOCK_VARIANTS[code] = nv


_stock_variants()

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
