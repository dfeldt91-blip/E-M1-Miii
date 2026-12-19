#!/usr/bin/env python3
"""Per-ART-filter Gradation persistence through the firmware's own settings save/restore.

  MN10300_BIN=... python3 tools/patch_art_gradation_persist.py IN.BIN OUT.BIN \
      [--table 0x600d8020] [--slots 1152] [--block-offset 0x62c00000] \
      [--table-in-use] [--version 0x1715]

The live per-filter Gradation table is ordinary main-block RAM.  The 1 MiB
settings state block (0x62be0000-0x62ce0000) must never be touched outside the
firmware's own save/restore routines: the camera reboots when our code accesses
it at runtime.  This patch therefore shuttles the table only inside those two
routines:

  SAVE    0x60024b47  writes the whole block to flash 0x4e920000.
                      Hook at the entry (before the checksum over
                      +0x40..+0xfffc0 is computed): copy
                      {u32 magic, u32 slots, u16 table[slots]} to a fixed
                      offset in the block, then replay the hooked stock
                      instructions and re-enter at 0x60024b4f.
  RESTORE 0x614c7273  copies the block from flash and validates magic,
                      version and checksum.
                      Hook after the validity decision (0x614c732a): if the
                      block holds our magic and slot count, copy the table
                      back into RAM, then replay the hooked stock
                      instruction and re-enter at 0x614c7330.

The block offset is above the settings registry's allocation bound: the
rebuild 0x60024ddf records the block data end as a u16 at 0x62be0008, so the
registry can never allocate past 0x62beffff.  The default offset is
0x62c00000 (+0x20000).  The offset is inside the checksummed range, so the
saved table is protected by the block's own checksum.

The live table address is a CLI parameter so this patch composes with the
per-filter Gradation editor patch (tools/patch_art_gradation_editor.py): that
patch owns the table, this one only persists it.  Default 0x600d8020 is the
table of tools/patch_art_gradation_prop.py.  --table-in-use skips the
"table area is stock 0xff padding" check, for chaining after the companion
patch has already initialized the table.

Stubs live in main-block 0xff padding at 0x600d7800-0x600d8000 (documented
free in docs/ART_GRADATION_PROP.md section 4; below the prop patch's
0x600d8010-0x600d9000, art_gradation, the LV stub and the vector table).

Outside the two hooked routines nothing in this patch reads or writes
0x62be0000-0x62ce0000: the stubs are only reachable through the two jmp sites
inside those routines, and the table is in main-block RAM.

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

# Settings state block (RAM; saved to flash whole at power-off, restored at boot).
BLOCK, BLOCK_END = 0x62be0000, 0x62ce0000
BLOCK_CHECK_LO, BLOCK_CHECK_HI = BLOCK + 0x40, BLOCK + 0xfffc0   # block checksum range
DEFAULT_BLOCK_OFF = 0x62c00000          # +0x20000, above the u16 allocation bound

# Hook sites.  Stock bytes are checked before anything is written.
SAVE_SITE, SAVE_STOCK = 0x60024b47, bytes.fromhex("4204fcaccc")   # mov d0,(4,sp); movhu (0x61ea5bcc),d0 (3 of 6)
SAVE_CONT = 0x60024b4f
REST_SITE, REST_STOCK = 0x614c732a, bytes.fromhex("fca84dfd38")   # movbu (0x6238fd4d),d0 (5 of 6)
REST_CONT = 0x614c7330

# Owned area: main-block 0xff padding, documented free.
AREA, AREA_END = 0x600d7800, 0x600d8000
SAVE_STUB, REST_STUB = AREA, AREA + 0x100

DEFAULT_TABLE = 0x600d8020              # TABLE of patch_art_gradation_prop.py
DEFAULT_SLOTS = 1152                   # 36 codes x 32 variants
MAGIC = 0x31535047                     # "GPS1" in little-endian memory
PAYLOAD = 8                            # u32 magic + u32 slots, then u16 table[]

SAVE_SRC = """
    mov d0,(4,sp)
    add -24,sp
    mov d1,(0,sp)
    mov d2,(4,sp)
    mov d3,(8,sp)
    mov a0,(12,sp)
    mov a1,(16,sp)
    mov a2,(20,sp)
    mov BLOCKOFF,a0
    mov MAGIC,d0
    mov d0,(a0)
    mov NSLOT,d0
    mov d0,(4,a0)
    mov TABLE,a1
    add 8,a0
    mov NSLOT,d0
1:
    movhu (a1),d1
    movhu d1,(a0)
    add 2,a1
    add 2,a0
    add -1,d0
    bne 1b
    mov (0,sp),d1
    mov (4,sp),d2
    mov (8,sp),d3
    mov (12,sp),a0
    mov (16,sp),a1
    mov (20,sp),a2
    add 24,sp
    movhu (0x61ea5bcc),d0
    jmp SAVE_CONT
