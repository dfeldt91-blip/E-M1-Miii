# ART Gradation: special tone-curve passes vs the extended override

Status: emulator-verified (OM-Emu, E139 1.6), no camera test.
Related: `ART_GRADATION_CONTROL.md`, `ART_FILTER_CHAIN.md`, `ART_FILTERS_DATA.md`,
`tools/patch_art_gradation.py`, `tools/modcore.py`.

## Answer

- **Extended Gradation (raw 3..21) and the Custom curves (22, 23) replace every
  special pass and sub-mode curve.** The hook at `0x603df14e` returns the
  extended curve and `ret`s before the art hash at `0x6053e22c` is reached, so
  the Key Line / Watercolor / Instant Film / Grainy handlers never run for those
  values. Verified in OM-Emu on stock and on a patched image: Gradation 3
  returns `0x600d9600` for every tested key, pass and sub-mode.
- **Normal (raw 0) is unchanged**: every handler path returns exactly what it
  returns on stock.
- **High Key (1), Low Key (-1) and Auto (2) already preempt the handlers on
  stock** (branch at `0x603df153`), so the override changes nothing there.
- **The Key Line `0x501`, Watercolor `0x601` and Instant Film `0xb00` pass
  branches are not reachable through the selector `0x603df05c`**: the handlers
  read the pass word from `(a1)`, and the selector sets `a1 = job+8` (the key
  word), so the pass read is the key's low halfword `0xVV01`; no key with
  `VV = 05 / 06 / 0b` exists in the hash. The branches work when the handler is
  entered with `a1` pointing at a pass word (tested through the hash entry
  `0x603df177`), but not from a real job key. The **sub-mode** branches
  (`job+14`) are reachable and are what the override actually preempts.
- Whether preempting the Watercolor identity curve or the Grainy curve damages
  the ART output can only be decided on a camera: the emulator proves which
  curve pointer the selector returns, not how the image pipeline uses it.

## Method

OM-Emu `emu/bin/session.mjs --model E139`, booted (`wait:1500`), then the tone
selector called in the call harness with a fake job in the call's scratch. One
session runs many calls; each call's scratch is put back afterwards.

Call request (one JSON file per case, `call:@FILE`):

```json
{"fn":"0x603df05c",
 "regs":{"a0":"scratch","a1":"scratch+0x2d00"},
 "mem":[["scratch+0x08","=<key word>"],
        ["scratch+0x2c2c","=<key>"],
        ["scratch+0x704","=<contrast | gradation<<8>"],
        ["scratch+0x0e","=<sub-mode>"]],
 "read":[["scratch+0x2d00",1]],
 "scratch":12288,"limit":200000}
```

- Key word at `job+8` (memory layout `01 VV MM 00`):
  `word = 0x01 | VV<<8 | MM<<16` for key `0x01VV00MM`.
- `job+0x2c2c` gets the numeric key (read by the art chain builder, not by the
  selector).
- `job+1796` (`0x704`) = contrast byte, `job+1797` (`0x705`) = Gradation raw
  byte (signed: `-1` is `0xff`).
- `job+14` (`0x0e`) = sub-mode word read by the Watercolor and Grainy handlers.
- `regs.a0` of the call record is the returned curve pointer; the read at
  `scratch+0x2d00` is the flag byte the flat-white branch writes through the
  saved `a1`.

Keys used (hash entries of `0x6053e22c`):

| Filter | Key | Handler |
|---|---|---|
| Key Line I / II | `0x01010077` / `0x01020077` | `0x603df2dc` |
| Watercolor I / II | `0x01010078` / `0x01020078` | `0x603df2f5` / `0x603df319` |
| Instant Film | `0x0101007c` | `0x603df37a` |
| Grainy I / II | `0x01010068` / `0x01020068` | `0x603df256` / `0x603df2ae` |

Note: the key `0x0101006c` named for Key Line in the task brief is **Gentle
Sepia** in this firmware (hash index 99 -> `0x603df28a`, curve `0x6050c5a2`);
Key Line is `0x0101/0x01020077`.

Patched firmware: the `art_gradation` mod of `builder/mods.json` (designed
curve set, not `--art`), applied image-only and loaded with
`session.mjs --main /tmp/artgrad_imgonly.BIN` (container diff against the stock
main block). Its extended table maps raw 3..21 to `0x600d9600 + 512*i`, then
Custom1 `0x600dec00`, Custom2 `0x600dee00`.

## Fields the handlers read

