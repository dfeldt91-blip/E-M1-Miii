# Mod Candidates

Consolidated list from a full probe of the repository (builder, 45 patch tools,
MN103 disassembler/probes, art-filter tools, all docs).

Status tags: **done** = shipped and camera-tested · **partial** = built but
incomplete, untested or failed part of its goal · **idea** = unbuilt ·
**blocked** = a specific unknown must be solved first · **risk** = bug or hazard.

---

## Tier 1 - Already written, not exposed in the app

These tools exist and the pipeline already supports them; exposing them is
mostly a `MODS`/`GENERATED` entry plus regeneration.

| Tool | Mod | Note |
|---|---|---|
| `patch_focus_stack.py` | 16-frame focus stacking | Merge engine caps at 16 |
| `patch_frame_switch.py` | frame/blend switch | Experimental |
| `patch_grainy_color.py` | colour Grainy Film | Preview colour, shot mono (1.731) |
| `patch_hold_presets.py` | Myset 2-4 hold-to-recall ISO/SS/aperture | Camera-tested 1.617/1.618 |
| `patch_hs240.py` | 240 fps High Speed movie | Stage 2 untested, wide blast radius |
| `patch_looks.py` | Looks engine on Custom | Camera 1.696; no tone/WB/grain |
| `patch_mono_slots.py` | Monochrome II slots | Camera-hardened |
| `patch_per_mode_tone.py` | Per-mode Highlight & Shadow | Untested |
| `patch_picture_modes.py` | Color/Mono Profile picture modes | `--repurpose` works; menus don't |
| `patch_button_labels.py` | ISO/SS/Aperture button labels | Requires hold presets |
| `patch_art_styles.py` | Art style data editor | Probe mature, editing limited |
| `patch_hsl_editor.py` | On-camera HSL editor | WIP, hooks disabled |
| `patch_profile_menu.py` | Profile settings in normal menu | Unresolved, items won't open |
| `patch_picture_mode_clone.py` | Clone picture mode entries | **risk**: crashes on current `olyfw` API |
| - | Restore `underwater_mono` | Generator, CLI flag and README row still exist |

---

## Tier 2 - Finish or repair in-flight work

1. **HSL editor** - `patch_hsl_editor.py`: real 11-step label tables, re-enable getter/setter hooks
   (currently `pass  # hooks disabled for bootloop debug`), sector/axis mapping, commit hook,
   live preview, desktop app. Docs disagree on status (`MOD_IDEAS` says dropped).
2. **ISO-Auto menu labels** - solved in 2.534: the Default label table is `0x61268dc0` (22 rows
   25600..200) in descriptors `0x61268f6c` / `0x61268f8c` (count at +12, pointer at +24); it is now
   replaced with a 27-row table including L160..L64, so no blank rows remain.
3. **ISO-Auto Default to 25600** - `patch_iso_auto_high.py` leaves 0x68d/0x68e clamped at 6400.
4. **Drive Single** - the SCP picker still draws Single; gate its own list, not only `canSettingValue`.
5. **Aspect id-7 follow-ups** - pixel-size readout and AF-cursor stages have no id-7/2:1 equivalents;
   `patch_aspect_21_on_xpan.py` lacks icons and readout.
6. **Aspect extras** - framing lines / thirds grid for 65:24 and 21:9; selective ratio-pair remap
   (whole remap black-screened); 13 `Rec_Info_Viewer` sites; panorama metering/AEL spot mark and S-AF point.
7. **Frame for picture modes** - disassemble `0x60395eb9`, append the three frame callbacks via
   `0x603830c6`, force `job+0x15c0 = 1` (plan in `FRAME_EFFECT_PICTURE_MODES.md`).
8. **Grain in standard profiles** - first test the 10-byte gate stub at `0x60419171` with a fixed grain
   value, before needing the SCP cell.
9. **SCP grid runtime layout code** - the shared blocker for Film Grain, Noise Filter and Tone cells.
10. **Monochrome II effect-strength cell** - needs a real Blob A code patch (the data patch removed the cell).
11. **Art effect pass in High Res** - `iseq_pixshift_sr` has no art-effect step.
12. **DTC** - camera-test 3x, then 4x (integer crop `ratio/100`, AF-area remap needed).
13. **240 fps** - second-stage test of the exposure capture-mode mapping.
14. **100 % JPEG** - scaler found; needs sample JPEGs to validate.
15. **Art curve name in SCP grid cell** - the grid stays AUTO.
16. **Per-mode H&S** - camera test the component-table addition.
17. **Colour grain** - prove a Y-only kernel/channel mask before any byte patch.

