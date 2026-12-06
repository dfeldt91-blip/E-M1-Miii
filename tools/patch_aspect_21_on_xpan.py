#!/usr/bin/env python3
"""
patch_aspect_21_on_xpan.py - add the 2:1 aspect (id 7) on top of an XPan (65:24, id 6) image.

  python3 tools/patch_aspect_21_on_xpan.py IN_XPAN.BIN OUT.BIN

IN must already contain the XPan aspect mod (tools/patch_aspect.py --stage18).
The 2:1 additions use free space at 0x600d8000+ so the XPan patches are untouched.
Test patch: menu lists, LV/SCP rows, restriction rule, capture geometry and AF lists
for id 7. Icons and the SCP readout are not included yet.
"""
import hashlib
import struct
import sys

BASE = 0x60021020
ASPECT_ID = 7
ASPECT_REC = 0x604dc954
LABEL = 0xf1
FREE, FREE_HI = 0x600d6300, 0x600d7000
BLOB_A_OFF = 0x7e1fe0

BLOB_B, BLOB_B_OFF = 0x60c6c000, 0xc4afe0
MENU_DESCS = (0x611af720, 0x61206bd0, 0x61288384)
LV_ROW = 0x611fe0e4
SCP_ROW17 = 0x611eeedc
RULES, N_RULES = 0x60476160, 32

W_TAB, H_TAB = 0x60549864, 0x60549a14
FRAME_JT = 0x60549770
RATIO_U8 = 0x6025ab38
AF_RECS = 0x611950e8

RATIO_W, RATIO_H = 2, 1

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


def assemble(src, at, tgt):
    import os
    import subprocess
    import tempfile
    gnu = os.environ.get("MN10300_BIN", "/opt/homebrew/mn10300-elf/bin")
    with tempfile.TemporaryDirectory() as t:
        open(t + "/a.s", "w").write("\t.text\n\t.am33_2\n" + src + "\njmp tgt\n")
        subprocess.run([gnu + "/mn10300-elf-as", "-o", t + "/a.o", t + "/a.s"], check=True)
        subprocess.run([gnu + "/mn10300-elf-ld", "-Ttext=%#x" % at, "-e", "%#x" % at,
                        "--defsym", "tgt=%#x" % tgt, "-o", t + "/a.elf", t + "/a.o"], check=True)
        subprocess.run([gnu + "/mn10300-elf-objcopy", "-O", "binary", t + "/a.elf", t + "/a.bin"], check=True)
        return open(t + "/a.bin", "rb").read()


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


class Alloc:
    def __init__(self, buf, lo, hi):
        self.buf, self.lo, self.hi = buf, lo, hi

    def put(self, data, align=16):
        a = (self.lo + align - 1) & ~(align - 1)
        check(a + len(data) <= self.hi, "free area overflow")
        check(set(self.buf[off(a):off(a) + len(data)]) == {0xff}, "target %#x not free" % a)
        self.buf[off(a):off(a) + len(data)] = data
        self.lo = a + len(data)
        return a


def ents(img, base, p, n):
    return [struct.unpack_from("<IHHI", img, p - base + 12 * k) for k in range(n)]


def pack_ents(es):
    return b"".join(struct.pack("<IHHI", *e) for e in es)


