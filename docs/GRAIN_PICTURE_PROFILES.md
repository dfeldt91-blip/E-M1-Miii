# Grain in the picture profiles

Status: **probe complete (2026-12-15); no patch built.** Goal (owner): the
standard picture profiles keep their own Film Grain setting (Off / Low /
Medium / High), edited from an SCP cell. This document records the grain path,
the SCP resources, and the one blocker left: the SCP grid is built at run time
and its layout code is not found yet ([MOD_IDEAS.md](MOD_IDEAS.md) P1).

Probe tool: `tools/probe_grain_profile.py STOCK.BIN` (read-only). Firmware:
official 1.6 (`OLY_E_139_1600_0000_0000.BIN`, sha256 `4f9ea315…a09aac`).

## The grain setting

Setting ids are indices in the block-2 name table; property =
`{u16 property, u16 index}` from `PROP_MAP` at `0x604e4d90`.

| Setting | Name | Validator | Property | Role |
|---|---|---|---|---|
| `0x3ce` | `MODE_MONOCHROME_CREATOR_GRANULAR` | none | `0xf769`/0 | active grain value (read by the image path) |
| `0x3cf` | `MODE_MONOCHROME_CREATOR_GRANULAR_SET1` | type 2, `[0,1,2,3]` | `0xf779`/0 | Mono Profile set 1 grain |
| `0x3d0` | `MODE_MONOCHROME_CREATOR_GRANULAR_SET2` | type 2, `[0,1,2,3]` | `0xf779`/1 | Mono Profile set 2 grain |
| `0x3d1` | `MODE_MONOCHROME_CREATOR_GRANULAR_SET3` | type 2, `[0,1,2,3]` | `0xf779`/2 | Mono Profile set 3 grain |
| `0x3d8` | `MODE_MONOCHROME_CREATOR_LEVEL` | none | `0xf7a9`/0 | active mono level |
| `0x3dc` | `MODE_MONOCHROME_CREATOR_SHADING` | none | `0xf7c9`/0 | active mono shading |

The four values are exactly the hidden SCP labels: 0 Off, 1 Low, 2 Medium,
3 High. The `_SET1..3` lists are the only validators; the active `0x3ce` has
none (it is a mirror value).

## The image path

Every still snapshot builder reads the three active properties into one struct:

| Field | Property | Active setting | Read sites |
|---|---|---|---|
| `+26118` mono level | `0xf7a9` | `0x3d8` | `0x602c3375`, `0x6147d000`, `0x6147f49c` |
| `+26119` grain | `0xf769` | `0x3ce` | `0x602c338b`, `0x6147d014`, `0x6147f4b2` |
| `+26120` shading | `0xf7c9` | `0x3dc` | `0x602c33a1`, `0x6147d028`, `0x6147f4c7` |

A second builder reads the per-set properties with a set index:
`0x6147e1d6` (`0xf7b9[set]` -> `+26118`), `0x6147e1ea` (`0xf779[set]` ->
`+26119`), `0x6147e1fe` (`0xf7d9[set]` -> `+26120`).

So **the grain value is in the snapshot for every picture mode**. What
discards it is the image-parameter (imgpro) builder `0x60418d51`:

```text
60419171  f0 42        MOVBU (a2),d0        ; picture-mode type from +26087
60419173  a0 0c        CMP 12,d0
60419175  c9 26        BNE 0x6041919b       ; not Mono Profile -> skip all three
60419177  5c 14        MOV (20,SP),a0       ; source snapshot
60419179  fa 40 06 66  MOVBU (26118,a0),d0
6041917d  5c 10        MOV (16,SP),a0       ; imgpro parameter block
6041917f  fa 50 ae 15  MOVBU d0,(5550,a0)   ; mono level
60419183  5c 14        MOV (20,SP),a0
60419185  fa 40 07 66  MOVBU (26119,a0),d0
60419189  5c 10        MOV (16,SP),a0
6041918b  fa 50 af 15  MOVBU d0,(5551,a0)   ; grain
6041918f  5c 14        MOV (20,SP),a0
60419191  fa 40 08 66  MOVBU (26120,a0),d0
60419195  5c 10        MOV (16,SP),a0
60419197  fa 50 b0 15  MOVBU d0,(5552,a0)   ; shading
6041919b  ...
```

The parameter-block fields are documented in [FINDINGS.md](FINDINGS.md):
`+5550` mono level, `+5551` grain, `+5552` shading. Type 12 is Monochrome
Profile; the standard profiles are types 7 (iFinish), 1 (Vivid), 2 (Natural),
3 (Muted), 5 (Monochrome) (see [BORDER_PICTURE_PROFILES.md](BORDER_PICTURE_PROFILES.md)).

## The hidden SCP Film Grain item

The first SCP table at `0x611eeb9c` (81 rows of `0x34` bytes, id at `+0`)
contains row `0x3e` at `0x611ef048`:

| Field | Value |
|---|---|
| icon list A | `0x611eb29c`: values 0..3, type 3, icon fields `0x1176..0x1179` |
| icon list B | `0x611eb2cc`: values 0..3, type 3, icon fields `0x1172..0x1175` |
| label list | `0x611eb2fc`: values 0..3, type 4, strings `0xad5..0xad8` |

