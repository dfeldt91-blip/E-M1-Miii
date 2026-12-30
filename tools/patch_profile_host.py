#!/usr/bin/env python3
"""
patch_profile_host.py - PEN-F Color Profile host screen on the E-M1 Mark III 1.6.

  python3 tools/patch_profile_host.py IN.BIN OUT.BIN --donor PENF.BIN [--version 0x1600]

Lifts the PEN-F 3.1 host-screen code (class 0x58 wrapper + its four child
methods, class 0x13 widget container, the container class, the part base ctor
and method, and a small memcpy helper) into blob B's free tail, relocates every
internal absolute reference, rewrites cross-region calls and external calls
through a counterpart map, maps the PEN-F RAM/global tables to zeroed
scratch (the runtime-initialised callback table gets 22 safe RETF entries),
and guards the four layout DIVs so a zero divisor cannot raise A-CPU-DIV0.

Placement (documented, checked free in the stock image and against
builder/mods.json):
  0x612e7400  OlyApi singleton stub objects/vtables/getters (standalone only)
  0x612e7600  short-branch trampolines
  0x612e7800  copy of the E-M1 class registry table + 3 new entries
  0x612e8000  code + data + scratch + fake parent + shims + trap pool

Test hook: the E-M1 class registry table 0x611d7c10 is copied and extended
with ids 0x91 (lifted container factory), 0x92 (lifted class 0x13 factory) and
0x93 (lifted class 0x58 factory); the registry scan's table pointer and bound
(0x60e08e91, 0x60e08ea7) point at the copy.  The stock table and every live
class id stay untouched.  In the lab (the widget lands at 0x61b0d970, the
heap's first block; call:@FILE carries sp/scratch, which the session token
does not):

  call:0x60e08e8b:d0=0x91,a0=0,frame=0xa0/0xc            # container
  call:0x60e08e8b:d0=0x92,a0=0x612e9c60,frame=0xa0/0xc    # widget (fake parent)
  write:0x61b0df38=01000000                              # changed flag: force closes
  call:@draw.json   # {"fn":"0x612e8b15","regs":{"a0":"0x61b0d970"},
                    #  "frame":[240,0],"sp":"scratch+0x400","scratch":2048}

The registry call for 0x92 runs 1221 instructions and the draw 34465, with
12 traced hits at the E-M1 batch begin 0x60ce71e9 and 12 at its end 0x60ce7201.
The container draw (vtable slot 1, 0x612e8fb0, frame 0xf0/0) runs too.

C3D wheel post (combined build, camera-only): the post stub
(patch_color_profile_common.write_shared, 0x612e7000) is called from the
editor's slot-0 filter on the executor-edge init event (0xf805 translated to
0x900c, CP_WHEEL_SITE=init, the default), i.e. in the GUI/executor context,
never inside the OSD draw.  Posting from the OSD flush shim (CP_WHEEL_SITE=osd)
is kept only as an isolation switch: the camera froze on INFO with it even
with a state-1 payload (0x173d), and the lab shows a timeout-0 send still
writes the CPU 1 doorbell, so the send/handoff itself is the blocker.  The
class-0x58 factory stub clears LAST_REQ on entry, so each editor screen entry
posts cmd 1 at most once, never once per flush.  The 16-byte state-4 payload
{4,...,240,240} is a static constant at 0x612e7200 (CPU 1 reads it after the
posting function returned), and the post is skipped only when the wheel handle
0x625a5bfc is already up (a second init would reset/leak it).  The handle is
created by that very init, so it is not required for the first post.  The lab
cannot service the C3D doorbell (S-CPU2 serves only its allow-listed post), so
the lab regression build (CP_WHEEL_LAB_GUARD=1) keeps the old handle-required
guard and never posts; the camera build (default) posts the first time.

C3D GUI sequence (CP_BGSEQ, default off): instead of the c3d_exe state-setter
post that keeps wedging the camera, drive the kind protocol of the 0x9c bridge
task 0x43 (the E139 form of the documented BackGroundCtrl -> c3d path):
CP_BGSEQ=handshake posts start (cmd 0, kind 3 = c3d_exe state 4, the Color
Profile wheel) and end (cmd 2); CP_BGSEQ=full also posts the 2-byte wheel
update (cmd 1).  c3d_main 0x60c7f1f2 on E139 takes only cmds 1/2/3 (cmd 1/2
are RETF no-ops; cmd 3 relays a 16-byte message to 0x9c) and has no
START/UPDATE/END and no cmd 46, so the bridge protocol is the actual path the
GUI's background control uses on this body.  The stub (0x612e4e40 data, code
at 0x612e4e80) runs from the wrapper draw prologue in the GUI task, one step
per call, gated on an active editor session and C3D idle (state 0x625a5bf8 = 0,
layer 0x625a5bfc = 0), and sends with timeout 0 so a full ring fails instead
of blocking.  Not camera-tested.

C3D CPU-0 bridge start (CP_START_BRIDGE, default 1): the CPU-0 bridge tasks
0x43 and 0x46 are created at boot but end dormant, so the 0x9c mailbox has no
receiver and c3d_main's forward blocks.  The boot site 0x60c927e2 (CALL
act_tsk(*(0x60041248)) in task 0x58) is replaced by a 5-byte jump to a stub at
0x612e4c28 that calls act_tsk for 0x43 and 0x46, then replays the original
call and returns to 0x60c927e9.  CP_START_BRIDGE=0 leaves the site stock.

The OSD-flush hook is inside the per-glyph OSD draw, so the text shim saves
the vinfo record the screen itself draws to (a0) and draws there: the labels
composite on the PM picker, not only on the shooting screen.

Bar editor overlay (combined build): the default is bars only
(LEAN_BARS).  BARS_CODE (0x612e7df0) draws 12 full-width, channel-coloured
vertical bars directly with gpiDrawOsdRectangle - 2 px track plus 44 px fill -
and DIGIT_CODE (0x612ea400) draws the signed value under each bar as a
7-segment digit.  The attach stub uploads 12 dim + 12 bright channel colours
to layer-1 entries 0x60..0x77 once per editor entry; inactive channels use
opacity 2/31 (about 93.5% transparent) and the selected channel opacity 31/31.
The overlay is drawn only during the stock OSD flush of layer 1 (the shim
checks the destination vinfo saved from a1 at OSD hook 0x60cfaf21), so it stays
in that layer's open draw batch and runs once per flush.  The old optional
wheel overlay (WHEEL_ART_UI, CP_WHEEL_UI=1) is off by default.

INFO from the SCP Picture Mode picker: the key-dispatch stub leaves INFO
(0x9014) stock; the stock SCP INFO handler reaches patch_profile_entry's entry
stub (0x612e6300), which builds and installs the editor request for Picture
Mode 0x36..0x38.  The first editing key then performs the SS takeover (model ->
{2,2}, focus -> request) and repaints.  An earlier experiment that built the
request and replayed a synthetic dial from the key stub itself rebooted the
camera on INFO and was removed.

12-sector bar overlay as ops (CP_BARS=ops, the default): the bars are not
drawn by their own routine any more.  A builder (OPSB) walks the live row
model at flush time and writes the bar and digit records into a RAM ops
buffer (OPS_BUF, an unassigned window of blob B's tail next to the state
words), and the ops loop (RAMRUN) that runs right after the label loop draws
them.  Every record is a GLYPH op (word < 0x8000, the label path): a top track
tick, the baseline, a selection underline, one 14-px solid block per value
unit and the signed digit, all from the 5x7 font storage, plus a compact
channel/value indicator ("07 -3") as the fallback UI.  No rectangle ops.
The final default build is the lean direct bar UI (LEAN_BARS=1), with the
palette uploaded in the attach stub (CP_PAL_SITE default attach) and a
post-replay redraw (CP_REDRAW default 1); the ops description here is kept for
A/B (CP_BARS=ops).  The records are
drawn on the LIVE vinfo record the screen passes to the OSD hook, in the same
plane/buffer and the same OSD batch as the labels.  Nothing in the firmware
image is written at flush time - the only new writes are into the RAM ops
buffer (lab write watch).  CP_BARS=direct keeps the old BARFN routine for A/B
(the shared glyph block and the sector colours still come from this tool).
The 12-entry sector palette upload (CP_PAL_SITE=attach, the lean default) gives
every channel its own fill entry: dim 0x60..0x6b for the inactive bars, bright
0x6c..0x77 for the selected one, in the firmware sector order (yellow, orange,
orange-red, red, magenta, violet, blue, blue-cyan, cyan, green-cyan, green,
yellow-green).  The selected channel is marked by a 2-px outline, not a filled
box, so it cannot read as a full bar.  CP_PAL_SITE=none falls back to the
single scanned TEXT_COLOUR entry (CP_BAR_COLOURS=text).  The
entries only display on the layer they were uploaded for, and the live layer
varies.

The sector colours are uploaded with GPISetPalette (0x60cfaf38): d0 = first
entry, d1 = count, a0 = an object whose +0x48 points at a u16 layer index,
a1 = the ARGB array.  That is exactly the transaction the E139 GUI device
method (+0x84 of the 0xa8-stride object at 0x6233ed80) exposes; the function
reads no other object field (D, Ghidra FUN_60cfaf38).  The entry limit per
layer is {256,256,64} for layers 0/1/2 (D/I, docs 4ca): on layer 2 entries
0x00..0x3f only, so 0x60..0x6b cannot be set there (lab-measured: a call at
0x60 writes nothing, a call at 0x3c writes entries 0x3c..0x3f).  The bars
therefore use layer-2 entries 0x30..0x3b.  The upload runs in the wrapper
child-method stub (GUI draw context, before the builder replay), not in the
OSD shim: called from inside the open OSD draw batch GPISetPalette faults
(CW Err UpdSync not match, trap at 0x60cfb2a7).  Writing the GUI array
directly still does not reach the VSC palette; the GPISetPalette transaction
does.

Overlay lifetime / in-session redraw: the OSD hook is only reached by the
stock OSD text commit, which happens on the screen transition, so after the
editor screen settles no flush runs by itself.  The key-dispatch stub (which
runs in the GUI task, the same task and stack as the OSD draw) therefore
redraws on every consumed key: it re-checks the session and request identity,
opens an OSD batch (drawOsdStart 0x60844c49), runs the ops builder and the
ops loop (OPSB + RAMRUN; the direct build calls BARFN), closes the batch
(drawOsdEnd 0x60844cbe), points the OSD buffer index 0x61e8c2a4 at the
buffer it drew into, sets the pending flag 0x61e8c2a5 and runs the stock
update driver 0x60cfae82.  The OSD is double-buffered: the driver shows the
indexed buffer and then toggles the index, so without the index update the
drawn frame stayed in the back buffer and the visible frame reverted.  The
bars, the active-row highlight and the numbers
left of the bars follow the dial/DOWN immediately (lab: 29376 OSD bytes changed
on one detent).  The 12-line row column at the screen edge is still drawn only
by the text shim's ops loop (flush-time), so its marker/digits stay one flush
behind; the bar overlay is not.
The state words (LAST_REQ/DRAW_LEFT/SESSION/VINFO/ATTACHED) live in the free
tail between the trap pool and the PM ring roster at 0x612f0c00.  The wrapper
draw walks its child-method array; the fourth child is a stub that re-runs the
builder, so the GUI draw path invokes the lifted widget draw (0x612e8b15), not
only its construction.

Request staging for the first draw: the pending dispatcher calls the wrapper
draw before it installs the new request at 0x61ea04d8, so a prologue hook in
the wrapper draw stages it.  CP_OLDREQ selects the mechanism:
CP_OLDREQ=shadow (default) keeps it in the DRAW_REQ shadow word (OLD_REQ,
0x612f0c14) that the text shim and the bar routine prefer while it is set - the
install slot is never written; CP_OLDREQ=legacy swaps it into 0x61ea04d8 for
the duration of the draw (the pre-0x1765 behaviour, kept for A/B; the temporary
global write is a camera-reboot suspect); CP_OLDREQ=0 disables the staging.
CP_REDRAW=0 removes the post-replay redraw (lab A/B); the default 1 arms it.

Key dispatch (combined build): 0x60ce5a30 CALL 0x60cf9ba1 picks the key target
from the SS state; on camera (SS_REC ID_ST 2) the SS handler forwards to
[0x61ea054c] (the focused sub-dialog), not to our request at 0x61ea04d8, so the
stock screen keeps the keys.  The CALL is replaced by a CALL to a stub at
0x612e6380 with the same [d2,d3,a2,a3],0x30 frame.  When SESSION is set and
0x61ea04d8[0]+0x64 == 0x13b2, the editing keys (0x9004..0x900c presses,
0x9031/32 dials) go to 0x61ea04d8[0]'s vtable[0] (the editor filter) and the
stub returns with the stock frame; MENU 0x900e, INFO 0x9014, releases and
everything else replay 0x60cf9ba1 unchanged (variant A1).

Not camera-tested.
"""
import hashlib
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mn103"))
import olyfw  # noqa: E402
import modcore  # noqa: E402
import mn103  # noqa: E402

BASE = 0x60021020
DONOR_B0 = 0x60021020
DONOR_B1 = 0x61481020
DEST = 0x612E8000
# The local OlyApi stub area (standalone builds only; the combined build uses
# the shared union at 0x612e5000) sits below DEST: the lifted host now fills
# 0x612e8000.. so there is no room above it for the stubs and the hook table.
OAPI_BASE = 0x612E7400
HOOK_TABLE = 0x612E7800
LIMIT = 0x612F1000

# PEN-F 3.1 code, (source, length).  The first three are the documented host
# regions (docs/PENF_EDITOR_PORT.md 4w2); the rest are the helpers they call.
CODE_REGIONS = (
    (0x60C84664, 0xA7F),   # class 0x58 wrapper (factory/ctor/vtable draw+event) + 4 child methods
    (0x60C9223C, 0x4FF),   # class 0x13 widget container (factory/ctor/methods/draw)
    (0x60CB76EF, 0xCF6),   # container class (factory/ctor/draw + vtable[0] draw, ends 0x60cb83e5)
    (0x60CB6233, 0x18),    # memcpy helper used by the widget draw (a0+0x34 -> a1, 0x80)
    (0x60CC1804, 0x39),    # part base ctor (PEN-F object layout)
    (0x60CC183D, 0x3F),    # part base begin/end method
    # descriptor lookup the class-0x58 children call with a [a2,a3],8 frame.
    # PEN-F's copy returns with RETF [a2,a3],8; the E-M1 twin 0x60e08efa
    # returns [f0,24]/[b0,20], which pops the wrong frame (the 0x8008 fault).
    (0x60C89710, 0x1A),
    # The 22 part callbacks 0x61619f58 points at (pruned by a live PEN-F exec
    # trace: every entry ran on each widget draw) and the part drawing code
    # they call.
    (0x60C9273B, 0x846),   # 22 part callbacks (row renderers)
)
# Part drawing helpers the callbacks call.  The span is contiguous so every
# intra-part BRA/conditional displacement stays valid; only entries the seed
# decoder reaches are relocated, and an address outside the span becomes a
# trap, so lifting the unexecuted siblings in between is inert.
PART_RANGES = (
    (0x60CC187F, 0x006),
    (0x60CC20B2, 0x3A25),
)
CODE_REGIONS += PART_RANGES
# The PEN-F screen request builder (docs/PENF_EDITOR_PORT.md 4al): the screen's
# part manager calls 0x60cd0225(class id, arg, object), which allocates a
# 0xb4-byte part wrapper 0x60ccfd3c; that wrapper asks class 0 for the screen
# container (0x60cb7925), whose ctor asks class 0x13 for the widget
# (0x60c9223c).  The class-0 entry is redirected to the lifted container in the
# copy below (0x91).  Pruned by a live PEN-F exec trace of the creative-dial
# switch that opens the Color Profile screen: only the executed closure is
# seeded; the decode machinery lifts the reachable instructions and traps the
# rest.  0x60cd1364 = the table[0] init the wrapper calls.
BUILDER_RANGES = (
    (0x60CCFD3C, 0x1B9),   # part wrapper: create child part through the registry
    (0x60CD0225, 0x01E),   # alloc wrapper called by the screen part manager
    (0x60CD1367, 0x6F9),   # part init the wrapper calls (branches on to 0x60cd1a51)
)
CODE_REGIONS += BUILDER_RANGES
# PEN-F ROM data referenced by the lifted code (all in the main block image).
DATA_REGIONS = (
    (0x60F49C00, 0x400),   # row-class vtables, descriptor tables, strings, class 0x58 vtable
    (0x60F5C950, 0x50),    # class 0x13 vtable
    (0x60F70ED8, 0x58),    # container descriptor table
    (0x60F73F04, 0x50),    # container vtable
    (0x60F75E44, 0x0C),    # part base vtable (slots 0..2)
    # Part-kind dispatch table the part draw probes: 8-byte {id, handler}
    # entries terminated by id 0, walked from 0x60f75cc4 to the bound
    # 0x60f75d44 (the CMP immediate in the loop).  The E-M1 table at the same
    # address has no zero slot and no matching id, so the probe wrapped
    # forever at 0x612eef9b.  Lifted whole so the bound address stays the
    # table's end.
    (0x60F75CC4, 0x80),
)
# PEN-F RAM / runtime-initialised globals mapped to zeroed scratch.
SCRATCH_RANGES = (
    (0x61A91450, 0x2F5),   # class 0x13 batch canvases
    (0x61619F58, 0xB0),    # 22 row callbacks (init below)
    (0x61619DF0, 0xD0),    # value tables / state words
    (0x6161ACFC, 0x3C),    # row defaults / flags
    (0x6161BA84, 0x04),    # container dirty flag
    (0x6161B630, 0x20),    # part-class dispatch table the builder wrapper reads
    # Container draw callback table: 115 {u32 empty marker, u32 handler}
    # pairs, walked as a whole and dispatched.  PEN-F's boot values are
    # 0xffffffff + a handler; the E-M1 bytes at that address are unrelated
    # and indexed a MOV off the end (fault 2 at 0x612e96a9).  Every pair is
    # seeded with the marker and a safe RETF (the PEN-F handlers are outside
    # the lifted container).
    (0x6161AE60, 0x398),
)
FAKE_PARENT_LEN = 0x100

# The Color Profile editor's own labels, captured live from PEN-F E122 3.1 in
# OM-Emu (TFT frames 720x480, text bounding boxes segmented from the rendered
# pixels; the OSD context x/y for these runs are 369/25, 496/20 and 429 for the
# COLOR header, consistent with the frame).  The picker frame shows "Color
# Profile 1" and the COLOR 1/2/3 header; the dial path
# (switch:creative_dial=2 then =1, SS_REC/ID_ST_SETVAL) is the 13-row
# parameter editor and shows "COLOR", "Color" and "Vivid +-0".  The E-M1
# gpiDrawCharactor path cannot rasterise these (its glyph record comes from the
# unlifted PEN-F font renderer, docs/PENF_EDITOR_PORT.md 4ap2), so the shim
# draws them with the 5x7 font below through gpiDrawOsdRectangle.
#
# The 13 editor rows are MODE_COLOR_CREATOR_2_VIVID_SET1_1..12 plus SET2_1
# (setting:0x3a3..0x3af on E122); the PEN-F UI does not expose per-row label
# strings in the lab (the wheel needs live view, docs/PENF_EDITOR_PORT.md 4j),
# so only the labels the PEN-F actually renders are drawn.
LABEL_ITEMS = (
    # COLOR 1/2/3 header, bottom of the Color Profile picker.
    (264, 429, "COLOR 1"), (337, 429, "COLOR 2"), (404, 429, "COLOR 3"),
)
# 12 true sector colours, ARGB (GPISetPalette takes 0xAARRGGBB; the engine
# stores alpha >> 3).  Fully saturated hues, 30 degrees apart, in the firmware's
# sector order, so every bar is a distinct plausible sector colour.  Two sets:
# the active row's bar is drawn with the bright set (full opacity), every other
# bar with the dim set (opacity 3/31) so the live image shows through.
SECTOR_RGB = (
    (255, 255, 0), (255, 128, 0), (255, 64, 0), (255, 0, 0),
    (255, 0, 255), (128, 0, 255), (0, 0, 255), (0, 128, 255),
    (0, 255, 255), (0, 255, 128), (0, 255, 0), (128, 255, 0))
# GPISetPalette takes an 8-bit alpha (0..255) and stores alpha >> 3.
# 0xFF -> opacity 31 (fully opaque), 0x60 -> opacity 12 (visible dim track).
BRIGHT_ALPHA = 0xFF
DIM_ALPHA = int(os.environ.get("CP_BAR_DIM", "16"))
SECTOR_ARGB = tuple((BRIGHT_ALPHA << 24) | (r << 16) | (g << 8) | b
                    for r, g, b in SECTOR_RGB)
DIM_ARGB = tuple((DIM_ALPHA << 24) | (r << 16) | (g << 8) | b
                 for r, g, b in SECTOR_RGB)
