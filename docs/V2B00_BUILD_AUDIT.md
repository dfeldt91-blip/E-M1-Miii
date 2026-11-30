# `0x2b00` build audit — SCP selector link

## Status

- **Built:** yes, after explicit user approval.
- **Camera-tested:** yes, user report: **boot loop**. Treat as camera-negative
  and do not use.
- **Assistant flashed:** no. The user alone flashes and tests.
- **Next fresh version if another build is ever approved:** `0x3300`. `0x2c00`
  was an earlier reservation and is superseded; `0x3200` is camera-negative and
  consumed.

## Inputs and output

| Item | Value |
|---|---|
| Official base | `OLY_E_139_1600_0000_0000.BIN` |
| Base SHA-256 | `4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac` |
| Builder | `tools/patch_seven_custom_slots_v2b00.py` |
| Output | `E1399999_SevenCustomSlots_v2b00.BIN` |
| Output SHA-256 | `ad142e821310fdbdfa1246d60d8c233519ecec244ac6f2e8323ff65687d55c4f` |
| Version in main head/tail | `0x2b00` |

## Change set relative to `0x2a00`

The `0x2b00` build is the camera-negative `0x2a00` layer set plus exactly one
new semantic layer: the seven `0x611c1f70 record +4` u16 selector fields are
changed to `0x0008`. This routes all seven standard slots through builder id
`3` → `0x60df44b1` → child `+0x40` key `8` → `0x60df4964` → the six-row
`0x611c9ac4` base-look table.

No other behavioral layer was added:

- no NOP at `0x60e079b2`
- no per-slot base-look initialization
- no Art Filter slots
- no new main-menu slot
- no literal EXIF patch
- no move of property word `0xd3` to word `0x9d11`
- no allocation in the reserved `0x600d7000`–`0x600d7800` region

## Verification gates

| Gate | Result |
|---|---|
| Official base SHA-256 | matches required value |
| Input block checksums | all 6 OK |
| Output block checksums | all 6 OK |
| `python3 tools/olyfw.py verify` | `round trip OK: rebuilt file is byte-identical` |
| `tools/olyfw.py info` | all 6 blocks `checksum=OK`, main version `0x2b00` |
| Deterministic rebuild | byte-identical; same SHA-256 |
| Stock blob B round-trip | identical before edits |
| Patched blob B round-trip | unpack after pack equals the edited image |
| Reserved `0x600d7000`–`0x600d7800` | unchanged from official base |
| Bank/stub areas | `0x600d8800`, `0x600d8900`, `0x600d8980` as in `0x2a00` |

## Exact diff audit

File-level diff against official base:

- 354,748 bytes changed in 12,407 ranges. Most of these are the recompressed
  blob-B payload and block checksums; a compressed-stream rewrite changes many
  literal bytes without changing decoded semantics.

Block-level diff against `0x2a00`:

- Blocks `1`–`5` plaintext: unchanged.
- Block `0` plaintext outside the old compressed blob-B payload: one byte,
  `0xc4aff0` (`0x6d` → `0x63`), the blob-B compressed-size field.
- Main block head/tail: version changed to `0x2b00`; checksums recomputed.

Decompressed blob-B diff against `0x2a00`:

| Runtime address | Blob-B offset | `0x2a00` | `0x2b00` | GUI |
|---:|---:|---:|---:|---:|
| `0x611c1f74` | `0x555f74` | `1c` | `08` | `0` |
| `0x611c1f80` | `0x555f80` | `32` | `08` | `1` |
| `0x611c1f8c` | `0x555f8c` | `42` | `08` | `2` |
| `0x611c1fb0` | `0x555fb0` | `43` | `08` | `5` |
| `0x611c1fbc` | `0x555fbc` | `44` | `08` | `6` |
| `0x611c1fc8` | `0x555fc8` | `45` | `08` | `7` |
| `0x611c20dc` | `0x5560dc` | `46` | `08` | `3` |

That is exactly seven changed bytes in the decompressed GUI image. Each field
was checked in-build against its 12-byte record key and stock value; the record
keys are `{7,0,1,2,5,3,6}` and all seven post-patch selector fields are `8`.

Blob-B compressed size changed from `0x28956d` to `0x289563` (10 bytes smaller).
The 10 newly unused bytes are `0xff` padding, and the patched payload round-trips
to the expected decompressed image.

## Camera-test notes for the user

1. Restore official 1.6 before flashing.
2. Flash `E1399999_SevenCustomSlots_v2b00.BIN`.
3. Check original Picture Mode labels and menu order.
4. Check whether the six-look picker appears in all seven standard slots.
5. Set a different base look in each slot, verify independence across slots and
   after reboot, and verify other settings remain independent.
6. Check image rendering and EXIF for cross-talk.
7. Expect the initially highlighted base look to be uncertain: the repurposed
   SID defaults are legacy values, and no initialization patch was included.

## Camera result

The user reported that this build causes a boot loop. The exact pre-flash state
is uncertain because the user had been sidetracked and reflashed as a clean
attempt, but the result is sufficient to mark `0x2b00` as camera-negative and
do-not-use. Official 1.6 must be restored before any further test.

The static audit above still documents the built artifact for forensic purposes;
it does not claim safe operation. Boot-loop triage is recorded in
`CORRECTED_HOOK_DESIGN.md`; no cause is proven and no new build is proposed.

### Static seed-chain follow-up (PROVEN)

Later static decoding refined the pre-flash interpretation above:

- Stock GUI6/Custom is the `0x611c1f70` record at `0x611c1fb8`; its `+4` seed
  at `0x611c1fbc` is `0x0044`, not `8`.
- `0x611cab38` has no key `0x44`. Stock Custom therefore calls the fallback
  builder `0x60df46b7`, which looks up `0x611ca080` key `0x44`:
  `0x611ca0ec` → list `0x611c997a`, count `8`, values `0x0677..0x067e`.
- Those values do **not** reach `0x60df4964`. The `0x611cad20` dispatcher has
  only keys `0x000a`, `0x035c`, `0x044a` before its `0x0c80` sentinel, and
  `0x60df4779` skips the `0x611cb474` block unless child `+0x40 == 0x42`.
  Stock seed `0x44` skips it.
- `0x611cab38` key `8` maps to `0x60df4964`. The `0x2b00` patch changed seven
  `+4` seed words to `8`, so the data-driven `0x611cab38[8]` dispatch bypassed
  the fallback and called `0x60df4964` directly through its recorded function
  pointer. This was an indirect call, not a patched literal `JMP`.
- `0x60df4964` reads SID `0xd3` and never reads the GUI word. The boot-loop
  mechanism remains **INFERRED**: an unsupported live `0xd3` at startup could
  leave an empty/sentinel child, or the builder could be semantically wrong for
  a top-level SCP seed child. No crash dump or dynamic trace exists.
