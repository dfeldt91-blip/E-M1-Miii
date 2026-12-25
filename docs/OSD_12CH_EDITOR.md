# OSD 12-channel colour editor: design and bring-up plan

Status: **design only**. Consolidated from `olympus-firmware-notes` and this
repo's traces. No editor build yet. The pipeline-11 enablement build is
`out/E1399999_profile_modes.BIN` (`tools/patch_profile_modes.py`, statically
verified, OM-Emu checked, not camera-tested). Firmware: official E-M1 Mark III
1.6 `OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`). Runtime base
`0x60021020`; blob B `0x60c6c000`.

Related: [COLOR_MONO_CREATOR_TRACE.md](COLOR_MONO_CREATOR_TRACE.md),
[HSL_EDITOR_PLAN.md](HSL_EDITOR_PLAN.md), [VIVID_PICTURE_PROFILE.md](VIVID_PICTURE_PROFILE.md),
[KEY_MENU_PROBE.md](KEY_MENU_PROBE.md), [FINDINGS.md](FINDINGS.md), and the
notes pages `features/pen-f-profiles.md`, `hardware/osd-drawing.md`,
`guides/drawing-to-the-screen.md`, `guides/drawing-your-own.md`,
`firmware/screen-pictures-and-colour.md`, `hardware/graphics-pipeline.md`.

## 0. Goal

An on-camera editor for the 12 colour sectors of the Color Profile (pipeline
11): edit saturation, hue and lightness per sector, see the result in live view,
save it, and open it from our own Picture Mode. It must be our own screen, not
the Color Creator wheel.

## 1. Why a custom editor

- The E-M1 III has **no stock profile editor screen**: state 69 is
  unidentified and nothing posts event-33 param 49 ([FINDINGS.md](FINDINGS.md)
  "Editor search").
- The PEN-F is the only body in the notes with Color Profile editor kinds
  `-20`/`-23`; the E-M1 III kind table has neither
  (`screen-pictures-and-colour.md`).
- The hidden creator-parameter screen (vtable `0x61104df8`, GUI registry part
  `0x604f`) is the intended UI, but the state that requests it lives in RAM and
  its item setting IDs come from a boot-filled table; it needs a RAM dump
  (`COLOR_MONO_CREATOR_TRACE.md` §3.4, §7).
- The Color Creator ring is a **mode applier**: OK commits `0x6f = 21` and
  resets parameters. Redirecting its item IDs does not change that
  (traced batch in `COLOR_MONO_CREATOR_TRACE.md` §6).
- The E-M1 III does have the CC2/Mono wheel renderers (unused, the notes'
  `pen-f-profiles.md`), but that is the wheel route we are deliberately not
  taking.

## 2. Architecture options

| Option | What | Evidence | Verdict |
|---|---|---|---|
| **A. OSD overlay editor** on the shooting screen | draw a panel on a free GUI layer from a periodic hook, handle keys, redraw on change | draw calls and layers read in firmware; boxes/histogram drawn in om-emu; profile-editor widgets ran on camera (notes) | **v1.** No screen-framework work, fastest to bring up |
| B. Dedicated editor screen | new row in the screen hash table `0x60eb8690`, copied constructor and child list | "add a screen" is listed as camera-proven (`drawing-to-the-screen.md` §7) | v2 if the overlay lifecycle fights us |
C. Menu parameter rows | add "Picture Mode Settings" rows bound to the profile settings | menu framework is data-driven; `tools/patch_profile_menu.py` shows the machinery | fallback for value entry, not an OSD editor |
| D. Hidden creator parameter screen | instantiate registry part `0x604f` | requesting state in RAM; item IDs boot-filled | blocked without a RAM dump |

Decision: **A first**. It exercises the same drawing, palette, input and
redraw pieces that B would use, so nothing is wasted.

## 3. Drawing toolkit

### 3.1 The layers

The GUI draws into three 8-bit layers, four buffers each, stride 896 on the
E-M5 III. Entry 127 is transparent. Layer 2 is empty on the E-M5 III shooting
screen and is the safe overlay layer.

| GUI layer | buffer pool | VSC plane | palette |
|---:|---|---|---:|
| 0 | `0x0c00` | OSD2 (DMA13) | 1 |
| 1 | `0x0d00` | OSD3 (DMA14) | 2 |
| 2 | `0x0b00` | OSD1 (DMA12) | 0 |

