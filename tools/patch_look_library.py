#!/usr/bin/env python3
"""patch_look_library.py - card-backed look library for Custom (E-M1 III 1.6).

  python3 tools/patch_look_library.py IN.BIN OUT.BIN [--version 0x1808]
      [--looks k1,k2,...,k12] [--card CARD_DIR] [--report] [--sid-index]

Phase 2 of docs/LOOK_LIBRARY.md. Twelve named 12-sector colour looks live in
C:\\EM1MOD\\LOOKS.BIN. On the first shutter half-press the stock HLS_EVENT hook
loads the file into a malloc'd buffer and mirrors its 12 x 60-byte data records
plus 12 x 16-byte SCP snapshots into an uncached alias. Custom's colour builder
is redirected to a stub that injects the active record's hue/lightness/saturation
into the stock Color Profile path. The active index is an unreferenced RAM
halfword (0xa1e83156); --sid-index still builds the old 0x43c variant.

Each snapshot holds the eight Custom SCP settings with mapped SIDs: 0xd3 (base),
0xcd (Contrast), 0xce (Sharpness), 0xcf (Saturation), 0xd0 (Gradation),
0x134 (Effect), 0xd1 (Color Filter) and 0xd2 (Monochrome Color). The stock SCP
setter is left untouched: writing the card from inside the SCP menu/half-press
path reboots the camera. Instead the look button flushes changed settings to
the card. Writes use stock fileif_fopen("w")/fwrite/fflush/fclose and are
guarded against re-entry.

The active look is changed with the existing custom-button function 284
('Picture Mode' in the picker). Its press stub first calls SAVE; if the camera
values differ from the active snapshot, it rewrites LOOKS.BIN and stays on the
same look. If nothing changed, it cycles 0..11, applies the new snapshot,
restores all live registers, and jumps to the stock action-99 exit; the
validator-list / function-row / label scaffolding comes from
tools/patch_picture_mode_button.py and is kept byte-for-byte.

No binutils needed: all stubs are pre-assembled and verified by the disassembler
tools/mn103/mn103.py in --report mode. The user flashes; this tool only writes
files.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))
import mn103  # noqa: E402
import modcore  # noqa: E402
import olycompress  # noqa: E402
import olyfw  # noqa: E402
import patch_looks  # noqa: E402
import patch_picture_mode_button as pmb  # noqa: E402

BASE = modcore.BASE
N = 12
REC = 60                         # 12 x {hue s16, light s16} + 12 x sat s8
NAME = 16
SCP_REC = 16                     # 8 x i8 SCP values + 8 reserved bytes
# 8 header + 720 look records + 192 names + 192 SCP snapshots = 0x458.
FILE_SIZE = 8 + N * REC + N * NAME + N * SCP_REC
COPY_LEN = FILE_SIZE - 8          # 0x450 bytes mirrored to the uncached alias
SNAP_OFF = N * REC + N * NAME     # 0x390: snapshot offset in the mirrored buffer
CACHED_SNAP_OFF = 8 + N * REC + N * NAME  # 0x398: snapshot offset in the file buffer

# CODE6SD and SD_BLOB are position-dependent (PC-relative CALL/JMP), so the code
# stays at the addresses it was assembled for. The new fallback tables and
# helpers live in the large verified 0xff range above 0x600d8000.
ENGINE = patch_looks.STUB         # 0x600d5a00, engine code
PREFIX_LEN = 0xbf                 # length of CODE6SD
GMAP = ENGINE + PREFIX_LEN        # 0x600d5abf, 16 identity bytes
BUILTIN = 0x600d8010              # N x 60 fallback look records
SNAP_TABLE = 0x600d82e0           # N x 16 fallback SCP snapshots
SNAP_PTR = 0x600d83d0              # active snapshot pointer helper
APPLY = 0x600d8420                # apply snapshot to camera SIDs
SAVE = 0x600d8500                 # write changed SCP settings back to the card
STRINGS = 0x600d87a0              # "C:\\EM1MOD\\LOOKS.BIN" and "w"
LOADER = patch_looks.SD_CODE      # 0x600d5d00, HLS loader
LOADER_END = LOADER + len(patch_looks.SD_BLOB)

SITE = patch_looks.SITE           # 0x603def9a colour builder call
SD_HOOK = 0x6081795c  # HLS_EVENT dispatch call in blob A
BUTTON = 0x600d6180               # action-99 press stub (pmb reserved area)
PM_ENTRY = patch_looks.PM_LIST + patch_looks.PM_ELEM * patch_looks.CUSTOM_IDX

# Uncached pointer/magic halfwords reused from patch_looks.py's proven loader.
MAGIC_LO, MAGIC_HI = 0xa1e83192, 0xa1e831b6
PTR_LO, PTR_HI = 0xa1e83152, 0xa1e831ce
TRIED = 0xa1e8a13e
APPLY_GUARD = 0xa1e83100           # unreferenced uncached halfword
SAVE_GUARD = 0xa1e83102            # unreferenced uncached halfword

# The eight mapped Custom/SCP settings. Stored as signed bytes in this order.
SCP_SIDS = (0xd3, 0xcd, 0xce, 0xcf, 0xd0, 0x134, 0xd1, 0xd2)
SCP_DEFAULT = (1, 0, 0, 0, 3, 0, 0, 0)  # Natural, normal C/S/S, Auto, no effects

# Stock GUI/file APIs used by the new helpers.
GETTER = 0x602ca6a5               # getSetting(sid) -> GUI value
SETTER = 0x602ca855               # setSetting(sid, value)
FOPEN = 0x6066cbc3                # a0 path, a1 mode -> a0 handle
FWRITE = 0x6066cc48               # a0 buf, d0 size, d1 count, a1 handle
FFLUSH = 0x6066ccd6               # a0 handle
FCLOSE = 0x6066cbcc               # a0 handle
DISPATCH = 0x608179d8             # stock HLS_EVENT dispatch after the loader

# Unreferenced uncached halfword (both 0xa1e83156 and 0x61e83156 have zero code
# references in stock 1.6). Used as the active-look index when --sid-index is
# not requested: no setting API, no gate, no persistence across power-off.
ACTIVE = 0xa1e83156

DEFAULT_LOOKS = ["provia", "velvia", "astia", "cl_chrome", "cl_neg", "provia400",
                 "reala", "eterna", "bleach", "bleach_green", "kchrome", "portra"]

# Hidden-setting variant (--sid-index): get(0x43c) -> +1 -> wrap 12 -> set(0x43c)
# via the GUI hidden-settings API (the same getter the engine uses).
#   get CALL ... 00 04   (no registers saved)
#   set CALL ... c0 10   (save d2/d3)
SID_BUTTON_STUB = bytes.fromhex(
    "2c3c04dd22451f0000042801a00cc9030081" "2c3c04ddc0461f00c010dc0fe9be00")

# Default variant is assembled below (after the tiny MN103 encoder): it flushes
# changed SCP values with SAVE, otherwise cycles the RAM index and calls APPLY,
# then restores the original registers and jumps to the stock action-99 exit.
# The --sid-index variant stays byte-for-byte v1801.
BUTTON_STUB = None

# Engine get-index replacement when using RAM: replaces 0x600d5a60..0x600d5a74.
RAM_GET = (b"\xfc\xac" + struct.pack("<I", ACTIVE) +
           bytes.fromhex("a00cc40300") + b"\xcb" * 10)


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


# --- tiny MN10300 encoder -------------------------------------------------
# Only the handful of encodings used by the new helpers. Every emitted byte
# stream is decoded by disassemble_report() before a firmware is written.
def _mov16(reg, value):
    return bytes([0x2c + reg]) + struct.pack("<H", value & 0xffff)


def _movhu_mem(addr, reg=0):
    check(reg in (0, 1, 2, 3), "MOVHU memory supports d0..d3 only")
    return bytes((0xfc, 0xac + reg)) + struct.pack("<I", addr)


def _movhu_store(addr, reg=0):
    check(reg == 0, "MOVHU store only supports d0")
    return b"\xfc\x83" + struct.pack("<I", addr)


def _cmp16(value, reg=0):
    check(reg == 0, "CMP imm16 only supports d0")
    return b"\xfa\xc8" + struct.pack("<H", value & 0xffff)


def _cmp_reg_d1_d0():
    return b"\xa4"


def _mov_imm32(reg, value):
    check(reg in (0, 1), "MOV imm32 only supports a0/a1")
    return bytes((0xfc, 0xdc + reg)) + struct.pack("<I", value)


def _ret(mask=0, imm=4):
    return b"\xdf" + bytes((mask, imm))


class Asm:
    """Minimal fixed-origin assembler with 8/16/32-bit relative fixups."""

    def __init__(self, pc):
        self.pc = pc
        self.buf = bytearray()
        self.labels = {}
        self.fixups = []  # (offset, size, target, kind)

    def label(self, name):
        self.labels[name] = self.pc + len(self.buf)
        return self

    def emit(self, data):
        self.buf += data
        return self

    def call(self, target, mask, imm, name=None):
        at = len(self.buf)
        self.emit(b"\xdd" + b"\0" * 4 + bytes((mask, imm)))
        self.fixups.append((at + 1, 4, target, "rel32"))
        return self

    def jmp(self, target, name=None):
        at = len(self.buf)
        self.emit(b"\xdc" + b"\0" * 4)
        self.fixups.append((at + 1, 4, target, "rel32"))
        return self

    def branch(self, opcode, target):
        at = len(self.buf)
        self.emit(bytes((opcode, 0)))
        self.fixups.append((at + 1, 1, target, "rel8"))
        return self

    def bne(self, target):
        return self.branch(0xc9, target)

    def beq(self, target):
        return self.branch(0xc8, target)

    def branch_far(self, opcode, target, skip):
        """Short conditional over a 32-bit JMP to a distant target."""
        self.branch(opcode, skip)
        self.jmp(target)
        self.label(skip)
        return self

    def result(self):
        b = bytearray(self.buf)
        for at, size, target, kind in self.fixups:
            dst = self.labels[target] if isinstance(target, str) else target
            # MN103 PC-relative displacements are relative to the instruction
            # start; `at` is the offset of the displacement field.
            rel = dst - (self.pc + at - 1)
            check(-0x80 <= rel <= 0x7f if size == 1 else True, "branch out of range")
            b[at:at + size] = struct.pack("<b" if size == 1 else "<i", rel)
        return bytes(b)


def _snap_ptr_code():
    """d0=index -> d0=snapshot pointer (card mirror, or built-in fallback)."""
    a = Asm(SNAP_PTR)
    a.emit(b"\x81")                     # MOV d0,d1   (index)
    a.emit(b"\xf8\xc0\x04")             # ASL 4,d0    (index * SCP_REC)
    a.emit(_mov16(1, 0x390))            # MOV 0x390,d1 (names + look records)
    a.emit(b"\xe4")                     # ADD d1,d0
    a.emit(b"\xf1\xe0")                 # MOV d0,a0
    a.emit(_movhu_mem(MAGIC_LO) + _cmp16(0x4d45))
    a.bne("fallback")
    a.emit(_movhu_mem(MAGIC_HI) + _cmp16(0x4c31))
    a.bne("fallback")
    a.emit(_movhu_mem(PTR_HI) + b"\xf8\xc0\x10")  # MOVHU hi,d0; ASL 16,d0
    a.emit(_movhu_mem(PTR_LO, 1) + b"\xf2\x14")   # MOVHU lo,d1; OR d1,d0
    a.emit(b"\xf1\x50")                 # ADD a0,d0
    a.emit(b"\xdf\0\x04")               # RET
    a.label("fallback")
    # The built-in table starts at the first record, so use index*16 only;
    # the 0x390 offset applies solely to the card's mirrored buffer.
    a.emit(_movhu_mem(ACTIVE) + b"\xf8\xc0\x04")
    a.emit(_mov_imm32(0, SNAP_TABLE) + b"\xf1\x50" + b"\xdf\0\x04")
    return a.result()


def _apply_code():
    """Apply the active look's eight SCP values through the GUI setter."""
    a = Asm(APPLY)
    a.emit(b"\xf8\xfe\xfc")             # ADD -4,SP
    a.emit(_movhu_mem(APPLY_GUARD) + b"\xa0\x01")
    # Already applying: return 0 without touching the outer caller's guard.
    a.branch_far(0xc8, "not_busy", "busy_exit")  # ==1 -> busy_exit; !=1 -> not_busy
    a.emit(b"\x00")                     # CLR d0
    a.emit(b"\xf8\xfe\x04")             # ADD 4,SP
    a.emit(_ret(0, 4))
    a.label("not_busy")
    a.emit(_mov16(0, 1))                # MOV 1,d0
    a.emit(_movhu_store(APPLY_GUARD))
    a.emit(_movhu_mem(ACTIVE))
    a.call(SNAP_PTR, 0, 4)
    a.emit(b"\x42\x00")                 # MOV d0,(0,SP)  snapshot pointer
    for i, sid in enumerate(SCP_SIDS):
        a.emit(b"\x5c\x00")             # MOV (0,SP),a0
        a.emit(b"\xf8\x40" + bytes((i,)))  # MOVBU (i,a0),d0
        a.emit(b"\x10")                 # EXTB d0
        a.emit(b"\x81")                 # MOV d0,d1 (value)
        a.emit(_mov16(0, sid))          # MOV sid,d0
        a.call(SETTER, 0xc0, 16)        # call set,[d2,d3],16
    a.label("done")
    a.emit(b"\x00")                     # CLR d0
    a.emit(_movhu_store(APPLY_GUARD))
    a.emit(b"\xf8\xfe\x04")             # ADD 4,SP
    a.emit(b"\xdf\0\x04")               # RET
    return a.result()


