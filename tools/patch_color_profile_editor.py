#!/usr/bin/env python3
"""
patch_color_profile_editor.py - Color Profile editor on the E-M1 Mark III 1.6.

  python3 tools/patch_color_profile_editor.py IN.BIN OUT.BIN --stage rows|tri
                                                 [--version 0x1600]

Two independent stages:

--stage rows (lab-verified 2026-12-20)
    Give the E-M1 III's hidden viewer (Direct_Mode_Base_Viewer, factory
    0x60e46cd5) the full 13-row Color Profile editor.  The viewer's child
    table entry 0x61220d3c for profile 0x60f becomes
    {0x60f, 13, 0x6164e000} with a new descriptor {class 0, param}:
    row 0 -> 0x386 (preset selector), rows 1-12 -> 0x38d..0x398 (active
    colour values).  Lab: the pending dispatcher (0x1b, record 0x61240310)
    returns and the viewer has +120 = 13, 13 children, child 0 bound to
    0x386.

--stage tri (work in progress)
    Lift the PEN-F editor module into the E-M1 III: copy the module span
    (0x60cafe22..0x60cb3100), the row family (0x60c7e000..0x60c86000), the
    event dispatcher 0x60c73065 (vtable slot 0) and its 16-entry hash table
    0x60f3b9a0, plus every data table they read, to blob B's free tail
    (0x612d4800), relocate internal absolute references, rewrite external
    calls through EXTERN, and give every still-unmapped external call a trap
    stub with the caller's own return frame (CLR d0; RET [mask],size).
    Vtable slot 0 is a small filter that forwards only PEN-F events
    (0x9004..0x9017, 0xf801/02) to the lifted dispatcher and returns 0 for
    the E-M1 host's own events (e.g. 0xf805 on open).  The main/sub dial
    events (0x9032/0x9031, d1 = -detents) are taken by a wrapper instead
    that calls the record's sector-/sector+ row callbacks (h4/h5), so the
    row index +122 moves from real dial input; clockwise = next row.
    The viewer factory 0x60e46cd5 is hooked to a gate that forwards only
    the record with w0 == 0x60f to the lifted factory and replays the stock
    prologue for every other pending-0x1b user.
    The PEN-F settings facade getter 0x607355e9 returns a facade object of
    ours whose +8 get and +0 set slots map the item id through the bridge
    table and call the E-M1 III settings engine (0x602ca6a5 / 0x602ca855).
    The selected profile is the current Picture Mode: the gate reads setting
    0x6f through the stock core getter 0x602cb8f4 (54/55/56 = Color Profile
    1/2/3, docs 4ag), falls back to 0x386 when it already reads 1..3, else
    profile 1, and gets the group base 0x399 + 12*(n-1).  The 12 rows keep
    their PEN-F ids 0x3a3..0x3ae, but the gate rewrites the 0x13b2 pair-list ids
    and the 12 row-action table ids (entries 128..139) to base..base+11 at
    editor entry, so a row edit reads/writes the selected profile's channel.
    The two setter slots (+0 and +0x4c) then copy the edited group into the
    active mirror the image path reads: active[i] = preset[base-0x399+i] for
    i = 0..11, directly through the property table 0xa26a3dc8 (call-free, the
    patch_color_profile_defaults.py style) - no stock code syncs 0xf6fa into
    0xf6ea.  The preset group is that 0xf6fa array (0x399+i is property
    0xf6fa[i], lab-verified), so the copy is a straight 12-entry run.
    The 0x13b2 profile entry is rewritten from 13 rows to 12: row 0 (the
    0x447 profile selector) is dropped, so the 12 rows are the 12 colour
    sectors and the editor's +0x7a cursor (0..11) indexes them directly.
    The boot-built block-1 table 0x61619ab0+0x3e0 is embedded from a live
    PEN-F capture (the file holds glyph filler); 0x6161ac00's two fields the
    lifted code reads are mapped to scratch with their live pointers.

Not camera-tested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mn103"))
import olyfw  # noqa: E402
import modcore  # noqa: E402
import mn103  # noqa: E402

BASE = 0x60021020
TABLE_ENTRY = 0x61220D3C
OLD_DESC = 0x61220B4C
NEW_DESC = 0x6164E000
PARAMS = [0x386] + list(range(0x38D, 0x399))

SRC_CODE = 0x60CAFE22
# 0x60C73065 is the editor's event dispatcher (vtable slot 0); 0x60C7364D is its
# small 0x217 clear helper, and 0x60C73692 a facade helper on a dead table entry.
# 0x60C7366A between them stays external (EXTERN maps it to the E-M1 twin: the
# PEN-F copy reads the unshifted base-object fields).  The dispatcher indexes the
# 16-entry circular event table 0x60F3B9A0 by (event-0x9003)&15, so the table and
# its end sentinel 0x60F3BA20 are lifted alongside.
DISPATCH = (0x60C73065, 0x60C735B8 - 0x60C73065)
DISPATCH_TAIL = ((0x60C7364D, 0x14), (0x60C73692, 0x29))
EVENT_TABLE = (0x60F3B9A0, 0x84)
POOL_RESERVE = 0x200
CODE_REGIONS = ((0x60CAFE22, 0x60CB3100 - 0x60CAFE22),
                (0x60C72F90, 0x50),
                DISPATCH,
                *DISPATCH_TAIL,
                (0x60C7E000, 0x8000))
# 0x60f489c0 is the row-action table: the row ctor scans 0xa4 (164) 8-byte entries
# {u16 id, u16 pad, u32 callback} (file bytes equal a live PEN-F session's), so the
# whole 0xa4*8 = 0x520 is lifted; its callbacks are code seeds (ROW_ACTIONS).
ROW_ACTION_TABLE = (0x60F489C0, 0xA4 * 8)
SRC_DATA = ((0x60F6CCD0, 0x2118), (0x61619AB0, 0x3E0), (0x6161AC00, 0x168),
            (0x60F3B8F8, 0x58), EVENT_TABLE, (0x60F49C00, 0x50), ROW_ACTION_TABLE)
# 0x61619AB0+0x3E0 is boot-built on the PEN-F (the file holds glyph filler): a
# layout/geometry table plus the row-callback vector (+0x32C), the class-0x58
# child methods (+0x34C) and the setting-id groups (+0x360/+0x390/+0x3C0).
# Captured from a live PEN-F 3.1 session in OM-Emu (E122, boot, wait:2500,
# dump).  The file filler made the lifted row code read garbage ids/layout.
BLOCK1_CAPT_A = bytes.fromhex(
    "e2ffffff0100000000fdffffe5ffffff0200000056fdffffe9ffffff03000000"
    "abfdffffecffffff0400000000feffffefffffff0500000056fefffff3ffffff"
    "06000000abfefffff6ffffff0700000000fffffff9ffffff0800000056ffffff"
    "fdffffff09000000abffffff000000000a00000000000000030000000b000000"
    "55000000070000000c000000aa0000000a0000000d000000000100000d000000"
    "0e00000055010000110000000f000000aa010000140000001000000000020000"
    "1700000011000000550200001b00000012000000aa0200001e00000013000000"
    "00030000e2ffffff0100000000fdffffe7ffffff0200000080fdffffecffffff"
    "0300000000feffffecffffff0400000000fefffff1ffffff0500000080feffff"
    "f6ffffff0600000000fffffff6ffffff0700000000fffffffbffffff08000000"
    "80ffffff000000000900000000000000000000000a0000000000000005000000"
    "0b000000800000000a0000000c000000000100000a0000000d00000000010000"
    "0f0000000e00000080010000140000000f000000000200001400000010000000"
    "000200001900000011000000800200001900000012000000000300001e000000"
    "1300000000030000e2ffffff0100000000fdffffecffffff0200000000feffff"
    "ecffffff0300000000feffffecffffff0400000000fefffff6ffffff05000000"
    "00fffffff6ffffff0600000000fffffff6ffffff0700000000ffffff00000000"
    "0800000000000000000000000900000000000000000000000a00000000000000"
    "0a0000000b000000000100000a0000000c000000000100000a0000000d000000"
    "00010000140000000e00000000020000140000000f0000000002000014000000"
    "10000000000200001e00000011000000000300001e0000001200000000030000"
    "1e00000013000000000300000000000000000000000000001f04000060010000"
    "2004000021040000620100002204000023040000240400002504000026040000"
    "2704000028040000290400002a040000670100002b0400002c0400002d040000"
    "2e0400002f040000300400003104000032040000330400003404000035040000"
    "360400005e0400005f0400004507c860ac07c8602508c8602a08c8602e08c860"
    "b108c8601109c86000000000b349c860cd4bc860f04cc8604f50c86000000000"
    "a3030000a4030000a5030000a6030000a7030000a8030000a9030000aa030000"
    "ab030000ac030000ad030000ae030000af030000b0030000b1030000b2030000"
    "b3030000b4030000b5030000b6030000b7030000b8030000b9030000ba030000"
    "bb030000bc030000bd030000be030000bf030000c0030000c1030000c2030000"
)
# The two fields of the second boot-built table (0x6161AC00) that the lifted code
# reads: live pointers 0x60CB05B4 and 0x60CB2BB6 into the lifted editor region.
BLOCK1_CAPT_B = {0x6161AD34: 0x60CB2BB6}
# 0x6161ad08+0x2c is another boot-built vector: 11 callbacks the editor copies
# into +48..+88 (docs/PENF_EDITOR_PORT.md 4u).  Live PEN-F 3.1 (E122, boot,
# wait:2500, dump) - the file holds 0x3f filler.  They are all inside the
# lifted editor module, so seeding them lifts them; the relocation pass maps
# the embedded words.
BLOCK1_CAPT_VEC = (0x60CB05B4, 0x60CB0813, 0x60CB0A62, 0x60CB0E8D, 0x60CB12CF,
                   0x60CB1524, 0x60CB1714, 0x60CB1AA2, 0x60CB1AF8, 0x60CB1F51,
                   0x60CB1F63)
BLOCK1_CAPT_VEC_AT = 0x6161AD08
BLOCK1_CAPT_VEC_SRC = 0x6161AC00
DEST = 0x612D4800
# Camera-build switches (docs 4bq): where the C3D post runs and whether the
# E-M1 executor init event 0xf805 is translated to PEN-F 0x900c.  "init" (the
# default) posts from this filter, i.e. the executor/GUI context; "osd" posts
# from inside the OSD draw and is kept only for isolation (camera freeze).
WHEEL_SITE = os.environ.get("CP_WHEEL_SITE", "init")
# CP_WHEEL_TEARDOWN=exit (default) sends C3D cmd 2 from the editor vtable
# slot-11 teardown; =immediate sends cmd 1 then cmd 2 back-to-back at entry
# (fallback so the OSD layer can never stay held); =0 sends no cmd 2.
WHEEL_TEARDOWN = os.environ.get("CP_WHEEL_TEARDOWN", "exit")
INIT_TRANSLATE = os.environ.get("CP_INIT_TRANSLATE", "1") != "0"
# Isolation switches for the camera freeze after INFO (docs 4cm updates):
# CP_SYNC=0 keeps the facade setters but turns the preset->active mirror copy
# into a return, so a row edit no longer writes the 12 active properties from
# inside the settings set.  CP_ROWS13=1 keeps the stock 13-row 0x13b2 model
# (row 0 = the 0x447 selector) and the original (9+r) rotation instead of the
# 12-row model with row 0 dropped.
SYNC_ON = os.environ.get("CP_SYNC", "1") != "0"
ROWS13 = os.environ.get("CP_ROWS13", "1") == "1"
# CP_GROUP=0 is an isolation switch: the gate keeps the stock bridge binding and
# the old sector rotation (A/B for the mode->profile rebind).  CP_REBIND=0 keeps
# the group helper call but leaves the bridge alone.
GROUP_ON = os.environ.get("CP_GROUP", "1") != "0"
# CP_REBIND selects how the 12 rows are pointed at the selected group:
#   rows   (default) rewrite the 0x13b2 pair list ids and the 12 row-action
#          table ids to the group (fully consistent: row id == facade id);
#   bridge rewrite the BRIDGE entries 0x3a3..0x3ae (kept for isolation - the
#          combined build closes the editor on any such remap);
#   0      no rebind (A/B).
REBIND = os.environ.get("CP_REBIND", "rows")
REBIND_ON = REBIND not in ("0", "off")
OAPI_BASE = 0x612E5000
# Addresses that are runtime-initialised on the PEN-F but happen to lie inside a
# bulk-lifted data region: the explicit ext[] mapping must win over relocate().
OVERRIDES = (0x61619DDC, 0x6161ACFC, 0x6161AD00, 0x6161AD04)
FACTORY = 0x60CAFECC
# The seven row callbacks the PEN-F boot writes into the runtime table 0x61619ddc
# (ROW_CALLBACKS) are reached only through that table, so they are seeds too.
ROW_CALLBACKS = (0x60C80745, 0x60C807AC, 0x60C80825, 0x60C8082A, 0x60C8082E,
                 0x60C808B1, 0x60C80911)
SEEDS = (0x60CAFECC, 0x60CAFEED, 0x60CAFFC9, 0x60CAFF12, 0x60CB01A6, 0x60CB03CF,
         0x60CB0626, 0x60CB0887, 0x60CB0AFD, 0x60CB0F28, 0x60CB137F, 0x60CB15D0,
         0x60CB1B61, 0x60CB1F55, 0x60CB1F67, 0x60C7364D, 0x60C73692,
         *ROW_CALLBACKS)

# PEN-F -> E-M1 III counterparts (docs/PENF_EDITOR_PORT.md 4g/4q/4z).
EXTERN = {
    0x60C72EBD: 0x60DDD10F,   # GUI base-object ctor
    0x60C72EED: 0x60DDD13F,   # base vtable stub
    0x60C72FA3: 0x60DDD210,   # class factory dispatch
    0x60C7306A: 0x60DDD2D6,   # GUI event dispatcher
    0x60C73065: 0x60DDD2D6,   # dispatcher (vtable slot 0 entry)
    0x60C7366A: 0x60DDDCE4,   # GUI state query
    # 0x60BB5033 (GUI caller singleton) is stubbed from its own PEN-F vtable
    # 0x60dc3a5c: the E-M1 twin 0x60ddc8fb returns an object whose slot 11 is
    # the integer 2, not a method, so the direct mapping called address 2.
    # 0x60D10726 (GUI debug log/printf) stays a trap: the 0x60ED17FA mapping was
    # not a function entry and its mismatched frame corrupted the stack.
    0x60D157F8: 0x60ED7F92,   # draw-offset getter
    # 0x60D14477 (chgBackGround) -> 0x60ED61DC is the same function by its
    # prologue, but it RETs [d2,d3,a2,a3],0x24 while every PEN-F call site
    # (e.g. 0x60cb19b6) pushes 0x20: the 4-byte excess walks the caller's
    # return frame off (lab: MENU ends at pc 0x8940).  Its result is unused
    # (the caller returns a3), so it gets a trap stub with the caller's frame.
    # 0x60D13765 (event post init) has NO verified E-M1 twin: 0x60CF85C2 is not
    # a function entry (it decodes into the middle of the HLS string table, D),
    # and the PEN-F call sites declare [d2],0x40 which the RETF there never
    # pops - 256 calls per session walked the caller's stack 0x40 bytes each.
    # It is left unmapped so the generic trap returns with the caller's own
    # [d2],0x40 frame; the event-post side effect is lost (documented gap).
    0x60950A46: 0x60AF4466,   # alloc
    0x60950A50: 0x60AF4470,   # alloc
    0x60950A5A: 0x60AF447A,   # free
    0x60950A64: 0x60AF4484,   # free
    0x60BCABB9: 0x60CF8BD2,   # event handler
    0x607355E9: 0x608A8852,   # settings facade singleton (ids not bridged yet)
    0x60BBA9E5: 0x60CE71E9,   # draw batch begin (docs/PENF_EDITOR_PORT.md 4u)
    0x60BBA9FD: 0x60CE7201,   # draw batch end
    0x60D13BE2: 0x602CA6A5,   # settings get
    0x60D13BBB: 0x602CA855,   # settings get+set
    0x607369EA: 0x60DDC8FB,   # OlyApiShooting -> GUI caller (placeholder)
    0x606F9214: 0x60DDC8FB,   # OlyApiModeCheck -> GUI caller (placeholder)
    0x60726F04: 0x60DDC8FB,   # OlyApiBackGroundCtrl -> GUI caller (placeholder)
    0x606F5D80: 0x60DDC8FB,   # OlyApiCameraCommon -> GUI caller (placeholder)
}

# Runtime property descriptor table (docs/ART_GRADATION_REGISTRY2.md, HS_PER_MODE.md):
# 4096 entries {u16 key, u16 count, u32 data}, entry (id >> 4) * 8.  The same table
# tools/patch_color_profile_defaults.py resolves directly (call-free, camera-safe).
PROP_TABLE = 0xA26A3DC8


def _simm32(v):
    """A 32-bit address as the signed immediate the MOV imm32 encoder range-checks."""
    return v - (1 << 32) if v >= (1 << 31) else v


# After a row value write the edited profile's 12 values are copied into the
# active mirror the image path reads: active[i] = group[i].  The 12 rows keep
# their PEN-F ids 0x3a3..0x3ae (the lifted row action table, labels and dial stay
# untouched), but the gate rebinds the BRIDGE entries 0x3a3..0x3ae to the group
# selected by the current mode: 0x399 + 12*(n-1) + i (n from 0x6f 54/55/56, else
# 0x386 1..3, else 1).  The preset group is the 0xf6fa array - 0x399+i is
# property 0xf6fa[i] (lab: set 0x399 -> 0xf6fa[0], set 0x3a3 -> 0xf6fa[10]) - so
# the gate stores the group base in BASE_WORD and the sync resolves 0xf6ea
# (active) and 0xf6fa (preset), then copies preset[base-0x399+i] to active[i].
# No stock code syncs 0xf6fa into 0xf6ea (docs/PENF_EDITOR_PORT.md 4cd); the
# still path reads only the mirror.
#
# CP_ROWS13=1 keeps the old 13-row model and its sector rotation for isolation
# builds: rows r bind preset[10+r] and active[(8+r) mod 12] = preset[10+r].
SYNC_ASM_13 = [
    # d0 (the setter's return value) is preserved; d1/d3/a0/a1/a3 are scratch in the
    # facade stubs (their MOVM frame restores d2/d3/a3), a2 is saved here.
    "MOVM [a2],(SP)",
    # active base 0xf6ea -> a1 (key and pointer checked; bail on either mismatch)
    "MOV.W 0xf6ea,d1",
    "MOV d1,d3",
    "LSR 4,d1",
    "ASL 3,d1",
    "MOV %d,a0" % _simm32(PROP_TABLE),
    "MOV d1,a1",
    "ADD a1,a0",
    "MOVHU (a0),d1",
    "CMP d3,d1",
    "BNE sync_done",
    "MOV (4,a0),a1",
    "CMP 0,a1",
    "BEQ sync_done",
    # preset base 0xf6fa -> a2
    "MOV.W 0xf6fa,d1",
    "MOV d1,d3",
    "LSR 4,d1",
    "ASL 3,d1",
    "MOV %d,a0" % _simm32(PROP_TABLE),
    "MOV d1,a2",
    "ADD a2,a0",
    "MOVHU (a0),d1",
    "CMP d3,d1",
    "BNE sync_done",
    "MOV (4,a0),a2",
    "CMP 0,a2",
    "BEQ sync_done",
    # active[8..11] = preset[10..13]: a1 = active+16, a2 = preset+20
    "ADD 20,a2",
    "ADD 16,a1",
    "MOV 4,d3",
    "sync_hi:",
    "MOVHU (a2),d1",
    "MOVHU d1,(a1)",
    "ADD 2,a2",
    "ADD 2,a1",
    "ADD -1,d3",
    "BNE sync_hi",
    # active[0..7] = preset[14..21]: a2 = preset+28, a1 = active+24 -> active
    "ADD 8,a2",
    "ADD -24,a1",
    "MOV 8,d3",
    "sync_lo:",
    "MOVHU (a2),d1",
    "MOVHU d1,(a1)",
    "ADD 2,a2",
    "ADD 2,a1",
    "ADD -1,d3",
    "BNE sync_lo",
    "sync_done:",
    "MOVM (SP),[a2]",
    "RET [],0",
]


def sync_asm(base_word):
    """active[i] = preset[BASE_WORD - 0x399 + i] after a row set."""
    if not GROUP_ON:
        return SYNC_ASM_13
    return [
        # d0 (the setter's return value) is preserved; d1/d3/a0/a1/a3 are scratch in
        # the facade stubs (their MOVM frame restores d2/d3/a3), a2 is saved here.
        "MOVM [a2],(SP)",
        # active base 0xf6ea -> a1 (key and pointer checked; bail on either mismatch)
        "MOV.W 0xf6ea,d1",
        "MOV d1,d3",
        "LSR 4,d1",
        "ASL 3,d1",
        "MOV %d,a0" % _simm32(PROP_TABLE),
        "MOV d1,a1",
        "ADD a1,a0",
        "MOVHU (a0),d1",
        "CMP d3,d1",
        "BNE sync_done",
        "MOV (4,a0),a1",
        "CMP 0,a1",
        "BEQ sync_done",
        # preset base 0xf6fa -> a2
        "MOV.W 0xf6fa,d1",
        "MOV d1,d3",
        "LSR 4,d1",
        "ASL 3,d1",
        "MOV %d,a0" % _simm32(PROP_TABLE),
        "MOV d1,a2",
        "ADD a2,a0",
        "MOVHU (a0),d1",
        "CMP d3,d1",
        "BNE sync_done",
        "MOV (4,a0),a2",
        "CMP 0,a2",
        "BEQ sync_done",
        # a2 = preset + 2*(base-0x399), then copy 12 u16 to active
        "MOV.W (%d),d3" % _simm32(base_word),
        "ADD -0x399,d3",
        "ASL 1,d3",
        "MOV d3,a0",
        "ADD a0,a2",
        "MOV 12,d3",
        "sync_loop:",
        "MOVHU (a2),d1",
        "MOVHU d1,(a1)",
        "ADD 2,a2",
        "ADD 2,a1",
        "ADD -1,d3",
        "BNE sync_loop",
        "sync_done:",
        "MOVM (SP),[a2]",
        "RET [],0",
    ]


# Trampolines for the PEN-F wrappers whose call-site frames differ from the E-M1 III
# settings engine, linked at SHIM_BASE with mn10300-elf-as/-ld (BRIDGE = the id table):
#   shim_get: map id, call 0x602ca6a5,[],4, store the value to the caller's buffer, ret [d2],8
#   shim_set: map id, call 0x602ca855,[d2,d3],16, ret [d2,d3],12
SHIM_BASE = 0x612E3000
BRIDGE_ADDR = 0x612E4000
# Each shim reserves 4 bytes around the engine CALL: the CALL pushes its return
# address at the current SP, which without the reservation is the top of the
# shim's MOVM save area (a3), and the callee's RET hands that address back as a3.
# Both return 1 in d0, as the PEN-F wrappers do (the engine's value lands in the
# PEN-F singleton's own state; no lifted call site takes it from d0/a1).
SHIM_GET = bytes.fromhex("cff0fcdf00402e61f06f2302af00c825f067a1c80823082bffcaf3f86302fcc8ffff0000c80ff8fefcdda5a62c600004f8fe048001cef0df8008")
# The drop branch (id mapped to 0xffff) jumps past the engine CALL and its
# ADD 4,SP to the RET; the SET shim's branch was 6 bytes short and landed on an
# odd address inside the ADD (lab fault: trap reason 1 at pc 0x612e3067).
SHIM_SET = bytes.fromhex("cff0fcdf00402e61f06b2302aa00c81ff06fa3c80823082affcaf3f86302fcc8ffff0000c80ff8fefcdd55a82c60c010f8fe048001cef0dfc00c")

# Facade-level bridge (docs/PENF_EDITOR_PORT.md 4z): the PEN-F settings facade
# singleton getter 0x607355e9 returns OUR facade object instead of the E-M1 III
# one, and every vtable slot the lifted code calls maps the item id through
# BRIDGE before handing the call to the E-M1 III facade slot of the same index
# (0x608a8852 -> vtable 0x60b6a654).  The E-M1 III facade methods wrap the
# settings engine get 0x602ca6a5 / set 0x602ca855; delegating keeps each slot's
# full semantics (range checks, side effects) instead of guessing them.
FACADE_OBJ = 0x612E6000
FACADE_VT = 0x612E6010
FACADE_CODE = 0x612E6110
# PEN-F item id -> E-M1 III item id (docs/PENF_EDITOR_PORT.md 4z). 0xffff drops the id.
# 0x447 (the PEN-F profile-selector row's active-colour-row cursor) is no longer
# mapped: row 0 is dropped from the 0x13b2 pair list (12 rows), so the selector
# row that carried it is never built, and the E-M1 0x586 it used to reach is
# battery type.  Row selection is the editor's own +122.
BRIDGE = {
    0x004: 0x00E, 0x082: 0x08C, 0x0AA: 0x0B4, 0x1AA: 0x1B3, 0x1D8: 0x1E1,
    0x1F4: 0x1FD, 0x1FD: 0x206, 0x214: 0x21D, 0x233: 0x23C, 0x239: 0x242,
    0x2AC: 0x492, 0x341: 0x342, 0x450: 0x58F, 0x219: 0x222,
    0x43C: 0x43B, 0x441: 0x440, 0x442: 0x441,
    0x386: 0x386, 0x3D0: 0x3D0,
    0x44C: 0xFFFF, 0x44D: 0xFFFF, 0x44E: 0xFFFF, 0x44F: 0xFFFF,
}
for _i in range(3):
    BRIDGE[0x38A + _i] = 0x38A + _i
    BRIDGE[0x40E + _i] = 0x40E + _i
for _i in range(12):
    BRIDGE[0x38D + _i] = 0x38D + _i
for _i in range(36):
    BRIDGE[0x399 + _i] = 0x399 + _i
# 0x3bd..0x3c6 complete the third 12-axis group (0x3bb..0x3c6); 0x3a3..0x3bc
# are already covered above.  Both property maps agree on every one of them.
for _i in range(0x3BD, 0x3C7):
    BRIDGE[_i] = _i


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


# Minimal MN10300 assembler over the decoder table (tools/mn103/table.json):
# encodes the instruction subset the facade stubs use, with labels.
_REG_D = {"d0": 0, "d1": 1, "d2": 2, "d3": 3}
_REG_A = {"a0": 0, "a1": 1, "a2": 2, "a3": 3}
_REG_SAVE = {"d2": 0x80, "d3": 0x40, "a1": 0x02, "a2": 0x20, "a3": 0x10}


def _regmask(lst):
    m = 0
    for r in lst:
        m |= _REG_SAVE[r]
    return m


def _enc(text, pc=0, labels=None):
    labels = labels or {}
    m = __import__("re").match(r"\s*([A-Za-z0-9_.]+)\s*(.*)$", text)
    mn, rest = m.group(1), m.group(2).strip()
    # A ".W" suffix picks the widest encoding of the same mnemonic: CMP with a
    # 16-bit immediate sign-extends it, which breaks compares against 0x9004.
    force_wide = mn.endswith(".W")
    if force_wide:
        mn = mn[:-2]
    ops = []
    if rest:
        depth, cur = 0, ""
        for ch in rest:
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            if ch == "," and depth == 0:
                ops.append(cur.strip())
                cur = ""
            else:
                cur += ch
        ops.append(cur.strip())
    if mn == "RET":
        lst = [x.strip() for x in ops[0].strip("[]").split(",") if x.strip()]
        return bytes((0xDF, _regmask(lst) if lst else 0, int(ops[1], 0)))
    if mn == "RETF":
        return bytes((0xDE, 0, 0))
    if mn == "CALL":
        tgt = labels.get(ops[0], None)
        if tgt is None:
            tgt = int(ops[0], 0)
        mask = _regmask([x.strip() for x in ops[1].strip("[]").split(",") if x.strip()])
        size = int(ops[2], 0)
        disp = tgt - pc
        if -(1 << 15) <= disp < (1 << 15):
            return bytes((0xCD,)) + (disp & 0xFFFF).to_bytes(2, "little") + bytes((mask, size))
        return bytes((0xDD,)) + (disp & 0xFFFFFFFF).to_bytes(4, "little") + bytes((mask, size))
    for o in (sorted(mn103.OPS, key=lambda x: -x.size) if force_wide else mn103.OPS):
        if o.mn.split()[0] != mn:
            continue
        desc = __import__("re").findall(r"\([^)]*\)|\[[^]]*\]|[A-Za-z0-9_+]+", o.mn)[1:]
        if len(desc) != len(ops):
            continue
        regs, imms, ok = {}, {}, True
        for d, opnd in zip(desc, ops):
            v = labels.get(opnd)
            if v is None:
                try:
                    v = int(opnd, 0)
                except ValueError:
                    v = None
            if d in ("Dm", "Dn", "Di", "Rm", "Rn"):
                if opnd not in _REG_D:
                    ok = False
                    break
                regs[d] = _REG_D[opnd]
            elif d in ("Am", "An"):
                if opnd not in _REG_A:
                    ok = False
                    break
                regs[d] = _REG_A[opnd]
            elif d == "SP":
                ok = opnd == "SP"
            elif d == "PC":
                ok = opnd == "PC"
            elif d == "MDR":
                ok = opnd == "MDR"
            elif d.startswith("["):
                lst = [x.strip() for x in opnd.strip("[]").split(",") if x.strip()]
                imms["regs"] = _regmask(lst) if lst else 0
            elif d.startswith("("):
                inner = [p.strip() for p in d[1:-1].split(",")]
                if not (opnd.startswith("(") and opnd.endswith(")")):
                    if len(inner) == 2 and inner[1] == "PC" and v is not None:
                        w2 = next((w3 for k3, n3, p3, w3 in o.fields if n3 == inner[0]), 32)
                        if not -(1 << (w2 - 1)) <= v - pc < (1 << (w2 - 1)):
                            ok = False
                            break
                        imms[inner[0]] = v
                        imms["_rel"] = True
                        continue
                    ok = False
                    break
                ip = [p.strip() for p in opnd[1:-1].split(",")]
                if len(inner) == 1:
                    if inner[0] in ("An", "Am") and ip[0] in _REG_A:
                        regs[inner[0]] = _REG_A[ip[0]]
                    elif inner[0] == "SP" and ip[0] == "SP":
                        pass
                    elif inner[0] in ("abs16", "abs32"):
                        try:
                            v2 = int(ip[0], 0)
                        except ValueError:
                            ok = False
                            break
                        w2 = next((w3 for k3, n3, p3, w3 in o.fields if n3 == inner[0]), 32)
                        if not -(1 << (w2 - 1)) <= v2 < (1 << w2):
                            ok = False
                            break
                        imms[inner[0]] = v2
                    else:
                        ok = False
                        break
                elif len(ip) == 2:
                    if ip[1] == "SP":
                        if inner[1] != "SP":
                            ok = False
                            break
                        imms[inner[0]] = int(ip[0], 0)
                    elif ip[1] in _REG_A:
                        regs[inner[1]] = _REG_A[ip[1]]
                        if inner[0].startswith("d"):
                            imms[inner[0]] = int(ip[0], 0)
                        elif inner[0] == "abs32":
                            imms["abs32"] = int(ip[0], 0)
                        elif inner[0] in ("abs16", "d8", "d16"):
                            v2 = int(ip[0], 0)
                            w2 = next((w3 for k3, n3, p3, w3 in o.fields if n3 == inner[0]), 32)
                            if not -(1 << (w2 - 1)) <= v2 < (1 << w2):
                                ok = False
                                break
                            imms[inner[0]] = v2
                        else:
                            ok = False
                            break
                    else:
                        ok = False
                        break
                else:
                    ok = False
                    break
            elif d == "label":
                if v is None:
                    ok = False
                    break
                # Range-check the PC-relative displacement so a far target falls
                # through to the wider encoding of the same mnemonic (JMP d16/d32).
                fw = next((w2 for k2, n2, p2, w2 in o.fields if n2.startswith("d")), 32)
                if not -(1 << (fw - 1)) <= v - pc < (1 << (fw - 1)):
                    ok = False
                    break
                imms["label"] = v
            elif d.startswith("imm") or d in ("d8", "d16", "d32"):
                w = next((w2 for k2, n2, p2, w2 in o.fields if n2 == d), None)
                if v is None or (w and not -(1 << (w - 1)) <= v < (1 << w)):
                    ok = False
                    break
                imms[d] = v
            else:
                ok = False
                break
        if not ok:
            continue
        if any(kind == "reg" and name not in regs for kind, name, pos, w in o.fields):
            continue
        out = bytearray(o.size)
        word = o.fixval
        for kind, name, pos, w in o.fields:
            if kind == "reg":
                word |= regs[name] << pos
            else:
                v = imms.get(name, imms.get("label"))
                if name == "label" or (imms.get("_rel") and name.startswith("d")) or \
                        (name.startswith("d") and "label" in imms and name not in imms):
                    v -= pc
                out[pos // 8:pos // 8 + w // 8] = (v & ((1 << w) - 1)).to_bytes(w // 8, "little")
        out[:] = (int.from_bytes(out, "big") | word).to_bytes(o.size, "big")
        return bytes(out)
    raise KeyError("no encoding for %r" % text)


def asm(lines, org):
    lines = [l.split("#")[0].strip() for l in lines]
    lines = [l for l in lines if l]
    labels = {}
    for _ in range(6):
        pc, new = org, {}
        for l in lines:
            if l.endswith(":"):
                new[l[:-1]] = pc
            else:
                try:
                    pc += len(_enc(l, pc, labels))
                except KeyError:
                    pc += 2
        labels = new
    out, pc = b"", org
    for l in lines:
        if l.endswith(":"):
            continue
        b = _enc(l, pc, labels)
        out += b
        pc += len(b)
    return out


def patch_rows(main):
    img = bytearray(modcore.runtime_image(main))
    off = lambda a: a - BASE  # noqa: E731
    u16 = lambda a: struct.unpack_from("<H", img, off(a))[0]  # noqa: E731
    u32 = lambda a: struct.unpack_from("<I", img, off(a))[0]  # noqa: E731
    check(u16(TABLE_ENTRY) == 0x60F and u16(TABLE_ENTRY + 2) == 2 and u32(TABLE_ENTRY + 4) == OLD_DESC,
          "viewer child table entry differs from stock")
    check(u32(OLD_DESC) == 0 and u32(OLD_DESC + 4) == 0x60F and u32(OLD_DESC + 8) == 0
          and u32(OLD_DESC + 12) == 0x61C, "stock child descriptor differs")
    desc = b"".join(struct.pack("<II", 0, p) for p in PARAMS)
    check(set(img[off(NEW_DESC):off(NEW_DESC) + len(desc)]) == {0xFF},
          "destination %#x is not free" % NEW_DESC)
    img[off(NEW_DESC):off(NEW_DESC) + len(desc)] = desc
    struct.pack_into("<H", img, off(TABLE_ENTRY) + 2, len(PARAMS))
    struct.pack_into("<I", img, off(TABLE_ENTRY) + 4, NEW_DESC)
    print("  viewer profile 0x60f: 13 rows, descriptor %#x" % NEW_DESC)
    print("  row 0 -> 0x386, rows 1-12 -> 0x38d..0x398")
    return modcore.rebuild_main(main, bytes(img))


def build_regions():
    regions, dst, pool = [], DEST, None
    for src, ln in CODE_REGIONS:
        regions.append((src, ln, dst))
        dst += ln
        if src == DISPATCH[0]:
            pool = dst            # stub pool right after the dispatcher: its CALL d16 sites must reach it
            dst += POOL_RESERVE
    for src, ln in SRC_DATA:
        dst = (dst + 15) & ~15
        regions.append((src, ln, dst))
        dst += ln
    return regions, dst, pool


def relocate(regions, addr):
    for src, ln, dst in regions:
        if src <= addr < src + ln:
            return dst + (addr - src)
    return None


def patch_tri(main, donor, shared=None):
    img = bytearray(modcore.runtime_image(main))
    off = lambda a: a - BASE  # noqa: E731
    dmain, dres = donor
    DONOR_B0, DONOR_B1 = 0x60021020, 0x61481020

    def dget(addr, n):
        if DONOR_B1 <= addr < DONOR_B1 + len(dres):
            o = addr - DONOR_B1
            return dres[o:o + n]
        o = addr - DONOR_B0
        check(0 <= o and o + n <= len(dmain), "donor read outside the block at %#x" % addr)
        return dmain[o:o + n]

    regions, end, pool_base = build_regions()
    # 4 zeroed words for the lifted pending globals, then the 7 row callbacks the
    # PEN-F boot writes over the block-1 filler at 0x61619ddc (read from a live
    # E122 session: 0x60c80745 0x60c807ac 0x60c80825 0x60c8082a 0x60c8082e
    # 0x60c808b1 0x60c80911), then the two live block-1 pointers of 0x6161AC00.
    scratch = (end + 15) & ~15
    check(scratch + 64 <= SHIM_BASE, "no room for the lifted global scratch")
    check(scratch + 64 <= pool_base or pool_base + POOL_RESERVE <= scratch,
          "scratch and stub pool overlap")
    # BASE_WORD (the selected profile's group base 0x399/0x3a5/0x3b1, written by
    # the gate and read by the sync) is the first word-aligned word of the stub
    # pool: the scratch tail past `end` is not reserved against the other stages
    # of the combined layout (a later stage overwrote it), while the pool is ours.
    BASE_WORD = (pool_base + 3) & ~3
    check(set(img[off(DEST):off(end)]) == {0xFF}, "destination is not free")
    captured = {0x61619AB0: BLOCK1_CAPT_A}
    for src, ln, dst in regions:
        data = bytearray(captured.get(src) or dget(src, ln))
        if src == BLOCK1_CAPT_VEC_SRC:
            struct.pack_into("<%dI" % len(BLOCK1_CAPT_VEC),
                             data, BLOCK1_CAPT_VEC_AT - BLOCK1_CAPT_VEC_SRC, *BLOCK1_CAPT_VEC)
            captured[src] = bytes(data)
        img[off(dst):off(dst) + ln] = bytes(data)

    def code_seeds():
        seeds = set(SEEDS)
        for src, ln in SRC_DATA:
            cap = captured.get(src)
            for q in range(0, ln - 3, 4):
                if cap is not None:
                    v = struct.unpack_from("<I", cap, q)[0]
                else:
                    v = struct.unpack_from("<I", dget(src + q, 4))[0]
                if any(rs <= v < rs + rl for rs, rl in CODE_REGIONS):
                    seeds.add(v)
        return seeds

    def decode_entries(lo, hi, seeds):
        """Decode from every discovered entry; stop at already covered code, RET or the range end.
        Keeps alignment where a linear sweep would drift over interleaved data."""
        covered = {}
        work = [e for e in seeds if lo <= e < hi]
        while work:
            e = work.pop()
            o = e - DONOR_B0
            while True:
                addr = DONOR_B0 + o
                if not lo <= addr < hi or addr in covered:
                    break
                d = mn103.decode(dmain, o, addr)
                if d is None:
                    break
                ln, txt, info = d
                covered[addr] = (ln, txt, info)
                t = (info or {}).get("target")
                if t is not None and lo <= t < hi and t not in covered:
                    # follow every branch target, not only CALL/JMP: a RET earlier in
                    # the linear run (e.g. an if-body) must not hide the code after it
                    work.append(t)
                if txt and txt.startswith("RET"):
                    break
                o += ln
        return covered

    shims = (dict(shared["shims"]) if shared else
             {0x60D13BE2: SHIM_BASE, 0x60D13BBB: SHIM_BASE + len(SHIM_GET)})
    ext = dict(EXTERN)
    ext.update(shims)
    # The dispatcher's pending/busy globals (PEN-F 0x61618eac/b0) live in the
    # donor's resource block; give them zeroed scratch so their value is defined.
    for _i, _g in enumerate((0x61618EB0, 0x61618EAC, 0x61618EC0, 0x61618EC8)):
        ext[_g] = scratch + 4 * _i
    # 0x6161acfc/ad00/ad04 are PEN-F runtime state the lifted module itself
    # maintains (its writers are all inside the lift); they start 0 at boot.
    for _i, _g in enumerate((0x6161ACFC, 0x6161AD00, 0x6161AD04)):
        ext[_g] = scratch + 44 + 4 * _i
    struct.pack_into("<IIII", img, off(scratch), 0, 0, 0, 0)
    struct.pack_into("<III", img, off(scratch + 44), 0, 0, 0)
    # The two live 0x6161AC00 fields the lifted code reads (boot-built table):
    # point them at scratch holding the relocated PEN-F pointer.
    for _i, (_g, _fn) in enumerate(sorted(BLOCK1_CAPT_B.items())):
        _r = relocate(regions, _fn)
        check(_r is not None, "block-1 pointer %#x is not lifted" % _fn)
        ext[_g] = scratch + 56 + 4 * _i
        struct.pack_into("<I", img, off(scratch + 56 + 4 * _i), _r)
    # The row ctor copies seven vtable callbacks from 0x61619ddc, which the PEN-F
    # boot fills at runtime (block 1 is font filler in the file).
    ext[0x61619DDC] = scratch + 16
    cb = [relocate(regions, a) for a in ROW_CALLBACKS]
    check(all(cb), "row callback table is not fully lifted")
    struct.pack_into("<7I", img, off(scratch + 16), *cb)

    if shared is None:
        # --- facade-level bridge (docs/PENF_EDITOR_PORT.md 4z) -------------------
        # The PEN-F facade getter 0x607355e9 returns our facade object; its vtable
        # slots map the PEN-F item id through the BRIDGE table and drive the E-M1 III
        # settings engine.  The value get (+8), set (+0), second setter (+0x4c),
        # value count (+0x18) and legal value at index (+0x1c) slots are bridged;
        # every other slot returns 0 (the PEN-F semantics of those slots live in
        # platform code not lifted here).
        bridge_ids = dict(BRIDGE)
        getter = FACADE_OBJ + 4
        # The preset -> active sync sits first at FACADE_CODE so the setter stubs can
        # call it while they are assembled; the generic slot follows it.
        sync_code = asm(sync_asm(BASE_WORD) if SYNC_ON else ["RET [],0"], FACADE_CODE)
        stubs_blob = bytearray(sync_code)
        if len(stubs_blob) & 1:
            stubs_blob.append(0xFF)
        generic = FACADE_CODE + len(stubs_blob)
        stubs_blob.extend(asm(["CLR d0", "RET [],0"], generic))
        fvtable = [generic] * 40
        obj_and_getter = (struct.pack("<I", FACADE_VT) +
                          asm(["MOV 0x%x,a0" % FACADE_OBJ, "RET [],4"], getter))

        def add_stub(slot, lines):
            if len(stubs_blob) & 1:
                stubs_blob.append(0xFF)
            org = FACADE_CODE + len(stubs_blob)
            fvtable[slot // 4] = org
            stubs_blob.extend(asm(lines, org))

        # +8 get: d0 = id, a1 = caller's buffer.  The engine get returns the value in
        # d0; the buffer is saved in a local because the engine clobbers a1/a2.  The
        # CALL's return-address slot is at SP, so a word is reserved below the local.
        add_stub(0x08, ["MOVM [d2,d3,a2,a3],(SP)", "ADD -4,SP", "MOV a1,(0,SP)",
                        "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d3", "ADD 2,a3",
                        "loop:", "MOVHU (a3),d2", "CMP d0,d2", "BEQ found",
                        "ADD 8,a3", "ADD -1,d3", "BNE loop",
                        "drop:", "MOV (0,SP),a1", "CLR d0", "MOV d0,(a1)",
                        "RET [d2,d3,a2,a3],20",
                        "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                        "ADD -4,SP",
                        "CALL 0x602ca6a5,[],4",
                        "ADD 4,SP",
                        "MOV (0,SP),a1", "MOV d0,(a1)", "CLR d0",
                        "RET [d2,d3,a2,a3],20"])
        # +0 set: d0 = id, d1 = mode, a1 = value.  PEN-F slot 0 0x607363b3 takes the
        # value in a1 (mode 0 -> 0x6075fbed(id, a1), see 0x60736595): the row commit
        # 0x60c84480 does CLR d1; a1 = list[index]; CALLS.  The engine set takes
        # (d0, d1), so a1 is moved to d1 first.  It pops [d2,d3],16; a word is
        # reserved for the CALL's return-address slot.
        add_stub(0x00, ["MOVM [d2,d3,a2,a3],(SP)",
                        "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d3", "ADD 2,a3",
                        "loop:", "MOVHU (a3),d2", "CMP d0,d2", "BEQ found",
                        "ADD 8,a3", "ADD -1,d3", "BNE loop",
                        "drop:", "CLR d0", "RET [d2,d3,a2,a3],16",
                        "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                        "MOV a1,d1",
                        "ADD -4,SP",
                        "CALL 0x602ca855,[d2,d3],16",
                        "ADD 4,SP",
                        "ADD -4,SP",
                        "CALL 0x%x,[],0" % FACADE_CODE,
                        "ADD 4,SP",
                        "RET [d2,d3,a2,a3],16"])
        # +0x4c is the editor's second setter (d0 = id, d1 = value, see
        # 0x60cb1a34): the engine set is its E-M1 counterpart.
        add_stub(0x4C, ["MOVM [d2,d3,a2,a3],(SP)",
                        "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d3", "ADD 2,a3",
                        "loop:", "MOVHU (a3),d2", "CMP d0,d2", "BEQ found",
                        "ADD 8,a3", "ADD -1,d3", "BNE loop",
                        "drop:", "CLR d0", "RET [d2,d3,a2,a3],16",
                        "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                        "ADD -4,SP",
                        "CALL 0x602ca855,[d2,d3],16",
                        "ADD 4,SP",
                        "ADD -4,SP",
                        "CALL 0x%x,[],0" % FACADE_CODE,
                        "ADD 4,SP",
                        "RET [d2,d3,a2,a3],16"])
        # +0x18 value count and +0x1c legal value at index (docs/PENF_EDITOR_PORT.md
        # 4y5/4ae): the row list builder 0x60c7f19b fills row +88 from slot 0x18 and
        # row +100 from repeated slot 0x1c(id, index) calls.  PEN-F slot 0x18 is
        # 0x60735a11 -> 0x6075f622 -> 0x602bb970 (metadata cache 0x61884730 or the
        # setting descriptor); slot 0x1c is 0x60735c39 -> 0x6075f62e ->
        # 0x602b9dbf/0x602b9ddd.  The metadata cache is boot RAM
        # (PEN-F 0x61884730 / E-M1 0x62116aa8, 2 x 76-byte entries, key +0x44, count
        # +0x46, legal values from +0x00).  A live E-M1 dump has both entries
        # {key 0xc80, count 0}; the count path 0x602ca6fa -> 0x602cc517 reads them
        # only when the descriptor lookup 0x602cd6cf gives an entry below 2, else
        # it goes through the descriptor.  Lab counts: E-M1 0x38d=0, 0x38e=0,
        # 0x399=11, 0x3a3=11, 0x447=2; PEN-F 0x38d=2, 0x3a3=11, 0x399=0 - each body
        # registers legal values only for the group its UI uses (PEN-F the active
        # mirror 0x38d..0x398, E-M1 the presets 0x399..0x3bc).  The cache is
        # boot-built and shared, so it is NOT populated by this patch; the rows of
        # this editor bind to the 0x399.. group (row action table: 0x3a3..), which
        # the E-M1 does have.
        add_stub(0x18, ["MOVM [d2,d3,a2,a3],(SP)",
                        "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d3", "ADD 2,a3",
                        "loop:", "MOVHU (a3),d2", "CMP d0,d2", "BEQ found",
                        "ADD 8,a3", "ADD -1,d3", "BNE loop",
                        "drop:", "CLR d0", "RET [d2,d3,a2,a3],16",
                        "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                        "ADD -4,SP",
                        "CALL 0x602ca6fa,[],4",
                        "ADD 4,SP",
                        "RET [d2,d3,a2,a3],16"])
        # +0x1c "legal value at index": PEN-F 0x60735c39 -> 0x6075f62e ->
        # 0x602b9ddd -> 0x602bb1ca(id, index), returning the value in d0.
        # The E-M1 III engine has a real function entry for the same operation,
        # 0x602dc1d1(id, index): descriptor lookup 0x602dc377, count
        # (12,a0)/(14,a0), element width (14,a0) 1 = byte / 2 = u16 list at
        # (4,a0), 0x80 on failure.  It is the sibling of PEN-F 0x602b9ddd in the
        # engine's accessor table (same shape/slot), and its descriptor table is
        # the one the count stub's path reads.  The old 0x608d587f target is not
        # a function entry (D): it decodes into unrelated code and "worked" only
        # because its wander left SP at the CALL's return-address slot.  The
        # entry returns [d2],8; the u16 list holds signed values, so the stub
        # sign-extends (EXTH) and treats 0x80 as failure, as PEN-F returns -1.
        check(dget(0x602B9DDD, 9) == bytes.fromhex("1ccdec13e010df0004"),
              "PEN-F 0x602b9ddd differs from the documented accessor")
        check(bytes(img[off(0x602DC1CE):off(0x602DC1CE) + 3]) == bytes.fromhex("dfb010"),
              "E-M1 0x602dc1d1 is not a function entry (no RET before it)")
        check(bytes(img[off(0x602DC1D1):off(0x602DC1D1) + 7]) == bytes.fromhex("861ccda4010004"),
              "E-M1 0x602dc1d1 prologue differs")
        add_stub(0x1C, ["MOVM [d2,d3,a2,a3],(SP)", "ADD -8,SP",
                        "MOV d1,(4,SP)",
                        "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d2", "ADD 2,a3",
                        "loop:", "MOVHU (a3),d1", "CMP d0,d1", "BEQ found",
                        "ADD 8,a3", "ADD -1,d2", "BNE loop",
                        "drop:", "MOV -1,d0", "BRA out",
                        "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                        "MOV (4,SP),d1",
                        "CALL 0x602dc1d1,[d2],8",
                        "CMP 0x80,d0", "BNE ok", "MOV -1,d0", "BRA out",
                        "ok:", "EXTH d0",
                        "out:", "ADD 8,SP", "RET [d2,d3,a2,a3],16"])
        # +0x24 "is this value legal for the row id": the row list builder stores the
        # result as a u16 flag per value (0 = selectable stop).  PEN-F 0x6073567b ->
        # 0x6075f6ad: returns 1 iff 0x602b9ef3(id, 0, value) == 0.  The claimed E-M1
        # twin 0x608d58d3 is not a function entry (D), so the stub calls the E-M1
        # core 0x602ca813(id, 0, value) directly: it reaches 0x602d51ee, which has
        # its own descriptor special-case table 0x60470a64, so nothing is skipped
        # for the colour ids (lab: the 0x3a3 row walks 0->1->2->1).  Without it the
        # flags are all 1 and the UP/DOWN callbacks never leave the current index.
        add_stub(0x24, ["MOVM [d2,d3,a2,a3],(SP)",
                        "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d3", "ADD 2,a3",
                        "loop:", "MOVHU (a3),d2", "CMP d0,d2", "BEQ found",
                        "ADD 8,a3", "ADD -1,d3", "BNE loop",
                        "drop:", "CLR d0", "RET [d2,d3,a2,a3],16",
                        "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                        "MOV d1,a0", "CLR d1",
                        "ADD -4,SP",
                        "CALL 0x602ca813,[d2],8",
                        "ADD 4,SP",
                        "CMP 0,d0", "BNE drop", "MOV 1,d0",
                        "RET [d2,d3,a2,a3],16"])
        vt = b"".join(struct.pack("<I", a) for a in fvtable)
        facade_end = max(FACADE_CODE + len(stubs_blob), FACADE_VT + len(vt))
        check(set(img[off(FACADE_OBJ):off(facade_end)]) == {0xFF}, "facade area is not free")
        img[off(FACADE_OBJ):off(FACADE_OBJ) + len(obj_and_getter)] = obj_and_getter
        img[off(FACADE_VT):off(FACADE_VT) + len(vt)] = vt
        img[off(FACADE_CODE):off(FACADE_CODE) + len(stubs_blob)] = stubs_blob
        print("  facade %#x: sync %#x (%d bytes), generic %#x, %d stub bytes"
              % (FACADE_OBJ, FACADE_CODE, len(sync_code), generic, len(stubs_blob)))
        ext[0x607355E9] = getter
        bridge = (struct.pack("<H", len(bridge_ids)) +
                  b"".join(struct.pack("<HHHH", k, v, 4, 0) for k, v in sorted(bridge_ids.items())))

    else:
        ext[0x607355E9] = shared["facade_getter"]
        # The combined build's facade comes from patch_color_profile_common
        # (write_shared), which owns its own BRIDGE/SYNC_ASM copies.  This
        # stage owns the 12-row editor, so the gate retunes that facade's sync
        # at runtime for the selected profile group (the immediates and the
        # loop count are patched when the editor opens, from the base the
        # bridge rebind uses):
        #  - ADD 24,a2 -> ADD 2*(base-0x399),a2 and MOV 10,d3 -> MOV 12,d3:
        #    the first loop then copies the selected group's 12 values to
        #    active[0..11];
        #  - MOV 2,d3 -> BRA sync_done: the second (rotating) loop is skipped.
        # The 0x447 bridge row is dropped (mapped id 0xffff), which also makes
        # the setters' 0x586 guard unreachable.
        import patch_color_profile_common as common
        sbase = common.FACADE_CODE
        # 0x80: the sync is 0x6d bytes; only its first bytes are edited below.
        sync = bytearray(img[off(sbase):off(sbase) + 0x80])
        old_hi, new_hi = bytes.fromhex("22188f0a"), bytes.fromhex("221c8f08")
        old_lo, new_lo = bytes.fromhex("8f02"), bytes.fromhex("8f04")
        check(sync[0x48:0x4C] in (old_hi, new_hi), "shared sync hi loop differs")
        check(sync[0x5A:0x5C] in (old_lo, new_lo), "shared sync lo count differs")
        if not GROUP_ON:
            if sync[0x48:0x4C] == old_hi:
                check(sync[0x5A:0x5C] == old_lo, "shared sync lo count is not the old one")
                sync[0x48:0x4C] = new_hi
                sync[0x5A:0x5C] = new_lo
                print("  shared facade sync %#x: rotation retuned to (8+r) mod 12" % sbase)
            else:
                check(sync[0x5A:0x5C] == new_lo, "shared sync lo count is not the new one")
                print("  shared facade sync %#x: already the 12-row rotation" % sbase)
        else:
            # Replace the tail from 0x48 with the group copy.  sync_done stays
            # at its stock offset 0x68 (one-byte NOP padding), so the head's
            # BEQ/BNE to it keep their encoded displacements.
            check(sync[0x48:0x4C] == old_hi and sync[0x5A:0x5C] == old_lo,
                  "shared sync is not the stock rotation")
            tail = asm([
                "MOV.W (%d),d3" % _simm32(BASE_WORD),
                "ADD -0x399,d3",
                "ASL 1,d3",
                "MOV d3,a0",
                "ADD a0,a2",
                "MOV 12,d3",
                "sync_loop:",
                "MOVHU (a2),d1",
                "MOVHU d1,(a1)",
                "ADD 2,a2",
                "ADD 2,a1",
                "ADD -1,d3",
                "BNE sync_loop",
                "NOP",
                "sync_done:",
                "MOVM (SP),[a2]",
                "RET [],0",
            ], sbase + 0x48)
            check(len(tail) == 0x25, "shared group sync is %d bytes, not the stock 0x25"
                  % len(tail))
            sync[0x48:0x6D] = tail
            print("  shared facade sync %#x: group copy preset[BASE_WORD-0x399+i] -> active"
                  % sbase)
        if not SYNC_ON:
            check(sync[0:2] == bytes.fromhex("cf20"), "shared sync entry differs")
            ret = asm(["RET [],0"], sbase)
            sync[0:len(ret)] = ret
            print("  shared facade sync %#x: disabled (CP_SYNC=0, RET)" % sbase)
        img[off(sbase):off(sbase) + len(sync)] = bytes(sync)
        bcnt = struct.unpack_from("<H", img, off(common.BRIDGE_ADDR))[0]
        rows = [k for k in range(bcnt)
                if struct.unpack_from("<H", img, off(common.BRIDGE_ADDR) + 2 + 8 * k)[0] == 0x447]
        check(len(rows) <= 1, "shared bridge has more than one 0x447 row")
        if rows:
            k = rows[0]
            at = off(common.BRIDGE_ADDR) + 2 + 8 * k
            if ROWS13:
                check(struct.unpack_from("<HH", img, at) == (0x447, 0x586),
                      "shared bridge 0x447 row differs")
                print("  shared bridge %#x: 0x447 -> 0x586 kept (CP_ROWS13=1)"
                      % (common.BRIDGE_ADDR + 2 + 8 * k))
            else:
                check(struct.unpack_from("<HH", img, at) == (0x447, 0x586),
                      "shared bridge 0x447 row differs")
                struct.pack_into("<H", img, at + 2, 0xFFFF)
                print("  shared bridge %#x: 0x447 -> 0xffff (guard unreachable)"
                      % (common.BRIDGE_ADDR + 2 + 8 * k))

    if shared is None:
        # OlyApi singleton stubs: a vtable per singleton whose used slots return 0 with the
        # PEN-F method's own frame, an object holding the vtable pointer, and a getter
        # (MOV obj,a0; RET [],4 - every call site uses [],4).
        oapi = bytearray()

        def oalloc(data, align=4):
            while len(oapi) % align:
                oapi.append(0xFF)
            a = OAPI_BASE + len(oapi)
            oapi.extend(data)
            return a

        generic = oalloc(bytes.fromhex("00de"))
        stubs = {}

        def stub(mask, size, ret1=False):
            key = (mask, size, ret1)
            if key not in stubs:
                lead = bytes((0x80, 0x01)) if ret1 else bytes((0x00,))   # MOV 1,d0 / CLR d0
                stubs[key] = oalloc(lead + bytes((0x90, 0x00, 0xDF, mask, size)))  # ...; MOV 0,a0; RET [mask],size
            return stubs[key]

        def saved_regs(mask):
            # same register list the MN10300 MOVM/RET encoding means (emu core savedRegs)
            n = sum(1 for bit in (0x80, 0x40, 0x20, 0x10) if mask & bit)
            return n + (7 if mask & 0x08 else 0)

        def frame_args(fn, ret_mask, ret_size):
            """Bytes of caller-pushed arguments a RET [mask],size frame pops.

            A stub replaces the method body but not its prologue, so it must pop only
            the argument area: size - saved registers - locals."""
            o3 = fn - DONOR_B0
            saved = locals_ = 0
            for _ in range(12):
                d3 = mn103.decode(dmain, o3, DONOR_B0 + o3)
                if d3 is None:
                    return None
                l3, t3, i3 = d3
                if t3.startswith("MOVM") and "(SP)" in t3 and t3.index("(SP)") > t3.index("["):
                    saved += 4 * saved_regs(i3["vals"]["regs"][0])
                elif t3.startswith("ADD") and "SP" in t3:
                    imm = next((v for k, v in i3["vals"].items() if k.startswith("imm")), None)
                    if imm is not None and imm[1] < 0:
                        locals_ += -imm[1]
                elif t3.startswith(("CALL", "JMP", "B", "RET")):
                    break
                o3 += l3
            args = ret_size - saved - locals_
            return args if args >= 0 else None

        # (PEN-F getter, PEN-F vtable, largest slot). A vtable call is a CALLS (no
        # encoded frame), so each stub restores nothing and pops only the argument
        # area of the real method's RET frame (frame_args).
        # (PEN-F getter, PEN-F vtable, largest slot used by the lifted code). The row
        # draw callback 0x60c80911 uses OlyApiCameraCommon slots 0x168/0x16c.
        OAPI = ((0x607369EA, 0x609A48B8, 0x2AC),
                (0x606F9214, 0x60982438, 0x0),
                (0x60726F04, 0x609A33E8, 0x38),
                (0x606F5D80, 0x609821A0, 0x16C),
                (0x60BB5033, 0x60DC3A5C, 0x74))

        def frame_of(fn):
            if not (0x60021020 <= fn < 0x61481020):
                return None
            o2 = fn - DONOR_B0
            for _ in range(500):
                d2 = mn103.decode(dmain, o2, DONOR_B0 + o2)
                if d2 is None:
                    return None
                l2, t2, _ = d2
                if t2 and t2.startswith("RET"):
                    raw = dmain[o2:o2 + l2]
                    if raw[0] == 0xDE:
                        return None            # RETF
                    return raw[1], raw[2]      # RET [mask],size
                o2 += l2
            return None

        # OlyApiModeCheck slot 0 (PEN-F 0x606f9283) answers "does this row id use
        # the value-matching mode": the row list builder only consults facade slot
        # 0x24 when it returns 1.  Its PEN-F body is GUI context code that cannot be
        # lifted faithfully; the Color Profile editor needs 1 (I, from the row
        # model: without it every value flag is 1 and the bar never leaves the
        # current index).
        OAPI_RET1 = {0x606F9214: {0}}
        for getter, vtab, top in OAPI:
            entries = []
            for slot in range(0, top + 4, 4):
                fn = struct.unpack_from("<I", dget(vtab + slot, 4))[0]
                fr = frame_of(fn)
                one = slot in OAPI_RET1.get(getter, ())
                if fr:
                    args = frame_args(fn, *fr)
                    entries.append(stub(0, args, one) if args is not None else stub(*fr, ret1=one))
                else:
                    entries.append(generic)
            vta = oalloc(b"".join(struct.pack("<I", e) for e in entries))
            obja = oalloc(struct.pack("<I", vta))
            ext[getter] = oalloc(bytes.fromhex("fcdc") + struct.pack("<I", obja) + bytes.fromhex("df0004"))

    else:
        for _g, _a in shared["oapi"].items():
            ext[_g] = _a

    def fix_shim(template, base, callee):
        s = bytearray(template)
        pos = s.find(struct.pack("<I", callee))
        check(pos >= 0, "shim call to %#x not found" % callee)
        struct.pack_into("<I", s, pos, (callee - (base + pos - 1)) & 0xFFFFFFFF)
        return bytes(s)

    if shared is None:
        shim_all = fix_shim(SHIM_GET, SHIM_BASE, 0x602CA6A5) + \
            fix_shim(SHIM_SET, SHIM_BASE + len(SHIM_GET), 0x602CA855)

    traps = {}          # (mask, size) -> address
    # The pool is ours: its first word-aligned word is BASE_WORD (see above),
    # the stubs start after it.
    pool = bytearray(b"\xFF" * (BASE_WORD - pool_base) + b"\x00\x00\x00\x00")
    # The stub pool is reserved right after the dispatcher region (build_regions):
    # its CALL d16 sites cannot reach the bridge area with a 16-bit displacement.
    unmapped = set()

    def pool_alloc(data, align=2):
        while len(pool) % align:
            pool.append(0xFF)
        a = pool_base + len(pool)
        pool.extend(data)
        return a

    def trap(mask, size):
        key = (mask, size)
        if key not in traps:
            traps[key] = pool_alloc(bytes((0x00, 0xDF, mask, size)))  # CLR d0; RET [mask],size
        return traps[key]

    def trap_plain():
        key = ("plain",)
        if key not in traps:
            traps[key] = pool_alloc(bytes((0x00, 0xDE, 0x00, 0x00)))  # CLR d0; RETF
        return traps[key]

    unmapped_data = set()
    unshifted = set()
    short = []
    for (reg_src, reg_len), (_, _, reg_dst) in zip(CODE_REGIONS, regions):
      covered = decode_entries(reg_src, reg_src + reg_len, code_seeds())
      for addr in sorted(covered):
        ln, txt, info = covered[addr]
        o = addr - DONOR_B0
        dst_o = (reg_dst - BASE) + (DONOR_B0 + o - reg_src)
        if info and info.get("target") is not None and txt.split()[0] in ("CALL", "JMP"):
            t = info["target"]
            r = relocate(regions, t)
            if r is not None:
                new = r
            elif t in ext:
                new = ext[t]
            elif txt.split()[0] == "CALL" and ln > 5:
                new = trap(dmain[o + ln - 2], dmain[o + ln - 1])
                unmapped.add(t)
            else:
                new = trap_plain()
                unmapped.add(t)
            if new is not None:
                # 16-bit forms (JMP d16 = 0xcc, CALL d16 = 0xcd) carry a 2-byte
                # displacement: writing 4 would overwrite the next instruction
                w = 2 if "d16" in ((info or {}).get("vals") or {}) else 4
                d = (new - (BASE + dst_o)) & ((1 << (8 * w)) - 1)
                if w == 2 and not -(1 << 15) <= (new - (BASE + dst_o)) < (1 << 15):
                    short.append((DONOR_B0 + o, new))
                    continue
                img[dst_o + 1:dst_o + 1 + w] = d.to_bytes(w, "little")
        for k, (val, sv, w) in ((info or {}).get("vals") or {}).items():
            if k == "imm8" and (info.get("regs") or {}).get("An") == 0 and 0x10 <= val <= 0x2C \
                    and txt.split()[0].startswith("MOV"):
                # base-object fields are 4 lower on the E-M1 III (PEN-F +16..+44
                # = E-M1 +12..+40); shift accesses through a0 in place
                raw = bytes(dmain[o:o + ln])
                pos = raw.find(bytes((val,)))
                if pos >= 0 and raw.find(bytes((val,)), pos + 1) < 0:
                    img[dst_o + pos] = val - 4
                else:
                    unshifted.add((DONOR_B0 + o, val))
                continue
            if k != "imm32":
                continue
            r = None if val in OVERRIDES else relocate(regions, val)
            if r is None and val in ext:
                r = ext[val]
            if r is not None:
                raw = bytes(dmain[o:o + ln])
                needle = struct.pack("<I", val)
                pos = raw.find(needle)
                check(pos >= 0 and raw.find(needle, pos + 1) < 0,
                      "immediate %#x at %#x is not unique" % (val, DONOR_B0 + o))
                img[dst_o + pos:dst_o + pos + 4] = struct.pack("<I", r)
            elif k == "imm32" and 0x60021020 <= val < 0x61A21020:
                unmapped_data.add(val)

    for src, ln, dst in regions[1:]:
        for p in range(0, ln - 3, 4):
            v = struct.unpack_from("<I", img, off(dst) + p)[0]
            r = None if v in OVERRIDES else relocate(regions, v)
            if r is None and v in ext:
                r = ext[v]
            if r is not None:
                struct.pack_into("<I", img, off(dst) + p, r)
            elif 0x60021020 <= v < 0x61A21020:
                unmapped_data.add(v)

    # Drop editor row 0 (the 0x447 profile selector) from the 0x13b2 row model:
    # the PEN-F profile table entry {u16 id, u16 count, u32 pair list} becomes
    # count 12 with the pair list advanced one 8-byte pair, so the 12 rows are
    # the 12 colour axes 0x3a3..0x3ae and every row is a colour sector.  The
    # pair list is walked by 0x60cb02d2 for exactly `count` entries; the pair
    # list pointer was relocated above, so this runs after the data pass.
    # 0x60f6e834 = profile table 0x60f6e75c + entry 27 (id 0x13b2).
    prof = relocate(regions, 0x60F6E834)
    check(prof is not None, "profile table 0x60f6e75c is not lifted")
    cnt = struct.unpack_from("<H", img, off(prof) + 2)[0]
    pairs = struct.unpack_from("<I", img, off(prof) + 4)[0]
    check(cnt == 13 and pairs == relocate(regions, 0x60F6E58C),
          "0x13b2 profile entry differs from stock (%d rows, pairs %#x)" % (cnt, pairs))
    check(struct.unpack_from("<II", img, off(pairs)) == (0, 0x447)
          and struct.unpack_from("<I", img, off(pairs) + 12)[0] == 0x3A3,
          "0x13b2 pair list does not start with 0x447, 0x3a3")
    if ROWS13:
        print("  0x13b2 row model: 13 rows kept (row 0 0x447), pair list %#x" % pairs)
    else:
        struct.pack_into("<H", img, off(prof) + 2, 12)
        struct.pack_into("<I", img, off(prof) + 4, pairs + 8)
        print("  0x13b2 row model: 13 -> 12 rows (row 0 0x447 dropped), pair list %#x -> %#x"
              % (pairs, pairs + 8))
    a_dst = next(dst for src, ln, dst in regions if src == 0x61619AB0)
    for p in range(0, len(BLOCK1_CAPT_A) - 3, 4):
        v = struct.unpack_from("<I", img, off(a_dst) + p)[0]
        if 0x60021020 <= v < 0x61A21020:
            struct.pack_into("<I", img, off(a_dst) + p, trap_plain())

    # Row selection from a real host input: the E-M1 main/sub dials reach the
    # editor as 0x9032/0x9031 with d1 = -detents (a clockwise turn is negative).
    # The stock PEN-F handlers for them synthesise UP/DOWN value events, so the
    # row index +122 never moves without a harness poke.  Redirect both events
    # to this wrapper instead: it turns the dial into h4/h5 (the record's
    # sector-/sector+ row callbacks, relocated) - clockwise = next row - and
    # returns 1.  The row's own UP/DOWN still edits the value.
    h4 = relocate(regions, 0x60CB0AFD)
    h5 = relocate(regions, 0x60CB0F28)
    check(h4 is not None and h5 is not None, "row callbacks are not lifted")

    # Per-row edit: the DOWN/UP callbacks (0x60cb08e5 / 0x60cb0684) each have
    # two edit paths.  The 0x38a == 54..56 path indexes rows from setting 0x447;
    # the fallback (the one a real DOWN/UP takes) does ADD 0x80,a3 - a hard
    # row 1 (0x3a3) whatever +0x7a says.  Replace that ADD with a stub that
    # indexes the row array by the live cursor +0x7a (a3 is the editor here).
    for site_src, cont_src in ((0x60CB09FF, 0x60CB0A03), (0x60CB07B0, 0x60CB07B4)):
        idx_site = relocate(regions, site_src)
        check(idx_site is not None, "row index site %#x is not lifted" % site_src)
        stock = bytes.fromhex("fad38000")
        check(bytes(img[off(idx_site):off(idx_site) + len(stock)]) == stock,
              "row index site %#x differs from stock" % idx_site)
        if len(pool) & 1:
            pool.append(0xFF)
        row_stub = pool_base + len(pool)
        cont = relocate(regions, cont_src)
        check(cont is not None, "row index continuation %#x is not lifted" % cont_src)
        # ADD d0,a3 has no assembler entry (the decoder table names the fields
        # Am/Dn for the Dm,An encoding): move d0 to a1 and use ADD Am,An.
        part = asm(["MOVHU (0x7a,a3),d0", "ASL2 d0", "ADD 124,a3", "MOV d0,a1", "ADD a1,a3"],
                   row_stub)
        pool.extend(part + asm(["JMP 0x%x" % cont], row_stub + len(part)))
        jmp = asm(["JMP 0x%x" % row_stub], idx_site)
        check(len(jmp) == 3, "row index jump is not 3 bytes")
        img[off(idx_site):off(idx_site) + len(jmp)] = jmp
        img[off(idx_site) + len(jmp):off(idx_site) + len(stock)] = b"\xCB"
        print("  row index %#x -> stub %#x indexes rows by editor +0x7a (cont %#x)"
              % (idx_site, row_stub, cont))

    # Host-event adaptation: the E-M1 host sends events the PEN-F editor never
    # sees (0xf805 on open, 0xf835 decide).  Slot 0 goes through a filter that
    # only lets the PEN-F vocabulary (0x9004..0x9017, 0x9031/32, 0xf801/02)
    # reach the lifted dispatcher and returns 0 for everything else.  The dial
    # events (0x9032/0x9031, d1 = -detents) turn into h4/h5 row moves inline.
    # 0x9004 (UP, PEN-F close) is forwarded: the slot-11 wrapper below runs the
    # close chain to completion and returns no continuation (docs 4ar).
    disp = relocate(regions, 0x60C73065)
    wheel_post = (shared or {}).get("wheel_post") if (
        shared and WHEEL_SITE == "init"
        and os.environ.get("CP_WHEEL_POST", "0") != "0") else None
    wheel_teardown = (shared or {}).get("wheel_teardown") if shared else None
    wheel_teardown_ng = (shared or {}).get("wheel_teardown_ng") if shared else None
    # The post stub is a plain function: it clobbers a0/d0 and its mailbox call
    # may clobber more.  The filter continues into the lifted dispatcher with
    # the event's registers, so d2/d3/a2/a3 go through MOVM (the only set the
    # MN10300 MOVM encodes) and a0/d1 through a small local frame.  MOVM does
    # not move SP, so the CALL return address gets a reserved word below the
    # locals (same pattern as the slot-11 wrapper).  CP_WHEEL_TEARDOWN=
    # immediate adds the cmd-2 send right after cmd 1 (the handle does not
    # exist yet, hence the unguarded stub).
    post_calls = [c for c in (wheel_post,
                             wheel_teardown_ng if WHEEL_TEARDOWN == "immediate" else None)
                  if c is not None]
    init_block = (["MOVM [d2,d3,a2,a3],(SP)",
                   "ADD -12,SP",
                   "MOV a0,(4,SP)",
                   "MOV d1,(8,SP)"]
                  + ["CALL 0x%x,[],0" % c for c in post_calls]
                  + ["MOV (4,SP),a0",
                     "MOV (8,SP),d1",
                     "ADD 12,SP",
                     "MOVM (SP),[d2,d3,a2,a3]"]
                  if post_calls else [])
    if len(pool) & 1:
        pool.append(0xFF)
    wrap = pool_base + len(pool)
    pool.extend(asm([
        "CMP.W 0x9008,d0",
        "BNE k_l",
        "JMP.W doleft",
        "k_l:",
        "CMP.W 0x900a,d0",
        "BNE k_r",
        "JMP.W doright",
        "k_r:",
        "CMP.W 0x9004,d0",
        "BCC k_ge",
        "JMP.W ret",
        "k_ge:",
        "CMP.W 0x9017,d0",
        "BHI k_le17",
        "JMP.W dispatch",
        "k_le17:",
        "CMP.W 0x9031,d0",
        "BNE k_d1",
        "JMP.W dodial",
        "k_d1:",
        "CMP.W 0x9032,d0",
        "BNE k_d2",
        "JMP.W dodial",
        "k_d2:",
        "CMP.W 0xf801,d0",
        "BNE k_f1",
        "JMP.W dispatch",
        "k_f1:",
        "CMP.W 0xf802,d0",
        "BNE k_f2",
        "JMP.W dispatch",
        "k_f2:",
        # The E-M1 pending executor initialises a new screen object with 0xf805.
        # PEN-F's bring-up right after construction is 0x900c (OK) to the editor
        # (sent from its own direct-mode chain), so translate the host init event
        # into it; otherwise the editor never runs its entry step on camera.
        "CMP.W 0xf805,d0",
        "BNE k_init",
        "JMP.W enter",
        "k_init:",
        "JMP.W ret",
        "doleft:",
        "ADD -4,SP",
        "CALL %#x,[],0" % h4,
        "ADD 4,SP",
        "MOV 1,d0",
        "RET [],0",
        "doright:",
        "ADD -4,SP",
        "CALL %#x,[],0" % h5,
        "ADD 4,SP",
        "MOV 1,d0",
        "RET [],0",
        "dodial:",
        "MOVM [d3],(SP)",
        "MOV d1,d3",
        "loop:",
        "CMP 0,d3",
        "BEQ done",
        "BGT prev",
        "ADD -4,SP",
        "CALL %#x,[],0" % h5,
        "ADD 4,SP",
        "INC d3",
        "BRA loop",
        "prev:",
        "ADD -4,SP",
        "CALL %#x,[],0" % h4,
        "ADD 4,SP",
        "ADD -1,d3",
        "BRA loop",
        "done:",
        "MOV 1,d0",
        "RET [d3],4",
        "ret:",
        "CLR d0",
        "RET [],0",
        "dispatch:",
        "JMP 0x%x" % disp,
        "enter:",
        *init_block,
        *(("MOV.W 0x900c,d0", "JMP 0x%x" % disp) if INIT_TRANSLATE else ("BRA ret",)),
    ], wrap))
    print("  host filter %#x: dial 0x9031/32 and LEFT/RIGHT 0x9008/0a -> h4 %#x h5 %#x" % (wrap, h4, h5))

    # The hook must not catch the viewer factory's other users: the pending 0x1b
    # executor calls it for every direct-mode record (WB, drive, ...).  A gate
    # checks the request word the factory itself reads (MOVHU (a0),d2 at
    # 0x60cafed1): only 0x13b2, the PEN-F Color Profile id the lifted row setup
    # keys on, goes to the lifted factory; everything else replays the stock
    # prologue and continues at 0x60e46cda.  The entry record carries 0x13b2 in
    # its w2 for this reason (docs/PENF_EDITOR_PORT.md 4ae).
    lifted_factory = relocate(regions, FACTORY)
    bridge_addr = BRIDGE_ADDR
    if shared is not None:
        import patch_color_profile_common as common
        bridge_addr = common.BRIDGE_ADDR
    # Mode -> profile group helper, called from the gate.  Setting 0x6f is the
    # Picture Mode GUI value: 54/55/56 are Color Profile 1/2/3 (docs 4ag).  The
    # stock settings core getter 0x602cb8f4 returns it in d0; its RET frame is
    # [d2,d3,a2,a3],0x14, so each call reserves that frame inside our saved set.
    # Fallbacks: 0x386 when it already reads 1..3, else profile 1.  Returns the
    # group base 0x399 + 12*(n-1) in d0.
    group_fn = None
    if GROUP_ON:
        if len(pool) & 1:
            pool.append(0xFF)
        group_fn = pool_base + len(pool)
        pool.extend(asm([
            "MOVM [d2,d3,a2,a3],(SP)",
            "ADD -20,SP",
            # ONE Color Profile Picture Mode (0x36): the profile group comes
            # from the SCP selector setting 0x386 (0/1 -> Color Profile 1,
            # 2 -> Color Profile 2, 3 -> Color Profile 3).
            "MOV 0x386,d0",
            "CALL 0x602cb8f4,[d2,d3,a2,a3],20",
            "ADD 20,SP",
            "MOV d0,d1",
            "CMP 0,d1",
            "BEQ have_k",
            "ADD -1,d1",
            "CMP 2,d1",
            "BLS have_k",
            "CLR d1",
            "have_k:",
            "MOV d1,d0",
            "ASL 2,d0",
            "MOV d0,d2",
            "ASL 1,d0",
            "ADD d2,d0",
            "ADD 0x399,d0",
            "MOVM (SP),[d2,d3,a2,a3]",
            "RET [],0",
        ], group_fn))
    if len(pool) & 1:
        pool.append(0xFF)
    gate = pool_base + len(pool)
    rebind_lines = []
    if REBIND_ON:
        rebind_lines = ["MOV %d,a1" % _simm32(BASE_WORD), "MOV d0,(a1)"]
        if REBIND == "bridge":
            rebind_lines += [
                "ADD -0x3a3,d0",
                "MOV d0,a1",
                "MOV %d,a3" % _simm32(bridge_addr),
                "MOVHU (a3),d3",
                "ADD 2,a3",
                "bloop:",
                "MOVHU (a3),d2",
                "MOV d2,d1",
                "ADD -0x3a3,d1",
                "CMP 11,d1",
                "BHI bnext",
                "MOV a1,d1",
                "ADD d2,d1",
                "MOVHU d1,(2,a3)",
                "bnext:",
                "ADD 8,a3",
                "ADD -1,d3",
                "BNE bloop",
            ]
        else:
            # Both models rebind the 12 colour rows: in the 13-row model
            # pair-list entry 0 is the 0x447 selector and entries 1..12 are
            # the colour rows, exactly where pairs+8 points.
            action_dst = next(dst for src, ln, dst in regions if src == 0x60F489C0)
            cb = relocate(regions, 0x60C828B7)
            for i in range(12):
                check(struct.unpack_from("<II", img, off(pairs) + 8 * (i + 1))
                      == (0, 0x3A3 + i), "0x13b2 pair %d is not 0x%x" % (i, 0x3A3 + i))
                check(struct.unpack_from("<HHI", img, off(action_dst) + 8 * (128 + i))
                      == (0x3A3 + i, 0, cb), "row action %d is not the 0x%x row"
                      % (i, 0x3A3 + i))
            rebind_lines += [
                # pair list ids (after the dropped selector row): base..base+11
                "MOV %d,a3" % _simm32(pairs + 8),
                "MOV d0,d3",
                "MOV 12,d1",
                "ploop:",
                "MOVHU d3,(4,a3)",
                "ADD 1,d3",
                "ADD 8,a3",
                "ADD -1,d1",
                "BNE ploop",
                # action-table ids: entries 128..139 (the 0x3a3..0x3ae rows)
                "MOV %d,a3" % _simm32(action_dst + 128 * 8),
                "MOV d0,d3",
                "MOV 12,d1",
                "aloop:",
                "MOVHU d3,(a3)",
                "ADD 1,d3",
                "ADD 8,a3",
                "ADD -1,d1",
                "BNE aloop",
            ]
    if group_fn is None:
        lift_lines = ["JMP %#x" % lifted_factory]
    else:
        lift_lines = [
            # Fully transparent frame: the factory inherits the pending
            # dispatcher's registers (it uses a3 = request as well as a0), so
            # save every register the helper and the rebind touch and restore
            # them before the jump.  MOVM encodes d2/d3/a2/a3; d0/d1/a0/a1 go
            # in the 16-byte local area.
            "MOVM [d2,d3,a2,a3],(SP)",
            "ADD -16,SP",
            "MOV a0,(0,SP)",
            "MOV d0,(4,SP)",
            "MOV d1,(8,SP)",
            "MOV a1,(12,SP)",
            "ADD -4,SP",
            "CALL %#x,[],0" % group_fn,
            "ADD 4,SP",
            *rebind_lines,
            "MOV (0,SP),a0",
            "MOV (4,SP),d0",
            "MOV (8,SP),d1",
            "MOV (12,SP),a1",
            "ADD 16,SP",
            "MOVM (SP),[d2,d3,a2,a3]",
            "JMP %#x" % lifted_factory,
        ]
    gate_code = asm([
        "MOVHU (a0),d2",
        "CMP 0x13b2,d2",
        "BEQ lift",
        # Fast path: d2 != 0x13b2 (non-editor record)
        "MOVM [d2,a2],(SP)",
        "ADD -8,SP",
        "JMP 0x60e46cda",
        "lift:",
        *lift_lines,
    ], gate)
    pool.extend(gate_code)
    # The E-M1 GUI teardown calls the object's vtable slot 11 and treats the
    # pointer it returns in a0 as a continuation, calling it when non-zero.
    # PEN-F's slot 11 (0x60cb03d8) is NOT a destructor: the PEN-F event table
    # 0x60f3b9a0 maps UP 0x9004 to it (0x9006 -> slot 12, 0x9008 -> 13,
    # 0x900a -> 14, 0x900c -> 17, 0x9031/32 -> 16/15), and its body calls the
    # record callback 0 (editor+48), then reads/writes setting 0x1f4.  It is
    # the UP/value-up key handler.  The old wrapper treated it as a close
    # chain and also freed the 13 row objects (+0x60, +0x64, row) and cleared
    # +0x78; the row objects are owned by the editor/settings context, which
    # frees them again on teardown (lab: the same heap blocks are freed twice
    # and a later DOWN traps).  The wrapper now only runs the PEN-F handler and
    # clears a0 so the host takes its own teardown branch and frees the editor
    # exactly once.
    vt_lift = relocate(regions, 0x60F6EDA0)
    check(vt_lift is not None, "editor vtable was not lifted")
    slot0 = struct.unpack_from("<I", img, off(vt_lift))[0]
    check(slot0 == disp, "editor vtable slot0 is not the lifted dispatcher (%#x)" % slot0)
    slot11 = struct.unpack_from("<I", img, off(vt_lift) + 44)[0]
    if len(pool) & 1:
        pool.append(0xFF)
    w11 = pool_base + len(pool)
    # MOVM keeps the host's callee-saved registers (the host uses a3 after the
    # slot call and would free whatever the wrapper left there - a double free).
    # The CALL's return address is stored at the current SP, which is where MOVM
    # saved a3 (the lowest word): without a local reserve the call overwrites
    # the saved a3 and the wrapper returns the return address as a3 (lab: the
    # host then loads (32,a3) from a misaligned stub address, trap 3).
    # This is also the editor's exit path (the host GUI teardown calls slot 11):
    # the C3D teardown (cmd 2) runs first, while the wheel's OSD layer handle
    # 0x625a5bfc is still non-zero, releasing the layer the state-4 init holds.
    # The host teardown (0x60e705ab) calls slot 11 with d0 = *(request) = the
    # editor, i.e. d0 == a0.  PEN-F slot 11 is the UP/value-up key handler: its
    # record callback 0 sends UP 0x9004 and then OK 0x900c to the selected row,
    # so running it on teardown decremented the last edit by one (MENU after
    # DOWN+UP left 0x3a3 = -1).  A real key dispatch arrives with d0 = the event
    # code (0x9004..0x9017), never the object pointer, so only the handler call
    # is skipped for the host's destructor-style call.
    td_calls = ([wheel_teardown] if WHEEL_TEARDOWN == "exit" and wheel_teardown else [])
    pool.extend(asm([
        "MOVM [d2,d3,a2,a3],(SP)",
        *([x for c in td_calls for x in
           ("ADD -12,SP", "MOV a0,(4,SP)", "MOV d0,(8,SP)",
            "CALL 0x%x,[],0" % c,
            "MOV (4,SP),a0", "MOV (8,SP),d0", "ADD 12,SP")]),
        "MOV a0,d1",
        "CMP d1,d0",
        "BEQ skip_up",
        "ADD -4,SP",
        "CALL %#x,[],0" % relocate(regions, 0x60CB03D8),
        "ADD 4,SP",
        "skip_up:",
        "MOV 0,a0",
        "RET [d2,d3,a2,a3],16",
    ], w11))
    # Row vtable 0x60f49c00 slots 5-7 hold PEN-F stubs that lie outside every
    # lifted region: 0x60c72f02 CLR d0; RETF, 0x60c72f06 CLR d0; RETF and
    # 0x60c72f0a MOV 0,a0; RETF.  Left unrelocated they would run whatever the
    # E-M1 III has at those addresses under a PEN-F caller.  Give them
    # equivalent local stubs instead (latent before, faithful now).
    row_vt = next(dst for src, ln, dst in regions if src == 0x60F49C00)
    stale = struct.unpack_from("<3I", img, off(row_vt) + 20)
    check(stale == (0x60C72F02, 0x60C72F06, 0x60C72F0A),
          "row vtable slots 5-7 differ from stock: %s" % (stale,))
    zero_retf = pool_alloc(bytes((0x00, 0xDE, 0x00, 0x00)))      # CLR d0; RETF
    a0_retf = pool_alloc(bytes((0x90, 0x00, 0xDE, 0x00)))        # MOV 0,a0; RETF
    struct.pack_into("<3I", img, off(row_vt) + 20, zero_retf, zero_retf, a0_retf)
    bad = img[off(pool_base):off(pool_base) + len(pool)]
    check(not pool or set(bad) == {0xFF},
          "trap area %#x is not free: %s" % (pool_base, bad[:48].hex()))
    if shared is None:
        check(SHIM_BASE >= pool_base + len(pool),
              "shim base %#x overlaps the stub pool (ends %#x)" % (SHIM_BASE, pool_base + len(pool)))
        check(set(img[off(SHIM_BASE):off(SHIM_BASE) + len(shim_all)]) == {0xFF}, "shim area is not free")
        check(set(img[off(BRIDGE_ADDR):off(BRIDGE_ADDR) + len(bridge)]) == {0xFF}, "bridge area is not free")
        img[off(SHIM_BASE):off(SHIM_BASE) + len(shim_all)] = shim_all
        img[off(BRIDGE_ADDR):off(BRIDGE_ADDR) + len(bridge)] = bridge
        check(set(img[off(OAPI_BASE):off(OAPI_BASE) + len(oapi)]) == {0xFF}, "OlyApi stub area is not free")
        img[off(OAPI_BASE):off(OAPI_BASE) + len(oapi)] = oapi
    img[off(pool_base):off(pool_base) + len(pool)] = pool
    hook_at = 0x60E46CD5          # pending 0x1b factory: jump to the gate
    hook = b"\xDC" + struct.pack("<I", (gate - hook_at) & 0xFFFFFFFF)
    check(img[off(hook_at):off(hook_at) + len(hook)] == bytes.fromhex("cfa0f8fef8"),
          "viewer factory prologue differs from stock")
    img[off(hook_at):off(hook_at) + len(hook)] = hook
    left, fixed = [], 0
    while True:
        left = []
        for _, ln, dst in regions[:len(CODE_REGIONS)]:
            for q in range(0, ln - 3):
                v = struct.unpack_from("<I", img, off(dst) + q)[0]
                r = relocate(regions, v)
                if r is not None:
                    left.append((dst + q, v))
        if not left:
            break
        for a, v in left:
            struct.pack_into("<I", img, off(a), relocate(regions, v))
            fixed += 1
        check(fixed < 0x400, "relocation does not converge")
    # The E-M1 pending executor calls the constructed object's vtable[0] with event
    # 0xf805; the vocabulary filter returns 0 for it, and for PEN-F events it
    # jumps to the lifted dispatcher.
    struct.pack_into("<I", img, off(vt_lift), wrap)
    struct.pack_into("<I", img, off(vt_lift) + 44, w11)
    print("  editor vtable %#x slot0 -> filter %#x (dispatcher %#x), slot11 %#x -> %#x"
          % (vt_lift, wrap, disp, slot11, w11))
    print("  residual pointer fixups: %d" % fixed)
    grp = ("group helper %#x, base word %#x" % (group_fn, BASE_WORD) if group_fn
           else "no group rebind (CP_GROUP=0)")
    print("  hook at %#x: jmp gate %#x (%s) -> lifted factory %#x"
          % (hook_at, gate, grp, lifted_factory))
    print("  lifted %#x bytes of code + %d data regions to %#x"
          % (sum(l for _, l in CODE_REGIONS), len(SRC_DATA), DEST))
    print("  lifted factory at %#x; %d shim(s), %d trap stub(s) for %d unmapped target(s)"
          % (relocate(regions, FACTORY), len(shims), len(traps), len(unmapped)))
    print("  shims: " + " ".join("%#x->%#x" % (k, v) for k, v in sorted(shims.items())))
    print("  unmapped targets: " + " ".join("%#x" % x for x in sorted(unmapped)))
    print("  unshifted base fields: " + (" ".join("%#x:%#x" % x for x in sorted(unshifted)) or "none"))
    print("  short 16-bit branches: " + (" ".join("%#x->%#x" % (p, n) for p, n in short) or "none"))
    print("  unmapped data pointers: " + (" ".join("%#x" % x for x in sorted(unmapped_data)) or "none"))
    return modcore.rebuild_main(main, bytes(img))


def main(argv):
    if len(argv) < 3 or "--stage" not in argv:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    stage = argv[argv.index("--stage") + 1]
    check(stage in ("rows", "tri"), "unknown stage %r" % stage)
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    if stage == "rows":
        plains[0] = patch_rows(plains[0])
    else:
        check("--donor" in argv, "--stage tri needs --donor PEN-F.BIN")
        dblocks = olyfw.unpack_blocks(olyfw.read(argv[argv.index("--donor") + 1]))
        plains[0] = patch_tri(plains[0], (dblocks[0]["plain"], dblocks[1]["plain"]))
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))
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
