# `0x3700` per-slot Custom base-look reader fix

**Status: CAMERA-NEGATIVE. DO NOT FLASH. Consumed historical record only.**
The user flashed this build and reported: Gradation regained two blank
options, Saturation/Contrast became inert, EXIF reported Muted for every slot,
and the six-look picker still cross-talked. The assistant did not flash and did
not camera-test. Restore official 1.6 before any further test.

## Why this build exists

The user flashed `0x3600` and reported:

```text
boots
all slots change when one of them changes
each has its own SCP settings
```

That confirms the `0x3600` SID bank works for SCP settings and that the firmware
remains boot-safe, but the six-look value still reaches a shared reader.

The cause is now identified: `0x3600` virtualizes the canonical getter/setter at
`0x602eeed6` / `0x602eef39`, but three base-look readers call the stock `0xd3`
getter through a singleton vtable and bypass that hook:

| Site | Role |
|---|---|
| `0x60df498f` | Custom base-look SCP selector in `0x60df4964` |
| `0x60df786d` | Custom generic-setting remap in `0x60df7837` |
| `0x60e079c3` | Custom detail SCP actuator |

`0x60df498f` is the important one for the main-menu six-look picker: it reads
SID `0xd3`, then chooses one of six base-look cell arrays from `0x611c9ac4`.
With stock `0xd3`, every slot reads the same base look even though the picker
writes different physical SIDs.

`0x3700` keeps every `0x3600` change and adds narrow banked read stubs for all
three direct sites. A superseded `0x3700` draft with SHA-256
`20fd2dfc56cf3c366678aeaffe847fb602bbe987303cbaef0a864e36b73df944` jumped to
the instruction *after* the original `CALLS (a2)` and must not be flashed.

## Artifact

```text
E1399999_SevenCustomSlots_v3700_perSlotReaders.BIN
SHA-256 957a29e42179602d846f258ba52647f23e9fe9d07c4483e248bbaad44b71a07b
Version 0x3700 (head/tail word at block 0 offset 0x10)
```

Official base only:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

Build command:

```sh
python3 tools/patch_seven_custom_slots_v3700.py \
  OLY_E_139_1600_0000_0000.BIN \
  E1399999_SevenCustomSlots_v3700_perSlotReaders.BIN
```

Version `0x3700` is consumed by this artifact. `0x3600` is consumed by the
camera-tested but cross-talking predecessor. Do not reuse either label.

## What changed on top of `0x3600`

1. **Direct SID read hooks.** At each of the three sites, the five-byte stock
   sequence `MOV 0xd3,d0 ; CALLS (a2)` is replaced by a five-byte JMP to a
   hand-assembled 67-byte stub in verified `0xff` padding:

   ```text
   0x60df498f -> stub 0x600d8810, returns to 0x60df4992
   0x60df786d -> stub 0x600d8860, returns to 0x60df7870
   0x60e079c3 -> stub 0x600d88b0, returns to 0x60e079c6
   ```

   The return target is the original `CALLS (a2)` instruction, not the
   instruction after it.

2. **Same per-slot bank.** The stub checks that raw `0x6f` reports pipeline
   `6`, reads filter `0x6af` through the unpatched getter, then maps:

   ```text
   0 (GUI 7) -> 0x0136
   1 (GUI 0) -> 0x0137
   2 (GUI 1) -> 0x0138
   3 (GUI 2) -> 0x0139
   4 (GUI 5) -> 0x013a
   5 (GUI 3) -> 0x013b
   6 (GUI 6) -> 0x00d3
   7/unused  -> 0x00d3
   ```

   The bank is `u16` at `0x600d8800`; the byte offset is `filter * 2`.

3. **Live registers preserved.** Each stub saves `a1` (getter out pointer),
   `a2` (vtable getter), and `a3` on its own stack frame before calling the
   original getter for `0x6f` and `0x6af`, then restores them before returning
   to the original vtable call.

Everything else is inherited unchanged from `0x3600`: Probe A's seven
`{pipeline 6, filter i}` compounds, full Custom detail router, canonical
getter/setter hooks, six repointed effect-SID rows, synthesized name table,
stock GUI order `7,0,1,2,5,3,6`, and no `0x2b00` seed-8 change.

Deliberately not included: new main-menu or Art Filter slots, literal EXIF
patch, Probe B lower live-cell edits, `0x600d7000`–`0x600d7800` allocation, and
the `0x3200` SCP branch force.

## Deterministic static validation

All checks below were run against the delivered artifact.

