# i-Finish → Monochrome II, v6 combined route (version `0x2100` / displayed `2.1`)

This is a **test build only**. It has been generated and statically verified,
but **not camera-tested**. It repurposes the existing visible i-Finish slot
(GUI value 7); it does not add a new Art Filter entry and does not touch any Art
Filter chain or dispatch table.

```text
input   OLY_E_139_1600_0000_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v6.BIN
sha256  24d2fc53aad2a014ace5dc6b35407f4a95fe1357d569a0d091c05680165b4d6a
version 0x2100 (expected camera display 2.1)
```

## Status

**Camera-tested: INSUFFICIENT.** The user restored official 1.6, flashed this
`2.1` build, and reported:

> In Monochrome II, Contrast is set to -1 in the SCP cell, and stays -1 in the
> cell when changed.The yellow/red/green/ under Saturation do not do anything.
> Gradation does not function in this build. Ifinish strength is still the
> sepia/blue/etc which do nothing when changed.

This proves that combining the v4 parameter descriptor and the v5 live GUI IDs
is **not** enough. The option lists appeared but had no effect. No blank page
was reported, so v4's blank-options symptom appears absent, but that was not an
explicit pass/fail check. Restore official 1.6 before any further camera work.
The user does all flashing. A follow-up candidate,
[IFINISH_FULL_MONO_V7.md](IFINISH_FULL_MONO_V7.md), changes two snapshot variant
immediates to test a different storage-key hypothesis.

**EXIF is deliberately not patched.** The EXIF picture-profile name source is
still unresolved; v1/v3/v4/v5/v6 wrote `Monochrome` even after the menu/SCP
labels were changed to `Monochrome II`. This build does not claim to fix EXIF.

## Why this combination

Two previous camera results each supplied half the needed change:

* **v4** changed only the GUI-7 parameter descriptor `0x45 → 0x46`. The camera
  showed unchanged i-Finish cells and one blank options page. Static reading
  says it selected the stock Monotone parameter list (`0x5d6…0x5e4`), but the
  live cell IDs still referred to i-Finish settings, so the page could not be
  populated.
* **v5** changed only the five live GUI-7 cell setting IDs to the Monotone IDs.
  The camera showed Monotone option values, but they had no effect and the cell
  label/value text stayed i-Finish. Static reading says the option lists came
  from the new IDs while the active parameter list was still i-Finish
  (`0x66f…0x675`).

v6 applies **both** changes together:

```text
GUI 7 cell IDs   -> 0x7f, 0x7e, 0x80, 0x13b, 0x81   (v5)
GUI 7 param list -> 0x46 / 0x5d6...0x5e4            (v4)
```

The hypothesis is that the new options will now map to real Monotone parameter
slots instead of a blank/unpopulated page. This is **INFERRED**, not proven.

The i-Finish cell label/value text issue is still **UNRESOLVED**: v5 proved the
label text does not follow the changed live setting IDs, and v3 proved it does
not follow the copied descriptor groups. v6 does not add a new label patch.

## Exact changes

Builder: `tools/patch_ifinish_full_mono_v6.py`

### 1. Main code block: stock Monotone rendering engine (unchanged from v1/v3/v4/v5)

Setting `0x6f` validator, GUI value list `0x604ae834`, entry array
`0x604bc4f4`:

```text
index 0 stock: 07 00 00 00 00 00 00 00 ...
index 5 stock: 05 00 00 00 01 00 00 00 ...
index 0 v6:    05 00 00 00 01 00 00 00 ...
```

Camera-proven in v1: the slot renders monochrome with no crash on entering the
menu/SCP.

### 2. Blob B: GUI-7 parameter descriptor (reinstated from v4)

Runtime address `0x611c1fc8` (decompressed blob-B offset `0x555fc8`):

```text
record 0x611c1fc4:
  stock: 07 00 00 00 45 00 00 00 00 00 00 00
  v6:    07 00 00 00 46 00 00 00 00 00 00 00

single changed byte:
  0x611c1fc8: 45 -> 46
```

Verified stock records:

```text
0x611ca0f8: key 0x45 -> list 0x611c998a, count 7   (i-Finish params)
0x611ca104: key 0x46 -> list 0x611c9998, count 15  (Monotone params)
0x611c998a: 0x66f 0x670 0x671 0x672 0x673 0x674 0x675
0x611c9998: 0x5d6 ... 0x5e4
```

### 3. Blob B: live GUI-7 cell setting IDs (from v5)

All records are `{u32 gui=7, u16 setting_id, u16 pad=0}`.

| Address | Stock bytes | v6 bytes | ID change |
|---|---|---|---|
| `0x611d6500` | `07 00 00 00 28 01 00 00` | `07 00 00 00 7f 00 00 00` | `0x128 → 0x7f` |
| `0x611d6578` | `07 00 00 00 27 01 00 00` | `07 00 00 00 7e 00 00 00` | `0x127 → 0x7e` |
| `0x611d65f0` | `07 00 00 00 29 01 00 00` | `07 00 00 00 80 00 00 00` | `0x129 → 0x80` |
| `0x611d6668` | `07 00 00 00 36 01 00 00` | `07 00 00 00 3b 01 00 00` | `0x136 → 0x13b` |
| `0x611d6800` | `07 00 00 00 2a 01 00 00` | `07 00 00 00 81 00 00 00` | `0x12a → 0x81` |

