# ART filter processing guide: every stage, parameter and neutralisation point

Status: **synthesis of the repo's measured/decoded ART documents; no new camera
test.** Firmware: E-M1 Mark III 1.6, runtime base `0x60021020`, blob A
`0x60803000`, blob B `0x60c6c000`. Evidence tags: **X** executed in OM-Emu,
**D** read from code/tables, **I** inference, **?** unknown.

Primary sources: [ART_FILTERS.md](ART_FILTERS.md),
[ART_STYLE_EDITOR.md](ART_STYLE_EDITOR.md),
[ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md),
[ART_MODULE_CATALOG.md](ART_MODULE_CATALOG.md),
[ART_GRADATION_INTERACTIONS.md](ART_GRADATION_INTERACTIONS.md),
[ART_FILTER_KERNELS.md](ART_FILTER_KERNELS.md),
[ART_CONTROLS.md](ART_CONTROLS.md),
[ART_FILTERS_DATA.md](ART_FILTERS_DATA.md).

---

## 1. Identity: what the pipeline knows about a filter

An ART filter is a Picture Mode entry, not a separate program.

```text
Picture Mode validator 0x604da7bc (setting 0x6f)
  main list 0x604bc4f4, 64-byte entries, code at +0
  alt list  0x604ae834, one GUI word per entry
  main size at record +12, element at +14
```

