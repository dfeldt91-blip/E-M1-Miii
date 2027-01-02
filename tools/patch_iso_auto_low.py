#!/usr/bin/env python3
"""ISO-Auto down to L64 (E-M1 Mark III 1.6).

  python3 tools/patch_iso_auto_low.py IN.BIN OUT.BIN [--version 0x17xx]

ISO values are APEX Sv x 256: ISO 100 = 0x500, 1/3 EV = 0x55 (L64 0x455, L80 0x4aa, 100 0x500, 125
0x555, 160 0x5aa, 200 0x600 ... 6400 0xb00). ISO-Auto Set (menu "Upper Limit / Default") uses settings
0x68b MODE_ISO_LIMITER_STILL (upper limit) and 0x68d MODE_ISO_STANDARD_STILL (default; ISO-Auto
starts there and only rises), movie 0x68c / 0x68e. Their setting records (0x604dbf90 + 20 x k, {u16
id, u16 0x80, u32 values, u32 shown numbers, u16 bytes, u16 2, u32}) share the 16-value list 0x604d90e2
(0x600..0xb00) and the menu's numbers 0x604b0534 (u32 200, 250 .. 6400). 0x602ccac7.. keeps default <= upper limit. The exposure code clamps the ISO-Auto
values to 0x600..0xb00 at 0x604372ca (six per-mode copies 0x62167ed4..) and 0x60434633.

0x68d (stills Default) gets its own 21-value list at 0x600d9280: L64 L80 100 125 160, then 200..6400,
and its own number list at 0x600d92c0 (64 80 100 125 160 200 .. 6400). The Default menu labels come
from a separate GUI table in blob B (0x61268dc0, 22 rows 25600..200, 12-byte records {u32 shown ISO,
u16 type=5, u16 field=0, u32 string pointer}); descriptors 0x61268f6c / 0x61268f8c point to it at
+24 with the count at +12. The stock table has no rows below 200, so new rows for L160..L64 are
written at 0x600d9400 with their strings at 0x600d9560, and both descriptors are repointed to it
(count 27). Upper Limit (0x68b / table 0x61268cb8 / count +10) stays on its stock 200..6400 list.

Setting 0xac (172, MODE_ISO_STANDARD) is the value the still AE input builder copies into property
0x9a9a index 0. Its stock allowed list at 0x604d90b6 starts at 0x600 (200), so selecting L64..L160 for
0x68d was clamped back to 200 before reaching AE. It gets a 27-value list at 0x600d9580 (L64..L160,
then stock 200..25600) and a 27-number list at 0x600dbc00; setting 0x70 (MODE_ISO_LIMITER) keeps the
stock list.

The exposure clamps' lower bound 0x600 -> 0x455, and the ISO-Auto base 0x60433c7e floor 0x600 -> 0x455
fallback. Its template case 0xa200 (the lower-limit field used in M) is redirected from the bare floor
to the 0xa000 Default path (0x60433ccc), so M uses Default too. No Default==200 special case is
installed: selecting L64..L160 sets the floor explicitly and selecting 200 keeps ISO 200 as the floor.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import modcore  # noqa: E402

BASE = 0x60021020
REC_DEFAULT = 0x604dbfb8
REC_LIMIT = 0x604dbf90
STOCK_LIST = 0x604d90e2
STOCK_VALUES = [0x600 + 0x55 * k + (k // 3) for k in range(16)]
NEW_LIST = 0x600d9280
STOCK_NUMS, NEW_NUMS = 0x604b0534, 0x600d92c0
NUMS = [64, 80, 100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000,
        5000, 6400]
LOW = [0x455, 0x4aa, 0x500, 0x555, 0x5aa]
# ISO-Auto base Sv 0x60433c7e (AE input struct copy 0x62167ddc: +24 iso_limiter, +26 iso_standard =
# Default): floor d3 = 0x600 (0x45c in another state); case 0xa000 / 0xa100 take Default (0 -> floor),
# 0x9f00 the upper limit; the result is clamped to floor..0xd00.
FLOOR = (0x60433c88, "2f0006", "2f5504")    # mov 0x600,d3 -> mov 0x455,d3
M_FLOOR = (0x60433cbb, "c848", "c811")      # 0xa200: beq floor -> beq 0xa000 (Default) path
CLAMPS = [  # (address, stock bytes, new bytes)
    (0x604372ca, "fac80006", "fac85504"),   # cmp 0x600,d0 -> cmp 0x455,d0
    (0x604372d0, "2e0006", "2e5504"),       # mov 0x600,d2 -> mov 0x455,d2
    (0x60434633, "fac80006", "fac85504"),
    (0x60434639, "2c0006", "2c5504"),       # mov 0x600,d0 -> mov 0x455,d0
]
# GUI label tables (blob B): descriptor fields +0x0a/+0x0c are the Upper Limit / Default counts,
# +0x14/+0x18 their tables. Each table record is {u32 shown ISO, u16 type 5, u16 0, u32 char *}.
GUI_DESCS = (0x61268f6c, 0x61268f8c)
GUI_UPPER_TABLE = 0x61268cb8
GUI_DEFAULT_TABLE = 0x61268dc0
GUI_TABLE = (0x600d9400, 0x600d9560)          # new Default table (27 x 12 B), then its strings
GUI_NUMS = [25600, 20000, 16000, 12800, 10000, 8000, 6400, 5000, 4000, 3200, 2500, 2000, 1600, 1250,
             1000, 800, 640, 500, 400, 320, 250, 200]
LOW_LABELS = ((160, b"L160"), (125, b"L125"), (100, b"L100"), (80, b"L80"), (64, b"L64"))
# Setting 0xac (172, MODE_ISO_STANDARD): the stock list is 22 values 0x600..0xd00. Its extended list
# keeps the full stock range so Upper Limit / other AE uses are unchanged.
REC_STD = 0x604dbf7c
STD_STOCK_LIST = 0x604d90b6
STD_STOCK_NUMS = 0x604b04dc
NEW_STD_LIST, NEW_STD_NUMS = 0x600d9580, 0x600dbc00
STD_VALUES = [0x600 + 0x55 * k + (k // 3) for k in range(22)]
STD_NUMS = [64, 80, 100, 125, 160, 200, 250, 320, 400, 500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200,
             4000, 5000, 6400, 8000, 10000, 12800, 16000, 20000, 25600]


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def patch_at(m, base):
    o = lambda a: a - base  # noqa: E731
    for a, old, nw in CLAMPS:
        old, nw = bytes.fromhex(old), bytes.fromhex(nw)
        check(bytes(m[o(a):o(a) + len(old)]) == old, "clamp at %#x differs" % a)
        m[o(a):o(a) + len(nw)] = nw
    a, old, nw = FLOOR
    check(bytes(m[o(a):o(a) + 3]) == bytes.fromhex(old), "ISO-Auto floor at %#x differs" % a)
    m[o(a):o(a) + 3] = bytes.fromhex(nw)
    a, old, nw = M_FLOOR
    check(bytes(m[o(a):o(a) + 2]) == bytes.fromhex(old), "M-mode ISO-Auto floor branch at %#x differs" % a)
    m[o(a):o(a) + 2] = bytes.fromhex(nw)
    for rec, sid0 in ((REC_DEFAULT, 0x68d), (REC_LIMIT, 0x68b)):
        sid, fl, vp, np, n, sz = struct.unpack_from("<HHIIHH", m, o(rec))
        check((sid, fl, vp, np, n, sz) == (sid0, 0x80, STOCK_LIST, STOCK_NUMS, 32, 2),
              "ISO-Auto record %#x differs" % sid0)
    check(list(struct.unpack_from("<16I", m, o(STOCK_NUMS))) == NUMS[5:], "ISO-Auto number list differs")
    vals = list(struct.unpack_from("<16H", m, o(STOCK_LIST)))
    check(vals == STOCK_VALUES, "ISO-Auto value list differs")
    # Default (0x68d): 21 values and their displayed numbers.
    new = LOW + vals
    data = struct.pack("<%dH" % len(new), *new)
    nums = struct.pack("<%dI" % len(NUMS), *NUMS)
    check(set(m[o(NEW_LIST) - 16:o(NEW_LIST) + len(data) + 16]) == {0xff}, "list area not free")
    check(set(m[o(NEW_NUMS) - 16:o(NEW_NUMS) + len(nums) + 16]) == {0xff}, "number list area not free")
    m[o(NEW_LIST):o(NEW_LIST) + len(data)] = data
    m[o(NEW_NUMS):o(NEW_NUMS) + len(nums)] = nums
    struct.pack_into("<I", m, o(REC_DEFAULT) + 4, NEW_LIST)
    struct.pack_into("<I", m, o(REC_DEFAULT) + 8, NEW_NUMS)
    struct.pack_into("<H", m, o(REC_DEFAULT) + 12, len(data))
    # Default GUI label table: the stock 22 rows plus L160, L125, L100, L80 and L64.
    table, strings = GUI_TABLE
    check(set(m[o(table):o(0x600d9600)]) == {0xff}, "GUI table area not free")
    rows = []
    for k, iso in enumerate(GUI_NUMS):
        num, typ, fld, ptr = struct.unpack_from("<IHHI", m, o(GUI_DEFAULT_TABLE) + 12 * k)
        check((num, typ, fld) == (iso, 5, 0), "ISO-Auto Default label row %d differs" % k)
        rows.append((num, typ, fld, ptr))
    pos = strings
    for iso, text in LOW_LABELS:
        text = text + b"\0"
        rows.append((iso, 5, 0, pos))
        m[o(pos):o(pos) + len(text)] = text
        pos += len(text)
    for k, (num, typ, fld, ptr) in enumerate(rows):
        struct.pack_into("<IHHI", m, o(table) + 12 * k, num, typ, fld, ptr)
    for d in GUI_DESCS:
        sid, id1, id2, id3, id4, n_up, n_def, pad = struct.unpack_from("<8H", m, o(d))
        p0, p_up, p_def, p3 = struct.unpack_from("<4I", m, o(d) + 16)
        check((n_up, n_def, p_up, p_def) == (len(GUI_NUMS), len(GUI_NUMS), GUI_UPPER_TABLE, GUI_DEFAULT_TABLE),
              "ISO-Auto descriptor at %#x differs" % d)
        struct.pack_into("<H", m, o(d) + 12, len(rows))
        struct.pack_into("<I", m, o(d) + 24, table)
    # Setting 0xac (MODE_ISO_STANDARD): allow the low ISO values in its choice list too.
    sid, fl, vp, np, n, sz = struct.unpack_from("<HHIIHH", m, o(REC_STD))
    check((sid, fl, vp, np, n, sz) == (0xac, 0x80, STD_STOCK_LIST, STD_STOCK_NUMS, 44, 2),
          "MODE_ISO_STANDARD record differs")
    check(list(struct.unpack_from("<22H", m, o(STD_STOCK_LIST))) == STD_VALUES,
          "MODE_ISO_STANDARD value list differs")
    check(list(struct.unpack_from("<22I", m, o(STD_STOCK_NUMS))) == STD_NUMS[5:],
          "MODE_ISO_STANDARD number list differs")
    std_vals = LOW + STD_VALUES
    std_data = struct.pack("<%dH" % len(std_vals), *std_vals)
    std_nums = struct.pack("<%dI" % len(STD_NUMS), *STD_NUMS)
    check(set(m[o(NEW_STD_LIST):o(NEW_STD_LIST) + len(std_data)]) == {0xff},
          "MODE_ISO_STANDARD list area not free")
    check(set(m[o(NEW_STD_NUMS):o(NEW_STD_NUMS) + len(std_nums)]) == {0xff},
          "MODE_ISO_STANDARD number area not free")
    m[o(NEW_STD_LIST):o(NEW_STD_LIST) + len(std_data)] = std_data
    m[o(NEW_STD_NUMS):o(NEW_STD_NUMS) + len(std_nums)] = std_nums
    struct.pack_into("<I", m, o(REC_STD) + 4, NEW_STD_LIST)
    struct.pack_into("<I", m, o(REC_STD) + 8, NEW_STD_NUMS)
    struct.pack_into("<H", m, o(REC_STD) + 12, len(std_data))
    return len(new), len(rows)


def patch(main):
    m = bytearray(modcore.runtime_image(main))
    n, rows = patch_at(m, BASE)
    print("  ISO-Auto Default 200 -> L64 (%d values, %d menu labels)" % (n, rows))
    return modcore.rebuild_main(main, m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch(blocks[0]["plain"])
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
