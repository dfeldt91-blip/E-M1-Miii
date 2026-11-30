# Custom seventh-look prototype (version 0x3400)

Status: **camera-tested PARTIAL FAIL / DO NOT FLASH.** The user restored official
1.6, flashed this build, and reported that the seventh picker entry and its look
work, but the new SCP settings are invalid and selecting those settings reboots
the camera. The assistant has not flashed anything. Restore official 1.6 and do
not use this build or scale it to 20 entries.

## Scope

This adds one seventh entry to the **stock Custom slot's own `0xd3` base-mode /
look picker**. It does **not** add a main Picture Mode and does not modify the
seven main profiles. The camera-proven six-look rendering engine from
`tools/patch_looks.py --looks` is reused unchanged; only its look table grows
from six to seven entries.

The build is from official `OLY_E_139_1600_0000_0000.BIN`
(SHA-256 `4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`).

## Artifact

| Item | Value |
| --- | --- |
| Output file | `E1399999_CUSTOM7_FAIL_DO_NOT_FLASH.BIN` (gitignored; renamed from `E1399999_CUSTOM7.BIN`) |
| Version field | `0x3400` (expected display `3.4`) |
| SHA-256 | `01a8983c6737a4a3c919eadc0839083e5f0c7ec7e8b2a9b574c0b42e55d28d60` |
| Builder | `tools/patch_custom_seven.py` |
| Rebuild | `python3 tools/patch_custom_seven.py OLY_E_139_1600_0000_0000.BIN E1399999_CUSTOM7.BIN` |

The default recipe order is the camera-proven six from `patch_looks.DEFAULT6`
plus `ektar` as the new seventh entry:

`Provia, Portra 400, Velvia, Cl. Chrome, Kodachrome64, CineStill800, Ektar 100`

Use `--looks k1,k2,k3,k4,k5,k6,k7` to choose a different set from
`tools/looks_library.py`.

## What changed

* `0xd3` validator list and ALT: 6 -> 7 entries. New GUI value `4`, unique
  compound `{5, 2}` (Monotone + filter 2), used before by `--all31` but not
  camera-proven in this seven-entry arrangement.
* Custom label descriptors and look `gmap`: 6 -> 7 entries; GUI `4` maps to
  look 7 (`Ektar 100`).
* Look table: seven 60-byte recipes; the first six are unchanged from the
  camera-proven `--looks` defaults.
* SCP selector `0x60df4964`: loop bound `6` -> `7`; six-row table at
  `0x611c9ac4` copied to free space and extended with a seventh row for GUI
  `4`.
* Remap `0x611cfdf0`: four generic-SID lists copied to free space and extended
  with GUI `4` -> fresh virtual SID entries.
* Detail actuator tables at `0x611d6548`, `0x611d65c0`, `0x611d6638`,
  `0x611d67d0`: bounds `6` -> `7`, each copied and extended with a seventh
  row.

The four **new, independent** adjustment SIDs are clean signed-8-bit property
IDs with converter `0` and `{count=1, default=0}` descriptors:

| Adjustment | Generic SID | New virtual SID |
| --- | --- | --- |
| Sharpness | `0xce` | `0x006e` |
| Contrast | `0xcd` | `0x0732` |
| Saturation | `0xcf` | `0x06f3` |
| Gradation | `0xd0` | `0x06f5` |

These are not reused by any stock look, so changing them on look 7 should not
change the six stock entries. SIDs `0x136`-`0x13b`, `0x057b`, and the rejected
high-SID pool are untouched.

The `0x6f` validator, GUI ALT and dial lists are byte-for-byte unchanged, and
main profile entries 0..5 are untouched. The Custom slot's pipeline selection
remains the camera-proven value `11`; that is the look-rendering engine.

## Camera result (user report)

The user restored official 1.6, flashed this build, and reported:

* camera boots normally;
* Custom's Picture Profile picker shows **seven** entries — Provia, Portra 400,
  Velvia, Cl. Chrome, Kodachrome64, CineStill800, and `Ektar 100`;
* selecting the seventh entry changes the rendered look;
* Contrast, Sharpness, Saturation and Gradation controls are present, but their
  option sets are wrong — Sharpness only offers `+1`/`+2`, Contrast and
  Saturation are stuck at `+2`, Gradation has no options, and all values display
  as `0`;
