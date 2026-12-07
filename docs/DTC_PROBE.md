# Digital Teleconverter (DTC): full probe

Static probe of the stills Digital Teleconverter on the E-M1 Mark III, done on
the official 1.6 firmware (`OLY_E_139_1600_0000_0000.BIN`, SHA-256
`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`).
Addresses are runtime addresses in the expanded image: main block at
`0x60021020`, blob A at `0x60803000` (header at main offset `0x7e1fe0`), blob B
at `0x60c6c000` (header at main offset `0xc4afe0`), end `0x612f1000`.

Confidence labels: **proven** = read from the bytes / confirmed by the code;
**inferred** = consistent evidence but not proven; **open** = not resolved.
Camera results that already exist in the project are quoted as such.

How to reproduce: the probe scripts are in `build/dtc_probe/` (git-ignored):
`dtc.py` (image helpers), `scan_settings.py` (setting reads/writes),
`validators.py`, `restrictions.py`, `recursive_run.py` + `query.py` (full
recursive disassembly and call-graph queries), `setting_names.py`, `strings.py`.
Block 0 was expanded with `tools/modcore.runtime_image`.

---

## 1. Short summary

* DTC is two ordinary settings: `0x22 MODE_DIGITAL_ZOOM_ONOFF` (off/on) and
  `0x21 MODE_DIGITAL_ZOOM` (zoom in percent: 100 = off, 200 = 2x).
* The ratio is not user-selectable in stock. When DTC is switched on the
  firmware writes `0x21 = 200`; when switched off it writes `0x21 = 100`.
* The crop is a centre crop of the sensor frame. The crop rectangle is computed
  in two near-identical builders (`0x60313257` and `0x60314e6f`) that reduce the
  ratio to an **integer factor** (`ratio / 100`, integer division), so stock
  only supports whole multiples. 2x is the only one ever written.
* Every consumer of `0x21`/`0x22` found in the image is either the settings
  handler, the two crop builders, the AF-area / live-view frame code, or debug
  printing. There is no hidden third crop implementation.
* DTC is forced off in a fixed list of special modes (multi-exposure, digital
  shift menu, fisheye correction, one unknown setting, and five special drive
  values `0xb9..0xbd` that include High Res). The High Res bypass is already
  implemented as `dtc_highres` and camera-tested (build 1.F).
* DTC is exposed as a button function (`DIGITAL_ZOOM` action `0x1e`, button
  code `0x22`), not as a Super Control Panel item in the tables checked.

## 2. Settings model

| id | name | storage | validator record | valid values |
|----|------|---------|------------------|--------------|
| `0x22` | `MODE_DIGITAL_ZOOM_ONOFF` | u16 | `0x604dd9f8` (record #688) | `[0, 1]` |
| `0x21` | `MODE_DIGITAL_ZOOM` | u16 | **none found** | any u16 |

**Proven:** setting names come from block 2's name table (52-byte entries,
index = setting id). `0x22`'s validator record at `0x604dd9f8` is
`{sid 0x022, attr 0x0080, list 0x604d9856, alt 0, bytes 2, elem 1, type 1}`
with the u8 list `[0, 1]`. The 1375-record validator table at `0x604da438`
contains **no** record for `0x21`; the generic setter (`0x602cb975`) therefore
has no ROM descriptor to clamp it, and `0x21` is stored as a plain u16.
**Inferred:** the only practical limit on `0x21` is whatever the stock UI and
handlers write. Like every `MODE_*` setting both values live in the settings
bank (flash slots at `0x4eb20000`, see `docs/FINDINGS.md`) and persist across
power cycles; only the handlers rewrite them on a DTC toggle.

### The ratio handler

`0x602d7822..0x602d7845` (**proven**, full function):

```
602d7822  ADD -4,SP
602d7825  MOV 34,d0            ; 0x22
602d7827  CALL 0x602eeec8      ; rawget
602d782e  CMP 0,d0
602d7830  BNE 0x602d7838
602d7832  MOV 33,d0            ; 0x21
602d7834  MOV 100,d1
602d7836  BRA 0x602d783d
602d7838  MOV 33,d0            ; 0x21
602d783a  MOV 0xc8,d1          ; 200
602d783d  CALL 0x602cb975      ; generic setter
602d7844  CLR d0
602d7845  RET
```

