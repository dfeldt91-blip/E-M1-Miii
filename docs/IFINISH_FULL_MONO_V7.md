# i-Finish → Monochrome II, v7 variant-key route (version `0x2200` / displayed `2.2`)

This is a **test build only**. It has been generated and statically verified,
but **not camera-tested**. It repurposes the existing visible i-Finish slot
(GUI value 7); it does not add a new Art Filter entry and does not touch any Art
Filter chain or dispatch table.

```text
input   OLY_E_139_1600_0000_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v7.BIN
sha256  9111304ff9edd8f13ca424f49fbe5288f7deb56769f33f57f0936104b0c6df9e
version 0x2200 (expected camera display 2.2)
```

## Status

**Camera-tested: FAILED.** The user reported:

> Contrast and saturation do not change.
>
> Gradation nonfunctional. Strength values are the sepia/blue/etc. Monochrome
> still reverts to monochrome II (ifinish slot)
>
> one blank menu option under monochrome II with no entries under it. main menu
> options
>
> Changing the SCP options makes changes to the options under the original
> Monochrome picture profile in the main menu.
>
> No effect on image.

Changing the two snapshot variant immediates from `2` to `0` did not make the
patched Monotone settings effective. This camera-disproves the variant-key
hypothesis. More importantly, the last reports confirm **v2-like cross-talk**:
the patched GUI-7 cells share the stock Monotone setting IDs, so changes made in
Monochrome II alter the original Monotone profile and have no independent image
effect. That is a hard failure. Restore official 1.6 before any further camera
work. The user does all flashing. A follow-up candidate,
[IFINISH_FULL_MONO_V8.md](IFINISH_FULL_MONO_V8.md), keeps the unique i-Finish
setting IDs; it was later camera-tested as a partial success (Contrast and
Gradation work) but still unsafe: the original Monochrome profile reverts to
Monochrome II.

**EXIF is deliberately not patched.** v1/v3/v4/v5/v6/v7 wrote `Monochrome`
even after the menu/SCP labels were changed to `Monochrome II`. A later static
trace found the numeric `PictureMode` path and showed why no literal EXIF patch
is available; see [EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md).
This build does not claim to fix EXIF.

## Why v7 exists

The user camera-tested v6 and reported:

> In Monochrome II, Contrast is set to -1 in the SCP cell, and stays -1 in the
> cell when changed. The yellow/red/green/ under Saturation do not do anything.
> Gradation does not function in this build. Ifinish strength is still the
> sepia/blue/etc which do nothing when changed.

Static trace found two duplicated GUI builders that mark GUI 7 as Art variant
`2`, while every other picture mode, including stock Monotone, stores variant
`0`:

```text
0x60e71bd2  MOV (64,a0),d0
0x60e71bd5  CMP 7,d0
0x60e71bd7  BNE +6
0x60e71bd9  MOV 2,d0       ; v7: MOV 0,d0
0x60e71bdb  BRA +3
0x60e71bdd  CLR d0
0x60e71bde  MOVHU d0,(a3)

0x60e7283c  MOV (64,a0),d0
0x60e7283f  CMP 7,d0
0x60e72841  BNE +6
0x60e72843  MOV 2,d0       ; v7: MOV 0,d0
0x60e72845  BRA +3
0x60e72847  CLR d0
0x60e72848  MOVHU d0,(a3)
```

The hypothesis is that the Monotone settings patched into GUI 7 were being
stored/retrieved under Art variant `2`, so the stock Monotone pipeline looked
under variant `0` and saw no changes. v7 changes those two immediates to `0`.

This is a **two-byte immediate edit inside two existing instructions**. No new
code, hook, chain or dispatch table is added.

## Exact changes

Builder: `tools/patch_ifinish_full_mono_v7.py`

v7 includes everything in v6:

1. Stock Monotone validator for the visible i-Finish slot.
2. Three SCP cell descriptor-group copies from stock Monotone.
3. Three Picture Mode menu rows, with GUI 7 moved after Monotone and renamed
   `Monochrome II`.
4. Three English string replacements: `0x091`, `0x252`, `0xca9`.
5. GUI-7 parameter descriptor `0x611c1fc8`: `45 → 46`.
6. Five live GUI-7 cell setting IDs:
   `0x128→0x7f`, `0x127→0x7e`, `0x129→0x80`, `0x136→0x13b`, `0x12a→0x81`.

It additionally changes:

| Runtime site | Stock bytes | v7 bytes | Meaning |
|---|---|---|---|
| `0x60e71bd9` | `80 02` | `80 00` | first snapshot/job variant `2 → 0` for GUI 7 |
| `0x60e72843` | `80 02` | `80 00` | second snapshot/job variant `2 → 0` for GUI 7 |

Only GUI value 7 is affected. GUI 3 / stock Monotone and all other picture modes
take the original `CLR d0` path and are unchanged.

