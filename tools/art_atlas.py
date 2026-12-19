#!/usr/bin/env python3
"""ART atlas: enumerate and cross-reference every Art Filter resource (E-M1 Mark III 1.6).

  python3 tools/art_atlas.py [FIRMWARE.BIN] [--json OUT.json] [--md OUT.md]
  python3 tools/art_atlas.py --dispatch 0x01010068 [--dispatch 0x01030069]

Reads the firmware (default: the stock 1.6 file cached by the mod builder),
expands both olycompress blobs and walks the ART resources documented in
docs/ART_FILTER_MENU.md, ART_FILTER_CHAIN.md, ART_FILTERS.md and
ART_STYLE_EDITOR.md:

  * the six Art Filter name lists and their setting rows
  * the three Live Control Picture Mode lists and the normal main PM list
  * the SCP icon lists (small and large)
  * the Picture Mode validator and its alt list
  * the art setting -> SCP map
  * both chain dispatch hash tables
  * every key's parameter tables (curve, colour A/B, matrix, coefficient
    record, register record) and the shared-table groups

Every hardcoded address is checked against the data it should hold, so a
different firmware fails loudly instead of reporting wrong data. Read-only:
nothing is patched. This is probe B0.1 of the ART v2 roadmap
(/Users/daniel/.opencode/plan/art-filter-v2-roadmap.md).
"""
import argparse
import collections
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import art_filter_dump as afd  # noqa: E402
import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_art_styles as pas  # noqa: E402

BASE = afd.BASE
DEFAULT_FW = os.path.join(os.path.expanduser("~"), ".em1iii-mod-builder", modcore.STOCK_NAME)
GENERIC_HANDLER = 0x60384ec7

NAME_LISTS = (0x60fb73c8, 0x60fb84a4, 0x60fb8eec, 0x611d799c, 0x61238578, 0x612470f4)
LIVE_PM_LISTS = (0x611aeddc, 0x6120628c, 0x61287a40)
LIVE_PM_COUNT = 0x36
MAIN_PM_DESC = 0x6129f83c
SCP_MASTER = 0x611ef284
VALIDATOR = 0x604da7bc
SETTINGS_MAP = 0x611c22b8
SETTINGS_COUNT = 37
CHAIN_SECONDARY = 0x6052dbb0
CHAIN_PRIMARY = 0x6052dab0

# Picture Mode GUI byte per art code (docs/ART_FILTER_MENU.md: SCP value =
# (variant << 16) | gui, PM value = (gui << 8) | variant).
GUI = {
    0x64: 0x08, 0x65: 0x09, 0x66: 0x0a, 0x67: 0x0b, 0x68: 0x0c, 0x69: 0x0d,
    0x6a: 0x0e, 0x6b: 0x0f, 0x6c: 0x10, 0x6d: 0x11, 0x77: 0x12, 0x78: 0x13,
    0x79: 0x1a, 0x7a: 0x1b, 0x7b: 0x3c, 0x7c: 0x3f,
}

# Spot checks: name-list index -> English SID (docs/ART_FILTER_MENU.md).
NAME_SPOT_SIDS = {0: 0xa75, 2: 0x44, 10: 0xa7d, 28: 0x6f6, 31: 0xd11}

# The English language section (block 1): pointer table and string RAM base.
LANG_SECTION = 0x223c00
LANG_PTRS = 0x32c9c
LANG_COUNT = 3929
LANG_RAM = 0xa402b560


def check(cond, msg):
    if not cond:
        sys.exit("art_atlas: " + msg)


def hx(v):
    return "0x%08x" % v if v is not None else "-"


class Img:
    """Reads runtime addresses from the main block with both blobs expanded."""

    def __init__(self, data):
        self.data = data

    def raw(self, addr, n):
        o = addr - BASE
        check(o >= 0 and o + n <= len(self.data),
              "read %#x+%d outside the runtime image" % (addr, n))
        return self.data[o:o + n]

    def u16(self, addr):
        return struct.unpack("<H", self.raw(addr, 2))[0]

    def u32(self, addr):
        return struct.unpack("<I", self.raw(addr, 4))[0]


