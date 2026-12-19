# ART Gradation across shooting modes

Status: **static analysis + OM-Emu call harness; this pass adds no camera
test** (existing camera results recorded in the repo are cited as such).
Firmware: stock E-M1 Mark III 1.6 (`OLY_E_139_1600_0000_0000.BIN`,
sha256 `4f9ea315…a09aac`), runtime main-block base `0x60021020`.
Nothing was flashed; the emulator runs the stock image with a blank store.

Related: `ART_GRADATION_CONTROL.md`, `ART_GRADATION_STORAGE.md`,
`ART_GRADATION_PASSES.md`, `ART_GRADATION_LIVEVIEW.md`, `ART_GRADATION_SCP.md`,
`ART_FILTER_MENU.md`, `MENU_SYSTEM.md`, `ART_STYLE_EDITOR.md`.

## 1. Short answer

The ART Gradation control is **not per-mode code**: it rides one shared tone
selector (`0x603df05c`) that runs when an image job of a certain type is
parameterised. So the question per mode is: *does that mode build an ART job
that goes through the selector, and does its `job+1797` still hold the ART tone
value?*

* **Applies (still-derived ART jobs):** single still, silent (electronic
  shutter), Pro Capture, ART bracketing (per output), High Res Shot once ART is
  unlocked (`hires_art` patch). The composite modes (Live Composite, focus
  stacking) very likely apply it to the saved still, but their merge step is
  not traced.
* **Does not apply:** High Speed / slow-fast-motion movie (the manual fixes
  Gradation at Normal, and ART itself is forced to Natural for the restricted
  movie qualities), HDR 1/2 (ART forced to Natural), multiple exposure (most
  ART filters forced to Natural).
* **Unknown:** normal-speed movie. ART is allowed there, but the movie
  parameter path has its own Gradation field and no call into the tone
  selector was found; the movie SCP does not offer a Gradation cell.

## 2. How the control is applied: one shared selector

Everything below is runtime addressing.

```text
setting 0x69 MODE_TONE (property 0x8eb9/0, Auto 0x9961/0)
  -> snapshot +26054 (Gradation) / +26056 (Auto)      0x6147b458 / 0x6147b444
  -> style +5524                                      0x60419068 (builder 0x60418d51)
  -> job +1797                                        0x60381eb0 (builder 0x60381c95)
  -> tone selector 0x603df05c, read at 0x603df14e      hook site of art_gradation
```

Facts that bound where this can happen:

* The selector has exactly **one caller**, the wrapper `0x603df605`
  (call sites `0x603df6a3` and `0x603ca2cc`; verified by a full-image xref
  sweep).
* `0x603df6a3` is reached from the imgpro parameter stage dispatcher
  `0x603d9c31` only for descriptor type `0`/`0x10` with variant `1` or `2`
  (ART types: `0x603e02eb` / `0x603e031e` -> `0x603dff6b` -> `0x603df665`).
  The type `3` and `4` handlers (`0x603e0348`, `0x603e0366`, `0x603e03ba`,
  `0x603e03d2`) do **not** call the tone stage.
* `0x603ca2cc` is the direct style-builder call in the light-view/display
  parameter code (`0x603ca2a1`).
* Inside the selector the ART path is gated on the job key `0x01VV00MM` with
  `MM` in `100..124` (`0x64..0x7c`, check at `0x6147e23f`). Hidden codes
  `0x59..0x63` do not consume their Gradation slot (ART_GRADATION_PER_FILTER).
* ART has **one** Gradation slot for every filter and variant: `0x69` ->
  `0x8eb9/0` (ART_GRADATION_STORAGE §5). So in a bracket every output uses the
  same Gradation value.

## 3. Mode availability facts

### 3.1 Where the camera allows an ART filter

`MODE_COLORTONE` (0x6f) has a 32-rule restriction record at `0x60492848`
(rules `0x60476160`). The relevant conditions, with names read from block 2
(`0x20403f0`, stride 52):