A second handler, `0x602da976..0x602da9a3`, does the same through the generic
dispatch helpers `0x602cd78b` (get) / `0x602cd7a4` (set) with the table
`0x60470578` / `0x60470590`, accessor pair `(1, 2)`:

```
602da976  ...
602da97c  MOV 34,a0 ; CALL 0x602cd78b       ; get 0x22
602da985  CMP 0,d0
602da987  BNE 0x602da993
602da989  MOV 1,d0 ; MOV 2,d1 ; MOV 33,a0 ; MOV 100,a1 ; BRA 0x602da99b
602da993  MOV 1,d0 ; MOV 2,d1 ; MOV 33,a0 ; MOV 0xc8,a1   ; 95 c8
602da99b  CALL 0x602cd7a4                    ; set 0x21
```

Note: the decoder prints `MOV -56,a1` for `95 c8` because it sign-extends the
8-bit immediate; in this `MOV imm8,An` use the byte is the unsigned value
`0xc8` = 200 (**inferred** from the surrounding logic).

Both handlers are registered in a callback table at `0x6046d9c0` (0x3c-byte
records): `0x602d7822` at `0x6046dab8` and `0x602da976` at `0x6046dad0`. The
table's id field does not name the setting each callback touches, so the exact
trigger condition (drive change, RC mode, ...) is **open**.

## 3. Restrictions that force DTC off

**Proven.** Restriction record `0x60492e24` for setting `0x22`:
`{sid 0x22, flags 0x0c80, rules 0x60488dd0, count 10}`. Each rule is 16 bytes
`{u32 cond, u16 n, u16 pad, u32 map, u16 n, u16 pad}`. Every rule uses the shared
map `0x60470fc0` = `{0->0, 1->0}` ("force off"):

| rule | rule entry | condition | map target |
|------|-----------|-----------|-----------|
| 0 | `0x60488dd0` | `0x70f MODE_MULTI_EXPOSURE == 1` | force off |
| 1 | `0x60488de0` | `0x3bac == 1` (unknown setting) | force off |
| 2 | `0x60488df0` | `0x18 MODE_EXPOSE == 0xb9` | force off |
| 3 | `0x60488e00` | `0x18 == 0xba` | force off |
| 4 | `0x60488e10` | `0x18 == 0xbb` | force off |
| 5 | `0x60488e20` | `0x18 == 0xbc` | force off |
| 6 | `0x60488e30` | `0x18 == 0xbd` | force off |
| 7 | `0x60488e40` | `0x2a9 MODE_DIGITAL_SHIFT_MENU == 1` | force off |
| 8 | `0x60488e50` | `0x597 MODE_FISH_EYE_CORRECTION == 1` | force off |
| 9 | `0x60488e60` | `0xbc0 == 2` (unknown setting) | force off |

`0xb9..0xbd` are entries of the `0x18` validator list at `0x604d8e63`
(135 u8 values); they are the five special drive values where DTC is disabled,
including the High Res variants (**inferred**; the labels are in compressed GUI
data). The existing `dtc_highres` patch repoints the map field of rules 2..6 at
`0x60488df8/08/18/28/38` from `0x60470fc0` to the identity map `0x60480ee4`
(`{0->0, 1->1}`), 15 bytes total, preserving block checksums
(`tools/patch_dtc_highres.py`, `builder/mods.json` id `dtc_highres`).

The restriction table itself is 238 records at `0x60492b7c..0x60493e14`.
The only other record conditioned on `0x22` is `0x3b76` (53 rules at
`0x60490ea0`, conditions on `0x22`, `0x10d` aspect and `0xd68`), which remaps
the 121 AF-area indices for each aspect ratio and for DTC on/off - i.e. the AF
grid is geometrically remapped when DTC is active.

## 4. Every reader of the two settings

**Proven** by a linear-sweep scan for `MOV imm,d0/d1` immediately before
`CALL 0x602eeec8` (get) / `CALL 0x602cb975` (set).

`0x22` readers (9):

| site | function | role |
|------|----------|------|
| `0x602d7827` | `0x602d7822` | ratio handler (sec. 2) |
| `0x6031331f` | `0x60313257` | crop builder F1 |
| `0x60314eff` | `0x60314e6f` | crop builder F2 |
| `0x6081ffef` | `0x6081ffdf` | getter: if `0x2711==1` or DTC on returns `EXTHU(0x602efc37())`, else 100 |
| `0x60838d47` | `0x60838cb6` | `OlyHfwOpeShoot::getShootingZoomFrame` |
| `0x60839bbd` | `0x60839b27` | `OlyHfwOpeShoot::getZoomFrame` |
| `0x60921f0f` | `0x60921d4e` | `CapTak_Take.cpp` frame scaling (sec. 4) |
| `0x60928a21` | `0x60928a1f` | small helper (unidentified) |
| `0x613e600c` | `0x613e5ffe` | getter in the API/settings tail |

