# Corrected hook design: seven independent Custom-style Picture Mode slots

Status: **first hook build was camera-tested and is a negative result.** It
boots safely but does not expose the six-look picker or change image rendering.
Do not use it as a replacement for v10. All addresses and bytes are from official firmware
`OLY_E_139_1600_0000_0000.BIN` (SHA-256
`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`).

This supersedes the earlier versions of this document and the broad hook design
in `ALL_CUSTOM_SLOTS_FEASIBILITY.md`. Those older designs are audit-only: they
assumed direct RAM access for all SIDs, proposed a reserved scratch area, and
overstated accessor-hook coverage.

## Scope

Official 1.6 only. Seven standard Picture Mode slots, GUI order
`7,0,1,2,5,3,6` only. No Art Filter slots, no new main-menu slot, no literal
EXIF patch. User restores official 1.6 before any camera test; user performs
all flashing; assistant never flashes. Versions `0x2a00` through `0x3200` are
consumed by builds recorded here and in
`docs/HIGHLIGHT_SHADOW_MIDTONES_PROBE.md`. The next fresh version must be
`0x3300`. The `0x3000` build boots, saves/displays per-profile values, and avoids
the `v2f00` side effects, but H/S/M still has no rendering effect. `0x3100`
added a cached-rendering patch but **boot looped** and is do-not-use.
`E1399999_PerProfileTone_v3200.BIN` (SHA-256
`377cbc8ac5c0a0c0bc32983ba4b9b403237e0b93cb6661ccaa6bda4a43c217b1`) is an
isolation build with only the direct-helper fixes. User report: boots, H/S/M
varies per profile, rendering still has no effect, and negative values are
broken with `-2` appearing as `+254` (also broken in `v3000`). Static tracing
proves the canonical getter/setter, SID cache, GUI formatter, and curve table
are sign-correct; the exact sign-broken read remains UNPROVEN and no low-risk
sign-only patch was built.
Separately, `E1399999_SevenCustomSlots_v3200.BIN` (SHA-256
`0c08376a665884eb615650499b4a05cc747d90be955f09945e4cc34b312864db`) is the
Route 1 seven-slot build and is **camera-negative**: original labels, no
six-look picker, monochrome capture/EXIF, and Gradation with no image effect.
See `docs/V3200_BUILD_AUDIT.md`; do not reuse that design.

Goal: keep original main-menu/SCP labels and independent per-slot settings,
while giving every slot the six Custom base looks: i-Enhance, Vivid, Natural,
Muted, Portrait, Monochrome.

## Camera evidence already available

- **Probe A passed.** Seven distinct pipeline-6 `{6,i}` `0x6f` compounds keep
  original labels, make all seven slots monochrome, keep settings independent
  across slots and reboot, and record EXIF `Monochrome`. See
  `PROBE_A_SEVEN_COMPOUNDS.md`.
- **Probe B was a negative result.** It changed the *lower* records `0..5` of
  three live-cell tables to the values from the *upper* records `9..14`. It did
  not change the upper records. Camera behavior was unchanged from Probe A:
  original labels, monochrome, independent original settings, EXIF
  `Monochrome`. See `PROBE_B_CUSTOM_ROWS.md`.
- v10 is the camera-passed monochrome baseline. v11 is built but untested.
  v12/CustomMono is canceled and audit-only.

## Corrections to the stale design

1. `0x602eeed1`/`0x602eef32` special-case **only SID `0x1770`** through the
   RAM word `0xa2627d58 + 2*SID`. SIDs `0x6f`, `0xd3`, and `0x136`–`0x13b`
   go through descriptor lookup `0x602eeff9` and converter lookup
   `0x602ef249`. The address `0xa2627e36 = 0xa2627d58 + 2*0x6f` is the
   derived backing word for the main Picture Mode GUI value, but the canonical
   accessor does not use that fast path for `0x6f`. The hook must therefore
   read the current GUI value through the normal `0x6f` accessor path (with
   recursion protection), not by assuming that RAM word is live.
2. Probe B did **not** patch “entries 9..14”. It patched lower records `0..5`
   using upper-record values; the upper records were only the source. The
   stale claim that the Custom-branch half was changed is wrong.
3. `0x600d7000–0x600d7800` is free in the official plaintext but is already
   claimed by `builder/mods.json`, `tools/patch_aspect.py`, and
   `tools/patch_picture_modes.py`. Do not allocate there. Use `0x600d8800`
   for the bank and `0x600d8900+` for hook stubs; both areas are verified
   `0xff` and unallocated in this repository.
4. SID-level hooking does **not** cover the whole firmware. Static audits
   disagree on exact classification, but they agree that many literal `0xd3`
   uses are logs, counters, enums, object-table indices, or direct struct
   fields. Full behavioral coverage is unproven.

## PROVEN static baseline

### Canonical getter/setter and metadata

