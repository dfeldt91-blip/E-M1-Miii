# ART chain composition: multi-effect limits and per-effect toggles

Can several ART effect parameters run on one image at once (grain AND blur,
grain AND frame, toning AND grain)? What are the limits? And can each effect
get its own SCP toggle cell? This document answers from the stock chain
tables, a static disassembly of the E-M1 Mark III 1.6 main block and direct
function calls in OM-Emu (E139). Nothing was flashed or patched.

All addresses are runtime; file offset = address − `0x60021020`, notation
address = `0x50000000` + file offset. Firmware: stock
`OLY_E_139_1600_0000_0000.BIN`. Lab: `~/om-emu`, model E139.

Status: **composition mechanics and capacity proven in the lab; the
combination verdicts are structural (pass/descriptor/slot ownership), not
visual.** The E139 image pipeline in OM-Emu is a stand-in, so the lab says
nothing about how a combination looks.

## 1. Method

* Baseline multi-family chains: [ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md),
  [ART_MODULE_CATALOG.md](ART_MODULE_CATALOG.md),
  [ART_FILTER_KERNELS.md](ART_FILTER_KERNELS.md).
* Static disassembly of the main block (`python3 tools/disasm.py BLOCK ADDR
  COUNT` and `mn10300-elf-objdump` on the extracted range).
* OM-Emu scripted sessions with `call:@FILE` requests: a synthetic job in
  scratch or in DRAM, then real calls into the builder, installer, consumer
  and modules. Requests set job fields with `mem`, run with `regs`, and read
  memory back after the call.
* Scratch scripts lived in `/tmp`; only this file was added to the repo.

Example probe (a call request file with `fn`, `regs`, `mem`, `read`, `limit`):

```sh
node emu/bin/session.mjs --model E139 wait:1500 \
  'call:@/tmp/artchain/build_grainy.json'
```

The consumer probes enter `0x60381146` at `0x603811a8` with `sp` in the
call's scratch, `frame: [0xf0, 32]`, and `regs` `d2 = job`, `d3 = 0xffff`,
`a2 = job+0x2ae8`, `a3 = job+0x2c30`, so the module loop runs without the
job's RTOS task state.

The consumer `0x60381146` is the place where a chain actually runs, so it is
the measuring point: it calls slot word 0 in order and stops on a null slot,
on a nonzero module status or at its own 16-slot bound.

## 2. How a chain is executed (mechanics)

* Slot array base `job+0x2ae8`, stride 12 bytes, word 0 = module entry
  (proven: `0x60384440`, `0x60381169`, `0x603811ae`).
* **Builder count** is `u16[job+0x2c32]`: written by the Art builder epilogue
  at `0x60385436` and by the frame installer at `0x6038b6bb`.
* **Consumer cursor** is `u16[job+0x2c30]`: read at `0x6038114d` and
  incremented after each module. The consumer never reads `0x2c32`; a chain
  ends because the next slot word 0 is zero or the cursor reaches 16, not
  because the count says so. A composer must therefore null-terminate its
  slot array.
* Handshake words: `0x2c34` (last module status) and `0x2c36` (busy/pending).
  The consumer calls a firmware service (`0x60381a7a` -> `0x60350505`) before
  each module; in the lab that service sets `0x2c36 = 1`, so the consumer
  normally runs **one module per invocation** and returns `0x9e01`. The
  camera's outer loop re-enters it. Modules also write `0x2c36` at many sites,
  so some can release the handshake and let several modules run in one
  invocation (inferred from the write sites, not yet proven for a named
  module).
* **Hard bound 16**: `0x603811aa CMP 16,d0 / BGE` returns before slot 16 even
  when it exists. Lab: 27 runnable slots, cursor advanced 1,2,...,16 and then
  stayed 16 forever.
* **Physical bound 27**: slot 27 sits at `job+0x2c2c`, i.e. on top of the
  dispatch key (`0x2c2c`), the cursor (`0x2c30`), the count (`0x2c32`) and the
  handshake (`0x2c34/0x2c36`). Lab: writing a slot at index 27 changed the key
  to `0xdeadbeef` and the control words to `0xbbbbaaaa` / `0xccccdddd`.
* **Descriptor table**: 48 records of 88 bytes at `job+0x19c0`, ID at
  record+76, searched by `0x6037db33` (`CMP 48` loop). This is the worker /
  resource namespace shared by every effect.
