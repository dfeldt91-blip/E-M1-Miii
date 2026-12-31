#!/usr/bin/env python3
"""patch_color_profile_native.py - native E-M1 III 12-bar Color Profile editor (v0x2600).
No PEN-F lifted host/editor code is emitted.  Uses the stock 0x129 Saturation
direct-function page for entry/exit and draws the 12 bars from settings
0x38d..0x398 inside the stock OSD flush.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import modcore  # noqa: E402
import olycompress  # noqa: E402
import patch_color_profile_defaults as defaults  # noqa: E402
import patch_profile_modes as modes  # noqa: E402

BASE = 0x60021020
BLOB_B = 0x60C6C000
BLOB_B_OFF = 0xC4AFE0
BLOB_END = 0x612F1000

OSD_COPY = 0x60CFB4A0
OSD_RECT = 0x60CFB2A3
OSD_BACK = 0x60CFAF26
OSD_STOCK = bytes.fromhex("cd7f05f06c")
OSD_HOOK = 0x60CFAF21

KEY_HOOK = 0x60CE5A30
KEY_STOCK = bytes.fromhex("dd71410100f030")
KEY_REPLAY = 0x60CF9BA1

SCP_OK_SITE = 0x60E7EA89
SCP_OK_STOCK = bytes.fromhex("dda41bfffff034")

FLUSH_SITE = 0x60CFAEC3
FLUSH_STOCK = bytes.fromhex("cff0f8fee4")
FLUSH_BACK = 0x60CFAEC8

GETTER = 0x602CB8F4
SETTER = 0x602CA855
OSD_SETPAL = 0x60CFAF38

# Free blob-B RAM (well below patch_profile_modes' 0x612dcd20 ring table).
FLAG = 0x612D4800
SEL = 0x612D4804
VALS = 0x612D4808
ARGB = 0x612D4840
PALOBJ = 0x612D4AC0
OSD_MGR = 0x612D4B10
NVINFO = 0x612D4B14
NDEST = 0x612D4B18
CLEAR_LAYER = 0x612D4B1C
CODE_OSD = 0x612D4B20
CODE_BG = 0x612D4D20
CODE_BARS = 0x612D4BE0
CODE_DIGIT = 0x612D4D60
CODE_KEY = 0x612D4E00
CODE_INIT = 0x612D5000
CODE_CAPTURE = 0x612D5200
CODE_SCPOK = 0x612D5300
CODE_POST = 0x612D6000
DIGIT_TABLE = 0x612D5400
PAL_ARM = 0x612D483C
SKIP_OK = 0x612D4838

SECTOR_RGB = (
    (255, 255, 0), (255, 128, 0), (255, 64, 0), (255, 0, 0),
    (255, 0, 255), (128, 0, 255), (0, 0, 255), (0, 128, 255),
    (0, 255, 255), (0, 255, 128), (0, 255, 0), (128, 255, 0))
SECTOR_ARGB = tuple((0xFF << 24) | (r << 16) | (g << 8) | b
                     for r, g, b in SECTOR_RGB)
DIM_ARGB = tuple((0x20 << 24) | (r << 16) | (g << 8) | b
                  for r, g, b in SECTOR_RGB)
WHITE = 0xFFFFFFFF
PAL_FIRST = 0x60
PAL_COUNT = 25
PAL_ARGB = DIM_ARGB + SECTOR_ARGB + (WHITE,)

# 7-segment table copied from patch_profile_host (our own native UI data).
SEGS = ((1, 0, 6, 2), (6, 2, 2, 5), (6, 9, 2, 5), (1, 14, 6, 2),
        (0, 9, 2, 5), (0, 2, 2, 5), (1, 7, 6, 2))
MASKS = (0x3F, 0x06, 0x5B, 0x5F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)
SEG_BYTES = b"".join(struct.pack("<4H", *r) for r in SEGS)
TAB_BYTES = SEG_BYTES + bytes(MASKS)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def build_native(main):
    from patch_color_profile_editor import asm
    main = defaults.patch(main, True, True)
    main = modes.patch_pm7(main)
    m = bytearray(main)
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "native: blob B does not recompress identically")

    def g(a):
        return a - BLOB_B

    # ---- palette data and object -----------------------------------------
    check(set(gui[g(ARGB):g(ARGB) + 4 * PAL_COUNT]) == {0xFF}, "palette ARGB area not free")
    gui[g(ARGB):g(ARGB) + 4 * PAL_COUNT] = b"".join(struct.pack("<I", c) for c in PAL_ARGB)
    check(set(gui[g(PALOBJ):g(PALOBJ) + 0x50]) == {0xFF}, "palette object area not free")
    pal_block = b"\x00" * 0x48 + struct.pack("<IH", PALOBJ + 0x4C, 1)
    gui[g(PALOBJ):g(PALOBJ) + len(pal_block)] = pal_block

    # ---- digit table ------------------------------------------------------
    check(set(gui[g(CODE_DIGIT):g(CODE_DIGIT) + 16]) == {0xFF}, "digit area not free")
    # Keep the digit segment table in blob B right after CODE_DIGIT's code below?

    # ---- CODE_OSD ----------------------------------------------------------
    osd_code = asm(("""
    ADD -20,SP
    MOV d2,(4,SP)
    MOV d3,(8,SP)
    MOV a2,(12,SP)
    MOV a3,(16,SP)
    MOV a0,(0x@NVINFO@)
    MOV a1,(0x@NDEST@)
    CALL 0x@OSDCOPY@,[d2,d3,a2,a3],0x6c
    MOV (0x@FLAG@),d0
    CMP 0,d0
    BEQ osd_done
    MOV (0x@NDEST@),d0
    ADD -0x621f011c,d0
    CMP 0x80,d0
    BCS osd_layer1
    ADD 0x80,d0
    CMP 0x80,d0
    BCS osd_layer2
    JMP osd_done
