#!/usr/bin/env python3
"""patch_color_profile_native.py - native E-M1 III 12-bar Color Profile editor.

Builds on stock 1.6 plus the 0x2500 Color Profile base (native defaults sync,
Picture Mode 7 / i-Enhance repurposed as Color Profile, pipeline 11).  No PEN-F
lifted host/editor code is emitted.

Entry is a repurposed custom Button Function: stock Picture Mode function code
284 / action 99 (the infrastructure of patch_picture_mode_button.py), labelled
"Color Profile".  On live view (in Color Profile mode) the button cycles
Off -> Saturation -> Luminance -> Off.  No SCP cell or INFO hook is installed.

The 12 saturation bars come from settings 0x38d..0x398 and are drawn inside
the stock OSD flush, using the stock opaque layer-2 VSC palette.  The 12
luminance bars come from settings 0x3b1..0x3bc (hidden Color Profile preset 3)
and are applied by hooking the single Color Profile colour-builder call at
0x603def9a: the stock builder 0x603ded29 runs first (writing the saturation
change at record +20), then the stub writes the per-sector lightness shift at
record +22 from LIGHT_LUT.  Stock leaves +22 at 0.  The factory default of
0x3b1..0x3bc is a non-zero vector (4,4,4,4,4,3,4,4,4,4,4,4), which is treated
as neutral and normalised to zeros when the luminance page is first opened.
The full "SATURATION" or "LUMINANCE" heading is drawn centred at the top of
the panel in a 5x7 pixel font at twice the digit scale; the 12 bars and their
values sit in the lower part of the screen (bars y 208..408, digits y 426..442)
so the middle of the live view stays clear.

Key input: physical keys are caught in the stock raw-key translator (blob A
0x608d3783) while the editor is active; UP/DOWN edit the selected value,
LEFT/RIGHT and the dials select the channel, and OK/MENU/INFO or the first
shutter half-press exit.  When the editor is closed the translator replays the
stock path unchanged.  The deferred hook refreshes the editor on every GUI
event while active so display/EVF switches reassert the overlay.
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
BLOB_A = 0x60803000
BLOB_A_OFF = 0x7E1FE0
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
CODE_BARS = 0x612D6A00
CODE_DIGIT = 0x612D4D60
CODE_KEY = 0x612D4E00
CODE_INIT = 0x612D5000
CODE_CAPTURE = 0x612D5200
CODE_SCPOK = 0x612D5300
CODE_POST = 0x612D6000
DIGIT_TABLE = 0x612D5400
CODE_INFO = 0x612D5500
PAL_ARM = 0x612D483C
SKIP_OK = 0x612D4838
KEY_TMP = 0x612D4D10
CLEAR_PENDING = 0x612D4D18
DRAW_ARM = 0x612D4D14
DEFER_CODE = 0x612D6400
VSC_PAL = 0x612D7000
CODE_PAL = 0x612D6800
# Luminance axis: editor state in the free gap after ARGB (0x612D48A4..),
# the builder hook and its tables in main-block free space after the defaults
# stub (0x600D7CA8.., before 0x600D8000; 0x600D6200 is used by panorama in
# all-mods builds), and the editor loader after VSC_PAL (0x612D7000..0x612D7064).
AXIS = 0x612D48A4
CODE_LUM = 0x600D7D00
LUM_LUT = 0x600D7DB0
LUM_DEFAULT = 0x600D7DD0
CODE_LUMLOAD = 0x612D7600
CODE_LABEL = 0x612D7800
LABEL_SAT_TAB = 0x612D7A00
LABEL_LUM_TAB = 0x612D7C00
BUILDER_SITE = 0x603DEF9A
BUILDER_STOCK = bytes.fromhex("cd8ffdf060")
BUILDER_RESUME = 0x603DEF9F
PROP_DESC = 0xA26A3DC8
F6FA_DESC_OFF = 0x7B78          # (property 0xf6fa >> 4) * 8
LUM_BASE = 0x3B1
LUM_LUT_VALUES = (-300, -240, -180, -120, -60, 0, 60, 120, 180, 240, 300)
LUM_DEFAULT_VALUES = (4, 4, 4, 4, 4, 3, 4, 4, 4, 4, 4, 4)
CP_NAME_SID = 0xF60
CP_NAME_TEXT = "Color Profile"
LANG_SEC, LANG_TAB, LANG_RAM, LANG_RUN = 0x223C00, 0x32C9C, 0xA402B560, 0x36A90
EXTRA_TEXT_LISTS = (0x611ECC28, 0x611ED420)
LABEL_LISTS = (0x611B3F94, 0x611B6F38, 0x611BAE04, 0x61269588,
                0x6126C5A0, 0x61270630, 0x61277BFC, 0x6127AC8C, 0x6127ED1C)
PM_SET_ROWS = 0x61265B44
XLAT_CODE = 0x612D6600
ACTION = 0x612D4D0C
BG_VINFO = 0x612D4D1C
S1_GUARD = 0x612D4D08

# Custom button: repurpose Picture Mode function 284 / action 99
BUTTON_CODE = 284
BUTTON_STUB = 0x600D6180
BUTTON_LIST = 0x600D6100
BUTTON_TABLE = 0x600D62E0
BUTTON_SPECIAL = 0x600D6320
BUTTON_FUNC_ROW = 0x60F23504
BUTTON_JUMP_TABLE = 0x60F37E64
BUTTON_BACK = 0x60CC4AAB
BUTTON_ROW_STOCK = (69, 284, 29)
BUTTON_JUMP_STOCK = 0x60CC4AAB
BUTTON_STR = 0x600D6370
BUTTON_LABEL = b"Color Profile\0"
BUTTON_LABELS = (
    (0x611D8A64, (284, 3, 54)),
    (0x61296124, (284, 3, 54)),
    (0x61295F20, (284, 4, 0x169)),
    (0x6129649C, (284, 4, 0x170)),
)
STOCK_FULL = [3333, 44, 106, 84, 85, 3297, 88, 22, 3279, 3348, 3349, 3350,
               3351, 3341, 34, 682, 1431, 3352, 472, 603, 6, 9, 436, 567,
               3408, 452, 765, 1139, 1292, 1072, 157, 3428, 1680, 3431, 241,
               36, 1872, 3200]
SPECIAL_SID, SPECIAL_PREFIX = 0x38, 3209
FULL_RECS = (0x604DB608, 0x604DB61C, 0x604DB630, 0x604DB644, 0x604DB658,
              0x604DB66C, 0x604DB680, 0x604DB694, 0x604DB6A8, 0x604DB6BC,
              0x604DB6D0, 0x604DB6E4, 0x604DB6F8, 0x604DB70C, 0x604DB720,
              0x604DB734)
SPECIAL_REC = 0x604DB748
DEFAULT_MODES = [0, 1, 2, 3, 4, 5, 6, 7, 9]

SECTOR_RGB = (
    (255, 255, 0), (255, 128, 0), (255, 64, 0), (255, 0, 0),
    (255, 0, 255), (128, 0, 255), (0, 0, 255), (0, 128, 255),
    (0, 255, 255), (0, 255, 128), (0, 255, 0), (128, 255, 0))
SECTOR_ARGB = tuple((0xFF << 24) | (r << 16) | (g << 8) | b
                     for r, g, b in SECTOR_RGB)
DIM_ARGB = tuple((0x20 << 24) | (r << 16) | (g << 8) | b
                  for r, g, b in SECTOR_RGB)
WHITE = 0xFFFFFFFF
PAL_FIRST = 0x20
PAL_COUNT = 25
PAL_ARGB = DIM_ARGB + SECTOR_ARGB + (WHITE,)


def _vsc_colour(r, g, b, a):
    """AARRGGBB -> VSC palette word (tra << 24 | Cr << 16 | Cb << 8 | Y)."""
    y = (19595 * r + 38470 * g + 7471 * b) >> 16
    cb = ((-11056 * r - 21712 * g + 32768 * b) >> 16) + 128
    cr = ((32768 * r - 27440 * g - 5328 * b) >> 16) + 128
    return ((a >> 3) << 24) | ((cr & 0xFF) << 16) | ((cb & 0xFF) << 8) | (y & 0xFF)


VSC_PAL_WORDS = tuple(
    _vsc_colour(r, g, b, a)
    for a, (r, g, b) in ([(0x20, c) for c in SECTOR_RGB]
                          + [(0xFF, c) for c in SECTOR_RGB]
                          + [(0xFF, (255, 255, 255))])
)

# 7-segment table copied from patch_profile_host (our own native UI data).
SEGS = ((1, 0, 6, 2), (6, 2, 2, 5), (6, 9, 2, 5), (1, 14, 6, 2),
        (0, 9, 2, 5), (0, 2, 2, 5), (1, 7, 6, 2))
MASKS = (0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)
SEG_BYTES = b"".join(struct.pack("<4H", *r) for r in SEGS)
TAB_BYTES = SEG_BYTES + bytes(MASKS)

# 5x7 pixel font for the full "SATURATION" / "LUMINANCE" page labels.
AXIS_FONT = {
    "S": (".###.", "#....", "#....", ".###.", "....#", "....#", ".###."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "N": ("#...#", "##..#", "#.#.#", "#.#.#", "#..##", "#...#", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
}


def _label_rects(word, y_top=24, scale=4, gap=4, center=360):
    """Rectangles {x, y, w, h} for WORD in AXIS_FONT, centred at CENTER."""
    gw = 5 * scale
    width = len(word) * gw + (len(word) - 1) * gap
    x0 = center - width // 2
    rects = []
    for li, ch in enumerate(word):
        gx = x0 + li * (gw + gap)
        for ry, row in enumerate(AXIS_FONT[ch]):
            c = 0
            while c < 5:
                if row[c] != "#":
                    c += 1
                    continue
                s = c
                while c < 5 and row[c] == "#":
                    c += 1
                x, y, w = gx + s * scale, y_top + ry * scale, (c - s) * scale
                for r in rects:
                    if r[0] == x and r[1] + r[3] == y and r[2] == w:
                        r[3] += scale
                        break
                else:
                    rects.append([x, y, w, scale])
    return tuple(tuple(r) for r in rects)


LABEL_SAT_RECTS = _label_rects("SATURATION")
LABEL_LUM_RECTS = _label_rects("LUMINANCE")
LABEL_SAT_BYTES = b"".join(struct.pack("<4H", *r) for r in LABEL_SAT_RECTS)
LABEL_LUM_BYTES = b"".join(struct.pack("<4H", *r) for r in LABEL_LUM_RECTS)


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_lang(block1):
    """Add our own Color Profile 1 string so art_gradation's Faded Matte SID 0xABD does not collide."""
    b = bytearray(block1)
    o = LANG_SEC
    check(set(b[o + LANG_RUN:o + LANG_RUN + 0x150]) == {0}, "language zero run is not free")
    sid = CP_NAME_SID
    ptr = struct.unpack_from("<I", b, o + LANG_TAB + 4 * sid)[0]
    check(not (LANG_RAM <= ptr < LANG_RAM + 0x36C00), "sid %#x already points into the section" % sid)
    enc = CP_NAME_TEXT.encode("utf-16-le") + b"\0\0"
    pos = LANG_RUN + 0x100
    check(pos + len(enc) <= LANG_RUN + 0x150, "no room for %r" % CP_NAME_TEXT)
    b[o + pos:o + pos + len(enc)] = enc
    struct.pack_into("<I", b, o + LANG_TAB + 4 * sid, LANG_RAM + pos)
    print("  language string %#x = %r at block1+%#x" % (sid, CP_NAME_TEXT, o + pos))
    return bytes(b)


