# Experimental true-mono pipeline hook for Custom six-slot split (version 0x3403)

Status: **camera-tested NEGATIVE for the intended true-mono rendering; DO NOT
USE.** The user restored official 1.6, flashed this build, and reported that it
boots cleanly with the six correct labels, settings change and vary
independently, and nothing reboots — but all six entries still render in
colour. The assistant has not flashed anything. Restore official 1.6 when
finished. This version is boot-safe and settings-safe in the user's test, but
the hook did not affect the image-render pipeline.

This follows the camera-negative `0x3402` build in
[CUSTOM_SIX_SPLIT.md](CUSTOM_SIX_SPLIT.md). That build booted with the correct
six labels but rendered all six entries in colour, because the six-look engine
sets Custom's main `0x6f` pipeline to `11`, overriding the `0xd3` validator
compound. This version adds a render-only hook to force the mono entries back
to pipeline key `5`.

## What the hook does

The hook is in the decompressed runtime image only:

* `0x603def82`: 5-byte `JMP 0x600db000`
  (`dc 7e c0 cf ff`), replacing the stock `a5 0b c9 36 f8`.
* `0x600db000`: 159-byte stub, verified all `0xff` in official 1.6.
* The hook itself adds no PM-table, CODE6, main-`0x6f`, registry, remap, SCP or
  detail-table edits beyond the `0x3402` base build.

The stub reads main `0x6f` and `0xd3` through the camera-proven getter
`0x602ca6a5`. When `0x6f == 6` (Custom) and `0xd3` is a target mono value, it
rewrites the pipeline selector key to `5` and the filter as follows:

| `0xd3` GUI | Label | Key | Filter |
| ---: | --- | ---: | ---: |
| `2` | `Mono` | `5` | `0` |
| `5` | `Mono 2` | `5` | `2` |
| `3` | `Mono 3` | `5` | `1` |

It then jumps directly to `0x603defc5`, bypassing the stock `J+60` gate.

For non-target values the original selector state is restored:

* stock key `11` resumes at `0x603def89`;
* other keys resume at `0x603defba`.

So GUI `7`, `0`, `1` should keep the existing pipeline-11 colour rendering.

## Known limitations and risks

* **Experimental:** the gate bypass at `J+60` is deliberate but not validated.
* **Object mutation:** the stub rewrites the selector object's key and filter.
  Stale-object persistence is not fully proven.
* **Getter side effects:** calling `0x602ca6a5` twice at this exact point is
  statically plausible but not camera-proven here.
* **Render-only:** GUI `2`/`5` still have their original Muted/Portrait SCP
  cells, including Saturation and without Color Filter/Monochrome Color. GUI
  `3` keeps the full stock monochrome cells.
* The previous `0x3402` build is camera-negative; do not reuse it.

## Artifact

| Item | Value |
| --- | --- |
| Output file | `E1399999_CUSTOM6MONO_ALLCOLOR_DO_NOT_USE.BIN` (gitignored; renamed from `E1399999_CUSTOM6MONO.BIN`) |
| Version field | `0x3403` |
| SHA-256 | `10f5da896d30e6df03e09a86081ad8993dbe367c6e33dd1d92f99ddf392be837` |
| Builder | `tools/patch_custom_six_split_mono.py` |
| Rebuild | `python3 tools/patch_custom_six_split_mono.py OLY_E_139_1600_0000_0000.BIN E1399999_CUSTOM6MONO_ALLCOLOR_DO_NOT_USE.BIN` (do not use) |

## Static verification performed

* `python3 tools/olyfw.py verify E1399999_CUSTOM6MONO_ALLCOLOR_DO_NOT_USE.BIN`: round trip OK.
* `python3 tools/olyfw.py info`: all six blocks checksum OK, model `0x1390`,
  version `0x3403`, SHA-256 as listed above.
* Runtime diff: 13 expected runs only — the six-look engine/look table/names,
  the five-byte colour-builder jump, Custom's 64-byte pipeline entry, six label
  lists, the two changed validator compounds, the five-byte pipeline hook JMP,
  and the 159-byte hook stub.
* Hook audit PASS: stock site bytes `a5 0b c9 36 f8`, output bytes
  `dc 7e c0 cf ff`, decoder target `0x600db000`, stub area all `0xff` in
  official 1.6, stub bytes exact, and all three resume jumps exact
  (`0x603defc5`, `0x603defba`, `0x603def89`).
