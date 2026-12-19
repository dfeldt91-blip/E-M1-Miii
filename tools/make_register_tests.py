#!/usr/bin/env python3
"""Build a bracketing series of ART register-word test firmwares (E-M1 Mark III 1.6).

  python3 tools/make_register_tests.py STOCK.BIN OUTDIR

Base: Pale & Light Color I with identity tone curve and zero colour A/B, so the
only difference between variants is the 16 x 24-bit register words.  Writes
OUTDIR/<name>.BIN, manifest.json and README.md.  Nothing is flashed.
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
STYLES_TOOL = os.path.join(HERE, "patch_art_styles.py")
FILTER = "art_0x66_1"
IDENTITY_CURVE = "0:0 255:255"


def stock_words(stock):
    sys.path.insert(0, HERE)
    import olyfw
    import patch_art_styles as pas
    main = olyfw.unpack_blocks(open(stock, "rb").read())[0]["plain"]
    return pas.register_words(main, pas.register_record((0x66, 1)))


def variants(stock):
    w = stock_words(stock)
    return [
        ("rw_stock", w),
        ("rw_zero", [0] * 16),
        ("rw_mid", [0x800000] * 16),
        ("rw_max", [0xffffff] * 16),
        ("rw_ramp", [min(0xffffff, i * 0x111111) for i in range(16)]),
        ("rw_ramp_rev", [0xffffff - min(0xffffff, i * 0x111111) for i in range(16)]),
        ("rw_w0_max", [0xffffff] + w[1:]),
        ("rw_w0_zero", [0] + w[1:]),
        ("rw_w0_mid", [0x800000] + w[1:]),
        ("rw_w1_max", [w[0], 0xffffff] + w[2:]),
        ("rw_w1_zero", [w[0], 0] + w[2:]),
        ("rw_w15_max", w[:15] + [0xffffff]),
        ("rw_w15_zero", w[:15] + [0]),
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
    ap.add_argument("--keep-look", action="store_true",
                    help="keep the stock curve and colour A/B; vary only the register words")
    a = ap.parse_args(argv)
    os.makedirs(a.outdir, exist_ok=True)
    manifest = []
    for name, words in variants(a.stock):
        item = {"register_words": words}
        if not a.keep_look:
            item.update({"curve": IDENTITY_CURVE,
                         "colour_a": [0] * 6, "colour_b": [0] * 6})
        spec = {FILTER: item}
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
                         "register_words": words, "sha256": sha256(out)})
        print("%-11s %s" % (name, " ".join("%06x" % x for x in words)))
    with open(os.path.join(a.outdir, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=1)
    lines = ["# Register-word bracketing tests", "",
             "Base: Pale & Light Color I, identity curve, colour A/B zero.",
             "Flash one file at a time; keep flash distance and framing fixed.", "",
             "| file | register words (hex) |", "|---|---|"]
    for m in manifest:
        lines.append("| `%s` | `%s` |" % (m["file"], " ".join("%06x" % x for x in m["register_words"])))
    with open(os.path.join(a.outdir, "README.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("wrote %s/manifest.json and README.md" % a.outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
