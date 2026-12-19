# ART controls for the Studio

Status: control model only (Mod Builder v2, Studio workstream C2). This document
defines the photographer-facing controls and maps each one to the firmware
stage that implements it. It patches nothing and flashes nothing.

Companion: `tools/art_controls.py` is the machine-readable version of this
catalogue (19 controls). Its ids are used here, `--summary` prints the same
grouping and `--selftest` checks the catalogue and the config helpers.

Firmware: stock E-M1 Mark III 1.6 (`OLY_E_139_1600_0000_0000.BIN`). All
addresses are runtime addresses of the main block; file offset =
address − `0x60021020`. GUI/menu resources named here live in blob B
(`0x60c6c000`).

## The three confidence levels

| Status | Meaning |
|---|---|
| **proven** | The stage and its visual role are established, by code and/or a camera test. |
| **experimental** | The stage or mechanism is established, but the visual result is unconfirmed or only partly decoded. Needs a camera test. |
| **unproven** | The end-to-end mapping is a hypothesis. Probe only; do not present it as a working control. |

At present: **5 proven, 9 experimental, 5 unproven**.

## Address kinds

`tone_table`, `colour_a`, `colour_b`, `matrix`, `coefficient`, `register`,
`chain_module`, `setting`, `gradation` - the kind of firmware object a control
writes. The Studio uses it to decide which editor widget and which clone
strategy apply: a data table can be cloned and re-pointed, a chain module needs
a code patch, a setting needs the settings/menu work.

---

# Tone

## Gradation

`tone.gradation` - **proven** - address kind: gradation

- **Photographer sees:** the tone response of the filter. Normal keeps the
  filter's own look; High Key, Low Key and Auto override it; with the extended
  list, the 19 art curves and Custom1/Custom2 also override it.
- **What it changes in firmware:** `0x603df05c` reads the Gradation raw value
  from `job+1797` at `0x603df14e` and returns a 256-point curve. The value comes
  from setting `0x69 MODE_TONE` (property `0x8eb9/0`, Auto flag `0x9f` ->
  `0x9961/0`) through snapshot `+26054`, style record `+5524` and the job.
  ART fixed curves live at `0x6050b306..0x6050eda2`.
- **Evidence / confidence:** the whole chain is proven and the selector was
  exercised in the emulator. A camera test confirmed that ART photos use the
  chosen Gradation. Live-view update and the SCP cell are still experimental.
- **Filters it can apply to:** all ART filters on the image path. The SCP cell
  only appears on filters whose base filter carries it.

## Tone curve (custom curve)

`tone.curve` - **proven** - address kind: tone_table

- **Photographer sees:** the overall black point, mid-tone shape and highlight
  roll-off of the filter - the curve editor (`0`..`255` in, `0`..`1023` out).
- **What it changes in firmware:** the filter's 512-byte, 256 x u16 table
  loaded by the switch at `0x603df193` (key-11). Examples: `0x6050b566` Pop
  Art I, `0x6050b306` Soft Focus, `0x6050cba2` Pin Hole II/III. Identity is
  `0x60508f06`.
- **Evidence / confidence:** curve shapes match the looks, and camera build
  1.790 (Faded Blacks baked into Grainy Film I) visibly changed the photo.
  The related Gradation camera tests show curves reaching live view and the
  saved photo.
- **Filters it can apply to:** every filter with a fixed curve. Conditional
  curves cannot be edited as one table: Key Line, Watercolor, Bleach Bypass II,
  Grainy sub-mode `0x100` and Instant Film pass `0xb00`.

## Contrast

`tone.contrast` - **experimental** - address kind: tone_table

- **Photographer sees:** a simple `-5..+5` contrast slider instead of a full
  curve editor.
- **What it changes in firmware:** it is derived from the same tone table. The
  important firmware fact is negative: the camera's Contrast setting
  (`job+1796`) is proven to have **no effect on ART filters**, because the ART
  switch returns a fixed curve. A Studio contrast control therefore reshapes
  the 256-point table around input 128; it must never rely on `job+1796`.
