# Gradation in the SCP while an ART filter is active

Status: **static analysis + OM-Emu measurement; no patch built, no camera test.**
The question (owner): can the Super Control Panel show a Gradation cell / option
while Picture Mode is an ART filter, and what exactly must be patched?

Answer in one line: Gradation is **not hidden by an enable flag**. In ART mode
the SCP's shared "tone" slot is *reassigned* to an Art Effect hybrid setting by
a data-driven per-picture-mode fill routine. There is no single bit to flip; a
patch has to re-route one SCP slot (and probably the picker id) for ART keys.

Firmware: official 1.6 `OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`).
Runtime base `0x60021020`, blob B `0x60c6c000`. Main-runtime dumps below come
from `work/main_runtime.bin`, the emulator runs from `~/om-emu`
(`node emu/bin/session.mjs --model E139 ...`). No firmware file was modified;
the only emulator "pokes" are debug-route memory writes inside a running
session.

---

## 1. Where Gradation lives

* Setting `0x69` = `MODE_TONE` (block-2 name table `0x20403f0`, stride 52).
  Property map `0x604e4d90 + 4*0x69` = `0x604e4f34` -> property `0x8eb9`, index 0.
* The standard picture modes store their Gradation **per picture mode** in a
  different property: `0x136..0x13b` (`MODE_TONE_I_FINISH`, `_VIVID`,
  `_NATURAL`, `_FLAT`, `_SOFT`, `_MONOCHROME`) all map to property `0x6be9`,
  indices 0..5 (`0x604e5268`..`0x604e527c`, e.g. `0x13b -> 0x56be9` = property
  `0x6be9`, index 5). `0x69` (`0x8eb9/0`) is the generic tone value.
* Validator record for `0x69`: `0x604da80c`
  `{sid 0x69, attr 0x80, list 0x604bcdf4, alt 0x604ae8c4, 256 B, elem 64, type 6}`
  = 4 entries; the alt list is `[3, 1, 2, 0]`. The same 4-value list is shared
  by 13 more tone settings (`patch_art_gradation.py` `REC_SIDS`).
* SCP resources for the Gradation cell already exist in stock:
  icon picker record `0x611ef014` (id `0x17`, 4 entries) and panel text
  `0x611ef038 -> 0x611eb26c` (4 entries, GUI values `3,1,2,0`).

### The 42-row SCP template

`0x611d5c30` in blob B is 42 rows of 22 bytes
(`work/main_runtime.bin` offset `0x11b4c10`). The first u16 of each row is a
setting id; row 21 is `0x69`:

```text
row 21  69 00 13 00 17 00 14 00 01 00 12 00 02 00 16 00 00 00 16 00 14 00
        ^ 0x69 MODE_TONE, then the neighbour graph
```

The template is the same in every picture mode. It is copied at
`0x60e077d1` / `0x60e07808`:

```text
60e077e2  MOV 0x611d5c30,a1
60e077e8  MOV 88,a0 / ADD a2,a0      ; a2 = SCP object, a0 = object+0x58
60e077ed  MOVHU (a1),d0
60e077f0  MOVHU d0,(a0)
60e077f2  ADD 2,a0
60e077f4  ADD 22,a1
60e077f6  CMP 42,d1 / LLT
60e077f9  MOV 42,d0
60e077fb  MOVBU d0,(172,a2)         ; object+0xac = cell count 42
60e077ff  CALL 0x60e07844           ; per-picture-mode fill
```

Measured SCP object (OM-Emu, stock, fresh SCP): base `0x61b0f150`,
vtable `0x611d7934`, `+0x32` u16 cursor slot, `+0x34` u16 `0x105`
(`MODE_SUPER_CONTROL_PANEL_CURSOR`), `+0x58` the 42 u16 cell ids, `+0xac` = 42,
`+0xb4` = `0x60e0783f`, `+0xbc` = `0x60e0751d` (cursor-move method).

---

## 2. The per-mode fill routine `0x60e07844`

After the template copy, `0x60e07844` (blob B, RET at `0x60e07d74`) rewrites
individual entries of the id array and a set of display/picker fields. The
inputs are four u16 resource values read through the GUI resource vtable:

| stack | resource queried | meaning in this code |
|---|---|---|
| `(12,SP)` | `d0=9` | compared with 9 at `0x60e07725` |
| `(16,SP)` | `d0=0x6f` | Picture Mode value |
| `(20,SP)` | `d0=0x6d` | used for one object flag |
| `(24,SP)` | `d0=0x10` first, then re-queried `d0=0x6f` at `0x60e07997` | table key for the tone-slot tables |

At `0x60e07997` the Picture Mode value is written over `(24,SP)`; that value is
the key of the tables below. Art values (`8..0x3f`) are first converted at
`0x60e07c9a`:

```text
60e07c82  MOV (a3),d0          ; family from 0x611d6a44[gui]
60e07c9d  ASL 16,d0
60e07ca0  ADD d1,d0            ; + subtype returned by resource vtable (d0=family)
60e07ca1  MOV d0,(24,SP)       ; key = family<<16 | subtype
```

`0x611d6a44` (12 x 8 B, `{u32 gui, u32 family}`) is the Art-GUI ->
`MODE_ART_EFFECT_TYPE_*` family map, e.g. `8 -> 0x16a` (Pop Art),
`0xa -> 0x16d` (Pale & Light), `0x1a -> 0x291` (Vintage).

### Tone-slot tables (second branch, `0x60e07b18`+)

These fill SCP slots 18..23. Each table is `{u32 key, u16 value, u16 pad}`; the
lookup default (no match) is `0xc80` unless noted:

| SCP slot | static id | table | written at |
|---:|---|---|---|
| 18 | `0x7` Sharp | `0x611d6500` (9) | `0x60e07b3d` |
| 19 | `0x8` Contrast | `0x611d6578` (9) | `0x60e07b66` |
| 20 | `0x3b` Saturation | `0x611d65f0` (9) | `0x60e07b8c` |
| 21 | `0x69` Gradation | `0x611d6668` (45) | `0x60e07ccd` |
| 22 | `0x132` Effect Level | `0x611d6800` (4) | `0x60e07bfd` |
| 23 | `0x83` Mono Color | `0x611d6830` (3) | `0x60e07c6e` |

`0x611d6668` is the "tone / effect" selector for slot 21:

```text
key 0x5       -> 0x13a MODE_TONE_SOFT        key 0x15        -> 0x267 COLOR_CREATOR_COLOR
key 0x7       -> 0x136 MODE_TONE_I_FINISH    key 0x16a0001   -> 0x171 ART_EFFECT_HYBRID_POPART
key 0x0       -> 0x137 MODE_TONE_VIVID       key 0x16a0002   -> 0x363 ..._POPART_TYPE2
key 0x1       -> 0x138 MODE_TONE_NATURAL     key 0x16d0001   -> 0x176 ..._DAYDREAM
key 0x2       -> 0x139 MODE_TONE_FLAT        key 0x16d0002   -> 0x364 ..._DAYDREAM_TYPE2
key 0x3       -> 0x13b MODE_TONE_MONOCHROME  key 0x2910001   -> 0x292 ..._VINTAGE
...
```

There is an earlier branch at `0x60e079ae` (`CMP 6,a1` -> fall into
`0x60e079b5`, else `JMP 0x60e07b18`) using a parallel set of tables
(`0x611d6548`, `0x611d65c0`, `0x611d6638`, `0x611d67d0`, `0x611d6820`,
`0x611d6848`). Every value exercised in this probe took the second branch; the
first branch's key space was not identified.

### ART-mode measurement

Reaching ART without the main menu (the menu walk is slow and blind): open the
SCP, move the cursor to the Picture Mode slot, then turn the sub dial.

```text
node emu/bin/session.mjs --model E139 'wait:3000 break:0x60e0751d ok
  right resume right resume right resume break:off
  sub_dial:-1 sub_dial:-1 ... (9 steps)'
```

(all tokens on one command line; the full form is in section 7).

After 9 steps `setting:0x6f` = 8 (Pop Art). Slot 21 of the object
(`0x61b0f1d2`) then reads `0x363`; slots 18,19,20,22,23 read `0xc80`.
Further dial steps: PM 9 -> slot 21 `0x175` (Fantasic Focus);
PM 10 -> `0x176` (Daydream); a menu-selected Daydream variant gave `0x364`
(Daydream TYPE2) - the subtype comes from the live filter variant.

