# i-Finish → Monochrome II, v10 distinct compound entry (version `0x2500` / displayed `2.5`)

This is a **camera-tested success for the main conversion**. It was generated,
statically verified, and flashed by the user. The cross-talk is fixed and the
main Monochrome II functions work. Known residuals remain: the i-Finish
strength cell still shows, and no usable color tone/filter options appear.
Restore official 1.6 before any further test; the user does all flashing.

```text
input   OLY_E_139_1600_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v10.BIN
sha256  2aed61e96339509150fe0878c4134353de8a0f0a3c207e5f15297fef3392b284
version 0x2500 (expected camera display 2.5)
```

## Status

**Camera-tested: primary criteria pass.** The user reported:

> Both monochrome/II can be set now. Monochrome works as normal. Monochrome II is B&W, gradation works,contrast works, Ifinish strength still shows.

Recorded as:

* Both Monochrome and Monochrome II can now be set independently — **YES**.
* Stock Monochrome behaves normally — **YES**.
* Monochrome II renders B&W — **YES**.
* Gradation works — **YES**.
* Contrast works — **YES**.
* i-Finish strength still shows — **YES, known residual**. This is the
  original i-Finish strength cell/label, not a stock Monotone strength cell.
  v10 does not change it.
* No color tone/filter options — **YES, known residual**. The user reported
  that Monochrome II has no usable color tone or filter options. This matches
  the v8 inert-cell limitation; v10 does not change those cells.

Not re-reported for v10: capture/playback and EXIF. `Monochrome` remains the
expected EXIF value.

## Why v10 exists

v8 and v9 were camera-tested:

* v8: settings work, but stock Monotone reverts to Monochrome II.
* v9: settings work and stock Monochrome behaves exactly like stock, but
  Monochrome II reverts to Monochrome.

Together they showed that the two picture modes share pipeline `5`. The
remaining problem was to keep pipeline `5` for both while preventing a
validator-to-GUI reverse lookup from choosing the wrong entry.

## PROVEN: validator compound → GUI reverse lookup

The conversion is now statically decoded:

```text
0x602dc296(value, sid, variant) -> GUI value
  0x602dc380          find registry record by sid/variant
  0x602dc042          value -> validator index
    0x602dc102        count = bytes(+12) / elem(+14)
      0x602dc074      type 6: loop validator entries
        0x60024080    memcmp(elem_size bytes: query vs entry)
  return ALT[first_matching_index] from record(+8)
```

For setting `0x6f`, `elem_size` is 64. The first two u32s of each 64-byte
validator entry are the compound `{picture-mode value, filter value}`:

| Build | Index 0 (i-Finish / Monochrome II) | Index 5 (stock Monotone) | ALT[0], ALT[5] |
|---|---|---|---|
| Stock | `{7, 0}` | `{5, 1}` | `7, 3` |
| v8 | `{5, 1}` | `{5, 1}` | `7, 3` |
| v9 | `{5, 1}` | `{5, 1}` | `3, 7` |
| **v10** | **`{5, 0}`** | `{5, 1}` | `7, 3` |

v8 made the two entries identical, so the first compound match always won.
v9 swapped only the GUI values, so the first match mapped to the other mode.
v10 keeps the two compounds distinct:

```text
Monochrome II selected -> query {5,0} -> first match index 0 -> GUI 7
Monotone selected      -> query {5,1} -> first match index 5 -> GUI 3
```

This is a data-only change. No code, chain, dispatch, EXIF, or new entry is
involved. The previously proposed validator/alt-list extension is **not**
used; v10 is smaller and uses verified stock free entries instead.

## Exact changes

Builder: `tools/patch_ifinish_full_mono_v10.py`

Everything in [IFINISH_FULL_MONO_V8.md](IFINISH_FULL_MONO_V8.md) is inherited,
except the validator entry. v10 does **not** include v9's ALT swap.

### Versus v8

| Runtime address | Stock / v9 | v8 | v10 |
|---:|---:|---:|---:|
| `0x604bc4f4` (index 0 +0, pipeline) | `07` | `05` | `05` |
| `0x604bc4f8` (index 0 +4, filter) | `00` | `01` | `00` |
| `0x604ae834` (ALT[0]) | `07` | `07` | `07` |
| `0x604ae848` (ALT[5]) | `03` | `03` | `03` |