- **Evidence / confidence:** the inert Contrast setting is proven. The derived
  reshape is data-only and safe to build, but it has not been camera-tested as
  a "contrast" control.
- **Filters it can apply to:** the same set as `tone.curve`, with the same
  shared-table constraints.

## Custom1 / Custom2 curve

`tone.user_curve` - **proven** - address kind: tone_table

- **Photographer sees:** two user curves in the Gradation list, next to the
  extended art curves.
- **What it changes in firmware:** the 512-byte slots at `0x600dec00`
  (Custom1) and `0x600dee00` (Custom2), 256 x u16, written by
  `modcore._user_curves`. They hold identity until written and are selected
  through Gradation raw values 22/23.
- **Evidence / confidence:** camera-tested in picture modes (1.740). ART uses
  the same selector; ART-mode live view is still unconfirmed.
- **Filters it can apply to:** any filter when the extended Gradation list is
  installed.

---

# Colour

## Saturation

`colour.saturation` - **proven** - address kind: matrix

- **Photographer sees:** how strong the colours are. On Pop Art it is a mild
  boost out of the box.
- **What it changes in firmware:** the 3x3 s16 colour matrix at `0x6051affc`
  (Pop Art I/II), applied by the matrix product at `0x603dbb3b` with 8
  fractional bits (256 = 1.0). Stock values are `[273, -14, -3, -7, 266, -3,
  -7, -14, 277]`, about +6 % saturation.
- **Evidence / confidence:** the table and the matrix opcode are proven and the
  stock values are measured. No camera probe of a changed matrix has been
  recorded yet.
- **Filters it can apply to:** Pop Art I and II only, because no other filter
  has its own matrix table. Saturation on other filters is a **hypothesis**
  through colour A, not a proven stage.

## Colour matrix (raw)

`colour.matrix` - **proven** - address kind: matrix

- **Photographer sees:** nothing directly; it is the advanced nine-number view
  behind Saturation.
- **What it changes in firmware:** the same `0x6051affc` table. One editor must
  own it: the Saturation preset and the raw editor write the same 18 bytes.
- **Evidence / confidence:** as for Saturation.
- **Filters it can apply to:** Pop Art I and II.

## Colour A

`colour.colour_a` - **experimental** - address kind: colour_a

- **Photographer sees:** nothing yet with a proven meaning. It is a six-number
  raw table, probably a saturation or hue-sector control, but that is a
  hypothesis.
- **What it changes in firmware:** the 12-byte table loaded by switch
  `0x603dd128` at stage `0x603dd0c3`; packer `0x603dd053` writes `A[0..5]` to
  request `+100..+110`. Pop Art I uses `0x6051b0f2` (stock `[53, 76, 100, 56,
  -1, 48]`), the default is `0x6051b032`.
- **Evidence / confidence:** the write path is fully decoded, but **no CPU
  reader of request `+100..+123` was found**. The visual meaning, scale and
  units are unproven. A camera probe should change one word at a time.
- **Filters it can apply to:** every filter except Dramatic Tone, which clears
  all 12 words in code at `0x603dd0aa`.

## Colour B

`colour.colour_b` - **experimental** - address kind: colour_b

- **Photographer sees:** as Colour A - no proven visual meaning.
- **What it changes in firmware:** the second 12-byte table; packer
  `0x603dd053` writes `B[0..5]` to request `+112..+122`. Pop Art I uses
  `0x6051b0fe` (stock `[1, 8, 10, 0, 22, -10]`), the default is `0x6051b03e`.
- **Evidence / confidence:** same as Colour A - proven written, no reader
  found, meaning unproven.
- **Filters it can apply to:** same as Colour A.

Sharing for both: `0x6051b032`/`0x6051b03e` are used by 17 filters **and by
normal picture modes**; Pin Hole I/II/III share `0x6051b16a`/`0x6051b176`,
Diorama I/II `0x6051b182`/`0x6051b18e`, Watercolor I/II
`0x6051b23a`/`0x6051b246`. Editing the default table changes all of them.