Id array by picture mode (read from object+0x58, slots 18..23):

| PM value | 18 | 19 | 20 | 21 | 22 | 23 |
|---:|---|---|---|---|---|---|
| 1 (Natural) | `0x79` SHARP_NATURAL | `0x78` CONTRAST_NATURAL | `0x7a` SATURATION_NATURAL | `0x138` TONE_NATURAL | `0xc80` | `0xc80` |
| 8 (Pop Art) | `0xc80` | `0xc80` | `0xc80` | `0x363` ART_EFFECT_HYBRID_POPART_TYPE2 | `0xc80` | `0xc80` |
| 10 (Pale & Light) | `0xc80` | `0xc80` | `0xc80` | `0x176` ART_EFFECT_HYBRID_DAYDREAM | `0xc80` | `0xc80` |

A Daydream variant selected through the menu gave `0x364`
(`..._DAYDREAM_TYPE2`) at PM 10 instead: the subtype follows the live filter
variant (I/II/III), the family follows the GUI value.

So in ART mode **the Gradation cell is not present at all**: slot 21 holds the
Art Effect hybrid setting. Slots 18/19/20/22/23 are `0xc80`
(`_ART_EFFECT_HYBRID_EFFECT_*` family) or another art parameter. For other
filters the tables give real values (e.g. `0x611d6830` maps some keys to the
miniature-orientation settings).

This also explains the observations in `MONO_CREATOR.md`: the slots are a pool
of per-picture-mode parameter cells, and each picture mode selects its own set.

### The cursor treats slots 18..23 as one group

Cursor-move method `0x60e0751d` (installed at object+0xbc) searches the 42-row
template for the current slot, dispatches through the 35-entry jump table
`0x611d78a8` (`0x60e07ee3`, entries for slots 7..41), and for slots 18..23
calls `0x60e08817`. That routine returns **17** for slots 18..23 in the default
case (and for 18/19, or 18/19/21, when object flags `+0x40`/`+0x48` are 1), so
the cursor is stored as the Picture-Mode slot while those rows are handled as
its sub-rows. Object flags `+0x40`/`+0x48`/`+0x4c` are set at `0x60e0774e`,
`0x60e0777b`, `0x60e07794` from the PM value and the movie / expanded-contrast
check `0x60e08e10` (`0x2c` MODE_MOVIE and `0x52e` MODE_EXPANDED_CONTRAST both 1).

Measured default-SCP cursor cycles (`object+0x32`): right `0 -> 6 -> 8 -> 17 ->
0`, left the reverse, down `0 -> 1 -> 2 -> 3 -> 4 -> 5 -> 0`, up the reverse.
The full grid embedding is still open (see `MENU_SYSTEM.md`).

---

## 3. How the picker is chosen (and why a row-id edit is not enough)

Pressing OK runs `0x60e7bef5`. It loads an object through the global
`0x61ea04d0`, asks `0x60e7093d` for a display id and stores it at
`0x61ea0508` (`0x60e7bf24`). The handler then dispatches on that id
(`0x469`, `0x44a`, `0x35c`, `0x55`, `0x563`, `0x60f`, `0x629`, ...) and falls back
to a generic path.

