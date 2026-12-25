#!/usr/bin/env python3
"""
patch_profile_testlook.py - bake three distinct Color Profile looks into the E-M1 Mark III 1.6.

  MN10300_BIN=.../bin python3 tools/patch_profile_testlook.py IN.BIN OUT.BIN [--one INDEX=VALUE ...]

IN.BIN must be the official 1.6 firmware, optionally already carrying the Color
Profile mode enablement (tools/patch_profile_modes.py); the hook site itself is
checked against stock either way.

What it does: hooks the settings getter 0x602ca6a5 and, on every call, writes a
36-value table into the three Color Profile presets (property 0xf6fa, items
0x399..0x3bc) and the first 12-value look into the active mirror (property
0xf6ea, items 0x38d..0x398) before running the stock getter.

The three looks, in sector order (setting index i = 0x38d+i = sector i:
yellow, orange, orange-red, red, magenta, violet, blue, blue-cyan, cyan,
green-cyan, green, yellow-green):

  set 1 - TEAL & ORANGE (also the active mirror 0xf6ea)
      [ 2,  5,  5,  3, -2, -3, -4, -2,  1,  2,  0,  1]
  set 2 - FOREST (greens pushed, others reduced)
      [-2, -4, -4, -4, -3, -3, -2,  0,  2,  4,  5,  4]
  set 3 - WARM (warm colours saturated more, others reduced)
      [ 5,  5,  4,  4,  2, -3, -5, -5, -4, -3, -2,  1]

Each look mixes strong negatives (-5/-4) and strong positives (+4/+5); set 1
and set 2 also contain a 0 (set 3 as given by the owner has none).

Selector: the stub writes the Color Profile selector property 0xf6b1/0
(setting 0x386) = clamp(PM - 0x35, 1, 3): PM 54/55/56 (0x36/0x37/0x38 =
Color Profile 1/2/3) select preset 1/2/3, other PMs clamp to 1 or 3. PM is the
value of the core getter 0x602cb8f4(id 0x6f = MODE_COLORTONE): the stub keeps
the stock core call at its end and, when the requested SID is 0x6f, stores its
result in a one-byte slot (0x600dc428, init 1); every other call re-uses that
slot. The stock call is reused because a second, nested core call from inside
the hook is not safe (the OM-Emu HLE refuses a nested ported call and the boot
dies). The three Color Profile ONOFFs 0x40e/0x40f/0x410 (property 0xf911/0..2)
are forced to 1.

Gradation follows the selected set: the stub resolves the Gradation property
0x8eb9/0 (setting 0x69, MODE_TONE) and writes the set's raw value only when the
byte differs from it (so the write is not repeated on every call):

    set 1 = Normal   (raw  0)
    set 2 = High Key (raw  1)
    set 3 = Low Key  (raw -1 = 0xff)

The stock validator list holds 4 entries [0, 0, 1, -1]; Auto is the separate
0x9961 flag. With tools/patch_art_gradation.py installed the list is extended
to 25 entries (raw 3..23: the 19 designed curves at 3..21 and the two user slots
at 22/23), so any of those raw values can be substituted for the three targets;
with the stock list only the 4 stock values apply.

The still image path reads 0xf6ea directly; the live-view preview packer
(0x609ec110 kind 5) reads the selected preset 0x399+12*(0x386-1).., which is why
the presets are filled too.

The getter hook alone does not cover live view: the preview packer reads the
presets through the sibling getter wrapper 0x602ca8c5, which shares the core
0x602cb8f4 but never enters 0x602ca6a5, so a later settings re-apply can leave
the preview reading stale preset values while the still path is repaired. A
second hook therefore sits on the kind-5 payload builder 0x60302f74: the stub
overwrites the 12 profile bytes of its source buffer with look 1 (the active
mirror's values; the 13th source byte is the colour cursor and is left stock)
and then replays the two displaced instructions. Lab-verified in OM-Emu E139:
with kind 5 the packer stages fb fb fb 05 fb fb fb fb fb fb fb fb 80 and the
builder emits 00 00 00 0a 00 00 00 00 00 00 00 00 00 (12 values v -> v+5,
cursor fallback).

Value indices are SETTING indices 0x38d+i, i = 0..11. They are also the visual
sector numbers (the request array at builder request +0x718 is in sector
order; the internal 24-byte records use the permuted order
r = sector 2*(r%6)+r/6, so the two permutations cancel):

    i   setting   sector       i   setting   sector
    0   0x38d     yellow       6   0x393     blue
    1   0x38e     orange       7   0x394     blue-cyan
    2   0x38f     orange-red   8   0x395     cyan
    3   0x390     red          9   0x396     green-cyan
    4   0x391     magenta     10   0x397     green
    5   0x392     violet      11   0x398     yellow-green

--one INDEX=VALUE overrides one index of look 1 (the active mirror and preset
1); giving any --one starts look 1 from all -5. Values must be in -5..+5 (the
editor's legal s16 list).

Hook sites: 0x602ca6a5 stock bytes 1c cd 4e 12 f0 14; 0x60302f74 stock bytes
47 18 fc cc 0f 00 03 00. Stubs at 0x600dc000 and 0x600dc200 (free in stock),
36-value look table + 4-byte gradation target table + PM slot at 0x600dc400.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))
import olyfw  # noqa: E402
import modcore  # noqa: E402
import patch_aspect  # noqa: E402
import mn103  # noqa: E402

BASE = 0x60021020
STUB = 0x600DC000
TAPER = 0x600DC400
PMSLOT = TAPER + 40
HOOK, HOOK_STOCK = 0x602CA6A5, bytes.fromhex("1ccd4e12f014")
CORE = 0x602CB8F4
# Live-view kind-5 payload builder 0x60302f74: first 8 bytes MOV a1,(24,sp);
# MOV 0x3000f,d0. The stub replays them and jumps back at the MOV's end.
PACK, PACK_STOCK = 0x60302F74, bytes.fromhex("4718fccc0f000300")
PACK_BACK = 0x60302F7C
STUB2 = 0x600DC200
# Value index i = setting 0x38d+i = visual sector i (see the table in the docstring).
SECTORS = ("yellow", "orange", "orange-red", "red", "magenta", "violet",
           "blue", "blue-cyan", "cyan", "green-cyan", "green", "yellow-green")
LOOKS = (
    (2, 5, 5, 3, -2, -3, -4, -2, 1, 2, 0, 1),      # set 1 TEAL & ORANGE
    (-2, -4, -4, -4, -3, -3, -2, 0, 2, 4, 5, 4),    # set 2 FOREST
    (5, 5, 4, 4, 2, -3, -5, -5, -4, -3, -2, 1),     # set 3 WARM
)
SETNAMES = ("TEAL & ORANGE", "FOREST", "WARM")
# Raw Gradation list values, indexed by set (0 unused): Normal, High Key, Low Key.
GRADATION = (0, 0, 1, -1)
GNAMES = ("", "Normal", "High Key", "Low Key")

SRC = """
add -16,sp
mov d0,(12,sp)
mov d2,(8,sp)
mov a2,(4,sp)
mov d3,(sp)
mov 0xf6ea,d1
mov d1,a0
lsr 4,d1
asl 3,d1
mov 0xa26a3dc8,a0
add d1,a0
movhu (a0),d1
cmp 0xf6ea,d1
bne 1f
mov (4,a0),a1
cmp 0,a1
beq 1f
mov taper,a2
clr d3
clr d2
2:
movbu (d3,a2),d0
extb d0
movhu d0,(d2,a1)
inc d3
add 2,d2
cmp 12,d3
bcs 2b
1:
mov 0xf6fa,d1
mov d1,a0
lsr 4,d1
asl 3,d1
mov 0xa26a3dc8,a0
add d1,a0
movhu (a0),d1
cmp 0xf6fa,d1
bne 3f
mov (4,a0),a1
cmp 0,a1
beq 3f
mov taper,a2
clr d3
clr d2
4:
movbu (d3,a2),d0
extb d0
movhu d0,(d2,a1)
inc d3
add 2,d2
cmp 36,d3
bcs 4b
3:
mov pmslot,a2
movbu (a2),d1
add -0x35,d1
cmp 1,d1
bge 5f
mov 1,d1
5:
cmp 3,d1
ble 6f
mov 3,d1
6:
mov 0xf6b1,d0
mov d0,a0
lsr 4,d0
asl 3,d0
mov 0xa26a3dc8,a0
add d0,a0
movhu (a0),d0
cmp 0xf6b1,d0
bne 7f
mov (4,a0),a1
cmp 0,a1
beq 7f
mov d1,d0
movbu d0,(a1)
7:
mov 0x8eb9,d0
mov d0,a0
lsr 4,d0
asl 3,d0
mov 0xa26a3dc8,a0
add d0,a0
movhu (a0),d0
cmp 0x8eb9,d0
bne 8f
mov (4,a0),a1
cmp 0,a1
beq 8f
movbu (a1),d0
mov grtab,a2
movbu (d1,a2),d2
cmp d2,d0
beq 8f
mov d2,d0
movbu d0,(a1)
8:
mov 0xf911,d0
mov d0,a0
lsr 4,d0
asl 3,d0
mov 0xa26a3dc8,a0
add d0,a0
movhu (a0),d0
cmp 0xf911,d0
bne 9f
mov (4,a0),a1
cmp 0,a1
beq 9f
mov 1,d0
movbu d0,(a1)
movbu d0,(1,a1)
movbu d0,(2,a1)
9:
mov (12,sp),d1
cmp 0x6f,d1
bne 10f
mov 1,d1
mov pmslot,a0
movbu d1,(1,a0)
10:
mov (12,sp),d0
mov (8,sp),d2
mov (4,sp),a2
mov (sp),d3
add 16,sp
exthu d0
call core,[d2,d3,a2,a3],20
mov pmslot,a0
movbu (1,a0),d1
cmp 0,d1
beq 11f
clr d1
movbu d1,(1,a0)
movbu d0,(a0)
11:
ret [],4
"""


# Kind-5 builder entry: a1 = source (12 profile bytes + cursor), a0 = dest.
# d0/d2/d3/a2 are (re)initialised by the builder before any use, so only a1
# must survive the stub. The 12 profile bytes are forced from the first look;
# the cursor byte (a1+12) is left stock.
SRC2 = """
cmp 0,a1
beq 1f
mov taper,a2
clr d3
2:
movbu (d3,a2),d0
movbu d0,(d3,a1)
inc d3
cmp 12,d3
bcs 2b
1:
mov a1,(24,sp)
mov 0x3000f,d0
jmp back
"""


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def fix32(code, at):
    out = bytearray(code)
    o = 0
    while o < len(out):
        d = mn103.decode(out, o, at + o)
        if d is None:
            o += 1
            continue
        ln, txt, info = d
        if txt and txt.split()[0] in ("CALL", "JMP") and info and "d32" in info.get("vals", {}):
            v = struct.unpack_from("<I", out, o + 1)[0]
            struct.pack_into("<I", out, o + 1, (v - (at + o)) & 0xFFFFFFFF)
        o += ln
    return bytes(out)


def asm(src, at, syms):
    import re
    for k, v in syms.items():
        src = re.sub(r"\b%s\b" % re.escape(k), "%#x" % v, src)
    return fix32(patch_aspect.assemble_syms(src, at, {}), at)


def patch(main, values):
    check(len(values) == 36, "the look table is three 12-value looks")
    img = bytearray(modcore.runtime_image(main))
    off = lambda a: a - BASE  # noqa: E731
    check(bytes(img[off(HOOK):off(HOOK) + len(HOOK_STOCK)]) == HOOK_STOCK,
          "getter entry differs from stock")
    code = asm(SRC, STUB, {"taper": TAPER, "grtab": TAPER + 36, "pmslot": PMSLOT, "core": CORE})
    check(set(img[off(STUB):off(STUB) + len(code)]) == {0xFF}, "stub area is not free")
    check(STUB + len(code) <= STUB2, "getter stub overlaps the payload stub")
    img[off(STUB):off(STUB) + len(code)] = code
    tab = (bytes((v & 0xFF) for v in values) + bytes((v & 0xFF) for v in GRADATION)
           + bytes([1, 0]))  # last PM seen by the 0x6f getter + capture flag
    check(set(img[off(TAPER):off(TAPER) + len(tab)]) == {0xFF}, "table area is not free")
    img[off(TAPER):off(TAPER) + len(tab)] = tab
    j = asm("jmp target", HOOK, {"target": STUB})
    check(len(j) == 5, "hook jump is not 5 bytes")
    img[off(HOOK):off(HOOK) + 5] = j
    img[off(HOOK) + 5] = 0xCB
    print("  getter hook %#x -> %#x" % (HOOK, STUB))
    check(bytes(img[off(PACK):off(PACK) + len(PACK_STOCK)]) == PACK_STOCK,
          "payload builder entry differs from stock")
    code2 = asm(SRC2, STUB2, {"taper": TAPER, "back": PACK_BACK})
    check(set(img[off(STUB2):off(STUB2) + len(code2)]) == {0xFF}, "stub2 area is not free")
    check(len(code2) < TAPER - STUB2, "stub2 overlaps the table")
    img[off(STUB2):off(STUB2) + len(code2)] = code2
    j2 = asm("jmp target", PACK, {"target": STUB2})
    check(len(j2) == 5, "payload hook jump is not 5 bytes")
    img[off(PACK):off(PACK) + 5] = j2
    print("  payload hook %#x -> %#x (replays at %#x)" % (PACK, STUB2, PACK_BACK))
    print("  getter stub %d B, payload stub %d B" % (len(code), len(code2)))
    for s in range(3):
        print("  set %d %-13s gradation %-8s %+d" %
              (s + 1, SETNAMES[s], GNAMES[s + 1], GRADATION[s + 1]))
        for i in range(12):
            print("    %2d  %#5x  %-11s %+d" %
                  (s * 12 + i, 0x38d + i, SECTORS[i], values[s * 12 + i]))
    return modcore.rebuild_main(main, bytes(img))


def parse_values(argv):
    vals = [v for look in LOOKS for v in look]
    ones = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--one":
            if i + 1 >= len(argv):
                sys.exit("--one needs INDEX=VALUE")
            ones.append(argv[i + 1])
            i += 2
            continue
        if a.startswith("--one="):
            ones.append(a.split("=", 1)[1])
        i += 1
    if ones:
        vals[:12] = [-5] * 12
    for spec in ones:
        try:
            k, v = spec.split("=", 1)
            k, v = int(k, 0), int(v, 0)
        except ValueError:
            sys.exit("bad --one %r, want INDEX=VALUE" % spec)
        if not 0 <= k <= 11:
            sys.exit("--one index %d out of range 0..11" % k)
        if not -5 <= v <= 5:
            sys.exit("--one value %d out of range -5..+5" % v)
        vals[k] = v
    return vals


def main(argv):
    vals = parse_values(argv)
    # drop --one and its INDEX=VALUE argument
    clean, skip = [], False
    for a in argv:
        if skip:
            skip = False
            continue
        if a == "--one":
            skip = True
            continue
        if a.startswith("--one="):
            continue
        clean.append(a)
    args = clean
    if len(args) < 2:
        print(__doc__)
        return 1
    src, dst = args[0], args[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    check(blocks[0]["info"]["model"] == 0x1390, "input is not an E-M1 III firmware")
    plains = [b["plain"] for b in blocks]
    plains[0] = patch(plains[0], vals)
    ver = int(args[args.index("--version") + 1], 0) if "--version" in args else None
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
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
