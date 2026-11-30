# Third live-view INFO screen — research note

Status: **all camera-tested builds failed**. Renderer, v1, v2, v3 and v4 must not be flashed. v5 is built but **not camera-tested**; there is still no validated INFO-picker image.

Goal: extend the **normal INFO-button cycle** in live view so it goes

```
live view (OSD)  ->  live view with no OSD  ->  NEW screen (placeholder text now, custom mod settings later)
```

"Page" here means an INFO display mode/screen reached by the INFO key, **not** the SCP/Live Control INFO editor popup at `0x60e7e4e1`.

## Runtime image conventions

- Stock source: `OLY_E_139_1600_0000_0000.BIN`.
- Runtime image base `0x60021020`; file offset = address − `0x60021020`.
- Working image used for all addresses below:
  `/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/em1iii_rt.bin` (size `0x19fffc0`).

## PROVEN: INFO key path in live view

| What | Address | Evidence |
|---|---|---|
| Key-handler table header | `0x60f4ef60` | records from `0x60f4ef70`; descriptor `0x60f4f090` = `{0x5600, 0x60f4ef70, 0x12}` |
| INFO entry | `0x60f4ef80` | event `0x0100002b`, args `1,1`, handler `0x60ccdfaa` |
| Handler | `0x60ccdfaa` | logs `changeLvInfoDispByInfoKeySubAppStateShootingAssist` (`0x60f3b6e2`) |
| Cycle core | `0x60cce024` | logs `changeInfoDispSubAppStateShootingAssist` (`0x60f3b715`), calls `0x60cce0e0(obj, 1)` |
| Setting-ID selector | `0x60cb2dac` | mode `0`→`0x1c`, `1`→`0x1c3`, `2`→`0x63`, `3`→`0x343` |
| Get value | `0x60cb1b1e(sid)` | generic settings getter, vtable slot `+8` |
| Next / previous value | `0x60cb19ef(sid)` / `0x60cb1a31(sid)` | generic settings walker, vtable slot `+0`, direction `1`/`2` |
| Post-change | `0x60cb2dd5`, `0x60cb3e89` | called by `0x60cce0e0` after the value is written |

`0x60cce0e0` is the important function:

```
sid = 0x60cb2dac(mode)
if 0x60cb4127() == 1:
    old = get(sid)
    set(sid, next(sid))        // d2 == 1  (INFO forward)
    // or set(sid, prev(sid))  // d2 == 2
    new = get(sid)
    if new == 21:        0x60cba55c
    else:                0x60cba39e
    if old == 21:        0x60cba61b
    0x60cb2dd5(); 0x60cb3e89()
```

The value `21` (`0x15`) is special-cased. It is the last GUI value in the still/movie INFO validator lists (see below), so it is almost certainly the terminal/special display mode.

The event id `0x0100002b` is strongly inferred to be the physical INFO key; `EV_PRESS_INFO_KEY` is at `0x60b06c32` with pointer `0x60b08e74` in the key table at `0x60b08e30` (id `0x58`). This link is **inferred**, not symbolically proven.

## PROVEN: validator records for the INFO settings

Record layout (20 bytes): `u16 sid, u16 0x0080, u32 values, u32 alt, u16 bytes, u16 elemsize, u32 tail`.

| SID | Meaning | Validator | Value list | ALT (GUI values) | entries |
|---|---|---|---|---|---|
| `0x1c` | `MODE_RECINFO` (stills LV) | `0x604da6e0` | `0x604bba34` | `0x604ae788` | 8 × 64 B |
| `0x1c3` | `MODE_F_INFO` | `0x604da960` | `0x604bdff4` | `0x604ae9e4` | 8 × 64 B |
| `0x343` | `MODE_RECINFO_MOVIE` | `0x604dac58` | `0x604c30f4` | `0x604aeef4` | 4 × 64 B |

Stock `0x1c` / `0x1c3` (identical):

```
raw  = [0x01, 0x00, 0x11, 0x12, 0x0a, 0x10, 0x0d, 0x13]   (u32 at each 64-byte entry)
gui  = [0x04, 0x03, 0x13, 0x14, 0x0d, 0x12, 0x10, 0x15]   (u32 per entry)
```

Stock `0x343`: raw `[0x00, 0x11, 0x12, 0x13]`, gui `[0x03, 0x13, 0x14, 0x15]`.