| Rule | Condition | Effect |
|---:|---|---|
| 0 | `MODE_MOVIE`(0x2c)=1 AND `MODE_IMAGE_QUALITY_MOVIE`(0x2b7)=8 | every ART filter -> Natural (1) |
| 2 | `MODE_MOVIE`=1 AND `0x2b7`=7 AND `MODE_QUALITY_MOVIE_CUSTOM_MOVIE_PLAY_SPEED`(0x2df)=100 | ART filters kept |
| 3 | `MODE_MOVIE`=1 AND `0x2b7`=7 | ART filters -> Natural |
| 5/6 | `MODE_BRACKET_HDR_HDR`(0x257)=1 / 2 | every ART filter -> Natural |
| 7 | `MODE_PIXSHIFT_SR`(0x2f2)=1 | ART filters -> Natural (stock; `hires_art` makes this identity) |
| 17 | `MODE_MULTI_EXPOSURE`(0x70f)=1 | most ART filters -> Natural |
| 18/19/20 | `MODE_BRACKET_MENU`(0x25b)=1 AND WB / WB-G / ISO bracket | ART filters -> Natural |
| 21 | `0x25b`=1 AND `MODE_BRACKET_MF_ONOFF`(0x357)=1 AND `MODE_FOCUS_STACKING_ONOFF`(0x529)=1 | ART filters -> Natural |
| 30 | `0x25b`=1 (no other term) | ART filters kept |
| 31 | `0x257`=3 | ART filters kept |

The value names of `0x2b7` (movie quality) and `0x257` (HDR) are not decoded in
this repo beyond the setting names, so this document does not equate a value
with "high-speed" or "HDR1"; it records the conditions exactly.

### 3.2 Where the Gradation UI exists

* `MODE_TONE` (0x69) has **no record at all** in the restriction table: no
  mode forces the *setting* to Normal through that mechanism.
* In ART mode the SCP tone cell is not shown at all: slot 21 is the Art Effect
  hybrid setting (ART_GRADATION_SCP §2, ART_TONE_SLOTS §6).
* In movie mode the SCP has a different ring without a Gradation cell
  (`0x335, 0x6f, 0x60e, 0xcc1, 0x122, 0xa2, 0x2b7, 0x689, 0xf1, 0x66`;
  MENU_SYSTEM §4.1), and the tone group is hidden when `0x60e08e10` (movie or
  expanded contrast) is true (ART_TONE_SLOTS §6.2).
* The manual (owner-supplied): Gradation is fixed at Normal for high-speed
  movie recording. That is the only mode the manual names.

## 4. Mode matrix

Verdicts: **APPLIES** = the ART tone value reaches the selector for that job
(proven or structurally forced); **LIKELY** = the job is still-derived but the
final composite was not traced; **NOT** = no ART tone, or Gradation forced
Normal; **UNKNOWN** = the path exists but the tone stage was not traced.
"Selector" is the `0x603df14e` hook site.

| Mode (ART active) | ART selectable? | Selector runs? | Curve used? | Verdict | Evidence |
|---|---|---|---|---|---|
| Single still (P/A/S/M) | yes | yes | yes | **APPLIES** | ART chain §2; camera tests (1.716/1.719/1.740) show Gradation curves reach live view and photos; ART_GRADATION_CONTROL |
| Silent (electronic shutter) | yes | yes | yes | **APPLIES** | Silent is a shutter/drive setting on the same `StlTake` record (`0x602b93af`), no separate image job |
| Pro Capture (pre-buffer) | yes (no rule) | yes (per frame) | yes | **APPLIES** (inferred) | Capture uses the continuous records `HsContTake/Wait/Rdy/End` (`0x602bc659…`); every frame is a still job |
| ART bracketing (ART BKT) | yes (rule 30 keeps ART when `MODE_BRACKET_MENU`=1) | per output | yes, same shared value for every shot | **LIKELY APPLIES** | Each bracketed output is an ART variant; but PM code `0x05` (ART BKT) is outside the selector's `100..124` range, so the per-variant reprocess must carry a real ART key (unproven) |
| High Res, stock | **no** (rule 7 -> Natural) | - | - | **N/A** | `0x604761d0` rule 7 |
| High Res, `hires_art` patch | yes | yes (develop of the composite) | yes | **APPLIES** (Gradation untested) | Camera 1.622: JPEG gets filter colour/tone, effect pass skipped (patch_hires_art; ART_STYLE_EDITOR §"Not editable yet"); no Gradation restriction for `0x2f2` in the rule table |
| Movie, normal speed, ART kept (rule 2) | yes | **not found** | unknown | **UNKNOWN** | Movie parameter code `0x6032xxxx` has no call to the selector (xref sweep); it copies Gradation to its own block (+0xc20, `0x6032b404`); movie SCP has no Gradation cell; manual fixes Normal only for HS movie |
| Movie, HS / slow-fast / restricted qualities | **no** (rule 0 and others -> Natural) | - | - | **NOT** | Manual: Gradation fixed Normal; rule table §3.1 |
| Live Composite, saved still | yes (no rule) | final still job | yes | **LIKELY APPLIES** | `LvCompTake/End` (`0x602b4f58/0x602b5326`) only run the composite; the saved still is developed as a still. LV preview does **not** update (ART_GRADATION_LIVEVIEW) |
| Focus stacking | conditional (rule 21 only when MF bracket + focus stacking are both on) | per shot / final | yes (inferred) | **LIKELY APPLIES** to the saved still | Multi-shot stills + merge; merge engine is a separate pass that was not traced |
| HDR 1/2 (`0x257`=1/2) | **no** (rules 5/6 -> Natural) | - | - | **N/A** | rules at `0x604761b0` / `0x604761c0` |
| Multiple exposure | no for most filters (rule 17) | - | - | **N/A** | `0x70f` rule |
| Expanded contrast | ART cell hidden | - | - | **UNKNOWN** | tone group hidden by `0x60e08e10` |

