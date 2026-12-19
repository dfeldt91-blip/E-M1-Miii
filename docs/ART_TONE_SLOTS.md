# ART SCP tone group (slots 18-23): complete slot map

Status: **static analysis + OM-Emu measurement; no patch built, no camera run.**
This is the foundation map for designing a new ART filter with several working
Super Control Panel cells. It enumerates every ART family's tone-group slots,
classifies each slot, and lists what a brand-new family has to define.

Firmware: official 1.6 `OLY_E_139_1600_0000_0000.BIN` (sha256
`4f9ea315…a09aac`). Runtime base `0x60021020`, blob B `0x60c6c000`. Main-runtime
dumps are `work/main_runtime.bin`; the lab is `~/om-emu` (`node
emu/bin/session.mjs --model E139 ...`). No firmware was written to a camera.
The only emulator "pokes" are RAM writes inside a running session.

Related: [ART_GRADATION_SCP.md](ART_GRADATION_SCP.md),
[ART_GRADATION_CELL.md](ART_GRADATION_CELL.md),
[ART_EMU_PICTURE_MODE.md](ART_EMU_PICTURE_MODE.md),
[MONO_CREATOR.md](MONO_CREATOR.md), [ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md),
[MENU_SYSTEM.md](MENU_SYSTEM.md).

---

## 1. The six rows and their stock roles

`0x611d5c30` is 42 rows x 22 bytes. Rows 17-23 (first u16 = the template setting
id, then two symmetric neighbour sets):

| row | template id | stock role | formatter role (measured) |
|---:|---:|---|---|
| 17 | `0x6f` | Picture Mode | PM cell; parent of the tone group |
| 18 | `0x7` | Sharp | Sharpness cell |
| 19 | `0x8` | Contrast | Contrast cell |
| 20 | `0x3b` | Saturation | Saturation / Color cell |
| 21 | `0x69` | Tone | Gradation (normal modes) / Art Effect (ART) |
| 22 | `0x132` | Effect Level | placeholder; mono parameter when a mode provides one |
| 23 | `0x83` | Mono Color | placeholder; Monochrome Color when a mode provides one |

The **display formatter is chosen by the template row, not by the id stored in
the SCP object**. This was proven in ART_GRADATION_CELL (experiments 5-9: an id
that displays `Gradation/Normal` in slot 21 stays blank in slot 22, and slot 21
keeps showing the Art Effect whatever id is written). The id array
(`object+0x58`, 42 u16) is read by the cursor and the OK handler, not by the
cell formatter.

Measured grid (from the template neighbour graph, confirmed by cursor reads in
Natural): the six rows are a 3x2 block

```text
18 19
20 21
22 23
```

`down`: 18 -> 20 -> 22 -> 16; `right`: 18 -> 19; `down`: 19 -> 21 -> 23;
`left`: 23 -> 22; `up`: 22 -> 20. In ART mode 18/19 are hidden (section 6), so
the reachable cells are 20, 21, 22, 23.

---

## 2. The fill routine `0x60e07844`

After the template copy (`0x60e077d1`/`0x60e07808`), `0x60e07844` (RET
`0x60e07d74`) rewrites the id array and the neighbouring display fields. For the
tone group it reads a stack `key`:

```text
60e07995  MOV 111,d0 ; CALLS (a2)     ; key = resource 0x6f (Picture Mode GUI)
60e079ae  CMP 6,a1                    ; key == 6 (Custom)?
60e079b0  BEQ 0x60e079b5              ;   -> first branch
60e079b2  JMP 0x60e07b18              ;   -> second branch
```

* **First branch** (`0x60e079b5`, Custom PM only): re-reads resource `0xd3`
  into the key (`setting:0xd3` is 1 by default), then fills the six slots from
  `0x611d6548/65c0/6638/67d0/6820/6848`.
* **Second branch** (`0x60e07b18`, every ART family and every normal mode):
  fills slots 18/19/20 from `0x611d6500/6578/65f0` keyed by the **PM GUI value**,
  applies the Grainy Film / Dramatic Tone special cases to slots 22/23, converts
  the key to `family<<16 | subtype` through the family map, and fills slot 21
  from `0x611d6668` keyed by that full key.

### 2.1 Table format

Every tone table is packed 8-byte records:

```c
struct entry { u32 key; u16 value; u16 pad; };   // value = setting id
```

