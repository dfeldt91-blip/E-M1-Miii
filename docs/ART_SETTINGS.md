# Art Filter settings inventory (probe A5.1)

Status: **static inventory complete**. Firmware: stock E-M1 Mark III 1.6
(`OLY_E_139_1600_0000_0000.BIN`). Read-only probe: no camera was used and
nothing was flashed or patched.

Sources: `tools/art_atlas.py` output (`work/art_atlas.json`), the block-2
setting-name table (`0x20403f0`, stride `52`), the property map
(`0x604e4d90`), the validator table (`0x604da438`), blob B (`0x60c6c000`) and
the English language section in block 1. All runtime addresses are from the
decompressed image with runtime base `0x60021020`.

## Summary

| Item | Count |
|---|---:|
| Setting→SCP map records (`0x611c22b8`, stride 16, end `0x611c2508`) | **37** |
| Art Filter ON/OFF settings | 31 |
| Standard Picture Mode ON/OFF settings | 6 |
| Art filter families in the menu name lists | 16 (32 menu entries) |
| Effect-type setting IDs shared by several Art records | **12** (used by 27 of the 31 Art records) |
| Art records with no effect-type ID (`0xffffffff`) | 4 |
| Distinct `pair` values in the 37 records | 16 |
| IDs proven **not** reachable to image code | **2** (`0x3e` SCP row, `0x8bf1` property) |
| Settings in this map proven reachable to image code | 0 |

## The map record

The setting→SCP map is at `0x611c22b8` in blob B, 37 records of 16 bytes,
ending at `0x611c2508`. The bound is followed immediately by debug strings
(`"[GuiApp] Cursor_Move_1CNL_Chkbox_Actuator::invalid_act_colortone."`), so the
map cannot simply grow in place.

Decoded layout (the first three words are also visible in the disassembly at
`0x60deb5e5` and `0x60dec2cc`/`0x60dec5b4`):

```c
struct {
    uint16_t setting_id;   // block-2 name-table row
    uint16_t gui;          // Picture Mode GUI byte (validator alt value)
    uint16_t pair_lo;      // "SCP pair", low half
    uint16_t pair_hi;      // "SCP pair", high half
    uint32_t index;        // block-2 row of MODE_ART_EFFECT_TYPE_*, or 0xffffffff
    uint32_t value;        // name-list / Picture Mode value, or 0xffffffff
};
```

Examples:

```text
0x611c22b8  57 01 07 00 46 00 4f 00 ff ff ff ff ff ff ff ff
            id=0x157 gui=0x07 pair=0x004f0046 index=-1 value=-1
0x611c2318  14 04 08 00 46 00 4f 00 6a 01 00 00 11 86 05 00
            id=0x414 gui=0x08 pair=0x004f0046 index=0x16a value=0x00058611
0x611c2338  5f 01 09 00 45 00 4e 00 ff ff ff ff 45 00 00 00
            id=0x15f gui=0x09 pair=0x004e0045 index=-1 value=0x00000045
```

Field notes:

* `gui` matches the validator alt list exactly for all 22 GUI values in the
  map (`0x07` i-Finish, `0x00` Vivid, `0x02` Flat, `0x05` Soft, `0x03`
  Monochrome, `0x06` Custom, `0x08`..`0x3f` Art). It is the picture-mode
  selector byte, not a per-setting value.
* `index` is **not** an SCP icon index. It is a block-2 name-table row: `362`
  = `0x16a` = `MODE_ART_EFFECT_TYPE_POPART`, `593` = `0x251` =
  `MODE_ART_EFFECT_TYPE_MINIATURE`, `1423` = `0x58f` =
  `MODE_ART_EFFECT_TYPE_BLEACH_BYPASS`, etc. It is the SCP/effect row that a
  filter family shares.
* `value` is the name-list value/Picture Mode value (`0x58611` Pop Art I,
  `0x58612` Pop Art II, `0x45` Soft Focus, `0xdb` Instant Film). It is
  `0xffffffff` only for the six standard Picture Mode records; all 31 Art
  records carry a value, including the four without an effect type.
