# Second long-press function — camera test candidate v1820

Status: **static candidate `0x1820` ready for camera test**. Restore official
firmware 1.6 before installing this build. Nothing here has been camera-tested
by the builder; flashing is at your own risk. `v1819` is superseded; do not
flash it.

| Item | Value |
| --- | --- |
| Output | `build/E1399999_SecondLongpress_v1820.BIN` |
| Copy to card as | `DCOLYMP/E1399999.BIN` |
| Version word | `0x1820` |
| Base | official firmware 1.6 (`OLY_E_139_1600_0000_0000.BIN`) |
| SHA-256 | `87dcc61cdb637849c69e26e178191bf4b276a4bcd9c42ae895c2e962b27a615e` |

## What changed from `v1818` / `v1819`

`v1818` made the 12 virtual Button Function rows visible and selectable, but
Right/OK was a no-op. Static tracing found a second SID gate in the row-activation
handler at `0x60dfa8a8`:

1. The selected SID is copied to the live picker global `0x61e9e63c`.
2. It is range-checked against `0x2f..0x4ed` and hashed into the per-parent
   validator table at `0x611d2ad0`.
3. The 12 virtual SIDs are all above `0x4ed`, so stock wrote `0xffff` to the
   global and returned without opening the picker.

`v1819` added a hook at `0x60dfa8a8` that remapped the temporary comparator from
a virtual SID to its parent SID. That exposed one exception: the virtual row
whose parent is `0x5c6` was remapped to `0x5c6`, which is itself above the stock
upper bound and has no entry in `0x611d2ad0`.

`v1820` keeps the same hook but adds a separate 12-entry picker-parent table at
`0x612e0440`. It matches the capability parent table except that the virtual ISO
row uses the physical ISO target `0x23b` as its picker parent. Capability and
row availability still use the real parent `0x5c6`, so the row remains visible
and enabled. The remap stub at `0x612e0580` remains 57 bytes.

Only the temporary comparator `d1` is remapped. The picker global still holds
the virtual SID, so a picked function is saved to the new SID's own settings
record.

No other behaviour changed from `v1818`: all 16 stock first-screen targets
remain; AEL/AFL `0x23a`, `0x30`, `0x9e` and `0x4e9` remain stock; the 12 virtual
targets and scratch SID are unchanged; the raw long-press hook and both press /
release dispatcher bridges are unchanged.

## Test steps

1. Restore official firmware 1.6 on the camera.
2. Copy `build/E1399999_SecondLongpress_v1820.BIN` to the card as
   `DCOLYMP/E1399999.BIN` (only E139....BIN file on the card).
3. With the camera off, hold OK and switch it on to start the update. Wait for
   the light to stop, then power-cycle.
4. Confirm the version reports `0x1820`.
5. Open Button Function. Confirm all 16 stock targets plus the 12 new rows are
   visible and not greyed out.
6. Move to a new row and press Right/OK. The stock function picker should open.
   Check this on the row cloned from the ISO/`0x5c6` target specifically.
7. Pick a function, exit, and return to confirm the choice persisted.
8. Test the same button's stock short-press behaviour is unchanged.
9. Hold that button past the long-press threshold. The picked function should
   run; releasing should dispatch its release handler where applicable.
10. Repeat for at least one more new row to confirm the settings are independent.

## Static verification completed

- `python3 -m py_compile tools/patch_second_longpress.py` passed.
- `python3 tools/patch_second_longpress.py --check OLY_E_139_1600_0000_0000.BIN`
  passed: 12 virtual targets, 13 long events, stubs `145/191/129/61/57` bytes.
- Builder output is byte-identical to direct `patch_second_longpress.py` output.
- `olyfw.py info`: version `0x1820`, all block checksums OK.
- `olyfw.py verify`: round trip byte-identical.
- Catalog overlap check: 0 overlap pairs.
- Disassembly confirms the hook at `0x60dfa8a8`, the picker-parent table at
  `0x612e0440`, and returns to `0x60dfa8b1` / `0x60dfa997`.

## Known limitations

- Camera-tested: **no**. This is a static candidate only.
- Only currently available custom button functions are expected to work;
  histogram/levels/etc. display functions remain later scope.
- AUX1/AUX2 cloning is unchanged and stock aux-table semantics remain
  unresolved.
- The catalog entry remains experimental and is excluded from `--mods all`.
