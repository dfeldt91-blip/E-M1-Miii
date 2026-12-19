# Gradation as an ART settings-screen option: feasibility

Status: **static analysis of stock E-M1 Mark III 1.6 plus runtime probes in
OM-Emu (E139); no camera was used and nothing was flashed.** This is the
`ART_GRADATION_OPTION` probe: whether Gradation can become a row/option on the
ART filter settings screen (the screen with Art Effect, Frame Effect, blur/shade,
colour filter and monochrome tone), as an alternative to enabling the Gradation
SCP cell.

Firmware: `OLY_E_139_1600_0000_0000.BIN`, sha256
`4f9ea315…a09aac`. Runtime base `0x60021020`; blob B base `0x60c6c000`. The
expanded runtime image used here is `work/main_runtime.bin`, verified identical
to `modcore.runtime_image(block 0)`.

---

## 1. Determination

| Question | Answer | Confidence |
|---|---|---|
| Are the ART settings-screen rows enumerated at run time? | **No.** Each screen is a static descriptor selected from the 19-entry table at `0x61185140`; the descriptor carries a `u16` row count, a `[pair][row]` matrix and two per-row callback arrays. The run time only selects the screen index, the row index and the message pair. | High (code traced) |
| Can a Gradation row be appended? | **Structurally yes, but expensive.** There is zero in-place slack in a descriptor: matrix ends exactly at `+0x14`, `+0x14` at `+0x18`, `+0x18` at the descriptor, the descriptor at the name list. One extra row means relocating ~1.5 KB for descriptor 0, +`pairCount` matrix bytes, +1 entry in each per-row array, a new row handler, a name-list record, a language string and the Gradation picker binding. | High for the mechanics; medium for the ART screen's exact descriptor |
| Can an existing row be repurposed? | **Yes, and it is the cheap variant.** Row 0 of descriptor 0 already has a null per-row callback and its type callback is a stub (`CLR d0; RETF`). Repointing one row's callback and label avoids all relocation and count changes. | Medium |
| Which route is less invasive, ART row or SCP cell? | **SCP cell.** The Gradation setting (`0x69`), its 14 validator records, its SCP icon record, its SCP text record and its 42 option lists already exist and are already extended by `tools/patch_art_gradation.py`. The only missing piece is the ART-mode availability condition. | High |

**Recommendation: take the SCP-cell route first.** It reuses a fully wired
setting and picker; the ART settings-row route should be treated as a
second-phase prototype that starts by repurposing a dead row, not by appending
one.

One premise needs correcting: `0x61185140` is not Art-specific. Runtime probes
show the same 19-entry table drives the SCP row model (descriptor 3), the main
menu model (descriptor 16) and the shooting-screen model (descriptor 0). It is a
shared per-screen row/view model. If the ART settings screen is one of its 19
users, its descriptor index still has to be identified at run time (section 9).

---

## 2. Sources and method

* `docs/ART_FILTER_MENU.md`, `docs/ART_SETTINGS.md`,
  `docs/ART_GRADATION_CONTROL.md`, `docs/MENU_SYSTEM.md`,
  `docs/ART_MENU_RESOURCES.md`, `docs/ART_FILTERS.md`, `docs/ART_FILTER_CHAIN.md`,
  `docs/MONO_SLOTS.md`, `docs/MONO_CREATOR.md`.
* `work/main_runtime.bin` (expanded runtime image) disassembled with
  `tools/disasm.py` and cross-checked with GNU `mn10300-elf-objdump` 2.45
  (`~/toolchains/mn10300-elf/bin`).
* `work/art_atlas.json` / `tools/art_atlas.py` for the six name lists, the SCP
  lists, the validator and the setting→SCP map.
* OM-Emu (`~/om-emu/emu`, E139 port) scripted sessions via `bin/session.mjs`:
  boots, key presses, memory reads, write pokes and memory read traces. No
  firmware was modified for these probes; the one poke was to emulated RAM.
* Memory addressing: `file = runtime - 0x60021020`; blob B offset =
  `runtime - 0x60c6c000`.

