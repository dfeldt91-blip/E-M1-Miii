# Gradation storage per picture mode, and what ART needs

Status: **static analysis + read-only lab checks, no camera.** Firmware: stock
E-M1 Mark III 1.6 `OLY_E_139_1600_0000_0000.BIN`
(sha256 `4f9ea315…a09aac`). Nothing was flashed or patched for this probe; the
lab session ran the stock image with `--nvram off`.

Related: `ART_GRADATION_CONTROL.md` (the tone-curve selector and the
`art_gradation` patch), `PER_MODE_TONE.md` (per-mode tone), `ART_SETTINGS.md`
(the Art ONOFF setting inventory), `ART_FILTER_MENU.md` (filter identity and
job keys), `MONO_CREATOR.md` (property-map and snapshot precedents).

Conventions: runtime addresses in the expanded main block (base
`0x60021020`), blob B at `0x60c6c000`. Setting ids index the block-2 name table
at `0x20403f0` (file offset, block 2). The lab prints disassembly notation
`0x50000000 + (runtime - base)`; runtime addresses are used here.

## Summary

* Gradation is **not one global value**. Fourteen settings share one 4-entry
  Gradation list shape (identical copies): `0x69 MODE_TONE`,
  `0x136..0x13b MODE_TONE_<PM>`, `0xd0 MODE_TONE_CUSTOM`, `0x12e` and
  `0xbb/0xbf/0xc3/0xc7/0xcc` `MODE_CUSTOM_TONE_*`. Each has its own
  property/index, its own Auto flag (`MODE_TONE_REV*`,
  `MODE_CUSTOM_TONE_REV_*`), and its own persisted value.
* The six standard picture modes are stored per mode type: Vivid uses
  `MODE_TONE_VIVID` `0x137`, Natural `0x138`, Flat `0x139`, Soft `0x13a`,
  Monochrome `0x13b`, i-Finish `0x136`. The custom-tone variants use
  `0xbb/0xbf/0xc3/0xc7/0xcc` and `0x12e`; Custom uses `0xd0`.
* **ART has one slot, shared by every ART filter: `MODE_TONE` `0x69` ->
  property `0x8eb9/0`, with `MODE_TONE_REV` `0x9f` -> `0x9961/0` as its Auto
  flag.** There is no ART-specific tone setting and no per-filter ART slot.
* The image path is `0x8eb9/0` -> snapshot `+26054` -> style record `+5524` ->
  job `+1797` -> tone-curve selector `0x603df05c`. Job `+1797` is what
  `ART_GRADATION_CONTROL.md` hooks.
* To give each roster ART filter its own persisted Gradation, the shared
  `0x69` slot has to become per-filter: a backing property group with one
  index per filter, a hook where the ART tone is read (or at the job
  selector), and a redirect of the Gradation UI get/set while an ART filter is
  active. Details and alternatives in section 6.

## 1. The setting family and the property map

The property map is at `0x604e4d90`, 4-byte entries `{u16 property, u16 index}`
indexed by setting id. It is read by `0x602eeff9` (property field, `+0`) and
`0x602ef249` (index field, `+2`); the first range it serves is setting ids
`0..0x753` (`CMP 0x753` at `0x602ef002` / `0x602ef24e`), so a new tone setting
id should be allocated in that range.