## 5. Per-mode notes

### 5.1 Still, silent, Pro Capture

These share the still take records (`StlTake` `0x602b93af`, `StlLiveTake`
`0x602bb037`, `HsCont*` `0x602bc659…`) and the imgpro parameter stage. Nothing
in the rule table singles them out for ART or Gradation, so an ART job built for
one of these frames carries `job+1797` from `0x8eb9` and runs the selector. The
camera evidence for the still path is the existing one (curves reach live view
and photos in picture modes; ART Gradation itself still waits for the ART UI).

### 5.2 Movie

* **ART is allowed only in a narrow movie configuration**: `MODE_MOVIE`=1,
  `MODE_IMAGE_QUALITY_MOVIE`=7 and custom play speed 100 (rule 2). Other
  qualities, HDR time code or shutter-4s combinations collapse every ART
  filter to Natural (rules 0-4).
* The movie parameter code around `0x6032b100-0x6032d200` builds a movie
  parameter block from the picture-mode snapshot. It copies Gradation and its
  Auto flag to block `+0xc20/+0xc26` (`0x6032b404`, `0x6032b412`), and dispatches
  on picture-mode codes 1..124 through the hash at `0x604ed134`. It never
  calls the tone selector - a full-image xref sweep finds no reference to
  `0x603df05c` or `0x603df605` anywhere in `0x6032xxxx`.
* The identity of that builder as the movie path is inferred from its
  neighbourhood (the `PRM_MODE_MOVIE_PS` parameter name is registered at
  `0x6032d0e0`), not proven by a task label.
* Consequence: no call into the tone selector was found in the movie
  parameter builder. If the movie record job is later parameterised through
  the shared imgpro stage (`0x603d9c31`) the hook could still run, but that
  step is not traced. Whether the movie ISP turns the copied Gradation byte
  into a tone curve is likewise not decidable statically here. The manual's
  statement (Normal for HS movie) and the absent SCP cell say the practical
  control is fixed in movie; a camera test has to show whether the stored
  value still changes normal-speed movie output. The lab cannot settle it
  either: in an E139 OM-Emu session the movie image path is a stand-in
  (S-CPU2 / S-RECIMAGE / S-JPEGENC), so a breakpoint on `0x603df14e` sees
  nothing even while Movie mode is active.

### 5.3 High Res Shot

* Stock: rule 7 forces every ART filter to Natural, so there is no ART job and
  no ART Gradation. `hires_art` re-points that rule's map to an identity map.
* With `hires_art` (camera 1.622): the art filter is selectable, and the saved
  JPEG gets the filter's colour and tone but not the effect modules. The
  pixel-shift sequence (`iseq_pixshift_sr`, `PixShiftSrEnd` take record 28,
  `0x602bdadc`; handheld record 32, `0x602bdd1b`) composes Bayer frames and
  then develops the composite through the normal imgpro stage - the same stage
  that owns the tone selector.
* The ART snapshot builder sets `+26054` from `0x8eb9` for any ART picture-mode
  code, and no restriction forces `0x69` to Normal in High Res. So on the
  composite job `job+1797` is the ART tone value and the hook returns the
  selected curve. The tone/colour part is camera-proven; the Gradation
  selection itself is not.

### 5.4 ART bracketing

ART BKT is picture-mode entry `0x05` (validator raw 5 -> GUI 3 -> code 5),
outside the selector's ART range `100..124`. The bracket driver varies the
filter per shot (known), and each output is processed as an ART variant. The
selector is shared and reads the same `0x8eb9` slot for every ART filter, so:

* if the per-shot job key carries a real ART code (`0x0101..0x0103 00 64..7c`),
  every shot gets the same Gradation curve;
* if a job is built with the literal PM code `0x05`, the selector's ART branch
  does not run and the shot keeps its fixed art curve (the same limit as the
  hidden codes `0x59..0x63`).

Which key is used per bracket output is not traced; a camera test with
ART BKT + High Key (count the outputs and compare their tone) settles it.
Gradation is **one shared value** for all filters, so it cannot vary per shot.

### 5.5 Live Composite

`LvCompTake` (`0x602b4f58`) prepares the composite context once and the
per-frame code only advances counters (ART_GRADATION_LIVEVIEW §3). The
composite preview therefore keeps whatever tone parameters were prepared at
LV start - the same staleness that makes ordinary ART live view ignore a
Gradation change. The saved still is a separate still job, so it gets the
current value. No ART-specific step is in the `LvComp` records.

### 5.6 Focus stacking and HDR

* Focus stacking: the rule table collapses ART only when `MODE_BRACKET_MENU`,
  MF bracketing and focus stacking are all on (rule 21); otherwise an ART
  filter can be active. The individual shots are still jobs; the merge is a
  separate engine (`recordMediaFocusStacking` per MOD_CANDIDATES). Gradation
  applies to the shots and almost certainly to the final develop, but the
  merge pass itself was not traced.
* HDR: `MODE_BRACKET_HDR_HDR` values 1 and 2 map every ART filter to Natural
  (rules 5/6), so ART Gradation has no meaning in HDR 1/2. Value 3 keeps ART.
* Multiple exposure (0x70f) also forces most ART filters to Natural (rule 17).

## 6. What needs a camera test

1. **Normal-speed movie with an ART filter**: set ART + High Key (and one
   extended curve with `art_gradation`), record a short clip, compare frames.
   This is the only way to decide the UNKNOWN row. Check also whether the
   movie SCP/menu ever exposes Gradation (it should not, per section 3.2).
2. **High Res + ART + High Key / Low Key / extended curve**: one change per
   flash, with `hires_art` + `art_gradation`. Confirms that the composite job
   carries `job+1797` (section 5.3).
3. **ART BKT + High Key**: count the bracketed outputs and compare their tone;
   confirms that per-variant jobs carry a real ART key (section 5.4).
4. **Live Composite + ART + High Key**: change Gradation before the composite
   and during it; check the preview (expected stale) and the saved still
   (expected current).
5. **Focus stacking + ART + High Key**: check the merged still.
6. **Silent / Pro Capture + ART + High Key**: sanity check of the "same still
   job" inference (cheap: one shot each).
7. **HS movie with a non-ART picture mode**: confirm the manual's
   fixed-Normal statement (e.g. Natural + High Key should not change the
   clip), and whether the movie quality value 8 of rule 0 is the HS mode.

## 7. Proven vs inferred

Proven (code, tables, lab):

* The selector `0x603df05c` has one caller and is reached only through the
  imgpro stage for type `0`/`0x10` ART variants, or the direct LV style call
  `0x603ca2cc`.
* `job+1797` comes from style `+5524`, which comes from snapshot `+26054`,
  which the ART dispatch fills from `0x8eb9/0`.
* ART has a single shared Gradation slot; ART BKT is PM `0x05`, outside the
  selector's ART range.
* The `MODE_COLORTONE` restriction rules for movie, High Res, HDR, multiple
  exposure and bracket combinations (section 3.1).
* The movie SCP ring has no Gradation cell; the tone group is hidden in movie
  mode.
* High Res with `hires_art` applies ART colour and tone to the JPEG
  (camera 1.622).

Inferred:

* That still-derived modes (silent, Pro Capture, ART BKT, Live Composite,
  focus stacking) reach the selector with the ART value, because they reuse
  the still job machinery.
* That the `0x6032b1xx` parameter builder is the movie record path (from its
  neighbour `PRM_MODE_MOVIE_PS`), and that its `+0xc20` Gradation copy is what
  the movie ISP consumes.

Unknown:

* Whether the movie ISP applies the copied Gradation byte as a tone curve.
* Which key each ART BKT output uses.
* Whether the focus-stacking merge and Live Composite final develop preserve
  `job+1797` (expected yes, not traced).