---

## 3. The settings-screen row model

### 3.1 The table and its constructor

`0x61185140` holds 19 little-endian `u32` pointers (all into blob B):

```text
 0 0x61238558   1 0x61254400   2 0x6124bbd4   3 0x6124a6d8   4 0x6124ce70
 5 0x61251e7c   6 0x6124f914   7 0x6124dbfc   8 0x61254dbc   9 0x612446d8
10 0x61255e64  11 0x6124ceec  12 0x612354f4  13 0x612450d8  14 0x61237ac8
15 0x61235b64  16 0x612470d4  17 0x61246c58  18 0x6125582c
```

`0x60ddc8bb` (called from `0x60ce58f0`) constructs the singleton model:

```text
60ddc8bb  MOV 2,d0
60ddc8bd  MOV d0,(4,SP)          ; stack argument (read at 24,SP by the callee)
60ddc8bf  MOV 19,d0             ; screen count
60ddc8c1  MOV 0x61185140,a1     ; descriptor table
60ddc8c7  MOV 1,d1
60ddc8c9  CALL 0x60cf9b25
```

`0x60cf9b25` clears 32 bytes of the object and fills it:

| Object field | Value | Meaning |
|---:|---|---|
| `+0` | `1` | current screen index, **1-based** |
| `+1` | `2` | current row index, 1-based |
| `+2` | `19` | screen count |
| `+4` | `0x61185140` | descriptor table |
| `+8` | `0xffff` | selected value (u16) |
| `+0x10` | `0x60cf9b9c` | row/message handler |
| `+0x14` | `0x60cf9cba` | get `{screen,row}` = `(obj[0]<<8)|obj[1]` |
| `+0x18` | `0x60cf9cd0` | get selected value `obj[8]` |

The object lives at `0x6233adb0` in RAM in the E139 emulator (singleton pointer
`0x61e9d4fc`; a second alias at `0x61e8bec8`).

### 3.2 Descriptor layout (PROVEN by address arithmetic for descriptors 0 and 16)

```c
struct screen_desc {              // 0x20 bytes, followed by optional resources
    u16 rows;                     // +0x00  number of rows on the screen
    u16 pair_count;               // +0x02  == +0x06
    u16 type_cb_count;            // +0x04  entries in +0x0c
    u16 pair_count_2;             // +0x06  used as the pair-table bound
    u32 matrix;                   // +0x08  pair_count*rows entries (u8, or u16 if +0x1c)
    u32 type_cbs;                 // +0x0c  type_cb_count callbacks
    u32 pairs;                    // +0x10  pair_count * {u32 key, u32 index}
    u32 row_cbs;                  // +0x14  rows callbacks
    u32 row_cbs2;                 // +0x18  rows callbacks
    u16 wide_matrix;              // +0x1c  !=0: matrix entries are u16
    u16 pad;
    /* +0x20: optional adjacent resource (name list for descriptors 0 and 16) */
};
```

Measured for the two descriptors that sit immediately before the 52-record Art
name lists:

| Field | Descriptor 0 `0x61238558` | Descriptor 16 `0x612470d4` |
|---|---:|---:|
| `rows` | 14 | 3 |
| `pair_count` | 100 | 96 |
| `type_cb_count` | 75 | 9 |
| `matrix` | `0x61237f70` (100×14 u8) | `0x61246f9c` (96×3 u8) |
| `type_cbs` | `0x61237e44` | `0x61246f78` |
| `pairs` | `0x61237b24` | `0x61246c78` |
| `row_cbs` | `0x612384e8` | `0x612470bc` |
| `row_cbs2` | `0x61238520` | `0x612470c8` |
| `wide_matrix` | 0 | 0 |
| adjacent name list | `0x61238578` | `0x612470f4` |

Checks that prove the layout:

* `pairs + 8*pair_count == type_cbs` (`0x61237b24 + 800 = 0x61237e44`;
  `0x61246c78 + 768 = 0x61246f78`).
