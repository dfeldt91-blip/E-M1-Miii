#!/usr/bin/env python3
"""DIAGNOSTIC: force the full-area metering flag while preserving the mode.

  python3 tools/patch_full_area_highlight.py IN.BIN OUT.BIN [--version 0x1f03]

The writer for control_cam+0x9c (`force_full_area_metering`) is:

  60456805  c9 16  BNE 0x6045681b     ; only classifier d2=1 or 2
  60456807  90 6c  MOV 108,a0
  60456809  f1 78  ADD a2,a0
  6045680b  70     MOV (a0),d0
  6045680c  a0 01  CMP 1,d0           ; also needs word(P+108)==1
  6045680e  c9 0d  BNE 0x6045681b
  60456810  80 02  MOV 2,d0
  60456812  f8 10 08  MOV d0,(8,a0)   ; P+116 = 2
  60456815  80 01  MOV 1,d0
  60456817  fa 12 9c 00  MOV d0,(156,a2)  ; P+156 = 1

This patch bypasses both gates but keeps the desired metering-mode argument
d0=(4,SP) that is forwarded to 0x6043bef6 at 0x60456831..0x60456836. So the
user's Highlight selection is not overwritten; only the full-area flag is
forced on.

Patches:
  0x60456805  c9 16        -> ca 02        (BRA 0x60456807)
  0x6045680b  70 a0 01 c9 0d -> 80 01 60 ca 02
                                  MOV 1,d0; MOV d0,(a0); BRA 0x60456810

This is global: every invocation of this writer sets P+108=1, P+116=2 and
P+156=1. It is not gated to Spot Highlight because the exact API-3 predicate at
writer entry is not proven. It is a diagnostic build to test whether
force_full_area_metering changes Spot Highlight from spot to full frame.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
STOCK_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"

GATE = 0x60456805
ARGS = 0x6045680b
WRITER = 0x60456817
FORWARD = 0x60456831

STOCK_GATE = b"\xc9\x16"
NEW_GATE = b"\xca\x02"
STOCK_ARGS = b"\x70\xa0\x01\xc9\x0d"
NEW_ARGS = b"\x80\x01\x60\xca\x02"


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(addr):
    return addr - BASE


def patch_main(main):
    m = bytearray(main)

    check(bytes(m[off(GATE):off(GATE) + 2]) == STOCK_GATE,
          "0x60456805 is not the expected classifier gate")
    check(bytes(m[off(ARGS):off(ARGS) + 5]) == STOCK_ARGS,
          "0x6045680b is not the expected P+108 gate")
    check(bytes(m[off(WRITER):off(WRITER) + 4]) == b"\xfa\x12\x9c\x00",
          "0x60456817 is not MOV d0,(156,a2)")
    check(bytes(m[off(FORWARD):off(FORWARD) + 2]) == b"\x58\x04",
          "0x60456831 does not reload the desired mode argument")

    m[off(GATE):off(GATE) + 2] = NEW_GATE
    m[off(ARGS):off(ARGS) + 5] = NEW_ARGS

    expected = [GATE, GATE + 1, ARGS, ARGS + 1, ARGS + 2, ARGS + 3, ARGS + 4]
    diffs = [i + BASE for i, (a, b) in enumerate(zip(main, m)) if a != b]
    check(diffs == expected, "unexpected byte changes: %s" % [hex(x) for x in diffs])

    print("  %#x: %s -> %s (BNE classifier gate -> BRA)" %
          (GATE, STOCK_GATE.hex(' '), NEW_GATE.hex(' ')))
    print("  %#x: %s -> %s (force P+108=1, keep P+116=2 setup)" %
          (ARGS, STOCK_ARGS.hex(' '), NEW_ARGS.hex(' ')))
    print("  writer %#x now always sets force_full_area_metering=1" % WRITER)
    print("  desired mode argument at [4,SP] is still forwarded unchanged")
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
    print("wrote %s  sha256 %s  version %#06x" %
          (dst, hashlib.sha256(out).hexdigest(),
           struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