def build_native(main):
    from patch_color_profile_editor import asm
    main = defaults.patch(main, True, True)
    main = modes.patch_pm7(main, name_sid=CP_NAME_SID)
    m = bytearray(main)

    # ---- Color Profile luminance hook: after the stock colour builder ----
    check(bytes(m[BUILDER_SITE - BASE:BUILDER_SITE - BASE + len(BUILDER_STOCK)]) == BUILDER_STOCK,
          "colour builder call site %#x differs from stock" % BUILDER_SITE)
    builder_jmp = asm(["JMP 0x%x" % CODE_LUM], BUILDER_SITE)
    check(len(builder_jmp) == 5, "colour builder hook jump is not 5 bytes")
    check(set(m[CODE_LUM - BASE:LUM_DEFAULT - BASE + 24]) == {0xFF},
          "luminance hook/tables area %#x..%#x is not free"
          % (CODE_LUM, LUM_DEFAULT + 24))
    m[BUILDER_SITE - BASE:BUILDER_SITE - BASE + 5] = builder_jmp
    print("  native hook BUILDER %#x -> %#x" % (BUILDER_SITE, CODE_LUM))

    # ---- custom button: repurpose Picture Mode function 284 / action 99 ----
    for lo, hi in ((0x600D6100, 0x600D61F0), (0x600D62E0, 0x600D6380)):
        check(set(m[lo - BASE:hi - BASE]) == {0xFF},
              "button patch area %#x..%#x is not free" % (lo, hi))
    for rec in FULL_RECS:
        sid, fl, lp, ap, nb, el = struct.unpack_from("<HHIIHH", m, rec - BASE)
        check((fl, nb, el) == (0x80, 76, 2), "full-button record %#x differs" % rec)
        check(list(struct.unpack_from("<38H", m, lp - BASE)) == STOCK_FULL,
              "stock button list behind record %#x differs" % rec)
    sid, fl, lp, ap, nb, el = struct.unpack_from("<HHIIHH", m, SPECIAL_REC - BASE)
    check((sid, fl, nb, el) == (SPECIAL_SID, 0x80, 78, 2), "special button record differs")
    check(list(struct.unpack_from("<39H", m, lp - BASE)) == [SPECIAL_PREFIX] + STOCK_FULL,
          "stock special button list differs")
    new_list = STOCK_FULL[:-1] + [BUTTON_CODE, 3200]
    special = [SPECIAL_PREFIX] + new_list
    table = struct.pack("<%dH" % (len(DEFAULT_MODES) + 1), *(DEFAULT_MODES + [0xffff]))
    m[BUTTON_LIST - BASE:BUTTON_LIST - BASE + 2 * len(new_list)] = struct.pack(
        "<%dH" % len(new_list), *new_list)
    m[BUTTON_SPECIAL - BASE:BUTTON_SPECIAL - BASE + 2 * len(special)] = struct.pack(
        "<%dH" % len(special), *special)
    m[BUTTON_TABLE - BASE:BUTTON_TABLE - BASE + len(table)] = table
    for rec in FULL_RECS:
        struct.pack_into("<I", m, rec - BASE + 4, BUTTON_LIST)
        struct.pack_into("<H", m, rec - BASE + 12, 2 * len(new_list))
    struct.pack_into("<I", m, SPECIAL_REC - BASE + 4, BUTTON_SPECIAL)
    struct.pack_into("<H", m, SPECIAL_REC - BASE + 12, 2 * len(special))

    toggle_code = asm(("""
    MOV (0x@FLAG@),d0
    CMP 0,d0
    BNE button_active
    ADD -28,SP
    MOV d0,(20,SP)
    MOV a1,(24,SP)
    MOV 0x6f,d0
    CALL 0x@GET@,[d2,d3,a2,a3],20
    MOV d0,d1
    MOV (20,SP),d0
    MOV (24,SP),a1
    ADD 28,SP
    CMP 7,d1
    BNE button_done
    CALL 0x@INIT@,[],0
    CLR d0
    MOV d0,(0x@CLEARPEND@)
    MOV 1,d0
    MOV d0,(0x@PALARM@)
    MOV d0,(0x@DRAWARM@)
    BRA button_done
button_active:
    MOV (0x@AXIS@),d0
    CMP 0,d0
    BNE button_close
    CALL 0x@LUMLOAD@,[],0
    MOV 1,d0
    MOV d0,(0x@PALARM@)
    MOV d0,(0x@DRAWARM@)
    BRA button_done
button_close:
    CLR d0
    MOV d0,(0x@FLAG@)
    MOV 1,d0
    MOV d0,(0x@CLEARPEND@)
    MOV d0,(0x@DRAWARM@)
button_done:
    JMP 0x@BACK@
    """.replace("@FLAG@", "%x" % FLAG).replace("@GET@", "%x" % GETTER)
       .replace("@INIT@", "%x" % CODE_INIT).replace("@CLEARPEND@", "%x" % CLEAR_PENDING)
       .replace("@PALDONE@", "%x" % SKIP_OK)
       .replace("@AXIS@", "%x" % AXIS).replace("@LUMLOAD@", "%x" % CODE_LUMLOAD)
       .replace("@PALARM@", "%x" % PAL_ARM).replace("@DRAWARM@", "%x" % DRAW_ARM)
       .replace("@BACK@", "%x" % BUTTON_BACK)).splitlines(), BUTTON_STUB)
    check(len(toggle_code) <= 0x140, "button toggle stub does not fit")
    check(set(m[BUTTON_STUB - BASE:BUTTON_STUB - BASE + len(toggle_code)]) == {0xFF},
          "button stub area is not free")
    m[BUTTON_STUB - BASE:BUTTON_STUB - BASE + len(toggle_code)] = toggle_code
    check(set(m[BUTTON_STR - BASE:BUTTON_STR - BASE + len(BUTTON_LABEL)]) == {0xFF},
          "button label string area is not free")
    m[BUTTON_STR - BASE:BUTTON_STR - BASE + len(BUTTON_LABEL)] = BUTTON_LABEL
    print("  button toggle stub %#x (%d B), code 284 / action 99, label %r"
          % (BUTTON_STUB, len(toggle_code), BUTTON_LABEL[:-1].decode()))

    # ---- raw key translator hook in blob A (0x608d377e) -------------------
    acsz = struct.unpack_from("<I", m, BLOB_A_OFF + 16)[0]
    ga = bytearray(olycompress.unpack(m, BLOB_A_OFF))
    check(olycompress.pack(bytes(ga)) == bytes(m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 + acsz]),
          "native: blob A does not recompress identically")
    xlat_stock = bytes.fromhex("938308abc505")
    xo = 0x608D3783 - BLOB_A
    check(bytes(ga[xo:xo + len(xlat_stock)]) == xlat_stock,
          "translator hook site differs from stock")
    xjmp = asm(["JMP 0x%x" % XLAT_CODE], 0x608D3783)
    check(len(xjmp) == 5, "translator hook jump is not 5 bytes")
    ga[xo:xo + 5] = xjmp
    ga[xo + 5] = 0xCB
    cga = olycompress.pack(bytes(ga))
    old_a_end = BLOB_A_OFF + 32 + acsz
    check(len(cga) <= (BLOB_B_OFF - BLOB_A_OFF - 32),
          "native: blob A does not fit")
    m[BLOB_A_OFF + 32:BLOB_A_OFF + 32 + len(cga)] = cga
    if len(cga) < acsz:
        m[BLOB_A_OFF + 32 + len(cga):old_a_end] = b"\xff" * (old_a_end - BLOB_A_OFF - 32 - len(cga))
    struct.pack_into("<I", m, BLOB_A_OFF + 16, len(cga))
    check(olycompress.unpack(bytes(m), BLOB_A_OFF) == bytes(ga),
          "native: recompressed blob A does not decode to the edit")

    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "native: blob B does not recompress identically")

    def g(a):
        return a - BLOB_B

    # ---- custom button labels and action row ------------------------------
    for a, stock_lbl in BUTTON_LABELS:
        c, t, l = struct.unpack_from("<IHH", gui, g(a))
        check((c, t, l) == stock_lbl, "button label entry %#x differs" % a)
        # type 1 = inline ASCII pointer (same form patch_hsl_button uses)
        struct.pack_into("<HHI", gui, g(a) + 4, 1, 8, BUTTON_STR)
    row = g(BUTTON_FUNC_ROW)
    check(struct.unpack_from("<3I", gui, row) == BUTTON_ROW_STOCK,
          "button function row differs")
    struct.pack_into("<I", gui, row + 8, 99)
    j = g(BUTTON_JUMP_TABLE)
    check(struct.unpack_from("<I", gui, j)[0] == BUTTON_JUMP_STOCK,
          "button action-99 jump entry differs")
    struct.pack_into("<I", gui, j, BUTTON_STUB)

    # ---- remaining i-Enhance label tables ----------------------------------
    for a in EXTRA_TEXT_LISTS:
        row = g(a)
        check(struct.unpack_from("<IHH", gui, row) == (0x7, 4, 0x91),
              "PM text list %#x row 0 is not i-Enhance" % a)
        struct.pack_into("<H", gui, row + 6, CP_NAME_SID)
    for a in LABEL_LISTS:
        row = g(a)
        check(struct.unpack_from("<IHH", gui, row) == (0x7, 4, 0xCA9),
              "PM label list %#x row 0 is not i-Enhance" % a)
        struct.pack_into("<H", gui, row + 6, CP_NAME_SID)
    row = g(PM_SET_ROWS)
    check(struct.unpack_from("<IHH", gui, row) == (0x157, 4, 0x91),
          "Picture Mode Settings row 0 is not i-Enhance")
    struct.pack_into("<H", gui, row + 6, CP_NAME_SID)

    # ---- palette data and object -----------------------------------------
    check(set(gui[g(ARGB):g(ARGB) + 4 * PAL_COUNT]) == {0xFF}, "palette ARGB area not free")
    gui[g(ARGB):g(ARGB) + 4 * PAL_COUNT] = b"".join(struct.pack("<I", c) for c in PAL_ARGB)
    check(set(gui[g(PALOBJ):g(PALOBJ) + 0x50]) == {0xFF}, "palette object area not free")
    pal_block = b"\x00" * 0x48 + struct.pack("<IH", PALOBJ + 0x4C, 2)
    gui[g(PALOBJ):g(PALOBJ) + len(pal_block)] = pal_block

    # ---- digit table ------------------------------------------------------
    check(set(gui[g(CODE_DIGIT):g(CODE_DIGIT) + 16]) == {0xFF}, "digit area not free")
    # Keep the digit segment table in blob B right after CODE_DIGIT's code below?

    # ---- CODE_OSD ----------------------------------------------------------
    clear_lines = []
    for base, layer in ((0x621F009C, 2),):
        for k in range(4):
            vinfo = base + 16 * k
            clear_lines += [
                "MOV 0x%x,d0" % vinfo,
                "MOV d0,(0x%x)" % BG_VINFO,
                "MOV %d,d0" % layer,
                "MOV d0,(0x%x)" % CLEAR_LAYER,
                "CALL 0x%x,[],0" % CODE_BG,
            ]
    osd_code = asm(("""
    MOV a0,(0x@NVINFO@)
    MOV a1,(0x@NDEST@)
    CALL 0x@OSDCOPY@,[d2,d3,a2,a3],0x6c
    MOV (0x@FLAG@),d0
    CMP 0,d0
    BNE osd_start_clear
    MOV (0x@CLEARPEND@),d0
    CMP 0,d0
    BEQ osd_none
    CLR d0
    MOV d0,(0x@CLEARPEND@)
    BRA osd_start_clear
osd_none:
    JMP 0x@OSDBACK@
osd_start_clear:
    ADD -20,SP
    MOV d2,(4,SP)
    MOV d3,(8,SP)
    MOV a2,(12,SP)
    MOV a3,(16,SP)
    MOV 0x7f,d0
    MOV d0,(0x@NVINFO@)
@CLEARS@
    MOV (0x@FLAG@),d0
    CMP 0,d0
    BNE osd_draw
    MOV 0x100,d0
    MOV d0,(0x9C0002E4)
    MOV d0,(0x9C0002E8)
    JMP osd_restore
osd_draw:
    MOV 0x621F009C,d0
    MOV d0,(0x@NDEST@)
    CALL 0x@CODEBARS@,[],0
    MOV 0x621F00BC,d0
    MOV d0,(0x@NDEST@)
    CALL 0x@CODEBARS@,[],0
    # Re-upload the channel palette to both VSC banks on every active flush.
    # A display/EVF switch reloads stock palette banks, which previously reset
    # the bars to the stock blank/blank/white/RGB colours.
    MOV 0x@PALTAB@,a0
    MOV 0x9C000880,a1
    MOV 0x9C000A80,a2
    MOV 25,d2
osd_pal_loop:
    MOV (a0),d0
    MOV d0,(a1)
    MOV d0,(a2)
    ADD 4,a0
    ADD 4,a1
    ADD 4,a2
    ADD -1,d2
    BNE osd_pal_loop
    CLR d0
    MOV d0,(0x9C0002E4)
    MOV d0,(0x9C0002E8)
osd_restore:
    MOV (4,SP),d2
    MOV (8,SP),d3
    MOV (12,SP),a2
    MOV (16,SP),a3
    ADD 20,SP
    JMP 0x@OSDBACK@
    """.replace("@NVINFO@", "612d4b14").replace("@NDEST@", "612d4b18")
       .replace("@BGVINFO@", "%x" % BG_VINFO)
       .replace("@OSDCOPY@", "60cfb4a0").replace("@FLAG@", "612d4800")
       .replace("@CODEBG@", "%x" % CODE_BG).replace("@CLEARLAYER@", "%x" % CLEAR_LAYER).replace("@CODEBARS@", "%x" % CODE_BARS)
       .replace("@CLEARPEND@", "%x" % CLEAR_PENDING)
       .replace("@PALTAB@", "%x" % VSC_PAL)
       .replace("@CLEARS@", "\n    ".join(clear_lines))
       .replace("@OSDBACK@", "60cfaf26")).splitlines(), CODE_OSD)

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
    MOV (0x@BGVINFO@),a0
    CALL 0x@RECT@,[d2,d3,a2,a3],92
    ADD 92,SP
    RET [],0
    """.replace("@NVINFO@", "612d4b14").replace("@BGVINFO@", "%x" % BG_VINFO).replace("@CLEARLAYER@", "612d4b1c").replace("@RECT@", "60cfb2a3")).splitlines(), CODE_BG)

    bars_code = asm(("""
    ADD -0x28,SP
    MOV (0x@SEL@),d1
    MOV d1,(4,SP)
    CLR d0
    MOV d0,(12,SP)
    MOV (0x@NDEST@),a2
    CALL 0x@LABEL@,[d2,d3,a2,a3],0x10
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
    ADD 0x20,d0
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
    MOV 2,d0
    MOV d0,(12,SP)
    MOV d2,d0
    ADD 21,d0
    # BAR_TOP = 0xd0 (208): the custom encoder's imm8 range allows 128..255
    # but the CPU sign-extends it, so build 208 as 256 - 48.
    MOV 0x100,d1
    ADD -48,d1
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
    MOV 0x198,d3
    MOV a3,d0
    SUB d0,d3
    ADD -92,SP
    MOV a3,(4,SP)
    MOV (116,SP),d0
    MOV d0,(8,SP)
    MOV 2,d0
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
    MOV 0x38,d0
    MOV d0,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    MOV d2,d0
    MOV 0x19c,d1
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
    MOV 0x38,d0
    MOV d0,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    MOV d2,d0
    MOV 0x1b1,d1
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
       .replace("@AXIS@", "%x" % AXIS)
       .replace("@LABEL@", "%x" % CODE_LABEL)
       .replace("@DIGIT@", "%x" % CODE_DIGIT)).splitlines(), CODE_BARS)

    # ---- digits ------------------------------------------------------------
    # Digit routine from patch_profile_host, white colour 0x38, at y base 0x1aa
    # (bars occupy y 0xd0..0x198 so the middle of the live view stays clear).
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
    ADD 0x1aa,d0
    MOV d0,d3
    MOVHU (4,a0),d0
    MOV d0,a3
    MOVHU (6,a0),d0
    MOV d0,(12,SP)
    ADD -92,SP
    MOV (104,SP),d0
    MOV d0,(4,SP)
    MOV 0x38,d0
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
    CLR d0
    MOV d0,(0x@AXIS@)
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
       .replace("@FLAG@", "%x" % FLAG).replace("@SEL@", "%x" % SEL)
       .replace("@AXIS@", "%x" % AXIS)).splitlines(), CODE_INIT)

    # ---- CODE_KEY ---------------------------------------------------------
    # While the native editor is active, swallow editing keys so the stock
    # Saturation slider never moves.  Code_post does the actual state update.
    key_code = asm(("""
    MOV d1,(0x@KEYTMP@)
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
    CMP.W 0x972b,d0
    BEQ key_consume
key_replay:
    MOV (0x@KEYTMP@),d1
    JMP 0x@REPLAY@
key_consume:
    MOV (0x@KEYTMP@),d1
    CLR d0
    RET [d2,d3,a2,a3],0x30
    """.replace("@FLAG@", "%x" % FLAG).replace("@KEYTMP@", "%x" % KEY_TMP).replace("@REPLAY@", "%x" % KEY_REPLAY)).splitlines(), CODE_KEY)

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
    MOV d0,(0x@PALARM@)
    CALL 0x@INIT@,[],0
    JMP scpok_stock