* The lookup default is `0xc80` (set before the loop) unless noted.
* The entry count is a **code immediate** (`CMP n,dN`), there is no count field
  in the table. The tables are packed back to back, so appending in place is not
  possible; an extended copy has to move to free space and the `MOV base,a0`
  immediate plus the `CMP` bound have to be repointed (section 8).
* The key namespace differs per slot: slots 18/19/20/22/23 are keyed by the
  small PM GUI value; slot 21 is keyed by `family<<16 | subtype`.

### 2.2 Second-branch tables (stock contents)

`0x611d6500` slot 18, 9 entries:
`{7,0x128} {0,0x76} {1,0x79} {2,0x7c} {5,0xb6} {3,0x7f}`

`0x611d6578` slot 19, 9 entries:
`{7,0x127} {0,0x75} {1,0x78} {2,0x7b} {5,0xb5} {3,0x7e}`

`0x611d65f0` slot 20, 9 entries:
`{7,0x129} {0,0x77} {1,0x7a} {2,0x7d} {5,0xb7} {0x15,0x267} {0x1b,0x295}`

`0x611d6668` slot 21, 45 entries - the only table with ART entries:

| key | value | key | value |
|---:|---:|---:|---:|
| `7` | `0x136` | `0x16a0001` | `0x171` |
| `0` | `0x137` | `0x16a0002` | `0x363` |
| `1` | `0x138` | `0x16d0001` | `0x176` |
| `2` | `0x139` | `0x16d0002` | `0x364` |
| `5` | `0x13a` | `0x16b0001` | `0x172` |
| `3` | `0x13b` | `0x16b0002` | `0x365` |
| `0x15` | `0x267` | `0x16c0001` | `0x173` |
| `9` | `0x175` | `0x16c0002` | `0x366` |
| `0xb` | `0x179` | `0x16c0003` | `0x367` |
| `0x10` | `0x178` | `0x2510001` | `0x17a` |
| `0x3f` | `0x59e` | `0x2510002` | `0x368` |
| | | `0x16e0001` | `0x177` |
| | | `0x16e0002` | `0x369` |
| | | `0x16f0001` | `0x174` |
| | | `0x16f0002` | `0x36a` |
| | | `0x1700001` | `0x17b` |
| | | `0x1700002` | `0x36b` |
| | | `0x1d30001` | `0x1d2` |
| | | `0x1d30002` | `0x36c` |
| | | `0x2910001` | `0x292` |
| | | `0x2910002` | `0x36d` |
| | | `0x2910003` | `0x36e` |
| | | `0x2930001` | `0x294` |
| | | `0x2930002` | `0x36f` |
| | | `0x2930003` | `0x370` |
| | | `0x58f0001` | `0x590` |
| | | `0x58f0002` | `0x591` |

`0x611d6800` slot 22, 4 entries: `{7,0x12a} {3,0x80} {0x11,0x372} {0xc,0x1cc}`

`0x611d6830` slot 23, 3 entries: `{3,0x81} {0x11,0x374} {0xc,0x1ce}`

### 2.3 The Grainy Film / Dramatic Tone overrides

Slots 22/23 are written **before** the family conversion, so the comparisons are
against the small PM GUI value. For PM GUI 12 (Grainy Film) and 17 (Dramatic
Tone) the table lookup is bypassed:

```text
GUI 12: res 0x16b == 1 ? slot22 0x1cc : 0x371
        res 0x16b == 1 ? slot23 0x1ce : 0x373
GUI 17: res 0x16f == 1 ? slot22 0xc80 : 0x372
        res 0x16f == 1 ? slot23 0xc80 : 0x374
```

The resource id is the family value; the getter returns the live variant
subtype (`setting:0x16b` etc. read 1 in a fresh session, so Grainy Film I gets
`0x1cc/0x1ce` and Dramatic Tone I gets `0xc80/0xc80`, both measured).

### 2.4 First-branch tables (Custom PM 6, key = resource `0xd3`)

`0x611d6548` slot 18 (6): `{7,0x12c} {0,0xb9} {1,0xbd} {2,0xc1} {5,0xc5} {3,0xc9}`
`0x611d65c0` slot 19 (6): `{7,0x12b} {0,0xb8} {1,0xbc} {2,0xc0} {5,0xc4} {3,0xc8}`
`0x611d6638` slot 20 (6): `{7,0x12d} {0,0xba} {1,0xbe} {2,0xc2} {5,0xc6}`
`0x611d67d0` slot 21 (6): `{7,0x12e} {0,0xbb} {1,0xbf} {2,0xc3} {5,0xc7} {3,0xcc}`
`0x611d6820` slot 22 (2): `{7,0x12f} {3,0xca}`
`0x611d6848` slot 23 (1): `{3,0xcb}`

