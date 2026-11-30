# i-Finish → full Monochrome II (version 0x1b00 / displayed `1.B`)

This is the follow-up to [MONO_SLOTS.md](MONO_SLOTS.md). The earlier build made
i-Finish render in monochrome and renamed it, but camera testing showed that
the i-Finish Effect-strength cell still appeared and the original Monochrome
cells did not. This build keeps the proven rendering change and adds the SCP
cell conversion.

It repurposes the existing, visible i-Finish slot. It does **not** add a new
entry and does **not** touch any Art Filter chain or dispatch table. The failed
Art Filter repurpose recipe is therefore not involved.

## Status

**Camera-tested: PARTIAL FAILURE.** The user restored official 1.6 and flashed
this build. They report that i-Finish is now labelled **Monochrome II** and the
image is monochrome, but the SCP still shows **all i-Finish settings**, not just
an Effect-strength row. Therefore:

* PROVEN live: the `0x6f` validator engine copy, the visible label change and
  the monochrome rendering.
* FAILED: the preset-SCP list patch at `0x611c9a26` did not change the settings
  cells shown for GUI value 7.

Do not reflash this build expecting full Monochrome SCP options. Restore
official 1.6 through the card updater before any further camera work.

```text
input   OLY_E_139_1600_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono.BIN
sha256  62a2673896d9ec0414f5510f408bcc0e5cacecc838e4489554191afa320fb6fd
version 0x1b00 (camera should display 1.B)
```

## Exact changes

### 1. Main code block: stock Monotone rendering engine

Setting `0x6f` validator:

| Item | Address / index | Stock | Patched |
|---|---|---|---|
| Validator record | `0x604da7bc` | unchanged | unchanged |
| GUI value list | `0x604ae834` | unchanged | unchanged |
| Entry array | `0x604bc4f4` | unchanged | one entry copied |
| Index 0 (GUI value 7, i-Finish) | `0x604bc4f4 + 0` | `07 00 00 00 …` | copy of index 5: `05 00 00 00 01 00 00 00 …` |
| Index 5 (GUI value 3, stock Monotone) | `0x604bc4f4 + 320` | untouched | untouched |

Index 0 remains GUI value **7** with its own stored settings, but now uses the
stock Monotone pipeline/filter pair `{5,1}`. This is the same rendering change
already confirmed on camera by `tools/patch_mono_slots.py`.

### 2. Blob B: preset SCP cells

The active preset-SCP selector is the 12-byte-record table at `0x611ca080`.
The relevant records are:

```text
0x611ca164: key=2 -> list 0x611c9a26, n=5   (i-Finish)
0x611ca1a0: key=7 -> list 0x611c9a50, n=5   (stock Monotone)
```

The patch rewrites the key-2 list in place; the key-7 list is untouched:

```text
0x611c9a26 (blob B offset 0x55da26):
old: 28 01 27 01 29 01 36 01 2a 01
     => 0x128, 0x127, 0x129, 0x136, 0x12a   (i-Finish cells)
new: 7f 00 7e 00 80 00 81 00 3b 01
     => 0x7f, 0x7e, 0x80, 0x81, 0x13b       (stock Monotone cells)
```

Those five IDs are Sharpness, Contrast, B/W Filter, Monochrome Color and
Gradation. The i-Finish Effect Level cell (`0x12a`) is removed.

### 3. Blob B: Custom-setting selector

A separate table at `0x611c9ac4` has six records
`{u16 value, u16 n, u32 list1, u32 list2}` for values `[7,0,1,2,5,3]`. The
value-7 record is i-Finish; value 3 is stock Monotone. The patch repoints the
value-7 record to the stock Monotone lists:

```text
0x611c9ac8: 0x611c9a60 -> 0x611c9a76
0x611c9acc: 0x611c9a82 -> 0x611c9ab6
```

The Monotone target lists decode as
`0xd3,0xce,0xcd,0xd1,0xd2,0xd0` and `0xd3,0xc9,0xc8,0xca,0xcb,0xcc`.
This gives the repurposed slot the stock Custom Monotone submenu mapping too.

### 4. Blob B: Picture Mode menus

Three menu descriptors are edited: `0x611af718`, `0x61206bc8` and
`0x6128837c`. Each list begins with GUI values
`[7,0,1,2,5,3,6,0x14,0x1c,0x15,…]`. The patched order is
`[0,1,2,5,3,7,6,0x14,0x1c,0x15,…]`, so GUI value 7 is placed immediately
after stock Monotone (GUI value 3). Its row type changes from icon `3` to text
`4`, and its string ID changes from `0x19c4` to `0x091`. Stock Monotone keeps
its own row and string ID.

### 5. Block 1: English labels

All three English `i-Enhance` strings are renamed, not just the two used by
the older build:

| String ID | Stock | Patched |
|---:|---|---|
| `0x091` | `i-Enhance` | `Monochrome II` |
| `0x252` | `@A015@i-Enhance` | `@A015@Monochrome II` |
| `0xca9` | `@A089@i-Enhance` | `@A089@Monochrome II` |

A full scan of the English section after patching finds no string containing
`i-Enhance`. Other language sections are unchanged; camera language must be
English for these labels.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono.BIN \
  --version 0x1b00 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild from official 1.6 to a temporary path has the same
  SHA-256 `62a267…fb6fd`.
* Compressed blob B shrinks from `0x28959c` to `0x28958e`; the tail is padded,
  and decompressing the rebuilt blob reproduces the edited GUI image exactly.
* The decompressed GUI image differs from stock in **56 bytes** only, at the
  three menu lists, the preset-SCP list and the two custom-setting pointers.
