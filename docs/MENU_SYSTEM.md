# Menu system - full probe (E-M1 Mark III 1.6): rearranging and renaming entries

Status: reverse-engineering note. Stock firmware only
(`OLY_E_139_1600_0000_0000.BIN`, sha256 `4f9ea315…a09aac`). Everything here is
static analysis of the expanded runtime image plus byte-level simulation; no
firmware was flashed and the emulator could not run (no `node` on this machine).
A recipe marked PROVEN is proven from code/table evidence, not from a camera
run, unless it names a camera test.

Conventions:

* `runtime` addresses are in the main block with both `olycompress` blobs
  expanded in place, loaded at `0x60021020`.
* `file` offset in that image = `runtime - 0x60021020`.
* Blob A base `0x60803000` (header at main file offset `0x7e1fe0`), blob B base
  `0x60c6c000` (header `0xc4afe0`), `BLOB_END 0x612f1000`. Blob B offset =
  `runtime - 0x60c6c000`.
* GUI record = 12 bytes `{u32 value, u16 type, u16 field, u32 cond}`.
  GUI descriptor = `{u16 sid, u16 count, u32 list}`.
* Setting ids are indices of the block-2 name table (`0x20403f0` in block 2,
  52-byte entries).
* Language: block 1, English section 8, pointer table at section offset
  `0x32c9c`, 3929 entries, strings at RAM base `0xa402b560`. The table is
  indexed **directly by string id** (`ptr = u32[0x32c9c + 4*sid]`). The "+2"
  rule in older notes applies only to a sequential walk of the string body,
  never to a sid from a GUI record.

Helper used to check this document: `menu_probe/menubase.py` (session
scratch), which loads the verified stock container, the runtime image, the
setting-name table and the English strings.

---

## 1. Architecture overview

The menu system is a family of GUI "list viewer" wizards in the expanded GUI
code. Each screen is described by static tables in blob B (records, lists,
descriptors); the code walks them. The same entry is often represented on
several surfaces, and several tables exist in multiple copies.

| Surface | What defines the entries | What defines the order | What defines the label |
|---|---|---|---|
| Main menu (MENU) | group table -> page descriptor -> row list of setting ids | row list order | per-setting type-4 label records -> language sid |
| SCP | ten u32 ring lists (6 still / 4 movie variants) | ring list order | cell-title pair lists per slot; per-value text lists |
| Live Control | one 27 x 24 B row group | row record order | type-4 title records keyed by setting id; icon lists |
| Picture Mode / Art | 64-row main PM list, SCP picker lists, Live Control PM lists, PM option lists, six Art name lists | row index in each ordered list | 12-byte record `field` -> language sid |
| Settings pages (j/Y etc.) | T1 page table (32 x 20 B) + T2 subpage map | T1 row list order | row record `type/field`; T1 title label |
| Custom Menu tree | 12-byte title list, item registry, factory hash | title-list order (page order) | title-list sid; per-page code-built rows |

Labels are global: every surface stores a `u16` string id into the same
per-language string table. Renaming a string therefore relabels every menu that
uses that id; renaming only one surface means repointing that surface's record
to a different string id.

---

## 2. Labels and the language system

Source: labels probe (all 34 language sections checked).

### 2.1 Structure (PROVEN)

* Block 1 body: a 70-entry directory of 16-byte `{u32 flash address, u32 size,
  u32 0, u32 0}` records. Entries 1..34 are language sections; section 8 is
  English (`0x42623c00`, body offset `0x223c00`, size `0x36c00`). Entry 0 is a
  font/glyph-like resource that shares the trailing pattern but has no
  3929-entry table.
* Each language section: UTF-16LE NUL-terminated strings, then a 3929-entry
  table of absolute u32 RAM pointers (all sections load at `0xa402b560`), then
  a 74-byte zero gap, then `OlympusLanguage_<lang>tft`, then zero runs with a
  small fixed structure and per-language strings.
* `table offset = trailer_offset - 0x4a - 4*3929` (not constant between
  sections). For English: table `0x32c9c`, table end `0x36a00`, trailer
  `0x36a4a`, section end `0x36c00`.
* `sid -> table[sid] -> UTF-16 string`. Verified for every sid 3..3928 in all
  34 sections (0 mismatches against a sequential walk with `index = sid - 2`).
