# i-Finish → full Monochrome II, v2 (version 0x1c00 / displayed `1.C`)

This is the corrected follow-up to the camera-tested partial failure in
[IFINISH_FULL_MONO.md](IFINISH_FULL_MONO.md). v1 proved that the label and
monochrome rendering changes are live on camera, but **all i-Finish SCP cells
remained**, disproving its preset-SCP list rewrite at `0x611c9a26`.

v2 keeps the proven parts and instead retargets GUI value 7's setting ID from
i-Finish `0x157` to stock Monotone `0x15c`.

## Status

**Camera-tested: FAILED. Do not flash.** The user restored official 1.6 and
flashed v2. Their report:

> “Setting Monochrome I/II sets the picture profile to Monochrome II, which has
> Ifinish settings.”

So retargeting GUI 7 from `0x157` to `0x15c` caused cross-talk with the
Monochrome I/II on/off setting and did **not** convert the SCP settings. This
setting-ID route is disproved. Restore official 1.6 through the card updater
before any further work.

```text
input   OLY_E_139_1600_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v2.BIN
sha256  6510621fdb3cfa178fd4b705077e1fb2e1b47ef4680dab8898d0ba6c07def14b
version 0x1c00 (camera should display 1.C)
```

## What changed from stock

Builder: `tools/patch_ifinish_full_mono_v2.py`

### 1. Main code block: validator engine (kept from v1)

Setting `0x6f` entry array `0x604bc4f4`, index 0 (GUI value 7) becomes a copy
of index 5 (stock Monotone):

```text
old: 07 00 00 00 00 00 00 00 …
new: 05 00 00 00 01 00 00 00 …
```

GUI value 7 remains separate; the stored settings and menu position are not
merged with stock Monotone.

### 2. Blob B: GUI 7 setting-ID retarget (new in v2)

Two 20-byte records hold GUI value 7 and its setting ID. Only the setting ID at
`+4` changes; the GUI word stays `7`:

```text
0x611cea98: 07 00 00 00 57 01 00 00 07 00 00 00 00 00 00 00 00 00 00 00
         -> 07 00 00 00 5c 01 00 00 07 00 00 00 00 00 00 00 00 00 00 00

0x611cedb8: same change
```

Stock Monotone reference records at `0x611ceafc` and `0x611cee1c` already use
`0x15c`, with GUI word `3`.

### 3. Blob B: setting → SCP map (new in v2)

```text
0x611c22b8: 57 01 07 00 46 00 4f 00 ff ff ff ff ff ff ff ff
         -> 5c 01 07 00 46 00 4f 00 ff ff ff ff ff ff ff ff
```

Stock Monotone reference at `0x611c22f8` is identical except the GUI word is
`3`. The secondary fields already match, so only the low `u16` changes.

The `0x157` and `0x15c` on/off validators (`0x604dcd50` and `0x604dcdb4`) are
identical except for the setting ID, so no extra validator work is needed.

### 4. Deliberately not changed

* Preset-SCP list `0x611c9a26` remains stock i-Finish:
  `28 01 27 01 29 01 36 01 2a 01`. The v1 rewrite is reverted.
* Selector records at `0x611ca080` are untouched. Both lookups are first-match,
  so key/pointer changes would create duplicate-key hazards.
* Custom-setting pointers at `0x611c9ac8` / `0x611c9acc` are untouched.
* No Art Filter chain or dispatch data is modified.

### 5. Menus and labels (kept from v1)

Three Picture Mode menus (`0x611af718`, `0x61206bc8`, `0x6128837c`) put GUI
value 7 immediately after stock Monotone (GUI value 3) and relabel it with
string `0x091`. All three English `i-Enhance` strings are renamed:

| String ID | Patched text |
|---:|---|
| `0x091` | `Monochrome II` |
| `0x252` | `@A015@Monochrome II` |
| `0xca9` | `@A089@Monochrome II` |

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v2.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v2.BIN \
  --version 0x1c00 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v2.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v2.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild from official 1.6 has the same SHA-256
  `651062…ef14b`.
