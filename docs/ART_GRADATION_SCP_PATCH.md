# Gradation in the SCP while an ART filter is active - base patch and base template

Status: **patch built and verified statically and in OM-Emu; no camera test.**
In ART mode the SCP tone cell resolves to `0x69` (Gradation), pressing OK on it
opens the Gradation editor, and the dial writes setting `0x69` (property
`0x8eb9/0`). Background and design: [ART_GRADATION_SCP.md](ART_GRADATION_SCP.md),
[ART_GRADATION_CONTROL.md](ART_GRADATION_CONTROL.md),
[ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md).

The v2 direction (owner): one **base** ART filter carries the working Gradation
cell and the other filters are populated from it. Section 8 validates that:
Pop Art is the base, a filter is enrolled in the base family by one art-map
entry (`--clone-gui`), and the OM-Emu runs show the enrolled filter opens the
Gradation picker and writes `0x69` while the base keeps working.

Tool: `tools/patch_art_gradation_scp.py`. Firmware: official 1.6
`OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`). Nothing was flashed.

## 1. What the patch does

Two edits by default (three with `--clone-gui`), all in blob B.

### 1a. Slot 22 of the SCP cell array

The per-picture-mode SCP fill routine `0x60e07844` writes the 42 SCP cell ids.
For slot 22 (`0x132` Effect Level) it looks up the current picture-mode value in
the 4-entry table `0x611d6800` and falls back to `0xc80`:

```text
60e07bd9  ...              ; loop over 0x611d6800 (4 entries)
60e07bf8  5c 0c            MOV (12,SP),a0        ; a0 = SCP object + 0x58 (id array)
60e07bfa  2e 80 0c         MOV 0xc80,d2          ; default for slot 23 (written later)
60e07bfd  f8 7c 2c         MOVHU d3,(44,a0)      ; slot 22 = d3
60e07c00  5b 18            MOV (24,SP),d3        ; key for the next block
```

`d3` is the table value (`0x12a`, `0x80`, `0x372`, `0x1cc`) or the `0xc80`
default. In ART mode the table usually has no entry (Pop Art, Pale & Light,
Daydream, ...), so slot 22 is a placeholder.

The patch replaces the three stock instructions with a jump to a stub:

```text
60e07bf8  dc 08 84 4d 00   JMP 0x612e0000
60e07bfd  cb cb cb         NOP NOP NOP
```

The stub keeps the Art Effect cell at slot 21, redoes the three stock
instructions, and only for ART picture modes whose slot-22 table had **no**
entry changes the written id to `0x69` (`MODE_TONE`, Gradation):

```text
612e0000  5c 0c                  MOV (12,SP),a0
612e0002  2e 80 0c               MOV 0xc80,d2            ; slot-23 default, as stock
612e0005  59 18                  MOV (24,SP),d1          ; picture-mode value
612e0007  00                     CLR d0
612e0008  fc dd 44 6a 1d 61      MOV 0x611d6a44,a1       ; Art GUI -> family map, 12 entries
612e000e  f0 09                  MOV (a1),a2
612e0010  f1 99                  CMP a2,d1
612e0012  c8 0b                  BEQ 0x612e001d
612e0014  21 08                  ADD 8,a1
612e0016  40                     INC d0
612e0017  a0 0c                  CMP 12,d0
612e0019  c0 f5                  BLT 0x612e000e
612e001b  ca 0a                  BRA 0x612e0025
612e001d  fa cb 80 0c            CMP 0xc80,d3            ; a real slot-22 parameter wins
612e0021  c9 04                  BNE 0x612e0025
612e0023  8f 69                  MOV 105,d3              ; ART without parameter: 0x69
612e0025  f8 7c 2c               MOVHU d3,(44,a0)
612e0028  dc d8 7b b2 ff         JMP 0x60e07c00
```

Stub bytes (`0x2d`):

