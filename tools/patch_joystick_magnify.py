#!/usr/bin/env python3
"""Add Magnify to the joystick center button's function list (E-M1 Mark III 1.6).

  python3 tools/patch_joystick_magnify.py IN.BIN OUT.BIN [--version 0x16A0]

The joystick center button is setting 0x5d4 MODE_JOYSTICK_BUTTON.  Its validator
record 0x604e0734 {sid 0x5d4, flags 0x80, list 0x604da314, ap 0, nbytes 6,
elem 2, 0x500} allows three function codes:
  0xc80 Off, 0x55 AF Area Select, 0xce1 Home.
This patch adds 0xd18 Magnify, the same function the other buttons offer.

Three things are needed:

1. Value list.  The stock list sits in a packed table of other settings'
   lists, so a four-value list [Off, AF Area, Home, Magnify] is written to free
   padding and the record repointed (nbytes 6 -> 8).

2. Picker label.  The picker's labels come from a record structure at
   0x6129664c: counts at +2/+4/+6 and list pointers at +0xc/+0x10/+0x14 into
   big shared tables that start with the three stock entries.  The search stops
   at the stock count, so the fourth value has no label.  Four-entry name/help
   and three-entry icon lists are written to free padding and the structure
   repointed with counts 4/3/4.

3. Press action.  The center handler 0x60cc682f runs on the release edge and
   maps the value to an action, but only knows 0x55 and 0xce1.  The stock
   action-0x18 path sets LV+104=0x5a02 and never reaches the zoom display, and
   the center's one-shot descriptor is torn down afterwards.  Instead, eight
   bytes at 0x60cc683f are replaced by a jump to a stub that, for 0xd18, sets a
   flag and returns (Home is kept as stock).  The GUI state update 0x60cd9cc3
   is hooked at its entry: when the flag is set and state+88 is 4 (its normal
   value), it writes 0x5a05 (ZOOM_SCROLL, the enlarged view) to state+88 and
   clears the flag; otherwise it runs the stock prologue with a0 preserved.  state+88 is what 0x60cd9b36 copies into LV+100, so the next
   update enters the enlarged live view; a half-press leaves it.

The flag byte is 0x600d6e00 (free padding, left at 0xff in the image; the stub
writes 1 and the hook clears it to 0).
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_B_OFF, BLOB_B, BLOB_END = 0xc4afe0, 0x60c6c000, 0x612f1000

# Validator record and its three-value function list.
RECORD, LIST = 0x604e0734, 0x604da314
RECORD_STOCK = (0x5d4, 0x80, LIST, 0, 6, 2, 0x500)
LIST_STOCK = (0xc80, 0x55, 0xce1)      # Off, AF Area Select, Home
MAGNIFY = 0xd18                        # button function LV_MAGNIFY

# Picker label structure: counts at +2/+4/+6, list pointers at +0xc/+0x10/+0x14.
LABELS = 0x6129664c
LABELS_STOCK = (3, 2, 3, 0x61295d34, 0x6129604c, 0x612962bc)
COND = 0x61295c40
NAME = [(0xc80, 4, 0x5ae), (0x55, 4, 0xca7), (0xce1, 4, 0xca8), (0xd18, 4, 0x44e)]
ICON = [(0x55, 3, 0x19ca), (0xce1, 3, 0x19c9), (0xd18, 3, 0x40)]
HELP = [(0xc80, 4, 0x5c0), (0x55, 4, 0xcbc), (0xce1, 4, 0xb9c), (0xd18, 4, 0x96b)]

# Press hook: the stock CMP 0xce1 / BNE / MOV 11 path is replaced by a stub.
HOOK, HOOK_STOCK = 0x60cc683f, bytes.fromhex("fa c8 e1 0c c9 66 8a 0b")
HOOK_CODE = bytes.fromhex("fc dc 00 6c 0d 60 f0 f4")   # mov stub,a0 ; jmp (a0)
STUB = 0x600d6c00
STUB_CODE = bytes.fromhex(
    "fa c8 e1 0c"        # cmp 0xce1,d0
    "c8 12"              # beq home
    "fa c8 18 0d"        # cmp 0xd18,d0
    "c9 16"              # bne ret
    "85 01"              # mov 1,d1
    "fc 85 00 6e 0d 60"  # mov d1,(flag)
    "ca 0c"              # bra ret
    "8a 0b"              # home: mov 0x0b,d2 (action AF_HOME)
    "fc dc 47 68 cc 60"  # mov 0x60cc6847,a0
    "f0 f4"              # jmp (a0)
    "fc dc a9 68 cc 60"  # ret: mov 0x60cc68a9,a0
    "f0 f4")             # jmp (a0)

# State hook at the entry of the GUI state copy (a0 = state, a1 = LV).
STATE_SITE = 0x60cd9cc3
STATE_STOCK = bytes.fromhex("97 43 04 47 08 23 68 73")   # prologue + MOV (a3),d0
STATE_HOOK = bytes.fromhex("fc de 00 6d 0d 60 f0 f6")    # mov state_stub,a2 ; jmp (a2)
STATE_STUB = 0x600d6d00
STATE_STUB_CODE = bytes.fromhex(
    "97"                 # mov a1,a3
    "43 04"              # mov a0,(4,SP)
    "47 08"              # mov a1,(8,SP)
    "23 68"              # add 104,a3
    "92"                 # mov a0,a2
    "22 58"              # add 88,a2
    "72"                 # mov (a2),d0        the current GUI zoom state
    "a0 04"              # cmp 4,d0           (the normal value)
    "c9 1f"              # bne normal
    "fc a5 00 6e 0d 60"  # mov (flag),d1
    "a5 01"              # cmp 1,d1
    "c9 15"              # bne normal
    "04"                 # clr d1
    "fc 85 00 6e 0d 60"  # mov d1,(flag)
    "2c 05 5a"           # mov 0x5a05,d0   (ZOOM_SCROLL, enlarged)
    "62"                 # mov d0,(a2)     state+88 = 0x5a05
    "fc dd 09 9d cd 60"  # mov 0x60cd9d09,a1
    "f0 f5"              # jmp (a1)
    "73"                 # normal: mov (a3),d0  (restore d0 for 0x60cd9ccb)
    "fc dd cb 9c cd 60"  # mov 0x60cd9ccb,a1  (a0 must survive)
    "f0 f5")             # jmp (a1)
FLAG = 0x600d6e00


def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def entries(rows):
    return b"".join(struct.pack("<IHHI", code, kind, label, COND) for code, kind, label in rows)


def patch(main):
    m = bytearray(main)

    # --- main block: validator list, stubs and label lists ---------------
    check(struct.unpack_from("<HHIIHHI", m, off(RECORD)) == RECORD_STOCK, "joystick button record differs")
    check(struct.unpack_from("<3H", m, off(LIST)) == LIST_STOCK, "joystick button list differs")
    new_list = LIST_STOCK + (MAGNIFY,)
    areas = [(STUB, len(STUB_CODE)), (NEW_NAME, 12 * len(NAME)),
             (NEW_ICON, 12 * len(ICON)), (NEW_HELP, 12 * len(HELP)),
             (STATE_STUB, len(STATE_STUB_CODE)), (FLAG, 1)]
    for a, n in areas:
        check(set(m[off(a):off(a) + n]) == {0xff}, "free area at %#x not 0xff" % a)
    m[off(STUB):off(STUB) + len(STUB_CODE)] = STUB_CODE
    m[off(STATE_STUB):off(STATE_STUB) + len(STATE_STUB_CODE)] = STATE_STUB_CODE
    m[off(NEW_NAME):off(NEW_NAME) + 12 * len(NAME)] = entries(NAME)
    m[off(NEW_ICON):off(NEW_ICON) + 12 * len(ICON)] = entries(ICON)
    m[off(NEW_HELP):off(NEW_HELP) + 12 * len(HELP)] = entries(HELP)
    struct.pack_into("<4H", m, off(0x600d6be0), *new_list)
    struct.pack_into("<I", m, off(RECORD) + 4, 0x600d6be0)
    struct.pack_into("<H", m, off(RECORD) + 12, 2 * len(new_list))

    # --- blob B: press hook, state hook and picker label structure -------
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    g = lambda a: a - BLOB_B  # noqa: E731
    check(bytes(gui[g(HOOK):g(HOOK) + len(HOOK_STOCK)]) == HOOK_STOCK, "joystick handler differs")
    check(bytes(gui[g(STATE_SITE):g(STATE_SITE) + len(STATE_STOCK)]) == STATE_STOCK, "state update differs")
    got = (struct.unpack_from("<HHH", gui, g(LABELS) + 2) +
           struct.unpack_from("<III", gui, g(LABELS) + 0xc))
    check(got == LABELS_STOCK, "picker label structure differs")
    gui[g(HOOK):g(HOOK) + len(HOOK_CODE)] = HOOK_CODE
    gui[g(STATE_SITE):g(STATE_SITE) + len(STATE_HOOK)] = STATE_HOOK
    struct.pack_into("<HHH", gui, g(LABELS) + 2, 4, 3, 4)
    struct.pack_into("<III", gui, g(LABELS) + 0xc, NEW_NAME, NEW_ICON, NEW_HELP)

    c = olycompress.pack(bytes(gui))
    check(len(c) <= off(BLOB_END) - (BLOB_B_OFF + 32), "recompressed blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(gui), "blob B does not decode back to the edit")

    print("  joystick center button: %s -> %s" %
          (", ".join("%#x" % v for v in LIST_STOCK), ", ".join("%#x" % v for v in new_list)))
    print("  picker labels: name/icon/help 3/2/3 -> 4/3/4")
    print("  press stub %d B at %#x; state hook %d B at %#x" %
          (len(STUB_CODE), STUB, len(STATE_STUB_CODE), STATE_STUB))
    return bytes(m)


NEW_NAME, NEW_ICON, NEW_HELP = 0x600d6c40, 0x600d6c80, 0x600d6cc0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    new_main = patch(blocks[0]["plain"])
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