osd_layer2:
    MOV (0x@NDEST@),d0
    CMP.W 0x621f00dc,d0
    BCS osd_layer0
    MOV 2,d1
    BRA osd_layer2_go
osd_layer0:
    MOV 0,d1
osd_layer2_go:
    MOV d1,(0x@CLEARLAYER@)
    CLR d1
    MOV d1,(0x@NVINFO@)
    CALL 0x@CODEBG@,[],0
    JMP osd_done
osd_layer1:
    MOV 1,d1
    MOV d1,(0x@CLEARLAYER@)
    MOV 0x7f,d1
    MOV d1,(0x@NVINFO@)   # clear colour 0x7f
    CALL 0x@CODEBG@,[],0
    CALL 0x@CODEBARS@,[],0
osd_done:
    MOV (4,SP),d2
    MOV (8,SP),d3
    MOV (12,SP),a2
    MOV (16,SP),a3
    ADD 20,SP
    JMP 0x@OSDBACK@
    """.replace("@NVINFO@", "612d4b14").replace("@NDEST@", "612d4b18")
       .replace("@OSDCOPY@", "60cfb4a0").replace("@FLAG@", "612d4800")
       .replace("@CODEBG@", "%x" % CODE_BG).replace("@CLEARLAYER@", "%x" % CLEAR_LAYER).replace("@CODEBARS@", "%x" % CODE_BARS)
       .replace("@OSDBACK@", "60cfaf26").replace("@PALOBJ@", "%x" % PALOBJ)
       .replace("@ARGB@", "%x" % ARGB).replace("@FIRST@", "%x" % PAL_FIRST)
       .replace("@SETPAL@", "%x" % OSD_SETPAL)).splitlines(), CODE_OSD)

    bg_code = asm(("""
    ADD -92,SP
    MOV 0x1e0,d0
    MOV d0,(4,SP)
    MOV (0x@NVINFO@),d0
    MOV d0,(8,SP)
    MOV (0x@CLEARLAYER@),d0
    MOV d0,(12,SP)
    CLR d0
    CLR d1
    MOV 0x2d0,a1
    MOV (0x@NDEST@),a0
    CALL 0x@RECT@,[d2,d3,a2,a3],92
    ADD 92,SP
    RET [],0
    """.replace("@NVINFO@", "612d4b14").replace("@NDEST@", "612d4b18").replace("@CLEARLAYER@", "612d4b1c").replace("@RECT@", "60cfb2a3")).splitlines(), CODE_BG)

    bars_code = asm(("""
    ADD -0x28,SP
    MOV (0x@SEL@),d1
    MOV d1,(4,SP)
    CLR d0
    MOV d0,(12,SP)
    MOV (0x@NDEST@),a2
