# ART menu resources: the reference graph

Status: **static inventory complete for the stock E-M1 Mark III 1.6 image; no
camera or emulator run in this pass.** This is the B1 resource graph feeding
probes A5.7–A5.13 and the B4 roster mutators. It lists every list, map, table and
count that names or selects an Art Filter, the exact references that must be
changed together, and what is still unproven.

Firmware: `OLY_E_139_1600_0000_0000.BIN`, sha256
`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`,
109,838,336 bytes. Nothing was patched or flashed.

Regenerate the underlying graph with:

```bash
python3 tools/art_atlas.py --json /tmp/atlas.json --md /tmp/atlas.md
```

This reproduces `work/art_atlas.json` byte-for-byte (checked with a
sorted-JSON compare). All counts below were also read back directly from the
expanded runtime image and block 1 of the stock file.

## Address conventions

| Name | Meaning |
|---|---|
| `runtime` | modcore address. Block-0 body offset = `runtime - 0x60021020`. |
| `file` | absolute offset in the `.BIN`. Block 0: `file = runtime - 0x60021000` (the block body starts at file `0x20`). Block 1: `file = 0x1a00060 + (flash - 0x42400000)`. |

`docs/ART_FILTER_MENU.md` quotes **body offsets**, which are `file - 0x20` for
block 0 and `file - 0x1a00060` for block 1. GUI blob B is at file
`0xc4b000` (runtime `0x60c6c000`), so blob-B offset = `runtime - 0x60c6c000`.

Record notation follows the atlas: the common GUI record is 12 bytes
`{u32 value, u16 type, u16 field, u32 cond}`; a list descriptor is commonly
`{u16 sid, u16 count, u32 list}`.

---

# 1. Reference graph

"Usable in place" is the measured contiguous space after the used records that
is neither referenced nor part of another live structure. All menu arrays were
checked against the next live structure; none has slack.

## 1.1 Six Art Filter name lists

All six bases carry the same first 32 `(value, sid)` name groups; five continue
with 20 setting rows, `0x60fb84a4` uses 8-byte sublists instead. Records start at
`base + 4`; `base + 0` is a zero word.

| # | Runtime | File | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---:|---:|---:|---:|---|---|---|---:|---|
| 0 | `0x60fb73c8` | `0x0f963c8` | 12 | 32 names + 20 settings = 52 | no count field; consumer-defined | its 52 own `cond` fields; descriptor `0x60fb78b0` is a 1-entry list whose base is the 80-byte zero run after record 52 | 0 | yes |
| 1 | `0x60fb84a4` | `0x0f974a4` | 12 / 8 | 32 names + 10 + 5 settings in 8-byte sublists, then further 8-byte rows | `0x20` at `0x60fb8630`; `0x0a` at `0x60fb86ac`; `0x05` at `0x60fb86f0` | its own `cond` fields (52 in the first 52 records, 2 more after `0x60fb86f8`) | 0 | yes |
| 2 | `0x60fb8eec` | `0x0f97eec` | 12 | 52 | no count field | its 52 own `cond` fields | 0 | yes |
| 3 | `0x611d799c` | `0x11b699c` | 12 | 52 | no count field | its 52 own `cond` fields; the list ends exactly at the wizard factory table `0x611d7c10` | 0 | yes |
| 4 | `0x61238578` | `0x1217578` | 12 | 52 | no count field | its 52 own `cond` fields + descriptor `0x61238558` (from `0x61185140[0]`) + 438 further `cond` references in a `~0x2040`-byte structure family | 0 | yes, but 490 `cond` references must be rebased |
| 5 | `0x612470f4` | `0x12260f4` | 12 | 52 | no count field | its 52 own `cond` fields + descriptor `0x612470d4` (from `0x61185140[16]`) + 438 further `cond` references in a `~0x2040`-byte structure family | 0 | yes, but 490 `cond` references must be rebased |

Notes:

* The 12-byte decoder (`0x60e08efa` multi, `0x60e08fa0` single) resolves the
  display string through the record's `cond` word. A relocated list whose
  records still carry the old base is therefore not merely cosmetic: the string
  lookup uses the stale anchor.
* Lists 0–3 have **no external aligned-u32 pointer** anywhere in the expanded
  runtime image or block 1. Lists 4 and 5 are reached only through descriptors
  `0x61238558` / `0x612470d4`, which sit immediately before their name list
  (`descriptor + 0x20`); there is no pointer field to the name list. How the
  consumer locates it is unresolved (see §5).
* The composite `0x60fb84a4` is not a plain array: its records and 8-byte
  sublists continue past `0x60fb86f8` to about `0x60fb8730`, interleaved with
  descriptors.

## 1.2 Live Control Picture Mode copies

Three 54-row copies plus 16-byte descriptors. The rows are type-3 icon records
with `cond = 0x611ac538` (a global GUI base, not the list itself), so relocating
the rows does not require rebasing them.

| Copy | Runtime list / descriptor | File list / descriptor | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---:|---|---|---:|---|---|---|---:|---|
| 0 | `0x611aeddc` / `0x611af718` | `0x118dddc` / `0x118e718` | 12 | 54 | descriptor `+2` (u16) | descriptor is referenced at `0x611af8f8` (higher-level Live Control table) | 0 | yes |
| 1 | `0x6120628c` / `0x61206bc8` | `0x11e528c` / `0x11e5bc8` | 12 | 54 | descriptor `+2` | descriptor at `0x61206da8` | 0 | yes |
| 2 | `0x61287a40` / `0x6128837c` | `0x1266a40` / `0x126737c` | 12 | 54 | descriptor `+2` | descriptor at `0x6128855c` | 0 | yes |

Each descriptor is 16 bytes, not 8: `{u16 sid=0x6f, u16 count=0x36, u32 list,
u16 0x010d, u16 6, u32 second_list}`. The second list starts immediately after
the 54 PM rows (`0x611af064`, `0x61206514`, `0x61287cc8`) and holds 6 type-4
records, so there is no free space between the two.

Adjacent, not part of the art graph: `0x611fe03c` is another Live Control
descriptor `{sid 0x6f, count 0x4b, lists 0x611fb39c / 0x611fb738}` (descriptor
count 75; the rows are 12-byte type-3 records). It is the broader Picture Mode
cell list, not the art-only list.

## 1.3 Main Picture Mode menu

The normal Picture Mode menu is a separate live source from the SCP/Live Control
lists (camera-tested separation, `docs/ART_FILTER_MENU.md`).

| Resource | Runtime | File | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---|---:|---:|---:|---|---|---|---:|---|
| Main PM list | `0x6129f4a0` | `0x127e4a0` | mixed: 12-byte header, three 8-byte rows, then 64 x 12 | 64 visible rows at `0x6129f4c4` | descriptor word0 high u16 (`0x00400000` -> 64) | 82 aligned-u32 hits, mostly the rows' `cond = 0x6129f4a0` | 0 | yes |
| List prefix | `0x6129f838` | `0x127e838` | 4 | 1 word (`0x6129f4a0`) | n/a | no aligned-u32 xref found | fixed | no |
| Descriptor table | `0x6129f83c` | `0x127e83c` | 16 | 3 entries | selected by `viewKind` at object `+0x484` (`0x60ec9a3c`) | code `0x60ec9a43` | fixed 3 | no |
| Common-methods table | `0x6129f86c` | `0x127e86c` | 12 | 3 | fixed by consumer `0x60ec9bf4` | code `0x60ec9c1e` | 0 (handler table follows) | no |
| Handler table | `0x6129f890` | `0x127e890` | 12 | 3 (`{key, enter, cleanup}`) | selected by `viewKind` (`0x60ec9b13`) | code `0x60ec9b60` | 0 (selection map follows) | no |
| Selection / background-id map | `0x6129f8b4` | `0x127e8b4` | 8 (`{key, background_id}`) | 42 | code immediate `CMP 42,d3` at `0x60eca403` | code `0x60eca3da` | 0 (exception table follows) | yes |
| Background-id exception map | `0x6129fa04` | `0x127ea04` | 8 | 3 | code immediate `CMP 3,d2` at `0x60eca3cf` | code `0x60eca3a0` | 0 | only if a new exception is needed |

