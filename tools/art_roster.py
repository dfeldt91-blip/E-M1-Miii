#!/usr/bin/env python3
"""ART roster compiler skeleton for Mod Builder v2 (E-M1 Mark III 1.6).

  python3 tools/art_roster.py stock [--json OUT.json]
  python3 tools/art_roster.py check ROSTER.json [--schema-only] [--json OUT.json]
  python3 tools/art_roster.py plan ROSTER.json [--json OUT.json] [--strict-budget]
  python3 tools/art_roster.py --selftest

The roster is the declarative filter set: a JSON list of keep / create / change /
replace / remove / reorder operations. This tool loads it, validates it against
the stock ART atlas (tools/art_atlas.py), resolves the operations in order,
allocates job keys and menu slots, enforces per-filter independence, computes a
resource budget and emits a build PLAN describing the subsystem edits that a
later mutator would apply.

Read-only: it never patches or writes firmware. The PLAN is JSON, not bytes.

Atlas input: work/art_atlas.json when present, else the firmware is read and
art_atlas.build_graph() is called (the stock 1.6 file cached by the mod
builder). Use --atlas / --firmware to override. Nothing here touches a camera.

See docs/ART_ROSTER.md (schema v0) and docs/ART_ROSTER_IMPL.md (this tool).
"""
import argparse
import collections
import copy
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import art_atlas  # noqa: E402
import modcore  # noqa: E402

FORMAT = 1
ACTIONS = ("keep", "create", "change", "replace", "remove", "reorder")
STAGES = ("curve", "colour_a", "colour_b", "matrix", "coefficient", "register")
STAGE_BYTES = {"curve": 512, "colour_a": 12, "colour_b": 12, "matrix": 18,
               "coefficient": 52, "register": 100}
STAGE_LIMITS = {"curve": (256, 0, 1023), "colour_a": (6, -32768, 32767),
                "colour_b": (6, -32768, 32767), "matrix": (9, -32768, 32767),
                "coefficient": (13, 0, 0xffffffff),
                "register": (16, 0, 0xffffff)}

DEFAULT_ATLAS = os.path.join(ROOT, "work", "art_atlas.json")
DEFAULT_FW = os.path.join(os.path.expanduser("~"), ".em1iii-mod-builder", modcore.STOCK_NAME)

# ---------------------------------------------------------------- budget model
# Documented capacities (docs/ART_MENU_RESOURCES.md, docs/ART_ROSTER.md).
MENU_ENTRY_BYTES = 164          # 13 x 12-byte records + 8-byte selection-map pair
TAIL_CAPACITY = 0x41c5          # reference-free blob-B run 0x612dcd17..0x612e0edc
TAIL_RELOC_BASE = 0x1f2c        # raw bytes of the static list relocation at N=0
LANG_GAP = 74                  # zero gap before the English section trailer
LANG_POST_TRAILER = 0x162       # post-trailer zero area (unproven for display)
ICON_AREA = 0x15ab62            # free block-1 icon area
ICON_TABLE_COPY = 0xa1b8        # 10350-entry icon table copy when adding any icon
ICON_SMALL_PIXELS = 1900        # worst case 50x38 RLE estimate
ICON_LARGE_PIXELS = 3072        # worst case 64x48 RLE estimate
VALIDATOR_MAIN_ELEM = 0x40      # 64 bytes per main validator entry
VALIDATOR_ALT_ELEM = 4
VALIDATOR_MAIN_COUNT = 26
VALIDATOR_ALT_COUNT = 26
VALIDATOR_NEW_BYTES = VALIDATOR_MAIN_ELEM + VALIDATOR_ALT_ELEM
HANDLER_STUB_BYTES = 64        # estimated clone/stub size, not measured
MENU_ROW_CEILING = 49          # 32 stock rows (incl. ART BKT) + 17 unused variants
SETTING_RECORD_BYTES = 16
SETTING_INDEX_CAPACITY = 0     # 0xf901/0xed61/0x44c1 indices are all documented as used
GRADATION_CAPACITY = 0        # per-filter Gradation storage does not exist yet

LANG_COUNT = 3929              # English pointer-table entries (block 1 section 8)

TOP_FIELDS = {"format", "firmware", "filters", "budget", "metadata", "notes"}
FILTER_FIELDS = {"id", "action", "slot", "target", "name", "icon", "key", "chain",
                 "params", "settings", "independence", "status", "shared",
                 "reuse_key", "kind", "notes"}
PARAM_FIELDS = {"curve", "colour_a", "colour_b", "matrix", "coefficient",
                "register", "register_words", "gradation"}

RESOURCE_ALIASES = {
    "curve": "table:curve", "colour_a": "table:colour_a", "coloura": "table:colour_a",
    "colour_b": "table:colour_b", "colourab": "table:colour_b",
    "matrix": "table:matrix", "coefficient": "table:coefficient",
    "register": "table:register", "register_words": "table:register",
    "handler": "handler", "chain": "handler", "name": "name",
    "gradation": "gradation", "setting": "setting",
}

DEFAULT_STOCK_TABLES = {"curve": None, "colour_a": 0x6051b032,
                        "colour_b": 0x6051b03e, "matrix": 0x6051affc,
                        "coefficient": 0x6053cac8, "register": None}


class RosterError(Exception):
    pass


def check(cond, msg):
    if not cond:
        raise RosterError(msg)


def hx(v):
    return "0x%08x" % v if v is not None else None


def slug(text):
    s = str(text).lower().replace("&", "and")
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "x"


def norm_id(text):
    return str(text).lower().replace("_", "").replace("-", "")


def digest(value):
    return hashlib.sha1(json.dumps(value, sort_keys=True).encode()).hexdigest()[:12]


def diag(severity, code, message, path=None):
    d = {"severity": severity, "code": code, "message": message}
    if path:
        d["path"] = path
    return d


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def as_int(value, what="value"):
    if is_int(value):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip(), 0)
        except ValueError:
            pass
    raise RosterError("%s is not an integer: %r" % (what, value))


def parse_field(field):
    return field & 0xff, (field >> 16) & 0xff


def field_of(code, variant):
    return 0x01000000 | ((variant & 0xff) << 16) | (code & 0xff)


def key_str(code, variant):
    return "0x%08x" % field_of(code, variant)


def parse_key_ref(value):
    """'auto' | field int/hex | {'code','variant'} -> 'auto' or (code, variant)."""
    if value is None:
        return None
    if isinstance(value, str):
        s = value.strip()
        if s.lower() == "auto":
            return "auto"
        m = re.fullmatch(r"0x([0-9a-fA-F]+)\s*[/:]\s*(\d+)", s)
        if m:
            return int(m.group(1), 16), int(m.group(2))
        if re.fullmatch(r"0x[0-9a-fA-F]+", s):
            return parse_field(int(s, 16))
        raise RosterError("key %r is not 'auto', a field like 0x01010064 or {code, variant}" % value)
    if is_int(value):
        return parse_field(value)
    if isinstance(value, dict):
        if "code" not in value:
            raise RosterError("key object needs 'code'")
        code = as_int(value["code"], "key.code")
        variant = as_int(value.get("variant", 1), "key.variant")
        return code, variant
    raise RosterError("key must be 'auto', an integer/hex field or {code, variant}")


def norm_resource(name):
    n = str(name).strip().lower().replace("-", "_").replace(" ", "_")
    if n in RESOURCE_ALIASES:
        return RESOURCE_ALIASES[n]
    if n.startswith("setting:"):
        try:
            return "setting:0x%x" % as_int(n.split(":", 1)[1])
        except RosterError:
            return n
    if n.startswith("table:"):
        return n
    return n


def public_entry(entry):
    return {k: copy.deepcopy(v) for k, v in entry.items() if not k.startswith("_")}


def plan_entry(e):
    d = public_entry(e)
    d.update({
        "origin": e.get("origin"),
        "code": e.get("_code"), "variant": e.get("_variant"), "gui": e.get("_gui"),
        "pm_value": _pm_value(e), "scp_value": _scp_value(e),
        "key_source": e.get("_key_source"), "handler": e.get("_handler_value"),
        "handler_new": e.get("_handler_new"),
    })
    return d


# ================================================================ stock model

class StockModel:
    """The stock ART resource graph from an art_atlas JSON document."""

    def __init__(self, atlas):
        self.atlas = atlas
        self.firmware = atlas.get("firmware") or {}
        self.keys = list(atlas.get("keys") or [])
        self.key_by_cv = {(k["code"], k["variant"]): k for k in self.keys}
        self.key_by_field = {k["field"]: k for k in self.keys}
        self.unused = [parse_key_ref(u["key"]) for u in atlas.get("unused_variants") or []]
        self.hidden = [parse_key_ref(h["key"]) for h in atlas.get("hidden_keys") or []]
        name_lists = atlas.get("name_lists") or []
        self.name_lists = name_lists
        self.name_records = name_lists[0].get("names", []) if name_lists else []
        self.settings_map = list(atlas.get("settings_map") or [])
        self.scp = atlas.get("scp") or {}
        self.chain = atlas.get("chain") or {}
        self.validator = atlas.get("validator") or {}
        self.validator_alts = {e["alt"] for e in self.validator.get("entries", [])}
        self.menu = self._menu()
        check(len(self.menu) == 32, "stock menu has %d entries, expected 32" % len(self.menu))
        self.by_id = {e["id"]: e for e in self.menu}
        self.by_slot = {e["slot"]: e for e in self.menu}
        self.stock_keys = {parse_key_ref(e["key"]) for e in self.menu if e.get("key")}
        self.gui_by_code = {}
        for k in self.keys:
            self.gui_by_code.setdefault(k["code"], k["gui"])

    def _icons(self, gui):
        out = {}
        for label, rows in (("small", self.scp.get("small") or []),
                            ("large", self.scp.get("large") or [])):
            for row in rows:
                if row.get("gui") == gui:
                    out["reuse" if label == "small" else "large"] = \
                        "scp_%s:0x%04x" % (label, row.get("icon") or 0)
                    break
        return out

    def _settings(self, gui):
        return ["0x%x" % s["setting_id"] for s in self.settings_map if s.get("gui") == gui]

    def _menu(self):
        seq = art_atlas.name_sequence()
        records = self.name_records
        out = []
        for i, item in enumerate(seq):
            rec = records[i] if i < len(records) else {}
            if item["kind"] == "bkt":
                out.append({"id": "stock_art_bkt", "action": "keep", "slot": i,
                            "kind": "reserved", "name": item["title"],
                            "icon": {}, "settings": [], "independence": "full",
                            "status": "tested", "origin": "stock_art_bkt",
                            "_tables": {}})
                continue
            k = self.key_by_cv.get((item["code"], item["variant"]))
            check(k is not None, "atlas has no key %#x/%d" % (item["code"], item["variant"]))
            sid = slug(next(n for c, n, nv in art_atlas.afd.FILTERS if c == item["code"]))
            setting_ids = self._settings(k["gui"])
            entry = {
                "id": "stock_%s_%d" % (sid, item["variant"]),
                "action": "keep", "slot": i, "kind": "art",
                "key": k["key"], "name": item["title"],
                "icon": self._icons(k["gui"]),
                "settings": setting_ids,
                "independence": "full", "status": "tested",
                "origin": "stock_%s_%d" % (sid, item["variant"]),
                "_code": k["code"], "_variant": k["variant"], "_gui": k["gui"],
                "_name_sid": rec.get("sid"), "_name_text": rec.get("text"),
                "_tables": dict(k.get("tables") or {}),
                "_params": {},
                "_handler": (k.get("dispatch") or {}).get("handler"),
                "_handler_value": hx((k.get("dispatch") or {}).get("handler")),
                "_handler_new": False,
                "_dispatch": k.get("dispatch") or {},
                "_settings": [{"kind": "existing", "id": as_int(x), "stock": True}
                              for x in setting_ids],
            }
            out.append(entry)
        return out

    def table_users(self, stage):
        users = collections.defaultdict(list)
        for k in self.keys:
            addr = (k.get("tables") or {}).get(stage)
            if addr is not None:
                users[addr].append(k)
        return users

    def free_chain_slots(self):
        out = {}
        for label, count in (("secondary", 16), ("primary", 32)):
            entries = ((self.chain.get(label) or {}).get("entries") or [])
            out[label] = sum(1 for i in range(count)
                             if i >= len(entries) or not entries[i].get("residual"))
        return out

    def summary(self):
        return {
            "key_candidates": len(self.keys),
            "menu_entries": len(self.menu),
            "art_menu_entries": sum(1 for e in self.menu if e.get("kind") == "art"),
            "reserved_rows": sum(1 for e in self.menu if e.get("kind") == "reserved"),
            "unused_variants": len(self.unused),
            "hidden_keys": len(self.hidden),
            "name_lists": len(self.name_lists),
            "live_pm_rows": sum(len(p.get("rows") or []) for p in self.atlas.get("live_pm") or []),
            "main_pm_rows": (self.atlas.get("main_pm") or {}).get("count"),
            "scp_rows": self.scp.get("count"),
            "validator_entries": self.validator.get("count"),
            "settings_records": len(self.settings_map),
            "chain_free_slots": self.free_chain_slots(),
        }


