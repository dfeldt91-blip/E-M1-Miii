# ART filter variant identity at the Gradation get/set

Status: **static analysis + OM-Emu measurements (E139, stock 1.6); no camera.**
Firmware: official 1.6 `OLY_E_139_1600_0000_0000.BIN`
(sha256 `4f9ea315…a09aac`), runtime base `0x60021020`, blob B `0x60c6c000`.
Nothing was flashed. The picker run used a minimal in-memory SCP-cell patch
built in `/tmp` from `tools/patch_art_gradation_scp.py`; the only repo change
is this document.

Related: [ART_GRADATION_PROP.md](ART_GRADATION_PROP.md),
[ART_GRADATION_PER_FILTER.md](ART_GRADATION_PER_FILTER.md),
[ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md),
[ART_FILTER_MENU.md](ART_FILTER_MENU.md), [ART_MENU_ADD.md](ART_MENU_ADD.md),
[ART_TONE_SLOTS.md](ART_TONE_SLOTS.md),
[ART_EMU_PICTURE_MODE.md](ART_EMU_PICTURE_MODE.md).

## Summary

* At the Gradation property get/set (`0x6005fa9c` / `0x6005fb4d`, or the SID
  wrappers `0x602ca6a5` / `0x602ca6c1`) **no register or stack field carries the
  ART variant**. `d0`/`d1` are the property/SID and index (get) or the SID and
  GUI value (set); `a0`/`a1` are the data pointer and value.
* The variant is live in the **settings database** the whole time:
  `MODE_ART_EFFECT_TYPE_<family>` (e.g. SID `0x16a` for Pop Art) maps to
  property **`0x44c1`**, one byte index per family. Its value is the entry's
  subtype (I/II/III/…, 1-based). The family is the ART family of the Picture
  Mode code (property `0x9481`): the 12-entry GUI → family map `0x611d6a44`
  joined with the `0x6f` validator alt list (code → GUI).
* This is **synchronous and independent of the tone job and of the ART
  screen**. It was measured at the Gradation editor and at the real
  `0x8eb9/0` property write.
* Two other sources are *not* reliable at the picker: the ART screen object
  `+0xc8` (`0x61b0f438`) and SID `0x117` (`0x2891/0`) are ART-screen focus
  state and do not follow the SCP Picture Mode dial. `KEYCELL` (the job key
  the tone selector saw) is still only valid after a tone job.
* Variants do need distinct storage under the owner's requirement ("every menu
  entry distinct"); today every ART entry shares `0x69`. The new source lets a
  per-filter table key on `(code, subtype)` without the `KEYCELL` dependency.

## 1. The Gradation get/set path and what is live there

The ART Gradation cell resolves to cell id `0x69`. OK opens the direct-function
Gradation editor, whose dial reads and writes setting `0x69`
(`MODE_TONE`) and, for Auto, `0x9f` (`MODE_TONE_REV`). Layers:

| Layer | Entry | Arguments | Variant present? |
|---|---|---|---|
| Settings UI | `0x602ca6a5` get / `0x602ca6c1` set | `d0` SID, `d1` GUI value (set) | no |
| Property | `0x6005fa9c` get / `0x6005fb4d` set | `d0` property, `d1` index, `a0` base/data, `a1` value | no |
| Value | `0x60060140` read / `0x6005fc0a` write | resolved base + index | no |

Measured at the real `0x8eb9/0` write after one dial step in the picker
(`break:0x6005fb4d`): `d0=0x8eb9 d1=0 a0=0 a1=1`. The four writes of one step
are the ones already documented in ART_GRADATION_PROP §2 (`0x8b54/0x69`,
`0x8eb9/0`, `0x8b54/0x9f`, `0x9961/0`). None of them has a variant field; the
editor's local value is the Gradation list index.

The variant must therefore be read from memory. The candidates that exist at
that moment are sections 2 and 3.

## 2. Identity sources found

Family key = SID `0x117` value (property `0x2891/0`); family SID = table
`0x60fb7dcc` entry; subtype = SID `<family>` value (property `0x44c1/<index>`).

