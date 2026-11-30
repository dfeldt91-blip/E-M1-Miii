# `0x3200` build audit — Route 1 runtime-scoped six-look picker

**Status: camera-tested and camera-negative. Do not flash. The user restored
official 1.6, flashed this build, and reported the result below. This artifact is
audit-only; it is not a replacement for the camera-passed v10 baseline.**

## Artifacts

| Item | Value |
|---|---|
| Required base | `OLY_E_139_1600_0000_0000.BIN` |
| Base SHA-256 | `4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac` |
| Builder | `tools/patch_seven_custom_slots_v3200.py` |
| Output | `E1399999_SevenCustomSlots_v3200.BIN` |
| Output SHA-256 | `0c08376a665884eb615650499b4a05cc747d90be955f09945e4cc34b312864db` |
| Camera result | Negative — do not use |
| Firmware version | `0x3200` (head/tail word at block 0 offset `0x10`) |
| Compressed blob B | `0x28959c` stock -> `0x289579` built |

Build command:

```sh
python3 tools/patch_seven_custom_slots_v3200.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_SevenCustomSlots_v3200.BIN
```

This build is Route 1 from `docs/V2C00_DESIGN_PROPOSAL.md`. It keeps the
camera-negative `0x2a00` hook/bank layers, adds the runtime-scoped detail
actuator redirect, and deliberately does **not** reapply the `0x2b00` seed-8
change that boot-looped.

## Static gates passed

- Input SHA-256 matches official 1.6.
- All six input block checksums match.
- All six output block checksums match.
- `python3 tools/olyfw.py verify /private/tmp/E1391600_v3200.BIN` reports
  `round trip OK: rebuilt file is byte-identical`.
- An independent second rebuild produced the same SHA-256 and was byte-identical
  under `cmp`.
- Stock blob B round-trips bit-identically through `olycompress.unpack/pack`
  before editing; edited blob B round-trips back to the edited bytes.
- Firmware size is unchanged.
- Block 0 head/tail version words match each other and are both `0x3200`.
- All seven `0x611c1f70 record +4` SCP seed words remain stock:
  `0x45, 0x1c, 0x32, 0x42, 0x43, 0x46, 0x44`.
- No key-8 seed exists anywhere in the 32-record SCP table.
- Physical effect SID property entries are untouched; there is no mirroring of
  `0x136`–`0x13b` to `{0x9d11,0}` and the `{0x6be9,0..5}` entries remain stock.
- Reserved region `0x600d7000..0x600d7800` is byte-for-byte unchanged.
- All new code/data allocations are in verified `0xff` padding:
  - bank `0x600d8800` (16 bytes)
  - detail banker stub `0x600d8840` (29 bytes)
  - getter stub `0x600d8900` (55 bytes)
  - setter stub `0x600d8980` (55 bytes)
  - synthesized name table `0x600d8a00` (72 bytes)
- The stale broad-hook artifact `/private/tmp/corrected_hook.bin` is not used.

## Camera result (user-reported, 2026-11-27)

The user restored official 1.6, flashed `0x3200`, and reported:

- Boot: normal; no loop or crash.
- Main Picture Mode labels and GUI order: unchanged/original.
- Six-look Custom-style picker: **not exposed** in any standard slot.
- Image rendering: all seven slots remain monochrome, matching Probe A.
- EXIF: `PictureMode = Monochrome`.
- Settings: boot/save/reboot were normal.
- Gradation: the row is present, but changing it has **no image effect**.

This makes Route 1 as implemented camera-negative. The useful Probe A result
(independent settings, original labels, monochrome capture) is still present,
but the added Route 1 layers did not expose the picker and regressed Gradation.

## Exact semantic delta from camera-negative `0x2a00`

Comparing the rebuilt `0x2a00` build
(`9664d99d8852624bfef60bf7ec51c5070432eead96cc3c4aad36767a871e4d24`) with
`0x3200`, the **decoded runtime changes** are exactly:

### Main plaintext

1. New detail banker stub at `0x600d8840`, 29 bytes:

   ```text
   f0 61 a0 07 c5 0f e0 f1 e3 fc d3 00 88 0d 60
   f0 63 ca 05 2c d3 00 f0 f2 dc 70 f1 d2 00
   ```

   It reads the already-fetched GUI word from `(a1)`, maps it through the
   existing bank at `0x600d8800`, calls the original singleton method through
   `(a2)`, and returns to `0x60e079c8`.

