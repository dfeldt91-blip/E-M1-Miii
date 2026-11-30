#!/usr/bin/env python3
"""Hold-ISO button modifier build (camera-test candidate).

  MN10300_BIN=... python3 tools/patch_modifier_buttons.py IN.BIN OUT.BIN [--version 0x1811]

Idea
====
A new selectable Button Function, "HoldISO A/B" (function code 284), is added
to the stock Button Function lists.  Assign it to any button you like:

  * normal press  -> function A, the stock behaviour of code 284 (Picture Mode)
  * ISO held      -> function B, picked from the stock Button Function picker

Function B is stored in the adjacent custom-switch slot SID 0x5c7.  SID 0x5c6
is the stock ISO target, so it cannot be reused as a distinct picker entry.
The Button Function picker builds its rows from seed list 0x611c9df0, not from
the 23-row list at 0x611a0f78 that earlier drafts swapped.  This build adds
SID 0x5c7 as a 17th seed value, keeping all 16 stock targets intact, and
retargets label key 0x9 to string 0x28d ("Hold B").  It also adds SID 0x5c7 to
the button-selector validator list.  The screen route is otherwise stock.

Hold state is maintained in COLOR_CREATOR_2_VIVID_1 (SID 0x38d), using the
setting-backed flag pattern from patch_hold_presets.py.  A single hook on the
raw key-event callback sets the flag on raw press 0x48 and clears it on raw
release 0x49; these are the physical ISO events identified from the firmware's
raw->logical, group and key/target tables.  The target button assignment is
never rewritten: a press-jump stub reads the flag and the picked B code, then
tail-jumps to either A's stock handler or B's stock press handler.

Release remains A's stock release, so picked B functions should be press-only
for this test build.  Checked stock bytes only; refuses to patch if any
expected byte has changed.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402

BASE = 0x60021020
BLOB_B, BLOB_B_OFF, BLOB_END = 0x60c6c000, 0xc4afe0, 0x612f1000
GET, SET = 0x60cb1b1e, 0x60cb1a73
RET = 0x60cc4aab
FTABLE, PTABLE, TABLE_MAX = 0x60f23444, 0x60f37cdc, 107
ROWS = 62

# Function code 284 ("Backlit LCD") becomes "HoldISO A/B".  Its stock action
# (29) is kept as A; action 99 is a free type-2 action used as the router.
BUTTON_CODE, ACTION = 284, 99
FUNC_ROW, JUMP_TABLE = 0x60f23504, 0x60f37e64
STOCK_ROW, STOCK_JUMP = (69, 284, 29), 0x60cc4aab
A_HANDLER = 0x60cc47b0                     # stock action 29 press handler

# Physical ISO press/release events arrive at the raw key-event callback below
# with d1 = raw event index.  Raw 0x48 is ISO press and raw 0x49 is ISO release;
# the older 0x68 hook was CUSTOM4 and has been removed.
FLAG_SID = 0x38d
RAW_ISO_PRESS, RAW_ISO_RELEASE = 0x48, 0x49
RAW_SITE, RAW_STOCK = 0x60ce1979, bytes.fromhex("cff0f8fed8")
RAW_BACK = 0x60ce197e

# Function B is stored in the adjacent custom-switch slot SID 0x5c7.  SID
# 0x5c6 is the stock ISO target, so it cannot be reused as a distinct picker
# entry.  The Button Function screen's button selector is validator 0x1b5;
# its stock 11-entry list omits 0x5c7.  Add the SID to a fresh copy.
B_SID = 0x5c7
SELECTOR_SID = 0x1b5
SELECTOR_REC = 0x604db9a0
SELECTOR_STOCK_LIST = 0x604d8d84
SELECTOR_STOCK = (0x2f, 0x31, 0x30, 0x23a, 0x23c, 0x32, 0x34, 0x35, 0x33,
                  0x9e, 0x38)
SELECTOR_AT = 0x600d6150

# The first Button Function screen is rendered from seed list 0x611c9df0 via
# compiled rows at 0x611d8fe8, not from the 23-row descriptor list at
# 0x611a0f78 that 0x180f/0x1810 swapped.  Extend the seed to 17 values while
# keeping all 16 stock targets.  The new SID 0x5c7 has unique label key 0x9;
# retarget that label record to string 0x28d ("Hold B").
SEED_REC = 0x611ca308
SEED_STOCK_AT = 0x611c9df0
SEED_AT = 0x612d4800
SEED_STOCK = (0x31, 0x30, 0x4e8, 0x23a, 0x5c6, 0x9e, 0x35, 0x33,
              0x23b, 0x23c, 0x36, 0x37, 0x4e9, 0x4ed, 0x4eb, 0x38)
COMPILED_NEW_ROW = 0x611d935c
LABEL_REC = 0x611d89e0
LABEL_STOCK = bytes.fromhex("090000000300c723bc881d61")
LABEL_NEW = bytes.fromhex("0900000004008d02bc881d61")
HOLD_B_LABEL = 0x28d                   # stock "Dial S"

SCP_CMP = 0x60e7c202
SCP_STOCK_CMP = bytes.fromhex("fac96305c96e")
SCREEN_ROUTE = (
    (0x60f13728, bytes.fromhex("0400090041010000")),
    (0x61191a90, bytes.fromhex("41017200")),
    (0x6119bf78, bytes.fromhex("720000000640de60")),
    (0x60de405a, bytes.fromhex("2cb501")),
    (0x60de609f, bytes.fromhex("2cb501")),
    (0x60de60af, bytes.fromhex("2cb501")),
    (0x60de60bd, bytes.fromhex("2cb501")),
)
LABEL_TITLE_NEW = 0x169

# Flash padding.  Exact stock contents are checked before writing.
LIST_AT, SPECIAL_AT = 0x600d6100, 0x600d6320
ROUTER_AT, ISO_HOOK_AT = 0x600d6400, 0x600d6a80
FREE = ((0x600d6100, 0x600d61f0), (0x600d6320, 0x600d6380),
        (0x600d6400, 0x600d6800), (0x600d6800, 0x600d6a00),
        (0x600d6a80, 0x600d6b00))

LANG_SECTION = 8
TEXT = {                     # English block 1, string id = index + 2
    0x28d: ("Dial S", "Hold B"),
    0x169: ("Backlit LCD", "HoldISO A/B"),
    0x170: ("Back Light On/Off.", "A=cycle B=pick"),
}

STOCK_FULL = [3333, 44, 106, 84, 85, 3297, 88, 22, 3279, 3348, 3349, 3350,
              3351, 3341, 34, 682, 1431, 3352, 472, 603, 6, 9, 436, 567,
              3408, 452, 765, 1139, 1292, 1072, 157, 3428, 1680, 3431, 241,
              36, 1872, 3200]
SPECIAL_SID, SPECIAL_PREFIX = 0x38, 3209
FULL_RECS = (0x604db608, 0x604db61c, 0x604db630, 0x604db644, 0x604db658,
             0x604db66c, 0x604db680, 0x604db694, 0x604db6a8, 0x604db6bc,
             0x604db6d0, 0x604db6e4, 0x604db6f8, 0x604db70c, 0x604db720,
             0x604db734)
SPECIAL_REC = 0x604db748
LABELS = (
    (0x611d8a64, (BUTTON_CODE, 3, 54), (4, LABEL_TITLE_NEW)),
    (0x61296124, (BUTTON_CODE, 3, 54), (4, LABEL_TITLE_NEW)),
    (0x61295f20, (BUTTON_CODE, 4, 0x169), None),
    (0x6129649c, (BUTTON_CODE, 4, 0x170), None),
)

# Entered from the raw key-event callback prologue at RAW_SITE.  d1 is the raw
# event index.  SET scratch uses (0,sp)..(19,sp), so live registers are saved at
# (24,sp)..(52,sp) in a 56-byte frame.  The two overwritten prologue
# instructions are replayed at the caller's SP before jumping to RAW_BACK.
ISO_HOOK_SRC = """add -56,sp
mov d0,(24,sp)
mov d1,(28,sp)
mov d2,(32,sp)
mov d3,(36,sp)
mov a0,(40,sp)
mov a1,(44,sp)
mov a2,(48,sp)
mov a3,(52,sp)
mov d1,d0
cmp rawpress,d0
beq press
cmp rawrelease,d0
beq release
bra done
press:
mov flag,d0
mov 1,d1
call set,[d2,a2],20
bra done
release:
mov flag,d0
clr d1
call set,[d2,a2],20
done:
mov (24,sp),d0
mov (28,sp),d1
mov (32,sp),d2
mov (36,sp),d3
mov (40,sp),a0
mov (44,sp),a1
mov (48,sp),a2
mov (52,sp),a3
add 56,sp
movm [d2,d3,a2,a3],(sp)
add -40,sp
jmp back"""

# Entered from action 99's press-jump slot, inside the stock dispatcher frame.
# GET calls consume 24 bytes at (0,sp), so saves live at (24,sp) and up; the
# original action slot is (76,sp) after the 48-byte stub frame.  a0/a1 must be
# restored before tail-jumping because the target handler still needs them.
# Non-type-2 actions, no-op handlers and the router action are rejected.
ROUTER_SRC = """add -48,sp
mov d2,(24,sp)
mov d3,(28,sp)
mov a2,(32,sp)
mov a3,(36,sp)
mov a0,(40,sp)
mov a1,(44,sp)
mov flag,d0
call get,[d2,a2],24
cmp 0,d0
beq normal
mov b_sid,d0
call get,[d2,a2],24
exthu d0
mov d0,d3
cmp 0,d3
beq normal
cmp 3200,d3
beq normal
mov ftable,a0
mov rows,d0
lookup:
mov (4,a0),d1
cmp d3,d1
beq found
add 12,a0
add -1,d0
bne lookup
bra normal
found:
mov (8,a0),d3
cmp router_action,d3
beq normal
cmp 1,d3
blt normal
cmp tablemax,d3
bgt normal
mov d3,d2
asl 2,d2
mov d2,d0
add d2,d0
add d2,d0
mov meta,a2
add d0,a2
mov (4,a2),d1
cmp 2,d1
bne normal
mov d3,d0
mov ptable,a0
add -1,d0
asl2 d0
mov (d0,a0),a0
cmp 0,a0
beq normal
cmp retaddr,a0
beq normal
mov a0,(20,sp)
mov d3,d0
mov d0,(76,sp)
add -1,d0
asl2 d0
mov (24,sp),d2
mov (28,sp),d3
mov (32,sp),a2
mov (36,sp),a3
mov (40,sp),a0
mov (44,sp),a1
mov (20,sp),a0
add 48,sp
jmp (a0)
normal:
mov 29,d0
mov d0,(76,sp)
mov 112,d0
mov (24,sp),d2
mov (28,sp),d3
mov (32,sp),a2
mov (36,sp),a3
mov (40,sp),a0
mov (44,sp),a1
mov ahandler,a0
add 48,sp
jmp (a0)"""

def off(a):
    return a - BASE


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def check_free(m):
    for lo, hi in FREE:
        check(set(m[off(lo):off(hi)]) == {0xff}, "free area %#x..%#x is not 0xff" % (lo, hi))


def patch_lang(lang):
    t = bytearray(lang)
    a, n = struct.unpack_from("<II", t, 16 * LANG_SECTION)
    o = a - 0x42400000
    starts, cur = [], o
    for j in range(o, o + n - 1, 2):
        if t[j:j + 2] == b"\0\0":
            starts.append((cur, j))
            cur = j + 2
    for sid, (old, new) in TEXT.items():
        s, e = starts[sid - 2]
        check(t[s:e].decode("utf-16le") == old, "string %#x is not %r" % (sid, old))
        check(len(new) <= len(old), "replacement too long")
        t[s:e] = new.ljust(len(old)).encode("utf-16le")
    return bytes(t)


def patch_main(main):
    import patch_aspect
    m = bytearray(main)
    check_free(m)

    # New Button Function validator lists: stock list plus code 284 before Off.
    new_list = STOCK_FULL[:-1] + [BUTTON_CODE, 3200]
    special = [SPECIAL_PREFIX] + new_list
    m[off(LIST_AT):off(LIST_AT) + 2 * len(new_list)] = struct.pack("<%dH" % len(new_list), *new_list)
    m[off(SPECIAL_AT):off(SPECIAL_AT) + 2 * len(special)] = struct.pack("<%dH" % len(special), *special)
    for rec in FULL_RECS:
        sid, fl, lp, ap, nb, el = struct.unpack_from("<HHIIHH", m, off(rec))
        check((fl, nb, el) == (0x80, 76, 2), "full-button record %#x differs" % rec)
        check(list(struct.unpack_from("<38H", m, off(lp))) == STOCK_FULL,
              "stock list behind record %#x differs" % rec)
        struct.pack_into("<I", m, off(rec) + 4, LIST_AT)
        struct.pack_into("<H", m, off(rec) + 12, 2 * len(new_list))
    sid, fl, lp, ap, nb, el = struct.unpack_from("<HHIIHH", m, off(SPECIAL_REC))
    check((sid, fl, nb, el) == (SPECIAL_SID, 0x80, 78, 2), "special validator record differs")
    check(list(struct.unpack_from("<39H", m, off(lp))) == [SPECIAL_PREFIX] + STOCK_FULL,
          "stock special list differs")
    struct.pack_into("<I", m, off(SPECIAL_REC) + 4, SPECIAL_AT)
    struct.pack_into("<H", m, off(SPECIAL_REC) + 12, 2 * len(special))

    # Button Function button selector: expose the new B setting SID 0x5c7.
    sel = struct.unpack_from("<HHIIHH", m, off(SELECTOR_REC))
    check(sel == (SELECTOR_SID, 0x80, SELECTOR_STOCK_LIST, 0, 22, 2),
          "button selector validator record differs")
    check(list(struct.unpack_from("<11H", m, off(SELECTOR_STOCK_LIST))) ==
          list(SELECTOR_STOCK), "stock button selector list differs")
    new_selector = list(SELECTOR_STOCK) + [B_SID]
    m[off(SELECTOR_AT):off(SELECTOR_AT) + 2 * len(new_selector)] = struct.pack(
        "<%dH" % len(new_selector), *new_selector)
    struct.pack_into("<I", m, off(SELECTOR_REC) + 4, SELECTOR_AT)
    struct.pack_into("<H", m, off(SELECTOR_REC) + 12, 2 * len(new_selector))

    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    gui = bytearray(olycompress.unpack(m, BLOB_B_OFF))
    check(olycompress.pack(bytes(gui)) == bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")
    g = lambda a: a - BLOB_B  # noqa: E731

    syms = {"get": GET, "set": SET, "retaddr": RET, "flag": FLAG_SID,
            "b_sid": B_SID, "ftable": FTABLE, "ptable": PTABLE,
            "tablemax": TABLE_MAX, "rows": ROWS, "router_action": ACTION,
            "ahandler": A_HANDLER, "meta": 0x60f22cfc}
    router = patch_aspect.assemble_syms(ROUTER_SRC, ROUTER_AT, syms)
    iso_hook = patch_aspect.assemble_syms(
        ISO_HOOK_SRC, ISO_HOOK_AT,
        {"set": SET, "flag": FLAG_SID, "rawpress": RAW_ISO_PRESS,
         "rawrelease": RAW_ISO_RELEASE, "back": RAW_BACK})
    check(len(router) <= ISO_HOOK_AT - ROUTER_AT, "router too long (%d)" % len(router))
    check(len(iso_hook) <= 0x80, "ISO hook too long (%d)" % len(iso_hook))
    m[off(ROUTER_AT):off(ROUTER_AT) + len(router)] = router
    m[off(ISO_HOOK_AT):off(ISO_HOOK_AT) + len(iso_hook)] = iso_hook

    # Labels: code 284 becomes the A/B function.
    for a, stock, new in LABELS:
        o = g(a)
        c, ty, lab = struct.unpack_from("<IHH", gui, o)
        check((c, ty, lab) == stock, "label entry %#x differs" % a)
        if new is not None:
            struct.pack_into("<HH", gui, o + 4, *new)

    # Expose SID 0x5c7 as a genuinely new first-screen target.  Extend the
    # render seed from 16 to 17 values, preserving every stock target.  The
    # 0x180f/0x1810 row swap in 0x611a0f78 was the wrong list and is gone.
    key, lp, cnt = struct.unpack_from("<III", gui, g(SEED_REC))
    check((key, lp, cnt) == (0x2a, SEED_STOCK_AT, len(SEED_STOCK)),
          "Button Function seed record differs")
    check(list(struct.unpack_from("<%dH" % len(SEED_STOCK), gui, g(lp))) ==
          list(SEED_STOCK), "stock Button Function seed differs")
    check(struct.unpack_from("<I", gui, g(COMPILED_NEW_ROW))[0] == B_SID,
          "compiled row for the new B target differs")
    new_seed = list(SEED_STOCK) + [B_SID]
    nseed = 2 * len(new_seed)
    check(set(gui[g(SEED_AT):g(SEED_AT) + nseed]) == {0xff},
          "new Button Function seed slot is not free")
    gui[g(SEED_AT):g(SEED_AT) + nseed] = struct.pack(
        "<%dH" % len(new_seed), *new_seed)
    struct.pack_into("<I", gui, g(SEED_REC) + 4, SEED_AT)
    struct.pack_into("<I", gui, g(SEED_REC) + 8, len(new_seed))

    # Label key 0x9 belongs only to the new 0x5c7 target; point it at the
    # unused "Dial S" string repurposed as "Hold B".
    check(bytes(gui[g(LABEL_REC):g(LABEL_REC) + len(LABEL_STOCK)]) == LABEL_STOCK,
          "Hold B label record differs")
    gui[g(LABEL_REC):g(LABEL_REC) + len(LABEL_NEW)] = LABEL_NEW

    # Function row + press jump.
    row = g(FUNC_ROW)
    check(struct.unpack_from("<3I", gui, row) == STOCK_ROW, "code 284 function row differs")
    struct.pack_into("<I", gui, row + 8, ACTION)
    j = g(JUMP_TABLE)
    check(struct.unpack_from("<I", gui, j)[0] == STOCK_JUMP, "action 99 jump entry differs")
    struct.pack_into("<I", gui, j, ROUTER_AT)

    # Physical ISO press/release hook at the raw key-event callback.  d1 is the
    # raw event index: 0x48 sets the hold flag, 0x49 clears it.
    raw_jump = patch_aspect.assemble_syms("jmp hook", RAW_SITE, {"hook": ISO_HOOK_AT})
    check(len(raw_jump) == len(RAW_STOCK), "unexpected raw-callback hook jump size")
    check(bytes(gui[g(RAW_SITE):g(RAW_SITE) + len(RAW_STOCK)]) == RAW_STOCK,
          "raw key-event callback prologue differs")
    gui[g(RAW_SITE):g(RAW_SITE) + len(raw_jump)] = raw_jump

    # The stock Button Function route/SID selection is left unchanged.  SID
    # 0x5c7 is exposed only through the selector validator list patched above,
    # so the stock screen writes SID 0x5c7 without any routing changes.
    check(bytes(gui[g(SCP_CMP):g(SCP_CMP) + len(SCP_STOCK_CMP)]) == SCP_STOCK_CMP,
          "SCP Button Function case differs")
    for a, stock in SCREEN_ROUTE:
        check(bytes(gui[g(a):g(a) + len(stock)]) == stock, "picker route %#x differs" % a)

    c = olycompress.pack(bytes(gui))
    check(len(c) <= off(BLOB_END) - (BLOB_B_OFF + 32), "recompressed blob does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(gui), "recompressed blob does not decode to the edit")

    print("  router %#x (%d B), physical ISO hook %#x (%d B) at %#x; "
          "selector +SID %#x at %#x; seed %#x %d->%d values at %#x; "
          "label key 9 -> %#x; blob B %#x -> %#x" %
          (ROUTER_AT, len(router), ISO_HOOK_AT, len(iso_hook), RAW_SITE,
           B_SID, SELECTOR_AT, SEED_STOCK_AT, len(SEED_STOCK), len(new_seed),
           SEED_AT, HOLD_B_LABEL, csz, len(c)))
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
    plains[1] = patch_lang(plains[1])
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x1811
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))
    check(len(out) == len(fw), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" % (
        dst, hashlib.sha256(out).hexdigest(),
        struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
