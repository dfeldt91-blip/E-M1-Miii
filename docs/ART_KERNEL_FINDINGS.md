# Art kernel findings: blur / sharpness stages

Probes A4.1 / A4.2 / A4.5 of the ART v2 roadmap. Static analysis only, stock
firmware 1.6 (`OLY_E_139_1600_0000_0000.BIN`, main block
`00_OE_40800000_f0100.bin`, 27,262,912 bytes). Runtime BASE `0x60021020`;
file offset = address − BASE. Nothing was patched.

Status: the caller of the 3×3 coefficient generator `0x603dc04a` is now fully
mapped and its input fields are proven. The generator is a shared stage of the
mode-3 pass pipeline, **not** a blur owned by one named filter. The
strength-selected tap family only applies when the request pass type is
`0xf001`, which is installed by a builder that is not the Art Filter chain
builder. The Art Filter sharpness stage was not found; evidence says the
Sharpness setting does not reach the Art Filter pass path at all.

## Method

* Full linear MN103 sweep of the main block with `tools/mn103/mn103.py`
  (decode every byte, collect all CALL/CALLS/JMP/Bcc targets and all
  `MOV imm32` values into an index of ~489k targets).
* Separate scans for 16-bit displacement fields (`662`, `658`, `663`,
  `1795`, …) and for immediate constants (`0xf001`, `0x501`, `0xb00`, …).
* Raw 4-byte searches for absolute pointers to the generator over the whole
  firmware image (little- and big-endian).
* Manual backtracking of call sites with the same decoder.
* Scripts were throwaway files under `/tmp/artprobe`; no repository file was
  changed.

## 1. Callers of the 3×3 coefficient generator `0x603dc04a` (probe A4.1)

### Xref result

There is exactly **one** reference to `0x603dc04a` in the whole main block:

| Kind | Site | File offset |
|---|---|---:|
| `CALL 0x603dc04a` | `0x603e0029` | `0x3bf009` |

No absolute 32-bit pointer to `0x603dc04a` exists anywhere in the full firmware
image (LE or BE), so there is no function-pointer table entry and no indirect
dispatch. The instruction before the function is the `RET` at `0x603dc047`, so
`0x603dc04a` is a genuine function entry. Confidence: **proven**.

### Call chain (all addresses runtime)

```text
0x6036686c  per-pass dispatcher, table 0x604f458c[request+16]
  -> 0x6036696a / 0x60366b06 / 0x60366be0 / 0x60366c7d / 0x60366b48 / ...
       (mode-specific runners)
  -> common body 0x6036696f (mode 0 falls through; called from mode 11
     at 0x60366b40, mode 3 at 0x60366cfe, mode 16 at 0x60366d09)
  -> 0x603d9c31  stage dispatch on request+16 / u16[request+28]
  -> 0x603e0348 or 0x603e03ba   (mode-3 runners)
  -> 0x603e001c  stage runner
  -> 0x603e0029  CALL 0x603dc04a
```

Key sites:

| Address | File offset | Role |
|---|---:|---|
| `0x6036686c` | `0x34584c` | per-pass entry; builds context on stack |
| `0x604f458c` | `0x4d356c` | function table indexed by `request+16` (entries 0..18 dumped) |
| `0x6036696f` | `0x34594f` | common body shared by mode runners |
| `0x603669ff` | `0x3459df` | `CALL 0x603d9c31` (common body) |
| `0x60366b66` | `0x345b46` | `CALL 0x603d9c31` (mode-4 runner `0x60366b48`) |
| `0x603d9c31` | `0x3b8c11` | inner stage dispatch |
| `0x603e0348` | `0x3bf328` | mode 3, sub-mode word high byte 3 (≠ `0x304`) |
| `0x603e03ba` | `0x3bf39a` | mode 3, sub-mode word high byte 4 |
| `0x603e001c` | `0x3beffc` | calls the stage list including `0x603dc04a` |
| `0x603e0029` | `0x3bf009` | only call site of the generator |

### Dispatch evidence

`0x603d9c31` reads the mode byte and the mode word through the context:

