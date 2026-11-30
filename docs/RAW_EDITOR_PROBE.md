# In-camera RAW editor probe (official 1.6, static only)

Status: **investigation only**. No firmware was patched, built, installed, or
flashed. No camera test was performed. This document records where the E-M1 III
in-camera RAW editor stores, displays, and submits edits, with emphasis on a
possible future expansion adding **saturation, gradation, sharpness, and
contrast**.

All runtime addresses use base `0x60021020`;
`file offset = runtime address - 0x60021020` for the decompressed runtime image.
Setting-name entries are block-2 file offsets, not runtime addresses.

## Scope and source provenance

| Item | Value |
|---|---|
| Official firmware | `OLY_E_139_1600_0000_0000.BIN` |
| Firmware SHA-256 | `4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac` |
| Firmware size | `109838336` bytes |
| Runtime image | `em1iii_runtime.bin` |
| Runtime SHA-256 | `b4df8244d34e463094fa6f993eaec0bed3e820f2c58c64f5306e1bae7942985b` |
| Runtime size / base | `0x19fffc0` bytes / `0x60021020` |
| Block-2 source | `fw1600/02_OE_43f00000_f0106.bin` |
| Block-2 SHA-256 | `c4800800953e3374b940dcf0cd2985870feb9e2d718b1c235690358488953c55` |
| Setting-name table | block-2 offset `0x20403f0`, 52 bytes per record, record index = setting ID |

Historical 1.5-derived builds were deliberately not used. GUI/OSD code is
inside `olycompress` blobs, so all GUI addresses below come from the
decompressed runtime image, not the scrambled `.BIN`.

## Executive answer

The raw editor is a **multi-stage pipeline**, and adding four new controls is
not a single-table edit:

1. **GUI stage** builds a 17-row option screen from two hard-coded 11-ID arrays
   (set 1 / set 2) plus per-row callbacks.
2. **Component stage** stores a 30-byte-ish `RAW_EDIT_INFO` snapshot in current
   and backup copies `0x20` bytes apart, then compares only `0x1e` bytes to
   decide whether an edit happened.
3. **TPC stage** consumes an `0x80`-byte `TPC_EDIT_BASE_PARAM` containing
   final renderer values; the fields for sharpness, contrast, saturation and
   tone already exist at `+0x3c`, `+0x40`, `+0x44`, `+0x48`. The producer path
   maps them to output fields with counts `5/5/5/4`.
4. **Property/config stage** has 39 descriptors and dynamic option tables for
   those fields. Pointer constants/counts are file-backed, but table contents
   are BSS/runtime-only and are not present in the static image.

The four requested controls are therefore **plausible but not yet proven safe
or complete**. The strongest static candidate mapping is:

| Requested control | Global setting name / ID | TPC field |
|---|---|---|
| Sharpness | `MODE_SHARP` `0x7` | `TPC_EDIT_BASE_PARAM+0x3c` |
| Contrast | `MODE_CONTRAST` `0x8` | `+0x40` |
| Saturation | `MODE_SATURATION_LEVEL` `0x3b` | `+0x44` |
| Gradation | no `MODE_GRADATION`; likely `MODE_TONE*` / existing RAW tone-control rows | `+0x48` (`tone`) and/or `+0x30/+0x34/+0x38` tone-control fields |

A static scan found **no direct GUI-ID → property-descriptor bridge** in the
inspected selector/option code. Descriptor codes `d18c..d190` exist, and small
property codes `0x18c..0x190` are dispatched elsewhere, but neither was tied
to `MODE_SHARP`/`MODE_CONTRAST`/`MODE_SATURATION_LEVEL`/`MODE_TONE*` by a GUI
table or write path. Do not treat the candidate table above as a patch map.

---

## 1. PROVEN: GUI raw-edit custom screen

Strings and code anchors:

| What | Runtime address |
|---|---|
| `userMenuPlay_RawEditCustom` | `0x612ceb14` |
| String xref / handler | `0x60f02f89` / `0x60f02f66` |
| Option table used by handler | `0x612ceac4` |
| Class vtable | `0x612cec20` |
| Constructor | `0x60f03157` |
| Option-descriptor vtable | `0x612cecf8` |
| Option-object allocator | `0x60f037d1` |
| Option builder | `0x60f0383e` |
| Set-1 mode-ID array | `0x612ceca0` |
| Set-2 mode-ID array | `0x612ceccc` |

`0x60f02f66` reads the 10 × 8-byte table at `0x612ceac4`, decoded as
`(index, mode)` pairs:

```text
(0,    0x9004)   (1,    0x9006)   (2,    0x9008)   (3,    0x900a)
(4,    0x900c)   (5,    0x900e)   (6,    0x9014)   (0x16, 0x9015)
(0xb,  0x9031)   (0xc,  0x9032)
```

`0x60f03157` copies three u16 IDs from the input. Input `0xd7` selects
`0x612ceca0`, count `11` (instruction `MOV 11,d0`; bytes `80 0b` at
`0x60f0322c`) and mode `0x20b`. Input `0xd8` selects `0x612ceccc`, count `11`
(bytes `80 0b` at `0x60f03245`) and mode `0x20c`.

