#!/usr/bin/env python3
"""patch_ifinish_full_mono_v3.py - i-Finish -> Monochrome II, descriptor route.

  python3 tools/patch_ifinish_full_mono_v3.py IN.BIN OUT.BIN \
      [--version 0x1e00] [--report]

E-M1 Mark III 1.6 only. Conservative in-place repurpose of the existing visible
i-Finish slot. No new Art Filter entry, no chain/dispatch patch, no code
injection, no SCP-list selector rewrite, no GUI-7 setting-ID retarget.

This build keeps the camera-proven parts of v1 and replaces only the failed
part:

  1. Block 0: copy stock Monotone's 0x6f validator entry into slot 0 (GUI 7).
     Camera-proven: monochrome rendering, no crash.
  2. Blob B: replace the five i-Finish SCP-cell descriptor blocks with the five
     stock Monotone descriptor blocks from the same SCP copy. This is done in
     all three copies (stills/movie/S&Q). The fingerprint build proved that the
     live cell labels come from these records.
  3. Blob B: move the i-Finish Picture Mode row after stock Monotone and label
     it "Monochrome II" (same as v1).
  4. Block 1: rename every English "i-Enhance" string to "Monochrome II".

Deliberately NOT included (camera-disproved):

  * v1's preset-SCP list rewrite at 0x611c9a26;
  * v1's custom-setting pointer swap at 0x611c9ac8/0x611c9acc;
  * v2's 0x157 -> 0x15c GUI-7 setting-ID retarget (cross-talk).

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
from patch_ifinish_full_mono import (  # noqa: E402
    BLOB_B, BLOB_B_OFF, BLOB_END, MENU_DESCS, MENU_HEAD, I_IFINISH, I_MONO1,
    STR_IFINISH, LANG_SECTION, LANG_TRAILER, LANG_REPLACEMENTS, off, off_b,
    check, patch_validator, patch_lang,
)

# Each group is five 36-byte (0x24) cell descriptors: 0xb4 bytes total.
GROUP_LEN = 0xB4
STRIDE = 0x24
ID_OFF = 8
LABEL_OFF = 14

# (destination i-Finish group, source stock-Monotone group), runtime addresses.
SCP_GROUPS = (
    (0x611bb618, 0x611bb90c),
    (0x61270e44, 0x61271138),
    (0x6127f530, 0x6127f824),
)

IFINISH_IDS = (0x127, 0x128, 0x129, 0x136, 0x12a)
IFINISH_LABELS = (0x5b, 0x100, 0xe3, 0x248, 0x266)
MONO_IDS = (0x7e, 0x7f, 0x80, 0x81, 0x13b)
MONO_LABELS = (0x5b, 0x100, 0x249, 0x24a, 0x248)


def group_ids(gui, base, field_off, fmt):
    o = off_b(base)
    return [struct.unpack_from(fmt, gui, o + STRIDE * k + field_off)[0]
            for k in range(5)]


def patch_scp_descriptors(gui):
    for dst, src in SCP_GROUPS:
        d, s = off_b(dst), off_b(src)

        check(group_ids(gui, dst, ID_OFF, "<I") == list(IFINISH_IDS),
              "i-Finish descriptor group %#x has unexpected setting IDs" % dst)
        check(group_ids(gui, dst, LABEL_OFF, "<H") == list(IFINISH_LABELS),
              "i-Finish descriptor group %#x has unexpected label IDs" % dst)
        check(group_ids(gui, src, ID_OFF, "<I") == list(MONO_IDS),
              "Monotone descriptor group %#x has unexpected setting IDs" % src)
        check(group_ids(gui, src, LABEL_OFF, "<H") == list(MONO_LABELS),
              "Monotone descriptor group %#x has unexpected label IDs" % src)

        old = bytes(gui[d:d + GROUP_LEN])
        new = bytes(gui[s:s + GROUP_LEN])
        check(old != new, "source and destination descriptor groups are identical")
        gui[d:d + GROUP_LEN] = new

        check(bytes(gui[d:d + GROUP_LEN]) == new,
              "descriptor group %#x did not round-trip" % dst)
        check(group_ids(gui, dst, ID_OFF, "<I") == list(MONO_IDS),
              "descriptor group %#x did not receive Monotone IDs" % dst)
        check(group_ids(gui, dst, LABEL_OFF, "<H") == list(MONO_LABELS),
              "descriptor group %#x did not receive Monotone labels" % dst)
        print("  SCP descriptors %#x <- %#x (%#x bytes)" % (dst, src, GROUP_LEN))
    print("  3 SCP copies: i-Finish cells -> stock Monotone cells")
    return gui


def patch_menus(gui):
    for d in MENU_DESCS:
        sid, n, lp = struct.unpack_from("<HHI", gui, off_b(d))
        check((sid, n) == (0x6f, 54), "menu descriptor %#x differs" % d)
        es = [struct.unpack_from("<IHHI", gui, off_b(lp) + 12 * k) for k in range(n)]
        check([e[0] for e in es[:10]] == MENU_HEAD, "menu list %#x differs" % lp)
        check(all(e[1] == 3 for e in es), "menu list %#x has a non-icon entry" % lp)

        new = es[:]
        new[I_IFINISH] = (es[I_IFINISH][0], 4, STR_IFINISH, es[I_IFINISH][3])
        new[0:6] = [es[1], es[2], es[3], es[4], es[I_MONO1], new[I_IFINISH]]
        data = b"".join(struct.pack("<IHHI", *e) for e in new)
        gui[off_b(lp):off_b(lp) + len(data)] = data
    print("  3 Picture Mode menus: i-Finish moved after Monotone (GUI 3), labelled Monochrome II")
    return gui


def patch_blob_b(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    patch_scp_descriptors(gui)
    patch_menus(gui)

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


def patch_lang_v3(blk1):
    # Reuse v1's proven string allocator/replacer, then assert no i-Enhance remains.
    return patch_lang(blk1)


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

    ver = 0x1e00
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x1e00")

    new_main = patch_blob_b(patch_validator(b0["plain"]))
    new_b1 = patch_lang_v3(blocks[1]["plain"])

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
