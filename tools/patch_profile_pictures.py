#!/usr/bin/env python3
"""
patch_profile_pictures.py - give the PEN-F creator icon ids real picture
descriptors and make the Color Profile large preview resolve an icon, in the
E-M1 Mark III 1.6 firmware.

  python3 tools/patch_profile_pictures.py IN.BIN OUT.BIN [--report] [--lab-json FILE]

IN.BIN must be the official E-M1 Mark III 1.6 firmware.

Part 1 - picture descriptors (resource block 1)
-----------------------------------------------
The E-M1 block 1 icon table (in block 1's first image record, an olycompress
blob at block offset 0x7e0, expanded at 0xA303D000; table pointer at expanded
offset 16) still indexes the PEN-F creator ids 0x1154/0x1155/0x1102/0x1103/
0x10f8/0x10fb/0x10fc/0x10fd, but every one of their descriptors in the second
image record (blob at 0x9f11e0, expanded at 0xA373D000) is a stub {format 1,
w 0, h 0, depth 16, size 0, data 0, unk 1}. The genuine PEN-F pictures could not
be ported (the PEN-F resource has no olycompress blobs and no 24-byte format-14
descriptors), so the eight stubs are bound to the closest stock E-M1 pictures:

  0x1154 -> 0x326 (50x38 Custom "C")     0x10f8 -> 0x226 (64x48 Custom "C")
  0x1155 -> 0x324 (50x38 Monochrome "M")  0x10fb -> 0x224 (64x48 Monochrome "M")
  0x1102 -> 0x326                        0x10fc -> 0x226
  0x1103 -> 0x326                        0x10fd -> 0x226

Descriptor layout (24 bytes, <4HIIII>): {u16 format, u16 width, u16 height,
u16 depth, u32 unk, u32 data_size, u32 data_ptr, u32 unk2}. A real E-M1 picture
is format 14, depth 8, and its descriptor sits immediately after its data.

Part 2 - Color Profile preview key (main block 0, blob B)
---------------------------------------------------------
The picker item's 44-byte icon-slot record at item+0x390 is read by the draw
0x60dc907e. For the entry at record+4 it calls the resolver 0x60dc9ad3 only if
the key byte is non-zero, and the resolver maps a key through the 50-row table
0x61129440 {u16 key, u16 pad, u32 icon id}. Mono Profile 1 (PM 0x39) supplies
key 0x32 -> 0x1155, but Color Profile 1 (PM 0x36) supplies key 0, so no icon is
ever resolved and the 50x38 preview at (651,106) stays blank. The producer of
that key byte could not be found in the lab: it tracks the selected PM, yet no
main-CPU write to the record is seen with 1-byte/44-byte/1KiB watchpoints,
before or after a restart, and the E139 lab has no native CPU 2 to watch (I:
the write is on a core or context the lab does not model).

The draw has no PM knowledge, so this tool redirects the 18 bytes at
0x60dc91e1..0x60dc91f2 to a cave at 0x612ee000 (blob B tail) that reads the
current PM through the stock settings getter 0x602cb8f4(id 0x6f =
MODE_COLORTONE), substitutes key 0x35 (Color Creator "C") for PM 0x36..0x38 and
0x32 (Monochrome "M") for PM 0x39..0x3b, and then replays the stock logic:
zero key -> 0x60dc9214, non-zero -> resolver 0x60dc9ad3 then 0x60dc91f3. Other
PMs keep their stock key.

Every check is byte-exact: the stock bytes at the draw site, all-0xff cave
space, the stock blob's recompression, a revert-and-compare that must reproduce
the stock blob, and the rebuilt block's checksum. The build is deterministic.

Part 3 - solid C3D sheet picture (block 1 + blob B)
--------------------------------------------------
The state-1 C3D renderer binds sheet 0 through 0x60c7e358, whose sheet-table
row 0 (0x60f13880) points at record 0x60f13830 {picture_id 0, 512, 512}. Icon
table entry 0 is null in stock; it is given a real 8x8 format-14 descriptor
appended to the icon record (0xa303d000, olycompress blob at 0x7e0) with
8x8x4 bytes of 0xff (solid white), and the sheet record becomes {0, 8, 8}.
The renderer hook drawing the rectangle is in
tools/patch_color_profile_common.py.
"""
import base64
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BLOB0_OFF, BLOB0_RAM = 0x7E0, 0xA303D000
BLOB69_OFF, BLOB69_RAM = 0x9F11E0, 0xA373D000
INDEX_ENTRIES = 0x7E0 // 16
DESC = 24
STUB = struct.pack("<4HIIII", 1, 0, 0, 16, 0, 0, 0, 1)