* Block 1 differs in 60 bytes; blocks 2–5 are byte-identical to stock.
* Compressed blob B changes from `0x28959c` to `0x28959e`; decompressing the
  rebuilt blob reproduces the edited GUI image. The decompressed GUI differs
  from stock in 48 bytes.
* Validator index 0 is `05 00 00 00 01 00 00 00`, matching index 5.
* Both GUI-7 records now carry `0x15c`; the map record is `5c 01 07 00 …`.
* The stock i-Finish preset-SCP list is unchanged.
* English strings `0x091`, `0x252` and `0xca9` all read `Monochrome II`.

## PROVEN vs INFERRED

**PROVEN by static inspection of official 1.6:**

* Exact stock bytes and Monotone reference records above.
* Both selector loops are first-match; duplicate keys are unsafe.
* `0x604ae850` is `14 00 00 00` (GUI value 20), not `0x157`; it is not patched.
* The `0x157` and `0x15c` validators differ only in their setting ID.
* The v2 file is checksum-safe and deterministically reproducible.

**PROVEN by the v1 camera test, carried into v2:**

* The Monotone validator copy makes the image monochrome.
* The `Monochrome II` label reaches the menu/SCP.
* Rewriting `0x611c9a26` alone did not change the displayed cells.

**Camera-disproved:**

* Changing the three `0x157 → 0x15c` fields is not sufficient. It introduced
  cross-talk with the Monochrome I/II on/off setting and the repurposed slot
  still had i-Finish settings. The setting-ID retarget route fails.

**NOT PROVEN:** capture and playback on this v2 build. No gallery or stability
claim is made.

## Camera test result

The user flashed v2 after restoring official 1.6 and reported:

> “Setting Monochrome I/II sets the picture profile to Monochrome II, which has
> Ifinish settings.”

This is a negative result: `0x15c` is a Color/Mono Profile on/off setting, not
a normal picture-mode selector. Reusing it for GUI 7 caused that toggle to
drive the repurposed profile while the SCP settings remained i-Finish. This
build does not meet the request and must not be flashed again.

## Field trace result: no safe in-place field swap

The 20-byte records were decoded field by field:

| Offset | Field | GUI-7 value |
|---:|---|---:|
| `+0` | encoded mode value `(base<<8)|variant` | `0x0007` |
| `+4` | setting ID passed to the base callback | `0x0157` |
| `+8` | base picture-mode compare value | `0x0007` |
| `+12` | variant index | `0` |
| `+16` | resolver/callback selector | `0` |

Changing `+8` from `7` to `3` is byte-level simple at `0x611ceaa0` and
`0x611cedc0`, but it creates an inconsistent record: GUI 7, setting `0x157`,
base 3. No consumer was found where `+8` alone selects the SCP-cell list. The
live setting callback uses `+4`, and `+8` is only a base-value compare.

Therefore **no safe in-place field patch has been proven**. The remaining
route is a resolver/callback split: keep `+0 = 7` and `+4 = 0x157`, but call the
Monotone SCP-cell producer through a new resolver when base `3` is intended.
That requires a table/code change, not another field swap.

## Original camera test criteria (historical)

1. Restore official 1.6 first. Flash v2 and let it boot fully.
2. Version screen reads `1.C`.
3. Camera boots normally; no restart when entering Art Filter/Picture Mode or
   its SCP.
4. The i-Finish position is labelled `Monochrome II`, immediately after stock
   Monotone.
5. Its SCP shows **no** i-Finish cells and shows Contrast, Sharpness,
   B/W Filter, Monochrome Color and Gradation.
6. Those five settings visibly affect a saved monochrome photo.
7. Capture and playback work normally; no live-view or gallery corruption.
8. No English `i-Enhance` label remains.

If any restart, freeze, failed save or gallery corruption occurs, stop and
restore official 1.6 through the card updater.
