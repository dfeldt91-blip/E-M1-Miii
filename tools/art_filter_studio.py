#!/usr/bin/env python3
"""Art Filter Studio - browse, preview and edit the built-in Art Filters.

A front-end for tools/patch_art_styles.py: list every filter, inspect its stock
tables, preview tone curves, apply presets, then build a checksum-valid
firmware. Data-only: no code is patched.

  python3 tools/art_filter_studio.py list
  python3 tools/art_filter_studio.py show pop_art_1
  python3 tools/art_filter_studio.py presets
  python3 tools/art_filter_studio.py set vintage_3 --preset faded
  python3 tools/art_filter_studio.py edits
  python3 tools/art_filter_studio.py build build/E1399999_ArtStudio.BIN
  python3 tools/art_filter_studio.py verify build/E1399999_ArtStudio.BIN
  python3 tools/art_filter_studio.py edit        # interactive session

The firmware defaults to the official 1.6 file cached by the mod builder:
~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN   (override with --firmware)

Edits are kept in art_studio.json (override with --config). Colour-parameter
meaning is unproven, so treat A/B/matrix/register edits as experiments.
Nothing here has been camera-tested.
"""
import argparse
import collections
import difflib
import hashlib
import json
import os
import shlex
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import art_filter_dump as afd  # noqa: E402
import art_filter_effects as afe  # noqa: E402
import olyfw  # noqa: E402
import patch_art_styles as pas  # noqa: E402

STOCK_FIRMWARE = os.path.expanduser(
    "~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN")
DEFAULT_CONFIG = "art_studio.json"
DEFAULT_OUT = os.path.join("build", "E1399999_ArtStudio.BIN")

# Curve presets: in:out points, out 0..255 (patch_art_styles rescales to 0..1023).
PRESETS = collections.OrderedDict([
    ("identity", ("0:0 255:255", "linear - no change")),
    ("soft", ("0:0 32:26 64:54 128:128 192:202 224:230 255:255",
              "gentle S-curve, soft toe and shoulder")),
    ("contrast", ("0:0 48:30 96:74 128:128 160:182 208:226 255:255",
                  "moderate S-curve")),
    ("hard", ("0:0 64:32 128:128 192:224 255:255", "strong S-curve")),
    ("faded", ("0:24 32:40 64:64 128:118 192:174 224:206 255:232",
               "lifted blacks, rolled highlights")),
    ("matte", ("0:14 32:28 64:52 128:112 192:180 224:212 255:236",
               "flat shadows, soft highlights")),
    ("punch", ("0:0 32:12 64:40 128:132 192:220 224:244 255:255",
               "crisp mid contrast")),
    ("high_key", ("0:36 64:92 128:158 192:214 255:255", "bright and airy")),
    ("low_key", ("0:0 48:14 96:48 144:104 192:164 224:204 255:236",
                 "dark and moody")),
    ("film", ("0:6 48:34 96:82 144:134 192:186 224:222 255:248",
              "classic negative: soft shoulder, deep toe")),
    ("portra", ("0:18 48:46 96:86 144:132 192:180 224:214 255:240",
                "warm, soft portrait curve")),
    ("tri_x", ("0:0 48:22 96:58 144:106 192:168 224:216 255:244",
               "contrasty monochrome curve")),
    ("velvia", ("0:0 48:18 96:54 144:110 192:184 224:228 255:255",
                "steep slide-film curve")),
])

TABLE_FNS = {
    "curve": pas.curve_table,
    "colour_a": lambda k: pas.a_tables(k)[0],
    "colour_b": lambda k: pas.a_tables(k)[1],
    "matrix": pas.matrix_table,
    "register_words": pas.register_record,
}
FIELD_LABEL = {
    "curve": "tone curve",
    "colour_a": "colour A",
    "colour_b": "colour B",
    "matrix": "colour matrix",
    "register_words": "register words",
}
_GROUPS = {}


# ---------------------------------------------------------------- firmware

def load_blocks(path):
    if not os.path.exists(path):
        sys.exit("firmware not found: %s\n"
                 "  pass --firmware FILE (the mod builder caches the official "
                 "1.6 download in ~/.em1iii-mod-builder)" % path)
    return olyfw.unpack_blocks(olyfw.read(path))


