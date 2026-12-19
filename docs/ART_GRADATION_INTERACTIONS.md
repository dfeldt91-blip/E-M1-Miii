# ART Gradation interactions with the other tone stages

Status: **static analysis + OM-Emu call-harness verification; no camera, nothing
flashed.** Firmware: stock E-M1 Mark III 1.6
`OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`). Runtime base
`0x60021020`; blob B `0x60c6c000`. Main-runtime dump `work/main_runtime.bin`;
lab `~/om-emu` (E139). MN10300 binutils `~/toolchains/mn10300-elf/bin`.

Related: [ART_GRADATION_CONTROL.md](ART_GRADATION_CONTROL.md),
[ART_GRADATION_PASSES.md](ART_GRADATION_PASSES.md),
[ART_GRADATION_LIVEVIEW.md](ART_GRADATION_LIVEVIEW.md),
[ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md),
[ART_FILTERS.md](ART_FILTERS.md), [ART_TONE_SLOTS.md](ART_TONE_SLOTS.md),
[PER_MODE_TONE.md](PER_MODE_TONE.md).

## Answer

For an ART job, the tone stages run in this order (all inside the per-job
parameter stage `0x603dff6b`, called at `0x603dffff`):

1. **Gradation curve selection** - wrapper `0x603df605` -> selector
   `0x603df05c`:
   * extended/user Gradation (raw 3..23, patched stub at `0x603df14e`) ->
     curve bank `0x600d9600` / user `0x600dec00` / `0x600dee00`;
   * High Key `1` -> `0x6050af06`, Low Key `-1` -> `0x6050b106`;
   * **Auto `2` -> predicate `0x603e4156` -> `0x60509106` if true, identity
     `0x60508f06` if false** (never the ART filter's own curve);
   * Normal `0` -> ART hash `0x6053e22c` -> the filter's fixed curve or a
     special pass; the fall-through normal path (`0x603df38b`) for a job whose
     `job+8` first byte is `0x01` runs the same Auto predicate and returns
     `0x60509106` or identity - the Contrast path is not reached.
2. **Optional 1024-point remap** `0x603df5d1` through table `0x6050f3a8`
   (identity in stock): only when `job+14 & 0xfff0` is `0x30`/`0x40` and
   `job+1610 >= 0xb00`.
3. **Highlight & Shadow tone-control stage**: gate record at `job+1512`
   checked by `0x6037cde5`, curve transformed in place by `0x6037d151` using
   the parameter block at `context+64` (u16 at `+4/+6/+8` act as
   highlight/midtone/shadow).
4. Later in the same stage: `0x603df76b`, then the **toning lookup**
   `0x603dfe2f` -> `0x603dfd00` (mono/colour toning), then `0x603dcf9f`.

Composition verdicts:

* **Auto does not compose with the ART filter curve** - it replaces it with
  one of two fixed normal-tone curves, decided by scene/job fields, not by the
  filter. With those fields zero it returns the identity curve. It *does*
  compose with H&S, which is applied afterwards.
* **H&S composes with extended Gradation** (and with High/Low Key and Auto):
  it is applied to whatever curve step 1 produced. The record's numeric fields
  only gate the stage; the shaping values are the ones in the `context+64`
  block. One exception: a special-pass curve that sets the flat-white flag
  (Watercolor Normal) returns before H&S; extended Gradation bypasses that
  flag and H&S then applies.
* **Contrast is ignored for ART keys** (`job+8` byte 0 = `0x01`) in Normal
  *and* with extended Gradation: the selector never reaches the
  Contrast/per-mode-offset code for those keys.
* **Per-mode offsets `0x6050fba8`** are only used on the Contrast path, so
  they never apply to ART keys.

## Harness

One session runs many calls; each call gets a zeroed scratch that is put back
afterwards. Request JSON (`call:@FILE`), from
[ART_GRADATION_PASSES.md](ART_GRADATION_PASSES.md) with the key word corrected
to `0x00MMVV01` for key `0x01VV00MM` (bytes `01 VV MM 00`):

Selector (`0x603df05c`):

```json
{"fn":"0x603df05c",
 "regs":{"a0":"scratch","a1":"scratch+0x2d00"},
 "mem":[["scratch+0x08","=0x00MMVV01"],
        ["scratch+0x2c2c","=0x01VV00MM"],
        ["scratch+0x704","=0xGGCC"],
        ["scratch+0x10","=0x00"],
        ["scratch+0x1c","=0x0000"],
        ["scratch+0x30","=0x00"]],
 "read":[["scratch+0x2d00",1]],
 "scratch":12288,"limit":200000}
```

`scratch+0x704` = `{contrast, gradation}` (contrast byte at `job+1796`,
Gradation at `job+1797`; `-1` is `0xff`). `+0x10/+0x1c/+0x30` are the Auto
predicate's scene fields (`job+16`, `job+28`, `job+48`).

Tone + H&S stage (`0x603df665`), context at `scratch+0`, job at
`scratch+0x100`, per-job record at `scratch+0x3100`, H&S record at
`scratch+0x3d80`:

```json
{"fn":"0x603df665","regs":{"a0":"scratch"},
 "mem":[["scratch+0x4","=scratch+0x100"],
        ["scratch+0xc","=scratch+0x3100"],
        ["scratch+0x3c","=0xffffffff"],
        ["scratch+0x44","=<high u16>"],
        ["scratch+0x46","=<mid u16>"],
        ["scratch+0x48","=<low u16>"],
        ["scratch+0x108","=0x00MMVV01"],
        ["scratch+0x2d2c","=0x01VV00MM"],
        ["scratch+0x804","=0xGG00"],
        ["scratch+0x6e8","=scratch+0x3d80"],
        ["scratch+0x74a","=0x0000"],
        ["scratch+0x80a","=0x00"]],
 "read":[["scratch+0x3b30",4],["scratch+0x3b34",512]],
 "scratch":16384,"limit":400000}
```

Notes: `mem` values may be scratch references (`"=scratch+0x100"` stores the
run-time scratch address); `"0000"` writes two bytes. `scratch+0x3b30` is the
record's curve pointer (`context+0xa30`), `scratch+0x3b34` the 256 x u16 working
curve (`context+0xa34`). `context+0x44/0x46/0x48` is the tone-control parameter
block (`context+64` +4/+6/+8). The H&S record is written at `+0x3d84` (high),
`+0x3d86` (mid), `+0x3d88` (low) - the fields the gate reads.

Sessions used:

```sh
cd ~/om-emu
# stock
node emu/bin/session.mjs --model E139 --nvram off 'wait:1500' <calls...>
# art_gradation image, main-block changes only
node emu/bin/session.mjs --main /tmp/artgrad_minmain.bin --model E139 --nvram off 'wait:1500' <calls...>
```

The patched image was built with
`MN10300_BIN=~/toolchains/mn10300-elf/bin python3 tools/patch_art_gradation.py
OLY_E_139_1600_0000_0000.BIN /tmp/artgrad.BIN --version 0x1600`, unpacked, and
only the main-block runs were kept: the blob-B edits were reverted to stock so
the lab's stand-ins do not conflict with the overlay. The extended table is at
`0x600d9600`, its pointer table at `0x600dc6a4`:

| raw | curve | raw | curve |
|---:|---|---:|---|
| 3 | `0x600d9600` | 13 | `0x600daa00` |
| 4 | `0x600d9800` | 14 | `0x600dac00` |
| 5 | `0x600d9a00` | 15 | `0x600dae00` |
| 6 | `0x600d9c00` | 16 | `0x600db000` |
| 7 | `0x600d9e00` | 17 | `0x600db200` |
| 8 | `0x600da000` | 18 | `0x600db400` |
| 9 | `0x600da200` | 19 | `0x600db600` |
| 10 | `0x600da400` | 20 | `0x600db800` |
| 11 | `0x600da600` | 21 | `0x600dba00` |
| 12 | `0x600da800` | 22 / 23 | `0x600dec00` / `0x600dee00` |

## 1. Auto (`job+1797 == 2`)

Selector branch:

```text
603df15b  CMP 2,d0
603df15d  BEQ 0x603df167
...
603df167  CALL 0x603e4156
603df16c  EXTBU d0
603df16d  CMP 0,d0
603df16f  BEQ 0x603df174      ; -> JMP 0x603df4c4: a0 = 0x60508f06 identity
603df171  JMP 0x603df4bc      ; -> a0 = 0x60509106 (normal Contrast 0 curve)
```

The predicate `0x603e4156` reads only job fields:

```text
603e4156  MOVBU (16,a0),d0     ; job+16
603e4159  CMP 0,d0
603e415b  BEQ 0x603e4161
603e415d  CMP 16,d0           ; must be 0 or 16
603e415f  BNE 0x603e4182     ; else return 0
603e4161  MOVHU (28,a0),d0    ; job+28
603e4164  ASR 8,d0           ; high byte
603e4167  CMP 1,d0
603e4169  BEQ 0x603e4171
603e416b  CMP 2,d0
603e416d  BEQ 0x603e4179
603e416f  BRA 0x603e4182     ; other -> 0
603e4171  MOVBU (48,a0),d0    ; mode 1: job+48 >> 2 & 1
603e4174  ASR 2,d0
603e4177  BRA 0x603e417c
603e4179  MOVBU (48,a0),d0    ; mode 2: job+48 & 1
603e417c  AND 1,d0
603e417f  EXTBU d0
603e4180  BRA 0x603e4183
603e4182  CLR d0
603e4183  RETF
```

Measured (stock; identical for Soft Focus `0x01010065`, Key Line
`0x01010077`, Watercolor `0x01010078`, Grainy `0x01010068` and a normal PM key):

| case | `job+16` | `job+28` | `job+48` | returned `a0` |
|---|---:|---:|---:|---|
| all zero | 0 | 0 | 0 | `0x60508f06` |
| mode 1, bit 2 set | 0 | `0x0100` | 4 | `0x60509106` |
| mode 1, bit 2 clear | 0 | `0x0100` | 0 | `0x60508f06` |
| mode 1, bit 1 | 0 | `0x0100` | 2 | `0x60508f06` |
| mode 2, bit 0 set | `0x10` | `0x0200` | 1 | `0x60509106` |
| mode 2, bit 1 | 0 | `0x0200` | 2 | `0x60508f06` |
| bad `job+16` | 5 | `0x0100` | 4 | `0x60508f06` |
| bad `job+16` | `0x20` | `0x0100` | 4 | `0x60508f06` |
| high byte `0xff` | 0 | `0xff00` | 4 | `0x60508f06` |

So Auto **does depend on scene/job statistics**, is filter-independent, and
with them all zero it produces the identity curve (`0x60508f06`), not the ART
look. `0x60509106` is the normal Contrast-0 curve (mid 512) and `0x60508f06`
the identity (mid 514); they are nearly the same at the low end, differ in the
middle.

The same predicate is used on the fall-through normal path `0x603df38b` when
`job+8` byte 0 is `0x01` (true for the ART job-key form `01 VV MM 00`); e.g.
Key Line Normal returns `0x60508f06`, and with scene fields set
`0x60509106`. This is why several ART filters have an *identity* tone curve at
Normal: their look comes from other stages.

## 2. Highlight & Shadow (`0x17f` / `0x2b2` / `0x17e`)

### 2.1 Settings to the tone record (static)

| Property (SID) | Getter id | Reads into snapshot | Snapshot field |
|---|---:|---|---:|
| `MODE_TONE_CONTROL_LOW` `0x17e` | `0x3719` | `0x602c31b5`, `0x6147cee2` | `+26821` |
| `MODE_TONE_CONTROL_HIGH` `0x17f` | `0x3739` | `0x602c31de`, `0x6147cebd` | `+26822` |
| `MODE_TONE_CONTROL_MIDDLE` `0x2b2` | `0xefc9` | `0x602c31c8`, `0x6147cece` | `+26823` |

Their validators are `0x604dcf58` (`0x17e`), `0x604dcf6c` (`0x17f`),
`0x604deab0` (`0x2b2`); each lists 15 values `-7..+7` (`0x604d957a`,
`0x604d9598`, `0x604d9be8`).

Snapshot -> style record: the imgpro parameter builder `0x60418d51` calls
`0x6041dc93` with `a1 = style+0x13c0` and `a0 = job`. That function reads the
snapshot pointer from `(28,job)` and fills the record at `style+0x13c0`:

```text
6041dcdb  MOVBU (26822,a1),d0   ; HIGH
6041dce4  MOVHU d0,(a2)         ; a2 = style+0x13c4
6041dcf3  MOVHU d0,(a0)         ; a0 = style+0x13c6 (MID)
6041dcf4  MOVHU d0,(a3)         ; a3 = style+0x13c8 (LOW)
6041dc9e  MOVBU d0,(a0)         ; style+0x143a = 0 (flag byte at record+122)
```

Style -> request: the request builder `0x60381c95` checks record byte `+122`
and, if non-zero, stores the pointer `style+0x13c0` at `job+1512`:

```text
60381d0a  MOV 0x13c0,a0
60381d0d  ADD a3,a0
60381d0f  MOVBU (122,a0),d0
60381d12  CMP 0,d0
60381d14  BEQ 0x60381d1a
60381d16  MOV a0,(1512,a2)    ; request+0x5e8
```

### 2.2 The stage that consumes the record

The parameter stage `0x603dff6b` calls, in order:

```text
603dffff  CALL 0x603df665     ; Gradation curve + H&S
603e0006  CALL 0x603df76b
603e000d  CALL 0x603dfe2f     ; toning lookup 0x603dfd00
603e0014  CALL 0x603dcf9f
```

`0x603df665` first calls the Gradation wrapper and stores the selected curve,
then gates and applies H&S:

```text
603df698  MOV (8,SP),a0        ; job
603df69a  MOV a2,d0            ; d0 = SP+12 (pass-flag byte)
603df69c  ADD 12,d0
603df69e  MOV 0xa34,a1
603df6a1  ADD d3,a1            ; a1 = context+0xa34 (working curve)
603df6a3  CALL 0x603df605     ; <-- Gradation curve selection
603df6a8  MOV d3,a1
603df6aa  MOV a0,(2608,a1)     ; context+0xa30 = selected curve pointer
...
603df6b8  MOVBU (12,SP),d0     ; flat-white flag from the selector
603df6bb  CMP 0,d0
603df6bd  BEQ 0x603df6c2
603df6bf  RET                  ; flag set -> H&S skipped
603df6c9  MOV (8,SP),a0
603df6cb  MOV (1512,a0),a0     ; H&S record
603df6cf  CALL 0x6037cde5     ; gate: any of u16[0..4] nonzero
603df6d6  EXTBU d0
603df6d7  CMP 0,d0
603df6d9  BEQ 0x603df72b      ; no H&S -> return
603df6db  MOV 0xa30,a2 ; ADD d3,a2
603df6e0  MOV (a2),d0
603df6e1  MOV 0xa34,a3 ; ADD d3,a3
603df6e6  CMP a3,d0
603df6e8  BEQ 0x603df6fd
603df6ea  ... copy 256 u16 from *(context+0xa30) to context+0xa34
603df717  CALL 0x6037d151     ; <-- H&S transform, in place
603df71e  MOV a3,(a2)         ; context+0xa30 = context+0xa34
603df72b  RET
```

`0x6037cde5` returns 1 when any of the record's first five u16 is nonzero
(`u16[0],[2],[4],[6]` compared to 0, `u16[8]` sign-extended). Record layout
from `0x6041dc93`: `u16[2]` = HIGH (style+0x13c4), `u16[3]` = MID
(style+0x13c6), `u16[4]` = LOW (style+0x13c8), plus a flag byte at +122.

`0x6037d151` gets `a0 = context+0xa34` (the 256-point curve), `a1 =
context+64` (the parameter block) and `d0 = job+1802 bit 7 ? 1 : 0`. It reads
the curve points, uses the u16 fields at `a1+4`, `a1+6`, `a1+8`, and writes the
result back to the same buffer (`MOVHU d0,(d2,a0)` at `0x6037d1c3`) - it is a
composition, not a replacement.

The same H&S record is also consumed at `0x603de465` in another tone function
(`0x603de45e`): it runs the same gate and passes `context+64` (or `0`) to
`0x603de30f`. Not decoded further.

### 2.3 Parameter block

`context+64` is 16 u16. `0x603dca45` writes the defaults `0x0400, 0x0800,
0x0c00, 0x1000, 0x1400, 0x1800, 0x1c00, 0x0000, 0x0200 x8`; `0x603dca78`
overwrites it from request-side structs at `0x603e020d..0x603e021d`. In the
emulator the fields at `+4/+6/+8` behave as highlight / midtone / shadow
shapers (below).

### 2.4 Measured (patched image, `0x603df665`, ART Soft Focus unless noted)

`ptr` = `context+0xa30` after the call (`<ctx>` = `context+0xa34`, i.e. H&S
ran); first/mid/last of the 256-point working curve. A record "on" means any
nonzero field; the block is `(high, mid, low)` at `context+0x44/46/48`.

| Gradation | record | block | ptr | first | mid | last |
|---|---|---|---:|---:|---:|---:|
| Normal 0 (art `0x6050b306`) | off | - | `0x6050b306` | (buffer untouched) | | |
| Normal 0 | on | 0,0,0 | `<ctx>` | 0 | 660 | 1023 |
| Normal 0 | on | 3,0,-3 | `<ctx>` | 0 | 1023 | 1023 |
| High Key 1 | off | - | `0x6050af06` | (untouched) | | |
| High Key 1 | on | 3,0,-3 | `<ctx>` | 0 | 612 | 1023 |
| Auto 2, scene fields set | off | - | `0x60509106` | (untouched) | | |
| Auto 2, scene fields set | on | 3,0,-3 | `<ctx>` | 0 | 513 | 1023 |
| Auto 2, no scene fields | on | 3,0,-3 | `<ctx>` | 0 | 508 | 1023 |
| extended 3 | off | - | `0x600d9600` | (untouched) | | |
| extended 3 | on | 0,0,0 | `<ctx>` | 225 | 529 | 863 |
| extended 3 | on | 3,0,-3 | `<ctx>` | 0 | 508 | 1023 |
| extended 3 | on | 7,0,0 | `<ctx>` | 0 | 1023 | 1023 |
| extended 3 | on | 0,0,-7 | `<ctx>` | 225 | 483 | 483 |
| extended 3 | on | 0,4,0 | `<ctx>` | 1023 | 1023 | 1023 |

Record magnitude is irrelevant to the result: with block 0 and Gradation 3,
records `(1,0,0)`, `(7,0,0)`, `(0,0,1)` and `(0,2,0)` produced the identical
256-point curve (sum 138229). The block values do change it (rows above).

Watercolor Normal (`0x01010078`) with record on returns `0x6053d3b4` (flat
white) and skips H&S, because its handler sets the flat-white flag; extended 3
returns `<ctx>` instead (the hook bypasses the flag branch), i.e. H&S then runs
where Normal skipped it.

### 2.5 Verdict

The H&S stage is **downstream of the Gradation-selected curve** and
**composes** with it (extended, High/Low Key and Auto alike): the selector's
pointer is copied into the working buffer and transformed in place. The record
is a boolean gate; the shaping magnitudes come from the `context+64` block.

## 3. Contrast (`job+1796`)

For ART job keys the Contrast path is unreachable. At `0x603df38b` the first
byte of the key word at `job+8` is tested; for `01 VV MM 00` it is `0x01`, so
the Auto gate runs and returns one of two fixed curves. The Contrast code with
the per-mode offset table is after that test:

```text
603df3d9  MOV 0x7d0,a2         ; picture-mode type
603df3dc  CMP a2,d1
603dfde  BNE 0x603df3e7
603df3e0  MOVBU (1796,a0),d0   ; Contrast
...
603df3e8  MOV 0x6050fba8,a1   ; per-mode offsets
603df3ee  MOVBU (d0,a1),d2
603df3f0  MOVBU (1796,a0),d0
603df3f6  ADD d0,d2           ; offset + Contrast
```

The offset table starts `0x0000, 0xffff, 0x0000, 0x0000, 0x0004, 0x0008,
0x000c, ...` (i16, step 4 from index 4).

Measured:

| Key | Gradation | Contrast | `a0` |
|---|---:|---:|---|
| Soft Focus `0x01010065` | 0 | -3 | `0x6050b306` |
| Soft Focus | 0 | -1 | `0x6050b306` |
| Soft Focus | 0 | 0 | `0x6050b306` |
| Soft Focus | 0 | +1 | `0x6050b306` |
| Soft Focus | 0 | +3 | `0x6050b306` |
| Key Line `0x01010077` | 0 | -3 / 0 / +3 | `0x60508f06` all |
| Soft Focus | extended 3 (patched) | -3 / 0 / +3 | `0x600d9600` all |
| normal-layout job (`job+8` byte 0 = 0), key `0x0200001a` | 0 | -3 | `0x60509f06` |
| same | 0 | -1 | `0x60509506` |
| same | 0 | 0 | `0x60508f06` |
| same | 0 | +1 | `0x60509306` |
| same | 0 | +3 | `0x6050a306` |

So Contrast changes the curve only when `job+8` byte 0 is not `1`/`2`; ART keys
always carry `0x01` there, and extended Gradation returns before any of this.
The documented "Contrast has no effect on ART filters" is thus confirmed in
code and in the harness, and extended Gradation does not change it.

## 4. Other tone stages

* **Per-mode offsets `0x6050fba8`** - only on the Contrast path (section 3).
  Not reached for ART keys; extended Gradation returns earlier still.
* **1024-point remap `0x6050f3a8`** - called by the wrapper (`0x603df5d1`)
  after the Gradation curve and before H&S. Conditions: `job+14 & 0xfff0` is
  `0x30` or `0x40`, and `job+1610` is at least `0xb00` (`0x6050f3a2/3a4/3a6` =
  `0xb00/0xc00/0xd00`). The table is 1024 u16 and exactly the identity in
  stock, so it is invisible today, but it is a composition point: any patched
  table would remap the Gradation curve (extended included) before H&S.
* **ART curve bank `0x6050b306..0x6050eda2`** - 21 fixed filter curves
  returned by the ART hash handlers ([ART_FILTERS.md](ART_FILTERS.md)).
  Extended Gradation replaces them by the `0x600d9600` bank; Normal keeps
  them.
* **Mono toning `0x603dfe2f` -> `0x603dfd00`** - a separate stage after the
  tone-curve + H&S stage in the same parameter function. Extended Gradation
  changes only the curve pointer from `0x603df05c`; the toning stage still
  runs afterwards. Grainy Film's mono look lives in its toning/chain, so an
  extended Gradation curve does not remove it ([ART_FILTERS.md](ART_FILTERS.md)
  "Grain in colour").

## 5. Open questions

1. **Exact routing of the H&S numbers into `context+64`.** The record at
   `job+1512` is a gate in the tone path; its magnitudes never affect the
   measured output. The block is defaulted by `0x603dca45` and overwritten by
   `0x603dca78` from request-side structs. Whether those structs carry the
   `0x17f/0x2b2/0x17e` values (read a second time, outside the snapshot
   record) was not traced.
2. What `0x6037d151` computes exactly (tables `0x604f89c2`, `0x604f898c`,
   `0x604f89cc`, plus the `context+64` block).
3. The meaning of the Auto scene fields `job+16`, `job+28`, `job+48` (they
   gate the Auto curve but their source was not traced).
4. Contrast: the emulator proves the `job+8` byte-0 branch; it does not prove
   what a real normal-PM job carries at `job+8` (only that ART keys use
   `01 VV MM 00`).
5. The second H&S consumer `0x603de465` (`-> 0x603de30f`) was not decoded.
6. Live view vs still: the lab does not run the CPU2 LV pipeline, so no
   trace of these stages on real frames was possible here.
