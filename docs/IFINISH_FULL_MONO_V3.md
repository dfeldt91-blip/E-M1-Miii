# i-Finish → full Monochrome II, v3 descriptor route (version `0x1e00` / displayed `1.E`)

This build keeps the camera-proven parts of v1 and replaces only the part that
failed. It repurposes the existing visible i-Finish slot; it does not add a new
Art Filter entry and does not touch any Art Filter chain or dispatch table.

The [label fingerprint](IFINISH_FINGERPRINT.md) proved which language string IDs
are used by the hover/cell labels, but did not prove which table produces the
live cell list. This build copies the stock Monotone descriptor group into the
i-Finish slot in all three SCP copies. That route is now camera-disproved.

## Status

**Camera-tested: FAILED.** The user restored official 1.6, flashed this `1.E`
build, and reported that all Monotone fingerprint labels were visible, but the
i-Finish SCP cells were unchanged and the EXIF picture profile read
`Monochrome`, not `Monochrome II`. Capture and playback were normal, so the
build is stable but does not meet the original request.

This camera result **disproves** the hypothesis that the per-cell descriptor
group at `0x611bb618` / `0x61270e44` / `0x6127f530` is the live source of the
displayed SCP cell list. The fingerprint build proved those records supply the
hover/cell labels, but replacing them changed only the labels, not the cells or
the EXIF identity. The live cell producer and the EXIF profile-name source both
remain unresolved.

Do not reflash this build expecting conversion. Restore official 1.6 before
any further camera work. The user does all flashing; these tools only edit files.

```text
input   OLY_E_139_1600_0000_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v3.BIN
sha256  798fa4d1848d3bbdfe65b64a05d1ecd752d16784678801be176f44bf59d38965
version 0x1e00 (camera displayed 1.E)
```

## Exact changes

Builder: `tools/patch_ifinish_full_mono_v3.py`

### 1. Main code block: stock Monotone rendering engine (unchanged from v1)

Setting `0x6f` validator, GUI value list `0x604ae834`, entry array
`0x604bc4f4`:

```text
index 0 stock: 07 00 00 00 00 00 00 00 …
index 5 stock: 05 00 00 00 01 00 00 00 …
index 0 v3:    05 00 00 00 01 00 00 00 …
```

Camera-proven in v1: the slot renders monochrome with no crash on entering the
menu/SCP.

### 2. Blob B: SCP cell descriptors (new in v3)

Each SCP copy has five 36-byte (`0x24`) cell descriptors, `0xb4` bytes total.
The `1.D` fingerprint build proved their string IDs are used for displayed
labels; the `1.E` camera result proved this copy does not replace the live cells.

| SCP copy | i-Finish group (before) | Stock Monotone source | Resulting IDs / labels |
|---|---|---|---|
| 1 | `0x611bb618` | `0x611bb90c` | `0x7e/0x5b`, `0x7f/0x100`, `0x80/0x249`, `0x81/0x24a`, `0x13b/0x248` |
| 2 | `0x61270e44` | `0x61271138` | same |
| 3 | `0x6127f530` | `0x6127f824` | same |

Each destination `0xb4`-byte group is replaced byte-for-byte with the
Monotone group from the same copy, so callback pointers, option-list pointers
and value formatting stay internally consistent for that copy.

Expected cells after patch: Contrast `S005B`, Sharpness `S0100`, Color tone
`S0249`, Color filter `S024A`, Gradation `S0248` — matching stock Monotone.
Camera result: these labels appeared, but the underlying i-Finish cells and
EXIF identity did not change.

### 3. Blob B: Picture Mode menus (unchanged from v1)

Menu descriptors `0x611af718`, `0x61206bc8`, `0x6128837c`. GUI value 7 is moved
immediately after stock Monotone (GUI value 3), row type changes from icon `3`
to text `4`, and its string ID changes from `0x19c4` to `0x091`. Stock Monotone
keeps its own row.

