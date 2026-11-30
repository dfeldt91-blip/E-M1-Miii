# `0x3300` route research — real Custom picker path

**Status: `0x3300` camera-tested NEGATIVE for the final goal; do not use.**
Version `0x3300` is consumed by `tools/patch_seven_custom_slots_v3300.py` and
must not be reused. The `0x3200` seven-slot build is also camera-negative; see
`docs/V3200_BUILD_AUDIT.md`. The artifact and its validation/camera record are
in `docs/V3300_FULLSOURCE_BUILD.md`. Under the current constraints there is no
safe data-only or narrow-hook route to per-slot base-look independence.

Official base only:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

The user restores official 1.6 before any camera test. The user alone flashes
and tests. The assistant never flashes.

All MN103 addresses below use corrected D0-operand semantics now encoded in
`tools/mn103/mn103.py`: `F1 5x = ADD An,Dm` (data destination),
`F1 6x = ADD Dm,An` (address destination), and `F1 7x = ADD Am,An` (address
destination). The old `/private/tmp/runtime_disasm.txt` has stale `ADD d?,a?`
labels for `F1 5x`/`F1 6x`; do not read those operand fields literally.

---

## Why `0x3200` failed

### PROVEN

- `0x60e0783f` is the Picture Mode **detail SCP actuator** callback. Its only
  static reference is `MOV 0x60e0783f,d0` at `0x60e0604f`, reached from the
  detail SCP handlers at `0x60e0622e` / `0x60e0625f`.
- The actuator reads the main GUI word at `0x60e07995`, compares it to `6` at
  `0x60e079ae`, and reads SID `0xd3` at `0x60e079c3`.
- It writes child fields `+16/+18/+14` and `+36..+46` from live-cell tables. It
  does **not** create or alter the six-look picker cell list.
- Therefore forcing `0x60e079ae` into the Custom branch cannot expose the
  picker. Camera result confirms this.
- SIDs `0x136`–`0x13b` are the stock per-picture-mode Gradation/base-tone rows.
  `0x3200` repointed their validators and descriptor rows to Custom six-look
  lists while leaving property entries `{0x6be9, converter 0..5}` stock.
- Camera result: boot normal, original labels/order, no six-look picker, all
  slots monochrome, EXIF `Monochrome`, settings independent, Gradation has no
  image effect.

### INFERRED, high confidence

- Gradation regressed because the six `0x136`–`0x13b` UI descriptors were
  repointed away from their stock Gradation lists/names.
- The banked `0xd3` value likely keyed Custom's live-cell tables with a tone
  level rather than a base-look key.

### DISPROVED

- Actuator forcing plus descriptor name/list repointing is sufficient to expose
  the picker. It is not.
- The synthesized name table at `0x600d8a00` fixes camera-visible labels. No
  picker appears, so this cannot be observed.
- Route 1 changes rendering away from Probe A monochrome. It does not.

---

## Decoded type-8 page reader `0x60dea96f`

PROVEN static decode, using the corrected MN103 operand semantics noted above:

- Entry takes source key in `d0` and an output buffer in `a1`.
- `0x60dea98e` scans selector `0x611c0fb4`, stride 12, count `0xce`, matching
  the source key at `+0`. It reads selector type at `+2` and page id at `+8`.
- Types `{0,1,2,3,5,6}` use the runtime tables at `0x61e9d9ba` /
  `0x61e9d9c8`. Type `8` jumps to `0x60deaad8`.
- `0x60deaaf1` scans page records at `0x611bffb0`, stride 24, up to `0x8f`
  records, comparing record `+0` to the selector page id.
- On a page match, `0x60deab01` is `ADD a3,d3` (`d3 = d3 + a3`), so after
  `MOV 8,d3` it points to page `+8`. `0x60deab03` is `MOV d3,a0`. Therefore
  record `+8` is a **u16 row count**. It was never an aux pointer.
- Record `+4` is the primary descriptor list, stride 36. On a key match the
  reader fills output `+0..+12`, `+24`, and `+32` from descriptor fields
  `+0`, `+16`, `+32`, and `+4`.
- Record `+12` is a **second row list**, stride 12. Record `+20` is a **third
  row list**, stride 12. Both use the same count from `+8` and fill output
  `+16/+20`. Record `+16` is not read by this function.
- The located type-8 selector rows choose pages `11,12,13,14,15,17,132`
  (decimal). Their `+12` pointers are all nonzero: `0x611bfe54`,
  `0x611bfe00`, `0x611bfe90`, `0x611bfecc`, `0x611bff08`, `0x611bff5c`, and
  `0x611bc618`, respectively.
- For every low-type row (`type` in `{0,1,2,3,5,6}`), selector `+8` is
  `0xffffffff`. That field is a page id only on the type-8 path; low types use
  the runtime tables at `0x61e9d9ba`/`0x61e9d9c8` directly and never index
  `0x611bffb0`. No selector row, of any type, targets pages `4..10`.
- A literal u32 scan of the decoded blob-B image found only one reference to
  `0x611bffb0`, the instruction immediate at `0x60deaaf3`. Nearby-base values
  occur only as unrelated data (`0x611bff80`, `0x611c0000`), with no decoded
  consumer that reaches pages `4..10`. This is strong negative evidence, not
  proof that no computed reference exists in uninitialized runtime state.
- Pages `4..10` have `+12 = 0` in every record. If one were selected with a
  nonzero count, the secondary-list loop would dereference address zero.

This restores the `+12` blocker with the correct field semantics. The earlier
claim that *all* dumped page records have `+12 = 0` was wrong: that observation
covered only the early records through page `0x16`. The earlier claim that `+12`
was an aux pointer was also wrong; it is a real row-list pointer. Pages `4..10`
remain incompatible with the only proven generic page consumer.

### Call sites and source keys of `0x60dea96f`

All four located calls pass a **property-derived value**, not a GUI slot index
or a page id:

| Call site | Owner (PROVEN by log strings) | Source key passed in `d0` | Static evidence |
|---|---|---|---|
| `0x60e312a6` | `Menu_Viewer::part_my_menu_custom` (`0x6120d5cb`–`0x6120d65a`) | Return of `0x60dea886(global object 0x61e9d9d4, derived value)` | `0x60e31268` calls `0x60dea886` with `d0` = a vtable getter result; `0x60e3129d..0x60e312a4` moves that return into `d3`/`d0` for the reader. The surrounding loop is over My Menu mapping rows, not page records. |
| `0x60e398b6` | `My_Menu_Display_Viewer::part_1st` (`0x6121abfa`, `0x6121ac86`) | Vtable `+16` getter result | `0x60e3987b` calls vtable slot `+16`; `0x60e39886` stores it at `(16,SP)`; `0x60e398ae..0x60e398b3` reloads it into `d0`. |
| `0x60e39b4a` | `My_Menu_Display_Viewer::part_2nd` (`0x6121acae`, `0x6121acd9`) | Vtable `+16` getter result | `0x60e39b27` calls vtable slot `+16`; `0x60e39b2e` puts the result in `d3`; `0x60e39b47` moves `d3` into `d0`. |
| `0x60e39da0` | `My_Menu_Display_Viewer::part_popup` (`0x6121ad10`, `0x6121ad3c`) | Vtable `+16` getter result | `0x60e39d75` calls vtable slot `+16`; `0x60e39d77` puts the result in `d2`; `0x60e39d9f` moves `d2` into `d0`. |

This is decisive: the only located reader of the `0x611bffb0` page array is
used by **My Menu display code**, not by Picture Mode SCP/detail rendering. The
selector `0x611c0fb4` confirms the same interpretation. Its type-8 keys are
property keys such as `0x2b7`, `0x13fe`, `0x052b`, `0x0646`, and `0x00a2`; key
`0x6f` (main mode) is a **type-0** row. No row has a GUI-order key from
`{7,0,1,2,5,3,6}` and no row targets page ids `4..10`. INFERRED: pages `4..10`
are themselves My Menu pages, which explains why no Picture Mode consumer was
found.

