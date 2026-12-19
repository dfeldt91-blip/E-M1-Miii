#!/usr/bin/env python3
"""Per-ART-filter Gradation at the property layer (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_gradation_prop.py IN.BIN OUT.BIN [--version 0x1715]

All ART filters share one Gradation setting (SID 0x69 -> property 0x8eb9/0, Auto
flag 0x9f -> 0x9961/0).  This patch gives each ART filter identity its own slot
without touching any UI wrapper: it hooks the scalar property getter
0x6005fa9c and setter 0x6005fb4d, and while an ART picture mode is active it
redirects reads/writes of 0x8eb9/0 and 0x9961/0 to a per-filter table.  The
stock settings UI, the snapshot builder and the tone selector all keep running
their own code unchanged.

The redirect resolves the CURRENT picture mode at access time: the stub reads
the Picture Mode code (property 0x9481) with the same descriptor-table lookup
the stock getter makes.  The lookup validates the descriptor key (0x9481) and
the data pointer before dereferencing them; if either is not ready the stub
behaves exactly stock.  Codes 0x64..0x7c are ART; anything else is stock.  The
filter variant comes from KEYCELL, the job key `01 VV MM 00` seen by the tone
selector 0x603df05c (hook 0x603df074); when KEYCELL's code does not match the
current picture mode, variant 1 is used.

Slot table: one u16 per key, k = (code - 0x59) * 32 + (variant & 31),
{ Auto << 8 | (Gradation list index + 1) }, 0 = unset (Normal).  36 codes x 32
variants = 1152 slots (2304 bytes).  Variants 32..255 fall back to the stock
shared property.

The table and stubs live in main-block 0xff padding at 0x600d8010-0x600d9000
(below art_gradation's 0x600dc000-0x600df000, the LV stub 0x600d9000, the
panorama mod 0x600d3000-0x600d77d1 and the vector table at 0x600e0000; the
16 zero bytes at 0x600d8000 are left alone):

  0x600d8010  KEYCELL  u32 last ART job key seen by the selector (0 = none)
  0x600d8020  TABLE    1152 x u16 packed Gradation
  0x600d8a00  get stub      0x600d8c00 set stub    0x600d8e00 selector stub

There is NO persistence mirror and the stubs never touch the 1 MiB settings
state block 0x62be0000-0x62ce0000.  The table is a RAM cache: values last until
power-off.  Registry-backed persistence (a new property group in the settings
database) is designed in docs/ART_GRADATION_PROP.md but not implemented: the
property map is full and the value-store schema is not fully mapped, and the
camera reboot must be resolved first.

The tool refuses unless the input is the official 1.6 file with good block
checksums, every stock byte it relies on matches, and its owned area is free.
Nothing is flashed: it only writes OUT.BIN.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import patch_aspect  # noqa: E402

BASE = 0x60021020
STOCK_NAME = "OLY_E_139_1600_0000_0000.BIN"
STOCK_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
STOCK_SIZE = 109838336

# Hook sites (stock bytes are checked before anything is written).
GET_SITE, GET_STOCK = 0x6005fa9c, bytes.fromhex("8782b000c912")       # 6 of 7 bytes
SET_SITE, SET_STOCK = 0x6005fb4d, bytes.fromhex("97878292f1d9")
SEL_SITE, SEL_STOCK = 0x603df074, bytes.fromhex("fa602e07f219")
GET_CONT1, GET_CONT2 = 0x6005faa2, 0x6005fab2                        # stock continuations
SET_CONT = 0x6005fb53
SEL_CONT = 0x603df07a
TONEREC = 0x604da80c                        # SID 0x69 Gradation validator record
PM_PROP = 0x9481                           # SID 0x6f Picture Mode property (code byte)

# Owned area: main-block 0xff padding below art_gradation, LV, panorama and the
# vector table.
AREA, AREA_END = 0x600d8010, 0x600d9000
KEYCELL = AREA
TABLE = AREA + 0x10
GET_STUB = AREA + 0xa00
SET_STUB = AREA + 0xc00
SEL_STUB = AREA + 0xe00

CODE_LO, CODE_HI = 0x59, 0x7c
VARIANT_MAX = 32                            # table variants per code (k stride)
NSLOT = (CODE_HI - CODE_LO + 1) * VARIANT_MAX


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


# Reads the Picture Mode code (property 0x9481, a byte) with the same lookup the
# stock getter makes: descriptor table 0xa26a3dc8, stride 8, slot = (id>>4)*8,
# slot {u16 key, u16 count, u32 data}.  The key and the data pointer are
# validated before use, so an uninitialized table reads as a miss and the stub
# then behaves exactly stock.  Plain memory reads only: no call, no stack.
# d0 = code (0 = miss), a0/a1/d1/d2 clobbered (the stubs restore a0 on the
# stock path).
PM_SRC = """
    mov 0x9481,d0
    exthu d0
    asr 4,d0
    asl 3,d0
    mov 0xa26a3dc8,a0
    add d0,a0
    movhu (a0),d1
    mov d1,d0
    cmp 0x9481,d0
    bne %(pfx)s_pmmiss
    mov (4,a0),a1
    cmp 0,a1
    beq %(pfx)s_pmmiss
    movbu (a1),d0
    bra %(pfx)s_pmdone
