# Card-backed look library — phase 2 (E-M1 III 1.6)

Status: **built and statically verified; awaiting camera test.** `v1802` is the
camera-proven colour-only build. `v1803` added per-look Custom/SCP snapshots and
half-press write-back. `v1804` fixed pointer encoding. `v1805` moved writes off
the shutter path after half-press in the SCP menu caused a reboot. `v1807`
hooked the stock SCP setter for immediate saves, but the user confirmed that
leaving SCP with a half-press still reboots. `v1808` removes that hook and saves
from the Picture Mode button instead. The user performs all flashing and card
writes.

## What this build does

- `Custom` (Picture Mode entry 6) is routed to pipeline 11 (Color Profile), as
  in `tools/patch_looks.py`; the stock colour builder call at `0x603def9a` is
  redirected to a stub at `0x600d5a00`.
- On the first shutter half-press after power-on, the HLS_EVENT hook at
  `0x6081795c` loads `C:\EM1MOD\LOOKS.BIN`, validates magic `"EM1L"`, version
  `3`, count `12`, and mirrors the 12 × 60-byte colour records, 12 × 16-byte
  names and 12 × 16-byte SCP snapshots into a malloc'd buffer's uncached alias.
  Pointer and magic are kept in the proven halfwords used by `patch_looks.py`.
- The engine reads the active index from an unreferenced uncached RAM halfword,
  **`0xa1e83156`**, clamps it to 0..11, and injects that record's hue/lightness
  into the colour records and saturation into the request. If the card is
  missing or invalid, built-in fallback tables of the same twelve looks and SCP
  snapshots are used.
- The custom-button function `284` ("Picture Mode" in the picker) first calls
  `SAVE`. `SAVE` compares the eight mapped Custom values with the active look's
  card snapshot; if any differ, it rewrites the whole `LOOKS.BIN` and the button
  **stays on the same look**. If nothing changed, it cycles the active look
  0..11 and applies that look's SCP snapshot through the GUI setter
  `0x602ca855`.
- **The stock SCP setter entry is unmodified.** No file I/O runs from inside the
  setter, the SCP menu, or the shutter half-press path. This avoids the reboot
  seen in `v1807`.
- Saving now takes one Picture Mode button press after leaving the SCP menu.
  Press once to flush the current Custom values into the active look; press
  again to advance to the next look.
- The active look index is still RAM-only. The card stores per-look settings,
  but not which look is active.
- No stock property key is virtualized, no picture-mode validator is extended,
  no H/S/M rendering hook is used. Firmware sections are never written at
  runtime.

### Change history

- `v1803`: added SCP snapshots and half-press write-back.
- `v1804`: fixed three pointer-encoding bugs in `v1803` (pointer halfword into
  the wrong register, wrong fallback-table offset, uncached mirror not refreshed).
- `v1805`: moved the write from the half-press trampoline to the look button.
  This stopped the SCP-menu reboot but required leaving a look to save.
- `v1806`: internal intermediate, not released.
- `v1807`: hooked the SCP setter so changes save immediately, with no button
  press, look change, or shutter half-press. **Rejected after user test:** leaving
  SCP with a half-press reboots the camera.
- `v1808`: removed the setter hook. The Picture Mode button saves changes on
  its first press, then cycles on later presses.

## Files

```text
E1399999_LookLibrary_v1808.BIN
version 0x1808
sha256 43cec4fba1e86f0e2fdc5e88b84b5929baa831db621692d339b21f056225cfb0

EM1MOD/LOOKS.BIN
1112 bytes (0x458), magic "EM1L", version 3, count 12
sha256 58653a15d747d6d42992a29161876c5b3545ab462e3a346d3a71c9c8fa7c532c

Previous camera-proven colour-only build:
E1399999_LookLibrary_v1802.BIN
sha256 e8eaafe5869d5e060346ac9c3f72da65bfc5b5190a7201619b1e6a317e046941

Superseded:
E1399999_LookLibrary_v1803.BIN   (broken SCP pointers)
E1399999_LookLibrary_v1804.BIN   (half-press write caused SCP-menu reboot)
E1399999_LookLibrary_v1805.BIN   (save required leaving a look)
E1399999_LookLibrary_v1807.BIN   (setter hook rebooted on half-press exit)
```

