#!/usr/bin/env python3
"""Monochrome Creator in the Monotone picture-mode slot (E-M1 Mark III 1.6).

  python3 tools/patch_mono_creator.py IN.BIN OUT.BIN [--no-scp] [--keep-colour] [--symmetric] [--version 0x16A0]

Picture Mode is setting 0x6f.  Its validator record 0x604da7bc
{0x6f, 0x80, list 0x604bc4f4, alt 0x604ae834, 1664 B, elem 64, type 6} has 26
64-byte entries {u16 pipeline mode, u16 slot}: entry 5 is stock Monotone
{pipeline 5, slot 0} with component byte 1 at +4.

Pipeline (always):
  entry 5 +0 pipeline 5 -> 12 (the type the imgpro builder handles as Mono
  Profile), +4 stays 1 = creator profile SET1.

Why pipeline 12 matters: the imgpro parameter builder 0x60418d51 copies the
creator fields only when the effective picture-mode type is 12: snapshot
+26118 level, +26119 grain, +26120 shading -> parameter block
+5550..+5552.  The snapshot fields come from properties 0xf7a9, 0xf769 and
0xf7c9.  Stock Monotone is type 5, so the gate `CMP 12,d0` discards all three.

SCP controls (unless --no-scp): the Monochrome picture mode's two SCP cells
("Color Filter" and "Monochrome Color") edit settings 0x80/0x82 and 0x81/0x83.
The property map 0x604e4d90 is remapped so those cells feed the creator:
  0x80 -> 0xf769/0  (film grain)      0x3ce -> 0xf769/1
  0x81 -> 0xf7c9/0  (vignette/shading) 0x3dc -> 0xf7c9/1
0x80's list is cut to the four grain values [0..3].  0x81 keeps its five stock
values 0..4, so every step keeps a label and the picker remembers the stored
value; the imgpro shading copy at 0x60419191 is hooked to a stub that negates
the value, so the SCP cell runs Off, -1, -2, -3, -4 with no white side.  The
stub uses only d0 (the next instruction overwrites d0).  The theoretical
darkest value is -5; it would need a sixth, unlabelled step.  --symmetric keeps
the stock [-5..+5] range and no stub.  The SCP gives Off/Low/Medium/High grain
(the stock filter labels N/Ye/Or/R/G) and the dark shading ramp (the stock
colour labels).

The colour cell writes the same value to 0x83 MODE_MONOTONECOLOR as well, so
its stock Sepia/Blue/Purple/Green toning changes together with the shading
(and the six extra shading values write out-of-range colour values).  The patch
also moves 0x83 to property index 1, which the snapshot does not read, so the
cell only changes the shading; --keep-colour keeps the stock toning.

Verified in the E-M1 III emulator (OM-Emu): the SCP cells change 0x80/0x81 and
the property getter 0x6005fa9c(0xf769/0xf7c9, 0) returns those values, while
the converted Picture Mode still selects with 0x6f = 3.  Not tested on a
camera; the emulator does not run the image path, so the rendered grain and
vignette are not measured.

The alt/GUI value of entry 5 is left at 3 (Monochrome).  The SCP Picture Mode
stepper only accepts the stock simple values 0..7 and stores 7 (i-Finish) when
the alt is changed to 0x39 (Mono Profile 1), so the entry would no longer be
selected.  --gui N writes another alt value for experiments.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402

BASE = 0x60021020

RECORD = 0x604da7bc
RECORD_STOCK = (0x6f, 0x80, 0x604bc4f4, 0x604ae834, 1664, 64)
LIST, ALT, ENTRY = 0x604bc4f4, 0x604ae834, 5
ENTRY_STOCK = (5, 0, 1, 0)          # pipeline, slot, component byte, pad
ENTRY_CREATOR = (12, 0, 1, 0)       # pipeline 12, profile SET1
ALT_STOCK = 3                      # GUI value of the entry (Monochrome)

PROP_MAP = 0x604e4d90
PROP_EDITS = [                     # setting, stock property, new property/index
    (0x3ce, 0xf769, (0xf769, 1)),   # active grain -> unused index
    (0x80, 0x95f1, (0xf769, 0)),    # Mono filter (mono) -> grain
    (0x3dc, 0xf7c9, (0xf7c9, 1)),   # active shading -> unused index
    (0x81, 0x9601, (0xf7c9, 0)),    # Mono colour (mono) -> shading
]
PROP_COLOUR = (0x83, 0x9661, (0xf7c9, 1))   # stock mono toning -> unused index
VAL_80 = 0x604dc058                 # validator record of 0x80: 5 values
VAL_80_N = 5
VAL_81 = 0x604dc0e4                 # validator record of 0x81: 5 values
VAL_81_STOCK = (0x604d9129, 5)
VAL_81_SYMMETRIC = (0x604d9f96, 11)  # the [-5..+5] list of 0x3dd (white and dark)
# Dark-only ramp.  The camera's shading field is signed: negative darkens,
# positive whitens (owner test: white right of Normal, dark left).  The cell
# keeps its five stock values 0..4 (all labelled, so the picker remembers its
# position); a stub in the imgpro builder negates the value, giving Off, -1
# -2, -3, -4.  Only d0 is used: the next instruction overwrites d0 anyway.
# The theoretical darkest value is -5; a sixth value would have no label.
HOOK = 0x60419191
HOOK_STOCK = bytes.fromhex("fa4008665c10fa50")   # shading copy into +5552
BACK = 0x6041919b
STUB = 0x600d729c                  # 0xff padding in the main block


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch(main, scp=True, gui=None, keep_colour=False, symmetric=False):
    m = bytearray(main)
    check(struct.unpack_from("<HHIIHH", m, off(RECORD)) == RECORD_STOCK,
          "Picture Mode record differs")
    check(struct.unpack_from("<4H", m, off(LIST) + 64 * ENTRY) == ENTRY_STOCK,
          "Monotone list entry differs")
    check(struct.unpack_from("<I", m, off(ALT) + 4 * ENTRY)[0] == ALT_STOCK,
          "Monotone alt value differs")
    struct.pack_into("<4H", m, off(LIST) + 64 * ENTRY, *ENTRY_CREATOR)
    if gui is not None:
        struct.pack_into("<I", m, off(ALT) + 4 * ENTRY, gui)
    print("  Picture Mode entry %d: pipeline %d -> %d (profile SET1)%s" %
          (ENTRY, ENTRY_STOCK[0], ENTRY_CREATOR[0],
           "" if gui is None else ", GUI %d -> %d" % (ALT_STOCK, gui)))

    if not scp:
        return bytes(m)
    for sid, stock, new in PROP_EDITS + ([] if keep_colour else [PROP_COLOUR]):
        got = struct.unpack_from("<HH", m, off(PROP_MAP) + 4 * sid)
        check(got == (stock, 0), "property map %#x is %s, not %#x/0" % (sid, got, stock))
        struct.pack_into("<HH", m, off(PROP_MAP) + 4 * sid, *new)
    check(struct.unpack_from("<H", m, off(VAL_80) + 12)[0] == VAL_80_N,
          "0x80 value count differs")
    struct.pack_into("<H", m, off(VAL_80) + 12, 4)
    check((struct.unpack_from("<I", m, off(VAL_81) + 4)[0],
           struct.unpack_from("<H", m, off(VAL_81) + 12)[0]) == VAL_81_STOCK,
          "0x81 value list differs")
    if symmetric:
        struct.pack_into("<I", m, off(VAL_81) + 4, VAL_81_SYMMETRIC[0])
        struct.pack_into("<H", m, off(VAL_81) + 12, VAL_81_SYMMETRIC[1])
        print("  SCP: 0x80 -> grain (4 values), 0x81 -> shading (-5..+5)%s" %
              (", 0x83 toning kept" if keep_colour else ", 0x83 toning decoupled"))
        return bytes(m)
    stub = (bytes.fromhex("fa400866")          # movbu (26120,a0),d0
            + bytes.fromhex("f230")            # not d0
            + bytes.fromhex("2801")            # add 1,d0   (d0 = -d0)
            + bytes.fromhex("5c10")            # mov (16,SP),a0
            + bytes.fromhex("fa50b015")        # movbu d0,(5552,a0)
            + bytes.fromhex("fcdc") + struct.pack("<I", BACK) + bytes.fromhex("f0f4"))
    hook = bytes.fromhex("fcdc") + struct.pack("<I", STUB) + bytes.fromhex("f0f4")
    check(bytes(m[off(HOOK):off(HOOK) + len(HOOK_STOCK)]) == HOOK_STOCK, "shading copy differs")
    check(len(hook) <= len(HOOK_STOCK), "hook too long")
    check(set(m[off(STUB):off(STUB) + len(stub)]) == {0xff}, "stub area not 0xff")
    m[off(HOOK):off(HOOK) + len(hook)] = hook
    m[off(STUB):off(STUB) + len(stub)] = stub
    print("  SCP: 0x80 -> grain (4 values), 0x81 -> shading Off,-1..-4 (5 labelled values, dark only)%s" %
          (", 0x83 toning kept" if keep_colour else ", 0x83 toning decoupled"))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    gui = int(argv[argv.index("--gui") + 1], 0) if "--gui" in argv else None
    new_main = patch(blocks[0]["plain"], "--no-scp" not in argv, gui, "--keep-colour" in argv,
                     "--symmetric" in argv)
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), new_main if i == 0 else b["plain"], bytes(tail))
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