* **selecting the settings from SCP caused the camera to reboot.**

So the picker/rendering extension is proven, but the fresh virtual SIDs are
**not valid GUI settings**. This build is unsafe; do not reflash it. The
20-look scale-up must not reuse this SID scheme unchanged.

### Likely cause identified after the report

The static audit had verified the property table, class-7 descriptors and
converter `0`, but missed the **GUI registry records** at `0x604da438`
(20-byte records, `0x58e` records total). Stock adjustment SIDs have the correct
option metadata; the fresh SIDs do not:

| SID | Registry record | `stride` | `total` | `unk` | option list bytes |
| --- | --- | --- | --- | --- | --- |
| `0xce` Sharpness | `0x604dba2c` | `0xa` | `2` | `0x401` | `fe ff ff ff 00 00 01 00` |
| `0xcd` Contrast | `0x604dbb30` | `0xa` | `2` | `0x401` | `fe ff ff ff 00 00 01 00` |
| `0xcf` Saturation | `0x604dbc20` | `0xa` | `2` | `0x401` | `fe ff ff ff 00 00 01 00` |
| `0xd0` Gradation | `0x604da898` | `0x100` | `0x40` | `0x600` | `0x604bd4f4` / `0x604ae934` |
| `0x006e` new Sharpness | `0x604dcad0` | `0x2` | `1` | `0x100` | `01 00 01 04` |
| `0x0732` new Contrast | `0x604e11e8` | `0x1` | `1` | `0x100` | `00 00 01 00` |
| `0x06f3`, `0x06f5` | no matching registry record found | — | — | — | — |

Any new build must give the virtual SIDs the same GUI option metadata as their
stock counterparts, not merely clean signed-8-bit property storage. Registry
record count patches would be needed if new records are appended; see
`docs/V3300_ROUTE_RESEARCH.md` (counts at `0x602dc792` and `0x602cc4e4`).
Camera testing of the corrected v2 build showed that copying primary registry
metadata onto replacement SIDs is necessary but still insufficient: the seventh
look's SCP values would not change and SCP edits rebooted. The further cause is
missing second-hash/converter records at `0x6046aa94`/`0x621171a8`; see
[CUSTOM_SEVEN_PROTOTYPE_V2.md](CUSTOM_SEVEN_PROTOTYPE_V2.md).

## Static verification performed

* `python3 tools/olyfw.py verify E1399999_CUSTOM7.BIN`: round trip OK.
* `python3 tools/olyfw.py info`: all six blocks checksum OK, model `0x1390`,
  main version `0x3400`.
* Runtime diff: 33 expected runs only; all scratch ranges checked all-`0xff`
  in the official base before writing.
* Independent table audit: 0xd3 validator ALT/stride/compound, `gmap`,
  SCP base/bound/new row, remap base/list lengths/new SID entries, all four
  detail tables/bounds/seventh rows, all six label descriptors/count/names,
  fresh SID property descriptors, and unchanged main `0x6f` regions all PASS.

## Flash and test (user only) — DO NOT PERFORM FOR THIS BUILD

These were the original pre-flash steps. They are retained for reproducibility
only; this build is unsafe and must not be flashed again.

1. **Restore official 1.6 first** through the card updater.
2. Charge the battery fully.
3. Copy `E1399999_CUSTOM7.BIN` to the SD card as
   `DCOLYMP/E1399999.BIN`. It must be the only `E139….BIN` file on the card.
4. With the camera off, hold **OK** and switch it on to start the card update.
   Wait until the light stops, then power-cycle the camera.
5. Delete `DCOLYMP/E1399999.BIN` from the card afterwards.

Report these observations:

1. Does the camera boot, and does the version screen show `3.4`?
2. Does Custom's base-mode/look picker now show a **seventh** entry named
   `Ektar 100`?
3. Does selecting it change the rendered look (not just the name) and **not**
   restart the camera? This is the main risk inherited from `--all31`.
4. Do Contrast, Sharpness, Saturation and Gradation appear for the seventh
   entry? Change each one, switch back to the first six, and confirm their
   values are unchanged.
5. If the camera restarts, boots oddly, or any stock look regresses, restore
   official 1.6 immediately and stop testing this build.
