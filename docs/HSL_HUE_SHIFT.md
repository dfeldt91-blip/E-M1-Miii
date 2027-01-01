# HSL Hue Shifting for the five Color Profiles

Status: **implemented in `tools/patch_color_profile_native.py` (0x2532)**.
Verified in OM-Emu E139: editor page, per-mode storage, clamping, builder output
(record `+18`), stock saturation/luminance preservation, and a full S1/S2
capture that writes a JPEG with zero errors. Not camera-tested. Firmware:
official E-M1 Mark III 1.6 `OLY_E_139_1600_0000_0000.BIN` (sha256
`4f9ea315…a09aac`), runtime base `0x60021020`, blob B `0x60c6c000`.

Related: [PENF_EDITOR_PORT.md](PENF_EDITOR_PORT.md),
[HSL_SCREEN_DESIGN.md](HSL_SCREEN_DESIGN.md),
[HSL_EDITOR_PLAN.md](HSL_EDITOR_PLAN.md),
[COLOR_MONO_CREATOR_TRACE.md](COLOR_MONO_CREATOR_TRACE.md),
[FINDINGS.md](FINDINGS.md).

## 1. Requirement

Add the final HSL component, **Hue Shifting**, for all five Color Profile
modes (repurposed I-Enhanced / Color Profile, Vivid, Natural, Muted,
Portrait), as an additional screen after Saturation and Luminance.

## 2. Why the colour engine already supports hue

The stock Color Profile builder `0x603ded29` (called from `0x603def9a` with
the request at `a3`) writes **12 colour records of 24 bytes** at
`(context+12)+0x2b0` (output +688).  Fields:

- `+18` s16 = hue shift (stock writes 0; camera-proven by
  `tools/patch_looks.py` camera builds 1.682–1.684 to shift hue)
- `+20` s16 = saturation change (stock computes it from request `+0x718`)
- `+22` s16 = lightness shift (stock writes 0)

Record `r` corresponds to colour sector `2*(r%6) + r//6`; sector order is
Yellow, Orange, Orange-Red, Red, Magenta, Violet, Blue, Blue-Cyan, Cyan,
Green-Cyan, Green, Yellow-Green.

Hue units are **1000 per editor step** (range -7000..+7000 for steps -7..+7),
matching the PEN-F/Caduceus hue tables (`tools/patch_looks.py` `HUE_LUT`).
0x252b already hooks this builder in `CODE_LUM` (`0x600d7d00`) to apply
luminance at `+22`; 0x2532 adds a second pass that writes hue at `+18`.

## 3. Storage

`0xf6fa` (36 s16 = 72 bytes) is already full: bytes 0..59 hold five 12-byte
S/L records, bytes 60..63 the magic `0x4632 0x4350`, and bytes 64..71 were
unused.  Twelve hue nibbles per mode × five modes need 30 bytes, so 0x2532
uses:

- **0xf6fa bytes 64..68**: one marker byte per mode (`0xA5` = this mode's hue
  values are valid). Stock bytes at 64..71 are ignored until the marker is
  written on the first hue edit.
- **Five hidden 6-byte preset properties**, one per mode, holding 12 nibbles
  in sector order (low nibble = even sector, high nibble = odd sector; nibble =
  `hue + 7`, 0..14):

| Picture Mode (`0x6f`) | Mode index | Storage property(s) | Runtime data |
|---|---:|---|---|
| 7 (Color Profile / I-Enhanced) | 0 | `0xf74a` (Mono sharp sets, 6 B) | `0x624465d8` |
| 0 (Vivid) | 1 | `0xf75a` (Mono contrast sets, 6 B) | `0x624465de` |
| 1 (Natural) | 2 | `0xf7e9` + `0xf7f9` (6 B contiguous) | `0x624465f6` |
| 2 (Muted) | 3 | `0xf809` + `0xf821` (6 B contiguous) | `0x624465fc` |
| 5 (Portrait) | 4 | `0xf6a1` (dial mirror, 6 B) | `0x6244655a` |

The hidden properties are only read by the Mono Profile snapshot path (type
12), which these five modes do not use (their snapshot type is mapped to
pipeline 11 by 0x252b). `PROF_HUEPTR` at `0x600d8020` maps the current
Picture Mode from `0x6f` to the property, validates the runtime descriptor at
`0x604e4d90` / property table `0xa26a3dc8`, validates the `0xf6fa` magic, and
returns `a0` = 6-byte hue storage, `a1` = marker byte address, `d1` = marker
valid (1/0).