The selected entry gives a **GUI** value (the alt word) and a **code** (the
main entry's first u32). The image job carries two forms of the key:

| Field | Value | Meaning |
|---|---|---|
| `job+0x2c2c` | `0x01VV00MM` | ART identity: marker `01`, variant `VV`, code `MM` |
| `job+8` (source `01 VV MM 00`) | `00MMVV01` as a u32 | the same identity in the other byte order |
| `job+21` / `job+25` | variant byte | read by the chain (`job+4` + 21) |
| source `+8/+9/+10` | `01`, variant, code | copied by constructor `0x603807d0`; recomposed to `job+0x2c2c` at `0x60380926` |

Codes `0x64..0x6d` and `0x77..0x7c` are the 16 stock ART families;
`0x6e..0x76` are hidden codes inside the stock ART range; `0x59..0x63` are
hidden codes outside it. The tone selector's ART branch is gated on the key
being `x01VV00MM` with `MM` in `100..124` (`0x64..0x7c`).

---

## 2. Pipeline order

For an ART still job the stages run in this order (addresses are runtime):

1. **Picture Mode selection** - validator `0x604da7bc`, settings layer.
2. **Snapshot / job construction** - `0x60418b7f` builds the 32-byte source
   struct; `0x603807d0` copies it and writes the identity.
3. **Parameter stage** `0x603dff6b` for ART types
   (`0x603e02eb` / `0x603e031e` -> `0x603dff6b`):
   1. **Gradation curve selection** - wrapper `0x603df605`, selector
      `0x603df05c`.
   2. **1024-point remap** - `0x603df5d1` through `0x6050f3a8`.
   3. **Highlight & Shadow** - gate `0x6037cde5`, transform `0x6037d151`.
   4. `0x603df76b`.
   5. **Toning lookup** - `0x603dfe2f` -> `0x603dfd00`.
   6. `0x603dcf9f`.
4. **Colour parameters** - `0x603dd0c3`, switch `0x603dd128`, packer
   `0x603dd053`.
5. **Colour matrix** - `0x603dbf28`.
6. **Coefficient records** - `0x603de54d`, switch `0x603de57d`, consumer
   `0x603c59cf`.
7. **Register records** - selector `0x603d8873`, switch `0x6053b738` (key-8),
   unpack `0x603d8a4e`.
8. **Processing chain** - builder `0x60384438`, dispatch `0x6052dbb0` then
   `0x6052dab0`, slots at `job+0x2ae8`, consumer `0x60381146`.
9. **Art Effect modules** - `job+0x1a` router (frame, shade, blur, star,
   Soft Focus, Pin Hole).
10. **Special passes** - per-filter conditional passes in the chain
    (Key Line, Watercolor, Diorama, Bleach, Instant Film, Grainy, ...).

The tone curve is selected first, but the chain can install special tone
passes afterwards (Key Line `0x501`, Watercolor `0x601`, Instant Film `0xb00`).

---

## 3. Stage reference

### 3.1 Gradation curve selection (`0x603df05c`)

Hook point used by `art_gradation`: `0x603df14e`
(`MOVBU (1797,a0),d0; EXTB d0`).

Inputs:

| Input | Where | Role |
|---|---|---|
| Gradation value | `job+1797` | `-1` Low Key, `0` Normal, `1` High Key, `2` Auto, `3..23` extended/user |
| Auto flag | `job+1798?` / property `0x9961/0` | the `2` value means Auto |
| Identity | `job+0x2c2c`, `job+8` | ART hash `0x6053e22c` for Normal |
| Auto predicate | `job+16`, `job+28`, `job+48` | scene statistics for the Auto curve |

Stock behaviour:

- Normal (`0`) ART key -> ART hash -> the filter's fixed curve, or a special
  pass (Key Line, Watercolor, Instant Film, Grainy sub-mode).
- High Key `1` -> `0x6050af06`; Low Key `-1` -> `0x6050b106`.
- Auto `2` -> predicate `0x603e4156` -> `0x60509106` if true, identity
  `0x60508f06` if false. **Auto never returns the ART curve.**
- Contrast is ignored for ART keys (`job+8` byte 0 is `0x01`).
- The fall-through normal path for ART keys also runs the Auto predicate; the
  Contrast/per-mode offset code is not reached.

Extended Gradation (`art_gradation`) replaces the fixed ART curve for raw
values `3..N` with the curve bank at `0x600d9600`, user curves at
`0x600dec00`/`0x600dee00`, and extends the shared validator list.

Neutralisation: set Gradation to Normal and leave the filter's curve table at
its measured value, or replace the curve with identity (`0x60508f06`).

### 3.2 1024-point remap (`0x603df5d1`)

Table `0x6050f3a8`, 1024 u16, identity in stock. Runs only when
`job+14 & 0xfff0` is `0x30`/`0x40` and `job+1610 >= 0xb00`. If you ever patch
this table it remaps the Gradation curve (extended included) before H&S.

### 3.3 Highlight & Shadow (`0x6037cde5`, `0x6037d151`)

- Gate record at `job+1512`, flag byte at record `+122`.
- Numeric fields at record `u16[2]/[3]/[4]` are HIGH/MID/LOW, but the measured
  behaviour shows they only gate; the shaping values come from the parameter
  block at `context+64` (`+4/+6/+8` = highlight/midtone/shadow).
- It composes with whatever curve step 3.1 produced, including extended
  Gradation. Watercolor Normal can set a flat-white flag and return before
  H&S; extended Gradation bypasses that flag.

### 3.4 Toning (`0x603dfe2f` -> `0x603dfd00`)

Separate stage after the tone curve and H&S. Mono/colour toning vectors are
selected per filter by a hash (`0x6053e67c` family). Grainy Film's grey look
comes from here (handler `0x603dfd4a`), not only from its chain. The default
handler `0x603dfdc7` also returns a mono vector when the caller's mono flag
(`job+1801`) is set.

Existing code patches: `patch_keyline_mono.py` (Key Line II toning entry),
`patch_grainy_color.py` (Grainy toning entry + a photo-pass compare).

### 3.5 Colour parameters A/B (2 x 6 s16)

This is the stage the user asked about.

```text
selector 0x603dd0c3   switch 0x603dd128
packer   0x603dd053
A[0..5] -> request +100..+110
B[0..5] -> request +112..+122
Dramatic Tone: 0x603dd0aa clears all 12
Cross Process: extra handling after this stage, 0x603dd444
```

What is proven:

- The tables are 12 bytes each: six little-endian s16 values.
- The write order is A first, then B, not interleaved.
- The 12 words are written into the request block at `+100..+123`.
- Pop Art I has the largest A `(53, 76, 100, 56, -1, 48)` and B
  `(1, 8, 10, 0, 22, -10)`; Diorama is next.
- Normal picture modes use A = all zero, B = `(-1, 8, 0, 0, 0, 0)`.
- The default ART table `0x6051b032/b03e` is shared by many filters (and
  normal modes).

What is not known:

- **No CPU reader of request `+100..+123` was found.** The values are proven
  written, but how the ISP or a DMA/opaque path consumes them is unproven.
- Their units, scale and visual meaning are unknown. The leading hypothesis is
  a saturation / hue-sector control (A and B could be two hue axes or gain and
  offset), but that is **I**, not proven.

Safe way to find out: change one word at a time at the table address (for
example Pop Art I `A[0]` at `0x6051b0f2`, file offset `0x4fa0d2`) from `53` to
`0`, then compare live view and a saved photo. Repeat for `B[0]` at
`0x6051b0fe` / file `0x4fa0de`. `patch_art_styles.py` exposes `colour_a` /
`colour_b` as raw lists.

Neutral value: A = `[0]*6`, B = `[0]*6` for a pure zero; the stock normal-mode
B is `(-1, 8, 0, 0, 0, 0)`, not zero.

### 3.6 Colour matrix (`0x603dbf28`)

3 x 3 s16, `256 = 1.0`. Only Pop Art I/II have their own matrix
`0x6051affc`, a mild saturation boost (about +6%). Identity is
`256,0,0, 0,256,0, 0,0,256`. Editable through `patch_art_styles.py` `matrix`
(Pop Art only).

### 3.7 Coefficient records (`0x603de54d`, switch `0x603de57d`)

Record = 13 u32 pointers (52 bytes):

- `pointer[0]` = coefficient block, stored at request `+16`;
- `pointer[1..12]` = shared luminance row table `0x6051a7a8`.

Consumer `0x603c59cf` uses the breakpoint table `0x6051b334`
(`1280,1536,...,4096`) and, for group `n` (0..11), interpolates one u16 from the
row table and writes three signed u16:

```text
group n starts at block + 0x0c + 0x1c*n
dest[3n+k] = (interp * i16(block + 0x0c + 0x1c*n + 2k)) >> 8    k = 0..2
```

Only these 6-byte windows are proven read:
`+0x00c, +0x028, +0x044, +0x060, +0x07c, +0x098, +0x0b4, +0x0d0, +0x0ec,
+0x108, +0x124, +0x140`.

Important: Partial Color, Bleach Bypass II and most Instant Film entries have
`(0,-768,0)` in those windows; their distinctive look is in the **unproven**
header/tail bytes. Editing only the proven windows mostly changes a constant
scaling term. The windows are editable as `coefficient_windows` in
`patch_art_styles.py` (experimental), and `--probe` prints the 12 triples.

### 3.8 Register records (`0x603d8873`, switch `0x6053b738`)

100-byte record = two identical 50-byte rows:

```text
A[16] | B[16] | S | C[16] | pad
W[i] = (C[i] << 16) | (B[i] << 8) | A[i]     i = 0..15
```

- Selector `0x603d8873`, switch `0x6053b738` on key-8.
- `0x603d8a4e` unpacks: scalar `S<<16` to `job+0x130`, `W[i]` to
  `job+0x134 + 4*i`.
- `0x603ca2a1` copies the record verbatim to request `+29..+128`.
- Downstream 14-dword reads link it via `0x60396ead`, `0x60396ec8`,
  `0x60396f8b`, `0x60396fb8`.

Distinct records: Pop Art I `0x604f8f96`, Pop Art II `0x604f9252`,
Pale & Light I `0x604f91ee`; shared common `0x604f8f32`; shared late
`0x604f8ece`. Editable as raw 24-bit `register_words`; visual meaning is
unknown and the editor treats it as experimental.

### 3.9 Processing chain (`0x60384438`)

Builder fills 12-byte slots at `job+0x2ae8`:

```text
slot word 0 = module entry point
slot word 1 = flags pointer from 0x60388c36(job+0x10)
counts at job+0x2c30 / job+0x2c32
append  0x603830c6
consumer 0x60381146, modules called with CALLS (a1)
```

Dispatch:

```text
secondary hash 0x6052dbb0 (16 entries) checked first
  hit -> its handler wins
  miss -> primary hash 0x6052dab0 (32 entries)
variant-3 keys are outside both ranges -> generic handler
```

Residuals are `key - 4`, `key - 8` or `key - 11` depending on the branch. The
generic handler is `0x60384ec7`.

Fields that alter insertion: `job+16`, `job+21` (variant), `job+0x2c45`,
`job+0x2c38`, `job+0x2c20/24/28`, `job+0x2c4c`.

The chain is the main source of the "weird" look: grain, blur, frame, Key Line,
Watercolor passes, bleach and Instant Film passes, Diorama, etc. The module
semantics and pass IDs are in [ART_MODULE_CATALOG.md](ART_MODULE_CATALOG.md).

Neutralisation: repoint the filter's dispatch entry to `0x60384927` (secondary
miss) or `0x60384ec7` (generic). Do not edit shared worker helpers
`0x6037d71e`, `0x6037d7f7`, `0x6037db33`, `0x60396713`, or the shared pointer
tables.