Measured at the handler entry (`0x60e7bf24`) in ART mode with the cursor on the
Picture-Mode slot: display id = **`0xc80`**. It is *not* the id in slot 21, and
it is not the id in slot 22 either: with slot 22 rewritten to `0x69` (code poke
at `0x60e07bfa`/`0x60e07bfd`) the read at the handler entry still gave `0xc80`.
The object at `0x61ea04d0` is a separate runtime object (RAM vtable
`0x61b1f150`), not the SCP object. Poking `0x69` into slot 21 likewise changed
nothing visible: OK still opened the Art direct-function screen. So the naive
"put 0x69 into the tone slot" patch changes the *cell id* but not the picker -
the same trap recorded in `MONO_CREATOR.md` ("repurposing a row's first u16
changes the cursor id but not the picker the handler opens").

What `0xc80` resolves to later was not decoded: the vtable at `0x61b1f150` is
zero by the time it can be read at the stop, i.e. it is a transient object.
This is the main open item for a fully proven patch.

---

## 4. Patch proposal

### 4a. What not to do

Do **not** just edit the art entries of `0x611d6668` (slot 21) to `0x69`.
Simulated in OM-Emu: the grid slot reads `0x69`, but OK still opens the same Art
"direct function" screen, so no Gradation picker appears. It also throws away
the Art Effect cell.

### 4b. First build to try (data + small stub, MEDIUM-LOW confidence)

Keep the Art Effect cell at slot 21 and add Gradation in one of the unused
art slots. For Pop Art, slots 18/19/20/22/23 are all `0xc80`; for other filters
some of them carry real parameters, so gate only where the table has no entry.

Site: the slot-22 default, `0x60e07bf8` (blob B, blob offset `0x19bbf8`):

```text
60e07bf8  5c 0c            MOV (12,SP),a0
60e07bfa  2e 80 0c         MOV 0xc80,d2
60e07bfd  f8 7c 2c         MOVHU d3,(44,a0)     ; slot 22 = d3
60e07c00  5b 18            MOV (24,SP),d3       ; key
```

Slot 23 is the same pattern at `0x60e07c69`
`5c 0c 2f 80 0c f8 78 2e` (`MOV 0xc80,d3 ; MOVHU d2,(46,a0)`).

Stub (free blob-B tail, e.g. `0x612dcd17`), reached by a 5-byte `jmp` from
`0x60e07bf8`:

```text
mov (26,sp),d0     ; high half of the key
cmp 0,d0
beq stock
mov 0x69,d2        ; ART: Gradation
bra out
stock:
mov 0xc80,d2
out:
mov (12,sp),a0
movhu d3,(44,a0)   ; keep the stock slot-22 write
... return to 0x60e07c00
```

The key at `(24,SP)` is `family<<16 | subtype` for ART (high half != 0) and a
small value for standard modes, so the `cmp 0` gate isolates ART without
touching Natural/Monochrome/etc. The same treatment can be applied to slot 23
(`0x60e07c69`) if one extra cell is wanted.

If the picker id really comes from the slot, setting slot 22 to `0x69` should
open the Gradation picker (record `0x611ef014`, panel text `0x611ef038`).
**Verify that first** - it is the unproven step.

### 4c. Alternative if the picker does not follow

Relocate the slot-22 table `0x611d6800` into the blob-B tail, append art-key
entries -> `0x69`, and repoint the `MOV 0x611d6800,a0` immediate. This is the
same data-only pattern used for the Picture-Mode list extensions in
`ART_FILTER_MENU.md`. It avoids code but has the same picker uncertainty.

### 4d. Main menu

No main-menu change is needed or possible in the same sense: `0x69` is not a
row of any of the seven static main-menu row lists
(`0x611ca818..0x611ca8be` - Shooting 1/2, Video, Playback, Custom, Accessory,
Setup). On this body the Gradation item is a GUI option list (the 42 sub-lists
`{cond, list, 4}` already extended by `patch_art_gradation.py`), not a fixed
menu row. If a Gradation row appears in some submenu on the camera, it is
code-built and was not located here.

### 4e. Verification before any camera run

1. Emulator: after the patch, in ART mode read `object+0x58+2*22` and
   `+2*23`; expect `0x69` in the chosen slot.
2. Emulator: at `0x60e7bf24`, read `0x61ea0508`; the id must become whatever
   the stock Gradation cell uses in a normal picture mode (get it the same way
   with PM = Natural, cursor on the tone sub-cell, if the picker can be opened).
3. Emulator: press OK on the PM cell, then change the sub dial and read
   `setting:0x69`; it must change and must be written to property `0x8eb9`.
4. Emulator: confirm `job+1797` (tone selector input `0x603df05c`) follows
   `0x69` in ART mode - otherwise the Gradation cell is cosmetic because
   `0x8eb9` is not the ART job source.
5. Only then build a real image (`olycompress.pack` of blob B, update the
   compressed size at `0xc4afe0+16`, pad `0xff`, rebuild block checksums with
   `olyfw.build_block`) and test on the camera, one change at a time.

---

## 5. Risks

* **Shared tables.** The tone tables are used by every picture mode. A default
  change without the ART gate also changes Natural and other modes' slot 22/23
  (in Natural both are `0xc80`; a duplicate Gradation cell there would compete
  with `0x138` for the tone picker). Only a key-gated stub is safe.
* **Lost art parameters.** Slots 18..23 carry real art parameters for some
  filters (miniature orientation, etc.). Overwriting a slot removes that
  control for those filters. Slot 21 (the main Art Effect) must stay.
* **Storage semantics.** `0x69` uses the generic property `0x8eb9/0`; the
  standard modes' Gradation is per-mode in `0x6be9/0..5`. One Gradation cell in
  ART mode would edit one shared value for all ART filters, not a per-filter
  value, unless new per-filter storage is added. The manual's "stored separately
  for each picture mode" does not automatically extend to ART.
* **Image-path reachability unproven.** `patch_art_gradation.py` only helps if
  `job+1797` carries the value. Whether ART jobs read `0x8eb9` is not proven.
* **Picker object is transient.** The display-id source at `0x61ea04d0` /
  `0x61b0d0c0` / vtable `0x61b1f150` could not be read back reliably; a patch
  that changes cell ids may still open the Art screen.
* **Blob B repack + checksums** are required for any GUI edit; a bad count or
  pointer can hang the SCP.
* **No camera test.** Nothing here was flashed.

---

## 6. Proven vs inferred

Proven (static bytes and/or OM-Emu measurement):

* 42-row template `0x611d5c30`, stride 22, row 21 = `0x69`; copy loop
  `0x60e077ed..0x60e077f8`, count 42 at object+0xac, fill call to `0x60e07844`.
* Object layout: vtable `0x611d7934`, cursor `+0x32`, cursor-memory setting
  `0x105` at `+0x34`, ids `+0x58`, count `+0xac`.
* Per-mode substitution of slots 18..23 by the tables listed in section 2, and
  the ART key construction from `0x611d6a44` + subtype.
* In ART mode slot 21 = `MODE_ART_EFFECT_HYBRID_*`; Gradation is absent.
* Setting properties: `0x69 -> 0x8eb9/0`; `0x136..0x13b -> 0x6be9/0..5`.
* Cursor grouping `0x60e08817` redirects slots 18..23 to 17; jump table
  `0x611d78a8`.
* Rewriting slot 22 to `0x69` does not change the picker id `0xc80` observed at
  `0x60e7bf24`; rewriting slot 21 to `0x69` leaves the OK screen unchanged.

Inferred / open:

* Which slot's id (if any) the OK handler uses for the picker; the transient
  object at `0x61ea04d0` was not decoded.
* Whether a `0x69` cell in an art slot opens the real Gradation picker.
* Whether ART jobs use `0x8eb9` for `job+1797`.
* The first branch at `0x60e079ae` (key == 6) and its tables.
* Full SCP grid geometry and which slots are user-reachable.

---

## 7. Reproducing the measurements

All sessions are stock E139 in `~/om-emu`; no patch file is needed.

```sh
# SCP object after open (Natural): break at the fill return, dump the object
node emu/bin/session.mjs --model E139 \
  'wait:3000 break:0x60e07805 ok read:0x61b0f150:0x180'

# Reach an ART filter from the SCP and dump slots 18..23
node emu/bin/session.mjs --model E139 \
  'wait:3000 break:0x60e0751d ok right resume right resume right resume break:off \
   sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 \
   wait:300 setting:0x6f read:0x61b0f1a8:0x54'

# Picker id at OK-handler entry (ART mode)
node emu/bin/session.mjs --model E139 \
  'wait:3000 break:0x60e0751d ok right resume right resume right resume break:off \
   sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 \
   wait:300 break:0x60e7bf24 ok read:0x61ea0508:2'
```

The object base `0x61b0f150` is stable for the fresh-SCP runs above; after a
menu walk the allocator moves it (e.g. `0x61b13de0`), so take the base from the
`stopped` record's `a0` (`a0 = object+0x58`) when a session starts differently.