bars_loop:
    MOV (12,SP),d0
    CMP 12,d0
    BNE bars_not_done
    JMP bars_done
bars_not_done:
    MOV (12,SP),d0
    ADD d0,d0
    ADD d0,d0
    MOV 0x@VALS@,a1
    MOV a1,d1
    ADD d1,d0
    MOV d0,a0
    MOV (a0),d0
    MOV d0,(16,SP)
    MOV (12,SP),d0
    MOV 0x38,d1
    MUL d1,d0
    ADD 0x1e,d0
    MOV d0,(20,SP)
    MOV d0,d2
    MOV (12,SP),d0
    ADD 0x60,d0
    MOV (4,SP),d1
    MOV (12,SP),d3
    CMP d1,d3
    BNE bars_col_ok
    ADD 12,d0
bars_col_ok:
    MOV d0,(24,SP)
    MOV d0,a3
    ADD -92,SP
    MOV 0x64,d0
    ADD d0,d0
    MOV d0,(4,SP)
    MOV a3,(8,SP)
    MOV 1,d0
    MOV d0,(12,SP)
    MOV d2,d0
    ADD 21,d0
    MOV 0x50,d1
    MOV 2,a1
    MOV a2,a0
    CALL 0x@RECT@,[d2,d3,a2,a3],92
    ADD 92,SP
    MOV (16,SP),d0
    ADD 5,d0
    CMP 0,d0
    BGE bars_hpos
    CLR d0
bars_hpos:
    CMP 10,d0
    BLS bars_hok
    MOV 10,d0
bars_hok:
    MOV 0x14,d1
    MUL d1,d0
    MOV d0,a3
    CMP 0,d0
    BNE bars_fill
    JMP bars_after_fill
bars_fill:
    MOV 0x118,d3
    MOV a3,d0
    SUB d0,d3
    ADD -92,SP
    MOV a3,(4,SP)
    MOV (116,SP),d0
    MOV d0,(8,SP)
    MOV 1,d0
    MOV d0,(12,SP)
    MOV (112,SP),d0
    MOV d3,d1
    MOV 44,a1
    MOV a2,a0
    CALL 0x@RECT@,[d2,d3,a2,a3],92
    ADD 92,SP
bars_after_fill:
    MOV (4,SP),d0
    MOV (12,SP),d1
    CMP d0,d1
    BNE bars_digit
    MOV (20,SP),d2
    ADD -92,SP
    MOV 3,d0
    MOV d0,(4,SP)
    MOV 0x78,d0
    MOV d0,(8,SP)
    MOV 1,d0
    MOV d0,(12,SP)
    MOV d2,d0
    MOV 0x11c,d1
    MOV 44,a1
    MOV a2,a0
    CALL 0x@RECT@,[d2,d3,a2,a3],92
    ADD 92,SP
bars_digit:
    MOV (16,SP),d0
    MOV (20,SP),d1
    CMP 0,d0
    BGE bars_dpos
    MOV d1,d2
    ADD 0x16,d2
    MOV d2,(24,SP)
    ADD 0x0e,d1
    MOV d1,d2
    ADD -92,SP
    MOV 2,d0
    MOV d0,(4,SP)
    MOV 0x78,d0
    MOV d0,(8,SP)
    MOV 1,d0
    MOV d0,(12,SP)
    MOV d2,d0
    MOV 0x131,d1
    MOV 6,a1
    MOV a2,a0
    CALL 0x@RECT@,[d2,d3,a2,a3],92
    ADD 92,SP
    BRA bars_do_digit
bars_dpos:
    ADD 0x12,d1
    MOV d1,(24,SP)
bars_do_digit:
    MOV (16,SP),d0
    CMP 0,d0
    BGE bars_abs
    CLR d1
    SUB d0,d1
    MOV d1,d0