* `pair` is two `u16`. In the colortone checkbox actuator both halves are
  compared against a runtime actuator id, and `pair_hi == 0x4f` is
  special-cased (`0x60deb883`). Its exact semantic identity (SCP cell ids,
  menu ids or something else) is **not proven**. The struct comment in
  [ART_FILTER_MENU.md](ART_FILTER_MENU.md) calls it the "SCP pair".

## Namespace: setting names live in block 2, not the English language section

The setting IDs index the ASCII name table at `0x20403f0` in block 2 (stride
52). That is where `MODE_COLORTONE_*` names come from. Resolving the **same
numeric SID in the English UTF-16 language section** (block 1 section 8,
pointer table `0x32c9c`, 3929 strings) does not return the setting's label - it
is a different namespace. Examples:

| Setting ID | Block-2 name row | English string at the same SID |
|---:|---|---|
| `0x15f` | `MODE_COLORTONE_FANTASIC_FOCUS_ONOFF` | `P/A/S/M` |
| `0x414` | `MODE_COLORTONE_POPART_TYPE1_ONOFF` | `B2` |
| `0x41c` | `MODE_COLORTONE_TOY_PHOTO_TYPE3_ONOFF` | `4"×8" Panorama` |
| `0x595` | `MODE_COLORTONE_BLEACH_BYPASS_TYPE1_ONOFF` | `Select the AF target and AF mode.` |

The English section is still the correct place for the Art Filter **menu
names** (`0xa75` Pop Art, `0xa76` Pop Art II, ...), which is why the atlas uses
it for the six name lists. The tables below therefore give both strings: the
block-2 name row (authoritative for the setting) and the block-1 English text
(shown only to document that it is unrelated).

## Art Filter setting records (31)

`Pair` is the raw `0xhhhhllll` word. `Index field` is the block-2 row at
`index`; `-` means `0xffffffff`. `Scope` is the property and sub-index that
stores the setting.