* **Type-7 record search**: `0x603830c6` (appended as the chain's last module
  by `0x60381734..0x60381753`) searches only the first five 56-byte records at
  `job+0x1294` for a record with type byte 7 and bit 1 of `(u16[+42]>>3)`.
  None found -> returns `0x9ed1` (lab-proven). So a chain can use at most five
  distinct such records.
* End-marker fixup: if the last slot is `0x60384353`, the epilogue appends
  `0x603843b0` and increments the count (`0x6038541d..0x60385432`). If the
  count was already 16, the end marker lands at slot 16 - outside the
  consumer's bound - an inferred hazard from two proven facts.

## 3. Baseline: stock filters already run several effect families

"Family" here is the module set identified by its pass IDs (section 5).
Stock chains are not single-effect: every Art Filter is a small pipeline, and
several mix families.

| Filter | Handler | Modules (family) | Families |
|---|---|---|---|
| Grainy Film I/II | `0x603845c1` | grain init A/B, grain layer `0x1010`, grain dispatcher, grain continuation, grain finalizer | grain (multi-pass) |
| Dramatic Tone I/II | `0x6038468e`, `0x60384abc` | `0x400` staging, `0x401` main; v2 adds grain dispatcher | local contrast + grain |
| Diorama I/II | `0x60384a38` | Diorama setup (`0x302`), grain dispatcher, secondary dispatcher `0x60384353`, Diorama companion (`0x1070`), grain wrapper `0x305` | Diorama setup + grain |
| Gentle Sepia | `0x603847bc` | toning `0x200`/`0x201`, optional grain dispatcher, `0x201` finisher | toning + grain |
| Key Line I/II | `0x603847f4` | staging `0x500`, fill `0x503`, patch `0x505` (full path also `0x501`/`0x502`/`0x504`) | Key Line (multi-pass) |
| Watercolor I/II | `0x60384c53` | `0x600`, `0x601`, `0x602`, texture `0x10b0`; `0x60383d99` also loaded | Watercolor + grain wrapper |
| Instant Film | `0x60384e05` | texture `0x10b0`, `0xb00`-`0xb04` finalizer, extra pass, setup `0x1000`, grain wrapper | texture + Instant Film + setup + grain |
| Bleach Bypass I | `0x603848a2` | `0xa00`/`0xa01`/`0xa02` installer | bleach (multi-pass) |
| Bleach Bypass II | `0x603848dd` | bleach modules, `0x304` setup `0x60387254` | bleach + setup |
| Vintage I/II | `0x60384d63` | vintage final | single |
| Generic v2 | `0x60384ec7` | grain wrapper `0x60383d99`, tail flag modules | grain + tail |

So multi-effect chains are the norm; the question is only how many modules
fit and whether their resources collide.

## 4. Capacity (measured)

| Bound | Value | Evidence |
|---|---:|---|
| Modules the consumer will run per job | **16** | `0x603811aa`; lab cursor saturated at 16 with 27 valid slots |
| Slots before the control fields | **27** (indices 0-26) | slot 27 = `job+0x2c2c`; lab write clobbered key/cursor/count |
| Builder count | `u16[job+0x2c32]` | `0x60385436`, `0x6038b6bb` |
| Consumer cursor | `u16[job+0x2c30]` | `0x6038114d` |
| Descriptor / worker IDs | **48** records | `0x6037db33` `CMP 48` |
| Type-7 records usable | **5** | `0x603830c6`; lab returned `0x9ed1` with no match in the first five |
| Modules per consumer invocation | 1 (normally) | `0x2c36` handshake; lab cursor +1 per call |

The builder itself only produces short chains. With a zeroed synthetic job,
Grainy, Key Line, Watercolor and Instant all build the same 2-slot prologue
(`0x6038441d` + `0x60383c69`); the handler chains need real job fields. The
longest documented stock handler (Instant Film, up to ~10 modules) plus the
2-slot prologue and the appended `0x603830c6` reaches ~13, already close to
16. Three stacked families will exceed 16 unless modules are shared or
dropped.

## 5. Families, modules and descriptor IDs

Descriptor IDs below were measured in the lab by tracing `0x6037db33`'s
`d0` at entry while each module ran. They are the shared namespace; two
modules asking for the same ID get the same record. A module can request
several IDs and takes different branches by job state, so these are one
run's values and may differ from the catalog's assignment (e.g. Key Line
fill measured `0x1050` where the catalog names `0x1052`).

