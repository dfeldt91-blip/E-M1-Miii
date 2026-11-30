#!/usr/bin/env python3
"""INFO -> stock Color Creator screen, v2 (FAILED, E-M1 Mark III 1.6).

DO NOT FLASH THIS IMAGE. Camera test: the camera reboots. The stack/register sequence is
now correct, so the remaining likely cause is that posting GUI state 53 from inside the
live-view INFO cycle task is unsafe. Use this file only as research.

  python3 tools/patch_info_color_creator_v2.py IN.BIN OUT.BIN

Build only; this script does not flash anything.

v1 failed: it compared the walker's validator ID (0x1c) instead of the current raw INFO
value, extended the validator unsafely, and returned with the wrong stack adjustment
(RET 4 instead of the cycle core's RET f0 14). This version removes the validator
extension and reproduces the stock Color Creator register/stack sequence exactly.

The hook sits at 0x60cce103, after the cycle core has read the current GUI INFO value
into d0/d2 before advancing. If the current value is 0x15 (the last stock 0x1c GUI
value; raw value 0x13)
and the direction is forward (d2 == 1), the stub calls the stock Color Creator open
path and returns without advancing:

  0x60ed7ee1(2)
  0x60ed53f2(33, 48)   -> GUI state 53, classic Color Creator

Otherwise it reproduces the original MOV d3,d0 / CALL 0x60cb19ef and resumes at
0x60cce10b. No validator, Rec_Info_Viewer, GUI 22, or INFO setting state is changed.

Free space used (all 0xff in stock 1.6): 0x607f2500, 44 bytes.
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

STUB = 0x607F2500
HOOK, RESUME = 0x60CCE103, 0x60CCE10B
HOOK_STOCK = bytes.fromhex("8cdd eb38 feff a014".replace(" ", ""))  # MOV d3,d0; CALL 0x60cb19ef
CHECK, POST, NEXT = 0x60ED7EE1, 0x60ED53F2, 0x60CB19EF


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


def build_stub():
    code = bytearray()
    code += bytes.fromhex("a015")                    # CMP 0x15,d0 (last stock GUI value)
    bne1 = len(code)
    code += b"\xc9\x00"                              # BNE orig
    code += bytes.fromhex("aa01")                    # CMP 1,d2
    bne2 = len(code)
    code += b"\xc9\x00"                              # BNE orig
    code += bytes.fromhex("8002")                    # MOV 2,d0
    code += call32(STUB + len(code), CHECK, 0x00, 0x00)
    code += bytes.fromhex("8a01")                    # MOV 1,d2
    code += bytes.fromhex("9f08")                    # MOV 8,a3
    code += bytes.fromhex("8021")                    # MOV 33,d0
    code += bytes.fromhex("8530")                    # MOV 48,d1
    code += call32(STUB + len(code), POST, 0xE0, 0x30)
    code += bytes.fromhex("dff014")                  # RET f0 14 (match 0x60cce0e0)
    orig = len(code)
    code += bytes.fromhex("8c")                      # MOV d3,d0
    code += call32(STUB + len(code), NEXT, 0xA0, 0x14)
    code += jmp32(STUB + len(code), RESUME)

    for at, instr_at in ((bne1, bne1), (bne2, bne2)):
        disp = orig - instr_at
        check(-128 <= disp < 128, "BNE out of range")
        code[at + 1] = disp & 0xFF
    return bytes(code)


STUB_CODE = build_stub()


def verify_stub():
    expected = [
        (STUB + 0, "CMP 21,d0"),
        (STUB + 2, "BNE"),
        (STUB + 4, "CMP 1,d2"),
        (STUB + 6, "BNE"),
        (STUB + 8, "MOV 2,d0"),
        (STUB + 10, "CALL 0x%08x" % CHECK),
        (STUB + 17, "MOV 1,d2"),
        (STUB + 19, "MOV 8,a3"),
        (STUB + 21, "MOV 33,d0"),
        (STUB + 23, "MOV 48,d1"),
        (STUB + 25, "CALL 0x%08x" % POST),
        (STUB + 32, "RET"),
        (STUB + 35, "MOV d3,d0"),
        (STUB + 36, "CALL 0x%08x" % NEXT),
        (STUB + 43, "JMP 0x%08x" % RESUME),
    ]
    at = 0
    for addr, text in expected:
        check(addr == STUB + at, "stub layout changed")
        decoded = mn103.decode(STUB_CODE, at, addr)
        check(decoded is not None, "cannot decode stub at %#x" % addr)
        size, disasm, _info = decoded
        good = disasm.startswith(text) if text.startswith(("BNE", "CALL", "JMP")) else disasm == text
        check(good, "stub %#x: got %r, expected %r" % (addr, disasm, text))
        at += size
    check(at == len(STUB_CODE), "stub length mismatch: %d" % at)
    check(len(HOOK_STOCK) == 8, "hook stock length")


verify_stub()


def patch_image(img):
    check(bytes(img[off(HOOK):off(HOOK) + 5]) == HOOK_STOCK[:5], "hook site differs")
    check(set(img[off(STUB):off(STUB) + len(STUB_CODE)]) == {0xFF}, "stub area not free")
    img[off(HOOK):off(HOOK) + 5] = jmp32(HOOK, STUB)
    img[off(STUB):off(STUB) + len(STUB_CODE)] = STUB_CODE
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
    print("build only; do not flash without accepting the risk")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
