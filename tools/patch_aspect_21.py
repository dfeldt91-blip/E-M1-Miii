#!/usr/bin/env python3
"""
patch_aspect_21.py - repurpose the last hidden aspect id (7, stock 6:5) as 2:1.

Ported from tools/patch_aspect.py (XPAN 65:24, hidden id 6). This covers the
menu-enable and capture-geometry stages only (XPAN stages 2a-2e + 3); the
live-view / AF / SCP follow-up stages of patch_aspect.py still need their
id-7 equivalents.

  python3 tools/patch_aspect_21.py IN.BIN OUT.BIN --stageA   # menu selectable
  python3 tools/patch_aspect_21.py IN.BIN OUT.BIN --stageB   # A + capture 2:1

Both stages keep every other aspect untouched. Stage B sets the full-width
capture to 5184x2592 (height rounded to a multiple of 16).
"""
import hashlib
import os
import struct
import sys

import olyfw
import olycompress

BASE = 0x60021020
ASPECT_ID = 7

ASPECT_REC = 0x604dc954
STOCK_ASPECT_REC = bytes.fromhex("0d018000da934d60000000000500010000010000")
ASPECT_LIST = 0x604d93da
NEW_LIST = 0x600d7000
FREE_LO, FREE_HI = 0x600d6ff0, 0x600d7800

BLOB_B, BLOB_B_OFF = 0x60c6c000, 0xc4afe0
BLOB_END = 0x612f1000
MENU_DESCS = (0x611af720, 0x61206bd0, 0x61288384)
LV_ROW = 0x611fe0e4
MENU_LABELS = 0x612941d4
SCP_ROW17 = 0x611eeedc
RULE12 = 0x6048a918
STOCK_MAP12 = [(1, 1), (3, 3), (2, 2), (4, 4), (9, 9), (10, 1)]
LABEL = 0xf1                    # existing "Panorama" string (0xf1); change if a 2:1 string exists

W_TAB, H_TAB = 0x60549864, 0x60549a14
FRAME_JT = 0x60549770
FRAME_WIDE, FRAME_TALL = 0x6041f44b, 0x6041f474
RATIO_U8 = 0x6025ab38
STOCK_RATIO = [0, 0, 4, 3, 3, 2, 16, 9, 6, 6, 5, 4, 7, 6, 6, 5, 7, 5, 3, 4, 17, 9]
RATIO_W, RATIO_H = 2, 1
HIDE = ()


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def ents(img, base, p, n):
    return [struct.unpack_from("<IHHI", img, p - base + 12 * k) for k in range(n)]


def pack_ents(es):
    return b"".join(struct.pack("<IHHI", *e) for e in es)


def adapt_16(m):
    global FRAME_WIDE, FRAME_TALL
    jt = struct.unpack_from("<9I", m, off(FRAME_JT))
    if jt[5] == FRAME_TALL + 2 and jt[1] == jt[2] == FRAME_WIDE + 2:
        FRAME_WIDE, FRAME_TALL = FRAME_WIDE + 2, FRAME_TALL + 2
        print("  firmware 1.6 layout: frame cases %#x/%#x" % (FRAME_WIDE, FRAME_TALL))