```asm
603d9c31  MOV a0,a2
603d9c32  INC4 a2
603d9c33  MOV (a2),a1        ; a1 = request
603d9c35  MOVBU (16,a1),d0   ; request+16 = mode byte
603d9c38  CMP 0,d0
603d9c3a  BEQ 0x603d9c4b     ; mode 0  -> sub-dispatch
603d9c3c  CMP 16,d0
603d9c3e  BEQ 0x603d9c4b     ; mode 0x10 -> sub-dispatch
603d9c40  CMP 4,d0
603d9c42  BEQ 0x603d9c6b     ; mode 4 -> 0x603e03d2
603d9c44  CMP 3,d0
603d9c46  BEQ 0x603d9c72     ; mode 3 -> sub-dispatch
603d9c48  RET
```

For mode 3 (`0x603d9c72`):

```asm
603d9c72  MOVHU (28,a1),d0
603d9c75  ASR 8,d0
603d9c78  CMP 4,d0
603d9c7a  BEQ 0x603d9c82     ; CALL 0x603e03ba
603d9c7c  CMP 3,d0
603d9c7e  BEQ 0x603d9c89
603d9c80  BRA 0x603d9c9e
603d9c89  MOVHU (28,a1),d0
603d9c8c  CMP 0x304,d0
603d9c90  BNE 0x603d9c99
603d9c92  CALL 0x603e0366     ; exactly 0x304
603d9c99  CALL 0x603e0348     ; everything else with high byte 3
```

So the generator runner `0x603e001c` is reached when:

* `request+16 == 3` and `u16[request+28] >> 8 == 4` → `0x603e03ba`, or
* `request+16 == 3`, `u16[request+28] >> 8 == 3`, `u16[request+28] != 0x304`
  → `0x603e0348`.

It is **not** reached for `u16[request+28] == 0x304` (that path uses
`0x603dc11b`), nor for mode byte 0/0x10 or 4. Confidence: **proven**.

The mode byte `request+16` selects the top-level runner. It is `3` for the
requests whose mode word `u16[request+28]` is `0x3xx` (`0x302`, `0x304`,
`0x305`, … are the descriptor modes documented in
[ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md)), which is consistent with
`request+16` being the high byte of the descriptor mode word. That identity is
inferred; the descriptor writer was not traced here. Consequently every Art
Filter pass that installs a `0x302`/`0x305`-type module runs `0x603dc04a`,
while `0x304`-type modules run the fixed-kernel writer `0x603dc11b` instead.

### Stage composition of the runners

| Runner | Selected for | Stages called |
|---|---|---|
| `0x603e02eb` | mode 0/0x10, word high 1 | `0x603da07f`, `0x603db005` (sharpness packer), `0x603db309`, `0x603db78d`, `0x603dff6b` |
| `0x603e031e` | mode 0/0x10, word high 2 | `0x603dff6b`, `0x603db2f2`, `0x603db781` |
| `0x603e0348` | mode 3, word high 3 ≠ `0x304` | `0x603e001c` → `0x603db2f2`, `0x603db781`, `0x603dc04a`, `0x603dd561`, `0x603ddf1f`, `0x603de4e2`, `0x603df006`, `0x603df72e`, `0x603dfcf8`, `0x603dfe9f`, `0x603dd008` |
| `0x603e03ba` | mode 3, word high 4 | same as above, then `OR 0x30` into `*(request+12)` flags word |
| `0x603e0366` | mode 3, word == `0x304` | `0x603db2f2`, `0x603dc11b`, `0x603dd0aa`, `0x603ddab7`, `0x603de493`, `0x603def08`, `0x603db781`, `0x603df72e`, `0x603df75b`, `0x603dfe20`, `0x603dcf8c` |
| `0x603e03d2` | mode 4 | `0x603db78d`, `0x603db2f2`, `0x603dc186`, `0x603dd0aa`, `0x603ddab7`, `0x603de493`, `0x603def08`, `0x603df653`, `0x603df75b`, `0x603dfe16`, `0x603dcf8c` |

`0x603dc186` writes the identity 3×3 kernel (`0x6053c0f0`), so mode 4 is a
fixed identity coefficient pass.

