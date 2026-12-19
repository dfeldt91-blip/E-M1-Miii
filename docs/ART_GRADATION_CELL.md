# The Gradation SCP cell in ART mode: why it draws a dash

Status: **investigated in OM-Emu and statically; root cause proven; no patch built.**
The ART SCP cell that resolves to setting `0x69` (Gradation) draws a blank title and a
`---` value even though OK on it opens the Gradation editor. This document says why, with
the measurements, and what a fix would have to change.

Firmware: official 1.6 `OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`).
Runtime base `0x60021020`; blob B `0x60c6c000`. No firmware was flashed; every lab run is
stock E139 in `~/om-emu` (`node emu/bin/session.mjs --model E139 ...`) with at most a
one-mod `mods.json` pack or a RAM poke inside a running session.

Related: [ART_GRADATION_SCP.md](ART_GRADATION_SCP.md) (slot redesign),
[ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md) (the slot-22 + direct-function
patch), [ART_FILTERS.md](ART_FILTERS.md) (camera tests 1.729/1.730),
[ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md) (resource map),
[ART_UI_CAPTURE.md](ART_UI_CAPTURE.md) (reading GUI text).

---

## 1. Summary

* The SCP grid cell's title and value are **bound to the template slot**, not to the
  setting id stored in the SCP object's 42-entry id array. Slot 22 is a placeholder cell
  whose formatter always draws the blank title and `--`. Slot 21 is the tone cell: it
  draws Gradation in normal picture modes and the Art Effect in ART modes.
* The `0x69` id written by `tools/patch_art_gradation_scp.py` is used by the cursor and by
  the OK handler (`0x60e06267` -> `0x61ea0508`), which is why the picker opens. It is not
  used by the cell's display formatter, so the cell stays blank.
* The Gradation icon/text records (`0x611eeb9c` row `0x17` -> `0x611eb20c`,
  `0x611eb23c`, `0x611eb26c`) are **direct-function editor resources**. A memory probe
  shows they are read only when the Gradation editor opens, never while the SCP grid is
  drawn. That matches the 1.729/1.730 camera result (the grid never looks the art values
  up in those lists).
