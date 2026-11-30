#!/usr/bin/env python3
"""INFO -> stock Color Creator screen fallback (FAILED v1, E-M1 Mark III 1.6).

DO NOT FLASH THIS IMAGE. Camera test: INFO press reboots after about one second. The hook
compared the walker's validator ID (0x1c), not the current raw INFO value, so the Color
Creator open path never ran; the validator extension itself is unsafe; and the stub returned
with RET 4 instead of the cycle core's RET f0 14. Use tools/patch_info_color_creator_v2.py
instead.

  python3 tools/patch_info_color_creator.py IN.BIN OUT.BIN

Build only: this script does not flash anything.

This is a replacement for the failed Rec_Info_Viewer pattern experiment. It does not
touch Rec_Info_Viewer state (+0xc04/+0xc08/+0xc0c). Instead it extends the normal
MODE_RECINFO validator with one sentinel cycle value and hooks the cycle core:

  - new raw cycle value 0x14, GUI value 0x15 (same visible value as the last stock
    entry, so a missed hook cannot expose GUI 22 to the viewer)
  - at 0x60cce0ea, after the walker has selected the next raw value, if it is 0x14:
      set editor request 2 with 0x60ed7ee1(2)
      post 0x60ed53f2(33, 48) -- the stock Color Creator open path (GUI state 53)
      return from the cycle core without applying the sentinel

Everything else uses the stock paths. If the sentinel is not selected, the stub
reproduces the original CALL 0x60cb4127 and resumes at 0x60cce0f1.

Free space used (all 0xff in stock 1.6):
  0x607f2000  9 x 64-byte validator value records
  0x607f2240  9 x u32 validator GUI values
  0x607f2400  39-byte cycle stub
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

REC = 0x604DA6E0
REC_STOCK = bytes.fromhex("1c008000" "34ba4b60" "88e74a60" "00024000" "00060000")
OLD_VALS, OLD_ALT = 0x604BBA34, 0x604AE788
OLD_RAW = [0x01, 0x00, 0x11, 0x12, 0x0A, 0x10, 0x0D, 0x13]
OLD_GUI = [0x04, 0x03, 0x13, 0x14, 0x0D, 0x12, 0x10, 0x15]
N_OLD, ELEM = 8, 64
RAW_NEW, GUI_NEW = 0x14, 0x15

NEW_VALS, NEW_ALT, STUB = 0x607F2000, 0x607F2240, 0x607F2400
HOOK, RESUME = 0x60CCE0EA, 0x60CCE0F1
HOOK_STOCK = bytes.fromhex("dd3d60feffe028")      # CALL 0x60cb4127, regs=e0, imm8=28
CHECK, POST = 0x60ED7EE1, 0x60ED53F2
NEXT_CHECK = 0x60CB4127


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
    """af14; c9 orig; mov 2,d0; call check; mov 33,d0; mov 48,d1; call post; ret;
       orig: call next_check; jmp resume"""
    code = bytearray()
    code += bytes.fromhex("af14")                    # CMP 0x14,d3
    bne_at = len(code)
    code += b"\xc9\x00"                              # BNE orig (patched below)
    code += bytes.fromhex("8002")                    # MOV 2,d0
    code += call32(STUB + len(code), CHECK, 0x00, 0x00)
    code += bytes.fromhex("8021")                    # MOV 33,d0
    code += bytes.fromhex("8530")                    # MOV 48,d1
    code += call32(STUB + len(code), POST, 0xE0, 0x30)
    code += bytes.fromhex("df0004")                  # RET, adjust 4
    orig_at = len(code)
    code += call32(STUB + len(code), NEXT_CHECK, 0xE0, 0x28)
    code += jmp32(STUB + len(code), RESUME)

    disp = orig_at - bne_at
    check(-128 <= disp < 128, "BNE out of range")
    code[bne_at + 1] = disp & 0xFF
    return bytes(code)


STUB_CODE = build_stub()


def verify_stub():
    expected = [
        (STUB + 0, "CMP 20,d3"),
        (STUB + 2, "BNE"),
        (STUB + 4, "MOV 2,d0"),
        (STUB + 6, "CALL 0x%08x" % CHECK),
        (STUB + 13, "MOV 33,d0"),
        (STUB + 15, "MOV 48,d1"),
        (STUB + 17, "CALL 0x%08x" % POST),
        (STUB + 24, "RET"),
        (STUB + 27, "CALL 0x%08x" % NEXT_CHECK),
        (STUB + 34, "JMP 0x%08x" % RESUME),
    ]
    at = 0
    for addr, text in expected:
        check(addr == STUB + at, "stub layout changed")
        decoded = mn103.decode(STUB_CODE, at, addr)
        check(decoded is not None, "cannot decode stub at %#x" % addr)
        size, disasm, info = decoded
        if text == "BNE":
            good = disasm.startswith("BNE ")
        else:
            good = disasm == text
        check(good, "stub %#x: got %r, expected %r" % (addr, disasm, text))
        at += size
    check(at == len(STUB_CODE), "stub length mismatch: %d" % at)


verify_stub()


def patch_image(img):
    check(bytes(img[off(REC):off(REC) + 20]) == REC_STOCK, "0x1c validator record differs")
    raw = [struct.unpack_from("<I", img, off(OLD_VALS + ELEM * k))[0] for k in range(N_OLD)]
    gui = list(struct.unpack_from("<%dI" % N_OLD, img, off(OLD_ALT)))
    check(raw == OLD_RAW, "0x1c raw values differ")
    check(gui == OLD_GUI, "0x1c GUI values differ")
    check(RAW_NEW not in raw, "sentinel raw value already in the cycle")

    for addr, size in ((NEW_VALS, ELEM * (N_OLD + 1)),
                       (NEW_ALT, 4 * (N_OLD + 1)),
                       (STUB, len(STUB_CODE))):
        check(set(img[off(addr):off(addr) + size]) == {0xFF}, "area %#x not free" % addr)
    check(bytes(img[off(HOOK):off(HOOK) + len(HOOK_STOCK)]) == HOOK_STOCK,
          "cycle hook site differs")

    values = bytes(img[off(OLD_VALS):off(OLD_VALS) + ELEM * N_OLD])
    values += struct.pack("<I", RAW_NEW) + bytes(ELEM - 4)
    alts = bytes(img[off(OLD_ALT):off(OLD_ALT) + 4 * N_OLD])
    alts += struct.pack("<I", GUI_NEW)

    img[off(NEW_VALS):off(NEW_VALS) + len(values)] = values
    img[off(NEW_ALT):off(NEW_ALT) + len(alts)] = alts
    struct.pack_into("<II", img, off(REC) + 4, NEW_VALS, NEW_ALT)
    struct.pack_into("<H", img, off(REC) + 12, ELEM * (N_OLD + 1))

    img[off(HOOK):off(HOOK) + 5] = jmp32(HOOK, STUB)
    img[off(HOOK) + 5:off(HOOK) + 7] = bytes(2)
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
