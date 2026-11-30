#!/usr/bin/env python3
"""INFO -> Color Creator, v5 (EXPERIMENTAL, build only; not camera-tested).

v4 failed with constant restarts during boot. The likely cause is that its
`d0 == 0x15` predicate fired during startup, before any INFO press, and posted
the picker into an unready GUI.

v5 keeps the GUI-task post route but tightens the INFO trigger. It hooks the
cycle core at 0x60cce150, immediately before the final getter call. At that
point d0 is the setting ID, a2 is the OLD GUI INFO value, and after the getter
d0 is the NEW GUI INFO value. The handshake is written only for the real
forward transition:

    old a2 == 0x10  &&  new d0 == 0x15

Stock cycle advance and RET f0 14 are otherwise reproduced exactly.

Stock picker opener (unchanged from v4):

    0x60ed7ee1(2)          # editor-request global = 2
    0x60ed53f2(33, 48)     # PostEventToCA(event=33, param=48) -> GUI state 53

Usage
-----
    python3 tools/patch_info_color_creator_v5.py IN.BIN OUT.BIN

Build only; this script does not flash anything.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mn103"))
import modcore  # noqa: E402
import mn103  # noqa: E402
import olyfw  # noqa: E402

BASE = modcore.BASE

# INFO-side hook: inside the cycle core, before the final getter call.
# On entry d0 = setting ID, a2 = old GUI value. After GETTER, d0 = new GUI value.
HOOK_INFO = 0x60CCE150
HOOK_INFO_STOCK = bytes.fromhex("ddce39feffa018dff014")  # CALL getter (7); RET f0 14 (3)
STUB_INFO = 0x607F2A00
GETTER = 0x60CB1B1E

# GUI-side hook: inside Rec_Info_Viewer::pattern_select, called from live view.
HOOK_GUI, RESUME_GUI = 0x60E51403, 0x60E51408
HOOK_GUI_STOCK = bytes.fromhex("0042248001")  # CLR d0; MOV d0,(36,SP); MOV 1,d0
STUB_GUI = 0x607F2B00
POST = 0x60ED53F2

# Experimental scratch RAM. No literal reference to this address exists in the
# 1.6 runtime. A magic value avoids needing a boot-time clear.
FLAG = 0x61EA7000
MAGIC = 0x5A5A5A5A

EDITOR_REQUEST = 0x61EA1270
NEW_GUI_VALUE = 0x15
OLD_GUI_VALUE = 0x10


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(addr):
    return addr - BASE


def jmp32(at, target):
    rel = target - at
    check(-(1 << 31) <= rel < (1 << 31), "JMP out of range")
    return b"\xdc" + struct.pack("<i", rel)


def call32(at, target, regs, imm8):
    rel = target - at
    check(-(1 << 31) <= rel < (1 << 31), "CALL out of range")
    return b"\xdd" + struct.pack("<i", rel) + bytes((regs, imm8))


def call16(at, target, regs, imm8):
    rel = target - at
    check(-(1 << 15) <= rel < (1 << 15), "near CALL out of range")
    return b"\xcd" + struct.pack("<H", rel & 0xFFFF) + bytes((regs, imm8))


def mov_imm32(reg, value):
    # fc cc = MOV imm32,d0; fc cd = MOV imm32,d1; ...
    return bytes((0xFC, 0xCC + reg)) + struct.pack("<I", value)


def mov_abs_store(reg, addr):
    # fc 81/85/89/8d = MOV d0/d1/d2/d3,(abs32)
    store_opcodes = (0x81, 0x85, 0x89, 0x8D)
    check(0 <= reg < len(store_opcodes), "unsupported data register")
    return bytes((0xFC, store_opcodes[reg])) + struct.pack("<I", addr)


def mov_abs_load(reg, addr):
    # fc a4 = MOV (abs),d0; fc a5 = MOV (abs),d1; ...
    return bytes((0xFC, 0xA4 + reg)) + struct.pack("<I", addr)


def cmp_imm32(value):
    # fc c8 = CMP imm32,d0
    return b"\xfc\xc8" + struct.pack("<I", value)


def build_info_stub():
    """Write the handshake only for old=0x10 -> new=0x15, then reproduce getter+RET."""
    code = bytearray()
    code += bytes.fromhex("ba%02x" % OLD_GUI_VALUE)      # CMP 0x10,a2 (old GUI value)
    bne_old = len(code)
    code += b"\xc9\x00"                                  # BNE skip_to_getter

    code += call32(STUB_INFO + len(code), GETTER, 0xA0, 0x18)
    code += bytes.fromhex("a0%02x" % NEW_GUI_VALUE)      # CMP 0x15,d0 (new GUI value)
    bne_new = len(code)
    code += b"\xc9\x00"                                  # BNE ret
    code += mov_imm32(1, MAGIC)                         # d1 = marker; preserve returned d0
    code += mov_abs_store(1, FLAG)
    bra_ret = len(code)
    code += b"\xca\x00"                                  # BRA ret

    skip = len(code)
    code += call32(STUB_INFO + len(code), GETTER, 0xA0, 0x18)
    ret = len(code)
    code += bytes.fromhex("dff014")                      # RET f0 14

    for at, target in ((bne_old, skip), (bne_new, ret)):
        disp = target - at
        check(-128 <= disp < 128, "INFO stub branch out of range")
        code[at + 1] = disp & 0xFF
    disp = ret - bra_ret
    check(-128 <= disp < 128, "INFO stub BRA out of range")
    code[bra_ret + 1] = disp & 0xFF
    return bytes(code)


def build_gui_stub():
    """Consume the handshake and post the stock Color Creator picker."""
    code = bytearray()
    # Reserve 64 bytes so PostEventToCA's own stack arguments at (16,SP) and
    # (20,SP) cannot overwrite the saved registers below the caller's SP.
    code += bytes.fromhex("fafec0ff")                    # ADD -64,SP
    code += bytes.fromhex("422046244a284e2c")            # save d0..d3 at (32..44,SP)
    code += bytes.fromhex("433047344b384f3c")            # save a0..a3 at (48..60,SP)

    code += mov_abs_load(0, FLAG)                        # d0 = handshake
    code += cmp_imm32(MAGIC)
    bne = len(code)
    code += b"\xc9\x00"                                  # BNE orig
    code += bytes.fromhex("00")                          # CLR d0
    code += mov_abs_store(0, FLAG)                       # clear handshake
    code += bytes.fromhex("8002")                        # MOV 2,d0
    code += mov_abs_store(0, EDITOR_REQUEST)             # editor-request global = 2
    code += bytes.fromhex("8a019f0880218530")            # d2=1; a3=8; d0=33; d1=48
    code += call32(STUB_GUI + len(code), POST, 0xE0, 0x30)

    code += bytes.fromhex("582059245a285b2c")            # restore d0..d3
    code += bytes.fromhex("5c305d345e385f3c")            # restore a0..a3
    code += bytes.fromhex("fafe4000")                    # ADD 64,SP

    orig = len(code)
    code += bytes.fromhex("0042248001")                  # original 5 bytes
    code += jmp32(STUB_GUI + len(code), RESUME_GUI)

    disp = orig - bne
    check(-128 <= disp < 128, "GUI stub BNE out of range")
    code[bne + 1] = disp & 0xFF
    return bytes(code)


INFO_STUB = build_info_stub()
GUI_STUB = build_gui_stub()


def verify_stub(code, base, expected):
    at = 0
    for addr, text in expected:
        check(addr == base + at, "stub layout changed at %#x" % addr)
        decoded = mn103.decode(code, at, addr)
        check(decoded is not None, "cannot decode stub at %#x" % addr)
        size, disasm, _info = decoded
        good = disasm.startswith(text) if text.startswith(("BNE", "BRA", "CALL", "JMP")) else disasm == text
        check(good, "stub %#x: got %r, expected %r" % (addr, disasm, text))
        at += size
    check(at == len(code), "stub length mismatch: %d != %d" % (at, len(code)))


verify_stub(INFO_STUB, STUB_INFO, [
    (STUB_INFO + 0, "CMP 16,a2"),
    (STUB_INFO + 2, "BNE"),
    (STUB_INFO + 4, "CALL 0x%08x" % GETTER),
    (STUB_INFO + 11, "CMP 21,d0"),
    (STUB_INFO + 13, "BNE"),
    (STUB_INFO + 15, "MOV 0x%08x,d1" % MAGIC),
    (STUB_INFO + 21, "MOV d1,(0x%08x)" % FLAG),
    (STUB_INFO + 27, "BRA"),
    (STUB_INFO + 29, "CALL 0x%08x" % GETTER),
    (STUB_INFO + 36, "RET"),
])

verify_stub(GUI_STUB, STUB_GUI, [
    (STUB_GUI + 0, "ADD 0xffc0,SP"),
    (STUB_GUI + 4, "MOV d0,(32,SP)"),
    (STUB_GUI + 6, "MOV d1,(36,SP)"),
    (STUB_GUI + 8, "MOV d2,(40,SP)"),
    (STUB_GUI + 10, "MOV d3,(44,SP)"),
    (STUB_GUI + 12, "MOV a0,(48,SP)"),
    (STUB_GUI + 14, "MOV a1,(52,SP)"),
    (STUB_GUI + 16, "MOV a2,(56,SP)"),
    (STUB_GUI + 18, "MOV a3,(60,SP)"),
    (STUB_GUI + 20, "MOV (0x%08x),d0" % FLAG),
    (STUB_GUI + 26, "CMP 0x%08x,d0" % MAGIC),
    (STUB_GUI + 32, "BNE"),
    (STUB_GUI + 34, "CLR d0"),
    (STUB_GUI + 35, "MOV d0,(0x%08x)" % FLAG),
    (STUB_GUI + 41, "MOV 2,d0"),
    (STUB_GUI + 43, "MOV d0,(0x%08x)" % EDITOR_REQUEST),
    (STUB_GUI + 49, "MOV 1,d2"),
    (STUB_GUI + 51, "MOV 8,a3"),
    (STUB_GUI + 53, "MOV 33,d0"),
    (STUB_GUI + 55, "MOV 48,d1"),
    (STUB_GUI + 57, "CALL 0x%08x" % POST),
    (STUB_GUI + 64, "MOV (32,SP),d0"),
    (STUB_GUI + 66, "MOV (36,SP),d1"),
    (STUB_GUI + 68, "MOV (40,SP),d2"),
    (STUB_GUI + 70, "MOV (44,SP),d3"),
    (STUB_GUI + 72, "MOV (48,SP),a0"),
    (STUB_GUI + 74, "MOV (52,SP),a1"),
    (STUB_GUI + 76, "MOV (56,SP),a2"),
    (STUB_GUI + 78, "MOV (60,SP),a3"),
    (STUB_GUI + 80, "ADD 0x40,SP"),
    (STUB_GUI + 84, "CLR d0"),
    (STUB_GUI + 85, "MOV d0,(36,SP)"),
    (STUB_GUI + 87, "MOV 1,d0"),
    (STUB_GUI + 89, "JMP 0x%08x" % RESUME_GUI),
])


def patch_image(img):
    check(bytes(img[off(HOOK_INFO):off(HOOK_INFO) + len(HOOK_INFO_STOCK)]) == HOOK_INFO_STOCK,
          "INFO hook site differs")
    check(bytes(img[off(HOOK_GUI):off(HOOK_GUI) + 5]) == HOOK_GUI_STOCK,
          "GUI hook site differs")
    check(set(img[off(STUB_INFO):off(STUB_INFO) + len(INFO_STUB)]) == {0xFF},
          "INFO stub area not free")
    check(set(img[off(STUB_GUI):off(STUB_GUI) + len(GUI_STUB)]) == {0xFF},
          "GUI stub area not free")

    img[off(HOOK_INFO):off(HOOK_INFO) + 5] = jmp32(HOOK_INFO, STUB_INFO)
    img[off(HOOK_INFO) + 5:off(HOOK_INFO) + len(HOOK_INFO_STOCK)] = bytes(
        len(HOOK_INFO_STOCK) - 5)
    img[off(STUB_INFO):off(STUB_INFO) + len(INFO_STUB)] = INFO_STUB

    img[off(HOOK_GUI):off(HOOK_GUI) + 5] = jmp32(HOOK_GUI, STUB_GUI)
    img[off(STUB_GUI):off(STUB_GUI) + len(GUI_STUB)] = GUI_STUB
    return img


def main(argv):
    if len(argv) != 2 or "--help" in argv:
        print(__doc__)
        return 1
    src, dst = argv

    fw = olyfw.read(src)
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")

    stock_img = modcore.runtime_image(blocks[0]["plain"])
    img = bytearray(stock_img)
    patch_image(img)

    print("runtime edits:")
    for addr, data in modcore.diff(stock_img, bytes(img)):
        print("  %#08x  %d bytes  %s" % (addr, len(data), data[:16].hex(" ")))

    main_block = modcore.rebuild_main(blocks[0]["plain"], img)
    out = bytearray()
    for i, b in enumerate(blocks):
        out += olyfw.build_block(b["head"], main_block if i == 0 else b["plain"], b["tail"])
    check(len(out) == len(fw), "output size changed")

    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    check(modcore.runtime_image(again[0]["plain"]) == bytes(img), "rebuilt image differs")
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    print("build only; camera testing is at your own risk")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