---

## Tier 3 - New mods by subsystem

### Art filters and colour engine
- Unlock variant III filters by widening the two dispatch range checks.
- Named menu entries for the 17 unused variants (resource ceiling 48).
- Per-variant copies of shared tables (Diorama II, Pop Art II, Pin Hole III, Dramatic II).
- Matrix/saturation stage for filters other than Pop Art.
- Toning-based mono filters (selenium, cyanotype, warm sepia) in spare hash slots.
- Universal grain art effect appended by the wrapper at `0x60383247`.
- Per-filter effect-enable mask hook at `0x60383247`.
- Frame style family: black, double line, rounded corners, radial vignette mask.
- Reimplement Shade as two-layer frame masks.
- Blur patch for Diorama / Soft Focus (map the proven 3x3 generator `0x603dc04a`).
- Art-filter sharpness; Partial Color hue selection.
- Combined look presets in the studio (curve + A/B + matrix + register words).
- Expose coefficient windows as an experimental studio field; image preview.

### Looks, picture modes, tone
- Tone in looks by writing Gradation user slots.
- WB shift and grain in look records.
- Split toning (curve + HSL look, or per-sector A/B if proven).
- Fix the "restart past six looks" bug: clone complete stock picture-mode entries.
- Mono film presets (Tri-X, HP5, Acros, sepia, selenium).
- SD-card looks loader: finish and test.
- More modes repurposed as fixed looks.
- Hidden Color/Mono Profile SCP modes 54/57.
- Color/Mono Profile as a Multi-Function / dial function.
- NR per mode; lens shading off per mode; look name in EXIF.
- Wider Contrast/Saturation/Gradation ranges; more WB presets/finer Kelvin.

### Gradation
- Two more designed curves fit now; relocate the bank for many more.
- More user curve slots (`USER_SLOTS = 2`).
- Repurpose the hidden Tone SCP cell (avoids the AUTO grid-cell problem).

### Menus, UI, display
- Battery icon/percentage brightness fix (open MENU_HIGHLIGHT item).
- Global neutral-ramp overlay patch.
- Extend menu accent hue families; derive palette-6 entries by scanning.
- Re-label/re-order SCP cells.
- Larger My Menu / custom tab; hide unused menu items.
- Mod version on firmware screen; owner name on info screen.
- Histogram options; level gauge on more displays; LCD colour fix; EVF/LCD brightness/temperature.

### SCP cells
- Noise Filter, Film Grain, Tone, H&S, Shading Comp, Keep Warm, Live ND, Focus BKT, Fisheye Comp.
- Art-filter controls (saturation, colour A/B, per-filter curves).
- Movie-cell variant of the Menu cell.

### Aspect, DTC, High Res, drive
- 21:9 crop via the hidden 6:5 slot.
- DTC 1.4x and 4x.
- Full-sensor Highlight/Shadow metering (isolate the `force_full_area_metering` writer).
- High Res with more lenses/settings; higher-frame High Res; handheld HR flash modes.
- Drive Single v1-style relabel for other rows.

### Video
- C4K 25/30p; higher 4K/1080p bitrate or 4K bitrate choices.
- Vertical-video rotation flag; film looks / custom look in video; OM-Log alternatives.
- Zebras at more levels / false colour; peaking colours/strength.
- Timecode presets; audio level range/limiter; less-crop stabilisation; movie tally/red frame.
- Slow motion with sound / longer clips.
- 1080p >120 fps and 4K 60p are unlikely (encoder); 10-bit internal, RAW, 6K, open gate are not possible.

### Stills
- Bulb/Live Time > 30 min, longer Live Composite; Live ND above ND32.
- Pro Capture more pre-shot frames; more bracketing frames/finer steps; interval timer range.
- Minimum shutter speed in P/A; ISO 64 with Auto.
- Starry Sky AF more lenses/modes; finer focus-bracket steps.
- Silent shutter faster speeds / high sequential in silent; electronic shutter sound.
- Anti-shock below 1/8 s; self-timer custom delays/repeats.
- Keystone/fisheye correction options; face/eye AF in more modes; C-AF sensitivity -5..+5.
- Focus stack >16 frames (raise the merge array in `recordMediaFocusStacking`).
- Subject detection (bird/animal) is unlikely - no trained models, different hardware generation.