`0x1c` validator bytes at `0x604da6e0`:

```
1c 00 80 00 34 ba 4b 60 88 e7 4a 60 00 02 40 00 00 06 00 00
```

The value entries are almost entirely zero: only the first u32 is meaningful. The ALT list is the GUI value per entry (same convention as every other validator in this firmware).

The cycle order is **not** simply the literal order of these arrays: `0x60cb19ef`/`0x60cb1a31` call a generic settings-walker virtual method with only `(sid, direction)`. PROVEN walker chain:

```
0x60cb19ef / 0x60cb1a31
  -> vtable slot 0
  -> 0x608d6178 / 0x608d611e
  -> 0x602ca693 / 0x602ca68a
  -> 0x602cb74c / 0x602cb5f9
  -> 0x602dbf0b / 0x602dbed0
  -> 0x602dc389
```

`0x602dbf80` derives `count = bytes(+0xc) / elemsize(+0xe)`; `0x602dc5bb..0x602dc5de` applies index `+1` / `-1`. **Inferred (not yet proven on camera):** a correctly formed 9th 64-byte validator record will be enumerated by this walker and therefore adds an INFO cycle step.

## PROVEN: Rec_Info_Viewer consumes `MODE_RECINFO`

- Generic GUI settings getter `0x60d00909(sid, dst)` reads a raw setting value through an object at `0x6233f77c` and caches it by sid.
- Two call sites read `0x1c` in the viewer:
  - `0x60e51530` (chooses `0x343`/`0x1c3`/`0x1c` by mode first), storing into an object field around `+0xc8c`.
  - `0x60e51cd0`.
- Pattern-selection function bounds: **`0x60e513ff` .. `0x60e51c86`**; caller `0x60e506b9`.
- Object fields used by it (all PROVEN):

  | Offset | Size | Meaning |
  |---|---|---|
  | `+0xc04` (`3076`) | u32 | draw gate flag (`0` = draw all; `1` = whitelist per draw method) |
  | `+0xc08` (`3080`) | u32 | dispatch value; this is what the "pattern" log prints |
  | `+0xc0c` (`3084`) | u32 | stored pattern passed in `d2` to the draw helpers |
  | `+0xc8c` | u32 | raw INFO setting value read via `0x60d00909` |

- Log string `Setting displayinfo this->pattern = %d` at `0x6122eff4` has exactly one xref: `0x60e51c72`. It logs **`+0xc08`**, not `+0xc0c` — the log name is misleading.
- Debug strings ` 4 MODE_SIMPLE_DISP_OFF ` (`0x6122f085`) and ` 3 MODE_SIMPLE_DISP_OFF ` (`0x6122f0d6`) are logged from `0x60e51dc2` and `0x60e51e3a`. They label display modes 3/4 but do **not** prove the on-screen content; treating those as the no-OSD views remains **inferred**.
- A key/value table at `0x61224170` (17 × 8 B, `{u32 key, u32 out}`) maps a `rec_info_mode` byte to a display type; lookup helper `0x60e08ee0(dst, key, count, table)`. Keys include `0x64..0x6f` → outputs `2, 8..18`; small keys `1,3,5,0x1e,0x3c` → `5,3,4,7,6`. Table `0x61224158` (6 × u32) holds `{0x19, 0x1a, 3, 0x2d, 0x2e, 0x2f}` and is checked against the pattern at `+0xc0c` at `0x60e51f08`.
- Early clears at `0x60e5140a..0x60e51431`: `+0x424`, `+0xc0c`, `+0xc20`, `+0x428`, `+0x42c`.

### PROVEN: raw INFO value → `+0xc08` override

Final override at `0x60e51beb..0x60e51c2c`:

| raw value | final `+0xc08` |
|---:|---:|
| `0x03` | `0x02` |
| `0x13`, `0x14` | `0x19` |
| `0x15` | `0x25` |
| other | `0x02` |

`raw == 0x15` additionally sets `+0xc04 = 1` and `+0xc0c = 0`. Other branches assign `+0xc0c` values including `0x14`, `0x16`, `0x17`, `0x1a`, `0x15`. This is the key reason adding a validator entry alone will probably not produce a visually distinct screen: most raw values collapse to `+0xc08 = 2`.