# stub creator id -> stock E-M1 picture id
BINDINGS = {
    0x1154: 0x326, 0x10F8: 0x226,
    0x1155: 0x324, 0x10FB: 0x224,
    0x1102: 0x326, 0x10FC: 0x226,
    0x1103: 0x326, 0x10FD: 0x226,
}

# main block / blob B
MAIN_BASE = 0x60021020
BLOB_B_OFF, BLOB_B = 0xC4AFE0, 0x60C6C000
BLOB_B_END = 0x612F1000
CAVE = 0x612EE000
SITE = 0x60DC91E1
SITE_STOCK = bytes.fromhex("5f109253f043a000c82bf1eccde608f03081")
GETTER = 0x602CB8F4          # settings getter: d0 = id in, d0 = value out
RESOLVER = 0x60DC9AD3
ZERO_PATH = 0x60DC9214
RESUME = 0x60DC91F3
# C3D sheet table (blob B): row 0 is {u32 records, u16 count, u16 pad}, its one
# record {u16 picture_id, u16 w, u16 h}.  The state-1 renderer binds sheet 0;
# the record is made 8x8 so 0x60c7e358 creates an 8x8 texture from the solid
# picture icon 0 (patch_block1).
SHEET_ROW0 = 0x60F13880
SHEET_REC0 = 0x60F13830
SHEET_REC0_STOCK = bytes.fromhex("000000020002")
SHEET_REC0_NEW = bytes.fromhex("000008000800")


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


class Icons:
    def __init__(self, block1):
        self.block = block1
        self.g0 = olycompress.unpack(block1, BLOB0_OFF)
        self.g69 = olycompress.unpack(block1, BLOB69_OFF)
        self.table = struct.unpack_from("<I", self.g0, 16)[0]

    def at(self, a, n):
        for ram, data in ((BLOB0_RAM, self.g0), (BLOB69_RAM, self.g69)):
            if ram <= a and a + n <= ram + len(data):
                return data[a - ram:a - ram + n]
        return None

    def desc_addr(self, icon):
        p = self.at(self.table + 4 * icon, 4)
        check(p is not None, "icon %#x table entry is outside the image records" % icon)
        return struct.unpack("<I", p)[0]

    def desc(self, icon):
        d = self.at(self.desc_addr(icon), DESC)
        check(d is not None, "icon %#x descriptor is outside the image records" % icon)
        return d

    def index(self):
        """[(runtime address, slot size)] of the resource block's index."""
        out = []
        for k in range(INDEX_ENTRIES):
            a, s, z1, z2 = struct.unpack_from("<IIII", self.block, 16 * k)
            if not a:
                break
            check(z1 == 0 and z2 == 0, "index entry %d has non-zero reserved words" % k)
            out.append((a, s))
        return out