## 4. Editor changes

- Custom button cycle is now:
  `Off -> SATURATION -> LUMINANCE -> HUE -> Off`
- `AXIS` at `0x612d48a4`: 0 saturation, 1 luminance, 2 hue.
- **HUE page**: heading `HUE` (new `H` glyph in the 5x7 heading font at
  `0x612d8400`, 104 B table). 12 bars, values **-7..+7**, default 0.
  - UP/DOWN edit the selected channel, clamped to -7..+7.
  - LEFT/RIGHT and dials select the channel with 12 <-> 1 wrapping.
  - Bar fill maps the 15 hue positions to 14 px each (~196 px height; S/L keep
    10 x 20 = 200 px).
- `CODE_HUELOAD` (`0x612d8e00`, 128 B) sets `AXIS = 2` and loads the current
  mode's 12 hue values into `VALS` (zeros if no marker).
- `CODE_POST` (`0x612d6000`, 745 B) clamps -7..+7 on the hue page and packs the
  edited nibble into the mode's storage. On the first hue edit, if the marker
  is absent, it initializes the 6 bytes to `0x77` (all hue 0) and writes marker
  `0xA5`.
- `CODE_LUM` (`0x600d7d00`, 441 B) reads the marker and hue bytes, looks up
  `HUE_LUT` at `0x600d7f40` (15 x s16, -7000..+7000) and writes record `+18`
  for all 12 sectors. The existing luminance pass still writes `+22`; stock
  `+20` saturation is unchanged.
- `BUTTON_STUB` moved from `0x600d6180` to `0x600d8d00` (156 B) so the longer
  3-page stub no longer overlaps panorama's `0x600d6200` edit in combined
  builds.

Storage stays per mode: `Vivid` (PM 0), `Natural` (PM 1), `Muted` (PM 2),
`Portrait` (PM 5) and `Color Profile` (PM 7) each have their own marker and
6-byte hue block.