def stock_document(stock):
    """A round-trippable roster describing the stock ART menu."""
    filters = []
    for e in stock.menu:
        item = {"id": e["id"], "action": "keep", "slot": e["slot"]}
        if e.get("kind") == "reserved":
            item["kind"] = "reserved"
            item["name"] = e["name"]
        else:
            item["key"] = e["key"]
            item["name"] = e["name"]
            if e.get("icon"):
                item["icon"] = copy.deepcopy(e["icon"])
            if e.get("settings"):
                item["settings"] = list(e["settings"])
        item["independence"] = "full"
        item["status"] = "tested"
        filters.append(item)
    candidates = []
    for k in stock.keys:
        candidates.append({
            "key": k["key"], "code": k["code"], "variant": k["variant"],
            "gui": k["gui"], "title": k["title"],
            "in_name_list": k.get("in_name_list"),
            "dispatch": {"result": (k.get("dispatch") or {}).get("result"),
                         "handler": hx((k.get("dispatch") or {}).get("handler"))},
            "tables": {s: hx((k.get("tables") or {}).get(s)) for s in STAGES},
        })
    return {
        "format": FORMAT,
        "kind": "stock-roster",
        "firmware": copy.deepcopy(stock.firmware),
        "summary": stock.summary(),
        "filters": filters,
        "key_candidates": candidates,
        "unused_variants": [{"key": key_str(*cv)} for cv in stock.unused],
        "hidden_keys": [{"key": key_str(*cv)} for cv in stock.hidden],
        "resources": {
            "name_lists": [hx(x.get("base")) for x in stock.name_lists],
            "main_pm_descriptor": hx((stock.atlas.get("main_pm") or {}).get("descriptor")),
            "scp_master": hx(stock.scp.get("master")),
            "validator": hx(stock.validator.get("record")),
            "settings_map": hx(0x611c22b8),
            "chain_secondary": hx((stock.chain.get("secondary") or {}).get("base")),
            "chain_primary": hx((stock.chain.get("primary") or {}).get("base")),
        },
    }


# ================================================================ roster schema

def validate_roster(doc):
    """Schema + structural validation. Returns a list of diagnostics."""
    out = []

    def err(code, msg, path=None):
        out.append(diag("error", code, msg, path))

    def warn(code, msg, path=None):
        out.append(diag("warning", code, msg, path))

    if not isinstance(doc, dict):
        err("roster_not_object", "the roster must be a JSON object")
        return out
    stock_doc = doc.get("kind") == "stock-roster"
    allowed_top = set(TOP_FIELDS)
    if stock_doc:
        allowed_top |= {"kind", "summary", "key_candidates", "unused_variants",
                        "hidden_keys", "resources"}
    for field in doc:
        if field not in allowed_top and not field.startswith("x_"):
            err("unknown_field", "unknown top-level field %r" % field, field)

    if doc.get("format") != FORMAT:
        err("bad_format", "format must be %d (got %r)" % (FORMAT, doc.get("format")), "format")

    fw = doc.get("firmware")
    if fw is not None:
        if not isinstance(fw, dict):
            err("bad_firmware", "firmware must be an object", "firmware")
        else:
            allowed_fw = {"name", "sha256"}
            if stock_doc:
                allowed_fw |= {"path", "size"}
            for f in fw:
                if f not in allowed_fw and not f.startswith("x_"):
                    err("unknown_field", "unknown firmware field %r" % f, "firmware")
            if "sha256" in fw and not re.fullmatch(r"[0-9a-fA-F]{64}", str(fw["sha256"])):
                err("bad_sha256", "firmware.sha256 must be 64 hex digits", "firmware.sha256")

    if "budget" in doc and not isinstance(doc["budget"], dict):
        err("bad_budget", "budget must be an object", "budget")

    filters = doc.get("filters")
    if not isinstance(filters, list):
        err("bad_filters", "filters must be a list", "filters")
        return out

    seen_ids = {}
    for i, f in enumerate(filters):
        path = "filters[%d]" % i
        if not isinstance(f, dict):
            err("filter_not_object", "each filter must be an object", path)
            continue
        _validate_filter(f, path, err, warn, seen_ids)
    return out


def _validate_filter(f, path, err, warn, seen_ids):
    for field in f:
        if field not in FILTER_FIELDS and not field.startswith("x_"):
            err("unknown_field", "unknown filter field %r" % field, path + "." + field)

    fid = f.get("id")
    if not isinstance(fid, str) or not fid.strip():
        err("missing_id", "id is required and must be a non-empty string", path + ".id")
    else:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}", fid):
            err("bad_id", "id %r: use letters, digits, '_', '.', ':' or '-' (max 64)" % fid,
                path + ".id")
        if fid in seen_ids:
            err("duplicate_id", "id %r already used by filters[%d]" % (fid, seen_ids[fid]),
                path + ".id")
        else:
            seen_ids[fid] = int(path.split("[")[1].split("]")[0])

    action = f.get("action")
    if action not in ACTIONS:
        err("bad_action", "action must be one of %s (got %r)" % (", ".join(ACTIONS), action),
            path + ".action")
        return

    if "slot" in f:
        if not is_int(f["slot"]) or f["slot"] < 0:
            err("bad_slot", "slot must be a non-negative integer", path + ".slot")
    if "target" in f and (not isinstance(f["target"], str) or not f["target"].strip()):
        err("bad_target", "target must be a non-empty string", path + ".target")
    if "name" in f:
        name = f["name"]
        if not isinstance(name, str) or not name.strip():
            err("bad_name", "name must be a non-empty string", path + ".name")
        else:
            if len(name) > 36:
                warn("long_name", "name is %d characters; the 74-byte language gap holds "
                     "36 characters + terminator, longer names need the unproven "
                     "post-trailer area or a section relocation" % len(name), path + ".name")
            if any(ord(c) < 32 for c in name):
                err("bad_name", "name contains control characters", path + ".name")
    if "key" in f:
        try:
            parse_key_ref(f["key"])
        except RosterError as e:
            err("bad_key", str(e), path + ".key")
    if "chain" in f:
        chain = f["chain"]
        if not isinstance(chain, list):
            err("bad_chain", "chain must be a list of module ids", path + ".chain")
        else:
            seen = set()
            for j, m in enumerate(chain):
                if not isinstance(m, str) or not m.strip():
                    err("bad_chain", "chain[%d] must be a non-empty string" % j,
                        path + ".chain")
                elif m in seen:
                    err("duplicate_chain_module", "module %r appears twice" % m,
                        path + ".chain")
                else:
                    seen.add(m)
    if "icon" in f:
        _validate_icon(f["icon"], path + ".icon", err)
    if "params" in f:
        _validate_params(f["params"], path + ".params", err)
    if "settings" in f:
        _validate_settings(f["settings"], path + ".settings", err)
    if "status" in f and not _valid_status(f["status"]):
        err("bad_status", "status must be untested, emulator, tested or tested:<build>",
            path + ".status")
    if "reuse_key" in f and not isinstance(f["reuse_key"], bool):
        err("bad_reuse_key", "reuse_key must be true or false", path + ".reuse_key")
    if "kind" in f and f["kind"] not in ("art", "reserved"):
        err("bad_kind", "kind must be 'art' or 'reserved'", path + ".kind")
    if "independence" in f or "shared" in f:
        try:
            parse_independence(f)
        except RosterError as e:
            err("bad_independence", str(e), path + ".independence")

    # action-specific rules
    if action == "create":
        if "target" in f:
            err("create_has_target", "create must not have a target", path + ".target")
        if "name" not in f:
            err("create_needs_name", "create needs a name", path + ".name")
    elif action == "keep":
        pass
    elif action in ("change", "replace", "remove", "reorder"):
        if "target" not in f:
            err("missing_target", "%s needs a target" % action, path + ".target")
    if action == "change" and "key" in f:
        err("change_has_key", "change keeps the key; use replace to change it", path + ".key")
    if action == "replace" and "name" not in f:
        err("replace_needs_name", "replace needs the new name", path + ".name")
    if action == "remove":
        for field in ("name", "icon", "key", "chain", "params", "settings"):
            if field in f:
                err("remove_has_field", "remove must not set %r" % field, path + "." + field)
    if action == "reorder":
        if "slot" not in f:
            err("reorder_needs_slot", "reorder needs the destination slot", path + ".slot")
        for field in ("name", "icon", "key", "chain", "params", "settings"):
            if field in f:
                err("reorder_has_field", "reorder must not set %r" % field, path + "." + field)


def _validate_icon(icon, path, err):
    if isinstance(icon, str):
        return
    if not isinstance(icon, dict):
        err("bad_icon", "icon must be a string or an object", path)
        return
    for field in icon:
        if field not in ("reuse", "large", "new", "size", "id"):
            err("unknown_field", "unknown icon field %r" % field, path + "." + field)
    for field in ("reuse", "large", "new", "id"):
        if field in icon and not isinstance(icon[field], str):
            err("bad_icon", "icon.%s must be a string" % field, path + "." + field)
    if "size" in icon and icon["size"] not in ("small", "large", "both"):
        err("bad_icon", "icon.size must be small, large or both", path + ".size")
    if not any(k in icon for k in ("reuse", "large", "new", "id")):
        err("bad_icon", "icon object needs reuse, large, new or id", path)


def _validate_params(params, path, err):
    if not isinstance(params, dict):
        err("bad_params", "params must be an object", path)
        return
    for field, value in params.items():
        if field not in PARAM_FIELDS:
            err("unknown_param", "unknown parameter %r (allowed: %s)" %
                (field, ", ".join(sorted(PARAM_FIELDS))), path + "." + field)
            continue
        stage = "register" if field == "register_words" else field
        if stage == "gradation":
            if not isinstance(value, (str, int, dict)) or isinstance(value, bool):
                err("bad_param", "gradation must be a string, integer or object",
                    path + "." + field)
            continue
        if value is None:
            continue
        if isinstance(value, str):
            if value.startswith(("preset:", "stock:")):
                continue
            if stage == "curve" and re.fullmatch(r"\s*\d+\s*:\s*\d+(\s+\d+\s*:\s*\d+)*\s*", value):
                continue
            err("bad_param", "%s string must start with preset: or stock: (or be curve points)"
                % field, path + "." + field)
            continue
        if isinstance(value, dict):
            for k in value:
                if k not in ("values", "table", "from"):
                    err("bad_param", "unknown %s object field %r" % (field, k),
                        path + "." + field)
            if "values" in value:
                value = value["values"]
            else:
                continue
        if not isinstance(value, list):
            err("bad_param", "%s must be null, a list, a string or {values}" % field,
                path + "." + field)
            continue
        if stage == "curve" and len(value) != 256:
            err("bad_param", "curve needs 256 values", path + "." + field)
        n, lo, hi = STAGE_LIMITS.get(stage, (None, None, None))
        if n is not None and len(value) != n:
            err("bad_param", "%s needs %d values" % (field, n), path + "." + field)
        for j, v in enumerate(value):
            if not is_int(v) or not lo <= v <= hi:
                err("bad_param", "%s[%d] = %r, expected %d..%d" % (field, j, v, lo, hi),
                    path + "." + field)
                break


