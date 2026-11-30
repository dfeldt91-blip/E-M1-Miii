# EXIF picture-profile trace: `PictureMode` is numeric, not a GUI string

Static trace only. No firmware rebuild and no camera work were performed for
this document. It applies to the official E-M1 Mark III 1.6 base
`OLY_E_139_1600_0000_0000.BIN` (`4f9ea315…09aac`).

## Bottom line

The EXIF picture mode is written as a **numeric TIFF `SHORT`**, tag `0x0520
PictureMode`, not as the English GUI string `Monochrome II`. The value comes
from `u16[C+0x0c8c]`, which is derived from byte `C+0x65e7` by the numeric
mapper `0x60411ebf`.

For the repurposed i-Finish slot, the validator change makes byte `C+0x65e7`
equal `5`. Key `5` is absent from the dispatch table, so the special case at
`0x60411ff1` writes `0x100` to the EXIF cell. Readers show `0x100` as
**Monochrome/Monotone**.

**There is no conservative EXIF patch that can write the literal string
`Monochrome II`.** Renaming block-1 strings `0x091`, `0x252`, `0xca9`, `0x0b0`
or `0x26a` cannot affect this numeric tag. No EXIF patch is proposed.

## 1. Numeric mapper `0x60411ebf` (file `0x3f0e9f`)

Decoded instructions:

| Runtime | File | Bytes | Meaning |
|---:|---:|---|---|
| `0x60411edb` | `0x3f0ebb` | `26 8c 0c` | `a2 = C + 0x0c8c` |
| `0x60411ee3` | `0x3f0ec3` | `24 e7 65` | `a0 = C + 0x65e7` |
| `0x60411eea` | `0x3f0eca` | `f0 44` | `d1 = byte[C+0x65e7]` |
| `0x60411eec` | `0x3f0ecc` | `a5 01` | reject `< 1` |
| `0x60411ef3` | `0x3f0ed3` | `a5 7c` | reject `> 124` |
| `0x60411efa` | `0x3f0eda` | `80 1f` | `d0 = key & 31` |
| `0x60411efe` | `0x3f0ede` | `f8 c0 03` | `d0 <<= 3` |
| `0x60411f01` | `0x3f0ee1` | `fc dd 90 6d 54 60` | table base `0x60546d90` |
| `0x60411f24` | `0x3f0f04` | `f8 20 04` | handler from `entry+4` |
| `0x60411f27` | `0x3f0f07` | `f0 f4` | jump to handler |

The table has 32 entries of 8 bytes, `struct { u16 key; u16 pad; u32 handler }`,
at `0x60546d90` (file `0x525d70`), ending at the `0x60546e90` sentinel.

Relevant rows:

| Key | Entry address | Handler | Numeric EXIF value written |
|---:|---:|---:|---:|
| `0` | `0x60546d90` | `0x60411fe3` | `0` |
| `1` | `0x60546d98` | `0x60411f29` | `1` |
| `2` | `0x60546da0` | `0x60411f32` | `2` |
| `3` | `0x60546da8` | `0x60411f34` | `3` |
| `4` | `0x60546db0` | `0x60411f3f` | `4` |
| **`5`** | — | **absent** | **special case, `0x100`** |
| `7` | `0x60546dc8` | `0x60411f4a` | `5` |
| `8` | `0x60546dd0` | `0x60411f4f` | `6` |
| `9` | `0x60546dd8` | `0x60411f54` | `7` |
| `10` | `0x60546de0` | `0x60411f59` | `8` |
| `11` | `0x60546e30` | `0x60411f63` | `9`/`10`/`11` from `C+0x6605` |
| `12` | `0x60546e38` | `0x60411fa3` | `12`/`13`/`14` from `C+0x6605` |
| `100..124` | several rows | `0x60411f5e` | `2` |

The key-7 row is `07 00 00 00 4a 1f 41 60`. Its handler is:

```text
0x60411f4a  80 05         MOV 5,d0
0x60411f4c  cc 98 00      JMP 0x60411fe4
0x60411fe4  f0 72         MOVHU d0,(a2)       ; C+0x0c8c
```

So stock key `7` writes numeric `5`. The stock GUI string for that mode is
`0x091` = `i-Enhance`, which is why `5` is associated with i-Enhance; the
important fact for this trace is the numeric value itself.

## 2. Key-5 special case (file `0x3f0fd1`)

When no table row matches, `0x60411fe3` clears `d0`, stores it, and then the
common tail re-reads the original key:

```text
0x60411fe3  00            CLR d0
0x60411fe4  f0 72         MOVHU d0,(a2)
...
0x60411fe9  5c 0c         MOV (12,SP),a0       ; C+0x65e7
0x60411feb  f0 44         MOVBU (a0),d1
0x60411fed  a5 05         CMP 5,d1
0x60411fef  c9 19         BNE 0x60412008
0x60411ff1  2d 00 01      MOV 0x100,d1
0x60411ff4  f0 76         MOVHU d1,(a2)        ; C+0x0c8c = 0x100
```

The two operand bytes of `MOV 0x100,d1` are at runtime `0x60411ff2` / file
`0x3f0fd2`. Changing them would alter the numeric EXIF value, but it would not
change the rendering pipeline and would mislabel a Monotone image as another
profile. It is rejected as unsafe.

The same special case also derives `u16[C+0x0ca4]` and `u16[C+0x0ca6]` from
`byte[C+0x65e8] + 1` and `byte[C+0x65e9] + 1`.

## 3. The numeric cell reaches TIFF tag `0x0520`

Descriptor `0x604eb254` (file `0x4ca234`):

```text
20 05 03 00 04 00 00 00 8c 0c 00 00
```

Interpretation:

* tag `0x0520` — `PictureMode`
* type `3` — TIFF `SHORT`
* count `4`
* source offset `0x0c8c`

Pointer sweeps find this descriptor in three EXIF descriptor lists:

| List address | File |
|---:|---:|
| `0x604eb778` | `0x4ca758` |
| `0x604ebf1c` | `0x4caefc` |
| `0x604ec4c0` | `0x4cb4a0` |

The EXIF writer `0x6032988c` (file `0x30886c`) emits little-endian `4949`.
The copier `0x60329f34` (file `0x308f14`) reads `u16[C+0x0c8c]` and
`u16[C+0x0c8e]` into the EXIF buffer. There is no ASCII/profile-name string
writer in this decoded path.

## 4. Source of byte `C+0x65e7`

Two snapshot builders load the numeric value from property key `0x9481`:

| Runtime | File | Instructions |
|---:|---:|---|
| `0x602c321a` | `0x2a21fa` | `MOV 0x9481,d0`; getter; store byte to `C+0x65e7` at `0x602c322f` |
| `0x6147ce11` | `0x145bdf1` | same getter; store byte to `C+0x65e7` at `0x6147ce28` |

Both substitute property `0x9d11` when the value is `6`.

The scanner `0x602c482b` (file `0x2a380b`) also resolves `0x9481` and packs its
value as `record[0]` into the 44-byte snapshot rows at `C+0x68e2` via
`0x602c493f` (file `0x2a391f`). The snapshot reader `0x60411db9` (file
`0x3f0d99`) reads that record and writes `record[0]` to `byte[C+0x65e7]` at
`0x60411e22` (file `0x3f0e02`).

### Setting ID `0x6f` → property `0x9481`

The setting-to-property table starts at `0x604e4d90` (file `0x4c3d70`) and is
indexed by `setting_id * 4`. Entry `0x6f` is at runtime `0x604e4f4c` / file
`0x4c3f2c`:

```text
81 94 00 00
```

The registry record at `0x604da7bc` (file `0x4b979c`) begins:

```text
6f 00 80 00 f4 c4 4b 60 34 e8 4a 60 80 06 40 00 00 06 00 00
```

* setting ID `0x6f`
* validator `0x604bc4f4`
* alternate GUI list `0x604ae834`
* `26` entries of 64 bytes, type `6`

The validator first entry is `0x604bc4f4` (file `0x49b4d4`):

```text
stock i-Finish:  07 00 00 00 00 00 00 00
stock Monotone:  05 00 00 00 01 00 00 00 (index 5)
v1..v8 slot 0:   05 00 00 00 01 00 00 00
```

The camera result after v1/v3 — EXIF changing from the stock value to
`Monochrome` — forces the link from validator entry 0's first u32 to property
`0x9481`. The exact instruction that copies that u32 into the property data
cell was not isolated; the RAM property pointers are populated indirectly.

## 5. Why every current build writes `Monochrome`

```text
stock i-Finish:
  validator entry 0 = 7
  -> byte[C+0x65e7] = 7
  -> table row 7 -> numeric EXIF 5

v1..v8 repurposed slot:
  validator entry 0 = 5
  -> byte[C+0x65e7] = 5
  -> no table row 5
  -> special case writes 0x100
```

The v8 camera result was reported as `Monochrome`, matching this decoded path.
It does not indicate that a literal `Monochrome II` string was written.

The English GUI strings patched to `Monochrome II` are menu/SCP resources only.
They are never read by `0x60411ebf` or by the TIFF tag writer.

## Patch options

* **No EXIF patch — recommended.** `0x100` is the correct numeric value for a
  Monotone-based pipeline. `Monochrome II` is not a defined `PictureMode`
  numeric value in the decoded table.
* **Two-byte immediate override — rejected.** `0x60411ff2` / file `0x3f0fd2`
  could write another number, e.g. `13` (`Monochrome Profile 2`), but that is
  semantically misleading and changes only the metadata label.
* **Dispatch-table insertion — rejected.** The table has no unused slot;
  repurposing an existing key would change that other mode's EXIF.
* **Decoupling `C+0x65e7` — rejected.** The property/scanner/reader code is
  shared by pipeline decisions, not just EXIF.
* **Renaming `0x0b0`/`0x26a` — disproved.** These are block-1 GUI strings; the
  EXIF path writes a number and does not consult them.
* **Monochrome Profile engine route — out of scope.** Handler `0x60411fa3`
  naturally emits `12`/`13`/`14`, but only after switching to a different
  engine and populating its preset cells. That is far larger than the current
  in-place repurpose.

## PROVEN vs INFERRED

**PROVEN:**

* The numeric mapper `0x60411ebf`, its key range check, dispatch table and
  table rows at `0x60546d90`.
* The key-7 handler writes `5`; key `5` has no row; the key-5 special case
  writes `0x100` at `0x60411ff1`.
* The EXIF descriptor tag `0x0520`, type `3`, count `4`, source `0x0c8c`, and
  the copier from `C+0x0c8c`.
* The two snapshot builders and scanner that obtain `byte[C+0x65e7]` from
  property `0x9481`; the setting map entry `0x6f → 0x9481`; the validator
  registry and stock/v1-v8 entry bytes.
* The camera-reported result that repurposed builds, including v8, show
  `Monochrome`.

**INFERRED:**

* That numeric `5` should be named `i-Enhance` in EXIF readers, inferred from
  the stock GUI string `0x091`.
* That the exact `Monochrome II` label is unavailable as a `PictureMode`
  numeric value; no such enum was found, but the camera's own reader vocabulary
  was not exhaustively enumerated.
* The exact instruction that copies validator entry 0's first u32 into the
  `0x9481` property data cell.

**UNRESOLVED:**

* Whether any unrelated EXIF branch can emit a literal profile-name string.
  None was found in the decoded `PictureMode` path, so none is used or
  proposed here.