## 2. What `0x603dc04a` computes (probe A4.2)

### Code walk (proven)

`a0` on entry is the pass context; `request = *(context+4)`.

```asm
603dc04a  MOV a0,(4,SP)
603dc04c  MOV (4,a0),d2       ; d2 = request
603dc050  MOV d2,a0
603dc052  MOVHU (12,a0),d0    ; d0 = u16[request+12]  pass type
603dc057  CMP 0xf001,d0
603dc05d  MOV 0x6053c0f0,a2   ; default identity kernel
603dc063  BNE 0x603dc0a7     ; not 0xf001 -> skip strength selection
603dc065  MOVBU (662,a0),d0    ; signed strength byte request+662
603dc069  EXTB d0
603dc06a  ADD 5,d0            ; -5..+5 -> 0..10
603dc06c  MOV d0,d1
603dc06d  EXTH d1
603dc06e  CLR d0
603dc06f  CMP d0,d1
603dc070  BLE 0x603dc078      ; clamp low
603dc072  MOV 10,d0
603dc074  CMP d0,d1
603dc075  BGE 0x603dc078      ; clamp high
603dc077  MOV d1,d0
603dc078  MOV (4,SP),a0
603dc07a  EXTH d0
603dc07b  MOV (52,a0),d1      ; context+52 selector
603dc07e  ASL2 d0
603dc07f  CMP 5,d1
603dc081  MOV 0x6053c1dc,a0   ; 11-pointer tap table
603dc087  MOV (d0,a0),a2      ; a2 = taps[index]
603dc089  BNE 0x603dc0a7
603dc08b  MOV d2,a0
603dc08d  MOVBU (663,a0),d0    ; request+663 preset id
603dc091  CALL 0x603dbe0d     ; directional preset lookup
603dc096  CMP 0,a0
603dc098  BEQ 0x603dc0a7
603dc09a  MOV a0,a1
603dc09b  MOV a2,d0
603dc09d  MOV a3,a0
603dc09e  CALL 0x603dbb3b     ; 3x3 MAC: preset x base taps
```

After that (common path):

```asm
603dc0a7  MOV d2,a0
603dc0a9  MOVBU (658,a0),d0    ; request+658 flag
603dc0ad  CMP 0,d0
603dc0af  BEQ 0x603dc0c0
603dc0b1  MOV a3,a0
603dc0b2  MOV 0x6051b00e,a1   ; second 3x3 kernel
603dc0b8  MOV a2,d0
603dc0ba  CALL 0x603dbb3b
603dc0c0  MOV SP,a0
603dc0c1  ADD 48,a0
603dc0c3  MOV a2,a1
603dc0c4  CALL 0x603dbd9a     ; normalize + pack
603dc0c9  MOV (4,SP),a0
603dc0cb  MOVHU (48,SP),d1
603dc0ce  MOV (12,a0),a0      ; a0 = *(context+12) register block ptr
603dc0d4  MOV 80,a1
603dc0d6  ADD a0,a1            ; a1 = regblock+80
... 5 stores: dword, dword, dword, dword, halfword
603dc110  MOV (a0),d0
603dc111  AND 0xffffffef,d0    ; clear bit 4 (stage done)
603dc117  MOV d0,(a0)
```

### Controlling fields

| Field | Role | Confidence |
|---|---|---|
| `request+12 == 0xf001` | enables the 11-table strength family; otherwise identity `0x6053c0f0` | proven (compare at `0x603dc057`) |
| `request+662` (signed byte) | strength index, clamped −5..+5 then +5 → 0..10 | proven (read at `0x603dc065`) |
| `context+52 == 5` | enables directional preset selection | proven compare at `0x603dc07f`; meaning of the selector open |
| `request+663` | directional preset id for `0x603dbe0d` | proven read at `0x603dc08d` |
| `request+658` | enables second 3×3 transform with `0x6051b00e` | proven read at `0x603dc0a9` |
| `*(context+12)+80..97` | nine s16 output taps (register block) | proven writes at `0x603dc0dd..0x603dc10d` |

