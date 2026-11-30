#!/usr/bin/env python3
"""Curve-only diagnostic on Vintage I/II (official 1.6 only).

  python3 tools/patch_vintage_probe.py IN.BIN OUT.BIN \
      [--extreme | --mode default|extreme] [--version 0x1805|0x1806]

Watercolor is a poor test bed: its curve handler is conditional on pass 0x601
and sub-modes 0x100/0x40, and a full Watercolor probe crashed on capture and
corrupted gallery/live-view state. Vintage I/II are reported to work normally
on the camera, so they are a safer place to test whether a curve-handler swap
is live and harmless.

  default
    Vintage I  (0x01010079) curve slot 12 -> 0x603df36e (Silver Veil curve)
    Vintage II (0x01020079) curve slot 13 -> 0x603df2c7 (Noir Grain curve)

  --extreme (0x1806)
    Vintage I  -> 0x603df23b (Pale&Light I curve: lifted blacks, very washed)
    Vintage II -> 0x603df232 (Pop Art I curve: strong S-curve)

The default probe was camera-tested: Vintage I/II captured and played back
normally, but the subtle curve change was not obvious. The extreme variant
makes the effect unmistakable. Chains, colour parameters, coefficients, GUI,
language and all counts are untouched. Only two curve-handler words change.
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
SEC_UPPER = 0x0102007b                 # stock upper bound

VINTAGE_CHAIN = 0x60384d63
VINTAGE_CURVES = (0x603df34a, 0x603df353)
DEFAULT_VERSION = 0x1805
EXTREME_VERSION = 0x1806
DEFAULT_TARGETS = (
    (0x01010079, "Vintage I", 0x603df36e),
    (0x01020079, "Vintage II", 0x603df2c7),
)
EXTREME_TARGETS = (
    (0x01010079, "Vintage I", 0x603df23b),
    (0x01020079, "Vintage II", 0x603df232),
)


def targets(mode):
    if mode == "default":
        return DEFAULT_TARGETS
    if mode == "extreme":
        return EXTREME_TARGETS
    sys.exit("patch_vintage_probe: unknown mode %r" % mode)


def check(cond, msg):
    if not cond:
        sys.exit("patch_vintage_probe: " + msg)


def off(a):
    return a - BASE


def key_of(code, variant):
    return 0x01000000 | (variant << 16) | code


def patch_main(main, mode):
    selected = targets(mode)
    m = bytearray(main)
    before_curve = pac.table_at(m, CURVE, CURVE_COUNT)
    before_sec = pac.table_at(m, SEC, SEC_COUNT)
    before_prim = pac.table_at(m, PRIM, PRIM_COUNT)
    curve = list(before_curve)

    for key, label, new_curve in selected:
        resid = (key - 11) & 0xffffffff
        slot, found = pac.probe_slot(curve, resid, CURVE_COUNT)
        check(found and curve[slot][1] in VINTAGE_CURVES,
              "%s curve slot was not the expected Vintage handler" % label)
        curve[slot] = (resid, new_curve)
        chain_resid = resid
        chain_slot, chain_found = pac.probe_slot(before_prim, chain_resid, PRIM_COUNT)
        check(chain_found and before_prim[chain_slot][1] == VINTAGE_CHAIN,
              "%s primary chain slot was not the Vintage handler" % label)
        print("  %s curve slot %2d -> %#010x" % (label, slot, new_curve))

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

    allowed = {key for key, _label, _curve in selected}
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
    for key, _label, new_curve in selected:
        got = pac.lookup(after_curve, (key - 11) & 0xffffffff, CURVE_COUNT)
        check(got == new_curve, "curve did not round-trip for %#010x" % key)
    print("  dispatch self-check: %d keys, %d intended changes, stock unchanged" %
          (len(keys), len(changed)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    mode = "extreme" if "--extreme" in argv else "default"
    if "--mode" in argv:
        mode = argv[argv.index("--mode") + 1]
    default_ver = EXTREME_VERSION if mode == "extreme" else DEFAULT_VERSION
    ver = (int(argv[argv.index("--version") + 1], 0)
           if "--version" in argv else default_ver)

    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256,
          "input is not the official OM System E-M1 III 1.6 firmware (%s)" %
          modcore.STOCK_NAME)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")

    plains = [b["plain"] for b in blocks]
    print("Vintage %s curve probe:" % mode)
    plains[0] = bytearray(patch_main(plains[0], mode))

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