### PROVEN: draw dispatch and gating

- `+0xc08` dispatch table: **`0x6122f834`**, decoded range `4..44`; dispatch code `0x60e51d66..0x60e51d95`.
- `0x6122f74c` / `0x6122f7f0`: byte-like tables controlling `d2 = 13` vs `d2 = 10/11` paths.
- Draw-parameter methods pass `+0xc0c` in `d2` to helpers:

  ```
  0x60e51ff9 -> 0x60e5f131     0x60e52272 -> 0x60e5f3e7     0x60e525eb -> 0x60e5f694
  0x60e5207e -> 0x60e5f185     0x60e522f8 -> 0x60e5f474     0x60e52697 -> 0x60e5f6ea
  0x60e52103 -> 0x60e5f1e1     0x60e523c3 -> 0x60e5f4a9     0x60e5293d -> 0x60e5f726
  0x60e52195 -> 0x60e5f360     0x60e524a0 -> 0x60e5f5d3     0x60e52995 -> 0x60e5f8b1
  0x60e52a27 -> 0x60e5f920     0x60e52a76 -> 0x60e5fa31
  ```

- Gate behavior in vtable methods such as `0x60e52003`: rejects `(2409,a2) == 0xfe`; checks `(1060,a2)` against `0`, `0x10`, `0x16`; rejects some `+0x5f0` values; draws when `+0xc04 == 0`. When `+0xc04 == 1`, `+0xc0c` must appear in a per-method whitelist (example whitelist `0x61224214` for `0x60e52003`).

### Text drawing primitives — status

- API label table: `0x60b40a68 = "drawFont"` → `0x6088a06a`; `0x60b40a74 = "drawBitmap"` → `0x6088a120`.
- `0x6088a06a` checks `d0 >= 4`, uses `a0` as an argv-like pointer table, parses `(12,a0)` with `%d` (`0x60b45081`), calls `0x60843740`, which eventually calls `0x60c7531e`. `0x6088a120` wraps `0x60843599`. These are SDK/API-style wrappers, **not** a proven simple `drawString(text)` call.
- Viewer slot 0 at `0x60e51c89` uses `0x60ce71e9` with format string `0x6122f01b = "[Rec_Info_Viewer::Battery]:%d"` — closest internally used formatted-text path, signature unresolved.
- `0x606e94f1` is debug/printf-like, not a drawing primitive.
- **No clean direct `drawString(text_ptr)` primitive has been proven.**

## Recommended extension shape (not yet implemented)

**Recommended: data-only validator extension first, then targeted draw-path edits.** The safest place to add another controllable INFO cycle step is the `0x1c` validator, not the key handler or draw engine.

### Step 1 — add the 9th cycle value (data only)

Concrete edit sites:

```
0x604da6e4  values pointer, currently 0x604bba34
0x604da6e8  ALT pointer, currently    0x604ae788
0x604da6ec  byte count, currently     0x0200  -> 0x0240 for 9 entries
```

- Copy all 8 existing 64-byte value records from `0x604bba34` into a new free-space values array, append a 9th record at offset `+0x200`.
- Copy the 8 ALT entries from `0x604ae788` (4 bytes each, 32 B total) into a new free-space ALT array, append a 9th GUI value.
- Repoint `0x604da6e4` / `0x604da6e8`; change the halfword at `0x604da6ec` from `0x0200` to `0x0240`.
- Precedent: `tools/patch_looks.py::unhide()` does exactly this for setting `0x6f` (validator `0x604da7bc`, new list `0x600d62e0`, new ALT `0x600d5b00`, hook stub `0x600d5b80`).
- **Limitation (INFERRED):** this alone will probably not create a visually distinct screen, because the final `+0xc08` override maps most raw values to `2`.

### Step 2 — make the new value render something new

Concrete secondary edit sites:

```
0x60e513ff..0x60e51c86     raw/pattern selection function
0x60e51beb..0x60e51c2c     final raw-value -> +0xc08 override
0x6122f834                 +0xc08 jump table
0x6122f74c / 0x6122f7f0    d2 selection tables
0x60e5f131..0x60e5fa31     draw-param helpers
0x61224214                 example +0xc04==1 whitelist used by 0x60e52003
```