```text
5c 0c 2e 80 0c 59 18 00 fc dd 44 6a 1d 61 f0 09 f1 99 c8 0b 21 08 40 a0
0c c0 f5 ca 0a fa cb 80 0c c9 04 8f 69 f8 7c 2c dc d8 7b b2 ff
```

### 1b. The direct-function record for cell `0x69`

Pressing OK on an SCP cell opens the editor chosen by a lookup on the cell id
(section 5). `0x69` had no record, so its screen was inert. The 227-entry list
`0x61240310` is copied to `0x612e0100` with one record appended and the table
entry is repointed:

```text
61243f20  kind 0x12  list 0x61240310  count 227
   ->     kind 0x12  list 0x612e0100  count 228

new record  {0x69, 0x1b, 0x69, 0x42, 0x17, 0}   (display id, editor kind, setting id, ...)
```

The stock 227 records are unchanged (in the copy), the old list stays in place,
and the new record is only reached when a cell id is `0x69` - which stock never
produces. With it, OK on the patched ART cell opens the same Gradation editor
the standard picture modes use, and the dial writes setting `0x69`, i.e.
property `0x8eb9/0`.

### 1c. Base-template enrollment (`--clone-gui`, optional)

By default only the ART GUI values already in the 12-entry map `0x611d6a44`
get the Gradation cell, because the stub scans that map to recognise ART. The
optional `--clone-gui GUI` (repeatable) enrolls another ART GUI value in the
base family `0x16a` (Pop Art) so that filter inherits the base's tone cells:

* the map is copied to `0x612e1680` with one extra `{GUI, 0x16a}` entry,
* `0x60e07c7c  ADD 0x611d6a44,a3` is repointed to the new map,
* `0x60e07ca8  CMP 12,d2` (the fill's map bound) becomes `CMP 13,d2`,
* the stub scans the extended map with the same bound.

The filter keeps its own name, icon, job key and image parameters; it gains the
base's slot-21 Art Effect and the slot-22 Gradation cell. Without the option
the output is byte-identical to the plain base patch (checked: same sha256).

## 2. Addresses

| What | Address | Blob B offset |
|---|---|---|
| Patch site (slot-22 write) | `0x60e07bf8` | `0x19bbf8` |
| Stub | `0x612e0000` | `0x674000` |
| Art GUI -> family map (12 x 8 B) | `0x611d6a44` | `0x56aa44` |
| Return after the stock three instructions | `0x60e07c00` | `0x19bc00` |
| Slot-22 table | `0x611d6800` | `0x56a800` |
| Direct-function table entry (kind `0x12`) | `0x61243f20` | `0x5d6f20` |
| Direct-function list, stock | `0x61240310` | `0x5d3310` |
| Direct-function list, patched | `0x612e0100` | `0x674100` |
| Art map reference in the fill (`ADD`) | `0x60e07c7c` | `0x19bc7c` |
| Art map bound in the fill (`CMP 12,d2`) | `0x60e07ca8` | `0x19bca8` |
| Art map, extended (`--clone-gui`) | `0x612e1680` | `0x674680` |

Runtime base `0x60021020`; blob B `0x60c6c000..0x612f1000`, header at main offset
`0xc4afe0`. The stub and the new list sit in the all-`0xff` blob-B tail
(`0x612d47b8..0x612f1000`; the tool checks its slots are free). All edits are
inside blob B.

## 3. Why the ART gate is the family-map scan

Section 4b of the design proposed `mov (26,sp),d0; cmp 0,d0` to isolate ART by the
high half of the key. That does not work at this site: `(24,SP)` still holds the
raw picture-mode value here (e.g. `8` for Pop Art); the
`family<<16 | subtype` conversion is done later, at `0x60e07c9a`, for the
slot-21 table. The 12-entry map `0x611d6a44` is exactly the set of ART GUI
values the stock code itself recognises (Pop Art `8`, Pale & Light `0xa`, ...,
Bleach Bypass `0x3c`), so the stub scans it: a match means the picture mode is
an ART filter. Values outside the map (Natural `1`, i-Finish `7`, Art BKT `0xb`,
...) keep stock behaviour.

## 4. Why the slot-22 value is only replaced when it is `0xc80`

For ART GUI values `0xc` and `0x11` the slot-22 table has real art parameters
(`0x1cc`, `0x372`). The stub keeps them (`CMP 0xc80,d3` / `BNE`) and only puts
Gradation into slots that were empty. This follows the design's "gate only where
the table has no entry". `0xc80` is exactly the no-entry default, and no table
entry has that value.

`d2` must still be set to `0xc80`: it is not the slot-22 default but the
slot-23 default, written at `0x60e07c69`. The stub does the same `MOV 0xc80,d2`
as stock (verified in the lab: `d2 = 0xc80` at `0x60e07c00` in ART mode).

## 5. How the OK handler picks the editor

This is the step the first build left open, now traced.

```text
OK on the SCP -> 0x60e7bef5 (handler)
  0x60e7bf1d  CALL 0x60e7093d          ; display id of the selected cell
  0x60e7bf24  MOVHU d0,(0x61ea0508)    ; id stored for the dispatch

0x60e7093d: a0 = *(0x61ea04d0) (= 0x61b0d0c0)
            *(0x61b0d0c0) = 0x61b0f150 (the SCP object)
            a1 = the SCP object's method 0x60e06267, CALLS (a1)

0x60e06267: d0 = *(object + 0x32)      ; cursor row
            d0 = *(object + 0x58 + 2*d0) ; the cell id at that row
            RET
```

So the display id is simply the cell id under the cursor - the same u16 the
slot-22 patch writes. Measured at the stop before the store (`d0` in the stop
record): Natural on the Gradation row `0x138`; ART on the patched row `0x69`.
(The first build's `0xc80` reading at `0x60e7bf24` was the stale value at
`0x61ea0508` - the breakpoint is before `0x60e7bf24` executes, so the store had
not happened yet.)

After the handler, the direct-function screen is built at `0x60e7ea81`:

```text
60e7ea81  MOV 18,d0
60e7ea83  MOVHU (0x61ea0508),d1
60e7ea89  CALL 0x60e7062d
```

`0x60e7062d` searches table `0x61243ed8` for kind `18` (entry 6:
`{0x12, 0x61240310, 227}`), then searches that 227-entry list of 24-byte records
`{display id, 0x1b, setting id, 0x42, 0x17, 0}` for the display id. A found
record builds the editor for its setting id; a miss leaves the screen inert.

Measured consequences:

* id `0x138` (Natural Gradation row) is record 123 - the editor opens and the
  dial changes `0x138` (and, in Natural, `0x69` as well).
* id `0x69` had no record: the screen opened but the dial changed no setting and
  `0x8eb9/0` stayed `0`.
* Poking record 123 to `{0x69, 0x1b, 0x69, ...}` made the same screen write
  `0x69` from the ART cell, which is the basis of edit 1b.

## 6. Building

```sh
cd /Users/daniel/E-M1-Miii
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_scp.py \
  ~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN /tmp/art_gradation_scp.BIN
```

`--version 0x1715` also sets the main block's header/trailer version (BCD) so the
card updater does not skip the file as "same version as installed".

Base-template enrollment is added with `--clone-gui`:

```sh
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_scp.py \
  ~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN /tmp/art_gradation_scp_lt.BIN --clone-gui 0xb
```

The tool refuses (exit 1, `refusing to patch: ...`) when:

* the input is not the official 1.6 file (size and full sha256),
* a block checksum is bad,
* blob B does not recompress byte-identically from its decoded contents,
* the 8 stock bytes at `0x60e07bf8`, the stock art map `0x611d6a44`, the
  direct-function table entry/list or the free stub/list slots differ,
* the repacked blob does not fit or does not decode back to the edit.

It prints the site, stub address and length, the list move, and the old/new
compressed blob size.

## 7. Verification

### Static (in the tool and by hand)

* Output `olyfw info`: every block checksum OK; only block 0 changed.
* Runtime-image diff against stock: exactly four regions changed, all in blob B -
  `0x60e07bf8` (8 B), `0x61243f24` (5 B, list pointer + count), `0x612e0000`
  (44 B stub), `0x612e0100` (5472 B new list).
* Full disassembly sweep of the stock runtime image: the only branch targets
  into the replaced site range are five branches to `0x60e07bf8` itself (the
  jmp start), none into the following bytes; nothing references the stub area.
* The stock list `0x61240310` is referenced by one u32 pointer (the table entry)
  and is left in place, so relocating the table pointer cannot break another
  reader.
* `tools/art_atlas.py` JSON output is identical for stock and patched firmware
  (apart from its `firmware` field).

### OM-Emu (E139, `--nvram off`)

`--main` of the whole `.BIN` applies the recompressed container as thousands of
byte runs; the supported route for blob-B edits is a one-mod `mods.json` pack
carrying the same edits as runtime-address block-0 edits
([ART_LAB_BLOB_PATCHES.md](ART_LAB_BLOB_PATCHES.md)). The pack used below was
generated in `/tmp` from the tool's output (`modcore.diff` of the runtime
images, `modcore.stock_digest` as `stock_sha256`), with no generator. The
summary showed `4 patches` / `patch_audit.hooks: []`, no errors.

