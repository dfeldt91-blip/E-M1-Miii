# `0x3900` per-slot property base look — WITHDRAWN

**Status: WITHDRAWN BEFORE CAMERA TEST. DO NOT FLASH. Consumed historical record only.**

```text
E1399999_SevenCustomSlots_v3900_propertyBaseLook.BIN
SHA-256 0e8a25cb9c99b07f9326c98dce1ecf0251fecb4f7ebc05e35782434995c7cf13
Version 0x3900 (consumed; do not reuse)
```

`0x3900` fixed the inert `0x3800` hook by using zero-extended `MOV imm32,Dn`
for both `0x9d11` loads. Static checks and a seven-slot emulator run passed.
However, its filter guard was `CMP 7,d0 ; BHI fallback`, which allows values
`0..7`. That included filter `6` (original Custom).

Original Custom's banked SID `0xd3` uses property entry `{0x9d11,0}`, but the
stub redirected filter `6` to `0x6be9` variant `6`. The emulator proved the
mismatch:

| GUI row | filter `0x6af` | `setting:0xd3` | property `0x9d11` result |
|---:|---:|---:|---:|
| 6 | 6 | 3 | 0 |

The base-look setting remained independent while the property read returned
the unrelated `0x6be9[6]` value. That would break original Custom rendering
and EXIF even if the six synthetic slots worked.

Evidence:

```text
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3900_emu/final_evidence/out.jsonl
```

Trace counts recorded 26 substitution hits and zero fallback hits; the last
slot took the substitution path. `0x3900` was never flashed.

`tools/patch_seven_custom_slots_v3900.py` is retained only as a historical
record and now refuses to build because `0x3900` is in its consumed-version
set.

`0x3a00` changed the compare immediate to `6` but kept `BHI` (strictly greater
than), so filter `6` still substituted; it was also withdrawn. `0x3b00` fixed
the branch but is camera-negative. None of these builds is recommended; see
[V3B00_PROPERTY_BASE_LOOK.md](V3B00_PROPERTY_BASE_LOOK.md).
