# Reverse-engineering index

This is the index for all reverse-engineering records in this project.
Findings are kept in docs with exact addresses, file offsets, byte sequences,
confidence labels and proven-vs-inferred separation.

Active builds use only the official OM System E-M1 III 1.6 firmware
`OLY_E_139_1600_0000_0000.BIN` (`4f9ea315…09aac`). The older 1.5-based
`E1399999_Focus_Stack.BIN` remains historical reverse-engineering input and is
no longer a supported build base.

A v2 clone pack was camera-flashed: it booted as 1.8, but the new menu/SCP
entries did not appear. The corrected v3 pack was also camera-flashed: it boots
and runs fine, but the four names still do not appear. The Watercolor dispatch
probe crashed on capture and corrupted gallery/live-view state, so Watercolor is
considered unsafe as a test bed. The repurpose proof was camera-tested: names
appeared, but three chain-substituted carriers restarted or froze on capture,
so that recipe is failed and must not be scaled. The full i-Finish build was
camera-tested: the label and monochrome rendering are live, but the decoded
SCP-list patch did not replace the i-Finish settings, so that cell-conversion
route is disproved. A v2 build retargeted GUI 7's setting ID to the Monochrome
on/off setting, but camera testing showed cross-talk and failed to convert the
cells; that route is also disproved. A label-only fingerprint build then proved the
live SCP label IDs for i-Finish and stock Monotone; a v3 build copies the stock
Monotone descriptor group into the i-Finish slot and was camera-tested: labels
changed, but the i-Finish SCP cells and EXIF `Monochrome` identity did not, so
that route is disproved. A v4 build changed the GUI-7 parameter descriptor from
`0x45` to `0x46` and was camera-tested: the SCP cells stayed i-Finish and one
blank options page appeared, so that route is disproved. A v5 build instead
retargeted the five live GUI-7 cell setting IDs and was camera-tested: the
option lists changed to Monotone values but had no effect and the labels stayed
i-Finish, so v5 alone is insufficient. A v6 build applied both v4 and v5 changes
together and was camera-tested: the option lists appeared but had no effect,
Contrast stayed at `-1`, Gradation did nothing, and the strength item still
offered i-Finish sepia/blue values. A v7 build additionally changes two snapshot
variant immediates so GUI 7 is treated as variant `0` instead of Art variant `2`;
it was camera-tested and failed: Contrast and Saturation still did not change,
Gradation was nonfunctional, strength values were still i-Finish sepia/blue,
and stock Monotone reverted to the i-Finish slot (v2-like cross-talk), so that
route is also disproved. The user also confirmed that changing Monochrome II SCP
options changed the original Monotone profile's options and had no independent
image effect, proving the shared setting-ID route is unsafe. A v8 build keeps
the unique i-Finish setting IDs and copies Monotone definitions onto them; it
was camera-tested as a **partial success**: Contrast works and its cell shows
the selected value, Gradation works, the Monochrome setting rows appear, and
the strength list returned to the original i-Finish High/Standard/Low options.
Monochrome Color has three blank options and Color Filter shows a `-2…+2`
scale; both have no image effect. Capture and playback are fine, but the
original Monochrome profile still reverts to Monochrome II, so v8 remains
unsafe despite the setting fixes. EXIF was reported as `Monochrome`, as
expected. A v9 build adds only a `0x6f` alt-list GUI-value swap. Camera testing
showed the settings work as they should and stock Monochrome behaves exactly
like stock, but the cross-talk reversed direction: the revert changed to
Monochrome instead of disappearing. The reverse conversion is now statically
decoded: `0x602dc296` → `0x602dc042` → `0x602dc102` → `0x602dc074` →
`0x60024080` memcmps the full 64-byte validator compound and returns
`ALT[first_match]`. v10 therefore keeps the i-Finish validator compound
`{5,0}` distinct from stock Monotone's `{5,1}` and restores the stock ALT list.
Camera testing passed the main criteria: both modes can be set independently,
stock Monochrome is normal, Monochrome II is B&W, and Gradation and Contrast
work. Known residuals: the i-Finish strength cell still shows, and no usable
color tone/filter options appear. A corrected static decode shows the v10
`map1` values for `0x129`/`0x12a` already equal stock Monotone, but also proves
that v8/v10's `map1` patch loop was off by one u32. Experimental v11 corrects
only the four affected cells; the earlier claim of a missing secondary
`defs2` group was an overlapping-window artifact. v11 is built and statically
verified but not camera-tested. The EXIF path is now traced: `PictureMode` is
numeric tag `0x0520`, and the repurposed slot receives `0x100`
(`Monochrome`), so no literal `Monochrome II` EXIF patch is proposed. See
[EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md),
[IFINISH_FULL_MONO_V9.md](IFINISH_FULL_MONO_V9.md),
[IFINISH_FULL_MONO_V10.md](IFINISH_FULL_MONO_V10.md),
[IFINISH_FULL_MONO_V11.md](IFINISH_FULL_MONO_V11.md) and
[IFINISH_RESIDUAL_TRACE.md](IFINISH_RESIDUAL_TRACE.md). The Vintage curve
probe was camera-tested:
capture and playback work, but the change was not obvious. An extreme Vintage
curve probe is built to confirm whether curve dispatch is visually live.
Probe A put seven distinct pipeline-6 compounds in the standard `0x6f` slots
and was camera-passed: original labels/menu, all seven monochrome,
independent settings, EXIF `Monochrome`, but no six-look picker. Probe B added
Custom virtual IDs to the lower live-cell records and was camera-tested with
no visible change over Probe A; the corrected interpretation is that only
records `0..5` were rewritten from the upper records `9..14`. A corrected
static hook design now supersedes the old broad hook plan. The user approved a
first hook build at version `0x2a00`; it is built, statically verified, and
camera-negative: it boots with the original menu, all profiles remain
monochrome, no six-look/Custom picker appears, each slot keeps and restores its
original settings, and the SCP Gradation cell shows a wrong six-label slice
(blank/Low/Normal/High/blank/Auto) because descriptor counts 4->6 exposed two
empty padding entries in a four-option cell. Static follow-up traced the
missing SCP link to `0x611c1f70 record +4` → builder id `3` → child `+0x40` →
`0x611cab38` key `8` → six-base-look builder `0x60df4964`, and proved that
`0x60e0783f` belongs to the Detail SCP actuator; the exact GUI-value →
selector-child edge remains unproven. The user then explicitly approved a
minimal `0x2b00` build adding the seven SCP selector edits to the `0x2a00`
layers. `E1399999_SevenCustomSlots_v2b00.BIN` was built from official 1.6,
SHA-256 `ad142e821310fdbdfa1246d60d8c233519ecec244ac6f2e8323ff65687d55c4f`,
and passed static verification, but the user reported a **boot loop**. It is
camera-negative and do-not-use. No further build or flash is authorized by the
assistant; versions `0x2a00` through `0x3200` are consumed (bootloop,
camera-negative, unsafe side effects, or missing rendering effect). The next
fresh version must be `0x3300`. The `0x3000` build boots and saves/displays
per-profile values without the `v2f00` side effects, but H/S/M still has no
rendering effect. `0x3100` added a cached-rendering patch but boot looped.
`E1399999_PerProfileTone_v3200.BIN` is an isolation build with only the
direct-helper fixes. It boots and keeps per-profile values, proving the cached
patch caused the `v3100` boot loop; rendering still has no effect and negatives
wrap to `+254`. Static tracing proves the canonical getter/setter, SID cache,
GUI formatter, and curve table are all sign-correct; cached-copy helpers and
GUI converter tables are also eliminated. The exact unsigned read remains
UNPROVEN, and no acceptable low-risk sign-only patch exists, so no `v3300` sign
patch was built. See
`docs/V2B00_BUILD_AUDIT.md` and `docs/HIGHLIGHT_SHADOW_MIDTONES_PROBE.md`.

