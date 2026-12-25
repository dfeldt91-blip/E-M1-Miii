#!/usr/bin/env python3
"""
patch_profile_creator.py - Color Profile editor on the E-M1 Mark III 1.6 using the
stock Color Creator screen as the vehicle (route B).

  MN10300_BIN=.../bin python3 tools/patch_profile_creator.py IN.BIN OUT.BIN [--version 0x1600]

The stock Color Creator editor (SCP INFO on a Picture Mode value -> creator screen,
state 53) is a working wheel UI.  This patch lets the Color Profile Picture Modes
(54..59 = 0x36..0x3b) open it and redirects its saturation bar so it edits the
Color Profile active value of the sector selected by the stock hue ring:

  ring 0x267 (stock, 0..29)  -> sector = min(11, ring / 2)
  bar  0x268                -> value of 0x38d + sector  (-5..5, shown -4..3)

and suppresses the Picture-Mode reset to 21 when OK commits its batch.  No edit
flag is kept in RAM: every stub is stateless and reads the current Picture Mode
through the settings core 0x602cb8f4.

Hook sites (all checked byte for byte):
  0x60e7e5f9  58 08 a0 15 c9 51   SCP INFO creator branch (blob B)
  0x602ca6a5  1c cd 4e 12 f0 14   settings get
  0x602ca855  46 04 82 8f 01      settings set
  0x602cb975  87 8e 1c f1 e2      settings write (commit batch)

Stubs live at 0x600dc000 (free in stock).  Not camera-tested.  Lab: OM-Emu E139
with a runtime overlay (tools/make_lab_patch.py).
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

BASE = 0x60021020
STUB, STUB_END = 0x600DC000, 0x600DD000

ENTRY_SITE, ENTRY_STOCK = 0x60E7E5F9, bytes.fromhex("5808a015c951")
GET_SITE, GET_STOCK = 0x602CA6A5, bytes.fromhex("1ccd4e12f014")
SET_SITE, SET_STOCK = 0x602CA855, bytes.fromhex("4604828f01")
WR_SITE, WR_STOCK = 0x602CB975, bytes.fromhex("878e1cf1e2")

OPEN, NEXT = 0x60E7E5FF, 0x60E7E64E
GETREAL, SETBODY, WRBODY = 0x602CB8F4, 0x602CA85A, 0x602CB97A
SAT0, PM = 0x38D, 0x6F

ENTRY_SRC = """
mov (8,sp),d0
cmp 0x36,d0
blt 1f
cmp 0x3b,d0
bgt 1f
jmp open
1:
cmp 0x15,d0
bne 2f
jmp open
2:
jmp next
"""

GET_SRC = """
exthu d0
cmp 0x268,d0
bne fix
mov PM,d0
call getreal,[d2,d3,a2,a3],20
cmp 0x36,d0
blt stock268
cmp 0x3b,d0
bgt stock268
mov 0x267,d0
call getreal,[d2,d3,a2,a3],20
add d0,d0
cmp 11,d0
ble 1f
mov 11,d0
1:
add SAT0,d0
call getreal,[d2,d3,a2,a3],20
add 4,d0
cmp 0,d0
bge 2f
clr d0
2:
cmp 7,d0
ble 3f
mov 7,d0
3:
ret [],4
stock268:
mov 0x268,d0
fix:
call getreal,[d2,d3,a2,a3],20
ret [],4
"""

SET_SRC = """
mov d1,(4,sp)
mov d0,d2
exthu d0
cmp 0x268,d0
bne sorig
mov PM,d0
call getreal,[d2,d3,a2,a3],20
cmp 0x36,d0
blt sorig
cmp 0x3b,d0
bgt sorig
mov 0x267,d0
call getreal,[d2,d3,a2,a3],20
add d0,d0
cmp 11,d0
ble 1f
mov 11,d0
1:
add SAT0,d0
mov d0,d2
mov (4,sp),d1
add -4,d1
cmp -5,d1
bge 2f
mov -5,d1
2:
cmp 5,d1
ble 3f
mov 5,d1
3:
mov d1,(4,sp)
mov 1,d3
jmp sbody
sorig:
mov 1,d3
jmp sbody
"""

WR_SRC = """
cmp 0x6f,d0
bne orig
cmp 21,d1
bne orig
mov d1,d3
mov 0x6f,d0
call getreal,[d2,d3,a2,a3],20
mov d3,d1
cmp 0x36,d0
blt restore
cmp 0x3b,d0
bgt restore
mov 1,d0
ret [d2,d3],16
restore:
mov 0x6f,d0
orig:
mov d1,d3
mov d3,d2
exthu d0
mov d0,a2
jmp back
"""


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def fix32(code, at):
    """The toolchain encodes 32-bit CALL/JMP operands absolute; the CPU adds the
    instruction address.  Rewrite each d32 to target - instruction address."""
    import mn103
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


def patch(main):
    img = bytearray(modcore.runtime_image(main))
    off = lambda a: a - BASE  # noqa: E731
    check(set(img[off(STUB):off(STUB_END)]) == {0xFF}, "stub area is not free")

    a = STUB
    syms = {"open": OPEN, "next": NEXT, "getreal": GETREAL, "sbody": SETBODY,
            "back": WRBODY, "SAT0": SAT0, "PM": PM}
    for name, src in (("entry", ENTRY_SRC), ("get", GET_SRC), ("set", SET_SRC), ("write", WR_SRC)):
        a = (a + 3) & ~3
        syms[name] = a
        code = asm(src, a, syms)
        img[off(a):off(a) + len(code)] = code
        a += len(code)
    check(a <= STUB_END, "stubs overflow")

    sites = (("entry", ENTRY_SITE, ENTRY_STOCK, syms["entry"]),
             ("get", GET_SITE, GET_STOCK, syms["get"]),
             ("set", SET_SITE, SET_STOCK, syms["set"]),
             ("write", WR_SITE, WR_STOCK, syms["write"]))
    if "--sites" in sys.argv:
        want = set(sys.argv[sys.argv.index("--sites") + 1].split(","))
        sites = tuple(x for x in sites if x[0] in want)
    for _, site, stock, target in sites:
        check(bytes(img[off(site):off(site) + len(stock)]) == stock,
              "bytes at %#x differ from stock" % site)
        j = asm("jmp target", site, {"target": target})
        check(len(j) == 5, "jump at %#x is not 5 bytes" % site)
        img[off(site):off(site) + 5] = j
        for k in range(5, len(stock)):
            img[off(site) + k] = 0xCB

    print("  creator entry accepts PM 0x36..0x3b")
    print("  bar -> 0x%x + min(11, ring/2), PM commit suppressed in profile modes" % SAT0)
    print("  stubs %#x..%#x" % (STUB, a))
    return modcore.rebuild_main(main, bytes(img))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    plains[0] = patch(plains[0])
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
    print("wrote %s  sha256 %s" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
