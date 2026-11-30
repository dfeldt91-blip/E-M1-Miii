# i-Finish → Monochrome II, v4 parameter-list route (version `0x1f00` / displayed `1.F`)

This is a **test build only**. It has been generated and statically verified, but
**not camera-tested**. It repurposes the existing visible i-Finish slot (GUI
value 7); it does not add a new Art Filter entry and does not touch any Art
Filter chain or dispatch table.

It keeps the camera-proven label/rendering work from v1/v3 and adds the
static-proven parameter-list retarget that v1–v3 lacked.

```text
input   OLY_E_139_1600_0000_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFullMono_v4.BIN
sha256  7ba81fbcaa7cf1107dfa47334352986c3a610e9f0dccff2158db0626181b5736
version 0x1f00 (expected camera display 1.F)
```

## Status

**Camera-tested: FAILED.** The user restored official 1.6, flashed this `1.F`
build, and reported:

> The SCP looks the same, the issues are the same. Monochrome original reverts
> to the Ifinish monochrome II profile. Ifinish settings still present. The
> main menu picture profile shows Monochrome II in place of Ifinish. There is
> one setting for it, which is blank. That blank setting has no options, just a
> blank page.

This **camera-disproves** the `0x611c1fc8` `0x45 → 0x46` parameter-list route as
a way to change the visible SCP cells. It selected a parameter list that the
cell renderer cannot display, producing one blank page, while the live 5-cell
SCP struct still used the i-Finish setting IDs.

Do not reflash this build expecting conversion. Restore official 1.6 before
any further camera work. The user does all flashing.

**EXIF is deliberately not patched.** The EXIF picture-profile name source is
still unresolved; v1/v3 wrote `Monochrome` even after the menu/SCP labels were
changed to `Monochrome II`. This build does not claim to fix EXIF.

## Exact changes

Builder: `tools/patch_ifinish_full_mono_v4.py`

### 1. Main code block: stock Monotone rendering engine (unchanged from v1/v3)

Setting `0x6f` validator, GUI value list `0x604ae834`, entry array
`0x604bc4f4`:

```text
index 0 stock: 07 00 00 00 00 00 00 00 ...
index 5 stock: 05 00 00 00 01 00 00 00 ...
index 0 v4:    05 00 00 00 01 00 00 00 ...
```

Camera-proven in v1: the slot renders monochrome with no crash on entering the
menu/SCP.

### 2. Blob B: GUI-7 parameter-list descriptor (new in v4)

Runtime address `0x611c1fc8` (decompressed blob-B offset `0x555fc8`):

```text
record 0x611c1fc4:
  stock: 07 00 00 00 45 00 00 00 00 00 00 00
  v4:    07 00 00 00 46 00 00 00 00 00 00 00

single changed byte:
  0x611c1fc8: 45 -> 46
```

Static chain:

```text
0x60deb2a1 / 0x60deb34d   GUI value -> parent +76
0x60deb3cd                scans 0x611c1f70 by +76, passes record+4 to 0x60ddd210
0x60ddd210 / 0x60df44b1   creates child, stores u16(record+4) at child +64
0x60df46b7                scans 0x611ca080 by child +64
```

Verified stock records:

```text
0x611c1fc4: enum 7, key 0x45    (GUI 7 / i-Finish)
0x611c20d8: enum 3, key 0x46    (stock Monotone)

0x611ca0f8: key 0x45 -> list 0x611c998a, count 7
0x611ca104: key 0x46 -> list 0x611c9998, count 15

0x611c998a: 0x66f 0x670 0x671 0x672 0x673 0x674 0x675   (i-Finish params)
0x611c9998: 0x5d6 ... 0x5e4                              (Monotone params)
```

Uniqueness checks: `0x45` and `0x46` each occur once as `0x611c1f70` field
`+4`, and each occurs once as a `0x611ca080` key. Neither occurs in the
`0x611cab38` special-initializer table. Therefore this 1-byte change routes GUI
7 through the exact stock Monotone parameter-list selection without changing
GUI 7, SID `0x157`, the validator, or the `0x611ca080` tables. It does not
repeat v2's cross-talk.

### 3. Blob B: SCP cell label descriptors (unchanged from v3)

Each group is five 36-byte (`0x24`) cell descriptors, `0xb4` bytes total. The
label-fingerprint build proved these IDs are used for displayed labels; the v3
camera result proved that copying them alone does **not** change the live cells
or EXIF. They are retained here so the labels match the newly selected
parameter list.

| SCP copy | i-Finish group (before) | Stock Monotone source |
|---|---|---|
| 1 | `0x611bb618` | `0x611bb90c` |
| 2 | `0x61270e44` | `0x61271138` |
| 3 | `0x6127f530` | `0x6127f824` |