## Hue

`colour.hue` - **unproven** - address kind: coefficient

- **Photographer sees:** the hue a Partial Color shot keeps (or a Cross
  Process colour shift); the visual result is not proven yet.
- **What it changes in firmware:** Partial Color's distinctive hue/strength
  values sit in the **header/tail bytes** of its coefficient record (e.g.
  `0x6053d280` for Partial Color I), which the proven consumer `0x603c59cf`
  does not read. Cross Process gets extra handling at `0x603dd444` after the
  colour stage.
- **Evidence / confidence:** the coefficient layout and consumer are proven,
  but the hue fields are not. No consumer of the header/tail has been mapped.
- **Filters it can apply to:** Partial Color I/II/III and Cross Process I/II.

---

# Mono

## Monochrome toning

`mono.toning` - **experimental** - address kind: chain_module

- **Photographer sees:** the tint of a monochrome image - neutral, sepia, blue,
  purple or green.
- **What it changes in firmware:** the toning hash at `0x6053e67c` selects a
  handler (`0x603dfd4a` returns grey for Grainy Film). Gentle Sepia uses the
  toning passes `0x200`/`0x201` through modules `0x60386442`, `0x6038655b` and
  finisher `0x603866da`.
- **Evidence / confidence:** Grainy Film's mono look is proven to come from its
  toning entry. Colour-grain tests 1.731-1.733 proved that the grain chain
  itself still outputs luminance, so toning is not the whole story. The named
  toning presets are unproven.
- **Filters it can apply to:** Grainy Film I/II, Gentle Sepia, and the mono
  output of any filter. Menu rows `0xb01..0xb05` exist for the presets.

## Monochrome colour filter

`mono.colour_filter` - **unproven** - address kind: setting

- **Photographer sees:** the classic yellow/orange/red/green filter behind a
  black-and-white conversion.
- **What it changes in firmware:** the option rows `0xafc` None, `0xafd`
  Yellow, `0xafe` Orange, `0xaff` Red, `0xb00` Green in the Art Effect name
  lists (e.g. `0x60fb84a4`). No image-code consumer is documented.
- **Evidence / confidence:** the rows exist, but none of the mapped settings in
  `ART_SETTINGS.md` is proven reachable to image code. Treat it as menu-only.
- **Filters it can apply to:** monochrome picture mode and mono ART filters.

---

# Effects

## Frame on/off

`effects.frame_on` - **experimental** - address kind: chain_module

- **Photographer sees:** a white border / frame around the image, on or off.
- **What it changes in firmware:** the frame module family. Installer
  `0x6038b69b` runs when byte `job+0x1a` is 3 or 4 and installs three slots at
  `job+0x2ae8`; slot 0 (`0x6038b70d`) builds request `R = job+0x2c64` with pass
  `0x8000`; the ISP consumer is `0x603ce899`. Install sites are `0x6038b6a0`,
  `0x6038b6a7`, `0x6038b6b0` (P3 = `0x6038b6a0`).
- **Evidence / confidence:** the installer, request fields, band quantizer, ISP
  consumer and patch points are decoded, but no camera build has produced a
  working toggle yet (tests 1.722-1.727). Build 1.727 crashed with the switch
  on: do not route picture-mode jobs through the ART builder.
- **Filters it can apply to:** framed Art Filters, routed by `job+0x1a`. The
  per-filter set is not proven.

## Frame style

`effects.frame_style` - **unproven** - address kind: register

- **Photographer sees:** the shape of the frame (the style of border).
- **What it changes in firmware:** the style/enable byte at request `R+533`
  (`R = job+0x2c64`). The variant router `0x6038b4e4` uses byte `job+0x1a`;
  the consumer guard at `0x603ce8bb` accepts only values 1 or 2;
  `job+0x15c0 == 2` disables the request.
- **Evidence / confidence:** only the accepted guard values are proven. What
  each style draws is not decoded.
- **Filters it can apply to:** framed Art Filters.

## Frame width

