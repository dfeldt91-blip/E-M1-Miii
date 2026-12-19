# Capturing menu / SCP text on E139 in the lab

Status: **probe complete (2026-12-17); works.** The E139 (E-M1 Mark III v1.6)
GUI records every `DrawText` call in the lab's draw log, and the visible text
of a menu or SCP screen can be reconstructed from it after any scripted step.
There is no `session.mjs` token and no debug-API op for it; the route is a
small driver over the supported scripting API (`host/session.mjs`) or
`bin/nav.mjs`'s per-step `texts`. `TextLab` itself is a check-only class and is
not what a session uses.

The lab is ~/om-emu; the E139 firmware is
`fw/OLY_E_139_1600_0000_0000.BIN`.

| What | Result |
|---|---|
| Menu labels (Shooting Menu pages, tab names) | captured on TFT and EVF |
| SCP cell title and values ("Recommended ISO", "Flash Mode", "AF Area", ...) | captured on TFT and EVF |
| `TextLab` bring-up and `GetString` on E139 | runs; string ids resolve |
| `TextLab` `DrawText` on E139 | refused: 10 `BMP_TRANSPARENCY` engine errors |
| `check_text.mjs` on E139 | fails before its first comparison, in its font reference reader |
| `session.mjs` flag / debug op to print text | none |
| Blank white E139 screenshot at menu/SCP | **not reproduced**; both devices compose dark screens with text |
| Mid-session display switch (`lv` / eye) | fails with `H-RESEND` (known E139 limit) |
| Row decoder `0x60e08efa` | really runs while the menu builds rows; 74-byte row, label at +8 |

## 1. Where the text is

The play GUI is `MenuLab extends TextDisplayLab extends GuiMixin(DisplayLab)`
(`src/lab/menu.mjs`, `src/lab/text.mjs`, `src/lab/display.mjs`). Its text
callback records every draw as

```js
{ op: 'text', text, colour, style4, style8, align, margins, edge, box, origin, draw_offset }
```

in `lab.draw_log` (`src/lab/menu.mjs:1416`), on TFT and EVF alike (the same GUI
code draws both). `src/lab/menuwalk.mjs` reads that log:

- `screenTexts(drawLog, [width, height])` - the texts on the screen: the
  `DrawText`s since the text layer's last full clear, a later draw at the same
  place replacing the earlier one, a partial clear removing what it covers;
  each with its box on the GUI canvas.
- `canvasOf`, `rowsOf`, `bandColour`, `cursorOf` - the frame's canvas, a
  list's rows, a row's band colour and the row under the cursor (the menu
  walker uses them).

The Player trims `draw_log` to its last 2000 entries after each step
(`src/lab/play.mjs trim`), so read it right after the step that drew the
screen.

`TextLab` / `TextDisplayLab` (`src/lab/text.mjs`) are for the checks, not for
a session: `checks/check_text.mjs` constructs them directly, and neither
`bin/session.mjs` nor the debug API can load them.

## 2. Working command: a driver over `openSession`

Save this as `/tmp/e139_text.mjs` (Node 22+, no packages). It opens an E139
play session, runs tokens, and after each one prints the visible texts with
their boxes.

```js
// /tmp/e139_text.mjs - visible GUI text of a scripted E139 session.
// Usage: node /tmp/e139_text.mjs 'wait:1500,menu'      (DEV=evf for the EVF)
import { openSession } from '/Users/daniel/om-emu/emu/host/session.mjs';
import { screenTexts } from '/Users/daniel/om-emu/emu/src/lab/menuwalk.mjs';

const s = await openSession({ model: 'E139', device: process.env.DEV ?? 'tft', out: '/tmp/e139text' });
const show = (tag) => {
  const pl = s.player, lab = pl?.session?.lab;
  let size;
  try { size = pl.session.frame('boundary', true).slice(0, 2); } catch (e) { size = [720, 480]; }
  let texts;
  try { texts = screenTexts(lab.draw_log, size); } catch (e) { console.log(`--- ${tag}: ${e.message}`); return; }
  console.log(`--- ${tag}: gui=${pl?.status_doc?.gui_name} frame=${size.join('x')} visible texts=${texts.length}`);
  for (const t of texts) console.log(`  ${JSON.stringify(t.text)} at [${t.box.join(',')}] colour ${t.colour}`);
};
try {
  for (const tok of (process.argv[2] ?? 'wait:1500,menu').split(',')) {
    const r = s.step(tok);
    console.log(`step ${tok}: ok=${r.ok} gui=${r.gui} ${r.error ? 'error=' + r.error : ''}`);
    if (!r.ok) break;
    show(tok);
  }
} finally {
  const sum = s.close();
  console.log('summary ok:', sum.ok, 'failed:', JSON.stringify(sum.failed));
}
```

