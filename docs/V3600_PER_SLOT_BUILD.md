# `0x3600` per-slot Custom base-look test build

**Status: deterministic static + emulator build prepared. Not camera-tested.**
The assistant did not flash and did not camera-test. The user must restore
official 1.6 before flashing. Treat hardware acceptance as open until the user
reports it.

This is the intended successor to the camera-negative `0x3300` full-detail
build. `0x3300` proved that the full Custom detail route works on hardware, but
its single global `MODE_CUSTOM_COLORTONE` (`0xd3`) made every slot share one
six-look value. `0x3600` keeps that detail route and adds per-slot SID
virtualization for logical `0xd3`.

## Artifact

```text
E1399999_SevenCustomSlots_v3600_perSlot.BIN
SHA-256 8f764146dea32b3e8d0e51e5c80ff31892025200fbfdac1786c4aea0356c5dbf
Version 0x3600 (head/tail word at block 0 offset 0x10)
```

Official base only:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

Build command:

```sh
python3 tools/patch_seven_custom_slots_v3600.py \
  OLY_E_139_1600_0000_0000.BIN \
  E1399999_SevenCustomSlots_v3600_perSlot.BIN
```

Version `0x3600` is consumed by this artifact and must not be reused. Earlier
`0x3600` hash `a5232ebb25142b432e40be0d7774259ab5198acb6311ca05aa031856de263c40`
is superseded: it addressed the SID bank with a 4-byte stride instead of a
2-byte stride. Do not flash it. A separate detail-banker experiment
(`446add7763baab13c451023d1139070757818562a3212761ba79d07fba84ffce`) was also
rejected and is not the delivered artifact.

## What changed

1. **Probe A validator retained.** SID `0x6f` has seven camera-proven
   `{pipeline 6, filter i}` compounds. The standard GUI row order and ALT are
   unchanged: `7,0,1,2,5,3,6`. The raw `0x6f` getter returns pipeline `6` for
   every standard slot, so it cannot select a per-slot bank.

2. **Per-slot SID bank keyed by `0x6af` (`MODE_FILTER`).** For filter `0..6`:

   ```text
   0 (GUI 7) -> 0x0136
   1 (GUI 0) -> 0x0137
   2 (GUI 1) -> 0x0138
   3 (GUI 2) -> 0x0139
   4 (GUI 5) -> 0x013a
   5 (GUI 3) -> 0x013b
   6 (GUI 6) -> 0x00d3
   7/unused -> 0x00d3
   ```

   The bank is an array of `u16` words at `0x600d8800`; the stub uses a 2-byte
   stride. Filter `>7` and any non-Custom pipeline fall back to stock `0xd3`.

3. **Canonical SID hooks.** Getter hook `0x602eeed6` and setter hook
   `0x602eef39` jump to hand-assembled stubs at `0x600d8900` and `0x600d8980`
   (69 bytes each). Only incoming SID `0xd3` is translated. The stubs call the
   unpatched original accessor for SID `0x6f` and `0x6af`, so there is no
   recursion.

4. **Custom detail route from `0x3300`.** The seven visible Picture Mode detail
   descriptors and their source-keyed prototypes use the whole stock Custom
   template: descriptor source `0xb`, handler `0xa`, prototype builder key `8`,
   detail pointer `0x611a1f50`, row count `6`, extension pointer
   `0x6119d1b0`, extension count `2`.

5. **Effect-SID UI data.** Validators `0x604da820 + 0x14*i` and descriptor rows
   `0x611bb68c`, `0x611bb740`, `0x611bb7d0`, `0x611bb860`, `0x611bb8f0`,
   `0x611bb9a4` are repointed to the Custom six-look list/ALT/name data. A
   synthesized exact six-record name table is placed at `0x600d8a00`.

Deliberately **not** included: the `0x2b00` seed-8 change, any new main-menu
slot, any Art Filter slot, a literal EXIF patch, Probe B lower live-cell edits,
a move to property word `0x9d11`, allocation in `0x600d7000`–`0x600d7800`, and
the SCP detail-actuator branch force from `0x3200`. The latter needs a separate
direct-call banker to be useful and was camera-negative in `0x3200`; it is not
the main-menu picker path.

## Deterministic static validation

All checks below were run against the delivered artifact.

