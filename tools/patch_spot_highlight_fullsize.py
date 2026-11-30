#!/usr/bin/env python3
"""Make Spot Highlight's metering sample full-frame (EXPERIMENTAL).

  python3 tools/patch_spot_highlight_fullsize.py IN.BIN OUT.BIN [--version 0x1f01]

Static analysis of stock 1.6:

  API Spot Highlight -> internal state 3 -> internal metering type 5
  (0x60552d54[3] = 0x60451b0a, whose first instruction is MOV 5,d0).

  Type 5's category stub is 0x6054bb28[5] = 0x6042c663:
      6042c663  MOV 2,d2   ; category 2
      6042c665  MOV 1,d0   ; extra debug print
      6042c667  ...
  Category 2 uses geometry row 0x6054b4e8 (0x22 x 0x1a spot, /3).

  This tool repoints only that type-5 entry at the existing category-5 stub:
      6042c647  MOV 5,d2   ; category 5
      6042c649  BRA 0x6042c67b
  Category 5 uses the existing full-frame row 0x6054b518
  (hs=0x006c, vs=0x0032, hw=0x1458, vw=0x0f48) and adjustment handler
  0x6042cf07 (debug print only, no division).

Only one byte changes in stock 1.6: the low byte of the type-5 pointer at
runtime 0x6054bb3c (file offset 0x52ab1c) goes from 0x63 to 0x47. The visual
spot circle / AEL overlay is not touched; this changes the exposure engine's
sampling geometry only.

Camera-tested result: no behavioral change in any metering mode. This entry is
not on the active Spot Highlight path and the patch must not be used as a fix.
It is kept only as a negative result.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
STOCK_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"

STATE_TABLE = 0x60552d54       # internal state -> type-setter stub
STATE_SPOT_HL = 3              # Spot Highlight state -> type 5
TYPE_TABLE = 0x6054bb28        # internal type -> category stub
TYPE_SPOT_HL = 5
CAT5_STUB = 0x6042c647         # MOV 5,d2
STOCK_STUB = 0x6042c663        # MOV 2,d2 + debug print
CAT_TABLE = 0x6054bb64         # category -> adjustment handler
CAT5_ROW = 0x6054b518          # full-frame hs/vs/hw/vw row
CAT5_HANDLER = 0x6042cf07      # no-division handler


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(addr):
    return addr - BASE


def patch_main(main):
    m = bytearray(main)

    # Confirm the internal chain this build relies on.
    state_stub = struct.unpack_from("<I", m, off(STATE_TABLE + 4 * STATE_SPOT_HL))[0]
    check(state_stub == 0x60451b0a, "Spot Highlight state table entry differs")
    check(bytes(m[off(state_stub):off(state_stub) + 2]) == b"\x80\x05",
          "state 3 does not select internal type 5")

    entry_addr = TYPE_TABLE + 4 * TYPE_SPOT_HL
    entry = struct.unpack_from("<I", m, off(entry_addr))[0]
    check(entry == STOCK_STUB, "type-5 category stub is not the stock category-2 stub")
    check(bytes(m[off(STOCK_STUB):off(STOCK_STUB) + 2]) == b"\x8a\x02",
          "stock type-5 stub does not set category 2")
    check(bytes(m[off(CAT5_STUB):off(CAT5_STUB) + 2]) == b"\x8a\x05",
          "category-5 stub does not set category 5")

    check(struct.unpack_from("<4H", m, off(CAT5_ROW)) == (0x006c, 0x0032, 0x1458, 0x0f48),
          "category-5 geometry is not the full-frame row")
    check(struct.unpack_from("<I", m, off(CAT_TABLE + 4 * 5))[0] == CAT5_HANDLER,
          "category-5 adjustment handler differs")

    struct.pack_into("<I", m, off(entry_addr), CAT5_STUB)

    diffs = [i + BASE for i, (a, b) in enumerate(zip(main, m)) if a != b]
    check(diffs == [entry_addr], "expected exactly one changed byte at %#x" % entry_addr)
    print("  internal Spot Highlight (type 5): category 2 -> category 5")
    print("  %#x: %02x -> %02x (pointer %#x -> %#x)" %
          (entry_addr, main[off(entry_addr)], m[off(entry_addr)], STOCK_STUB, CAT5_STUB))
    print("  category 5 = full-frame 5208x3912 row, no-division handler")
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == STOCK_SHA256,
          "input is not the official E-M1 Mark III 1.6 firmware")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    plains[0] = patch_main(plains[0])

    ver = None
    if "--version" in argv:
        i = argv.index("--version")
        check(i + 1 < len(argv), "--version needs a value")
        ver = int(argv[i + 1], 0)

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))

    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    shown = struct.unpack_from("<H", again[0]["head"], 16)[0]
    print("wrote %s  sha256 %s  version %#06x" %
          (dst, hashlib.sha256(out).hexdigest(), shown))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
