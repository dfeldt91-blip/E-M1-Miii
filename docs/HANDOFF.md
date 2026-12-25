# Handoff: HSL colour editor for the E-M1 III

Written 2026-12-20 to restart the work in a fresh session. Start by reading
this file, then `docs/PENF_EDITOR_PORT.md`, `docs/OSD_12CH_EDITOR.md` and
`docs/HSL_SCREEN_DESIGN.md`.

## Goal

An on-camera editor for the 12 colour sectors of the Color Profile (pipeline
11) on the E-M1 III: edit saturation (then hue/lightness), see it in live view
and photos, save it. The UI must be our own - **no reuse of the Color Creator
screen/state/items** (no state 53, no event `(33,48)`, no `0x267/0x268`, no
wheel renderer).

## Where it stands

Verified in OM-Emu (E139):
- Our own OSD panel draws inside the camera's OSD flush: 12 bars + selection
  highlight on layer 2, bar widths from settings `0x399+i`. Hook `0x60cfaf21`.
- The HSL value plumbing works through the stock settings getter/setter:
  sector selection maps `0x267`-style ring input to the sector, the bar writes
  `0x399+sector`.
- The event-processor editor logic worked in one build: DOWN opened, UP/DOWN
  selected, LEFT/RIGHT changed values, MENU closed.

Verified on the camera (by the owner):
- Pipeline 11/12 Picture Modes appear and show in live view
  (`out/E1399999_hsl_pipeline11.BIN`, version `0x1730`).
- Several input builds rebooted: the entry stub clobbering `d1`, the getter
  using a shared scratch word, the setter redirect, and the button-function
  action. Treat every extra hook as needing a camera round.

Not done:
- A working INFO toggle into our own (non-creator) UI on the camera.
- The wheel port.
- The faithful PEN-F editor port.

## Key addresses

### E-M1 III 1.6 (runtime base 0x60021020; blob B 0x60c6c000)

- OSD draw family: `GPISetPalette 0x60cfaf38`, dot `0x60cfb0cb`, line
  `0x60cfb198`, rectangle `0x60cfb2a3`, block copy `0x60cfb4a0`,
  bitmap `0x60cfb60c`, char `0x60cfb718`, update `0x60cfb921`.
  Batch start/end `0x60844c49` / `0x60844cbe`. OSD flush function
  `0x60cfaec3`; update driver `0x60cfae82`.
- Rect call: `d0=x, d1=y, a1=w, a0=vinfo`, stack at 4/8/12 (SP_caller) =
  `h, colour, layer`; terminal `RET [d2,d3,a2,a3],92`.
- Layer vinfo: layer 2 `0x621f009c` (`0xafca0000`), layer 0 `0x621f00dc`,
  layer 1 `0x621f011c`. Plane 1152x768, stride 1152, buffers `0xD8000` apart.
- GUI state machine: name registry `0x612a9a90` (18 x 12 B
  `{u16 id,u16,u32 name,u32 sub}`), SS class table `0x61185140` (19 x u32),
  state object `0x6233adb0`, manager pointer `0x61e8bec8`, current state word
  `0x61e8bee0`.
- Dispatch formula (verified live): `index = N*ordinal + (ID_ST-1)` with
  `N = descriptor+0`; u8/u16 matrix at descriptor `+8` (format flag `+28`),
  u32 handler table `+12`, entry table `+20`, post table `+24`.
  `UDF01` is a multiply (verified in the emulator).
- SS_REC descriptor `0x61254400`: N=5, ordinal bound 58, matrix `0x612542b4`,
  handlers `0x61254220`, entry `0x612543d8`, post `0x612543ec`.
- Screen/widget framework: class registry `0x60f90170` (512 x 8 B
  `{class id, handler}`), lookup `0x60d1e18e`; picture widget class `0x8003`
  (handler `0x60d1e317`, ctor `0x60d33714`, config `0x60d33a49`); child
  descriptors 88 B; children at screen `+0x318`.
- Settings get/set `0x602ca6a5` / `0x602ca855`; property map `0x604e4d90`.
- Keys: raw -> EV translator `0x608d377e`, table `0x60b7b6f0`. Raw codes:
  INFO press `0x02001205`, UP `0x02000005`, DOWN `0x02000006`,
  OK `0x02000004`, main dial `0x02031902`, sub dial `0x02031903`.
  GUI message map `0x611925fc`. Event processor `0x60cf9ba1`, call site
  `0x60cf9bb2`.

### PEN-F 3.1 donor (base 0x60021020, resource block 0x61481020)

- Editor class: vtable `0x60f6eda0`; constructor `0x60cafeed`; init
  `0x60caffc9`; method `0x60caff12`; dial accessors `0x60cb039c`/`0x60cb03a8`.
- Model: `+48` 12 values; `+100` profile id; `+120` axis/row; `+122` sector;
  `+124` 13-handler dispatch; `+180` match flag.
