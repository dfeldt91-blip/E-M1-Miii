# Mono clone pack (official 1.6 base, v3)

`tools/patch_art_clones.py` builds four named monochrome Art Filter clones from
the **current official OM System firmware**:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

The old 1.5-based `E1399999_Focus_Stack.BIN` (`fec00684…47ff`) is **rejected**
by the builder. It was useful for reverse engineering but is no longer a build
base.

```sh
python3 tools/patch_art_clones.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_MonoPack_v3.BIN --version 0x1801
python3 tools/olyfw.py info E1399999_MonoPack_v3.BIN
```

Both firmware files are gitignored. Nothing here flashes the camera.

## Camera history and why v3 exists

* **v2** (`abe3063f…52`, version `0x1800`) was built from the 1.5 focus-stack
  file and user-flashed. The camera booted and reported version 1.8, but the
  new options did **not** appear in the Art Filter menu or SCP.
* Static review found three visibility defects in v2:
  1. All six name lists had the four new records **appended after the complete
     628-byte name/settings block**, not inserted after the first 32 name
     records. Enumerators reading contiguous name rows could not see them.
  2. The composite name descriptor at `0x60fb8628` still had count `0x20`; it
     was never raised to `0x24`.
  3. `0x611ef038` is the SCP text **descriptor** (`{list, count}`), while the
     four text rows start at `0x611eb26c`. v2 copied and counted the descriptor
     bytes instead of the actual row list.
* **v3** rebuilds from official 1.6, inserts the rows in-place inside relocated
  copies, raises the composite count, and uses the correct SCP text list.
* **v3** was user-flashed: the camera boots and runs fine, but the four names
  still do not appear in the menu or SCP. The static insertion/count fixes were
  not sufficient. The unsafe Watercolor dispatch probe crashed on capture; the
  working Vintage curve probe showed that curve edits are boot-safe but does
  not yet prove visibility. See
  [VINTAGE_EXTREME_PROBE.md](VINTAGE_EXTREME_PROBE.md).

## Entries

| Menu name | Internal slot | Job key | Tone curve handler | Chain |
|---|---|---:|---:|---|
| Tonalicious | Pop Art III | `0x01030064` | `0x603df2ae` (Grainy II) | secondary `0x603845c1` |
| Silver Veil | Soft Focus II | `0x01020065` | `0x603df36e` (Bleach Bypass I) | primary `0x6038497a` |
| Ink Wash | Gentle Sepia II | `0x0102006c` | `0x603df256` (Grainy I) | primary `0x6038497a` |
| Noir Grain | Grainy III | `0x01030068` | `0x603df2c7` (Dramatic Tone) | secondary `0x603845c1` |

These are **new looks built from stock components**, not exact copies of the
source filter's complete data set. The grain chain supplies the monochrome
processing; the curve handler supplies the distinct tonal response. Colour
parameters, coefficient records and register records are left at defaults for
these new keys.

## Exact byte changes

### Main block

All addresses below were re-verified against official 1.6.

* Secondary chain range check at `0x60384581`:
  * stock `fc c9 7b 00 02 01` (`0x0102007b`)
  * patched `fc c9 68 00 03 01` (`0x01030068`)
* Curve hash `0x6053e22c` (8-byte `{key, handler}` entries):
  * slot 28, `0x01030059 -> 0x603df2ae`
  * slot 30, `0x0102005a -> 0x603df36e`
  * slot 31, `0x01020061 -> 0x603df256`
  * slot 32, `0x0103005d -> 0x603df2c7`
* Secondary chain hash `0x6052dbb0`:
  * slot 10, `0x00020001 -> 0x603845c1`
  * slot 13, `0x0001fffd -> 0x603845c1`
* Primary chain hash `0x6052dab0`:
  * slot 6, `0x01020061 -> 0x6038497a`
  * slot 26, `0x0102005a -> 0x6038497a`

At least one zero miss slot remains in every hash table. This matters because
the firmware uses zero as the miss sentinel and the secondary scan has no
fixed iteration bound.

### Blob B / language

The six name lists are copied into the reference-free tail and four 12-byte
records are inserted at `base+0x184`, immediately after the 32 stock names:

| Old base | New base |
|---:|---:|
| `0x60fb73c8` | `0x612dcd18` |
| `0x60fb84a4` | `0x612dcfbc` |
| `0x60fb8eec` | `0x612dd260` |
| `0x611d799c` | `0x612dd504` |
| `0x61238578` | `0x612dd7a8` |
| `0x612470f4` | `0x612dda4c` |

The shifted composite descriptor is at `0x612dd170`:
`{0x612dcfc0, 0x24, 0}` (was `{0x60fb84a8, 0x20, 0}` at `0x60fb8628`).

Other relocated resources:

| Resource | New address / count |
|---|
| Three Live Control PM lists | `0x612ddcf0`, `0x612ddfa8`, `0x612de260`; descriptors `0x36 -> 0x3a` |
| Normal Picture Mode list | `0x612de518`; count word `0x6129f83c = 0x00440000` |
| SCP small icons | `0x612de8cc`; master count `54 -> 58` |
| SCP large icons | `0x612deb84` |
| SCP panel text | list `0x612dee3c`; descriptor `0x611ef038 = {0x612dee3c, 8}` |
| Selection map | `0x612dee9c`; loop bound `0x60eca403 = af 2e` |

English language IDs `0xf1e..0xf21` receive the four names at block-1 section
offsets `0x36a00`, `0x36a18`, `0x36a30` and `0x36a90`.

Blob B grows from `0x28959c` to `0x28a711` compressed bytes; 1291 aligned
pointers were rebased and decoded GUI ends at `0x612df00c`.

## Verification performed

* Official input SHA-256 and all six input block checksums verified.
* Output SHA-256 `78e5b5acf95ecc8caff6f5202a97f957d781597477175a160d935660ce7022ca`,
  version `0x1801`, all six output block checksums OK; an independent rebuild
  produced the identical SHA-256 and `olyfw.py verify` round-trips byte-for-byte.
* Dispatch self-check: 239 keys compared; exactly the four intended new job
  keys changed curve/chain handler; every stock key unchanged.
* `tools/art_filter_dump.py`: 87 known table references verified.
* `tools/patch_art_styles.py --probe`: new primary slots 6/26 and secondary
  slots 10/13 resolve to the intended handlers.
* Independent GUI audit:
  * six name lists each contain 32 stock rows followed immediately by 4 clones;
  * composite descriptor count is `0x24`;
  * three PM lists have 54 stock + 4 clone rows, count `0x3a`;
  * normal PM has 64 stock + 4 clone rows before the shifted suffix, count `0x44`;
  * SCP icons have 54 stock + 4 clone rows, count 58;
  * SCP text has 4 stock + 4 clone rows, descriptor count 8;
  * selection map has 42 stock + 4 clone pairs, bound 46;
  * four English strings round-trip;
  * no aligned pointer in expanded blob B still references a relocated old list.

A byte-by-byte audit of the difference from stock is recorded in
[ART_CLONE_PACK_DIFF.md](ART_CLONE_PACK_DIFF.md).

Camera validation result for v3: boot OK, but names/SCP visibility failed.
Live-view look, capture look and stock-filter invariance were therefore not
tested. Later probes moved to existing Vintage entries because Watercolor is
fragile; see [VINTAGE_CURVE_PROBE.md](VINTAGE_CURVE_PROBE.md) and
[VINTAGE_EXTREME_PROBE.md](VINTAGE_EXTREME_PROBE.md).