* `type_cbs + 4*type_cb_count == matrix`
  (`0x61237e44 + 300 = 0x61237f70`; `0x61246f78 + 36 = 0x61246f9c`).
* `matrix + pair_count*rows == row_cbs`
  (`0x61237f70 + 1400 = 0x612384e8`; `0x61246f9c + 288 = 0x612470bc`).
* `row_cbs + 4*rows == row_cbs2`, and `row_cbs2 + 4*rows == descriptor`
  (`0x61238520 + 56 = 0x61238558`; `0x612470c8 + 12 = 0x612470d4`).

So **there is no in-place slack anywhere in a descriptor block**. Any growth
must relocate.

### 3.3 How a row is picked at run time

`0x60cf9b9c` is the row/message handler (called with `a0=object`,
`d0=message value`, `d1`, `a1`):

1. `0x60cf9d16` resolves `desc = (*(obj+4))[obj[0]-1]`:
   `a1 = obj[4]; a1 += obj[0]<<2; a0 = *(a1-4)`.
2. It checks `obj[1] <= *(u8*)desc` (row index against `rows`); else return 2.
3. `0x60cf9cdf` looks the message value up in `pairs` (`desc+0x10`,
   `desc+6` entries) and returns the record's `index` (or `0xffff`).
4. If `index >= desc+6` it returns 3 (bounds check).
5. Matrix index = `index * rows + (obj[1]-1)`. It reads
   `matrix[i]` (u8, or u16 when `desc+0x1c != 0`), stores it at `obj+8`, and
   takes `type_cbs[value]` from `desc+0xc`.
6. If that callback is null it returns 4; otherwise it calls
   `cb(object, message, a1, d1)`.
7. If the callback reports "handled", `row_cbs[obj[1]-1]` is called, then
   (for one particular return code) `row_cbs2[obj[1]-1]`. Their non-zero
   returns update `obj+0` (screen) and `obj+1` (row).

The rows are therefore **fixed data per descriptor**. Nothing at run time
enumerates the 20 setting records or filters them by picture mode; a screen's
row set is whatever its descriptor says.

### 3.4 Runtime observations (OM-Emu E139)

* Opening the SCP sets the object to `04 03 13 00` = screen 4 (descriptor
  index 3, id `0x6f`), row 3.
* Entering the selected SCP cell keeps screen index 3 and sets row 7
  (`SS_MENU_LV/ID_ST_MENU_FUNC_DIRECT`).
* Opening the main menu sets it to `11 02 13 00` = descriptor index 16.
* Returning to shooting sets it to `01 08 13 00` = descriptor index 0.
* With read traces armed, the 19-entry table itself was read 53 times in one
  SCP open/enter/exit cycle, while the six Art name lists
  (`0x60fb73c8`, `0x60fb84a4`, `0x60fb8eec`, `0x611d799c`, `0x61238578`,
  `0x612470f4`) were **not read at all** - neither during the SCP nor at
  boot/idle. The name-list consumer is therefore still unidentified; it is
  presumably the ART settings screen itself (section 9).

---

## 4. The 20 setting rows

Records 32..51 of each Art name list are type-4 GUI records
`{value, type=4, sid, cond}`. They are identical in lists 0, 2, 3, 4, 5; list 1
(`0x60fb84a4`) carries the same SIDs as 10- and 5-entry 8-byte sublists at
`0x60fb8630`/`0x60fb86b0`. They are **option labels for three value pickers**,
not 20 independent settings, and they are not in the 37-record setting→SCP map
(that map holds ON/OFF settings such as `0x414` Pop Art I/II).

