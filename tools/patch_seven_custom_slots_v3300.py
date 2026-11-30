#!/usr/bin/env python3
"""patch_seven_custom_slots_v3300.py - seven-slot full Custom detail build.

  python3 tools/patch_seven_custom_slots_v3300.py IN.BIN OUT.BIN [--report]

E-M1 Mark III official 1.6 only. Input must be
`OLY_E_139_1600_0000_0000.BIN` with SHA-256
4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac.

This build keeps the camera-proven Probe A validator compounds for SID 0x6f and
converts every standard Picture Mode detail row to the *whole* stock Custom
detail template, not just its handler word. For source keys 5..a it changes:

  * descriptor +8  (source key)  -> 0xb, the Custom source key;
  * descriptor +16 (handler key) -> 0xa, the Custom detail handler;
  * prototype +0x18 (builder key) -> 8, which maps to 0x60df4964;
  * prototype +0x1c (detail ptr)  -> 0x611a1f50;
  * prototype +0x20 (row count)   -> 6;
  * the prototype's extension words -> 0x6119d1b0 / 2.

Emulator evidence:

  * forcing only the builder key to 8 reaches 0x60df4964 but leaves the detail
    page visually and functionally standard; the six-look picker does not act;
  * with the detail edits alone, all seven detail pages become byte-identical
    to stock Custom in the runtime object region;
  * in the combined build, `right,right,down*5,ok` changes SID 0xd3 from 1 to 0
    and the seven standard rows keep SID 0x6f values {7,0,1,2,5,3,6}. The
    scripted detail rows are offsets down1..down7 from the test's initial
    selection; down0 and down8/9 are Art Filter rows and are not part of the
    standard seven.

This build deliberately does NOT reapply the `0x2b00` seed-8 change, does NOT
touch 0x136..0x13b, does NOT use high SIDs, does NOT allocate in the rejected
0x600d7000-0x600d7800 area, and does NOT add Art Filter slots, a new main-menu
slot, or a literal EXIF patch.

Version is fixed to the user-approved fresh label 0x3300. The user alone
flashes and tests; this tool only writes a file.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_probe_a_seven_compounds as probe_a  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B_OFF, BLOB_END, LIST, ELEM, off, off_b, check,
)

BASE_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
VERSION = 0x3300
CONSUMED_VERSIONS = frozenset((
    0x2500, 0x2600, 0x2700, 0x2800, 0x2900, 0x2A00, 0x2B00,
    0x2C00, 0x2D00, 0x2E00, 0x2F00, 0x3000, 0x3100, 0x3200,
))

# Standard detail descriptors reached from the real seven-row Picture Mode
# list. Each row is six u32: {id, kind, source, page, handler, callback}.
# The stock Custom row (id 0xc) supplies the template values below.
# (address, stock source, stock handler, detail id)
DETAIL_DESCRIPTORS = [
    (0x6123EED0, 0x5, 0x4, 0x6),
    (0x6123EEB8, 0x6, 0x5, 0x7),
    (0x6123EEA0, 0x7, 0x6, 0x8),
    (0x6123EE88, 0x8, 0x7, 0x9),
    (0x6123EE70, 0x9, 0x8, 0xA),
    (0x6123EE58, 0xA, 0x9, 0xB),
]
CUSTOM_DESCRIPTOR_ADDR = 0x6123EE40
CUSTOM_DESCRIPTOR_FIELDS = (0xC, 0x16, 0xB, 0x34, 0xA, 0)

CUSTOM_SOURCE = 0xB
CUSTOM_HANDLER = 0xA
CUSTOM_BUILDER_KEY = 0x8
CUSTOM_DETAIL_PTR = 0x611A1F50
CUSTOM_ROW_COUNT = 6
CUSTOM_EXT_PTR = 0x6119D1B0
CUSTOM_EXT_COUNT = 2

# The detail prototype table is keyed by descriptor source. Each 0x24-byte
# entry is followed by two extension words in the next entry. Values are
# (builder key, detail ptr, row count, extension ptr, extension count).
PROTOTYPE_BASE = 0x611A5A2C
PROTOTYPE_STRIDE = 0x24
PROTOTYPE_SOURCES = tuple(range(0x5, 0xB))
EXPECTED_PROTOTYPES = {
    0x5: (0x2, 0x611A1E30, 0x5, 0x0, 0x0),
    0x6: (0x3, 0x611A1E6C, 0x4, 0x0, 0x0),
    0x7: (0x4, 0x611A1E9C, 0x4, 0x0, 0x0),
    0x8: (0x5, 0x611A1ECC, 0x4, 0x0, 0x0),
    0x9: (0x6, 0x611A1EFC, 0x4, 0x0, 0x0),
    0xA: (0x7, 0x611A1F2C, 0x3, 0x6119D180, 0x2),
}

RESERVED_LO, RESERVED_HI = 0x600D7000, 0x600D7800


def patch_detail_router(gui):
    """Convert all standard detail rows into the full Custom template."""
    before = bytes(gui)
    expected_diff = set()

    # Validate every descriptor against the official 1.6 table before editing.
    all_rows = DETAIL_DESCRIPTORS + [(
        CUSTOM_DESCRIPTOR_ADDR, CUSTOM_DESCRIPTOR_FIELDS[2],
        CUSTOM_DESCRIPTOR_FIELDS[4], CUSTOM_DESCRIPTOR_FIELDS[0],
    )]
    for addr, stock_source, stock_handler, did in all_rows:
        fields = struct.unpack_from("<6I", gui, off_b(addr))
        check(fields[0] == did,
              "detail descriptor %#x has id %#x, expected %#x"
              % (addr, fields[0], did))
        check(fields[1] == 0x16 and fields[3] == 0x34 and fields[5] == 0,
              "detail descriptor %#x has an unexpected stock shape" % addr)
        check(fields[2] == stock_source and fields[4] == stock_handler,
              "detail descriptor %#x is {%#x,%#x}, expected source %#x handler %#x"
              % (addr, fields[2], fields[4], stock_source, stock_handler))

    for addr, stock_source, _stock_handler, did in DETAIL_DESCRIPTORS:
        struct.pack_into("<I", gui, off_b(addr + 8), CUSTOM_SOURCE)
        struct.pack_into("<I", gui, off_b(addr + 16), CUSTOM_HANDLER)
        expected_diff.update((off_b(addr + 8), off_b(addr + 16)))
        print("  detail id %#x @ %#x: source %#x->%#x handler %#x->%#x"
              % (did, addr, stock_source, CUSTOM_SOURCE,
                 _stock_handler, CUSTOM_HANDLER))

    # The Custom descriptor itself stays byte-identical; only its prototype's
    # two extension words are overwritten below (shared with source key 0xa).
    check(struct.unpack_from("<6I", gui, off_b(CUSTOM_DESCRIPTOR_ADDR)) ==
          CUSTOM_DESCRIPTOR_FIELDS,
          "Custom detail descriptor changed unexpectedly")

    for src in PROTOTYPE_SOURCES:
        base = PROTOTYPE_BASE + PROTOTYPE_STRIDE * (src - 0x5)
        nxt = base + PROTOTYPE_STRIDE
        got = (
            struct.unpack_from("<I", gui, off_b(base + 0x18))[0],
            struct.unpack_from("<I", gui, off_b(base + 0x1C))[0],
            struct.unpack_from("<I", gui, off_b(base + 0x20))[0],
            struct.unpack_from("<I", gui, off_b(nxt + 0x00))[0],
            struct.unpack_from("<I", gui, off_b(nxt + 0x04))[0],
        )
        check(got == EXPECTED_PROTOTYPES[src],
              "prototype source %#x is %s, expected %s"
              % (src, tuple(hex(x) for x in got),
                 tuple(hex(x) for x in EXPECTED_PROTOTYPES[src])))
        for addr, value in ((base + 0x18, CUSTOM_BUILDER_KEY),
                            (base + 0x1C, CUSTOM_DETAIL_PTR),
                            (base + 0x20, CUSTOM_ROW_COUNT),
                            (nxt + 0x00, CUSTOM_EXT_PTR),
                            (nxt + 0x04, CUSTOM_EXT_COUNT)):
            o = off_b(addr)
            if struct.unpack_from("<I", gui, o)[0] == value:
                continue
            struct.pack_into("<I", gui, o, value)
            expected_diff.add(o)
        print("  prototype source %#x @ %#x: Custom template" % (src, base))

    actual_diff = {i & ~3 for i, (x, y) in enumerate(zip(before, gui)) if x != y}
    check(len(gui) == len(before), "blob B length changed")
    check(actual_diff == expected_diff,
          "blob B changed outside the intended detail words: %s"
          % sorted(hex(x) for x in actual_diff ^ expected_diff)[:16])
    return gui


def patch_blob_b(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress",
          "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) ==
          bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    gui = patch_detail_router(gui)

    packed = olycompress.pack(bytes(gui))
    check(len(packed) <= off(BLOB_END) - (BLOB_B_OFF + 32),
          "recompressed blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    main = bytearray(main)
    main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(packed)] = packed
    if len(packed) < csz:
        main[BLOB_B_OFF + 32 + len(packed):old_end] = \
            b"\xff" * (old_end - BLOB_B_OFF - 32 - len(packed))
    struct.pack_into("<I", main, BLOB_B_OFF + 16, len(packed))
    check(olycompress.unpack(bytes(main), BLOB_B_OFF) == bytes(gui),
          "recompressed blob B does not decode to the edit")
    print("  blob B %#x -> %#x compressed bytes" % (csz, len(packed)))
    return bytes(main)


def verify_main_diff_scope(stock_plain, patched_plain):
    """Only the seven SID 0x6f validator entries may change in main plaintext.

    This also proves that the low pool and the SID 0x136..0x13b Gradation rows
    are untouched: their bytes are outside this exact diff set.
    """
    allowed = set(range(off(LIST), off(LIST) + ELEM * 7))
    actual = {i for i, (x, y) in enumerate(zip(stock_plain, patched_plain)) if x != y}
    check(len(stock_plain) == len(patched_plain), "main plaintext length changed")
    check(actual <= allowed,
          "main plaintext changed outside the seven 0x6f entries: %s"
          % sorted(hex(x) for x in actual - allowed)[:16])
    print("  main plaintext changes confined to 7 SID 0x6f validator entries")


def verify_reserved_regions(stock, patched):
    """No patch may write the rejected direct-RAM hook area."""
    for addr in range(RESERVED_LO, RESERVED_HI, 4):
        o = off(addr)
        check(bytes(stock[o:o + 4]) == bytes(patched[o:o + 4]),
              "reserved region touched at %#x" % addr)
    print("  reserved region %#x..%#x untouched" % (RESERVED_LO, RESERVED_HI - 1))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    check(hashlib.sha256(fw).hexdigest() == BASE_SHA256,
          "input is not the supported official 1.6 firmware")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390
          and b0["info"]["flags"] == 0x100,
          "first block is not the E-M1 III main code block")

    ver = VERSION
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(ver == VERSION, "this builder is fixed to version 0x3300")
    check(ver not in CONSUMED_VERSIONS,
          "version collides with an existing build")

    patched = probe_a.patch_validator(b0["plain"])
    verify_main_diff_scope(b0["plain"], patched)
    verify_reserved_regions(b0["plain"], patched)
    patched = patch_blob_b(patched)

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            check(struct.unpack_from("<H", head, 16)[0] ==
                  struct.unpack_from("<H", tail, 16)[0],
                  "main block head/tail versions differ")
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head),
                                 patched if i == 0 else b["plain"],
                                 bytes(tail))
    check(len(out) == len(fw), "firmware size changed")

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again),
          "output block checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"])
                       for b in again)
    check(rebuilt == out, "output round trip failed")
    for i, b in enumerate(again):
        check(b["plain"] == (patched if i == 0 else blocks[i]["plain"]),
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
            print("    %#x..%#x (%d bytes)" % (lo, hi, hi - lo + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
