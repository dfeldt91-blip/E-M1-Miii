# Custom seventh-look prototype v2 (version 0x3401)

Status: **camera-tested FAIL / DO NOT FLASH.** The user restored official 1.6,
flashed this build, and reported that on the new seventh look the four SCP
adjustments would not change value in Custom's main-menu profile screen and
that changes made through SCP reboot the camera. The assistant has not flashed
anything. Restore official 1.6 and stop testing this build. Neither this
`0x3401` build nor the original `0x3400` build may be used as the base for the
20-look scale-up; see [CUSTOM_SEVEN_PROTOTYPE.md](CUSTOM_SEVEN_PROTOTYPE.md).

## Scope

This is the corrected successor to the failed first prototype. It still adds
one seventh entry to the **stock Custom slot's own `0xd3` base-mode / look
picker**, and still leaves the seven main Picture Mode profiles untouched. The
camera-proven six-look rendering engine from `tools/patch_looks.py --looks` is
unchanged; only its look table grows from six to seven entries.

The build is from official `OLY_E_139_1600_0000_0000.BIN`
(SHA-256 `4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`).

## Artifact

| Item | Value |
| --- | --- |
| Output file | `E1399999_CUSTOM7V2_FAIL_DO_NOT_FLASH.BIN` (gitignored; renamed from `E1399999_CUSTOM7V2.BIN`) |
| Version field | `0x3401` |
| SHA-256 | `4accd438811e0569d75a723ddae21841001d2a57dbef640621cc4734fe45e36a` |
| Builder | `tools/patch_custom_seven.py` |
| Rebuild | `python3 tools/patch_custom_seven.py OLY_E_139_1600_0000_0000.BIN E1399999_CUSTOM7V2_FAIL_DO_NOT_FLASH.BIN` (do not flash) |

The default recipe order is the camera-proven six from `patch_looks.DEFAULT6`
plus `ektar` as the new seventh entry:

`Provia, Portra 400, Velvia, Cl. Chrome, Kodachrome64, CineStill800, Ektar 100`

## What changed

The picker/rendering extension is the same as the first prototype:

* `0xd3` validator list and ALT: 6 -> 7 entries. New GUI value `4`, validator
  compound `{5, 2}`.
* Custom label descriptors and look `gmap`: 6 -> 7 entries; GUI `4` maps to look
  7 (`Ektar 100`).
* Look table: seven 60-byte recipes; the first six are unchanged.
* SCP selector `0x60df4964`: loop bound 6 -> 7; sixth-row table copied to free
  space and extended with a seventh row for GUI `4`.
* Remap `0x611cfdf0`: four generic-SID lists copied to free space and extended
  with GUI `4` -> new virtual SID entries.
* Detail actuator tables: bounds 6 -> 7, each copied and extended with a
  seventh row.

### SID and GUI metadata fix

The first prototype used four clean storage SIDs with no valid GUI option
metadata. Selecting those settings produced wrong ranges and rebooted the
camera. This version uses four **unused low SIDs** from the audited pool in
`docs/V3300_ROUTE_RESEARCH.md`. Each already has a registry record at
`0x604da438`, a unique signed-8-bit property key, converter `0`, and a clean
`{count=1, default=0}` descriptor. Each existing generic registry record is
replaced in place with a copy of the stock SCP option metadata:

| Adjustment | Generic SID | New SID | Property key | Stock record | Replaced record |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sharpness | `0xce` | `0x0259` | `0xe941` | `0x604dba2c` | `0x604ddafc` |
| Contrast | `0xcd` | `0x074c` | `0x3761` | `0x604dbb30` | `0x604e1300` |
| Saturation | `0xcf` | `0x0213` | `0xe1b1` | `0x604dbc20` | `0x604dda0c` |
| Gradation | `0xd0` | `0x02fe` | `0xf171` | `0x604da898` | `0x604de9d4` |

Because the records already exist, no registry count patch is needed. The
replacement SIDs are checked against the stock remap, SCP and detail tables
before they are used, so changing look 7's adjustments cannot move the first
six looks. SIDs `0x136`–`0x13b`, `0x057b`, and the rejected high-SID pool remain
untouched.

Main profile entries 0..5 and the `0x6f` validator, GUI ALT and dial lists are
byte-for-byte unchanged. The Custom slot's own pipeline selection stays at the
camera-proven value `11` used by `--looks`; that is the rendering engine, not a
new main Picture Mode profile.