### 3.10 Art Effect modules (`job+0x1a`)

The Art Effect value (slot-21 picker, per family) routes extra modules:
frame installer, blur/shade/star installers, Soft Focus and Pin Hole handlers.
Setting Art Effect to **Off** removes these. The routing table and the
per-value modules are in [ART_MODULE_CATALOG.md](ART_MODULE_CATALOG.md) and
[ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md).

### 3.11 Special tone passes

| Pass | Selected at | Curve |
|---|---|---|
| Key Line `0x501` | `0x603df2dc` | flat `0x6053d3b4` |
| Watercolor `0x601` / sub `0x100`/`0x40` | `0x603df2f5` / `0x603df319` | identity |
| Instant Film `0xb00` | `0x603df37a` | clipped `0x6050e9a2` |

### 3.12 Grain strength (`0x60388813`)

Selected by flag `0x80000`. Reads signed byte `job+0x15d4`, clamps to
`-5..+5`, picks a callback family from sign table `0x6052dc30`, and uses
divisor table `0x604fb35e` (`928, 952, 976, 1000, 1024, 246, 258, ...`) to
compute `d2 = 0x100000 / divisor`, `d3 = 0xc00`. Strength `0` uses
`0x60388856` (`d3=0`, `d2=0x400`: effectively no grain).