| # | value | SID | English | Picker / bound setting | Property | Chain-level consumer |
|---:|---:|---:|---|---|---:|---|
| 0 | 0 | `0xafb` | Art Effect Off | Art Effect, `0x362` | `0xf5d1/0` | no flag bit |
| 1 | 1 | `0x2fc` | Soft Focus Effect | Art Effect, `0x362` | `0xf5d1/0` | flag `0x80` |
| 2 | 2 | `0x2fd` | Pin Hole Effect | Art Effect, `0x362` | `0xf5d1/0` | flag `0x400`; tested `0x60383a42`, `0x60388c37` |
| 3 | 4 | `0x2fe` | White Edge Effect | Art Effect, `0x362` | `0xf5d1/0` | flag `0x2000`; tested `0x60383a54`, `0x60388c55` |
| 4 | 3 | `0x2ff` | Frame Effect | Art Effect, `0x362` | `0xf5d1/0` | flag `0x8000`; tested `0x60383a4b`, `0x6038536c`, `0x60388c46`, frame installer `0x6038b77b` |
| 5 | 5 | `0x300` | Star Light Effect | Art Effect, `0x362` | `0xf5d1/0` | flag `0x40` (bit test not yet located) |
| 6 | 6 | `0x4fc` | Blur Effect: Top and Bottom | Art Effect, `0x362` | `0xf5d1/0` | flag `0x100`; tested together with 7 as `0x300` at `0x60383aab`, `0x60383ad6`, `0x603850ab` |
| 7 | 7 | `0x4fb` | Blur Effect: Left and Right | Art Effect, `0x362` | `0xf5d1/0` | flag `0x200`; same `0x300` tests |
| 8 | 8 | `0x48e` | Shade Effect: Top and Bottom | Art Effect, `0x362` | `0xf5d1/0` | flag `0x800`; tested together with 9 as `0x1800` at `0x60388c93` |
| 9 | 9 | `0x48d` | Shade Effect: Left and Right | Art Effect, `0x362` | `0xf5d1/0` | flag `0x1000`; same `0x1800` test |
| 10 | 0 | `0xafc` | Color Filter: None | Colour Filter, `0x80` (+`0x82`) | `0x95f1/0` (+`0x9651/0`) | Monotone colour-filter path |
| 11 | 1 | `0xafd` | Color Filter: Yellow | `0x80`/`0x82` | `0x95f1/0` | " |
| 12 | 2 | `0xafe` | Color Filter: Orange | `0x80`/`0x82` | `0x95f1/0` | " |
| 13 | 3 | `0xaff` | Color Filter: Red | `0x80`/`0x82` | `0x95f1/0` | " |
| 14 | 4 | `0xb00` | Color Filter: Green | `0x80`/`0x82` | `0x95f1/0` | " |
| 15 | 0 | `0xb01` | Normal Monochrome | Monochrome colour, `0x81` (+`0x83`) | `0x9601/0` (+`0x9661/0`) | Monotone toning path |
| 16 | 1 | `0xb02` | Sepia Monochrome | `0x81`/`0x83` | `0x9601/0` | " |
| 17 | 2 | `0xb03` | Blue Monochrome | `0x81`/`0x83` | `0x9601/0` | " |
| 18 | 3 | `0xb04` | Purple Monochrome | `0x81`/`0x83` | `0x9601/0` | " |
| 19 | 4 | `0xb05` | Green Monochrome | `0x81`/`0x83` | `0x9601/0` | " |

The SCP-side bindings (`0x80`/`0x82` = "Color Filter", `0x81`/`0x83` =
"Monochrome Color") are the ones recorded in `docs/MONO_CREATOR.md`.

### 4.1 Art Effect value → job flags (PROVEN)

The still-snapshot builders copy property `0xf5d1` to `job+0x68c9`
(`0x6147e228`, `0x602c31fa`, `0x6147cf82`). The key-builder helper at
`0x6041dbd1` then range-checks the value 0..9 and switches through the 10-entry
jump table at `0x60549748`, OR-ing bits into the key-builder source flags word:

| value | option | flag change |
|---:|---|---|
| 0 | Off | none |
| 1 | Soft Focus | `OR 0x80` |
| 2 | Pin Hole | `OR 0x400` |
| 3 | Frame | `OR 0x8000` |
| 4 | White Edge | `OR 0x2000` |
| 5 | Star Light | `OR 0x40` |
| 6 | Blur T/B | `AND ~0x300; OR 0x100` |
| 7 | Blur L/R | `AND ~0x300; OR 0x200` |
| 8 | Shade T/B | `AND ~0x1800; OR 0x800` |
| 9 | Shade L/R | `AND ~0x1800; OR 0x1000` |

