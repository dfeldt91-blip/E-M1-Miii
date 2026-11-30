# `0x2c00` design proposal — runtime-scoped six-look picker

**Status: approved, built as `0x3200`, and camera-negative. Route 1 as
implemented is disproved; do not reuse it.**

This document is the Phase 2 proposal produced from the completed Phase 1
research. The filename retains its original Phase 2 label, but the user later
resolved the version-label conflict in favor of fresh version `0x3200`.
`tools/patch_seven_custom_slots_v3200.py` implemented the approved Route 1
build, and `docs/V3200_BUILD_AUDIT.md` records the static gates, exact delta,
and negative camera result. Follow-up read-only research is in
`docs/V3300_ROUTE_RESEARCH.md`; it is not an approved build. The user restores
official 1.6 before any camera test. The user alone flashes and tests; the
assistant never flashes.

Required base for any future build:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

The user restores official 1.6 before any camera test. The user alone flashes
and tests. The assistant never flashes.

---

## Prior results used as input

| Artifact / result | Status |
|---|---|
| v10 | camera-passed monochrome baseline |
| Probe A | camera-passed; seven distinct `{6,i}` `0x6f` compounds |
| Probe B | camera-negative; lower live-cell edits had no visible effect |
| `0x2a00` | boots safely, no six-look picker, all slots still monochrome, settings independent |
| `0x2b00` | boot loop; do-not-use |
| `/private/tmp/corrected_hook.bin` | stale broad-hook artifact; audit-only, do-not-reuse |
| SID `0xd3` trace | complete; see `docs/CORRECTED_HOOK_DESIGN.md` boot-loop section |

The `0x2a00` camera result showed one useful partial effect: the Gradation cell
rendered six entries, but with wrong labels
(`blank / Low / Normal / High / blank / Auto`). That means the count/pointer
edits are partly visible, but the SCP cell reads the wrong label slice.

The `0x2b00` exact semantic delta was seven bytes in decompressed blob B:
the `+4` seed of each of the seven `0x611c1f70` records was changed to `0x08`.
No other behavioral layer was added.

---

## PROVEN findings

### Canonical property path

- `0x608a8852` is a lazy singleton getter for
  `OlyApiSettingControllerController`.
  - Global instance pointer: `0x61e85554`.
  - Static singleton: `0x621c97e4`.
  - Constructor: `0x608a88b7`, vptr `0x60b6a654`.
  - Vtable `+8` is `0x608a8ccf`; `+4` is `0x608a99bf`.
- In `0x60df4964`, SID `0xd3` is read through vtable `+8`:
  - `0x60df4980`: `CALL 0x608a8852`
  - `0x60df498d`: `a1 = SP+0x14`
  - `0x60df498f`: `d0 = 0xd3`
  - `0x60df4992`: `CALLS` → `0x608a8ccf`
- `0x608a8ccf` writes the backend result into the output memory word and
  returns `0`; the value is not returned in `d0`.
- Backend path for SID `0xd3`:
  - `0x608d57a2` → `0x602ca6a5` → `0x602cb8f4`
  - type decision `0x602dc310` → `0x602dc377` → `0x602dc79b`
  - descriptor `0x9d11` is type `2`
  - canonical getter `0x602eeec8` → `0x602eeed1` → `0x602eeff9` →
    `0x602ef249` → `0x602efd7c` → `0x6005fa9c` → `0x60060140`
- Descriptor `0x9d11` has bit `8` set and width `&7 = 1`, so the live value is a
  **signed byte**.
- Runtime backing pointers are in BSS outside
  `/private/tmp/main_runtime.bin`: primary pointer `0xa26a8c54`, alternate
  pointer `0xa26b0c54`, and related storage `0xa26dde50`. The exact live byte at
  boot cannot be recovered from the static image.

### `0xd3` metadata and default

- Property entry: SID `0xd3` → `{descriptor 0x9d11, converter 0}` at
  `0x604e50dc`.