# Layer-1 entries the sectors are uploaded into.  The bars draw on the live
# vinfo (the same layer the labels use), so they take that layer's palette:
# layer 1's GUI array is 0x621f019c and its settable range is the full 128
# entries (the E-M5 III doc's table: layer 0: 32, layer 1: 256 stored (all
# 128), layer 2: 64), so 0x60.. is free of the screen's own entries.  Two
# 12-entry sets: dim 0x60..0x6b and bright 0x6c..0x77, uploaded with one call
# (start 0x60, count 24), the ARGB array holding dim then bright.
DIM_BASE = 0x60
SECTOR_BASE = 0x6C
PAL_FIRST = DIM_BASE
PAL_COUNT = 24
DIM_ENTRIES = tuple(DIM_BASE + i for i in range(12))
SECTOR_ENTRIES = tuple(SECTOR_BASE + i for i in range(12))
# A plain 5x7 font, as row strings (1 = set pixel, 5 columns x 7 rows):
# A-Z a-z 0-9 and the punctuation the editor labels use.
FONT5X7 = {
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "01010", "00100", "00100", "00100", "01010", "10001"),
    "Y": ("10001", "01010", "00100", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "a": ("00000", "00000", "01110", "00001", "01111", "10001", "01111"),
    "b": ("10000", "10000", "10110", "11001", "10001", "10001", "11110"),
    "c": ("00000", "00000", "01110", "10000", "10000", "10001", "01110"),
    "d": ("00001", "00001", "01101", "10011", "10001", "10001", "01111"),
    "e": ("00000", "00000", "01110", "10001", "11111", "10000", "01110"),
    "f": ("00110", "01001", "01000", "11110", "01000", "01000", "01000"),
    "g": ("00000", "01111", "10001", "10001", "01111", "00001", "01110"),
    "h": ("10000", "10000", "10110", "11001", "10001", "10001", "10001"),
    "i": ("00100", "00000", "01100", "00100", "00100", "00100", "01110"),
    "j": ("00010", "00000", "00110", "00010", "00010", "10010", "01100"),
    "k": ("10000", "10000", "10010", "10100", "11000", "10100", "10010"),
    "l": ("01100", "00100", "00100", "00100", "00100", "00100", "01110"),
    "m": ("00000", "00000", "11010", "10101", "10101", "10001", "10001"),
    "n": ("00000", "00000", "10110", "11001", "10001", "10001", "10001"),
    "o": ("00000", "00000", "01110", "10001", "10001", "10001", "01110"),
    "p": ("00000", "00000", "11110", "10001", "11110", "10000", "10000"),
    "q": ("00000", "00000", "01101", "10011", "01111", "00001", "00001"),
    "r": ("00000", "00000", "10110", "11001", "10000", "10000", "10000"),
    "s": ("00000", "00000", "01111", "10000", "01110", "00001", "11110"),
    "t": ("01000", "01000", "11110", "01000", "01000", "01001", "00110"),
    "u": ("00000", "00000", "10001", "10001", "10001", "10011", "01101"),
    "v": ("00000", "00000", "10001", "10001", "10001", "01010", "00100"),
    "w": ("00000", "00000", "10001", "10001", "10101", "10101", "01010"),
    "x": ("00000", "00000", "10001", "01010", "00100", "01010", "10001"),
    "y": ("00000", "00000", "10001", "10001", "01111", "00001", "01110"),
    "z": ("00000", "00000", "11111", "00010", "00100", "01000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    "±": ("00100", "00100", "11111", "00100", "00100", "00000", "11111"),
    ">": ("10000", "01000", "00100", "00010", "00100", "01000", "10000"),
}
# E-M1 OSD flush hook (same site as tools/patch_osd_editor.py): inside the
# drawOsdStart/drawOsdEnd bracket.  The stub re-issues the displaced block-copy
# call, then draws the text runs when the Color Profile request is installed.
OSD_HOOK = 0x60CFAF21
OSD_STOCK = bytes.fromhex("cd7f05f06c")
OSD_BACK = 0x60CFAF26
OSD_COPY = 0x60CFB4A0
OSD_RECT = 0x60CFB2A3
OSD_BITMAP = 0x60CFB60C
OSD_SETPAL = 0x60CFAF38
# Wheel artwork (tools/patch_wheel_art.py): patch_color_profile_full appends
# the ring and disc pictures to block 1's icon blob and sets these three
# addresses to the loaded runtime addresses inside the icon RAM slot
# (0xa303d000+).  The streams already carry the shared palette indices
# 0x5b..0x79 directly, so no index LUT is needed and the stock layer-1 palette
# entries 0x00..0x5a and 0x7a..0x7f stay untouched.
WHEEL_RING_ADDR = 0xA303D000
WHEEL_DISC_ADDR = 0xA303D000
WHEEL_PALETTE_ADDR = 0xA303D000
# The wheel is drawn on the same layer-1 vinfo group and with the same layer
# argument as the glyph ops (the only draw path camera-proven visible), so no
# stock layer-0 content is touched.  Layer 1's stock palette uses entries
# 0x00..0x5a and 0x7a..0x7f on the editor screen; entries 0x5b..0x79 (31) are
# free and hold the wheel's shared palette.  Entry 0 remains transparent and
# the selection marker uses the scanned white TEXT_COLOUR entry.
WHEEL_VINFO_GROUP = 0x621F011C   # GUI layer 1 (format 2), same as the glyph ops
WHEEL_PAL_LAYER = 1
WHEEL_LAYER_ARG = 2
WHEEL_ART_PAL_BASE = 0x5B
WHEEL_ART_PAL_COUNT = 31
WHEEL_ART_PAL_UPLOAD_BASE = 0x5B
WHEEL_ART_PAL_UPLOAD_COUNT = 31
WHEEL_PAL_DONE = 0x612F0C38       # palette uploaded for this editor session
DEST_VINFO = 0x612F0C3C       # live vinfo the stock OSD flush is drawing into
CLEAR_FLAG = 0x612F0C44       # MENU pressed: clear the overlay on the next live-view flush
INFO_ARM = 0x612F0C40       # editor request installed by SCP INFO; post-event hook opens it
DRAW_ARM = 0x612F0C48       # post-INFO draw deferred to the end of the GUI event
OUR_REQ = 0x612F0C4C        # our saved editor request pointer (survives REQ_SLOT clears)
AUTO_OPEN = 0x612F0C18     # SCP Slot-20 OK: open the editor after the stock state update
WHEEL_ART_X = 440          # 240x240 in the PEN-F 256x256 surface at (432,112)
WHEEL_ART_Y = 120
# Free hole of the lifted host code, after the ops builder (0x612e9d20, 641 B)
# and before the takeover routines (0x612ea300): marker table + draw routine.
WHEEL_POS_TABLE = 0x612E9FA4
WHEEL_CODE = 0x612E9FE0
WHEEL_CODE_END = 0x612EA090
# Lean bar UI code layout in the host free hole (0x612e9d20..0x612ea500):
#   key dispatch -> lean bars -> exit buffer clear -> palette upload -> post-INFO.
BARS_CODE = 0x612E9F00
BARS_CODE_END = 0x612EA0C0
CLEAR_CODE = 0x612EA0C0
CLEAR_CODE_END = 0x612EA108
PAL_CODE = 0x612EA180
PAL_CODE_END = 0x612EA200
REDRAW_CODE = 0x612EA300     # free when TAKEOVER_ON is False (old TAKE/REST area)
REDRAW_CODE_END = 0x612EA500
BG_CLEAR_CODE = 0x612E4E80    # full-screen transparent clear before the bars
EVENT_CODE = 0x612EA108
EVENT_CODE_END = 0x612EA130
RESOLVE_CODE = 0x612EA130
RESOLVE_CODE_END = 0x612EA180
POST_STUB = 0x612EA200
POST_STUB_END = 0x612EA300
# 7-segment value digits for the bars (code + segment table), drawn directly
# with rectangles so no glyph-run expansion is needed.
DIGIT_CODE = 0x612EA400
DIGIT_CODE_END = 0x612EA500
DIGIT_TABLE = 0x612E7F00      # free text-page window (key dispatch moved to 0x612e9d20)
# Layer 1 (OSD3), buffer 0.  The shim first drew on layer 2 (OSD1,
# 0x621f009c), but that plane is not composited in the PM picker/editor screen:
# its buffer received the labels while the TFT frame stayed unchanged (X).
# Layer 1 is composited, so the labels show (docs/OSD_12CH_EDITOR.md 3.1).
OSD_VINFO = 0x621F011C
REQ_SLOT = 0x61EA04D8      # the installed GUI request (patch_profile_entry)
# Key dispatch into the lifted editor (combined build).  The E-M1 GUI loop
# decides the key target at 0x60ce5a30 CALL 0x60cf9ba1: 0x60cf9ba1 resolves the
# SS descriptor and calls the screen handler, which on camera (SS_REC ID_ST 2)
# is 0x60e9dbc9 -> [0x61ea054c] (the focused sub-dialog), not our request.
# The 7-byte stock CALL is replaced by a 7-byte CALL to a stub with the same
# return frame [d2,d3,a2,a3],0x30, so the stub is entered exactly like the stock
# callee (return address 0x60ce5a37 at SP, saved regs at SP-16, SP-0x30).  The
# stub replays the stock prologue stores, and when the lifted Color Profile
# request is installed (SESSION state word, REQ_SLOT non-zero, REQ_SLOT[0]+0x64
# == 0x13b2) forwards the editing keys (0x9004..0x900c presses - UP, DOWN,
# LEFT, RIGHT, OK - and 0x9031/32 dials) to REQ_SLOT[0]'s vtable[0] and returns
# with the exact stock frame (the forwarded d1 is the hook's a1: the stock SS
# handler passes a1 as d1, and the dial detent count arrives there, e.g.
# a1 = -1 for one main-dial detent).  Variant A1: MENU 0x900e, INFO 0x9014
# (measured in the editor: press 0x9014), 0x9010..0x9017 other presses,
# releases (odd codes), 0x9624/0xf000 and every other screen stay stock; those
# jump to 0x60cf9ba1.  Reusing REQ_SLOT needs no new state word: patch_profile_entry
# installs the request there and the text shim already trusts it with the same
# identity check (the slot is cleared on close, and the +0x64 test rejects a
# request another screen installed meanwhile).
KEY_HOOK = 0x60CE5A30
KEY_HOOK_STOCK = bytes.fromhex("dd71410100f030")
KEY_REPLAY = 0x60CF9BA1
# Key-dispatch stub (combined build).  It lives in the free hole after the wheel
# routine (0x612e9fe0..) and the picker-open routine (0x612ea090..), before the
# takeover routines (0x612ea300) and the relocated group-0x12 records
# (0x612ea500); the build's 0xff check makes an overlap a loud failure.
KEY_DISPATCH = 0x612E9D20
KEY_DISPATCH_END = 0x612E9F00
CHAR_OPS = 0x612E7C50    # after the host registry copy (0x612e7800+0x450)
RECT_OPS = 0x612E5F28    # gap between the callback scratch (ends 0x612e5f28) and the facade
RECT_OPS_END = 0x612E6000
# Glyph storage after the first 0x20 bytes of the trampoline area: 0x612e7620 is
# 0xff in the stock image and no stage writes it (the trampolines use only
# 0x612e7600..0x612e7620, and the OlyApi stubs of the standalone build end
# 0x612e75a1).  Glyph offsets in the ops table are u16 relative to GLYPH_BASE;
# every glyph address (0x612e5f28.. and 0x612e76xx..) shares its high word.
GLYPH_BASE = 0x612E0000
GLYPH_AREA = 0x612E7620
GLYPH_AREA_LEN = 0x1E0
# Third glyph window: the free tail of the text page after the state words
# (LAST_REQ..LAST_REQ+12) and before the host code at 0x612e8000.
GLYPH_TAIL = 0x612E7FA0
GLYPH_TAIL_LEN = 0x60
# C3D CPU-0 bridge start (docs/PENF_EDITOR_PORT.md 4bw3): tasks 0x43 and 0x46
# are created at boot but end dormant, so the 0x9c mailbox (C3D) has no
# receiver and c3d_main's forward to it blocks forever.  The hook replaces the
# CALL act_tsk at 0x60c927e2 (the only loader of 0x60041248, in task 0x58)
# with a jump to a stub that also activates both bridge tasks, then replays the
# original act_tsk(*(0x60041248)) and jumps back to 0x60c927e9.
# BRIDGE_STUB sits in the free gap between the SCP idx-22 Gradation tone table
# (0x612e4c00..0x612e4c28) and the SCP title map (0x612e4d00): 0xd8 bytes,
# 0xff in the stock image and claimed by no stage.  The hook site is outside
# every lifted region (the class 0x13 lift ends at 0x60c9273b), so the lifted
# copy is unaffected.
BRIDGE_HOOK = 0x60C927E2
BRIDGE_HOOK_STOCK = bytes.fromhex("dd45df39ffe010")   # CALL 0x60030727, [d2,d3,a2],0x10
BRIDGE_CONT = 0x60C927E9
BRIDGE_STUB = 0x612E4C28
BRIDGE_STUB_END = 0x612E4D00
BRIDGE_TASKS = (0x43, 0x46)
# CP_START_BRIDGE=0 leaves the boot site stock (A/B switch).
START_BRIDGE = os.environ.get("CP_START_BRIDGE", "1") != "0"
# The unassigned gap between the shared build's C3D stubs (end 0x612e7210)
# and its OlyApi area (0x612e7400) holds the sector palette block and the bars
# routine.  PAL_AREA: 12 ARGB words at +0, the u16 layer index at +0x30, the
# object's +0x48 pointer to it.  BAR_ADDR: the 12-sector bar routine (it was
# in the OlyApi trap pool until the row/bar robustness code outgrew it).  The
# build checks both areas are 0xff.
PAL_AREA = 0x612E7210
# The 12-channel bar routine.  It sat at 0x612e7260 (the gap before the OlyApi
# area) until the vertical layout outgrew that 0x1a0-byte gap; 0x612e9d20 is
# inside a hole of the lifted host code (0x7e2 bytes 0xff in the final image,
# checked before writing).  It is reached with a 5-byte CALL, so any address in
# block 0 works.
BAR_ADDR = 0x612E9D20
# State words in the free tail between the trap pool and the PM ring roster
# (0x612f0c00..0x612f0c50 is 0xff in the stock image and no stage writes it).
# They sat at 0x612f0fb0 until the modes stage grew the ring roster past 43
# records (47*20 from 0x612f0c50 now ends at 0x612f0ffc).  The trap pool check
# below keeps pool end <= LAST_REQ, so a growing pool cannot run into them.
LAST_REQ = 0x612F0C00    # request pointer already replayed (retrigger window, writable image RAM)
DRAW_LEFT = 0x612F0C04   # overlay window re-armed on entry and on each consumed key
SESSION = 0x612F0C08    # set by the lifted factory, cleared when the request goes
# OSD vinfo record of the glyph being drawn (the hook's a0): the text shim draws
# where the screen itself draws instead of a fixed layer/buffer.
VINFO = 0x612F0C0C
ATTACHED = 0x612F0C10  # the wrapper draw already attached the container for this request
# Request that was current when the wrapper draw started: the prologue hook
# installs the dispatcher's request for the draw and the attach stub restores
# this one after drawing, so the GUI state outside the draw is untouched.
OLD_REQ = 0x612F0C14
# Text colour entry picked from the live layer-1 palette at draw time.  The
# palette set changes with the screen, so a fixed entry is not a fixed colour:
# entry 2 is opaque white in one stock set and green in another (the camera's
# green/white/black alternating labels).  The flush scans the live 32-entry
# array and stores the entry whose RGB is closest to white here; every text,
# row and digit rectangle uses it.  Initialised to 2 (the old fixed entry).
TEXT_COLOUR = 0x612F0C1C
# OSD layer of the vinfo BARFN draws into (derived from the live record); the
# value digits are drawn with it so they land on the same plane as their bars.
BAR_LAYER = 0x612F0C20
# SS input takeover (docs/PENF_EDITOR_PORT.md 4bu/4cd).  A stock direct-mode
# screen is the active input target while the SS state is SS_REC/ID_ST_SETVAL
# ({u8 ss, u8 st} = {2,2} at 0x6233adb0) and [0x61ea054c] holds its screen
# object: the SS_REC handler 0x60e9dbc9 loads that slot and calls 0x60e7080f on
# it.  Our entry installs its request at 0x61ea04d8 only, so on camera the
# stock screen keeps the keys.  On the first editing key the key stub saves the
# model word and the slot, points both at the editor, and from then on replays
# every event to the stock path (the editor receives it through 0x60e7080f
# like a stock screen).  MENU or a lost request/identity restores the saved
# values.  TAKE_ARM is set at each editor entry (registry flag stub) and
# cleared on restore, so a closed editor cannot re-take a menu.
SS_MODEL = 0x6233ADB0      # {u8 ss_id, u8 id_st, u8 screen count, ...}
SS_FOCUS = 0x61EA054C      # screen object the SS_REC handler dispatches to
SS_ID_REC = 2             # SS_REC
SS_ID_SETVAL = 2          # ID_ST_SETVAL (1-based in the SS descriptor matrix)
TAKE_MODEL = 0x612F0C24    # saved model word
TAKE_FOCUS = 0x612F0C28    # saved focus slot
TAKE_FLAG = 0x612F0C2C     # 1 while the takeover is active
TAKE_ARM = 0x612F0C30      # 1 from editor entry until MENU/close
WHEEL_SEL = 0x612F0C34     # selected channel (editor +0x7a) for the wheel marker
# TAKE/REST code sits in the 0xff hole of the lifted host code, above the bar
# routines (BAR_ADDR..) and below the entry stage's records at 0x612ea500.
TAKE_CODE = 0x612EA300
# CP_TAKEOVER=0 builds the pre-takeover key stub (direct forward) for A/B.
TAKEOVER_ON = os.environ.get("CP_TAKEOVER", "0") != "0"
# Ops window (CP_BARS=ops).  One flush builds its bar/digit records AND the
# static label records into a single heap block of 6-byte records
# {u16 x, u16 y, u16 word}, then one in-bracket loop draws the block.  The
# block is obtained at flush time and freed at the end of the same flush, so
# no dynamic state ever lives in the loaded program image (a fixed blob-B
# window was used before; image-hosted dynamic state is camera-fatal per the
# firmware notes).  The E-M1 heap wrappers are the GUI alloc/free pair.
# The inner allocator/free pair (the GUI wrappers 0x60af4466/0x60af447a are
# thin thunks around them that RET a second 4 bytes; calling the inner ones
# keeps the shim's SP accounting exact: each call consumes exactly its own
# 4-byte frame).  alloc: d0 = size -> a0; free: a0 = block; both RET [],4.
HEAP_ALLOC = 0x600237BD
HEAP_FREE = 0x600237EF
# Worst case: 12 bars x 7 records (track 2, fill 2, minus 2, digit 1) + 2 for
# the selected bar's border = 86 records, plus the static label records
# (<= 64) and the 6-byte terminator: 151 x 6 B = 0x38A, so 0x400 has room to
# spare (scheap max request is 16 KB).
OPS_BYTES = 0x400
# The layer-1 GUI palette array (the source GPISetPalette(layer 1) writes and
# the shim scans): entry k at +4k.  Base 0x621f0194 (not 0x621f019c: a
# GPISetPalette(layer 1, start 0x60) write lands at 0x621f0194+4*0x60).
PAL_L1 = 0x621F0194
PAL_L1_ENTRIES = 32
# 12-sector bar overlay: the bars are drawn on GUI layer 2 and use the
# GPISetPalette-uploaded entries SECTOR_ENTRIES.  Entry 2 is the white the
# labels use (selected bar) and entry 6 the dark track.
PAL_WHITE = 2               # the screen's own opaque white index
PAL_TRACK = 6               # dark grey track behind each bar
# Bar grid: two columns of six, 120x20 bars, 44 px apart, clear of the row
# column (x <= 70) and the bottom COLOR 1/2/3 strip (y 429).
BAR_X = (0x78, 0x168)     # 120, 360
BAR_Y = 0x78             # 120
BAR_DY = 0x2C            # 44
BAR_W = 0x78             # 120
BAR_H = 0x14             # 20
BAR_FILL_MAX = 0x74      # 116 = BAR_W - 4
# C3D wheel post switch: CP_WHEEL_POST=0 builds the same image without the
# wheel post wired into the text shim (the shared stage still writes the
# guarded stub, it is just never called).  The default is now OFF: every camera
# post variant (0x173d, 0x1741, 0x1742, 0x1743) froze on INFO, and the lab shows
# why (docs 4bu): cmd 1 takes an OSD layer and then blocks on the 0x1002 send
# with timeout -1, so cmd 2 can never be processed and the layer stays held.
# CP_WHEEL_POST=1 rebuilds the experimental wheel.
WHEEL_POST = os.environ.get("CP_WHEEL_POST", "0") != "0"
# Optional OSD wheel artwork.  Off by default: the camera build uses the bar
# system only.  CP_WHEEL_UI=1 re-enables the PEN-F ring + disc overlay (its
# artwork must then be added by patch_wheel_art.py + full embedding).
WHEEL_ART_UI = os.environ.get("CP_WHEEL_UI", "0") == "1"
# Lean direct bar drawing (12 track/fill rectangles, no heap ops expansion) is
# the default; CP_LEAN_BARS=0 restores the glyph-ops bars for A/B.
LEAN_BARS = os.environ.get("CP_LEAN_BARS", "1") != "0"
# Post-INFO forced open (TAKE + zero-detent dial after the stock SCP INFO event).
# Off by default: the camera rebooted on INFO with this path; the stock entry
# installs the request and the first editing key opens the editor.
POSTOPEN = os.environ.get("CP_POSTOPEN", "1") == "1"
# CP_WHEEL_OVERLAY_GATE=1 suppresses the text overlay while the C3D layer
# handle 0x625a5bfc is non-zero (coexistence experiment: if the OSD task is the
# one waiting for the wheel's layer, not drawing on it may avoid the freeze).
# It does not consume DRAW_LEFT, so the overlay resumes after cmd 2 clears the
# handle.  Off by default; the handle is read as a pointer, not dereferenced.
OVERLAY_GATE = os.environ.get("CP_WHEEL_OVERLAY_GATE", "0") == "1"
# Where the wheel post runs: "init" (the editor's slot-0 filter on the
# translated 0x900c executor event, the default) or "osd" (the text shim,
# inside the OSD draw - camera-proven to freeze on INFO even with a state-1
# payload, 0x173d).  CP_INIT_TRANSLATE=0 drops 0xf805 as before.
WHEEL_SITE = os.environ.get("CP_WHEEL_SITE", "init")
# Where the sector palette is uploaded: "attach" in the wrapper child-method
# stub that runs in the GUI draw context just before the builder replay;
# "osd" inside the OSD flush shim (faults); "none" (default) for no upload -
# the bars use the live palette entry instead.  The OSD shim runs inside the
# open drawOsdStart/End batch; GPISetPalette talks to OSDControl and faults
# there (lab: CW Err UpdSync not match, trap at 0x60cfb2a7).
#   auto (default)  attach for the ops build (the 12 sector colours are what
#                   makes the bars distinguishable), none for the direct build
#                   (keeps that build byte-identical to the pre-ops tool)
PAL_SITE = os.environ.get("CP_PAL_SITE", "none")
# CP_KEY_DISPATCH=0 builds the same image without the key-dispatch hook (lab
# A/B only: the hook is what camera key routing needs, and the default is on).
KEY_DISPATCH_ON = os.environ.get("CP_KEY_DISPATCH", "1") != "0"
INIT_TRANSLATE = os.environ.get("CP_INIT_TRANSLATE", "1") != "0"
# CP_BGSEQ drives C3D from the GUI through the 0x9c bridge task (the E139
# form of the documented BackGroundCtrl -> c3d path; c3d_main on E139 only
# relays cmd 3 to the bridge and has no START/UPDATE/END or cmd 46):
#   handshake  start kind (bridge cmd 0) then end (cmd 2), no wheel data
#   full       start, wheel update (cmd 1), end
#   off        (default) no stub; the build is byte-identical to the
#              pre-stub tool.  Every C3D post so far froze the camera
#              (docs/PENF_EDITOR_PORT.md 4bt), so the experiment stays off
#              unless asked for.
# The stub runs from the wrapper draw prologue in the GUI task, one step
# per call, and only while an editor session is up and C3D is idle.  Sends
# use timeout 0, so a full ring fails instead of blocking.  Not
# camera-tested: the bridge itself still sends to c3d_exe with timeout -1.
BGSEQ = os.environ.get("CP_BGSEQ", "off")
BGSEQ_ON = BGSEQ not in ("0", "off", "")
BGSEQ_FULL = BGSEQ == "full"
if BGSEQ not in ("full", "handshake", "0", "off", ""):
    raise SystemExit("CP_BGSEQ must be full, handshake or off")
# The stub's fixed window: the all-0xff run after the slot-22 title stub
# (0x612e4e36) and before the OlyApi union (0x612e5000).  The build checks
# every byte and re-checks it after all stages.
BGSEQ_ADDR = 0x612E4E40
BGSEQ_END = 0x612E5000
# CP_REDRAW selects what the key stub does after the editor filter consumed a
# key (lab A/B isolation):
#   1        draw directly from the key stub (drawOsdStart -> BARFN ->
#            drawOsdEnd -> pending/index -> update driver); the docs call this
#            context improper, so it is an isolation mode, not a safe default
#   0        draw nothing; the overlay updates only when the stock OSD flush
#            next runs (on camera: re-entry)
#   request  do not draw; replay the same key to the stock screen handler so
#            the GUI repaints the screen and the shim draws inside that stock
#            flush.  The stock handler also acts on the key (it can move the
#            PM ring), so this is an experiment, not a keeper.
# Default 0: the camera froze with the in-session redraw path (buffer-index
# writes + update-driver calls from the key context), so the camera path only
# updates on the next stock OSD flush.  CP_REDRAW=1 keeps it for the lab.
REDRAW = os.environ.get("CP_REDRAW", "1")
REDRAW_ON = REDRAW != "0"
REDRAW_REQUEST = REDRAW == "request"
# CP_FWD_CAP bounds how many key events one editor session may forward into the
# lifted editor (and redraw for).  The camera reboots after scrolling a lot even
# with CP_REDRAW=0, so the accumulation is in the forwarded-key path or what it
# triggers (settings writes, GUI/property bookkeeping), not in the redraw alone;
# the lab model shows no growth (heap 1 alloc/1 free per event, SP constant,
# row cursor clamped), so the cap is the safe bound until a camera-visible
# counter exists.  The entry flag stub arms it per session; DRAW_LEFT (a
# diagnostic counter nothing reads any more) holds the remaining budget.
# 0 disables the bound (A/B only).
FWD_CAP = int(os.environ.get("CP_FWD_CAP", "256"))
# CP_FWD_COALESCE=0 forwards dial events even when the selected row is already
# at the end they would move toward (the stock handler still writes 0x1fd =
# 8000 and alloc/frees its event object on every such no-op).
FWD_COALESCE = os.environ.get("CP_FWD_COALESCE", "1") != "0"
# CP_VINFO=legacy restores the pre-4cl text-shim load: the immediate address of
# the VINFO state word instead of the vinfo record it holds.  The immediate made
# the glyph routine read the state word as a vinfo record and drop every text
# op (docs 4cl); it is kept only as an isolation switch.
VINFO_LEGACY = os.environ.get("CP_VINFO", "live") == "legacy"
# CP_TEXT=0 omits the OSD-flush text shim entirely: the hook at 0x60cfaf21 is
# left stock and no text/row ops or glyphs are written.  The bar routine stays
# (the in-session redraw also calls it); without the shim nothing captures the
# live vinfo, so VINFO falls back to the known layer-1 buffer-0 record when the
# redraw is on.  Isolation switch for the camera INFO freeze: with it off the
# flush draws nothing of ours.
TEXT_ON = os.environ.get("CP_TEXT", "1") != "0"
# Independent sub-switches for the text shim's draw families.  CP_TEXT=0 still
# removes the whole shim; with it on:
#   CP_TEXT_LABELS=1  static PEN-F label runs (COLOR 1/2/3, COLOR, Color, ...);
#                     default OFF - the owner's final layout is the bars only
#   CP_TEXT_BARS=0    the shim does not call BARFN (no 12-channel bars)
# The 12-row {marker, sign, digit} text column is removed: it was the L2
# freeze family (0x1783) and the owner's final layout keeps only the bars and
# their values.
TEXT_LABELS = os.environ.get("CP_TEXT_LABELS", "0") != "0"
TEXT_BARS = os.environ.get("CP_TEXT_BARS", "1") != "0"
# CP_TEXT_IND=1 draws the compact channel/value indicator ("04 -2": the
# selected channel 0..11 as two digits and the row's signed value) through the
# same glyph-op pipeline.  It is the fallback UI when the bars do not display
# and shares their ops buffer, so it needs CP_BARS=ops.
TEXT_IND = os.environ.get("CP_TEXT_IND", "0" if LEAN_BARS else "1") != "0"
# CP_BARS selects how the bars are drawn:
#   ops    (default) the bar/digit records are written into the heap ops buffer
#          at flush time and drawn by the ops loop - the same record format and
#          the same draw context the labels use; no direct
#          gpiDrawOsdRectangle call from the bar builder
#   direct the old BARFN routine draws every rectangle itself (camera builds
#          with it never showed the bars, docs 4bv2)
BARS_MODE = os.environ.get("CP_BARS", "ops")
BARS_OPS = BARS_MODE == "ops"
if TEXT_IND and not BARS_OPS:
    sys.exit("refusing to patch: CP_TEXT_IND=1 needs CP_BARS=ops")
# The sector palette upload is off by default: the glyph-op bars use the
# existing scanned TEXT_COLOUR entry and the camera froze once a palette
# transaction was in the path.  CP_PAL_SITE=attach keeps it for the lab.
PAL_SITE = ("attach" if BARS_OPS else "none") if PAL_SITE == "auto" else PAL_SITE
# CP_BAR_COLOURS selects the fill colour of the bar records: sector = the
# channel's own uploaded entry (dim for the others, bright for the selected
# one), text = the single scanned TEXT_COLOUR entry.
BAR_COLOURS = os.environ.get("CP_BAR_COLOURS", "sector" if BARS_OPS and PAL_SITE == "attach" else "text")
# CP_BARDIAG: minimal bar diagnostic for the camera-visibility question.
#   0  the normal 12-channel bars (unchanged default build)
#   1  BARFN draws ONE opaque 200x100 rectangle at (200,150) with the live
#      TEXT_COLOUR entry, skipping the 12-bar loop and the digit/value path
#   2  the same rectangle with palette entry 2 (the labels' entry) instead of
#      the scanned TEXT_COLOUR, separating colour from draw context
# Same vinfo, layer and gpiDrawOsdRectangle call as the bars.  If the single
# rectangle shows on camera the draw path works and the bar geometry/colour is
# the problem; if it does not, the bar draw context itself is invisible.
BARDIAG = int(os.environ.get("CP_BARDIAG", "0"))
# CP_REDRAW_INDEX=0 keeps the in-session REDRAW draw but omits its 16-bit
# index/pending store to 0x61e8c2a4, letting the engine's own flip decide which
# buffer is shown (isolation: the store is the buffer-index handling suspect).
REDRAW_INDEX = os.environ.get("CP_REDRAW_INDEX", "1") != "0"
# CP_OLDREQ selects the wrapper-prologue request staging (first-INFO draw):
#   shadow  (default) keep the dispatcher's request in the DRAW_REQ shadow word
#           (OLD_REQ); the text shim and the bar routine prefer it while it is
#           set.  The global install slot 0x61ea04d8 is never written by the
#           hook, so stock GUI code and the other tasks always see the request
#           the GUI actually installed.
#   legacy  the pre-0x1765 behaviour: save the installed request and swap the
#           dispatcher's into 0x61ea04d8 for the duration of the draw (the
#           temporary global write is a camera-reboot suspect).
#   0       no staging at all (the pre-4ck draw order).
# The mode is for lab A/B isolation; the drawn result is the same in the lab.
OLDREQ = os.environ.get("CP_OLDREQ", "shadow")
OLDREQ_ON = OLDREQ != "0"
OLDREQ_SHADOW = OLDREQ == "shadow"

# Dynamic pruning, 2026-12-21 (E122 live exec trace, OM-Emu; docs/PENF_EDITOR_PORT.md
# 4w2/4ak): the Color Profile screen opened (SCP tile OK) and the creative dial was
# switched 2 -> 1 with an exec trace armed around one widget draw.  The 12.6k
# executed pcs show:
#   - 0x60c922d2 (widget draw) runs, but exits after 41 instructions at the
#     OlyApi gate 0x60c92305/09; the container draw 0x60cb7721 never runs.
#   - the text/layout commit path is 0x60d1xxxx (0x60d1075c, 0x60d1129e,
#     0x60d1392d, 0x60d141b1 ...), which calls the PEN-F OSD engine at
#     0x60bfxxxx (0x60bfc403/c986/d1b1/d1ee/d40d/d60c/d642) and 0x60cfcb51;
#     the E-M1 OSD entry points (0x60cfb60c/718/2a3/921) are never called.
#   - no byte-identical E-M1 twin exists for the 0x60bfxxxx OSD functions
#     (longest common prefix 0/48 bytes), so they need semantic mapping.
#   - editor vtable slot 10 (0x60caff12) is a child teardown, not init: it
#     loops over the 13 rows at +124, calls each row's slot 10 and frees it
#     (D).  The model builder is 0x60caffc9, called by the ctor 0x60cafeed (D).
#
# Function entries in the code regions (factories, ctors, vtable methods, child
# methods from the class 0x58 table 0x602080bc).
SEEDS = (0x60C84664, 0x60C84684, 0x60C84800, 0x60C84901,
         0x60C849B3, 0x60C84BCD, 0x60C84CF0, 0x60C8504F,
         0x60C9223C, 0x60C9225D, 0x60C9227F, 0x60C922C3, 0x60C922D2,
         0x60CB76EF, 0x60CB7721, 0x60CB7925,
         0x60CB6233, 0x60CC1804, 0x60CC183D, 0x60C89710,
         0x60CCFD3C, 0x60CD0225, 0x60CD1367)

# The 22 entries of the live PEN-F part callback table 0x61619f58 (read from
# the E122 session; entries are {0xffffffff, fn}).
PART_CALLBACKS = (0x60CC187F, 0x60CC1882, 0x60C92EF2, 0x60C92F03, 0x60C92F14,
                  0x60C92F25, 0x60C92F37, 0x60C92F48, 0x60C92D03, 0x60C92D83,
                  0x60C929CC, 0x60C92C52, 0x60C92C97, 0x60C9286E, 0x60C9273B,
                  0x60C928E0, 0x60C928F5, 0x60C9290A, 0x60C92E04, 0x60C92F59,
                  0x60C92EDC, 0x60C92F5C)
# Function entries the callbacks reach (executed in the same capture).
# 0x60cc5613 is entered by a computed jump inside 0x60cc5519.
SEEDS += PART_CALLBACKS + (0x60CC5613,)

# PEN-F -> E-M1 III counterparts.  The OlyApi singletons, the shims and the trap
# entries are filled in at build time.
EXTERN = {
    0x4700148E: 0x47001059,   # memcpy (the 0x47000000 resident library, identical bytes)
    0x4700159A: 0x47001165,   # memset
    0x60145EB6: 0x600EE54D,   # memcmp
    0x60BBA9E5: 0x60CE71E9,   # graphics batch begin
    0x60BBA9FD: 0x60CE7201,   # graphics batch end
    0x60950A46: 0x60AF4466,   # alloc
    0x60950A5A: 0x60AF447A,   # free
    0x60C89680: 0x60E08E4E,   # GUI base object ctor
    0x60C89693: 0x60E08E61,   # GUI base event setup
    0x60C896BD: 0x60E08E8B,   # class registry scan
    0x60C89710: 0x60E08EFA,   # descriptor lookup (frame differs; container draw only)
    0x60D10726: 0x60ED17FA,   # GUI log / printf
    0x607355E9: 0x608A8852,   # settings facade singleton (item ids not bridged)
    0x60D13BBB: 0x602CA855,   # settings get-then-set (frame differs from PEN-F)
}
# Targets with no counterpart get a trap stub with the caller's own frame; the
# build reports them as "unmapped call targets".


def check(cond, msg):
    if not cond:
        sys.exit("refusing to patch: " + msg)


def patch_host(main, donor, shared=None):
    img = bytearray(modcore.runtime_image(main))
    off = lambda a: a - BASE  # noqa: E731
    dmain, dres = donor
    from patch_color_profile_editor import asm

    def dget(addr, n):
        if DONOR_B1 <= addr < DONOR_B1 + len(dres):
            o = addr - DONOR_B1
            return dres[o:o + n]
        o = addr - DONOR_B0
        check(0 <= o and o + n <= len(dmain), "donor read outside the block at %#x" % addr)
        return dmain[o:o + n]

    # ---- layout -----------------------------------------------------------
    # The combined build's entry stage relocates the group-0x12 records here
    # (patch_profile_entry.py; docs/PENF_EDITOR_PORT.md 4ae), so the host
    # layout steps over that window.  No single lifted region may straddle it
    # (a region's internal references assume contiguous placement).
    RESERVED = (0x612EA500, 0x612EBA60)
    # A short d16 call whose target no longer fits gets a 5-byte absolute jump
    # trampoline.  Trampolines live below the host area (not in the trap pool
    # at its top), or the distance from an early relocated call site exceeds
    # the signed 16-bit displacement.  They do not shift the lifted code, so
    # its documented entry addresses stay stable.
    TRAMP_ADDR = 0x612E7600
    TRAMP_LEN = 0x20
    # The combined build fills the high area (0x612e8000..0x612f1000): the
    # container's vtable[0] draw (0xa9f) and the entry stage's reserved window
    # leave no room for the data regions above the code.  They go in the free
    # span between the shared OlyApi union (ends 0x612e55a1) and the facade
    # (0x612e6000); every reference to them is an absolute immediate.
    DATA_LOW = 0x612E5600
    tramp = bytearray()
    regions, dst = [], DEST
    for src, ln in CODE_REGIONS:
        if dst < RESERVED[1] and dst + ln > RESERVED[0]:
            dst = RESERVED[1]
        regions.append((src, ln, dst))
        dst += ln
    high = dst
    dst = DATA_LOW
    for src, ln in DATA_REGIONS:
        regions.append((src, ln, dst))
        dst += ln
    low_end = dst
    dst = (high + 15) & ~15
    scratch = {}
    for src, ln in SCRATCH_RANGES:
        if src == 0x6161AE60:
            # The 0x398-byte callback table no longer fits above the code
            # without reaching the ring table at 0x612f0c50; the low span has
            # room after the data regions.
            dst2 = (low_end + 15) & ~15
            scratch[src] = dst2
            low_end = dst2 + ln
            continue
        dst = (dst + 15) & ~15
        if dst < RESERVED[1] and dst + ln > RESERVED[0]:
            dst = RESERVED[1]
        scratch[src] = dst
        dst += ln
    fake_parent = (dst + 15) & ~15
    dst = fake_parent + FAKE_PARENT_LEN
    shim_setter = (dst + 15) & ~15
    SHIM_SETTER = bytes.fromhex("fa10c805df0008")      # MOV d0,(0x5c8,a0); RET [],8
    dst = shim_setter + len(SHIM_SETTER)
    retf_stub = dst
    dst += 4
    # The trap pool of the shared build lives in the local OlyApi stub area
    # (0x612e7400..0x612e7600), which is never emitted then; the tail after the
    # fake parent is too small for one stub per unmapped target.  The DIV guard
    # stubs stay in the tail: their sites (0x612ef76a) are more than 32 KB from
    # the OlyApi area, so a 3-byte JMP cannot reach it.
    pool_base = dst
    trap_base = OAPI_BASE if shared is not None else pool_base
    trap_pool = bytearray() if shared is not None else None

    def relocate(addr):
        for src, ln, d in regions:
            if src <= addr < src + ln:
                return d + (addr - src)
        return None

    def map_scratch(addr):
        for src, ln in SCRATCH_RANGES:
            if src <= addr < src + ln:
                return scratch[src] + (addr - src)
        return None

    # ---- OlyApi singleton stubs ------------------------------------------
    # In a combined build (shared is not None) the OlyApi union and the
    # bridged facade live in tools/patch_color_profile_common.py's shared
    # services; this build then emits no local copies.
    oapi = bytearray()

    def oalloc(data, align=4):
        while len(oapi) % align:
            oapi.append(0xFF)
        a = OAPI_BASE + len(oapi)
        oapi.extend(data)
        return a

    generic = oalloc(bytes.fromhex("00de0000"))                    # CLR d0; RETF
    ret5 = oalloc(bytes.fromhex("8005de0000"))                      # MOV 5,d0; RETF
    write2 = oalloc(bytes.fromhex("800261de0000"))                  # MOV 2,d0; MOV d0,(a1); RETF

    def object_of(vtable_entries):
        vta = oalloc(b"".join(struct.pack("<I", e) for e in vtable_entries))
        obja = oalloc(struct.pack("<I", vta))
        return oalloc(bytes.fromhex("fcdc") + struct.pack("<I", obja) + bytes.fromhex("df0004"))

    # OlyApiShooting: slot +8 (used by the widget draw) returns 5 (stock takes
    # the "data ready" branch; 0 would copy 167 words past the object).
    shoot = [generic] * 3
    shoot[2] = ret5
    get_shoot = object_of(shoot)
    # OlyApiCameraCommon: slot +0x14 returns 5 (draw gate), slot +0x148 generic.
    cam = [generic] * (0x14C // 4)
    cam[0x14 // 4] = ret5
    get_cam = object_of(cam)
    # OlyApi singleton used by the container ctor draw: slot +4 fills 2.
    misc = [generic] * 2
    misc[1] = write2
    get_misc = object_of(misc)

    ext = dict(EXTERN)
    if shared is None:
        ext.update({0x606F5D80: get_cam, 0x607369EA: get_shoot, 0x606F9FAC: get_misc})
    else:
        # Every OlyApi singleton the builder closure touches must come from the
        # shared union; an unmapped one keeps its PEN-F address and the lifted
        # code calls into the donor's heap object (the 0x8940 trap).
        ext.update({g: shared["oapi"][g] for g in
                    (0x606F5D80, 0x607369EA, 0x606F9FAC, 0x606F9214, 0x60726F04, 0x60BB5033,
                     0x606F88B1)})
        ext[0x607355E9] = shared["facade_getter"]
    ext.update({0x60CC57F1: shim_setter, 0x60CC57F4: shim_setter,
                0x60C89858: retf_stub, 0x60CB7945: retf_stub, 0x60CC187C: retf_stub})
    # String data in D1: scanning it for pointers finds text bytes that look
    # like addresses ("d va" = 0x61762064); skip the two strings.
    DATA_SKIP = ((0x60F49F58, 0x40),)

    # ---- trap pool --------------------------------------------------------
    pool = bytearray()
    traps = {}

    def pool_alloc(data, align=2):
        while len(pool) % align:
            pool.append(0xFF)
        a = pool_base + len(pool)
        pool.extend(data)
        return a

    def trap_alloc(data):
        """Allocate a trap stub in the trap pool (tail or OlyApi area)."""
        if trap_pool is None:
            return pool_alloc(data)
        a = trap_base + len(trap_pool)
        trap_pool.extend(data)
        return a

    def pool_asm(lines):
        """Assemble code into the trap pool at its real address (JMP.W is pc-relative)."""
        while len(pool) % 2:
            pool.append(0xFF)
        a = pool_base + len(pool)
        pool.extend(asm(lines, a))
        return a

    def trap_asm(lines):
        """Assemble code into the trap pool (OlyApi area in a shared build)."""
        if trap_pool is None:
            return pool_asm(lines)
        a = trap_base + len(trap_pool)
        trap_pool.extend(asm(lines, a))
        return a

    def trap(mask, size, target=None):
        # One stub per (target, frame): a shared stub would hide which PEN-F
        # function the lifted code called when the stubs are traced in the lab.
        key = (target, mask, size)
        if key not in traps:
            traps[key] = trap_alloc(bytes((0x00, 0xDF, mask, size)))
        return traps[key]

    def trap_alloc_aligned(data, align=4):
        """trap_alloc with the pool padded to ALIGN first (word data)."""
        if trap_pool is None:
            return pool_alloc(data, align)
        while len(trap_pool) % align:
            trap_pool.append(0xFF)
        a = trap_base + len(trap_pool)
        trap_pool.extend(data)
        return a

    def trap_plain():
        key = ("plain",)
        if key not in traps:
            traps[key] = trap_alloc(bytes((0x00, 0xDE, 0x00, 0x00)))
        return traps[key]

    # ---- donor code analysis ---------------------------------------------
    def code_seeds():
        seeds = set(SEEDS)
        seeds.update(src for src, _ in CODE_REGIONS)
        for src, ln in DATA_REGIONS:
            for q in range(0, ln - 3, 4):
                v = struct.unpack_from("<I", dget(src + q, 4))[0]
                if any(rs <= v < rs + rl for rs, rl in CODE_REGIONS):
                    seeds.add(v)
        return seeds

    def decode_entries(lo, hi, seeds):
        covered = {}
        work = sorted(e for e in seeds if lo <= e < hi)
        while work:
            e = work.pop()
            o = e - DONOR_B0
            while True:
                addr = DONOR_B0 + o
                if not lo <= addr < hi or addr in covered:
                    break
                d = mn103.decode(dmain, o, addr)
                if d is None:
                    break
                ln, txt, info = d
                covered[addr] = (ln, txt, info)
                t = (info or {}).get("target")
                if t is not None and lo <= t < hi and t not in covered:
                    work.append(t)
                if txt and txt.startswith("RET"):
                    break
                o += ln
        return covered

    # ---- copy ------------------------------------------------------------
    def place(addr, ln, what):
        check(not (addr < RESERVED[1] and addr + ln > RESERVED[0]),
              "%s %#x..%#x overlaps the combined build's reserved %#x..%#x"
              % (what, addr, addr + ln, RESERVED[0], RESERVED[1]))
        check(set(img[off(addr):off(addr) + ln]) == {0xFF}, "%s %#x is not free" % (what, addr))

    for src, ln, d in regions:
        place(d, ln, "code/data region")
    for src, ln in SCRATCH_RANGES:
        place(scratch[src], ln, "scratch")
    place(fake_parent, FAKE_PARENT_LEN, "fake parent")
    check(OAPI_BASE + 0x200 <= DEST or pool_base >= OAPI_BASE + 0x200,
          "layout overlaps the OlyApi area")
    for src, ln, d in regions:
        img[off(d):off(d) + ln] = dget(src, ln)
    for src, ln in SCRATCH_RANGES:
        img[off(scratch[src]):off(scratch[src]) + ln] = b"\xFF" * ln
    img[off(fake_parent):off(fake_parent) + FAKE_PARENT_LEN] = b"\x00" * FAKE_PARENT_LEN
    # The widget draw's row-state gate reads this+0x578, which its first memcpy
    # fills from parent+0x6c: that word must be 1 or 2 (as the stock parent's
    # is) or the draw exits before any batch.
    struct.pack_into("<I", img, off(fake_parent) + 0x6C, 1)
    img[off(shim_setter):off(shim_setter) + len(SHIM_SETTER)] = SHIM_SETTER
    img[off(retf_stub):off(retf_stub) + 4] = bytes.fromhex("00de0000")

    # ---- relocate instructions ------------------------------------------
    # An entry can be reached from another region's CALL before this region's
    # own seeds reach it (0x60cc298b is called from a callback).  Decode all
    # regions, feed every in-region call target back as an entry, and repeat to
    # a fixed point so every executed function is covered and relocated.
    def decode_all():
        seeds, extra, covered_all = code_seeds(), set(), {}
        for _ in range(16):
            targets, covered_all = set(), {}
            for reg_src, reg_len in CODE_REGIONS:
                cov = decode_entries(reg_src, reg_src + reg_len, seeds | extra)
                covered_all[reg_src] = cov
                for _ln, _txt, info in cov.values():
                    t = (info or {}).get("target")
                    if t is not None:
                        targets.add(t)
            decoded = {a for cov in covered_all.values() for a in cov}
            new = {t for t in targets if t not in decoded and t not in extra
                   and any(s <= t < s + ln for s, ln in CODE_REGIONS)}
            if not new:
                return covered_all
            extra |= new
        return covered_all

    covered_all = decode_all()
    unmapped = set()
    unmapped_data = set()
    short = []
    coverage = {}
    for (reg_src, reg_len), (_, _, reg_dst) in zip(CODE_REGIONS, regions):
        covered = covered_all[reg_src]
        coverage[reg_src] = (len(covered), sum(v[0] for v in covered.values()), reg_len)
        for addr in sorted(covered):
            ln, txt, info = covered[addr]
            info = info or {}
            o = addr - DONOR_B0
            dst_o = (reg_dst - BASE) + (addr - reg_src)
            pc_new = BASE + dst_o
            if info.get("target") is not None and txt.split()[0] in ("CALL", "JMP"):
                t = info["target"]
                new = relocate(t)
                if new is None:
                    new = ext.get(t)
                if new is None:
                    if txt.split()[0] == "CALL" and ln >= 5:
                        new = trap(dmain[o + ln - 2], dmain[o + ln - 1], t)
                    else:
                        new = trap_plain()
                    unmapped.add(t)
                w = 2 if "d16" in (info.get("vals") or {}) else 4
                disp = (new - pc_new)
                if w == 2 and not -(1 << 15) <= disp < (1 << 15):
                    site = TRAMP_ADDR + len(tramp)
                    tramp.extend(b"\xDC\x00\x00\x00\x00")
                    check(len(tramp) <= TRAMP_LEN, "trampoline area exhausted")
                    struct.pack_into("<I", tramp, site - TRAMP_ADDR + 1, (new - site) & 0xFFFFFFFF)
                    disp = site - pc_new
                    check(-(1 << 15) <= disp < (1 << 15), "trampoline out of d16 range at %#x" % addr)
                    short.append((addr, new))
                img[dst_o + 1:dst_o + 1 + w] = (disp & ((1 << (8 * w)) - 1)).to_bytes(w, "little")
            for k, (val, sv, w) in (info.get("vals") or {}).items():
                if w != 32 or k == "d32":
                    continue
                r = relocate(val)
                if r is None:
                    r = ext.get(val)
                if r is None:
                    r = map_scratch(val)
                if r is None:
                    if 0x60021020 <= val < 0x61A21020:
                        unmapped_data.add(val)
                    continue
                raw = bytes(dmain[o:o + ln])
                needle = struct.pack("<I", val)
                pos = raw.find(needle)
                check(pos >= 0 and raw.find(needle, pos + 1) < 0,
                      "immediate %#x at %#x is not unique" % (val, addr))
                img[dst_o + pos:dst_o + pos + 4] = struct.pack("<I", r)

    # ---- relocate data regions ------------------------------------------
    for src, ln, d in regions[len(CODE_REGIONS):]:
        for p in range(0, ln - 3, 4):
            if any(s <= src + p < s + sl for s, sl in DATA_SKIP):
                continue
            v = struct.unpack_from("<I", dget(src + p, 4))[0]
            r = relocate(v)
            if r is None:
                r = ext.get(v)
            if r is None:
                r = map_scratch(v)
            if r is not None:
                struct.pack_into("<I", img, off(d) + p, r)
            elif 0x60021020 <= v < 0x61A21020:
                unmapped_data.add(v)

    # ---- call-frame fix --------------------------------------------------
    # The E-M1 settings setter 0x602ca855 returns with RET [d2,d3],16, but the
    # PEN-F call site at 0x60C847B4 passes [d2,d3],12: the callee popped the
    # return address from the wrong slot and returned into a heap address (the
    # class-0x58 ctor fault).  Fix the call's size field.
    setter_call = relocate(0x60C847B4)
    check(setter_call is not None, "settings setter call site was not lifted")
    raw = bytes(img[off(setter_call):off(setter_call) + 7])
    check(raw[0] == 0xDD and raw[5] == 0xC0 and raw[6] == 0x0C,
          "settings setter call at %#x has unexpected bytes %s" % (setter_call, raw.hex()))
    disp = struct.unpack_from("<i", raw, 1)[0]
    check((setter_call + disp) & 0xFFFFFFFF == 0x602CA855,
          "settings setter call at %#x does not target 0x602ca855" % setter_call)
    img[off(setter_call) + 6] = 0x10

    # ---- builder registry redirect ---------------------------------------
    # The PEN-F part wrapper asks the class registry for class 0 (the E-M1
    # table's class 0 is a stock E-M1 class, not the lifted container).  In the
    # lifted copy the class id is made 0x91 (the lifted container's test id)
    # and the parent is kept:  MOV (20,SP),a0 ; MOV (a0),d0 ; MOV (a3),a0
    # becomes  MOV 0x91,d0 ; MOV (a3),a0  (same 5 bytes, the BRA stays).
    reg_req = relocate(0x60CCFECD)
    check(reg_req is not None, "builder registry request site was not lifted")
    raw = bytes(img[off(reg_req):off(reg_req) + 5])
    check(raw == bytes.fromhex("5c1470f003"),
          "builder registry request at %#x has unexpected bytes %s" % (reg_req, raw.hex()))
    img[off(reg_req):off(reg_req) + 5] = bytes.fromhex("2c9100f003")

    # ---- scratch init ----------------------------------------------------
    cb = scratch[0x61619F58]
    cbp = [relocate(x) for x in PART_CALLBACKS]
    check(all(x is not None for x in cbp), "a part callback is not lifted")
    struct.pack_into("<44I", img, off(cb), *[x for a in cbp for x in (0xFFFFFFFF, a)])
    # The class-0x58 ctor memcpy's a 20-byte child-method template from PEN-F
    # 0x61619dfc into object +4 (0x612e8289); the event walk calls each word
    # until 0.  In PEN-F 3.1 that template is four relocated child methods and
    # a terminator (captured from a live PEN-F); the scratch is 0xff, which the
    # walk would call as 0xffffffff.
    tpl = scratch[0x61619DF0] + (0x61619DFC - 0x61619DF0)
    words = [relocate(x) for x in (0x60C849B3, 0x60C84BCD, 0x60C84CF0)]
    check(all(w is not None for w in words), "child-method template is not fully lifted")
    # Draw-list attach: the wrapper draw (the GUI's entry into the lifted host)
    # walks this child-method array with CALLS until a zero word; the container
    # is not among the children, so it is only drawn once by the builder at
    # construction.  The fourth child is replaced by a stub that re-runs the
    # builder (the documented [d2,d3],12 call: it creates the container, whose
    # vtable[0] draw calls the widget vtable[0] draw) and then does the
    # original child method.  docs/PENF_EDITOR_PORT.md 4bh/4bj.
    builder = relocate(0x60CD0225)
    orig_child = relocate(0x60C8504F)
    check(builder is not None and orig_child is not None, "builder/child method is not lifted")
    # Sector palette data, needed by the attach stub below: the object at
    # PAL_AREA (only +0x48 matters: a pointer to the u16 layer index at +0x4c)
    # and the 24 ARGB words (dim set then bright set) in the trap pool.
    pal_argb = trap_alloc_aligned(b"".join(struct.pack("<I", c) for c in DIM_ARGB + SECTOR_ARGB),
                                  align=4)
    pal_layer = PAL_AREA + 0x4C
    pal_block = b"\x00" * 0x48 + struct.pack("<IH", pal_layer, 1)
    check(set(img[off(PAL_AREA):off(PAL_AREA) + len(pal_block)]) == {0xFF},
          "palette data area %#x is not free" % PAL_AREA)
    img[off(PAL_AREA):off(PAL_AREA) + len(pal_block)] = pal_block
    attach_pal = []
    if PAL_SITE == "attach":
        # Upload palettes here: this stub runs in the GUI draw context (not
        # inside the OSD batch), after the screen's own palette load, and just
        # before the builder replay that leads to the OSD flush which draws the
        # overlay.  It runs whether or not the attach draw below is enabled
        # (CP_ATTACH=0 is the camera-safe default, and the palette upload must
        # not disappear with it).  a0 is the part object the original child
        # method reads first, so it is saved around the call (the callee keeps
        # d2/d3/a2/a3, not d0/d1/a0/a1).
        attach_pal += [
            "ADD -8,SP",
            "MOV a0,(4,SP)",
        ]
        if PAL_SITE == "attach":
            attach_pal += [
                "MOV (0x%x),d0" % WHEEL_PAL_DONE,
                "CMP 0,d0",
                "BNE sector_pal_done",
                "MOV 0x%x,a0" % PAL_AREA,
                "MOV 0x%x,a1" % pal_argb,
                "MOV 0x%x,d0" % PAL_FIRST,
                "MOV %d,d1" % PAL_COUNT,
                "CALL 0x%x,[],0" % OSD_SETPAL,
                "MOV 1,d0",
                "MOV d0,(0x%x)" % WHEEL_PAL_DONE,
                "sector_pal_done:",
            ]
        if WHEEL_ART_UI:
            # Upload the shared 31-entry wheel palette at layer-1 entries
            # 0x5b..0x79 once per editor session (the entry flag stub clears
            # WHEEL_PAL_DONE on every open).
            attach_pal += [
                "MOV (0x%x),d0" % WHEEL_PAL_DONE,
                "CMP 0,d0",
                "BNE wheel_pal_done",
                "MOV 0x%x,a1" % (WHEEL_PALETTE_ADDR + 4 * WHEEL_ART_PAL_UPLOAD_BASE),
                "MOV 0x%x,a0" % PAL_AREA,
                "MOV 0x%x,d0" % WHEEL_ART_PAL_UPLOAD_BASE,
                "MOV %d,d1" % WHEEL_ART_PAL_UPLOAD_COUNT,
                "CALL 0x%x,[],0" % OSD_SETPAL,
                "MOV 1,d0",
                "MOV d0,(0x%x)" % WHEEL_PAL_DONE,
                "wheel_pal_done:",
            ]
        attach_pal += [
            "MOV (4,SP),a0",
            "ADD 8,SP",
        ]
    # After the bar routine: the shadow word is cleared on both child paths
    # (real attach and the ATTACHED skip), so a staged request can never
    # outlive the draw; the legacy mode puts the saved request pointer back
    # inside the attach path, exactly as before.
    if OLDREQ_SHADOW:
        restore = ["MOV 0,d0", "MOV d0,(0x%x)" % OLD_REQ]
        tail = ["MOVM (SP),[d2,d3,a2,a3]", "skip:"] + restore
    elif OLDREQ_ON:
        restore = ["MOV (0x%x),d0" % OLD_REQ, "MOV d0,(0x%x)" % REQ_SLOT]
        tail = restore + ["MOVM (SP),[d2,d3,a2,a3]", "skip:"]
    else:
        tail = ["MOVM (SP),[d2,d3,a2,a3]", "skip:"]
    ATTACH_DRAW = os.environ.get("CP_ATTACH", "0") != "0"
    check(not (ATTACH_DRAW and BARS_OPS),
          "CP_ATTACH=1 cannot be combined with CP_BARS=ops (the attach stub is "
          "assembled before the ops routines exist; the attach draw is "
          "camera-fatal and off by default)")
    if not ATTACH_DRAW:
        # The wrapper-context draw (builder + BARFN inside the wrapper's open
        # OSD batch) reboots or freezes the camera, so it is off by default:
        # the flush-time text shim draws once the stock flush runs.  The
        # palette upload is not part of that draw and still runs.
        attach = trap_asm(attach_pal + ["JMP 0x%x" % orig_child])
    else:
        attach = trap_asm([
        "MOV (0x%x),d0" % ATTACHED,
        "CMP 0,d0",
        "BNE skip",
        "MOV 1,d0",
        "MOV d0,(0x%x)" % ATTACHED,
        "MOVM [d2,d3,a2,a3],(SP)",
        "MOV a0,d2"] + attach_pal + [
        "MOV 0,d0",
        "MOV 0,d1",
        "MOV 0x%x,a0" % fake_parent,
        "CALL 0x%x,[d2,d3],12" % builder,
        # The wrapper's outer OSD batch is still open: the bar routine appends
        # the sector bars to it, reading the request staged by the prologue
        # hook (or the installed one when CP_OLDREQ=0).
        "MOV 0x621f009c,a0",
        "MOV a0,(0x%x)" % VINFO,
        "CALL 0x%x,[d2,d3,a2,a3],0" % BAR_ADDR,
    ] + tail + [
        "JMP 0x%x" % orig_child,
    ])
    words.append(attach)
    struct.pack_into("<5I", img, off(tpl), *words, 0)
    # The builder wrapper reads an 8-byte {flag, function} table at 0x6161b630
    # (captured live: entries 0..3).  Entry 0 is the part init; entries 1/3 are
    # other part classes, kept as safe RETF traps.
    ptbl = scratch[0x6161B630]
    init = relocate(0x60CD1367)
    check(init is not None, "builder init is not lifted")
    struct.pack_into("<8I", img, off(ptbl), 0xFFFFFFFF, init,
                     0xFFFFFFFF, trap_plain(), 0, 0, 0xFFFFFFFF, trap_plain())
    # Container draw callback pairs (see SCRATCH_RANGES): every pair is the
    # empty marker + a trap; the loop walks all 115 and calls w1 each time.
    cbp2 = scratch[0x6161AE60]
    struct.pack_into("<230I", img, off(cbp2),
                     *[x for _ in range(115) for x in (0xFFFFFFFF, trap_plain())])

    # ---- test hook: extended class registry ------------------------------
    # asm is patch_color_profile_editor's small MN10300 assembler; imported
    # here because the session-flag stub is assembled into the trap pool.
    from patch_color_profile_editor import asm
    table = bytearray(img[off(0x611D7C10):off(0x611D7C10) + 0x87 * 8])

    def set_class(tbl, cid, fn):
        """Point the one entry for CID at FN (the PEN-F class registry's id)."""
        idx = [i for i in range(0, len(tbl), 8) if struct.unpack_from("<I", tbl, i)[0] == cid]
        check(len(idx) == 1, "class id %#x is not in the registry exactly once" % cid)
        struct.pack_into("<II", tbl, idx[0], cid, fn)

    # The PEN-F host's own registry entries: its container ctor asks for class
    # 0x13 (the widget) and the creative-dial path asks for 0x58 (the wrapper).
    # In the PEN-F table 0x60f4e518 they are 0x60c9223c / 0x60c84664; the E-M1
    # table has unrelated classes under the same ids.
    set_class(table, 0x13, relocate(0x60C9223C))
    # The session flag is set where the lifted Color Profile factory runs (the
    # registry entry, not the factory body: a one-word store needs no displaced
    # instructions).  0x58 is the real GUI path, 0x93 the lab test hook.
    flag_stub = trap_asm(("""
    MOV 1,d0
    MOV d0,(0x%x)
    MOV d0,(0x%x)
    %s
    CLR d0
    %s    MOV d0,(0x%x)
    MOV %d,d0
    MOV d0,(0x%x)
    CLR d0
    MOV d0,(0x%x)
    JMP.W 0x%x
    """ % (SESSION, INFO_ARM,
           ("MOV 1,d0\n    MOV d0,(0x%x)\n    CLR d0\n    MOV d0,(0x%x)"
            % (TAKE_ARM, TAKE_FLAG)) if TAKEOVER_ON else "",
           ("MOV d0,(0x%x)\n    " % WHEEL_PAL_DONE) if (WHEEL_ART_UI or LEAN_BARS) else "",
           LAST_REQ, FWD_CAP if FWD_CAP > 0 else 0x100, DRAW_LEFT, ATTACHED,
           relocate(0x60C84664))).splitlines())
    set_class(table, 0x58, flag_stub)
    # 0x91..0x93 are above every id the stock table carries (its largest is 0x90),
    # so no stock caller matches them.
    table = bytes(table) + b"".join(struct.pack("<II", cid, fn) for cid, fn in
                                   ((0x91, relocate(0x60CB7925)), (0x92, relocate(0x60C9223C)), (0x93, flag_stub)))
    check(HOOK_TABLE + len(table) <= LIMIT, "hook table does not fit")
    check(set(img[off(HOOK_TABLE):off(HOOK_TABLE) + len(table)]) == {0xFF}, "hook table area is not free")
    img[off(HOOK_TABLE):off(HOOK_TABLE) + len(table)] = table
    check(struct.unpack_from("<I", img, off(0x60E08E91))[0] == 0x611D7C10, "registry table pointer differs")
    struct.pack_into("<I", img, off(0x60E08E91), HOOK_TABLE)
    check(img[off(0x60E08EA7)] == 0x87, "registry bound differs")
    img[off(0x60E08EA7)] = 0x87 + 3

    # ---- guarded DIV -----------------------------------------------------
    # The lifted part code (PEN-F 0x60cc45xx / 0x60cc55xx) divides layout-rect
    # words of a heap object at +0x28/+0x2c.  PEN-F fills that object from its
    # OSD text engine, which is not lifted; in the host build the scratch is
    # zero, the divisor is 0 and DIV raises A-CPU-DIV0 (4 hits on INFO, first
    # 0x612ee77b).  A live PEN-F E122 capture at the same DIV has {0x1b, 0xa}
    # there - per-label values, so hardcoding them is not a fix.  Each DIV
    # site jumps to a pool stub that keeps quotient/remainder 0 when the
    # divisor is 0 and runs the original EXT/DIV otherwise.
    div_sites = []

    def guard_div(ext_src, dvd, dvs, back_src, mdr, stock):
        site = relocate(ext_src)
        back = relocate(back_src)
        check(site is not None and back is not None, "DIV site %#x is not lifted" % ext_src)
        check(bytes(dget(ext_src, 4)) == bytes.fromhex(stock),
              "DIV site %#x is not the expected EXT/DIV" % ext_src)
        stub = pool_asm(["EXT %s" % dvd, "CMP 0,%s" % dvs, "BEQ zero",
                         "DIV %s,%s" % (dvs, dvd), "JMP 0x%x" % back,
                         "zero:", "CLR %s" % dvd] +
                        (["MOV %s,MDR" % dvd] if mdr else []) +
                        ["JMP 0x%x" % back])
        div_sites.append((ext_src, site, stub, stock))

    # (EXT source, dividend, divisor, continue source, reads MDR, stock bytes)
    guard_div(0x60CC457F, "d3", "d0", 0x60CC4583, False, "f2d3f263")
    guard_div(0x60CC4588, "d2", "d0", 0x60CC458C, True, "f2d2f262")
    guard_div(0x60CC5570, "d3", "d0", 0x60CC5574, False, "f2d3f263")
    guard_div(0x60CC5576, "d0", "d1", 0x60CC557A, True, "f2d0f264")

    # ---- 12-sector bar overlay -------------------------------------------
    # Appended to the text-loop: when the row model is valid the text loop
    # jumps here instead of straight back, this routine draws the 12 sector
    # bars and then continues at OSD_BACK.  It is a separate pool routine so
    # the text page (whose stub must stay below GLYPH_TAIL) does not grow.
    # Selected sector = editor +0x7a (the 12 rows 0..11 are the 12 axes
    # 0x3a3..0x3ae in the firmware's sector order; the selector row is gone).
    # Each bar's fill is the row's selected index over its value count (the
    # value list's position, robust to the list range).
    # The PEN-F labels are ~19 px tall; the 5x7 cell is drawn at 2x.
    SCALE = 2

    def runs_of(rows):
        out = []
        for y, row in enumerate(rows):
            x = 0
            while x < len(row):
                if row[x] == "1":
                    e = x
                    while e < len(row) and row[e] == "1":
                        e += 1
                    out.append((x, y, e - x))
                    x = e
                else:
                    x += 1
        return out

    def glyph_runs(ch):
        return runs_of(FONT5X7[ch])

    # Digits for the bar values: the same 5x7 font as the labels, so 0 is the
    # real 0 outline (the old compact 3x5 set drew a bare box for it) and the
    # minus sign is entry 10 of the same fixed-stride block.
    DIGIT_STRIDE = max(len(runs_of(FONT5X7[c])) for c in "0123456789") * 2 + 2

    while (pool_base + len(pool)) % 4:
        pool.append(0xFF)
    # GPISetPalette(d0 first, d1 count, a0 object with +0x48 -> u16 layer,
    # a1 ARGB array); the documented return is RET [d2,d3,a2,a3],0x34
    # (docs 4ca), so the CALL reserves 0x34 and the RET releases it.  The
    # function reads no stack argument (D), so the reserved words may be this
    # frame's own locals.
    pal_code = ""
    if PAL_SITE == "osd":
        pal_code = ("""    MOV 0x%x,a0
    MOV 0x%x,a1
    MOV 0x%x,d0
    MOV %d,d1
    CALL 0x%x,[d2,d3,a2,a3],0x34"""
                     % (PAL_AREA, pal_argb, PAL_FIRST, PAL_COUNT, OSD_SETPAL))

    # Minimal bar diagnostic (CP_BARDIAG): one large opaque rectangle instead
    # of the 12-channel loop, through the same OSD_RECT call and the same
    # vinfo/layer arguments the bars use.  8-bit immediates sign-extend on
    # MN103, so 200 and 150 are built by doubling 100 and 75 in registers.
    diag_code = ""
    if BARDIAG:
        colour = "MOV 2,d0" if BARDIAG == 2 else "MOV 0x%x,d0" % TEXT_COLOUR
        diag_code = ("""    # CP_BARDIAG=%d: one 200x100 opaque rectangle at (200,150); no bars, no digits
    MOV 0x64,d0
    ADD d0,d0
    MOV d0,(16,SP)
    MOV 0x4b,d1
    ADD d1,d1
    MOV d1,(20,SP)
    MOV d0,a1
    MOV 0x64,d0
    MOV d0,(4,SP)
    %s
    MOV d0,(8,SP)
    MOV (16,SP),d0
    MOV (20,SP),d1
    MOV a3,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    JMP.W barend""" % (BARDIAG, colour, OSD_RECT))


    # Glyph run drawer shared by the text shim and the bar values: one 5x7
    # glyph at (d2,d3) from a3 (pairs {u8 x, u8 (len<<3)|y}, a zero length
    # ends it), on the vinfo in a0, in white (entry 2), GUI layer 1.  The
    # CALL's mask saves d2/d3/a2/a3, so the RET restores them.
    glyphfn = trap_asm(("""
    MOV a0,a2
gloop:
    MOVBU (1,a3),d0
    MOV d0,d1
    AND 7,d1
    ADD d1,d1
    ADD d3,d1
    LSR 3,d0
    CMP 0,d0
    BEQ gdone
    MOV d0,a1
    MOVBU (0,a3),d0
    ADD d2,d0
    ADD 2,a3
    ADD -92,SP
    MOV 2,a0
    MOV a0,(4,SP)
    MOV (0x%x),a0
    MOV a0,(8,SP)
    MOV (0x%x),a0
    MOV a0,(12,SP)
    MOV a2,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    ADD 92,SP
    JMP gloop
gdone:
    RET [d2,d3,a2,a3],0
    """ % (TEXT_COLOUR, BAR_LAYER, OSD_RECT)).splitlines())

    # ---- colour wheel artwork (OSD bitmap overlay) ---------------------
    # The PEN-F ring (0x286e) and disc (0x286f) are appended to block 1's icon
    # table by patch_wheel_art.py and share one 31-colour palette at layer-1
    # entries 0x5b..0x79.  The OSD shim draws them through gpiDrawBitmap on the
    # same hidden layer-1 buffer the ops loop uses, then puts a white marker on
    # the selected channel's hue around the ring.  The palette is uploaded by
    # the attach stub above.  The routine is only emitted when the combined
    # build has the artwork.
    wheelfn_addr = None
    wheel_call = ""
    if WHEEL_ART_UI:
        # 12 marker top-left coordinates, one per firmware hue sector, on the
        # ring (centre 560,240, radius 105; the ring's measured hue at each
        # angle matches the firmware sector order yellow..yellow-green).
        center_x, center_y, radius = WHEEL_ART_X + 120, WHEEL_ART_Y + 120, 105
        angles = (293, 338, 359, 22, 80, 96, 112, 134, 154, 177, 198, 225)
        pos = []
        for ang in angles:
            a = math.radians(ang)
            pos += [int(round(center_x + radius * math.cos(a))) - 3,
                    int(round(center_y - radius * math.sin(a))) - 3]
        pos_table = WHEEL_POS_TABLE
        pos_bytes = struct.pack("<24H", *pos)
        check(set(img[off(pos_table):off(pos_table) + len(pos_bytes)]) == {0xFF},
              "wheel marker table area %#x is not free" % pos_table)
        img[off(pos_table):off(pos_table) + len(pos_bytes)] = pos_bytes

        def bitmap_call(label, stream_addr):
            return ["""
    ADD -96,SP
    CLR d0
    MOV d0,(4,SP)
    MOV d0,(8,SP)
    MOV d0,(12,SP)
    MOV d0,(16,SP)
    MOV %d,d0
    MOV d0,(20,SP)
    MOV a2,a0
    MOV 0x%x,a1
    MOV 0x%x,d0
    MOV 0x%x,d1
    CALL 0x%x,[d2,d3,a2,a3],96
    ADD 96,SP
%s:""" % (WHEEL_LAYER_ARG, stream_addr, WHEEL_ART_X, WHEEL_ART_Y, OSD_BITMAP, label)]

        wheel_lines = [
            # same hidden layer-1 vinfo selection as the ops loop
            "MOV (0x61e8c2a4),d1",
            "AND 3,d1",
            "XOR 2,d1",
            "ASL2 d1",
            "ASL2 d1",
            "MOV d1,a1",
            "MOV 0x%x,a0" % WHEEL_VINFO_GROUP,
            "ADD a1,a0",
            "MOV a0,a2",
        ]
        wheel_lines += bitmap_call("wheel_disc_done", WHEEL_DISC_ADDR)
        wheel_lines += bitmap_call("wheel_ring_done", WHEEL_RING_ADDR)
        wheel_lines += ["""
    MOV (0x%x),d0
    CMP 12,d0
    BLS wheel_selok
    CLR d0
wheel_selok:
    ADD d0,d0
    ADD d0,d0
    MOV 0x%x,a1
    MOV a1,d1
    ADD d0,d1
    MOV d1,a1
    ADD -92,SP
    MOV 6,d0
    MOV d0,(4,SP)
    MOV (0x%x),d0
    MOV d0,(8,SP)
    MOV %d,d0
    MOV d0,(12,SP)
    MOVHU (0,a1),d0
    MOVHU (2,a1),d1
    MOV 6,a1
    MOV a2,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    ADD 92,SP
    RET [d2,d3,a2,a3],0
""" % (WHEEL_SEL, pos_table, TEXT_COLOUR, WHEEL_LAYER_ARG, OSD_RECT)]
        wheel_code = asm("\n".join(wheel_lines).splitlines(), WHEEL_CODE)
        check(WHEEL_CODE + len(wheel_code) <= WHEEL_CODE_END,
              "wheel routine (%d B) does not fit before %#x"
              % (len(wheel_code), WHEEL_CODE_END))
        check(set(img[off(WHEEL_CODE):off(WHEEL_CODE) + len(wheel_code)]) == {0xFF},
              "wheel routine area %#x is not free" % WHEEL_CODE)
        img[off(WHEEL_CODE):off(WHEEL_CODE) + len(wheel_code)] = wheel_code
        wheelfn_addr = WHEEL_CODE
        wheel_call = "CALL 0x%x,[d2,d3,a2,a3],0" % wheelfn_addr
        print("  wheel artwork UI: ring %#x disc %#x palette %#x, marker table %#x, routine %#x (%d B)"
              % (WHEEL_RING_ADDR, WHEEL_DISC_ADDR, WHEEL_PALETTE_ADDR, pos_table, wheelfn_addr, len(wheel_code)))

    # Request source for the bars: try one candidate, and if it is null, its
    # target is null or its +0x64 is not the editor identity, try the other.
    # The installed slot is authoritative; the staged shadow word covers the
    # dispatcher draw that runs before the install (and vice versa when the
    # attach stub has already cleared the shadow).  Reading a stale candidate
    # is harmless: the identity check rejects it unless it still looks like
    # the editor.
    def req_gate(order):
        first, second = order
        return ("""
    MOV (0x%x),a0
    CMP 0,a0
    BEQ req2
    MOV (a0),a0
    CMP 0,a0
    BEQ req2
    MOV (0x64,a0),d0
    CMP 0x13b2,d0
    BEQ req_ok
req2:
    MOV (0x%x),a0
    CMP 0,a0
    BEQ bad
    MOV (a0),a0
    CMP 0,a0
    BEQ bad
    MOV (0x64,a0),d0
    CMP 0x13b2,d0
    BNE bad
req_ok:""" % (first, second))
    req0 = req_gate((REQ_SLOT, OLD_REQ)) if OLDREQ_ON else ("""
    MOV (0x%x),a0
    CMP 0,a0
    BEQ bad
    MOV (a0),a0
    CMP 0,a0
    BEQ bad
    MOV (0x64,a0),d0
    CMP 0x13b2,d0
    BNE bad""" % REQ_SLOT)
    bar_src = (("""
BARFN:
    %s
    MOVHU (0x78,a0),d0
    CMP 0,d0
    BEQ bad
    CMP 12,d0
    BLS cntok
    MOV 12,d0
cntok:
    MOV d0,d3
    MOV (0x%x),a3
    CMP 0,a3
    BNE vinok
    # No live vinfo captured yet (the flush hook has not run): draw on the
    # known layer-1 buffer-0 record instead of drawing nothing.
    MOV 0x%x,a3
vinok:
    JMP body
bad:
    RET [d2,d3,a2,a3],0
body:
    # Draw on the LIVE vinfo record the flush passed to the OSD hook (a3), on
    # the layer that record belongs to: the bars land in the same plane and
    # buffer as the labels (which are camera-proven visible) instead of a
    # fixed layer-2 record the display may never show.  The record's own
    # buffer index is kept as-is.
    ADD -108,SP
    MOV a3,(36,SP)      # keep the live vinfo across the glyph call (a3 becomes the run list)
    # Layer argument = the layer index stored in the vinfo record itself
    # (+4: 0/1/2 for the three OSD layer groups; the record is
    # {u32 plane_base, u32 layer, u32 hw, u32 fmt}).  The old group
    # arithmetic ((rec-0x621f009c)>>6 + 2) mod 3 returned 1 for a layer-2
    # record, while the label loop (which reads the never-initialised
    # BAR_LAYER = 0xffffffff on the single flush) displayed.  gpiDrawOsdRectangle
    # indexes a per-layer byte table at 0x60f7a7f4 with this value: layer 1
    # reads 0x02, layer 2 and -1 both read 0x00 - the value the visible label
    # call gets.  Docs 4bv2/4ca2: the bars' call traced with layer 1 while the
    # labels' used -1.
    MOV (4,a3),d0
    MOV d0,(12,SP)
    MOV d0,(0x%x)
    MOV d3,(20,SP)
    MOVHU (0x7a,a0),d1
    MOV (20,SP),d0
    ADD -1,d0
    CMP d0,d1
    BLS selok
    MOV -1,d1
selok:
    MOV d1,(92,SP)
    CLR d0
    MOV d0,(96,SP)
    # 12 vertical channels in one row: 40 px wide, 12 px apart, centred.
    MOV 0x36,d0
    MOV d0,(100,SP)
    MOV a0,a1
    ADD 0x7c,a1
    MOV a1,(104,SP)
@PAL@
@DIAG@
barloop:
    MOV (104,SP),a2
    ADD 4,a2
    MOV a2,(104,SP)
    MOV (a2),a2
    # the row's signed value, for the number left of the bar
    MOVHU (0x58,a2),d0
    MOVHU (0x5a,a2),d1
    CMP 0,d0
    BEQ vidx
    MOV (0x64,a2),d3
    MOV d1,d0
    ADD d0,d0
    ADD d0,d0
    ADD d3,d0
    MOV d0,a1
    MOVHU (a1),d0
    BRA vdone
vidx:
    MOV d1,d0
vdone:
    EXTH d0
    MOV d0,(24,SP)
    MOVHU (0x58,a2),d0
    MOVHU (0x5a,a2),d3
    CMP 1,d0
    BLS fill0
    ADD -1,d0
    MOV d3,d1
    MOV 0x62,d2
    ADD d2,d2
    MUL d2,d1
    EXT d1
    DIV d0,d1
    CMP d2,d1
    BLS fillset
    MOV d2,d1
    BRA fillset
fill0:
    CLR d1
fillset:
    MOV d1,(16,SP)
havex:
    MOV (100,SP),d2
    MOV 0x50,d3
    MOV (92,SP),a0
    MOV (96,SP),a1
    CMP a1,a0
    BNE unsel
    # selected channel: white border around the bar
    MOV 0x66,d0
    ADD d0,d0
    MOV d0,(4,SP)
    MOV (0x%x),d0
    MOV d0,(8,SP)
    MOV d2,d0
    ADD -2,d0
    MOV d3,d1
    ADD -2,d1
    MOV 0x2c,a1
    MOV a3,a0
    CALL 0x%x,[d2,d3,a2,a3],92
unsel:
    # track: a thin vertical white line, full height (no second entry needed)
    MOV 0x64,d1
    ADD d1,d1
    MOV d1,(4,SP)
    MOV (0x%x),d0
    MOV d0,(8,SP)
    MOV d2,d0
    ADD 0x13,d0
    MOV d3,d1
    MOV 2,a1
    MOV a3,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    MOV (16,SP),a1
    CMP 0,a1
    BEQ nofill
    MOV a1,d2
    MOV d2,(4,SP)
    # Fill in the live white entry: the sector palette entries are only
    # displayable on the layer they were uploaded for and the live vinfo's
    # layer varies, so the fill uses the palette entry that is white in the
    # palette of the layer actually drawn (the shim's scan).  Vertical: the
    # fill grows up from the bottom of the track.
    MOV (0x%x),d0
    MOV d0,(8,SP)
    MOV (100,SP),d0
    MOV 0x118,d1
    SUB d2,d1
    MOV 0x28,a1
    MOV a3,a0
    CALL 0x%x,[d2,d3,a2,a3],92
nofill:
    # value at the bottom, centred under the bar: a minus bar plus one digit
    # (the values are one digit; anything wider is clamped)
    MOV (100,SP),d0
    ADD 0x11,d0
    MOV d0,(28,SP)
    MOV (24,SP),d0
    CMP 0,d0
    BGE digits
    MOV (28,SP),d0
    ADD 6,d0
    MOV d0,(28,SP)
    MOV 2,d0
    MOV d0,(4,SP)
    MOV (0x%x),d0
    MOV d0,(8,SP)
    MOV (100,SP),d0
    ADD 0xe,d0
    MOV 0x12e,d1
    MOV 6,a1
    MOV a3,a0
    CALL 0x%x,[d2,d3,a2,a3],92
digits:
    MOV (24,SP),d0
    CMP 0,d0
    BGE absval
    MOV 0,d1
    SUB d0,d1
    MOV d1,d0
absval:
    CMP 9,d0
    BLS oneok
    MOV 9,d0
oneok:
    MOV d0,d1
    MOV %d,d2
    MUL d2,d1
    ADD 0x%x,d1
    MOV d1,a2
    MOV (28,SP),d2
    MOV 0x12a,d3
    MOV a3,a0
    MOV a2,a3
    CALL 0x%x,[d2,d3,a2,a3],0
    MOV (36,SP),a3
    MOV (96,SP),d0
    ADD 1,d0
    MOV d0,(96,SP)
    MOV (100,SP),d1
    ADD 0x34,d1
    MOV d1,(100,SP)
    MOV (20,SP),d1
    CMP d1,d0
    BEQ barend
    JMP.W barloop
barend:
    ADD 108,SP
    RET [d2,d3,a2,a3],0
""" % (req0, VINFO, OSD_VINFO, BAR_LAYER, TEXT_COLOUR, OSD_RECT, TEXT_COLOUR, OSD_RECT,
       TEXT_COLOUR, OSD_RECT, TEXT_COLOUR, OSD_RECT,
       DIGIT_STRIDE, GLYPH_AREA, glyphfn)
        ).replace("@PAL@", pal_code).replace("@DIAG@", diag_code).splitlines())
    BARFN = BAR_ADDR
    OPSB = None
    bar_glyphs = bytearray()
    if not BARS_OPS:
        bar_code = asm(bar_src, BAR_ADDR)
        if BAR_ADDR < OAPI_BASE:
            check(BAR_ADDR + len(bar_code) <= OAPI_BASE,
                  "bar routine %#x..%#x overlaps the OlyApi area at %#x"
                  % (BAR_ADDR, BAR_ADDR + len(bar_code), OAPI_BASE))
        check(set(img[off(BAR_ADDR):off(BAR_ADDR) + len(bar_code)]) == {0xFF},
              "bar routine area %#x is not free" % BAR_ADDR)
        img[off(BAR_ADDR):off(BAR_ADDR) + len(bar_code)] = bar_code
    else:
        # ---- bars as ops: OPSB writes the records, RAMRUN draws them ------
        # Every bar record is a GLYPH op (word < 0x8000): track ticks,
        # baseline, selection underline, value blocks and the digits all go
        # through the same 5x7 glyph storage and gpiDrawOsdRectangle path the
        # labels use (camera-proven).  No rectangle ops, no palette upload and
        # no sector colours: the glyph drawer reads the live TEXT_COLOUR entry.
        # Pre-built glyphs live at the start of the first glyph window; the
        # fixed-stride digit block stays at the window boundary.
        digit_rel = GLYPH_AREA - GLYPH_BASE   # digit block starts at the window boundary

        def enc_runs(runs):
            out = bytearray()
            for gx, gy, gl in runs:
                out.extend((gx * SCALE, (gl * SCALE) << 3 | gy))
            return bytes(out) + b"\x00\x00"

        bar_glyphs = bytearray()

        def bar_glyph(runs):
            at = (RECT_OPS - GLYPH_BASE) + len(bar_glyphs)
            bar_glyphs.extend(enc_runs(runs))
            return at

        # A solid 5x7 block (10x14 px at 2x) is the fill granule.
        BLOCK_REL = bar_glyph([(0, y, 5) for y in range(7)])
        # One 2x2 px tick: the top of each track.
        TICK_REL = bar_glyph([(0, 0, 1)])
        # Baseline runs: six bars per glyph (the x byte is 8-bit, so a glyph
        # spans at most 255 px).  Drawn at x 0x64 and 0x154.
        BASE_A_REL = bar_glyph([(16 * i, 0, 1) for i in range(6)])
        BASE_B_REL = bar_glyph([(16 * i, 0, 1) for i in range(6)])
        # Selection underline (10 px) drawn under the selected bar.
        SEL_REL = bar_glyph([(0, 0, 5)])
        check(len(bar_glyphs) < RECT_OPS_END - RECT_OPS,
              "bar glyphs do not fit before the digit block")
        minus_rel = digit_rel + 10 * DIGIT_STRIDE
        # Text indicator (fallback UI): channel as two digits and the signed
        # value, top left.  Four glyph ops at most.
        indicator = ("""
    # Selected row value: row table at editor+0x7c, row +0x58 count,
    # +0x5a index, +0x64 legal-value list.
    MOV (12,SP),d0
    ADD d0,d0
    ADD d0,d0
    MOV (24,SP),a1
    ADD 0x7c,a1
    CMP 0,d0
    BEQ ind_row
ind_walk:
    ADD 4,a1
    ADD -4,d0
    CMP 0,d0
    BNE ind_walk
ind_row:
    MOV (a1),a1
    MOVHU (0x58,a1),d0
    MOVHU (0x5a,a1),d1
    CMP 0,d0
    BEQ ind_idx
    MOV (0x64,a1),d2
    MOV d1,d0
    ADD d0,d0
    ADD d0,d0
    ADD d2,d0
    MOV d0,a0
    MOV (a0),d0
    BRA ind_vdone
ind_idx:
    MOV d1,d0
ind_vdone:
    MOV d0,(40,SP)
    # channel: two digits at x 0x30/0x3c, y 0x30
    MOV (12,SP),d1
    CLR d0
    CMP 10,d1
    BLT ind_tensok
    MOV 1,d0
    ADD -10,d1
ind_tensok:
    MOV d1,(8,SP)
    MOV d0,d2
    MOV %d,d3
    MUL d3,d2
    ADD 0x%x,d2
    MOV 0x30,d1
    MOVHU d1,(0,a2)
    MOV 0x30,d1
    MOVHU d1,(2,a2)
    MOVHU d2,(4,a2)
    ADD 6,a2
    MOV (8,SP),d2
    MOV %d,d3
    MUL d3,d2
    ADD 0x%x,d2
    MOV 0x3c,d1
    MOVHU d1,(0,a2)
    MOV 0x30,d1
    MOVHU d1,(2,a2)
    MOVHU d2,(4,a2)
    ADD 6,a2
    # value: minus at 0x54 then digit at 0x60, or digit at 0x54
    MOV (40,SP),d0
    CMP 0,d0
    BGE ind_vpos
    MOV 0x54,d1
    MOVHU d1,(0,a2)
    MOV 0x30,d1
    MOVHU d1,(2,a2)
    MOV 0x%x,d1
    MOVHU d1,(4,a2)
    ADD 6,a2
    MOV 0,d1
    SUB d0,d1
    MOV d1,d0
    MOV 0x60,d1
    BRA ind_vdraw
ind_vpos:
    MOV 0x54,d1
ind_vdraw:
    CMP 9,d0
    BLS ind_vok
    MOV 9,d0
ind_vok:
    MOV d0,d2
    MOV %d,d3
    MUL d3,d2
    ADD 0x%x,d2
    MOVHU d1,(0,a2)
    MOV 0x30,d1
    MOVHU d1,(2,a2)
    MOVHU d2,(4,a2)
    ADD 6,a2
""" % (DIGIT_STRIDE, digit_rel, DIGIT_STRIDE, digit_rel, minus_rel,
       DIGIT_STRIDE, digit_rel)) if TEXT_IND else ""
        # Bars: baseline, selection underline, then one pass over the rows:
        # a track tick, the signed digit and one 14-px block per value unit.
        bars = ("""
    # baseline
    MOV 0x20,d1
    MOVHU d1,(0,a2)
    MOV 0x5a,d1
    ADD d1,d1
    MOVHU d1,(2,a2)
    MOV 0x%x,d1
    MOVHU d1,(4,a2)
    ADD 6,a2
    MOV 0x140,d1
    MOVHU d1,(0,a2)
    MOV 0x5a,d1
    ADD d1,d1
    MOVHU d1,(2,a2)
    MOV 0x%x,d1
    MOVHU d1,(4,a2)
    ADD 6,a2
    # selection underline under the selected bar
    MOV (12,SP),d0
    MOV 0x20,d1
    MUL d1,d0
    ADD 0x20,d0
    MOVHU d0,(0,a2)
    MOV 0x60,d0
    ADD d0,d0
    MOVHU d0,(2,a2)
    MOV 0x%x,d0
    MOVHU d0,(4,a2)
    ADD 6,a2
    MOV (24,SP),a0
    ADD 0x7c,a0
    MOV a0,(0,SP)
    CLR d0
    MOV d0,(4,SP)
    MOV 0x20,d0
    MOV d0,(8,SP)
barloop:
    MOV (0,SP),a1
    MOV (a1),a1
    MOV (0,SP),d0
    ADD 4,d0
    MOV d0,(0,SP)
    MOVHU (0x58,a1),d0
    MOVHU (0x5a,a1),d1
    CMP 0,d0
    BEQ vidx
    MOV (0x64,a1),d2
    MOV d1,d0
    ADD d0,d0
    ADD d0,d0
    ADD d2,d0
    MOV d0,a0
    MOV (a0),d0
    BRA vdone
vidx:
    MOV d1,d0
vdone:
    MOV d0,(16,SP)
    # track tick at the top
    MOV (8,SP),d1
    MOVHU d1,(0,a2)
    MOV 0x60,d1
    MOVHU d1,(2,a2)
    MOV 0x%x,d1
    MOVHU d1,(4,a2)
    ADD 6,a2
    # signed value digit
    MOV d0,d1
    CMP 0,d1
    BGE digpos
    MOV (8,SP),d2
    ADD -6,d2
    MOVHU d2,(0,a2)
    MOV 0x12a,d2
    MOVHU d2,(2,a2)
    MOV 0x%x,d2
    MOVHU d2,(4,a2)
    ADD 6,a2
    MOV 0,d2
    SUB d1,d2
    MOV d2,d1
digpos:
    CMP 9,d1
    BLS digok
    MOV 9,d1
digok:
    MOV d1,d2
    MOV %d,d0
    MUL d0,d2
    ADD 0x%x,d2
    MOV (8,SP),d0
    MOVHU d0,(0,a2)
    MOV 0x12a,d0
    MOVHU d0,(2,a2)
    MOVHU d2,(4,a2)
    ADD 6,a2
    # fill blocks: n = min(|v|,5); positive grows up from the baseline,
    # negative down
    MOV (16,SP),d0
    CMP 0,d0
    BGE fpos
    MOV 0,d1
    SUB d0,d1
    MOV d1,d0
    MOV 1,d3
    BRA fabs
fpos:
    CLR d3
fabs:
    CMP 5,d0
    BLS fok
    MOV 5,d0
fok:
    MOV d0,(32,SP)
    CLR d0
    MOV d0,(36,SP)
floop:
    MOV (32,SP),d0
    CMP 0,d0
    BNE fnext
    JMP.W fdone
fnext:
    ADD -1,d0
    MOV d0,(32,SP)
    MOV (36,SP),d0
    MOV 0xe,d1
    MUL d1,d0
    CMP 0,d3
    BNE fdown
    MOV 0x5a,d1
    ADD d1,d1
    SUB d0,d1
    ADD -14,d1
    BRA fyset
fdown:
    MOV 0x5a,d1
    ADD d1,d1
    ADD d0,d1
fyset:
    MOVHU d1,(2,a2)
    MOV (8,SP),d0
    MOVHU d0,(0,a2)
    MOV 0x%x,d0
    MOVHU d0,(4,a2)
    ADD 6,a2
    MOV (36,SP),d0
    ADD 1,d0
    MOV d0,(36,SP)
    JMP.W floop
fdone:
    MOV (4,SP),d0
    ADD 1,d0
    MOV d0,(4,SP)
    MOV (8,SP),d1
    ADD 0x20,d1
    MOV d1,(8,SP)
    MOV (20,SP),d1
    CMP d1,d0
    BEQ barend
    JMP.W barloop
""" % (BASE_A_REL, BASE_B_REL, SEL_REL, TICK_REL, minus_rel,
       DIGIT_STRIDE, digit_rel, BLOCK_REL)) if TEXT_BARS and not LEAN_BARS else ""
        opsb_src = ("""
OPSB:
    # a1 = the heap ops window (set by the flush shim, never an image address)
    MOV a1,a2
    CMP 0,a2
    BNE havebuf
bad:
    RET [d2,d3,a2,a3],0
havebuf:
    CLR d0
    MOVHU d0,(0,a2)
    MOVHU d0,(2,a2)
    MOVHU d0,(4,a2)
    {pal}
    {req0}
    MOVHU (0x78,a0),d0
    CMP 0,d0
    BEQ nobody
    CMP 12,d0
    BLS cntok
    MOV 12,d0
cntok:
    MOV d0,d3
    MOV (0x{vinfo:x}),a3
    CMP 0,a3
    BNE vinok
    MOV 0x{osd_vinfo:x},a3
vinok:
    # The ops loop draws on the GUI layer-2 records now (not on the live glyph
    # vinfo), so the layer argument is GUI layer 2 (VSC plane OSD1); reading
    # vinfo+4 would give the record-group index (0 for the layer-2 group),
    # which the per-layer table 0x60f7a7f4 maps to a different plane.
    MOV 2,d0
    MOV d0,(0x{bar_layer:x})
    ADD -0x30,SP
    MOV d3,(20,SP)
    MOV a0,(24,SP)
    MOV a3,(28,SP)
    MOVHU (0x7a,a0),d1
    CMP d3,d1
    BLS selok
    MOV d3,d1
    ADD -1,d1
selok:
    MOV d1,(12,SP)
    MOV d1,(0x612f0c34)
    {indicator}
    {bars}
barend:
    CLR d0
    MOVHU d0,(0,a2)
    MOVHU d0,(2,a2)
    MOVHU d0,(4,a2)
    # a0 = the terminator slot so the shim can append the label records
    MOV a2,a0
    ADD 0x30,SP
    RET [d2,d3,a2,a3],0
nobody:
    CLR d0
    MOVHU d0,(0,a2)
    MOVHU d0,(2,a2)
    MOVHU d0,(4,a2)
    MOV a2,a0
    RET [d2,d3,a2,a3],0
""").format(pal=pal_code, req0=req0, vinfo=VINFO, osd_vinfo=OSD_VINFO,
            bar_layer=BAR_LAYER, indicator=indicator, bars=bars).splitlines()
        OPSB = BAR_ADDR
        if LEAN_BARS:
            # The lean bar routine replaces the heap-ops builder/draw loop; do
            # not occupy the BAR_ADDR hole so it can be reused by our code.
            opsb_code = b""
        else:
            opsb_code = asm(opsb_src, OPSB)
            check(set(img[off(OPSB):off(OPSB) + len(opsb_code)]) == {0xFF},
                  "ops builder area %#x..%#x is not free" % (OPSB, OPSB + len(opsb_code)))
            img[off(OPSB):off(OPSB) + len(opsb_code)] = opsb_code

    # ---- in-session redraw: replay the OSD flush on key events -------------
    # The stock OSD flush 0x60cfaec3 draws the whole OSD scene and ends by
    # setting the pending flag 0x61e8c2a5; the update driver 0x60cfae82 then
    # shows the buffer and toggles it.  After the editor screen settles the GUI
    # never flushes again, so the overlay is frozen.  The redraw below (placed
    # after the text shim, which it calls in paint mode) is run by the key
    # stub for a key the editor consumed and by the post-install trampoline
    # (PAINT) on the entry press itself.

    # The guarded C3D wheel post (0x612e7000) is a shared-build service: the
    # standalone host build has no post stub, so it stays byte-identical and
    # the call is only assembled when the shared stage provides one.  The
    # executor-edge site lives in patch_color_profile_editor's slot-0 filter;
    # here the OSD site (isolation only, camera-freezing) can still be built.
    wheel_post = (shared or {}).get("wheel_post") if WHEEL_POST else None
    post = ("CALL 0x%x,[],0" % wheel_post
            if wheel_post is not None and WHEEL_SITE == "osd" else "")

    # ---- text-run shim ---------------------------------------------------
    # The PEN-F OSD text engine (0x60c0 -> 0x60d1 -> 0x60bf) is not lifted and
    # no lifted function reaches it in the lab (traced, X), so the renderer
    # boundary 0x60d11418 cannot be hooked live.  The E-M1 OSD flush instead
    # draws the PEN-F editor's labels on layer 1 while an editor session is
    # genuinely active: the lifted factory sets SESSION (registry stub), the
    # request target must be +8 == 0x1b.  The overlay is session-driven, not
    # key-driven: it is drawn on every flush while SESSION is set (DRAW_LEFT is
    # only a diagnostic counter), so LEFT/RIGHT redraws cannot make it vanish
    # and come back.  When the request goes away (close), SESSION/LAST_REQ/
    # DRAW_LEFT are cleared, so a lingering request cannot replay the labels
    # onto the SCP.  The flush runs in the OSD/draw task, not the GUI key path.
    check(bytes(img[off(OSD_HOOK):off(OSD_HOOK) + len(OSD_STOCK)]) == OSD_STOCK,
          "OSD flush call at %#x differs: %s" % (OSD_HOOK, bytes(
              img[off(OSD_HOOK):off(OSD_HOOK) + len(OSD_STOCK)]).hex()))

    # Glyph storage windows, filled in order: the old rectangle area, then
    # GLYPH_AREA, then the text-page tail.  The runtime walks a glyph's runs
    # contiguously from its start address, so no glyph may span a window
    # boundary; add_glyph pads to the next window first.
    glyph_regions = ((RECT_OPS, RECT_OPS_END - RECT_OPS),
                     (GLYPH_AREA, GLYPH_AREA_LEN),
                     (GLYPH_TAIL, GLYPH_TAIL_LEN))

    def region_limit(o):
        end = 0
        for _base, ln in glyph_regions:
            end += ln
            if o < end:
                return end
        check(False, "glyph offset %#x is outside the windows" % o)

    chars, glyph_at, glyph_data = [], {}, bytearray(bar_glyphs)

    def add_runs(runs, key=None):
        if key is not None and key in glyph_at:
            return glyph_at[key]
        need = 2 * len(runs) + 2          # 2 B per run + a 2-byte 0 terminator
        lim = region_limit(len(glyph_data))
        if len(glyph_data) + need > lim:
            glyph_data.extend(b"\x00" * (lim - len(glyph_data)))
        at = len(glyph_data)
        if key is not None:
            glyph_at[key] = at
        for gx, gy, gl in runs:
            # 2-byte run {u8 x, u8 (len<<3)|y}; x and len are pre-scaled, but y
            # is only 3 bits wide, so it stays in font units and the draw stub
            # doubles it: a pre-scaled y spills into the length field and turns
            # C->P, O->A, R->B ("COLOR" read "PALAB").
            glyph_data.extend(bytes((gx * SCALE, (gl * SCALE) << 3 | gy)))
        # The run loop tests the length in the second byte of the pair, so a
        # one-byte terminator is only read as one when the next glyph's first
        # byte happens to be < 8; a two-byte terminator always stops it.
        glyph_data.extend((0, 0))
        return at

    def add_glyph(ch):
        check(ch in FONT5X7, "no 5x7 glyph for %r" % ch)
        return add_runs(glyph_runs(ch), ch)

    # Pad to the RECT_OPS boundary first: the digit block must lie in the
    # second glyph area, where glyph addresses stay contiguous with stride.
    while len(glyph_data) < RECT_OPS_END - RECT_OPS:
        glyph_data.append(0)
    digit_base = len(glyph_data)
    for c in "0123456789":
        add_runs(runs_of(FONT5X7[c]))
        while (len(glyph_data) - digit_base) % DIGIT_STRIDE:
            glyph_data.append(0)
    # The minus sign as entry 10 of the same fixed-stride block: the ops
    # builder addresses it with the compile-time constant below, so the digit
    # path never needs a runtime glyph lookup.
    add_runs(runs_of(FONT5X7["-"]))
    while (len(glyph_data) - digit_base) % DIGIT_STRIDE:
        glyph_data.append(0)
    plus = add_glyph("+")
    space = add_glyph(" ")
    mark = add_glyph(">")
    adv = 6 * SCALE
    if TEXT_LABELS:
        for x, y, s in LABEL_ITEMS:
            for i, ch in enumerate(s):
                add_glyph(ch)
                chars.append((x + i * adv, y, ch))
    # Row column: 12 rows, {marker, sign, digit} per row, read from the live row
    # model at REQ_SLOT -> +0 (editor): +0x78 count, +0x7a selected, +0x7c row
    # pointers, row +0x54 id, +0x58 count/+0x5a index, +0x64 legal-value list.
    # Values are s16; the digit uses the fixed-stride digit block, so no glyph
    # lookup table is needed at runtime.  The three glyphs of a row are drawn
    # by the shim's own calls (x 36/48/60, y 0x30 + i*16), not through an
    # ops-table entry, so nothing in the firmware image is written at flush
    # time.
    n_static = len(chars)
    n_ops = n_static
    TEXT_STUB = CHAR_OPS + 6 * (n_ops + 1)
    # Glyphs fill the old rectangle area (0xd8) first, then GLYPH_AREA; the
    # stub holds no text address as an immediate, so its length is independent
    # of TEXT_STUB and one assembly sizes it.  The fixed-stride digit block
    # starts at the first window boundary, so it is contiguous inside one window.
    def glyph_addr(o):
        for base, ln in glyph_regions:
            if o < ln:
                return base + o
            o -= ln
        check(False, "glyph data does not fit its windows")

    def glyph_rel(o):
        return (glyph_addr(o) - GLYPH_BASE) & 0xFFFF

    check(digit_base == RECT_OPS_END - RECT_OPS, "digit block is not at the window start")
    check(digit_base + 11 * DIGIT_STRIDE <= RECT_OPS_END - RECT_OPS + GLYPH_AREA_LEN,
          "the fixed-stride digit block leaves its window")
    digit_rel = glyph_rel(digit_base)
    minus_rel = glyph_rel(digit_base + 10 * DIGIT_STRIDE)
    plus_rel = glyph_rel(plus)
    space_rel = glyph_rel(space)
    mark_rel = glyph_rel(mark)
    req1 = (("MOV (0x%x),a0\n    CMP 0,a0\n    BNE req_ok\n    MOV (0x%x),a0"
             % (OLD_REQ, REQ_SLOT)) if OLDREQ_SHADOW else ("MOV (0x%x),a0" % REQ_SLOT))
    req2 = (("MOV (0x%x),a0\n    CMP 0,a0\n    BNE have_req\n    MOV (0x%x),a0\nhave_req:"
             % (OLD_REQ, REQ_SLOT)) if OLDREQ_SHADOW else ("MOV (0x%x),a0" % REQ_SLOT))
    # Text colour from the live layer-1 palette.  The palette set changes with
    # the screen, so a fixed entry is not a fixed colour: entry 2 is opaque
    # white in one stock set and green in another (the camera's green/white/
    # black alternating labels).  Scan the 32 live entries once per flush and
    # keep the brightest RGB sum (white, for text/markers/borders) and the
    # darkest opaque one (the bar track).  Entries with zero opacity are
    # skipped; scores are R+G+B, so the maximum is a pure white entry.
    scan = ("""
    ADD -8,SP
    CLR d0
    MOV d0,(0,SP)
    MOV d0,(4,SP)
    # The layer-1 GUI palette array (0x621f019c; GPISetPalette(layer 1)
    # readback at +4k confirms it).  Which array the displayed bank reads is
    # NOT established: the draws render grey even for an entry that is pure
    # white here, so the array may be a staging copy, not the live bank.
    MOV 0x%x,a1
    CLR d2
pal_scan:
    MOV (a1),a2
    MOV a2,d0
    LSR 24,d0
    CMP 0,d0
    BEQ pal_next
    MOV a2,d0
    EXTBU d0
    MOV a2,d1
    LSR 8,d1
    EXTBU d1
    ADD d1,d0
    MOV a2,d1
    LSR 16,d1
    EXTBU d1
    ADD d1,d0
    MOV (0,SP),d1
    CMP d1,d0
    BLS pal_next
    MOV d0,(0,SP)
    MOV d2,(4,SP)
pal_next:
    ADD 4,a1
    INC d2
    CMP 32,d2
    BLT pal_scan
    MOV (4,SP),d0
    MOV d0,(0x%x)
    ADD 8,SP
""" % (PAL_L1, TEXT_COLOUR))
    # The ops path (CP_BARS=ops): a heap window holds the bar records built
    # from the row model and the static label records, and ONE loop draws it
    # inside the stock OSD bracket - the loop shape whose glyph draws have
    # displayed on camera.  No second loop, no draws from the key path.
    if BARS_OPS and (TEXT_IND or TEXT_BARS):
        bars = ("""
    # ---- heap ops window: build, then draw with one loop ----
    # A CALL with frame N moves SP down by N and its matching RET restores
    # it, so the alloc/free calls leave SP exactly where the stock flush
    # expects it.  The block pointer is parked in the (now dead) 0x6c
    # argument block the displaced block-copy call used, at (4,SP) ((0,SP)
    # is the return-address slot of the next CALL).
    MOV %d,d0
    CALL 0x%x,[],4
    CMP 0,a0
    BEQ ops_skip
    MOV a0,(4,SP)
    MOV a0,a1
    CALL 0x%x,[d2,d3,a2,a3],0
    # Append the static label records (CHAR_OPS) after the bar records; a0
    # is the terminator slot OPSB returned.  Keep that boundary (BAR_END) so
    # the bar records can be drawn on layer 2 and the labels on the live
    # vinfo with two loops.
    MOV a0,(0x612f0c18)
    MOV 0x%x,a1
copy_ops:
    MOVHU (4,a1),d0
    CMP 0,d0
    BEQ copy_done
    # 16-bit copies: the ops stride is 6, so the destination is only
    # 2-byte aligned on every other record and a 32-bit store traps.
    MOVHU (0,a1),d0
    MOVHU d0,(0,a0)
    MOVHU (2,a1),d0
    MOVHU d0,(2,a0)
    MOVHU (4,a1),d0
    MOVHU d0,(4,a0)
    ADD 6,a1
    ADD 6,a0
    JMP copy_ops
copy_done:
    CLR d0
    MOVHU d0,(0,a0)
    MOVHU d0,(4,a0)
    MOV (4,SP),a2
oploop:
    # Bar records run first (OPSB wrote them up to BAR_END).  Draw them on the
    # GUI layer-2 vinfo record of the buffer the OSD driver will show next,
    # not on the buffer the driver currently shows: the buffer index is
    # (0x61e8c2a4 low byte) xor 2 (the double-buffer partner), so the bar
    # pixels land in the hidden buffer, which the update driver then shows
    # (the post-batch index store names the buffer the records were drawn
    # into).  The live glyph vinfo is not used either: the ops batch runs
    # after the screen's own batch has already been started, and the live
    # vinfo names whatever buffer/plane the stock last drew, which is not the
    # displayed one (lab: live record 0x621f00dc = layer-0 buffer 0 while
    # buffer 2 was shown).
    # Layer-2 records are 16 B apart from 0x621f009c.
    MOV (0x612f0c18),a3
    CMP a3,a2
    BEQ labstart
    MOVHU (4,a2),d0
    MOV d0,a3
    CMP 0,a3
    BEQ opdone
    MOVHU (0,a2),d2
    MOVHU (2,a2),d3
    ADD 0x%x,a3
    MOV (0x61e8c2a4),d1
    AND 3,d1
    XOR 2,d1
    ASL2 d1
    ASL2 d1
    MOV d1,a1
    MOV 0x621f011c,a0
    ADD a1,a0
    CALL 0x%x,[d2,d3,a2,a3],0
    ADD 6,a2
    JMP oploop
labstart:
    # Label records keep the pre-fix path exactly: live vinfo and the layer
    # byte from that record (BAR_LAYER = vinfo+4, the value the single loop
    # used before).
    MOV (0x612f0c0c),a3
    CMP 0,a3
    BNE labvin
    MOV 0x621f011c,a3
labvin:
    MOV (4,a3),d0
    MOV d0,(0x612f0c20)
labloop:
    MOVHU (4,a2),d0
    MOV d0,a3
    CMP 0,a3
    BEQ opdone
    MOVHU (0,a2),d2
    MOVHU (2,a2),d3
    ADD 0x%x,a3
    MOV (0x612f0c0c),a0
    CALL 0x%x,[d2,d3,a2,a3],0
    ADD 6,a2
    JMP labloop
opdone:
    MOV (4,SP),a0
    CALL 0x%x,[],4
    BRA ops_end
ops_skip:
ops_end:
""" % (OPS_BYTES, HEAP_ALLOC, OPSB, CHAR_OPS, GLYPH_BASE, glyphfn,
           GLYPH_BASE, glyphfn, HEAP_FREE))
    elif TEXT_LABELS:
        bars = ""
    elif TEXT_BARS:
        bars = "CALL 0x%x,[d2,d3,a2,a3],0" % BARFN
    else:
        bars = ""
    # In the heap-ops path the one loop draws labels too, so the old label
    # loop is omitted; otherwise it stays the only text draw.
    if BARS_OPS and (TEXT_IND or TEXT_BARS):
        static_loop = ""
    else:
        static_loop = ("""
    MOV 0x%x,a2
cloop:
    MOVHU (4,a2),d0
    MOV d0,a3
    CMP 0,a3
    BEQ labels_done
    MOVHU (0,a2),d2
    MOVHU (2,a2),d3
    ADD 0x%x,a3
    %s
    CALL 0x%x,[d2,d3,a2,a3],0
    ADD 6,a2
    JMP cloop
labels_done:""" % (CHAR_OPS, GLYPH_BASE,
                   "MOV 0x%x,a0" % VINFO if VINFO_LEGACY else "MOV (0x%x),a0" % VINFO,
                   glyphfn))
    # ---- lightweight direct bars (combined wheel UI) ---------------------
    # 12 bars drawn with two gpiDrawOsdRectangle calls each (a 2 px track and an
    # 8 px fill), plus the selected-channel underline from the wheel UI.  No
    # heap ops buffer and no per-glyph run expansion, so one flush issues about
    # 30 rectangle requests instead of ~220.  The exact channel/value is still
    # shown by the compact glyph indicator built by OPSB.
    bars_lean_call = ""
    if LEAN_BARS:
        bars_lean = """
    ADD -0x28,SP
    MOV (0x%x),a0
    CMP 0,a0
    BEQ bars_try2
    MOV (a0),a0
    CMP 0,a0
    BEQ bars_try2
    MOV (0x64,a0),d0
    CMP 0x13b2,d0
    BEQ bars_req_ok
bars_try2:
    MOV (0x%x),a0
    CMP 0,a0
    BEQ bars_fail
    MOV (a0),a0
    CMP 0,a0
    BEQ bars_fail
    MOV (0x64,a0),d0
    CMP 0x13b2,d0
    BNE bars_fail
bars_req_ok:
    MOVHU (0x7a,a0),d1
    CMP 0,d1
    BEQ bars_sel_zero
    ADD -1,d1
    BRA bars_selok
bars_sel_zero:
    MOV 12,d1          # row 0 (profile selector) selected: no underline
bars_selok:
    MOV d1,(4,SP)
    ADD 0x7c,a0
    ADD 4,a0          # 13-row model: skip the row-0 (selector) pointer
    MOV a0,(8,SP)
    CLR d0
    MOV d0,(12,SP)
    MOV (0x61e8c2a4),d1
    AND 3,d1
    XOR 2,d1
    ASL2 d1
    ASL2 d1
    MOV d1,a1
    MOV 0x621f011c,a0
    ADD a1,a0
    MOV a0,a2
bars_loop:
    MOV (12,SP),d0
    CMP 12,d0
    BNE bars_not_done
    JMP bars_done
bars_not_done:
    MOV (8,SP),a1
    MOV (a1),a1
    MOV (8,SP),d0
    ADD 4,d0
    MOV d0,(8,SP)
    CMP 0,a1
    BNE bars_have_row
    JMP bars_next
bars_have_row:
    MOVHU (0x58,a1),d0
    MOVHU (0x5a,a1),d1
    CMP 0,d0
    BEQ bars_idx
    MOV (0x64,a1),d3
    MOV d1,d0
    ADD d0,d0
    ADD d0,d0
    ADD d3,d0
    MOV d0,a1
    MOV (a1),d0
    BRA bars_vdone
bars_idx:
    MOV d1,d0
bars_vdone:
    MOV d0,(16,SP)
    # bar x = 0x1e + 0x38*i
    MOV (12,SP),d0
    MOV 0x38,d1
    MUL d1,d0
    ADD 0x1e,d0
    MOV d0,(20,SP)
    MOV d0,d2
    # colour = 0x60+i (dim, ~94 percent transparent) or 0x6c+i for the selected channel
    MOV (0x612f0c38),d1
    CMP 0,d1
    BNE bars_tcol_custom
    MOV (0x612f0c1c),d0
    BRA bars_tcol_store
bars_tcol_custom:
    MOV (12,SP),d0
    ADD 0x60,d0
    MOV (4,SP),d1
    MOV (12,SP),d3
    CMP d1,d3
    BNE bars_tcol_ok
    ADD 12,d0
bars_tcol_ok:
bars_tcol_store:
    MOV d0,(24,SP)
    MOV d0,a3
    # track: 2 px line at bar centre (x+21), y 0x50, h 200
    ADD -92,SP
    MOV 0x64,d0
    ADD d0,d0
    MOV d0,(4,SP)
    MOV a3,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    MOV d2,d0
    ADD 21,d0
    MOV 0x50,d1
    MOV 2,a1
    MOV a2,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    ADD 92,SP
    # fill height = (value + 5) * 20, clamped 0..200; grows from the bottom
    MOV (16,SP),d0
    ADD 5,d0
    CMP 0,d0
    BGE bars_hpos
    CLR d0
bars_hpos:
    CMP 10,d0
    BLS bars_hok
    MOV 10,d0
bars_hok:
    MOV 0x14,d1
    MUL d1,d0
    MOV d0,a3
    CMP 0,d0
    BNE bars_fill
    JMP bars_after_fill
bars_fill:
    MOV 0x118,d3
    MOV a3,d0
    SUB d0,d3
    ADD -92,SP
    MOV a3,(4,SP)
    MOV (116,SP),d0
    MOV d0,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    MOV (112,SP),d0
    MOV d3,d1
    MOV 44,a1
    MOV a2,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    ADD 92,SP
bars_after_fill:
    # selected bar underline (white, 44x3 at y 0x11c), then the value digit
    MOV (4,SP),d0
    MOV (12,SP),d1
    CMP d0,d1
    BNE bars_digit
    MOV (20,SP),d2
    ADD -92,SP
    MOV 3,d0
    MOV d0,(4,SP)
    MOV (0x%x),d0
    MOV d0,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    MOV d2,d0
    MOV 0x11c,d1
    MOV 44,a1
    MOV a2,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    ADD 92,SP
bars_digit:
    MOV (16,SP),d0
    MOV (20,SP),d1
    CMP 0,d0
    BGE bars_dpos
    MOV d1,d2
    ADD 0x16,d2
    MOV d2,(24,SP)
    ADD 0x0e,d1
    MOV d1,d2
    ADD -92,SP
    MOV 2,d0
    MOV d0,(4,SP)
    MOV (0x%x),d0
    MOV d0,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    MOV d2,d0
    MOV 0x131,d1
    MOV 6,a1
    MOV a2,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    ADD 92,SP
    BRA bars_do_digit
bars_dpos:
    ADD 0x12,d1
    MOV d1,(24,SP)
bars_do_digit:
    MOV (16,SP),d0
    CMP 0,d0
    BGE bars_abs
    CLR d1
    SUB d0,d1
    MOV d1,d0
bars_abs:
    CMP 9,d0
    BLS bars_digok
    MOV 9,d0
bars_digok:
    MOV (24,SP),d1
    CALL 0x%x,[d2,d3,a2,a3],0x10
bars_next:
    MOV (12,SP),d0
    ADD 1,d0
    MOV d0,(12,SP)
    JMP bars_loop
bars_done:
    ADD 0x28,SP
    RET [d2,d3,a2,a3],0x24
bars_fail:
    ADD 0x28,SP
    RET [d2,d3,a2,a3],0x24
""" % (OUR_REQ, REQ_SLOT, OSD_RECT, OSD_RECT, TEXT_COLOUR, OSD_RECT,
       TEXT_COLOUR, OSD_RECT, DIGIT_CODE)
        bars_lean_code = asm(bars_lean.splitlines(), BARS_CODE)
        check(BARS_CODE + len(bars_lean_code) <= BARS_CODE_END,
              "lean bars routine (%d B) does not fit before %#x"
              % (len(bars_lean_code), BARS_CODE_END))
        check(set(img[off(BARS_CODE):off(BARS_CODE) + len(bars_lean_code)]) == {0xFF},
              "lean bars routine area %#x is not free" % BARS_CODE)
        img[off(BARS_CODE):off(BARS_CODE) + len(bars_lean_code)] = bars_lean_code
        # Only draw during the stock flush of layer 1 (a1 = its destination
        # vinfo record, 0x621f011c..0x621f015c).  The stock flush calls our hook
        # once per layer; drawing only on layer-1's call keeps the overlay in
        # that layer's open draw batch and draws it once, not three times.
        bars_lean_call = ("""MOV (0x%x),d0
    ADD -0x621f011c,d0
    CMP 0x40,d0
    BCS bars_draw_lean
    BRA bars_skip_lean
bars_draw_lean:
    CALL 0x%x,[d2,d3,a2,a3],0x24
bars_skip_lean:""" % (DEST_VINFO, BARS_CODE))
        print("  lean bars UI: routine %#x (%d B), 2 rects/channel, no heap ops"
              % (BARS_CODE, len(bars_lean_code)))
        segs = ((1, 0, 6, 2), (6, 2, 2, 5), (6, 9, 2, 5), (1, 14, 6, 2),
                (0, 9, 2, 5), (0, 2, 2, 5), (1, 7, 6, 2))
        masks = (0x3F, 0x06, 0x5B, 0x5F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)
        seg_bytes = b"".join(struct.pack("<4H", *r) for r in segs)
        tab_bytes = seg_bytes + bytes(masks)
        check(set(img[off(DIGIT_TABLE):off(DIGIT_TABLE) + len(tab_bytes)]) == {0xFF},
              "digit table area %#x is not free" % DIGIT_TABLE)
        img[off(DIGIT_TABLE):off(DIGIT_TABLE) + len(tab_bytes)] = tab_bytes
        digit_src = ("""
    ADD -0x10,SP
    MOV d1,(8,SP)
    MOV 0x%x,a0
    MOV d0,a1
    ADD a1,a0
    MOVBU (a0),d0
    MOV d0,(0,SP)
    CLR d0
    MOV d0,(4,SP)
digit_loop:
    MOV (0,SP),d0
    CMP 0,d0
    BNE digit_more
    JMP digit_done
digit_more:
    MOV (4,SP),d0
    CMP 7,d0
    BNE digit_more2
    JMP digit_done
digit_more2:
    MOV (0,SP),d1
    BTST 1,d1
    BNE digit_seg
    JMP digit_noseg
digit_seg:
    MOV (4,SP),d0
    ADD d0,d0
    ADD d0,d0
    ADD d0,d0
    MOV 0x%x,a0
    MOV d0,a1
    ADD a1,a0
    MOVHU (0,a0),d0
    MOV (8,SP),d1
    ADD d1,d0
    MOV d0,d2
    MOVHU (2,a0),d0
    ADD 0x12a,d0
    MOV d0,d3
    MOVHU (4,a0),d0
    MOV d0,a3
    MOVHU (6,a0),d0
    MOV d0,(12,SP)
    ADD -92,SP
    MOV (104,SP),d0
    MOV d0,(4,SP)
    MOV (0x%x),d0
    MOV d0,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    MOV d2,d0
    MOV d3,d1
    MOV a3,a1
    MOV a2,a0
    CALL 0x%x,[d2,d3,a2,a3],92
    ADD 92,SP
digit_noseg:
    MOV (0,SP),d0
    LSR 1,d0
    MOV d0,(0,SP)
    MOV (4,SP),d0
    ADD 1,d0
    MOV d0,(4,SP)
    JMP digit_loop
digit_done:
    ADD 0x10,SP
    RET [d2,d3,a2,a3],0x10
""" % (DIGIT_TABLE + len(seg_bytes), DIGIT_TABLE, TEXT_COLOUR, OSD_RECT))
        digit_code = asm(digit_src.splitlines(), DIGIT_CODE)
        check(DIGIT_CODE + len(digit_code) <= DIGIT_CODE_END,
              "digit routine (%d B) does not fit before %#x"
              % (len(digit_code), DIGIT_CODE_END))
        check(set(img[off(DIGIT_CODE):off(DIGIT_CODE) + len(digit_code)]) == {0xFF},
              "digit routine area %#x is not free" % DIGIT_CODE)
        img[off(DIGIT_CODE):off(DIGIT_CODE) + len(digit_code)] = digit_code
        print("  bar value digits: routine %#x (%d B), segment table %#x"
              % (DIGIT_CODE, len(digit_code), DIGIT_TABLE))
        # Clear both layer-1 buffers' overlay area by direct CPU writes (the
        # area is 12 bars x 44 px plus the underline/value row).  Called from
        # the exit path before the stock menu / live-view redraw.
        clear_lines = ["CLEAR_OVERLAY:", "    CLR d3"]
        for tag, vinfo in (("b0", 0x621F011C), ("b2", 0x621F013C)):
            clear_lines += [
                "    MOV (0x%x),a1" % vinfo,
                "    ADD 0x1681c,a1",
                "    MOV 0x76,d0",
                "    ADD d0,d0",
                "clear_%s_row:" % tag,
                "    MOV 0x53,d1",
                "    ADD d1,d1",
                "clear_%s_word:" % tag,
                "    MOV d3,(a1)",
                "    ADD 4,a1",
                "    ADD -1,d1",
                "    BNE clear_%s_word" % tag,
                "    ADD 0x1e8,a1",
                "    ADD -1,d0",
                "    BNE clear_%s_row" % tag,
            ]
        clear_lines += ["    RET [d2,d3,a2,a3],0"]
        clear_code = asm(clear_lines, CLEAR_CODE)
        check(CLEAR_CODE + len(clear_code) <= CLEAR_CODE_END,
              "clear routine (%d B) does not fit before %#x"
              % (len(clear_code), CLEAR_CODE_END))
        check(set(img[off(CLEAR_CODE):off(CLEAR_CODE) + len(clear_code)]) == {0xFF},
              "clear routine area %#x is not free" % CLEAR_CODE)
        img[off(CLEAR_CODE):off(CLEAR_CODE) + len(clear_code)] = clear_code
        print("  exit overlay clear: routine %#x (%d B)" % (CLEAR_CODE, len(clear_code)))

        # Palette upload routine: once per editor entry, shared by the first
        # editing key and the post-INFO opener.
        pal_src = """
    MOV (0x@DONE@),d0
    CMP 0,d0
    BNE pal_fn_done
    ADD -12,SP
    MOV d1,(4,SP)
    MOV a1,(8,SP)
    MOV 0x@PALAREA@,a0
    MOV 0x@ARG@,a1
    MOV 0x@FIRST@,d0
    MOV @COUNT@,d1
    CALL 0x@SETPAL@,[],0
    MOV 1,d0
    MOV d0,(0x@DONE@)
    MOV (4,SP),d1
    MOV (8,SP),a1
    ADD 12,SP
pal_fn_done:
    RET [],0
"""
        pal_src = (pal_src.replace("@DONE@", "%x" % WHEEL_PAL_DONE)
                   .replace("@PALAREA@", "%x" % PAL_AREA)
                   .replace("@ARG@", "%x" % pal_argb)
                   .replace("@FIRST@", "%x" % PAL_FIRST)
                   .replace("@COUNT@", "%d" % PAL_COUNT)
                   .replace("@SETPAL@", "%x" % OSD_SETPAL))
        pal_routine = asm(pal_src.splitlines(), PAL_CODE)
        check(PAL_CODE + len(pal_routine) <= PAL_CODE_END,
              "palette routine (%d B) does not fit before %#x"
              % (len(pal_routine), PAL_CODE_END))
        check(set(img[off(PAL_CODE):off(PAL_CODE) + len(pal_routine)]) == {0xFF},
              "palette routine area %#x is not free" % PAL_CODE)
        img[off(PAL_CODE):off(PAL_CODE) + len(pal_routine)] = pal_routine
        print("  palette upload routine: %#x (%d B)" % (PAL_CODE, len(pal_routine)))
        event_src = """
    ADD -8,SP
    MOV d1,(0,SP)
    MOV a1,(4,SP)
    ADD -0x30,SP
    CLR d1
    MOV 0x6233adb0,a0
    MOV 0,a1
    CALL 0x60cf9ba1,[d2,d3,a2,a3],0x30
    ADD 0x30,SP
    MOV (0,SP),d1
    MOV (4,SP),a1
    ADD 8,SP
    RET [d2,d3,a2,a3],0
"""
        event_code = asm(event_src.splitlines(), EVENT_CODE)
        check(EVENT_CODE + len(event_code) <= EVENT_CODE_END,
              "event call routine (%d B) does not fit before %#x"
              % (len(event_code), EVENT_CODE_END))
        check(set(img[off(EVENT_CODE):off(EVENT_CODE) + len(event_code)]) == {0xFF},
              "event call routine area %#x is not free" % EVENT_CODE)
        img[off(EVENT_CODE):off(EVENT_CODE) + len(event_code)] = event_code
        print("  nested event call: %#x (%d B), %#x" % (EVENT_CODE, len(event_code), EVENT_CODE_END))
        resolve_src = """
    ADD -8,SP
    MOV d1,(0,SP)
    MOV a1,(4,SP)
    MOV (0x61e8bec8),a0
    CALL 0x60cf9cba,[],0
    EXTHU d0
    MOV d0,(0x61e8bee0)
    MOV 0x900e,d0
    MOV (0x61e8bedc),d1
    MOV (0x61e8bee0),a0
    CALL 0x60ed1f6d,[d2,d3,a2,a3],64
    MOV (0x61e8bee0),d0
    MOV d0,(0x61e8bedc)
    MOV (0,SP),d1
    MOV (4,SP),a1
    ADD 8,SP
    RET [d2,d3,a2,a3],0
"""
        resolve_code = asm(resolve_src.splitlines(), RESOLVE_CODE)
        check(RESOLVE_CODE + len(resolve_code) <= RESOLVE_CODE_END,
              "state resolve routine (%d B) does not fit before %#x"
              % (len(resolve_code), RESOLVE_CODE_END))
        check(set(img[off(RESOLVE_CODE):off(RESOLVE_CODE) + len(resolve_code)]) == {0xFF},
              "state resolve routine area %#x is not free" % RESOLVE_CODE)
        img[off(RESOLVE_CODE):off(RESOLVE_CODE) + len(resolve_code)] = resolve_code
        print("  state resolve routine: %#x (%d B)" % (RESOLVE_CODE, len(resolve_code)))

    if LEAN_BARS:
        bars = ""
    src = """
    MOV a0,({VINFO})
    MOV a1,({DEST_VINFO})
    CALL {OSD_COPY},[d2,d3,a2,a3],0x6c
    MOV ({OUR_REQ}),d0
    CMP 0,d0
    BNE req_ok
    JMP.W done
req_ok:
    MOV ({SESSION}),d0
    CMP 0,d0
    BNE sess_ok
    MOV (0x61e8bee0),d0
    CMP.W 0x202,d0
    BEQ sess_ok
    JMP.W done
sess_ok:
    {gate}
{scan}
    MOV ({LAST_REQ}),d0
    CMP a0,d0
    BEQ nowin
    MOV a0,({LAST_REQ})
    {post}
nowin:
{static_loop}
bars:
    {bars_call}
    {bars_lean_call}
    {wheel_call}
    JMP.W {OSD_BACK}
done:
    JMP.W {OSD_BACK}
""".format(OSD_COPY=OSD_COPY, REQ_SLOT=REQ_SLOT, OUR_REQ=OUR_REQ, SESSION=SESSION, LAST_REQ=LAST_REQ,
           DRAW_LEFT=DRAW_LEFT, post=post, scan=scan,
           DEST_VINFO=DEST_VINFO, CLEAR_FLAG=CLEAR_FLAG,
           CHAR_OPS=CHAR_OPS,
           GLYPH_BASE=GLYPH_BASE, OSD_VINFO=OSD_VINFO, OSD_RECT=OSD_RECT,
           VINFO=VINFO,
           OSD_BACK=OSD_BACK, BARFN=BARFN, GLYPH=glyphfn,
           req1=req1,
           static_loop=static_loop,
           bars_call=bars,
           bars_lean_call=bars_lean_call,
           wheel_call=wheel_call,
           gate=("MOV 0x625a5bfc,a1\n    MOV a1,d0\n    CMP 0,d0\n    BNE done"
                 if OVERLAY_GATE else ""))
    stub = asm(src.splitlines(), TEXT_STUB)
    ops = bytearray()
    for x, y, ch in chars:
        ops += struct.pack("<HHH", x, y, glyph_rel(glyph_at[ch]))
    ops += b"\x00" * 6
    check(set(img[off(CHAR_OPS):off(CHAR_OPS) + len(ops) + len(stub)]) == {0xFF},
          "text shim area at %#x is not free" % CHAR_OPS)
    check(set(img[off(LAST_REQ):off(LAST_REQ) + 12]) == {0xFF}, "text state words at %#x are not free" % LAST_REQ)
    if OLDREQ_ON:
        check(set(img[off(OLD_REQ):off(OLD_REQ) + 4]) == {0xFF}, "old-request state word at %#x is not free" % OLD_REQ)
    check(set(img[off(VINFO):off(VINFO) + 8]) == {0xFF}, "vinfo state word at %#x is not free" % VINFO)
    check(set(img[off(WHEEL_PAL_DONE):off(WHEEL_PAL_DONE) + 24]) == {0xFF},
          "wheel state words at %#x are not free" % WHEEL_PAL_DONE)
    struct.pack_into("<IIIIII", img, off(WHEEL_PAL_DONE), 0, 0, 0, 0, 0, 0)

    check(TEXT_STUB + len(stub) <= GLYPH_TAIL, "text shim does not fit below %#x" % GLYPH_TAIL)
    if TEXT_ON:
        img[off(CHAR_OPS):off(CHAR_OPS) + len(ops)] = ops
        img[off(TEXT_STUB):off(TEXT_STUB) + len(stub)] = stub
        rem = bytes(glyph_data)
        for base, ln in glyph_regions:
            chunk, rem = rem[:ln], rem[ln:]
            if chunk:
                check(set(img[off(base):off(base) + len(chunk)]) == {0xFF},
                      "glyph area at %#x is not free" % base)
                img[off(base):off(base) + len(chunk)] = chunk
        check(not rem, "glyph data does not fit its windows")
    struct.pack_into("<III", img, off(LAST_REQ), 0, 0, 0)
    check(set(img[off(AUTO_OPEN):off(AUTO_OPEN) + 4]) == {0xFF},
          "auto-open state word at %#x is not free" % AUTO_OPEN)
    struct.pack_into("<I", img, off(AUTO_OPEN), 0)
    if TAKEOVER_ON:
        # SS takeover words (TAKE_MODEL/FOCUS/FLAG/ARM): runtime-written, start 0.
        check(set(img[off(TAKE_MODEL):off(TAKE_ARM) + 4]) == {0xFF},
              "SS takeover state words at %#x are not free" % TAKE_MODEL)
        struct.pack_into("<IIII", img, off(TAKE_MODEL), 0, 0, 0, 0)
    struct.pack_into("<II", img, off(VINFO), 0 if TEXT_ON or not REDRAW_ON else OSD_VINFO, 0)
    # Text colour entries start at the pre-scan defaults (the old fixed white
    # entry and the old track entry), so a draw before the first flush is sane.
    check(set(img[off(TEXT_COLOUR):off(TEXT_COLOUR) + 8]) == {0xFF},
          "text colour state words at %#x are not free" % TEXT_COLOUR)
    struct.pack_into("<I", img, off(TEXT_COLOUR), PAL_WHITE)
    if OLDREQ_SHADOW:
        # The shim may read the shadow word before the first wrapper draw
        # stages it, so it starts as a null pointer.
        struct.pack_into("<I", img, off(OLD_REQ), 0)

    if TEXT_ON:
        img[off(OSD_HOOK):off(OSD_HOOK) + 5] = b"\xDC" + struct.pack("<i", TEXT_STUB - OSD_HOOK)
        print("  text shim: %d static ops, %d glyphs, ops %#x stub %#x (%d B), vinfo %s, families labels=%d bars=%d indicator=%d"
              % (n_static, len(glyph_at), CHAR_OPS, TEXT_STUB, len(stub),
                 "legacy immediate" if VINFO_LEGACY else "live",
                 TEXT_LABELS, TEXT_BARS, TEXT_IND))
        print("  glyphs %#x+%#x+%#x (digits %#x stride %d), OSD hook %#x -> %#x"
              % (RECT_OPS, GLYPH_AREA, GLYPH_TAIL, digit_rel, DIGIT_STRIDE, OSD_HOOK, TEXT_STUB))
    else:
        print("  text shim: disabled (CP_TEXT=0), OSD hook %#x left stock, vinfo init %#x"
              % (OSD_HOOK, 0 if not REDRAW_ON else OSD_VINFO))
    if BARS_OPS:
        print("  12-sector bars (glyph ops): builder %#x (%d B), heap ops window %d B"
              " (alloc %#x/free %#x, per flush),"
              " max ops %d (window holds %d), palette dim %#x..%#x bright %#x..%#x (ARGB %#x), attach stub %#x"
              % (OPSB, len(opsb_code), OPS_BYTES, HEAP_ALLOC, HEAP_FREE,
                 12 + 2 + 1 + 12 * 2 + 12 * 5 + (4 if TEXT_IND else 0),
                 OPS_BYTES // 6 - 1,
                 DIM_ENTRIES[0], DIM_ENTRIES[-1], SECTOR_ENTRIES[0], SECTOR_ENTRIES[-1],
                 pal_argb, attach))
    else:
        print("  12-sector bars (direct): routine %#x, palette dim %#x..%#x bright %#x..%#x (ARGB %#x),"
              " selected %#x, track %#x, attach stub %#x"
              % (BARFN, DIM_ENTRIES[0], DIM_ENTRIES[-1], SECTOR_ENTRIES[0], SECTOR_ENTRIES[-1],
                 pal_argb, PAL_WHITE, PAL_TRACK, attach))
    if BARDIAG:
        print("  bar diagnostic: CP_BARDIAG=%d - the bar path emits ONE 200x100 rect at (200,150)"
              " with %s (bars and digits skipped)"
              % (BARDIAG, "palette entry 2" if BARDIAG == 2 else "the live TEXT_COLOUR entry"))

    print("  C3D post: " + ("%#x called on the request edge (guarded, camera-only)" % wheel_post
                           if wheel_post is not None else "not wired (standalone build or CP_WHEEL_POST=0)"))

    # ---- GUI C3D background sequence (CP_BGSEQ) --------------------------
    # E139 has no c3d_main START/UPDATE/END and no cmd 46: c3d_main
    # (0x60c7f1f2) handles only cmds 1/2/3, cmd 3 relays a 16-byte message to
    # the 0x9c bridge, and the bridge task 0x43 (0x60c7e8f6) runs the kind
    # protocol: cmd 0 start (posts c3d_exe cmd 1), cmd 1 update (posts the
    # kind's draw), cmd 2 end, cmd 3 pop a pending record.  The stub below
    # posts that sequence from the GUI task, one step per call, only while
    # the editor session is active and C3D is idle, with timeout-0 sends.
    bgseq = None
    BGSEQ_BYTES = None
    if BGSEQ_ON:
        # Fixed window: 0x612e4e40 is the 0x1c0-byte all-0xff run after the
        # slot-22 title stub (ends 0x612e4e36) and before the OlyApi union at
        # 0x612e5000 (full-tool tail map; every byte checked below).  The
        # pool is full (0x10 left before LAST_REQ) and the trap area has 0x3d,
        # so this documented free window is the only safe room.
        # Data block: the 16-byte bridge message, the kind block it points
        # at (kind index 3 = c3d_exe state 4, the Color Profile wheel), the
        # 2-byte wheel payload, the send descriptor and the state words.
        BG_KIND = 3
        area = BGSEQ_ADDR
        bmsg, bblk, bdat, bdsc = area, area + 0x10, area + 0x18, area + 0x1C
        bstat, bres = area + 0x24, area + 0x28
        # Every 8-bit branch stays local: the assembler silently wraps a d8
        # displacement beyond +127, so long transfers are JMP (d16/d32).
        lines = ["ADD -12,SP", "MOV d1,(0,SP)", "MOV a0,(4,SP)", "MOV a1,(8,SP)",
                 "MOV 0x%x,d0" % SESSION, "CMP 0,d0", "BNE active",
                 "CLR d0", "MOV d0,(0x%x)" % bstat, "JMP out",
                 "active:", "MOV (0x%x),d0" % bstat,
                 "CMP 0,d0", "BEQ s0", "CMP 1,d0", "BEQ s1",
                 "CMP 2,d0", "BNE s2skip", "JMP s2", "s2skip:", "JMP out",
                 # start: only when no kind is active and no layer is held
                 "s0:", "MOVBU (0x625a5bf8),d0", "CMP 0,d0", "BEQ g0", "JMP out",
                 "g0:", "MOV (0x625a5bfc),d0", "CMP 0,d0", "BEQ g1", "JMP out",
                 "g1:",
                 "CLR d0", "MOV d0,(0x%x)" % bmsg, "MOV d0,(0x%x)" % (bmsg + 4),
                 "MOV d0,(0x%x)" % (bmsg + 8),
                 "MOV 0x%x,d0" % bblk, "MOV d0,(0x%x)" % (bmsg + 12),
                 "MOV 1,d0", "MOV d0,(0x%x)" % bstat, "JMP send",
                 "s1:"]
        if BGSEQ_FULL:
            # wheel update: only after the start took (state 4, layer held)
            lines += ["MOVBU (0x625a5bf8),d0", "CMP 4,d0", "BEQ g2", "JMP out",
                      "g2:", "MOV (0x625a5bfc),d0", "CMP 0,d0", "BNE g3", "JMP out",
                      "g3:",
                      "MOV 1,d0", "MOV d0,(0x%x)" % (bmsg + 8),
                      "MOV 0x%x,d0" % bblk, "MOV d0,(0x%x)" % (bmsg + 12),
                      "MOV 2,d0", "MOV d0,(0x%x)" % bstat, "JMP send",
                      "s2:", "JMP sendend"]
        else:
            # handshake: start then end, no wheel data
            lines += ["JMP sendend", "s2:", "JMP out"]
        # end: the last step whatever the earlier sends did
        lines += ["sendend:", "MOV 2,d0", "MOV d0,(0x%x)" % (bmsg + 8),
                  "CLR d0", "MOV d0,(0x%x)" % (bmsg + 12),
                  "MOV 3,d0", "MOV d0,(0x%x)" % bstat]
        lines += ["send:",
                  # send to the 0x9c bridge with timeout 0 (never blocks)
                  "MOVHU (0x60041700),d0", "EXTH d0", "CLR d1",
                  "MOV 0x%x,a0" % bdsc,
                  "CALL 0x600514ac,[d2,d3,a2,a3],0x30",
                  "MOV d0,(0x%x)" % bres, "CMP 0,d0", "BEQ out",
                  "MOV 3,d0", "MOV d0,(0x%x)" % bstat,
                  "out:", "MOV (0,SP),d1", "MOV (4,SP),a0", "MOV (8,SP),a1",
                  "ADD 12,SP", "RET [],0"]
        code_addr = area + 0x40
        code = asm(lines, code_addr)
        # The assembler wraps an out-of-range d8 branch instead of failing;
        # decode what was emitted and refuse any branch that left the stub.
        bad, o = [], 0
        while o < len(code):
            d = mn103.decode(code, o, code_addr + o)
            if d is None:
                o += 1
                continue
            ln, txt, info = d
            t = (info or {}).get("target")
            if (t is not None and txt and txt[0] == "B"
                    and not code_addr <= t < code_addr + len(code)):
                bad.append((code_addr + o, txt))
            o += ln
        check(not bad, "background sequence branch out of range: %s"
              % " ".join("%#x %s" % b for b in bad))
        blob = (bytes(16) + struct.pack("<II", BG_KIND, bdat) + bytes(4) +
                struct.pack("<II", bmsg, 16) + bytes(8)).ljust(0x40, b"\xFF")
        total = 0x40 + len(code)
        check(area + total <= BGSEQ_END,
              "background sequence %#x+%#x exceeds its window end %#x"
              % (area, total, BGSEQ_END))
        check(set(img[off(area):off(area) + total]) == {0xFF},
              "background sequence window %#x..%#x is not free"
              % (area, area + total))
        img[off(area):off(area) + total] = blob + code
        bgseq = code_addr
        BGSEQ_BYTES = bytes(blob + code)

    # ---- wrapper draw: request staged for the draw ----------------------
    # The pending dispatcher holds the request it is drawing in a2 (and d3)
    # at the vtable[0] call 0x60e703b3, but installs it at 0x61ea04d8 only
    # after the draw returns.  The draw's own OSD work therefore sees the
    # previous screen's request, and the first INFO press after a close draws
    # nothing (later presses draw the stale previous request).  The prologue
    # installs the new request for the duration of the draw; the attach stub
    # (inside the draw, after the bar routine) puts the old one back, so no
    # GUI state outside the draw changes.
    if OLDREQ_ON:
        wdraw = relocate(0x60C84901)
        check(wdraw is not None, "wrapper draw was not lifted")
        stage_site = wdraw + 5
        stage_stock = bytes.fromhex("fca42c0a2f61")
        check(bytes(img[off(stage_site):off(stage_site) + 6]) == stage_stock,
              "wrapper draw prologue %#x has unexpected bytes %s"
              % (stage_site, bytes(img[off(stage_site):off(stage_site) + 6]).hex()))
        stage_src = (("CALL 0x%x,[],0\n" % bgseq) if bgseq is not None else "") + ("""
    CMP a2,d3
    BNE skip
    MOV a2,(0x%x)
skip:
    MOV (0x%x),d0
    JMP 0x%x
    """ % (OLD_REQ, 0x612F0A2C, wdraw + 0xb)) if OLDREQ_SHADOW else (("CALL 0x%x,[],0\n" % bgseq
        if bgseq is not None else "") + """
    CMP a2,d3
    BNE skip
    MOV (0x%x),d1
    MOV d1,(0x%x)
    MOV a2,(0x%x)
skip:
    MOV (0x%x),d0
    JMP 0x%x
    """ % (REQ_SLOT, OLD_REQ, REQ_SLOT, 0x612F0A2C, wdraw + 0xb))
        stage = trap_asm(stage_src.splitlines())
        sjmp = asm(["JMP 0x%x" % stage], stage_site)
        check(len(sjmp) == 3, "wrapper prologue jump is not 3 bytes")
        img[off(stage_site):off(stage_site) + 3] = sjmp
        img[off(stage_site) + 3:off(stage_site) + 6] = b"\xCB" * 3
        print("  wrapper prologue: %#x -> %#x (%s, staged at %#x, returns %#x)"
              % (stage_site, stage,
                 "shadow" if OLDREQ_SHADOW else "install-slot swap at 0x%x" % REQ_SLOT,
                 OLD_REQ, wdraw + 0xb))
    else:
        print("  wrapper prologue: disabled (CP_OLDREQ=0)")
    if bgseq is not None:
        print("  GUI C3D background sequence (%s): stub %#x -> bridge 0x9c, kind 3,"
              " state %#x, send timeout 0" % (BGSEQ, bgseq, bstat))
    elif BGSEQ_ON:
        print("  GUI C3D background sequence: disabled (CP_OLDREQ=0), CP_BGSEQ=%s" % BGSEQ)

    # ---- in-session redraw ----------------------------------------------
    # The stock OSD flush 0x60cfaec3 draws the whole OSD scene and ends by
    # setting the pending flag 0x61e8c2a5; the update driver 0x60cfae82 then
    # shows the buffer and toggles it.  After the editor screen settles the GUI
    # never flushes again, so the overlay is frozen.  A key the editor consumed
    # replays one OSD batch from the live editor state here (drawOsdStart ->
    # BARFN -> drawOsdEnd -> pending byte -> driver); the key stub calls it.
    redraw_code = (asm(("""
    ADD -0x40,SP
    MOV d0,(0,SP)
    MOV d1,(4,SP)
    MOV d2,(8,SP)
    MOV d3,(12,SP)
    MOV a0,(16,SP)
    MOV a1,(20,SP)
    MOV a2,(24,SP)
    MOV a3,(28,SP)
    MOV (0x%x),d0
    CMP 0,d0
    BEQ redraw_bad
    MOV (0x%x),a0
    CMP 0,a0
    BNE redraw_req_ok
    MOV (0x%x),a0
    CMP 0,a0
    BEQ redraw_bad
    MOV a0,(0x%x)
redraw_req_ok:
    MOV (a0),a0
    CMP 0,a0
    BEQ redraw_bad
    MOV (0x64,a0),d0
    CMP 0x13b2,d0
    BEQ redraw_ok
redraw_bad:
    JMP rret
redraw_ok:
    # Hidden layer-1 buffer for the current double-buffer index.
    MOV (0x61e8c2a4),d1
    AND 3,d1
    XOR 2,d1
    ASL2 d1
    ASL2 d1
    MOV d1,a1
    MOV 0x621f011c,a0
    ADD a1,a0
    MOV a0,(0x%x)
    MOV a0,(0x%x)
    CALL 0x%x,[d2,d3,a2,a3],0
    CALL 0x%x,[],4
    CALL 0x%x,[],0
    MOV 0x%x,a2
redraw_labels:
    MOVHU (4,a2),d0
    MOV d0,a3
    CMP 0,a3
    BEQ redraw_labels_done
    MOVHU (0,a2),d2
    MOVHU (2,a2),d3
    ADD 0x%x,a3
    MOV (0x%x),a0
    CALL 0x%x,[d2,d3,a2,a3],0
    ADD 6,a2
    JMP redraw_labels
redraw_labels_done:
    CALL 0x%x,[d2,d3,a2,a3],0x24
    CALL 0x%x,[],4
    MOV (0x%x),d0
    LSR 4,d0
    ADD 0xf,d0
    AND 3,d0
    OR 0x100,d0
    MOVHU d0,(0x61e8c2a4)
redraw_commit:
    CLR d0
    CALL 0x%x,[d2,a2],92
rret:
    MOV (0,SP),d0
    MOV (4,SP),d1
    MOV (8,SP),d2
    MOV (12,SP),d3
    MOV (16,SP),a0
    MOV (20,SP),a1
    MOV (24,SP),a2
    MOV (28,SP),a3
    ADD 0x40,SP
    RET [],0
    """ % (SESSION, OUR_REQ, REQ_SLOT, OUR_REQ, VINFO, DEST_VINFO,
           CLEAR_CODE, 0x60844C49, BG_CLEAR_CODE, CHAR_OPS, GLYPH_BASE, VINFO, glyphfn,
           BARS_CODE, 0x60844CBE, VINFO, 0x60CFB921)).splitlines(), REDRAW_CODE)
         if REDRAW_ON else 0)
    if REDRAW_ON:
        check(set(img[off(REDRAW_CODE):off(REDRAW_CODE) + len(redraw_code)]) == {0xFF},
              "redraw routine area %#x is not free" % REDRAW_CODE)
        img[off(REDRAW_CODE):off(REDRAW_CODE) + len(redraw_code)] = redraw_code
        bg_clear_code = asm(("""
    ADD -92,SP
    MOV 0x300,d0
    MOV d0,(4,SP)
    MOV 0x7f,d0
    MOV d0,(8,SP)
    MOV 2,d0
    MOV d0,(12,SP)
    CLR d0
    CLR d1
    MOV 0x480,a1
    MOV (0x%x),a0
    CALL 0x%x,[d2,d3,a2,a3],92
    ADD 92,SP
    RET [],0
    """ % (VINFO, OSD_RECT)).splitlines(), BG_CLEAR_CODE)
        check(set(img[off(BG_CLEAR_CODE):off(BG_CLEAR_CODE) + len(bg_clear_code)]) == {0xFF},
              "background clear routine area %#x is not free" % BG_CLEAR_CODE)
        img[off(BG_CLEAR_CODE):off(BG_CLEAR_CODE) + len(bg_clear_code)] = bg_clear_code
        redraw = REDRAW_CODE
    else:
        redraw = 0

    # ---- key dispatch into the lifted editor (combined build) ------------
    # The hook keeps the stock CALL's 7-byte shape and return frame, so the
    # stub is a drop-in callee: SP points at the caller's 0x30-byte argument
    # block, the return address 0x60ce5a37 is at SP+0x30 and d2/d3/a2/a3 are
    # saved at SP+0x20..SP+0x30.  The stub first performs the four argument
    # stores the stock callee starts with, then decides.  Consumed events call
    # the screen object's vtable[0] (the same call 0x60e7080f makes at
    # 0x60e708f8 for the SCP path) and RET with the stock frame; everything
    # else reloads a0/d0 and jumps to the stock entry, which re-stores the
    # argument words and RETs to 0x60ce5a37 itself (d1/a1 are never touched
    # by the stub, the press/parity test uses d2, which the stock RET
    # restores from the CALL's saved-register area).
    if shared is not None and KEY_DISPATCH_ON:
        stock = bytes(img[off(KEY_HOOK):off(KEY_HOOK) + len(KEY_HOOK_STOCK)])
        check(stock == KEY_HOOK_STOCK,
              "key dispatch site %#x has unexpected bytes %s" % (KEY_HOOK, stock.hex()))
        if TAKEOVER_ON:
            # SS takeover (see the SS_MODEL/TAKE_* comment at the state words):
            # the stub only decides which of TAKE/REST to call and then always
            # replays to the stock dispatcher, so press and release reach the
            # editor through the same 0x60e7080f path a stock direct-mode
            # screen uses - never mixed with the direct forward.
            take = asm(("""
    ADD -8,SP
    MOV d1,(0,SP)
    MOV a1,(4,SP)
    MOV (0x%x),d0
    CMP 0,d0
    BEQ tdone
    MOV (0x%x),d1
    CMP 0,d1
    BNE tset
tstart:
    MOV (0x%x),d0
    MOV d0,(0x%x)
    MOV (0x%x),d0
    MOV d0,(0x%x)
    MOV 1,d0
    MOV d0,(0x%x)
tset:
    MOV (0x%x),d0
    MOV d0,(0x%x)
    MOV 2,d0
    MOVBU d0,(0x%x)
    MOVBU d0,(0x%x)
    BRA tdone
tabandon:
    CLR d0
    MOV d0,(0x%x)
tdone:
    MOV (0,SP),d1
    MOV (4,SP),a1
    ADD 8,SP
    RET [],0
    """ % (TAKE_ARM, TAKE_FLAG, SS_MODEL, TAKE_MODEL, SS_FOCUS, TAKE_FOCUS,
           TAKE_FLAG, OUR_REQ, SS_FOCUS, SS_MODEL, SS_MODEL + 1, TAKE_ARM)).splitlines(), TAKE_CODE)
            rest = asm(("""
    ADD -8,SP
    MOV d1,(0,SP)
    MOV a1,(4,SP)
    MOV (0x%x),d0
    CMP 0,d0
    BEQ rclear
    MOV (0x%x),d0
    EXTHU d0
    CMP 0x202,d0
    BNE rabandon
    MOV (0x%x),d0
    MOV (0x%x),d1
    CMP d1,d0
    BNE rabandon
    MOV (0x%x),d0
    MOV d0,(0x%x)
    MOV (0x%x),d0
    MOVBU d0,(0x%x)
    LSR 8,d0
    MOVBU d0,(0x%x)
rabandon:
    CLR d0
    MOV d0,(0x%x)
rclear:
    CLR d0
    MOV d0,(0x%x)
    MOV d0,(0x%x)
    MOV d0,(0x%x)
    MOV d0,(0x%x)
    MOV d0,(0x%x)
    MOV d0,(0x%x)
    MOV (0,SP),d1
    MOV (4,SP),a1
    ADD 8,SP
    RET [],0
    """ % (TAKE_FLAG, SS_MODEL, SS_FOCUS, OUR_REQ, TAKE_FOCUS, SS_FOCUS,
           TAKE_MODEL, SS_MODEL, SS_MODEL + 1, TAKE_FLAG, TAKE_ARM,
           SESSION, OLD_REQ, LAST_REQ, ATTACHED, OUR_REQ)).splitlines(), TAKE_CODE + len(take))
            check(set(img[off(TAKE_CODE):off(TAKE_CODE) + len(take) + len(rest)]) == {0xFF},
                  "takeover routine area %#x..%#x is not free"
                  % (TAKE_CODE, TAKE_CODE + len(take) + len(rest)))
            check(TAKE_CODE + len(take) + len(rest) <= RESERVED[0],
                  "takeover routines reach the reserved area %#x" % RESERVED[0])
            img[off(TAKE_CODE):off(TAKE_CODE) + len(take)] = take
            img[off(TAKE_CODE) + len(take):off(TAKE_CODE) + len(take) + len(rest)] = rest
            pal_key_code = ("    CALL 0x%x,[d2,d3,a2,a3],0\n" % PAL_CODE
                             if LEAN_BARS else "")
            key_src = """
    MOV d0,(16,SP)
    MOV a0,(8,SP)
    MOV (@SESSION@),d0
    CMP 0,d0
    BNE key_session
    JMP mayberest
key_session:
    MOV (@OUR_REQ@),a0
    CMP 0,a0
    BEQ key_try_slot
    MOV (a0),a0
    CMP 0,a0
    BEQ key_try_slot
    MOV (0x64,a0),d0
    CMP 0x13b2,d0
    BEQ key_gate_ok
key_try_slot:
    MOV (@REQ_SLOT@),a0
    CMP 0,a0
    BNE key_slot_ok
    JMP mayberest
key_slot_ok:
    MOV (a0),a0
    MOV (0x64,a0),d0
    CMP 0x13b2,d0
    BEQ key_gate_ok
    JMP key_gate_fail
key_gate_ok:
    MOV (16,SP),d0
    CMP.W 0x900e,d0
    BNE key_not_menu
    JMP menu
key_not_menu:
    CMP.W 0x9000,d0
    BNE key_not_s1
    JMP close
key_not_s1:
    CMP.W 0x9014,d0
    BNE key_not_info
    JMP close
key_not_info:
    CMP.W 0x971e,d0
    BNE key_not_half
    JMP close
key_not_half:
    CMP.W 0x9004,d0
    BCC key_range
    JMP replay
key_range:
    CMP.W 0x900c,d0
    BLS edit
    CMP.W 0x9031,d0
    BEQ edit
    CMP.W 0x9032,d0
    BEQ edit
    JMP.W replay
edit:
    CALL @TAKE@,[],0
    MOV d1,(12,SP)
    MOV a1,(20,SP)
    # Swap UP/DOWN so UP increases and DOWN decreases the selected value.
    MOV (16,SP),d0
    CMP.W 0x9004,d0
    BNE edit_not_up
    MOV.W 0x9006,d0
    MOV d0,(16,SP)
    BRA edit_pal
edit_not_up:
    CMP.W 0x9006,d0
    BNE edit_pal
    MOV.W 0x9004,d0
    MOV d0,(16,SP)
edit_pal:
    # Clamp the selected channel at -5 / +5: drop the key at the limit instead
    # of letting PEN-F wrap to the opposite end.
    MOVHU (0x7a,a0),d0
    CMP 12,d0
    BLS clamp_selok
    CLR d0
clamp_selok:
    ADD d0,d0
    ADD d0,d0
    MOV a0,a3
    ADD 0x7c,a3
    MOV d0,a1
    ADD a1,a3
    MOV (a3),a3
    CMP 0,a3
    BEQ clamp_ok
    MOVHU (0x58,a3),d0
    MOVHU (0x5a,a3),d1
    CMP 0,d0
    BEQ clamp_nolist
    MOV (0x64,a3),a3
    MOV d1,d0
    ADD d0,d0
    ADD d0,d0
    MOV d0,a1
    ADD a1,a3
    MOV (a3),d0
    BRA clamp_have
clamp_nolist:
    MOV d1,d0
clamp_have:
    MOV (16,SP),d1
    CMP.W 0x9006,d1
    BNE clamp_chk_dec
    CMP.W 5,d0
    BLT clamp_ok
    JMP.W clamp_block
clamp_chk_dec:
    CMP.W 0x9004,d1
    BNE clamp_ok
    CMP.W -5,d0
    BGT clamp_ok
clamp_block:
    MOV.W 0x9015,d0
    MOV d0,(16,SP)
clamp_ok:
@PALKEY@    MOV (12,SP),d1
    MOV (20,SP),a1
    JMP.W replay
close:
    CALL @CLEAR@,[d2,d3,a2,a3],0
    MOV (16,SP),d0
    CMP.W 0x9000,d0
    BEQ close_ready
    MOV.W 0x9000,d0
    MOV d0,(16,SP)
close_ready:
    CALL @REST@,[],0
    JMP.W replay
menu:
    CALL @CLEAR@,[d2,d3,a2,a3],0
    CALL @REST@,[],0
    JMP.W replay
key_gate_fail:
    JMP mayberest
mayberest:
    CALL @REST@,[],0
replay:
    MOV (8,SP),a0
    MOV (16,SP),d0
    JMP @REPLAY@
"""
            for a, b in (("@SESSION@", "0x%x" % SESSION), ("@REQ_SLOT@", "0x%x" % REQ_SLOT), ("@OUR_REQ@", "0x%x" % OUR_REQ),
                         ("@TAKE@", "0x%x" % TAKE_CODE), ("@REST@", "0x%x" % (TAKE_CODE + len(take))),
                         ("@CLEAR@", "0x%x" % CLEAR_CODE), ("@REPLAY@", "0x%x" % KEY_REPLAY),
                         ("@SSMODEL@", "%x" % SS_MODEL),
                         ("@LAST_REQ@", "0x%x" % LAST_REQ), ("@OLD_REQ@", "0x%x" % OLD_REQ),
                         ("@ATTACHED@", "0x%x" % ATTACHED),
                         ("@PALKEY@", pal_key_code),
                         ("@EVENT@", "0x%x" % EVENT_CODE), ("@RESOLVE@", "0x%x" % RESOLVE_CODE)):
                key_src = key_src.replace(a, b)
            key_stub = asm(key_src.splitlines(), KEY_DISPATCH)
            check(KEY_DISPATCH + len(key_stub) <= KEY_DISPATCH_END,
                  "key dispatch stub (%d B) does not fit before %#x"
                  % (len(key_stub), KEY_DISPATCH_END))
            check(set(img[off(KEY_DISPATCH):off(KEY_DISPATCH) + len(key_stub)]) == {0xFF},
                  "key dispatch stub area %#x is not free" % KEY_DISPATCH)
            print("  SS takeover: model %#x focus %#x, TAKE %#x REST %#x (ARM at entry %#x)"
                  % (SS_MODEL, SS_FOCUS, TAKE_CODE, TAKE_CODE + len(take), TAKE_ARM))
            if POSTOPEN:
                # Post-INFO opener: after the stock SCP INFO handler has built and
                # installed the request (INFO_ARM), take over the SS state and
                # deliver a zero-detent dial event under SS_REC so the stock redraw
                # paints the bars on the same INFO press.  Runs after the stock
                # event processor returns, before the state word is resolved.
                post_src = """
        MOV.W (396,SP),d0
        MOV (0x%x),a0
        CMP 0,a0
        BNE post_do
        JMP post_replay
    post_do:
        CLR d0
        MOV d0,(0x%x)
        ADD -12,SP
        MOV d1,(4,SP)
        MOV a1,(8,SP)
        CALL 0x%x,[],0
        MOV 1,d0
        MOV d0,(0x%x)
        MOV (4,SP),d1
        MOV (8,SP),a1
        ADD 12,SP
        MOV.W (396,SP),d0
    post_replay:
        CMP.W 63599,d0
        JMP 0x60CE5A41
        """ % (INFO_ARM, INFO_ARM, TAKE_CODE, REPLAY_ARM)
                post_code = asm(post_src.splitlines(), POST_STUB)
                check(POST_STUB + len(post_code) <= POST_STUB_END,
                      "post-event routine (%d B) does not fit before %#x"
                      % (len(post_code), POST_STUB_END))
                check(set(img[off(POST_STUB):off(POST_STUB) + len(post_code)]) == {0xFF},
                      "post-event routine area %#x is not free" % POST_STUB)
                img[off(POST_STUB):off(POST_STUB) + len(post_code)] = post_code
                old_post = bytes.fromhex("fab48c01fc")
                check(bytes(img[off(0x60CE5A37):off(0x60CE5A37) + 5]) == old_post,
                      "post-event hook site differs from stock")
                jmp = asm(["JMP 0x%x" % POST_STUB], 0x60CE5A37)
                check(len(jmp) == 5, "post-event jump is not 5 bytes")
                img[off(0x60CE5A37):off(0x60CE5A37) + 5] = jmp
                print("  post-INFO open: hook 0x60ce5a37 -> %#x (%d B), arm %#x"
                      % (POST_STUB, len(post_code), INFO_ARM))
        else:
            if POSTOPEN:
                post_src = """
        MOV.W (396,SP),d0
        MOV (@INFO@),a0
        CMP 0,a0
        BEQ post_replay
        CLR d0
        MOV d0,(@INFO@)
        MOV 1,d0
        MOV d0,(@ARM@)
    post_replay:
        MOV.W (396,SP),d0
        CMP.W 63599,d0
        JMP 0x60CE5A41
        """
                post_src = (post_src.replace("@INFO@", "0x%x" % INFO_ARM)
                            .replace("@ARM@", "0x%x" % DRAW_ARM))
                post_code = asm(post_src.splitlines(), POST_STUB)
                check(len(post_code) <= 0x80,
                      "post-event routine (%d B) does not exceed 0x80" % len(post_code))
                deferred_code = asm(("""
        MOV (0x%x),d0
        CMP 0,d0
        BEQ auto_done
        CLR d0
        MOV d0,(0x%x)
        MOV d0,(0x%x)
        CALL 0x%x,[],0
        MOV 1,d0
        MOV d0,(0x%x)
    auto_done:
        MOV (0x%x),d0
        CMP 0,d0
        BEQ no_draw
        CLR d0
        MOV d0,(0x%x)
        ADD -32,SP
        MOV d1,(4,SP)
        MOV d2,(8,SP)
        MOV d3,(12,SP)
        MOV a0,(16,SP)
        MOV a1,(20,SP)
        MOV a2,(24,SP)
        MOV a3,(28,SP)
        CALL 0x%x,[],0
        CALL 0x%x,[],0
        MOV (4,SP),d1
        MOV (8,SP),d2
        MOV (12,SP),d3
        MOV (16,SP),a0
        MOV (20,SP),a1
        MOV (24,SP),a2
        MOV (28,SP),a3
        ADD 32,SP
    no_draw:
        MOV (0x61e8bee0),d0
        JMP 0x60ce5a7e
        """ % (AUTO_OPEN, AUTO_OPEN, WHEEL_PAL_DONE, 0x612E4F00, DRAW_ARM, DRAW_ARM, DRAW_ARM, PAL_CODE, redraw)).splitlines(), POST_STUB + 0x40)
                check(POST_STUB + len(post_code) <= POST_STUB + 0x40,
                      "post-event routine overlaps the deferred draw")
                check(POST_STUB + 0x40 + len(deferred_code) <= POST_STUB_END,
                      "deferred draw does not fit")
                check(set(img[off(POST_STUB):off(POST_STUB_END)]) == {0xFF},
                      "post-event routine area %#x is not free" % POST_STUB)
                img[off(POST_STUB):off(POST_STUB) + len(post_code)] = post_code
                img[off(POST_STUB) + 0x40:off(POST_STUB) + 0x40 + len(deferred_code)] = deferred_code
                draw_site = 0x60CE5A78
                draw_stock = bytes.fromhex("fca4e0bee861")
                check(bytes(img[off(draw_site):off(draw_site) + len(draw_stock)]) == draw_stock,
                      "deferred draw site differs from stock")
                jmp_draw = asm(["JMP 0x%x" % (POST_STUB + 0x40)], draw_site)
                check(len(jmp_draw) == 5, "deferred draw jump is not 5 bytes")
                img[off(draw_site):off(draw_site) + 5] = jmp_draw
                img[off(draw_site) + 5:off(draw_site) + len(draw_stock)] = b"\xcb"
                old_post = bytes.fromhex("fab48c01fc")
                check(bytes(img[off(0x60CE5A37):off(0x60CE5A37) + 5]) == old_post,
                      "post-event hook site differs from stock")
                jmp = asm(["JMP 0x%x" % POST_STUB], 0x60CE5A37)
                img[off(0x60CE5A37):off(0x60CE5A37) + 5] = jmp
                print("  post-INFO open (no takeover): 0x60ce5a37 -> %#x (%d B), deferred draw %#x"
                      % (POST_STUB, len(post_code), POST_STUB + 0x40))

            dial = """
        MOVHU (0x7a,a0),d2
        CMP 0,a1
        BEQ consume
        BLT dial_next
        CMP 0,d2
        BEQ dial_leave
        BRA consume
    dial_next:
        CMP 11,d2
        BCS consume
    dial_leave:
        JMP.W fwd_done
    """ if FWD_COALESCE else "    BRA consume\n"
            key_src = """
        MOV d0,(16,SP)
        MOV a0,(8,SP)
        MOV d1,(12,SP)
        MOV a1,(20,SP)
        MOVBU (0x6233adb0),d0
        CMP 4,d0
        BEQ key_state_ok
    key_state_bad:
        CLR d0
        MOV d0,(@SESSION@)
        MOV d0,(@OUR_REQ@)
        MOV d0,(@INFOARM@)
        MOV d0,(@DRAWARM@)
        JMP.W replay_restore
    key_state_ok:
        MOV (@SESSION@),d0
        CMP 0,d0
        BNE key_has_session
        JMP.W replay_restore
    key_has_session:
        MOV (@OUR_REQ@),a0
        CMP 0,a0
        BNE check_obj
        MOV (@REQ_SLOT@),a0
        CMP 0,a0
        BNE check_obj
        JMP.W replay_restore
    check_obj:
        MOV (a0),a0
        MOV (0x64,a0),d0
        CMP 0x13b2,d0
        BEQ key_req_ok
        JMP.W replay_restore
    key_req_ok:
        MOV (16,SP),d0
        CMP.W 0x900e,d0
        BEQ exit_clean
        CMP.W 0x9014,d0
        BEQ exit_clean
        CMP.W 0x9000,d0
        BEQ exit_clean
        CMP.W 0x971e,d0
        BEQ exit_clean
        CMP.W 0x9004,d0
        BCC key_ge_9004
        JMP.W replay_restore
    key_ge_9004:
        CMP.W 0x900c,d0
        BLS even
        CMP.W 0x9031,d0
        BEQ dial
        CMP.W 0x9032,d0
        BEQ dial
        JMP.W replay_restore
    exit_clean:
        CLR d0
        MOV d0,(@SESSION@)
        MOV d0,(@OUR_REQ@)
        CALL @CLEAR@,[d2,d3,a2,a3],0
        CLR d0
        CALL 0x60cfb921,[d2,a2],92
        MOV 0x231,d0
        MOV 0x65,d1
        CALL 0x60ed582d,[d2,d3],12
        MOV 0x231,d0
        CALL 0x60ed5854,[d2],8
        MOV (16,SP),d0
        CMP.W 0x9014,d0
        BNE no_exit_guard
        MOV 1,d0
        MOV d0,(@GUARD@)
    no_exit_guard:
        JMP.W replay_restore
    even:
        MOV d0,d2
        AND 1,d2
        BEQ consume
        JMP.W replay_restore
    dial:
        %s
    consume:
        MOV (16,SP),d0
        CMP.W 0x9004,d0
        BNE chk_down
        MOV.W 0x9006,d0
        MOV d0,(16,SP)
        BRA chk_clamp
    chk_down:
        CMP.W 0x9006,d0
        BNE do_call
        MOV.W 0x9004,d0
        MOV d0,(16,SP)
    chk_clamp:
        MOVHU (0x7a,a0),d0
        CMP 12,d0
        BLS clamp_selok
        CLR d0
    clamp_selok:
        ADD d0,d0
        ADD d0,d0
        MOV a0,a3
        ADD 0x7c,a3
        MOV d0,a1
        ADD a1,a3
        MOV (a3),a3
        CMP 0,a3
        BEQ do_call
        MOVHU (0x58,a3),d0
        MOVHU (0x5a,a3),d1
        CMP 0,d0
        BEQ clamp_nolist
        MOV (0x64,a3),a3
        MOV d1,d0
        ADD d0,d0
        ADD d0,d0
        MOV d0,a1
        ADD a1,a3
        MOV (a3),d0
        BRA clamp_have
    clamp_nolist:
        MOV d1,d0
    clamp_have:
        MOV (16,SP),d1
        CMP.W 0x9006,d1
        BNE clamp_chk_dec
        CMP.W 5,d0
        BLT do_call
        BRA fwd_done
    clamp_chk_dec:
        CMP.W 0x9004,d1
        BNE do_call
        CMP.W -5,d0
        BGT do_call
        BRA fwd_done
    do_call:
        MOV (16,SP),d0
        MOV (12,SP),d1
        MOV (20,SP),a1
        MOV a1,d1
        MOV (a0),a1
        MOV (a1),a1
        CALLS (a1)
        ADD -4,SP
        CALL @REDRAW@,[],0
        ADD 4,SP
    fwd_done:
        MOV (12,SP),d1
        MOV (20,SP),a1
        RET [d2,d3,a2,a3],0x30
    replay_restore:
        MOV (12,SP),d1
        MOV (20,SP),a1
    replay:
        MOV (8,SP),a0
        MOV (16,SP),d0
        JMP @REPLAY@
        """
            for a, b in (("@SESSION@", "0x%x" % SESSION),
                         ("@OUR_REQ@", "0x%x" % OUR_REQ),
                         ("@REQ_SLOT@", "0x%x" % REQ_SLOT),
                         ("@INFOARM@", "0x%x" % INFO_ARM),
                         ("@DRAWARM@", "0x%x" % DRAW_ARM),
                         ("@CLEAR@", "0x%x" % CLEAR_CODE),
                         ("@PAL@", "0x%x" % PAL_CODE),
                         ("@REDRAW@", "0x%x" % redraw),
                         ("@GUARD@", "0x%x" % CLEAR_FLAG),
                         ("@REPLAY@", "0x%x" % KEY_REPLAY)):
                key_src = key_src.replace(a, b)
            key_src = key_src.replace("        %s\n    consume:", "        " + dial + "    consume:")
            key_stub = asm(key_src.splitlines(), KEY_DISPATCH)
            check(KEY_DISPATCH + len(key_stub) <= KEY_DISPATCH_END,
                  "key dispatch stub %#x..%#x (%d B) exceeds its reserved window %#x..%#x"
                  % (KEY_DISPATCH, KEY_DISPATCH + len(key_stub), len(key_stub), KEY_DISPATCH, KEY_DISPATCH_END))
            check(set(img[off(KEY_DISPATCH):off(KEY_DISPATCH_END)]) == {0xFF},
                  "key dispatch window %#x is not free" % KEY_DISPATCH)
            img[off(KEY_DISPATCH):off(KEY_DISPATCH) + len(key_stub)] = key_stub
            hook = asm(["CALL 0x%x,[d2,d3,a2,a3],0x30" % KEY_DISPATCH], KEY_HOOK)
            check(len(hook) == len(KEY_HOOK_STOCK), "key dispatch call is not 7 bytes")
            img[off(KEY_HOOK):off(KEY_HOOK) + len(hook)] = hook
            print("  key dispatch (direct): %#x -> %#x (%d B, window %#x..%#x), replay %#x"
                  % (KEY_HOOK, KEY_DISPATCH, len(key_stub), KEY_DISPATCH, KEY_DISPATCH_END, KEY_REPLAY))

    # ---- C3D CPU-0 bridge start ------------------------------------------
    # The two bridge tasks are created at boot but never activated, so the
    # 0x9c mailbox has no receiver.  Calling act_tsk on them from this boot
    # site makes the mailbox chain completable.  The mailbox create functions
    # (0x60c7e8a7 for 0x9c, 0x60c7c5e5 for 0xa0) are deliberately NOT called:
    # they run in the boot init at 0x601b1d51..6d, before any GUI task, and
    # 0x60c7e8a7 is not idempotent beyond the ignored acre error (it resets
    # C3D state at 0x621f27c4.. and calls 0x60c7be81 after the create), so a
    # second call could break a live C3D.  Task 0x58 is a GUI task (task table
    # 0x60039508), started long after that init.
    if START_BRIDGE:
        raw = bytes(img[off(BRIDGE_HOOK):off(BRIDGE_HOOK) + len(BRIDGE_HOOK_STOCK)])
        check(raw == BRIDGE_HOOK_STOCK,
              "bridge hook site %#x has unexpected bytes %s" % (BRIDGE_HOOK, raw.hex()))
        blines = ["MOVM [d2,d3,a2,a3],(SP)"]
        for tid in BRIDGE_TASKS:
            # act_tsk's RET is [d2,d3,a2],0x10: every call needs that frame and
            # 16 bytes of argument space above it (content unread, d0 = id).
            blines += ["ADD -16,SP", "MOV %#x,d0" % tid,
                       "CALL 0x60030727,[d2,d3,a2],0x10"]
        blines += ["MOVM (SP),[d2,d3,a2,a3]",
                   "MOVHU (0x60041248),d0", "EXTH d0",
                   "CALL 0x60030727,[d2,d3,a2],0x10",
                   "JMP 0x%x" % BRIDGE_CONT]
        bridge = asm(blines, BRIDGE_STUB)
        check(BRIDGE_STUB + len(bridge) <= BRIDGE_STUB_END,
              "bridge stub %#x..%#x exceeds its window %#x..%#x"
              % (BRIDGE_STUB, BRIDGE_STUB + len(bridge), BRIDGE_STUB, BRIDGE_STUB_END))
        check(set(img[off(BRIDGE_STUB):off(BRIDGE_STUB_END)]) == {0xFF},
              "bridge stub window %#x is not free" % BRIDGE_STUB)
        img[off(BRIDGE_STUB):off(BRIDGE_STUB) + len(bridge)] = bridge
        j = asm(["JMP 0x%x" % BRIDGE_STUB], BRIDGE_HOOK)
        check(len(j) == 5, "bridge hook jump is not 5 bytes")
        img[off(BRIDGE_HOOK):off(BRIDGE_HOOK) + len(j)] = j
        print("  C3D bridge start: hook %#x -> %#x (%d B), act_tsk %s, replay act_tsk(*(0x60041248))"
              % (BRIDGE_HOOK, BRIDGE_STUB, len(bridge),
                 " ".join("%#x" % t for t in BRIDGE_TASKS)))
    else:
        print("  C3D bridge start: disabled (CP_START_BRIDGE=0), hook %#x left stock" % BRIDGE_HOOK)

    # ---- final placement checks -----------------------------------------
    if shared is None:
        check(pool_base >= OAPI_BASE + 0x200 or pool_base + len(pool) <= OAPI_BASE,
              "trap pool overlaps the OlyApi area")
        check(set(img[off(OAPI_BASE):off(OAPI_BASE) + len(oapi)]) == {0xFF}, "OlyApi stub area is not free")
        img[off(OAPI_BASE):off(OAPI_BASE) + len(oapi)] = oapi
    else:
        check(trap_base + len(trap_pool) <= OAPI_BASE + 0x200,
              "trap pool does not fit the shared OlyApi area (%#x..%#x > %#x)"
              % (trap_base, trap_base + len(trap_pool), OAPI_BASE + 0x200))
        check(set(img[off(trap_base):off(trap_base) + len(trap_pool)]) == {0xFF}, "trap pool area is not free")
        img[off(trap_base):off(trap_base) + len(trap_pool)] = trap_pool
    check(set(img[off(pool_base):off(pool_base) + len(pool)]) == {0xFF}, "trap pool area is not free")
    check(pool_base + len(pool) <= LAST_REQ, "trap/bar pool reaches the state words at %#x" % LAST_REQ)
    img[off(pool_base):off(pool_base) + len(pool)] = pool
    check(set(img[off(TRAMP_ADDR):off(TRAMP_ADDR) + TRAMP_LEN]) == {0xFF}, "trampoline area is not free")
    img[off(TRAMP_ADDR):off(TRAMP_ADDR) + len(tramp)] = tramp
    for src, site, stub, stock in div_sites:
        raw = bytes(img[off(site):off(site) + 4])
        check(raw == bytes.fromhex(stock),
              "DIV site %#x has unexpected bytes %s" % (src, raw.hex()))
        j = asm(["JMP 0x%x" % stub], site)
        check(len(j) == 3, "DIV site jump is not 3 bytes")
        img[off(site):off(site) + 3] = j
    print("  guarded DIV: " + " ".join("%#x->%#x" % (s, st) for s, _, st, _ in div_sites))

    print("  code regions: " + " ".join("%#x:%#x->%#x" % r for r in regions[:len(CODE_REGIONS)]))
    print("  data regions: " + " ".join("%#x:%#x->%#x" % r for r in regions[len(CODE_REGIONS):]))
    print("  scratch: " + " ".join("%#x->%#x" % (s, scratch[s]) for s, _ in SCRATCH_RANGES))
    print("  fake parent %#x (%#x), setter shim %#x, retf stub %#x"
          % (fake_parent, FAKE_PARENT_LEN, shim_setter, retf_stub))
    print("  trap pool %#x..%#x (%d stubs), OlyApi stubs %#x..%#x"
          % (pool_base, pool_base + len(pool), len(traps), OAPI_BASE, OAPI_BASE + len(oapi)))
    print("  trap targets: " + " ".join(
        "%#x@%#x" % (k[0], v) for k, v in traps.items() if k[0] != "plain"))
    print("  registry hook: table %#x (%d entries), bound 0x87->0x8a" % (HOOK_TABLE, 0x87 + 3))
    print("  decode coverage: " + " ".join("%#x %d bytes/%#x" % (k, v[1], v[2]) for k, v in coverage.items()))
    print("  unmapped call targets: " + (" ".join("%#x" % x for x in sorted(unmapped)) or "none"))
    print("  unmapped data pointers: " + (" ".join("%#x" % x for x in sorted(unmapped_data)) or "none"))
    print("  short d16 trampolines: " + (" ".join("%#x->%#x" % x for x in short) or "none"))
    print("  entries: container %#x widget %#x class58 %#x draw %#x"
          % (relocate(0x60CB7925), relocate(0x60C9223C), relocate(0x60C84664), relocate(0x60C922D2)))
    # The entry stub (patch_profile_entry.py) needs the container entry points:
    # the wrapper alone never constructs its screen parts (the PEN-F GUI builds
    # the container as the screen's part and the container ctor asks class 0x13).
    info = {"container_factory": relocate(0x60CB7925),
            "container_draw": relocate(0x60CB7721),
            "widget_factory": relocate(0x60C9223C),
            "take": TAKE_CODE if TAKEOVER_ON else None,
            "our_req": OUR_REQ,
            "info_arm": INFO_ARM if POSTOPEN else None,
            "builder": relocate(0x60CD0225),
            "builder_init": relocate(0x60CD1367),
            "fake_parent": fake_parent,
            "wheel_post": wheel_post}
    # Late stages write other windows of blob B; re-read the background
    # sequence so an overlap fails the build instead of shipping stubs that
    # are overwritten at runtime.
    if BGSEQ_BYTES is not None:
        check(bytes(img[off(BGSEQ_ADDR):off(BGSEQ_ADDR) + len(BGSEQ_BYTES)]) == BGSEQ_BYTES,
              "background sequence at %#x was overwritten by a later stage" % BGSEQ_ADDR)
        print("  background sequence verified at %#x (%d bytes)" % (BGSEQ_ADDR, len(BGSEQ_BYTES)))
    return modcore.rebuild_main(main, bytes(img)), info


def main(argv):
    if len(argv) < 3 or "--donor" not in argv:
        print(__doc__)
        return 1
    src, dst = argv[0], argv[1]
    stock = olyfw.read(src)
    modcore.verify_stock(stock)
    blocks = olyfw.unpack_blocks(stock)
    check(all(b["stored"] == b["calc"] for b in blocks), "input has a bad block checksum")
    donor_fw = olyfw.read(argv[argv.index("--donor") + 1])
    dblocks = olyfw.unpack_blocks(donor_fw)
    check(all(b["stored"] == b["calc"] for b in dblocks), "donor has a bad block checksum")
    check(dblocks[0]["info"]["model"] == 0x1220 and dblocks[0]["info"]["version"] == 0x3101,
          "donor is not the PEN-F 3.1 firmware")
    plains = [b["plain"] for b in blocks]
    plains[0], _ = patch_host(plains[0], (dblocks[0]["plain"], dblocks[1]["plain"]))
    ver = int(argv[argv.index("--version") + 1], 0) if "--version" in argv else None
    out = bytearray()
    for i, b in enumerate(blocks):
        head, tail = bytearray(b["head"]), bytearray(b["tail"])
        if i == 0 and ver is not None:
            struct.pack_into("<H", head, 16, ver)
            struct.pack_into("<H", tail, 16, ver)
        out += olyfw.build_block(bytes(head), plains[i], bytes(tail))
    check(len(out) == len(stock), "size changed")
    with open(dst, "wb") as fh:
        fh.write(out)
    again = olyfw.unpack_blocks(open(dst, "rb").read())
    check(all(b["stored"] == b["calc"] for b in again), "output checksum check failed")
    print("wrote %s  sha256 %s  version %#06x" % (dst, hashlib.sha256(out).hexdigest(),
                                                  struct.unpack_from("<H", again[0]["head"], 16)[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