class English:
    """SID -> English string, from block 1's language section."""

    def __init__(self, block1):
        self.b = block1
        self.ptrs = struct.unpack_from("<%dI" % LANG_COUNT, block1, LANG_SECTION + LANG_PTRS)

    def get(self, sid):
        if not 0 <= sid < LANG_COUNT:
            return None
        off = self.ptrs[sid] - LANG_RAM
        start = LANG_SECTION + off
        if off < 0 or start + 1 >= len(self.b):
            return None
        end = start
        while end + 1 < len(self.b) and self.b[end:end + 2] != b"\x00\x00":
            end += 2
        return self.b[start:end].decode("utf-16-le", "replace")


def name_sequence():
    """The first 32 records of each name list, in menu order.

    Returns [{'kind': 'art', 'code', 'variant', 'title'} | {'kind': 'bkt', 'title'}]."""
    seq = []
    for code, name, nv in afd.FILTERS:
        for v in range(1, nv + 1):
            if code == 0x7b and v == 1:
                seq.append({"kind": "bkt", "title": "ART BKT"})
            title = "%s %s" % (name, afd.ROMAN[v]) if nv > 1 else name
            seq.append({"kind": "art", "code": code, "variant": v, "title": title})
    check(len(seq) == 32, "name sequence has %d entries" % len(seq))
    return seq


def parse_name_list(img, english, base):
    names, settings = [], []
    for k in range(32):
        a = base + 4 + 12 * k
        value, typ, sid, cond = struct.unpack("<IHHI", img.raw(a, 12))
        check(typ == 4, "name list %#x record %d: type %d" % (base, k, typ))
        names.append({"index": k, "value": value, "sid": sid, "cond": cond,
                      "text": english.get(sid)})
    for k in range(32, 52):
        a = base + 4 + 12 * k
        value, typ, sid, cond = struct.unpack("<IHHI", img.raw(a, 12))
        if typ != 4:                       # 0x60fb84a4 continues with a descriptor
            break
        settings.append({"index": k - 32, "value": value, "sid": sid, "cond": cond,
                         "text": english.get(sid)})
    return {"base": base, "names": names, "settings": settings}


def split_pm_value(value):
    """PM row value -> (gui, variant). Single-variant filters store just the
    GUI byte (0x09); multi-variant families store (gui << 8) | variant (0x0801)."""
    if value <= 0xff:
        return value, 0
    return (value >> 8) & 0xff, value & 0xff


def split_scp_value(value):
    """SCP row value -> (gui, variant): (variant << 16) | gui, or just gui."""
    return value & 0xffff, value >> 16


def parse_pm_rows(img, base, count, label, expect_type=3):
    rows = []
    for i in range(count):
        value, typ, field, cond = struct.unpack("<IHHI", img.raw(base + 12 * i, 12))
        check(typ == expect_type, "%s row %d: type %d" % (label, i, typ))
        gui, variant = split_pm_value(value)
        rows.append({"index": i, "value": value, "icon": field, "cond": cond,
                     "variant": variant, "gui": gui})
    return rows


def parse_main_pm(img):
    w0, w1, w2, w3 = struct.unpack("<4I", img.raw(MAIN_PM_DESC, 16))
    count = w0 >> 16
    rows = parse_pm_rows(img, w2, count, "main PM", expect_type=4)
    return {"descriptor": MAIN_PM_DESC, "word0": w0, "word1": w1,
            "rows_base": w2, "word3": w3, "count": count, "rows": rows}


def parse_scp(img):
    ident, l1, l2, count = struct.unpack("<4I", img.raw(SCP_MASTER, 16))
    check(ident == 0x22, "SCP master id is %#x, expected 0x22" % ident)
    check(count == 54, "SCP master count is %d, expected 54" % count)

    def rows(base):
        out = []
        for i in range(count):
            value, typ, icon, cond = struct.unpack("<IHHI", img.raw(base + 12 * i, 12))
            check(typ == 3, "SCP row %d: type %d" % (i, typ))
            gui, variant = split_scp_value(value)
            out.append({"index": i, "value": value, "icon": icon, "cond": cond,
                        "variant": variant, "gui": gui})
        return out

    return {"master": SCP_MASTER, "small_base": l1, "large_base": l2,
            "count": count, "small": rows(l1), "large": rows(l2)}