| SID | Name (block 2) | Property / index | Map entry |
|---:|---|---|---|
| `0x69` | `MODE_TONE` | `0x8eb9`/`0` | `0x604e4f34` |
| `0x9f` | `MODE_TONE_REV` | `0x9961`/`0` | `0x604e500c` |
| `0x136` | `MODE_TONE_I_FINISH` | `0x6be9`/`0` | `0x604e5268` |
| `0x137` | `MODE_TONE_VIVID` | `0x6be9`/`1` | `0x604e526c` |
| `0x138` | `MODE_TONE_NATURAL` | `0x6be9`/`2` | `0x604e5270` |
| `0x139` | `MODE_TONE_FLAT` | `0x6be9`/`3` | `0x604e5274` |
| `0x13a` | `MODE_TONE_SOFT` | `0x6be9`/`4` | `0x604e5278` |
| `0x13b` | `MODE_TONE_MONOCHROME` | `0x6be9`/`5` | `0x604e527c` |
| `0xd0` | `MODE_TONE_CUSTOM` | `0x9ce9`/`0` | `0x604e50d0` |
| `0x12e` | `MODE_CUSTOM_TONE_I_FINISH` | `0x6719`/`0` | `0x604e5248` |
| `0xbb` | `MODE_CUSTOM_TONE_VIVID` | `0x9b99`/`0` | `0x604e507c` |
| `0xbf` | `MODE_CUSTOM_TONE_NATURAL` | `0x9bd9`/`0` | `0x604e508c` |
| `0xc3` | `MODE_CUSTOM_TONE_FLAT` | `0x9c19`/`0` | `0x604e509c` |
| `0xc7` | `MODE_CUSTOM_TONE_SOFT` | `0x9c59`/`0` | `0x604e50ac` |
| `0xcc` | `MODE_CUSTOM_TONE_MONOCHROME` | `0x9ca9`/`0` | `0x604e50c0` |
| `0x718` | `MODE_TONE_REV_I_FINISH` | `0x6bf1`/`0` | `0x604e69f0` |
| `0x719` | `MODE_TONE_REV_VIVID` | `0x6bf1`/`1` | `0x604e69f4` |
| `0x71a` | `MODE_TONE_REV_NATURAL` | `0x6bf1`/`2` | `0x604e69f8` |
| `0x71b` | `MODE_TONE_REV_FLAT` | `0x6bf1`/`3` | `0x604e69fc` |
| `0x71c` | `MODE_TONE_REV_SOFT` | `0x6bf1`/`4` | `0x604e6a00` |
| `0x71d` | `MODE_TONE_REV_MONOCHROME` | `0x6bf1`/`5` | `0x604e6a04` |

The Gradation settings are **compound settings** of `{value, auto flag}` in
the picture-mode component table at `0x60469774` (144 entries x 34 B,
`{u16 sid, u16 comp[16]}`):

```text
0x69  -> 0x69, 0x9f, 0xc80
0x136 -> 0x136, 0x718, 0xc80
...
0x13b -> 0x13b, 0x71d, 0xc80
0xd0  -> 0xd0, 0x704, 0xc80
0x12e -> 0x12e, 0x713, 0xc80
0xbb  -> 0xbb, 0x705, 0xc80      (also 0xbf/0x706, 0xc3/0x707,
0xc7/0x708, 0xcc/0x709)
```

The table is full (144 used entries), which matters if new tone settings are
added. Picture Mode `0x6f` itself is `{0x6f, 0x6af, 0xc80}` - the tone setting
is *not* a component of Picture Mode; it is selected by code (section 3).

## 2. The validator record and the two value layers

The 14 tone settings share one validator shape: 20-byte records at
`0x604da80c + 20*i`, in the order
`0x69, 0x136..0x13b, 0xd0, 0x12e, 0xbb, 0xbf, 0xc3, 0xc7, 0xcc`.

```text
0x604da80c  69 00 80 00 f4 cd 4b 60 c4 e8 4a 60 00 01 40 00 00 06 00 00
             sid=0x69 flags=0x80 list=0x604bcdf4 alt=0x604ae8c4
             size=0x100 (4*64) elem=64 type=6
```

* `list` is 4 entries of 64 bytes; each entry starts with an `i32` raw value.
  The four raw values are `0, 0, 1, -1` (Normal, Normal, High Key, Low Key).
* `alt` is 4 `u32`: `3, 1, 2, 0` - the GUI order of the same entries.
* Each record has its own copy of the list and alt (stride `0x100`:
  `0x604bcdf4`, `0x604bcef4`, ... `0x604bdaf4`; alt `0x604ae8c4` ...
  `0x604ae994`), but all copies have identical contents (checked by
  `patch_art_gradation.py`).
* The settings layer stores an **index** into this list per setting id. The
  property layer stores the **raw value** of the selected entry (`i32` at
  entry `+0`).

That distinction is visible in the lab: on a blank E139,
`setting:0x69` returns `1` (list index 1, GUI value from the alt list) while
the image-code getter `0x6005fa9c(0x8eb9, 0)` returns `0` (raw value of entry
1). Same for `0x137`/`0x6be9/1` (`1` vs `0`) and `0x9f`/`0x9961/0`
(`0` vs `0`).

