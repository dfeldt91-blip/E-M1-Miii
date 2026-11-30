# In-camera Art Filter stage editor — all six gates (EXPERIMENTAL)

Build: `tools/patch_art_stage_editor.py`, firmware label `0x1812`.
**Build only. Not camera-tested.** Flash only to a test body, and follow the
staged sequence below. Do not test stage 3 first.

## What this solves

The parameter tables were already decoded, but there was no way to switch an
individual Art Filter stage off from the camera. This build adds six per-filter
on/off switches to the in-camera menu without adding a screen, string, menu row
or setting ID.

| Problem | Solution |
|---|---|
| No new screen constructor/editor | Reuse the stock Color Creator screen (GUI state 53), opened from its SCP INFO entry. |
| No free logical setting IDs | Reuse logical SIDs `0x267` (ring) and `0x268` (bar); virtualise only while the Art Filter editor is active. |
| No storage | 16 clean class-7 property key/SID pairs, one 6-bit off-mask per Art Filter group. Default `0` means all stages on. |
| No safe runtime off state | Gate each stage at a decoded write point and substitute a stock neutral value; no filter chain is replaced with another filter's chain. |
| English string space | Reuse stock Color Creator label ids; no new strings. |

The PC-side table editor `tools/patch_art_styles.py` remains separate. This
patch only adds runtime on/off gates for the six parameter groups.

## Runtime

The INFO hook is installed **after** stock validation at `0x60e7e633`, not at
the screen entry. It preserves `d1/a0/a1`, clears the off-mask cache, sets an
Art Filter flag from the active picture-mode code, replays the stock
editor-request write, and resumes at `0x60e7e63c`.

The GUI getter/setter hooks at `0x602ca6a5` / `0x602ca855` virtualise:

- `0x267`: selected stage `0..5`.
- `0x268`: off bit for the selected stage (`0` on, `1` off).

Both the editor request (`0x61ea1270 == 2`) and the Art Filter flag must be
active, so stock Color Creator on a non-Art picture mode is not virtualised.
The off-mask is loaded lazily from the physical property keys and committed
only after the physical setter succeeds, so it survives a power cycle.

Every gate calls a shared `stageoff` helper with `d0 = 1 << stage`. The helper
returns `1` only when an Art Filter is active and the selected bit is off. It
preserves `d2,d3,a2,a3` through the gate call; each stub saves and restores any
other live registers it needs.

### Stages and gates

| Stage | Meaning | Hook | Disabled state | Risk |
|---:|---|---|---|---|
| 0 | Art Filter tone curve | `0x603df14e` | identity curve `0x60508f06` | camera-proven hook pattern; editor integration untested |
| 1 | Colour parameters | `0x603dd053`, `0x603dd0aa` | all 12 request words cleared | structurally clean; visual meaning inferred |
| 2 | Colour matrix | `0x603dbf2f`, `0x603dbf47` | identity branch `0x603dbf76` | skips both matrix transforms; still preserves later flags |
| 3 | Effect chain | `0x603844cb`, `0x60381748` | finalizer + NULL helper slot | **highest risk**; static candidate only |
| 4 | Coefficient records | `0x603de552` | stock default resolution `0x603de7e4` | preserves 1808/1809 overrides; not proven a visual no-op |
| 5 | Register records | `0x603d8873` | `a0 = 0`, stock no-record return | structurally clean; visual meaning unproven |

Stage 1 gates both writers: the packer at `0x603dd053` and the clear path at
`0x603dd0aa`. The stock default table is not a proven identity, so both writers
clear all 12 words instead (the same state Dramatic Tone uses). Stage 2 gates
both the early `d1`-selected transform at `0x603dbf2f` and the picture-mode
selector at `0x603dbf47`; it deliberately does not skip the later selector code
at `0x603dc024`, which still performs flag handling. Stage 4 jumps to the stock
`0x603de7e4` default-resolution tail so the `1808`/`1809` mode overrides still
apply. Stage 5 returns through the original `RET F0 18` with `a0 = 0`.