scpok_stock:
    MOV 0x12,d0
    CALL 0x60e7062d,[d2,d3,a2,a3],52
    JMP 0x60e7ea90
    """.replace("@GET@", "%x" % GETTER).replace("@INIT@", "%x" % CODE_INIT).replace("@PALARM@", "%x" % PAL_ARM).replace("@SKIPOK@", "%x" % SKIP_OK)).splitlines(), CODE_SCPOK)


    info_code = asm(("""
    CMP.W 0x9014,d0
    BNE info_stock
    MOV (0x@FLAG@),d1
    CMP 0,d1
    BNE info_stock
    ADD -28,SP
    MOV d0,(20,SP)
    MOV a1,(24,SP)
    MOV 0x6f,d0
    CALL 0x@GET@,[d2,d3,a2,a3],20
    MOV d0,d1
    MOV (20,SP),d0
    MOV (24,SP),a1
    ADD 28,SP
    CMP 7,d1
    BNE info_stock
    CALL 0x@INIT@,[],0
    MOV 1,d0
    MOV d0,(0x@PALARM@)
    CLR d0
    MOV 4,d2
    MOV 7,a3
    RET [d2,d3,a2,a3],128
info_stock:
    MOV (0x61ea04d8),a0
    JMP 0x60e7e4ec
    """.replace("@GET@", "%x" % GETTER).replace("@INIT@", "%x" % CODE_INIT)
       .replace("@FLAG@", "%x" % FLAG)
       .replace("@PALARM@", "%x" % PAL_ARM)).splitlines(), CODE_INFO)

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
    MOV (0x@PALARM@),d0
    CMP 0,d0
    BEQ post_process_key
    CLR d0
    MOV d0,(0x@PALARM@)
    MOV d0,(0x@SKIPOK@)
    MOV 1,d0
    MOV d0,(0x@DRAWARM@)
    JMP post_done
post_process_key:
    MOV (0x@ACTION@),d0
    CMP 0,d0
    BEQ post_no_action
    CLR d1
    MOV d1,(0x@ACTION@)
    CMP 1,d0
    BNE act_not_left
    JMP post_left
act_not_left:
    CMP 2,d0
    BNE act_not_right
    JMP post_right
act_not_right:
    CMP 3,d0
    BNE act_not_up
    JMP post_up
act_not_up:
    CMP 4,d0
    BNE act_not_down
    JMP post_down
act_not_down:
    JMP post_exit
post_no_action:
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
    MOV 1,d0
    MOV d0,(0x@CLEARPEND@)
    MOV d0,(0x@DRAWARM@)
    JMP post_done
post_left:
    MOV (0x@SEL@),d0
    CMP 0,d0
    BNE post_left_dec
    MOV 11,d0
    MOV d0,(0x@SEL@)
    JMP post_repaint
post_left_dec:
    ADD -1,d0
    MOV d0,(0x@SEL@)
    JMP post_repaint
post_right:
    MOV (0x@SEL@),d0
    CMP 11,d0
    BNE post_right_inc
    CLR d0
    MOV d0,(0x@SEL@)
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
    MOV (0x@AXIS@),d1
    CMP 0,d1
    BEQ post_sat_base
    ADD 0x@LUMBASE@,d3
    BRA post_set_base
post_sat_base:
    ADD 0x38d,d3
post_set_base:
    MOV d3,d2
    MOV d0,d1
    MOV d2,d0
    ADD -4,SP
    CALL 0x602ca855,[d2,d3],16
    ADD 4,SP
post_repaint:
    MOV 1,d0
    MOV d0,(0x@DRAWARM@)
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
       .replace("@CLEARPEND@", "%x" % CLEAR_PENDING).replace("@DRAWARM@", "%x" % DRAW_ARM)
       .replace("@ACTION@", "%x" % ACTION).replace("@AXIS@", "%x" % AXIS)
       .replace("@LUMBASE@", "%x" % LUM_BASE)
       .replace("@SEL@", "%x" % SEL).replace("@VALS@", "%x" % VALS)
       .replace("@OSDMGR@", "%x" % OSD_MGR).replace("@PALOBJ@", "%x" % PALOBJ)).splitlines(), CODE_POST)

    # ---- CODE_DEFER: draw after the GUI state word has been updated --------
    defer_code = asm(("""
    MOV (0x@FLAG@),d0
    CMP 0,d0
    BEQ defer_check_arm
    CALL 0x@CODEPAL@,[],0