```text
base_sha256        4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
candidate_sha256   957a29e42179602d846f258ba52647f23e9fe9d07c4483e248bbaad44b71a07b
blocks             6; stored==calc for input and output
version            0x1600 -> 0x3700 in both head and tail
non-main blocks    byte-identical
GUI ALT            [7, 0, 1, 2, 5, 3, 6], unchanged
validator entries  {0:(6,0),1:(6,1),2:(6,2),3:(6,3),4:(6,4),5:(6,5),6:(6,6)}
entries 7..25      byte-identical
validator REC      byte-identical
bank               0x136 0x137 0x138 0x139 0x13a 0x13b 0xd3 0xd3
reserved region    0x600d7000..0x600d77ff untouched
patch layout       bank/getter/setter/direct stubs/names disjoint in free padding
direct sites       stock bytes verified; JMP targets verified; return = site+3
blob B round-trip  stock and candidate both unpack/pack identically
blob B size        0x28959c -> 0x289544 compressed bytes
blob B diff        77 logical words (v3600's 71 + 6 for the three read hooks)
SCP seed-8         absent
```

Also passed:

```text
python3 tools/olyfw.py verify E1399999_SevenCustomSlots_v3700_perSlotReaders.BIN
  round trip OK: rebuilt file is byte-identical
python3 tools/patch_seven_custom_slots_v3700.py OLY_E_139_1600_0000_0000.BIN REBUILD.BIN
cmp E1399999_SevenCustomSlots_v3700_perSlotReaders.BIN REBUILD.BIN
  deterministic rebuild: byte-identical
```

The main plaintext has a large byte diff because blob B is recompressed. The
*logical* blob-B diff is the exact 77 words above.

## Emulator execution evidence

An overlay containing the exact logical edits was applied to official 1.6:

```text
mods id        perslot3700
overlay edits  222
bytes changed  619
```

The scripted seven-slot navigation reached the Custom base-look builder on all
seven standard rows. Traces of the new `0x60df498f` stub showed:

| GUI row | filter | bank byte offset | SID passed to `CALLS (a2)` |
|---:|---:|---:|---:|
| 7 | 0 | `0x0` | `0x0136` |
| 0 | 1 | `0x2` | `0x0137` |
| 1 | 2 | `0x4` | `0x0138` |
| 2 | 3 | `0x6` | `0x0139` |
| 5 | 4 | `0x8` | `0x013a` |
| 3 | 5 | `0xa` | `0x013b` |
| 6 | 6 | `0xc` | `0x00d3` |

The stub was entered 14 times and reached the original vtable call 14 times;
`a1` and `a2` were restored at the call in every case. The bank read remained
`36013701380139013a013b01d300d300` throughout.

The canonical setter stub was hit 7 times with seven distinct physical SIDs:
`0xd3`, `0x136`, `0x137`, `0x138`, `0x139`, `0x13a`, `0x13b`. The canonical
getter stub was hit 106 times over the same seven SIDs.

Evidence files:

```text
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3700_emu/perslot3700.mods.json
/private/var/folders/7k/dhr59z6n0vgbv6g4hmwpgl200000gn/T/opencode/v3700_emu/final_evidence/out.jsonl
```

## PROVEN vs INFERRED vs NOT PROVEN

**PROVEN statically**

- Base hash, block checksums, version label, exact diff scope, reserved-region
  preservation, bank/stub layout, blob round-trip, seed-8 absence, and
  deterministic rebuild.
- All three direct sites contain valid JMPs to their stubs.
- Each stub's final JMP returns to the original `CALLS (a2)` instruction, not
  past it.

**PROVEN in emulator**

- All seven standard rows reach the Custom base-look builder.
- `0x60df498f` now passes a distinct physical SID per slot to the original
  singleton getter.
- Setter writes and canonical getter hits remain distinct per slot.
- The bank is unchanged and uses the correct u16 stride.

**INFERRED**

- The `0x60df786d` and `0x60e079c3` hooks are statically valid and use the same
  tested stub pattern. The scripted main-menu picker did not reach those two
  sites, so their runtime benefit for SCP pages is inferred, not proven.

**NOT PROVEN**

- Reset boot, updater acceptance, flash safety, hardware timing/interrupts, and
  actual ISP pixels cannot be established in the emulator.
- Hardware acceptance of independent rendering and capture remains unknown.

## Camera result and disposition

This build was flashed by the user and is a negative result. Do **not** use the
old acceptance checklist below; it is kept only to record what was asked of
the user at the time. Restore official 1.6 before any further build.

```text
E1399999_SevenCustomSlots_v3700_perSlotReaders.BIN
SHA-256 957a29e42179602d846f258ba52647f23e9fe9d07c4483e248bbaad44b71a07b
Status: camera-negative; consumed version label; do not flash again
```

The three direct hooks are removed from every later build, including `0x3b00`.
The EXIF "all Muted" result is explained by the global property word `0x9d11`,
while the
Gradation blanks and inert Saturation/Contrast are attributed to the direct
`0x60df786d` path; none are emulator-proven hardware causes.