def _validate_settings(settings, path, err):
    if not isinstance(settings, list):
        err("bad_settings", "settings must be a list", path)
        return
    for i, s in enumerate(settings):
        p = "%s[%d]" % (path, i)
        if isinstance(s, str):
            if s != "new":
                try:
                    as_int(s)
                except RosterError:
                    err("bad_setting", "setting must be an id, 'new' or an object", p)
        elif is_int(s):
            if not 0 <= s <= 0xffff:
                err("bad_setting", "setting id must be 0..0xffff", p)
        elif isinstance(s, dict):
            if "id" in s:
                try:
                    v = as_int(s["id"])
                    if not 0 <= v <= 0xffff:
                        raise RosterError("setting id must be 0..0xffff")
                except RosterError as e:
                    err("bad_setting", str(e), p)
            elif "new" in s:
                if not isinstance(s["new"], (str, dict)):
                    err("bad_setting", "new setting must be a string or object", p)
            else:
                err("bad_setting", "setting object needs id or new", p)
        else:
            err("bad_setting", "setting must be an id, 'new' or an object", p)


def _valid_status(status):
    if isinstance(status, str):
        return status in ("untested", "emulator", "tested") or \
            re.fullmatch(r"tested[: ]\d+", status) is not None
    if isinstance(status, dict):
        return status.get("state") in ("untested", "emulator", "tested") and \
            (status.get("build") is None or is_int(status.get("build")))
    return False


def parse_independence(f):
    """Return (mode, {resource: declared value or None})."""
    spec = f.get("independence", "full")
    declared = {}
    if spec == "full" or spec is None:
        if f.get("shared"):
            raise RosterError("shared resources are declared but independence is 'full'")
        return "full", declared
    if spec == "allow_shared":
        resources = f.get("shared")
        if not isinstance(resources, list) or not resources:
            raise RosterError("independence 'allow_shared' needs a non-empty shared list")
    elif isinstance(spec, dict):
        mode = spec.get("mode", "allow_shared")
        if mode != "allow_shared":
            raise RosterError("independence.mode must be 'allow_shared'")
        resources = spec.get("resources", spec.get("shared"))
        if not isinstance(resources, list) or not resources:
            raise RosterError("independence allow_shared needs resources")
        for k in spec:
            if k not in ("mode", "resources", "shared"):
                raise RosterError("unknown independence field %r" % k)
    else:
        raise RosterError("independence must be 'full', 'allow_shared' or an object")
    for item in resources:
        if isinstance(item, str):
            declared[norm_resource(item)] = None
        elif isinstance(item, dict):
            name = item.get("resource", item.get("name", item.get("kind")))
            if not name:
                raise RosterError("shared resource needs a resource name")
            declared[norm_resource(name)] = item.get("value")
        else:
            raise RosterError("shared resource must be a string or object")
    return "allow_shared", declared


# ================================================================ resolution

