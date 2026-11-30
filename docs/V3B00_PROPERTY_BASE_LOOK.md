# `0x3b00` per-slot Custom base look via property getter

**Status: CAMERA-NEGATIVE. DO NOT FLASH. Consumed historical record only.**
The assistant did not flash. The user flashed this build and reported that the
six-look picker still cross-talks, Gradation still has two blank options, and
Saturation/Contrast remain inert. SCP settings did stay independent. Restore
official 1.6 before any further test.

```text
E1399999_SevenCustomSlots_v3B00_propertyBaseLook.BIN
SHA-256 3115144ee55a80efbbbc0a634e6699fd1ac209213271e09fc780d1671160f1dd
Version 0x3b00 (head/tail word at block 0 offset 0x10)
```

Official base only:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

Build command:

```sh
python3 tools/patch_seven_custom_slots_v3b00.py \
  OLY_E_139_1600_0000_0000.BIN \
  E1399999_SevenCustomSlots_v3B00_propertyBaseLook.BIN
```

Version `0x3b00` is consumed by this artifact. Prior labels are consumed:
`0x3600` is camera-proven for SCP independence but cross-talks on the picker;
`0x3700` is camera-negative; `0x3800` had an inert sign-extended compare;
`0x3900` redirected original Custom to `0x6be9[6]`; `0x3a00` kept `BHI` and
still redirected filter `6`. Do not reuse any of those labels.

## What changed

`0x3b00` starts from camera-tested `0x3600`:

- Probe A's seven `{pipeline 6, filter i}` validator compounds.
- Full Custom detail route and synthesized six-look name table.
- Canonical getter/setter SID bank at `0x600d8800`:

  ```text
  0 -> 0x0136   1 -> 0x0137   2 -> 0x0138   3 -> 0x0139
  4 -> 0x013a   5 -> 0x013b   6 -> 0x00d3   7 -> 0x00d3
  ```

- Six repointed effect-SID rows, stock GUI order `7,0,1,2,5,3,6`.
- No `0x2b00` seed-8 change, no new main-menu or Art Filter slot, no literal
  EXIF patch.

The three camera-negative `0x3700` direct SID-read hooks at `0x60df498f`,
`0x60df786d`, and `0x60e079c3` are **not** present; those sites remain stock.

On top of `0x3600`, `0x3b00` adds one narrow hook on the low-level property
getter at `0x6005fa9c`. A 97-byte stub at `0x600d8810` replays the stock
prologue and, only for a mode-0 read of property word `0x9d11`, checks:

```text
0x6f == 6                         (Custom mode)
0x6af <= 5                        (one of the six synthetic looks)
property 0x9d11 -> property 0x6be9 with variant d1 = filter 0..5
```

The guard is `CMP imm8,6 ; BCC fallback`. On Mn103, `BCC` after `CMP` branches
when the unsigned value is greater than or equal to the immediate, so filter
`6` and any larger value take the stock fallback. This matters because
original Custom's banked SID `0xd3` uses property entry `{0x9d11,0}`; only
filters `0..5` map to SIDs `0x0136..0x013b` and `{0x6be9,0..5}`.

Both `0x9d11` loads use zero-extending `MOV imm32,Dn`. `MOV imm16,Dn`
sign-extends `0x9d11` to `0xffff9d11` and made the withdrawn `0x3800` compare
always fail.

## Deterministic static validation

```text
base_sha256        4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
candidate_sha256   3115144ee55a80efbbbc0a634e6699fd1ac209213271e09fc780d1671160f1dd
blocks             6; stored==calc for input and output
version            0x1600 -> 0x3b00 in both head and tail
non-main blocks    byte-identical
GUI ALT            [7, 0, 1, 2, 5, 3, 6], unchanged
validator entries  {0:(6,0),1:(6,1),2:(6,2),3:(6,3),4:(6,4),5:(6,5),6:(6,6)}
entries 7..25      byte-identical
validator REC      byte-identical
bank               0x136 0x137 0x138 0x139 0x13a 0x13b 0xd3 0xd3
property stub      97 bytes, imm32 0x9d11 loads, CMP 6,d0 + BCC fallback
direct sites       stock bytes at 0x60df498f, 0x60df786d, 0x60e079c3
reserved region    0x600d7000..0x600d77ff untouched
SCP seed-8         absent; stock seeds unchanged
blob B round-trip  stock and candidate unpack/pack identically
blob B size        0x28959c -> 0x28953f compressed bytes
blob B diff        71 logical words
expanded diff      503 bytes in 191 aligned logical words
```

Also passed:

```text
python3 tools/olyfw.py verify E1399999_SevenCustomSlots_v3B00_propertyBaseLook.BIN
  round trip OK: rebuilt file is byte-identical
python3 tools/patch_seven_custom_slots_v3b00.py OLY_E_139_1600_0000_0000.BIN REBUILD.BIN
cmp REBUILD.BIN E1399999_SevenCustomSlots_v3B00_propertyBaseLook.BIN
  deterministic rebuild: byte-identical
```

## Emulator execution evidence

An overlay containing the exact logical edits was applied to official 1.6:

```text
mods id        perslot3b00
overlay edits  191
bytes changed  503
script         214 steps, passed, no poke, no errors
```

Evidence files:

```text
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3b00_emu/perslot3b00.mods.json
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3b00_emu/final_evidence/out.jsonl
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3b00_emu/final_evidence/script.txt
```

The scripted seven-slot navigation reached all seven standard rows. Explicit
property reads after each slot gave:

| GUI row | filter `0x6af` | `setting:0xd3` | property `0x9d11` result | path |
|---:|---:|---:|---:|---|
| 7 | 0 | 5 | 4 | substituted to `0x6be9[0]` |
| 0 | 1 | 2 | 3 | substituted to `0x6be9[1]` |
| 1 | 2 | 1 | 2 | substituted to `0x6be9[2]` |
| 2 | 3 | 0 | 1 | substituted to `0x6be9[3]` |
| 5 | 4 | 7 | 7 | substituted to `0x6be9[4]` |
| 3 | 5 | 0 | 1 | substituted to `0x6be9[5]` |
| 6 | 6 | 0 | 1 | stock fallback `0x9d11` |

Aggregate trace counts over the whole script:

```text
property stub entry 0x500b77f0          68731
compare/BNE         0x500b77f7          68731
nested 0x6f getter  0x500b780f             26
CMP 6,d0 mode       0x500b7816             26
nested 0x6af getter 0x500b781a             26
CMP 6,d0 filter     0x500b7824             26
BCC fallback branch 0x500b7826             26
substitution MOV    0x500b7829              6
fallback MOV        0x500b7830             20
canonical getter    0x500b78e0          63828
canonical setter    0x500b7960            324
bank reads          0x600d8800+16:r       127
```

The bank remained `36013701380139013a013b01d300d300` throughout. The seven
explicit post-navigation reads show exactly six substitutions (filters `0..5`)
and one stock fallback (filter `6`). The larger fallback total also includes
non-Custom property reads elsewhere in the script.

## Camera result and disposition

The user flashed this build and reported:

```text
picker still cross-talks
Gradation still has two blank options
Saturation/Contrast remain inert
SCP settings remain independent
```

That makes `0x3b00` camera-negative. The emulator result was not reproduced on
hardware. The remaining symptoms are consistent with the earlier static finding
that the full fix also needs per-slot banks for `0xcd`/`0xce`/`0xcf`/`0xd0`,
the cache/mirror/synchronizer paths, and all core base-look readers, not only a
low-level `0x9d11` getter hook. `tools/patch_seven_custom_slots_v3b00.py` now
refuses to rebuild this version. Do not reflash it. Restore official 1.6.

## PROVEN vs INFERRED vs NOT PROVEN

**PROVEN statically**

- Base hash, block checksums, version label, exact diff scope, reserved-region
  preservation, bank/stub layout, blob round-trip, seed-8 absence,
  zero-extending `0x9d11` loads, `CMP 6,d0 ; BCC fallback`, stock direct sites,
  and deterministic rebuild.
- The withdrawn `0x3800`, `0x3900`, and `0x3a00` bugs are absent.

**PROVEN in emulator**

- All seven standard rows reach the Custom detail route.
- Canonical getter/setter remain distinct per slot and the bank is unchanged.
- The property stub substitutes for filters `0..5` only; filter `6` takes the
  stock fallback.
- Property `0x9d11` no longer returns the same global value across the six
  synthetic slots, while original Custom keeps the stock property path.

**INFERRED**

- Rendering and EXIF follow the redirected property word because `0x9d11` is
  the traced EXIF base-look property and `0x6be9[filter]` is the physical store
  used by canonical SIDs `0x0136..0x013b`. This is a code-path inference, not
  a hardware measurement.

**NOT PROVEN / DISPROVEN ON HARDWARE**

- The inferred rendering/EXIF behavior was disproven for the picker, Gradation,
  and Saturation/Contrast. Reset boot, updater acceptance, flash safety,
  hardware timing/interrupts, actual ISP pixels, and captured-file EXIF were
  not measured by the assistant.

## Historical user acceptance checklist (no longer valid)

1. Restore official 1.6 first.
2. Flash only
   `E1399999_SevenCustomSlots_v3B00_propertyBaseLook.BIN` with SHA-256
   `3115144ee55a80efbbbc0a634e6699fd1ac209213271e09fc780d1671160f1dd`.
3. Reboot at least twice; confirm no boot loop.
4. Confirm Picture Mode order is still `7,0,1,2,5,3,6` and no new main-menu or
   Art Filter slot appeared.
5. Change the six-look picker in one of the six synthetic slots; verify only
   that slot's rendered base look changes.
6. Repeat across the six synthetic slots and confirm original Custom still
   behaves like stock Custom.
7. Confirm each slot still keeps its own SCP settings.
8. Confirm Gradation remains per-slot with no blank options.
9. Confirm Saturation and Contrast remain active and per-slot.
10. Capture one frame per slot and report EXIF Picture Mode/Base Look.

If any slot still cross-talks, restore official 1.6 and report the build as a
negative result. Do not keep it installed.