Reaching ART: open the SCP, move the cursor to the Picture Mode cell and turn
the sub dial (the procedure of `ART_GRADATION_SCP.md` section 7):

```sh
cd ~/om-emu
node emu/bin/session.mjs --model E139 --patch /tmp/agrad/scp_pack2.json#art_gradation_scp \
  'wait:3000 break:0x60e0751d ok right resume right resume right resume break:off \
   sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 \
   down down ok setting:0x69 setting:0x138 call:0x6005fa9c:d0=0x8eb9,a0=0 \
   sub_dial:-1 setting:0x69 setting:0x138 call:0x6005fa9c:d0=0x8eb9,a0=0'
```

`down down` from the Picture-Mode row walks the tone group (`0x60e0751d`
neighbours: 17 -> 20 -> 22) to the patched cell.

| Check | Result |
|---|---|
| Stub is reached on the first SCP build (Natural, PM 1) | break at `0x612e0000`, `a1 = 1`, `d3 = 0xc80` |
| Natural slot 22 after the fill | `0xc80` (stock) |
| Pop Art (PM 8): stub entry | `a1 = 8`, `d3 = 0xc80` |
| Pop Art after the fill, slots 21/22 | `0x0363` (Art Effect, kept) / `0x0069` (Gradation) |
| PM `0xc` (ART with a real slot-22 parameter) | `d3 = 0x1cc`, slot 22 `0x1cc` (kept) |
| PM `0xb` (not in the art map) | slot 22 `0xc80` (stock) |
| `d2` at `0x60e07c00` in ART mode | `0xc80` (slot-23 default preserved) |
| Display id (d0 at `0x60e7bf24`) Natural, tone row | `0x138` |
| Display id ART, patched row | `0x69` |
| ART patched row, OK, one sub-dial step | `setting:0x69` 1 -> 2, `0x8eb9/0` 0 -> 1, `setting:0x138` stays 1 |
| Natural tone row, OK, one sub-dial step (regression) | `setting:0x138` 1 -> 2 |
| Picture Mode row, OK, one sub-dial step (regression) | `setting:0x6f` 1 -> 2 |

The ART screen is the ordinary Gradation editor: `Gradation Normal` with the
AUTO / NORM / HIGH / LOW row (screenshot captured during the runs).

## 8. Base-template validation (v2 direction)

The v2 plan is one base ART filter with the working Gradation cell, the other
filters populated from it. This section answers: which base, what a clone must
inherit, and what the lab proved.

