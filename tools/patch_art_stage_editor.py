#!/usr/bin/env python3
"""In-camera Art Filter stage-toggle build (E-M1 Mark III 1.6, EXPERIMENTAL).

    python3 tools/patch_art_stage_editor.py IN.BIN OUT.BIN [--version 0x1812] [--report]
                                            [--stages 0,1,2,3,4,5]

This adds per-stage on/off switches to the six already-decoded Art Filter
parameter groups.  The switches live in the in-camera menu; the PC-side table
editor remains separate.

UI
--
SCP INFO on an active Art Filter uses the stock Color Creator screen (GUI
state 53). The Art Filter marker is installed after stock validation at
0x60e7e633, immediately before the stock editor-request write:

  * the colour ring (SID 0x267) selects one of six stages:
      0 tone curve, 1 colour params, 2 matrix, 3 effect chain,
      4 coefficient records, 5 register records;
  * the saturation bar (SID 0x268) toggles the selected stage on/off.

No new screen, string, menu row or setting ID is added.  The 0x267 and 0x268
validators are narrowed to {0..5} and {0,1}; their label tables reuse ids from
the stock Color Creator tables.  Virtualisation is gated on both the Color
Creator editor request (global 0x61ea1270 == 2) and the Art Filter flag set by
the INFO hook, so the stock Color Creator on non-Art modes is untouched.

Persistence
-----------
Sixteen clean class-7 property keys (one per Art Filter group) store a 6-bit
off-mask.  Default 0 means all stages on.  The GUI getter/setter at
0x602ca6a5 / 0x602ca855 virtualises only 0x267/0x268 while that editor is
active; writes are forwarded to the physical property SID.  These are the same
physical pairs used by patch_per_profile_tone.py, so the two patches are
mutually exclusive.

Runtime gates
-------------
Each gate asks the shared stageoff helper whether the active Art Filter has the
selected bit off.  Disabled states are stock-neutral values, never another
filter's chain or table:

  0 tone curve       0x603df14e -> identity curve 0x60508f06
  1 colour params    0x603dd053 / 0x603dd0aa -> clear all 12 request words
  2 colour matrix    0x603dbf47 -> stock identity branch 0x603dbf76
  3 effect chain     0x603844cb + 0x60381748 -> finalizer + NULL helper slot
  4 coefficient rec  0x603de552 -> stock default resolution at 0x603de7e4
  5 register records 0x603d8873 -> a0 = 0, stock no-record return

The chain gate skips module generation and appends a NULL slot word instead of
the generic helper; it keeps the builder prologue, slot 0, count 1 and the
stock finalizer.  It is a static candidate, not a camera-proven no-op.  The
colour, matrix and coefficient off states are structurally clean but their
visual meaning is inferred; stage 3 still has the highest residual risk because
earlier substitution probes crashed cameras.

STATUS: BUILD ONLY.  Not camera-tested.  Follow the staged sequence in
docs/ART_STAGE_EDITOR.md; do not flash stage 3 first.
"""
import collections
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "mn103"))
import mn103  # noqa: E402
import modcore  # noqa: E402
import olyfw  # noqa: E402
import patch_aspect  # noqa: E402

BASE = modcore.BASE

# A contiguous, all-0xff region that no shipped mod claims.
# 0x600d8010..0x600d87ff is the look-library mod. 0x600d8800..0x600d8a47 is
# the seven-custom-slot mod (bank, stubs and synthesized name table). The next
# padding, 0x600d8a50..0x600d8ff0, is unused and verified 0xff in stock. It ends
# before the filename picker at 0x600d9000.
FREE_LO, FREE_HI = 0x600d8a50, 0x600d8ff0
OFFMASK = 0x600d8a50            # 16 bytes, bit set = stage disabled
PHYS_SIDS = 0x600d8a60          # 16 x u16 physical setting IDs
PHYS_KEYS = 0x600d8a80          # 16 x u16 class-7 property keys
FILTER_MAP = 0x600d8aa0         # 16 x u32 picture-mode codes
STAGE_CELL = 0x600d8ae0         # u32 selected stage 0..5
FLAG_CELL = 0x600d8ae4          # u32 art-editor mode
LOADED_CELL = 0x600d8ae8        # u32 off-mask cache loaded
NEW_268_LIST = 0x600d8aec       # {0,1}
NEW_267_LIST = 0x600d8aee       # {0,1,2,3,4,5}
LABEL_A = 0x600d8af4            # 2 x {s32 value,u32 label}
LABEL_B = 0x600d8b04
LABEL_C = 0x600d8b14            # 6 x {s32 value,u32 label}
BIT_TABLE = 0x600d8b44          # 8 bytes: 1 << stage
CODE_BASE = 0x600d8b50

# Art Filter picture-mode codes (docs/ART_FILTER_MENU.md, art_filter_dump.py).
FILTER_CODES = (0x64, 0x65, 0x66, 0x67, 0x68, 0x69, 0x6a, 0x6b,
                0x6c, 0x6d, 0x77, 0x78, 0x79, 0x7a, 0x7b, 0x7c)

