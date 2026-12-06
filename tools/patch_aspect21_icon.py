#!/usr/bin/env python3
"""
patch_aspect21_icon.py - redraw the repurposed 3:4 aspect icons as "2:1".

  python3 tools/patch_aspect21_icon.py IN.BIN OUT.BIN [--version 0x1600]

IN must already contain the 2:1 aspect patch (tools/patch_aspect_21.py --stageI).
The 3:4 icons (SCP list A id 0x1ee3, list B id 0x1db) are no longer reachable once
3:4 is hidden, so their glyph text is replaced by "2:1", reusing the stock digit
glyphs from the other aspect icons. Icon blob (block 1, entry 0) is recompressed
into its free space like tools/patch_xpan_icon.py.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_xpan_icon as X  # noqa: E402

B1_FLASH = 0x42400020
EQ = {  # icon id -> text, per icon list
    "A": {0x1ee0: "16:9", 0x1ee1: "4:3", 0x1ee2: "3:2", 0x1ee3: "3:4", 0x1ee4: "1:1"},
    "B": {0x1d7: "16:9", 0x1d8: "4:3", 0x1d9: "3:2", 0x1db: "3:4", 0x975: "1:1"},
}
TARGET = {"A": 0x1ee3, "B": 0x1db}
WANT = "2:1"


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def glyphs_of(rows):
    """Segment the white text inside the frame into per-column bitmaps."""
    pts = [(y, x) for y, r in enumerate(rows) for x, v in enumerate(r) if v == 0x10]
    y0 = min(p[0] for p in pts); y1 = max(p[0] for p in pts)
    x0 = min(p[1] for p in pts); x1 = max(p[1] for p in pts)
    # interior = inside the frame bounding box with a margin
    inner = [(y, x) for y, x in pts if y0 + 3 <= y <= y1 - 3 and x0 + 3 <= x <= x1 - 3]
    check(inner, "no text pixels found")
    ty0 = min(p[0] for p in inner); ty1 = max(p[0] for p in inner)
    tx0 = min(p[1] for p in inner); tx1 = max(p[1] for p in inner)
    cols = set(x for _, x in inner)
    out = []
    x = tx0
    while x <= tx1:
        if x in cols:
            s = x
            while x <= tx1 and (x in cols or (x + 1 <= tx1 and (x + 1) in cols)):
                x += 1
            out.append((s, x - 1))
        else:
            x += 1
    return ty0, ty1, out


def extract(rows, label):
    ty0, ty1, segs = glyphs_of(rows)
    check(len(segs) == len(label), "icon %s: %d glyphs for %r" % ("", len(segs), label))
    g = {}
    for (a, b), ch in zip(segs, label):
        g[ch] = [r[a:b + 1] for r in rows[ty0:ty1 + 1]]
    return g


def compose(rows, font):
    ty0, ty1, segs = glyphs_of(rows)
    bg = rows[ty0][segs[0][0] - 2]
    h = ty1 - ty0 + 1
    gl = [font[c] for c in WANT]
    for y in range(ty0, ty1 + 1):
        for x in range(segs[0][0], segs[-1][1] + 1):
            rows[y][x] = bg
    total = sum(len(g[0]) for g in gl) + len(gl) - 1
    x = segs[0][0] + ((segs[-1][1] + 1 - segs[0][0]) - total) // 2
    for g in gl:
        gh = len(g)
        for dy, line in enumerate(g):
            for dx, v in enumerate(line):
                if v == 0x10:
                    rows[ty0 + (h - gh) + dy][x + dx] = 0x10
        x += len(g[0]) + 1
    return rows


def main(argv):
    src, dst = argv[0], argv[1]
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    d = bytearray(blocks[1]["plain"])
    a0, s0 = struct.unpack_from("<II", d, 0)
    check(a0 == B1_FLASH + X.BLOB0_OFF, "block 1 directory entry 0 differs")
    check(bytes(d[X.BLOB0_OFF:X.BLOB0_OFF + 11]) == b"olycompress", "block 1 blob 0 header not found")
    g = bytearray(olycompress.unpack(d, X.BLOB0_OFF))
    check(struct.unpack_from("<I", g, 16)[0] == X.TABLE, "icon table pointer differs")
    g69 = olycompress.unpack(d, X.BLOB69_OFF)
    blobs = [(X.BLOB0_RAM, bytes(g)), (X.BLOB69_RAM, bytes(g69))]

    edited = []
    for lst in ("A", "B"):
        srcs = {"2": (EQ[lst] and [i for i, t in EQ[lst].items() if t.endswith(":2")][0], "3:2"),
                ":": ([i for i, t in EQ[lst].items() if t == "4:3"][0], "4:3"),
                "1": ([i for i, t in EQ[lst].items() if t == "1:1"][0], "1:1")}
        font = {}
        for ch, (i, label) in srcs.items():
            w, h, rows, depth = X.icon_of(blobs, i)
            font[ch] = extract(rows, label)[ch]
        w, h, rows, depth = X.icon_of(blobs, TARGET[lst])
        rows = [list(r) for r in rows]
        rows = compose(rows, font)
        data = X.encode(rows, w, h, depth)
        edited.append((TARGET[lst], w, h, data))
        print("  icon %#x (%dx%d): text -> %r" % (TARGET[lst], w, h, WANT))

    # append new data and point the descriptors at it
    # append new pixel data + a new descriptor to blob 0 and repoint the icon-table entry
    # (the original descriptors may live in blob 69, so they are not edited in place)
    tab = list(struct.unpack_from("<%dI" % X.TABLE_N, g, X.TABLE - X.BLOB0_RAM))
    for i, w, h, data in edited:
        while len(g) % 4:
            g.append(0)
        dp = X.BLOB0_RAM + len(g)
        g += data
        while len(g) % 4:
            g.append(0)
        desc = X.BLOB0_RAM + len(g)
        g += struct.pack("<4HIIII", 14, w, h, 8, 0, len(data), dp, 0)
        tab[i] = desc
    struct.pack_into("<%dI" % X.TABLE_N, g, X.TABLE - X.BLOB0_RAM, *tab)

    struct.pack_into("<II", d, 0, B1_FLASH + X.NEW_BLOB_OFF, 0)  # placeholder size, set below
    c = olycompress.pack(bytes(g))
    hdr = bytearray(d[X.BLOB0_OFF:X.BLOB0_OFF + 32])
    struct.pack_into("<II", hdr, 16, len(c), len(g))
    blob = bytes(hdr) + c
    size = (len(blob) + 0x1ff) & ~0x1ff
    # restore stock entry while checking free space
    struct.pack_into("<II", d, 0, a0, s0)
    ends = []
    k = 0
    while True:
        a, s = struct.unpack_from("<II", d, 16 * k)
        if not B1_FLASH <= a < B1_FLASH + len(d):
            break
        ends.append(a - B1_FLASH + s)
        k += 1
    check(max(ends) <= X.NEW_BLOB_OFF and set(d[X.NEW_BLOB_OFF:X.NEW_BLOB_OFF + size]) == {0},
          "block 1 free space differs")
    d[X.NEW_BLOB_OFF:X.NEW_BLOB_OFF + len(blob)] = blob
    struct.pack_into("<II", d, 0, B1_FLASH + X.NEW_BLOB_OFF, size)
    check(olycompress.unpack(bytes(d), X.NEW_BLOB_OFF) == bytes(g), "new icon blob does not decode back")

    # main block: point the relocated id-7 aspect entries at the redrawn icon
    b0 = bytearray(blocks[0]["plain"])
    icons_only = "--icons-only" in argv
    BASE = 0x60021020
    NEW_LIST = 0x600d7000
    for lb, old, new in (() if icons_only else ((NEW_LIST + 0x130, 0x1ee0, 0x1ee3), (NEW_LIST + 0x180, 0x1d7, 0x1db),
                        (NEW_LIST + 0x1d0, 0x1ee0, 0x1ee3), (NEW_LIST + 0x220, 0x1d7, 0x1db))):
        o = lb - BASE + 48
        check(struct.unpack_from("<I", b0, o)[0] == 7, "aspect list entry at %#x is not id 7" % lb)
        check(struct.unpack_from("<H", b0, o + 6)[0] == old, "aspect list entry at %#x does not use the expected icon" % lb)
        struct.pack_into("<H", b0, o + 6, new)

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        plain = bytes(d) if i == 1 else (bytes(b0) if i == 0 else b["plain"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")
    open(dst, "wb").write(out)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))


if __name__ == "__main__":
    main(sys.argv[1:])
