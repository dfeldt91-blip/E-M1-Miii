# Monochrome Creator in the Monotone picture-mode slot

Status: **patch built, emulator-checked, owner camera tests: grain works;
shading works dark-only, labels and picker memory still open; live-view bars in
this mode are an open pipeline-12 issue.** `tools/patch_mono_creator.py` turns
the stock Monotone Picture Mode into the Monochrome Creator pipeline (type 12)
and rewires the mode's two SCP cells to Film Grain and Shading (vignette).

## The patch

Picture Mode is setting `0x6f`. Its validator record `0x604da7bc`
`{0x6f, 0x80, list 0x604bc4f4, alt 0x604ae834, 1664 B, elem 64, type 6}` holds 26
64-byte entries `{u16 pipeline mode, u16 slot}`. Entry 5 is stock Monotone
`{5, 0, 1, 0}`; the parallel alt list holds its GUI value 3 at `0x604ae848`.

| Address | Size | Stock | Patched | Meaning |
|---|---|---|---|---|
| `0x604bc634` | 2 | `0500` | `0c00` | PM entry 5: pipeline 5 -> 12 |
| `0x604e4f90` | 4 | `f1950000` | `69f70000` | property map 0x80 -> `0xf769`/0 |
| `0x604e4f94` | 4 | `01960000` | `c9f70000` | property map 0x81 -> `0xf7c9`/0 |
| `0x604e4f9c` | 4 | `61960000` | `c9f70100` | property map 0x83 -> `0xf7c9`/1 (unless `--keep-colour`) |
| `0x604e5cca` | 1 | `00` | `01` | property map 0x3ce -> `0xf769`/1 |
| `0x604e5d02` | 1 | `00` | `01` | property map 0x3dc -> `0xf7c9`/1 |
| `0x604dc064` | 2 | `0500` | `0400` | 0x80 value count 5 -> 4 |
| `0x604dc0e8` | 10 | `29914d60000000000500` | `c0720d60000000000600` | 0x81 list -> `0x600d72c0`, count 6 |
| `0x600d72c0` | 6 | `ff...` | `00fffefdfcfb` | new 0x81 value list (0, −1 … −5) |

The table records the **flashed data-only variant** (6 negative values, no
code). The **current tool default** is the labelled variant instead: no list
change; a 22-byte stub at `0x600d729c` is hooked from `0x60419191` and negates
the stock 5-value shading with `NOT d0 ; ADD 1,d0` (d0 only). `--symmetric`
keeps the stock `[-5..+5]` list with no stub.

`+4` of the PM entry stays 1 (creator profile SET1). The alt value stays 3 by
default: the SCP Picture Mode stepper only accepts the stock simple values
0..7 and stores 7 (i-Finish) when the alt is changed to `0x39` (Mono Profile 1),
so the modified entry would no longer be selected. `--gui N` writes another
alt value for experiments; `--no-scp` applies only the pipeline edit.

All edits are in the plain main block; no `olycompress` blob is edited.
`tools/olyfw.py verify` passes and the E-M1 III emulator (OM-Emu) boots the
patched file, opens the SCP and selects the entry (`0x6f` stays 3).

## Why pipeline 12

The imgpro parameter builder `0x60418d51` reads the effective picture-mode type
from snapshot `+26087`:

```text
60419171  MOVBU (a2),d0
60419173  CMP 12,d0
60419175  BNE 0x6041919b       ; not Monochrome Creator -> skip
...       +26118 -> +5550     ; ucMonochromeCreatorLevel
...       +26119 -> +5551     ; ucMonochromeCreatorGranular
...       +26120 -> +5552     ; chMonochromeCreatorShading
```

Snapshot `+26118..+26120` are filled from properties `0xf7a9`, `0xf769`,
`0xf7c9`. Stock Monotone is type 5, so all three are discarded; type 12 is the
only type that keeps them. The look is the creator's, not Monotone's: the stock
Monotone filter (`0x82`/`0x80`), tone (`0x13b`) and contrast (`0x7e`) are not
read by the type-12 path.

## SCP controls

In Monochrome the SCP shows two Monotone parameter cells: "Color Filter"
(edits `0x80`/`0x82`) and "Monochrome Color" (edits `0x81`/`0x83`). The patch
remaps the property table `0x604e4d90` so those cells feed the creator:

- `0x80` -> property `0xf769`/0 = Film Grain. Its list is cut to `[0..3]`:
  Off / Low / Medium / High (the stock filter labels N / Ye / Or / R / G).
- `0x81` -> property `0xf7c9`/0 = Shading (vignette). Its list is
  `[0, -1, -2, -3, -4, -5]`: the camera's positive shading whitens and
  negative darkens, so the cell runs Off to darkest with no white side. The
  stock colour labels only fit the first five values; the sixth entry is
  blank.
- The old active settings `0x3ce`/`0x3dc` move to property index 1, which the
  snapshot does not read, so there is no second writer of the fields.

Verified in the emulator (OM-Emu, E-M1 III): moving the SCP cells writes
`0x80`/`0x81` (grain reached 1; shading walked 0..5) and the firmware getter
`0x6005fa9c(0xf769 or 0xf7c9, 0)` returns the same value; the hook and stub
decode as above. The lab stands in the image path, so the rendered
grain/vignette itself is not measured; a camera test is needed.