`0x21` readers (17): the setter `0x602d783d`, F1 (`0x6031332a`), F2
(`0x60314f0a`), `0x6081ffd5`, `0x60838d54`, `0x60839bca`, `0x60921f05`,
debug-print functions `0x6092651f`, `0x609266a7`, `0x60927314`, `0x6092773f`,
`0x609281eb`, `0x609284bb`, `0x60928a2e`, and `0x6092dae5`, `0x6092ee6a`,
`0x6092f905` (all inside `CapThr_ThroughImage::*`). No reader exists outside
this DTC/AF/live-view/zoom-frame cluster.

## 5. The crop builders

Two near-identical functions, both in the main block:

* **F1 `0x60313257`** - called only from `0x609240e6`, inside the
  `CapTak_Take`/AF-OK path (`CapTak_Take.cpp`, reached from
  `CapTre_TakeReady::notifyAFOK` via the zero-lag sequence). Uses composite
  setting `0x20091`.
* **F2 `0x60314e6f`** - called from `0x60921d99` (inside the
  `CapTak_Take.cpp` frame code at `0x60921d4e`) and from `0x614566f9`
  (API/tail region). Uses composite settings `0x200c0` and `0x1c5`.

### Shared algorithm (proven)

Arguments: `d0`, `d1`, `a0` (enable flag), `a1` (pointer to the working rect /
size struct). Both copy the source width/height out of `a1`, then:

1. `rawget(0x22)`; `rawget(0x21)`.
2. `k = ratio / 100` by integer `DIVU` (F1 at `0x6031333c` `f2 74`, F2 at
   `0x60314f25` `f2 73`; divisor 100).
3. `w/2`, `h/2`, then `0x6030dc3f` returns the aspect index.
4. If `0x22 == 1` and `0x21 > 100`: build a centred crop rectangle of size
   `w/k x h/k`, intersect it with the per-aspect limits, write x0/y0/x1/y1,
   clamp negatives, set status bits 1/2/4/8 when a side is clipped, and
   produce a 320x240-scaled copy of the rectangle.
5. If the enable flag `a0` is 0 the whole DTC step is skipped.

**Proven consequence:** because `k = ratio/100` is integer division, ratio
`140` yields `k = 1` (no crop) and ratio `300` yields `k = 3`. Any ratio below
200 but above 100 behaves like 100 in F1/F2. This is the single biggest
obstacle to a 1.4x DTC.

The 121 clamp (`MOVHU (104,SP),d0; CMP 121,d0`) and the 8-byte record loop are
the 11x11 AF target grid (**inferred** from the count and the AF-panel strings
`GCSubPanel_AF_AreaTarget_* digital_zoom_onoff = %d,aspect_ratio = %d`).

### Aspect tables

* `0x6030dc3f` (aspect selector): reads `0x10d MODE_ASPECT_RATIO` and jumps
  through `0x604e8384` (10 code pointers) to return an index 1..9 for stock
  aspects (10 for the movie/17:9 case, which also checks `0x2c == 1` and calls
  `0x602f0ae2`).
* `0x604e80dc` (8-byte entries, per aspect index) = display limits in 320x240
  units:

| idx | left | right | top | bottom |
|-----|------|-------|-----|--------|
| 0 | 0 | 0 | 0 | 0 |
| 1 | 0 | 320 | 0 | 240 |
| 2 | 0 | 320 | 14 | 226 |
| 3 | 0 | 320 | 30 | 210 |
| 4 | 40 | 280 | 0 | 240 |
| 5 | 10 | 310 | 0 | 240 |
| 6 | 20 | 300 | 0 | 240 |
| 7 | 16 | 304 | 0 | 240 |
| 8 | 0 | 320 | 6 | 234 |
| 9 | 70 | 250 | 0 | 240 |

### The consumer that re-applies the raw ratio

`0x60921d4e` (`CapTak_Take.cpp`) calls F2, clamps the rectangle to 320x240,
then at `0x60921f03..0x60921f84` (**proven arithmetic, UDF semantics
inferred**):

