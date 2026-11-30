#!/usr/bin/env python3
"""patch_probe_a_seven_compounds.py - Probe A: seven distinct pipeline-6 compounds.

  python3 tools/patch_probe_a_seven_compounds.py IN.BIN OUT.BIN \
      [--version 0x2800] [--report]

E-M1 Mark III official 1.6 only. Data-only camera go/no-go probe for the
seven-slot Custom-container design. It changes ONLY the first two u32 words of
validator entries 0..6 for setting 0x6f:

  stock: index i = {pipeline i, filter 0}  (index 5 has filter 1)
  probe: index i = {pipeline 6, filter i}  for i = 0..6

ALT/GUI values stay stock, so validator index 0..6 still map to GUI values
7, 0, 1, 2, 5, 3, 6. The second u32 is used only to keep all seven 64-byte
compounds distinct, because reverse lookup (0x602dc296 -> 0x602dc042 ->
0x602dc102 -> 0x602dc074) memcmps the whole entry and returns ALT[first_match].

Deliberately NOT included:

  * no getter/setter hook, no physical SID banks, no element tables;
  * no property-table patches, no converter/registry appends;
  * no blob B / SCP / menu / language patches;
  * no independent settings -- all slots still share stock SIDs;
  * no EXIF patch, no Art Filter or new main-menu slot, no literal EXIF override.

This probe cannot prove independent settings. It tests whether all seven
standard slots accept pipeline 6 (Custom) with distinct compounds and still
report the correct GUI value/label. Restore official 1.6 before any camera
test. The user flashes; this tool only writes a file.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    REC, LIST, ALT, ELEM, N_STOCK, STOCK_REC, STOCK_ALT, off, check,
)

BASE_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
PIPELINE_OFF = 0
FILTER_OFF = 4
PROBE_PIPELINE = 6
N_STANDARD = 7
EXPECTED_STOCK = [(7, 0), (1, 0), (2, 0), (3, 0), (4, 0), (5, 1), (6, 0)]


def patch_validator(main):
    m = bytearray(main)
    check(m[off(REC):off(REC) + 20] == STOCK_REC,
          "validator record of 0x6f differs from stock")
    alt = list(struct.unpack_from("<%dI" % N_STOCK, m, off(ALT)))
    check(alt == STOCK_ALT, "stock GUI value list differs")
    check(alt[:N_STANDARD] == [7, 0, 1, 2, 5, 3, 6],
          "stock standard-slot GUI order differs from 7,0,1,2,5,3,6")

    before = [bytes(m[off(LIST) + ELEM * i:off(LIST) + ELEM * (i + 1)])
              for i in range(N_STOCK)]
    for i, (p, f) in enumerate(EXPECTED_STOCK):
        got = (struct.unpack_from("<I", before[i], PIPELINE_OFF)[0],
               struct.unpack_from("<I", before[i], FILTER_OFF)[0])
        check(got == (p, f),
              "stock entry %d is {%d,%d}, expected {%d,%d}" % (i, got[0], got[1], p, f))
        check(all(x == 0 for k, x in enumerate(before[i]) if k not in (0, 4)),
              "stock entry %d has unexpected nonzero bytes" % i)

    after = [bytearray(e) for e in before]
    for i in range(N_STANDARD):
        struct.pack_into("<I", after[i], PIPELINE_OFF, PROBE_PIPELINE)
        struct.pack_into("<I", after[i], FILTER_OFF, i)
        got = (struct.unpack_from("<I", after[i], PIPELINE_OFF)[0],
               struct.unpack_from("<I", after[i], FILTER_OFF)[0])
        check(got == (PROBE_PIPELINE, i), "probe entry %d did not round-trip" % i)
        print("  entry %d (GUI %d): {%d,%d} -> {%d,%d}"
              % (i, alt[i], EXPECTED_STOCK[i][0], EXPECTED_STOCK[i][1], got[0], got[1]))

    # Reverse lookup uses the entire 64-byte entry; all entries must be unique.
    check(len({bytes(e) for e in after}) == N_STOCK,
          "probe produced a duplicate 64-byte validator entry")

    for i in range(N_STOCK):
        m[off(LIST) + ELEM * i:off(LIST) + ELEM * (i + 1)] = after[i]
    # Entries 7..25 must be byte-identical to stock.
    for i in range(N_STANDARD, N_STOCK):
        at = off(LIST) + ELEM * i
        check(bytes(m[at:at + ELEM]) == before[i], "entry %d changed unexpectedly" % i)
    check(bytes(m[off(ALT):off(ALT) + 4 * N_STOCK]) == struct.pack("<%dI" % N_STOCK, *STOCK_ALT),
          "ALT/GUI list changed unexpectedly")
    check(m[off(REC):off(REC) + 20] == STOCK_REC, "validator record changed unexpectedly")
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == BASE_SHA256,
          "input is not the supported official 1.6 firmware")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390
          and b0["info"]["flags"] == 0x100,
          "first block is not the E-M1 III main code block")

    ver = 0x2800
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2800")
    check(ver not in (0x2500, 0x2600, 0x2700),
          "version collides with v10/v11/v12; use a fresh value")

    patched = patch_validator(b0["plain"])

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            check(struct.unpack_from("<H", head, 16)[0]
                  == struct.unpack_from("<H", tail, 16)[0],
                  "main block head/tail versions differ")
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        plain = patched if i == 0 else b["plain"]
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"]) for b in again)
    check(rebuilt == out, "output round trip failed")
    for i, b in enumerate(again):
        if i == 0:
            check(b["plain"] == patched, "main block plaintext changed on round trip")
        else:
            check(b["plain"] == blocks[i]["plain"],
                  "block %d plaintext changed unexpectedly" % i)

    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s  version %#x"
          % (dst, hashlib.sha256(out).hexdigest(), ver))
    if "--report" in argv:
        diff = [i for i in range(len(fw)) if fw[i] != out[i]]
        ranges = []
        for i in diff:
            if ranges and i == ranges[-1][1] + 1:
                ranges[-1][1] = i
            else:
                ranges.append([i, i])
        print("  file bytes changed: %d in %d ranges" % (len(diff), len(ranges)))
        for lo, hi in ranges:
            print("    %#x..%#x (%d bytes): %s -> %s"
                  % (lo, hi, hi - lo + 1, fw[lo:hi + 1].hex(), out[lo:hi + 1].hex()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
