# i-Finish → Monochrome II, v8 unique-ID route (version `0x2300` / displayed `2.3`)

This is a **camera-tested partial success but unsafe**. It was generated and
statically verified, then flashed by the user. It repurposes the existing
visible i-Finish slot (GUI value 7); it does not add a new Art Filter entry and
does not touch any Art Filter chain or dispatch table.

```text
input   OLY_E_139_1600_0000_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v8.BIN
sha256  fc2ca7e43a8995a43d2a1fba73db942ec5685b63c20b598ecb647d26614fdd46
version 0x2300 (expected camera display 2.3)
```

## Status

**Camera-tested: PARTIAL SUCCESS BUT UNSAFE (cross-talk).** The user reported:

> The cell now shows the correct setting when I change it (Contrast shows on
> the cell as -1 if I set it to -1 for example.) The gradation now works.
> Ifinish strength is back to the original three options high,standard,low.
> Contrast works.
>
> in the picture profile main menu for monochrome II, the monochrome settings
> show. The Monochrome Color option has three blank options.
>
> Color Filter shows a -2 to 2 scale.
>
> No effect on image.

The user then clarified that `No effect on image` applied to Color Filter, and
later reported:

> Monochrome color effect has no effect. Still reverts to monochrome II.
> Playback and capture fine
>
> Shows as monochrome

This camera-proves that the unique-ID route fixed the main v5/v6/v7 setting
failures: Contrast is effective and its SCP cell display follows the selected
value, and Gradation functions. The Monotone setting rows now appear in the
Monochrome II main-menu/SCP panel. The strength cell is back to the original
i-Finish High/Standard/Low options rather than the v5/v6/v7 Monotone
colour-filter list. Capture and playback are reported fine.

Two UI cells remain inert:

* **Monochrome Color has three blank options and no image effect.** Statically,
  that is the i-Finish `0x12a` cell copied from stock Monotone `0x81` / string
  `0x24a`.
* **Color Filter shows a `-2…+2` scale and has no image effect.** Statically,
  that is the i-Finish `0x129` cell copied from stock Monotone `0x80` / string
  `0x249`. Stock Monotone uses a None/Yellow/Orange/Red/Green filter list.

**Critical failure:** `Still reverts to monochrome II` is recorded as the same
v2/v7 cross-talk symptom — the original Monochrome/Monotone profile reverts to
the repurposed i-Finish slot. If that is what the user meant, v8 is unsafe
despite the Contrast/Gradation success. Please correct the record if “reverts”
meant something else.

EXIF was reported as **Monochrome**, which matches the decoded numeric path and
is expected for this build. Do not treat v8 as a full conversion because the
cross-talk failure remains. The user does all flashing; restore official 1.6
before any further camera work.

**EXIF is deliberately not patched.** The EXIF picture mode is numeric TIFF tag
`0x0520 PictureMode`, not the GUI string `Monochrome II`. The repurposed slot
receives value `0x100`, which readers display as `Monochrome`; v1/v3/v4/v5/v6/v7
showed the same result, and v8 was now reported as `Monochrome`. No conservative
literal `Monochrome II` EXIF patch exists in the decoded path. See
[EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md).

## Why v8 exists

v5/v6/v7 retargeted GUI 7's live cells to the stock Monotone setting IDs. The
user camera-tested v7 and reported:

> Changing the SCP options makes changes to the options under the original
> Monochrome picture profile in the main menu.
>
> No effect on image.

That proves the shared setting-ID route is unsafe: Monochrome II and stock
Monotone write the same stored values. v8 instead keeps the **unique i-Finish
setting IDs** and gives those IDs Monotone definitions.

Role mapping, taken from the v5/v6/v7 option-list behaviour:

| i-Finish ID | Stock Monotone definition copied | Descriptor role |
|---:|---:|---|
| `0x127` | `0x7e` | Contrast (`0x5b`) |
| `0x128` | `0x7f` | Sharpness (`0x100`) |
| `0x129` | `0x80` | Color / B/W Filter (`0x249`) |
| `0x136` | `0x13b` | Gradation (`0x248`) |
| `0x12a` | `0x81` | Monochrome Color (`0x24a`) |

All five live GUI-ID tables remain byte-identical to stock, so the settings are
not shared with stock Monotone.

## Exact changes

Builder: `tools/patch_ifinish_full_mono_v8.py`

### 1. Main code block: stock Monotone rendering engine

Setting `0x6f` validator, GUI value list `0x604ae834`, entry array
`0x604bc4f4`:

```text
index 0 stock: 07 00 00 00 00 00 00 00 ...
index 5 stock: 05 00 00 00 01 00 00 00 ...
index 0 v8:    05 00 00 00 01 00 00 00 ...
```

Camera-proven in v1: the slot renders monochrome with no crash on entering the
menu/SCP.

### 2. Blob B: Picture Mode menus

Unchanged from v1/v3/v4/v5/v6/v7. Menu descriptors `0x611af718`,
`0x61206bc8`, `0x6128837c`. GUI value 7 is moved immediately after stock
Monotone (GUI value 3), row type changes from icon `3` to text `4`, and its
string ID changes from `0x19c4` to `0x091`.

### 3. Blob B: GUI-7 parameter descriptor

Unchanged from v4/v6/v7. Runtime address `0x611c1fc8`:

```text
record 0x611c1fc4:
  stock: 07 00 00 00 45 00 00 00 00 00 00 00
  v8:    07 00 00 00 46 00 00 00 00 00 00 00
```

This selects the stock Monotone value list `0x5d6…0x5e4` (15 entries) instead
of the i-Finish list `0x66f…0x675` (7 entries).

### 4. Blob B: SCP descriptor fields, IDs preserved

For each of the three SCP copies, each i-Finish cell receives the Monotone
cell's fields (labels, pointers, display metadata) but keeps its own u32
setting ID. Destinations/sources:

| Copy | i-Finish group | Monotone source |
|---|---|---|
| 1 | `0x611bb618` | `0x611bb90c` |
| 2 | `0x61270e44` | `0x61271138` |
| 3 | `0x6127f530` | `0x6127f824` |

Cell mapping is by role, not array position, as in the table above.

### 5. Blob B: setting-definition records

These records are keyed by the i-Finish setting IDs, which no other picture
mode uses.

#### `map1` value-list IDs

| Address | Stock | v8 |
|---|---:|---:|
| `0x61192f38` | `0x971d` | `0x7fff` |
| `0x61192f44` | `0xf867` | `0x7fff` |
| `0x61192f50` | `0xf868` | `0x9403` |
| `0x61192f54` | `0xf869` | `0x9404` |
| `0x61192fb0` | `0xf832` | `0xf82d` |

#### `defs2` value/count records

| Address | Setting | Stock value/count | v8 value/count |
|---|---:|---:|---:|
| `0x6119d940` | `0x127` | `0x04eb` / 8 | `0x1b01` / 14 |
| `0x6119d958` | `0x128` | `0x05c6` / 8 | `0x1b02` / 14 |
| `0x6119d7f0` | `0x129` | `0x0031` / 8 | `0x1b03` / 14 |
| `0x6119d808` | `0x12a` | `0x0030` / 8 | `0x0039` / 14 |

#### alternate definition

| Address | Setting | Stock value | v8 value |
|---|---:|---:|---:|
| `0x6119ca64` | `0x136` | `0x0459` | `0x045e` |

### 6. Block 1: English labels

| String ID | Stock | Patched |
|---:|---|---|
| `0x091` | `i-Enhance` | `Monochrome II` |
| `0x252` | `@A015@i-Enhance` | `@A015@Monochrome II` |
| `0xca9` | `@A089@i-Enhance` | `@A089@Monochrome II` |

Other language sections are unchanged; camera language must be English.