Set-1 IDs at `0x612ceca0`, 11 × u32:

```text
01fc 01f8 01f0 01ea 01ee 0400 01ec 01fe 0200 0202 02ac
= 0x1fc 0x1f8 0x1f0 0x1ea 0x1ee 0x400 0x1ec 0x1fe 0x200 0x202 0x2ac
```

Set-2 IDs at `0x612ceccc`, 11 × u32:

```text
01fd 01f9 01f1 01eb 01ef 0404 01ed 01ff 0201 0203 02ae
= 0x1fd 0x1f9 0x1f1 0x1eb 0x1ef 0x404 0x1ed 0x1ff 0x200 0x202 0x2ae
```

Original bytes:

```text
0x612ceca0  fc010000 f8010000 f0010000 ea010000 ee010000
           00040000 ec010000 fe010000 00020000 02020000 ac020000
0x612ceccc  fd010000 f9010000 f1010000 eb010000 ef010000
           04040000 ed010000 ff010000 01020000 03020000 ae020000
```

Option builder `0x60f0383e` installs callbacks at object `+0x58` and `+0x60`:

```text
0x60f038ed  fc cc 25 44 f0 60    MOV 0x60f04425,d0
0x60f0390c  fc cc 48 44 f0 60    MOV 0x60f04448,d0
```

`0x60f04425` and `0x60f04448` both call `0x60f04520`; `0x60f04520` writes the
selected value into the option object at `+0x3a`. Getters `0x60f03ee7` and
`0x60f03f2c` return `object+0x36` and `object+0x44`. Validator `0x60f0327f`
compares setting values through `0x6085c41b`, sets `object+0x34` on mismatch,
and special-cases `0x2ac/0x2ae`.

### 1a. Selector and option-object layout

Constructor wrapper `0x60f03157` allocates `0x48` bytes at `0x60f03194`, stores
the singleton at `0x61ea22b8`, and initializes through `0x60f031c4`. Decoded
fields:

| Offset | Meaning |
|---:|---|
| `+0x2c` | input ID triple copied from the caller |
| `+0x32` | row count, `11` (`MOV 11,d0` at `0x60f0322c`/`0x60f03245`) |
| `+0x34` | selected index |
| `+0x38` | allocated `count*2` array |
| `+0x3c` | pointer to `0x612ceca0` or `0x612ceccc` |
| `+0x40` | child option object from `0x60f037d1` |
| `+0x44` | mode `0x20b` / `0x20c` |

Option-object constructor `0x60f037d1` allocates `0x70` bytes, stores the
singleton at `0x61ea22bc`, and initializes through `0x60f0383e` with vptr
`0x612cef78`. Important decoded fields:

| Offset | Meaning |
|---:|---|
| `+0x2c` | setting argument |
| `+0x32` | setting ID |
| `+0x34` | default `0xc80` |
| `+0x36` | current setting ID |
| `+0x38` | option count from config-service vtable `+0x18` |
| `+0x3a` | selected index |
| `+0x40` | option value array (`count*4`) |
| `+0x44` | default index `2` |
| `+0x58` / `+0x60` | callbacks `0x60f04425` / `0x60f04448` |
| `+0x68` | `{0,0}` terminator |

Callback/config flow:

- `0x60f04425` / `0x60f04448` call config singleton `0x608a8852` vtable `+0`
  with `(settingId, 1 or 2, 0)`, then call `0x60f04520`.
- `0x60f04520` calls `0x608a8852` vtable `+8` to read the current value, scans
  `object+0x40[i]`, and sets `object+0x3a` to the matching index.
- `0x60f0327f` reads the current value via vtable `+8`, iterates options, calls
  property helper `0x6085c41b`, then invokes the returned property object's
  vtable `+0`; return `1` clears the slot word, otherwise it is set. This is a
  **property-writability/availability gate**, not a direct TPC write.
- `0x60f03bc9` uses the same helper's vtable `+0` and `+0x24` to update per-option
  disable words; `0x60f03d31` filters option arrays using the 41-entry table at
  `0x612cee30`.

`0x6085c41b` returns singleton `*(0x61e852fc)`, initialized once by
`0x6085c480` with vptr `0x60b37578`. It is a generic property-service accessor:
no property-code constants `0x18c..0x190` occur in it or in the inspected GUI
selector path.

### 1b. Auxiliary option tables

Table `0x612cee00`, 6 × 8 bytes, scanned by `0x60f0383e`/`0x60f03ba1` for
`{setting ID, flags, pointer}`:

| Setting ID | Flags | Pointer |
|---:|---:|---:|
| `0x1f0` | `1` | `0x612ced58` |
| `0x1f1` | `1` | `0x612ced64` |
| `0x1f8` | `4` | `0x612ced70` |
| `0x1f9` | `4` | `0x612ceda0` |
| `0x2ac` | `2` | `0x612cedd0` |
| `0x2ae` | `2` | `0x612cede8` |

