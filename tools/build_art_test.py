#!/usr/bin/env python3
"""Build the ART Gradation test firmware from the official 1.6 file (E-M1 Mark III).

  python3 tools/build_art_test.py --out FILE [--version 0x1790] [--mods art_gradation]
                                  [--scp|--no-scp] [--extra TOOL]... [--lab] [--no-stock-check]
                                  [--stock FILE]

Pipeline: stock 1.6 (sha256 checked) -> the mods named in --mods, applied by tools/modcore.py ->
tools/patch_art_gradation_scp.py (SCP tone cell 0x69 + its direct-function record) -> every --extra
tool in order (each is run as `TOOL IN OUT` on the result) -> version + block checksums rebuilt ->
the output is verified (size, every block checksum, model id, version, every mod edit, the SCP
stub/list) and its sha256 printed.

--lab also writes the pack for the OM-Emu lab (`<out>.lab.json`: the art_gradation edits without
their generator plus the SCP edits as a second mod), runs the ART SCP verification sequence of
docs/ART_GRADATION_SCP_PATCH.md section 7 in ~/om-emu, checks its expected values, and prints the
text harness (tools/art_ui_text.mjs) output. Nothing is flashed.

Extras are resolved as a path (if it exists) or else a tool name under tools/ (with or without .py),
e.g. --extra patch_art_gradation_per_filter.py. MN10300_BIN is passed through, defaulted to
~/toolchains/mn10300-elf/bin when that directory exists.
"""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import olyfw        # noqa: E402
import modcore      # noqa: E402

VERSION_DEFAULT = 0x1790
PACK_PATH = os.path.join(ROOT, "builder", "mods.json")
STOCK_PATH = os.path.join(os.path.expanduser("~"), ".em1iii-mod-builder", modcore.STOCK_NAME)
OM_EMU = os.environ.get("OM_EMU", os.path.join(os.path.expanduser("~"), "om-emu"))

# docs/ART_GRADATION_SCP_PATCH.md section 7: reach ART from the SCP, down to the tone group, open
# the patched cell, one dial step; 0x69 (and property 0x8eb9/0) must move and 0x138 must not.
LAB_TOKENS = " ".join([
    "wait:3000", "break:0x60e0751d", "ok", "right", "resume", "right", "resume", "right",
    "resume", "break:off"] + ["sub_dial:-1"] * 9 + [
    "down", "down", "ok", "setting:0x69", "setting:0x138", "call:0x6005fa9c:d0=0x8eb9,a0=0",
    "sub_dial:-1", "setting:0x69", "setting:0x138", "call:0x6005fa9c:d0=0x8eb9,a0=0"])
# The text harness has no --patch option yet: this is the stock baseline of the same navigation.
TEXT_TOKENS = ",".join(["wait:1500", "ok", "right", "right", "right"] + ["sub_dial:-1"] * 9 +
                      ["down", "down"])


class BuildError(Exception):
    pass


def check(cond, msg):
    if not cond:
        raise BuildError(msg)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def bcd(version):
    return ".".join("%x" % ((version >> s) & 0xf) for s in (12, 8, 4, 0))


# ---------------------------------------------------------------- blocks

def rebuild(fw, main=None, version=None):
    """The firmware with block 0's body MAIN (if given) and VERSION (head/tail) and every checksum
    rebuilt; other blocks keep their bodies."""
    blocks = olyfw.unpack_blocks(fw)
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        plain = main if (i == 0 and main is not None) else b["plain"]
        if i == 0 and version is not None:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tail, 16, version)
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    return bytes(out)


def runtime_images(fw):
    blocks = olyfw.unpack_blocks(fw)
    return modcore.runtime_image(blocks[0]["plain"]), blocks


# ---------------------------------------------------------------- build steps

def build_mods(stock, pack, selected, version, no_stock_check):
    if not no_stock_check:
        return modcore.build(stock, pack, selected, version, log=print)
    # modcore.build always checks the input against the official 1.6 digest first; with
    # --no-stock-check (an already-patched input) that one check is skipped. Every mod's own
    # stock_sha256 check still runs against the bytes under its edits.
    orig = modcore.verify_stock
    modcore.verify_stock = lambda data: None
    try:
        return modcore.build(stock, pack, selected, version, log=print)
    finally:
        modcore.verify_stock = orig