%(pfx)s_pmmiss:
    clr d0
%(pfx)s_pmdone:
"""

GET_SRC = """
    mov d0,d3
    exthu d0
    cmp 0x8eb9,d0
    beq ag_get_slow
    cmp 0x9961,d0
    beq ag_get_slow
ag_get_fast:
    mov d3,d0
    mov d1,d3
    mov d0,d2
    cmp 0,a0
    bne ag_get_fast2
    jmp getcont1
ag_get_fast2:
    jmp getcont2
ag_get_slow:
    add -32,sp
    mov d0,(0,sp)
    mov d1,(4,sp)
    mov d2,(8,sp)
    mov d3,(12,sp)
    mov a2,(16,sp)
    mov a0,(20,sp)
    mov d1,d0
    cmp 0,d0
    bne ag_get_notart
""" + PM_SRC % {"pfx": "ag_get"} + """
    extbu d0
    cmp 0x64,d0
    blt ag_get_notart
    cmp 0x7d,d0
    bge ag_get_notart
    mov d0,d3
    mov KCELL,a2
    mov (a2),a2
    mov a2,d2
    asr 8,d2
    extbu d2
    sub d3,d2
    beq 1f
    mov 1,d2
    bra 2f
1:
    mov a2,d2
    asr 16,d2
    extbu d2
2:
    mov d2,d0
    cmp 32,d0
    bge ag_get_notart
    add -0x59,d3
    asl 5,d3
    add d3,d2
    mov TABLE,a2
    add d2,d2
    movhu (d2,a2),d3
    mov (0,sp),d0
    exthu d0
    cmp 0x9961,d0
    beq ag_get_auto
    extbu d3
    cmp 0,d3
    bne 3f
    mov 1,d3
    bra 4f
3:
    add -1,d3
4:
    mov TONEREC,a2
    mov (4,a2),a2
    asl 6,d3
    mov (d3,a2),d0
    extb d0
    bra ag_get_out
ag_get_auto:
    mov d3,d0
    asr 8,d0
    and 1,d0
ag_get_out:
    mov (16,sp),a2
    add 32,sp
    ret [d2,d3],12
ag_get_notart:
    mov (0,sp),d0
    mov (4,sp),d1
    mov (8,sp),d2
    mov (12,sp),d3
    mov (16,sp),a2
    mov (20,sp),a0
    add 32,sp
    mov d1,d3
    mov d0,d2
    cmp 0,a0
    bne ag_get_fast2
    jmp getcont1
"""

SET_SRC = """
    mov a1,a3
    mov d0,d2
    exthu d2
    cmp 0x8eb9,d2
    beq ag_set_slow
    cmp 0x9961,d2
    beq ag_set_slow
ag_set_fast:
    mov a1,a3
    mov d1,d3
    mov d0,d2
    mov a0,a2
    mov a2,d1
    jmp setcont
ag_set_slow:
    add -32,sp
    mov d0,(0,sp)
    mov d1,(4,sp)
    mov d2,(8,sp)
    mov d3,(12,sp)
    mov a2,(16,sp)
    mov a1,(24,sp)
    mov a0,(28,sp)
    mov d1,d0
    cmp 0,d0
    bne ag_set_notart
""" + PM_SRC % {"pfx": "ag_set"} + """
    extbu d0
    cmp 0x64,d0
    blt ag_set_notart
    cmp 0x7d,d0
    bge ag_set_notart
    mov d0,d3
    mov KCELL,a2
    mov (a2),a2
    mov a2,d2
    asr 8,d2
    extbu d2
    sub d3,d2
    beq 1f
    mov 1,d2
    bra 2f
1:
    mov a2,d2
    asr 16,d2
    extbu d2