Caveats: the cell labels are still the stock Monotone filter/colour names
(renaming them would change shared language strings), and any other mode that
reads `0x80`/`0x81` keeps its stock behaviour because only the
`0xf769`/`0xf7c9` resolution changed.

## Camera results

| Build | Result |
|---|---|
| first `mono_creator` | Grain works fully (labels are the stock filter names). Shading works for part of the range, but the stock Sepia/Blue/Purple/Green toning of the colour cell still shows and changes together with it; the extra shading values have blank labels. |
| `0x83` decoupled | Colour no longer changes with the shading cell, but the picker still shows the stock names and the white side: Normal (0) was in the middle, white vignetting to its right, dark to its left, and the extra values were blank. |
| dark-only ramp, data only (flashed, sha256 `b5018983…`) | Works: the picker runs Off to maximum dark with no white side. Only "Normal" has a label (the other entries are blank), and the picker re-enters at Normal. |
| labelled ramp, d0-only negation stub (built, sha256 `aa511516…`, not flashed) | The picker keeps its five stock values 0..4, so every step has a label and the picker remembers its position; the stub maps them to Off..-4 (one step short of the theoretical -5). The stub decodes as `MOVBU (26120,a0),d0 ; NOT d0 ; ADD 1,d0 ; MOV (16,SP),a0 ; MOVBU d0,(5552,a0) ; MOV back,a0 ; JMP (a0)` and touches only d0, which the next instruction overwrites. |
| live-view bars | Three wide transparent bars at the lower left, on both the rear screen and the EVF, only in this pipeline-12 mode. They are present with and without the code stub, so they belong to the type-12 live-view path, not to this patch's edits. The emulator cannot reproduce them: the live-view image path is a stand-in, and the VSC/OSD registers are not reachable from the main CPU (`read:0x9C000000` fails E14), so scan-out timing and plane composition cannot be inspected here. |

The labels are still the stock Monotone colour names. Tested in the emulator
with no effect on the picker, so none is the live label source: the three
copies of the 5-entry label list (`0x60fb7600`, `0x60fb86f4`, `0x611d7bd4`),
the four generic "Normal" strings (`0x268`, `0x3b0`, `0x47b`, `0x64d`) and the
five "… Monochrome" strings (`0xb01`-`0xb05`). A separate UI edit is needed for
real Off/Light/…/Max labels.

## SCP architecture found on the way

`docs/GRAIN_PICTURE_PROFILES.md` recorded the SCP grid layout as the blocker.
The live cell source in the expanded GUI image is:

- `0x60e077d1` / `0x60e07808` copy the **first u16 of 42 rows** of
  `0x611d5c30` (stride 22) into the SCP object at `+88`. They are the cells'
  setting ids (`0x6 ISO`, `0x10 Strobe`, `0x9d Anti-Shake`, `0xcc1 Drive`,
  `0x10d Aspect`, `0x6f Picture Mode`, `0x7 Sharp`, `0x8 Contrast`,
  `0x3b Saturation`, `0x69 Tone`, `0x132 Effect Level`, `0x83 Monochrome
  Color`, ... 42 rows, `0x18 Expose` twice).
- The remaining 10 u16 of a row are the neighbour graph (cursor moves were
  followed with `MODE_SUPER_CONTROL_PANEL_CURSOR` 0x105).
- The cell set depends on the current Picture Mode (Monochrome shows `0x83`
  and `0x132`; Natural shows `0x7`/`0x8`).
- The OK handler `0x60e7bef5` dispatches on a display id at `0x61ea0508` and
  returns tuples: `(4,9)` Button Function, `(4,21)` from `0x564`, `(4,22)` Card
  Slot Settings from `0x469`, `(4,8)` Monochrome parameter picker, `(4,7)`
  default. Repurposing a row's first u16 changes the cursor id but not the
  picker the handler opens - that is why the property remap above was used
  instead of a row edit.

Tables that look like SCP sources but are **not read** by the running firmware
(memory traces in the emulator, at boot and at SCP open): the ten u32 ring
lists at `0x611cfecc`, the master resource directory `0x611eeb9c`, the
setting->SCP map `0x611c22b8`, the PM text lists `0x611ecc28`/`0x611ed420`,
the PM icon lists `0x611ec718`/`0x611ec9a0`, and the PM label list at
`0x61067a78`. They are inherited data from other bodies, which is why static
edits there had no effect. The per-mode editor choices come from the handler
and the display-id tables (`0x611d6290`, `0x611d62f0`, `0x611d6358`,
`0x611d63c0`, `0x611d6428`, `0x611d6490`, `0x611d6498`).

## Build and check

```bash
python3 tools/patch_mono_creator.py OLY_E_139_1600_0000_0000.BIN out/E1399999.BIN --version 0x16A0
python3 tools/olyfw.py info out/E1399999.BIN
python3 tools/olyfw.py verify out/E1399999.BIN
```

The mod is `mono_creator` in `builder/mods.json`. It was added
there directly because `tools/make_modpack.py` needs `MN10300_BIN` for
`patch_aspect.py`, which is not installed in this environment; regenerate the
pack with the toolchain to confirm.