The descriptor table entry 0 is `{0x00400000, 0x6129f4a4, 0x6129f4c4,
0x6129f7c4}`: mode key 0, count 64, row base, sublist base. Growing past 64 rows
is possible in the u16 count, but the rows, the selection map and the `CMP 42`
immediate all have to change together (A5.8/A5.11).

## 1.4 SCP icon and panel-text resources

| Resource | Runtime | File | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---|---:|---:|---:|---|---|---|---:|---|
| SCP icons, small (50x38) | `0x611ec718` | `0x11cb718` | 12 | 54 | SCP master `+12` | master row `+4` | 0 (large list follows) | yes |
| SCP icons, large (64x48) | `0x611ec9a0` | `0x11cb9a0` | 12 | 54 | SCP master `+12` | master row `+8` | 0 (SCP text list follows at `0x611ecc28`) | yes |
| SCP icon master record | `0x611ef284` | `0x11ce284` | 16 | 1 (`{id 0x22, small, large, count}`) | `+12` (u32) | row 34 of `0x611eeb9c` (stride `0x34`); that table is referenced at `0x611efc48` | count field only | no |
| SCP panel text list | `0x611eb26c` | `0x11ca26c` | 12 | 4 | count holder `+4` | holder `0x611ef038` points at it | 0 (next list starts at `0x611eb29c`) | yes |
| SCP panel text count holder | `0x611ef038` | `0x11ce038` | 8 | 1 (`{ptr, u32 4}`) | n/a | no aligned-u32 xref found | count field only | no |

Adjacent SCP resources (not art-specific, listed so they are not mistaken for
art lists): second SCP table row `0x611efc08` `{id 0x22, lists
0x611ecf28/0x611ed1a4, count 0x35}`; general SCP text lists `0x611ecc28`
(64 rows, descriptor `0x611ef2a8`), `0x611ec244` (68 rows, descriptors
`0x611ef13c`/`0x611ef1a4`) and `0x611ed420` (42 rows, descriptor `0x611efc34`).

## 1.5 Validator and alt list

| Resource | Runtime | File | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---|---:|---:|---:|---|---|---|---:|---|
| Validator record | `0x604da7bc` | `0x04b97bc` | 20 | 1 (`sid 0x6f`, flag `0x80`) | `size/elem` at `+12`/`+14` (`0x680/0x40`) | no direct aligned-u32 xref; main/alt pointers are self-contained at `+4`/`+8` | fixed record | no (update `size`) |
| Validator main list | `0x604bc4f4` | `0x049b4f4` | 64 | 26 (`{u16 mode, u16 slot, ...}`) | validator `+12`/`+14` | validator `+4` | 0 | yes |
| Validator alt list | `0x604ae834` | `0x048d834` | 4 | 26 (u32 GUI alt per raw index) | validator `+12`/`+14` | validator `+8` | 0 | yes |

The art portion is raw indices 10–25, alt `0x08`–`0x3f`, mapping to codes
`0x64`–`0x7c`. The raw index is the Picture Mode value, so index order is
semantic: a reorder changes which code a GUI alt selects.

## 1.6 Settings map (setting -> SCP)

| Resource | Runtime | File | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---|---:|---:|---:|---|---|---|---:|---|
| Settings map | `0x611c22b8` | `0x11a12b8` | 16 `{key, sid_pair, index, setting_value}` | 37 | code immediate `CMP 37,d3` at `0x60deb8b5` | 9 code references (`0x60deb657`, `0x60deb7a1`, `0x60deb7f4`, `0x60debc7a`, `0x60debcb9`, `0x60debd02`, `0x60debd45`, `0x60dec2ce`, `0x60dec5bc`) | 0 (ends at `0x611c2508`) | yes |

