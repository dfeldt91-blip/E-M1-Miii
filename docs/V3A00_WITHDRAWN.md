# `0x3a00` per-slot property base look — WITHDRAWN

**Status: WITHDRAWN BEFORE CAMERA TEST. DO NOT FLASH. Consumed historical record only.**

```text
E1399999_SevenCustomSlots_v3A00_propertyBaseLook.BIN
SHA-256 71522c9da92544dd36643afd52499983615669e8905b9e74d094171eded70d52
Version 0x3a00 (consumed; do not reuse)
```

`0x3a00` attempted to fix `0x3900`'s original-Custom bug by changing the
filter guard from `CMP 7,d0 ; BHI fallback` to `CMP 6,d0 ; BHI fallback`.
On Mn103, `BHI` branches only when the unsigned value is **strictly greater**
than the immediate. Filter `6` therefore still took the substitution path to
`0x6be9[6]`.

The seven-slot emulator run confirmed the mistake:

```text
substitution hits 0x500b7829: 26
fallback hits     0x500b7830: 0
```

For the last GUI row (filter `6`), `setting:0xd3` was `3` while property
`0x9d11` returned `0`. `0x3a00` was never flashed.

Evidence:

```text
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3a00_emu/final_evidence/out.jsonl
```

`tools/patch_seven_custom_slots_v3a00.py` is retained only as a historical
record and now refuses to build because `0x3a00` is in its consumed-version
set.

`0x3b00` uses `CMP 6,d0 ; BCC fallback`, so filters `6..255` correctly keep
stock `0x9d11`; however it is also camera-negative. None of these builds is
recommended; see [V3B00_PROPERTY_BASE_LOOK.md](V3B00_PROPERTY_BASE_LOOK.md).
