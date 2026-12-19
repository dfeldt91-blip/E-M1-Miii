#!/usr/bin/env python3
"""ART Gradation editor redirect (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_gradation_editor.py IN.BIN OUT.BIN [--version 0x1715]

The broad per-filter patch (tools/patch_art_gradation_prop.py) hooks the scalar
property getter/setter 0x6005fa9c / 0x6005fb4d.  The image path reads Gradation
through the getter, so that hook also runs during capture; the camera reboots
both on a Gradation change and on taking a picture.

This patch keeps the per-filter storage and the tone-selector redirect of
tools/patch_art_gradation_per_filter.py (the selector hook 0x603df14e is in
the image path but is the part that was stable on the camera), keeps the ART
Gradation SCP cell and editor record of tools/patch_art_gradation_scp.py, and
moves the write-side UI redirect from the settings wrapper 0x602ca6c1 - which
the ART Gradation editor never calls - to the wrapper the editor does call:

  0x602ca6ae  EXTHU d0
              CALL 0x602cb975,[d2,d3,a2],0x10
              RET [],4

Lab trace (OM-Emu E139, ART SCP Gradation editor, one sub-dial step) shows the
editor's dial reaching 0x602ca6ae with d0 = 0x69 (Gradation) and d1 = the new
GUI value, via

  0x608a992a  CALL 0x608d606a          ; direct-function editor commit
  0x608d60a1  CALL 0x602ca6ae         ; the hook site

The stub writes the per-filter slot ({Auto << 8 | list index + 1}) and its
persistence mirror, then runs the stock wrapper body, so the shared
0x8eb9/0x9961 value and every stock UI side effect still happen.  The slot is
k = (code - 0x59) * 256 + variant with the variant identity of
docs/ART_VARIANT_ID.md: code = property 0x9481, family index from the 25-byte
SUBIDX table, variant = 0x44c1[family index] (1-based; 0 and single families
read as 1).  No register or stack field at the get/set carries the variant, so
this is plain memory reads - no KEYCELL dependency.  The stub also refreshes
KEYCELL to 01 VV 00 MM so the composed Gradation get at 0x602ca6a5 (UI-only)
resolves the same slot.

Nothing is hooked in the capture path: a lab capture run hits 0x6005fa9c
thousands of times and 0x602ca6ae never (docs/ART_GRADATION_EDITOR.md).

The tool refuses unless the input is the official 1.6 file with good block
checksums, the stock bytes at the hook site match, and the stub area is free.
Nothing is flashed: it only writes OUT.BIN.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
STOCK_NAME = "OLY_E_139_1600_0000_0000.BIN"
STOCK_SHA256 = "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
STOCK_SIZE = 109838336

# The settings wrapper the direct-function editor's dial actually calls.
SITE = 0x602ca6ae
SITE_STOCK = bytes.fromhex("1ccdc612e010df0004")     # exthu d0; call 0x602cb975,[d2,d3,a2],0x10; ret [],4
STUB = 0x600df800                                   # main-block 0xff padding, below the vector page
STUB_ROOM = 0x300                                   # stub code; SUBIDX sits at 0x600dfb00

# Composed per-filter patch: KEYCELL / TABLE and the selector stub.
KEYCELL = 0x612ec000
TABLE = 0x612ec010
CELL_BASE = 0x612ec00c                              # per-filter patch: resolved mirror base
PERSIST_MAGIC = 0x50415247                          # "GRAP"
TONEREC = 0x604da80c                                # SID 0x69 Gradation validator record
PM_PROP = 0x9481                                    # Picture Mode code (byte)
FAM_PROP = 0x44c1                                   # family subtype (13 indices)
DESC_TAB = 0xa26a3dc8                                # property descriptor table
SUBIDX = 0x600dfb00                                 # 25-byte code -> 0x44c1 index, 0xff = single
SUBIDX_BYTES = bytes([0x01, 0xff, 0x04, 0xff, 0x02, 0x03, 0x09, 0x05, 0xff, 0x06,
                      0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x07,
                      0x08, 0x0a, 0x0b, 0x0c, 0xff])
CODE_LO, CODE_HI = 0x59, 0x7c

# Variant identity (docs/ART_VARIANT_ID.md): code = 0x9481, family index =
# SUBIDX[code-0x64], subtype = 0x44c1[index] (1-based, 0 -> 1, single family -> 1).
# No register or stack field at the Gradation get/set carries the variant.
STUB_SRC = """add -24,sp
mov d0,(0,sp)
mov d1,(4,sp)
mov d2,(8,sp)
mov d3,(12,sp)
mov a2,(16,sp)
mov (0,sp),d0
exthu d0
cmp 0x69,d0
beq ag_ed_start
cmp 0x9f,d0
bne ag_ed_restore
ag_ed_start:
mov %(pm)#x,d0
exthu d0
asr 4,d0
asl 3,d0
mov %(dtab)#x,a0
add d0,a0
movhu (a0),d1
mov d1,d0
cmp %(pm)#x,d0
bne ag_ed_restore
mov (4,a0),a1
cmp 0,a1
beq ag_ed_restore
movbu (a1),d3
mov d3,d0
cmp %(clo)#x,d0
blt ag_ed_restore
cmp %(chi1)#x,d0
bge ag_ed_restore
mov %(subidx)#x,a0
add -%(clo0)#x,d3
movbu (d3,a0),d2
add %(clo0)#x,d3
cmp 0xff,d2
beq ag_ed_single
mov %(fam)#x,d0
exthu d0
asr 4,d0
asl 3,d0
mov %(dtab)#x,a0
add d0,a0
movhu (a0),d1
mov d1,d0
cmp %(fam)#x,d0
bne ag_ed_single
mov (4,a0),a1
cmp 0,a1
beq ag_ed_single
movhu (2,a0),d0
cmp d2,d0
ble ag_ed_single
movbu (d2,a1),d2
cmp 0,d2
bne ag_ed_have
ag_ed_single:
mov 1,d2
ag_ed_have:
mov d2,d1
asl 16,d1
mov d3,d0
or d0,d1
mov 0x01000000,d0
or d0,d1
mov KCELL,a2
mov d1,(a2)
mov d3,d0
add -%(lo)#x,d0
asl 8,d0
add d2,d0
mov d0,d3
mov TABLE,a2
add d3,d3
movhu (d3,a2),d2
mov (0,sp),d0
exthu d0
cmp 0x9f,d0
beq ag_ed_auto
mov TONEREC,a0
mov (8,a0),a0
clr d0
ag_ed_find:
cmp 64,d0
bge ag_ed_restore
mov d0,d1
asl2 d1
mov (d1,a0),d1
mov (4,sp),a1
cmp a1,d1
beq ag_ed_found
inc d0
bra ag_ed_find
ag_ed_found:
mov 0xff00,d1
and d1,d2
add 1,d0
or d0,d2
bra ag_ed_write
ag_ed_auto:
mov 0xff,d1
and d1,d2
mov (4,sp),d1
and 1,d1
asl 8,d1
or d1,d2
ag_ed_write:
mov TABLE,a2
movhu d2,(d3,a2)
mov CELLBASE,a2
mov (a2),a2
cmp 0,a2
beq ag_ed_restore
mov (a2),a1
mov %(magic)#x,d0
cmp d0,a1
bne ag_ed_restore
add 4,a2
movhu d2,(d3,a2)
ag_ed_restore:
mov (16,sp),a2
mov (12,sp),d3
mov (8,sp),d2
mov (4,sp),d1
mov (0,sp),d0
add 24,sp
exthu d0
call uicore,[d2,d3,a2],0x10
ret [],4
""" % {"pm": PM_PROP, "fam": FAM_PROP, "dtab": DESC_TAB, "subidx": SUBIDX,
       "clo": CODE_LO, "chi1": CODE_HI + 1, "clo0": 0x64, "lo": CODE_LO,
       "magic": PERSIST_MAGIC}
UICORE = 0x602cb975                                # stock body of the wrapper


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def patch(main):
    import patch_aspect
    import patch_art_gradation_scp as scp
    import patch_art_gradation_per_filter as base
    check(bytes(main[off(SITE):off(SITE) + len(SITE_STOCK)]) == SITE_STOCK,
          "editor settings wrapper at %#x differs from stock" % SITE)
    m = scp.patch(main)                             # the ART tone cell and its 0x69 editor record
    m = bytearray(base.patch(m))                    # per-filter selector + storage + UI get
    check(set(m[off(STUB):off(STUB) + STUB_ROOM]) == {0xff}, "stub area %#x is not free" % STUB)
    check(set(m[off(SUBIDX):off(SUBIDX) + len(SUBIDX_BYTES)]) == {0xff},
          "subtype index table %#x is not free" % SUBIDX)
    code = patch_aspect.assemble_syms(STUB_SRC, STUB, {"KCELL": KEYCELL, "TABLE": TABLE,
                                                      "CELLBASE": CELL_BASE,
                                                      "TONEREC": TONEREC, "uicore": UICORE})
    check(len(code) <= STUB_ROOM, "stub does not fit (%d bytes)" % len(code))
    m[off(STUB):off(STUB) + len(code)] = code
    m[off(SUBIDX):off(SUBIDX) + len(SUBIDX_BYTES)] = SUBIDX_BYTES
    jmp = b"\xdc" + struct.pack("<i", STUB - SITE)
    m[off(SITE):off(SITE) + len(jmp)] = jmp
    m[off(SITE) + len(jmp):off(SITE) + len(SITE_STOCK)] = b"\xcb" * (len(SITE_STOCK) - len(jmp))
    print("  editor redirect: site %#x -> jmp %#x, stub %#x (%d bytes)" % (SITE, STUB, STUB, len(code)))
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
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                 struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