def stageA(m):
    check(bytes(m[off(ASPECT_REC):off(ASPECT_REC) + 20]) == STOCK_ASPECT_REC, "aspect record differs from stock")
    check(list(m[off(ASPECT_LIST):off(ASPECT_LIST) + 5]) == [1, 3, 2, 4, 9], "aspect list differs from stock")
    check(set(m[off(FREE_LO):off(FREE_HI)]) == {0xff}, "target area is not free 0xff padding")

    # allowed list
    new = bytes(v for v in [1, 3, 2, 4, 9, ASPECT_ID] if v not in HIDE)
    m[off(NEW_LIST):off(NEW_LIST) + len(new)] = new
    struct.pack_into("<I", m, off(ASPECT_REC) + 4, NEW_LIST)
    struct.pack_into("<H", m, off(ASPECT_REC) + 12, len(new))

    check(bytes(m[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not recompress identically")
    g = lambda a: a - BLOB_B  # noqa: E731
    free = NEW_LIST + 0x10

    # menu option lists (3 copies): insert {7, 4, label} before 17:9
    for d in MENU_DESCS:
        sid, n, p = struct.unpack_from("<HHI", gui, g(d))
        check((sid, n) == (0x10d, 6), "menu descriptor %#x differs" % d)
        es = ents(gui, BLOB_B, p, n)
        check([e[0] for e in es] == [1, 3, 2, 4, 9, 10] and all(e[1] == 4 for e in es), "menu list %#x differs" % p)
        new = [e for e in es[:5] + [(ASPECT_ID, 4, LABEL, es[0][3])] + es[5:] if e[0] not in HIDE]
        data = pack_ents(new)
        m[off(free):off(free) + len(data)] = data
        struct.pack_into("<HI", gui, g(d) + 2, len(new), free)
        free += 0x60

    # menu label list: 17:9 entry -> 2:1
    es = ents(gui, BLOB_B, MENU_LABELS, 6)
    check([e[0] for e in es] == [1, 2, 3, 4, 9, 10] and all(e[1] == 4 for e in es), "menu label list differs")
    check(es[5][2] == 0xcbd, "17:9 entry differs")
    struct.pack_into("<IHHI", gui, g(MENU_LABELS) + 12 * 5, ASPECT_ID, 4, LABEL, es[5][3])

    # LV / SCP row lists
    sid, n, pa, pb = struct.unpack_from("<HHII", gui, g(LV_ROW))
    check((sid, n) == (0x10d, 5), "LV row differs")
    for i, p in enumerate((pa, pb)):
        e = ents(gui, BLOB_B, p, n)
        check([x[0] for x in e] == [1, 3, 2, 4, 9] and all(x[1] == 3 for x in e), "LV list %#x differs" % p)
        new = [x for x in e + [(ASPECT_ID, 3, e[1][2], e[1][3])] if x[0] not in HIDE]
        data = pack_ents(new)
        m[off(free):off(free) + len(data)] = data
        struct.pack_into("<I", gui, g(LV_ROW) + 4 + 4 * i, free)
        free += 0x50
    struct.pack_into("<H", gui, g(LV_ROW) + 2, 6 - len(HIDE))

    # SCP item table row 17
    key, pa, pb, n = struct.unpack_from("<IIII", gui, g(SCP_ROW17))
    check((key, n) == (17, 5), "SCP row 17 differs")
    for i, p in enumerate((pa, pb)):
        e = ents(gui, BLOB_B, p, n)
        check([x[0] for x in e] == [1, 3, 2, 9, 4] and all(x[1] == 3 for x in e), "SCP row-17 list %#x differs" % p)
        new = [x for x in e + [(ASPECT_ID, 3, e[1][2], e[1][3])] if x[0] not in HIDE]
        data = pack_ents(new)
        m[off(free):off(free) + len(data)] = data
        struct.pack_into("<I", gui, g(SCP_ROW17) + 4 + 4 * i, free)
        free += 0x50
    struct.pack_into("<I", gui, g(SCP_ROW17) + 12, 6 - len(HIDE))
    check(free <= FREE_HI, "new lists overflow the free area")

    # stills restriction rule 12
    r = off(RULE12)
    cp, cn, mp, mn = struct.unpack_from("<IHxxIHxx", m, r)
    check((cn, mn) == (1, 6) and tuple(m[off(cp):off(cp) + 4]) == (0x2c, 0, 0, 0), "rule 12 differs")
    check([struct.unpack_from("<HH", m, off(mp) + 4 * k) for k in range(6)] == STOCK_MAP12, "rule 12 map differs")
    new = NEW_LIST + 0x280
    check(set(m[off(new):off(new) + 0x20]) == {0xff}, "rule map target not free")
    mpairs = [e for e in STOCK_MAP12 + [(ASPECT_ID, ASPECT_ID)] if e[0] not in HIDE]
    data = b"".join(struct.pack("<HH", *e) for e in mpairs)
    m[off(new):off(new) + len(data)] = data
    struct.pack_into("<I", m, r + 8, new)
    struct.pack_into("<H", m, r + 12, len(mpairs))

    # recompress blob B
    c = olycompress.pack(bytes(gui))
    old_end = BLOB_B_OFF + 32 + csz
    room = off(BLOB_END) - (BLOB_B_OFF + 32)
    check(len(c) <= room, "recompressed blob does not fit")
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(gui), "recompressed blob does not decode to the edit")
    print("  blob B: %#x -> %#x compressed bytes" % (csz, len(c)))


def stageB(m):
    stageA(m)
    i = ASPECT_ID
    w1 = list(struct.unpack_from("<24H", m, off(W_TAB)))
    w3 = list(struct.unpack_from("<24H", m, off(W_TAB + 48 * 2)))
    w = list(struct.unpack_from("<24H", m, off(W_TAB + 48 * (i - 1))))
    h = list(struct.unpack_from("<24H", m, off(H_TAB + 48 * (i - 1))))
    check(w[0] == 4672 and h[0] == 3888, "id-7 size row differs from stock")
    nw, nh = [], []
    for c in range(24):
        if w[c] == 0:
            nw.append(0)
            nh.append(h[c])
            continue
        width = max(w1[c], w3[c])
        nw.append(width)
        nh.append(max(16, int(width * RATIO_H / RATIO_W / 16 + 0.5) * 16))
    struct.pack_into("<24H", m, off(W_TAB + 48 * (i - 1)), *nw)
    struct.pack_into("<24H", m, off(H_TAB + 48 * (i - 1)), *nh)
    jt = list(struct.unpack_from("<9I", m, off(FRAME_JT)))
    check(jt[i - 1] == FRAME_TALL, "frame jump entry differs from stock")
    struct.pack_into("<I", m, off(FRAME_JT) + 4 * (i - 1), FRAME_WIDE)
    r = list(m[off(RATIO_U8):off(RATIO_U8) + 22])
    check(r == STOCK_RATIO, "ratio table differs from stock")
    m[off(RATIO_U8) + 2 * i:off(RATIO_U8) + 2 * i + 2] = bytes([RATIO_W, RATIO_H])
    print("  id 7 sizes: " + ", ".join("%dx%d" % (a, b) for a, b in zip(nw, nh) if a))


BLOB_A_OFF = 0x7e1fe0
AF_RECS = 0x611950e8
AF_KEYOFF = {0x61ea10a8: (32, 8), 0x61ea10a0: (28, 8), 0x61ea10b0: (20, 4), 0x61ea10b8: (8, 0)}
AF_SITES = [
    (0x60ed1474, 0x612a680c, 0x61ea10a8, None, 27), (0x60ed1488, 0x612a5670, 0x61ea10a0, None, 24),
    (0x60ed149c, 0x612a73d4, 0x61ea10b0, None, 28), (0x60ed14b0, 0x612a7894, 0x61ea10b8, 0x60ed15b9, 6),
    (0x60ed14f3, 0x612a620c, 0x61ea10a8, None, 27), (0x60ed1507, 0x612a5910, 0x61ea10a0, None, 24),
    (0x60ed151b, 0x612a6f74, 0x61ea10b0, None, 28), (0x60ed152f, 0x612a7834, 0x61ea10b8, 0x60ed15b9, 6),
    (0x60ed1571, 0x612a650c, 0x61ea10a8, None, 27), (0x60ed1585, 0x612a5bb0, 0x61ea10a0, None, 24),
    (0x60ed1599, 0x612a71a4, 0x61ea10b0, None, 28), (0x60ed15ad, 0x612a7864, 0x61ea10b8, 0x60ed15b9, 6),
    (0x60ed163a, 0x612a6b0c, 0x61ea10a8, None, 27),
    (0x60ed164e, 0x612a5e50, 0x61ea10a0, None, 24), (0x60ed1662, 0x612a78c4, 0x61ea10b8, 0x60ed166e, 6),
    (0x60ed1676, 0x612a7604, 0x61ea10b0, None, 28)]
AF_FREE_LO, AF_FREE_HI = 0x600d3000, 0x600d5f00

# live-view box switches: jump table (indexed by aspect id), stock id-6 case address,
# id-6 stub source, continuation after the H store, stock id-7 case address.
LV_SWITCHES = [
    (0x60b9f204, 0x6092e34f, "mov 640,d0\nmov d0,(40,sp)\nmov 240,d0\nmov d0,(44,sp)", 0x6092e37c, 0x6092e354),
    (0x60b9f230, 0x6092e55f, "mov 640,d0\nmov d0,(40,sp)\nmov 240,d0\nmov d0,(44,sp)", 0x6092e58c, 0x6092e564),
    (0x60b9f25c, 0x6092e8e7, "mov 640,d0\nmov d0,(40,sp)\nmov 240,d0\nmov d0,(44,sp)", 0x6092e914, 0x6092e8ec),
    (0x60ba207c, 0x60936a43, "mov 640,d3\nmov 240,d2", 0x60936a60, 0x60936a48),
    (0x60ba20a8, 0x60936b39, "mov 640,d3\nmov 240,d2", 0x60936b56, 0x60936b3e),
    (0x60bab6cc, 0x60945721, "mov 640,d1\nmov 240,d0", 0x6094573e, 0x60945726),
    (0x60babc70, 0x609475e8, "mov 640,d0\nmov 240,d1", 0x60947605, 0x609475ed),
    (0x60bbdad4, 0x60985604, "mov 640,a0\nmov 240,d2", 0x60985621, 0x60985609),
]
CODE_AT = NEW_LIST + 0x500


def assemble_syms(src, at, syms):
    import subprocess
    import tempfile
    gnu = os.environ.get("MN10300_BIN", "/opt/homebrew/mn10300-elf/bin")
    check(os.path.exists(gnu + "/mn10300-elf-as"), "set MN10300_BIN to the binutils mn10300-elf bin directory")
    with tempfile.TemporaryDirectory() as t:
        open(t + "/a.s", "w").write("\t.text\n\t.am33_2\n" + src + "\n")
        ds = []
        for k, v in syms.items():
            ds += ["--defsym", "%s=%#x" % (k, v)]
        subprocess.run([gnu + "/mn10300-elf-as", "-o", t + "/a.o", t + "/a.s"], check=True)
        subprocess.run([gnu + "/mn10300-elf-ld", "-Ttext=%#x" % at, "-e", "%#x" % at] + ds +
                       ["-o", t + "/a.elf", t + "/a.o"], check=True)
        subprocess.run([gnu + "/mn10300-elf-objcopy", "-O", "binary", t + "/a.elf", t + "/a.bin"], check=True)
        return open(t + "/a.bin", "rb").read()


# SCP pixel-size readout 0x60ee1756: ids[5] at 0x612b4074, 11 rows {key,w[5],h[5]} (22 B) at 0x612b407e.
PIX_IDS, PIX_ROWS, PIX_N = 0x612b4074, 0x612b407e, 11
PIX_NEW = NEW_LIST + 0x600
PIX_IMM32 = [(0x60ee1763, "fcac", 0x612b4080, 2), (0x60ee176d, "fcac", 0x612b408a, 14),
             (0x60ee17a5, "fcdc", 0x612b407e, 0), (0x60ee17b8, "fcdd", 0x612b4074, None),
             (0x60ee17ed, "fcd2", 0x612b407e, 0)]
PIX_IMM8 = [(0x60ee17cd, "20", 12, 14), (0x60ee17dc, "a5", 5, 6), (0x60ee17e2, "20", 22, 26),
            (0x60ee17e8, "f902", 22, 26), (0x60ee1801, "22", 12, 14)]

# AF cursor range switches: tail `cmp 9; beq case9; jmp|bra out` -> stub that also sends 7 to 16:9.
AF_RANGE = [
    (0x60ecff82, "a009c833cc9d00", 0x60ecffb7, 0x60ed0023, 0x60ecff95),
    (0x60ecffdf, "a009c831ca40", 0x60ed0012, 0x60ed0023, 0x60ecffff),
    (0x60ed0691, "a009c83bccaa00", 0x60ed06ce, 0x60ed073f, 0x60ed06a9),
    (0x60ed06f6, "a009c833ca45", 0x60ed072b, 0x60ed073f, 0x60ed0718),
]
AF_RANGE_SRC = """cmp 9,d0
bne n9
jmp c9
n9:
cmp 7,d0
bne miss
jmp c169
miss:
jmp out"""
AF_STUBS = NEW_LIST + 0x580

# more aspect switch tails with no case for 7: (site, stock tail, [(value, target)], exit)
TAILS7 = [
    (0x60de0dbe, "a009c833cc9d00", [(9, 0x60de0df3), (7, 0x60de0dd1)], 0x60de0e5f),
    (0x60de0e1b, "a009c831ca40", [(9, 0x60de0e4e), (7, 0x60de0e2a)], 0x60de0e5f),
    (0x60d430dc, "a003c814ca1a", [(3, 0x60d430f2), (7, 0x60d430f2)], 0x60d430fa),
    (0x60dbc178, "a003c87adf3020", [(3, 0x60dbc1f4), (7, 0x60dbc1f4)], "df3020"),
]
STUB7_LO, STUB7_HI = 0x600d5f00, 0x600d6000


def assemble(src, at, tgt):
    import subprocess
    import tempfile
    gnu = os.environ.get("MN10300_BIN", "/opt/homebrew/mn10300-elf/bin")
    check(os.path.exists(gnu + "/mn10300-elf-as"), "set MN10300_BIN to the binutils mn10300-elf bin directory")
    with tempfile.TemporaryDirectory() as t:
        open(t + "/a.s", "w").write("\t.text\n\t.am33_2\n" + src + "\njmp tgt\n")
        subprocess.run([gnu + "/mn10300-elf-as", "-o", t + "/a.o", t + "/a.s"], check=True)
        subprocess.run([gnu + "/mn10300-elf-ld", "-Ttext=%#x" % at, "-e", "%#x" % at,
                        "--defsym", "tgt=%#x" % tgt, "-o", t + "/a.elf", t + "/a.o"], check=True)
        subprocess.run([gnu + "/mn10300-elf-objcopy", "-O", "binary", t + "/a.elf", t + "/a.bin"], check=True)
        return open(t + "/a.bin", "rb").read()

LAYOUTS = {"u16wh": (4, "<HH", 0, 1), "rect16": (16, "<8H", 2, 3), "u16id0wh": (8, "<4H", 2, 3),
           "u16whcode": (6, "<3H", 0, 1), "u32idwh": (12, "<3I", 1, 2)}
TABLES = [(a, "u16wh") for a in (
    0x6020e578, 0x6020e5ac, 0x6020e5e0, 0x60284f38, 0x60284f60, 0x60284f88, 0x60284fb0, 0x60284fd8,
    0x60285028, 0x60285050, 0x60285078, 0x602850a0, 0x602850c8, 0x602850f0, 0x602852d4, 0x602852f8,
    0x6052e060)] + [(0x6053f374, "rect16"), (0x6053f424, "rect16")] + [(a, "u16id0wh") for a in (
    0x60266d00, 0x60266d58, 0x60266da8, 0x60ba7e2c, 0x60ba7e7c, 0x60ba7ecc, 0x60ba7f1c, 0x60ba7fbc,
    0x60ba805c, 0x60ba814c, 0x60ba81ec, 0x60ba823c, 0x60ba828c)] + [(a, "u16whcode") for a in (
    0x604f88d2, 0x6052dcc2, 0x6052df7e, 0x6052dfc0)] + [(a, "u32idwh") for a in (
    0x60c2d120, 0x60c2d198, 0x60c2d210, 0x60c2d378, 0x60c2d468, 0x60c2d5d0, 0x60c2d6c0, 0x60c2d738,
    0x60c2d7b0, 0x60c2d828, 0x60c2d8a0, 0x60c2d9c0, 0x60c2da38)]


def aspect_rows(rt, a1, lay):
    """Patch the id-7 row of one per-aspect (w,h) table to 2:1. Returns None if unused."""
    st, fmt, iw, ih = LAYOUTS[lay]
    rows = [list(struct.unpack_from(fmt, rt, off(a1) + k * st)) for k in range(9)]
    if all(all(v in (0, 0xffff, 0xffffffff) for v in rr) for rr in rows):
        return None
    r = rows[ASPECT_ID - 1]
    check(r[ih] != 0, "table %#x id 7 height is 0" % a1)
    check(abs(r[iw] / r[ih] - 6 / 5) < 0.035, "table %#x id 7 is not 6:5" % a1)
    W = max(rows[0][iw], rows[2][iw])
    if rows[0][ih]:
        W = min(W, rows[0][ih] * RATIO_W // RATIO_H)
    h = max(16, int(W * RATIO_H / RATIO_W / 16 + 0.5) * 16)
    r = list(rows[ASPECT_ID - 1])
    r[iw], r[ih] = W, h
    if lay == "u16whcode":
        r[2] = (RATIO_H << 8) | RATIO_W
    if lay in ("u32idwh", "u16id0wh"):
        check(r[0] == ASPECT_ID, "table %#x row id differs" % a1)
    if lay == "rect16":
        x0, y0 = rows[0][0], rows[0][1]
        r[0], r[1] = x0, y0 + (rows[0][3] - h) // 2
        orgx = rows[0][0] - rows[0][4]
        r[4] = r[0] - orgx
        r[5] = max(r[1] - y0, rows[0][5])
        r[6] = r[0] + W - 1 - orgx
        r[7] = min(r[1] + h - 1 - y0, rows[0][7])
    return a1 + (ASPECT_ID - 1) * st, struct.pack(fmt, *rows[ASPECT_ID - 1]), struct.pack(fmt, *r)


def stageC(m, lv=False):
    """B + every per-aspect (w,h) table, the AF target lists and AF position tables.
    With lv=True also the live-view box switches (2:1 box 640x320)."""
    stageB(m)
    rt = bytearray(m)
    blobs = []
    for bo in (BLOB_A_OFF, BLOB_B_OFF):
        check(bytes(m[bo:bo + 11]) == b"olycompress", "blob header at %#x not found" % bo)
        csz = struct.unpack_from("<I", m, bo + 16)[0]
        raw = olycompress.unpack(m, bo)
        check(olycompress.pack(raw) == bytes(m[bo + 32:bo + 32 + csz]), "blob %#x does not recompress identically" % bo)
        blobs.append((bo, csz, len(raw)))
        rt[bo:bo + len(raw)] = raw

    def put(a, old, new):
        check(bytes(rt[off(a):off(a) + len(old)]) == old, "stock bytes differ at %#x" % a)
        rt[off(a):off(a) + len(new)] = new

    n = 0
    for a1, lay in TABLES:
        res = aspect_rows(rt, a1, lay)
        if res is None:
            continue
        a, old, new = res
        put(a, old, new)
        n += 1

    # AF target lists: duplicate the 16:9 entry as id 7
    free = NEW_LIST + 0x300
    lists = 0
    for k in range(4):
        key, lp, cnt = struct.unpack_from("<III", rt, off(AF_RECS) + 12 * k)
        check(cnt == 6, "AF record %d count differs" % k)
        es = [struct.unpack_from("<4I", rt, off(lp) + 16 * j) for j in range(6)]
        check([e[0] for e in es] == [1, 3, 2, 4, 9, 10] and all(e[3] == 121 for e in es), "AF list %#x differs" % lp)
        new = es + [(ASPECT_ID,) + es[1][1:]]
        check(set(rt[off(free):off(free) + 0x70]) == {0xff}, "AF list target not free")
        rt[off(free):off(free) + 0x70] = b"".join(struct.pack("<4I", *e) for e in new)
        struct.pack_into("<II", rt, off(AF_RECS) + 12 * k + 4, free, 7)
        free += 0x70
        lists += 1

    # AF target position tables: duplicate the 16:9 entry as id 7
    free = AF_FREE_LO
    check(set(rt[off(AF_FREE_LO):off(AF_FREE_HI)]) == {0xff}, "AF table area not free")
    counts = {}
    for site, tab, glob, csite, cnt in AF_SITES:
        st, ko = AF_KEYOFF[glob]
        check(bytes(rt[off(site):off(site) + 2]) == b"\xfc\xcc" and struct.unpack_from("<I", rt, off(site) + 2)[0] == tab,
              "AF pointer site %#x differs" % site)
        if rt[off(site) + 6] == 0xfc:
            check(struct.unpack_from("<I", rt, off(site) + 8)[0] == glob, "AF site %#x global differs" % site)
        es = [bytes(rt[off(tab) + st * k:off(tab) + st * (k + 1)]) for k in range(cnt)]
        keys = [struct.unpack_from("<I", e, ko)[0] for e in es]
        check(set(keys) <= {1, 2, 3, 4, 9, 10} and ASPECT_ID not in keys, "AF table %#x keys unexpected" % tab)
        add = [e[:ko] + struct.pack("<I", ASPECT_ID) + e[ko + 4:] for e, k in zip(es, keys) if k == 3]
        new = b"".join(es + add)
        free = (free + 3) & ~3
        check(free + len(new) <= AF_FREE_HI, "AF tables overflow the free area")
        rt[off(free):off(free) + len(new)] = new
        put(site + 2, struct.pack("<I", tab), struct.pack("<I", free))
        free += len(new)
        nn = cnt + len(add)
        check(nn < 128, "count too large for mov imm8")
        if csite is None:
            csite = site + 12
        if csite in counts:
            check(counts[csite] == (cnt, nn), "shared count site %#x gets different counts" % csite)
            continue
        counts[csite] = (cnt, nn)
        put(csite, bytes([0x80, cnt]), bytes([0x80, nn]))

    # LV box switches: point id 7 at a 640x320 stub
    if lv:
        code_at = CODE_AT
        for jt, case6, src, tgt, case7 in LV_SWITCHES:
            blk = assemble(src.replace("240", "320"), code_at, tgt)
            check(set(rt[off(code_at):off(code_at) + 16]) == {0xff} and len(blk) <= 16,
                  "code slot %#x not free" % code_at)
            rt[off(code_at):off(code_at) + len(blk)] = blk
            put(jt + 4 * ASPECT_ID, struct.pack("<I", case7), struct.pack("<I", code_at))
            code_at += 16
        print("  %d LV box switches -> 640x320" % len(LV_SWITCHES))

    # write back: base section directly, blobs recompressed
    lo = min(b[0] for b in blobs)
    m[:lo] = rt[:lo]
    for bo, csz, usz in blobs:
        raw = bytes(rt[bo:bo + usz])
        c = olycompress.pack(raw)
        limit = BLOB_B_OFF if bo == BLOB_A_OFF else off(BLOB_END)
        check(bo + 32 + len(c) <= limit, "blob %#x does not fit" % bo)
        old_end = bo + 32 + csz
        m[bo + 32:bo + 32 + len(c)] = c
        if len(c) < csz:
            m[bo + 32 + len(c):old_end] = b"\xff" * (old_end - bo - 32 - len(c))
        struct.pack_into("<I", m, bo + 16, len(c))
        check(olycompress.unpack(m, bo) == raw, "blob %#x round trip failed" % bo)
        print("  blob %#x: %#x -> %#x compressed bytes" % (bo, csz, len(c)))
    print("  %d size tables, %d AF lists, %d AF table bytes" % (n, lists, free - AF_FREE_LO))


def stageE(m):
    """D + SCP pixel-size readout, AF cursor ranges and AF actuator/widget switches for id 7."""
    stageC(m, lv=True)

    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")

    def put(a, old, new):
        o = a - BLOB_B
        check(bytes(gui[o:o + len(old)]) == old, "stock bytes differ at %#x" % a)
        gui[o:o + len(new)] = new

    # --- SCP pixel-size readout: 6-column copy (id 7 added)
    u16 = lambda a: struct.unpack_from("<H", gui, a - BLOB_B)[0]  # noqa: E731
    check([u16(PIX_IDS + 2 * k) for k in range(5)] == [1, 3, 2, 4, 9], "readout ids differ")
    rows = [struct.unpack_from("<11H", gui, PIX_ROWS - BLOB_B + 22 * r) for r in range(PIX_N)]
    check(rows[0][:2] == (0, 5184), "readout rows differ")
    check(set(m[off(PIX_NEW):off(PIX_NEW) + 0x10 + 26 * PIX_N]) == {0xff}, "readout target not free")
    struct.pack_into("<6H", m, off(PIX_NEW), 1, 3, 2, 4, 9, ASPECT_ID)
    for r, row in enumerate(rows):
        w = list(row[1:6])
        h = list(row[6:11])
        W = max(w[0], w[1])
        if h[0]:
            W = min(W, h[0] * RATIO_W // RATIO_H)
        w.append(W)
        h.append(max(16, int(W * RATIO_H / RATIO_W / 16 + 0.5) * 16))
        struct.pack_into("<13H", m, off(PIX_NEW + 0x10 + 26 * r), row[0], *(w + h))
    for a, opc, old, add in PIX_IMM32:
        new = PIX_NEW if add is None else PIX_NEW + 0x10 + add
        put(a, bytes.fromhex(opc) + struct.pack("<I", old), bytes.fromhex(opc) + struct.pack("<I", new))
    for a, opc, old, new in PIX_IMM8:
        put(a, bytes.fromhex(opc) + bytes([old]), bytes.fromhex(opc) + bytes([new]))
    print("  SCP readout: 6-column copy at %#x" % PIX_NEW)

    # --- AF cursor ranges
    stub = AF_STUBS
    for site, stock, c9, out, c169 in AF_RANGE:
        code = assemble_syms(AF_RANGE_SRC, stub, {"c9": c9, "out": out, "c169": c169})
        check(len(code) <= 32 and set(m[off(stub):off(stub) + 32]) == {0xff}, "stub slot %#x not free" % stub)
        m[off(stub):off(stub) + len(code)] = code
        old = bytes.fromhex(stock)
        new = b"\xdc" + struct.pack("<i", stub - site)
        new += b"\xcb" * (len(old) - len(new))
        put(site, old, new)
        stub += 32
    print("  AF cursor ranges: %d switch tails hooked" % len(AF_RANGE))

    # --- AF actuator / layout / widget tails
    stub = STUB7_LO
    check(set(m[off(STUB7_LO):off(STUB7_HI)]) == {0xff}, "stage 7 stub area not free")
    for site, stock, cases, exit_ in TAILS7:
        src, syms = [], {}
        for k, (v, t) in enumerate(cases):
            src += ["cmp %d,d0" % v, "bne n%d" % k, "jmp t%d" % k, "n%d:" % k]
            syms["t%d" % k] = t
        if isinstance(exit_, int):
            src.append("jmp out")
            syms["out"] = exit_
        code = assemble_syms("\n".join(src), stub, syms)
        if isinstance(exit_, str):
            code += bytes.fromhex(exit_)
        check(stub + len(code) <= STUB7_HI, "stage 7 stubs overflow")
        m[off(stub):off(stub) + len(code)] = code
        old = bytes.fromhex(stock)
        new = b"\xdc" + struct.pack("<i", stub - site)
        put(site, old, new + b"\xcb" * (len(old) - len(new)))
        stub = (stub + len(code) + 15) & ~15
    print("  AF actuator/widget tails: %d hooked" % len(TAILS7))

    # --- write blob B back
    c = olycompress.pack(bytes(gui))
    old_end = BLOB_B_OFF + 32 + csz
    check(len(c) <= off(BLOB_END) - (BLOB_B_OFF + 32), "recompressed blob does not fit")
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(gui), "recompressed blob does not decode to the edit")
    print("  blob B: %#x -> %#x compressed bytes" % (csz, len(c)))


REMAPS8 = [
    (0x60e32995, "2c0d01f0f2", "(12,sp)"),
    (0x60e0f215, "252c01f16df0f2", "(300,a0)"),
    (0x60e2189d, "2c0d01f0f2", "(24,sp)"),
    (0x60e24e07, "2c0d01f0f2", "(44,sp)"),
    (0x60e251c3, "2c0d01f0f2", "(8,sp)"),
    (0x60e26e5c, "2c0d01f0f2", "(a3)"),
]
REMAP_SRC = """mov d0,mdr
%s
mov %s,d0
cmp 7,d0
bne keep
mov 3,d0
mov d0,%s
keep:
mov mdr,d0
jmp back"""
STUB8_LO, STUB8_HI = 0x600d5f80, 0x600d6100
STUB9_HI = 0x600d6100
PAIR_W, PAIR_H = 0xa27212e1, 0xa27212e2
PAIR_WRITERS = [(0x60609a92, "fc82e21272a2"), (0x60616f31, "fc86e21272a2"), (0x6061c23b, "fc82e21272a2")]
PAIR_SRC = """mov d0,mdr
movbu (%#x),d0
cmp 2,d0
bne keep
movbu (%#x),d0
cmp 1,d0
bne keep
mov 16,d0
movbu d0,(%#x)
mov 9,d0
movbu d0,(%#x)
keep:
mov mdr,d0
jmp back""" % (PAIR_W, PAIR_H, PAIR_W, PAIR_H)
AFCFG_SITE, AFCFG_STOCK, AFCFG_BYTE = 0x60694d04, "fc823d211962", 0x6219213d
AFCFG_SRC = """cmp 7,d0
bne st
mov 3,d0
st:
movbu d0,(%#x)
jmp back""" % AFCFG_BYTE


def stageF(m):
    """E + local 7->16:9 remaps, AF/tracking ratio-pair globals and the AF module config aspect."""
    stageE(m)
    rt = bytearray(m)
    blobs = []
    for bo in (BLOB_A_OFF, BLOB_B_OFF):
        csz = struct.unpack_from("<I", m, bo + 16)[0]
        raw = olycompress.unpack(m, bo)
        check(olycompress.pack(raw) == bytes(m[bo + 32:bo + 32 + csz]), "blob %#x not idempotent" % bo)
        blobs.append((bo, csz, len(raw)))
        rt[bo:bo + len(raw)] = raw

    def put(a, old, new):
        check(bytes(rt[off(a):off(a) + len(old)]) == old, "stock bytes differ at %#x" % a)
        rt[off(a):off(a) + len(new)] = new

    def hook(site, stock, at):
        old = bytes.fromhex(stock)
        new = b"\xdc" + struct.pack("<i", at - site)
        put(site, old, new + b"\xcb" * (len(old) - len(new)))

    stub = STUB8_LO
    check(set(rt[off(STUB8_LO):off(STUB8_HI)]) == {0xff}, "stage 8 stub area not free")
    for site, stock, where in REMAPS8:
        moved = bytes.fromhex(stock)
        pre = "mov d3,a0" if where == "(300,a0)" else ""
        body = assemble_syms(REMAP_SRC % (pre, where, where), stub + len(moved), {"back": site + len(moved)})
        code = moved + body
        check(stub + len(code) <= STUB8_HI, "stage 8 stubs overflow")
        rt[off(stub):off(stub) + len(code)] = code
        hook(site, stock, stub)
        stub = (stub + len(code) + 15) & ~15
    for site, stock in PAIR_WRITERS:
        moved = bytes.fromhex(stock)
        body = assemble_syms(PAIR_SRC, stub + len(moved), {"back": site + len(moved)})
        code = moved + body
        check(stub + len(code) <= STUB9_HI and set(rt[off(stub):off(stub) + len(code)]) == {0xff},
              "stage 9 stubs overflow")
        rt[off(stub):off(stub) + len(code)] = code
        hook(site, stock, stub)
        stub = (stub + len(code) + 15) & ~15
    at = 0x600d7740
    check(set(rt[off(at):off(at) + 0x40]) == {0xff}, "stage 10 stub slot not free")
    code = assemble_syms(AFCFG_SRC, at, {"back": AFCFG_SITE + 6})
    rt[off(at):off(at) + len(code)] = code
    hook(AFCFG_SITE, AFCFG_STOCK, at)

    lo = min(b[0] for b in blobs)
    m[:lo] = rt[:lo]
    for bo, csz, usz in blobs:
        raw = bytes(rt[bo:bo + usz])
        c = olycompress.pack(raw)
        limit = BLOB_B_OFF if bo == BLOB_A_OFF else off(BLOB_END)
        check(bo + 32 + len(c) <= limit, "blob %#x does not fit" % bo)
        old_end = bo + 32 + csz
        m[bo + 32:bo + 32 + len(c)] = c
        if len(c) < csz:
            m[bo + 32 + len(c):old_end] = b"\xff" * (old_end - bo - 32 - len(c))
        struct.pack_into("<I", m, bo + 16, len(c))
    print("  %d remaps, %d ratio-pair writers, AF config hooked" % (len(REMAPS8), len(PAIR_WRITERS)))


ITEM_SET_SITE, ITEM_SET_STOCK = 0x60ce7202, "fca0e4bee861"
ITEM48_SRC = """mov (0x61e8bee4),a0
mov d1,mdr
mov d0,d1
exthu d1
cmp 48,d1
bne out
mov (24,a2),d1
cmp 7,d1
bne out
mov 3,d1
mov d1,(24,a2)
out:
mov mdr,d1
jmp back"""
VALID_SITE = 0x60e60b39
VALID_SRC = """mov (8,sp),a1
clr d1
mov (4,a1),d2
cmp 7,d2
bne go
mov 3,d2
go:
jmp back"""


def stageG(m):
    """F + AF-area item 48 and valid-AF-point mask: id 7 published as 16:9."""
    stageF(m)
    rt = bytearray(m)
    for bo in (BLOB_B_OFF,):
        csz = struct.unpack_from("<I", m, bo + 16)[0]
        raw = olycompress.unpack(m, bo)
        check(olycompress.pack(raw) == bytes(m[bo + 32:bo + 32 + csz]), "blob %#x not idempotent" % bo)
        usz = len(raw)
        rt[bo:bo + usz] = raw

    def put(a, old, new):
        check(bytes(rt[off(a):off(a) + len(old)]) == old, "stock bytes differ at %#x" % a)
        rt[off(a):off(a) + len(new)] = new

    def hook(site, stock, at):
        old = bytes.fromhex(stock)
        new = b"\xdc" + struct.pack("<i", at - site)
        put(site, old, new + b"\xcb" * (len(old) - len(new)))

    at = 0x600d7780
    check(set(rt[off(at):off(at) + 0x40]) == {0xff}, "stage 11 stub slot not free")
    code = assemble_syms(ITEM48_SRC, at, {"back": ITEM_SET_SITE + 6})
    check(len(code) <= 0x40, "stage 11 stub too long")
    rt[off(at):off(at) + len(code)] = code
    hook(ITEM_SET_SITE, ITEM_SET_STOCK, at)

    at = 0x600d77c0
    stock = bytes(rt[off(VALID_SITE):off(VALID_SITE) + 6])
    ref = assemble_syms("mov (8,sp),a1\nclr d1\nmov (4,a1),d2", at, {})
    check(stock == ref, "valid-mask site differs from stock")
    check(set(rt[off(at):off(at) + 0x40]) == {0xff}, "stage 12 stub slot not free")
    code = assemble_syms(VALID_SRC, at, {"back": VALID_SITE + 6})
    check(len(code) <= 0x40, "stage 12 stub too long")
    rt[off(at):off(at) + len(code)] = code
    hook(VALID_SITE, stock.hex(), at)

    m[:BLOB_B_OFF] = rt[:BLOB_B_OFF]
    raw = bytes(rt[BLOB_B_OFF:BLOB_B_OFF + usz])
    c = olycompress.pack(raw)
    old_end = BLOB_B_OFF + 32 + csz
    check(BLOB_B_OFF + 32 + len(c) <= off(BLOB_END), "blob B does not fit")
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    print("  AF-area item 48 + valid-AF-point mask hooked")


GETTER2 = 0x60d00909
REMAPS13 = [
    (0x60e57f17, "2c0d01ddef89eafff01c", 3, "(16,sp)", None),
    (0x60e572be, "2c0d015c08dd4696eafff01c", 5, "(a0)", "mov (8,sp),a0"),
    (0x60e568e8, "2c0d013c2040dd1ba0eafff01c", 6, "(64,sp)", None),
]
REMAPS16 = [
    (0x60e1b2ef, "2c0d01dd1756eefff01c", 3, "(8,sp)", None),
]
STUB13_LO, STUB13_HI = 0x600d6200, 0x600d6400


def stageH(m):
    """G + Rec_Info_Viewer aspect remaps (SCP current-value cell shows 16:9, not 4:3)."""
    stageG(m)
    rt = bytearray(m)
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    raw = olycompress.unpack(m, BLOB_B_OFF)
    check(olycompress.pack(raw) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]), "blob B not idempotent")
    usz = len(raw)
    rt[BLOB_B_OFF:BLOB_B_OFF + usz] = raw

    def put(a, old, new):
        check(bytes(rt[off(a):off(a) + len(old)]) == old, "stock bytes differ at %#x" % a)
        rt[off(a):off(a) + len(new)] = new

    def hook(site, stock, at):
        old = bytes.fromhex(stock)
        new = b"\xdc" + struct.pack("<i", at - site)
        put(site, old, new + b"\xcb" * (len(old) - len(new)))

    stub = STUB13_LO
    check(set(rt[off(STUB13_LO):off(STUB13_HI)]) == {0xff}, "stage 13 stub area not free")
    for site, stock, plen, where, pre in REMAPS13 + REMAPS16:
        b = bytes.fromhex(stock)
        prefix, call = b[:plen], b[plen:]
        check(len(call) == 7 and call[0] == 0xdd, "site %#x: not call d32" % site)
        check(site + plen + struct.unpack("<i", call[1:5])[0] == GETTER2, "site %#x: call target differs" % site)
        ncall = b"\xdd" + struct.pack("<i", GETTER2 - (stub + plen)) + call[5:]
        src = REMAP_SRC % (pre or "", where, where)
        if site == REMAPS16[0][0]:
            # SCP current-value cell: send 2:1 to the 17:9 cell index (7), where the
            # 2:1 icon record is installed by stage J
            check(src.count("mov 3,d0") == 1, "remap template changed")
            src = src.replace("mov 3,d0", "mov 10,d0")
        body = assemble_syms(src, stub + plen + 7, {"back": site + len(b)})
        code = prefix + ncall + body
        check(stub + len(code) <= STUB13_HI, "stage 13 stubs overflow")
        rt[off(stub):off(stub) + len(code)] = code
        hook(site, stock, stub)
        stub = (stub + len(code) + 15) & ~15
    print("  Rec_Info remaps: %d sites" % (len(REMAPS13) + len(REMAPS16)))

    m[:BLOB_B_OFF] = rt[:BLOB_B_OFF]
    raw = bytes(rt[BLOB_B_OFF:BLOB_B_OFF + usz])
    c = olycompress.pack(raw)
    old_end = BLOB_B_OFF + 32 + csz
    check(BLOB_B_OFF + 32 + len(c) <= off(BLOB_END), "blob B does not fit")
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))