- Validator record `0x604da7d0` points to list `0x604bcb74` and ALT
  `0x604ae89c`.
- The six row keys at `0x611c9ac4` are `{7,0,1,2,5,3}`. There is no key `6`.
- Raw default-restore word for SID `0xd3` is at `0x604f4494` and is
  `0xfb45` (bytes `45 fb`). Its exact user-visible interpretation through the
  converter is **INFERRED**; if passed directly it is not one of the six valid
  row keys.

### SCP selector chain

- Key `6` dispatcher entry: `0x611941dc` → `0x60deb2a1`.
- Scan: `0x60deb3cd`, records at `0x611c1f70`, stride `12`.
- Match calls `0x60ddd210(record+4, 3)`.
- Key `3` → `0x60df44b1`.
- `0x60df45ad` copies `MOVHU(record+4)` into child `+64`.
- Child table `0x611cab38` has key `0x08` → `0x60df4964`.
- Stock seeds `0x1c, 0x32, 0x42, 0x43, 0x44, 0x45, 0x46` are absent from
  `0x611cab38` and use fallback `0x60df46b7`.
- Both stock fallback and patched seed-8 paths allocate the same 92-byte child
  with vtable `0x611cb4f4`. No object-layout mismatch was found.

### `0x60df4964` failure behavior

- Entry zeroes `SP+0x14` and `SP+0x0c`, and sets child `+74 = 0xffff`.
- On a valid row match, child `+72 = row+2`, arrays are allocated at `+76/+80`,
  and flags/selection/defaults are filled.
- If `0xd3` is outside `{7,0,1,2,5,3}`, the six-row scan ends with child
  `+72 = 0`, `+74 = 0xffff`, and `+76/+80` possibly null.
- No in-function null dereference is proven.
- Child vtable guards `0x60df4556`, `0x60df455c`, `0x60df4562`, and
  `0x60df458c` return sentinel values (`0xc80` / `1`) for empty or out-of-range
  children.
- If the getter fails and returns `0`, that is **not** an error: key `0` is a
  valid row at `0x611c9ad0`, with SID list `{0xd3,0xce,0xcd,0xcf,0xd0}`.
- Other code still tests child `+64` for legacy keys, e.g. `0x60df4779`
  expects `0x42`, `0x60df4922` expects `0x9e`, and `0x60df4c36` expects `0x59`.
  Key `8` is not among them.

### Stale hook artifact

`/private/tmp/corrected_hook.bin` is `0x199` bytes, SHA-256
`a50201497ba7f29029c1e43afc80a507500709baedd3b0745544428e0328ea3e`.

- Patch bytes decode as expected:
  - getter `0x602eeed6`: `dc 09 06 df ff` → `JMP 0x600df4df`
  - setter `0x602eef39`: `dc 77 06 df ff cb cb` → `JMP 0x600df5b0`, plus two NOPs
- The file contains only stubs at `0x600df4df` and `0x600df5b0`.
- It reads GUI via forbidden absolute RAM:
  `MOV 0xa2627e36,a0` / `MOVHU (a0),d0`.
- It translates nine SID classes, not only `0xd3`:
  `0xd3, 0xcd, 0xce, 0xcf, 0xd0, 0x134, 0xd1, 0xd2, 0x6f5`.
- Referenced tables at `0x600df414`, `0x600df41c`, and `0x600df49a` are outside
  the file.
- Verdict: stale broad-hook design, audit-only, do-not-reuse.

---

## `0x2b00` failure model

**INFERRED, high confidence:**

`v2b00` replaced seven independent static-seed SCP children with seven objects
that all carry `+64 = 8` and are built by `0x60df4964` from live SID `0xd3`.
That creates two coupled risks:

1. **Empty-child risk.** If `0xd3` is unsupported at construction time, the
   child ends with `+72 = 0`, `+74 = 0xffff`, and empty/sentinel arrays. The raw
   default word `0xfb45` is not one of the six row keys, although converter
   interpretation is not proven.
