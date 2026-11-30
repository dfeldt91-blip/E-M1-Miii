# i-Finish → Monochrome II: additional static trace (2026-11-26)

This record adds static findings gathered after the v1/v2/v3 camera results. It
is **not** a new build and does not authorize flashing. Official firmware 1.6
only: `OLY_E_139_1600_0000_0000.BIN`, SHA-256
`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`.

Runtime addresses below use base `0x60021020`. The expanded runtime image is at
`/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/runtime_full.bin`;
a complete linear disassembly was generated at `/tmp/runtime_disasm.txt`.

## PROVEN: GUI 7 → SID 0x157 is encoded in several independent tables

The failed v2 patch changed only one occurrence (`0x157 → 0x15c`) in the
37×16 setting→SCP map at `0x611c22b8`. The same GUI/SID pairing is repeated in
other tables that were not changed by v2. This explains the observed cross-talk:
GUI 7 and stock Monotone GUI 3 both pointed at SID `0x15c`, while the other
tables still described GUI 7 as SID `0x157`.

| Table | Format | GUI 7 record | Stock Monotone record |
|---|---|---|---|
| `0x611c22b8` | 37 × 16, `{u16 sid, u16 gui, u16 f2, u16 f3, u32, u32}` | `@0x611c22b8`: `57 01 07 00 46 00 4f 00 ff ff ff ff ff ff ff ff` | `@0x611c22f8`: `5c 01 03 00 46 00 4f 00 ff ff ff ff ff ff ff ff` |
| `0x611cfbc0` | 38 × 8, `{u32 gui, u32 sid}` | `@0x611cfbc0`: `07 00 00 00 57 01 00 00` | `@0x611cfbe8`: `03 00 00 00 5c 01 00 00` |
| `0x611cea98` | 40 × 20, `{u32 gui, u32 sid, u32 gui, u32 0, u32 cb?}` | `@0x611cea98`: `07 00 00 00 57 01 00 00 07 00 00 00 00 00 00 00 00 00 00 00` | `@0x611ceafc`: `03 00 00 00 5c 01 00 00 03 00 00 00 00 00 00 00 00 00 00 00` |
| `0x611c9ef2` | packed u16 SID pairs | `57 01 58 01 5a 01 5b 01 5c 01 5d 01 …` | same list contains `5c 01` |

Other SID tables:
`0x61265b44` (`00000157 00910004 61265218`), `0x61266740`
(`00000157 612661d8`), and `0x61268874` (`00000157 00000000`). These are
static facts only; their live consumer is still being traced.

## PROVEN: snapshot/job key conversion treats GUI 7 as Art variant 2

`0x60e71b80` and the duplicate sequence at `0x60e728f3` compute a two-word
key:

```text
d0 = object(+64)
if d0 == 7: d0 = 2 else: d0 = 0
u16(out+0) = d0
u16(out+2) = object(+112)
```

Disassembly:

```text
60e71bd2  f8 00 40     MOV (64,a0),d0
60e71bd5  a0 07        CMP 7,d0
60e71bd7  c9 06        BNE 0x60e71bdd
60e71bd9  80 02        MOV 2,d0
60e71bdb  ca 03        BRA 0x60e71bde
60e71bdd  00           CLR d0
60e71bde  f0 73        MOVHU d0,(a3)
60e71be0  f8 00 70     MOV (112,a0),d0
60e71be5  f0 70        MOVHU d0,(a0)
```

The same conversion is stored as a method at `0x60e7285d`. This is consistent
with GUI 7 being an Art Filter variant (2), not ordinary Monotone (variant 0).
It is **not** yet proven that changing this conversion is safe or sufficient.

## PROVEN: label-source descriptor groups and key-2/key-7 lists remain distinct

Static bytes unchanged in official 1.6:

```text
0x611c9a26: 28 01 27 01 29 01 36 01 2a 01
            = 0x128 0x127 0x129 0x136 0x12a   (i-Finish descriptor IDs)
0x611c9a50: 7f 00 7e 00 80 00 81 00 3b 01
            = 0x7f 0x7e 0x80 0x81 0x13b       (Monotone descriptor IDs)
```

