#!/usr/bin/env python3
"""Build a bracketing series of ART coefficient-window test firmwares (E-M1 Mark III 1.6).

  python3 tools/make_coefficient_tests.py STOCK.BIN OUTDIR

Base: Partial Color I, whose coefficient block is distinct, with the stock look
otherwise untouched.  Only the proven 6-byte windows at block +0x0c+0x1c*n are
changed.  Writes OUTDIR/<name>.BIN, manifest.json and README.md.  Nothing is
flashed.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
STYLES_TOOL = os.path.join(HERE, "patch_art_styles.py")
FILTER = "art_0x7a_1"       # Partial Color I


def stock_windows(stock):
    sys.path.insert(0, HERE)
    import olyfw
    import patch_art_styles as pas
    main = olyfw.unpack_blocks(open(stock, "rb").read())[0]["plain"]
    blk = pas.coeff_block(main, pas.coeff_record((0x7a, 1)))
    return pas.coeff_windows(main, blk)


def variants(stock):
    w = stock_windows(stock)
    scaled = [[max(-32768, min(32767, x * 2)) for x in g] for g in w]
    half = [[x // 2 for x in g] for g in w]
    neg = [[-x for x in g] for g in w]
    zero = [0, 0, 0]
    def edit(groups, fn):
        out = [list(g) for g in w]
        for i in groups:
            out[i] = fn(out[i])
        return out
    return [
        ("co_stock", w),
        ("co_g0_zero", [[0, 0, 0]] + w[1:]),
        ("co_g0_x2", [scaled[0]] + w[1:]),
        ("co_g0_flip", [[-x for x in w[0]]] + w[1:]),
        ("co_g0_ch0", [[1024, 0, 0]] + w[1:]),
        ("co_g11_zero", w[:11] + [[0, 0, 0]]),
        ("co_all_zero", [[0, 0, 0]] * 12),
        ("co_all_x2", scaled),
        ("co_all_half", half),
        ("co_all_neg", neg),
        ("co_first6_zero", [zero] * 6 + w[6:]),
        ("co_last6_zero", w[:6] + [zero] * 6),
        ("co_first6_x2", scaled[:6] + w[6:]),
        ("co_last6_x2", w[:6] + scaled[6:]),
        ("co_g6_8_zero", edit(range(6, 9), lambda g: [0, 0, 0])),
        ("co_g9_11_zero", edit(range(9, 12), lambda g: [0, 0, 0])),
        ("co_g6_8_x2", edit(range(6, 9), lambda g: [max(-32768, min(32767, x * 2)) for x in g])),
        ("co_g9_11_x2", edit(range(9, 12), lambda g: [max(-32768, min(32767, x * 2)) for x in g])),
        ("co_stair", [[0, -128 * i, 0] for i in range(12)]),
        ("co_stair_rev", [[0, -128 * (11 - i), 0] for i in range(12)]),
        ("co_stair_pos", [[0, 128 * i, 0] for i in range(12)]),
        ("co_stair_cross", [[0, -704 + 128 * i, 0] for i in range(12)]),
        ("co_all_c0", [[-768, 0, 0]] * 12),
        ("co_all_c2", [[0, 0, -768]] * 12),
        ("co_all_c0c1", [[-768, -768, 0]] * 12),
        ("co_all_c1c2", [[0, -768, -768]] * 12),
        ("co_all_c0c2", [[-768, 0, -768]] * 12),
        ("co_all_3", [[-768, -768, -768]] * 12),
        ("hsl_mask_soft", [[0, -384, 0]] * 12),
        ("hsl_mask_strong", [[0, -1536, 0]] * 12),
        ("hsl_hue_rotate", [[512, -768, 0]] * 12),
        ("hsl_hue_strong", [[2048, -768, 0]] * 12),
        ("hsl_hue_only_strong", [[2048, 0, 0]] * 12),
        ("hsl_bright_mask", [[0, -768, 512]] * 12),
        ("hsl_dark_mask", [[0, -768, -512]] * 12),
        ("hsl_colour_boost", [[0, -128, 0]] * 12),
    ]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stock")
    ap.add_argument("outdir")
    ap.add_argument("--only", default=None, help="comma-separated variant names")
    a = ap.parse_args(argv)
    only = set(a.only.split(",")) if a.only else None
    os.makedirs(a.outdir, exist_ok=True)
    manifest = []
    for name, windows in variants(a.stock):
        if only and name not in only:
            continue
        spec = {FILTER: {"coefficient_windows": windows}}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(spec, fh)
            cfg = fh.name
        out = os.path.join(a.outdir, name + ".BIN")
        try:
            r = subprocess.run([sys.executable, STYLES_TOOL, a.stock, out, cfg,
                                "--version", "0x1715"],
                               cwd=os.path.dirname(HERE), text=True, capture_output=True)
        finally:
            os.unlink(cfg)
        if r.returncode != 0:
            sys.exit("%s failed:\n%s%s" % (name, r.stdout, r.stderr))
        manifest.append({"name": name, "file": os.path.basename(out),
                         "coefficient_windows": windows, "sha256": sha256(out)})
        print("%-11s g0=%s g11=%s" % (name, windows[0], windows[11] if len(windows) > 11 else None))
    with open(os.path.join(a.outdir, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    lines = ["# Coefficient-window tests (Partial Color I)", "",
             "Only the proven 6-byte windows at `block + 0x0c + 0x1c*n` change.",
             "Flash one file at a time; keep flash distance and framing fixed.", "",
             "| file | group 0 | group 11 |", "|---|---|---|"]
    for m in manifest:
        g = m["coefficient_windows"]
        lines.append("| `%s` | `%s` | `%s` |" % (m["file"], g[0], g[11] if len(g) > 11 else "-"))
    with open(os.path.join(a.outdir, "README.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("wrote %s/manifest.json and README.md" % a.outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