def verify_mods(fw, pack, selected):
    img, blocks = runtime_images(fw)
    plains = [b["plain"] for b in blocks]
    for m in pack["mods"]:
        if m["id"] not in selected:
            continue
        for blk, a, new in m["edits"]:
            buf, off = (img, a - modcore.BASE) if blk == 0 else (plains[blk], a)
            check(buf[off:off + len(new)] == new,
                  "'%s' edit at %#x is not in the built file" % (m["title"], a))


def apply_scp(fw):
    """Apply tools/patch_art_gradation_scp.py to the main block; returns (fw, runtime edits)."""
    import patch_art_gradation_scp as scp
    blocks = olyfw.unpack_blocks(fw)
    before = modcore.runtime_image(blocks[0]["plain"])
    new_main = scp.patch(blocks[0]["plain"])
    after = modcore.runtime_image(new_main)
    edits = [(0, a, n) for a, n in modcore.diff(before, after)]
    check(edits, "the SCP patch changed nothing")
    return rebuild(fw, main=new_main), edits


def verify_scp(fw):
    import patch_art_gradation_scp as scp
    img, _ = runtime_images(fw)
    off = lambda a: a - modcore.BASE  # noqa: E731
    site = img[off(scp.SITE):off(scp.SITE) + 5]
    check(site[0] == 0xdc and scp.SITE + struct.unpack_from("<i", site, 1)[0] == scp.STUB,
          "SCP slot-22 site %#x is not jmp %#x" % (scp.SITE, scp.STUB))
    check(img[off(scp.STUB):off(scp.STUB) + 2] == b"\x5c\x0c", "SCP stub %#x missing" % scp.STUB)
    kind, ptr, count = struct.unpack_from("<IIH", img, off(scp.TABLE_ENTRY))
    check((kind, ptr, count) == (0x12, scp.LIST_NEW, scp.LIST_N + 1),
          "SCP direct-function entry is not {%#x, %#x, %d}" % (0x12, scp.LIST_NEW, scp.LIST_N + 1))


def resolve_tool(tool):
    if os.path.exists(tool):
        return os.path.abspath(tool)
    for name in (tool, tool + ".py"):
        path = os.path.join(HERE, name)
        if os.path.isfile(path):
            return path
    raise BuildError("extra tool %r not found (a path, or a name under tools/)" % tool)


def run_extra(tool, fw):
    path = resolve_tool(tool)
    env = dict(os.environ)
    if "MN10300_BIN" not in env:
        gnu = os.path.join(os.path.expanduser("~"), "toolchains", "mn10300-elf", "bin")
        if os.path.isdir(gnu):
            env["MN10300_BIN"] = gnu
    with tempfile.TemporaryDirectory(prefix="art_extra_") as t:
        src, dst = os.path.join(t, "in.BIN"), os.path.join(t, "out.BIN")
        with open(src, "wb") as fh:
            fh.write(fw)
        print("  extra: %s" % os.path.basename(path))
        r = subprocess.run([sys.executable, path, src, dst], cwd=ROOT, env=env)
        check(r.returncode == 0, "%s failed (exit %d)" % (os.path.basename(path), r.returncode))
        check(os.path.exists(dst), "%s wrote no output" % os.path.basename(path))
        with open(dst, "rb") as fh:
            out = fh.read()
    check(len(out) == len(fw), "%s changed the file size" % os.path.basename(path))
    return out


def verify_output(fw, size, version):
    check(len(fw) == size, "output size %d, expected %d" % (len(fw), size))
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "output has a bad block checksum")
    check(blocks[0]["info"]["model"] == modcore.MODEL_ID, "model id changed")
    for what, buf in (("head", blocks[0]["head"]), ("tail", blocks[0]["tail"])):
        got = struct.unpack_from("<H", buf, 16)[0]
        check(got == version, "output %s version %#06x, expected %#06x" % (what, got, version))


# ---------------------------------------------------------------- lab

