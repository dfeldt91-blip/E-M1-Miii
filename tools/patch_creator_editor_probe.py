#!/usr/bin/env python3
"""
patch_creator_editor_probe.py - open the stock Color Creator SCP editor for a
Color Profile / Monochrome Profile Picture Mode (PROBE, experimental).

  python3 tools/patch_creator_editor_probe.py IN.BIN OUT.BIN [--pm 0x36] [--report]

IN.BIN must already carry the profile Picture Modes (tools/patch_profile_modes.py):
the SCP Picture Mode cell must be able to hold the value being probed.

What it changes (runtime addresses, base 0x60021020):

  the SCP INFO handler FUN_60e7e4e1 opens the creator screen only when the
  focused cell is Picture Mode (0x6f) and its value is 21 (Color Creator):

    60e7e5f5  a5 6f     CMP 0x6f,d1
    60e7e5f7  c9 57     BNE 0x60e7e64e
    60e7e5f9  58 08     MOV (8,SP),d0
    60e7e5fb  a0 15     CMP 0x15,d0          <- one-byte immediate
    60e7e5fd  c9 51     BNE 0x60e7e64e

  --pm (default 0x36 = Color Profile 1) replaces the 0x15 immediate. Only one
  value fits the immediate; run the probe for 0x36 (Color Profile 1) or 0x39
  (Mono Profile 1) separately. The site is inside blob B, which is unpacked,
  edited and recompressed (verified to decode back to the edit).

The screen still edits settings 0x267 / 0x268 (Color Creator hue/saturation):
this probe verifies the state-machine path, not the profile values.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF = 0x60C6C000, 0xC4AFE0
BLOB_END = 0x612F1000
SITE = 0x60E7E5FB          # CMP imm8,d0
STOCK = bytes.fromhex("a015")   # CMP 0x15,d0 (Color Creator)
# --redirect: point the screen's two item reads/bindings at profile settings
# (hue item -> sector cursor 0x43c, saturation item -> sector 1 value 0x399)
REDIRECT = [
    (0x60E02318, "2c6702", "2c3c04"),   # MOV 0x267,d0 -> MOV 0x43c,d0
    (0x60E0232D, "2c6802", "2c9903"),   # MOV 0x268,d0 -> MOV 0x399,d0
    (0x60E6F81A, "2d6702", "2d3c04"),   # MOV 0x267,d1 -> MOV 0x43c,d1
    (0x60E6F932, "2d6702", "2d9903"),   # MOV 0x267,d1 -> MOV 0x399,d1
]
PM = 0x36
if "--pm" in sys.argv:
    PM = int(sys.argv[sys.argv.index("--pm") + 1], 0)
if not 0 <= PM <= 0xff:
    sys.exit("--pm must be a byte value")


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390 and b0["info"]["flags"] == 0x100,
          "first block is not the E-M1 III main code block")
    m = bytearray(b0["plain"])
    # must be the profile build: 0x6f validator with the six new GUI values
    rec = struct.unpack_from("<IIH", m, off(0x604DA7BC) + 4)
    alt = list(struct.unpack_from("<32I", m, off(rec[1])))
    check(alt[-6:] == [0x36, 0x37, 0x38, 0x39, 0x3A, 0x3B],
          "input does not carry the six profile Picture Modes (run patch_profile_modes.py --all first)")

    bsz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    g = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(g)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + bsz]),
          "blob B does not recompress identically")
    o = SITE - BLOB_B
    check(bytes(g[o:o + 2]) == STOCK, "INFO gate site differs from stock")
    g[o:o + 2] = bytes([0xA0, PM])
    if "--redirect" in sys.argv:
        for addr, old, new in REDIRECT:
            p = addr - BLOB_B
            check(bytes(g[p:p + len(old) // 2]) == bytes.fromhex(old), "redirect site %#x differs" % addr)
            g[p:p + len(new) // 2] = bytes.fromhex(new)
            print("  redirect: %#x %s -> %s" % (addr, old, new))
    cg = olycompress.pack(bytes(g))
    check(len(cg) <= off(BLOB_END) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + bsz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < bsz:
        m[BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(cg))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(m, BLOB_B_OFF)[o:o + 2] == bytes([0xA0, PM]), "edit did not survive recompression")
    print("  INFO gate: CMP 0x15 -> CMP %#x at %#x (blob B %#x -> %#x)" % (PM, SITE, bsz, len(cg)))

    out = olyfw.build_block(b0["head"], bytes(m), b0["tail"])
    for b in blocks[1:]:
        out += olyfw.build_block(b["head"], b["plain"], b["tail"])
    check(len(out) == len(fw), "size changed")
    again = olyfw.unpack_blocks(out)
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    gg = olycompress.unpack(again[0]["plain"], BLOB_B_OFF)
    check(gg[o:o + 2] == bytes([0xA0, PM]), "edit missing from the output")
    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