A corrected scan of the **expanded runtime image**
(`/private/tmp/main_runtime.bin`, file offset = runtime address − `0x60021020`)
found no literal references to page-record addresses, descriptor pointers,
`+12` lists, `+16` arrays, or `+20` lists outside the page records themselves.
Earlier apparent code hits at `0x60e9c071`–`0x60e9c0c4` were an artifact of
searching the unexpanded firmware plaintext with the wrong address mapping;
those bytes are not xrefs in the running image. This is negative evidence for
any static bridge from the GUI to pages `4..10`.

---

## Stock Custom six-look descriptor template

**Scope correction:** this section documents the descriptor *template*. The
proven consumer trace below shows it is My Menu / wizard data, not a proven
live Picture Mode picker. Do not treat this row as the top-level Custom picker.

Canonical Custom descriptor row:

```text
0x611bb9c8:
d3 00 00 00 04 00 cb 00
38 c5 1a 61 38 6f 1b 61 06 00 00 00
00 00 00 00 38 c5 1a 61 94 3f 1b 61 06 00 00 00
```

| Field | Value | Meaning |
|---:|---|---|
| `+0` | `0xd3` | row key / SID |
| `+6` | `0x00cb` | Custom title ID |
| `+12` | `0x611b6f38` | six-entry value list |
| `+16` | `6` | list count |
| `+28` | `0x611b3f94` | six-entry name table |
| `+32` | `6` | name count |

The six names are `i-Enhance, Vivid, Natural, Muted, Portrait, Monochrome`.
Static analysis proved there is no standalone six-entry name table; every
candidate is a prefix or slice of a longer shared table. That is why `0x3200`
synthesized the isolated 72-byte copy at `0x600d8a00`.

The base-look builder `0x60df4964` reads SID `0xd3` at `0x60df498f` and matches
six records at `0x611c9ac4` keyed `{7,0,1,2,5,3}`. There is no key `6`.

### PROVEN — descriptor-row consumer trace

Three 36-byte rows carry the same key/title/type and identical first-six
value/name tables:

| Row value list | Row name list | Literal row xref |
|---|---|---|
| `0x611bb9c8` → `0x611b6f38` | `0x611b3f94` | `0x611c0134` |
| `0x612711f4` → `0x6126c5a0` | `0x61269588` | `0x61275990` |
| `0x6127f8e0` → `0x6127ac8c` | `0x61277bfc` | `0x61284178` |

Each decoded row is:

```text
key=0xd3, type=4, title=0xcb,
ptr1=0x611ac538-equivalent, ptr2=six value list, count1=6,
zero=0, ptr3=ptr1, ptr4=six name list, count2=6
```

All six value/name entries are
`{7,0xca9}, {0,0xcbe}, {1,0xcbf}, {2,0xcaf}, {5,0xcc0}, {3,0x26a}`.
There is no code immediate pointing to any of the three rows. Every literal
reference is a `desc_ptr` in a stride-24 page record:

| Array base | Page `10` record | Record bytes | `desc_ptr` | count |
|---|---|---|---|---:|
| `0x611bffb0` | `0x611c0130` | `0a 00 00 00 c8 b9 1b 61 08 00 00 00 00 00 00 00 c8 ec 1b 61 38 f2 1b 61` | `0x611bb9c8` | 8 |
| `0x6127580c` | `0x6127598c` | `0a 00 00 00 f4 11 27 61 08 00 00 00 00 00 00 00 f4 44 27 61 64 4a 27 61` | `0x612711f4` | 8 |
| `0x61283ff4` | `0x61284174` | `0a 00 00 00 e0 f8 27 61 08 00 00 00 00 00 00 00 4c 2c 28 61 bc 31 28 61` | `0x6127f8e0` | 8 |

All three arrays have 143 records (`0x8f`), the same id ordering, and page `10`
at index `16` (`base + 0x180`). For ids `0..0xa` the counts are
`5, 4, 54, 2, 5, 4, 4, 4, 4, 5, 8`, and `+12` is zero in every record.

The array bases have exactly one code immediate each:

| Instruction | Address | Owner |
|---|---|---|
| `MOV 0x611bffb0,a3` | `0x60deaaf3` | My Menu page reader `0x60dea96f` |
| `ADD 0x6127580c,a2` | `0x60eb6746` | `Wizard_2CNL_Checkbox_Viewer` |
| `ADD 0x61283ff4,a2` | `0x60eb93e7` | `Wizard_2CNL_Viewer` |

The wizard ownership is also fixed by nearby log strings:
`Wizard_2CNL_Checkbox_Viewer::Wizard_2CNL_Checkbox_Viewer` at `0x61276d76`,
`Wizard_2CNL_Viewer::Wizard_2CNL_Viewer` at `0x6128cafc`, and
`Wizard_2CNL_Viewer::part_my_menu_add_wiz` / `part_my_menu_popup` at
`0x6128cd5b` / `0x6128cec2`.

**Verdict:**

- **PROVEN:** the canonical row has no live Picture Mode consumer. Its only
  literal consumer is a page record in the array read by the My Menu display
  path. The two duplicate rows are analogous page records in wizard/My Menu
  arrays.
- **PROVEN:** no descriptor row is reached by a code immediate; all three are
  reached only as `desc_ptr` values in page records.
- **INFERRED:** the three arrays are parallel copies of one page schema for
  different My Menu/wizard contexts.
- **Therefore:** no static bridge exists from these six-name rows to the
  Picture Mode SCP/detail renderer. They are template data, not proof of the
  stock Custom six-look picker.

### PROVEN — labels are also produced by a code-based resolver

Function `0x60d1a63c` logs
`[GUI App picmode]:stStillInfo colorToneType = %d` (string at `0x60f897ab`) and
uses jump table `0x60f8a8bc`. The mapped title IDs are:

| `colorToneType` | Title ID | Base-look key |
|---:|---:|---:|
| 1 | `0xcbe` | `0` Vivid |
| 2 | `0xcbf` | `1` Natural |
| 3 | `0xcaf` | `2` Muted |
| 4 | `0xcc0` | `5` Portrait |
| 5 | `0x26a` | `3` Monochrome |
| 6 | `0xca9` | `7` i-Enhance |

This is a separate, code-based label path. It is consistent with the camera
result that repointing page-descriptor name tables did not change visible
labels. It does not by itself identify the interactive six-look picker.

`0xd3` / `0x9d11` is nevertheless the Custom base-look property. PROVEN:

- `0x602c3236` reads SID `0x9d11` through `0x6005fa9c` only after the main GUI
  value read at `0x602c3220` equals `6` (Custom).
- `0x602c4948` shows the mirror pattern on the setter path: when the value being
  written is `6`, it reads `0x9d11` and stores it into the output record at `+1`.

So a correct seven-slot design would still need a per-slot Custom base-look
value, but the page-descriptor rows above are not where that value is rendered.

### PROVEN — `0x611cb4f4` is the detail-SCP list child, not the actuator

Vtable `0x611cb4f4` has five literal occurrences in blob B / expanded runtime:

| Address | Classification |
|---|---|
| `0x60df4528` | vptr install |
| `0x60df45b8` | vptr install in constructor `0x60df45ad` |
| `0x60df45f2` | vptr install in constructor `0x60df45e5` |
| `0x60df47dd` | `CMP` loop bound only; **not** an install |
| `0x60df4bb2` | vptr install in constructor `0x60df4ba6` |

The GUI-keyed chain that reaches it is:

```text
0x60deb2a6   reads source GUI u16
0x60deb356   parent vptr = 0x611c27c8
0x60deb35d   parent +76 = source GUI u16
0x60deb3da   scans 0x611c1f70, stride 12, by parent +76
0x60deb3e9   matched record +4 -> 0x60ddd210(key=3)
0x611942a4   key 3 -> 0x60df44b1
0x60df44cd   calls constructor 0x60df45ad
0x60df45bc   child vptr = 0x611cb4f4
```

The child is a 92-byte list-backed object. Its accessor layout is
`+72 = count`, `+74 = selected index`, `+76 = value list`, `+80 = validator
list`. The parent vtable `0x611c27c8` delegates `+4/+8/+12/+16` to this child.

**PROVEN — stock child list source is `0x611ca080`, not `0x611c9ac4`:**

- All seven stock `0x611c1f70 +4` seeds `{0x45,0x1c,0x32,0x42,0x43,0x46,0x44}`
  miss `0x611cab38[8]`; they take fallback `0x60df46b7`.
