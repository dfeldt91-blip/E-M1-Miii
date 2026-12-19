#!/usr/bin/env python3
"""Build a bracketing series of ART colour-A/B test firmwares (E-M1 Mark III 1.6).

  python3 tools/make_colour_ab_tests.py STOCK.BIN OUTDIR [--filter art_0x64_1]

For each variant this writes OUTDIR/<name>.BIN plus manifest.json and README.md.
The base look is neutralised first (identity tone curve, identity matrix where the
filter has one), then only colour A/B differ between variants, so a visible
difference is attributable to A/B.

Nothing is flashed. Flash one file at a time and compare live view + a photo
(grey card, a colour chart, or a saturated scene).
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

IDENTITY_CURVE = "0:0 255:255"
IDENTITY_MATRIX = [256, 0, 0, 0, 256, 0, 0, 0, 256]

# One change at a time, bracketing both signs.  Values are s16; 256 is a
# deliberate mid-scale probe, well above the stock maximum (~100).
VARIANTS = [
    ("ab_zero",    [0] * 6,                 [0] * 6),
    ("a_all_pos",  [256] * 6,               [0] * 6),
    ("a_all_neg",  [-256] * 6,              [0] * 6),
    ("b_all_pos",  [0] * 6,                 [256] * 6),
    ("b_all_neg",  [0] * 6,                 [-256] * 6),
    ("ab_all_pos", [256] * 6,               [256] * 6),
    ("ab_all_neg", [-256] * 6,              [-256] * 6),
    ("a0_only",    [256, 0, 0, 0, 0, 0],    [0] * 6),
    ("b0_only",    [0] * 6,                 [256, 0, 0, 0, 0, 0]),
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("stock", help="official E-M1 Mark III 1.6 .BIN")
    ap.add_argument("outdir")
    ap.add_argument("--filter", default="art_0x64_1",
                    help="filter name for patch_art_styles (default Pop Art I)")
    a = ap.parse_args(argv)
    os.makedirs(a.outdir, exist_ok=True)
    manifest = []
    for name, colour_a, colour_b in VARIANTS:
        spec = {a.filter: {
            "curve": IDENTITY_CURVE,
            "colour_a": colour_a,
            "colour_b": colour_b,
        }}
        # Only filters that own a matrix accept the field; Pop Art does.
        if a.filter.startswith("art_0x64") or a.filter.startswith("pop_art"):
            spec[a.filter]["matrix"] = IDENTITY_MATRIX
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(spec, fh)
            cfg = fh.name
        out = os.path.join(a.outdir, name + ".BIN")
        try:
            r = subprocess.run([sys.executable, STYLES_TOOL, a.stock, out, cfg,
                                "--version", "0x1715"],
                               cwd=os.path.dirname(HERE), text=True,
                               capture_output=True)
        finally:
            os.unlink(cfg)
        if r.returncode != 0:
            sys.exit("%s failed:\n%s%s" % (name, r.stdout, r.stderr))
        manifest.append({"name": name, "file": os.path.basename(out),
                         "colour_a": colour_a, "colour_b": colour_b,
                         "sha256": sha256(out)})
        print("%-10s A=%-28s B=%-28s %s" %
              (name, colour_a, colour_b, manifest[-1]["sha256"][:16]))
    with open(os.path.join(a.outdir, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    lines = ["# Colour A/B bracketing tests", "",
             "Base look neutralised (identity curve, identity matrix where present).",
             "Flash one file at a time; compare live view and a photo.", "",
             "| file | colour A | colour B |", "|---|---|---|"]
    for m in manifest:
        lines.append("| `%s` | `%s` | `%s` |" % (m["file"], m["colour_a"], m["colour_b"]))
    with open(os.path.join(a.outdir, "README.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("wrote %s/manifest.json and README.md" % a.outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
