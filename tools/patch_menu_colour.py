#!/usr/bin/env python3
"""Menu highlight colour (EXPERIMENTAL, E-M1 Mark III 1.6).

  python3 tools/patch_menu_colour.py IN.BIN OUT.BIN [--colour NAME] [--version 0x1622]

The E-M1 III GUI draws its indexed menus into OSD planes whose colours come from
GUI palettes in blob B.  The seven palettes below are the menu, SCP and live-view
palettes (their descriptors are static in blob B; the GUI's palette table points
at them at run time):

    palette 4  0x6115bf98 -> 0x6115bb98      palette 5  0x6115c3a0 -> 0x6115bfa0
    palette 6  0x6115c7a8 -> 0x6115c3a8      palette 7  0x6115cbb0 -> 0x6115c7b0
    palette 8  0x6115cfb8 -> 0x6115cbb8      palette 9  0x6115d3c0 -> 0x6115cfc0
    palette 45 0x611664e0 -> 0x611660e0

The menu's selection highlight is the accent family in those palettes: the
yellow ramp (hue ~66-70 deg, e.g. 0xffd5ff00 = the selected tab icon in the main
menu and in the SCP) and the orange ramp (hue ~25 deg, e.g. 0xffff6900 =
selection bars and marks), each with its darker steps.  This tool rotates every
such entry (saturation > 0.5, brightness > 0.2) to the chosen hue, keeping its
saturation, brightness and alpha byte, so the whole ramp stays coherent.  Stock
is 130 entries.

Colours: stock (no change), green, blue, red, purple, cyan, pink, or any RGB
value as #rrggbb (the app's colour picker) or r,g,b.
"""
import colorsys
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
PALETTES = (                       # (descriptor, colour array) run-time addresses in blob B
    (0x6115BF98, 0x6115BB98),
    (0x6115C3A0, 0x6115BFA0),
    (0x6115C7A8, 0x6115C3A8),
    (0x6115CBB0, 0x6115C7B0),
    (0x6115CFB8, 0x6115CBB8),
    (0x6115D3C0, 0x6115CFC0),
    (0x611664E0, 0x611660E0),
)
COUNT = 256
SENTINELS = (                      # (palette, index, stock ARGB) of the first accent entry
    (0, 3, 0xFFFF6900),
    (1, 6, 0xFFE5FF00),
    (2, 1, 0xFAE5FF00),
    (3, 3, 0xFFFF6900),
    (4, 5, 0xFFD5FF00),
    (5, 105, 0xFFD5FF00),
    (6, 89, 0xFFD5FF00),
)
MATCHES = 130
FAMILIES = ((10.0, 45.0), (60.0, 90.0))   # stock accent hues: orange, yellow-green
CHOICES = {                        # name -> target hue (None = stock)
    "stock": None, "green": 120.0, "blue": 215.0, "red": 0.0,
    "purple": 275.0, "cyan": 180.0, "pink": 330.0,
}


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def accent(rgb):
    """True for a menu accent colour: in one of the two stock hue families, saturated, not black."""
    h, s, v = colorsys.rgb_to_hsv(*[c / 255.0 for c in rgb])
    return s > 0.5 and v > 0.2 and any(lo <= h * 360.0 <= hi for lo, hi in FAMILIES)


def parse_colour(value):
    """Name, '#rrggbb' or 'r,g,b' -> target hue in degrees, or None for stock."""
    v = str(value).strip().lower()
    if v in ("", "stock", "off", "yellow"):
        return None
    if v in CHOICES:
        return CHOICES[v]
    try:
        if v.startswith("#"):
            h = v[1:]
            check(len(h) in (3, 6), "hex colour must be #rgb or #rrggbb")
            if len(h) == 3:
                h = "".join(c * 2 for c in h)
            rgb = tuple(int(h[k:k + 2], 16) for k in (0, 2, 4))
        elif "," in v:
            rgb = tuple(int(x) for x in v.split(","))
        else:
            check(False, "colour %r is not a name, #rrggbb or r,g,b" % value)
    except ValueError:
        check(False, "colour %r is not a name, #rrggbb or r,g,b" % value)
    check(len(rgb) == 3 and all(0 <= c <= 255 for c in rgb), "RGB values must be 0..255")
    return colorsys.rgb_to_hsv(*[c / 255.0 for c in rgb])[0] * 360.0


def patch_at(img, base, colour):
    """IMG: bytearray of the run-time main image (BASE is its first address).  Returns the number
    of palette entries changed."""
    hue = parse_colour(colour)
    # check every descriptor and sentinel before writing anything
    n_match = 0
    for k, (desc, cols) in enumerate(PALETTES):
        n, c = struct.unpack_from("<2I", img, desc - base)
        check((n, c) == (COUNT, cols), "palette %d descriptor differs: {%d, %#x}" % (k + 4, n, c))
        for pk, idx, argb in SENTINELS:
            if pk != k:
                continue
            got = struct.unpack_from("<I", img, c - base + 4 * idx)[0]
            check(got == argb, "palette %d entry %d is %#x, expected %#x" % (k + 4, idx, got, argb))
        for i in range(COUNT):
            v = struct.unpack_from("<I", img, cols - base + 4 * i)[0]
            if accent(((v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF)):
                n_match += 1
    check(n_match == MATCHES, "%d accent entries, expected %d (different firmware?)" % (n_match, MATCHES))
    if hue is None:
        return 0
    changed = 0
    for desc, cols in PALETTES:
        for i in range(COUNT):
            o = cols - base + 4 * i
            v = struct.unpack_from("<I", img, o)[0]
            a, r, g, b = v >> 24, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF
            if not accent((r, g, b)):
                continue
            _, s, val = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            nr, ng, nb = colorsys.hsv_to_rgb(hue / 360.0, s, val)
            new = (a << 24) | (int(round(nr * 255)) << 16) | (int(round(ng * 255)) << 8) | int(round(nb * 255))
            struct.pack_into("<I", img, o, new)
            changed += 1
    return changed


def patch(main, colour):
    """MAIN: block 0 plain bytes.  Expands the blobs, recolours, rebuilds the blobs."""
    import modcore
    img = bytearray(modcore.runtime_image(main))
    n = patch_at(img, BASE, colour)
    print("  menu highlight: %s (%d palette entries)" % (colour, n))
    return modcore.rebuild_main(main, img)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    colour = argv[argv.index("--colour") + 1] if "--colour" in argv else "stock"
    new_main = patch(blocks[0]["plain"], colour)
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
