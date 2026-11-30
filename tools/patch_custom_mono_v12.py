#!/usr/bin/env python3
"""patch_custom_mono_v12.py - v10 plus a monochrome stock Custom slot.

  python3 tools/patch_custom_mono_v12.py IN.BIN OUT.BIN \
      [--version 0x2700] [--report]

E-M1 Mark III 1.6 only. This is Candidate A from
docs/CUSTOM_PICTURE_PROFILE_PROBE.md, built on the camera-passed v10 baseline.

v10 changes validator slot 0 (i-Finish, GUI 7) from {7,0} to {5,0} and leaves
everything else alone. v12 keeps every v10 patch and additionally changes
validator slot 6 (Custom, GUI 6):

    stock slot 6 (Custom):   {6,0}
    v12   slot 6 (Custom):   {5,1}   <- copied from stock Monotone

The ALT/GUI value list is unchanged, so the main menu still selects Custom with
GUI value 6. The stock Monotone slot 5 remains {5,1}; validator reverse lookup
returns ALT[first_match], so {5,1} still maps back to GUI 3 (Monotone). This
avoids the duplicate-{5,0} ambiguity that would occur if v10 were chained with
a Custom {5,0} patch.

The Custom name row and block-1 language strings are untouched: the new mono
slot stays visibly "Custom". The Custom 0xd3 base/SCP path is also untouched;
its cells still follow the current 0xd3 base value. That is INFERRED, not
camera-proven.

Deliberately NOT included:

  * any change to the v10 i-Finish validator compound, ALT list or Monotone entry.
  * any Custom label/string patch.
  * any 0xd3 default, remap or SCP-selector patch.
  * any v11 map1 correction.
  * any code injection, Art Filter chain/dispatch change or EXIF override.

Restore official 1.6 before any camera test. The user flashes; this tool only
writes a file.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import patch_ifinish_full_mono_v10 as v10  # noqa: E402
import patch_ifinish_full_mono_v8 as v8  # noqa: E402
from patch_ifinish_full_mono import (  # noqa: E402
    LIST, ALT, ELEM, N_STOCK, I_IFINISH, I_MONO1, off, check, patch_lang,
)

PIPELINE_OFF, FILTER_OFF = 0, 4
I_CUSTOM = 6
CUSTOM_PIPELINE, CUSTOM_FILTER = 5, 1


def entry(main, idx):
    o = off(LIST) + ELEM * idx
    return bytearray(main[o:o + ELEM])


def pair(buf):
    return (struct.unpack_from("<I", buf, PIPELINE_OFF)[0],
            struct.unpack_from("<I", buf, FILTER_OFF)[0])


def patch_validator_custom(main):
    """Change only Custom's validator entry from {6,0} to {5,1}."""
    m = bytearray(main)
    alt = list(struct.unpack_from("<%dI" % N_STOCK, m, off(ALT)))
    check(alt[I_IFINISH] == 7 and alt[I_MONO1] == 3 and alt[I_CUSTOM] == 6,
          "stock GUI ALT values changed unexpectedly")

    ifinish = entry(m, I_IFINISH)
    mono = entry(m, I_MONO1)
    custom = entry(m, I_CUSTOM)
    check(pair(ifinish) == (5, 0),
          "v10 i-Finish entry is %r, expected (5, 0)" % (pair(ifinish),))
    check(pair(mono) == (5, 1),
          "stock Monotone entry is %r, expected (5, 1)" % (pair(mono),))
    check(pair(custom) == (6, 0),
          "stock Custom entry is %r, expected (6, 0)" % (pair(custom),))

    new = bytearray(custom)
    struct.pack_into("<I", new, PIPELINE_OFF, CUSTOM_PIPELINE)
    struct.pack_into("<I", new, FILTER_OFF, CUSTOM_FILTER)
    check(pair(new) == (CUSTOM_PIPELINE, CUSTOM_FILTER),
          "Custom validator entry did not round-trip")
    check(bytes(new) == bytes(mono),
          "Custom {5,1} entry must match stock Monotone byte-for-byte")
    check(bytes(new) != bytes(ifinish),
          "Custom entry must differ from v10 i-Finish {5,0}")

    o = off(LIST) + ELEM * I_CUSTOM
    m[o:o + ELEM] = new
    check(pair(entry(m, I_IFINISH)) == (5, 0), "v10 i-Finish entry changed")
    check(pair(entry(m, I_MONO1)) == (5, 1), "stock Monotone entry changed")

    print("  validator index %d (GUI 6): {6,0} -> {5,1} (stock Monotone)"
          % I_CUSTOM)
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

    ver = 0x2700
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2700")

    patched = v10.patch_validator_v10(b0["plain"])
    patched = patch_validator_custom(patched)
    patched = v8.patch_blob_b_v8(patched)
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