- Fallback record `0x611ca0ec` has key `0x44`, list `0x611c997a`, count `8`.
- That list is `0x0677, 0x0678, 0x0679, 0x067a, 0x067b, 0x067c, 0x067d,
  0x067e`.
- `0x611c9ac4` is reached only after seed `8` routes through
  `0x60df4964`. It is not the stock source for these children.

**PROVEN — the actuator is a different object.** Factory `0x60e06206` logs
`[GUI FUNC-SCP] Create_Func_Detail_Scp_Actuator` (string `0x611d6f4b`) and
allocates a `0xf8`-byte object. `0x60e05fae` installs callback `0x60e0783f`
at parent `+0xb4`; string `0x611d746b` is
`[GUI FUNC-SCP] updateActModeDetail()`. The `0x611cb4f4` child is underneath
the GUI/SCP descriptor path, not the actuator object itself.

The visible detail-cell values are a third, separate source:

| Branch | Cell descriptor tables |
|---|---|
| Custom (`GUI == 6`, `SID 0xd3`) | `0x611d6548`, `0x611d65c0`, `0x611d6638`, `0x611d67d0`, `0x611d6820`, `0x611d6848` |
| Non-Custom (`0x60e07b18`) | `0x611d6500`, `0x611d6578`, `0x611d65f0`, `0x611d6800`, `0x611d6830`, `0x611d6668` |

These are distinct from both the child's `+76/+80` lists and the page-descriptor
six-name rows.

**Therefore:** the stock Custom six-look picker is not the page row and is not
the `0x611cb4f4` child list. Those objects are SCP/detail support data. Any
future design still needs a proven live GUI→picker bridge; no such bridge has
been established.

### PROVEN — dispatcher table layout and actual keys

The two relevant dispatchers are **8-byte** `{u32 key, u32 fn}` tables. Earlier
notes that decoded them as 12-byte records and reported keys `0x22` / `0xa`
are retracted.

`0x60ddd1c8` scans `0x6119411c` for `0x46` entries. The decoder shows
`ADD 8,a0` and `CMP 46,d1`. Relevant entries:

| Address | Key | Function | Role |
|---:|---:|---|---|
| `0x61194144` | `8` | `0x60e06206` | Detail SCP actuator factory |
| `0x6119414c` | `9` | `0x60e06236` | RC SCP actuator factory |
| `0x611941dc` | `6` | `0x60deb2a1` | GUI→SCP parent factory |

`0x60ddd210` scans `0x6119428c` for `0x11` entries. The decoder shows
`ASL 3,d1` and `CMP 11,d3`. Relevant entries:

| Address | Key | Function | Role |
|---:|---:|---|---|
| `0x611942a4` | `3` | `0x60df44b1` | SCP list-child constructor factory |
| `0x611942d4` | `9` | `0x60deb2a1` | GUI→SCP parent factory |

So `0x60deb2a1` is reached as key `6` from `0x6119411c` and as key `9` from
`0x6119428c`. The seed chain uses the `key 3` entry at `0x611942a4`; the
Detail/RC actuator factories use keys `8`/`9` in the separate `0x6119411c`
table. These are distinct dispatch stages and must not be conflated.

There are 5 direct `CALL 0x60ddd1c8` sites and 209 direct `CALL 0x60ddd210`
sites. No immediate `MOV 6,d0` was found within 32 bytes before any
`0x60ddd1c8` call, and no immediate `MOV 9,d0` was found within 32 bytes before
any `0x60ddd210` call. The key-`6`/key-`9` source values therefore come from
descriptor/object state, not literal call-site immediates.

### PROVEN — descriptor bridge into `0x60deb2a1`

`0x60e7062d(kind, id)` selects one of 14 kind records at `0x61243ed8`, each
`{u32 kind, u32 table_ptr, u32 count}`. It scans that table at stride 24 for the
record whose first u32 equals `id`, allocates a `0xe4`-byte object, and calls
`0x60e7029d` with a six-u32 copy of the descriptor.

`0x60e7029d` maps that descriptor as follows:

| Descriptor field | Destination / use |
|---|---|
| `+0` | `id` used by `0x60e7062d` lookup only |
| `+4` | object `+8`, then dispatcher `d0` for `0x60ddd1c8` |
| `+8` | copied to stack local; its **address** is passed as `a0` to the dispatcher |
| `+12` | object `+24` |
| `+16` | `d0` for cell-handler dispatch `0x60e08e8b` (table `0x611d7c10`) |
| `+20` | optional callback pointer |

Because `0x60deb2a6` executes `MOVHU (a0),d2`, the value consumed by the
`0x60deb2a1` seed chain is descriptor `+8`, not the record `id`.

A scan of all 14 descriptor tables found records with dispatcher key `6` and
source `+8` equal to each of the seven standard Picture Mode GUI values:

| GUI | Descriptor id | Record address | Descriptor `{+0,+4,+8,+12,+16,+20}` | Seed via `0x611c1f70` |
|---:|---:|---:|---|---:|
| `7` | `0x37` | `0x6123b9a8` | `{0x37,6,7,0x4d,8,0}` | `0x45` |
| `0` | `0x121` | `0x6123d4f0` | `{0x121,6,0,0x4d,0,0}` | `0x1c` |
| `1` | `0x132` | `0x6123d700` | `{0x132,6,1,0x4d,1,0}` | `0x32` |
| `2` | `0x2f` | `0x6123b900` | `{0x2f,6,2,0x4d,2,0}` | `0x42` |
| `5` | `0x39` | `0x6123b978` | `{0x39,6,5,0x4d,6,0}` | `0x43` |
| `3` | `0x11a` | `0x6123b918` | `{0x11a,6,3,0x4d,3,0}` | `0x46` |
| `6` | `0x36` | `0x6123b990` | `{0x36,6,6,0x4d,7,0}` | `0x44` |

This is a **PROVEN data bridge** from top-level GUI descriptors into the
already-proven `0x60deb2a1 → 0x611c1f70` seed chain. It is the first concrete
source for the seven source values; earlier "d0 comes from object/stack state"
is now refined to "comes from descriptor `+8`".

It is still **INFERRED**, not proven, that these seven records are the visible
Picture Mode SCP cells. Other key-`6` records exist for source values `4`, `8`,
`0xd`, `0xa`, `0xb`, `0xc`, `0x10`, ..., so key `6` is a generic GUI-child
factory, not a Picture Mode-exclusive marker. For example, source `0xd` is
record `0x6123d760` / id `0x14a`; its `+16` handler key `0xd` maps to
`0x60e23b66`, whose nearby strings include
`Legacy_Detail_Scp_Viewer::Update Digital ND`. That confirms an SCP viewer path
but does not identify the seven-look picker.

### PROVEN — no live caller reaches the seven key-`6` descriptors

A full xref audit of `0x60e7062d` found **73 direct `CALL` sites** and **no
data-pointer/vtable reference** to the function itself, so there is no indirect
entry path. The immediate `(kind, id)` pairs at the direct sites are:

- kind `8` with ids `0x24e`, `0x253`, `0x267` (twice), `0x24f`, `0x246`, `0xb9`,
  `0xb8`, `0x162`, `0x21b`, `0x197`, `0x198`, `0x1d7`.
- kind `0x11`, `0x12`, `0x14`, `0x1a`, `0x1b`, `0x1c`, `0x1e`, and other kinds.

**None** of the seven key-`6` descriptor ids
`{0x2f, 0x36, 0x37, 0x39, 0x11a, 0x121, 0x132}` appears at any direct call
site. The dynamic call sites were decoded individually:

| Call site | Source of `(kind, id)` | Result |
|---|---|---|
| `0x60e6ea8f`, `0x60e6ec1a` | table `0x6123a64c` | only kind `8` ids `0x164`, `0x165`, `0x166` |
| `0x60e7ea89`, `0x60e7f61a` | global `0x61ea0508` | kind `0x12`, mapped by `0x60ed9817` to `0x60d`/`0x60e`/`0x685`..`0x689` |
| `0x60e9da5c` | global `0x61ea0558` | kind `0x12`, recording-setup ids |
| `0x60e80d7b`, `0x60e80dd4` | immediate/table | kind `0x1c`, not kind `8` |
| object-field callers (`0x60ea5e15`, `0x60ea626a`, `0x60ea63de`, `0x60ea6d81`, `0x60ea7095`, `0x60ea711e`, `0x60ea762f`, `0x60ea7b0a`, `0x60ea8212`, `0x60ea8c20`, `0x60ea9e0c`, `0x60ea9f58`, `0x60eaa0b7`) | generic wrapper arguments | enclosing functions are warnings, initial settings, Live View direct menu, recording setup, and progress bars; none tied to Picture Mode |