# First 16 clean signed-8-bit class-7 property pairs from
# tools/patch_per_profile_tone.py.  Each has converter 0, count=1/default=0,
# no decoded immediate key xref, and at most 11 SID xrefs.
SIDS = (0x006e, 0x0732, 0x0736, 0x06f3, 0x06f5, 0x0714, 0x0433, 0x0704,
        0x0733, 0x0744, 0x0432, 0x059f, 0x05c5, 0x0575, 0x025f, 0x06e7)
KEYS = (0x8fc1, 0xb9a1, 0xb9f1, 0x9d29, 0x9d59, 0x67a9, 0xeba1, 0x9f21,
        0xb9b1, 0x5381, 0xeb91, 0x4be1, 0x19b1, 0x53d1, 0xe991, 0x97d1)

PROP_TABLE = 0x604e4d90
DESC_LO, DESC_HI = 0x600a1b24, 0x600cb4dc
MAX_SID_IMM_XREFS = 11
DRAFT_SIDS = frozenset((
    0x001e, 0x0025, 0x0029, 0x002b, 0x002e, 0x0039, 0x0045,
    0x0057, 0x0058, 0x006a, 0x006c, 0x006d, 0x0074, 0x00a0,
    0x00a8, 0x0105, 0x0108, 0x0109, 0x010f, 0x0115, 0x011c,
))
# Unsafe 0x2f00 draft keys. These physical pairs deliberately avoid them.
# NOTE: these SIDs/keys are the same first 16 pairs used by
# patch_per_profile_tone.py, so the two patches are mutually exclusive.
DRAFT_KEYS = frozenset((
    0x8ef1, 0x8461, 0x8601, 0x8541, 0x8ca1, 0x87f2, 0x8ce1,
    0x8e61, 0x88f9, 0x8ec1, 0x8a71, 0x8f31, 0x9511, 0x9981,
    0x9a12, 0x92b2, 0x92e2, 0x92f1, 0x30a1, 0x2871, 0x4fc1,
))

# Proven hook sites ---------------------------------------------------------
GET_SITE, GET_STOCK = 0x602ca6a5, bytes.fromhex("1ccd4e12f014")
GET_REAL = 0x602cb8f4
SET_SITE, SET_STOCK = 0x602ca855, bytes.fromhex("4604828f01")
SET_BODY = 0x602ca85a
GET_PROFILE = 0x602eeed1

TONE_SITE, TONE_STOCK, TONE_BACK = 0x603df14e, bytes.fromhex("fa40050710"), 0x603df153
IDENTITY_CURVE = 0x60508f06

# Post-validation hook: stock has decided to open Color Creator and is about
# to write editor-request 2. We only mark whether an Art Filter is active.
POST_SITE, POST_STOCK = 0x60e7e633, bytes.fromhex("8002ddac9805000000")
POST_BACK, SET_REQ = 0x60e7e63c, 0x60ed7ee1
GET_REQ, EDITOR_REQ = 0x60ed7eea, 0x61ea1270

# Additional stage gates. Each uses a stock-neutral disabled value.
COLOR_PACK_SITE = 0x603dd053
COLOR_PACK_STOCK = bytes.fromhex("f065f1e2f86102")
COLOR_PACK_BACK = 0x603dd05a
COLOR_ZERO_SITE = 0x603dd0aa
COLOR_ZERO_STOCK = bytes.fromhex("f8200c00f81064")
COLOR_ZERO_BACK = 0x603dd0b1

MATRIX_SITE = 0x603dbf47
MATRIX_STOCK = bytes.fromhex("fccb64000101")
MATRIX_BACK = 0x603dbf4d
MATRIX_IDENTITY_BRANCH = 0x603dbf76
IDENTITY_MATRIX = 0x6051ae5e

# A d1-selected pre-transform runs before the picture-mode matrix selector.
# Gate it as part of stage 2 so the disabled state skips both transforms.
MATRIX_PRE_SITE = 0x603dbf2f
MATRIX_PRE_STOCK = bytes.fromhex("8414cddcfe0000")  # includes the CALL operand tail
MATRIX_PRE_BACK = 0x603dbf36
MATRIX_SELECT = 0x603dbe0d

COEFF_SITE = 0x603de552
COEFF_STOCK = bytes.fromhex("f045f84101")
COEFF_BACK = 0x603de557
COEFF_RESOLVE = 0x603de7e4  # stock "no key" default, then all 1808/1809 overrides

REGISTER_SITE = 0x603d8873
REGISTER_STOCK = bytes.fromhex("9325f405f17d71")
REGISTER_BACK = 0x603d887a

CHAIN_SITE = 0x603844cb
CHAIN_STOCK = bytes.fromhex("8c14a000c9")
CHAIN_BACK = 0x603844d0
CHAIN_OFF = 0x60385433  # stock finalizer after slot 0 / count 1

