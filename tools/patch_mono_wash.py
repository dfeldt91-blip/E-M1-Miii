#!/usr/bin/env python3
"""Saturated colour wash for the monochrome looks (E-M1 Mark III 1.6).

  python3 tools/patch_mono_wash.py IN.BIN OUT.BIN [--strength N]
  python3 tools/patch_mono_wash.py IN.BIN OUT.BIN --all 300 [--strength 110]
  python3 tools/patch_mono_wash.py IN.BIN OUT.BIN --entry 2 --hue 210
  python3 tools/patch_mono_wash.py IN.BIN --report

The monochrome toning lookup 0x603dfd00 returns a 5-byte record
{flag, Cb, Cr, Cb, Cr} from the table at 0x6051b964. The record is written to
the job's colour output (Cb/Cr, 128 = neutral), so it tints the black-and-white
image. Entries 0..4 are Neutral, Sepia, Blue, Purple and Green; 0x6051b97d is a
sixth record used by one Art handler.

Stock entries are barely tinted (+/-20). This patch replaces them with fully
saturated hues of the same name, so Monochrome (Mono Color) and the mono Art
filters get a strong wash while keeping their luminance.

The default keeps entry 0 neutral and saturates Sepia (35 deg), Blue (240),
Purple (300) and Green (120). --entry/--hue edits one entry, --all sets every
tinted entry to one hue. --strength scales the chroma (0..127, 127 = full).
"""
import colorsys
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
TABLE = 0x6051b964
STRIDE = 5
COUNT = 5
EXTRA = 0x6051b97d
STOCK = bytes.fromhex(
    "0180808080"  # 0 Neutral
    "01758d758d"  # 1 Sepia
    "018b7a8b7a"  # 2 Blue
    "0183858385"  # 3 Purple
    "01797a797a"  # 4 Green
)
STOCK_EXTRA = bytes.fromhex("0171927192")
LABELS = ["Neutral", "Sepia", "Blue", "Purple", "Green"]
DEFAULT_HUES = {1: 35.0, 2: 240.0, 3: 300.0, 4: 120.0}


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def hue_cbcr(hue, strength):
    """Fully saturated hue -> 8-bit Cb/Cr, scaled around neutral 128."""
    r, g, b = colorsys.hsv_to_rgb((hue % 360.0) / 360.0, 1.0, 1.0)
    r, g, b = r * 255.0, g * 255.0, b * 255.0
    cb = 128.0 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128.0 + 0.5 * r - 0.418688 * g - 0.081312 * b
    scale = max(0, min(127, strength)) / 127.0
    cb = max(0, min(255, int(round(128 + (cb - 128) * scale))))
    cr = max(0, min(255, int(round(128 + (cr - 128) * scale))))
    return cb, cr


def record(cb, cr):
    return bytes((1, cb, cr, cb, cr))


def parse_args(argv):
    opts = {"strength": 127, "hues": dict(DEFAULT_HUES), "extra": None, "report": False,
            "version": None}
    positional = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--report":
            opts["report"] = True
        elif a == "--strength":
            i += 1
            opts["strength"] = int(argv[i], 0)
        elif a == "--all":
            i += 1
            hue = float(argv[i])
            opts["hues"] = {k: hue for k in DEFAULT_HUES}
        elif a == "--entry":
            i += 1
            entry = int(argv[i], 0)
            check(entry in DEFAULT_HUES, "entry must be 1..4 (entry 0 is the neutral default)")
            i += 1
            check(argv[i] == "--hue", "--entry needs --hue DEG")
            i += 1
            opts["hues"][entry] = float(argv[i])
        elif a == "--hue":
            sys.exit("--hue must follow --entry N")
        elif a == "--extra":
            i += 1
            opts["extra"] = float(argv[i])
        elif a == "--version":
            i += 1
            opts["version"] = int(argv[i], 0)
        elif a.startswith("-"):
            sys.exit("unknown option " + a)
        else:
            positional.append(a)
        i += 1
    return opts, positional


def main(argv):
    opts, pos = parse_args(argv)
    check(pos, "usage: patch_mono_wash.py IN.BIN [OUT.BIN] [options]")
    src = pos[0]
    dst = pos[1] if len(pos) > 1 else None
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    m = bytearray(blocks[0]["plain"])
    o = TABLE - BASE
    check(bytes(m[o:o + STRIDE * COUNT]) == STOCK, "mono toning table differs from stock")
    check(bytes(m[EXTRA - BASE:EXTRA - BASE + STRIDE]) == STOCK_EXTRA, "extra toning record differs")

    rows = []
    for entry in range(COUNT):
        if entry == 0:
            cb, cr = 128, 128
        else:
            cb, cr = hue_cbcr(opts["hues"][entry], opts["strength"])
        old = STOCK[entry * STRIDE:(entry + 1) * STRIDE]
        new = record(cb, cr)
        rows.append((entry, LABELS[entry], old, new))
    extra_new = None
    if opts["extra"] is not None:
        cb, cr = hue_cbcr(opts["extra"], opts["strength"])
        extra_new = record(cb, cr)

    print("  entry  label    Cb/Cr stock -> new")
    for entry, label, old, new in rows:
        print("    %d    %-7s  %3d/%3d -> %3d/%3d" % (entry, label, old[1], old[2], new[1], new[2]))
    if extra_new:
        print("    +     extra    %3d/%3d -> %3d/%3d" % (STOCK_EXTRA[1], STOCK_EXTRA[2],
                                                         extra_new[1], extra_new[2]))
    if opts["report"]:
        return 0
    check(dst, "no output file")

    for entry, label, old, new in rows:
        m[o + entry * STRIDE:o + (entry + 1) * STRIDE] = new
    if extra_new:
        eo = EXTRA - BASE
        m[eo:eo + STRIDE] = extra_new

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and opts["version"] is not None:
            struct.pack_into("<H", head, 16, opts["version"])
            struct.pack_into("<H", tail, 16, opts["version"])
        out += olyfw.build_block(bytes(head), bytes(m) if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" % (
        dst, hashlib.sha256(out).hexdigest(),
        struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