* reads `0x21` and `0x22` again; if DTC on and ratio > 100, multiplies all four
  coordinates by the raw ratio with the undocumented `UDF01 d2,d0`;
* subtracts `0x30d400 / d1` and `0x249f00 / d1` (`d1` is a size);
* divides all four coordinates by 100 (`DIVU`).

So the raw ratio is applied a second time here, with a divide by 100 at the
end, rather than being truncated to `k`. `UDF00/UDF01` are undocumented AM-core
instructions; `UDF00` is used elsewhere as a multiply (`UDF00 0x140,d0` before
`DIV`). Whether this second stage makes a fractional ratio (140) behave
correctly despite the truncation in F1/F2 is **open** and would need a camera
test. The safest reading is that F1/F2 were written for integer factors.

### Where the crop lands

The take-clip path (`CapThr_ThroughImage::convertTakeClip` `0x60926517`,
`convertTakeClipFromFocusCoordinateValue` `0x60926633`, `getZoomFrame`
`0x609284a2`, `getEnlargeInfo` `0x6092753e`, `getWiFiTouchActiveFrameArea`
`0x60928157`, `selectDirectMove` `0x6092ec9f`, `selectViewFrameReset`
`0x6092f7cd`, plus `getShootingZoomFrame`/`getZoomFrame` in
`OlyHfwOpeShoot`) converts the DTC rectangle between display and take
coordinates. The rectangle is handed to the shooting API from
`0x60a14e37` (`CALLS a2` with command 81). The exact buffer/JPEG step that
applies the clip is **open**; statically the clip is the mechanism by which the
DTC field of view reaches the recorded image.

## 6. UI surface

**Proven:**

* Button function action table `0x60f22cfc`: 12-byte records
  `{u32 action, u32 type, u32 name_ptr}`. Action `0x1e` = `DIGITAL_ZOOM`,
  type 2, name string `"DIGITAL_ZOOM"` at `0x60f22712`.
* Type-2 actions are dispatched through the press jump table `0x60f37cdc`,
  indexed with `action - 1` by the dispatcher at `0x60cc4648`. Action `0x1e`
  therefore uses cell `0x60f37d50` = `0x60cc480c` -> `0x60cc8282`. That handler
  does the AF-pad work and then toggles the setting at
  `0x60cc82ce..0x60cc82e4`: `d0 = get(0x22)`, `d1 = (d0 != 1)`,
  `CALL 0x60cb1a73` (`set(0x22,d1)`), followed by the display update
  `0x60cc5d26`. The EVF touch-pad functions `0x60ccaee6`/`0x60cbaf4a` belong
  to the handler at cell index `0x1e`, i.e. action `0x1f` (Peaking), not to DTC.
* The button-function picker table at `0x60f2343c` has a row with code `0x22`
  and label index `0x1e` (row at `0x60f235b0`), matching action `0x1e`.
* The English label is `"Digital Tele-converter"` at block 1 offset
  `0x225722` (UTF-16LE), English-section string id `0x140`; it occurs exactly
  once in the language block.

**Not found:** a Super Control Panel entry (the 37-record SCP map at
`0x611c22b8` has no `0x22`) or a Multi Function item. The Wi-Fi property name
for the setting is `digitaltelecon` (`0x614dd891`).

**Movie Telecon** is a separate feature: settings `0x459
MODE_LONGPRESS_MOVIE_TELECON_OFF` and `0x45a MODE_LONGPRESS_MOVIE_TELECON_AREA`,
button action `0x1a MOVIE_TELECON`, and its own API
(`Shooting::ctrlMovieTelecon`, `getMovieTeleconFrame`,
`moveMovieTeleconFrame`, strings around `0x60b0dae9`). It is not driven by
`0x21`/`0x22`.

## 7. Interactions

* **High Res:** blocked by drive values `0xb9..0xbd`; the `dtc_highres` bypass
  is camera-tested (1.F): DTC is allowed, the shot completes and plays back.
  Output dimensions/EXIF are still unmeasured (see
  `docs/DTC_HIRES_METERING_PROBE.md`). Whether the 2x crop runs before or after
  the pixel-shift stack is **open**.
* **Aspect ratio:** directly enters the crop math via `0x6030dc3f` and the
  `0x604e80dc` limits; the AF-area remap record `0x3b76` also branches on it.
* **AF area:** DTC remaps the 121 AF indices (record `0x3b76`) and the AF
  target panel / touch frames (F1, F2, `CapThr_ThroughImage` functions).