The v3 camera result proved these descriptor groups are label sources only;
copying them did not replace the live cells. Later static tracing found the
live 5-cell setting-ID path in `0x60e07b18` (see below).

## PROVEN: block-1 string allocator can hold additional `Monochrome II` strings

The v1/v3 language patcher (`tools/patch_ifinish_full_mono.py`) can rename a
string in place if the new text is no longer, otherwise allocates UTF-16LE
bytes in zero free space after the language table and rewrites the u32 pointer.

For official 1.6 English section 8:

```text
section plain offset = 0x223c00, size = 0x36c00
language table end   = 0x36a00
trailer              = 0x36a4a, trailer end = 0x36a78
```

Stock strings:

| SID | Pointer | Section offset | Text |
|---:|---|---:|---|
| `0x091` | `a402c0a2` | `0x000b42` | `i-Enhance` |
| `0x0b0` | `a402c364` | `0x000e04` | `Monochrome` |
| `0x252` | `a4030ee8` | `0x005988` | `@A015@i-Enhance` |
| `0x26a` | `a4031102` | `0x005ba2` | `Monochrome` |
| `0xca9` | `a4053abe` | `0x02855e` | `@A089@i-Enhance` |

Simulated allocation order after the three v1/v3 replacements plus `0x0b0`
and `0x26a`:

```text
sid 091 -> section 0x36a00, ptr a4061f60
sid 252 -> section 0x36a1c, ptr a4061f7c
sid ca9 -> section 0x36a90, ptr a4061ff0
sid 0b0 -> section 0x36ab8, ptr a4062018
sid 26a -> section 0x36ad4, ptr a4062034
```

So renaming `0x0b0` and/or `0x26a` to `Monochrome II` is mechanically possible
with the same proven allocator. A later trace disproved them as EXIF sources:
EXIF `PictureMode` is numeric tag `0x0520`, written from `C+0x0c8c`, and does
not consult a block-1 string. See
[EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md); no EXIF patch is
proposed.

## PROVEN: live 5-cell setting-ID tables

`0x60e07b18` reads six 8-byte tables of the form `{u32 gui, u16 setting_id}`
and writes the selected IDs into the live SCP struct at `a0+88`. The lookup key
is the value of setting `0x10` read at `0x60e07873` (`MOV 16,d0` / `CALLS`),
cached through `0x608d57a2` → `0x6081154c` and written by `0x60811f69` from
`0x60942023` (`0x602ca8c5(16)` → `0x60811f69(1,value)`). Defaults are `0xc80`.
Exact writes: `MOVHU d2,(36,a0)`, `(38,a0)`, `(40,a0)`, `(44,a0)`, `(46,a0)`,
and `MOVHU d3,(42,a0)`.

| Table | Struct field | GUI 7 | GUI 3 |
|---|---|---:|---:|
| `0x611d6500` | `+36` | `0x128` | `0x7f` |
| `0x611d6578` | `+38` | `0x127` | `0x7e` |
| `0x611d65f0` | `+40` | `0x129` | `0xc80` (no GUI-3 record) |
| `0x611d6668` | `+42` | `0x136` | `0x13b` |
| `0x611d6800` | `+44` | `0x12a` | `0x80` |
| `0x611d6830` | `+46` | `0xc80` (no GUI-7 record) | `0x81` |

Five of the six tables contain one GUI-7 record; `0x611d6830` contains only
GUI 3 (`0x81`) plus GUI `0x11`/`0xc` specials. The GUI-7 IDs are exactly the
i-Finish descriptor-cell IDs; the Monotone IDs are `0x7e, 0x7f, 0x80, 0x81,
0x13b`. The earlier mapping that put `0x611d6668` at `+44` and `0x611d6800`
at `+46` was stale.