| # | Source | Where | Updates when | Lab result | Verdict |
|---|---|---|---|---|---|
| 1 | Picture Mode code | property `0x9481`, descriptor slot `0xa26a8808`, data `u8` | any PM change | `0x68` for Grainy II, `0x69` for Pin Hole III | **use** (family half) |
| 2 | Family key | SID `0x117` → `0x2891/0` | ART screen walk only | `0x46` Pop Art, `0x4a` Grainy in the screen; **stayed `0x46`** through the SCP dial to Pin Hole III | not reliable alone |
| 3 | Family subtype | SID `<family>` → `0x44c1/<index>` | ART screen walk **and** SCP PM dial | Pop Art II `[1]=2`; Grainy II `[2]=2`; Pin Hole III `[3]=3`; Soft Focus leaves the family byte at `1` | **use** (variant half) |
| 4 | Generic subtype mirror | `0x44c1[0]` (SID `0x169`) | same paths | `2` at Pop Art II, `3` at Pin Hole III, `1` at Pin Hole I, **`0` at Soft Focus**, `0` outside ART | optional cross-check only |
| 5 | ART screen object | `0x61b0f370 + 0xc8` = `0x61b0f438`, `family*1000+subtype` | ART screen navigation | `0x58611`, `0x589f9`, `0x589fa`, `0x58de3` in the screen; **`0x53`/`0x54` after the SCP dial** (memory reused) | not reliable at the picker |
| 6 | `KEYCELL` job key | `01 VV MM 00`, tone selector `0x603df074` (`d1`) | each tone job | full key incl. variant, but only after a tone job; stale after a filter change (ART_GRADATION_PER_FILTER §5.3) | fallback only |
| 7 | Snapshot fields | `+26087` code, `+26824` variant, `+26850` Art record table; loader `0x60411db9` writes `+26824` at `0x60411e55` from record `+11` | image request building only | not present in the UI property context | not available at the picker |
| 8 | Constructor source | `job+4+21` → `job+0x2c2c` (`0x603807d0`) | image job construction | not present at the picker | not available |
| 9 | SCP tone-cell id | object `+0x58` slot 21 = `family<<16\|subtype` (e.g. `0x363`) | SCP draw | derived from #3, and `0xc80` when the family has no tone-table entry | derived, not a source |
| 10 | `0x6af` FILTER | SID `0x6af` | PM changes | `0` at Pop Art I/II, Grainy I/II, Pin Hole I | ruled out |
| 11 | PM globals | `0x61e88ba8`, `0x61e88bac`, `0x61e88b20`, `0x61e88b70` | not shown to track the ART selection | `0x61e88ba8/bac` = `0x64/0x64` at Grainy I and Pin Hole III; `0x61e88b70` = 0 | ruled out |
| 12 | Menu row values | PM `(gui<<8)\|variant`, SCP `(variant<<16)\|gui`, name `family*1000+subtype` | static resources | encode the variant, but are list data, not live state | resource, not a source |

## 3. The reliable identity

**`(code, subtype)` where `code` is property `0x9481` and `subtype` is
`0x44c1[family_index(code)]`.** Both are plain settings bytes; the read is
memory-only (no firmware call), so it is safe in the same hook that already
reads `0x9481` (ART_GRADATION_PROP §3.1).

The family index follows the ART GUI → family map `0x611d6a44`
(12 × `{u32 GUI, u32 family SID}`), joined with the `0x6f` validator main/alt
lists (`0x604bc4f4` / `0x604ae834`, which give code → GUI). Compiled per code
(`0x64..0x7c`):

| code | GUI | family SID | `0x44c1` index | stock variants |
|---:|---:|---:|---:|---|
| `0x64` | 8 | `0x16a` | 1 | I, II (III+ in mods) |
| `0x65` | 9 | - | - | I |
| `0x66` | 0x0a | `0x16d` | 4 | I, II |
| `0x67` | 0x0b | - | - | I |
| `0x68` | 0x0c | `0x16b` | 2 | I, II |
| `0x69` | 0x0d | `0x16c` | 3 | I, II, III |
| `0x6a` | 0x0e | `0x251` | 9 | I, II |
| `0x6b` | 0x0f | `0x16e` | 5 | I, II |
| `0x6c` | 0x10 | - | - | I |
| `0x6d` | 0x11 | `0x16f` | 6 | I, II |
| `0x77` | 0x12 | `0x170` | 7 | I, II |
| `0x78` | 0x13 | `0x1d3` | 8 | I, II |
| `0x79` | 0x1a | `0x291` | 10 | I, II, III |
| `0x7a` | 0x1b | `0x293` | 11 | I, II, III |
| `0x7b` | 0x3c | `0x58f` | 12 | I, II |
| `0x7c` | 0x3f | - | - | I |

Encodings to keep apart: property `0x9481` carries the **code** (`0x64..0x7c`);
`setting:0x6f` returns the **GUI byte** (validator alt list); the PM/SCP rows
carry `(gui<<8)|variant` / `(variant<<16)|gui` where a single-variant filter
stores variant `0` (`tools/art_atlas.py` `split_pm_value`/`split_scp_value`).
The family subtype and the job key are **1-based**, so a row variant `0` means
"single" and maps to subtype/variant `1`.

Rules:

* family present: `variant = u8[0x44c1 data + index]`; `0` is treated as `1`.
* family absent (the four single-variant families `0x65`, `0x67`, `0x6c`,
  `0x7c`): `variant = 1`. The job key for these singles is `0x010100MM`
  (ART_FILTER_MENU name table), so `1` is the camera's own variant.
