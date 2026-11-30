# Probe A: seven distinct pipeline-6 validator compounds (version `0x2800` / displayed `2.8`)

Status: **built, statically verified, camera-tested**. Probe A passed the
data-layer go/no-go. It is a data-only patch; the user restored official 1.6
and flashed it themselves. The user performs all flashing.

## Build

```text
input    OLY_E_139_1600_0000_0000.BIN
sha256   4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
builder  python3 tools/patch_probe_a_seven_compounds.py \
           OLY_E_139_1600_0000_0000.BIN \
           E1399999_ProbeA_SevenCompound_v2800.BIN --version 0x2800 --report
output   E1399999_ProbeA_SevenCompound_v2800.BIN
sha256   3156407dc56a74db6e1f33f651792bfe2016d00b4e7d0006d64bc6bf12c0a9c0
version  0x2800
```

## What changes

Only setting `0x6f`'s validator entries 0..6 (standard Picture Mode slots):

| Validator index | GUI value (ALT, stock) | Stock compound | Probe compound |
|---:|---:|---|---|
| 0 | 7 | `{7,0}` | `{6,0}` |
| 1 | 0 | `{1,0}` | `{6,1}` |
| 2 | 1 | `{2,0}` | `{6,2}` |
| 3 | 2 | `{3,0}` | `{6,3}` |
| 4 | 5 | `{4,0}` | `{6,4}` |
| 5 | 3 | `{5,1}` | `{6,5}` |
| 6 | 6 | `{6,0}` | `{6,6}` |

Validator record `0x604da7bc`, list `0x604bc4f4` (file `0x49b4d4`), stride
`0x40`, ALT `0x604ae834`. The first two u32 words of each 64-byte entry change;
the remaining 56 bytes stay stock. ALT stays `7,0,1,2,5,3,6` and all 26 entries
remain byte-distinct, which matters because reverse lookup
`0x602dc296 → 0x602dc042 → 0x602dc102 → 0x602dc074 → 0x60024080` memcmps the
whole entry and returns `ALT[first_match]`.

**PROVEN (static):** stock REC/ALT bytes, stock compounds and entry stride, the
new compounds and their uniqueness, checksums, deterministic rebuild, exact
file diff.

**PROVEN (camera):** all seven standard slots are accepted with pipeline-6
compounds, the original main-menu and SCP labels are preserved, all seven
capture in monochrome, all seven record EXIF `PictureMode = Monochrome`, and
per-slot settings are independent across slot changes and a reboot.

**STILL INFERRED:** why pipeline-6 compounds render monochrome (the likely
cause is a shared Custom base look currently set to Monochrome), and whether a
pipeline-6 compound with a nonzero second u32 would behave differently if that
base look were changed.

## What does not change

No getter/setter hook, physical SIDs, element tables, property-table patches,
converter/registry appends, blob B/SCP/menu/language patches, EXIF patch, Art
Filter slots or new main-menu slot. The probe does not touch any SIDs. Camera
testing showed that each standard slot's original settings are already
independent when its GUI value stays original, so the hook is not needed for
that part. The probe does **not** add a Custom-style base-look picker to each
slot: each slot still shows its original SCP rows.

## Verification

- `python3 tools/olyfw.py verify E1399999_ProbeA_SevenCompound_v2800.BIN` →
  `round trip OK`.
- `python3 tools/olyfw.py info` → six blocks, all checksums `OK`, version `0x2800`.
- Deterministic rebuild from official 1.6 produced the same SHA-256.
- Descrambled plaintext: only block 0 differs; entries 0..6 are `{6,0}`…`{6,6}`,
  entries 7..25, ALT and REC are byte-identical to stock.
- Exact scrambled-file diff: 16 bytes in 15 ranges — version high byte at file
  `0x11`, 12 validator bytes at `0x49b4f6`, `0x49b536`, `0x49b53b`, `0x49b576`,
  `0x49b57b`, `0x49b5b6`, `0x49b5bb`, `0x49b5f6`, `0x49b5fb`, `0x49b636`,
  `0x49b63b`, `0x49b67b`, tail-version byte at `0x19ffff1`, and the two block-0
  checksum bytes at `0x19ffffc..0x19ffffd`.

## Camera result (user-reported, 2026-11-26)

The user restored official 1.6, flashed Probe A, and reported:

- SCP labels for all profiles are the **original** stock labels.
- All seven standard slots capture in **monochrome**.
- Settings are **separate**: changing slot A, switching to slot B and back, and
  rebooting preserved slot A's values.
- The main menu keeps the **original** labels.
- EXIF `PictureMode` is **Monochrome** for all seven shots.
- The slots still show their **original SCP rows**; there is no Custom-style
  six-look base picker in each slot.

### Implication

The seven-compound data layer is validated: it can force all standard slots
through the monochrome/Custom capture path without corrupting labels, menu
entries or EXIF, and per-slot settings are already independent. Therefore the
original justification for the full SID hook ("without it, all slots share one
Custom container") is weakened: the hook is only needed if we also repoint each
slot's SCP rows to the stock Custom row lists and add a per-slot base picker.
Without those row/selector patches, the full hook would have little visible
effect.

Remaining gap versus the original goal: each slot should offer the same six
stock looks as stock Custom. Probe A gives independent settings and monochrome
output, but not the per-slot Custom base-look picker.