def make_lab_pack(path, pack_doc, scp_edits, stock):
    """The emulator pack: art_gradation (generator dropped) + the SCP edits as their own mod."""
    stock_blocks = olyfw.unpack_blocks(stock)
    stock_img = modcore.runtime_image(stock_blocks[0]["plain"])
    scp_mod = {"id": "art_gradation_scp", "title": "ART Gradation SCP cell", "requires": [],
               "stock_sha256": modcore.stock_digest(stock_img, scp_edits,
                                                   [b["plain"] for b in stock_blocks]),
               "edits": [[b, hex(a), n.hex()] for b, a, n in scp_edits]}
    agrad = json.loads(json.dumps(next(m for m in pack_doc["mods"] if m["id"] == "art_gradation")))
    agrad.pop("generator", None)
    agrad.pop("options", None)
    with open(path, "w") as fh:
        json.dump({"format": 1, "firmware": pack_doc["firmware"], "mods": [agrad, scp_mod]}, fh)


def lab_session(pack_file):
    """Run the ART SCP sequence; returns (passed, lines)."""
    cmd = ["node", os.path.join(OM_EMU, "emu", "bin", "session.mjs"), "--model", "E139",
           "--patch", pack_file + "#art_gradation,art_gradation_scp", LAB_TOKENS]
    print("lab: %s" % " ".join(cmd[:5] + ["..."]))
    r = subprocess.run(cmd, cwd=OM_EMU, capture_output=True, text=True)
    records = []
    for line in r.stdout.splitlines():
        try:
            records.append(json.loads(line))
        except ValueError:
            pass
    summary = next((x for x in reversed(records) if x.get("summary")), None)
    if r.returncode != 0 or not summary or not summary.get("ok"):
        err = [x for x in r.stderr.splitlines() if x.strip()][-5:]
        return False, ["session failed (exit %d): %s" % (r.returncode, " | ".join(err))]

    def setting(i):
        return [x["setting"]["value"] for x in records
                if x.get("token") == "setting:%#x" % i and "setting" in x]

    def called():
        return [x["d0"] for x in records
                if x.get("token", "").startswith("call:0x6005fa9c") and "d0" in x]

    oks = [x for x in records if x.get("token") == "ok" and x.get("gui")]
    got69, got138, prop = setting(0x69), setting(0x138), called()
    lines = [
        "setting:0x69   %s (expected [1, 2])" % got69,
        "setting:0x138  %s (expected [1, 1], untouched)" % got138,
        "property 0x8eb9/0 %s (expected ['0x00000000', '0x00000001'])" % prop,
        "OK opened %s (expected SS_MENU_LV/ID_ST_MENU_FUNC_DIRECT)" % (oks[-1]["gui"] if oks else None),
        "patch_audit.hooks %s (expected [])" % summary.get("patch_audit", {}).get("hooks"),
    ]
    passed = (got69 == [1, 2] and got138 == [1, 1] and prop == ["0x00000000", "0x00000001"]
              and oks and oks[-1]["gui"] == "SS_MENU_LV/ID_ST_MENU_FUNC_DIRECT"
              and summary.get("patch_audit", {}).get("hooks") == [])
    return bool(passed), lines


def text_harness():
    cmd = ["node", os.path.join(HERE, "art_ui_text.mjs"), TEXT_TOKENS]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).rstrip()


def lab(out, pack_doc, scp_edits, stock):
    pack_file = out + ".lab.json"
    make_lab_pack(pack_file, pack_doc, scp_edits, stock)
    print("lab: pack %s" % pack_file)
    passed, lines = lab_session(pack_file)
    print("lab: ART SCP check %s" % ("PASS" if passed else "FAIL"))
    for line in lines:
        print("  " + line)
    h_ok, h_out = text_harness()
    print("lab: text harness %s (stock baseline; art_ui_text.mjs has no --patch yet)" %
          ("ok" if h_ok else "FAILED"))
    print(h_out)
    return passed and h_ok


# ---------------------------------------------------------------- main

