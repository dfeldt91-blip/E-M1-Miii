# Hold-ISO modifier test build

Status: **static candidate `0x1811` ready for camera test**. Restore official
firmware 1.6 before flashing, then flash
`build/E1399999_HoldISOModifier.BIN`. Earlier `0x180a`–`0x1810` drafts are
superseded; do not flash them. `0x1811` adds a genuinely new first-screen
**Hold B** target without displacing any stock target, and keeps the corrected
physical ISO hook from `0x1810`.

## Build

| Item | Value |
| --- | --- |
| Output | `build/E1399999_HoldISOModifier.BIN` |
| Base | verified official `OLY_E_139_1600_0000_0000.BIN` (SHA-256 `4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`) |
| Version word | `0x1811` (distinct from 1.6 and superseded `0x180a`–`0x1810`) |
| SHA-256 | `ce5a9920bbc21d74634ad67c702fcaf6a5faf1fff36045c418686f7999b0ba91` |
| Checksums | all six output blocks OK; `olyfw.py verify` round trip is byte-identical |
| Determinism | independent rebuilds produced the same SHA-256 |
| Base diff | non-blob runtime: 564 bytes in intended padding/validator areas plus the 1-byte compressed-size header; GUI: 56 bytes; language: 32 bytes |
| Changed stubs | router `0x600d6400` (214 B); physical ISO hook `0x600d6a80` (98 B); raw-callback jump at `0x60ce1979` (5 B); all disassembled successfully |

## Why the picker changed again

The `0x1810` row swap in GUI list `0x611a0f78` had **no visible effect**. The
camera still showed all 16 stock targets, including `L-Fn`. Static tracing
showed that the Button Function picker actually renders from seed list
`0x611c9df0`, through child table `0x61b14590`, into compiled rows at
`0x611d8fe8`. The `0x611a0f78` descriptor is not that render path.

It also showed that stock seed index 4 already contains SID `0x5c6`, which is
the stock **ISO** target. Reusing `0x5c6` could never produce a distinct
`Hold B` target. `0x1811` therefore uses the adjacent hidden custom-switch slot
**SID `0x5c7`**, which has unique label key `0x9`.

## What `0x1811` changes

- Restores the incorrect `0x180f`/`0x1810` swap in `0x611a0f78` to stock.
- Copies the stock 16-value seed at `0x611c9df0` to verified free GUI space at
  `0x612d4800` and appends `0x5c7`, making 17 values.
- Updates seed record `0x611ca308`:
  `count 0x10 -> 0x11`, `pointer 0x611c9df0 -> 0x612d4800`.
- Leaves the compiled row table count at `0x17`; the compiled row for `0x5c7`
  already exists at `0x611d935c`.
- Retargets label record `0x611d89e0` key `0x9` from string `0x23c7`
  (“Transferring”) to string `0x28d` (“Hold B”). A sweep of the label lookup
  found no stock screen reads key `0x9`, so this does not alter stock UI text.
- Adds `0x5c7` to the button-selector validator list at `0x600d6150`.
- Repoints the router and selector from `0x5c6` to `0x5c7`.
- All 16 stock first-screen targets remain untouched. `Hold B` is a new 17th
  entry, not a replacement for `L-Fn` or any other target.

## Physical ISO hook

`0x180f`'s ISO hooks were statically refuted. The corrected hook is unchanged
in `0x1811`:

- hook site `0x60ce1979` in blob B, stock bytes `cf f0 f8 fe d8`, patched with
  `jmp 0x600d6a80`;
- stub `0x600d6a80` (98 B) in verified `0xff` padding;
- raw event `0x48` (`OLY_PRESS_MENU_KEY`) sets hold flag SID `0x38d` to 1;
- raw event `0x49` (`OLY_RELEASE_MENU_KEY`) clears it to 0;
- all other raw events pass through unchanged;
- the two overwritten prologue instructions are replayed before continuing at
  `0x60ce197e`.

This chain is tied to the physical ISO button target (SID `0x23b`, internal key
`0x17`, logical press `0x0100001e`) rather than action 45 or the old `0x68`
CUSTOM4 key. The old sites `0x60cc45d2` and `0x60cc4d64` are stock.

## Camera test steps

1. Restore official firmware 1.6 on the camera.
2. Flash `build/E1399999_HoldISOModifier.BIN` (`0x1811`) and boot.
3. Confirm the version reports `0x1811`.
4. Open **Button/Dial > Button Function**.
5. Confirm all 16 stock targets are still present. A new distinct **Hold B**
   target should appear as the 17th entry (possibly on the next page). Select it.
6. On the second screen for **Hold B**, pick the desired function B.
7. Assign **HoldISO A/B** to the button that should run the A/B pair.
8. Test: normal press runs function A (stock Picture Mode behavior); hold the
   ISO button and press the same button to run function B.

If **Hold B** is missing, report the exact target list/pages you see and
whether any SCP reset occurs.

## Behavior

Adds a selectable Button Function called **HoldISO A/B** (function code 284):

- normal press of a button assigned to **HoldISO A/B** runs function A:
  stock Picture Mode behavior, action `29`, handler `0x60cc47b0`;
- while the ISO button is held, the same press runs function B instead;
- B is read from SID `0x5c7` and is press-only in this test build. Release
  still follows A's stock release path.

The target button assignment is not rewritten when ISO is held. A press-jump
stub reads the hold flag and the picked B code, then tail-jumps to either A's
stock handler or B's stock press handler. Non-type-2 picked functions, no-op
handlers, invalid codes, and the router action itself are rejected and fall
back to A. The ISO hold flag is set by physical raw press `0x48` and cleared by
physical raw release `0x49` through the hook described above.

## Camera history

- `0x180d`: router worked, but B was unreadable/unsettable because the stock
  Button Function menu did not expose the destination slot.
- `0x180e`: `HoldISO A/B` appeared in the second-screen function list, but no
  new first-screen target appeared. The validator-list change alone was not
  enough.
- `0x1810`: all 16 stock first-screen targets remained and no `Hold B` entry
  appeared. This proved the `0x611a0f78` row swap was the wrong table.
- `0x1811`: targets the actual seed/compiled-row render path and adds `0x5c7`
  as a new visible target.

Earlier `0x180c` repointed `0x60de405a` to SID `0x1b5` and caused an SCP reset;
that change is not present in any current build.

## Known limitations

- B is **press-only**. Release remains A's generic release path.
- ISO hold state uses the unused `COLOR_CREATOR_2_VIVID_1` setting (SID `0x38d`).
  It is acceptable for this standalone build but collides with
  `patch_hold_presets.py`.
- The physical ISO hook relies on raw events `0x48`/`0x49` reaching callback
  `0x60ce1979`. Static confidence is high, but the camera may emit additional
  repeat events while ISO is held; the flag stays set until raw release `0x49`.
- The old `0x180f` hooks are gone. `0x68` is `CUSTOM4`, not ISO; the ISO target
  is SID `0x23b`, internal key `0x17`, logical press `0x0100001e`, API raw
  `0x48` / `OLY_PRESS_MENU_KEY`.
- No stock target is displaced. `Hold B` uses the previously hidden adjacent
  slot SID `0x5c7`, not the stock ISO target SID `0x5c6`.
