#!/usr/bin/env python3
"""Custom OSD 12-channel panel + key-translator probe (E-M1 Mark III 1.6, TEST).

  MN10300_BIN=... python3 tools/patch_osd_editor.py IN.BIN OUT.BIN [--version 0x17xx]

DRAW (hook 0x60cfaf21, inside the OSD flush after drawOsdStart and before
drawOsdEnd): while OPEN is 1, a highlight box and one bar per channel
(x 50, y 60 + 26*i, h 20, w 100 + 8*saturation, colour 7, layer 2), widths from
settings 0x399+i through the stock getter.

INPUT probe (hook 0x608d377e, the raw-code -> EV translator prologue): on EVERY
call it sets OPEN = 1 (never clears), preserving d0 and leaving d1 alone, then
runs the stock body.  This proves whether the translator hook runs at all: if
the panel appears after any key press, it does, and the next step is to match
the specific raw codes again.

RAM: 0x600d5c00 OPEN, +4 SEL, +0x10 saved d0 (inside the code-cave region the
existing mods already use).  Not camera-tested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020
DRAW_HOOK = 0x60CFAF21             # CALL gpiDrawOsdBlockCopy inside the OSD flush
DRAW_STOCK = bytes.fromhex("cd7f05f06c")
DRAW_BACK = 0x60CFAF26             # drawOsdEnd call
TRANS_HOOK = 0x608D377E            # key translator prologue: MOVM; ADD -4,SP
TRANS_STOCK = bytes.fromhex("cff0f8fefc")
TRANS_NEXT = 0x608D3783
EV_HOOK = 0x60CF9BB2               # CALL class resolve in the state event processor
EV_STOCK = bytes.fromhex("cd64010000")
EV_BACK = 0x60CF9BB7
STUB = 0x600DC000                 # free 0xff run 0x600d8010-0x600e0000
RECT, COPY, GET, SET = 0x60CFB2A3, 0x60CFB4A0, 0x602CA6A5, 0x602CA855
VINFO = 0x621F009C                # layer 2 buffer 0
VINFO_LIST = [0x621F009C + 16 * k for k in range(4)]
OPEN, SEL = 0x600DCF00, 0x600DCF04   # inside the code-cave region the stub runs from
D_SAVE = OPEN + 0x10


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


DRAW_SRC = r"""
    call copy,[d2,d3,a2,a3],0x6c
    mov (open),d0
    cmp 1,d0
    bne done
    # highlight the selected channel
    add -92,sp
    mov 26,d0
    mov d0,(4,sp)
    mov 5,d0
    mov d0,(8,sp)
    mov 2,d0
    mov d0,(12,sp)
    mov (sel),d1
    mov 26,d0
    mulu d1,d0
    add 56,d0
    mov d0,d1
    mov 40,d0
    mov 260,a1
    mov vinfo,a0
    call rect,[d2,d3,a2,a3],92
    add 92,sp
    # one bar per channel, width from the saturation setting
    clr d2
    mov 60,d3
1:
    add -92,sp
    mov 20,d0
    mov d0,(4,sp)
    mov 7,d0
    mov d0,(8,sp)
    mov 2,d0
    mov d0,(12,sp)
    mov 0x399,d0
    add d2,d0
    call get,[],4
    asl 3,d0
    add 100,d0
    mov d0,a1
    mov 50,d0
    mov d3,d1
    mov vinfo,a0
    call rect,[d2,d3,a2,a3],92
    add 92,sp
    inc d2
    add 26,d3
    cmp 12,d2
    bne 1b
done:
    jmp back
"""

TRANS_SRC = r"""
    .byte 0xcf,0xf0
    add -4,sp
    mov d0,(dsave)
    mov 1,d0
    mov d0,(open)
    mov (dsave),d0
    jmp next
"""


EV_SRC = r"""
    mov d0,(log)
    cmp 0x9006,d0
    beq k_down
    cmp 0x9749,d0
    beq k_down
    cmp 0x9004,d0
    beq k_up
    cmp 0x9008,d0
    beq k_left
    cmp 0x900a,d0
    beq k_right
    cmp 0x900e,d0
    beq k_menu
    cmp 0x9005,d0
    beq k_rel
    cmp 0x9007,d0
    beq k_rel
    cmp 0x9009,d0
    beq k_rel
    cmp 0x900b,d0
    beq k_rel
    cmp 0x900f,d0
    beq k_rel
pass:
    mov (log),d0
    call lookup,[],0
    jmp back
k_rel:
    mov (open),d1
    cmp 0,d1
    beq pass
    jmp mute
k_down:
    mov d0,d2
    mov (open),d1
    cmp 0,d1
    bne kd2
    mov 1,d1
    mov d1,(open)
    clr d1
    mov d1,(sel)
    jmp mute
kd2:
    mov (sel),d1
    cmp 11,d1
    beq mutep
    add 1,d1
    mov d1,(sel)
    jmp mute
k_up:
    mov d0,d2
    mov (open),d1
    cmp 0,d1
    beq mutep
    mov (sel),d1
    cmp 0,d1
    beq mutep
    add -1,d1
    mov d1,(sel)
    jmp mute
k_menu:
    mov d0,d2
    mov (open),d1
    cmp 0,d1
    beq mutep
    clr d1
    mov d1,(open)
    jmp mute
k_right:
    mov 1,d2
    jmp bump
k_left:
    mov -1,d2
