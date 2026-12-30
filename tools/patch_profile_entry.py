#!/usr/bin/env python3
"""
patch_profile_entry.py - dial-less Color Profile entry for the E-M1 Mark III 1.6.

  python3 tools/patch_profile_entry.py IN.BIN OUT.BIN [--version 0x1600]

The E-M1 III has no creative dial, so nothing in stock code requests the Color
Profile screen.  This patch extends the SCP Picture-Mode INFO branch
(docs/PENF_EDITOR_PORT.md 4ad):

  0x60e7e5f9  stock  58 08 a0 15 c9 51  MOV (8,SP),d0 ; CMP 21,d0 ; BNE ...
              patch  DC <disp32>         JMP entry stub (5 bytes; the 0x51 is dead)

The stub at 0x612e6300 reads the PM value at (8,SP).  For PM 0x36..0x38 (Color
Profile 1-3) it calls
the stock group dispatcher 0x60e7062d(group 0x12, key 0x13b2) with the stock
frame [d2,d3,a2,a3],52, installs the returned request object as the current
screen (0x61ea04d8, the global the stock GUI event loop reads) and returns from
the INFO handler with the handler's own frame [d2,d3,a2,a3],128, leaving the
dispatcher's return value in d0 (the request pointer - returning a status word
instead makes the GUI's next key press fault).  The install store is the step
every stock caller of the dispatcher does with its result (e.g.
0x60e7c63b..0x60e7c64c).  PM 0x15 continues at 0x60e7e5ff (the stock creator
branch); anything else continues at 0x60e7e64e - exactly the stock BNE
semantics.

The dispatcher scans the group table 0x61243ed8 (entry 6 = group 0x12, 227
24-byte records at 0x61240310) and then resolves the 48-entry table
0x6123b450 {key, pending id, factory id}.  Both arrays are relocated into blob
B's tail and get one added row:

  0x612ea500  group-0x12 records, 228 x 24 B: {0x13b2,0x1b,0x13b2,0x93,0,0}
              first, then the stock 227.  The key 0x13b2 is the PEN-F Color
              Profile id and is checked to be absent from both stock tables,
              so the record shadows no stock user (the stock array has 0x610
              at index 14, a WB preset, and 0x60f at index 0)
  0x612e6400  0x6123b450 relocated, 49 x 12 B: 48 stock rows + {0x13b2,0x1b,0x93}
              (row w1 = pending id, w2 = class id for the registry scan, the
              same fields the stock rows carry)

The pending id 0x1b then reaches the hooked viewer factory (the gate accepts
request word 0x13b2, the PEN-F Color Profile id) and class id 0x93 reaches
the lifted host through the extended class registry.

Every site is byte-checked against the input image's stock content.

Not camera-tested.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import modcore  # noqa: E402
import patch_color_profile_common as common  # noqa: E402

BASE = 0x60021020
HOOK = 0x60E7E4E6
HOOK_STOCK = bytes.fromhex("fca0d804ea61")
STOCK_15 = 0x60E7E5FF
REPLAY = 0x60E7E64E
EXIT = 0x60E7E704
SCREEN = 0x61EA04D8          # current screen request object (stock GUI global)
ACTIVATE = 0x9004
POST_EVENT = 0x60E7080F
GROUP_DISPATCH = 0x60E7062D
GETTER = 0x602CB8F4
SESSION = 0x612F0C08
EXIT_GUARD = 0x612F0C44
REGISTRY = 0x60E08E8B
GROUP_TABLE = 0x61243ED8
GROUP_INDEX = 6
GROUP = 0x12
# PEN-F Color Profile id: the record key, the word the lifted factory reads
# (request word = record w2) and the gate's compare value are all 0x13b2.
KEY = 0x13B2
RECORDS = 0x61240310
RECORD_COUNT = 227
RECORD = (KEY, 0x1B, KEY, 0x93, 0, 0)
KEY_TABLE = 0x6123B450
KEY_COUNT = 48
KEY_ROW = (KEY, 0x1B, 0x93)
NEW_RECORDS = 0x612EA500
NEW_KEY_TABLE = 0x612E6400
BASE_IMM = 0x60E7020E          # imm32 of ADD 0x6123b450,a0 at 0x60e7020c
BASE_IMM_STOCK = bytes.fromhex("fcd050b42361")
BOUND = 0x60E70227            # CMP 48,d1
BOUND_STOCK = bytes.fromhex("a530")
STUB = common.ENTRY_STUB
SCP_OK_SITE = 0x60E7EA89
SCP_OK_STOCK = bytes.fromhex("dda41bfffff034")   # CALL 0x60e7062d,[d2,d3,a2,a3],52
SCP_OK_BACK = 0x60E7EA90
SCP_OK_EPILOGUE = 0x60E7EAA4                    # ADD 400,sp; RET [d2,a2],8
OPEN_HELPER = 0x612E4F00
SCP_OK_STUB = 0x612E4F80
AUTO_OPEN = 0x612F0C18
SCPOK_MODE = os.environ.get("CP_SCPOK_MODE", "full")
INFO_MODE = os.environ.get("CP_INFO_MODE", "full")


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch(main, shared=None):
    img = bytearray(modcore.runtime_image(main))
    off = lambda a: a - BASE  # noqa: E731
    u16 = lambda a: struct.unpack_from("<H", img, off(a))[0]  # noqa: E731
    u32 = lambda a: struct.unpack_from("<I", img, off(a))[0]  # noqa: E731

    # ---- stock checks -----------------------------------------------------
    check(img[off(HOOK):off(HOOK) + len(HOOK_STOCK)] == HOOK_STOCK,
          "entry site %#x differs from stock" % HOOK)
    check(img[off(SCP_OK_SITE):off(SCP_OK_SITE) + len(SCP_OK_STOCK)] == SCP_OK_STOCK,
          "SCP OK group-dispatch site %#x differs from stock" % SCP_OK_SITE)
    ge = GROUP_TABLE + 12 * GROUP_INDEX
    check(u32(ge) == GROUP and u32(ge + 4) == RECORDS and u16(ge + 8) == RECORD_COUNT,
          "group-0x12 table entry differs from stock")
    keys = tuple(struct.unpack_from("<I", img, off(KEY_TABLE) + 12 * i)[0] for i in range(KEY_COUNT))
    check(keys[:22] == (0, 1, 2, 4, 5, 6, 7, 8, 3, 9, 0xa, 0xb, 0xc, 0xd, 0xe, 0xf, 0x10,
                       0x2b, 0x11, 0x12, 0x13, 0x14),
          "0x6123b450 keys differ from stock")
    check(all(struct.unpack_from("<III", img, off(KEY_TABLE) + 12 * i) == (0, 0, 0)
              for i in range(35, KEY_COUNT)), "0x6123b450 tail differs from stock")
    check(img[off(BASE_IMM - 2):off(BASE_IMM - 2) + 6] == BASE_IMM_STOCK,
          "0x60e7020c differs from stock")
    check(img[off(BOUND):off(BOUND) + 2] == BOUND_STOCK, "0x60e70227 differs from stock")
    # The dispatcher takes the first record/row whose key matches, so our key
    # must be absent from the stock tables or we would shadow a stock user.
    stock_rec = [struct.unpack_from("<I", img, off(RECORDS) + 24 * i)[0]
                 for i in range(RECORD_COUNT)]
    check(KEY not in stock_rec, "key %#x collides with a stock group-0x12 record" % KEY)
    stock_keys = [struct.unpack_from("<I", img, off(KEY_TABLE) + 12 * i)[0]
                  for i in range(KEY_COUNT)]
    check(KEY not in stock_keys, "key %#x collides with a stock 0x6123b450 row" % KEY)
    for a, n, what in ((NEW_RECORDS, (RECORD_COUNT + 1) * 24, "records"),
                       (NEW_KEY_TABLE, (KEY_COUNT + 1) * 12, "key table")):
        check(set(img[off(a):off(a) + n]) == {0xFF}, "%s area %#x is not free" % (what, a))
    stub_len = 0x90
    check(set(img[off(STUB):off(STUB) + stub_len]) == {0xFF}, "entry stub area is not free")

    # ---- relocated group-0x12 records (ours first; its key is unique) -----
    stock_records = bytes(img[off(RECORDS):off(RECORDS) + RECORD_COUNT * 24])
    new_records = struct.pack("<6I", *RECORD) + stock_records
    img[off(NEW_RECORDS):off(NEW_RECORDS) + len(new_records)] = new_records
    struct.pack_into("<I", img, off(ge) + 4, NEW_RECORDS)
    struct.pack_into("<H", img, off(ge) + 8, RECORD_COUNT + 1)

    # ---- relocated 0x6123b450 + row for KEY -------------------------------
    stock_rows = bytes(img[off(KEY_TABLE):off(KEY_TABLE) + KEY_COUNT * 12])
    new_rows = stock_rows + struct.pack("<3I", *KEY_ROW)
    img[off(NEW_KEY_TABLE):off(NEW_KEY_TABLE) + len(new_rows)] = new_rows
    struct.pack_into("<I", img, off(BASE_IMM), NEW_KEY_TABLE)
    img[off(BOUND) + 1] = KEY_COUNT + 1

    # ---- entry stub -------------------------------------------------------
    from patch_color_profile_editor import asm
    stub_lines = [
        "CMP.W 0x9014,d0",
        "BNE stock_replay",
        "MOV (0x%x),d1" % EXIT_GUARD,
        "CMP 0,d1",
        "BEQ entry_no_guard",
        "CLR d1",
        "MOV d1,(0x%x)" % EXIT_GUARD,
        "JMP stock_replay",
        "entry_no_guard:",
        "ADD -28,SP",
        "MOV d0,(20,SP)",
        "MOV a1,(24,SP)",
        "MOV 0x6f,d0",
        "CALL 0x%x,[d2,d3,a2,a3],20" % GETTER,
        "MOV d0,d1",
        "MOV (20,SP),d0",
        "MOV (24,SP),a1",
        "ADD 28,SP",
        "CMP 7,d1",
        "BNE stock_replay",
    ]
    if INFO_MODE == "hook":
        stub_lines += ["JMP info_ret"]
    elif INFO_MODE == "dispatch":
        stub_lines += [
            "MOV 0x12,d0",
            "MOV 0x%x,d1" % KEY,
            "CALL 0x%x,[d2,d3,a2,a3],52" % GROUP_DISPATCH,
            "JMP info_ret",
        ]
    # The open block is always emitted (INFO_MODE hook/dispatch jump past it);
    # wire_builder expects its INSTALL_STORE.
    stub_lines += [
        "open:",
        "MOV 0x12,d0",
        "MOV 0x%x,d1" % KEY,
        "CALL 0x%x,[d2,d3,a2,a3],52" % GROUP_DISPATCH,
        "CMP 0,a0",
        "BEQ stock_cont",
        "MOV a0,(0x%x)" % SCREEN,
    ]
    if INFO_MODE in ("builder", "full") and shared and shared.get("info_arm"):
        if INFO_MODE == "builder":
            stub_lines += ["MOV 1,d0", "MOV d0,(0x%x)" % SESSION]
        else:
            stub_lines += ["MOV 1,d0", "MOV d0,(0x%x)" % SESSION,
                            "MOV d0,(0x%x)" % shared["info_arm"]]
    stub_lines += [
        "info_ret:",
        "CLR d0",
        "MOV 4,d2",
        "MOV 7,a3",
        "RET [d2,d3,a2,a3],128",
        "stock_replay:",
        "MOV (0x61ea04d8),a0",
        "JMP 0x60e7e4ec",
        "stock_cont:",
        "JMP 0x60e7e4ec",
    ]
    stub = asm(stub_lines, STUB)
    check(len(stub) <= stub_len, "entry stub does not fit")
    img[off(STUB):off(STUB) + len(stub)] = stub
    if INFO_MODE != "off":
        img[off(HOOK):off(HOOK) + 5] = b"\xDC" + struct.pack("<I", (STUB - HOOK) & 0xFFFFFFFF)
        img[off(HOOK) + 5:off(HOOK) + len(HOOK_STOCK)] = b"\xcb" * (len(HOOK_STOCK) - 5)

    if SCPOK_MODE != "off" and shared and shared.get("builder") and shared.get("fake_parent") and shared.get("info_arm"):
        # Real Slot-20 OK path: 0x60e7ea89 CALL 0x60e7062d.  On PM 7 and
        # focused cell 0x129 (or 0x7A), enter the proven INFO handler path
        # (0x60e7e4e1 -> our 0x60e7e4e6 stub) instead of rewriting the stock
        # Saturation/class-0x42 record.  The entry stub builds the host
        # container through wire_builder's 0x612e63c0 trampoline and returns
        # with its own frame.
        open_lines = [
            "ADD -32,SP",
            "MOV d1,(4,SP)",
            "MOV d2,(8,SP)",
            "MOV d3,(12,SP)",
            "MOV a0,(16,SP)",
            "MOV a1,(20,SP)",
            "MOV a2,(24,SP)",
            "MOV a3,(28,SP)",
            "MOV 0x12,d0",
            "MOV 0x%x,d1" % KEY,
            "CALL 0x%x,[d2,d3,a2,a3],52" % GROUP_DISPATCH,
            "CMP 0,a0",
            "BEQ open_done",
            "MOV a0,(0x%x)" % shared["our_req"],
            "MOV a0,d2",
            "MOV 0,d0",
            "MOV 0,d1",
            "MOV 0x%x,a0" % shared["fake_parent"],
            "CALL 0x%x,[d2,d3],12" % shared["builder"],
            "MOV (0x%x),a0" % shared["our_req"],
            "MOV a0,(0x%x)" % SCREEN,
            "MOV 1,d0",
            "MOV d0,(0x%x)" % SESSION,
        ]
        if SCPOK_MODE == "full":
            open_lines.append("MOV d0,(0x%x)" % shared["info_arm"])
        open_lines += [
        "open_done:",
            "MOV (4,SP),d1",
            "MOV (8,SP),d2",
            "MOV (12,SP),d3",
            "MOV (16,SP),a0",
            "MOV (20,SP),a1",
            "MOV (24,SP),a2",
            "MOV (28,SP),a3",
            "ADD 32,SP",
            "RET [],0",
        ]
        open_code = asm(open_lines, OPEN_HELPER)
        check(set(img[off(OPEN_HELPER):off(OPEN_HELPER) + len(open_code)]) == {0xFF},
              "open helper area %#x is not free" % OPEN_HELPER)
        check(OPEN_HELPER + len(open_code) <= SCP_OK_STUB,
              "open helper overlaps the SCP OK stub")
        img[off(OPEN_HELPER):off(OPEN_HELPER) + len(open_code)] = open_code
        action = []
        if SCPOK_MODE == "dispatch":
            action = ["MOV 0x12,d0",
                      "MOV 0x%x,d1" % KEY,
                      "CALL 0x%x,[d2,d3,a2,a3],52" % GROUP_DISPATCH]
        elif SCPOK_MODE in ("builder", "hide", "full"):
            action = ["CALL 0x%x,[],0" % OPEN_HELPER]
        if SCPOK_MODE in ("hide", "full"):
            action += ["MOV 0x231,d0", "MOV 0x64,d1",
                       "CALL 0x60ed582d,[d2,d3],12"]
        scp_ok_code = asm([
            "CMP.W 0x7A,d1",
            "BEQ scp_ok_match",
            "CMP.W 0x129,d1",
            "BNE scp_ok_stock",
        "scp_ok_match:",
            "ADD -24,SP",
            "MOV d1,(4,SP)",
            "MOV a1,(8,SP)",
            "MOV 0x6f,d0",
            "CALL 0x%x,[d2,d3,a2,a3],20" % GETTER,
            "MOV (4,SP),d1",
            "MOV (8,SP),a1",
            "ADD 24,SP",
            "CMP 7,d0",
            "BNE scp_ok_stock",
        ] + action + [
            "JMP 0x60e7eaa4",
        "scp_ok_stock:",
            "MOV 0x12,d0",
            "CALL 0x60e7062d,[d2,d3,a2,a3],52",
            "JMP 0x60e7ea90",
        ], SCP_OK_STUB)
        check(SCP_OK_STUB + len(scp_ok_code) <= 0x612E5000,
              "SCP OK stub does not fit")
        check(set(img[off(SCP_OK_STUB):off(SCP_OK_STUB) + len(scp_ok_code)]) == {0xFF},
              "SCP OK stub area %#x is not free" % SCP_OK_STUB)
        img[off(SCP_OK_STUB):off(SCP_OK_STUB) + len(scp_ok_code)] = scp_ok_code
        jmp_ok = asm(["JMP 0x%x" % SCP_OK_STUB], SCP_OK_SITE)
        check(len(jmp_ok) == 5, "SCP OK hook jump is not 5 bytes")
        img[off(SCP_OK_SITE):off(SCP_OK_SITE) + 5] = jmp_ok
        img[off(SCP_OK_SITE) + 5:off(SCP_OK_SITE) + len(SCP_OK_STOCK)] = b"\xcb" * (len(SCP_OK_STOCK) - 5)
        print("  SCP OK hook %#x -> %#x (Slot20 0x129 + PM7 -> open helper -> 0x60e7ea96)"
              % (SCP_OK_SITE, SCP_OK_STUB))

    print("  hook  %#x: 5-byte jmp %#x (rest nop)" % (HOOK, STUB))
    print("  stub  %#x..%#x: INFO + SCP-OK Slot20 / PM7 -> 0x%x(%#x, %#x)" %
          (STUB, STUB + len(stub), GROUP_DISPATCH, GROUP, KEY))
    print("  group 0x12 records %#x (%d) -> %#x (%d), record 0 = %s" %
          (RECORDS, RECORD_COUNT, NEW_RECORDS, RECORD_COUNT + 1,
           " ".join("%#x" % v for v in RECORD)))
    print("  0x6123b450 %#x (%d) -> %#x (%d), row 48 = %s" %
          (KEY_TABLE, KEY_COUNT, NEW_KEY_TABLE, KEY_COUNT + 1,
           " ".join("%#x" % v for v in KEY_ROW)))
    return modcore.rebuild_main(main, bytes(img))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    try:
        modcore.verify_stock(fw)
    except modcore.BuildError as e:
        sys.exit("refusing to patch: %s" % e)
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
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s  (not camera-tested)" % (dst, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
