# E-M1 Mark III mod builder

A small window app that:

1. downloads the official E-M1 Mark III firmware **1.6** from OM Digital Solutions' update server
   (the same request OM's updater makes) and checks its SHA-256,
2. lets you tick the mods you want,
3. writes `E1399999.BIN` for the camera's card updater.

No OM firmware is stored in this repository. The mods are edit lists (`mods.json`) that are applied to
your own download.

**Unofficial. Flashing modified firmware is at your own risk.**

## Mac app

GitHub builds a ready-to-run Mac app (workflow `.github/workflows/mac-app.yml`), with
Python, tkinter and lz4 inside, so nothing else needs installing:

1. Download the newest release from the repository's **Releases** page
   (https://github.com/dfeldt91-blip/E-M1-Miii/releases/latest):
   `E-M1-III-Mod-Builder-mac-apple-silicon.zip` (M1/M2/M3/M4 Macs) or `…-mac-intel.zip`.
2. Unzip it (double-click). Move **E-M1 III Mod Builder.app** to Applications if you like.
3. The app is not signed by Apple, so the first time: right-click (or Control-click) the app → **Open** →
   **Open**. If macOS still refuses (newer macOS versions), open **System Settings → Privacy & Security**,
   scroll down and click **Open Anyway**. Or run once in Terminal:
   `xattr -dr com.apple.quarantine "/Applications/E-M1 III Mod Builder.app"`

After a build, Finder opens with `E1399999.BIN` selected.

To build the app yourself on a Mac: `bash builder/mac/build_app.sh` (needs Python 3 from python.org).

### Universal Mac app and building it yourself

`E-M1-III-Mod-Builder-mac-universal.zip` (on releases from 1.11) runs natively on Apple silicon and Intel
Macs. It is built on Intel Macs (`builder/mac/build_universal.sh`: python.org's universal2 Python,
the arm64 and x86_64 Pillow/lz4 wheels fused with `delocate-merge`, PyInstaller `--target-arch
universal2`), because GitHub's Apple-silicon build machines are often unavailable.

To build it on your own Mac instead: download this repository (Code > Download ZIP), unzip it and
double-click `builder/mac/Build Mod Builder app (Mac).command` (first time: right-click > Open). It
installs python.org's Python 3.12 if needed (asks for your password) and leaves the app in `dist`.

## Windows app

From the same release page, download `E-M1-III-Mod-Builder-windows.zip`, unzip it and run
`E-M1 III Mod Builder.exe`. It is not signed, so Windows SmartScreen may say it "protected your PC":
click **More info**, then **Run anyway**. It works like the Mac app (`builder/windows/build_exe.sh`
builds it).

## Run it as a script

Needs Python 3.8 or newer, tkinter (included with the python.org installers for Windows and macOS),
and the `lz4` and `pillow` packages (Pillow draws the frame images):

```bash
python3 -m pip install lz4 pillow
```

```bash
python3 builder/em1iii_builder.py
```

Without a window:

```bash
python3 builder/em1iii_builder.py --list
```

```bash
python3 builder/em1iii_builder.py --cli --mods panorama,hhrs_flash --out ~/E-M1III-firmware
```

`--mods all` or `--mods none` (stock 1.6, for going back to stock).
`--stock FILE` uses a file you already downloaded; it must be the official 1.6 file.

The download and your settings are kept in `~/.em1iii-mod-builder/`.

## Mods

| id | Mod | Camera status |
|---|---|---|
| `panorama` | XPAN aspect 65:24 (replaces 7:6) with its own "XPAN" SCP icons | aspect worked (1.5 build); icons 1.666 |
| `stack_any_lens` | In-camera focus stacking with any lens | worked (1.5 build) |
| `keyline_mono` | Key Line II in black and white | worked (1.5 build) |
| `arrow_keys` | More arrow-key functions | not tested |
| `hhrs_flash` | Flash in handheld High Res | worked (1.5 build) |
| `hires_art` | Art filters in High Res (colour/tone only) | worked (1.5 build) |
| `scp_menu` | SCP bottom-right cell (Button Function) opens the main menu, titled "Menu" | worked (1.6, 1.679) |
| `sharp_scale` | Sharpness −2 off, −1 25 %, 0 50 %, +1 75 %, +2 100 % (stock +2) | worked (1.6, 1.680) |
| `cmode_video` | Assign to Custom Mode works in movie mode for C1/C2/C3/C4; that C slot then opens in video | worked (1.6, 1.681; C1-C4 verified) |
| `filename_underscore` | Edit Filename also offers `_` after Z, so file names can start with an underscore | worked (1.6, 1.700) |
| `iso_auto_low` | ISO-Auto goes down to ISO 64; ISO-Auto Set Default offers L64, L80, L100, L125 and L160 as the minimum | 1.6 menu: emulator 2.534; camera 1.706-1.709 |
| `iso_auto_high` | ISO-Auto Upper Limit also offers 12800 and 25600 (photo and movie); Default still stops at 6400 | worked (1.6, owner-tested) |
| `drive_single_toggle` | Mechanical Single checkbox in `j/Y Settings` (Custom Menu D2); unchecking greys Single out in the SCP Drive picker | v2 camera test: greyed out, but the row is still shown |
| `rec_limit` | Movie recording limit 29 min / 2 h raised to 9 h | 1.6, 1.709 |
| `owner_title` | The main menu's "Shooting Menu 1" title shows your own text (name, phone; up to 36 characters, no `@`) | worked (1.6, 1.701) |
| `white_frame` | Frame art effect as a plain white border; width setting (% of the short side); also in Panorama when that mod is enabled | worked (1.6, 1.664/1.665) |
| `underwater_mono` | Underwater picture mode in black and white; tint setting | worked (1.6, 1.674) |
| `menu_colour` | Menu Highlight Color (yellow stock, or green/blue/red/purple/cyan/pink) | experimental: not camera-tested |
| `lv_overlay_alpha` | Live View Overlay Transparency (25/50/75 % opacity) | experimental: not camera-tested |
| `color_profile` | Color Profile editor (PM 7/i-Enhance repurposed): custom button cycles Off/Saturation/Luminance/Hue/Off over live view with the live-view HUD hidden; 12 saturation bars (-5..+5), 12 luminance bars (-5..+5) and 12 hue-shift bars (-7..+7) with SATURATION/LUMINANCE/HUE headings, stored per mode (Color Profile/I-Enhanced, Vivid, Natural, Muted, Portrait; stock names kept, I-Enhanced shown as Color Profile); front (sub) dial selects the channel (direction reversed), rear (main) dial edits the value; saturation/luminance in `0xf6fa`, hue in hidden 6-byte preset properties with marker bytes; hue written to builder record `+18` (step x 1000); button stub at `0x600d8d00` so panorama does not overlap; owner-title language guard; native Color Profile defaults | OM-Emu verified (`0x2532`): UI/storage/clamping, per-mode hue mapping, dial controls, builder `+18` output, full S1/S2 capture, owner-title separation in all-mods builds, and zero overlap with panorama/other mods; not camera-tested |

All mods were developed and tested on a 1.5-based file. For 1.6 each one was checked byte by byte:
every changed byte, the code and data around it, and every firmware address the new code uses are
the same in 1.5 and 1.6. The exception is Panorama, where four addresses moved in 1.6 and were adjusted
(`adapt_16` in `tools/patch_aspect.py`). The only 1.6-derived build tried on a camera so far is the
separate v2 Art Filter clone pack: it booted and reported 1.8, but its new menu/SCP entries were not
visible. Its corrected v3 build has not been flashed.

## Install on the camera

1. Charge the battery fully.
2. Copy `E1399999.BIN` to the SD card as `DCOLYMP/E1399999.BIN`. `DCOLYMP` is a folder at the top level
   of the card, next to `DCIM`. It must be the only `E139….BIN` file on the card.
3. With the camera off, hold **OK** and switch it on to start the card update. Wait until the light
   stops (it may blink or simply go out), then switch the camera off and on.
4. Delete `DCOLYMP/E1399999.BIN` from the card afterwards.

To go back to stock, build with no mods.

## For developers

`mods.json` is generated from the patch tools in `tools/`:

```bash
MN10300_BIN=/path/to/mn10300-elf/bin python3 tools/make_modpack.py OLY_E_139_1600_0000_0000.BIN builder/mods.json
```

It runs each tool on the official file on its own and records the changed bytes: block 0 at runtime
addresses (both olycompress blobs expanded), other blocks at plain offsets. Each mod also stores a
SHA-256 of the stock bytes under its edits. The generator fails if two mods change the same byte, or if
the merged edit lists differ from running all tools one after another. `tools/modcore.py` holds the
download, apply and rebuild code that the app uses.
