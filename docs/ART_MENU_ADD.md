# Adding fully new ART Filter menu entries (N at a time)

Status: **built, checksum-valid and verified in OM-Emu (E139) with N=3; no
camera test.** The stock ART select screen had 32 entries; the tool adds N new
ones, each with its own English name, ART roster/entry rows, Live PM row, SCP
icon/text rows, main PM row and selection-map entry. The tone cell of every
added family resolves to `0x69` (Gradation) and opens the Gradation picker.
Extra variants are focusable in the ART screen only in the Pop Art family; the
family/subtype wrap for the other families is documented in section 7.

Firmware: official 1.6 `OLY_E_139_1600_0000_0000.BIN`, sha256
`4f9ea315...a09aac`. Runtime base `0x60021020`; blob B `0x60c6c000` (header at
main offset `0xc4afe0`). Nothing was flashed.

Tool: `tools/patch_art_menu_add.py`.

## 1. Input plans

```sh
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_menu_add.py IN.BIN OUT.BIN --plan PLAN.json
# or
  python3 tools/patch_art_menu_add.py IN.BIN OUT.BIN --entries IDENTITIES.json
```

* `--plan` takes the JSON of `tools/art_roster.py plan`. The tool reads
  `keys.allocated` for the key, `subsystems.language` for the name and
  `subsystems.icons` for the icon. A plan that asks for a **new Art GUI byte**
  (`validator` edits `append_main`/`append_alt`) is refused: this mutator only
  adds unused variants of stock ART families.
* `--entries` takes `{"filters": [...]}` (or a bare list):
  `{"name", "code", "variant", "icon_small", "icon_large", "setting", "background"}`
  (`"key": "0x01030064"` is accepted instead of code+variant).
* With neither option the tool adds one `Pop Art III` (`0x64`/3).

Each entry must be an unused `(code, variant)` whose Art GUI is in the
Gradation patch's 12-entry Art map, so its tone cell resolves to `0x69` with
no extra enrollment.

Example used for the N=3 lab run (`Pop Art III`, `Pop Art IV`, `Pop Art V`):

```json
{"filters": [
  {"id": "pop3", "name": "Pop Art III", "code": "0x64", "variant": 3},
  {"id": "pop4", "name": "Pop Art IV",  "code": "0x64", "variant": 4},
  {"id": "pop5", "name": "Pop Art V",   "code": "0x64", "variant": 5}]}
```

## 2. What really bounds the ART screen at 32 entries

`docs/ART_GRADATION_SCP_PATCH.md` section 8.4 recorded that patching the
name-list descriptor count (`0x60fb8628+4`) did not add a navigable entry.
This work located the actual roster: the 16-byte table at **`0x611cdeec`**:

```text
0x611cdeec  {0x46, 0x414, 0x16a, 0x58611}   // family key, setting id, family, name value
0x611cdefc  {0x46, 0x415, 0x16a, 0x58612}
0x611cdf0c  {0x45, 0x15f, 0x45,  0x45}
...
0x611ce0cc  {0xdb, 0x5a0, 0xdb,  0xdb}      // Instant Film
0x611ce0dc  {0x3,  0x1,   0x3,   0x3}       // ART BKT
0x611ce0ec  {0x8,  0x16a, 0xa,   0x16d}     // the Art GUI -> family map follows
```

It has exactly 32 rows and no slack. The ART screen builds its walk array from
it; four loops use a hard-coded `CMP 32,d3` bound and seven code sites load the
base. Replacing a row's content changes the corresponding ART entry (verified
in OM-Emu), which proves it is the roster driving the menu.

## 3. What the tool edits

Counts are stock -> `stock + N`; all edits are checked against stock first.

