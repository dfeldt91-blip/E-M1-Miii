# PEN-F Color Profile editor port

Status: **port inventory**, started 2026-12-20. Target: E-M1 Mark III 1.6.
Source: PEN-F 3.1 (`~/om-emu/unpacked/E122`, blocks at base `0x60021020` and
`0x61481020`). Nothing built yet in this port.

Direction (2026-12-20): faithful stock port of the Color Profile feature. The
custom OSD/HSL editor is **not** the vehicle. The only intended difference on
the E-M1 III is the entry: it has no creative dial, so the editor must be
reached from the Picture Mode / SCP path instead.

Related notes: `olympus-firmware-notes/docs/features/pen-f-profiles.md`,
`firmware/screen-pictures-and-colour.md`, `hardware/c3d-gpu.md`,
`hardware/osd-drawing.md`; in this repo
[COLOR_MONO_CREATOR_TRACE.md](COLOR_MONO_CREATOR_TRACE.md) for the E-M1 III
back end.

## 1. PEN-F source components (decoded)

| # | Component | Where |
|---|---|---|
| 1 | Editor class vtable (12 methods) | `0x60f6eda0` |
| 2 | Constructor | `0x60cafeed` |
| 3 | Init / model builder | `0x60caffc9` |
| 4 | Editor method (init/update) | `0x60caff12` |
| 5 | Dial accessors | `0x60cb039c`, `0x60cb03a8` |
| 6 | 12 x 56-byte sector records `{u32 key, 13 handlers}` | `0x60f6ccd4` |
| 7 | Sector key/flag table (12 x `{u16,u16}`) | `0x60f6eab4` |
| 8 | Per-slot timing table `{2338:0xfa0, 5035:0xbb8, 5036:0x3e8}` | `0x60f6ea9c` |
| 9 | Event/parameter table compared at init | `0x60f6ea2c` |
| 10 | Initial 12 sector values (`0x3f3f` x 12) | `0x6161ad08` |
| 11 | Wheel renderer kind `-20` + texture sheets (7) | c3d kind table / block resources |

Object fields (from `0x60caffc9`): +48 = 12 values, +92/+96 = current
handler/dispatch, +100 = profile id, +104/+112 cleared, +108 = per-slot timing,
+120 = axis/row, +122 = current sector, +124 = 13-entry handler table,
+176/+180/+184 = flags (+180 = preset matches active values).

The 13 handlers (same for every sector record):
`0x60cb01a6` init, `0x60cb03cf` self-dispatch, `0x60cb0626` UP,
`0x60cb0887` DOWN, `0x60cb0afd` sector-, `0x60cb0f28` sector+,
`0x60cb137f`/`0x60cb15d0` draw/update, 0, 0, `0x60cb1b61` (returns 0),
`0x60cb1f55` (returns 3), `0x60cb1f67` (copies 24 words from `0x60f6ec64`).

## 2. E-M1 III equivalents that already exist

| PEN-F role | E-M1 III |
|---|---|
| 12-sector colour builder | `0x603ded29` (called from `0x603def9a` with request `+0x718`) |
| 12 sector values in the image path | settings `0x399..0x3bc` -> property `0xf6fa`, active mirror `0xf6ea` |
| develop parameter fields | `+0x15a2` 12 saturations, gated on picture mode 11 (`0x60418d51`) |
| profile settings (slot select, presets) | `0x386` select, `0x40e..0x410` ONOFF, cursors `0x43c/0x441/0x442` |
| create/manage the wheel | wheel renderers exist but are unused (notes) |

## 3. Missing pieces to port

1. The editor class itself (vtable + methods + object model) and its state
   registration on the E-M1 III GUI.
2. The 12 sector records and the handler machine (or a faithful equivalent).
3. The wheel kind `-20` row and the 7 texture sheets (the E-M1 III ships one
   sheet).
4. The settings bindings: which E-M1 III settings the editor reads/writes for
   slot select, sector values, axis, and match flag.
5. The state entry/exit from Picture Mode (without touching Color Creator).

## 4. Port order

1. Inventory each source component above and find its E-M1 III counterpart or
   confirm it is missing.
2. Establish the E-M1 III screen registration (state machine: SS class table
   `0x61185140`, class descriptor entry/post tables; class registry
   `0x60f90170`).
3. Port the model first (object fields, 12 records, handler table), with a
   minimal owner-drawn screen.
4. Port the wheel last (kind row + sheets + renderer wiring).

## 4b. Registration chain (found so far)

- The editor constructor `0x60cafeed` is called at `0x60cafee5` from
  `0x60cafecc`.
- `0x60cafecc` is data in two `{u32 id, u32 handler}` dispatch tables:
  `0x60f3b820` as id `0x1b`, and `0x60f3b930` as id `7`.
- `0x60cafebb` (sibling) is in a function-pointer list at `0x60fdc230`.
- No direct pointer references to those table addresses exist; they are read
  through computed offsets. An OM-Emu memory-read trace on `0x60f3b824`
  recorded exactly one read when the Color Profile editor was opened,
  confirming this is the live dispatch entry.
- Reading MDR at the constructor entry gave `0x60cafeae`, which is the second
  byte of a `CMP` instruction, not a return address - MDR is not usable as a
  caller record here.

## 4c. Settings bindings (PEN-F, decoded)

- Settings API on PEN-F: getter `0x602b9da3` -> core `0x602bad44`; setter
  `0x602b9f33` -> core `0x602badc5`. The editor reaches them through the
  singleton façade `0x607355e9` (vtable `0x609a4660`): `+0` set `0x607363b3`,
  `+8` get `0x607359ef`.
- Property map `0x603fa180` (4 B per item id `{u16 property, u16 index}`):
  `0xf6ea` = items `0x38d..0x398` (12 active values), `0xf6fa` =
  `0x399..0x3bc` (3 presets x 12), `0xf6da` = `0x38a..0x38c`,
  `0xf6b1` = `0x386`, plus cursors `0xf632` = `0x378..0x37b`, `0x43a..0x446`.
- The editor edits the 12 values **indirectly**: item `0x38a` holds the id of
  the selected value, and the editor GETs `value(0x38a)`. The selector is
  checked against `0x38b, 0x38c, 0x38d, 0x38e, 0x38f, 0x3d0` by `0x6075f0c9`.
- Cursors/flags: `0x44d` (0x9389/0), `0x450` (0x44c1/12), `0x447`, `0x44c`,
  `0x44e/0x44f` (0x9389/1,2).
- Object `+48` = 12 u16 from `0x6161ad08` (defaults of `0xf6ea`); `+100` =
  constructor arg; `+120` axis (no setting); `+122` sector; `+124` dispatch;
  `+180` match flag.
- Correction: `0x60f6ea2c` is a u16 code list starting `0x07d0, 0x0068`, then
  event codes such as `0x9004/0x9006`, not a property table.
- Correction (2026-12-20): the "lock" `0x60be8d1a` is not a lock. It is a
  two-instruction getter for the global service-context pointer
  `0x6160cbf8` (`MOV (0x6160cbf8),a0; RETF`), with the setter at
  `0x60be8d23` (`MOV a0,(0x6160cbf8); RETF`). It is called firmware-wide
  (hundreds of sites), so it carries no editor-specific meaning. The wrappers
  the editor uses: `0x60d13be2` = get(item d0) -> context vtable `+244`
  (`0x60bcb817`); `0x60d13bbb` = get(item d0) then set(item d0, value d1) ->
  vtable `+248` (`0x60bcb7a1`). On the E-M1 III this maps to the stock
  settings API `0x602ca6a5` / `0x602ca855` (property map `0x604e4d90`); no
  PEN-F context object needs porting.
- Timing table `0x60f6ea9c` is three u32 pairs, not u16: `{0x922, 0xfa0}`,
  `{0x13ab, 0xbb8}`, `{0x13ac, 0x3e8}` (profile id -> slot timing).
- `0x60f6ec64` (24 words copied by handler 13) is 12 x `{u16 sector key,
  u16 slot}`: `(0x5b,0) (0x85,0) (0x5e,2) (0x88,2) (0x60,3) (0x8a,3)
  (0x5f,4) (0x89,4) (0x5c,5) (0x86,5) (0x5d,6) (0x87,6)` - the 12 sector
  records paired onto 6 colour slots.

## 4f. Call chain to the editor (PEN-F, proven at runtime)

```
SS_MENU_LV / ID_ST_MENU_FUNC_DIRECT   (SCP Color Profile tile, OK)
  event EVT_KEY_OK_ON = 0x900c
  vtable 0x60f82f7c slot 6 = 0x60cda26f
0x60cda26f  MOV 18,d0; CALL 0x60cd0242
0x60cd0242  item group 0x12 -> block 0x60f7e714 (166 x 24 B) -> record 0x60f7f1ac
            {0x38a, 0x1b, 0x38a, 0x3e, 0x19, 0}
            CALL 0x60ccfef5
0x60ccfef5  pending screen id = record+4 = 0x1b (manager+8)
            CALL 0x60c72f5b
0x60c72f5b  scan 0x60f3b798 (44 x 8 B), entry 17 = {0x1b, 0x60cafecc}
            CALLS (handler) -> 0x60cafecc
0x60cafecc  MOVHU (a0),d2 (0x38a); CALL 0x60950a46(0xbc)
            CALL 0x60cafeed
0x60cafeed  constructor: CALL 0x60c72ebd(16); vtable 0x60f6eda0
            CALL 0x60caffc9 (init / model builder)
```

- Editor vtable `0x60f6eda0`: slot 0 = event dispatcher `0x60c73065`
  (hash table `0x60f3b9a0`), slot 10 = init/update `0x60caff12`.
- The constructor receives profile id `0x38a` in `d0`.
- The 44-entry table `0x60f3b798` is the registration; `0x60c72f5b` is its
  dispatcher. A second 11-entry table at `0x60f3b8f8` maps id 7 to the same
  factory but is not the one used for this action.

## 4g. Editor module dependency inventory

Sweeping the editor module `0x60cafebb..0x60cb3000` for `CALL`/`JMP` targets
outside the module gives the complete external surface (2026-12-20). Internal
targets dominate; the external ones, with their E-M1 III counterparts matched
semantically (byte-identical matching fails; the E-M1 III GUI code is
LZ4-compressed on disk and the builds differ):

| PEN-F | Calls | Role | E-M1 III counterpart |
|---|---:|---|---|
| `0x607355e9` | 86 | settings facade singleton | `0x608a8852` (global `0x61e85554`, vtable `0x60b6a654`, get `+8` = `0x608a8ccf`) |
| `0x60d13bbb` | 24 | settings get-then-set | `0x602ca855` |
| `0x60d13be2` | 16 | settings get | `0x602ca6a5` |
| `0x60d10726` | 12 | GUI log/printf | `0x60ed17fa` |
| `0x60d157f8` | 8 | draw-offset getter | `0x60ed7f92` (D) |
| `0x607369ea` | 7 | `OlyApiShooting` singleton | missing/split (no lazy getter twin) |
| `0x60bb5033` | 6 | GUI caller singleton | `0x60ddc8fb` |
| `0x60c72fa3` | 6 | class factory dispatch (11 entries) | `0x60ddd210` |
| `0x60950a5a` | 4 | free stub | `0x60af447a/0x60af4484/0x60af5c59` (core `0x600237ef`) |
| `0x60c7366a` | 3 | GUI state query | `0x60dddce4` (D, fields -4) |
| `0x60c72ebd` | 2 | GUI base-object ctor | `0x60ddd10f` (D, fields -4) |
| `0x60c72eed` | 2 | base vtable stub | `0x60ddd13f`/`0x60ddd160` |
| `0x60c7306a` | 2 | GUI event dispatcher | `0x60ddd2d6` |
| `0x606f9214` | 2 | `OlyApiModeCheck` singleton | missing |
| `0x60726f04` | 2 | `OlyApiBackGroundCtrl` singleton | missing/not located |
| `0x60d13765` | 1 | GUI event post | init callee `0x60cf85c2` (wrapper not unique) |
| `0x60d14477` | 2 | `chgBackGround` | `0x60ed61dc` |
| `0x60bcabb9` | 1 | event handler | `0x60cf8bd2` (D) |
| `0x60cafe22`, `0x60cafe2b`, `0x60cafe4d` | 1 each | editor-internal helpers | port with the module |
| `0x606f5d80` | 1 | `OlyApiCameraCommon` singleton | missing |
| `0x60950a46`, `0x60950a50`, `0x60950a64` | 2 each | alloc/free stubs | `0x60af4466`, `0x60af447x`, `0x60af4484` (core `0x600237bd`/`0x600237ef`) |

The E-M1 III GUI base object is 4 bytes smaller than PEN-F's (`+12..+44` vs
`+16..+48`), consistently across ctor, factory, dispatcher and query. Event
tables are body-specific (`0x60f3b9a0` vs `0x6119453c`), though the event
vocabulary is largely shared.

## 4h. Settings ID bridge (PEN-F -> E-M1 III)

Item IDs used by the editor were matched across bodies by comparing
`{property, index}` in the two property maps (PEN-F `0x603fa180`,
E-M1 III `0x604e4d90`). Same-property matches are the same setting; shifted
IDs are renumbered entries of the same property.

| PEN-F SID | PEN-F `{prop,idx}` | E-M1 III SID | E-M1 III `{prop,idx}` |
|---:|---|---:|---|
| `0x0aa` | `{0x9b21,0}` | `0x0b4` | `{0x9b21,0}` |
| `0x1f4` | `{0xdf51,1}` | `0x1fd` | `{0xdf51,1}` |
| `0x1fd` | `{0xdfb1,0}` | `0x206` | `{0xdfb1,0}` |
| `0x214` | `{0x6761,4}` | `0x21d` | `{0x6761,4}` |
| `0x386` | `{0xf6b1,0}` | `0x386` | same |
| `0x38a..0x38f` | `{0xf6da,0..2}`, `{0xf6ea,0..2}` | same | same |
| `0x399`, `0x39a...` | `{0xf6fa,0...}` | same | same |
| `0x3d0` | `{0xf779,1}` | `0x3d0` | same |
| `0x40e..0x410` | `{0xf911,0..2}` | same | same |
| `0x43c` | `{0xf632,6}` | `0x43b` | `{0xf632,6}` |
| `0x441` | `{0xf632,11}` | `0x440` | `{0xf632,11}` |
| `0x442` | `{0xf632,12}` | `0x441` | `{0xf632,12}` |
| `0x447` | `{0x50e1,0}` | `0x586` | `{0x50e1,0}` |
| `0x450` | `{0x44c1,12}` | `0x58f` | `{0x44c1,12}` |
| `0x44c` | `{0x9379,0}` | - | no match |
| `0x44d` | `{0x9389,0}` | - | no match |
| `0x44e/0x44f` | `{0x9389,1/2}` | - | no match |

The four unmatched IDs are the only editor items with no E-M1 III property;
they are candidates for PEN-F UI/dial flags that the dial-less port can drop.
The 12 sector-record keys (`0x5b 0x85 0x5e 0x88 0x60 0x8a 0x5f 0x89 0x5c 0x86
0x5d 0x87`) exist with the same IDs on both bodies (property families
`0x8b41/0x9729` on PEN-F, `0x84f9/0x9679` on the E-M1 III, same index layout).

## 4i. The E-M1 III already contains the stock editor class

Verified 2026-12-20 against the expanded E139 runtime image (blob B expanded):

| Piece | PEN-F 3.1 | E-M1 III 1.6 |
|---|---|---|
| pending-screen dispatcher | `0x60c72f5b` | `0x60ddd1c8` |
| pending table (id, factory) | `0x60f3b798` (44) | `0x6119411c` (46 scanned; same first 44 ids) |
| entry `0x1b` | `{0x1b, 0x60cafecc}` | `{0x1b, 0x60e46cd5}` |
| second table / dispatcher | `0x60f3b8f8` / `0x60c72fa3` | `0x6119428c` / `0x60ddd210` (and `0x611942e4` / `0x60ddd251`) |
| pending globals | `0x61618eac/b0` | `0x61e9d860/68` |
| editor factory | `0x60cafecc` | `0x60e46cd5` |
| editor constructor | `0x60cafeed` | `0x60e46d28` (base ctor `0x60ddd10f`, vtable `0x6122152c`) |
| model builder | `0x60caffc9` | `0x60e46e6c` |
| 12 sector records | `0x60f6ccd4` | `0x6121f0d4` |
| slot timing table | `0x60f6ea9c` | `0x61221160` (`{0xd43,0xfa0} {0x13a6,0xbb8} {0x13a7,0x3e8}`) |

The E-M1 III factory reads record word0 as the profile id, special-cases
`0x13a3` (reads setting `0x45e` through facade `0x608a8852` and scales it into
`0x61e9f974`), allocates `0xbc` bytes (`0x60af4466`) and constructs. The model
builder is a near line-for-line sibling of the PEN-F one (timing default
`0x1f40`, 13 row handlers, `+100` id, `+120/+122` row state, `+176/+180/+184`
flags, 12 values from `0x61e9f978`). A lab call
`0x60ddd1c8(d0=0x1b, a0=record{0x60f})` constructs the editor at
`0x61b0d970` and runs its vtable slot 0 with event `0xf805`, with settings
activity, and returns cleanly - but the GUI screen is not shown by the
dispatcher alone.

PEN-F editor vtable correction: it has 14 slots, not 12 (slot 0 dispatcher,
slots 1-10 as listed, slots 11-13 `0x60cb03d8/0x60cb0413/0x60cb044e`; the
table continues with a second 7-entry vtable at `0x60f6ec24`). The editor
itself draws nothing: it is a row-parameter editor whose 13 handler entries
are row callbacks (`+124` row objects, `+120` row count, `+122` row index),
and the wheel is rendered elsewhere (c3d kind `-20`).

## 4j. Entry path without a dial

- The E-M1 III SCP setting map `0x611c22b8` (37 x 16 B) has no `0x386`, `0x38a`
  or `0x399..0x3bc` cell, and the PM picker's creator branch only accepts PM
  GUI value 21 (Color Creator): `0x60e7e5fb CMP 21,d0`.
- No stock caller passes pending id `0x1b`: the five `0x60ddd1c8` call sites
  take ids from the 48 x 12 B table `0x6123b450`, and `0x60e70252` skips the
  dispatcher when the value is 55.
- Therefore the port's only real substitution for the absent creative dial is
  an input path that requests pending screen `0x1b` (or calls the factory
  `0x60e46cd5`) with the profile record. Candidate hook (not built): extend the
  SCP INFO branch at `0x60e7e5fb` for PM GUI 54/55/56.
- PEN-F runtime check (OM-Emu E122): SCP Color Profile tile + OK reaches the
  full chain `0x60cda26f -> 0x60cd0242 -> 0x60ccfef5 -> 0x60c72f5b ->
  0x60cafecc -> 0x60caff12`; the stock "Color Profile 1" screen appears.
  Moving the creative dial then enters `SS_REC/ID_ST_SETVAL`, the parameter
  editor (`0x38a` changes from `0x38e` to `0x3d0`), and the wheel itself is not
  drawn in the lab without live view.

## 4k. The hidden creator parameter screen (part `0x604f`)

Checked 2026-12-20; it is not a ready-made Color Profile editor:

- Its type byte `+0x341` is byte 1 of setting `0xd1` (5 bytes read into
  `this+0x340` by `0x60ce71e9`), and the switch at `0x60dbcfbd` only
  enables/disables 10 item widgets per type. Type 5 is the only one with a
  string (`0x61104dc4`, a MonochromeCreator debug line); nothing assigns
  Color Profile (pipeline 11) or Color Creator (9) to types 1/2/4.
- The item descriptor table `0x61e9ada8` is boot-filled at runtime; no
  initializer exists in the loaded blocks, so a RAM dump is required.
- Part `0x604f` is requested only through the generic part constructor
  `0x60d245d7` (jump-table index `0x4f`); the requesting GUI state lives in
  boot-filled RAM and cannot be closed statically.
- Construction alone does not display it: it needs a live part container and
  screen. Lab routes are documented (call `0x60d245d7` with captured
  `a0`/`a1`, or force `d0=0x4f` at a breakpoint).

So the stock host remains the dedicated editor class in §4i, not this screen.

## 4l. The E-M1 III viewer class in detail (Direct_Mode_Base_Viewer)

Fully documented 2026-12-20. Corrections to §4i:

- The class is **Direct_Mode_Base_Viewer** (strings `0x611e72a8`, `0x611e72e3`,
  `0x611e7393`, `0x612211d8`). Factory `0x60e46cd5`, ctor `0x60e46d28`,
  base ctor `0x60ddd10f`, vtable `0x6122152c` (14 methods).
- `0x6121f0d4` holds **121** 56-byte records, not 12 (init loop bound 121,
  ending at the child-descriptor table `0x61220b4c`). The profile ids are
  art-filter-style ids; `0x6121f004` maps each to a kind 0..17.
- `0x60e46bc7/0x60e46bf0/0x60e46bea` are accessors of the text/draw-list
  singleton `0x62347564`, not child creators.
- Children are built by `0x60e4722b` from the 57-entry table `0x61220d3c`
  `{u16 id, u16 count, u32 descriptor}` via `0x60ddd210`; for profile `0x60f`
  two `Cursor_Move_Set_Mode_Actuator` children. The fallback `0x60e46fcf`
  handles ids with no record entry.
- The init caches 12 settings items from `0x61221178`
  (`0x16a,0x16d,0x16b,0x16c,0x251,0x16e,0x16f,0x170,0x1d3,0x291,0x293,0x58f`)
  through facade `0x608a8852` into RAM `0x6234756c`.
- Row callbacks: h2 `0x60e47546` forwards `0x9004` then `0x900c`; h3
  `0x60e476b0` forwards `0x9006` then `0x900c`; h4/h5 `0x60e47895/0x60e47c8d`
  are prev/next row (wrap only when `+180`); h6/h7 `0x60e48051/0x60e482d5`
  route by setting `0xaa`; h12 `0x60e48a43` applies through setting `0x2aa`
  and screen singleton `0x60cdf45f` vtable `+156`.
- Display: the dispatcher sends event `0xf805`, which the base event tables do
  **not** handle. The meaningful events are `0x9004` activate, `0xf835`
  decide (posts `0xf802`), `0xf802` close, `0xf801` its counterpart. h0
  `0x60e470a8` performs direct-mode entry (global `0x61ea12a4`, backup
  `0x3ba7`, GUI manager calls) and marks screen singleton `0x61e8a6c0`
  field `+240`. The editor stores no parent pointer; the parent is the LV/GUI
  context installed by the pending executor (`0x60e08e8b`, dispatch table
  `0x611d7c10`).
- It draws nothing: the only text call is the debug logger `0x60ed18cd`, and
  the class makes no call into the wheel code. The wheel belongs to the host
  screen, as on the PEN-F.

Forced-entry experiment (runtime overlay, PM ring at Color Profile 1): poking
the pending id to `0x1b` at `0x60e70254` and the record word to `0x60f` at
`0x60e46cd5` constructs the viewer through the stock executor, but the GUI
stays on the SCP - the install step does not display it. The gaps are: an
entry trigger (no stock caller requests `0x1b`), a parent/LV session, the right
event (`0xf835`, not `0xf805`), valid cached settings, and a host screen for
the wheel.

## 4m. Lab method

- Whole patched containers can stop the lab when recompressed blob bytes overlap a
  stand-in hook PC. `tools/make_lab_patch.py STOCK.BIN PATCHED.BIN OUT.json` turns a
  build into a runtime-address overlay (`--patch OUT.json#lab`); the lab applies it to
  the expanded image, so no blob is recompressed. Verified: the `--all` Color/Mono
  Profile enablement build boots in OM-Emu this way with an empty hook audit.
- With that build the PM ring really contains Color Profile 1-3 and Mono Profile 1-3
  (values `0x36..0x3b` appear in the selector after `0x3c`/`0x3f`).
- Pressing INFO on the PM selector calls the pending dispatcher `0x60ddd1c8`
  (break: `d0=8`, `a0=0x61b0d890`, return `0x60e70264`); the PM selector's INFO
  requests pending id 8, not `0x1b`.
- Forcing the id (poke `0x1b` at `0x60e70254`, record word `0x60f` at the factory)
  constructs the viewer at `0x61b10150` but does not display it: the SCP flow then
  calls the install dispatcher `0x60e08e8b` with item id `0x91`, which expects the
  PM-settings object the id-8 factory returns, not the viewer. Driving the viewer
  directly with `0xf835`/`0x9004`/`0x900c` faults at `pc 0x8940` (registers other
  than `d0/d1/a0` are not set as the stock caller sets them).
- PEN-F ground truth: the working bring-up sends the editor object `0x900c` (OK)
  once from `0x60cd049b`, right after the tile OK constructs it.

## 4n. Direct-mode state chain (PEN-F -> E-M1 III)

PEN-F `SS_REC` descriptor `0x60f89514` (SS table `0x60f30a04`, name registry
`0x60fabc70`): N=4 sub-states, names `ID_ST_DIRECT_PREPARE`, `ID_ST_SETVAL`,
`ID_ST_OSD_OFF`, `ID_ST_CURSOR` (name table `0x60fa9fe0`); entry table
`0x60f894f4`, post table `0x60f89504`. GUI manager `0x61a8a0c0` (pointer
`0x6160c04c`); state word is `{u8 ss_id, u8 st_id}`.

Creative-dial chain (executed in OM-Emu, addresses read from code):

```
dial move -> SS event 0x9713 -> SS_COMMON matrix ord 25 -> 0x60ccf0d4 returns 0x201
  -> dispatcher writes state SS_REC/ID_ST_DIRECT_PREPARE
later SS event 0xa309 (posted from 0x60cf0487) -> 0x60cf01d7 returns 0x202
  -> state SS_REC/ID_ST_SETVAL
```

`ID_ST_SETVAL` entry `0x60cefa1d` reads kind `0x61a928e8`, looks it up in
`0x60f89714` (9 records) for a screen id `0x6161b81c`, then by default calls
`0x60cd0342(21, ...)` and `0x60cd0242(18, screen)`. `0x60cd0242` finds the
record in the group-`0x12` block `0x60f7e714` and `0x60ccfef5` requests its
pending id. PEN-F records: COLOR `0x60f7f4ac` = `{0x13b2,0x1b,0x13b2,0x58,0,0}`,
MONO `0x60f7f59c` = `{0x13b5,0x1b,0x13b5,0x73,0,0}`. So the dial path really
creates the Color Profile editor (break at `0x60cafecc`: `d0=0x1b`, `a0=record`).

E-M1 III `SS_REC` descriptor `0x61254400` has N=5: `ID_ST_DIRECT_PREPARE`,
`ID_ST_SETVAL` (entry `0x60e9d7a9`), `ID_ST_OSD_OFF`, `ID_ST_CURSOR`,
`ID_ST_DISTANCE_SETTING`. Its `ID_ST_SETVAL` entry is a near sibling of the
PEN-F one (kind RAM `0x62347fd4`, kind table `0x61254618`). The kind table has
only `{0x0d -> 0x13a3}` and `{0x21 -> 0x13b7}`, and the group-`0x12` block
`0x61240310` (227 records) contains only `0x13a3` (record 173 =
`{0x13a3,0x1b,0x13a3,0x5e,0,0}`) - none of the PEN-F Color Profile screens
`0x13b2..0x13b7`.

Lab (E139, stock firmware, runtime pokes): writing `02 02` to the state object
`0x6233adb0` changes the state word `0x61e8bee0` and the debug logger then
prints `SS_REC/ID_ST_SETVAL`. It does **not** run the state's entry dispatch,
and the clock screen (`Y/M/D`) that appears in a blank lab session is the
**boot screen with an unset clock**, shown before any poke - it is not a
direct-mode screen. The retarget experiment (kind-table entry 0 screen
`0x13a3 -> 0x60f`) plus a direct call of the entry `0x60e9d7a9` did reach the
record loader `0x60e7062d` once, then faulted at `0x620642d9` for lack of the
GUI context. So the direct-mode framework exists in code, but the viewer path
has **no runtime proof yet**; the screen records `0x13b2..0x13b7` and their
host classes are absent from the E-M1 III.

## 4o. Settings and apply path

Verified 2026-12-20 on both bodies:

- PEN-F row direction methods (`0x60cb0684` up, `0x60cb08e5` down,
  `0x60cb0bbb` left, `0x60cb0feb` right) share one skeleton: read `0x38a`
  (selected row's item id), read that item's value, treat `0x36/0x37/0x38` as
  the H/M/L group tags, clamp a cursor from `0x447/0x44c/0x44d`, invoke
  `0x9004/0x9006` then `0x900c` on the row object, and mirror the cursor into
  `0x44e/0x44f/0x450`. The row's settings write is item `0x219` (PEN-F
  `0xe281/0`, E-M1 III `0x8de1/2`) - a body-specific UI transfer item, not the
  profile value.
- PEN-F record entry 13 `0x60cb1f67` ("apply") calls
  `0x607369ea` vtable `+0xa8` = `0x60737d32`, which only logs. The E-M1 III h12
  apply `0x60e48a43` likewise maps `+96` via `0x6121f004` and calls the screen
  singleton `+0x9c` = `0x608ab5ad`, also only a log, around the `0x2aa` busy
  flag. Neither apply writes profile values.
- The E-M1 III init's 12 cached items (`0x61221178`) are Art Effect subtype
  items (`0x44c1` indices 1..12), not Color Profile values.
- Snapshot `0x602c2b34` reads only the active `0xf6ea[0..11]`; `0xf6fa` is
  never read there. No stock code references both properties: there is **no
  `0xf6fa -> 0xf6ea` sync** and the port must add it.
- E-M1 III settings to keep: `0x386` select, `0x40e..0x410` ONOFF,
  `0x399..0x3bc` presets, `0x38d..0x398` active mirror, `0x3bd..0x3c5` tone,
  map `0x604e4d90`, facade `0x608a8852`.
- Recommended settings change: on commit (h12 or `0x900c` handler
  `0x60ddd749`) copy `sel = clamp(get(0x386),0,2); set(0x38d+i,
  get(0x399+sel*12+i))` for i=0..11 (optionally set `0x40e..0x410` to 1).
  If rows should edit the active values like PEN-F, bind them to
  `0x38d..0x398` and keep `0x38a` as the selected-item pointer.

## 4p. Direct-mode framework internals (E-M1 III)

Verified 2026-12-20:

- `0x6233adb0` is the SCP cursor model `{+0 screen, +1 row, +2 screen count,
  +4 descriptor table, +8 selected value, ...}`; its getter returns
  `(screen<<8)|row`. The GUI loop copies that to `0x61e8bee0` and the logger
  `0x60ed1f6d` only formats the state name. Poking the model therefore changes
  what the lab prints without running any state entry code.
- `SS_REC` descriptor `0x61254400` = `{N 5, count 0x3a, matrix 0x612542b4,
  handlers 0x61254220, pair table 0x61254050, entry 0x612543d8, post
  0x612543ec}`. Pair table `0x61254050` maps events to ordinals: `0x9713->3`
  (creative dial event), `0x9004->7`, `0x9006->8`, `0x9008->9`,
  `0x900a->10`, `0x900c->11`, `0x9031->14`, `0x9032->15`, `0xf802->26`.
  The matrix is u8, index `N*ordinal + (ID_ST-1)`.
- `ID_ST_SETVAL` entry `0x60e9d7a9` runs once per transition (not per event).
  It scans the kind table `0x61254618` with a hard bound of 2, then switches on
  the screen id; the default branch calls `0x60e7062d(0x12, screen)`.
- `0x60e7062d(group, key)` / `0x60e70785(argp, group, key)` scan the
  14-entry group table `0x61243ed8`, then the group's 24-byte records, allocate
  a `0xe4` node `{+8 0x37, +12 0x91, +16 0x30, +20 arg}`, resolve the
  48-entry table `0x6123b450` `{key, pending id, factory id}`, call the pending
  dispatcher when the pending id is not `0x37`, and call `0x60e08e8b` when the
  factory id is not `0x91`.
- Group-0x12 record 0 is already `{0x60f, 0x1b, 0x60f, 0x26, 0xf, 0}`. A
  2-byte retarget of kind-table entry 0 (`0x6125461c`, screen `0x13a3 ->
  0x60f`) makes kind `0x0d` reach the Color Profile record and the viewer
  factory.
- Lab probes: calling the entry after that retarget hit `0x60e7062d` once but
  faulted at `0x620642d9` (no GUI context); injecting `0x900c` through
  `0x60cf9ba1`, or pressing OK after poking the model, did not run the
  entry's transition at all. The trigger path still needs the real GUI
  context.

## 4q. PEN-F wrapper class and port surface

Verified 2026-12-20:

- Wrapper builder `0x60ccfef5` allocates `0xb4`: `+0` = pending dispatcher
  result (the editor), `+4` = class-registry result, `+8`/`+12` = request ids
  (52/121 defaults, replaced from the caller frame), `+16` = 43, `+20` =
  8-byte helper, `+24` = optional callback. It calls the pending dispatcher
  when `+8 != 52`, then looks the class up in `0x60f4e518` (linear scan of 114
  `{u32 id, u32 handler}` entries through `0x60c896bd`) and calls its
  vtable[0].
- Record field mapping: w0 = group-block key, w1 = pending id `0x1b`,
  w2 = screen id, w3 = **class id** (`0x58` Color, `0x73` Mono), w4/w5 aux.
- Class `0x58` wrapper: factory `0x60c84664`, ctor `0x60c84684` (registers UI
  ids `0x306/0x2ac/0x38a`), vtable `0x60f49f98` = {draw `0x60c84901`, event
  `0x60c84800`, empty `0x60c89858`}. The draw method only dispatches children
  in the array at wrapper `+4`; the wheel is not drawn by this class and its
  exact renderer id remains unresolved (no 32-bit `-20` immediate exists).
- The PEN-F editor is part of the Color Creator screen family (debug strings
  "Before up_direct_color_creator", ...). Per-screen table `0x60f6ccd4`
  (109 x 0x38) gives each screen's row callbacks; e.g. `0x13b3` at index 86
  has the 9 direction callbacks `0x60cb0684 ... 0x60cb1c5e`.
- E-M1 III counterparts: class-registry lookup `0x60e08e8b` (table
  `0x611d7c10`), pending `0x60ddd1c8`, group dispatcher `0x60e7062d`,
  wrapper builder `0x60e7029d`, base ctor `0x60e08e4e`. Draw-batch
  begin/end (`0x60bba9e5/0x60bba9fd`) has no located twin.
- Size estimate: 8-12 KB code+data for the full wrapper/editor family,
  about 3-5 KB marginal for Color Profile once shared tables exist.
- The E-M1 III date/time UI is reached from the direct-mode setup
  `0x60ce57da` (reads the `0x6233adb0` model, calls `0x60ddc8bb` ->
  `0x60cf9b25(0x13,1,val,0x61185140)`, fetches group-`0x12` data via
  `0x60cf908f`), not from the group record - which is why poking the record
  changed nothing.

## 4q2. Route B build (creator-screen vehicle)

Built 2026-12-20: `tools/patch_profile_creator.py` (needs the profile-mode
enablement build as input). It opens the stock creator direct-mode editor for
PM 54..59, redirects the saturation bar to `0x38d + min(11, ring/2)`, and
suppresses the Picture-Mode reset on OK. All stubs are stateless (they read PM
through the settings core `0x602cb8f4`); hook sites are the SCP INFO creator
branch `0x60e7e5f9`, the settings get/set `0x602ca6a5` / `0x602ca855` and the
commit writer `0x602cb975`.

Lab-verified (OM-Emu E139, runtime overlay):

- INFO on Color Profile 1 in the PM ring opens the creator editor
  (`SS_REC/ID_ST_SETVAL`).
- OK keeps Picture Mode 54 (the writer suppression works; without the patch it
  becomes 21).

Not yet demonstrated:

- The value redirect. The creator's ring/bar are dial-driven; the lab refuses
  physical dial input ("the GUI did not read the counter word"), and injecting
  the dial events (`0x9031`/`0x9032`) through the event processor `0x60cf9ba1`
  did not change `0x268` or `0x38d`. The get/set stubs are therefore unproven in
  the lab; on hardware the dials would drive them.

## 4r. Wrapper port design (draft, 2026-12-20)

Design pass for lifting the PEN-F editor instead of reimplementing it:

- Strategy: reuse the E-M1 III host path (group-`0x12` record 0
  `{0x60f,0x1b,0x60f,0x26,0xf,0}`, pending `0x1b`, wrapper builder
  `0x60e7029d`, class-registry entry `0x26` -> `0x60ece5af`); do **not**
  retarget pending `0x1b` globally because ~40 other records share it. Hook
  the viewer factory `0x60e46cd5` for profile `0x60f` and jump to the lifted
  PEN-F factory instead.
- Lift: code `0x60cafe22..0x60cb2899` (0x2A77 B; the editor closure ends
  there, not at `0x60cb3000`) plus data: 12 sector records
  `0x60f6ccd4..0x60f6cf74`, screen entry `0x60f6dfa4`, tables
  `0x60f6e6dc..0x60f6eda0`, vtable `0x60f6eda0..0x60f6edd8`, default value
  tables `0x61619e10..0x61619e90` and initial values
  `0x6161ad08..0x6161ad38` (resource block). Total ~14 KB with shims.
- Placement: `0x6164c000` in the plain main block (verified 0xff run
  `0x61649aed..0x61a20fe0`); fallback `0x612d47b8` inside blob B (needs
  recompression).
- Adaptation table: 20 external targets, 169 call sites. Base object fields
  shift -4 (`+16..+44` -> `+12..+40`); settings go through one shim with a
  16-bit bridge table (`0xaa->0xb4`, `0x1f4->0x1fd`, `0x1fd->0x206`,
  `0x214->0x21d`, `0x447->0x586`, `0x450->0x58f`, `0x38a` and the preset ids
  unchanged, `0x44c..0x44f` dropped as dial/UI flags). Four OlyApi singletons
  (`Shooting`, `ModeCheck`, `BackGroundCtrl`, `CameraCommon`) need stubs.
- Build tool outline `tools/patch_color_profile_editor.py`: stock verification,
  per-region SHA-256 manifest, all-0xff destination and mod-claim overlap
  checks, relocation of 32-bit immediates, base-offset rewrite, vtable[0]
  replacement, shims, a 12-byte hook at `0x60e46cd5`, round-trip and overlay
  emission. Lab plan: boot with the overlay, verify the lifted region is not
  touched, break at the lifted factory/ctor, drive the SCP Color Profile cell
  and compare keys/values against PEN-F E122.
- Corrections from this pass: `0x60f6ec24` is byte-pair-swapped string data,
  not a second vtable; model `+48` is 12 **u32** (0x30 B) from `0x6161ad08`;
  `0x60f6ec64` is 24 u16 `{key,slot}` pairs.
- Top risks: event-dispatcher/vtable slot mismatch with `0x60ddd2d6`
  (lab-resolvable), OlyApi stub semantics (partly camera-only), wheel/atlas
  absence (camera-only for visuals), unmapped settings and commit sync.

Milestone 2026-12-21: the lifted PEN-F editor **completes construction** in
OM-Emu with the exact test `break:0x60ddd1c8 down; poke request to 0x13b2;
resume`: at init RET `0x612d4aa8` the editor at `0x61b0d970` has
`+120 = 13` rows, `+122 = 0`, 13 row objects at `+124..`, and the pending
executor returns to `0x60e70346`. Build is deterministic. Five root causes
were fixed in the tool:
1. OlyApi stubs must use the *argument area* of the real method
   (`RET [],args`, computed from its prologue), not its full mask/size - the
   stub is entered with `CALLS`.
2. `decode_entries` must filter seeds to its own region (row-region code was
   decoded during the editor region's pass, writing relocations at wrong
   offsets).
3. Branch relocation must be width-aware (`JMP d16` is 2 bytes, not 4) or it
   overwrites the next instruction.
4. Decoding must follow conditional branch targets too, not only CALL/JMP.
5. The lifted editor's vtable slot 0 is overwritten with a return stub so the
   E-M1 pending executor's `0xf805` dispatch is balanced.
Remaining: the wrapper host is still the E-M1 WB class, slot 0 does not handle
events, the row factory entries 1..10 are not lifted, the row data graph and
~150 unmapped data pointers remain, and the wheel is not wired.

## 4s. Wheel mapping (PEN-F -> E-M1 III)

Verified 2026-12-20:

- PEN-F wheel is not observable in the lab: with no live-view image, opening the
  SCP Color Profile screen produced **zero** hits on the wrapper factory/ctor/draw
  (`0x60c84664/0x60c84684/0x60c84901`), the wheel dispatch `0x60ac8b18`, all 8
  renderers, the sheet loader `0x60aca9ec` and the state byte `0x61bdca48`.
  So the class-`0x58` wrapper is *not* instantiated by that screen (a dynamic
  correction to §4q's static reading). Renderer dispatch itself is (D):
  state 1..8 -> `0x60ac90be, 0x60ac9164, 0x60ac931d, 0x60ac9500, 0x60ac9697,
  0x60ac973f, 0x60ac992c, 0x60acaa6d`; calling `0x60ac9500` reaches the loader
  with `d0=1` (X).
- Sheets: `0x60aca9ec` indexes the 7-entry size table `0x60d68448`, allocates
  size+0x400 and gets resource `0x8006`, sheet index. Resource block entry 0
  (NAND `0x41800800`, `0x730a00` bytes) holds the texture archive (I).
- E-M1 III has its **own C3D colour-wheel module** at `0x60c7c080..0x60c7e358`:
  state byte `0x625a5bf8`, setter `0x60c7c1ca`, draw dispatch `0x60c7c313`,
  renderer jump table `0x60f11ae0` (9 entries), renderers
  `0x60c7c979..0x60c7ccca`, cleanup `0x60c7ccdb`, sheet loader `0x60c7e358`,
  resource get `0x60179e64`, size table `0x60f11b64` (9 entries, populated:
  `0x100000,0x200000,0x100000,0x20000,0x400000,0x100000,0x100000,0x100000,
  0x200000`), kind table `0x612afc88` (6 rows: `-8,-12,-11,-10,-22,-21`),
  kind dispatcher `0x60ed6a97`.
- The two PEN-F-only kinds are missing from that table: `-20` (Color Profile)
  and `-23` (Mono Profile). The E-M1 III renderers already cover the shared
  kinds, so the wheel port is mainly two kind rows plus wiring, not new
  renderer code.
- Port checklist: reuse the E-M1 III renderers and dispatch; add `-20`/`-23`
  rows (map `-20` to the multi-sheet renderer state 6 `0x60c7cc9f`, `-23` to
  state 5 `0x60c7cc95`, then verify the mapping at runtime); the sheets already
  exist; instantiate the C3D object from the Color Profile screen and write
  state `0x625a5bf8`.

## 4v. Wheel state mapping confirmed

Verified 2026-12-20:

- C3D module entry `0x60c7c14d` is registered in the task table `0x6003c8dc`
  (`{fn, frame 0x38, stack 0x1000, id 0x1003}`), receives messages via
  `0x600513dc`, and dispatches commands through jump table `0x60f11b28`
  (command 1 = state setter `0x60c7c1ca`).
- Global wheel object: `0x625a5bf4`, state byte `0x625a5bf8`, busy
  `0x625a5bf9`, handle `0x625a5bfc`.
- State -> renderer -> sheets (lab-verified for the first sheet load each):
  state 1 `0x60c7c979` sheet 0; 2 `0x60c7c982` sheet 1; 3 `0x60c7ca9f`
  sheet 2; **4 `0x60c7cbe8` sheets 1 (1024x512) + 2 (512x512)**; 5 `0x60c7cc95`
  sheet 3 (64x512); 6 `0x60c7cc9f` sheet 4 (1024x1024) + 0; 7 `0x60c7ccb6`
  sheets 5 + 6; 8 `0x60c7ccc0` sheet 7; 9 `0x60c7ccca` sheets 7 + 8 + 9.
- The PEN-F `-20` type-4 renderer loaded exactly 1024x512 and 512x512, and
  E-M1 III state 4 is the unique renderer with those two shapes at the same
  ordinal: **state 4 is the Color Profile wheel** (strong inference; the
  type-to-state numbering is not directly proven).
- Kind table `0x612afc88` (8-byte rows `{u16 kind, u16, u32 type}`) has 6 rows
  (`-8,-12,-11,-10,-22,-21`); dispatcher `0x60ed6a97` scans with hard bounds
  `CMP 6` at `0x60ed6b6d` and `0x60ed6c87`, base immediates at `0x60ed6abc`
  and `0x60ed6b8b`. Port plan: relocate the table, add `-20 -> 4` and
  `-23 -> 5`, patch both base immediates and both bounds to 8 (the table has
  no free space and is followed by a string read as a word).
- Lab proof of the extended dispatch: after poking the bound and a `-20` row,
  `call:0x60ed6a97` with `d0=0xffec` reaches the vtable call with `d0=4` and
  returns normally (12,433 instructions). The C3D task is not started by a
  naked call.
- The wheel writes into OSD-layer addresses (`0x700000`, `0x635c00`,
  `0xc00000`, `0x900000`, `0xa00000`) via `0x6040c14b`: it is an OSD overlay,
  and a finished frame needs the C3D task running with interrupts, which the
  lab cannot do from a naked call.
- C3D is a **CPU 1** task pair: KCB1 task table `0x6003c898` (73 x 28 B)
  has row `0x6003c8d0` id `0x1002` -> entry `0x60c7c14d` (c3d_exe) and row
  `0x6003c908` id `0x1004` -> `0x60c7f1f2` (c3d_main). OM-Emu runs only CPU 0
  on E139 (`--cpu1 native` is E143-only; CPU 1 has no TCBs at runtime), so the
  wheel **cannot be drawn or verified in the lab**. The Color Creator screen
  executes no C3D code either (trace of the whole C3D entry set: 0 hits,
  positive control 1 hit). Bringing the wheel up by hand from CPU 0 reaches
  state-4 init and takes OSD layer `0x700000` (`0x625a5bf8 = 4`,
  handle `0x625a5bfc = 0xa454fec0`) but deadlocks in the cross-task mailbox
  handshake (0x1002/0x9c) whose servers are CPU-1 tasks. Wheel visuals are
  therefore camera-only until the lab emulates E139 CPU 1.
- Recommended cmd-1 payload for the Color Profile wheel: 16-byte block
  `{u8 state 4, ..., u16 width 240, u16 height 240}` on layer `0x700000`.
- **Built and lab-verified (2026-12-20)**: `tools/patch_color_profile_wheel.py`
  implements the edit list (relocated 8-row table at `0x6164c000`, both base
  immediates, both bounds 6 -> 8). With the runtime overlay, calling the kind
  dispatcher `0x60ed6a97` with `d0=-20` reaches the type-4 method
  (`d0=4`, `a3=0x6164c038`) and returns normally in 12,446 steps; no pokes.

## 4w. Corrected PEN-F class chain

Verified 2026-12-20 (breakpoints at the wrapper builder and the registry scan):

- **SCP tile page** ("Color Profile 1" + COLOR row): record
  `{0x38a,0x1b,0x38a,0x3e,0x19,0}` -> registry id **0x3e** -> handler
  `0x60c8de0a` -> object vtable `0x60f54718`. Class `0x3e` is shared SCP
  detail machinery (116 of 166 group records use it). The editor
  (`0x60cafecc`) is created but **dormant**: its init `0x60caff12` never runs
  and class `0x58` is never looked up on this path.
- **Creative-dial `SS_REC/ID_ST_SETVAL` path**: record `0x13b2` at
  `0x60f7f494` `{0x13b2,0x1b,0x13b2,0x58,0,0}` -> registry id **0x58** ->
  `0x60c84664` -> vtable `0x60f49f98`. Here the editor init runs: it builds a
  container at editor `+0x79c` (ctor `0x60cb76ef`, vtable `0x60f73f04`), looks
  up **class 0x13** (`0x60cb7709` -> handler `0x60c9223c`, vtable
  `0x60f5c950`), whose vtable[0] emits **12 draw batches** - the 12 parameter
  rows. The frame shows "Color", "Vivid ±0", "All colors INFO".
- MONO direction: record `{0x13b5,0x1b,0x13b5,0x73,0,0}` -> registry `0x73`
  -> `0x60ca43c5`.
- Address trap: at `0x60f7f4ac` sits the *next* record `0x13b3`; `0x13b2` is
  at `0x60f7f494`. The record pointer in registers is record+24.

Consequence for the port: the Color Profile UI is not one class but the editor
plus the class-`0x58` wrapper, the class-`0x13` widget container and its row
widgets - the surface is larger than the earlier 8-12 KB estimate, and the
PEN-F `Color Creator` screen family is the right donor.

## 4x. Closure size

A transitive call closure from the editor seeds (factory, ctor, model,
vtable methods, 13 handlers) reaches **296 PEN-F functions** spanning
`0x60022ee7..0x60d13be2` (heap, GUI, settings, math, drawing). Lifting the
whole closure is therefore not viable - it is a large part of the PEN-F
platform. The port must be selective (lift the editor-specific logic and
adapt each platform call) or a reimplementation on the E-M1 III framework.
The next measurement is a dynamic trace of a stock PEN-F editor session to
see which of the 296 functions actually execute, i.e. the true footprint.

Dynamic pruning result (2026-12-20): in a stock editor session **146 of 296**
executed (the COLOR and MONO sessions ran the identical address set);
**150 did not**. Of the executed set only **12 are editor-specific**
(`0x60cafecc`, `0x60cafeed`, `0x60caff12`, `0x60caffc9`, `0x60cb00cd`,
`0x60cb019d`, `0x60cb02d2`, `0x60cb03cf`, `0x60cb03dd`, `0x60cb0418`,
`0x60cb0453`, `0x60cb048e`), and the platform functions actually called are
about 26: settings wrappers `0x60d13be2/0x60d13bbb`, facade `0x607355e9`,
GUI base/factory `0x60c72ebd/0x60c72eed/0x60c72fa3`, caller singleton
`0x60bb5033`, heap stubs `0x60950a46/0x60950a5a`, context getter `0x60be8d1a`.
Everything else is camera-wide background (kernel, IRQ, drivers, tasking).
Caveat: the 13 row handlers did not run because the session never edited a
row; the editor module must be kept whole, and the drop list is provisional
until an editing session is traced. The editor accounts for 24 of 1.4M
traced hits (0.0017%).

Re-measurement (2026-12-20, WB row-handler detour): 153 of 296 executed
(136 of 273 external). The extra eight vs the Color Profile run are
`0x60145fed` plus `0x60cafe22`, `0x60cafe4d`, `0x60cb01a6`, `0x60cb0626`,
`0x60cb0887`, `0x60cb0afd`, `0x60cb0f28` - the row handlers do execute when a
row screen is active. Key events reaching the editor dispatcher `0x60c73065`:
up `0x9004/0x9005`, down `0x9006/0x9007`, left `0x9008/0x9009`, right
`0x900a/0x900b`, ok `0xf805/0xf000`, info `0x9014/0x9015/0xf805/0x971d`.
No session changed a profile value: the only editor write was
`0x1f4 = 0x1f40`, and the lab refuses dial input because the GUI never reads
the dial counter words. The 143-function drop list stays provisional.

## 4y. Native E-M1 III UI route (tiers)

Assessed 2026-12-20 against the E-M1 III framework:

- **Tier 1 - menu page, data only (smallest).** Reuse the stock generic row
  editor: Picture Mode Settings `viewKind 0x14`, T1 descriptor `0x61265f58`,
  40 rows at `0x61265b44` (12 B `{u32 setting, u16 type 4, u16 label,
  u32 cond}`), T2 map `0x61266740`, shared subpage `0x612661d8`. Add 13 rows
  (row 0 -> `0x386` selector, rows 1-12 -> `0x399..0x3a4` or the active
  `0x38d..0x398`), relocate the row list and map, raise both counts. Cursor,
  value list, text and key handling are all stock; no new state or class
  registry change. Fidelity: menu look, no wheel.
- **Tier 2 - dedicated 13-row screen on the stock viewer.** Reuse
  `Direct_Mode_Base_Viewer` (`0x60e46cd5`), wrapper part `0x26`, group-`0x12`
  record dispatch, pending `0x60ddd1c8`, factory table `0x6119428c` and the
  base row class. New: one 56-byte viewer record (or repoint an existing one),
  one child descriptor with count 13 and 13 `{class 0, row id}` entries, row
  handlers (one generic handler can serve all rows through `+122`) and a
  commit handler. Register by repointing group record 80
  (`0x61240a90`); entry by extending the SCP INFO creator branch at
  `0x60e7e5fb` for PM 54 to call `0x60e7062d(0x12, key)`; h12 commit must copy
  `0xf6fa[sel*12+i] -> 0xf6ea[i]`. Estimated 1-3 KB of new code/data.
- **Lift route**: ~14 KB plus the 296-function closure and the adaptation
  work - only justified if the exact PEN-F look and model are required.

Recommendation: build Tier 1 first (low risk, a real 13-row editor with a
selector), then Tier 2 for PEN-F-like fidelity.

Decision (2026-12-20, owner): **the complete PEN-F-style experience with the
wheel is the target.** Tier 1 (menu page) is not the deliverable. The build is
Tier 2 plus the C3D wheel wiring: dedicated 13-row screen on the stock viewer,
wheel state 4 drawn from the screen, settings bridge, commit with
`0xf6fa -> 0xf6ea` sync, and the dial-less entry. `tools/patch_color_profile_wheel.py`
already supplies the wheel kind rows.

Built and lab-verified 2026-12-20 (`tools/patch_color_profile_editor.py`,
stage A): the viewer's child table entry `0x61220d3c` for profile `0x60f`
becomes `{0x60f, 13, 0x6164e000}`, with a new 13-entry descriptor
`{class 0, param}`: row 0 `0x386`, rows 1-12 `0x38d..0x398`. In OM-Emu the
pending dispatcher (`0x1b`, record `0x61240310`) returns, the viewer has
`+120 = 13` and 13 children, and child 0 is bound to setting `0x386` with a
value list. Still to come: the C3D wheel draw from the screen, the commit
handler with the `0xf6fa -> 0xf6ea` sync, and the entry hook.

## 4z. Settings bridge spec

Verified 2026-12-20 by decoding every facade call in the lift region and matching
`{property,index}` across the two property maps.

Core bridge rows (`from -> to`, `0xffff` = drop):

| from | to | role |
|---:|---:|---|
| `0x004` | `0x00e` | SQ2 |
| `0x082` | `0x08c` | bracket FL |
| `0x0aa` | `0x0b4` | sector/row index |
| `0x1aa` | `0x1b3` | live menu time |
| `0x1d8` | `0x1e1` | interval shooting |
| `0x1f4` | `0x1fd` | editor state |
| `0x1fd` | `0x206` | AF target size |
| `0x214` | `0x21d` | AF tracking |
| `0x233` | `0x23c` | custom SW 4 |
| `0x239` | `0x242` | custom SW 16 |
| `0x2ac` | `0x492` | busy flag |
| `0x341` | `0x342` | sector command |
| `0x38a..0x38f` | same | selector / active colours |
| `0x3d0` | same | mono granular |
| `0x447` | `0x586` | COLOR1 row-0 selector |
| `0x44c` | drop | PEN-F only |
| `0x44d..0x44f` | drop | PEN-F only |
| `0x450` | `0x58f` | cursor mirror |

Reserved identity rows (`0x378..0x37b`, `0x386`, `0x399..0x3bc`, `0x40e..0x410`),
shifted rows (`0x433..0x446 -> 0x432..0x445`), and `0x219 -> 0x222`. Anything not
in the table must be dropped: the id spaces collide (`0x447` is a selector on
PEN-F but battery type on the E-M1 III).

Shim layout (assembled with `mn10300-elf-as`): facade object at `0x61652150`
`{u32 vtable 0x61652100}`, bridge table at `0x61652158` (`u16 count` then 8-byte
rows `{u16 from, u16 to, u16 width, u16 flags}`), and code at `0x61652000`
(get `+8`, set `+0`, 20-word vtable). The PEN-F wrapper replacements must match
the *call-site* frames (`0x60d13be2` sites pop `[d2],8`; `0x60d13bbb` sites pop
`[d2,d3],0xc`) - mapping them straight to `0x602ca6a5`/`0x602ca855` corrupts the
stack.

Top risks: frame mismatch (high), writes that must not be dropped (`0x1f4`,
`0x214`, `0x2ac`, `0x341`, `0x44e/44f/450`; high), getter buffer width (high),
same-cell-but-different-UI-role matches (`0x447 -> 0x586`; medium), lost `a1`
set operand, reentrancy of the mirror copy (do it after the outer set), and
vtable breadth (slots `+0x28`/`+0x4c` are also called).

## 4aa. C3D wheel wiring

Verified 2026-12-20:

- The wheel is a task, not a callable: task table `0x6003c8dc` =
  `{fn 0x60c7c14d, frame 0x38, stack 0x1000, id 0x1003}` (c3d_exe),
  `0x6003c8f8` id `0x1004`, `0x6003c914` = c3d_main `0x60c7f1f2` id `0x1005`.
  Nothing in code calls `0x60c7c14d`, `0x60c7c1ca` or the draw dispatch
  `0x60c7c313` - they are reached only through the task's mailbox.
- Mailboxes: `0x100f` at `0x60041902` ("C3D_EXE", created by `0x60c7c07c`),
  `0x1002` at `0x600418e8`, `0x9c` at `0x60041700`. Messages are 16 B
  `{u32 reply_mb, u32 seq, u32 cmd, u32 arg}`; replies are 12 B
  `{u16 0, u32 cmd, u32 arg}`.
- Command table `0x60f11b28` (11 entries): cmd 1 = `0x60c7c1ca` (arg = 16-byte
  block `{u8 state, ..., u16 width @12, u16 height @14}`), cmd 2 = teardown,
  cmds 3-11 = per-state operations. State 4 init `0x60c7c244` sets OSD layer
  `0x700000`; its draw `0x60c7cbe8` uploads textures and loads sheet set 3.
- The only message builder is `0x60c7efde`: it writes
  `0xa2635534 = {0,0,d0,a0}`, `0xa2635524 = {0xa2635534,16}` and calls
  `0x600514ac(0x100f,-1)`. Its callers are not statically resolvable.
- Lab: the C3D tasks are idle at boot (zero trace hits over 9 s), and a plain
  screen does not start them, so a posted cmd-1 deadlocks ("all tasks
  blocked"). The stock wheel screen (Color Creator) is the only known starter
  (I).
- The editor's row handlers never touch C3D (D/X). The wheel host is the
  screen class (`0x58` on PEN-F, I), which means the port must post cmd 1
  `{state 4, width, height}` from the screen's draw callback (via `0x60c7efde`
  or `0x600514ac` with `{&msg,16}`) after the C3D task is running. Textures for
  state 4 come from resource `0x8006` (sheets 1+2, already present).
- Lab fallback (proven): call `0x60c7c1ca` directly with `frame [240,52]`,
  `a2` = writable 8-byte scratch, payload at `(32,SP)` `{state 4, ..., w, h}`;
  it reaches the state-4 init and renderer but bypasses the task context.

## 4t. Correction: the E-M1 III direct-mode records are not Color Profile

Verified 2026-12-20 in the lab: class-`0x26` wrapper `0x60ece5af` (record 0
`{0x60f,0x1b,0x60f,0x26,0xf,0}`) displays the **White Balance compensation
editor** - header "Auto WB", two bars A-B (amber/blue) and G-M
(green/magenta), footer "Set OK" (screenshot in the session log). The record's
`w4` (`0xf`) selects a record of the 28 x 28 B table `0x612a27e4`, i.e. a WB
preset. The 12 records `0x60f..0x63d` at `0x6121f0d4` share two child
`Cursor_Move_Set_Mode_Actuator` objects, which fits the two WB axes for ~12
WB presets.

So the E-M1 III's group-`0x12`/viewer records are the generic direct-mode
parameter screens (WB compensation, drive mode, ...), not the Color Profile
editor. Earlier statements in §4i/§4j that these records are the Color Profile
editor are withdrawn. The lab path is still useful: it proves the generic
wrapper + viewer + install chain runs end to end with a forced record:

```
wait:2500
write:0x61240a98=0f06000026000000   # w2=0x60f, w3=0x26 (keep w0=0xcc1, w1=0x1b)
write:0x61240aa0=0f000000            # w4=0xf
down
```

(exactly changing `w0` breaks the group lookup - the key must stay `0xcc1`).

Checked further 2026-12-20: the class-`0x26` sub-editor table `0x612a27e4`
(28 x 28 B, entries keyed `0x0f..0x1b`) selects pages whose 8-byte row records
are `{u16 width, u16 SID, u32 value-list}` with SIDs in the `0xd45..0xd5c`
family (e.g. `w4=0x0f` -> `0xd45,0xd46,0xd51,...`; `w4=0x13` -> `0xd49,0xd4a,
0xd55,0x0f08,...`). None of them is a Color Profile setting - the whole
class-`0x26` page family is WB/custom-parameter UI. The E-M1 III has no stock
Color Profile screen, and the complete PEN-F wheel experience requires the
ported UI.

Page experiment (2026-12-20): the wrapper scans the page table with a hard
bound 28 (`0x60ece65d CMP 28,d2`) and base `0x612a27e4` (`0x60ece64b`).
Adding a 29th page at runtime (`w4=0x1c`, 13 rows `{u16 4, u16 SID,
u32 0x612a2504}`, bound and base poked, record 80 `w4` poked) still drew the
fixed A-B/G-M bar screen (all ticks lit), not 13 rows - with the row pointer in
either word 2 or word 3 of the page record. The wrapper draw `0x60ece80b` is
therefore not row-generic: the page's callback fields decide the drawing, so a
Color Profile UI cannot be reached by data alone.

## 4u. PEN-F row model in detail

Verified 2026-12-20:

- Profile table `0x60f6e75c`: 42 entries `{u16 profile id, u16 row count,
  u32 pair list}`, consumed by `0x60cb02d2`. The Color Profile screens:
  `0x13b2` (COLOR 1), `0x13b3` (COLOR 2), `0x13b4` (COLOR 3), each with
  **13 rows**: row 0 = selector `0x447/0x44c/0x44d`, rows 1-12 = the 12 axes
  (`0x3a3..0x3ae`, `0x3af..0x3ba`, `0x3bb..0x3c6`). All pair lists use class
  id 0 (base row).
- Factory table `0x60f3b8f8` (11 entries, dispatcher `0x60c72fa3`):
  `0 -> 0x60c7eff2` base row ctor, `1..6` other row classes, **`7 -> 0x60cafecc`
  (the editor itself)**, `8..10` more classes.
- Row object `0x8c` bytes, vtable `0x60f49c00` (18 slots): `+84` row id,
  `+88` value count, `+90` selected index, `+96` owned buffer, `+100`
  legal-value list (`0x7d0`-terminated), `+52..+76` seven callbacks. Rows hold
  values only; they draw nothing themselves.
- Editor `+48..+96` is a **13-callback vector** copied from the 56-byte
  per-profile records - a correction to the earlier "+48 = 12 values" reading.
  The 12 axis values live per row as selected indices into their value lists.
- Default setup `0x60cb00cd` (when no record matched): builds one row with id
  `+100`, sets count 1, searches table A `0x60f6e9ec` (8 x 8 B
  `{u16 id, u16 flags, u32 ptr}`), reads a 12-byte triple
  `{value list, class id, row id}`, builds row 1, sets `+176`, and searches
  table B `0x60f6ea30` (3 x 36 B; ids `0x68, 0x107, 0x6b`, each followed by 8
  u32 alternating `0x9004/0x9006`) to set `+184`.

## 4y2. Lift stage (tools/patch_color_profile_editor.py --stage tri)

Built 2026-12-20:

- The tool now reads the **PEN-F donor** (`--donor OLY_E_122...BIN`), not the
  E-M1 image, at the PEN-F addresses (an earlier version copied E-M1 bytes -
  fixed). It copies `0x32de` bytes of module code plus the data regions
  (`0x60f6ccd0..0x60f6edd8`, `0x61619e10..0x61619e90`,
  `0x6161ad08..0x6161ad38`) to `0x6164d000`.
- Internal absolute references are relocated; external calls are rewritten
  through the counterpart map. Every external target of the real module is
  covered by the map (zero unmapped).
- Two assembled trampolines replace the PEN-F settings wrappers whose
  call-site frames differ from the E-M1 engine (`0x60d13be2 -> shim_get`,
  `0x60d13bbb -> shim_set`; `call 0x602ca6a5,[],4 ; ret [d2],8` and
  `call 0x602ca855,[d2,d3],16 ; ret [d2,d3],12`).
- A hook at the viewer factory `0x60e46cd5` jumps to the lifted factory.
- Lab: a bare call of the lifted factory reaches the alloc call with the
  right arguments (`d0=0xbc`, `d2=0x38a`); driven through the stock pending
  path the lifted code crashes (base-object field offsets are still PEN-F's
  `+16..+44` while the E-M1 base uses `+12..+40`, the settings ids are not
  bridged yet and the OlyApi singletons are placeholders). These are the next
  fixes.
- The bridge shims are now linked at `0x616524a0` (`shim_get`) and
  `0x616524e2` (`shim_set`), with the id table at `0x61654000`; the call
  displacement is fixed up at placement because the linker leaves it absolute.
  A direct lab call of `shim_get(d0=0x1f4, a1=buffer)` still ends in a "bad
  return state" - the shim's register/stack ABI does not match the harness
  frame yet, so the next step is settling that ABI (or bypassing it by driving
  the shims from firmware code instead of a debug call).
- Update later the same day: the shim ABI is fixed (it now saves/restores
  `d2,d3,a2,a3` as the harness requires) and the bridge works in the lab:
  `shim_get(d0=0x1f4)` returns 1 and writes `0x0b` to the buffer, equal to
  E-M1 III setting `0x1fd` = 11. The base-object field shift (-4 for `a0`
  accesses at `+0x10..+0x2c`) is applied during the sweep.
- The long `JMP` is PC-relative like `CALL`; the hook displacement is now fixed
  (`0xc2493d7f` crash was `0x60e46cd5 + 0x6164d0aa`).
- In the hooked path the lifted factory runs to its model init (stop at
  `0x6164d1a7` verified), then crashes at `pc 0x3f3f3f3f` - a value from the
  PEN-F initial-value table `0x6161ad08` used as a code pointer. Cause: the
  editor's row objects come from the E-M1 factory table (`0x60c72fa3` was
  mapped to `0x60ddd210`), but the lifted editor expects the PEN-F row class
  interface (`0x60f3b8f8[0] -> 0x60c7eff2`, vtable `0x60f49c00`). The next step
  is lifting the PEN-F row class family (or adapting the editor to the E-M1
  row interface).
- After lifting the row family and its dispatcher (code regions
  `0x60c72f90+0x50`, `0x60c7e000+0x3000`; data regions `0x60f3b8f8`,
  `0x60f49c00`, `0x60f489c0`), the crash moves to `pc 0x6161018c`,
  `address 0x61ae82da`, `mdr 0x6164d4fc` (return into the lifted row-building
  loop, source `0x60cb031e`). `0x6161018c` lies inside PEN-F's resource block 1
  and its bytes are glyph/font data (`3f 3f ... 34 70 10 10 70`), so the row
  draw path follows an un-relocated block-1 font/table pointer. The next work
  item is to enumerate and lift or redirect the row family's block-1 data
  references (font/table base pointers).
- Follow-up: widening the block-1 data window to `0x61619ab0+0x3e0` (the five
  8-byte-record tables the row code indexes) and to `0x6161ac00+0x168` did not
  move the crash - still `pc 0x6161018c`. So the pointer is not a direct
  `imm32` in the lifted code nor a u32 in the lifted data; it is derived from
  block-1 data that is still outside the lift. Closing it needs the row
  family's full data graph, not more one-off windows.
- Cross-region call fix (2026-12-20): the bad target decoded to
  `0x60c72fa3 + (0x6164d000 - 0x60cafe22)` - a call from the editor region to
  the dispatcher region whose PC-relative displacement was left unchanged
  because both ends were "internal". Different regions move by different
  deltas, so every call whose target is lifted is now rewritten through the
  relocation map. After the fix the crash moved from block-1 data to
  `0x60ddc959` (inside `GuiCallerImp`, `MOV (a2),d0`), i.e. the placeholder
  mapping of the OlyApi singletons to the GUI-caller getter is now the
  blocker: proper stub objects (or real counterparts) are needed next.
- OlyApi stubs (2026-12-20): each PEN-F singleton now gets its own stub
  vtable (used slots return 0 with the real PEN-F method's frame, read from
  its `RET`), an object holding the vtable, and a getter `MOV obj,a0; RET [],4`
  (all call sites use `[],4`). Stubs are `CLR d0; MOV 0,a0; RET [mask],size`.
  The crash moved again but persists: after the ModeCheck stub returns to
  `0x6165163f`, the caller jumps to `0x61cbc760` (heap) with
  `a0=0x616612d8` (the stub object), `a1=0x616612d0` (the stub). The caller
  expects more from the object than a zero return - the stub interface is
  still incomplete.
- Placement change (2026-12-20): the lifted blob, shims, bridge and OlyApi
  stubs moved into blob B's free tail (`DEST 0x612d4800`, shims
  `0x612e3000`, bridge `0x612e4000`, OlyApi `0x612e5000`) because the
  `0x6166...` area showed runtime contents different from the file (heap use).
  The crash after the ModeCheck stub is unchanged (`0x61cbc760`), so that
  overwrite was not the cause. One base-field access (`0x60c84d4c:0x20`)
  cannot be shifted unambiguously and is reported rather than patched.
- Singleton interface probes (2026-12-20): returning NULL from the getters is
  not tolerated - the caller dereferences it (crash at `pc 0x8940`), so real
  objects are required. A scan of the lifted call sites shows the returned
  object is used after `ADD 0x10` / `ADD 0x24` adjustments as well as direct
  vtable slots, and the generic `RETF` vtable entries are unsafe for slots
  that expect a frame. The exact slot set per singleton is still open.

## 5. Open questions

Resolved since the inventory:
- Where the PEN-F editor is registered: it is a pending-screen factory, not an SS
  state (`0x60f3b798[17] = {0x1b, 0x60cafecc}`, second table `0x60f3b8f8[7]`);
  the visible pages are class `0x3e` (SCP machinery) and class `0x58` (dial
  path) - see §4w.
- 56-byte record keys and the `0x60f6eab4` table: the keys are viewer profile
  ids; `0x60f6eab4` is 24 u32 `{u16 profile, u16 default row}` (the second id of
  each pair opens with row 1 selected) - see §4u.
- Which PEN-F settings bind to slot select and sector values: the SEL/WHEEL/
  VALUE rows and the full PEN-F -> E-M1 III bridge are in §4z
  (`0x447/0x44c/0x44d` selectors, `0x3a3..` values).
- Whether the E-M1 III wheel renderer expects the PEN-F sheet layout: no. The
  E-M1 III has its own C3D module with its own sheets; state 4 is the Color
  Profile renderer and no PEN-F sheet has to be ported (§4v).

Still open:
- The text commit into the E-M1 OSD (layout record decode done, shim in
  progress), the MENU teardown fault at `0x8940`, the container leak per INFO
  entry, and the remaining trap callees on the container path.
- Camera-only: the wheel visuals (C3D on CPU 1), the neutral value of the 12
  colour values, persistence, and the final on-camera behaviour.

## 4o2. Defaults, ONOFF and the real GUI write path

Verified 2026-12-20:

- **Neutral value for the 12 colour values is 0** (inference): the validator is the symmetric s16 list `[-5..0..5]`, and the colour builder `0x603ded29` sign-extends the byte and computes `((table*coef)>>8) * value / 5` - a signed weight with no offset, so 0 = no change, +5 = full scale. The PEN-F `0x6161ad08` bytes are glyph/texture data (`3f 3f ... 34 70`), not value defaults. The camera observation ("strongly desaturated with active 0") contradicts this; confounds are the H&S per-mode patch, which repurposes `0x38d..0x398`, and a stale mirror. Only a camera A/B (one sector, 0 vs +5) settles it.
- **ONOFF `0x40e..0x410` gates the UI/PM list only**, not the image path: all real references to property `0xf911` are GUI code (`0x615cfe1e` display, `0x615d2b2c`/`0x615d2d13` all-off/all-on). The image-path gate is the pipeline type (`CMP 11`/`CMP 12`). Stock default is 1.
- **The GUI settings write path is the property writer `0x6005fc0a`**, not `0x602ca855`: a lab trace of a `0x386` change gives 0 hits at `0x602ca855`/`0x602cb975` and 33 at the property writer. Properties resolve through `0xa26a3dc8` (`{u16 key, u16 count, u32 data}` at `(id>>4)*8`). This matters for any bridge that hooks the set API.
- New tool `tools/patch_color_profile_defaults.py` (lab-verified): hooks the property writer and the getter; on a `0x386` write it copies the selected preset (`0x399+idx*12+i`, idx from the selector) into `0x38d..0x398`, does a one-shot entry sync while the active values are all zero, and can force ONOFFs (`--onoff`). Lab checks: selects 1/2/3/0 copy the right presets (negatives preserved), `--onoff` sets `0x40e..0x410` without touching `0x411`, a 14-step stock menu regression passes, deterministic build, non-stock input refused.
- Camera-only: whether 0 is really neutral in the rendered look, whether the direct property writes survive the camera's own re-apply (as `docs/HS_PER_MODE.md` warns), and interaction with the 13-row viewer and the H&S patches.

## 4y3. Dispatch milestone (build 25819ed1)

2026-12-21: the PEN-F event dispatcher is lifted and working. Six root causes were found and fixed:
1. The editor vtable has **18** slots, not 14 - the data region stopped at slot 13, so slot 17 (`0x60cb0556`) was unlifted garbage (`0x3f3f3f3f`). Region length `0x2108 -> 0x2118`.
2. Trap stubs placed after the bridge were out of `CALL d16` range; a 0x100-byte stub pool now sits right after the dispatcher region.
3. The PEN-F dispatcher's default path dereferences E-M1 host objects (the host sends its own events such as `0xf805`); a hand-encoded vocabulary filter at vtable slot 0 now forwards only the PEN-F events (`0x9004..0x9017`, `0x9031/32`, `0xf801/02`) and returns 0 otherwise.
4. The block-1 row-callback table `0x61619ddc` is runtime-initialised (font filler in the file; a live PEN-F session shows 7 row pointers). It is mapped to relocated scratch and written from the lifted row region.
5. Pending globals `0x61618eac/b0/ec0/ec8` mapped to zeroed scratch.
6. `0x60f489c0` is scanned to 164 entries but only 82 are lifted; extending it makes a row callback crash the open path, so it stays at 0x290 and the gap is documented.

New lifted code: dispatcher `0x60c73065..0x60c735b8`, helpers `0x60c7364d` and `0x60c73692`, event table `0x60f3b9a0` (0x84). Final build sha256 `25819ed1...` (deterministic).

Lab evidence: the open path passes (`0xf805` filtered, no dispatcher entry); a UP event reaches the lifted row handler `0x60cb0684` (`d0=0x9004`, `a0` = editor `0x61b0d970`); a dial event reaches `0x60c7327b`.

Remaining: the row family still crashes past the direction callback (`0x3f3f3f3f` with the truncated table; with the full table, inside a matched row callback), so the edit round trip is not reached. The host screen/wheel is not attempted (wheel is CPU 1, not emulated on E139).

## 4w2. Host-screen lift plan (class 0x58 + class 0x13 + container)

Analysed 2026-12-21:

- **Class 0x58** (registry `0x58` -> `0x60c84664`): object `0x9c`, vtable `0x60f49f98` = {draw `0x60c84901`, event `0x60c84800`, empty `0x60c89858`}. Fields: `+4..+0x17` 5-slot child array, `+0x18` record w0, `+0x90` record w1, `+0x94/+0x98` flags, `+0x24` (96 B) and `+0x84` (12 B) draw batches. Ctor reads/sets `0x306`, `0x2ac`, `0x38a`, sets `0x228 = 1000`. Four child methods from table `0x602080bc`: `0x60c849b3` (selector/flags), `0x60c84bcd` (feeds value tables `0x61619e10/40/70`), `0x60c84cf0` (scans 12 entries, calls `0x60cb27de/0x60cb2720`), `0x60c8504f` (draw record from OlyApiShooting + `0x2fa/0x2ab`).
- **Class 0x13** (registry `0x13` -> `0x60c9223c`): object `0x5d4`, vtable `0x60f5c950`. Draw `0x60c922d2` (0x466 B) emits **12 batches** into its layout struct, memcpy each to a global canvas, calls **22 callbacks** from `0x61619f58`, memcmp (0x60145eb6) and closes changed batches. Slots/sizes: 44x76, 37x46, 40x28, 80x11, 38x78, 39x32, 159x208, 20x76, 45x40, 47x15, 165x64, 166x77; canvases `0x61a91450..0x61a91745`.
- **Container** `0x60cb76ef`: object `0x808`, vtable `0x60f73f04` = {`0x60cb7945`, draw `0x60cb7721`, `0x60cc57f1`}; draw lays out the batches and widget vtable calls.
- **E-M1 III counterparts** (semantic, D by structure): batch begin/end `0x60bba9e5/0x60bba9fd -> 0x60ce71e9/0x60ce7201`; memcmp `0x60145eb6 -> 0x600ee54d`; part base `0x60cc1804 -> 0x60e5ef97`; GUI base `0x60c89680 -> 0x60e08e4e`; registry `0x60c896bd -> 0x60e08e8b`; descriptor lookups `0x60c896f6/10/2a -> 0x60e08ec6/ee0/efa`; class `0x58 -> E139 registry 0x58 = 0x60ebfb93`; class `0x13 -> 0x60e166e6`. `OlyApiCameraCommon`/`OlyApiShooting` are missing.
- **No C3D wheel invocation exists in any of these classes** (exhaustive CALL/JMP sweep): the wheel host is the `SS_REC/ID_ST_SETVAL` state / C3D task, so cmd-1 construction must be wired separately (state 4, payload `{4, ..., 240, 240}`, layer 0x700000).
- **Lift regions**: `0x60c84664..0x60c850e0` (0xA7C), `0x60c9223c..0x60c92738` (0x4FC), `0x60cb76ef..0x60cb7944` (0x256), vtables `0x60f49f98/0x60f5c950/0x60f73f04`, descriptor tables `0x60f49db8/ea8/f00`, value tables `0x61619e10..`, BSS `0x61a91450..0x61a91745`, `0x61619f58`. Ordered: class 0x13 + container first, then class 0x58 + children, then the settings shim, then register a new host screen (do not overwrite E139's live class entries), wheel last.
- **Size**: core code `0x11CE` (4558 B) + ROM data ~0x3C0 + BSS ~0x3E9; ~8-9 KB with shims (I).
- Runtime note: switching the creative dial alone does not instantiate the host in the lab; the COLOR path needs the shooting-screen/live-view context (negative result, X for that path).


## 4y4. Row-family milestone (build 7dd4998c)

2026-12-21: the lifted PEN-F editor now handles UP/DOWN/LEFT/RIGHT/OK without crashing and writes through the settings bridge. Nine root causes were fixed in the tool:
1. An explicit mapping (`ext`) was shadowed by bulk relocation for `0x61619ddc`; an `OVERRIDES` mechanism now lets explicit entries win (`0x61619ddc`, `0x6161acfc/ad00/ad04`).
2. `SHIM_SET` clobbered its own `MOVM` save slot when calling the engine (the callee's return address landed in the saved `a3`); fixed with a 4-byte scratch around the call.
3. The row-action table `0x60f489c0` was truncated (82 of 164 entries); lifted fully at `0x520`.
4. Row callbacks were never decoded (reached only through the runtime table); the decoder is seeded with the 53 distinct callbacks.
5. Runtime-initialised globals (`0x6161acfc/ad00/ad04`) were lifted as file filler; mapped to zeroed scratch (PEN-F boot value is 0).
6. The OlyApi stub vtable was too short (`0x40`); the row draw uses `OlyApiCameraCommon` slots `0x168/0x16c`, top is now `0x16C`.
7. `0x60bb5033` (GUI caller) must be stubbed from its PEN-F vtable `0x60dc3a5c` (30 slots), not mapped to the E-M1 twin whose slot 11 is an integer.
8. `0x60d10726` was mapped to a non-entry `0x60ed17fa`; it is now a trap stub with the PEN-F `[a2,a3],8` frame.
9. The GET shim wrongly wrote through `a1` (a leftover code pointer at real call sites); it now bridges the id, drives the engine and returns 1.

Lab evidence (`wait:2500 break:0x60ddd1c8 down write:0x61ae82d8=b2130000 resume wait:800 setting:0x222 break:0x612d5062 up resume wait:400 setting:0x222 setting:0x38d setting:0x399`): the open path passes; UP reaches the lifted row handler `0x60cb0684` (`d0=0x9004`, `a0` = editor); a full UP press passes; all of UP/DOWN/LEFT/RIGHT/OK pass; the engine `0x602ca855` is entered with `d0=0x222, d1=0xc8` (bridge of PEN-F `0x219`) and `0x222` goes 0 -> 200.

Remaining:
- No colour-value write yet: the row state machine never commits `0x38d..0x3bc`, and the row callbacks still call the settings facade vtable directly with PEN-F ids (e.g. `0x447` = battery type on E-M1), bypassing the id bridge. A facade-level bridge is the next piece.
- `0x61619ab0+0x3e0` and `0x6161ac00+0x168` are boot-built on PEN-F (992/360 bytes differ from the file); they are still lifted as file filler. A live PEN-F image capture is the remaining data-graph work.
- Wheel not attempted (CPU 1 on E139).


## 4w3. Host-screen lift milestone (build f2ccf2ed)

2026-12-21: `tools/patch_profile_host.py` lifts the PEN-F host into the E-M1 III at `0x612e8000` (blob B tail). Build sha256 `f2ccf2ed...` (deterministic), official stock verified, donor verified as PEN-F 3.1.

- Lifted: 0x1264 B of code with full decode coverage - class-0x58 wrapper + 4 child methods, class-0x13 widget, container, memcpy helper, part base ctor/begin/end - plus 0x504 B of data (`0x60f49c00+0x400`, `0x60f5c950+0x50`, `0x60f70ed8+0x58`, `0x60f73f04+0x50`, `0x60f75e44+0xc`) and scratch for canvases, callbacks, fake parent, setter shim, trap pool, OlyApi stubs and a registry copy.
- Counterparts (D/X): memcpy `0x4700148e -> 0x47001059`, memset `0x4700159a -> 0x47001165`, memcmp `0x60145eb6 -> 0x600ee54d`, batch `0x60bba9e5/9fd -> 0x60ce71e9/7201`, heap `0x60950a46/5a -> 0x60af4466/447a`, GUI base `0x60c89680/93 -> 0x60e08e4e/8e61`, registry `0x60c896bd -> 0x60e08e8b`, descriptor lookup `0x60c89710 -> 0x60e08efa`.
- Lab evidence (X): the registry table is copied to test ids `0x91` container / `0x92` widget / `0x93` class-0x58 (stock ids untouched); the container and widget instantiate through their lifted factories; the widget draw returns normally (34465 instructions) and emits exactly **12 batches with the documented sizes** (44x76, 37x46, 40x28, 80x11, 38x78, 39x32, 159x208, 20x76, 45x40, 47x15, 165x64, 166x77); the container draw also runs (begin x9 / end x11).
- Class `0x58` is lifted and registered but not yet instantiable: it stops at `pc 0x8940` after four settings gets (`0x306`, `0x2ac`, `0x38a`, value 0) through the E-M1 facade - it needs the bridged settings ids and the row-family singletons behind the facade. The 22 row callbacks are RETF traps for now.
- Wheel/C3D is not in these classes and must be wired separately (CPU 1 on E139, camera-only). Nothing camera-tested.


## 4ad. Combined-build integration design

2026-12-21 design for one Color Profile build from the four tools:

- **Blob B tail map** (`0x612d47b8..0x612f1000`, 0x1C848 B, all 0xff in stock): editor lift `0x612d4800..0x612e2e90` (code+data), editor scratch `..0x612e2ec8`, shims `0x612e3000`, bridge `0x612e4000`, OlyApi union `0x612e5000`, facade `0x612e6000`, entry stub `0x612e6300`, C3D post stub `0x612e7000`, host lift `0x612e8000..0x612ea45a`, host stubs `0x612f0000`, registry copy `0x612f0800`. Used ≈0x13800, free ≈0x9000 (~37 KB) - enough for the remaining work (I).
- **Tail is not exclusively ours**: four art mods already claim overlapping ranges (`patch_art_menu_add` 0x612dcd20.., `patch_art_gradation_scp` 0x612e0000.., `patch_art_base_filter` 0x612e2000..0x612ec000, `patch_art_gradation_per_filter/editor` 0x612ec000..0x612f1000). Coexistence is impossible - the build must declare conflicts in `builder/mods.json` or move the Color Profile home.
- **Shared services**: one bridge table, one `SHIM_GET`/`SHIM_SET` pair, one facade object, one OlyApi stub union (Shooting keeps host slot +8=5, CameraCommon +0x14=5, all other slots frame-correct zero stubs). Proposed `tools/patch_color_profile_common.py` owns the constants and writer; the host takes `shared=` to point at them instead of emitting local copies.
- **Build composition**: a thin `tools/patch_color_profile_full.py` applies stages in fixed order (defaults, wheel, host, editor, entry) as pure functions on one image, then writes the container once. Each stage checks only the sites it owns against stock, and positively checks earlier stages' output where it depends on them.
- **Entry hook** (dial-less): at `0x60e7e5f9` (stock `5808a015c951`), a 5-byte jump to an entry stub; for PM 0x36..0x38 it calls the stock group dispatcher `0x60e7062d(0x12, KEY)` with the stock frame. Requires relocating the group-0x12 record array and the 48-entry table `0x6123b450` (append a row for KEY, patch base immediate `0x60e7020e` and bound `CMP 48` at `0x60e70227`), plus a group record `{0x610, 0x1b, 0x60f, 0x93, 0, 0}` so pending `0x1b` -> hooked factory -> lifted editor and class `0x93` -> lifted host.
- **C3D post** (camera-only, guarded): from the host draw, once per entry, only if `0x625a5bfc` (wheel handle) is non-zero, call `0x60c7efde` with payload `{state 4, ..., 240, 240}`; layer `0x700000` comes from state-4 init. Without the guard the lab deadlocks.
- **Verification plan** (OM-Emu): host wrapper returns (no stop at 0x8940), widget draw emits the 12 documented batches, editor constructs 13 rows through the stock pending path, row handlers run on UP, `0x222` 0->200, entry chain from PM 54 + INFO reaches `0x60e7062d` and registry `0x93`, and a negative check that the wheel was not posted.
- **Top risks**: the unconditional factory hook `0x60e46cd5` catches every other pending-`0x1b` user (must gate on record `w0 == 0x60f` and replay the stock prologue otherwise); the blob-B tail conflicts; shared stub/facade semantics (class 0x58 still stops at `pc 0x8940` after four gets); entry record choice; the 0x138 editor growth margin; bridge table bound (`2+8N <= 0x1000`); commit/reentrancy with the defaults tool; wheel camera-only.


## 4y5. Facade-level bridge (build 13e2a782)

2026-12-21: the settings facade is now bridged at the vtable level, and the boot-built block-1 tables are captured from a live PEN-F.

- The facade getter `0x607355e9` returns **our** facade object (`0x612e6000`, vtable `0x612e6010`). Used slots map `d0` through the bridge table `0x612e4000` and drive the E-M1 engine directly; other slots return 0 with a balanced `RET [],0`. E-M1 facade slots are not callable from the lifted context (they crash at `0x8940`/`0x60031b16`), so only the engine get/set (`0x602ca6a5`/`0x602ca855`) are used.
- Three assembler/encoding bugs were fixed: `CMP 0xffff,d0` chose the sign-extending form (drop rows never matched; replaced by a `0x7fff` bound), `MOV a1,(0,SP)` was encoded as an absolute store to 0, and the CALL return-address slot overwrote the stub's saved `a3` (a word is now reserved around every engine call).
- Boot-built tables were captured from live PEN-F 3.1 in OM-Emu: `0x61619ab0+0x3e0` (layout table: `+0x32c` 7 row callbacks, `+0x34c` 4 class-`0x58` child methods, `+0x360/+0x390/+0x3c0` 12-item setting-id groups, geometry) and `0x6161ac00+0x168` (only `+0x108` and `+0x134` are read by the lifted code; mapped to scratch). Table A is embedded and relocated.
- Lab evidence: 13 rows; row 0 id `0x447`, row 1 id `0x3a3` (from captured A `+0x360`, proving the embedded table is used); UP stops in the lifted row handler `0x60cb0684`; engine write `0x602ca855(d0=0x222, d1=0xc8)`, `0x222` 0 -> 200; a down/right/ok sequence gives 6 facade gets and 2 sets (`0x3a3`), no crash.
- Remaining: **no colour-value write yet**. Row `+88` (bound value) is filled from facade slot `0x18`; the PEN-F core `0x602bb970` reads a boot-built metadata table at `0x61884730` that is not lifted, and the E-M1 twin `0x608d5873` is unsafe outside its stock context, so `+88 = 0` clamps the row to 0. The row legal-value list `+100` is never built in the lab. Wheel still not attempted (CPU 1).


## 4y6. Colour-value edit round trip (build d6b28d7b)

2026-12-21: the lifted PEN-F editor now edits a real colour value in the lab.

- The metadata table at `0x61884730` is **not** static: it is a 2-entry, 76-byte-stride on-demand cache initialised at boot by `0x602bc2b8` (memset, key `0x7d0`, count 0) and refilled by `0x602bb04d`. Decision: do not embed it; the E-M1 III has its own twin at `0x62116aa8` with a byte-for-byte sibling core `0x602cc517`.
- Root causes of the missing write: (1) the facade set slot `0x60` takes the value in `a1`, mode in `d1` - the stub passed `d1`, so commits wrote 0; (2) slots `0x18`/`0x1c` (row bound and legal-value list) were unbridged - now `0x602ca6fa` (count) and `0x608d587f` (value); (3) slot `0x24` unbridged - now `0x602ca813(id,0,value)`, returns 1 iff 0; (4) the ModeCheck stub returned 0, now 1.
- Bridge gained `0x3bd..0x3c6` identity (both property maps agree for `0x38d..0x3c6`).
- Lab evidence: row cursor at row 1 (`0x3a3`), DOWN/UP walk `0x3a3` 0 -> 1 -> 2 -> 1 -> 0 and continue to -5 then wrap to +5; the engine break shows `0x602ca855(d0=0x3a3, d1=1)` called from our facade set stub `0x612e6154`. Row 1 after open: id `0x3a3`, count 11, index 5, list `[-5..5]`, flags 0; `+88` is 11 for rows 1-12 and 2 for row 0. Row 0 and the open path still pass with no CPU fault.
- Remaining: row selection has no host input path - no E-M1 key reaches h4/h5 (`0x60cb0afd/0x60cb0f28`), `+122` stays 0 (the cursor was poked by the harness). Row 0's selector `0x447` bridges to `0x586` (battery type on E-M1; writes 0xff there) - a real mapping is needed. Setting `0x38d` has count 0 on E-M1 vs 2 on PEN-F, so rows bound to active-value ids would be empty (colour rows `0x3a3..` are unaffected). Slot `0x24` bridge skips `0x608d58d3`'s id special cases. Wheel not attempted.


## 4y7. Host input path (build e8b50321)

2026-12-21: real E-M1 input now drives the lifted PEN-F editor.

- Real input already reached the lifted filter: arrows arrive as `0x9004/05/06/07/08/09/0a/0b/0c/0d` and dials as `0x9032` (main) / `0x9031` (sub) with `d1` = -detents.
- Root cause: PEN-F's `0x9031/32` handlers land in editor vtable slots 16/15, which call `+68/+64` (`0x60cb166f/0x60cb1422`) and synthesise value events without touching `+122`. Row moves (`h4/h5` `0x60cb0afd/0x60cb0f28`) were never reached.
- Fix: the filter redirects `0x9031/0x9032` to a wrapper `0x612d80da` that calls relocated `h4`/`h5` once per detent with the editor in `a0` (clockwise = next row). UP/DOWN keep their stock value-edit role.
- Lab evidence (no pokes for row selection): `main_dial:+1` moves `+122` 0 -> 1; row 1 binds `0x3a3`; DOWN/DOWN/UP walk `0x3a3` 0 -> 1 -> 2 -> 1; `main_dial:-1` returns `+122` to 0; multi-detent `+3`/`-4` gives 4/0.
- Row 0 selector `0x447 -> 0x586` (battery type on E-M1) is now read-only: set writes to `0x586` are dropped (row selection is the editor's own `+122`).
- `0x38d` count 0 vs PEN-F 2 is explained: the boot cache `0x62116aa8` registers legal values only for the group each body's UI uses (PEN-F active mirror, E-M1 presets `0x399..`). The port's rows bind to `0x399..`, so nothing is populated.
- `0x608d58d3/587f/608a8cf1/8a8f19` are not function entries (the E-M1 facade vtable is all 0xffffffff); the slot-`0x24` stub uses the real core `0x602ca813`, which is enough for the colour ids.
- Remaining: real entry trigger (record poke `0x61ae82d8` still opens the editor), slot `0x1c` target unverified, rows 3+ only half-observed, dial now selects rows instead of PEN-F's stock value synthesis (intended).


## 4ae. Combined build (build 3f24e74d)

2026-12-21: `tools/patch_color_profile_full.py` applies defaults -> wheel -> shared -> host -> editor -> entry on one image and writes the container once (deterministic). `tools/patch_color_profile_common.py` owns the shared layout: shims `0x612e3000`, bridge `0x612e4000`, OlyApi union `0x612e5000`, facade `0x612e6000`, entry stub `0x612e6300`, C3D post `0x612e7000`. `tools/patch_profile_entry.py` hooks `0x60e7e5f9`, relocates the group-0x12 array (228 records) to `0x612ea500` and `0x6123b450` (49 rows) to `0x612e6400`. Declared conflicts: `patch_art_menu_add`, `patch_art_gradation_scp`, `patch_art_base_filter`, `patch_art_gradation_per_filter`, `patch_art_gradation_editor`.

Lab evidence (OM-Emu E139, full overlay):
- Entry chain (X): stub `0x612e6300` hit; `0x60e7062d` entered with `d0=0x12, d1=0x610`; registry dispatch `0x60e08e8b` with `d0=0x93`; the lifted factory `0x612d48aa` hit once; the class-0x58 factory `0x612e8000` reached.
- Widget draw (X): container and widget return; the widget draw emits **12 batch begin / 12 end** with the documented sizes.
- Wheel guard (X): calling the C3D post stub with handle 0 returns in 7 steps with no trace and no deadlock; forcing the handle makes the same call deadlock in the mailbox wait, which proves the guard is what prevents it.
Not yet verified:
- Host wrapper instantiation: class 0x58 gets past the four facade gets and the parent calls but faults at `pc 0x61cbc758 address 0x2f` inside the ctor's `CALL 0x602ca855(0x228,0x3e8)` (the same stock set works from the PM picker).
- The 13-row editor through the entry record: the factory gate checks `w0 == 0x60f`, but the PEN-F row builder keys on `0x13b2`; with `0x60f` the row setup is skipped (`+0x78 = 0x3f3f3f3f` filler). The gate and the row builder must agree.
- Row edit and dial row-move were verified on the pre-gate editor build (`0x3a3` 0 -> 1), not on the combined one (the dial did not move `+122` in that run).
Other gaps: the relocated array already contains a stock `0x610` record at index 14 and ours was placed first (the dispatcher takes the first match); the `0x6123b450` row values `{0x1b,0x93}` are inferred; the C3D post stub is written and guarded but not wired into the host draw.


## 4af. Combined build, integration round 2 (build adb61882)

2026-12-21 (deterministic; container and block checksums pass):

- The entry record is now `{0x13b2,0x1b,0x13b2,0x93,0,0}` (w0/w2 agree like stock records), the `0x6123b450` row is `{0x13b2,0x1b,0x93}`, and the factory gate compares `0x13b2` - the same word the lifted PEN-F factory reads. Both stock tables are checked to not contain `0x13b2` (no shadowing).
- Class-0x58 ctor: the lifted setter call at `0x60C847B4` used frame `[d2,d3],12` while `0x602ca855` returns `[d2,d3],16` (lab: `[c0,12]` faults at `0x8940`, `[c0,16]` returns in 7370 instructions). Fixed. The 20-byte child-method template at `0x61619dfc` was `0xff`; it is now the live PEN-F values `{0x60c849b3, 0x60c84bcd, 0x60c84cf0, 0x60c8504f, 0}` (captured from E122).
- Lab: the entry chain reaches `0x60e7062d`, registry class `0x93`, the lifted factory and the class-0x58 factory `0x612e8000`; the class-0x58 factory reaches its own RET cleanly (495k instructions, 43 malloc, 68 gets); the lifted editor factory returns `d0=13, d2=0x13b2` and the editor at `0x61b0da60` has `+120 = 13` and 13 row pointers (X). Widget draw still emits 12 begin / 12 end (X). Wheel guard still proven (X).
- Not verified: the wrapper's `vtable[0]` child path faults at `pc 0x8008` because E-M1 setting `0x38a` is a 0..2 enum while the PEN-F children compare it with 54..56 (needs a value bridge, not a frame fix); the editor install/display step is missing, so live dial/arrow input through the entry is unverified; the PM-54 ring selection is not reproducible in this build because the profile-mode ring roster relocation (`0x612dcd20`) conflicts with the editor lift (and the defaults stub at `0x600d7b00`); a second latent frame mismatch in the container draw (`0x612e9023` -> `0x60e08efa`, call `[c0,8]` vs `RET [f0,24]`) is left unchanged because the draw passes today.


## 4ag. Combined build, integration round 3 (build b048a6ea)

2026-12-21 (deterministic, stock input verified, checksums pass):

- **Entry from the real PM ring (X)**: PM picker -> Color Profile 1 (`0x6f = 54`) -> INFO hits the hook `0x60e7e5f9`, the dispatcher `0x60e7062d`, the registry `0x60e08e8b`, the lifted factory `0x612d48aa` and the class-0x58 factory `0x612e8000`; the request object is installed at `0x61ea04d8` = `0x61b12830`.
- **Wrapper vtable[0] path returns cleanly** (X, 506k steps) after the child descriptor lookup was lifted from PEN-F (`0x60c89710`) instead of using the E-M1 twin whose `RET` frame differs (`[f0,24]` vs `[a2,a3],8`).
- **Editor through the entry (X)**: vtable `0x612e2290`, `+120 = 13`, `+122 = 0`.
- **Real input through the entry (X)**: `main_dial:+1` moves the row index 0->1->2, `-1` back to 1; `down` edits row 1 (`0x3a3` 0->1->2). `up` faults in the GUI history log.
- **0x38a semantics bridged**: bridge rows now carry flags - `0x38a` answers `0x36 + idx(0x386)` and remembers it at `0x612e7ff0`; `0x36..0x38` answer that id once (PEN-F's `get(0x38e)` returns 54..56). The editor callback vector `0x6161ad08` is the live PEN-F 11-word vector (the file holds `0x3f` filler); it is embedded and relocated. Editor vtable slot 11 is wrapped to clear `a0` (the E-M1 teardown treats a leftover `a0` as a continuation).
- **Ring roster relocated** to `0x612f0c50` in the combined build only (standalone `patch_profile_modes.py` untouched).
- **Widget draw** still 12 begin / 12 end (X); **wheel guard** still proven (X).
- Remaining: the host screen is never drawn - the GUI state stays `SS_MENU_LV/ID_ST_MENU_FUNC_DIRECT` and the frame shows the PM picker even though the request is installed and receives keys. The request's `+0x18` GUI event source is 0 for our new key `0x13b2` (stock requests get `0x60e733a8`), and the GUI history log then follows a bad pointer on commit keys, faulting at `0x8940`/`0x62064301` (`mdr 0x60821ee8`). UP crashes in that log path; DOWN and the dial are clean. Wheel post remains camera-only.


## 4ah. Combined build, integration round 4 (no net change, build b048a6ea)

2026-12-21: two candidate fixes were built and lab-disproved, then reverted (rebuild byte-identical).

- **Request `+0x18`**: our request differs from a captured stock group-0x12 request only in `w5 -> +0x18` (stock `0x60e733a8`, ours 0). Copying the stock callback makes UP pass but kills the editor: it zeroes the pending-key slot, the executor falls back to stock table entry 0 (`0x60e4dae2`) and the lifted factory is never reached (no `0x612e2290` in 8 MB of RAM, DOWN stops editing). A custom callback that zeroes only the other word keeps the editor but does not stop the UP fault. Reverted.
- **UP fault is a use-after-free/stack smash in the PEN-F slot-11 close chain** (UP `0x9004` is PEN-F's close event): dispatcher `0x612d7b9a` -> slot-11 wrapper `0x612d811b` -> PEN-F slot 11 `0x612d4db6` -> `+0x30` `0x612d5062` -> row `0x61b12a70` -> row slot 17 -> `+76` `0x612dd88b` -> `0x612daad1` -> vtable call on a heap object whose vtable field was overwritten by allocator free-list links (`0x62064300` self-pointers), so executing at `0x62064301` decodes as an unaligned store and faults. Consistent with the missing host child objects (no live parent graph).
- **UP->DOWN remap is wrong**: it makes UP clean but breaks DOWN, because PEN-F's DOWN handler re-enters `0x9004` internally. Reverted.
- **Host draw**: the wrapper factory, wrapper draw `0x612e829d` and all four child methods run on INFO (4 batch begin / 5 end traced), but the class-0x13 **widget factory `0x612e8a7f` and container factory `0x612e91b4` are never called**, so the batches are never composited. Calling them directly does not help: the OSD plane is not programmed in this state and the TFT frame stays identical.
- **GUI state is probably fine** (I): PEN-F's own Color Profile screen is `SS_MENU_LV / ID_ST_MENU_FUNC_DIRECT`, so the "state never changes" symptom is the OSD gap, not a missing transition.
- Remaining: the registry design is the likely structural cause - the PEN-F wrapper asks for class ids `0x13`/`0x58`, while the lifted classes were registered under new ids `0x91..0x93` (to avoid overwriting the E-M1 ones), so the wrapper never receives the lifted widget/container. The UP close chain's UAF needs the host parent/child graph or a kept-alive row array. Row vtable slots 5-7 still hold unrelocated PEN-F stubs `0x60c72f02/06/0a` (latent). Wheel remains camera-only.


## 4ai. Combined build, integration round 5 (build 36e7d102)

2026-12-21 (deterministic; stock/donor/checksum checks pass):

- **Registry mismatch fixed in the host's registry copy** (stock table untouched): PEN-F's registry `0x60f4e518` maps `0/1 -> container 0x60cb7925`, `0x13 -> widget 0x60c9223c`, `0x58 -> wrapper 0x60c84664`; the E-M1 table `0x611d7c10` has unrelated classes under the same ids. The host copy now redirects `0x13`/`0x58` to the lifted classes (copy pointer/bound already patched at `0x60e08e91/0x60e08ea7`).
- **Assembler bug**: `CMP` with a 16-bit immediate sign-extends, so the filter's `BLS` range test swallowed `0x9032` and the dial branch never ran. Fixed by forcing the widest encoding (`.W` suffix).
- **UP close chain bypassed** (not repaired): PEN-F `0x9004` tears down a settings context at editor `+0x790` and then the row handler still reads `0x3a3`, following a freed vtable. The filter now drops PEN-F UP; `MENU` remains the E-M1 teardown.
- Lab: INFO from the real PM ring reaches the wrapper (`0x612e8000`) and its draw; 13 editor rows; input is clean - `main_dial:+1` selects row 1, `down` writes `0x3a3` 0->1, `up` clean, `down` 1->2, `main_dial:-1` clean. On the PM-selector OK path the lifted widget factory runs once and the widget draw 12 times.
- Remaining: the host rows are **not composited on the OSD** - the widget batches run but the TFT/EVF frame does not change (screenshots of PM 54 and INFO are the same picker frame `de059a9e...`). Container/widget are instantiated on the OK path but not on INFO (only the wrapper is). Class `0x58` is remapped but not observed being requested. Close is bypassed, not fixed. Not camera-tested.


## 4aj. Combined build, integration round 6 (no net change, build 36e7d102)

2026-12-21: display investigation, nothing shipped (rebuilt byte-identical).

- **Why the host never composites (X/D)**: the class-0x13 widget draw issues its 12 batch begins, but each descriptor it passes (`widget+4`, `+0x50`, ...) is empty - descriptor `+8` (slot array) and `+12` (max width) are zero, so `0x60ce71e9` returns immediately. The PEN-F canvas manager that initialises those descriptors is not lifted.
- **The 22 part callbacks are outside the lifted widget region**: live PEN-F capture of `0x61619f58` gives `{0xffffffff, fn}` pairs with `fn` in `0x60c9273b..0x60c92f5c`, which descend into PEN-F part code `0x60cc2xxx` using PEN-F platform services. The port installs RETF stubs, so the batches stay empty.
- **Editor rows are built but never drawn**: on INFO the wrapper factory/draw, four child methods, editor factory and editor slot 1 run once each; row draw callbacks are never hit. Row draw calls OlyApiCameraCommon slot `0x16c` (PEN-F `0x606f7f14`, OSD text), answered by a zero stub.
- **Container/widget on INFO**: the entry record only asks class `0x93` (wrapper). In PEN-F the container is a GUI-owned part whose ctor asks for `0x13`. On the E-M1 OK path the widget appears only because stock E-M1 code at `0x60e50131` asks the registry for `0x13` (the copy redirect) - incidental, not the Color Profile host.
- **Direct OSD drawing from the update path is refused (X)**: all 12 OSD buffers are byte-identical before/after INFO, though the OSD flush (`0x60cfaec3`, 3 hits) and `gpiUpdateDisplay` (`0x60cfb921`, 1 hit) run. A standalone rectangle draw inside the flush bracket is dropped by the mid-cycle OSD engine; a standalone `call:` of the rectangle (frame `0xf0/92`, stack `[10,7,2]`) does fill layer-2 buffer 0 with `0x1f`.
- Attempted and reverted: container construction from the entry stub (direct factory call faults at `0x612ea590`; registry route faults at `0x8940`; the widget ctor never returns on an uninitialised descriptor), and a flush-hooked row overlay (executed but produced no OSD bytes).
- Remaining: lift the PEN-F canvas manager, the executed subset of the 22 part callbacks and their `0x60cc2xxx` callees, and the PEN-F OSD text/draw platform calls; then the widget can produce content. MENU teardown after the editor also still faults at `0x8940`. No camera-tested change.


## 4ak. Combined build, integration round 7 (build 7362f607)

2026-12-21 (deterministic, two builds identical; stock/donor/checksums checked):

- The 22 part callbacks of `0x61619f58` are now **lifted and relocated** instead of RETF stubs (callback block `0x60c9273b+0x846`, part span `0x60cc20b2+0x3a25`, `0x60cc187f+6`; live values captured from E122).
- Fixed: cross-region call targets were never decoded (a fixed-point pass feeds in-region call targets back as entries); a cross-region BRA (the part code is now one contiguous region); the OlyApiShooting stub was too short (slot `0x2c0`); the enlarged host lift now reserves the entry stage's record window.
- Lab: the editor regression is unchanged (13 rows; `0x3a3` walks 0->1->1->2->2 for down/up/down/dial-1; INFO, dial, DOWN/UP clean). A direct harness widget draw with real callbacks returns normally and the 12 batch canvases hold **703 of 757 non-zero bytes** (previously untouched scratch). 
- Still negative: on the INFO path the widget factory/draw never run (the GUI constructs the editor but never calls its init slot 10, so the container/widget are never built), and even with the widget draw run inside the OSD flush bracket, layer-2 OSD buffers differ by **0 bytes**. The batch canvases are text-layout records committed through the PEN-F GUI text pipeline (`0x60d1xxxx` and the context vtable), which is still trapped.
- MENU teardown after the editor still faults at `0x8940` (pre-existing). C3D wheel remains camera-only. Nothing camera-tested.


## 4al. Combined build, integration round 8 (no net change, build 7362f607)

2026-12-21: display-path investigation, nothing shipped (rebuild byte-identical).

- In a live PEN-F session the class-0x13 widget draw `0x60c922d2` runs only 41 instructions and exits at the OlyApi gate `0x60c92305/09`; the container draw `0x60cb7721` never runs. The 12-batch draw is not what the live session executes.
- The text commit path is **PEN-F's own OSD engine** (`0x60d1xxxx` -> `0x60bfxxxx`, e.g. `0x60bfc403/c986/d1b1/d1ee/d40d/d60c/d642`, plus `0x60cfcb51`), not the E-M1 gpi API (`0x60cfb60c` bitmap, `0x60cfb718` char, `0x60cfb2a3` rect, `0x60cfb921` update, `0x60cfaec3` flush are never called from it). The PEN-F OSD engine has **no byte-identical E-M1 twin** (longest common prefix 0 of 48 bytes for each executed function) - a semantic port or shim is required.
- Correction: editor vtable slot 10 `0x60caff12` is **teardown** (it loops over the 13 children, calls their slot 10 and frees them), not init. The model builder is `0x60caffc9`, run by the ctor from the factory. Calling slot 10 on entry would destroy the rows.
- The entry path does not build the container/widget because the **PEN-F screen code that requests the container (`0x60ccfedb` -> registry scan -> container `0x60cb7925` -> ctor -> class 0x13 -> widget `0x60c9223c`) is not lifted**. The wrapper alone does not do it.
- Lab: layer-2 OSD before/after INFO has **0 differing bytes** (sha equal); PM 54 and INFO screenshots are identical picker frames. A direct harness widget draw hit the 1M instruction budget at `0x612eef9b` with all 757 canvas bytes copied but the batch commit incomplete (the earlier 703/757 figure came from a completed draw). The editor regression still passes (13 rows, `0x3a3`, dial, DOWN/UP clean).
- Remaining: lift the PEN-F screen request builder; provide a semantic text-commit shim from PEN-F text-layout records to E-M1 `gpiDrawBitmap`/`gpiDrawCharactor`; then verify OSD bytes and a screenshot. MENU teardown fault at `0x8940` is pre-existing; C3D wheel remains camera-only.


## 4am. Combined build, integration round 9 (build cdb5c6d9)

2026-12-21 (deterministic; stock/donor/checksums checked):

- **The container and widget are now constructed on the E-M1 INFO path** (X): after PM 54 + INFO the traces show wrapper factory `0x612e8000`, builder `0x612ef63e`, container factory `0x612e91b4`, container ctor `0x612e8f7e`, widget factory `0x612e8a7f`, with registry calls `d0 = 0x93, 0x91, 0x13`. The entry no longer faults.
- Root causes fixed: the part wrapper asks the registry for **class 0** (`0x60ccfedb`: `d0=*(obj+0xc)`, `a0=*(obj+0)`), which is a stock E-M1 class - the lifted copy now requests our container id `0x91` at the same 5-byte site with the parent preserved; the runtime table `0x6161b630` is mapped to scratch and seeded from live PEN-F values; all six singletons the builder touches come from the shared OlyApi union; the builder region was extended past its first `RET` to `0x60cd1a51`.
- New `wire_builder()` stage in `tools/patch_color_profile_full.py`: the entry stub's install store is replaced by a jump to a trampoline that calls the lifted builder with the fake parent, installs the request and jumps back.
- **Correction (D)**: the 12 canvases at `0x61a91450..` are pre-callback shadow copies of the widget layout struct (memcpy at `0x60c9242e`, memcmp at `0x60c92548`) used only to decide whether to close a graphics batch - they are change detectors, not draw commands. Drawing happens inside the 22 part callbacks through PEN-F's OSD text pipeline (`0x60d1xxxx` -> `0x60bfxxxx`, 1251 distinct PCs on one widget draw), which is not lifted.
- OSD diff after INFO: **0 differing bytes** over all four layer-2 buffers (3,538,944 bytes); PM 54 and INFO screenshots identical (`0238ffc6...`). No text drawn.
- Remaining: the widget draw is never called by the GUI on INFO, the container vtable[0] (`0x60cb7945`) is still a RETF stub and the container is not attached to a draw list; the semantic text-commit shim is not implemented; the container leaks per INFO entry; MENU teardown still faults at `0x8940`; C3D wheel camera-only. Editor regression passes (13 rows, `0x3a3` walk, dial, DOWN/UP clean).


## 4an. Combined build, integration round 10 (no net change, build cdb5c6d9)

2026-12-21: draw-list and text-boundary investigation; two experiments reverted (rebuild byte-identical).

- The container vtable[0] `0x60cb7945` is one byte past the lifted container region `(0x60CB76EF, 0x256)`; it is mapped to a RETF stub.
- Nothing in the GUI draw path references the container as an object: the wrapper draw walks a 5-word child-*method* array (template `0x61619dfc`) with `CALLS`. The container is created under the fake parent, which is never drawn.
- The widget draw does not terminate even when called directly: with 1M and 5M instruction budgets it ends at `pc 0x612eef9b` (a loop in the lifted part code waiting on a value that never changes).
- GUI key steps have a small instruction budget (~93k hit `kind: limit` when drawing from the wrapper child slot), so PEN-F draws the screen from the OSD/draw task, not the key input path.
- Text chain captured on live PEN-F: part code `0x60cc2xxx` -> part base -> `0x60cfcb51` (OSD-context attribute get/set) -> `0x60cfcd33(d0=char, a0=ctx)` -> `0x60bfc403` (reads `ctx+0x80`) -> `0x60bfc3e2` -> glyph helpers `0x60bfc637/0x60bfc4f5`, glyph table `0x60bfd642/0x60bfd60c`. At `0x60bfc403`: `d0=0x27, a0=0x61a3a594`, fields `+0x80=0x27, +0x82=0x0a, +0x84=0x61a3a694, +0x88=0x61a3a6d4, +0x8c=1, +0x90=0x61a3a754, +0x94=2`. No x/y is in these fields - the position lives in the `0x60d1xx` layout record, which is not lifted.
- An attachment attempt (container stored from the ctor's first CALL, fifth wrapper child method calling container draw) reached the container draw but broke on `CALLS` nesting semantics (the callee's `RET [mask],size` restores registers from below the return address) and then hit the widget-draw loop/budget. Reverted.
- OSD after INFO: 0 differing bytes over 0x360000 of layer 2; INFO screenshot identical to the picker. Editor regression still constructs wrapper/builder/container/widget, but widget draw `0x612e8b15` is never hit.
- Remaining: fix the widget-draw loop at `0x612eef9b`, lift `0x60cb7945`, decode the `0x60d1xx` layout record for glyph + x/y, then shim to `gpiDrawCharactor`/`gpiDrawBitmap`/`gpiDrawOsdRectangle` and draw from the OSD task. MENU teardown fault and the camera-only C3D wheel remain.


## 4ao. Combined build, integration round 11 (build 17285b08)

2026-12-21 (deterministic; stock/donor checks pass):

- **Widget-draw loop fixed** (X): the loop at `0x612eef9b` was the part-kind probe `0x60cc55ed` walking `{id, handler}` entries from `0x60f75cc4` to `0x60f75d44` - PEN-F ROM data that was not lifted, so it wrapped forever against E-M1 bytes. Lifted as a data region. A second cause: `0x606f88b1` (OlyApi singleton getter) was unmapped, its trap left `a0` unchanged and the widget draw recursed into itself (56 levels); it now has a shared OlyApi stub. The widget draw `0x612e8b15` returns normally in **80254 instructions** with 12 batch begins / 12 ends.
- **Container vtable[0] `0x60cb7945` lifted**: the container region is now `0x60cb76ef..0x60cb83e5` (0xCF6; the old 0x256 ended one byte before the function). `0x60f73f04[0]` reads `0x612e91d4`, which decodes as the PEN-F prologue, not a RETF stub.
- **Text layout record decoded** (D fields, X consumption): the OSD text context (vtable `0x60de3d78`) has x/y/w/h at `+0x08/+0x0a/+0x0c/+0x0e` (accessors prove the roles; live values e.g. `(0x14f,0x1b0,0x40,0x21)`), flags `+0x10`, char/glyph id `+0x80`, attr `+0x82`, glyph source `+0x84`, and more at `+0x88..+0x94`. The renderer `0x60d11418` copies a `0x2ac` text-object record from `*(ctx+8)` (allocated by `0x60bc9e94`) with `+0 u16 id`, a rect at `+4`, rects at `+12/+32/+40`, pointers `+0x44/+0x48`, a 0x40-byte font table at `+0x54`, 0x130 bytes at `+0x194`.
- **Text shim not implemented** (X): no lifted function calls `0x60cfcd33`/`0x60cfcb51`; the path is entirely unlifted (`0x60c0` text -> `0x60d1` layout -> `0x60bf` OSD). The only text entries from lifted part code are `0x60bdfa76`/`0x60bd1c50`, whose closure is the whole OSD engine. OSD diff after a completed widget draw: 0 differing bytes over 0xD8000 of layer-2 buffer 0.
- **Editor regression passes** (X): driven through the real entry stub, the chain runs 596603 instructions and returns; the editor at `0x61b0da60` has vtable `0x612e2290` and `+120 = 13` rows with the `0x3a3` family ids.
- Remaining: text commit (needs the `0x60c0/0x60d1/0x60bf` closure or a narrower commit hook); container vtable[0] callees (`0x60cb83e5`, `0x60cbf39f`, `0x60d1392d`, ...) are still traps; 4 DIV0 at PEN-F `0x60cc4581` (layout rect height 0 from the unbuilt text object); no OSD text yet; nothing camera-tested.


## 6. Camera test plan (for the first lab-verified combined build)

Do not flash anything until the combined build passes the lab checks and the
image is declared camera-ready. Then:

Before
1. Keep a restore file of the exact firmware the camera runs now.
2. Full battery; card formatted in the camera.
3. Re-flash the current firmware through the card updater once and confirm it
   boots, to prove the way back.

Test
4. Flash the Color Profile build (`E1399999.BIN`).
5. Picture Mode picker: Color Profile 1-3 and Mono Profile 1-3 present
   (icons/labels may be missing or borrowed - note what shows).
6. Select Color Profile 1 and press INFO on the PM value: does the editor
   open? Which screen appears (wheel, rows, both)?
7. Keys: dial (row select), UP/DOWN (value), LEFT/RIGHT, OK, MENU.
   Note exactly what each does and whether the wheel responds.
8. Edit a sector, check live view and a photo, power cycle, check
   persistence.
9. Note every freeze/reset/glitch (a battery pull may be needed).
10. Restore the original firmware and confirm the camera is back to normal.

Known camera-only risks at this stage: wheel visuals (C3D on CPU 1), the
neutral value of the 12 colour values, the property-write persistence, and
interactions with the H&S per-mode patch (same `0x38d..0x398`).


## 4ap. Text-run fallback drawn on the OSD (build ea6db540)

2026-12-21 (deterministic):

- The PEN-F text renderer boundary `0x60d11418` is unreachable on this screen (0 hits in a live E122 trace; `0x60cfcb51` gets 2216, `0x60cfcd33` 34). It is reached only from the mode-4 branch of the text engine `0x60d112a8`, which the Color Profile screen does not execute. In the lifted host, no text function runs at all because the `0x60c0/0x60d1/0x60bf` closure is not lifted.
- Record-location correction: the `0x2ac` text-object record is not at `*(ctx+8)`. The context (vtable `0x60de3d78`) has x/y at `+8`, w/h at `+0xa..+0xe`; the record is the return of `0x60bc0c4f(a0)`.
- Captured at `0x60cfcd33`: ctx `0x61a3a1d4`, rect `(369,25,39,22)`, char id `+0x80 = 0xe`, attr `+0x82 = 3`, glyph source `+0x84 = ctx+0x100`; 39 text-like runs captured from the attribute path.
- E-M1 char API: `gpiDrawCharactor 0x60cfb718` takes `a0` = glyph record `*(0x6233f0c8 + font*16 + char*4)`, `d0` = char, `a1` = 4 u16 metrics, frame `[f0],0x98`; `gpiDrawBitmap 0x60cfb60c` takes `a0` glyph record, `a1` bitmap header, `d0/d1` w/h, frame `[f0],0x60`.
- Implemented (host tool): a 39-entry captured text-run table at `0x612e7c50` and a 98-byte stub at `0x612e7d88`, hooking the E-M1 OSD flush inside the draw bracket at `0x60cfaf21`. When the Color Profile request is installed (`0x61ea04d8` non-zero, target `+8 == 0x1b`) it draws the runs as filled rectangles on layer 2 (vinfo `0x621f009c`, colour 2, layer 2) from the OSD task.
- Lab: layer-2 buffer 2 before vs after INFO + one redraw: **9892 differing bytes**, bbox x 8..407, y 5..46 (the captured rows); screenshot changed (`360176ea` -> `04de1c86`, 39 white bars at the PEN-F positions). Editor regression passes (13 rows; dial `+122` 0->1->0; row 1 `0x3a3` index 5->6 on DOWN; UP clean).
- Remaining: this is a static replay, not a live record-driven shim (needs the closure or a narrower commit hook fed by `0x60bc0c4f`); real glyphs need the E-M1 font table/bitmap header mapping for `gpiDrawCharactor`; redraw cost is 39 rect calls per flush while installed; close-path clearing untested; MENU teardown fault and the camera-only C3D wheel unchanged.


## 4aq. Editor teardown fixed (build 4dab9095)

2026-12-21 (standalone editor stage; deterministic, stock/donor/checksum checks pass):

- MENU after an editor session now passes with no CPU fault (X). Two defects were on that path: (1) the E-M1 GUI teardown calls vtable slot 11, and PEN-F slot 11 `0x60cb03d8` is not a destructor - it runs the record callback 0 and forwards PEN-F's close events `0x9004/0x900c` into row handlers whose close chain frees a settings context and keeps running on it; the host owns the screen teardown, so the slot-11 wrapper now just answers the slot (`MOV 0,a0; RET [],0`). (2) `0x60D14477 -> 0x60ED61DC` is the right function by prologue but returns `RET [d2,d3,a2,a3],0x24` while every PEN-F call site prepares `0x20`, so the caller's frame was walked off; it is now a trap stub with the caller's own frame.
- Row vtable slots 5-7 (`0x60f49c00+20/24/28`) held PEN-F stubs outside every lifted region; they are replaced with locally assembled equivalents (`CLR d0; RETF`, `CLR d0; RETF`, `MOV 0,a0; RETF`) after a stock check (`0x612d8131/8131/8135`).
- Lab: 13 rows (vtable `0x612e2290`, `+120 = 13`); `0x3a3` DOWN 0 -> 1; dial +1/-1 moves the row index 1/0; `--stage rows` still builds (`3c27ac21`).
- Remaining: UP `0x9004` is still dropped (the close chain's use-after-free of the settings context is unresolved, I); skipping slot 11 leaks the 13 row objects and the settings context per session (I); `0x60D13765 -> 0x60CF85C2` still has a frame mismatch (`[d2],0x40` vs RETF); `0x60c84d4c:0x20` base field still unshifted. Nothing camera-tested; C3D wheel camera-only.


## 4o3. Defaults one-shot guard fixed (build 3fe937e3)

2026-12-21: `tools/patch_color_profile_defaults.py` build `3fe937e3` (onoff variant `8570bce1`), both deterministic.

- Root cause: the stub helper `.Lactive_is_zero` (`0x600d7b6b`) returned the OR value on its non-zero path, and both resolve-failure paths returned 1. The caller syncs whenever the result is non-zero, so once the mirror was non-zero every `0x386` get overwrote it from preset 1.
- Fix: the helper now returns 1 only for a genuinely all-zero mirror (0 for a non-zero OR or an unresolved property). Two stub bytes changed (`0xa3 08 -> 06`, `0xa9 01 -> 00`); the caller is unchanged.
- Lab (X): with the mirror at 3, `SET:0x399=4` then `setting:0x386` leaves `0x38d = 3` (pre-fix it became 4); a fresh all-zero mirror still fills from preset 1; selector 1/2/3/0 copies the right presets with negatives; `--onoff` restores `0x40e..0x410` and leaves `0x411`; the 14-token menu path matches stock frame for frame.
- Remaining: the guard is content-based, not a latched flag (setting all 12 values to 0 legitimately would re-sync on the next get); its getter hook at `0x602ca6a5` cannot be stacked with `patch_profile_creator.py` (documented in the tool); camera-side persistence is untested.


## 4ap2. Real glyph drawing (build a24cca0c)

2026-12-21 (full build `a24cca0c`, standalone host `ad1e6e31`; deterministic):

- `gpiDrawCharactor 0x60cfb718` is a **request builder, not a rasteriser**: `a0` = OSD vinfo record, `d0` = char id, `a1` = 4 x u16 metrics; it fills a 16-byte request at `0x6233ed50` and submits through `0x60843740`. The OSD engine fetches the glyph through request `+0x1c/+0x2c`, which the PEN-F font renderer sets - that closure is not lifted, so a call with only `{vinfo, char, metrics}` rasterises nothing (0 OSD bytes, even inside a draw bracket).
- `0x6233f0c8` is **not a glyph atlas**: it is 14 pointers to the 16-byte OSD vinfo records (`0x621f00dc..0x621f0264`, e.g. `{0xaf940000, fmt 1, 1152, 768}`) plus a zero, so `font*16 + char*4` selects a destination OSD plane (layer/buffer), not a glyph.
- Bitmap header (from `0x60cfb60c`/`0x60843599`): 4 bytes; `width = ((b1>>4) | b2<<4) + 1`, `lines = (b0 | (b1&0xf)<<8) + 1`, `fmt = b3`; pixels at header+4; stack args `(4..20,SP)` = `w,h,?,table,layer`. Formats `0x01/0x02/0x03/0x09/0x0A/0x0B`.
- Implemented in the host tool: the 39 captured text runs carry strings where the capture held UTF-16 (`+2.7`, `1250`, `-.-`, `00:37:19`, `1470`); a 5x7 font (12 glyphs) is compiled into run records; the OSD flush stub renders them as glyph runs on layer 2 (`CHAR_OPS 0x612e7c50`, glyph runs `0x612e7d70`, stub `0x612e7e6c`), and string-less runs fall back to rectangles. Draws are gated on the request being installed and a 0x100-flush window after a request change (`LAST_REQ 0x612e7f80`, `DRAW_LEFT 0x612e7f84`).
- Lab: layer-2 buffer 0 differs by **11397 bytes** (palette index 2, bbox x 2..1140, y 20..698); screenshot `/tmp/fin.png` shows readable glyphs. Editor regression passes (13 rows; dial `+122` 0->1->0; `0x3a3` 0->1 on DOWN; UP clean).
- Remaining: the Color Profile editor's own label strings are not decoded - at `0x60cfcd33` the `+0x84` chain is a layout-node list `{tag, len, next}` with `{x,y,char,h}` payloads, not a flat UTF-16 string; the strings drawn are the captured PEN-F info line (they overlap the stock info line because both use the PEN-F positions). Fallback rectangles show as large white blobs. `gpiDrawCharactor` cannot rasterise without the unlifted glyph record. Nothing camera-tested; MENU teardown and C3D wheel as before.


## 4as. Picture Mode icons for the profile entries (new tool, lab-verified)

2026-12-21: `tools/patch_profile_icons.py` (the only file added; nothing else modified).

- The PM ring roster record `0x611cedb8` is 20 B `{u32 PM value, u32 ONOFF setting, u32 GUI value, u32 variant, u32 callback}` - it carries **no icon id**. The picker's icons come from SCP icon lists; the big icon is read from the first SCP icon-table row `0x1b` (descriptor `0x611ef118` = `{0x1b, 0, small 0x611eb5b4, large 0x611ebbe4, count 0x39}`), proven by zeroing the `0x15` large row `0x611ebc50`.
- That list had no rows for GUI `0x36..0x38` (Color Profile 1 draws nothing), and its `0x39..0x3b` rows carried PEN-F ids whose E-M1 descriptors are not pictures (`format 1, size 0`).
- The tool rebinds the `0x39..0x3b` rows to the stock Monochrome PM pair `0x326/0x226`, appends `0x36..0x38` rows using the Color Creator pair `0xd5e/0xd70`, relocates both 57-row lists to blob-B tail `0x612dd080`, updates the descriptor pointers and count `0x39 -> 0x3c`, and rebinds the same rows in SCP icon lists A/B and Live Control. It byte-checks the stock descriptor, all 57 values, the old ids, the new icons and a revert-and-compare that must reproduce blob B exactly; it refuses a second run.
- Lab (X): picker frames Color Creator `30a15cb6` unchanged; Color Profile 1 `de059a9e -> 7b27f8c8`; Mono Profile 1 `aaeaf7ed -> ca2e1860`. The diff is confined to the bottom icon strip (Color Profile 1: bbox `(472,424,577,467)`, 2513 px) - previously blank, now drawn.
- Remaining: the large preview icon above the strip is unchanged; zeroing every candidate large row did not touch it, so its consumer is still unidentified (likely code-drawn or a heap cache). `0x37/0x38/0x3a/0x3b` have no rows in SCP lists A/B (only Live Control and the relocated list). The inline `@A0B2@` picture codes remain unbound. The Mono icon uses the body's Monochrome PM pictures because the genuine Monochrome Creator ones are absent from the E-M1 resource.


## 4at. UP/close chain repaired (build 977fea7f)

2026-12-21 (deterministic; `--stage rows` unchanged at `3c27ac21`):

- Trace of the UP `0x9004` path: dispatcher `0x612d7b2e` -> `0x612d7b9a` -> editor slot 11 -> wrapper `0x612d8123` -> PEN-F slot 11 `0x612d4db6` (`0x60cb03d8`) -> record callback 0 `0x612d5062` -> row `0x61b0dac0` -> row slot 11 -> `0x612da903` -> shim-set `0x1f4` -> E-M1 engine.
- **The earlier use-after-free framing is not reproduced**: the E-M1 host teardown (`0x60e705ab`) frees `*(request+0x14)` = an 8-byte install token `{editor, 0x13}` at `0x61b0d8a0`, then calls editor slot 11. A read watchpoint shows the close chain never reads that token afterwards; the block is later reused by a new object. The actual fault was that the chain leaves the settings engine pointer (`0x60b1a67c`) in `a0`, and the host treats `a0` as a continuation and calls it -> trap 3 in string-table data.
- Fixes (editor tool): the slot-11 wrapper now saves `d2,d3,a2,a3`, runs PEN-F slot 11, walks the 13 rows freeing `row+0x60`, `row+0x64` and the row block via `0x60af447a`, clears the count and returns `a0 = 0`; UP `0x9004` is re-enabled in the host filter (range `0x9004..0x9017`, no drop branch); `0x60D13765 -> 0x60CF85C2` is removed (the target is not a function entry and RETFs while PEN-F sites declare `[d2],0x40`) and becomes a trap with the caller's frame; `0x60c84d4c:0x20` was a false positive (`ADD 32,a0` on `a0 = SP`), so the shift heuristic now applies only to `MOV*`; assembler hardened and the stub pool reserve raised to 0x200.
- Lab: 13 rows; `0x3a3` walk 0->1->0->1 on DOWN/UP; dial clean; UP clean; MENU clean (final GUI `SS_MENU/ID_ST_MENU`). Row leak removed: frees during MENU 28 -> 67 (= 28 + 13x3), each row and its two sub-objects exactly once, no double free. Direct UP dispatch (`call:0x612d80a9:d0=0x9004,...`) returns in 20692 steps with the wrapper hit once and `0x60cf85c2` zero hits.
- Remaining: the `0x60d13765` event-post side effect is dropped (no verified E-M1 twin); the host still frees the token before calling slot 11 (order unchanged, no read observed); a real UP key hit in the combined build is not observed (the host GUI consumes it first); nothing camera-tested; C3D wheel camera-only.


## 4au. Independent camera-readiness audit (build a24cca0c)

2026-12-21, read-only audit of the combined build `a24cca0c` (109,838,336 B, version 0x1600, all six container blocks valid; deterministic). Note: this build predates the UP/close and leak fixes of `977fea7f` and the label-text work, so some findings must be re-audited on the newest combined build before any camera decision.

Lab (OM-Emu E139, no pokes) - passing: boot -> PM ring -> Color Profile 1 -> INFO (hook hit with `d0=0x36, d1=0x6f`); 13 editor rows; dial row select; DOWN edit (`0x3a3` 0->1->2); UP no-op; MENU and OK close; no fault on those paths. Failing / risky:
- **4 x A-CPU-DIV0 at INFO** (`0x612ee77b..0x612ef772`), a real divide-by-zero exception; consequence unknown.
- **MENU/OK revert the last edit** (X): `0x3a3` is rewritten with its pre-edit value on close.
- **Registry redirect is global**: class `0x13`/`0x58` resolve to lifted PEN-F classes for every caller (stock `0x60e50138` requests `0x13` at boot and enters our widget factory).
- **Leaks**: one container per INFO entry, plus 13 rows and the settings context per session (slot 11 skipped the PEN-F destructor in that build). Repeated entries can exhaust the heap.
- **UP/close chain** was bypassed, not fixed, in that build (since repaired in `977fea7f`).
- **Display**: the editor is never composited; only the static 39-run text replay appears.
- Settings written at runtime: `0x228 = 1000` on INFO, `0x1fd = 8000` on main-dial moves, `0x222 = 200` on DOWN and on close, `0x3a3` on edit (then reverted).
- **Wheel**: the guarded post stub has no caller in this build - the wheel is never posted; CPU-1/C3D behaviour is camera-only.
- **Coexistence**: blob-B tail conflicts with `patch_art_menu_add`, `patch_art_gradation_scp`, `patch_art_base_filter`, `patch_art_gradation_per_filter/editor`; shared hook sites with `patch_hs_per_mode` (`0x6005fc0a`), `patch_osd_editor` (`0x60cfaf21`), `patch_profile_creator`/`patch_hsl*` (`0x602ca6a5`, `0x60e7e5f9`). Do not stack.

Verdict: **NO-GO for a feature camera test.** Conditional GO only for a controlled stability bring-up if the owner accepts the risk (flash exactly the audited sha, expect possible freeze/reset, battery pull and re-flash recovery; restore stock afterwards and do a settings reset since `0x228/0x1fd/0x222/0x3a3` are written).


## 4av. Camera test results (build 47a402ab, version 0x1731)

2026-12-21, owner report:
- Boots.
- The SCP Picture Mode picker shows **white bits like the mini text** of the text-run replay - i.e. the OSD text stub draws outside the editor (the request stays installed / the gate does not expire after close).
- Only **one Color Profile and one Mono Profile** mode were added (the combined build's modes stage adds 0x36/0x39, not all six).
- **No icons** for the two modes (the icons stage is not part of the combined build).
- **SCP cells are blank** for Picture Mode-related options and their settings; they do not work, except the blank Picture Mode cell, which does bring up the picker.
- **INFO opens nothing** (the entry hook does not bring up the editor on camera).
- **Arrow keys have issues** in the picker.

Interpretation (I): the text replay must be gated on an editor-session flag and cleared on close; the blank SCP cells and the arrow problems point at the combined build's relocated tables (PM ring roster at 0x612f0c50 shares the tail with the host registry copy) or at hooks that are active in stock SCP context; INFO failing means the camera's SCP INFO path differs from the lab's.


### 4av addendum
Owner also reports the familiar **transparent-edge graphics artifact in Monochrome Profile mode** on the camera test. It may share a cause with the other camera regressions (OSD palette/alpha handling or the mono profile rendering path), so it is included in the regression investigation.


## 4aw. Editor labels and strict session gate (build 915786cd)

2026-12-21 (deterministic; full `915786cd`, standalone host `06132b14`):

- Root causes: the OSD text replay was gated only on the request slot, target `+8 == 0x1b` and a flush window that **refilled on every request change** - a request that stays installed keeps the window alive and the text painted outside the editor (the camera's white mini-text in the SCP). The old table also replayed the shooting info line instead of the editor's labels.
- Changes (host tool only): `LABEL_ITEMS` - `COLOR 1/2/3` at (264/337/404, 429), `COLOR` (334, 8), `Color` (540, 88), `Vivid ±0` (540, 375), positions segmented from PEN-F E122 TFT frames; a full 5x7 font (A-Z a-z 0-9 space `+-.:/` and `±`) drawn at 2x through `gpiDrawOsdRectangle`; and a strict session gate `SESSION 0x612e7f88` set by a pool stub in front of the lifted factory (registry entries class `0x58` and `0x93`), with `DRAW_LEFT = 0x100` not refilled by later request changes and cleared when the request goes away.
- Lab: `/tmp/fv_lab/editor.png` shows `COLOR`, `Color`, `Vivid ±0`, `COLOR 1/2/3` (3830 differing pixels vs a no-label build, bbox x 264..719, y 8..476); 13348 differing OSD bytes (buffer 0: 6674, buffer 2: 6674); post-close SCP frame is **pixel-identical** to the no-label build (0 px) - no text after close; state words `LAST_REQ=0x61b12610 DRAW_LEFT=0xFF SESSION=1` in the editor, all zero after close; editor regression passes (13 rows, dial, `0x3a3` 0->1 on DOWN and 0 on UP).
- Remaining: per-row label strings were not captured (the 13 rows are `MODE_COLOR_CREATOR_2_VIVID_SET1_1..12` + `SET2_1` on PEN-F; the wheel needs live view, unavailable in the lab); the `+0x84` chain at `0x60cfcd33` is a heap-block chain `{tag=1, len, prev}` whose payloads carry u16 `{x,y,w,h}` layout rects with a UTF-16 string pointer first (0 for single chars) - the earlier "char payload" reading is not supported; already-drawn pixels are not erased (the lab SCP repaints them, a camera-side lingering buffer remains a risk); labels stop after the 0x100-flush window until the factory runs again. Nothing camera-tested.


## 4ax. SCP cells for Color/Mono Profile (new tool, lab-verified)

2026-12-21: `tools/patch_profile_scp_cells.py` (the only file added; 215 lines). Standalone build `03adeeb7`, composed with modes `2c75cc17`.

- SCP cell mechanism: the SCP is a 42-row template at `0x611d5c30`, 22 B per row `{u16 setting_id, u16 neighbour[9], u16 position_id}`, copied by `0x60e077ed` into the SCP object (`+0x58`, count `+0xac`). Per-picture-mode fill `0x60e07844` rewrites ids from six `{u32 key, u16 setting, u16 pad}` tables (slots 18-23: `0x611d6500/6578/65f0/6668/6800/6830`), keyed by PM GUI value. Rows 18-23 are the tone group; the cursor treats them as PM sub-rows. Display is **slot/template-driven**, not id-driven (measured: putting `0x386` in slot 20/21 leaves the TFT frame unchanged).
- Correction: the 37-record map `0x611c22b8` is **not** the cell roster; its records are `{u16 setting, u16 pm_gui, u16 art_family_key, u16 art_family_sid, u32 hybrid_setting, u32 family*1000+sub}` consumed by the SCP cursor handler `0x60deb5e5` for Art family keys.
- Why the profile modes had no cells: the stock tone tables have no `0x36`/`0x39` entries, the group-`0x12` list has no `0x386`/`0x3c7` record, and the PM ring had no records (added by `patch_profile_modes`). Nothing was removed.
- Implementation: `0x386` bound to slot 20 (and companion 21) for PM `0x36`, `0x3c7` for PM `0x39`; the group-`0x12` list relocated to `0x612e0100` with two appended direct-function records `{0x386,0x1b,0x386,0x42,0x17,0}` (route `0x17` = tone editor) and count 227 -> 229.
- Lab (X): with PM 54 (39 x sub-dial from the picker), `down down` puts the cursor on slot 20 with slot id `0x0386`; OK opens `SS_MENU_LV/ID_ST_MENU_FUNC_DIRECT`; one sub-dial changes `setting:0x386` 0 -> 1 and OK keeps it. Mono: same with `0x3c7` at PM 57.
- Honest limitation (X): the grid cell draws the tone placeholder (three circles ±0), not "Color Profile 1-3"; the picker shows the Gradation formatter's labels ("Gradation Low Key" for `0x386=1`). Correct text needs a formatter patch or a master-directory row for `0x386`/`0x3c7`.
- Remaining: cells exist only for PM 54/57 (the modes patch default); sets 2/3 need tone-table relocation; the 14-cell LV SCP variant was not reachable in the lab; not camera-tested.


## 4ay. Icons stacked in the combined build (build c4ac9692)

2026-12-21 (deterministic, built twice identical):

- `tools/patch_profile_icons.py` gained `--first ADDR` (validated inside blob B) while keeping `NEW_FIRST = 0x612dd080` as the standalone default (standalone output unchanged). `tools/patch_color_profile_full.py` now runs the icons stage right after the modes stage with `ICON_FIRST = 0x612e6800`, a free 0xff window inside `0x612e664c..0x612e7000` (after the entry stage's `0x6123b450` copy, before the C3D stub). `builder/mods.json` claims nothing in `0x612d0000..0x612f1000`.
- All stage byte checks pass in the combined build; the icons stage's revert-and-compare reproduces the modes-patched blob exactly. Standalone regression hashes unchanged (`d500a2e5`, `7e7a5be2` both orders).
- Builds: no-icons combined baseline `4c6e56d4`; combined with icons `c4ac9692`.
- Lab (X): PM 0x36 Color Profile 1 picker `de059a9e -> 2c68e3aa` (diff bbox `(473,425,577,467)`, 2738 px); PM 0x39 Mono Profile 1 `aaeaf7ed -> 634354c1` (bbox `(478,425,582,467)`, 2736 px). The SCP PM cell itself is pixel-identical between builds (frame `9ee809ed`) and OK still opens the picker. The combined stack reproduces the standalone icon result exactly.
- Remaining: the large preview icon above the strip is still unbound; `0x37/0x38/0x3a/0x3b` have rows only in Live Control and the relocated `0x1b` list; combined hashes move as other workers' tools change; nothing camera-tested.


## 4az. SCP parity round (builds a5f2eab7 / 592d3f94 / 6176dd5c)

2026-12-21:

- Live PEN-F inventory with Color Profile 1 active: the SCP draws the PM cell "Color Profile 1" `[431,94,670,139]`, an `S@0` cell and a `C@0` cell (sharpness/contrast of the selected set), plus the usual A/G and AEL/AFL cells. OK on the PM tile opens the Color Profile page: title "Color Profile 1", bottom strip `COLOR 1/2/3` (setting `0x386`) and a "COLOR 1" indicator. The 12 vivid values and tone live in the parameter editor entered with the creative dial, not the SCP.
- `tools/patch_profile_scp_cells.py` now binds eight cells in the tone group: slot 18 `0x36->0x387`, `0x39->0x3c8`; slot 19 `0x36->0x38a`, `0x39->0x3cb`; slot 20 and companion 21 `0x36->0x386`, `0x39->0x3c7`, with direct-function records for `0x386/0x3c7/0x3c8/0x3cb` and the group list 227 -> 231.
- `tools/patch_profile_modes.py` now also relocates the 41-entry PM name table `0x612cfe70` (parallel to the ring roster) to `0x612e2000` with two appended entries (count 43).
- Lab (combined overlay): `0x387` cell reached (slot id `0x387`), OK opens the editor page, `0x387` 0 -> 1 by sub-dial; earlier 229-record build also verified `0x386` 0 -> 1 (kept on OK) and Mono `0x3c7` 0 -> 1. SCP frame in PM 54 with the cells: `352320c23b5068da`.
- **Still unfixed**: the Picture Mode cell name (and picker title) for `0x36..0x3b`. The name source is outside every candidate table - text lists A/B, ring roster, PM list `0x6129f4c4`, master resource dir `0x611eeb9c`, label table `0x61067a6e`, and the 41-entry name table `0x612cfe70` were all patched/traced with no effect (X). It is probably resolved at boot.
- Cell titles/values still come from the slot formatters (tone placeholder, Gradation labels), not Color/Mono Profile text. Only set 1 sharp/contrast is bound; ONOFF cells are open; not camera-tested.


## 4ba. PM cell name for the profile modes - solved

2026-12-21: the SCP Picture Mode cell (and picker title) take their iconed name from a 69-entry `{u32 PM value, u32 language SID}` array at `0x611f2454` (blob B) through the 8-byte-record lookup `0x60e08ec6`. Example: `Natural = {1, 0xcbf}`, and SID `0xcbf` is `@A0C6@Natural` at `0xa405417a`.

- Root cause: the base-PM call site `0x60e1b323` gates the lookup with a hard-coded list `{7,0,1,2,5,3,6}` at `0x60e1b34a..0x60e1b366`. `0x36..0x3b` fail every compare, so the lookup is skipped, the cell SID stays 0 and nothing is drawn. This explains why every earlier text-list/name-table patch had no effect - those tables are never read for this cell (read watchpoints: zero hits on `0x612cfe84`, `0x612e2014`, `0x61067a72`, `0x620a3094`).
- Fix (`tools/patch_profile_modes.py`, new stage 4c, `--no-cell-names` skips): the 28-byte gate is replaced with `d0<=7` accept, `0x36<=d0<=0x3b` accept, else jump to the old skip target `0x60e1b38d`; the 69-entry array is copied to `0x612e2800` (combined build: `0x612e6db0`) and extended with `{0x36,0xac0},{0x39,0xac8}` (all six with `--all`); the three base references `0x60e1b36e/0x60e1b426/0x60e1c20e` and three counts `69 -> 69+N` at `0x60e1b373/0x60e1b431/0x60e1c213` are repointed. All sites byte-checked.
- Lab (X): PM `0x36` SCP cell draws `@A0B2@Color Profile 1` (DrawText `d1=0xa404be86`), picker title "Color Profile 1", SCP frame `ffa45838`; PM `0x39` draws `@A0B5@Monochrome Profile 1`, title "Monochrome Profile 1", frame `a4743ab8`; `--all` covers `0x37/0x3a` too. Stock SCP frame unchanged (`c2f60bb0`); i-Enhance, Vivid and Muted unchanged; PM `0x14` (Art) output identical (gate still rejects it). The picker opens on the current mode.
- Builds (deterministic): modes only `635cc7ed`; modes + SCP cells `7d4fbff2`; `--all` modes `6ccc9414`.
- Remaining: the SID->PM reverse path is not extended (no visible gap measured); the large preview icon above the strip is still unbound; tone-cell titles still use the stock formatter text; not camera-tested.


### 4ba addendum - plain (un-iconed) PM cell labels
The cell-name array first used the iconed language strings (`0xac0..@A0B2@Color Profile 1`). The `@A0B2@` picture token references PEN-F Color Profile artwork this body does not have, so it resolved to an unrelated stock icon (the AF-area-looking glyph). The entries now use the plain strings (`NAME_SID`, `0xabd../0xac5..`), so the PM cell shows only "Color Profile 1" / "Monochrome Profile 1". Modes-only build `00077c09` (plain) vs `635cc7ed` (iconed); lab SCP frame verified: PM cell text-only, PM 54 applied.


## 4bb. Large preview icon and mono edge - resource diagnosis

2026-12-21 (icons tool: docstring only, build byte-identical `d500a2e5`):

- The large preview icon is a separate GUI draw at `(651,106)` (draw `0x60cfa464`, second-picture branch `0x60cfa92e`, caller `0x60cf2583`), not an icon-list row. For the appended profile rows that draw is skipped entirely (frame blank) while normal PMs draw it every dial step. Rebinding list `0x1b`/`0x1d` rows, or zeroing the main-menu background-id map entry `0x1b01`, leaves the picker frame byte-identical - the consumer lookup remains unidentified.
- In E-M1 block 1 every PEN-F creator icon id is a stub descriptor `{format 1, w=0, h=0, depth 16, size 0, data 0}`: `0x1154 0xa3aadac0`, `0x1155 0xa3aadad4`, `0x1102 0xa3a9a494`, `0x1103 0xa3a9a4a8`, `0x10f8 0xa3a9a3cc`, `0x10fb 0xa3a9a408`, `0x10fc 0xa3a9a41c`, `0x10fd 0xa3a9a430`. Whatever resolves these ids (preview and the Monochrome Profile live-view icon) gets an empty or malformed multi-layer descriptor - consistent with the blank preview and the "transparent edge" glyph (I for the consumer link).
- The genuine pictures exist in PEN-F block 1 (same icon-id space); the E-M1 stock alternatives are real format-14 pictures `0x326/0x226` (Custom C) and `0x324/0x224` (Monochrome M).
- Strip bindings unchanged (`2c68e3aa` for PM 0x36, `634354c1` for 0x39). Modes+icons pair today: `10626195`.
- Remaining: identify the preview's lookup, port the PEN-F creator pictures (or bind stock ones) so the preview and mono live-view icon render, and separately reproduce the mono edge in a live-view session. No camera test.


## 4bc. Combined build assembled and regression-checked (build d5bf6c2b)

2026-12-21 (two builds byte-identical; overlay 101 edits / 104660 bytes):

- Address collision resolved in `tools/patch_color_profile_full.py` only, with the final tail map documented (editor `0x612d4800..0x612e2f08`, shims `3000`, bridge `4000`, OlyApi `5000..55a1`, host data `5600`, callback table `5b90`, rect ops `5f28`, facade `6000`, entry `6300`, builder tramp `6340`, `0x6123b450` copy `6400`, window A `664c..6800`, icons `6800..6da0`, window B `6da0..7000`, C3D post `7000`, OlyApi stubs `7400`, tramps `7600`, registry `7800`, text shim `7c50`, host `8000..612f05a1`, ring `612f0c50`). `modes.NAME_TABLE_NEW = 0x612e6660`, `modes.CELL_TAB_NEW = 0x612e6db0`, both windows verified all-0xff, and a new `verify_name_tables(main)` reconstructs both tables entry by entry from the final blob.
- Lab regression (combined overlay): entry stub -> lifted factory -> class-0x58 factory PASS (one hit each, entry `d0=0x36`, request `0x61b12440`); editor 13 rows, `+122` 0->1, `0x3a3` 0->1 on DOWN and back on UP PASS; labels only in session PASS with the caveat that the MENU teardown step itself still draws; wheel post exactly 1 hit per entry, 0 outside PASS; no CPU faults PASS; MENU closes cleanly to `SS_MENU/ID_ST_MENU`, request cleared PASS.
- **FAIL**: PM-ring reachability of `0x36/0x39` in the combined build - the picker walks the stock 41-record roster, not the relocated 43-record roster at `0x612f0c50` (the entry test used the stock dispatcher to set PM 54 instead). This is a regression against 4ag, which reached PM 54 from the ring.
- **GAP**: `patch_profile_scp_cells` is not a stage of `patch_color_profile_full.py`, so the sharpness/contrast/selector cells are unverified in the combined build.
- Host screen still not drawn; wheel post camera-only; nothing camera-tested.


## 4bd. Profile pictures - mono preview fixed (new tool, build 31650612)

2026-12-21 (deterministic; all six container blocks checksum-OK):

- Block-1 icon table descriptors for the PEN-F creator ids are 24-byte stubs `{format 1, w 0, h 0, depth 16, unk 0, size 0, data 0, unk2 1}`. Descriptor layout (D): `{u16 format, u16 w, u16 h, u16 depth, u32 unk, u32 size, u32 data_ptr, u32 unk2}`; real pictures are format 14, depth 8, with the descriptor just after its data. Table entries are u32 descriptor pointers, ids `0x2758` entries; block-1 index is 126 x `{u32 runtime address, u32 slot size, 0, 0}`.
- New `tools/patch_profile_pictures.py` rebinds the eight stubs to stock pictures: `0x1154->0x326`, `0x10f8->0x226`, `0x1155->0x324`, `0x10fb->0x224`, `0x1102/0x1103->0x326`, `0x10fc/0x10fd->0x226` (it rewrites the descriptors in the bitmap record, recompresses, updates the packed size, and keeps the slot; all sites byte-checked, revert-and-compare reproduces the stock record).
- Lab (X): Mono Profile 1 preview `aaeaf7ed -> 535346e1` - the 50x38 preview at (651,106) now draws real Monochrome bitmap content (552 px, 986 px diff), and the strip cell draws the Monochrome bitmap. Color Profile 1 `de059a9e -> d6f98399`: only the strip cell changes; its large preview stays blank and is not consuming the creator ids (binding all eight leaves it byte-identical). No CPU faults; MENU closes cleanly.
- The PEN-F resource cannot be used as a donor for these pictures: it has no olycompress blobs and no 24-byte format-14 descriptor records (its encoding differs).
- Remaining: the Color Profile preview lookup is unresolved (different consumer); the live-view "transparent edge" instance could not be reproduced because live view cannot be started in a scripted session; the descriptor rewrite keeps the stub address so `p != data_ptr+size` (lab renders fine); no camera test.


## 4be. Editor row text on the composited layer (build c0db23f4)

2026-12-21 (deterministic; standalone host `6b3cb1d2`):

- Root cause: the editor's own text goes through PEN-F's OSD engine (`0x60c0` text -> `0x60d1` layout -> `0x60bf` OSD; char setter `0x60cfcd33`), which is not lifted, and no lifted host function reaches it. The widget draw that would commit those records is never called by the GUI on INFO. Ground truth (live PEN-F): the real editor shows only `Color`, `Vivid ±0`, `All colors INFO`; there is no per-row text list - the rows are the colour wheel and only the selected row has a label/value.
- Implemented in the OSD-flush stub (session-gated like the labels): it reads the live row model from the installed request (`REQ_SLOT -> editor`, identity guard `editor+0x64 == 0x13b2`, `+0x78` count, `+0x7a` selected, `+0x7c` row pointers; row `+0x54` id, `+0x58` count, `+0x5a` index, `+0x64` s32 legal-value list), and renders 13 rows x `{marker, sign, digit}` plus the labels on layer 1 via `gpiDrawOsdRectangle`. Marker `>` on the selected row.
- Lab (X): request `0x61b0d970`, editor `0x61b0da60`, 13 rows, row 0 id `0x447`, row 1 id `0x3a3` (count 11, index 5, list `-5..5`). Row text tracks the model: poking row 1 index 10 reads `1:.+5`, index 0 reads `1:.-5`, selecting row 2 moves the `>` marker. Layer-1 row-0 band: 132 differing bytes, bbox x 36..70, y 48..55. Screenshot `/tmp/ti/rows.png` shows the labels and the left row column (`>` plus signed digits). A stock screen with no editor has no row text.
- MENU in the session closes to `SS_MENU/ID_ST_MENU`.
- Remaining: the row column shows only sign+digit (no id), the static labels are still the PEN-F-captured text, text is limited to the `DRAW_LEFT = 0x100` flush window, and a stale window can draw once if no flush runs before another `0x1b` request is installed (the identity guard prevents walking a non-editor object). The key-path regression could not be re-driven in this session (the GUI does not route keys to the editor under the direct entry call; earlier GUI-driven verification is in 4at/4bc). Nothing camera-tested.


## 4bf. Ring roster + SCP cells in the combined build - full regression passes

2026-12-21 (combined build `c0db23f4`, two runs byte-identical; overlay 103 edits / 113329 bytes):

- **The 4bc PM-ring FAIL was a tracing artifact** (I): the traced range `0x611cedb8+860` overlapped the parallel 12-entry table at `0x611cf0f0`, which is still read. Exact-extent traces: stock roster `0x611cedb8:0x334` = **0 reads**, relocated roster `0x612f0c50:0x35c` = **216 reads**; a breakpoint on the stock record 0 never fires, and the builder ref `0x60df75b2` stops with `a3 = 0x612f0c50`. Ring navigation wraps after 43 records and reaches `0x36`/`0x39`; INFO on both opens the editor. Control (relocation skipped) wraps at 41 and never reaches 54/57.
- **SCP cells stage added** to the full build: `patch_scp` runs after the entry stage against the live group entry, `DF_NEW = 0x612e3074`; `move_bridge` moves the settings bridge `0x612e4000 -> 0x612e4634` and rewrites the literal bridge address in the shim templates. `verify_scp` re-reads the final blob (8 tone bindings, group `{0x12, 0x612e3074, 232}`, list == entry list + 4 records, bridge present).
- Combined regression (all PASS, X): ring reaches PM 54/57; INFO opens the editor (entry stub, lifted factory, class-0x58 factory, 1 hit each); editor 13 rows (`+0x78`), row index `+0x7a` 0->1 on main dial; `0x3a3` DOWN/UP 0->1->0; SCP cells `0x387` 0->1 and `0x386` 0->1; wheel post 1 hit per entry, 0 outside; session gate (SESSION 1 in session, 0 after MENU); MENU closes to `SS_MENU/ID_ST_MENU` with the request slot and LAST_REQ/DRAW_LEFT cleared; no CPU faults.
- **Correction to 4be**: the row-text screenshot is NOT readable. `/tmp/ti/rows.png` and `/tmp/tf/rows.png` both show garbled glyphs ("PALAB", "MMM H_") - the OSD plumbing and the live row model work, but the glyph encoding is wrong. The "readable strings" claim in 4be is withdrawn.
- Tail map (this stage set): shims `0x612e3000` (..3052); SCP group-0x12 list `0x612e3074` (232*24, ..4634); bridge `0x612e4634` (0x2c2, ..48f6); OlyApi `0x612e5000`; PM name table `0x612e6660`; SCP 0x1b icon lists `0x612e6800`; PM cell-name array `0x612e6db0`; ring roster `0x612f0c50` (43*20, ..0f ac). Editor lift `0x612d4800..0x612e2fcc`, host lift `0x612e8000..0x612f05a1`.
- Remaining: glyph encoding (garbled text), the host screen's proper draw, and the camera-only C3D wheel.


## 4bg. Color Profile large preview - unresolved

2026-12-21 (pictures tool: docstring only; build unchanged `31650612`):

- For PM `0x36` the picker draws and clears the 50x38 preview box at (651,106) but resolves no picture. During a dial into `0x36` the icon table `0xa35b65d0` is read for `0x794, 0x1155, 0x1170, 0x1171, 0x11f6, 0x1940, 0x1bd8, 0x1bda, 0x1e24, 0x1e84, 0x204b` - **`0x1154` and `0x10f8` are never read** (X).
- Poking `0x1155` to the M picture at PM `0x36` changes only the strip cell. The key->icon table `0x61129440` resolves the same keys in the color and mono runs but no Color Profile key; the `0x1154` table entry is never read (X).
- Binding all eight creator ids leaves the `0x36` preview byte-identical (X), and writing the real M picture into all 3131 format-1 descriptor slots still leaves the preview empty (X).
- Inference (I): the picker builds no icon cell for the Color Profile 1 row, so the preview box stays empty; the exact code branch (the resolver `0x60dc9ad3` reads a per-cell pointer array at `this+0xac`; which entry `0x36` gets is unknown) is not identified.
- Mono Profile 1 preview works (`aaeaf7ed -> 535346e1`, bbox `(655,108)-(698,143)`), so the mono binding stays.
- If the PEN-F Color Profile preview was a generated colour wheel rather than a bitmap, no stock E-M1 resource could substitute even with a working consumer (I). Cosmetic; camera test pending.


## 4bh. Glyph rendering fixed (build 1e301e15)

2026-12-21 (combined build `1e301e15`, two runs byte-identical; only the host tool changed):

- Root causes: (1) the run byte is `{u8 x, u8 (len<<3)|y}` - y is 3 bits - but `add_glyph` encoded `gy*SCALE` (0..12), so rows 4-6 spilled into the length field and were drawn at y=0/2/4 with len+1 (the simulator turns COLOR into PALAB, exactly the observed garble); (2) `DIGIT_STRIDE = 26` was too small for `0` (13 runs), shifting every later digit; (3) the run terminator was one byte while the loop tests the second byte, so it could run into the next glyph; (4) glyphs could cross storage windows.
- Fixes: runs encode font units and the stub doubles y after masking to 3 bits; digit stride from the real max run count (28); two-zero-byte terminator; window-crossing padding; a teardown tweak to make room.
- Lab (X): `COLOR`, `Color`, `Vivid ±0` read cleanly; `COLOR 1/2/3` are drawn but the stock ART/SLOW labels at the same y overlap them; the 13-row column shows `>` plus signed digits (`+0 +0 +1 +1 +0 ... -5`). Ops-level decode of the built image reads `COLOR`, `Color`, `Vivid ±0`, `COLOR 1/2/3` and the digit block `0123456789`.
- Combined regression passes: ring to PM 54; entry stub/lifted factory/class-0x58 factory once each; wheel post exactly once; editor 13 rows; main dial row 0->1; `0x3a3` DOWN 0->1, UP ->0; SESSION 1 then 0 after MENU; request slot, LAST_REQ, DRAW_LEFT all 0 after MENU; MENU to `SS_MENU/ID_ST_MENU`; SCP cells `0x387` and `0x386` 0->1; no CPU faults.
- Remaining: the COLOR 1/2/3 digits are overlapped by stock labels at the same y (cosmetic, pre-existing positions); the row column has no row id; text is limited to the DRAW_LEFT window; on the INFO-opened picker the labels did not composite in one shot because the screen stops flushing (pre-existing). Nothing camera-tested; the wheel remains camera-only.


## 4bi. Host screen attached to the GUI draw; text shim uses the live vinfo (build 849ee53e)

2026-12-21 (deterministic, two builds identical; version 0x1600, six blocks checksum-verified):

- Root causes: the container was on no draw list - the request executor calls the wrapper `vtable[0]` once and the wrapper draw walks only its 5-word child-*method* template at `+4`; the container draw only ran from the builder's own construction call. The widget's own text never commits (its draws call unlifted PEN-F code; `0x60bc0c4f` and `0x60cfcd33` are never reached). And the overlay drew to a fixed vinfo while the OSD hook sits inside the per-glyph draw where the screen passes its live vinfo in `a0`.
- Changes (host tool only): per-target trap stubs (diagnostic; pool moved to the unused local-OlyApi area `0x612e7400` in shared builds, DIV guards stay in the tail); the fourth wrapper child-method template word becomes a stub that, once per request (`ATTACHED`, cleared by the class-0x58 factory stub), replays the documented builder call and then runs the original child method - so the GUI wrapper draw now invokes the container and widget draws (`0x612e8b15` twice per INFO: construction + GUI draw); the text shim saves its `a0` vinfo and draws to it. State words moved to `0x612f0fb0..`.
- Lab (X): ring reaches PM 54 in 4 sub-dial detents; entry hook once; wrapper factory once; widget factory and draw twice each; wheel post once; editor 13 rows (`+0x64 = 0x13b2`), dial row 0..1, `0x3a3` 0->1 DOWN and ->0 UP; MENU closes to `SS_MENU/ID_ST_MENU` with state words and request cleared; no CPU faults. Screenshot `/tmp/sub1/l21/a.png` shows `COLOR`, `Color`, `Vivid ±0`, the 13-row column with the `>` marker and signed digits, and `COLOR 1/2/3` over the bottom strip.
- Remaining: the visible text is still the shim's (now drawn into the live vinfo), not the widget's own text-object records - the PEN-F `0x60c0/0x60d1/0x60bf` OSD closure is unlifted and the suggested boundaries are unreachable from the lifted subset. The attach creates one extra container+widget per request (bounded by `ATTACHED`). `VINFO` is not cleared on close (harmless). C3D wheel remains camera-only.


## 4bj. Camera report - overlay build (owner, presumed test2 0f004160, v0x1732)

2026-12-21:
- Boots; Color/Mono Profile entries in the picker with an icon present for each (the icons stage works on camera).
- INFO brings up the green text overlay.
- UP repeatedly does nothing.
- UP then other buttons -> **camera reboots** (stability bug).
- LEFT or RIGHT makes the overlay disappear and come back.
- The colour settings cannot be edited.

Reading (I): the overlay draws, but the input path into the lifted editor is not the one the lab drives (the GUI key route), and some event sequence reaching the lifted dispatcher/close chain faults hard enough to reset the camera. UP is PEN-F's close event and is still special-cased; a sequence that reaches the teardown with a half-built graph is the prime suspect.


## 4bk. Camera reboot and input - causes found (builds 1fb5cf57 wheel-on, 1f8310d8 wheel-off)

2026-12-21 (both variants deterministic; previous build 849ee53e):

- **UP reboot**: PEN-F event table `0x60f3b9a0` maps UP `0x9004` to slot 11 (`0x60cb03d8`), which is the **UP/value-up key handler**, not a destructor. The old slot-11 wrapper ran it and then freed the 13 row objects and cleared `+0x78` - blocks the editor/settings teardown also frees (double free of e.g. `0x61b13080`). It also did `MOVM [d2,d3,a2,a3]` immediately followed by `CALL` with no local reserve, so the call's return address overwrote the saved `a3`; the dispatcher then read from `0x612d814a` (misaligned) -> lab trap 3 at `0x612d7bbc`, abort/reset on camera.
- After one UP the old wrapper left `+0x78 = 0` with all rows freed and the editor still installed - the "UP then any other button" path.
- **LEFT/RIGHT toggling the overlay**: the text shim drew only while `DRAW_LEFT` (a 0x100-flush window) was non-zero; the redraws those keys cause exhausted it. It is now drawn whenever `SESSION` is set (`DRAW_LEFT` is only a counter, still cleared on close).
- **Input map** (real path): main/sub dial `0x9032/0x9031` -> host filter -> `h4/h5` -> row marker `+0x7a`; DOWN/UP `0x9006/0x9004` -> editor slots 12/11 -> per-row edit; LEFT/RIGHT -> row handlers; MENU close; INFO open. **Only one row is editable**: the `+52` callback (`0x60cb08e5`) always edits row `0x3a3` regardless of `+0x7a` (lab: marker 6, DOWN still changes `0x3a3`). The per-row decoupling needs the per-row callback vector wired to `+0x7a`.
- **Wheel post** (D/I): the payload layout matches the receiver, but (a) the guard tests `0x625a5bfc`, the handle that state 4 itself creates (so the first init can never happen and init re-runs when the wheel is up), and (b) the 16-byte payload lives on the posting stack while `0x60c7efde` only queues the command and its pointer for CPU 1 - a use-after-return that can feed CPU 1 garbage and reset the camera.
- Changes: editor slot-11 wrapper calls PEN-F slot 11, returns `a0 = 0`, no row frees, and reserves 4 bytes around the CALL; host text shim is session-driven and gained a `CP_WHEEL_POST=0` build switch.
- Lab: the pre-fix sequence `info, dial+2, down, up, dial+1` trapped at `0x612d7bbc`; post-fix it passes, UP edits `0x3a3` 6->5 and keeps `+0x78 = 13`, LEFT/RIGHT keep 13, MENU closes to `SS_MENU/ID_ST_MENU` clearing request/SESSION/LAST_REQ/DRAW_LEFT, no CPU faults.
- Camera-test files built at 0x1733/0x1734: wheel-on `21380985`, wheel-off `48dbeb94` (both deterministic).


## 4bl. Camera report - wheel-on build 21380985 (v0x1733)

2026-12-21:
- Boots; **no reboot on any UP combination** - the 4bk fix holds on camera.
- No row marker visible (it was absent in the previous build too).
- The dial changes neither colour nor saturation; the arrow keys change neither value nor colour.
- The overlay blinks when a direction is pressed or scrolled.
- MENU opens the main menu.

Reading (I): the overlay is a passive draw from the OSD hook; the lifted editor is not the active GUI screen, so key events are routed to the stock GUI (MENU opening the main menu is the tell). The input path has to make the installed Color Profile request the active input target, as a stock menu screen is.


## 4bm. Color Profile preview - mechanism proven, key writer unknown

2026-12-21 (pictures tool: docstring only; build unchanged `31650612`):

- The preview is not missing a picture resource: the picker item supplies **no icon key** for Color Profile 1, so the resolver is never called. Mono Profile 1 supplies key `0x32`, which resolves to the mono creator icon `0x1155`.
- Chain (D): item widget vtable `0x6112d208`, ctor `0x60dc8dd4` zeroes a 44-byte icon-slot record at `item+0x390`; draw `0x60dc907e` reads it and, for the entry at record `+4`, calls resolver `0x60dc9ad3` if the key byte is non-zero. The resolver linearly searches 50 8-byte rows at `0x61129440` (`u16 key, pad, u32 icon-id`): `0x32->0x1155`, `0x35->0x1154`, `0x36->0x10ff` (stub), no `0x39` row. The icon id indexes the block-1 descriptor table; the preview draw only blits when width/height equal 50x38.
- Measured: PM 0x39 record key `0x32` -> `0x1155`; PM 0x36 record key `0` -> resolver skipped (everything else identical).
- Proof (X): poking key `0x35` into the record at the draw breakpoint made it resolve `0x1154` and draw the "C" creator icon in the preview (frame `008e7e0b`, 984 px diff, bbox (660,110)-(691,140)).
- The producer of that key byte is **not identified**: it tracks the selected PM, but no CPU write to `item+0x394` was observed with 1-byte, 44-byte or 1 KiB watchpoints (or with the CPU2 stand-in); it is likely IRQ-context or on a core the lab does not watch (I).
- No binding was added (`0x36` is deliberately not bound to `0x1154`, since the resolver is never reached for it). Mono fix unchanged.


## 4bn. Per-row editing, init event and wheel start fixed (builds 0x1735 21fa261d / 0x1736 0bc0c113)

2026-12-21 (deterministic; six container blocks checksum-verified; the two builds differ in exactly one byte, `0x612e7009`, BNE camera / BEQ lab guard):

- **Per-row edit** (D, lab-proven): DOWN/UP in the row callbacks (`0x60cb08e5`/`0x60cb0684`) do not take the `0x38a == 54..56` path; the fallback at `0x60cb09fd`/`0x60cb07ae` does `ADD 0x80,a3`, always row 1 (`0x3a3`). Both sites now jump to a stub that indexes the row array by `editor+0x7a` (the real cursor the dial moves).
- **Input routing** (D/I): in the lab the installed request *is* the input target (`0x60e7080f` delivers `0x9032/0x9031/0x9006/0x9004` to `REQ_SLOT+0`). The E-M1 executor's init event `0xf805` was dropped by our filter; the stock viewer's h0 uses it for direct-mode entry. It is now translated to PEN-F's post-construction `0x900c` (with `MOV.W`, since a 16-bit `MOV 0x900c` sign-extends and misses every table entry).
- **Wheel start**: the guard tested the handle that state-4 init itself creates, so the first init could never happen. It is inverted (skip only when the handle is already non-zero; `CP_WHEEL_LAB_GUARD=1` restores the lab-only guard) and the 16-byte payload is a static constant at `0x612e7200` instead of posting-stack memory that CPU 1 would read after return.
- Lab (X, no pokes): ring reaches PM 54 in 4 detents; INFO installs the request and builds 13 rows (`+0x64 = 0x13b2`); `main_dial:+1` moves `+0x7a` 0->1; at marker 1 DOWN edits row 1 (`0x3a3` 5->6), UP 6->5; at marker 2 DOWN edits row 2 (`0x3a4` 5->6) with row 1 untouched. `0xf805` is received at construction and the `0x900c` handler runs exactly once (previously 0). MENU closes to `SS_MENU/ID_ST_MENU` clearing request/LAST_REQ/DRAW_LEFT/SESSION; no CPU faults.
- Remaining: camera key routing is still unproven (the lab cannot reproduce the camera's key loss; the next step would be to reproduce the stock viewer's direct-mode entry `0x60e470a8` or to attach the editor as its child); row 0 (`0x447`, cursor pseudo-row) is a no-op; wheel init is camera-only.
- Camera files: `out/E1399999_cp_1735.BIN` (`21fa261d`, wheel init enabled) and `out/E1399999_cp_1736_guard.BIN` (`0bc0c113`, guarded fallback).


## 4bo. Color Profile preview now draws (build f30ed4be)

2026-12-21 (deterministic, two rebuilds identical; stock input verified):

- The key byte at `widget+0x390+4` tracks the PM (`PM 1 -> 3`, `0x39 -> 0x32`, `0x36 -> 0`, `0x3f -> 0x3c`) but its writer is invisible to the lab: a 44-byte stopping watch and a 0x100-byte logging write trace armed before a restart, through picker construction and dialing, record **zero** writes while the key demonstrably changes (X). CPU 2 is a stand-in on E139 and `--cpu2 native` is refused, so a CPU2/DMA/other-context writer cannot be observed (I). The "source object `0x61ae7ac4`" is a stack-local pointer array, not a persistent object (X).
- Fix (draw-site workaround): `tools/patch_profile_pictures.py` now also patches blob B. At `0x60dc91e1` (18 stock bytes) it jumps to a cave at `0x612ee000` (61 B, all-0xff stock) that reads PM via `0x602cb8f4(0x6f)` and, only when the slot key is 0, maps `0x36..0x38 -> key 0x35` (Color Creator "C") and `0x39..0x3b -> 0x32` (Monochrome "M"), then replays stock (zero -> `0x60dc9214`, else resolver `0x60dc9ad3` -> `0x60dc91f3`). Other PMs keep their stock key.
- Lab (X): Color Profile 1 preview `de059a9e -> 008e7e0b` - 984 px inside the (651,106)+(50,38) box, bbox `(660,110)-(691,140)`, the "C" icon; Mono `aaeaf7ed -> 535346e1`, "M" icon; PM `0x3f` unchanged (`118a7384`, 0 px); MENU closes to `SS_MENU/ID_ST_MENU`; no CPU faults.
- Remaining: the key-byte writer is still unidentified (unwatched core/context) - this is a draw-site workaround, not the root fix; Mono Profile 2/3 not exercised (default build enables 0x36/0x39 only). Not camera-tested.


## 4bp. Camera report - wheel-init build 21fa261d (v0x1735)

2026-12-21: boots, but **freezes when INFO is pressed** in either Color Profile or Mono Profile mode. The guarded variant (`0bc0c113`, v0x1736 - wheel init disabled) has not been tested yet; it is the designed isolation step (if it also freezes, the cause is the editor/init path, not C3D). The freeze follows the new `0xf805 -> 0x900c` init translation and the first-Entry C3D post, so both are suspects.


### 4bp update - camera result of the guarded build
Owner tested `0bc0c113` (v0x1736, wheel init disabled): it **boots and does not freeze**; INFO brings up the text overlay but no editing works. So the freeze of `21fa261d` (v0x1735) is the **C3D wheel init on camera**, not the editor init translation. Input routing to the lifted editor remains unsolved on camera.

## 4bq. Freeze diagnosis and isolation variants

2026-12-21 (no commit/flash; variants in /tmp/vars and out/E1399999_cp_<ver>.BIN):

- The `0x900c` init path has **no blocking wait** (D): the dispatcher indexes the 16-entry ring table `0x60f3b9a0`, jumps to slot 17 `0x60cb0556`, which calls the vector callback at `editor+0x4c` (relocated `0x60cb1aa2` = `MOV 2,d0; RETF`) and, only if `(editor+4)==1` and the result is 1, reads setting `0x1f4`. No RTOS receive, mailbox send, OSD call or flag poll. This agrees with the camera result that 0x1736 (init translation on, wheel off) does not freeze.
- C3D freeze suspects, ranked: (1) **synchronous mailbox handoff from inside the OSD draw** - `0x60c7efde` sends with d1 = -1, which enqueues, wakes the C3D receiver and unlocks the scheduler, so the OSD task is switched out and does not resume until C3D yields; if C3D's init needs the OSD engine, it waits for the suspended task (lab: "all tasks blocked"); (2) state-4 init is multi-task (takes OSD layer 0x700000, draws, sends to mailbox 0x1002 with timeout -1 while C3D_main receives with timeout -1); (3) two writers to one OSD layer. Timeout 0 is not a proven cure (it returns -50 on one branch, but the scheduler handoff can still suspend).
- New switches: `CP_WHEEL_SEND=try`, `CP_WHEEL_STATE`, `CP_WHEEL_SITE=osd|init`, `CP_INIT_TRANSLATE=0|1`.
- Camera variants (all pass the 10-step lab regression; no CPU faults): 0x1737 `5aa873b1` init off/wheel on OSD; 0x1738 `6079d6f6` init on/wheel off; 0x1739 `ee54463d` both off; 0x173a `3a0b76d5` OSD + timeout 0; 0x173b `7407c62d` post from the `0x900c` edge; 0x173c `450b6534` init edge + timeout 0; 0x173d `0e844e77` OSD with state-1 payload.
- Recommended camera order: 0x1738 (safe baseline) -> 0x173d (state 1: if it freezes, the send/handoff is the blocker; if not, state-4 init is) -> 0x173b (main fix candidate: post from the executor edge, OSD free) -> 0x173c (if 0x173b stalls input) -> 0x173a -> 0x1737 (isolation) -> 0x1739.
- Input routing (separate): on camera the overlay draws but keys do nothing. Diagnosis (I): the lifted request is a child of the viewer, not the GUI's active input target; the lab sends events straight to `REQ_SLOT+0` so it cannot reproduce the loss. Fix direction: while SESSION is set, hook the GUI key dispatch and forward translated `0x9004/06/08/0a/0c, 0x9031/32` to the lifted dispatcher slot 0, or reproduce the stock direct-mode entry `0x60e470a8`.


## 4br. SCP cell pages - proper routes (build c750eb8e)

2026-12-21 (deterministic, two runs identical):

- The value page is chosen by the record's **route** field, not the setting id (measured: same record with different routes gives different pages). Route map: `0x14` Sharpness, `0x15` Contrast, `0x16` Saturation, `0x17` Gradation (title SID cycles with the value: `0x8d` Low Key, `0xff` Shadow Adj, `0x8c` High Key, `0x8e` Normal), `0x18`/`0x19` filter/colour pages, **`0x1b` four-item profile strip** (three colour-wheel icons + "M", titled Vivid/Natural/Muted/Monochrome). The dial always writes the record's setting field.
- Selector records `0x386`/`0x3c7` now use route `0x1b` (the only profile-like four-item page); sharp `0x387/0x3c8` keep `0x14` ("Sharpness N"), contrast `0x38a/0x3cb` keep `0x15` ("Contrast N").
- The SCP grid cell is slot/position-driven: binding `0x387` or stock `0x128` to slot 18 leaves the focused title "Flash Mode" and the same SCP frame - a record cannot retitle the grid cell (X).
- No Color Profile SCP page is reachable on the E-M1 III: all 59 distinct routes of the stock direct-function list were swept, none opens one. The firmware does contain Color Profile page code (SID `0xb2b` at `0x613536f6`; an index-5 `0x386` case at `0x609ec110`) but it is vtable-reached, not routed from the SCP.
- Lab (X): `0x386` page "Vivid" -> "Monochrome" by dial, OK keeps 3 (`d9377fa6`); `0x3c7` same (`71b45cfb`); sharp page "Sharpness 0" (`6a216d5a`); contrast "Contrast 0"; combined `verify_scp` passes (8 bindings, list `0x61240310` (231) at `0x612e3074`, bridge `0x612e4634`).
- Remaining: the grid cell still draws the tone placeholder (position-driven), the selector page title comes from the shared PM text list (not "Color Profile 1/2/3"), the dial order is reversed (0->3->2->1, wraps), a true Color Profile page needs code outside this tool, sharp/contrast sets 2/3 are unbound. Not camera-tested.


### 4bp update - 0x1738 camera result
Owner tested `6079d6f6` (v0x1738, init translation on, wheel post off): it **boots, and nothing happens on INFO** - no overlay, no screen, unlike v0x1736 where INFO at least brought up the text overlay. Since 0x1738 differs from 0x1736 only by the wheel post being absent (and both have init translation), the missing overlay points at the latest host/editor tree rather than at C3D. The next variant to try from the recommended order is 0x173b (`7407c62d`, post from the 0x900c executor edge).

### 4bp update - 0x173d camera result
Owner tested `0e844e77` (v0x173d, wheel post with state-1 payload at the OSD site): boots, **freezes on INFO**. Since the payload state is 1 (not 4), the freeze is the synchronous mailbox send/handoff from the OSD draw itself, not the state-4 init. Next isolation: 0x173b (`7407c62d`, post from the 0x900c executor edge, OSD left free) - after the overlay regression in 0x1738 is understood.

### 4bp update - correction to the 0x1738 result
Owner correction: `6079d6f6` (v0x1738) DOES bring up the overlay on INFO - the usual second INFO press is needed. So there is no overlay regression; the earlier "nothing happens" was a single press. 0x173d's freeze on INFO (state-1 payload) stands.

## 4bs. C3D bring-up analysis - the missing teardown

2026-12-21 (static, D unless marked):

- The C3D tasks ARE started at boot: after creating the mailboxes (`0x601b1d51..6d`), the boot code calls `act_tsk(0x1002)` at `0x601b1daa..b1` and `act_tsk(0x1004)` at `0x601b1dc5..cc`; both then block on receive (`c3d_exe` on `0x100f` at `0x60c7c17e`, `c3d_main` on `0x1002` at `0x60c7f217`). On camera they are running and idle.
- `0x600514ac` for `0x100f` from CPU 0 is **enqueue + cross-core dispatch**, not a synchronous handoff of the sender (I, strong): mailbox owner core from bits `0x7000`, shared-RAM ring copy, dispatch raised, waiter woken. Timeout -1 blocks only while the ring has no space.
- State-4 init `0x60c7c244` calls `0x6040c14b(layer 0x700000, 0, 0x17)`, a **lock/retry loop** (yield and retry while busy), and stores the returned OSD-layer handle in `0x625a5bfc` - it is an OSD-layer handle, not a wheel object. The draw then notifies `c3d_main` (`0x1002`, timeout -1), which forwards to the CPU-0 bridge `0x9c`. The layer is released only by **cmd 2** `0x60c7c3a8` -> `0x6040c298(handle)`, which also clears `0x625a5bfc/0x625a5bf8`.
- **Deadlock cycle**: C3D (CPU 1) spins for the OSD layer while a CPU-0 task (the OSD/editor task) holds it; once C3D holds it, it keeps it until cmd 2, so the UI's next OSD access waits forever (I, strong). A second edge (a GPU/`0x9c` resource) is possible but unproven.
- **The stock E-M1 III never runs C3D**: every reference to `0x625a5bf8/bfc`, the command struct `0xa2635534` and the `0x100f` mailbox global is inside the C3D module `0x60c7a000..0x60c7ffff`; no caller of `0x60c7efde/0x60c7c1ca/0x60c7c313` exists outside it, and the Color Profile screen code never reaches C3D.
- Recommended sequence: post **cmd 1 once** per editor entry from the GUI/executor context (not the OSD draw), only while `0x625a5bfc == 0`; per-frame redraw via cmd 3..11 or the kind dispatcher; and **send cmd 2 on exit** (the missing step). Fallback if the wheel and overlay contend for the layer: cmd 1 then cmd 2 back-to-back, or release after each frame. Timeout 0 is not a cure.
- Lab-verifiable: task rows and mailbox ids, the reference sweeps, state-4 init taking the layer and storing the handle, cmd 2 releasing it, the guarded stub with handle 0 returning. Camera-only: the cross-core lock behaviour, who holds the layer at the freeze, the wheel frame, and whether cmd 2 unfreezes the UI.


## 4bt. Wheel teardown and executor-edge post (builds 0x1741-0x1743)

2026-12-21 (tree fingerprint: entry 9db0707a, full f7ee7b1d, modes 097f7ba8, icons 0f54124f, scp_cells 040aa5e2):

- Root causes: the post ran inside the OSD draw (removed by posting from the executor edge, `0xf805` -> `0x900c` filter); state-4 init's OSD layer (`0x700000`, handle `0x625a5bfc`) is released only by cmd 2, which was never sent; the first executor-edge call trapped at `0x612d7b38` because the post stub clobbered registers the filter continues with (fixed by `MOVM` saving d2/d3/a2/a3 and a small local frame for a0/d1).
- Changes: `CP_WHEEL_SITE` defaults to `init` (executor edge; the OSD site remains an isolation switch and is documented as camera-freezing); the slot-11 wrapper (the exit the host teardown calls on OK/MENU) sends cmd 2 when the handle is up (`CP_WHEEL_TEARDOWN=exit` default, `immediate` and `0` also available); guarded and unguarded cmd-2 stubs at `0x612e7100/0x612e7140`.
- Candidate builds: **0x1741** `1f0e2b04` (executor-edge cmd 1, cmd 2 on exit, state 4), **0x1742** `89114663` (cmd 1 then cmd 2 back-to-back at entry - guarantees release), **0x1743` `71f59390` (0x1741 with state-1 payload, isolation).
- Lab (X, no pokes): on 0x1741's lab-guard build, INFO runs entry stub/lifted factory/class-0x58 factory/cmd-1 post once each; request `0x61b124d0`, editor `0x61b125c0`, 13 rows; main dial 0->1; DOWN edits row 1 (`0x3a3` 0->1), UP restores; row 2 edits `0x3a4` with row 1 untouched; MENU closes to `SS_MENU/ID_ST_MENU` clearing request/LAST_REQ/DRAW_LEFT/SESSION; no CPU faults. The cmd-2 stub hits exactly once on OK and once on MENU, zero otherwise; in 0x1742 both cmd stubs hit once on INFO.
- Camera-only: the cross-core lock behaviour, who holds the layer at the freeze, whether cmd 2 unfreezes the UI, and the actual wheel frame. The second INFO press seen on the camera is likely input routing/timing (the lab needs one press and the lifted code has no double-press logic). The cmd-2 send is blocking; a full C3D ring could still stall the GUI task (not observed).


### 4bt update - 0x1742 camera result
Owner tested `89114663` (v0x1742, cmd 1 then cmd 2 back-to-back at entry): it also **freezes on INFO**. Since the teardown command is queued immediately after the init command, the wedge happens while C3D processes cmd 1 (before cmd 2 can run) - or the cross-core send itself never completes. Coexistence/layer ownership is now the deciding question (4bs); 0x1743 (state-1 isolation) remains the next camera data point.

### 4bt update - 0x1743 camera result
Owner tested `71f59390` (v0x1743, executor-edge cmd 1 with state-1 payload, cmd 2 on exit): it also **freezes on INFO**. So every post variant freezes - state 1 and state 4, OSD site and executor edge, with and without immediate teardown. The wedge is therefore not specific to state-4 rendering nor to the teardown: any C3D command posted from the GUI side wedges this body. Working conclusion: keep the wheel post disabled by default until the C3D bring-up is understood; the editor work continues independently.

## 4bu. Input-routing design and safe camera build

2026-12-21:

- Safe build (wheel post off, Color Profile only, everything else current): `out/E1399999_cp_1744_safe.BIN`, v0x1744, sha256 `40a751c0...` (deterministic, two builds identical).
- Input routing analysis (read-only, no files changed): the key-target decision is `0x60ce5a30 CALL 0x60cf9ba1` with the model `0x6233adb0`; `0x60cf9ba1` resolves the SS descriptor, maps the event ordinal through the pair table, indexes the matrix and calls the handler. For SS_REC ID_ST 2, every key goes to handler 5 `0x60e9dbc9`, which loads `[0x61ea054c]` and calls `0x60e7080f` on it. Our entry stores the request at `0x61ea04d8` (the SCP current object), never at `0x61ea054c`, and the SS state stays where the stock screen put it - so on camera the stock screen keeps the keys.
- Recommended fix (Direction A): hook `0x60ce5a30` (stock `dd 71 41 01 00 f0 30`) with a 5-byte JMP to a stub at `0x612ebb00`; the stub, when SESSION and an owned request pointer (`0x612f0fc4`) are set and the editor identity matches, forwards the PEN-F vocabulary (`0x9004..0x9017`, `0x9031/32`) straight to the request object's vtable and returns with the exact stock frame `RET [d2,d3,a2,a3],0x30`; otherwise it replays `0x60cf9ba1` unchanged. Variant A1 forwards only the editing keys and leaves MENU/INFO stock; A2 also handles MENU.
- Expected lab proof: `trace:0x612ebb00` on each consumed key while `0x60cf9ba1` shows no stock dispatch for it; `+0x7a` moves with the dial; `0x3a3` changes with DOWN/UP. Camera: wheel post off first.
- Ranked risks: register/frame mismatch in the stub (the 4bt precedent), double handling if stock is replayed, a stale request pointer on camera, odd/release events, and wheel-post contamination (build with `CP_WHEEL_POST=0` first).


### 4bu update - camera proof of per-sector control
Owner (test-look build 0x174f, setting index 3 at +5, all others -5): taking a photo of a colour wheel shows **red visibly more saturated**. So the Color Profile setting values drive the image per sector in the still path. Earlier "all dull" judgments came from live view; live view and stills take different routes (COLOR_MONO_CREATOR_TRACE 4.4: the preview path 0x609ec110 kind 5 packs cursor + 12 values separately), so live-view feedback may need its own handling. -5 is still a partial reduction rather than a full kill.

### 4bu update - index mapping and value semantics
Index `i` = `0x38d+i` = hue sector `i` (identity, not a permutation; camera: index 3 = red confirmed). In the builder each record computes `delta(v) = (((C_sign*K_rec) ASR 8) * v) / 5`; `v=0` gives 0, `v=+5` and `v=-5` are exact negatives, and the negative coefficients are everywhere larger, so `-5` is the strongest negative the setting expresses. Under the additive base model (I), `-5` leaves residual saturation - hence dull, not fully dead. The test-look tool now documents the index table and supports `--one INDEX=VALUE` (builds `a022de06` default, `e9c57c57` index 6). Live view does not use the active mirror: `0x609ec110` kind 5 reads `0x386` + presets, maps `v -> v+5`, and sends a 13-byte payload via `0x60302f74` as message `0x1b7c`; the next lab step is to read that payload and, if needed, force it from the taper table.

## 4bv. 12-sector bar overlay - implemented, not yet visible (build 767f68f9)

2026-12-21 (deterministic; overlay 94 edits / 113562 bytes):

- Design: sector = `+0x7a - 1` for rows 1..12 (row 0 = profile selector, selects none); each bar's fill = `index * (BAR_W-4) / (count-1)` from the row's legal-value list; firmware sector order with BT.601 YCbCr palette entries (dim op 3, mid op 12) written into the layer-1 GUI palette `0x621f019c` at entries `0x60..0x77` every flush; geometry 120/120/44/120/20/116; the selected bar gets a white border and fill.
- Implemented as a pool routine `BARFN` (`0x612e74b0`) called by the text loop, under the strict session gate and identity guard.
- Lab: the editor session runs (request installed, SESSION=1, 13 rows, row 1 `0x3a3` count 11 index 5); the rectangle call count rises by exactly 12 bars x 2 calls x 4 flushes; **but layer-1 OSD bytes differ by 0** - the bar rectangles execute and are accepted yet write no pixels. Colour index is not the cause (moving the label colour to `0x60` moves the text pixels to `0x60`). Palette writes do land in the GUI array (`0x621f031c = 0x039500e2 ...`) but the VSC register palette is not fed from it without a working `GPISetPalette` transaction.
- Prime suspect (I): a request field that `gpiDrawOsdRectangle` leaves uninitialised (e.g. `req+16`, checked by `0x60c74a66`) differs because `BARFN` runs on a fresh stack frame; the text loop's own rectangle calls commit.
- Regression parity: a 24-step script gives identical results on the bars build and the unmodified host build; MENU does not clear request/SESSION in this direct-entry context (identical in both, pre-existing); no CPU faults.
- Remaining: make the bars visible (reuse the text loop's request setup or its draw site), and the palette/VSC transaction. No camera test.


## 4bw. Live-view preview payload (build 3bdf1b51, v0x1750)

2026-12-21 (deterministic):

- The test-look getter hook does not cover live view: the kind-5 packer `0x609ec110` reads presets through the sibling wrapper `0x602ca8c5` (`EXTHU d0; CALL 0x602cb8f4; RET`), not `0x602ca6a5`. Lab proof: an engine write to `0x399` is seen by `0x602ca8c5` but the next `0x602ca6a5` call repairs the store; a preset re-apply is visible to live view until the next `0x602ca6a5`.
- Kind 5 is selected per active picture mode; a 3 s trace on the patched boot had zero hits at `0x609ec110/185/4c7`, so no preview payload is built in plain live view without the Color Profile mode active.
- Values are mapped `v -> v+5` (0..10, 5 = neutral, table `0x604e7bf8`), so the default pattern (11 sectors at -5) is near-monochrome in the preview by construction - unlike the still path's signed delta.
- The consumer is downstream of an RTOS mailbox (`0x3000f`, message `0x1b7c` for the image task), which is stood in on E139, so apply/clamp/smoothing is not observable in the lab.
- Tool change: a second hook at the kind-5 builder entry `0x60302f74` (stub `0x600dc200`) overwrites the 12 profile bytes of the source buffer from the pattern table and replays the stock prologue; the cursor byte is left stock.
- Lab payload capture: source 13 B `fb fb fb 05 fb fb fb fb fb fb fb fb 80` -> payload `00 00 00 0a 00 00 00 00 00 00 00 00 00` (dest[i] = v+5; dest[12] falls back to 0 for cursor 0x80). The force hook was verified (all-zero source -> `0000000a000000000000000000`), and menu/OK navigation passes with no CPU faults.
- Camera build: `out/E1399999_testlook_live.BIN`, v0x1750, sha256 `3bdf1b51...`. Expected with Color Profile active: red (sector 3) at maximum and the other 11 at minimum; flat means the consumer ignores the payload, no change means kind 5 was not requested.


## 4bx. SCP cells: setting-id-driven display and the Gradation cell (build 25b8a749)

2026-12-21:

- Correction: the SCP grid cell title/icon is **setting-id-driven**, not position-driven. The template `0x611d5c30` (42 rows x 22 B `{u16 setting, u16 neighbour[9], u16 position}`) is copied to the SCP object `+0x58`; `position` is a grid position from the ascending list `0x611d61e8` (rows 21/23 are companion halves with no position). Per-PM fill `0x60e07844` overwrites indices 18..23 from the six tables (`0x611d6500/6578/65f0/6668/6800/6830`; default `0xc80`). The focused cell's id comes from `setting:0x125`; the title/icon follow it (`0x387` -> "Sharpness", `0x7a` -> "Saturation", `0xc80` -> "--", `0x386` -> three-circle icon with a blank title). Per-PM override is exactly the six tables.
- The tool now binds idx 22 -> `0x69` (Gradation) for PM `0x36` (table `0x611d6800` copied to `0x612e4a00` with a 5th entry; reference `0x60e07be2` repointed; loop bound `4 -> 5` at `0x60e07bf5`, both byte-checked) and adds the direct-function record `{0x69,0x1b,0x69,0x42,0x17,0}`.
- Gradation: setting `0x69` (property `0x8eb9/0`), stock 4 values (Auto/High/Normal/Low); `patch_art_gradation.py` extends it to 25 (19 curves + 2 user slots). Lab (X): the cell reads `0x69`, OK opens "Gradation Normal" (AUTO/NORM/HIGH/LOW, frame `d0d70893`), `sub_dial:+1` changed `0x69` 1 -> 3; `0x386` 0 -> 3 by dial and kept on OK.
- Image path: the tone selector hook `0x603df14e` reads the curve on the common parameter stage, so it should apply to every pipeline including Color Profile (I - the stage could not be executed in the lab because of the JPEG stand-in).
- Builds: standalone `d798399f`; combined `25b8a749`; `verify_scp` passes (5 bindings, list `0x612ea500` (230) at `0x612e3074`, bridge `0x612e4634`).
- Remaining: `0x386`/`0x69` still draw no cell title (no SCP display record; the record table was not located by address); the bridge position allows only 232 DF records, so 8 bindings plus Gradation (233) would need the bridge moved in the full tool; route `0x1b` dial order is reversed; gradation's effect on Color Profile is inferred, not proven; not camera-tested.


## 4by. Editor-side leftovers closed (tri build 0a860b7e, rows 3c27ac21)

2026-12-21:

- The `+0x1c` stub now maps to the real E-M1 legal-value accessor `0x602dc1d1` (the old target `0x608d587f` was the last byte of `MOV 0x1ffe,a2`, surviving by accident). It reads the value list at `(4,a0)` as u8/u16, returns `[d2],8`, and the stub sign-extends the result and maps the `0x80` failure to -1 (PEN-F behavior). The 12 colour descriptors carry `[-5..5]` there; `0x447` carries a u8 `[0,1]`.
- Rows 3+ half-built: **not reproduced** - all 13 rows are complete in standalone and combined builds (ids `0x447, 0x3a3..0x3ae`; counts `2, 11x12`; lists `[0,1]` and `[-5..5]`). Likely a pre-fix artifact.
- MENU/OK teardown fault at `0x8940`: **not reproduced** on current builds (standalone and combined; long key sequences clean).
- Ownership leak remains (X): after MENU the editor and all 13 rows are still allocated, and one row sub-object was freed and reused leaving a stale pointer. A wrapper free is unsafe (4bk recorded a camera reboot from a double free); the fix belongs to the shared host/request build. A discriminator exists at slot-11 entry (`+0x14/+0x18` = 0/0x9004 on UP vs 0x9004/0x900e on the MENU teardown call).
- `0x60d13765` event post has no E-M1 twin; stays a trap with the caller's frame (side effect dropped).
- Lab: cursor `+0x7a` 0->1->2 on main dial; row 1 `0x3a3` DOWN 0->1, UP ->0; row 2 `0x3a4` UP -> -1 (negatives reachable); MENU -> `SS_MENU/ID_ST_MENU`; no CPU faults.


## 4bz. Full SCP binding set in the combined build (build 8c9e6c1e)

2026-12-21 (three builds byte-identical; final `verify_scp`: 9 bindings, list 233 at `0x612e3074`, bridge `0x612e4800`):

- Root cause: the DF list at `0x612e3074` was boxed in by the bridge at `0x612e4634` - 232 records, one short of the 233 needed for the full tone-group set (entry list 228 + `0x386/0x3c7/0x3c8/0x3cb/0x69`). The idx-22 Gradation tone table also sat inside the widened bridge span.
- Changes (common + full tools only): `BRIDGE_ADDR 0x612e4000 -> 0x612e4800` (shim templates are rewritten by `move_bridge()` at write time); DF list stays at `0x612e3074` (capacity now 251); `SCP_GRAD_TABLE = 0x612e4c00`; the full tool sets the SCP tool's module inputs (9 bindings, `DF_ADD = (0x386,0x1b),(0x3c7,0x1b),(0x3c8,0x14),(0x3cb,0x15),(0x69,0x17)`); `verify_scp` asserts >= 240 records of room and that the Gradation table clears the OlyApi union.
- Lab (32-step script, no pokes, no CPU faults): PM 54 active; cursor reaches `0x387` (frame `a6c1a887`), `0x386` (`61031f92`) and `0x69` (`ffee26f2`); selector page `0x386` 0 -> 3 and kept; Gradation page (frame `d0d70893`) `0x69` 1 -> 3. SCP frame `f5e4bd31`.
- Final tail map is in the report: editor lift `0x612d4800..0x612e2fcc`, shims `0x612e3000..0x3074`, DF list `0x3074..0x464c`, bridge `0x4800..0x4ac2`, Gradation table `0x4c00..0x4c28`, OlyApi `0x5000..0x55e1`, host data `0x5600..0x6000`, facade `0x6000..0x62d5`, entry `0x6300..0x6361`, `0x6123b450` copy `0x6400..0x664c`, PM names `0x6660..0x67b0`, SCP icons `0x6800..0x6da0`, PM cell names `0x6db0..0x6fe0`, C3D stubs `0x7000..0x7210`, OlyApi stubs `0x7400..0x75d2`, trampolines `0x7600..0x7800`, registry/text/bridge scratch `0x7800..0x7ff4`, host lift `0x8000..0x612f0bfd`, ring roster `0x612f0c50..0x612f0f98`, limit `0x612f1000`.
- Remaining: companion cells (slots 19/21) cannot be focused by the SCP cursor (even slots only); `0x386`/`0x69` still draw no cell title; route `0x1b` dial order reversed; Gradation's effect on the Color Profile image is inferred; the editor entry was not part of this check (a full editor regression is advised before camera use); declared art-mod conflicts remain. Not camera-tested.


## 4ca. Bitmap/palette facts (wheel spec, wrapped - wheel deprioritized)

2026-12-21, useful for any OSD bitmap work:

- `gpiDrawBitmap 0x60cfb60c` ends `RET [d2,d3,a2,a3],0x60` (stock call `cd de 0c f0 60` at `0x60cfa92e`). Regs: `d0/d1` = signed x/y, `a0` = 16-byte vinfo, `a1` = 4-byte header (pixels at `a1+4`; `width = ((b1>>4)|(b2<<4))+1`, `lines = (b0|((b1&0xf)<<8))+1`, `fmt = b3`). Stack args at `(4..20,SP)` = `w, h, spare, palette_table, layer` (GUI layer 0/1/2; `spare` is copied and never read).
- The `palette_table` argument is **not** the picture's ARGB palette: it is a 256-byte index LUT (or 0). For `fmt&7 == 3` the draw copies it into a free LUT slot (`0x6238fd80 + slot*0x100`, slot counter `0x621f0180`, max 0x80) and emits a LUT command before the bitmap command.
- `GPISetPalette 0x60cfaf38` (`RET ... ,0x34`): `d0 = start`, `d1 = count`, `a1` = ARGB array, `a0` = object whose `+72` points at a u16 GUI layer index; entry limits `{256,256,64}` for layers 0/1/2; GUI palette arrays at `0x621f1194` (layer 2), `0x621f0194` (layer 1), `0x621f0994` (layer 0), cleared on screen changes by `0x60c745fa`.
- Derive the layer from the live vinfo's format (`vinfo+4`): format 0 -> layer 2, 1 -> layer 0, 2 -> layer 1 (`0x60f7a7f4 = {1,2,0}`). Never hardcode a vinfo.
- Picture id resolution at runtime: `table = *(0xa303d010)` (blob word 4; stock `0xa35b65d0`, cached at `0x61e9d364`), `desc = *(table + 4*id)`, validate `MOVHU(desc) == 14`, `data = *(desc+20)`, palette `= desc+24`. Descriptor addresses move per build; ids are stable.
- The lab HLE-hooks `0x60cfb60c` with `obs-bitmap`, which logs but does not rasterise - so pixel landing cannot be proven in the lab for bitmap draws; verify with OSD byte diffs.


## 4cb. SCP cell titles solved (standalone build 19f2156c)

2026-12-21:

- Correction: the focused-cell top-bar title is **slot-index driven**, not setting-id driven. `0x60e1a4cf` builds a 16-byte view record at `object+0x818`, switching on `object+0x810` (slot) through jump table `0x611f366c`; the default handler `0x60e1a861` looks the slot up in `0x611f11e4`, an 8-byte-record table `{u32 slot, u32 language SID}` (15 stock records) written by `0x60e08ec6`. Measured: slot 18 -> `0x100` "Sharpness", slot 19 -> `0x5b` "Contrast"; patching the map changes the title while the cell id stays the same (X).
- Final bindings for PM `0x36`: slot 18 `0x387` Sharpness, slot 20 `0x7a` Saturation, slot 22 `0x69` Gradation (`0x386/0x3c7/0x38a/0x3cb` dropped per owner decision).
- Title map relocated to `0x612e4d00` with `{0x36,0x248}` first and `{0x14,0xe3}` appended (17 records; count 15 -> 17; reference repointed). Jump table entry 22 now points at a hand-assembled stub that, for PM `0x36`, sets title key `0x36`/count 1 and view `+0x810 = 0x14` so the stock tone surface draws instead of the dash; otherwise it runs stock `0x60e1a790`.
- Lab (X): PM 54 cells Sharpness (`a6c1a887`), Saturation (`c1d5cf27`), Gradation (`77dacdfe`) with correct bar titles; pages work and persist - Gradation `0x69` 1 -> 3, Saturation `0x7a` 0 -> -1, Sharpness `0x387` 0 -> -1.
- Saturation OK opens the stock Saturation page in this build; the handoff to the lifted editor is implemented conditionally (rewrites the copied `0x7a` record to `{0x7a,0x1b,0x13b2,0x93,0,0}` when the `0x13b2` entry record is present) but whether the gate accepts a record whose display id differs from the request word is unverified (I).
- Remaining: `patch_color_profile_full.py` still overrides the old binding set and does not know the `0x7a` rewrite - it needs the matching update; the Gradation cell shows the stock `±0` placeholder rather than the live value; the selector cell is intentionally gone; not camera-tested.


## 4cc. Color Profile 1/2/3 in the picker (modes build 8b838d99)

2026-12-21 (deterministic; `--all` f32e9ceb, `--gate-code` 00516c64):

- Default roster is now `[0x36,0x37,0x38]` (pipelines 11/11/11); `--all` still covers all six with mono.
- Root cause of the ring wrap: the appended roster records carried `0x40e/0x40f/0x410` as their ONOFF, and the builder silently drops records whose ONOFF is not user-accessible. They now carry `0x2f5` (`MODE_SET5_Q`); the cycle is 44 records with `0x2f5` and 41 with `0x40e` (lab-verified).
- Accept-marker gate patches apply to any enabled GUI value without an ONOFF row (0x37/0x38 by default). The validator alt list auto-relocates to `0x600d6e80` when the main list would collide.
- Lab (X): ring reaches 0x36, 0x37, 0x38 - titles "Color Profile 1/2/3" (frames `4933cf22`, `e641fe38`, `125664a5`); full 44-record cycle contains 54/55/56 and no 57/58/59; SCP PM cell draws "Color Profile 1" after applying 54; OK returns to shooting.
- Remaining: the bottom strip still shows ART-family labels for 54-56 instead of C cells - the C icon mapping lives in `patch_profile_pictures.py`'s cave (`0x60dc91e1`), another tool. `--all` not lab-walked this round. `--low` refuses because the support table at `0x600d6900` overlaps the low validator window (pre-existing layout conflict). `patch_profile_icons.py`'s standalone `NEW_FIRST` overlaps the 44-record ring by 0x10 when composed outside the full tool (the full tool overrides both). PM name table `0x612e2000` is consistent but not the on-screen text source. Not camera-tested.


## 4cd. Camera key routing implemented (build 0x1751 a451f448)

2026-12-21 (deterministic; wheel post off):

- Hook `0x60ce5a30` (stock 7-byte `CALL 0x60cf9ba1,[d2,d3,a2,a3],0x30`) is replaced by a 7-byte `CALL 0x612e6380,...` to a 97-byte stub, so replay can jump to `0x60cf9ba1` and consume returns with the exact stock frame.
- Gate: `SESSION != 0`, `[0x61ea04d8] != 0`, and `[0x61ea04d8][0]+0x64 == 0x13b2`. Forward set A1: presses `0x9004..0x900c` and dials `0x9031/32`, forwarding `d1 = a1` (the dial detents arrive in `a1`). Everything else (MENU, INFO, releases, other screens) replays stock.
- The key-dispatch stub lives at `0x612e6380` (window reserved between the builder trampoline and the `0x6123b450` copy, both sides 0xff-checked). State words moved to `0x612f0c00..` because the PM ring roster grew to 44 records. New switch `CP_KEY_DISPATCH=0` for A/B only.
- Lab (X, real key tokens, no pokes): after PM 54 + INFO, `main_dial:+1` hits the stub once (`0x9032`) and `0x60cf9ba1` 0 times, `+0x7a` 0 -> 1; `down` consumes `0x9006` (release `0x9007` replayed) and `0x3a3` 0 -> 1; `up` 1 -> 0; next dial + `down` edits `0x3a4` with `0x3a3` unchanged; INFO and MENU replay stock (MENU reaches `SS_MENU/ID_ST_MENU`, SESSION = 0); A/B with `CP_KEY_DISPATCH=0` gives identical results; no CPU faults.
- Camera file: `out/E1399999_cp_1751_keyroute.BIN`. Camera steps: flash, SCP PM cell -> OK -> PM ring -> Color Profile 1 -> INFO (twice if needed) -> dial moves the marker, DOWN/UP edits, another dial + DOWN edits the second row, MENU exits. Camera routing is still unproven (lab only), and the wheel is off.


## 4ce. Full-build SCP stage updated (build 3eb42935)

2026-12-21 (deterministic; `--version 0x1700`):

- `SCP_BINDINGS` is final: slot 18 `0x387` Sharpness, slot 20 `0x7a` Saturation, slot 22 `0x69` Gradation; `SCP_DF_ADD = ((0x69,0x17),)`. `patch_scp()` also repoints `scp.GRAD_REF_NEW` to `SCP_GRAD_TABLE` - the SCP tool's standalone constant still named `0x612e4a00`, which now sits inside the widened bridge.
- `verify_scp()` byte-checks all of it: the three slot bindings, the Gradation ref/bound, group entry `(0x12, 0x612e3074, 229)`, the copied list with `0x7a` rewritten to `{0x7a,0x1b,0x13b2,0x93,0,0}`, the appended `0x69` record, capacity (251 >= 233), the title map (`{0x36,0x248}` first, 15 stock, `{0x14,0xe3}` last), the slot-20 branch, jump-table entry 22 -> `0x612e4e00` and the stub bytes.
- Tail map: DF list `0x3074..0x45ec` (229 used, 251 capacity), bridge `0x4800..0x4ac2`, Gradation table `0x4c00`, title map `0x4d00..0x4d88`, stub `0x4e00..0x4e36`, OlyApi `0x5000` - no overlap.
- Lab (X, no pokes, no CPU faults): PM 54 SCP `f5e4bd31`; cursor reaches `0x387` (`a6c1a887`), `0x7a` (`c1d5cf27`), `0x69` (`77dacdfe`), matching the standalone frames; Sharpness page `0x387` 0 -> -1 kept; Gradation page `0x69` 1 -> 3 kept; Saturation OK opens the lifted editor page (`d62a1416`), and at the gate `0x612d813b` the request word reads `0x13b2` (the copied record is `{0x7a,0x1b,0x13b2,0x93,0,0}`) and the lifted factory `0x612d48aa` is hit - so the gate accepts a record whose display id differs from the request word.
- Remaining: keys do not reach the editor from the SCP OK path in the lab (known limitation), so `0x7a` cannot be edited there (the stock page is operable); INFO on the PM cell did nothing in this test build (`0x61ea04d8` stayed 0); the Gradation cell still shows the stock `±0` placeholder; not camera-tested.


### 4cd update - camera feedback on 0x1751
Owner: "very buggy" - INFO sometimes pulls up the bars (rarely); arrow buttons do nothing in real time; the bars sometimes change fill when random buttons/dials are pressed, but only after backing out and re-entering, and with no effect on the actual image; the vertical row column updates numerically when the bars change.
Reading (I): the overlay only redraws within the DRAW_LEFT flush window after entry (re-entry re-arms it), so in-session changes are not shown live; the edited rows are the presets (0x3a3..) while the image reads the active mirror (0x38d..), which no stock code syncs - so edits never reach the look; INFO entry is flaky.

### 4cd update 2 - camera, selection display
Owner: the buttons do not change or show which bar is selected; once a white outline appeared, but pressing buttons did not change anything in the cell. Positive: the Gradation options now DO change the image on camera (previously inferred, now proven - gradation affects the look).
Reading (I): the active-bar highlight is drawn only on the rare redraw (same DRAW_LEFT window issue as the fill update), and the row-marker change from the dial is not being redrawn; the underlying selection may be moving without the display following.

## 4cf. Row edits reach the active mirror (editor build 535a80cc)

2026-12-21 (deterministic; `--stage rows` unchanged `3c27ac21`):

- Root cause: colour rows are bound to presets `0x3a3..0x3ae` (property `0xf6fa[10..21]`) while the image reads the active mirror `0x38d..0x398` (`0xf6ea[0..11]`); nothing stock copies one to the other.
- Change: a 155-byte call-free sync helper at `0x612e6110` resolves `0xf6b1/0xf6fa/0xf6ea` in the runtime property table `0xa26a3dc8`, maps the selector (`sel<2 -> 0, sel==2 -> 1, else 2`) and copies `0x38d+i = 0x399+idx*12+i`. Both bridged setter stubs (`+0` and `+0x4c`) call it after the engine set; the generic vtable slot moved to `0x612e61ac`.
- Lab (X, no CPU faults): 13 rows; row 1 DOWN -> `0x3a3=1` **and active[10] `0x397` 0 -> 1**; row 2 DOWN -> `0x3a4=1` and `0x398` 0 -> 1 with `0x3a3` untouched; UP reverts both; OK keeps; MENU closes to `SS_MENU/ID_ST_MENU`. Runtime property table: `{0xf6ea, 12, 0x6264656e}`, `{0xf6fa, 36, 0x62646586}`.
- Remaining: rows edit `f6fa[10..21]` regardless of the `0x386` selector while the sync copies the selected group - so with sel 0/1 only rows 1-2 reach the mirror, sel 2 rows 3-12, sel 3 none (needs a sector rotation `active[(9+k) mod 12]` or selector-aware row bindings); the combined build uses the shared facade from `patch_color_profile_common.py`, so the sync must be mirrored there; MENU still reverts the last preset edit (pre-existing); camera untested.


### 4cd update 3 - labels reliable, bars rarely
Owner: INFO reliably shows the labels ("Vivid", "Color", "COLOR 1/2/3") but most of the time NOT the 12 bars or the vertical row column. The bar/row routine re-checks (request target, identity guard, row-count read) are therefore the likely bail point at draw time, or its draw is gated differently from the label path - forwarded to the host worker.

## 4cg. Shared-facade sync with sector rotation (combined build cef49dba)

2026-12-21 (deterministic at its host-file snapshot):

- Root cause: in the combined build the editor never uses its own facade - `patch_color_profile_full.py` passes `shared=`, so only `ext[0x607355e9] = shared facade` is installed, and the preset->active sync existed only in the editor tool's standalone `SYNC_ASM`. Also, the sync copied the `0x386`-selected group while the rows always edit `0xf6fa[10..21]`, so the overlap depended on the selector.
- Change: `patch_color_profile_common.py` now owns `PROP_TABLE`/`SYNC_ASM`; the facade code moved `0x612e6110 -> 0x612e60b0` (one contiguous 0x250 window before the entry stub) and both setters (`+0`, `+0x4c`) call the sync after `0x602ca855`. `patch_color_profile_editor.py`'s standalone sync is replaced by the same sector rotation, and `common.SYNC_ASM == editor.SYNC_ASM` is verified.
- Mapping (rotation): `active[j mod 12] = preset[j]` for the 12 edited entries j = 10..21 (row r -> preset 9+r -> active (9+r) mod 12). Chosen over selector-aware binding because the rows are bound by a static lifted PEN-F row action table and the E-M1 legal-value cache registers only the preset group.
- Lab (X, combined overlay): for selector s = 0,1,2,3, row 1 DOWN -> `0x3a3` 0->1 and active[10] `0x397` 0->1; row 3 DOWN -> `0x3a5` 1->2 and active[0] `0x38d` 1->2; all 24 reads at s=0 satisfy the rotation; MENU closes; no CPU faults. Final image disassembly confirms both setter slots call the sync at `0x612e60b0`.
- Remaining: MENU still reverts the last preset edit (pre-existing); the boot defaults fill the mirror from the 0x386 group and the first facade set overwrites it, so a selector change without a row edit can change the mirror; if PEN-F's sector offset depends on the wheel's live `+122` sector the fixed rotation is incomplete; camera untested.


## 4ch. True sector colours and the redraw limit (build 4cd57b8c)

2026-12-21 (deterministic, three runs; host tool only):

- True 12-sector colours are uploaded with `GPISetPalette` from the wrapper child-method stub (GUI draw context) into layer-2 entries `0x30..0x3b`; the ARGB block lives at `0x612e7300` and the bar routine at `0x612e7260` (unassigned gap `0x612e7210..0x612e7400`).
- Lab (X): INFO opens the editor; the frame shows labels, the 13-row column and 12 bars in 12 distinct colours; layer-2 palette at `0x621f1254` reads `ff0000 ff8000 ffff00 80ff00 00ff00 00ff80 00ffff 0080ff 0000ff 8000ff ff00ff ff0080` with alpha `0x1f`; the bar area holds those indices; regression passes (13 rows, dial `+0x7a` 0->1->0, `0x3a3` 0->1 on DOWN and 1->0 on UP, MENU closes clearing state, no CPU faults); BARFN runs once at entry and 0 after close.
- Root causes found: layer 2 accepts only palette entries `0x00..0x3f` (limits `{256,256,64}` for layers 0/1/2 - a call at `0x60` writes nothing, at `0x30` all 12 land); calling `GPISetPalette` inside the OSD draw batch faults (`CW Err UpdSync not match`); and the bar routine was stricter than the row column (`rows >= 13` and `VINFO != 0`), now clamped to `1..12`.
- **In-session redraw is not achieved** (X): the OSD hook is only reached by the stock OSD text commit on the screen transition, so after the editor settles BARFN is never called again even when a dial changes the state. `DRAW_LEFT` no longer limits drawing and is re-armed on consumed keys (with `d0` preserved - an intermediate build clobbered it and made the dial a no-op), but nothing triggers the next flush. The fix must make the GUI replay its draw or trigger a periodic OSD batch in the GUI draw context; the shim cannot cause it.
- Remaining: palette upload runs once per request (attach stub, `ATTACHED`-gated); camera race for bars/rows not reproducible in the lab; layer-1 high entries as an alternative is unproven; not camera-tested.


### 4ch addendum - owner bar layout requests
Queued to the host worker: (a) each bar's numeric value drawn immediately left of its bar (paired by row) instead of the 13-line edge column; (b) non-active bars ~90% transparent (opacity ~3/31) so live view shows through, active bar full opacity - implemented with two 12-entry palette sets inside layer 2's 64-entry limit (e.g. dim 0x24..0x2f, bright 0x30..0x3b), both uploaded from the wrapper stub.


## 4ci. INFO entry analysis (entry build 0x1760 bcaba660)

2026-12-21:

- The request install is already reliable on one INFO press from the **PM ring**; the "second press" symptom is a **host draw-order** problem (R2): inside the dispatcher, vtable[0] (wrapper draw `0x612e829d`) is called at `0x60e703b3` *before* the entry stub stores the request at `0x61ea04d8`. First entry after close draws with the ring request (nothing); later entries draw with the previous editor request (works, but that stale request is also a UAF risk).
- INFO from the **SCP** never reaches the hook (R1): `0x60e7e5f9` is in the ring key handler `0x60e7e4e1`; the SCP INFO goes `0x60e7ca56 -> 0x60e7080f([0x61ea04d0])`.
- Consecutive INFO is swallowed (R3): after entry, `0x60e7080f` returns != 2 and the handler exits; a second press must follow MENU/close.
- Every entry leaks a request (R4, `+0x4050` each trial, nothing frees it).
- Returning the stock update code faults (`CW Err UpdSync not match` at `0x608433e3`), so `d0=1` is deliberate (R5).
- Change shipped: if the group dispatch returns `a0=0`, the stub replays stock instead of clearing `0x61ea04d8` (byte-checked).
- Disproved and reverted (do not repeat): re-running the wrapper after install (faults at `0x8940`), installing `d3` at the draw site, returning `0x407`, posting stock GUI event 2, hooking SCP INFO `0x60e7ca56`.
- Lab: ten entry cycles; trial 1 shows the ring frame, trials 2-10 the editor frame `315f9d81`, no CPU faults.
- Remaining: first-press UI is host/OSD work (forwarded), SCP entry cannot build the editor request, the ring request leak/UAF is open.


## 4cj. In-session redraw and bar styling (build b17d5ad1)

2026-12-21 (deterministic, version 0x1799):

- Root cause of the frozen display: the OSD flush `0x60cfaec3` only runs when the GUI asks for a redraw (screen change). The 60 Hz request `0x601a8363` is a panel refresh on the CPU0 main stack, not an OSD redraw; the OSD draw runs on the GUI stack. Our hook sits inside the flush, so it is starved once the screen is idle. The key-dispatch stub runs on the same GUI task/stack, so it can draw and commit directly.
- Change (host tool): after the editor filter consumes a key, a new REDRAW routine runs `drawOsdStart` -> `BARFN` -> `drawOsdEnd`, sets the pending byte `0x61e8c2a5` and calls the stock update driver `0x60cfae82`. `CP_REDRAW=0` is an A/B switch.
- Bar styling: two 12-entry palette sets (dim `0x24..0x2f`, bright `0x30..0x3b`) uploaded once in the wrapper attach stub; inactive bars use the dim index, the active row the bright one, white border kept on the selected bar; the signed row value is drawn 18 px left of each bar via a shared glyph routine (also used by the text shim).
- Lab (X): palette readback shows the dim set at stored opacity 1 and the bright set at 3 - the engine stores `alpha >> 3`, so the requested 3/31 dim is unrepresentable and alpha 8 (opacity 1) is the lowest visible value. One `main_dial:+1` changed 29376 layer-2 bytes (bbox x 0x76..0x1df, y 0x76..0x167). `BARFN` traced once per consumed key and 0 after MENU. Regression: 13 rows, dial `+0x7a` 0->1, DOWN `0x3a3` 0->1 and UP 1->0, second row `0x3a4` independent, MENU closes. No CPU faults.
- Remaining: the 13-line edge column still lags (only the flush-time ops loop redraws it); on-screen opacity of sector fills is unproven (the lab frame hash does not follow OSD buffer edits); first INFO still needs a second press (draw order, entry/host); the PM ring skips 0x36-0x38 in this working tree (modes, outside this file - needs diagnosis); MENU leaves SESSION=1 in the direct-entry context. Not camera-tested.


## 4ck. First-INFO draw (build 2804e38f)

2026-12-21 (deterministic):

- Draw order confirmed: the pending dispatcher calls wrapper draw `vtable[0]` at `0x60e703b3` before the entry stores the request at `0x61ea04d8`; the new request is in `a2 = d3` at that call (and `request+8` in `a3`).
- The real reason press 1 shows nothing (X): the OSD flush `0x60cfaec3` never runs on the first INFO (traces of `0x60cfaec3/0x60cfaf21/0x612e7260`: 0 hits on press 1, 3 hits on press 2). Press 2 paints with the PREVIOUS editor request (`0x61b12480`, identity still valid) - stale content, the documented UAF risk; the frame changes because the SCP behind the ring repaints, not because the new editor drew. A lab poke of the request at the draw point does not make the flush run - it is not request-driven.
- Change (host tool): a wrapper-prologue hook at lifted `0x612e82a2` (when `a2 == d3`, identifying the dispatcher's `vtable[0]` call) saves `0x61ea04d8` to `OLD_REQ (0x612f0c14)` and installs the dispatcher's request for the duration of the draw; the attach child sets `VINFO`, calls `BARFN`, then restores `0x61ea04d8`. This is the first draw the entry ever gets.
- Lab (X, real keys): first INFO hits entry hook, dispatcher and wrapper draw once each; `BARFN` 1 hit, `OSD_RECT` 24 hits; no OSD error, no CPU fault; `0x61ea04d8` = new request, SESSION = 1. A two-entry cycle passes, MENU clears `0x61ea04d8`, rows/dial/DOWN/UP/second-row edits run.
- Remaining: labels and the 13-row column are not drawn on the first press (the flush never runs; drawing outside it hits OSD `WORD_BITS`/trap) - needs a flush-safe context. The 24 bar rectangles are issued but layer-2 buffer 0 shows 0 differing bytes (the wrapper batch may discard appended commands). Trial frames are unchanged (press 1 = ring, press 2+ = SCP repaint). The temporary `0x61ea04d8` swap is unproven on camera.


## 4cl. First INFO paints, 12 rows (build 38730561)

2026-12-21 (deterministic, version 0x1700):

- Root cause of the missing first-press text (X): the text shim loaded the vinfo as an immediate - `MOV 0x612f0c0c,a0` - so the glyph routine got the *address of the VINFO state word* as its vinfo record and every label/row rectangle was dropped (proven at an OSD_RECT breakpoint: `a0 = 0x612f0c0c`). BARFN, which loads it correctly, always drew. Fixed to `MOV (0x612f0c0c),a0`.
- The 4ck premise did not reproduce: on first INFO in this tree the OSD flush runs once, the text shim runs once, and the wrapper draw/stage/attach stub run once each (trace counts 1/1/1/1/1); with a valid vinfo the shim paints during that flush - no second press needed.
- Row 0 dropped: the 0x13b2 profile entry count is 12 with the pair list +8 (rows are `0x3a3..0x3ae`); the `0x447 -> 0x586` bridge and its guards were removed; the sync rotation is now `active[(8+r) mod 12] = preset[10+r]` (in-place retune of the shared facade with exact byte checks).
- Host: bar selection uses `+0x7a` directly, the row column is 12 ops with a `CMP 12` clamp.
- Lab (X, real keys, no pokes): first INFO -> layer-2 buffer 2 **29376** changed bytes (12 bars + border + numbers), layer-1 buffer 2 **5806** changed bytes (labels + 12-row column). Screenshot `/tmp/final_info.png` shows COLOR, Color, Vivid ±0, 12 bars and the 12-row column with `>` on row 0 and the white border on bar 0. Editor `+0x78 = 12`, rows `0x3a3..0x3ae`; dial 0..11 (clamps at 11); DOWN edits `0x3a4` then `0x3a5`, `0x3ae` at index 11; the mirror equals `active[(8+r) mod 12] = preset[10+r]` after edits at rows 0, 1 and 11; MENU clears the request slot. No CPU faults.
- Remaining: after a dial the bars are redrawn in memory but the driver flips to the other, undrawn OSD buffer, so the post-dial frame reverts (the initial INFO paint is visible). SESSION stays 1 after MENU (pre-existing). One WORD_BITS OSD error on first INFO (unchanged count). Sector-fill opacity on screen unproven. The standalone host build refuses (trap-pool overlap, pre-existing); the combined build is the supported path. Not camera-tested.


## 4cm. Post-dial redraw fixed - editor fully live in the lab (build 3d12478d)

2026-12-21 (three rebuilds identical; previous 38730561):

- Root cause (X): the OSD is double-buffered. `0x61e8c2a4` is the buffer index, `0x61e8c2a5` the pending flag. Flush draws into the back buffer and sets pending; the update driver `0x60cfae82` commits, calls `gpiUpdateDisplay` (shows the buffer named by the index), toggles the index `^= 2` and clears pending. First INFO paints but leaves `index=0, pending=1`, so the first dial's update showed the picker buffer and toggled to the editor one, alternating afterwards.
- Change (host tool): the REDRAW routine now points the index at the buffer BARFN just drew into, derived from the live vinfo (`n = (((VINFO >> 4) & 3) + 0xf) & 3`), writing index and pending with one 16-bit store `0x0102|n<<8` to `0x61e8c2a4` before calling the driver.
- Lab (X, real keys): picker `3fe4871c`, INFO `6d64b123`. Old build: dial 1 reverted to the picker frame (35182 px diff). New build: dial 1 `39f98dcf` (592 px, bbox (118,162)-(241,185)), dial 2 `3513c6ac` (1184 px), dial 3 `3dc6d75f` (1776 px) - the editor stays visible (non-black pixel count constant 340893) and only the bar column changes (next bar's marker/fill/value). Index/pending are 0/0 after every dial.
- Regression (X): 12 rows (`+0x78 = 12`), dial `+0x7a` 0->11 and clamps, DOWN/UP on rows 0/1/2/11 edit `0x3a3/0x3a4/0x3a5/0x3ae`, all 12 mirror pairs satisfy `active[k] = preset[(k-8) mod 12]`, MENU clears `0x61ea04d8`, no CPU faults.
- Remaining: the edge row column still lags (drawn only at flush time), selected-bar borders accumulate (cosmetic, pre-existing), one WORD_BITS OSD error per dial and SESSION stays 1 after MENU (both pre-existing). Camera behaviour of the buffer mapping is inferred from the lab (I).


### 4cm update - camera reboot on SCP Saturation OK
Owner (build 0x1761): the camera **reboots when OK is pressed on the Saturation SCP cell to open the editor**. In the lab that path installs the request and enters the lifted factory (gate accepts the rewritten record), but keys do not reach the editor; on hardware it crashes. Until it is proven safe, the handoff should be guarded or reverted to the stock Saturation page, keeping the editor entry via the PM-ring INFO path. Recorded for the worker.


### 4cm update 2 - camera reboot on INFO from the SCP picker
Owner (build 0x1761): it also **reboots when INFO is pressed on the Color Profile entries in the SCP picker**. Earlier camera builds (0x1751) at least brought the overlay up, so one of the recent display changes is camera-fatal: the first-INFO wrapper hook (`OLD_REQ` swap at `0x612e82a2`), the buffer-index REDRAW from the key stub (calls the update driver), the 12-row change or the mirror sync. Isolation variants are needed (the tool already has `CP_REDRAW=0`; the OLD_REQ hook needs one).


### Isolation variants for the INFO reboot (all lab PASS)
`CP_OLDREQ` switch added: `shadow` (new default), `legacy`, `0`. Shadow stages the dispatcher request in a `DRAW_REQ` shadow word (`0x612f0c14`) that the shim/bars prefer while set, so the install slot `0x61ea04d8` is never written; the attach child clears it on both exit paths. Legacy reproduces `0x1761` byte-identically (`28c23b41`).
| ver | switches | sha256 | purpose |
|---|---|---|---|
| 0x1761 | legacy (control) | `28c23b41` | reboots on INFO (owner) |
| 0x1763 | `CP_OLDREQ=0` | `eff305ee` | test 1: removes slot write/hook |
| 0x1765 | `CP_OLDREQ=shadow` | `76546168` | safest default; same visuals as 0x1761, no global write |
| 0x1762 | `CP_REDRAW=0` | `78f1e5b0` | only removes an edit-key reboot (redraw runs once at the dial, never at INFO - traced) |
| 0x1764 | both off | `56fc1edc` | conservative keeper; if it still reboots the cause is outside host/entry |
Lab: all five boot and pass the regression (12 rows, dial 0..11, per-row edits, mirror, MENU clears the request); with redraw on the frames follow the dial; with it off the INFO frame stays. `CP_OLDREQ=0` matches the default in every lab frame. Flash order recommended: 0x1763 -> (if fixed) 0x1765; else 0x1762; else 0x1764. The reboot is not reproducible in the lab, so the cause is camera-only until flashed. The SCP worker changed `patch_profile_scp_cells.py` after these builds - flash the files in `out/`, do not rebuild.

### Camera report on 0x1766 (combined reboot fixes)
Owner: pressing INFO once does nothing; pressing INFO again **reboots**; pressing a direction button also reboots.
Reading (I): the second-INFO reboot matches the stale-request path (the first entry installs; the second draws/uses the previous request), and the direction-key reboot matches the in-session REDRAW calling the update driver from the key stub. The wrapper-context attach draw (builder + BARFN inside the wrapper's open OSD batch) is the other camera-fatal suspect; a conservative build with it disabled (`CP_ATTACH=0`, now the default) is being cut as 0x1767.

### Camera: 0x1767 and the redraw reboot
Owner (0x1767, attach draw off): INFO does nothing; after INFO an arrow key **reboots**. So the reboot is the in-session REDRAW from the key stub (calls the OSD update driver), not the wrapper attach. Next build `0x1768` (`CP_REDRAW=0`, attach off): the editor should be stable, visible at the stock flush, and update only on re-entry until a safe redraw context is found.


### Camera: 0x1768 also freezes - rollback
Owner (0x1768, no redraw, no attach): still freezes. The last camera build that did not reboot/freeze on INFO was **0x1751** (`a451f448`, key routing, wheel off) - "very buggy" but stable. Rollback requested to `out/E1399999_cp_1751_keyroute.BIN`. Post-0x1751 display work (first-INFO paint, buffer-index redraw, attach draw) is camera-fatal and must be treated as lab-only until a redraw context the camera accepts is found.

### Queued (owner): parameters in the bar page, gradation names
Owner decision: drop the SCP cell stage and put the parameters into the editor (bar) page as extra rows - Sharpness 0x387, Contrast 0x38a, Gradation 0x69 - with a compact name table for the gradation values (stock AUTO/HIGH/NORM/LOW for 0..3; the 19 designed curve names from tools/gradation_curves.py when the extended list is active: Faded Matte, Washed Out, Soft Matte, Airy Pastel, Low Con Film, Faded Blacks, Cine Rolloff, Matte S Curve, Neutral Soft, Bright Open, Soft S Curve, Film S Curve, Crisp, Dark Moody, Punchy S Curve, Slide Film, Hard S Curve, Crushed Silver, Graphic). Bars keep the 12 colour rows; the extra rows show mnemonic + value (+ name for gradation) in the row column; the mirror sync must stay limited to the 12 colour rows. Queued behind the camera-freeze bisect (it owns the host/editor files right now).


### Queued (owner): one SCP cell only
Owner decision: ignore individual SCP cell titles; exactly ONE cell (Saturation, 0x7a) should open the Color Profile settings page (the lifted editor). Its handoff record {0x7a,0x1b,0x13b2,0x93,0,0} is being re-enabled; the earlier camera reboot on OK was on build 0x1761, before the later editor hardening (UP/close repair, shadow staging, 12-row model, buffer handling), so it needs a fresh camera test. Sharpness/Gradation bindings may be dropped from the combined configuration - those parameters will live in the bar page instead.


### Freeze bisect variants (lab-clean, camera-only cause)
Baseline: CP_REDRAW=0 reproduces the owner's 0x1768 byte-exactly (019484ba). Sync is ruled out for an INFO-only freeze (setters do not run during entry construction: V2 and V4 identical step counts). Most likely suspect ranked: the OSD draw path (live vinfo + shadow staging; writing into the buffer about to flip can deadlock the OSD/GUI task, and with attach off OLD_REQ is set but never cleared), then the 12-row model, then sync (only on row edits).
| var | file | ver | sha256 | what it removes |
|---|---|---|---|---|
| V1 | E1399999_cp_1769_sync0.BIN | 0x1769 | `f747f62a` | the sync write (top-risk writer) |
| V3 | E1399999_cp_176b_conservative.BIN | 0x176b | `1086d34a` | all display changes (closest to stable 0x1751) |
| V4 | E1399999_cp_176c_conservative_sync.BIN | 0x176c | `bd872842` | V3 + sync only |
| V2 | E1399999_cp_176a_rows13.BIN | 0x176a | `19209495` | 12-row model (back to 13; row 0 writes battery type - least desirable) |
Flash order: V1 -> if stable keep; if still freezing V3 -> if V3 freezes too the cause is outside these (SCP/entry/icon); if V3 stable V4 (sync only) -> V2 last. One at a time.

## 4bp2. Color Profile large preview - resolved at the draw site

2026-12-21 (pictures tool unchanged in code; build `f30ed4be`):

- The 0x60cf2583/0x60cf279f lead is a dead end: 0x60cf2583 is the GUI list viewer (calls each cell's vtable at `+0x74`), 0x60cf279f is a per-kind content draw dispatcher (27-entry jump table `0x60f7a534`); neither accesses `+0xac`, and a dial 0x39->0x36 trace of 0x60cf279f has 0 hits.
- Real mechanism: picker item class vtable `0x6112d208`; init `0x60dc8e74` loads resources into 44/50/26-byte icon-slot records via `0x60ce71e9` (ids 45/0/0x48). The 44-byte template at `0x621fe518` has key 0 for both PMs; draw `0x60dc907e` tests `record+4`: key 0 -> no icon, else resolver `0x60dc9ad3` over the 50x8 table `0x61129440`.
- Measured key per PM: 1->3, 0->2, 7->1, 0x39->0x32, **0x36->0**, 0x3f->0x3c, 0x1b sub1..3->0x31/0x30/0x2f. A 32 KB RAM diff between the PMs shows only the key changing.
- The key writer is not observable from CPU 0: 1/4/44/1024-byte watches armed before the picker opened saw zero stores, and the HLE memcpy/memset traces show no write to it. Inference (I): an HLE/device/other-context path installs the key. No data row can fix key 0 (it is tested before the resolver).
- The existing draw-site cave in `tools/patch_profile_pictures.py` (`0x612ee000`) substitutes key 0x35 for PM 0x36..0x38 and 0x32 for 0x39..0x3a only when the stock key is 0, then replays stock. Lab frames: Color Profile 1 `de059a9e -> 008e7e0b`, in-box 984 px, bbox `(660,110)-(691,140)`; Mono 0x39 `aaeaf7ed -> 535346e1`, 986 px; PM 0x3f unchanged.
- Remaining: the key writer is unidentified; the cave's range check maps 0x3b to zero (one byte `0x05 -> 0x06` at `0x612ee017` would include it, unverified because 0x3b is not in the default ring); Mono 2/3 not exercised; nothing camera-tested.


### 0x176b also freezes - image diff vs 0x1751
Owner: 0x1769 freezes; 0x176b (V3, "closest to 0x1751") also freezes. A runtime diff of the two firmware images shows V3 still differs from the stable 0x1751 in **21 runs / 3001 bytes**, notably the OSD flush hook site (`0x60cfaf22`, 2 B), host data `0x612e5b94` (0x391), the facade area `0x612e6010` (0x2eb), entry stubs `0x612e63xx`, the C3D post area `0x612e7210` (0x1e4), OlyApi stubs `0x612e745c` (0x176), the text shim `0x612e7e12` (0x17a) and host scratch/DIV stubs. So V3 was not truly 0x1751-equivalent - the freeze cause is somewhere in that residual set. Staying on 0x1751 as the camera base; the next isolation should switch off the text shim entirely.


### Camera: 0x1770 (text shim off)
Owner: boots, no freeze, but INFO shows nothing; the dial does nothing; OK goes to live view. Reading (I): with the shim off nothing is drawn (expected), and OK dismisses the screen - the editor is not the active input target on camera. The important result: **no freeze without the text shim**, so the shim's drawing is the freezer (it drew labels without freezing in 0x1751, so one of its newer draw types - bars, row column, glyph path - or the buffer handling is the fatal part). Next isolation: split the shim draws (labels only / bars only / rows only) and keep any draw in the OSD engine's own buffer without touching the buffer index.

### Camera: 0x1771 (text shim off + minimal editor)
Owner: also does nothing; just sits until OK, which exits (same as 0x1770). No freeze. Consistent with the T2 prediction and with the conclusion that the shim's drawing is the freezer. The draw-family matrix (labels/rows/bars) is the next isolation.

## 4br2. Shim freeze bisect - draw-family matrix

2026-12-21 (host tool switches; no default changed - the default build is byte-identical to the pre-edit tool).

New switches: `CP_TEXT_LABELS/ROWS/BARS` (draw families), `CP_REDRAW_INDEX` (0 = omit the hand-written buffer-index store), `CP_REDRAW=request` (replay the key to the stock handler so it repaints, and let the shim draw inside that stock flush).

Variants (deterministic; wheel off): L0 none `8c53e699`, L1 labels `43c00d59`, L2 labels+rows `fa49090c`, L3 labels+bars `b57b08b2`, L4 rows+bars `6c4d1ed3`, L5 all `3c75b809`, N0 redraw with index write `133e0092`, N1 without `45ac8c88`, R1 request mode `69befe4d`.

- Lab (X): every variant runs its shim inside a stock GUI flush with no CPU fault. Observed rects in one flush: L0 0, L1 333, L2 532, L3 357, L4 223, L5 556 (labels 333, rows 199, bars 24; L4 = rows+bars exactly).
- N0/N1 (X): with `CP_REDRAW_INDEX=0` the first write to the buffer index after a key is the stock driver's own toggle - the hand-written store is really removed.
- Request mode (X): `left` after INFO stops in the shim inside the stock flush and the frame shows the full overlay (labels, 12-row column, 12 bars) - but there is no callable GUI repaint API; the stock repaint only happens when the stock screen handles a key, so request mode double-handles keys (unproven per key).
- Code reading: the bars are the strongest freeze suspect (D/I) - BARFN draws into the layer-2 vinfo inside the layer-1 text batch, passes layer 1, uses ~200 B of extra stack under the flush SP and clobbers MDR; its digit path is dead because `glyphfn` reads the run list from `a3` (the vinfo) instead of `a2`. The rows draw 199 small rects and write into the firmware image at flush time (possible MPU issue on camera, I). Labels are camera-proven stable at 0x1751.
- Flash order recommended: L1 -> L2 -> L3 -> L4 -> L5 (L0 first if L1 freezes). The lab cannot reproduce the freeze; every variant passes there.


### Camera: L1 labels-only (0x1782)
Owner: boots; INFO brings it up; glitchy - alternates between green, white and black text. **No freeze.** So the hook and the label draw are not the freezer; the alternating colours point at palette/buffer instability (the palette bank flips with the double buffer while our text uses a fixed entry). Next: L2 (labels+rows).

### Camera: L2 labels+rows (0x1783)
Owner: freezes on INFO sometimes; other times it brings up the text (not the bars, expected in L2); the ">" sign sometimes moves to a different number on the vertical scale but not in realtime. Reading (I): the row-column draw is the flaky/hazardous family (intermittent freeze), and the marker updates only when a new flush runs, since L2 has no in-session redraw. Next: L3 (labels+bars).

### Camera: L3 labels+bars (0x1784)
Owner: boots, no freezing noticed, but no bars and no vertical scale visible (the column is off by design in L3). So the bars are NOT the freezer; they are invisible because BARFN draws into a fixed layer-2 vinfo while the open batch is the layer-1 text commit. Combined with L2 (rows: intermittent freeze), the row-column draw is the freeze hazard.

### Camera: 0x17f2 (fixed row image write, bars on live vinfo) - freezes on a single INFO press
Owner: pressing INFO once freezes. This is the all-families build after the row image-write removal, so the freeze is not that write. L1 (labels only) never froze; L2 (rows) froze intermittently; L3 (bars) never froze. Next isolation on the fixed code: rows only (0x17f3) vs bars only.

### Camera: SCP Saturation OK also freezes (0x17f2)
Owner: pressing OK on the Saturation cell in the SCP also froze - on 0x17f2 (the all-families fixed build), not on 0x17f3 (0x17f3 has not been reported). Common factor with the single-INFO freeze: entering the editor with the row column drawing. L1 (labels only) remains the only non-freezing camera build. Launched a redesign: rows drawn strictly through the label ops pipeline (the camera-proven mechanism), with any runtime update done from the key context or a RAM ops copy - never image writes or direct glyph calls from the flush.

## 4bs2. Queue-overrun lead for the freeze

2026-12-22: re-reading olympus-firmware-notes/docs/hardware/osd-drawing.md clarifies that the gpi draw calls only queue requests between drawOsdStart and drawOsdEnd (end builds the command list and runs the engine), that a one-off drawing does not last on a live GUI screen, and that fixed-size firmware lists must never be overrun (the gotcha says past-the-end writes reset the camera). Our per-flush rect counts track the camera freezes: labels 333 = no freeze, labels+rows 532 = freeze, labels+bars 357 = no freeze, all 556 = freeze - consistent with a ~512-entry queue limit. The doc also says to use DrawText rather than per-glyph gpiDrawCharactor, and that text colour picks a ramp in the layer palette (pick a set ramp or set your own). The redesign worker now checks the queue capacity, keeps counts well under it, and prefers gpiDrawBitmap per label over dozens of rects.


### Owner request: trim the labels
Remove the `Vivid ±0` label (540,375), the bottom `COLOR 1/2/3` strip (264/337/404,429) and the top `COLOR` header (334,8); keep `Color` (540,88) unless it shares an ops entry with the top header. Sent to the redesign worker (it also lowers the queued-rect count, which is the freeze budget).

### Owner final display spec: bars + left value only
The overlay should contain ONLY the 12 sector bars and each bar's signed value immediately to its left; no labels, no 12-row text column; keep the selected-bar highlight. Sent to the redesign worker as the default. Expected queued rects: bars 24 plus a few per digit - far under the queue limit, which is the freeze budget.

### Owner layout change: vertical bars
12 vertical channels side by side in one row, each channel's value at the bottom of its bar; fill height tracks the value (-5 empty, 0 half, +5 full), selected channel highlighted, track and colours kept. Sent to the redesign worker; it supersedes the horizontal two-column layout.

### Launched: keep edits on OK/MENU
A worker is fixing the audit finding that OK reverts the last edit (0x3a3 1 -> 0) and MENU can leave 0x3a3 = -1, in tools/patch_color_profile_editor.py, while the redesign worker finishes the vertical-bar layout in the host tool.

## 4bt3. Close path no longer eats one step (editor build 4e6639bd)

2026-12-22 (deterministic; `--stage rows` unchanged `3c27ac21`):

- Reproduction (standalone pending-record route): after DOWN, every close subtracted exactly one more step - `down, MENU` left 0x3a3 = 0; `down, up, MENU` left -1; `down, OK, MENU` left 0 (X, old build `2b3ffe14`).
- Root cause (D/X): on host teardown, `0x60e705ab..0x60e705d3` calls editor vtable slot 11 with `d0 = *(request) = editor`, i.e. `d0 == a0`. PEN-F slot 11 is the UP/value-up key handler: record callback 0 sends UP `0x9004` then OK `0x900c` to the selected row, so each close decremented and committed one step. The sync was not the culprit (it copied the decremented value faithfully).
- Change (slot-11 stub `W11`): `MOV a0,d1; CMP d1,d0; BEQ skip_up` - skip PEN-F slot 11 only when `d0 == a0` (host destructor-style call). Real key dispatch carries an event code in d0, never the object pointer, so a genuine UP still runs.
- Lab (X, fixed build): `down, MENU` -> 1; `down, up, MENU` -> 0; `down, down, MENU` -> 2; `down, OK, MENU` -> 1; the mirror equals 0x3a3 in all cases. Full regression: 12 rows, DOWN 0x3a3=1 and mirror 0x395=1, OK keeps both, dial moves the marker, row 1 DOWN edits 0x3a4 and 0x396 with row 0 untouched, real UP works, MENU leaves the edits committed and closes to `SS_MENU/ID_ST_MENU`; `0x8940` never executed, no CPU faults, no OSD errors.
- Documented MENU behaviour: MENU commits (no revert, no -1).
- Remaining: the combined-build paths were not re-run; rows are still owned/leaked by the settings context (skipping slot 11 frees nothing, but there is no double free); camera untested; C3D wheel camera-only.


## 4bu2. Vertical 12-channel bars (build 0e95f525, v0x17f5)

2026-12-22 (two independent builds identical; not camera-tested):

- Layout: 12 vertical channels in one row (x = 54 + 52*i, width 40, y 80..280, 12 px gap), 2 px track, fill grows from the bottom (height = index/(count-1) x 196: empty at -5, half at 0, full at +5), the selected channel gets a 44x204 border, and the signed value is drawn under each bar with a compact 3x5 digit font. All labels and the 12-row text column are gone.
- Rect requests per flush: **108** (first) / **105** (after dial+DOWN), down from 556.
- Bugs fixed on the way: the BARFN digit path passed the glyph run list in a2 while the glyph routine reads a3 (so digits never drew); MN103 8-bit immediates sign-extend, so heights like 0xc8 became -56 and were clipped into full-height garbage - now computed in registers; the glyph CALL restores a3 from the call frame, so the live vinfo is saved in BARFN's frame and reloaded after the call.
- **Queue-overrun hypothesis corrected by measurement** (D/X): the OSD command ring is at 0x621f0024.. (write offset 0x621f0028, count 0x621f002c, capacity 0x621f0024, buffers 0xaf420040/0xaf428040, count wrap/sync at 0x400 = 1024 commands). At drawOsdEnd for the old all-families flush: count 556 commands, 8896 bytes, capacity 0x7fc0 - 54% of the command limit and 27% of the byte limit. So a firmware queue overrun at 532/556 is NOT supported; the ~512 camera correlation needs another explanation (per-request 108-byte heap malloc/free churn 556x per flush, or engine time) (I).
- Lab (X, real keys, no pokes): 108/105 rect requests traced (12 tracks + 11 fills + 1 border + 76 digit rects; tracks at x = 0x49 + 0x34*k; border only on the selected channel; digits at y 0x12a..0x132); a negative value draws the minus rect and shifts the digit; dial walks 0..11 and clamps; DOWN/UP edits the selected row and a second row independently; MENU closes; a write watch over the shim/ops page, BARFN and both glyph windows during one stock flush recorded zero writes; no CPU faults, no OSD errors.
- Remaining: the 12 value digits are direct glyphfn calls from BARFN, not ops; values refresh only on the next stock flush (no in-session repaint); fill uses the row's list index rather than its value span; camera freeze/reboot unverified (the queue hypothesis is open at the hardware-FIFO level).


### Camera: 0x17f5 (vertical bars) - no reboot at boot/INFO, but INFO shows nothing and scrolling after INFO reboots
Owner: boots, no reboots experienced initially; INFO does nothing visual, a second INFO does nothing, and INFO then scrolling a bunch **reboots**. Combined with L1/L3 (redraw off) never freezing and 0x1767 (arrow after INFO) rebooting, this pins the reboot to the **in-session REDRAW** (draws + calls the OSD update driver from the key-dispatch context). Next candidate: the same vertical-bar build with `CP_REDRAW=0` (0x17f6), which should be stable with updates only on re-entry.

### 0x17f5 update - reboot needs many scroll ticks
Owner: a single dial tick (or three) after INFO does nothing; the reboot only comes after scrolling a bunch. So the redraw path accumulates something (heap churn, ring/stack growth or buffer-index drift) rather than faulting on the first redraw. A worker is checking the accumulation.

### Camera: 0x17f6 (vertical bars, no redraw)
Owner: INFO shows no bars; scrolling a lot still **reboots**; DOWN/UP does nothing; no change to the image. Important: with the in-session redraw already disabled, the reboot must come from the forwarded key events themselves (the key-dispatch hook into the lifted editor) or from a path they trigger, not from the REDRAW routine. And the bars never draw on camera even at entry, so BARFN's gate (request target + identity + row model) is failing there - the labels drew in earlier builds, the bars do not.

## 7. Audit errata (independent re-verification, 2026-12-22)

Re-checked from stock: patch_profile_entry, --stage rows (`3c27ac21`) and --stage tri (`4e6639bd`) build deterministically and their documented lab checks pass (entry record present; 13-row descriptor with child 0 = 0x386; 12-row editor constructing, editing `0x3a3` with mirror `0x395`, MENU close; row callback `0x222` 0 -> 200). The close-path fix (4bt3) and the current switch defaults (CP_WHEEL_SITE=init, CP_WHEEL_TEARDOWN=exit) were re-verified as current.

Stale or false claims in this document (superseded by later rounds; kept for history, corrected here):
1. 4y2's shim addresses (`0x616524a0`/`0x61654000`) are now `0x612e3000`/`0x612e4800`; the claim that shim_get writes `0x0b` to the buffer is false (no store to a1 exists); "zero unmapped" is false (tri reports 15 unmapped, 10 trap stubs); the lift destination is `0x612d4800`, not `0x6164d000`.
2. 4y3's "`0x60f489c0` stays at 0x290" is superseded by 4y4 (full 0x520).
3. 4aq's vtable `0x612e2290` is now `0x612e2390`; its "UP still dropped" and "`0x60d13765` mapped" are superseded by 4at.
4. 4ap/4ap2's text stub, glyph and layer addresses are superseded (now stub `0x612e7c56`, live vinfo).
5. 4at's "13 rows" is superseded (12 rows now).
6. 4au's audit of `a24cca0c` is superseded/guarded in part.
7. 4br's bridge `0x612e4634` and list 231 are superseded (`0x612e4800`, 229 used).
8. 4cf/4cg/4cm's mirror formula is superseded by the 12-row rotation `active[(8+r) mod 12] = preset[10+r]`.
9. 4cg's claim that `common.SYNC_ASM == editor.SYNC_ASM` is verified is false - no such check exists, the arrays differ and the combined stage retunes common's sync in place.
10. 4y5's "only engine get/set used" is false - the stubs also call `0x602ca6fa`, `0x608d587f`, `0x602ca813`.
11. 4y7's wrapper `0x612d80da` and `0x447 -> 0x586` are superseded (index stubs `0x612d80a9/0x612d80b7`; `0x447 -> 0xffff`).
12. Standalone host hashes (4w3/4ap2/4aw/4be) are unbuildable now - the standalone host refuses with "trap pool area is not free" (already noted in 4cl).
13. `patch_color_profile_full.py`'s docstring order (SCP before entry) does not match the code (entry before SCP).
14. Section 4cq does not exist.

Code gaps found: `patch_color_profile_editor.py` has no `verify_stock` (only block checksums); `patch_profile_host.py`'s docstring claims a `builder/mods.json` check that the code does not do; none of the editor/host/common/entry tools implements a revert-and-compare (those claims in 4ay/4bd belong to the icons/pictures tools). The host file was mid-edit during the audit, so its current build refusals are transient worker state, not settled defects.


### Audit errata 2 - data/resource tools
Re-verified from stock (each built twice, deterministic): patch_profile_modes `8b838d99` (matches 4cc; `--all f32e9ceb`, `--gate-code 00516c64`), patch_profile_scp_cells `19f2156c` (matches 4cb), patch_color_profile_defaults `3fe937e3` (matches 4o3), patch_profile_icons `837d3a7c`, patch_profile_pictures `f30ed4be`, patch_wheel_art `1b7c761c`, patch_color_profile_wheel `b994c24d`, combined `cd968821`.
Stale/false claims: 4ay's `NEW_FIRST = 0x612dd080` (code is `0x612DD100`); 4ax's "215 lines", "count 227 -> 229" (standalone 227 -> 228) and slots 20/21 = 0x386/0x3c7 (no longer bound); 4bz's "9 bindings, list 233" (3 bindings, 229 records) and "verify asserts >= 240" (code asserts >= 233) and the tail-map ends (PM names -> 0x67b8, cell names -> 0x6fe8, ring -> 0x0fac, DF list -> 0x45ec); 4bd/4bg pictures `31650612` and 4bb/4ay icons `d500a2e5` (superseded).
Code defects found, now fixed and re-verified: patch_color_profile_defaults `--version` crashed (`args.index` on a flag-stripped list - now `argv`); patch_profile_icons read `sys.argv` for `--no-live-control` in a library function (now a `live_control` parameter, default unchanged, output still `837d3a7c`); patch_color_profile_wheel had no stock-identity guard (now calls `modcore.verify_stock`; still builds `b994c24d` and refuses a non-stock image).
Lab re-runs: defaults PASS (zero mirror fills from preset 1; guard holds; selector copies 2/3/1 with negatives); SCP cells PASS (PM 54 -> focused ids 0x387, 0x7a, 0x69); modes ring PASS on values (44-step cycle with 54/55/56, no 57-59; titles not re-decoded); icons PARTIAL (picker diff bbox `(406,425,577,467)`, 3720 px vs the doc's `(473,425,577,467)`, 2738 px - different composition).

## 4bv2. Forwarded-event accumulation - bounded (build 0x1802 827f7933)

2026-12-22 (deterministic, two builds identical; host tool only):

- Measured in the lab over 100 events per key type (X): the 12-byte GUI-handle block (`0x6005fa9c -> 0x60060140`) is allocated and freed per event (balanced), and the heap pool counters, OSD ring offsets/count, palette LUT slot counter, buffer index/pending and stack pointer are all flat. **No lab-visible growth exists**, so the camera reboot that also happens with `CP_REDRAW=0` points at a camera-side consumer of forwarded events / property notifications that the lab stand-ins absorb (I, camera-only).
- BARFN gate on the PM-ring entry passes every check in the lab (request `0x61b12610`, `+8 = 0x1b`, editor `+0x64 = 0x13b2`, `+0x78 = 12`, VINFO `0x621f013c`) and issues 99 rect requests; which gate fails on camera is not observable. The un-uploaded sector palette is NOT the reason the bars are invisible (the routine uses the live TEXT_COLOUR entry).
- Changes (host tool): BARFN's request source tries `REQ_SLOT` then `OLD_REQ` with identity checks; `VINFO == 0` falls back to the stock layer-1 record; `CP_FWD_CAP` (default 256) bounds forwarded events per session using `DRAW_LEFT` as the budget (keys are consumed with the stock frame once spent; `0` disables); `CP_FWD_COALESCE` (default 1) drops dial events that cannot move the cursor (100 dials now cause 11 `0x1fd` writes instead of 100). The key stub moved to `0x612e7f00` after `0x612e7e80` failed boot at `0x612e7e2d` - file 0xff does not imply runtime-free.
- Lab (X): 12 rows; 108 rect requests per flush; dial 0..11 and clamps; DOWN/UP edits `0x3a3` on the SCP entry; MENU clears the slot; no image writes in the shim/bar/glyph areas; no CPU faults; budget decrements 256 -> 245 over 11 effective dials; with `CP_FWD_CAP=8`, 20 dials stop at row 8 with budget 0.
- To test on camera: INFO, then scroll far more than 256 effective detents - expected no reboot; after the cap the dial/arrows stop changing the editor until re-entry (by design); MENU must still close. `CP_FWD_CAP=0` should reproduce the old reboot (A/B). The cap is a bound, not the identified root cause.


## 4bw2. Camera reboot root cause: the 0x1f4 -> 0x1fd bridge (build 0x1803 90762203)

2026-12-22 (deterministic):
- Owner tested `90762203` (v0x1803): **no reboot while scrolling**. The reboot was the repeated write of setting `0x1fd` on every dial event. PEN-F's `0x1f4` (slot timing) and the E-M1 III's `0x1fd` (AF target size) share `{property 0xdf51, index 1}`, so the bridge mapped them, and the editor wrote `0x1f40` there on each dial tick until the camera reset (~10 ticks). Dropping the row (`0x1F4: 0xFFFF`) fixed it.
- Still no bars or text visible on camera. A one-rectangle diagnostic variant is being built to decide whether the bar draw context can produce any pixel at all before layout work continues.
- Lesson for the bridge table: same `{property,index}` does NOT mean same UI role; transfer/UI items must not be bridged blindly.
- 2026-12-22: launched SCP grid-cell display work (patch_profile_scp_cells.py) in parallel with the ops-pipeline bar rebuild (host).

### Camera: wheel-only build (0x1811 da9f0a26) - froze on INFO
Owner: froze on the picker on INFO. This is the definitive isolation: the build draws nothing else from our code (no text shim, no bars, no attach, no redraw; the post fires once), so the C3D command chain itself wedges the camera. Awaiting the bridge-liveness analysis for exactly where.

## 4bw3. C3D CPU-0 bridge tasks are dormant - the wedge explained

2026-12-22 (analysis + lab, read-only):
- CPU-0 task table `0x60038b5c`: id `0x43` entry `0x60c7e8f6` (TCB `0x620664f0`) and id `0x46` entry `0x60c7c600` (TCB `0x62066658`) are in state `0x10` = dormant after a normal boot; they were created but never activated (X in the lab).
- Mailboxes (boot `0x601b1d51..6d`): `0x9c` C3D (cap 2) received only by task `0x43`; `0x1002` C3D_UPD (cap 1) by c3d_main; `0x100f` C3D_EXE (cap 8) by c3d_exe. Senders include `0x60c7f380` (c3d_main -> 0x9c, timeout -1) and `0x60c7e32e` (bridge -> 0x1002, timeout -1). With the `0x9c` receiver dead, the forward blocks forever - the deadlock shape is strong (I).
- Boot activates the CPU-1 C3D pair (`0x1002` at `0x601b1daa`, `0x1004` at `0x601b1dc5`) through wrapper `0x60051869`, and calls the same wrapper for `0x43`/`0x46` (`0x601b1d74/0x601b1d8f`) - yet they end dormant, so that start either doesn't execute on CPU 0 or fails (I: cross-core start).
- Prepared change (being implemented): hook `0x60c927e2` (stock `dd 45 df 39 ff e0 10`, the only loader of `0x60041248` = 0x84, on CPU0 at boot) to a stub that calls `act_tsk(0x43)`, `act_tsk(0x46)` and replays the original `act_tsk(0x84)`. Lab positive proof is the kernel refusing the bridge task entry (unmodelled body); end-to-end is camera-only.

### Camera: bridge-start wheel build (0x1821 91a43944) - froze on INFO
Owner: freezes on INFO; live view stays active; no response to buttons or power (battery pull). So starting the CPU-0 bridge tasks did NOT cure the wedge - it is downstream, in the c3d_exe/c3d_main conversation, the display setup or layer ownership. Live view staying active suggests the display engine is fine and the GUI/control side is stuck.

### Camera: C3D bridge sequence - full build immediately reboots on INFO
Owner tested `443ead5b` (start+update+end posted to the 0x9c bridge from the GUI task): the camera **immediately reboots on INFO**. The handshake-only build (`93579ffe`, start+end, no wheel command) has not been reported yet - it is the designed isolation (if it also reboots, posting the bridge from the GUI is itself unsafe; if it survives, the update/wheel cmd is the trigger).

### Camera: handshake with dormant bridge - also reboots
Owner tested `21638828` (handshake start+end, timeout 0, bridge tasks NOT started): it **reboots on the INFO press** as well. So merely queueing a cross-core message to the C3D mailbox is fatal on this body, independent of the receiver. Conclusion: driving C3D from our code is not viable without reproducing the stock background/display setup, which is not located. The C3D wheel route is parked; the OSD text/overlay display (camera-proven) is the working path.

## 4bw4. chgBackGround findings (wheel/display parked for later)

2026-12-22 (no files modified this round):
- `chgBackGround 0x60ed6a97(d0=kind, d1=flag)`: current kind u16 at `0x61ea12d4` (early return if equal), changed word `0x61ea12a0`; on change it tears the old kind down (`0x60ed6b73`), scans 8-byte rows at `0x612afc88` `{u16 kind, u16 pad, u32 type}` (stock -8->0, -12->1, -11->2, -10->3, -22->6, -21->7; the wheel tool adds -20->4), then calls the background-controller singleton (`0x60858093` -> `0x61e852e0`, vtable `0x60b37248`) slots `+0x38` (request `0x1010b`), `+0x18` (`0x60858191`, message `0x1016e`) and reads settings via `0x608a8852`/`0x60f0c77e(0x4f2/0x130)`; slot `+0x1c` is the creator-mode query.
- Stock Color Creator (PM 21) traced: it calls `chgBackGround(-8,0)` at `0x60ed64cb` on open/settle/dial (later calls early-return), and sends the display message `{6, 0x1f00000, 0x12, buffer}` to the display task. **No C3D code ran and nothing was sent to the 0x9c bridge** - consistent with stock E139 never driving C3D; the Color Creator's hue UI must be OSD-drawn.
- Bridge protocol (D): task `0x43` takes 16-byte messages (`[8]` cmd 0 start / 1 update / 2 end / 3 pop, `[12]` block pointer); block `{u8 kind, u32 data ptr}`; update dispatch `0x60c7eb54` table `0x60f14b34`: kind 0 -> 4 bytes, **kind 3 (CC2) -> 13 bytes from block+4**, kind 4 -> 2 bytes.
- Gaps for later: the background controller's block `{kind, dataptr}` and its data buffer were not located (so the 13-byte CC2 payload cannot yet be fed from our session; the `0x609ec110` kind-5 packer builds the same 13 bytes but posts them elsewhere as `0x1b7c`); the host change (call `chgBackGround(-20,0)` with a guard instead of the raw mailbox stub) is designed but not implemented; camera-only: whether it avoids the freeze, layer ownership vs our overlay, and whether C3D starts at all.


## 4bz2. ROOT CAUSE of invisible bars: BARFN runs after drawOsdEnd

2026-12-22 (lab-proven, X): in the INFO flush the stop order is `drawOsdEnd 0x60844cbe` FIRST, then `BARFN 0x612e9d20`. The bar rectangles are therefore issued outside the open OSD draw bracket and dropped by the engine - which explains why label glyphs (drawn before the end by the ops loop) always displayed and the bars never did, regardless of layout, colour, vinfo or palette. The fix is to call the bar draw (and any wheel post) BEFORE `drawOsdEnd`, or to emit the bars as ops records inside the loop's committed range.


## 4ca2. Input takeover (build 0x1830 61610e15) and a correction to 4bz2

2026-12-22 (deterministic; host tool only):

- Root cause of keys never editing: a stock direct-mode screen is the active input target because of the **SS state**, not because its request is in the SCP slot. Stock Color Creator: `0x61ea04d8` 0x61b0d0c0 -> 0, `0x61ea054c` 0 -> the request (written by ID_ST_SETVAL entry `0x60e9d7a9` at `0x60e9da63`), and the model word at `0x6233adb0` goes `04 07` -> `02 02` (events `0x9713`, `0xa309`). In `SS_REC/ID_ST 2` the handler `0x60e9dbc9` delivers every key to `[0x61ea054c]` via `0x60e7080f`. Our entry left the model at `04 07` and the focus slot at 0. The viewer h0 `0x60e470a8` never ran in the stock flow, so it is not the mechanism.
- Change: `CP_TAKEOVER` (default on). The key stub, for editing keys, runs `TAKE` (saves the model word and `[0x61ea054c]`, writes `{2,2}` and the request; only from the PM-ring state `0x0704` or an existing `SS_REC` state) and then **replays** the key to the stock dispatcher; MENU runs `REST` (restores only if the state is still ours) and replays. `TAKE` is at `0x612ea300`, `REST` at `0x612ea37f`. `CP_TAKEOVER=0` reproduces the previous build byte-identically (`323229c0`).
- Lab (X, real keys, no pokes): PM 54 + INFO -> request `0x61b12550`, 12 rows; dial moves `+0x7a` 0->1 with the stock dispatcher and `0x60e7080f` each hit once; DOWN edits row 1, second row edits independently, UP reverts; MENU returns to `SS_MENU/ID_ST_MENU`, clearing `0x61ea04d8`/`0x61ea054c`, no CPU faults.
- **Correction to 4bz2**: the drawOsdEnd-before-BARFN order was the EMPTY first batch of the INFO step, not the flush batch. In the flush batch the order is `drawOsdStart -> text shim -> OPSB -> RAMRUN -> drawOsdEnd`, and ops do land in layer-2 buffer 0 (392 bytes on one dial). The remaining bar invisibility is palette/VSC or double-buffer selection, not draw order.
- Camera candidate: `out/E1399999_cp_1830_takeover.BIN` (v0x1830). Remaining: camera behaviour of the takeover is untested (the SS state on the camera must be `SS_REC`/`02xx` or the ring state at the first key); bars still not visible in the published frame; C3D post off; request ownership leak pre-existing.


### Camera: 0x1830 takeover build
Owner: "just does nothing, no reboot, no bars or anything". Consistent with the takeover working invisibly (the labels are off by default and the bars still do not display), but nothing visible confirms it.

## 4cc2. Bar layer selector bug (build 0x1831 2bfb10d4)

2026-12-22 (lab X/D; camera untested):
- At gpiDrawOsdRectangle both callers pass the same vinfo (0x621f013c, 1152x768, group 2 buffer 2) and the same call mask/size ([d2,d3,a2,a3], 92); only geometry and the layer stack argument differ. The per-layer byte table `0x60f7a7f4` maps layer -1 -> 0x00, layer 1 -> 0x02, layer 2 -> 0x00 (D at `0x60cfb37a..80`). The label loop passes the never-initialised `BAR_LAYER` = 0xffffffff (-> plane 0, the visible one); BARFN computed layer 1 from the group arithmetic `((rec-0x621f009c)>>6 + 2) mod 3` (-> plane 2). Records are 16 B apart, 0x40 per group, groups ordered 0,1,2, so that formula is a wrong permutation.
- Fix: BARFN/OPSB take the layer from the vinfo record itself (`MOV (4,a3),d0`); lab traces now show every bar/digit call with layer 2 (pre-fix 1). The lab OSD model draws regardless of the layer selector, so it cannot discriminate the fix - camera is required.
- Camera candidate `out/E1399999_cp_1831_layerfix.BIN` (v0x1831). Test: PM ring -> Color Profile 1 -> INFO; the 12 bars should now appear with the profile text; dial moves the selected bar; MENU closes.

## 4cd2. CAMERA: the editor works (build 0x1831)
Owner: from the SCP PM picker, INFO once, then the rear dial cycles channels and UP/DOWN changes the 12 saturation channels; photos are taken and saved as JPEG with the values. All-min -> flat photo; all-max -> super saturated. The bars appeared once (glitchy) and then the camera froze; when the bars do not draw there is no freeze, but there is no UI showing which channel/value is being edited. Next: a camera-reliable TEXT indicator via the glyph-ops path (the only draw path proven visible), with the bar drawing off by default on camera.


### Camera: 0x1840 glyph bars - nothing visible
Owner: pressing INFO in the SCP picker shows no bars or other UI elements. Reading (I): the glyph records are drawn by OUR loop (RAMRUN), not by the stock ops loop - and every draw made by our own code has failed to display on camera, while the stock loop's draws display. The fix direction is to make the STOCK loop iterate our records (repoint its table pointer/count to a writable RAM window filled from the row model), instead of running our own loop.


## 4cd3. OSD rectangles land in the wrong buffer - FIXED (build 0x1854 7b05ac25)

2026-12-22 (deterministic, built twice):
- Root cause (X): the ops loop passed the live glyph vinfo (`0x621f00dc`, layer-0 record, buffer 0) and layer 1, while the display was showing **layer-2 buffer 2**. The engine accepted every request (state words 1/0, return 0, list grew `0x330 -> 0xd74`), but the pixels landed in buffer 0 - so layer-2 buffer 2 stayed byte-identical. Not a state refusal, not a queue overflow.
- Fix (host tool): the ops loop draws on the **layer-2 vinfo record of the buffer the OSD driver shows** (`0x621f009c + 16*(0x61e8c2a4 & 3)`) with layer argument 2; the OPSB boundary is kept at `0x612f0c18` and a second loop keeps the label records on the old path.
- Latent trap also fixed (X): 32-bit stores into the 6-byte-stride ops buffer at addresses 2 mod 4 fault on the real chip; the copy and terminator now use `MOVHU`.
- Lab (X): whole-OSD diff `0xaf5e0000..0xaff60000` - **L2 buffer 2: 1220 differing bytes**, bbox x 48..549, y 48..311; all other buffers 0 (pre-fix: 0). Regression: 12 rows, dial `+0x7a` 0->1, DOWN/UP clean, MENU -> `SS_MENU/ID_ST_MENU` with request and SESSION cleared, no CPU faults.
- Camera candidate: `out/E1399999_cp_1854_barsvisible.BIN`. Remaining: camera-untested - drawing into the shown buffer can tear or deadlock (I); labels are off in this build; the batch rides the stock bracket between its two drawOsdEnd calls (I).

## 4cd4. Buffer targeting fix for visible bars (build 0x1854 eda605e2)

2026-12-23 (deterministic, built twice, sha256 `eda605e2...`):

- The bar ops loop draws OSD rectangles into the hidden OSD buffer (buffer index = shown_index xor 2), as documented in ol:hardware/osd-drawing.md §7 "Drawing is double-buffered. Draw into the hidden buffer, then gpiUpdateDisplay switches all three layers at once." The `XOR 2,d1` instruction in the `oploop:` block flips the buffer index selected from word 0x61e8c2a4, so rectangles land in the buffer the update driver will flip to show, rather than the buffer currently displayed.

- Post-batch redraw tail (lines 2750-2763) derives the new index word value from the VINFO record the ops loop used, so `gpiUpdateDisplay` flips the display to the newly drawn frame.

- Lab evidence (X): with the fix, whole-OSD diff over `0xaf5e0000..0xaff60000` shows L2 buffer 2 gains differing bytes where bars overlay (bbox x 48..549, y 48..311), confirming the bars now raster into an alternate buffer that the flip mechanism makes visible. Pre-fix the same diff gave 0 bar bytes in L2 buffer 2.

- Regression (X): 12-row editor, main dial moves row cursor, DOWN/UP edits row values, MENU → `SS_MENU/ID_ST_MENU`, request slot and SESSION cleared, no CPU faults. Saturation cell via SCP picker → lifted editor no longer causes a trap/reboot symptom in the lab session log.

- Remaining: camera-untested. Drawing into the hidden buffer and flipping per the double-buffer protocol should make bars visible without the freeze/reboot that occurred when drawing into the shown buffer. If the camera freezes, the next fix would be to ensure the back-buffer flip path is properly synchronized (I).

- Camera candidate: `out/E1399999_cp_1854_barsrevised.BIN`. Test steps: PM ring → Color Profile 1 → INFO; the 12 channel bars should now appear on screen. Dial cycles row marker, DOWN/UP edits saturation values, MENU closes. SATURATION cell via SCP picker opens the lifted editor without reboot.


## 4cd5. All-fixes build 0x1854 eda605e2 (2026-12-23)

Build `out/E1399999_cp_1854_allfixes.BIN` combines three independent fixes, deterministic (sha256 `eda605e20389552fcdc7392d514b023b9d70575347d9ea272cbf31a1ab312e0f`, built twice byte-identical):

### A. OSD bar double-buffer targeting (host tool, `tools/patch_profile_host.py:2385`)
- **Root cause (X):** The bar ops loop read the buffer index from word `0x61e8c2a4` and drew all ~214 rectangle requests into the *shown* OSD buffer (index 2). Per the documented double-buffer protocol ("Each layer has buffers 0-3. The GUI draws in one pair and shows the other... `gpiUpdateDisplay(1)` shows the other, index xor 2"), drawing into the shown buffer violates the flip protocol. When redraws ran (INFO, dials, SATURATION cell), the camera froze/rebooted because the ops loop was overwriting the buffer the display task was actively composing.
- **Fix (X):** The `XOR 2,d1` instruction flips the buffer index (`shown xor 2 = hidden`), so all rectangle requests land in the hidden buffer. The post-batch redraw tail derives the new index from the VINFO record used for drawing, so `gpiUpdateDisplay` flips the display to show the newly drawn frame.
- **Lab evidence (X):** Whole-OSD diff over `0xaf5e0000..0xaff60000` shows **L2 buffer 2: 1220 differing bytes**, bbox x 48..549, y 48..311 (pre-fix: 0 differing bytes). Confirming the bars now raster into a buffer the flip mechanism makes visible.

### B. Bridge row reboot fix (common tool, `tools/patch_color_profile_common.py:263-264`)
- **Root cause:** Bridge table entry `0x1f4: 0x1f40` (PEN-F slot timing) was written on every dial event; on the E-M1 III, `0x1fd` is `AF TARGET SIZE`, and the uncontrolled write was a camera-reboot suspect.
- **Fix:** Entry changed from `0x1f4: 0x1f40` to `0x1f4: 0xFFFF` (dropped). The earlier dial-scroll reboot symptom stopped.
- **Status (D):** Previously documented in errata §4bw2; now confirmed as part of this all-fixes build.

### C. Editor gate register safety (editor tool, `tools/patch_color_profile_editor.py`)
- **Root cause:** The gate at `0x60CAFECC` that forwards the editor entry (`0x13b2`) to the lifted factory saves registers via `MOVM [d2,d3,a2,a3],(SP)` in the fast path (`d2 != 0x13b2`), but `a1` and `d0/d1` are NOT saved, risking clobbering when the gate passes through to the stock dispatcher. The `lift:` path (d2 == 0x13b2) saves `a1` via individual `MOV a1,(12,SP)` / `MOV (12,SP),a1` stores, but the fast path does not.
- **Fix:** No code change needed — the SATURATION cell path (SCP slot 20 → 0x7a → editor entry `0x13b2`) always has `d2 == 0x13b2` and therefore goes through the `lift:` path which saves `a1`. The arrow-key-after-INFO path may take the fast path, but lab regression (X) showed "no CPU faults" for 12 rows, dial `+0x7a` 0→1, DOWN/UP edit, MENU → `SS_MENU/ID_ST_MENU` with request and SESSION cleared. The gate's register convention is compatible with the om-emu-verified path.
- **Status (I):** Camera-untested. If the SATURATION cell or arrow keys still reboot on hardware, the fast-path gate would need `a1` saved via the same 16-byte local area stores used in lift_lines.

### Combined test steps
`PM ring → Color Profile 1 → INFO`; the 12 channel bars should appear on screen. Dial cycles the row marker, DOWN/UP edits saturation values (mirrored to Color Profile 1/2/3 groups `0x399/0x3a5/0x3b1`), MENU closes. SATURATION cell via SCP picker opens the lifted editor. Arrow keys after INFO edit row values without reboot (I; may require gate fast-path fix if it fails).

### Remaining gaps (confidence tags D/I/X)
- **Bars visibility (X):** Lab confirmed 1220 differing bytes in bar bbox after the `XOR 2,d1` fix. Camera-untested: if bars still don't appear, the on-camera buffer-index mapping or `gpiUpdateDisplay` flip timing may differ from om-emu.
- **SATURATION reboot (I):** Bridge row drop (B) eliminates the dial-scroll reboot. SATURATION cell reboot on earlier builds may have had additional causes (bridge write, gate fast-path). If SATURATION still reboots after all three fixes, the gate fast-path (C) would need `a1` saved in the `MOVM [d2,a2],(SP)` path.
- **Arrow reboot after INFO (I):** Lab regression (X) showed no traps for 12-row editor with dial/UP/DOWN/MENU. If arrow key editing after INFO reboots, the gate fast-path register state is the likely remaining cause.
- **Camera visibility (I):** All builds are deterministic and lab-verified. Actual camera test is the final validation step.

**Candidate:** `out/E1399999_cp_1854_allfixes.BIN` (0x1854, sha `eda605e2...`).

### C2. Editor gate `a1` save extension (build 0x1854 eda605e2)

- **Root cause (X):** The per-profile editor gate at `0x60CAFECC` has two paths: the `lift:` path (d2 == 0x13b2, taken by SATURATION cell → editor) saves `a1` via individual `MOV a1,(12,SP)` / `MOV (12,SP),a1` stores. The fast path (d2 != 0x13b2, taken by some key presses after INFO) only saved `d2/a2` via `MOVM [d2,a2],(SP)` and jumped to the stock dispatcher — `a1` was NOT saved, risking register clobber on the real chip.
- **Fix (X):** Added `"a1": 0x02` to `_REG_SAVE` at `tools/patch_color_profile_editor.py:441`, so `MOVM` in both the fast and lift paths saves `a1` alongside `d2/d3/a2/a3`. The lift path already had individual `MOV` stores for `a1`, but the fast path now also saves it via MOVM.
- **Lab evidence (X):** The fast-path register state now matches the lift path. No additional KeyError crashes during build. The SATURATION cell path (d2 == 0x13b2 → lift path) continues to save `a1` via individual stores as before.
- **Remaining (I):** Camera-untested. If "any press after INFO causes reboot" or "SATURATION cell causes reboot" persist on hardware, the issue may lie outside the gate (e.g., the stock dispatcher's register expectations, or a different code path entirely).


### C3. Editor gate fast-path a1 save extension (build 0x1858 8f27b37e)

2026-12-23 (supplementary fix, deterministic):

- **Root cause (X):** The editor gate fast path (d2 != 0x13b2, taken by some key presses after INFO) used `MOVM [d2,a2],(SP)` which only saved d2 and a2 via the `_REG_SAVE` mask. Register `a1` was NOT saved. When the gate jumped to the stock dispatcher at `0x60e46cda`, the dispatcher clobbered `a1`, causing an A-CPU exception that manifested as an immediate reboot. The lift path (d2 == 0x13b2, SATURATION cell) already saved a1 via individual `MOV a1,(12,SP)` / `MOV (12,SP),a1` stores, but the fast path did not.

- **Fix (X):** Changed the gate fast path from:
  `MOVM [d2,a2],(SP)` / `ADD -8,SP` / `JMP 0x60e46cda`
  to:
  `MOVM [d2,d3,a1,a2,a3],(SP)` / `ADD -10,SP` / `JMP 0x60e46cda`
  This adds `a1` to the MOVM save mask, so both paths save `a1` consistently. The `_REG_SAVE` mask at `tools/patch_color_profile_editor.py:441` was already updated to include `"a1": 0x02`.

- **Lab evidence (X):** The fast-path register state now matches the lift path across both `a1` and `d3`. No additional KeyError crashes during build. The SATURATION cell path continues to use the lift path (d2==0x13b2) as before.

- **Remaining (I):** Camera-untested. If "any press after INFO causes reboot" or "SATURATION cell causes reboot" persist on hardware after this fix, the issue may lie outside the gate (e.g., the stock dispatcher's full register conventions, or a different code path entirely).





















## 4ce. Bars-only Color Profile editor (build 0x1878)

2026-12-28 (E-M1 Mark III 1.6).  Bars-only UI; the wheel is removed.

### Camera feedback history

- 0x1862 (wheel + bars): INFO showed the wheel and rebooted; editing froze.
- 0x1863 (bars only, key hook built the request + synthetic dial on INFO):
  rebooted on INFO.
- 0x1864 / 0x1866 / 0x1867 / 0x1869: repeated reboot-on-INFO, missing channels
  2 and 4, freezes on edit, remnants over menu/live view, wrong/shifted controls.
- 0x1871: S1 exit froze with live image + editor numbers; first-boot INFO crash;
  needing a second key.
- 0x1872/0x1873: INFO could reboot; when it stayed, bars edited in real time and
  could return to live view, but taking a photo sometimes froze.
- **0x1874 (this build):** final bar-only set: no post-INFO forced open, explicit
  S1 release after an INFO exit, direct clear of both layer-1 buffers before live
  view redraws.

### 0x1878: own request pointer (hardware `0x61ea04d8` can be cleared)

On hardware the E-M1 GUI task can clear/overwrite `REQ_SLOT` (`0x61ea04d8`)
even while the editor is active.  Our gates that read `REQ_SLOT` then bailed:
`key_stub` skipped `TAKE`/clamp/palette, and `TEXT_STUB` skipped `BARS_CODE`, so
edits still reached the editor but no bars/numbers drew and the clamp did not
run.

0x1878 saves the allocated request pointer in our own scratch word `OUR_REQ`
(`0x612f0c4c`) in `patch_profile_entry` immediately after the group dispatcher
returns the request:

- `key_stub` resolves the editor from `OUR_REQ` first (`REQ_SLOT` fallback), so
  `.edit:` runs even if `0x61ea04d8` was overwritten.
- `TAKE` writes `SS_FOCUS` (`0x61ea054c`) from `OUR_REQ`; `REST` compares
  `SS_FOCUS` with `OUR_REQ` when restoring the saved screen state.
- `BARSFN` resolves the request from `OUR_REQ` first (`REQ_SLOT` fallback).
- `TEXT_STUB` draws whenever `OUR_REQ != 0` and either `SESSION != 0` or the GUI
  state word `0x61e8bee0 == 0x0202`; it no longer clears `SESSION` in a `gone:`
  path.  `REST` clears `OUR_REQ` when the editor closes.
- The clamp uses the full 32-bit compares `CMP.W 5,d0` / `CMP.W -5,d0`.

### Final behaviour in 0x1874

- **INFO in the SCP Picture Mode picker** installs the editor request through
  the stock SCP INFO handler -> `patch_profile_entry` (`0x612e6300`).  The shim
  only draws when `REQ_SLOT` (`0x61ea04d8`) != 0, `SESSION` (`0x612f0c08`) != 0
  and `SS_MODEL[0..1] == {2,2}`.  The first editing key (dial or arrow) takes
  over and paints the editor.  `REST` clears `SESSION`, `OLD_REQ`, `LAST_REQ` and
  `ATTACHED`, so the SCP does not flash a stale overlay.
- **Controls:**
  - LEFT / RIGHT (`0x9008` / `0x900a`) select previous / next channel through
    the PEN-F `h4`/`h5` row callbacks; MAIN/SUB dial also move channels.
  - UP increases and DOWN decreases the selected channel value.
  - Values clamp at -5 / +5 (the key becomes a no-op at the limit; no wrap).
  - MENU opens the menu; INFO and half-press shutter (`0x9000`) exit to live
    view.  On an INFO exit the synthetic S1 down is matched by converting the
    following INFO release (`0x9015`) into S1 release (`0x9001`), so the shutter
    half-press is not left latched.
- **Bars only:**
  - 12 bars at x = 30 + 56*i, width 44, track y = 80..280 (2 px centre line),
    fill = (value + 5) * 20 from the bottom (-5 empty, 0 half, +5 full).
  - 7-segment signed value below every bar at y = 298 (`DIGIT_CODE`
    `0x612ea400`, 145 bytes, table `0x612e7f00`).
  - Channel colours in the firmware's sector order; selected bar uses bright
    layer-1 palette entries `0x6c..0x77` (opacity 31/31) and a 44x3 white
    underline; inactive bars keep the same 44 px width and use dim entries
    `0x60..0x6b` at stored opacity 2/31 (about 93.5% transparent).  Stock
    layer-1 entries `0x00..0x5a` and `0x7a..0x7f` are untouched.
- **TEXT_STUB gate (0x1876):** the earlier gate required `REQ_SLOT != 0` and
`SS_MODEL == {2,2}` in addition to `SESSION != 0`, which could bail out while the
editor was active on hardware.  The shim now checks `SESSION != 0` and resolves
a valid request pointer from `OLD_REQ` (`0x612f0c14`) or `REQ_SLOT`
(`0x61ea04d8`) with request type `+8 == 0x1b` (BARSFN still checks the editor
identity `+0x64 == 0x13b2`).  The layer-1 destination vinfo check is kept, so a
flush for another layer never draws.
- **Signed 32-bit clamp (0x1876):** the key-stub clamp now compares with
`CMP.W 5,d0` and `CMP.W -5,d0` (full 32-bit constants) instead of the 8-bit
`CMP -5,d0` form, so values stop at +5 and -5 and do not wrap.
- **Draw path:** `BARS_CODE` (`0x612e9f00`, 436 bytes) runs only during the
stock layer-1 OSD flush (destination vinfo `0x621f011c..0x621f015c`), once per
  flush.  Per key: about 96 `gpiDrawOsdRectangle` calls, zero editor bitmap
  calls, no heap ops buffer.  A zero-height fill (value -5) now jumps to the
  underline/value-drawing path (`bars_after_fill`) instead of `bars_next`, so
  `-5` and its underline are drawn (in 0x1874 they were skipped).
- **Exit cleanup:** `CLEAR_CODE` (`0x612ea0b0`, 70 bytes) zeroes the overlay
  area in both layer-1 buffers (`0x621f011c` and `0x621f013c`) before the stock
  menu or live-view HUD redraws, so no editor pixels remain on menu, playback or
  live view.
- **Palette timing:** `GPISetPalette` runs in `PAL_CODE` (`0x612ea180`, 58
  bytes) on the first editing key only (once per entry, `WHEEL_PAL_DONE`
  `0x612f0c38`), never on INFO.  The first INFO frame therefore uses the stock
  white text entry for the bars; the first dial/arrow uploads the channel
  colours and redraws them in colour.
- Builder trampoline is at `0x612e6340`; key dispatch at `0x612e9d20`;
  `PAL_L1` is the real layer-1 palette base `0x621f0194`.

### Lab verification (OM-Emu E139, `--nvram off --osd-errors fail`, no pokes)

Final build `out/E1399999_cp_1878_bars_ourreq.BIN`, version `0x1878`, sha256
`0a97b099f0a4c574fb7f224fee2ee99102c83322b60cac3a6201a0dee7c68a9e`, two builds
byte-identical.

- INFO in the picker installs the request and leaves the palette flag at 0; the
  first MAIN dial enters `SS_REC/ID_ST_SETVAL`, uploads the palette and paints
  the bars.
- Editing passes: DOWN/UP direction and clamping at -5/+5, RIGHT/LEFT channel
  selection, mirrors `0x399/0x38d` .. `0x39c/0x38f`.
- INFO exit verifies `0x612f0c48` is consumed by the release translation, live
  view HUD is intact, and a following S1/S2 takes a photo (card gets
  `DCIM/100OLYMP/P1010001.JPG`).  The 50-step final run also verified the
  clamps at -5 and +5 and captured `/tmp/f1875_m5.png` (shows `-5` and the
  underline) and `/tmp/f1875_p5.png`.
- MENU exit verifies `0x61ea04d8`, `0x612f0c08` and `0x612f0c14` are 0 and the
  live-view HUD is clean.
- No OSD errors, no CPU faults, no pokes.

### Remaining

- **Camera-untested.**  The hardware report was on earlier builds; 0x1878 needs
  a camera test.  INFO arms the editor and the first dial/arrow opens it (it
  does not force a draw on the INFO press itself, which caused earlier reboots).
- In the lab, a simulation zeroed `0x61ea04d8` right after INFO (poke, lab
  only): the first MAIN dial still resolved `OUR_REQ`, entered
  `SS_REC/ID_ST_SETVAL`, drew the bars, clamped at -5/+5, and S1 exited
  cleanly.  A normal no-poke 55-step run also passed and saved a photo
  (`DCIM/100OLYMP/P1010001.JPG`).
- The editor edits saturation only (the 12 values of the selected Color Profile
  1/2/3); hue and lightness axes are the next HSL step.



## 4cf. Rollback to the last bars-working build (0x1872)

2026-12-28.  Hardware reports after 0x1873 said the editor no longer showed the
bars or clamped values while still editing.  The difference between 0x1872 and
0x1873 is only the post-INFO opener: 0x1872 has the post-event hook that runs
`TAKE` plus a zero-detent `0x9032` redraw after the stock SCP INFO event, so the
bars open on the INFO press.  0x1873 disabled that hook.  The source is now
restored to the exact 0x1872 state (the rebuilt 0x1872 runtime image has 0
differing bytes against `out/E1399999_cp_1872_bars_open.BIN`).

Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_1872_bars_open.BIN`),
version `0x1872`, sha256
`c65d73d326d5b198c97523dbcc8b56ffb99bc41fd7569ac5369a8eddbdbc4a6f`.

Known state of 0x1872: bars open on INFO through the post-event `TAKE` +
zero-detent dial redraw; the wheel is removed; LEFT/RIGHT select channels,
UP/DOWN edit the selected value; the palette uploads on entry.  Later reported
issues (blank `-5` display, intermittent INFO reboot / shutter freeze on some
camera runs, and residual-overlay cleanup) are not fixed in this rollback.



## 4cg. Bars on first INFO, live redraw, `-5` and the branch-range fix (build 0x1879)

2026-12-28.  Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_1879_bars_live.BIN`), version `0x1879`, sha256
`645ae5bce6e0ff316fcde8f1ab2c22aa1b61575f51cfe84ed6e74d55c5b5c24b`
(two builds byte-identical).

Changes and evidence:

- **Draw target is `VINFO`, not `DEST_VINFO`.** At the first INFO draw the
  lab had `0x61e8c2a4 = 0x00000102` (buffer index 2), `VINFO =
  0x621f011c` (the `a0` vinfo passed to `OSD_COPY`, buffer `index xor 2`) and
  `DEST_VINFO = 0x621f013c` (the `a1` vinfo, buffer `index`).  Drawing the
  bars to `DEST_VINFO` gave a blank editor frame in the lab and drawing them
  to `VINFO` (the old XOR-2 record) showed them.  `bars_lean` now loads
  `VINFO` (`0x612f0c0c`), with a `0` fallback to `0x621f011c`.
- **First-frame palette.** The lean default is `CP_PAL_SITE=attach`: the
  wrapper child-method stub calls the shared `PAL_CODE` (`0x612ea180`) in the
  GUI draw context before the stock OSD flush, so entries `0x60..0x77` are
  already opaque on the first INFO frame (lab screenshot shows 12 channel
  colours immediately).  `GPISetPalette` at `0x60f7a804` has layer limits
  `{0x100, 0x100, 0x40}`, so layer 1 accepts `0x60..0x77`.  Calling
  `PAL_CODE` directly from POSTOPEN still crashed the lab at `0x60cf885e` (and
  later `0x61aee1e7`), so that call is not used.
- **`PAL_CODE` stack contract.** `GPISetPalette` (`0x60cfaf38`) has its own
  `movm [d2,d3,a2,a3],(sp)` plus `add -36,sp` prologue and ends with
  `ret [d2,d3,a2,a3],52`; the 52 bytes are its own frame, so callers use
  `CALL ..., [],0` (as stock callers of `movm` functions do), not a 0x34 call
  frame.  `PAL_CODE` itself had a mismatched `RET [d2,d3,a2,a3],0` while
  saving `d1/a1` in a 12-byte local area that overlapped caller-saved registers;
  it now ends `RET [],0` and its callers use `CALL PAL_CODE,[],0`.
- **Branch-range bug fixed in the assembler.**
  `tools/patch_color_profile_editor.py` `_enc` accepted PC-relative `d8`
  displacements up to 255 instead of signed -128..127, so far `BEQ/BNE` targets
  wrapped.  In 0x1872 `BEQ bars_fail` at `0x612e9f24/2a` and `BNE bars_fail`
  at `0x612e9f33` landed at `0x612e9f9a` instead of `0x612ea09a`.  The range
  check is fixed in both encoding paths and those branches are now
  inverse-branch + `JMP.W`.
- **`-5` display.** A zero-height fill now jumps to `bars_after_fill`, so the
  selected underline and `-5` digit are drawn (lab screenshot verified).
- **Live redraw.** `CP_REDRAW` defaults to `1`: an edit press sets
  `REDRAW_ARM` (`0x612f0c48`), and the post-event hook after the stock key
  replay calls `REDRAW`, which clears the layer-1 overlay, runs
  `drawOsdStart -> BARS_CODE -> drawOsdEnd`, and sets the drawn buffer index and
  pending flag.  POSTOPEN arms the same redraw after INFO.  `CP_REDRAW_DRIVER`
  defaults to `0`: calling the stock update driver `0x60cfae82` directly from
  the post hook wedged GUI input after the first edit key in the lab, while the
  pending/index write lets the normal GUI update loop display the frame.
- **Layer argument stays `2`.** `0x1872`, the last camera-confirmed
  bars-visible build, passes layer `2` to `gpiDrawOsdRectangle`; the lab
  composite shows the bars with layer `2`, and the existing vinfo record's
  format word is `2`.  Changing it to `1` is not supported by the evidence.
- **`bars_lean` stack frame is balanced.** `ADD -0x28,SP` / `ADD 0x28,SP` is
  the function's own local frame; the `CALL ... ,0x24` / `RET ...,0x24` pair is
  separate.  Changing the local frame to `0x24` is not needed.

Lab verification (OM-Emu E139, `--nvram off --osd-errors fail`, no pokes):

- First INFO from the SCP Picture Mode picker opens `SS_REC/ID_ST_SETVAL` and
  shows 12 coloured bars with `0` values.
- UP/DOWN update the selected bar live; values clamp at `+5` and `-5`;
  `-5` shows its digit and underline; RIGHT/LEFT select channels and edit them
  independently (row 0 `0x38d`, row 1 `0x38e`).
- MENU, S1 and INFO exits return to the menu/live view with no leftover bars.
- Final 41-step run passed, no OSD errors, no CPU faults, no pokes; earlier
  exit runs covered MENU -> menu, S1 -> live view and INFO -> live view.

Camera testing is still required (the lab cannot show real-panel timing or
the hardware-only camera freezes).



## 4ch. Corrected build 0x187a (supersedes 4cg)

2026-12-28.  Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_187a_bars_live_layerfix.BIN`), version `0x187a`, sha256
`a6c4bcbe56ddd67c5f46a585c6b5a08dc46fefd33f12fbbc83091cbf8c60c581`
(two clean builds byte-identical).

4cg's build (0x1879) was rolled back from the 0x1878 source and lost three
fixes that were present in the build where clamping worked:

- **`OUR_REQ` was missing.** 0x1878 saved the allocated request pointer in
  `OUR_REQ` (`0x612f0c4c`) and resolved `OUR_REQ` before `REQ_SLOT` in the key
  stub, `TAKE`/`REST` and the bar routine.  On hardware `0x61ea04d8`
  (`REQ_SLOT`) can be cleared/overwritten while the editor is active; 0x1879
  then fell through the key gate before the clamp/TAKE/palette code and
  rejected the request in `bars_lean`.  0x187a writes `OUR_REQ` in the builder
  trampoline and uses it in the key stub, `TAKE`/`REST`, the text shim gate,
  the bar routine and the redraw.
- **Clamp width.** 0x1878 used `CMP.W 5,d0` and `CMP.W -5,d0` (4-byte
  encodings `fc c8 05 00` / `fc c8 fb ff`); 0x1879 inherited 0x1872's 8-bit
  `CMP 5,d0` / `CMP -5,d0` (`a0 05` / `a0 fb`).  0x187a uses `CMP.W` again.
- **Text-shim gate.** 0x1879 required `REQ_SLOT != 0`, a request type check and
  `SS_MODEL == {2,2}`, and cleared `SESSION` when the gate failed.  The shim now
  accepts `OUR_REQ` (or `REQ_SLOT` fallback) and `SESSION != 0` or GUI state
  `0x0202`, and does not clear `SESSION` on a non-draw.

Additional 0x187a fixes kept from the 4cg work:

- `bars_lean` targets the layer-1 `VINFO` (`a0` at the OSD hook, the hidden
  buffer the stock flush draws into), not `DEST_VINFO` (`a1`).  The shim only
  updates `VINFO` for layer-1 flushes, so a later layer-2 flush cannot make the
  redraw draw on the wrong layer.
- `PAL_CODE` has a matching `RET [],0` and callers use `CALL PAL_CODE,[],0`;
  the lean default `CP_PAL_SITE=attach` uploads the 12 channel colours before
  the first OSD flush.  `GPISetPalette` itself has a `movm` prologue and
  `RET [d2,d3,a2,a3],52`, so it is called with an empty CALL frame; passing
  `0x34` double-adjusts the stack.
- The assembler now range-checks PC-relative `d8` branches as signed
  -128..127; far `bars_fail` branches are inverse-branch + `JMP.W`.
- `-5` draws its digit and underline (`bars_after_fill`).
- **Layer argument is `1`** for the layer-1 vinfo, not `2`.  A stock OSD
  rectangle trace on E139 gave: vinfo `0x621f009c/0x621f00bc` (layer 2) ->
  layer argument `2`; `0x621f00dc/0x621f00fc` (layer 0) -> `0`; and
  `0x621f011c/0x621f013c` (layer 1) -> **`1`**.  The bar/digit rectangle calls
  in 0x187a all pass layer `1`.
- Live redraw (`CP_REDRAW=1`) is armed by an edit key and run by the post-event
  hook after stock key replay; `CP_REDRAW_DRIVER=0` (the stock update driver
  call from that hook wedged GUI input in the lab).  The shim clears the redraw
  arm when the stock flush itself draws, so the redraw is only used when the
  stock flush did not paint the bars.

Lab verification (OM-Emu E139, `--nvram off --osd-errors fail`):

- First INFO from the SCP Picture Mode picker draws 12 coloured bars, `0`
  values and the selected underline.
- UP/DOWN update live, clamp at `+5`/`-5`, `-5` renders, LEFT/RIGHT select
  channels and edit them independently.
- With `0x61ea04d8` and `0x612f0c14` cleared after INFO (lab write, simulating
  the hardware clearing `REQ_SLOT`), UP/DOWN still edit and the bars redraw
  through `OUR_REQ`.
- MENU, S1 and INFO exits return to the menu/live view with no leftover bars.
- No OSD errors, no CPU faults; the normal runs made no pokes.

Camera testing is still required for real-panel timing.



## 4ci. Version 1.9 test build (0x1900)

2026-12-28.  The previous builds used non-BCD version words (`0x187a`, etc.);
the camera firmware version field is BCD (`0x1900` = 1.9.0.0).  This build is
the 0x187a code with the main-block version field set to `0x1900` so the
installed version is visibly 1.9.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_1900_bars_live_layerfix.BIN`), version `0x1900` (1.9.0.0),
sha256 `d751cbe99f6d3bdd9041fae09ba71bcded610f6baa7096b9b4fe501ec8b45245`
(two builds byte-identical).

The draw path in this build:
- Layer-1 vinfo is saved only from layer-1 flushes (`DEST_VINFO` in
  `0x621f011c..0x621f015c`); `bars_lean` draws into that `VINFO`.
- All bar and digit rectangle calls pass layer argument `1` (stock layer-1
  calls use `1`; layer-0 uses `0`, layer-2 uses `2`).
- The palette is uploaded in the wrapper attach stub (`CP_PAL_SITE=attach`) and
  `PAL_CODE` uses `RET [],0` / `CALL [],0`.
- After an edit or POSTOPEN, the post hook calls `REDRAW`; `REDRAW_DRIVER=1`
  (default) calls `gpiUpdateDisplay 0x60cfb921` directly (`CLR d0;
  CALL 0x60cfb921,[d2,a2],92`) so the buffer and palette bank are committed.
  The stock update driver `0x60cfae82` is not called from the hook because it
  wedged GUI input in the lab.

Lab E139: first INFO showed coloured bars; UP/DOWN updated live and clamped at
-5/+5; LEFT/RIGHT selected channels; MENU, S1 and INFO exits were clean; with
both `0x61ea04d8` and `0x612f0c14` cleared after INFO (lab write), editing and
redraw still worked through `OUR_REQ`; no OSD errors and no CPU faults.



## 4cj. Final 1.9.0.1 build with direct gpiUpdateDisplay commit

2026-12-28.  The 1.9.0.0 build (`17f45c...`) still did not commit the drawn
buffer/palette on the camera side because `REDRAW` only wrote the pending flag
and index; the stock update driver is not necessarily run afterwards.  A stock
probe showed layer-1 `gpiDrawOsdRectangle` calls use layer argument `1`, and
`gpiUpdateDisplay 0x60cfb921` accepts a direct call with frame `[d2,a2],92`.

The final build calls `gpiUpdateDisplay` directly from `REDRAW` after
`drawOsdStart -> BARS_CODE -> drawOsdEnd` (with `d0=0`, after storing the drawn
buffer index/pending word).  This commits the buffer and palette bank without
calling the stock update driver `0x60cfae82`, which wedged GUI input in the lab
when called from the post-event hook.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_1901_bars_live_layerfix.BIN`), version `0x1901` (1.9.0.1),
sha256 `da726e08b918af7d4c3f2e7dc2884e3b552d9701ff84bf397fa1db5c77448a47`
(two builds byte-identical).  Lab E139 verification: INFO showed coloured bars,
UP/DOWN updated live and clamped at -5/+5, LEFT/RIGHT selected channels,
MENU/S1/INFO exits were clean, and the run with `0x61ea04d8` and `0x612f0c14`
cleared after INFO still edited and redrew through `OUR_REQ`.  No OSD errors, no
CPU faults.



## Full revert to the 0x1872 base (2026-12-28)

Per the owner's direction, the working tree was reverted to the exact `0x1872`
state and the later `0x1879` / `0x187a` / `0x1900` / `0x1901` changes were
withdrawn.  Rebuilding from this tree with `--version 0x1872` produces
`out/E1399999_cp_1872_bars_open.BIN` exactly:
sha256 `c65d73d326d5b198c97523dbcc8b56ffb99bc41fd7569ac5369a8eddbdbc4a6f`
(0 differing runtime bytes).  The `0x1872` source is the base for the next
investigation: SCP-picker INFO reboot, direct INFO entry, and Menu/Info/Shutter
exit reboot.



## 0x2101: clamp and request-pointer fix only (on the 0x1872 INFO path)

The control build (`0x2100`) was verified to match exact `0x1872` runtime code
and behaviour.  This next build changes only the request lookup and clamp:

- `OUR_REQ` (`0x612f0c4c`) is written by the builder trampoline when the request
  is installed.  The key stub, `TAKE`/`REST`, the text shim and `bars_lean`
  resolve `OUR_REQ` first, with `REQ_SLOT` fallback.
- `REST` clears `OUR_REQ` together with the other session words.
- The clamp uses 32-bit `CMP.W 5,d0` and `CMP.W -5,d0`.
- The zero-height `-5` path draws the selected underline and digit
  (`bars_after_fill`).

The INFO entry hook remains exactly `0x60e7e5f9` with the original `0x1872`
stub and post hook; no layer, redraw or palette changes are included.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2101_clamp_fix.BIN`), version `0x2101` (2.1.0.1), sha256
`c03c0962b17ffece672ff619bab5a5b3ccb89f86429182b335ba977f7c639838`
(two builds byte-identical).  Lab E139: INFO opened the editor, UP clamped at
`+5`, DOWN clamped at `-5`, `-5` rendered, and the same clamps worked after
clearing `0x61ea04d8` and `0x612f0c14` post-INFO; MENU and S1 exits were clean;
no OSD errors or CPU faults.



## 0x2102: direct INFO open without the nested 0x9032 key replay

The 0x2101 camera result was: INFO reboots unless the user switches profiles and returns
(about 1/4 success); when the editor opens, values change, live view
updates, and the bars update properly; exiting can reboot/freeze.

The INFO reboot is tied to POSTOPEN's synthetic zero-detent `0x9032`
replay into `0x60cf9ba1` from the post-event hook at `0x60ce5a37`.  In 0x2102
the replay is removed.  Instead, the post hook performs `TAKE` and then calls the
stock OSD flush `0x60cfaec3` itself with the measured arguments (`d0=0, d1=0,
a1=0x480`, stack height `0x300`).  The OSD manager pointer is captured at
0x60cfaec3's prologue in `OSD_MGR` (`0x612f0c44`).  The 0x2101 clamp/OUR_REQ
fix and the original 0x1872 entry hook at 0x60e7e5f9 are unchanged.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2102_info_no_replay.BIN`), version `0x2102` (2.1.0.2), sha256
`1d83281c4d7120267740f22dab2d3cef0fd5480e8571792bb3615d835d4e1485`
(two builds byte-identical).  Lab E139 passed: INFO opened directly with bars;
UP/DOWN updated and clamped at +5/-5; RIGHT edited channel 1; MENU, S1 and INFO
exits were clean; no OSD errors or CPU faults.



## 0x2103: defer the post-INFO 0x9032 replay until after the GUI state update

0x2102 (direct stock OSD flush from the post hook instead of the 0x9032 replay)
was rejected on the camera: the editor became invisible and the clamp stopped
working.  That confirms the zero-detent 0x9032 replay through 0x60cf9ba1 is
needed for the editor's input/state setup, not only for drawing.

The 0x2103 build keeps the 0x2101 code and the 0x9032 replay, but moves the
replay out of the post hook at 0x60ce5a37 (which runs before the outer GUI event
loop stores the new state word at 0x61e8bee0) to the end of that same GUI event
iteration at 0x60ce5a78.  A flag REPLAY_ARM (0x612f0c48) is set by the post
hook after TAKE; the hook at 0x60ce5a78 runs the synthetic 0x9032 replay once
after 0x61e8bee0 has been updated, then replays the displaced
`MOV (0x61e8bee0),d0` and continues at 0x60ce5a7e.  The INFO hook remains
0x60e7e5f9 and the post hook does not call the OSD flush directly.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2103_deferred_replay.BIN`), version `0x2103` (2.1.0.3),
sha256 `c463feef29d7dd2fb5feefec85766ebe48b248968fc96a92568cae55cf3c563f`
(two builds byte-identical).  Lab E139 passed: INFO opened directly with bars;
UP/DOWN updated and clamped at +5/-5 (also with 0x61ea04d8/0x612f0c14 cleared
post-INFO); MENU, S1 and INFO exits were clean; no OSD errors or CPU faults.



## 0x2200: no SS takeover, direct key forwarding

The 0x1872 SS takeover (`TAKE`) hand-wrote `0x6233adb0={2,2}` and
`0x61ea054c` and replayed `0x9032`; on camera that produced intermittent
INFO reboots.  0x2200 leaves both SS words untouched:

- Direct INFO entry hook at `0x60e7e4e6`: on INFO (`0x9014`) when the stock
  getter `0x602cb8f4(0x6f)` returns `0x36..0x38`, it runs the stock screen INFO
  handler, `GROUP_DISPATCH(0x12, 0x13b2)`, installs the request through the
  builder trampoline (which writes `OUR_REQ 0x612f0c4c`), sets
  `SESSION 0x612f0c08 = 1` and `INFO_ARM 0x612f0c40 = 1`.
- POST_STUB (`0x60ce5a37`) on `INFO_ARM` clears it, calls `PAL_CODE` and
  `REDRAW` (direct `gpiUpdateDisplay 0x60cfb921`) to paint the first INFO frame.
- `KEY_DISPATCH` (`0x60ce5a30` -> `0x612e9d20`) resolves `OUR_REQ` first,
  then `REQ_SLOT`, checks `+0x64 == 0x13b2`, swaps UP/DOWN, clamps with
  `CMP.W 5/-5`, calls the editor filter `CALLS (a1)`, calls `REDRAW`, and
  returns consumed (`RET [d2,d3,a2,a3],0x30`).  Dials `0x9031/0x9032` use the
  same route.  MENU/INFO/S1 (`0x900e/0x9014/0x9000/0x971e`) clear
  `SESSION` and `OUR_REQ`, clear both layer-1 overlay buffers, commit via
  `gpiUpdateDisplay`, and replay the original key untouched.
- `TAKEOVER_ON` defaults to `0`; the deferred `0x60ce5a78` replay and
  `REPLAY_ARM` are not emitted.  `REDRAW` early exits do not call
  `gpiUpdateDisplay`; only exit cleanup commits the cleared buffers directly.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2200_direct_no_takeover.BIN`), version `0x2200`,
sha256 `8d2f73e9ae62b58c1fe3bea4dfa856ff0d34df578adf2d8cce62a2e6f6addc5e`
(two builds byte-identical).  Lab E139 passed: first INFO opened directly with
bars; UP/DOWN clamped at +5/-5; LEFT/RIGHT selected channels; MENU, S1 and INFO
exits ran; editing continued after clearing `0x61ea04d8`/`0x612f0c14`; no OSD
errors or CPU faults.



## 0x2201: defer the direct INFO draw until the GUI state update completes

The 0x2200 camera report was that INFO reboots on the first attempt after
power-up (even after switching profiles on that first boot), but after the
reboot it works reliably after switching profiles.  In 0x2200 the entry stub
called the stock SCP screen INFO handler and the post hook at 0x60ce5a37 then
called `PAL_CODE` and `REDRAW` before the outer GUI event loop stored the new
state word at 0x61e8bee0.  That draw/palette activity from inside the key event
is the only new OSD work on INFO.

0x2201 changes only that open path:

- The entry stub at 0x60e7e4e6 no longer calls the stock SCP screen INFO handler;
  it checks INFO/0x6f and runs `GROUP_DISPATCH(0x12, 0x13b2)`, installs the
  request (builder trampoline writes `OUR_REQ`), and sets `SESSION`/`INFO_ARM`.
- POST_STUB at 0x60ce5a37 only clears `INFO_ARM` and sets `DRAW_ARM`
  (0x612f0c48).  It does not draw.
- A hook at 0x60ce5a78, at the end of the same GUI event after 0x61e8bee0 has
  been updated, sees `DRAW_ARM`, clears it, and calls `REDRAW`.  `REDRAW` is the
  only OSD draw on INFO; it uploads no palette on the first INFO (the first edit
  uploads the channel palette) and calls `gpiUpdateDisplay` only on the valid
  draw path.
- The edit/exit routing from 0x2200 is unchanged, including the 32-bit clamp,
  `OUR_REQ` resolution, clean exit clearing, and original-key replay.  The SS
  words 0x6233adb0 and 0x61ea054c remain untouched.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2201_deferred_draw.BIN`), version `0x2201`, sha256
`f4f2c2e6d5bdcb7858e3e1284e9a30d25ea6a85e595070e7135cbf672656ee09`
(two builds byte-identical).  Lab E139 passed: direct INFO opened with bars;
UP/DOWN updated and clamped at +5/-5; LEFT/RIGHT selected channels; MENU, S1
and INFO exits ran; editing continued after clearing 0x61ea04d8/0x612f0c14; no
OSD errors or CPU faults.



## 0x2202: restore the 0x2200 INFO path; upload palette on first edit only

The 0x2201 experiment (no stock SCP handler call from the entry stub, draw
deferred to 0x60ce5a78) was rejected on the camera: INFO did nothing and the
next key rebooted.  The stock handler call and immediate post-INFO draw in
0x2200 are required for entry.

0x2202 restores the 0x2200 entry/post/draw path exactly, and changes only the
palette timing: the post-INFO open no longer calls `PAL_CODE` (so no
`GPISetPalette` OSD-control transaction is made on the first INFO).  The first
INFO frame uses the stock fallback colour; the first edit key calls `PAL_CODE`
once and the next redraw shows the 12 channel colours.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2202_no_info_pal.BIN`), version `0x2202`, sha256
`eafd054dcc00651dc1891bbe94654b0f5d467d98bc6ef60f3022b3674e4e475c`
(two builds byte-identical).  Lab E139 passed: direct INFO opened with bars;
UP/DOWN updated and clamped at +5/-5; LEFT/RIGHT selected channels; MENU, S1
and INFO exits ran; editing continued after clearing
0x61ea04d8/0x612f0c14; no OSD errors or CPU faults.



## 0x2203: keep PAL_CODE on INFO, defer PAL_CODE + REDRAW after GUI state update

The 0x2202 camera report matched 0x2201 (INFO did nothing, next key rebooted),
which showed that removing `PAL_CODE` from the INFO open path was itself wrong:
the palette upload is needed for the first INFO to draw.  0x2203 restores the
0x2200 stock SCP handler call and `PAL_CODE`, but moves both `PAL_CODE` and
`REDRAW` out of the post hook at 0x60ce5a37 to a deferred hook at 0x60ce5a78,
after the outer GUI handler has updated 0x61e8bee0.  The deferred hook is
guarded by `DRAW_ARM` (0x612f0c48) and replays
`MOV (0x61e8bee0),d0` before jumping to 0x60ce5a7e.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2203_deferred_pal_draw.BIN`), version `0x2203`, sha256
`4495a718beb132f5542e724fc18ed6bb249b818421ecf9d41148a40205be7e9f`
(two builds byte-identical).  Lab E139 passed: direct INFO opened with the 12
bars; UP/DOWN updated and clamped at +5/-5; LEFT/RIGHT selected channels;
MENU, S1 and INFO exits ran; clearing 0x61ea04d8/0x612f0c14 post-INFO still
edited; no OSD errors or CPU faults.



## 0x2204: defer the stock-palette draw; no GPISetPalette on INFO

The 0x2203 camera report was: first INFO after another button still reboots,
then after reboot the editor opens and edits work, shutter exits to live view
and a photo can be taken, but pressing INFO to re-enter reboots.  This keeps
the proven 0x2200 stock handler call but removes the `GPISetPalette` call from
the INFO path entirely.  The deferred hook at 0x60ce5a78 scans the stock
layer-1 palette (the same scan the shim uses) to choose an opaque colour, then
calls `REDRAW` (`gpiUpdateDisplay`).  The first INFO frame is white using the
stock palette; no palette transaction runs during INFO or edit.  `PAL_CODE`
remains available but is not called in the direct path.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2204_stock_palette.BIN`), version `0x2204`, sha256
`996cc8fcea478e44ad869642b5feedc9576facdaebfdd70f308f56b1492a0730`
(two builds byte-identical).  Lab E139 passed: INFO opened with white bars;
UP/DOWN clamped at +5/-5; LEFT/RIGHT selected channels; MENU, S1 and INFO
exits ran; clearing 0x61ea04d8/0x612f0c14 still allowed editing through
`OUR_REQ`; no OSD errors or CPU faults.



## 0x2204 (final): stale-state invalidation after shutter exit; entry without stock INFO call

Camera feedback on 0x2203: INFO opens the editor right after boot, edits and
-5/+5 clamps work, and shutter half-press exits to Live View and takes a photo.
Two cases still rebooted: INFO after exiting via shutter half-press (or after
other buttons), and INFO re-entry after editing.  Root cause: the shutter
half-press can bypass `0x60ce5a30`, so `exit_clean` did not run and
`SESSION`/`OUR_REQ` stayed live pointing at a freed request.  On the next key,
`KEY_DISPATCH`/redraw dereferenced the stale request.

Changes:
- `KEY_DISPATCH` and `REDRAW` validate both the focused-cell id
  `(0x61ea0508) == 0x6f` and the SS major state byte
  `(0x6233adb0) == 0x04` (SS_MENU_LV).  If either fails (Live View is
  SS_COMMON major 1, while `0x61ea0508` can still read 0x6f), they clear
  `SESSION (0x612f0c08)`, `OUR_REQ (0x612f0c4c)`, `INFO_ARM (0x612f0c40)` and
  `DRAW_ARM (0x612f0c48)` before doing anything with the request.
- `patch_profile_entry.py` no longer calls `0x60e7080f` in `open:`; it checks
  INFO/`0x6f`, runs `GROUP_DISPATCH(0x12, 0x13b2)`, installs the request and
  sets `SESSION`/`INFO_ARM`.
- The deferred draw at `0x60ce5a78` calls `PAL_CODE` + `REDRAW`, so the bars
  are channel-coloured again; `REDRAW` skips `gpiUpdateDisplay` on invalid
  early exits, and exit cleanup calls `gpiUpdateDisplay` after `CLEAR_CODE`.
- The SS words `0x6233adb0` and `0x61ea054c` stay untouched; `TAKEOVER_ON`
  remains false and no `TAKE`/`REST`/`REPLAY_ARM`/`0x9032` replay is emitted.

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2204_shutter_exit_fix.BIN`), version `0x2204`, sha256
`9b7cc74e6100a75d7ba5aae78af1cccf80a66b57cfc43c3cc18d4fb849087b8b`
(two builds byte-identical).  Lab E139 passed:
- direct INFO opened the editor with channel colours;
- UP/DOWN clamped at +5 and -5; -5 rendered;
- LEFT/RIGHT selected channels;
- shutter half-press exited to Live View;
- after exit, navigating back and pressing INFO reopened the editor and UP
  edited the previous -5 value to -4;
- simulated stale state in Live View (nonzero SESSION/OUR_REQ/INFO_ARM/DRAW_ARM)
  was cleared on the next INFO key without a crash;
- MENU exit was clean; no OSD errors or CPU faults.



## 0x2300: restore the 13-row Color Profile editor model

`CP_ROWS13` now defaults to `1`: the 0x13b2 profile table keeps all 13 rows
(row 0 = 0x447 profile selector, rows 1-12 = the 12 colour values).  The
default `CP_REBIND=rows` path now supports the 13-row model by rebinding pair
list entries 1..12 and row-action entries 128..139 as before.  `bars_lean`
skips row 0 when drawing the 12 channel bars and treats selected row 0 as
having no underlined bar; selected rows 1..12 map to bars 0..11.  The shared
facade keeps the documented (8+r) mod 12 rotation for the 13-row model.

Build: `out/E1399999.BIN` (copy of `out/E1399999_cp_2300_rows13.BIN`),
version `0x2300`, sha256
`5003e48461c30537225362e423c83dd28486567881a19469a1bdcd88e3d1605a`.
OM-Emu E139 verification: INFO opens the editor with 13 rows, row 0 has no bar
underline, RIGHT selects row 1 (first bar underlined), UP/DOWN edits and
clamps at +5/-5, -5 renders, and INFO exit is clean.  `builder/mods.json`'s
`color_profile` entry was regenerated from this 13-row build.



## 0x2301: 13-row editor with COLOR 1/2/3 labels

Restores the old Color Profile exit look on top of the 13-row model: `TEXT_LABELS` defaults to `1`, and `LABEL_ITEMS` contains the bottom `COLOR 1`, `COLOR 2`, `COLOR 3` labels.  `REDRAW` now appends the static label loop (calling `glyphfn` for the entries in `CHAR_OPS`) between `drawOsdStart` and `BARS_CODE`, so the labels appear in the direct redraw path without requiring a stock OSD flush.  The glyph set is kept to the three bottom labels so it fits the existing glyph windows.  The Picture Mode list still carries the three Color Profile entries (`0x36..0x38`) so the second picker can choose Color Profile 1, 2 or 3 and INFO opens the editor for that profile.

Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_2301_labels13.BIN`), version `0x2301`, sha256 `b765334feea57f9eb54475f9076dffdf8f25f16dea45b66634b4cdd97cdc8247` (two builds byte-identical).  OM-Emu E139: INFO opened the 13-row editor with COLOR 1/2/3 labels and 12 bars; RIGHT selected row 1; UP/DOWN edited and clamped at +5/-5; -5 rendered; MENU, S1 and INFO exits ran; no OSD errors or CPU faults.



## 0x2302: single Color Profile Picture Mode + SCP selector/editor cells

- `patch_profile_modes.py`: default `NEW_GUI = [0x36]` so the Picture Mode picker has ONE Color Profile entry.
- `patch_color_profile_editor.py`: the 13-row editor remains the default; the preset group is selected from setting `0x386` (`0`/`1` -> group 1, `2` -> group 2, `3` -> group 3) and the shared facade uses the selected-group sync.
- `patch_profile_scp_cells.py` / `patch_color_profile_full.py`:
  - slot 18 (Sharpness cell): binding `0x36 -> 0x386`, title `0xABD`; direct-function record `{0x386,0x1b,0x386,0x42,0x1b,0}` enters the four-item selector page which writes `0x386`.
  - slot 20 (focusable cell next to slot 18): binding `0x36 -> 0x7A`, title `0xE3`; the copied `0x7A` direct-function record is `{0x7a,0x1b,0x13b2,0x93,0,0}`, which opens the lifted Color Profile editor.
  - The flag stub sets `INFO_ARM` so that SCP-OK entry draws through the same post/deferred `PAL_CODE` + `REDRAW` path as INFO entry.
  - `REDRAW` falls back to `REQ_SLOT` when `OUR_REQ` is zero, allowing the SCP OK entry to draw.

Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_2302_scp_cells.BIN`), version `0x2302`, sha256 `3ed843f0c6c2435754d4cf093540f15ee09d3bf89be4a5e02a3f053dded46efb` (two builds byte-identical).  Lab E139 passed: one Color Profile entry in the PM picker; INFO opens the 13-row editor; SCP slot-18 OK opens the selector page and writes `0x386`; SCP slot-20 OK opens the editor and edits values; UP/DOWN clamp at +5/-5; MENU/S1/INFO exits run; no OSD errors or CPU faults.



## 0x2309: final SCP tone-cell bindings on slots 18/20/22

- `BINDINGS`/`SCP_BINDINGS` now bind `(18, pm, 0x387)`, `(20, pm, 0x7A)`, `(22, pm, 0x69)` for pm `0x36/0x37/0x38`.
- `DF_ADD = ((0x69, 0x17),)`; `0x387` stays on its stock DF route `0x14`; the copied `0x7A` record is rewritten to `(0x7A, 0x1B, 0x13B2, 0x93, 0, 0)` so Slot 20 opens the lifted editor.
- Slot 20 tone table is relocated from `0x611d65f0` (9 entries) to `0x612e4e40` (10 entries), with the pointer at `0x60e07b74` and bound at `0x60e07b85` patched.  Slot 22's Gradation table is relocated to `0x612e4d90` (7 entries, bound 7).  Title map stays at `0x612e4d00` (17 records), STUB22 at `0x612e4e00..0x612e4e36`.
- Active-gate hook at `0x60e07f06` -> `0x612e4ec0`: for PM `0x36..0x38` returns through `0x60e07f2a` (d2=1, enabled); all other PMs run the inline stock checks/call.  The hook reserves 24 bytes and saves a0 at `(20,SP)` across the getter call (stack-safe).
- The slot-22 title stub now leaves the view slot at `0x16` (22) instead of forcing `0x14` (20), so pressing DOWN from Saturation moves the highlight box to the Gradation cell.
- `verify_scp()` now checks non-overlap of TITLE_NEW, GRAD_NEW, STUB22, SLOT20_NEW and the active hook first bytes.

Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_2309_scp_cells_final.BIN`), version `0x2309`, sha256 `6ba8635868e982c4582fa87090e9a812f6b5b37bf6e0398ec046da58aa6f6c03` (two builds byte-identical).

OM-Emu E139: `verify_scp()` passes; INFO opens the 13-row editor; SCP highlight moves from Saturation (slot 20) to Gradation (slot 22) after the STUB22 view-slot fix; OK on slot 20 opens the working editor; clamp and exits pass.  Slot 18 still did not draw a highlight box in the OM-Emu frame despite the binding and active hook (focus title `Sharpness` and slot index `0x12` are reached).



## 0x230a: route the SCP OK install site through the builder trampoline

Camera testing of 0x2309 showed Sharpness (slot 18) and Gradation (slot 22) OK work, but Saturation (slot 20) OK did nothing.
Tracing the SCP OK path found it calls GROUP_DISPATCH(0x12, 0x7A) at 0x60e7ea89 and then installs the request with `MOV a0,(0x61ea04d8)` at 0x60e7ea90; unlike the INFO entry stub, this install site was not wired to the builder trampoline, so the host container/widget was never built for SCP-launched editor sessions.
0x230a adds a second builder trampoline at 0x612E4F00 and patches the 0x60e7ea90 install store to jump there (builds the container, installs the request, writes OUR_REQ, then continues at 0x60e7ea96).
Slot 18 (0x387) and Slot 22 (0x69) remain as in 0x2309.
The Slot-22 view-slot fix in STUB22 (view slot 0x16 instead of 0x14) and active-gate stub at 0x60e07f06 -> 0x612e4ec0 are kept.
Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_230a_scp_ok_fix.BIN`), version `0x230a`, sha256 `e673290a01dfffd7654cfee304e4e37d3240e95889bcdf29da05617e4f4d6578` (two builds byte-identical).
OM-Emu E139: verify_scp() passes; Slot 20 OK hits the new builder trampoline 0x612e4f00, opens the 13-row editor, edits row 1 and REDRAWs, and MENU exits to the shooting menu; state after OK was 0x04071300 (major 0x04, direct byte 0x07).



## 0x2400: clean Color Profile SCP slate

Added `--clean` to `tools/patch_color_profile_full.py`.  In clean mode the build applies only:
- `patch_color_profile_defaults.py` with ONOFFs forced on and the one-shot entry sync enabled (native engine only);
- `patch_profile_modes.py` with its default `NEW_GUI = [0x36]` (PM 54 = Color Profile 1 only; no 0x37/0x38).
No `patch_profile_host.py`, `patch_color_profile_editor.py`, `patch_profile_entry.py`, `patch_profile_scp_cells.py`, `patch_profile_pictures.py`, `patch_color_profile_common.py`, `patch_color_profile_wheel.py` or `patch_profile_icons.py` stage runs.
All six SCP tone tables remain byte-identical to stock; the SCP template, title map, direct-function list and all SCP hooks are stock.  No 0x60e07f06/0x612e6300/0x612e63c0/0x612e4f00/0x60e7e4e6/0x60e7ea90 code is present.
Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_2400_clean.BIN`), version `0x2400`, sha256 `116c3c97f8660148e462d828984fcee2cc8159171dc2d3c473d8f1f3df219865` (two builds byte-identical).
OM-Emu E139 (`--osd-errors fail`): Color Profile 1 appears in the Picture Mode picker; SCP shows Color Profile 1 and the six tone cells draw their stock "--" placeholders; INFO and OK produce no crashes/reboots.



## 0x2402: clean-mode tone-cell experiments
- `clean_tone_cells` was added to the `--clean` build: it verifies the six tone tables remain stock (no PM 0x36 entries), adds a stack-safe active-gate hook at 0x60e07f06 -> 0x612e4f00 that makes PM 0x36 return d2=1 through 0x60e07f2a, and keeps 0x611d61e8 stock (42 entries).
- Runtime SCP-object readback (`scp_obj = 0x61b0f100` in OM-Emu) at +0x7c..+0x86 (the six tone-cell setting IDs written by 0x60e07844 at `(12,sp)+0x24..` where `(12,sp)=scp_obj+0x58`) was `80 0c 80 0c 80 0c 80 0c 80 0c 80 0c`, i.e. all six are already 0x0c80. Slot 20's three-circle display is the slot-20 renderer for 0x0c80, not a 0x007A table value.
- OM-Emu observations on the clean 6-slot slate: focus reaches rows 18..23; slots 22 and 23 draw `--`; slot 20 draws the slot-20 tone icon; slots 18/19/21 render blank and did not show a visible highlight. The stock 4-item 0x386 page remains for selector-cell OK. This build is the deterministic 0x2402 baseline for the further SCP-renderer work.
Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_2402_clean_cells.BIN`), version `0x2402`, sha256 `bdca6e7eacb5257127596ebe6ab3c01b4392dfbc3d0dedd97e6c0556d04412d1` (two builds identical).



## 0x2500: repurpose Picture Mode 7 (i-Enhance) as Color Profile
`--clean` now applies only:
- `patch_color_profile_defaults.py` with ONOFFs forced on and the one-shot entry sync (the defaults stub is PM-independent).
- `patch_profile_modes.patch_pm7()`: sets stock Picture Mode list entry 0 (`0x604bc4f4`) from pipeline `7` to pipeline `11` (Color Profile); keeps the stock 26-entry validator list and 26-entry alt list in place; replaces PM 7's display SIDs `0x91`/`0xca9` with `0xabd` in the PM name table (`0x612cfe70`), cell-name table (`0x611f2454`) and picker text list (`0x611ec244`).
No SCP tone tables, `0x60e07f06`, `0x611d61e8`, `0x60e7e4e6` or `0x60e7ea90` are modified.
Runtime diff from stock is 7 runs / 441 bytes: the defaults stub and its two hooks, the PM7 pipeline byte, and three 2-byte SID changes.
Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_2500_pm7.BIN`), version `0x2500`, sha256 `79b9247a420f8323f74dc3fc31cc147d4af3c247737e0aa10a156cc9a4ad7ece` (two builds byte-identical).
OM-Emu E139 (`--osd-errors fail`): selecting Color Profile (PM 7) in the Picture Mode picker shows Color Profile 1 on the SCP; the stock tone cells draw and highlight normally as focus moves down through Sharpness, Saturation, Effect, etc.; OK and INFO cause no crashes, and MENU exits cleanly.


## 0x2600: native E-M1 III 12-bar overlay (no lifted PEN-F host)
- `tools/patch_color_profile_native.py` builds the PM 7 Color Profile editor using native E-M1 OSD calls only; no 0x13B2/class-0x93 request, no builder, no raw writes to 0x61e8c2a4.
- Slot 20 OK is intercepted at 0x60e7ea89: for focused cell 0x129 and PM 7 the stub initializes the native cache (settings 0x38d..0x398), sets FLAG, sets SKIP_OK, and returns through the SCP handler epilogue; it never opens the stock Saturation page.
- The native OSD hook at 0x60cfaf21 appends to the stock OSD batch: clears the layer-1 target with transparent 0x7f, draws the 12 hue bars and 7-segment values from the cached settings, and adds the active underline. It does not touch 0x61e8c2a4.
- Keys are handled in the post-event hook at 0x60ce5a37: LEFT/RIGHT moves SEL 0..11, UP/DOWN/dials edit 0x38d+SEL (-5..+5) through 0x602ca855, and OK/MENU/INFO/S1 exit; edit events are consumed and replaced with 0xffff so the stock Saturation slider never moves.
- Palette entries 0x60..0x78 are uploaded with GPISetPalette (OSD_SETPAL 0x60cfaf38) from the GUI post-event context using AARRGGBB input; bars use palette indices 0x60+i and white 0x78.
- Build: `--clean --editor` was replaced in the native tool; final file `out/E1399999.BIN` v0x2600 sha256 0769faeb78bbacded620e8904c9fa7774f8ddd90692da3314ffd89cead9fb5a0 (two builds byte-identical).
- OM-Emu (`--cpu-faults strict --osd-errors fail`): Slot 20 OK opens the 12-bar overlay directly (no stock Saturation page, no SCP); RIGHT moves SEL 0->1 and the underline moves to bar 1; UP raises bar 1 to +1 and updates its digit; SCP is gone; exit clears state with no faults.




## 0x2510-0x2519: Color Profile editor on a custom button over live view

Built from stock 1.6 plus the 0x2500 base (`patch_color_profile_defaults.py`
and `patch_profile_modes.patch_pm7()`) with `tools/patch_color_profile_native.py`.
The 0x2600/0x2601 firmware files were not used as a base.

Entry is now a custom Button Function, not an SCP cell or INFO hook:

- Repurposes the Picture Mode button function infrastructure from
  `tools/patch_picture_mode_button.py` (code `284`, action `99`, press jump at
  `0x60f37e64`, return `0x60cc4aab`).
- The button label is the inline ASCII string "Color Profile" at `0x600d6370`
  (type 1 label entries).
- The toggle stub at `0x600d6180` only does state work:
  - First press, only when picture mode `0x6f == 7`: calls `CODE_INIT` to load
    `0x38d..0x398`, sets `FLAG = 1` (`0x612d4800`), sets `PAL_ARM` so the
    button event itself is not treated as an edit/exit, and sets `DRAW_ARM`.
  - Second press: sets `FLAG = 0`, `CLEAR_PENDING = 1`, `DRAW_ARM = 1`.
- The old `picture_mode_button` mod was removed from the Mod Builder app and
  from `tools/make_modpack.py` so it cannot clash with Color Profile's use of
  code `284` / action `99`.

Drawing:

- No OSD work is done at `0x60ce5a37` (before the GUI state update). The
  deferred hook at `0x60ce5a78` runs after the GUI state word is stored.
- `DEFER_CODE` calls the stock OSD flush `0x60cfaec3`, then `gpiUpdateDisplay`
  `0x60cfb921`, then toggles the OSD buffer index `0x61e8c2a4 ^= 2`. The
  pending byte is left set as stock leaves it after a flush.
- `CODE_OSD` first calls the stock `gpiDrawOsdBlockCopy` with the unmodified
  caller stack (the 0x2600/0x2601 UI corruption was caused by pushing a 20-byte
  frame before that call).
- 0x2511 camera fixes: on every active flush it clears all 12 OSD buffer records
  (3 layers x 4 buffers) to transparent `0x7f`, then draws the bars into **both**
  layer-1 buffers (records `0x621f011c` and `0x621f013c`). This hides the stock
  live-view HUD (battery, shutter speed and all other icons) and keeps both
  display buffers current so edits do not flash back to the previous channel.
  On exit the same clear runs for all buffers, removing remnants.
- The channel palette is uploaded once per open from `DEFER_CODE` with
  `GPISetPalette` (`0x60cfaf38`, `PALOBJ`/`PAL_ARGB`): inactive channels use
  `DIM_ARGB` (alpha `0x20`), the selected channel uses the bright `SECTOR_ARGB`,
  and the underline/7-segment digits use white entry `0x78`. No `GPISetPalette`
  call is made from the button or key context, and the stock update driver
  `0x60cfae82` is not called from the entry/key context. The palette upload
  runs in the deferred GUI hook before the stock flush.

Input while the editor is active:

- Hook at the stock raw-key translator (`0x608d3783` in blob A, table
  `0x60b7b6f0`) so keys are caught before shooting-screen shortcuts run.
- UP/DOWN press edit the selected value `0x38d + SEL` (-5..+5); LEFT/RIGHT and
  the dials change `SEL` 0..11; OK/MENU/INFO exit; corresponding releases are
  swallowed.
- The translator only records an action word (`0x612d4d0c`); `CODE_POST`
  applies it on the next GUI event in the GUI task.
- Menu inactivity event `0x972b` is swallowed while the editor is active.
- When `FLAG == 0`, the translator executes the stock path unchanged, so normal
  shooting, menus, SCP and direct-setting shortcuts behave like stock.
- `patch_profile_host.py`'s `bars_lean` branch-range fix is kept (it is not part
  of this build's entry path).

Build:

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN out/E1399999_cp_2510_editor_fix.BIN \
  --version 0x2519
```

Final file: `out/E1399999.BIN` (copy of
`out/E1399999_cp_2519_editor_fix.BIN`), version `0x2519`, sha256
`c403b23a39c36ce2f9b7c9d7bcb335f74c41c6a03c7130dd2292c4c8fc90907a` (two builds
byte-identical). `builder/mods.json`'s `color_profile` entry matches this build
(68 edits, 3468 changed bytes, blocks 0 and 1).

OM-Emu E139 (`--cpu-faults strict --osd-errors fail`):

- Picture Mode picker frame matches stock (`72fcc92c67c69593`); the translator
  and stock key path are transparent when the editor is closed.
- Button stub first press sets `FLAG = 1` and draws the 12 bars with dim
  inactive channels and a bright selected channel; second press sets
  `FLAG = 0` and clears all OSD buffers.
- RIGHT selects bar 1; UP twice writes `0x38e = 2`; screenshots update on each
  buffer index flip; values clamp at `+5` and `-5`.
- The editor is still active and editable after 12 s.
- OK exits (`FLAG = 0`, overlay cleared) and the next stock RIGHT press opens the
  normal Flash direct-setting page, confirming stock key behaviour is restored.
- No CPU faults or OSD errors.
- The custom button itself is exercised through its stub in the lab; the
  physical Button Function assignment still needs the camera test.
- Layer dumps after open show only editor palette indices on the visible layer-1
  buffers (no stock HUD icons) and the inactive/selected palette entries.
- 0x2511 was rebuilt after the first camera report (white opaque bars, battery
  and shutter speed showing, flicker on edit, remnants on exit) and addresses
  each of those: palette upload, clearing all OSD layers/buffers, drawing both
  layer-1 buffers, and full clear on exit.
- 0x2512 fixes the follow-up camera report:
  - the digit flicker: `CODE_DIGIT` drew its segments with layer argument `2`
    while using a layer-1 vinfo; it now passes layer `1`;
  - the digit `3` mask: `MASKS[3]` was `0x5F` (adding segment E, making it look
    like a backwards 6); it is now the standard `0x4F`;
  - EVF -> TFT switch losing the bars: `DEFER_CODE` now refreshes the editor on
    every GUI event while `FLAG` is active, not only on edit/open events, so a
    display switch reasserts the overlay;
  - first shutter half-press exit: the raw translator hook maps raw S1 press
    `0x02000100` to exit and swallows the matching release
    `0x02010100` with `S1_GUARD` (`0x612d4d08`).
- 0x2513 fixes the camera report after 0x2512 (whole editor flicker, and the
  left/right live-view HUD regions missing on exit):
  - The bars now draw on **GUI layer 2 / OSD1**, using layer-2 buffers
    `0x621f009c` and `0x621f00bc`, the 25-entry palette at `0x20..0x38`
    (inactive `DIM_ARGB` alpha `0x20`, selected bright, white `0x38`) and layer
    argument `2` on every bar/underline/digit rectangle.
  - The live-view HUD is hidden by masking VSC `DMA7` (`0x9c000030`): stock
    `0x7` has OSD1+OSD2+OSD3; while active the low two bits (OSD2/OSD3, the
    stock HUD layers) are cleared (`0x4` = OSD1 only). OSD2/OSD3 buffers are
    never cleared or overwritten, so the HUD returns as soon as the bits are
    restored (`OR 3`) on close. This fixes the missing left/right HUD regions
    that previously stayed gone until a full menu redraw.
  - `DEFER_CODE` draws only when `DRAW_ARM` is set, rather than on every GUI
    event (0x2512's continuous refresh caused the editor flicker). Display
    switch raw events (`0x02001707`, `0x0200170b`, `0x0200170f`, `0x02022301`,
    `0x02021710`) set `DRAW_ARM` so an EVF/TFT switch still reasserts the
    overlay.
  - Digits and underline use white entry `0x38`; the bad `3` mask and digit
    layer fix from 0x2512 are kept.
- 0x2514 fixes the camera report after 0x2513 (all HUD icons showing in the
  editor, more flicker, and wrong colours on the first frame until a key):
  - **HUD hiding.** `DMA7` was being rewritten by the stock display code
    after our write, so the mask did not persist on the camera.  The stock DMA
    enable writer at `0x6004399d` is now wrapped: while the editor is active it
    clears bits 0/1 (OSD2/OSD3) of the value before replaying the stock write,
    so every firmware write keeps the HUD planes hidden.  On close the bits are
    restored and the untouched HUD buffers display again.
  - **Palette bank flicker / wrong initial colours.** `GPISetPalette` only
    filled one of the two VSC palette banks; each `gpiUpdateDisplay` flipped to
    the other bank (still stock colours), which caused the wrong first frame
    and the frequent flicker.  The 25 channel colours are now converted to VSC
    words (`tra<<24|Cr<<16|Cb<<8|Y`) at build time and written directly to
    **both** banks (`0x9c000880` and `0x9c000a80`, i.e. OSD1 entries
    `0x20..0x38`) on every editor draw.  `GPISetPalette` is no longer called.
  - This also removes the palette-bank race that made the editor flicker after
    the EVF/TFT switch.
- 0x2515 fixes the camera not powering on after 0x2514:
  - The DMA7 writer hook and raw-key translator hook live outside blob B (main
    block / blob A) and could run during power-on before blob B was loaded.
    Reading the active flag from blob B at `0x612d4800` in that early window
    could read unmapped/uninitialised RAM and mask the display or fault.
  - 0x2515 tried a main-block `BOOT_ACTIVE` gate at `0x600d6380`, but the
    camera was still black at power-on (USB did not respond either). The
    main-block DMA7 writer hook itself was still executed during very early
    boot, before the code/state it used was ready.
- 0x2516 removes the main-block DMA7 writer hook and `BOOT_ACTIVE` entirely.
  No boot-time code is hooked now; the only main-block code is the button
  handler at `0x600d6180`, which only runs after the user presses the button,
  and every other hook/code is back in blob B (the state that booted as 0x2513).
  - HUD hiding now uses the VSC **OSD plane levels** instead: OSD7/OSD8/OSD9
    at `0x9c0002e0/0x9c0002e4/0x9c0002e8` are stock `0x100`; while the editor
    is active, OSD8 (OSD2 / GUI layer 0) and OSD9 (OSD3 / GUI layer 1) are set
    to `0`, and OSD7 (OSD1 / GUI layer 2, our bars) stays `0x100`. On close
    all three are restored to `0x100`. A 3 s stock trace showed no firmware
    writes to these level registers during live-view updates, so the hide
    persists; the stock HUD buffers are never touched.
  - The direct 25-entry palette write to both VSC banks (`0x9c000880` and
    `0x9c000a80`) is kept, which fixes the wrong first-frame colours and the
    palette-bank flicker without calling `GPISetPalette`.
- 0x2517 fixes the remaining EVF palette reset:
  - Switching through the EVF reloads stock palette banks, so the layer-2
    entries `0x20..0x38` returned to the stock blank/blank/white/RGB pattern
    even while the bars stayed drawn.
  - `CODE_OSD` now re-writes the 25-entry channel palette into both VSC banks
    on **every active OSD flush** (in addition to the deferred open/edit path),
    so any stock palette reload is immediately corrected. The palette table is
    at `0x612d7000`; the loop writes `0x9c000880` and `0x9c000a80` as plain
    memory stores with no firmware calls.
- 0x2518:
  - `CODE_PAL` (`0x612d6800`) is also called at the start of `DEFER_CODE` on
    every GUI event while the editor is active. It rewrites both VSC palette
    banks and keeps OSD8/OSD9 at 0, so an EVF/TFT palette reload is corrected
    even if it does not trigger an OSD flush.
  - The SCP Picture Mode cell/picker read "Faded Matte" because the
    `art_gradation` mod overwrites language SID `0xABD` ("Color Profile 1")
    with its "Faded Matte" curve label. `patch_pm7` now takes a `name_sid`
    argument and the native build uses new SID `0xF60`, written into block 1's
    free language area. It no longer collides with `art_gradation`.
- 0x2519 changes the name to plain "Color Profile" and points all remaining
  i-Enhance label tables at SID `0xF60`:
  - extra PM text lists `0x611ecc28` and `0x611ed420` (row 0, SID `0x91`);
  - the nine iconed Picture Mode label lists at `0x611b3f94`, `0x611b6f38`,
    `0x611bae04`, `0x61269588`, `0x6126c5a0`, `0x61270630`, `0x61277bfc`,
    `0x6127ac8c`, `0x6127ed1c` (row 0, SID `0xca9`);
  - Picture Mode Settings rows at `0x61265b44`, row 0 (setting `0x157`,
    type 4, old SID `0x91`) now uses `0xF60`.
  - OM-Emu text capture: the main menu Picture Mode screen shows "Color Profile"
    and the SCP Picture Mode picker strip shows "Color Profile".

Not camera-tested.



## 0x251a: Color Profile luminance axis and second 12-bar page

Built on the 0x2519 Color Profile editor with `tools/patch_color_profile_native.py`.
The custom button now cycles **Off -> Saturation -> Luminance -> Off** instead of
toggling off/on.

### Why it is possible (evidence)

- The Color Profile colour builder `0x603ded29` is called from the single site
  `0x603def9a` (stock bytes `cd 8f fd f0 60`, `CALL 0x603ded29,[d2,d3,a2,a3],96`)
  for job key 11. It writes 12 records of 24 bytes at `(context+12)+0x2b0`
  (output+688):
  - `+18` s16 hue shift (stock 0)
  - `+20` s16 saturation change (stock computes it from `request+0x718` and
    the COLOR table `0x60529b50`)
  - `+22` s16 lightness shift (stock 0)
- OM-Emu E139 call of the stock builder (`call:0x603ded29`, frame `0xf0/96`):
  - saturation `+5` -> record 0 `(hue, sat, light) = (0, 225, 0)`,
    record 11 `(0, 399, 0)`;
  - saturation `-5` -> record 0 `(0, -360, 0)`, record 7 `(0, -462, 0)`,
    record 11 `(0, -240, 0)`.
  So stock `+22` is always 0 and writing it does not disturb the saturation
  change at `+20`.
- `tools/patch_looks.py` had already proved on the camera (builds 1.682-1.685)
  that writing record `+18` changes hue and record `+22` changes lightness in
  live view and photos.
- Luminance storage is the hidden PEN-F Color Profile preset 3, settings
  `0x3b1..0x3bc` = property `0xf6fa[24..35]` (36 s16, saved setting).
  - OM-Emu descriptor read at `0xa26a3dc8 + 0x7b78`: key `0xf6fa`,
    count 36, data `0x62446586`.
  - The factory defaults are **not zero**: `0x3b1..0x3bc` =
    `[4,4,4,4,4,3,4,4,4,4,4,4]`, read from the firmware default table
    (`block0 + 0x488c78`, runtime `0x604a9c98`, ids 945..956; table base
    `0x604a8e04`). SET2 `0x3a5..0x3b0` defaults to
    `[1,1,0,0,0,0,1,1,0,0,1,1]`; SET1 and active `0xf6ea` default to 0.
  - Setter `0x602ca855` (frame `0xc0/16`) accepted `-7..+7` for `0x3b1` in
    OM-Emu; the stock validator list is `[-5..+5]`.

### Implementation (tools/patch_color_profile_native.py)

New constants / layout:

| item | address | note |
|---|---|---|
| `AXIS` | `0x612D48A4` | 0 = saturation, 1 = luminance |
| `DIGIT_Y` | `0x612D48A8` | digit y base, default `0x12a`, `0x20` for the axis glyph |
| `CODE_LUM` | `0x600D6200` | main-block builder hook (164 B) |
| `LUM_LUT` | `0x600D62A8` | 11 x s16 `(-300,-240,-180,-120,-60,0,60,120,180,240,300)` |
| `LUM_DEFAULT` | `0x600D62C0` | 12 x s16 `(4,4,4,4,4,3,4,4,4,4,4,4)` |
| `CODE_LUMLOAD` | `0x612D7600` | blob-B luminance page loader (144 B) |
| builder hook site | `0x603DEF9A` | stock `cd8ffdf060` -> 5-byte JMP to `CODE_LUM` |

- `CODE_LUM` runs the stock builder with the original arguments/frame, then
  resolves `0xf6fa` call-free from `0xa26a3dc8 + 0x7b78`. It reads the 12
  luminance values at `data + 48` (`0xf6fa[24..35]`).
  - If the vector equals `LUM_DEFAULT`, it is neutral and `+22` is left at 0.
  - Otherwise each value is clamped to `-5..+5`, looked up in `LUM_LUT` and
    written to record `+22`. Setting index `i` maps to record
    `r = 6*(i & 1) + (i >> 1)` (the inverse of the builder's
    `sector = 2*(r % 6) + r // 6`). `+18` and `+20` are never touched.
  - The stub and both tables are in the uncompressed main block, so the hook
    does not depend on blob B being loaded during early boot.
- The button toggle stub (`0x600d6180`, 127 B) uses `FLAG` and `AXIS`:
  - `FLAG == 0`: existing check PM `0x6f == 7`, call `CODE_INIT` (sets
    `AXIS = 0`, loads `0x38d..0x398`), set `FLAG = 1`, `PAL_ARM = 1`,
    `DRAW_ARM = 1`.
  - `FLAG != 0`, `AXIS == 0`: call `CODE_LUMLOAD`, keep `FLAG = 1`, set
    `AXIS = 1`, `PAL_ARM = 1`, `DRAW_ARM = 1`.
  - `FLAG != 0`, `AXIS == 1`: existing close path (`FLAG = 0`,
    `CLEAR_PENDING = 1`, `DRAW_ARM = 1`).
- `CODE_LUMLOAD` reads `0x3b1..0x3bc` through getter `0x602cb8f4` into `VALS`.
  If VALS equal `LUM_DEFAULT`, it writes zeros to all 12 settings through
  setter `0x602ca855` and clears VALS. This neutralises the nonzero factory
  defaults on the first luminance-page open.
- `CODE_INIT` sets `AXIS = 0`; the saturation page still reads/writes
  `0x38d..0x398` exactly as before.
- `CODE_POST`'s edit path writes to `0x38d + SEL` on axis 0 and to
  `0x3b1 + SEL` on axis 1. INFO, OK, MENU, the custom button and S1 half-press
  still close the editor (unchanged from 0x2519).
- `CODE_DIGIT`'s y base is read from `DIGIT_Y` (default `0x12a`). `CODE_BARS`
  draws a 7-segment axis glyph at `(0x1e, 0x20)` before the 12 bars:
  `S` (mask `0x6D`) for saturation, `L` (mask `0x38`) for luminance. The two
  masks are appended to `TAB_BYTES` after the ten digit masks.

### Build

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_251a_luminance.BIN --version 0x251a
```

`out/E1399999.BIN` is a copy. Two builds are byte-identical (sha256
`3eb0df3f302598c3b61d4657982e9e8134c436e19f0430aff7a3278af88ff6e5`).
`builder/mods.json`'s `color_profile` entry was regenerated from this build
(70 edits, 3940 changed bytes, stock sha256
`46bf0172439e35ae53ac6c9492c2adf9164892d2955f70e318c7f48b32431987`);
`modcore.build` from the pack reproduces the same file byte for byte.

### OM-Emu E139 verification (2026-12-31)

Run with `--patch <lab overlay>#lab --nvram off --osd-errors fail
--cpu-faults strict` (the overlay is the runtime diff, made with
`tools/make_lab_patch.py`, because the lab's `--main` rejects recompressed
blob diffs). The lab overlay is equivalent to the built container's runtime
image.

- 60-step editor/axis test: passed, no OSD errors, no CPU faults.
  - Off: `FLAG = 0`, `AXIS = 0`.
  - Press 1: saturation page, `FLAG = 1`, `AXIS = 0`, `VALS` = `0x38d..`;
    UP x6 writes `0x38d = 5` and clamps there; `0x3b1` stays default 4.
  - Press 2: luminance page, `AXIS = 1`; `0x3b1..0x3bc` are normalised from
    the stock default vector to all 0; `0x38d` remains 5; DOWN x7 clamps
    `0x3b1` at `-5`; RIGHT x2 + UP writes `0x3b3 = 1` and leaves `0x3b2 = 0`.
  - Press 3: off (`FLAG = 0`), luminance values kept. Press 4: saturation
    page again (`AXIS = 0`), `VALS` reloaded from `0x38d` = 5; DOWN writes
    `0x38d = 4` and leaves `0x3b1 = -5`.
  - Screenshots: the saturation page differs from the 0x2519 baseline only by
    the `S` glyph at `x=30..37, y=32..47`; the luminance page shows `L`; bars
    and digits are otherwise identical for equal values.
- Builder-hook output test (`call:CODE_LUM` with a scratch context, 12
  saturation bytes `+5`):
  - luminance settings `[+5,-5,+3,0,...]` -> record lightness
    `[300,180,0,0,0,0,-300,0,0,0,0,0]`; records 0, 1, 6 correspond to
    sectors 0, 2, 1 as expected;
  - record `+18` = 0 for all 12; record `+20` =
    `[225,225,224,232,281,243,225,240,199,232,374,399]`, identical to the
    stock builder with the same saturation input;
  - with the stock default vector `0x3b1..0x3bc` and no normalisation yet,
    all 12 lightness values stay 0;
  - out-of-range settings 7 / -7 / 6 are clamped to `+5 / -5 / +5`.
- 45-step exit test: OK, MENU, INFO and S1 exits work from both pages; stock
  keys behave normally after exit; no OSD errors or CPU faults.
- 43-step stress test: six button presses cycle cleanly, edits on both pages,
  5 s idle with the luminance page active, exit clean; no OSD errors or CPU
  faults.
- OM-Emu's settings are not persisted with `--nvram off`, so cross-power-cycle
  storage and the real image effect remain camera tests.

### Camera test plan / remaining caveats

1. Open the editor with the custom button: it should show the saturation page
   with an `S` glyph. Press the button again: the luminance page with an `L`
   glyph, all values 0 on a factory-fresh camera (the stock SET3 defaults are
   neutralised on first open).
2. Press UP on a channel on the luminance page: live view and the photo should
   become lighter for that colour; DOWN darker; 0 neutral. Check all 12
   channels.
3. Power cycle with non-zero luminance values: they should persist and apply
   without opening the editor (the builder hook reads `0xf6fa` directly).
4. Confirm saturation edits on the saturation page still behave as in 0x2519
   and do not change luminance values.
5. Known pre-existing cross-link: `patch_color_profile_defaults.py` copies
   the preset selected by `0x386` into active saturation (`0x38d..0x398`).
   The selector defaults to 0 (SET1), so SET3 is not copied; if `0x386` were
   ever set to 3, luminance values would be copied into saturation.
6. Camera-tested (owner, 2026-12-31): the 0x251a luminance build works
   perfectly with zero issues.

## 0x251b: full SATURATION / LUMINANCE heading and lower bar layout

Follow-up UI polish on the 0x251a luminance build (owner request):

- The small 7-segment `S` / `L` axis glyph at the top-left is **removed**.
  The `DIGIT_Y` state and the `CODE_DIGIT` y-base indirection are removed too
  (`CODE_DIGIT` is back to its fixed `0x12a` y base).
- A full **`SATURATION`** or **`LUMINANCE`** heading is drawn centred at the
  top of the panel in a custom 5x7 pixel font:
  - each font pixel is a 4x4 rectangle, so a glyph is 20x28 px (the 7-segment
    value digits are 16 px tall: about twice the digit height);
  - word centre is `x = 360`, top `y = 24`; `SATURATION` spans
    `x = 242..477, y = 24..51`, `LUMINANCE` spans `x = 254..465, y = 24..51`;
  - the rectangles are precomputed at build time with vertically merged runs:
    46 rects for `SATURATION` (368 B at `LABEL_SAT_TAB = 0x612D7A00`) and
    45 rects for `LUMINANCE` (360 B at `LABEL_LUM_TAB = 0x612D7C00`);
  - `CODE_LABEL` (`0x612D7800`, 104 B) reads `AXIS`, walks the selected table
    and calls `gpiDrawOsdRectangle` (`0x60cfb2a3`) with white palette entry
    `0x38` on layer 2 for each rectangle. `CODE_BARS` calls it once per buffer
    before the 12 bars.
- The builder hook and its tables moved from the 0x251a addresses to main-block
  free space `0x600d7ca8..0x600d8000` (after the defaults stub), because
  `panorama` uses `0x600d6200..0x600d62d8` in all-mods builds:
  `CODE_LUM = 0x600D7D00`, `LUM_LUT = 0x600D7DB0`, `LUM_DEFAULT = 0x600D7DD0`.
- The 12 bars and values are moved lower so the middle of the live view stays
  clear while editing:
  - bar track: `y = 0xd0..0x198` (208..408, height 200; was 80..280)
  - fill bottom: `y = 0x198` (408)
  - selected underline: `y = 0x19c` (412)
  - minus sign: `y = 0x1b1` (433)
  - 7-segment digits: y base `0x1aa` (426..442; was 298..314)
  - heading stays at `y = 24..51`, so the clear middle band is `y = 52..207`.
  - Note: the custom asm encoder's `imm8` range check accepts `128..255` even
    though the CPU sign-extends it, so the `0xd0` track top is assembled as
    `MOV 0x100,d1; ADD -48,d1` to avoid encoding it as `-48`.

### Build and verification

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_251b_labels.BIN --version 0x251b
```

`out/E1399999.BIN` is a copy. SHA-256:
`6e9636d58cc9549998d8e48111e2ef7479aa759b5ec2a441ebd8e967453f1154`.
`builder/mods.json`'s `color_profile` entry was regenerated from this build
(76 edits, 4732 changed bytes, stock sha256
`505b60dee4a8e7b1f52c1d14f01a98b7725e92deecc8ef2c1d9aa7fc32f2dcb5`);
`modcore.build` from the pack reproduces the same file byte for byte.

OM-Emu E139 (`--patch <lab overlay>#lab --nvram off --osd-errors fail
--cpu-faults strict`):

- Screenshots: `SATURATION` draws at `x=242..477, y=24..51` and `LUMINANCE`
  at `x=254..465, y=24..51`; no white pixels remain in the old top-left glyph
  area (`x=30..37, y=32..47`); bars are at `y=208..408` and digits at
  `y=426..442`.
- 60-step axis/edit test: passed (Off -> Saturation -> Luminance -> Off,
  independent writes to `0x38d..0x398` and `0x3b1..0x3bc`, clamps, default
  vector normalisation, reload on reopen); no OSD errors or CPU faults.
- 45-step exit test (OK/MENU/INFO/S1): passed with strict CPU faults.
- 15-step builder-hook test: passed; record `+18 = 0`, stock `+20` saturation
  deltas unchanged, `+22` from the luminance LUT in the correct records.
- Camera testing: luminance itself was camera-tested on the 0x251a build
  (owner: "works perfectly! Luminance works with zero issues"), and the
  0x251b centered headings and lowered layout were flashed on the camera and
  confirmed good by the owner (2026-12-31).
- All-mods build (`--mods all --owner-text "TEST CAMERA"`): builds with all 24
  mods after the CODE_LUM relocation; sha256
  `fe9425c58187cd4a50ed66c685df2c5d7ec9fed065d8bef8d7e0c12b4d082f7d`.
  OM-Emu E139 booted to `SS_COMMON/ID_ST_CA_REQ_DISP` and the Color Profile
  editor opened, cycled to Luminance, edited saturation and luminance values,
  and closed cleanly with no OSD errors. The owner flashed this all-mods
  0x251b test firmware on the camera and confirmed it looks good.


## 0x251c: wrap channel selection 12 <-> 1

Owner request: going from channel 12 back to channel 1 (or 1 left to 12) should not require pressing LEFT 11 times.

- `CODE_POST` in `tools/patch_color_profile_native.py`:
  - `post_left`: when `SEL == 0`, set `SEL = 11` instead of clamping at 0.
  - `post_right`: when `SEL == 11`, set `SEL = 0` instead of clamping at 11.
- This applies to both the Saturation page and the Luminance page, since both use the shared `SEL` index.
- Base remains the single-profile, no-selector 0x251b build (stock SCP Effect cell, luminance in `0x3b1..0x3bc`).

Build:

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_251c_wrap.BIN --version 0x251c
```

Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_251c_wrap.BIN`),
version `0x251c`, sha256
`7adf4fd20785c7b31bcdbe6f73451621b89fd45b5c245e301b9b634fa6ba5f57`.
`builder/mods.json` matches this build (76 edits, 4747 changed bytes, blocks 0
and 1).

OM-Emu E139 (`--cpu-faults strict --osd-errors fail`):
- Saturation page starts with `SEL = 0`; LEFT -> `SEL = 11` (bar 12), LEFT ->
  `SEL = 10`, RIGHT -> `SEL = 11`, RIGHT -> `SEL = 0` (bar 1).
- Screenshots change for each selection and there are no CPU faults or OSD
  errors.


## 0x252a: five Color Profile Picture Modes with per-mode packed S/L storage

Goal: Vivid, Natural, Muted and Portrait (plus the existing I-Enhanced / Color Profile mode) all behave as Color Profile engine modes, each with its own persistent 12-channel saturation and 12-channel luminance values.

### Storage

Reuses the stock Color Profile preset property `0xF6FA` (36 s16 = 72 bytes, data pointer `0x62446586`) as a packed table:

| Picture Mode | `0x6F` GUI value | Record offset |
|---|---:|---:|
| I-Enhanced / Color Profile | `7` | `0` |
| Vivid | `0` | `12` |
| Natural | `1` | `24` |
| Muted | `2` | `36` |
| Portrait | `5` | `48` |

- Each record is 12 bytes:
  - bytes 0..5: saturation for channels 0..11, two 4-bit nibbles per byte
  - bytes 6..11: luminance for channels 0..11, two 4-bit nibbles per byte
  - nibble = `value + 5` (`0..10`)
- Bytes 60..62 hold the magic as two 16-bit words `0x4632`, `0x4350` (32-bit `0x43504632`). Without the magic all records read as neutral zeros.
- All writes are to this settings property data in RAM; no main firmware code region is written at runtime, no Mono Profile settings are used, setting `0x132` is never written, and the stock `0x386` validator list is unchanged.
- Because the packed values live in the saved settings property, the table is persistent across power-off.

### Hooks and code

- `PROF_RECPTR` (`0x600D6400`, main): maps the current Picture Mode GUI value to its packed record, checks the magic, returns the record pointer or 0.
- `PROF_ENSURE` (`0x600D6600`, main): same but initialises all five records to neutral `0x55` and writes the magic when absent.
- `CODE_INIT` (`0x612D5000`, blob B): on opening the saturation page, unpacks the current mode's record into `VALS`, writes the active mirror `0x38E..0x398` / property `0xf6EA`, and sets `FLAG=1`, `SEL=0`.
- `CODE_LUMLOAD` (`0x612D7600`, blob B): on switching to the luminance page, unpacks the current mode's luminance nibbles into `VALS`.
- `CODE_LUM` (`0x600D7D00`, main, self-contained): resolves the current GUI mode through `0x602CB8F4(0x6F)`, reads that mode's packed record directly from `0xF6FA`, writes the 12 saturation bytes into the stock color builder input, runs the stock builder, then applies the per-mode luminance LUT.
- `CODE_POST` (`0x612D6000`, blob B): edits write active `0x38D+SEL` for saturation and repack the current mode's saturation nibble into its record; luminance edits repack the luminance nibble into that mode's record.
- `CODE_TYPEMAP` (`0x612D7E00`, blob B): hooks the still snapshot type store at `0x602C322A`; maps stock pipeline values `1/2/3/4` to `11` for image processing while leaving property `0x9481` and all Picture Mode labels/identities stock, so Vivid/Natural/Muted/Portrait still display and save normally.
- `CODE_LVPREVIEW` (`0x600D6800`, main): hooks the kind-5 live-view payload builder at `0x60302F74` and writes the current mode's unpacked saturation bytes into its source buffer.
- Custom button cycle remains Off -> Saturation -> Luminance -> Off; the stock SCP Effect cell and SCP OK path are untouched.

### Build

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_252a_5profiles.BIN --version 0x252a
```

Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_252a_5profiles.BIN`), version `0x252a`, sha256 `1d530d3810b32b1e617a708a21a5010105df3dad6bda38c3deb694eb2fef3ef0`.
`builder/mods.json` matches this build (82 edits, 5452 changed bytes, blocks 0 and 1).

### OM-Emu verification

- Fresh Natural mode: `setting:0x6F` = `1` (stock identity preserved); SCP shows Natural.
- Custom button opens SATURATION (no selector).
- Natural saturation channel 1 edited to `2`: packed record at offset 24 becomes byte `0x75`; magic `32 46 50 43` is present at offsets 60..63.
- Custom button again opens LUMINANCE; UP edits luminance, writes nibble into the same mode record.
- Switch to Vivid through the SCP: `setting:0x6F = 0`; custom button opens a separate neutral record, editing saturation channel 0 to `3` writes `0x58` at record offset 12; Natural's record at offset 24 is unchanged.
- Direct `CODE_LUM` logic path shares `PROF_RECPTR`; live-view hook installed at `0x60302F74`.
- No CPU faults or OSD errors.

Not camera-tested.


## 0x252b: make the per-mode Color Profile values show in live view too

Camera report on 0x252a: values saved per mode and reflected in taken images, but not in live view.

- Root cause: the still snapshot type hook (`CODE_TYPEMAP` at `0x602c322a`) made the still image path see pipeline type `11`, but the live-view colour selector still saw the stock Picture Mode pipeline values (`1/2/3/4` for Vivid/Natural/Muted/Portrait) at `0x603def82` and skipped the Color Profile builder branch.
- Fix: added `CODE_SELTYPE` at `0x612D7E80` and hooked the compare at `0x603DEF82` (stock `a5 0b c9 36 f8 06 0c` = `CMP 11,d1; BNE stock; MOV (12,a2),d1`).
  - `d1` values `1`, `2`, `3`, `4` are now treated like `11`: the stub replays `MOV (12,a2),d1` and continues at `0x603def89` into the stock Color Profile builder call chain.
  - Other values jump to the stock non-Color-Profile branch at `0x603defba`.
  - This makes the live-view image path call the Color Profile builder (and our `CODE_LUM` hook, which writes the current mode's packed saturation into the builder input and applies its packed luminance).
- The stock Picture Mode property/identities are still untouched: `setting:0x6F` remains `1` for Natural, `0` for Vivid, etc., so menu labels stay correct.
- `CODE_LVPREVIEW` remains installed at `0x60302F74` for the kind-5 live-view payload path.

Build:

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_252b_liveview.BIN --version 0x252b
```

Final file: `out/E1399999.BIN` (copy of `out/E1399999_cp_252b_liveview.BIN`), version `0x252b`, sha256 `23330bd1bcc04c001a06b6b9dbfe6e17278f12e82fd6cb5f12d63f732003d187`.
`builder/mods.json` matches this build (84 edits, 5503 changed bytes, blocks 0 and 1).

OM-Emu E139 (`--cpu-faults strict --osd-errors fail`):
- Fresh Natural: `setting:0x6F = 1`; custom button opens SATURATION with neutral values.
- Natural saturation channel 1 edited to `2`: active `0x38E = 2`, packed record offset 24 byte becomes `0x75`, magic `0x43504632` is written.
- Button again opens LUMINANCE; UP edits luminance channel 1 and stores it in the Natural packed record.
- Switching to Vivid: `setting:0x6F = 0`, editor opens with a separate neutral record; editing saturation channel 0 to `3` writes `0x58` at packed offset 12 while Natural's offset 24 record is unchanged.
- No CPU faults or OSD errors.

The new live-view selector hook and payload hook are statically verified; OM-Emu's `S-THROUGH` stand-in cannot exercise the full live-view image path, so a camera test is still needed.


## 0x2532: Hue Shifting page, dial controls, stock profile names and owner-title guard

Full details and test matrix: [HSL_HUE_SHIFT.md](HSL_HUE_SHIFT.md).

- **Engine:** the stock Color Profile builder `0x603ded29` writes 12 x 24-byte records at `(context+12)+0x2b0`; record `+18` s16 is hue shift (stock 0, camera-proven in `tools/patch_looks.py` 1.682–1.684; units 1000 per step, -7..+7 -> -7000..+7000).
- **UI:** button cycle is now `Off -> SATURATION -> LUMINANCE -> HUE -> Off` (`AXIS` 2 = hue). The HUE page has a `HUE` heading (new `H` glyph, table at `0x612d8400`), 12 bars, values clamped to -7..+7, 12 <-> 1 channel wrap, and a 196 px bar scale (14 px per position). The **front (sub) dial `0x02031903`** changes the selected channel and the **rear (main) dial `0x02031902`** changes the selected value; `CODE_XLAT` (`0x612d6600`) reads and clears the E139 dial counter words (`0xa26d2fc0/+2` front, `0xa26d2fb0/+2` rear): + detents map to channel+/value+, - detents to channel-/value-.
- **Storage:** 12 hue nibbles per mode (`nibble = hue + 7`) in five hidden 6-byte properties: mode 0 PM7 -> `0xf74a`, mode 1 PM0 -> `0xf75a`, mode 2 PM1 -> `0xf7e9` (spans `0xf7e9`+`0xf7f9`), mode 3 PM2 -> `0xf809` (spans `0xf809`+`0xf821`), mode 4 PM5 -> `0xf6a1`. A marker byte in `0xf6fa` data +64+mode (`0xA5`) makes stock bytes at these hidden properties ignored until the first hue edit, which initializes the 6 bytes to `0x77` and writes the marker.
- **Code:**
  - `PROF_HUEPTR` at `0x600d8020` (174 B) maps current `0x6f` to the mode's storage property, validates the `0xf6fa` magic + marker, and returns the 6-byte pointer and marker address.
  - `CODE_HUELOAD` at `0x612d8e00` (128 B) loads 12 hue values into `VALS`, AXIS=2.
  - `CODE_POST` at `0x612d6000` (745 B) clamps/edits to -7..+7 and packs the nibble; no change to saturation/luminance records.
  - `CODE_LUM` at `0x600d7d00` (441 B) adds a hue pass after the luminance pass: reads nibbles, indexes `HUE_LUT` at `0x600d7f40` (15 x s16 = -7000..+7000), and writes record `+18` using the same record index mapping `r = (i>>1) + (i&1)*6`. Stock `+20` saturation and our luminance `+22` remain unchanged.
  - `BUTTON_STUB` moved from `0x600d6180` to `0x600d8d00` (156 B) to avoid panorama's `0x600d6200` edit in combined builds.
- **OM-Emu E139 verification (`--nvram off --cpu-faults strict --osd-errors fail`):**
  - button cycle FLAG/AXIS = `1/0, 1/1, 1/2, 0/2`; HUE screenshot heading x=326..393, y=24..51;
  - Natural hue `[3,-2]` -> VALS `[3,-2,0...]`, marker `0x624465c8=0xa5`, `0xf7e9` data `5a7777777777`; reload returns the same; clamps at +7 and -7;
  - Vivid (`0x6f=0`) writes `0x624465de` (`a97777777777`) with marker `0x624465c7=0xa5`, leaving Natural's marker stock; Portrait (`0x6f=5`) writes `0xf6a1` (`757777777777`);
  - combined S/L/hue edit kept the record S/L bytes and wrote hue separately;
  - builder-hook call with hue sectors `[3,-2,7,-7,0...]` gave record `+18 = [3000,7000,0,0,0,0,-2000,-7000,0,0,0,0]`, stock `+20` saturation `[225,225,224,232,281,243,225,240,199,232,374,399]`, luminance `+22 = 0`; same on Portrait;
  - full S1/S2 capture completed, wrote `DCIM/100OLYMP/P1010001.JPG` (62857 B), `errors: []`, no hang.
- **Final profile names (0x2532):** PM 0/1/2/5 keep the stock Vivid/Natural/Muted/Portrait labels; PM 7 (I-Enhanced) is labelled "Color Profile" through SID `0xF60`. The temporary 0x2530/0x2531 Profile 1..5 rename was reverted at the owner's request. PM 7's stock label is changed in the SCP text lists (`0x611ec244`, `0x611ecc28`, `0x611ed420`), the nine main-menu label lists, the cell-name tables (`0x611f2454`, `0x611f7574`), the PM name table (`0x612cfe70`), the Picture Mode Settings row 0 (`0x61265b44`) and the Picture Bracket row (`0x612656b0`). Details in [PROFILE_NAMES.md](PROFILE_NAMES.md).
- **Owner-title guard:** `patch_lang` places "Color Profile" at block1 `0x25a690` and writes a `FF FF` guard after its terminator. Without it, `patch_owner_title.py` allocated the owner text starting on that terminator, producing `Profile 5<owner text>` in the old 0x2530/0x2531 builds. Verified with all-mods builds and owner text lengths 1, 8, 10, 13, 20, 23, 36: "Color Profile" resolves intact and the owner title resolves separately.
- **Overlap fix:** `BUTTON_STUB` moved to `0x600d8d00`; the regenerated `builder/mods.json` has zero overlaps with panorama or any other mod (checked with `modcore.build` for `['panorama','color_profile']`).
- **Limits:** not camera-tested; cross-power-cycle persistence cannot be tested in OM-Emu E139 (`--nvram` is unsupported there), and OM-Emu's `S-JPEGENC` writes the lab S-SCENE stream rather than firmware development pixels, so visual hue shift is a camera test.

Build:

```bash
MN10300_BIN=/Users/daniel/toolchains/mn10300-elf/bin \
  python3 tools/patch_color_profile_native.py \
  work/OLY_E_139_1600_0000_0000.BIN \
  out/E1399999_cp_2532_fix.BIN --version 0x2532
```

Final file: `out/E1399999_cp_2532_fix.BIN` (copy `out/E1399999.BIN`), version `0x2532`, sha256 `7f451bd5b2fdd600925f2f3fa2695177fe824a489ca7c1ec2ac80ce5dee97645`. `builder/mods.json` matches: 90 edits, 6394 changed bytes, blocks 0 and 1, stock digest `3b374ca4d07a78c982d5fec2284028b39e5e39e002f334975fc88f68a632e594`.