### Deliberately NOT included

* v5/v6/v7 live GUI-ID retarget to stock Monotone IDs — camera-disproved
  cross-talk.
* v7 snapshot variant immediates — camera-disproved.
* v1's preset-SCP list rewrite at `0x611c9a26`.
* v1's custom-setting pointer swap at `0x611c9ac8` / `0x611c9acc`.
* v2's GUI-7 setting-ID retarget `0x157 → 0x15c`.
* any EXIF string patch or numeric `PictureMode` override.
* any Art Filter chain, curve, dispatch or code-injection patch.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v8.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v8.BIN \
  --version 0x2300 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v8.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v8.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild has the same SHA-256 `fc2ca7…fdd46`.
* Block 0 head/tail version words are both `0x2300`.
* Decompressed blob B differs from stock in exactly **139 bytes**.
* Block 1 differs in 60 bytes (three renamed strings plus pointer updates).
* Blocks 2–5 are byte-identical to stock.
* All five live GUI-ID tables remain stock i-Finish IDs.
* Both v7 variant immediates remain stock `80 02`.
* Failed/disproved patches remain byte-identical to stock:
  `0x611c9a26`, `0x611c9ac8`, `0x611c9acc`, and `0x611c22b8`.

## PROVEN vs INFERRED

**PROVEN:**

* Official 1.6 input checksums and model/flags.
* All addresses, stock bytes, descriptor contents, map1/defs2 records and
  version words above.
* Output checksums, deterministic rebuild and exact decompressed byte diff.
* Camera-proven from earlier builds: monochrome rendering, `Monochrome II`
  label, hexadecimal version letters, stable menu/SCP entry and stable
  capture/playback for the validator/label/descriptor-group changes.
* Camera-proven from v5/v6/v7: the shared Monotone setting IDs cause cross-talk
  with stock Monotone.
* Camera-proven for v8: Contrast changes the image and its SCP cell now shows
  the selected value (`-1` when set to `-1`); Gradation functions; the strength
  cell offers the original i-Finish High/Standard/Low options; the Monotone
  setting rows appear in the Monochrome II main-menu/SCP panel; Color Filter
  displays a `-2…+2` scale and has no image effect; Monochrome Color has no
  image effect; capture and playback are fine; the original Monochrome profile
  still reverts to Monochrome II (cross-talk); EXIF displays `Monochrome`.
* Static-proven in [EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md):
  EXIF `PictureMode` is numeric tag `0x0520`, and key `5` writes `0x100`
  (`Monochrome`).

**STATIC-PROVEN for this build:**

* The unique i-Finish setting IDs are present in every live-cell table.
* The Monotone-derived definitions are attached to those unique IDs.
* Stock Monotone's own IDs and definitions are byte-identical to stock.

**CAMERA-CONFIRMED FAILURES/NON-GOALS:**

* The strength cell is still i-Finish-specific High/Standard/Low; it did not
  become a stock Monotone strength option.
* Monochrome Color (`0x12a` cell, from Monotone `0x81`) shows three blank
  options and has no image effect.
* Color Filter (`0x129` cell, from Monotone `0x80`) shows a `-2…+2` scale
  instead of stock Monotone's filter list and has no image effect.
* Cross-talk persists: the original Monochrome profile still reverts to
  Monochrome II. This makes v8 unsafe despite the setting fixes.

**INFERRED / NOT CAMERA-PROVEN:**

* That Saturation / None-Yellow-Orange-Red-Green is effective. The displayed
  Color Filter control is a `-2…+2` scale and was reported to have no image
  effect.
* That the SCP cell labels become all stock Monotone labels. Contrast display is
  confirmed; the other cells were not individually reported, and Monochrome
  Color and Color Filter are visibly wrong.
* That the blank Monochrome Color rows or the `-2…+2` Color Filter scale match
  stock Monotone. Stock Monotone's own option lists were not compared before
  the revert was reported.