The decompressed v8 → v10 diff is exactly **one byte**:

```text
0x604bc4f8: 01 -> 00
```

### Versus v9

The decompressed v9 → v10 diff is exactly **three bytes**:

```text
0x604ae834: 03 -> 07   (restore stock ALT[0])
0x604ae848: 07 -> 03   (restore stock ALT[5])
0x604bc4f8: 01 -> 00   (i-Finish filter back to 0)
```

### Versus stock

Exact changed-byte counts in the expanded image:

* Block 0 (expanded main image): 140 bytes.
* Block 1 (English text): 60 bytes.
* Blocks 2–5: identical to stock.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v10.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v10.BIN \
  --version 0x2500 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v10.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v10.BIN
```

Results:

* Official input block checksums OK.
* All six output block checksums OK.
* `olyfw.py verify` rebuilds a byte-identical file.
* Independent rebuild produced the identical SHA-256 `2aed…b284`.
* Block 0 head/tail version words are both `0x2500`.
* Validator index 0 is `{5,0}`; index 5 remains stock `{5,1}`.
* ALT[0]/ALT[5] are stock `7`/`3`.
* No EXIF record, code path, descriptor group, live GUI-ID table, map1/defs2
  record or language string changed relative to v8.

## PROVEN vs INFERRED

**PROVEN:**

* Official 1.6 input checksums and model/flags.
* Output checksums, deterministic rebuild and exact byte diffs.
* The validator compound → GUI reverse lookup chain and its full 64-byte
  memcmp against the first matching validator entry.
* v8 and v9 camera results, including the user's clarification that stock
  Monochrome behaved exactly like stock under v9.
* v10 camera result: both modes are independently selectable, stock Monochrome
  is normal, Monochrome II is B&W, Gradation and Contrast work, the i-Finish
  strength cell still shows, and no usable color tone/filter options appear.
* Static EXIF path from [EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md):
  `PictureMode` is numeric tag `0x0520`; the repurposed slot writes `0x100`
  (`Monochrome`). No EXIF patch is included.

**STATIC-PROVEN for this build:**

* Validator entry 0 is `{5,0}` and differs from stock Monotone's `{5,1}`.
* ALT list is stock.
* The only decompression-level difference from v8 is `0x604bc4f8: 01 → 00`.

**CAMERA-PROVEN for this build:**

* `{5,0}` produces B&W Monochrome II rendering.
* Gradation and Contrast work in Monochrome II.
* The two distinct compounds eliminate both directions of cross-talk for mode
  selection.
* Stock Monochrome behaves normally while Monochrome II is selected/set.
* Monochrome II has no usable color tone/filter options, and the i-Finish
  strength cell still shows. These are observed residuals, not failures of the
  mode-selection fix.

**INFERRED / NOT CAMERA-PROVEN:**

* Whether the missing color tone/filter options can be restored while keeping
  the now-correct independent mode selection. No new route has been built or
  tested.
* Capture/playback and EXIF were not re-reported for v10.

## Camera criteria and reported result

1. Restore official 1.6 first — assumed done by the user before the test.
2. Flash `E1399999_IFinishFullMono_v10.BIN` — done by the user.
3. Camera boots normally; no restart on entering Art Filter/Picture Mode or
   its SCP — not explicitly reported; no failure reported.
4. **Primary:** original Monochrome/Monotone behaves exactly like stock —
   **YES**, “Monochrome works as normal”.
5. **Primary:** both modes can be set independently — **YES**, “Both monochrome/II
   can be set now”.
6. Monochrome II is B&W — **YES**.
7. Gradation works — **YES**.
8. Contrast works — **YES**.
9. i-Finish strength still shows — **YES**, known residual.
10. Color tone/filter options — **NONE**, known residual; user reported no
   usable color tone or filter options.
11. Capture/playback — not re-reported for v10.
12. EXIF — not re-reported for v10; `Monochrome` remains expected.

No restart, freeze, failed save or gallery corruption was reported. If any
such issue appears later, stop and restore official 1.6 through the card
updater.