class Resolver:
    def __init__(self, stock, roster):
        self.stock = stock
        self.roster = roster
        self.diags = []
        self.menu = collections.OrderedDict()
        for e in stock.menu:
            self.menu[e["slot"]] = copy.deepcopy(e)
        self.by_id = {e["id"]: e for e in self.menu.values()}
        self.key_owner = {}
        for e in self.menu.values():
            if e.get("key"):
                self.key_owner[parse_key_ref(e["key"])] = e["id"]
        self.tombstones = set()
        self.used_sids = set()
        for nl in stock.name_lists:
            for rec in nl.get("names") or []:
                if rec.get("sid") is not None:
                    self.used_sids.add(rec["sid"])
        self.next_sid = (max(self.used_sids) if self.used_sids else 0) + 1
        self.sid_rows = collections.defaultdict(set)
        for nl in stock.name_lists:
            for rec in nl.get("names") or []:
                if rec.get("sid") is not None:
                    self.sid_rows[rec["sid"]].add(rec.get("index"))
        self.gui_used = set(stock.validator_alts)
        for e in self.menu.values():
            if e.get("kind") == "art":
                self.gui_used.add(e["_gui"])
        self.next_gui = max(self.gui_used or {0x3f}) + 1
        self.new_gui = set()
        self.new_setting_ids = []

    # ------------------------------------------------------------ diagnostics
    def error(self, code, message, path=None):
        self.diags.append(diag("error", code, message, path))

    def warn(self, code, message, path=None):
        self.diags.append(diag("warning", code, message, path))

    def info(self, code, message, path=None):
        self.diags.append(diag("info", code, message, path))

    # ------------------------------------------------------------ helpers
    def _entry(self, target):
        e = self.by_id.get(target)
        if e is None and isinstance(target, str):
            norm = norm_id(target)
            matches = [k for k in self.by_id if norm_id(k) == norm]
            if len(matches) == 1:
                e = self.by_id[matches[0]]
        if e is None:
            self.error("unknown_target", "target %r is not a stock entry or an earlier roster id"
                       % target)
        return e

    def _rename(self, entry, new_id):
        old = entry["id"]
        if old == new_id:
            return
        if new_id in self.by_id:
            self.error("duplicate_id", "id %r is already used by another menu entry" % new_id)
            return
        del self.by_id[old]
        entry["id"] = new_id
        self.by_id[new_id] = entry
        for k, owner in list(self.key_owner.items()):
            if owner == old:
                self.key_owner[k] = new_id

    def _release_key(self, cv, new_owner, reuse=False):
        if reuse:
            self.key_owner.pop(cv, None)
        else:
            self.key_owner.pop(cv, None)
            self.tombstones.add(cv)

    def _available(self, cv):
        return cv not in self.key_owner and cv not in self.tombstones

    def _auto_key(self):
        for cv in self.stock.unused:
            if self._available(cv):
                return cv, "unused"
        for cv in self.stock.hidden:
            if self._available(cv):
                return cv, "hidden"
        code = 0x7d
        while True:
            for variant in (1, 2, 3):
                cv = (code, variant)
                if self._available(cv):
                    return cv, "new_code"
            code += 1

    def _key_source(self, cv):
        if cv in self.stock.unused:
            return "unused"
        if cv in self.stock.hidden:
            return "hidden"
        if cv in self.stock.stock_keys:
            return "stock"
        return "new_code"

    def _take_key(self, spec, entry, replacing=None):
        """Resolve the key for ENTRY. REPLACING is the key being replaced, if any."""
        raw = spec.get("key") if spec else None
        if raw is None:
            return None, None
        try:
            parsed = parse_key_ref(raw)
        except RosterError as e:
            self.error("bad_key", str(e))
            return None, None
        if parsed == "auto":
            cv, source = self._auto_key()
        else:
            cv, source = parsed, self._key_source(parsed)
        if cv == replacing:
            return cv, source
        if not self._available(cv):
            if cv in self.tombstones:
                self.error("key_tombstoned", "key %s is tombstoned; set reuse_key on the "
                           "remove/replace that released it" % key_str(*cv))
            else:
                self.error("duplicate_key", "key %s is already used by %s" %
                           (key_str(*cv), self.key_owner.get(cv)))
            return None, None
        self.key_owner[cv] = entry["id"]
        return cv, source

    def _gui_for_key(self, cv):
        code, _variant = cv
        gui = self.stock.gui_by_code.get(code)
        if gui is not None:
            return gui, False
        while self.next_gui in self.gui_used:
            self.next_gui += 1
        gui = self.next_gui
        self.gui_used.add(gui)
        self.new_gui.add(gui)
        return gui, True

    def _alloc_sid(self):
        while self.next_sid in self.used_sids:
            self.next_sid += 1
        sid = self.next_sid
        self.next_sid += 1
        if sid >= LANG_COUNT:
            self.error("language_sid_exhausted",
                       "no free English SID below %d; the language section must grow" % LANG_COUNT)
            return None
        self.used_sids.add(sid)
        return sid

    def _sid_unique(self, sid):
        return sid is not None and len(self.sid_rows.get(sid, ())) <= 1

    # ------------------------------------------------------------ operations
    def run(self):
        for i, spec in enumerate(self.roster.get("filters") or []):
            fn = getattr(self, "_op_" + spec["action"], None)
            if fn is None:
                continue
            fn(spec, i)
        return self

    def _apply_independence(self, entry, spec):
        if "independence" in spec:
            entry["independence"] = copy.deepcopy(spec["independence"])
        if "shared" in spec:
            entry["shared"] = copy.deepcopy(spec["shared"])

    def _op_keep(self, spec, i):
        target = spec.get("target", spec.get("id"))
        e = self._entry(target)
        if e is None:
            return
        if spec.get("slot") is not None and spec["slot"] != e["slot"]:
            self.error("keep_slot_mismatch", "keep of %r at slot %r, but it is at slot %d; "
                       "use reorder to move it" % (target, spec["slot"], e["slot"]), spec.get("id"))
        if spec.get("id") != e["id"] and norm_id(spec.get("id")) != norm_id(e["id"]):
            self.error("keep_rename", "keep must use the entry's own id %r (got %r)" %
                       (e["id"], spec.get("id")), spec.get("id"))
        for field in ("name", "icon", "key", "chain", "params", "settings"):
            if field in spec and not self._same_as_stock(e, field, spec[field]):
                self.error("keep_has_overrides", "keep sets %r; use change for that" % field,
                           spec.get("id"))
        self.menu[e["slot"]] = e

    def _same_as_stock(self, e, field, value):
        if field == "name":
            return value == e.get("name")
        if field == "key":
            try:
                return parse_key_ref(value) == parse_key_ref(e.get("key"))
            except RosterError:
                return False
        if field == "icon":
            return _icon_norm(value) == _icon_norm(e.get("icon"))
        if field == "settings":
            try:
                return sorted(as_int(x) for x in value) == \
                    sorted(as_int(x) for x in (e.get("settings") or []))
            except RosterError:
                return False
        if field == "chain":
            return value == []
        if field == "params":
            return value == {}
        return False

    def _op_create(self, spec, i):
        eid = spec["id"]
        if eid in self.by_id:
            self.error("duplicate_id", "id %r is already used by %s" % (eid, self.by_id[eid].get("id")),
                       eid)
            return
        slot = spec.get("slot")
        if slot is None:
            slot = (max(self.menu) + 1) if self.menu else 0
        if slot in self.menu:
            self.error("duplicate_slot", "slot %d is already used by %s" %
                       (slot, self.menu[slot]["id"]), eid)
            return
        if slot > (max(self.menu) + 1 if self.menu else 0):
            self.error("slot_gap", "slot %d leaves a hole after slot %d; use reorder or a "
                       "free slot" % (slot, max(self.menu)), eid)
            return
        entry = {"id": eid, "action": "create", "slot": slot, "kind": "art",
                 "origin": None, "independence": "full",
                 "status": spec.get("status", "untested"),
                 "_tables": {}, "_params": {}, "_handler_new": False,
                 "_name_edit": None, "_settings_owned": True}
        self._apply_independence(entry, spec)
        cv, source = self._take_key(dict(spec, key=spec.get("key", "auto")), entry)
        if cv is None:
            return
        entry["key"] = key_str(*cv)
        entry["_code"], entry["_variant"] = cv
        entry["_key_source"] = source
        stock_key = self.stock.key_by_cv.get(cv)
        entry["_handler"] = ((stock_key or {}).get("dispatch") or {}).get("handler")
        gui, is_new = self._gui_for_key(cv)
        entry["_gui"] = gui
        entry["_gui_new"] = is_new
        entry["name"] = spec["name"]
        entry["icon"] = _icon_norm(spec.get("icon"))
        entry["chain"] = list(spec.get("chain") or [])
        entry["_name_edit"] = self._name_edit(entry, None, spec["name"])
        self._resolve_params(entry, spec.get("params") or {}, "create", None)
        entry["_settings"] = self._resolve_settings(spec.get("settings") or [], entry)
        self._resolve_handler(entry, spec, None)
        self.menu[slot] = entry
        self.by_id[eid] = entry
        if source != "unused":
            self.warn("key_beyond_unused", "%s uses a %s key %s; the 17 unused variants are "
                      "the resource-only budget" % (eid, source, entry["key"]), eid)

    def _op_change(self, spec, i):
        e = self._entry(spec.get("target"))
        if e is None:
            return
        if e.get("kind") == "reserved":
            self.error("reserved_target", "cannot change the reserved row %r" % e["id"], e["id"])
            return
        if spec.get("slot") is not None and spec["slot"] != e["slot"]:
            self.error("change_slot_mismatch", "change keeps the slot; use reorder", spec["id"])
        if "key" in spec:
            self.error("change_has_key", "change keeps the key; use replace", spec["id"])
        e["action"] = "change"
        self._rename(e, spec["id"])
        self._apply_independence(e, spec)
        if "name" in spec:
            e["_name_edit"] = self._name_edit(e, e.get("name"), spec["name"])
            e["name"] = spec["name"]
        if "icon" in spec:
            e["icon"] = _icon_norm(spec["icon"])
        if "chain" in spec:
            e["chain"] = list(spec["chain"])
        if "params" in spec:
            self._resolve_params(e, spec["params"], "change", e)
        if "settings" in spec:
            e["_settings"] = self._resolve_settings(spec["settings"], e)
            e["_settings_owned"] = True
        self._resolve_handler(e, spec, e.get("_handler"))

    def _op_replace(self, spec, i):
        e = self._entry(spec.get("target"))
        if e is None:
            return
        if e.get("kind") == "reserved":
            self.error("reserved_target", "cannot replace the reserved row %r" % e["id"], e["id"])
            return
        if spec.get("slot") is not None and spec["slot"] != e["slot"]:
            self.error("replace_slot_mismatch", "replace keeps the slot; use reorder", spec["id"])
        old_key = parse_key_ref(e["key"])
        old_id = e["id"]
        self._rename(e, spec["id"])
        e["action"] = "replace"
        self._apply_independence(e, spec)
        new_key, source = self._take_key(spec, e, replacing=old_key)
        if new_key is None:
            new_key, source = old_key, self._key_source(old_key)
        if new_key != old_key:
            self._release_key(old_key, e["id"], reuse=bool(spec.get("reuse_key")))
            e["key"] = key_str(*new_key)
            e["_code"], e["_variant"] = new_key
            e["_key_source"] = source
            stock_key = self.stock.key_by_cv.get(new_key)
            e["_handler"] = ((stock_key or {}).get("dispatch") or {}).get("handler")
            gui, is_new = self._gui_for_key(new_key)
            e["_gui"], e["_gui_new"] = gui, is_new
        else:
            self.key_owner[old_key] = e["id"]
        base = self.stock.key_by_cv.get((e["_code"], e["_variant"]))
        e["_tables"] = dict((base or {}).get("tables") or {})
        e["name"] = spec["name"]
        e["icon"] = _icon_norm(spec.get("icon"))
        e["chain"] = list(spec.get("chain") or [])
        e["_name_edit"] = self._name_edit(e, None, spec["name"])
        e["_params"] = {}
        self._resolve_params(e, spec.get("params") or {}, "replace", e)
        e["_settings"] = self._resolve_settings(spec.get("settings") or [], e)
        e["_settings_owned"] = True
        self._resolve_handler(e, spec, None)
        if old_id != e["id"]:
            self.info("replaced", "%s replaced %s" % (e["id"], old_id), e["id"])

    def _op_remove(self, spec, i):
        e = self._entry(spec.get("target"))
        if e is None:
            return
        if e.get("kind") == "reserved":
            self.error("reserved_target", "cannot remove the reserved row %r" % e["id"], e["id"])
            return
        if spec.get("slot") is not None and spec["slot"] != e["slot"]:
            self.error("remove_slot_mismatch", "remove slot does not match %r" % e["id"], e["id"])
        cv = parse_key_ref(e["key"])
        self._release_key(cv, None, reuse=bool(spec.get("reuse_key")))
        self.menu.pop(e["slot"], None)
        self.by_id.pop(e["id"], None)
        if not spec.get("reuse_key"):
            self.info("key_tombstoned", "key %s tombstoned (set reuse_key to free it)" %
                      key_str(*cv), e["id"])

    def _op_reorder(self, spec, i):
        e = self._entry(spec.get("target"))
        if e is None:
            return
        dest = spec["slot"]
        old = e["slot"]
        if dest == old:
            return
        if dest < 0 or dest > max(self.menu):
            self.error("reorder_range", "reorder destination %d is outside the menu (0..%d)"
                       % (dest, max(self.menu)), spec["id"])
            return
        for other in self.menu.values():
            if other is e:
                continue
            if dest < old and dest <= other["slot"] < old:
                other["slot"] += 1
            elif dest > old and old < other["slot"] <= dest:
                other["slot"] -= 1
        e["slot"] = dest
        self.menu = collections.OrderedDict((x["slot"], x) for x in sorted(
            self.menu.values(), key=lambda x: x["slot"]))

    # ------------------------------------------------------------ identity
    def _name_edit(self, entry, old_name, new_name):
        old_sid = entry.get("_name_sid")
        if old_name == new_name and old_sid is not None:
            return {"op": "same", "sid": old_sid, "text": new_name, "bytes": 0}
        if old_name is not None and len(new_name) <= len(old_name) and self._sid_unique(old_sid):
            return {"op": "rewrite_string", "sid": old_sid, "old": old_name,
                    "text": new_name, "bytes": 0}
        sid = self._alloc_sid()
        return {"op": "new_string", "sid": sid, "text": new_name,
                "bytes": (len(new_name) + 1) * 2}

    def _resolve_params(self, entry, spec, action, base):
        base_tables = dict((base or {}).get("_tables") or {})
        for stage in STAGES:
            if stage in spec:
                try:
                    entry["_params"][stage] = self._param(
                        stage, spec[stage], base_tables.get(stage), entry["id"])
                except (RosterError, ValueError) as ex:
                    self.error("bad_param", "%s: %s" % (entry["id"], ex), entry["id"])
            elif action in ("create", "replace"):
                tab = base_tables.get(stage)
                if tab is not None:
                    entry["_params"][stage] = {
                        "kind": "new", "value": "new:%s:%s" % (entry["id"], stage),
                        "from": "stock:%s" % hx(tab), "bytes": STAGE_BYTES[stage]}
                else:
                    entry["_params"][stage] = {"kind": "none", "value": "none"}
            elif stage not in entry["_params"]:
                entry["_params"][stage] = {"kind": "stock", "value": "stock:%s" % hx(base_tables.get(stage)),
                                           "table": base_tables.get(stage)}

    def _param(self, stage, value, base_table, entry_id):
        field = "register_words" if stage == "register" else stage
        if value is None:
            return {"kind": "none", "value": "none"}
        if isinstance(value, str):
            if value.startswith("preset:"):
                return {"kind": "new", "value": value, "from": value,
                        "bytes": STAGE_BYTES[stage]}
            if value.startswith("stock:"):
                name = value.split(":", 1)[1]
                if name in ("default", "stock"):
                    tab = base_table if base_table is not None else DEFAULT_STOCK_TABLES.get(stage)
                elif name == "identity" and stage == "curve":
                    tab = 0x60508f06
                elif name.startswith("0x"):
                    tab = int(name, 16)
                else:
                    tab = None
                if tab is None:
                    self.warn("unresolved_stock_table",
                              "%s: stock table %r is not known for %s" % (entry_id, value, stage),
                              entry_id)
                    return {"kind": "stock_ref", "value": value, "table": None}
                return {"kind": "stock_ref", "value": "stock:%s" % hx(tab), "table": tab}
            if stage == "curve" and re.fullmatch(r"\s*\d+\s*:\s*\d+(\s+\d+\s*:\s*\d+)*\s*", value):
                return {"kind": "new", "value": "points:" + digest(value),
                        "from": value, "bytes": STAGE_BYTES[stage]}
            raise RosterError("unknown parameter string %r" % value)
        if isinstance(value, dict):
            value = value.get("values")
        if isinstance(value, list):
            return {"kind": "new", "value": "raw:" + digest(value), "raw": value,
                    "bytes": STAGE_BYTES[stage]}
        raise RosterError("bad parameter value for %s: %r" % (field, value))

    def _resolve_settings(self, settings, entry):
        out = []
        stock_ids = set()
        for s in entry.get("settings") or []:
            try:
                stock_ids.add(as_int(s))
            except RosterError:
                pass
        for item in settings:
            if isinstance(item, str) and item == "new":
                out.append(self._new_setting(entry, None))
            elif isinstance(item, dict) and "new" in item:
                spec = item["new"]
                out.append(self._new_setting(entry, spec if isinstance(spec, dict) else None))
            elif isinstance(item, dict) and "id" in item:
                sid = as_int(item["id"])
                out.append({"kind": "existing", "id": sid,
                            "value": item.get("value"),
                            "stock": sid in stock_ids})
            else:
                sid = as_int(item)
                out.append({"kind": "existing", "id": sid, "stock": sid in stock_ids})
        return out

    def _new_setting(self, entry, spec):
        spec = spec or {}
        sid = 0x5a1
        used = {s.get("setting_id") for s in self.stock.settings_map}
        while sid in used or sid in self.new_setting_ids:
            sid += 1
        self.new_setting_ids.append(sid)
        name = spec.get("name") or "MODE_COLORTONE_%s_ONOFF" % re.sub(
            r"[^A-Z0-9]+", "_", entry["id"].upper()).strip("_")
        return {"kind": "new", "id": sid, "name": name,
                "gui": spec.get("gui", entry.get("_gui")),
                "effect": spec.get("effect"),
                "property": spec.get("property", "auto")}

    def _resolve_handler(self, entry, spec, inherited):
        chain = entry.get("chain") or []
        if chain:
            # Chain handlers are stateless code: identical chains share one
            # handler identity, and handler sharing is never an independence
            # violation. A distinct chain still needs its own dispatch entry.
            entry["_handler_value"] = "chain:" + digest(chain)
            entry["_handler_new"] = True
        elif inherited is not None:
            entry["_handler_value"] = hx(inherited)
            entry["_handler_new"] = False
        else:
            h = entry.get("_handler")
            entry["_handler_value"] = hx(h) if h is not None else None
            entry["_handler_new"] = False

    # ------------------------------------------------------------ final
    def finish(self):
        self.menu = collections.OrderedDict(
            (e["slot"], e) for e in sorted(self.menu.values(), key=lambda x: x["slot"]))
        # final duplicate audit
        ids = collections.Counter(e["id"] for e in self.menu.values())
        for eid, n in ids.items():
            if n > 1:
                self.error("duplicate_id", "id %r appears %d times in the final menu" % (eid, n))
        keys = collections.Counter(e["key"] for e in self.menu.values() if e.get("key"))
        for key, n in keys.items():
            if n > 1:
                self.error("duplicate_key", "key %s appears %d times in the final menu" % (key, n))
        slots = sorted(self.menu)
        for a, b in zip(slots, slots[1:]):
            if b == a:
                self.error("duplicate_slot", "slot %d appears twice" % a)
        holes = [s for s in range(0, (max(slots) + 1 if slots else 0)) if s not in self.menu]
        if holes:
            self.warn("menu_holes", "menu has %d hole(s) at %s; reorder to compact" %
                      (len(holes), ", ".join(str(h) for h in holes[:8]) +
                       (" ..." if len(holes) > 8 else "")))
        return self