def _save_code():
    """Compare camera SCP values to the active card snapshot and write back."""
    a = Asm(SAVE)
    a.emit(b"\xf8\xfe\xf0")             # ADD -16,SP
    a.emit(_movhu_mem(SAVE_GUARD) + b"\xa0\x01")
    # Already saving: return 0 without touching the outer caller's guard.
    a.branch_far(0xc8, "save_ok", "busy_exit")  # ==1 -> busy_exit; !=1 -> save_ok
    a.emit(b"\x00")                     # CLR d0
    a.emit(b"\xf8\xfe\x10")             # ADD 16,SP
    a.emit(_ret(0xf0, 0x18))
    a.label("save_ok")
    a.emit(_mov16(0, 1))                # MOV 1,d0
    a.emit(_movhu_store(SAVE_GUARD))
    a.emit(_movhu_mem(MAGIC_LO) + _cmp16(0x4d45))
    a.branch_far(0xc8, "finish_clear", "magic_lo_ok")  # magic==EM -> continue
    a.emit(_movhu_mem(MAGIC_HI) + _cmp16(0x4c31))
    a.branch_far(0xc8, "finish_clear", "magic_hi_ok")  # magic==1L -> continue
    # Cached malloc base from the stored uncached pointer (file + 8).
    a.emit(_movhu_mem(PTR_HI) + b"\xf8\xc0\x10")
    a.emit(_movhu_mem(PTR_LO, 1) + b"\xf2\x14")
    a.emit(b"\xfc\xe0\xff\xff\xff\x1f")  # AND 0x1fffffff,d0
    a.emit(b"\x28\xf8")                 # ADD -8,d0
    a.emit(b"\x42\x00")                 # MOV d0,(0,SP)  cached file buffer
    a.emit(b"\x00\x42\x04")             # CLR d0; MOV d0,(4,SP) dirty=0
    a.emit(_movhu_mem(ACTIVE))
    a.call(SNAP_PTR, 0, 4)
    a.emit(b"\x42\x08")                 # MOV d0,(8,SP)  uncached snapshot
    for i, sid in enumerate(SCP_SIDS):
        a.emit(_mov16(0, sid))
        a.call(GETTER, 0, 4)            # d0 = current GUI value
        a.emit(b"\x5c\x08")             # MOV (8,SP),a0
        a.emit(b"\xf8\x40" + bytes((i,)))  # MOVBU (i,a0),d1
        a.emit(b"\x11")                 # EXTB d1
        a.emit(_cmp_reg_d1_d0())        # CMP d1,d0
        a.beq("next%d" % i)
        a.emit(_mov16(0, 1))
        a.emit(b"\x42\x04")             # dirty = 1
        a.label("next%d" % i)
    a.emit(b"\x58\x04\xa0\x01")         # MOV (4,SP),d0; CMP 1,d0
    a.branch_far(0xc8, "finish_clear", "dirty_ok")  # dirty==1 -> continue
    # Update the snapshot in the cached malloc buffer (the bytes written to SD).
    a.emit(b"\x5c\x00")                 # MOV (0,SP),a0
    a.emit(_mov16(1, CACHED_SNAP_OFF) + b"\xf1\x64")  # ADD d1,a0
    a.emit(_movhu_mem(ACTIVE) + b"\xf8\xc0\x04")      # ASL 4,d0
    a.emit(b"\xf1\x60")                 # ADD d0,a0
    for i, sid in enumerate(SCP_SIDS):
        a.emit(_mov16(0, sid))
        a.call(GETTER, 0, 4)
        a.emit(b"\xf8\x50" + bytes((i,)))  # MOVBU d0,(i,a0)
    # Update the uncached mirror too, so later half-presses do not rewrite again.
    a.emit(_movhu_mem(PTR_HI) + b"\xf8\xc0\x10")
    a.emit(_movhu_mem(PTR_LO, 1) + b"\xf2\x14")
    a.emit(b"\xf1\xe0")                 # MOV d0,a0 (uncached buffer)
    a.emit(_mov16(1, SNAP_OFF) + b"\xf1\x64")
    a.emit(_movhu_mem(ACTIVE) + b"\xf8\xc0\x04")
    a.emit(b"\xf1\x60")
    for i, sid in enumerate(SCP_SIDS):
        a.emit(_mov16(0, sid))
        a.call(GETTER, 0, 4)
        a.emit(b"\xf8\x50" + bytes((i,)))  # MOVBU d0,(i,a0)
    # Rewrite the whole file with stock fileif APIs.
    a.emit(_mov_imm32(0, STRINGS))       # MOV path,a0
    a.emit(_mov_imm32(1, STRINGS + 0x20))  # MOV mode,a1
    a.call(FOPEN, 0, 4)
    a.emit(b"\xb0\x00")                 # CMP 0,a0
    a.branch_far(0xc9, "finish_clear", "open_ok")  # handle==0 -> skip
    a.emit(b"\x92")                     # MOV a0,a2  (handle)
    a.emit(b"\x5c\x00")                 # MOV (0,SP),a0
    a.emit(_mov16(0, 1))                # MOV 1,d0 -> size 1
    a.emit(_mov16(1, FILE_SIZE))        # MOV 0x458,d1 -> count
    a.emit(b"\x99")                     # MOV a2,a1
    a.call(FWRITE, 0xf0, 24)
    a.emit(_cmp16(FILE_SIZE))           # CMP 0x458,d0
    a.bne("close")
    a.emit(b"\x98")                     # MOV a2,a0
    a.call(FFLUSH, 0xb0, 16)
    a.label("close")
    a.emit(b"\x98")                     # MOV a2,a0
    a.call(FCLOSE, 0xb0, 16)
    a.emit(_mov16(0, 1))                # return 1: the card was written
    a.jmp("finish_store")
    a.label("finish_clear")
    a.emit(b"\x00")                     # return 0: nothing was written
    a.label("finish_store")
    a.emit(b"\x42\x0c")                 # MOV d0,(12,SP) preserve return status
    a.emit(b"\x00")                     # CLR d0
    a.emit(_movhu_store(SAVE_GUARD))    # always release the re-entry guard
    a.emit(b"\x58\x0c")                 # MOV (12,SP),d0
    a.emit(b"\xf8\xfe\x10")             # ADD 16,SP
    a.emit(_ret(0xf0, 0x18))
    return a.result()


