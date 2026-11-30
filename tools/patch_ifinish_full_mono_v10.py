#!/usr/bin/env python3
"""patch_ifinish_full_mono_v10.py - v8 plus a distinct compound validator entry.

  python3 tools/patch_ifinish_full_mono_v10.py IN.BIN OUT.BIN \
      [--version 0x2500] [--report]

E-M1 Mark III 1.6 only. This is v8's unique-ID route, but the i-Finish validator
entry is changed more conservatively:

  stock index 0 (i-Finish): {pipeline 7, filter 0}
  v8    index 0             {pipeline 5, filter 1}  <- copied from Monotone
  v10   index 0             {pipeline 5, filter 0}  <- only pipeline changed

The ALT/GUI list stays stock: index 0 = GUI 7, index 5 = GUI 3.

Why: 0x602dc296 converts a validator compound back to a GUI value. It calls
0x602dc042 -> 0x602dc102 -> 0x602dc074; for type 6 that routine memcmps the
entire 64-byte entry (via 0x60024080) and returns ALT[first_match]. v8 made
index 0 and index 5 identical ({5,1}), so the first match always mapped to one
GUI. v9 swapped the ALT values and only reversed the cross-talk. v10 leaves the
two 64-byte compounds distinct:

  Monochrome II: {5,0} -> first match index 0 -> GUI 7
  Monotone:      {5,1} -> first match index 5 -> GUI 3

Deliberately NOT included:

  * v9's ALT-list GUI swap.
  * any validator/alt-list extension or new entry.
  * any change to the stock Monotone entry at index 5.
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
from patch_ifinish_full_mono import (  # noqa: E402
    REC, LIST, ALT, ELEM, N_STOCK, I_IFINISH, I_MONO1, STOCK_REC, STOCK_ALT,
    off, check, patch_lang,
)

PIPELINE_OFF = 0
FILTER_OFF = 4
STOCK_IF_PIPELINE, STOCK_IF_FILTER = 7, 0
STOCK_MONO_PIPELINE, STOCK_MONO_FILTER = 5, 1
V10_PIPELINE = 5


def patch_validator_v10(main):
    """Change only i-Finish's pipeline u32 from 7 to 5; keep filter 0."""
    m = bytearray(main)
    check(m[off(REC):off(REC) + 20] == STOCK_REC,
          "validator record of 0x6f differs from stock")
    alt = list(struct.unpack_from("<%dI" % N_STOCK, m, off(ALT)))
    check(alt == STOCK_ALT, "stock GUI value list differs")

    i0 = off(LIST) + ELEM * I_IFINISH
    i5 = off(LIST) + ELEM * I_MONO1
    ifinish = bytes(m[i0:i0 + ELEM])
    mono = bytes(m[i5:i5 + ELEM])
    got = (struct.unpack_from("<I", ifinish, PIPELINE_OFF)[0],
           struct.unpack_from("<I", ifinish, FILTER_OFF)[0])
    mono_got = (struct.unpack_from("<I", mono, PIPELINE_OFF)[0],
                struct.unpack_from("<I", mono, FILTER_OFF)[0])
    check(got == (STOCK_IF_PIPELINE, STOCK_IF_FILTER),
          "stock i-Finish validator entry is %r, expected %r"
          % (got, (STOCK_IF_PIPELINE, STOCK_IF_FILTER)))
    check(mono_got == (STOCK_MONO_PIPELINE, STOCK_MONO_FILTER),
          "stock Monotone validator entry is %r, expected %r"
          % (mono_got, (STOCK_MONO_PIPELINE, STOCK_MONO_FILTER)))

    new = bytearray(ifinish)
    struct.pack_into("<I", new, PIPELINE_OFF, V10_PIPELINE)
    new_tuple = (struct.unpack_from("<I", new, PIPELINE_OFF)[0],
                 struct.unpack_from("<I", new, FILTER_OFF)[0])
    check(new_tuple == (V10_PIPELINE, STOCK_IF_FILTER),
          "v10 validator entry did not round-trip")
    check(bytes(new) != mono,
          "v10 i-Finish entry must differ from stock Monotone entry")

    m[i0:i0 + ELEM] = new
    check(bytes(m[i5:i5 + ELEM]) == mono,
          "stock Monotone entry changed unexpectedly")
    print("  validator index %d: pipeline %d -> %d, filter %d kept (distinct from Monotone)"
          % (I_IFINISH, STOCK_IF_PIPELINE, V10_PIPELINE, STOCK_IF_FILTER))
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

    ver = 0x2500
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x2500")

    patched = patch_validator_v10(b0["plain"])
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