# The post-builder path still appends the generic helper after the skipped
# module range. With stage 3 off, append a NULL slot word so the consumer stops
# after the harmless slot-0 thunk; counts and the finalizer stay untouched.
CHAIN_APPEND_SITE = 0x60381748
CHAIN_APPEND_STOCK = bytes.fromhex("fccec6303860")
CHAIN_APPEND_BACK = 0x6038174e
CHAIN_APPEND_HELPER = 0x603830c6

VALIDATOR_267 = 0x604ddb4c
VALIDATOR_268 = 0x604ddb60
STOCK_267_LIST = 0x604d987b
STOCK_268_LIST = 0x604d9899
STOCK_LABEL_A, STOCK_LABEL_B = 0x611d2da0, 0x611d2de0
STOCK_LABEL_C = 0x611d2cb0
INIT_LABEL_SITES = ((0x60e022e1, STOCK_LABEL_A), (0x60e022f2, STOCK_LABEL_B))
INIT_COUNT_SITES = (0x60e022e7, 0x60e022f8)
HUE_LABEL_SITE, HUE_COUNT_SITE = 0x60e022a8, 0x60e022a5


# Return d0 = Art Filter index 0..15, or 0xff if picture mode is not an Art
# Filter.  d2/d3/a2/a3 are preserved by the caller's CALL save mask.
FILTER_SRC = r"""
mov 0x6f,d0
call getorig,[d2,d3,a2],20
and 0xff,d0
mov filtmap,a1
mov 0,d2
1:
mov (a1),d1
cmp 0,d1
beq 2f
cmp d1,d0
beq 3f
add 4,a1
add 1,d2
cmp 16,d2
bne 1b
2:
mov 0xff,d0
bra 4f
3:
mov d2,d0
4:
ret [d2,d3,a2,a3],24
"""

# Populate the off-mask cache from the persistent property keys once.
LOAD_SRC = r"""
mov loaded,a3
mov (a3),d0
cmp 0,d0
bne done
mov 0,d2
1:
mov physids,a2
add d2,d2
movhu (d2,a2),d0
call getorig,[d2,d3,a2],20
and 0x3f,d0
mov offmask,a1
add d2,a1
movbu d0,(a1)
add 1,d2
cmp 16,d2
bne 1b
mov 1,d0
mov loaded,a3
mov d0,(a3)
done:
ret [d2,d3,a2,a3],24
"""

GET_SRC = r"""
exthu d0
mov d0,d2
call getreq,[],0
cmp 2,d0
bne clear
mov flagcell,a0
mov (a0),d0
cmp 0,d0
beq clear
cmp 0x267,d2
beq getstage
cmp 0x268,d2
beq getbit
bra orig
clear:
clr d0
mov flagcell,a0
mov d0,(a0)
mov loaded,a0
mov d0,(a0)
orig:
call getreal,[d2,d3,a2,a3],20
ret [],4
getstage:
mov stagecell,a0
mov (a0),d0
ret [],4
getbit:
call loadmasks,[d2,d3,a2,a3],24
call getfilter,[d2,d3,a2,a3],24
cmp 0xff,d0
beq orig
mov d0,d3
mov bitbase,a1
mov stagecell,a0
mov (a0),d0
add d0,a1
movbu (a1),d1
mov offmask,a1
add d3,a1
movbu (a1),d0
and d1,d0
cmp 0,d0
beq bitoff
mov 1,d0
ret [],4
bitoff:
clr d0
ret [],4
"""

SET_SRC = r"""
mov d1,(4,sp)
mov d0,d2
call getreq,[],0
cmp 2,d0
bne clear
mov flagcell,a0
mov (a0),d0
cmp 0,d0
beq clear
cmp 0x267,d2
beq setstage
cmp 0x268,d2
beq setbit
bra body
clear:
clr d0
mov flagcell,a0
mov d0,(a0)
mov loaded,a0
mov d0,(a0)
body:
mov (4,sp),d1
mov d2,d0
mov 1,d3
jmp setbody
setstage:
mov (4,sp),d0
cmp 5,d0
ble s1
mov 5,d0
s1:
cmp 0,d0
bge s2
clr d0
s2:
mov stagecell,a1
mov d0,(a1)
mov 1,d0
ret [d2,d3],16
setbit:
mov d2,a3
call loadmasks,[d2,d3,a2,a3],24
call getfilter,[d2,d3,a2,a3],24
cmp 0xff,d0
beq body
mov d0,d2
mov stagecell,a0
mov (a0),a0
mov bitbase,a1
add a0,a1
movbu (a1),d3
mov offmask,a1
add d2,a1
movbu (a1),d0
mov (4,sp),d1
cmp 0,d1
beq clearbit
or d3,d0
bra storebit
clearbit:
not d3
and d3,d0
storebit:
add -12,sp
mov d0,(0,sp)
mov d2,(4,sp)
mov a3,(8,sp)
mov d0,d1
mov (4,sp),d2
mov physids,a2
add d2,d2
movhu (d2,a2),d0
mov 1,d3
call setbody,[d2,d3],16
mov (0,sp),d1
mov (4,sp),d2
cmp 0,d0
bne done
mov offmask,a1
add d2,a1
movbu d1,(a1)
done:
mov (8,sp),d2
add 12,sp
ret [d2,d3],16
"""

