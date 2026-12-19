# ART chain dispatch (probes A1.4 / A1.7)

Status: **dispatch algorithm proven from code and table data** on stock
firmware 1.6 (`OLY_E_139_1600_0000_0000.BIN`, sha256
`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`). Read-only analysis; nothing was patched or flashed. All addresses are
runtime; file offset = address &minus; `0x60021020`.

This refines the "Builder and dispatch" section of
[ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md): both tables are open-addressed
hash tables that compare the **full 32-bit residual** and resolve collisions by
linear probing. The low-16-bit comparison that `dispatch()` in
`tools/art_atlas.py` reports as a possibility is not what the firmware does.

## Inputs

* Field: `field = *(job+0x2c2c)`, the picture-mode key `0x01VV00MM`
  (writer `0x603807d0`, store `0x60380926`; see ART_FILTER_CHAIN.md).
* Primary table `0x6052dab0`, 32 entries of `{u32 residual, u32 handler}`.
* Secondary table `0x6052dbb0`, 16 entries.
* Probes used:

  ```text
  python3 tools/art_atlas.py --dispatch 0x01010068
  python3 tools/art_atlas.py --json /tmp/atlas.json
  ```

  The first prints `0x01010068 -> secondary 0x603845c1` with
  `r=0x00000001 idx=1 exact`.

## Algorithm

### Entry state

`(20,SP)` is a one-byte "handled" flag, cleared at `0x60384462`.

### Pre-dispatch gates (before either table)

