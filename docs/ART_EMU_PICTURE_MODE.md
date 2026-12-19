# Entering a chosen ART Filter picture mode in an E139 OM-Emu session

Status: **works (2026-12-17, stock E139 v1.6, no patch).** One or two `call:` steps into the
firmware's own settings setter put the session in ART mode and set the Picture Mode to a
chosen Art Filter; `setting:0x6f` confirms the GUI value, and the ART select screen
(`ID_ST_ART_SELECT_MODE_CHANGE`) with its option rows is reachable. Nothing is flashed;
the writes go to the emulated camera's in-memory settings store only.

The lab is `~/om-emu`; the E139 firmware is `fw/OLY_E_139_1600_0000_0000.BIN`.

## Working commands

```sh
cd ~/om-emu
```

ART mode (shooting-mode group 3398 = its ART record), open the ART select screen, pick the
7th entry (Grainy Film I) and apply it:

```sh
node emu/bin/session.mjs --model E139 \
  'wait:1500 call:0x507ff8e5:d0=0xd46,d1=0x604c09f4,limit=20000000 ok right right right right right right ok setting:0x6f'
# last step: setting 111 value 12 (0x0c)  = Grainy Film
```

Set a filter family directly, without the ART screen (Key Line I):

```sh
node emu/bin/session.mjs --model E139 \
  'wait:1500 call:0x507ff8e5:d0=0x6f,d1=0x604bc9f4 setting:0x6f ok'
# setting 111 value 18 (0x12) = Key Line; ok then opens the ordinary SCP
```

Add `--out DIR` to keep the session logs. Every token is the same input the player's
`POST /api/input` takes (`emu/README.md`, "Scripted sessions").

## 1. The addresses

E139 is a ported body: `src/fw/ports.mjs` (the E139 entry) maps the E143 reference addresses
this lab needs to E139's own build, and `src/fw/model.mjs` `A()` applies that map. The one
that matters here:

| What | E143 reference | E139 (notation) |
|---|---:|---:|
| `API_SET`, the settings setter behind `SET:` / `SETGROUP:` | `0x50ac4afe` | `0x507ff8e5` |
| `GETTER`, the settings getter behind `setting:` | `0x503c49ab` | `0x502a9685` |

Code addresses are in the disassembly notation `0x50000000 + body offset`; the main block
runs at `0x60021020 + offset` (`image_base` in `src/fw/models.mjs`). So notation
`0x507ff8e5` is run-time `0x60820905` - the conversion `call:` itself prints when it reports
(`call 0x507ff8e5 (run-time 0x60820905)`). Since `0x507ff8e5` lies in the notation range,
`call:` takes it without a `space=` argument.

`NavSession.set_group` (`emu/src/lab/nav.mjs`) is the lab method that already does exactly
this kind of call: `API_SET(id, d1)` with `d1` pointing at one u32 per group member. The
session has no `SETGROUP` token, but `call:` can make the same call.

## 2. Picture Mode, setting 0x6f

The validator record for Picture Mode in the E139 image (`work/main_runtime.bin`,
`docs/ART_FILTER_MENU.md`) at `0x604da7bc`:

```text
6f 00 80 00 f4 c4 4b 60 34 e8 4a 60 80 06 40 00 00 06 00 00
sid=0x6f key=0x80 list=0x604bc4f4 values=0x604ae834 size=0x680 elem=0x40 type=6
```

It is a type-6 group. The component table at `0x60469774` gives its members
`0x6f -> {0x6f, 0x6af, 0xc80}` (`docs/ART_GRADATION_STORAGE.md`). The getter reads the
members' raw values into a 64-byte buffer, finds the first equal 64-byte record in the list,
and returns that record's entry in the value table. `setting:0x6f` therefore returns the
GUI value, not the raw member word.

The 26 records at `0x604bc4f4` (read from `work/main_runtime.bin`, GUI value from
`0x604ae834`) are:

| index | raw | GUI | Picture Mode |
|---:|---:|---:|---|
| 0 | 7 | 7 | i-Finish |
| 1 | 1 | 0 | Vivid |
| 2 | 2 | 1 | Natural (start value: `setting:0x6f` = 1) |
| 3 | 3 | 2 | Muted |
| 4 | 4 | 5 | Portrait |
| 5 | 5 (`+4`=1) | 3 | Monotone |
| 6 | 6 | 6 | Custom |
| 7 | 8 | 20 | e-Portrait |
| 8 | 10 | 28 | Underwater |
| 9 | 9 | 21 | Color Creator |
| 10..25 | `0x64`..`0x6d`, `0x77`..`0x7c` | 8..17, 18, 19, 26, 27, 60, 63 | Art Filter families in menu order |