* No data-only fix exists. A fix needs a small code change that makes the ART tone group
  use the Gradation formatter for one cell (or that rebinds slot 22's formatter). The
  formatter dispatch was not located with enough confidence to patch it, so no patch
  tool was built.

---

## 2. What the owner sees

`tools/patch_art_gradation_scp.py` puts `0x69` into SCP slot 22 for ART picture modes and
appends a `0x69` record to the direct-function list. With that build, in ART mode:

* the cell at slot 22 has no title line and shows `---`;
* pressing OK opens `Gradation Normal` (the ordinary Gradation editor);
* one sub-dial step changes `setting:0x69` (`1 -> 2`, property `0x8eb9/0`) and the
  editor title becomes `Gradation High Key`;
* after confirming and reopening the SCP, the cell is still `---`.

So the picker half works and the display half does not. The question was which half the
cell display follows: the id, the value, or the slot.

---

## 3. The SCP tone group

The 42-row template `0x611d5c30` (stride 22) is copied into the SCP object at `+0x58`
(`0x60e077ed..0x60e077f8`), then `0x60e07844` rewrites selected ids. Rows 18..23 are the
tone group:

| slot | template id | formatter's role |
|---:|---:|---|
| 18 | `0x7` | Sharpness |
| 19 | `0x8` | Contrast |
| 20 | `0x3b` | Saturation |
| 21 | `0x69` | tone: Gradation in normal modes, Art Effect in ART |
| 22 | `0x132` | Effect Level placeholder |
| 23 | `0x83` | Mono Color |

In ART mode the fill routine sets slot 21 to an `ART_EFFECT_HYBRID_*` id (e.g. `0x363`)
and slot 22 to `0xc80` (no parameter) for most filters. The patched build changes slot 22
to `0x69`.

Cursor and OK read `object+0x58`:

```text
0x60e06267: d0 = *(object+0x32)              ; cursor
             d0 = *(object+0x58 + 2*d0)      ; cell id
OK handler 0x60e7bef5 -> 0x60e7093d -> 0x60e06267 -> *(0x61ea0508) -> direct-function list
```

The direct-function list `0x61240310` (227 x 24-byte records) maps that id to an editor;
the sibling patch appends `{0x69, 0x1b, 0x69, 0x42, 0x17, 0}`. That is the whole picker
path, and it works.

The cell display is a different path. It never calls `0x60e08efa` (the 12-byte GUI record
decoder): a break on `0x60e08efa` armed across `ok` + `wait:500` gives **zero stops**,
while the same break in the main menu stops 39 times. The grid also never reads the master
resource directory: `trace:mem:0x611eeb9c:0x700:r` gives **zero hits** while the SCP is
drawn.

---

## 4. Experiments: is the cell display driven by the id?

Each row changes one input and reads the result. "Slot 22" means the cell under the
cursor when `object+0x32` = `0x16` (22).

| # | How | Change | Result at slot 22 |
|---|---|---|---|
| 1 | stock, cursor walk | none (Natural): slot 22 is the Effect Level placeholder | blank title, `--` |
| 2 | stock, cursor walk | none (ART, Key Line): slot 22 is `0xc80` | blank title, `--` |
| 3 | patched build | slot 22 = `0x69` (Gradation) | blank title, `--`; OK opens the Gradation editor |
| 4 | patched build, editor | set Gradation High Key, reopen SCP | still `--` |
| 5 | RAM poke at the fill return `0x60e07d74` | slot 22 = `0x138` (MODE_TONE_NATURAL, which shows `Gradation/Normal` at slot 21) | blank title, `--` |
| 6 | RAM poke at the fill return | slot 22 = `0x60d` (WB, a cell with a working display) | no visible change in the grid (weak: the grid already has a WB cell) |
| 7 | boot pack edit of the slot-22 table entry `0x611d6818` `{0xc, 0x1cc}` -> `{0x12, 0x138}` | slot 22 = `0x138` from the very first SCP build | blank title, `--` |
| 8 | boot pack edit of the ART tone table entry `0x611d6734` (`Key Line I -> 0x17b`) -> `0x138` | slot 21 = `0x138` from the very first SCP build | still `Effect Off` |
| 9 | same, value `0x69` | slot 21 = `0x69` | still `Effect Off` |

Experiment 7 is the decisive one for slot 22: the id is already `0x138` when the SCP is
first built, and `0x138` is exactly the id that displays `Gradation`/`Normal` when it sits
in slot 21. The display still does not change. A cell's formatter is therefore chosen by
its slot in the template, not by the id at that slot.

Experiments 8/9 are the converse for slot 21: the id there is `0x138`/`0x69` from the first
build (`read:0x61b0f1d2` = `3801` / `6900`), yet the cell still draws `Effect Off`. The tone
cell in ART is gated on the picture mode and displays the Art Effect, whatever id the fill
puts in the slot.

---

## 5. Where the Gradation records are used

Row 22 of the master resource directory (id `0x17`) is

```text
0x611ef014  {id 0x17, small 0x611eb20c, large 0x611eb23c, count 4,
             text 0x611eb26c, count 4}
0x611eb20c  small icons: value -> field:  3->0x2130  1->0x2199  2->0x21a0  0->0x21a2
0x611eb23c  large icons:                3->0xf9    1->0x207   2->0x208   0->0x209
0x611eb26c  text:                       3->0xff    1->0x8e    2->0x8c    0->0x8d
```

A read probe over `0x611eb20c..0x611eb29c` while the SCP is drawn in Natural (including
with the cursor on the Gradation cell) records **no reads**. Opening the Gradation editor
on that cell (`ok`, `right` x3, `down` x2, `right`, `ok`) records four reads of
`0x611eb26c` with `d0=1` (the decoder matching value 1 and taking field `0x8e`). The
editor title is `Gradation Normal` (the text of language entry `0x73`). So row `0x17` belongs to the
direct-function editor, both for its icons and its text, exactly as the 1.729/1.730 tests
concluded from the camera side.

The same is true of the Art Effect cell: it has its own formatter and its own editor, and
the tone table's `ART_EFFECT_HYBRID_*` ids only select the editor, not what the grid
prints.

---

## 6. Root cause

```text
SCP grid draw
  -> per template slot: fixed formatter
       slot 21: tone formatter
                  normal picture mode: prints Gradation value
                  ART picture mode:    prints Art Effect value
       slot 22: placeholder formatter -> always blank title + "--"
  -> object+0x58 ids are used only by cursor/OK, not by the formatter choice

OK on a cell
  -> id at object+0x58[cursor]
  -> direct-function list record for that id
  -> editor (Gradation, Art Effect, ...)
```

The patch made slot 22's id `0x69`, so OK reaches the Gradation editor. The grid still
draws slot 22 with the placeholder formatter, so the cell is blank. Nothing in the
Gradation id, its validator, its icon/text records or the master resource directory feeds
that formatter.

---

## 7. Fix options

| Option | Size | Assessment |
|---|---|---|
| Extend the Gradation icon/text lists | data only | **Does not work.** The grid never reads them; proven by the read probes and by 1.730. |
| Map `0x69` to a displayable id in the id array | data only | **Does not work.** Slot 22 ignores the id (experiments 5-7). |
| Repoint slot 22's formatter to the tone formatter | small code patch | Best candidate. Needs the per-slot formatter dispatch, which was not located. |
| Make the ART tone cell use the Gradation formatter | small code patch | Same requirement; also affects the Art Effect cell. |
| Replace a ring-list cell with `0x69` | data only | Ring cells have working formatters, but the ring lists are shared by every picture mode (no ART-specific list); it would remove an existing cell everywhere. Not recommended. |

The formatter dispatch is the missing piece. Leads gathered here:

* `0x60e0659d` (SCP vtable `+0x40`) walks the 42-row template, reads the row's field at
  `+8` and calls the row dispatcher `0x60e07ee3` (35-entry jump table `0x611d78a8`), then
  reads the id array at `0x60e06640`.
* `0x60e07181` (vtable `+0x5c`) is the special-cell dispatcher: it compares a parameter
  against the virtual ids `0x9014`, `0x9015`, `0xf835`, `0x900c`, `0x9a45`, `0x971d`,
  `0x9305`, `0x9a1d` and calls a handler per id. In a plain SCP it is called once
  (`d0=0xf805`), so the tone cell is not one of these.
* The object carries `+0x14 = 0x971d` in every SCP state probed; it does not change with
  the cursor.

A second session followed these leads: see sections 11-13 for the decision-point map and
the exact sites that were ruled out.

---

## 8. What the cell shows now

Unchanged: with the current patch the ART cell at slot 22 shows a blank title and `---`,
and OK opens the Gradation editor (`Gradation Normal`, then e.g. `Gradation High Key`).
No new patch tool was produced.

---

## 9. Reproducing

```sh
# text capture driver (one token per '|' field, so call: keeps its commas)
node /tmp/agc/text.mjs 'wait:3000|call:0x507ff8e5:d0=0x6f,d1=0x604bc9f4|ok|right|right|right|down|down|ok|sub_dial:-1|ok|ok|shot:aftergrad2.png' \
  '/tmp/agrad/scp_pack2.json#art_gradation_scp'

# Natural Gradation cell and its picker (slot 21)
node /tmp/agc/text.mjs 'wait:3000|ok|right|right|right|down|down|right|ok|shot:pick_nat.png'

# read probe: Gradation picker lists during SCP draw (no hits) vs editor (4 hits)
node /tmp/agc/text.mjs 'wait:3000|trace:mem:0x611eb26c:0x30:r|ok|right|right|right|down|down|right|ok|wait:300|trace:off'
```

The text driver is the `/tmp/e139_text.mjs` pattern of
[ART_UI_CAPTURE.md](ART_UI_CAPTURE.md) section 2, with the tokens split on `|` instead of
commas. The patched pack is the one from
[ART_LAB_BLOB_PATCHES.md](ART_LAB_BLOB_PATCHES.md) built by the sibling SCP patch; no
firmware image is needed for the probes.

---

## 10. Risks

* The formatter lives in the GUI code shared by every SCP cell; a wrong patch there can
  corrupt the whole SCP drawing.
* Any fix that reuses the tone cell also changes the Art Effect cell, which is the only
  visible ART parameter in the SCP.
* The display is intentionally gated for ART filters (the owner's manual says Gradation is
  not available while an ART filter is active), so a fix is fighting a deliberate UI
  design, not repairing an oversight.
* Nothing here was tested on a camera.

---

## 11. Second session: the tone-cell title path

Goal: follow the leads of section 7 and find the branch that chooses between the
Gradation and the Art Effect display for the tone cell.

Method: break at the E139 port of `GetString` (`0x510bb079` -> notation `0x50cd829a`,
runtime `0x60cfa2ba`) and log `d0` (the language sid) and `mdr` (the return address) with
the cursor on slot 21, in Natural and in ART (Key Line, slot-22 patch loaded).

| Picture mode | `d0` at GetString | returned string |
|---|---:|---|
| Natural | `0x248` | `Gradation` (`0xa4030ccc`) |
| ART (Key Line) | `0x5ae` | `Off` (`0xa403a8c8`) |

Both calls return to `mdr = 0x60d37a72`, so one site decides the title:

```text
60d37a65  MOVHU (130,a0),d0      ; cell view object +0x82 = title sid
60d37a6b  CALL 0x60cf92ba       ; GetString
60d37a72  MOV a0,(16,SP)
```

`object+0x82` is written by the setter at `0x60d37450` (reached from `0x60ead5f2`):

```text
60d37450  ...
60d37464  MOVHU d0,(a1)         ; object+0x82 = d0
```

The caller of that setter is `0x60ead5e2`; its caller `0x60da1749` builds the title from a
per-cell runtime record:

```text
60da1753  MOV 0x6d8,d2
60da1756  ADD d3,d2            ; d2 = d3 + 0x6d8, the record
60da1759  MOVBU (2,a0),d0      ; record type byte
...
60da1775  MOV d2,a0
60da1777  MOVHU (a0),d0        ; record u16 -> title sid
60da177a  CALL 0x60ead5e2
```

Measured at the `0x60da1749` stop just before the `0x5ae` write (ART run): `d3 =
0x622495a4`, so the record is `0x62249c7c`; a read there gives `ae05 0002 0000…`, i.e.
`{title sid 0x5ae, type 0, 2}`. In Natural the same consumer is reached with the `0x248`
title. The record is already filled before this window, and a write trace over
`0x62249000+0x1000` during the picture-mode call records 3560+ writes in one step (the
probe keeps 100 hits per step), so the writer could not be isolated this way.

Patching the consumer `0x60da1777` to force `0x248` would retitle **every** cell that takes
the type-0 path, not just the tone cell - unsafe.

## 12. Ruled-out decision points

| # | Site | Idea | Test | Result |
|---:|---|---|---|---|
| 1 | SCP id array `object+0x58` (slot 21/22 at `0x61b0f1d2`/`0x61b0f1d4`) | the grid display follows the runtime cell id | boot pack slot-22 table entry -> `0x138`; RAM pokes `0x138`, `0x60d`, `0x1cc` | no display change (experiments 5-7) |
| 2 | Template static id `0x611d5e14` | the grid display follows the template row id | boot pack `0x132` -> `0x69` | no change |
| 3 | Tone table `0x611d6678` / `0x611d6734` | the tone cell displays the id written to slot 21 | boot packs to `0x1cc`, `0x138`, `0x69` (slot 21 read back as each) | still `Effect Off` |
| 4 | SCP `+0x40` ART flag (setter `0x60e0774e`) | the ART flag selects the Art Effect display | boot pack `0x60e0776a` `MOV 1,d0` -> `CLR d0` | still `Effect Off` |
| 5 | `0x69` group member `0xc80` (component table `0x60469d2c`) | the art family member in the Gradation group selects the display | boot pack `0x60469d30` `0xc80` -> `0` | still `Effect Off` |
| 6 | Master resource row `0x17` (`0x611eeb9c` row 22 -> `0x611eb20c`, `0x611eb23c`, `0x611eb26c`) | the grid icon/text list | read probes during SCP draw, including slot 21 selected | zero reads; four reads when the picker opens |
| 7 | 12-byte decoder `0x60e08efa` | the grid decodes the 12-byte records | break across `ok` + `wait:500` | zero stops; 39 stops in the main menu |
| 8 | Special-cell dispatcher `0x60e07181` (SCP vtable `+0x5c`) | the tone cell is a special virtual id | break during SCP draw | one call, `d0=0xf805`; the tone cell is not among `0x9014`, `0x9015`, `0xf835`, `0x900c`, `0x9a45`, `0x971d`, `0x9305`, `0x9a1d` |
| 9 | `0x60e0659d` (SCP vtable `+0x40`) | it draws the selected cell | disassembly | cursor/row update only: reads template `+8`, dispatches `0x60e07ee3`, writes settings `0x105` and `0x125`; no title/value choice |
| 10 | Title-sid consumer `0x60da1777` | force the tone title | disassembly | generic for all type-0 cells; unsafe |
| 11 | `object+0x14 = 0x971d` | per-cell display type | reads after cursor moves | constant `0x971d`; not per-cell |

## 13. Why no patch

The tone cell's title and value are selected from a per-cell runtime record that is built
outside the traceable window, and the consumer of the record is shared by many GUI cells.
A fix needs either the record's builder or the ART-specific gate; neither was located
with enough confidence. A patch at the consumer would rename unrelated cells, so no patch
tool was built: **patch built: no**. The cell still shows a blank title and `---`, and OK
still opens the Gradation editor.

New reproduction commands (same text driver as section 9):

```sh
# title sid: 0x248 (Natural) vs 0x5ae (ART) at GetString
BREAK=0x50cd829a node /tmp/agc/decoder.mjs 'wait:3000|break:0x50cd829a|ok|right|right|right|down|down|right|break:off'

# object+0x82 consumer and the record it reads
BREAK='0x60da1749,0x60ead5e2' node /tmp/agc/decoder.mjs 'wait:3000|call:0x507ff8e5:d0=0x6f,d1=0x604bc9f4|break:0x60da1749,0x60ead5e2|ok|right|right|right|down|right|break:off'
```

## 14. Static-source search for the tone-cell record

Target: the 16-byte runtime record read at `0x62249c7c` in the ART run,
`ae05 0002 0000…` = `{u16 title sid 0x5ae, u8 type 0, u8 flags 2, …}`, and its
Natural sibling with title sid `0x248`.

Searched in `work/main_runtime.bin` (the stock main block, runtime `0x60021020`):

| Pattern | Meaning | Hits |
|---|---|---:|
| `ae 05 00 02` | exact `{u16 0x5ae, u16 0}` prefix | **0** |
| `48 02 00 02` | exact `{u16 0x248, u16 0}` prefix | **0** |
| `ae 05 00 00 02 00 00 00` | `{u16 0x5ae, u16 0, u32 2}` | **0** |
| `48 02 00 00 02 00 00 00` | `{u16 0x248, u16 0, u32 2}` | 1 (`0x611f0d50`, part of a `{sid, index}` pair list, not a 12-byte record) |
| `ae 05 00 00 02 00` | `{u32 0x5ae, u16 2}` | **0** |
| `48 02 00 00 02 00` | `{u32 0x248, u16 2}` | 1 (`0x611f0d50`) |
| `ae 05 00 00` | any aligned `u32 0x5ae` | 70 |
| `48 02 00 00` | any aligned `u32 0x248` | 53 |

The aligned-`u32` hits were inspected with their neighbours. The only clusters that
look like records are:

* `0x611f0d40..0x611f0d68`: six 8-byte pairs `{0x248, 0}`, `{0x248, 1}`, `{0x248, 2}`,
  `{0x248, 5}`, `{0x248, 3}`, `{0x248, 9}` - a `{string id, index}` list, not a cell record;
* `0x611f0f70`: `{0x5ae, 1}` - the only small-index `0x5ae` pair in that list;
* `0x612c7720` family: 0x20-byte descriptor-like entries, e.g.
  `0x612c7740 = {0, 0x195, 0, 2, 0x5ae, …}`, repeated every 0x40 with ids
  `0x194`-`0x198` and alternating `0x5ae` / `0xc6`;
* `0x612d2f10`: `{u16 0x200, u16 0x5ae, …}` inside a block of `0xc80`-style records;
* `0x612cee68`: `{0x14, 0x248, 0x1c, 0x361, 0x15, 0x24a, …}` - another
  `{index, string id}` list.

None of them is the 16-byte cell-view record, and none has the `type = 0, flags = 2`
fields. A 0x400-byte dump around the runtime record contains no pointer into the
firmware image (every word is zero or another RAM address), so the record has no
back-pointer to a static template either.

Why the source must be dynamic (or outside the main CPU): the record at
`0x62249c7c` is all zero after `wait:3000` and `{0x5ae, 0, 2}` after the picture-mode
call and the SCP draw, but a write watch on exactly `0x62249c7c` for that whole window
records **no writes**. The same window's stack records show property getters running
with `sp = 0x8a1ffc94`, the harness's own stack (`0x8a200000`), not the firmware stack
(`0x61ae…`). The record is therefore written by an HLE stand-in (a JS implementation of
a firmware service), whose writes bypass CPU watchpoints, or by another core; it is not
written by main-CPU instructions we can hook and patch.

Next trace points for a follow-up:

1. Instrument the HLE write layer in OM-Emu (the stand-ins' memory writes) to name the
   stand-in that stores `0x5ae` at `0x62249c7c`, then find which firmware table it reads.
2. Dump `d3+0x600..d3+0x780` at `0x60da1749` and diff it against the static
   `{sid, index}` lists above (`0x611f0d40`, `0x611f0f70`, `0x612c7720`) to see whether
   the record is assembled from them.
3. Search the other firmware blocks (block 1 text, block 2) for `ae05 0002` and the
   16-byte layout - only block 0 was searched here.
4. If the stand-in reads a static table, patch that table entry (the ART entry, not
   `0x60da1777`) and re-run the title probe; if it computes the name from the Art Effect
   value, patch the ART-specific gate instead.

Conclusion: **static source found: no.** No patch was built, and the cell still shows
a blank title and `---`.

## 15. Writer of the record, and the Art Effect name map

The HLE write layer was instrumented from a driver by wrapping
`Simulator.prototype.write`/`read` (`emu/src/lab/sim.mjs`) at run time - no OM-Emu file
was modified.

**Stand-in: the builtin `memcpy` HLE stub** (`emu/src/lab/hle.mjs:339`, called from
`PlayLab._loop1`, `hle.mjs:310`). It copies a 0x3e0-byte block along this chain:

```text
0x61b0fcf8  ->  0x621fff80  ->  0x62249c7c
   (each hop is one memcpy; the block starts with the tone-cell record)
```

The source block at `0x61b0fcf8` is filled by main-CPU code through the 8-byte map
lookup at `0x60e08ec6` (write at `0x60e08ed4`). In the ART run the title field is written
from `a1 = 0x611f0f6c`:

| Mode | Map | Count | Key | Value |
|---|---|---:|---:|---:|
| ART (Key Line) | `0x611f0f6c` | 10 | `0` | `0x5ae` |
| Natural | `0x611f0d3c` | 6 | `1` | `0x248` |

`0x611f0f6c` is the **Art Effect name map** (`{art effect value, language sid}`):

```text
0 -> 0x5ae "Off"              1 -> 0x2fc "Soft Focus Effect"
2 -> 0x2fd "Pin Hole Effect"  4 -> 0x2fe "White Edge Effect"
3 -> 0x2ff "Frame Effect"     5 -> 0x300 "Star Light Effect"   6 -> ...
```

It is selected in the tone-cell setup at `0x60e1a72f` after matching an art key in the
31-entry table `0x611f344c` (`0x60e1a710` loop; entry 18 = `{0x1700001, 0x17b}`). The
Natural Gradation branch is `0x60e1a6bb` (`0x611f0d3c`, count 6). The branch input
`(28,SP)` is the Picture-Mode GUI value (`0x12` for Key Line, measured twice at
`0x60e1a653`).

Prototype results (pack edits, not shipped):

* `0x611f0f70: 0x5ae -> 0x248`: the ART tone title becomes `Gradation`, but the value
  stays `Effect Off`.
* tone table `0x611d6734: 0x17b -> 0x69` plus a code edit at `0x60e1a72f`
  (`MOV 0x611f0f6c,d0; MOV d0,(8,sp); MOV 10,a3` ->
  `MOV 0x612e0000,d0; MOV d0,(8,sp); MOV 16,a3`) and a custom map
  `{0..15 -> 0x248}` at `0x612e0000`: slot 21 reads `0x69`, the title is `Gradation`,
  the value is still `Effect Off`.

The value text is not resolved through GetString at that step, and no lookup in the
record-building log produced its string, so it comes from another display path that was
not located. Shipping either prototype would rename/mislabel the Art Effect cell while
leaving the owner's `0x69` slot-22 cell unchanged, so no patch tool was built.

Block search for the record layout (all blocks of the stock image):

| Pattern | block 0 | block 1 | block 2 | block 5 |
|---|---:|---:|---:|---:|
| `{u16 0x5ae, u16 0}` | 0 | 0 | 0 | 0 |
| `{u16 0x248, u16 0}` | 0 | 1 | 2 | 1 |

The ART record's byte layout never appears statically in any block; it is assembled at
run time from the name maps above. The Natural prefix does appear, which fits the
Gradation map being static data while the Art Effect record is computed.

Conclusion for this pass: **writer named** (HLE `memcpy`), **table found**
(`0x611f0f6c`, Art Effect names), but **no safe patch**: the title can be changed while
the value and the owner's slot-22 cell stay wrong. Patch status: no patch built; the cell
still shows a blank title and `---`.