The output register block is `*(context+12)+80`, and the final `AND 0xffffffef`
clears a done bit in the word at `*(context+12)`.

### Tap tables

`0x6053c1dc` (file `0x51b1bc`) holds 11 pointers. Dumped as signed 16-bit:

| Index | Pointer | Taps |
|---:|---|---|
| 0 | `0x6053c114` | `53 26 07 13 66 07 13 26 47` |
| 1 | `0x6053c126` | `5c 1e 06 0f 6b 06 0f 1e 53` |
| 2 | `0x6053c138` | `65 17 04 0b 71 04 0b 17 5e` |
| 3 | `0x6053c14a` | `6e 0f 03 08 75 03 08 0f 69` |
| 4 | `0x6053c15c` | `77 08 01 04 7b 01 04 08 74` |
| 5 | `0x6053c16e` | `80 00 00 00 80 00 00 00 80` (identity) |
| 6 | `0x6053c180` | `89 -8 -1 -4 85 -1 -4 -8 8c` |
| 7 | `0x6053c192` | `92 -f -3 -8 8b -3 -8 -f 97` |
| 8 | `0x6053c1a4` | `9b -17 -4 -b 8f -4 -b -17 a2` |
| 9 | `0x6053c1b6` | `a4 -1e -6 -f 95 -6 -f -1e ad` |
| 10 | `0x6053c1c8` | `ad -26 -7 -13 9a -7 -13 -26 b9` |

Indices 0–4 are progressively weaker low-pass kernels, 5 is identity, 6–10
progressively stronger high-pass kernels. Each row sums to 128 after packing
(total 384 = 1.5× unity gain). Confidence: **proven** (the table is the one the
generator indexes; the blur/sharpen direction is inferred from the signs).

The second fixed kernels:

* `0x6053c0f0` (file `0x51b0d0`): identity `80 00 00 00 80 00 00 00 80`.
* `0x6053c102` (file `0x51b0e2`): `80 00 00 80 00 00 80 00 00`, used by the
  `0x304` path through `0x603dc11b`.

`0x603dbd9a` (packer, `0x3bad7a`) does not copy the nine taps verbatim: it
keeps source taps 1, 2, 3, 5, 6, 7 (forcing some to even values) and rebuilds
taps 0, 4 and 8 so that each row sums to 128:

```asm
603dbda7  MOVHU (4,a1),d0
603dbdad  MOVHU d0,(4,a0)
603dbdb0  MOVHU (a2),d2
603dbdb4  ADD d2,d0
603dbdb5  MOV d1,d2          ; d1 = 0x80
603dbdb6  SUB d0,d2
603dbdb8  MOVHU d2,(a0)      ; dest[0] = 128 - dest[1] - dest[2]
```

So source taps 0, 4 and 8 of the tables are ignored, and the effective kernel
is always row-normalized. This matters for anyone trying to patch a table.

### Directional preset selector `0x603dbe0d`

`0x603dbe0d` (`0x3baded`) takes the byte from `request+663`, requires
`1 <= id <= 0xb8`, and searches a sorted 8-byte entry table at `0x6053d734`
(file `0x51c714`, bound `0x6053d834`) for a matching id, returning the kernel
pointer stored in each entry. The kernels live at `0x6051ae16` onwards and are
directional edge kernels whose rows also sum to 768/3 = 256 each (e.g.
`0x6051ae16`: `113 -1b 8  9 109 -12 f 1d d4`). The second transform table
`0x6051b00e` is another such kernel (`137 -3b 3 ...`).

## 3. Which passes carry pass type `0xf001`?

`request+12` is the pass-type field. Literal writers found in the main block:

| Writer | File offset | Value |
|---|---:|---|
| `0x60388f41` | `0x367f21` | `0xf001`, then `0x60388b4c` sets pass `0xb00` |
| `0x60388f56` | `0x367f36` | `0xf001`, then pass `0xb01` |
| `0x60388f6b` | `0x367f4b` | `0xf001`, then pass `0xb02` |
| `0x60388f80` | `0x367f60` | `0xf001`, then pass `0xb03` |
| `0x60388f95` | `0x367f75` | `0xf001`, then pass `0xb04` |
| `0x60388faa` | `0x367f8a` | `0xf001`, then pass `0xb05` |
| `0x6037f289` | `0x35e269` | synthetic stack request: mode `3`, type `0xf001`, pass 0 |

