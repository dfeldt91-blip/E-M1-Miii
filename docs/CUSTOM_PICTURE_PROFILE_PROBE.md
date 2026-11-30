# Custom Picture Profile probe (official 1.6, static only)

Status: **static analysis only**. No firmware was built or flashed for this
probe. All addresses are from official
`OLY_E_139_1600_0000_0000.BIN` (SHA-256
`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`).

## Answer to the user question

**Yes, if we repurpose the stock Custom slot (main-menu value `6`), not by
literally turning i-Finish into Custom.** i-Finish is validator slot 0 with
GUI value `7`; Custom is validator slot 6 with GUI value `6`. They are separate
rows in the same validator/list/name tables. Making i-Finish *be* Custom would
require changing its GUI identity, name/remap identity and SCP selection path,
not just its picture pipeline.

**Adding a brand-new main-menu Picture Mode entry is much harder** than
repurposing an existing slot. There is still no proven conservative data-only
route that makes a new entry appear reliably; prior new-entry experiments did
not.

The conservative candidate is therefore:

- leave i-Finish/v10 alone;
- change stock Custom validator slot 6 from `{6,0}` to stock Monotone
  `{5,1}` (or `{5,0}` for the v10-style reduced B&W);
- optionally relabel the Custom name row(s);
- decide separately whether to align the Custom `0xd3` base/SCP cells.

---

## 1. PROVEN: main Picture Mode validator and GUI values

Setting `0x6f` config record: `0x604da7bc`
(20-byte record: `sid=0x6f`, flags `0x80`, list `0x604bc4f4`, alt
`0x604ae834`, `0x40`-byte elements, 26 entries).

The 64-byte list entries start with two u32s: `{pipeline, filter}`.
The first seven stock entries are:

| Slot | GUI (ALT) | Pipeline/filter | Meaning |
|---:|---:|---|---|
| 0 | `0x07` | `{7,0}` | i-Finish |
| 1 | `0x00` | `{1,0}` | Vivid |
| 2 | `0x01` | `{2,0}` | Natural |
| 3 | `0x02` | `{3,0}` | Muted |
| 4 | `0x05` | `{4,0}` | Portrait |
| 5 | `0x03` | `{5,1}` | Monotone |
| 6 | `0x06` | `{6,0}` | Custom |

Addresses (block-0 flash; file offset = address − `0x60021020`):

| Slot | Pipeline u32 | Filter u32 | File offsets |
|---:|---:|---:|---|
| 5 / Monotone | `0x604bc634` = `5` | `0x604bc638` = `1` | `0x49b614`, `0x49b618` |
| 6 / Custom | `0x604bc674` = `6` | `0x604bc678` = `0` | `0x49b654`, `0x49b658` |

v10 changes **slot 0 only**: `{7,0} -> {5,0}`. Neither v10 nor v11 changes
Custom slot 6.

The validator reverse lookup returns `ALT[first_match]`. Therefore, if Custom
is changed to `{5,1}`, reverse lookup for `{5,1}` still finds slot 5 first and
returns GUI `3` (Monotone). That is useful for EXIF consistency, and is why
`{5,1}` is preferable to `{5,0}` if v10 is also chained.

---

## 2. PROVEN: Custom is a container, selected by setting `0xd3`

Setting `0xd3` config record: `0x604da7d0`
(list `0x604bcb74`, alt `0x604ae89c`, 6 entries). Its six entries mirror the
first six picture modes:

| `0xd3` GUI | Pipeline/filter | Meaning inside Custom |
|---:|---|---|
| `7` | `{7,0}` | i-Enhance base |
| `0` | `{1,0}` | Vivid base |
| `1` | `{2,0}` | Natural base |
| `2` | `{3,0}` | Muted base |
| `5` | `{4,0}` | Portrait base |
| `3` | `{5,1}` | Monochrome base |

So main-menu value `6` selects Custom (pipeline 6), and `0xd3` selects which
stock base look supplies Custom's sub-settings.

