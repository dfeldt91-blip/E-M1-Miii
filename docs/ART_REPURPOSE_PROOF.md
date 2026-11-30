# Art Filter repurpose proof pack (version 0x1a00 / displayed 1.A)

This is a different strategy from the failed attempt to add a 33rd Art Filter.
It keeps four existing, visible Art Filter rows and changes only their
processing dispatch and English labels. No list count, hidden enumerator,
setting id, SCP map, Picture Mode record or blob B resource is added.

Build input is the current official firmware only:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

Builder:

```sh
python3 tools/patch_art_repurpose.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_RepurposeProof.BIN --version 0x1a00
python3 tools/olyfw.py info E1399999_RepurposeProof.BIN
python3 tools/olyfw.py verify E1399999_RepurposeProof.BIN
```

The firmware binary is gitignored. Nothing here flashes the camera.

## Output identity

```text
E1399999_RepurposeProof.BIN
SHA-256 b2258d82a6bb6ae798af75b02ea231e81747b88d0da7e069d0ce71f6aef0290f
version 0x1a00 (camera showed 1.A)
```

All six block checksums are OK. `olyfw.py verify` rebuilt a byte-identical
file, and an independent rebuild produced the same SHA-256.

## Four repurposed slots

| New label | Replaced stock row | Job key | Tone curve | Chain |
|---|---|---:|---:|---|
| Tonalicious | Grainy Film I `0x01010068` | `0x01010068` | Grainy II `0x603df2ae` | stock Grainy `0x603845c1` |
| Silver Veil | Gentle Sepia I | `0x0101006c` | Bleach Bypass I `0x603df36e` | Grainy `0x603845c1` |
| Ink Wash | Dramatic Tone I | `0x0101006d` | Grainy I `0x603df256` | Grainy `0x603845c1` |
| Noir Grain | Bleach Bypass I | `0x0101007b` | Dramatic Tone `0x603df2c7` | Grainy `0x603845c1` |

The curve alone does not make a monochrome image. The monochrome/grain effect
is expected from the Grainy chain handler; the curve sets the tonal character.
Watercolor is deliberately excluded because an earlier dispatch probe crashed
on capture and corrupted live view/gallery.

## Exact changes

### Block 0: curve handler words

| Runtime address | Stock | Patched | Entry |
|---:|---:|---:|---|
| `0x6053e2e0` | `0x603df36e` | `0x603df2c7` | Noir Grain / Bleach I |
| `0x6053e528` | `0x603df256` | `0x603df2ae` | Tonalicious / Grainy I |
| `0x6053e548` | `0x603df28a` | `0x603df36e` | Silver Veil / Gentle Sepia |
| `0x6053e590` | `0x603df2c7` | `0x603df256` | Ink Wash / Dramatic I |

### Block 0: secondary chain handler words

| Runtime address | Stock | Patched | Entry |
|---:|---:|---:|---|
| `0x6052dbd4` | `0x603848a2` | `0x603845c1` | Bleach Bypass I |
| `0x6052dbdc` | `0x603847bc` | `0x603845c1` | Gentle Sepia I |
| `0x6052dbe4` | `0x6038468e` | `0x603845c1` | Dramatic Tone I |

Grainy Film I already used `0x603845c1`, so its chain word is unchanged. The
primary chain table, secondary chain bound and all hash keys are unchanged.
At least one zero miss slot remains in every dispatch table.

### Block 1: English strings, all in place

| String id | Stock | New |
|---:|---|---|
| `0xa79` | `Grainy Film@A050@` | `Tonalicious` |
| `0x03f` | `Gentle Sepia` | `Silver Veil` |
| `0xa82` | `Dramatic Tone@A050@` | `Ink Wash` |
| `0xcde` | `Bleach Bypass@A050@` | `Noir Grain` |

No pointer is repointed and no language padding is consumed. Blocks 2–5 are
byte-identical to official 1.6.

## Verification performed

* Official 1.6 SHA-256 and all six input block checksums verified.
* 196-key dispatch self-check: exactly the four intended job keys changed;
  every other curve/chain lookup is identical to stock.
* Each carrier round-trips to its intended curve and Grainy chain handler.
* Output SHA-256, block checksums, `olyfw.py verify`, deterministic rebuild and
  size all verified.
* Plain diffs: 7 runs in block 0, 64 single-word UTF-16 runs in block 1, and
  no changes in blocks 2–5.

## Camera test status

**Camera-tested: FAILED. Do not flash.** The user restored official 1.6 before
the test and flashed this build. The version screen displayed **`1.A`**, proving
that hexadecimal letter digits work in the version field (it is not BCD-only).
Names reached the Art Filter menu, but the chain/curve substitutions are not
stable:

| Slot | User observation |
|---|---|
| Art 5 I → Tonalicious | Name appeared. On second look, the tone matched Art 5 II, but the grain was larger/coarser like the original Art 5 I. No restart reported for this slot. |
| Art 9 → Silver Veil | Name appeared; look stayed sepia; camera restarted. |
| Art 10 I → Ink Wash | Name appeared; Dramatic look gone; camera froze and restarted on capture; no photo saved. |
| Art 15 I → Noir Grain | Name appeared; camera restarted. |

Conclusion: the in-place name/dispatch edits are visibly live. The Tonalicious
slot is also PROVEN evidence that the curve handler and grain texture are
separate: the curve changed to Grainy II's tonal character while the coarse
Grainy Film I grain remained. The Grainy-family carrier with a curve-only
change did not immediately misbehave, but substituting the Grainy chain into
Gentle Sepia, Dramatic Tone or Bleach Bypass carriers is unsafe. Do not scale
this four-slot recipe further. Restore official 1.6 through the card updater
before any further camera work.