def stageI(m):
    """H + hide the 3:4 aspect (value 9) from the selectable lists."""
    global HIDE
    HIDE = (9,)
    try:
        stageH(m)
    finally:
        HIDE = ()
    print("  hid aspect 3:4 (value 9)")


CELL_DESC, CELL_LIST, NEW_CELL = 0x610674e4, 0x610661f4, 0x600d2b00


def stageJ(m):
    """I + a 2:1 record in the SCP current-value cell list (index 7, the unused 17:9 slot)."""
    stageI(m)
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    o = CELL_LIST - BLOB_B
    check(struct.unpack_from("<I", gui, CELL_DESC - BLOB_B + 8)[0] == 0x502, "cell descriptor differs")
    recs = bytes(gui[o:o + 0x50])
    check(struct.unpack_from("<I", gui, CELL_DESC - BLOB_B + 12)[0] == CELL_LIST and
          struct.unpack_from("<I", gui, CELL_DESC - BLOB_B + 16)[0] == CELL_LIST + 0x50, "cell list differs")
    check(set(m[off(NEW_CELL):off(NEW_CELL) + 0x60]) == {0xff}, "cell list target not free")
    # same as the XPan mod: reuse 17:9's index 7 (never offered for stills)
    new = recs + struct.pack("<8H", 0xffff, 0, 7, 0, 7, 0, 0x1ee3, 0)
    m[off(NEW_CELL):off(NEW_CELL) + len(new)] = new
    struct.pack_into("<I", gui, CELL_DESC - BLOB_B + 8, 0x602)
    struct.pack_into("<I", gui, CELL_DESC - BLOB_B + 12, NEW_CELL)
    struct.pack_into("<I", gui, CELL_DESC - BLOB_B + 16, NEW_CELL + len(new))
    c = olycompress.pack(bytes(gui))
    old_end = BLOB_B_OFF + 32 + csz
    check(BLOB_B_OFF + 32 + len(c) <= off(BLOB_END), "blob B does not fit")
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    print("  SCP cell: 2:1 record at index 7 (%#x)" % NEW_CELL)


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["model"] == 0x1390 and b0["info"]["flags"] == 0x100, "not the E-M1 III main block")
    m = bytearray(b0["plain"])
    adapt_16(m)
    if "--stageA" in argv:
        stageA(m)
    elif "--stageB" in argv:
        stageB(m)
    elif "--stageC" in argv:
        stageC(m)
    elif "--stageD" in argv:
        stageC(m, lv=True)
    elif "--stageE" in argv:
        stageE(m)
    elif "--stageF" in argv:
        stageF(m)
    elif "--stageG" in argv:
        stageG(m)
    elif "--stageH" in argv:
        stageH(m)
    elif "--stageI" in argv:
        stageI(m)
    elif "--stageJ" in argv:
        stageJ(m)
    else:
        check(False, "no stage selected")
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        plain = bytes(m) if i == 0 else b["plain"]
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")
    open(dst, "wb").write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    a0 = again[0]["plain"]
    lp = struct.unpack_from("<I", a0, off(ASPECT_REC) + 4)[0]
    cnt = struct.unpack_from("<H", a0, off(ASPECT_REC) + 12)[0]
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    print("  aspect list at %#x: %s" % (lp, list(a0[off(lp):off(lp) + cnt])))
    print("  file bytes changed: %d" % sum(1 for x, y in zip(fw, out) if x != y))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
