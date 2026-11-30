#!/usr/bin/env python3
"""patch_ifinish_full_mono_v8.py - i-Finish -> Monochrome II, unique-ID route.

  python3 tools/patch_ifinish_full_mono_v8.py IN.BIN OUT.BIN \
      [--version 0x2300] [--report]

E-M1 Mark III 1.6 only. Conservative in-place repurpose of the existing visible
i-Finish slot (GUI value 7). No new Art Filter entry, no chain/dispatch patch,
no code injection.

This build responds to the v5/v6/v7 cross-talk result: those builds retargeted
GUI 7's live cells to the stock Monotone setting IDs, so Monochrome II and stock
Monotone shared storage. v8 keeps the i-Finish-specific setting IDs and instead
gives those five IDs Monotone definitions:

  i-Finish ID -> stock Monotone ID copied from:
    0x127 -> 0x7e
    0x128 -> 0x7f
    0x129 -> 0x80
    0x136 -> 0x13b
    0x12a -> 0x81

Patched areas:

  1. Block 0: stock Monotone 0x6f validator entry in slot 0 (as v1).
  2. Blob B: Picture Mode menus moved/renamed (as v1/v3).
  3. Blob B: GUI-7 parameter descriptor key 0x45 -> 0x46 (as v4).
  4. Blob B: SCP descriptor fields copied from the matching Monotone cell into
     each i-Finish cell, preserving the i-Finish setting ID.
  5. Blob B: setting-definition records for 0x127/0x128/0x129/0x136/0x12a
     changed to the Monotone values/counts/value-list IDs above.
  6. Block 1: English labels renamed to Monochrome II.

Deliberately NOT included:

  * v5/v6/v7 live GUI-ID retarget to stock Monotone IDs (cross-talk).
  * v7 snapshot variant immediates (camera-disproved).
  * v1's preset-SCP list rewrite at 0x611c9a26 (camera-disproved).
  * v1's custom-setting pointer swap at 0x611c9ac8/0x611c9acc.
  * v2's 0x157 -> 0x15c GUI-7 setting-ID retarget (camera-disproved).
  * any EXIF string patch (source unresolved).
  * any Art Filter chain, curve, dispatch or code-injection patch.

Restore official 1.6 before any camera test. The user flashes; this tool only
writes a file.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_ifinish_full_mono_v3 as v3  # noqa: E402
import patch_ifinish_full_mono_v4 as v4  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B_OFF, BLOB_END, off, off_b, check, patch_validator, patch_lang,
)

# Role mapping proved by the v5 camera result: the five GUI-7 cells respond to
# these Monotone settings. v8 keeps the i-Finish IDs but copies Monotone data.
IFINISH_TO_MONO = {
    0x127: 0x7e,
    0x128: 0x7f,
    0x129: 0x80,
    0x136: 0x13b,
    0x12a: 0x81,
}

CELL_STRIDE = v3.STRIDE  # 0x24
CELL_ID_OFF = v3.ID_OFF  # 8

# 24-byte setting-definition records.
# map1: pairs (setting_id, value_list_id) packed six u32 per 24-byte row.
MAP1_ROWS = (
    (0x61192f34, 0x127, 0x971d, 0x7fff),
    (0x61192f34, 0x128, 0xf867, 0x7fff),
    (0x61192f34, 0x129, 0xf868, 0x9403),
    (0x61192f4c, 0x12a, 0xf869, 0x9404),
    (0x61192fac, 0x136, 0xf832, 0xf82d),
)

# defs2: [setting_id, 0, 1, value_id, 0, count].
DEFS2 = (
    (0x6119d940, 0x127, 0x04eb, 8, 0x1b01, 14),
    (0x6119d958, 0x128, 0x05c6, 8, 0x1b02, 14),
    (0x6119d7f0, 0x129, 0x0031, 8, 0x1b03, 14),
    (0x6119d808, 0x12a, 0x0030, 8, 0x0039, 14),
)

# alt defs: [0, count, setting_id, 0, 1, value_id].
ALT_DEFS = (
    (0x6119ca50, 0x136, 8, 0x0459, 0x045e),
)


def patch_scp_descriptors_unique_ids(gui):
    """Copy Monotone cell fields into i-Finish cells, preserving their IDs."""
    for dst, src in v3.SCP_GROUPS:
        d, s = off_b(dst), off_b(src)
        dst_ids = v3.group_ids(gui, dst, v3.ID_OFF, "<I")
        src_ids = v3.group_ids(gui, src, v3.ID_OFF, "<I")
        check(dst_ids == list(v3.IFINISH_IDS),
              "i-Finish group %#x has unexpected IDs: %r" % (dst, dst_ids))
        check(src_ids == list(v3.MONO_IDS),
              "Monotone group %#x has unexpected IDs: %r" % (src, src_ids))

        for ifid, mid in IFINISH_TO_MONO.items():
            di = dst_ids.index(ifid)
            si = src_ids.index(mid)
            # v3 group bases point 8 bytes before cell 0; ID_OFF is that header.
            do = d + v3.ID_OFF + CELL_STRIDE * di
            so = s + v3.ID_OFF + CELL_STRIDE * si
            check(struct.unpack_from("<I", gui, do)[0] == ifid,
                  "destination cell ID changed before copy")
            check(struct.unpack_from("<I", gui, so)[0] == mid,
                  "source cell ID changed before copy")
            # Preserve the i-Finish setting ID; copy everything else.
            gui[do + 4:do + CELL_STRIDE] = gui[so + 4:so + CELL_STRIDE]
            check(struct.unpack_from("<I", gui, do)[0] == ifid,
                  "destination cell ID did not survive copy")
            check(bytes(gui[do + 4:do + CELL_STRIDE])
                  == bytes(gui[so + 4:so + CELL_STRIDE]),
                  "Monotone cell fields did not round-trip")
        print("  SCP fields %#x <- %#x, IDs kept as i-Finish" % (dst, src))

    return gui


def patch_setting_defs(gui):
    for row, sid, old, new in MAP1_ROWS:
        o = off_b(row)
        row_ids = [struct.unpack_from("<I", gui, o + 4 * k)[0] for k in (0, 2, 4)]
        check(sid in row_ids,
              "map1 row %#x does not contain setting %#x" % (row, sid))
        k = row_ids.index(sid)
        at = o + 4 * (2 * k + 1)
        got, = struct.unpack_from("<I", gui, at)
        check(got == old,
              "map1 %#x for %#x is %#x, expected %#x" % (row, sid, got, old))
        struct.pack_into("<I", gui, at, new)
        print("  map1 %#x: %#x -> %#x" % (sid, old, new))

    for base, sid, old_val, old_cnt, new_val, new_cnt in DEFS2:
        o = off_b(base)
        got_sid, z1, one, got_val, z2, got_cnt = struct.unpack_from("<6I", gui, o)
        check(got_sid == sid and z1 == 0 and one == 1 and z2 == 0,
              "defs2 record %#x is not the expected shape" % base)
        check((got_val, got_cnt) == (old_val, old_cnt),
              "defs2 %#x has %#x/%d, expected %#x/%d"
              % (sid, got_val, got_cnt, old_val, old_cnt))
        struct.pack_into("<II", gui, o + 12, new_val, 0)
        struct.pack_into("<I", gui, o + 20, new_cnt)
        check(struct.unpack_from("<6I", gui, o)
              == (sid, 0, 1, new_val, 0, new_cnt),
              "defs2 %#x did not round-trip" % sid)
        print("  defs2 %#x: value %#x -> %#x, count %d -> %d"
              % (sid, old_val, new_val, old_cnt, new_cnt))

    for base, sid, old_cnt, old_val, new_val in ALT_DEFS:
        o = off_b(base)
        z1, cnt, got_sid, z2, one, got_val = struct.unpack_from("<6I", gui, o)
        check(got_sid == sid and z1 == 0 and z2 == 0 and one == 1,
              "alt defs record %#x is not the expected shape" % base)
        check((cnt, got_val) == (old_cnt, old_val),
              "alt defs %#x has %d/%#x, expected %d/%#x"
              % (sid, cnt, got_val, old_cnt, old_val))
        struct.pack_into("<I", gui, o + 20, new_val)
        check(struct.unpack_from("<6I", gui, o)
              == (0, old_cnt, sid, 0, 1, new_val),
              "alt defs %#x did not round-trip" % sid)
        print("  alt defs %#x: value %#x -> %#x" % (sid, old_val, new_val))
    return gui


def patch_blob_b_v8(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress",
          "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    v3.patch_menus(gui)
    v4.patch_param_descriptor(gui)
    patch_scp_descriptors_unique_ids(gui)
    patch_setting_defs(gui)

    c = olycompress.pack(bytes(gui))
    check(len(c) <= off(BLOB_END) - (BLOB_B_OFF + 32),
          "recompressed blob B does not fit")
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
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390
          and b0["info"]["flags"] == 0x100,
          "first block is not the E-M1 III main code block")

    ver = 0x2300
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2300")

    new_main = patch_blob_b_v8(patch_validator(b0["plain"]))
    new_b1 = patch_lang(blocks[1]["plain"])

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            check(struct.unpack_from("<H", head, 16)[0]
                  == struct.unpack_from("<H", tail, 16)[0],
                  "main block head/tail versions differ")
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        plain = new_main if i == 0 else (new_b1 if i == 1 else b["plain"])
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"]) for b in again)
    check(rebuilt == out, "output round trip failed")

    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s  version %#x"
          % (dst, hashlib.sha256(out).hexdigest(), ver))
    if "--report" in argv:
        diff = [i for i in range(len(fw)) if fw[i] != out[i]]
        print("  file bytes changed: %d" % len(diff))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