**The base choice is about the SCP/resource layout, not the image look.** Pop
Art is chosen because its tone-slot tables leave slot 22 free and its family is
fully wired, not because of how Pop Art renders. The image-side parameters are
selected per job key `0x01VV00MM` by separate switch code (tone curve, colour
A/B, matrix, coefficient record, register record), so a clone can neutralize
them and the photographer can set them per clone; see 8.5.

### 8.1 Base choice: Pop Art (GUI `8`, family `0x16a`)

| Criterion | Pop Art |
|---|---|
| Slot-22 table `0x611d6800` has an entry for GUI `8` (or a special case) | no (keys `7, 3, 0x11, 0xc` only; the special cases are GUI `12`/`17`) -> the stub puts Gradation in slot 22 |
| Slot-23 table `0x611d6830` | no entry -> stays `0xc80` |
| Slot-21 table `0x611d6668` covers its variants | yes: `0x16a0001 -> 0x171`, `0x16a0002 -> 0x363` |
| Position | first ART entry in the Picture Mode list (easy to reach and to use as template) |

Measured (OM-Emu, base pack, section 7's SCP route): PM `8`, slots 18..23 =
`c80 c80 c80 0x363 0x69 c80` (variant II selected by the dial), and with the
direct setter (variant I) `c80 c80 c80 0x171 0x69 c80`. OK opens
`SS_MENU_LV/ID_ST_MENU_FUNC_DIRECT` (the Gradation editor); one dial step moves
`setting:0x69` 1 -> 2 and property `0x8eb9/0` 0 -> 1.

### 8.2 What a clone must inherit

The Gradation cell and its picker are keyed by the **cell id `0x69`**, not by
the filter, so all Gradation-specific machinery is shared and cloned once,
never per filter:

| Layer | Resource | Needed for the Gradation cell/picker | Per-filter action |
|---|---|---|---|
| SCP template | 42-row template `0x611d5c30`, row 21 = `0x69` | yes, shared | none |
| Icon / text | icon picker `0x611ef014`, text `0x611ef038 -> 0x611eb26c` (4 entries) | yes, shared | none |
| Direct-function map | kind-`0x12` entry `0x61243f20` -> list `0x61240310` (227 x 24 B) | yes: a `0x69` record must exist | one global record (added by this patch), shared |
| Settings binding | `0x69 -> 0x8eb9/0` (`0x604e4d90 + 4*0x69 = 0x604e4f34`), validator `0x604da80c` | yes, stock | none |
| Art family | Art GUI -> family map `0x611d6a44` (12 entries) | yes: the stub's ART gate and the slot-21 key | `--clone-gui` extends and relocates the map |
| Tone slots | slot-22 table `0x611d6800`, slot-21 table `0x611d6668` | slot 22 must resolve to the `0xc80` default (true for the base family; GUI `12`/`17` are special-cased in code); slot 21 optional | none for the base family; a missing slot-21 entry leaves slot 21 `0xc80` |
| PM validator / PM lists | validator `0x604da7bc` + lists `0x604bc4f4`/`0x604ae834`; Live PM `0x611aeddc`/`0x6120628c`/`0x61287a40`; main PM `0x6129f4a0` + descriptor `0x6129f83c`; selection map `0x6129f8b4` + `CMP 42` at `0x60eca403` | only if the clone gets a **new PM GUI byte/row** | append a row to each + bump counts + map entry |
| SCP rows | icon lists `0x611ec718`/`0x611ec9a0` + master `0x611ef284` (54); text list `0x611eb26c` + count `0x611ef038` (4) | only for a new GUI row | append to both icon lists and the text list, counts `54 -> 55`, `4 -> 5` |
| Name / language | six name lists (32 records) + English string | for a new selectable ART entry | append a 12-byte record to each list + the UTF-16 name |
| Settings map | `0x611c22b8` (37 x 16 B) | no (`0x69` has no record) | only for distinct per-filter settings (+ `CMP 37`) |
| Parameter tables | curve, colour A/B, matrix, coefficient, register per job key | no | the per-filter look (the owner's builder customizations) |

Consequences:

* **Variant clone (same GUI, e.g. Pop Art III `0x01030064`):** no tone-specific
  edit at all. The family's SCP row already resolves slot 22 to Gradation and
  the picker record is shared. Needed: name-list record + language string (and
  the roster rows of 8.4 to make the entry selectable), and optionally a
  slot-21 `0x16a0003` entry (without it the Art Effect cell is `0xc80` while
  Gradation stays).
* **Clone of another existing GUI (the lab test):** one art-map entry is the
  only tone-specific edit; the filter keeps its PM/SCP/validator/icon rows.
* **Fully new GUI:** the roster operation of
  [ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md) section 2.1 plus the art-map
  entry.

### 8.3 Lab evidence (OM-Emu E139, pack route, `--nvram off`)

Pack built from the tool output as in section 7:

```sh
node emu/bin/session.mjs --model E139 --patch /tmp/agrad/lt_pack.json#art_gradation_scp \
  'wait:3000 call:0x507ff8e5:d0=0x6f,d1=0x604bc834 setting:0x6f break:0x60e0751d ok \
   right resume right resume right resume break:off down down read:0x61b0f1a8:0x54 \
   setting:0x6f ok setting:0x69 call:0x6005fa9c:d0=0x8eb9,a0=0 sub_dial:-1 \
   setting:0x69 call:0x6005fa9c:d0=0x8eb9,a0=0'
```

(`0x604bc834` = validator record 13, Light Tone; the direct setter avoids the
lossy SCP dial walk.)

| Run | Filter | Slots 18..23 | OK opens | Dial |
|---|---|---|---|---|
| base | Pop Art, dial (variant II) | `c80 c80 c80 363 69 c80` | Gradation editor | `0x69` 1 -> 2, `0x8eb9` 0 -> 1 |
| base | Pop Art, direct set (variant I) | `c80 c80 c80 171 69 c80` | (not pressed) | - |
| clone | Light Tone + `--clone-gui 0xb` | `c80 c80 c80 171 69 c80` | `ID_ST_MENU_FUNC_DIRECT` | `0x69` 1 -> 2, `0x8eb9` 0 -> 1 |
| regression | Pop Art on the extended map | `c80 c80 c80 171 69 c80` | - | - |

Light Tone's own Art Effect cell `0x179` is replaced by the base's `0x171` -
that is the "populated from the base" trade-off. Its slots 18/19/20/23 were
already `0xc80`, so nothing else is lost. The default build (no `--clone-gui`)
is byte-identical to the earlier base build (sha256 `28b71e5e...`).

No stock-pipeline leakage in the pair: both keys dispatch to the generic chain
`0x60384ec7`, and their image curves stay independent per key (Pop Art I
`0x6050b566` at `0x603df232`, Light Tone `0x6050b9a2` at `0x603df244`). The
clone inherits the SCP cells, not the look.

### 8.4 New variant entry (Pop Art III): attempted, blocked at the menu count

Goal: append one record to the name lists for a new variant (`0x01030064`) and
see it as a 33rd ART entry. What the lab measured:

* The label lookup `0x60e08efa` is called from `0x60d4a6b5` with
  `a1 = list first record`, `d1 = count`, `d0 = current value` (`0x58611`).
  The count is `MOVHU (4,a0)` of the descriptor pointed at by the screen
  object `0x61b0f370 + 0xcc` = `0x60fb8628` `{list 0x60fb84a8, count 32}`.
* Patching that count `32 -> 33` (at `0x60fb862c`) does **not** add a navigable
  entry: the screen still wraps after 32 `right` presses. The descriptor count
  is the label-search bound only.
* The same object holds the current entry value at `+0xc8`; on `right` it is
  rewritten (`0x58611 -> 0x58612`) at `0x60d49dd5`. The values are spaced
  `0x3e8` per family and `+1` per variant (Pop Art `0x58611/2`, Grainy Film
  `0x589f9/a`, Pin Hole `0x58de1...`), so the entry count follows the ART
  roster (PM/variant tables), not the name-list data.
* Language: a new SID `3929` (pointer at table end + string in the 74-byte gap)
  did not resolve - the English table is 3929 entries. Repointing an existing
  SID to a gap string also did not render in the lab (the emulator's RAM copy at
  `0xa4051f64` does not mirror the file gap; it held another string). The gap
  allocator of `patch_mono_slots.py` is camera-proven but not verifiable here.
* What did work: changing the SID of a name record changes the ART screen label
  (all six lists `0xa75 -> 0x44` showed "Soft Focus").

Conclusion: a fully new variant entry needs the roster extension of
[ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md) section 2.1 (PM rows first), not
just a name-list record + string. The tone cell itself needs no edit for it.

### 8.5 Clone-to-every-slot: base key and ownership

Candidate keys from the ART atlas (dispatch to the generic chain
`0x60384ec7`): Pop Art I/II/III, Soft Focus I-III, Pale & Light I-III, Light
Tone I-III, Pin Hole I-III, Cross Process I-III, Partial Color I-III, every
variant III, and Grainy Film III, Diorama III, etc. Filters with special tone
passes are excluded as base: Grainy Film (conditional curve), Key Line,
Watercolor (`cond`), Instant Film (pass-conditional) - see
`tools/art_filter_dump.py` `B`/`B_NOTE`.

| Candidate | Generic chain | Own tone pass | Own A/B/matrix/coeff/register | Verdict |
|---|---|---|---|---|
| Pop Art I `0x01010064` | yes | plain curve `0x6050b566` | matrix + colour A/B + curve | UI base (has Art Effect `0x171`) |
| Pop Art III `0x01030064` | yes | none (normal Contrast path) | none | cleanest neutral image base |
| Pin Hole I `0x01010069` | yes | own curve `0x6050bba2` | colour A/B + curve + register | more stock baggage |
| Partial Color I `0x0101007a` | yes | identity curve | coefficient record | not simpler |
| Light Tone I `0x01010067` | yes | own curve `0x6050b9a2` | colour A/B | lab clone |

**Choice:** Pop Art for the SCP/resource base (GUI `8`, family `0x16a`) - its
slot 22 is free (no table entry, no special case) and its slot-21 table covers
both shipped variants.
For the image base, a synthesized base is cleaner than any shipped filter:
Pop Art's UI identity with the unused variant-III key `0x01030064`. No stage
A-E table entry exists for `(0x64,3)`, so every stage takes the stock defaults
(generic chain, normal Contrast path, default colour/matrix/coefficient, no
register record). If the Art Effect cell is wanted for it, add a `0x16a0003`
slot-21 entry.

Ownership: the base owns the UI identity (PM/SCP rows, template row 21, the
`0x69` direct-function record and the `0x69 -> 0x8eb9/0` binding); each clone
owns its job key and every image-stage table independently (8.6).

### 8.6 Per-filter image parameters: editable vs shared

| Parameter | Selected by | Pop Art value | Shared? |
|---|---|---|---|
| Tone curve | switch `0x603df193` on key-11 | I: `0x603df232 -> 0x6050b566`; III: no case (normal path) | case per key; table can be shared (e.g. `0x6050cfa2` serves Dramatic I/II) |
| Colour A/B | switch `0x603dd128` | I: `0x6051b0f2`/`0x6051b0fe`; III: default `0x6051b032`/`0x6051b03e` | case per key; `0x6051b032` serves 17 filters |
| Colour matrix | `0x603dbf28` | I/II: `0x6051affc`; III: base | per key |
| Coefficient record | `0x603de57d` | default `0x6053cac8` (no Pop Art case) | default shared by 21 filters |
| Register record | `0x603d88b1` | none (stock path) | per key |
| Chain modules | dispatch tables | generic `0x60384ec7` | per key |
| Settings/toggles | settings map + `0x414..` tone settings | `0x414`/`0x415` | per filter identity |
| Menu row/name/icon/background | name lists, PM/SCP rows, selection map | Pop Art rows | per entry |

So the look is not inherited from the base: each clone's key selects its own
cases, and the builder's `art_filter_studio.py` already edits exactly these
fields per key (it warns when a table is shared). A clone that reuses a key
must either take that key's stock look or have its switch cases/tables written.

### 8.7 Resource cost per clone and ceiling

* **Reusing an existing ART entry/key** (the clone-to-every-slot plan): no menu,
  PM, SCP, validator, name or language cost. New data only: curve 512 B,
  colour A/B 12 B each, matrix 18 B, coefficient record 52 B, register record
  100 B, plus switch edits when the key has no case.
* **A distinct new entry**: `ART_MENU_RESOURCES.md` section 2.1 - about 164 B of
  GUI resource per entry (13 twelve-byte records + 8 B selection map) plus a
  language string, and 17 unused variants are the resource-only ceiling
  (48 named entries). The 74-byte language gap + 0x162 post-trailer bytes are
  the string budget.

### 8.8 Interactions

* **Per-filter Gradation storage** (separate running probe, composes at the
  `0x603df14e` hook): my patch only assigns the SCP cell id `0x69` and its
  editor record; it does not change how the tone curve is composed. The two
  meet at the tone selector - the storage patch decides the value, mine decides
  that the value is reachable from the SCP.
* **Live-view and cell-display fixes** (other agents): they change drawing and
  refresh of the cell. The patch tool refuses if the stock bytes at the slot-22
  site or the direct-function table no longer match, so a combined build fails
  loudly instead of silently overlapping.

## 9. What remains unproven

1. **Camera behaviour.** Nothing was flashed. The updater's acceptance, the SCP
   drawing and the ART filter's interaction with a changed Gradation are not
   tested on hardware.
2. **The image path in ART.** [ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md)
   proves statically that the ART dispatch reads `0x8eb9/0` into `job+1797`,
   which the tone selector uses; the lab did not verify the resulting curve in
   ART mode. The extended values (3..21) are covered by `art_gradation`; High
   Key / Low Key / Auto are stock branches.
3. **Storage semantics.** `0x69` is one shared value for all ART filters
   (`0x8eb9/0`), not per filter; see ART_GRADATION_STORAGE section 6.
4. **The Art Effect cell.** Slot 21 stays the art effect hybrid setting; how it
   composes with a non-Normal Gradation in the image is not probed.
5. **Variants.** The editor writes the family setting `0x69`; whether an ART
   variant (I/II/III) keeps its own Gradation is not modelled (all share one).
6. **Persistence.** `--nvram off` in every lab run; the write is not tested
   across a restart.

## 10. Risks

* Slot 22 for the affected ART filters loses its placeholder cell; slot 21 (the
  Art Effect) is untouched.
* Base-template enrollment (`--clone-gui`) replaces the filter's own slot-21
  Art Effect with the base's (measured: Light Tone `0x179` -> `0x171`); its
  other stock tone cells are kept. A filter with a real slot-22 parameter
  (Grainy Film, Dramatic Tone) keeps it and would not get Gradation this way -
  that is the open per-filter matrix.
* The stub and the relocated list run in the blob-B tail; another mod that
  allocates there must not overlap them (the tool refuses if the slots are not
  `0xff`).
* A wrong repack or count can hang the SCP; the tool decodes the repacked blob
  back and rebuilds every block checksum, but only a camera run proves the GUI.

## 11. Files

* `tools/patch_art_gradation_scp.py` - the patch tool (standalone).
* `docs/ART_GRADATION_SCP_PATCH.md` - this document.

Lab scripts and the generated pack lived in `/tmp` only.
