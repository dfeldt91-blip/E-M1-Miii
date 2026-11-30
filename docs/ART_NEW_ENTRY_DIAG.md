# New-entry Art Filter visibility diagnostic (versions 0x1808, 0x1809, 0x1900)

This build answers one narrow question: **can a genuinely new named Art Filter
row be made visible alongside the stock entries?**

Versions `0x1808` and `0x1809` were user-flashed and produced no visible new
entry. Static review after those failures found three hidden GUI tables that
the earlier builds never extended:

* a 1-based index-to-SID enumerator with a hard-coded bound of 47;
* a 32-entry Art value enumerator with three `CMP 32` loop bounds;
* a 37-entry setting-to-SCP map with one `CMP 37` bound.

Version `0x1900` adds all three and has not been camera-tested.

It is a diagnostic, not a finished look pack. It is built only from the official
firmware:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

Build:

```sh
# flashed diagnostics
python3 tools/patch_art_new_entry.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_NewEntryDiag.BIN --version 0x1808
python3 tools/patch_art_new_entry.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_NewEntryDiag_v2.BIN --version 0x1809

# current, unflashed rebuild with all hidden tables extended
python3 tools/patch_art_new_entry.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_NewEntryDiag_v3.BIN --version 0x1900

python3 tools/olyfw.py info E1399999_NewEntryDiag_v3.BIN
python3 tools/olyfw.py verify E1399999_NewEntryDiag_v3.BIN
```

Firmware files are gitignored. Nothing here flashes the camera; the user must
make that decision explicitly.

## Output identity

| File | Version | SHA-256 | Camera status |
|---|---:|---|---|
| `E1399999_NewEntryDiag.BIN` | `0x1808` | `2fac1b7dae89cfaff18a91b01d801e51f0b3d590de2dab9b9e30d2a9d79982a9` | user-flashed; no visible new entry |
| `E1399999_NewEntryDiag_v2.BIN` | `0x1809` | `32e198e25a91daaa74dd9e00fd1b223e49827dc89b87968d8b73cf4d96cd3ec4` | user-flashed; no visible new entry |
| `E1399999_NewEntryDiag_v3.BIN` | `0x1900` | `2205ab621b1bd43c215efea177b01bb9d0e46fe170253efbba0463030e424fa8` | built and verified; not flashed |

All six block checksums are OK for every build. `olyfw.py verify` round-trips
byte-for-byte, and independent rebuilds from official 1.6 produce identical
SHA-256 values. Version `0x1900` is intentional: the camera version screen shows
the major version and one hexadecimal digit, so this build appears as `1.9` and
is distinguishable from the two earlier `1.8` builds. Hexadecimal letters work
too: the later repurpose proof `0x1a00` displayed as `1.A`.

## What was added

Exactly one new row is appended after the 32 stock names:

| Field | Value |
|---|---|
| UI name | `NEW ENTRY` |
| Language sid | `0xf1f` |
| Setting value | `0x0005a001` |
| Picture Mode value | `0x00000902` |
| SCP value | `0x00020009` |
| Variant | II |
| Internal filter code | `0x65` (Soft Focus slot) |
| Job key | `0x01020065` |
| Chain | primary `0x6038497a` |
| Curve handler | `0x603df36e` (Bleach Bypass I curve) |
| Icon ids | small/large `0x1158`, large SCP `0x1132` |
| Hidden SID index | 48, bound raised `47 -> 48` |
| Hidden Art record | `{0x45, 0x0160, 0x45, 0x0005a001}` |
| Hidden setting map record | `{0x00090160, 0x4e0045, 0x45, 0x0005a001}` |
| Diagnostic setting id | `0x160`, reusing the Soft Focus SCP pair/family index |

The Soft Focus II job key was unused in stock firmware, so this does not rename
or overwrite a visible stock entry. The new row reuses a proven primary chain and
a known monochrome curve. It deliberately uses variant II, avoiding the
variant-III secondary-range byte changed by the earlier four-clone v3 build.

The look is intentionally simple: the diagnostic is about **menu/SCP
visibility**, not about evaluating a final filter.

## Difference from earlier builds

`tools/patch_art_clones.py` v3 patched the six name lists, the three Live Control
Picture Mode lists, the normal Picture Mode list, the first SCP icon pair, and
one SCP text list. It did not patch several parallel SCP/Live-Control resources
that carry the same stock Art values.

This diagnostic keeps the v3 insertion logic but adds exactly one row to the
previously missed resources. After the `0x1808` camera result, static review also
found that the inherited v3 code wrote a **type-3/icon** record into the normal
Picture Mode list, whose stock rows are **type-4/text** records. `0x1809` fixes
that one record to `{value=0x902, type=4, sid=0xf1f, cond=base}`; no other
lookup changed.

