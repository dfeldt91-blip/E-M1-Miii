# Picture Mode Saturation: probing the -2..+2 limit and widening it to -5..+5 (E-M1 Mark III 1.6)

Status: the -5..+5 range works on the camera (owner test: the picture goes from
zero to full saturation in single steps). The scale display of the picker still
shows the old 5-slot layout: reported marker positions are exactly
`(value + 5) mod 5` slots (0, -5 and +5 all land on the leftmost slot), so the
bar widget appears to lay out five positions whatever the list length. The
widget's layout code has not been located yet.
Tool: `tools/patch_sat_range.py` (mod id `sat_range`).

## The setting and its path

The Saturation row of Picture Mode Settings (the screen the menu and the SCP share) edits one of
11 per-mode settings, all of which are the same value seen through different ids:

| ids | where |
|---|---|
| `0x129` i-Finish, `0x77` Vivid, `0x7a` Natural, `0x7d` Flat, `0xb7` Soft, `0xcf` Custom, `0x12d` Custom i-Finish | picture modes |
| `0xba`, `0xbe`, `0xc2`, `0xc6` | Custom Vivid/Natural/Flat/Soft |

`MODE_SATURATION_LEVEL 0x3b` has no validator record of its own; it is not the UI path.

The value is a signed 16-bit setting. The picture-mode filler (`0x6147de49..0x6147e21a`)
reads each mode's saturation and stores it at snapshot `+0x65E4` with `MOVHU`
(`0x6147e216`); the snapshot record (`0x602c496e`) becomes the image job, where the engine
reads the signed byte at job `+1798` (`0x603de2d4 MOVBU (1798,a0),d1; EXTB d1`).

## What limits the range: the validator record

The 11 settings share one validator record list at `0x604d8dae`:

```text
0x604d8dae  fe ff ff ff 00 00 01 00 02 00     s16 [-2, -1, 0, 1, 2]
```

Each record is 20 bytes `{u16 sid, u16 attr, u32 list, u32 list2, u16 bytes, u16 elem, u8 ?, u8 type, u16 ?}`,
`attr=0x80`, `bytes=10`, `elem=2`, `type=4`. The settings core count is literally `bytes/elem`
(`0x602dbf80`), and the up/down handlers (`0x602dbed0`, `0x602dbf0b`) cycle that count: the
record is the single enumeration gate. The list cannot be extended in place: `0x604d8db8`
and `0x604d8dc0` are the next settings' lists.

The GUI value lists (three condition copies: title records `0x611bb71c`, `0x61270f48`,
`0x6127f634`, value records `0x611bb728`, `0x61270f54`, `0x6127f640`, lists `0x611b6b00`,
`0x6126c168`, `0x6127a854`) each hold the five labels `+2,+1,0,-1,-2`. The strings live in a
shared `-7..+7` block at `0x611afbfc` (the framework already handles 15 steps), but each
5-entry list is followed immediately by the Gradation list, so they must be relocated to grow.

There is **no separate SCP range list**: the SCP and the menu use the same validator.

## Downstream already covers the wide range

The engine getter `0x603de077` computes

```text
index = base[class] + saturation + 5, clamped 0..10
pair  = 0x6053ca9c[index]   ->  u16 pair at 0x6051b2b2 + 4*index
```

with the ramp `141, 169, 197, 226, 253, 282, 310, 338, 366, 394, 422` (282 = neutral at
index 5) and base table `0x6051b2de = 01 00 00 00 00 02 01 00` (classes 0..5 = 1,0,0,0,0,2;
`0x6051b2e4` = 1 is the Flat video branch, `0x6051b2e5` = 0 the Log branch).

The 11-entry ramp is exactly a -5..+5 scale around neutral. Classes 0 (Vivid) and 5
(Underwater and underwater scenes) shift the index up, so they clamp before +5.

## What the patch changes

1. **Validator** - an 11-entry list `[-5..+5]` at `0x600d9800`; the 11 records point at it with
   `bytes` 22. The settings layer stores -5..+5 unchanged (the setter `0x602ca855` does not
   clamp to the list; verified in OM-Emu).
2. **Labels** - one shared 11-entry list `+5..-5` at `0x612dcd18` (blob B free space), with the
   strings from the stock `-7..+7` block; the three value records point at it. Zero keeps its
   type-6 entry. The widget takes the step count from the validator, not from the record.
3. **Ramp low end** - entries 0..2 (unreachable at stock values, which never go below index 3)
   point at new pairs `(0,0)`, `(75,75)`, `(150,150)` at `0x600d9860`, so -5 is zero
   saturation and -3/-4 step evenly up to the stock -2 (226). The stock pair at
   `0x6051b2b2` is also read directly by an art-filter branch (`0x603de152`) and is left alone.
4. **Index fix for the shifted classes** - a hook at `0x603de2e6` jumps to a stub at
   `0x600d98a0` that drops the base shift below -2 (`index = sat + 5` there) and then runs the
   stock 0..10 clamp. Every picture mode now reaches zero at -5; stock values keep their stock
   index, and +5 keeps the stock top (422).

Resulting scale: `-5 0 · -4 75 · -3 150 · -2 226 · -1 253 · 0 282 · +1 310 · +2 338 ·
+3 366 · +4 394 · +5 422` (the last two entries clamp in Vivid/Underwater).

Not done: **-7..+7**. The labels and the UI framework would take it, but the ramp has eleven
steps: -7/-6 would repeat -5 and +6/+7 repeat +5 unless values beyond the stock ISP range are
invented. -5..+5 is the range the hardware tables were built for.

## How it was verified

- Static: validator/record bytes, the three label copies and their consumers, the engine
  index math and the class table (`tools/patch_sat_range.py` checks every stock byte it edits).
- OM-Emu (E-M1 III port, running the stock 1.6 image with the main-block edits applied):
  the firmware boots, the widened record reads back `list 0x600d9800, bytes 22`, and the
  engine getter returns, per picture mode (Vivid / Natural / Underwater / Pop Art I):

  | sat | -5 | -4 | -3 | -2 | -1 | 0 | +1 | +2 | +5 |
  |---|---|---|---|---|---|---|---|---|---|
  | Natural | 0 | 75 | 150 | 226 | 253 | 282 | 310 | 338 | 422 |
  | Vivid | 0 | 75 | 150 | 253 | 282 | 310 | 338 | 366 | 422 |
  | Underwater | 0 | 75 | 150 | 282 | 310 | 338 | 366 | 394 | 422 |

  Every stock value is unchanged (Pop Art I keeps its fixed art pair, 384).
- Not verified: the label list rendering (a blob-B edit cannot be applied through the browser
  player's plain patch path; the tool checks that the repacked blob decodes to the intended
  bytes) and the camera itself.

## Interaction with other mods

`sat_zero` hooks `0x603de2d3` (making -2 return zero); `sat_range` hooks `0x603de2e6` and uses
`0x600d9800`/`0x600d98a0`. No bytes are shared, so both can be enabled together: -2 is then
zero as well.
