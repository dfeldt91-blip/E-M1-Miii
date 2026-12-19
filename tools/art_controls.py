#!/usr/bin/env python3
"""Photographer-facing control model for the ART Studio (Mod Builder v2).

Maps every control a photographer manipulates to the firmware stage that
implements it on the E-M1 Mark III 1.6 image (runtime base 0x60021020). This
module is pure data plus helpers: it never opens a firmware image and never
patches anything.

Control fields
--------------
id            stable dotted id, e.g. "tone.curve"
label         photographer-facing name
group         Tone / Colour / Mono / Effects / Advanced
stage         the firmware stage that implements (or is expected to implement) it
address_kind  tone_table / colour_a / colour_b / matrix / coefficient /
              register / chain_module / setting / gradation
address       runtime address or table (file offset = address - 0x60021020)
value_type    machine-checkable value shape, see VALUE_TYPES
range         human-readable range
default       value for a new clone; None = keep the stock per-filter value
units         unit / scale
status        proven / experimental / unproven (see below)
apply         how the value is applied to a roster clone
sharing       sharing constraint (one physical table, many filters)
filters       which filters the control can apply to
evidence      confidence and camera-test evidence

Status
------
proven        stage and visual role established, with code and/or camera proof
experimental  stage/mechanism established but the visual result is unconfirmed
              or only partly decoded; needs a camera test
unproven      end-to-end mapping is a hypothesis; probe only

Config files
------------
{"format": 1, "controls": {"effects.grain_on": false,
                          "tone.curve": [0, 4, 8, ... 1023]}}
A bare mapping of control id to value is also accepted. None means "stock" and
is not written.

  python3 tools/art_controls.py --summary
  python3 tools/art_controls.py --json
  python3 tools/art_controls.py --selftest
"""
import json
import os
import sys

BASE = 0x60021020
CONFIG_FORMAT = 1

ADDRESS_KINDS = ("tone_table", "colour_a", "colour_b", "matrix", "coefficient",
                 "register", "chain_module", "setting", "gradation")
STATUSES = ("proven", "experimental", "unproven")
GROUPS = ("Tone", "Colour", "Mono", "Effects", "Advanced")
VALUE_TYPES = ("curve", "int16[6]", "int16[9]", "int16[12][3]", "uint24[16]",
               "bool", "enum", "int", "raw")

REQUIRED_FIELDS = ("id", "label", "group", "stage", "address_kind", "address",
                   "value_type", "range", "default", "units", "status", "apply",
                   "sharing", "filters", "evidence")