* Sids 0..2 are dead entries (point 6..0x18 bytes before the section); no stock
  GUI record references them. Max referenced sid is `0xf58`.

### 2.2 Rename mechanics (PROVEN)

* **In place** when the new text is no longer than the old: write the new
  UTF-16 text and pad. Space padding keeps the byte length (older tools);
  NUL padding plus zeroing the rest of the old span is cleaner. All later sids
  keep their addresses.
* **Relocate** when longer: write the string at an even offset in zero space and
  set `table[sid] = 0xa402b560 + offset`.
* Free space: the 74-byte gap before the trailer is free in every language and
  is the only camera-confirmed relocation area. Zero runs after the trailer add
  `0x14` plus a larger run (English total `0x1af`; per language `0x73`..`0x25f`).
  English max text in the gap: 36 characters + NUL.
* English-only edits change only the English display; all-language edits need
  the same treatment per section because translations have different lengths.
  Every language has the same sid order, but not the same free space.
* `@` starts a 4-hex-digit icon code `@A0HH@`. Every stock English string has an
  even number of `@` and only well-formed tokens. Keep that invariant.

### 2.3 Reusable helper

The labels probe wrote `lang_label.py` (session scratch) with
`LanguageSection(block1, index)`, `pointer(sid)`, `text(sid)`,
`free_ranges()`, `rename(sid, new, expect=None, pad="nul")` and
`write_back()`. It refuses dead sids, embedded NULs/surrogates, malformed `@`
tokens, non-zero relocation targets, and verifies the read-back. For a real mod,
patch `blocks[1]["plain"]` and rebuild block 1 with `olyfw.build_block`
precedent: `tools/patch_mono_slots.py`.

---

## 3. Main menu (the MENU button)

Source: main-menu probe; every address below re-checked against stock bytes.

### 3.1 Framework (PROVEN)

* The left tab bar is an 8-entry list of 12-byte records
  `{u32 index, u16 type=4, u16 lang_sid, u32 cond}`:
  Shooting Menu 1 (`0x2e1`), Shooting Menu 2 (`0x1ee`), Video Menu (`0xb82`),
  Playback Menu (`0x2e2`), Custom Menu (`0x20f`), Accessory Port Menu (`0x3fb`),
  Setup Menu (`0x3fc`), My Menu (`0xddb`).
* Tab-label copies in blob B: `0x611afadc`, `0x61206f8c`, `0x6120704c`,
  `0x61288740`; help-text copy `0x611afb3c`. The four label copies are
  identical except My Menu in copy 2b (the My-Menu edit-order UI uses sid
  `0xe00`).
* Menu id -> builder dispatch table `0x611cab38` (61 entries
  `{u16 menu_id, u16 pad, u32 builder}`), consumed by `0x60df4622`. Menu ids
  `0x59..0x5f` all use `0x60df4be0`; `0x60` (My Menu) uses `0x60df4d72`;
  `0x61` My-Menu management uses `0x60df4fbf`.
* `0x60df4be0` scans the 7-entry group table `0x611ca920`
  `{u16 menu_id, u16 n_page_variants, u32 page_table}`. A page descriptor is
  `{u16 flags, u16 rows, u32 row_list}`. Exactly one variant is selected by
  `flags` equality (`0` normally; `0xb` for menu id `0x59` when two runtime
  resource queries return 1), then `rows` u16 values are copied into a heap
  buffer in list order. **The row list is the sole order source.**
* Menu object fields (proven from accessors): `+0x40` menu id, `+0x44` page
  variant flag, `+0x48` row count, `+0x4a` selected row, `+0x4c` per-row enable
  array, `+0x50` row-id buffer, `+0x54/+0x56` first/last selected index,
  `+0x58` selected builder.
* Row ids are setting ids for the seven static tabs. For the Custom and
  Accessory tabs they are page ids, mapped through the 26-entry table
  `0x611d4da0` to factory ids in the 135-entry wizard dispatcher
  `0x611d7c10` - each Custom page's rows are built by code.
* Per-row titles, help and option lists are keyed by setting id, so they
  follow a row when it is reordered. Title/help records exist in three or more
  condition groups (`0x611ac538`, `0x61205858`, `0x612775dc`).