Descriptor-group selector table `0x611bffb0` (stride `0x18`) has key `4` →
`0x611bb620` (i-Finish group +8) and key `9` → `0x611bb914` (Monotone group +8).
`0x60deaadf` scans that table and copies matching 36-byte cell descriptors into
the output struct. The exact GUI-7 → key `4`/`9` bridge inside `0x60deaadf` is
**INFERRED**, not fully decoded.

The v5 builder used the proven table contents to give GUI 7 the five Monotone
IDs without touching GUI 3. Camera testing showed this changes the **displayed
option lists** but not the effective values or the cell label/value text. See
[IFINISH_FULL_MONO_V5.md](IFINISH_FULL_MONO_V5.md).

## PROVEN: v4 parameter-list route alone was camera-disproved

Changing `0x611c1fc8` from `0x45` to `0x46` makes GUI 7 select the stock Monotone
`0x611ca080` parameter list (`0x5d6…0x5e4`), but the camera reported unchanged
SCP cells and one blank options page. That path alone is not enough. v5 restored
`0x611c1fc8` to stock; v6 reapplies it together with the v5 GUI-ID changes.

## Version field

Block 0 head/tail version words are at file offsets `0x10` and block-end
`0x1ffed0` (head is 32 bytes; block size `0x019fffc0`). v3 used `0x1e00` and
camera-displayed `1.E`; v4 used `0x1f00` / `1.F`; v5 used `0x2000` / `2.0`;
v6 used `0x2100` / displayed `2.1`. v7 used `0x2200` / displayed `2.2`.
v8 uses `0x2300` / expected `2.3`.

## PROVEN: two snapshot builders mark GUI 7 as Art variant 2

Two duplicated GUI builders contain the same conversion:

```text
0x60e71bd2  f8 00 40      MOV (64,a0),d0
0x60e71bd5  a0 07         CMP 7,d0
0x60e71bd7  c9 06         BNE 0x60e71bdd
0x60e71bd9  80 02         MOV 2,d0
0x60e71bdb  ca 03         BRA 0x60e71bde
0x60e71bdd  00            CLR d0
0x60e71bde  f0 73         MOVHU d0,(a3)

0x60e7283c  f8 00 40      MOV (64,a0),d0
0x60e7283f  a0 07         CMP 7,d0
0x60e72841  c9 06         BNE 0x60e72847
0x60e72843  80 02         MOV 2,d0
0x60e72845  ca 03         BRA 0x60e72848
0x60e72847  00            CLR d0
0x60e72848  f0 73         MOVHU d0,(a3)
```

GUI values other than 7 store variant `0`; GUI 7 stores variant `2`. v7 changed
only the two `MOV` immediates to `0`. Camera testing showed this does **not**
make Contrast or Saturation change, Gradation stayed nonfunctional, strength
values remained i-Finish sepia/blue, and stock Monotone reverted to the i-Finish
slot. The user later confirmed that changing Monochrome II SCP options changed
the original Monotone profile's options and had no independent image effect.
The variant-key route is disproved and the shared setting-ID route is
confirmed unsafe (v2-like cross-talk). v8 instead keeps the unique i-Finish
setting IDs and copies Monotone definitions onto them; its map1/defs2 records
are documented in [IFINISH_FULL_MONO_V8.md](IFINISH_FULL_MONO_V8.md). Camera
testing showed this fixes Contrast and Gradation and restores the original
i-Finish High/Standard/Low strength options; cross-talk was also checked and
stock Monotone still reverted to Monochrome II.

## PROVEN: validator compound → GUI reverse lookup

The setting `0x6f` validator entries are 64-byte compounds. The first two u32s
are `{picture-mode value, filter value}`; the GUI value list `0x604ae834` holds
one u32 per validator index.

```text
stock index 0 (i-Finish) = {7,0}, ALT[0] = 7
stock index 5 (Monotone) = {5,1}, ALT[5] = 3
```

The reverse conversion is statically decoded:

```text
0x602dc296(value, sid, variant) -> GUI value
  0x602dc380          find registry record by sid/variant
  0x602dc042          value -> validator index
    0x602dc102        count = bytes(+12) / elem(+14)
      0x602dc074      type 6: loop validator entries
        0x60024080    memcmp(elem_size bytes: query vs entry)
  return ALT[first_matching_index] from record(+8)
```

For `0x6f`, `elem_size` is 64, so the comparison uses the whole compound, not
only the pipeline value. This explains the camera results:

| Build | Index 0 | Index 5 | ALT[0], ALT[5] | Result |
|---|---|---|---|---|
| v8 | `{5,1}` | `{5,1}` | `7, 3` | stock Monotone reverts to Monochrome II |
| v9 | `{5,1}` | `{5,1}` | `3, 7` | Monochrome II reverts to Monochrome; stock stable |
| v10 | `{5,0}` | `{5,1}` | `7, 3` | camera-tested: both modes settable, stock Monochrome normal, Monochrome II B&W; Gradation/Contrast work; residuals: i-Finish strength cell and no usable color tone/filter options |
| v11 | `{5,0}` | `{5,1}` | `7, 3` | validator/ALT unchanged; v11 changes only corrected `map1` cells; built, not camera-tested |

## PROVEN: v9 and v10 byte diffs

v9 keeps every v8 byte and changes only the ALT list:

```text
0x604ae834: 07 -> 03   (index 0 GUI 7 -> GUI 3)
0x604ae848: 03 -> 07   (index 5 GUI 3 -> GUI 7)
```

v10 instead restores the stock ALT list and changes only the i-Finish filter
byte relative to v8:

```text
0x604bc4f8: 01 -> 00   (index 0 filter 1 -> 0; pipeline stays 5)
```

v11 keeps those validator/ALT bytes and corrects the off-by-one-u32 `map1`
patches in the uncompressed GUI table:

```text
0x61192f30: 0xf852 -> 0xf001   (0x127 uses stock Monotone 0x7e list)
0x61192f50: 0x9404 -> 0xf869   (0x12b restored to stock)
0x61192fa8: 0xf831 -> 0xf830   (0x136 uses stock Monotone 0x13b list)
0x61192fb0: 0xf82d -> 0xf832   (0x137 restored to stock)
```

See [IFINISH_FULL_MONO_V9.md](IFINISH_FULL_MONO_V9.md),
[IFINISH_FULL_MONO_V10.md](IFINISH_FULL_MONO_V10.md),
[IFINISH_FULL_MONO_V11.md](IFINISH_FULL_MONO_V11.md) and
[IFINISH_RESIDUAL_TRACE.md](IFINISH_RESIDUAL_TRACE.md).

## Status

The static items above are deterministic. The user camera-tested v4 (failed),
v5 (partial: option lists changed but no effect), v6 (insufficient: options had
no effect, Contrast stayed `-1`, Gradation did nothing, strength values were
still i-Finish sepia/blue), v7 (failed: variant-key change did not make
Contrast or Saturation work; strength stayed i-Finish; no image effect; stock
Monotone showed v2-like cross-talk and shared SCP storage), and v8 (partial
success but unsafe: Contrast works and its cell tracks the selected value,
Gradation works, Monochrome rows show, strength returned to High/Standard/Low,
capture/playback fine; Monochrome Color blanks and Color Filter `-2…+2` scale
are inert; original Monochrome still reverts to Monochrome II; EXIF shows
`Monochrome`). v9 adds a two-byte `0x6f` alt-list swap; it was camera-tested
with settings working and stock Monochrome behaving exactly like stock, but the
revert reversed direction to Monochrome. v10 instead keeps the i-Finish filter
at `0` so the two 64-byte compounds differ. Camera testing passed the main
criteria: both modes are independently settable, stock Monochrome is normal,
Monochrome II is B&W, and Gradation and Contrast work. Known residuals: the
i-Finish strength cell still shows and no usable color tone/filter options
appear. Restore official 1.6 before any future camera test; the user does all
flashing.
