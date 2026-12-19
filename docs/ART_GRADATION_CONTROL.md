# ART filters with Gradation tone control

Goal: an ART filter's tone curve is controlled by the camera's Gradation setting,
in real time, using the full Gradation list - Auto, High Key, Normal, Low Key,
the 19 extended curves and the Custom1/Custom2 user curves - the way picture
modes behave.

Status: static design, no camera test. Related: `ART_FILTERS.md`,
`ART_STYLE_EDITOR.md`, `patch_art_gradation.py`, `modcore.py` (user curves).

## What the stock selector does (E-M1 III 1.6)

Function `0x603df05c` builds the job key (`0x01VV00MM`) and then reads
`job+1797` = the Gradation raw value:

| `job+1797` | Stock action |
|---:|---|
| `1` | return High Key curve `0x6050af06` |
| `-1` | return Low Key curve `0x6050b106` |
| `2` | Auto path via `0x603e4156` |
| `0` | key dispatch at `0x603df177` |

The raw-0 dispatch is a 128-entry open-addressing hash at `0x6053e22c`
(8-byte entries `{residual, handler}`, index `(key - 11) & 127`, linear probe,
bound `0x6053e62c`). ART keys reach their art handler, which returns a fixed
256-point curve from `0x6050b306..0x6050eda2`.

Consequences:

- High Key, Low Key and Auto are resolved **before** the ART branch, so they
  already override ART curves at the code level.
- Whether they reach an ART job in practice depends on `job+1797` being set
  from the menu while an ART filter is active. That is a probe, not a fact.
- The ART handler wins only for raw 0 (Normal).
- Some handlers return pass-specific curves before their fixed one:
  Key Line pass `0x501` (flat white `0x6053d3b4`), Watercolor pass `0x601` or
  sub-mode `0x100`/`0x40` (identity), Instant Film pass `0xb00` (clipped
  `0x6050e9a2`), Grainy sub-mode `0x100`. Any override must preserve these.

## What already exists

`tools/patch_art_gradation.py` hooks `0x603df14e` (the `job+1797` read) with a
stub that returns the extended curve for raw values `3..21` and the user curves
for the Custom slots. The hook runs before the stock branch, so it applies to
any picture mode - including ART - provided `job+1797` carries the value.
Camera tests (1.716/1.719/1.740) proved the curves reach live view and photos
in picture modes.

## Verified in the emulator (call harness)

The tone-curve selector can be called directly with a crafted job in OM-Emu
(no camera, no flashing): write the key bytes `01 VV MM 00` at `job+8`, the
picture key at `job+0x2c2c` and `{contrast, gradation}` at `job+1796`, call
`0x603df05c`, and read the returned `a0`.

| Key | Gradation | Stock | `art_gradation` (global) | `--art-only` |
|---|---:|---|---|---|
| Soft Focus `0x01010065` | Normal `0` | `0x6050b306` | `0x6050b306` | `0x6050b306` |
| Soft Focus | High Key `1` | `0x6050af06` | `0x6050af06` | `0x6050af06` |
| Soft Focus | Low Key `-1` | `0x6050b106` | `0x6050b106` | `0x6050b106` |
| Soft Focus | extended `3` | `0x6050b306` | `0x600d9600` | `0x600d9600` |
| Soft Focus | Custom1 `22` | - | `0x600dec00` | `0x600dec00` |
| Soft Focus | Custom2 `23` | - | `0x600dee00` | `0x600dee00` |
| Pop Art / Grainy / Watercolor | extended `3` | own curve | `0x600d9600` | `0x600d9600` |
| normal picture mode `0x0200001a` | extended `3` | `0x60509706` | `0x600d9600` | `0x60509706` |

So Normal keeps the Art filter's own curve, every other Gradation value
overrides it, and `--art-only` leaves normal picture modes stock.
`patch_art_gradation.py --art-only` builds this (needs `MN10300_BIN`).

## Camera UI (manual, p.111)

The photographer changes Gradation in the **LV Super Control Panel**: press
`Q`, move to the Gradation cell, turn the front dial (Auto / Normal / High Key /
Low Key, and after a mod the extended curves and Custom1/2). The manual states
that these settings are stored **separately for each picture mode**.