# One entry per photographer-facing control. Order is the Studio order.
CONTROLS = (
    # ------------------------------------------------------------------ Tone
    {
        "id": "tone.gradation",
        "label": "Gradation",
        "group": "Tone",
        "stage": "Gradation tone selector 0x603df05c; job+1797 is read at "
                  "0x603df14e; ART fixed curves 0x6050b306..0x6050eda2",
        "address_kind": "gradation",
        "address": "setting 0x69 MODE_TONE -> property 0x8eb9/0; Auto 0x9f -> "
                   "0x9961/0; job +1797; selector hook 0x603df14e",
        "value_type": "enum",
        "options": ["auto", "high_key", "normal", "low_key", "extended",
                    "custom1", "custom2"],
        "range": "stock raw -1 (Low Key), 0 (Normal), 1 (High Key), 2 (Auto); "
                 "extended 3..21 and Custom1/2 22/23 with art_gradation",
        "default": "normal",
        "units": "Gradation raw value at job+1797 (the menu index is not the raw value)",
        "status": "proven",
        "apply": "Per clone: allocate a per-filter tone index and resolve it at "
                 "0x603df14e from the key 0x01VV00MM; the stock path reads the "
                 "shared 0x8eb9/0.",
        "sharing": "All ART filters share 0x69/0x8eb9/0 (Auto 0x9f/0x9961/0); "
                   "standard picture modes use 0x136..0x13b.",
        "filters": ["all ART filters (image path)",
                    "SCP cell only on filters whose base filter carries it"],
        "evidence": "property -> snapshot +26054 -> style +5524 -> job +1797 -> "
                    "selector is proven; emulator harness confirmed curve "
                    "selection; camera test confirmed ART photos use the chosen "
                    "Gradation. Live-view update and the SCP cell are still "
                    "experimental.",
    },
    {
        "id": "tone.curve",
        "label": "Tone curve",
        "group": "Tone",
        "stage": "Tone-curve selector 0x603df05c, fixed-curve switch 0x603df193 "
                  "(key-11); 256 x u16 curve, output 0..1023",
        "address_kind": "tone_table",
        "address": "512-byte table per filter, e.g. 0x6050b566 Pop Art I, "
                   "0x6050b306 Soft Focus, 0x6050cba2 Pin Hole II/III",
        "value_type": "curve",
        "range": "256 x u16, 0..1023 (identity 0x60508f06)",
        "default": None,
        "units": "tone output code: input 0..255 -> output 0..1023",
        "status": "proven",
        "apply": "Replace the clone's 512-byte table (patch_art_styles 'curve'); "
                 "after cloning, re-point the handler immediate at the clone's copy. "
                 "Conditional curves need a code patch.",
        "sharing": "Diorama I/II share 0x6050bfa2; Pin Hole II/III 0x6050cba2; "
                   "Dramatic Tone I/II 0x6050cfa2 - one physical table, so every "
                   "user must get identical values.",
        "filters": ["every filter with a fixed curve",
                    "conditional (not one editable table): Key Line, Watercolor, "
                    "Bleach Bypass II, Grainy sub-mode 0x100, Instant Film pass 0xb00"],
        "evidence": "curve shapes match the looks; camera 1.790 (Faded Blacks "
                    "baked into Grainy Film I) changed the photo; art_gradation "
                    "camera tests show curves reach live view and photos.",
    },
    {
        "id": "tone.contrast",
        "label": "Contrast",
        "group": "Tone",
        "stage": "Derived from the tone table on the 0x603df05c path. The stock "
                  "Contrast setting (job+1796) is proven to have no effect on ART filters.",
        "address_kind": "tone_table",
        "address": "same per-filter curve table as tone.curve",
        "value_type": "int",
        "bounds": (-5, 5),
        "range": "-5..+5 studio steps",
        "default": 0,
        "units": "studio contrast steps; reshaping pivots at input 128",
        "status": "experimental",
        "apply": "Generate the clone's 256-point curve as an S-curve (or inverse) "
                 "around mid-grey; never rely on job+1796 for ART.",
        "sharing": "Same shared-curve groups as tone.curve.",
        "filters": ["same as tone.curve"],
        "evidence": "Contrast being inert on ART is proven from the selector code; "
                    "the derived reshape is data-only but has not been camera-tested "
                    "as a contrast control.",
    },
    {
        "id": "tone.user_curve",
        "label": "Custom1 / Custom2 curve",
        "group": "Tone",
        "stage": "Gradation Custom1/Custom2 slots 0x600dec00 / 0x600dee00 "
                  "(256 x u16), written by modcore._user_curves",
        "address_kind": "tone_table",
        "address": "0x600dec00 (Custom1), 0x600dee00 (Custom2)",
        "value_type": "curve",
        "range": "256 x u16, 0..1023; points in:out 0..255",
        "default": None,
        "units": "tone output code",
        "status": "proven",
        "apply": "Write the curve into a slot and select Gradation Custom1/2 for "
                 "the clone; the slots hold identity until written.",
        "sharing": "Two slots for the whole camera, shared by every filter that "
                   "selects them; the 0x600dc000-0x600df000 free-space range is also "
                   "used by frame-switch and Gradation patches.",
        "filters": ["any filter when the extended Gradation list is installed"],
        "evidence": "camera tests (1.740) in picture modes; ART uses the same "
                    "selector; ART-mode live view is still unconfirmed.",
    },
    # ---------------------------------------------------------------- Colour
    {
        "id": "colour.saturation",
        "label": "Saturation",
        "group": "Colour",
        "stage": "Colour matrix 0x603dbf28 (3x3 s16, 256 = 1.0); the stock Pop Art "
                  "matrix is a mild saturation boost (~+6%). Non-Pop-Art saturation "
                  "would have to use colour A (hypothesis).",
        "address_kind": "matrix",
        "address": "0x6051affc (Pop Art I/II)",
        "value_type": "int16[9]",
        "range": "-32768..32767; 256 = 1.0",
        "default": [273, -14, -3, -7, 266, -3, -7, -14, 277],
        "units": "Q8 fixed point, 256 = unity gain",
        "status": "proven",
        "apply": "Scale the off-diagonal terms (keep the diagonal near 256) in the "
                 "clone's own matrix; only Pop Art has a matrix table, so other "
                 "clones need another stage.",
        "sharing": "Pop Art I/II share 0x6051affc; same table as colour.matrix.",
        "filters": ["Pop Art I", "Pop Art II"],
        "evidence": "matrix opcode 0x603dbb3b proven (8 fractional bits); stock "
                    "values measured as ~+6% saturation; no camera probe yet.",
    },
    {
        "id": "colour.matrix",
        "label": "Colour matrix (raw)",
        "group": "Colour",
        "stage": "Colour matrix 0x603dbf28; 3x3 s16 applied by 0x603dbb3b",
        "address_kind": "matrix",
        "address": "0x6051affc (Pop Art I/II)",
        "value_type": "int16[9]",
        "range": "-32768..32767; 256 = 1.0",
        "default": [273, -14, -3, -7, 266, -3, -7, -14, 277],
        "units": "Q8 fixed point, 256 = unity gain",
        "status": "proven",
        "apply": "Write the nine words of the clone's matrix; the saturation "
                 "control is a preset over this same table, so only one editor "
                 "should own it.",
        "sharing": "Pop Art I/II share 0x6051affc; same table as colour.saturation.",
        "filters": ["Pop Art I", "Pop Art II"],
        "evidence": "table and matrix product proven; stock values known; no "
                    "camera probe yet.",
    },
    {
        "id": "colour.colour_a",
        "label": "Colour A",
        "group": "Colour",
        "stage": "Colour-parameter stage 0x603dd0c3, switch 0x603dd128; packer "
                  "0x603dd053 writes A[0..5] to request +100..+110",
        "address_kind": "colour_a",
        "address": "12-byte table per filter, e.g. 0x6051b0f2 Pop Art I; "
                   "default 0x6051b032",
        "value_type": "int16[6]",
        "range": "-32768..32767 raw s16",
        "default": None,
        "units": "raw s16; no proven scale or visual meaning",
        "status": "experimental",
        "apply": "Write the clone's 12 bytes (patch_art_styles colour_a); a "
                 "per-filter value needs the shared table cloned and the switch "
                 "immediate re-pointed.",
        "sharing": "0x6051b032 is shared by 17 filters and normal picture modes; "
                   "Pin Hole I/II/III 0x6051b16a; Diorama I/II 0x6051b182; "
                   "Watercolor I/II 0x6051b23a.",
        "filters": ["every filter except Dramatic Tone (clears all 12 at 0x603dd0aa)"],
        "evidence": "write path fully decoded; no CPU reader of request +100..+123 "
                    "found; visual meaning unproven; probe one word at a time on a camera.",
    },
    {
        "id": "colour.colour_b",
        "label": "Colour B",
        "group": "Colour",
        "stage": "Colour-parameter stage 0x603dd0c3, switch 0x603dd128; packer "
                  "0x603dd053 writes B[0..5] to request +112..+122",
        "address_kind": "colour_b",
        "address": "12-byte table per filter, e.g. 0x6051b0fe Pop Art I; "
                   "default 0x6051b03e",
        "value_type": "int16[6]",
        "range": "-32768..32767 raw s16",
        "default": None,
        "units": "raw s16; no proven scale or visual meaning",
        "status": "experimental",
        "apply": "Write the clone's 12 bytes (patch_art_styles colour_b); a "
                 "per-filter value needs the shared table cloned and the switch "
                 "immediate re-pointed.",
        "sharing": "0x6051b03e is shared by 17 filters and normal picture modes; "
                   "Pin Hole I/II/III 0x6051b176; Diorama I/II 0x6051b18e; "
                   "Watercolor I/II 0x6051b246.",
        "filters": ["every filter except Dramatic Tone (clears all 12 at 0x603dd0aa)"],
        "evidence": "write path fully decoded; no CPU reader found; stock Pop Art I "
                    "B = [1, 8, 10, 0, 22, -10] is only a starting point, its meaning "
                    "is unproven.",
    },
    {
        "id": "colour.hue",
        "label": "Hue",
        "group": "Colour",
        "stage": "Partial Color hue sits in the coefficient record header/tail "
                  "(unproven); Cross Process gets extra handling at 0x603dd444 "
                  "after the colour stage",
        "address_kind": "coefficient",
        "address": "coefficient record header/tail, e.g. 0x6053d280 Partial Color I; "
                   "0x603dd444 Cross Process",
        "value_type": "raw",
        "range": "undecoded - probe only",
        "default": None,
        "units": "none (undecoded)",
        "status": "unproven",
        "apply": "Probe only: clone the coefficient record and change one "
                 "header/tail field at a time; no clone application is proven.",
        "sharing": "Coefficient records are per filter or shared (default "
                   "0x6053cac8); the header/tail bytes are not read by the proven "
                   "consumer 0x603c59cf.",
        "filters": ["Partial Color I/II/III", "Cross Process I/II (extra stage)"],
        "evidence": "distinctive hue/strength values (e.g. 0x2c72/2000) sit in bytes "
                    "0x603c59cf does not read; no consumer has been mapped.",
    },
    # ------------------------------------------------------------------- Mono
    {
        "id": "mono.toning",
        "label": "Monochrome toning",
        "group": "Mono",
        "stage": "Toning hash 0x6053e67c -> handler 0x603dfd4a (always grey); "
                  "Gentle Sepia toning passes 0x200/0x201 via modules 0x60386442, "
                  "0x6038655b and finisher 0x603866da",
        "address_kind": "chain_module",
        "address": "0x6053e67c (hash), 0x60386442, 0x6038655b, 0x603866da",
        "value_type": "enum",
        "options": ["normal", "sepia", "blue", "purple", "green"],
        "range": "Normal / Sepia / Blue / Purple / Green monochrome "
                 "(menu rows 0xb01..0xb05)",
        "default": "normal",
        "units": "menu option",
        "status": "experimental",
        "apply": "Point the clone's toning entry at a handler, or clone the toning "
                 "pass with new vector constants; a general per-clone toning path "
                 "is not decoded.",
        "sharing": "Hash entries and chain modules are shared between filters "
                   "(Gentle Sepia uses the same pass family).",
        "filters": ["Grainy Film I/II (mono look)", "Gentle Sepia (sepia passes)",
                    "mono output of any filter"],
        "evidence": "Grainy's mono look is proven to come from the toning entry; "
                    "colour-grain tests 1.731-1.733 proved the grain chain itself "
                    "stays luminance-only; toning presets are unproven.",
    },
    {
        "id": "mono.colour_filter",
        "label": "Monochrome colour filter",
        "group": "Mono",
        "stage": "Colour-filter option rows 0xafc..0xb00 in the Art Effect name "
                  "lists; no image-code consumer documented",
        "address_kind": "setting",
        "address": "name-list rows: 0xafc None, 0xafd Yellow, 0xafe Orange, "
                   "0xaff Red, 0xb00 Green (lists e.g. 0x60fb84a4)",
        "value_type": "enum",
        "options": ["none", "yellow", "orange", "red", "green"],
        "range": "none|yellow|orange|red|green",
        "default": "none",
        "units": "menu option",
        "status": "unproven",
        "apply": "Set the clone's option; there is no proven image effect, so the "
                 "Studio should hide it or badge it unproven.",
        "sharing": "The option list is shared by every filter family that shows the "
                   "colour-filter picker.",
        "filters": ["monochrome picture mode and mono ART filters (menu only)"],
        "evidence": "rows exist, but ART_SETTINGS found none of the mapped ON/OFF "
                    "settings proven reachable to image code.",
    },
    # ---------------------------------------------------------------- Effects
    {
        "id": "effects.frame_on",
        "label": "Frame on/off",
        "group": "Effects",
        "stage": "Frame module family: installer 0x6038b69b (byte job+0x1a == 3/4), "
                  "slots at job+0x2ae8, request R=job+0x2c64 pass 0x8000; builder "
                  "0x6038b70d; ISP consumer 0x603ce899",
        "address_kind": "chain_module",
        "address": "0x6038b70d (slot 0); install sites 0x6038b6a0 / 0x6038b6a7 / "
                   "0x6038b6b0; P3 site 0x6038b6a0",
        "value_type": "bool",
        "range": "on|off",
        "default": False,
        "units": "toggle",
        "status": "experimental",
        "apply": "For a clone, add or remove the three frame slots in its chain "
                 "(or use the filter-family scoped P3 site). Do not route "
                 "picture-mode jobs through the ART builder (1.727 crash).",
        "sharing": "Slots are per chain; the ISP consumer and band table are global.",
        "filters": ["framed Art Filters (routed by byte job+0x1a 3/4); the per-filter "
                    "set is not proven"],
        "evidence": "installer, request fields, band quantizer, ISP consumer and patch "
                    "points decoded; no working camera toggle yet (1.722-1.727); 1.727 "
                    "crashed with the switch on.",
    },
    {
        "id": "effects.frame_style",
        "label": "Frame style",
        "group": "Effects",
        "stage": "Request R+533 frame-enable/style byte; variant router 0x6038b4e4 on "
                  "byte job+0x1a; consumer guard 0x603ce8bb accepts 1 or 2",
        "address_kind": "register",
        "address": "R+533 (R = job+0x2c64); byte job+0x1a; job+0x15c0 == 2 disables "
                   "the request",
        "value_type": "enum",
        "options": [1, 2],
        "range": "1..2 accepted by the consumer",
        "default": 1,
        "units": "style id",
        "status": "unproven",
        "apply": "Write the clone's style byte in the frame request; what each "
                 "style draws is not decoded.",
        "sharing": "The consumer is global; the style is per request.",
        "filters": ["framed Art Filters"],
        "evidence": "only the guard values are proven; style meanings are unproven.",
    },
    {
        "id": "effects.frame_width",
        "label": "Frame width",
        "group": "Effects",
        "stage": "Radius/size quantizer: R+500 -> 12-entry band table 0x60530084 "
                  "(0x500..0x1000) -> interpolation into R+260/+264; patch point P5",
        "address_kind": "register",
        "address": "0x60530084 (band table); R+500 sourced from job+264",
        "value_type": "int",
        "bounds": (0, 0x1000),
        "range": "0..0x1000 radius code (band thresholds)",
        "default": None,
        "units": "radius code; the band table brackets it into indices 0..12",
        "status": "experimental",
        "apply": "Scale the band thresholds for the clone's request or scale R+500; "
                 "the table is global, so prefer a per-request source.",
        "sharing": "0x60530084 is shared by every frame request.",
        "filters": ["framed Art Filters"],
        "evidence": "band quantizer proven; feather/strength fields partly decoded; "
                    "no camera test.",
    },
    {
        "id": "effects.grain_on",
        "label": "Grain on/off",
        "group": "Effects",
        "stage": "Grain modules in the Art chain: init 0x603839fd / 0x60383a1f, "
                  "dispatcher 0x60383c5b, layer setup 0x60388169 / 0x60388295, "
                  "finalizer 0x603884e2",
        "address_kind": "chain_module",
        "address": "0x60388169, 0x60388295, 0x603884e2 (plus 0x603839fd / "
                   "0x60383a1f / 0x60383c5b)",
        "value_type": "bool",
        "range": "on|off",
        "default": False,
        "units": "toggle",
        "status": "experimental",
        "apply": "Add/remove grain modules at the handler immediates in the clone's "
                 "chain; 0x603843b0 is cleanup, not a proven no-op, so camera-test "
                 "each removal.",
        "sharing": "Modules shared by Grainy Film I/II and other handlers; never "
                   "patch globally.",
        "filters": ["Grainy Film I/II (proven chain)",
                    "other filters with grain-like flags (inference)"],
        "evidence": "chain insertion proven; no downstream Y-only kernel or channel "
                    "mask proven; colour-grain patches are unproven and unsafe.",
    },
    {
        "id": "effects.grain_strength",
        "label": "Grain strength",
        "group": "Effects",
        "stage": "Grain-style word1 handler 0x60388813 (flag 0x80000): signed byte "
                  "job+0x15d4 clamped -5..+5, sign table 0x6052dc30, divisor table "
                  "0x604fb35e, writes request +1838/+1842/+1829 (mode 0) or "
                  "+656/+680/+661 (mode 3)",
        "address_kind": "register",
        "address": "job+0x15d4; 0x60388813; 0x604fb35e",
        "value_type": "int",
        "bounds": (-5, 5),
        "range": "-5..+5",
        "default": 0,
        "units": "strength steps (clamped)",
        "status": "unproven",
        "apply": "No writer of job+0x15d4 was found: force it at its source for a "
                 "clone; do not patch the shared flag or divisor tables.",
        "sharing": "Flag and divisor tables are shared by every grain user.",
        "filters": ["grain users - not proven for Grainy Film"],
        "evidence": "reader and math proven; writer unknown; the 0x80000 path cannot "
                    "be assumed to control Grainy.",
    },
    {
        "id": "effects.blur_softness",
        "label": "Blur / softness",
        "group": "Effects",
        "stage": "3x3 ISP coefficient generator 0x603dc04a: job+0x296 (request+662) "
                  "clamped -5..+5 -> 11-pointer kernel table 0x6053c1dc -> normalize "
                  "0x603dbd9a -> request+80..+99; wrappers 0x60388f41..0x60388faa "
                  "install type 0xf001 passes 0xb00..0xb05",
        "address_kind": "register",
        "address": "job+0x296; kernel table 0x6053c1dc; wrappers "
                   "0x60388f41..0x60388faa",
        "value_type": "int",
        "bounds": (-5, 5),
        "range": "-5..+5 (index 0..10; 5 = identity)",
        "default": 0,
        "units": "kernel index: negative = low-pass/blur, positive = high-pass/sharpen",
        "status": "unproven",
        "apply": "Which setting writes job+0x296 is unknown; the generator is a "
                 "shared stage (single caller 0x603e0029), not a named filter's "
                 "blur. Do not patch kernel tables blindly.",
        "sharing": "Generator and tap tables are shared; the family-scoped pointer "
                   "array 0x6053c1dc or the wrapper callbacks are the likely scope.",
        "filters": ["not tied to a named filter yet; candidates Soft Focus, "
                    "Diorama, Watercolor"],
        "evidence": "generator path and tap semantics proven; named-filter mapping "
                    "and visible blur unproven; no blur patch bytes published.",
    },
    # --------------------------------------------------------------- Advanced
    {
        "id": "advanced.coefficient_windows",
        "label": "Coefficient windows",
        "group": "Advanced",
        "stage": "Coefficient stage 0x603de54d (switch 0x603de57d): 13-pointer record "
                  "-> request +16 -> consumer 0x603c59cf interpolates 12 groups from "
                  "row table 0x6051a7a8 using breakpoint table 0x6051b334",
        "address_kind": "coefficient",
        "address": "record per filter (default 0x6053cac8); group n window at "
                   "block + 0x0c + 0x1c*n",
        "value_type": "int16[12][3]",
        "range": "12 triples of signed 16-bit",
        "default": None,
        "units": "raw s16 coefficient; interpolated value >> 8",
        "status": "experimental",
        "apply": "Clone the record and block, then write the 12 triples; for Partial "
                 "Color / Bleach Bypass II / most Instant Film entries the consumed "
                 "triples are constant (0,-768,0), so the look lives in unproven "
                 "header/tail bytes.",
        "sharing": "Records 0x6053d17c..0x6053d350 are per filter; default "
                   "0x6053cac8 shared by 21 filters; row table 0x6051a7a8 shared.",
        "filters": ["every filter via the default record; distinctive records: Cross "
                    "Process II, Dramatic Tone I/II, Watercolor I/II, Partial Color "
                    "I/II/III, Bleach Bypass II, Instant Film"],
        "evidence": "layout and consumer proven; the 12 windows are proven read; "
                    "header +0..+0xb is unused by this consumer; visual meaning partial.",
    },
    {
        "id": "advanced.register_words",
        "label": "Register words",
        "group": "Advanced",
        "stage": "Register stage: selector 0x603d8873 (switch 0x6053b738 on key-8) -> "
                  "100-byte record (two identical 50-byte rows A[16] B[16] S C[16] "
                  "pad); unpack 0x603d8a4e -> job+0x130 (S<<16) and job+0x134+4*i; "
                  "copy 0x603ca2a1 -> request +29..+128; readers 0x60396ead / "
                  "0x60396ec8 / 0x60396f8b / 0x60396fb8",
        "address_kind": "register",
        "address": "record, e.g. 0x604f8f96 Pop Art I, 0x604f9252 Pop Art II, "
                   "0x604f91ee Pale & Light I; shared 0x604f8f32, 0x604f8ece",
        "value_type": "uint24[16]",
        "range": "16 words, each 0..0xffffff",
        "default": None,
        "units": "raw 24-bit word (three packed bytes per word)",
        "status": "experimental",
        "apply": "Write both rows of the clone's record (patch_art_styles "
                 "register_words; scalar byte preserved) or clone the record and "
                 "re-point the selector.",
        "sharing": "0x604f8f32 shared by 10 filters, 0x604f8ece by 11; Pop Art I/II "
                   "and Pale & Light I own records.",
        "filters": ["all ART filters; own record only for Pop Art I/II and "
                    "Pale & Light Color I"],
        "evidence": "layout, pack/unpack and copy proven; visual meaning unproven; "
                    "camera probe needed.",
    },
)

