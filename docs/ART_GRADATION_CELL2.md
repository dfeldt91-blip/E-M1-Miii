# The Gradation SCP cell in ART mode, second pass: the value surface

Status: **investigated in OM-Emu and statically; the display chain is now mapped one
level further; no patch built.**
This pass started from [ART_GRADATION_CELL.md](ART_GRADATION_CELL.md) sections 11-15
(the title path and the HLE record writer) and attacked the part that was still open:
the **value** shown inside the cell. The result is a precise negative: the cell text
follows the **selected slot index** at object `+0x810` late in the build, and the
slot-22 placeholder case is what produces the dash. No data edit and no title-record
edit can change it. No safe stock-byte-verified site for the whole fix was found, so
no patch tool was built.

Firmware: official 1.6 `OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`),
runtime base `0x60021020`, blob B `0x60c6c000`. Nothing was flashed. All runs are
stock E139 in `~/om-emu` with a one-mod `mods.json` pack or a write inside a running
session; the packs were built from `work/main_runtime.bin` in `/tmp` only.

Related: [ART_GRADATION_CELL.md](ART_GRADATION_CELL.md),
[ART_GRADATION_SCP.md](ART_GRADATION_SCP.md),
[ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md),
[ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md), [ART_UI_CAPTURE.md](ART_UI_CAPTURE.md).

---

## 1. What was already proven (not redone)

* The cell's title comes from a per-cell runtime record; the ART record is
  `{0x5ae, 0, 2}` and the Natural record `{0x248, …}`.
* The record is written by the builtin `memcpy` HLE stub along
  `0x61b0fcf8 -> 0x621fff80 -> 0x62249c7c`.
* The source block is filled by the 8-byte map lookups at `0x60e08ec6/0x60e08ed4`;
  the ART title map is `0x611f0f6c` (Art Effect names), the normal-mode map
  `0x611f0d3c` (Gradation).
* The SCP id array, the template row id, the tone tables, the ART flag and the
  master resource row `0x17` were all ruled out as display inputs.

## 2. New: the title-record builder is a per-slot switch

The consumer at `0x60da1749` only turns the record into cell-view `+0x82`. The
record itself is built by `0x60e1a4cf`:

```text
60e1a4d9  MOV a0,d0 / ADD 0x818,d0     ; record = object + 0x818
60e1a4eb  ADD 0x810,a2                 ; a2 = object + 0x810
60e1a4ef  MOVHU (a2),d0                ; d0 = selected slot index
60e1a4f8  CMP 29,d0 / BLE 0x60e1a4ff
60e1a500  MOV 0x611f366c,a0
60e1a506  MOV (d0,a0),a0               ; 30-entry jump table, index = slot
60e1a508  JMP (a0)
```

So the title source is a **switch on the selected slot**, not on the setting id.
The jump table `0x611f366c` (30 entries):

| slot | handler | slot | handler | slot | handler |
|---:|---|---:|---|---:|---|
| 0 | `0x60e1a50a` | 10 | `0x60e1a75c` | 21 | `0x60e1a681` |
| 1 | default `0x60e1a861` | 11 | default | 22 | `0x60e1a790` |
| 2 | `0x60e1a548` | 12 | `0x60e1a837` | 23 | `0x60e1a7e1` |
| 3-5 | default | 13-16 | default | 24-25 | default |
| 6-7 | `0x60e1a837` | 17 | `0x60e1a59f` | 26 | `0x60e1a776` |
| 8-9 | `0x60e1a561` | 18-19 | default | 27 | default |
| | | 20 | `0x60e1a631` | 28 | `0x60e1a837` |
| | | | | 29 | `0x60e1a743` |

The default handler `0x60e1a861` is the one that reads `object+0x810` again and
selects map `0x611f11e4` (count 15) - the generic "setting name" map.

### 2.1 The slot-22 case `0x60e1a790`

```text
60e1a797  MOV 111,d0 / CALL get       ; picture mode (0x6f) -> (28,SP)
60e1a7a3  MOV 0x16f,d0 / CALL get     ; MODE_ART_EFFECT_TYPE_DRAMATIC_TONE -> (40,SP)
60e1a7af  CMP 6,d0                    ; PM 6: read 0xd3 into (28,SP)
60e1a7c1  CMP 7 / CMP 3 / CMP 12     ; any -> map
60e1a7cd  CMP 17 / (40,SP)==2        ; Dramatic Tone II -> map
60e1a7d7  MOV 0x611f0fbc,d0 ; count 4 ; BRA 0x60e1a86f
60e1a830  MOV (24,SP),a0 / CLR d0 / MOVHU d0,(a0)   ; else record[0] = 0
```

For an ART picture mode other than those (Key Line `0x12`, Pop Art `8`, …) the
case writes **zero**: blank title. That is the title half of the owner's report.

