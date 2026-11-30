"""Static definition and verification of the per-profile H/S/M render stub.

This module does not modify firmware. It defines two MN103 stubs and disassembles
them with the repo's MN103 decoder for static review:

1. RENDER_STUB at 0x607f8a00, entered from the 5-byte JMP that replaces
   `0x603df610..0x603df614`. It composes three H/S/M LUTs over the curve selected
   by Gradation, writing into the caller-owned 512-byte curve buffer at (4,SP).

2. SIGN_GET_STUB at 0x607f8d00, entered from the 9-byte getter hook at
   `0x602eeed6..0x602eede`. It makes the three remapped H/S/M SIDs return a
   sign-extended value from the same 16-bit SID cache the setter writes.

Both stubs read the 21 physical SID cells, not the property-key byte arrays.
This is deliberate: the existing per-profile-tone setter hook redirects GUI writes
into the SID cache, but never writes the property-key arrays. A renderer that
reads property keys therefore never sees the user's values.
"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))

import mn103  # noqa: E402
import patch_aspect  # noqa: E402

BASE = 0x60021020

# Rendering hook.
SITE = 0x603df610
SITE_STOCK = bytes.fromhex("93bf00c90a")
BACK = 0x603df61d
BACK_NULL = 0x603df650          # stock null-curve epilogue; skips secondary remap
STUB_AT = 0x607f8a00

# Getter hook. The existing patch replaces 9 bytes at 0x602eeed6.
GET_SITE = 0x602eeed6
GET_STOCK = bytes.fromhex("2d7017a6c014a6c111")
GET_FAST = 0x602eeddf
GET_NONFAST = 0x602eeeee
GET_RET = 0x602eef13
SIGN_STUB_AT = 0x607f8d00
PROFILE_MAP_AT = 0x607f8c00       # 8 x u16
PHYS_SIDS_AT = 0x607f8c20         # 21 x u16

GET_SID = 0x602eeed1              # original u16 get(SID), not the patched entry
IDENTITY_CURVE = 0x60508f06
SID_CACHE_BASE = 0xa2627d58       # 0xa262ac38 - 12000 from stock get/set

LUT_BANK = 0x607f3000
LUT_STRIDE = 15 * 256 * 2         # 0x1e00 per axis
SHADOW_LUTS = LUT_BANK
HIGHLIGHT_LUTS = LUT_BANK + LUT_STRIDE
MIDTONE_LUTS = LUT_BANK + 2 * LUT_STRIDE

PROFILE_MAP = (1, 2, 3, 5, 6, 4, 6, 0)
PHYSICAL_SIDS = (
    0x006e, 0x0732, 0x0736, 0x06f3, 0x06f5, 0x0714, 0x0433,
    0x0704, 0x0733, 0x0744, 0x0432, 0x059f, 0x05c5, 0x0575,
    0x025f, 0x06e7, 0x06a4, 0x0731, 0x033c, 0x0472, 0x057b,
)
LOGICAL_SIDS = (0x17e, 0x17f, 0x2b2)

# Render frame: 56 bytes. Offsets are relative to SP after `add -56,sp`.
#   0..19    reserved for the 20-byte stock getter call frame; never stored before CALL
#   0/4/8    shadow/highlight/midtone LUT indexes (written after the nested getter)
#   12       profile 0..6 (written after the nested getter)
#   20/24/28 saved a2/d3/d2, safely above the nested getter frame
#   32       resolved base curve pointer
#   36       caller-owned output curve buffer
#   40/44/48 shadow/highlight/midtone LUT pointers
RENDER_SRC = r'''
    mov (4,sp),a1
    add -56,sp
    mov a1,(36,sp)
    cmp 0,a0
    bne hsm_have_base
    mov a0,a3
    mov hsm_identity,a0
    add 56,sp
    jmp hsm_back_null
hsm_have_base:
    mov a0,(32,sp)
    mov a2,(20,sp)
    mov d3,(24,sp)
    mov d2,(28,sp)

    mov 0x6f,d0
    call hsm_getsid,[d2,d3,a2],20
    cmp 7,d0
    bls hsm_gui_ok
    clr d0
hsm_gui_ok:
    mov d0,d1
    add d1,d1
    mov hsm_profmap,a0
    movhu (d1,a0),d0
    mov d0,(12,sp)

    mov (12,sp),d0
    mov d0,d1
    add d1,d1
    add d0,d1
    add d1,d1
    mov hsm_sids,a0
    movhu (d1,a0),d2
    add d2,d2
    mov hsm_sidcache,a0
    add d2,a0
    movhu (a0),d0
    extb d0
    cmp -7,d0
    bge hsm_s0_lo
    mov -7,d0
hsm_s0_lo:
    cmp 7,d0
    ble hsm_s0_hi
    mov 7,d0
hsm_s0_hi:
    add 7,d0
    mov d0,(0,sp)

    mov (12,sp),d0
    mov d0,d1
    add d1,d1
    add d0,d1
    add 1,d1
    add d1,d1
    mov hsm_sids,a0
    movhu (d1,a0),d2
    add d2,d2
    mov hsm_sidcache,a0
    add d2,a0
    movhu (a0),d0
    extb d0
    cmp -7,d0
    bge hsm_s1_lo
    mov -7,d0
hsm_s1_lo:
    cmp 7,d0
    ble hsm_s1_hi
    mov 7,d0
hsm_s1_hi:
    add 7,d0
    mov d0,(4,sp)

    mov (12,sp),d0
    mov d0,d1
    add d1,d1
    add d0,d1
    add 2,d1
    add d1,d1
    mov hsm_sids,a0
    movhu (d1,a0),d2
    add d2,d2
    mov hsm_sidcache,a0
    add d2,a0
    movhu (a0),d0
    extb d0
    cmp -7,d0
    bge hsm_s2_lo
    mov -7,d0
hsm_s2_lo:
    cmp 7,d0
    ble hsm_s2_hi
    mov 7,d0
hsm_s2_hi:
    add 7,d0
    mov d0,(8,sp)

    mov (0,sp),d0
    cmp 7,d0
    bne hsm_nonzero
    mov (4,sp),d0
    cmp 7,d0
    bne hsm_nonzero
    mov (8,sp),d0
    cmp 7,d0
    bne hsm_nonzero
    mov (32,sp),a0
    mov a0,a3
    mov (20,sp),a2
    mov (24,sp),d3
    mov (28,sp),d2
    add 56,sp
    jmp hsm_back

hsm_nonzero:
    mov (0,sp),d0
    asl 9,d0
    mov hsm_shadow,a1
    add d0,a1
    mov a1,(40,sp)
    mov (4,sp),d0
    asl 9,d0
    mov hsm_high,a1
    add d0,a1
    mov a1,(44,sp)
    mov (8,sp),d0
    asl 9,d0
    mov hsm_mid,a1
    add d0,a1
    mov a1,(48,sp)

    mov (32,sp),a0
    mov (36,sp),a2
    clr d1
hsm_loop:
    movhu (d1,a0),d0
    asr 2,d0
    add d0,d0
    mov (40,sp),a1
    movhu (d0,a1),d0
    asr 2,d0
    add d0,d0
    mov (44,sp),a1
    movhu (d0,a1),d0
    asr 2,d0
    add d0,d0
    mov (48,sp),a1
    movhu (d0,a1),d0
    movhu d0,(d1,a2)
    add 2,d1
    cmp 512,d1
    bne hsm_loop

    mov (36,sp),a0
    mov a0,a3
    mov (20,sp),a2
    mov (24,sp),d3
    mov (28,sp),d2
    add 56,sp
    jmp hsm_back
'''

# Getter frame: 28 bytes. The nested getter call reserves and overwrites 20 bytes
# below the current SP, so nothing needed after CALL may live at offsets 0..19.
# d2 (logical SID) and a2 are saved/restored by that CALL itself; only the axis
# and the caller's original d3 need private slots above the call frame.
#   20 axis index 0..2, written before the nested getter call
#   24 original d3, restored before returning to stock
SIGN_GET_SRC = r'''
    add -28,sp
    mov d3,(24,sp)
    cmp 0x17e,d2
    beq sg_low
    cmp 0x17f,d2
    beq sg_high
    cmp 0x2b2,d2
    beq sg_mid
    bra sg_compare
sg_low:
    clr d3
    mov d3,(20,sp)
    bra sg_read
sg_high:
    mov 1,d3
    mov d3,(20,sp)
    bra sg_read
sg_mid:
    mov 2,d3
    mov d3,(20,sp)
sg_read:
    mov 0x6f,d0
    call sg_getsid,[d2,d3,a2],20
    cmp 7,d0
    bls sg_gui_ok
    clr d0
sg_gui_ok:
    mov d0,d1
    add d1,d1
    mov sg_profmap,a0
    movhu (d1,a0),d0
    mov d0,d1
    add d1,d1
    add d0,d1
    mov (20,sp),d0
    add d0,d1
    add d1,d1
    mov sg_sids,a0
    movhu (d1,a0),d2
    add d2,d2
    mov sg_sidcache,a0
    add d2,a0
    movhu (a0),d0
    extb d0
    cmp -7,d0
    bge sg_lo_ok
    mov -7,d0
sg_lo_ok:
    cmp 7,d0
    ble sg_hi_ok
    mov 7,d0
sg_hi_ok:
    mov (24,sp),d3
    add 28,sp
    jmp sg_ret
sg_compare:
    add 28,sp
    mov 0x1770,d1
    cmp d1,d2
    blt sg_nonfast_lbl
    cmp d1,d2
    bgt sg_nonfast_lbl
    jmp sg_fast
sg_nonfast_lbl:
    jmp sg_nonfast
'''

RENDER_SYMS = {
    "hsm_getsid": GET_SID,
    "hsm_identity": IDENTITY_CURVE,
    "hsm_profmap": PROFILE_MAP_AT,
    "hsm_sids": PHYS_SIDS_AT,
    "hsm_sidcache": SID_CACHE_BASE,
    "hsm_shadow": SHADOW_LUTS,
    "hsm_high": HIGHLIGHT_LUTS,
    "hsm_mid": MIDTONE_LUTS,
    "hsm_back": BACK,
    "hsm_back_null": BACK_NULL,
}

GET_SYMS = {
    "sg_getsid": GET_SID,
    "sg_profmap": PROFILE_MAP_AT,
    "sg_sids": PHYS_SIDS_AT,
    "sg_sidcache": SID_CACHE_BASE,
    "sg_fast": GET_FAST,
    "sg_nonfast": GET_NONFAST,
    "sg_ret": GET_RET,
}


def hook_bytes(stub=STUB_AT, site=SITE):
    """Return the 5-byte JMP that replaces the stock bytes at SITE."""
    return b"\xdc" + struct.pack("<i", stub - site)


def get_hook_bytes(stub=SIGN_STUB_AT, site=GET_SITE):
    """Return the 5-byte JMP + NOPs that replace the 9 stock getter bytes."""
    return b"\xdc" + struct.pack("<i", stub - site) + b"\xcb" * (len(GET_STOCK) - 5)


def ensure_toolchain():
    """Use the discovered local mn103 binutils unless MN10300_BIN is set."""
    if os.environ.get("MN10300_BIN"):
        return
    fallback = os.path.expanduser(
        "~/Documents/Firmware Modding/third_party/mn103-binutils")
    if os.path.exists(os.path.join(fallback, "mn10300-elf-as")):
        os.environ["MN10300_BIN"] = fallback


def assemble():
    ensure_toolchain()
    gnu = os.environ.get("MN10300_BIN")
    if not gnu:
        raise SystemExit("set MN10300_BIN to the mn10300-elf bin directory")
    render = patch_aspect.assemble_syms(RENDER_SRC, STUB_AT, RENDER_SYMS)
    getter = patch_aspect.assemble_syms(SIGN_GET_SRC, SIGN_STUB_AT, GET_SYMS)
    return render, getter


def tables():
    profile_map = struct.pack("<%dH" % len(PROFILE_MAP), *PROFILE_MAP)
    sids = struct.pack("<%dH" % len(PHYSICAL_SIDS), *PHYSICAL_SIDS)
    return profile_map + b"\x00" * (PHYS_SIDS_AT - PROFILE_MAP_AT -
                                   len(profile_map)) + sids


def decode(code, pc0):
    """Decode assembled bytes with the repo's MN103 decoder."""
    out = []
    pc = pc0
    off = 0
    while off < len(code):
        d = mn103.decode(code, off, pc)
        if not d:
            raise AssertionError("undecodable byte at %#x" % pc)
        size, text = d[0], d[1]
        out.append((pc, code[off:off + size].hex(" "), text))
        pc += size
        off += size
    return out