* **Digital Shift, fisheye correction, multi exposure:** DTC is forced off
  (rules 0, 7, 8, 9).
* **Drive modes `0xb9..0xbd`:** DTC forced off (rules 2..6), bypassed by the
  existing patch.
* **RAW / EXIF:** no DTC-conditioned quality or RAW restriction exists, so RAW
  is presumably still full-frame while the JPEG is cropped (**inferred**). The
  shot metadata carries `DigitalZoomRatio[0]/[1]` (debug dump strings at
  `0x6163eb19`/`0x6163eb30`, dump code at `0x615fc26f`); its writer was not
  isolated. EXIF behaviour with a non-2x ratio is **open**.

## 8. Change guide (levers and exact bytes)

All addresses below are in the main block, so a mods.json edit is
`[0, "<runtime address>", "<new bytes>"]`; the offset in the descrambled main
block is `runtime - 0x60021020` (the .BIN body starts 0x20 later).

| lever | address | stock bytes | effect |
|-------|---------|-------------|--------|
| H1 ratio when on | `0x602d783a` | `2d c8 00` (`MOV 200,d1`) | 3x = `2d 2c 01`; same length |
| H1 ratio when off | `0x602d7834` | `85 64` (`MOV 100,d1`) | keep |
| H2 ratio when on | `0x602da999` | `95 c8` (`MOV 0xc8,a1`) | imm8 only: 0xc8 max; 300 does not fit |
| H2 ratio when off | `0x602da98f` | `95 64` | keep |
| F1 factor divide | `0x6031333c` | `f2 74` (`DIVU d1,d0`) | integer k = ratio/100 |
| F2 factor divide | `0x60314f25` | `f2 73` (`DIVU d0,d3`) | integer k = ratio/100 |
| F1 dims source | `0x60313333` | `5c 2c 85 64 08 f2 fa f0 68 f2 74 f1 e2 ...` | width/height -> k -> aspect |
| F2 dims source | `0x60314f13` | `5c 30 83 f0 68 f1 d0 28 02 42 4c f1 e0 80 64 04 f2 f6 f2 73 ...` | same |
| ratio re-apply | `0x60921f24/2a/2e/36` | `f6 18` (`UDF01 d2,d0`) x4 | raw ratio applied in the take-frame consumer |
| /100 after | `0x60921f6e/76/7c/82` | `f2 74` (`DIVU d1,d0`) with `d1=100` | normalises the take-frame rectangle |
| DTC restriction map | `0x60488df8/08/18/28/38` | `c0 0f 47` -> `e4 0e 48` | existing `dtc_highres` patch |
| DTC toggle call | `0x60cc82e4` | `dd 8f 97 fe ff a0 14` (`CALL 0x60cb1a73`, blob B) | redirect to a cycle stub; implemented as `tools/patch_dtc_cycle.py` |

Practical notes:

* **3x (or any whole factor):** the existing integer path accepts `0x21 = 300`
  (`k = 3`). The ratio handler must be stopped from resetting it to 200: patch
  H1's `2d c8 00` to `2d 2c 01`; H2's 200 cannot be represented as imm8 and
  needs a different treatment (skip the write, or redirect). Not tested on a
  camera; the rectangle clamps and the later `/100` stage must be checked at
  3x.
* **1.4x (or any fractional factor):** requires replacing `k = ratio/100` with
  a 100-based computation in both F1 and F2 (the width/height are divided by k
  in several later steps, not just at the `DIVU`), then auditing the
  `0x60921d4e` re-application and every consumer listed in section 4. This is
  a multi-site change, not a one-byte patch.
* **Default ratio:** both handlers write 100/200, so a custom ratio only
  survives while DTC stays on; toggling DTC off/on resets it.

## 9. Open questions

1. Output resolution / EXIF of High Res + 2x DTC (existing 1.F build).
2. Whether the pixel-shift stack happens before the DTC crop.
3. Which exact modes `0xb9..0xbd` are (GUI labels are in compressed data).
4. The semantics of `UDF00`/`UDF01` on this core; needed to prove the
   fractional-ratio behaviour in `0x60921d4e`.
5. The writer of the EXIF `DigitalZoomRatio` fields.
6. RAW behaviour with DTC on.
7. Whether a fractional ratio can be injected at the setting level and still
   produce a correct take clip end-to-end; needs a camera test.