Table `0x612cee30`, 41 × 8 bytes, is passed to `0x60f03d31` **only** when the
setting ID is `0x1f8` or `0x1f9` (Color Tone filtering). Its first entry is
`{0x7, 0, 0x157}`, i.e. `MODE_SHARP` appears in this table, but the proven use
context is option filtering for Color Tone, not a sharpness selector. Do not
mistake this for a target-property map.

**Inferred:** adding four rows means editing both ID arrays, their count, the
option-descriptor construction, and probably the validator/callback special
cases. No static patch was produced.

---

## 2. PROVEN: target setting names

Names come from block-2 offset `0x20403f0 + id*52`. Nonzero name bytes are
listed; every record is zero-padded to 52 bytes.

| ID | Block-2 offset | Name |
|---:|---:|---|
| `0x7` | `0x204055c` | `MODE_SHARP` |
| `0x8` | `0x2040590` | `MODE_CONTRAST` |
| `0x3b` | `0x2040fec` | `MODE_SATURATION_LEVEL` |
| `0x69` | `0x2041944` | `MODE_TONE` |
| `0xd0` | `0x2042e30` | `MODE_TONE_CUSTOM` |
| `0x17e` | `0x2045188` | `MODE_TONE_CONTROL_LOW` |
| `0x17f` | `0x20451bc` | `MODE_TONE_CONTROL_HIGH` |
| `0x2b2` | `0x2049018` | `MODE_TONE_CONTROL_MIDDLE` |
| `0x375` | `0x204b7b4` | `MODE_TONE_CONTROL_HIGH_GENERAL` |
| `0x376` | `0x204b7e8` | `MODE_TONE_CONTROL_MIDDLE_GENERAL` |
| `0x377` | `0x204b81c` | `MODE_TONE_CONTROL_LOW_GENERAL` |
| `0x1ea` | `0x2046778` | `MODE_RAW_EDIT_1_EXPREV` |
| `0x1eb` | `0x20467ac` | `MODE_RAW_EDIT_2_EXPREV` |
| `0x1ec` | `0x20467e0` | `MODE_RAW_EDIT_1_TONE_CONTROL_HIGH` |
| `0x1ed` | `0x2046814` | `MODE_RAW_EDIT_2_TONE_CONTROL_HIGH` |
| `0x1ee` | `0x2046848` | `MODE_RAW_EDIT_1_TONE_CONTROL_LOW` |
| `0x1ef` | `0x204687c` | `MODE_RAW_EDIT_2_TONE_CONTROL_LOW` |
| `0x1f8` | `0x2046a50` | `MODE_RAW_EDIT_1_COLORTONE` |
| `0x1f9` | `0x2046a84` | `MODE_RAW_EDIT_2_COLORTONE` |
| `0x1fc` | `0x2046b20` | `MODE_RAW_EDIT_1_QUALITY` |
| `0x1fd` | `0x2046b54` | `MODE_RAW_EDIT_2_QUALITY` |
| `0x400` | `0x204d3f0` | `MODE_RAW_EDIT_1_TONE_CONTROL_MIDDLE` |
| `0x404` | `0x204d4c0` | `MODE_RAW_EDIT_2_TONE_CONTROL_MIDDLE` |

There is **no exact `MODE_GRADATION` record**. The existing RAW-editor
gradation-like rows are the three `MODE_RAW_EDIT_*_TONE_CONTROL_*` pairs;
global `MODE_TONE*`/`MODE_TONE_CONTROL_*` IDs are candidates but are not yet
proven to be the intended new row.

---

## 3. PROVEN: `RAW_EDIT_INFO` snapshot layout

Debug strings at `0x60c1470c`–`0x60c14bdc` name the fields in
`CmpERaw_EditRawComponent::check_execute_edit_raw#` (`0x60a6f1b0`). Decoded
layout for one `RAW_EDIT_INFO` block:

Corrected layout for one 30-byte `RAW_EDIT_INFO` block:

| Offset | Width | Set 1 ID | Set 2 ID | Field |
|---:|---:|---:|---:|---|
| `+0x00` | u16 | `0x1ea` | `0x1eb` | `exp_rev` |
| `+0x02` | s8 | `0x1ec` | `0x1ed` | `tone_high` |
| `+0x03` | s8 | `0x400` | `0x404` | `tone_middle` |
| `+0x04` | s8 | `0x1ee` | `0x1ef` | `tone_low` |
| `+0x05` | u8 | `0x1f0` | `0x1f1` | `wb_mode` |
| `+0x06` | u8 | `0x1f2` | `0x1f3` | `mwb` |
| `+0x07` | u8 | `0x1f4` | `0x1f5` | `custom_wb` |
| `+0x08` | u8 | `0x1f6` | `0x1f7` | `owb` |
| `+0x09` | u8 | `0x1f8` | `0x1f9` | `color_tone` |
| `+0x0a` | u8 | `0x1fa` | `0x1fb` | `filter` |
| `+0x0b` | u8 | `0x1fc`/`0x452` | `0x1fd`/`0x453` | `ps` |
| `+0x0c` | u8 | `0x1fe` | `0x1ff` | `aspect` |
| `+0x0d` | u8 | `0x200` | `0x201` | `NF` |
| `+0x0e` | u8 | `0x202` | `0x203` | `color_rgb` / `color_space` |
| `+0x0f` | — | — | — | unused/padding |
| `+0x10` | u16 | `0x207` | `0x208` | `wb_kelvin` |
| `+0x12` | u8 | `0x296` | `0x297` | `color_phase` |
| `+0x13` | u8 | `0x2ac` | `0x2ae` | `digital_shift` |
| `+0x14` | u16 | `0x401` | `0x405` | `art_effect` |
| `+0x16` | u16 | `0x402` | `0x406` | `cc2_select` |
| `+0x18` | u16 | `0x403` | `0x407` | `mono_creator_select` |
| `+0x1a` | u16 | `0x267` | `0x267` | Color Creator hue |
| `+0x1c` | u16 | `0x268` | `0x268` | Color Creator saturation |

**Correction:** an earlier interpretation placed `digital_shift` at `+0x1e`.
The decoded store is `MOV 19,a3; ADD d2,a3; MOVBU d0,(a3)` at `0x60a6f50f`,
so Digital Shift is at `+0x13` and **inside** the `0x1e` compare window.

Current and backup blocks are `0x20` bytes apart:

```text
current base  0x60a6f205 / 0x60a6f398  fa c2 3e 05    ADD 0x53e,d2
backup base   0x60a6f69e                 fa d2 1e 05    ADD 0x51e,a2
compare       0x60a6f7d9  f1 e9 98 80 1e dd a2 48 5b ff c0 08
```

Compare and post-success backup copy both use `0x1e` bytes:

```text
60a6f7dc  80 1e                 MOV 30,d0             ; 0x1e
60a6f7de  dd a2 48 5b ff c0 08  CALL 0x60024080       ; memcmp

60a6fb64  24 1e 05              MOV 0x51e,a0          ; backup dst
60a6fb69  25 3e 05              MOV 0x53e,a1          ; current src
60a6fb6e  80 1e                 MOV 30,d0             ; 0x1e
60a6fb70  dd e9 14 59 e6 f0 1c  CALL 0x47001059       ; memcpy
```

Only `0x00..0x1d` are compared/copied; `0x1e/0x1f` are spare within the `0x20`
separation. Any added fields must update both length immediates and, if the
fields exceed two bytes, one of the two block-base immediates.

---

## 4. Digital Shift precedent

Digital Shift is an existing RAW Edit control, not one of the four proposed
additions. The setting-name table proves:

| IDs | Names |
|---|---|
| `0x2ac` / `0x2ae` | `MODE_RAW_EDIT_1_DIGITAL_SHIFT` / `MODE_RAW_EDIT_2_DIGITAL_SHIFT` |
| `0x491` / `0x492` | `MODE_RAW_EDIT_1_DIGITAL_SHIFT_ANGLE_VERTICAL` / `_HORIZONTAL` |
| `0x493` / `0x494` | `MODE_RAW_EDIT_2_DIGITAL_SHIFT_ANGLE_VERTICAL` / `_HORIZONTAL` |
| `0x495` / `0x496` | `MODE_RAW_EDIT_1_DIGITAL_SHIFT_OFFSET_VERTICAL` / `_HORIZONTAL` |
| `0x497` / `0x498` | `MODE_RAW_EDIT_2_DIGITAL_SHIFT_OFFSET_VERTICAL` / `_HORIZONTAL` |

The TPC dump labels at `0x6163a4ed`–`0x6163a54c` show six renderer fields:

```text
+0x68  dig shift set
+0x6c  digshf ang vert
+0x70  digshf ang hori
+0x74  digshf ofst vert
+0x78  digshf ofst hori
+0x7c  digital telecom
```

GUI special handling is proven:

- `0x60f030d3` checks `0x491..0x494` and selects string `0x612cebc5`:
  `[GUI MENU]userMenuPlay_RawEditCustom::MenuCursorMove MODE_RAW_EDIT_1/2DIGITAL_SHIFT_ANGLE`.
- `0x60f0327f` checks `0x2ac/0x2ae`, calls the UI facade at `0x6089cae3`
  plus vtable slot `+0x3c`, and tests for return `0xf0000001`.
- The snapshot store is `0x60a6f50f` (`MOV 19,a3; ADD d2,a3; MOVBU d0,(a3)`),
  i.e. `RAW_EDIT_INFO+0x13`, inside the compare/copy window.

So Digital Shift is already a **special-case, multi-field, one-byte-snapshot
control**. It is a useful precedent, but also a warning: one visible row can
require several setting IDs, TPC fields, and callback exceptions.

---

## 5. PROVEN: `TPC_EDIT_BASE_PARAM` field layout

Debug labels begin at `0x6163a2ff`; generic labels for the relevant fields:

| Offset | Label |
|---:|---|
| `+0x00` | `raw kind` |
| `+0x04` | `develop mode` |
| `+0x08` | `image size` |
| `+0x0c` | `compress rate` |
| `+0x10` | `aspect ratio` |
| `+0x14` | `stl noisfilt` |
| `+0x18` | `color rgb` |
| `+0x1c` | `wb` |
| `+0x20` | `wb_bias_a` |
| `+0x24` | `wb_bias_g` |
| `+0x28` | `cust_wb_bias` |
| `+0x2c` | `expo bias comp` |
| `+0x30` | `tone control low` |
| `+0x34` | `tone control mid` |
| `+0x38` | `tone control hi` |
| `+0x3c` | `sharpness` |
| `+0x40` | `contrast` |
| `+0x44` | `saturation lvl` |
| `+0x48` | `tone` |
| `+0x4c` | `ifinish efct lvl` |
| `+0x50` | `monotone filter` |
| `+0x54` | `monotone color` |
| `+0x58` | `col cre color` |
| `+0x5c` | `col cre vivid` |
| `+0x60` | `art effect` |
| `+0x64` | `part color phase` |
| `+0x68` | `dig shift set` |
| `+0x6c`..`+0x7c` | Digital Shift angle/offset fields |

Initial and current instances are at `0x6238f6e0` and `0x6238f760`; both are
BSS/runtime data and are not present in the static image.

---

## 6. PROVEN: property dispatch and descriptor table

Calls:

```text
play_tpc_rawedit_set_param  0x6148dc94
  -> 0x61471319
  -> 0x614723ce            ; copies 0x80-byte init/current blocks
```

```text
0x61471329  cd a5 10 30 10    CALL 0x614723ce
```

`0x614723ce` copies `0x80` bytes into init `0x6238f6e0`; `0x6147240f` copies
`0x80` bytes into current `0x6238f760` and iterates 39 descriptors at
`0x60284b8c`. Descriptor stride is 24 bytes:

```text
[code | type<<16, flags, default, table, count, extra]
```

First descriptor bytes at `0x60284b8c`:

```text
2d d1 04 00 00 02 00 00 01 00 00 00 a8 4d ea 61 03 00 00 00 00 00 00 00
```

Generic direct-global map relative to current base `0x6238f760`:

```text
d17c -> +0x04     d17d -> +0x08     d17e -> +0x0c
d17f -> +0x10     d182 -> +0x14     d183 -> +0x18
d184 -> +0x1c     d185 -> +0x20     d186 -> +0x24
d187 -> +0x28     d188 -> +0x2c     d189 -> +0x30
d18a -> +0x34     d18b -> +0x38     d18c -> +0x3c
d18d -> +0x40     d18e -> +0x44     d18f -> +0x48
...
d19c -> +0x7c
```

Special pseudo-properties `d180/d181` are computed from `d17f`/`d17d` through
`0x60424d64`/`0x60424d78`, with handlers `0x61472eeb`/`0x61472f2d`.
Other special handlers decoded: `d12d`, `d12e`, `d12f`, `d179`, `d17a`,
`d17b`.

Debug/log helpers `0x615f65c1`, `0x615f658a`, `0x615f8484`, `0x615f84cd` are
gated by RAM flags (`0x6238f644` / `0x6238f828`) and are **not** property
writes; real writes go through `0x614723ce` and its dispatchers.

### 6a. PROVEN: no direct GUI-ID → `d18c..d190` bridge found

Descriptor entries 22–26 at `0x60284b8c` are:

```text
0x4d18c / type 0x201 / default 0
0x4d18d / type 0x201 / default 0
0x4d18e / type 0x201 / default 0
0x4d18f / type 0x201 / default 2
0x4d190 / type 0x201 / default 0
```

The low 16 bits are the `d18c..d190` codes mapped above to `+0x3c/+0x40/+0x44/
+0x48/+0x4c`. Small property codes `0x18c..0x190` are compared in other code,
for example `0x60aa620a`, `0x608142bb`, `0x608c7c93`, and `0x60ac9e6f`. Those
are property/UI-action dispatch sites, not `MODE_*` setting-ID tables.

No `CMP` for `0x7`, `0x8`, `0x3b`, `0x69`, `0xd0`, `0x17e`, `0x17f`, `0x2b2`,
`0x375`, `0x376`, or `0x377` was found in `0x60f03157`, `0x60f037d1`,
`0x60f0327f`, `0x60f03bc9`, or `0x60f045ad`. Therefore the four-control
mapping remains **inferred from field names and descriptor order only**.

---

## 7. PROVEN: config fill and producer tables

### 7a. Mini dispatcher `0x61470be5`

`0x6147218d` walks 39 × 24-byte runtime descriptors at `0x61ea4edc` and calls
mini dispatcher `0x61470be5` with descriptor `d17c..d19c`. The dispatcher uses
`ASL2 d0` (×4) to index 32-bit handler table `0x61584a54`. Direct pointer/count
constants from the handlers:

| Descriptor | Payload pointer | Count |
|---|---:|---:|
| `d17c` | `0x61ea46f4` | `0x28` |
| `d17d` | `0x61ea47b4` | `7` |
| `d17e` | `0x61ea47e4` | `4` |
| `d17f` | `0x61ea47f4` | `5` |
| `d180`, `d181` | `0x61ea4808` | `1` |
| `d182` | `0x61ea480c` | `4` |
| `d183` | `0x61ea481c` | `2` |
| `d184` | `0x61ea4828` | `0x14` |
| `d185`, `d186` | `0x61ea4860` | `0xf` |
| `d187` | `0` | `0` |
| `d188` | `0x61ea497c` | `0x19` |
| `d189`–`d18b` | `0x61ea49e0` | `0xf` |
| `d18c`–`d18e` | `0x61ea4a1c` | `5` |
| `d18f` | `0x61ea4a30` | `4` |
| `d190` | `0` | `0` |
| `d196` | `0x61ea4c4c` | `2` |
| `d19c` | `0x61ea4d68` | `2` |
| others | `0` | `0` |

### 7b. Main config fill `0x61470cb6`

Main dispatcher indexes jump table `0x61584cd8`. It calls helper `0x614723a7`,
which reads runtime flag `0x6238f6e0` and returns `1/2/3` for values `1/2/3`,
otherwise `1`. Decoded descriptor branches:

| Descriptor | Condition | Payload / count |
|---|---|---|
| `d17c` | `a3==1` | `0x61ea46f4 / 0x28` |
| `d17c` | else | `0x61ea4794 / 8` |
| `d17d` | `a3==1 / 2 / else` | `0x61ea47b4/7`, `0x61ea47d0/3`, `0x61ea47dc/2` |
| `d17e` | `a3==1` | `0x61ea47e4/4`; else zero |
| `d184` | helper result `13` | `0x61ea489c/0x38`; else zero |
| `d18c`–`d18e` | raw-kind `0x8201,0x8301,2,1,0x8003,0x8001,0x8701` | `0x61ea4a1c/5` |
| `d18f` | same raw-kind set | `0x61ea4a30/4` |
| `d190` | raw-kind `0x8201` only | `0x61ea4a40/3` |
| `d193` | raw-kind `0x8501` only | `0x61ea4a74/0x1e` |
| `d196` | raw-kind `0xad01/0xad02/0xad03` | `0x61ea4c04/0x12` |
| `d197` | default | `0x61ea4c4c/2` |
| `d197` | `a3==2/3` or `d19c==1` | `0x61ea4c54/1` |
| `d198`, `d199` | `d197==1` | `0x61ea4c58/0x29` |
| `d19a`, `d19b` | `d197==1` | `0x61ea4cfc/0x1b` |

Static lookup tables include `0x61584c58`, `0x61584ad8`, and `0x61584b58`.
`0x61470d34` indexes `0x61584c58` by `(raw_kind & 0x0f) << 3` after accepting
keys `1..0x8701`.

The `0x61ea46xx`–`0x61ea4dxx` tables and the 39 × 24-byte descriptor array at
`0x61ea4edc` are BSS/runtime data. Their pointer constants and counts are
file-backed; their **contents** are not present in the static image. A dump of
`0x61ea4d80`–`0x61ea4e10` is zero.

### 7c. Producer `0x6147eb22 -> 0x6148dc32`

Caller `0x6147d246` passes output buffer `a3`, input `SP+48`, and the
zero-success result of `0x614769c1`. Producer entry calls `0x6148dc32` with
`d0=2`, so the logged struct is `TPC_EDIT_BASE_PARAM`, not `TPC_RAW_BUFF_INFO`.

`0x6148dc32` logging dispatch: `d0=1` → `0x615f8484`
(`TPC_RAW_BUFF_INFO`), `d0=2` → `0x615f84cd` (`TPC_EDIT_BASE_PARAM`).
`0x6148dc36` is `play_tpc_rawedit_get_param`; `0x6148dc94` is set.

Producer lookup results for the four requested controls **[proven table
addresses/strides/counts, field labels from logger strings]**:

| Input field | Input offset | Lookup table | Stride × count | Output write | Output label |
|---|---:|---:|---:|---:|---|
| `sharpness` | `+0x3c` | `0x615899e4` | `8 × 5` | `+0x65be` u16 | `mode_shp` |
| `contrast` | `+0x40` | `0x61589a0c` | `8 × 5` | `+0x65c4` u16 | `mode_contrast` |
| `saturation_lvl` | `+0x44` | `0x61589a34` | `8 × 5` | `+0x65e4` u16 | saturation (inferred from input field) |
| `tone` | `+0x48` | `0x61589a5c` | `12 × 4` | `+0x65c6` u16, `+0x65c8` byte | `mode_tone`, `mode_tone_rev` |
| tone low/mid/high | `+0x30/+34/+38` | helper `0x6147f577` + `0x6158996c` | `8 × 15` | `+0x68c5/+68c7/+68c6` | tone-control values |