### 3.2 Page and row tables (PROVEN)

Group table `0x611ca920`:

```text
0x611ca920  59 00 02 00 d8 a8 1c 61   {0x59, 2, 0x611ca8d8}  Shooting Menu 1
0x611ca928  5a 00 01 00 e8 a8 1c 61   {0x5a, 1, 0x611ca8e8}  Shooting Menu 2
0x611ca930  5b 00 01 00 f0 a8 1c 61   {0x5b, 1, 0x611ca8f0}  Video
0x611ca938  5c 00 01 00 f8 a8 1c 61   {0x5c, 1, 0x611ca8f8}  Playback
0x611ca940  5d 00 02 00 00 a9 1c 61   {0x5d, 2, 0x611ca900}  Custom
0x611ca948  5e 00 01 00 10 a9 1c 61   {0x5e, 1, 0x611ca910}  Accessory
0x611ca950  5f 00 01 00 18 a9 1c 61   {0x5f, 1, 0x611ca918}  Setup
```

| Tab | Page descriptor | flags | rows | Row list | Rows (setting ids) |
|---|---:|---:|---:|---:|---|
| Shooting 1 | `0x611ca8d8` | 0 | 7 | `0x611ca818` | `0xd1d, 0x6f, 0xa, 0x10d, 0x22, 0xcc1, 0x1dd` |
| Shooting 1 alt | `0x611ca8e0` | 0xb | 7 | `0x611ca826` | same but `0x647` for `0x6f` |
| Shooting 2 | `0x611ca8e8` | 0 | 7 | `0x611ca834` | `0x25b, 0x1d7, 0x10a, 0x2a9, 0x138d, 0x302, 0x690` |
| Video | `0x611ca8f0` | 0 | 7 | `0x611ca842` | `0x13f8, 0x1390, 0x13db, 0x13dc, 0x13dd, 0x66, 0x1432` |
| Playback | `0x611ca8f8` | 0 | 7 | `0x611ca850` | `0x59, 0xcad, 0xca5, 0xcd3, 0x140b, 0x13d6, 0x695` |
| Custom | `0x611ca900` | 0 | 22 | `0x611ca85e` | page ids (A1..J2) |
| Custom alt | `0x611ca908` | 0xb | 23 | `0x611ca88a` | + J3 (`0x13fb`) |
| Accessory | `0x611ca910` | 0 | 3 | `0x611ca8b8` | page ids `0xd24, 0xd25, 0xd26` |
| Setup | `0x611ca918` | 0 | 7 | `0x611ca8be` | `0x13e5, 0x1400, 0xbc1, 0x1f, 0x13, 0x138a, 0xcc5` |

The row lists are packed back-to-back with no gap: growing one in place
overwrites the next. Shrinking in place is safe because the descriptor's
`rows` bounds the copy.

### 3.3 Reorder / hide / rename

* **Swap rows (PROVEN structure):** swap the two u16 entries in the row list
  (and in the alternate variant list if both should agree). Nothing else moves;
  labels/help/validators/handlers follow the setting id. Persisted cursor state
  is positional and may now point at the other item.
* **Hide a row:** delete it from the list and decrement `rows`. Do not change
  `rows` without shrinking the list (the builder copies `rows` u16s and would
  read into the next table). Keep id duplicates out of a page.
* **Move a row:** source shrink in place; destination growth needs relocating
  the whole destination list into the blob-B free tail (e.g. `0x612dcd17`,
  verified `0xff`) and updating the descriptor pointer and count.
* **Reorder tabs:** patch all four label copies (sid at record +6), the help
  copy, and the group-table records together. Patching only labels renames a
  tab but keeps its content; patching only group records moves content but not
  labels. The `CMP 89` special case stays bound to menu id `0x59`, i.e. screen
  position 0.
* **Rename a row:** the label is a type-4 record keyed by setting id; either
  edit the language string (renames every user of that sid) or repoint the
  record(s) to another sid. See section 2.

Worked example (swap Image Quality `0xa` and Aspect `0x10d` in Shooting Menu 1):