## Core Art Filter records

| Document | Covers | Status |
|---|---|---|
| [ART_FILTERS.md](ART_FILTERS.md) | Original stage map, camera-test history, known unknowns | Active baseline |
| [ART_STAGE_EDITOR.md](ART_STAGE_EDITOR.md) | In-camera six-stage on/off editor: UI, persistence, runtime gates, staged camera tests | build only, not camera-tested |
| [ART_FILTERS_DATA.md](ART_FILTERS_DATA.md) | Generated per-filter table addresses/values | Generated from firmware |
| [ART_STYLE_EDITOR.md](ART_STYLE_EDITOR.md) | Data-table editor, byte maps, shared tables, colour probes | Current tool reference |
| [ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md) | Chain dispatch, slots, modules, writer of `job+0x2c2c` | Mostly decoded |
| [ART_FILTER_KERNELS.md](ART_FILTER_KERNELS.md) | Downstream kernels/ISP paths | Vignette decoded; grain/blur pending |
| [ART_FILTER_MENU.md](ART_FILTER_MENU.md) | Menu names, icons, validator, PM/SCP tables, resource patching | UI resources decoded |
| [ART_CLONE_PACK.md](ART_CLONE_PACK.md) | Named monochrome clone pack: v2/v3 camera failure, official-1.6 build, byte map, verification | v3 boot OK, names absent |
| [ART_CLONE_PACK_DIFF.md](ART_CLONE_PACK_DIFF.md) | Exact stock-to-v3 byte-diff audit | static, verified |
| [ART_REPURPOSE_PROOF.md](ART_REPURPOSE_PROOF.md) | Four visible Art Filter slots renamed and redirected to Grainy chain/curves | camera-tested, failed/unsafe |
| [WATERCOLOR_PROBE.md](WATERCOLOR_PROBE.md) | Full Watercolor dispatch probe: unsafe, crashed on capture | do not flash |
| [WATERCOLOR_SPLIT_PROBE.md](WATERCOLOR_SPLIT_PROBE.md) | Split probe with chain swap: superseded | do not flash |
| [CURVE_ONLY_PROBE.md](CURVE_ONLY_PROBE.md) | Watercolor curve-only probe: superseded by Vintage | do not flash |
| [VINTAGE_CURVE_PROBE.md](VINTAGE_CURVE_PROBE.md) | 3-byte curve probe on known-working Vintage I/II | camera-tested, effect unclear |
| [VINTAGE_EXTREME_PROBE.md](VINTAGE_EXTREME_PROBE.md) | Unmistakable curve probe on Vintage I/II | built, not camera-tested |
| [FRAME_EFFECT_PICTURE_MODES.md](FRAME_EFFECT_PICTURE_MODES.md) | Frame/vignette for non-Art picture modes; failed tests and frame-only injection plan | Plan only, not camera-tested |
| [FINDINGS.md](FINDINGS.md) | Older broad firmware findings and camera tests | Historical |