The table lookups are only reached under the following conditions. The control
flow is proven; the meaning of the gate inputs is only partly known (see
[Open unknowns](#open-unknowns)).

* Variant-II insertion path `0x603844d3..0x6038454a` is entered when
  `d3 != 0 && (21,SP) != 0 && (22,SP) == 0`. It writes `0x60383ccb` (slot 0),
  `0x60383c69` (slot 1), `0x60383c5b` (slot 2), `0x60383cd9` (slot 3) and
  **always** sets the flag at `0x6038454a`. Control then goes to `0x60384927`, which with
  flag=1 jumps straight to the epilogue `0x60385433`: **both tables are
  skipped.**
* Otherwise the flag stays 0. At `0x60384557..0x60384573` the secondary lookup
  is entered only if `d3 == 0` and `(21,SP) != 0` and `(22,SP) != 0`; any
  failure jumps to `0x60384927` (primary check only).
  * `d3` = 0/1 result of `0x60383b2a`, which range-checks `job+0x2c2c`
    (`12..0x01020077`) and probes the 16-entry table `0x6052da30`.
  * `(21,SP)` = `0x60383aa0(job+16)`: 0 if `job+16` has any of bits
    `0x40`, `0x80`, `0x300`, `0x4000`, or if `0x60383a40(job+16) > 1`; else 1.
    In particular grain-like flags `job+16 & 0xf00 == 0x100` force 0, so
    those jobs skip the secondary table entirely.
  * `(22,SP)` = byte at `job+32`.

### Secondary lookup (`0x60384573..0x603845bf`)

1. `d1 = field`.
2. `if field < 0x01010068: miss` (`CMP 0x1010068,d1` + `BCC`, unsigned).
   `if field > 0x0102007b: miss` (`CMP 0x102007b,d1` + `BLS`).
3. `r2 = field - 0x01010067` (`ADD 0xfefeff99,d1`).
4. `slot = r2 & 15` (`AND 15,d0`; `ASL 3,d0`), base `0x6052dbb0`.
5. Probe from `slot`, wrapping at `0x6052dc30` (= base + 16*8):
   * stored residual == `r2` (full 32-bit `CMP d1,d0`) &rarr; dispatch to
     `handler = table[slot].handler` (`MOV (4,a0),a0`; `JMP (a0)`);
   * stored residual == 0 &rarr; miss;
   * else `slot = (slot+1) & 15` and repeat.

### Miss, flag and primary

`0x60384927`: if flag != 0 &rarr; epilogue `0x60385433`; else fall into the
primary check.

Secondary handlers normally end at the shared tails `0x6038489a` /
`0x60384920`, which set the flag before jumping to `0x60384927`, so a secondary
hit skips the primary table. One proven exception: `0x603847f4` can jump
directly to `0x60384927` at `0x6038480c` (flag still 0) when `job+16` is neither
grain-like (`&0xf00 == 0x100`) nor `&-16 == 0x40`, so the primary table still
runs after that secondary match.

### Primary lookup (`0x60384931..0x60384978`)

1. `d1 = field`.
2. `if field < 12: generic` (`CMP 12,d1` + `BCC`).
   `if field > 0x0102007b: generic` (`CMP 0x102007b,d1` + `BLS`).
3. `r1 = field - 11` (`ADD -11,d1`).
4. `slot = r1 & 31` (`AND 31,d0`; `ASL 3,d0`), base `0x6052dab0`.
5. Probe from `slot`, wrapping at `0x6052dbb0` (= base + 32*8, also the
   secondary base): exact 32-bit compare; zero slot &rarr; generic; else
   advance.

### Generic handler `0x60384ec7`

When the variant byte `job+21` is not 2 it appends `0x60383d99` and sets
`d3 = 1`; when it is 2 it appends `0x60384345`, `0x60383c5b`, `0x60384353`.
Execution then continues in the common tail `0x60384f10`.

## Comparison width: exact 32-bit in both tables

An earlier hypothesis held that the secondary table matches on the low 16 bits
while the primary matches the exact 32-bit residual. The code and the table
data do not support that: **both tables compare the full 32-bit residual.**

Evidence:

1. **Code.** `CMP d1,d0` (`a4`) at `0x603845a3` / `0x603845ba` (secondary) and
   `0x6038495c` / `0x60384973` (primary). `d1` holds the unmasked residual; the
   only masks (`AND 15` / `AND 31`) are applied to a copy in `d0` to form the
   index. On MN103, `CMP Dm,Dn` is a 32-bit register compare.
2. **Secondary table layout.** Entries that differ only in the high halfword
   sit at consecutive probe positions of the same hash start: `1` / `0x10001`
   at slots 1/2 (hash 1), `6` / `0x10006` at 6/7 (hash 6), `0x10` / `0x10010` at
   0/3 (hash 0), `0x14` / `0x10014` at 4/9 (hash 4). Under a low-16 compare the
   second entry of each pair would be unreachable dead storage. The pair
   `0x14` &rarr; `0x603848a2` and `0x10014` &rarr; `0x603848dd` even has two
   different handlers, so a low-16 match could never select the second one.
3. **Primary table layout.** Same pattern (`0x0101005d`/`0x0102005d`,
   `0x0101005f`/`0x0102005f`, `0x01010062`/`0x01020062`, ..., and
   `0x01010070` &rarr; `0x60384d71` vs `0x01020070` &rarr; `0x60384d7f`).
4. **Consequence.** `0x0102007b` (Bleach Bypass II) dispatches to `0x603848dd`
   (probe 4&rarr;9), not to `0x603848a2` at slot 4.

The low-16 idea survives only because most low-16 collisions in the secondary
table were given the same handler (`1`/`0x10001`, `6`/`0x10006`,
`0x10`/`0x10010`); it fails for `0x14`/`0x10014`.

## Table contents

Secondary `0x6052dbb0` (16 entries; zero slots terminate the probe):

| Slot | Residual | Handler |
|---:|---|---|
| 0 | `0x00000010` | `0x603847f4` |
| 1 | `0x00000001` | `0x603845c1` |
| 2 | `0x00010001` | `0x603845c1` |
| 3 | `0x00010010` | `0x603847f4` |
| 4 | `0x00000014` | `0x603848a2` |
| 5 | `0x00000005` | `0x603847bc` |
| 6 | `0x00000006` | `0x6038468e` |
| 7 | `0x00010006` | `0x6038468e` |
| 8 | `0x00000008` | `0x60384858` |
| 9 | `0x00010014` | `0x603848dd` |
| 10 | `0x00000000` (zero) | `0x60384927` (miss) |
| 11 | `0x00000000` (zero) | `0x60384927` (miss) |
| 12 | `0x00000000` (zero) | `0x60384927` (miss) |
| 13 | `0x00000000` (zero) | `0x60384927` (miss) |
| 14 | `0x0000000e` | `0x60384858` |
| 15 | `0x0000000f` | `0x6038472e` |

Primary `0x6052dab0` (32 entries; zero slots terminate the probe):

| Slot | Residual | Handler |
|---:|---|---|
| 0 | `0x0102005f` | `0x60384a38` |
| 1 | `0x01010061` | `0x60384b6d` |
| 2 | `0x01010062` | `0x60384abc` |
| 3 | `0x01020062` | `0x60384abc` |
| 4 | `0x01010064` | `0x60384cc4` |
| 5 | `0x00000001` | `0x60384cee` |
| 6 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 7 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 8 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 9 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 10 | `0x0101006a` | `0x60384cc4` |
| 11 | `0x0101006b` | `0x60384b1c` |
| 12 | `0x0101006c` | `0x60384ba2` |
| 13 | `0x0102006c` | `0x60384ba2` |
| 14 | `0x0101006d` | `0x60384c53` |
| 15 | `0x0102006d` | `0x60384c53` |
| 16 | `0x0101006e` | `0x60384d63` |
| 17 | `0x0102006e` | `0x60384d63` |
| 18 | `0x01010070` | `0x60384d71` |
| 19 | `0x01020070` | `0x60384d7f` |
| 20 | `0x01010071` | `0x60384e05` |
| 21 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 22 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 23 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 24 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 25 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 26 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 27 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 28 | `0x00000000` (zero) | `0x60384ec7` (generic) |
| 29 | `0x0101005d` | `0x6038497a` |
| 30 | `0x0102005d` | `0x6038497a` |
| 31 | `0x0101005f` | `0x60384a38` |

## Occupancy and adding entries

* Secondary: **12 of 16** slots populated, **4 zero** (slots 10-13).
* Primary: **20 of 32** slots populated, **12 zero** (slots 6-9, 21-28).
* Every populated entry is reachable from its own hash start
  (`residual & 15` / `& 31`) under stop-at-zero probing; there are no orphaned
  entries.
* The probe bounds are immediate addresses in the compare instructions, not
  values read from `0x6052dc30`: `CMP 0x6052dc30,a0` wraps the secondary probe,
  `CMP 0x6052dbb0,a0` wraps the primary probe. The bytes at `0x6052dc30` are
  the grain sign table - an unrelated use of the same address.
* New entries can be added **without relocating either table**, provided each
  entry is placed at the first zero slot on its probe path and at least one
  zero remains in the table afterwards (the zero check is what terminates
  misses). First free slot per hash:
  * secondary: hash 0-10, 14, 15 &rarr; slot 10; 11 &rarr; 11; 12 &rarr; 12;
    13 &rarr; 13.
  * primary: hash 0-6, 29-31 &rarr; 6; 7 &rarr; 7; 8 &rarr; 8; 9 &rarr; 9;
    10-21 &rarr; 21; 22 &rarr; 22; ...; 28 &rarr; 28.

  After one insertion the next free slot shifts; the same rule applies.
* A new secondary entry shadows the primary entry for the same key, because
  the secondary table is consulted first.

## Sweep

Conventions: `start&rarr;slot / residual / exact` = matched after probing;
`start / residual / miss` = start slot and residual, no match (the probe stops
at the first zero slot); `range` = rejected by that table's range check;
`(shadowed)` = the primary lookup result that would apply only if the secondary
handler did not set the flag (or bailed out, as `0x603847f4` can). Indices are
decimal slots; `(S)` / `(P)` mark the final handler as secondary / primary.
The sweep assumes the pre-dispatch gates pass; the `dispatch()` model ignores
them as well.

### Menu keys (16 codes &times; 3 variants)

| Key | Filter | Secondary slot / residual / match | Primary slot / residual / match | Final handler |
|---|---|---|---|---|
| `0x01010064` | Pop Art I | range | `25 / 0x01010059 / miss` | `0x60384ec7` (generic) |
| `0x01020064` | Pop Art II | `13 / 0x0000fffd / miss` | `25 / 0x01020059 / miss` | `0x60384ec7` (generic) |
| `0x01030064` | Pop Art III | range | range | `0x60384ec7` (generic) |
| `0x01010065` | Soft Focus | range | `26 / 0x0101005a / miss` | `0x60384ec7` (generic) |
| `0x01020065` | Soft Focus | `14 / 0x0000fffe / miss` | `26 / 0x0102005a / miss` | `0x60384ec7` (generic) |
| `0x01030065` | Soft Focus | range | range | `0x60384ec7` (generic) |
| `0x01010066` | Pale & Light Color I | range | `27 / 0x0101005b / miss` | `0x60384ec7` (generic) |
| `0x01020066` | Pale & Light Color II | `15 / 0x0000ffff / miss` | `27 / 0x0102005b / miss` | `0x60384ec7` (generic) |
| `0x01030066` | Pale & Light Color III | range | range | `0x60384ec7` (generic) |
| `0x01010067` | Light Tone | range | `28 / 0x0101005c / miss` | `0x60384ec7` (generic) |
| `0x01020067` | Light Tone | `0 / 0x00010000 / miss` | `28 / 0x0102005c / miss` | `0x60384ec7` (generic) |
| `0x01030067` | Light Tone | range | range | `0x60384ec7` (generic) |
| `0x01010068` | Grainy Film I | `1 / 0x00000001 / exact` | `29 / 0x0101005d / exact` (shadowed) | `0x603845c1` (S) |
| `0x01020068` | Grainy Film II | `1&rarr;2 / 0x00010001 / exact` | `29&rarr;30 / 0x0102005d / exact` (shadowed) | `0x603845c1` (S) |
| `0x01030068` | Grainy Film III | range | range | `0x60384ec7` (generic) |
| `0x01010069` | Pin Hole I | `2 / 0x00000002 / miss` | `30 / 0x0101005e / miss` | `0x60384ec7` (generic) |
| `0x01020069` | Pin Hole II | `2 / 0x00010002 / miss` | `30 / 0x0102005e / miss` | `0x60384ec7` (generic) |
| `0x01030069` | Pin Hole III | range | range | `0x60384ec7` (generic) |
| `0x0101006a` | Diorama I | `3 / 0x00000003 / miss` | `31 / 0x0101005f / exact` | `0x60384a38` (P) |
| `0x0102006a` | Diorama II | `3 / 0x00010003 / miss` | `31&rarr;0 / 0x0102005f / exact` | `0x60384a38` (P) |
| `0x0103006a` | Diorama III | range | range | `0x60384ec7` (generic) |
| `0x0101006b` | Cross Process I | `4 / 0x00000004 / miss` | `0 / 0x01010060 / miss` | `0x60384ec7` (generic) |
| `0x0102006b` | Cross Process II | `4 / 0x00010004 / miss` | `0 / 0x01020060 / miss` | `0x60384ec7` (generic) |
| `0x0103006b` | Cross Process III | range | range | `0x60384ec7` (generic) |
| `0x0101006c` | Gentle Sepia | `5 / 0x00000005 / exact` | `1 / 0x01010061 / exact` (shadowed) | `0x603847bc` (S) |
| `0x0102006c` | Gentle Sepia | `5 / 0x00010005 / miss` | `1 / 0x01020061 / miss` | `0x60384ec7` (generic) |
| `0x0103006c` | Gentle Sepia | range | range | `0x60384ec7` (generic) |
| `0x0101006d` | Dramatic Tone I | `6 / 0x00000006 / exact` | `2 / 0x01010062 / exact` (shadowed) | `0x6038468e` (S) |
| `0x0102006d` | Dramatic Tone II | `6&rarr;7 / 0x00010006 / exact` | `2&rarr;3 / 0x01020062 / exact` (shadowed) | `0x6038468e` (S) |
| `0x0103006d` | Dramatic Tone III | range | range | `0x60384ec7` (generic) |
| `0x01010077` | Key Line I | `0 / 0x00000010 / exact` | `12 / 0x0101006c / exact` (shadowed) | `0x603847f4` (S) |
| `0x01020077` | Key Line II | `0&rarr;3 / 0x00010010 / exact` | `12&rarr;13 / 0x0102006c / exact` (shadowed) | `0x603847f4` (S) |
| `0x01030077` | Key Line III | range | range | `0x60384ec7` (generic) |
| `0x01010078` | Watercolor I | `1 / 0x00000011 / miss` | `13&rarr;14 / 0x0101006d / exact` | `0x60384c53` (P) |
| `0x01020078` | Watercolor II | `1 / 0x00010011 / miss` | `13&rarr;15 / 0x0102006d / exact` | `0x60384c53` (P) |
| `0x01030078` | Watercolor III | range | range | `0x60384ec7` (generic) |
| `0x01010079` | Vintage I | `2 / 0x00000012 / miss` | `14&rarr;16 / 0x0101006e / exact` | `0x60384d63` (P) |
| `0x01020079` | Vintage II | `2 / 0x00010012 / miss` | `14&rarr;17 / 0x0102006e / exact` | `0x60384d63` (P) |
| `0x01030079` | Vintage III | range | range | `0x60384ec7` (generic) |
| `0x0101007a` | Partial Color I | `3 / 0x00000013 / miss` | `15 / 0x0101006f / miss` | `0x60384ec7` (generic) |
| `0x0102007a` | Partial Color II | `3 / 0x00010013 / miss` | `15 / 0x0102006f / miss` | `0x60384ec7` (generic) |
| `0x0103007a` | Partial Color III | range | range | `0x60384ec7` (generic) |
| `0x0101007b` | Bleach Bypass I | `4 / 0x00000014 / exact` | `16&rarr;18 / 0x01010070 / exact` (shadowed) | `0x603848a2` (S) |
| `0x0102007b` | Bleach Bypass II | `4&rarr;9 / 0x00010014 / exact` | `16&rarr;19 / 0x01020070 / exact` (shadowed) | `0x603848dd` (S) |
| `0x0103007b` | Bleach Bypass III | range | range | `0x60384ec7` (generic) |
| `0x0101007c` | Instant Film | `5 / 0x00000015 / miss` | `17&rarr;20 / 0x01010071 / exact` | `0x60384e05` (P) |
| `0x0102007c` | Instant Film | range | range | `0x60384ec7` (generic) |
| `0x0103007c` | Instant Film | range | range | `0x60384ec7` (generic) |

### Hidden keys (0x59-0x63, 0x6e-0x76 &times; 3 variants)

| Key | Code | Secondary slot / residual / match | Primary slot / residual / match | Final handler |
|---|---|---|---|---|
| `0x01010059` | hidden `0x59` | range | `14 / 0x0101004e / miss` | `0x60384ec7` (generic) |
| `0x01020059` | hidden `0x59` | `2 / 0x0000fff2 / miss` | `14 / 0x0102004e / miss` | `0x60384ec7` (generic) |
| `0x01030059` | hidden `0x59` | range | range | `0x60384ec7` (generic) |
| `0x0101005a` | hidden `0x5a` | range | `15 / 0x0101004f / miss` | `0x60384ec7` (generic) |
| `0x0102005a` | hidden `0x5a` | `3 / 0x0000fff3 / miss` | `15 / 0x0102004f / miss` | `0x60384ec7` (generic) |
| `0x0103005a` | hidden `0x5a` | range | range | `0x60384ec7` (generic) |
| `0x0101005b` | hidden `0x5b` | range | `16 / 0x01010050 / miss` | `0x60384ec7` (generic) |
| `0x0102005b` | hidden `0x5b` | `4 / 0x0000fff4 / miss` | `16 / 0x01020050 / miss` | `0x60384ec7` (generic) |
| `0x0103005b` | hidden `0x5b` | range | range | `0x60384ec7` (generic) |
| `0x0101005c` | hidden `0x5c` | range | `17 / 0x01010051 / miss` | `0x60384ec7` (generic) |
| `0x0102005c` | hidden `0x5c` | `5 / 0x0000fff5 / miss` | `17 / 0x01020051 / miss` | `0x60384ec7` (generic) |
| `0x0103005c` | hidden `0x5c` | range | range | `0x60384ec7` (generic) |
| `0x0101005d` | hidden `0x5d` | range | `18 / 0x01010052 / miss` | `0x60384ec7` (generic) |
| `0x0102005d` | hidden `0x5d` | `6 / 0x0000fff6 / miss` | `18 / 0x01020052 / miss` | `0x60384ec7` (generic) |
| `0x0103005d` | hidden `0x5d` | range | range | `0x60384ec7` (generic) |
| `0x0101005e` | hidden `0x5e` | range | `19 / 0x01010053 / miss` | `0x60384ec7` (generic) |
| `0x0102005e` | hidden `0x5e` | `7 / 0x0000fff7 / miss` | `19 / 0x01020053 / miss` | `0x60384ec7` (generic) |
| `0x0103005e` | hidden `0x5e` | range | range | `0x60384ec7` (generic) |
| `0x0101005f` | hidden `0x5f` | range | `20 / 0x01010054 / miss` | `0x60384ec7` (generic) |
| `0x0102005f` | hidden `0x5f` | `8 / 0x0000fff8 / miss` | `20 / 0x01020054 / miss` | `0x60384ec7` (generic) |
| `0x0103005f` | hidden `0x5f` | range | range | `0x60384ec7` (generic) |
| `0x01010060` | hidden `0x60` | range | `21 / 0x01010055 / miss` | `0x60384ec7` (generic) |
| `0x01020060` | hidden `0x60` | `9 / 0x0000fff9 / miss` | `21 / 0x01020055 / miss` | `0x60384ec7` (generic) |
| `0x01030060` | hidden `0x60` | range | range | `0x60384ec7` (generic) |
| `0x01010061` | hidden `0x61` | range | `22 / 0x01010056 / miss` | `0x60384ec7` (generic) |
| `0x01020061` | hidden `0x61` | `10 / 0x0000fffa / miss` | `22 / 0x01020056 / miss` | `0x60384ec7` (generic) |
| `0x01030061` | hidden `0x61` | range | range | `0x60384ec7` (generic) |
| `0x01010062` | hidden `0x62` | range | `23 / 0x01010057 / miss` | `0x60384ec7` (generic) |
| `0x01020062` | hidden `0x62` | `11 / 0x0000fffb / miss` | `23 / 0x01020057 / miss` | `0x60384ec7` (generic) |
| `0x01030062` | hidden `0x62` | range | range | `0x60384ec7` (generic) |
| `0x01010063` | hidden `0x63` | range | `24 / 0x01010058 / miss` | `0x60384ec7` (generic) |
| `0x01020063` | hidden `0x63` | `12 / 0x0000fffc / miss` | `24 / 0x01020058 / miss` | `0x60384ec7` (generic) |
| `0x01030063` | hidden `0x63` | range | range | `0x60384ec7` (generic) |
| `0x0101006e` | hidden `0x6e` | `7 / 0x00000007 / miss` | `3 / 0x01010063 / miss` | `0x60384ec7` (generic) |
| `0x0102006e` | hidden `0x6e` | `7 / 0x00010007 / miss` | `3 / 0x01020063 / miss` | `0x60384ec7` (generic) |
| `0x0103006e` | hidden `0x6e` | range | range | `0x60384ec7` (generic) |
| `0x0101006f` | hidden `0x6f` | `8 / 0x00000008 / exact` | `4 / 0x01010064 / exact` (shadowed) | `0x60384858` (S) |
| `0x0102006f` | hidden `0x6f` | `8 / 0x00010008 / miss` | `4 / 0x01020064 / miss` | `0x60384ec7` (generic) |
| `0x0103006f` | hidden `0x6f` | range | range | `0x60384ec7` (generic) |
| `0x01010070` | hidden `0x70` | `9 / 0x00000009 / miss` | `5 / 0x01010065 / miss` | `0x60384ec7` (generic) |
| `0x01020070` | hidden `0x70` | `9 / 0x00010009 / miss` | `5 / 0x01020065 / miss` | `0x60384ec7` (generic) |
| `0x01030070` | hidden `0x70` | range | range | `0x60384ec7` (generic) |
| `0x01010071` | hidden `0x71` | `10 / 0x0000000a / miss` | `6 / 0x01010066 / miss` | `0x60384ec7` (generic) |
| `0x01020071` | hidden `0x71` | `10 / 0x0001000a / miss` | `6 / 0x01020066 / miss` | `0x60384ec7` (generic) |
| `0x01030071` | hidden `0x71` | range | range | `0x60384ec7` (generic) |
| `0x01010072` | hidden `0x72` | `11 / 0x0000000b / miss` | `7 / 0x01010067 / miss` | `0x60384ec7` (generic) |
| `0x01020072` | hidden `0x72` | `11 / 0x0001000b / miss` | `7 / 0x01020067 / miss` | `0x60384ec7` (generic) |
| `0x01030072` | hidden `0x72` | range | range | `0x60384ec7` (generic) |
| `0x01010073` | hidden `0x73` | `12 / 0x0000000c / miss` | `8 / 0x01010068 / miss` | `0x60384ec7` (generic) |
| `0x01020073` | hidden `0x73` | `12 / 0x0001000c / miss` | `8 / 0x01020068 / miss` | `0x60384ec7` (generic) |
| `0x01030073` | hidden `0x73` | range | range | `0x60384ec7` (generic) |
| `0x01010074` | hidden `0x74` | `13 / 0x0000000d / miss` | `9 / 0x01010069 / miss` | `0x60384ec7` (generic) |
| `0x01020074` | hidden `0x74` | `13 / 0x0001000d / miss` | `9 / 0x01020069 / miss` | `0x60384ec7` (generic) |
| `0x01030074` | hidden `0x74` | range | range | `0x60384ec7` (generic) |
| `0x01010075` | hidden `0x75` | `14 / 0x0000000e / exact` | `10 / 0x0101006a / exact` (shadowed) | `0x60384858` (S) |
| `0x01020075` | hidden `0x75` | `14 / 0x0001000e / miss` | `10 / 0x0102006a / miss` | `0x60384ec7` (generic) |
| `0x01030075` | hidden `0x75` | range | range | `0x60384ec7` (generic) |
| `0x01010076` | hidden `0x76` | `15 / 0x0000000f / exact` | `11 / 0x0101006b / exact` (shadowed) | `0x6038472e` (S) |
| `0x01020076` | hidden `0x76` | `15 / 0x0001000f / miss` | `11 / 0x0102006b / miss` | `0x60384ec7` (generic) |
| `0x01030076` | hidden `0x76` | range | range | `0x60384ec7` (generic) |

Totals over the 108 swept keys: **12 secondary hits** (9 menu, 3 hidden: `0x0101006f`,
`0x01010075`, `0x01010076`), **7 primary hits** (menu only), **89 generic**.

## Keys rejected by both range checks

37 of the 108 swept keys: every variant-3 key (36 = 16 menu codes + 20 hidden
codes) plus `0x0102007c` (Instant Film II, above `0x0102007b`). Variant-1 codes
below `0x68` (menu `0x64-0x67`, hidden `0x59-0x63`) are rejected by the
secondary range only and still reach the primary table.

## Model vs hardware: `dispatch()` differences

Comparing the stored atlas dispatch with the exact 32-bit + probe model for all
108 keys gives 10 differences: 5 low-16 false positives and 5 probe hits that
the single-slot model misses.

| Key | `dispatch()` says | Exact model |
|---|---|---|
| Gentle Sepia II `0x0102006c` | `secondary` `0x603847bc` | `generic` `0x60384ec7` |
| Watercolor I `0x01010078` | `generic` `0x60384ec7` | `primary` `0x60384c53` |
| Watercolor II `0x01020078` | `generic` `0x60384ec7` | `primary` `0x60384c53` |
| Vintage I `0x01010079` | `generic` `0x60384ec7` | `primary` `0x60384d63` |
| Vintage II `0x01020079` | `generic` `0x60384ec7` | `primary` `0x60384d63` |
| Bleach Bypass II `0x0102007b` | `secondary` `0x603848a2` | `secondary` `0x603848dd` |
| Instant Film I `0x0101007c` | `generic` `0x60384ec7` | `primary` `0x60384e05` |
| hidden `0x6f` `0x0102006f` | `secondary` `0x60384858` | `generic` `0x60384ec7` |
| hidden `0x75` `0x01020075` | `secondary` `0x60384858` | `generic` `0x60384ec7` |
| hidden `0x76` `0x01020076` | `secondary` `0x6038472e` | `generic` `0x60384ec7` |

The probe hits (`Watercolor I/II`, `Vintage I/II`, `Instant Film I`) are the
clearest proof of the probing loop: their entries are only reachable after
walking past occupied slots.

## Open unknowns

* **Gate semantics.** What `d3` (0/1 from `0x60383b2a` over `0x6052da30`),
  `(21,SP)` (from `job+16`) and `(22,SP)` (`job+32`) mean for a real picture
  mode, and which camera keys actually pass them. The sweep documents the
  table result, not the gate result.
* **Variant-II pre-dispatch path.** When `job+25 == 2` and `job+0x2c38` /
  `0x60383acb` select it, both tables are bypassed entirely. How the key's
  variant `VV` relates to the sibling byte at source `+21` / `job+25` is not
  proven.
* **`0x603847f4` exception.** It can fall through to the primary check after a
  secondary match; whether that combination occurs on a camera is unknown.
* **Loop-counter behaviour if a table ever fills.** `SETLB` / `LNE` bound the
  probe loop, but both tables contain zero slots today, so termination is
  guaranteed by the zero check. Filling the last zero slot should be avoided.
* **Duplicate low-16 pairs.** Most pairs share a handler on purpose, but
  `0x14`/`0x10014` do not; why is not decoded.
* Handler internals and downstream modules are out of scope here; see
  [ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md) and
  [ART_FILTER_KERNELS.md](ART_FILTER_KERNELS.md).
