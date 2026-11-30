# `0x3300` full Custom-detail test build

**Status: camera-tested NEGATIVE for the final goal. Do not use this build.**
It boots and the Custom detail route works, but all seven slots share the one
global `MODE_CUSTOM_COLORTONE` (`0xd3`) block, so changing one slot changes all.
The assistant did not flash and did not camera-test; the user performed the
flash/test and must keep official 1.6 installed. This artifact is retained only
as a reproducibility record.

Official base only:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

Build command:

```sh
python3 tools/patch_seven_custom_slots_v3300.py \
  OLY_E_139_1600_0000_0000.BIN \
  E1399999_SevenCustomSlots_v3300_fullsource.BIN
```

Artifact:

```text
E1399999_SevenCustomSlots_v3300_fullsource.BIN
SHA-256 ccd8a4784047c90bb88723fa36d38ea66653188b012843c774c8590aab1ab5cd
Version 0x3300
```

A second independent rebuild produced the same SHA-256 and compared
byte-identical with `cmp`.

The earlier `E1399999_SevenCustomSlots_v3300_detailrouter.BIN`
(`ee85d6250f9123a026b6d08bcaecc4a606d5165f999df52ee334d3596e142d82`) is
discarded and must not be used. Version `0x3300` is now consumed; do not reuse
it. `tools/patch_per_profile_tone.py` and `tools/verify_per_profile_tone.py`
were moved to fresh label `0x3500` to avoid collision.

## What changed

The build retains the camera-proven Probe A validator compounds for SID `0x6f`
(seven distinct `{pipeline 6, filter i}` entries, ALT unchanged) and converts
each standard Picture Mode detail page to the whole stock Custom template:

- descriptor `+8` source -> `0xb`;
- descriptor `+16` handler -> `0xa`;
- prototype `+0x18` builder key -> `8`;
- prototype `+0x1c` detail pointer -> `0x611a1f50`;
- prototype `+0x20` row count -> `6`;
- prototype extension words -> `0x6119d1b0` / `2`.

No seed-8 change, no `0x136`–`0x13b` repointing, no high-SID pool, no Art Filter
slot, no new main-menu slot, no literal EXIF patch, and no allocation in the
rejected `0x600d7000`–`0x600d7800` range.

## Static validation

```text
base_sha256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
candidate_sha256 ccd8a4784047c90bb88723fa36d38ea66653188b012843c774c8590aab1ab5cd
blocks 6 all stored==calc
main block version 0x1600 -> 0x3300 in head and tail
non-main blocks byte-identical
SID 0x6f validator: 7 entries changed, ALT/REC and entries 7..25 byte-identical
GUI ALT order unchanged [7, 0, 1, 2, 5, 3, 6]
validator compounds {pipeline,filter} {0: (6, 0), 1: (6, 1), 2: (6, 2), 3: (6, 3), 4: (6, 4), 5: (6, 5), 6: (6, 6)}
main plaintext diff confined to validator + compressed blob B (374642 bytes)
reserved region 0x600d7000..0x600d77ff untouched
blob B round-trip OK; compressed size 0x28959c -> 0x289567
blob B exact logical diff: 41 u32 words / 61 bytes changed
```

The large main-plaintext byte count is the expected recompression cascade inside
blob B. The exact *logical* blob-B diff is:

```text
  0x611a5a44 source 0x5 builder key: 0x2 -> 0x8
  0x611a5a48 source 0x5 detail ptr: 0x611a1e30 -> 0x611a1f50
  0x611a5a4c source 0x5 row count: 0x5 -> 0x6
  0x611a5a50 source 0x5 extension ptr: 0x0 -> 0x6119d1b0
  0x611a5a54 source 0x5 extension count: 0x0 -> 0x2
  0x611a5a68 source 0x6 builder key: 0x3 -> 0x8
  0x611a5a6c source 0x6 detail ptr: 0x611a1e6c -> 0x611a1f50
  0x611a5a70 source 0x6 row count: 0x4 -> 0x6
  0x611a5a74 source 0x6 extension ptr: 0x0 -> 0x6119d1b0
  0x611a5a78 source 0x6 extension count: 0x0 -> 0x2
  0x611a5a8c source 0x7 builder key: 0x4 -> 0x8
  0x611a5a90 source 0x7 detail ptr: 0x611a1e9c -> 0x611a1f50
  0x611a5a94 source 0x7 row count: 0x4 -> 0x6
  0x611a5a98 source 0x7 extension ptr: 0x0 -> 0x6119d1b0
  0x611a5a9c source 0x7 extension count: 0x0 -> 0x2
  0x611a5ab0 source 0x8 builder key: 0x5 -> 0x8
  0x611a5ab4 source 0x8 detail ptr: 0x611a1ecc -> 0x611a1f50
  0x611a5ab8 source 0x8 row count: 0x4 -> 0x6
  0x611a5abc source 0x8 extension ptr: 0x0 -> 0x6119d1b0
  0x611a5ac0 source 0x8 extension count: 0x0 -> 0x2
  0x611a5ad4 source 0x9 builder key: 0x6 -> 0x8
  0x611a5ad8 source 0x9 detail ptr: 0x611a1efc -> 0x611a1f50
  0x611a5adc source 0x9 row count: 0x4 -> 0x6
  0x611a5ae0 source 0x9 extension ptr: 0x0 -> 0x6119d1b0
  0x611a5ae4 source 0x9 extension count: 0x0 -> 0x2
  0x611a5af8 source 0xa builder key: 0x7 -> 0x8
  0x611a5afc source 0xa detail ptr: 0x611a1f2c -> 0x611a1f50
  0x611a5b00 source 0xa row count: 0x3 -> 0x6
  0x611a5b04 source 0xa extension ptr: 0x6119d180 -> 0x6119d1b0
  0x6123ee60 detail id 0xb source: 0xa -> 0xb
  0x6123ee68 detail id 0xb handler: 0x9 -> 0xa
  0x6123ee78 detail id 0xa source: 0x9 -> 0xb
  0x6123ee80 detail id 0xa handler: 0x8 -> 0xa
  0x6123ee90 detail id 0x9 source: 0x8 -> 0xb
  0x6123ee98 detail id 0x9 handler: 0x7 -> 0xa
  0x6123eea8 detail id 0x8 source: 0x7 -> 0xb
  0x6123eeb0 detail id 0x8 handler: 0x6 -> 0xa
  0x6123eec0 detail id 0x7 source: 0x6 -> 0xb
  0x6123eec8 detail id 0x7 handler: 0x5 -> 0xa
  0x6123eed8 detail id 0x6 source: 0x5 -> 0xb
  0x6123eee0 detail id 0x6 handler: 0x4 -> 0xa
SID 0x136..0x13b occurrences checked: 309; all bytes unchanged
scope: validator data + blob B detail descriptors/prototypes only; no code, no menu, no EXIF literal
```

`python3 tools/olyfw.py verify` reported `round trip OK: rebuilt file is
byte-identical` for both the official base and the candidate.

## Emulator execution evidence

Using an overlay with the exact edits above:

- all seven standard detail rows reached `0x60df4964` (`0x50dd3944`);
- after the recovered six-look picker sequence, `MODE_CUSTOM_COLORTONE` changed
  from `1` to `0` on all seven;
- `MODE_COLORTONE` stayed distinct: `7,0,1,2,5,3,6`;
- the detail-only overlay produced a runtime object region byte-identical to
  stock Custom before the validator compounds were added.

Script offsets `down1..down7` are the standard rows. `down0` and `down8/9` are
Art Filter rows (`0x3f`, `9`, `0xa`); their appearance in an earlier navigation
test was a script offset, not a menu-order change. ALT remains byte-identical.

## Camera result (user, after flash)

Reported:

- camera boots;
- Picture Mode order unchanged;
- each standard slot opens a Custom detail page in the main menu;
- the six-look picker works in each;
- changing one slot changes all slots, including stock Monochrome and the
  original Custom;
- Gradation remains per-slot;
- no new slots appeared;
- SCP settings do not affect the main-menu profile settings.

Interpretation:

- **PROVEN:** the full Custom detail template reaches `0x60df4964` and exposes
  the picker on hardware;
- **PROVEN NEGATIVE:** independence fails because `0xd3` is a single global
  value. The GUI value and validator filter are identity fields, not mutable
  base-look storage;
- **PROVEN:** Probe A's per-slot SCP values are independent, but the main-menu
  Custom bank synchronizer `0x602d9cc1` only runs when the GUI value is `6`.
  The seven slots have GUI values `7,0,1,2,5,3`, so their SCP values never reach
  the main-menu Custom profile view.

This build is therefore camera-negative for the requested feature. No further
build should be made from this design.

## Limits

Emulator results are execution evidence only. They do **not** prove reset boot,
physical updater acceptance, flash safety, hardware timing, or sensor/ISP pixels.
Camera acceptance remains unknown. Restore official 1.6 before the camera test.
The user alone flashes and tests; the assistant never flashes.