defer_check_arm:
    MOV (0x@DRAWARM@),d0
    CMP 0,d0
    BNE defer_go
    JMP defer_skip
defer_go:
    CLR d0
    MOV d0,(0x@DRAWARM@)
    ADD -32,SP
    MOV d1,(4,SP)
    MOV d2,(8,SP)
    MOV d3,(12,SP)
    MOV a0,(16,SP)
    MOV a1,(20,SP)
    MOV a2,(24,SP)
    MOV a3,(28,SP)
    MOV (0x@OSDMGR@),d0
    CMP 0,d0
    BNE defer_do_osd
    JMP defer_restore
defer_do_osd:
    ADD -8,SP
    MOV 0x1e0,d0
    MOV d0,(4,SP)
    MOV (0x@OSDMGR@),a0
    CLR d0
    CLR d1
    MOV 0x2d0,a1
    CALL 0x60cfaec3,[],0
    MOV (0x@FLAG@),d0
    CMP 0,d0
    BEQ defer_closed_draw
    MOV 0x@PALTAB@,a0
    MOV 0x9C000880,a1
    MOV 0x9C000A80,a2
    MOV 25,d2
defer_pal_loop:
    MOV (a0),d0
    MOV d0,(a1)
    MOV d0,(a2)
    ADD 4,a0
    ADD 4,a1
    ADD 4,a2
    ADD -1,d2
    BNE defer_pal_loop
    CLR d0
    CALL 0x60cfb921,[d2,a2],92
    CLR d0
    MOV d0,(0x9C0002E4)
    MOV d0,(0x9C0002E8)
    JMP defer_toggle_index
