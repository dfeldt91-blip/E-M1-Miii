# `0x3D00` full-redesign research candidate — deterministic, incomplete, DO NOT FLASH

Status: **research artifact only**. The assistant did not flash it and did not
camera-test it. It is deterministic and emulator-clean, but it is **not** the
complete seven-slot Custom redesign because the compound picture-tuning bundle
still has no proven per-slot physical storage.

The user must restore official E-M1 Mark III 1.6 before any camera work. No
build from this family should be flashed while looking for the final fix.

## Artifact

```text
path:   /private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/E1399999_SevenCustomSlots_v3D00_fullRedesign.BIN
sha256: eef64324cb442db05223af67072c896623d7eb22aaf96cf91fe1b98d9474a7cb
size:   109838336 bytes
label:  0x3d00
```

Builder:

```text
tools/patch_seven_custom_slots_v3d00.py
```

Official base only:

```text
OLY_E_139_1600_0000_0000.BIN
sha256: 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

## Deterministic checks — PROVEN

All checks below were run locally; none involves the camera.

- Base SHA-256 matches the supported official 1.6 image.
- All six firmware block checksums are OK.
- `python3 tools/olyfw.py verify <candidate>`: `round trip OK: rebuilt file is byte-identical`.
- Main block version is `0x3d00`; blocks 1–5 keep stock versions.
- Blob B expands and repacks stock-identically before editing; the edited blob
  re-expands to the exact intended logical image.
- Reserved region `0x600d7000..0x600d77ff` is untouched.
- Main plaintext diff is confined to the validator words, hooks, banks,
  descriptor/property rows, synthesized names, synchronizer, and blob B.
- Byte-identical rebuild: independent rebuild produced the same SHA-256
  `eef64324cb442db05223af67072c896623d7eb22aaf96cf91fe1b98d9474a7cb`.
- Raw-file diff is `1,616,995` bytes in `50,720` ranges. This is blob-B
  recompression noise, not the logical edit count. The exact emulator overlay
  contains `262` aligned logical edits / `761` changed bytes.

## Emulator evidence — PROVEN inside om-emu only

Clean evidence directory:

```text
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3d00_recovered/final_evidence
```

Command form:

```sh
NODE=/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/node26/node-v26.13.1-darwin-arm64/bin/node
EMU=/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/om-emu-run/emu/bin/session.mjs
"$NODE" "$EMU" --model E139 --nvram off \
  --patch ".../v3d00_recovered/v3d00.mods.json#v3d00" \
  --out ".../v3d00_recovered/final_evidence" \
  --script ".../v3d00_recovered/script.txt"
```

Result:

- `ok:true`, `211` steps, `failed:null`, `errors:[]`, no pokes.
- Overlay: `262` edits, `761` bytes changed.
- Overlay stock-word digest: `b2613a41be4b40c1d07a4bc6651de9e18288acf6d33556690f73d1f00f41372a`.
- Overlay JSON SHA-256: `e72c5b83f6e5a840d46f17cbd8888bb74c50989adf3a92e22879a4f5e92bb26d`.
- GUI rows reached: `7,0,1,2,5,3,6`.
- SID bank stays `36013701380139013a013b01d300d300`.
- Clean descriptor bank reads `41e96137b1e171f1018bf14b`.
- Low-level property calls for `0x9d11` returned
  `4,5,2,1,7,1,1` across the seven rows.
- Trace counts include property stub `71226`, canonical getter `66362`,
  canonical setter `756`, Custom detail entry `14`, first direct-read stub
  `14`; the second and third direct-read stubs were armed but not reached by
  this picker path.

Per-slot setting reads:

| GUI row | filter `0x6af` | `0xd3` | `0x136` | `0x137` | `0x138` | `0x139` | `0x13a` | `0x13b` |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 7 | 0 | 5 | 5 | 0 | 0 | 3 | 3 | 3 |
| 0 | 1 | 3 | 5 | 3 | 0 | 3 | 3 | 3 |
| 1 | 2 | 1 | 5 | 3 | 1 | 3 | 3 | 3 |
| 2 | 3 | 0 | 5 | 3 | 1 | 0 | 3 | 3 |
| 5 | 4 | 7 | 5 | 3 | 1 | 0 | 7 | 3 |
| 3 | 5 | 0 | 5 | 3 | 1 | 0 | 7 | 0 |
| 6 | 6 | 0 | 5 | 3 | 1 | 0 | 7 | 0 |

Emulator success is **not** camera proof. `0x3700` and `0x3b00` were also
emulator-positive and hardware-negative.

## What v3d00 actually implements

- Full Custom detail route inherited from `0x3300`.
- Probe A's seven `{pipeline 6, filter i}` compounds.
- Filter-indexed SID bank and canonical getter/setter hooks from `0x3600`.
- Six repointed effect-SID rows and synthesized six-name table.
- Clean descriptor words `[0xE941, 0x3761, 0xE1B1, 0xF171, 0x8B01, 0x4BF1]`
  for virtual SIDs `0x136..0x13b`, converter `0`.
- Low-level property getter `0x6005fa9c` maps mode-0 `0x9d11` reads for filters
  `0..5`; filter `6` keeps stock `0x9d11`.
- Three direct singleton SID-read hooks from `0x3700`: `0x60df498f`,
  `0x60df786d`, `0x60e079c3`.
- UI cache branch `0x60d00969`: `0xC3` (`BLE`) to `0xCA` (`BRA`).
- Main-menu Custom synchronizer `0x602d9ccf`: Custom-only gate forced open.
- No seed-8, no new main-menu slot, no Art Filter slot, no literal EXIF patch.

## Hard blocker — why this is not the full redesign

The six-look picker does not only write logical `0xd3`. Converter `0x602da04b`
expands the selection into a fixed compound bundle:

```text
0xd3 @0x602da050
0xcd @0x602da067
0xce @0x602da075
0xcf @0x602da083
0x134 @0x602da091
0xd1 @0x602da0a0
0xd2 @0x602da0ae
0xd0 @0x602da0bc
0x6f5 @0x602da0c9
```

A complete redesign needs per-slot physical storage and matching
registry/property/converter records for all nine logical SIDs, plus the mirror
writers at `0x6060b662`, `0x60ea25f8`, and `0x602ef3e0`.

No proven-safe pool exists under the current constraints:

- High SIDs are outside supported canonical ranges and lack registry/converter
  records.
- Low SIDs that have registry records lack second-hash/converter records;
  copying only registry metadata previously caused reboot/inert values.
- Appending converter records collides with live data near `0x6046f684`.
- `0x136..0x13b` are already claimed by v3d00 and repointing them has a
  camera-negative history.
- `0x6f5` has no suitable fresh registry record.

Therefore v3d00 is not expected to fix picker cross-talk, blank Gradation
entries, or inert Saturation/Contrast on hardware. Do not flash it as a
candidate fix.

## Disposition

- `0x3d00` is now consumed by this deterministic research artifact. Do not
  reuse the label.
- Do not extend v3d00 under the current constraints.
- A real next attempt requires explicit relaxation of the storage/SID
  constraints, all nine compound-SID records, a fresh label such as `0x3e00`,
  and a new full validation cycle.
- The user alone controls flashing and camera testing. Restore official 1.6
  before any camera work.