**UNRESOLVED:**

* Whether any unrelated EXIF branch can emit a literal profile-name string.
  None was found in the decoded `PictureMode` path; see
  [EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md).
* The precise GUI-7 → descriptor-key `4`/`9` selector bridge inside
  `0x60deaadf`.

## Camera criteria and reported result

1. Restore official 1.6 first — done before the test.
2. Flash `E1399999_IFinishFullMono_v8.BIN` — done by the user.
3. Camera boots normally; no restart on entering Art Filter/Picture Mode or its SCP — not explicitly reported; no failure reported.
4. The i-Finish position is labelled `Monochrome II`, immediately after stock
   Monotone — previously camera-proven; not re-reported. The Monochrome
   settings now show in its main-menu/SCP panel — **YES**. Stock Monotone still
   present and unchanged — **NO**, it still reverts to Monochrome II.
5. Contrast changes in the SCP cell — **YES**, shows `-1` when set to `-1`.
6. Saturation / Color Filter changes the image — **NO**; the UI shows a
   `-2…+2` scale rather than the stock filter list.
7. Gradation functions — **YES**.
8. Strength/effect cell label and options — original i-Finish
   **High/Standard/Low**; not stock Monotone values.
9. **Critical:** stock Monotone's own SCP and options unchanged — **FAIL**;
   the original Monochrome profile still reverts to Monochrome II.
10. Capture and playback work normally; no live-view or gallery corruption —
    **YES**, reported fine.
11. EXIF picture profile — **YES**, reported as `Monochrome`; this is the
    expected numeric-path result and does not invalidate the settings test.
12. Monochrome Color option list — **three blank options**; **no image effect**;
    not equivalent to stock Monotone.

If any restart, freeze, failed save, cross-talk or gallery corruption occurs,
stop and restore official 1.6 through the card updater.

## Follow-up v9: swap the two GUI values in the `0x6f` alt list

The remaining failure is now strongly localized. `patch_validator()` copied stock
Monotone's validator record into index 0, so indices 0 and 5 both contain
pipeline `5`:

```text
stock: index 0 = pipeline 7 / GUI 7 (i-Finish)
       index 5 = pipeline 5 / GUI 3 (Monotone)

v8:    index 0 = pipeline 5 / GUI 7 (Monochrome II)
       index 5 = pipeline 5 / GUI 3 (Monotone)
```

At the time, the camera result — original Monotone reverting to Monochrome II —
was consistent with a reverse lookup selecting the **first** index with pipeline
`5`, which is now index 0 / GUI 7. The instruction was not isolated then, so
this cause was **INFERRED**. It was statically decoded later; see
[IFINISH_FULL_MONO_V10.md](IFINISH_FULL_MONO_V10.md).

A minimal data-only v9 candidate would keep every v8 patch and change only the
GUI values in the alt list `0x604ae834`:

```text
index 0: GUI 7 -> GUI 3
index 5: GUI 3 -> GUI 7
```

That makes the first pipeline-`5` record map to GUI 3 / stock Monotone, while
GUI 7 still selects a pipeline-`5` record and keeps the unique i-Finish setting
IDs. Expected result: v8's Contrast/Gradation fixes remain, but stock Monotone
no longer reverts. EXIF should remain `Monochrome`, and the inert Monochrome
Color / Color Filter cells are unchanged.

This candidate was subsequently built as
[v9](IFINISH_FULL_MONO_V9.md) and camera-tested. It kept the settings working
but reversed the cross-talk direction: the revert changed from Monochrome II to
Monochrome rather than disappearing. The user also confirmed that stock
Monochrome behaved exactly like stock under v9. A later static decode of the
validator-to-GUI lookup produced [v10](IFINISH_FULL_MONO_V10.md), which keeps
the i-Finish filter at `0` rather than swapping the ALT list. v10 was
camera-tested with the main criteria passing. Restore official 1.6 before any
further test; the user does all flashing.