```text
0x602eeec8 -> 0x602eeed1    getter wrapper
0x602eef16 -> 0x602eef32    conditional setter wrapper
0x602eeed1: if SID == 0x1770 use RAM directly; else:
            0x602eeff9 descriptor lookup
            0x602ef249 converter lookup
0x602eef32: same split for writes, then 0x6005fb4d for non-0x1770 stores
```

Property table `0x604e4d90 + 4*SID` entries are `{descriptor, converter}`:

| SID | Entry |
|---:|---|
| `0x6f` | `{0x9481, 0}` |
| `0xd3` | `{0x9d11, 0}` |
| `0x136` | `{0x6be9, 0}` |
| `0x137` | `{0x6be9, 1}` |
| `0x138` | `{0x6be9, 2}` |
| `0x139` | `{0x6be9, 3}` |
| `0x13a` | `{0x6be9, 4}` |
| `0x13b` | `{0x6be9, 5}` |

Therefore a SID substitution at the getter/setter entry changes both
property-word selection and converter selection. Do **not** mirror all six
effect SIDs to `{0x9d11,0}`; that aliases Custom's storage and destroys
independence. Keep `0x6be9` with converter indices `0..5`.

### `0xd3` validator and effect validators

`0x604da7d0` (`0xd3`) is:

```text
d3 00 80 00 74 cb 4b 60 9c e8 4a 60 80 01 40 00 00 06 00 00
```

Its list `0x604bcb74` has six 64-byte entries, GUI values `{7,0,1,2,5,3}`,
and ALT `0x604ae89c` is `{7,0,1,2,5,3}`.

Effect validator records are `0x604da820 + 0x14*i` for `i=0..5`. Stock bytes
have flags `0x80`, element size `0x40`, total `0x100`, and a trailing `6`
field. They must be changed to total `0x180` while keeping the SID, flags,
element size, and trailing `6` unchanged.

### Descriptor rows

All six effect rows currently have:

```text
+0   SID 0x136..0x13b
+4   04 00 48 02
+12  per-effect list pointer, n=4
+28  per-effect name pointer, n=4
```

Custom row `0x611bb9c8` has:

```text
+0   d3 00 00 00
+4   04 00 cb 00
+12  38 6f 1b 61 (0x611b6f38), n=6
+28  94 3f 1b 61 (0x611b3f94), n=6
```

`0x60deaadf` proves the `+12/+16/+28/+32` fields are copied into output
descriptors. The `+6` title-ID interpretation is strongly supported by the
row tables but the rendered label remains INFERRED until camera test.

### SCP path

- `0x60e0783f` (`updateActModeDetail()`) reads main GUI `0x6f`, compares to
  `6` at `0x60e079b2`, and takes the Custom branch at `0x60e079b5`.
- The Custom branch reads `0xd3` at `0x60e079c3` and scans descriptor IDs in
  `0x611d6548`, `0x611d65c0`, `0x611d6638`, `0x611d67d0`, `0x611d6820`,
  `0x611d6848`.
- Non-Custom slots jump to `0x60e07b18` and scan live-cell tables based at
  `0x611d6500`, `0x611d6578`, `0x611d65f0`, `0x611d6668`, `0x611d6800`,
  `0x611d6830` using the main GUI value.
- `0x60df4964` reads `0xd3` at `0x60df498f` and loops exactly six records at
  `0x611c9ac4`, keyed by `{7,0,1,2,5,3}`. There is no key `6`.
- `0x60df4622`/`0x60df46b7` scan builder tables `0x611cab38` and
  `0x611ca080` using object field `+64`. PROVEN: constructors
  `0x60df45ad`/`0x60df45e5` copy their incoming `u16` selector key into
  object field `+64`; `0x611cab38` then maps that key to a builder function.
  The selector key `8` calls `0x60df4964`, which reads `0xd3` and loops the
  six records at `0x611c9ac4`. How that incoming `u16` is derived from the
  main GUI value for all seven slots remains **unresolved**. The only code
  xref found for descriptor-group key `0xa` is the MyMenu path at
  `0x60deaaf1`; it is not proven to be the SCP selector.

The corrected design does not depend on repointing descriptor-group key `0xa`
or on rewriting the Probe B cell tables. It changes the six per-slot effect
rows and the `0xd3` SID mapping. Whether that is sufficient to display a
six-look picker in SCP for non-Custom slots is INFERRED and must be camera
tested.

## Corrected data-level design

### Layer 0 — Probe A base

Apply the camera-proven Probe A `0x6f` validator change:

```text
0x604bc4f4, stride 0x40, entries 0..6:
  {7,0}->{6,0}  {1,0}->{6,1}  {2,0}->{6,2}  {3,0}->{6,3}
  {4,0}->{6,4}  {5,1}->{6,5}  {6,0}->{6,6}
ALT 0x604ae834 stays 7,0,1,2,5,3,6
```

Keep all seven compounds byte-distinct. That is required by the full-entry
reverse lookup `0x602dc296` -> `0x602dc042` -> `0x602dc102` ->
`0x602dc074` -> `0x60024080`.

### Layer 1 — per-slot `0xd3` SID bank