2. New synthesized six-entry name table at `0x600d8a00`, 72 bytes:

   ```text
   07 00 00 00 04 00 a9 0c 38 c5 1a 61
   00 00 00 00 04 00 be 0c 38 c5 1a 61
   01 00 00 00 04 00 bf 0c 38 c5 1a 61
   02 00 00 00 04 00 af 0c 38 c5 1a 61
   05 00 00 00 04 00 c0 0c 38 c5 1a 61
   03 00 00 00 04 00 6a 02 38 c5 1a 61
   ```

   These are the exact six records from the stock `0x611b3f94+0..5` prefix:
   `i-Enhance, Vivid, Natural, Muted, Portrait, Monochrome`. Static analysis
   proved no dedicated six-entry table exists;
   this removes the trailing `Off/On/Low/Standard/High/Auto` slice reachable
   from the shared table.

### Decompressed blob B

1. Detail actuator at `0x60e079ae`:

   ```text
   stock: b5 06 c8 05       CMP 6,a1 ; BEQ 0x60e079b5
   built: ca 07 cb cb       BRA 0x60e079b5 ; NOP ; NOP
   ```

   The stock `JMP 0x60e07b18` at `0x60e079b2` is overwritten by the branch and
   NOP padding; its trailing byte at `0x60e079b4` is unreachable filler.

2. Detail SID call at `0x60e079c3`:

   ```text
   stock: 2c d3 00 f0 f2       MOV 0xd3,d0 ; CALLS (a2)
   built: dc 7d 0e 2d ff       JMP 0x600d8840
   ```

3. Six descriptor name pointers at `row + 28` change from `0x611b3f94` to
   `0x600d8a00`. The affected rows are `0x611bb68c`, `0x611bb740`,
   `0x611bb7d0`, `0x611bb860`, `0x611bb8f0`, and `0x611bb9a4`. The count at
   `row + 32` remains `0x0006`.

No other decoded runtime byte differs. The raw firmware file differs widely in
the compressed blob-B payload and in block checksums/version words, as
expected.

## Scope evidence

- The only static reference to actuator entry `0x60e0783f` in the runtime image
  is `MOV 0x60e0783f,d0` at `0x60e0604f`, inside the detail-SCP setup function.
- That function is called only from `0x60e0622e` and `0x60e0625f`; both are
  thin SCP handlers reached through a function table, not boot initialization.
- The direct `0xd3` read at `0x60e079c3` does **not** pass through the canonical
  property getter hook, so the narrow banker stub was added at that one site
  instead of broadening the SID hook.

## PROVEN vs INFERRED vs DISPROVED

**PROVEN**

- Official base hash, all camera results from prior builds, and the `0x2b00`
  boot-loop delta.
- The exact actuator branch bytes and target.
- The detail path bypasses the canonical getter with a direct singleton vtable
  call; the banker stub was required at that site.
- No standalone six-entry name table exists in the runtime image; every
  candidate is a prefix/slice of a longer shared table.
- The synthesized table bytes are copied from the stock six intended records.
- All static gates listed above.

**DISPROVED by camera**

- Forcing the detail actuator at `0x60e079ae` into the Custom branch is
  sufficient to expose the six-look picker. It is not.
- The synthesized name pointer/count makes the picker labels correct on camera.
  No picker appears at all.
- Route 1 changes rendering away from Probe A monochrome. It does not; EXIF and
  capture remain monochrome.
- Repointing `0x136`–`0x13b` descriptor rows is harmless to Gradation. It is
  not: Gradation no longer affects the image.

**INFERRED / unresolved**

- Whether Gradation broke because the descriptor rows were repointed, because
  the banked `0xd3` value keyed the Custom live-cell tables with a tone level
  instead of a base-look key, or both.
- Which descriptor/category path stock Custom uses to create its six-look
  picker. The main-GUI-to-descriptor-key link remains unresolved.
- Whether a safe per-slot base-look storage can be added without consuming the
  original `0x136`–`0x13b` Gradation rows.
- Whether any later route can avoid the `0x2b00` seed-8 boot loop while exposing
  the picker in all seven slots.

## Camera checks that were required, with reported outcomes

1. The user restored official 1.6 first, then flashed `0x3200`.
2. Boot without a loop.
3. Main Picture Mode labels and GUI order remain `7,0,1,2,5,3,6`.
4. The six-look picker appears in all seven standard slots.
5. Picker labels are `i-Enhance / Vivid / Natural / Muted / Portrait /
   Monochrome`, not `blank / Low / Normal / High / blank / Auto`.
6. Picker values are independent across slots and survive reboot.
7. Contrast/sharpness/saturation and other settings remain independent.
8. Image rendering follows the selected base look rather than staying stuck on
   Probe A monochrome.
9. EXIF behavior is observed and recorded; no literal EXIF patch is applied.
10. No cross-talk into Art Filter slots or unrelated menus.

The user reported the results above; checks 3, 4, 5, 7, 8 and 9 failed or were
negative. This build must not be treated as camera-passed. Any later build must
start from official 1.6, use a fresh version, and explicitly avoid both known
failure mechanisms: the `0x2b00` seed-8 construction change and the `0x3200`
repurposing of the Gradation rows.
