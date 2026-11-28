# Mechanical Single in j/Y Settings

Goal: make the mechanical Single drive mode hideable by the user in the stock
`j/Y Settings` check-list (Custom Menu D2), where Q toggles each check mark.
Test firmware only. v2 was camera-tested by the owner; it is published as a test mod, not as a
finished hiding feature.

## Findings

- Blob B GUI record layout: `{u32 value, u16 type, u16 sid, u32 cond}`.
- The check-list screen descriptor is at runtime `0x612660fc`:
  `{0x130015, 0x61265284, 0x61265a60, ...}` — id `0x15`, 19 rows.
- Its label record at `0x61265284` is `0xbd60004`, i.e. string `0xbd6`
  (`@A013@/@A014@Settings`), confirming this is the `j/Y Settings` list.
- The 19 rows at `0x61265a60` are the `MODE_TAKE_DRIVE_*_ONOFF` settings
  `0x49d`–`0x4af`. Row 0 is `0x49d`, which block 2 names
  `MODE_TAKE_DRIVE_M_NORMAL_ONOFF` (mechanical Single).
- Stock row 0 was `{0x49d, 3, 0x288, 0x61265218}`. String `0x288` is
  "Stop Motion", an art-filter label, so the Single checkbox was effectively
  unidentifiable.
- The Drive text list is at `0x611eb048`. Its `0x611eb060` record is
  `{0, 4, 0x70, 0x611e78f4}`: GUI value `0`, type 4, string `0x70` = "Single".
- Menu values are accepted through `canSettingValue()` in blob A at
  `0x608d58ce(sid=d0, value=d1)`. The five bytes at `0x608d58d3` are the first
  instructions after the function prologue and can be replaced by a jump.

## v1 (camera-negative)

`tools/patch_drive_single_toggle.py` v1 changed only the 12-byte row:

```text
0x61265a60: {0x49d, 3, 0x288, 0x61265218}  ->  {0x49d, 4, 0x70, 0x61265218}
```

`build/E1399999_DriveSingleToggle_v1.BIN`, version `0x1f21`, SHA-256
`940c80cdff0987be50a4465279269d3b474fdc216611f3d50613cdfa7055146e`.

Camera result: the labelled option appeared in `j/Y Settings`, but unchecking
it did **not** remove Single from the Drive list. This proved the relabel was
cosmetic only and that the visibility gate was still missing.

## v2 (test build, camera result below)

v2 keeps the v1 label fix and adds the missing gate:

- Blob A: `canSettingValue` at `0x608d58d3` jumps to a stub in the main block
  at `0x600d5b80` (61 bytes).
- Stub logic: for `(sid == 0xcc1 "drivemode", value == 0 "Single")` it reads
  setting `0x49d` through the core getter `0x602ca6a5`. If the getter returns
  `0` (toggle off), the stub returns `0` (value not allowed), so the validator
  rejects Single. Every other setting/value jumps back to the stock path.
  The original arguments are saved/restored around the getter, so the default
  "on" case follows the stock code unchanged.
- Blob B: the checkbox row is relabelled as in v1.

Nothing is hidden by default: `0x49d` is on in stock firmware and the user
decides with Q in `j/Y Settings`.

Camera result for v2: the labelled checkbox appears, and unchecking it makes
Single greyed out in the SCP Drive picker. The Single row is still drawn, so
this is an availability gate, not a complete row-hiding patch. The remaining
work is in the picker's row-filter/enumeration path.

## Verification

Built from stock 1.6 (`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`):

- `build/E1399999_DriveSingleToggle_v2.BIN`, version `0x1f22`
- SHA-256 `38556bcd9d59bc3707bbf9f602c72a4f885c9a92f109f049fcb2b40f8a003d6a`
- `python3 tools/olyfw.py info` — all block checksums OK
- `python3 tools/olyfw.py verify` — rebuilt file byte-identical
- Blob A/B unpack/repack round-trip verified. Decompressed diffs are exactly
  4 bytes in blob A (the `0x608d58d3` jump) and 3 bytes in blob B (the row's
  type/string-id); the 61-byte stub is the only other injected code.
- `MN10300_BIN=...` reassembles `STUB_SRC` and confirms it matches `STUB_CODE`.

**Camera-tested only as described above. Do not treat as a finished hide feature.**