defer_closed_draw:
    CLR d0
    CALL 0x60cfb921,[d2,a2],92
    MOV 0x100,d0
    MOV d0,(0x9C0002E4)
    MOV d0,(0x9C0002E8)
defer_toggle_index:
    MOVBU (0x61e8c2a4),d0
    XOR 2,d0
    MOVBU d0,(0x61e8c2a4)
    ADD 8,SP
defer_restore:
    MOV (4,SP),d1
    MOV (8,SP),d2
    MOV (12,SP),d3
    MOV (16,SP),a0
    MOV (20,SP),a1
    MOV (24,SP),a2
    MOV (28,SP),a3
    ADD 32,SP
defer_skip:
    MOV (0x61e8bee0),d0
    JMP 0x60ce5a7e
    """.replace("@DRAWARM@", "%x" % DRAW_ARM).replace("@CODEPAL@", "%x" % CODE_PAL)
       .replace("@FLAG@", "%x" % FLAG).replace("@PALDONE@", "%x" % SKIP_OK)
       .replace("@CLEARPEND@", "%x" % CLEAR_PENDING)
       .replace("@PALTAB@", "%x" % VSC_PAL)
       .replace("@OSDMGR@", "%x" % OSD_MGR)).splitlines(), DEFER_CODE)

    # ---- CODE_XLAT: raw key translator hook (blob A entry 0x608d377e) ----
    xlat_code = asm(("""
    MOV (0x@S1GUARD@),d1
    CMP 0,d1
    BEQ xlat_check_active
    CMP.W 0x02010100,d0
    BNE xlat_check_active
    CLR d1
    MOV d1,(0x@S1GUARD@)
    JMP xlat_consume