English strings (block 1): title `0xad4` "Film Grain Effect", values
`0xad5` "Film Grain Effect Off", `0xad6` … Low, `0xad7` … Medium, `0xad8` …
High. The row is fully defined: icons, labels and title all exist.

What is missing is the binding to a setting and the grid entry:

- the 37-record setting→SCP map at `0x611c22b8` (stride 16,
  `{key, pair, index, value}`) has **no** grain-family setting;
- no SCP record points at row `0x3e`, and the SCP does not read the row table.

## Why the hidden item cannot simply be shown (measured)

- **The first SCP table is not the SCP grid.** In the emulator (om-emu,
  E139, stock 1.6), with the SCP open (`OK` from the shooting screen,
  GUI state `SS_MENU_LV/ID_ST_MENU_DTL_SCP`), a 32 MiB + 64 MiB RAM dump
  contains no pointer to any row of `0x611eeb9c` (checked for aspect `0x11`,
  Picture Mode `0x22`, colour space `0x21`, gradation `0x17`, grain `0x3e`,
  rows `0x1b`/`0x1d`).
- **Read watchpoints stay silent.** With the SCP open, watchpoints on the
  grain icon list `0x611eb29c`, the grain label list `0x611eb2fc` and the
  aspect icon list `0x611ead30` record no reads.
- The same is true with **Monochrome Profile active**: `patch_picture_modes
  --repurpose` (e-Portrait -> pipeline 12), then the menu driven to
  `MODE_COLORTONE = 0x14`, then the SCP opened: still no read.
- **The setting→SCP map is not read when the SCP opens** either (watchpoint
  on `0x611c22b8`, 16 bytes, no hit).
- **Adding grain as a component of the Picture Mode does not surface it.**
  `MODE_COLORTONE` (0x6f) component entry `0x60469ca2` was extended from
  `{0x6f, 0x6af}` to `{0x6f, 0x6af, 0x3ce}` in a test build; with the SCP
  open, the grain icon/label lists are still not read. (This matches
  [WB_PER_PROFILE.md](WB_PER_PROFILE.md): a component list is a grouping, not
  per-mode storage.)

So the SCP cell list is built from something other than these static tables
(inferred: from the settings database at run time); the tables above are used
by other pickers (Art wizard, menus). This is the same conclusion as
MOD_IDEAS P1: the grid layout code is not found yet.

## Proposed mod design (after the SCP cell is solved)

5 profiles, one grain value each (owner's choice: standard profiles only,
per-profile value, existing Film Grain cell):

1. **Storage.** Five s8 slots, or one packed u16 (5 x 2 bits), in unused
   profile settings. The WB-per-profile mod already claims `0x38d-0x398`,
   `0x3ce`, `0x3d8`, `0x3dc`, `0x1f3`, `0x433`, `0x434`, `0x43b-0x43d`,
   `0x441-0x445`; grain must not reuse them.
2. **Live value + swap hook.** Keep `0x3ce` (property `0xf769`) as the live
   value the image path already reads. Hook the scalar property setter
   `0x6005fb4d` (same entry the WB mod hooks) for `0x9481` (Picture Mode):
   save `0x3ce` into the old profile's slot, restore the new profile's slot.
   Also save on `0xf769` writes so a grain change survives a power-off without
   a profile change.
3. **Image gate.** At `0x60419171` (10 bytes) jump to a stub that
   - keeps the stock level/grain/shading copies for type 12,
   - copies only grain (`+26119` -> `+5551`) for types 1, 2, 3, 5, 7,
   - does nothing for other types,
   then jumps back to `0x6041919b`. The stub area must be free 0xff padding
   (the existing mods occupy `0x600d2b00`, `0x600d3000-0x600d77d1`,
     `0x600d7c00`, `0x600d9600`, `0x600dc000-0x600df000`).
4. **SCP cell.** Bind row `0x3e` to setting `0x3ce` in whatever runtime table
   the SCP builder turns out to use, and add the map record the SCP value
   display needs.

## Next steps

1. Map the runtime SCP cell list. The emulator can show it: run the SCP under
   the lab's text capture (`emu/src/lab/text.mjs`, `TextLab`) or trace the
   constructor that creates the 5x5 cells; nothing static in the main block is
   referenced by the SCP, so the list must be built in the GUI code.
2. Identify where a cell's setting id and picker id are stored, then add the
   grain cell.
3. Only then build the patch; the image gate (step 3 above) is independent and
   can be tested first.

## Proven vs inferred

Proven (static + emulator):

- the grain setting family, properties, validators and snapshot field sources;
- the imgpro gate `CMP 12` and the `+5550..+5552` destinations;
- SCP row `0x3e` resources: two icon lists and the Off/Low/Medium/High labels;
- the SCP does not read the first SCP table or the setting→SCP map on open;
- the SCP does not read the grain resources even with Monochrome Profile on.

Inferred:

- that `+5551` grain is honoured by the ISP for colour profiles once copied
  (the lab has no image processing for E139);
- that the storage slots will persist (settings-bank behaviour, as with the
  WB mod's slots);
- that the existing Film Grain icons and labels are the right ones for the new
  cell.
