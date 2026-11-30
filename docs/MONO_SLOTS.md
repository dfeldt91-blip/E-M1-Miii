# Monochrome II in the i-Finish slot

`tools/patch_mono_slots.py` turns **i-Enhance / i-Finish** into **Monochrome II**:
a monochrome picture profile that uses the stock Monotone engine and has its
own picture-profile settings. It is placed immediately after Monotone in the
Picture Mode menus.

## What it changes

| Item | Stock | Patched |
|---|---|---|
| Validator slot 0 (i-Finish, GUI value 7) | pipeline 7, filter 0 | copy of stock Monotone: pipeline 5, filter 1 |
| String `0x091` | `i-Enhance` | `Monochrome II` |
| String `0xca9` | `@A089@i-Enhance` | `@A089@Monochrome II` |
| Picture Mode menus | i-Finish at index 0, Monotone at index 5 | Monotone then i-Finish/Monochrome II, relabelled |

The two renamed strings are written into the even-aligned UTF-16 padding after
the language pointer table (block 1, English section). Allocation is idempotent
and tracks reserved ranges, so it also works when this mod is chained with
other language mods in the builder.

Blob B's three Picture Mode menu lists (descriptors `0x611af718`,
`0x61206bc8`, `0x6128837c`) are edited in place: i-Finish gets string `0x091`,
Monotone `0xac5`, Underwater `0xac6`, e-Portrait `0xac7`, and the first ten
entries are reordered so i-Finish sits after Monotone. The script still also
copies the Monotone entry into the Underwater and e-Portrait validator slots
from the earlier experiment; those slots are labelled Monochrome 2 and 3.

Blob B is unpacked, edited, LZ4-repacked and verified to round-trip. Every
stock byte relied on is checked before writing.

The two renamed strings use 68 of the 74 bytes in the gap after the language
pointer table. The **Owner title** mod can still be selected: when that gap is
full it writes longer owner text into the unused zero area after the English
trailer instead of failing.

## Effect-strength cell

In this older build the i-Enhance effect-strength cell (`Low / Standard /
High`) still appears. An attempted Blob A data patch changed the `0x19c4`
comparison to `0x7f`, but that removed the Monochrome II cell itself, so it was
reverted. Removing only the effect-strength cell needs a proper Blob A code
patch and is not solved here.

**Attempted follow-up, partially disproved:**
[IFINISH_FULL_MONO.md](IFINISH_FULL_MONO.md) tried the decoded preset-SCP
selector instead, replacing the i-Finish setting-ID list at `0x611c9a26` with
the stock Monotone list. Camera testing confirmed the Monochrome II label and
monochrome rendering, but the i-Finish SCP settings still appeared, so that
list is not the live source for the displayed cells. The corrected route is
[IFINISH_FULL_MONO_V2.md](IFINISH_FULL_MONO_V2.md), which retargets GUI 7's
setting ID from `0x157` to `0x15c`; camera testing also failed, with cross-talk
to the Monochrome I/II on/off setting and the i-Finish cells still present.
Both slot-retarget routes are now disproved.

## Problem art effects hidden and Star Light disabled

The art-filter **Star Light Effect** (value 5) and the two **Shade Effect**
options (`Left and Right` / `Top and Bottom`, values 9 and 8) are removed from
every validator that offers them (settings `0x59e`, `0x292`, `0x36d`, `0x36e`,
`0x362`, `0x590`, `0x591`). Menus enumerate the validator, so the options no
longer appear, and a stored value of 5, 8 or 9 is no longer valid. Star Light
is replaced by Off in place; the two Shade entries are replaced by Blur
Effect: Left and Right, and the validator count is cut from 10 to 8. The Add
Effects picker records in Blob B are also changed: every Star Light option
(value 5, string `Star Light Effect`) becomes value 0 with the label `Off`.

Hiding the option is not enough for Star Light: a value saved before the mod
would still be read by the image-processing code. Both snapshot builders
therefore read Add Effect (property `0xf5d1`) through a stub at
`0x600d2f80` that converts value 5 into Off (0) before the job is built. The
effect itself is disabled,
not merely relabelled. The patch checks the two original call sites
(`0x602c31fa`, `0x6147cf82`) and the free stub area before writing.

These changes were added after reports that the effects caused camera
problems, including a blank screen on the next restart with a Shade effect.

## Build and check

```bash
# Historical 1.5 reproduction. Active builds use the official 1.6 base
# OLY_E_139_1600_0000_0000.BIN (4f9ea315…09aac).
MN10300_BIN=/path/to/mn10300-elf/bin \
python3 tools/patch_mono_slots.py E1399999_Focus_Stack.BIN out/E1399999.BIN \
    --version 0x1780 --report
python3 tools/olyfw.py info out/E1399999.BIN
python3 tools/olyfw.py verify out/E1399999.BIN
```

The script refuses to run on firmware whose 0x6f validator record, stock GUI
value list, validator entries or Picture Mode menu lists differ from stock.

## Camera status

Confirmed on camera (test 1.7.7.8): the Monochrome II profile is monochrome,
and both the menu/submenu label and the SCP cell label read `Monochrome II`.
The effect-strength cell is still visible but has no effect on the monochrome
profile.