def _button_code():
    """Save on change, otherwise cycle and apply the next snapshot, then exit."""
    a = Asm(BUTTON)
    # SAVE/APPLY call the GUI and file APIs, which may clobber d2/d3/a2/a3;
    # preserve all live registers before the stock action-99 exit.
    a.emit(bytes.fromhex("f8fedc42044608430c47104a144e184b1c4f20"))
    # SAVE returns 1 when it rewrote the card, 0 when nothing changed. A real
    # change saves and stays; an unchanged look cycles. This keeps SD writes
    # off the shutter/SCP path while still needing no look change to save.
    a.call(SAVE, 0xf0, 24)
    a.emit(_cmp16(0))
    a.beq("do_cycle")                   # d0==0 -> nothing saved, cycle
    a.jmp("saved")                      # d0==1 -> saved, stay put
    a.label("do_cycle")
    a.emit(_movhu_mem(ACTIVE) + bytes.fromhex("2801a00cc90300"))
    a.emit(_movhu_store(ACTIVE))
    a.call(APPLY, 0, 4)
    a.label("saved")
    a.emit(bytes.fromhex("580459085c0c5d105a145b185e1c5f20f8fe24"))
    a.jmp(0x60cc4aab)
    return a.result()


SNAP_PTR_CODE = _snap_ptr_code()
APPLY_CODE = _apply_code()
SAVE_CODE = _save_code()
RAM_BUTTON_STUB = _button_code()
BUTTON_STUB = RAM_BUTTON_STUB