`job+1797` carries the **raw value**, not the index. `1` = High Key,
`-1` = Low Key, `2` = Auto, `0` = Normal/ART.

## 3. Which slot a picture mode uses

The picture-mode snapshot builder has a dispatch table at `0x6158b824`
(32 x `{u32 key, u32 handler}`, bound `0x6158b924`) at `0x6147de66`. The key is
the picture-mode pipeline code. The handlers read the tone setting for that
mode into snapshot `+26054` (raw Gradation) and `+26056` (Auto flag):

| PM family | Key(s) | Gradation source | Auto flag source | Handler |
|---|---|---|---|---|
| Vivid | 1 | `0x6be9/1` (`0x137`) | `0x6bf1/1` (`0x719`) | `0x6147dea5` |
| Natural | 2 | `0x6be9/2` (`0x138`) | `0x6bf1/2` | `0x6147defa` |
| Flat | 3 | `0x6be9/3` (`0x139`) | `0x6bf1/3` | `0x6147df4f` |
| Soft, Beauty | 4, 8 | `0x6be9/4` (`0x13a`) | `0x6bf1/4` | `0x6147dfa3` |
| Monochrome | 5 | `0x6be9/5` (`0x13b`) | `0x6bf1/5` | `0x6147e002` |
| i-Finish | 7 | `0x6be9/0` (`0x136`) | `0x6bf1/0` (`0x718`) | `0x6147e052` |
| **ART** (`0x64..0x6d`, `0x77..0x7c`) | 100..124 | **`0x8eb9/0` (`0x69`)** | **`0x9961/0` (`0x9f`)** | `0x6147e205` then art dispatch |
| Color Creator / Monochrome Creator | `0xb`, `0xc` | creator properties (`0xf6ca`, `0xf74a`, ...) | creator properties | `0x6147e0bb`, `0x6147e15f` |

The ART path is:

```text
0x6147b3f7  MOV 0x65e7,a2 ; ADD a3,a2        ; snapshot + 26087 = PM code
0x6147b3ff  CALL 0x6147b330                  ; range check 100..124
0x6147b444  MOV 0x9961,d0 ; ... CALL 0x6005fa9c
0x6147b454  MOVBU d0,(26056,a3)              ; Auto flag
0x6147b458  MOV 0x8eb9,d0 ; ... CALL 0x6005fa9c
0x6147b468  MOVHU d0,(26054,a3)              ; Gradation raw value
```

`0x6147b330` is the ART range check (`CMP 100` / `CMP 124`, jump table
`0x6158b1c0`). The art dispatch at `0x6147e21d` then indexes a per-code jump
table `0x6158ba24` - it selects the filter's *look*, not its Gradation.

Custom-tone values are selected in a parallel dispatcher at `0x6147dc40` on a
value 1..5: `1 -> 0x9b99`, `2 -> 0x9bd9`, `3 -> 0x9c19`, `4 -> 0x9c59`,
`5 -> 0x9ca9`, default `0x6719`; each writes its value to `+26054` and its
`0x9f3x/0x9f4x/...` Auto flag to `+26056`.

One nuance: `0x8eb9` is also read by other blocks as a generic fallback
(`0x602c2cde` base filler, `0x60462142` when the PM type is not 4/5, and
`0x6147d12d`/`0x6147d16d` in another snapshot pass), so it is not exclusive
to ART. But the six standard PM slots (`0x6be9/0..5`) are separate from it,
and no ART filter has a slot of its own.

## 4. How the value reaches job +1797

Proven chain for the ART/still image path:

1. **Setting -> snapshot.** `0x6147b458` reads `0x8eb9/0` into snapshot
   `+26054`; `0x6147b444` reads `0x9961/0` into `+26056`.
2. **Snapshot -> style record.** The imgpro parameter builder `0x60418d51`
   copies snapshot fields into a style record:
   ```text
   0x6041903e  +26046 -> (5522,a0)   ; Sharpness
   0x6041904a  +26052 -> (5523,a0)   ; Contrast
   0x60419056  +26056 != 0 ? 2 : +26054 -> (5524,a0)   ; Gradation (Auto -> 2)
   0x6041906e  +26084 -> (5525,a0)
   ```