* hidden codes `0x6e..0x76` have no GUI-map entry; treat as single (`1`) until
  a roster gives them variants.

Why `subtype` is the menu variant, not something else: the camera itself
computes the ART screen value as `family*1000 + subtype` from exactly these two
settings (`0x60d49d51..0x60d49dd5`, §4), and the name/PM/SCP rows reconcile as
`family*1000+subtype` / `(gui<<8)|variant` / `(variant<<16)|gui`
(ART_FILTER_MENU, "Reconciliation"). A family's subtype byte is also exactly
what selects its Art Effect tone-table entry (`0x16a0002 -> 0x363`,
ART_TONE_SLOTS).

### 3.1 Descriptor addresses

Same descriptor table layout as the existing PM hook (`0xa26a3dc8`,
stride 8, `{u16 key, u16 count, u32 data}`):

| Property | SID | Slot | Lab content |
|---|---:|---:|---|
| `0x9481` | `0x6f` | `0xa26a8808` | key `0x9481`, count 1, data `0x62446010` |
| `0x2891` | `0x117` | `0xa26a5210` | key `0x2891`, count 1, data `0x6241ea7a` |
| `0x44c1` | family SIDs | `0xa26a6028` | key `0x44c1`, count 13, data `0x6241eaa7` |

`0x44c1` data at Pin Hole III was
`03 01 01 03 01 01 01 01 01 01 01 01 01` (index 0 generic mirror = 3,
index 3 Pin Hole = 3).

## 4. Lab evidence (OM-Emu E139, `--nvram off`, stock)

All runs are the stock firmware; the picker runs add only the `/tmp` SCP-cell
patch (slot 22 → `0x69` + one direct-function record) so the ART Gradation
editor can be opened without any per-filter code.

### 4.1 ART screen walk (ok in ART mode, `right` × k)

| Focus | `setting:0x6f` | SID `0x117` | family SID | object `+0xc8` |
|---|---:|---:|---:|---:|
| Pop Art I | 8 | `0x46` | `0x16a`=1 | `0x58611` |
| Grainy I | 12 | `0x4a` | `0x16b`=1 | `0x589f9` |
| Grainy II | 12 | `0x4a` | `0x16b`=2 | `0x589fa` |
| Soft Focus | 9 | `0x45` | - | `0x45` |
| Pin Hole III | 13 | `0x49` | `0x16c`=3 | `0x58de3` |

The Picture Mode is applied **while the focus moves**: `setting:0x6f` was
already 12 at Grainy I before `ok`. Leaving with `menu` keeps it. There is no
focus/applied mismatch to worry about on this screen.

### 4.2 SCP Picture Mode dial (right ×3 to the PM cell, then `sub_dial:-1`)

| Steps | `setting:0x6f` | SID `0x117` | `0x44c1` dump (13 B) |
|---:|---:|---:|---|
| 8 (Pop Art I) | 8 | `0x46` | `01 01 01 …` |
| 9 (Pop Art II) | 8 | `0x46` | `02 02 01 …` |
| 16 (Pin Hole I) | 13 | `0x46` | `01 01 01 …` |
| 18 (Pin Hole III) | 13 | `0x46` | `03 01 01 03 …` |

`0x117` does **not** follow the dial; the family subtype byte does. A memory
watch on `0x6241eaa7+13` at step 18 stopped at PC `0x6005fc6c` (property write
`0x6005fc0a`) with `d0=0x44c1 d1=3 d2=3` - the variant is written by the normal
settings layer.

### 4.3 Gradation picker in ART (minimal SCP patch, PM dial to Pop Art II)

| Check | Result |
|---|---|
| Editor title | `Gradation Normal` (`ID_ST_MENU_FUNC_DIRECT`) |
| `setting:0x69` before / after one sub-dial step | 1 / **2** |
| SID `0x117`, SID `0x16a` at the picker | `0x46`, **2** |
| At the real `0x8eb9/0` property write | `0x9481` data `0x64`, `0x2891` data `0x46`, `0x44c1[1] = 2` |

The picker edits `0x69` and the variant settings are readable at the same
instant, with no tone job in the session.

## 5. Do variants need distinct Gradation storage today?

Stock: no - every ART family and every variant shares `0x69`/`0x8eb9/0`
(Auto `0x9f`/`0x9961/0`); ART_GRADATION_STORAGE §5. The owner's requirement is
the opposite: every menu entry must own its Gradation. The existing per-filter
designs already key on `(code, variant)` when a variant is available
(`KEYCELL`); the gap is that `KEYCELL` needs a previous tone job. With the
source in §3 the key is available before any tone job, so variants get
distinct slots in all UI paths that reach the picker.

## 6. Proposal: a narrow hook