The name list for setting `0x6f` begins at runtime `0x611bae04` (7 × 12-byte
records). The Custom row is:

```text
0x611baedc  value=0x6  type=4  sid=0x5f ("Custom")  cond=0x5f0004
```

Copies of the Custom name row also exist at `0x611ec28c`, `0x611ecc70`,
`0x611ed468`, `0x61270708` and `0x6127edf4`. The three Live Control copies
patched by v10 are the row lists based at `0x611af718`, `0x61206bc8` and
`0x6128837c`; their Custom row uses icon/resource id `0x5e2`, not a language
string.

---

## 3. PROVEN: Custom's generic settings and remap handler

Custom descriptor block at runtime `0x611bb9c8` (8 × 36-byte records):

| Setting | Label | Options / purpose |
|---:|---|---|
| `0xd3` | Picture Mode | 6 base looks above |
| `0xcd` | Contrast | ± steps |
| `0xce` | Sharpness | ± steps |
| `0xcf` | Saturation | ± steps |
| `0xd0` | Gradation | Auto/High Key/Normal/Low Key |
| `0x134` | Effect | High/Standard/Low (i-Enhance strength) |
| `0xd1` | Color Filter | None/Ye/Or/R/G |
| `0xd2` | Monochrome Color | Normal/Sepia/Blue/Purple/Green |

Remap table at runtime `0x611cfdf0` (7 records, 12 bytes each). Each record is
`{generic_setting, list_ptr, n}`; each list is `n` × `{base_GUI, virtual_id}`:

| Generic | 7 / i-E | 0 / Vivid | 1 / Natural | 2 / Muted | 5 / Portrait | 3 / Mono |
|---:|---:|---:|---:|---:|---:|---:|
| `0xcd` Contrast | `0x12b` | `0xb8` | `0xbc` | `0xc0` | `0xc4` | `0xc8` |
| `0xce` Sharpness | `0x12c` | `0xb9` | `0xbd` | `0xc1` | `0xc5` | `0xc9` |
| `0xcf` Saturation | `0x12d` | `0xba` | `0xbe` | `0xc2` | `0xc6` | — |
| `0xd0` Gradation | `0x12e` | `0xbb` | `0xbf` | `0xc3` | `0xc7` | `0xcc` |
| `0x134` Effect | `0x12f` | — | — | — | — | — |
| `0xd1` Color Filter | — | — | — | — | — | `0xca` |
| `0xd2` Mono Color | — | — | — | — | — | `0xcb` |

Handler registration around runtime `0x611ce268`:

```text
0x611ce268: 0x60df721e -> 0xcd
0x611ce270: 0x60df7837 -> 0xce
0x611ce278: 0x60df7837 -> 0xcf
0x611ce280: 0x60df7837 -> 0xd0
0x611ce288: 0x60df7837 -> 0x134
0x611ce290: 0x60df7837 -> 0xd1
0x611ce298: 0x60df7837 -> 0xd2
0x611ce2a0: 0x60df7837 -> 0xcc1
```

Disassembly of `0x60df7837` proves it:

1. reads setting `0xd3`;
2. finds the record in `0x611cfdf0` whose setting matches the current generic
   setting;
3. searches that record's list for the current `0xd3` GUI value;
4. replaces the generic setting id with the corresponding virtual id.

This is why Custom's Color Filter / Monochrome Color / Monotone Gradation
appear only when `0xd3 == 3`.

---

## 4. PROVEN: SCP selector is keyed by `0xd3`, and has no key 6

Runtime `0x611c9ac4` holds 8-byte records `{u16 key, u16 flag, u32 list}`:

| Key (`0xd3` value) | Flag | List |
|---:|---:|---|
| `7` | `6` | `0x611c9a60` |
| `0` | `5` | `0x611c9a82` |
| `1` | `5` | `0x611c9a6c` |
| `2` | `5` | `0x611c9a98` |
| `5` | `5` | `0x611c9aac` |
| `3` | `6` | `0x611c9a76` |