## Related mod records

| Document | Covers |
|---|---|
| [MOD_IDEAS.md](MOD_IDEAS.md) | General mod ideas and feasibility notes |
| [FEATURE_LIST.md](FEATURE_LIST.md) | Known firmware features |
| [MONO_SLOTS.md](MONO_SLOTS.md) | Monochrome/picture-mode slot work |
| [IFINISH_FULL_MONO.md](IFINISH_FULL_MONO.md) | Full i-Finish → Monochrome II conversion, v1: validator + SCP list rewrite | camera-tested, partial: label/rendering OK; SCP cells unchanged |
| [IFINISH_FULL_MONO_V2.md](IFINISH_FULL_MONO_V2.md) | v2 setting-ID retarget 0x157 → 0x15c | camera-tested, failed: cross-talk with Monochrome I/II; i-Finish cells remained |
| [IFINISH_FINGERPRINT.md](IFINISH_FINGERPRINT.md) | Label-only Sxxxx marker probe for the live i-Finish/Monotone SCP string IDs | camera-tested; live label IDs proven |
| [IFINISH_FULL_MONO_V3.md](IFINISH_FULL_MONO_V3.md) | v3 descriptor-group copy: i-Finish cells -> stock Monotone cells | camera-tested, failed: labels changed only; cells and EXIF identity did not |
| [IFINISH_STATIC_TRACE.md](IFINISH_STATIC_TRACE.md) | Static trace: duplicated GUI/SID tables, snapshot key conversion, string allocator, validator→GUI lookup | static only; explains v8/v9 camera results and motivates v10 |
| [IFINISH_FULL_MONO_V4.md](IFINISH_FULL_MONO_V4.md) | v4 parameter-list route: GUI-7 descriptor 0x45 → 0x46 | camera-tested, failed: SCP unchanged plus blank options page |
| [IFINISH_FULL_MONO_V5.md](IFINISH_FULL_MONO_V5.md) | v5 live GUI-ID route: five GUI-7 cell IDs → stock Monotone IDs | camera-tested, insufficient: options changed but had no effect; labels stayed i-Finish |
| [IFINISH_FULL_MONO_V6.md](IFINISH_FULL_MONO_V6.md) | v6 combined route: parameter descriptor + five live GUI IDs | camera-tested, insufficient: options had no effect; Contrast stayed -1; EXIF unresolved |
| [IFINISH_FULL_MONO_V7.md](IFINISH_FULL_MONO_V7.md) | v7 variant-key route: GUI 7 mapped to variant 0 instead of 2 | camera-tested, failed: settings inert, no image effect, Monochrome II shares storage with stock Monotone; EXIF unresolved |
| [IFINISH_FULL_MONO_V8.md](IFINISH_FULL_MONO_V8.md) | v8 unique-ID route: i-Finish IDs keep their own storage but get Monotone definitions | camera-tested partial success but unsafe: Contrast/Gradation work, cell tracks value, Monochrome rows show, strength High/Standard/Low, capture/playback fine; Monochrome Color blanks and Color Filter `-2…+2` scale inert; Monochrome still reverts to Monochrome II; EXIF shows `Monochrome` |
| [IFINISH_FULL_MONO_V9.md](IFINISH_FULL_MONO_V9.md) | v9 alt-list swap: GUI 7 ↔ 3 at `0x6f` indices 0/5 | camera-tested: settings work, stock Monochrome behaves exactly like stock, but cross-talk reversed to Monochrome; only two bytes differ from v8 |
| [IFINISH_FULL_MONO_V10.md](IFINISH_FULL_MONO_V10.md) | v10 distinct compound: i-Finish validator `{5,0}`, stock Monotone `{5,1}`, stock ALT list | camera-tested main criteria pass: both modes settable, stock Monochrome normal, Monochrome II B&W, Gradation/Contrast work; residuals: i-Finish strength cell still shows and no usable color tone/filter options; only one byte differs from v8 |
| [IFINISH_RESIDUAL_TRACE.md](IFINISH_RESIDUAL_TRACE.md) | Corrected `map1` decode, `defs2` overlap correction, strength-cell trace | static only; explains v11 map1 correction |
| [IFINISH_FULL_MONO_V11.md](IFINISH_FULL_MONO_V11.md) | v11 corrected `map1` alignment on top of v10 | built and statically verified; not camera-tested |
| [CUSTOM_PICTURE_PROFILE_PROBE.md](CUSTOM_PICTURE_PROFILE_PROBE.md) | Static probe of stock Custom slot: validator `0x6f` slot 6, `0xd3` base remap, SCP selector keys, name rows | static only; no build/flash |
| [ALL_CUSTOM_SLOTS_FEASIBILITY.md](ALL_CUSTOM_SLOTS_FEASIBILITY.md) | Feasibility of 7 independent Custom-style Picture Mode slots on official 1.6 | static only; data-only route insufficient, code-assisted hook required; no build/flash |
| [CUSTOM_MONO_V12.md](CUSTOM_MONO_V12.md) | v12: v10 plus Custom slot `{6,0}` → `{5,1}` (stock Monotone) | CANCELED by user; audit only, do not use |
| [PROBE_A_SEVEN_COMPOUNDS.md](PROBE_A_SEVEN_COMPOUNDS.md) | Probe A: seven distinct pipeline-6 `0x6f` compounds, no hook | camera-tested pass: original labels/menu, all seven monochrome, EXIF Monochrome, settings already independent; no Custom base picker |
| [PROBE_B_CUSTOM_ROWS.md](PROBE_B_CUSTOM_ROWS.md) | Probe B: Probe A plus Custom virtual IDs in live cell tables | camera-tested: no visible change over Probe A; original labels/settings, monochrome, EXIF Monochrome |
| [CUSTOM_SEVEN_PROTOTYPE.md](CUSTOM_SEVEN_PROTOTYPE.md) | Seventh Custom-only `0xd3` entry: validator `{5,2}`, extended labels/look table/SCP/remap/detail tables, fresh virtual SIDs | camera-tested PARTIAL FAIL / DO NOT FLASH: seven entries and distinct look work, but SCP options invalid and selecting settings reboots; missing GUI registry metadata at `0x604da438` |
| [CUSTOM_SEVEN_PROTOTYPE_V2.md](CUSTOM_SEVEN_PROTOTYPE_V2.md) | Corrected seventh-entry build `0x3401`: four unused low SIDs with stock GUI metadata copied onto their existing registry records | camera-tested FAIL / DO NOT FLASH: seventh-look SCP values will not change in Custom's main-menu screen and SCP changes reboot; cause is missing second-hash/converter records at `0x6046aa94`/`0x621171a8` and callbacks `0x602d7df0`/`0x602d9dbb` -> `0x602d9cc1` |
| [CUSTOM_SIX_SPLIT.md](CUSTOM_SIX_SPLIT.md) | Six existing Custom base entries repurposed as 3 colour + 3 mono: compounds `{7,0},{1,0},{2,0},{5,0},{5,2},{5,1}` | camera-tested NEGATIVE / DO NOT USE: boots with correct labels but all six render in colour; pipeline 11 overrides base compound; version `0x3402`, no new SIDs or registry edits |
| [CUSTOM_SIX_SPLIT_MONO.md](CUSTOM_SIX_SPLIT_MONO.md) | Experimental render-only per-GUI pipeline hook at `0x603def82` -> stub `0x600db000`, forcing key `5` with filters `0,2,1` for Custom GUI `2,5,3` | camera-tested NEGATIVE / DO NOT USE: boots, correct labels and independent settings, no reboots, but all six still render in colour; hook is not the effective render dispatch; version `0x3403` |
| [CUSTOM_SIX_SPLIT_NEAR_MONO.md](CUSTOM_SIX_SPLIT_NEAR_MONO.md) | Data-only near-mono `CODE6` change: gmap GUI `3/5` -> row 3, row-3 saturation bytes `0xfb` (`-5`) | camera-tested NEGATIVE / DO NOT USE: only minimal colour when Saturation is not `-2`, not monochrome; route explicitly rejected by user |
| [TRUE_MONO_HOOK_TRACE.md](TRUE_MONO_HOOK_TRACE.md) | Static trace for true pipeline-5 Monotone render state in Custom: CODE6, generic key path, upstream `+1800/+1804` writers, virtual IDs and EXIF | research only; no byte-safe true-mono hook proven; speculative `0x600d5a5b` stub rejected |
| [CORRECTED_HOOK_DESIGN.md](CORRECTED_HOOK_DESIGN.md) | Corrected hook design, `0x2a00`/`0x2b00` results, SCP-link derivation: Probe A base, canonical-path `0xd3` getter/setter virtualization, six repurposed effect SIDs as per-slot base pickers, exact validator/descriptor bytes, hook-coverage limits | `0x2a00` boots but no picker; SCP selector chain proven; `0x2b00` boot-loops, do-not-use |
| [V2B00_BUILD_AUDIT.md](V2B00_BUILD_AUDIT.md) | Approved minimal `0x2b00` build: `0x2a00` layers plus seven `0x611c1f70 record +4` selector edits | built, statically verified, deterministic, camera-negative boot loop; SHA-256 `ad142e821310fdbdfa1246d60d8c233519ecec244ac6f2e8323ff65687d55c4f` |
| [V2C00_DESIGN_PROPOSAL.md](V2C00_DESIGN_PROPOSAL.md) | Route 1 design: force the detail actuator Custom branch, bank logical `0xd3`, synthesize six-name table | approved and built as `0x3200`; camera-negative, do-not-reuse |
| [V3200_BUILD_AUDIT.md](V3200_BUILD_AUDIT.md) | Route 1 `0x3200` build audit, exact delta, and camera result | boots; original labels, no picker, monochrome/EXIF, Gradation inert; SHA-256 `0c08376a665884eb615650499b4a05cc747d90be955f09945e4cc34b312864db`, do-not-use |
| [V3300_ROUTE_RESEARCH.md](V3300_ROUTE_RESEARCH.md) | Read-only follow-up: real Custom picker anatomy, page-record geometry, clean-SID/page-list route, allocation gates | research only; no build approved; page consumer and GUI-to-page bridge unproven |
| [EXIF_PICTURE_MODE_TRACE.md](EXIF_PICTURE_MODE_TRACE.md) | EXIF `PictureMode` numeric path: tag `0x0520`, mapper `0x60411ebf`, key-5 `0x100` special case | static trace; no literal `Monochrome II` patch proposed |
| [PICTURE_MODE_PATCH.md](PICTURE_MODE_PATCH.md) | Picture Mode table work |
| [PER_MODE_TONE.md](PER_MODE_TONE.md) | Per-mode tone curves |
| [HSL_EDITOR_PLAN.md](HSL_EDITOR_PLAN.md) | HSL editor plan |
| [ASPECT_PATCH.md](ASPECT_PATCH.md) | Aspect-ratio patching |
| [BIRD_AF.md](BIRD_AF.md) | Bird AF notes |