CONTROLS_BY_ID = {c["id"]: c for c in CONTROLS}


# --------------------------------------------------------------------- lookup

def control_ids():
    """Every control id in Studio order."""
    return [c["id"] for c in CONTROLS]


def get_control(control_id):
    """One control by id; raises KeyError with a readable message."""
    try:
        return CONTROLS_BY_ID[control_id]
    except KeyError:
        raise KeyError("unknown ART control %r" % (control_id,))


def filter_controls(group=None, status=None, address_kind=None):
    """Controls matching any combination of group / status / address kind."""
    out = []
    for c in CONTROLS:
        if group is not None and c["group"] != group:
            continue
        if status is not None and c["status"] != status:
            continue
        if address_kind is not None and c["address_kind"] != address_kind:
            continue
        out.append(c)
    return out


def controls_by_group():
    """{group: [control, ...]} in Studio order, every group present."""
    out = {g: [] for g in GROUPS}
    for c in CONTROLS:
        out[c["group"]].append(c)
    return out


def controls_by_status():
    """{status: [control id, ...]} in Studio order, every status present."""
    out = {s: [] for s in STATUSES}
    for c in CONTROLS:
        out[c["status"]].append(c["id"])
    return out


def count_by_status():
    """{status: count}, every status present."""
    return {s: len(ids) for s, ids in controls_by_status().items()}