| # | Setting | Name row (block 2) | Block-1 English @ SID | Pair | Index field (SCP/effect row) | Family | GUI | Scope |
|---:|---:|---|---|---|---|---|---:|---|
| 6 | `0x414` | `MODE_COLORTONE_POPART_TYPE1_ONOFF` | 'B2' | `0x004f0046` | `0x16a` MODE_ART_EFFECT_TYPE_POPART | Pop Art 1 | `0x08` | Global, `0xf901/0` |
| 7 | `0x415` | `MODE_COLORTONE_POPART_TYPE2_ONOFF` | 'B3' | `0x004f0046` | `0x16a` MODE_ART_EFFECT_TYPE_POPART | Pop Art 2 | `0x08` | Global, `0xf901/1` |
| 8 | `0x15f` | `MODE_COLORTONE_FANTASIC_FOCUS_ONOFF` | 'P/A/S/M' | `0x004e0045` | - (`0xffffffff`) | Soft Focus | `0x09` | Global, `0xed61/8` |
| 9 | `0x416` | `MODE_COLORTONE_DAYDREAM_TYPE1_ONOFF` | 'B4' | `0x00500047` | `0x16d` MODE_ART_EFFECT_TYPE_DAYDREAM | Pale & Light Color 1 | `0x0a` | Global, `0xf901/2` |
| 10 | `0x417` | `MODE_COLORTONE_DAYDREAM_TYPE2_ONOFF` | 'B5' | `0x00500047` | `0x16d` MODE_ART_EFFECT_TYPE_DAYDREAM | Pale & Light Color 2 | `0x0a` | Global, `0xf901/3` |
| 11 | `0x161` | `MODE_COLORTONE_LIGHT_TONE_ONOFF` | 'ART10' | `0x00510048` | - (`0xffffffff`) | Light Tone | `0x0b` | Global, `0xed61/10` |
| 12 | `0x418` | `MODE_COLORTONE_ROUGH_MONOCHRO_TYPE1_ONOFF` | 'B6' | `0x0053004a` | `0x16b` MODE_ART_EFFECT_TYPE_ROUGH_MONOCHROME | Grainy Film 1 | `0x0c` | Global, `0xf901/4` |
| 13 | `0x419` | `MODE_COLORTONE_ROUGH_MONOCHRO_TYPE2_ONOFF` | 'B7' | `0x0053004a` | `0x16b` MODE_ART_EFFECT_TYPE_ROUGH_MONOCHROME | Grainy Film 2 | `0x0c` | Global, `0xf901/5` |
| 14 | `0x41a` | `MODE_COLORTONE_TOY_PHOTO_TYPE1_ONOFF` | 'B8' | `0x00520049` | `0x16c` MODE_ART_EFFECT_TYPE_TOY_PHOTO | Pin Hole 1 | `0x0d` | Global, `0xf901/6` |
| 15 | `0x41b` | `MODE_COLORTONE_TOY_PHOTO_TYPE2_ONOFF` | 'B9' | `0x00520049` | `0x16c` MODE_ART_EFFECT_TYPE_TOY_PHOTO | Pin Hole 2 | `0x0d` | Global, `0xf901/7` |
| 16 | `0x41c` | `MODE_COLORTONE_TOY_PHOTO_TYPE3_ONOFF` | '4"×8" Panorama' | `0x00520049` | `0x16c` MODE_ART_EFFECT_TYPE_TOY_PHOTO | Pin Hole 3 | `0x0d` | Global, `0xf901/8` |
| 17 | `0x41d` | `MODE_COLORTONE_MINIATURE_TYPE1_ONOFF` | '4"×10" Panorama' | `0x00580056` | `0x251` MODE_ART_EFFECT_TYPE_MINIATURE | Diorama 1 | `0x0e` | Global, `0xf901/9` |
| 18 | `0x41e` | `MODE_COLORTONE_MINIATURE_TYPE2_ONOFF` | '4"×11" Panorama' | `0x00580056` | `0x251` MODE_ART_EFFECT_TYPE_MINIATURE | Diorama 2 | `0x0e` | Global, `0xf901/10` |
| 19 | `0x41f` | `MODE_COLORTONE_CROSS_PROCESS_TYPE1_ONOFF` | '4"×12" Panorama' | `0x00570055` | `0x16e` MODE_ART_EFFECT_TYPE_CROSS_PROCESS | Cross Process 1 | `0x0f` | Global, `0xf901/11` |
| 20 | `0x420` | `MODE_COLORTONE_CROSS_PROCESS_TYPE2_ONOFF` | '10cm×30cm Panorama' | `0x00570055` | `0x16e` MODE_ART_EFFECT_TYPE_CROSS_PROCESS | Cross Process 2 | `0x0f` | Global, `0xf901/12` |
| 21 | `0x166` | `MODE_COLORTONE_GENTLE_SEPIA_ONOFF` | 'Myset2' | `0x005d005b` | - (`0xffffffff`) | Gentle Sepia | `0x10` | Global, `0xed61/15` |
| 22 | `0x421` | `MODE_COLORTONE_DRAMATIC_TONE_TYPE1_ONOFF` | '89mm×254mm Panorama' | `0x00610060` | `0x16f` MODE_ART_EFFECT_TYPE_DRAMATIC_TONE | Dramatic Tone 1 | `0x11` | Global, `0xf901/13` |
| 23 | `0x422` | `MODE_COLORTONE_DRAMATIC_TONE_TYPE2_ONOFF` | 'A Mode' | `0x00610060` | `0x16f` MODE_ART_EFFECT_TYPE_DRAMATIC_TONE | Dramatic Tone 2 | `0x11` | Global, `0xf901/14` |
| 24 | `0x423` | `MODE_COLORTONE_LIGNE_CLAIR_TYPE1_ONOFF` | 'B Mode' | `0x00a400a3` | `0x170` MODE_ART_EFFECT_TYPE_LIGNE_CLAIR | Key Line 1 | `0x12` | Global, `0xf901/15` |
| 25 | `0x424` | `MODE_COLORTONE_LIGNE_CLAIR_TYPE2_ONOFF` | 'C Mode' | `0x00a400a3` | `0x170` MODE_ART_EFFECT_TYPE_LIGNE_CLAIR | Key Line 2 | `0x12` | Global, `0xf901/16` |
| 26 | `0x425` | `MODE_COLORTONE_PASTEL_TYPE1_ONOFF` | 'M Value' | `0x00b700b5` | `0x1d3` MODE_ART_EFFECT_TYPE_PASTEL | Watercolor 1 | `0x13` | Global, `0xf901/17` |
| 27 | `0x426` | `MODE_COLORTONE_PASTEL_TYPE2_ONOFF` | 'FP M Value' | `0x00b700b5` | `0x1d3` MODE_ART_EFFECT_TYPE_PASTEL | Watercolor 2 | `0x13` | Global, `0xf901/18` |
| 28 | `0x427` | `MODE_COLORTONE_VINTAGE_TYPE1_ONOFF` | 'Channel' | `0x00c300c2` | `0x291` MODE_ART_EFFECT_TYPE_VINTAGE | Vintage 1 | `0x1a` | Global, `0xf901/19` |
| 29 | `0x428` | `MODE_COLORTONE_VINTAGE_TYPE2_ONOFF` | 'Level' | `0x00c300c2` | `0x291` MODE_ART_EFFECT_TYPE_VINTAGE | Vintage 2 | `0x1a` | Global, `0xf901/20` |
| 30 | `0x429` | `MODE_COLORTONE_VINTAGE_TYPE3_ONOFF` | 'TTL Value' | `0x00c300c2` | `0x291` MODE_ART_EFFECT_TYPE_VINTAGE | Vintage 3 | `0x1a` | Global, `0xf901/21` |
| 31 | `0x42a` | `MODE_COLORTONE_PARTCOLOR_TYPE1_ONOFF` | 'Auto Value' | `0x00c500c4` | `0x293` MODE_ART_EFFECT_TYPE_PARTCOLOR | Partial Color 1 | `0x1b` | Global, `0xf901/22` |
| 32 | `0x42b` | `MODE_COLORTONE_PARTCOLOR_TYPE2_ONOFF` | 'FP TTL Value' | `0x00c500c4` | `0x293` MODE_ART_EFFECT_TYPE_PARTCOLOR | Partial Color 2 | `0x1b` | Global, `0xf901/23` |
| 33 | `0x42c` | `MODE_COLORTONE_PARTCOLOR_TYPE3_ONOFF` | 'Auto' | `0x00c500c4` | `0x293` MODE_ART_EFFECT_TYPE_PARTCOLOR | Partial Color 3 | `0x1b` | Global, `0xf901/24` |
| 34 | `0x595` | `MODE_COLORTONE_BLEACH_BYPASS_TYPE1_ONOFF` | 'Select the AF target and AF mode.' | `0x00da00d9` | `0x58f` MODE_ART_EFFECT_TYPE_BLEACH_BYPASS | Bleach Bypass 1 | `0x3c` | Global, `0xf901/25` |
| 35 | `0x596` | `MODE_COLORTONE_BLEACH_BYPASS_TYPE2_ONOFF` | '3f' | `0x00da00d9` | `0x58f` MODE_ART_EFFECT_TYPE_BLEACH_BYPASS | Bleach Bypass 2 | `0x3c` | Global, `0xf901/26` |
| 36 | `0x5a0` | `MODE_COLORTONE_PLACAME_ONOFF` | 'Intrvl. Sh./Time Lapse' | `0x00dc00db` | - (`0xffffffff`) | Instant Film | `0x3f` | Global, `0xed61/25` |