Records 0–5 are non-art (`0x157`, `0x158`, `0x15a`, `0x15b`, `0x15c`, `0x15d`);
records 6–36 are the 31 art setting records. The first Art record is
`0x611c2318` (`0x414` Pop Art, GUI `0x08`, SCP pair `0x4f0046`).

Correction to `docs/ART_FILTER_MENU.md` step 8: `0x611c2508` is **not** a map
bound. It is the start of an ASCII debug-string pool
(`"GuiApp] Cursor_Move_1CNL_Chkbox"`, `"GPIEVT_SEM"`, ...), and the instruction
at `0x60deb5ed` (immediate at `0x60deb5ef`) loads it as a debug-message address. The 8-byte "setting->SCP map
at `0x611c2314`" also does not exist as a separate table: `0x611c2314` is the
value word of 16-byte record 5, and it has no aligned-u32 xref. The real map is
the 16-byte table at `0x611c22b8`; the `0x611c2314` claim should be re-derived.

## 1.7 Language strings

| Resource | Runtime/flash | File | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---|---|---:|---:|---|---|---|---:|---|
| English language section (block 1, section 8) | flash `0x42623c00` | `0x1c23c60` | variable UTF-16 + u32 pointer table | 3929 strings | not stored in the section; loader constant 3929 | directory entry 8 at block1 offset `0x80` (`{0x42623c00, 0x36c00}`) | 74-byte gap + `0x162` bytes of post-trailer zeros (§3) | section growth only (§3) |

Pointer table at section `+0x32c9c` (3929 x u32 = `0x3d64` bytes, ends
`0x36a00`). String RAM base `0xa402b560`; the largest string pointer is
`0xa405e138` (section offset `0x32bd8`), so all string data precedes the table.
No pointer in the table targets the 74-byte gap or the post-trailer area (all
3929 checked; no duplicate pointers).

## 1.8 Handler and dispatcher tables

| Resource | Runtime | File | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---|---:|---:|---:|---|---|---|---:|---|
| Wizard factory table | `0x611d7c10` | `0x11b6c10` | 8 `{u32 id, u32 ctor}` | 135 (all non-zero) | code immediate `CMP 0x87,d2` at `0x60e08ea5` | code `0x60e08e91` | 0 free slots | not needed: new filters reuse a code and wizard id `0x7e` (`0x611d7fe0 -> 0x60ec995e`) |
| Resource table | `0x6123b450` | `0x121a450` | 12 `{key, kind, factory_id}` | 48 records; records 0–34 in use (record 0 is the all-zero key-0 entry), 34 non-zero | fixed 48-record scan in loader `0x60e700cc` | `0x60e7020e`, `0x60e71b1d`, `0x60e71c62` | 13 zero slots (35–47) | no |
| Settings-screen pointer table | `0x61185140` | `0x1164140` | 4 | 19 | code immediate 19 at `0x60ddc8bf` | code `0x60ddc8c3` | 0 (ASCII strings follow at `0x6118518c`) | count can be patched, then append elsewhere |
| Art text run | `0x611e7a78` | `0x11c6a78` | 12 | 16 type-4 records | descriptor `0x611eebc0` `+4` (`0x10`) | descriptor holds the list pointer | 0 | yes |

The wizard factory table is full, but a new Art entry does not need a new
factory id: it reuses the picture-mode code and the `0x7e` wizard. The 19-entry
pointer table is the settings-screen selector; its descriptor field semantics
(`0x000e 0x0064 0x004b 0x0064 ...`) are not yet proven.

## 1.9 Processing parameter and dispatch tables