Each target table was checked to contain exactly one GUI-7 record, so stock
Monotone (GUI 3) and all other picture modes are untouched.

### 4. Blob B: SCP cell label descriptors (unchanged from v3/v4/v5)

| SCP copy | i-Finish group (before) | Stock Monotone source |
|---|---|---|
| 1 | `0x611bb618` | `0x611bb90c` |
| 2 | `0x61270e44` | `0x61271138` |
| 3 | `0x6127f530` | `0x6127f824` |

Retained for label consistency, but camera results proved this copy alone does
not replace the live cell label/value text.

### 5. Blob B: Picture Mode menus (unchanged from v1/v3/v4/v5)

Menu descriptors `0x611af718`, `0x61206bc8`, `0x6128837c`. GUI value 7 is moved
immediately after stock Monotone (GUI value 3), row type changes from icon `3`
to text `4`, and its string ID changes from `0x19c4` to `0x091`. Stock Monotone
keeps its own row.

### 6. Block 1: English labels (unchanged from v1/v3/v4/v5)

| String ID | Stock | Patched |
|---:|---|---|
| `0x091` | `i-Enhance` | `Monochrome II` |
| `0x252` | `@A015@i-Enhance` | `@A015@Monochrome II` |
| `0xca9` | `@A089@i-Enhance` | `@A089@Monochrome II` |

Other language sections are unchanged; camera language must be English.

### Deliberately NOT included

* v1's preset-SCP list rewrite at `0x611c9a26` — camera-disproved.
* v1's custom-setting pointer swap at `0x611c9ac8` / `0x611c9acc`.
* v2's GUI-7 setting-ID retarget `0x157 → 0x15c` — camera-disproved (cross-talk).
* any EXIF string patch — source unresolved.
* any Art Filter chain, curve, dispatch or code-injection patch.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v6.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v6.BIN \
  --version 0x2100 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v6.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v6.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild has the same SHA-256 `24d2fc…b4d6a`.
* Block 0 head/tail version words are both `0x2100`.
* Decompressed blob B differs from stock in exactly **178 bytes**:
  v3's 168 bytes + v4's 1 descriptor byte + v5's 9 GUI-ID bytes.
* Block 1 differs in 60 bytes (three renamed strings plus pointer updates).
* Blocks 2–5 are byte-identical to stock.
* `0x611c1fc8` is changed to `46`; all five GUI-ID records are changed.
* Failed/disproved patches remain byte-identical to stock:
  `0x611c9a26`, `0x611c9ac8`, `0x611c9acc`, and `0x611c22b8`.

## PROVEN vs INFERRED

**PROVEN:**

* Official 1.6 input checksums and model/flags.
* All addresses, stock bytes, descriptor contents, parameter lists and GUI-ID
  table contents above.
* Output checksums, deterministic rebuild and exact decompressed byte diff.
* Camera-proven from earlier builds: monochrome rendering, `Monochrome II`
  label, hexadecimal version letters, stable menu/SCP entry and stable
  capture/playback for the validator/label/descriptor-group changes.
* Camera-proven from v5: the five GUI-ID tables control the displayed option
  lists.
* Camera-proven from v4: the parameter-list patch alone produces a blank page.

**STATIC-PROVEN for this build:**

* Both data changes are present and all other checked regions are unchanged.
* GUI 3 / stock Monotone records are byte-identical to stock.

**CAMERA-DISPROVED / NOT PROVEN by v6:**

* Combining v4 and v5 did **not** make the Monotone options take effect.
  Contrast stayed at `-1`, the colour-filter items did nothing, Gradation did
  nothing, and the strength item still offered i-Finish sepia/blue values.
* It did not change the SCP cell label/value text to Monotone.
* No blank page was reported, so v4's blank-options symptom appears absent,
  but this was not an explicit pass/fail check.
* Any EXIF change. This build is expected to keep writing `Monochrome`.

**UNRESOLVED:**

* The exact source of the picture-profile name written to EXIF.
* The live source of the SCP cell label/icon/value text.
* The precise GUI-7 → descriptor-key `4`/`9` selector bridge inside
  `0x60deaadf`.

## Camera criteria (historical; already tested)

These were the pre-flash criteria; the actual result is in the Status section.
Do not reflash this build expecting the settings to work. Restore official 1.6
before any further work.

1. Restore official 1.6 first.
2. Flash `E1399999_IFinishFullMono_v6.BIN` (version screen should read `2.1`).
3. Camera boots normally; no restart on entering Art Filter/Picture Mode or its SCP.
4. The i-Finish position is labelled `Monochrome II`, immediately after stock
   Monotone. Stock Monotone is still present and unchanged.
5. Report whether the Monochrome color-filter/None-Yellow-Orange-Red-Green
   options now actually change the rendered image.
6. Report whether the blank options page from v4 is absent.
7. Report the SCP cell label/value text; it is expected to remain i-Finish.
8. Stock Monotone's own SCP is unchanged.
9. Capture and playback work normally. No live-view or gallery corruption.
10. Report EXIF picture profile separately. A result of `Monochrome` is expected
    and does not invalidate the settings test.

If any restart, freeze, failed save or gallery corruption occurs, stop and
restore official 1.6 through the card updater.