The six wrappers are installed by builder `0x6038543d` (file `0x36441d`),
which is itself installed by wrapper `0x60383250` (`0x362230`). The builder
tests six bits of the 32-bit word at `job+16` and installs the matching
wrapper:

| BTST operand at `0x60385469…` | Wrapper |
|---|---|
| 1 | `0x60388f41` |
| 2 | `0x60388f56` |
| 4 | `0x60388f6b` |
| 8 | `0x60388f80` |
| 16 | `0x60388f95` |
| 32 | `0x60388faa` |

The wrapper helpers `0x60388b4c..0x60388c2b` write the pass id `0xb00..0xb05`
to `request+1838` for mode 0/0x10, or to `request+656` for mode 3
(`0x60388b6b`), and `0x603886bb` optionally sets `request+14 = 4` first
(`0x603886dd`).

### Important scoping result

`0x6038543d` is **not** the Art Filter chain builder. The dispatch at
`0x603816c5` (`0x3606a5`) chooses:

```asm
603816c6  MOV a2,a3
603816c7  INC4 a3             ; a3 = job+4
603816c8  MOV 22,a0
603816ca  ADD a3,a0
603816cc  MOVBU (a0),d1       ; byte at a3+22 = job+0x1a
603816ce  MOV 0x9ec2,d0
603816d4  CMP 0,d1
603816d6  BEQ 0x603816e6
603816d8  CMP 4,d1
603816da  BEQ 0x603816e6
603816dc  CALL 0x6038b4e4     ; frame/vignette family
603816e6  MOVBU (27,a3),d1    ; byte at a3+27 = job+0x1f (source +0x1b)
603816e9  CMP 0,d1
603816eb  BEQ 0x603816f5
603816ed  CALL 0x60383250     ; -> 0x6038543d, the 0xf001 family
603816f3  BRA 0x6038171e
603816f5  ...                  ; -> 0x60383247 -> 0x60384438 art chain
```

So a job either gets the `0xf001`/`0xb00..0xb05` builder or the Art Filter chain
builder, never both. Therefore the strength-selected blur/sharpen family is a
property of this job class, not of the Art Filter chain. Note the offset
convention: the byte checked here is `a3+27` with `a3 = job+4`, i.e. absolute
`job+0x1f`, which is source record `+0x1b` (the constructor copies source
`+0..31` to `job+4..35`). The writer of that byte remains unknown (see open
questions). Confidence: **proven for the dispatch, open for which user feature
sets the byte**.

## 4. Sharpness stage (probe A4.5)

### The general ISP sharpness stage

The sharpness gain helper is `0x603da842` (`0x3b9822`), called from
`0x603db163` (`0x3ba143`) inside the register packer that starts at
`0x603db121`. Its behaviour is already documented and patched by
`tools/patch_sharp_off.py`:

* reads `request+1795` (Sharpness setting) at `0x603daf60` (`0x3b9f40`), or
  `request+1795 + 4` for Flat/Log jobs at `0x603daf4c` (`0x3b9f2c`);
* index = base[class] + Sharpness, clamped 0..10;
* gain = gain-table[index] × amount / 256, capped at 255;
* base tables `0x6051b49c` / `0x6051b4a2`, gain table `0x6051b4a8`.

This helper is reached **only** from `0x603db005` (`0x3b9fe5`), and
`0x603db005` is called **only** from `0x603e02f2`, i.e. the mode-0/0x10,
sub-mode-word-high-1 runner. It is not in any mode-3 runner:

```text
0x603db005 -> 0x603db121 -> 0x603db163 -> 0x603da842   (sharpness gain)
```

### Art-specific handling inside `0x603db005`

`0x603db005` compares `*(context+52)` with specific picture-mode keys:

| Key | Filter (per ART_FILTERS.md) |
|---|---|
| `0x1010070` | code `0x70` (not in menu) |
| `0x1010074` | code `0x74` (not in menu) |
| `0x1010077` / `0x1020077` | Key Line I/II |
| `0x1010078` / `0x1020078` | Watercolor I/II |

For Key Line / Watercolor passes with pass type `0x501` (Key Line) or `0x600`
(Watercolor), the code skips the sharpness helper and writes fixed register
values (`0x3ff0000`, `0x11d0000`, `0x400000`, or `0`) instead
(`0x603db046..0x603db0ce`). Otherwise it falls through to `0x603db121`.

### Where does art sharpness come from?

Searches for readers of `request+1795` over the whole main block found only
three code sites:

* `0x603d470c` (`0x3b360c`): gathers request fields inside `0x603d4645`,
* `0x603daf4c` / `0x603daf60`: the general sharpness helper above.

`request+1795` itself is filled at `0x60381e9c`–`0x60381ea0` (`0x360e7c`) from
`byte[a3+5522]` of a per-style record. Combined with the stage composition
above, this means:

* the general Sharpness gain stage (`0x603da842`) is **not executed** for Art
  Filter passes; no mode-3 runner calls `0x603db005` or `0x603da842`;
* the only sharpen-like stage the Art Filter path contains is the high-pass
  half (indices 6–10) of the `0x603dc04a` coefficient generator, and that
  strength family is only active for pass type `0xf001` (section 3);
* for a normal Art Filter pass (`request+12 != 0xf001`) the coefficient stage
  writes the identity kernel, so it does not sharpen either.

One caveat: the gatherer `0x603d4645` is reachable transitively from the common
art body through the conditional path `0x60366a12` (`CALL 0x60366e2a`) →
`0x60366a1b` (`CALL 0x603d1dbe`) → `0x603d961c` → `0x603d4645`. So the
`request+1795` value can be copied for some art passes even though the gain
helper that consumes it is never called there. A per-filter sharpening encoded
in style data can therefore not be fully excluded.

This is consistent with the observation that art filters ignore the Contrast
setting (their tone curve is fixed per filter): their Sharpness appears to be
baked into per-filter style data rather than being user-controlled. The named
stage that turns `Sharpness` into an art look was not found. Confidence:
**proven that the sharpness gain helper is not on the art path, open for where
per-filter sharpening is encoded**.

### Per-style parameter data

The request fields used by the coefficient stage and by the sharpness helper
are copied from a per-style record `a3` in `0x60381e60..0x60381f6c`:

```asm
60381e9c  MOVBU (5522,a3),d0
60381ea0  MOVBU d0,(1795,a2)    ; Sharpness
...
60381f12  MOVBU (5531,a3),d0
60381f16  MOVBU d0,(1808,a2)
60381f1a  MOVBU (5532,a3),d0
60381f1e  MOVBU d0,(1809,a2)
...
```

The same builder also fills `request+1630/1631` (`0x60381e59`,
`0x60381e68`) which, together with `request+1810/1811`, drive the style-record
selection at `0x603d9857`:

```asm
603d987d  ADD 0x65e,d1
603d9883  MOV d1,a0
603d9885  MOVBU (a0),d1        ; request+0x65e = 1630
603d9887  CALL 0x603e406d
603d9897  ASL2 d0
603d9898  MOV 0x6053bdec,a0   ; 10-entry jump table
603d98ea  JMP (a0)
...
603d98ed  UDFU01 100,d3
603d98f0  MOV d3,a3
603d98f2  ADD 0x6053ba7c,a3   ; 100-byte style record
```

`0x603d9c26..0x603d9c2b` copies a u16 from that record's `+96` table into
`context+52`, which is what the generator later compares with 5. So the
directional blur branch is a per-style property, but the style index →
named filter mapping is not decoded.

## 5. Confirmed vs ruled out

Confirmed (proven):

* `0x603dc04a` has exactly one caller, `0x603e0029`, and no pointer xref.
* The generator runs in the mode-3 pipeline for mode words `0x3xx` (except
  exactly `0x304`) and `0x4xx`; `0x304` uses `0x603dc11b`, mode 4 uses
  `0x603dc186`.