```text
0x611ca818  stock:   1d 0d 6f 00 0a 00 0d 01 22 00 c1 0c dd 01
            patched: 1d 0d 6f 00 0d 01 0a 00 22 00 c1 0c dd 01
0x611ca826  stock:   1d 0d 47 06 0a 00 0d 01 22 00 c1 0c dd 01
            patched: 1d 0d 47 06 0d 01 0a 00 22 00 c1 0c dd 01
```

---

## 4. Super Control Panel (SCP)

Source: SCP probe; addresses re-checked.

### 4.1 Ring lists (PROVEN)

Ten contiguous u32 arrays `0x611cfecc..0x611d00bc`: six still lists of 14 cells
(`0x611cfecc`..`0x611d001c`) and four movie lists of 10
(`0x611d001c`..`0x611d00bc`). The tiling is exact byte arithmetic. Selected by
`0x60df96d5` from settings `0x2c MODE_MOVIE`, `0x6d MODE_SCENE_NAVIGATION`,
`0x115 MODE_RECENTLY_SELECT_TYPE`, `0x52e MODE_EXPANDED_CONTRAST`, plus an
unresolved runtime boolean `d2` (an AF-mode-related value that swaps the Focus
cell for the AF-Change cell).

| variant | address | first cell | difference |
|---|---|---:|---|
| still L0 | `0x611cfecc` | `0x9d` | - |
| still L1 | `0x611cff04` | `0x9d` | idx 10 `0x121` -> `0x218` |
| still L2 | `0x611cff3c` | `0x9d` | idx 1 `0x6f` -> `0x117` |
| still L3 | `0x611cff74` | `0x9d` | L2 + idx 10 |
| still L4 | `0x611cffac` | `0x9d` | idx 1 `0x116` |
| still L5 | `0x611cffe4` | `0x9d` | L4 + idx 10 |
| movie M0 | `0x611d001c` | `0x335` | - |
| movie M1 | `0x611d0044` | `0x335` | idx 1 `0x6f` -> `0x647` |
| movie M2 | `0x611d006c` | `0x335` | idx 4 `0x122` -> `0x21b` |
| movie M3 | `0x611d0094` | `0x335` | M1 + M2 differences |

Still cells (ring 0..13): `0x9d` Anti-Shake, `0x6f` Picture Mode, `0x60d` WB,
drive `0xcc1`, `0x10d` Aspect, `0xa` Quality, `0x2b7` Movie Quality, `0x10`
Strobe, `0x11` Strobe Compensation, `0x1` AE, `0x121` Focus, `0x688` ISO,
`0xf1` Face Scan, `0x66` Movie Sound. Movie cells (0..9): `0x335`, `0x6f`,
`0x60e` WB Movie, `0xcc1`, `0x122` Focus Movie, `0xa2` Expose Movie,
`0x2b7`, `0x689` ISO Movie, `0xf1`, `0x66`.

SCP object: `+92` u16 cell count, `+94` u16 ring cursor, `+100` flags pointer,
`+104` item-id pointer. Navigation is +/-1 with wrap, skipping flagged cells.

### 4.2 Titles, icons, layout

* Title pairs `{u32 slot, u32 title-string-id}`: still `0x611f0ff4` (4 entries
  `{0xc,0xc6f} {6,0xd41} {7,0xd43} {0x1c,0xc73}`), movie `0x611f1014`
  (`{0xc,0xc84} {6,0xd42} {7,0xd44} {0x1c,0xc7e}`). Consumed by
  `Func_Detail_Scp_Viewer::Update` (`0x60e1a837..0x60e1a885`). Slots are
  `6, 7, 0xc, 0x1c`.
* Picture-Mode icon map `0x611f36f0`, 8-byte `{u32 setting, u32 icon}` entries,
  17 consumed at `0x60e1d151..0x60e1d15a` (entry 16 = `{0x6f, 0x12}`).
* Master resource directory `0x611eeb9c`, stride `0x34`, id at `+0`; row
  `0x22` = `0x611ef284` = `{A 0x611ec718, B 0x611ec9a0, count 0x36},
  {T 0x611ecc28, count 0x40}`.
* Grid geometry is not in the ring lists. Neighbour lookup goes through the
  SCP object (`0x60dfad2e..0x60dfadd9`), direction table `0x611d0e84`
  `{{1,0xbb8},{2,0xbb9},{3,0xbba},{4,0xbbb}}`. A per-cell neighbour table
  exists at `0x611d5c30`, stride 22 (self setting id + two symmetric neighbour
  sets); its exact grid embedding is open.