### Deliberately NOT included

* v1's preset-SCP list rewrite at `0x611c9a26` — camera-disproved.
* v1's custom-setting pointer swap at `0x611c9ac8` / `0x611c9acc`.
* v2's GUI-7 setting-ID retarget `0x157 → 0x15c` — camera-disproved (cross-talk).
* any EXIF string patch — source unresolved.
* any Art Filter chain, curve, dispatch or code-injection patch.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v7.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v7.BIN \
  --version 0x2200 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v7.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v7.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild has the same SHA-256 `911130…c6df9e`.
* Block 0 head/tail version words are both `0x2200`.
* Decompressed blob B differs from stock in exactly **180 bytes**:
  v3's 168 bytes + v4's 1 descriptor byte + v5's 9 GUI-ID bytes + 2 variant
  immediates.
* Block 1 differs in 60 bytes (three renamed strings plus pointer updates).
* Blocks 2–5 are byte-identical to stock.
* The only code-block changes are the five-byte validator entry and the two
  one-byte variant immediates.
* Direct v6 → v7 runtime diff is exactly two bytes: `0x60e71bda` and
  `0x60e72844`.
* Failed/disproved patches remain byte-identical to stock:
  `0x611c9a26`, `0x611c9ac8`, `0x611c9acc`, and `0x611c22b8`.
* The large file-level changed-byte count (`1241024`) is from deterministic blob
  recompression, not from new semantic edits.

## PROVEN vs INFERRED

**PROVEN:**

* Official 1.6 input checksums and model/flags.
* All addresses, stock bytes, descriptor contents, parameter lists, GUI-ID table
  contents and variant-key contexts above.
* Output checksums, deterministic rebuild and exact decompressed byte diff.
* Camera-proven from earlier builds: monochrome rendering, `Monochrome II`
  label, hexadecimal version letters, stable menu/SCP entry and stable
  capture/playback for the validator/label/descriptor-group changes.
* Camera-proven from v5: the five GUI-ID tables control the displayed option
  lists.
* Camera-proven from v4: the parameter-list patch alone produces a blank page.
* Camera-proven from v6: combining v4 and v5 did not make the options effective.

**STATIC-PROVEN for this build:**

* Both variant immediates are `0`, and all previously verified v6 edits are
  present.
* GUI 3 / stock Monotone records and all other variant paths are unchanged.
* No failed/disproved early patch was reintroduced.

**CAMERA-DISPROVED by this build:**

* GUI 7 storing variant `0` did **not** make the patched Monotone values
  effective.
* Contrast and Saturation still did not change, Gradation remained nonfunctional,
  and the strength values were still i-Finish sepia/blue.
* Stock Monotone reverted to the repurposed i-Finish slot. This is v2-like
  cross-talk and is a hard failure.
* Changing Monochrome II SCP options changed the original Monotone profile's
  options, confirming the two slots share storage.
* The changes had no independent effect on the image.
* The variant-key route is therefore not the missing link, and the shared
  setting-ID route itself is fundamentally unsafe.

**INFERRED / NOT CAMERA-PROVEN:**

* Whether the cross-talk came from the two variant immediates or was already
  present in v6; v6's report did not explicitly answer that.
* Any EXIF change. This build is expected to keep writing `Monochrome`.

**UNRESOLVED:**

* Whether any unrelated EXIF branch emits a literal profile-name string. The
  decoded `PictureMode` path is documented in
  [EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md).
* The live source of the SCP cell label/icon/value text.
* The precise GUI-7 → descriptor-key `4`/`9` selector bridge inside
  `0x60deaadf`.

## Camera criteria (historical; already tested)

These were the pre-flash criteria; the actual result is in the Status section.
Do not reflash this build expecting the settings to work. Restore official 1.6
before any further work.

1. Restore official 1.6 first.
2. Flash `E1399999_IFinishFullMono_v7.BIN` (version screen should read `2.2`).
3. Camera boots normally; no restart on entering Art Filter/Picture Mode or its SCP.
4. The i-Finish position is labelled `Monochrome II`, immediately after stock
   Monotone. Stock Monotone is still present and unchanged.
5. Report whether Contrast now changes in the SCP cell, instead of staying `-1`.
6. Report whether Saturation / None-Yellow-Orange-Red-Green now changes the
   rendered image.
7. Report whether Gradation now functions.
8. Report whether the strength item still shows i-Finish sepia/blue/etc values.
9. Report whether stock Monotone's own SCP, cells and rendering are unchanged.
   Any cross-talk is a failure.
10. Capture and playback work normally. No live-view or gallery corruption.
11. Report EXIF picture profile separately. A result of `Monochrome` is expected
    and does not invalidate the settings test.

If any restart, freeze, failed save, cross-talk or gallery corruption occurs,
stop and restore official 1.6 through the card updater.