## Standard Picture Mode setting records (6)

These are the ordinary Picture Mode ON/OFF settings, not Art filters. They are
in the same 37-record map and share `pair = 0x004f0046` with Pop Art I/II.

| # | Setting | Name row (block 2) | Block-1 English @ SID | Pair | Index field | Family | GUI (validator alt) | Scope |
|---:|---:|---|---|---|---|---|---:|---|
| 0 | `0x157` | `MODE_COLORTONE_I_FINISH_ONOFF` | 'ART3' | `0x004f0046` | - (`0xffffffff`) | i-Finish | `0x07` | Global, `0xed61/3` |
| 1 | `0x158` | `MODE_COLORTONE_VIVID_ONOFF` | 'ART4' | `0x004f0046` | - (`0xffffffff`) | Vivid | `0x00` | Global, `0xed61/4` |
| 2 | `0x15a` | `MODE_COLORTONE_FLAT_ONOFF` | 'ART6' | `0x004f0046` | - (`0xffffffff`) | Flat | `0x02` | Global, `0xed61/0` |
| 3 | `0x15b` | `MODE_COLORTONE_SOFT_ONOFF` | 'ART7' | `0x004f0046` | - (`0xffffffff`) | Soft | `0x05` | Global, `0xed61/1` |
| 4 | `0x15c` | `MODE_COLORTONE_MONOCHROME_ONOFF` | 'ART8' | `0x004f0046` | - (`0xffffffff`) | Monochrome | `0x03` | Global, `0xed61/2` |
| 5 | `0x15d` | `MODE_COLORTONE_CUSTOM_ONOFF` | 'HDMI' | `0x004f0046` | - (`0xffffffff`) | Custom | `0x06` | Global, `0xed61/6` |