def patch_block1(block1):
    """Block 1 plain -> block 1 plain with the eight stub descriptors bound and
    icon 0 turned into an 8x8 solid white picture for the C3D sheet table."""
    ic = Icons(block1)
    entries = ic.index()
    origin = entries[0][0] - 0x7E0
    check(entries[0][0] - origin == BLOB0_OFF,
          "icon record is not index entry 0 at block offset 0x%x" % BLOB0_OFF)
    check(entries[-1][0] - origin == BLOB69_OFF,
          "bitmap record is not the last index entry at block offset 0x%x" % BLOB69_OFF)
    slot = entries[-1][1]
    csz, usz = struct.unpack_from("<II", block1, BLOB69_OFF + 16)
    check(csz + 32 <= slot, "bitmap record's packed size does not fit its index slot")
    check(set(block1[BLOB69_OFF + 32 + csz:BLOB69_OFF + slot]) == {0},
          "the bitmap record's slot padding is not zero")
    check(olycompress.pack(ic.g69) == bytes(block1[BLOB69_OFF + 32:BLOB69_OFF + 32 + csz]),
          "block 1 bitmap record does not recompress identically")
    edits = []
    for dst, src in sorted(BINDINGS.items()):
        da, sa = ic.desc_addr(dst), ic.desc_addr(src)
        old, new = ic.desc(dst), ic.desc(src)
        check(old == STUB, "icon %#x is not the PEN-F stub (%s)" % (dst, old.hex()))
        f, w, h, depth, unk, size, dp, unk2 = struct.unpack("<4HIIII", new)
        check(f == 14 and depth == 8 and size > 0 and unk == 0,
              "icon %#x source is not a format-14 8-bit picture" % src)
        check(0 <= sa - (dp + size) < 4, "icon %#x descriptor does not follow its data" % src)
        check((w, h) in ((50, 38), (64, 48)), "icon %#x source is %dx%d" % (src, w, h))
        edits.append((da - BLOB69_RAM, old, new))
        print("  icon %#04x -> %#04x: %dx%d, %d bytes (descriptor 0x%x -> 0x%x)"
              % (dst, src, w, h, size, da, sa))
    g = bytearray(ic.g69)
    for o, old, new in edits:
        g[o:o + DESC] = new
    c = olycompress.pack(bytes(g))
    check(len(c) + 32 <= slot, "recompressed bitmap record does not fit its index slot")
    back = bytearray(g)
    for o, old, _ in edits:
        back[o:o + DESC] = old
    check(olycompress.pack(bytes(back)) == bytes(block1[BLOB69_OFF + 32:BLOB69_OFF + 32 + csz]),
          "blob changed outside the eight descriptors")
    nb = bytearray(block1)
    nb[BLOB69_OFF + 32:BLOB69_OFF + 32 + len(c)] = c
    struct.pack_into("<I", nb, BLOB69_OFF + 16, len(c))
    struct.pack_into("<I", nb, BLOB69_OFF + 20, len(g))
    end = BLOB69_OFF + slot
    nb[BLOB69_OFF + 32 + len(c):end] = b"\x00" * (end - BLOB69_OFF - 32 - len(c))
    check(olycompress.unpack(bytes(nb), BLOB69_OFF) == bytes(g),
          "recompressed bitmap record does not decode to the edit")
    print("  bitmap record 0x%x -> 0x%x (slot 0x%x, index unchanged)" % (csz, len(c), slot))
    return solid_picture(bytes(nb))


# Sheet picture 0 (sheet-table row 0, the state-1 renderer's sheet) is made a
# solid white 8x8 picture.  The icon table entry 0 is null in stock, so nothing
# else resolves it; its descriptor is appended to the icon record (g0) together
# with the pixel data (the E-M1 layout: data first, descriptor within 4 bytes
# after it).  The payload is 8x8x4 bytes of 0xff: size_table[0] is 0x100000 =
# w*h*4 and the C3D texture create 0x61388fd0 gets {data, size} from the
# descriptor and w/h from the sheet-table record (patch_main sets 8x8).  The
# descriptor's depth stays 8 like every stock format-14 picture (it is OSD
# metadata; C3D uses data/size only).
SOLID_ICON = 0
SOLID_W = SOLID_H = 8
SOLID_DATA = b"\xff" * (SOLID_W * SOLID_H * 4)


def solid_picture(block1):
    """Block 1 plain (after the creator bindings) -> icon 0 = solid white 8x8."""
    ic = Icons(block1)
    entries = ic.index()
    slot0 = entries[0][1]
    csz0, _usz0 = struct.unpack_from("<II", block1, BLOB0_OFF + 16)
    check(csz0 + 32 <= slot0, "icon record's packed size does not fit its index slot")
    check(set(block1[BLOB0_OFF + 32 + csz0:BLOB0_OFF + slot0]) == {0},
          "the icon record's slot padding is not zero")
    check(olycompress.pack(ic.g0) == bytes(block1[BLOB0_OFF + 32:BLOB0_OFF + 32 + csz0]),
          "block 1 icon record does not recompress identically")
    to = ic.table - BLOB0_RAM
    check(struct.unpack_from("<I", ic.g0, to)[0] == 0,
          "icon table entry 0 is not null in stock")
    pad = (-(BLOB0_RAM + len(ic.g0))) % 4
    data_addr = BLOB0_RAM + len(ic.g0) + pad
    desc_addr = data_addr + len(SOLID_DATA)
    desc = struct.pack("<4HIIII", 14, SOLID_W, SOLID_H, 8, 0,
                       len(SOLID_DATA), data_addr, 0)
    g0 = bytearray(ic.g0) + b"\xff" * pad + SOLID_DATA + desc
    struct.pack_into("<I", g0, to, desc_addr)
    c0 = olycompress.pack(bytes(g0))
    check(len(c0) + 32 <= slot0, "icon record with the solid picture does not fit")
    nb = bytearray(block1)
    nb[BLOB0_OFF + 32:BLOB0_OFF + 32 + len(c0)] = c0
    struct.pack_into("<I", nb, BLOB0_OFF + 16, len(c0))
    struct.pack_into("<I", nb, BLOB0_OFF + 20, len(g0))
    nb[BLOB0_OFF + 32 + len(c0):BLOB0_OFF + slot0] = \
        b"\x00" * (slot0 - 32 - len(c0))
    check(olycompress.unpack(bytes(nb), BLOB0_OFF) == bytes(g0),
          "recompressed icon record does not decode to the solid picture")
    check(olycompress.unpack(bytes(nb), BLOB69_OFF) == bytes(ic.g69),
          "the bitmap record changed")
    print("  solid picture: icon %d -> %dx%d at 0x%x (%d bytes), descriptor 0x%x;"
          " icon record 0x%x -> 0x%x"
          % (SOLID_ICON, SOLID_W, SOLID_H, data_addr, len(SOLID_DATA), desc_addr,
             csz0, len(c0)))
    return bytes(nb)