`session.player` is the `Player` (`host/session.mjs:957`) and
`player.session.lab` is the running GUI lab.

### 2.1 Menu

```sh
node /tmp/e139_text.mjs 'wait:1500,menu'
```

```text
--- menu: gui=SS_MENU/ID_ST_MENU frame=720x480 visible texts=12
  "Shooting Menu 1" at [20,5,699,44] colour 25
  "Set@A019@" at [20,436,699,475] colour 25
  "Reset / Custom Modes" at [101,70,564,109] colour 22
  "Picture Mode" at [101,120,564,159] colour 22
  "@A003@@A024@" at [101,170,564,209] colour 22
  "Image Aspect" at [101,220,564,259] colour 22
  "Digital Tele-converter" at [101,270,564,309] colour 22
  "@A013@/@A014@" at [101,320,564,359] colour 22
  "Intrvl. Sh./Time Lapse" at [101,370,564,409] colour 22
  "4:3" at [484,220,701,259] colour 22
  "Off" at [484,270,701,309] colour 22
  "Off" at [484,370,701,409] colour 22
```

Navigation works the same way; `down` at the bottom of a page moves to the
next tab:

```sh
node /tmp/e139_text.mjs 'wait:1500,menu,down,down,ok'
```

shows `Shooting Menu 2` with `Bracketing`, `HDR`, ... then `Video Menu` with
`@A004@Mode Settings`, ... and the selected row drawn at colour 34 instead of
22.

### 2.2 SCP

From the shooting screen, `ok` opens the SCP; `down` / `right` move the cell
and the title line follows:

```sh
node /tmp/e139_text.mjs 'wait:1500,ok,down,right'
```

```text
--- ok: gui=SS_MENU_LV/ID_ST_MENU_DTL_SCP
  "@A003@Recommended ISO" at [47,51,546,90] colour 28
  ...
--- down:
  "Flash Mode" at [47,51,546,90] colour 28
  ...
--- right:
  "AF Area" at [47,51,546,90] colour 28
  ...
```

The title is the cell the cursor is on: `Recommended ISO` -> `Flash Mode` ->
`AF Area`. That is exactly the "which cell does the menu show" question a UI
probe has to verify.

### 2.3 EVF

`--device evf` works if the session *starts* on the EVF:

```sh
DEV=evf node /tmp/e139_text.mjs 'wait:1500,menu'
```

gives the same labels at the EVF's boxes on a 1024x768 frame
(`"Shooting Menu 1" at [20,5,619,44]`, ...); the SCP works there too.

## 3. Stock command without a driver: `nav.mjs` (menu only)

`bin/nav.mjs` already puts every step's texts in its `session.json`
(`src/lab/nav.mjs:604`):

```sh
cd ~/om-emu
node emu/bin/nav.mjs --model E139 --png none --out /tmp/e139nav 'OPEN DOWN DOWN'
node -e "const s=require('/tmp/e139nav/session.json'); for (const st of s.steps) console.log(st.token, JSON.stringify(st.texts))"
```

This prints the menu pages, but `nav` does not run the camera application, so
the SCP is not reachable from it: `CLOSE` leaves the GUI at
`SS_COMMON/ID_ST_BLACK_SCREEN` and `OK` there does nothing. Use the driver for
the SCP.

## 4. `TextLab` on E139: what it does and what it does not

`TextLab` is not wired into a session, but it can be constructed on E139 with
the checks' environment:

```js
import { labEnv, loadBlock } from '.../emu/checks/lib/env.mjs';
import * as T from '.../emu/src/lab/text.mjs';
const lab = new T.TextLab(labEnv({ resBlock: loadBlock() }), { lang: 'en' });
```

with `OM_EMU_MODEL=E139`. Measured (2026-12-17):

- the bring-up passes: font record 42, strings record 8;
- `get_string` resolves through the firmware's own `GetString`:
  `1020 -> "Setup Menu"`, `2872 -> "@A004@Picture Mode"`,
  `737 -> "Shooting Menu 1"`, `147 -> "Image Stabilizer"`,
  `4414 -> ""` (empty on this body);
- `draw_text` is refused: 10 `BMP_TRANSPARENCY` engine errors
  (`src/lab/osd.mjs drawing_exit`). The real menu tolerates that error code
  (`src/lab/menu.mjs:789-791` allows `BMP_TRANSPARENCY` in the default refuse
  mode), so this is `TextLab`'s exact-expected-errors rule, not a failure of
  E139's OSD.

`node emu/checks/check_text.mjs` with `OM_EMU_MODEL=E139` fails even earlier,
in its independent font reference: `ValueError: pointer 0x002a0025 outside the
blob` (`refs/font.mjs`); the check is written around E143's text fixtures.

