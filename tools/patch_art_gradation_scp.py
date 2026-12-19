#!/usr/bin/env python3
"""Gradation in the SCP while an ART filter is active (E-M1 Mark III 1.6).

  MN10300_BIN=... python3 tools/patch_art_gradation_scp.py IN.BIN OUT.BIN [--version 0x1715]
                                                          [--clone-gui GUI]...

--clone-gui GUI enrolls an ART GUI value (e.g. 0xb Light Tone) in the base family
(0x16a, Pop Art): the Art GUI -> family map is relocated with an extra {GUI, 0x16a}
entry and the fill routine's map reference and 12-entry bound are repointed, so the
filter resolves the base's slot-21 Art Effect and the stub gives it slot-22 Gradation.
It keeps its own name, icon, job key and image parameters. Without the option the
output is exactly the plain base patch.

The per-picture-mode SCP fill routine 0x60e07844 assigns the 42 SCP cells for the
current picture mode. Slot 22 (0x132 Effect Level) comes from the 4-entry table
0x611d6800 with default 0xc80; in ART mode that table usually has no entry (Pop
Art, Pale & Light, Daydream, ...), so the cell is an art-effect placeholder. This
patch makes slot 22 resolve to setting 0x69 (MODE_TONE, Gradation) for ART
picture modes that had no slot-22 parameter:

  0x60e07bf8  5c 0c            MOV (12,SP),a0
  0x60e07bfa  2e 80 0c         MOV 0xc80,d2
  0x60e07bfd  f8 7c 2c         MOVHU d3,(44,a0)      ; slot 22 = d3
  ->
  0x60e07bf8  dc ....          JMP 0x612e0000        ; + 3 nop (0xcb)

The stub at 0x612e0000 (free blob-B tail) scans the 12-entry Art GUI -> family
map 0x611d6a44 for the current picture-mode value (24,SP); when it matches and d3
is still the 0xc80 default it sets d3 = 0x69, then redoes the stock three
instructions and jumps back to 0x60e07c00. Standard picture modes and ART
filters that own a real slot-22 parameter (table entries 0x12a, 0x80, 0x372,
0x1cc) keep stock behaviour.

Second edit, same blob: pressing OK on a cell opens the direct-function editor
looked up by the cell id. The SCP OK handler 0x60e7bef5 asks the SCP object for
its display id (method 0x60e06267: the id at the cursor row, stored at
0x61ea0508) and then 0x60e7062d searches the kind-0x12 entry of table
0x61243ed8, a 227-entry list of 24-byte records {display id, 0x1b, setting id,
0x42, 0x17, 0} at 0x61240310. 0x69 has no record, so a 0x69 cell opens an inert
screen. The list is copied to the blob-B tail at 0x612e0100 with one appended
record {0x69, 0x1b, 0x69, 0x42, 0x17, 0} and the table entry is repointed and
counted 228; the old list stays in place for any other reader. The dial on that
screen then writes setting 0x69 (property 0x8eb9/0).

Everything is inside blob B (0x60c6c000, header at main offset 0xc4afe0): the
blob is unpacked, edited, repacked with olycompress and verified to decode back,
then every block checksum is rebuilt with olyfw.build_block. The tool refuses a
firmware that is not the official 1.6 file.

Verified in OM-Emu (docs/ART_GRADATION_SCP_PATCH.md): in ART mode OK on the
patched cell opens the Gradation editor and the dial writes 0x69. Not proven on
a camera.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF, BLOB_B_END = 0x60c6c000, 0xc4afe0, 0x612f1000
SITE, SITE_STOCK, BACK = 0x60e07bf8, bytes.fromhex("5c0c2e800cf87c2c"), 0x60e07c00
ART_MAP, ART_N = 0x611d6a44, 12              # {u32 GUI value, u32 family}, Pop Art 8 -> 0x16a ...
ART_MAP_STOCK = bytes.fromhex(
    "080000006a0100000a0000006d0100000c0000006b0100000d0000006c010000"
    "0e000000510200000f0000006e010000110000006f0100001200000070010000"
    "13000000d30100001a000000910200001b000000930200003c0000008f050000")
STUB, STUB_ROOM = 0x612e0000, 64             # free tail 0x612d47b8..0x612f1000 (all 0xff)
DEFAULT = 0xc80                              # the stock "no table entry" slot value
# ART_SCP_FORCE_TONE=1: for ART picture modes always write 0x69 into slot 22, even when the
# mode has a real slot-22 parameter (e.g. Pale & Light's Color Filter cell).  The cell is then
# the Gradation cell; the parameter it replaces is no longer reachable there.
FORCE_TONE = os.environ.get("ART_SCP_FORCE_TONE") == "1"
# Base-template option (--clone-gui): enroll an ART GUI value in the base family so the
# filter inherits the base's SCP tone cells. The fill routine scans ART_MAP (bounded at
# ART_N) to turn a GUI value into family<<16|subtype for slot 21, and the stub scans it
# to recognise ART for slot 22; both are repointed to the extended map.
BASE_GUI, BASE_FAMILY = 8, 0x16a              # Pop Art
MAP_SITE, MAP_SITE_STOCK = 0x60e07c7c, bytes.fromhex("fcd3446a1d61")   # ADD 0x611d6a44,a3
MAP_BOUND, MAP_BOUND_STOCK = 0x60e07ca8, bytes.fromhex("aa0c")        # CMP 12,d2
MAP_NEW = 0x612e1680                         # free tail after the relocated direct-function list
# SCP OK handler direct-function list: table 0x61243ed8 entry 6 is
# {u32 kind 0x12, u32 list 0x61240310, u16 227}; the 227 records are 24 B
# {display id, 0x1b, setting id, 0x42, 0x17, 0}. The display id is the cell id at
# the cursor (0x61ea0508), so a 0x69 cell needs a record here to open the
# Gradation editor; entry 123 is the 0x138 record.
LIST, LIST_N, LIST_ENT = 0x61240310, 227, 24
TABLE_ENTRY = 0x61243ed8 + 12 * 6
TONE_ENTRY = 123
LIST_NEW = 0x612e0100                       # free tail after the stub
GRAD_ENTRY = struct.pack("<6I", 0x69, 0x1b, 0x69, 0x42, 0x17, 0)
STUB_SRC = """mov (12,sp),a0
mov %(def)#x,d2
mov (24,sp),d1
clr d0
mov tab,a1
1:
mov (a1),a2
cmp a2,d1
beq 2f
add 8,a1
inc d0
cmp %(n)d,d0
blt 1b
bra out
2:
cmp %(def)#x,d3
bne out
mov 0x69,d3
out:
movhu d3,(44,a0)
jmp back
"""


STUB_SRC_FORCE = """mov (12,sp),a0
mov %(def)#x,d2
mov (24,sp),d1
clr d0
mov tab,a1
1:
mov (a1),a2
cmp a2,d1
beq 2f
add 8,a1
inc d0
cmp %(n)d,d0
blt 1b
bra out
2:
mov 0x69,d3
out:
movhu d3,(44,a0)
jmp back
"""


def stub_src(n):
    if FORCE_TONE:
        return STUB_SRC_FORCE % {"def": DEFAULT, "n": n}
    return STUB_SRC % {"def": DEFAULT, "n": n}


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch(main, clones=()):
    import patch_aspect
    m = bytearray(main)
    check(bytes(m[BLOB_B_OFF:BLOB_B_OFF + 11]) == b"olycompress", "blob B header not found")
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    g = lambda a: a - BLOB_B                  # noqa: E731  runtime address -> blob B offset
    check(bytes(gui[g(SITE):g(SITE) + len(SITE_STOCK)]) == SITE_STOCK, "slot-22 site %#x differs from stock" % SITE)
    check(bytes(gui[g(ART_MAP):g(ART_MAP) + len(ART_MAP_STOCK)]) == ART_MAP_STOCK,
          "Art GUI -> family map %#x differs from stock" % ART_MAP)
    check(set(gui[g(STUB):g(STUB) + STUB_ROOM]) == {0xff}, "stub area %#x is not free" % STUB)

    # --clone-gui: extend the Art GUI -> family map with {gui, base family} entries so the
    # filter resolves the base's tone cells; the map is relocated and both scanners repointed.
    tab, n = ART_MAP, ART_N
    if clones:
        stock_entries = [struct.unpack_from("<II", ART_MAP_STOCK, 8 * k) for k in range(ART_N)]
        for gui_val in clones:
            check(gui_val not in [e[0] for e in stock_entries],
                  "clone GUI %#x is already in the Art map" % gui_val)
            stock_entries.append((gui_val, BASE_FAMILY))
        check(len(stock_entries) == ART_N + len(clones), "clone entries differ")
        new_map = b"".join(struct.pack("<II", k, v) for k, v in stock_entries)
        tab, n = MAP_NEW, len(stock_entries)
        check(bytes(gui[g(MAP_SITE):g(MAP_SITE) + len(MAP_SITE_STOCK)]) == MAP_SITE_STOCK,
              "Art map reference %#x differs from stock" % MAP_SITE)
        check(bytes(gui[g(MAP_BOUND):g(MAP_BOUND) + len(MAP_BOUND_STOCK)]) == MAP_BOUND_STOCK,
              "Art map bound %#x differs from stock" % MAP_BOUND)
        check(set(gui[g(MAP_NEW):g(MAP_NEW) + len(new_map)]) == {0xff}, "Art map target %#x is not free" % MAP_NEW)
        gui[g(MAP_NEW):g(MAP_NEW) + len(new_map)] = new_map
        gui[g(MAP_SITE):g(MAP_SITE) + 2] = b"\xfc\xd3"
        struct.pack_into("<I", gui, g(MAP_SITE) + 2, MAP_NEW)
        gui[g(MAP_BOUND):g(MAP_BOUND) + 2] = struct.pack("<BB", 0xaa, n)

    code = patch_aspect.assemble_syms(stub_src(n), STUB, {"tab": tab, "back": BACK})
    check(len(code) <= STUB_ROOM, "stub does not fit (%d bytes)" % len(code))
    gui[g(STUB):g(STUB) + len(code)] = code
    jmp = patch_aspect.assemble_syms("jmp stub", SITE, {"stub": STUB})
    check(len(jmp) == 5, "jump is not 5 bytes")
    gui[g(SITE):g(SITE) + len(jmp)] = jmp
    gui[g(SITE) + len(jmp):g(SITE) + len(SITE_STOCK)] = b"\xcb" * (len(SITE_STOCK) - len(jmp))

    # direct-function list: relocate and append the Gradation editor record
    kind, ptr, count = struct.unpack_from("<IIH", gui, g(TABLE_ENTRY))
    check((kind, ptr, count) == (0x12, LIST, LIST_N), "direct-function table entry %#x differs" % TABLE_ENTRY)
    check(struct.unpack_from("<6I", gui, g(LIST) + LIST_ENT * TONE_ENTRY)
          == (0x138, 0x1b, 0x138, 0x42, 0x17, 0), "0x138 direct-function record differs")
    ids = {struct.unpack_from("<I", gui, g(LIST) + LIST_ENT * k)[0] for k in range(LIST_N)}
    check(len(ids) == LIST_N and 0x69 not in ids, "direct-function ids differ")
    size = LIST_ENT * (LIST_N + 1)
    check(set(gui[g(LIST_NEW):g(LIST_NEW) + size]) == {0xff}, "direct-function list target %#x is not free" % LIST_NEW)
    gui[g(LIST_NEW):g(LIST_NEW) + LIST_ENT * LIST_N] = gui[g(LIST):g(LIST) + LIST_ENT * LIST_N]
    gui[g(LIST_NEW) + LIST_ENT * LIST_N:g(LIST_NEW) + size] = GRAD_ENTRY
    struct.pack_into("<IH", gui, g(TABLE_ENTRY) + 4, LIST_NEW, LIST_N + 1)

    cg = olycompress.pack(bytes(gui))
    check(len(cg) <= (BLOB_B_END - BASE) - (BLOB_B_OFF + 32), "blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(cg)] = cg
    if len(cg) < csz:
        m[BLOB_B_OFF + 32 + len(cg):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(cg))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(cg))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(gui), "blob B does not decode to the edit")
    print("  SCP slot 22: site %#x -> jmp %#x (%d nop), stub %#x (%d bytes), blob B %#x -> %#x"
          % (SITE, STUB, len(SITE_STOCK) - len(jmp), STUB, len(code), csz, len(cg)))
    print("  SCP direct functions: list %#x (%d) -> %#x (%d), + Gradation editor 0x69"
          % (LIST, LIST_N, LIST_NEW, LIST_N + 1))
    if clones:
        print("  base template: Art map %#x (%d) -> %#x (%d), + %s -> family %#x; fill bound 12 -> %d"
              % (ART_MAP, ART_N, MAP_NEW, n, ", ".join("%#x" % c for c in clones), BASE_FAMILY, n))
    return bytes(m)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    import modcore
    check(len(fw) == modcore.STOCK_SIZE and hashlib.sha256(fw).hexdigest() == modcore.STOCK_SHA256,
          "input is not the official E-M1 Mark III 1.6 firmware")
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    clones = [int(argv[i + 1], 0) for i, a in enumerate(argv) if a == "--clone-gui"]
    new_main = patch(blocks[0]["plain"], clones)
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