After the switch the builder also clears `0x4000` and `0x10000`. The flags word
is later copied into the job; the Art chain builder and its helpers test the
bits with `BTST` (section 4 table). This is the concrete per-option consumer:
each option is a bit in one flags word, and the bits select effect modules.

### 4.2 Validators (PROVEN, static)

| Setting | Validator record | Value list | Values |
|---:|---:|---|---|
| `0x362` Art Effect | `0x604dea24` | `0x604d9bcf` | `0,1,2,4,3,5,6,7,8,9` (10, type `0x101`) |
| `0x292`, `0x36d`, `0x36e` | `0x604dddb8`, `0x604dddcc`, `0x604ddde0` | `0x604d9946` | same 10 |
| `0x590`, `0x591` | `0x604e057c`, `0x604e0590` | `0x604da2d6` | same 10 |
| `0x59e` | `0x604dd250` | `0x604d9615` | same 10 |
| `0x80` Colour Filter | `0x604dc058` | `0x604d9124` | `0..4` |
| `0x81` Monochrome | `0x604dc0e4` | `0x604d9129` | `0..4` |
| `0x69` Gradation | `0x604da80c` (+13 more) | `0x604bcdf4` | `0,0,1,-1` (64-byte entries) |

### 4.3 Is any row dead?

No option is dead at the validator level: all ten Art Effect values and all
five colour-filter and five monochrome values are accepted, and every Art
Effect value maps to a flag bit that the chain code tests (except `0x40` and
`0x80`, whose bit tests were not located in this pass). Report-level evidence
that some effects are problematic rather than dead: Star Light and the two
Shade effects were removed from validators by the Monochrome II mod because
they caused camera problems (`docs/MONO_SLOTS.md`).

Best repurpose candidates, in order:

1. **Row 0 of descriptor 0.** Its per-row callback (`row_cbs[0]`) is already
   null and its type callback (`type_cbs[1]`) is a stub returning 0. Nothing is
   lost by repointing it.
2. **A colour-filter or monochrome option row on a screen for a filter that
   does not use it** (the pickers are filter-dependent, so these rows are
   inert for non-mono filters). This needs the row-to-label mapping proven
   first.
3. Star Light (5) or Shade (8/9), only if the intent is to remove those
   effects; this changes behaviour for every filter that offers them.

---

## 5. Adding a Gradation row: change set

### 5.1 What must change (append variant)

1. **Name-list record.** Append `{unique value, 4, gradation SID, list base}`
   to the Art name list(s) used by the screen. There is no slack: record 52 is
   followed by a descriptor. The list must be relocated into blob-B free tail
   (e.g. `0x612dcd17`) and all 52 existing `cond` fields rebased; lists 4/5
   have 438 further `cond` references each, so a full rebase is mandatory
   (`docs/ART_MENU_RESOURCES.md`). Doing this for all six lists costs
   `6 × (52 × 12 + …)` bytes and six rebases.
2. **Language string.** The Gradation title already exists (English SID
   `0x248` "Gradation"), as do the stock value strings `0x267` High Key,
   `0x268` Normal, `0x269` Low Key and `0x8c`/`0x8d`/`0x8e` Gradation
   High/Normal/Low. Extended-curve labels come from the existing
   `patch_art_gradation` string scheme (art names or designed names). A new
   row label can reuse `0x248`; no new string is strictly required.
3. **Setting binding.** The row handler must resolve setting `0x69`
   (property `0x8eb9/0`), read its value, and open/accept the existing
   Gradation picker. Nothing in the row model does this today: a new callback
   (or a repointed one) is required.
4. **Picker/menu resource.** Reuse the existing Gradation UI: 14 validator
   records at `0x604da80c+20i`, option lists already extended by
   `patch_art_gradation` (42 item references), SCP icon record
   `0x611ef014`, SCP panel text `0x611ef038 -> 0x611eb26c`. No new picker
   needs to be invented.