Place an eight-entry u16 table at `0x600d8800`, indexed by main GUI value:

| GUI | Physical SID |
|---:|---:|
| `0` | `0x0137` |
| `1` | `0x0138` |
| `2` | `0x0139` |
| `3` | `0x013b` |
| `4` | `0x00d3` (unused fallback) |
| `5` | `0x013a` |
| `6` | `0x00d3` (stock Custom) |
| `7` | `0x0136` |

If the GUI value is greater than `7`, use `0x00d3`.

### Layer 2 — canonical getter/setter hook

Hook `0x602eeed1` (getter) and `0x602eef32` (setter) at entry. When the
incoming SID is `0x00d3`:

```text
G = current value of SID 0x6f obtained through the original accessor path
SID = bank[G] if G <= 7 else 0x00d3
continue into the original getter/setter with the rewritten SID
```

The `0x6f` read must not re-enter the patched `0xd3` translation. Use either
a recursion-guarded call to the unpatched getter body for SID `0x6f`, or
replicate the canonical descriptor/converter calls (`0x602eeff9`,
`0x602ef249`, `0x602efd7c`) for SID `0x6f`. Do **not** use
`u16(0xa2627e36)` as the first-build source: it is only the algebraic form of
the `0x1770` fast-path address and is not proven live on this accessor path.

This is a **SID-only** rewrite: the stored GUI/base-look value remains
`{7,0,1,2,5,3}`, not `0..5`. `0x611c9ac4` maps those GUI values to pipeline
compounds `{6,5,5,5,5,6}`; no pipeline-6 byte change is needed solely for
this hook.

### Layer 3 — make `0x136`–`0x13b` look like `0xd3` to validators/UI

For `i = 0..5`, at `V_i = 0x604da820 + 0x14*i`, change only:

| Offset | New bytes | Meaning |
|---|---:|---|
| `+4` | `74 cb 4b 60` | list `0x604bcb74` |
| `+8` | `9c e8 4a 60` | ALT `0x604ae89c` |
| `+12` | `80 01` | total `0x180` |

Leave `+0` (SID), `+2` (`80 00`), `+14` (`40 00`), and `+16..19`
(`00 06 00 00`) unchanged.

For each descriptor row `R` below, change:

| Offset | New bytes | Meaning |
|---|---:|---|
| `+6` | `cb 00` | Custom title ID |
| `+12` | `38 6f 1b 61` | list `0x611b6f38` |
| `+16` | `06 00` | list count 6 |
| `+28` | `94 3f 1b 61` | name list `0x611b3f94` |
| `+32` | `06 00` | name count 6 |

| SID | Descriptor row |
|---:|---|
| `0x136` | `0x611bb68c` |
| `0x137` | `0x611bb740` |
| `0x138` | `0x611bb7d0` |
| `0x139` | `0x611bb860` |
| `0x13a` | `0x611bb8f0` |
| `0x13b` | `0x611bb9a4` |

### Layer 4 — do not touch

- Do not repoint all six effect SIDs to property word `0x9d11`.
- Do not repoint `0x6f` to Custom's generic `0xcd/0xce/...` SID set.
- Do not force all slots through the `0x60e079b5` Custom live-cell branch.
- Do not patch Probe B's lower cell-ID records again.
- Do not patch the literal EXIF string. Known path is numeric TIFF tag
  `0x0520` from `C+0x0c8c`.
- Do not use `0x600d7000–0x600d7800`; it is reserved by other tools.

## Hook coverage: what is and is not proven

Multiple static triages were run. They disagree on exact counts because some
scanned only `MOV 0xd3,d0/d1` and others also included `CMP 0xd3,dN`. All
triages agree on the important points:

- Generic accessor paths reach `0x602eeed1`/`0x602eef32`.
- No literal `MOV 0xd3,dN` site directly names property word `0x9d11`.
- Many literal `0xd3` uses are non-property: logs, counters, enums, object
  table indices, state comparisons, and direct struct fields.
- Low-level property calls with `0xd3` as SID or qualifier exist
  (`0x6060b662`), and direct literal property-word `0x9d11` accesses exist
  elsewhere; both bypass a SID-level hook.

The static `0xd3` consumer triage is now complete; the full table is in
`docs/V3300_ROUTE_RESEARCH.md`. The important classification is:

- **PROVEN base-look readers:** `0x60df4964`, `0x60df7837`, `0x60e079c3`, and
  the `0x60f0c77e` readers (`0x60eddcfc`, `0x60ef72xx`) branch on the `0xd3`
  value `{7,0,1,2,5,3}`. They must receive a per-slot base look.
- **PROVEN guard / INFERRED policy:** the `0x60d00909` groups check main mode
  `0x6f == 6` before reading `0xd3`. They need per-slot values only if new slots
  are also exposed as main mode `6`.
- **PROVEN call pattern / INFERRED impact:** `0x6060b662` mirrors `0xd3` to RAM
  `0xa2723bcc`, and `0x60ea25f8` writes hardcoded SID `0xd3` into records.
  These need per-slot SID/mirror delivery, not a base-look value.