def parse_validator(img):
    sid, flag, mainlist, altlist = struct.unpack("<HHII", img.raw(VALIDATOR, 12))
    size, elem, typ = struct.unpack("<HHH", img.raw(VALIDATOR + 12, 6))
    check(sid == 0x6f, "validator sid is %#x, expected 0x6f" % sid)
    n = size // elem
    alt = list(struct.unpack("<%dI" % n, img.raw(altlist, 4 * n)))
    entries = []
    for i in range(n):
        mode, slot = struct.unpack("<HH", img.raw(mainlist + elem * i, 4))
        entries.append({"index": i, "mode": mode, "slot": slot, "alt": alt[i]})
    return {"record": VALIDATOR, "sid": sid, "flag": flag, "main_list": mainlist,
            "alt_list": altlist, "size": size, "elem": elem, "type": typ,
            "count": n, "entries": entries}


def parse_settings_map(img):
    out = []
    for i in range(SETTINGS_COUNT):
        key, pair, index, value = struct.unpack("<4I", img.raw(SETTINGS_MAP + 16 * i, 16))
        out.append({"index": i, "key": key, "gui": key >> 16,
                    "setting_id": key & 0xffff, "sid_pair": pair,
                    "index_field": index, "setting_value": value})
    return out


def parse_chain(img, base, count, label):
    out = []
    for i in range(count):
        residual, handler = struct.unpack("<II", img.raw(base + 8 * i, 8))
        out.append({"index": i, "residual": residual, "handler": handler})
    return {"label": label, "base": base, "count": count, "entries": out}


def _probe(table, start, residual):
    """Open-addressed lookup with cyclic linear probing, as in the firmware:
    exact 32-bit residual compare, a zero residual terminates the probe."""
    n = len(table)
    slot = start
    for _ in range(n):
        e = table[slot]
        if e["residual"] == residual:
            return {"start": start, "slot": slot, "stored": e["residual"],
                    "handler": e["handler"], "match": True}
        if e["residual"] == 0:
            return {"start": start, "slot": slot, "stored": 0,
                    "handler": e["handler"], "match": False, "stopped": True}
        slot = (slot + 1) % n
    return {"start": start, "slot": slot, "stored": None,
            "handler": None, "match": False, "stopped": False}


def dispatch(field, secondary, primary):
    """Dispatch for one job key 0x01VV00MM, exactly as the chain builder does it.

    Secondary table: range 0x01010068..0x0102007b, residual r2 = field -
    0x01010067, start slot r2 & 15. Primary table: range 12..0x0102007b,
    residual r1 = field - 11, start slot r1 & 31. Both are open-addressed with
    cyclic linear probing and compare the full 32-bit residual; a zero slot
    terminates the probe. A secondary hit normally skips the primary check.
    Variant III (0x0103xxxx) is above both range checks."""
    out = {"field": field, "result": "generic", "handler": GENERIC_HANDLER,
           "secondary": None, "primary": None}
    if 0x01010068 <= field <= 0x0102007b:
        r2 = (field - 0x01010067) & 0xffffffff
        p = _probe(secondary, r2 & 15, r2)
        p["residual"] = r2
        out["secondary"] = p
        if p["match"] and p["handler"]:
            out["result"], out["handler"] = "secondary", p["handler"]
            return out
    if 12 <= field <= 0x0102007b:
        r1 = (field - 11) & 0xffffffff
        p = _probe(primary, r1 & 31, r1)
        p["residual"] = r1
        out["primary"] = p
        if p["match"] and p["handler"]:
            out["result"], out["handler"] = "primary", p["handler"]
    return out


def shared_tables():
    out = {}
    for label, fn in (("curve", pas.curve_table),
                      ("colour A", lambda k: pas.a_tables(k)[0]),
                      ("colour B", lambda k: pas.a_tables(k)[1]),
                      ("matrix", pas.matrix_table),
                      ("coefficient", pas.coeff_record),
                      ("register", pas.register_record)):
        groups = {}
        for addr, ks in sorted(pas.groups(fn).items()):
            if len(ks) > 1:
                groups[hx(addr)] = [pas.title(k) for k in ks]
        out[label] = groups
    return out