xlat_check_active:
    MOV (0x@FLAG@),d1
    CMP 0,d1
    BNE xlat_active
    JMP xlat_stock
xlat_active:
    CMP.W 0x02001707,d0
    BEQ xlat_redraw
    CMP.W 0x0200170b,d0
    BEQ xlat_redraw
    CMP.W 0x0200170f,d0
    BEQ xlat_redraw
    CMP.W 0x02022301,d0
    BEQ xlat_redraw
    CMP.W 0x02021710,d0
    BEQ xlat_redraw
    JMP xlat_keys
xlat_redraw:
    MOV 1,d1
    MOV d1,(0x@DRAWARM@)
    JMP xlat_stock
xlat_keys:
    CMP.W 0x02000005,d0
    BNE xl1
    MOV 3,d1
    JMP xlat_act
xl1:
    CMP.W 0x02000006,d0
    BNE xl2
    MOV 4,d1
    JMP xlat_act
xl2:
    CMP.W 0x02000007,d0
    BNE xl3
    MOV 1,d1
    JMP xlat_act
xl3:
    CMP.W 0x02000008,d0
    BNE xl4
    MOV 2,d1
    JMP xlat_act
xl4:
    CMP.W 0x02031902,d0
    BNE xl5
    MOV 2,d1
    JMP xlat_act
xl5:
    CMP.W 0x02031903,d0
    BNE xl6
    MOV 1,d1
    JMP xlat_act
xl6:
    CMP.W 0x02000004,d0
    BNE xl7
    MOV 5,d1
    JMP xlat_act
xl7:
    CMP.W 0x02000089,d0
    BNE xl8
    MOV 5,d1
    JMP xlat_act
xl8:
    CMP.W 0x02001205,d0
    BNE xl9
    MOV 5,d1
    JMP xlat_act
xl9:
    CMP.W 0x02000100,d0
    BNE xl10
    MOV 1,d1
    MOV d1,(0x@S1GUARD@)
    MOV 5,d1
    JMP xlat_act
xl10:
    CMP.W 0x02010005,d0
    BEQ xlat_consume
    CMP.W 0x02010006,d0
    BEQ xlat_consume
    CMP.W 0x02010007,d0
    BEQ xlat_consume
    CMP.W 0x02010008,d0
    BEQ xlat_consume
    CMP.W 0x02010004,d0
    BEQ xlat_consume
    CMP.W 0x02010089,d0
    BEQ xlat_consume
    CMP.W 0x02011205,d0
    BEQ xlat_consume
    CMP.W 0x02010100,d0
    BEQ xlat_consume
    JMP xlat_stock
xlat_act:
    MOV d1,(0x@ACTION@)
    MOV 1,d1
    MOV d1,(0x@DRAWARM@)
xlat_consume:
    CLR d0
    RET [d2,d3,a2,a3],20
xlat_stock:
    MOV a0,a3
    MOV d0,d3
    CLR d2
    CMP d2,d3
    BHI xlat_scan
    JMP 0x608d3a76