* Strength index = signed `request+662` clamped to −5..+5, +5; tap table
  `0x6053c1dc`.
* Strength family only when `request+12 == 0xf001`; otherwise identity
  `0x6053c0f0` plus optional `request+658` transform.
* Six wrappers install `0xf001` and passes `0xb00..0xb05`; they are installed
  by `0x6038543d` under the dispatch branch taken when the byte at `job+0x1f`
  (source `+0x1b`) is nonzero.
* The general sharpness helper `0x603da842` sits in the mode-0/0x10 sub-1
  runner only; Key Line/Watercolor get art-specific bypass values in
  `0x603db005`.
* The sharpness gain helper is not called from any mode-3 stage; `request+1795`
  is only read directly at `0x603d470c`, `0x603daf4c` and `0x603daf60`.

Ruled out:

* A dedicated blur coefficient generator per named filter: the generator is a
  single shared stage; no per-filter generator exists in the art chain.
* Function-pointer dispatch to `0x603dc04a` (no absolute pointer in the whole
  image).
* The `0x304` path reaching the generator (it calls `0x603dc11b` instead).
* The Art Filter chain builder installing the `0xf001` wrappers (different
  branch of `0x603816c5`).

Inferred (not proven):

* That high-pass indices 6–10 are used as a sharpen stage in practice; they are
  only selected through `request+662` on `0xf001` passes.
* That Art Filter Sharpness is fixed per filter; the gain helper is not on the
  art path, but a use of the copied style value is not excluded.

## 6. Open questions and next probes

1. **Writer of the dispatch byte at `job+0x1f` (source `+0x1b`) and of `job+16`
   one-hot bits.**
   The picture-mode flag builder `0x6041dbd1` (`0x3fcbb1`, called from
   `0x60418b7f`) sets only one-hot bits `0x40/0x80/0x100/0x200/0x400/0x800/
   0x1000/0x2000/0x8000` plus `0x200000`; it never sets the six one-hot bits
   tested by `0x6038543d`. Next: dump every 32-bit write to `job+16` across all
   picture/job builders (start with the record copier `0x60381b01` and
   `0x60382ce2`), and trace source record fields `src+12/src+14` for the
   `job+0x1f != 0` job class.

2. **Named-filter mapping of the `0xf001` family.**
   Next: find which feature key reaches `0x60383250` (only caller chain:
   `0x603816c5` → `0x60383250` → `0x6038543d`), then read which menu setting
   produces a nonzero byte at `job+0x1f` (source `+0x1b`).

3. **Origin of `request+662`.**
   The three sibling interpolators write it at `0x603a029f` (`0x37f27f`),
   `0x603a3fc3` (`0x382fa3`) and `0x603a7d40` (`0x386d20`). They are copies of
   the same interpolation routine (`0x6039e65d`, `0x37d63d`) driven by byte
   tables starting at `0x6051525a`. Next: decode the index search at
   `0x6039e68a` (table `0x6052e3c0`) and the per-field tables
   `0x6051525a..` to recover which style level yields which strength byte;
   then confirm the request base is the same `R = job+0x2c64` used by
   `0x603887bb` (proven there).

4. **Meaning of `context+52` selector.**
   It is compared with 5 (generator), with `0x200008f` / `0x20003e8`
   (`0x603d982d`), and with art keys in `0x603db005`. It is written from a
   100-byte style record at `0x603d9c2b`. Next: map the 10-entry jump table
   `0x6053bdec` and the byte `request+0x65e` to style classes, then to named
   filters via the picture-mode key.

5. **Synthetic `0xf001` request at `0x6037f26b`.**
   This utility builds a stack request with mode 3 and type `0xf001` and calls
   `0x6038197f`; its only caller is `0x614827a6` (`0x1461786`). Next: identify
   the caller's role (it also calls `0x61478a0e` / `0x61478e84`) to see which
   feature uses the strength path there.