bars_abs:
    CMP 9,d0
    BLS bars_digok
    MOV 9,d0
bars_digok:
    MOV (24,SP),d1
    CALL 0x@DIGIT@,[d2,d3,a2,a3],0x10
bars_next:
    MOV (12,SP),d0
    ADD 1,d0
    MOV d0,(12,SP)
    JMP bars_loop
bars_done:
    ADD 0x28,SP
    RET [],0
    """.replace("@SEL@", "612d4804").replace("@NVINFO@", "612d4b14").replace("@NDEST@", "612d4b18")
       .replace("@VALS@", "612d4808").replace("@RECT@", "60cfb2a3")
       .replace("@DIGIT@", "%x" % CODE_DIGIT)).splitlines(), CODE_BARS)

    # ---- digits ------------------------------------------------------------
    # Digit routine from patch_profile_host, white colour 0x78, at y base 0x12a.
    digit_code = asm(("""
    ADD -0x10,SP
    MOV d1,(8,SP)
    MOV 0x@TAB@,a0
    MOV d0,a1
    ADD a1,a0
    MOVBU (a0),d0
    MOV d0,(0,SP)
    CLR d0
    MOV d0,(4,SP)
digit_loop:
    MOV (0,SP),d0
    CMP 0,d0
    BNE digit_more
    JMP digit_done
digit_more:
    MOV (4,SP),d0
    CMP 7,d0
    BNE digit_more2
    JMP digit_done
digit_more2:
    MOV (0,SP),d1
    BTST 1,d1
    BNE digit_seg
    JMP digit_noseg
digit_seg:
    MOV (4,SP),d0
    ADD d0,d0
    ADD d0,d0
    ADD d0,d0
    MOV 0x@SEG@,a0
    MOV d0,a1
    ADD a1,a0
    MOVHU (0,a0),d0
    MOV (8,SP),d1
    ADD d1,d0
    MOV d0,d2
    MOVHU (2,a0),d0
    ADD 0x12a,d0
    MOV d0,d3
    MOVHU (4,a0),d0
    MOV d0,a3
    MOVHU (6,a0),d0
    MOV d0,(12,SP)
    ADD -92,SP
    MOV (104,SP),d0
    MOV d0,(4,SP)
    MOV 0x78,d0
    MOV d0,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    MOV d2,d0
    MOV d3,d1
    MOV a3,a1
    MOV a2,a0
    CALL 0x@RECT@,[d2,d3,a2,a3],92
    ADD 92,SP
digit_noseg:
    MOV (0,SP),d0
    LSR 1,d0
    MOV d0,(0,SP)
    MOV (4,SP),d0
    ADD 1,d0
    MOV d0,(4,SP)
    JMP digit_loop
digit_done:
    ADD 0x10,SP
    RET [d2,d3,a2,a3],0x10
    """.replace("@TAB@", "%x" % (DIGIT_TABLE + len(SEG_BYTES)))
       .replace("@SEG@", "%x" % DIGIT_TABLE).replace("@RECT@", "60cfb2a3")).splitlines(), CODE_DIGIT)

    # ---- CODE_INIT --------------------------------------------------------
    init_code = asm(("""
    ADD -32,SP
    MOV d1,(4,SP)
    MOV d2,(8,SP)
    MOV d3,(12,SP)
    MOV a0,(16,SP)
    MOV a1,(20,SP)
    MOV a2,(24,SP)
    MOV a3,(28,SP)
    CLR d2