# ---------------------------------------------------------------- validation

def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _check_int_list(value, length, low, high, name):
    if not isinstance(value, list) or len(value) != length:
        raise ValueError("%s: expected a list of %d integers" % (name, length))
    for item in value:
        if not _is_int(item) or not low <= item <= high:
            raise ValueError("%s: every value must be an integer in %d..%d"
                             % (name, low, high))


def _check_curve(value, name):
    if isinstance(value, str):
        tokens = value.replace(",", " ").split()
        if not tokens:
            raise ValueError("%s: empty curve" % name)
        for token in tokens:
            if ":" not in token:
                raise ValueError("%s: curve points are written in:out" % name)
            x, y = token.split(":", 1)
            try:
                x, y = int(x), int(y)
            except ValueError:
                raise ValueError("%s: curve point %r is not a number pair"
                                 % (name, token))
            if not 0 <= x <= 255 or not 0 <= y <= 255:
                raise ValueError("%s: curve point %r is outside 0..255"
                                 % (name, token))
        return
    _check_int_list(value, 256, 0, 1023, name)


def validate_value(control_id, value):
    """Check VALUE against its control; returns it unchanged. None = stock."""
    control = get_control(control_id)
    if value is None:
        return None
    kind = control["value_type"]
    name = control["id"]
    if kind == "curve":
        _check_curve(value, name)
    elif kind == "int16[6]":
        _check_int_list(value, 6, -32768, 32767, name)
    elif kind == "int16[9]":
        _check_int_list(value, 9, -32768, 32767, name)
    elif kind == "int16[12][3]":
        if not isinstance(value, list) or len(value) != 12:
            raise ValueError("%s: expected 12 triples" % name)
        for row in value:
            _check_int_list(row, 3, -32768, 32767, name)
    elif kind == "uint24[16]":
        _check_int_list(value, 16, 0, 0xffffff, name)
    elif kind == "bool":
        if not isinstance(value, bool):
            raise ValueError("%s: expected true or false" % name)
    elif kind == "enum":
        if value not in control.get("options", ()):
            raise ValueError("%s: %r is not one of %s"
                             % (name, value, control.get("options")))
    elif kind == "int":
        bounds = control.get("bounds")
        if not bounds:
            raise ValueError("%s: control has no bounds" % name)
        if not _is_int(value) or not bounds[0] <= value <= bounds[1]:
            raise ValueError("%s: expected an integer in %d..%d"
                             % (name, bounds[0], bounds[1]))
    elif kind == "raw":
        pass
    else:                                        # pragma: no cover - data error
        raise ValueError("%s: unknown value type %r" % (name, kind))
    return value