def _icon_norm(icon):
    if icon is None:
        return {}
    if isinstance(icon, str):
        return {"reuse": icon}
    out = {}
    for k in ("reuse", "large", "new", "size", "id"):
        if k in icon:
            out[k] = icon[k]
    return out


# ================================================================ plan

def compile_roster(stock, roster):
    """Validate, resolve and plan one roster. Returns a result dict."""
    schema = validate_roster(roster)
    if any(d["severity"] == "error" for d in schema):
        return {"diagnostics": schema, "ok": False}
    r = Resolver(stock, roster).run().finish()
    diags = schema + r.diags
    _check_independence(r, diags)
    summary, subsystems, keys = _build_subsystems(stock, r, roster)
    budget = _budget(stock, r, roster, summary, subsystems)
    return {"diagnostics": diags, "ok": not any(d["severity"] == "error" for d in diags),
            "menu": [plan_entry(e) for e in r.menu.values()],
            "summary": summary, "subsystems": subsystems, "keys": keys,
            "budget": budget}


# ---------------------------------------------------------------- independence

def _claims(r):
    """[(resource, value, entry, detail)] that can conflict.

    Only mutable per-filter state is claimed. Chain handlers are stateless
    code and may be shared; stock icon reuse is read-only sharing too. New
    icon data, parameter tables, settings, Gradation and names are exclusive.
    """
    out = []
    for e in r.menu.values():
        for stage, p in (e.get("_params") or {}).items():
            if p.get("kind") == "stock_ref":
                out.append(("table:" + stage, p.get("value"), e, stage))
        icon = e.get("icon") or {}
        new_icon = icon.get("new", icon.get("id"))
        if new_icon:
            out.append(("icon", new_icon, e, "new icon data"))
        for s in e.get("_settings") or []:
            if not (e["action"] in ("create", "replace") or e.get("_settings_owned")):
                continue
            if s.get("kind") == "existing":
                out.append(("setting:0x%x" % s["id"], "0x%x" % s["id"], e, "setting"))
        edit = e.get("_name_edit")
        if edit and edit.get("op") in ("new_string", "rewrite_string"):
            out.append(("name", edit.get("text"), e, "name string"))
    return out


def _shared_decl(e):
    try:
        mode, declared = parse_independence(e)
    except RosterError:
        return set(), {}
    return (set(declared) if mode == "allow_shared" else set()), declared


def _check_independence(r, diags):
    groups = collections.defaultdict(list)
    for res, value, e, detail in _claims(r):
        groups[res].append((value, e, detail))
    for res, uses in groups.items():
        for i in range(len(uses)):
            for j in range(i + 1, len(uses)):
                v1, e1, d1 = uses[i]
                v2, e2, d2 = uses[j]
                if e1 is e2:
                    continue
                s1, decl1 = _shared_decl(e1)
                s2, decl2 = _shared_decl(e2)
                declared = res in s1 and res in s2
                values_equal = v1 == v2
                declared_values_ok = (decl1.get(res) in (None, v1)) and \
                    (decl2.get(res) in (None, v2))
                if not values_equal:
                    if declared:
                        diags.append(diag("error", "shared_values_differ",
                                          "%s and %s both declare %s but use different values "
                                          "(%s vs %s); allow_shared needs identical values" %
                                          (e1["id"], e2["id"], res, v1, v2)))
                    continue
                if declared and declared_values_ok:
                    diags.append(diag("info", "allowed_shared",
                                      "%s and %s share %s = %s by declaration" %
                                      (e1["id"], e2["id"], res, v1)))
                    continue
                diags.append(diag("error", "shared_resource",
                                  "%s and %s both own %s (%s); declare allow_shared "
                                  "with identical values or give one of them its own copy" %
                                  (e1["id"], e2["id"], res, v1)))

    # a stock user that is still in the menu also consumes the resource
    final_keys = {parse_key_ref(e["key"]) for e in r.menu.values() if e.get("key")}
    for e in r.menu.values():
        for stage, p in (e.get("_params") or {}).items():
            tab = p.get("table")
            if p.get("kind") != "stock_ref" or tab is None:
                continue
            for k in r.stock.table_users(stage).get(tab, []):
                cv = (k["code"], k["variant"])
                if cv in final_keys and key_str(*cv) != e.get("key"):
                    shared, decl = _shared_decl(e)
                    sev = "warning" if "table:" + stage in shared else "error"
                    diags.append(diag(sev, "stock_table_shared",
                                      "%s uses stock %s table %s, shared with %s (%s); "
                                      "clone the table first" %
                                      (e["id"], stage, hx(tab), k["title"], k["key"])))
    names = collections.Counter(e.get("name") for e in r.menu.values() if e.get("name"))
    for name, n in sorted(names.items()):
        if n > 1:
            diags.append(diag("warning", "duplicate_display_name",
                              "%d menu entries are displayed as %r; the app id is unique but "
                              "the photographer sees the same name" % (n, name)))
    identities = collections.Counter(
        (e.get("name"), json.dumps(e.get("icon") or {}, sort_keys=True))
        for e in r.menu.values() if e.get("name"))
    for (name, icon), n in sorted(identities.items()):
        if n > 1:
            diags.append(diag("warning", "duplicate_identity",
                              "%d menu entries share the same name and icon (%r, %s); "
                              "give each filter its own identity" % (n, name, icon)))
    setting_recs = {s.get("setting_id"): s for s in r.stock.settings_map}
    for res, uses in groups.items():
        if not res.startswith("setting:"):
            continue
        sid = int(res.split(":", 1)[1], 16)
        rec = setting_recs.get(sid)
        if rec is None:
            continue
        for value, e, detail in uses:
            diags.append(diag("warning", "setting_aliases_stock",
                              "%s reuses stock setting 0x%x (GUI 0x%02x); the toggle is "
                              "shared with that filter unless the setting is cloned" %
                              (e["id"], sid, rec.get("gui") or 0)))


# ---------------------------------------------------------------- subsystems

def _pm_value(e):
    return ((e.get("_gui") or 0) << 8) | (e.get("_variant") or 0)


def _scp_value(e):
    return ((e.get("_variant") or 0) << 16) | (e.get("_gui") or 0)


