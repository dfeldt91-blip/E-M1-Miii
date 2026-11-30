# Feasibility: all 7 standard Picture Mode slots as independent Custom containers

Status: **static research plus Probe A camera result**. Probe A was built and
camera-tested; see [PROBE_A_SEVEN_COMPOUNDS.md](PROBE_A_SEVEN_COMPOUNDS.md).
The user has authorized a code-assisted hook for this feature; a concrete full
hook build still requires separate approval.

User-selected scope:

- official `OLY_E_139_1600_0000_0000.BIN` only;
- the 7 standard Picture Mode slots only: GUI `7,0,1,2,5,3,6`;
- each slot should offer the same 6 stock looks as stock Custom;
- each slot should have independent settings;
- no Art Filter slots and no new main-menu slot;
- no build or flash without explicit approval.

## Verdict

**A data-table-only patch cannot deliver the full requested behavior.**

Data tables can make all seven slots enter the monochrome/Custom capture path
and keep their original labels and independent per-slot settings. Probe A
proved this on the camera. But stock firmware has only **one** Custom container
and its base-look picker is a single `0xd3` value, so a data-only patch cannot
give each slot its own Custom-style row list and six-look base picker.

Camera result refinement: the earlier claim that all sub-settings would
necessarily be shared was **wrong when each slot keeps its original GUI value
and SCP rows**. Probe A showed those settings are already independent across
slot changes and reboot. A **code change is required only if** we additionally
repoint the seven slots to the stock Custom row lists and add a per-slot base
picker; without those row/selector patches the hook has little visible effect.

This conflicts with the earlier project constraint of no code injection. Do not
proceed until the user explicitly authorizes a code-assisted build.

---

## PROVEN: Custom is one shared container selected by one setting

Stock Custom is selected by main Picture Mode `0x6f` value `6`, but its base
look is a separate setting `0xd3`.

| Item | Runtime | File offset |
|---|---:|---:|
| `0x6f` validator record | `0x604da7bc` | `0x4b979c` |
| `0xd3` validator record | `0x604da7d0` | `0x4b97b0` |
| `0xd3` converter record | `0x6046d104` | `0x44c0e4` |
| Custom descriptor group | `0x611bb9c8` | `0x119a9a8` |
| Custom remap table | `0x611cfdf0` | `0x11aedd0` |
| SCP selector | `0x611c9ac4` | `0x11a8aa4` |

`0xd3` has six GUI values `{7,0,1,2,5,3}` and no `6`; Custom itself is the
container. This is documented in `CUSTOM_PICTURE_PROFILE_PROBE.md`.

## PROVEN: the base picker is hard-coded to SID `0xd3`

Two crucial consumers hard-code `0xd3`:

| Runtime | File offset | Instruction | Role |
|---:|---:|---|---|
| `0x60df786d` | `0xdd684d` | `MOV 0xd3,d0` | Custom generic-setting remap handler |
| `0x60df498f` | `0xdd396f` | `MOV 0xd3,d0` | Custom SCP selector |

`0x60df7837` reads the current generic setting ID from the context, finds its
row in `0x611cfdf0`, then calls the getter with SID `0xd3` to decide which base
look's virtual ID to use. `0x60df4964` likewise reads SID `0xd3`, then selects
one of six records in `0x611c9ac4`.

Therefore:

- adding seven descriptor groups does not help: all of them would still read
  the same `0xd3`;
- adding seven picker SIDs does not help unless code is changed to read them;
- the remap table and SCP selector are keyed by **base look**, not by main
  Picture Mode slot.

There are also many other direct `0xd3` consumers in the firmware, including
`0x60e079c3`, `0x60e1a647`, `0x60e1b5dc`, `0x60e254bb`, `0x60ea25f8`, and
others. Any virtualization hook must cover the generic setting access path,
not just the two handlers above.

## PROVEN: the derived Custom settings are one shared SID set

Converter `0x602da04b` / file `0x2b902b` reads the `0xd3` compound and writes
these fixed SIDs:

| Runtime call site | SID | Meaning |
|---:|---:|---|
| `0x602da050` | `0xd3` | base picker |
| `0x602da067` | `0xcd` | contrast |
| `0x602da075` | `0xce` | sharpness |
| `0x602da083` | `0xcf` | saturation / filter |
| `0x602da091` | `0x134` | effect / strength |
| `0x602da0a0` | `0xd1` | color filter |
| `0x602da0ae` | `0xd2` | monochrome color |
| `0x602da0bc` | `0xd0` | gradation |
| `0x602da0c9` | `0x6f5` | internal companion value |

This is why Custom has one shared set of adjustment values. The contrast
handler `0x60df721e` also reads main `0x6f` and `0x1a`, then uses `0x647`,
`0x2c`, and `0x52e`; those must be reviewed in any full virtualization design.

## PROVEN: shared-ID cross-talk was already observed on camera

Prior camera tests showed:

- v2/v7-style shared setting-ID routes cross-talk;
- v5/v6 changed visible option lists but had no independent image effect;
- v8 fixed some setting behavior only by keeping unique i-Finish IDs, but still
  cross-talked at mode-selection level;
- v10 became safe only because `{5,0}` and `{5,1}` are distinct 64-byte
  compounds, so reverse lookup returns different GUI values.

`0x6f` reverse lookup compares the whole 64-byte compound and returns
`ALT[first_match]`. If all seven slots become identical `{6,0}`, reverse lookup
collapses to the first matching GUI. That part is data-only in principle, but
it still leaves one shared Custom container.

---

## What data-only patching can do

A data-only patch can probably:

- make all seven main slots select pipeline `6`;
- relabel all seven slots;
- point all seven GUI parameter descriptors at a Custom-style descriptor group;
- make all seven slots display a base-look picker and the Custom adjustment rows.

But all seven would read/write the same `0xd3`, `0xcd`, `0xce`, ... values.
Changing one slot's picker or contrast would change all seven. That is not the
requested behavior.

---

## Minimum code-assisted design

The smallest defensible design is a **per-slot SID virtualization hook**, not
seven separate handlers.

Keep the existing logical SIDs in the UI tables:

```text
0xd3, 0xcd, 0xce, 0xcf, 0xd0, 0x134, 0xd1, 0xd2, 0x6f5
```

Add seven physical SID banks, one per main Picture Mode GUI slot:

```text
GUI order: 7, 0, 1, 2, 5, 3, 6
```

Intercept setting access so that, when the current main `0x6f` GUI value is
`G`, every access to logical SID `L` is translated to physical SID `P[G][L]`.

This avoids patching every hardcoded consumer separately:

- `0x60df786d`
- `0x60df498f`
- `0x602da04b`
- `0x602d9dc8`
- `0x60df721e`
- all UI/SCP consumers of `0xd3`, `0xcd`, ...

The hook must sit in the generic setting getter/setter path before
registry/property/converter lookup. Placing it only at
`0x602cd78b`/`0x602cd7a4` would miss simple settings without converters such
as `0x647`.

### Required new data

For each physical SID, copies are needed of:

- registry record from `0x604da438`;
- converter record from `0x6046aa94` where applicable;
- property-table entry at `0x604e4d90 + sid*4`;
- validator/ALT lists copied from the corresponding logical SID.

If records are appended, count immediates also need patching:

| Runtime | File offset | Current count |
|---:|---:|---:|
| `0x602dc792` | `0x2bb772` | registry count `0x58e` |
| `0x602cc4e4` | `0x2ab4c4` | converter count `0x144` |

Candidate clean physical SID pool, statically checked against registry,
converter, property table, and code immediates:

```text
0x1c13 0x1c14 0x1f27 0x1f2a 0x1f30 0x1f43 0x1f56 0x1f6c
0x1f6e 0x1f72 0x1fd6 0x1fd9 0x1fdb 0x1fdd 0x1fe1 0x1fe2
0x1fe3 0x1fe9 0x1fea 0x1ff3 0x1ff5 0x1ff7 0x2017 0x203b
0x203f 0x2049 0x204b 0x204e 0x204f 0x2053 0x2055 0x2082
0x2092 0x2094 0x209a 0x209e 0x20a2 0x20e9 0x2125 0x2127
0x2141 0x2143 0x2152 0x26f5 0x26f6 0x26f8 0x27fd 0x280c
0x280d 0x2811 0x2813 0x2814 0x281b 0x281c 0x281d 0x2822
0x2823 0x282b 0x2841 0x2842 0x2847 0x2848 0x2849
```

That is 63 IDs, enough for 7 slots × 9 logical SIDs.

### Main `0x6f` validator change

To make all seven slots enter Custom while preserving their GUI identities:

- set the first u32 of each of the seven `0x6f` validator entries to `6`;
- give each entry a distinct compound value, likely using the second
  u32/filter field;
- keep ALT values `7,0,1,2,5,3,6`.

The seven validator entries start at:

```text
runtime 0x604bc4f4
file    0x49b4d4
stride  0x40
```

The ALT list starts at:

```text
runtime 0x604ae834
file    0x48d814
```

Using distinct filter values is **INFERRED**, not camera-proven. v10 proves
that distinct filter fields can separate two modes, but seven Custom entries
with different filters have not been tested. If the Custom pipeline interprets
filter differently, this may need adjustment.

---

## Limitations and unresolved points

This design is statically consistent only. It is **not camera-proven**.

Unverified points:

- whether pipeline `6` really ignores the distinguishing filter values for
  image rendering;
- whether every `0xd3` consumer is covered by the SID hook;
- whether `0x647`, `0x2c`, `0x52e`, `0x69`, and `0x6f3` need their own
  per-slot treatment;
- EXIF behavior under seven distinct Custom compounds;
- no literal EXIF patch is proposed; the known path is numeric TIFF tag
  `0x0520`.

## PROVEN: the `0x8d`/`variant` route is not a data-only escape hatch

A supplementary xref scan checked the only plausible stock variant mechanism:

- the four `0x8d`-reading wrappers at `0x602d78ca`, `0x602d792a`,
  `0x602d798a`, and `0x602d79ea` have zero direct `CALL` xrefs, consistent
  with table/vector dispatch rather than a main-Picture-Mode selector;
- `0x602dbf80` and `0x602dbf45` each have 11 call sites, all in the same
  validator-stepping wrapper family;
- `0x602dc296` has 13 call sites, including generic accessor paths such as
  `0x602cb966`, `0x602cbdae`, `0x602cbf95`, `0x602cc011`, and `0x602cc433`,
  but `0x602dc296` itself is a value→GUI reverse lookup with a dead variant
  argument.

Therefore the existing variant parameter does not create per-slot physical
storage. The code-change requirement is confirmed.

---

## Recommendation

Do not treat this as a data-table patch. The minimum viable route is a
code-assisted project:

1. add per-slot physical SID banks;
2. add SID virtualization in the generic setting getter/setter path;
3. make the seven `0x6f` compounds distinct while all selecting pipeline `6`;
4. leave EXIF untouched;
5. restore official 1.6 before any camera test;
6. have the user perform all flashing.

If code injection remains unacceptable, the conservative answer is:
**the full seven-slot Custom-container feature cannot be implemented from data
tables alone.**