def look_data(keys):
    check(len(keys) == N and all(k in patch_looks.LOOKS for k in keys),
          "--looks needs 12 keys from tools/looks_library.py")
    out = bytearray()
    for k in keys:
        hues, lights, sats = patch_looks.look_values(patch_looks.LOOKS[k])
        out += b"".join(struct.pack("<hh", h, l) for h, l in zip(hues, lights))
        out += bytes(s & 0xff for s in sats)
    check(len(out) == N * REC, "look data size")
    return bytes(out)


def scp_data(keys):
    """12 x 16-byte SCP snapshots (signed bytes in SCP_SIDS order)."""
    out = bytearray()
    for _ in keys:
        out += bytes(v & 0xff for v in SCP_DEFAULT) + bytes(SCP_REC - len(SCP_DEFAULT))
    check(len(out) == N * SCP_REC, "SCP snapshot size")
    return bytes(out)


def make_card(keys):
    """C:\\EM1MOD\\LOOKS.BIN for the 12 named looks."""
    names = bytearray()
    for k in keys:
        raw = patch_looks.LOOKS[k]["name"].encode("ascii")[:NAME - 1]
        names += raw + b"\0" * (NAME - len(raw))
    # v3 order: header, look records, names, SCP snapshots.
    out = struct.pack("<IBBH", 0x4c314d45, 3, N, 0) + look_data(keys) + \
        bytes(names) + scp_data(keys)
    check(len(out) == FILE_SIZE, "card file size")
    return out