def _build_subsystems(stock, r, roster):
    final = list(r.menu.values())
    origins = {e["origin"] for e in final if e.get("origin")}
    removed = [e for e in stock.menu if e["id"] not in origins]
    added = [e for e in final if not e.get("origin")]
    kept = [e for e in final if e.get("origin")]
    stock_order = [e["id"] for e in stock.menu if e["id"] in origins]
    final_order = [e["origin"] for e in final if e.get("origin")]
    reordered = stock_order != final_order

    name_edits, live_edits, main_edits, scp_edits = [], [], [], []
    validator_edits, setting_edits, chain_edits = [], [], []
    param_edits, language_edits, gradation_edits, icon_edits = [], [], [], []

    # name lists + language + icons
    for e in added:
        name_edits.append({"op": "append", "entry": e["id"], "records": 6,
                           "value": "0x%06x" % (0x5a000 + e["slot"]),
                           "sid": e["_name_edit"].get("sid"), "rebase_cond": True})
        _language_edit(language_edits, e)
        _icon_edit(icon_edits, e)
    for e in removed:
        name_edits.append({"op": "tombstone", "entry": e["id"], "records": 6,
                           "strategy": "tombstone (safer than shifting cond users)"})
    for e in kept:
        origin = stock.by_id[e["origin"]]
        if e.get("kind") == "reserved" or not e.get("key"):
            continue
        edit = e.get("_name_edit")
        if edit and edit.get("op") != "same":
            name_edits.append({"op": "rewrite", "entry": e["id"], "stock": origin["id"],
                               "from_sid": origin.get("_name_sid"), "to_sid": edit.get("sid"),
                               "text": edit.get("text"), "records": 6, "rebase_cond": True})
            _language_edit(language_edits, e)
            scp_edits.append({"op": "edit_text", "entry": e["id"],
                              "from_sid": origin.get("_name_sid"), "to_sid": edit.get("sid"),
                              "text": edit.get("text")})
        key_changed = parse_key_ref(e["key"]) != parse_key_ref(origin["key"])
        if key_changed:
            name_edits.append({"op": "rewrite_value", "entry": e["id"],
                               "stock": origin["id"],
                               "from": origin.get("key"), "to": e["key"], "records": 6})
            main_edits.append({"op": "edit_row_value", "entry": e["id"],
                               "from": origin.get("key"), "to": e["key"]})
            main_edits.append({"op": "selection_map_edit", "entry": e["id"],
                               "from": origin.get("key"), "to": e["key"]})
            for label in ("small", "large"):
                scp_edits.append({"op": "edit_icon_value", "list": label, "entry": e["id"],
                                  "from": origin.get("key"), "to": e["key"]})
        if (e.get("icon") or {}) != (origin.get("icon") or {}):
            _icon_edit(icon_edits, e)
            scp_edits.append({"op": "edit_icon", "list": "small", "entry": e["id"],
                              "to": (e.get("icon") or {}).get("reuse")})
            scp_edits.append({"op": "edit_icon", "list": "large", "entry": e["id"],
                              "to": (e.get("icon") or {}).get("large")})
            for base in (0x611aeddc, 0x6120628c, 0x61287a40):
                live_edits.append({"list": hx(base), "op": "edit_icon", "entry": e["id"],
                                   "to": (e.get("icon") or {}).get("reuse")})

    adds, removes = len(added), len(removed)
    live_count = sum(len(p.get("rows") or []) for p in stock.atlas.get("live_pm") or []) // 3 \
        if stock.atlas.get("live_pm") else 54
    for label, base in zip(("live0", "live1", "live2"), (0x611aeddc, 0x6120628c, 0x61287a40)):
        for e in added:
            live_edits.append({"list": hx(base), "op": "append", "entry": e["id"],
                               "row_type": 3, "value": _pm_value(e), "count": live_count + adds - removes})
        for e in removed:
            live_edits.append({"list": hx(base), "op": "remove", "entry": e["id"],
                               "row_type": 3, "count": live_count + adds - removes})
    for e in kept:
        origin = stock.by_id[e["origin"]]
        if e.get("kind") == "reserved" or not e.get("key"):
            continue
        if parse_key_ref(e["key"]) != parse_key_ref(origin["key"]):
            for base in (0x611aeddc, 0x6120628c, 0x61287a40):
                live_edits.append({"list": hx(base), "op": "edit_value", "entry": e["id"],
                                   "from": origin.get("key"), "to": e["key"]})

    main_count = (stock.atlas.get("main_pm") or {}).get("count", 64)
    map_count = 42
    for e in added:
        main_edits.append({"op": "append_row", "entry": e["id"], "row_type": 4,
                           "value": _pm_value(e),
                           "descriptor_count": main_count + adds - removes})
        main_edits.append({"op": "selection_map_append", "entry": e["id"],
                           "pm_value": _pm_value(e), "background_id": "auto",
                           "count": map_count + adds - removes})
    for e in removed:
        main_edits.append({"op": "remove_row", "entry": e["id"],
                           "descriptor_count": main_count + adds - removes})
        main_edits.append({"op": "selection_map_remove", "entry": e["id"],
                           "count": map_count + adds - removes})
    if adds or removes:
        main_edits.append({"op": "patch_immediate", "address": "0x60eca403",
                           "from": 42, "to": map_count + adds - removes,
                           "note": "CMP 42,d3 selection-map bound"})
        main_edits.append({"op": "descriptor_word0",
                           "from": "0x%08x" % (main_count << 16),
                           "to": "0x%08x" % ((main_count + adds - removes) << 16)})

    scp_count = (stock.scp or {}).get("count") or 54
    text_count = 4
    for e in added:
        scp_edits.append({"op": "append_icon", "list": "small", "entry": e["id"],
                          "icon": (e.get("icon") or {}).get("reuse"),
                          "value": _scp_value(e),
                          "master_count": scp_count + adds - removes})
        scp_edits.append({"op": "append_icon", "list": "large", "entry": e["id"],
                          "icon": (e.get("icon") or {}).get("large"),
                          "master_count": scp_count + adds - removes})
        scp_edits.append({"op": "append_text", "entry": e["id"],
                          "text_count": text_count + adds - removes})
    for e in removed:
        scp_edits.append({"op": "remove_icon", "list": "small", "entry": e["id"],
                          "master_count": scp_count + adds - removes})
        scp_edits.append({"op": "remove_icon", "list": "large", "entry": e["id"],
                          "master_count": scp_count + adds - removes})
        scp_edits.append({"op": "remove_text", "entry": e["id"],
                          "text_count": text_count + adds - removes})

    for gui in sorted(r.new_gui):
        validator_edits.append({"op": "append_main", "gui": "0x%02x" % gui,
                                "record_bytes": VALIDATOR_MAIN_ELEM, "slot": "auto"})
        validator_edits.append({"op": "append_alt", "gui": "0x%02x" % gui,
                                "record_bytes": VALIDATOR_ALT_ELEM})
    if r.new_gui:
        validator_edits.append({"op": "update_size",
                                "from": (stock.validator.get("size") or 0),
                                "to": (stock.validator.get("size") or 0) +
                                      VALIDATOR_MAIN_ELEM * len(r.new_gui)})

    for sid in r.new_setting_ids:
        setting_edits.append({"op": "append_map_record", "setting": "0x%x" % sid,
                              "record_bytes": SETTING_RECORD_BYTES,
                              "relocate_map_to": "0x612dcd17"})
        setting_edits.append({"op": "patch_immediate", "address": "0x60deb8b5",
                              "from": 37, "to": 37 + len(r.new_setting_ids),
                              "note": "CMP 37,d3 settings-map bound"})
        setting_edits.append({"op": "property_map_entry", "setting": "0x%x" % sid,
                              "property": "auto", "index": "auto (no free index documented)"})
        setting_edits.append({"op": "block2_name_row", "setting": "0x%x" % sid,
                              "table": "0x20403f0", "stride": 52})
        setting_edits.append({"op": "colortone_switch_case", "setting": "0x%x" % sid,
                              "sites": ["0x60deb5e5", "0x60dec2cc", "0x60dec5b4"]})
    for e in final:
        for s in e.get("_settings") or []:
            if s.get("kind") == "new":
                continue
            if s.get("stock"):
                continue
            setting_edits.append({"op": "alias_existing", "entry": e["id"],
                                  "setting": "0x%x" % s["id"],
                                  "warning": "aliases the stock setting unless cloned"})

    chain, placements = _chain_edits(stock, r)
    chain_edits.extend(chain)

    for e in final:
        for stage, p in (e.get("_params") or {}).items():
            if p.get("kind") == "new":
                param_edits.append({"op": "allocate", "entry": e["id"], "stage": stage,
                                    "bytes": p.get("bytes", STAGE_BYTES.get(stage)),
                                    "from": p.get("from"), "value": p.get("value")})
            elif p.get("kind") == "stock_ref" and p.get("table") is not None:
                param_edits.append({"op": "reference", "entry": e["id"], "stage": stage,
                                    "table": hx(p["table"]),
                                    "note": "shared stock table"})
        if e["action"] in ("create", "replace"):
            gradation_edits.append({"op": "allocate_group", "entry": e["id"],
                                    "setting": "auto", "auto_flag": "auto",
                                    "proven": False,
                                    "note": "per-filter Gradation storage does not exist yet"})

    changed = [e for e in kept if e.get("action") == "change" or
               (_entry_changed(e, stock.by_id[e["origin"]]) and e.get("action") != "replace")]
    replaced = [e for e in kept if e.get("action") == "replace"]
    summary = {
        "filters": len(roster.get("filters") or []),
        "menu_rows": len(final),
        "menu_positions": (max(e["slot"] for e in final) + 1) if final else 0,
        "stock_menu_rows": len(stock.menu),
        "created": len(added),
        "removed": len(removed),
        "kept": len(kept),
        "changed": len(changed),
        "replaced": len(replaced),
        "reordered": bool(reordered),
        "new_handlers": len({e.get("_handler_value") for e in final
                             if e.get("_handler_new")}),
        "chain_entries": sum(1 for e in final if e.get("_handler_new")),
        "new_settings": len(r.new_setting_ids),
        "new_gui": len(r.new_gui),
        "new_icons": sum(1 for x in icon_edits if x.get("op") == "new"),
        "new_gradation": len(gradation_edits),
        "language_bytes": sum(x.get("bytes", 0) for x in language_edits
                              if x.get("op") == "new_string"),
        "name_list_edits": len(name_edits),
        "menu_edits": bool(name_edits or live_edits or main_edits or scp_edits),
        "max_modules": max([len(e.get("chain") or []) for e in final] or [0]),
    }
    keys = {
        "allocated": [{"entry": e["id"], "key": e["key"],
                       "source": e.get("_key_source", "stock")}
                      for e in final if e["action"] in ("create", "replace") or
                      e.get("_key_source")],
        "tombstoned": [key_str(*cv) for cv in sorted(r.tombstones)],
        "unused_left": [key_str(*cv) for cv in stock.unused
                        if cv not in r.key_owner and cv not in r.tombstones],
        "ownership": {key_str(*cv): owner for cv, owner in sorted(r.key_owner.items())},
    }
    subsystems = {
        "name_lists": {"lists": [hx(x.get("base")) for x in stock.name_lists],
                       "relocate_to": "0x612dcd17", "rebase_cond": True,
                       "edits": name_edits},
        "live_pm": {"edits": live_edits},
        "main_pm": {"edits": main_edits},
        "scp_icon_text": {"edits": scp_edits},
        "validator": {"edits": validator_edits},
        "settings": {"edits": setting_edits},
        "chain": {"edits": chain_edits, "placements": placements,
                  "module_counts": {e["id"]: len(e.get("chain") or [])
                                    for e in final if e.get("chain")}},
        "parameter_tables": {"edits": param_edits},
        "language": {"edits": language_edits},
        "icons": {"edits": icon_edits},
        "gradation": {"edits": gradation_edits},
    }
    return summary, subsystems, keys


def _entry_changed(e, origin):
    if not e.get("key"):
        return False
    if parse_key_ref(e.get("key")) != parse_key_ref(origin.get("key")):
        return True
    if e.get("name") != origin.get("name"):
        return True
    if (e.get("icon") or {}) != (origin.get("icon") or {}):
        return True
    if (e.get("chain") or []) != (origin.get("chain") or []):
        return True
    if [s.get("id") for s in e.get("_settings") or []] != \
            [s.get("id") for s in origin.get("_settings") or []]:
        return True
    return any(p.get("kind") == "new" for p in (e.get("_params") or {}).values())


def _language_edit(edits, e):
    edit = e.get("_name_edit")
    if not edit:
        return
    if edit["op"] == "new_string":
        edits.append({"op": "new_string", "entry": e["id"], "sid": edit.get("sid"),
                      "text": edit.get("text"), "units": len(edit.get("text") or "") + 1,
                      "bytes": edit.get("bytes")})
    elif edit["op"] == "rewrite_string":
        edits.append({"op": "rewrite_string", "entry": e["id"], "sid": edit.get("sid"),
                      "text": edit.get("text"), "bytes": 0})


def _icon_edit(edits, e):
    icon = e.get("icon") or {}
    if "new" in icon or "id" in icon:
        size = icon.get("size", "small")
        pixels = {"small": ICON_SMALL_PIXELS, "large": ICON_LARGE_PIXELS,
                  "both": ICON_SMALL_PIXELS + ICON_LARGE_PIXELS}[size]
        edits.append({"op": "new", "entry": e["id"], "id": icon.get("new", icon.get("id")),
                      "size": size, "table_entry": 4, "descriptor": 24,
                      "pixels_estimate": pixels,
                      "table_copy_once": ICON_TABLE_COPY})
    else:
        edits.append({"op": "reuse", "entry": e["id"],
                      "from": icon.get("reuse") or icon.get("large") or "stock"})


def _chain_edits(stock, r):
    tables = {}
    for label, count in (("secondary", 16), ("primary", 32)):
        entries = ((stock.chain.get(label) or {}).get("entries") or [])
        rows = []
        for i in range(count):
            e = entries[i] if i < len(entries) else {}
            rows.append({"index": i, "residual": e.get("residual", 0),
                         "handler": e.get("handler", 0)})
        tables[label] = rows
    edits, placements = [], []
    for e in r.menu.values():
        if not e.get("_handler_new"):
            continue
        cv = parse_key_ref(e["key"])
        field = field_of(*cv)
        if 0x01010068 <= field <= 0x0102007b:
            label, residual, mask, start = "secondary", (field - 0x01010067) & 0xffffffff, 15, None
        elif 12 <= field <= 0x0102007b:
            label, residual, mask, start = "primary", (field - 11) & 0xffffffff, 31, None
        else:
            edits.append({"op": "range_patch_required", "entry": e["id"], "field": hx(field),
                          "note": "variant III / code above 0x7c is outside both dispatch "
                                  "range checks"})
            continue
        table = tables[label]
        slot = residual & mask
        placed = None
        for _ in range(len(table)):
            row = table[slot]
            if row["residual"] == residual:
                placed = ("edit", slot)
                break
            if row["residual"] == 0:
                placed = ("insert", slot)
                break
            slot = (slot + 1) % len(table)
        if placed is None:
            edits.append({"op": "table_full", "entry": e["id"], "table": label,
                          "note": "no zero slot left on the probe path"})
            continue
        op, slot = placed
        table[slot] = {"index": slot, "residual": residual,
                       "handler": e["_handler_value"]}
        edits.append({"op": "edit_entry" if op == "edit" else "insert_entry",
                      "entry": e["id"], "table": label, "slot": slot,
                      "residual": hx(residual), "handler": e["_handler_value"]})
        placements.append({"entry": e["id"], "table": label, "slot": slot,
                           "start": residual & mask, "probe_steps":
                           (slot - (residual & mask)) % len(table)})
    for label, table in tables.items():
        zeros = sum(1 for row in table if row["residual"] == 0)
        if zeros == 0:
            edits.append({"op": "table_full", "table": label,
                          "note": "a full table cannot terminate a miss"})
    return edits, placements


# ---------------------------------------------------------------- budget