def version_of(blocks):
    return struct.unpack_from("<H", blocks[0]["head"], 16)[0]


def build_firmware(firmware, cfg, out, version=None):
    fw = olyfw.read(firmware)
    blocks = olyfw.unpack_blocks(fw)
    if not all(b["stored"] == b["calc"] for b in blocks):
        sys.exit("input firmware has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    print("applying %d filter edit(s):" % len(cfg))
    patched = pas.patch_main(plains[0], cfg)
    effects = getattr(cfg, "effects", {})
    if any(not on for on in effects.values()):
        print("applying effect toggles:")
        for eid, on in effects.items():
            if not on:
                print("  disabled  %s" % afe.EFFECTS[eid]["label"])
        patched = afe.apply_effects(patched, effects)
    plains[0] = patched
    data = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and version is not None:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tail, 16, version)
        data += olyfw.build_block(bytes(head), plains[i], bytes(tail))
    if len(data) != len(fw):
        sys.exit("build changed the firmware size")
    with open(out, "wb") as fh:
        fh.write(data)
    with open(out, "rb") as fh:
        again = olyfw.unpack_blocks(fh.read())
    if not all(b["stored"] == b["calc"] for b in again):
        sys.exit("output checksum check failed")
    return hashlib.sha256(data).hexdigest(), version_of(again)


# ---------------------------------------------------------------- filters

def resolve_filter(name):
    norm = str(name).strip().lower().replace("&", "and")
    norm = norm.replace(" ", "_").replace("-", "_")
    key = pas.NAMES.get(norm)
    if key is None:
        near = difflib.get_close_matches(norm, list(pas.NAMES), n=5)
        hint = ("  did you mean: " + ", ".join(near)) if near else ""
        sys.exit("unknown filter %r%s" % (name, ("\n" + hint) if hint else ""))
    return key


def sort_key(k):
    return (k[0], k[1])


def key_name(k):
    """Canonical config name for a (code, variant) key (JSON has no tuple keys)."""
    code, v = k
    name, nv = next((n, nv) for c, n, nv in afd.FILTERS if c == code)
    base = name.lower().replace("&", "and").replace(" ", "_").replace("-", "_")
    return "%s_%s" % (base, afd.ROMAN[v].lower()) if nv > 1 else base


def table_users(field, k):
    if field not in _GROUPS:
        _GROUPS[field] = pas.groups(TABLE_FNS[field])
    addr = TABLE_FNS[field](k)
    if addr is None:
        return []
    return [u for u in _GROUPS[field].get(addr, []) if u != k]


def shared_suffix(field, k):
    users = table_users(field, k)
    if not users:
        return ""
    names = ", ".join(pas.title(u) for u in users[:6])
    if len(users) > 6:
        names += ", ... (%d more)" % (len(users) - 6)
    return "  shared with " + names


def read_field(main, k, field):
    if field == "curve":
        addr = pas.curve_table(k)
        return pas.curve_values(main, addr) if addr is not None else None
    if field in ("colour_a", "colour_b"):
        addr = pas.a_tables(k)[0 if field == "colour_a" else 1]
        return pas.a_values(main, addr)
    if field == "matrix":
        addr = pas.matrix_table(k)
        return pas.matrix_values(main, addr) if addr is not None else None
    if field == "register_words":
        rec = pas.register_record(k)
        return pas.register_words(main, rec) if rec is not None else None
    return None


# ---------------------------------------------------------------- config

class StudioConfig(dict):
    """Filter edits (tuple keys) plus the effect on/off map (True = stock)."""

    def __init__(self, filters=None, effects=None):
        super().__init__(filters or {})
        self.effects = dict(effects or {})


def load_config(path):
    if not path or not os.path.exists(path):
        return StudioConfig()
    with open(path) as fh:
        raw = json.load(fh)
    if not raw:
        return StudioConfig()
    effects = {}
    if isinstance(raw.get("filters"), dict):
        effects = raw.get("effects") or {}
        raw = raw["filters"]
    return StudioConfig(pas.normalise_config(raw) if raw else {}, effects)