### Buttons, files, connectivity
- More button functions (S-AF/C-AF, Sequential, Picture Mode, Level, HDR).
- Picture Mode list on one button (make the stub table-driven).
- Fn lever remembers drive/AF; lens L-Fn functions.
- Panasonic/Leica aperture-ring support (no code found).
- Custom file/folder naming; settings backup to card; more Wi-Fi remote features; USB webcam higher resolution.
- More filename characters (the picker is a generic 37+N structure).
- Owner title in other languages (pointer-table mechanism exists per section).

---

## Tier 4 - Analysis tooling

- Persistent recursive xref / callgraph database (targets the 27.6 % reachability gap).
- Vtable / handler-table scanner (record tables, annotate indirect targets).
- Generalised "setting accessor" probe (read vs write, destination field).
- Jump-table extractor (would help find the SCP grid builder).
- Orphan / hidden-feature probe (name or validator but no component/SCP/string).
- String-ID xref probe (find unreachable editors).
- Emulator-trace intersection (executed-but-unreached PCs as seeds).
- Immediate-proximity / field-access probe.
- Blob-aware analysis front end (one "open firmware -> runtime image" entry).
- Version differ (stock 1.5 vs 1.6 using the function map as anchors).
- Free-space and patch-site manager (prevents stub collisions).
- Decoder coverage / fuzz verifier against GNU objdump.
- Compression triage tool (re-runnable entropy / LZSS scoring).
- Wire `recursive.py` into `disasm.py` as `--recursive`; flush the trailing pointer run.
- Fix `build_table.py` (line 5 missing colon); add decode unit tests; hoist `re` out of `decode()`.
- Per-firmware profile file for `BASE`, blobs, model id, stock hash (duplicated in ~35 tools).

---

## Tier 5 - Build pipeline and infrastructure

- One mod registry that generates `mods.json`, the README table and app metadata.
- Generate `conflicts`; decide `aspect_2to1` (hand-added) and `underwater_mono` (orphaned).
- Schema validation / `--selftest` in CI (ids, requires/conflicts, stock digests, generators, pack hash).
- Interval-based overlap check instead of a per-byte owner dict (catches enclosed and self overlaps,
  removes the ~840k-key memory blow-up).
- Bounds-check blob expansion in `runtime_image()`; reduce peak memory.
- Conflict-aware "Select all" and `--mods all`.
- `argparse` CLI, strip `--mods` values, warn about options for unselected mods.
- Download retry/resume, `.part` cleanup, HTTPS-only check, always use `certifi` when available.
- `fsync` before `os.replace`; write the sidecar atomically.
- Shared PyInstaller spec; add the missing `patch_menu_colour` / `patch_lv_overlay_alpha` hidden imports.
- Pinned, hashed requirements; verify the python.org installer; use `mktemp`; build in a venv.
- Unit tests for scramble/descramble, checksums, `iter_blocks`, `diff`, curve parsing, pack loading.
- Trigger CI on every `tools/**/*.py` change; deterministic release artifacts; require all zips.
- Code sign / notarize the apps.

---

## Tier 6 - Bugs and hazards found

- **risk** `patch_picture_mode_clone.py` calls removed `olyfw` functions and crashes immediately.
- **risk** `patch_sat_zero.py` and `patch_hs240.py` both claim stub `0x600d6ac0`.
- **risk** Free-space collisions: `0x600d7000..0x600d7800` (aspect vs picture modes vs looks),
  `0x600d5800/5900` (hold presets vs looks), `0x600d5b80` (looks vs drive single),
  `0x600d9000` (filename char vs aspect-on-xpan), `0x600dc000..0x600df000` (gradation vs frame switch).
- **risk** `patch_drive_single_toggle.py` silently bumps the version to `0x1f22`.
- **risk** `art_studio.json` would zero a colour table shared by ~10 filters if applied.
- **risk** Boot RAM pools at `0x600e0800...` are overwritten at boot (caused the 1.715 boot loop);
  usable padding is `0x600d24f0-0x600dffff`.
- **risk** 1.727 crashed with the Color Space switch on - do not use it.
- Dead/no-op code: `or True` checks in `patch_picture_mode_clone.py` and `patch_aspect.py`,
  duplicate `wrap_src` in `patch_hsl_editor.py`, `--test1` advertised but missing in `patch_cmode_video.py`.