# -------------------------------------------------------------------- config

def parse_controls(raw):
    """Validate a decoded config mapping (with or without the format wrapper)."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("controls config must be a JSON object")
    if "controls" in raw:
        fmt = raw.get("format", CONFIG_FORMAT)
        if fmt != CONFIG_FORMAT:
            raise ValueError("unknown controls config format %r" % (fmt,))
        raw = raw["controls"]
        if not isinstance(raw, dict):
            raise ValueError("'controls' must be an object")
    out = {}
    for control_id, value in raw.items():
        validate_value(control_id, value)
        if value is not None:
            out[control_id] = value
    return out


def load_controls(path):
    """Load and validate a controls config; returns {control id: value}."""
    with open(path, "r", encoding="utf-8") as fh:
        return parse_controls(json.load(fh))


def save_controls(path, values):
    """Validate VALUES and write a controls config (None entries are dropped)."""
    clean = {}
    for control_id in sorted(values):
        value = values[control_id]
        validate_value(control_id, value)
        if value is not None:
            clean[control_id] = value
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    payload = {"format": CONFIG_FORMAT, "controls": clean}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return payload


def default_config():
    """Defaults for a new clone; controls whose default is None are omitted."""
    return {c["id"]: c["default"] for c in CONTROLS if c["default"] is not None}


# ------------------------------------------------------------------- summary

def render_summary():
    """Human-readable catalogue summary grouped like the Studio tabs."""
    counts = count_by_status()
    head = "ART controls: %d (%s)" % (
        len(CONTROLS),
        ", ".join("%d %s" % (counts[s], s) for s in STATUSES if counts[s]))
    lines = [head]
    for group, controls in controls_by_group().items():
        lines.append("")
        lines.append(group)
        for c in controls:
            address = c["address"].split(";")[0].strip()
            lines.append("  %-28s %-28s %-12s %-12s %s"
                         % (c["id"], c["label"], c["status"],
                            c["address_kind"], address))
    return "\n".join(lines)


# ------------------------------------------------------------------ selftest

def selftest():
    """Check the catalogue and the config helpers; returns 0 on success."""
    count = 0

    def check(cond, message):
        nonlocal count
        if not cond:
            raise AssertionError(message)
        count += 1

    ids = control_ids()
    check(len(ids) == len(set(ids)), "control ids are unique")
    check(len(CONTROLS_BY_ID) == len(CONTROLS), "control index matches the catalogue")
    for c in CONTROLS:
        for field in REQUIRED_FIELDS:
            check(field in c, "%s has field %s" % (c["id"], field))
        check(c["group"] in GROUPS, "%s has a known group" % c["id"])
        check(c["address_kind"] in ADDRESS_KINDS,
              "%s has a known address kind" % c["id"])
        check(c["status"] in STATUSES, "%s has a known status" % c["id"])
        check(c["value_type"] in VALUE_TYPES,
              "%s has a known value type" % c["id"])
        check(isinstance(c["filters"], list) and c["filters"],
              "%s lists the filters it applies to" % c["id"])
        check(all(isinstance(f, str) and f for f in c["filters"]),
              "%s filter names are strings" % c["id"])
        for field in ("stage", "address", "range", "units", "apply", "sharing",
                      "evidence"):
            check(isinstance(c[field], str) and c[field],
                  "%s %s is a non-empty string" % (c["id"], field))
        validate_value(c["id"], c["default"])
        check(True, "%s default is valid" % c["id"])
        if c["value_type"] == "enum":
            check(bool(c.get("options")), "%s enum has options" % c["id"])
            check(c["default"] in c["options"],
                  "%s default is one of its options" % c["id"])
        if c["value_type"] == "int":
            bounds = c.get("bounds")
            check(isinstance(bounds, tuple) and len(bounds) == 2
                  and bounds[0] <= bounds[1],
                  "%s int has ordered bounds" % c["id"])

    check({c["group"] for c in CONTROLS} == set(GROUPS), "every group is used")
    check({c["status"] for c in CONTROLS} == set(STATUSES), "every status is used")
    check({c["address_kind"] for c in CONTROLS} == set(ADDRESS_KINDS),
          "every address kind is used")

    counts = count_by_status()
    check(sum(counts.values()) == len(CONTROLS), "status counts add up")
    check(len(controls_by_group()) == len(GROUPS), "group index has every group")

    summary = render_summary()
    for group in GROUPS:
        check(group in summary, "summary shows %s" % group)
    for c in CONTROLS:
        check(c["label"] in summary, "summary shows %s" % c["label"])

    # Config round trip in a temporary directory (nothing is written to the repo).
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "controls.json")
        sample = default_config()
        sample["tone.curve"] = [i * 4 for i in range(256)]
        sample["advanced.register_words"] = [0] * 16
        sample["effects.frame_on"] = True
        save_controls(path, sample)
        check(load_controls(path) == sample, "save/load round trip")
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        check(payload["format"] == CONFIG_FORMAT, "saved config carries the format")
        check(payload["controls"] == sample, "saved config carries the values")

        bare = os.path.join(tmp, "bare.json")
        with open(bare, "w", encoding="utf-8") as fh:
            json.dump({"effects.grain_on": True}, fh)
        check(load_controls(bare) == {"effects.grain_on": True},
              "a bare mapping is accepted")

    def rejects(fn, label):
        try:
            fn()
        except (ValueError, KeyError):
            check(True, label)
        else:
            check(False, label)

    rejects(lambda: validate_value("no.such.control", 1),
            "unknown control is rejected")
    rejects(lambda: validate_value("effects.grain_on", 1),
            "bool rejects an integer")
    rejects(lambda: validate_value("tone.curve", [0] * 255),
            "curve length is checked")
    rejects(lambda: validate_value("tone.curve", [0] * 255 + [1024]),
            "curve range is checked")
    rejects(lambda: validate_value("colour.colour_a", [0] * 5),
            "colour A length is checked")
    rejects(lambda: validate_value("advanced.register_words", [0] * 17),
            "register word count is checked")
    rejects(lambda: validate_value("advanced.register_words", [0] * 15 + [0x1000000]),
            "register word range is checked")
    rejects(lambda: validate_value("effects.grain_strength", 6),
            "grain strength bounds are checked")
    rejects(lambda: validate_value("mono.toning", "cyan"),
            "enum options are checked")

    print("selftest: %d checks passed (%d controls: %s)"
          % (count, len(CONTROLS),
             ", ".join("%d %s" % (counts[s], s) for s in STATUSES)))
    return 0


# ------------------------------------------------------------------------ CLI

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        return selftest()
    if "--json" in argv:
        print(json.dumps({"format": CONFIG_FORMAT, "base": BASE,
                          "controls": list(CONTROLS)}, indent=2))
        return 0
    if "--summary" in argv or not argv:
        print(render_summary())
        return 0
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