def save_config(path, cfg):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    named = {key_name(k): cfg[k] for k in sorted(cfg, key=sort_key)}
    effects = {eid: on for eid, on in getattr(cfg, "effects", {}).items() if not on}
    payload = {"filters": named, "effects": effects} if effects else named
    with open(path, "w") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")


def set_field(cfg, k, field, value):
    if field == "curve" and pas.curve_table(k) is None:
        sys.exit("%s has a conditional tone curve; not editable" % pas.title(k))
    if field in ("colour_a", "colour_b") and afd.A.get(k) == "zero":
        sys.exit("%s clears its colour parameters in code; editing them has no effect"
                 % pas.title(k))
    if field == "matrix" and pas.matrix_table(k) is None:
        sys.exit("%s has no own colour matrix" % pas.title(k))
    if field == "register_words" and pas.register_record(k) is None:
        sys.exit("%s has no register record" % pas.title(k))
    cfg.setdefault(k, {})[field] = value
    print("  %s: %s set" % (pas.title(k), FIELD_LABEL[field]))
    users = table_users(field, k)
    if users:
        names = ", ".join(pas.title(u) for u in users[:8])
        if len(users) > 8:
            names += ", ... (%d more)" % (len(users) - 8)
        print("  note: this table is shared; it also changes " + names)


def int_tokens(tokens, n, name):
    if len(tokens) != n:
        sys.exit("%s needs %d integers" % (name, n))
    try:
        vals = [int(t, 0) for t in tokens]
    except ValueError:
        sys.exit("%s values must be integers" % name)
    return vals


# ---------------------------------------------------------------- display

def fmt_ints(vals):
    return "[" + ", ".join(str(v) for v in vals) + "]"


def curve_summary(vals):
    ordered = sorted(vals)
    p5 = ordered[int(0.05 * 255)]
    p95 = ordered[int(0.95 * 255)]
    return ("black %d  mid %d  white %d  contrast %d  mean %.0f"
            % (vals[0], vals[128], vals[255], p95 - p5, sum(vals) / len(vals)))


def plot_curves(series, width=61, height=17):
    """series: [(label, char, 256 values 0..1023), ...]."""
    grid = [[" "] * width for _ in range(height)]
    for _, ch, vals in series:
        for col in range(width):
            x = int(round(col * 255.0 / (width - 1)))
            row = height - 1 - int(round(vals[x] * (height - 1) / 1023.0))
            cell = grid[row][col]
            grid[row][col] = ch if cell in (" ", ch) else "#"
    lines = []
    for r in range(height):
        y = int(round((height - 1 - r) * 1023.0 / (height - 1)))
        lines.append("%4d |%s" % (y, "".join(grid[r])))
    lines.append("     +" + "-" * width)
    lines.append("      0" + " " * (width - 4) + "255")
    lines.append("      " + "   ".join("%s = %s" % (ch, label) for label, ch, _ in series))
    return "\n".join(lines)


def print_presets():
    print("curve presets (in:out points, out 0..255, rescaled to 0..1023):")
    for name, (points, desc) in PRESETS.items():
        print("  %-10s %-52s %s" % (name, points, desc))


def list_filters(blocks):
    main = blocks[0]["plain"]
    print("firmware  %s  (version %#06x)" % ("official 1.6 main block", version_of(blocks)))
    print("%-25s %-11s %-12s %-19s %-9s %s"
          % ("filter", "key", "curve", "colour A/B", "matrix", "reg"))
    for k in pas.all_keys():
        c = pas.curve_table(k)
        a1, a2 = pas.a_tables(k)
        mx = pas.matrix_table(k)
        reg = pas.register_record(k)
        curve = ("%#x%s" % (c, "*" if table_users("curve", k) else "")) if c else "cond"
        colour = "%#x/%#x" % (a1, a2)
        print("%-25s %-11s %-12s %-19s %-9s %s"
              % (pas.title(k), pas.key_str(k), curve, colour,
                 ("%#x" % mx) if mx else "-", "yes" if reg else "-"))
    print("\ncurve* = table shared with another variant (show FILTER lists all users)")
    print("cond  = conditional curve handled in code, not editable")