* Block 1 differs in 60 bytes (three new string allocations plus pointer
  updates). Blocks 2–5 are byte-identical to stock.
* The main-block validator entry at index 0 is now
  `05 00 00 00 01 00 00 00`; index 5 is still stock Monotone.

## PROVEN vs INFERRED

**PROVEN by static inspection of official 1.6:**

* All stock bytes, record addresses, list contents and pointer xrefs above.
* Pointer `0x611c9a26` has one aligned xref: the key-2 record at `0x611ca164`.
  Pointer `0x611c9a50` has one aligned xref: the key-7 record at `0x611ca1a0`.
  The four custom-setting pointers also each have one aligned xref.
* The decompressed blob round-trips and the final file round-trips.
* `0x1a00` displayed as `1.A` on camera, so `0x1b00` should display as `1.B`.

**PROVEN by earlier camera tests, carried into this build:**

* Copying the Monotone validator entry into GUI value 7 makes the image
  monochrome, and the `Monochrome II` label reaches the menu/SCP.
* Hexadecimal letters are valid in the version field.

**Camera-disproved:**

* The earlier inference that the key-2 list at `0x611c9a26` was the live source
  of the i-Finish SCP cells was wrong. The static table contents were read
  correctly, but rewriting that list did not change the displayed cells.
* Consequently the claim that this build exposes Contrast/Sharpness/B/W Filter/
  Monochrome Color/Gradation in place of i-Finish settings is not valid.

**INFERRED, camera-untested:**

* The custom-setting table record decoding and the effect of its pointer swap
  may still be correct, but it did not produce the requested preset SCP cells.
* Another selector, validator-derived index or cached cell list must supply the
  displayed settings; this is under active trace.

**NOT PROVEN:** capture and playback on this build, and no gallery-corruption
claim is made. The user reported only the label/rendering/SCP-observation.

## Camera test result

The user flashed this build after restoring official 1.6 and reported:

> “Ifinish is now Monochrome II but the settings are still for Ifinish. It is
> monochrome in appearance.”

This confirms the validator/label portion of the patch, but not the SCP-cell
conversion. No crash, freeze or capture failure was reported, but the build
does **not** meet the original request and must not be treated as complete.

The user confirmed that **all i-Finish cells** were still present, not merely
an Effect-strength row. That means the whole i-Finish setting-ID group
`0x127/0x128/0x129/0x12a/0x136` is still being resolved for the slot. The next
static pass is tracing why `0x611c9a26` is not the live source for those cells.

### Selector hypothesis disproved; corrected v2 route

The GUI value and the setting ID are stored in **parallel tables**. The
SCP-list selector at `0x611ca080` was investigated as the fix:

* `0x611ca164`: key `2`, pointer `0x611c9a26`, count 5
* `0x611ca1a0`: key `7`, pointer `0x611c9a50`, count 5

Both lookups (`0x60df46d9` and `0x60df55b8`) are **first-match**. Changing
key 2 to 7 would create duplicate key-7 records and the earlier i-Finish
record would win. Changing key and pointer would still shadow the stock
Monotone record. The camera result also contradicts both key possibilities:

* if key 2 were live, rewriting `0x611c9a26` should have changed the cells;
* if key 7 were live, stock `0x611c9a50` should already have shown Monotone.

So the selector-list hypothesis is **disproved as a fix**.

Correction: `0x604ae850` does **not** contain `0x157`; its stock bytes are
`14 00 00 00` (GUI value 20). Do not patch it.

The corrected lead is the setting-ID path. GUI 7 still resolves to `0x157`
(`MODE_COLORTONE_I_FINISH_ONOFF`), while stock Monotone uses `0x15c`
(`MODE_COLORTONE_MONOCHROME_ONOFF`). The exact records are:

* `0x611cea9c` and `0x611cedbc`: setting ID at `+4`, `0x157 → 0x15c`
* `0x611c22b8`: record 0 low `u16`, `0x0157 → 0x015c`
* `0x604dcd50` and `0x604dcdb4`: the `0x157` and `0x15c` validators are
  identical except for the ID, so no new on/off validator work is needed.

The v1 SCP-list rewrite is reverted in v2. See
[IFINISH_FULL_MONO_V2.md](IFINISH_FULL_MONO_V2.md) and
`tools/patch_ifinish_full_mono_v2.py`. Sufficiency of the three setting-ID
changes remains **INFERRED and camera-untested**.

A later label fingerprint proved the live cell label IDs, and v3 replaces the
per-cell descriptor groups instead of selector lists or setting IDs. See
[IFINISH_FULL_MONO_V3.md](IFINISH_FULL_MONO_V3.md). Both v1 and v2 SCP routes
are superseded by v3.

## Original camera test criteria (for the next build)

1. Restore official 1.6 first. Flash the corrected build and let it boot fully.
2. Version screen reads `1.C` for the v2 build.
3. Camera boots normally; no restart on entering Art Filter/Picture Mode or
   its SCP.
4. The i-Finish position is labelled `Monochrome II`, immediately after stock
   Monotone. Stock Monotone is still present and unchanged.
5. Its SCP shows **no** i-Finish Effect-strength cell, and does show
   Contrast, Sharpness, B/W Filter, Monochrome Color and Gradation.
6. Changing those five settings visibly affects the monochrome result in live
   view and in a saved photo.
7. Capture and playback work normally. No live-view or gallery corruption.
8. No English `i-Enhance` label remains.

If any restart, freeze, failed save or gallery corruption occurs, stop and
restore official 1.6 through the card updater.