## Camera result (user report)

The user restored official 1.6, flashed this build, and reported:

* changing the four SCP adjustments on the new seventh look restarts the
  camera;
* in Custom's main-menu profile screen, on the seventh look only, the four SCP
  adjustment values will not change;
* the original six looks were not reported to have this value-change problem.

So copying the stock GUI registry metadata onto unused low SIDs was not enough.
The replacement SIDs remain invalid GUI settings on the write path. This build
is unsafe; do not reflash it, and do not scale it to 20 entries.

### Static cause identified after the report

V2 copied only the primary GUI registry records at `0x604da438`. It did **not**
give the four new SIDs matching records in the second GUI/converter hash based
at `0x6046aa94` / `0x621171a8`. The stock SCP SIDs all have such records:

| SID | second-hash record | `+0x18` callback | `+0x30` callback |
| --- | ---: | ---: | ---: |
| `0xce` | `0x6046cf60` | `0x602d7df0` | `0x602d9dbb` |
| `0xcd` | `0x6046cf24` | `0x602d7df0` | `0x602d9dbb` |
| `0xcf` | `0x6046cf9c` | `0x602d7df0` | `0x602d9dbb` |
| `0xd0` | `0x6046d050` | `0x602d7df0` | `0x602d9dbb` |

Both callbacks lead to `0x602d9cc1`, a Custom-only bank synchronizer that reads
stock `0xcd/0xce/0xcf/0xd0` and writes the values used by Custom's profile
display. The replacement SIDs `0x0259`, `0x074c`, `0x0213` and `0x02fe` have no
second-hash records, so the generic conversion path skips the callbacks. That
explains both symptoms: values do not move in Custom's main-menu screen, and
the SCP/detail write path leaves banked state unsynchronized and reboots.

Appending four converter records is **not** a small patch: the apparent space
after record 323 at `0x6046f684` is live data used by `0x602ccd7b`,
`0x602cd3a4` and `0x602ce022`. A diagnostic build could instead map the seventh
look's SCP cells to stock `0xce/0xcd/0xcf/0xd0`, but that would share values
with look 1 and is not a final seven-look design. No such diagnostic has been
built.

## Static verification performed before the camera test

These checks passed but were insufficient to predict the write-path failure.

* `python3 tools/olyfw.py verify E1399999_CUSTOM7V2.BIN`: round trip OK.
* `python3 tools/olyfw.py info`: all six blocks checksum OK, model `0x1390`,
  version `0x3401`, SHA-256 as listed above.
* Runtime diff: 37 expected runs only; every scratch range was checked all-`0xff`
  in the official base before writing.
* Independent audit PASS: first six `0xd3` validator entries unchanged, new
  compound `{5,2}`, seven-value ALT and `gmap`, SCP base/bound/seventh row,
  remap base and new SID entries, four detail tables and bounds, six label
  descriptors and seven names, CODE6 engine unchanged, look table equal to
  `DEFAULT6 + ektar`.
* Registry audit PASS: all four replacement records exactly match the stock
  option metadata except for the SID; stock source records, registry count,
  property entries and class-7 descriptors are unchanged.
* Isolation PASS: first six main profile entries and the `0x6f`
  validator/ALT/dial lists are unchanged; the builder rejects any replacement
  SID already present in the stock Custom remap/SCP/detail tables.

No flashing or camera testing was performed by the assistant.

## Flash and test (user only) — DO NOT PERFORM FOR THIS BUILD

These were the original pre-flash steps, retained for reproducibility only.
This build is unsafe and must not be flashed again.

1. **Restore official 1.6 first** through the card updater.
2. Delete any old `E1399999*.BIN` from the SD card, especially the unsafe
   `0x3400` and `0x3401` builds.
3. Charge the battery fully.
4. Copy `E1399999_CUSTOM7V2.BIN` to the card as `DCOLYMP/E1399999.BIN`. It must
   be the only `E139….BIN` file on the card.
5. With the camera off, hold **OK** and switch it on to start the card update.
   Wait until the light stops, then power-cycle the camera.
6. Delete `DCOLYMP/E1399999.BIN` from the card afterwards.

Reported observations that disqualify the build:

1. SCP adjustment changes on the new seventh look reboot the camera.
2. The four SCP adjustment values in Custom's main-menu profile screen will not
   change on the seventh look.

Restore official 1.6 immediately and stop testing this build.