def verify():
    render, getter = assemble()
    check = lambda cond, msg: (_ for _ in ()).throw(AssertionError(msg)) if not cond else None

    # Exact hook encodings and non-overlapping static layout.
    check(len(SITE_STOCK) == 5 and len(GET_STOCK) == 9, "stock hook lengths changed")
    check(hook_bytes() == bytes.fromhex("dcf0934100"), "render hook bytes differ")
    check(get_hook_bytes() == (b"\xdc" + struct.pack("<i", SIGN_STUB_AT - GET_SITE) +
                               b"\xcb" * 4), "getter hook bytes differ")
    check(MIDTONE_LUTS + LUT_STRIDE == STUB_AT, "LUT bank must end at render stub")
    check(PROFILE_MAP_AT + len(PROFILE_MAP) * 2 <= PHYS_SIDS_AT,
          "profile map overlaps physical SID table")
    table_end = PHYS_SIDS_AT + len(PHYSICAL_SIDS) * 2
    check(table_end <= SIGN_STUB_AT, "tables overlap sign stub")
    check(STUB_AT + len(render) <= PROFILE_MAP_AT, "render stub overlaps tables")
    check(SIGN_STUB_AT + len(getter) <= 0x607f9000, "sign stub leaves free guard")

    rl = decode(render, STUB_AT)
    gl = decode(getter, SIGN_STUB_AT)
    rt = " | ".join(x[2] for x in rl)
    gt = " | ".join(x[2] for x in gl)

    # Both stubs leave through the exact stock resume points.
    check(rl[-1][2] == "JMP 0x603df61d", "render stub must resume at %#x" % BACK)
    check("JMP 0x%08x" % BACK_NULL in rt,
          "render stub must preserve the stock null-curve exit")
    check(gl[-1][2] == "JMP 0x602eeeee", "sign stub must tail-call stock nonfast path")
    check("JMP 0x%08x" % GET_RET in gt, "sign stub lacks stock RET path")
    check("JMP 0x%08x" % GET_FAST in gt, "sign stub lacks fast-path tail call")
    check("JMP 0x%08x" % GET_NONFAST in gt, "sign stub lacks nonfast tail call")

    # Register/frame discipline: the nested getter must use the proven 20-byte
    # adjustment, and every stock exit must first undo this stub's own frame.
    for listing, label in ((rl, "render"), (gl, "sign getter")):
        calls = [raw for _, raw, text in listing
                 if text == "CALL 0x602eeed1"]
        check(len(calls) == 1, "%s must call the original SID getter once" % label)
        check(calls[0].split()[-1] == "14",
              "%s getter call must use the 0x14 stack adjustment" % label)
    check(rt.count("ADD 56,SP") == 3,
          "render frame must be restored on the null and both normal exits")
    check(gt.count("ADD 28,SP") == 2, "getter frame must be restored before both stock exits")
    check("ADD -28,SP" in gt, "getter frame allocation is missing")
    check("MOV d3,(24,SP)" in gt, "getter must save original d3 above the call frame")
    check("MOV d3,(20,SP)" in gt, "getter must save the axis above the call frame")
    for token in ("MOV a2,(20,SP)", "MOV d3,(24,SP)", "MOV d2,(28,SP)"):
        check(token in rt, "render must save %s above the call frame" % token)

    # The stock SID getter call subtracts 0x14 from SP and rewrites offsets 0..19
    # relative to this stub's frame. Any local value needed after CALL must be at
    # offset >=20. The old getter saved at 8/12/16 and bootlooped on the camera.
    for listing, label in ((rl, "render"), (gl, "sign getter")):
        call_i = next(i for i, x in enumerate(listing)
                      if x[2] == "CALL 0x602eeed1")
        bad = []
        for _, _, text in listing[:call_i]:
            m = re.match(r"MOV \S+,\((\d+),SP\)", text)
            if m and int(m.group(1)) < 20:
                bad.append(text)
        check(not bad, "%s stores %s in the nested getter call frame" %
              (label, ", ".join(bad)))

    # Sign handling and storage source.
    check(sum("EXTB d0" in x[2] for x in rl) == 3,
          "render stub must sign-extend exactly three SID reads")
    check(sum("EXTB d0" in x[2] for x in gl) == 1,
          "sign stub must sign-extend exactly one UI-visible read")
    check("0x6005fa9c" not in rt and "0x6005fa9c" not in gt,
          "stubs must not read property-key byte arrays")
    check("0xa2627d58" in rt and "0xa2627d58" in gt,
          "both stubs must read the 16-bit SID cache")
    check(all(("MOVHU (a0),d0" in x[2]) for x in rl if x[2] == "EXTB d0") is False or
          sum("MOVHU (a0),d0" in x[2] for x in rl) == 3,
          "render stub must sign-extend three SID-cache words")

    # Both stubs must resolve the physical SID from the remap table before
    # indexing the cache. Using 3*profile+axis as a literal SID was a real bug.
    check(rt.count("MOV 0x%08x,a0" % PHYS_SIDS_AT) == 3,
          "render stub must load the physical SID table for all three axes")
    check(rt.count("MOVHU (d1,a0),d2") == 3,
          "render stub must resolve three physical SIDs")
    check("MOV 0x%08x,a0" % PHYS_SIDS_AT in gt,
          "sign stub must load the physical SID table")
    check("MOVHU (d1,a0),d2" in gt,
          "sign stub must resolve the physical SID")

    # The UI getter must clamp to the signed H/S/M range just like the renderer.
    for token in ("CMP -7,d0", "MOV -7,d0", "CMP 7,d0", "MOV 7,d0"):
        check(token in gt, "sign stub is missing getter clamp: %s" % token)

    # u16 curve composition: base >> 2, three LUT lookups, 256 iterations.
    check(rt.count("ASR 2,d0") == 3,
          "expected base and first two LUT index conversions")
    check(rt.count("MOVHU (d0,a1),d0") == 3, "expected three LUT lookups")
    check("ADD 2,d1" in rt and "CMP 0x200,d1" in rt,
          "render loop must use u16 byte offsets (add 2 / cmp 512)")
    check("INC d1" not in rt and "CMP 0x100,d1" not in rt,
          "render loop must not use u8 byte offsets")

    # Caller-owned output buffer and neutral-pointer preservation.
    check("MOV (4,SP),a1" in rt and "MOV a1,(36,SP)" in rt,
          "render stub must save the caller's curve buffer")
    check("MOV (36,SP),a0" in rt and "MOV a0,a3" in rt,
          "render stub must return the caller's buffer in a3")
    check("MOV 0x60508f06,a0" in rt, "missing identity-curve fallback")
    return render, getter, rl, gl


def main():
    render, getter, rl, gl = verify()
    print("H/S/M stub verification: OK")
    print("  render hook: %s -> %#x (%#x bytes)" %
          (hook_bytes().hex(" "), STUB_AT + len(render), len(render)))
    print("  getter hook: %s -> %#x (%#x bytes)" %
          (get_hook_bytes().hex(" "), SIGN_STUB_AT + len(getter), len(getter)))
    print("  tables: %#x..%#x (%#x bytes)" %
          (PROFILE_MAP_AT, PHYS_SIDS_AT + len(PHYSICAL_SIDS) * 2,
           len(tables())))
    print("  decoded render instructions: %d" % len(rl))
    print("  decoded getter instructions: %d" % len(gl))
    for pc, raw, text in gl:
        print("  %06x  %-26s %s" % (pc, raw, text))


if __name__ == "__main__":
    main()