def disp32(target, pc):
    return struct.pack("<I", (target - pc) & 0xFFFFFFFF)


def build_cave():
    """The draw-site cave: PM-aware key substitution, then the stock replay."""
    c = bytearray()

    def emit(b):
        c.extend(b)

    def here():
        return len(c)

    def branch(op, at, target):
        d = target - at
        check(-128 <= d <= 127, "cave branch at 0x%x out of range" % at)
        c[at], c[at + 1] = op, d & 0xFF

    emit(b"\x5f\x10")           # mov (16,SP),a3   ; record
    emit(b"\x92")              # mov a0,a2
    emit(b"\x53")              # inc4 a3          ; record+4
    emit(b"\xf0\x43")          # movbu (a3),d0    ; key
    emit(b"\xa0\x00")          # cmp 0,d0
    bne = here()
    emit(b"\xc9\x00")          # bne resolve
    emit(b"\x2c\x6f\x00")      # mov 0x6f,d0      ; MODE_COLORTONE
    at = here()
    emit(b"\xdd" + disp32(GETTER, CAVE + at) + b"\xf0\x14")   # call getter
    emit(b"\x81")              # mov d0,d1        ; PM
    emit(b"\x29\xca")          # add -0x36,d1
    emit(b"\xa5\x05")          # cmp 5,d1
    bcc1 = here()
    emit(b"\xc6\x00")          # bcc zero         ; not a profile PM
    emit(b"\xa5\x03")          # cmp 3,d1
    bcc2 = here()
    emit(b"\xc6\x00")          # bcc mono         ; 0x39..0x3b
    emit(b"\x80\x35")          # mov 0x35,d0      ; Color Creator C
    bra1 = here()
    emit(b"\xca\x00")          # bra resolve
    mono = here()
    emit(b"\x80\x32")          # mov 0x32,d0      ; Monochrome M
    bra2 = here()
    emit(b"\xca\x00")          # bra resolve
    zero = here()
    emit(b"\x00")              # clr d0
    emit(b"\x98")              # mov a2,a0
    at = here()
    emit(b"\xdc" + disp32(ZERO_PATH, CAVE + at))
    resolve = here()
    emit(b"\xf1\xec")          # mov d3,a0
    at = here()
    emit(b"\xdd" + disp32(RESOLVER, CAVE + at) + b"\xf0\x30")
    emit(b"\x81")              # mov d0,d1
    at = here()
    emit(b"\xdc" + disp32(RESUME, CAVE + at))
    branch(0xC9, bne, resolve)
    branch(0xC6, bcc1, zero)
    branch(0xC6, bcc2, mono)
    branch(0xCA, bra1, resolve)
    branch(0xCA, bra2, resolve)
    return bytes(c)


