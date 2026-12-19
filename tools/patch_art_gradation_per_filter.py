#!/usr/bin/env python3
"""Per-ART-filter Gradation storage (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_gradation_per_filter.py IN.BIN OUT.BIN [--version 0x1715]

Today every ART filter shares one Gradation setting (SID 0x69, property 0x8eb9/0, Auto flag
0x9f / 0x9961/0).  This patch gives every ART filter identity its own Gradation slot, keys the
tone selector on the job key, and redirects the Gradation UI get/set while an ART filter is
active.  See docs/ART_GRADATION_PER_FILTER.md.

It composes with art_gradation: the base patch (extended curves + Custom1/2) is applied first
from the same stock input, and the tone-selector hook 0x603df14e is rebuilt as ONE merged stub
that resolves the per-filter value into d0 and then runs the existing extended-curve mapping.

Backing group (this mod owns it, blob-B tail 0x612ec000-0x612f1000):
  KEYCELL 0x612ec000  u32   last ART job key seen by the selector (0 = none)
  TABLE   0x612ec010  9216 x u16 per-filter packed value: {Auto bit 8 | (index + 1)}, 0 = unset
  stubs   0x612f0900..            get / set / selector stubs
Persistence: the table is mirrored into the 1 MiB settings state block at 0x62be0000
(the firmware restores it from flash at boot and saves it at power-off).  Mirror at
0x62bef000: u32 magic "GRAP" then the 9216 u16; the selector loads it once per boot, the set stub
writes through.  Foreign data (non-zero, no magic) is never overwritten.
A slot is k = (code - 0x59) * 256 + variant for code 0x59..0x7c, variant 0..255 (the variant
byte of the job key; patch_art_menu_add creates variants past III), 9216 slots; no two job
keys share a slot.

The tool refuses unless the input is the official 1.6 file with good block checksums, every
stock byte it relies on matches, and the owned area is free.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF, BLOB_B_END = 0x60c6c000, 0xc4afe0, 0x612f1000
STOCK_NAME = "OLY_E_139_1600_0000_0000.BIN"
STOCK_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
STOCK_SIZE = 109838336

SITE, BACK = 0x603df14e, 0x603df153          # tone selector job+1797 read
TONE_REC = 0x604da80c                        # SID 0x69 Gradation validator record
UI_GET = 0x602ca6a5                          # settings get wrapper (SID in d0)
UI_GET_STOCK = bytes.fromhex("1ccd4e12f014df0004")
UI_SET = 0x602ca6c1                          # settings set wrapper (SID d0, GUI value d1)
UI_SET_STOCK = bytes.fromhex("821e881dcd")
UI_SET_BACK = 0x602ca6ca
UI_GET_CORE = 0x602cb8f4
UI_SET_CORE = 0x602cbc89

CODE_LO, CODE_HI = 0x59, 0x7c
VARIANT_MAX = 0x100                          # the variant byte is 0..255 (patch_art_menu_add: 1..0xff)
NO_PERSIST = "--no-persist" in sys.argv      # diagnostic: keep the mirror out of the state block
NSLOT = (CODE_HI - CODE_LO + 1) * VARIANT_MAX # 36 codes x 256 variant bytes = 9216

# Owned area.  Blob-B tail: 0x612dcd17+ is free; art_gradation_scp uses 0x612e0000..0x612e2000,
# patch_art_menu_add relocates below 0x612e0000, so this mod takes the top 0x5000 bytes.
AREA, AREA_END = 0x612ec000, 0x612f1000
KEYCELL = AREA
CELL_END = AREA + 8                           # u16: data end the mirror was resolved from
CELL_BASE = AREA + 12                        # u32: resolved mirror base (0 = none)
TABLE = AREA + 0x10

# Persistent mirror: inside the 1 MiB settings state block at 0x62be0000, which the
# firmware restores from flash at boot (0x614c7273, magic+checksum checked) and writes
# back at power-off (0x60024b47, traced: one hit on power:off).  The block's own data
# end is the u16 at 0x62be0008 (written by the rebuild 0x60024ddf), so the mirror is
# placed AFTER it, not at a guessed offset: base = align16(0x62be0000 + data_end + 0x144).
# It carries a magic, is (re)loaded whenever the data end changes (so a late restore is
# followed), and foreign data is never overwritten.
PERSIST_MAGIC = 0x50415247          # "GRAP" in little-endian memory
BLOCK, BLOCK_END = 0x62be0000, 0x62ce0000
BLOCK_DATA_END = BLOCK + 8
# --stubs-main puts the two UI stubs in main-block padding (0x600df000-0x600e0000 is free in
# stock, below the vector table and outside art_gradation 0x600dc000-0x600df000 and the LV
# area 0x600d9000) instead of the extreme blob-B tail; the selector stub stays in blob B.
STUBS_MAIN = "--stubs-main" in sys.argv
GET_STUB = 0x600df000 if STUBS_MAIN else AREA + 0x4900
SET_STUB = 0x600df100 if STUBS_MAIN else AREA + 0x4a00
SEL_STUB = AREA + 0x4b00


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def u16(m, a):
    return struct.unpack_from("<H", m, off(a))[0]


# k = (code - CODE_LO) * 256 + variant, in d3, from the job key in d1.
# Immediate compares only use d0: the emulator decodes CMP imm8,Dn unambiguously only when
# the register field equals the source field (n == 0).
def key_to_k(miss):
    return """mov d1,d2