| Resource | Runtime | File | Record | Current count | Count lives in | Referenced by | Usable in place | Relocate to grow |
|---|---:|---:|---:|---|---|---|---:|---|
| Chain secondary hash | `0x6052dbb0` | `0x050cbb0` | 8 `{residual, handler}` | 16 | code bound `0x6052dc30` (16 entries) | `0x6038459b`, `0x6038496b` | 4 free slots (indices 10–13) | no |
| Chain primary hash | `0x6052dab0` | `0x050cab0` | 8 `{residual, handler}` | 32 | 32-entry range in `0x60384931` | `0x60383b75`, `0x60384955` | 12 free slots (6–9, 21–28) | no |
| Tone-curve tables | shared: `0x6050bfa2`, `0x6050cba2`, `0x6050cfa2` (+ per-key) | `0x4eafa2`, `0x4ebba2`, `0x4ebfa2` | 512 (256 x u16) | 3 shared groups | pointed from curve switch `0x603df193` | per key | new tables can be allocated in free data space | repoint one switch immediate per key |
| Colour A tables | shared: `0x6051b032`, `0x6051b16a`, `0x6051b182`, `0x6051b23a` (+ per-key) | `0x4fa032`, `0x4fa16a`, `0x4fa182`, `0x4fa23a` | 12 (2 x 6 s16) | 4 shared groups | switch `0x603dd128` | per key | as above | as above |
| Colour B tables | shared: `0x6051b03e`, `0x6051b176`, `0x6051b18e`, `0x6051b246` (+ per-key) | `0x4fa03e`, `0x4fa176`, `0x4fa18e`, `0x4fa246` | 12 | 4 shared groups | switch `0x603dd128` | per key | as above | as above |
| Matrix tables | shared: `0x6051affc` (+ per-key) | `0x4f9ffc` | 18 (3 x 3 s16) | 1 shared group | `0x603dbf28` | per key | as above | as above |
| Coefficient records | shared: `0x6053cac8`, `0x6053d17c` (+ per-key) | `0x51bac8`, `0x51c17c` | 52 (13 pointers) | 2 shared groups | switch `0x603de57d` | per key | as above | as above |
| Register records | shared: `0x604f8ece`, `0x604f8f32` (+ per-key) | `0x4d7ece`, `0x4d7f32` | 100 packed | 2 shared groups | switch `0x603d88b1` | per key | as above | as above |

Editing a shared table changes every user. From the atlas: the curve group
`0x6050cfa2` serves Dramatic Tone I/II; colour A/B `0x6051b032`/`0x6051b03e`
serve 17 filters (Grainy Film I/II, Cross Process I/II, Gentle Sepia, Dramatic
Tone I/II, Key Line I/II, Vintage I/III, Partial Color I/II/III, Bleach Bypass
I/II, Instant Film); coefficient `0x6053cac8` serves 21 filters. The full
per-key matrix is in `work/ART_ATLAS.md`.

---

# 2. Roster operations

Each operation is atomic across three storage areas: block 0 main code/data
(including blob B), block 1 language strings, and block 1 icon data. Both block
checksums change, so a mutator must apply all edits as one transaction with
stock-byte checks.

## 2.1 Add one named entry

Use one of the 17 unused `(code, variant)` pairs (`docs/ART_FILTER_MENU.md`) so
the job key and processing chain already exist. The resource-only ceiling is 17
new entries, 48 total.

References that must change, in dependency order:

1. **Language string** for the menu/SCP name (new SID, or reuse an existing art
   name SID). Also the main-PM row label SID if it is not reused.
2. **Six name lists**: append one 12-byte type-4 record to each, rebase every
   record's `cond` to the new list base. Failure if missed: the row at that
   index shows the next filter's label or garbage; a stale `cond` resolves the
   string through the old anchor.
3. **Three Live Control PM lists + descriptors**: append one type-3 row, set
   descriptor `+2` to 55. Failure: the filter is absent from Live Control.
4. **Main PM list + descriptor**: append one type-4 row, set descriptor word0
   to `((0x40+N)<<16)|0` and word2 to the new row base. Failure: absent from the
   main Picture Mode menu even when SCP shows it (camera-tested separation).
5. **Selection/background-id map**: add `{PM value, background_id}` and patch
   `CMP 42` at `0x60eca403` to `42+N` (or replace an entry). Failure: the new
   row resolves to no background, or the appended entry is never scanned.