2. **Semantic mismatch risk.** Even with a valid `0xd3`, all seven objects now
   share one SID-driven builder while downstream code still tests legacy `+64`
   keys such as `0x42`, `0x9e`, and `0x59`. Key `8` is not one of those checks.

A getter failure is silent and maps to key `0`, so it is less likely to produce
an empty child than an unsupported-but-nonzero value.

GUI6 record `0x611c1fbc` (stock seed `0x44`) remains the leading single-record
overlap candidate, but no static evidence isolates it as the cause.

No crash dump or dynamic trace is available. The final failing instruction is
not proven.

---

## Options considered and risk ranking

| Rank | Route | Summary | Main benefit | Main risk |
|---:|---|---|---|---|
| 1 | **Runtime-scoped detail actuator forcing** | Keep stock SCP seeds; force the Picture Mode detail SCP actuator to use the Custom six-look branch for all seven slots | Avoids the proven startup construction change entirely; targets the cell/picker path that `0x2a00` failed to change | Needs proof that `0x60e079c3` reads `0xd3` through the hooked getter and that the actuator is only detail-scoped |
| 2 | Fail-closed seed-8 builder | Keep seed `8`, harden `0x60df4964` to choose a known-good static row on invalid `0xd3` | Directly addresses empty child | Simple fallback to `0x60df46b7` does not help because `0x611ca080` has no key `8`; needs a new per-slot static fallback table; semantic `+64` mismatch remains |
| 3 | Per-slot `0xd3` initialization/validation | Force each repurposed SID to a valid base-look key before SCP construction | Could make route 2 work | Backing bytes are in BSS outside the static image; init order unresolved; high cross-talk risk |
| 4 | Leave GUI6 unchanged | Keep `0x611c1fbc` seed `0x44`, patch only the other six | Lowest single-record risk change | Does not address the general empty-child or semantic mechanism; low efficacy alone |
| 5 | Global NOP/force of `0x60e079b2` without scoping | Force Custom branch everywhere | Simple byte change | Previously identified as higher-risk/unapproved; not recommended |

---

## Recommended design: Route 1

### Goal

Expose the six base looks in the Picture Mode detail SCP for all seven standard
slots **without** changing startup SCP child construction.

### Layers to retain from `0x2a00`

1. **Probe A validator** at `0x604bc4f4`, stride `0x40`, entries `0..6`,
   with seven distinct `{6,i}` compounds. Keep ALT `0x604ae834` unchanged.
2. **Bank at `0x600d8800`**, indexed by main GUI value:
   `7→0x0136`, `0→0x0137`, `1→0x0138`, `2→0x0139`, `5→0x013a`,
   `3→0x013b`, `6→0x00d3`, `4→0x00d3`, `>7→0x00d3`.
3. **Canonical getter/setter hooks**:
   - getter site `0x602eeed6` → stub `0x600d8900`
   - setter site `0x602eef39` → stub `0x600d8980`
   - GUI source must remain the recursion-guarded SID `0x6f` accessor.
4. **Per-slot validator/descriptor repointing** from `0x2a00`:
   - validators `0x604da820 + 0x14*i`, `i=0..5`
   - descriptor rows `0x611bb68c`, `0x611bb740`, `0x611bb7d0`,
     `0x611bb860`, `0x611bb8f0`, `0x611bb9a4`

### Change relative to `0x2a00`

- **Do not** apply the `0x2b00` seed patch. Leave the seven `0x611c1f70`
  record `+4` seeds at their stock values:
  `0x1c, 0x32, 0x42, 0x43, 0x44, 0x45, 0x46`.
- At the Picture Mode detail actuator `0x60e0783f`, neutralize the
  `GUI == 6` test at `0x60e079b2` so all seven GUI values enter the existing
  Custom branch at `0x60e079b5`.
  - Exact opcode bytes and branch target must be re-derived before any build.
  - This is a design point only; no bytes are proposed here.
