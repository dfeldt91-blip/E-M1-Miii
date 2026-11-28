#!/usr/bin/env python3
"""Make mechanical Single genuinely hideable from j/Y Settings.

  python3 tools/patch_drive_single_toggle.py IN.BIN OUT.BIN [--version 0x1f22]

The stock j/Y Settings check-list (Custom Menu D2) already contains a row for
setting 0x49d, MODE_TAKE_DRIVE_M_NORMAL_ONOFF (mechanical Single), but its label
is the unrelated art-filter string 0x288 ("Stop Motion").  v1 of this patch only
relabelled that row to sid 0x70 ("Single"); camera testing showed the checkbox
appeared but unchecking it did not remove Single from the Drive list.

v2 adds the missing visibility gate.  Menu values are accepted through
canSettingValue() in blob A (0x608d58ce).  A stub in the main block at
0x600d5b80 checks for (0xcc1 "drivemode", GUI value 0 = "Single") and reads
setting 0x49d with the core getter 0x602ca6a5.  If 0x49d is off the stub returns
false, so the validator rejects Single; the v2 camera test showed it greyed out
but still drawn in the SCP picker.  All other settings/values jump back to the
stock path.  The stub copies the original arguments to the callee-saved
registers before calling the getter, so the default "on" case is unchanged.

Blob B (the checkbox label) and blob A (the canSettingValue hook) are
recompressed and verified round-trip.  Nothing is hidden by default: 0x49d is
on in stock firmware and the user decides with Q in j/Y Settings.

Set MN10300_BIN to the mn10300-elf binutils directory to re-verify the embedded
stub bytes against STUB_SRC; the build itself uses the checked-in bytes.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_A_OFF, BLOB_A = 0x7e1fe0, 0x60803000
BLOB_B_OFF, BLOB_B, BLOB_END = 0xc4afe0, 0x60c6c000, 0x612f1000

# j/Y Settings check-list (Custom Menu D2, descriptor id 0x15, 19 rows).
DESC_PACKED = 0x612660fc
DESC_COND = 0x61265284
LIST_PTR = 0x61266104
ROW = 0x61265a60
COUNT = 0x13
STOCK_ROW = (0x49d, 3, 0x288, 0x61265218)
PATCHED_ROW = (0x49d, 4, 0x70, 0x61265218)

# canSettingValue(sid=d0, value=d1, a0=ctx) in blob A.  Five bytes at CAN_SITE
# are replaced by a 32-bit jump to STUB; CAN_BACK resumes the stock function.
CAN_SITE = 0x608d58d3
CAN_STOCK = bytes.fromhex("928386aaff")   # mov a0,a2 ; mov d0,d3 ; mov d1,d2 ; cmp -1,d2
CAN_BACK = 0x608d58d8
GET = 0x602ca6a5                           # core get(mode) wrapper, d0 = sid -> d0 = value
STUB, STUB_LEN = 0x600d5b80, 0x40

STUB_SRC = """mov a0,a2
mov d0,d3
mov d1,d2
cmp 0xcc1,d0
bne 1f
cmp 0,d1
bne 1f
add -16,sp
mov d0,(4,sp)
mov d1,(8,sp)
mov a0,(12,sp)
mov 0x49d,d0
call get,[],4
cmp 0,d0
bne 2f
clr d0
add 16,sp
ret [d2,d3,a2],16
2:
mov (4,sp),d0
mov (8,sp),d1
mov (12,sp),a0
mov d0,d3
mov d1,d2
add 16,sp
1:
cmp -1,d2
jmp back
"""

# Assembled at STUB with back=CAN_BACK and get=GET.  Kept inline so the build
# does not depend on an external assembler; STUB_SRC is verified when available.
STUB_CODE = bytes.fromhex(
    "92 83 86 fa c8 c1 0c c9 2f a5 00 c9 2b f8 fe f0 42 04 46 08 "
    "43 0c 2c 9d 04 dd 0c 4b 1f 00 00 04 a0 00 c9 09 00 f8 fe 10 "
    "df e0 10 58 04 59 08 5c 0c 83 86 f8 fe 10 aa ff dc 20 fd 7f 00"
)

# Block 2 setting-name table proves 0x49d is mechanical Single.
NAME_OFF = 0x204f3d4
NAME = b"MODE_TAKE_DRIVE_M_NORMAL_ONOFF"


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def verify_stub_source():
    gnu = os.environ.get("MN10300_BIN")
    if not gnu:
        return
    import patch_aspect  # noqa: E402
    asm = patch_aspect.assemble_syms(STUB_SRC, STUB, {"back": CAN_BACK, "get": GET})
    check(asm == STUB_CODE, "embedded stub differs from STUB_SRC")


def replace_blob(m, blob_off, raw):
    """Recompress raw GUI bytes into a block-0 image and verify the round trip."""
    c = olycompress.pack(bytes(raw))
    old_csz = struct.unpack_from("<I", m, blob_off + 16)[0]
    limit = BLOB_B_OFF if blob_off == BLOB_A_OFF else off(BLOB_END)
    check(len(c) <= limit - (blob_off + 32), "recompressed blob %#x does not fit" % blob_off)
    old_end = blob_off + 32 + old_csz
    m[blob_off + 32:blob_off + 32 + len(c)] = c
    if len(c) < old_csz:
        m[blob_off + 32 + len(c):old_end] = b"\xff" * (old_end - blob_off - 32 - len(c))
    struct.pack_into("<I", m, blob_off + 16, len(c))
    check(olycompress.unpack(m, blob_off) == bytes(raw),
          "blob %#x did not decode back to the edit" % blob_off)


def patch(main):
    m = bytearray(main)
    verify_stub_source()

    # --- blob A: canSettingValue hook -------------------------------------
    check(bytes(m[BLOB_A_OFF:BLOB_A_OFF + 11]) == b"olycompress", "blob A header not found")
    a = bytearray(olycompress.unpack(m, BLOB_A_OFF))
    check(olycompress.pack(bytes(a)) == bytes(m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 +
          struct.unpack_from("<I", m, BLOB_A_OFF + 16)[0]]), "blob A does not recompress identically")
    check(bytes(a[CAN_SITE - BLOB_A:CAN_SITE - BLOB_A + len(CAN_STOCK)]) == CAN_STOCK,
          "canSettingValue entry differs")
    check(set(m[off(STUB):off(STUB) + STUB_LEN]) == {0xff}, "stub area not free")
    a[CAN_SITE - BLOB_A:CAN_SITE - BLOB_A + 5] = b"\xdc" + struct.pack("<i", STUB - CAN_SITE)
    replace_blob(m, BLOB_A_OFF, a)
    check(bytes(olycompress.unpack(m, BLOB_A_OFF)[CAN_SITE - BLOB_A:
                  CAN_SITE - BLOB_A + 5]) == b"\xdc" + struct.pack("<i", STUB - CAN_SITE),
          "canSettingValue jump did not round-trip")
    m[off(STUB):off(STUB) + len(STUB_CODE)] = STUB_CODE
    check(bytes(m[off(STUB):off(STUB) + len(STUB_CODE)]) == STUB_CODE,
          "stub did not round-trip")
    print("  canSettingValue: hook %#x -> stub %#x (%d B)" % (CAN_SITE, STUB, len(STUB_CODE)))

    # --- blob B: make the existing checkbox say "Single" -------------------
    check(bytes(m[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    b = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(b)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 +
          struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]]), "blob B does not recompress identically")
    g = lambda x: x - BLOB_B  # noqa: E731
    check(struct.unpack_from("<I", b, g(DESC_PACKED))[0] == (COUNT << 16) | 0x15,
          "j/Y Settings descriptor differs")
    check(struct.unpack_from("<I", b, g(DESC_COND))[0] == 0xbd60004,
          "j/Y Settings label differs")
    check(struct.unpack_from("<I", b, g(LIST_PTR))[0] == ROW, "j/Y Settings list pointer differs")
    check(struct.unpack_from("<IHHI", b, g(ROW)) == STOCK_ROW, "mechanical Single row differs")
    struct.pack_into("<IHHI", b, g(ROW), *PATCHED_ROW)
    replace_blob(m, BLOB_B_OFF, b)
    out_b = olycompress.unpack(m, BLOB_B_OFF)
    check(struct.unpack_from("<IHHI", out_b, g(ROW)) == PATCHED_ROW,
          "patched checkbox row did not round-trip")
    print("  j/Y Settings: mechanical Single row %#x label sid %#x -> %#x"
          % (ROW, STOCK_ROW[2], PATCHED_ROW[2]))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    check(bytes(blocks[2]["plain"][NAME_OFF:NAME_OFF + len(NAME)]) == NAME,
          "setting 0x49d name differs")
    new_main = patch(blocks[0]["plain"])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x1f22
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                     struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