# Hook at 0x60e7e633, after stock has validated the Color Creator request.
# Save d1/a0/a1 because getfilter's ABI does not preserve them, invalidate the
# off-mask cache, mark whether an Art Filter is active, then replay the stock
# editor-request write and resume at 0x60e7e63c.
POST_SRC = r"""
add -12,sp
mov a0,(0,sp)
mov a1,(4,sp)
mov d1,(8,sp)
clr d0
mov loaded,a3
mov d0,(a3)
call getfilter,[d2,d3,a2,a3],24
cmp 0xff,d0
beq noart
mov 1,d0
bra setflag
noart:
clr d0
setflag:
mov flagcell,a3
mov d0,(a3)
mov (8,sp),d1
mov (4,sp),a1
mov (0,sp),a0
add 12,sp
mov 2,d0
call setreq,[],0
jmp postback
"""

# d0 = stage bit (1 << stage); returns d0 = 1 if an Art Filter is active and
# that stage is off, else 0.  d2/d3/a2/a3 are preserved for the caller. The
# editor request is checked here as well as in the GUI stubs, so an unhooked
# navigation exit cannot leave the gates armed after the editor closes.
STAGE_OFF_SRC = r"""
mov d0,d3
call getreq,[],0
cmp 2,d0
bne inactive
call getfilter,[d2,d3,a2,a3],24
cmp 0xff,d0
beq inactive
mov d0,d2
call loadmasks,[d2,d3,a2,a3],24
mov offmask,a1
add d2,a1
movbu (a1),d0
and d3,d0
cmp 0,d0
beq zero
mov 1,d0
ret [d2,d3,a2,a3],24
zero:
clr d0
ret [d2,d3,a2,a3],24
inactive:
clr d0
mov flagcell,a1
mov d0,(a1)
mov loaded,a1
mov d0,(a1)
ret [d2,d3,a2,a3],24
"""

TONE_SRC = r"""
add -8,sp
mov a0,(0,sp)
mov d1,(4,sp)
mov 1,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq stock
mov 0x60508f06,a0
mov (4,sp),d1
add 8,sp
ret [d2,d3,a2,a3],24
stock:
mov (0,sp),a0
mov (4,sp),d1
add 8,sp
movbu (1797,a0),d0
extb d0
jmp back
"""

# Stage 1: colour parameters. Both central writers are gated; the disabled
# state clears all 12 request words, matching the stock clear path used by
# Dramatic Tone and by normal jobs with byte 1800 != 0. The stock default pair
# at 0x6051b032/3e is not a proven identity, so it is not used here.
COLOR_PACK_SRC = r"""
add -12,sp
mov a0,(0,sp)
mov a1,(4,sp)
mov d0,(8,sp)
mov 2,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq on
mov (0,sp),a0
clr d0
mov d0,(100,a0)
mov d0,(104,a0)
mov d0,(108,a0)
mov d0,(112,a0)
mov d0,(116,a0)
mov d0,(120,a0)
add 12,sp
retf [a2],4
on:
mov (8,sp),d0
mov (4,sp),a1
mov (0,sp),a0
add 12,sp
movhu (a1),d1
mov d0,a2
movhu (2,a1),d0
jmp packback
"""

COLOR_ZERO_SRC = r"""
add -4,sp
mov a0,(0,sp)
mov 2,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq on
mov (0,sp),a0
mov (12,a0),a0
clr d0
mov d0,(100,a0)
mov d0,(104,a0)
mov d0,(108,a0)
mov d0,(112,a0)
mov d0,(116,a0)
mov d0,(120,a0)
add 4,sp
retf [],0
on:
mov (0,sp),a0
add 4,sp
mov (12,a0),a0
clr d0
mov d0,(100,a0)
jmp zeroback
"""

# Stage 2 companion: skip the earlier d1-selected matrix transform. d1 must be
# replayed on the on-path; d2/d3/a2/a3 survive stageoff, so the later identity
# branch still sees the picture-mode code and buffers it expects.
MATRIX_PRE_SRC = r"""
add -4,sp
mov d1,(0,sp)
mov 4,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq on
add 4,sp
jmp matrixid
on:
mov (0,sp),d1
add 4,sp
mov d1,d0
extbu d0
call matrixselect,[],0
jmp matrixpreback
"""

# Stage 2: colour matrix. Divert to the stock identity branch.
MATRIX_SRC = r"""
add -16,sp
mov a0,(0,sp)
mov a1,(4,sp)
mov d0,(8,sp)
mov d1,(12,sp)
mov 4,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq on
add 16,sp
jmp matrixid
on:
mov (12,sp),d1
mov (8,sp),d0
mov (4,sp),a1
mov (0,sp),a0
add 16,sp
cmp 0x1010064,d3
jmp matrixback
"""