6. **SCP icon lists (small + large)**: append one row to each and set master
   `+12` to `54+N`. Failure: blank/wrong SCP icon; a stale master count truncates
   the last row(s) or reads past the list.
7. **SCP panel text list + count**: append one 12-byte text row and set
   `0x611ef038+4` to `4+N`. Failure: SCP label missing or wrong (name-list edits
   alone did not draw all SCP labels, camera-tested).
8. **Validator**: only if the new filter uses a new GUI byte. For an unused
   variant of an existing code the alt already exists. A new GUI byte needs a
   new main entry, alt entry and `size` update; failure means the value is
   rejected or falls back to the default picture mode.
9. **Settings map**: only if the clone needs distinct setting IDs. Reusing a
   stock ID aliases the clone with the original filter; a new ID needs a map
   record (and the `CMP 37` bound patched) plus a name-table row.
10. **Icon**: reuse a stock icon id (zero data cost) or extend the icon table
    and blob (§4).
11. **Chain dispatch**: optional. Without it the new key falls to the generic
    handler `0x60384ec7` (proven for variant III and for ranges outside the two
    tables). With it, add a residual/handler slot to the secondary or primary
    table.

## 2.2 Change one filter (label, icon, parameters)

Must change: the language string (all six name lists share the same SIDs, so a
string edit changes every screen at once); if the SID itself changes, all six
name lists; the SCP icon id in both icon lists; the SCP text row; optionally the
main PM row SID; the parameter table pointer (or shared table) and the chain
handler.

Failure if missed: label and icon disagree; editing a shared parameter table
silently changes every filter that shares it (17 filters for
`0x6051b032`/`0x6051b03e`).

## 2.3 Remove one entry

Must change (reverse of add): the row in all six name lists (or a tombstone),
the three Live PM rows, the main PM row, the map entry (and the `CMP 42`
immediate if the count shrinks), both SCP icon rows + master count, the SCP text
row + count, the validator entry only if the GUI byte becomes unused, the
settings-map records if they are not shared, and the chain slot if it was
custom.

Failure modes: a dangling `cond` pointer is followed by the decoder; shifting a
list without updating positional users shows the next filter's name; an
unchanged validator still accepts the removed value; an unchanged map still
resolves the old key; an unchanged master count draws one row past the list.

## 2.4 Replace one entry (same slot, new identity)

Two cases:

* **Key unchanged** (relabel/re-icon/re-effect): name SIDs + language strings,
  both SCP icon rows, SCP text row, main PM row label, settings-map values,
  chain handler and parameter tables. Validator alt and selection map stay
  because the key/Pm value is unchanged. Failure: the UI says the new filter
  while the image chain still runs the old one (the key is the single dispatch
  source).
* **Key changed**: perform remove(old) and add(new) in one transaction, with no
  intermediate state. Failure: two entries resolve the same key, or the old
  chain/validator/map entry shadows the new one.

## 2.5 Reorder entries

Must change together: the row order in all six name lists, the three Live PM
lists, the main PM list, both SCP icon lists and the SCP text list; the
validator main list order (raw index = PM value, so reordering it changes
GUI-alt -> code); the selection map if its display order matters.

Failure: the name list is positional while the PM/SCP rows are matched by
value, so a partial reorder puts one filter's label and icon on another
filter's row; a validator reorder can change which picture mode a GUI value
selects.

---

# 3. Language string budget

## 3.1 Layout (English section 8)

```text
section + 0x00000 .. 0x32bd7   UTF-16 string data (max pointer offset 0x32bd8)
section + 0x32c9c .. 0x369ff   3929 x u32 pointer table (0x3d64 bytes)
section + 0x36a00 .. 0x36a49   74-byte zero gap (37 UTF-16 units)
section + 0x36a4a .. 0x36a75   "OlympusLanguage_enutft" + terminator
section + 0x36a76 .. 0x36a89   zero
section + 0x36a8a .. 0x36a8d   0x0120 0x0001 (4-byte island)
section + 0x36a8e .. 0x36bdf   zero (0x152 bytes; even-aligned from 0x36a90 = 0x150)
section + 0x36be0 .. 0x36bff   non-zero data
section end 0x36c00 = next section start at flash 0x4265a800
```