| Resource | Stock address | Role |
|---|---:|---|
| Second SCP small icons | `0x611ecf28` | 53 rows, count `0x35` |
| Second SCP large icons | `0x611ed1a4` | 53 rows, count `0x35` |
| SCP help/label list | `0x611ec244` | 68 rows, count `0x44` |
| SCP label list | `0x611ecc28` | 64 rows, count `0x40` |
| SCP label list | `0x611ed420` | 42 rows, count `0x2a` |
| Live Control small icons | `0x611fb39c` | 75 rows, count `0x4b` |
| Live Control large icons | `0x611fb738` | 75 rows, count `0x4b` |

Descriptors/counts updated in `0x1809` (the `0x1808` addresses differed only
because of the record-format fix and the resulting relocation):

| Descriptor | New value in `0x1809` |
|---|---|
| `0x611efc08` / `0x611efc14` / `0x611efc18` | second SCP icon list `0x612dee20` / `0x612df0a8`, count `0x36` |
| `0x611ef13c`, `0x611ef1a4` | text list `0x612df330`, count `0x45` |
| `0x611ef2a8` | text list `0x612df66c`, count `0x41` |
| `0x611efc34` | text list `0x612df978`, count `0x2b` |
| `0x611fe03c` | Live Control value `0x6f`, count `0x4c`, lists `0x612dfb7c` / `0x612dff0c` |
| `0x6129f83c` | normal Picture Mode count `0x41`, appended text row at `0x612de6f8` |

After both `1.8` tests failed, static analysis found three more hidden
resources. `0x1900` changes them as follows:

| Hidden resource | Stock | `0x1900` |
|---|---|---|
| SID enumerator | `0x61067a6c`, bound `47` (`CMP 47,d0` at `0x60d78d80`) | SID `0xf1f` at index 48, bound `48` |
| Art value enumerator | `0x611cdeec`, 32 records, three `CMP 32` sites | relocated to `0x612e029c`, 33 records, `CMP 33` at `0x60dfbcdb`, `0x60dfbe7c`, `0x60dfc0e9` |
| Setting->SCP map | `0x611c22b8`, 37 records, `CMP 37` at `0x60deb8b5` | relocated to `0x612e04ac`, 38 records, `CMP 38` |

All seven immediate base references to `0x611cdeec` and all nine to
`0x611c22b8` were rebased; no stale reference remains. The new setting id
`0x160` was chosen because it was absent from the stock hidden Art enumerator,
but later static review proved it is **not** free: the setting-name table at
`0x45f44b70` names it `MODE_COLORTONE_DAYDREAM_ONOFF`, and the validator record
at `0x604dcdf4` gives it the normal `[0,1]` list at `0x604d9570`. It belongs to
the legacy Pale & Light family. Reusing the Soft Focus SCP pair and family
index is therefore an **inferred** diagnostic choice: it aliases the new entry
with the Soft Focus GUI family and is not a finished independent setting.

The `0x6f` change here only extends GUI/Live-Control option lists; it is **not**
the picture-mode validator experiment from `PICTURE_MODE_PATCH.md`. That earlier
camera result showed validator/menu-list membership does not drive the visible
menus or SCP, so this diagnostic does not rely on it as the fix.

## Static verification performed

* Official input SHA-256 and all six input block checksums verified.
* Dispatch self-check: 236 keys compared; exactly one new key changed; every
  stock key unchanged.
* All six name-list copies contain 32 stock rows immediately followed by the
  one new row, with each row's `cond` pointer rebased to its new list.
* Composite name count is `0x21` (was `0x20`).
* Picture Mode descriptor count is `0x37` (was `0x36`).
* Normal Picture Mode count word is `0x00410000` (was `0x00400000`).
* In `0x1809` the appended normal-PM row is type 4 with sid `0xf1f`; in the
  flashed `0x1808` it was mistakenly type 3 with icon id `0x1158`.
* First SCP icon count is 55 (was 54); second SCP icon count is 54 (was 53);
  selection-map bound is `0x2b` (was `0x2a`).
* Every extra list above has its stock rows plus one appended row, and the
  descriptor count was raised by one.
* English sid `0xf1f` resolves to `NEW ENTRY`.
* Hidden SID enumerator index 48 is `0xf1f` and its bound immediate is `0x30`.
* Hidden Art enumerator has 33 records; the appended record is
  `{0x45, 0x0160, 0x45, 0x0005a001}` and all three loop bounds are 33.
* Setting->SCP map has 38 records; the appended record is
  `{0x00090160, 0x4e0045, 0x45, 0x0005a001}` and its bound is 38.
* All hidden-table immediates were rebased; no stale reference remains.
* No aligned pointer in expanded blob B still references any relocated old list.
* Output SHA-256 is deterministic across independent rebuilds.

## Camera results

### `0x1808`

The user flashed `E1399999_NewEntryDiag.BIN` and reported: **“Nothing shows.”**
No confirmation was given for the boot version, stock Art Filter presence,
which picker/menu was checked, capture, or playback. The negative result is
therefore recorded as reported, not as a fully controlled test.

### `0x1809`