This path is much riskier: the helper sweep still contains unresolved indirect calls and the whitelist is per draw method.

### Alternatives considered

- **Hook the cycle core:** intercept `0x60cce0e0` (or `0x60ccdfaa`) to substitute a custom value on the final press. Avoids validator tables but still needs a renderer.
- **Repurpose an existing pattern:** if a viewer pattern is unreachable from the INFO cycle, replace its draw handler with a stub. Cheapest, but needs a confirmed free pattern (currently unproven).

### Free space found (all `0xff`)
- `0x600d8010` — `0x7ff0` bytes (cleanest documented range; now claimed by `patch_look_library.py`).
- `0x600d24f0` — `0x5b10` bytes.
- `0x607f1884` — `0xd77c` bytes before blob A; the patch draft uses `0x607f2000`.

## Experimental patch draft (camera-tested: FAILED / unsafe)

**Do not flash either image from this section.** Camera test 2026-11-28: after normal boot and a few
seconds of live view, the screen goes blank except the exposure scale. INFO press or returning from
gallery leaves the GUI unresponsive to all buttons and the power button; only a battery pull recovers
it. The live-view image continues to track the lens, so the control/GUI task is wedged rather than the
sensor/display path. This invalidates the GUI-22 renderer-pattern approach.

`tools/patch_info_third_screen.py` is the first full build attempt. It makes the data-only cycle
extension and, by default, a small renderer hook. `--data-only` builds the validator change alone as
a control.

Command:

```
python3 tools/patch_info_third_screen.py OLY_E_139_1600_0000_0000.BIN OUT.BIN
python3 tools/patch_info_third_screen.py OLY_E_139_1600_0000_0000.BIN OUT_DATA.BIN --data-only
```

| Edit | Address | Change |
|---|---:|---|
| `0x1c` validator pointers/count | `0x604da6e4` | values `0x604bba34` → `0x607f2000`, ALT `0x604ae788` → `0x607f2240`, bytes `0x0200` → `0x0240` |
| new value records | `0x607f2000` | 8 stock 64-byte records + `{u32 0x14, zeros}` |
| new ALT entries | `0x607f2240` | 8 stock GUI values + `22` (`0x16`) |
| renderer hook | `0x60e51bcb` | 5-byte `JMP 0x607f2300` replacing the GUI-22 → `+0xc08 = 46` path |
| renderer stub | `0x607f2300` | sets `+0xc04 = 0`, `+0xc0c = 26`, `+0xc08 = 26`, resumes at `0x60e51be8` |

Why pattern 26: it is a key in both draw tables (`0x6122f834`, `0x6122f74c` → `d2 = 10`) and is not
one of the ordinary final patterns (`2`, `25`, `37`) seen for stock `0x1c` values. The stub deliberately
clears `+0xc04` so the per-method whitelist should not suppress the new pattern.

Free-space choice: `0x607f2000..0x607f2300` is inside the verified all-`0xff` padding before blob A
(`0x60803000`) and is within the MN103 `dc JMP` range of both hook sites. It is distinct from the
claimed `0x600d8000+`, `0x600d9000+`, and `0x600dc000+` mod areas.

Built test images (do not flash):

- full: `sha256 8f2149cbb98a8fad27ef93cd82f7ba78e79571ae39f2962909797b4c79be6ff3`
- data-only: `sha256 2d3c52553e6fed0b07964aea8c713b4cddd89f0748b95202f6bb26e533e34335`

Observed failure and interpretation:

1. The hook at `0x60e51bcb` is reached during ordinary live view, not only from a deliberate INFO
   press. The blank state appears automatically a few seconds after boot.
2. Pattern 26 was a bad choice. It is a key in the status/label dispatch table at `0x6122f834`; the
   handler `0x60e51d97` and its fall-through path do not form a complete INFO screen.
3. Writing `+0xc04 = 0` and `+0xc0c = 26` mutates persistent viewer state. `+0xc0c` is cleared at
   function entry (`0x60e51412`) and is a scratch/handoff field, not a stable draw pattern. The stale
   value appears to leave the GUI callback unfinished.
4. Live view keeps updating because the sensor/display path is separate from the wedged GUI task.
5. The data-only build is also unsafe: stock code maps GUI 22 to pattern 46, which has no normal draw
   entry, so adding GUI 22 to the cycle can trigger the same class of blank/hang.

