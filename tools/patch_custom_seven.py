#!/usr/bin/env python3
"""Custom seven-look prototype (E-M1 Mark III 1.6), corrected build.

  python3 tools/patch_custom_seven.py IN.BIN OUT.BIN [--version 0x3401]

The original 0x3400 build is UNSAFE: its fresh virtual SIDs had valid property
storage but no valid GUI registry metadata, so SCP options were wrong and
selecting them rebooted the camera. See docs/CUSTOM_SEVEN_PROTOTYPE.md.

This version assigns four unused low SIDs that already have registry records
and copies the stock 0xce/0xcd/0xcf/0xd0 option metadata onto those records in
place. See docs/CUSTOM_SEVEN_PROTOTYPE_V2.md. Camera-tested FAIL: SCP changes
reboot and the values will not change in Custom's main-menu screen. Do not use.

This adds a seventh selectable entry to the stock Custom slot's own base-mode
picker. The main Picture Mode list is untouched. The seventh value is 0xd3=4,
with validator compound {5,2} (Monotone + filter 2), which was one of the
distinct compounds used by the old --all31 experiment.

Unlike --all31, this prototype also extends every consumer that was hardcoded
to six Custom base looks:

  * 0xd3 validator list/ALT (6 -> 7 entries)
  * Custom labels/name lists (6 -> 7 entries)
  * colour look table/gmap (six -> seven 60-byte looks)
  * 0x60df4964 SCP builder loop/selector table (6 -> 7 rows)
  * 0x611cfdf0 remap lists (new virtual SIDs for the new look)
  * 0x60e0783f detail actuator tables/loops (6 -> 7 rows)

The four new adjustment SIDs are unused low SIDs from the audited pool in
docs/V3300_ROUTE_RESEARCH.md. Each has converter 0, a unique signed-8-bit
property key and a {count=1, default=0} descriptor. Their existing generic
registry records are replaced in place with copies of the stock SCP option
metadata, so the GUI sees the same ranges as the first six looks.

The default seven looks are the camera-proven six from patch_looks.DEFAULT6
plus "ektar" as the new seventh entry. Use --looks k1,k2,k3,k4,k5,k6,k7 to
choose another set from looks_library.py.
The user alone flashes the output file. This tool only writes a firmware file.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_looks as pl  # noqa: E402

BASE = modcore.BASE
BLOB_B = pl.BLOB_B

# Main-block scratch space (verified all-0xff in official 1.6).
STUB = 0x600d5a00
GMAP = STUB + 0x8c
LOOKS = STUB + 0x94
NAMES = 0x600d5c40
VLIST = 0x600d5d00
ALT = 0x600d5f00
SCP = 0x600d6000
SCP_GEN = 0x600d6060
SCP_VIRT = 0x600d6070
REMAP_REC = 0x600d6100
REMAP_LIST = 0x600d6160
LABEL_A = 0x600d6300
LABEL_B = 0x600d6360
DETAIL_SHARP = 0x600d6400
DETAIL_CONTRAST = 0x600d6440
DETAIL_SAT = 0x600d6480
DETAIL_GRAD = 0x600d64c0

# New Custom base-look value and its unique validator compound.
NEW_VALUE = 4
NEW_PAIR = (5, 2)

# Four unused low SIDs from docs/V3300_ROUTE_RESEARCH.md. Each has a unique
# signed-8-bit property key, converter 0, a clean {count=1, default=0} key
# descriptor, and an existing generic registry record that stock tables never
# reference. patch_registry() copies the stock SCP option metadata onto them.
NEW_SIDS = {
    0xce: 0x0259,  # Sharpness
    0xcd: 0x074c,  # Contrast
    0xcf: 0x0213,  # Saturation
    0xd0: 0x02fe,  # Gradation
}
NEW_KEYS = {
    0x0259: 0xe941,
    0x074c: 0x3761,
    0x0213: 0xe1b1,
    0x02fe: 0xf171,
}

REGISTRY = 0x604da438
REGISTRY_COUNT = 0x58e
PROP_TABLE = 0x604e4d90
DESC_LO, DESC_HI = 0x600a1b24, 0x600cb4dc

# Stock GUI option records and the existing generic records to replace.
REG_STOCK = {
    0xce: 0x604dba2c,  # Sharpness
    0xcd: 0x604dbb30,  # Contrast
    0xcf: 0x604dbc20,  # Saturation
    0xd0: 0x604da898,  # Gradation
}
REG_NEW = {
    0xce: 0x604ddafc,  # SID 0x0259
    0xcd: 0x604e1300,  # SID 0x074c
    0xcf: 0x604dda0c,  # SID 0x0213
    0xd0: 0x604de9d4,  # SID 0x02fe
}

# Hardcoded-six consumers patched to seven.
REMAP = 0x611cfdf0               # generic-SID -> virtual-SID remap records
SCP_BASE_SITE = 0x60df499f       # MOV 0x611c9ac4,a3
SCP_BOUND_SITE = 0x60df49fb      # CMP 6,d2
REMAP_BASE_SITE = 0x60df7853     # MOV 0x611cfdf0,a3
DETAIL_SITES = (
    (0x60e079e9, 0x60e079fb, DETAIL_SHARP, 0xce),
    (0x60e07a11, 0x60e07a23, DETAIL_CONTRAST, 0xcd),
    (0x60e07a39, 0x60e07a4b, DETAIL_SAT, 0xcf),
    (0x60e07a61, 0x60e07a73, DETAIL_GRAD, 0xd0),
)

VALS = pl.MENU_ORDER + [NEW_VALUE]
DESC_REFS = pl.DESC_REFS


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def u16(img, a):
    return struct.unpack_from("<H", img, a - BASE)[0]


def u32(img, a):
    return struct.unpack_from("<I", img, a - BASE)[0]


def free(img, a, n):
    check(set(img[a - BASE:a - BASE + n]) == {0xff}, "area %#x..%#x is not free" % (a, a + n))


def put16(img, a, v):
    struct.pack_into("<H", img, a - BASE, v)


def put32(img, a, v):
    struct.pack_into("<I", img, a - BASE, v)


def imm32(site, addr, reg=0xd3):
    """MOV imm32,aN is fc dN <u32 addr> on MN10300."""
    return bytes((0xfc, reg)) + struct.pack("<I", addr)


def registry_records(img, sid):
    """All GUI registry record addresses whose SID is sid."""
    out = []
    for i in range(REGISTRY_COUNT):
        a = REGISTRY + 20 * i
        if u16(img, a) == sid:
            out.append(a)
    return out


def verify_new_sid_storage(img):
    """Check the audited property/key/descriptor shape of each replacement SID."""
    reverse = {v: k for k, v in NEW_SIDS.items()}
    for sid, key in NEW_KEYS.items():
        got, conv = struct.unpack_from("<HH", img, PROP_TABLE - BASE + 4 * sid)
        check(got == key and conv == 0,
              "SID %#x property entry differs: %#x/%d" % (sid, got, conv))
        check(key & 0x100 and (key & 7) != 2,
              "key %#x for SID %#x is not signed 8-bit" % (key, sid))
        dups = [s for s in range(0x900) if u16(img, PROP_TABLE + 4 * s) == key]
        check(dups == [sid], "key %#x is shared by SIDs %s" %
              (key, ", ".join(hex(s) for s in dups)))
        hits = []
        p = DESC_LO
        while p + 8 <= DESC_HI:
            k, cnt = struct.unpack_from("<HH", img, p - BASE)
            default = struct.unpack_from("<I", img, p + 4 - BASE)[0]
            if k == key and cnt == 1 and default == 0:
                hits.append(p)
            p += 4
        check(hits, "no clean {count=1, default=0} descriptor for key %#x" % key)
        expected = REG_NEW[reverse[sid]]
        check(registry_records(img, sid) == [expected],
              "SID %#x does not have exactly one registry record at %#x" % (sid, expected))
        rec_sid, attr, l1, l2, stride, total, unk = struct.unpack_from(
            "<HHIIHHI", img, expected - BASE)
        check((rec_sid, attr, l2, stride, total, unk) ==
              (sid, 0x80, 0, 2, 1, 0x100),
              "registry record %#x for SID %#x is not the expected generic form" %
              (expected, sid))


def verify_new_sids_unused(img):
    """Reject replacement SIDs already used by stock Custom adjustment tables."""
    used = set()
    for k in range(7):
        item, lp, cnt = struct.unpack_from("<HxxIH", img, REMAP - BASE + 12 * k)
        used.add(item)
        for i in range(cnt):
            used.add(u16(img, lp + 8 * i + 4))
    for k in range(6):
        _key, cnt, l1, l2 = struct.unpack_from("<HHII", img, 0x611c9ac4 - BASE + 12 * k)
        for lp in (l1, l2):
            for i in range(cnt):
                used.add(u16(img, lp + 2 * i))
    for base_site, _bound, _addr, _item in DETAIL_SITES:
        src = base_of_detail(base_site)
        for i in range(6):
            _key, sid = struct.unpack_from("<II", img, src - BASE + 8 * i)
            used.add(sid)
    clash = set(NEW_SIDS.values()) & used
    check(not clash, "replacement SIDs already used by stock tables: %s" %
          ", ".join(hex(s) for s in sorted(clash)))


def patch_registry(img):
    """Give the new SIDs the same GUI option metadata as the stock SCP cells."""
    for generic, sid in NEW_SIDS.items():
        src = REG_STOCK[generic]
        dst = REG_NEW[generic]
        check(u16(img, src) == generic,
              "stock registry SID at %#x differs" % src)
        rec = bytes(img[src - BASE:src - BASE + 20])
        rec_sid, attr, l1, l2, stride, total, unk = struct.unpack("<HHIIHHI", rec)
        if generic == 0xd0:
            check((attr, stride, total, unk) == (0x80, 0x100, 0x40, 0x600),
                  "stock Gradation registry shape differs")
        else:
            check((attr, l2, stride, total, unk) == (0x80, 0, 0xa, 2, 0x401),
                  "stock %#x registry shape differs" % generic)
        check(u16(img, dst) == sid and registry_records(img, sid) == [dst],
              "replacement registry record at %#x differs" % dst)
        img[dst - BASE:dst - BASE + 20] = struct.pack("<H", sid) + rec[2:]
    print("  registry: stock SCP option metadata copied onto four unused SIDs")


def verify_registry(img):
    for generic, sid in NEW_SIDS.items():
        src = REG_STOCK[generic]
        dst = REG_NEW[generic]
        want = struct.pack("<H", sid) + bytes(img[src - BASE + 2:src - BASE + 20])
        check(bytes(img[dst - BASE:dst - BASE + 20]) == want,
              "registry record for SID %#x was not copied correctly" % sid)


def verify_stock(img):
    check(u32(img, pl.PM_LIST + pl.PM_ELEM * pl.CUSTOM_IDX) == 6,
          "Custom picture-mode entry differs")
    check(bytes(img[pl.SITE - BASE:pl.SITE - BASE + 5]) == pl.SITE_STOCK,
          "colour builder call differs")
    check(bytes(img[pl.SITE - BASE - len(pl.SITE_PRE):pl.SITE - BASE]) == pl.SITE_PRE,
          "colour selector differs")
    check(bytes(img[pl.REC_D3 - BASE:pl.REC_D3 - BASE + 20]) == pl.REC_D3_STOCK,
          "0xd3 validator record differs")
    check(img[SCP_BASE_SITE - BASE:SCP_BASE_SITE - BASE + 6] ==
          imm32(SCP_BASE_SITE, 0x611c9ac4),
          "SCP selector base instruction differs")
    check(img[SCP_BOUND_SITE - BASE:SCP_BOUND_SITE - BASE + 2] == b"\xaa\x06",
          "SCP selector bound differs")
    check(img[REMAP_BASE_SITE - BASE:REMAP_BASE_SITE - BASE + 6] ==
          imm32(REMAP_BASE_SITE, REMAP),
          "remap base instruction differs")
    for base_site, bound_site, _addr, _item in DETAIL_SITES:
        check(img[base_site - BASE:base_site - BASE + 6][:2] == b"\xfc\xd0",
              "detail table base instruction differs at %#x" % base_site)
        check(img[bound_site - BASE:bound_site - BASE + 2] in (b"\xaa\x06", b"\xaa\x02", b"\xa5\x01"),
              "detail bound differs at %#x" % bound_site)
    for ref in pl.DESC_REFS:
        check(u32(img, ref) in pl.LABEL_LISTS and u32(img, ref + 4) == 6,
              "Custom label descriptor %#x differs" % ref)


def reserve(img):
    free(img, STUB, pl.LOOKS_OFF + 7 * 60)
    free(img, NAMES, 0x80)
    free(img, VLIST, 64 * 7)
    free(img, ALT, 4 * 7)
    free(img, SCP, 12 * 7)
    free(img, SCP_GEN, 2 * 5)
    free(img, SCP_VIRT, 2 * 5)
    free(img, REMAP_REC, 12 * 7)
    free(img, REMAP_LIST, 8 * 30)
    free(img, LABEL_A, 12 * 8)
    free(img, LABEL_B, 12 * 8)
    for _a, _b, addr, _item in DETAIL_SITES:
        free(img, addr, 8 * 7)


def patch_engine(img, keys):
    check(len(keys) == 7 and all(k in pl.LOOKS for k in keys), "seven known looks are needed")
    e = pl.PM_LIST + pl.PM_ELEM * pl.CUSTOM_IDX
    img[e - BASE:e - BASE + pl.PM_ELEM] = struct.pack("<I", 11) + bytes(pl.PM_ELEM - 4)
    img[STUB - BASE:STUB - BASE + len(pl.CODE6)] = pl.CODE6
    gmap = [0] * 8
    for i, g in enumerate(pl.MENU_ORDER):
        gmap[g] = i
    gmap[NEW_VALUE] = 6
    img[GMAP - BASE:GMAP - BASE + 8] = bytes(gmap)
    data = b""
    for k in keys:
        hues, lights, sats = pl.look_values(pl.LOOKS[k])
        data += b"".join(struct.pack("<hh", h, l) for h, l in zip(hues, lights))
        data += bytes(s & 0xff for s in sats)
    check(len(data) == 7 * 60, "look table size differs")
    img[LOOKS - BASE:LOOKS - BASE + len(data)] = data
    img[pl.SITE - BASE:pl.SITE - BASE + 5] = pl.JMP
    print("  colour engine: 7 looks at %#x, gmap %#x, stub %#x" % (LOOKS, GMAP, STUB))


def patch_validator(img):
    stock = bytes(img[pl.D3_LIST - BASE:pl.D3_LIST - BASE + 64 * 6])
    nat = stock[64 * 2:64 * 3]                  # Natural {2,0,...}
    check(struct.unpack_from("<I", nat)[0] == 2 and set(nat[4:]) == {0},
          "Natural validator entry differs")
    extra = struct.pack("<II", *NEW_PAIR) + nat[8:]
    img[VLIST - BASE:VLIST - BASE + 64 * 7] = stock + extra
    alt = list(struct.unpack_from("<6I", img, pl.D3_ALT - BASE))
    check(alt == list(pl.MENU_ORDER), "0xd3 ALT list differs")
    img[ALT - BASE:ALT - BASE + 4 * 7] = struct.pack("<7I", *VALS)
    put32(img, pl.REC_D3 + 4, VLIST)
    put32(img, pl.REC_D3 + 8, ALT)
    put16(img, pl.REC_D3 + 12, 64 * 7)
    print("  0xd3 validator: 6 -> 7 entries, new GUI %d = {%d,%d}" %
          (NEW_VALUE, NEW_PAIR[0], NEW_PAIR[1]))


def patch_remap(img):
    off = 0
    for k in range(7):
        a = REMAP + 12 * k
        item, lp, cnt = struct.unpack_from("<HxxIH", img, a - BASE)
        data = bytes(img[lp - BASE:lp - BASE + 8 * cnt])
        if item in NEW_SIDS:
            data += struct.pack("<IHH", NEW_VALUE, NEW_SIDS[item], 0)
            cnt += 1
        dst = REMAP_LIST + off
        img[dst - BASE:dst - BASE + len(data)] = data
        img[REMAP_REC - BASE + 12 * k:REMAP_REC - BASE + 12 * k + 12] = \
            struct.pack("<HxxIHxx", item, dst, cnt)
        off += len(data)
    check(off == 8 * 30, "remap list byte count differs: %d" % off)
    img[REMAP_BASE_SITE - BASE:REMAP_BASE_SITE - BASE + 6] = imm32(REMAP_BASE_SITE, REMAP_REC)
    print("  remap: 7 lists copied, new SIDs %s" %
          ", ".join("%#x->%#x" % (k, v) for k, v in sorted(NEW_SIDS.items())))


def patch_scp(img):
    rows = bytes(img[0x611c9ac4 - BASE:0x611c9ac4 - BASE + 72])
    img[SCP - BASE:SCP - BASE + 72] = rows
    img[SCP - BASE + 72:SCP - BASE + 84] = struct.pack(
        "<HHII", NEW_VALUE, 5, SCP_GEN, SCP_VIRT)
    gen = [pl.BASE_SID, 0xce, 0xcd, 0xcf, 0xd0]
    virt = [pl.BASE_SID, NEW_SIDS[0xce], NEW_SIDS[0xcd], NEW_SIDS[0xcf], NEW_SIDS[0xd0]]
    img[SCP_GEN - BASE:SCP_GEN - BASE + 10] = struct.pack("<5H", *gen)
    img[SCP_VIRT - BASE:SCP_VIRT - BASE + 10] = struct.pack("<5H", *virt)
    img[SCP_BASE_SITE - BASE:SCP_BASE_SITE - BASE + 6] = imm32(SCP_BASE_SITE, SCP)
    img[SCP_BOUND_SITE - BASE:SCP_BOUND_SITE - BASE + 2] = b"\xaa\x07"
    print("  SCP selector: 6 -> 7 rows at %#x" % SCP)


def patch_detail(img):
    for base_site, bound_site, dst, item in DETAIL_SITES:
        src = base_of_detail(base_site)
        data = bytes(img[src - BASE:src - BASE + 6 * 8])
        data += struct.pack("<II", NEW_VALUE, NEW_SIDS[item])
        img[dst - BASE:dst - BASE + len(data)] = data
        img[base_site - BASE:base_site - BASE + 6] = imm32(base_site, dst, 0xd0)
        img[bound_site - BASE:bound_site - BASE + 2] = b"\xaa\x07"
    print("  detail actuator: 4 tables 6 -> 7 rows")


def base_of_detail(site):
    """Read the original 32-bit immediate from a MOV imm32,a0 instruction."""
    return struct.unpack_from("<I", _IMG, site - BASE + 2)[0]


def patch_labels(img, keys):
    names, ptrs = b"", []
    for k in keys:
        ptrs.append(NAMES + len(names))
        names += pl.LOOKS[k]["name"].encode("ascii") + b"\0"
    check(len(names) <= 0x80, "names too long")
    img[NAMES - BASE:NAMES - BASE + len(names)] = names
    for i, ref in enumerate(DESC_REFS):
        lst = u32(img, ref)
        check(lst in pl.LABEL_LISTS and u32(img, ref + 4) == 6,
              "descriptor %#x differs" % ref)
        trail = bytes(img[lst - BASE + 72:lst - BASE + 84])
        dst = LABEL_A if i % 2 == 0 else LABEL_B
        body = b"".join(struct.pack("<IHHI", v, 1, pl.EMPTY_UNIT, p)
                        for v, p in zip(VALS, ptrs)) + trail
        img[dst - BASE:dst - BASE + len(body)] = body
        put32(img, ref, dst)
        put32(img, ref + 4, 7)
    print("  labels: 6 -> 7 entries, %s" % ", ".join(pl.LOOKS[k]["name"] for k in keys))


_IMG = None


def patch_image(main, keys):
    global _IMG
    img = bytearray(modcore.runtime_image(main))
    _IMG = bytes(img)
    verify_stock(img)
    verify_new_sid_storage(img)
    verify_new_sids_unused(img)
    reserve(img)
    patch_engine(img, keys)
    patch_validator(img)
    patch_registry(img)
    verify_registry(img)
    patch_remap(img)
    patch_scp(img)
    patch_detail(img)
    patch_labels(img, keys)
    return bytes(img)


def verify_output(out, expected_img, version):
    fw = olyfw.read(out)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "output block checksum failed")
    check(struct.unpack_from("<H", blocks[0]["head"], 16)[0] == version,
          "output version differs")
    check(modcore.runtime_image(blocks[0]["plain"]) == expected_img,
          "output runtime image differs from expected")
    check(blocks[0]["info"]["model"] == modcore.MODEL_ID, "model id changed")
    print("  verified: %d blocks, checksums OK, version %#06x" % (len(blocks), version))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    keys = list(pl.DEFAULT6) + ["ektar"]
    if "--looks" in argv:
        keys = argv[argv.index("--looks") + 1].split(",")
    version = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x3401
    if len(keys) != 7 or not all(k in pl.LOOKS for k in keys):
        sys.exit("refusing to patch: --looks needs seven known look keys")
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    modcore.verify_stock(fw)
    img = patch_image(blocks[0]["plain"], keys)
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, version)
            struct.pack_into("<H", tail, 16, version)
        out += olyfw.build_block(bytes(head), modcore.rebuild_main(blocks[0]["plain"], img)
                                 if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    verify_output(dst, img, version)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