### 2.2 The slot-21 case `0x60e1a681`

```text
PM in {7,0,1,2,5,3}  -> map 0x611f0d3c, count 6   ; Gradation
else                -> 27-entry table 0x611f1034 keyed by PM,
                       then 31-entry table 0x611f344c,
                       then Art Effect map 0x611f0f6c, count 10
```

This is the only slot whose case selects the Gradation map, and it selects the
Art Effect map instead in ART - matching the measured `0x248` vs `0x5ae`.

## 3. New: the cell contents are a re-rendered 128x43 surface

The drawn cell is a bitmap op, not a text op. In the Natural run with the tone
cell selected (`ok right right right down down right`):

```text
{"op":"bitmap","x":551,"y":181,"record":0x621f011c,"data":0xa315155c,
 "width":128,"lines":43,"fmt":11,"layer":1}
```

`0xa315155c` is the pixel data of **format-14 icon 6341** in the block-1 icon
blob (`word 4` table at `0xa35b65d0`; descriptor `0xa31519c4`, 128x43, data
`0xa315149c`, so the blit starts `0xc0` bytes into the data). The same data
pointer is used for Normal and High Key, and the rendered content changes
("Normal" -> "High"), so this is a scratch surface re-rendered per value, not a
static icon. Its text is drawn off-screen: no `text` draw op carries
`Normal` or `Effect Off` (the `--` strings drawn in other cells are separate
text buffers reached through cell-view `+0x9c`), and `trace:mem` on the language
strings `Gradation Normal` (`0xa402c054`), `Art Effect Off` (`0xa404ca40`),
`Normal` (`0xa40310e4`) and `Effect` (`0xa40310c4`) records **zero** reads while
the SCP is drawn. That is why text-level and string-table patches cannot reach
the cell.

## 4. New: the cell text follows the slot index, late

All runs: ART Key Line (direct `call:0x507ff8e5:d0=0x6f,d1=0x604bc9f4`),
`art_gradation_scp` pack, then `ok right right right down down` to the patched
slot-22 cell. Writes are done at a stop (`sim.write` from the driver, or a
`write:` token), then the step is resumed and the screen captured.

| # | Change at the stop after the slot-22 case (`0x60e1a88c`) | Result: top-left title | Result: highlighted cell |
|---:|---|---|---|
| 1 | force `object+0x810 = 21` | blank | **`Effect Off`** (was `─`) |
| 2 | force record `[0x61b0fcf8] = 0x248` | **`Gradation`** | `─` (unchanged) |
| 3 | force `id[21] = 0x69` (`object+0x58+42`) | blank | `Effect Off` (no change from 1) |
| 4 | boot pack `0x611f0f70: 0x5ae -> 0x248` | `Gradation` | `Effect Off` (unchanged) |
| 5 | boot pack: swap template rows 21 and 22 | no visible change | no visible change |
| 6 | boot pack: master Gradation large icon `0x207 -> 0x208` | no change | no change |

What each rules out:

* Row 1 proves the cell text is chosen by the slot index at `+0x810` **after**
  the title case ran; it is not tied to the physical cell position.
* Row 2 proves the record only feeds the top-left title: a correct Gradation
  title leaves the dash in place.
* Row 3 proves the id array is not consulted by the cell text even when the
  renderer is switched to the tone slot.
* Rows 5-6 prove neither the template row content nor the master icon row is
  the source (the row swap is the stronger form of the old experiment 2).

A two-stop probe (`break:0x60e1a4ef,0x60e1a88c`, force the slot at the first
stop to 21, dump `object+0x800..+0x1200` at the second) shows that only the two
fields `+0x810` (slot) and `+0x818` (title record) change, `0x15 00` and
`ae 05 00 00` instead of `00 00` and `3c 0d 00 00`. Since writing `+0x818`
alone does not change the cell (row 2), the cell follows `+0x810`: the renderer
keeps its own per-slot source, outside the record block.

## 5. Root cause

```text
SCP cell draw
  selected slot index at object+0x810
    -> title record builder 0x60e1a4cf, switch 0x611f366c[slot]
         slot 22: placeholder case 0x60e1a790
                    non-special PM -> record[0] = 0   (blank title)
         slot 21: tone case 0x60e1a681
                    ART -> Art Effect map      (0x5ae "Off")
                    normal -> Gradation map    (0x248 "Gradation")
    -> top-left title = GetString(record[0])
  cell text/icon surface (128x43)
    -> also selected by the slot at +0x810, not by the record, the id array,
       the template row or the master resource lists
    -> slot 22 = placeholder  -> dash
```