* Cursor memories: `0x105 MODE_SUPER_CONTROL_PANEL_CURSOR` read at
  `0x60e06044`; `0x125 MODE_LV_SCP_CURSOR` written at `0x60e06375` and
  siblings.
* OK handler `0x60e7bef5` dispatches per cell id (Button Function `0x563` ->
  `(4,9)`; Color Creator `0x267`; Tone Control `0x17e`; default `(4,7)`).

### 4.3 Reorder / rename

* **Reorder (PROVEN mechanism):** edit the u32 entries in every ring list
  variant that should change. Titles are keyed by slot and icons by setting id,
  so nothing else has to move.

  ```text
  # swap WB (idx 2) and drive (idx 3) in all still lists:
  0x611cfed4: 0d 06 00 00 c1 0c 00 00  ->  c1 0c 00 00 0d 06 00 00
  # and the same at 0x611cff0c, 0x611cff44, 0x611cff7c, 0x611cffb4, 0x611cffec
  # movie lists: 0x611d0024, 0x611d004c, 0x611d0074, 0x611d009c (WB movie 0x60e)
  ```

  Keep each list's multiset intact (no duplicates) unless a duplicate function
  is intended. Whether the visual grid follows the ring or is keyed by setting
  id is still open (the neighbour table suggests a separate layout).
* **Rename (PROVEN for the four title slots):** change the second u32 of the
  pair. `0x611f1010: 0x0c73 -> 0xa7` retitles the still Button-Function cell to
  "Menu" (camera-tested in `tools/patch_scp_menu.py`); `0x611f1030` is the
  movie copy. For new text also rename/relocate the language string (section 2).
* **Icon (PROVEN for the PM map):** change the icon u32 in the matching
  `0x611f36f0` entry, e.g. `0x611f3774` (`0x12`) for `0x6f`.

---

## 5. Live Control

Source: Live Control probe; record bytes re-checked.

### 5.1 Structure (PROVEN)

* One serialized group of 27 records x 24 bytes at `0x611fe00c`..`0x611fe294`:

  ```c
  struct row {           // 24 bytes
      u16 setting_id;    // +0  MODE_* id
      u16 count;         // +2  entries in listA and listB
      u32 listA;         // +4  small icons
      u32 listB;         // +8  large icons
      u32 count2;        // +12 entries in listC and listD
      u32 listC;         // +16
      u32 listD;         // +20
  };
  ```

  2 anti-shake rows (0/1), 12 still rows (2-13), 1 strobe row (14), 12 movie
  rows (15-26). Picture Mode is record 2 at `0x611fe03c`.
* Icon pool `0x611faf4c`..`0x611fe00c`: 1040 records `{u32 value, u16 type=3,
  u16 icon, u32 cond=0x611faf48}`. The 44 unique lists referenced by the rows
  cover the pool exactly once (no gap or overlap).
* Row group descriptor `0x611fe296` (file `0x11dd276`): `{u16 key=0x1b,
  u16 0, u32 0x611fe00c, u32 0, u32 0, u32 0}`; `0x60e2972f..0x60e29759` copies
  it into object `+0x254c`.
* Companion maps, each unique: `0x611fe508` 32 `{setting, id}` entries,
  `0x611fe400` 12 entries, handler tables `0x611fe310` (6),
  `0x611fe340`/`0x611fe3e0` (2 each), `0x611fe654` (6).
* Factory entry `0x611d7e18 = {0x44, 0x60e29637}` in `0x611d7c10`.
* No static pointer references any row record or icon list outside the group,
  so in-place permutation is pointer-safe.

### 5.2 Reorder / rename

* **Reorder (PROVEN at data level):** permute whole 24-byte records. The
  still/movie sections are contiguous ranges, so moving a row between them is
  a 24-byte copy/swap. Companion maps are keyed by setting id and follow.
  Counts must keep matching both lists; listA and listB must keep the same
  value sequence.
* **Rename:** row titles live in type-4 records keyed by setting id, e.g.
  `0x611ae8f0 = {0x6f, 4, 0xcb, "Picture Mode"}`. Change the sid (or the
  language string). Value labels come from the PM text lists. Prefer a new sid
  over editing a shared string (`0xcb` is used by 79 records).