At the existing Gradation redirect (property `0x6005fa9c`/`0x6005fb4d`, as in
`patch_art_gradation_prop.py`, or the SID wrappers `0x602ca6a5`/`0x602ca6c1`
as in `patch_art_gradation_per_filter.py`), replace "variant from `KEYCELL`"
with:

```text
code = u8[0x9481 data]                     ; existing PM_SRC in the prop patch
if code not in 0x64..0x7c:                 ; not ART
    stock path
idx  = SUBIDX[code - 0x64]                 ; 25-byte table, 0xff = single family
if idx == 0xff:
    variant = 1
else:
    slot = 0xa26a6028                     ; 0x44c1 descriptor
    if u16[slot] != 0x44c1:      variant = 1
    elif u32[slot+4] == 0:       variant = 1
    elif idx >= u16[slot+2]:     variant = 1
    else:
        variant = u8[u32[slot+4] + idx]
        if variant == 0:        variant = 1
k = (code - 0x59) * 32 + (variant & 31)    ; or * 256 if the 9216-slot table is used
```

`SUBIDX` (25 bytes, indexed `code - 0x64`):

```text
code 64 65 66 67 68 69 6a 6b 6c 6d 6e 6f 70 71 72 73 74 75 76 77 78 79 7a 7b 7c
idx  01 ff 04 ff 02 03 09 05 ff 06 ff ff ff ff ff ff ff ff ff 07 08 0a 0b 0c ff
```

The descriptor slot is fixed (`0x44c1 >> 4 = 0x44c`, `× 8 = 0x2260`, `0xa26a3dc8 + 0x2260`);
an assembled stub may keep the `0x44c1` computation for readability.

Properties of this hook:

* memory-only: two descriptor reads and three byte reads, no call, no stack;
* the existing key/data-pointer validation of the PM hook extends to
  `0x44c1` (key match, non-null data, index < count);
* fallbacks: `variant = 1` on any validation failure; optionally use
  `KEYCELL` when its code matches, and `0x44c1[0]` (non-zero) as a last
  resort. `KEYCELL` must not override the settings value - it is the stale one
  after a filter change;
* nothing needs to change at the tone-selector hook: it already receives the
  full `01 VV MM 00` key in `d1`.

## 7. Proven vs inferred, risks

Proven in the lab / statically:

* `0x44c1[index]` is the family subtype, written by both the ART screen walk
  and the SCP PM dial, and readable while the Gradation editor is open.
* `0x9481` is the family code (byte), `0x2891` is the ART screen family key,
  and `0x61b0f438` holds the ART focus value only while the ART screen is the
  active screen (it read `0x53`/`0x54` after the SCP dial).
* The camera computes the ART screen value as `family*1000 + subtype` from
  SID `0x117` and SID `<family>` (`0x60d49d51..0x60d49dd5`).

Inferred / not proven:

* That the image job's `VV` always equals the subtype byte. The static tables
  encode the same 1-based variant in the name list, PM/SCP rows and the
  `family<<16|subtype` tone keys, but the lab cannot run the real tone
  selector at capture (break `0x603df074` never hit on `shot:` or `s1`), so no
  executed job key was compared with the setting.
* MySet / playback / restore paths were not traced. If one restores a PM
  without restoring `0x44c1`, the key would follow the last subtype - which
  is also what the Art Effect cell would show, but not necessarily what the
  image path uses. A camera test with two filters of one family is required.
* New family SIDs or new GUI bytes need the `SUBIDX` table extended.
* `0x44c1[0]` mirror semantics are observed, not documented.

## 8. Address reference

| What | Address |
|---|---:|
| Picture Mode code property | `0x9481` (data `0x62446010` in the measured session) |
| ART family key setting | `0x117` → `0x2891/0` (data `0x6241ea7a`) |
| Family subtype property | `0x44c1` (13 indices; data pointer is a session value, `0x6241eaa7` here - read it from the descriptor, never hardcode it) |
| Property descriptor table | `0xa26a3dc8`, stride 8 |
| ART screen family table | `0x60fb7dcc`, stride `0x24`, 15 entries |
| ART screen focus getter | `0x60d49d51..0x60d49dd5` (stores `+0xc8` at `0x60d49dd5`) |
| Art GUI → family map | `0x611d6a44`, 12 × `{u32 GUI, u32 family}` |
| ART screen object | `0x61b0f370`, selected value at `+0xc8` (`0x61b0f438`) |
| SID → property map | `0x604e4d90` |
| Gradation property get/set | `0x6005fa9c` / `0x6005fb4d` |
| Gradation SID get/set | `0x602ca6a5` / `0x602ca6c1` |
| Tone selector key | `0x603df074` (`d1 = 01 VV MM 00`) |
| Job key writer | `0x603807d0` (source `+9` = variant, `job+0x2c2c`) |
| Snapshot variant field | `+26824`, written at `0x60411e55` by `0x60411db9` |