## Tools used for verification

| Tool | Purpose |
|---|---|
| `tools/olyfw.py` | Firmware unpack/pack/checksum handling |
| `tools/modcore.py` | Decompressed runtime image construction |
| `tools/disasm.py` | MN103 disassembly with runtime base |
| `tools/art_filter_dump.py` | Verifies every table address against code; dumps values/curves |
| `tools/patch_art_styles.py` | Probe + data-only style patcher; checksum-safe |
| `tools/patch_art_clones.py` | Named clone pack builder; official 1.6 only, checksum-safe |
| `tools/patch_art_repurpose.py` | In-place four-slot repurpose proof builder; official 1.6 only, checksum-safe |
| `tools/patch_ifinish_full_mono.py` | v1 i-Finish → Monochrome II builder; camera partial (SCP cells not converted) |
| `tools/patch_ifinish_full_mono_v2.py` | v2 setting-ID retarget; camera-tested, failed |
| `tools/patch_ifinish_fingerprint.py` | Label-only Sxxxx marker builder; camera-tested, live label IDs proven |
| `tools/patch_ifinish_full_mono_v3.py` | v3 descriptor-group copy builder; official 1.6 only, checksum-safe, camera-tested/failed |
| `tools/patch_watercolor_probe.py` | Historical Watercolor diagnostic builder; unsafe probes, do not flash |
| `tools/patch_vintage_probe.py` | Vintage curve diagnostics: subtle default and unmistakable extreme, checksum-safe |
| `tools/patch_hires_art.py` | Precedent for table relocation and immediate rewriting |
| `tools/patch_art_gradation.py` | Camera-tested curve/menu patch precedent |
| `tools/patch_keyline_mono.py` | Key Line grey-vector patch |
| `tools/patch_grainy_color.py` | Colour-grain experiment |