* **Values:** edit the 12-byte icon entries in listA/listB (shared lists affect
  every row using them), or repoint a row to another existing list of the same
  length.

Worked example (swap Picture Mode and Expanded Contrast):

```text
0x611fe03c  6f 00 4b 00 9c b3 1f 61 38 b7 1f 61 00 ...   (Picture Mode)
0x611fe054  47 06 02 00 20 b7 1f 61 bc ba 1f 61 00 ...   (Expanded Contrast)
-> exchange the two 24-byte records
```

---

## 6. Picture Mode / Art Filter menus

Source: Picture Mode probe; key records re-checked.

### 6.1 Encodings of one entry

Pop Art I / Vintage II examples:

| Meaning | Pop Art I | Vintage II |
|---|---|---|
| SCP-style `variant<<16 \| gui` | `0x00010008` | `0x0002001a` |
| PM-style `gui<<8 \| variant` | `0x00000801` | `0x00001a02` |
| validator alt (GUI index) | `8` | `0x1a` |
| validator main (pipeline) | `100` (`0x64`) | `121` (`0x79`) |
| per-filter setting value | `0x00058611` | `0x000a066a` |
| job key | `0x01010064` | `0x01020079` |
| main-menu background id | `0x148` | `0x16b` |

### 6.2 Authority per surface

| Surface | Order source | Name source |
|---|---|---|
| Main Picture Mode menu `0x6129f4a0` (64 rows at `0x6129f4c4`) | row index; descriptor `0x6129f83c` (count 64), handler `0x6129f890`, map `0x6129f8b4` (42) | per-row sid (`type 4`) |
| SCP PM picker `0x611ef284` | icons `0x611ec718`/`0x611ec9a0` (54); second table `0x611ecf28`/`0x611ed1a4` (53) | text list A `0x611ecc28` (64) / C `0x611ed420` (42), looked up by value |
| Live Control PM row (record 2) | `0x611fb39c`/`0x611fb738` (75) | icons only |
| Three PM option lists `0x611aeddc`, `0x6120628c`, `0x61287a40` | row index; descriptors `0x611af718`, `0x61206bc8`, `0x6128837c` | per-row type 3/4 |

Only the main PM list has a proven code consumer (`0x60ec9a3c`, `0x60ec9b13`,
`0x60eca3d8`). The SCP and Live Control PM list roles are structurally proven
but their consumer code was not located. The three option lists are
camera-tested for labels (`MONO_SLOTS` 1.7.7.8).

### 6.3 Reorder / rename

* **Reorder (PROVEN by simulation):** exchange the complete 12-byte records in
  each parallel list. Because the value moves with the record, value-keyed
  tables (background map, text lists, validator, handler table) follow
  automatically.
* Parallel copies that must be swapped together:
  * small + large icons (`0x611ec718`/`0x611ec9a0`;
    `0x611ecf28`/`0x611ed1a4`; `0x611fb39c`/`0x611fb738`);
  * all three PM option lists;
  * all six Art name lists (`0x60fb73c8`, `0x60fb84a4`, `0x60fb8eec`,
    `0x611d799c`, `0x61238578`, `0x612470f4`);
  * in the main list, variant row and family row if both should move.
* **Rename (PROVEN mechanism, camera precedent):** edit the language string.
  Every record showing the name points at the same sid, so one string edit
  renames the entry in the main menu, SCP and all name lists.
  Example Vintage II: sid `0xa89`, block-1 body `0x243bd2`, 28 bytes
  `Vintage@A051@`; write `Vintage II\0` and zero the remaining 6 bytes.
  The pointer-table entry (`body 0x2592c0`) does not change. For a longer
  name, relocate into the gap and repoint.
* **Never swap only names or only icons:** the background map, icons and
  validator are keyed by value; a label-only swap detaches the label from the
  filter. Reordering the validator changes the image pipeline mapping - do not
  do it for a reorder.

Worked swap (Pop Art I <-> Vintage II), one pair of many:

```text
0x6129f674  01 08 00 00 04 00 75 0a a0 f4 29 61   (Pop Art I row)
0x6129f764  02 1a 00 00 04 00 89 0a a0 f4 29 61   (Vintage II row)
-> exchange the 12 bytes
```

