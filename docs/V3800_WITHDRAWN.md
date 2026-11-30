# `0x3800` per-slot property base look — WITHDRAWN

**Status: WITHDRAWN BEFORE CAMERA TEST. DO NOT FLASH. Consumed historical record only.**

```text
E1399999_SevenCustomSlots_v3800_propertyBaseLook.BIN
SHA-256 613d61241f47bf14da84c935cf0ffadfa8442092448a10f9f450b3891350b1be
Version 0x3800 (consumed; do not reuse)
```

`0x3800` starts from camera-tested `0x3600` and adds a low-level property-getter
hook at `0x6005fa9c`. The intent was: on a mode-0 read of property word
`0x9d11`, verify Custom mode `0x6f == 6`, read filter `0x6af`, and redirect
filters `0..5` to property word `0x6be9` with variant `0..5`. Stock Custom
(filter 6) would remain on `0x9d11`. The three camera-negative `0x3700` direct
SID-read hooks were not included.

Static validation passed: base hash, block checksums, head/tail version,
non-main blocks, GUI order `7,0,1,2,5,3,6`, validator compounds `{6,i}`,
entries 7..25, REC, bank `36013701380139013a013b01d300d300`, reserved region,
SCP seed-8 absence, blob-B round-trip, `olyfw.py verify`, and byte-identical
rebuild.

## Why it was withdrawn

Exact-overlay emulator tracing showed the hook never reached its substitution
logic. The first instruction loaded `0x9d11` with `MOV imm16,Dn`, which
sign-extends to `0xffff9d11` in `d2`. The next instruction compares that with
the incoming `d0 == 0x00009d11`, so `BNE` was always taken and the stub jumped
straight to the stock replay path.

Evidence:

```text
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3800_emu/prop_probe6/out.jsonl
```

At the property stub entry the registers were `d0=0x00009d11`, `a0=0`; after
the `MOV imm16` they became `d2=0xffff9d11`, and the next executed PC was the
stub's replay label rather than either the substitution or fallback path. A
seven-slot emulator run likewise recorded zero hits at the substitution and
fallback points.

## Disposition

`0x3800` is functionally equivalent to `0x3600` at runtime; its property hook
is inert. It was never flashed. `tools/patch_seven_custom_slots_v3800.py` is
retained only as a historical record and now refuses to build because
`0x3800` is in its consumed-version set.

`0x3900` and `0x3a00` were also withdrawn after emulator review. `0x3b00`
fixed those compare bugs but is also camera-negative. None of these builds is
recommended; see [V3B00_PROPERTY_BASE_LOOK.md](V3B00_PROPERTY_BASE_LOOK.md).