## Current confirmed facts

### Data tables

* Tone curve stage: switch `0x603df193` on `key-11`, 256×u16 tables.
* Colour params: switch `0x603dd128`, packer `0x603dd053`, A then B to request
  `+100..+122`; visual meaning unproven.
* Pop Art matrix: `0x6051affc`, shared by Pop Art I/II.
* Register records: two identical 50-byte rows of 16×24-bit words.
* Coefficient records: 13-pointer records; 12 six-byte windows proven consumed.

### Chain and dispatch

* Secondary hash `0x6052dbb0` is checked first and wins on hit.
* Primary hash `0x6052dab0` is checked second.
* Slots: `job+0x2ae8`, stride 12; consumer `0x60381146`.
* End-marker/cleanup slot: `0x603843b0` — not a proven no-op.
* Builder epilogue: `0x60385404..0x6038543a` — do not replace.
* Preferred injection wrapper: `0x60383247` (calls `0x60384438`).
* Writer of `job+0x2c2c`: constructor `0x603807d0`, store `0x60380926`.
* `job+0x2c2c` equals the picture-mode key `0x01VV00MM` byte-for-byte.
* Variant III keys are above the range checks and always get generic chain
  `0x60384ec7`.

### Kernel paths

* Vignette/frame is ISP register programming, not a CPU pixel loop.
* Frame request builder: `0x6038b70d`, pass `0x8000`.
* Downstream consumer: `0x603ce899`.
* Radius band table: `0x60530084`.
* Aspect normalization: `0x603e41c5`.
* Family-scoped frame disable: `0x6038b6a0`.
* 3×3 blur/sharpness coefficient generator: `0x603dc04a`; tap table
  `0x6053c1dc`; named-filter mapping pending.

