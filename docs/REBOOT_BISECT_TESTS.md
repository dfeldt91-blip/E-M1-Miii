# Color Profile SCP-OK reboot bisect builds

These builds all start from stock 1.6, repurpose PM 7 as Color Profile, and include
the defaults/host/editor/entry stages.  They differ only in `CP_SCPOK_MODE`, which
changes what happens on SCP Slot 20 OK (focused cell 0x129 in PM 7).

Build command (replace MODE/VER):

```bash
CP_SCPOK_MODE=MODE python3 tools/patch_color_profile_full.py \
  work/OLY_E_139_1600_0000_0000.BIN out/reboot_tests/E1399999_vVER.bin \
  --clean --editor \
  --donor ~/om-emu/fw/old/OLY_E_122_3101_0000_0000.BIN --version 0xVER
```

Flash each file as DCOLYMP/E1399999.BIN.  The camera test sequence:

1. Power on, press OK, navigate to Picture Mode -> Color Profile (PM 7).
2. Open the SCP, move to the Saturation cell (Slot 20, setting 0x129).
3. Press OK and record:
   - Did the camera reboot?
   - Did the SCP hide?
   - Did the editor appear?
   - Do RIGHT / UP change the selected bar?
   - Does INFO/MENU return to the SCP?
4. Record the outcome for each build.

| Build | `CP_SCPOK_MODE` | SHA-256 | What it isolates | Expected on camera |
|---|---|---|---|---|
| `out/reboot_tests/E1399999_v2700.bin` | `off` | `463296adfb9337fea4b2b8e2ff1d5aa5b9cf168af23421dd652841d2568fa0c9` | No SCP-OK hook; stock Saturation direct-function page | Stock Saturation slider appears and exits cleanly, no reboot |
| `out/reboot_tests/E1399999_v2701.bin` | `hook` | `9d79e733717b181e14e6c2051d0be163823f3fc1d13d40c56fb0afd3afd0526f` | Hook injection/stack/return only; matches Slot 20 + PM 7 then returns via 0x60e7eaa4 | No screen change, no reboot |
| `out/reboot_tests/E1399999_v2702.bin` | `dispatch` | `00c2f4d37b59c8da31b5000ce7f070d8f863c6e122e7e179c18c82d86a512882` | Hook + `GROUP_DISPATCH(0x12, 0x13b2)` only | No screen change, no reboot |
| `out/reboot_tests/E1399999_v2703.bin` | `builder` | `72353f417ee1a7dfc862cbb3f651d0efa5fec3b435eee5652b5047f277afe42b` | Hook + `OPEN_HELPER` (group dispatch + host builder + SESSION), no hide/draw | No screen change, no reboot |
| `out/reboot_tests/E1399999_v2704.bin` | `hide` | `48102be69d24c49681005211dd6cbad1b359c99c3a4fe6fb376d76038d1db897` | Hook + `OPEN_HELPER` + hide SCP widget (`0x60ed582d(561,100)`), no draw | SCP hidden, no bars, no reboot |
| `out/reboot_tests/E1399999_v2705.bin` | `full` | `632ff31b23bdc3381835469604af433de0178c55e5f59965581ab292722df212` | Full v0x2509 behavior: OPEN_HELPER + hide + INFO_ARM -> deferred `PAL_CODE` + `REDRAW` | Editor bars appear; known to reboot on hardware |

Decision tree:

- T0 reboots: stock Saturation page / PM 7 setup is the cause; stop and fix native mode first.
- T1 reboots: the Slot-20 hook, stack frame, or early return from 0x60e7ea89 is the cause.
- T1 passes, T2 reboots: `GROUP_DISPATCH(0x12, 0x13b2)` / lifted factory / 0x60e46cd5 gate is the cause.
- T2 passes, T3 reboots: `shared["builder"]` (0x612efe8a) or host container construction is the cause.
- T3 passes, T4 reboots: hiding the SCP widget with 0x60ed582d(561,100) or the post-hide context is the cause.
- T4 passes, T5 reboots: the deferred `PAL_CODE` / `REDRAW` / OSD draw path is the cause; next split PAL_CODE vs REDRAW vs BG_CLEAR_CODE.

OM-Emu status: T1, T2, T3 and T5 boot and run under
`--cpu-faults strict --osd-errors fail` with no CPU faults or OSD errors.
T4 was rebuilt after the same change and compiles deterministically.
The camera results are still required to choose the failing stage.

## INFO bisect series (CP_SCPOK_MODE=off, CP_INFO_MODE=...)

Camera result on v2700: Saturation cell OK is safe (stock page), but pressing **INFO in the SCP Picture Mode picker** still reboots.
These builds keep the Saturation cell stock and vary only the INFO hook at `0x60e7e4e6`.

Camera steps:

1. Power on, OK to SCP, navigate to Picture Mode, OK to the Picture Mode picker.
2. Select Color Profile (PM 7) and press INFO.
3. Record whether the camera reboots, does nothing, or opens the editor.

| Build | `CP_INFO_MODE` | SHA-256 | Isolates |
|---|---|---|---|
| `out/reboot_tests/E1399999_v2710.bin` | `off` | `d2d4a691db24519124c9beb71c95faa4545b99661c2c3ec5954ec700bbb94a38` | No INFO hook (stock INFO) |
| `out/reboot_tests/E1399999_v2711.bin` | `hook` | `3ace43bd573800aebabdaf7275e19c8628f5edcd6cd0442f1e2e104ee4778e32` | INFO hook + getter(0x6f) + return only |
| `out/reboot_tests/E1399999_v2712.bin` | `dispatch` | `d875dcee66a022a0593987bcb4e1e13cb779bf721356d875be3d48a072faf458` | + `GROUP_DISPATCH(0x12, 0x13b2)` only |
| `out/reboot_tests/E1399999_v2713.bin` | `builder` | `c40fb38e5c9ca1514230d7fc110eda0f5cbe65ad90c8a22f8adfdc9bfa2560c5` | + `OPEN_HELPER` (group dispatch + builder + SESSION), no draw |
| `out/reboot_tests/E1399999_v2714.bin` | `full` | `398b006c96a14c419d78f2ce6a7e099e09e87424fd169e90a250e34f809cc62a` | Full INFO open + `INFO_ARM` + deferred `PAL_CODE` + `REDRAW` |

Decision tree:

- v2710 reboots: stock INFO handling or another included stage is the cause.
- v2711 reboots: the `0x60e7e4e6` stub, its stack frame, or returning to `0x60e7e4ec` is the cause.
- v2712 reboots: `GROUP_DISPATCH(0x12, 0x13b2)` / lifted factory / gate `0x612d81d3` is the cause.
- v2713 reboots: `shared["builder"]` or host container construction is the cause.
- v2714 reboots: the deferred `PAL_CODE` / `REDRAW` / OSD draw path is the cause.

All five builds boot and pass OM-Emu `--cpu-faults strict --osd-errors fail`; camera results are required to identify the failing stage.