- Additional known gaps for any build:

  - `0x602ef3e0` performs a mirrored write for SID range `0..0x753`, including
    `0xd3`, via `0x8b54`. A hook only at `0x602eef32` leaves that mirror tied to
    the logical SID. It is INFERRED whether the mirror affects visible behavior.
  - Direct object-table helpers `0x60d45d45`, `0x60d5e389`, `0x60d707d5`,
    `0x60d91951`, and `0x60da095e` bypass the canonical getter.
  - Vtable setter branches for non-type-0 records do not all reach
    `0x602eef32`.
  - All remaining hardcoded `0xd3` sites are stock-identity checks, ranges,
    enums, state, or logging; leaving them on stock `0xd3` is consistent with
    static evidence.

Do not claim full hook coverage in the build report. Treat camera testing as
the check for whether these gaps matter. No build is authorized.

## Expected result (INFERRED; requires camera test)

- Original main-menu and SCP labels remain.
- All seven slots remain on the Probe A pipeline-6 capture path.
- Each slot's former effect/strength row becomes a six-look base picker.
- Picker values are stored independently in `0x136`–`0x13b`.
- Contrast/sharpness/saturation/other per-slot settings remain in their
  existing independent SIDs.
- EXIF follows the Probe A result (`Monochrome`) or the selected base look;
  this is not proven.

## PROVEN vs INFERRED

**PROVEN:** Probe A camera result; Probe B camera result; canonical getter and
setter branches; property-table entries; validator bytes; descriptor-row bytes;
Probe A validator/reverse-lookup rule; six-entry `0xd3` list/ALT; object `+64`
assignment from an incoming `u16` selector; scratch-area collision at
`0x600d7000`; `0x600d8800`/`0x600d8900` are free and unallocated.

**INFERRED:** that repointed effect descriptors will render the six-look
picker for all seven SCP slots; that the banked base look changes image output;
that EXIF follows the selected base rather than Probe A's `Monochrome`; that
uncovered consumer paths do not matter; that `0xa2627e36` could ever be used
safely as a shortcut (the design does not use it); that the `+6` title-ID
change produces the desired label.

## Build gates and completed build

1. Build only with explicit user approval; approval for version `0x2a00` was
   recorded before implementation.
2. Start from official 1.6, not v10/v11/v12.
3. Hand-assemble hook bytes with the local `tools/mn103/mn103.py` encoder and
   disassemble the result to verify every branch target before writing a BIN.
   `mn10300-elf-as` is unavailable.
4. Verify all six block checksums, `python3 tools/olyfw.py verify`,
   deterministic rebuild, and exact diff.
5. Versions `0x2a00`, `0x2b00`, and Route 1 `0x3200` are consumed and
   camera-negative. `0x2a00` boots but does not expose the picker; `0x2b00`
   causes a boot loop; `0x3200` boots but has no picker and regresses Gradation.
   A further build is not authorized; if explicitly approved, use fresh version
   `0x3300` and do not collide with `0x2500`–`0x3200`.
6. User restores official 1.6 before flashing; user alone flashes.
7. First camera test must check: original labels, six-look picker in all seven
   slots, independent picker values across slots and reboot, independence of
   other settings, image rendering, EXIF, and absence of cross-talk.

The approved builder is `tools/patch_seven_custom_slots.py`. It produced
`E1399999_SevenCustomSlots_v2a00.BIN`:

```text
version:  0x2a00
sha256:   9664d99d8852624bfef60bf7ec51c5070432eead96cc3c4aad36767a871e4d24
blocks:   all six checksums OK
verify:   python3 tools/olyfw.py verify -> round trip OK
rebuild:  second independent build byte-identical
diff:     Probe A validator/reverse-lookup edits, bank at 0x600d8800,
          getter/setter hooks and stubs, six validator records, six blob-B
          descriptor rows, recompressed blob B, and block version/checksum
          bytes only
```

This build is statically verified only and is now camera-negative. User result:

```text
boots:                         OK
main Picture Mode menu:        unchanged
all seven profiles:            still monochrome
six-look / Custom picker:      not exposed in the main menu
Gradation cell in SCP:         six entries appear, but wrong labels:
                               blank / Low / Normal / High / blank / Auto
per-slot original settings:    retained and restored after switching away/back
```

Interpretation: hooking the canonical `0xd3` getter/setter and repointing the
six effect validator/descriptor rows was insufficient. The rendered image is
still driven by the Probe A `0x6f` compounds, and the main-menu/SCP path is
selecting its picker from a constructor/selector-key path that this build did
not redirect. The previously unresolved main-GUI → selector-key mapping is the
most likely missing link. The positive settings result shows the existing
per-slot storage path is intact: there is no cross-talk and no regression there.
This build is not a replacement for the camera-passed v10 baseline.

The Gradation-cell observation is an additional, useful partial effect: the
six-entry count from the patched rows is visible, but the labels come from the
wrong shared subtable. Static decode of the patched pointers shows:

```text
0x611b6f38 +0..5: i-Enhance, Vivid, Natural, Muted, Portrait, Monochrome
0x611b3f94 +0..5: i-Enhance, Vivid, Natural, Muted, Portrait, Monochrome
0x611b3f94 +6..:  Off, On, Off, Low, Standard, High, High, Standard, Low, Auto
```

The camera-visible `blank / Low / Normal / High / blank / Auto` matches the
later shared option slice, not the six base looks. Therefore the SCP cell is
reading a different slice/table than the one whose pointers were rewritten.
This reinforces that the descriptor-row repointing alone cannot select the
base-look picker; the SCP construction path must be redirected.

The two blank entries have a simpler direct cause: the patch changed descriptor
count fields `+16` and `+32` from `04 00` to `06 00`. The SCP still renders the
cell in Gradation context, which has only four valid labels, so the two extra
rows are empty/undefined padding exposed by the bad count. They are not real
options and not evidence of a hidden sixth/seventh Gradation.

## Static bridge update: `0x60e0783f` object fields

Full-function decode of `0x60e0783f` through `RET` at `0x60e07d74` adds these
PROVEN facts:

- `0x60e07995` reads main GUI SID `0x6f`; `0x60e079ae` compares it to `6`;
  `0x60e079b0` branches to the Custom path only when `GUI == 6`.
- The Custom path reads SID `0xd3` at `0x60e079c3` and uses that value as the
  table key for all six writes to object fields `+36/+38/+40/+42/+44/+46`
  from `0x611d6548`, `0x611d65c0`, `0x611d6638`, `0x611d67d0`, `0x611d6820`,
  and `0x611d6848`. The `0xd3` read is a functional dispatch input, not just a
  log.
- The non-Custom path writes the same six fields from `0x611d6500`,
  `0x611d6578`, `0x611d65f0`, `0x611d6668`, `0x611d6800`, and `0x611d6830`.
  For `OBJ+42`, the two-stage lookup `0x611d6a44` → `0x611d6668` maps stock GUI
  values `7,0,1,2,5,3` to effect SIDs `0x136,0x137,0x138,0x139,0x13a,0x13b`.
- **Neither branch writes object `+0x40` (decimal `+64`).** That is the field
  consumed by `0x60df4622` to select the `0x611cab38` builder, including key
  `8` → `0x60df4964` → six-record base-look table `0x611c9ac4`. This explains
  why the `0x2a00` hook could bank `0xd3` and repoint descriptor rows without
  ever reaching the six-record Custom-style builder.
- The second `0xd3` read, at `0x60df498f` inside builder `0x60df4964`, is also
  functional: its value is matched against the six keys `{7,0,1,2,5,3}` in
  `0x611c9ac4` and determines the generated cell lists. There is no key `6`.

INFERRED, not proven: forcing the `0x60e079b5` Custom branch for all slots
would give each slot the six Custom tables only if each slot also returns its
own banked `0xd3` value; with stock shared `0xd3` it causes cross-talk.
Likewise, forcing `+0x40 = 8` alone would still read one shared `0xd3` value.
Both routes need a per-slot source for `GUI`/`+0x40` and `0xd3` before any
build is justified. No build or flash is authorized.

## Static bridge update: callback object owner

**PROVEN:** `0x60e0604f` is inside function `0x60e05fae..0x60e061a8`. The
receiving object is the constructor's `a0`, allocated as `0xf8` bytes by
`0x60af4466`, with vptr `0x611d7934`. At `0x60e06061..0x60e06066`:

```text
ADD 0xb0,a1
MOV d0,(a1)      ; +0xb0 = -1 context/sentinel
MOV d1,(4,a1)    ; +0xb4 = 0x60e0783f
```

Mode `0` installs the callback pair `{0x60e0783f, 0x60e0751d}` at
`+0xb0/+0xb4` and `+0xb8/+0xbc`. Mode `1` instead installs
`{0x60e07d77, 0x60e07618}`.

**PROVEN:** the only two direct callers are wrappers:

| Wrapper | Log string | Dispatcher key | Mode |
|---|---|---:|---:|
| `0x60e06206` | `[GUI FUNC-SCP] Create_Func_Detail_Scp_Actuator` | `8` | `0` |
| `0x60e06236` | `[GUI FUNC-SCP] Create_Func_Rc_Scp_Actuator` | `9` | `1` |

The wrappers are reached through `0x60ddd1c8`, which scans function-pointer
records at `0x6119411c`: key `8` → `0x60e06206`, key `9` → `0x60e06236`.
`0x60e0783f` therefore belongs to the **Detail SCP actuator**, not the main
Picture Mode menu object and not the RC actuator. This is why the SCP cells
show the patched six-count Gradation artifact while the main menu remains
unchanged.

**PROVEN — dispatcher stride/key correction:** both dispatcher scanners use
8-byte `{u32 key, u32 fn}` pairs, not 12-byte records:

| Scanner | Table | Count | Stride evidence | Relevant entries |
|---|---|---:|---|---|
| `0x60ddd1c8` | `0x6119411c` | `0x46` | `ADD 8,a0`; `CMP 46,d1` | `+0x28` key `8` → `0x60e06206`; `+0x30` key `9` → `0x60e06236`; `+0xc0` key `6` → `0x60deb2a1` |
| `0x60ddd210` | `0x6119428c` | `0x11` | `ASL 3,d1`; `CMP 11,d3` | `+0x18` key `3` → `0x60df44b1`; `+0x48` key `9` → `0x60deb2a1` |

Thus `0x60deb2a1` is a dispatcher target in **two** tables: key `6` in
`0x6119411c` and key `9` in `0x6119428c`. The older wording that treated these
tables as 12-byte records and reported keys `0x22` / `0xa` is **retracted**.

**INFERRED:** the `-1` values at `+0xb4/+0xbc` are callback context/sentinels.
The exact visible SCP cell that selects dispatcher key `8` is not pinned to
Picture Mode by this evidence alone; that requires the selector-category trace.

## Static bridge update: SCP child selector `0x611c1f70`

**PROVEN static chain:**

```text
0x60deb2a6  reads source u16 GUI value
0x60deb35d  stores it at parent +76
0x60deb3cd  scans 32 records at 0x611c1f70, stride 12, keyed by parent +76
0x60deb3e5  matched record +4 is passed as a0 to 0x60ddd210 with d0=3
0x60ddd210  scans 17 records at 0x6119428c; id 3 -> 0x60df44b1
0x60df44b1  reads u16 from record +4 and calls 0x60df45ad
0x60df45c7  stores that u16 at child +0x40
0x60df4622  scans 61 records at 0x611cab38 by child +0x40
0x611cab38  key 8 -> 0x60df4964
0x60df498f  reads SID 0xd3 through the accessor
0x60df499f  scans six records at 0x611c9ac4 keyed by that returned value
```

Literal xrefs are unique: `0x611c1f70` only at `0x60deb3da`,
`0x611cab38` only at `0x60df464c`, `0x611c9ac4` only at `0x60df499f`.
`0x611cab38` key `8` maps only to `0x60df4964`. The six `0x611c9ac4` keys are
`{7,0,1,2,5,3}`; there is no key `6`. The stock `0x611c1f70 +4` values for the
seven standard GUI values are:

| GUI | Record | `+4` address | Blob-B offset | Stock |
|---:|---:|---:|---:|---:|
| `7` | `0x611c1fc4` | `0x611c1fc8` | `0x555fc8` | `45 00` |
| `0` | `0x611c1f70` | `0x611c1f74` | `0x555f74` | `1c 00` |
| `1` | `0x611c1f7c` | `0x611c1f80` | `0x555f80` | `32 00` |
| `2` | `0x611c1f88` | `0x611c1f8c` | `0x555f8c` | `42 00` |
| `5` | `0x611c1fac` | `0x611c1fb0` | `0x555fb0` | `43 00` |
| `3` | `0x611c20d8` | `0x611c20dc` | `0x5560dc` | `46 00` |
| `6` | `0x611c1fb8` | `0x611c1fbc` | `0x555fbc` | `44 00` |

All seven addresses were re-read from the official 1.6 decompressed blob B and
match these bytes. No record already contains `08 00`.

**BUILT AS `0x2b00` — CAMERA-NEGATIVE, DO NOT USE:** those seven `+4` fields are
changed to `08 00` in `E1399999_SevenCustomSlots_v2b00.BIN`. This aliases all
seven standard slots to the stock Custom base-look builder. The user explicitly
approved this minimal SCP-link build after the research above. It passed static
verification and exact-diff audit, but the user reported a **boot loop**. Treat
the artifact as unsafe; do not flash it. See `docs/V2B00_BUILD_AUDIT.md`.

**INFERRED:** with the existing banked `0xd3` getter, `0x60df4964` would read
each slot's own physical effect value and use it as the `0x611c9ac4` key.
Stock values may be legacy `0..3`, so the initially highlighted base look may
not be the Probe A monochrome value; this needs a camera test or explicit
initialization before any behavior claim.

A separate, larger behavioral candidate would NOP the three-byte jump at
`0x60e079b2` (`cc 66 01`) so all slots fall into the `GUI == 6` live-cell path.
That is **research only**, not part of the built `0x2b00`, and it changes
rendering behavior. Do not add it to a later build unless explicitly approved.

## Static bridge update: descriptor seeds vs GUI value

**PROVEN:** there are two different objects and two different meanings for
byte offset `+0x40`:

- In the `0x8c` descriptor object, `+0x50` is the descriptor-row key.
  `0x60de3725`/`0x60de3797`/`0x60de3802` write it from the caller's incoming
  value; `0x60de393b` compares it to row `+0` in the 200-row table at
  `0x611a588c` and copies row `+12/+16/+20/+24/+28/+32` to the object.
