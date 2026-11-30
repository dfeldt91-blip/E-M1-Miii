#!/usr/bin/env python3
"""patch_ifinish_full_mono_v2.py - full Monochrome II in the i-Finish slot.

  python3 tools/patch_ifinish_full_mono_v2.py IN.BIN OUT.BIN \
      [--version 0x1c00] [--report]

E-M1 Mark III 1.6 only. Corrected follow-up to patch_ifinish_full_mono.py.

Camera result from v1: the i-Finish label and monochrome rendering were live,
but ALL i-Finish SCP cells remained. That disproved the preset-SCP list rewrite
at 0x611c9a26. This build keeps the proven parts and instead retargets GUI 7's
setting ID from 0x157 (i-Finish) to 0x15c (Monotone).

Changes:

  1. Block 0: copy the stock Monotone entry of setting 0x6f into validator slot
     0 (i-Finish, GUI value 7), so capture uses the stock Monotone engine while
     the slot keeps a separate GUI value and stored settings.
  2. Blob B 20-byte records at 0x611cea9c and 0x611cedbc: change the setting
     ID from 0x157 to 0x15c, keeping GUI value 7.
  3. Blob B setting->SCP record at 0x611c22b8: change record 0's low u16 from
     0x157 to 0x15c. Its secondary fields already match Monotone.
  4. Blob B Picture Mode menus: move the i-Finish row after stock Monotone
     (GUI value 3) and label it "Monochrome II". The stock Monotone row is
     left unchanged.
  5. Block 1 English strings 0x091, 0x252 and 0xca9: replace every user-visible
     "i-Enhance" label with "Monochrome II", keeping icon prefix codes.

Deliberately NOT changed: the preset-SCP list at 0x611c9a26, the selector keys
at 0x611ca080, custom-setting pointers, and any Art Filter chain/dispatch data.

All stock bytes relied on are checked before writing. Blob B and block 1 are
repacked/verified; all block checksums are recomputed by olyfw.build_block.
This build is camera-untested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020

# Setting 0x6f validator (from tools/patch_mono_slots.py, verified on 1.6).
REC = 0x604da7bc
LIST = 0x604bc4f4
ALT = 0x604ae834
ELEM, N_STOCK = 64, 26
STOCK_REC = bytes.fromhex("6f008000f4c44b6034e84a608006400000060000")
STOCK_ALT = [7, 0, 1, 2, 5, 3, 6, 0x14, 0x1c, 0x15, 8, 9, 10, 11, 12, 13, 14,
             15, 16, 17, 18, 19, 0x1a, 0x1b, 0x3c, 0x3f]
I_IFINISH, I_MONO1 = 0, 5

# Blob B.
BLOB_B, BLOB_B_OFF, BLOB_END = 0x60c6c000, 0xc4afe0, 0x612f1000
MENU_DESCS = (0x611af718, 0x61206bc8, 0x6128837c)
MENU_HEAD = [7, 0, 1, 2, 5, 3, 6, 0x14, 0x1c, 0x15]
STR_IFINISH = 0x091

# GUI 7 -> setting-ID retarget. 0x157 = MODE_COLORTONE_I_FINISH_ONOFF;
# 0x15c = MODE_COLORTONE_MONOCHROME_ONOFF. These 20-byte records keep their
# GUI word (7) and only change the setting ID at +4.
SETTING_RECORDS = (0x611cea9c, 0x611cedbc)
SETTING_MONO_REF_STARTS = (0x611ceafc, 0x611cee1c)
SETTING_IFINISH = 0x157
SETTING_MONO = 0x15c

# Setting -> SCP map. Record 0's secondary fields already match the Monotone
# reference record at 0x611c22f8, so only the low u16 changes.
SCP_MAP_REC = 0x611c22b8
SCP_MAP_MONO_REF = 0x611c22f8
SCP_MAP_IFINISH = bytes.fromhex("5701070046004f00ffffffffffffffff")
SCP_MAP_MONO = bytes.fromhex("5c01070046004f00ffffffffffffffff")

# The v1 preset-SCP list rewrite was disproved on camera; verify that this
# build leaves the stock list untouched.
SCP_I_FINISH_LIST = 0x611c9a26
SCP_I_FINISH_STOCK = struct.pack("<5H", 0x128, 0x127, 0x129, 0x136, 0x12a)

# English language section (block 1).
B1_FLASH = 0x42400000
LANG_SECTION = 8
LANG_TAB = 0x32c9c
LANG_COUNT = 3929
LANG_RAM = 0xa402b560
LANG_TRAILER = "OlympusLanguage_enutft"
LANG_REPLACEMENTS = (
    (0x091, "i-Enhance", "Monochrome II"),
    (0x252, "@A015@i-Enhance", "@A015@Monochrome II"),
    (0xca9, "@A089@i-Enhance", "@A089@Monochrome II"),
)


def off(addr):
    return addr - BASE


def off_b(addr):
    return addr - BLOB_B


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def check_record(gui, addr, key, lp, n):
    got = struct.unpack_from("<3I", gui, off_b(addr))
    check(got == (key, lp, n),
          "selector record %#x differs from stock: %s" % (addr, [hex(x) for x in got]))


def patch_validator(main):
    m = bytearray(main)
    check(m[off(REC):off(REC) + 20] == STOCK_REC, "validator record of 0x6f differs from stock")
    alt = list(struct.unpack_from("<%dI" % N_STOCK, m, off(ALT)))
    check(alt == STOCK_ALT, "stock GUI value list differs")

    mono = bytes(m[off(LIST) + ELEM * I_MONO1:off(LIST) + ELEM * (I_MONO1 + 1)])
    ifinish = bytes(m[off(LIST) + ELEM * I_IFINISH:off(LIST) + ELEM * (I_IFINISH + 1)])
    check(ifinish[0] == 7 and mono[0] == 5, "stock 0x6f entries differ")
    m[off(LIST) + ELEM * I_IFINISH:off(LIST) + ELEM * (I_IFINISH + 1)] = mono
    print("  validator: i-Finish slot -> stock Monotone pipeline {5,1}")
    return bytes(m)


def patch_blob_b(main):
    check(bytes(main[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "stock blob B does not round-trip identically")

    # GUI 7 still carries the i-Finish setting ID 0x157 even after the v1
    # validator/label patch. Retarget only the two GUI-7 holding records and
    # the setting->SCP map to the stock Monotone ID 0x15c.
    rec_ifinish = bytes.fromhex("0700000057010000070000000000000000000000")
    rec_mono = bytes.fromhex("030000005c010000030000000000000000000000")
    for at, ref_start in zip(SETTING_RECORDS, SETTING_MONO_REF_STARTS):
        start = off_b(at - 4)
        check(bytes(gui[start:start + 20]) == rec_ifinish,
              "GUI-7 setting record %#x differs from stock" % (at - 4))
        check(bytes(gui[off_b(ref_start):off_b(ref_start) + 20]) == rec_mono,
              "Monotone setting reference %#x differs from stock" % ref_start)
        struct.pack_into("<I", gui, off_b(at), SETTING_MONO)
    print("  setting ID: GUI 7 records 0x157 -> 0x15c (2 records)")

    map_at = off_b(SCP_MAP_REC)
    ref_at = off_b(SCP_MAP_MONO_REF)
    check(bytes(gui[map_at:map_at + 16]) == SCP_MAP_IFINISH,
          "setting->SCP record 0 differs from stock")
    check(bytes(gui[ref_at:ref_at + 16]) == SCP_MAP_MONO.replace(b"\x07\x00", b"\x03\x00", 1),
          "Monotone setting->SCP reference differs from stock")
    gui[map_at] = SETTING_MONO & 0xff
    print("  setting->SCP map: record 0 low u16 0x157 -> 0x15c")

    # The v1 preset-SCP list rewrite was disproved on camera. Verify the stock
    # i-Finish list is still present and leave it untouched.
    scp_at = off_b(SCP_I_FINISH_LIST)
    check(bytes(gui[scp_at:scp_at + 10]) == SCP_I_FINISH_STOCK,
          "stock i-Finish preset-SCP list differs unexpectedly")
    print("  preset-SCP list: left at stock i-Finish values (no v1 rewrite)")

    # Picture Mode menus: move i-Finish after stock Monotone (GUI value 3).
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


def patch_lang(blk1):
    d = bytearray(blk1)
    a, n = struct.unpack_from("<II", d, 16 * LANG_SECTION)
    o = a - B1_FLASH
    sec = bytearray(d[o:o + n])
    tab_end = LANG_TAB + 4 * LANG_COUNT
    t = bytes(sec).find(LANG_TRAILER.encode("utf-16le"))
    check(t > tab_end, "language trailer not found")
    t_end = t + len(LANG_TRAILER.encode("utf-16le")) + 2
    check(t_end <= n, "language trailer overruns the section")

    used = []

    def bounds(sid):
        p = struct.unpack_from("<I", sec, LANG_TAB + 4 * sid)[0]
        s = p - LANG_RAM
        check(0 <= s < len(sec), "string %#x pointer out of range" % sid)
        e = s
        while e + 1 < len(sec) and sec[e:e + 2] != b"\0\0":
            e += 2
        check(e + 2 <= len(sec), "string %#x is not terminated" % sid)
        return s, e + 2

    def allocate(raw):
        for lo, hi in ((tab_end, t), (t_end, n)):
            for at in range(lo + (lo & 1), hi - len(raw) + 1, 2):
                if any(at < b and a < at + len(raw) for a, b in used):
                    continue
                if all(c == 0 for c in sec[at:at + len(raw)]):
                    sec[at:at + len(raw)] = raw
                    used.append((at, at + len(raw)))
                    return at
        check(False, "not enough even-aligned free space for string %r" % raw)

    for sid, old, new in LANG_REPLACEMENTS:
        s, e = bounds(sid)
        current = bytes(sec[s:e - 2]).decode("utf-16le")
        check(current == old or current == new,
              "string %#x is neither %r nor %r (got %r)" % (sid, old, new, current))
        if current == new:
            if s >= tab_end:
                used.append((s, e))
            continue
        raw = new.encode("utf-16le") + b"\0\0"
        if len(new) <= len(old):
            sec[s:s + 2 * len(old)] = new.ljust(len(old)).encode("utf-16le")
            used.append((s, s + 2 * len(old)))
        else:
            at = allocate(raw)
            struct.pack_into("<I", sec, LANG_TAB + 4 * sid, LANG_RAM + at)

    for sid, _old, new in LANG_REPLACEMENTS:
        s, e = bounds(sid)
        current = bytes(sec[s:e - 2]).decode("utf-16le")
        check(current.rstrip() == new, "string %#x did not round-trip" % sid)

    d[o:o + n] = sec
    print("  language: 0x091/0x252/0xca9 -> Monochrome II")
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
          and b0["info"]["flags"] == 0x100, "first block is not the E-M1 III main code block")

    ver = 0x1c00
    if "--version" in argv:
        ver = int(argv[argv.index("--version") + 1], 0)
    check(0 < ver <= 0xffff, "--version must be a 16-bit hex value, e.g. 0x1c00")

    new_main = patch_blob_b(patch_validator(b0["plain"]))
    new_b1 = patch_lang(blocks[1]["plain"])

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            check(struct.unpack_from("<H", head, 16)[0] == struct.unpack_from("<H", tail, 16)[0],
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
    print("wrote %s  sha256 %s  version %#x" % (dst, hashlib.sha256(out).hexdigest(), ver))
    if "--report" in argv:
        diff = [i for i in range(len(fw)) if fw[i] != out[i]]
        print("  file bytes changed: %d" % len(diff))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
