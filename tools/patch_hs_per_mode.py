#!/usr/bin/env python3
"""Per-picture-mode Highlight & Shadow control (EXPERIMENTAL, E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_hs_per_mode.py IN.BIN OUT.BIN [--version 0x1740]

Highlight & Shadow (H&S) is three global settings - MODE_TONE_CONTROL_LOW 0x17e,
MODE_TONE_CONTROL_HIGH 0x17f, MODE_TONE_CONTROL_MIDDLE 0x2b2 (properties
0x3719 / 0x3739 / 0xefc9) - applied on top of every picture mode. This patch
gives every Picture Mode its own H&S values by swapping the live settings on a
Picture Mode change, without touching the image path or the H&S UI:

  1. property setter entry 0x6005fb4d for key 0x9481 (MODE_COLORTONE). The
     12-byte entry (six one-byte MOVs, BTST 0x80000000,d12) becomes
     `call stub,[],0` + 5 NOPs; the stub replays them, saves the current H&S
     values into the old profile's slot and queues the new profile's slot.
  2. the CALL before the setter's RETF, 0x6005fc02, becomes `jmp post`; post
     replays that call and, when a slot was queued, writes LOW/HIGH/MIDDLE
     through the GUI setting API 0x60cb1a73 after the camera's own Picture Mode
     processing (an in-hook write is otherwise overwritten, as the WB mod found).

Per-profile slot (one s16, in the unused settings listed in SLOTS):
  bits 0-3    LOW + 8
  bits 4-7    HIGH + 8
  bits 8-11   MIDDLE + 8
  bits 12-15  0x5 marker (a slot is used only when it reads back with it)
An unset slot restores 0/0/0.

MODE_COLORTONE's property value is the pipeline type, mapped to the 26-list
index by a build-time table. The slot settings are the same hidden Color/Mono
Profile settings the reverted WB-per-profile mod used; the two mods are
mutually exclusive, and enabling Color/Mono Profile or the creative dial may
use them too.

Two stub flavours:
  default   calls the stock property getter and the GUI set/get API (emulator-proven;
            the camera rebooted on every picture-mode change - see docs/HS_PER_MODE.md)
  --direct  no firmware calls at all: resolves the property descriptors itself and
            reads/writes the property data (the camera-safe candidate)
--diag-no-post skips the post hook (bring-up diagnostic only, default flavour).

The --direct flavour is camera-tested (owner, 2026-12-18: works, no reboot);
the call-based flavour rebooted the camera on every picture-mode change.
Emulator-tested in OM-Emu E139. Nothing is flashed by this tool.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
SITE = 0x6005fb4d
# 6 one-byte MOVs (the setter prologue) + BTST 0x80000000,d12
STOCK = bytes.fromhex("97878292f1d9fced00000080")
POST, POST_STOCK, POST_BACK = 0x6005fc02, bytes.fromhex("cd0800f014"), 0x6005fc07
ORIG_CALL = 0x6005fc0a
# Owned area: main-block 0xff padding below the XPAN mod (0x600d2b00).
# Checked 0xff.
STUB, AREA_END = 0x600d2700, 0x600d2b00
GETPROP = 0x6005fa9c          # get(property, index, 0) -> value
GUIGET, GUISET = 0x60cb1b1e, 0x60cb1a73

# one s16 per Picture Mode (shared with the reverted WB-per-profile mod)
SLOTS = [0x38d, 0x38e, 0x38f, 0x390, 0x391, 0x392, 0x393, 0x394,
         0x395, 0x396, 0x397, 0x398, 0x3ce, 0x3d8, 0x3dc, 0x1f3,
         0x433, 0x434, 0x43b, 0x43c, 0x43d, 0x441, 0x442, 0x443,
         0x444, 0x445]
# 0x6f validator list (0x604bc4f4, 26 x 64 B), field +0 = pipeline type
PIPELINES = [7, 1, 2, 3, 4, 5, 6, 8, 10, 9, 100, 101, 102, 103, 104, 105, 106,
             107, 108, 109, 119, 120, 121, 122, 123, 124]

SRC = """
# ---------------- entry hook: set(d0=key, d1=index, a0=base, a1=value)
    cmp 0x9481,d0
    beq slow
    mov a1,a3
    mov d1,d3
    mov d0,d2
    mov a0,a2
    mov a2,d1
    .byte 0xfc,0xed,0x00,0x00,0x00,0x80
    ret [],0