def build_engine(keys, ram_index=True):
    """Engine code: CODE6SD prefix with active index from RAM or hidden SID 0x43c."""
    prefix = bytearray(patch_looks.CODE6SD[:PREFIX_LEN])
    check(prefix[0x60:0x63] == bytes.fromhex("f8fefc"), "engine get-index start differs")
    check(prefix[0x75:0x7b] == bytes.fromhex("fcdcbf5a0d60"), "engine gmap pointer differs")
    check(prefix[0xb4:0xba] == bytes.fromhex("fcdcc85a0d60"), "engine fallback pointer differs")
    if ram_index:
        prefix[0x60:0x75] = RAM_GET                  # 0x600d5a60..0x600d5a74
    else:
        check(prefix[0x63:0x66] == bytes.fromhex("2cd300"), "engine SID immediate differs")
        check(prefix[0x70:0x72] == bytes.fromhex("a008"), "engine clamp differs")
        prefix[0x63:0x66] = bytes.fromhex("2c3c04")  # SID 0x43c
        prefix[0x70:0x72] = bytes.fromhex("a00c")    # 0..11
    prefix[0x75:0x7b] = b"\xfc\xdc" + struct.pack("<I", GMAP)
    prefix[0xb4:0xba] = b"\xfc\xdc" + struct.pack("<I", BUILTIN)
    gmap = bytes(range(16))
    return bytes(prefix) + gmap