init_loop:
    MOV 0x38d,d0
    ADD d2,d0
    CALL 0x@GET@,[d2,d3,a2,a3],20
    MOV d2,d1
    ADD d1,d1
    ADD d1,d1
    MOV d1,a1
    MOV 0x@VALS@,a0
    ADD a1,a0
    MOV d0,(a0)
    INC d2
    CMP 12,d2
    BLT init_loop
    MOV 1,d0
    MOV d0,(0x@FLAG@)
    CLR d0
    MOV d0,(0x@SEL@)
    MOV (4,SP),d1
    MOV (8,SP),d2
    MOV (12,SP),d3
    MOV (16,SP),a0
    MOV (20,SP),a1
    MOV (24,SP),a2
    MOV (28,SP),a3
    ADD 32,SP
    RET [],0
    """.replace("@PALOBJ@", "%x" % PALOBJ).replace("@ARGB@", "%x" % ARGB)
       .replace("@FIRST@", "%x" % PAL_FIRST).replace("@SETPAL@", "%x" % OSD_SETPAL)
       .replace("@GET@", "%x" % GETTER).replace("@VALS@", "%x" % VALS)
       .replace("@FLAG@", "%x" % FLAG).replace("@SEL@", "%x" % SEL)).splitlines(), CODE_INIT)

    # ---- CODE_KEY ---------------------------------------------------------
    # While the native editor is active, swallow editing keys so the stock
    # Saturation slider never moves.  Code_post does the actual state update.
    key_code = asm(("""
    MOV d1,(28,SP)
    MOV (0x@FLAG@),d1
    CMP 0,d1
    BEQ key_replay
    CMP.W 0x9008,d0
    BEQ key_consume
    CMP.W 0x900a,d0
    BEQ key_consume
    CMP.W 0x9004,d0
    BEQ key_consume
    CMP.W 0x9006,d0
    BEQ key_consume
    CMP.W 0x9031,d0
    BEQ key_consume
    CMP.W 0x9032,d0
    BEQ key_consume
key_replay:
    MOV (28,SP),d1
    JMP 0x@REPLAY@
key_consume:
    MOV (28,SP),d1
    CLR d0
    RET [d2,d3,a2,a3],0x30
    """.replace("@FLAG@", "%x" % FLAG).replace("@REPLAY@", "%x" % KEY_REPLAY)).splitlines(), CODE_KEY)

    # ---- CODE_CAPTURE -----------------------------------------------------
    cap_code = asm(("""
    MOV a0,(0x@OSDMGR@)
    MOVM [d2,d3,a2,a3],(SP)
    ADD -28,SP
    JMP 0x@BACK@
    """.replace("@OSDMGR@", "%x" % OSD_MGR).replace("@BACK@", "%x" % FLUSH_BACK)).splitlines(), CODE_CAPTURE)

    # ---- CODE_SCPOK -------------------------------------------------------
    scpok_code = asm(("""
    CMP.W 0x129,d1
    BNE scpok_stock
    ADD -24,SP
    MOV d1,(4,SP)
    MOV a1,(8,SP)
    MOV 0x6f,d0
    CALL 0x@GET@,[d2,d3,a2,a3],20
    MOV (4,SP),d1
    MOV (8,SP),a1
    ADD 24,SP
    CMP 7,d0
    BNE scpok_stock
    MOV 1,d0
    MOV d0,(0x@SKIPOK@)
    MOV d0,(0x@PALARM@)
    CALL 0x@INIT@,[],0
    CLR d0
    JMP 0x60e7eaa4
scpok_stock:
    MOV 0x12,d0
    CALL 0x60e7062d,[d2,d3,a2,a3],52
    JMP 0x60e7ea90
    """.replace("@GET@", "%x" % GETTER).replace("@INIT@", "%x" % CODE_INIT).replace("@PALARM@", "%x" % PAL_ARM).replace("@SKIPOK@", "%x" % SKIP_OK)).splitlines(), CODE_SCPOK)


    post_code = asm(("""
    ADD -32,SP
    MOV d1,(4,SP)
    MOV d2,(8,SP)
    MOV d3,(12,SP)
    MOV a0,(16,SP)
    MOV a1,(20,SP)
    MOV a2,(24,SP)
    MOV a3,(28,SP)
    MOV (0x@FLAG@),d0
    CMP 0,d0
    BNE post_has_flag
    JMP post_done
post_has_flag:
    MOV 0x@PALOBJ@,a0
    MOV 0x@ARGB@,a1
    MOV 0x60,d0
    MOV 25,d1
    CALL 0x60cfaf38,[],0
    CLR d0
    CALL 0x60cfb921,[d2,a2],92
    MOV.W (428,SP),d1
    MOV (0x@SKIPOK@),d0
    CMP 0,d0
    BEQ post_skip_cleared
    CLR d0
    MOV d0,(0x@SKIPOK@)
    CMP.W 0x900c,d1
    BNE post_skip_cleared
    JMP post_repaint
