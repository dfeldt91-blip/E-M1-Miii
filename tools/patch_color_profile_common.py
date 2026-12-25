#!/usr/bin/env python3
"""
patch_color_profile_common.py - shared services for the combined Color Profile build.

  python3 tools/patch_color_profile_full.py ...        # the only real user

The host lift (patch_profile_host.py) and the editor lift
(patch_color_profile_editor.py) each carried their own copy of the settings
bridge, the two settings shims, the bridged facade and the OlyApi singleton
stubs.  In one combined image those copies would collide, so this module owns
them once (docs/PENF_EDITOR_PORT.md 4ad):

  0x612e3000  SHIM_GET / SHIM_SET (frames for the PEN-F wrapper call sites)
  0x612e4800  bridge table: u16 count, then 8-byte rows {u16 from, u16 to,
              u16 width, u16 flags} (the combined build moved it off 0x4000 so
              the SCP direct-function list can grow; see patch_color_profile_full.py)
  0x612e5000  OlyApi singleton stub union (vtable + object + getter per
              singleton, frame-correct zero stubs)
  0x612e6000  facade object {u32 vtable}, getter +4, vtable +0x10, stub code
  0x612e6300  dial-less entry stub (patch_profile_entry.py)
  0x612e7000  guarded C3D wheel post stub (camera-only; the guard is lab-checked)
  0x612e7ff0  bridge scratch (the 0x38a value bridge below)
  0x613a0378  C3D rectangle stub (state-4 wheel renderer hook, CP_C3D_RECT)

Bridge flags: 1 = the PEN-F 0x38a read (id of the current Picture Mode
setting) answers 0x36 + the 0x386 preset, remembered in the scratch; 2 = the
id just answered by a flags-1 read answers itself once (the PEN-F child reads
0x38a, then reads the id it got back and compares that result with 54..56).

write_shared() writes the first four and returns the addresses the host and
editor builds need.  Standalone builds (shared=None) keep their own copies and
their historical output byte for byte.

Not camera-tested.
"""
import struct
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mn103"))
import mn103  # noqa: E402

BASE = 0x60021020
DONOR_B0 = 0x60021020
DONOR_B1 = 0x61481020

SHIM_BASE = 0x612E3000
BRIDGE_ADDR = 0x612E4800
OAPI_BASE = 0x612E5000
FACADE_OBJ = 0x612E6000
FACADE_VT = 0x612E6010
# The stub code starts right after the 40-entry vtable (0x6010 + 160 = 0x60b0) so
# the sync helper and all bridged slots share one contiguous 0x250-byte window
# before ENTRY_STUB (0x612e6300).
FACADE_CODE = 0x612E60B0
ENTRY_STUB = 0x612E6300
C3D_POST = 0x612E7000
# C3D cmd 2 (teardown) stubs: guarded (only when the wheel handle is up) for
# the editor exit, unguarded for the immediate cmd 1 + cmd 2 fallback.
C3D_TEARDOWN = 0x612E7100
C3D_TEARDOWN_NG = 0x612E7140
# The C3D cmd-1 payload is a static constant: CPU 1 reads it after the posting
# function returned, so it must not live on the poster's stack.
C3D_PAYLOAD = 0x612E7200
# Minimal C3D rectangle: the Color Profile wheel is state 4 (docs 4v), whose
# renderer 0x60c7cbe8 is called from the state-4 case 0x60c7c378 with CALL
# frame [],0x3c and ends RET [],0x3c (it binds sheet set 3 at 0x60c7cc8b).
# It is replaced by a JMP to a stub that issues one GPU primitive and then
# binds the solid sheet:
#   create 0x61388309(d0=0 type, d1=3, a0=1.0f, a1=0, stack {x, y, 0xfff})
#   submit 0x613883d5(d0=handle, d1=4 vertices, a0=&{2, fmt 4},
#                     a1=&{x0,y0, x1,y0, x1,y1, x0,y1})
#   flush  0x61388541()
#   bind   0x60c7e358(0)   (sheet row 0, made solid by patch_profile_pictures)
# The grammar is state 4's own prologue (create/submit/flush through the same
# wrappers) and state 2's renderer 0x60c7c982 (the multi-primitive one):
# create writes its stack args at the caller's (4,8,12,SP) and uses the CALL
# frame [d2,d3,a2,a3],0x24; submit passes the header/vertices pointers in
# a0/a1 with frame [d2,d3,a2,a3],0x1c; flush is CALL [],4; the sheet bind is
# CALL [d2,d3,a2,a3],0x44.  The stub lives at 0x613a0378, a 111752-byte
# all-0xff window in the main plain area just above the GPU wrappers
# (0x613a0378..0x613bb800, stock; no other stage uses 0x613a....).  Blob B's
# C3D tail has no free run at all (checked 0x60c6c000..0x60c90000: no 0xff
# run of 16 bytes), so this window is used instead.  CP_C3D_RECT=0 keeps the
# stock renderer; CP_C3D_RECT_STATE=1 keeps the old state-1 hook
# (0x60c7c979, CALL frame [],4) as the minimal isolation.
C3D_RECT_SITES = {
    # state: (renderer, stock prefix, argument bytes the caller's CALL pops)
    1: (0x60C7C979, bytes.fromhex("00cdde19f044df0004"), 4),
    4: (0x60C7CBE8, bytes.fromhex("00420442082cff0f420c008503"
                                 "fcdc0000803f9500dd0cb77000"), 0x3C),
}
C3D_RECT_STATE = int(os.environ.get(
    "CP_C3D_RECT_STATE", os.environ.get("CP_WHEEL_STATE", "4")), 0)