The separate 48-entry table `0x6123b450` consumed by `0x60e7020c`,
`0x60e71b1b`, and `0x60e71c60` is an `IGui_Controler` control map
`{control_id, actuator_id, viewer_id}`. It special-cases actuator `55` (`0x37`)
and otherwise feeds `0x60ddd1c8`; it contains no actuator key `6` or `9` and
does not reach the seed chain. It is not the descriptor table above.

**Conclusion:** the seven key-`6` descriptor records are data-only under all
statically reachable call paths examined. No live GUI → `0x60deb2a1` source for
those records has been proven. This closes the descriptor-bridge route as a
viable static path to the real picker; it is not a basis for a build.

---

## SCP seed path and why `0x2b00` is unsafe

Main-GUI → SCP seed chain:

```text
0x60deb2a1  reads source GUI u16
0x60deb34d  stores it at parent +0x4c
0x60deb3cd  scans 32 records at 0x611c1f70, stride 12
0x60deb3e5  passes record+4 with dispatcher key 3
0x6119428c  key 3 -> 0x60df44b1
0x60df45ad  stores the u16 seed at child +0x40
0x60df4622  scans 61 records at 0x611cab38 by child +0x40
  key 8 -> 0x60df4964
  no matching key -> CALL 0x60df46b7 (fallback-list builder)
```

PROVEN:

- Stock Custom is the GUI-6 record `0x611c1fb8`; its `+4` seed at
  `0x611c1fbc` is `0x0044`. Stock seven seeds are
  `{0x45, 0x1c, 0x32, 0x42, 0x43, 0x46, 0x44}`.
- `0x611cab38` has key `8` -> `0x60df4964`, but no key `0x44`. Stock Custom
  therefore takes the fallback at `0x60df46b7`.
- `0x611ca080`, stride 12, layout `{u32 key, u32 list_ptr, u32 count}`, has
  record `0x611ca0ec` for key `0x44`: list `0x611c997a`, count `8`, values
  `0x0677..0x067e`. There is no key `8` in `0x611ca080`.
- The `0x677..0x67e` values are used as u16 lookup keys in `0x611cad20`. The
  only real keys before the `0x0c80` sentinel are `0x000a`, `0x035c`, and
  `0x044a`, so none match. The shared tail `0x60df48ab..0x60df4961` then sets
  enable/selected flags from `0x6085c41b`.
- `0x60df4779` requires child `+0x40 == 0x42` before entering the
  `0x611cb474` dispatch block. Stock Custom seed `0x44` skips that block. Its
  key `8` is a different function (`0x60df4853`, a SID getter thunk), not
  `0x60df4964`.
- Changing all seven `0x611c1f70 record +4` seeds to `8` produced the
  `0x2b00` boot loop. The patch changed data; the resulting
  `0x611cab38[8]` dispatch is an indirect call through the recorded function
  pointer, not a literal `JMP`.
- `0x60df4964` reads only SID `0xd3` through the setting-controller getter at
  `0x60df498f`; it never reads the GUI word. It scans six rows at `0x611c9ac4`
  with layout `{u16 key, u16 count, u32 value_list, u32 validator_list}` and
  keys `{7,0,1,2,5,3}`. On a match it allocates/copies the value and validator
  lists into child fields `+76/+80` and sets `+72/+74/+84/+86`. The keys are
  base-look values, not GUI modes; GUI `6` identifies Custom mode itself, so no
  key `6` row is expected.
- With no row match, child `+72` remains `0`, `+74` remains `0xffff`, and
  `+76/+80` remain null. The no-match exit is `0x60df49f8..0x60df49fd`.
- All scans in the builder are bounded; key `8` is non-null; the controller and
  validator vtable slots used here are non-null. There is no recursion and no
  out-of-bounds table access in this builder.

DISPROVED:

- Stock seed `0x44` does **not** reach builder `0x60df4964` through
  `0x677..0x67e`, `0x611cb474`, or `0x611cad20`. That intermediate hypothesis
  was false.
- `0x2b00` did not patch a literal jump to builder `8`; it patched seven seed
  words consumed by an existing data-driven dispatcher. The semantic redirect
  to `0x60df4964` is still proven.

INFERRED, high confidence:

- The `0x2b00` boot loop is most likely caused by the semantic redirect into
  `0x60df4964`, whose live `0xd3` dependency is wrong for a top-level seed
  child. The raw default word for `0xd3` at `0x604f4494` is `0xfb45`, which is
  not one of `{7,0,1,2,5,3}`, so an unsupported live value at boot could leave
  an empty/sentinel child. A semantic mismatch with legacy child keys is an
  equally plausible hypothesis.

NOT PROVEN:

- The exact faulting instruction. There is no crash dump or dynamic trace.
- Any narrower seed variant is safe. Leaving GUI 6 stock does not make all
  seven slots reach `0x60df4964`; appending a new builder key is not free
  because `0x611cad20` is already a live table, and any new key that calls the
  same builder preserves the invalid-`0xd3` dependency. Gate verdict: do not
  build a seed-8 variant.

---

## Hardcoded `0xd3` consumer triage

A static-only scan of `/private/tmp/runtime_disasm.txt` using the immediate
encodings in `/private/tmp/d3bytes.txt` found **97 true `0xd3` immediate hits**:
`2c d3 00`, `2d d3 00`, and `fa c8/c9/ca/cb d3 00`. No `fc cX d3 00 00 00`
forms were found. Address-like `MOV d0,(0xd3)` token hits were excluded as
memory-address false positives. The corrected MN103 `F1` operand semantics do
not change any role below.

| Group | Addresses | Role | Confidence | Disposition |
|---|---|---|---|---|
| Core base-look readers | `0x60df4964` (`0x60df498f`); `0x60df7837` (`0x60df786d`); `0x60e0783f` (`0x60e079c3`); `0x60eddcfc`, `0x60ef723b/73c5/7496/7509` → `0x60f0c77e` | Read SID `0xd3`, then branch on `{7,0,1,2,5,3}` for SCP rows, virtual IDs, effect masks, or option visibility. | PROVEN | **Must carry a per-slot base-look value.** With stock `0xd3`, every new slot reads the same base look. |
| Cached Custom-gated getter | `0x60e1a647/695/7b3/804`, `0x60e1b5dc/688/733/7db`, `0x60e1c3a7`, `0x60e254bb/564/60e/6a9` | Check main mode `0x6f == 6`, then read `0xd3` to select UI/resource strings. | PROVEN guard + use; policy INFERRED | **Conditional.** Needs a per-slot value only if new slots are also presented as main mode `6`. |
| Low-level mirror / SID field | `0x6060b662` → RAM `0xa2723bcc`; `0x60ea25f8` | Mirror `0xd3` into RAM or write a hardcoded SID field into 16-byte records. | PROVEN call pattern; downstream impact INFERRED | **Per-slot SID/delivery**, not a base-look value. Downstream readers of the mirror would otherwise see stock `0xd3`. |
| Direct object-table helpers | `0x60d46b5e/783d` via `0x60d45d45`; `0x60d5e4b2/e8ea/ea45` via `0x60d5e389`; `0x60d70918/716ea/717d2` via `0x60d707d5`; `0x60d91cda` via `0x60d91951`; `0x60da2f50/89` via `0x60da095e` | Object/list builders keyed by SID; bypass the canonical getter. | PROVEN call pattern; impact INFERRED | **Coverage gap.** Needs new SID entries, not a per-slot base-look value. |
| Setter validation / SID routers / range checks | `0x60d082b9/e1`; `0x60e79535/9622/99f3/9aa3/ada6`; `0x60ea3eb2`; `0x60eedbb4`; `0x60dbed67`; `0x6022d937/e3cd`; `0x60434256`; `0x60614bb0`; `0x60023133`; `0x6006d163/d1b4/d585/d5b8/d5e8/de4b` | Compare SID identity or use `0xd3` as a validity bound. No base-look value is consumed. | PROVEN | **Stock identity/range.** Leave stock. |
| Metadata / enum / state | `0x6094a1e7/a2cf`; `0x60d42dba`; `0x60d59e39`; `0x60375ad6`; `0x60860441`; `0x60edca3b`; `0x60185f31/862c7`; `0x60413b58`; `0x6006dcf0`; `0x60a7daf0`; `0x60def8aa/fa5a`; `0x60e3008c` | Getter consistency checks, enum thunks, notification wrappers, and global SID/mode state. | PROVEN / INFERRED mixed | **Stock identity/state.** New slots carry their own SID; no base-look payload here. |
| Logging / trace / format | `0x600f14cc`; `0x60109234`; `0x601385d2`; `0x60339198/a7`; `0x60804e1a`; `0x60c7f2f2`; `0x614905c8/d1`; `0x6149108c/95`; `0x614b17bb/c8`; `0x6017966a`; `0x6060c8da/c904`; `0x6060d0e8/d112`; `0x60d6454e`; `0x60d6b723`; `0x60a1229d`; `0x6085051c/508f7`; `0x608bea66`; `0x608d17df`; `0x61345485`; `0x614a53f4` | Numeric SID argument to log, event, assert, notify, or format helpers. | PROVEN for call pattern; INFERRED for message content | **No change.** Not functional base-look consumers. |