def main(argv):
    src, dst = argv[0], argv[1]
    fw = open(src, "rb").read()
    out = bytearray(fw)
    import olyfw  # noqa: E402
    import olycompress  # noqa: E402
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    m = bytearray(blocks[0]["plain"])

    lp, cnt = struct.unpack_from("<IxxxxH", m, off(ASPECT_REC) + 4)
    cur = list(m[off(lp):off(lp) + cnt])
    check(6 in cur and ASPECT_ID not in cur, "input is not the XPan state (list %s)" % cur)
    print("  XPan state: aspect list", cur)
    alloc = Alloc(m, FREE, FREE_HI)

    # 1) allowed list + 7
    new = cur + [ASPECT_ID]
    a = alloc.put(bytes(new), 2)
    struct.pack_into("<I", m, off(ASPECT_REC) + 4, a)
    struct.pack_into("<H", m, off(ASPECT_REC) + 12, len(new))

    gui = olycompress.unpack(m, BLOB_B_OFF)
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    check(olycompress.pack(gui) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    gui_len = len(gui)
    gA = olycompress.unpack(m, BLOB_A_OFF)
    acsz = struct.unpack_from("<I", m, BLOB_A_OFF + 16)[0]
    check(olycompress.pack(gA) == bytes(m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 + acsz]),
          "blob A does not recompress identically")
    rt = bytearray(m)
    rt[BLOB_A_OFF:BLOB_A_OFF + len(gA)] = gA
    rt[BLOB_B_OFF:BLOB_B_OFF + gui_len] = gui
    gui = rt

    # 2) menu option lists
    for d in MENU_DESCS:
        sid, n, p = struct.unpack_from("<HHI", gui, off(d))
        es = ents(gui, BASE, p, n)
        check(sid == 0x10d and 6 in [e[0] for e in es] and ASPECT_ID not in [e[0] for e in es], "menu list differs")
        es = es + [(ASPECT_ID, 4, LABEL, es[0][3])]
        a = alloc.put(pack_ents(es))
        struct.pack_into("<HI", gui, off(d) + 2, len(es), a)
    print("  menu option lists extended")

    # 3) LV / SCP rows
    sid, n, pa, pb = struct.unpack_from("<HHII", gui, off(LV_ROW))
    for i, p in enumerate((pa, pb)):
        e = ents(gui, BASE, p, n)
        check(ASPECT_ID not in [x[0] for x in e], "LV list already has 7")
        icon = 0x1ee3 if i == 0 else 0x1db
        e = e + [(ASPECT_ID, 3, icon, e[1][3])]
        a = alloc.put(pack_ents(e))
        struct.pack_into("<I", gui, off(LV_ROW) + 4 + 4 * i, a)
    struct.pack_into("<H", gui, off(LV_ROW) + 2, n + 1)
    key, pa, pb, n = struct.unpack_from("<IIII", gui, off(SCP_ROW17))
    for i, p in enumerate((pa, pb)):
        e = ents(gui, BASE, p, n)
        check(ASPECT_ID not in [x[0] for x in e], "SCP list already has 7")
        icon = 0x1ee3 if i == 0 else 0x1db
        e = e + [(ASPECT_ID, 3, icon, e[1][3])]
        a = alloc.put(pack_ents(e))
        struct.pack_into("<I", gui, off(SCP_ROW17) + 4 + 4 * i, a)
    struct.pack_into("<I", gui, off(SCP_ROW17) + 12, n + 1)
    print("  LV/SCP rows extended")

    # 4) restriction rule map + (7,7)
    done = {}
    for k in range(N_RULES):
        r = off(RULES + 16 * k)
        cp, cn, mp, mn = struct.unpack_from("<IHxxIHxx", m, r)
        if mp in done:
            struct.pack_into("<I", m, r + 8, done[mp][0])
            continue
        pairs = [struct.unpack_from("<HH", m, off(mp) + 4 * j) for j in range(mn)]
        if (6, 6) in pairs and (ASPECT_ID, ASPECT_ID) not in pairs:
            data = b"".join(struct.pack("<HH", *e) for e in pairs + [(ASPECT_ID, ASPECT_ID)])
            a = alloc.put(data, 2)
            struct.pack_into("<I", m, r + 8, a)
            struct.pack_into("<H", m, r + 12, mn + 1)
            done[mp] = (a, mn + 1)
            print("  rule map extended (%d -> %d)" % (mn, mn + 1))

    # 5) capture geometry for id 7
    w1 = list(struct.unpack_from("<24H", m, off(W_TAB)))
    w3 = list(struct.unpack_from("<24H", m, off(W_TAB + 48 * 2)))
    w = list(struct.unpack_from("<24H", m, off(W_TAB + 48 * 6)))
    h = list(struct.unpack_from("<24H", m, off(H_TAB + 48 * 6)))
    check(w[0] == 4672 and h[0] == 3888, "id-7 size row differs from stock")
    nw, nh = [], []
    for c in range(24):
        if w[c] == 0:
            nw.append(0)
            nh.append(h[c])
            continue
        width = min(max(w1[c], w3[c]), h[c] * RATIO_W // RATIO_H) if h[c] else max(w1[c], w3[c])
        nw.append(width)
        nh.append(max(16, int(width * RATIO_H / RATIO_W / 16 + 0.5) * 16))
    struct.pack_into("<24H", m, off(W_TAB + 48 * 6), *nw)
    struct.pack_into("<24H", m, off(H_TAB + 48 * 6), *nh)
    jt = struct.unpack_from("<9I", m, off(FRAME_JT))
    check(jt[6] == 0x6041f476, "frame jump entry for id 7 differs")
    struct.pack_into("<I", m, off(FRAME_JT) + 4 * 6, 0x6041f44d)
    r = list(m[off(RATIO_U8):off(RATIO_U8) + 22])
    check((r[14], r[15]) == (6, 5), "ratio pair for id 7 differs")
    m[off(RATIO_U8) + 14:off(RATIO_U8) + 16] = bytes([RATIO_W, RATIO_H])
    print("  id 7 geometry: %dx%d full" % (nw[0], nh[0]))

    # 6) AF target lists + 7
    for k in range(4):
        key, lp2, cnt2 = struct.unpack_from("<III", gui, off(AF_RECS) + 12 * k)
        es = [struct.unpack_from("<4I", gui, off(lp2) + 16 * j) for j in range(cnt2)]
        check([e[0] for e in es][:6] == [1, 3, 2, 4, 9, 10] and ASPECT_ID not in [e[0] for e in es], "AF list differs")
        es = es + [(ASPECT_ID,) + es[1][1:]]
        a = alloc.put(b"".join(struct.pack("<4I", *e) for e in es))
        struct.pack_into("<II", gui, off(AF_RECS) + 12 * k + 4, a, len(es))
    print("  AF lists extended")

    # 7) live-view box switches: id-7 jump-table entries -> 640x320 stubs
    code_at = 0x600d9000
    for jt, case6, stub_src, tgt, case7 in LV_SWITCHES:
        old_case = struct.unpack_from("<I", gui, off(jt) + 4 * ASPECT_ID)[0]
        check(old_case == case7, "LV switch %#x case differs" % jt)
        blk = assemble(stub_src.replace("240", "320"), code_at, tgt)
        check(set(m[off(code_at):off(code_at) + 16]) == {0xff} and len(blk) <= 16, "code slot %#x not free" % code_at)
        m[off(code_at):off(code_at) + len(blk)] = blk
        struct.pack_into("<I", gui, off(jt) + 4 * ASPECT_ID, code_at)
        code_at += 16
    print("  %d LV box switches -> 640x320" % len(LV_SWITCHES))

    # 8) SCP pixel-size readout: skipped - the 1.5 immediate sites do not match 1.6


    # split runtime image back: base section, blob A, blob B
    m[:BLOB_A_OFF] = gui[:BLOB_A_OFF]
    cA = olycompress.pack(bytes(gui[BLOB_A_OFF:BLOB_A_OFF + len(gA)]))
    oldA = BLOB_A_OFF + 32 + acsz
    check(BLOB_A_OFF + 32 + len(cA) <= BLOB_B_OFF, "blob A does not fit")
    m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 + len(cA)] = cA
    if len(cA) < acsz:
        m[BLOB_A_OFF + 32 + len(cA):oldA] = b"\xff" * (oldA - BLOB_A_OFF - 32 - len(cA))
    struct.pack_into("<I", m, BLOB_A_OFF + 16, len(cA))
    c = olycompress.pack(bytes(gui[BLOB_B_OFF:BLOB_B_OFF + gui_len]))
    old_end = BLOB_B_OFF + 32 + csz
    check(BLOB_B_OFF + 32 + len(c) <= 0x612f1000 - BASE, "blob B does not fit")
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        plain = bytes(m) if i == 0 else b["plain"]
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")
    open(dst, "wb").write(out)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))


if __name__ == "__main__":
    main(sys.argv[1:])