| Subsystem | Stock resource | Edit |
|---|---|---|
| ART roster `0x611cdeec` | 32 x 16 B | relocated with N rows inserted after each family's stock run; 7 immediates repointed; four `CMP 32,d3` -> `CMP 32+N,d3` |
| ART entry table `0x60fb8738` | 32 rows x 28 B (31 scanned) | relocated with N rows inserted after each family's run; 8 immediates repointed; three `CMP 31,d2` -> `CMP 31+N,d2` |
| Six name lists | 32 names + 20 setting rows | relocated (header word + records); N name records `{family*1000+subtype, 4, SID, new base}` inserted after the 32 stock names; list-1 descriptor `0x60fb8628` count 32 -> 32+N; lists 4/5 move their 0x20-byte descriptor with the list and `0x61185140[0/16]` are repointed |
| Live PM (3 copies) | 54 type-3 rows | relocated with N rows `{(gui<<8)|variant, 3, field, cond}` inserted after the family's last row; descriptor count `0x36 -> 0x36+N`, list repointed |
| SCP icons (small/large) | 54 type-3 rows | relocated with N rows `{(variant<<16)|gui, 3, icon, cond}`; master `0x611ef284` pointers and count `0x36 -> 0x36+N` |
| SCP panel text | 4 rows, holder `0x611ef038` | relocated with N rows (values 4.., SID `0x47`), holder count 4 -> 4+N |
| Main PM list | 64 x 12 B | relocated with N rows `{(gui<<8)|variant, 4, SID, 0x6129f4a0}`; descriptor word0 count and word2 repointed |
| Selection map | 42 x 8 B | relocated with N `{(gui<<8)|variant, background}` entries; `ADD` immediate repointed; `CMP 42,d3` -> `CMP 42+N,d3` |
| Language | English section | one SID per entry from the verified-empty pool; names written into the 74-byte gap, then the zero area after the trailer |
| Gradation cell/picker | - | composed from `tools/patch_art_gradation_scp.py` (GUI already in its Art map) |
| Validator | - | unchanged: an unused variant shares the stock code's main/alt record (a second `{0x64,0}`/`0x08` pair would be ambiguous) |

Each relocated list keeps a zero header word and rebases every record's `cond`
to the new list base (`cond+4` is the record start; that is what the row
decoder follows). The old lists stay in place.

New entries get `family*1000 + subtype`, where `subtype` continues the stock
family run (`0x58611`, `0x58612` -> `0x58613`, `0x58614`, ...). For the twelve
mapped families this is exactly the value the ART screen computes at
`object+0xc8`.

## 4. Blob B allocation ledger

All ranges are in the unpacked blob B. The Gradation SCP patch reserves
`0x612e0000..0x612e2000` (stub, direct-function list, optional extended map);
this tool stays strictly below it. For N=3:

| Range | Size | Owner |
|---|---:|---|
| `0x612dcd20..0x612df440` | `0x2720` | this tool, 16 ranges (six name lists, roster, entry table, three Live PM, two SCP icons, SCP text, main PM, selection map) |
| `0x612e0000..0x612e002d` | `0x2d` | Gradation SCP patch stub |
| `0x612e0100..0x612e1660` | `0x1560` | Gradation SCP patch direct-function list |

The base `0x612dcd20` is inside the documented reference-free run
`0x612dcd17..0x612e0edc`. Exact tail cost:
`9392 + 208*N` bytes (`0x24b0 + 0xd0*N`).

## 5. Capacity: maximum N

| Limit | Maximum N | Why |
|---|---:|---|
| Blob-B tail below `0x612e0000` | **17** | `0x24b0 + 0xd0*N <= 0x32e0` |
| Language bytes (74-byte gap + `0x162` post-trailer) | **17** | 24-byte names: 17 x 24 = 408 <= 410 |
| Verified-empty English SIDs | **10** | `0x4a0, 0x640, 0xf1e..0xf21, 0xf2c..0xf2f` |
| Unused stock variants | 17 | `docs/ART_FILTER_MENU.md` |
| Extra variants in non-Pop families focusable | **0** today | see section 7 |

So the resource-bound maximum is **N = 17** (blob-B tail, language bytes and
unused variants all allow it), but the current verified SID pool caps a build
at **N = 10**, and the ART screen's per-family variant bound currently limits
*extra* variants of a family other than Pop Art.

## 6. Lab verification (OM-Emu E139, pack route, `--nvram off`)

Packs were generated from the built firmware with `modcore.block_diffs` /
`modcore.stock_digest` (no generator), as in `ART_LAB_BLOB_PATCHES.md`;
`patch_audit.hooks` is empty.

### 6.1 Three entries appear and are selectable (N=3, Pop Art family)

`Pop Art III`, `Pop Art IV`, `Pop Art V`:

* the ART screen draws all three names (`Pop Art III`, `Pop Art IV`,
  `Pop Art V`);
* the focus values at `object+0xc8` include `0x58613`, `0x58614` and `0x58615`;
  they are interleaved with the other families' rows rather than consecutive;
* `ok` on `Pop Art IV` (four `right` presses) applies GUI `0x08`
  (`setting:0x6f` = 8).

Variants IV/V are outside the stock I..III namespace but the variant byte is a
full byte and the key stays `0x010V0064`; they are experimental.

### 6.2 Three families appear by name (N=3, Pop / Pale&Light / Key Line)