Bottom line:

- **PROVEN:** four core groups read `0xd3` as a base-look value:
  `0x60df4964`, `0x60df7837`, `0x60e079c3`, and the `0x60f0c77e` readers.
- **PROVEN guard / INFERRED policy:** the `0x60d00909` groups need per-slot
  values only if new slots are exposed as main mode `6`.
- **INFERRED coverage gaps:** `0x6060b662`, `0x60ea25f8`, and the direct
  object-table helpers need per-slot SID/mirror delivery, not a base-look value.
- **PROVEN:** remaining hardcoded `0xd3` sites are stock-identity checks,
  ranges, enums, state, or logging. Leaving those on stock `0xd3` is consistent
  with static evidence.
- This completes static classification. Runtime behavior remains pending, and
  no build is authorized.

---

## Emulator execution evidence (stock E139 1.6, no patch, no poke)

All results in this section come from the portable om-emu run against the
verbatim official E139 1.6 blocks, with `--nvram off` and `OM_FW_DIR` set so the
firmware's own setting-name table is resolved. They are **PROVEN execution
evidence inside om-emu**. They are not camera proof of reset boot, updater
acceptance, flash safety, real timing/interrupts, or sensor/ISP pixels. No
replacement build was made or flashed.

### PROVEN — the real standard Picture Mode page uses kind `0xe`, id `5`

The modeled standard-menu navigation is:

```text
wait:1500 s1 wait:1200 menu wait:500 right wait:150 down wait:150 right wait:500
```

This opens the visible seven-row list
`i-Enhance, Vivid, Natural, Muted, Portrait, Monochrome, Custom`.

A break at `0x60e7062d` on list open captured:

```text
d0=0x0000000e  d1=0x00000005  d2=0x00000005  d3=0x0000000e
a0=0x61b0f420  a2=0x61b0f420  a3=0x61b0f424
mdr=0x60ea6d88
```

So the live call is `0x60e7062d(kind=0xe, id=5)`. The kind record at
`0x61243ed8` is `{kind=0xe, table=0x6123ed80, count=0x8f}`.

A break at `0x60e7029d` captured:

```text
d0=0x00000005  d1=0x00000000  d2=0x0000000f  d3=0x0000008f
a0=0x61b11df0  a1=0x61ae8144  a2=0x61b11df0  a3=0x6123ef00
mdr=0x60e706a3
```

Correction to earlier note: `a3 = 0x6123ef00` is **row pointer + 24** after the
six-u32 copy loop at `0x60e7068d..0x60e70699`. It is not the matched record.
The matched record is `0x6123eee8`:

```text
0x6123eee8 = {5, 0x16, 4, 0x34, 2, 0}
```

The bytes formerly read at `0x6123ef00` are the *next* row, `id=0x8d`:

```text
0x6123ef00 = {0x8d, 0x16, 0xc4, 0x34, 3, 0}
```

At return from `0x60e7062d`, the allocated `0xe4`-byte object at `0x61b11df0`
contains `+0=0x61b11ee0`, `+4=0x61b12080`, `+8=0x16`, `+12=0x34`,
`+16=0x30`, and `+20=0x61b0c050`. This is the live object built from the
kind-`0xe` id-`5` descriptor.

No execution hit occurred at `0x60deb2a1`, `0x60df4964`, or `0x60d1a63c` while
opening this list. A consolidated trace over
`0x60e7062d,0x60e7029d,0x60deb2a1,0x60df4964,0x60d1a63c,0x60e079ae,0x60e0783f,0x602eef39`
recorded hits only at `0x60e7062d`/`0x60e7029d` on menu/list-open steps and at
`0x602eef39` on the `ok` selection step; the three rejected sites and both
detail-actuator sites had zero hits. Combined with the static xref audit above,
the rejected key-`6` descriptor bridge and the SID-`0xd3` base-look builder are
**not** the real seven-row list renderer.

### PROVEN — caller chain is generic GUI menu construction

The dynamic return addresses and matching static decode give this chain:

```text
menu builder loop at 0x60ea402a
  -> dispatcher 0x60ea595a over 16 eight-byte records at 0x6125872c
     id 5 -> 0x60ea5b4f
  -> 0x60ea5c43 / 0x60ea5b4f wrappers with vtable 0x612587e0
  -> 0x60e7062d(0xe, 5)
```

A second wrapper, `0x60ea6d6b`, installs vtable `0x6125a9fc` and also calls
`0x60e7062d(kind, id)`; the `mdr=0x60ea6d88` hit is its return site. The
`mdr=0x60ea6998` hit is the return of wrapper `0x60ea6979`, which allocates an
8-byte object and calls `0x60ea6d6b(d0=kind, d1=id)`. The menu builder at
`0x60ea402a` stores 16-byte records at object `+16` and uses the string
`0x612583ea`, `[GUI App]:MENU_DEPTH_NUM Overflow! current_depth:%d`, on depth
overflow. The `mdr=0x60ea6c5f` hit is an indirect vtable-`+8` callback on this
generic menu object, not the detail actuator. The `mdr=0x60821ee8` hit lies in
function `0x60821e77`, whose nearby strings are `HLS_SES` (`0x60b1a67c`) and
`HLS_ISS` (`0x60b1a674`); it is an H/S/M item-enable condition callback, not a
Picture Mode selector write.

Therefore the kind-`0xe` id-`5` path is **PROVEN to be a generic GUI menu/list
construction path**. It is not evidence for the My-Menu page records, the
key-`6` descriptor rows, or the detail actuator.

### PROVEN — the live selection variable is SID `0x6f`

The firmware name table in official block 2 contains 1948 names. Relevant IDs:

| SID | Firmware name |
|---:|---|
| `0x6f` | `MODE_COLORTONE` |
| `0xd3` | `MODE_CUSTOM_COLORTONE` |
| `0x136` | `MODE_TONE_I_FINISH` |
| `0x137` | `MODE_TONE_VIVID` |
| `0x138` | `MODE_TONE_NATURAL` |
| `0x139` | `MODE_TONE_FLAT` |
| `0x13a` | `MODE_TONE_SOFT` |
| `0x13b` | `MODE_TONE_MONOCHROME` |

There is no setting named `MODE_PICTURE`; a literal `setting:MODE_PICTURE` query
is rejected by the firmware's own name table.

Broad scans of SIDs `100..220` around both modeled selection gestures found one
changed setting in each case:

```text
main_dial:+1 in SS_MENU_LV/ID_ST_MENU_FUNC_DIRECT: 0x6f 1 -> 2
down + ok in the standard seven-row list:          0x6f 1 -> 2
```

`0xd3` did not change in either scan. Earlier scans of `850..950`, including
`0x380..0x385` (`MODE_COLORTONE_DIAL*`), found no changes.

A trace at the canonical setter `0x602eef39` shows both gestures write the
raw pipeline value `3` to SID `0x6f`:

```text
trace 0x602eef39, direct dial:  d2=0x0000006f  d1=0x00000003
trace 0x602eef39, menu OK:      d2=0x0000006f  d1=0x00000003
```

The `0x6f` validator reverse-maps pipeline `3` to GUI value `2` (Muted), which
matches the getter's `1 -> 2` result. So in these live paths the Picture Mode
choice is carried by `0x6f` alone; `0xd3` remains the separate Custom base-look
property.

### PROVEN — the Custom detail page is a different kind-`0xe` page

From the seven-row list, `right` opens a detail page using the same generic
`0x60e7062d` builder with ids `8..0xc`. Each break's `a3` is the matched row
plus `0x18`, so subtracting `0x18` gives:

| List slot | `0x6f` getter | Detail id | Matched descriptor | Descriptor |
|---:|---:|---:|---|---|
| 0 | `1` | `8` | `0x6123eea0` | `{8,0x16,7,0x34,6,0}` |
| 1 | `2` | `9` | `0x6123ee88` | `{9,0x16,8,0x34,7,0}` |
| 2 | `5` | `0xa` | `0x6123ee70` | `{0xa,0x16,9,0x34,8,0}` |
| 3 | `3` | `0xb` | `0x6123ee58` | `{0xb,0x16,0xa,0x34,9,0}` |
| 4 / Custom | `6` | `0xc` | `0x6123ee40` | `{0xc,0x16,0xb,0x34,0xa,0}` |

Only id `0xc` (Custom) hit `0x60df4964`; ids `8..0xb` did not. So the
SID-`0xd3` base-look builder is reached from the **Custom detail page**, while
the main seven-row list and the other four detail pages use different pages.

### PROVEN — `0x60df4964` maps SID `0xd3` to one of six base-look arrays

A consolidated Custom-detail-open trace recorded:

```text
0x60e7062d(kind=0xe, id=0xc)
  -> 0x60e7029d with a3=0x6123ee58 (matched row 0x6123ee40)
  -> 0x60df4964 with d0=0x60df4964, d3=8, a0=0x61b13eb0
```

At `0x60df498f` the function calls the canonical getter path for SID `0xd3`,
then scans six 12-byte rows at `0x611c9ac4`:

```text
{key, count, array1, array2}
{7, 6, 0x611c9a60, 0x611c9a82}
{0, 5, 0x611c9a6c, 0x611c9a8e}
{1, 5, 0x611c9a6c, 0x611c9a98}
{2, 5, 0x611c9a6c, 0x611c9aa2}
{5, 5, 0x611c9a6c, 0x611c9aac}
{3, 6, 0x611c9a76, 0x611c9ab6}
```

The arrays are SID lists. Decoded with the firmware's own setting names:

| `0xd3` key | Base look | Array 1 | Array 2 |
|---:|---|---|---|
| `7` | i-Finish | `0xd3,0xce,0xcd,0xcf,0xd0,0x134` | `0xd3,0x12c,0x12b,0x12d,0x12e,0x12f` |
| `0` | Vivid | `0xd3,0xce,0xcd,0xcf,0xd0` | `0xd3,0xb9,0xb8,0xba,0xbb` |
| `1` | Natural | `0xd3,0xce,0xcd,0xcf,0xd0` | `0xd3,0xbd,0xbc,0xbe,0xbf` |
| `2` | Flat/Muted | `0xd3,0xce,0xcd,0xcf,0xd0` | `0xd3,0xc1,0xc0,0xc2,0xc3` |
| `5` | Soft/Portrait | `0xd3,0xce,0xcd,0xcf,0xd0` | `0xd3,0xc5,0xc4,0xc6,0xc7` |
| `3` | Monochrome | `0xd3,0xce,0xcd,0xd1,0xd2,0xd0` | `0xd3,0xc9,0xc8,0xca,0xcb,0xcc` |

This is the real six-look Custom base mechanism. Earlier "seed-8" work scanned
`{7,0,1,2,5,3}` statically; this section shows the live getter and the exact
arrays it selects.

### PROVEN — the Custom six-look picker changes SID `0xd3` through the canonical setter

On the Custom detail page, `right` on the Picture Mode row opens the six-look
picker (`i-Enhance, Vivid, Natural, Muted, Portrait, Monochrome`). Moving down
five rows and pressing `ok` changed the getter result for `0xd3` from `1` to
`0`, and the Custom detail label from Natural to Vivid.

A trace of `0x602eef39` during that selection showed a `d2=0xd3` write followed
by the compound setter loop. The SIDs observed in the setter loop include:

```text
0x7, 0x8, 0x3b, 0x69, 0x82, 0x83, 0x9f,
0xcd, 0xce, 0xcf, 0xd0, 0xd1, 0xd2, 0xd3,
0x132, 0x134, 0x6f3, 0x6f5, 0x703, 0x704
```

with names such as `MODE_SHARP`, `MODE_CONTRAST`, `MODE_TONE`,
`MODE_MONOTONEFILTER_CUSTOM`, `MODE_CUSTOM_SHARP_VIVID`, and
`MODE_TONE_REV_CUSTOM`. The caller stack includes `0x602cbb10` (compound setter
loop), `0x602ca6ae` (`CALL 0x602cb975`), `0x608d60a1`, `0x608a9931`, and
`0x60df85c8`, all decoded from the static image.

### Gate impact

- **PROVEN in emulation:** the visible seven-row page is built by the generic
  kind-`0xe` id-`5` menu path, not by the key-`6` descriptor bridge or the
  SID-`0xd3` builder.
- **PROVEN in emulation:** both direct-dial and standard-menu selection change
  only SID `0x6f`; the raw write is a pipeline value and the getter reports the
  validator's GUI value.
- **PROVEN in emulation:** the SID-`0xd3` builder is reached only from the
  Custom detail page (detail id `0xc`). The other standard detail pages use
  ids `8..0xb` and do not call it.
- **PROVEN in emulation:** the Custom six-look picker writes `0xd3` through the
  canonical setter and expands into a fixed compound bundle of picture-tuning
  SIDs.
- **INFERRED:** a seven-slot Custom-container design must make all seven detail
  pages use the Custom base-picker/d3 path and provide seven independent copies
  of the `0xd3` arrays and compound bundle. The stock firmware shares one
  `0xd3` across all slots, so per-slot independence does not exist today.
- **NOT PROVEN:** reset boot, physical updater path, flash safety, hardware
  timing, or ISP output. None of these emulator observations authorizes a
  build or camera test.

---

## INFERRED route that preserves Gradation

This is a research candidate only. It is **not approved, not built, and not
camera-proven**.

### Principle

Keep `0x136`–`0x13b` byte-for-byte stock. Add separate per-slot base-look
storage and separate Custom picker descriptor rows, then make the existing
getter/setter hook and detail banker read/write those new SIDs.

### Candidate shape

1. The previously proposed high-SID pool is **PROVEN UNSAFE and rejected**.
   Canonical property lookup at `0x602eeff9` supports only
   `0x0000..0x0753`, `0x0bb8..0x0bd7`, `0x0fa0..0x0fb6`, `0x1194..0x11a9`,
   `0x2710..0x277f`, and `0x3a98..0x3bac`. The six high SIDs
   `0x1c13,0x1c14,0x1f27,0x1f2a,0x1f30,0x1f43` are outside every supported
   range, have zero property entries, and have no registry/converter records.
   Do **not** use the old bank bytes:

   ```text
   14 1c 27 1f 2a 1f 43 1f d3 00 30 1f d3 00 13 1c
   ```

   An interim replacement pool is **INFERRED, not build-approved**:

   | GUI | SID |
   |---:|---:|
   | `0` | `0x0259` |
   | `1` | `0x074c` |
   | `2` | `0x0213` |
   | `3` | `0x02fe` |
   | `5` | `0x0343` |
   | `7` | `0x05a1` |
   | `4`, `6` | `0x00d3` |

   Corresponding bank bytes at `0x600d8800`:

   ```text
   59 02 4c 07 13 02 fe 02 d3 00 43 03 d3 00 a1 05
   ```

   Each low SID has a registry record, a unique signed-byte property key with
   `{key,0}`, and a `{key,1,0}` key descriptor; no decoded canonical-accessor
   immediate calls were found. Remaining validator-list and descriptor-region
   u16 hits are not fully classified. The final static clean-SID audit
   completed: 36 candidates had zero canonical accessor-context SID immediate
   hits, and 30 survived the `{key,1,0}` key-descriptor gate. All six selected
   low SIDs are in that clean set, and none has a descriptor row keyed by the
   SID. `0x057b` remains excluded because its `0x5951` key overlaps the `v3000`
   H/S/M pool; `0x0133` fails because `0x6791` maps to `{0x6791,1,1}` at
   `0x600a26d0`. The hardcoded `0xd3` consumer triage is now complete and is
   recorded above: the core base-look readers are classified, while the
   remaining sites are stock-identity checks, ranges, enums, state, logging,
   or per-slot SID/mirror delivery. Validator-list behavior and runtime
   effects remain untested, so the pool is still research candidate only.