So the Art family GUI values are: Pop Art 8, Soft Focus 9, Pale&Light 10, Light Tone 11,
Grainy Film 12, Pin Hole 13, Diorama 14, Cross Process 15, Gentle Sepia 16, Dramatic Tone 17,
Key Line 18, Watercolor 19, Vintage 26, Partial Color 27, Bleach Bypass 60, Instant Film 63.
A family's I/II/III variant is **not** in this record - all variants share the same GUI byte
(section 5).

## 3. ART mode: shooting-mode group 3398

`ok` on the shooting screen only opens the ART select screen when the camera is in ART mode.
That mode is group 3398 (`MODE_MY`, `MODE_CAMERA`, `MODE_SCENE_NAVIGATION`, `MODE_GUIDE_EXPOSE_ONOFF`).
Its descriptor in the E139 image is at `0x604daa14`:

```text
46 0d 80 00 f4 02 4c 60 14 ec 4a 60 80 12 40 00 00 06 00 00
sid=0xd46 key=0x80 list=0x604c02f4 values=0x604aec14 size=0x1280 elem=0x40 type=6
```

Record 28 of the list (at `0x604c09f4`) is the ART-selection record:

```text
record 28 = {0, 0x49, 1, 0}     MODE_CAMERA 0x49, MODE_SCENE_NAVIGATION 1, guide 0
```

A blank session reads `setting:3398` = 0, `setting:109` = 0, `setting:277` = 1.
Calling `API_SET(3398, &record28)` writes the members, and the getter then reads
`setting:3398` = 32 (the value-table entry of record 28), `setting:109` = 1.

The 3398 setter runs ~1.22M instructions, so the call's default 1M budget is too small;
`limit=20000000` is enough. With `109` = 1 and `277` = 1, `ok` routes to ART
(`ID_ST_ART_SELECT_MODE_CHANGE`) instead of the SCP. `277` was already 1 on the blank store,
so no write to it was needed.

## 4. The ART select screen

After the 3398 call, `ok` opens `SS_MENU_LV/ID_ST_ART_SELECT_MODE_CHANGE`. The single drawn
text line is the focused item:

- `right` walks the 32-entry Art name list in menu order;
- `down` moves the focus to the option rows (first `Art Effect Off`), `right` cycles them
  (`Soft Focus Effect`, `Pin Hole Effect`, `White Edge Effect`, ...);
- `ok` applies the filter and returns to the shooting screen; `ok` again reopens the screen
  at the same entry.

The 32 observed `right` labels, starting from the first screen (index 0 = no press), match
the 32-entry name table of `docs/ART_FILTER_MENU.md` exactly:

```text
0 Pop Art I            8 Pin Hole I          16 Dramatic Tone I     24 Vintage III
1 Pop Art II           9 Pin Hole II         17 Dramatic Tone II    25 Partial Color I
2 Soft Focus          10 Pin Hole III        18 Key Line I          26 Partial Color II
3 Pale&Light Color I  11 Diorama I           19 Key Line II         27 Partial Color III
4 Pale&Light Color II 12 Diorama II          20 Watercolor I        28 Bleach Bypass I
5 Light Tone          13 Cross Process I     21 Watercolor II       29 Bleach Bypass II
6 Grainy Film I       14 Cross Process II    22 Vintage I           30 Instant Film
7 Grainy Film II      15 Gentle Sepia        23 Vintage II          31 ART BKT
                                                                    32 wraps to 0
```

`right` x k followed by `ok` sets `setting:0x6f` to the family GUI byte; verified examples:
k=6 (Grainy Film I) -> 12, k=7 (Grainy Film II) -> 12, k=10 (Pin Hole III) -> 13,
k=19 (Key Line II) -> 18.

## 5. Direct record sets vs variants

Passing the address of a 64-byte record from `0x604bc4f4` as `d1` sets the family directly:

| Filter family | record index | `d1` | `setting:0x6f` |
|---|---:|---:|---:|
| Pop Art | 10 | `0x604bc774` | 8 |
| Grainy Film | 14 | `0x604bc874` | 12 |
| Pin Hole | 15 | `0x604bc8b4` | 13 |
| Key Line | 20 | `0x604bc9f4` | 18 |
| Instant Film | 25 | `0x604bcb34` | 63 |

(`0x604bc4f4 + 64 * index`.) The setter reads the record; the firmware image is not written.