```text
base_sha256        4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
candidate_sha256   8f764146dea32b3e8d0e51e5c80ff31892025200fbfdac1786c4aea0356c5dbf
blocks             6; stored==calc for input and output
version            0x1600 -> 0x3600 in both head and tail
non-main blocks    byte-identical
GUI ALT            [7, 0, 1, 2, 5, 3, 6], unchanged
validator entries  {0:(6,0),1:(6,1),2:(6,2),3:(6,3),4:(6,4),5:(6,5),6:(6,6)}
entries 7..25      byte-identical
validator REC      byte-identical
bank               0x136 0x137 0x138 0x139 0x13a 0x13b 0xd3 0xd3
SCP seed-8         absent; all seven `0x611c1f70` record +4 words stock
reserved region    0x600d7000..0x600d77ff untouched
patch layout       bank/getter/setter/names disjoint, all in verified padding
blob B round-trip  stock and candidate both unpack/pack identically
blob B size        0x28959c -> 0x28953f compressed bytes
blob B diff        71 logical words / 120 logical bytes
                    (41 detail words + effect-row bytes)
main diff scope    validator/hooks/bank/names/records/blob B only
```

The main plaintext reports 377,348 changed bytes because the compressed blob-B
payload was recompressed. The *logical* blob-B diff is the 71 words listed
above, not 377,348 independent edits.

Also passed:

```text
python3 tools/olyfw.py verify E1399999_SevenCustomSlots_v3600_perSlot.BIN
  round trip OK: rebuilt file is byte-identical
python3 tools/patch_seven_custom_slots_v3600.py OLY_E_139_1600_0000_0000.BIN REBUILD.BIN
cmp E1399999_SevenCustomSlots_v3600_perSlot.BIN REBUILD.BIN
  deterministic rebuild: byte-identical
```

## Emulator execution evidence

An overlay containing the exact logical edits from the candidate was applied to
official 1.6 in the E139 emulator:

```text
mods id        perslot3600
overlay edits  165
bytes changed  403
```

Navigation used the standard Picture Mode detail page. After the recovered
six-look picker sequence, the seven standard rows produced:

| GUI row | filter (`0x6af`) | logical `0xd3` | physical SID written | final physical value |
|---:|---:|---:|---:|---:|
| 7 | 0 | 5 | `0x136` | 5 |
| 0 | 1 | 2 | `0x137` | 2 |
| 1 | 2 | 1 | `0x138` | 1 |
| 2 | 3 | 0 | `0x139` | 0 |
| 5 | 4 | 7 | `0x13a` | 7 |
| 3 | 5 | 0 | `0x13b` | 0 |
| 6 | 6 | 0 | `0xd3` | 0 |

The bank read remained `36013701380139013a013b01d300d300` throughout. Runtime
traces showed:

- seven setter hits with distinct physical SIDs
  (`0xd3`, `0x136`, `0x137`, `0x138`, `0x139`, `0x13a`, `0x13b`);
- getter hits for all seven physical SIDs;
- bank addresses advancing by 2 bytes per filter
  (`0x600d8800`, `0x600d8802`, ..., `0x600d880c`);
- the Custom detail entry point `0x60df4964` (`0x50dd3944`) reached on all
  seven rows.

Evidence files:

```text
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3600_emu/perslot3600.mods.json
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3600_emu/final_evidence/out.jsonl
```

## PROVEN vs INFERRED vs NOT PROVEN

**PROVEN statically**

- Official base hash, version label, checksums, block layout, exact diff scope,
  reserved-region preservation, bank/stub/namespace layout, blob round-trip,
  seed-8 absence, and deterministic rebuild.

**PROVEN in emulator**

- All seven standard rows receive distinct filter values.
- The Custom detail route is reached on all seven.
- A picker write to logical `0xd3` lands in a distinct physical SID per slot and
  does not overwrite the other six.
- The u16 bank stride is correct.

**NOT PROVEN**

- Reset boot, updater acceptance, flash safety, hardware timing/interrupts, and
  actual ISP pixels cannot be established in the emulator.
- Some hardcoded `0xd3` readers bypass the canonical hook
  (`0x60e079c3`, `0x60df7837`, `0x60f0c77e` group). The SCP detail actuator
  path in particular is separate from the main-menu picker and was deliberately
  left stock after the `0x3200` negative result.
- Hardware acceptance of independent rendering and capture remains unknown.

## User acceptance checklist

1. Restore official 1.6 first.
2. Flash only the artifact with SHA-256
   `8f764146dea32b3e8d0e51e5c80ff31892025200fbfdac1786c4aea0356c5dbf`.
3. Reboot at least twice; confirm no boot loop.
4. Confirm Picture Mode order is still `7,0,1,2,5,3,6` and no new main-menu or
   Art Filter slot appeared.
5. Open each standard slot's Custom detail page; change the six-look picker to
   a different value in one slot at a time; verify only that slot changes.
6. Verify stock Monochrome and the original Custom retain their values.
7. Verify Gradation remains per-slot.
8. Report EXIF/capture behavior separately; those are not emulator-proven.

If any slot cross-talks, the build is a negative result; restore official 1.6
and do not keep it installed.