if C3D_RECT_STATE not in C3D_RECT_SITES:
    raise SystemExit("CP_C3D_RECT_STATE must be 1 or 4")
C3D_RECT_SITE, C3D_RECT_STOCK, C3D_RECT_ARGS = C3D_RECT_SITES[C3D_RECT_STATE]
C3D_RECT_STUB = 0x613A0378
C3D_RECT = os.environ.get("CP_C3D_RECT", "1") != "0"
# The frame is 256x256x4 on IMG2 (olympus-firmware-notes c3d-gpu.md: the draw
# buffers are 256x256x4, shown at (432,112)); c3d_exe cmd 1 reads the EGL
# surface size from the payload at +12 width / +14 height
# (0x60c7c334/0x60c7c337 MOVHU (12,a3)/(14,a3) -> 0x60c7c6f7).
C3D_WHEEL_W = C3D_WHEEL_H = 0x100
# The rectangle: 0x20..0x60 in both axes, 0xfff depth (the state-2 values).
C3D_RECT_ASM = [
    "MOVM [d2,d3,a2,a3],(SP)",
    "ADD -0x44,SP",
    # create primitive
    "CLR d0",
    "MOV 3,d1",
    "MOV 0x3f800000,a0",
    "MOV 0,a1",
    "CLR d0",
    "MOV d0,(4,SP)",
    "MOV d0,(8,SP)",
    "MOV 0xfff,d0",
    "MOV d0,(12,SP)",
    "CALL 0x61388309,[d2,d3,a2,a3],36",
    "MOV d0,(0,SP)",                      # handle
    # submit: header {2, 4} at (16,SP), 4 xy vertices at (32,SP)
    "MOV SP,a2",
    "ADD 16,a2",
    "MOV 2,d1",
    "MOVBU d1,(16,SP)",
    "MOV 4,d1",
    "MOVBU d1,(17,SP)",
    "MOV SP,a0",
    "MOV a0,d2",
    "ADD 32,d2",
    "MOV 0x20,d0",
    "MOV d0,(32,SP)",
    "MOV d0,(36,SP)",
    "MOV 0x60,d0",
    "MOV d0,(40,SP)",
    "MOV d0,(48,SP)",
    "MOV d0,(52,SP)",
    "MOV d0,(60,SP)",
    "MOV 0x20,d0",
    "MOV d0,(44,SP)",
    "MOV d0,(56,SP)",
    "MOV 4,d1",
    "MOV a2,a0",
    "MOV d2,a1",
    "MOV (0,SP),d0",
    "CALL 0x613883d5,[d2,d3,a2,a3],28",
    # flush
    "CALL 0x61388541,[],4",
    # bind the solid sheet (row 0)
    "CLR d0",
    "CALL 0x60c7e358,[d2,d3,a2,a3],68",
    "ADD 0x44,SP",
    "MOVM (SP),[d2,d3,a2,a3]",
    "RET [],%d" % C3D_RECT_ARGS,
]
# CP_WHEEL_SEND=try builds the post with a timeout-0 mailbox send instead of
# the stock builder 0x60c7efde, which hardcodes timeout -1 (wait forever).
# Lab evidence (E139): both sends still write the CPU 1 doorbell
# (0x60054009), i.e. timeout 0 does not avoid the scheduler handoff that
# froze the camera when the post ran inside the OSD draw (0x173d, state-1
# payload).  It is kept as an isolation switch, not as a cure.
WHEEL_SEND = os.environ.get("CP_WHEEL_SEND", "block")
# One word for the 0x38a value bridge: get(0x38a) writes 0x36+preset here and
# returns it; the next get of that id returns it once more (the PEN-F child
# reads 0x38a, then reads the id it got back, and compares the result to 54..
# 56).  0x7fff is the empty marker.
BRIDGE_SCRATCH = 0x612E7FF0
BRIDGE_EMPTY = 0x7FFF

# Boot-built runtime property table (4096 entries {u16 key, u16 count, u32 data},
# entry (id >> 4) * 8): the same table tools/patch_color_profile_defaults.py and the
# editor's sync helper resolve directly (call-free).
PROP_TABLE = 0xA26A3DC8