6. **Art-filter sharpness.**
   If a user-visible sharpness control does affect art filters, it must be
   encoded per filter, not through `request+1795`. Next: compare the per-style
   records (`0x6053ba7c + idx*100`) of two art filters that visually differ in
   sharpness, and check the `0x603de54d` coefficient-record switch
   (`0x3fd52d`) and the 100-byte register records for sharpening-like entries.

## Address map

| Runtime | File offset | Item |
|---|---:|---|
| `0x603dc04a` | `0x3bb02a` | 3×3 coefficient generator |
| `0x603e001c` | `0x3beffc` | stage runner containing the only call |
| `0x603e0029` | `0x3bf009` | `CALL 0x603dc04a` |
| `0x603e0348` | `0x3bf328` | mode-3 runner (word high 3) |
| `0x603e03ba` | `0x3bf39a` | mode-3 runner (word high 4) |
| `0x603e0366` | `0x3bf346` | mode-3 runner (`0x304`) |
| `0x603e03d2` | `0x3bf3b2` | mode-4 runner |
| `0x603d9c31` | `0x3b8c11` | stage dispatch |
| `0x6036686c` | `0x34584c` | per-pass entry |
| `0x604f458c` | `0x4d356c` | mode-byte function table |
| `0x6036696f` | `0x34594f` | common runner body |
| `0x603669ff` | `0x3459df` | call to `0x603d9c31` |
| `0x60366b48` | `0x345b28` | mode-4 runner |
| `0x60366b66` | `0x345b46` | call to `0x603d9c31` |
| `0x6038543d` | `0x36441d` | builder of the `0xf001` wrappers |
| `0x603816c5` | `0x3606a5` | chain builder dispatch |
| `0x60383250` | `0x362230` | wrapper → `0x6038543d` |
| `0x60383247` | `0x362227` | wrapper → art chain `0x60384438` |
| `0x60388f41..aa` | `0x367f21..8a` | six `0xf001` wrappers |
| `0x603db005` | `0x3b9fe5` | sharpness/register packer |
| `0x603db121` | `0x3ba101` | sharpness packing block |
| `0x603db163` | `0x3ba143` | `CALL 0x603da842` |
| `0x603da842` | `0x3b9822` | sharpness gain helper |
| `0x603daf4c` | `0x3b9f2c` | Flat/Log sharpness read |
| `0x603daf60` | `0x3b9f40` | normal sharpness read |
| `0x603dc11b` | `0x3bb0fb` | fixed-kernel writer (`0x304`) |
| `0x603dc186` | `0x3bb166` | identity-kernel writer (mode 4) |
| `0x603dbd9a` | `0x3bad7a` | row-normalizing packer |
| `0x603dbb3b` | `0x3bab1b` | 3×3 multiply-accumulate |
| `0x603dbe0d` | `0x3baded` | directional preset selector |
| `0x6053c0f0` | `0x51b0d0` | identity kernel |
| `0x6053c102` | `0x51b0e2` | fixed `0x304` kernel |
| `0x6053c114` | `0x51b0f4` | first strength kernel |
| `0x6053c1dc` | `0x51b1bc` | 11-pointer table |
| `0x6051ae16` | `0x4f9df6` | directional preset kernel |
| `0x6051b00e` | `0x4f9fee` | second-transform kernel |
| `0x6053d734` | `0x51c714` | preset id → kernel table |
| `0x60381e9c` | `0x360e7c` | request+1795 fill from style record |
| `0x603d4645` | `0x3b3625` | request gatherer (reads request+1795) |
| `0x603d961c` | `0x3b85fc` | caller of the gatherer |
| `0x6041dbd1` | `0x3fcbb1` | job+16 flag builder |
| `0x60418b7f` | `0x3f7b5f` | job source-record builder |
| `0x6039e65d` | `0x37d63d` | style parameter interpolator |
| `0x603a029f` | `0x37f27f` | write request+662 (variant 1) |
| `0x603a3fc3` | `0x382fa3` | write request+662 (variant 2) |
| `0x603a7d40` | `0x386d20` | write request+662 (variant 3) |
| `0x6037f26b` | `0x35e24b` | synthetic mode-3/`0xf001` request |
| `0x614827a6` | `0x1461786` | only caller of `0x6037f26b` |
