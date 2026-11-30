# Custom-slot monochrome build v12 (version `0x2700` / displayed `2.7`)

Status: **CANCELED by user — do not use or flash**. The build and verification
records below are kept only as an audit trail. It does not implement the
requested architecture. Restore official 1.6 before any camera test; the user
performs all flashing.

## What this is

This is Candidate A from
[`CUSTOM_PICTURE_PROFILE_PROBE.md`](CUSTOM_PICTURE_PROFILE_PROBE.md), built on
the camera-passed v10 baseline rather than the untested v11.

It keeps every v10 patch (i-Finish `{5,0}` / "Monochrome II") and adds one
change: stock Custom validator slot 6 is changed from `{6,0}` to `{5,1}`, the
stock Monotone compound. The main-menu GUI value stays `6`, so the slot is
still selected as **Custom**; no label/string patch was added.

The Custom `0xd3` base/SCP path is untouched. Its cells still follow the
currently selected `0xd3` base value; this is INFERRED and must be checked on
the camera.

## Build

```text
input   OLY_E_139_1600_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
base    E1399999_IFinishFullMono_v10.BIN
base sha256 2aed61e96339509150fe0878c4134353de8a0f0a3c207e5f15297fef3392b284

script  tools/patch_custom_mono_v12.py
output  E1399999_CustomMono_v12.BIN
sha256  3de29049a835d9474664474b01a9d773348417a894fec599b428f2675c28521e
version 0x2700
```

Command used:

```sh
python3 tools/patch_custom_mono_v12.py \
  OLY_E_139_1600_0000_0000.BIN \
  E1399999_CustomMono_v12.BIN \
  --version 0x2700 --report
```

## Verification

| Check | Result |
|---|---|
| Input block checksums | OK (builder refuses bad input) |
| Output block checksums | OK |
| `python3 tools/olyfw.py verify E1399999_CustomMono_v12.BIN` | `round trip OK: rebuilt file is byte-identical` |
| Deterministic rebuild to a second path | SHA-256 identical, `cmp` identical |
| Block count / size | 6 blocks, `109838336` bytes, unchanged |
| Decoded blob B v10 → v12 | 0 bytes changed |
| Decoded block 1 v10 → v12 | 0 bytes changed |
| Decoded blocks 2–5 v10 → v12 | 0 bytes changed |
| Decoded block 0 v10 → v12 | 2 bytes changed |

Raw file diff from official 1.6 is `398968` bytes, essentially the inherited
v10 blob-B/language repack; the decoded blob-B delta from official remains
`139` bytes, identical to v10.

## Exact v10 → v12 delta

Raw `.BIN` offsets (block 0 is scrambled, so raw and decoded offsets differ):

| Raw offset | Old | New | Meaning |
|---:|---:|---:|---|
| `0x00000011` | `25` | `27` | block 0 head version high byte `0x2500 → 0x2700` |
| `0x0049b676` | `f9` | `fa` | scrambled byte for decoded `0x604bc674` |
| `0x0049b67b` | `ff` | `fe` | scrambled byte for decoded `0x604bc678` |
| `0x019ffff1` | `25` | `27` | block 0 tail version high byte |
| `0x019ffffd` | `55` | `51` | block 0 tail checksum byte |

Decoded semantics:

| Runtime address | File offset in plain block 0 | Old | New | Meaning |
|---:|---:|---:|---:|---|
| `0x604bc674` | `0x49b654` | `06` | `05` | Custom pipeline `6 → 5` |
| `0x604bc678` | `0x49b658` | `00` | `01` | Custom filter `0 → 1` |

So the only functional change is:

```text
setting 0x6f, slot 6 (GUI 6 / Custom): {6,0} -> {5,1}
```

Asserted unchanged:

- v10 i-Finish slot 0 remains `{5,0}` / GUI `7`;
- stock Monotone slot 5 remains `{5,1}` / GUI `3`;
- ALT/GUI list remains stock (`7,0,1,2,5,3,6,...`);
- Custom name row still uses string sid `0x5f` (`"Custom"`);
- no v11 map1 correction;
- no `0xd3` default/remap/SCP patch;
- no Art Filter, dispatch, code injection or EXIF patch.

## Why `{5,1}` instead of `{5,0}`

Validator reverse lookup returns `ALT[first_match]`. With Custom `{5,1}`,
reverse lookup finds stock Monotone slot 5 first and returns GUI `3`, which is
the desired Monochrome identity. If Custom were `{5,0}` on top of v10, both
i-Finish and Custom would be `{5,0}` and reverse lookup would return
i-Finish's GUI `7` first. EXIF should therefore remain consistent with stock
Monochrome; this is INFERRED from the proven reverse-lookup order, not a
literal EXIF patch.

## Camera-test gate

Before testing:

1. Restore official 1.6 on the camera.
2. Flash `E1399999_CustomMono_v12.BIN` (user only).
3. Check main criteria first:
   - main Picture Mode menu shows the Custom row;
   - selecting Custom produces black & white;
   - Contrast and Gradation still work;
   - stock Monotone and v10 i-Finish/"Monochrome II" do not cross-talk.
4. Then record residual behavior:
   - whether the Custom SCP still shows the current `0xd3` base cells;
   - whether Color Filter / Monochrome Color appear only when `0xd3 = 3`;
   - EXIF PictureMode value.

Do not treat the SCP/default behavior as PROVEN until the camera confirms it.
