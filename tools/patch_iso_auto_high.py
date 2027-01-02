#!/usr/bin/env python3
"""ISO-Auto Upper Limit up to 25600 (E-M1 Mark III 1.6).

  python3 tools/patch_iso_auto_high.py IN.BIN OUT.BIN [--version 0x17xx]

ISO-Auto Set offers a 200..6400 value list through setting records 0x68b (still Upper Limit) and
0x68c (movie Upper Limit) at 0x604dbf90 + 20 x k. The record count is part of the validator, so the
list cannot simply be grown in place: the 16 values at 0x604d90e2 are followed by other settings.
The picker already labels 12800 and 25600 in each column
(blob B, 0x61268cb8 / 0x61268dc0, descriptors 0x61268f6c / 0x61268f8c; at least 22 rows each); only
the setting values are missing. This patch copies the current Upper Limit values and numbers to a free area, appends
0xc00 (12800) and 0xd00 (25600), and repoints both records there.

No exposure-code patch is needed: the ISO-Auto base 0x60433c7e already caps its result at 0xd00.
Default (0x68d / 0x68e) is deliberately left alone; its clamps still stop at 0xb00 (6400).
Works on stock firmware and on top of tools/patch_iso_auto_low.py (the low values are preserved).
Camera-tested on 1.6 by the owner: 12800/25600 are selectable and ISO-Auto reaches them.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
RECS = ((0x604dbf90, 0x68b), (0x604dbfa4, 0x68c))
STOCK_REC = (0x604d90e2, 0x604b0534, 32)
LOW_REC = (0x600d9280, 0x600d92c0, 42)
NEW_LIST, NEW_NUMS = 0x600d9320, 0x600d9360
EXTRA = [(0xc00, 12800), (0xd00, 25600)]
GUI_LISTS = (0x61268cb8, 0x61268dc0)
GUI_DESCS = (0x61268f6c, 0x61268f8c)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def check_gui(img):
    """The picker must already label the values we are about to make selectable."""
    for d in GUI_DESCS:
        n1, n2 = struct.unpack_from("<HH", img, off(d) + 10)
        check(n1 >= 22 and n2 >= 22, "ISO-Auto picker at %#x has too few rows" % d)
        p1, p2 = struct.unpack_from("<II", img, off(d) + 20)
        for a, n in ((p1, n1), (p2, n2)):
            vals = [struct.unpack_from("<I", img, off(a) + 12 * k)[0] for k in range(n)]
            check(12800 in vals and 25600 in vals, "ISO-Auto picker at %#x lacks 12800/25600" % a)


def patch_at(m, base):
    o = lambda a: a - base  # noqa: E731
    states = []
    for rec, sid0 in RECS:
        sid, fl, vp, np, n, sz = struct.unpack_from("<HHIIHH", m, o(rec))
        check((sid, fl, sz) == (sid0, 0x80, 2), "ISO-Auto record %#x differs" % sid0)
        check(n % 2 == 0 and n >= 32, "ISO-Auto record %#x has a bad length" % sid0)
        states.append((vp, np, n))
    if all(vp == NEW_LIST and np == NEW_NUMS for vp, np, _ in states):
        check(len(set(n for _, _, n in states)) == 1, "already-extended Upper Limit lists differ")
        count = states[0][2] // 2
        vals = struct.unpack_from("<%dH" % count, m, o(NEW_LIST))
        check(all(v in vals for v, _ in EXTRA), "extended Upper Limit list lacks 12800/25600")
        return count - len(EXTRA)
    # The L64 tool changes only the still Default record (0x68d), so still and movie Upper Limit
    # records stay stock; take their union anyway in case another build changed one of them.
    base_count = max(n // 2 for _, _, n in states)
    shown = {}
    vals = []
    for vp, np, n in states:
        check((vp, np, n) in (STOCK_REC, LOW_REC),
              "ISO-Auto Upper Limit was changed by another mod")
        count = n // 2
        old_vals = struct.unpack_from("<%dH" % count, m, o(vp))
        old_nums = struct.unpack_from("<%dI" % count, m, o(np))
        check(old_vals[-1] == 0xb00 and old_nums[-1] == 6400, "ISO-Auto Upper Limit does not end at 6400")
        for v, num in zip(old_vals, old_nums):
            check(v not in shown or shown[v] == num, "ISO-Auto Upper Limit numbers differ")
            if v not in shown:
                shown[v] = num
                vals.append(v)
    for v, num in EXTRA:
        if v not in shown:
            shown[v] = num
            vals.append(v)
    nums = [shown[v] for v in vals]
    data = struct.pack("<%dH" % len(vals), *vals)
    labels = struct.pack("<%dI" % len(nums), *nums)
    for a, blob in ((NEW_LIST, data), (NEW_NUMS, labels)):
        check(set(m[o(a):o(a) + len(blob)]) == {0xff}, "free space at %#x not empty" % a)
    m[o(NEW_LIST):o(NEW_LIST) + len(data)] = data
    m[o(NEW_NUMS):o(NEW_NUMS) + len(labels)] = labels
    for rec, _ in RECS:
        struct.pack_into("<I", m, o(rec) + 4, NEW_LIST)
        struct.pack_into("<I", m, o(rec) + 8, NEW_NUMS)
        struct.pack_into("<H", m, o(rec) + 12, len(data))
    return base_count


def patch(main):
    m = bytearray(main)
    n = patch_at(m, BASE)
    print("  ISO-Auto Upper Limit %d -> %d values (%d..25600)" % (n, n + len(EXTRA), 200))
    return bytes(m)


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