### 4. Blob B: Picture Mode menus (unchanged from v1/v3)

Menu descriptors `0x611af718`, `0x61206bc8`, `0x6128837c`. GUI value 7 is moved
immediately after stock Monotone (GUI value 3), row type changes from icon `3`
to text `4`, and its string ID changes from `0x19c4` to `0x091`. Stock Monotone
keeps its own row.

### 5. Block 1: English labels (unchanged from v1/v3)

| String ID | Stock | Patched |
|---:|---|---|
| `0x091` | `i-Enhance` | `Monochrome II` |
| `0x252` | `@A015@i-Enhance` | `@A015@Monochrome II` |
| `0xca9` | `@A089@i-Enhance` | `@A089@Monochrome II` |

Other language sections are unchanged; camera language must be English.

### Deliberately NOT included

* v1's preset-SCP list rewrite at `0x611c9a26` — camera-disproved.
* v1's custom-setting pointer swap at `0x611c9ac8` / `0x611c9acc` — same failed route.
* v2's GUI-7 setting-ID retarget `0x157 → 0x15c` — camera-disproved (cross-talk).
* any EXIF string patch — source unresolved; renaming `0x0b0`/`0x26a` is only a guess.
* any Art Filter chain, curve, dispatch or code-injection patch.

## Verification performed

```sh
python3 tools/patch_ifinish_full_mono_v4.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFullMono_v4.BIN \
  --version 0x1f00 --report
python3 tools/olyfw.py info E1399999_IFinishFullMono_v4.BIN
python3 tools/olyfw.py verify E1399999_IFinishFullMono_v4.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild has the same SHA-256 `7ba81f…5736`.
* Block 0 head/tail version words are both `0x1f00`.
* Decompressed blob B differs from stock in exactly **169 bytes**: the same
  168 bytes as v3 (three menu lists and three descriptor groups) plus one new
  byte at `0x611c1fc8`.
* Block 1 differs in 60 bytes (three renamed strings plus pointer updates).
* Blocks 2–5 are byte-identical to stock.
* These failed/disproved patches remain byte-identical to stock:
  `0x611c9a26`, `0x611c9ac8`, `0x611c9acc`, and `0x611c22b8`.
* The `0x611ca080` selector records `0x611ca0f8` and `0x611ca104` remain
  byte-identical to stock.

## PROVEN vs INFERRED

**PROVEN:**

* Official 1.6 input checksums and model/flags.
* All addresses, stock bytes, descriptor contents and list contents above.
* Output checksums, deterministic rebuild and exact decompressed byte diff.
* Camera-proven from earlier builds: monochrome rendering, `Monochrome II`
  label, hexadecimal version letters, stable menu/SCP entry and stable
  capture/playback for the label/validator/descriptor-group changes.

**STATIC-PROVEN before the camera test:**

* GUI 7 selected the stock Monotone parameter-setting list (`0x5d6…0x5e4`)
  instead of the i-Finish list (`0x66f…0x675`) through the
  `0x611c1f70 → 0x611ca080 → child +80` path.

**CAMERA-DISPROVED by this build:**

* That the `0x611c1f70 → 0x611ca080 → child +80` parameter list is the live
  source of the visible SCP cells. It is not: the cells were unchanged and one
  blank options page appeared.
* That stock Monotone event callback `0x60debf3b` is unnecessary for the initial
  cells remains unresolved; this patch did not exercise that callback path.
* Any EXIF change. The menu label is still not the EXIF picture-profile source.

**UNRESOLVED:**

* The exact source of the picture-profile name written to EXIF.

## Camera criteria (historical; already tested)

These were the pre-flash criteria; the result is recorded in the Status section.
Do not flash this build again. Restore official 1.6 before any further work.

1. Restore official 1.6 first.
2. Flash `E1399999_IFinishFullMono_v4.BIN` (version screen should read `1.F`).
3. Camera boots normally; no restart on entering Art Filter/Picture Mode or its SCP.
4. The i-Finish position is labelled `Monochrome II`, immediately after stock
   Monotone. Stock Monotone is still present and unchanged.
5. Its SCP no longer shows the i-Finish Effect-strength/Saturation cells, and
   instead shows Monotone cells/options.
6. Stock Monotone's own SCP is unchanged.
7. Capture and playback work normally. No live-view or gallery corruption.
8. Report EXIF picture profile separately; a result of `Monochrome` is expected
   and does not invalidate the settings test.

If any restart, freeze, failed save or gallery corruption occurs, stop and
restore official 1.6 through the card updater.