The probe report has the complete 19-pair table (main variant/family rows,
four SCP icon pairs, three option lists, four Live Control pairs, six Art name
lists).

---

## 7. Settings pages (j/Y family) and the Custom Menu tree

Source: Settings probe; core bytes re-checked.

### 7.1 The 32-page family (PROVEN)

* T1 `0x61265f58`: 32 x 20 B
  `{u16 viewKind, u16 rows, u32 title_label, u32 row_list, u32 cond, u32 cond2}`.
* T2 `0x61266978`: 32 x 8 B `{u16 viewKind, u16 n, u32 map}`, each map =
  `n x {u32 setting_id, u32 subpage}`; the map arrays are exactly packed
  `0x612661e8..0x61266978`.
* Both are searched linearly by `viewKind` in the constructor `0x60eb4143`
  (T1 stride 20 / bound 32 at `0x60eb4173`; T2 stride 8 / bound 32 at
  `0x60eb418c`).
* `j/Y Settings` is `viewKind 0x15`: descriptor `0x612660fc`
  (`15 00 13 00 84 52 26 61 60 5a 26 61 98 5e 26 61 98 5e 26 61`), 19 rows at
  `0x61265a60` (`MODE_TAKE_DRIVE_*_ONOFF`, `0x49d..0x4af`), title sid `0xbd6`
  at `0x61265284`, T2 record `0x61266a18`, map `0x612666a8` (1:1 with the rows).
* The same family also defines 31 other list pages (ART BKT, Info, LV Info,
  Control Settings, Custom1/2, Picture Mode Settings, Multi Function, ...).
  Many share titles/rows and are the same logical screen registered for
  different `viewKind`s.

### 7.2 Custom Menu page tree

* Ordered page list `0x611aea20`: 12-byte records
  `{u16 type=4, u16 sid, u32 cond, u32 item_id}`; A1 at `0x611aea44`
  (`sid 0xb6f`), A1..J3 at indices 3..25, then My Menu 1-5, Setup items and
  help texts. Six 12-byte copies and two 20-byte copies exist
  (`0x611af9a8`, `0x61205ed0`, `0x61206e58`, `0x61287684`, `0x6128860c`, ...).
* Item registry `0x6119eafc` (24-byte records, A1..J2 run twice, handler
  `0x60de64bc`).
* Item id -> factory hash `0x611a9e80` (32 x 8, key = `id - 0xcd4`, masked 31),
  dispatched by `0x60de64bc`, then the 135-entry factory table `0x611d7c10`.
  C1 has no factory entry `0x69`.
* Menu group struct `0x6027d6fc` `{0,8, 0x611afadc, 0x611af9c8, 0x611afb3c,
  0x611af8e8, 0x611afb9c, 0,0,0}` (contents proven, consumer inferred).
* Page+row table `0x611b391c` (26 entries, 20-byte page records with 36-byte
  row lists; A1 = 28 rows at `0x611b23e0`).

### 7.2a Custom Menu tab grouping

Not located as a static table. Page titles contain the literal letters
("A1. AF/MF"), so the grouping may be generated at runtime from resources.
This is an open item.

### 7.3 Reorder / hide / rename

* **Rename a row (camera-tested precedent for j/Y row 0):** for a text row
  write the sid at `+6`; for an icon row write `type=4` at `+4` and the sid at
  `+6`.

  ```text
  0x61265a60  stock:  9d 04 00 00 03 00 88 02 18 52 26 61
              patch:  9d 04 00 00 04 00 70 00 18 52 26 61   ; "Single"
  ```

* **Reorder rows:** swap T1 row records and keep the T2 map aligned by the
  same permutation (when counts are equal).
* **Hide a row:** swap it to the end of the T1 list and T2 map, then decrement
  both counts (`0x612660fe` and `0x61266a1a` for j/Y). No data moves.
* **Move/add:** both pools are packed, so relocate the affected row list and
  map array (free tail `0x612dcd17+`) and update descriptor pointers and
  counts.
* **Reorder pages:** reorder the 12-byte title-list records in all live copies;
  titles contain literal letters, so rename them too if the letters should
  follow. Tab-level reorder cannot be proven yet (grouping table unknown).