| Family | Pass IDs | Module set (catalog) | Descriptor IDs measured in the lab |
|---|---|---|---|
| Grain (GR) | `0x2000` path | `0x603839fd`, `0x60383a1f`, `0x60383c5b`, `0x60383d99`, `0x60388169`, `0x60388295`, `0x603884e2`, `0x60388384` | `0x1010` (`0x603884e2`) |
| Toning (TON) | `0x200`, `0x201` | `0x60386442`, `0x6038655b`, `0x603866da` | `0x1030` (`0x6038655b`, `0x603866da`) |
| Local contrast (LC) | `0x400`, `0x401` | `0x6038621c`, `0x60386283`, `0x6038639c` | `0x1000002` (documented ID; not seen via `0x6037db33` in the zeroed job) |
| Key Line (KL) | `0x500`-`0x505` | `0x603867f7`, `0x6038685b`, `0x6038696b`, `0x60386a81`, `0x60386bab`, `0x60386d06`, `0x60386d77`, `0x60386e97` | `0x1050` (`0x60386a81`), `0x1051`+`0x1052` (`0x60386bab`), `0x1052` (`0x60386e97`) |
| Watercolor (WC) | `0x600`-`0x602` | `0x60387606`, `0x60387716`, `0x6038781d`, `0x60387978` | `0x1040`+`0x1041` (`0x6038781d`), `0x1041` (`0x60387978`) |
| Bleach (BY) | `0xa00`-`0xa02` | `0x60385dbe`, `0x60385f31` | - |
| Instant Film (IF) | `0xb00`-`0xb05` | `0x60387a4c`, `0x60387c2a`, `0x603870db`, plus texture `0x10b0` | `0x1000` (`0x603870db`) |
| Frame / vignette (FR) | `0x8000`, `0x8f00` | `0x6038b70d`, `0x6038baff`, `0x6038bbb3` | `0x4001`+`0x14002` (`0x6038baff`), `0x4000` (`0x6038bbb3`) |
| Generic setup | - | `0x60387254` | `0x1000` |
| Diorama setup | - | `0x6038619b` | `0x1000002`, `0xd01000f` |
| Layer appender | - | `0x603830c6` | `0x0005` |

Note `0x1000002` is written both by the frame pass (`0x6038bbb3` downstream,
documented at `0x6038ba08`) and by Diorama setup `0x6038619b` (measured);
local-contrast staging `0x6038621c` is documented on the same ID. `0x1000` is
requested by many final/combine modules (Instant extra pass, Pop Art/Cross
setup, Watercolor combines, Key Line combine) - it is the generic combine
worker, shared by design, not by itself a conflict.

## 6. Combination matrix

Verdicts are structural: **SAFE** = distinct pass IDs and no shared exclusive
descriptor ID, and the merged slot count fits 16; **SHARED** = a common worker
ID exists, so the lab cannot prove independence; **CONFLICT** = the two cannot
coexist in one slot array as-is. "Slots" is the sum of modules with the
documented maximum, not counting the builder prologue or `0x603830c6`.

| Combination | Pass IDs | Shared IDs | Slots | Verdict | Why |
|---|---|---|---|---:|---|---|
| TON + LC | distinct | none | ~5 | SAFE | `0x1030` vs `0x1000002` |
| TON + GR | distinct | none | ~9 | SAFE | `0x1030` vs `0x1010` |
| LC + GR | distinct | none | ~9 | SAFE | `0x1000002` vs `0x1010` |
| GR + FR | distinct | none | ~9 | SAFE | `0x1010` vs frame IDs |
| TON + FR | distinct | none | ~6 | SAFE | `0x1030` vs frame IDs |
| KL + FR | distinct | none | ~9 | SAFE | `0x105x` vs frame IDs |
| WC + FR | distinct | none | ~7 | SAFE | `0x104x`/`0x10b0` vs frame IDs |
| BY + FR | distinct | none | ~4 | SAFE | bleach vs frame IDs |
| IF + FR | distinct | none | ~13 | SAFE (tight) | `0xb0x`/`0x10b0` vs frame IDs; slots near 16 |
| WC + IF | distinct | `0x10b0` texture | ~14 | SHARED | texture worker used by both `0x60387978` and `0x60387a4c` |
| LC + FR | distinct | `0x1000002` | ~8 | CONFLICT (likely) | both program descriptor `0x1000002`; needs lab proof |
| GR + TON + FR | distinct | none | ~12 | SAFE (tight) | three families fit only if no duplicates |
| Any two installers (FR + blur/shade/star) | - | slot ownership | - | CONFLICT | each installer writes slots 0-2 and sets `0x2c32` |
| ART builder + FR installer | - | slot ownership | - | CONFLICT | FR clears slots 3-15 and count=3; builder rewrites 0-1 and count |