def _budget(stock, r, roster, summary, subsystems):
    opts = roster.get("budget") or {}
    tail_cap = int(opts.get("blob_b_tail", TAIL_CAPACITY))
    tail_reserved = int(opts.get("blob_b_tail_reserved", 0))
    lang_gap = int(opts.get("language_gap", LANG_GAP))
    lang_gap_res = int(opts.get("language_gap_reserved", 0))
    lang_post = int(opts.get("language_post_trailer", LANG_POST_TRAILER))
    lang_post_res = int(opts.get("language_post_reserved", 0))
    icon_cap = int(opts.get("icon_area", ICON_AREA))
    icon_res = int(opts.get("icon_area_reserved", 0))
    stub_bytes = int(opts.get("handler_stub_bytes", HANDLER_STUB_BYTES))

    new_handlers = summary["new_handlers"]
    new_settings = summary["new_settings"]
    new_gui = summary["new_gui"]
    adds = summary["created"]
    menu_edits = summary["menu_edits"]

    tail_used = 0
    if menu_edits:
        tail_used += TAIL_RELOC_BASE
    tail_used += MENU_ENTRY_BYTES * adds
    tail_used += SETTING_RECORD_BYTES * new_settings
    tail_used += stub_bytes * new_handlers
    if new_gui:
        tail_used += VALIDATOR_MAIN_COUNT * VALIDATOR_MAIN_ELEM + \
            VALIDATOR_ALT_COUNT * VALIDATOR_ALT_ELEM + VALIDATOR_NEW_BYTES * new_gui

    lang_used = summary["language_bytes"]
    icon_new = [x for x in subsystems["icons"]["edits"] if x.get("op") == "new"]
    icon_used = (ICON_TABLE_COPY if icon_new else 0) + \
        sum(4 + 24 + x.get("pixels_estimate", 0) for x in icon_new)

    chain_cap = sum(stock.free_chain_slots().values())
    chain_edits = subsystems["chain"]["edits"]
    chain_used = sum(1 for x in chain_edits if x.get("op") in ("insert_entry", "edit_entry"))
    chain_ok = not any(x.get("op") == "table_full" for x in chain_edits)
    range_patches = len({x.get("field") for x in chain_edits
                         if x.get("op") == "range_patch_required"})
    max_modules = summary.get("max_modules", 0)

    items = []

    def add(item, unit, used, cap, status, note=""):
        items.append({"item": item, "unit": unit, "used": used,
                      "capacity": cap,
                      "remaining": (cap - used) if isinstance(cap, int) else None,
                      "status": status, "note": note})

    add("menu_rows", "rows", summary.get("menu_positions", summary["menu_rows"]),
        MENU_ROW_CEILING,
        "over" if summary.get("menu_positions", summary["menu_rows"]) > MENU_ROW_CEILING
        else "ok",
        "32 stock rows (incl. ART BKT) + 17 unused variants")
    add("menu_entry_bytes", "bytes", MENU_ENTRY_BYTES * adds, None, "info",
        "13 x 12-byte records + 8-byte selection-map pair per new row")
    tail_status = "over" if tail_used > tail_cap - tail_reserved else \
        ("warn" if tail_used > 0.8 * (tail_cap - tail_reserved) else "ok")
    add("blob_b_tail", "bytes", tail_used, tail_cap - tail_reserved, tail_status,
        "0x612dcd17..0x612e0edc; shared with every other blob-B mod")
    gap = lang_gap - lang_gap_res
    post = lang_post - lang_post_res
    gap_used = min(lang_used, gap)
    post_used = max(0, lang_used - gap)
    if post_used > post:
        lang_status = "over"
    elif post_used > 0:
        lang_status = "warn"
    elif gap_used > 0.8 * gap:
        lang_status = "warn"
    else:
        lang_status = "ok"
    add("language_gap", "bytes", gap_used, gap, lang_status,
        "74-byte zero gap before the English trailer")
    add("language_post_trailer", "bytes", post_used, post,
        "over" if post_used > post else ("warn" if post_used else "ok"),
        "zeros after the trailer; display not proven")
    add("icons", "bytes", icon_used, icon_cap - icon_res,
        "over" if icon_used > icon_cap - icon_res else "ok",
        "block-1 icon area; adding any icon copies the 10350-entry table once")
    add("chain_slots", "entries", chain_used, chain_cap,
        "over" if (chain_used > chain_cap or not chain_ok) else "ok",
        "dispatch entries for custom chains; base clones reuse the generic handler")
    add("dispatch_range_patch", "keys", range_patches, None,
        "warn" if range_patches else "ok",
        "only a custom chain on variant III / code above 0x7c needs it; base clones "
        "already dispatch to the generic handler")
    add("chain_modules", "modules/filter", max_modules, None,
        "unproven" if max_modules else "ok", "per-chain module ceiling not measured (A2.3)")
    add("handler_clones", "handlers", new_handlers, None,
        "unproven" if new_handlers else "ok",
        "custom chains only; identical chains share one clone (A1.8/A2.6 unproven)")
    add("setting_records", "records", new_settings, None, "info",
        "16-byte settings-map records (map must be relocated)")
    add("setting_indices", "indices", new_settings, SETTING_INDEX_CAPACITY,
        "blocked" if new_settings else "ok",
        "no free 0xf901/0xed61/0x44c1 index is documented")
    add("gradation_groups", "groups", summary["new_gradation"], GRADATION_CAPACITY,
        "blocked" if summary["new_gradation"] else "ok",
        "per-filter Gradation storage is not implemented; all ART share 0x69/0x8eb9")
    add("validator_entries", "entries", new_gui, None, "info",
        "new GUI bytes need a main + alt validator entry and a size update")
    add("parameter_table_bytes", "bytes",
        sum(x.get("bytes") or 0 for x in subsystems["parameter_tables"]["edits"]
            if x.get("op") == "allocate"), None, "info",
        "new curve/colour/matrix/coefficient/register tables")

    over = [x["item"] for x in items if x["status"] == "over"]
    blocked = [x["item"] for x in items if x["status"] == "blocked"]
    unproven = [x["item"] for x in items if x["status"] == "unproven"]
    return {"items": items, "over": over, "blocked": blocked, "unproven": unproven,
            "warnings": [x["item"] for x in items if x["status"] == "warn"],
            "options": {"blob_b_tail": tail_cap, "blob_b_tail_reserved": tail_reserved,
                        "language_gap": lang_gap, "language_gap_reserved": lang_gap_res,
                        "language_post_trailer": lang_post,
                        "language_post_reserved": lang_post_res,
                        "icon_area": icon_cap, "icon_area_reserved": icon_res,
                        "handler_stub_bytes": stub_bytes}}


# ================================================================ input/output

def load_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_atlas(atlas_path=None, firmware=None, allow_build=True):
    if atlas_path:
        if not os.path.exists(atlas_path):
            raise RosterError("atlas not found: %s" % atlas_path)
        return load_json(atlas_path)
    if os.path.exists(DEFAULT_ATLAS):
        return load_json(DEFAULT_ATLAS)
    if firmware and allow_build:
        if not os.path.exists(firmware):
            raise RosterError("firmware not found: %s" % firmware)
        return art_atlas.build_graph(firmware)
    raise RosterError("no atlas: pass --atlas, or --firmware so tools/art_atlas.py can build "
                      "one (stock 1.6 is expected at %s)" % DEFAULT_FW)


def write_json(path, doc):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
        fh.write("\n")


def plan_document(stock, roster, roster_path, result):
    fw = stock.firmware or {}
    sha = None
    if roster_path and os.path.exists(roster_path):
        sha = hashlib.sha256(open(roster_path, "rb").read()).hexdigest()
    return {
        "format": FORMAT,
        "kind": "art-roster-plan",
        "firmware": {"name": fw.get("name") or os.path.basename(fw.get("path") or DEFAULT_FW),
                     "sha256": fw.get("sha256")},
        "roster": {"path": os.path.abspath(roster_path) if roster_path else None,
                   "sha256": sha},
        "summary": result["summary"],
        "menu": result["menu"],
        "keys": result["keys"],
        "subsystems": result["subsystems"],
        "budget": result["budget"],
        "diagnostics": result["diagnostics"],
    }


# ================================================================ selftest

def _synthetic_atlas():
    filters = art_atlas.afd.FILTERS
    keys = []
    menu_cv = []
    for item in art_atlas.name_sequence():
        if item["kind"] == "art":
            menu_cv.append((item["code"], item["variant"]))
    for code, name, nv in filters:
        for variant in (1, 2, 3):
            field = field_of(code, variant)
            keys.append({
                "key": "0x%08x" % field, "field": field, "code": code,
                "code_hex": "0x%02x" % code, "variant": variant,
                "gui": art_atlas.GUI.get(code, code),
                "title": "%s %s" % (name, art_atlas.afd.ROMAN[variant]),
                "name_sid": 0xa75 + code, "name": name,
                "in_name_list": (code, variant) in menu_cv,
                "pm_lists": ["live0", "live1", "live2", "main"],
                "pm_values": [art_atlas.GUI.get(code, code)],
                "scp_present": True, "validator_present": True,
                "dispatch": {"result": "secondary" if code == 0x68 else "generic",
                             "handler": 0x603845c1 if code == 0x68 else 0x60384ec7},
                "tables": {
                    "curve": 0x60500000 + code * 0x100 + variant * 0x10,
                    "colour_a": 0x60510000 + code * 0x100,
                    "colour_b": 0x60520000 + code * 0x100 + variant,
                    "matrix": 0x60530000 + code * 0x100 + variant,
                    "coefficient": 0x60540000 + (code & 1),
                    "register": 0x60550000 + code * 0x100 + variant,
                },
            })
    names = []
    for i, item in enumerate(art_atlas.name_sequence()):
        names.append({"index": i, "value": 0x58600 + i, "sid": 0xa75 + i,
                      "cond": 0x60fb73c8 + 4, "text": item["title"]})
    small = [{"index": i, "gui": k["gui"], "icon": 0x1100 + k["gui"], "value": k["gui"]}
             for i, k in enumerate(keys) if k["in_name_list"]]
    large = [{"index": i, "gui": k["gui"], "icon": 0x2100 + k["gui"], "value": k["gui"]}
             for i, k in enumerate(keys) if k["in_name_list"]]
    unused = [{"title": k["title"], "key": k["key"]} for k in keys if not k["in_name_list"]]
    hidden = [{"key": "0x%08x" % field_of(0x59, v)} for v in (1, 2, 3)]
    return {
        "firmware": {"path": "/nonexistent/synthetic.BIN", "sha256": "0" * 64, "size": 0},
        "base": 0x60021020, "warnings": [],
        "name_lists": [{"base": 0x60fb73c8 + i * 0x1000, "names": names, "settings": []}
                       for i in range(6)],
        "live_pm": [{"label": "live%d" % i, "rows": [{"index": j, "gui": j}
                                                    for j in range(54)]} for i in range(3)],
        "main_pm": {"descriptor": 0x6129f83c, "count": 64,
                    "rows": [{"index": j, "gui": j} for j in range(64)]},
        "scp": {"master": 0x611ef284, "count": 54, "small": small, "large": large},
        "validator": {"record": 0x604da7bc, "sid": 0x6f, "size": 26 * 64, "elem": 64,
                      "count": 26,
                      "entries": [{"index": i, "alt": art_atlas.GUI.get(0x64 + i, 8 + i),
                                   "mode": i, "slot": i} for i in range(26)]},
        "settings_map": [],
        "chain": {"secondary": {"base": 0x6052dbb0, "count": 16,
                                "entries": [{"index": i, "residual": 0, "handler": 0}
                                            for i in range(16)]},
                  "primary": {"base": 0x6052dab0, "count": 32,
                              "entries": [{"index": i, "residual": 0, "handler": 0}
                                          for i in range(32)]}},
        "shared_tables": {},
        "keys": keys,
        "unused_variants": unused,
        "hidden_keys": hidden,
    }


