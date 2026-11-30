#!/usr/bin/env python3
"""patch_ifinish_full_mono_v5.py - i-Finish -> Monochrome II, GUI-ID route.

  python3 tools/patch_ifinish_full_mono_v5.py IN.BIN OUT.BIN \
      [--version 0x2000] [--report]

E-M1 Mark III 1.6 only. Conservative in-place repurpose of the existing visible
i-Finish slot (GUI value 7). No new Art Filter entry, no chain/dispatch patch,
no code injection, no setting-ID 0x157 retarget, no duplicate-key remap.

v4 camera result: the 0x611c1fc8 0x45 -> 0x46 parameter-list patch did NOT
change the SCP cells and produced one blank cell page. It is removed here.

This build keeps the camera-proven validator/label/descriptor-group work and
adds the live 5-cell GUI-ID retarget:

  1. Block 0: copy stock Monotone's 0x6f validator entry into slot 0 (GUI 7).
     Camera-proven in v1: monochrome rendering, no crash.
  2. Blob B: replace the five i-Finish SCP-cell label descriptor blocks with the
     five stock Monotone blocks in all three SCP copies (camera-proven in v3 to
     change displayed labels).
  3. Blob B: rewrite the five GUI-7 setting IDs in the live 5-cell tables
     0x611d6500, 0x611d6578, 0x611d65f0, 0x611d6668 and 0x611d6800 to the
     stock Monotone IDs 0x7f, 0x7e, 0x80, 0x13b and 0x81.
  4. Blob B: move the i-Finish Picture Mode row after stock Monotone and label
     it "Monochrome II" (same as v1/v3/v4).
  5. Block 1: rename the English "i-Enhance" strings to "Monochrome II".
  6. Version 0x2000 (expected camera display 2.0).

Deliberately NOT included:

  * v1's preset-SCP list rewrite at 0x611c9a26 (camera-disproved);
  * v1's custom-setting pointer swap at 0x611c9ac8/0x611c9acc;
  * v2's 0x157 -> 0x15c GUI-7 setting-ID retarget (camera-disproved cross-talk);
  * v4's 0x611c1fc8 0x45 -> 0x46 parameter-list patch (camera-disproved);
  * any EXIF string patch (source unresolved; v1/v3/v4 still wrote "Monochrome");
  * any Art Filter chain, curve, dispatch or code-injection patch.

All stock bytes relied on are checked before writing. Blob B and block 1 are
repacked/verified; all block checksums are recomputed by olyfw.build_block.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_ifinish_full_mono_v3 as v3  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B_OFF, BLOB_END, off, off_b, check, patch_validator, patch_lang,
)

# (table base, index of the GUI-7 record, expected stock GUI-7 ID, Monotone ID).
# 0x60e07b18 reads these 8-byte records and writes the u16 ID into the live
# 5-cell struct. The five Monotone IDs are exactly the IDs in the stock
# Monotone descriptor group copied by v3's SCP descriptor patch.
GUI_ID_PATCHES = (
    (0x611d6500, 0, 0x128, 0x7f),
    (0x611d6578, 0, 0x127, 0x7e),
    (0x611d65f0, 0, 0x129, 0x80),
    (0x611d6668, 0, 0x136, 0x13b),
    (0x611d6800, 0, 0x12a, 0x81),
)
TABLE_COUNTS = {
    0x611d6500: 9,
    0x611d6578: 9,
    0x611d65f0: 9,
    0x611d6668: 9,
    0x611d6800: 4,
}
MONO_IDS = {0x7e, 0x7f, 0x80, 0x81, 0x13b}


def patch_gui_ids(gui):
    if len({new for _a, _i, _old, new in GUI_ID_PATCHES}) != 5:
        check(False, "GUI-ID patch does not cover five distinct Monotone IDs")
    if {new for _a, _i, _old, new in GUI_ID_PATCHES} != MONO_IDS:
        check(False, "GUI-ID patch target IDs do not match the Monotone group")

    for base, index, old_id, new_id in GUI_ID_PATCHES:
        n = TABLE_COUNTS[base]
        hits = []
        for k in range(n):
            at = base + 8 * k
            key, sid = struct.unpack_from("<IH", gui, off_b(at))
            if key == 7:
                hits.append((k, sid))
        check(hits == [(index, old_id)],
              "GUI-7 record in table %#x differs from stock: %r" % (base, hits))

        at = off_b(base + 8 * index + 4)
        check(struct.unpack_from("<H", gui, at)[0] == old_id,
              "GUI-7 setting ID in table %#x differs" % base)
        struct.pack_into("<H", gui, at, new_id)
        key, sid = struct.unpack_from("<IH", gui, off_b(base + 8 * index))
        check((key, sid) == (7, new_id),
              "GUI-7 setting ID in table %#x did not round-trip" % base)
        print("  GUI-ID %#x: %#x -> %#x" % (base + 8 * index, old_id, new_id))
    return gui


def patch_blob_b_v5(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress",
          "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    v3.patch_scp_descriptors(gui)
    v3.patch_menus(gui)
    patch_gui_ids(gui)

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

    ver = 0x2000
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2000")

    new_main = patch_blob_b_v5(patch_validator(b0["plain"]))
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