## Global or per-filter?

All 37 are **global camera settings** stored in the camera settings database,
keyed by filter/type - not session-local switches
([ART_FILTER_MENU.md](ART_FILTER_MENU.md)). The Art records are additionally
per-filter in *scope*: `0x414` is the Pop Art I toggle, `0x415` the Pop Art II
toggle, and so on. The six PM records are keyed per standard picture mode.

Two layers of ON/OFF exist: a master layer in property `0xed61`
(`0x15e` Pop Art, `0x160` Pale & Light, ...) and a per-type layer in property
`0xf901` (`0x414`/`0x415` Pop Art I/II, ...). The map carries the per-type
layer for most filters; Soft Focus, Light Tone, Gentle Sepia and Instant Film
have no per-type ID *in this map*, and their only mapped ONOFF sits in
`0xed61`.

## Shared IDs and aliasing

### Effect-type IDs shared by several ONOFF settings

| Effect-type SID | Name row | Property | Used by ONOFF settings | Family |
|---:|---|---|---|---|
| `0x16a` | `MODE_ART_EFFECT_TYPE_POPART` | `0x44c1` | `0x414`, `0x415` | Pop Art |
| `0x16b` | `MODE_ART_EFFECT_TYPE_ROUGH_MONOCHROME` | `0x44c1` | `0x418`, `0x419` | Grainy Film |
| `0x16c` | `MODE_ART_EFFECT_TYPE_TOY_PHOTO` | `0x44c1` | `0x41a`, `0x41b`, `0x41c` | Pin Hole |
| `0x16d` | `MODE_ART_EFFECT_TYPE_DAYDREAM` | `0x44c1` | `0x416`, `0x417` | Pale & Light Color |
| `0x16e` | `MODE_ART_EFFECT_TYPE_CROSS_PROCESS` | `0x44c1` | `0x41f`, `0x420` | Cross Process |
| `0x16f` | `MODE_ART_EFFECT_TYPE_DRAMATIC_TONE` | `0x44c1` | `0x421`, `0x422` | Dramatic Tone |
| `0x170` | `MODE_ART_EFFECT_TYPE_LIGNE_CLAIR` | `0x44c1` | `0x423`, `0x424` | Key Line |
| `0x1d3` | `MODE_ART_EFFECT_TYPE_PASTEL` | `0x44c1` | `0x425`, `0x426` | Watercolor |
| `0x251` | `MODE_ART_EFFECT_TYPE_MINIATURE` | `0x44c1` | `0x41d`, `0x41e` | Diorama |
| `0x291` | `MODE_ART_EFFECT_TYPE_VINTAGE` | `0x44c1` | `0x427`, `0x428`, `0x429` | Vintage |
| `0x293` | `MODE_ART_EFFECT_TYPE_PARTCOLOR` | `0x44c1` | `0x42a`, `0x42b`, `0x42c` | Partial Color |
| `0x58f` | `MODE_ART_EFFECT_TYPE_BLEACH_BYPASS` | `0x44c1` | `0x595`, `0x596` | Bleach Bypass |

`0x169 MODE_ART_EFFECT_TYPE` (property `0x44c1/0`) is the generic parent row; no
record in the 37-map points at it. No `MODE_ART_EFFECT_TYPE_*` row is referenced
for Soft Focus, Light Tone, Gentle Sepia or Instant Film (their records have
`index = 0xffffffff`), which is an open question below.

### Other sharing

