#!/usr/bin/env python3
"""Curve-only monochrome probe on the known-good Grainy Film I/II entries.

  python3 tools/patch_grainy_probe.py IN.BIN OUT.BIN [--version 0x1807]

Official OM System 1.6 only:

  OLY_E_139_1600_0000_0000.BIN
  SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

Grainy Film I/II are already visible, already monochrome and already use the
proven grain chain (secondary dispatch 0x603845c1). This probe changes only the
two tone-curve handler words, so the mono chain, toning, colour params,
coefficients, GUI, language and all counts are untouched.

  Grainy Film I  (0x01010068) curve slot 95  -> 0x603df36e (Bleach Bypass I curve)
  Grainy Film II (0x01020068) curve slot 107 -> 0x603df2c7 (Dramatic Tone curve)

The earlier Vintage extreme probe proved that this kind of curve-handler swap
is live and safe on a well-behaved filter. Using Grainy avoids the fragile
Watercolor pass handling and avoids changing any chain handler.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_art_clones as pac  # noqa: E402

BASE = modcore.BASE
CURVE = pac.CURVE_TABLE
CURVE_COUNT = pac.CURVE_COUNT
PRIM = pac.PRIM_CHAIN_TABLE
PRIM_COUNT = pac.PRIM_CHAIN_COUNT
SEC = pac.SEC_CHAIN_TABLE
SEC_COUNT = pac.SEC_CHAIN_COUNT
SEC_UPPER = 0x0102007b                 # stock upper bound; deliberately unchanged

GRAINY_CHAIN = 0x603845c1
GRAINY_CURVES = (0x603df256, 0x603df2ae)
TARGETS = (
    (0x01010068, "Grainy Film I", 0x603df36e),
    (0x01020068, "Grainy Film II", 0x603df2c7),
)


def check(cond, msg):
    if not cond:
        sys.exit("patch_grainy_probe: " + msg)


def off(a):
    return a - BASE


def key_of(code, variant):
    return 0x01000000 | (variant << 16) | code


def patch_main(main):
    m = bytearray(main)
    before_curve = pac.table_at(m, CURVE, CURVE_COUNT)
    before_sec = pac.table_at(m, SEC, SEC_COUNT)
    before_prim = pac.table_at(m, PRIM, PRIM_COUNT)
    curve = list(before_curve)

    for key, label, new_curve in TARGETS:
        resid = (key - 11) & 0xffffffff
        slot, found = pac.probe_slot(curve, resid, CURVE_COUNT)
        check(found and curve[slot][1] in GRAINY_CURVES,
              "%s curve slot was not the expected Grainy handler" % label)
        check(pac.chain_dispatch(before_sec, before_prim, key, SEC_UPPER) ==
              GRAINY_CHAIN, "%s did not use the stock grain chain" % label)
        curve[slot] = (resid, new_curve)
        print("  %s curve slot %3d -> %#010x" % (label, slot, new_curve))

    for i, (k, h) in enumerate(curve):
        struct.pack_into("<II", m, off(CURVE) + 8 * i, k, h)

    after_curve = pac.table_at(m, CURVE, CURVE_COUNT)
    after_sec = pac.table_at(m, SEC, SEC_COUNT)
    after_prim = pac.table_at(m, PRIM, PRIM_COUNT)
    for tbl, count, name in ((after_curve, CURVE_COUNT, "curve"),
                             (after_sec, SEC_COUNT, "secondary"),
                             (after_prim, PRIM_COUNT, "primary")):
        check(sum(1 for k, _h in tbl if k == 0) >= 1,
              "%s hash lost its zero miss slot" % name)

    allowed = {key for key, _label, _curve in TARGETS}
    keys = {key_of(v, c) for v in range(4) for c in range(0x59, 0x80)}
    for tab, shift in ((before_curve, 11), (after_curve, 11),
                       (before_sec, 0x01010067), (after_sec, 0x01010067),
                       (before_prim, 11), (after_prim, 11)):
        for k, _h in tab:
            if k:
                keys.add((k + shift) & 0xffffffff)
    changed = set()
    for key in sorted(keys):
        old = (pac.lookup(before_curve, (key - 11) & 0xffffffff, CURVE_COUNT),
               pac.chain_dispatch(before_sec, before_prim, key, SEC_UPPER))
        new = (pac.lookup(after_curve, (key - 11) & 0xffffffff, CURVE_COUNT),
               pac.chain_dispatch(after_sec, after_prim, key, SEC_UPPER))
        if old != new:
            check(key in allowed,
                  "stock dispatch changed for %#010x: %r -> %r" % (key, old, new))
            changed.add(key)
    check(changed == allowed, "expected two changed keys, got %r" %
          [hex(x) for x in sorted(changed)])
    for key, _label, new_curve in TARGETS:
        got = pac.lookup(after_curve, (key - 11) & 0xffffffff, CURVE_COUNT)
        check(got == new_curve, "curve did not round-trip for %#010x" % key)
        check(pac.chain_dispatch(after_sec, after_prim, key, SEC_UPPER) ==
              GRAINY_CHAIN, "chain changed for %#010x" % key)
    print("  dispatch self-check: %d keys, %d intended changes, stock unchanged" %
          (len(keys), len(changed)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x1807

    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256,
          "input is not the official OM System E-M1 III 1.6 firmware (%s)" %
          modcore.STOCK_NAME)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")

    plains = [b["plain"] for b in blocks]
    print("Grainy monochrome curve probe:")
    plains[0] = bytearray(patch_main(plains[0]))

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again),
          "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" %
          (dst, hashlib.sha256(out).hexdigest(), ver))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