def main(argv):
    ap = argparse.ArgumentParser(description="Build the ART Gradation test firmware (nothing is flashed).")
    ap.add_argument("--out", required=True, metavar="FILE", help="output .BIN")
    ap.add_argument("--version", type=lambda s: int(s, 0), default=VERSION_DEFAULT,
                    metavar="V", help="main block version, BCD (default 0x1790)")
    ap.add_argument("--mods", default="art_gradation", metavar="ID[,ID...]",
                    help="mods from builder/mods.json (default art_gradation; 'none' for none)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--scp", dest="scp", action="store_true", default=True,
                   help="apply the ART SCP Gradation patch (default)")
    g.add_argument("--no-scp", dest="scp", action="store_false", help="skip the ART SCP patch")
    ap.add_argument("--extra", action="append", default=[], metavar="TOOL",
                    help="another patch tool to run on the result (repeatable)")
    ap.add_argument("--lab", action="store_true",
                    help="write <out>.lab.json and run the ART SCP check in OM-Emu")
    ap.add_argument("--no-stock-check", action="store_true",
                    help="the input is already patched: skip the official-1.6 sha256 check")
    ap.add_argument("--stock", default=os.environ.get("EM1III_STOCK", STOCK_PATH), metavar="FILE",
                    help="the official 1.6 file (default ~/.em1iii-mod-builder/%s)" % modcore.STOCK_NAME)
    args = ap.parse_args(argv)
    check(0 <= args.version <= 0xffff, "--version %#x is not a 16-bit value" % args.version)
    check(not (args.lab and args.no_stock_check), "--lab needs the stock firmware (not --no-stock-check)")
    check(not (args.lab and not args.scp), "--lab runs the ART SCP check: it needs --scp")
    if "MN10300_BIN" not in os.environ:
        gnu = os.path.join(os.path.expanduser("~"), "toolchains", "mn10300-elf", "bin")
        if os.path.isdir(gnu):
            os.environ["MN10300_BIN"] = gnu

    try:
        with open(args.stock, "rb") as fh:
            stock = fh.read()
    except OSError as e:
        raise BuildError("cannot read the stock firmware %s (%s); pass --stock" % (args.stock, e.strerror))
    if args.no_stock_check:
        print("stock check skipped (--no-stock-check)")
    else:
        modcore.verify_stock(stock)
        print("stock %s  sha256 %s" % (os.path.basename(args.stock), sha256(stock)))

    with open(PACK_PATH) as fh:
        pack_doc = json.load(fh)
    pack = modcore.load_pack(PACK_PATH)
    ids = {m["id"] for m in pack["mods"]}
    if args.mods.strip() == "all":
        selected = set(ids)
    else:
        selected = {x.strip() for x in args.mods.split(",") if x.strip() and x.strip() != "none"}
    missing = sorted(selected - ids)
    check(not missing, "unknown mod %s (mods.json has %s)" % (", ".join(missing), ", ".join(sorted(ids))))

    print("building %s: mods %s" % (os.path.basename(args.out), ", ".join(sorted(selected)) or "none"))
    fw = build_mods(stock, pack, selected, args.version, args.no_stock_check)
    verify_mods(fw, pack, selected)
    scp_edits = []
    if args.scp:
        print("SCP patch:")
        fw, scp_edits = apply_scp(fw)
    for tool in args.extra:
        fw = run_extra(tool, fw)

    fw = rebuild(fw, version=args.version)
    verify_output(fw, len(stock), args.version)
    if args.scp:
        verify_scp(fw)

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "wb") as fh:
        fh.write(fw)
    print("wrote %s" % args.out)
    print("  sha256  %s" % sha256(fw))
    print("  version %#06x (%s)" % (args.version, bcd(args.version)))

    if args.lab:
        check(os.path.isdir(OM_EMU), "OM-Emu not found at %s (set OM_EMU)" % OM_EMU)
        if args.extra:
            print("lab: note: --extra tools are not part of the lab pack")
        if not lab(args.out, pack_doc, scp_edits, stock):
            raise BuildError("the lab check failed")
        print("lab: PASS")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except modcore.BuildError as e:
        sys.exit("build_art_test: %s" % e)
    except BuildError as e:
        sys.exit("build_art_test: %s" % e)