The user flashed the corrected `E1399999_NewEntryDiag_v2.BIN` and reported:
**“Nothing.”** This is recorded as no visible `NEW ENTRY` with no reported
boot/capture fault. The user later confirmed the camera boots as version
**`1.8`**. The version screen shows the major version plus only one hexadecimal
digit, so `0x1808` and `0x1809` are indistinguishable there.

The user checked three places and saw no new entry:

* the SCP menu;
* the main-menu profile/picture-mode selection;
* the screen where picture profiles/filters can be disabled.

The user also confirmed that all stock Art Filters are present, so the build did
not replace or remove stock entries. Capture/playback on a stock filter remains
unconfirmed.

### `0x1900`

The user flashed `E1399999_NewEntryDiag_v3.BIN` and reported: **“Nothing new.”**
This is recorded as no visible `NEW ENTRY`. Boot version, stock-filter presence,
and capture/playback were not separately confirmed for this build; no fault was
reported.

## Current conclusion

Three negative tests now rule out every table fixed so far as a sufficient
explanation. Version `0x1900` extended:

* every known name/SCP/Live-Control list;
* the normal Picture Mode record format;
* the hidden SID enumerator;
* the hidden Art value enumerator;
* the hidden setting-to-SCP map.

`NEW ENTRY` is still invisible. The remaining blocker is therefore not any of
these counted tables. A later static trace found three further proven gates and
one dead-code trap:

### PROVEN: first bridge to the generated row

Scanner `0x602c482b` (file `0x2a380b`) matches `{get(0x9481), get(0x44c1)}`
against `{+0,+1}` of 31 × 24-byte rows based at `0x60468b2c`. Its bound byte
is at `0x602c48b8` (file `0x2a3898`):

```text
old: af 1f    ; 31 rows
```

Stock rows include:

```text
0x60468b44: 64 02 00 00 11 d2 00 00 01 ff ff 00 e1 f5 00 00 00 00 00 00 00 00 00 00
0x60468b5c: 65 00 00 00 21 d2 00 00 00 ff ff 00 d1 44 00 00 01 00 00 00 00 00 00 00
```

There is no `65 01` or `65 02` row. With `get(0x9481)=0x65` and
`get(0x44c1)=2`, no row matches, so this is the first blocker. It is **not
sufficient by itself**: the hidden existence table below is also needed.

The key builder requires generated row `+0 = 0x65` and `+11 = 2`; the latter
feeds snapshot `+0x68c8`, which becomes the `VV` byte in `0x01020065`. The
inferred 24-byte target row is:

```text
65 02 00 00 21 d2 01 00 01 ff ff 02 e1 f5 00 00 01 00 00 00 00 00 00 00
```

The table abuts the next resource at `0x60468e14`, so a row cannot simply be
appended in place. Any build must relocate all 31 rows and rebase the immediate
at `0x602c4875` (file `0x2a3855`, stock `fc d2 2c 8b 46 60`) and the bound at
`0x602c48b8`.

### PROVEN: hidden existence table

Loop `0x6147fdef` reads `{u16 setting id, u16 kind}` records from `0x6158bf30`
(file `0x156af10`), 39 records, with the bound at `0x6147fe56` (file
`0x145ee36`):

```text
old: af 27    ; 39 records
needed companion for {0xd221,0}: 21 d2 01 00
```

This table also abuts other data, so it needs relocation plus rebasing
`0x6147fe35` (file `0x145ee15`, stock `fc d0 30 bf 58 61`) and raising the
bound to `0x28`. No free destination is proven safe yet.

### PROVEN: `0x902` is dead code in stock 1.6

The only code comparing PM value `0x902` is in handler `0x603e3e6c`, where
`0x901` returns index 31 and `0x902` returns index 32. Its only data slot is
`0x6053ea9c` (file `0x51da7c`):

```text
01 00 00 00 6c 3e 3e 60
```

The dispatcher `0x603e3d98` accepts only keys `0x0101006c..0x0102007b`, so
key `1` cannot reach that handler. The live fallback dispatch also has no
`0x902` entry. Therefore diagnostic PM value `0x00000902` has **no proven live
path** to Art row index 32; this explains why extending UI lists did not make
`NEW ENTRY` visible.

The final writer itself is not the blocker: key `0x01020065` is present at
`0x6053b890` (file `0x51a870`) as `65 00 02 01 10 89 3d 60` and is accepted by
its hash dispatch.

### Still INFERRED / untested

For the target key, static code implies but does not prove at runtime:

* `get(0xd191) == 1` — otherwise scanner `0x602c482b` is not called;
* `get(0x9481) == 0x65`;
* `get(0x44c1) == 2`;
* `get(0x8119) == 0xd221` if the SID/fallback gate is to use `0xd221`;
* hidden table record `{0xd221,1}` is actually consumed by the enable/disable
  listing path.

No further firmware should be built until one of those produces a concrete
missing record or bound.

If this build is repeated, please confirm the boot version (`1.9` expected) and
whether capture/playback work on a stock filter.