Build and verify:

```sh
python3 tools/patch_look_library.py OLY_E_139_1600_0000_0000.BIN \
    E1399999_LookLibrary_v1808.BIN --version 0x1808 --card .
python3 tools/verify_look_library.py E1399999_LookLibrary_v1808.BIN .
```

To choose the twelve built-in fallbacks / card contents:

```sh
python3 tools/patch_look_library.py OLY_E_139_1600_0000_0000.BIN OUT.BIN \
    --looks provia,velvia,astia,cl_chrome,cl_neg,provia400,reala,etterna,bleach,bleach_green,kchrome,portra \
    --card CARD_DIR
```

## Card format (v3)

```text
"EM1L" (u32), u8 version=3, u8 count=12, u16 reserved=0
12 x 60 bytes: {12 x (i16 hue, i16 lightness), 12 x i8 saturation}
12 x 16 bytes: ASCII name, NUL-padded
12 x 16 bytes: SCP snapshot: 8 x i8 values + 8 reserved bytes
```

SCP snapshot byte order:

| Byte | SID | Setting |
|---:|---:|---|
| 0 | `0xd3` | Custom base mode |
| 1 | `0xcd` | Contrast |
| 2 | `0xce` | Sharpness |
| 3 | `0xcf` | Saturation |
| 4 | `0xd0` | Gradation |
| 5 | `0x134` | Effect |
| 6 | `0xd1` | Color Filter |
| 7 | `0xd2` | Monochrome Color |

The shipped defaults are Natural base (`1`), normal Contrast/Sharpness/
Saturation (`0`), Gradation Auto (`3`), and no effect/filter/monochrome colour.
All twelve looks start with the same SCP snapshot; each look can then acquire
its own values when you change a setting in the Custom/SCP menu.

## Editing the colour data on the card

Use `tools/edit_looks_bin.py`. It only touches the 12 × 60-byte colour records;
names and SCP snapshots are left alone unless you edit their JSON fields.

```sh
# Show all 12 looks
python3 tools/edit_looks_bin.py EM1MOD/LOOKS.BIN --list

# Dump editable recipe values, edit looks.json, then write them back
python3 tools/edit_looks_bin.py EM1MOD/LOOKS.BIN --dump looks.json
python3 tools/edit_looks_bin.py EM1MOD/LOOKS.BIN --load looks.json

# Replace look 3 (0-based) with a named recipe and rename it
python3 tools/edit_looks_bin.py EM1MOD/LOOKS.BIN --set 3 velvia

# Replace look 5 without changing its 16-byte name field
python3 tools/edit_looks_bin.py EM1MOD/LOOKS.BIN --set 5 ektar --keep-name
```

JSON uses the same step scale as `tools/looks_library.py`:

- `hue` and `light`: 12 integers from -7 to +7, in wheel-sector order.
- `sat`: 12 integers from -5 to +5, in wheel-sector order.
- Sector order: yellow, orange, orange-red, red, magenta, violet, blue,
  blue-cyan, cyan, green-cyan, green, yellow-green.
- The tool converts the recipe arrays into the card's interleaved
  `(hue, lightness)` engine records before writing.

On the card, each 60-byte record is 12 little-endian `(i16 hue, i16 lightness)`
pairs followed by 12 signed saturation bytes. Hue steps map to ±7000 in 1000
steps; lightness steps map to -300..+300 through the stock LUT.

## Camera test steps

1. Copy `E1399999.BIN` (renamed from `E1399999_LookLibrary_v1808.BIN`) and the
   `EM1MOD` folder with the 1112-byte `LOOKS.BIN` to the card.
2. In the camera menu, assign button function **284 / "Picture Mode"** to a
   custom button.