def show_filter(main, cfg, k):
    spec = cfg.get(k, {})
    print()
    print("%s  -  %s" % (pas.title(k), pas.key_str(k)))

    print("tone curve")
    addr = pas.curve_table(k)
    if addr is None:
        print("  conditional in code - the style editor cannot edit it")
    else:
        stock = pas.curve_values(main, addr)
        series = [("stock", "o", stock)]
        edited = spec.get("curve")
        if edited:
            series.append(("edit", "+", edited))
        print("  table %#x%s" % (addr, shared_suffix("curve", k)))
        print("\n".join("  " + line for line in plot_curves(series).splitlines()))
        print("  stock   " + curve_summary(stock))
        if edited:
            print("  edited  " + curve_summary(edited))

    print("colour parameters (visual meaning unproven)")
    if afd.A.get(k) == "zero":
        print("  cleared in code by Dramatic Tone - no table is loaded")
    else:
        a1, a2 = pas.a_tables(k)
        for label, addr, field in (("A", a1, "colour_a"), ("B", a2, "colour_b")):
            print("  %s %#x  %s%s" % (label, addr, fmt_ints(pas.a_values(main, addr)),
                                      shared_suffix(field, k)))
            if spec.get(field):
                print("       edit %s" % fmt_ints(spec[field]))
        if afd.A.get(k) is None:
            print("  (default table: shared by many filters and normal picture modes)")

    maddr = pas.matrix_table(k)
    if maddr is not None:
        print("colour matrix (256 = 1.0)")
        print("  %#x  %s%s" % (maddr, fmt_ints(pas.matrix_values(main, maddr)),
                               shared_suffix("matrix", k)))
        if spec.get("matrix"):
            print("       edit %s" % fmt_ints(spec["matrix"]))

    rec = pas.register_record(k)
    if rec is not None:
        print("register record (experimental, visual meaning unproven)")
        print("  %#x  %s%s" % (rec, " ".join("%06x" % w for w in pas.register_words(main, rec)),
                               shared_suffix("register_words", k)))
        if spec.get("register_words"):
            print("       edit %s" % " ".join("%06x" % w for w in spec["register_words"]))

    fields = [f for f in ("curve", "colour_a", "colour_b", "matrix", "register_words")
              if f in spec]
    if fields:
        print("edits: %s" % ", ".join(FIELD_LABEL[f] for f in fields))
    print()


def print_edits(cfg, path):
    disabled = [eid for eid, on in getattr(cfg, "effects", {}).items() if not on]
    if not cfg and not disabled:
        print("no edits in %s" % path)
        return
    print("edits in %s:" % path)
    for k in sorted(cfg, key=sort_key):
        bits = []
        for field, val in cfg[k].items():
            if field == "curve":
                bits.append("curve[%s]" % curve_summary(val))
            elif field in ("colour_a", "colour_b", "matrix"):
                bits.append("%s=%s" % (field, fmt_ints(val)))
            elif field == "register_words":
                bits.append("register_words=%s" % " ".join("%06x" % w for w in val))
        print("  %-24s %s" % (pas.title(k), "  ".join(bits)))
    if disabled:
        print("  effects off: %s" % ", ".join(disabled))


def print_effects(cfg):
    effects = getattr(cfg, "effects", {})
    print("%-24s %-4s %-24s %s" % ("effect", "state", "affects", "what it does"))
    for eid, meta in afe.EFFECTS.items():
        state = "off" if effects.get(eid) is False else "on"
        print("%-24s %-4s %-24s %s" % (eid, state, meta["targets"], meta["label"]))
    print("on = stock effect, off = its processing modules are disabled")
    for label, why in afe.NOT_DECODED:
        print("not decoded: %-18s %s" % (label, why))


def set_effect(cfg, eid, enabled):
    if eid not in afe.EFFECTS:
        raise SystemExit("unknown effect %r (run 'effects' for the list)" % eid)
    cfg.effects[eid] = enabled
    print("  %s: %s" % (afe.EFFECTS[eid]["label"], "on" if enabled else "off"))


# ---------------------------------------------------------------- commands

def cmd_list(args):
    list_filters(load_blocks(args.firmware))


def cmd_show(args):
    blocks = load_blocks(args.firmware)
    show_filter(blocks[0]["plain"], load_config(args.config), resolve_filter(args.filter))


