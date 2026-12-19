#!/usr/bin/env python3
"""Compare colour-A/B test photos against the ab_zero baseline.

  python3 tools/compare_ab_photos.py work/ab_tests/photos/ab_zero.jpg \
      work/ab_tests/photos/*.jpg [--out work/ab_tests/diffs]

Prints one Markdown row per photo: mean RGB, luminance, mean saturation,
dominant hue bins, highlight/shadow clipping, and the difference against the
baseline (mean absolute, RMS, percent of pixels changed by more than 8/255).
Difference images (amplified 8x) are written to --out.

JPEG/PNG/TIFF are readable through Pillow.  RAW (ORF) is not decoded here.
"""
import argparse
import os
import sys

from PIL import Image, ImageChops, ImageStat

HUE_BINS = 12
DHUE_BINS = 8      # 32 hue units (45 degrees) per bin


def hue_distribution(img):
    """Percent per hue bin, sampled at 512 px and weighted by saturation."""
    small = img.convert("HSV").resize((512, 512))
    h, s, _ = small.split()
    counts = [0] * HUE_BINS
    for hv, sv in zip(h.getdata(), s.getdata()):
        if sv < 24:
            continue
        counts[(hv * HUE_BINS) // 256] += sv
    total = sum(counts)
    if not total:
        return [0.0] * HUE_BINS
    return [100.0 * c / total for c in counts]


def hue_shift(base, img):
    """Percent per hue-rotation bin (signed, mod 256), weighted by saturation."""
    a = base.convert("HSV").resize((512, 512))
    b = img.convert("HSV").resize((512, 512))
    ha, sa, _ = a.split()
    hb, sb, _ = b.split()
    counts = [0] * DHUE_BINS
    for h1, h2, s1, s2 in zip(ha.getdata(), hb.getdata(), sa.getdata(), sb.getdata()):
        w = min(s1, s2)
        if w < 24:
            continue
        counts[((h2 - h1) & 0xff) * DHUE_BINS // 256] += w
    total = sum(counts)
    if not total:
        return [0.0] * DHUE_BINS
    return [100.0 * c / total for c in counts]


def hue_saturation(img):
    """Mean saturation per hue bin (which hues survive)."""
    small = img.convert("HSV").resize((512, 512))
    h, s, _ = small.split()
    sums = [0] * HUE_BINS
    counts = [0] * HUE_BINS
    for hv, sv in zip(h.getdata(), s.getdata()):
        b = (hv * HUE_BINS) // 256
        sums[b] += sv
        counts[b] += 1
    return [round(sums[i] / counts[i], 1) if counts[i] else 0.0 for i in range(HUE_BINS)]


def clipped(img, high=250):
    h = img.convert("L").histogram()
    n = sum(h)
    return 100.0 * (sum(h[high + 1:]) + sum(h[:6])) / n


def compare(base, path):
    img = Image.open(path).convert("RGB")
    if img.size != base.size:
        img = img.resize(base.size)
    st = ImageStat.Stat(img)
    hsv = ImageStat.Stat(img.convert("HSV"))
    diff = ImageChops.difference(base, img)
    dm = ImageStat.Stat(diff.convert("L"))
    changed = diff.convert("L").point(lambda x: 255 if x > 8 else 0).histogram()[255]
    total = base.size[0] * base.size[1]
    return {
        "file": os.path.basename(path),
        "size": "%dx%d" % img.size,
        "rgb": st.mean,
        "luma": ImageStat.Stat(img.convert("L")).mean[0],
        "sat": hsv.mean[1],
        "hue": hue_distribution(img),
        "dhue": hue_shift(base, img),
        "hsat": hue_saturation(img),
        "clip": clipped(img),
        "diff_mean": dm.mean[0],
        "diff_rms": dm.rms[0],
        "diff_pct": 100.0 * changed / total,
    }


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline")
    ap.add_argument("photos", nargs="+")
    ap.add_argument("--out", default=None, help="write amplified difference images here")
    a = ap.parse_args(argv)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
    base = Image.open(a.baseline).convert("RGB")
    print("baseline: %s  %dx%d" % (a.baseline, *base.size))
    print()
    print("| file | mean R,G,B | luma | sat | hue bins % | dHue bins % | clip %% | dMean | dRMS | %% >8 |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for p in a.photos:
        r = compare(base, p)
        hue = " ".join("%.0f" % x for x in r["hue"])
        dhue = " ".join("%.0f" % x for x in r["dhue"])
        print("| %s | %.1f, %.1f, %.1f | %.1f | %.1f | %s | %s | %.2f | %.2f | %.2f | %.2f |" %
              (r["file"], *r["rgb"], r["luma"], r["sat"], hue, dhue, r["clip"],
               r["diff_mean"], r["diff_rms"], r["diff_pct"]))
        if a.out and os.path.abspath(p) != os.path.abspath(a.baseline):
            img = Image.open(p).convert("RGB")
            if img.size != base.size:
                img = img.resize(base.size)
            d = ImageChops.difference(base, img).convert("L")
            d = d.point(lambda x: min(255, x * 8))
            d.save(os.path.join(a.out, os.path.splitext(r["file"])[0] + "_diff.png"))
    print()
    print("Mean saturation per hue bin (0..11 = 0..330 deg in 30 deg steps):")
    print("| file | " + " | ".join("h%d" % i for i in range(HUE_BINS)) + " |")
    print("|---|" + "---|" * HUE_BINS)
    for p in a.photos:
        r = compare(base, p)
        print("| %s | %s |" % (r["file"], " | ".join("%.0f" % x for x in r["hsat"])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