xlat_scan:
    JMP 0x608d378c
    """.replace("@FLAG@", "%x" % FLAG).replace("@ACTION@", "%x" % ACTION)
       .replace("@DRAWARM@", "%x" % DRAW_ARM).replace("@S1GUARD@", "%x" % S1_GUARD)).splitlines(), XLAT_CODE)

    # ---- CODE_PAL: write channel palette to both VSC banks + hide HUD planes ----
    pal_code = asm(("""
    ADD -32,SP
    MOV d1,(4,SP)
    MOV d2,(8,SP)
    MOV d3,(12,SP)
    MOV a0,(16,SP)
    MOV a1,(20,SP)
    MOV a2,(24,SP)
    MOV a3,(28,SP)
    MOV 0x@PALTAB@,a0
    MOV 0x9C000880,a1
    MOV 0x9C000A80,a2
    MOV 25,d2
code_pal_loop:
    MOV (a0),d0
    MOV d0,(a1)
    MOV d0,(a2)
    ADD 4,a0
    ADD 4,a1
    ADD 4,a2
    ADD -1,d2
    BNE code_pal_loop
    CLR d0
    MOV d0,(0x9C0002E4)
    MOV d0,(0x9C0002E8)
    MOV (4,SP),d1
    MOV (8,SP),d2
    MOV (12,SP),d3
    MOV (16,SP),a0
    MOV (20,SP),a1
    MOV (24,SP),a2
    MOV (28,SP),a3
    ADD 32,SP
    RET [],0
    """.replace("@PALTAB@", "%x" % VSC_PAL)).splitlines(), CODE_PAL)

    # ---- CODE_LUM: builder hook - stock builder + per-sector lightness (+22) ----
    lum_code = asm(("""
    CALL 0x603ded29,[d2,d3,a2,a3],96
    ADD -24,SP
    MOV d2,(4,SP)
    MOV d3,(8,SP)
    MOV a2,(12,SP)
    MOV a3,(16,SP)
    # Resolve property 0xf6fa in the descriptor table 0xa26a3dc8.
    MOV 0x@PROPDESC@,a0
    ADD 0x@DESCOFF@,a0
    MOVHU (a0),d0
    CMP.W 0xf6fa,d0
    BNE lum_done
    MOV (4,a0),a2
    CMP 0,a2
    BEQ lum_done
    # a2 = &0xf6fa[24] = the 12 luminance settings (SET3, 0x3b1..0x3bc).
    ADD 48,a2
    # The stock factory default vector is neutral: leave +22 at 0.
    MOV 0x@DEFAULT@,a1
    MOV a2,a0
    CLR d2
lum_def_loop:
    MOVHU (a0),d1
    EXTH d1
    MOVHU (a1),d3
    EXTH d3
    CMP d3,d1
    BNE lum_apply
    ADD 2,a0
    ADD 2,a1
    INC d2
    CMP 12,d2
    BLT lum_def_loop
    JMP lum_done
lum_apply:
    MOV (12,SP),a0
    MOV (12,a0),a1
    ADD 0x2b0,a1
    MOV 0x@LUT@,a3
    CLR d2
lum_loop:
    # Read the setting (a2 points at 0x3b1..0x3bc), clamp to -5..+5 and
    # look up the lightness shift in LIGHT_LUT (a3).
    MOVHU (a2),d1
    EXTH d1
    CMP 5,d1
    BLE lum_hi
    MOV 5,d1
lum_hi:
    CMP -5,d1
    BGE lum_lo
    MOV -5,d1
lum_lo:
    ADD 5,d1
    ADD d1,d1
    MOV d1,a0
    ADD a3,a0
    MOVHU (a0),d0
    # Record r for setting index i is r = 6*(i & 1) + (i >> 1); record
    # stride is 24 bytes and the lightness shift is the s16 at +22.
    MOV d2,d1
    LSR 1,d1
    MOV d2,d3
    AND 1,d3
    CMP 0,d3
    BEQ lum_no6
    ADD 6,d1
lum_no6:
    MOV 24,d3
    MUL d3,d1
    MOV d1,a0
    ADD a1,a0
    MOVHU d0,(22,a0)
    ADD 2,a2
    INC d2
    CMP 12,d2
    BLT lum_loop
lum_done:
    MOV (4,SP),d2
    MOV (8,SP),d3
    MOV (12,SP),a2
    MOV (16,SP),a3
    ADD 24,SP
    JMP 0x@RESUME@
    """.replace("@PROPDESC@", "%x" % PROP_DESC)
       .replace("@DESCOFF@", "%x" % F6FA_DESC_OFF)
       .replace("@DEFAULT@", "%x" % LUM_DEFAULT)
       .replace("@LUT@", "%x" % LUM_LUT)
       .replace("@RESUME@", "%x" % BUILDER_RESUME)).splitlines(), CODE_LUM)

    # ---- CODE_LUMLOAD: switch to the luminance axis (0x3b1..0x3bc) --------
    lumload_code = asm(("""
    ADD -32,SP
    MOV d1,(4,SP)
    MOV d2,(8,SP)
    MOV d3,(12,SP)
    MOV a0,(16,SP)
    MOV a1,(20,SP)
    MOV a2,(24,SP)
    MOV a3,(28,SP)
    MOV 1,d0
    MOV d0,(0x@AXIS@)
    CLR d2
lumload_loop:
    MOV 0x@LUMBASE@,d0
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
    BLT lumload_loop
    # If all 12 values are the stock factory default vector, neutralise them.
    MOV 0x@VALS@,a0
    MOV 0x@DEF@,a1
    CLR d2
lumload_chk:
    MOV (a0),d0
    MOVHU (a1),d3
    EXTH d3
    CMP d3,d0
    BNE lumload_done
    ADD 4,a0
    ADD 2,a1
    INC d2
    CMP 12,d2
    BLT lumload_chk
    CLR d2
lumload_zero:
    MOV 0x@LUMBASE@,d0
    ADD d2,d0
    CLR d1
    ADD -4,SP
    CALL 0x@SET@,[d2,d3],16
    ADD 4,SP
    MOV d2,d1
    ADD d1,d1
    ADD d1,d1
    MOV d1,a1
    MOV 0x@VALS@,a0
    ADD a1,a0
    CLR d0
    MOV d0,(a0)
    INC d2
    CMP 12,d2
    BLT lumload_zero