2. Synthesize six new Custom picker descriptor rows from the stock
   `0x611bb9c8` template, changing only the row key and name pointer to the
   isolated `0x600d8a00` name table. Candidate allocation starts at
   `0x600d8b00`, in verified free padding.

3. Repoint descriptor page records near `0x611c0000` instead of touching the
   Gradation rows. **This step remains unproven and is not build-ready.**
   - Direct byte dump and the `0x60dea96f` decode confirm records start at
     `0x611bffb0`, stride 24, with layout
     `{u32 page_id, u32 desc_ptr, u16 count, u16 zero, u32 list2_ptr,
     u32 aux_ptr, u32 list3_ptr}`.
     `desc_ptr` is a 36-byte descriptor list. `list2_ptr` and `list3_ptr` are
     12-byte row lists. `aux_ptr` is not read by the located type-8 path. The
     competing `{p8_count,...}` layout beginning at `0x611c0090` was an
     off-by-`0x10` misread and is discarded.
   - Page records: id `4` @ `0x611c00a0` (`row_ptr=0x611bb620`, count `5`),
     id `5` @ `0x611c00b8` (`0x611bb6d4`, `4`), id `6` @ `0x611c00d0`
     (`0x611bb764`, `4`), id `7` @ `0x611c00e8` (`0x611bb7f4`, `4`), id `8`
     @ `0x611c0100` (`0x611bb884`, `4`), id `9` @ `0x611c0118`
     (`0x611bb914`, `5`), id `10` @ `0x611c0130` (`0x611bb9c8`, `8`).
     Row stride is 36; for ids `4..9`, `row_ptr + 36*count` equals the next
     page's `row_ptr`. Page `10` ends at `0x611bbae8`, before the next located
     page record's `row_ptr=0x611bbe54`.
   - `aux_ptr` (`+16`) advances by 8 from page `2` (`0x611bec88`) through page
     `10` (`0x611becc8`), so those arrays are adjacent, not overlapping. The
     earlier Art Filter overlap claim was based on the misaligned dump and is
     discarded. `list3_ptr` (`+20`) advances by `0x30` from `0x611bf0b8` through
     `0x611bf238` for pages `2..10`. `list2_ptr` (`+12`) is zero for pages
     `0..10` and page `0x16`, but nonzero for the type-8-selected pages starting
     at `0x611c0160`.
   - Pages `4..10` contain row keys `127/128/129/136/12a`, `75/76/77/137`,
     `78/79/7a/138`, `7b/7c/7d/139`, `b5/b6/b7/13a`, `7e/7f/80/81/13b`, and
     `d3/cd/ce/cf/d0/134/d1/d2`.
   - Page `9` does **not** contain `0xd3`; the canonical Custom row is the first
     row of page `10`.
   - The row lists are contiguous, so appending in place is unsafe. Only
     copy-then-repoint is structurally coherent.
   - The only proven generic reader of the `0x611bffb0` array is `0x60dea96f`,
     and its located type-8 rows select pages `11,12,13,14,15,17,132`, not
     `4..10`. No static xref proves what consumes pages `4..10`.
   - Pages `4..10` all have `list2_ptr = 0` at `+12`, while every
     type-8-selected page has a nonzero `+12` pointer. Feeding pages `4..10` to
     this reader with count > 0 would dereference null in the secondary-list
     loop. Copy-then-repoint does not fix that; a build would have to synthesize
     valid secondary lists, which is unproven.
   - GUI order `7,0,1,2,5,3,6` to page ids `4..10` remains unproven.
   Therefore this step is **not build-ready**.

4. Keep from Probe A / `0x3200` only what is still justified:
   - seven distinct `{6,i}` validator entries at `0x604bc4f4 + 0x40*i`;
   - ALT `0x604ae834` unchanged;
   - canonical getter/setter hooks at `0x602eeed6` / `0x602eef39`;
   - detail actuator force at `0x60e079ae`;
   - detail banker at `0x600d8840`;
   - isolated six-name table at `0x600d8a00`.

### Explicitly forbidden in any later build

- No `0x611c1f70 record +4` seed change to `8`.
- No modification of `0x611cab38` key `8`.
- No use of the rejected high-SID pool `0x1c13/14`, `0x1f27/2a/30/43`.
- No cloning of `{0x9d11,0}` to multiple SIDs.
- No repointing of `0x136`–`0x13b` validators, descriptors, or property entries.
- No mirroring of `0x136`–`0x13b` to `{0x9d11,0}`.
- No Art Filter slots, no new main-menu slot, no literal EXIF patch.
- No allocation in `0x600d7000`–`0x600d7800`.

---

## Gates before any `0x3300` build

1. Prove the GUI-order-to-page-id mapping for pages `4..10`.
   **Gate result: NOT PROVEN.** The order `{7,0,1,2,5,3,6}` exists as row keys,
   not page ids, in page-2 row list `0x611bae04`, stride 36. Page-2 record is
   `0x611c0070`. The same sequence appears in validator/ALT-style data such as
   `0x604ae834`, but no static bridge to page ids `4..10` was found.
2. Prove what consumes the page records at `0x611bffb0`.
   **Gate result: NEGATIVE for the Picture Mode route.** The 24-byte layout is
   confirmed and decoded exactly above. The only exact xref to the array base
   is `0x60deaaf1` inside `0x60dea96f`, and all four call sites are PROVEN by
   log strings to be My Menu display functions. They pass property-derived
   source keys, not a GUI slot or page id. The selector `0x611c0fb4` (stride
   12, `0xce` entries) uses type `8` to select pages `11,12,13,14,15,17,132`;
   no entry selects `4..10`, and key `0x6f` is type `0`. The reader consumes
   `+4` descriptor pointer (stride 36), `+8` u16 count, `+12` second row-list
   pointer (stride 12), and `+20` third row-list pointer (stride 12); it does
   not read `+16`. Every type-8-selected page has nonzero `+12`, while pages
   `4..10` have `+12 = 0`. A corrected scan of the expanded runtime image found
   no literal code xrefs to those page fields. INFERRED: pages `4..10` are My
   Menu pages; no Picture Mode GUI bridge to them is proven. The
   descriptor-row trace above confirms this independently: all three copies
   of the page-10 Custom row are reached only from My Menu / `Wizard_2CNL`
   page arrays.
3. Finalize the clean-SID pool: registry records, validator records, property
   table entries, defaults, and converter behavior. **Gate result: high pool
   REJECTED; replacement static-clean but INFERRED; behavioral gate pending.**
   - The old pool is PROVEN UNSAFE: all six SIDs are outside the canonical
     property ranges at `0x602eeff9`, so `{key,index}` resolves to zero and
     getter/setter property access is skipped. They also have zero property
     entries and no registry/converter records.
   - Registry base is `0x604da438`, stride 20, count `0x58e`. Appending records
     would require count patches at `0x602dc792` (`0x58e`) and `0x602cc4e4`
     (`0x144`).
   - The low pool `{0x0259,0x074c,0x0213,0x02fe,0x0343,0x05a1}` has valid
     property/registry/key-descriptor mechanics and no decoded canonical
     accessor xrefs. The completed static audit found 30 clean candidates; all
     six selected SIDs are in that clean set. The hardcoded `0xd3` consumer
     triage is complete; runtime behavior of validator lists and the
     candidate SIDs is still untested. Do not build from this pool without
     explicit approval and a completed gate.
