#!/usr/bin/env python3
"""patch_probe_b_custom_rows.py - Probe B: Custom virtual-ID rows for all slots.

  python3 tools/patch_probe_b_custom_rows.py IN.BIN OUT.BIN \
      [--version 0x2900] [--report]

E-M1 Mark III official 1.6 only. Data-only experiment built on Probe A's seven
distinct pipeline-6 validator compounds. It additionally rewrites the live SCP
cell-ID tables so each standard slot uses the Custom virtual IDs instead of its
stock per-mode IDs:

  table 0x611d6500 (contrast)   records 0..5 <- records 9..14
  table 0x611d6578 (sharpness)  records 0..5 <- records 9..14
  table 0x611d65f0 (saturation) records 0..4 <- records 9..13

Stock record order is GUI 7,0,1,2,5,3. The upper halves of these tables are the
Custom `0xd3` remap virtual IDs for each base look. Copying them into the lower
halves is INFERRED to make every standard slot use Custom-style cell storage
while keeping the seven base-look IDs distinct.

Deliberately NOT included:

  * no hook, no SID virtualization, no property patches;
  * no validator change beyond Probe A;
  * no EXIF patch, no Art Filter or new main-menu slot.

This is a camera probe only. Restore official 1.6 before any camera test. The
user flashes; this tool only writes a file.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_probe_a_seven_compounds as probe_a  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B, BLOB_B_OFF, BLOB_END, off, off_b, check,
)

BASE_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
GUI_ORDER = [7, 0, 1, 2, 5, 3]

# (table, first-record index, count, expected lower-half IDs, expected upper-half IDs)
TABLES = [
    (0x611d6500, 0, 6,
     [0x128, 0x76, 0x79, 0x7c, 0xb6, 0x7f],
     [0x12c, 0xb9, 0xbd, 0xc1, 0xc5, 0xc9]),
    (0x611d6578, 0, 6,
     [0x127, 0x75, 0x78, 0x7b, 0xb5, 0x7e],
     [0x12b, 0xb8, 0xbc, 0xc0, 0xc4, 0xc8]),
    (0x611d65f0, 0, 5,
     [0x129, 0x77, 0x7a, 0x7d, 0xb7],
     [0x12d, 0xba, 0xbe, 0xc2, 0xc6]),
]


def patch_blob_b(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    for table, first, count, lower, upper in TABLES:
        got_lower = []
        got_upper = []
        for j in range(count):
            lo_gui, lo_sid = struct.unpack_from("<II", gui, off_b(table) + 8 * (first + j))
            hi_gui, hi_sid = struct.unpack_from("<II", gui, off_b(table) + 8 * (first + 9 + j))
            check(lo_gui == GUI_ORDER[j],
                  "table %#x record %d has GUI %#x, expected %#x"
                  % (table, j, lo_gui, GUI_ORDER[j]))
            check(lo_sid == lower[j],
                  "table %#x record %d ID %#x differs from stock %#x"
                  % (table, j, lo_sid, lower[j]))
            check(hi_gui == GUI_ORDER[j],
                  "table %#x upper record %d has GUI %#x, expected %#x"
                  % (table, j, hi_gui, GUI_ORDER[j]))
            check(hi_sid == upper[j],
                  "table %#x upper record %d ID %#x differs from stock %#x"
                  % (table, j, hi_sid, upper[j]))
            got_lower.append(lo_sid)
            got_upper.append(hi_sid)
            struct.pack_into("<II", gui, off_b(table) + 8 * (first + j), hi_gui, hi_sid)
        print("  %#x GUI %s: %s -> %s"
              % (table, GUI_ORDER[:count],
                 [hex(x) for x in got_lower], [hex(x) for x in got_upper]))

    c = olycompress.pack(bytes(gui))
    check(len(c) <= off(BLOB_END) - (BLOB_B_OFF + 32), "recompressed blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    main = bytearray(main)
    main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        main[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", main, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(bytes(main), BLOB_B_OFF) == bytes(gui),
          "recompressed blob B does not decode")
    print("  blob B %#x -> %#x" % (csz, len(c)))
    return bytes(main)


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

    ver = 0x2900
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2900")
    check(ver not in (0x2500, 0x2600, 0x2700, 0x2800),
          "version collides with an existing build; use a fresh value")

    patched = probe_a.patch_validator(b0["plain"])
    patched = patch_blob_b(patched)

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
            check(b["plain"] == blocks[i]["plain"], "block %d plaintext changed" % i)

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
        for lo, hi in ranges[:40]:
            print("    %#x..%#x (%d bytes)" % (lo, hi, hi - lo + 1))
        if len(ranges) > 40:
            print("    ... %d more ranges" % (len(ranges) - 40))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