extbu d2
mov d2,d0
cmp %(lo)#x,d0
blt %(miss)s
cmp %(hi1)#x,d0
bge %(miss)s
mov d1,d3
asr 16,d3
extbu d3
add -%(lo)#x,d2
asl 8,d2
add d2,d3
""" % {"lo": CODE_LO, "hi1": CODE_HI + 1, "miss": miss}


def selector_source(n_ext):
    """Merged tone-selector stub: resolve the per-filter value for this job key into d0, then
    run art_gradation's extended-curve mapping (values 3..3+N_EXT-1) and fall back to stock."""
    src = """add -20,sp
mov d1,(0,sp)
mov d2,(4,sp)
mov d3,(8,sp)
mov a0,(12,sp)
mov a1,(16,sp)
""" + key_to_k("3f") + """mov %(keycell)#x,a2
mov d1,(a2)
mirror_start_marker:
mov %(bend)#x,a2
movhu (a2),d0
mov %(cellend)#x,a2
mov (a2),d1
cmp d0,d1
beq mirror_done
cmp 0,d0
beq mirror_done
mov d0,(a2)
mov d0,d1
add 0x144,d1
add 15,d1
asr 4,d1
asl 4,d1
mov %(block)#x,d0
add d1,d0
mov d0,a2
mov %(cellbase)#x,a1
mov d0,(a1)
mov (a2),d1
mov %(magic)#x,d0
cmp d0,d1
beq mirror_load
mov d1,d0
cmp 0,d0
bne mirror_done
mov %(magic)#x,d0
mov d0,(a2)
bra mirror_done
mirror_load:
add 4,a2
mov %(table)#x,a1
mov %(last)d,d1
mirror_loop:
movhu (a2),d0
movhu d0,(a1)
add 2,a2
add 2,a1
add -1,d1
bne mirror_loop
mirror_done:
mov (0,sp),d1
mov %(table)#x,a2
add d3,d3
movhu (d3,a2),d3
mov d3,d2
asr 8,d2
and 1,d2
beq 1f
mov 2,d0
bra 9f
1:
extbu d3
mov d3,d0
cmp 0,d0
bne 5f
mov 1,d3
bra 6f
5:
add -1,d3
6:
mov %(trec)#x,a2
mov (4,a2),a2
asl 6,d3
mov (d3,a2),d0
extb d0
bra 9f
3:
mov %(keycell)#x,a2
clr d3
mov d3,(a2)
movbu (1797,a0),d0
extb d0
9:
mov (16,sp),a1
mov (12,sp),a0
mov (8,sp),d3
mov (4,sp),d2
mov (0,sp),d1
add 20,sp
cmp 3,d0
blt 4f
cmp %(bound)d,d0
bge 4f
add -3,d0
asl2 d0
mov tab,a0
mov (d0,a0),a0
ret [d2,d3,a2,a3],24
4:
jmp back
"""
    out = src % {"table": TABLE, "trec": TONE_REC, "keycell": KEYCELL, "bound": 3 + n_ext,
                 "block": BLOCK, "bend": BLOCK_DATA_END, "cellend": CELL_END,
                 "cellbase": CELL_BASE, "magic": PERSIST_MAGIC, "last": NSLOT}
    if NO_PERSIST:
        i = out.index("mirror_start_marker:")
        j = out.index("mirror_done:") + len("mirror_done:")
        out = out[:i] + out[j:]
    return out


