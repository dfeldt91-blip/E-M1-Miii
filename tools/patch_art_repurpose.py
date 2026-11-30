#!/usr/bin/env python3
"""Build a four-slot in-place monochrome proof pack for the E-M1 Mark III.

  python3 tools/patch_art_repurpose.py IN.BIN OUT.BIN [--version 0x1a00]

This uses only the current official OM System firmware
(OLY_E_139_1600_0000_0000.BIN, SHA-256 4f9ea315...09aac) and rejects the old
1.5-based Focus_Stack file. It reuses four visible stock Art Filter entries:
their SID, setting value, Picture Mode value, SCP value, job key and all GUI
counts stay stock. Only the curve handler, chain handler and English name text
for those four entries change.

    Tonalicious  <- Grainy Film I       key 0x01010068  Grainy II curve
    Silver Veil  <- Gentle Sepia I      key 0x0101006c  Bleach Bypass I curve
    Ink Wash     <- Dramatic Tone I     key 0x0101006d  Grainy I curve
    Noir Grain   <- Bleach Bypass I     key 0x0101007b  Dramatic Tone curve

Every carrier either already uses the stock Grainy chain or is redirected to
it. Watercolor is deliberately excluded: an earlier dispatch probe crashed on
capture and corrupted live view/gallery. The three non-Grainy carriers are
redirected to the proven secondary Grainy chain handler 0x603845c1.

No new row, list count, hidden enumerator, setting id or blob B resource is
created, so none of the failed new-entry visibility work applies here.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_art_clones as pac  # noqa: E402
import patch_owner_title as ot  # noqa: E402

SEC_UPPER = 0x0102007b                 # stock bound; deliberately unchanged
GRAIN_CHAIN = 0x603845c1

# resid values are key - 11 for curve, key - 0x01010067 for the secondary chain.
REPURPOSED = (
    dict(name="Tonalicious", stock="Grainy Film@A050@", sid=0xa79,
         key=0x01010068, curve_resid=0x0101005d, curve_old=0x603df256,
         curve_new=0x603df2ae, chain_resid=0x00000001,
         chain_old=GRAIN_CHAIN, chain_new=GRAIN_CHAIN),
    dict(name="Silver Veil", stock="Gentle Sepia", sid=0x03f,
         key=0x0101006c, curve_resid=0x01010061, curve_old=0x603df28a,
         curve_new=0x603df36e, chain_resid=0x00000005,
         chain_old=0x603847bc, chain_new=GRAIN_CHAIN),
    dict(name="Ink Wash", stock="Dramatic Tone@A050@", sid=0xa82,
         key=0x0101006d, curve_resid=0x01010062, curve_old=0x603df2c7,
         curve_new=0x603df256, chain_resid=0x00000006,
         chain_old=0x6038468e, chain_new=GRAIN_CHAIN),
    dict(name="Noir Grain", stock="Bleach Bypass@A050@", sid=0xcde,
         key=0x0101007b, curve_resid=0x01010070, curve_old=0x603df36e,
         curve_new=0x603df2c7, chain_resid=0x00000014,
         chain_old=0x603848a2, chain_new=GRAIN_CHAIN),
)


def check(cond, msg):
    if not cond:
        sys.exit("patch_art_repurpose: " + msg)


def off(addr):
    return addr - modcore.BASE


def patch_main(main):
    m = bytearray(main)
    before_curve = pac.table_at(m, pac.CURVE_TABLE, pac.CURVE_COUNT)
    before_sec = pac.table_at(m, pac.SEC_CHAIN_TABLE, pac.SEC_CHAIN_COUNT)
    before_prim = pac.table_at(m, pac.PRIM_CHAIN_TABLE, pac.PRIM_CHAIN_COUNT)
    curve = list(before_curve)
    sec = list(before_sec)

    for r in REPURPOSED:
        slot, found = pac.probe_slot(curve, r["curve_resid"], pac.CURVE_COUNT)
        check(found, "%s curve residual %#x has no slot" %
              (r["name"], r["curve_resid"]))
        check(curve[slot][1] == r["curve_old"],
              "%s curve handler is %#010x, expected %#010x" %
              (r["name"], curve[slot][1], r["curve_old"]))
        check(pac.chain_dispatch(before_sec, before_prim, r["key"], SEC_UPPER) ==
              r["chain_old"], "%s chain handler differs" % r["name"])
        check(len(r["name"]) <= len(r["stock"]),
              "%s does not fit in the stock string" % r["name"])
        curve[slot] = (r["curve_resid"], r["curve_new"])
        a = pac.CURVE_TABLE + 8 * slot
        print("  %-11s curve %#010x at %#010x: %#010x -> %#010x" %
              (r["name"], r["curve_resid"], a, r["curve_old"], r["curve_new"]))

        slot, found = pac.probe_slot(sec, r["chain_resid"], pac.SEC_CHAIN_COUNT)
        check(found, "%s chain residual %#x has no secondary slot" %
              (r["name"], r["chain_resid"]))
        check(sec[slot][1] == r["chain_old"],
              "%s secondary chain handler is %#010x, expected %#010x" %
              (r["name"], sec[slot][1], r["chain_old"]))
        sec[slot] = (r["chain_resid"], r["chain_new"])
        a = pac.SEC_CHAIN_TABLE + 8 * slot + 4
        print("  %-11s chain %#010x at %#010x: %#010x -> %#010x" %
              (r["name"], r["chain_resid"], a, r["chain_old"], r["chain_new"]))

    # No table may lose its zero miss sentinel.
    for table, count, label in (
            (curve, pac.CURVE_COUNT, "curve"),
            (sec, pac.SEC_CHAIN_COUNT, "secondary chain"),
            (before_prim, pac.PRIM_CHAIN_COUNT, "primary chain")):
        check(sum(1 for k, _h in table if k == 0) >= 1,
              "%s hash lost its zero miss slot" % label)

    for i, (k, h) in enumerate(curve):
        struct.pack_into("<II", m, off(pac.CURVE_TABLE) + 8 * i, k, h)
    for i, (k, h) in enumerate(sec):
        struct.pack_into("<II", m, off(pac.SEC_CHAIN_TABLE) + 8 * i, k, h)

    after_curve = pac.table_at(m, pac.CURVE_TABLE, pac.CURVE_COUNT)
    after_sec = pac.table_at(m, pac.SEC_CHAIN_TABLE, pac.SEC_CHAIN_COUNT)
    after_prim = pac.table_at(m, pac.PRIM_CHAIN_TABLE, pac.PRIM_CHAIN_COUNT)

    allowed = {r["key"] for r in REPURPOSED}
    keys = {0x01000000 | (v << 16) | c for v in range(4)
            for c in range(0x59, 0x80)}
    for tab, shift in ((before_curve, 11), (after_curve, 11),
                       (before_sec, 0x01010067), (after_sec, 0x01010067),
                       (before_prim, 11), (after_prim, 11)):
        for k, _h in tab:
            if k:
                keys.add((k + shift) & 0xffffffff)
    changed = set()
    for key in sorted(keys):
        old = (pac.lookup(before_curve, (key - 11) & 0xffffffff,
                          pac.CURVE_COUNT),
               pac.chain_dispatch(before_sec, before_prim, key, SEC_UPPER))
        new = (pac.lookup(after_curve, (key - 11) & 0xffffffff,
                          pac.CURVE_COUNT),
               pac.chain_dispatch(after_sec, after_prim, key, SEC_UPPER))
        if old != new:
            check(key in allowed,
                  "stock dispatch changed for %#010x: %r -> %r" % (key, old, new))
            changed.add(key)
    check(changed == allowed,
          "expected %d changed keys, got %s" %
          (len(allowed), [hex(k) for k in sorted(changed)]))

    for r in REPURPOSED:
        check(pac.lookup(after_curve, (r["key"] - 11) & 0xffffffff,
                         pac.CURVE_COUNT) == r["curve_new"],
              "%s curve did not round-trip" % r["name"])
        check(pac.chain_dispatch(after_sec, after_prim, r["key"], SEC_UPPER) ==
              r["chain_new"], "%s chain did not round-trip" % r["name"])
    print("  dispatch self-check: %d keys, %d intended changes, stock unchanged" %
          (len(keys), len(changed)))
    return bytes(m)


def patch_block1(blk1):
    d = bytearray(blk1)
    a, n = struct.unpack_from("<II", d, 16 * ot.SECTION)
    o = a - ot.B1_FLASH
    sec = bytearray(d[o:o + n])

    for r in REPURPOSED:
        p = struct.unpack_from("<I", sec, ot.TAB + 4 * r["sid"])[0]
        old = ot.string_at(sec, p)
        check(old == r["stock"],
              "language sid %#x is %r, expected %r" %
              (r["sid"], old, r["stock"]))
        raw = r["name"].ljust(len(old)).encode("utf-16le")
        sec[p - ot.RAM:p - ot.RAM + len(raw)] = raw
        print("  language sid %#04x %r -> %r (in place)" %
              (r["sid"], r["stock"], r["name"]))

    for r in REPURPOSED:
        p = struct.unpack_from("<I", sec, ot.TAB + 4 * r["sid"])[0]
        got = ot.string_at(sec, p).rstrip()
        check(got == r["name"],
              "language sid %#x did not round-trip (got %r)" % (r["sid"], got))
    d[o:o + n] = sec
    return bytes(d)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x1a00

    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256,
          "input is not the current official OM System E-M1 III 1.6 firmware "
          "(%s); the 1.5 Focus_Stack file is no longer a supported base" %
          modcore.STOCK_NAME)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]

    print("Main block dispatch:")
    plains[0] = patch_main(plains[0])
    print("English language:")
    plains[1] = patch_block1(plains[1])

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
    rebuilt = bytearray()
    for b in again:
        rebuilt += olyfw.build_block(b["head"], b["plain"], b["tail"])
    check(bytes(rebuilt) == bytes(out),
          "output does not round-trip through olyfw rebuild")
    print("wrote %s  sha256 %s  version %#06x" %
          (dst, hashlib.sha256(out).hexdigest(), ver))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