slow:
    add -80,sp
    mov d0,(4,sp)
    mov d1,(8,sp)
    mov d2,(12,sp)
    mov d3,(16,sp)
    mov a0,(20,sp)
    mov a1,(24,sp)
    mov a2,(28,sp)
    mov a3,(32,sp)
    # old picture-mode index
    mov 0x9481,d0
    mov 0,a0
    clr d1
    call getprop,[d2,d3],12
    cmp 128,d0
    bcc replay
    mov p2s_tab,a0
    movbu (d0,a0),d0
    cmp 0xff,d0
    beq replay
    mov d0,(36,sp)
    # new picture-mode index
    mov (24,sp),d1
    cmp 128,d1
    bcc replay
    mov p2s_tab,a0
    movbu (d1,a0),d0
    cmp 0xff,d0
    beq replay
    mov d0,(40,sp)
    mov (36,sp),d1
    cmp d1,d0
    beq replay
    # readiness guard: the H&S property descriptors must be initialized
    # (the settings DB initializes 0x6f before 0x17e/0x17f/0x2b2)
    mov 0x3719,d0
    exthu d0
    asr 4,d0
    asl 3,d0
    mov 0xa26a3dc8,a0
    add d0,a0
    movhu (a0),d1
    cmp 0x3719,d1
    bne replay
    mov (4,a0),a0
    cmp 0,a0
    beq replay
    mov 0x3739,d0
    exthu d0
    asr 4,d0
    asl 3,d0
    mov 0xa26a3dc8,a0
    add d0,a0
    movhu (a0),d1
    cmp 0x3739,d1
    bne replay
    mov (4,a0),a0
    cmp 0,a0
    beq replay
    mov 0xefc9,d0
    exthu d0
    asr 4,d0
    asl 3,d0
    mov 0xa26a3dc8,a0
    add d0,a0
    movhu (a0),d1
    cmp 0xefc9,d1
    bne replay
    mov (4,a0),a0
    cmp 0,a0
    beq replay
    # live H&S: LOW, HIGH, MIDDLE
    mov 0x3719,d0
    mov 0,a0
    clr d1
    call getprop,[d2,d3],12
    mov d0,(44,sp)
    mov 0x3739,d0
    mov 0,a0
    clr d1
    call getprop,[d2,d3],12
    mov d0,(48,sp)
    mov 0xefc9,d0
    mov 0,a0
    clr d1
    call getprop,[d2,d3],12
    mov d0,(52,sp)
    # packed = 0x5000 | MID<<8 | HIGH<<4 | LOW  (each value + 8, 4 bits)
    mov 0x5000,d0
    mov (44,sp),d1
    add 8,d1
    and 0xf,d1
    or d1,d0
    mov (48,sp),d1
    add 8,d1
    and 0xf,d1
    asl 4,d1
    or d1,d0
    mov (52,sp),d1
    add 8,d1
    and 0xf,d1
    asl 8,d1
    or d1,d0
    mov d0,(56,sp)
    # store slot[old]
    mov (36,sp),d1
    add d1,d1
    mov slot_tab,a0
    add d1,a0
    movhu (a0),d0
    mov (56,sp),d1
    call guiset,[d2,a2],20
    # read slot[new]
    mov (40,sp),d1
    add d1,d1
    mov slot_tab,a0
    add d1,a0
    movhu (a0),d0
    call guiget,[d2,a2],24
    mov d0,(60,sp)
    mov 0xf000,d1
    and d1,d0
    cmp 0x5000,d0
    bne unset
    mov (60,sp),d0
    bra queue
unset:
    mov 0x5888,d0
queue:
    mov pending,a0
    movhu d0,(a0)
    mov armed,a0
    mov 1,d0
    movhu d0,(a0)
replay:
    mov (4,sp),d0
    mov (8,sp),d1
    mov (12,sp),d2
    mov (16,sp),d3
    mov (20,sp),a0
    mov (24,sp),a1
    mov (28,sp),a2
    mov (32,sp),a3
    add 80,sp
    mov a1,a3
    mov d1,d3
    mov d0,d2
    mov a0,a2
    mov a2,d1
    .byte 0xfc,0xed,0x00,0x00,0x00,0x80
    ret [],0

# ---------------- post hook: end of every setter call
    .org 0x200
post:
    add -16,sp
    mov d0,(4,sp)
    mov a0,(8,sp)
    mov armed,a0
    movhu (a0),d0
    cmp 0,d0
    bne apply
    mov (4,sp),d0
    mov (8,sp),a0
    add 16,sp
    call orig,[d2,d3,a2,a3],20
    jmp postback
