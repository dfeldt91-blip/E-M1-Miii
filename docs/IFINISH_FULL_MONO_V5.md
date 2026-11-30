# i-Finish → Monochrome II, v5 live GUI-ID route (version `0x2000` / displayed `2.0`)

This is a **test build only**. It has been generated and statically verified,
but **not camera-tested**. It repurposes the existing visible i-Finish slot
(GUI value 7); it does not add a new Art Filter entry and does not touch any Art
Filter chain or dispatch table.

It keeps the camera-proven validator/label/descriptor-group work from v1/v3,
**removes v4's failed parameter-list patch**, and retargets the five live
GUI-7 cell setting IDs to the stock Monotone IDs.

```text
input   OLY_E_139_1600_0000_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v5.BIN
sha256  fc55c771004adddfc94216a75a0e3b25447ef88da318b1a210bba553e2256611
version 0x2000 (expected camera display 2.0)
```

## Why v4 was replaced

The user camera-tested v4 and reported that the SCP was unchanged, i-Finish
settings were still present, and one blank setting page with no options was
added. That camera-disproves the v4 idea that the `0x611c1f70 → 0x611ca080 →
child +80` parameter list is the live source of the visible 5-cell SCP.

Static trace after that result identified a separate live 5-cell path:

```text
0x60e07b18 reads 8-byte records {u32 gui, u16 setting_id} from five tables and
writes those IDs into the live SCP struct:
  0x611d6500 -> +36
  0x611d6578 -> +38
  0x611d65f0 -> +40
  0x611d6668 -> +44
  0x611d6800 -> +46
```

GUI 7 currently supplies `0x128, 0x127, 0x129, 0x136, 0x12a`, which are exactly
the i-Finish descriptor-cell IDs. GUI 3 supplies the Monotone IDs
`0x7f, 0x7e, –, 0x13b, 0x80`, and `0x611d6830` supplies `0x81`. The five
Monotone descriptor IDs are `0x7e, 0x7f, 0x80, 0x81, 0x13b`.

## Status

**Camera-tested: PARTIAL / INSUFFICIENT.** The user restored official 1.6,
flashed this `2.0` build, and reported:

> V5 changed the ifinish effect strength Low/Standard/High options into the menu
> for the color filter for monochrome (Normal/sepia/blue/purple/green). There is
> no effect when changed though. The SCP cell still has the Ifinish label that
> has the Eicon and says standard.
>
> Saturation is now None/Yellow/orange/red/green filter. No effect when changed.

This proves the five GUI-ID tables control the **displayed option lists**, but
not the stored/effective parameter values and not the cell label/value text.
v5 alone is not a complete conversion. Do not reflash it expecting full
Monochrome cells. Restore official 1.6 before any further camera work. The user
does all flashing.

**EXIF is deliberately not patched.** The EXIF picture-profile name source is
still unresolved; v1/v3/v4 wrote `Monochrome` even after the menu/SCP labels
were changed to `Monochrome II`. This build does not claim to fix EXIF.

## Exact changes

Builder: `tools/patch_ifinish_full_mono_v5.py`

### 1. Main code block: stock Monotone rendering engine (unchanged from v1/v3)

Setting `0x6f` validator, GUI value list `0x604ae834`, entry array
`0x604bc4f4`:

```text
index 0 stock: 07 00 00 00 00 00 00 00 ...
index 5 stock: 05 00 00 00 01 00 00 00 ...
index 0 v5:    05 00 00 00 01 00 00 00 ...
```

Camera-proven in v1: the slot renders monochrome with no crash on entering the
menu/SCP.

### 2. Blob B: live GUI-7 cell setting IDs (new in v5)

All records are `{u32 gui=7, u16 setting_id, u16 pad=0}`.

| Address | Stock bytes | v5 bytes | ID change |
|---|---|---|---|
| `0x611d6500` | `07 00 00 00 28 01 00 00` | `07 00 00 00 7f 00 00 00` | `0x128 → 0x7f` |
| `0x611d6578` | `07 00 00 00 27 01 00 00` | `07 00 00 00 7e 00 00 00` | `0x127 → 0x7e` |
| `0x611d65f0` | `07 00 00 00 29 01 00 00` | `07 00 00 00 80 00 00 00` | `0x129 → 0x80` |
| `0x611d6668` | `07 00 00 00 36 01 00 00` | `07 00 00 00 3b 01 00 00` | `0x136 → 0x13b` |
| `0x611d6800` | `07 00 00 00 2a 01 00 00` | `07 00 00 00 81 00 00 00` | `0x12a → 0x81` |

Each target table was checked to contain exactly one GUI-7 record, so stock
Monotone (GUI 3) and all other picture modes are untouched. The five target IDs
are exactly the five stock Monotone descriptor-cell IDs; no ID is duplicated.