Next approach: `tools/patch_info_color_creator_v2.py`, below.

This patch does **not** add custom text or settings UI yet. It is a distinct-screen scaffold.

## Color Creator fallback patch

### v1: FAILED / do not flash

`tools/patch_info_color_creator.py` was camera-tested and failed: INFO press reboots the camera
after about one second. Three bugs were found by static review afterward:

1. The hook compared the walker's validator ID (`0x1c`), not the current raw INFO value.
2. Extending the `0x1c` validator list itself is unsafe (same lesson as the first renderer experiment).
3. The stub returned with `RET 4`; the cycle core `0x60cce0e0` is called with `regs=f0, imm8=14`
   and must return with `RET f0 14`.

Do not flash its image (`b1a162cd9922e6e0e6eabfe7638fc2862908bd9b1659b417d065bffbf8e96b47`).

### v2: FAILED / do not flash

`tools/patch_info_color_creator_v2.py` leaves the validator table and `Rec_Info_Viewer` untouched.
It hooks `0x60cce103`, after the cycle core has read the current raw INFO value into `d0` and
confirmed a forward press (`d2 == 1`). When the current GUI value is `0x15` (the last stock `0x1c`
entry; raw value `0x13`), the stub reproduces the stock Color Creator sequence exactly:

```bash
python3 tools/patch_info_color_creator_v2.py OLY_E_139_1600_0000_0000.BIN OUT_CC_V2.BIN
sha256 OUT_CC_V2.BIN  # 7a1626ab86618b21bf6fb8909c5fc6c89da651796dd2393ac1d2c454c31ebf55
```

| Edit | Address | Change |
|---|---:|---|
| cycle hook | `0x60cce103` | replaces `MOV d3,d0; CALL 0x60cb19ef` with `JMP 0x607f2500` |
| stub | `0x607f2500` | if `d0 == 0x15` and `d2 == 1`: `0x60ed7ee1(2)`, `d2=1`, `a3=8`, `0x60ed53f2(33, 48)`, `RET f0 14`; otherwise reproduce the original instructions |

Behavior to test: normal INFO cycling should be unchanged until the last stock INFO value is
reached. The next forward INFO press should open the classic Color Creator screen (GUI state 53)
without changing the stored INFO value. GUI 22 and `Rec_Info_Viewer` state are never touched.

Built image: **do not flash**.

- sha256 `7a1626ab86618b21bf6fb8909c5fc6c89da651796dd2393ac1d2c454c31ebf55`

Camera test: the camera reboots on the **first** INFO press, before Color Creator appears.
The trigger was wrong: `0x15` is the INFO-off state, not the last visible INFO view. Do not
use this image.

### v3: FAILED

`tools/patch_info_color_creator_v3.py` fixes the trigger and defers the GUI post:

- Hook A `0x60cce103`: if the current GUI value is `0x10` (last visible `0x1c` entry; raw `0x0d`)
  and the press is forward, skip the `0x60cb19ef` advance so INFO does not wrap to off.
- Hook B `0x60cce05c`: after the cycle core has returned to its caller, if `a2` is still `0x10`,
  save `a2`/`a3`, post the stock Color Creator path, restore `a2`/`a3`, then reproduce the
  original finalize call.

```bash
python3 tools/patch_info_color_creator_v3.py OLY_E_139_1600_0000_0000.BIN OUT_CC_V3.BIN
sha256 OUT_CC_V3.BIN  # 153cb3ff553d9107ba078daebc420f6af6254643e2ae2a400fc66246dd26bb64
```

Built image (not flashed): `em1iii_info_cc_v3.BIN`

- sha256 `153cb3ff553d9107ba078daebc420f6af6254643e2ae2a400fc66246dd26bb64`

Camera test: the camera reboots. Together with v1 and v2, this rules out posting the Color Creator
GUI state from the live-view INFO path. Do not use this image.

Static review after the test found an additional v3 bug: at `0x60cce05c`, `a2` is the caller's GUI
object pointer, not the INFO value. The new INFO value is returned in `d0`, and v3 also skipped the
normal `0x60cb19ef` advance. The corrected trigger is post-advance `d0 == 0x15` (the wrap from the
last visible GUI value `0x10` to INFO-off), with the cycle itself left untouched.