| Field | Where | How |
|---|---|---|
| pass word | `(a1)`, and the selector sets `a1 = job+8` | `MOVHU (a1),d0` |
| sub-mode word | `job+14` | `MOVHU (14,a0),d0` |
| Gradation | `job+1797` | `MOVBU (1797,a0),d0; EXTB d0` |
| Contrast | `job+1796` | `MOVBU (1796,a0),d0; EXTB d0` on the normal path |
| pass flag | saved caller `a1` at `(4,SP)` | flat-white branch writes `1` there |

Handler logic (disassembly, confirmed by the calls below):

- Key Line `0x603df2dc`: pass `0x501` -> flat white `0x6053d3b4` + flag;
  otherwise `0x603df38b` (normal path).
- Watercolor `0x603df2f5` / `0x603df319`: pass `0x601`, or sub-mode
  `(word & 0xf00) == 0x100`, or `(word & ~0xf) == 0x40` -> identity
  `0x60508f06`; otherwise flat white `0x6053d3b4` + flag.
- Instant Film `0x603df37a`: pass `0xb00` -> clipped `0x6050e9a2`; otherwise
  normal path.
- Grainy `0x603df256` / `0x603df2ae`: sub-mode `(word & 0xf00) == 0x100` ->
  `0x6050eba2` / `0x6050eda2`; otherwise normal path.

The selector's prologue sets `d3 = 8`, executes `d3 += a0`, then `a1 = d3`
(i.e. `a1 = job+8`), which is why `a1` at a handler is `job+8` and not the
caller's `a1`.

## Test matrix: full selector `0x603df05c`

`sub` = `job+14`. "stock" = unpatched E139; "patched" = global `art_gradation`.
All calls returned `ok`, `end: return`.

| Key | sub | Grad | Stock a0 | Patched a0 |
|---|---:|---:|---|---|
| Key Line I `0x01010077` | 0 | 0 | `0x60508f06` | `0x60508f06` |
| Key Line I | `0x100` | 0 | `0x60508f06` | `0x60508f06` |
| Key Line I | 0 | 3 | `0x60508f06` | `0x600d9600` |
| Key Line I | `0x100` | 3 | `0x60508f06` | `0x600d9600` |
| Watercolor I `0x01010078` | 0 | 0 | `0x6053d3b4` (flag 01) | `0x6053d3b4` (flag 01) |
| Watercolor I | `0x100` | 0 | `0x60508f06` | `0x60508f06` |
| Watercolor I | `0x40` | 0 | `0x60508f06` | `0x60508f06` |
| Watercolor I | 0 | 3 | `0x6053d3b4` (flag 01) | `0x600d9600` |
| Watercolor I | `0x100` | 3 | `0x60508f06` | `0x600d9600` |
| Watercolor I | `0x40` | 3 | `0x60508f06` | `0x600d9600` |
| Watercolor II `0x01020078` | 0 | 0 | `0x6053d3b4` (flag 01) | `0x6053d3b4` (flag 01) |
| Watercolor II | `0x100` | 0 | `0x60508f06` | `0x60508f06` |
| Watercolor II | `0x40` | 0 | `0x60508f06` | `0x60508f06` |
| Watercolor II | 0 | 3 | `0x6053d3b4` (flag 01) | `0x600d9600` |
| Watercolor II | `0x100` | 3 | `0x60508f06` | `0x600d9600` |
| Watercolor II | `0x40` | 3 | `0x60508f06` | `0x600d9600` |
| Instant Film `0x0101007c` | 0 | 0 | `0x60508f06` | `0x60508f06` |
| Instant Film | `0x100` | 0 | `0x60508f06` | `0x60508f06` |
| Instant Film | 0 | 3 | `0x60508f06` | `0x600d9600` |
| Instant Film | `0x100` | 3 | `0x60508f06` | `0x600d9600` |
| Grainy I `0x01010068` | 0 | 0 | `0x60508f06` | `0x60508f06` |
| Grainy I | `0x100` | 0 | `0x6050eba2` | `0x6050eba2` |
| Grainy I | 0 | 3 | `0x60508f06` | `0x600d9600` |
| Grainy I | `0x100` | 3 | `0x6050eba2` | `0x600d9600` |
| Grainy II `0x01020068` | 0 | 0 | `0x60508f06` | `0x60508f06` |
| Grainy II | `0x100` | 0 | `0x6050eda2` | `0x6050eda2` |
| Grainy II | 0 | 3 | `0x60508f06` | `0x600d9600` |
| Grainy II | `0x100` | 3 | `0x6050eda2` | `0x600d9600` |
| Grainy I | `0x100` | 1 | `0x6050af06` (High Key) | `0x6050af06` |
| Grainy I | `0x100` | -1 | `0x6050b106` (Low Key) | `0x6050b106` |
| Grainy I | `0x100` | 2 | `0x60508f06` (Auto path in this job) | `0x60508f06` |
| Grainy I | `0x100` | 4 | - | `0x600d9800` |
| Grainy I | `0x100` | 21 | - | `0x600dba00` |
| Grainy I | `0x100` | 22 | - | `0x600dec00` (Custom1) |
| Grainy I | `0x100` | 23 | - | `0x600dee00` (Custom2) |

