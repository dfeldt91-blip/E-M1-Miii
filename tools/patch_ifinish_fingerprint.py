#!/usr/bin/env python3
"""patch_ifinish_fingerprint.py - label-only SCP source diagnostic.

  python3 tools/patch_ifinish_fingerprint.py IN.BIN OUT.BIN \
      [--version 0x1d00] [--report]

E-M1 Mark III 1.6 only. This does not change any engine, validator, curve,
chain, setting ID, selector, list or custom-setting pointer. It only replaces
selected English UI strings with visible markers of the form Sxxxx, where xxxx
is the exact language string ID. This lets a camera test report which string ID
is behind each displayed SCP cell.

No capture/playback behaviour is intended to change. Restore official 1.6 before
testing; the user does all flashing.
"""
import hashlib
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

B1_FLASH = 0x42400000
LANG_SECTION = 8
LANG_TAB = 0x32c9c
LANG_COUNT = 3929
LANG_RAM = 0xa402b560

# sid: expected stock English text (icon prefix shown where present).
LABELS = {
    0x005b: "Contrast",
    0x0100: "Sharpness",
    0x00e3: "Saturation",
    0x0236: "Saturation",
    0x0266: "Effect",
    0x0247: "@A033@Dramatic Tone",
    0x0248: "Gradation",
    0x0249: "Color Filter",
    0x02f8: "Filter Type",
    0x024a: "Monochrome Color",
    0x003e: "Dramatic Tone",
    0x008c: "Gradation High Key",
    0x008d: "Gradation Low Key",
    0x008e: "Gradation Normal",
}

PREFIX_RE = re.compile(r"^(@A[0-9A-Fa-f]{3}@)")


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_lang(blk1):
    d = bytearray(blk1)
    a, n = struct.unpack_from("<II", d, 16 * LANG_SECTION)
    o = a - B1_FLASH
    sec = bytearray(d[o:o + n])

    def bounds(sid):
        check(sid < LANG_COUNT, "string id %#x is outside the language table" % sid)
        p = struct.unpack_from("<I", sec, LANG_TAB + 4 * sid)[0]
        s = p - LANG_RAM
        check(0 <= s < n, "string %#x pointer out of range" % sid)
        e = s
        while e + 1 < n and sec[e:e + 2] != b"\0\0":
            e += 2
        check(e + 2 <= n, "string %#x is not terminated" % sid)
        return s, e + 2

    for sid, expected in LABELS.items():
        s, e = bounds(sid)
        current = bytes(sec[s:e - 2]).decode("utf-16le")
        check(current == expected,
              "string %#x is %r, not stock %r" % (sid, current, expected))

        prefix = PREFIX_RE.match(current)
        icon = prefix.group(1) if prefix else ""
        marker = icon + "S%04X" % sid
        raw = marker.encode("utf-16le") + b"\0\0"
        check(len(raw) <= e - s, "marker for %#x does not fit" % sid)
        sec[s:s + len(raw)] = raw

    for sid in LABELS:
        s, e = bounds(sid)
        current = bytes(sec[s:e - 2]).decode("utf-16le")
        check(current == "S%04X" % sid or current.endswith("S%04X" % sid),
              "string %#x did not round-trip as a marker" % sid)

    d[o:o + n] = sec
    print("  language: %d SCP-candidate strings -> Sxxxx markers" % len(LABELS))
    return bytes(d)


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

    ver = 0x1d00
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x1d00")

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
        plain = new_b1 if i == 1 else b["plain"]
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")

    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"])
                       for b in again)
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