3. **Style record -> request/job.** The request builder `0x60381c95`
   (`0x60381e60..0x60381eb0`) copies the style fields into the request:
   ```text
   0x60381e9c  (5522,a3) -> (1795,a2)   ; Sharpness
   0x60381ea8  (5523,a3) -> (1796,a2)   ; Contrast
   0x60381eb0  (5524,a3) -> (1797,a2)   ; Gradation
   0x60381eb8  (5525,a3) -> (1798,a2)
   ```
4. **Selector.** `0x603df05c` reads `(1797,a0)` at `0x603df14e`
   (`MOVBU (1797,a0),d0 ; EXTB d0`) and branches 1 / -1 / 2 / hash.
   The wrapper `0x603df605` (only caller of the selector, `0x603df60b`)
   applies the returned 256-point curve.

There is one other writer of `job+1797`: `0x6037e79f`
(`MOVBU d0,(1797,a3)`) copies a byte from `*(arg+16)+0x148`, a pointer in the
builder's own context. That builder was not traced back to a setting; it is
recorded here so a future probe does not assume `0x60381eb0` is the only
producer.

## 5. ART slot count and sharing

* Stock ART filters: **31** (32 name-list entries including ART BKT), over
  16 picture-mode entries/validator codes (`0x64..0x6d`, `0x77..0x7c`), with
  variants I/II/III in the job key's variant byte. The code range allows 25
  codes (`0x64..0x7c`); the roster may also use hidden codes `0x6e..0x76`
  (inside the range) or `0x59..0x63` (outside it, would need the range check
  extended).
* **ART-specific Gradation slots: 0.** All ART filters, including all
  variants, read and write the single `0x69`/`0x8eb9/0` slot (Auto:
  `0x9f`/`0x9961/0`).
* It is **not** shared with the six standard picture-mode slots
  (`0x136..0x13b`), but it is the generic fallback also used by other
  non-standard paths that read `0x8eb9`.

Consequence: changing Gradation for Pop Art I changes it for every other ART
filter; the value survives power cycles, but it is one value.

## 6. What must change for per-ART-filter Gradation

The identity that must key the value is the full filter identity
(`(code, variant)` or the Picture Mode value), not just the code: Pin Hole
I/II/III share code `0x69`, and the ART dispatch only uses the code.
`ART_ROSTER.md` already requires every roster filter to own its settings.

### Recommended: per-filter backing store + one front-end setting + hooks

1. **Backing store.** Allocate one new property word `P_art` with N indices
   (`N` = maximum roster entries, e.g. 64) and a parallel `P_art_auto` (or
   pack `{raw, auto}` into one `u16`). Add N entries to the property map,
   `SID_k -> {P_art, k}`, plus the Auto SIDs. The settings core persists these
   exactly like stock properties (the property store is built from the map at
   boot; `0x602eeff9`/`0x602ef249`).
2. **Validator records.** Add one 20-byte validator record per new SID,
   sharing the stock Gradation list/alt (`0x604bcdf4`/`0x604ae8c4`) or the
   extended list from `patch_art_gradation.py`. Keep
   `{size=0x100, elem=64, type=6}`.
3. **Component-table entries.** Add `{SID_k, SID_auto_k, 0xc80}` to
   `0x60469774`; the table is full, so it must be relocated/extended.
4. **Image hook.** Resolve the current filter to `k` and read
   `P_art/k` instead of `0x8eb9/0`. Two viable sites:
   * `0x6147b458`/`0x6147b444` (ART dispatch): snapshot `+26087` has the code;
     the variant is **not** in the snapshot there, so a `(code, variant)`
     key needs another source.
   * `0x603df14e` (tone selector): `d1 = 0x01VV00MM` already holds both code
     and variant, so this is the cleanest keying point, and the existing
     `art_gradation` hook sits here. A stub can call `0x6005fa9c(P_art, k)`
     (and the Auto property) and use the result instead of `job+1797`.
5. **UI redirect.** The Gradation cell/menu is bound to `0x69`. While an ART
   filter is active, the get/set must resolve to `SID_k`:
   get `0x602ca6a5` (-> `0x602cb8f4`), set `0x602ca6c1`
   (-> `0x602cbc89` / `0x602dc6c4`). Alternatively add a front-end
   `MODE_TONE_ART` SID whose handler does the per-filter lookup and bind the
   SCP/menu row to it. The Gradation option itself must also be made
   available in ART (the owner reports it is hidden today; the menu condition
   is in the shared Gradation option lists, 42 sub-lists `{cond, list, 4}`).