def build_loader():
    """SD_BLOB adapted to the v3 file: 0x458 bytes, count 12, 0x450-byte copy."""
    b = bytearray(patch_looks.SD_BLOB)
    subs = (
        ("2c7001", "2c5804"),     # malloc 0x458
        ("2d7001", "2d5804"),     # fread count 0x458
        ("faca7001", "faca5804"),  # compare read count
        ("a001", "a003"),         # version 3
        ("a006", "a00c"),         # count 12
        ("2d6801", "2d5004"),     # copy 0x450 bytes
    )
    for old, new in subs:
        oldb, newb = bytes.fromhex(old), bytes.fromhex(new)
        check(b.count(oldb) == 1, "loader immediate %s not unique" % old)
        b = bytearray(bytes(b).replace(oldb, newb))
    # The loader tail is left untouched: half-press dispatch goes straight to
    # the stock HLS_EVENT handler. Card writes only happen from the look button.
    tail = bytes.fromhex("580459085c0cf8fe10")
    check(bytes(b[0x2b:0x34]) == tail, "HLS_EVENT restore block differs")
    return bytes(b)


def disassemble_report(img, button_stub=BUTTON_STUB):
    """Sanity-check the emitted stubs with the standalone disassembler."""
    lines = []
    for label, addr, size in (("engine", ENGINE, PREFIX_LEN + 16),
                              ("loader", LOADER, len(patch_looks.SD_BLOB)),
                              ("button", BUTTON, len(button_stub)),
                              ("snap_ptr", SNAP_PTR, len(SNAP_PTR_CODE)),
                              ("apply", APPLY, len(APPLY_CODE)),
                              ("save", SAVE, len(SAVE_CODE))):
        pc, i = addr, 0
        while i < size:
            d = mn103.decode(img[off(addr):off(addr) + size], i, pc)
            if not d:
                lines.append("%08x: ?? %s" % (pc, img[off(addr) + i:off(addr) + i + 4].hex()))
                i += 1
                pc += 1
                continue
            sz, txt, _ = d
            lines.append("%08x: %s" % (pc, txt))
            i += sz
            pc += sz
        lines.append("")
    return "\n".join(lines)


