#!/usr/bin/env python3
"""HSL editor on a Button Function entry (EXPERIMENTAL, NOT CAMERA-TESTED).

  python3 tools/patch_hsl_button.py IN.BIN OUT.BIN [--version 0x17xx]

Adds "HSL Editor" (button-function code 284, an unassigned stock code) to the
Button Function picker.  A press toggles the OSD editor's OPEN flag at
0x600d5f00, which the draw hook of tools/patch_osd_editor.py reads.  Code 284
is in no stock button list, so no working assignment is replaced.

The infrastructure (validator lists, function row, action jump) is the one
proven by tools/patch_picture_mode_button.py; this tool reuses its constants.

Patched (runtime addresses):
  main block
    0x600d6100  new 39-entry Button Function validator list (stock 38 + 284)
    0x600d6180  MN103 stub: OPEN ^= 1
    0x600d61e0  ASCII label "HSL Editor" (type-1 label)
    0x600d6320  new 40-entry validator list for the special button record
    0x604db608..0x604db734  16 full-button validator records -> new list
    0x604db748  special validator record -> new list
  GUI blob B
    0x60f2350c  code 284's function row: action 29 -> 99
    0x60f37e64  action 99 press jump -> the stub
    0x611d8a64 / 0x61296124 / 0x61295f20 / 0x6129649c  labels
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_picture_mode_button as pmb  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF, BLOB_END = 0x60c6c000, 0xc4afe0, 0x612f1000
LIST_AT, STUB_AT, STR_AT, SPECIAL_AT = 0x600d6100, 0x600d6180, 0x600d61e0, 0x600d6320
FREE = ((0x600d6100, 0x600d61f0), (0x600d62e0, 0x600d6380))
OPEN = 0x600d5f00
EMPTY_UNIT = 8

SRC = """mov (open),d0
cmp 1,d0
beq off
mov 1,d0
mov d0,(open)
jmp back
off:
clr d0
mov d0,(open)
jmp back"""


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_main(main):
    import patch_aspect
    m = bytearray(main)
    new_list = pmb.STOCK_FULL[:-1] + [pmb.BUTTON_CODE, 3200]
    special = [pmb.SPECIAL_PREFIX] + new_list
    label = b"HSL Editor\0"

    for lo, hi in FREE:
        check(set(m[off(lo):off(hi)]) == {0xff}, "free area %#x..%#x is not 0xff" % (lo, hi))
    check(set(m[off(SPECIAL_AT):off(SPECIAL_AT) + 2 * len(special)]) == {0xff},
          "special list area is not 0xff")

    for rec in pmb.FULL_RECS:
        sid, fl, lp, ap, nb, el = struct.unpack_from("<HHIIHH", m, off(rec))
        check((fl, nb, el) == (0x80, 76, 2), "full-button record %#x differs" % rec)
        check(list(struct.unpack_from("<38H", m, off(lp))) == pmb.STOCK_FULL,
              "stock list behind record %#x differs" % rec)
    sid, fl, lp, ap, nb, el = struct.unpack_from("<HHIIHH", m, off(pmb.SPECIAL_REC))
    check((sid, fl, nb, el) == (pmb.SPECIAL_SID, 0x80, 78, 2), "special record differs")
    check(list(struct.unpack_from("<39H", m, off(lp))) == [pmb.SPECIAL_PREFIX] + pmb.STOCK_FULL,
          "stock special list differs")

    m[off(LIST_AT):off(LIST_AT) + 2 * len(new_list)] = struct.pack("<%dH" % len(new_list), *new_list)
    m[off(SPECIAL_AT):off(SPECIAL_AT) + 2 * len(special)] = struct.pack("<%dH" % len(special), *special)

    if os.environ.get("MN10300_BIN"):
        stub = patch_aspect.assemble_syms(SRC, STUB_AT, {"open": OPEN, "back": pmb.BACK})
    else:
        stub = STUB
    m[off(STUB_AT):off(STUB_AT) + len(stub)] = stub
    m[off(STR_AT):off(STR_AT) + len(label)] = label

    for rec in pmb.FULL_RECS:
        struct.pack_into("<I", m, off(rec) + 4, LIST_AT)
        struct.pack_into("<H", m, off(rec) + 12, 2 * len(new_list))
    struct.pack_into("<I", m, off(pmb.SPECIAL_REC) + 4, SPECIAL_AT)
    struct.pack_into("<H", m, off(pmb.SPECIAL_REC) + 12, 2 * len(special))

    gui = olycompress.unpack(m, BLOB_B_OFF)
    edits = []
    for a, stock, _new in pmb.LABELS:
        o = a - BLOB_B
        c, t, l = struct.unpack_from("<IHH", gui, o)
        check((c, t, l) == stock, "label entry %#x differs" % a)
        edits.append((o + 4, struct.pack("<HHI", 1, EMPTY_UNIT, STR_AT)))
    row = pmb.FUNC_ROW - BLOB_B
    check(struct.unpack_from("<3I", gui, row) == pmb.STOCK_ROW, "code 284 function row differs")
    edits.append((row + 8, struct.pack("<I", pmb.ACTION)))
    j = pmb.JUMP_TABLE - BLOB_B
    check(struct.unpack_from("<I", gui, j)[0] == pmb.STOCK_JUMP, "action 99 jump entry differs")
    edits.append((j, struct.pack("<I", STUB_AT)))
    m = olycompress.edit_blob(m, BLOB_B_OFF, edits)
    print("  button code 284 -> HSL Editor stub %#x; blob B edited in place (%d runs)" % (STUB_AT, len(edits)))
    return bytes(m)


STUB = bytes.fromhex("fca4005f0d60")   # placeholder, replaced when MN10300_BIN is set


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch_main(blocks[0]["plain"])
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
    print("wrote %s  sha256 %s  version %#06x" % (
        dst, hashlib.sha256(out).hexdigest(), struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