## 3.2 The 74-byte gap

Proven: the pointer table ends exactly at `0x36a00`; the trailer starts exactly
at `0x36a4a`; the gap is all zero; **none of the 3929 pointers targets it**.
`patch_mono_slots.py` uses 68 of the 74 bytes for `Monochrome II` (13 chars, 28
bytes) and `@A089@Monochrome II` (19 chars, 40 bytes), and camera test 1.7.7.8
confirmed both the menu/submenu label and the SCP cell label. Six bytes remain
(three UTF-16 units including terminators).

## 3.3 Post-trailer zero area

Proven: no pointer targets `0x36a78..0x36bff` either. `patch_owner_title.py`
falls back to this area when the 74-byte gap is full; its allocator requires
even-aligned zero runs. Usable even-aligned capacity is `0x12` bytes before the
4-byte island and `0x150` bytes after it (168 UTF-16 units). That is enough for
four more 37-unit names, or one 36-character owner title per run.

What is proven: the runs are zero and unreferenced by the string table; the
allocator round-trips the pointer. What is not proven here: that the camera
displays a string placed in the post-trailer area (no camera available), and
that no other subsystem indexes the section by offset rather than by pointer.

## 3.4 Section growth

The English section ends exactly where section 9 begins (`0x4265a800`).
Growing it means moving sections 9–69 and updating the block-1 directory
(70 entries at block1 offset 0), plus any code that holds a section flash
address. The block spans `0x42400000..0x43efffc0` (declared size `0x1b00000`),
leaving only `0x40` bytes of tail slack. This option is not implemented and
should be treated as a last-resort relocator task, not a string-edit task.

---

# 4. Icon strategy (A5.7)

The roadmap's "new icon data in blob A/B" wording does not match the layout:
GUI icons live in **block 1** olycompress blobs, not in main-block blobs A/B.

## 4.1 Reuse stock icons (recommended first)

The SCP record's icon field is a u16, so a new row can point at any existing icon id with zero new data. Mono-looking stock candidates from the atlas:

| Filter | Small id | Large id |
|---|---:|---:|
| Gentle Sepia | `0x1165` | `0x113f` |
| Instant Film | `0x1e84` | `0x2167` |

Cost: 0 icon bytes. Needs only the new 12-byte SCP row in each list and the master count. Caveat: the contact sheet cross-checked only 28 of 32 small ids, so the best mono icon is still inferred, not visually proven.

## 4.2 Add new icon data

Architecture (proven in `tools/patch_xpan_icon.py`): block-1 directory entry 0 is an olycompress blob loaded at `0xa303d000`, reserved up to `0xa373d000` (entry 69 loads at the limit). Blob word 4 points to the icon table at `0xa35b65d0`: **10350 u32 entries, one zero, all others used**. Each entry points to a 24-byte descriptor `{u16 format 14, u16 w, u16 h, u16 depth 8, u32 0, u32 size, u32 data, u32 0}` with format-14 RLE pixel data before it.

Size budget measured from the stock blob:

| Item | Bytes |
|---|---:|
| Reserved icon area `0xa303d000..0xa373d000` | `0x700000` |
| Current unpacked blob 0 | `0x5a549e` |
| Free to the reserved limit | `0x15ab62` (1,420,130) |
| Icon table copy (10350 entries) | `0xa1b8` |
| Per new icon, table entry | 4 |
| Per new icon, descriptor | 24 |
| Per new icon, pixel data | RLE, content-dependent (50x38 or 64x48 worst case ~1900 / ~3072) |