def patch_main(main):
    """Main block plain -> main block plain with the preview-key cave."""
    cave = build_cave()
    bsz = struct.unpack_from("<I", main, BLOB_B_OFF + 16)[0]
    g = bytearray(olycompress.unpack(main, BLOB_B_OFF))
    check(olycompress.pack(bytes(g)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + bsz]),
          "blob B does not recompress identically")
    co = CAVE - BLOB_B
    check(0 <= co and co + len(cave) <= len(g), "cave address is outside blob B")
    check(set(g[co:co + len(cave)]) == {0xFF}, "cave space is not all 0xff")
    so = SITE - BLOB_B
    check(bytes(g[so:so + len(SITE_STOCK)]) == SITE_STOCK,
          "draw site does not hold the stock instructions")
    ro = SHEET_REC0 - BLOB_B
    check(bytes(g[ro:ro + len(SHEET_REC0_STOCK)]) == SHEET_REC0_STOCK,
          "sheet 0 record does not hold the stock picture")
    yo = SHEET_ROW0 - BLOB_B
    check(struct.unpack_from("<IH", g, yo) == (SHEET_REC0, 1),
          "sheet table row 0 does not point at the record")
    new_site = b"\xdc" + disp32(CAVE, SITE) + b"\x00" * (len(SITE_STOCK) - 5)
    g[co:co + len(cave)] = cave
    g[so:so + len(new_site)] = new_site
    g[ro:ro + len(SHEET_REC0_NEW)] = SHEET_REC0_NEW
    c = olycompress.pack(bytes(g))
    check(len(c) <= BLOB_B_END - (BLOB_B_OFF + 32), "blob B does not fit its slot")
    back = bytearray(g)
    back[co:co + len(cave)] = b"\xff" * len(cave)
    back[so:so + len(new_site)] = SITE_STOCK
    back[ro:ro + len(SHEET_REC0_NEW)] = SHEET_REC0_STOCK
    check(olycompress.pack(bytes(back)) == bytes(main[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + bsz]),
          "blob B changed outside the cave, the draw site and the sheet record")
    nb = bytearray(main)
    old_end = BLOB_B_OFF + 32 + bsz
    nb[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    nb[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", nb, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(bytes(nb), BLOB_B_OFF) == bytes(g),
          "recompressed blob B does not decode to the edit")
    print("  preview key cave 0x%x (%d bytes), draw site 0x%x; sheet 0 record -> 8x8;"
          " blob B 0x%x -> 0x%x"
          % (CAVE, len(cave), SITE, bsz, len(c)))
    return bytes(nb)


def lab_patches(stock, new):
    """The block-1 diff as a lab patch list ({block, offset, old, new}, base64)."""
    runs, i = [], 0
    while i < len(stock):
        if stock[i] == new[i]:
            i += 1
            continue
        j = i
        while j < len(new) and new[j] != stock[j]:
            j += 1
        if runs and i - (runs[-1][0] + len(runs[-1][1])) < 8:
            a, d = runs[-1]
            runs[-1] = (a, d + new[a + len(d):j])
        else:
            runs.append((i, new[i:j]))
        i = j
    return [{"block": 1, "offset": "0x%x" % a,
             "old": base64.b64encode(stock[a:a + len(d)]).decode(),
             "new": base64.b64encode(d).decode()}
            for a, d in runs]


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__)
        return 1
    src, dst = args[0], args[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    b0 = blocks[0]
    check(b0["info"]["type"] == "OE" and b0["info"]["model"] == 0x1390,
          "first block is not the E-M1 III main code block")
    check(len(blocks) > 1 and blocks[1]["info"]["type"] == "OE",
          "second block is not the E-M1 III resource block")
    new0 = patch_main(b0["plain"])
    new1 = patch_block1(blocks[1]["plain"])
    out = bytearray()
    for i, b in enumerate(blocks):
        if i == 0:
            out += olyfw.build_block(b["head"], new0, b["tail"])
        elif i == 1:
            out += olyfw.build_block(b["head"], new1, b["tail"])
        else:
            out += fw[b["offset"]:b["offset"] + 32 + b["info"]["size"] + 32]
    check(len(out) == len(fw), "size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    check(again[0]["plain"] == new0, "rebuilt block 0 differs from the edit")
    check(again[1]["plain"] == new1, "rebuilt block 1 differs from the edit")
    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    if "--report" in argv:
        print("  file bytes changed: %d" % sum(1 for x, y in zip(fw, out) if x != y))
    if "--lab-json" in argv:
        path = argv[argv.index("--lab-json") + 1]
        import json
        doc = lab_patches(blocks[1]["plain"], new1)
        with open(path, "w") as fh:
            json.dump(doc, fh, indent=1)
        print("  lab patch: %s (%d runs, block 1 only; the whole build goes to"
              " the lab with --main)" % (path, len(doc)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
