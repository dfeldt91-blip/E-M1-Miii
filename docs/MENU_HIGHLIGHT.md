# Menu, SCP and live-view palette colours (E-M1 Mark III 1.6)

Status: the menu/SCP selection highlight and the live-view overlay entries are
located and patched by two Mod Builder mods (`menu_colour`, `lv_overlay_alpha`).
The highlight was checked by the camera owner; the overlay transparency has been
checked in an E-M1 III emulator only. One open report: the owner still sees the
battery icon/percentage bright after the neutral overlay patch.

![Menu and SCP highlight, live view overlay: stock vs modded](menu_comparison.png)

Left column stock, right column with the highlight set to pink and the live-view
overlay at 50 %. Rows: Main Menu, SCP, Live View.

## 1. How the GUI colours work

The E-M1 III GUI is indexed colour: bitmap/font/rectangle drawing calls pass a
palette index. The main block holds, in the expanded GUI code blob (blob B,
`0x60c6c000..0x612f1000`), ARGB colour arrays (`0xAARRGGBB`, 4 bytes per entry)
for the OSD layers. The palette table the GUI uses is in initialised data and is
reassigned at run time:

| Item | Address | Notes |
|---|---:|---|
| GUI palette table | `0x61e9d270` | array of `u32` pointers, one per palette id |
| palette descriptor | `table[id]` -> `{u32 count, u32 colours}` | count 256 for the menu palettes |
| palette colour array | `colours + 4 * index` | ARGB entries |
| palette colour-array region | `0x6115af80..0x6116a158` | all palettes whose descriptors the emulator's run-time table resolved |

At boot the table entries do not hold the stock image's pointers: e.g. palette 6
is `0x6115e7e8 -> 0x6115e3e8` in the image but `0x6115c7a8 -> 0x6115c3a8` at run
time. The descriptors themselves are static; only the table entries move. This
is why a patch must target the colour arrays, and why the active palette for a
screen depends on the UI state (and possibly on stored settings).

The OSD palette RAM the compositor consumes is filled from these arrays
(`0x621f0194` plane 0, `0x621f0994` plane 1, `0x621f1194` plane 2, `0x621f1294`
img3 palette; 4-byte words `AABBGGRR`, alpha 5 bits). The display compositor
converts each ARGB entry to YCbCr + transparency (`tra = A >> 3`).

## 2. The selection highlight

The menu/SCP selection yellow is ARGB `0xffd5ff00` (RGB 213,255,0). It is not a
single global entry: each palette carries its own copy.

| Screen | Palette id | Entry address | Index | Stock value |
|---|---:|---:|---:|---|
| Main Menu | 9 | `0x6115d164` | 105 | `0xffd5ff00` |
| SCP | 45 | `0x61166244` | 89 | `0xffd5ff00` |

Proven in the emulator by a binary search over the palette entries: changing
one entry at a time and re-composing the screen; `0x6115d164` is the only entry
that removes the Main Menu selection colour, `0x61166244` the only one for the
SCP. Neighbouring entries in both palettes hold the darker steps of the same
ramp (hue ~70 deg, value 1.0 -> 0.3), so the mod rotates the whole family.

Other accent families in the menu palettes 4-8 are the yellow-green ramp (hue
~66-70) and the orange ramp (hue ~25, `0xffff6900`). The live-view information
readout (aperture/shutter) uses them too; the owner confirmed that patching them
changes the live-view readout colour.

## 3. The live-view overlay

On the shooting screen the neutral overlay entries of palette 6 are:

| Index | Stock ARGB | Role (emulator) |
|---:|---|---|
| 4 | `0xfffefefe` | white fill, 8,586 pixels of the shooting screen |
| 5, 6 | `0xffaaaaaa`, `0xff555555` | grey anti-aliasing |
| 28 | `0xfa555555` | grey detail |
| 16 | `0xff000000` | black shadow |
| 17 | `0x88000000` | shadow |
| 18 | `0x44000000` | shadow |
| 22 | `0xfaffffff` | battery percentage digits, and normal white UI text |
| 23, 24 | `0xcca7a7a7`, `0xaa626262` | percentage anti-aliasing |

`0x6115c3b8` (palette 6 entry 4) alone paints every one of the 8,586 white
pixels. Scaling only that entry leaves entries 5/6/16-18 at full strength, which
reads as a hard edge around the translucent fill; the mod therefore scales the
whole neutral set together. The battery percentage uses entry 22 (found by
decoding its bitmap: `bmp 674,324 28x32 lut=map`, 888 pixels of index 22,
`lut[22] = 22`), so 22-24 are scaled as well.

## 4. Open

* The owner still reports the battery icon/percentage bright after the neutral
  patch. In the emulator palette 6 entry 4 paints the battery icon and entry 22
  the percentage, so this points at a different active palette on the camera
  (the table entry depends on the UI state/settings) rather than at another
  entry in palette 6. A global neutral-ramp patch over
  `0x6115af80..0x6116a158` (493 stock matches for the neutral ARGB set) was
  analysed but is not shipped yet.
* The EVF overlay composes in the accent colours (orange, `0xfd6900` on the
  shooting screen), not the neutral white; the neutral transparency does not
  cover it.
* Which stored settings move the palette table entries is not decoded.

## 5. Tools

| Tool | Purpose |
|---|---|
| `tools/patch_menu_colour.py` | rotate the accent families of seven GUI palettes to any RGB hue (130 entries) |
| `tools/patch_lv_overlay_alpha.py` | scale the alpha of the neutral overlay entries (25/50/75 %) |
| `tools/modcore.py` | generators `menu_colour`, `lv_overlay_alpha` |
| `builder/mods.json` | the two app mods and their options |

The palette work was done by running the E139 firmware in flatpanda/om-emu's
E-M1 III port (the stock main block and the first `0xb2efe0` bytes of the
resource block), replaying its `menu-tft` and `switch-scp` scenarios, and
patching palette entries in the expanded image one at a time.