- Keep the `0xd3` read at `0x60e079c3`. Verify statically that it reaches the
  hooked canonical getter. If it does not, add a narrow redirection at that
  site only; do not broaden the SID hook.
- Correct the label-slice problem seen on `0x2a00`: static analysis proved that
  no dedicated six-entry name table exists; every candidate is a prefix of a
  longer shared table. The build synthesizes the exact six records from the
  `0x611b3f94` prefix into free padding at `0x600d8a00` and repoints the six
  descriptor name fields there, so no trailing Gradation/Auto labels remain
  reachable through the count. Camera verification is still required.

### Explicitly not included

- No change to the seven `0x611c1f70` `+4` seeds.
- No NOP at `0x60e079b2` outside the detail actuator context.
- No literal EXIF patch.
- No Art Filter slots and no new main-menu slot.
- No mirroring of `0x136`–`0x13b` to `{0x9d11,0}`; keep `{0x6be9,0..5}`.
- No allocation in `0x600d7000`–`0x600d7800`.
- No reuse of `/private/tmp/corrected_hook.bin`.
- No per-slot `0xd3` BSS initialization unless a later gate proves it necessary.

---

## Gates before any build

1. Resolve the version-label conflict in documentation; resolved by the user
   to `0x3200`.
2. Disassemble `0x60e0783f` through the branch at `0x60e079b2` and prove the
   exact bytes needed to force `0x60e079b5`.
3. Prove that `0x60e079c3` reaches the canonical `0xd3` getter hook. If it uses
   a direct property-word access, identify the smallest safe redirection.
4. Prove that `0x60e0783f` is invoked only from the Picture Mode detail SCP
   path and not during boot.
5. Resolve the six-entry name table issue: no dedicated table exists; verify
   the synthesized six-record copy at `0x600d8a00` and the six descriptor
   repointings.
6. Re-verify that `0x600d8800`, `0x600d8900`, and `0x600d8980` remain free in
   the official 1.6 plaintext.
7. Only after explicit user approval: build from official 1.6, recompute all
   block checksums, run `python3 tools/olyfw.py verify`, rebuild
   deterministically, and audit the exact diff.
8. User restores official 1.6 before flashing. User alone flashes and tests.

---

## If approved, camera checks should cover

1. Boots without loop.
2. Original main-menu labels and GUI order `7,0,1,2,5,3,6`.
3. Six-look picker appears in all seven standard slots.
4. Picker labels are exactly
   `i-Enhance / Vivid / Natural / Muted / Portrait / Monochrome`, not
   `blank / Low / Normal / High / blank / Auto`.
5. Picker values are independent across slots and survive reboot.
6. Contrast/sharpness/saturation and other per-slot settings remain
   independent.
7. Image rendering follows the selected base look rather than staying stuck on
   Probe A monochrome.
8. EXIF behavior is observed and recorded; no literal EXIF patch is applied.
9. No cross-talk into Art Filter slots or unrelated menus.

---

## PROVEN vs INFERRED summary

**PROVEN:** official base hash; all prior camera results; `0x2b00` exact delta;
singleton/accessor chain for `0xd3`; property descriptor `0x9d11`; six row keys
`{7,0,1,2,5,3}`; raw default word `0xfb45`; empty-child field states on
no-match; getter failure coercion to key `0`; common child shape; legacy `+64`
checks; stale artifact behavior; no object-layout mismatch.

**PROVEN (later static work):** no standalone six-entry name table exists;
`0x611b3f94+0..5` are the exact intended base-look records and `+6..` are
unrelated shared options; the actuator branch bytes are `ca 07 cb cb`; the
detail path bypasses the canonical getter through a direct vtable call.

**INFERRED:** converter interpretation of `0xfb45`; exact live `0xd3` value at
startup; which of empty-child versus semantic mismatch dominates the boot loop;
GUI6 as the single offending record; that forcing the detail actuator Custom
branch exposes the picker in all seven slots; that the banker stub mapping is
safe at runtime; that the SCP label consumer honors the synthesized name table
and count; overall camera success of Route 1.