6. **Roster table.** The roster compiler emits `(code, variant) -> k` (and
   the filter's default Gradation) in free space; stock filters get 31
   entries, new filters append.

### Alternative: swap on filter change

Keep the stock reads and UI. On every ART filter change, save `0x69`/`0x9f`
into `slot[old]` and load `slot[new]` from the same new property group, so the
shared slot always holds the current filter's value. Fewer image-path hooks,
but it must catch every switch path (dial, menu, MySet, playback, USB) and
writes the settings DB during a mode change; not recommended.

### Minimum viable for a roster

New property group + property-map entries + validator records + the selector
hook + the UI redirect. Without the UI redirect the user still edits the
shared `0x69`; without the hook the image still reads the shared value; both
are needed for "each filter keeps its own value".

## 7. Lab checks (read-only, E139 stock 1.6, `--nvram off`)

Session command (from `~/om-emu`):

```sh
node emu/bin/session.mjs --model E139 --nvram off 'wait:3000' \
  setting:0x69 setting:0x9f setting:0x137 setting:0x718 \
  'call:0x6005fa9c:d0=0x8eb9,a0=0,d1=0' \
  'call:0x6005fa9c:d0=0x6be9,a0=1,d1=0' \
  'call:0x602dc79b:d0=0x69'
```

| Read | Result |
|---|---|
| `setting:0x69` (`MODE_TONE`) | `1` (list index / GUI value) |
| `setting:0x9f` (`MODE_TONE_REV`) | `0` |
| `setting:0x137` (`MODE_TONE_VIVID`) | `1` |
| `setting:0x718` (`MODE_TONE_REV_VIVID`) | `0` |
| `0x6005fa9c(0x8eb9, 0)` | `0` (raw Normal) |
| `0x6005fa9c(0x6be9, 1)` | `0` (raw Normal) |
| `0x602dc79b(0x69)` | descriptor `0x604da80c` = the `0x69` validator record |

Limits: no picture-mode switch and no ART selection were performed, so the
lab did not observe ART reading `0x8eb9`; that part is static (section 3).
Persistence was not tested (`--nvram off`). The index-vs-raw distinction is
observed, and the descriptor lookup confirms the validator record link.

Next lab steps, if a patched build is used: craft a job with an ART key and a
per-filter value and call `0x603df05c` (the harness in
`ART_GRADATION_CONTROL.md`), then re-run with `--nvram` to check persistence.

## 8. Open questions

* Whether the Gradation UI can be enabled for ART by editing the option-list
  condition alone, or needs a new SCP cell/row.
* Which snapshot field (if any) carries the ART variant at the ART dispatch
  `0x6147b3f7`; keying at the selector avoids the question.
* Whether the "generic" `0x8eb9` readers outside ART (section 3) mean a
  per-filter ART value would also change those modes if they fall back to it.
* The free property word and free block-2 name rows to allocate.
* How `patch_art_gradation.py`'s extended list interacts with new per-filter
  validator records (they should point at the same extended list).
* Whether the settings core's save path persists a new property automatically
  once it is in the property map (expected, not tested in the lab).

## Proven vs inferred

Proven (code/table + lab read-back):

* The 14 Gradation settings, their property/index entries and auto flags, and
  the shared validator/list shape (`0x604da80c..`).
* The component-table pairs `{value, auto}` for all 14.
* Standard PMs select `0x6be9/0..5` and `0x6bf1/0..5`; ART selects
  `0x8eb9/0` and `0x9961/0` in the ART dispatch.
* The chain `+26054` -> `+5524` -> `+1797` -> selector `0x603df14e`, including
  the Auto -> raw 2 substitution.
* All ART filters share the one `0x69` slot; no ART-specific tone SID exists.
* `setting:0x69 = 1` vs raw property `0x8eb9/0 = 0` on a blank E139, and
  `0x602dc79b(0x69) = 0x604da80c`.

Inferred (design, not built):

* That a new property group with N indices will persist through the stock
  settings core.
* That the selector hook can call the settings getter safely inside the tone
  path.
* That the UI get/set redirect can be done at `0x602ca6a5`/`0x602ca6c1`
  without breaking the picker.
* The roster key table and its capacity.