### Menu/UI

* Four true Art Filter name lists:
  `0x60fb73c8`, `0x60fb84a4`, `0x60fb8eec`, `0x611d799c`.
* Validator: `0x604da7bc`.
* Picture Mode main list: `0x604bc4f4`; alt list: `0x604ae834`.
* Three PM lists:
  `0x611aeddc`, `0x6120628c`, `0x61287a40`.
* SCP icon lists: `0x611ec718` and `0x611ec9a0`.
* SCP master: `0x611ef284`.
* Snapshot → job key path: `0x60411db9` → `0x60411ebf` → `0x6041da81`
  → `0x603763d3` → `0x603807d0` → `job+0x2c2c`.
* First bridge: scanner `0x602c482b`, 31 × 24 rows at `0x60468b2c`, bound
  `CMP 31,d0` at `0x602c48b8`. No `0x65/2` row exists.
* Hidden existence table: `0x6158bf30`, 39 × 4 records, bound `CMP 39,d0` at
  `0x6147fe56`; missing `{0xd221,1}` for the diagnostic SID.
* PM `0x902` converter at `0x603e3e6c` is unreachable dead code in stock 1.6;
  its only slot `0x6053ea9c` has key `1`, which dispatcher `0x603e3d98` rejects.
* Picture-mode key bytes: `01 VV MM 00`; `VV` from snapshot `+26824`.
* Setting resolver: `0x6040af6d`; setting→SCP map: `0x611c22b8`, stride 16,
  37 records, bound `CMP 37,d0` at `0x60deb8b5`.