# Stage 3: effect chain. Skip module generation but keep the builder prologue,
# slot 0, count 1, and the stock finalizer.
CHAIN_SRC = r"""
add -16,sp
mov a0,(0,sp)
mov a1,(4,sp)
mov d0,(8,sp)
mov d1,(12,sp)
mov 8,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq on
add 16,sp
jmp chainoff
on:
mov (12,sp),d1
mov (8,sp),d0
mov (4,sp),a1
mov (0,sp),a0
add 16,sp
mov d3,d0
extbu d0
cmp 0,d0
jmp chainback
"""

# Stage 3 companion: block the generic helper append. d1 is the slot index and
# is not preserved by stageoff, so it is saved here. a0 (count pointer) and a2
# (slot base) survive stageoff; d2/d3/a2/a3 are preserved by its call mask.
CHAIN_APPEND_SRC = r"""
add -4,sp
mov d1,(0,sp)
mov 8,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq on
clr d2
bra resume
on:
mov chainhelper,d2
resume:
mov (0,sp),d1
add 4,sp
jmp chainappendback
"""

# Stage 4: coefficient records. Route disabled jobs through the stock
# "no key" default resolution so the 1808/1809 mode overrides still apply.
COEFF_SRC = r"""
add -8,sp
mov a0,(0,sp)
mov a1,(4,sp)
mov 0x10,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq on
add 8,sp
jmp coeffresolve
on:
mov (4,sp),a1
mov (0,sp),a0
add 8,sp
movbu (a1),d1
movbu (1,a1),d0
jmp coeffback
"""

# Stage 5: register records. Return 0; both callers have stock no-record paths.
REGISTER_SRC = r"""
add -4,sp
mov a0,(0,sp)
mov 0x20,d0
call stageoff,[d2,d3,a2,a3],24
cmp 0,d0
beq on
mov 0,a0
add 4,sp
ret [d2,d3,a2,a3],0x18
on:
mov (0,sp),a0
add 4,sp
mov a0,a3
mov 0x5f4,a1
add a3,a1
mov (a1),d0
jmp regback
"""


def check(cond, msg):
    if not cond:
        raise SystemExit("refusing to patch: " + msg)


def off(addr):
    return addr - BASE


def assemble(src, at, syms):
    return patch_aspect.assemble_syms(src, at, syms)


def descriptor_records(img):
    """Parse the class-7 descriptor stream as {u16 key,u16 count,u32 default}."""
    records = collections.defaultdict(list)
    for p in range(DESC_LO, DESC_HI, 4):
        key, count = struct.unpack_from("<HH", img, off(p))
        default = struct.unpack_from("<I", img, off(p + 4))[0]
        if key and count < 0x1000:
            records[key].append((p, count, default))
    return records


def immediate_refs(img):
    """Count decoded imm16/imm32 operands (raw scans produce false hits)."""
    refs = collections.Counter()
    for i in range(len(img) - 6):
        if img[i] not in (0x2c, 0x2d, 0x2e, 0x2f, 0xfc):
            continue
        decoded = mn103.decode(img, i, BASE + i)
        if not decoded:
            continue
        for name, (value, _signed, width) in decoded[2].get("vals", {}).items():
            if name.startswith("imm") and width in (16, 32):
                refs[value] += 1
    return refs


def verify_properties(img):
    check(len(SIDS) == len(KEYS) == len(FILTER_CODES) == 16,
          "physical tables must have 16 entries")
    check(len(set(SIDS)) == len(set(KEYS)) == len(set(FILTER_CODES)) == 16,
          "physical tables contain duplicates")
    check(not (set(SIDS) & DRAFT_SIDS), "physical SIDs reuse the unsafe draft set")
    check(not (set(KEYS) & DRAFT_KEYS), "physical keys reuse the unsafe draft set")

    records = descriptor_records(img)
    refs = immediate_refs(img)
    for sid, key in zip(SIDS, KEYS):
        got, converter = struct.unpack_from("<HH", img, off(PROP_TABLE + 4 * sid))
        check(got == key and converter == 0,
              "property entry for SID %#x is not key %#x/converter 0" % (sid, key))
        check(key & 0x100 and (key & 7) != 2,
              "key %#x for SID %#x is not signed 8-bit" % (key, sid))
        check(any(count == 1 and default == 0 for _, count, default in records.get(key, ())),
              "no clean count=1/default=0 descriptor for key %#x" % key)
        check(refs[key] == 0,
              "physical key %#x has %d decoded immediate xrefs" % (key, refs[key]))
        check(refs[sid] <= MAX_SID_IMM_XREFS,
              "physical SID %#x has %d decoded immediate xrefs" % (sid, refs[sid]))


def label_for(img, base, value):
    for i in range(8):
        v, label = struct.unpack_from("<iI", img, off(base + 8 * i))
        if v == value:
            return label
    raise SystemExit("refusing to patch: no label for value %d at %#x" % (value, base))


