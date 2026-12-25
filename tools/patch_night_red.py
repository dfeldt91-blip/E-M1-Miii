#!/usr/bin/env python3
"""Red night view (E-M1 Mark III 1.6).

  python3 tools/patch_night_red.py IN.BIN OUT.BIN [--version 0x16xx]

Turns the rear screen and the viewfinder red for night-sky work, and leaves
the saved photo alone.  Two display paths are changed:

  - the VSC gamma curves, which colour the picture planes;
  - the GUI palettes in blob B, which colour the menus, the SCP, the icons
    and the info overlays.

Gamma: the display controller applies a gamma table to each colour channel;
channel c0 is red, c1 green and c2 blue.  An identity curve on red and zeros
on green and blue make the picture red.

The VSC gamma is normally off on the TFT: the stock firmware only enables it
for the EVF colour temperature.  This patch hooks the display update request
(0x601a8363, called about 60 times a second) and a stub in the code cave
rewrites both gamma banks on every request: identity curve on red, zeros on
green and blue, GAM2 cleared, then GAM1 = 0x111.  Both banks always hold the
full red tables, so a bank the driver switches to can never hold a stale or
half-written curve.

The stub only uses d0, d1 and a0, the registers the hooked function already
clobbers, and tail-jumps to the original first call so the stack depth is
unchanged.

Palettes: the GUI palettes in blob B are 32-bit ARGB.  Each entry keeps its
alpha and its brightness, moved into red: R = 0.299R + 0.587G + 0.114B,
G = B = 0.  So nothing on screen is anything but red or black.

Not camera-tested.  Lab check (OM-Emu, E139): after the patch GAM1 reads
0x111, the red table starts 0x00040000, 0x000c0008, ... and green and blue are
zero; the menu and SCP screenshots come out red and black.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
HOOK = 0x601A8363                  # update request: CALL 0x6004484b (get channel)
HOOK_STOCK = bytes.fromhex("dde8c4e9ff0000")
STUB = 0x600DF800                  # free code cave (0xff in stock)
GET_CHANNEL = 0x6004484B
VSC_BASE = 0x9C000000
GAM1 = VSC_BASE + 0x204
RED_BANK1 = VSC_BASE + 0x2000
GREEN_BANK1 = VSC_BASE + 0x2400
BLUE_BANK1 = VSC_BASE + 0x2800
TABLE_WORDS = 128

BLOB_B_OFF, BLOB_B_RT = 0xc4afe0, 0x60c6c000
PALETTES = (                       # colour arrays in blob B: menu, SCP and live view
    0x6115BB98, 0x6115BFA0, 0x6115C3A8, 0x6115C7B0,
    0x6115CBB8, 0x6115CFC0, 0x611660E0,
)
SENTINELS = ((0, 3, 0xFFFF6900), (1, 6, 0xFFE5FF00), (2, 1, 0xFAE5FF00),
             (3, 3, 0xFFFF6900), (4, 5, 0xFFD5FF00), (5, 105, 0xFFD5FF00),
             (6, 89, 0xFFD5FF00))


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def mov32(prefix, value):
    return bytes.fromhex(prefix) + struct.pack("<I", value)


class Stub:
    """Tiny MN103 assembler for the stub: only the instructions used here."""

    def __init__(self, base):
        self.base = base
        self.code = bytearray()
        self.labels = {}
        self.fixups = []

    @property
    def here(self):
        return self.base + len(self.code)

    def raw(self, data):
        self.code += data

    def label(self, name):
        self.labels[name] = self.here

    def branch(self, opcode, name):
        self.fixups.append((len(self.code), opcode, name))
        self.code += bytes((opcode, 0))

    def jmp(self, target):
        self.raw(bytes((0xDC,)) + struct.pack("<i", target - self.here))

    def build(self):
        for at, opcode, name in self.fixups:
            disp = self.labels[name] - (self.base + at)
            check(-128 <= disp <= 127, "branch %r out of range" % name)
            self.code[at + 1] = disp & 0xFF
        return bytes(self.code)


def make_stub():
    s = Stub(STUB)

    def identity(base):
        s.raw(mov32("fccc", 0x40000))             # value = i * 0x00080008 + 0x00040000
        s.raw(mov32("fcdc", base))
        s.raw(mov32("fccd", base + 2 * TABLE_WORDS))
        loop = "red%x" % base
        s.label(loop)
        s.raw(bytes.fromhex("60"))                # MOV d0,(a0)
        s.raw(mov32("fcc0", 0x80008))             # ADD 0x80008,d0
        s.raw(bytes.fromhex("50"))                # INC4 a0
        s.raw(bytes.fromhex("f191"))              # CMP a0,d1
        s.branch(0xC9, loop)                     # BNE

    def zero(base):
        s.raw(mov32("fcdc", base))
        s.raw(mov32("fccd", base + 2 * TABLE_WORDS))
        loop = "zero%x" % base
        s.label(loop)
        s.raw(bytes.fromhex("6050f191"))          # MOV d0,(a0) ; INC4 a0 ; CMP a0,d1
        s.branch(0xC9, loop)                      # BNE

    def show(bank):
        s.raw(bytes.fromhex("2c%02x%02x" % (bank * 0x11, bank)))   # MOV bank*0x111,d0
        s.raw(mov32("fcdc", GAM1))
        s.raw(bytes.fromhex("60"))                # MOV d0,(a0)
        s.jmp(GET_CHANNEL)                       # tail call, same stack depth

    # no CPU read access to the tables while we write them
    s.raw(mov32("fcdc", VSC_BASE + 0x208))
    s.raw(bytes.fromhex("00"))                    # CLR d0
    s.raw(bytes.fromhex("60"))                    # MOV d0,(a0)
    # write the bank that is not shown, then show it: the visible bank is never touched
    s.raw(mov32("fcdc", GAM1))
    s.raw(bytes.fromhex("74"))                    # MOV (a0),d1
    s.raw(bytes.fromhex("fac92202"))              # CMP 0x222,d1
    s.branch(0xC8, "bank1")                       # BEQ
    s.raw(bytes.fromhex("a500"))                  # CMP 0,d1
    s.branch(0xC8, "bank1")                       # BEQ
    identity(RED_BANK1 + 0x200)
    s.raw(bytes.fromhex("00"))                    # CLR d0
    zero(GREEN_BANK1 + 0x200)
    zero(BLUE_BANK1 + 0x200)
    show(2)
    s.label("bank1")
    identity(RED_BANK1)
    s.raw(bytes.fromhex("00"))                    # CLR d0
    zero(GREEN_BANK1)
    zero(BLUE_BANK1)
    show(1)
    return s.build()


def red_palette(value):
    """ARGB -> the same palette entry with pure red colour and the same brightness."""
    r, g, b = (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF
    y = int(0.299 * r + 0.587 * g + 0.114 * b)
    return (value & 0xFF000000) | (y << 16)


def patch_palettes(m):
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(bytes(m), BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    changed = 0
    for k, p in enumerate(PALETTES):
        o = p - BLOB_B_RT
        for pk, idx, argb in SENTINELS:
            if pk == k:
                check(struct.unpack_from("<I", gui, o + 4 * idx)[0] == argb,
                      "palette %d entry %d differs" % (k, idx))
        for i in range(256):
            v = struct.unpack_from("<I", gui, o + 4 * i)[0]
            nv = red_palette(v)
            if nv != v:
                struct.pack_into("<I", gui, o + 4 * i, nv)
                changed += 1
    c = olycompress.pack(bytes(gui))
    limit = (0x612F1000 - BASE) - (BLOB_B_OFF + 32)
    check(len(c) <= limit, "recompressed blob B does not fit (%d > %d)" % (len(c), limit))
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):BLOB_B_OFF + 32 + csz] = b"\xff" * (csz - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(bytes(m), BLOB_B_OFF) == bytes(gui), "blob B does not decode to the edit")
    print("  red GUI palettes: %d entries" % changed)


def patch_main(main):
    m = bytearray(main)
    stub = make_stub()
    off = HOOK - BASE
    check(bytes(m[off:off + len(HOOK_STOCK)]) == HOOK_STOCK,
          "update request at %#x differs: %s" % (HOOK, bytes(m[off:off + len(HOOK_STOCK)]).hex()))
    o = STUB - BASE
    check(bytes(m[o:o + len(stub)]) == b"\xff" * len(stub), "code cave at %#x is not free" % STUB)
    m[off:off + len(HOOK_STOCK)] = bytes((0xDD,)) + struct.pack("<i", STUB - HOOK) + b"\x00\x00"
    m[o:o + len(stub)] = stub
    print("  red night stub at %#x (%d bytes), hooked from %#x" % (STUB, len(stub), HOOK))
    patch_palettes(m)
    return bytes(m)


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
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                  struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
