#!/usr/bin/env python3
"""patch_malloc_test.py - hardware proof that mod code can run from malloc'd RAM.

  python3 tools/patch_malloc_test.py OLY_E_139_1600_0000_0000.BIN OUT.BIN [flags]

Flags:
  --report    print a disassembly of the installed stubs
  --no-edit   module writes only the marker; no camera setting is changed
  --no-hook   leave the stock HLS_EVENT call in place; no runtime code executes
  --boot-test run setup on the first HLS_EVENT of any kind, with a no-write module
  --bare      change only the version header; leave the main block untouched

This is a TEST BUILD, not a general loader. It flashes once and uses no SD card.
On the first shutter half-press after power-on the proven HLS_EVENT hook at
0x6081795c redirects to a fixed stub at 0x600d5d00. That stub:

  1. malloc(0x20) via the stock allocator at 0x600237bd,
  2. copies a 32-byte MN103 module from look-library-proven padding at
     0x600d5e60 into the malloc'd buffer,
  3. stores the pointer/magic in the same unused uncached halfwords used by
     the look-library loader,
  4. tail-jumps to the module with JMP (a0).

The module writes 0x5a5a into unused RAM halfword 0xa1e83100 and applies the
keyline_mono edit (0xb5fd -> 0x09fe) at 0x6053e6b0, then returns with JMP (a2).
The return address is a fixed RET [a2,a3],4 stub, matching the CALL that
invoked the setup function. No firmware section is written at runtime: only
the malloc'd buffer and two verified RAM targets.

The user flashes and camera-tests. This tool only writes files.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))

import mn103  # noqa: E402
import modcore  # noqa: E402
import olyfw  # noqa: E402
from patch_look_library import Asm, _mov16, _movhu_store, _mov_imm32  # noqa: E402
import patch_looks  # noqa: E402

BASE = modcore.BASE

# Trigger and stock bytes (shared with the proven SD loader).
SD_HOOK = patch_looks.SD_HOOK              # 0x6081795c
STOCK_CALL = patch_looks.SD_HOOK_STOCK     # cd 7c 00 f0 24
DISPATCH = patch_looks.SD_DISPATCH         # 0x608179d8
BACK = patch_looks.SD_BACK                 # 0x60817961

# Fixed stubs in the look-library-proven 0xff region 0x600d5d00..0x600d5e80.
HLS_STUB = 0x600d5d00
RET_STUB = 0x600d5d50
SETUP = 0x600d5e00
MODULE_SRC = 0x600d5e60
MODULE_LEN = 0x20

# Stock APIs / RAM halfwords.
MALLOC = 0x600237bd
TRIED = 0xa1e8a13e
PTR_LO, PTR_HI = 0xa1e83152, 0xa1e831ce
MAGIC_LO, MAGIC_HI = 0xa1e83192, 0xa1e831b6
MARKER = MAGIC_LO  # proven writable halfword; no unrelated RAM is touched

# The single runtime edit performed by the malloc'd module (keyline_mono).
TARGET = 0x6053e6b0
TARGET_WRITE = 0xa053e6b0  # uncached alias of TARGET; ensures the write reaches RAM
TARGET_STOCK = b"\xb5\xfd"
TARGET_NEW = b"\x09\xfe"

DEFAULT_VERSION = 0x1901


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def off(a):
    return a - BASE


def build_module(edit=True, marker=True):
    """32-byte payload executed from the malloc'd buffer.

    With edit=False no camera setting is touched. With marker=False the module
    performs no writes at all -- pure JMP (a2) -- used by the boot proof.
    """
    a = Asm(MODULE_SRC)
    if marker:
        a.emit(_mov16(0, 0x5a5a))           # marker = 0x5a5a
        a.emit(_movhu_store(MARKER))
    if edit:
        a.emit(_mov16(0, int.from_bytes(TARGET_NEW, "little")))
        a.emit(_movhu_store(TARGET_WRITE))  # runtime edit via uncached alias
    a.emit(b"\xf0\xf6")                     # JMP (a2) -> RET_STUB
    a.emit(b"\xcb" * (MODULE_LEN - len(a.buf)))
    return a.result()


def build_setup():
    """malloc, copy the module into RAM, publish its pointer, tail-call it."""
    a = Asm(SETUP)
    a.emit(_mov16(0, MODULE_LEN))
    a.call(MALLOC, 0, 4)                    # -> a0
    a.emit(b"\xb0\x00")                     # CMP 0,a0
    a.beq("skip")                           # malloc failed
    a.emit(b"\x93")                         # MOV a0,a3  (module pointer)
    a.emit(b"\xf1\xd0")                     # MOV a0,d0
    a.emit(b"\xfc\xe0" + struct.pack("<I", 0x1fffffff))  # AND cached mask
    a.emit(b"\xfc\xe4" + struct.pack("<I", 0xa0000000))  # OR uncached base
    a.emit(_movhu_store(PTR_LO))
    a.emit(b"\xf8\xc4\x10")                 # LSR 16,d0
    a.emit(_movhu_store(PTR_HI))
    a.emit(_mov16(0, 0x4d45))
    a.emit(_movhu_store(MAGIC_LO))
    a.emit(_mov16(0, 0x4c31))
    a.emit(_movhu_store(MAGIC_HI))
    a.emit(_mov_imm32(0, MODULE_SRC))       # a0 = source in firmware padding
    a.emit(b"\x9d")                         # MOV a3,a1  (destination)
    a.emit(_mov16(1, MODULE_LEN))           # d1 = byte count
    a.label("copy")
    a.emit(b"\xf0\x40")                     # MOVBU (a0),d0
    a.emit(b"\xf0\x51")                     # MOVBU d0,(a1)
    a.emit(b"\x41")                         # INC a0
    a.emit(b"\x45")                         # INC a1
    a.emit(b"\x29\xff")                     # ADD -1,d1
    a.bne("copy")
    a.emit(_mov_imm32(0, RET_STUB))
    a.emit(b"\x92")                         # MOV a0,a2 (return address)
    a.emit(b"\x9c")                         # MOV a3,a0 (module entry)
    a.emit(b"\xf0\xf4")                     # JMP (a0)
    a.label("skip")
    a.emit(b"\xdf\x90\x04")                 # RET [a2,a3],4
    return a.result()


def build_hls(event_check=True, setup_mask=0x90, setup_imm=4):
    """HLS_EVENT trampoline; preserves the stock registers.

    With event_check=True only the half-press event runs setup. With False,
    setup runs on the first HLS_EVENT of any kind, guarded by TRIED.
    SETUP_MASK/IMM must match the RET emitted by the setup stub.
    """
    a = Asm(HLS_STUB)
    if event_check:
        a.emit(b"\xfc\xc8\x00\x01\x00\x02")  # CMP 0x2000100,d0
        a.bne("go")                          # non-half-press events skip setup
    a.emit(b"\xf8\xfe\xf0")                 # ADD -16,SP
    a.emit(b"\x42\x04")                     # MOV d0,(4,SP)
    a.emit(b"\x46\x08")                     # MOV d1,(8,SP)
    a.emit(b"\x43\x0c")                     # MOV a0,(12,SP)
    a.emit(b"\xfc\xac" + struct.pack("<I", TRIED) + b"\xfa\xc8\x5a\x5a")
    a.beq("skip")                           # already ran; skip setup
    a.emit(_mov16(0, 0x5a5a))
    a.emit(b"\xfc\x83" + struct.pack("<I", TRIED))
    a.call(SETUP, setup_mask, setup_imm)    # CALL setup, saved regs must match its RET
    a.label("skip")
    a.emit(b"\x58\x04")                     # MOV (4,SP),d0
    a.emit(b"\x59\x08")                     # MOV (8,SP),d1
    a.emit(b"\x5c\x0c")                     # MOV (12,SP),a0
    a.emit(b"\xf8\xfe\x10")                 # ADD 16,SP
    a.label("go")
    a.call(DISPATCH, 0xf0, 36)              # CALL dispatch,[d2,d3,a2,a3],36
    a.jmp(BACK)
    return a.result()


def disassemble_report(img, edit=True):
    lines = []
    for name, addr, size in (("hls", HLS_STUB, len(build_hls())),
                             ("setup", SETUP, len(build_setup())),
                             ("ret", RET_STUB, 3),
                             ("module", MODULE_SRC, MODULE_LEN)):
        lines.append("%s @ %#x (%d bytes)" % (name, addr, size))
        i, pc = 0, addr
        while i < size:
            d = mn103.decode(img[off(addr):off(addr) + size], i, pc)
            if not d:
                lines.append("  %08x  ?? %s" % (pc, img[off(addr) + i:off(addr) + i + 4].hex(" ")))
                i += 1
                pc += 1
                continue
            sz, txt, _ = d
            lines.append("  %08x  %s" % (pc, txt))
            i += sz
            pc += sz
        lines.append("")
    lines.append("target %#x: %s -> %s%s" %
                 (TARGET, TARGET_STOCK.hex(), TARGET_NEW.hex(),
                  "" if edit else " (runtime edit disabled)"))
    lines.append("malloc %#x, module src %#x, marker %#x" % (MALLOC, MODULE_SRC, MARKER))
    return "\n".join(lines)


def patch_runtime_image(main, report=False, edit=True, hook=True, boot_test=False):
    img = bytearray(modcore.runtime_image(main))

    check(bytes(img[off(TARGET):off(TARGET) + 2]) == TARGET_STOCK,
          "keyline_mono stock bytes differ at %#x" % TARGET)
    ranges = ((HLS_STUB, HLS_STUB + 0x180, "look-library-proven region"),
              (RET_STUB, RET_STUB + 3, "return stub"),
              (SETUP, SETUP + 0x80, "setup stub"),
              (MODULE_SRC, MODULE_SRC + MODULE_LEN, "module source"))
    for lo, hi, what in ranges:
        check(set(img[off(lo):off(hi)]) == {0xff}, "%s area %#x..%#x not free" % (what, lo, hi))

    hls = build_hls(event_check=not boot_test)
    setup = build_setup()
    module = build_module(False, False) if boot_test else build_module(edit)
    check(len(hls) < 0x80 and len(setup) < 0x80, "stubs too large")
    img[off(HLS_STUB):off(HLS_STUB) + len(hls)] = hls
    img[off(SETUP):off(SETUP) + len(setup)] = setup
    img[off(RET_STUB):off(RET_STUB) + 3] = b"\xdf\x90\x04"
    img[off(MODULE_SRC):off(MODULE_SRC) + MODULE_LEN] = module

    if hook:
        check(bytes(img[off(SD_HOOK):off(SD_HOOK) + 5]) == STOCK_CALL,
              "HLS_EVENT dispatch call differs")
        img[off(SD_HOOK):off(SD_HOOK) + 5] = b"\xdc" + struct.pack("<i", HLS_STUB - SD_HOOK)
    else:
        check(bytes(img[off(SD_HOOK):off(SD_HOOK) + 5]) == STOCK_CALL,
              "HLS_EVENT dispatch call differs even in --no-hook build")

    if report:
        print(disassemble_report(img, edit))
    return bytes(img)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else DEFAULT_VERSION
    bare = "--bare" in argv
    no_hook = "--no-hook" in argv
    no_edit = "--no-edit" in argv
    boot_test = "--boot-test" in argv

    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    modcore.verify_stock(fw)

    if bare:
        new_main = blocks[0]["plain"]
    else:
        img = patch_runtime_image(blocks[0]["plain"], report="--report" in argv,
                                  edit=not no_edit, hook=not no_hook, boot_test=boot_test)
        new_main = modcore.rebuild_main(blocks[0]["plain"], img)

    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
    check(len(out) == len(fw), "firmware size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  version %#06x  (%d bytes)" % (dst, ver, len(out)))
    if bare:
        print("  bare build: version header only; main block unchanged")
    else:
        print("  hook %s; runtime edit %s" %
              ("stock (no execution)" if no_hook else "%#x -> stub %#x" % (SD_HOOK, HLS_STUB),
               "disabled" if (no_edit or boot_test) else "%#x: %s -> %s" %
               (TARGET, TARGET_STOCK.hex(), TARGET_NEW.hex())))
        if boot_test:
            print("  boot proof: setup runs on first HLS_EVENT; module performs no writes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