* Hidden Art value enumerator: `0x611cdeec`, stride 16, 32 records, three
  `CMP 32` bounds and seven code immediates.
* Hidden 1-based SID enumerator: `0x61067a6c`, bound 47 at `0x60d78d80`;
  index 17..47 are the 31 named Art Filters.
* Per-filter setting IDs recovered for all stock Art Filters.
* Help string sid: `0x18a`.
* Normal PM common-methods table: `0x6129f86c`, stride `0xc`, consumed by
  `0x60ec9bf4`.
* RAM callback arrays: `0x61ea0f30`, `0x61ea0f40`, `0x61ea0f74`; producers
  unresolved.
* Wizard id `0x7e` producer unresolved.
* Resource-only ceiling: 17 new named entries, for 48 total menu entries.
* Recommended GUI allocation base: `0x612dcd17` (blob offset `0x670d17`).
* Camera-proven negative: appending new name rows after the full 628-byte
  name/settings block does not make them selectable. v3 inserts them after the
  32 stock name records inside relocated copies.
* Composite name descriptor `0x60fb8628` is `{list=0x60fb84a8, count=0x20, 0}`;
  v3 raises the relocated count to `0x24`.
* SCP panel text descriptor is `0x611ef038`, while its four rows begin at
  `0x611eb26c` — do not relocate/count the descriptor as if it were the list.

## Active probes

| Probe | Status | Feeds into |
|---|---|---|
| Grain pixel kernel and Y-only mask | Completed negative: no pixel kernel/mask proven; earlier patch sites unsafe | `ART_FILTER_KERNELS.md` |
| Blur kernels for Diorama / Soft Focus | Generator proven at `0x603dc04a`; named-filter mapping pending | `ART_FILTER_KERNELS.md` |
| Menu enumeration table/count | Completed | `ART_FILTER_MENU.md` |
| Selection → job key, per-filter settings slots | Completed: key path and setting IDs proven | `ART_FILTER_MENU.md`, toggle design |
| Global selector → Art selection bridge | Unresolved; first-bridge row, hidden existence record and dead `0x902` path now proven | `ART_FILTER_MENU.md`, `ART_NEW_ENTRY_DIAG.md` |
| Effect-enable mask hook | Planned at wrapper `0x60383247`, not epilogue | New toggles per Art Filter |
| Frame effect for picture modes | Planned as frame-only injection into `0x60395eb9` | `FRAME_EFFECT_PICTURE_MODES.md` |

## Recording rules

For every finding:

1. Label it **proven** or **inferred**.
2. Record runtime address and file offset.
3. Record original bytes before proposing a patch.
4. Verify byte immediates again immediately before patching.
5. Rebuild checksums with `tools/olyfw.py`.
6. Re-run `tools/art_filter_dump.py` on patched output.
7. Do not build/install/test on camera until a direction is confirmed.