The chain gate is a **builder-midpoint skip**, not handler substitution. It
keeps the builder prologue (including validator pointers), slot 0 and count 1,
then jumps to the stock finalizer, preserving `RET F0 28`. It skips module
generation from `0x603844d3` through `0x60385432`. A companion hook at
`0x60381748` appends a NULL slot word instead of the generic helper
`0x603830c6`, so the consumer stops after the harmless slot-0 thunk. It does
not remove the second dispatch/frame-effect path or the cleanup allocator.
Earlier probes that substituted miss/generic handlers or routed incompatible
picture modes into the chain builder crashed cameras; those routes are not used
here.

## Build

```sh
python3 tools/patch_art_stage_editor.py \
  OLY_E_139_1600_0000_0000.BIN /tmp/art_stage_editor_1812.BIN \
  --version 0x1812 --report
```

The same build is available from the app, which writes `E1399999.BIN` for the
SD card. Select only this mod and version 1.812:

```sh
python3 builder/em1iii_builder.py --cli --mods art_stage_editor \
  --version 1.812 --stock OLY_E_139_1600_0000_0000.BIN --out DIR
```

It is excluded from `--mods all` because it conflicts with `art_gradation`
(shared tone-curve hook); selecting both fails with a clear error. The builder
output is byte-identical to the standalone tool.

Expected SHA-256 for the stock input and version `0x1812` / `1.812`:

```
b298f774760f0b4cc48b59112b06bcbd31d8d4ef1d73cc9d25273927994b1224
```

### Single-stage test builds

To isolate each gate on the camera, build one stage at a time. The menu still
shows all six switches, but only the selected stage is gated; the other stages
remain completely stock. The builder accepts the same choice with
`--stages N` (or the *Enabled gates* option in the window).

```sh
python3 tools/patch_art_stage_editor.py OLY_E_139_1600_0000_0000.BIN \
  /tmp/art_stage_N.BIN --version 0x182N --stages N
```

| Build | Version | Gate | SHA-256 |
|---:|---|---|---|
| `/tmp/art_stage_0.BIN` | 0x1820 | tone curve | `feb4ca8b8d0f070ce7243f160d1be42ab2e037a731456d785a4aef6a72cd15e7` |
| `/tmp/art_stage_1.BIN` | 0x1821 | colour params | `554705b469fe0a391b96dd4c90c2f5c3e77058a725574ef4359bee0db9421eb8` |
| `/tmp/art_stage_2.BIN` | 0x1822 | colour matrix | `1d48fed97a8a85706209d2424b3ea71c61d6b486bde4b31d82ed2450c0cef49d` |
| `/tmp/art_stage_3.BIN` | 0x1823 | effect chain | `0658adcaa12e4339b7d012b0785f279c4e334c1ab1b646ea09d225731a9bceb5` |
| `/tmp/art_stage_4.BIN` | 0x1824 | coefficient records | `467203a6b5053cb0e21641056405e8aa553e1aacfa36c1aa6da08c9d0439ac1e` |
| `/tmp/art_stage_5.BIN` | 0x1825 | register records | `a60ca3085875a3461f69c7c8da5bf455c130c657fafa89516fd004e72bdc45b3` |

Each single-stage build was checked to leave every other stage's hook sites at
stock bytes. Use these builds for the staged sequence instead of the
all-gates build if you want a failure to identify one stage immediately.

The patcher verifies stock bytes at all eleven hook sites, the 16 property
SID/key pairs, zero immediate key xrefs, low SID xref counts, both validator
records, all label tables, a fully `0xff` work area at
`0x600d8a50..0x600d8ff0`, non-overlapping data/code regions, complete
instruction decoding of every generated stub (including rejection of undefined
opcodes), blob A/B round-trip, block checksums, and output size.

Work-area layout avoids other mods: `0x600d8010..0x600d87ff` is the
look-library mod, `0x600d8800..0x600d8a47` is the seven-custom-slot mod, and
`0x600d9000` is the filename picker. The final stubs end at `0x600d8feb`, just
inside the free area. The physical SID/key pairs are the same first 16 used by
`tools/patch_per_profile_tone.py`, so those two patches are mutually exclusive.

Current stub addresses in the `0x1812` build:

```
getfilter 0x600d8b50   loadmasks 0x600d8b80   stageoff  0x600d8bc0
get       0x600d8c10   set       0x600d8ca0   post      0x600d8d80
tone      0x600d8dd0   colpack   0x600d8e10   colzero   0x600d8e60
matrixpre 0x600d8eb0   matrix    0x600d8ee0   chain     0x600d8f20
chainappend 0x600d8f60 coeff    0x600d8f90   register  0x600d8fc0
```