apply:
    clr d0
    movhu d0,(a0)
    mov (4,sp),d0
    mov (8,sp),a0
    add 16,sp
    call orig,[d2,d3,a2,a3],20
    add -64,sp
    mov pending,a0
    movhu (a0),d0
    mov d0,(4,sp)
    # LOW
    mov (4,sp),d1
    and 0xf,d1
    add -8,d1
    mov d1,(8,sp)
    # HIGH
    mov (4,sp),d1
    asr 4,d1
    and 0xf,d1
    add -8,d1
    mov d1,(12,sp)
    # MIDDLE
    mov (4,sp),d1
    asr 8,d1
    and 0xf,d1
    add -8,d1
    mov d1,(16,sp)
    # apply after the stock Picture Mode processing
    mov 0x17e,d0
    mov (8,sp),d1
    call guiset,[d2,a2],20
    mov 0x17f,d0
    mov (12,sp),d1
    call guiset,[d2,a2],20
    mov 0x2b2,d0
    mov (16,sp),d1
    call guiset,[d2,a2],20
    add 64,sp
postback:
    jmp postback_target

    .org 0x300
    .align 2
pending:
    .short 0
armed:
    .short 0
    .align 2
p2s_tab:
    .byte %s
    .align 2
slot_tab:
    .short %s
"""


# Call-free variant (--direct): the stub resolves the property descriptors itself and
# reads/writes the property data, so it never re-enters the settings/GUI stack.
SRC_DIRECT = """
# ---------------- entry hook: set(d0=key, d1=index, a0=base, a1=value)
    cmp 0x9481,d0
    beq slow
replay:
    mov a1,a3
    mov d1,d3
    mov d0,d2
    mov a0,a2
    mov a2,d1
    .byte 0xfc,0xed,0x00,0x00,0x00,0x80
    ret [],0
slow:
    add -48,sp
    mov d0,(4,sp)
    mov d1,(8,sp)
    mov a0,(12,sp)
    mov a1,(16,sp)
    # old picture-mode index
    mov 0x9481,d2
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    movbu (a3),d2
    cmp 128,d2
    bcc slow_replay
    mov p2s_tab,a3
    movbu (d2,a3),d2
    cmp 0xff,d2
    beq slow_replay
    mov d2,(20,sp)
    # new picture-mode index
    mov (16,sp),d2
    cmp 128,d2
    bcc slow_replay
    mov p2s_tab,a3
    movbu (d2,a3),d2
    cmp 0xff,d2
    beq slow_replay
    mov d2,(24,sp)
    mov (20,sp),d3
    cmp d3,d2
    beq slow_replay
    # old slot data pointer: SID -> PROP_MAP {property, index} -> descriptor + index*2
    mov slot_tab,a3
    mov (20,sp),d2
    add d2,d2
    add d2,a3
    movhu (a3),d2
    mov d2,d3
    asl 2,d3
    mov 0x604e4d90,a3
    add d3,a3
    movhu (a3),d2
    movhu (2,a3),d0
    add d0,d0
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    add d0,a3
    mov a3,(28,sp)
    # new slot data pointer
    mov slot_tab,a3
    mov (24,sp),d2
    add d2,d2
    add d2,a3
    movhu (a3),d2
    mov d2,d3
    asl 2,d3
    mov 0x604e4d90,a3
    add d3,a3
    movhu (a3),d2
    movhu (2,a3),d0
    add d0,d0
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    add d0,a3
    mov a3,(32,sp)
    # pack the live values: 0x5000 | MID<<8 | HIGH<<4 | LOW (each + 8)
    mov 0x3719,d2
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    movbu (a3),d2
    extb d2
    add 8,d2
    and 0xf,d2
    mov d2,(40,sp)
    mov 0x3739,d2
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    movbu (a3),d2
    extb d2
    add 8,d2
    and 0xf,d2
    asl 4,d2
    mov (40,sp),d3
    or d3,d2
    mov d2,(40,sp)
    mov 0xefc9,d2
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    movbu (a3),d2
    extb d2
    add 8,d2
    and 0xf,d2
    asl 8,d2
    mov (40,sp),d3
    or d3,d2
    mov 0x5000,d3
    or d3,d2
    # store the old profile's slot
    mov (28,sp),a3
    movhu d2,(a3)
    # load the new profile's slot (unset -> 0/0/0)
    mov (32,sp),a3
    movhu (a3),d2
    mov 0xf000,d3
    and d3,d2
    cmp 0x5000,d2
    bne slow_unset
    mov (32,sp),a3
    movhu (a3),d2
    bra slow_have