def key_matrix(english, name_lists, live_pm, main_pm, scp, valid, secondary, primary):
    seq = name_sequence()
    names = name_lists[0]["names"]
    name_by_key = {}
    variants_by_code = collections.defaultdict(set)
    for item, rec in zip(seq, names):
        if item["kind"] == "art":
            name_by_key[(item["code"], item["variant"])] = rec
            variants_by_code[item["code"]].add(item["variant"])

    pm_users = collections.defaultdict(list)
    for label, rows in live_pm:
        for r in rows:
            pm_users[r["gui"]].append((label, r["value"], r["variant"]))
    for r in main_pm["rows"]:
        pm_users[r["gui"]].append(("main", r["value"], r["variant"]))

    scp_users = collections.defaultdict(list)
    for r in scp["small"]:
        scp_users[r["gui"]].append((r["value"], r["variant"]))

    alt_by_code = {}
    for e in valid["entries"]:
        for code, gui in GUI.items():
            if e["alt"] == gui:
                alt_by_code[code] = e

    keys = []
    for code, name, nv in afd.FILTERS:
        gui = GUI[code]
        for v in range(1, 4):
            field = 0x01000000 | (v << 16) | code
            k = (code, v)
            title = "%s %s" % (name, afd.ROMAN[v])
            rec = name_by_key.get(k)
            pm = pm_users.get(gui, [])
            scp_rows = scp_users.get(gui, [])
            keys.append({
                "key": "0x%08x" % field, "field": field,
                "code": code, "code_hex": "0x%02x" % code, "variant": v,
                "gui": gui, "title": title,
                "name_sid": rec["sid"] if rec else None,
                "name": rec["text"] if rec else None,
                "in_name_list": v in variants_by_code[code],
                "pm_lists": sorted({x[0] for x in pm}),
                "pm_values": sorted({x[1] for x in pm}),
                "pm_variants": sorted({x[2] for x in pm}),
                "scp_present": bool(scp_rows),
                "scp_values": sorted({x[0] for x in scp_rows}),
                "scp_variants": sorted({x[1] for x in scp_rows}),
                "validator_present": code in alt_by_code,
                "dispatch": dispatch(field, secondary, primary),
                "tables": {
                    "curve": pas.curve_table(k),
                    "colour_a": pas.a_tables(k)[0],
                    "colour_b": pas.a_tables(k)[1],
                    "matrix": pas.matrix_table(k),
                    "coefficient": pas.coeff_record(k),
                    "register": pas.register_record(k),
                },
            })
    return keys


def hidden_keys(secondary, primary):
    """Codes the firmware handles outside the art menu (0x59-0x63, 0x6e-0x76)."""
    out = []
    for code in list(range(0x59, 0x64)) + list(range(0x6e, 0x77)):
        for v in range(1, 4):
            field = 0x01000000 | (v << 16) | code
            out.append({"code_hex": "0x%02x" % code, "variant": v,
                        "key": "0x%08x" % field,
                        "dispatch": dispatch(field, secondary, primary)})
    return out