## Camera test sequence

Use a test body with official 1.6 available to restore. Stop at the first sign
of an unexpected mode, restart, freeze, corrupt live view, or corrupt gallery.
Do not flash the probe builds from `docs/CURVE_ONLY_PROBE.md` or
`docs/WATERCOLOR_SPLIT_PROBE.md`.

0. **Boot sanity.** Install `0x1812`, boot normally, enter shooting mode and SCP.
   Nothing should change until the Art stage editor is opened.
1. **Stock Color Creator.** Picture Mode Natural, SCP → Color Creator row →
   INFO. The stock screen should open. This build narrows its ring to 6
   positions and its bar to 2 positions globally; that is an accepted
   limitation of reusing the stock screen.
2. **Editor entry.** Picture Mode Pop Art I, SCP → Color Creator row → INFO.
   The same screen should open as the Art stage editor. Ring = stage, bar =
   on/off.
3. **Stage 0 only.** Ring 0, bar 1 (off). Shoot a high-contrast JPEG. The Pop
   Art I tone curve should be gone while colour/chain remain stock. Bar 0
   should restore the stock look. Power-cycle and confirm persistence. Repeat
   on Soft Focus and Pop Art II to check per-filter isolation.
4. **Non-Art isolation.** Natural picture mode, SCP INFO on the Color Creator
   row. Values must not be the Art stage editor.
5. **Stage 1.** Ring 1, bar 1 on Pop Art I, then bar 0. Compare a colourful
   JPEG. Expect a visible colour change but no restart or live-view corruption.
   Repeat on Diorama I because it also has large colour parameters.
6. **Stage 2.** Ring 2 on Pop Art I and Pop Art II. Both the early matrix
   transform and the picture-mode matrix are gated; expect the distinctive
   saturation boost to disappear when off. If the matrix is not active on a
   filter, no image change is expected.
7. **Stage 4.** Ring 4 on Partial Color, Bleach Bypass II and Instant Film.
   The off state keeps the camera's `1808`/`1809` mode overrides, but the stock
   fallback record may still not be a visual no-op on every filter; record any
   change even if the camera is stable.
8. **Stage 5.** Ring 5 on Pop Art I, Pop Art II and Pale & Light I. Compare
   live view and JPEG; expect a change if the register record is active.
9. **Stage 3 LAST.** Only after stages 0/1/2/4/5 are stable. Ring 3, bar 1 on
   Pop Art I. Check live view and a JPEG. If stable, repeat on Watercolor I,
   Grainy Film II, Key Line II and Vintage I — these are chain-heavy or
   conditional cases. If any crashes, freezes, corrupts live view or corrupts
   the gallery, restore official 1.6 and do not test the remaining filters.
10. **Mixed off-mask.** With several bits off on one filter, confirm other
    filters still render stock and that the off-mask survives a power cycle.

## Known limitations

- The editor is reached from the **Color Creator row** while an Art Filter is
  active; no new Art Filter menu row was added.
- The `0x267`/`0x268` validators are narrowed globally, so stock Color Creator
  also sees 6/2 choices outside the editor.
- The Art Filter flag is set on the validated INFO path. Every gate rechecks
  editor-request `2` and clears the flag/cache when it is no longer active, so
  an unhooked navigation exit cannot leave the gates armed. The exact exit path
  still needs a camera test.
- The 16 physical SIDs are static risk-ranked candidates. They have clean
  descriptors and no decoded immediate key xrefs, but only a camera test can
  confirm they do not collide with an unknown runtime use.
- Stage 4's off state uses the stock default-resolution tail, so `1808`/`1809`
  overrides survive, but the fallback record is not a proven visual identity.
- Stage 3 nulls the generic helper slot but leaves the second dispatch path and
  cleanup allocator untouched; it is a static no-op candidate, not a
  camera-proven empty chain.
- No hardware test was possible in this environment. All runtime effects remain
  unproven until the sequence above is run.
- The builder mod is marked experimental and is excluded from `--mods all`; it
  cannot be combined with `art_gradation`.
- A seventh stage would silently fail: the off-mask is `and 0x3f,d0`, the bit
  table is 8 bytes, and the `0x267` validator/label setup has exactly 6 values.