Slot ownership is the hard conflict, proven statically and in the lab:

* `0x6038b69b` writes `0x6038b70d/0x6038baff/0x6038bbb3` at slots 0/1/2, sets
  `u16[job+0x2c32]=3`, then zeroes word 0 of slots 3-15 (`0x6038b6b9..0x6038b6cd`).
* The Art builder writes slot 0 (`0x6038441d`) and its handler slots from
  index 1, then writes `0x2c32` at the epilogue.
* The effect selector `job+0x1a` (`0x603816c5`: 0 or 4 -> ART builder, else
  `0x6038b4e4`) means stock firmware runs exactly one of these paths.

Merging frame and grain therefore requires a composer that appends the three
frame modules after the Art chain itself, not a call to the frame installer.

## 7. Toggleable groups (per-effect cells)

The relevant unit is the **family group**, not the individual module: most
modules fail on their own without the setup their predecessors leave in the
job (lab: `0x9ec3`/`0x9ece` for grain layer/continuation/finalizer, toning
final, Watercolor passes, ...). Only a few modules returned 0 standalone in a
zeroed job (`0x6038441d`, `0x60383c5b`, `0x6038621c`, `0x60387a4c`,
`0x60387254`); several others varied between runs, so the lab verdict for a
single module is weak. Individual modules are therefore **not** independently
toggleable; whole groups are.

| Group | Modules | Gate today | Existing setting | Independently removable? |
|---|---|---|---|---|
| Grain | `0x603839fd`, `0x60383a1f`, `0x60383c5b`, `0x60383d99`, `0x60388169`, `0x60388295`, `0x603884e2` | `job+16` grain-like bits (`&0xf00==0x100` or `&0xf0==0x40`), `job+0x2c45`, `job+0x2c38`, handler | `0x418`/`0x419` per-type ONOFF, master `0x162` | Group yes; `0x60383c5b`/`0x60383d99` also used by other filters |
| Toning | `0x60386442`, `0x6038655b`, `0x603866da` | handler `0x603847bc` only | `0x166` (Gentle Sepia) | Yes as a group |
| Local contrast | `0x6038621c`, `0x60386283`, `0x6038639c` | handler `0x6038468e`/`0x60384abc` | `0x421`/`0x422` | Yes as a group |
| Key Line | `0x603867f7`, `0x6038685b`, `0x6038696b`, `0x60386a81`, `0x60386bab`, `0x60386d06`, `0x60386d77`, `0x60386e97` | handler `0x603847f4`; `job+0x2c4b` | `0x423`/`0x424` | Short path yes; full path is one pipeline |
| Watercolor | `0x60387606`, `0x60387716`, `0x6038781d`, `0x60387978` | handler `0x60384c53` | `0x425`/`0x426` | Yes as a group |
| Bleach | `0x60385dbe`, `0x60385f31` | handler `0x603848a2` / `0x603848dd` | `0x595`/`0x596` | Yes as a group |
| Instant Film | `0x60387a4c`, `0x60387c2a`, `0x603870db`, `0x60387254` | handler `0x60384e05`; `job+0x19` | `0x5a0` | Yes as a group |
| Frame / vignette | `0x6038b70d`, `0x6038baff`, `0x6038bbb3` | `job+0x1a` 3/4, `job+0x2c4d`, `job+16&0xf0`, `job+0x15c0` | Art Effect row, `0x362` (`0xf5d1`) | Yes, but it owns slots 0-2 |
| Blur / shade / star | router targets `0x6036c700`, `0x6036c...`, etc. | `job+0x1a` 5-9 | Art Effect rows | Separate installers, same slot ownership |

### Existing ART settings cells/rows that map to effect modules