The `+0x65xx/+0x68xx` offsets are **output/raw-buffer fields**, not input
`TPC_EDIT_BASE_PARAM` offsets. All producer field blocks test the `0x614769c1`
result against zero and skip the block when non-zero.

This proves that the existing renderer path already consumes sharpness,
contrast, saturation and tone from `TPC_EDIT_BASE_PARAM`. Counts are `5` for
sharpness/contrast/saturation, `4` for tone, and `15` for the three tone-control
fields.

---

## 8. PARTIALLY TRACED: GUI → snapshot → save

Vtable `0x612cec20` begins `60f02ed1 60edcfbd 60f02f2f 60f02f66`.
`0x60f02f2f` is the `startCustomEdit` entry path:

```text
60f02f4b  CALL 0x60f03157          ; build selector object
60f02f50  MOV a0,(204,a3)          ; store at parent +0xcc
60f02f54  CALL 0x60f0455f          ; build RAW-edit preview component
```

Singletons: selector `0x61ea22b8`, option object `0x61ea22bc`, preview
component `0x61ea22d0`.

Preview chain `0x60f02f54 -> 0x60f0455f -> 0x60f045ad -> 0x60f04e2b` builds an
object with:

| Offset | Meaning |
|---:|---|
| `+0x128` | selector object pointer |
| `+0x130` | row count from getter `0x60f033b0` |
| `+0x132` | selected index from getter `0x60f033aa` |
| `+0x134`, `+0x138` | `count*4` arrays; `+0x138` filled with RAW setting IDs via `0x60f033d9` |
| `+0x13c`, `+0x140`, `+0x144` | parallel arrays from `0x612cfcd8` / `0x612cfd88` for raw kinds `0xd7` / `0xd8` |

Example entry at `0x612cfcd8`: `ea010000 d8ef2c61 a0f02c61 19000000`.

Selector getters used by the preview component:

```text
60f033aa  MOVHU (52,a0),d0   ; selector +0x34, selected index
60f033b0  MOVHU (50,a0),d0   ; selector +0x32, count
60f033d9  selector +0x3c[index] -> u32 RAW setting ID
60f033f9  MOV (64,a0),a0     ; selector +0x40, child option object
```

Snapshot values are read with global getter `0x602eeec8(id)` and written into
the block with `MOVHU`/`MOVBU`. Selector-side handlers call the config facade
and global setter `0x602eef1b` (`d0` = setting ID, `d1` = value). After a
successful compare, the current block is copied to backup at `0x60a6fb64`, and
the component invokes `0x6099143d` with `d0=2`, `d1=39`; exact save semantics
are **inferred**, not proven.

### 8a. PROVEN NEGATIVE: no GUI → TPC setter bridge found

The TPC path is proven only in isolation:

```text
0x61489471  CALL 0x6148dc91      ; play_tpc_rawedit_set_param entry
0x6148dcaa  CALL 0x61471319
0x61471329  CALL 0x614723ce      ; copies 0x80-byte init/current blocks
```

No direct call from `0x60f02f2f`, `0x60f03157`, `0x60f045ad`, or
`check_execute_edit_raw` to `0x6148dc91` was found. Absolute-pointer xref
scans also found none; the only direct caller is `0x61489471` in the TPC
producer dispatch. Therefore **whether GUI edits are copied into
`TPC_EDIT_BASE_PARAM` before save remains unresolved**.

Digital Shift has its own save helper `0x60a6fd74`, called from `0x60a73cc4`.
It builds a `0x60`-byte stack structure from IDs `0x1fe/0x1ff` and
`0x491..0x498` and writes a u16 at stack offset `+0x30`. This is a
Digital Shift-specific producer, not the general `TPC_EDIT_BASE_PARAM` copy.

Note: the six `startCustomEdit` strings are referenced as PC-relative
immediates, so absolute-pointer string xref scans miss them.

---

## 9. Original bytes recorded for future verification

| Runtime address | File offset | Bytes |
|---:|---:|---|
| `0x60a6f205` | `0xa4e1e5` | `fac23e05f1e8f0702cec01ddb8fc87ff00049002f1684330f0502c0004dda6fc` |
| `0x60a6f69e` | `0xa4e67e` | `fad21e05f06218420800ddddf7d9ffa00cfccccc49c1604204f8420210420800` |
| `0x60a6f7d9` | `0xa4e7b9` | `f1e998801edda2485bffc008a000c916fccc0a4cc160420400dd93f6d9ffa00c` |
| `0x612ceca0` | `0x12adc80` | `fc010000f8010000f0010000ea010000ee01000000040000ec010000fe0100000002000002020000ac020000` |
| `0x612ceccc` | `0x12adcac` | `fd010000f9010000f1010000eb010000ef01000004040000ed010000ff0100000102000003020000ae020000` |
| `0x60f0321f` | `0xee21ff` | `fac8d700c912fccca0ec2c6163800bf0702c0b02ca19f8bc0cfac8d800c913fcccccec2c6163800bf0702c0c02f81244` |
| `0x60f038ed` | `0xee28cd` | `fccc2544f060f810043c202070f804043c20289558f17d61f81504683c2028fc` |
| `0x60f0390c` | `0xee28ec` | `fccc4844f060f810043c202870f804043c20309560f17d61f8150400603c2030` |
| `0x60f04520` | `0xee3500` | `00420493dd2e439aff0004f008f86332f82a083d51f0f29038f17cf060040ca4` |
| `0x61471329` | `0x1450309` | `cda51030100c4a04004208420c421080022d30019002f1da1ef1e9dd7d521800` |
| `0x60284b8c` | `0x263b6c` | `2dd104000002000001000000a84dea6103000000000000002ed1040000020000` |
| `0x60a730c0` | `0xa520a0` | `220c804ffa109005fa100001fccc315ac160420400ddb0bd` |