3. Half-press the shutter once, then enter Custom picture mode and live view.
4. Press the assigned button repeatedly. Each press should advance the active
   look, visibly change colour, and apply that look's Sharpness/Saturation/etc.
   to the Custom settings menus. After 12 presses it wraps to look 1.
5. In the Custom/SCP menu change Sharpness, Saturation, Contrast, Gradation,
   base mode, effect, colour filter, or monochrome colour. Back out normally;
   half-pressing the shutter should no longer reboot the camera.
6. Press the Picture Mode button **once**. If a value changed, the card is
   rewritten and the active look does **not** change. Power off, remove the
   card, and confirm `EM1MOD\LOOKS.BIN` is still 1112 bytes and its Modified
   timestamp / SHA-256 changed from
   `58653a15d747d6d42992a29161876c5b3545ab462e3a346d3a71c9c8fa7c532c`.
7. Press the Picture Mode button again. It should now cycle to the next look.
8. Reinsert the card, cycle away and back to the same look; the changed setting
   should be applied again.
9. Power-cycle (battery out). The active index is RAM-only, so it resets to
   look 1, but each look's saved SCP values should remain on the card.
10. Remove the card and confirm the built-in fallback looks and SCP snapshots
    still work.

## Known limits / risks

- **The SD write-back path is statically verified but not camera-tested in
  `v1808`.** It uses only stock file APIs, and the button-triggered write is the
  same approach `v1805` used, but no write now runs inside SCP or on half-press.
- Saving is no longer immediate: one Picture Mode button press is required after
  changing Custom/SCP values. The first press after a change saves to the active
  look without cycling.
- Dirty detection is a value comparison. If the camera's current Custom values
  differ from the active snapshot when the Picture Mode button is pressed, those
  values are saved into the active look. This is intentional: the card follows
  the camera.
- If the card is write-protected, full, or removes the file handle, the write is
  skipped silently and the button still cycles. The existing colour engine
  continues to work from the in-RAM mirror.
- `0xa1e83100` (apply guard) and `0xa1e83102` (save guard) were chosen because
  both aliases have zero code references in stock 1.6, like the active index.
  The apply guard is now only a re-entry guard; the stock setter is untouched.
- Setting SID `0xd3` changes the visible Custom base mode, but the colour engine
  still selects the active look from RAM; the two are intentionally decoupled.
- The hidden Color Profile settings `0x399..0x3bc` have stock validator range
  `-5..+5`, not `-7..+7`; this build writes colour data straight into the
  engine, so that limit does not apply here.
- `--sid-index` is a legacy `v1800`/`v1801` experiment and is **not valid for
  v1803+ SCP snapshots**; use the default RAM-index build.
- There is no on-screen list of look names. Selection is by button cycling;
  extending the stock validator list past six restarts the camera.

## Address quick reference

| Item | Address |
|---|---:|
| Colour builder hook site | `0x603def9a` |
| Engine stub / gmap | `0x600d5a00` / `0x600d5abf` |
| Fallback colour table | `0x600d8010` |
| Fallback SCP table | `0x600d82e0` |
| Snapshot pointer helper | `0x600d83d0` |
| SCP apply helper | `0x600d8420` |
| SCP save helper | `0x600d8500` |
| File path / mode strings | `0x600d87a0` / `0x600d87c0` |
| Stock SCP setter entry (unmodified) | `0x602ca855` |
| HLS_EVENT half-press hook | `0x6081795c` |
| SD loader | `0x600d5d00` |
| Button action-99 stub | `0x600d6180` |
| Active look index (RAM) | `0xa1e83156` |
| Loader magic / pointer halfwords | `0xa1e83192/0xa1e831b6`, `0xa1e83152/0xa1e831ce` |
| Apply / save guards | `0xa1e83100`, `0xa1e83102` |
| Once-per-power-on guard | `0xa1e8a13e` |

See `patch_look_library.py` for the emitted stubs and
`verify_look_library.py` for the static checks.