Adding icons requires copying the table with extra entries, appending descriptors + data, updating blob word 4, recompressing, and updating directory entry 0. `patch_xpan_icon.py` is a working precedent (three icons, ids 10350–10352). There is also free block-1 space at `0xbfffe0` (flash `0x43000000`) for the recompressed blob.

Recommendation: reuse a stock mono icon for the first roster entries; add new icon data only when the visual choice is settled, because the table is full and every new icon is a table copy plus a blob recompress.

---

# 5. Open unknowns and recommended next probes

1. **Consumers of name lists 0–3.** `0x60fb73c8`, `0x60fb84a4`, `0x60fb8eec`, `0x611d799c` have no external aligned-u32 reference in the runtime image or block 1. Probe: trace the `0x61185140` descriptor consumer `0x60cf9b25` and the wizard handler callbacks; search for base+4 and for pointer arithmetic that derives the base from a nearby anchor.
2. **Count source for name lists.** No count is stored. Probe: find the loops that walk 32/52 records and record their immediates/bounds.
3. **Descriptor adjacency for lists 4/5.** The name list sits at descriptor+0x20 with no pointer field. Probe: identify how the consumer computes it; if it is a fixed offset, relocation must move the descriptor too (or keep the old base).
4. **`cond` rebase semantics.** All 52 name records (and 64 main-PM rows) carry `cond = own base`; the decoder resolves strings through it. Probe: move one list in the emulator and check whether a new `cond` is followed or the old anchor is required.
5. **`0x611c2314` claim.** It is record 5's value word, not a separate 8-byte map; no xref. Probe: re-derive the original observation (possibly from another firmware revision) before using it.
6. **SCP panel text consumer.** `0x611ef038` has no aligned-u32 xref. Probe: find the code that indexes it (grid drawing or label lookup).
7. **Validator directory.** `0x604da7bc` has no direct xref. Probe: find the sid-indexed directory that reaches it, so a new entry can be inserted rather than appended blindly.
8. **Main PM prefix `0x6129f838`.** No xref found; is it read by another path?
9. **Wizard `0x7e` trigger and selection-to-key bridge** (A5.4/A5.5, unchanged by this pass): no static producer of id `0x7e`; the bridge from `0x61e88ba8`/`0x61e88b20` is still unresolved.
10. **Callback slot `0x61ea0f30` producer** (handler dispatch loop is proven, producer is not).
11. **PM count expansion (A5.8).** The u16 count allows >64, but the row `cond` anchor question (#4) and the map immediate must be settled in the emulator first.
12. **SCP count expansion (A5.9) and validator expansion (A5.10).** Both are simple count fields, but both lists are tightly packed; verify drawing/lookup after relocation in the emulator.
13. **Selection map growth (A5.11).** `CMP 42` at `0x60eca403` must be patched; test one new `{key, background_id}` pair and confirm the sample image resolves.
14. **Remove audit (A5.12).** Delete one unused variant end-to-end and diff every list in this document for dangling references.
15. **Replace semantics (A5.13).** Decide whether replace keeps the key (UI-only) or changes it (full remove+add); the failure mode is a UI/processing split.
16. **Icon choice.** Cross-check the large 64x48 icons visually (the contact sheet covered only small ids) before choosing the mono icon.
17. **Settings-map extension necessity.** Whether a clone may alias stock setting IDs or needs distinct ones (A5.2/A5.3) is still open.

---

## Provenance summary

* 38 resources in the graph: six name lists, three Live Control PM copies, seven main-PM structures, five SCP structures, validator + two lists, settings map, language section, four handler/dispatcher tables, two chain tables and six parameter-table families.
* No menu array has usable in-place slack. Growth requires relocation for 18 of them; the chain tables (4 + 12 free slots), the 48-record resource table (13 free slots) and the language section (74-byte gap + `0x162` post-trailer bytes) are the only resources with spare capacity.
* Every count was read from its field or code immediate, not assumed: descriptors for Live PM, main PM, SCP master/text; `size/elem` for the validator; `CMP 37` and `CMP 42` for the two maps; the loader constant for language.