With `setting:0xd3` = 1 the measured Custom ids are `0xbd 0xbc 0xbe 0xbf 0xc80 0xc80`.

---

## 3. The family map `0x611d6a44` and the subtype

12 x `{u32 gui, u32 family}`:

| gui | family | filter | gui | family | filter |
|---:|---:|---|---:|---:|---|
| `0x08` | `0x16a` | Pop Art | `0x11` | `0x16f` | Dramatic Tone |
| `0x0a` | `0x16d` | Pale & Light | `0x12` | `0x170` | Key Line |
| `0x0c` | `0x16b` | Grainy Film | `0x13` | `0x1d3` | Watercolor |
| `0x0d` | `0x16c` | Pin Hole | `0x1a` | `0x291` | Vintage |
| `0x0e` | `0x251` | Diorama | `0x1b` | `0x293` | Partial Color |
| `0x0f` | `0x16e` | Cross Process | `0x3c` | `0x58f` | Bleach Bypass |

Four ART GUIs are **not** in the map: Soft Focus `9`, Light Tone `0xb`,
Gentle Sepia `0x10`, Instant Film `0x3f`. For those the key stays the small GUI
value and the slot-21 lookup hits the normal-mode entries `0x175`, `0x179`,
`0x178`, `0x59e`.

The family value is also the resource id passed to the GUI getter; its result is
the **subtype** (variant I/II/III). The key becomes `family<<16 | subtype`
(`0x60e07c9a..0x60e07ca1`). A fresh session reads subtype 1 for every family.

The parallel table `0x611f1034` (27 x 16 bytes `{u32 gui, u32 family, u32
subtype, u32 key}`) is the same enumeration used by the title path; the family
map is the smaller SCP-fill copy.

---

## 4. The slot-21 title path

The tone cell's title comes from a per-cell runtime record (ART_GRADATION_CELL
section 15: HLE memcpy of a block fed by the map lookup at `0x60e08ec6`). The
map is chosen in the tone-cell setup:

```text
60e1a6c8  general ART path:
60e1a6db  loop 27 x 16B at 0x611f1034        ; match PM GUI, get family
60e1a6f3  query resource family -> live subtype
60e1a702  key = family<<16 | subtype
60e1a710  loop 31 x 8B at 0x611f344c          ; match key -> art effect setting id
60e1a72f  MOV 0x611f0f6c,d0 ; MOV 10,a3        ; art effect name map
```

`0x611f344c` is the art subset of `0x611d6668` (27 family keys + `9`, `0xb`,
`0x10`, `0x3f`, same values). `0x611f0f6c` maps the art effect value to the
title string:

| art effect value | sid | text |
|---:|---:|---|
| 0 | `0x5ae` | Off |
| 1 | `0x2fc` | Soft Focus Effect |
| 2 | `0x2fd` | Pin Hole Effect |
| 3 | `0x2ff` | Frame Effect |
| 4 | `0x2fe` | White Edge Effect |
| 5 | `0x300` | Star Light Effect |
| 6 | `0x4fc` | (reserved) |
| 7 | `0x4fb` | (reserved) |
| 8 | `0x48e` | (reserved) |
| 9 | `0x48d` | (reserved) |

For normal picture modes the tone title takes the `0x611f0d3c` branch (6
entries, all `-> 0x248` "Gradation"), entered at `0x60e1a6bb`. Other maps in the
same dispatcher: `0x611f0d04` (7 entries) and `0x611f0cf4` (6 entries).

Measured ART title at slot 21: **"Off"** for every family (art effect value 0).
Measured Natural title: **"Gradation"**.