- 12 sector records `0x60f6ccd4` (56 B each: `{u32 key, 13 handlers}`, keys
  `0x5b 0x85 0x5e 0x88 0x60 0x8a 0x5f 0x89 0x5c 0x86 0x5d 0x87`).
- Key/flag table `0x60f6eab4`; slot timing `0x60f6ea9c`; initial values
  `0x6161ad08` (12 x `0x3f3f`); event list `0x60f6ea2c`.
- Settings: getter `0x602b9da3` -> core `0x602bad44`; setter `0x602b9f33` ->
  core `0x602badc5`. Façade `0x607355e9` (vtable `0x609a4660`, `+0` set
  `0x607363b3`, `+8` get `0x607359ef`). Property map `0x603fa180`.
  Item `0x38a` holds the id of the value being edited.
- Registration chain: SCP Color Profile tile + OK -> `0x60cda26f` ->
  `0x60cd0242` -> record `0x60f7f1ac` -> pending id `0x1b` ->
  dispatcher `0x60c72f5b` over table `0x60f3b798` (44 x 8 B), entry 17 =
  `{0x1b, 0x60cafecc}` -> `0x60cafecc` -> constructor.
- Wheel: kind start `0x60c17337` (pointer `0x60e048f4`); kind `-20` =
  `0xffec`; kind table `0x60fb0c2c` (8 x 8 B `{u16 kind, u16, u32 type}`);
  `-20` row `0x60fb0c64` type 4; type-4 renderer `0x60ac9500` loads atlas 1
  (1024x512) and atlas 2 (512x512); sheet fetch `0x60aca9ec`, size table
  `0x60d68448`; seven sheets: 512x512, 1024x512, 512x512, 64x512, 256x256,
  512x512, 1024x512.
- Dependency profile of the editor range: 101 calls to settings façade
  `0x607355e9`; wrappers `0x60d13be2` (ctx/get) and `0x60d13bbb`
  (ctx/get/ctx/set), where `0x60be8d1a` turned out to be a global context
  getter at `0x6160cbf8` (not a lock - re-derive), `0x60bcb817` get,
  `0x60bcb7a1` set; GUI framework targets `0x60d107fe`, `0x60d1075c`,
  `0x60d10726`, `0x60d157f8`, `0x60950a5a`, `0x60bb5033`.

## Next steps

1. Re-derive the PEN-F "lock" `0x60be8d1a`: it reads/writes the global
   `0x6160cbf8` (a context pointer). Map that context to the E-M1 III.
2. Make `SS_REC` sub-state 6 dispatch: the matrix extension is understood
   (`index = N*ordinal + ID_ST-1`), entry/post run only on a transition, and
   a forced transition via a runtime stub returning `0x0206` did not hit the
   entry yet - debug that in the emulator.
3. Port the donor model into the state's handler: selector `0x38a` semantics,
   12 sector records, axis `+120`, match flag `+180`, slot timing.
4. Wheel: add the `-20`/`-23` kind rows and the atlas sheets to the E-M1 III
   (renderers already exist).

## Environment notes

- OM-Emu: `~/om-emu`, `node emu/bin/session.js --model E139 ...`. Tokens:
  `wait:MS`, keys, `main_dial:+N`, `sub_dial:+N`, `read:/write:/dump:`,
  `call:FN:frame=MASK/SIZE,...`, `trace:ADDR`, `shot:FILE.png`.
- The lab refuses builds whose changed container bytes overlap one of its
  stand-in hook PCs (`PatchHooked`), even when the expanded bytes there are
  stock. It cannot run hooks in a recompressed blob.
- Background servers do not stay alive here; use scripted sessions.
- Firmware: E-M1 III `work/OLY_E_139_1600_0000_0000.BIN`; PEN-F
  `~/om-emu/unpacked/E122/`.
- Toolchain: `/Users/daniel/toolchains/mn10300-elf/bin` (export `MN10300_BIN`).
- Tools: `tools/patch_osd_editor.py` (OSD draw + input probes),
  `tools/patch_hsl.py` (engine hook), `tools/patch_profile_modes.py`
  (pipeline 11/12 enablement), `tools/patch_ss_hsl_state.py` (SS_REC state 6),
  `tools/patch_hsl_menu.py`, `tools/patch_hsl_button.py`,
  `tools/patch_hsl_editor.py` (creator-screen vehicle, abandoned).
- Builds in `out/`: `E1399999_profile_modes.BIN`,
  `E1399999_hsl_pipeline11.BIN` (0x1730), `E1399999_pipeline11_panel.BIN`
  (0x172f), `E1399999_osd_editor.BIN`, `E1399999_hsl_editor_172a.bin`,
  `E1399999_osd_info.BIN`, `E1399999_osd_pair.BIN`.