def check_regions(regions):
    for i, (aname, astart, aend) in enumerate(regions):
        check(FREE_LO <= astart and aend <= FREE_HI,
              "%s leaves the free area (%#x..%#x)" % (aname, astart, aend))
        for bname, bstart, bend in regions[i + 1:]:
            check(aend <= bstart or bend <= astart,
                  "%s %#x..%#x overlaps %s %#x..%#x" %
                  (aname, astart, aend, bname, bstart, bend))


def verify_code(code, at, name):
    """Every byte of a generated stub must decode to a complete instruction."""
    i = 0
    while i < len(code):
        decoded = mn103.decode(code, i, at + i)
        check(decoded is not None and decoded[0] > 0,
              "%s stub has undecodable byte at %#x" % (name, at + i))
        check(not decoded[1].startswith("UDF"),
              "%s stub has undefined opcode at %#x: %s" %
              (name, at + i, decoded[1]))
        i += decoded[0]
    check(i == len(code), "%s stub decode overran" % name)


def patch_runtime(runtime, stages=None):
    """Patch the runtime image. STAGES is the set of gate numbers 0..5 to enable;
    omitted means all six. Ungated stages are verified stock and left untouched."""
    stages = set(range(6)) if stages is None else set(stages)
    check(stages <= set(range(6)), "stage numbers must be 0..5")
    m = bytearray(runtime)
    verify_properties(m)

    check(set(m[off(FREE_LO):off(FREE_HI)]) == {0xff},
          "work area %#x-%#x is not free" % (FREE_LO, FREE_HI))
    for site, stock in ((GET_SITE, GET_STOCK), (SET_SITE, SET_STOCK),
                        (TONE_SITE, TONE_STOCK), (POST_SITE, POST_STOCK),
                        (COLOR_PACK_SITE, COLOR_PACK_STOCK),
                        (COLOR_ZERO_SITE, COLOR_ZERO_STOCK),
                        (MATRIX_SITE, MATRIX_STOCK),
                        (MATRIX_PRE_SITE, MATRIX_PRE_STOCK),
                        (CHAIN_SITE, CHAIN_STOCK),
                        (CHAIN_APPEND_SITE, CHAIN_APPEND_STOCK),
                        (COEFF_SITE, COEFF_STOCK),
                        (REGISTER_SITE, REGISTER_STOCK)):
        check(bytes(m[off(site):off(site) + len(stock)]) == stock,
              "stock bytes at %#x differ" % site)
    for site, label_addr in INIT_LABEL_SITES:
        check(bytes(m[off(site):off(site) + 2]) == b"\xfc\xdd",
              "label pointer opcode at %#x differs" % site)
        check(struct.unpack_from("<I", m, off(site + 2))[0] == label_addr,
              "label pointer at %#x differs" % site)
    for site in INIT_COUNT_SITES:
        check(bytes(m[off(site):off(site) + 2]) == b"\x85\x08",
              "label count at %#x differs" % site)
    check(bytes(m[off(HUE_LABEL_SITE):off(HUE_LABEL_SITE) + 2]) == b"\xfc\xdd" and
          struct.unpack_from("<I", m, off(HUE_LABEL_SITE + 2))[0] == STOCK_LABEL_C,
          "hue label pointer differs")
    check(bytes(m[off(HUE_COUNT_SITE):off(HUE_COUNT_SITE) + 2]) == b"\x85\x1e",
          "hue label count differs")

    for rec, sid, lst, count in ((VALIDATOR_267, 0x267, STOCK_267_LIST, 30),
                                 (VALIDATOR_268, 0x268, STOCK_268_LIST, 8)):
        check(struct.unpack_from("<HHIIHHI", m, off(rec))[0] == sid,
              "validator record for %#x differs" % sid)
        check(struct.unpack_from("<I", m, off(rec) + 4)[0] == lst,
              "validator list for %#x differs" % sid)
        check(struct.unpack_from("<I", m, off(rec) + 8)[0] == 0,
              "validator alt list for %#x differs" % sid)
        check(struct.unpack_from("<H", m, off(rec) + 12)[0] == count,
              "validator count for %#x differs" % sid)
        check(struct.unpack_from("<H", m, off(rec) + 14)[0] == 1,
              "validator element size for %#x differs" % sid)
    check(bytes(m[off(STOCK_267_LIST):off(STOCK_267_LIST) + 6]) == bytes(range(6)),
          "stock 0x267 list does not start at 0")
    check(bytes(m[off(STOCK_268_LIST):off(STOCK_268_LIST) + 8]) ==
          bytes.fromhex("fcfdfeff00010203"), "stock 0x268 list differs")

    # --- data --------------------------------------------------------------
    m[off(OFFMASK):off(OFFMASK) + 16] = b"\x00" * 16
    struct.pack_into("<16H", m, off(PHYS_SIDS), *SIDS)
    struct.pack_into("<16H", m, off(PHYS_KEYS), *KEYS)
    struct.pack_into("<16I", m, off(FILTER_MAP), *FILTER_CODES)
    struct.pack_into("<III", m, off(STAGE_CELL), 0, 0, 0)
    m[off(NEW_268_LIST):off(NEW_268_LIST) + 2] = b"\x00\x01"
    m[off(NEW_267_LIST):off(NEW_267_LIST) + 6] = bytes(range(6))
    m[off(BIT_TABLE):off(BIT_TABLE) + 8] = bytes(1 << i for i in range(8))
    la = b"".join(struct.pack("<iI", v, label_for(m, STOCK_LABEL_A, v)) for v in (0, 1))
    lb = b"".join(struct.pack("<iI", v, label_for(m, STOCK_LABEL_B, v)) for v in (0, 1))
    lc = b"".join(struct.pack("<iI", v, label_for(m, STOCK_LABEL_C, v)) for v in range(6))
    m[off(LABEL_A):off(LABEL_A) + len(la)] = la
    m[off(LABEL_B):off(LABEL_B) + len(lb)] = lb
    m[off(LABEL_C):off(LABEL_C) + len(lc)] = lc
    for site, _old in INIT_LABEL_SITES:
        new = LABEL_A if site == INIT_LABEL_SITES[0][0] else LABEL_B
        struct.pack_into("<I", m, off(site + 2), new)
    for site in INIT_COUNT_SITES:
        m[off(site):off(site) + 2] = b"\x85\x02"
    struct.pack_into("<I", m, off(HUE_LABEL_SITE + 2), LABEL_C)
    m[off(HUE_COUNT_SITE):off(HUE_COUNT_SITE) + 2] = b"\x85\x06"

    struct.pack_into("<I", m, off(VALIDATOR_267) + 4, NEW_267_LIST)
    struct.pack_into("<H", m, off(VALIDATOR_267) + 12, 6)
    struct.pack_into("<I", m, off(VALIDATOR_268) + 4, NEW_268_LIST)
    struct.pack_into("<H", m, off(VALIDATOR_268) + 12, 2)

    # --- code --------------------------------------------------------------
    syms = {
        "getorig": GET_PROFILE, "getreq": GET_REQ, "getreal": GET_REAL,
        "setbody": SET_BODY, "offmask": OFFMASK, "physids": PHYS_SIDS,
        "physkeys": PHYS_KEYS, "filtmap": FILTER_MAP, "stagecell": STAGE_CELL,
        "flagcell": FLAG_CELL, "loaded": LOADED_CELL, "bitbase": BIT_TABLE,
        "setreq": SET_REQ, "back": TONE_BACK, "postback": POST_BACK,
        "packback": COLOR_PACK_BACK, "zeroback": COLOR_ZERO_BACK,
        "matrixid": MATRIX_IDENTITY_BRANCH, "matrixback": MATRIX_BACK,
        "matrixselect": MATRIX_SELECT, "matrixpreback": MATRIX_PRE_BACK,
        "coeffresolve": COEFF_RESOLVE, "coeffback": COEFF_BACK,
        "regback": REGISTER_BACK, "chainoff": CHAIN_OFF,
        "chainback": CHAIN_BACK, "chainhelper": CHAIN_APPEND_HELPER,
        "chainappendback": CHAIN_APPEND_BACK,
    }
    a = CODE_BASE
    stubs = {}
    stub_addrs = {}
    sources = [("getfilter", FILTER_SRC), ("loadmasks", LOAD_SRC),
               ("stageoff", STAGE_OFF_SRC), ("get", GET_SRC), ("set", SET_SRC),
               ("post", POST_SRC)]
    if 0 in stages:
        sources.append(("tone", TONE_SRC))
    if 1 in stages:
        sources.extend((("colpack", COLOR_PACK_SRC), ("colzero", COLOR_ZERO_SRC)))
    if 2 in stages:
        sources.extend((("matrixpre", MATRIX_PRE_SRC), ("matrix", MATRIX_SRC)))
    if 3 in stages:
        sources.extend((("chain", CHAIN_SRC),
                        ("chainappend", CHAIN_APPEND_SRC)))
    if 4 in stages:
        sources.append(("coeff", COEFF_SRC))
    if 5 in stages:
        sources.append(("register", REGISTER_SRC))
    for name, src in sources:
        stub_addrs[name] = a
        local = dict(syms)
        for known, known_addr in stub_addrs.items():
            local[known] = known_addr
        code = assemble(src, a, local)
        check(code, "%s stub is empty" % name)
        verify_code(code, a, name)
        stubs[name] = (a, code)
        m[off(a):off(a) + len(code)] = code
        a += len(code)
        a = (a + 15) & ~15
    check(a <= FREE_HI, "stub area overflow: %#x > %#x" % (a, FREE_HI))
    check_regions((
        ("offmask", OFFMASK, OFFMASK + 16),
        ("physical SIDs", PHYS_SIDS, PHYS_SIDS + 32),
        ("physical keys", PHYS_KEYS, PHYS_KEYS + 32),
        ("filter map", FILTER_MAP, FILTER_MAP + 64),
        ("cells and lists", STAGE_CELL, LABEL_A),
        ("label tables", LABEL_A, BIT_TABLE),
        ("bit table", BIT_TABLE, BIT_TABLE + 8),
        ("stubs", CODE_BASE, a),
    ))

    # --- hooks -------------------------------------------------------------
    hooks = [
        (GET_SITE, GET_STOCK, "get"),
        (SET_SITE, SET_STOCK, "set"),
        (POST_SITE, POST_STOCK, "post"),
    ]
    stage_hooks = {
        0: [(TONE_SITE, TONE_STOCK, "tone")],
        1: [(COLOR_PACK_SITE, COLOR_PACK_STOCK, "colpack"),
            (COLOR_ZERO_SITE, COLOR_ZERO_STOCK, "colzero")],
        2: [(MATRIX_PRE_SITE, MATRIX_PRE_STOCK, "matrixpre"),
            (MATRIX_SITE, MATRIX_STOCK, "matrix")],
        3: [(CHAIN_SITE, CHAIN_STOCK, "chain"),
            (CHAIN_APPEND_SITE, CHAIN_APPEND_STOCK, "chainappend")],
        4: [(COEFF_SITE, COEFF_STOCK, "coeff")],
        5: [(REGISTER_SITE, REGISTER_STOCK, "register")],
    }
    for n in sorted(stages):
        hooks.extend(stage_hooks[n])
    for site, stock, name in hooks:
        jmp = assemble("jmp stub", site, {"stub": stubs[name][0]})
        check(len(jmp) == 5, "hook jump at %#x is not 5 bytes" % site)
        check(len(jmp) <= len(stock), "hook at %#x is shorter than stock" % site)
        m[off(site):off(site) + len(jmp)] = jmp
        for k in range(len(jmp), len(stock)):
            m[off(site) + k] = 0xcb

    for name, (addr, code) in stubs.items():
        check(bytes(m[off(addr):off(addr) + len(code)]) == code,
              "%s stub round trip failed" % name)
    return bytes(m), stubs


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    fw = olyfw.read(src)
    modcore.verify_stock(fw)
    blocks = olyfw.unpack_blocks(fw)
    check(all(b["stored"] == b["calc"] for b in blocks),
          "input has a bad block checksum")
    check(blocks[0]["info"]["type"] == "OE" and
          blocks[0]["info"]["model"] == modcore.MODEL_ID,
          "first block is not the E-M1 Mark III main code block")

    stages = None
    if "--stages" in argv:
        raw = argv[argv.index("--stages") + 1]
        stages = set(int(x, 0) for x in raw.split(","))
        check(stages and stages <= set(range(6)), "--stages: use 0..5, comma separated")
    runtime = bytearray(modcore.runtime_image(blocks[0]["plain"]))
    patched, stubs = patch_runtime(runtime, stages)
    out_main = modcore.rebuild_main(blocks[0]["plain"], patched)

    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else 0x1812
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), out_main if i == 0 else b["plain"],
                                 bytes(tail))
    check(len(out) == len(fw), "output size changed")
    again = olyfw.unpack_blocks(bytes(out))
    check(all(b["stored"] == b["calc"] for b in again),
          "output block checksum check failed")
    rebuilt = b"".join(olyfw.build_block(b["head"], b["plain"], b["tail"])
                       for b in again)
    check(rebuilt == bytes(out), "output round trip failed")
    check(modcore.runtime_image(again[0]["plain"]) == patched,
          "blob round trip changed the patched runtime image")

    with open(dst, "wb") as fh:
        fh.write(out)
    print("wrote %s  sha256 %s  version %#06x  stages %s" %
          (dst, hashlib.sha256(out).hexdigest(), ver,
           ",".join(str(n) for n in sorted(stages if stages is not None else range(6)))))
    for name, (addr, code) in stubs.items():
        print("  %-9s %#x (%d bytes)" % (name, addr, len(code)))
    enabled = stages if stages is not None else set(range(6))
    stage_sites = {0: (TONE_SITE,), 1: (COLOR_PACK_SITE, COLOR_ZERO_SITE),
                   2: (MATRIX_PRE_SITE, MATRIX_SITE),
                   3: (CHAIN_SITE, CHAIN_APPEND_SITE),
                   4: (COEFF_SITE,), 5: (REGISTER_SITE,)}
    gates = " ".join("%d:%s" % (n, "/".join("%#x" % a for a in stage_sites[n]))
                     for n in sorted(enabled))
    print("  hooks: GUI %#x/%#x, INFO %#x, stages %s" %
          (GET_SITE, SET_SITE, POST_SITE, gates))
    if "--report" in argv:
        diff = [i for i in range(len(fw)) if fw[i] != out[i]]
        ranges = []
        for i in diff:
            if ranges and i == ranges[-1][1] + 1:
                ranges[-1][1] = i
            else:
                ranges.append([i, i])
        print("  file bytes changed: %d in %d ranges" % (len(diff), len(ranges)))
        for lo, hi in ranges:
            print("    %#x..%#x (%d bytes)" % (lo, hi, hi - lo + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
