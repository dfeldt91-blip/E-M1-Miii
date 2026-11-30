#!/usr/bin/env python3
"""patch_ifinish_full_mono_v9.py - v8 plus the 0x6f alt-list GUI-value swap.

  python3 tools/patch_ifinish_full_mono_v9.py IN.BIN OUT.BIN \
      [--version 0x2400] [--report]

E-M1 Mark III 1.6 only. This is v8 (unique i-Finish setting IDs with Monotone
definitions) plus one conservative data-table change:

  setting 0x6f GUI value list 0x604ae834:
    index 0: GUI 7 -> GUI 3
    index 5: GUI 3 -> GUI 7

Why: v8 copied the stock Monotone validator record into index 0, so indices 0
and 5 both contain pipeline 5. The camera result - original Monotone reverting
to Monochrome II - is consistent with a reverse lookup selecting the first
pipeline-5 record. Swapping only the GUI values makes that first record map to
stock Monotone, while GUI 7 still selects a pipeline-5 record and keeps v8's
unique i-Finish setting IDs. The reverse-lookup instruction is INFERRED, not
fully decoded.

Deliberately NOT included:

  * any change to validator record contents beyond v8's index-0 copy.
  * any change to the live GUI-ID cell tables or descriptor groups.
  * any EXIF string or numeric PictureMode override.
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
import patch_ifinish_full_mono_v8 as v8  # noqa: E402
from patch_ifinish_full_mono import check, off, patch_lang  # noqa: E402

# Setting 0x6f GUI value list (alt list) from the verified registry record.
ALT_LIST = 0x604ae834
IDX_IFINISH = 0
IDX_MONO = 5
STOCK_GUIS = (7, 3)
V9_GUIS = (3, 7)


def patch_alt_gui_swap(main):
    """Swap the GUI values at alt-list indices 0 and 5, leave records untouched."""
    m = bytearray(main)
    a0 = off(ALT_LIST) + 4 * IDX_IFINISH
    a5 = off(ALT_LIST) + 4 * IDX_MONO
    got0, = struct.unpack_from("<I", m, a0)
    got5, = struct.unpack_from("<I", m, a5)
    check((got0, got5) == STOCK_GUIS,
          "alt list %#x indices %d/%d are %#x/%#x, expected %#x/%#x"
          % (ALT_LIST, IDX_IFINISH, IDX_MONO, got0, got5, *STOCK_GUIS))
    struct.pack_into("<I", m, a0, V9_GUIS[0])
    struct.pack_into("<I", m, a5, V9_GUIS[1])
    back0, = struct.unpack_from("<I", m, a0)
    back5, = struct.unpack_from("<I", m, a5)
    check((back0, back5) == V9_GUIS, "alt-list GUI swap did not round-trip")
    print("  alt list %#x: index %d GUI %#x -> %#x; index %d GUI %#x -> %#x"
          % (ALT_LIST, IDX_IFINISH, got0, back0, IDX_MONO, got5, back5))
    return bytes(m)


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

    ver = 0x2400
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2400")

    patched = v8.patch_validator(b0["plain"])
    patched = v8.patch_blob_b_v8(patched)
    new_main = patch_alt_gui_swap(patched)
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