def cmd_presets(args):
    print_presets()


def cmd_set(args):
    k = resolve_filter(args.filter)
    cfg = load_config(args.config)
    fields = []
    if args.preset is not None:
        fields.append(("curve", pas.parse_curve(PRESETS[args.preset][0])))
    if args.curve is not None:
        fields.append(("curve", pas.parse_curve(args.curve)))
    if args.colour_a:
        fields.append(("colour_a", pas.parse_ints(args.colour_a, 6, "colour_a")))
    if args.colour_b:
        fields.append(("colour_b", pas.parse_ints(args.colour_b, 6, "colour_b")))
    if args.matrix:
        fields.append(("matrix", pas.parse_ints(args.matrix, 9, "matrix")))
    if args.register_words:
        fields.append(("register_words", pas.parse_words(args.register_words)))
    if not fields:
        sys.exit("set: nothing to change (use --preset, --curve, --a, --b, "
                 "--matrix or --register)")
    for field, value in fields:
        set_field(cfg, k, field, value)
    save_config(args.config, cfg)
    print("saved %s" % args.config)


def cmd_reset(args):
    k = resolve_filter(args.filter)
    cfg = load_config(args.config)
    if cfg.pop(k, None) is None:
        print("%s had no edits" % pas.title(k))
        return
    save_config(args.config, cfg)
    print("cleared edits for %s" % pas.title(k))


def cmd_edits(args):
    print_edits(load_config(args.config), args.config)


def cmd_effects(args):
    print_effects(load_config(args.config))


def cmd_effect(args):
    cfg = load_config(args.config)
    set_effect(cfg, args.effect, args.state == "on")
    save_config(args.config, cfg)
    print("saved %s" % args.config)


def cmd_build(args):
    cfg = load_config(args.config)
    if not cfg and not getattr(cfg, "effects", None):
        sys.exit("no edits in %s (use set ... first)" % args.config)
    version = int(args.version, 0) if args.version else None
    out = args.out or DEFAULT_OUT
    parent = os.path.dirname(os.path.abspath(out))
    os.makedirs(parent, exist_ok=True)
    sha, ver = build_firmware(args.firmware, cfg, out, version)
    print("wrote %s" % out)
    print("  sha256  %s" % sha)
    print("  version %#06x" % ver)
    print("  unofficial firmware - flash at your own risk; "
          "nothing here has been camera-tested")


def cmd_verify(args):
    cfg = load_config(args.config)
    if not cfg and not getattr(cfg, "effects", None):
        sys.exit("no edits in %s" % args.config)
    blocks = load_blocks(args.bin)
    main = blocks[0]["plain"]
    bad = 0
    for k in sorted(cfg, key=sort_key):
        for field, expected in cfg[k].items():
            got = read_field(main, k, field)
            ok = got == expected
            print("%s  %-22s %s" % ("OK  " if ok else "FAIL", pas.title(k),
                                   FIELD_LABEL[field]))
            if not ok:
                bad += 1
    disabled = [eid for eid, on in getattr(cfg, "effects", {}).items() if not on]
    if disabled:
        failures = afe.verify_effects(main, getattr(cfg, "effects", {}))
        for label, detail in failures:
            print("FAIL  %-22s %s" % (label, detail))
        bad += len(failures)
        if not failures:
            print("OK    effects (%d disabled)" % len(disabled))
    if bad:
        sys.exit("%d check(s) failed" % bad)
    print("all edits present in %s" % args.bin)


def cmd_gui(args):
    import tkinter
    if tkinter.TkVersion < 8.6:
        print("Tk %s cannot draw on this macOS; opening the web GUI instead."
              % tkinter.TkVersion)
        import art_filter_studio_web
        art_filter_studio_web.launch(args.firmware, args.config)
        return
    import art_filter_studio_gui
    art_filter_studio_gui.launch(args.firmware, args.config)


def cmd_web(args):
    import art_filter_studio_web
    art_filter_studio_web.launch(args.firmware, args.config, port=args.port)


