#!/usr/bin/env python3
"""Picture Mode Saturation: -5..+5 in steps of 1, -5 = zero, +5 = stock max (E-M1 Mark III 1.6).

  python3 tools/patch_sat_range.py IN.BIN OUT.BIN [--version 0x16A0]

The Saturation row of Picture Mode Settings (menu and SCP share it) edits one of
11 per-mode settings (sids 0x129, 0x77, 0x7a, 0x7d, 0xb7, 0xcf, 0x12d, 0xba,
0xbe, 0xc2, 0xc6). Their selectable values come from one shared validator list
at 0x604d8dae = s16 [-2,-1,0,1,2] (10 bytes, element 2, type 4): 5 steps.

The image engine (0x603de077..0x603de30c) reads the signed byte at job+1798 and
computes index = base[class] + sat + 5, clamped 0..10, into the 11-entry ramp
0x6053ca9c (141,169,197,226,253,282,310,338,366,394,422; 282 = neutral).
Vivid (class 0) has base 1 and Underwater (class 5) base 2.

This patch:
1. Validator: an 11-entry list [-5..+5] at 0x600d9800, pointed to by the 11
   records, byte count 10 -> 22.  The settings layer is signed 16-bit
   end to end and stores -5..+5 unchanged (0x602ca855 does not clamp).
2. Labels: the three GUI value lists (blob B, 5 entries each, one per
   condition copy) move to one shared 11-entry list at 0x612dcd18 (+5..-5,
   strings from the stock -7..+7 block at 0x611afbfc), and the three value
   records point at it (the widget takes the step count from the validator).
3. Ramp low end: entries 0..2 (only reachable at the new values) point at
   new pairs (0,0), (75,75), (150,150) at 0x600d9860, so -5 is zero
   saturation and -3..-4 step evenly up to the stock -2 (226).
4. Index fix: a stub at 0x600d98a0, reached from a hook at 0x603de2e6,
   drops the per-mode base shift below -2 (index = sat + 5 there), so every
   picture mode reaches zero at -5.  Stock values (-2..+2) keep the stock
   index, and the +5 end keeps the stock top (422 = the stock maximum).

Not changed: MODE_SATURATION_LEVEL (0x3b) has no validator record of its own;
art filters return fixed pairs before the ramp and are unaffected.

Camera test: Picture Mode Settings -> Saturation should offer 11 steps;
-5 should be monochrome, +5 as saturated as the old +2 was at its maximum.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olycompress  # noqa: E402
import olyfw  # noqa: E402

BASE = 0x60021020
BLOB_B_OFF, BLOB_B = 0xc4afe0, 0x60c6c000          # header offset in main block, runtime address
BLOB_END = 0x612f1000

# 1. validator
VAL_LIST = 0x600d9800
VALUES = tuple(range(-5, 6))
REC0, N = 0x604dbbbc, 11
SIDS = (0x129, 0x77, 0x7a, 0x7d, 0xb7, 0xcf, 0x12d, 0xba, 0xbe, 0xc2, 0xc6)
STOCK_LIST = 0x604d8dae

# 2. GUI labels
LABEL_LIST = 0x612dcd18
LABEL_STR = {5: 0x611afc1f, 4: 0x611afc1c, 3: 0x611afc19, 2: 0x611afc16, 1: 0x611afc13,
             0: 0x611afc11, -1: 0x611afc0e, -2: 0x611afc0b, -3: 0x611afc08, -4: 0x611afc05,
             -5: 0x611afc02}
VALREC = (0x611bb728, 0x61270f54, 0x6127f640)
OLD_LISTS = (0x611b6b00, 0x6126c168, 0x6127a854)

# 3. ramp low end
RAMP = 0x6053ca9c
PAIRS = 0x600d9860
PAIR_VALUES = ((0, 0), (75, 75), (150, 150))

# 4. index stub
STUB = 0x600d98a0
STUB_BYTES = bytes.fromhex(
    "fa480607" "12" "aafe" "c205" "2a05" "89"           # movbu (1798,a0),d2; extb d2; cmp -2,d2; bge +5; add 5,d2; mov d2,d1
    "00" "19" "a1" "c308" "800a" "a1" "c203" "84"       # clr d0; exth d1; cmp d0,d1; ble +8; mov 10,d0; cmp d0,d1; bge +3; mov d1,d0
    "fcdcf1e23d60" "f0f4")                              # mov 0x603de2f1,a0; jmp (a0)
HOOK, HOOK_STOCK = 0x603de2e6, bytes.fromhex("1900a1c308800aa1c20384")
HOOK_BYTES = bytes.fromhex("fcdea0980d60" "f0f6" "cbcbcb")  # mov 0x600d98a0,a2; jmp (a2); nop x3


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_labels(gui):
    o = lambda a: a - BLOB_B  # noqa: E731
    check(set(gui[o(LABEL_LIST):o(LABEL_LIST) + 160]) == {0xff}, "label list space at %#x not free" % LABEL_LIST)
    for k in range(len(VALUES) - 1, -1, -1):
        v = VALUES[k]
        struct.pack_into('<iHHI', gui, o(LABEL_LIST) + 12 * (len(VALUES) - 1 - k),
                         v, 6 if v == 0 else 5, 0, LABEL_STR[v])
    for vr, lp in zip(VALREC, OLD_LISTS):
        v, t, f, c = struct.unpack('<IHHI', gui[o(vr):o(vr) + 12])
        check(v == lp and t == 5 and f == 0, "value record %#x differs from stock" % vr)
        struct.pack_into('<I', gui, o(vr), LABEL_LIST)


def patch(main):
    m = bytearray(main)
    o = lambda a: a - BASE  # noqa: E731

    # 1. validator list
    check(set(m[o(VAL_LIST):o(VAL_LIST) + 32]) == {0xff}, "list space at %#x not free" % VAL_LIST)
    for i in range(N):
        a = REC0 + i * 20
        sid, attr, lst, lst2, nbytes, elem, unk, typ, unk2 = struct.unpack('<HHIIHHBBH', m[o(a):o(a) + 20])
        check(sid == SIDS[i] and lst == STOCK_LIST and nbytes == 10 and elem == 2 and typ == 4,
              "record %d at %#x differs from stock" % (i, a))
        struct.pack_into('<I', m, o(a) + 4, VAL_LIST)
        struct.pack_into('<H', m, o(a) + 12, 2 * len(VALUES))
    struct.pack_into('<%dh' % len(VALUES), m, o(VAL_LIST), *VALUES)

    # 3. ramp low end
    for k, (x, y) in enumerate(PAIR_VALUES):
        entry = struct.unpack('<I', m[o(RAMP) + 4 * k:o(RAMP) + 4 * k + 4])[0]
        check(entry == 0x6051b2b2 + 4 * k, "ramp entry %d differs from stock" % k)
        struct.pack_into('<I', m, o(RAMP) + 4 * k, PAIRS + 4 * k)
        struct.pack_into('<HH', m, o(PAIRS) + 4 * k, x, y)
    check(set(m[o(PAIRS) + 12:o(PAIRS) + 24]) == {0xff}, "pair space not free")

    # 4. hook + stub
    check(bytes(m[o(HOOK):o(HOOK) + len(HOOK_STOCK)]) == HOOK_STOCK, "hook site at %#x differs from stock" % HOOK)
    check(set(m[o(STUB):o(STUB) + 0x40]) == {0xff}, "stub space at %#x not free" % STUB)
    m[o(HOOK):o(HOOK) + len(HOOK_BYTES)] = HOOK_BYTES
    m[o(STUB):o(STUB) + len(STUB_BYTES)] = STUB_BYTES

    # 2. GUI labels (blob B)
    check(bytes(m[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    patch_labels(gui)
    c = olycompress.pack(bytes(gui))
    check(len(c) <= o(BLOB_END) - (BLOB_B_OFF + 32), "recompressed blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(gui), "recompressed blob B does not decode")
    print("  saturation -5..+5: %d validator records, labels %d entries, ramp low end + index stub"
          % (N, len(VALUES)))
    print("  blob B %#x -> %#x" % (csz, len(c)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390
          and b0["info"]["flags"] == 0x100, "first block is not the E-M1 III main code block")
    new_main = patch(b0["plain"])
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
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                   struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