The owner's `0x69` in the SCP id array is used only by the cursor/OK path (the
picker). The display half is entirely slot-driven, and slot 22 is a placeholder
in both its title case and its cell renderer. Pressing OK opens the Gradation
editor because the picker uses the id; the cell stays blank because the display
never does.

## 6. Why no patch, and what a fix needs

A patch would have to change the slot-22 renderer to show the Gradation value.
The measured options are:

1. **Write `+0x810 = 21` inside the slot-22 case** (row 1). It gives the Art
   Effect text (`Effect Off`), not Gradation, because the tone renderer's ART
   branch is picture-mode-gated. It also duplicates slot 21 on screen.
2. **Patch the tone renderer's ART gate** so that slot 21 renders Gradation in
   ART. The gate is in code we have not located: the cell text is produced
   off-screen and no text/string read is visible from the CPU side, so it cannot
   be traced with the current lab hooks.
3. **Patch the value renderer's per-slot dispatch** (the slot-22 entry) to call
   the Gradation formatter with the `0x69` setting. Same problem: the dispatch
   was not located.

The title-only change at `0x60e1a790` (always select `0x611f0d3c` with a matching
key) is a safe, stock-byte-verified edit, but it only changes the top-left title
to `Gradation` and leaves the cell dash (row 2), so it does not meet the goal and
was not shipped. The exact stub would be:

```text
60e1a790  80 01               MOV 1,d0
60e1a792  42 1c               MOV d0,(28,SP)      ; key present in 0x611f0d3c
60e1a794  fc cc 3c 0d 1f 61   MOV 0x611f0d3c,d0
60e1a79a  42 08               MOV d0,(8,SP)
60e1a79c  9f 06               MOV 6,a3
60e1a79e  cc ce 00            JMP 0x60e1a86f
```

## 7. Ruled out in this pass

| Site / input | Idea | Test | Result |
|---|---|---|---|
| Record `[object+0x818]` | title record drives the cell | write `0x248` at `0x60e1a88c` | title changed, cell unchanged |
| SCP id array `id[21]` | the cell reads the id under the forced slot | write `0x69` while `+0x810 = 21` | cell unchanged (`Effect Off`) |
| Art Effect map `0x611f0f6c` | map value drives the cell text | boot pack `0x611f0f70 -> 0x248` | cell unchanged |
| Template rows 21/22 | row content is the formatter | boot pack full 22-byte row swap | no visible change |
| Master row `0x17` large icon | icon list drives the cell surface | boot pack `0x207 -> 0x208` | no visible change |
| Language strings | the surface text is a language string | `trace:mem` on the four candidate strings | zero reads |
| Bitmap buffer `0xa315155c` | text is written into the surface by the CPU | `trace:mem:…:w` | zero writes |

## 8. Reproducing

All commands run in `~/om-emu` (or with the drivers in `/tmp/agc`, built for this
pass; nothing in the repo was changed except this document).

```sh
# visible text of the SCP with the tone cell selected (Natural)
node /tmp/agc/text.mjs 'wait:3000|ok|right|right|right|down|down|right'

# ART Key Line, patched slot 22, then a write at the 0x60e1a88c stop
node /tmp/agc/force.mjs \
  'wait:3000|call:0x507ff8e5:d0=0x6f,d1=0x604bc9f4|break:0x60e1a88c|ok|right|right|right|down|down|break:off' \
  '/tmp/agrad/scp_pack2.json#art_gradation_scp'
#   WRITE_SLOT=21                    -> cell becomes Effect Off
#   TITLE=0x248                     -> top-left title becomes Gradation

# title case map edit
python3 /tmp/agc/mkpack.py /tmp/agc/artmap248.json 0x611f0f70=4802
node /tmp/agc/text.mjs 'wait:3000|call:0x507ff8e5:d0=0x6f,d1=0x604bc9f4|ok' \
  '/tmp/agc/artmap248.json#lab_edit'
```

Useful finding for future probes: in Natural, slot 21 is reachable from slot 22
with `right` (`17 -> down 18 -> down 20 -> down 22 -> right 21`); in ART the same
`right` goes to slot 23.

## 9. Confidence and risks

* **High** that the cell text is slot-selected and independent of the id array,
  the title record, the template row and the master resource lists (six
  independent tests, two of them writes during a live build).
* **High** that slot 22's title case writes zero outside the special picture
  modes (`0x60e1a790` disassembly plus the measured zero record).
* **Medium** on the exact identity of the off-screen value renderer: its slot
  dispatch was inferred from the `+0x810` write, not located. A future pass
  should hook the icon-surface renderer or the GUI text primitive used for the
  surface, which this lab does not expose as a CPU-visible call.
* Any patch in this area changes the SCP drawing of every picture mode; the
  slot-22 placeholder is shared, and the tone renderer is shared with the Art
  Effect cell. Nothing here was tested on a camera.