Do not patch the shared flag/divisor tables to tune one filter; force
`job+0x15d4` at its source if you need a clean strength change.

---

## 4. Per-filter look sources

This is what each family is known to use. "Special" means code-driven, not a
plain table.

| Filter (code) | Distinctive processing (proven or decoded) |
|---|---|
| Pop Art (0x64) | own colour matrix, largest colour A, distinct register records |
| Soft Focus (0x65) | blur-family handler; own curve/colour/register |
| Pale & Light (0x66) | distinct register record; own curve/colour |
| Light Tone (0x67) | own curve/colour; shared register record |
| Grainy Film (0x68) | grain modules (`0x60388169`, `0x60388295`, `0x603884e2`), mono toning; conditional curve for sub-mode `0x100` |
| Pin Hole (0x69) | shared colour table; own curve; vignette/frame-family modules |
| Diorama (0x6a) | Diorama setup `0x6038619b`/`0x6038605d`, blur/local-contrast passes; own colour A |
| Cross Process (0x6b) | extra handling `0x603dd444` after colour stage |
| Gentle Sepia (0x6c) | default colour table; sepia/toning passes |
| Dramatic Tone (0x6d) | clears all 12 colour words (`0x603dd0aa`); own chain |
| Key Line (0x77) | line/threshold passes `0x501..0x505`, flat tone pass |
| Watercolor (0x78) | wash passes `0x600..0x602`, texture pass, identity tone pass |
| Vintage (0x79) | vintage final pass, short chain |
| Partial Color (0x7a) | hue/strength data in coefficient header/tail (not fully proven) |
| Bleach Bypass (0x7b) | bleach passes `0xa00..0xa02` |
| Instant Film (0x7c) | texture pass, multi-pass `0xb00..0xb04`, clipped tone pass |

Shared tables make some edits global: Diorama I/II, Pin Hole II/III,
Dramatic Tone I/II (curves); Pin Hole I/II/III, Diorama I/II, Watercolor I/II
(colour); the default colour table (many filters and normal modes); Pop Art
matrix I/II.

---

## 5. How to neutralise one filter, step by step

1. **Record the baseline.**
   ```sh
   python3 tools/patch_art_styles.py STOCK.BIN --probe  > /tmp/probe_stock.txt
   python3 tools/patch_art_styles.py STOCK.BIN --modules > /tmp/modules.txt
   ```
   Note the filter's curve, colour A/B, matrix, register record and shared
   groups.
2. **Neutralise the editable tables** in a `STYLES.json`:
   - `curve`: identity `"0:0 255:255"` (or a deliberately chosen base curve);
   - `colour_a` / `colour_b`: zero (or the normal-mode B `(-1,8,0,0,0,0)`);
   - `matrix`: identity if the filter has one;
   - `register_words`: copy from a neutral reference, not blindly zero.
   ```sh
   MN10300_BIN=~/toolchains/mn10300-elf/bin \
     python3 tools/patch_art_styles.py STOCK.BIN /tmp/styles.BIN STYLES.json
   ```
3. **Remove the chain modules.** In the dispatch hash (`0x6052dbb0`,
   `0x6052dab0`), find the filter's key/residual entry and repoint the handler
   to `0x60384927` (miss) or `0x60384ec7` (generic). This removes grain, blur,
   frame, Key Line, Watercolor, bleach and Instant Film passes in one edit.
4. **Set Art Effect Off** for that filter so the `job+0x1a` router installs
   none of the frame/shade/blur/star/Soft Focus/Pin Hole modules.
5. **Toning.** If the filter is still mono or tinted, patch its toning hash entry
   (see `patch_keyline_mono.py` / `patch_grainy_color.py`) or bypass the toning
   call at `0x603dfe2f`.
6. **Check live view and a photo separately.** Live view and the saved still
   use the same selector but different job construction; a change that works in
   one may not in the other.
7. **Verify in OM-Emu** with the text harness and a saved frame, then on the
   camera one filter per build.

Do not do all filters in one build. Shared tables mean one edit can change
several filters and normal picture modes; one filter per build keeps the result
traceable.

---

## 6. What remains unknown

- Visual meaning, units and reader of colour A/B.
- Register word semantics.
- Coefficient header/tail semantics (where Partial Color, Bleach II and
  Instant Film really differ).
- Sharpness for ART filters and the pixel-level grain kernel.
- Exact per-mode availability predicate for SCP cells.
- Which job field ultimately selects some Art Effect modules, and the full
  meaning of `job+0x2c38`, `job+0x2c45`, `job+0x15d4`.