| Row / setting | What it selects | Maps to |
|---|---|---|
| Art Effect rows (`0xafb`, `0x2fc`, `0x2fd`, `0x2fe`, `0x2ff`, `0x300`, `0x4fc`, `0x4fb`, `0x48e`, `0x48d`) | Off / Soft Focus / Pin Hole / White Edge / Frame / Star Light / Blur TB / Blur LR / Shade TB / Shade LR | `job+0x1a` router: frame installer, blur/shade/star installers, Soft Focus/Pin Hole. Row order is from the name list; row value -> `job+0x1a` is inferred except Frame = 3 (camera test 1.723) |
| `0x362 MODE_ART_EFFECT` (`0xf5d1`) | Art Effect value (Frame = 3) | Proven to reach image code (`job+26825`); the consumer is not decoded |
| Per-filter ONOFF `0x414`-`0x596`, `0x15f`, `0x161`, `0x166`, `0x5a0` | Whole-filter enable, per type | Not proven to reach the chain builder |
| Master ONOFF `0xed61/0..25` | Family enable | Not proven to reach the chain builder |
| Effect type `0x44c1/0..12` | `MODE_ART_EFFECT_TYPE_*` | Not proven to reach image code |
| Colour filter / monochrome tone rows (`0xafc`-`0xb05`) | Toning choices | Not mapped to modules in this analysis |

So stock firmware already has a UI path for frame, white edge, star light,
blur and shade (the Art Effect rows), but **no cell that adds an effect on
top of the Art Filter chain**: the row swaps the chain. Grain, toning, local
contrast, watercolour, bleach and Instant Film passes have no per-effect
control at all - only their family ONOFF setting.

## 8. Recommended first version: three toggle cells

The owner's target is one SCP cell per effect (vignette, frame, a third).
Minimum viable set that covers three distinct families without touching the
slot-ownership conflict:

| Cell | Family | What it gates | Setting work |
|---|---|---|---|
| 1 | Frame / vignette | Append the 3 FR modules (`0x6038b70d`, `0x6038baff`, `0x6038bbb3`) after the ART chain | New boolean SID; or reuse `0x362` for a global-only prototype. Composer must merge slots, never call `0x6038b69b` |
| 2 | Grain | Append/remove the GR group | Prototype gate: read existing `0x418`/`0x419`. Independent cell: new boolean SID |
| 3 | Toning | Append/remove TON (`0x60386442`, `0x6038655b`) | New boolean SID (only `0x166` exists and it is Gentle Sepia's) |

Each real cell needs the full A5.2 path from
[ART_SETTINGS.md](ART_SETTINGS.md): a block-2 name row, a 16-byte SCP map
record (`0x611c22b8`), a free property index (`0xf901` 27+, `0xed61` 26+),
a validator record and a menu resource row, plus the colortone switch case
and the English label. The chain side is a wrapper at `0x60383247` that reads
the resolved value and appends/removes the group's modules in `job+0x2ae8`,
recomputing `0x2c32` and keeping a null terminator.

Rules for that composer (from the mechanics above):

1. One installer only: never run the ART builder and the frame/effect
   installer for the same job.
2. Merge module lists; do not let an installer clear slots.
3. Null-terminate after the last module; `0x2c32` alone does not stop the
   consumer.
4. Keep the total at 16 or below - the consumer's bound - and never index 27.
5. Append `0x603830c6` last when layer records are needed (max five type-7
   records).
6. Treat a descriptor ID as exclusive unless the two modules are already
   sequenced in a stock chain (e.g. Watercolor's `0x1041`, Instant's `0x1000`).

## 9. What the lab cannot establish

* The visual result of any combination. The E139 image pipeline is a
  stand-in; pictures from the lab are the VSC model's composite, not the
  camera's development.
* Whether sharing worker `0x1000` or texture worker `0x10b0` between two
  families produces a correct image - only that the code runs.
* The exact meaning of the module status codes (`0x9ec3`, `0x9ece`, `0x9e01`,
  `0x9ed1`): `0x9ed1` is proven for the five-record search, the others are
  observed but not decoded.
* Real job field values: the camera's job is built from settings we cannot
  reproduce, so stock chains in the lab collapse to the 2-slot prologue
  unless fields are hand-set.
* Async completion: modules post RTOS work; the lab runs one module per
  consumer invocation and does not model the completion handlers.
* That any per-effect toggle setting is honoured by image code - no ART
  ONOFF setting is proven to reach the chain builder today.