Disassembly at `0x60df498f` reads `0xd3`, loops over exactly six records at
`0x611c9ac4`, compares each key with the current `0xd3` value, then uses that
record's list to build the SCP cells. There is deliberately no key `6`:
Custom itself is the container, so the SCP always follows the chosen base mode.

The Monochrome list `0x611c9a76` starts with the generic cells
`{0xd3, 0xce, 0xcd, 0xd1, 0xd2, 0xd0}` and then contains the virtual-id groups
for every possible base mode, including the Monotone group `0xc8..0xcc`.

---

## 5. Default `0xd3` value: still unresolved

No static default constant for `0xd3` was found. The calls that look like
`MOV 0xd3,d0; MOV 1,d1; CALL 0x605f6378` at `0x6060c8d8`, and the analogous
`MOV 4,d1` at `0x6060d0e8`, are **usage-counter increments**, not setters:
`0x605f6378` indexes a byte/word counter table and increments it.

Therefore:

- forcing Custom's base to `3` at power-on is **not** proven by a simple data
  patch;
- changing main-menu slot 6 to a Monotone pipeline makes the image pipeline
  monochrome regardless of `0xd3`, but the SCP cells can remain keyed to
  whatever base the camera state currently holds;
- a fully coherent "Custom = Monochrome everywhere" build may need either the
  user to select Monochrome as the Custom base once, or additional edits to the
  `0xd3` option/remap/SCP path. Those extra edits are **INFERRED**, not yet
  validated.

---

## 6. Candidate patch sets and risk

### Candidate A — minimal data-only, stock Monotone pipeline (recommended first)

On official stock, or on top of v10/v11:

```text
0x604bc674 (file 0x49b654): 06 -> 05   # Custom pipeline 6 -> 5
0x604bc678 (file 0x49b658): 00 -> 01   # filter 0 -> 1 (stock Monotone)
```

ALT stays `6`. Optionally relabel the Custom name rows
(`sid 0x5f` at `0x611baedc` etc.) to `sid 0x26a` ("Monochrome") or patch the
string itself.

Expected: main-menu Custom selects `{5,1}`, i.e. the stock Monotone pipeline.
Reverse lookup still reports Monotone GUI `3`, which should keep EXIF
consistent (**INFERRED** from the reverse-lookup order and the proven EXIF key
path). Camera test still required, especially SCP cell behavior if `0xd3` is
not `3`.

### Candidate B — v10-style reduced B&W

```text
0x604bc674 (file 0x49b654): 06 -> 05   # filter stays 0
```

This would mirror v10's i-Finish result: B&W with Gradation/Contrast but no
Color Filter. On a stock base (i-Finish still `{7,0}`) there is no duplicate
`{5,0}` tuple. If chained with v10, both i-Finish and Custom would be `{5,0}`,
so reverse lookup would return i-Finish's GUI `7` first; EXIF behavior then
becomes uncertain. Prefer Candidate A for chaining.

### Candidate C — coherent Custom-as-Monochrome UI

Additionally patch the `0xd3` path so Custom's base/SCP cells are Monochrome
even at the default state. This could mean repurposing one `0xd3` value's
list/remap entries or changing the SCP selector. It is **INFERRED**, touches
more tables, and is not recommended until A/B are camera-tested.

### Not recommended — new menu slot

A new Picture Mode entry would need a new validator row, ALT value, name-list
row, descriptor/handler rows, SCP records and a stable selection path. No
proven conservative data-only recipe exists for that; do not attempt it as a
first step.

---

## 7. Build/verification gate

Any candidate must:

1. use a fresh version distinct from `0x2600` (v11);
2. rebuild deterministically from official 1.6;
3. pass all six block checksums and `olyfw.py verify`;
4. produce an exact diff showing only the intended bytes;
5. restore official 1.6 on the camera first;
6. be flashed only by the user, after explicit approval;
7. be checked first for main-menu selection, B&W output, Gradation/Contrast and
   no cross-talk, then for residual color/filter/strength behavior.
