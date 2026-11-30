#!/usr/bin/env python3
"""patch_ifinish_full_mono_v4.py - i-Finish -> Monochrome II, parameter-list route.

  python3 tools/patch_ifinish_full_mono_v4.py IN.BIN OUT.BIN \
      [--version 0x1f00] [--report]

E-M1 Mark III 1.6 only. Conservative in-place repurpose of the existing visible
i-Finish slot (GUI value 7). No new Art Filter entry, no chain/dispatch patch,
no code injection, no setting-ID retarget, no duplicate-key remap.

This build keeps the camera-proven parts of v1/v3 and adds the static-proven
parameter-list retarget:

  1. Block 0: copy stock Monotone's 0x6f validator entry into slot 0 (GUI 7).
     Camera-proven in v1: monochrome rendering, no crash.
  2. Blob B: replace the five i-Finish SCP-cell label descriptor blocks with the
     five stock Monotone blocks in all three SCP copies (camera-proven in v3 to
     change the displayed labels).
  3. Blob B: change the GUI-7 parameter descriptor at 0x611c1fc8 from 0x45 to
     0x46. Static-proven: this makes GUI 7 select the stock Monotone parameter
     list instead of the i-Finish list.
  4. Blob B: move the i-Finish Picture Mode row after stock Monotone and label
     it "Monochrome II" (same as v1/v3).
  5. Block 1: rename the English "i-Enhance" strings to "Monochrome II" (same
     as v1/v3).
  6. Version 0x1f00 (camera display 1.F).

Deliberately NOT included:

  * v1's preset-SCP list rewrite at 0x611c9a26 (camera-disproved);
  * v1's custom-setting pointer swap at 0x611c9ac8/0x611c9acc;
  * v2's 0x157 -> 0x15c GUI-7 setting-ID retarget (camera-disproved cross-talk);
  * any EXIF string patch (source unresolved; v1/v3 still wrote "Monochrome");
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
    BLOB_B, BLOB_B_OFF, BLOB_END, off, off_b, check, patch_validator, patch_lang,
)

# 0x611c1fc4: {u32 enum=7, u16 f4, u16 f6=0, u32 f8=0}.
# f4 is the key passed to 0x60df46b7, which selects the 0x611ca080 record.
PARAM_DESC = 0x611c1fc4
PARAM_FIELD = PARAM_DESC + 4
OLD_KEY, NEW_KEY = 0x45, 0x46

# The two 0x611ca080 records selected by those keys (verified stock):
#   key 0x45 -> 0x611c998a, count 7  (i-Finish parameters)
#   key 0x46 -> 0x611c9998, count 15 (stock Monotone parameters)
SEL_I = 0x611ca0f8
SEL_MONO = 0x611ca104
LIST_I = 0x611c998a
LIST_MONO = 0x611c9998
SEL_I_EXPECT = (0x45, LIST_I, 7, 0)
SEL_MONO_EXPECT = (0x46, LIST_MONO, 15, 0)


def patch_param_descriptor(gui):
    rec = struct.unpack_from("<IIHH", gui, off_b(PARAM_DESC))
    check(rec == (7, OLD_KEY, 0, 0),
          "GUI-7 parameter descriptor differs from stock: %r" % (rec,))
    check(struct.unpack_from("<IIHH", gui, off_b(SEL_I)) == SEL_I_EXPECT,
          "0x611ca080 key 0x45 record differs from stock")
    check(struct.unpack_from("<IIHH", gui, off_b(SEL_MONO)) == SEL_MONO_EXPECT,
          "0x611ca080 key 0x46 record differs from stock")

    i_ids = struct.unpack_from("<7H", gui, off_b(LIST_I))
    mono_ids = struct.unpack_from("<15H", gui, off_b(LIST_MONO))
    check(i_ids == tuple(range(0x66f, 0x676)), "i-Finish parameter list differs")
    check(mono_ids == tuple(range(0x5d6, 0x5e5)), "Monotone parameter list differs")

    at = off_b(PARAM_FIELD)
    check(bytes(gui[at:at + 2]) == struct.pack("<H", OLD_KEY),
          "parameter descriptor field does not contain 0x45")
    gui[at:at + 2] = struct.pack("<H", NEW_KEY)
    check(bytes(gui[at:at + 2]) == struct.pack("<H", NEW_KEY),
          "parameter descriptor field did not round-trip")
    check(struct.unpack_from("<IIHH", gui, off_b(PARAM_DESC)) == (7, NEW_KEY, 0, 0),
          "GUI-7 parameter descriptor did not receive 0x46")
    print("  descriptor %#x: key %#x -> %#x (i-Finish params -> Monotone params)"
          % (PARAM_DESC, OLD_KEY, NEW_KEY))
    return gui


def patch_blob_b_v4(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress",
          "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    v3.patch_scp_descriptors(gui)
    v3.patch_menus(gui)
    patch_param_descriptor(gui)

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

    ver = 0x1f00
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x1f00")

    new_main = patch_blob_b_v4(patch_validator(b0["plain"]))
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
