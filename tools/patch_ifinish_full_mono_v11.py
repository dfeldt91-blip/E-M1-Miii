#!/usr/bin/env python3
"""patch_ifinish_full_mono_v11.py - v10 plus corrected map1 list-ID alignment.

  python3 tools/patch_ifinish_full_mono_v11.py IN.BIN OUT.BIN \
      [--version 0x2600] [--report]

E-M1 Mark III 1.6 only. This is an experimental, data-only follow-up to v10.

v8/v10 patch the global map1 table with an off-by-one-u32 index:

    map1 records are [list_id, setting_id] at 0x61192600 + 8*(sid-1).
    v8.patch_setting_defs found the setting ID at an even u32 and wrote the
    following odd u32, but that odd u32 is the *next* setting's list ID.

v11 keeps every v10 patch and then corrects only the affected map1 u32s:

    runtime address   v10        v11        meaning
    0x61192f30        0xf852  ->  0xf001    0x127 Contrast <- stock 0x7e
    0x61192f50        0x9404  ->  0xf869    0x12b restored to stock
    0x61192fa8        0xf831  ->  0xf830    0x136 Gradation <- stock 0x13b
    0x61192fb0        0xf82d  ->  0xf832    0x137 restored to stock

The already-correct v10 values for 0x128/0x129/0x12a are asserted unchanged.

Deliberately NOT included:

  * any change to the v10 validator compound, ALT list, or stock Monotone entry.
  * any change to the primary/secondary defs2 records, SCP descriptors, menus,
    parameter descriptor, language block, Art Filter chain, dispatch or code.
  * any EXIF string or numeric PictureMode override.

Restore official 1.6 before any camera test. The user flashes; this tool only
writes a file.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olycompress  # noqa: E402
import olyfw  # noqa: E402
import patch_ifinish_full_mono_v3 as v3  # noqa: E402
import patch_ifinish_full_mono_v4 as v4  # noqa: E402
import patch_ifinish_full_mono_v8 as v8  # noqa: E402
import patch_ifinish_full_mono_v10 as v10  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B_OFF, BLOB_END, off, off_b, check, patch_lang,
)

# (address, expected v10 value, v11 value, setting id at address+4)
MAP1_CORRECTIONS = (
    (0x61192f30, 0xf852, 0xf001, 0x127),
    (0x61192f50, 0x9404, 0xf869, 0x12b),
    (0x61192fa8, 0xf831, 0xf830, 0x136),
    (0x61192fb0, 0xf82d, 0xf832, 0x137),
)

# Cells whose v10 list IDs are already the correct stock Monotone values.
MAP1_UNCHANGED = (
    (0x61192f38, 0x7fff, 0x128),
    (0x61192f40, 0x7fff, 0x129),
    (0x61192f48, 0x9403, 0x12a),
)

# Stock Monotone sources used by the corrected values.
MAP1_SOURCES = (
    (0x611929e8, 0xf001, 0x7e),
    (0x61192fd0, 0xf830, 0x13b),
)


def patch_map1_corrected(gui):
    """Repair the off-by-one-u32 map1 patches while keeping working cells."""
    for addr, want, sid in MAP1_UNCHANGED:
        o = off_b(addr)
        got = struct.unpack_from("<II", gui, o)
        check(got == (want, sid),
              "map1 unchanged cell %#x is %#x/%#x, expected %#x/%#x"
              % (addr, got[0], got[1], want, sid))

    for addr, want, new, sid in MAP1_CORRECTIONS:
        o = off_b(addr)
        got_list, got_sid = struct.unpack_from("<II", gui, o)
        check((got_list, got_sid) == (want, sid),
              "map1 correction cell %#x is %#x/%#x, expected %#x/%#x"
              % (addr, got_list, got_sid, want, sid))
        struct.pack_into("<I", gui, o, new)
        check(struct.unpack_from("<II", gui, o) == (new, sid),
              "map1 correction cell %#x did not round-trip" % addr)
        print("  map1 %#x: %#x -> %#x (setting %#x)" % (addr, want, new, sid))

    for addr, want, sid in MAP1_SOURCES:
        o = off_b(addr)
        got = struct.unpack_from("<II", gui, o)
        check(got == (want, sid),
              "stock Monotone source %#x changed: got %#x/%#x, expected %#x/%#x"
              % (addr, got[0], got[1], want, sid))
    return gui


def patch_blob_b_v11(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress",
          "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    v3.patch_menus(gui)
    v4.patch_param_descriptor(gui)
    v8.patch_scp_descriptors_unique_ids(gui)
    v8.patch_setting_defs(gui)
    patch_map1_corrected(gui)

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

    ver = 0x2600
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2600")

    patched = v10.patch_validator_v10(b0["plain"])
    patched = patch_blob_b_v11(patched)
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
        plain = patched if i == 0 else (new_b1 if i == 1 else b["plain"])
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