post_skip_cleared:
    CMP.W 0x900c,d1
    BNE not_exit_900c
    JMP post_exit
not_exit_900c:
    CMP.W 0x900e,d1
    BNE not_exit_900e
    JMP post_exit
not_exit_900e:
    CMP.W 0x9014,d1
    BNE not_exit_9014
    JMP post_exit
not_exit_9014:
    CMP.W 0x9000,d1
    BNE not_exit_9000
    JMP post_exit
not_exit_9000:
    CMP.W 0x971e,d1
    BNE not_exit_971e
    JMP post_exit
not_exit_971e:
    CMP.W 0x9008,d1
    BNE not_key_left
    JMP post_left
not_key_left:
    CMP.W 0x900a,d1
    BNE not_key_right
    JMP post_right
not_key_right:
    CMP.W 0x9004,d1
    BNE not_key_up
    JMP post_up
not_key_up:
    CMP.W 0x9006,d1
    BNE not_key_down
    JMP post_down
not_key_down:
    CMP.W 0x9032,d1
    BNE not_key_dial_up
    JMP post_up
not_key_dial_up:
    CMP.W 0x9031,d1
    BNE not_key_dial_down
    JMP post_down
not_key_dial_down:
    JMP post_done
post_exit:
    CLR d0
    MOV d0,(0x@FLAG@)
    JMP post_done
post_left:
    MOV (0x@SEL@),d0
    CMP 0,d0
    BNE post_left_dec
    JMP post_repaint
post_left_dec:
    ADD -1,d0
    MOV d0,(0x@SEL@)
    JMP post_repaint
post_right:
    MOV (0x@SEL@),d0
    CMP 11,d0
    BNE post_right_inc
    JMP post_repaint
post_right_inc:
    ADD 1,d0
    MOV d0,(0x@SEL@)
    JMP post_repaint
post_up:
    MOV 1,d2
    BRA post_adjust
post_down:
    MOV -1,d2
post_adjust:
    MOV (0x@SEL@),d0
    ADD d0,d0
    ADD d0,d0
    MOV 0x@VALS@,a0
    MOV a0,d1
    ADD d1,d0
    MOV d0,a0
    MOV (a0),d0
    ADD d2,d0
    CMP 5,d0
    BLE post_hi
    MOV 5,d0
post_hi:
    CMP -5,d0
    BGE post_lo
    MOV -5,d0
post_lo:
    MOV d0,(a0)
    MOV (0x@SEL@),d3
    ADD 0x38d,d3
    MOV d3,d2
    MOV d0,d1
    MOV d2,d0
    ADD -4,SP
    CALL 0x602ca855,[d2,d3],16
    ADD 4,SP
    MOV 0xffff,d0
    MOV.W d0,(428,SP)
post_repaint:
    MOV 0xffff,d0
    MOV.W d0,(428,SP)
    MOV (0x@OSDMGR@),a0
    CMP 0,a0
    BNE post_do_repaint
    JMP post_done
post_do_repaint:
    ADD -8,SP
    MOV 0x1e0,d0
    MOV d0,(4,SP)
    MOV (0x@OSDMGR@),a0
    CLR d0
    CLR d1
    MOV 0x2d0,a1
    CALL 0x60cfaec3,[],0
    CALL 0x60cfae82,[],4
    ADD 8,SP
