#!/usr/bin/env python3
"""Diagnostic: repurpose Watercolor I/II to test Art Filter dispatch.

  python3 tools/patch_watercolor_probe.py IN.BIN OUT.BIN \
      [--mode full|split] [--version 0x1802]

Official OM System 1.6 only:

  OLY_E_139_1600_0000_0000.BIN
  SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

GUI, language strings and menu counts are untouched: the entries keep the
stock names "Watercolor I" and "Watercolor II", which are known to be
selectable and to work on the camera.

Modes:

  full  (default, 0x1802)
    Watercolor I  -> Silver Veil curve + grain chain, default colour/coeff
    Watercolor II -> Noir Grain curve + grain chain, default colour/coeff
    Camera result: previous look retained, so the chain swap broke the rebuild.

  split (0x1803, SUPERSEDED — do not flash)
    Watercolor I  -> Silver Veil curve only; Watercolor chain/colour/coeff kept
    Watercolor II -> grain chain only; Watercolor curve/colour/coeff kept

  curve (0x1804, SUPERSEDED — do not flash)
    Watercolor I  -> Silver Veil curve only
    Watercolor II -> Noir Grain curve only
    No chain, colour or coefficient changes. Watercolor was later found to be
    fragile at startup and all other filters work, so this was replaced by the
    Vintage curve probe (tools/patch_vintage_probe.py).

Only existing hash slots are rewritten. No new keys, lists or language IDs are
added, and a self-check refuses to build if any stock lookup changes.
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

GRAIN_PRIM = 0x6038497a
COLOUR_A = 0x6051b23a
COLOUR_B = 0x6051b246
COEFF_RECORDS = (0x6053d218, 0x6053d24c)
COEFF_STOCK_BLOCK = 0x60525458
COEFF_DEFAULT_BLOCK = 0x6051e9e4
COLOUR_A_STOCK = (0, 0, 60, 0, -40, 0)
COLOUR_B_STOCK = (-1, 8, 0, 0, -20, 0)
COLOUR_A_DEFAULT = (0, 0, 0, 0, 0, 0)
COLOUR_B_DEFAULT = (-1, 8, 0, 0, 0, 0)
WATERCOLOR_CHAIN = 0x60384c53
WATERCOLOR_CURVES = (0x603df2f5, 0x603df319)

FULL_VERSION = 0x1802
SPLIT_VERSION = 0x1803
CURVE_VERSION = 0x1804


def check(cond, msg):
    if not cond:
        sys.exit("patch_watercolor_probe: " + msg)


def off(a):
    return a - BASE


def u32(main, a):
    return struct.unpack_from("<I", main, off(a))[0]


def w32(main, a, v):
    struct.pack_into("<I", main, off(a), v)


def write_table(main, table, address):
    for i, (k, h) in enumerate(table):
        struct.pack_into("<II", main, off(address) + 8 * i, k, h)


def targets(mode):
    """(key, label, new curve or None, new chain or None)."""
    if mode == "full":
        return (
            (0x01010078, "Watercolor I", 0x603df36e, GRAIN_PRIM),
            (0x01020078, "Watercolor II", 0x603df2c7, GRAIN_PRIM),
        )
    if mode == "split":
        return (
            (0x01010078, "Watercolor I", 0x603df36e, None),
            (0x01020078, "Watercolor II", None, GRAIN_PRIM),
        )
    if mode == "curve":
        return (
            (0x01010078, "Watercolor I", 0x603df36e, None),
            (0x01020078, "Watercolor II", 0x603df2c7, None),
        )
    sys.exit("patch_watercolor_probe: unknown mode %r" % mode)


def key_of(code, variant):
    return 0x01000000 | (variant << 16) | code


def patch_main(main, mode):
    m = bytearray(main)
    before_curve = pac.table_at(m, CURVE, CURVE_COUNT)
    before_sec = pac.table_at(m, SEC, SEC_COUNT)
    before_prim = pac.table_at(m, PRIM, PRIM_COUNT)
    curve = list(before_curve)
    prim = list(before_prim)

    check(struct.unpack_from("<6h", m, off(COLOUR_A)) == COLOUR_A_STOCK,
          "Watercolor colour A differs from stock")
    check(struct.unpack_from("<6h", m, off(COLOUR_B)) == COLOUR_B_STOCK,
          "Watercolor colour B differs from stock")
    for rec in COEFF_RECORDS:
        check(u32(m, rec) == COEFF_STOCK_BLOCK,
              "coefficient record %#x differs from stock" % rec)
    check(u32(m, 0x6053cac8) == COEFF_DEFAULT_BLOCK,
          "default coefficient block differs")

    for key, label, new_curve, new_chain in targets(mode):
        resid = (key - 11) & 0xffffffff

        if new_curve is not None:
            slot, found = pac.probe_slot(curve, resid, CURVE_COUNT)
            check(found and curve[slot][1] in WATERCOLOR_CURVES,
                  "%s curve slot was not the expected Watercolor handler" % label)
            curve[slot] = (resid, new_curve)
            print("  %s curve slot %3d -> %#010x" % (label, slot, new_curve))

        if new_chain is not None:
            slot, found = pac.probe_slot(prim, resid, PRIM_COUNT)
            check(found and prim[slot][1] == WATERCOLOR_CHAIN,
                  "%s primary chain slot was not the Watercolor handler" % label)
            prim[slot] = (resid, new_chain)
            print("  %s primary chain slot %2d -> %#010x" %
                  (label, slot, new_chain))

    if mode == "full":
        # In full mode the non-default Watercolor colour/coefficient data would
        # also affect the new looks; reset both to stock monochrome defaults.
        struct.pack_into("<6h", m, off(COLOUR_A), *COLOUR_A_DEFAULT)
        struct.pack_into("<6h", m, off(COLOUR_B), *COLOUR_B_DEFAULT)
        for rec in COEFF_RECORDS:
            w32(m, rec, COEFF_DEFAULT_BLOCK)
        print("  Watercolor colour parameters and coefficient records -> defaults")

    write_table(m, curve, CURVE)
    write_table(m, prim, PRIM)

    after_curve = pac.table_at(m, CURVE, CURVE_COUNT)
    after_sec = pac.table_at(m, SEC, SEC_COUNT)
    after_prim = pac.table_at(m, PRIM, PRIM_COUNT)
    for tbl, count, name in ((after_curve, CURVE_COUNT, "curve"),
                             (after_sec, SEC_COUNT, "secondary"),
                             (after_prim, PRIM_COUNT, "primary")):
        check(sum(1 for k, _h in tbl if k == 0) >= 1,
              "%s hash lost its zero miss slot" % name)

    allowed = {t[0] for t in targets(mode)}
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

    for key, label, new_curve, new_chain in targets(mode):
        resid = (key - 11) & 0xffffffff
        old_curve = pac.lookup(before_curve, resid, CURVE_COUNT)
        got_curve = pac.lookup(after_curve, resid, CURVE_COUNT)
        old_chain = pac.chain_dispatch(before_sec, before_prim, key, SEC_UPPER)
        got_chain = pac.chain_dispatch(after_sec, after_prim, key, SEC_UPPER)
        if new_curve is None:
            check(got_curve == old_curve, "%s curve changed unexpectedly" % label)
        else:
            check(old_curve in WATERCOLOR_CURVES and got_curve == new_curve,
                  "%s curve did not round-trip" % label)
        if new_chain is None:
            check(got_chain == old_chain, "%s chain changed unexpectedly" % label)
        else:
            check(old_chain == WATERCOLOR_CHAIN and got_chain == new_chain,
                  "%s chain did not round-trip" % label)
    print("  dispatch self-check (%s): %d keys, %d intended changes, "
          "stock unchanged" % (mode, len(keys), len(changed)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    mode = "curve" if "--curve-only" in argv else "full"
    if "--split" in argv:
        mode = "split"
    if "--mode" in argv:
        mode = argv[argv.index("--mode") + 1]
    default_ver = {"full": FULL_VERSION, "split": SPLIT_VERSION,
                   "curve": CURVE_VERSION}.get(mode, FULL_VERSION)
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else default_ver

    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256,
          "input is not the official OM System E-M1 III 1.6 firmware (%s)" %
          modcore.STOCK_NAME)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")

    plains = [b["plain"] for b in blocks]
    print("Watercolor %s probe:" % mode)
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
