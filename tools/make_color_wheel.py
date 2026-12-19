#!/usr/bin/env python3
"""Draw a 12-sector HSV colour wheel + hue patch rows for camera tests.

  python3 tools/make_color_wheel.py work/co_tests/color_wheel.png

The 12 sectors match the hue bins of tools/compare_ab_photos.py
(h0..h11 = 0-30, 30-60, ... 330-360 degrees).  Print it or show it on a tablet,
fill the frame, and shoot it with the coefficient test builds.
"""
import colorsys
import sys

from PIL import Image, ImageDraw, ImageFont


def hsv(h, s=1.0, v=1.0):
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0, s, v)
    return (round(r * 255), round(g * 255), round(b * 255))


def main(argv):
    out = argv[0] if argv else "color_wheel.png"
    S, H = 2400, 2900
    im = Image.new("RGB", (S, H), (128, 128, 128))
    d = ImageDraw.Draw(im)
    cx, cy = S // 2, 1050
    r_out, r_in = 950, 590
    box = (cx - r_out, cy - r_out, cx + r_out, cy + r_out)
    for deg in range(360):
        d.pieslice(box, deg, deg + 1, fill=hsv(deg))
    # punch the inner disc back to neutral grey
    d.ellipse((cx - r_in, cy - r_in, cx + r_in, cy + r_in), fill=(128, 128, 128))
    font = ImageFont.load_default(size=56)
    small = ImageFont.load_default(size=34)
    # sector labels
    for i in range(12):
        mid = i * 30 + 15
        import math
        rad = math.radians(mid)
        rr = (r_out + r_in) / 2
        x, y = cx + rr * math.cos(rad), cy + rr * math.sin(rad)
        txt = "h%d" % i
        col = (0, 0, 0) if hsv(mid)[0] + hsv(mid)[1] + hsv(mid)[2] > 380 else (255, 255, 255)
        bb = d.textbbox((0, 0), txt, font=font)
        d.text((x - (bb[2] - bb[0]) / 2, y - (bb[3] - bb[1]) / 2), txt, fill=col, font=font)
    # patch rows: 100 % and 50 % saturation, then neutral steps
    n, pw, gap = 12, 160, 16
    x0 = (S - (n * pw + (n - 1) * gap)) // 2
    for row, sat in ((0, 1.0), (1, 0.5)):
        y = 2070 + row * 220
        for i in range(n):
            x = x0 + i * (pw + gap)
            d.rectangle((x, y, x + pw, y + pw), fill=hsv(i * 30 + 15, sat))
            d.text((x + 6, y + pw + 4), "h%d %d%%" % (i, sat * 100), fill=(230, 230, 230), font=small)
    for j, g in enumerate((255, 192, 128, 64, 0)):
        x = x0 + j * (pw + gap)
        d.rectangle((x, 2570, x + pw, 2570 + pw), fill=(g, g, g))
    im.save(out)
    print("wrote %s  %dx%d" % (out, S, H))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