- In the `0x5c` child object, `+0x40` is the builder/behavior seed. Builders
  `0x60df45ad`, `0x60df45e5`, and `0x60df4ba6` copy a `u16` seed into it, and
  `0x60df4622` uses it as the key into the 61 records at `0x611cab38`.

`0x60df4964` itself does **not** read or write child `+0x40`/`+0x50`. It sets
`+74 = 0xffff`, reads SID `0xd3`, and uses the returned value as the key into
the six rows at `0x611c9ac4`. Therefore the GUI/base-look value is a payload
for the builder, not the descriptor seed.

In the `0x611a588c` descriptor-row table:

```text
row 0x611a6dec key 0x6f builder 3 seed 0x54
row 0x611a5e74 key 0x97 builder 3 seed 0xa5
row 0x611a606c key 0xa5 builder 3 seed 0xb3
row 0x611a5ebc key 0x99 builder 3 seed 0xa7
row 0x611a5b58 key 0x0b builder 3 seed 0x08
row 0x611a5aa8 key 0x08 builder 3 seed 0x05
```

No rows in that table have keys `0xd3`, `0x127..0x12f`, `0x136..0x13b`, or
`0x13f`. Descriptor key `0x08` has seed `0x05`; it does **not** route to
`0x60df4964`. The seed `0x08` route exists on descriptor row key `0x0b`, and
the SCP record path passes `record +4 = 0x08` directly as the seed through
builder id `3`. This is why the patch point is `0x611c1f70 record +4`, not a
descriptor key field.

**PROVEN:** constructors `0x60e7029d`, `0x60e703ba`, and `0x60e704a3` do not
write child `+0x40` or descriptor `+0x50`; they only initialize outer object
fields and call factories/dispatchers. The values near `0x6124400a` etc. are
logging format strings, not tables.

## Consolidated conclusion

### PROVEN

1. `0x2a00` was camera-negative because it patched the storage/validator and
   descriptor-row side but never redirected the SCP child seed path. It boots
   safely and preserves per-slot settings; it does not expose the six-look
   picker or change rendering.
2. `0x60e0783f` is the callback of the **Detail SCP actuator**, installed by
   descriptor key `0xd` → factory key `8` → `0x60e06206` → mode `0` →
   `0x60e05fae`. RC actuator uses a different callback.
3. `0x60e0783f` reads GUI SID `0x6f`. Only `GUI == 6` takes the Custom branch
   that reads `0xd3` for the six Custom cells; non-Custom slots take the other
   table branch, which maps stock GUI values to effect SIDs `0x136..0x13b`.
4. The SCP child selector path is
   `0x611c1f70 record +4` → builder id `3` → `0x60df44b1` → child `+0x40` →
   `0x611cab38` key `8` → `0x60df4964`. The seven stock `+4` bytes were
   re-read from official blob B and match the documented table.
5. `0x60df4964` is the six-base-look builder. It reads SID `0xd3` and keys the
   six rows at `0x611c9ac4` (`{7,0,1,2,5,3}`). No key `6` exists.
6. Descriptor key `0x08` is **not** the patch point: its row seed is `0x05`.
   Seed `0x08` exists on descriptor row key `0x0b`, and the SCP record path
   passes `0x08` directly as a seed.
7. No direct category `0xe` call was found among 73 `0x60e7062d` sites. A later
   descriptor scan proved that kind-`8` records with dispatcher key `6` exist
   for source values `{7,0,1,2,5,3,6}` and feed the known `0x611c1f70` seeds;
   details are in `docs/V3300_ROUTE_RESEARCH.md`. The binding of those records
   to the visible Picture Mode page is still **INFERRED**, not proven.

### INFERRED / unresolved

- Category `8`, id `0x14a`, descriptor key `0xd` is a candidate for the SCP
  object that consumes callback `0x60e0783f`, but GUI value → child id →
  descriptor key is not proven.
- With the banked `0xd3` getter and the seven `+4` fields set to `8`, each slot
  would select its own value inside `0x60df4964`; the initially highlighted
  base look may be a legacy value and needs camera confirmation.
- NOP-ing `0x60e079b2` would force all slots into the Custom live-cell branch,
  but that is a separate, larger behavioral change with unknown cross-talk.
- No rendering or EXIF behavior follows from the static picker link alone.

### Per-slot default values (new static finding)

The property default-restore function `0x602eef7d` reads a u16 table at
`0x604e71ce + 0xd120 + 2*SID` (`= 0x604f42ee + 2*SID`). Raw words for the six
repurposed SIDs are:

| SID | Address | Raw default u16 | Low byte |
|---:|---:|---:|---:|
| `0x136` | `0x604f455a` | `0x0000` | `0x00` |
| `0x137` | `0x604f455c` | `0xfe07` | `0x07` |
| `0x138` | `0x604f455e` | `0xff07` | `0x07` |
| `0x139` | `0x604f4560` | `0x0107` | `0x07` |
| `0x13a` | `0x604f4562` | `0x0207` | `0x07` |
| `0x13b` | `0x604f4564` | `0xfe60` | `0x60` |