HELP = """commands:
  list                  show every art filter and its tables
  use NAME              select a filter (e.g. use pop_art_1)
  show                  detail + curve plot for the selected filter
  presets               list curve presets
  preset [NAME]         apply a preset curve (no name: list them)
  curve IN:OUT ...      set a curve from points (out 0..255)
  a|b|matrix|register   set raw values, e.g. "a 53 76 100 56 -1 48"
  reset                 clear the selected filter's edits
  edits                 list all pending edits
  effects               list effect toggles
  effect ID on|off      enable/disable an effect module
  save [FILE]           save edits (default: --config path)
  load FILE             load edits from a file
  build [OUT]           build a firmware with the edits
  verify OUT            check that OUT contains the edits
  firmware              show firmware path and version
  help                  this text
  quit                  leave"""


class Session:
    def __init__(self, args):
        self.args = args
        self.blocks = load_blocks(args.firmware)
        self.main = self.blocks[0]["plain"]
        self.cfg = load_config(args.config)
        self.current = None

    def save(self):
        save_config(self.args.config, self.cfg)

    def need_current(self):
        if self.current is None:
            raise SystemExit("no filter selected - use 'use NAME'")
        return self.current

    def run(self):
        print("Art Filter Studio  -  firmware version %#06x" % version_of(self.blocks))
        print("firmware %s" % self.args.firmware)
        print("edits    %s" % self.args.config)
        print("type 'help' for commands")
        while True:
            try:
                line = input("art-studio> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            try:
                words = shlex.split(line)
            except ValueError as exc:
                print("error:", exc)
                continue
            cmd, rest = words[0].lower(), words[1:]
            if cmd in ("quit", "exit", "q"):
                break
            try:
                self.dispatch(cmd, rest)
            except SystemExit as exc:
                if exc.code:
                    print("error:", exc.code)
            except (ValueError, IndexError) as exc:
                print("error:", exc)
        print("bye")

    def dispatch(self, cmd, rest):
        if cmd in ("help", "?"):
            print(HELP)
        elif cmd == "list":
            list_filters(self.blocks)
        elif cmd == "use":
            self.current = resolve_filter(rest[0])
            print("using %s" % pas.title(self.current))
        elif cmd == "show":
            show_filter(self.main, self.cfg, self.need_current())
        elif cmd == "presets":
            print_presets()
        elif cmd == "preset":
            k = self.need_current()
            if not rest:
                print_presets()
                return
            if rest[0] not in PRESETS:
                raise SystemExit("unknown preset %r" % rest[0])
            set_field(self.cfg, k, "curve", pas.parse_curve(PRESETS[rest[0]][0]))
            self.save()
        elif cmd == "curve":
            k = self.need_current()
            set_field(self.cfg, k, "curve", pas.parse_curve(" ".join(rest)))
            self.save()
        elif cmd in ("a", "b", "matrix", "register"):
            k = self.need_current()
            field, n = {"a": ("colour_a", 6), "b": ("colour_b", 6),
                        "matrix": ("matrix", 9), "register": ("register_words", 16)}[cmd]
            vals = int_tokens(rest, n, field)
            if field == "register_words":
                vals = pas.parse_words(vals)
            else:
                vals = pas.parse_ints(vals, n, field)
            set_field(self.cfg, k, field, vals)
            self.save()
        elif cmd == "reset":
            k = self.need_current()
            self.cfg.pop(k, None)
            self.save()
            print("cleared edits for %s" % pas.title(k))
        elif cmd == "edits":
            print_edits(self.cfg, self.args.config)
        elif cmd == "effects":
            print_effects(self.cfg)
        elif cmd == "effect":
            set_effect(self.cfg, rest[0], rest[1] == "on")
            self.save()
        elif cmd == "save":
            path = rest[0] if rest else self.args.config
            save_config(path, self.cfg)
            print("saved %s" % path)
        elif cmd == "load":
            path = rest[0] if rest else self.args.config
            self.cfg = load_config(path)
            print("loaded %s (%d filter edit(s))" % (path, len(self.cfg)))
        elif cmd == "build":
            if not self.cfg:
                raise SystemExit("no edits yet")
            out = rest[0] if rest else DEFAULT_OUT
            parent = os.path.dirname(os.path.abspath(out))
            os.makedirs(parent, exist_ok=True)
            sha, ver = build_firmware(self.args.firmware, self.cfg, out, None)
            print("wrote %s\n  sha256  %s\n  version %#06x" % (out, sha, ver))
        elif cmd == "verify":
            if not rest:
                raise SystemExit("verify needs an output file")
            self.verify(rest[0])
        elif cmd == "firmware":
            print("%s (version %#06x)" % (self.args.firmware, version_of(self.blocks)))
        else:
            print("unknown command %r - type 'help'" % cmd)

    def verify(self, path):
        blocks = load_blocks(path)
        main = blocks[0]["plain"]
        bad = 0
        for k in sorted(self.cfg, key=sort_key):
            for field, expected in self.cfg[k].items():
                if read_field(main, k, field) != expected:
                    bad += 1
                    print("FAIL  %s %s" % (pas.title(k), FIELD_LABEL[field]))
        if bad:
            raise SystemExit("%d check(s) failed" % bad)
        print("all edits present in %s" % path)


# ---------------------------------------------------------------- CLI

def make_parser():
    p = argparse.ArgumentParser(
        prog="art_filter_studio.py",
        description="Browse, preview and edit the built-in Art Filters, "
                    "then build a firmware (data-only).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:\n"
               "  %(prog)s show pop_art_1\n"
               "  %(prog)s set vintage_3 --preset faded\n"
               "  %(prog)s build build/E1399999_ArtStudio.BIN\n"
               "  %(prog)s verify build/E1399999_ArtStudio.BIN\n"
               "  %(prog)s edit\n")
    p.add_argument("--firmware", default=STOCK_FIRMWARE,
                   help="official 1.6 firmware file (default: mod builder cache)")
    p.add_argument("--config", default=DEFAULT_CONFIG,
                   help="style config JSON (default: %(default)s)")
    sub = p.add_subparsers(dest="cmd")

    sub.add_parser("list", help="show every art filter and its tables")
    sp = sub.add_parser("show", help="detail + curve plot for one filter")
    sp.add_argument("filter")
    sub.add_parser("presets", help="list curve presets")
    sp = sub.add_parser("set", help="edit one filter")
    sp.add_argument("filter")
    sp.add_argument("--preset", choices=list(PRESETS))
    sp.add_argument("--curve", help="in:out points, out 0..255")
    sp.add_argument("--a", dest="colour_a", nargs=6, type=int, metavar="V")
    sp.add_argument("--b", dest="colour_b", nargs=6, type=int, metavar="V")
    sp.add_argument("--matrix", nargs=9, type=int, metavar="V")
    sp.add_argument("--register", dest="register_words", nargs=16, type=int, metavar="V")
    sp = sub.add_parser("reset", help="clear one filter's edits")
    sp.add_argument("filter")
    sub.add_parser("edits", help="list pending edits")
    sub.add_parser("effects", help="list effect toggles")
    sp = sub.add_parser("effect", help="turn an effect module on or off")
    sp.add_argument("effect", choices=list(afe.EFFECTS))
    sp.add_argument("state", choices=["on", "off"])
    sp = sub.add_parser("build", help="build a firmware with the edits")
    sp.add_argument("out", nargs="?", default=DEFAULT_OUT)
    sp.add_argument("--version", help="override the firmware version, e.g. 0x1622")
    sp = sub.add_parser("verify", help="check that a built firmware contains the edits")
    sp.add_argument("bin")
    sub.add_parser("edit", help="interactive session")
    sub.add_parser("gui", help="graphical editor (web GUI when Tk is too old)")
    sp = sub.add_parser("web", help="web GUI in your browser")
    sp.add_argument("--port", type=int, default=8765)
    return p


def main(argv):
    p = make_parser()
    args = p.parse_args(argv)
    if not args.cmd:
        p.print_help()
        return 0
    return {
        "list": cmd_list,
        "show": cmd_show,
        "presets": cmd_presets,
        "set": cmd_set,
        "reset": cmd_reset,
        "edits": cmd_edits,
        "effects": cmd_effects,
        "effect": cmd_effect,
        "build": cmd_build,
        "verify": cmd_verify,
        "edit": lambda a: (Session(a).run(), 0)[1],
        "gui": cmd_gui,
        "web": cmd_web,
    }[args.cmd](args) or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