post_done:
    MOV (4,SP),d1
    MOV (8,SP),d2
    MOV (12,SP),d3
    MOV (16,SP),a0
    MOV (20,SP),a1
    MOV (24,SP),a2
    MOV (28,SP),a3
    ADD 32,SP
    MOV.W (396,SP),d0
    CMP.W 63599,d0
    JMP 0x60CE5A41
    """.replace("@PALARM@", "%x" % PAL_ARM).replace("@ARGB@", "%x" % ARGB)
       .replace("@FLAG@", "%x" % FLAG).replace("@SKIPOK@", "%x" % SKIP_OK)
       .replace("@SEL@", "%x" % SEL).replace("@VALS@", "%x" % VALS)
       .replace("@OSDMGR@", "%x" % OSD_MGR).replace("@PALOBJ@", "%x" % PALOBJ)).splitlines(), CODE_POST)

    # ---- write all code/data into blob B ----------------------------------
    blobs = [
        ("CODE_OSD", CODE_OSD, osd_code),
        ("CODE_BG", CODE_BG, bg_code),
        ("CODE_BARS", CODE_BARS, bars_code),
        ("CODE_DIGIT", CODE_DIGIT, digit_code),
        ("CODE_KEY", CODE_KEY, key_code),
        ("CODE_INIT", CODE_INIT, init_code),
        ("CODE_CAPTURE", CODE_CAPTURE, cap_code),
        ("CODE_SCPOK", CODE_SCPOK, scpok_code),
        ("CODE_POST", CODE_POST, post_code),
    ]
    for name, addr, data in blobs:
        check(set(gui[g(addr):g(addr) + len(data)]) == {0xFF},
              "%s area %#x is not free" % (name, addr))
        gui[g(addr):g(addr) + len(data)] = data
        print("  native %-12s %#x (%d B)" % (name, addr, len(data)))
    # digit segment table after CODE_DIGIT
    check(set(gui[g(DIGIT_TABLE):g(DIGIT_TABLE) + len(TAB_BYTES)]) == {0xFF},
          "digit table area is not free")
    gui[g(DIGIT_TABLE):g(DIGIT_TABLE) + len(TAB_BYTES)] = TAB_BYTES

    # ---- hook stock sites -------------------------------------------------
    for name, site, stock, target in (
        ("OSD_COPY", OSD_HOOK, OSD_STOCK, CODE_OSD),
        ("KEY", KEY_HOOK, KEY_STOCK, CODE_KEY),
        ("FLUSH", FLUSH_SITE, FLUSH_STOCK, CODE_CAPTURE),
        ("SCP_OK", SCP_OK_SITE, SCP_OK_STOCK, CODE_SCPOK),
        ("POST", 0x60CE5A37, bytes.fromhex("fab48c01fc"), CODE_POST),
    ):
        check(bytes(gui[g(site):g(site) + len(stock)]) == stock,
              "%s hook site %#x differs from stock" % (name, site))
        if name == "KEY":
            hook = asm(["CALL 0x%x,[d2,d3,a2,a3],0x30" % target], site)
            check(len(hook) == len(stock), "KEY hook call is not 7 bytes")
            gui[g(site):g(site) + len(hook)] = hook
        else:
            jmp = asm(["JMP 0x%x" % target], site)
            check(len(jmp) == 5, "%s hook jump is not 5 bytes" % name)
            gui[g(site):g(site) + 5] = jmp
            if len(stock) > 5:
                gui[g(site) + 5:g(site) + len(stock)] = b"\xcb" * (len(stock) - 5)
        print("  native hook %-7s %#x -> %#x" % (name, site, target))

    # state init
    check(set(gui[g(FLAG):g(FLAG) + 0x40]) == {0xFF}, "native state area is not free")
    for a, v in ((FLAG, 0), (SEL, 0), (SKIP_OK, 0), (OSD_MGR, 0), (NVINFO, 0), (NDEST, 0)):
        struct.pack_into("<I", gui, g(a), v)

    # repack blob B
    cg = olycompress.pack(bytes(gui))
    check(len(cg) <= (BLOB_END - BASE) - (BLOB_B_OFF + 32), "native: blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < csz:
        m[BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(cg))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(bytes(m), BLOB_B_OFF) == bytes(gui),
          "native: recompressed blob B does not decode to the edit")
    print("  native patch complete: %d code bytes, blob B %#x -> %#x"
          % (sum(len(d) for _, _, d in blobs), csz, len(cg)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    try:
        modcore.verify_stock(fw)
    except modcore.BuildError as e:
        sys.exit("refusing to patch: %s" % e)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = build_native(blocks[0]["plain"])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