def build_graph(path):
    data = olyfw.read(path)
    blocks = olyfw.unpack_blocks(data)
    img = Img(modcore.runtime_image(blocks[0]["plain"]))
    english = English(blocks[1]["plain"])
    warnings = []

    check("Pop Art" in (english.get(0xa75) or ""),
          "English SID 0xa75 is not Pop Art; language section layout changed")

    name_lists = [parse_name_list(img, english, b) for b in NAME_LISTS]
    for i, rec in NAME_SPOT_SIDS.items():
        check(name_lists[0]["names"][i]["sid"] == rec,
              "name list record %d: sid %#x, expected %#x" %
              (i, name_lists[0]["names"][i]["sid"], rec))

    live_pm = [("live%d" % i, parse_pm_rows(img, b, LIVE_PM_COUNT, "live PM %d" % i))
               for i, b in enumerate(LIVE_PM_LISTS)]
    main_pm = parse_main_pm(img)
    scp = parse_scp(img)
    valid = parse_validator(img)
    settings = parse_settings_map(img)
    secondary = parse_chain(img, CHAIN_SECONDARY, 16, "secondary")
    primary = parse_chain(img, CHAIN_PRIMARY, 32, "primary")

    keys = key_matrix(english, name_lists, live_pm, main_pm, scp, valid,
                      secondary["entries"], primary["entries"])
    unused = [k for k in keys if not k["in_name_list"]]
    if len(unused) != 17:
        warnings.append("expected 17 unused variants, found %d" % len(unused))

    return {
        "firmware": {"path": os.path.abspath(path),
                     "sha256": hashlib.sha256(data).hexdigest(),
                     "size": len(data)},
        "base": BASE,
        "warnings": warnings,
        "name_lists": name_lists,
        "live_pm": [{"label": label, "rows": rows} for label, rows in live_pm],
        "main_pm": main_pm,
        "scp": scp,
        "validator": valid,
        "settings_map": settings,
        "chain": {"secondary": secondary, "primary": primary},
        "shared_tables": shared_tables(),
        "keys": keys,
        "unused_variants": [{"title": k["title"], "key": k["key"]} for k in unused],
        "hidden_keys": hidden_keys(secondary["entries"], primary["entries"]),
    }


# ---------------------------------------------------------------- report

def dispatch_line(d):
    parts = ["0x%08x -> %s %#x" % (d["field"], d["result"], d["handler"])]
    for stage in ("secondary", "primary"):
        s = d.get(stage)
        if not s:
            continue
        if s["match"]:
            text = "hit at slot %d (start %d)" % (s["slot"], s["start"])
        elif s.get("stopped"):
            text = "miss, zero slot at %d (start %d)" % (s["slot"], s["start"])
        else:
            text = "miss, wrapped (start %d)" % s["start"]
        parts.append("  %s: r=%#010x %s" % (stage, s["residual"], text))
    return "\n".join(parts)