## 5. The "blank white screenshot" report

Not reproduced in the current lab (2026-12-17). PNG colour histograms of the
frames the session publishes:

| Session | Frame | Colours | Most common |
|---|---|---|---|
| `wait:1500 menu` TFT | 720x480 | 47 | `#000000` x230510 |
| `wait:1500 menu` EVF | 1024x768 | 47 | `#000000` x512365 |
| `wait:1500 ok` (SCP) TFT | 720x480 | 46 | `#0b0b0b` x115419 |

The screens are dark with light text; the TFT/EVF composites are not blank
white at the menu or the SCP.

The one E139 display path that does fail is the mid-session display switch:
`wait:1500 lv` ends the session with

```text
FirmwareError: H-RESEND on evf: DISPLAY sends [[4, "02000000010101", "0x502cbcdb"]], expected cmd 4 02000000010101 returning to 0xfe3ec117
```

(the known limitation, `FIDELITY-NOTES.md` 7.21's E139 bullet: "E139's EVF
tokens are left out: its display switch stops with H-RESEND"). Start the
session on the device you want (`--device evf`) instead of switching into it.

## 6. Limits of the draw-log capture

- **Inline icons stay as escapes.** `"@A003@Recommended ISO"` is the string as
  the firmware passes it to `DrawText`; `@A003@`, `@A0CB@`, `@A0C6@` are the
  renderer's inline icon tokens, not resolved text. The icon itself is in the
  same log as a `bitmap`/`char` op (or in the frame). Full label text without
  icons is in the resource strings, not here.
- **Dynamic values are already formatted** by the firmware (`"--"`, `"0.0"`,
  `"4:3"`, `"Off"`), so they are what the screen shows, but they are text only:
  the capture does not say which pixels a bar or a highlight covers.
- **Trimmed history.** The Player keeps the last 2000 draw entries, so read
  after each step. If `screenTexts` says "no full clear of the text layer",
  the step's clear has been trimmed; fall back to the raw `draw_log` text
  entries (deduplicated) or reduce the number of steps between reads.
- **No pixels.** Boxes come from the draw calls (origin and draw offset
  applied by `screenTexts`); `canvasOf` maps them to the frame when the OSD
  planes are scaled. For layout questions, the PNG is still the ground truth.

## 7. Fallback: the 74-byte row decoder `0x60e08efa`

Only needed when the draw log is not reachable (e.g. a bare `bin/debug.mjs`
run with no GUI lab). The decoder is documented in
[ART_FILTER_MENU.md](ART_FILTER_MENU.md) section 12 ("12-byte record decoder
layout"): it decodes `{u32 value, u16 type, u16 field, u32 cond}` into a
74-byte row

```text
+0   u16 type
+2   u16 field              (types 3, 8, 7)
+4   u16 field              (types 4, 1, 2, 0xa, 0xb, 9)
+6   u16 enabled flag
+8   66-byte UTF-16 string
```

Verified against E139 v1.6 on 2026-12-17:

- the decoder really runs while the menu builds rows:
  `node emu/bin/session.mjs --model E139 wait:1500 break:0x60e08efa menu`
  stops at `pc 0x60e08efa` (armed at notation `0x50de7eda`; the E139 main
  block runs at `0x60021020`, so notation `0x50de7eda` = runtime
  `0x60e08efa`);
- the disassembly (`tools/disasm.py work/main_runtime.bin 0x60e08f44
  --base 0x60021020`) shows the string branch:
  `ADD 8,a3` (row + 8), a 66-byte memset, resolve through `0x600ee63b`, then
  `CALL 0x60e08fff` with `a1 = a3` (the destination) and `d0` the length.

At the `0x60e08efa` stop the row destination is `*(sp + 0x28)` (the decoder
does `MOV (28,SP),a3`). The stop's record gives `sp` (0x61ae80bc in the probe),
so a read there is a plain numeric read, e.g. `read:0x61ae80e4:4` (it answered
`c47f2362`, the row pointer 0x62237fc4), then `read:0x62237fc4:74` in a second
run (the session is deterministic, so `sp` and the pointer repeat).

Caveat from the probe: the row scratch is shared and its content did not look
like a decoded row after the call, and a trace of the string copier
`0x60e08fff` during the main menu recorded no hits: the main menu's rows did
not take the string branch in this run, so a dump can be empty or stale. If a
row dump is really needed, break at `0x60e08fff` instead, where `a1 = row + 8`
and `d0` is the UTF-16 length, and read `a1` for `2 * d0` bytes; that path is
only taken by rows with a string type.

The draw-log route above is cheaper and needs no address chasing.
