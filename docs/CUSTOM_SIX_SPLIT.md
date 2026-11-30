# Custom six-slot 3-colour / 3-monochrome prototype (version 0x3402)

Status: **camera-tested NEGATIVE for the intended mono split; DO NOT USE.**
The user restored official 1.6, flashed this build, and reported that it boots
with the six expected labels but all six entries render in colour. The two
converted mono slots also lack the stock monochrome cells, as expected. The
assistant has not flashed anything. Restore official 1.6 when finished. The
seventh-entry builds `0x3400` and `0x3401` remain unsafe; see
[CUSTOM_SEVEN_PROTOTYPE.md](CUSTOM_SEVEN_PROTOTYPE.md) and
[CUSTOM_SEVEN_PROTOTYPE_V2.md](CUSTOM_SEVEN_PROTOTYPE_V2.md).

## Scope

This repurposes the six existing entries in the stock Custom slot's own `0xd3`
base-mode / look picker. It does **not** add a seventh entry, a new main Picture
Mode, a new virtual SID, or a registry record. Main Picture Mode entries 0..6
and the `0x6f` validator/ALT/dial lists are untouched.

The build is from official `OLY_E_139_1600_0000_0000.BIN`
(SHA-256 `4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`).

## Layout

Custom's proven menu order is `0xd3` GUI values `{7,0,1,2,5,3}`. This build
changes it to three colour entries followed by three monochrome entries:

| Menu position | `0xd3` GUI | Validator compound | Label | Rendering |
| ---: | ---: | --- | --- | --- |
| 1 | `7` | `{7,0}` unchanged | `Natural` | stock i-Enhance colour base + neutral recipe |
| 2 | `0` | `{1,0}` unchanged | `Natural 2` | stock Vivid colour base + neutral recipe |
| 3 | `1` | `{2,0}` unchanged | `Natural 3` | stock Natural colour base + neutral recipe |
| 4 | `2` | `{3,0}` → `{5,0}` | `Mono` | Monotone pipeline, filter 0 |
| 5 | `5` | `{4,0}` → `{5,2}` | `Mono 2` | Monotone pipeline, filter 2 |
| 6 | `3` | `{5,1}` unchanged | `Mono 3` | stock Monotone pipeline |

All six recipes in the colour engine's look table use the zeroed neutral
`provia` recipe, so the only colour difference comes from the three retained
stock colour pipelines. Only one position (GUI `1`) is the literal stock
Natural pipeline; the other two are colour-neutral variants. That is required
because the validator reverse lookup needs six distinct compounds, so three
slots cannot all be `{2,0}`.

The two converted mono slots keep their original Muted/Portrait SCP, remap and
detail virtual IDs. They remain independent and valid, but they may show a
Saturation cell that is inert under a monochrome pipeline. No new SIDs, no
registry edits and no converter changes are used, so the write path that failed
in `0x3400`/`0x3401` is not touched.

## Why this is safer than the seventh-entry builds

* The camera-proven six-look engine and six GUI values are unchanged.
* Every GUI value already has valid property storage, GUI registry metadata,
  remap rows, SCP rows and detail rows.
* Only two 64-byte validator compounds are changed, and both use Monotone
  filters that were already exercised in the old compound experiments.
* No registry count, property key, descriptor, converter or virtual SID is
  created or repointed.

## Artifact

| Item | Value |
| --- | --- |
| Output file | `E1399999_CUSTOM6SPLIT_ALLCOLOR_DO_NOT_USE.BIN` (gitignored; renamed from `E1399999_CUSTOM6SPLIT.BIN`) |
| Version field | `0x3402` |
| SHA-256 | `130a00ac38b4a2f7cdbb7df3e6b1751f038f33eb055ccabcc009fd5ea10a656a` |
| Builder | `tools/patch_custom_six_split.py` |
| Rebuild | `python3 tools/patch_custom_six_split.py OLY_E_139_1600_0000_0000.BIN E1399999_CUSTOM6SPLIT_ALLCOLOR_DO_NOT_USE.BIN` (do not use) |

## Static verification performed

* `python3 tools/olyfw.py verify E1399999_CUSTOM6SPLIT.BIN`: round trip OK.
* `python3 tools/olyfw.py info`: all six blocks checksum OK, model `0x1390`,
  version `0x3402`, SHA-256 as listed above.
* Runtime diff: 11 expected runs only — the six-look engine/look table/names,
  the five-byte colour-builder jump, Custom's 64-byte pipeline entry, six label
  lists, and the two changed validator compounds.
* Main-profile isolation PASS: first six main Picture Mode entries and the `0x6f`
  validator/ALT/dial lists are unchanged; the Custom pipeline stays at the
  camera-proven value `11`.
* Engine audit PASS: CODE6 and the six-look `gmap` are unchanged; all six look
  rows use the neutral `provia` recipe; all six label lists point to the exact
  new names.
* Validator audit PASS: compounds are `{7,0}`, `{1,0}`, `{2,0}`, `{5,0}`,
  `{5,2}`, `{5,1}` in menu order; `0xd3` ALT and validator record are unchanged.
* Write-path isolation PASS: registry count, all stock and former replacement
  registry records, the entire property table and the class-7 descriptor region
  are byte-for-byte unchanged.

No flashing or camera testing was performed by the assistant.

## Camera result (user report)

The user restored official 1.6, flashed this build, and reported:

* the camera boots;
* Custom's picker shows exactly six labels: `Natural`, `Natural 2`,
  `Natural 3`, `Mono`, `Mono 2`, `Mono 3`;
* **all six entries render in colour**; the two converted mono slots are not
  black and white;
* `Mono` and `Mono 2` do not expose the stock monochrome cells, as predicted.

No reboot was reported. The build is therefore boot-safe in this test, but it
is a negative result for the intended 3-colour / 3-mono split. The cause is that
the camera-proven six-look engine changes Custom's main `0x6f` pipeline to
`11`, so the `0xd3` validator compound no longer selects the monochrome render
pipeline; the HSL colour engine handles every slot. Changing `{3,0}`/`{4,0}` to
`{5,0}`/`{5,2}` only changed the base-compound metadata, not the rendering
pipeline. An experimental render-only true-mono follow-up (`0x3403`) was also
camera-negative; see [CUSTOM_SIX_SPLIT_MONO.md](CUSTOM_SIX_SPLIT_MONO.md).

## Flash and test (user only) — DO NOT USE THIS BUILD

These steps are retained for reproducibility only. This build boots but does
not deliver the requested split, so it should not be flashed again.

1. **Restore official 1.6 first** through the card updater.
2. Delete any old `E1399999*.BIN` from the SD card, especially the unsafe
   `0x3400` and `0x3401` builds.
3. Charge the battery fully.
4. Copy `E1399999_CUSTOM6SPLIT.BIN` to the card as
   `DCOLYMP/E1399999.BIN`. It must be the only `E139….BIN` file on the card.
5. With the camera off, hold **OK** and switch it on to start the card update.
   Wait until the light stops, then power-cycle the camera.
6. Delete `DCOLYMP/E1399999.BIN` from the card afterwards.

Please report:

1. Does the camera boot, and what does the version screen show?
2. Does Custom's picker still show six entries, labelled Natural, Natural 2,
   Natural 3, Mono, Mono 2 and Mono 3?
3. Do the first three render in colour and the last three in black and white?
4. Do Contrast, Sharpness, Saturation and Gradation still change value and
   hold independently for every entry?
5. Does selecting any entry or changing any SCP setting reboot the camera?

If the camera restarts, boots oddly, or any stock look regresses, restore
official 1.6 immediately and stop testing this build.