def selftest(verbose=False):
    checks = []

    def ok(cond, msg):
        checks.append((bool(cond), msg))
        if verbose:
            print("%s %s" % ("PASS" if cond else "FAIL", msg))

    stock = StockModel(_synthetic_atlas())
    stock_doc = stock_document(stock)
    ok(len(stock_doc["filters"]) == 32, "stock roster has 32 menu entries")
    ok(len(stock_doc["key_candidates"]) == 48, "stock roster has 48 key candidates")
    ok(len(stock_doc["unused_variants"]) == 17, "stock roster has 17 unused variants")

    res = compile_roster(stock, {"format": 1, "filters": stock_doc["filters"]})
    ok(res["ok"], "stock roster round-trips with no errors")
    ok(res["summary"]["created"] == 0 and res["summary"]["removed"] == 0,
       "stock round-trip creates/removes nothing")
    ok(not res["summary"]["menu_edits"], "stock round-trip needs no menu edits")

    bad = {"format": 1, "filters": [{"id": "x", "action": "bogus"}]}
    codes = {d["code"] for d in validate_roster(bad)}
    ok("bad_action" in codes, "schema rejects an unknown action")

    dup = {"format": 1, "filters": [
        {"id": "x", "action": "keep", "target": "stock_pop_art_1"},
        {"id": "x", "action": "keep", "target": "stock_pop_art_1"}]}
    codes = {d["code"] for d in validate_roster(dup)}
    ok("duplicate_id" in codes, "schema rejects duplicate ids")

    res = compile_roster(stock, {"format": 1, "filters": [
        {"id": "u1", "action": "create", "name": "User One",
         "chain": ["0x603839fd"]},
        {"id": "u2", "action": "create", "name": "User Two",
         "chain": ["0x603839fd"]}]})
    ok(res["ok"], "two creates resolve")
    k1, k2 = [x["key"] for x in res["keys"]["allocated"][:2]]
    ok(k1 != k2, "auto key allocation gives distinct keys")
    ok(res["summary"]["new_handlers"] == 1,
       "two identical chains share one handler clone")

    res = compile_roster(stock, {"format": 1, "filters": [
        {"id": "i1", "action": "create", "name": "Icon One", "icon": {"new": "same_icon"}},
        {"id": "i2", "action": "create", "name": "Icon Two", "icon": {"new": "same_icon"}}]})
    ok(any(d["code"] == "shared_resource" for d in res["diagnostics"]),
       "two filters owning the same new icon are refused")

    res = compile_roster(stock, {"format": 1, "filters": [
        {"id": "u1", "action": "create", "name": "User One",
         "key": "0x01010064"}]})
    ok(not res["ok"] and any(d["code"] == "duplicate_key" for d in res["diagnostics"]),
       "an explicit stock key is refused")

    res = compile_roster(stock, {"format": 1, "filters": [
        {"id": "u1", "action": "create", "slot": 0, "name": "User One"}]})
    ok(not res["ok"] and any(d["code"] == "duplicate_slot" for d in res["diagnostics"]),
       "a create on an occupied slot is refused")

    victim = stock.menu[0]
    victim_tab = victim["_tables"]["curve"]
    roster = {"format": 1, "filters": [
        {"id": "rm", "action": "remove", "target": victim["id"]},
        {"id": "a", "action": "create", "name": "Same A",
         "params": {"curve": "stock:%s" % hx(victim_tab)}},
        {"id": "b", "action": "create", "name": "Same B",
         "params": {"curve": "stock:%s" % hx(victim_tab)}}]}
    res = compile_roster(stock, roster)
    ok(any(d["code"] == "shared_resource" for d in res["diagnostics"]),
       "two filters owning one stock table are refused")
    for f in roster["filters"][1:]:
        f["independence"] = "allow_shared"
        f["shared"] = [{"resource": "table:curve", "value": "stock:%s" % hx(victim_tab)}]
    res = compile_roster(stock, roster)
    ok(not any(d["code"] in ("shared_resource", "shared_values_differ")
               for d in res["diagnostics"]),
       "allow_shared with identical values is accepted")

    roster = {"format": 1, "filters": [
        {"id": "rm", "action": "remove", "target": victim["id"]},
        {"id": "a", "action": "create", "slot": victim["slot"], "name": "Reuse Slot"}]}
    res = compile_roster(stock, roster)
    ok(res["ok"] and res["summary"]["created"] == 1,
       "a removed slot can be reused by create")

    roster = {"format": 1, "filters": [
        {"id": "mv", "action": "reorder", "target": "stock_pop_art_1", "slot": 5}]}
    res = compile_roster(stock, roster)
    slot = next(x["slot"] for x in res["menu"] if x["id"] == "stock_pop_art_1")
    ok(slot == 5, "reorder moves the target")
    ok(sorted(x["slot"] for x in res["menu"]) == list(range(32)),
       "reorder keeps the menu dense")

    roster = {"format": 1, "filters": [
        {"id": "ch", "action": "change", "target": "stock_pop_art_1", "key": "auto"}]}
    codes = {d["code"] for d in validate_roster(roster)}
    ok("change_has_key" in codes, "change cannot change the key")

    roster = {"format": 1, "filters": [
        {"id": "rp", "action": "replace", "target": "stock_pop_art_2",
         "name": "Replaced", "key": "auto", "chain": ["0x603839fd"]}]}
    res = compile_roster(stock, roster)
    ok(res["ok"], "replace resolves")
    ok(next(x for x in res["menu"] if x["id"] == "rp")["slot"] ==
       next(x for x in stock.menu if x["id"] == "stock_pop_art_2")["slot"],
       "replace keeps the slot")

    roster = {"format": 1, "filters": [
        {"id": "early", "action": "change", "target": "later"},
        {"id": "later", "action": "create", "name": "Later"}]}
    res = compile_roster(stock, roster)
    ok(not res["ok"], "targeting an id defined later is refused")

    ten = {"format": 1, "filters": [
        {"id": "u%d" % i, "action": "create", "name": "User %02d" % i}
        for i in range(10)]}
    res = compile_roster(stock, ten)
    items = {x["item"]: x for x in res["budget"]["items"]}
    ok(items["blob_b_tail"]["status"] == "ok", "10-filter roster fits the blob-B tail")
    ok(items["blob_b_tail"]["used"] == 9620,
       "10 base clones use 9620 bytes of blob-B tail (no handler stubs)")
    ok(items["language_gap"]["status"] in ("warn", "over"),
       "10 new names exceed the 74-byte language gap")
    ok(items["gradation_groups"]["status"] == "blocked",
       "per-filter Gradation is reported blocked")
    ok(res["summary"]["new_handlers"] == 0,
       "10 base clones need no handler clone")
    ok(items["dispatch_range_patch"]["used"] == 0,
       "base clones on variant-III keys need no dispatch range patch")
    ok(items["chain_slots"]["used"] == 0, "10 base clones need no chain slot")
    ok(len(res["keys"]["unused_left"]) == 7, "10 creates leave 7 of the 17 unused variants")

    if os.path.exists(DEFAULT_ATLAS):
        real = StockModel(load_json(DEFAULT_ATLAS))
        doc = stock_document(real)
        res = compile_roster(real, {"format": 1, "filters": doc["filters"]})
        ok(res["ok"], "real atlas: stock roster round-trips")
        ok(real.summary()["menu_entries"] == 32 and real.summary()["key_candidates"] == 48,
           "real atlas: 32 menu entries and 48 key candidates")
        ten = {"format": 1, "filters": [
            {"id": "u%d" % i, "action": "create", "name": "User %02d" % i}
            for i in range(10)]}
        res = compile_roster(real, ten)
        ok(res["ok"], "real atlas: a 10-filter create roster resolves")
        ok(len(res["keys"]["unused_left"]) == 7, "real atlas: 10 creates leave 7 unused variants")

    failed = [m for good, m in checks if not good]
    print("selftest: %d checks, %d failed" % (len(checks), len(failed)))
    for m in failed:
        print("  FAIL: " + m)
    return 0 if not failed else 1


# ================================================================ CLI

def _text_diagnostics(diags):
    errors = [d for d in diags if d["severity"] == "error"]
    warnings = [d for d in diags if d["severity"] == "warning"]
    for d in errors + warnings:
        print("%-7s [%s] %s" % (d["severity"].upper(), d["code"], d["message"]))
    print("%d error(s), %d warning(s)" % (len(errors), len(warnings)))


def _text_budget(budget):
    print("budget:")
    for item in budget["items"]:
        cap = item["capacity"]
        cap_text = str(cap) if isinstance(cap, int) else "unmeasured"
        print("  %-22s %8s / %-8s %-9s %s" %
              (item["item"], item["used"], cap_text, item["status"], item["note"]))
    if budget["over"]:
        print("  over: " + ", ".join(budget["over"]))
    if budget["blocked"]:
        print("  blocked: " + ", ".join(budget["blocked"]))


def cmd_stock(a):
    stock = StockModel(load_atlas(a.atlas, a.firmware))
    doc = stock_document(stock)
    if a.json:
        write_json(a.json, doc)
        print("wrote %s" % a.json)
    s = doc["summary"]
    print("stock ART roster: %d menu entries (%d filters + %d reserved), "
          "%d key candidates, %d unused variants, %d hidden keys" %
          (s["menu_entries"], s["art_menu_entries"], s["reserved_rows"],
           s["key_candidates"], s["unused_variants"], s["hidden_keys"]))
    print("firmware sha256: %s" % (doc["firmware"].get("sha256") or "unknown"))


def cmd_check(a):
    roster = load_json(a.roster)
    if a.schema_only:
        diags = validate_roster(roster)
        budget = None
    else:
        stock = StockModel(load_atlas(a.atlas, a.firmware))
        res = compile_roster(stock, roster)
        diags = res["diagnostics"]
        budget = res.get("budget")
    if a.json:
        write_json(a.json, {"format": FORMAT, "kind": "art-roster-check",
                            "diagnostics": diags,
                            "budget": ({"over": budget["over"],
                                        "blocked": budget["blocked"],
                                        "unproven": budget["unproven"]}
                                       if budget else None)})
        print("wrote %s" % a.json)
    _text_diagnostics(diags)
    if budget:
        print("budget: %d over, %d blocked, %d unproven" %
              (len(budget["over"]), len(budget["blocked"]), len(budget["unproven"])))
    return 0 if not any(d["severity"] == "error" for d in diags) else 1


def cmd_plan(a):
    stock = StockModel(load_atlas(a.atlas, a.firmware))
    roster = load_json(a.roster)
    res = compile_roster(stock, roster)
    if not res.get("summary"):
        _text_diagnostics(res["diagnostics"])
        return 1
    if not res["ok"] and not a.allow_errors:
        _text_diagnostics(res["diagnostics"])
        print("no plan written; fix the errors or pass --allow-errors", file=sys.stderr)
        return 1
    doc = plan_document(stock, roster, a.roster, res)
    if a.json:
        write_json(a.json, doc)
        print("wrote %s" % a.json)
    s = res["summary"]
    print("plan: %d roster filters -> %d menu rows (%d created, %d removed, "
          "%d changed, %d replaced%s)" %
          (s["filters"], s["menu_rows"], s["created"], s["removed"],
           s["changed"], s["replaced"], ", reordered" if s["reordered"] else ""))
    print("keys: %d allocated, %d unused variants left, %d tombstoned" %
          (len(res["keys"]["allocated"]), len(res["keys"]["unused_left"]),
           len(res["keys"]["tombstoned"])))
    _text_budget(res["budget"])
    _text_diagnostics(res["diagnostics"])
    if a.strict_budget and (res["budget"]["over"] or res["budget"]["blocked"]):
        return 1
    return 0 if res["ok"] else 1


def main(argv):
    p = argparse.ArgumentParser(
        description="ART roster compiler skeleton (E-M1 Mark III 1.6). "
                    "Read-only: emits a PLAN, never patches firmware.")
    p.add_argument("--selftest", action="store_true",
                   help="run the built-in tests (no firmware needed)")
    sub = p.add_subparsers(dest="command")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--atlas", help="art_atlas JSON (default: work/art_atlas.json)")
    common.add_argument("--firmware", help="stock firmware to build the atlas from if needed")

    sp = sub.add_parser("stock", parents=[common], help="emit the stock roster")
    sp.add_argument("--json", metavar="OUT")

    cp = sub.add_parser("check", parents=[common], help="validate a roster")
    cp.add_argument("roster")
    cp.add_argument("--schema-only", action="store_true")
    cp.add_argument("--json", metavar="OUT")

    pp = sub.add_parser("plan", parents=[common], help="emit the build PLAN")
    pp.add_argument("roster")
    pp.add_argument("--json", metavar="OUT")
    pp.add_argument("--strict-budget", action="store_true",
                    help="exit 1 when a budget item is over or blocked")
    pp.add_argument("--allow-errors", action="store_true",
                    help="still write the plan when validation found errors")

    a = p.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.command:
        p.print_help()
        return 2
    try:
        return {"stock": cmd_stock, "check": cmd_check, "plan": cmd_plan}[a.command](a)
    except RosterError as e:
        sys.stderr.write("art_roster: %s\n" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