def patch_blob_a(m):
    """Point the HLS_EVENT half-press dispatch at our loader (blob A, block 0)."""
    acsz = struct.unpack_from("<I", m, patch_looks.BLOB_A_OFF + 16)[0]
    a = bytearray(olycompress.unpack(bytes(m), patch_looks.BLOB_A_OFF))
    check(olycompress.pack(bytes(a)) == bytes(m[patch_looks.BLOB_A_OFF + 32:
          patch_looks.BLOB_A_OFF + 32 + acsz]), "blob A does not recompress identically")
    at = SD_HOOK - patch_looks.BLOB_A
    check(bytes(a[at:at + 5]) == patch_looks.SD_HOOK_STOCK, "HLS dispatch call differs")
    a[at:at + 5] = b"\xdc" + struct.pack("<i", LOADER - SD_HOOK)
    ca = olycompress.pack(bytes(a))
    check(len(ca) <= patch_looks.BLOB_B_OFF - (patch_looks.BLOB_A_OFF + 32), "blob A does not fit")
    old_end = patch_looks.BLOB_A_OFF + 32 + acsz
    m[patch_looks.BLOB_A_OFF + 32:patch_looks.BLOB_A_OFF + 32 + len(ca)] = ca
    if len(ca) < acsz:
        m[patch_looks.BLOB_A_OFF + 32 + len(ca):old_end] = b"\xff" * (acsz - len(ca))
    struct.pack_into("<I", m, patch_looks.BLOB_A_OFF + 16, len(ca))
    check(olycompress.unpack(bytes(m), patch_looks.BLOB_A_OFF) == bytes(a), "blob A round trip failed")