* Main-profile isolation PASS: first six main Picture Mode entries and the `0x6f`
  validator/ALT/dial lists are unchanged; the Custom pipeline stays at the
  camera-proven value `11`.
* Engine audit PASS: CODE6 and the six-look `gmap` are unchanged; all six look
  rows use the neutral `provia` recipe; all six label lists point to the exact
  new names.
* Validator audit PASS: compounds are `{7,0}`, `{1,0}`, `{2,0}`, `{5,0}`,
  `{5,2}`, `{5,1}` in menu order; `0xd3` ALT and validator record are unchanged.
* Write-path isolation PASS: registry count, all stock and former replacement
  registry records, the entire property table, the class-7 descriptor region
  and the second GUI/converter hash are byte-for-byte unchanged.

No flashing or camera testing was performed by the assistant.

## Camera result (user report)

The user restored official 1.6, flashed this build, and reported:

* the camera boots normally;
* Custom's picker shows exactly six labels: `Natural`, `Natural 2`,
  `Natural 3`, `Mono`, `Mono 2`, `Mono 3`;
* Contrast, Sharpness, Saturation and Gradation change and vary independently
  between entries, and return correctly when switching back;
* no reboot or odd behaviour was observed;
* **all six entries still render in colour**;
* `Mono 3` keeps the original Monotone SCP cells; `Mono` and `Mono 2` do not,
  as predicted.

This is a clear negative result for the intended true-mono split. The hook bytes
were correct and the build was well-behaved, but `0x603def82` is evidently not
the effective image-render dispatch for Custom pipeline `11`, or the rewritten
selector key/filter is not consumed by the renderer. Do not reflash this build.

### Static conclusion after the report

The hook replaced the stock pipeline-11 selector bytes at `0x603def82`
(`a5 0b c9 36 f8`) with `JMP 0x600db000`, then resumed at the generic body
`0x603defc5`. In doing so it bypassed the camera-proven render hook at
`0x603def9a` (`CALL 0x603ded29` → `JMP 0x600d5a00`, `CODE6`). That is the only
site already shown to change Custom rendering.

The generic path entered by the failed stub dispatches by the rewritten key via
table `0x6053e004` (key `5` → `0x603de761`), but it consumes upstream request
state such as `+1800`, `+1804`, `+1808`, `+1809` and `+1816`. Those fields were
already prepared from pipeline-11 state before `0x603dfff8 CALL 0x603def13`; the
late key/filter rewrite did not repair them. The camera result matches that:
labels and settings worked, but rendering did not.

A later data-only desaturation follow-up was also camera-negative and was
explicitly rejected by the user; see
[CUSTOM_SIX_SPLIT_NEAR_MONO.md](CUSTOM_SIX_SPLIT_NEAR_MONO.md). The user requires
true pipeline-5 Monotone rendering, not visual desaturation. The full true-mono
trace is in [TRUE_MONO_HOOK_TRACE.md](TRUE_MONO_HOOK_TRACE.md).

## Flash and test (user only) — DO NOT USE THIS BUILD

These steps are retained for reproducibility only. This build boots cleanly but
does not deliver the requested rendering, so it should not be flashed again.

1. **Restore official 1.6 first** through the card updater.
2. Delete all other `E1399999*.BIN` files from the card, especially the
   unsafe `0x3400`/`0x3401` builds and the camera-negative `0x3402`/`0x3403`
   builds.
3. Charge the battery fully.
4. Copy `E1399999_CUSTOM6MONO_ALLCOLOR_DO_NOT_USE.BIN` to the card as
   `DCOLYMP/E1399999.BIN`. It must be the only `E139….BIN` file on the card.
5. With the camera off, hold **OK** and switch it on to start the card update.
   Wait until the light stops, then power-cycle the camera.
6. Delete `DCOLYMP/E1399999.BIN` from the card afterwards.

Please report:

1. Does the camera boot, and what does the version screen show?
2. Do the six labels still read Natural, Natural 2, Natural 3, Mono, Mono 2,
   Mono 3?
3. Are the first three in colour and the last three in black and white?
4. After selecting a mono entry, can you return to each colour entry and still
   get colour rendering? This specifically checks for a stale forced key.
5. Do Contrast, Sharpness, Saturation and Gradation still change value and
   hold independently for every entry?
6. Does selecting any entry or changing any SCP setting reboot the camera?

If the camera boot-loops, reboots on selection, leaves a colour slot stuck in
monochrome, or regresses any stock look, restore official 1.6 immediately and
stop testing this build.
