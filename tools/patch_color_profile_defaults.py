#!/usr/bin/env python3
"""
patch_color_profile_defaults.py - Color Profile preset -> active sync for the E-M1 Mark III 1.6.

  python3 tools/patch_color_profile_defaults.py IN.BIN OUT.BIN [--onoff] [--no-entry]
                                                                 [--version 0x1600]

IN.BIN must be the official OLY_E_139_1600_0000_0000.BIN (checked with
modcore.verify_stock).  OUT.BIN is the same container with hooks in main-block
code and one stub in main-block 0xff padding.

Why
---
Color Profile has three 12-value presets (0x399..0x3bc -> property 0xf6fa[0..35])
and a 12-value "active" mirror (0x38d..0x398 -> property 0xf6ea[0..11]) that the
still path actually renders: the snapshot filler 0x602c2b34 copies 0xf6ea[0..11]
to snapshot +0x65ec.., and the imgpro builder 0x60418d51 copies their low bytes
to +0x15a2 ("chColorCreator2Saturation[0..11]") when the picture mode is 11.
No stock code copies 0xf6fa -> 0xf6ea and the select 0x386 does not touch the
mirror, so the image keeps whatever the mirror holds (0 after a factory reset,
or whatever the H&S per-mode patch left in the same 0x38d-0x398 slots).

What the patch does
-------------------
* property-writer hook 0x6005fc0a: every settings write reaches it as
  (d0 = property, d1 = index, a0 = base, a1 = value).  When 0xf6b1[0] (the
  property of select 0x386) is written, the stub first copies the selected
  preset into the mirror, then replays the 7 stock bytes and returns into
  the stock function at 0x6005fc11.  (A hook on the outer setter
  0x602ca855 does not fire: a lab trace of SET:0x386=2 shows 0 hits there
  and 33 at the property writer.)
  idx = sel < 2 ? 0 : (sel == 2 ? 1 : 2), matching the live-view packer
  0x609ec185 (sel 2 reads SET2, sel 3 SET3, 0/1 SET1); then
  0x38d+i = 0x399+idx*12+i for i = 0..11.
* getter hook 0x602ca6a5 (optional, --no-entry drops it): one-shot entry sync.
  When 0x386 is read and the mirror is still all zero (never written since
  power-up), the same copy runs, so opening any screen that shows the profile
  fills the mirror.  The guard is the mirror content, not a separate flag: it
  syncs only while 0xf6ea[0..11] are all zero, so any non-zero mirror - a
  preset copied by the write path, a user edit, the H&S patch - is left alone.
  (The helper returns 1 only for a genuine all-zero mirror and 0 otherwise,
  including when the property cannot be resolved.)  This is what keeps it from
  overwriting edits of 0x38d..0x398 (the 13-row viewer binds its rows there).
  Known conflict: this hook is at the same address as
  tools/patch_profile_creator.py's getter hook (0x602ca6a5), so the two
  patches cannot be stacked - the second one refuses the modified site.
* --onoff also forces MODE_COLORTONE_COLOR_CREATOR_2_SET1..3_ONOFF
  (0x40e..0x410 -> property 0xf911[0..2]) to 1 at every sync.  The stock
  default of the three settings is already 1 (lab), so this only matters if
  something turned them off.

No firmware call is made from the stub: properties are resolved directly in
the descriptor table 0xa26a3dc8 ({u16 key, u16 count, u32 data} at
(id >> 4) * 8, key and data validated) and read/written with plain loads and
stores - the call-free style docs/HS_PER_MODE.md says is the camera-safe one on
this body.  Every hook site is byte-checked against stock and the tool refuses
anything else.

Lab-verified 2026-12-21 (OM-Emu E139, nvram off): SET:0x386 = 1/2/3/0 with
presets 1/2/3 = {3,-2}/{4,5}/{-1,2} gives 0x38d,0x38e = {3,-2}/{4,5}/{-1,2}/{3,-2};
the one-shot entry sync fills the mirror from preset 1 on the first 0x386 get
and does not re-sync once the mirror is non-zero; --onoff restores
0x40e..0x410 to 1 after they were zeroed; MENU/OK navigation is unchanged.
Not camera-tested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import modcore  # noqa: E402

BASE = 0x60021020
STUB = 0x600D7B00                  # main-block 0xff padding, free in stock and in the other tools
PROP_SITE = 0x6005FC0A           # property writer: d0 = property, d1 = index, a0 = base, a1 = value
PROP_STOCK = bytes.fromhex("9786831e92f1d8")
PROP_BACK = 0x6005FC11          # first instruction after the 7-byte prologue
GET_SITE = 0x602CA6A5           # settings get API: d0 = setting id -> d0 = value
GET_STOCK = bytes.fromhex("1ccd4e12f014")
GET_STUB = STUB + 0x32          # .Lget_hook inside the stub (checked below)

# Assembled at 0x600d7b00 with mn10300-elf-as from the source at the bottom of
# this file; the last two bytes are onoff_flag (patched by --onoff).
STUB_HEX = (
    "fccfb1f60000acc91fa500c91bf8fef046044308470cf1d5cdcb00000059045c085d0cf8fe"
    "109786831e92f1d8dce480f8fff8fee842044a084e0c4b104f141cfac88603c910cd250000"
    "00a500c807cd6000000058045a085b0c5e105f14f8fe18dd933d1f00f014df0004cf20fccd"
    "eaf60000f1e4f8c504f8c103fcdcc83d6aa2f164f064fcc9eaf60000c91df82804ba00c816"
    "040cf48ef2112b02af18c4f8a500c9068501ca048500ce20df0000cf20fccdb1f60000f1e4"
    "f8c504f8c103fcdcc83d6aa2f164f064fcc9b1f60000c805ccd000f82004b000c905ccc600"
    "04f494ca04cf2087fccdeaf60000f1e4f8c504f8c103fcdcc83d6aa2f164f064fcc9eaf600"
    "00c805cc9b00f82404b500c905cc9100fccdfaf60000f1e4f8c504f8c103fcdcc83d6aa2f1"
    "64f064fcc9faf60000c970f82804ba00c8698da502c40ea502c8068502ca078501ca030487"
    "f8c104f8c303edf1e40487f153f4bef4f52902a518c4f5fcdca67c0d60f06caf00c833fccd"
    "11f90000f1e4f8c504f8c103fcdcc83d6aa2f164f064fcc911f90000c913f82004b000c80c"
    "8f0104f47444a503c4fbce20df00000000")
STUB_BYTES = bytes.fromhex(STUB_HEX)
ONOFF_FLAG = STUB + len(STUB_BYTES) - 2


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def jmp(site, target):
    return b"\xdc" + struct.pack("<I", (target - site) & 0xFFFFFFFF)


def patch(main, onoff, entry):
    img = bytearray(modcore.runtime_image(main))
    g = GET_STUB - STUB
    check(STUB_BYTES[g:g + 3] == bytes.fromhex("f8fee8"),
          "the stub does not hold .Lget_hook at %#x" % GET_STUB)
    stub = bytearray(STUB_BYTES)
    struct.pack_into("<H", stub, len(stub) - 2, 1 if onoff else 0)
    check(set(img[off(STUB):off(STUB) + len(stub)]) == {0xFF},
          "stub area %#x..%#x is not free" % (STUB, STUB + len(stub)))
    img[off(STUB):off(STUB) + len(stub)] = stub
    sites = [(PROP_SITE, PROP_STOCK, STUB)]
    if entry:
        sites.append((GET_SITE, GET_STOCK, GET_STUB))
    for site, stock, target in sites:
        check(bytes(img[off(site):off(site) + len(stock)]) == stock,
              "hook site %#x differs from stock" % site)
        img[off(site):off(site) + 5] = jmp(site, target)
    print("  stub  %#x..%#x (%d bytes, onoff_flag %#x = %d)"
          % (STUB, STUB + len(stub), len(stub), ONOFF_FLAG, 1 if onoff else 0))
    print("  hook  %#x -> %#x  property 0xf6b1 (0x386) written: preset -> 0x38d..0x398"
          % (PROP_SITE, STUB))
    if entry:
        print("  hook  %#x -> %#x  one-shot entry sync on get(0x386)" % (GET_SITE, GET_STUB))
    return modcore.rebuild_main(main, bytes(img))


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    onoff = "--onoff" in argv
    entry = "--no-entry" not in argv
    check(len(args) >= 2, "usage: %s IN.BIN OUT.BIN [--onoff] [--no-entry]" % sys.argv[0])
    src, dst = args[0], args[1]
    fw = olyfw.read(src)
    try:
        modcore.verify_stock(fw)
    except modcore.BuildError as e:
        sys.exit("refusing to patch: %s" % e)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch(blocks[0]["plain"], onoff, entry)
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
    print("wrote %s  sha256 %s  (not camera-tested)" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


# ------------------------------------------------ Stub source (assembled at 0x600d7b00)
#
# getcore = 0x602cb8f4, propback = 0x6005fc11 (linker symbols)
#
# .Lprop_hook:                     # 0x6005fc0a's first 5 bytes replaced by jmp .Lprop_hook
#   mov 0xf6b1,d3 ; cmp d3,d0 ; bne .Lprop_replay
#   cmp 0,d1 ; bne .Lprop_replay
#   add -16,sp                    # word at (0,sp) is the call scratch: the call
#   mov d1,(4,sp)                 # below writes its return address there
#   mov a0,(8,sp) ; mov a1,(12,sp)
#   mov a1,d1 ; call .Lsync_sel,[],0       # select = the value being written
#   mov (4,sp),d1 ; mov (8,sp),a0 ; mov (12,sp),a1 ; add 16,sp
# .Lprop_replay:                   # the 7 stock bytes of 0x6005fc0a
#   mov a1,a3 ; mov d1,d2 ; mov d0,d3 ; exthu d2 ; mov a0,a2 ; mov a2,d0
#   jmp 0x6005fc11
#
# .Lget_hook:                      # 0x602ca6a5's first 5 bytes replaced by jmp .Lget_hook
#   add -24,sp ; mov d0,(4,sp) ; mov d2,(8,sp) ; mov d3,(12,sp)
#   mov a2,(16,sp) ; mov a3,(20,sp)
#   exthu d0 ; cmp 0x386,d0 ; bne .Lget_restore
#   call .Lactive_is_zero,[],0 ; cmp 0,d1 ; beq .Lget_restore
#   call .Lsync,[],0
# .Lget_restore:
#   mov (4,sp),d0 ; mov (8,sp),d2 ; mov (12,sp),d3 ; mov (16,sp),a2 ; mov (20,sp),a3
#   add 24,sp ; call getcore,[d2,d3,a2,a3],20 ; ret [],4
#
# .Lactive_is_zero:                # d1 = 1 only when 0xf6ea[0..11] are all zero
#   movm [a2],(sp) ; resolve 0xf6ea (key check, data != 0) ; loop or-ing movhu (d3,a2)
#   cmp 0,d1 ; bne bail ; mov 1,d1 ; bra ret     # zero -> 1
#   bail: mov 0,d1                              # non-zero OR unresolved -> 0
#   movm (sp),[a2] ; ret [],0
# The caller (get hook) syncs on d1 != 0, so only a genuine all-zero mirror
# triggers the entry copy; a non-zero mirror is never overwritten by a get.
#
# .Lsync:                          # .Lsync_sel: the same with the select given in d1
#   movm [a2],(sp)
#   resolve 0xf6b1 -> a0 ; clr d1 ; movhu (d1,a0),d1 ; bra .Lsel_in
# .Lsync_sel:
#   movm [a2],(sp)
# .Lsel_in:                        # d1 = select
#   mov d1,d3
#   resolve 0xf6ea -> a1 ; resolve 0xf6fa -> a2
#   mov d3,d1 ; idx = sel < 2 ? 0 : (sel == 2 ? 1 : 2) ; a0 = idx*24
#   loop: movhu (d3,a2) -> movhu d3,(d1,a1), d1 = 0,2,..,22, d3 = d1 + idx*24
#   if onoff_flag: resolve 0xf911 -> a0 ; a0[0..2] = 1 (movbu, u8 elements)
#   movm (sp),[a2] ; ret [],0       # preserves d0 (return value) and d2
#
# Descriptor resolve (as docs/HS_PER_MODE.md's --direct stub):
#   d1 = id ; a0 = d1 ; lsr 4,d1 ; asl 3,d1 ; a0 = 0xa26a3dc8 + d1
#   movhu (a0),d1 ; cmp id,d1 ; bne bail ; a0 = (4,a0) ; cmp 0,a0 ; beq bail
#
# Rebuild the stub after an edit (toolchain from patch_aspect.assemble_syms):
#   mn10300-elf-as -o cpd.o cpd.s
#   mn10300-elf-ld -Ttext=0x600d7b00 -e 0x600d7b00 \
#       --defsym=getcore=0x602cb8f4 --defsym=propback=0x6005fc11 -o cpd.elf cpd.o
#   mn10300-elf-objcopy -O binary cpd.elf cpd.bin