4. Reject seed-8 variants. **Gate result: NOT PROVEN SAFE.** Stock Custom seed
   `0x44` uses the `0x60df46b7` fallback list `0x677..0x67e` and does not reach
   builder `0x60df4964`. `0x2b00` replaced seven seeds with `8`, causing the
   data-driven `0x611cab38[8]` dispatch into that builder and bypassing the
   fallback. `0x60df4964` reads SID `0xd3`, scans the six base-look rows keyed
   `{7,0,1,2,5,3}`, and never reads the GUI word. The boot loop is INFERRED to
   come from an empty/sentinel child or semantic mismatch when `0xd3` has no
   supported value at startup; the exact faulting instruction is not proven.
   No subset-seed or new-builder-key variant is proven safe. Do not build a
   seed-8 route.
5. Prove that adding a cloned Custom row to a page does not collide with Art
   Filter or unrelated SCP pages. **Gate result: PARTIAL / BLOCKED.** Row counts
   are the `+8` fields (`5,4,4,4,4,5,8`), descriptor stride is 36, and
   descriptor lists are contiguous, so in-place append is unsafe. Copy-then-
   repoint isolates descriptor boundaries but does not fix the `+12 = 0`
   second-list blocker in `0x60dea96f`: pages `4..10` lack the nonzero secondary
   row list that all type-8-selected pages have. `+16` arrays advance by 8 and
   `+20` arrays by `0x30`; both are adjacent/non-overlapping. No documented Art
   Filter name list overlaps these ranges. Duplicate-key behavior and behavioral
   safety remain unproven.
6. Verify byte budget and existing allocations. **Gate result: free-space facts
   PROVEN; byte estimates STALE after corrected page layout.** Official
   plaintext/runtime contain all-`0xff`
   runs `0x600d24f0..0x600d7fff` and `0x600d8010..0x600dffff`. Existing claims
   are bank `0x600d8800..0x600d880f`, banker `0x600d8840..0x600d885d`, getter
   stub `0x600d8900..0x600d8936`, setter stub `0x600d8980..0x600d89b6`, name
   table `0x600d8a00..0x600d8a47`, filename guard from `0x600d8ff0`, filename
   values `0x600d9000..0x600d9225`, ISO values `0x600d9270..0x600d9323`, ISO
   stub `0x600d9400..0x600d947f`, and art curves from `0x600d9600`. The old
   budget figures counted only 36-byte descriptor lists and are stale. With
   count sum `5+4+4+4+4+5+8 = 34`, descriptor copies alone need
   `34*36 = 1224` bytes, ending at `0x600d8fc8` from `0x600d8b00`. Adding the
   currently missing 12-byte secondary list needs another `34*12 = 408` bytes
   and ends at `0x600d9160`, crossing the `0x600d8ff0` guard and entering the
   `0x600d9000..0x600d9225` filename claim. Adding the copied 12-byte tertiary
   list ends at `0x600d92f8`; also copying the unread `+16` array ends at
   `0x600d9490`, inside the ISO stub. This gate authorizes no build.
7. Keep the getter/setter recursion guard and ensure all clean-SID paths use
   the canonical accessor or the proven direct-site banker only. Still pending.
8. Rebuild deterministically, run `python3 tools/olyfw.py verify`, verify all
   block checksums, blob-B round-trip, exact diff, and reserved-region check.
9. Obtain explicit user approval for a fresh version before any build. The user
   alone flashes and tests.

---

## Current recommendation

**No build.** The clean-SID/page-list route is not build-ready. The original
high-SID pool is rejected; the low-SID replacement is only an INFERRED research
candidate. Completed gates proved the exact page-record layout and decoded the
only located `0x611bffb0` reader, but also disproved the previous assumptions
that page `9` holds `0xd3` and that this reader uses pages `4..10`. The
allocation gate's misaligned record layout was discarded after a direct byte
dump. The live consumer of pages `4..10` and the GUI-to-page bridge remain
unknown. The decoded reader uses `+12` as a second row-list pointer: every
type-8-selected page has a nonzero `+12` pointer, while pages `4..10` have
`+12 = 0`, so those pages are incompatible with the only proven generic reader.
All four located call sites are My Menu display functions and pass
property-derived keys, not GUI indices or page ids; the corrected
expanded-runtime xref scan found no code path to those pages. The
descriptor-row trace above independently classifies all three copies of the
Custom six-name row as My Menu / wizard data.
A descriptor-only seven-page copy just fits before the filename guard, but the
secondary list required by the decoded reader pushes it through the guard into
the filename claim. The
seed-8 gate found no safe narrower variant and confirmed that the builder
depends on SID `0xd3`, not the GUI value. The only firm conclusion is still
negative: the real stock Custom picker is not the detail actuator and is not
the `0x611c1f70` seed-8 builder. The completed `0x60e7062d` xref audit adds a
second negative proof: the seven key-`6` descriptors are data-only and no live
caller ties them to a Picture Mode page. Under static analysis there is **no
viable proven route** to the real six-look picker in all seven slots. No build
is approved or designed. The om-emu section adds execution evidence that the
real visible list uses kind `0xe` id `5` generic GUI construction and that both
selection gestures write only SID `0x6f`; it does not open a viable proven
route to per-slot Custom pickers and does not authorize a build.

---

## Resolved: full Custom-detail template (separate from the rejected page/SID route)

The negative gates above concern the abandoned clean-SID + `0x611bffb0` page
route. The final `0x3300` build does **not** use that route. It uses only the
real visible Picture Mode detail descriptors and their source-keyed prototype
table. The decisive discovery was that repointing only the detail handler or
only the builder key is insufficient: all six prototype fields must match the
stock Custom template before the six-look picker becomes functional.

With the full template, emulator execution showed:

- builder key `8` reaches `0x60df4964`;
- the whole Custom detail object region becomes byte-identical to stock Custom;
- `right,right,down*5,ok` changes `MODE_CUSTOM_COLORTONE` (`0xd3`) from `1` to
  `0`;
- with Probe A's seven distinct compounds, the seven standard rows keep
  `MODE_COLORTONE` values `7,0,1,2,5,3,6`.

In the combined overlay the standard rows are the script offsets `down1..down7`;
`down0` and `down8/9` are Art Filter rows (`0x3f`, `9`, `0xa`), so an early
mismatch was a test-script offset, not a menu-order regression. ALT is still
byte-identical and still `7,0,1,2,5,3,6`.

This is execution evidence only. It does not prove reset boot, updater
acceptance, flash safety, hardware timing, or ISP pixels. The user alone flashes
and camera-tests, and must restore official 1.6 before the test.

### Camera result and final conclusion

The user flashed `0x3300` and reported: camera boots; order unchanged; all seven
standard slots open a Custom detail page; the picker works in each; but changing
one changes all, including stock Monochrome and original Custom; Gradation is
per-slot; no new slots; SCP settings do not affect main-menu profile settings.

That converts the route from "emulator promising" to **camera-negative for the
final goal**:

- **PROVEN:** the full Custom detail route exposes the real six-look picker.
- **PROVEN:** the shared picker is `0xd3`; it has no per-slot storage, so every
  slot reads/writes the same base look.
- **PROVEN:** SCP independence comes from the seven distinct `{6,i}` `0x6f`
  compounds, but the main-menu Custom bank synchronizer `0x602d9cc1` runs only
  when the GUI value is `6`. Slots `7,0,1,2,5,3` never bridge their SCP values
  into the main-menu Custom view.
- **PROVEN:** the GUI value and the `0x6af` filter are mode identity fields, not
  mutable base-look storage. Using them as an initial picker key would not make
  a user-selected picker persist per slot.

A proper fix would need per-slot physical storage for logical `0xd3`, hooking
all core readers (`0x60df498f`, `0x60df786d`, `0x60e079c3`, the `0x60f0c77e`
group), the cache path, the mirrored write at `0x602ef3e0`, the synchronizer
`0x602d9cc1`, and per-slot banks for `0xcd/0xce/0xcf/0xd0`. That requires new
SIDs/property keys and repeats the surface area that produced the `0x2a00`,
`0x2b00`, and `0x3200` failures. It is not compatible with the current
constraints (no `0x136`–`0x13b`, no new slots, no high SIDs, no seed 8).

**Recommendation: do not build another version under the current constraints.**
Any further attempt requires explicit approval to relax the storage constraint
and a fresh version label.