**Measured on the E-M1 III in OM-Emu (this repo, 2026-12-20):** the OSD plane
is **1152 × 768** (the histogram code's bounds are `0x480`/`0x300`), stride
**1152**, and each buffer is `0xD8000` bytes. The DMA registers hold:

| plane | GUI layer | buffer 0 | vinfo record (buffer 0) |
|---|---|---|---|
| OSD1 (DMA12) | 2 | `0xafca0000` | `0x621f009c` |
| OSD2 (DMA13) | 0 | `0xaf940000` | `0x621f00dc` |
| OSD3 (DMA14) | 1 | `0xaf5e0000` | `0x621f011c` |

Layer 2's four buffers are `0xafca0000`, `0xafd78000`, `0xafe50000`,
`0xaff28000`; its vinfo record is `{addr, format 0, …, u16 1152 at +8, u16 768
at +10}`. The palette arrays are at `0x621f019c` (layer 2) and neighbours.

Each draw call takes a **vinfo** record (16 B): `{u32 address, u8 format, ...,
u16 width at +8, u16 height at +10}`.

### 3.2 Draw calls

| call | arguments | notes |
|---|---|---|
| `drawOsdStart` / `drawOsdEnd` | none | all draws must be inside this bracket; a second start is refused |
| `gpiDrawOsdRectangle` | d0 x, d1 y, a1 w, a0 vinfo; stack h, colour, layer | filled box - our bars, ticks and highlight |
| `gpiDrawOsdLine` | as rectangle | same fill, so a line is a thin box |
| `gpiDrawOsdDot` | d0 x, d1 y, a0 vinfo, a1 colour; stack layer | single pixel |
| `gpiDrawOsdBlockCopy` | src x/y + vinfo, dst vinfo; stack w, h, dst x, dst y, layer | save/restore under the panel |
| `gpiDrawBitmap` | d0 x, d1 y, a0 vinfo, a1 header + 24; stack w, h, table, layer | sector chips, digits, icons |
| `gpiDrawCharactor` | glyph record | use `DrawText`, not this |
| `gpiUpdateDisplay` | d0 0 = show current buffer, else index xor 2 | commits all three layers |

There is **no diagonal, curve or circle primitive**; the engine has fill,
copy, bitmap and palette commands. A 12-channel bar editor needs only
rectangles and text, so this is not a limitation for us.

### 3.3 Known E-M1 III addresses

| item | address | source |
|---|---|---|
| `drawOsdStart` / `drawOsdEnd` | `0x60844c49` / `0x60844cbe` | notes, `osd-drawing.md` |
| `GPISetPalette` | `0x60cfaf38` | located here (§3.3.1) |
| `gpiDrawOsdDot` | `0x60cfb0cb` | located here |
| `gpiDrawOsdLine` | `0x60cfb198` | located here |
| `gpiDrawOsdRectangle` | `0x60cfb2a3` | located here; matches the notes |
| `gpiDrawOsdBlockCopy` | `0x60cfb4a0` | located here |
| `gpiDrawBitmap` | `0x60cfb60c` | located here |
| `gpiDrawCharactor` | `0x60cfb718` | located here |
| `gpiUpdateDisplay` | `0x60cfb921` | located here; matches the notes |
| layer vinfo records | layer 2 `0x621f009c`, layer 0 `0x621f00dc`, layer 1 `0x621f011c` | measured in OM-Emu here |
| pointer table at `0x6233f0c8` | points at GUI arrays (palettes at `0x621f019c` etc.), not at vinfo | measured in OM-Emu here |
| GUI palette 6 (live-view overlay neutral ramp) | `0x6115c3a8` | `tools/patch_lv_overlay_alpha.py`, emulator-checked |
| display-update request (runs ~60 Hz) | `0x601a8363` | `tools/patch_night_red.py`, OM-Emu E139 |

The notes' draw signature (`d0 x, d1 y, a1 w, a0 vinfo; stack h, colour,
layer`) is only the visible head of the E-M1 III callee's frame. Measured
here:

| call | terminal return | meaning |
|---|---|---|
| `drawOsdStart` / `drawOsdEnd` | `RET [],4` | caller allocates 4 bytes of argument space |
| `gpiDrawOsdRectangle` | `RET [d2,d3,a2,a3],92` | 92-byte argument block, not 12 |
| `gpiUpdateDisplay` | `RET [d2,d3,a2,a3],152` | 152-byte argument block |

So a direct call needs the full argument block, not the three words the notes
list. The AM33 `CALL` register mask and stack adjustment must match the
callee's `RET` exactly, or SP is left misaligned and the stub returns into
garbage (seen here: `pc 0x8008`). A `call:@FILE` debug request with
`frame=0xf0/92` and a zeroed stack is the way to probe what the block needs;
`osd_errors` will report refusals.

**What a raw poke cannot show.** Writing pixels straight into an OSD buffer
(`0xafca0000`) is not visible in OM-Emu's composite even with the plane at
100%, the shown palette bank holding opaque white at that index, and the
correct buffer poked. A poke bypasses the firmware's display update, which is
what the lab's VSC model follows. M1 must therefore use the real draw call and
`gpiUpdateDisplay`, not a memory poke.

### 3.3.1 How the gpi entry points were located

Each gpi function logs a format string ("start gpiDrawOsdRectangle X:%d ...").
The strings live in one block at `0x60f7a8bc`-`0x60f7ad00`. Cross-referencing
the **start** of each format string (an `fc c?` `MOV imm32` immediate) gives one
or two sites per function, all in blob B at `0x60cfaf38`-`0x60cfb966`. Each
function ends with a `RET`/`RETF` immediately before the next function's entry,
so the entries are the instruction after the preceding return. Two results
(`gpiDrawOsdRectangle` `0x60cfb2a3` and `gpiUpdateDisplay` `0x60cfb921`) match
the addresses the notes already list, which validates the method.

Note: the histogram widget calls `gpiDrawOsdRectangle` for its bars, which is
why `tools/patch_histogram.py` describes `0x60cfb2a3` as the histogram request
builder. It is the public rectangle draw call; the histogram is one caller.

### 3.4 Palette rules

- A pixel is a palette index; a palette word is `opacity(0..31) << 24 |
  Cr << 16 | Cb << 8 | Y`. Opacity 31 is solid, 0 invisible.
- The GUI reloads palettes per screen, so a screen change can overwrite our
  colours. Pick entries the screen does not use.
- `GPISetPalette` accepts 32 entries on layer 0, all 128 on layer 1, 64 on
  layer 2. It only updates the GUI's arrays; call `gpiUpdateDisplay` after it.
- Layers are double-buffered and the palette bank flips at commit.

## 4. Editor layout

A concrete first design, all rectangles and text:

```
+--------------------------------------------------+
| Color Profile 1          [S] H  L                |   header, axis tabs
+--------------------------------------------------+
| [chip] Yellow          -3  [======|=====    ]    |   row 0 (selected)
| [chip] Orange           0  [=========|===== ]    |
| [chip] Orange-Red      +2  [============|= ]      |
| ... 12 rows ...                                   |
+--------------------------------------------------+
| DIAL value   INFO axis   UP/DOWN row   OK save    |   footer hints
+--------------------------------------------------+
```

- Panel at `(40, 96)`, `430 × 380` on the 896-wide buffer; the rear screen
  shows a 720 × 480 window.
- 12 rows of 26 px. Each row: 12 × 12 chip, name text, a 180 px bipolar bar
  centred at 0 with a 1 px zero tick, and the signed value.
- Selection = 2 px box around the row. Axis tab highlighted.
- Values: saturation −5..+5, hue −7..+7, lightness −7..+7.
- Redraw only the rows that changed; full panel on entry.

Sector order is the firmware's own: yellow, orange, orange-red, red, magenta,
violet, blue, blue-cyan, cyan, green-cyan, green, yellow-green. The sector
table is byte-identical on the E-M1 III, PEN-F, E-M5 III, OM-5 and OM-5 II
(`screen-pictures-and-colour.md`).

## 5. Control flow

```
SCP INFO on our PM  or  button chord
   -> set editor flag, sector=0, axis=0
   -> each 60 Hz display-update hook: if dirty, draw panel, gpiUpdateDisplay
   -> key events update {sector, axis, value[12][3]}, mark dirty
   -> OK: write settings, apply to engine; BACK: clear flag, restore
```

- **Entry.** The SCP INFO handler `0x60e7e4e1` opens Color Creator only for PM
  21 (`CMP 0x15` at `0x60e7e5fb`). Redirect that compare/branch for our PM to
  set our flag instead. A button-function entry is the fallback.
- **Keys.** Keys and dials arrive as control events (notes, E-M5 III: UP
  `0x9004`, DOWN `0x9006`, rear dial `0x9031`, front dial `0x9032`, OK-hold
  `0x903e`). On the E-M1 III the shared raw→EV translator is `0x608d377e`
  with table `0x60b7b6f0`, and GUI message names come from the `sendEvent`
  index map `0x611925fc` ([KEY_MENU_PROBE.md](KEY_MENU_PROBE.md)). Hook the
  shooting screen's key handler, not an interrupt.
- **Suggested mapping.** UP/DOWN = sector; front dial = axis value; rear dial
  = same value (either dial works); INFO = cycle S→H→L; OK = commit; MENU or
  BACK = exit.
- **Redraw driver.** `0x601a8363` runs about 60 times a second and is already
  hooked by `patch_night_red.py` on this body. Draw only when a dirty flag is
  set, so the cost is one flag test per frame.
- **Task context.** Draw from the GUI task, never from an interrupt. A key
  filter must return fast and do no file I/O.

## 6. Storage

36 values are needed. The stock saved settings that already exist:

| Setting | Property | Nominal meaning |
|---|---|---|
| `0x399..0x3a4` | `0xf6fa/0..11` | Color Profile preset 1 (12 saturations) |
| `0x3a5..0x3b0` | `0xf6fa/12..23` | preset 2 |
| `0x3b1..0x3bc` | `0xf6fa/24..35` | preset 3 |
| `0x38d..0x398` | `0xf6ea/0..11` | active 12 saturations (what the image path reads) |
| `0x43c`, `0x441`, `0x442` | `0xf632/7,12,13` | cursor positions |

The HSL plan uses the three 12-value blocks as S/H/L axes. Note the correction
in [COLOR_MONO_CREATOR_TRACE.md](COLOR_MONO_CREATOR_TRACE.md) §2.2: they are
nominally three complete presets, not axes. Since our editor owns the engine
hook, repurposing them is fine, but it should be a deliberate choice (and the
stock Color Profile preset UI would then read our values differently).

Read via `0x602ca6a5`, write via `0x602ca855`. Keep a RAM copy for the live
editor and persist on OK (and on exit if changed).

## 7. Applying the look

Two pieces are needed:

1. **Pipeline 11 must be the active picture mode** so the snapshot carries
   `snap+0x65e7 = 11` and the imgpro builder copies the 12 values into
   `+0x15a2`. The enablement build does this (`out/E1399999_profile_modes.BIN`).
2. **The 12 values must reach the builder.** The active `0xf6ea` block is
   independent storage; selecting a preset does not copy into it. Either sync
   it when a preset is chosen, or hook the builder at `0x603def9a` and write
   our RAM values into `request+0x718` (saturation) and into the output records
   (`+18` hue, `+22` lightness) after `0x603ded29` returns. `tools/patch_looks.py`
   already does the second for fixed looks; making it read our RAM table is the
   increment.

Live view has a preview path too: `0x609ec110` kind 5 packs cursor + 12 values,
`0x603085c6` posts it to the image task. For v1, the per-frame builder hook is
enough - it runs for live view and photos alike (camera 1.682).

## 8. Bring-up milestones

| # | Build | Test | Exit criterion |
|---|---|---|---|
| M1 | draw-only panel: hook `0x601a8363`, draw 12 static bars on layer 2, no input | OM-Emu E139, then camera | panel visible, no glitch, screen otherwise stock |
| M2 | input: hook the shooting screen key handler; sector/axis/value in RAM; redraw on change | OM-Emu + camera | every key moves the right element |
| M3 | engine: builder hook reads the RAM table; live view and photo shift | camera | all 12 sectors and 3 axes visibly change the picture |
| M4 | persistence: read/write the saved settings, survive power cycle | camera | values restored after battery pull |
| M5 | entry/exit: SCP INFO on our PM (or button), clean restore | camera | open/close leaves the camera in the stock state |

### M1 lab results (2026-12-20, OM-Emu E139)

What worked:

- The draw path executes through debug calls with the measured frames:
  `drawOsdStart` (`frame=0/4`) → `gpiDrawOsdRectangle` (`frame=0xf0/92`,
  `d0=50 d1=100 a1=200 a0=0x621f009c`) → `drawOsdEnd` (`frame=0/4`).
  The call records show the OSD stand-ins `obs-rect` and `obs-exec_end` ran,
  and the layer-2 buffer at `0xafcbc232` (x 50, y 100) was filled with `0x1f`.
- This proves the geometry, the vinfo pointer and the call frames are right,
  and that a rectangle reaches the OSD engine.

What did not work yet:

- The written colour index was `0x1f` for every value of the second stack
  word (tried 2, 4, 7, 31, 127). The colour is not that word; its source needs
  tracing.
- `gpiUpdateDisplay` needs a real 152-byte argument block. A zeroed block
  faults (`pc 0x8940`), so the drawn rectangle never reaches a display update.
- A raw plane write (and even setting palette entry `0x1f` opaque in both the
  VSC bank and the GUI palette) does not change the lab's frame. Its VSC
  composite does not re-read OSD memory without the firmware's own update
  path, so visibility cannot be proven by poking.

Next for M1: either trace the 152-byte update block, or hook the firmware's
own display update so the stock update call runs after our drawing. The
latter is likely easier: draw inside the shooting screen's redraw path and
let its update run.

Update, same lab run: the stock update block was captured at a breakpoint on
`gpiUpdateDisplay` (`d0 = 0`, `sp = 0x61ae8264`, 38 words) and replayed after
our draw with `frame=0xf0/152`. It faults at `pc 0x60035aec`: the block holds
transient pointers (`0x62239aa4`, `0x62218008`, ...) and call state that only
exist in the original context. So replaying the block is not the route; the
draw must run inside the firmware's own update path.

Each milestone is a separate flashable build, with `preflash.py` and the usual
restore file before camera tests (see [PICTURE_MODE_PATCH.md](PICTURE_MODE_PATCH.md)
"Before any flash").

## 9. Pitfalls

From the notes' gotchas and our own traces:

- **Picture widgets (class `0x8003`) cache at most 8 states** at object +172.
  A ninth state reads a wild pointer and resets the camera (the emulator hides
  it). Split 12 channels across widgets or draw bars directly.
- **Never extend fixed-size lists or counts the firmware sized itself.**
  Past-the-end writes reset the camera, and om-emu may not show it.
- **A one-off drawing is overwritten** by the screen's next redraw. Draw from
  the redraw path, or redraw on every change with the 60 Hz hook.
- **Palettes are per screen** and double-buffered; set and update together.
- **Opacity blends between layers only**, not within a layer.
- **Touch is dead inside menus/editors**: the touch handler object is null.
  A touch UI needs a hook below the GUI on message `0x9100`.
- **Free space is contended.** `0x600d5a00` (looks/HSL), `0x600d6a40`
  family, `0x600d7000-0x600d7800` (picture modes), `0x600d9000`+ (filename,
  ISO, profile modes) are all claimed by existing patches. Re-map before
  choosing a cave.
- **om-emu is not a boot test.** Use `preflash.py`, and `recovery_reach.py`
  for anything in the boot path.
- **Never read image-engine registers from mod code** (address error freezes
  live view).

## 10. Remaining address hunts

Later idea (not now): make the editor one of the screens the live-view INFO key
cycles through. The panel is drawn every OSD flush while `OPEN` is set, so the
integration is only setting `OPEN` when the cycle reaches our entry and
clearing it on the next - or adding a roster entry. Needs the INFO display-mode
roster address.

| what | method |
|---|---|
| `DrawText` and the menu text context | E-M5 III `0x60c89f5b` / `0x621fd480`; find the E-M1 III twins (the `DrawText` name is not in the E139 image's string block) |
| `osddraw_exec_rect` and the request queue | find the 108-byte request builder / queue call by shape; the notes give E-M5 III `0x60c1f252` |
| gc rectangle helper | E-M5 III `0x60c8ebd9`; find the E-M1 III twin |
| shooting-screen key handler | follow the EV table `0x60b7b6f0` into `sendEvent` and the screen state |
| layer 2 availability on the E-M1 III shooting screen | check the buffer records at runtime |

Until these are closed, M1 cannot honestly be called implemented; the design
above is what the addresses will plug into.

## 11. References

Notes: `features/pen-f-profiles.md` (mode IDs, settings, stock gaps, editor
lessons), `hardware/osd-drawing.md` (draw calls, layers, palettes, input),
`guides/drawing-to-the-screen.md` (screens and widgets, proven methods),
`guides/drawing-your-own.md` (draw batches, animation),
`firmware/screen-pictures-and-colour.md` (editor screens, colour sectors),
`hardware/graphics-pipeline.md` (OSD engine, buffers, update timing),
`reference/gotchas.md` (8-state widget limit and other traps).

Repo: [COLOR_MONO_CREATOR_TRACE.md](COLOR_MONO_CREATOR_TRACE.md),
[HSL_EDITOR_PLAN.md](HSL_EDITOR_PLAN.md),
[VIVID_PICTURE_PROFILE.md](VIVID_PICTURE_PROFILE.md),
[KEY_MENU_PROBE.md](KEY_MENU_PROBE.md), [FINDINGS.md](FINDINGS.md).
