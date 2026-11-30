# i-Finish → Monochrome II, v9 alt-list GUI swap (version `0x2400` / displayed `2.4`)

This is a **camera-tested partial result**. It is v8 plus one conservative
data-table change. It was generated, statically verified, and flashed by the
user. The settings result is good, but the cross-talk did not disappear: it
reversed direction. Restore official 1.6 before any further test; the user does
all flashing.

```text
input   OLY_E_139_1600_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v9.BIN
sha256  4312244794200cf2a262c29bf3e3fd79b7ec37aa33427252d20612e68f242fac
version 0x2400 (expected camera display 2.4)
```

## Status

**Camera-tested: settings good, cross-talk reversed.** The user reported:

> Now it reverts to Monochrome. All those settings work as they should.

This is recorded as meaning: the v8 symptom is gone, but Monochrome II now
reverts to stock Monochrome/Monotone instead of stock Monotone reverting to
Monochrome II. The user later clarified: **“Stock monochrome behaved exactly
like stock.”** Stock Monotone is therefore recorded as stable under v9; only
Monochrome II reverts.

“All those settings work as they should” is recorded as confirming the v8
setting fixes collectively. The exact cell-by-cell list was not restated.

Not re-reported for v9: capture/playback, EXIF, and whether the formerly inert
Monochrome Color / Color Filter cells changed.

## Why v9 exists

v8 was a camera-tested **partial success but unsafe**: Contrast and Gradation
worked, capture/playback and EXIF were fine, but the original Monochrome profile
still reverted to Monochrome II. See
[IFINISH_FULL_MONO_V8.md](IFINISH_FULL_MONO_V8.md).

v8's `patch_validator()` copies stock Monotone's validator record into index 0:

```text
stock: index 0 = pipeline 7 / GUI 7 (i-Finish)
       index 5 = pipeline 5 / GUI 3 (Monotone)

v8:    index 0 = pipeline 5 / GUI 7 (Monochrome II)
       index 5 = pipeline 5 / GUI 3 (Monotone)
```

The camera result is consistent with a reverse lookup selecting the **first**
pipeline-`5` record, which is now index 0 / GUI 7. v9 swaps only the two GUI
values in the `0x6f` alt list, leaving every validator record untouched:

```text
index 0: GUI 7 -> GUI 3
index 5: GUI 3 -> GUI 7
```

At the time v9 was built, the reverse-lookup instruction was not isolated; the
v8/v9 camera pair supported a first-match model but the instruction was
**INFERRED**. It was statically decoded later; see
[IFINISH_FULL_MONO_V10.md](IFINISH_FULL_MONO_V10.md).

## Exact change versus v8

Builder: `tools/patch_ifinish_full_mono_v9.py`

Everything in [IFINISH_FULL_MONO_V8.md](IFINISH_FULL_MONO_V8.md) is inherited
unchanged. The only additional decompression-level edits are:

| Runtime address | Alt-list index | Stock / v8 | v9 |
|---:|---:|---:|---:|
| `0x604ae834` | 0 | `07 00 00 00` | `03 00 00 00` |
| `0x604ae848` | 5 | `03 00 00 00` | `07 00 00 00` |

At the byte level this is **two bytes** in block 0's plain image: `07 → 03` and
`03 → 07`. No validator record, live-cell table, descriptor group, SCP field,
map1/defs2 record, language string, EXIF data or code path was changed relative
to v8.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v9.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v9.BIN \
  --version 0x2400 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v9.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v9.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild produced the same SHA-256 `431224…42fac`.
* Block 0 head/tail version words are both `0x2400`.
* Decompressed v8 → v9 diff is exactly two entries:
  `0x604ae834 = 03` and `0x604ae848 = 07`.
* Stock → v9 exact changed bytes: block 0 (expanded) has 143 bytes, block 1 has
  60 bytes, blocks 2–5 are byte-identical to stock.

## PROVEN vs INFERRED

**PROVEN:**

* Official 1.6 input checksums and model/flags.
* All addresses, stock bytes, validator records, alt-list values and version
  words above.
* Output checksums, deterministic rebuild and exact decompressed byte diff.
* v8 camera results: Contrast and Gradation work, SCP cell tracks Contrast,
  capture/playback and EXIF are fine, but stock Monotone reverts to
  Monochrome II.
* v9 camera result: the settings work as they should, but the revert changed
  direction to Monochrome instead of disappearing. The user also confirmed that
  stock Monochrome behaved exactly like stock.
* Static-proven in [EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md):
  EXIF `PictureMode` is numeric tag `0x0520`, and the repurposed slot writes
  `0x100` (`Monochrome`).

**STATIC-PROVEN for this build:**

* The only decompression-level difference from v8 is the two alt-list bytes.
* Validator records remain exactly as v8: both indices 0 and 5 are the full
  compound `{5,1}`.
* Live GUI-ID cell tables remain stock i-Finish IDs; no shared setting-ID route
  was reintroduced.

**INFERRED / NOT CAMERA-PROVEN:**

* That the two inert Monochrome Color / Color Filter cells remain unchanged.
  No code or definition touching them was modified.

**LATER STATIC RESULT (supersedes the earlier inference):**

* The reverse conversion is `0x602dc296` → `0x602dc042` → `0x602dc102` →
  `0x602dc074` → `0x60024080`. It memcmps the full 64-byte validator compound
  and returns `ALT[first_match]`. This is now statically proven; see
  [IFINISH_FULL_MONO_V10.md](IFINISH_FULL_MONO_V10.md).

**FOLLOW-UP:** v10 used that decode and was camera-tested with the main criteria
passing; v9's remaining Monochrome II revert is recorded there.

**UNRESOLVED:**

* A literal `Monochrome II` EXIF value. No EXIF patch is included.

## Camera criteria and reported result

1. Restore official 1.6 first — assumed done by the user before the test.
2. Flash `E1399999_IFinishFullMono_v9.BIN` — done by the user.
3. Camera boots normally; no restart on entering Art Filter/Picture Mode or
   its SCP — not explicitly reported; no failure reported.
4. **Primary:** original Monotone no longer reverts to Monochrome II — **YES**;
   the user confirmed stock Monochrome behaved exactly like stock. The reported
   revert changed to Monochrome, so this is not a clean pass for Monochrome II.
5. Monochrome II keeps v8's working fixes — **YES**, “all those settings work as
   they should”; exact cell-by-cell list not restated.
6. Capture and playback remain fine — not re-reported for v9.
7. EXIF — not re-reported for v9; `Monochrome` remains expected.
8. Monochrome Color and Color Filter — not re-reported; expected to remain
   inert because no related data changed.

If any restart, freeze, failed save, cross-talk or gallery corruption occurs,
stop and restore official 1.6 through the card updater.