5. **Settings-screen count.** `desc+0` (`rows`) += 1; matrix grows by
   `pair_count` bytes; `row_cbs` and `row_cbs2` grow by one pointer each; the
   descriptor's own pointers and all relocated arrays must be updated. For
   descriptor 0 that is `+100` matrix bytes and a ~1.5 KB relocation (matrix,
   both row arrays and descriptor: 1576 bytes); for descriptor 16 `+96` bytes
   and a ~0.4 KB relocation (376 bytes).

### 5.2 What must change (repurpose variant)

1. Pick a dead row (section 4.3) in the descriptor the ART settings screen
   actually uses.
2. Change `row_cbs[k]` (and/or `type_cbs[t]`) to a Gradation handler.
3. Change the label: either the name-list record's `sid` at the matching
   index (no relocation; it is a 2-byte field) or the English string.
4. No count, matrix or array changes. No `cond` rebase.

Budget: a 12-byte record field edit plus a 4-byte pointer edit, plus the new
handler code in a free code area. This is one to two orders of magnitude
smaller than the append variant.

### 5.3 What is still unknown

Which descriptor the ART settings screen uses, and how its rows map to the 20
option labels. The ART screen is not reachable in the stock emulator session
because the picture mode is an enumerated store setting that the scripted
`SET:` token refuses (type-6 descriptor with a key function; `SET:111` and
`SET:105` both fail), and no ART position exists on the E139 mode dial
(setting `0x6f` stayed 1 across all ten dial positions).

---

## 6. The SCP-cell alternative

Facts:

* Gradation is already an SCP cell: row 21 of the 42-row live cell source
  `0x611d5c30` is setting `0x69`. The cell list is copied into the SCP object
  at `+88` by `0x60e077d1`.
* Cells are filtered at run time by a flags array (SCP object `+100`), not by
  rebuilding the list; navigation skips flagged cells. The cell set depends on
  the picture mode (Monochrome shows `0x83`/`0x132`; Natural shows `0x7`/`0x8`).
* The owner confirms Gradation is not available while an ART filter is active
  (`docs/ART_GRADATION_CONTROL.md`).
* All Gradation UI resources exist and are already extended by
  `tools/patch_art_gradation.py`; the curve hook at `0x603df14e` is already
  built and camera-tested in picture modes.

So the SCP route needs only the ART-mode availability condition (a flag
computation in the SCP cell setup) plus the existing curve patch. That is one
condition patch instead of a row-model rebuild.

---

## 7. Comparison

| | ART settings row | SCP cell |
|---|---|---|
| Existing UI | none for Gradation | complete (cell, validator, picker, icon, text) |
| Existing image path | complete (`0x603df05c` reads `job+1797`) | same |
| Required edits | relocate descriptor block(s) and name list, rebase 52+ cond refs, new callbacks, new label binding, count updates | enable one cell flag for ART modes |
| Code risk | new handler has to open the right picker and keep the row model's register contract | low; reuses the stock Gradation cell |
| Blob-space cost | ~1.5 KB per descriptor + ~0.6 KB per name list + 6 rebases | none (in-place condition edit) |
| Reversibility | hard (many coupled pointers) | easy (one site) |
| Proof needed | ART screen descriptor identity, row semantics, name-list consumer | where ART-mode cell filtering happens |

---

## 8. Risks

1. **Wrong row model.** `0x61185140` is shared by many screens; editing the
   wrong descriptor changes SCP or main-menu rows, not the ART screen.
2. **Stale `cond` anchors.** A relocated name list with unrepaired `cond`
   fields resolves strings through the old base; the decoder follows `cond`
   (`docs/ART_FILTER_MENU.md`).
3. **Overlapping resources.** Descriptor blocks are packed with their arrays
   and adjacent name lists; an off-by-one relocation overwrites live data.
4. **Callback contract.** Row callbacks receive `(object, message, a1, d1)`
   and must return 0/1; a new Gradation handler must preserve the return
   protocol or the model will update screen/row state incorrectly.