slow_unset:
    mov 0x5888,d2
slow_have:
    mov d2,(40,sp)
    # LOW
    mov 0x3719,d2
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    mov (40,sp),d2
    and 0xf,d2
    add -8,d2
    movbu d2,(a3)
    # HIGH
    mov (40,sp),d2
    asr 4,d2
    and 0xf,d2
    add -8,d2
    mov d2,(44,sp)
    mov 0x3739,d2
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    mov (44,sp),d2
    movbu d2,(a3)
    # MIDDLE
    mov (40,sp),d2
    asr 8,d2
    and 0xf,d2
    add -8,d2
    mov d2,(44,sp)
    mov 0xefc9,d2
    call desc,[],0
    cmp 0,d3
    beq slow_replay
    mov (44,sp),d2
    movbu d2,(a3)
slow_replay:
    mov (4,sp),d0
    mov (8,sp),d1
    mov (12,sp),a0
    mov (16,sp),a1
    add 48,sp
    mov a1,a3
    mov d1,d3
    mov d0,d2
    mov a0,a2
    mov a2,d1
    .byte 0xfc,0xed,0x00,0x00,0x00,0x80
    ret [],0

# d2 = property id -> a3 = data pointer, d3 = 1 (found) / 0 (not ready)
desc:
    mov d2,d3
    exthu d3
    asr 4,d3
    asl 3,d3
    mov 0xa26a3dc8,a3
    add d3,a3
    movhu (a3),d3
    cmp d2,d3
    bne desc_miss
    mov (4,a3),a3
    cmp 0,a3
    beq desc_miss
    mov 1,d3
    ret [],0
desc_miss:
    clr d3
    ret [],0

    .org 0x300
    .align 2
p2s_tab:
    .byte %s
    .align 2
slot_tab:
    .short %s
"""


def build_src(direct=False):
    p2s = [0xff] * 128
    for k, p in enumerate(PIPELINES):
        p2s[p] = k
    p2s[0x6a] = 0xff   # Diorama: slot 0x433 is the 1-byte Color Creator setting at an odd address
    tmpl = SRC_DIRECT if direct else SRC
    return tmpl % (",".join(str(v) for v in p2s),
                   ",".join("%#x" % s for s in SLOTS))


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def verify_tables(main):
    rec = {}
    for i in range(0x58e):
        o = 0x604da438 - BASE + i * 20
        sid, _, l1 = struct.unpack_from("<HHI", main, o)
        rec[sid] = l1
    pm = rec[0x6f]
    for k, v in enumerate(PIPELINES):
        got = struct.unpack_from("<I", main, pm - BASE + k * 64)[0]
        if got != v:
            sys.exit("refusing to patch: picture mode %d pipeline %d != %d" % (k, got, v))


def patch(main):
    import patch_aspect
    m = bytearray(main)
    direct = "--direct" in sys.argv
    verify_tables(main)
    check(set(m[off(STUB):off(AREA_END)]) == {0xff}, "stub area not free")
    syms = {"getprop": GETPROP, "guiget": GUIGET, "guiset": GUISET,
            "orig": ORIG_CALL, "postback_target": POST_BACK} if not direct else {}
    stub = patch_aspect.assemble_syms(build_src(direct), STUB, syms)
    check(len(stub) <= AREA_END - STUB, "stub too long (%d)" % len(stub))
    m[off(STUB):off(STUB) + len(stub)] = stub
    call = patch_aspect.assemble_syms("call stub,[],0", SITE, {"stub": STUB})
    check(len(call) == 7 and bytes(m[off(SITE):off(SITE) + 12]) == STOCK, "setter entry differs")
    m[off(SITE):off(SITE) + 12] = call + b"\xcb" * 5
    if not direct and "--diag-no-post" not in sys.argv:
        jmp = patch_aspect.assemble_syms("jmp post", POST, {"post": STUB + 0x200})
        check(len(jmp) == 5 and bytes(m[off(POST):off(POST) + 5]) == POST_STOCK, "setter return path differs")
        m[off(POST):off(POST) + 5] = jmp
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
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
    print("wrote %s  sha256 %s  (EXPERIMENTAL/UNTESTED on a camera)"
          % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
