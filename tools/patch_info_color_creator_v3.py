#!/usr/bin/env python3
"""INFO -> Color Creator, v3 (FAILED, E-M1 Mark III 1.6).

Camera test: the camera reboots. Combined with v1/v2, this rules out posting the Color
Creator GUI state from the live-view INFO cycle path. Keep only as research.

  python3 tools/patch_info_color_creator_v3.py IN.BIN OUT.BIN

Build only; this script does not flash anything.

v1 and v2 both rebooted. v2 fired on the first INFO press because 0x15 is the INFO-off
state. v3 changes the trigger to 0x10 (the last visible 0x1c INFO GUI value; raw 0x0d)
and defers the GUI post until after the cycle core has returned to its caller.

Hook A (0x60cce103): when the current GUI value is 0x10 and the press is forward, skip
the 0x60cb19ef advance so INFO does not wrap to off. Otherwise reproduce the original
MOV d3,d0 / CALL 0x60cb19ef.

Hook B (0x60cce05c): after the cycle core returns, if a2 is still 0x10, save a2/a3,
post the stock Color Creator path, restore a2/a3, then reproduce the original
MOV 3,d0 / MOV a3,a1 / MOV a2,a0 / CALL 0x60cce17d.

Free space used (all 0xff in stock 1.6):
  0x607f2600  26-byte suppress stub
  0x607f2700  56-byte deferred-post stub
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

HOOK_A, RESUME_A = 0x60CCE103, 0x60CCE10B
HOOK_A_STOCK = bytes.fromhex("8cdd eb38 feff a014".replace(" ", ""))  # 8 bytes
STUB_A = 0x607F2600
NEXT_A = 0x60CB19EF

HOOK_B, RESUME_B = 0x60CCE05C, 0x60CCE065
HOOK_B_STOCK = bytes.fromhex("8003 9d98 cd1d010004".replace(" ", ""))  # 9 bytes
STUB_B = 0x607F2700
FINALIZE = 0x60CCE17D
CHECK = 0x60ED7EE1
POST = 0x60ED53F2

LAST_VISIBLE_GUI = 0x10

TRIGGER_A = 0x10
TRIGGER_B = 0x10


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


def build_stub_a():
    """CMP 0x10,d0; forward?; skip advance; else reproduce MOV/CALL and resume."""
    code = bytearray()
    code += bytes.fromhex("a0%02x" % TRIGGER_A)       # CMP 0x10,d0
    bne1 = len(code)
    code += b"\xc9\x00"                              # BNE orig
    code += bytes.fromhex("aa01")                    # CMP 1,d2
    bne2 = len(code)
    code += b"\xc9\x00"                              # BNE orig
    code += jmp32(STUB_A + len(code), RESUME_A)      # skip advance
    orig = len(code)
    code += bytes.fromhex("8c")                      # MOV d3,d0
    code += call32(STUB_A + len(code), NEXT_A, 0xA0, 0x14)
    code += jmp32(STUB_A + len(code), RESUME_A)

    for at, instr in ((bne1, bne1), (bne2, bne2)):
        disp = orig - instr
        check(-128 <= disp < 128, "stub A BNE out of range")
        code[at + 1] = disp & 0xFF
    return bytes(code)


def build_stub_b():
    """CMP 0x10,a2; post Color Creator; restore a2/a3; reproduce original finalize."""
    code = bytearray()
    code += bytes.fromhex("ba%02x" % TRIGGER_B)      # CMP 0x10,a2
    bne = len(code)
    code += b"\xc9\x00"                              # BNE orig
    code += bytes.fromhex("f8fef8")                  # ADD -8,SP
    code += bytes.fromhex("4b00")                    # MOV a2,(0,SP)
    code += bytes.fromhex("4f04")                    # MOV a3,(4,SP)
    code += bytes.fromhex("8a01")                    # MOV 1,d2
    code += bytes.fromhex("9f08")                    # MOV 8,a3
    code += bytes.fromhex("8002")                    # MOV 2,d0
    code += call32(STUB_B + len(code), CHECK, 0x00, 0x00)
    code += bytes.fromhex("8021")                    # MOV 33,d0
    code += bytes.fromhex("8530")                    # MOV 48,d1
    code += call32(STUB_B + len(code), POST, 0xE0, 0x30)
    code += bytes.fromhex("5e00")                    # MOV (0,SP),a2
    code += bytes.fromhex("5f04")                    # MOV (4,SP),a3
    code += bytes.fromhex("f8fe08")                  # ADD 8,SP
    orig = len(code)
    code += bytes.fromhex("8003")                    # MOV 3,d0
    code += bytes.fromhex("9d")                      # MOV a3,a1
    code += bytes.fromhex("98")                      # MOV a2,a0
    code += call32(STUB_B + len(code), FINALIZE, 0x00, 0x04)
    code += jmp32(STUB_B + len(code), RESUME_B)

    disp = orig - bne
    check(-128 <= disp < 128, "stub B BNE out of range")
    code[bne + 1] = disp & 0xFF
    return bytes(code)


STUB_A_CODE = build_stub_a()
STUB_B_CODE = build_stub_b()


def verify_stub(code, base, expected):
    at = 0
    for addr, text in expected:
        check(addr == base + at, "stub layout changed at %#x" % addr)
        decoded = mn103.decode(code, at, addr)
        check(decoded is not None, "cannot decode stub at %#x" % addr)
        size, disasm, _info = decoded
        good = disasm.startswith(text) if text.startswith(("BNE", "CALL", "JMP")) else disasm == text
        check(good, "stub %#x: got %r, expected %r" % (addr, disasm, text))
        at += size
    check(at == len(code), "stub length mismatch: %d != %d" % (at, len(code)))


verify_stub(STUB_A_CODE, STUB_A, [
    (STUB_A + 0, "CMP 16,d0"),
    (STUB_A + 2, "BNE"),
    (STUB_A + 4, "CMP 1,d2"),
    (STUB_A + 6, "BNE"),
    (STUB_A + 8, "JMP 0x%08x" % RESUME_A),
    (STUB_A + 13, "MOV d3,d0"),
    (STUB_A + 14, "CALL 0x%08x" % NEXT_A),
    (STUB_A + 21, "JMP 0x%08x" % RESUME_A),
])

verify_stub(STUB_B_CODE, STUB_B, [
    (STUB_B + 0, "CMP 16,a2"),
    (STUB_B + 2, "BNE"),
    (STUB_B + 4, "ADD -8,SP"),
    (STUB_B + 7, "MOV a2,(0,SP)"),
    (STUB_B + 9, "MOV a3,(4,SP)"),
    (STUB_B + 11, "MOV 1,d2"),
    (STUB_B + 13, "MOV 8,a3"),
    (STUB_B + 15, "MOV 2,d0"),
    (STUB_B + 17, "CALL 0x%08x" % CHECK),
    (STUB_B + 24, "MOV 33,d0"),
    (STUB_B + 26, "MOV 48,d1"),
    (STUB_B + 28, "CALL 0x%08x" % POST),
    (STUB_B + 35, "MOV (0,SP),a2"),
    (STUB_B + 37, "MOV (4,SP),a3"),
    (STUB_B + 39, "ADD 8,SP"),
    (STUB_B + 42, "MOV 3,d0"),
    (STUB_B + 44, "MOV a3,a1"),
    (STUB_B + 45, "MOV a2,a0"),
    (STUB_B + 46, "CALL 0x%08x" % FINALIZE),
    (STUB_B + 53, "JMP 0x%08x" % RESUME_B),
])


def patch_image(img):
    check(bytes(img[off(HOOK_A):off(HOOK_A) + 8]) == HOOK_A_STOCK, "hook A site differs")
    check(bytes(img[off(HOOK_B):off(HOOK_B) + 9]) == HOOK_B_STOCK, "hook B site differs")
    check(set(img[off(STUB_A):off(STUB_A) + len(STUB_A_CODE)]) == {0xFF}, "stub A area not free")
    check(set(img[off(STUB_B):off(STUB_B) + len(STUB_B_CODE)]) == {0xFF}, "stub B area not free")

    img[off(HOOK_A):off(HOOK_A) + 5] = jmp32(HOOK_A, STUB_A)
    img[off(HOOK_A) + 5:off(HOOK_A) + 8] = bytes(3)
    img[off(STUB_A):off(STUB_A) + len(STUB_A_CODE)] = STUB_A_CODE

    img[off(HOOK_B):off(HOOK_B) + 5] = jmp32(HOOK_B, STUB_B)
    img[off(HOOK_B) + 5:off(HOOK_B) + 9] = bytes(4)
    img[off(STUB_B):off(STUB_B) + len(STUB_B_CODE)] = STUB_B_CODE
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