lumload_done:
    MOV (4,SP),d1
    MOV (8,SP),d2
    MOV (12,SP),d3
    MOV (16,SP),a0
    MOV (20,SP),a1
    MOV (24,SP),a2
    MOV (28,SP),a3
    ADD 32,SP
    RET [],0
    """.replace("@AXIS@", "%x" % AXIS).replace("@GET@", "%x" % GETTER)
       .replace("@SET@", "%x" % SETTER).replace("@VALS@", "%x" % VALS)
       .replace("@LUMBASE@", "%x" % LUM_BASE)
       .replace("@DEF@", "%x" % LUM_DEFAULT)).splitlines(), CODE_LUMLOAD)

    # ---- CODE_LABEL: full "SATURATION" / "LUMINANCE" heading --------------
    label_code = asm(("""
    ADD -0x10,SP
    MOV d1,(8,SP)
    MOV (0x@AXIS@),d0
    CMP 0,d0
    BNE label_lum
    MOV 0x@TABSAT@,a0
    MOV @NSAT@,d0
    BRA label_setup
label_lum:
    MOV 0x@TABLUM@,a0
    MOV @NLUM@,d0
label_setup:
    MOV a0,(0,SP)
    MOV d0,(4,SP)
label_loop:
    MOV (4,SP),d0
    CMP 0,d0
    BEQ label_done
    MOV (0,SP),a0
    MOVHU (0,a0),d0
    MOVHU (2,a0),d1
    MOVHU (4,a0),d2
    MOVHU (6,a0),d3
    ADD 8,a0
    MOV a0,(0,SP)
    MOV d2,a1
    ADD -92,SP
    MOV d3,(4,SP)
    MOV 0x38,d3
    MOV d3,(8,SP)
    MOV 2,d3
    MOV d3,(12,SP)
    MOV a2,a0
    CALL 0x60cfb2a3,[d2,d3,a2,a3],92
    ADD 92,SP
    MOV (4,SP),d0
    ADD -1,d0
    MOV d0,(4,SP)
    JMP label_loop
label_done:
    MOV (8,SP),d1
    ADD 0x10,SP
    RET [d2,d3,a2,a3],0x10
    """.replace("@AXIS@", "%x" % AXIS)
       .replace("@TABSAT@", "%x" % LABEL_SAT_TAB)
       .replace("@TABLUM@", "%x" % LABEL_LUM_TAB)
       .replace("@NSAT@", "%d" % len(LABEL_SAT_RECTS))
       .replace("@NLUM@", "%d" % len(LABEL_LUM_RECTS))).splitlines(), CODE_LABEL)

    # ---- write all code/data into blob B ----------------------------------
    blobs = [
        ("CODE_OSD", CODE_OSD, osd_code),
        ("CODE_BG", CODE_BG, bg_code),
        ("CODE_BARS", CODE_BARS, bars_code),
        ("CODE_DIGIT", CODE_DIGIT, digit_code),
        ("CODE_KEY", CODE_KEY, key_code),
        ("CODE_INIT", CODE_INIT, init_code),
        ("CODE_CAPTURE", CODE_CAPTURE, cap_code),
        ("CODE_POST", CODE_POST, post_code),
        ("CODE_DEFER", DEFER_CODE, defer_code),
        ("CODE_XLAT", XLAT_CODE, xlat_code),
        ("CODE_PAL", CODE_PAL, pal_code),
        ("CODE_LUMLOAD", CODE_LUMLOAD, lumload_code),
        ("CODE_LABEL", CODE_LABEL, label_code),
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
    pal_bytes = b"".join(struct.pack("<I", w) for w in VSC_PAL_WORDS)
    check(set(gui[g(VSC_PAL):g(VSC_PAL) + len(pal_bytes)]) == {0xFF},
          "VSC palette table area is not free")
    gui[g(VSC_PAL):g(VSC_PAL) + len(pal_bytes)] = pal_bytes
    lum_lut_bytes = b"".join(struct.pack("<h", v) for v in LUM_LUT_VALUES)
    lum_def_bytes = b"".join(struct.pack("<h", v) for v in LUM_DEFAULT_VALUES)
    check(set(gui[g(AXIS):g(AXIS) + 0x10]) == {0xFF},
          "luminance state area is not free")
    m[CODE_LUM - BASE:CODE_LUM - BASE + len(lum_code)] = lum_code
    m[LUM_LUT - BASE:LUM_LUT - BASE + len(lum_lut_bytes)] = lum_lut_bytes
    m[LUM_DEFAULT - BASE:LUM_DEFAULT - BASE + len(lum_def_bytes)] = lum_def_bytes
    print("  native %-12s %#x (%d B)" % ("CODE_LUM", CODE_LUM, len(lum_code)))
    check(set(gui[g(LABEL_SAT_TAB):g(LABEL_SAT_TAB) + len(LABEL_SAT_BYTES)]) == {0xFF},
          "saturation label table area is not free")
    gui[g(LABEL_SAT_TAB):g(LABEL_SAT_TAB) + len(LABEL_SAT_BYTES)] = LABEL_SAT_BYTES
    check(set(gui[g(LABEL_LUM_TAB):g(LABEL_LUM_TAB) + len(LABEL_LUM_BYTES)]) == {0xFF},
          "luminance label table area is not free")
    gui[g(LABEL_LUM_TAB):g(LABEL_LUM_TAB) + len(LABEL_LUM_BYTES)] = LABEL_LUM_BYTES
    print("  native %-12s %#x (%d B sat, %d B lum)"
          % ("LABELS", LABEL_SAT_TAB, len(LABEL_SAT_BYTES), len(LABEL_LUM_BYTES)))

    # ---- hook stock sites -------------------------------------------------
    for name, site, stock, target in (
        ("OSD_COPY", OSD_HOOK, OSD_STOCK, CODE_OSD),
        ("KEY", KEY_HOOK, KEY_STOCK, CODE_KEY),
        ("FLUSH", FLUSH_SITE, FLUSH_STOCK, CODE_CAPTURE),
        ("POST", 0x60CE5A37, bytes.fromhex("fab48c01fc"), CODE_POST),
        ("DEFER", 0x60CE5A78, bytes.fromhex("fca4e0bee861"), DEFER_CODE),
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
    for a, v in ((FLAG, 0), (SEL, 0), (SKIP_OK, 0), (PAL_ARM, 0), (DRAW_ARM, 0),
                  (ACTION, 0), (CLEAR_PENDING, 0), (BG_VINFO, 0), (S1_GUARD, 0),
                  (OSD_MGR, 0), (NVINFO, 0), (NDEST, 0), (CLEAR_LAYER, 0),
                  (AXIS, 0)):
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
    check(len(blocks) > 1, "second block missing")
    new_res = patch_lang(blocks[1]["plain"])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        plain = new_main if i == 0 else (new_res if i == 1 else b["plain"])
        out += olyfw.build_block(bytes(head), plain, bytes(tail))
    check(len(out) == len(fw), "size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