The owner confirms that on the E-M1 III the Gradation option is **not available
while an ART filter is active**. The image path honours Gradation anyway (see
above), so v2 has to enable the UI: either the SCP cell for ART modes or a
Gradation row in the ART settings screen. That is the current probe
(`ART_GRADATION_SCP.md`, `ART_GRADATION_OPTION.md`).

## Gaps

1. **Normal (raw 0)** still selects the ART filter's fixed curve instead of the
   normal Contrast-based curve. **Decided: keep it** (owner, 2026-12-17) - Normal
   means the filter's own look.
2. **UI availability**: whether Gradation can be changed while an ART filter is
   active (menu/SCP validator) is unprobed.
3. **Special passes** must keep their own curves (see above).
4. **Free space**: the Gradation extension lives at `0x600dc000-0x600df000`,
   which `patch_frame_switch.py` also targets; user curves sit at
   `0x600dec00`/`0x600dee00`. A roster manager must own these ranges.
5. **Real time**: the selector runs per job/frame, so a changed setting should
   update live view; needs an emulator or camera confirmation in ART mode.

## Design options

| Option | Normal (raw 0) behaviour | Risk |
|---|---|---|
| A. Minimal | For ART keys only, return a fixed neutral curve (`0x60509106`, Contrast 0) | Low; ignores the Contrast setting |
| B. Full | For ART keys, jump into the normal path `0x603df38b` so Contrast applies | Needs a trace of its register contract (`d1`, `d3`, `a1`) |
| C. Per-filter default | Each roster filter declares a default Gradation value; the photographer can still change it | Needs the roster schema only |

Recommended first build: **A + C**, then B once the normal path is traced.
Special passes are preserved because the stub only replaces the fixed-curve
return, not the pass-specific returns, if it is implemented at the handler's
fixed-curve immediate rather than at `0x603df14e`. That is a design choice to
prove.

## Probe plan

0. **UI verification**: menu/SCP text is readable headless on E139 with
   `node tools/art_ui_text.mjs 'wait:1500,ok,...'` (see `ART_UI_CAPTURE.md`), so
   the Gradation cell and its picker can be checked in the lab before a camera.
1. **Static**: confirm the `0x603df38b` normal path register contract and whether
   an ART key can be redirected there safely.
2. **Static**: find the Gradation validator/menu availability source for ART
   modes (same 14 settings records as `patch_art_gradation`).
3. **Emulator (OM-Emu)**: select an ART filter, open the Gradation menu/SCP,
   change it, and read `job+1797` plus the returned curve pointer.
4. **Camera**: one change per flash - ART filter + High Key, + Low Key, +
   extended curve, + Custom1 - checking live view and photo.

## Implementation sketch

- New generated mod `art_gradation_control`, options:
  `normal_mode` (`stock` / `neutral` / `contrast`), `art_only` (bool),
  `include_user_curves` (bool).
- Reuse the stub and menu-extension machinery of `patch_art_gradation.py`.
- Add ART-key detection from the key in `d1` (`0x01000064..0x0103007c`).
- Preserve pass-specific curves by overriding the fixed-curve return site, or
  by checking `job+12` pass codes for Key Line / Watercolor / Instant Film /
  Grainy before overriding.
- Resource ownership through the roster compiler: curve data, user slots,
  language strings, SCP icons.

## Decision

ART + Normal keeps the ART filter's own tone (owner, 2026-12-17). The extended
Gradation values and Custom1/2 override it; High Key, Low Key and Auto already
did. The minimal neutral-curve option is not used.

Extended values also override the ART special passes (Key Line, Watercolor,
Instant Film, Grainy sub-modes); Normal leaves them stock. Verified in the lab,
see `ART_GRADATION_PASSES.md`.

Camera confirmation (2026-12-17): baking the Faded Blacks curve into Grainy
Film I's tone table (`work/E1399999_grainy_faded.BIN`, version 1.790) visibly
changed the filter on the camera. That proves the ART tone table is applied;
the Gradation selection path itself still needs the UI.
