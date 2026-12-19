# Base ART filter and its clones

Status: **tool built from one declarative spec; lab runs in OM-Emu (E139);
no camera test, nothing flashed.**  Firmware: official 1.6
`OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`).  Tool:
`tools/patch_art_base_filter.py`.

Related: [ART_TONE_SLOTS.md](ART_TONE_SLOTS.md) (the SCP slot map this is
validated against), [ART_MENU_ADD.md](ART_MENU_ADD.md) (the roster extension),
[ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md) (the Gradation SCP
cell), [ART_GRADATION_CONTROL.md](ART_GRADATION_CONTROL.md) (the 25-option
Gradation list), [ART_GRADATION_PER_FILTER.md](ART_GRADATION_PER_FILTER.md)
(per-filter storage), [ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md) (the
resource graph).

## 1. The idea: one spec, one cell layout, N clones

The owner's requirement is that a filter is *described*, not coded:

> I want to tell the art filter: this is how it works - there are these cells
> with these options.

So `tools/patch_art_base_filter.py` carries a single `FILTER` spec:

```python
FILTER = {
    "id": "base",
    "identity": {
        "host_code": 0x68, "gui": 0x0c, "family": 0x16b,
        "icon_small": 0x1165, "icon_large": 0x113f,
        "clones": [
            {"id": "base_a", "name": "Base I",  "variant": 3,
             "values": {"gradation_index": 0}},   # Normal
            {"id": "base_b", "name": "Base II", "variant": 4,
             "values": {"gradation_index": 2}},   # High Key
        ],
    },
    "cells": CELLS,          # ONE shared layout (see section 2)
    "params": {"curve": "normal_contrast", "colour_a": "zero",
               "colour_b": "zero", "matrix": "identity",
               "coefficient": "stock", "register": "stock"},
    "chain": {"dispatch": "generic", "modules": []},
}
```

`CELLS` is a list of cell descriptions:

```python
{"slot": 22, "role": "gradation", "setting": 0x1cc,
 "property": [0x8eb9, 0],                       # value the cell shows/edits
 "direct": {"setting": 0x69, "editor": 0x17},   # OK -> editor for SETTING
 "label": "block2_name", "options": "gradation_25"}
```

* `slot` is the SCP template row (18..23, [ART_TONE_SLOTS.md](ART_TONE_SLOTS.md)
  section 1).
* `setting` is the id the per-picture-mode fill writes into that slot.
* `property` is `[id, index]` in the property map `0x604e4d90`, or `null`.
* `direct` is the direct-function record the OK handler must find for
  `setting`: the editor's setting id and editor class.
* `label` / `options` name the text and option-list sources.

The invariant enforced by `validate_spec()`:

* `cells` exists **only** at the top level.  A clone carrying its own `cells`
  key is refused (`clone … carries its own cell list; the layout is shared`).
* Every clone must be a different variant of the same host code, so the
  per-picture-mode fill routine produces the same six-slot group for all of
  them.
* Every cell must be a `(slot, setting id, picture-mode class)` combination in
  the measured rendering matrix of [ART_TONE_SLOTS.md](ART_TONE_SLOTS.md).
  Unknown combinations are refused; `--allow-unproven-cell` downgrades that to
  a printed warning.  Combinations measured blank (for example slot 22 with
  `0x69` in an ART mode) are always refused, with the evidence string.

Clone `values` are the only per-clone data: `gradation_index` selects the entry
of the live Gradation list that seeds the clone's per-filter storage slot.

## 2. The shared cell layout

| slot | role | setting | shown value | OK opens | evidence |
|---:|---|---:|---|---|---|
| 21 | Effect | `0x172` | ART effect title (`Off`) | Art Effect picker, editor `0x44` | ART_TONE_SLOTS 4/5 |
| 22 | Gradation | `0x1cc` -> property `0x8eb9/0` | Gradation value | Gradation picker, editor `0x17` | ART_TONE_SLOTS 5/6.1, 7 |
| 23 | Mono Color | `0x1ce` | Monochrome Color | Monochrome Color picker, editor `0x19` | ART_TONE_SLOTS 5/6.1 |

Slot 22/23 draw only in the mono-class Grainy Film mode - that is why the host
family is Grainy Film.  A clone is a later variant of it, so the family's
fill code gives every clone the same group.  The Gradation cell's property is
remapped to `0x8eb9/0` and its direct record redirected to setting `0x69`, so
the cell displays and edits Gradation while the picker lists the 25 options.

## 3. No special processing is inherited

Every clone key is `0x010V0068` with `V >= 3`.  The chain dispatch range
checks ([ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md)) reject any `0x0103xxxx`
and above, so all clones take the generic handler `0x60384ec7`.  The tone
selector's hash `0x6053e22c` has no case for those keys, so the normal Contrast
path runs.  The colour/matrix switches have no case either; the tool adds a
hash entry and a matrix branch for the clone keys that return a zero colour A/B
table and an identity matrix.  Coefficient and register records stay stock.
No Grainy grain, no Key Line/Watercolor/Instant Film conditional passes.

The Grainy Film *mode* is used only as the SCP host: its formatter is the one
measured to draw the slot-22/23 mono cells.

## 4. Patch sites

| What | Address | Where |
|---|---|---|
| Tone-selector hook (composed) | `0x603df14e` | main |
| Gradation get/set hooks (composed) | `0x602ca6a5`, `0x602ca6c1` | main |
| Per-filter table / stubs (composed) | `0x612ec010`, `0x612f0900`+ | blob B |
| 25-option Gradation lists (composed) | `0x600dc000`+ | main padding |
| Named entries (roster extension) | `0x612dcd20`+ | blob B |
| SCP slot-22 stub | `0x612e0000` | blob B |
| Direct-function list | `0x612e0100` | blob B |
| Slot-21 tone table (extended) | `0x612e2000` | blob B |
| Slot-21 title table (extended) | `0x612e2200` | blob B |
| Neutral colour/matrix tables and stubs | `0x612e4100`+ | blob B |
| Gradation cell property | `0x604e54c0` | main |

## 5. Lab results (OM-Emu E139, pack route)

Filled in from the runs.

## 6. What remains

* The ART select screen focus for extra variants of a non-Pop Art family wraps
  to Pop Art ([ART_MENU_ADD.md](ART_MENU_ADD.md) section 7): the entry is drawn
  by name but `ok` applies Pop Art.  Selecting the clone through the main
  Picture Mode list or the direct setting setter is what the lab can show.
* The variant byte is not a setting, so a direct PM set leaves the subtype at
  I; the clone-specific subtype cells are verified statically.
* Camera behaviour: nothing flashed.