5. **Store side effects.** Writing `0x69` from a new row must go through the
   same store path as the SCP picker; a raw write may be overwritten or not
   persisted.
6. **Art-mode reachability.** Without an ART filter active the ART settings
   screen cannot be opened, so the change cannot be validated in a stock
   emulator session until a way to set ART is found.
6. **Compression/checksum.** Any blob-B change must be repacked and both block
   checksums rebuilt.

---

## 9. What to verify in OM-Emu

Short-term (possible today with `bin/session.mjs --model E139`):

1. Confirm the name lists are still unread at boot and in the SCP: arm
   `trace:mem:0x61238578:0x270:r` (and the other five bases), run a session,
   check `hit_counts` is empty. **Done in this pass: no hits.**
2. Confirm the 0x61185140 table is the live selector: arm
   `trace:mem:0x61185140:0x4c:r` and open SCP/menu/shooting.
   **Done: 53 reads, descriptor indices 3/16/0.**
3. Reproduce the model state: after opening the SCP, read `0x6233adb0:4`
   (`04 03 13 00`); after entering a cell (`04 07 13 00`).

Once ART mode can be selected (needs either a patch that sets picture mode or
an SCP navigation route to the picture-mode picker):

4. Open the ART settings screen and read `0x6233adb0:4` to get the descriptor
   index; then dump that descriptor and check `rows`/`pair_count` against the
   20-row name list.
5. Arm `trace:mem` on the name list to prove the ART screen is its consumer.
6. Break at `0x60cf9b9c` and record `d0`/`obj[1]` while moving through the rows
   to map row index → option label.
7. For the SCP route, open the SCP in ART mode and read SCP object `+88`/`+94`
   and the flags at `+100` to find where `0x69` is disabled.

Note: the E139 port refuses the scripted `SET:` of the picture mode
(`SET:111=10`: "not a scalar id with an allowed list"), and the mode dial does
not change `0x6f` (all ten positions kept value 1), so an ART-mode session
needs a small enabling patch or a UI route before steps 4-7 can run.

---

## 10. Proven vs inferred

Proven in this pass:

* The 19-entry table, constructor `0x60cf9b25`, model object layout, and the
  three model methods.
* The descriptor layout and its zero in-place slack for descriptors 0 and 16
  (address arithmetic).
* The run-time row-picking algorithm in `0x60cf9b9c` (pair lookup → matrix
  index → type callback → per-row callbacks).
* The table is shared by SCP/menu/shooting screens (emulator), and the six Art
  name lists are not read by those screens.
* The 20 option records are identical across lists 0/2/3/4/5, are not in the
  37-record setting→SCP map, and bind to `0x362`/`0x80`/`0x81` (plus `0x82`/
  `0x83`) through the property map.
* The Art Effect value → flag-bit switch (`0x6041dbd1`, jump table
  `0x60549748`) and several bit tests in the chain code.
* The validator value lists for `0x362`, `0x292`, `0x36d`, `0x36e`, `0x590`,
  `0x591`, `0x59e`, `0x80`, `0x81`, `0x69`.
* Gradation's property `0x8eb9/0`, title SID `0x248`, and its SCP/validator
  resources.

Inferred / still open:

* That the ART settings screen is one of the 19 descriptors at `0x61185140`
  (plausible, not proven; the table is shared and the ART screen was not
  reached).
* The row index → option label mapping on that screen.
* Which row is truly dead (only row 0 of descriptor 0 is structurally a stub).
* The exact ART-mode cell-filtering condition for the SCP route.
* Whether the `0x40`/`0x80` Art Effect bits have chain tests elsewhere.
* Whether the name lists are consumed by the ART settings screen at all.

Overall confidence: **high** that the SCP-cell route is the less invasive one;
**medium** that the ART settings screen is descriptor 0 or 16 of the shared
table; **medium** that repurposing a stub row is viable; **low** on the exact
dead-row choice until the ART screen is reached in the emulator.
