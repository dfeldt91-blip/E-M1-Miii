#!/usr/bin/env python3
"""Second long-press function for the 12 remaining stock Button Function targets.

  python3 tools/patch_second_longpress.py --check MAIN_PLAIN_OR_FW.BIN
  python3 tools/patch_second_longpress.py IN.BIN OUT.BIN [--version 0x1b40]

Adds one independently configurable long-press function for each of these stock
Button Function buttons:

    0x31, 0x4e8, 0x5c6, 0x35, 0x33, 0x23b,
    0x23c, 0x36, 0x37, 0x38, 0x4eb, 0x4ed

AEL/AFL (0x23a) is deliberately excluded.  The dropped candidates 0x30, 0x9e
and 0x4e9 are also left stock.  All 16 stock first-screen seed values remain.

Each button gets its own virtual Button Function SID and its own menu entry.
The new menu rows reuse the parent button's existing compiled-row label words
and both parallel aux-table entries; no new language-section strings are added.
The virtual rows borrow their parent button's availability in the Button
Function capability check, which otherwise greys out unknown SIDs.  Right/OK
has a second SID-range gate; it is also bridged to a validator-compatible parent
SID so the stock per-parent picker opens, while the picker global remains the
virtual SID and the value is saved to the virtual slot.  The selected function is read from
that virtual SID and substituted for the stock Button Function action while the
raw long press is active.  Both the press and matching release dispatchers are
bridged, so functions with release handlers can work too.

The raw hook only records the physical long/release event in scratch SID 0x58f.
It does not suppress native dispatch.  The stock dispatcher tables are entered
normally; the stubs only replace the action index at the dispatcher boundary.

This patch is static-checked only.  It refuses to patch on any changed stock
byte and verifies that every destination is erased flash.  No camera test is
implied by these checks.

MN10300_BIN is discovered by patch_aspect when the GNU assembler is available.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import olyfw  # noqa: E402
import olycompress  # noqa: E402
import patch_aspect  # noqa: E402

BASE = 0x60021020
BLOB_B = 0x60c6c000
BLOB_B_OFF = 0xc4afe0
BLOB_END = 0x612f1000

GET = 0x60cb1b1e
SET = 0x60cb1a73
FTABLE = 0x60f23444
FROWS = 62
PTABLE = 0x60f37cdc
RTABLE = 0x60f37e88

# Raw hook and the two dispatcher boundaries.  The replacement jumps are
# followed by NOPs (0xcb) so the stubs can re-enter the stock code after the
# overwritten instruction bytes.
RAW_SITE = 0x60ce1979
RAW_STOCK = bytes.fromhex("cf f0 f8 fe d8")
RAW_BACK = 0x60ce197e
# The Button Function child asks this capability checker whether each seed SID
# is currently selectable.  Unknown virtual SIDs are reported unavailable, so
# their rows render greyed out and right/OK does nothing.  For the 12 virtual
# SIDs only, replay the stock call with the parent SID so they inherit the
# parent button's availability; every other SID takes the untouched stock path.
CAP_SITE = 0x60df48ab
CAP_STOCK = bytes.fromhex("dd 70 7b a6 ff 00 04")
CAP_GET = 0x6085c41b
CAP_BACK = 0x60df48b2
# Right/OK on a Button Function row reaches a second SID gate.  The selected
# SID is copied to the live picker global, then checked against 0x2f..0x4ed
# before a per-parent validator list is chosen.  Virtual SIDs are above that
# range, so stock sets the global to 0xffff and the picker silently does
# nothing.  Remap only the temporary comparator value to a parent SID that the
# validator table can resolve; the global still holds the virtual SID, so any
# change is saved to the new slot.  The ISO parent 0x5c6 has no validator entry,
# so that one row uses the physical ISO target 0x23b as its picker parent.
PICK_SITE = 0x60dfa8a8
PICK_STOCK = bytes.fromhex("fa c9 ed 04 c3")
PICK_IN = 0x60dfa8b1
PICK_OUT = 0x60dfa997
# Before the picker gate, the activation handler calls a 16-entry SID whitelist.
# The 12 virtual SIDs are absent, so the handler returns before reaching either
# the validator dispatch or the picker.  Report a virtual SID as whitelisted and
# call the stock test for every other SID.
WHITE_SITE = 0x60dfa74d
WHITE_STOCK = bytes.fromhex("cd 95 4c e0 20")
WHITE_BACK = 0x60dfa752
WHITE_GET = 0x60dff3e2
PRESS_SITE = 0x60cc4648
PRESS_STOCK = bytes.fromhex("58 1c fc dc dc 7c f3 60")
PRESS_BACK = 0x60cc4650
REL_SITE = 0x60cc4d72
REL_STOCK = bytes.fromhex("85 ff e9 55 fc dc 88 7e f3 60")
REL_BACK = 0x60cc4d7c
REL_RET = 0x60cc4df0
NOP = 0xcb

# GUI B free space.  Everything here is verified as 0xff before writing.
SEED_AT = 0x612d4800
ROWS_AT = 0x612d5000
CODE_AT = 0x612e0000
PRESS_STUB_AT = CODE_AT + 0x0000
REL_STUB_AT = CODE_AT + 0x0100
RAW_STUB_AT = CODE_AT + 0x0200
LONGTAB_AT = CODE_AT + 0x0300
RELTAB_AT = CODE_AT + 0x0380
BSIDS_AT = CODE_AT + 0x0400
# Separate parent map for the Right/OK validator gate.  It matches PARENTS
# except that the virtual ISO row uses 0x23b instead of the unresolvable 0x5c6.
PICK_PARENT_AT = CODE_AT + 0x0440
CAP_STUB_AT = CODE_AT + 0x0500
PARENT_AT = CODE_AT + 0x0540
PICK_STUB_AT = CODE_AT + 0x0580
WHITE_STUB_AT = CODE_AT + 0x05c0
CODE_FREE_END = CODE_AT + 0x0600

SEED_STOCK_AT = 0x611c9df0
SEED_REC = 0x611ca308
ROWS_STOCK_AT = 0x611d8fe8
ROW_STRIDE = 0x34
ROWS_STOCK_N = 0x17
ROWS_NEW_N = 0x23
DESC = 0x611d9504
DESC_AUX1 = 0x611d9494
DESC_AUX2 = 0x611d94a4
AUX_STRIDE = 8
AUX1_AT = 0x612d6000
AUX2_AT = 0x612d6200

SELECTOR_SID = 0x1b5
SELECTOR_REC = 0x604db9a0
SELECTOR_STOCK_LIST = 0x604d8d84
SELECTOR_STOCK = (0x2f, 0x31, 0x30, 0x23a, 0x23c, 0x32, 0x34, 0x35, 0x33,
                  0x9e, 0x38)

# Main-block free space: 12 private 76-byte Button Function value buffers and
# one fresh button-selector validator list.  This is the final 4 KiB padding
# band below the vector table; it is erased in stock and unclaimed by the
# catalog or generated mods.
VALUE_BASE = 0x600df000
VALUE_LEN = 76
SELECTOR_AT = 0x600df800
STOCK_VALUE_AT = 0x604d8754
STOCK_FULL = (3333, 44, 106, 84, 85, 3297, 88, 22, 3279, 3348, 3349, 3350,
              3351, 3341, 34, 682, 1431, 3352, 472, 603, 6, 9, 436, 567,
              3408, 452, 765, 1139, 1292, 1072, 157, 3428, 1680, 3431, 241,
              36, 1872, 3200)

SEED_STOCK = (0x31, 0x30, 0x4e8, 0x23a, 0x5c6, 0x9e, 0x35, 0x33, 0x23b,
              0x23c, 0x36, 0x37, 0x4e9, 0x4ed, 0x4eb, 0x38)

# Parent first, virtual SID second.  The SID list is also the raw-event index
# order: scratch values 1..12 select these entries.
PARENTS = (0x31, 0x4e8, 0x5c6, 0x35, 0x33, 0x23b,
           0x23c, 0x36, 0x37, 0x38, 0x4eb, 0x4ed)
# The Right/OK validator table has no entry for 0x5c6, so the virtual ISO row
# borrows the physical ISO target 0x23b for picker entry only.  All other rows
# use their real parent.
PICK_PARENTS = (0x31, 0x4e8, 0x23b, 0x35, 0x33, 0x23b,
                0x23c, 0x36, 0x37, 0x38, 0x4eb, 0x4ed)
VSIDS = (0x158, 0x15a, 0x1b8, 0x1d1, 0x2a2, 0x2a3,
         0x341, 0x342, 0x361, 0x367, 0x368, 0x594)
SCRATCH = 0x58f

# Corrected physical long/release pairs.  0x31 has two distinct long events;
# both select virtual target 1 and both matching releases clear it.
LONG_EVENTS = (
    (0x062, 1), (0x06a, 1), (0x06e, 2), (0x1bc, 3), (0x042, 4), (0x03a, 5),
    (0x07e, 6), (0x082, 7), (0x08e, 8), (0x092, 9), (0x096, 10),
    (0x15e, 11), (0x162, 12),
)
RELEASE_EVENTS = (
    (0x061, 1), (0x069, 1), (0x06d, 2), (0x1ba, 3), (0x041, 4), (0x039, 5),
    (0x07d, 6), (0x081, 7), (0x08d, 8), (0x091, 9), (0x095, 10),
    (0x155, 11), (0x159, 12),
)

# Existing settings records reused in place.  Each virtual SID already has a
# key-table entry, a primary registry record and a second-hash record; keeping
# all three avoids the failure mode of earlier record-append experiments.
KEY_BASE = 0x604e4d90
PRIMARY_REC = {
    0x158: 0x604dcd64, 0x15a: 0x604dcd8c, 0x1b8: 0x604dcea4,
    0x1d1: 0x604dceb8, 0x2a2: 0x604dcecc, 0x2a3: 0x604dcee0,
    0x341: 0x604de3bc, 0x342: 0x604de3d0, 0x361: 0x604dcef4,
    0x367: 0x604dd110, 0x368: 0x604dd1ec, 0x594: 0x604dcf08,
    0x58f: 0x604e0568,
}
SECONDARY_REC = {
    0x158: 0x6046b250, 0x15a: 0x6046b28c, 0x1b8: 0x6046b6c4,
    0x1d1: 0x6046b700, 0x2a2: 0x6046b73c, 0x2a3: 0x6046b778,
    0x341: 0x6046f3f0, 0x342: 0x6046f42c, 0x361: 0x6046b3f4,
    0x367: 0x6046e1e4, 0x368: 0x6046e25c, 0x594: 0x6046b7b4,
    0x58f: 0x6046df50,
}
KEY_EXPECT = {
    0x158: bytes.fromhex("61 ed 04 00"),
    0x15a: bytes.fromhex("61 ed 00 00"),
    0x1b8: bytes.fromhex("61 ed 11 00"),
    0x1d1: bytes.fromhex("61 ed 12 00"),
    0x2a2: bytes.fromhex("61 ed 15 00"),
    0x2a3: bytes.fromhex("61 ed 16 00"),
    0x341: bytes.fromhex("f2 8a 03 00"),
    0x342: bytes.fromhex("f2 8a 04 00"),
    0x361: bytes.fromhex("61 ed 17 00"),
    0x367: bytes.fromhex("f1 f5 05 00"),
    0x368: bytes.fromhex("e1 f5 06 00"),
    0x594: bytes.fromhex("61 ed 18 00"),
    0x58f: bytes.fromhex("c1 44 0c 00"),
}
PRIMARY_EXPECT = {
    0x158: bytes.fromhex("58 01 80 00 70 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x15a: bytes.fromhex("5a 01 80 00 70 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x1b8: bytes.fromhex("b8 01 80 00 70 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x1d1: bytes.fromhex("d1 01 80 00 70 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x2a2: bytes.fromhex("a2 02 80 00 70 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x2a3: bytes.fromhex("a3 02 80 00 70 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x341: bytes.fromhex("41 03 80 00 80 9a 4d 60 00 00 00 00 02 00 02 00 00 05 00 00"),
    0x342: bytes.fromhex("42 03 80 00 82 9a 4d 60 00 00 00 00 02 00 02 00 00 05 00 00"),
    0x361: bytes.fromhex("61 03 80 00 70 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x367: bytes.fromhex("67 03 80 00 e4 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x368: bytes.fromhex("68 03 80 00 08 96 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x594: bytes.fromhex("94 05 80 00 70 95 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
    0x58f: bytes.fromhex("8f 05 80 00 d4 a2 4d 60 00 00 00 00 02 00 01 00 00 01 00 00"),
}
SECONDARY_EXPECT = {
    0x158: bytes.fromhex("58 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 6a 87 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8c 9a 2d 60 00 00 00 00 00 00 00 00"),
    0x15a: bytes.fromhex("5a 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 6a 87 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8c 9a 2d 60 00 00 00 00 00 00 00 00"),
    0x1b8: bytes.fromhex("b8 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 6a 87 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8c 9a 2d 60 00 00 00 00 00 00 00 00"),
    0x1d1: bytes.fromhex("d1 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 6a 87 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8c 9a 2d 60 00 00 00 00 00 00 00 00"),
    0x2a2: bytes.fromhex("a2 02 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 6a 87 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8c 9a 2d 60 00 00 00 00 00 00 00 00"),
    0x2a3: bytes.fromhex("a3 02 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 6a 87 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8c 9a 2d 60 00 00 00 00 00 00 00 00"),
    0x341: bytes.fromhex("41 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 27 91 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 4d b5 2d 60 00 00 00 00 00 00 00 00"),
    0x342: bytes.fromhex("42 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 49 91 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 71 b5 2d 60 00 00 00 00 00 00 00 00"),
    0x361: bytes.fromhex("61 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 6a 87 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8c 9a 2d 60 00 00 00 00 00 00 00 00"),
    0x367: bytes.fromhex("67 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 b6 8a 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 0a b2 2d 60 00 00 00 00 00 00 00 00"),
    0x368: bytes.fromhex("68 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 73 8b 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 aa b3 2d 60 00 00 00 00 00 00 00 00"),
    0x594: bytes.fromhex("94 05 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 6a 87 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 8c 9a 2d 60 00 00 00 00 00 00 00 00"),
    0x58f: bytes.fromhex("8f 05 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 fa 8b 2d 60 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 0a b3 2d 60 00 00 00 00 00 00 00 00"),
}
STOCK_5C6_SECONDARY = bytes.fromhex(
    "c6 05 00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
    "00 00 00 00 00 00 00 00 16 81 2d 60 00 00 00 00 "
    "00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 "
    "2c a5 2d 60 00 00 00 00 00 00 00 00")

# Entered at the press dispatcher after the stock action bounds check.  The
# original action is at (28,SP); this frame makes it (84,SP).  GET/SET use the
# 24 bytes below the frame.  On return, d0 = action and a0 = press table, and
# the stub re-enters the stock table lookup at PRESS_BACK.
PRESS_SRC = """add -56,sp
mov d2,(24,sp)
mov d3,(28,sp)
mov a2,(32,sp)
mov a3,(36,sp)
mov a0,(40,sp)
mov a1,(44,sp)
mov (84,sp),d0
mov d0,(52,sp)
mov scratch,d0
call get,[d2,a2],24
exthu d0
and 0x7f,d0
cmp 0,d0
beq normal
cmp 12,d0
bgt normal
mov d0,(48,sp)
add -1,d0
asl2 d0
mov bsids,a0
mov (d0,a0),d0
call get,[d2,a2],24
exthu d0
mov d0,d1
cmp 0,d1
beq normal
cmp 3200,d1
beq normal
mov ftable,a0
mov rows,d0
lookup:
mov (4,a0),d2
cmp d2,d1
beq found
add 12,a0
add -1,d0
bne lookup
bra normal
found:
mov (8,a0),d1
cmp 1,d1
blt normal
cmp 107,d1
bgt normal
mov d1,(52,sp)
normal:
mov (52,sp),d0
mov d0,(84,sp)
mov (24,sp),d2
mov (28,sp),d3
mov (32,sp),a2
mov (36,sp),a3
mov (40,sp),a0
mov (44,sp),a1
mov ptable,a0
add 56,sp
jmp back"""

# Entered at the release dispatcher with d2 = action.  A release long press is
# encoded by scratch bit 7.  The scratch flag is cleared here, after the stock
# release has been dispatched.  A selected action with no release entry skips
# the release table and re-enters the stock epilogue at REL_RET.
REL_SRC = """add -56,sp
mov d2,(24,sp)
mov d3,(28,sp)
mov a2,(32,sp)
mov a3,(36,sp)
mov a0,(40,sp)
mov a1,(44,sp)
mov scratch,d0
call get,[d2,a2],24
exthu d0
cmp 0,d0
beq normal
mov d0,(48,sp)
and 0x80,d0
beq normal
mov scratch,d0
clr d1
call set,[d2,a2],20
mov (48,sp),d0
and 0x7f,d0
cmp 0,d0
beq normal
cmp 12,d0
bgt normal
mov d0,(48,sp)
add -1,d0
asl2 d0
mov bsids,a0
mov (d0,a0),d0
call get,[d2,a2],24
exthu d0
mov d0,d1
cmp 0,d1
beq normal
cmp 3200,d1
beq normal
mov ftable,a0
mov rows,d0
lookup:
mov (4,a0),d2
cmp d2,d1
beq found
add 12,a0
add -1,d0
bne lookup
bra normal
found:
mov (8,a0),d1
cmp 1,d1
blt normal
cmp 107,d1
bgt normal
cmp 55,d1
bgt skip
mov d1,(24,sp)
normal:
mov (24,sp),d1
add -1,d1
asl2 d1
mov (24,sp),d2
mov (28,sp),d3
mov (32,sp),a2
mov (36,sp),a3
mov (40,sp),a0
mov (44,sp),a1
mov rtable,a0
add 56,sp
jmp back
skip:
mov (28,sp),d3
mov (32,sp),a2
mov (36,sp),a3
mov (40,sp),a0
mov (44,sp),a1
add 56,sp
jmp relret"""

# Entered at the Button Function capability check with d3 = seed SID.  A virtual
# SID is swapped for its parent SID just for the stock capability call, so the
# row is judged available exactly like the real button it belongs to.  Every
# other SID takes the untouched stock path.
CAP_SRC = """mov bsids,a2
caploop:
mov (a2),d0
cmp d3,d0
beq capfound
add 4,a2
cmp bsend,a2
bne caploop
call capget,[a2,d3,a3],4
jmp capback
capfound:
mov a2,d0
sub bsids,d0
add parents,d0
mov d0,a2
mov (a2),d3
call capget,[a2,d3,a3],4
jmp capback"""

# Entered at the Right/OK SID gate after the selected SID has already been
# copied to the picker global.  Only the temporary d1 comparator is remapped to
# a validator-compatible parent SID, so the stock per-parent picker opens while
# the global still edits the virtual SID's own settings record.
PICK_SRC = """mov bsids,a2
pickloop:
mov (a2),d0
cmp d1,d0
beq pickfound
add 4,a2
cmp bsend,a2
bne pickloop
bra orig
pickfound:
mov a2,d0
sub bsids,d0
add pickparents,d0
mov d0,a2
mov (a2),d1
orig:
cmp 0x4ed,d1
ble pin
jmp pout
pin:
jmp pickin
pout:
jmp pickout"""

# Entered at the activation handler's SID whitelist call.  The SID is still in
# d0.  A virtual target is accepted without changing any other state; every
# other SID calls the untouched stock whitelist and uses its real result.
WHITE_SRC = """mov d0,d1
mov bsids,a2
wloop:
mov (a2),d0
cmp d1,d0
beq wfound
add 4,a2
cmp bsend,a2
bne wloop
bra wstock
wfound:
mov 1,d0
jmp back
wstock:
mov d1,d0
call whitelist,[],0
jmp back"""

# Replays the two replaced prologue instructions, then records raw long press
# as index 1..12 and matching release as index|0x80.  Native dispatch is not
# touched; the stub returns to the untouched remainder of the raw callback.
RAW_SRC = """movm [d2,d3,a2,a3],(sp)
add -40,sp
add -56,sp
mov d0,(24,sp)
mov d1,(28,sp)
mov d2,(32,sp)
mov d3,(36,sp)
mov a0,(40,sp)
mov a1,(44,sp)
mov a2,(48,sp)
mov a3,(52,sp)
mov (28,sp),d0
mov longtab,a0
mov 13,d1
longloop:
mov (a0),d2
cmp d2,d0
beq longhit
add 8,a0
add -1,d1
bne longloop
bra relcheck
longhit:
mov (4,a0),d1
mov scratch,d0
call set,[d2,a2],20
bra done
relcheck:
mov (28,sp),d0
mov reltab,a0
mov 13,d1
relloop:
mov (a0),d2
cmp d2,d0
beq relhit
add 8,a0
add -1,d1
bne relloop
bra done
relhit:
mov (4,a0),d1
or 0x80,d1
mov scratch,d0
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
jmp back"""


def off(a):
    return a - BASE


def g(a):
    return a - BLOB_B


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def check_main_free(m):
    ranges = (
        (VALUE_BASE, VALUE_BASE + len(VSIDS) * VALUE_LEN),
        (SELECTOR_AT, SELECTOR_AT + 2 * (len(SELECTOR_STOCK) + len(VSIDS))),
    )
    for lo, hi in ranges:
        check(set(m[off(lo):off(hi)]) == {0xff},
              "main free area %#x..%#x is not erased" % (lo, hi))


def check_gui_free(gui):
    ranges = (
        (SEED_AT, SEED_AT + 2 * (len(SEED_STOCK) + len(VSIDS))),
        (ROWS_AT, ROWS_AT + (ROWS_STOCK_N + len(VSIDS)) * ROW_STRIDE),
        (AUX1_AT, AUX1_AT + (ROWS_STOCK_N + len(VSIDS)) * AUX_STRIDE),
        (AUX2_AT, AUX2_AT + (ROWS_STOCK_N + len(VSIDS)) * AUX_STRIDE),
        (CODE_AT, CODE_FREE_END),
    )
    for lo, hi in ranges:
        check(set(gui[g(lo):g(hi)]) == {0xff},
              "GUI B free area %#x..%#x is not erased" % (lo, hi))


def assemble_stubs():
    syms = {
        "scratch": SCRATCH, "get": GET, "set": SET,
        "bsids": BSIDS_AT, "ftable": FTABLE, "rows": FROWS,
        "ptable": PTABLE, "rtable": RTABLE,
        "longtab": LONGTAB_AT, "reltab": RELTAB_AT,
        "relret": REL_RET, "capget": CAP_GET, "capback": CAP_BACK,
        "bsend": BSIDS_AT + 4 * len(VSIDS), "parents": PARENT_AT,
        "pickparents": PICK_PARENT_AT,
        "pickin": PICK_IN, "pickout": PICK_OUT,
        "whitelist": WHITE_GET,
    }
    out = {}
    for name, src, at, back in (
        ("press", PRESS_SRC, PRESS_STUB_AT, PRESS_BACK),
        ("release", REL_SRC, REL_STUB_AT, REL_BACK),
        ("raw", RAW_SRC, RAW_STUB_AT, RAW_BACK),
        ("cap", CAP_SRC, CAP_STUB_AT, CAP_BACK),
        ("pick", PICK_SRC, PICK_STUB_AT, PICK_IN),
        ("white", WHITE_SRC, WHITE_STUB_AT, WHITE_BACK),
    ):
        s = dict(syms)
        s["back"] = back
        out[name] = patch_aspect.assemble_syms(src, at, s)
    return out


def check_stub_sizes(stubs):
    check(len(PICK_PARENTS) == len(VSIDS) == len(PARENTS),
          "picker parent table length differs from virtual target count")
    check(len(stubs["press"]) <= REL_STUB_AT - PRESS_STUB_AT,
          "press stub is too long (%d)" % len(stubs["press"]))
    check(len(stubs["release"]) <= RAW_STUB_AT - REL_STUB_AT,
          "release stub is too long (%d)" % len(stubs["release"]))
    check(len(stubs["raw"]) <= LONGTAB_AT - RAW_STUB_AT,
          "raw stub is too long (%d)" % len(stubs["raw"]))
    check(len(stubs["cap"]) <= PARENT_AT - CAP_STUB_AT,
          "capability stub is too long (%d)" % len(stubs["cap"]))
    check(len(stubs["pick"]) <= WHITE_STUB_AT - PICK_STUB_AT,
          "picker stub is too long (%d)" % len(stubs["pick"]))
    check(len(stubs["white"]) <= CODE_FREE_END - WHITE_STUB_AT,
          "whitelist stub is too long (%d)" % len(stubs["white"]))


def patch_settings(m):
    check_main_free(m)

    # Exact stock guard for every reused settings record.  Reuse in place keeps
    # the key-table, primary record and second-hash record aligned.
    for sid in VSIDS + (SCRATCH,):
        kt = KEY_BASE + 4 * sid
        check(bytes(m[off(kt):off(kt) + 4]) == KEY_EXPECT[sid],
              "settings key entry for SID %#x differs" % sid)
        pr = PRIMARY_REC[sid]
        check(bytes(m[off(pr):off(pr) + 20]) == PRIMARY_EXPECT[sid],
              "primary settings record for SID %#x differs" % sid)
        sr = SECONDARY_REC[sid]
        check(bytes(m[off(sr):off(sr) + 60]) == SECONDARY_EXPECT[sid],
              "second-hash settings record for SID %#x differs" % sid)

    button_values = bytes(m[off(STOCK_VALUE_AT):off(STOCK_VALUE_AT) + VALUE_LEN])
    check(button_values == struct.pack("<%dH" % len(STOCK_FULL), *STOCK_FULL),
          "stock Button Function value list differs")

    for i, sid in enumerate(VSIDS):
        at = VALUE_BASE + i * VALUE_LEN
        m[off(at):off(at) + VALUE_LEN] = button_values
        struct.pack_into("<HHIIHHI", m, off(PRIMARY_REC[sid]),
                         sid, 0x80, at, 0, VALUE_LEN, 2, 0x500)
        # Give each reused SID the stock Button Function converter shape while
        # preserving its own SID word in the second-hash record.
        sr = SECONDARY_REC[sid]
        m[off(sr):off(sr) + 4] = struct.pack("<I", sid)
        m[off(sr) + 4:off(sr) + 60] = STOCK_5C6_SECONDARY[4:]

    # Button selector: stock buttons plus the 12 new targets.
    sel = struct.unpack_from("<HHIIHH", m, off(SELECTOR_REC))
    check(sel == (SELECTOR_SID, 0x80, SELECTOR_STOCK_LIST, 0,
                  2 * len(SELECTOR_STOCK), 2),
          "button-selector validator record differs")
    check(list(struct.unpack_from("<%dH" % len(SELECTOR_STOCK),
                                  m, off(SELECTOR_STOCK_LIST))) ==
          list(SELECTOR_STOCK), "stock button-selector list differs")
    new_selector = tuple(SELECTOR_STOCK) + tuple(VSIDS)
    nbytes = 2 * len(new_selector)
    m[off(SELECTOR_AT):off(SELECTOR_AT) + nbytes] = struct.pack(
        "<%dH" % len(new_selector), *new_selector)
    struct.pack_into("<I", m, off(SELECTOR_REC) + 4, SELECTOR_AT)
    struct.pack_into("<H", m, off(SELECTOR_REC) + 12, nbytes)


def patch_gui(gui, stubs):
    check_gui_free(gui)

    # Descriptor relocation: the row table and both parallel aux tables have to
    # grow together.  The stock aux region only holds 23 entries; raising the
    # descriptor count to 35 would make the new rows read unrelated data and
    # render greyed-out, unsettable entries.
    desc = struct.unpack_from("<6I", gui, g(DESC))
    check(desc == (0x25, ROWS_STOCK_AT, ROWS_STOCK_N, 0, DESC_AUX1, DESC_AUX2),
          "compiled Button Function descriptor differs")

    # The stock aux ranges overlap the descriptor, so copy them before the
    # descriptor pointer words below are changed.
    stock_rows = []
    row_index = {}
    stock_aux1 = []
    stock_aux2 = []
    for i in range(ROWS_STOCK_N):
        o = g(ROWS_STOCK_AT) + i * ROW_STRIDE
        row = bytes(gui[o:o + ROW_STRIDE])
        sid = struct.unpack_from("<I", row, 0)[0]
        check(sid not in row_index,
              "SID %#x is not unique in compiled rows" % sid)
        row_index[sid] = i
        stock_rows.append(row)
        p = g(DESC_AUX1) + i * AUX_STRIDE
        stock_aux1.append(bytes(gui[p:p + AUX_STRIDE]))
        p = g(DESC_AUX2) + i * AUX_STRIDE
        stock_aux2.append(bytes(gui[p:p + AUX_STRIDE]))

    new_table = bytearray(b"".join(stock_rows))
    new_aux1 = bytearray(b"".join(stock_aux1))
    new_aux2 = bytearray(b"".join(stock_aux2))
    used = set(struct.unpack_from("<%dH" % ROWS_STOCK_N, gui, g(SEED_STOCK_AT)))
    for parent, sid in zip(PARENTS, VSIDS):
        check(parent in row_index, "parent SID %#x has no compiled row" % parent)
        i = row_index[parent]
        check(sid not in used, "virtual SID %#x already seeded" % sid)
        used.add(sid)
        row = bytearray(stock_rows[i])
        struct.pack_into("<I", row, 0, sid)
        new_table += row
        new_aux1 += stock_aux1[i]
        new_aux2 += stock_aux2[i]
    check(len(new_table) == ROWS_NEW_N * ROW_STRIDE,
          "unexpected compiled row table size")
    check(len(new_aux1) == ROWS_NEW_N * AUX_STRIDE and
          len(new_aux2) == ROWS_NEW_N * AUX_STRIDE,
          "unexpected compiled aux table size")
    struct.pack_into("<IIII", gui, g(DESC) + 4, ROWS_AT, ROWS_NEW_N, 0, AUX1_AT)
    struct.pack_into("<I", gui, g(DESC) + 20, AUX2_AT)
    gui[g(ROWS_AT):g(ROWS_AT) + len(new_table)] = new_table
    gui[g(AUX1_AT):g(AUX1_AT) + len(new_aux1)] = new_aux1
    gui[g(AUX2_AT):g(AUX2_AT) + len(new_aux2)] = new_aux2

    # Keep all 16 stock targets and append the 12 virtual targets.
    key, lp, cnt = struct.unpack_from("<III", gui, g(SEED_REC))
    check((key, lp, cnt) == (0x2a, SEED_STOCK_AT, len(SEED_STOCK)),
          "Button Function seed record differs")
    check(list(struct.unpack_from("<%dH" % len(SEED_STOCK), gui, g(lp))) ==
          list(SEED_STOCK), "stock Button Function seed differs")
    new_seed = tuple(SEED_STOCK) + tuple(VSIDS)
    nbytes = 2 * len(new_seed)
    gui[g(SEED_AT):g(SEED_AT) + nbytes] = struct.pack(
        "<%dH" % len(new_seed), *new_seed)
    struct.pack_into("<II", gui, g(SEED_REC) + 4, SEED_AT, len(new_seed))

    # Stubs and their private tables.
    for name, at in (("press", PRESS_STUB_AT), ("release", REL_STUB_AT),
                     ("raw", RAW_STUB_AT), ("cap", CAP_STUB_AT),
                     ("pick", PICK_STUB_AT), ("white", WHITE_STUB_AT)):
        code = stubs[name]
        gui[g(at):g(at) + len(code)] = code
    for i, (raw, idx) in enumerate(LONG_EVENTS):
        struct.pack_into("<II", gui, g(LONGTAB_AT) + 8 * i, raw, idx)
    for i, (raw, idx) in enumerate(RELEASE_EVENTS):
        struct.pack_into("<II", gui, g(RELTAB_AT) + 8 * i, raw, idx)
    gui[g(BSIDS_AT):g(BSIDS_AT) + 4 * len(VSIDS)] = struct.pack(
        "<%dI" % len(VSIDS), *VSIDS)
    gui[g(PARENT_AT):g(PARENT_AT) + 4 * len(PARENTS)] = struct.pack(
        "<%dI" % len(PARENTS), *PARENTS)
    gui[g(PICK_PARENT_AT):g(PICK_PARENT_AT) + 4 * len(PICK_PARENTS)] = struct.pack(
        "<%dI" % len(PICK_PARENTS), *PICK_PARENTS)

    # Hooks.  The NOP padding is never executed; it preserves the original
    # instruction bounds while the stubs re-enter after the overwritten bytes.
    for site, stock, stub, back in (
        (RAW_SITE, RAW_STOCK, RAW_STUB_AT, RAW_BACK),
        (PRESS_SITE, PRESS_STOCK, PRESS_STUB_AT, PRESS_BACK),
        (REL_SITE, REL_STOCK, REL_STUB_AT, REL_BACK),
        (CAP_SITE, CAP_STOCK, CAP_STUB_AT, CAP_BACK),
        (PICK_SITE, PICK_STOCK, PICK_STUB_AT, PICK_IN),
        (WHITE_SITE, WHITE_STOCK, WHITE_STUB_AT, WHITE_BACK),
    ):
        check(bytes(gui[g(site):g(site) + len(stock)]) == stock,
              "hook bytes at %#x differ" % site)
        jmp = patch_aspect.assemble_syms(
            "jmp stub", site, {"stub": stub})
        check(len(jmp) == 5, "unexpected jump size at %#x" % site)
        hook = jmp + bytes([NOP]) * (len(stock) - len(jmp))
        gui[g(site):g(site) + len(hook)] = hook
        check(back >= site + len(hook), "stub return overlaps hook at %#x" % site)


def patch_main(main):
    m = bytearray(main)
    check(len(m) == 0x19fffc0,
          "unexpected main block size %d" % len(m))
    csz = struct.unpack_from("<I", m, BLOB_B_OFF + 16)[0]
    raw_gui = olycompress.unpack(m, BLOB_B_OFF)
    check(olycompress.pack(raw_gui) ==
          bytes(m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + csz]),
          "blob B does not recompress identically")

    stubs = assemble_stubs()
    check_stub_sizes(stubs)
    patch_settings(m)
    gui = bytearray(raw_gui)
    patch_gui(gui, stubs)

    c = olycompress.pack(bytes(gui))
    limit = off(BLOB_END) - (BLOB_B_OFF + 32)
    check(len(c) <= limit, "recompressed blob B does not fit")
    old_end = BLOB_B_OFF + 32 + csz
    m[BLOB_B_OFF + 32:BLOB_B_OFF + 32 + len(c)] = c
    if len(c) < csz:
        m[BLOB_B_OFF + 32 + len(c):old_end] = b"\xff" * (
            old_end - BLOB_B_OFF - 32 - len(c))
    struct.pack_into("<I", m, BLOB_B_OFF + 16, len(c))
    check(olycompress.unpack(m, BLOB_B_OFF) == bytes(gui),
          "recompressed blob B does not decode to the edit")
    return bytes(m), stubs


def main(argv):
    if argv and argv[0] == "--check":
        if len(argv) != 2:
            print(__doc__)
            return 1
        data = open(argv[1], "rb").read()
        if len(data) > 0x4000000:
            blocks = olyfw.unpack_blocks(data)
            check(all(b["stored"] == b["calc"] for b in blocks),
                  "input has a bad block checksum")
            data = blocks[0]["plain"]
        _, stubs = patch_main(data)
        print("static checks passed: %d virtual targets, %d long events, "
              "stubs %d/%d/%d/%d/%d bytes" % (len(VSIDS), len(LONG_EVENTS),
                                              len(stubs["press"]),
                                              len(stubs["release"]),
                                              len(stubs["raw"]),
                                              len(stubs["cap"]),
                                              len(stubs["pick"])))
        return 0
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")
    plains = [b["plain"] for b in blocks]
    new_main, stubs = patch_main(plains[0])
    plains[0] = new_main
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x1b40
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))
    check(len(out) == len(fw), "output size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again),
          "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x  stubs %d/%d/%d/%d/%d B" %
          (dst, hashlib.sha256(out).hexdigest(), ver, len(stubs["press"]),
           len(stubs["release"]), len(stubs["raw"]), len(stubs["cap"]),
           len(stubs["pick"])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