The getter converter path is `0x602efd7c` → `0x6005fa9c` → `0x60060140`.
`0x60060140` selects byte/u16 width from `SID & 7` after the `0x100` bit test,
so the exact user-visible initial base-look value is **INFERRED, not proven**.
The low bytes suggest `7` for several slots, which corresponds to the
i-Enhance base-look key, not the Probe A monochrome default. That question is
now moot for `0x2b00`: the build boot-loops before any picker test can be made.

### Authorized next step

Immediate user action: restore official 1.6 and stop using
`E1399999_SevenCustomSlots_v2b00.BIN`. The static finding now to investigate is
why aliasing these seven records to builder key `8` breaks startup. Initial
candidates were a shared non-Picture-Mode consumer of the `0x611c1f70` records
and an uninitialized `0xd3` read during early SCP construction. The first
triage track found no evidence for the shared-consumer idea; the `0xd3` track is
still pending. Both remain **INFERRED**, not proven. No further build or flash
is authorized; any later explicitly approved build must use fresh version
`0x3300`. `0x2c00` was an earlier reservation and is superseded; `0x3200` is
camera-negative and consumed.

## Boot-loop triage: seven-record scan

First triage track is complete. It adds the following **PROVEN** details:

- `0x60deb2a1` stores the source u16 at parent `+76`; `0x60deb3cd` scans the
  32 records at `0x611c1f70` by that key.
- `0x611c1f40` has special wrapper keys `0x13`, `0x14`, `0x16`, `0x1b`, `0x02`,
  and `0x03`. The first four match records at `0x611c2060`, `0x611c206c`,
  `0x611c2084`, and `0x611c2048`, all with unchanged seeds; only `0x02`/`0x03`
  overlap standard Picture Mode GUI values.
- The seven changed records' stock `+4` values are u32 seeds with zero upper
  bytes and zero `+6/+8/+10`; v2b00 changed only their low bytes to `08`.
- `0x611cab38` has exactly one key `8`: `0x60df4964`. `0x611ca080` has no key
  `8`; its apparent `08` is the count on stock seed `0x44`.

**INFERRED:** the best single-record candidate to leave unchanged is GUI6,
record `0x611c1fb8`, seed `0x611c1fbc`, stock `0x44`. GUI6 is stock Custom,
and stock seed `0x44` uses the default-list path with an 8-entry list, which is
semantically closest to the Custom/six-look path. No static evidence proves
that GUI6 caused the boot loop; this is only a triage candidate. No build is
proposed.

### Boot-loop triage: startup factory context

Second triage track adds these **PROVEN** facts:

- The seven stock seeds (`0x1c`, `0x32`, `0x42`, `0x43`, `0x44`, `0x45`, `0x46`)
  all miss `0x611cab38` and use fallback `0x60df46b7`, which reads static lists
  from `0x611ca080`. Patched seed `8` instead selects `0x60df4964`, which builds
  a live `0xd3`-dependent six-row SCP child.
- The 92-byte child and vtable `0x611cb4f4` are the same in both paths; no
  struct-layout mismatch was found. The change is semantic/data-state, not
  object shape.
- Parent vtable `0x611c27c8` delegates `+4/+8/+12/+16` to that child, and
  `0x60ddd1c8` calls the returned parent's vtable slot `0` at `0x60ddd206`.
- `0x60df4964` has only six keys `{7,0,1,2,5,3}` at `0x611c9ac4`. If `0xd3`
  returns anything else, no row matches: child `+72` remains `0`, `+74` remains
  `0xffff`, and the `+76/+80` arrays may be empty.
- The only code xref to `0x611c1f70` remains `0x60deb3da`; special wrappers at
  `0x611c1f40` only add callbacks for keys `2` and `3`, and still call
  `0x60deb3cd`. No shared non-Picture-Mode consumer was found.
- No static producer of dispatcher `d0 = 6` through the five direct
  `CALL 0x60ddd1c8` sites was found, and no null dereference was proven inside
  `0x60df4964`.
- A later full xref audit found key-`6` descriptor records in `0x6123b690` for
  all seven GUI values, but none of their ids is passed by any of the 73 direct
  `CALL 0x60e7062d` sites, and that factory has no indirect xref. The 209 direct
  `CALL 0x60ddd210` sites with key `9` resolve to My Menu/cursor actuators, not
  Picture Mode. No live GUI → `0x60deb2a1` source is proven; see
  `docs/V3300_ROUTE_RESEARCH.md`.

**INFERRED, high confidence:** the boot loop is most likely an empty/sentinel
SCP child built during startup because the static seed path was replaced by a
live-`0xd3` Custom path before a valid Custom base look is guaranteed, or with
non-Custom actuator logic still in place for keys `0,1,2,3,5,7`. This is not a
crash-dump-level diagnosis; it is the strongest static explanation. The GUI6
seed `0x44` remains the leading single-record overlap candidate, but is still
unproven.
