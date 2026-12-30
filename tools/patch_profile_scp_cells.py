#!/usr/bin/env python3
"""
patch_profile_scp_cells.py - Color Profile cells in the Super Control Panel
(E-M1 Mark III 1.6).

  python3 tools/patch_profile_scp_cells.py IN.BIN OUT.BIN [--version 0x1600]

IN.BIN must be the official E-M1 Mark III 1.6 firmware (sha256 checked).

Final cell set (owner decision): Sharpness, Saturation, Gradation.
--------------------------------------------------------------------
  slot 18  0x387  Sharpness
  slot 20  0x7a   Saturation   (stock SCP saturation setting)
  slot 22  0x69   Gradation
The 0x386 profile selector, 0x3c7 mono selector and the 0x38a/0x3cb
contrast cells are deliberately not bound: the PM picker covers profile
selection and Gradation covers contrast.

How the SCP draws a cell (measured)
----------------------------------
The SCP template 0x611d5c30 is 42 rows x 22 B
`{u16 setting_id, u16 neighbour[9], u16 position_id}`, copied into the SCP
object at +0x58.  The per-PM fill 0x60e07844 rewrites rows 18..23 from six
{u32 PM, u16 setting, u16 pad} tables (0x611d6500/6578/65f0/6668/6800/6830).

Focused cell top-bar title (X):
  0x60e1a4cf builds a 16-byte view record at object+0x818, switching on the
  *slot index* at object+0x810 through the 30-entry jump table 0x611f366c.
  The default handler 0x60e1a861 looks the slot up in the 8-byte-record table
  0x611f11e4 `{u32 slot, u32 language SID}` (15 records) and 0x60e08ec6 writes
  the SID to record+0.  Measured: slot 18 -> SID 0x100 "Sharpness",
  slot 19 -> 0x5b "Contrast", stock slot 20 has no record (blank).
  This corrects 4bx: the table is keyed by SLOT INDEX, not by setting id
  (patching 0x611f1238 0x100 -> 0x5ae changed the top bar from "Sharpness"
  to "Off" while the cell id stayed 0x387, X).
  The 0x386/0x69 blank titles are therefore slot-20/slot-22 cases that write
  zero, not a missing per-setting record.

Cell surface (icon/value) is also slot-driven (4bx, ART_GRADATION_CELL2):
  slot 22's placeholder case renders a dash.  Our slot-22 stub sets the view
  slot +0x810 to 20 before returning, so the renderer draws the stock tone
  surface (three-circle icon, "+-0") instead of the dash (X).

What this tool changes (all byte-checked)
----------------------------------------
1. Tone-table entries for PM 0x36 (Color Profile 1):
     slot 18 -> 0x387, slot 20 -> 0x7a, slot 22 -> 0x69
   The idx-22 table 0x611d6800 is full (4 entries), so it is copied to
   0x612e4a00 with a fifth entry; reference 0x60e07be2 is repointed and the
   loop bound 0x60e07bf5 goes 4 -> 5.
2. Direct-function list 0x61240310 is copied to 0x612e0100 with one record
   `{0x69,0x1b,0x69,0x42,0x17,0}` (Gradation editor) and the group-0x12 entry
   is repointed, count 227 -> 228.  Exactly one SCP cell opens the Color
   Profile settings page: the copied Saturation 0x7a record is rewritten to
   the lifted-editor entry `{0x7a,0x1b,0x13b2,0x93,0,0}` when the 0x13b2 entry
   record is in the list (as it is in the combined build, where
   patch_profile_entry creates it).  A standalone SCP build has no 0x13b2
   record and keeps the stock Saturation page.  The earlier camera reboot on
   OK was build 0x1761, before the editor hardening (UP/close repair, shadow
   request staging, 12-row model, buffer handling); this build still needs a
   fresh camera test of that path.  The stock list is left untouched.
3. Title map 0x611f11e4 (15 records) is relocated to 0x612e4d00 with
   `{0x36,0x248}` prepended (the slot-22 stub looks up PM 54) and
   `{0x14,0xe3}` appended (slot 20 -> "Saturation"); count 15 -> 17 at
   0x60e1a863 and the map reference at 0x60e1a867 repointed.
4. Slot 20's non-special branch 0x60e1a67e jumps to the default title handler;
   jump table 0x611f366c[22] points at the slot-22 stub 0x612e4e00, which for
   PM 54 sets the Gradation title and the slot-20 surface, else runs the
   original case 0x60e1a790.

Blob B is recompressed, must decode back to the edit, and every block
checksum is rebuilt with olyfw.build_block.  The tool refuses a second run.

Composition: `patch_main(main)` is importable.  The combined build's
verify_scp in patch_color_profile_full.py still lists the old bindings and
does not know the 0x7a rewrite; that file needs the matching update.

Not camera-tested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import modcore  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF, BLOB_END = 0x60C6C000, 0xC4AFE0, 0x612F1000

# slot -> (table, entry count); entries are {u32 pm, u16 setting, u16 pad}
GRAD_OLD, GRAD_NEW, GRAD_N = 0x611D6800, 0x612E4A00, 4
SLOTS = {18: (0x611D6500, 9), 19: (0x611D6578, 9), 20: (0x611D65F0, 9),
         21: (0x611D6668, 45), 22: (GRAD_NEW, GRAD_N + 1)}
# Slot 20's stock table has only 2 free entries; relocate it to fit 3 PMs.
SLOT20_OLD, SLOT20_OLD_N = 0x611D65F0, 9
SLOT20_NEW, SLOT20_NEW_N = 0x612E4E40, 10
SLOT20_PTR_SITE, SLOT20_BOUND_SITE = 0x60E07B74, 0x60E07B85
# SCP tone-cell active gate: for slots 18/20/22 return "enabled" for PM 0x36..0x38.
ACTIVE_SITE = 0x60E07F06
ACTIVE_ORIG_LEN = 0x24
ACTIVE_STUB = 0x612E4EC0
# (slot, picture mode GUI, setting bound to that slot) - final owner set
# slot 18 (Sharpness cell) -> Color Profile 1/2/3 selector (0x386)
# slot 19 (Contrast cell)  -> Color Profile Editor entrance (0x7A -> 0x13B2)
BINDINGS = tuple((slot, pm, sid)
                  for pm in (0x36, 0x37, 0x38)
                  for slot, sid in ((18, 0x387), (20, 0x7A), (22, 0x69)))
GRAD_STOCK = ((7, 0x12A, 0), (3, 0x80, 0), (0x11, 0x372, 0), (0xC, 0x1CC, 0))
GRAD_REF, GRAD_REF_STOCK = 0x60E07BE2, bytes.fromhex("fcd00068 1d61")   # ADD 0x611d6800,a0
GRAD_REF_NEW = bytes.fromhex("fcd0004a 2e61")                          # ADD 0x612e4a00,a0
GRAD_BOUND, GRAD_BOUND_STOCK = 0x60E07BF5, bytes.fromhex("aa04")        # CMP 4,d2
GRAD_BOUND_NEW = bytes.fromhex("aa05")                                  # CMP 5,d2

GROUP_ENTRY = 0x61243ED8 + 12 * 6        # {u32 kind 0x12, u32 list, u16 count}
DF_LIST, DF_N, DF_ENT = 0x61240310, 227, 24
DF_NEW = 0x612E0100                     # free blob-B tail
DF_ADD = ((0x69, 0x17),)              # {record setting id: route}
DF_STOCK = {0x387: (0x387, 0x1B, 0x387, 0x42, 0x14, 0),
            0x7A: (0x7A, 0x1B, 0x7A, 0x42, 0x16, 0)}
DF_SAT = 0x7A
# The Saturation -> lifted-editor handoff (owner redirect: one SCP cell opens the
# Color Profile settings page).  The 0x13b2 record is created by
# patch_profile_entry for INFO; when it is in the list, the copied Saturation
# record is rewritten to point at it.  0x13b2 is a PEN-F Color Profile id and
# class 0x93 is its page class.  The earlier camera reboot (build 0x1761) was
# measured before the editor hardening (UP/close repair, shadow request staging,
# 12-row model, buffer handling); a fresh camera test is still required.
# patch_color_profile_full.verify_scp uses this id to decide whether to expect
# the handoff: non-None means the copied 0x7a record must be the editor record.
DF_EDITOR = 0x13B2
DF_EDITOR_STOCK = (0x13B2, 0x1B, 0x13B2, 0x93, 0, 0)

# Focused-cell title map: 8-byte records {u32 slot index, u32 language SID}.
TITLE_MAP, TITLE_N, TITLE_NEW = 0x611F11E4, 15, 0x612E4D00
TITLE_STOCK = bytes.fromhex(
    "01000000f401000003000000710c000004000000860c000005000000ff0b0000"
    "0b000000a90000000c000000330000000d000000310000000e000000600c0000"
    "0f000000620c000010000000330200001200000000010000130000005b000000"
    "1b0000003f06000018000000820000001900000058000000")
TITLE_FIRST = ((0x36, 0x248),)          # key used by the slot-22 stub (count 1)
TITLE_ADD = ((0x14, 0xE3),)             # slot 20 -> "Saturation"
TITLE_COUNT_SITE, TITLE_COUNT_STOCK = 0x60E1A863, bytes.fromhex("9f0f")
TITLE_COUNT_NEW = bytes.fromhex("9f11")  # MOV 17,a3
TITLE_REF_SITE, TITLE_REF_STOCK = 0x60E1A867, bytes.fromhex("fccce411 1f61")
TITLE_REF_NEW = bytes.fromhex("fccc") + struct.pack("<I", TITLE_NEW)
SLOT20_ELSE, SLOT20_ELSE_STOCK = 0x60E1A67E, bytes.fromhex("ccb201")  # JMP 0x60e1a830
SLOT20_ELSE_NEW = bytes.fromhex("cce301")                            # JMP 0x60e1a861
SLOT22_JT = 0x611F366C + 4 * 22
SLOT22_JT_STOCK, SLOT22_JT_NEW = 0x60E1A790, 0x612E4E00

# Slot-22 stub (assembled with mn10300-elf-as):
#   mov 111,d0; mov sp,a0; add 28,a0; call 0x60d00909,[d2,d3,a2],0x1c
#   mov (28,sp),d0; cmp 0x36,d0; bne orig
#   mov 0x612e4d00,d0; mov d0,(8,sp); mov 0x36,d0; mov d0,(28,sp)
#   mov 1,a3; mov (20,sp),a0; add 0x810,a0; mov 0x14,d0; movhu d0,(a0)
#   jmp lookup
# orig: jmp 0x60e1a790
# lookup: jmp 0x60e1a86f
# SCP tone-cell active gate: 0x60e07f06 calls 0x60e08e10 for slots 18..23;
# a non-zero answer disables the cells and bounces focus to slot 17.
STUB22, STUB22_AT = bytes.fromhex(
    "806f3c201cdd04bba1ffe01c581ca036c91cfccc004d2e6142088036421c9f01"
    "5c14fad010088016f070ca07dc6459b3ffdc3e5ab3ff"), 0x612E4E00

_TITLE_NEW_RECS = TITLE_FIRST + tuple(struct.unpack_from("<2I", TITLE_STOCK, 8 * k)
                                     for k in range(TITLE_N)) + TITLE_ADD
TITLE_COUNT_NEW_TOTAL = len(_TITLE_NEW_RECS)   # 17


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_main(main):
    """Apply the SCP-cell edits to one main block (stock or a composed build)."""
    m = bytearray(main)
    check(bytes(m[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")

    def g(a):
        return a - BLOB_B

    # 1. tone-table entries (slot 20 and idx 22 are relocated)
    check(struct.unpack_from("<I", gui, g(SLOT20_PTR_SITE))[0] == SLOT20_OLD,
          "slot-20 table reference differs from stock")
    check(bytes(gui[g(SLOT20_BOUND_SITE):g(SLOT20_BOUND_SITE) + 2]) == bytes((0xAA, SLOT20_OLD_N)),
          "slot-20 loop bound differs from stock")
    check(set(gui[g(SLOT20_NEW):g(SLOT20_NEW) + 8 * SLOT20_NEW_N]) == {0xFF},
          "slot-20 relocation area %#x is not free" % SLOT20_NEW)
    slot20_rows = gui[g(SLOT20_OLD):g(SLOT20_OLD) + 8 * SLOT20_OLD_N]
    gui[g(SLOT20_NEW):g(SLOT20_NEW) + 8 * SLOT20_NEW_N] = b"\x00" * (8 * SLOT20_NEW_N)
    gui[g(SLOT20_NEW):g(SLOT20_NEW) + len(slot20_rows)] = slot20_rows
    struct.pack_into("<I", gui, g(SLOT20_PTR_SITE), SLOT20_NEW)
    gui[g(SLOT20_BOUND_SITE):g(SLOT20_BOUND_SITE) + 2] = bytes((0xAA, SLOT20_NEW_N))
    SLOTS[20] = (SLOT20_NEW, SLOT20_NEW_N)
    for slot, (tab, n) in SLOTS.items():
        if slot == 22:
            continue
        keys = [struct.unpack_from("<I", gui, g(tab) + 8 * k)[0] for k in range(n)]
        for pm in sorted({b[1] for b in BINDINGS if b[0] == slot}):
            check(pm not in keys, "slot %d already has a %#x entry" % (slot, pm))
    for slot, pm, sid in BINDINGS:
        if slot == 22:
            continue
        tab, n = SLOTS[slot]
        k = next((i for i in range(n)
                  if gui[g(tab) + 8 * i:g(tab) + 8 * i + 8] == b"\0" * 8), None)
        check(k is not None, "slot %d has no free entry" % slot)
        gui[g(tab) + 8 * k:g(tab) + 8 * k + 8] = struct.pack("<IHH", pm, sid, 0)

    grad_extra = tuple((b[1], b[2], 0) for b in BINDINGS if b[0] == 22)
    check(len(grad_extra) >= 1, "a slot-22 binding is required")
    if grad_extra:
        rows = tuple(struct.unpack_from("<IHH", gui, g(GRAD_OLD) + 8 * k) for k in range(GRAD_N))
        check(rows == GRAD_STOCK, "idx-22 table differs from stock: %r" % (rows,))
        check(bytes(gui[g(GRAD_REF):g(GRAD_REF) + 6]) == GRAD_REF_STOCK,
              "idx-22 table reference differs from stock")
        check(bytes(gui[g(GRAD_BOUND):g(GRAD_BOUND) + 2]) == GRAD_BOUND_STOCK,
              "idx-22 loop bound differs from stock")
        size = 8 * (GRAD_N + len(grad_extra))
        check(set(gui[g(GRAD_NEW):g(GRAD_NEW) + size]) == {0xFF},
              "gradation table area %#x is not free" % GRAD_NEW)
        for k, r in enumerate(rows + grad_extra):
            struct.pack_into("<IHH", gui, g(GRAD_NEW) + 8 * k, *r)
        gui[g(GRAD_REF):g(GRAD_REF) + 6] = GRAD_REF_NEW
        gui[g(GRAD_BOUND):g(GRAD_BOUND) + 2] = bytes((0xAA, GRAD_N + len(grad_extra)))

    # 2. direct-function list, the Saturation editor record and the group entry
    kind, ptr, count = struct.unpack_from("<IIH", gui, g(GROUP_ENTRY))
    check((kind, ptr, count) == (0x12, DF_LIST, DF_N),
          "direct-function group entry differs from stock")
    recs = [struct.unpack_from("<6I", gui, g(DF_LIST) + DF_ENT * k) for k in range(DF_N)]
    ids = {r[0] for r in recs}
    check(len(ids) == DF_N, "direct-function ids are not unique")
    for sid, rec in DF_STOCK.items():
        check(rec in recs, "stock direct-function record for %#x differs" % sid)
    size = DF_ENT * (DF_N + len(DF_ADD))
    check(set(gui[g(DF_NEW):g(DF_NEW) + size]) == {0xFF},
          "direct-function relocation area %#x is not free" % DF_NEW)
    copied = bytearray(gui[g(DF_LIST):g(DF_LIST) + DF_ENT * DF_N])
    gui[g(DF_NEW):g(DF_NEW) + DF_ENT * DF_N] = copied
    # One SCP cell opens the Color Profile settings page: the Saturation cell's
    # copied record points at the lifted editor entry (0x13b2, class 0x93) when
    # that entry record is present.  Without it (standalone SCP build) the stock
    # Saturation page stays.  The earlier reboot was build 0x1761, before the
    # editor hardening; a camera test of this build is still required.
    new_recs = [struct.unpack_from("<6I", gui, g(DF_NEW) + DF_ENT * k)
                for k in range(DF_N)]
    sat = next((k for k, r in enumerate(new_recs) if r[0] == DF_SAT), None)
    check(sat is not None, "Saturation record missing from the direct-function list")
    check(new_recs[sat] == DF_STOCK[DF_SAT], "Saturation record differs from stock")
    editor = next((r for r in new_recs if r[0] == DF_EDITOR), None)
    if editor is not None:
        check(editor == DF_EDITOR_STOCK, "editor entry record differs from the expected one")
        struct.pack_into("<6I", gui, g(DF_NEW) + DF_ENT * sat,
                         DF_SAT, 0x1B, DF_EDITOR, 0x93, 0, 0)
        print("  SCP cells: Saturation 0x7a -> editor 0x%x (0x93)" % DF_EDITOR)
    else:
        print("  SCP cells: no 0x%x editor entry in this build; "
              "Saturation keeps its stock route" % DF_EDITOR)
    appended = 0
    for sid, route in DF_ADD:
        o = g(DF_NEW)
        found = None
        for k in range(DF_N + appended):
            r = struct.unpack_from("<6I", gui, o + DF_ENT * k)
            if r[0] == sid:
                found = (k, r)
                break
        if found is not None:
            k, r = found
            if r[4] != route:
                rr = list(r); rr[4] = route
                struct.pack_into("<6I", gui, o + DF_ENT * k, *rr)
            print("  SCP cells: setting %#x keeps/gets route %#x at DF %d" % (sid, route, k))
        else:
            oo = o + DF_ENT * (DF_N + appended)
            gui[oo:oo + DF_ENT] = struct.pack("<6I", sid, 0x1B, sid, 0x42, route, 0)
            appended += 1
            print("  SCP cells: appended DF %#x route %#x" % (sid, route))
    struct.pack_into("<IH", gui, g(GROUP_ENTRY) + 4, DF_NEW, DF_N + appended)

    # 3. focused-cell title map (relocated, slot keyed)
    check(bytes(gui[g(TITLE_MAP):g(TITLE_MAP) + 8 * TITLE_N]) == TITLE_STOCK,
          "title map differs from stock")
    check(bytes(gui[g(TITLE_COUNT_SITE):g(TITLE_COUNT_SITE) + 2]) == TITLE_COUNT_STOCK,
          "title map count site differs from stock")
    check(bytes(gui[g(TITLE_REF_SITE):g(TITLE_REF_SITE) + 6]) == TITLE_REF_STOCK,
          "title map reference differs from stock")
    check(bytes(gui[g(SLOT20_ELSE):g(SLOT20_ELSE) + 3]) == SLOT20_ELSE_STOCK,
          "slot-20 title branch differs from stock")
    check(struct.unpack_from("<I", gui, g(SLOT22_JT))[0] == SLOT22_JT_STOCK,
          "slot-22 jump-table entry differs from stock")
    check(set(gui[g(TITLE_NEW):g(TITLE_NEW) + 8 * TITLE_COUNT_NEW_TOTAL]) == {0xFF},
          "title map area %#x is not free" % TITLE_NEW)
    check(set(gui[g(STUB22_AT):g(STUB22_AT) + len(STUB22)]) == {0xFF},
          "slot-22 stub area %#x is not free" % STUB22_AT)
    check(struct.pack("<I", TITLE_NEW) in STUB22, "stub does not name the title map")
    check(TITLE_COUNT_NEW == bytes((0x9F, TITLE_COUNT_NEW_TOTAL)),
          "title count instruction does not match the relocated record count")
    check(struct.unpack("<H", SLOT20_ELSE_NEW[1:])[0] == 0x60E1A861 - SLOT20_ELSE,
          "slot-20 branch operand differs from the default handler")
    for k, r in enumerate(_TITLE_NEW_RECS):
        struct.pack_into("<2I", gui, g(TITLE_NEW) + 8 * k, *r)
    gui[g(TITLE_COUNT_SITE):g(TITLE_COUNT_SITE) + 2] = TITLE_COUNT_NEW
    gui[g(TITLE_REF_SITE):g(TITLE_REF_SITE) + 6] = TITLE_REF_NEW
    gui[g(SLOT20_ELSE):g(SLOT20_ELSE) + 3] = SLOT20_ELSE_NEW
    struct.pack_into("<I", gui, g(SLOT22_JT), SLOT22_JT_NEW)
    gui[g(STUB22_AT):g(STUB22_AT) + len(STUB22)] = STUB22

    # 5. active/highlight gate for the three Color Profile Picture Modes.
    #    For PM 0x36..0x38 jump straight to 0x60e07ee3's enabled return
    #    (0x60e07f2a, d2=1).  Other PMs replay the original body inline.
    from patch_color_profile_editor import asm
    check(bytes(gui[g(ACTIVE_SITE):g(ACTIVE_SITE) + 5]) == bytes.fromhex("f80440adc9"),
          "SCP active-gate site differs from stock")
    active_code = asm([
        "ADD -24,SP",
        "MOV a0,(20,SP)",
        "MOV 0x6f,d0",
        "CALL 0x602cb8f4,[d2,d3,a2,a3],20",
        "MOV (20,SP),a0",
        "ADD 24,SP",
        "ADD -0x36,d0",
        "CMP 2,d0",
        "BLS cp_active",
        "MOV (64,a0),d1",
        "CMP d3,d1",
        "BNE skip40",
        "CLR d2",
    "skip40:",
        "MOV (72,a0),d1",
        "CMP d3,d1",
        "BNE skip48",
        "CLR d2",
    "skip48:",
        "MOV (76,a0),d1",
        "CMP d3,d1",
        "BNE skip4c",
        "CLR d2",
    "skip4c:",
        "CALL 0x60e08e10,[d2,a2],20",
        "CMP 0,d0",
        "BEQ cp_active",
        "CLR d2",
    "cp_active:",
        "JMP 0x60e07f2a",
    ], ACTIVE_STUB)
    check(set(gui[g(ACTIVE_STUB):g(ACTIVE_STUB) + len(active_code)]) == {0xFF},
          "SCP active-gate stub area %#x is not free" % ACTIVE_STUB)
    gui[g(ACTIVE_STUB):g(ACTIVE_STUB) + len(active_code)] = active_code
    gui[g(ACTIVE_SITE):g(ACTIVE_SITE) + 5] = asm(["JMP 0x%x" % ACTIVE_STUB], ACTIVE_SITE)
    print("  SCP tone-cell active gate %#x -> %#x (stub %d B, PM 0x36..0x38 -> 0x60e07f2a)"
          % (ACTIVE_SITE, ACTIVE_STUB, len(active_code)))

    cg = olycompress.pack(bytes(gui))
    check(len(cg) <= (BLOB_END - BASE) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < csz:
        m[BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(cg))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(bytes(m), BLOB_B_OFF) == bytes(gui),
          "recompressed blob does not decode to the edit")
    print("  SCP cells: %d bindings in slots %s; title map %#x (%d records)"
          % (len(BINDINGS), "/".join(str(s) for s in sorted(b[0] for b in BINDINGS)),
             TITLE_NEW, TITLE_COUNT_NEW_TOTAL))
    print("  blob B %#x -> %#x" % (csz, len(cg)))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch_main(blocks[0]["plain"])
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
    print("wrote %s  sha256 %s  version %#06x"
          % (dst, hashlib.sha256(out).hexdigest(),
             struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
