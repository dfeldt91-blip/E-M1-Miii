# Rejected data-only near-mono Custom six-slot build (version 0x3404)

Status: **camera-tested NEGATIVE / DO NOT USE.** The user restored official 1.6
and flashed this build. It produced only minimal colour when Saturation was not
`-2` and did not deliver monochrome. The user explicitly rejected the
near-mono/desaturation approach. Do not continue this route. The assistant has
not flashed anything. Restore official 1.6.

This follows the camera results in
[CUSTOM_SIX_SPLIT.md](CUSTOM_SIX_SPLIT.md) and
[CUSTOM_SIX_SPLIT_MONO.md](CUSTOM_SIX_SPLIT_MONO.md). The failed `0x3403` hook
rewrote the selector key at `0x603def82`, but bypassed the camera-proven
render hook at `0x603def9a → 0x600d5a00` (`CODE6`). This proposal instead keeps
`CODE6` unchanged and only changes look-table data that `CODE6` already reads.

## Important limitation

This is a **near-mono, data-only** approach, not a true pipeline-5 Monotone
render:

* it drives the existing colour HSL engine to minimum saturation;
* `Mono`, `Mono 2` and `Mono 3` would still show the colour-style SCP cells,
  including Saturation, and `Mono`/`Mono 2` would still lack Color Filter and
  Monochrome Color;
* EXIF/renderer metadata may still describe a colour picture mode;
* the only benefit is that the three entries should look black-and-white or
  nearly black-and-white without any new hook, SID or registry edit.

## Artifact

| Item | Value |
| --- | --- |
| Output file | `E1399999_CUSTOM6NEARMONO_MINCOLOR_DO_NOT_USE.BIN` (gitignored; renamed from `E1399999_CUSTOM6NEARMONO.BIN`) |
| Version field | `0x3404` |
| SHA-256 | `a0e1bb8104d8dedc9500c7de8c8364dc3082cd411cf1f043adfa1394cddd6a55` |
| Builder | `tools/patch_custom_six_split_near_mono.py` |
| Rebuild | `python3 tools/patch_custom_six_split_near_mono.py OLY_E_139_1600_0000_0000.BIN E1399999_CUSTOM6NEARMONO_MINCOLOR_DO_NOT_USE.BIN` (do not use) |

## Exact proposed changes

Start from the same six-slot layout as `0x3402`:

| Menu position | `0xd3` GUI | Validator compound | Label |
| ---: | ---: | --- | --- |
| 1 | `7` | `{7,0}` | `Natural` |
| 2 | `0` | `{1,0}` | `Natural 2` |
| 3 | `1` | `{2,0}` | `Natural 3` |
| 4 | `2` | `{5,0}` | `Mono` |
| 5 | `5` | `{5,2}` | `Mono 2` |
| 6 | `3` | `{5,1}` | `Mono 3` |

Keep Custom's main `0x6f` pipeline at the camera-proven value `11`, keep the
`0x603def9a → 0x600d5a00` hook, and do **not** add the `0x603def82` hook.

Then apply 14 runtime-byte changes:

| Address | Current | Proposed | Meaning |
| ---: | ---: | ---: | --- |
| `0x600d5a8f` | `05` | `03` | `gmap[3]`: GUI `3` uses look row 3 |
| `0x600d5a91` | `04` | `03` | `gmap[5]`: GUI `5` uses look row 3 |
| `0x600d5b78`–`0x600d5b83` | `00` × 12 | `fb` × 12 | row 3 saturation sectors 0–11 = `-5` |

Condensed:

```text
0x600d5a8c:  01 02 03 05 00 04 00 00
          -> 01 02 03 03 00 03 00 00

0x600d5b78:  00 00 00 00 00 00 00 00 00 00 00 00
          -> fb fb fb fb fb fb fb fb fb fb fb fb
```

`0xfb` is signed `-5`, the maximum negative saturation in the existing HSL
recipe range. Row 3's hue and lightness bytes are already all zero, so the
change is purely desaturation. The stock builder at `0x603dedae` executes
`EXTB d2`, so `0xfb` is consumed as `-5`, not unsigned `251`.

`gmap[7]`, `gmap[0]` and `gmap[1]` remain `0`, `1`, `2`, so GUI `7`, `0`, `1`
keep their existing colour look rows.

## Why this is the smallest next experiment

* No new hook, no `0x603def82` patch, no CODE6 change.
* No new SID, registry record, converter record, remap, SCP or detail edit.
* No change to the seven main Picture Mode profiles outside Custom's existing
  pipeline entry.
* Only two gmap bytes and twelve look-table bytes change.
* All six labels, settings and independent virtual IDs remain as in the
  boot-safe six-look engine.

## Static verification performed

* `python3 tools/olyfw.py verify E1399999_CUSTOM6NEARMONO_MINCOLOR_DO_NOT_USE.BIN`: round trip OK.
* `python3 tools/olyfw.py info`: all six blocks checksum OK, model `0x1390`,
  version `0x3404`, SHA-256 as listed above.
* Runtime diff: 11 expected runs only. The 14 changed bytes are inside the
  existing six-look stub window, so no new runtime diff run was added.
* Hook audit PASS: `0x603def82` is stock (`a5 0b c9 36 f8`), the old `0x3403`
  stub area at `0x600db000` is still all `0xff`, and the `CODE6` hook/body at
  `0x603def9a`/`0x600d5a00` are unchanged.
* Data audit PASS: `gmap` is `[1,2,3,3,0,3,0,0]`, row 3 saturation is twelve
  `0xfb` bytes, rows 0, 1, 2, 4 and 5 remain neutral, and row 3 hue/lightness
  remain zero.
* Main-profile isolation PASS: first six main Picture Mode entries and the `0x6f`
  validator/ALT/dial lists are unchanged; the Custom pipeline stays at the
  camera-proven value `11`.
* Validator/label audits PASS: distinct compounds and all six label lists are
  unchanged from the boot-safe six-look engine.
* Write-path isolation PASS: registry count, all former replacement registry
  records, the property table, class-7 descriptors and the second
  GUI/converter hash are byte-for-byte unchanged.

No flashing or camera testing was performed by the assistant.

## Camera result (user report)

The user restored official 1.6, flashed this build, and reported:

* there is **very minimal colour when Saturation is not `-2`**;
* the result is still not true monochrome;
* the near-mono/desaturation approach is explicitly rejected.

This is a negative result and the route is closed. Do not reflash this build and
do not build a stronger desaturation variant such as `0x80` (`-128`). The user's
requirement is real pipeline-5 Monotone rendering, not visual desaturation.

Only true-mono pipeline investigation continues; see
[TRUE_MONO_HOOK_TRACE.md](TRUE_MONO_HOOK_TRACE.md). No byte-safe true-mono hook
has been proven. Restore official 1.6 and keep all `E1399999*.BIN` files off the
card until a true-mono candidate is explicitly approved.