---

## 8. Cross-surface rules

1. **Identity is by value, not by position.** Reordering is safe only if the
   whole record moves; swapping just a label or icon re-attaches it to a
   different entry.
2. **Patch every parallel copy.** Known multiplicities: main-menu tab labels
   x4 (+ help), per-setting title/help records x3 cond groups, PM option lists
   x3, Art name lists x6, SCP icon lists x2 (small/large, twice), Live Control
   lists shared by pointer. A missed copy gives mixed labels or no visible
   effect.
3. **Counts must follow list edits.** Main-menu page `rows`, SCP cell count,
   Live Control `count`/`count2`, T1/T2 counts.
4. **Do not reorder identity tables** (validator main/alt lists, background
   map, setting->SCP map) to achieve a UI reorder; they key the image pipeline
   and selection semantics.
5. **Language renames are global.** Editing a string relabels every surface
   that uses that sid. Repoint records instead if only one surface should
   change.
6. **Blob-B edits must be repacked:** edit the expanded GUI, `olycompress.pack`
   (must decode back to the edit), write at `0xc4b000`, update the compressed
   size at `0xc4afe0+16`, pad the rest with `0xff`, then rebuild the block
   checksum with `olyfw.build_block`. Block 1 changes when strings change.
7. **Persisted cursor/selection state** is positional in several screens; a
   reorder can move the saved highlight. Clear or account for it.
8. **No runtime validation was possible here** (no emulator: `node` is not
   installed; no camera). Static simulation proves the tables, not the screen.

---

## 9. Proven vs inferred at a glance

Proven (code/table evidence in stock 1.6):

* Main-menu tab list, dispatch table, group/page/row tables and the
  `rows`-bounded copy; row order comes from the row list.
* SCP ten ring lists and their selection; title pair lists; PM icon map; master
  resource row.
* Live Control 27-row group, icon pool coverage, companion maps, tile-safe
  in-place permutation.
* Picture Mode record encodings and the value-keyed tables; swap-by-record and
  string rename mechanics (camera precedent for the rename mechanism).
* T1/T2 tables and the j/Y descriptor; Custom page order list; item registry
  and factory dispatch.
* Language section layout, direct sid indexing, in-place/relocate rename.

Inferred (not proven):

* Menu id = `0x59 + tab index` (arithmetic instruction not located).
* Which of the 4 tab-label copies is live on a given screen.
* SCP grid geometry from `0x611d5c30`; whether the visual grid follows a ring
  reorder.
* Live Control still/movie section selection and the overlay's exact consumer.
* Settings T1/T2 consumer details; Custom tab grouping; which title-list copy
  is live.
* PM option-list and SCP PM-list screen assignment (no consumer located).
* Any actual on-screen result: no camera or emulator run.

---

## 10. Open questions

* Main menu: tab count/hide source, exact tab->menu-id instruction, meaning of
  page flags `0xb`, 8-row page behaviour, persisted cursor state.
* SCP: meaning of the runtime boolean `d2`; full grid embedding; icon-id
  namespace; per-cell title/icon mapping outside the four slots; screen names
  behind OK-handler return tuples `(4,7)`, `(4,8)`, `(4,9)`, `(4,21)`, `(4,22)`.
* Live Control: which function reads the group at runtime (`object+0x2560` is
  built at runtime), selection memory, still/movie filtering, icon namespace.
* Picture Mode: which screen uses each of the three option-list copies and
  the two SCP tables; meaning of `@A0xx@` tags; why family and variant rows
  coexist; the pre-existing `0x39..0x3b` Vintage-vs-Mono-Profile conflict.
* Settings: Custom tab grouping table; live title-list copy; resource-pool
  parent/child links; stock T1/T2 count mismatches.
* Language: consumer of the pointer table (not found in any block), meaning of
  the tail structure, the `@` parser, and per-language font coverage.

---

## 11. Session reports and scripts

The six raw probe reports and their scripts were written to the session scratch
directory `menu_probe/` (outside the repository):
`mainmenu_order.md`, `labels.md`, `scp.md`, `lvcontrol.md`, `pm.md`,
`settings.md`, plus `menubase.py`. The scripts re-read the stock container and
the expanded runtime image; they never wrote to the repository or to any other
firmware image.