### v4: FAILED / do not flash

`tools/patch_info_color_creator_v4.py` takes a different route. Static tracing confirms the stock
picker opener is a **direct GUI post**, not an app event:

```text
0x60ed7ee1(2)          # editor-request global = 2
0x60ed53f2(33, 48)     # PostEventToCA -> GUI state 53
```

No picker-specific `Set_Event` app event was found; all 30 direct `0x602eb305` call sites use
`0x02020002`. v4 therefore keeps the GUI post out of the live-view INFO handler and moves it into
the GUI/draw task:

| Edit | Address | Change |
|---|---:|---|
| INFO hook | `0x60cce05c` | if the normal cycle returns `d0 == 0x15`, write magic `0x5a5a5a5a` to scratch `0x61ea7000`; then reproduce `MOV 3,d0 / MOV a3,a1 / MOV a2,a0 / CALL 0x60cce17d` and resume at `0x60cce065` |
| INFO stub | `0x607f2800` | 32 bytes, no GUI call |
| GUI hook | `0x60e51403` | in `Rec_Info_Viewer` pattern selection, jump to stub before `MOV d0,(28,SP)`; resume at `0x60e51408` |
| GUI stub | `0x607f2900` | if scratch == magic: clear it, set editor-request `0x61ea1270 = 2`, set `d2=1`, `a3=8`, `d0=33`, `d1=48`, call `0x60ed53f2`, restore all saved registers from a 64-byte frame, then reproduce the five original bytes |

The GUI hook is reached during ordinary live view, so the post happens from the same broad GUI-task
context used by the stock SCP state machine. Register save/restore covers `d0..d3` and `a0..a3`;
the 64-byte reservation also keeps `PostEventToCA`'s own `(16,SP)`/`(20,SP)` stack arguments away
from the saved registers. The INFO hook does not clobber the object pointers used by the finalizer.

Scratch RAM `0x61ea7000` has no literal reference in the 1.6 runtime; a scan of every 4-byte word
in `0x61ea6f00..0x61ea71e0` found none. This is still an experimental choice; if it turns out to
overlap a heap/dynamic buffer reached only by computed pointers, the camera test will reveal it.

```bash
python3 tools/patch_info_color_creator_v4.py OLY_E_139_1600_0000_0000.BIN em1iii_info_cc_v4.BIN
sha256 em1iii_info_cc_v4.BIN  # 8e4a9cdfb0cafe798e509280ac6b88930c57843d4d6081ccef02db060fd47bd3
```

Camera test: **constant restarts**. Do not use this image.

- `em1iii_info_cc_v4.BIN`
- sha256 `8e4a9cdfb0cafe798e509280ac6b88930c57843d4d6081ccef02db060fd47bd3`

Expected behavior had been: normal INFO cycling unchanged until the final visible `0x1c` view (`GUI
0x10`, raw `0x0d`); the next forward INFO press advances to the normal INFO-off value and then
opens the classic Color Creator / Gradation picker (GUI state 53). The stored INFO value is not
modified by the patch.

Interpretation: the restarts happen **during boot**, before any INFO press. The likely cause is the
`d0 == 0x15` predicate in the INFO hook firing during boot/initialization when the stored INFO value
is already INFO-off, so the picker post runs before the GUI is ready. This does not yet prove that
the GUI-draw post itself is unsafe.

A tighter trigger would check the transition inside `0x60cce0e0` instead: at `0x60cce157`, `d0` is
the new GUI value and `a2` is still the old GUI value. Requiring `old == 0x10` and `new == 0x15`
would exclude boot-time states where the value is already `0x15`.

Original test plan: keep `OLY_E_139_1600_0000_0000.BIN` as stock recovery and have a fresh
battery-ready power source available. Flash only if you accept the risk. If the camera reboots,
hangs, or shows a blank GUI, recover with battery pull and restore stock.

### v5: BUILT, NOT CAMERA-TESTED

`tools/patch_info_color_creator_v5.py` keeps v4's GUI-task post route but tightens the INFO-side
handshake to a real cycle transition. It hooks `0x60cce150`, replacing the final getter call and
`RET f0 14` with a jump to a stub. At that point `d0` is the setting ID and `a2` is the **old** GUI
INFO value (set at `0x60cce0fd` and preserved across the intervening calls). The stub calls the
same getter `0x60cb1b1e` with the same calling convention, then writes the v4 magic only when:

```text
old a2 == 0x10   (last visible 0x1c INFO view)
new d0 == 0x15   (normal forward wrap to INFO-off)
```

Otherwise it returns with the stock `RET f0 14` and no handshake. The returned `d0` is preserved
across the handshake write by using `d1` for the magic. This should exclude the v4 boot-time case
where the stored value is already `0x15` and no INFO transition occurred.

Runtime edits:

| Edit | Address | Change |
|---|---:|---|
| INFO hook | `0x60cce150` | replace `CALL 0x60cb1b1e; RET f0 14` (10 bytes) with `JMP 0x607f2a00` + pad |
| INFO stub | `0x607f2a00` | 39 bytes; check `a2 == 0x10`, call getter, check `d0 == 0x15`, set scratch, return |
| GUI hook | `0x60e51403` | unchanged from v4: `JMP 0x607f2b00` |
| GUI stub | `0x607f2b00` | unchanged from v4: consume scratch, set editor-request `2`, post `(33,48)`, restore regs |

Build:

```bash
python3 tools/patch_info_color_creator_v5.py OLY_E_139_1600_0000_0000.BIN em1iii_info_cc_v5.BIN
sha256 em1iii_info_cc_v5.BIN
```

- sha256 `c3a8080ce89970a1ff52f6389625f2e58db3ad80a7fe2369603916e80ad56c56`
- filename is intentionally plain; this image has **not** been flashed or camera-tested.

Verification performed: block checksums pass, runtime rebuild round-trip matches, all four runtime
edits are the only differences, stubs decode to the intended instructions and branch targets, and
the only literal references to scratch `0x61ea7000` in the patched runtime are the three inside the
new stubs.

Test plan (only if explicitly approved): keep `OLY_E_139_1600_0000_0000.BIN` as stock recovery,
keep a fresh battery/power source ready, and confirm stock boot before flashing. Expected behavior
is a normal boot with no picker post; normal INFO cycling unchanged until the final visible `0x1c`
view (`GUI 0x10`, raw `0x0d`); the next forward INFO press advances to INFO-off and then opens the
classic Color Creator / Gradation picker (GUI state `53`). If the camera restarts during boot,
hangs, or blanks the GUI, battery-pull and restore stock; that would rule out this trigger route.

## Open questions / next research

1. Exact mapping from a `0x1c` raw value to `+0xc0c` and then to the final visible OSD content; which value is the current no-OSD live view.
2. The exact high-level signature of the simplest short-string/text draw primitive (no clean `drawString(text_ptr)` has been found yet).
3. Whether `+0xc04 == 1` makes any stock patterns unreachable, i.e. whether a free pattern exists to repurpose.
4. How to place our own short text (language-string slot vs direct glyph drawing).
5. Whether state `0x46` (set by `0x60cce01a` via `0x60cd303f`) is the live-view INFO state, and whether a distinct state is needed for the new screen.
6. Camera-visual behavior of any validator or draw-path extension (built, but not yet camera-tested).

## Related files

- `tools/modcore.py`, `tools/disasm.py`, `tools/mn103/mn103.py` — image/disassembly workflow.
- `tools/patch_info_third_screen.py` — failed renderer-pattern draft (do not flash).
- `tools/patch_info_color_creator.py` — failed v1 Color Creator fallback (do not flash).
- `tools/patch_info_color_creator_v2.py` — failed v2 Color Creator fallback (do not flash).
- `tools/patch_info_color_creator_v3.py` — failed deferred-post build (camera-tested reboot).
- `tools/patch_info_color_creator_v4.py` — failed GUI-task deferred post (camera-tested constant restarts; do not flash).
- `tools/patch_info_color_creator_v5.py` — untested transition-triggered rebuild (build only).
- `tools/patch_looks.py` — validator-list extension precedent.
- `tools/patch_owner_title.py` — language-string replacement precedent.
- `tools/patch_aspect.py`, `tools/patch_cpc_probe.py` — `Rec_Info_Viewer` and GUI-state patch precedents.
- `docs/FINDINGS.md`, `docs/HSL_EDITOR_PLAN.md`, `docs/ASPECT_PATCH.md` — background on the INFO editor and viewer.