* `pair = 0x004f0046` is shared by map records 0-7 (six standard PM settings
  plus Pop Art I/II). Every other pair value is used by one family only;
  there are 16 distinct pair values total.
* No setting ID in the map is duplicated: all 37 `setting_id` values are
  unique, and all 37 `value` fields are unique (except the six `0xffffffff`
  PM records).
* Storage words are shared: property `0xf901` holds indices 0-26 for the Art
  per-type ONOFFs, `0xed61` holds indices 0-25 for the master/standard
  ONOFFs, and `0x44c1` holds indices 0-12 for the effect types.

### What a cloned filter would alias

| Reused resource | What the clone aliases |
|---|---|
| A stock ONOFF setting ID (e.g. `0x414`) | Same settings-DB value, same block-2 name row, same map record, same property slot (`0xf901/0`), same validator. Toggling either filter changes both; no independent toggle. |
| The family effect-type ID (e.g. `0x291`) | The Add Effect selection is shared with every variant of the family (Vintage I/II/III all read `0x291`). |
| The `pair` value | The colortone checkbox actuator treats both as the same id (semantics unproven; assume aliasing). |
| The `value`/Picture Mode value (e.g. `0x000a0669`) | Same job key `0x01VV00MM`, hence the stock chain, parameter tables and dispatch handler - the clone is not visually distinct. |
| A master ONOFF (e.g. `0x15e`) | All variants of that filter family share the master enable. |

## Image-code reachability

"Reaches image code" means the value is provably consumed by the image
processing path, not only by the menu/SCP.

| ID | Kind | Reaches image code? | Evidence |
|---|---|---|---|
| `0x3e` | First-SCP-table row id (Film Grain item at `0x611ef048`) | **NO** | The row is fully defined (icon lists `0x611eb29c`/`0x611eb2cc`, labels `0x611eb2fc`, title `0xad4`) but no setting binds to it and the hidden SCP "Film Grain Effect" cell has no image code behind it ([GRAIN_PICTURE_PROFILES.md](GRAIN_PICTURE_PROFILES.md), [ART_FILTERS.md](ART_FILTERS.md), camera test 1.731). Note `0x3e` as a *setting* is `MODE_AF_ILLUMINATOR`, not Film Grain. |
| `0x8bf1` | Property of `0x3c MODE_COLOR_RGB` | **NO** via `0x6005fa9c` | Camera test 1.725: the property read `0x6005fa9c(0x8bf1)` did not see the switch from image code ([FRAME_EFFECT_PICTURE_MODES.md](FRAME_EFFECT_PICTURE_MODES.md)). The setting `0x3c` itself did reach image code in 1.726 through the settings getter `0x602ca6a5(0x3c)`, so this is a negative for that property-read path, not for the setting. |
| `0x362` | `MODE_ART_EFFECT`, property `0xf5d1/0` | **YES** | The still snapshot builders read `0xf5d1` into `job+26825` ([ART_FILTERS.md](ART_FILTERS.md); `tools/patch_frame_switch.py` sites `0x602c31fa`, `0x6147cf82`). |
| 31 Art ONOFF settings | Map records 6-36 | **UNKNOWN** | The setting read path `0x602c4d16` → `0x6040af6d` → `0x602c4ea1` → `0x6037f8eb` copies the resolved value into descriptor/request `+148`/`+52`, but it is not proven that the Art chain builder `0x60384438` consults it. |
| 12 effect-type SIDs | `MODE_ART_EFFECT_TYPE_*`, property `0x44c1` | **UNKNOWN** | No documented reader of `0x44c1` in image code. |
| 6 standard PM ONOFF settings | Map records 0-5 | **UNKNOWN** | Same read path as above; no proven consumer. |

Nothing in the 37-record map is proven reachable. The only proven image-code
Art setting in the inventory is `0x362 MODE_ART_EFFECT` (`0xf5d1`), which is
outside the map.

## Requirements to give a new filter its own toggle (A5.2)

1. **New SID.** Choose an unused row in the block-2 name table
   (`0x20403f0`, stride 52) and write an ASCII name such as
   `MODE_COLORTONE_NEWFILTER_TYPE1_ONOFF`. The ID is the row number.