`Pop Art III`, `Pale&Light III`, `Key Line III` are all drawn by the ART
screen, and the `Key Line III` string is placed in the post-trailer zero area,
which the emulator renders. Only `Pop Art III` is focusable: pressing `right`
the number of times needed to reach the other two and then `ok` still applies
GUI `0x08` (`setting:0x6f` = 8 for all three), because the walk wraps to
Pop Art I at those steps (section 7).

### 6.3 Tone cell and picker per family

Documented break route of `ART_GRADATION_SCP_PATCH.md` section 8.3
(`d1` = validator record 10/12/20):

| GUI | Family | SCP slot 22 | `ok` | One sub-dial step |
|---:|---|---|---|---|
| `0x08` | Pop Art | `0x69` | Gradation editor | `0x69` 1 -> 2, `0x8eb9/0` 0 -> 1 |
| `0x0a` | Pale & Light | `0x69` | Gradation editor | `0x69` 1 -> 2, `0x8eb9/0` 0 -> 1 |
| `0x12` | Key Line | `0x69` | Gradation editor | `0x69` 1 -> 2, `0x8eb9/0` 0 -> 1 |

The Gradation cell/picker is keyed by the cell id `0x69`, so all entries of a
GUI share it.

## 7. The family/subtype getter and the remaining wrap

What is proven about the ART screen's focus value (`object+0xc8`):

* it is `family * 1000 + subtype` (`0x60d49daf`);
* the family number comes from the 15-entry table `0x60fb7dcc`, matched on a
  key returned by a property getter for property `0x117`
  (`0x60d49d51` -> `0x608a8ccf` -> `0x608d57a2` -> `0x602ca6a5` ->
  `0x602cb8f4`);
* the subtype comes from a second property getter whose property id is the
  family number itself (`0x60d49d93`, e.g. property `0x16a`);
* for an extra variant beyond the stock count, property `0x117` returns
  `0x46` (the first family-table entry, Pop Art) while the internal walk
  continues to the next family. That is the wrap: the entry is drawn from the
  name list but the focus value is Pop Art's.

Experiments that did **not** change the wrap (all in OM-Emu):

| Change | Result |
|---|---|
| Fill the terminating pair of the family's `0x60fb7dcc` entry with a third subtype | no change |
| Relocate `0x60fb7dcc` with a 16th family entry | no change |
| Extend the second SCP icon table (`0x611ecf28`/`0x611ed1a4`) | no change |
| Replace/edit records in the six name lists | no change (the walk does not read them) |
| Extend the ART roster `0x611cdeec` and its four `CMP 32,d3` bounds | **works**: the entry count grows and Pop Art's extra variants become focusable |

Pop Art is special only because the wrapped family (`0x46`) is its own, so its
extra variants display the intended value. The walk is not linear over the
33+-row roster array: Pop's extra variants are interleaved with other families
(`P1 P2 P3 S P4 PL1 P5 PL2 ...`), which points at a separate per-family variant
counter that was not located. This is the remaining blocker for focusing
extra variants of non-Pop families and for de-interleaving the walk.

## 8. Known limits / not proven

* **Per-family variant bound.** Extra variants are focusable only in the Pop
  Art family; for the others the focus wraps to Pop Art I (section 7). The ART
  screen still draws their names.
* **Interleaved order.** Pop Art's extra variants are focused between other
  families' rows, not consecutively after Pop Art II.
* **Camera behaviour.** Nothing was flashed.
* **Variant storage and job key.** The variant byte is carried by the ART
  screen state and the key builder (`01 VV MM 00`); no settings id stores it
  (`ART_EMU_PICTURE_MODE.md` section 5). The job-key variant for the new
  entries is inferred from the same mechanism as stock variants, not measured.
* **Parameter identity.** New entries reuse their family's setting id (for
  Pop Art, `0x414`) and have no case in the image parameter switches, so they
  take the stock defaults. Independent curve/colour/matrix/coefficient/register
  tables are not allocated by this tool.
* **Option rows.** `down` from an entry whose value is not in the roster runs
  faults in the option-row builder; stock Instant Film already does this.
* **Name-list consumers.** Lists 0/2/3 have no located pointer; their relocated
  copies are not proven to be consumed.
* **SCP text rows** for values 4.. are placeholders mapped to SID `0x47`
  ("Auto"), not measured semantics.

## 9. Files

* `tools/patch_art_menu_add.py` - the patch tool (standalone; composes
  `tools/patch_art_gradation_scp.py` for the Gradation cell/picker).
* `docs/ART_MENU_ADD.md` - this document.

Lab packs and scripts were kept in `/tmp` only.
