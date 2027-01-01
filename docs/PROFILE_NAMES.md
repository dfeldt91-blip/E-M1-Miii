# Profile labels, owner-title guard and panorama overlap fix

Status: **final naming in 0x2532**: PM 0/1/2/5 keep the stock Vivid / Natural /
Muted / Portrait names, and PM 7 (I-Enhanced) is labelled **Color Profile**.
The temporary Profile 1–5 rename from 0x2530/0x2531 was reverted at the owner's
request. Verified in the built tables and in full all-mods OM-Emu builds. Not
camera-tested. Firmware: E-M1 Mark III 1.6
`OLY_E_139_1600_0000_0000.BIN` (`4f9ea315…a09aac`).

Related: [HSL_HUE_SHIFT.md](HSL_HUE_SHIFT.md),
[PENF_EDITOR_PORT.md](PENF_EDITOR_PORT.md).

## 1. Final names

| Picture Mode (`0x6f`) | Final name | Label source |
|---:|---|---|
| 7 (i-Enhanced) | **Color Profile** | new language SID `0xF60` |
| 0 (Vivid) | Vivid | stock SID `0x679` / `0xCBE` |
| 1 (Natural) | Natural | stock SID `0x67A` / `0xCBF` |
| 2 (Muted) | Muted | stock SID `0xB7` / `0xCAF` |
| 5 (Portrait) | Portrait | stock SID `0x67D` / `0xCC0` |

The five modes still keep separate Saturation, Luminance and Hue values (see
[HSL_HUE_SHIFT.md](HSL_HUE_SHIFT.md)); only the display names are stock except
PM 7.

## 2. Language string and PM 7 label surfaces

- `patch_lang()` writes `"Color Profile"` as SID `0xF60` (UTF-16LE) into block
  1's free language run at block1 `0x25A690` (runtime language base
  `0x223C00`, pointer table `0x32C9C`, RAM base `0xA402B560`).
- Immediately after the NUL terminator the tool writes a two-byte non-zero guard
  `FF FF` at block1 `0x25A6AC..0x25A6AD`.
- `patch_profile_modes.patch_pm7(name_sid=0xF60)` and the native label block
  change PM 7's stock i-Enhance SID to `0xF60` on these surfaces:
  - SCP text lists: `0x611EC244` (patched by `patch_pm7`), `0x611ECC28`,
    `0x611ED420`
  - nine main-menu iconed Picture Mode label lists: `0x611B3F94`,
    `0x611B6F38`, `0x611BAE04`, `0x61269588`, `0x6126C5A0`,
    `0x61270630`, `0x61277BFC`, `0x6127AC8C`, `0x6127ED1C`
  - cell-name tables: `0x611F2454` (69 rows) and `0x611F7574` (44 rows)
  - PM name table `0x612CFE70` (41 rows)
  - Picture Mode Settings `0x61265B44` row 0 (setting `0x157`)
  - Picture Bracket rows `0x612656B0` (setting `0x195`)

The rows for PM 0/1/2/5 are left stock.

## 3. Owner-title collision guard (0x2531)

`tools/patch_owner_title.py` allocates a longer owner title into even-aligned
zero runs in the same language section after the English trailer. With the
string at `0x36A90` and zeros after it, its allocator started at the string's
NUL terminator and overwrote it, so the camera read the label as
`"Profile 5ac6044cw on MU-43.com"` in the temporary Profile 1–5 build.

The `FF FF` guard ends the zero run at the terminator, so `owner_title` moves to
the next free run (`0x36AAE`) and the Color Profile string stays intact. Checked
in full all-mods builds with owner text lengths 1, 8, 10, 13, 20, 23 and 36:
SID `0xF60` always resolves to `"Color Profile"` and SID `0x2E1` resolves to
the typed owner text.

## 4. Panorama overlap fix

The 0x252b button stub at `0x600D6180..0x600D620F` overlapped panorama's
`0x600D6200..0x600D62DD` edit, which the builder rejected with:

```text
'panorama' and 'Color Profile editor (custom button, per-mode S/L storage)' overlap
```

`BUTTON_STUB` is now at `0x600D8D00` (156 B). The regenerated `builder/mods.json`
has zero conflicts with panorama or any other mod; `modcore.build` succeeds for
`['panorama', 'color_profile']`.

## 5. Front dial direction

The front (sub) dial `0x02031903` changes the channel. Its direction was
reversed in 0x2532 at the owner's request: the `+` counter word at `0xA26D2FC0`
selects the previous channel (action 1) and the `-` word at `0xA26D2FC2` selects
the next channel (action 2). The rear (main) dial `0x02031902` still changes the
value: `+` at `0xA26D2FB0` increases it, `-` at `0xA26D2FB2` decreases it.
The same reversal is applied to the GUI fallback branch for `0x9031`.

## 6. Build and verification

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_2532_fix.BIN --version 0x2532
```

- `out/E1399999_cp_2532_fix.BIN` (copy `out/E1399999.BIN`)
- version `0x2532`
- SHA-256 `7f451bd5b2fdd600925f2f3fa2695177fe824a489ca7c1ec2ac80ce5dee97645`
- `builder/mods.json`: **90 edits, 6394 changed bytes**, blocks 0 and 1, stock
  digest `3b374ca4d07a78c982d5fec2284028b39e5e39e002f334975fc88f68a632e594`
- `modcore.build` from the pack reproduces the final container byte-for-byte.

OM-Emu E139 checks:
- with PM 1 (Natural), `sub_dial:+1` wraps `SEL` 0 -> 11 and `sub_dial:-1`
  goes 11 -> 0 -> 1; `main_dial:+1` raises `VALS[SEL]` and `main_dial:-1`
  lowers it (on the HUE page too);
- PM 7's language SID resolves to `"Color Profile"`; stock label SIDs remain for
  PM 0/1/2/5 in all SCP, menu, cell and settings tables;
- full all-mods build with owner text "ac6044cw on MU-43.com" resolves
  `"Color Profile"` and `"ac6044cw on MU-43.com"` separately;
- `['panorama', 'color_profile']` builds without overlap;
- S1/S2 capture saves `DCIM/100OLYMP/P1010001.JPG` (62857 B) with zero errors.

Not camera-tested.