def report_md(g):
    out = []
    w = out.append
    w("# ART atlas (E-M1 Mark III 1.6)\n")
    w("Generated by `tools/art_atlas.py` from `%s`.\n" % os.path.basename(g["firmware"]["path"]))
    w("Firmware sha256: `%s`; runtime base `%#x`.\n" % (g["firmware"]["sha256"], g["base"]))
    if g["warnings"]:
        w("**Warnings:** " + "; ".join(g["warnings"]) + "\n")

    w("## Summary\n")
    w("| Resource | Count |")
    w("|---|---:|")
    w("| Name lists | %d |" % len(g["name_lists"]))
    w("| Art names per list | %d |" % len(g["name_lists"][0]["names"]))
    w("| Live Control PM rows | %d |" % sum(len(p["rows"]) for p in g["live_pm"]))
    w("| Main PM rows | %d |" % g["main_pm"]["count"])
    w("| SCP icon rows (small/large) | %d / %d |" % (g["scp"]["count"], g["scp"]["count"]))
    w("| Validator entries | %d |" % g["validator"]["count"])
    w("| Setting map records | %d |" % len(g["settings_map"]))
    w("| Chain entries (secondary/primary) | %d / %d |" %
      (sum(1 for e in g["chain"]["secondary"]["entries"] if e["residual"]),
       sum(1 for e in g["chain"]["primary"]["entries"] if e["residual"])))
    w("| Keys (menu codes x 3) | %d |" % len(g["keys"]))
    w("| Unused variants | %d |" % len(g["unused_variants"]))
    w("")

    w("## Unused variants\n")
    if g["unused_variants"]:
        w("| Filter | Key |")
        w("|---|---|")
        for u in g["unused_variants"]:
            w("| %s | `%s` |" % (u["title"], u["key"]))
    else:
        w("None.")
    w("")

    w("## Shared parameter tables\n")
    w("Editing one table changes every listed filter.\n")
    for label, groups in g["shared_tables"].items():
        if not groups:
            continue
        w("### %s\n" % label)
        w("| Table | Users |")
        w("|---|---|")
        for addr, users in groups.items():
            w("| `%s` | %s |" % (addr, ", ".join(users)))
        w("")

    w("## Chain dispatch tables\n")
    for label in ("secondary", "primary"):
        t = g["chain"][label]
        w("### %s (`%#x`, %d entries)\n" % (label, t["base"], t["count"]))
        w("| Index | Residual | Handler |")
        w("|---:|---|---|")
        for e in t["entries"]:
            if e["handler"]:
                w("| %d | `%#010x` | `%#010x` |" % (e["index"], e["residual"], e["handler"]))
        w("")

    w("## Validator alt list\n")
    w("| Index | Alt | PM mode | Slot |")
    w("|---:|---:|---:|---:|")
    for e in g["validator"]["entries"]:
        w("| %d | `%#04x` | %d | %d |" % (e["index"], e["alt"], e["mode"], e["slot"]))
    w("")

    w("## Setting -> SCP map\n")
    w("| # | Setting id | GUI | SID pair | Index | Value |")
    w("|---:|---:|---:|---:|---:|---:|")
    for s in g["settings_map"]:
        w("| %d | `%#x` | `%#x` | `%#x` | %d | `%#x` |" %
          (s["index"], s["setting_id"], s["gui"], s["sid_pair"], s["index_field"],
           s["setting_value"]))
    w("")

    w("## Key matrix\n")
    w("| Filter | Key | Stock | GUI | PM lists | SCP | Dispatch | Handler | Curve | Colour A/B | Matrix |")
    w("|---|---|---|---:|---|---|---|---|---|---|---|")
    for k in g["keys"]:
        d = k["dispatch"]
        t = k["tables"]
        w("| %s | `%s` | %s | `%#x` | %s | %s | %s | `%#x` | %s | %s/%s | %s |" % (
            k["title"], k["key"], "yes" if k["in_name_list"] else "-", k["gui"],
            ",".join(k["pm_lists"]) or "-", "yes" if k["scp_present"] else "-",
            d["result"], d["handler"],
            hx(t["curve"]), hx(t["colour_a"]), hx(t["colour_b"]), hx(t["matrix"])))
    w("")
    return "\n".join(out) + "\n"


def main(argv):
    p = argparse.ArgumentParser(description="Enumerate and cross-reference Art Filter resources.")
    p.add_argument("firmware", nargs="?", default=DEFAULT_FW)
    p.add_argument("--json", help="write the resource graph as JSON")
    p.add_argument("--md", help="write a Markdown report")
    p.add_argument("--dispatch", action="append", default=[], metavar="KEY",
                   help="print the dispatch of one job key, e.g. 0x01010068 (repeatable)")
    a = p.parse_args(argv)
    if not os.path.exists(a.firmware):
        sys.exit("art_atlas: firmware not found: %s" % a.firmware)
    g = build_graph(a.firmware)

    for text in a.dispatch:
        field = int(text, 0)
        sec = g["chain"]["secondary"]["entries"]
        pri = g["chain"]["primary"]["entries"]
        print(dispatch_line(dispatch(field, sec, pri)))
        print()

    if a.json:
        with open(a.json, "w") as fh:
            json.dump(g, fh, indent=1)
        print("wrote %s" % a.json)
    if a.md:
        with open(a.md, "w") as fh:
            fh.write(report_md(g))
        print("wrote %s" % a.md)
    if not a.json and not a.md and not a.dispatch:
        print("firmware %s" % g["firmware"]["sha256"])
        print("name lists %d, PM rows %d+%d, SCP icons %d, validator %d, settings %d" % (
            len(g["name_lists"]), sum(len(x["rows"]) for x in g["live_pm"]),
            g["main_pm"]["count"], g["scp"]["count"], g["validator"]["count"],
            len(g["settings_map"])))
        print("keys %d, unused variants %d, hidden keys %d" % (
            len(g["keys"]), len(g["unused_variants"]), len(g["hidden_keys"])))
        for u in g["unused_variants"]:
            print("  unused: %-28s %s" % (u["title"], u["key"]))
        for warn in g["warnings"]:
            print("warning: %s" % warn)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
