# Profile 1–5 names for the five Color Profile Picture Modes

Status: **implemented in `tools/patch_color_profile_native.py` (0x2531)**.
The five repurposed Picture Modes are renamed from the stock labels to
Profile 1–5. Verified in the built firmware tables and in OM-Emu boot/editor
tests. Not camera-tested. Firmware: official E-M1 Mark III 1.6
`OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`).

Related: [HSL_HUE_SHIFT.md](HSL_HUE_SHIFT.md),
[PENF_EDITOR_PORT.md](PENF_EDITOR_PORT.md),
[VIVID_PICTURE_PROFILE.md](VIVID_PICTURE_PROFILE.md).

## 1. Mapping

| Stock mode (setting `0x6f`) | New name | Language SID |
|---:|---|---:|
| 7 I-Enhanced / Color Profile | Profile 1 | `0xF60` |
| 0 Vivid | Profile 2 | `0xF61` |
| 1 Natural | Profile 3 | `0xF62` |
| 2 Muted | Profile 4 | `0xF63` |
| 5 Portrait | Profile 5 | `0xF64` |

## 2. Language strings

The five UTF-16LE strings are written into block 1's free zero run at
`0x36A90` (runtime language base `0x223C00`, table `0x32C9C`, RAM base
`0xA402B560`):

- `0xF60` "Profile 1" at block1+`0x25A690`
- `0xF61` "Profile 2" at block1+`0x25A6A4`
- `0xF62` "Profile 3" at block1+`0x25A6B8`
- `0xF63` "Profile 4" at block1+`0x25A6CC`
- `0xF64` "Profile 5" at block1+`0x25A6E0`

`patch_lang()` checks that the whole 0x150-byte run is zero, that each SID
does not already point into the language section, and that all five strings
fit.

## 3. UI surfaces patched

All rows are 12-byte records `{u32 value, u16 type 4, u16 language SID, u32
cond}` unless noted.

### SCP text lists (picker / SCP labels)

- `0x611EC244` (SCP text list B, used by the picker; PM 7 row was already
  changed by `patch_profile_modes.patch_pm7`)
- `0x611ECC28`
- `0x611ED420`

Each row with value `7` -> `0xF60`, `0` -> `0xF61`, `1` -> `0xF62`,
`2` -> `0xF63`, `5` -> `0xF64`.

### Main-menu iconed Picture Mode label lists (9 tables)

- `0x611B3F94`, `0x611B6F38`, `0x611BAE04`, `0x61269588`,
  `0x6126C5A0`, `0x61270630`, `0x61277BFC`, `0x6127AC8C`,
  `0x6127ED1C`

The matching 12-byte rows (type 4) are changed from the stock icon SIDs
(`0xCA9`, `0xCBE`, `0xCBF`, `0xCAF`, `0xCC0`) to `0xF60..0xF64`. Some of
these lists contain zero/token entries between rows; the patch matches the
exact stock 12-byte records instead of assuming fixed row offsets.

### SCP cell / Picture Mode name tables (8-byte `{u32 PM value, u32 SID}`)

- `0x611F2454` (69 entries) — patched IDs `7,0,1,2,5` to `0xF60..0xF64`
- `0x611F7574` (44 entries) — same five
- `0x612CFE70` (41 entries) — same five

### Picture Mode Settings enable/disable rows (`0x61265B44`, 40 rows)

| Row | Setting | Stock label | New label |
|---:|---:|---|---|
| 0 | `0x157` | `0x91` i-Enhance | `0xF60` Profile 1 |
| 1 | `0x158` | `0x679` Vivid | `0xF61` Profile 2 |
| 2 | `0x15A` | `0xB7` Muted | `0xF63` Profile 4 |
| 3 | `0x15B` | `0x67D` Portrait | `0xF64` Profile 5 |

Stock has no Natural (`0x159`) ONOFF row in this table.

### Picture Bracket rows (`0x612656B0`, 20 rows)

Rows for settings `0x195..0x199` have labels i-Enhance/Vivid/Natural/Muted/
Portrait and are renamed to Profile 1..5 as well (this is where Profile 3 /
Natural appears in a settings-row list).

## 4. Overlap fix

The original 0x252b button stub at `0x600D6180..0x600D620F` overlapped
panorama's `0x600D6200..0x600D62DD` edit, which the builder rejected with:

```text
'panorama' and 'Color Profile editor (custom button, per-mode S/L storage)' overlap
```

`BUTTON_STUB` was moved to `0x600D8D00` (156 B). The new
`color_profile` edit list has **zero conflicts** with panorama and with every
other mod in `builder/mods.json`; `modcore.build` succeeds for
`['panorama', 'color_profile']`.

## 5. Build and verification

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_2531_fix.BIN --version 0x2531
```

- `out/E1399999_cp_2531_fix.BIN` (copy `out/E1399999.BIN`)
- version `0x2531`
- SHA-256 `8c211d49857a1a33dc52ce38e0c70119257fdefcd4a98ef11082b12531bff1dd`
- `builder/mods.json`: **145 edits, 6688 changed bytes**, blocks 0 and 1,
  stock digest `d9e33c437941c3bc0b5165533d7d210ded36f62abbb89f76280050cc31431044`
- `modcore.build` from the pack reproduces the final container byte for byte.

Python/emulator checks:
- block 1 SIDs `0xF60..0xF64` decode to `Profile 1`..`Profile 5`;
- all SCP text lists, 9 main-menu label lists, both cell-name tables and the PM
  name table hold the new SIDs for PM values 7/0/1/2/5;
- Picture Mode Settings rows and Picture Bracket rows hold the expected new
  SIDs;
- OM-Emu E139 boots with the final overlay, the editor still opens/cycles
  through SATURATION/LUMINANCE/HUE, front/rear dial edits work, and an S1/S2
  capture saves `DCIM/100OLYMP/P1010001.JPG` with zero errors;
- `modcore.build` for panorama + color_profile succeeds with no overlap.

Not camera-tested.

## 6. Owner-title collision (fixed in 0x2531)

`tools/patch_owner_title.py` allocates a longer owner title in even-aligned zero runs after the English language trailer. Because the terminating NUL of our last string ("Profile 5") was the start of a long zero run, the owner-title allocator placed its text starting at that terminator. The camera then read the `0xF64` string as `"Profile 5ac6044cw on MU-43.com"` (the owner text appeared in the Profile 5 SCP cell and name).

`patch_lang()` now writes a two-byte non-zero guard (`0xFF 0xFF`) immediately after the last string's terminator. Full all-mods builds with owner text lengths 1, 8, 10, 13, 20, 23 and 36 were checked: SID `0xF64` always resolves to exactly `Profile 5`, and the owner-title SID resolves to the typed owner text. `builder/mods.json` was regenerated for the final 0x2531 build.