"""

REST_SRC = """
    add -24,sp
    mov d1,(0,sp)
    mov d2,(4,sp)
    mov d3,(8,sp)
    mov a0,(12,sp)
    mov a1,(16,sp)
    mov a2,(20,sp)
    mov BLOCKOFF,a0
    mov (a0),d0
    cmp MAGIC,d0
    bne 1f
    mov (4,a0),d0
    cmp NSLOT,d0
    bne 1f
    add 8,a0
    mov TABLE,a1
    mov NSLOT,d0
2:
    movhu (a0),d1
    movhu d1,(a1)
    add 2,a0
    add 2,a1
    add -1,d0
    bne 2b
1:
    mov (0,sp),d1
    mov (4,sp),d2
    mov (8,sp),d3
    mov (12,sp),a0
    mov (16,sp),a1
    mov (20,sp),a2
    add 24,sp
    movbu (0x6238fd4d),d0
    jmp REST_CONT
"""


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def arg(name, default):
    if name in sys.argv:
        return int(sys.argv[sys.argv.index(name) + 1], 0)
    return default


def patch(main):
    table = arg("--table", DEFAULT_TABLE)
    slots = arg("--slots", DEFAULT_SLOTS)
    block_off = arg("--block-offset", DEFAULT_BLOCK_OFF)
    check(slots > 0, "slot count must be positive")
    check(table >= BASE and table + 2 * slots <= BASE + len(main),
          "table %#x+%d is outside the main block" % (table, 2 * slots))
    check(table + 2 * slots <= AREA or table >= AREA_END,
          "table %#x overlaps the stub area %#x-%#x" % (table, AREA, AREA_END))
    check(block_off % 16 == 0, "block offset must be 16-byte aligned")
    check(block_off >= BLOCK + 0x10000,
          "block offset %#x is not above the registry's u16 allocation bound" % block_off)
    check(block_off >= BLOCK_CHECK_LO and block_off + PAYLOAD + 2 * slots <= BLOCK_CHECK_HI,
          "block offset %#x is outside the block's checksummed range" % block_off)
    check(bytes(main[off(SAVE_SITE):off(SAVE_SITE) + len(SAVE_STOCK)]) == SAVE_STOCK,
          "settings save routine at %#x differs from stock" % SAVE_SITE)
    check(bytes(main[off(REST_SITE):off(REST_SITE) + len(REST_STOCK)]) == REST_STOCK,
          "settings restore routine at %#x differs from stock" % REST_SITE)
    check(set(main[off(AREA):off(AREA_END)]) == {0xff},
          "owned area %#x-%#x is not free" % (AREA, AREA_END))
    if "--table-in-use" not in sys.argv:
        check(set(main[off(table):off(table) + 2 * slots]) == {0xff},
              "table area %#x+%d is not free padding in the stock input (--table-in-use if a companion patch owns it)"
              % (table, 2 * slots))

    syms = {"BLOCKOFF": block_off, "MAGIC": MAGIC, "NSLOT": slots, "TABLE": table,
            "SAVE_CONT": SAVE_CONT, "REST_CONT": REST_CONT}
    save = patch_aspect.assemble_syms(SAVE_SRC, SAVE_STUB, syms)
    rest = patch_aspect.assemble_syms(REST_SRC, REST_STUB, syms)
    check(len(save) <= REST_STUB - SAVE_STUB and len(rest) <= AREA_END - REST_STUB,
          "stubs do not fit the owned area")
    check(set(main[off(SAVE_STUB):off(SAVE_STUB) + len(save)]) == {0xff}
          and set(main[off(REST_STUB):off(REST_STUB) + len(rest)]) == {0xff},
          "stub slot is not free")

    m = bytearray(main)
    m[off(SAVE_STUB):off(SAVE_STUB) + len(save)] = save
    m[off(REST_STUB):off(REST_STUB) + len(rest)] = rest
    m[off(SAVE_SITE):off(SAVE_SITE) + 5] = b"\xdc" + struct.pack("<i", SAVE_STUB - SAVE_SITE)
    m[off(REST_SITE):off(REST_SITE) + 5] = b"\xdc" + struct.pack("<i", REST_STUB - REST_SITE)
    print("  table %#x (%d x u16), block payload at %#x (magic %#x)"
          % (table, slots, block_off, MAGIC))
    print("  save stub %#x (%d B) -> %#x, restore stub %#x (%d B) -> %#x"
          % (SAVE_STUB, len(save), SAVE_CONT, REST_STUB, len(rest), REST_CONT))
    print("  block access only inside 0x%x/0x%x" % (SAVE_SITE, REST_SITE))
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
