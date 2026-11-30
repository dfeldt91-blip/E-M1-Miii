# i-Finish → Monochrome II v11 (experimental map1 correction)

**Status: built and statically verified; not camera-tested.** Do not flash
yet. Restore official 1.6 before any camera test. The user flashes; no
camera work or flashing was performed by the assistant.

## Purpose

v10 is the camera-verified baseline: both modes settable independently,
stock Monochrome normal, Monochrome II B&W, Gradation/Contrast working, no
cross-talk. Two residuals remain: the i-Finish strength cell still shows, and
there are no usable colour tone/filter options.

Static analysis found a proven off-by-one-u32 defect in the v8/v10 `map1`
patch loop. `map1` records are `[list_id, setting_id]` at
`0x61192600 + 8*(sid-1)`, but `v8.patch_setting_defs` wrote the u32 *after*
the matched setting ID, i.e. the next setting's list ID. v11 keeps all v10
data and corrects only the affected cells.

## Build

Official base only:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

Command:

```sh
python3 tools/patch_ifinish_full_mono_v11.py \
    OLY_E_139_1600_0000_0000.BIN \
    E1399999_IFinishFullMono_v11.BIN \
    --version 0x2600 --report
```

Output:

```text
E1399999_IFinishFullMono_v11.BIN
SHA-256 c0c32abe1e21eaf893d12184d5115ba7e336e0b4ab540c6812e63b56680980a2
version 0x2600 (camera display 2.6)
```

## Exact data delta from v10

Uncompressed GUI (blob B) differs in exactly six bytes, grouped as four u32:

| Runtime address | v10 bytes | v11 bytes | Meaning |
|---|---|---|---|
| `0x61192f30` | `52 f8 00 00` | `01 f0 00 00` | `0x127` list `0xf852 → 0xf001` (stock `0x7e`) |
| `0x61192f50` | `04 94 00 00` | `69 f8 00 00` | `0x12b` list `0x9404 → 0xf869` (stock value restored) |
| `0x61192fa8` | `31 f8 00 00` | `30 f8 00 00` | `0x136` list `0xf831 → 0xf830` (stock `0x13b`) |
| `0x61192fb0` | `2d f8 00 00` | `32 f8 00 00` | `0x137` list `0xf82d → 0xf832` (stock value restored) |

The following cells are asserted unchanged from v10:

| Address | Value | Setting |
|---|---:|---:|
| `0x61192f38` | `0x7fff` | `0x128` |
| `0x61192f40` | `0x7fff` | `0x129` |
| `0x61192f48` | `0x9403` | `0x12a` |

Stock Monotone sources are asserted unchanged:

| Address | Value | Setting |
|---|---:|---:|
| `0x611929e8` | `0xf001` | `0x7e` |
| `0x61192fd0` | `0xf830` | `0x13b` |

## What v11 deliberately does not change

* v10 validator index 0: `{pipeline 5, filter 0}`.
* Stock Monotone validator index 5: `{pipeline 5, filter 1}`.
* ALT list: `(7, 0, 1, 2, 5, 3, 6, 20, ...)`.
* All `defs2`, SCP descriptor, menu, parameter-descriptor and language patches.
* Art Filter chain/dispatch, curves, code injection.
* EXIF numeric tag `0x0520` / string `Monochrome`.

A separate decode confirmed v10 and v11 have identical validator compounds:

```text
i-Finish  pipeline 5 filter 0
Monotone  pipeline 5 filter 1
```

## Verification performed

* Input SHA-256 and six block checksums OK.
* Output SHA-256 and six block checksums OK.
* `python3 tools/olyfw.py verify E1399999_IFinishFullMono_v11.BIN`:
  `round trip OK: rebuilt file is byte-identical`.
* Deterministic rebuild to a second file produced the identical SHA-256.
* Exact uncompressed GUI diff v10 → v11: 6 bytes / four u32 as listed above.
* Block 1 (language) is byte-identical to v10; blocks 2–5 are identical to
  stock and v10. Only block 0 changes, plus head/tail version `0x2500 → 0x2600`.
* File-level changed bytes from official stock: 390,190 in block 0 plain,
  60 in block 1 plain, 0 in blocks 2–5. The large block-0 count is due to
  recompressing blob B, not additional logical edits.

## Camera-test gate

v11 is **not approved for flashing yet**. If you want to test it:

1. Restore official 1.6 and confirm it boots normally.
2. Flash `E1399999_IFinishFullMono_v11.BIN` yourself.
3. Check, in this order:
   * Picture Mode list shows Monochrome II after Monochrome.
   * Stock Monochrome still behaves like stock.
   * Monochrome II is B&W; Gradation and Contrast still work.
   * Cross-talk is still absent (switching back and forth does not corrupt either slot).
   * Colour Filter / Monochrome Color options now appear and respond, if at all.
   * Whether the strength/Effect cell still appears.
   * EXIF should still read `Monochrome`, not `Monochrome II`.

If any main-v10 criterion regresses, stop testing and restore official 1.6.

## PROVEN vs INFERRED

**PROVEN:** the off-by-one `map1` defect, the exact v10→v11 byte delta,
checksums, deterministic rebuild, and unchanged validator/ALT/stock Monotone
entry.

**INFERRED:** that correcting `map1` alignment will make the colour/filter
cells usable. The strength-cell path remains unresolved and was not changed.

See [IFINISH_RESIDUAL_TRACE.md](IFINISH_RESIDUAL_TRACE.md) for the corrected
static trace and [IFINISH_FULL_MONO_V10.md](IFINISH_FULL_MONO_V10.md) for the
camera-verified baseline.