def _simm32(v):
    """A 32-bit address as the signed immediate the MOV imm32 encoder range-checks."""
    return v - (1 << 32) if v >= (1 << 31) else v


# After a row value write the 12 row values are copied into the active mirror the
# image path reads, as a sector rotation: row r edits preset index j = 9 + r
# (r = 1..12, the rows are bound to 0xf6fa[10..21]) and active[j mod 12] = preset[j].
# No stock code syncs 0xf6fa -> 0xf6ea (docs/PENF_EDITOR_PORT.md 4cd); the still path
# reads only the mirror.  The rotation is a bijection (j = 10..21 covers every
# residue mod 12 once), so every row reaches exactly one mirror slot; the observed
# row 1 -> active[10] (0x397) fixes active[10] = preset[10] and the ring model
# (PEN-F object +48 = 12 sector values, +122 = current sector) gives the rest.  It
# replaces the selector-group copy (0x38d+i = 0x399+idx*12+i, idx from 0x386), which
# only let rows 1-2 reach the mirror at selector 0/1, rows 3-12 at selector 2 and no
# row at selector 3.  The 0x386 selector no longer gates the copy: the rows always
# edit the same 12 preset entries, so selector-aware row bindings would have to
# rebuild the lifted row action table at runtime (and the E-M1 legal-value cache
# only registers the preset group, docs 4y5), while the rotation is call-free.
# The helper is called from both facade setters (+0, +0x4c) after the engine set.
SYNC_ASM = [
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
    # active[0..9] = preset[12..21]: a1 = active base, a2 = preset base
    "ADD 24,a2",
    "MOV 10,d3",
    "sync_hi:",
    "MOVHU (a2),d1",
    "MOVHU d1,(a1)",
    "ADD 2,a2",
    "ADD 2,a1",
    "ADD -1,d3",
    "BNE sync_hi",
    # active[10..11] = preset[10..11]: a2 = preset+44 -> preset+20, a1 = active+20
    "ADD -24,a2",
    "MOV 2,d3",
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


# Each shim reserves 4 bytes around the engine CALL: the CALL pushes its return
# address at the current SP, which without the reservation is the top of the
# shim's MOVM save area (a3), and the callee's RET hands that address back as a3.
SHIM_GET = bytes.fromhex("cff0fcdf00402e61f06f2302af00c825f067a1c80823082bffcaf3f86302fcc8ffff0000c80ff8fefcdda5a62c600004f8fe048001cef0df8008")
SHIM_SET = bytes.fromhex("cff0fcdf00402e61f06b2302aa00c81ff06fa3c80823082affcaf3f86302fcc8ffff0000c80ff8fefcdd55a82c60c010f8fe048001cef0dfc00c")

# PEN-F item id -> E-M1 III item id (docs/PENF_EDITOR_PORT.md 4z). 0xffff drops.
BRIDGE = {
    0x004: 0x00E, 0x082: 0x08C, 0x0AA: 0x0B4, 0x1AA: 0x1B3, 0x1D8: 0x1E1,
    # 0x1f4 is PEN-F slot timing, but 0x1fd is AF TARGET SIZE on the E-M1 III - the
    # editor wrote 0x1f40 there on every dial event; dropped (camera reboot suspect).
    0x1F4: 0xFFFF, 0x1FD: 0x206, 0x214: 0x21D, 0x233: 0x23C, 0x239: 0x242,
    0x2AC: 0x492, 0x341: 0x342, 0x447: 0x586, 0x450: 0x58F, 0x219: 0x222,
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
for _i in range(0x3BD, 0x3C7):
    BRIDGE[_i] = _i

# Rows whose mapped id is not passed straight to the E-M1 engine.  flags 1:
# the PEN-F 0x38a read (the id of the current Picture Mode setting) becomes
# 0x36 + the selected preset (0x386, mapped like the live-view packer:
# <2 -> 0, 2 -> 1, 3 -> 2), so the child's 54..56 compare sees the profile.
# flags 2: the id just written by a flags-1 read is answered with itself once
# (the child reads 0x38a, then reads the id it got back; PEN-F 0x38e returns
# the Picture Mode value 54..56, and E-M1 0x36..0x38 are 54..56 in hex).
BRIDGE_FLAGS = {0x38A: 1}
for _i in range(0x36, 0x39):
    BRIDGE_FLAGS[_i] = 2

# OlyApi singleton union: getter -> (PEN-F vtable, highest slot, special slots).
# A special slot maps slot -> value in d0 (or (value, True) to also store it at
# (a1), the container ctor's slot +4).  Every other slot is a frame-correct
# zero stub: CLR d0; MOV 0,a0; RET [],args (args from the real method's frame).
OAPI_SPEC = {
    0x607369EA: (0x609A48B8, 0x2C0, {0x08: 5}),          # OlyApiShooting (slot 0x2c0: part draw)
    0x606F9214: (0x60982438, 0x000, {0x00: 1}),          # OlyApiModeCheck
    0x60726F04: (0x609A33E8, 0x038, {}),                 # OlyApiBackGroundCtrl
    0x606F5D80: (0x609821A0, 0x16C, {0x14: 5}),          # OlyApiCameraCommon
    0x60BB5033: (0x60DC3A5C, 0x074, {}),                 # GUI caller singleton
    0x606F9FAC: (None, 0, {0x04: (2, True)}),            # container ctor misc
    # Part-draw singleton: slot 0 starts an async operation and returns its
    # state (the caller branches on 2/4), slot 0x48 continues it.  Without a
    # mapping the trap left a0 unchanged, so the caller read the widget's
    # vtable and re-entered the widget draw (infinite recursion).  Slot 0
    # answers 2 (the caller's default path) and 0x48 is a zero stub.
    0x606F88B1: (0x609823C4, 0x48, {0x00: 2}),
}


def check(cond, msg):
    if not cond:
        raise SystemExit("refusing to patch: " + msg)


def write_shared(img, donor, asm):
    """Write the shared services into IMG (a runtime image bytearray).

    DONOR is (main, resource) of the PEN-F 3.1 firmware; ASM is the editor
    tool's small MN10300 assembler (tools/patch_color_profile_editor.py:asm).
    Returns {"facade_getter", "shims": {PEN-F fn: addr}, "oapi": {getter: addr}}.
    """
    off = lambda a: a - BASE  # noqa: E731
    dmain, dres = donor

    def dget(addr, n):
        if DONOR_B1 <= addr < DONOR_B1 + len(dres):
            o = addr - DONOR_B1
            return dres[o:o + n]
        o = addr - DONOR_B0
        check(0 <= o and o + n <= len(dmain), "donor read outside the block at %#x" % addr)
        return dmain[o:o + n]

    # ---- bridge table -----------------------------------------------------
    bridge = (struct.pack("<H", len(BRIDGE)) +
              b"".join(struct.pack("<HHHH", k, v, 4, BRIDGE_FLAGS.get(k, 0))
                       for k, v in sorted(BRIDGE.items())))
    check(2 + 8 * len(BRIDGE) <= 0x1000, "bridge table exceeds its page")
    check(set(img[off(BRIDGE_ADDR):off(BRIDGE_ADDR) + len(bridge)]) == {0xFF},
          "bridge area %#x is not free" % BRIDGE_ADDR)
    img[off(BRIDGE_ADDR):off(BRIDGE_ADDR) + len(bridge)] = bridge
    check(set(img[off(BRIDGE_SCRATCH):off(BRIDGE_SCRATCH) + 4]) == {0xFF},
          "bridge scratch %#x is not free" % BRIDGE_SCRATCH)
    struct.pack_into("<I", img, off(BRIDGE_SCRATCH), BRIDGE_EMPTY)


    # ---- shims ------------------------------------------------------------
    def fix_shim(template, base, callee):
        s = bytearray(template)
        pos = s.find(struct.pack("<I", callee))
        check(pos >= 0, "shim call to %#x not found" % callee)
        struct.pack_into("<I", s, pos, (callee - (base + pos - 1)) & 0xFFFFFFFF)
        return bytes(s)

    shim_all = fix_shim(SHIM_GET, SHIM_BASE, 0x602CA6A5) + \
        fix_shim(SHIM_SET, SHIM_BASE + len(SHIM_GET), 0x602CA855)
    check(set(img[off(SHIM_BASE):off(SHIM_BASE) + len(shim_all)]) == {0xFF},
          "shim area %#x is not free" % SHIM_BASE)
    img[off(SHIM_BASE):off(SHIM_BASE) + len(shim_all)] = shim_all
    shims = {0x60D13BE2: SHIM_BASE, 0x60D13BBB: SHIM_BASE + len(SHIM_GET)}

    # ---- bridged facade ---------------------------------------------------
    getter = FACADE_OBJ + 4
    # The preset -> active sync sits first at FACADE_CODE so the setter stubs can
    # call it while they are assembled; the generic slot follows it.
    sync_code = asm(SYNC_ASM, FACADE_CODE)
    stubs_blob = bytearray(sync_code)
    if len(stubs_blob) & 1:
        stubs_blob.append(0xFF)
    generic = FACADE_CODE + len(stubs_blob)
    stubs_blob.extend(asm(["CLR d0", "RET [],0"], generic))
    fvtable = [generic] * 40
    facade_stubs = {}
    obj_and_getter = (struct.pack("<I", FACADE_VT) +
                      asm(["MOV 0x%x,a0" % FACADE_OBJ, "RET [],4"], getter))

    def add_stub(slot, lines):
        if len(stubs_blob) & 1:
            stubs_blob.append(0xFF)
        org = FACADE_CODE + len(stubs_blob)
        fvtable[slot // 4] = org
        code = asm(lines, org)
        facade_stubs[slot] = (org, code)
        stubs_blob.extend(code)

    # +8 get: d0 = id, a1 = caller's buffer.  The engine get returns the value
    # in d0; the buffer is saved in a local because the engine clobbers a1/a2.
    # Bridge rows with flags 1/2 are the PEN-F 0x38a -> Picture Mode value
    # bridge (see BRIDGE_FLAGS): no engine call, the value is computed here.
    add_stub(0x08, ["MOVM [d2,d3,a2,a3],(SP)", "ADD -4,SP", "MOV a1,(0,SP)",
                    "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d3", "ADD 2,a3",
                    "loop:", "MOVHU (a3),d2", "CMP d0,d2", "BEQ found",
                    "ADD 8,a3", "ADD -1,d3", "BNE loop",
                    "drop:", "MOV (0,SP),a1", "CLR d0", "MOV d0,(a1)",
                    "RET [d2,d3,a2,a3],20",
                    "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                    "MOVHU (6,a3),d1", "CMP 0,d1", "BNE special",
                    "normal:", "ADD -4,SP",
                    "CALL 0x602ca6a5,[],4",
                    "ADD 4,SP",
                    "MOV (0,SP),a1", "MOV d0,(a1)", "CLR d0",
                    "RET [d2,d3,a2,a3],20",
                    "special:", "CMP 1,d1", "BEQ profile",
                    # flags 2: answer the id a flags-1 get just returned, once.
                    "MOV 0x%x,d2" % BRIDGE_SCRATCH,
                    "CMP d2,d0", "BNE normal",
                    "CMP 0x%x,d2" % BRIDGE_EMPTY, "BEQ normal",
                    "MOV 0x%x,d1" % BRIDGE_EMPTY,
                    "MOV d1,(0x%x)" % BRIDGE_SCRATCH,
                    "MOV (0,SP),a1", "MOV d0,(a1)", "CLR d0",
                    "RET [d2,d3,a2,a3],20",
                    # flags 1: 0x36 + preset from 0x386.
                    "profile:", "MOV 0x386,d0",
                    "ADD -4,SP",
                    "CALL 0x602ca6a5,[],4",
                    "ADD 4,SP",
                    "CLR d1",
                    "CMP 1,d0", "BLE sel0",
                    "INC d1",
                    "CMP 2,d0", "BEQ sel_done",
                    "INC d1",
                    "sel0:", "sel_done:",
                    "ADD 0x36,d1",
                    "MOV d1,(0x%x)" % BRIDGE_SCRATCH,
                    "MOV (0,SP),a1", "MOV d1,(a1)", "CLR d0",
                    "RET [d2,d3,a2,a3],20"])
    # +0 set: d0 = id, d1 = mode, a1 = value (the PEN-F slot takes it in a1).
    add_stub(0x00, ["MOVM [d2,d3,a2,a3],(SP)",
                    "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d3", "ADD 2,a3",
                    "loop:", "MOVHU (a3),d2", "CMP d0,d2", "BEQ found",
                    "ADD 8,a3", "ADD -1,d3", "BNE loop",
                    "drop:", "CLR d0", "RET [d2,d3,a2,a3],16",
                    "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                    "CMP 0x586,d0", "BEQ drop",
                    "MOV a1,d1",
                    "ADD -4,SP",
                    "CALL 0x602ca855,[d2,d3],16",
                    "ADD 4,SP",
                    # preset -> active mirror (d0 preserved by the helper)
                    "ADD -4,SP",
                    "CALL 0x%x,[],0" % FACADE_CODE,
                    "ADD 4,SP",
                    "RET [d2,d3,a2,a3],16"])
    # +0x4c second setter (d0 = id, d1 = value).
    add_stub(0x4C, ["MOVM [d2,d3,a2,a3],(SP)",
                    "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d3", "ADD 2,a3",
                    "loop:", "MOVHU (a3),d2", "CMP d0,d2", "BEQ found",
                    "ADD 8,a3", "ADD -1,d3", "BNE loop",
                    "drop:", "CLR d0", "RET [d2,d3,a2,a3],16",
                    "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                    "CMP 0x586,d0", "BEQ drop",
                    "ADD -4,SP",
                    "CALL 0x602ca855,[d2,d3],16",
                    "ADD 4,SP",
                    "ADD -4,SP",
                    "CALL 0x%x,[],0" % FACADE_CODE,
                    "ADD 4,SP",
                    "RET [d2,d3,a2,a3],16"])
    # +0x18 value count.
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
    # +0x1c legal value at index (buffer at (4,SP) after MOVM + the local word).
    add_stub(0x1C, ["MOVM [d2,d3,a2,a3],(SP)", "ADD -8,SP",
                    "MOV d1,d3", "CLR d1", "MOV d1,(4,SP)",
                    "MOV 0x%x,a3" % BRIDGE_ADDR, "MOVHU (a3),d2", "ADD 2,a3",
                    "loop:", "MOVHU (a3),d1", "CMP d0,d1", "BEQ found",
                    "ADD 8,a3", "ADD -1,d2", "BNE loop",
                    "drop:", "MOV -1,d0", "BRA out",
                    "found:", "MOVHU (2,a3),d0", "CMP 0x7fff,d0", "BHI drop",
                    "MOV d3,d1", "MOV SP,a1", "ADD 4,a1",
                    "CALL 0x608d587f,[d2,d3,a2],16",
                    "CMP 0,d0", "BNE ok", "MOV -1,d0", "BRA out",
                    "ok:", "MOV (4,SP),d0",
                    "out:", "ADD 8,SP", "RET [d2,d3,a2,a3],16"])
    # +0x24 "is this value legal for the row id": 1 iff 0x602ca813(id,0,value)==0.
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
    check(facade_end <= ENTRY_STUB and
          set(img[off(FACADE_OBJ):off(facade_end)]) == {0xFF},
          "facade area is not free (stub blob %d bytes ends %#x, vtable ends %#x)"
          % (len(stubs_blob), FACADE_CODE + len(stubs_blob), FACADE_VT + len(vt)))
    img[off(FACADE_OBJ):off(FACADE_OBJ) + len(obj_and_getter)] = obj_and_getter
    img[off(FACADE_VT):off(FACADE_VT) + len(vt)] = vt
    img[off(FACADE_CODE):off(FACADE_CODE) + len(stubs_blob)] = stubs_blob

    # Byte-exact re-read: the sync is where the vtable's callers expect it, its
    # property-table and property-id immediates are the intended ones, and both
    # setter slots really call it after the engine set.
    check(bytes(img[off(FACADE_CODE):off(FACADE_CODE) + len(sync_code)]) == sync_code,
          "facade sync did not reach the image")
    check(struct.pack("<I", PROP_TABLE) in sync_code,
          "facade sync does not carry the property table address")
    for pid in (0xF6EA, 0xF6FA):
        check(struct.pack("<I", pid) in sync_code or struct.pack("<H", pid) in sync_code,
              "facade sync does not carry property id %#x" % pid)
    for slot in (0x00, 0x4C):
        org, code = facade_stubs[slot]
        check(any(code[i] == 0xCD and
                  org + i + struct.unpack_from("<h", code, i + 1)[0] == FACADE_CODE
                  for i in range(len(code) - 4)),
              "facade setter +%#x does not call the sync" % slot)

    # ---- OlyApi singleton union ------------------------------------------
    oapi = bytearray()

    def oalloc(data, align=4):
        while len(oapi) % align:
            oapi.append(0xFF)
        a = OAPI_BASE + len(oapi)
        oapi.extend(data)
        return a

    generic = oalloc(bytes.fromhex("00de"))                       # CLR d0; RETF
    stubs = {}

    def stub(mask, size, value=None, write_a1=False):
        key = (mask, size, value, write_a1)
        if key not in stubs:
            lead = b""
            if value is not None:
                lead += bytes((0x80, value))                        # MOV value,d0
            else:
                lead += bytes((0x00,))                              # CLR d0
            if write_a1:
                lead += bytes((0x61,))                              # MOV d0,(a1)
            lead += bytes((0x90, 0x00))                             # MOV 0,a0
            stubs[key] = oalloc(lead + bytes((0xDF, mask, size)))   # RET [mask],size
        return stubs[key]

    def saved_regs(mask):
        n = sum(1 for bit in (0x80, 0x40, 0x20, 0x10) if mask & bit)
        return n + (7 if mask & 0x08 else 0)

    def frame_args(fn, ret_mask, ret_size):
        """Argument bytes a RET [mask],size frame pops (size - saved - locals)."""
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
                    return None
                return raw[1], raw[2]
            o2 += l2
        return None

    oapi_getters = {}
    for api_getter, (vtab, top, special) in OAPI_SPEC.items():
        if vtab is None:
            entries = [generic, oalloc(bytes.fromhex("800261de0000"))]   # MOV 2,d0; MOV d0,(a1); RETF
        else:
            entries = []
            for slot in range(0, top + 4, 4):
                fn = struct.unpack_from("<I", dget(vtab + slot, 4))[0]
                fr = frame_of(fn)
                sp = special.get(slot)
                value = sp if not isinstance(sp, tuple) else sp[0]
                write_a1 = isinstance(sp, tuple)
                # A stub replaces the method body but not its prologue: it
                # must pop only the argument area (mask 0), or the caller's
                # stack breaks when the call carried no register frame.
                args = frame_args(fn, *fr) if fr else None
                if args is not None:
                    entries.append(stub(0, args, value, write_a1))
                elif value is not None:
                    # No decodable frame: keep the special return value the
                    # caller depends on, popping nothing (the method's own
                    # MOVM/RET pair would net the same).
                    lead = bytes((0x80, value))
                    if write_a1:
                        lead += bytes((0x61,))
                    entries.append(oalloc(lead + bytes.fromhex("de0000")))
                else:
                    entries.append(generic)
        vta = oalloc(b"".join(struct.pack("<I", e) for e in entries))
        obja = oalloc(struct.pack("<I", vta))
        oapi_getters[api_getter] = oalloc(bytes.fromhex("fcdc") + struct.pack("<I", obja) +
                                         bytes.fromhex("df0004"))
    check(set(img[off(OAPI_BASE):off(OAPI_BASE) + len(oapi)]) == {0xFF}, "OlyApi stub area is not free")
    img[off(OAPI_BASE):off(OAPI_BASE) + len(oapi)] = oapi

    # ---- guarded C3D wheel post (camera-only) ----------------------------
    # Posting C3D cmd 1 starts the wheel's state-4 init (the E-M1 wheel module
    # 0x60c7c1ca creates the resource handle 0x625a5bfc there).  The old stub
    # required that handle first, so the first init could never happen, and it
    # passed a 16-byte payload that lived on the posting stack while
    # 0x60c7efde only queues the pointer for CPU 1 (use-after-return).
    # Now the payload is a static constant written below and the post runs on
    # the request edge (the text shim calls it only when the request pointer
    # changed; the class-0x58 factory stub clears LAST_REQ on entry), i.e. once
    # per editor entry - a second flush or a redraw cannot re-init a wheel that
    # is already up.
    #
    # Remaining gap (camera-only, D): this post drives c3d_exe (0x100f)
    # START/END only.  c3d_main's display path is a separate conversation: on
    # E139 c3d_main (0x1002) cmds 1/2 are RETF and cmd 3 is the only
    # draw/display driver (0x60c7f24d dispatch on 0x625a5bf8 -> 0x60c7f337
    # forward to mailbox 0x9c = CPU-0 bridge task 0x43, which drains the
    # display command ring 0x621f27e0 to the display task).  The IMG2 layer
    # setup (DISP_SET_LAYER_CUSTOM 6 with the 256x256 geometry at (432,112)
    # and UPDATE_SCREEN_IMG 18 per flip) is not programmed by the c3d_exe
    # post, so the wheel can draw into its buffer without being shown.
    guard_skip = ("BNE done" if os.environ.get("CP_WHEEL_LAB_GUARD", "0") != "1"
                  else "BEQ done")
    if WHEEL_SEND == "try":
        # Same message as 0x60c7efde builds, but the mailbox send is called
        # with timeout 0 instead of the builder's hardcoded -1 (wait forever).
        # A full C3D queue or a busy C3D task then returns an error instead of
        # blocking this caller forever.  It does NOT remove the CPU 1
        # doorbell/handoff (lab: the doorbell is written either way), so it
        # cannot make a post from inside the OSD draw safe.
        wheel_post = asm([
            "MOV 0x625a5bfc,a0",
            "MOV (a0),d0",
            "CMP 0,d0",
            guard_skip,
            "MOVM [d2,d3,a2,a3],(SP)",
            "MOV 1,d0",
            "MOV 0x%x,a0" % C3D_PAYLOAD,
            "MOV d0,(0xa263553c)",
            "CLR d0",
            "MOV d0,(0xa2635538)",
            "MOV d0,(0xa2635534)",
            "MOV a0,(0xa2635540)",
            "MOV 0xa2635534,d0",
            "MOV d0,(0xa2635524)",
            "MOV 16,d0",
            "MOV d0,(0xa2635528)",
            "MOVHU (0x60041902),d0",
            "MOV 0xa2635524,a0",
            "EXTH d0",
            "CLR d1",
            "CALL 0x600514ac,[d2,d3,a2,a3],48",
            "RET [d2,d3,a2,a3],0",
            "done:",
            "CLR d0",
            "RET [],0",
        ], C3D_POST)
    else:
        wheel_post = asm(([
            "MOV 0x625a5bfc,a0",
            "MOV (a0),d0",
            "CMP 0,d0",
            # The handle is created by the state-4 init this post starts:
            # requiring it would block the first init.  Only skip when the
            # wheel is already up (a second init would reset/leak it).  The
            # lab cannot service the C3D doorbell, so its regression build
            # keeps the old guard (CP_WHEEL_LAB_GUARD=1) and never posts.
            guard_skip,
            "MOV 1,d0",
            "MOV 0x%x,a0" % C3D_PAYLOAD,
            "CALL 0x60c7efde,[d2],20",
            "done:",
            "CLR d0",
            "RET [],0",
        ]), C3D_POST)
    check(set(img[off(C3D_POST):off(C3D_POST) + len(wheel_post)]) == {0xFF},
          "C3D post stub area is not free")
    img[off(C3D_POST):off(C3D_POST) + len(wheel_post)] = wheel_post
    # CP_WHEEL_STATE=1 builds the same post with the state-1 (single-sheet)
    # renderer instead of state 4: a camera isolation for "send/handoff" vs
    # "state-4 init".
    wheel_state = int(os.environ.get("CP_WHEEL_STATE", "4"), 0)
    payload = struct.pack("<4I", wheel_state, 0, 0,
                          (C3D_WHEEL_H << 16) | C3D_WHEEL_W)   # state, 256x256
    check(set(img[off(C3D_PAYLOAD):off(C3D_PAYLOAD) + len(payload)]) == {0xFF},
          "C3D payload area is not free")
    img[off(C3D_PAYLOAD):off(C3D_PAYLOAD) + len(payload)] = payload

    # ---- C3D teardown (cmd 2) -------------------------------------------
    # State-4 init takes OSD layer 0x700000 and stores its handle at
    # 0x625a5bfc; only cmd 2 (0x60c7c3a8 -> 0x6040c298(handle)) releases it,
    # clearing 0x625a5bfc/0x625a5bf8.  Without it the layer stays held and the
    # UI waits on it forever once C3D has it (docs 4bs).  The guarded stub is
    # called on the editor exit (slot-11 wrapper), the unguarded one right
    # after cmd 1 in the CP_WHEEL_TEARDOWN=immediate fallback (the handle is
    # created only when C3D processes cmd 1, so it cannot be tested there).
    teardown_mode = os.environ.get("CP_WHEEL_TEARDOWN", "exit")
    lab_guard = os.environ.get("CP_WHEEL_LAB_GUARD", "0") == "1"
    wheel_teardown = wheel_teardown_ng = None
    if teardown_mode != "0":
        guarded = (["BRA tddone"] if lab_guard else
                   ["MOV 0x625a5bfc,a0", "MOV (a0),d0", "CMP 0,d0", "BEQ tddone"])
        td = asm(guarded + [
            "MOV 2,d0",
            "MOV 0x%x,a0" % C3D_PAYLOAD,
            "CALL 0x60c7efde,[d2],20",
            "tddone:",
            "CLR d0",
            "RET [],0",
        ], C3D_TEARDOWN)
        ng = asm((["BRA ngdone"] if lab_guard else []) + [
            "MOV 2,d0",
            "MOV 0x%x,a0" % C3D_PAYLOAD,
            "CALL 0x60c7efde,[d2],20",
            "ngdone:",
            "CLR d0",
            "RET [],0",
        ], C3D_TEARDOWN_NG)
        for addr, code in ((C3D_TEARDOWN, td), (C3D_TEARDOWN_NG, ng)):
            check(set(img[off(addr):off(addr) + len(code)]) == {0xFF},
                  "C3D teardown stub area %#x is not free" % addr)
            img[off(addr):off(addr) + len(code)] = code
        wheel_teardown, wheel_teardown_ng = C3D_TEARDOWN, C3D_TEARDOWN_NG

    # ---- minimal C3D rectangle renderer --------------------------------
    # Hooked at the state-1 renderer (byte-checked stock), so cmd 1 with
    # state 1 (CP_WHEEL_STATE=1) draws one GPU primitive instead of only
    # binding sheet 0.  The stub's RET [],4 matches the trampoline's
    # CALL 0x60c7c979,[],4.
    if C3D_RECT:
        so = off(C3D_RECT_SITE)
        check(img[so:so + len(C3D_RECT_STOCK)] == C3D_RECT_STOCK,
              "C3D state-1 renderer at %#x does not hold the stock bytes" % C3D_RECT_SITE)
        rect = asm(C3D_RECT_ASM, C3D_RECT_STUB)
        ro = off(C3D_RECT_STUB)
        check(set(img[ro:ro + len(rect)]) == {0xFF},
              "C3D rectangle stub area %#x is not free" % C3D_RECT_STUB)
        img[ro:ro + len(rect)] = rect
        jmp = bytes((0xDC,)) + struct.pack("<I", (C3D_RECT_STUB - C3D_RECT_SITE) & 0xFFFFFFFF)
        img[so:so + len(jmp)] = jmp
        img[so + len(jmp):so + len(C3D_RECT_STOCK)] = b"\x00" * (len(C3D_RECT_STOCK) - len(jmp))
        check(img[so:so + len(C3D_RECT_STOCK)] ==
              jmp + b"\x00" * (len(C3D_RECT_STOCK) - len(jmp)),
              "C3D rectangle hook did not reach the image")

    return {"facade_getter": getter, "shims": shims, "oapi": oapi_getters,
            "wheel_post": C3D_POST, "wheel_teardown": wheel_teardown,
            "wheel_teardown_ng": wheel_teardown_ng}