GET_SRC = """exthu d0
add -32,sp
mov d0,(24,sp)
mov 0xffff,d0
mov d0,(28,sp)
mov d1,(0,sp)
mov d2,(4,sp)
mov d3,(8,sp)
mov a0,(12,sp)
mov a1,(16,sp)
mov a2,(20,sp)
mov (24,sp),d0
cmp 0x69,d0
beq ag_get_key
cmp 0x9f,d0
bne ag_get_call
ag_get_key:
mov %(keycell)#x,a2
mov (a2),a2
mov a2,d2
extbu d2
cmp %(lo)#x,d2
blt ag_get_call
cmp %(hi1)#x,d2
bge ag_get_call
mov a2,d3
asr 16,d3
extbu d3
add -%(lo)#x,d2
asl 8,d2
add d2,d3
mov (24,sp),d0
cmp 0x9f,d0
beq ag_get_auto
mov %(table)#x,a2
add d3,d3
movhu (d3,a2),d0
extbu d0
cmp 0,d0
bne ag_get_idx
mov 1,d0
bra ag_get_alt
ag_get_idx:
add -1,d0
ag_get_alt:
mov %(trec)#x,a2
mov (8,a2),a2
asl2 d0
mov (d0,a2),d0
bra ag_get_ov
ag_get_auto:
mov %(table)#x,a2
add d3,d3
movhu (d3,a2),d0
asr 8,d0
and 1,d0
ag_get_ov:
mov d0,(28,sp)
ag_get_call:
mov (20,sp),a2
mov (16,sp),a1
mov (12,sp),a0
mov (8,sp),d3
mov (4,sp),d2
mov (0,sp),d1
mov (24,sp),d0
call uiget,[d2,d3,a2,a3],20
mov d0,(24,sp)
mov (28,sp),d0
mov 0xffff,d1
cmp d1,d0
beq ag_get_ret
bra ag_get_end
ag_get_ret:
mov (24,sp),d0
ag_get_end:
add 32,sp
ret [],4
""" % {"keycell": KEYCELL, "lo": CODE_LO, "hi1": CODE_HI + 1,
       "table": TABLE, "trec": TONE_REC}


SET_SRC = """mov d0,d2
exthu d2
mov d2,d0
exthu d1
cmp 0x69,d0
beq ag_set_start
cmp 0x9f,d0
bne ag_set_stock
ag_set_start:
add -28,sp
mov d0,(24,sp)
mov d1,(0,sp)
mov d2,(4,sp)
mov d3,(8,sp)
mov a0,(12,sp)
mov a1,(16,sp)
mov a2,(20,sp)
mov %(keycell)#x,a2
mov (a2),a2
mov a2,d2
extbu d2
cmp %(lo)#x,d2
blt ag_set_restore
cmp %(hi1)#x,d2
bge ag_set_restore
mov a2,d3
asr 16,d3
extbu d3
add -%(lo)#x,d2
asl 8,d2
add d2,d3
add d3,d3
mov %(table)#x,a2
movhu (d3,a2),d2
mov (24,sp),d0
cmp 0x9f,d0
beq ag_set_auto
mov %(trec)#x,a0
mov (8,a0),a0
clr d0
ag_set_find:
cmp 64,d0
bge ag_set_restore
mov d0,d1
asl2 d1
mov (d1,a0),d1
mov (0,sp),a1
cmp a1,d1
beq ag_set_found
inc d0
bra ag_set_find
ag_set_found:
mov 0xff00,d1
and d1,d2
add 1,d0
or d0,d2
bra ag_set_write
ag_set_auto:
mov 0xff,d1
and d1,d2
mov (0,sp),d1
and 1,d1
asl 8,d1
or d1,d2
ag_set_write:
mov %(table)#x,a2
movhu d2,(d3,a2)
ag_set_mirror_start:
mov %(cellbase)#x,a2
mov (a2),a2
mov a2,d0
cmp 0,d0
beq ag_set_mirror_end
mov (a2),a1
mov %(magic)#x,d0
cmp d0,a1
bne ag_set_mirror_end
add 4,a2
movhu d2,(d3,a2)
ag_set_mirror_end:
ag_set_restore:
mov (20,sp),a2
mov (16,sp),a1
mov (12,sp),a0
mov (8,sp),d3
mov (24,sp),d2
exthu d2
mov d2,d0
mov (0,sp),d1
exthu d1
add 28,sp
ag_set_stock:
call uiset,[d2,d3,a2,a3],20
jmp uiback
""" % {"keycell": KEYCELL, "lo": CODE_LO, "hi1": CODE_HI + 1,
       "table": TABLE, "trec": TONE_REC, "cellbase": CELL_BASE, "magic": PERSIST_MAGIC}
if NO_PERSIST:
    _i = SET_SRC.index("ag_set_mirror_start:")
    _j = SET_SRC.index("ag_set_mirror_end:") + len("ag_set_mirror_end:")
    SET_SRC = SET_SRC[:_i] + SET_SRC[_j:]


def compose_art_gradation(main):
    """Run tools/patch_art_gradation.py on the stock main block with its default options."""
    saved = sys.argv
    sys.argv = [saved[0]]
    try:
        import patch_art_gradation as pag
        out = pag.patch(main)
    finally:
        sys.argv = saved
    return out