The v4 patch at `0x611c1fc8` is **stock** in v5 (`45 00`), so the blank options
page should not occur.

### 3. Blob B: SCP cell label descriptors (unchanged from v3)

Each group is five 36-byte (`0x24`) cell descriptors, `0xb4` bytes total. The
label-fingerprint build proved these IDs are used for displayed labels; the v3
camera result proved that copying them alone does not change the live cells.
They are retained here so labels match the newly selected cell IDs.

| SCP copy | i-Finish group (before) | Stock Monotone source |
|---|---|---|
| 1 | `0x611bb618` | `0x611bb90c` |
| 2 | `0x61270e44` | `0x61271138` |
| 3 | `0x6127f530` | `0x6127f824` |

### 4. Blob B: Picture Mode menus (unchanged from v1/v3/v4)

Menu descriptors `0x611af718`, `0x61206bc8`, `0x6128837c`. GUI value 7 is moved
immediately after stock Monotone (GUI value 3), row type changes from icon `3`
to text `4`, and its string ID changes from `0x19c4` to `0x091`. Stock Monotone
keeps its own row.

### 5. Block 1: English labels (unchanged from v1/v3/v4)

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
* v4's `0x611c1fc8` `0x45 → 0x46` parameter-list patch — camera-disproved (blank page).
* any EXIF string patch — source unresolved.
* any Art Filter chain, curve, dispatch or code-injection patch.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v5.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v5.BIN \
  --version 0x2000 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v5.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v5.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild has the same SHA-256 `fc55c7…6611`.
* Block 0 head/tail version words are both `0x2000`.
* Decompressed blob B differs from stock in exactly **177 bytes**: v3's 168
  bytes plus nine bytes across the five GUI-ID records.
* Block 1 differs in 60 bytes (three renamed strings plus pointer updates).
* Blocks 2–5 are byte-identical to stock.
* The v4 patch location `0x611c1fc8` is byte-identical to stock.
* Failed/disproved patches remain byte-identical to stock:
  `0x611c9a26`, `0x611c9ac8`, `0x611c9acc`, and `0x611c22b8`.

## PROVEN vs INFERRED

**PROVEN:**

* Official 1.6 input checksums and model/flags.
* All addresses, stock bytes, descriptor contents and GUI-ID table contents above.
* Output checksums, deterministic rebuild and exact decompressed byte diff.
* Camera-proven from earlier builds: monochrome rendering, `Monochrome II`
  label, hexadecimal version letters, stable menu/SCP entry and stable
  capture/playback for the validator/label/descriptor-group changes.

**STATIC-PROVEN for this build:**

* GUI 7 now supplies the five stock Monotone cell IDs instead of the five
  i-Finish cell IDs to the `0x60e07b18` live 5-cell struct builder.
* The v4 blank-page patch is absent.

**CAMERA-DISPROVED by this build:**

* The five changed IDs are **not** sufficient by themselves. They changed the
  displayed option lists (Monochrome color-filter values) but the options had
  no effect and the cell label/value text stayed i-Finish.
* Restoring the v4 parameter descriptor to stock is why no blank page appeared;
  it is also why the new options had no effect.

**INFERRED / NOT CAMERA-PROVEN:**

* That the original Monochrome cross-talk reported for v4 is caused by the
  menu/validator labels rather than a shared cell-ID table; GUI 3 records were
  not touched in v5.
* Any EXIF change. This build is expected to keep writing `Monochrome`.

**UNRESOLVED:**

* The exact source of the picture-profile name written to EXIF.
* The precise GUI-7 → descriptor-key `4`/`9` selector bridge inside
  `0x60deaadf`.

## Camera criteria (historical; already tested)

These were the pre-flash criteria; the actual result is in the Status section.
Do not flash this build again. Restore official 1.6 before any further work.

1. Restore official 1.6 first.
2. Flash `E1399999_IFinishFullMono_v5.BIN` (version screen should read `2.0`).
3. Camera boots normally; no restart on entering Art Filter/Picture Mode or its SCP.
4. The i-Finish position is labelled `Monochrome II`, immediately after stock
   Monotone. Stock Monotone is still present and unchanged.
5. Its SCP no longer shows the i-Finish Effect-strength/Saturation cells, and
   instead shows the stock Monotone Contrast, Sharpness, Color tone, Color
   filter and Gradation cells.
6. There is no blank options page.
7. Stock Monotone's own SCP is unchanged.
8. Capture and playback work normally. No live-view or gallery corruption.
9. Report whether the original Monochrome profile still shows Monochrome II
   settings, and report EXIF picture profile separately. A result of
   `Monochrome` is expected and does not invalidate the settings test.

If any restart, freeze, failed save or gallery corruption occurs, stop and
restore official 1.6 through the card updater.