bump:
    mov (open),d1
    cmp 0,d1
    beq pass
    mov (sel),d3
    mov 0x399,d0
    add d3,d0
    call get,[],4
    add d2,d0
    cmp 5,d0
    ble 1f
    mov 5,d0
1:
    mov -5,d1
    cmp d1,d0
    bge 2f
    mov d1,d0
2:
    mov d0,d1
    mov (sel),d3
    mov 0x399,d0
    add d3,d0
    call set,[d2,d3],16
    jmp mute
mutep:
    mov d2,d0
    jmp pass
mute:
    mov 0xffff,d0
    jmp pass
"""


def draw(v, x, y, w, h, colour):
    return r"""
    add -92,sp
    mov %d,d0
    mov d0,(4,sp)
    mov %d,d0
    mov d0,(8,sp)
    mov 2,d0
    mov d0,(12,sp)
    mov %d,d0
    mov %d,d1
    mov %d,a1
    mov %#x,a0
    call rect,[d2,d3,a2,a3],92
    add 92,sp
""" % (h, colour, x, y, w, v)


def patch_main(main):
    import modcore
    import patch_aspect
    m = bytearray(modcore.runtime_image(main))
    check(set(m[OPEN - BASE:OPEN - BASE + 0x18]) == {0xff}, "editor RAM words are not free")
    struct.pack_into("<II", m, OPEN - BASE, 1 if "--draw-only" in sys.argv else 0, 0)
    off = DRAW_HOOK - BASE
    check(bytes(m[off:off + len(DRAW_STOCK)]) == DRAW_STOCK,
          "OSD flush call at %#x differs: %s" % (DRAW_HOOK, bytes(m[off:off + len(DRAW_STOCK)]).hex()))
    if "--draw-only" in sys.argv:
        pass
    elif "--event" in sys.argv:
        off3 = EV_HOOK - BASE
        check(bytes(m[off3:off3 + len(EV_STOCK)]) == EV_STOCK,
              "event lookup at %#x differs: %s" % (EV_HOOK, bytes(m[off3:off3 + len(EV_STOCK)]).hex()))
    else:
        off3 = TRANS_HOOK - BASE
        check(bytes(m[off3:off3 + len(TRANS_STOCK)]) == TRANS_STOCK,
              "key translator at %#x differs: %s" % (TRANS_HOOK, bytes(m[off3:off3 + len(TRANS_STOCK)]).hex()))
    o = STUB - BASE
    check(set(m[o:o + 0xE00]) == {0xff}, "code cave at %#x is not free" % STUB)
    syms = {"copy": COPY, "rect": RECT, "back": DRAW_BACK, "vinfo": VINFO, "open": OPEN, "sel": SEL, "get": GET, "set": SET}
    a = STUB
    if "--no-draw" in sys.argv:
        draw_src = "jmp back\n"
    elif "--buffers" in sys.argv:
        idx = [int(x, 0) for x in sys.argv[sys.argv.index("--buffers") + 1].split(",")]
        check(all(0 <= i < 4 for i in idx), "buffer indexes must be 0..3")
        draw_src = r"""    call copy,[d2,d3,a2,a3],0x6c
    mov (open),d0
    cmp 1,d0
    bne done
"""
        for i in idx:
            draw_src += draw(VINFO_LIST[i], 40, 56, 260, 26, 5)
            for k in range(12):
                draw_src += r"""
    add -92,sp
    mov 20,d0
    mov d0,(4,sp)
    mov 7,d0
    mov d0,(8,sp)
    mov 2,d0
    mov d0,(12,sp)
    mov 0x399,d0
    add %d,d0
    call get,[],4
    asl 3,d0
    add 100,d0
    mov d0,a1
    mov 50,d0
    mov %d,d1
    mov %#x,a0
    call rect,[d2,d3,a2,a3],92
    add 92,sp
""" % (k, 60 + 26 * k, VINFO_LIST[i])
        draw_src += "done:\n    jmp back\n"
    else:
        draw_src = DRAW_SRC
    draw_code = patch_aspect.assemble_syms(draw_src, a, syms)
    m[a - BASE:a - BASE + len(draw_code)] = draw_code
    a = (a + len(draw_code) + 3) & ~3
    if "--draw-only" in sys.argv:
        print("  OSD draw stub %#x (%d B), no input hook (panel forced on)" % (STUB, len(draw_code)))
        return modcore.rebuild_main(main, bytes(m))
    if "--event" in sys.argv:
        src = EV_SRC
        syms2 = dict(syms, back=EV_BACK, lookup=0x60CF9D16, ssave=OPEN + 0xc, log=OPEN + 8)
    else:
        src = TRANS_SRC
        syms2 = dict(syms, next=TRANS_NEXT, dsave=D_SAVE)
    trans = patch_aspect.assemble_syms(src, a, syms2)
    m[a - BASE:a - BASE + len(trans)] = trans
    m[off:off + 5] = b"\xdc" + struct.pack("<i", STUB - DRAW_HOOK)
    m[off3:off3 + 5] = b"\xdc" + struct.pack("<i", a - off3 - BASE)
    print("  OSD draw stub %#x (%d B), input probe %#x (%d B)" % (STUB, len(draw_code), a, len(trans)))
    return modcore.rebuild_main(main, bytes(m))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    plains[0] = patch_main(plains[0])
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
    print("wrote %s  sha256 %s  version %#06x"
          % (dst, hashlib.sha256(out).hexdigest(), struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