2. **Name-table row.** The same allocation is the row the menus and the
   resolver display. There is no separate text table for setting names.
3. **SCP/map record.** Add a 16-byte record to `0x611c22b8`:
   `{setting_id, gui, pair_lo, pair_hi, effect_index, value}`. This requires:
   * relocating the map (its end `0x611c2508` is followed by debug strings),
     e.g. into the free blob-B tail at `0x612dcd17`;
   * changing the hardcoded loop bound `37` at `0x60deb8b5`;
   * adding a property-map entry at `0x604e4d90` (`{property, index}` with a
     free index - `0xf901` uses 0-26, `0xed61` 0-25, `0x44c1` 0-12);
   * adding a validator record (20-byte stride at `0x604da438`) if the toggle
     is enumerated by the menu;
   * teaching the colortone code at `0x60deb5e5`/`0x60dec2cc`/`0x60dec5b4`
     about the new ID: the range check `0x415..0x596` and the 16-bucket switch
     tables `0x611c26c8`/`0x611c2748` are hardcoded. Note `0x414` and `0x5a0`
     are already outside that range even though `0x414` has a switch case.
4. **Menu resource entry.** Add the row to the Art settings (colortone
   checkbox) resource that displays the toggle, plus its English label. Only
   74 bytes (37 UTF-16 units) are free in the English section padding
   (`0x36a00-0x36a4a`), so longer labels need relocation. If the toggle must
   appear in the SCP, the SCP cell row and its icon/text lists are separate
   resources ([MONO_CREATOR.md](MONO_CREATOR.md)).
5. **If it is a new filter, not just a toggle:** also allocate the full
   picture-mode identity (validator alt, PM rows in the three Live Control and
   main lists, SCP icon/text rows, name-list entry, selection map, chain and
   parameter tables) as listed in the patch strategy of
   [ART_FILTER_MENU.md](ART_FILTER_MENU.md). Variant III is a special case.

## Name-list setting rows (Art Effect menu)

The six name lists share 20 setting rows (five lists have 52 contiguous
12-byte records; `0x60fb84a4` has a 32-record name part plus 10- and 5-entry
sublists at `0x60fb8630`/`0x60fb86b0` with the same SIDs). These are the Art
Effect menu options, not setting IDs:

| Value | SID | English |
|---:|---:|---|
| 0 | `0xafb` | Art Effect Off |
| 1 | `0x2fc` | Soft Focus Effect |
| 2 | `0x2fd` | Pin Hole Effect |
| 4 | `0x2fe` | White Edge Effect |
| 3 | `0x2ff` | Frame Effect |
| 5 | `0x300` | Star Light Effect |
| 6 | `0x4fc` | Blur Effect: Top and Bottom |
| 7 | `0x4fb` | Blur Effect: Left and Right |
| 8 | `0x48e` | Shade Effect: Top and Bottom |
| 9 | `0x48d` | Shade Effect: Left and Right |
| 0 | `0xafc` | Color Filter: None |
| 1 | `0xafd` | Color Filter: Yellow |
| 2 | `0xafe` | Color Filter: Orange |
| 3 | `0xaff` | Color Filter: Red |
| 4 | `0xb00` | Color Filter: Green |
| 0 | `0xb01` | Normal Monochrome |
| 1 | `0xb02` | Sepia Monochrome |
| 2 | `0xb03` | Blue Monochrome |
| 3 | `0xb04` | Purple Monochrome |
| 4 | `0xb05` | Green Monochrome |

## Related settings outside the 37-record map

Compact list of the rows that matter for toggles and aliasing (the full
`MODE_COLORTONE*`/`MODE_ART_EFFECT*` name-table set has more rows, including
hybrid effect IDs at properties `0x44d1`, `0xf5e1` and `0xf5f1`).