`effects.frame_width` - **experimental** - address kind: register

- **Photographer sees:** how thick the border is.
- **What it changes in firmware:** the radius/size quantizer. `R+500` is
  bracketed against the 12-entry u16 band table `0x60530084`
  (`0x500, 0x600 ... 0x1000`) and interpolated into `R+260/+264`; patch point
  P5 is the band table. The source of `R+500` is `job+264`.
- **Evidence / confidence:** the band quantizer is proven. The feather and
  strength fields are only partly decoded, and no camera test exists. The
  table is global to every frame request, so a per-request source is
  preferable.
- **Filters it can apply to:** framed Art Filters.

## Grain on/off

`effects.grain_on` - **experimental** - address kind: chain_module

- **Photographer sees:** film grain, on or off.
- **What it changes in firmware:** the grain modules in the Art chain: init
  `0x603839fd`/`0x60383a1f`, dispatcher `0x60383c5b`, layer setup
  `0x60388169`/`0x60388295`, finalizer `0x603884e2`.
- **Evidence / confidence:** the modules are proven to be inserted by the Art
  builder, but **no downstream Y-only kernel or channel mask is proven**. The
  end marker `0x603843b0` performs slot cleanup and is not a proven no-op, so
  every removal needs a camera test. Colour-grain patches are unproven and
  unsafe.
- **Filters it can apply to:** Grainy Film I/II (proven chain); other filters
  with grain-like flags are inference.

## Grain strength

`effects.grain_strength` - **unproven** - address kind: register

- **Photographer sees:** more or less grain.
- **What it changes in firmware:** the grain-style word-1 handler
  `0x60388813` (selected by flag `0x80000`) reads signed byte `job+0x15d4`,
  clamps it to `-5..+5`, picks a callback from `0x6052dc30` and a divisor from
  `0x604fb35e`, and writes request `+1838/+1842/+1829` (mode 0) or
  `+656/+680/+661` (mode 3).
- **Evidence / confidence:** the reader and its arithmetic are proven, but **no
  writer of `job+0x15d4` was found**, and the `0x80000` path cannot be assumed
  to control Grainy Film. Do not patch the shared flag or divisor tables.
- **Filters it can apply to:** grain users in general; not proven for Grainy
  Film.

## Blur / softness

`effects.blur_softness` - **unproven** - address kind: register

- **Photographer sees:** the soft-focus glow or the miniature blur.
- **What it changes in firmware:** the 3x3 ISP coefficient generator
  `0x603dc04a` reads `job+0x296` (request `+662`), clamps to `-5..+5`, indexes
  the 11-pointer kernel table `0x6053c1dc`, normalizes at `0x603dbd9a` and
  writes request `+80..+99`. Wrappers `0x60388f41..0x60388faa` install type
  `0xf001` passes `0xb00..0xb05`.
- **Evidence / confidence:** the generator, the tap tables and their semantics
  (indices 0..4 low-pass, 5 identity, 6..10 high-pass) are proven. But the
  generator is a **shared stage** with one caller (`0x603e0029`), not a named
  filter's blur; which setting writes `job+0x296` is unknown. No blur patch
  bytes are published.
- **Filters it can apply to:** not tied to a named filter yet. Candidates are
  Soft Focus, Diorama and Watercolor.

---

# Advanced

## Coefficient windows

`advanced.coefficient_windows` - **experimental** - address kind: coefficient

- **Photographer sees:** nothing directly. It is a 12-group raw coefficient
  table behind the colour shaping of several filters.
- **What it changes in firmware:** stage `0x603de54d` (switch `0x603de57d`)
  returns a 13-pointer record whose first pointer goes to request `+16`.
  Consumer `0x603c59cf` interpolates 12 groups from the shared row table
  `0x6051a7a8` using the breakpoint table `0x6051b334`; group `n` starts at
  `block + 0x0c + 0x1c*n` and produces three signed u16 values.