def find_art_gradation_stub(m):
    jmp = bytes(m[off(SITE):off(SITE) + 5])
    check(jmp[0] == 0xdc, "tone selector %#x is not hooked by art_gradation" % SITE)
    stub = SITE + struct.unpack("<i", jmp[1:])[0]
    blob = bytes(m[off(stub):off(stub) + 0x80])
    tabs = [struct.unpack_from("<I", blob, i + 2)[0] for i in range(len(blob) - 5)
            if blob[i:i + 2] == b"\xfc\xdc"]
    check(len(tabs) == 1, "cannot find the curve table in the art_gradation stub")
    return stub, tabs[0]


def patch(main):
    if not NO_PERSIST:
        check(BLOCK + 0xf000 + 0x144 + 4 + 2 * NSLOT <= BLOCK + 0xfffc0,
              "persistence mirror does not fit the state block's data area")
    check(bytes(main[off(SITE):off(SITE) + 5]) == bytes.fromhex("fa40050710"),
          "tone-selector read at %#x differs from stock" % SITE)
    check(bytes(main[off(UI_GET):off(UI_GET) + len(UI_GET_STOCK)]) == UI_GET_STOCK,
          "Gradation get at %#x differs from stock" % UI_GET)
    check(bytes(main[off(UI_SET):off(UI_SET) + len(UI_SET_STOCK)]) == UI_SET_STOCK,
          "Gradation set at %#x differs from stock" % UI_SET)
    m = bytearray(compose_art_gradation(main))
    stub, tab = find_art_gradation_stub(m)
    n_ext = u16(m, TONE_REC + 12) // u16(m, TONE_REC + 14) - 4
    check(n_ext >= 4, "art_gradation validator list has no extended entries")

    check(bytes(m[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(bytes(m), BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    check(set(gui[AREA - BLOB_B:AREA_END - BLOB_B]) == {0xff},
          "owned area %#x-%#x is not free" % (AREA, AREA_END))

    import patch_aspect
    sel = patch_aspect.assemble_syms(selector_source(n_ext), SEL_STUB, {"tab": tab, "back": BACK})
    get = patch_aspect.assemble_syms(GET_SRC, GET_STUB, {"uiget": UI_GET_CORE})
    setb = patch_aspect.assemble_syms(SET_SRC, SET_STUB,
                                      {"uiset": UI_SET_CORE, "uiback": UI_SET_BACK})

    def put(a, data):
        if BLOB_B <= a < BLOB_B_END:
            check(set(gui[a - BLOB_B:a - BLOB_B + len(data)]) == {0xff},
                  "stub slot %#x not free" % a)
            gui[a - BLOB_B:a - BLOB_B + len(data)] = data
        else:
            check(set(m[off(a):off(a) + len(data)]) == {0xff}, "stub slot %#x not free" % a)
            m[off(a):off(a) + len(data)] = data

    put(SEL_STUB, sel)
    put(GET_STUB, get)
    put(SET_STUB, setb)
    struct.pack_into("<I", gui, KEYCELL - BLOB_B, 0)
    struct.pack_into("<I", gui, CELL_END - BLOB_B, 0)
    struct.pack_into("<I", gui, CELL_BASE - BLOB_B, 0)
    struct.pack_into("<%dH" % NSLOT, gui, TABLE - BLOB_B, *([0] * NSLOT))

    def site(a, stock, new, what):
        cur = bytes(m[off(a):off(a) + len(stock)])
        check(cur == stock, "%s at %#x differs from stock" % (what, a))
        m[off(a):off(a) + len(new)] = new

    m[off(SITE):off(SITE) + 5] = b"\xdc" + struct.pack("<i", SEL_STUB - SITE)
    site(UI_GET, UI_GET_STOCK, b"\xdc" + struct.pack("<i", GET_STUB - UI_GET) + b"\xcb" * 4,
         "Gradation get")
    site(UI_SET, UI_SET_STOCK, b"\xdc" + struct.pack("<i", SET_STUB - UI_SET), "Gradation set")

    c = olycompress.pack(bytes(gui))
    check(len(c) <= (BLOB_B_END - BASE) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(bytes(m), BLOB_B_OFF) == bytes(gui), "blob B does not decode to the edit")
    print("  per-filter Gradation: %d slots, table %#x, key cell %#x" % (NSLOT, TABLE, KEYCELL))
    print("  selector stub %#x (%d B, merged with art_gradation %#x), get %#x (%d B), set %#x (%d B)"
          % (SEL_STUB, len(sel), stub, GET_STUB, len(get), SET_STUB, len(setb)))
    print("  blob B: %#x -> %#x compressed bytes" % (csz, len(c)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    check(len(fw) == STOCK_SIZE and hashlib.sha256(fw).hexdigest() == STOCK_SHA256,
          "input is not the official %s" % STOCK_NAME)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch(blocks[0]["plain"])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" % (
        dst, hashlib.sha256(out).hexdigest(),
        struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