| ID | Name row | Property |
|---:|---|---|
| `0x15e` | `MODE_COLORTONE_POPART_ONOFF` | `0xed61/7` |
| `0x160` | `MODE_COLORTONE_DAYDREAM_ONOFF` | `0xed61/9` |
| `0x162` | `MODE_COLORTONE_ROUGH_MONOCHRO_ONOFF` | `0xed61/11` |
| `0x163` | `MODE_COLORTONE_TOY_PHOTO_ONOFF` | `0xed61/12` |
| `0x164` | `MODE_COLORTONE_MINIATURE_ONOFF` | `0xed61/13` |
| `0x165` | `MODE_COLORTONE_CROSS_PROCESS_ONOFF` | `0xed61/14` |
| `0x167` | `MODE_COLORTONE_DRAMATIC_TONE_ONOFF` | `0xed61/16` |
| `0x1b8` | `MODE_COLORTONE_LIGNE_CLAIR_ONOFF` | `0xed61/17` |
| `0x1d1` | `MODE_COLORTONE_PASTEL_ONOFF` | `0xed61/18` |
| `0x2a2` | `MODE_COLORTONE_VINTAGE_ONOFF` | `0xed61/21` |
| `0x2a3` | `MODE_COLORTONE_PARTCOLOR_ONOFF` | `0xed61/22` |
| `0x361` | `MODE_COLORTONE_UNDERWATER_ONOFF` | `0xed61/23` |
| `0x594` | `MODE_COLORTONE_BLEACH_BYPASS_ONOFF` | `0xed61/24` |
| `0x169` | `MODE_ART_EFFECT_TYPE` | `0x44c1/0` |
| `0x170` | `MODE_ART_EFFECT_TYPE_LIGNE_CLAIR` | `0x44c1/7` |
| `0x58f` | `MODE_ART_EFFECT_TYPE_BLEACH_BYPASS` | `0x44c1/12` |
| `0x362` | `MODE_ART_EFFECT` | `0xf5d1/0` |
| `0x590` | `MODE_ART_EFFECT_HYBRID_BLEACH_BYPASS` | `0x44d1/23` |
| `0x591` | `MODE_ART_EFFECT_HYBRID_BLEACH_BYPASS_TYPE2` | `0xf5e1/23` |
| `0x3c` | `MODE_COLOR_RGB` | `0x8bf1/0` |
| `0x3e` | `MODE_AF_ILLUMINATOR` | `0x8c41/0` |

## Open unknowns

* What exactly `pair_lo`/`pair_hi` identify. They behave as two ids compared
  against one actuator value in the colortone checkbox path; they are not
  language SIDs with a filter-related meaning and not SCP icon indices.
* Why `0x414` and `0x5a0` fall outside the `0x415..0x596` range check in
  `0x60dec2cc`/`0x60dec5b4`, while `0x414` still has a switch case.
* Which effect-type ID (if any) the Soft Focus, Light Tone, Gentle Sepia and
  Instant Film records use; their map `index` is `0xffffffff`. Possibly the
  generic `0x169`.
* Whether the ONOFF settings (`0xf901`, `0xed61`) or the effect-type settings
  (`0x44c1`) are read anywhere in image code. Only the `+148`→`+52` descriptor
  copy is proven.
* Whether a new setting can reuse a free index in `0xf901`/`0xed61`/`0x44c1`
  or needs a new property word.
* Where a user-facing label for these settings comes from; the block-1 English
  string at the same SID is unrelated.
* Whether the SCP ever displays these ONOFF settings (the map is not read when
  the SCP opens - see [GRAIN_PICTURE_PROFILES.md](GRAIN_PICTURE_PROFILES.md)).
* What `value` is consumed by: it matches name-list/PM values, but the code
  path from the map value into the job key is not proven.

## Proven vs inferred

Proven:

* 37 records at `0x611c22b8`, their field split and all values in the tables
  above (static read of blob B).
* `gui` equals the validator alt value for every record.
* The `index` field is a block-2 name-table row (`MODE_ART_EFFECT_TYPE_*`).
* Setting names come from the block-2 table, not the English section.
* 12 effect-type IDs are shared by 27 Art records.
* The property and validator storage of every mapped setting.
* `0x3e` (SCP Film Grain row) and `0x8bf1` do not reach image code by the
  documented paths; `0x362`/`0xf5d1` does.

Inferred:

* The role of `pair`.
* That the ONOFF values have no image-code consumer (absence of proof, not
  proof of absence).
* That a new SID needs a new switch case in the colortone code (based on the
  hardcoded range and 16-bucket tables).