Observations:

- On stock, Gradation 3 changes nothing: the stub is absent and the handler
  still runs (Grainy `sub 0x100` keeps `0x6050eba2`, Watercolor `sub 0x100`
  keeps identity, Watercolor `sub 0` keeps flat white).
- On the patched image, every Gradation 3..23 case returns the extended/user
  curve, whatever the filter, pass or sub-mode.
- High Key / Low Key outrank the Grainy sub-mode curve already on stock
  (`0x6050af06` / `0x6050b106`), and the patch leaves them alone.
- Watercolor `sub 0` (and Key Line / Instant Film / Grainy without their pass or
  sub-mode) show the handler's *default* branch, not its pass branch: the pass
  word seen by the handler is the key's low halfword (`0x0101` here), never
  `0x501` / `0x601` / `0xb00`.

## Test matrix: handler entered at the hash dispatch (`entry=0x603df177`)

The selector's prologue is skipped, so `a1` can be pointed at a chosen pass
word (`scratch+0x2d00`), `d1` = key, `d3` = `job+8`. This exercises the pass
branches that a real key cannot reach. Results are identical on stock and
patched (the hook site is bypassed), all `ok`, `end: return`.

| Handler | pass at `(a1)` | sub | a0 |
|---|---:|---:|---|
| Key Line I | `0x501` | 0 | `0x6053d3b4` (flat white, d0=1) |
| Key Line I | `0x000` | 0 | `0x60508f06` (normal path) |
| Watercolor I | `0x601` | 0 | `0x60508f06` (identity) |
| Watercolor I | `0x000` | 0 | `0x6053d3b4` (flat white, d0=1) |
| Instant Film | `0xb00` | 0 | `0x6050e9a2` (clipped) |
| Instant Film | `0x000` | 0 | `0x60508f06` (normal path) |
| Grainy I | `0x000` | `0x100` | `0x6050eba2` |
| Grainy I | `0x000` | 0 | `0x60508f06` (normal path) |

This proves the pass logic itself is intact in the patched image; the override
simply never lets the selector reach it for extended values.

## Precedence rule

For a job passing through `0x603df05c`, highest first:

1. **Extended / user Gradation, raw 3..23** - stub at `0x603df14e` returns the
   selected curve immediately (`ret [d2,d3,a2,a3],24`), before any dispatch.
2. **High Key 1, Low Key -1, Auto 2** - stock branch at `0x603df153`; the art
   hash is not reached.
3. **Special pass / sub-mode returns inside the handler** - only for Normal
   (raw 0): Key Line pass `0x501`, Watercolor pass `0x601` or sub-mode
   `0x100`/`0x40`, Instant Film pass `0xb00`, Grainy sub-mode `0x100`.
4. **Filter's fixed art curve or the normal (Contrast-based) path.**

So extended Gradation outranks everything, and Normal is the only value under
which the special passes can run at all.

## Reachability of the pass branches

At a handler, `a1 = job+8` and the pass word is `MOVHU (a1)`. For key
`0x01VV00MM` the memory halfword at `job+8` is `0xVV01`. The hash entries at
`0x6053e22c` only contain `VV = 01/02/03`, so:

- Key Line `0x501` needs `VV = 05`, Watercolor `0x601` needs `VV = 06`,
  Instant Film `0xb00` needs `VV = 0b`: **no such keys exist**, so these
  branches never fire from the selector.
- Sub-mode comes from `job+14`, an independent field, so the Watercolor
  identity and Grainy curve branches do fire (proven above).

The flat-white default of Watercolor (sub-mode 0) is reachable and is what a
Gradation override replaces when it is selected.

## What still needs a camera test

1. ART filter + extended Gradation in live view and photo: does the image
   still look like the filter (and the curve) or does it break? Especially
   Watercolor, where Normal 0 selects flat white / identity for internal
   passes, and Grainy, whose Grainy curve is preempted.
2. Whether Gradation can be selected at all while an ART filter is active
   (the UI validator - the owner reports it is not offered today).
3. Whether the pass branches ever run on the camera through another job field
   (the emulator says they cannot through this selector; a camera trace would
   settle it).
4. Real-time update of the curve while the Gradation value changes in ART
   mode, and which curve the ART preview uses versus the recorded JPEG.

The emulator evidence here covers the selector's decision only; the pixel
pipeline downstream is not exercised.