def patch_main(main, keys, report=False, ram_index=True):
    m = bytearray(main)
    button_stub = RAM_BUTTON_STUB if ram_index else SID_BUTTON_STUB

    # Existing code-284 scaffolding: validator lists, function row, labels.
    m = bytearray(pmb.patch_main(bytes(m), pmb.DEFAULT_MODES))
    check(bytes(m[off(BUTTON):off(BUTTON) + len(button_stub)]) != button_stub,
          "button stub already patched")
    m[off(BUTTON):off(BUTTON) + len(button_stub)] = button_stub

    engine = build_engine(keys, ram_index)  # code + gmap; fallback tables are separate
    loader = build_loader()
    builtin = look_data(keys)
    snapshots = scp_data(keys)
    path = b"C:\\EM1MOD\\LOOKS.BIN\0"
    mode = b"w\0"
    check(len(path) <= 0x20 and len(mode) <= 0x20, "file strings too long")
    ranges = ((ENGINE, GMAP + 16, "engine/gmap"),
              (LOADER, LOADER_END, "loader"),
              (BUILTIN, BUILTIN + len(builtin), "fallback look table"),
              (SNAP_TABLE, SNAP_TABLE + len(snapshots), "fallback SCP table"),
              (SNAP_PTR, SNAP_PTR + len(SNAP_PTR_CODE), "snapshot pointer helper"),
              (APPLY, APPLY + len(APPLY_CODE), "SCP apply helper"),
              (SAVE, SAVE + len(SAVE_CODE), "SCP write-back helper"),
              (STRINGS, STRINGS + 0x40, "file strings"))
    for lo, hi, what in ranges:
        check(set(m[off(lo):off(hi)]) == {0xff}, "%s area %#x..%#x not free" % (what, lo, hi))
    m[off(ENGINE):off(ENGINE) + len(engine)] = engine
    m[off(LOADER):off(LOADER) + len(loader)] = loader
    m[off(BUILTIN):off(BUILTIN) + len(builtin)] = builtin
    m[off(SNAP_TABLE):off(SNAP_TABLE) + len(snapshots)] = snapshots
    m[off(SNAP_PTR):off(SNAP_PTR) + len(SNAP_PTR_CODE)] = SNAP_PTR_CODE
    m[off(APPLY):off(APPLY) + len(APPLY_CODE)] = APPLY_CODE
    m[off(SAVE):off(SAVE) + len(SAVE_CODE)] = SAVE_CODE
    m[off(STRINGS):off(STRINGS) + len(path)] = path
    m[off(STRINGS + 0x20):off(STRINGS + 0x20) + len(mode)] = mode

    check(bytes(m[off(SITE):off(SITE) + 5]) == patch_looks.SITE_STOCK, "colour builder call differs")
    m[off(SITE):off(SITE) + 5] = b"\xdc" + struct.pack("<i", ENGINE - SITE)
    # The stock SCP setter at 0x602ca855 is deliberately left alone. Writing the
    # card from inside the SCP/half-press path reboots the camera.
    patch_blob_a(m)
    check(struct.unpack_from("<I", m, off(PM_ENTRY))[0] == 6, "Custom picture-mode entry differs")
    m[off(PM_ENTRY):off(PM_ENTRY) + patch_looks.PM_ELEM] = \
        struct.pack("<I", 11) + bytes(patch_looks.PM_ELEM - 4)

    if report:
        print(disassemble_report(m, button_stub))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    ram_index = "--sid-index" not in argv
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x1808
    check(ram_index or ver < 0x1803,
          "--sid-index is not compatible with v1803+ SCP snapshots")
    keys = list(DEFAULT_LOOKS)
    if "--looks" in argv:
        keys = argv[argv.index("--looks") + 1].split(",")
    if "--card" in argv:
        card_dir = argv[argv.index("--card") + 1]
        os.makedirs(os.path.join(card_dir, "EM1MOD"), exist_ok=True)
        card = make_card(keys)
        with open(os.path.join(card_dir, "EM1MOD", "LOOKS.BIN"), "wb") as fh:
            fh.write(card)
        print("  card file: %s (%d bytes, %d looks)" %
              (os.path.join(card_dir, "EM1MOD", "LOOKS.BIN"), len(card), N))

    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    modcore.verify_stock(fw)
    new_main = patch_main(blocks[0]["plain"], keys, report="--report" in argv,
                          ram_index=ram_index)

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
    print("wrote %s  sha256 %s  version %#06x" %
          (dst, hashlib.sha256(out).hexdigest(), ver))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