## 5. Build

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_2532_fix.BIN --version 0x2532
```

Final file: `out/E1399999_cp_2532_fix.BIN` (copy `out/E1399999.BIN`), version
`0x2532`, sha256
`7f451bd5b2fdd600925f2f3fa2695177fe824a489ca7c1ec2ac80ce5dee97645`.
`builder/mods.json` matches this build: 90 edits, 6394 changed bytes, blocks 0
and 1, stock digest
`3b374ca4d07a78c982d5fec2284028b39e5e39e002f334975fc88f68a632e594`.
`modcore.build` from the pack reproduces the same container byte for byte.
Two independent builds are byte-identical.

## 6. OM-Emu E139 verification

All runs: `--model E139 --nvram off --cpu-faults strict --osd-errors fail`,
runtime overlay from `tools/make_lab_patch.py`; zero OSD errors and zero CPU
faults.

### 6.1 Button cycle and UI

Button stub called with `call:0x600d8d00:frame=0xf0/0x44`:

```text
FLAG=1 AXIS=0  (SATURATION)
FLAG=1 AXIS=1  (LUMINANCE)
FLAG=1 AXIS=2  (HUE)
FLAG=0 AXIS=2  (closed)
```

Screenshot of the HUE page: white heading at x=326..393, y=24..51 (the
`HUE` table is x=326..394, y=24..52); 12 bars at x=30+56*i; no OSD errors.

### 6.2 Editing, clamping, marker and per-mode storage

- Default Natural: open button to HUE, `VALS` initially all 0.
  UP x3, RIGHT, DOWN x2 -> `VALS = [3, -2, 0, ...]`;
  marker `0x624465c8 = 0xa5`; `0xf7e9` data = `5a 77 77 77 77 77`
  (sector 0 code 10, sector 1 code 5, rest code 7 = 0).
- Re-open editor and return to HUE -> reloads `[3, -2, 0, ...]`.
- Clamp: UP x10 -> `7`; DOWN x16 -> `-7`.
- Mode mapping checks:
  - Vivid (`0x6f=0`): marker `0x624465c7 = 0xa5`, `0xf75a` data =
    `a9 77 77 77 77 77` for sector values `[2,3,...]`; Natural marker stays
    stock `0x04` (not modified).
  - Natural (`0x6f=1`): marker `0x624465c8 = 0xa5`, `0xf7e9` data =
    `a9 77 77 77 77 77`.
  - Portrait (`0x6f=5`): `0xf6a1` data = `75 77 77 77 77 77` for sector 0
    = -2.
- S/L coexistence (Natural): saturation `[2,3]`, luminance `[2]`, hue `[2]`
  gave record bytes `87 55 55 55 55 55 57 55 55 55 55 55`, marker `a5`,
  hue property `97 77 77 77 77 77`, `VALS = [0,2,0,...]`.

### 6.3 Dial control (passed)

The raw dial codes `0x02031902` (rear/main dial) and `0x02031903` (front/sub dial) carry no sign; the raw translator hook (`CODE_XLAT` at `0x612d6600`) now:
- for the **front dial** (`0x02031903`), reads the dial counter words at `0xa26d2fc0` (+8, `+` detents) and `0xa26d2fc2` (+10, `-` detents), clears both, and sets action `1` (previous channel) for + detents or `2` (next channel) for - detents;
- for the **rear dial** (`0x02031902`), does the same on `0xa26d2fb0` / `0xa26d2fb2` and sets action `3` (value +1) or `4` (value -1).

The slot layout comes from the E-M1 dial table (E139 `0xa26d2f98`, 16 bytes per slot: slot 1 = main/rear, slot 2 = sub/front; +8/+10 are the two detent counters; the same words OM-Emu checks). Keys and the existing `0x9031/0x9032` paths remain as fallback.

OM-Emu checks (initial state `SEL=0`, `VALS[0]=0`):

```text
sub_dial:+1   -> SEL=11 (previous channel, wraps)
sub_dial:-1  -> SEL=0
sub_dial:-1  -> SEL=1 (next channel)
main_dial:+1  -> VALS[SEL] += 1
main_dial:-1  -> VALS[SEL] -= 1
```

On the HUE page, `sub_dial:+1` selected channel 2 and `main_dial:+1` twice wrote `VALS[1]=2`, `0xf7e9 = 97 77 77 77 77 77`, marker `0x624465c8 = 0xa5`. Sequential `sub_dial:+1` presses advance `SEL` 0 -> 1 -> 2 -> 3 and `sub_dial:-1` goes back; multiple detents inside one token (`sub_dial:+2`) coalesce to one action because the raw events arrive before the next GUI post, which is acceptable for single-detent use.

### 6.4 Builder output (record +18)

`call:@` to `CODE_LUM` (`0x600d7d00`) with a synthetic context, stock
saturation input `+5` for all sectors, luminance 0, and hue sectors
`[+3, -2, +7, -7, 0, ...]`:

```text
hue(+18) [3000, 7000, 0, 0, 0, 0, -2000, -7000, 0, 0, 0, 0]
sat(+20) [225, 225, 224, 232, 281, 243, 225, 240, 199, 232, 374, 399]
lum(+22) [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
builder input 05050505050505050505050500000000
```

The same test on Portrait (`0x6f=5`, record offset 48, hue storage `0xf6a1`)
gave the identical `+18` and `+20` output.

### 6.5 Full capture

With hue values set through the button/key path, `s1 wait:500 s2 wait:2000`
completed, the card listed `DCIM/100OLYMP/P1010001.JPG` (62857 bytes), and the
session reported `"errors":[]` with no hang. OM-Emu's `S-JPEGENC` writes the
lab's S-SCENE stream without running the firmware's image development, so the
JPEG pixel content cannot show the hue shift in the emulator; that visual is a
camera test.

## 7. Camera-test checklist

1. Flash and open Color Profile with the custom button: cycle SATURATION ->
   LUMINANCE -> HUE -> Off, and check the `HUE` heading and 12 bars.
2. On each of the 5 Picture Modes, set a hue value on one sector, check live
   view and the saved photo, then power-cycle and confirm the value persists.
3. Verify sector order (Yellow at channel 1, then orange, orange-red, red,
   magenta, violet, blue, blue-cyan, cyan, green-cyan, green, yellow-green) and
   the sign/direction of the hue shift.
4. Confirm saturation and luminance edits on the other two pages and the stock
   picture modes are unaffected.