The direct set changes `setting:0x6f` but not the ART screen's own cursor: after a direct
set, `ok` (in ART mode) still opens at Pop Art I. So use the ART screen to choose a filter,
or the direct set when only the picture mode matters - not both, since `ok` in the screen
applies its entry over the direct set.

Variants (I/II/III) are distinguishable in the ART screen and the screen remembers the
choice within the session, but none of the settings checked held the variant: after
selecting Grainy Film I and then Grainy Film II, `setting:0x6f` was 12 both times, and
`0x6af` (`FILTER`), `0xc80`, the per-filter `MODE_COLORTONE_*_ONOFF` settings (`0x414`-`0x42c`,
`0x595`, `0x596`, `0x5a0`, `0x15f`, `0x161`, `0x166`) and `0x362` read the same. The variant
byte of the job key (`docs/ART_FILTER_MENU.md`, "Variant byte") was not found in a setting
by this probe.

## 6. SCP display with an Art value

Without ART mode, `ok` opens the ordinary SCP (`ID_ST_MENU_DTL_SCP`) and the Picture Mode
cell text follows `0x6f`. Observed: GUI 12 -> `ART5@A050@`, GUI 18 -> `ART11@A050@`,
GUI 63 -> `ART16` (`@A050@` is an inline icon token, `docs/ART_UI_CAPTURE.md`). The `n` in
`ARTn` is not the GUI byte; the cell is not decoded further here.

## 7. The SCP dial route (pack session, cross-check)

The route a sibling probe used is reproduced from
[ART_LAB_BLOB_PATCHES.md](ART_LAB_BLOB_PATCHES.md): boot the `art_gradation` pack (the mod's
`generator` field dropped), walk the SCP and turn the sub dial nine steps:

```sh
python3 - <<'PY'
import json
d = json.load(open('/Users/daniel/E-M1-Miii/builder/mods.json'))
m = next(x for x in d['mods'] if x['id'] == 'art_gradation'); m.pop('generator', None)
json.dump({'format': 1, 'firmware': d['firmware'], 'mods': [m]}, open('/tmp/art_pack.json', 'w'))
PY
node emu/bin/session.mjs --model E139 --patch /tmp/art_pack.json#art_gradation \
  'wait:1500 break:0x60e0751d ok right resume right resume right resume break:off \
   sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 \
   wait:300 setting:0x6f'
# setting 111 value 8 (0x08) = Pop Art
```

`patch_audit.hooks` is `[]` and the summary reports 81 patches / 14303 bytes. This reaches an
Art value through the real SCP (the dial cycles the 0x6f record list; nine steps from the
start's Natural reach Pop Art - interpretation), but it needs a patched build and leaves the
filter at the dial's position. The stock route of sections 2-4 needs no patch and can select
any of the 32 entries.

## 8. Evidence

All commands above were run on 2026-12-17 against the stock E139 block in
`~/om-emu/fw` (section 7 with the pack built from `builder/mods.json` in this repo). Key
session records:

- blank start: `setting:0x6f` = 1, `setting:0x6af` = 0, `setting:0xc80` = 0,
  `setting:3398` = 0, `setting:109` = 0, `setting:277` = 1;
- 3398 call: `steps` 1222088, `end` return; then `setting:3398` = 32, `setting:109` = 1;
- `ok`: `gui` = `SS_MENU_LV/ID_ST_ART_SELECT_MODE_CHANGE`;
- after choosing Grainy Film I: `setting:0x6f` = 12 (`0x0000000c`);
- direct Key Line I set: `setting:0x6f` = 18 (`0x00000012`), then `ok` ->
  `SS_MENU_LV/ID_ST_MENU_DTL_SCP`;
- pack session: `patch: 81 patches (14303 bytes changed)`, `patch_audit.hooks: []`,
  `setting:0x6f` = 8, `read:0x603df14e:5` = `dcb2d5cfff`, `read:0x600d9600:16` =
  `e100e300e500e700ea00ec00ee00f000`.

## 9. Limits

- The record addresses are E139 v1.6 image addresses; another build needs its own tables.
- `call:` runs the real setter, including its heap use and message sends; the session must be
  past its start (`wait:1500`) and the call needs its limit (section 3).
- What this establishes: the settings store takes the ART picture-mode values and the ART
  screen runs in the lab. It does not establish the image-processing result, the variant
  storage (section 5) or that a real camera behaves identically.
- Reading the drawn text after a `call:` needs a driver over `openSession` that takes one
  token per argument (the `call:` token contains commas):
  `docs/ART_UI_CAPTURE.md` section 2 has the pattern; `tools/art_ui_text.mjs` splits its
  argument on commas, so it is only usable for the comma-free tokens.
