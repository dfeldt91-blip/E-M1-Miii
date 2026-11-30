#!/usr/bin/env python3
"""Static verifier for fresh per-profile H/S/M firmware candidates.

  python3 tools/verify_per_profile_tone.py CANDIDATE.BIN
      [--expect-version 0x3500]
      [--expect-ranges 0x600d6200-0x600d6261,...]

Checks the official 1.6 base hash, block checksums, blob/runtime repack,
version, untouched non-main blocks, mandatory stock bytes, and every runtime
byte difference. With --expect-ranges, the reported runtime diff ranges must
match the reviewed patch scope exactly. This tool never flashes or tests on a
camera.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))
import modcore  # noqa: E402
import olyfw  # noqa: E402


def fail(msg):
    raise SystemExit("FAIL: " + msg)


def ranges(diff):
    out = []
    for a in diff:
        if out and a == out[-1][1] + 1:
            out[-1][1] = a
        else:
            out.append([a, a])
    return out


def parse_ranges(text):
    """'0x600d6200-0x600d6261,0x602eeed6' -> [(lo, hi), ...]."""
    out = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = (int(x, 0) for x in part.split("-", 1))
        else:
            lo = hi = int(part, 0)
        if lo > hi:
            raise SystemExit("bad range: " + part)
        out.append((lo, hi))
    return out


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    path = argv[0]
    expect = 0x3500
    if "--expect-version" in argv:
        expect = int(argv[argv.index("--expect-version") + 1], 0)
    expect_ranges = None
    if "--expect-ranges" in argv:
        expect_ranges = parse_ranges(argv[argv.index("--expect-ranges") + 1])

    fw = open(path, "rb").read()
    if len(fw) != modcore.STOCK_SIZE:
        fail("size is %d, expected %d" % (len(fw), modcore.STOCK_SIZE))
    blocks = olyfw.unpack_blocks(fw)
    if any(b["stored"] != b["calc"] for b in blocks):
        fail("a block checksum does not match")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"])
                       for b in blocks)
    if rebuilt != fw:
        fail("block repack is not byte-identical")

    head_ver = struct.unpack_from("<H", blocks[0]["head"], 16)[0]
    tail_ver = struct.unpack_from("<H", blocks[0]["tail"], 16)[0]
    if head_ver != tail_ver or head_ver != expect:
        fail("version head=%#x tail=%#x, expected %#x" %
             (head_ver, tail_ver, expect))

    base = open(modcore.STOCK_NAME, "rb").read()
    modcore.verify_stock(base)
    stock = olyfw.unpack_blocks(base)
    rebuilt_stock = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"])
                             for b in stock)
    modcore.verify_stock(rebuilt_stock)
    stock_img = modcore.runtime_image(stock[0]["plain"])
    cand_img = modcore.runtime_image(blocks[0]["plain"])
    if modcore.rebuild_main(blocks[0]["plain"], cand_img) != blocks[0]["plain"]:
        fail("blob-B/runtime repack is not byte-identical")

    diff = [i for i in range(len(stock_img)) if stock_img[i] != cand_img[i]]
    got_ranges = [(modcore.BASE + lo, modcore.BASE + hi) for lo, hi in ranges(diff)]
    print("candidate: %s" % path)
    print("sha256: %s" % hashlib.sha256(fw).hexdigest())
    print("base: %s sha256 %s" % (modcore.STOCK_NAME, modcore.STOCK_SHA256))
    print("version: %#x" % head_ver)
    print("runtime bytes changed: %d in %d ranges" % (len(diff), len(got_ranges)))
    for lo, hi in got_ranges:
        print("  %#x..%#x (%d bytes)" % (lo, hi, hi - lo + 1))
    if expect_ranges is not None and got_ranges != expect_ranges:
        fail("runtime diff ranges %s != expected %s" %
             (got_ranges, expect_ranges))

    # These must remain stock in the reviewed H/S/M route.
    checks = (
        (0x6005fb1b, bytes.fromhex("96 1c cd 33 ef 80 14"), "generic raw copy"),
        (0x60347dc8, bytes.fromhex(
            "829792cdf1ff0000f052cddeff0000f053cdcbff0000f1e8f050dfb010"),
         "cached rendering filler"),
        (0x60d00969, b"\xc3", "cache-hit branch"),
    )
    for addr, expected, name in checks:
        o = addr - modcore.BASE
        if cand_img[o:o + len(expected)] != expected:
            fail("%s at %#x is not stock" % (name, addr))
        print("%s %#x stock: OK" % (name, addr))

    # Non-main blocks must be untouched.
    for i in range(1, len(blocks)):
        if blocks[i]["plain"] != stock[i]["plain"]:
            fail("non-main block %d differs" % i)

    print("base hash / block checksums / repack / blob runtime / version / "
          "untouched blocks: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