No text **value** is emitted for slot 21 in the grid for any family; the cell is
title + icon. (The cell's graphical content is drawn as bitmap records.) The
value half of the tone cell is the unresolved part of ART_GRADATION_CELL.

---

## 5. Per-family enumeration (measured)

PM set with `call:0x507ff8e5:d0=0x6f,d1=<validator record>`; SCP opened with
`ok`; slots read from `object+0x58+36` after the fill; title read from the info
bar with the cursor on slot 21 (`right right right down right`).

`ARTn` is the number drawn in the Picture Mode cell. Slots are `18 19 20 21 22 23`.

| filter | GUI | ARTn | family | slots 18-23 | slot 21 title | slot 21 OK editor |
|---|---:|---:|---:|---|---|---|
| Pop Art I | 8 | 1 | `0x16a` | `c80 c80 c80 171 c80 c80` | Off | art effect picker (`FUNC_DIRECT`, editor `0x40`) |
| Soft Focus | 9 | 2 | - | `c80 c80 c80 175 c80 c80` | Off | art effect picker (`0x41`) |
| Pale & Light I | 10 | 3 | `0x16d` | `c80 c80 c80 176 c80 c80` | Off | art effect picker (`0x42`, measured) |
| Light Tone | 11 | 4 | - | `c80 c80 c80 179 c80 c80` | Off | art effect picker (`0x43`) |
| Grainy Film I | 12 | 5 | `0x16b` | `c80 c80 c80 172 1cc 1ce` | Off | art effect picker (`0x44`) |
| Pin Hole I | 13 | 6 | `0x16c` | `c80 c80 c80 173 c80 c80` | Off | art effect picker (`0x45`) |
| Diorama I | 14 | 7 | `0x251` | `c80 c80 c80 17a c80 c80` | Off | art effect picker (`0x46`) |
| Cross Process I | 15 | 8 | `0x16e` | `c80 c80 c80 177 c80 c80` | Off | art effect picker (`0x47`) |
| Gentle Sepia | 16 | 9 | - | `c80 c80 c80 178 c80 c80` | Off | art effect picker (`0x48`) |
| Dramatic Tone I | 17 | 10 | `0x16f` | `c80 c80 c80 174 c80 c80` | Off | art effect picker (`0x49`) |
| Key Line I | 18 | 11 | `0x170` | `c80 c80 c80 17b c80 c80` | Off | art effect picker (`0x4a`) |
| Watercolor I | 19 | 12 | `0x1d3` | `c80 c80 c80 1d2 c80 c80` | Off | art effect picker (`0x4b`) |
| Vintage I | 26 | 13 | `0x291` | `c80 c80 c80 292 c80 c80` | Off | art effect picker (`0x4c`) |
| Partial Color I | 27 | 14 | `0x293` | `c80 c80 295 294 c80 c80` | Off | art effect picker (`0x4d`) |
| Bleach Bypass I | 60 | 15 | `0x58f` | `c80 c80 c80 590 c80 c80` | Off | art effect picker (`0x53`) |
| Instant Film | 63 | 16 | - | `c80 c80 c80 59e c80 c80` | Off | art effect picker (`0x54`) |

The editor ids in this table are the direct-function `editor` field for each
slot-21 id; the picker screen itself was opened and read for Pop Art (`0x40`)
and Pale & Light (`0x42`). All art tone ids map into the same `0x40..0x54`
editor range, i.e. the same kind of in-place art-effect picker.
The subtype-2/3 slot-21 ids are in section 2.2 (`0x363`..`0x370`); they were not
exercised in the lab because a direct PM set always leaves the variant at I
(`setting:<family>` = 1). The static table is complete for all variants.

Controls (same method, non-ART):

| mode | GUI | slots 18-23 | measured titles |
|---|---:|---|---|
| i-Finish | 7 | `128 127 129 136 12a c80` | - |
| Vivid | 0 | `76 75 77 137 c80 c80` | - |
| Natural | 1 | `79 78 7a 138 c80 c80` | Sharpness / Contrast / Saturation / Gradation |
| Monotone | 5 | `7f 7e 80 3b 80 81` | slots 20 and 22 both carry `0x80` |
| Custom | 6 | `bd bc be bf c80 c80` | first branch |

---

## 6. What the grid actually draws

Measured with the text-layer reconstruction (`screenTexts`) after the SCP was
drawn.

### 6.1 Placeholders

* **Natural**: slots 18, 19, 20 draw icon + value text
  (e.g. `@A0CB@0` at `[492,139]`, `[620,139]`, `[492,182]`); slot 21 draws its
  title but no text value; slots 22 and 23 draw `--` at `[435,230]` and
  `[562,230]`. Vivid and i-Finish use the same six formatter rows with their
  own ids (not re-measured).
* **ART, every family except Grainy Film**: slot 20 draws `--` at `[435,186]`,
  slot 21 draws no text, slots 22 and 23 draw `--` at `[435,230]` and
  `[562,230]`.
* **Grainy Film**: slot 20 keeps `--` at `[435,186]`; slots 22/23 draw the
  values `N` (Color Filter) and `N` (Monochrome Color) at `[492,226]` and
  `[620,225]` with titles in the info bar.
* **Partial Color**: slot 20 (`0x295`) draws no `--`; its title is `Color`.

The `--` is the placeholder value of a cell whose id carries no parameter.
Poking a different id into a slot after the SCP is built does **not** change
what is drawn (ART_GRADATION_CELL experiments 5-7; re-confirmed here with
`0x69`, `0x79`, `0x7a`, `0x1cc`, `0x1ce` poked into slot 20/22 in Pop Art).
A table edit that supplies the id at build time also stayed blank
(`{8,0x1cc}` at slot 22, `{8,0x295}` at slot 20 in Pop Art), so the render
decision is per (slot, id, picture mode), not per id.

### 6.2 Visibility flags and cursor grouping

`0x60e07f06` is the tone-group visibility handler (jump-table entry
`0x611d78a8[11..16]`). It hides a slot when it equals object `+0x40`, `+0x48`
or `+0x4c`, or when `0x60e08e10` (movie or expanded-contrast) is true:

| flag | set at | condition (measured/derived) |
|---|---|---|
| `+0x40` | `0x60e0774e` | PM GUI matches a pair in `0x611d6998` (43 x `{u32 gui, u32 code}`) and not movie/exp-contrast |
| `+0x48` | `0x60e0777b` | PM GUI == 21 (Color Creator) |
| `+0x4c` | `0x60e07794` | PM GUI == 28 / 20 (see ART_GRADATION_SCP) |

`0x60e08817` collapses the cursor id for the group: with `+0x40` set, slots 18
and 19 report 17; with `+0x48`, 18-21 report 17 (21 reports 20); default, all of
18-23 report 17. Measured in ART: `17 --down--> 20`, and 18/19 are unreachable
from 17 (`up` from 20 returns 17). Measured moves in ART:
`17 down 20`, `20 up 17`, `20 right 21`, `21 down 23`, `23 left 22`,
`22 up 20` (the reverse moves were not all exercised).

---

## 7. The OK handler and editors

`0x60e7bef5` reads the display id (`0x60e06267 -> 0x61ea0508`) and looks it up
in a two-level direct-function table at `0x61243ed8` (14 x `{u32 kind, u32
subtable, u16 count, u16 0}`). Entry 6 is `{0x12, 0x61240310, 227}`; the 24-byte
records there have the layout

```c
struct direct {
  u16 id, u16 0, u16 0x1b, u16 0, u16 id, u16 0, u16 0x42, u16 0,
  u16 editor, u16 0, u16 0, u16 0;
};
```

Measured editor classes:

| editor | cell | measured screen |
|---:|---|---|
| `0x17` | Gradation (`0x138`, patched `0x69`) | in-place picker, title `Gradation` |
| `0x18` | Color Filter (`0x1cc`, `0x371`, `0x372`) | in-place picker, title `Color Filter` |
| `0x19` | Monochrome Color (`0x1ce`, `0x373`, `0x374`) | in-place picker, shows `N:Normal` |
| `0x1b` | Picture Mode (`0x6f`) | in-place list, shows `Natural` |
| `0x40`..`0x54` | Art Effect per family | in-place list, shows `Off` by default |
| `0` | `0x295` (Partial Color slot 20) | in-place picker, title `Color` |
| - | `0xc80` | **no record -> OK is a no-op** (measured at slot 20 Pop Art, slot 22 Dramatic Tone) |

`0x69` (Gradation) has **no record in stock**; the existing patch appends one
with editor `0x17`. The subtable is packed against the next kind
(`0x61241858` = `0x61240310 + 227*24`), so appending needs a relocated copy and
a new subtable pointer/count at `0x61243f24`/`0x61243f28`.

---

## 8. What a brand-new ART family needs

A new family `F`, GUI value `g`, subtypes `1..n`, with its own six-cell group:

1. **PM validator entry** for `g`: one 64-byte main record and one alt GUI word
   (`0x604bc4f4` / `0x604ae834`, update the validator `size`). Without it the
   picture mode cannot be selected.
2. **Menu/SCP roster entries** for `g`: the six art name lists, Live Control PM
   lists, main PM list, SCP icon + panel text lists (ART_MENU_RESOURCES 2.1).
3. **Family map** `0x611d6a44`: append `{g, F}`. Repoint `MOV 0x611d6a44,a3`
   at `0x60e07c7c` and the bound `CMP 12,d2` at `0x60e07ca8`. Without the
   entry the key stays `g` and slot 21 uses the small-key entries.
4. **Slot-21 tone table** `0x611d6668`: one entry `{F<<16|s, tone_id}` per
   subtype; repoint `0x60e07cb6` and the bound `CMP 45` at `0x60e07cc8`.
5. **Title key table** `0x611f344c`: the same entries; repoint `0x60e1a716`
   and the bound `CMP 31` at `0x60e1a73c`.
6. **Art effect name map** `0x611f0f6c`: a name sid for every art effect value
   the new tone ids can hold; repoint `0x60e1a72f` and `MOV 10,a3` at
   `0x60e1a737`.
7. **Optional slot tables** for 18/19/20/22/23: append `{g, id}` to
   `0x611d6500/6578/65f0/6800/6830` and repoint the matching `MOV` and `CMP`
   (section 2.2). Remember these keys are the small PM GUI, not `F<<16|s`.
8. **Direct-function record** for every new cell id that must open an editor:
   append to a relocated `0x61240310` copy, bump the count at `0x61243f28`,
   update the subtable pointer at `0x61243f24`.
9. **Setting descriptors and storage** for every new id: block-2 name table,
   validator, property map `0x604e4d90`, and the image-path consumer. Reusing
   a stock id aliases the filter with its original; remapping an existing
   property (MONO_CREATOR precedent) avoids a new setting but keeps the stock
   cell label.
10. **Chain dispatch** only if the new filter needs its own processing key.

Free space for relocated tables: the blob-B tail from `0x612dcd17` to
`0x612f1000` (0x142e9 bytes, verified `0xff`).

---

## 9. Slot classification and what can carry what

| slot | formatter role | normal modes | ART modes | usable for a new ART cell? |
|---:|---|---|---|---|
| 18 | Sharpness | full | hidden (collapsed to 17) | **no** |
| 19 | Contrast | full | hidden (collapsed to 17) | **no** |
| 20 | Saturation / Color | full | placeholder `--`, except Partial Color `Color` | **only if the mode provides a Color-class id** (Partial Color precedent) |
| 21 | Tone / Art Effect | Gradation title | full: title + family art picker | **yes** - the primary cell, but it is the Art Effect in ART |
| 22 | Effect Level / mono param | placeholder | full only in Grainy Film (`Color Filter`) | **yes, via a mono-class mode** (Grainy precedent) |
| 23 | Mono Color | placeholder | full only in Grainy Film (`Monochrome Color`) | **yes, via a mono-class mode** (Grainy precedent) |

For the four cell kinds the owner asked about:

* **Gradation cell**: slot 21 is the only formatter with a Gradation display
  path and it is ART-gated; slot 22 can *open* the Gradation picker (with the
  appended direct record) but stays blank. A real Gradation cell in ART needs
  the tone-cell gate patch (ART_GRADATION_CELL section 7).
* **Vignette / frame / another effect toggle**: slots 22/23 are the only ART
  slots that have been shown to render and edit an arbitrary parameter
  (Grainy Film), and MONO_CREATOR proved the property under such a cell can be
  remapped (`0x80 -> 0xf769` Film Grain, `0x81 -> 0xf7c9` Shading). A frame
  toggle is better expressed as an Art Effect option (slot 21 picker,
  `0x611f0f6c` value 3) than as a new SCP cell.

---

## 10. Recommended from-scratch layout

Design target: a new ART filter that clones a mode with the richest tone group
(Grainy Film) so the two mono-class cells exist, plus the ART effect cell.
Confidence: slot 21 and 22/23 are proven to render in Grainy; the remapped
properties are proven in Monotone (MONO_CREATOR), not yet in ART.

```text
slot 21  ART EFFECT      id from F<<16|s (own family)   editor 0x40..0x54
slot 22  parameter A     id 0x1cc (Color Filter cell)   editor 0x18
slot 23  parameter B     id 0x1ce (Monochrome Color)    editor 0x19
slot 20  parameter C     only if the cloned mode has a Color-class id
slots 18/19  leave at 0xc80 - hidden in ART
```

Map the parameters in the property table `0x604e4d90` (the MONO_CREATOR patch
points):

* `0x1cc` cell property -> Gradation `0x8eb9` (list `0x604bcdf4`, 4 entries)
  or a new property; the cell title stays `Color Filter` until a language edit.
* `0x1ce` cell property -> vignette `0xf7c9` or a new property.
* Optional third: `0x1ce`/`0x1cc` value list cut to an on/off pair for a
  toggle (MONO_CREATOR cut `0x80`'s list to `[0..3]`).

Patch points, in dependency order:

| # | what | where |
|---:|---|---|
| 1 | keep Grainy Film's code for the clone, new GUI `g` | validator `0x604bc4f4`/`0x604ae834` |
| 2 | `{g, F}` family map entry | `0x611d6a44` + `0x60e07c7c` + `0x60e07ca8` |
| 3 | `{F<<16 \| s, tone}` entries | `0x611d6668` + `0x60e07cb6` + `0x60e07cc8` |
| 4 | same entries for the title | `0x611f344c` + `0x60e1a716` + `0x60e1a73c` |
| 5 | art effect names | `0x611f0f6c` + `0x60e1a72f` + `0x60e1a737` |
| 6 | cell ids 0x1cc/0x1ce kept (Grainy already supplies them) | `0x611d6800`/`0x611d6830` special cases |
| 7 | property remap per cell | `0x604e4d90` (MONO_CREATOR table) |
| 8 | direct record if a new id is added | `0x61240310` copy + `0x61243f24`/`0x61243f28` |

Why not put everything in new ids: a new tone id has no formatter. The only
formatters that render in ART are the ones whose (slot, id, mode) combination
the mode already owns. Reusing the Grainy Film mode and its two mono ids is the
shortest proven path; a truly new id needs a new entry in whatever per-mode
availability table decides rendering, and that table was not located.

---

## 11. Proven vs inferred

Proven (static bytes and/or OM-Emu measurement):

* Template rows 17-23 and the table format `{u32 key, u16 value, u16 pad}`.
* All tone tables' contents, their code bounds and base immediates.
* The key construction: small PM GUI for slots 18/19/20/22/23,
  `family<<16|subtype` for slot 21; family map 12 entries; subtype = resource
  `family` value = 1 by default.
* Grainy Film / Dramatic Tone slot 22/23 overrides and their resource gates.
* Per-family slot ids for all 16 ART families and 4 controls (section 5).
* The formatter is slot/mode bound, not id bound (pokes and build-time table
  edits).
* Visibility flags `+0x40/+0x48/+0x4c`, the tone-group handler `0x60e07f06`,
  the cursor grouping `0x60e08817`, and the ART navigation graph.
* The two-level direct-function table and the editor classes measured in
  section 7.

Inferred / open:

* The exact predicate that decides whether a cell renders (per-mode
  availability table not located).
* Whether the ART tone cell can be made to display Gradation (open in
  ART_GRADATION_CELL).
* Subtype-2/3 cells were not exercised in the lab (variant not settable by a
  direct PM set).
* What `+0x40` matches exactly for every GUI (the pair list `0x611d6998` has
  43 entries; the ART GUIs are the first 8 plus `0x3f`).
* Behaviour on a real camera; nothing here was flashed.

---

## 12. Reproducing

All sessions stock E139, `~/om-emu`, driver over `openSession` (text tokens
split on `|` because `call:` contains commas; the `art_ui_text.mjs` pattern).

```sh
# per-family slots and slot-21 title (one family shown)
node /tmp/drv.mjs 'wait:1500|call:0x507ff8e5:d0=0x6f,d1=0x604bc774,limit=1000000|
  catch:0x60e07d74|ok|catchoff|pick|obj:7c:c|right|right|right|down|right|hl'

# grain special case
node /tmp/drv.mjs 'wait:1500|call:0x507ff8e5:d0=0x6f,d1=0x604bc874,limit=1000000|
  catch:0x60e07d74|ok|catchoff|pick|obj:7c:c|right|right|right|down|right|ok|texts'

# tone-group navigation graph (ART)
node /tmp/drv.mjs '...|right|right|right|down|read:0x61b0f132:2|up|read:0x61b0f132:2|...'
```

`drv.mjs` is the session-scratch driver: it catches `a0` at the fill RET
(`0x60e07d74`) to find the SCP object, reads the cursor at `object+0x32`, and
rebuilds the visible text layer incrementally from the draw log.