- **Evidence / confidence:** the layout and consumer are proven and the 12
  windows are proven read. The 12-byte header `+0..+0xb` is unused by this
  consumer. Visual meaning is only partial: for Partial Color, Bleach Bypass II
  and most Instant Film entries the consumed triples are constant
  `(0,-768,0)`, so their distinctive look sits in unproven header/tail bytes.
- **Filters it can apply to:** every filter through the default record
  `0x6053cac8` (shared by 21 filters). Distinctive records exist for Cross
  Process II, Dramatic Tone I/II, Watercolor I/II, Partial Color I/II/III,
  Bleach Bypass II and Instant Film.

## Register words

`advanced.register_words` - **experimental** - address kind: register

- **Photographer sees:** nothing directly. It is the raw 16-word hardware-style
  record behind several filters.
- **What it changes in firmware:** selector `0x603d8873` (switch `0x6053b738`
  on key-8) picks a 100-byte record made of two identical 50-byte rows
  `A[16] | B[16] | S | C[16] | pad`, where word `i` is
  `(C[i]<<16) | (B[i]<<8) | A[i]`. `0x603d8a4e` unpacks it into `job+0x130`
  (`S<<16`) and `job+0x134+4*i`, `0x603ca2a1` copies it to request
  `+29..+128`, and `0x60396ead/ec8/f8b/fb8` read the downstream tables.
- **Evidence / confidence:** the layout, packing and copy path are proven.
  The **visual meaning is unproven**. Treat any edit as an experiment. Records:
  `0x604f8f96` Pop Art I, `0x604f9252` Pop Art II, `0x604f91ee` Pale & Light I;
  `0x604f8f32` is shared by 10 filters and `0x604f8ece` by 11.
- **Filters it can apply to:** all ART filters; only Pop Art I/II and Pale &
  Light Color I own a record.

---

# What the Studio should show

| Control | Status | Edit mechanism |
|---|---|---|
| Gradation, tone curve, user curve | proven | data table + Gradation setting/hook |
| Saturation, colour matrix | proven | data table (Pop Art only) |
| Colour A/B, coefficient windows, register words | experimental | data table, raw values with a warning |
| Toning, frame on/off, frame width, grain on/off | experimental | code patch / chain modules |
| Contrast | experimental | derived from the tone table |
| Hue, mono colour filter, frame style, grain strength, blur/softness | unproven | probe only; badge as unproven |

## Most important unproven pieces

1. **Colour A/B meaning** - the values reach the request, but no reader is
   found. This blocks any real saturation/hue control outside Pop Art.
2. **Register words** - structure and copy path are proven, meaning is not.
3. **Grain colour and strength** - the grain chain stays luminance-only in
   photos, no Y-only kernel is proven, and the writer of `job+0x15d4` is
   unknown.
4. **Frame style and width** - the ISP path is decoded but no camera build has
   produced a working, configurable frame.
5. **Blur / softness** - a real 3x3 generator is proven, but it is a shared
   stage, not yet tied to Soft Focus or Diorama.
6. **Hue (Partial Color)** - the distinctive values are in coefficient bytes
   whose consumer is unknown.
7. **Monochrome colour filter** - menu rows exist with no proven image-code
   consumer.

## Known gaps outside this model

- **Sharpness:** the Art Filter sharpness stage is not located; the ISP
  sharpness helper `0x603da842` is provably off the Art path.
- **Vignette shading strength:** the frame/vignette path is decoded, but no
  strength control is mapped.
- **Grain colour:** no proven Y-only kernel or channel mask; do not ship the
  colour-grain byte patches.
- **Per-filter settings:** most Art ON/OFF settings are not proven reachable to
  image code (see `ART_SETTINGS.md`).

## Related documents

`ART_FILTERS.md`, `ART_STYLE_EDITOR.md`, `ART_FILTER_CHAIN.md`,
`ART_MODULE_CATALOG.md`, `ART_FILTER_KERNELS.md`, `ART_GRADATION_CONTROL.md`,
`ART_GRADATION_STORAGE.md`, `ART_SETTINGS.md`, `ART_ROSTER.md`.