Note: MN103 disassembly prints many immediates in decimal. For example
`MOV 11,d0` at `0x60f0322c` is bytes `80 0b`, i.e. count `0x0b`, and
`MOV 30,d0` at `0x60a6f7dc` is bytes `80 1e`, i.e. length `0x1e`.

---

## 10. f0109 pre-build gate

No repo-side evidence was found that an `f0109` patch succeeded:

- ASCII grep, filename search, and `git log --all --grep=f0109 -i` in
  `/Users/daniel/Documents/E-M1-Miii` returned no matches.
- Binary-safe scans of `.bin`/`.BIN` artifacts found no ASCII `f0109`.
- `caduceus-ep7` contains 78 incidental text hits across 55 files, including
  `export cd93fef010b000 / import cd3ffef01093bf00` in
  `patches/hsl/ep7/port_map.json` and a payload fragment in
  `releases/test12-editor/edits.json`; none is a build marker or success
  record.

Therefore: **any future build must explicitly verify that the `f0109` patch
succeeded before proceeding.** This probe did not patch or build anything.

---

## 11. Risk register

| Risk | Evidence | Consequence |
|---|---|---|
| GUI count/array mismatch | two 11-ID arrays, count `MOV 11,d0`, 17-pair option table `0x612ceac4` | Wrong row count, blank rows, or wrong setting IDs |
| Callback/validator mismatch | callbacks `0x60f04425`/`0x60f04448`, validator `0x60f0327f`, special cases `0x2ac/0x2ae` and `0x491..0x494` | Value changes may not persist or may trigger wrong UI state |
| `RAW_EDIT_INFO` layout | `0x20` current/backup separation, `0x1e` compare/copy, `digital_shift` at `+0x13`, spare `+0x1e/+0x1f` | New fields may overwrite adjacent block or require two length edits plus a base rebase |
| TPC field/descriptor mismatch | 39 descriptors at `0x60284b8c`, 32 dumped fields, `0x80` current struct | Renderer may receive defaults or stale values |
| Runtime-only option tables | BSS tables `0x61ea46xx`–`0x61ea4dxx` absent from static image; only pointers/counts are file-backed | Static byte edits cannot directly set option values/ranges |
| Property bridge unresolved | no direct `MODE_*` → `d18c..d190` bridge found; descriptor order only | Candidate mapping may be wrong |
| Save/preview path partially traced | `0x60f02f2f` → `0x60f0455f` → `0x60f045ad` → `0x60f04e2b`; backup copy at `0x60a6fb64`; `0x6099143d` save semantics inferred | Edits may preview but not save, or vice versa |
| GUI → TPC bridge unresolved | no call from GUI/snapshot to `0x6148dc91`; only direct caller `0x61489471` | New values may never reach `TPC_EDIT_BASE_PARAM` before rendering/save |
| f0109 gate unverified | no success evidence found | Future build must not proceed without explicit verification |

---

## 12. Current conclusion and next static steps

**Proven:** the GUI arrays, RAW_EDIT_INFO layout and corrected field offsets,
compare/copy lengths, TPC field names/offsets, descriptor table, Digital Shift
special cases, producer lookup tables/strides/counts for the four target fields,
the GUI/preview component chain, and exact original bytes above.

**Proven negative:** no direct GUI-ID → TPC-descriptor bridge exists in the
inspected selector/option code, and no direct GUI/snapshot call to the TPC
setter `0x6148dc91` was found.

**Not yet proven:** any indirect bridge, the runtime-populated config tables'
values/ranges, exact save semantics after `0x6099143d`, and whether new GUI
values reach `TPC_EDIT_BASE_PARAM` before rendering/save.

Next read-only steps:

1. Recover the BSS table contents/producers for `0x61ea46xx`–`0x61ea4dxx`.
2. Correlate `0x7/0x8/0x3b` and the `MODE_TONE*` candidates with property
   codes and option tables.
3. Prove the indirect route from global settings/`0x602eef1b` to
   `0x6148dc91` and the exact `0x6099143d` save semantics.
4. Only after a direction decision: verify `f0109`, then design a patch.

No build, install, camera flash, or firmware modification is authorized by
this document.