### 4. Block 1: English labels (unchanged from v1)

| String ID | Stock | Patched |
|---:|---|---|
| `0x091` | `i-Enhance` | `Monochrome II` |
| `0x252` | `@A015@i-Enhance` | `@A015@Monochrome II` |
| `0xca9` | `@A089@i-Enhance` | `@A089@Monochrome II` |

Other language sections are unchanged; camera language must be English.

### Deliberately NOT included

* v1's preset-SCP list rewrite at `0x611c9a26` — camera-disproved.
* v1's custom-setting pointer swap at `0x611c9ac8` / `0x611c9acc` — part of the
  same failed route.
* v2's GUI-7 setting-ID retarget `0x157 → 0x15c` — camera-disproved (cross-talk
  with Monochrome I/II).
* any Art Filter chain, curve, dispatch or code-injection patch.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v3.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v3.BIN \
  --version 0x1e00 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v3.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v3.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild has the same SHA-256 `798fa4…89865`.
* Block 0 validator index 0 equals stock index 5: `05 00 00 00 01 00 00 00`.
* Decompressed blob B differs from stock in exactly **168 bytes**, confined to:
  * the three Picture Mode menu lists (`0x611aeddc`, `0x6120628c`,
    `0x61287a40`);
  * the three i-Finish descriptor groups (`0x611bb618`, `0x61270e44`,
    `0x6127f530`).
* Each patched descriptor group is byte-identical to its stock Monotone source
  group and decodes to IDs `0x7e/0x7f/0x80/0x81/0x13b` and labels
  `0x5b/0x100/0x249/0x24a/0x248`.
* `0x611c9a26` and the two custom-setting pointers remain byte-identical to
  stock, so the v1/v2 failed patches are absent.
* Block 1 differs in 60 bytes (three renamed strings plus pointer updates).
* Blocks 2–5 are byte-identical to stock.

## PROVEN vs INFERRED

**PROVEN:**

* Official 1.6 input checksums and model/flags.
* All addresses, stock bytes and descriptor contents above.
* The fingerprint build's live label IDs for i-Finish and stock Monotone.
* Output checksums, deterministic rebuild and exact decompressed byte diff.
* Camera-proven from earlier builds: monochrome rendering, `Monochrome II`
  label, hexadecimal version letters, and stable menu/SCP entry.

**CAMERA-DISPROVED:**

* Copying the Monotone descriptor group into the i-Finish slot changes hover/cell
  labels but does **not** replace the live SCP cells.
* EXIF does not follow the menu label: this build writes `Monochrome`, not
  `Monochrome II`.

**UNRESOLVED / NOT PROVEN:**

* The live source of the GUI-7 SCP cell list.
* The source of the current picture profile name written to EXIF.
* Exact on-screen ordering and option wording beyond the proven string IDs.

**PROVEN on this build:** stable capture and playback were reported by the
user; no restart, freeze or gallery corruption occurred.

## Camera criteria (historical; already tested)

These were the pre-flash criteria; the result is recorded in the Status section.
Do not flash this build again. Restore official 1.6 before any further work.

1. Restore official 1.6 first.
2. Flash `E1399999_IFinishFullMono_v3.BIN`.
3. Confirm the version screen reads `1.E`.
4. Camera boots normally; no restart on entering Art Filter/Picture Mode or
   its SCP.
5. The i-Finish position is labelled `Monochrome II`, immediately after stock
   Monotone. Stock Monotone is still present and unchanged.
6. Its SCP shows **no** i-Finish Effect-strength cell, and does show the same
   cells as stock Monotone: Contrast `S005B`, Sharpness `S0100`, Color tone
   `S0249`, Color filter `S024A`, Gradation `S0248`.
7. The i-Finish Saturation cell is gone.
8. Capture and playback work normally. No live-view or gallery corruption.

If any restart, freeze, failed save or gallery corruption occurs, stop and
restore official 1.6 through the card updater.