2:
    mov d2,d0
    cmp 32,d0
    bge ag_set_notart
    add -0x59,d3
    asl 5,d3
    add d3,d2
    mov TABLE,a2
    mov d2,d3
    add d2,d2
    movhu (d2,a2),d2
    mov d2,(20,sp)
    mov (0,sp),d0
    exthu d0
    cmp 0x9961,d0
    beq ag_set_auto
    mov TONEREC,a0
    movhu (12,a0),d0
    movhu (14,a0),d1
    ext d0
    div d1,d0
    exthu d0
    mov (4,a0),a0
ag_set_find:
    cmp 0,d0
    beq ag_set_notart
    add -1,d0
    mov d0,d1
    asl 6,d1
    mov (d1,a0),d1
    mov (24,sp),d2
    sub d1,d2
    beq ag_set_found
    bra ag_set_find
ag_set_found:
    add 1,d0
    mov (20,sp),d2
    mov 0xff00,d1
    and d1,d2
    or d0,d2
    bra ag_set_write
ag_set_auto:
    mov (24,sp),d1
    and 1,d1
    asl 8,d1
    mov (20,sp),d2
    mov 0xff,d0
    and d0,d2
    or d1,d2
ag_set_write:
    mov TABLE,a2
    add d3,d3
    movhu d2,(d3,a2)
ag_set_notart:
    mov (0,sp),d0
    mov (4,sp),d1
    mov (8,sp),d2
    mov (12,sp),d3
    mov (16,sp),a2
    mov (24,sp),a1
    mov (28,sp),a0
    add 32,sp
    mov a1,a3
    mov d1,d3
    mov d0,d2
    mov a0,a2
    mov a2,d1
    jmp setcont
"""

SEL_SRC = """
    movhu (1838,a0),d0
    or d2,d1
    mov KCELL,a2
    mov d1,(a2)
    movhu (1838,a0),d0
    jmp selcont
"""

SYMS = {"KCELL": KEYCELL, "TABLE": TABLE, "NSLOT": NSLOT, "TONEREC": TONEREC,
        "getcont1": GET_CONT1, "getcont2": GET_CONT2, "setcont": SET_CONT, "selcont": SEL_CONT}


def patch(main):
    check(bytes(main[off(GET_SITE):off(GET_SITE) + 6]) == GET_STOCK,
          "Gradation getter at %#x differs from stock" % GET_SITE)
    check(bytes(main[off(SET_SITE):off(SET_SITE) + 6]) == SET_STOCK,
          "Gradation setter at %#x differs from stock" % SET_SITE)
    check(bytes(main[off(SEL_SITE):off(SEL_SITE) + 6]) == SEL_STOCK,
          "tone selector at %#x differs from stock" % SEL_SITE)
    check(set(main[off(AREA):off(AREA_END)]) == {0xff},
          "owned area %#x-%#x is not free" % (AREA, AREA_END))

    get = patch_aspect.assemble_syms(GET_SRC, GET_STUB, SYMS)
    setb = patch_aspect.assemble_syms(SET_SRC, SET_STUB, SYMS)
    sel = patch_aspect.assemble_syms(SEL_SRC, SEL_STUB, SYMS)
    check(GET_STUB + len(get) <= SET_STUB and SET_STUB + len(setb) <= SEL_STUB
          and SEL_STUB + len(sel) <= AREA_END, "stubs do not fit the owned area")

    m = bytearray(main)
    for at, code in ((GET_STUB, get), (SET_STUB, setb), (SEL_STUB, sel)):
        check(set(m[off(at):off(at) + len(code)]) == {0xff}, "stub slot %#x not free" % at)
        m[off(at):off(at) + len(code)] = code
    struct.pack_into("<I", m, off(KEYCELL), 0)
    m[off(TABLE):off(TABLE) + 2 * NSLOT] = b"\0" * (2 * NSLOT)

    m[off(GET_SITE):off(GET_SITE) + 7] = b"\xdc" + struct.pack("<i", GET_STUB - GET_SITE) + b"\xcb\xcb"
    m[off(SET_SITE):off(SET_SITE) + 6] = b"\xdc" + struct.pack("<i", SET_STUB - SET_SITE) + b"\xcb"
    m[off(SEL_SITE):off(SEL_SITE) + 6] = b"\xdc" + struct.pack("<i", SEL_STUB - SEL_SITE) + b"\xcb"
    print("  per-filter Gradation: %d slots (k = (code-0x59)*%d + variant), table %#x, key cell %#x"
          % (NSLOT, VARIANT_MAX, TABLE, KEYCELL))
    print("  get stub %#x (%d B), set stub %#x (%d B), selector stub %#x (%d B)"
          % (GET_STUB, len(get), SET_STUB, len(setb), SEL_STUB, len(sel)))
    print("  no persistence mirror; the settings state block is never accessed by the stubs")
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
