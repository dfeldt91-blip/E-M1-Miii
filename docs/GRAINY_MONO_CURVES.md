# Grainy monochrome curve probe (version 0x1807)

This is a separate, narrow curve-handler probe on existing Grainy Film I/II. It
does **not** test new Art Filter entries, GUI visibility, chains, colour
parameters, coefficients, language resources or counts.

It is built only from the official firmware:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
```

Build:

```sh
python3 tools/patch_grainy_probe.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_GrainyMonoCurves.BIN --version 0x1807
python3 tools/olyfw.py info E1399999_GrainyMonoCurves.BIN
python3 tools/olyfw.py verify E1399999_GrainyMonoCurves.BIN
```

Firmware files are gitignored. Nothing here flashes the camera; the user must
make that decision explicitly.

## Output identity

```text
E1399999_GrainyMonoCurves.BIN
SHA-256 800a5fe1109981fc075bc509962a27d724d3c368026ad1f69e252e6930e6350c
version 0x1807
```

All six block checksums are OK. `olyfw.py verify` round-trips byte-for-byte, and
an independent rebuild produces the identical SHA-256.

## Exact changes

Only three bytes differ from official 1.6, all in block 0:

| Runtime address | Stock bytes | Patched bytes | Meaning |
|---:|---|---|---|
| `0x6053e528` | `56 f2` | `6e f3` | Grainy Film I curve `0x603df256 -> 0x603df36e` |
| `0x6053e588` | `ae` | `c7` | Grainy Film II curve `0x603df2ae -> 0x603df2c7` |

Blocks 1–5 are byte-identical to official 1.6.

| Entry | Job key | New curve handler | Source curve |
|---|---:|---:|---|
| Grainy Film I | `0x01010068` | `0x603df36e` | Bleach Bypass I |
| Grainy Film II | `0x01020068` | `0x603df2c7` | Dramatic Tone |

Both entries keep their stock secondary grain chain `0x603845c1`, monochrome
processing, toning, colour parameters, coefficients and GUI data.

The earlier Vintage extreme probe proved that this kind of curve-handler swap is
visibly live and boot-safe on a well-behaved filter. Grainy is a better carrier
than Watercolor, whose dispatch probe crashed on capture and corrupted gallery
and live view.

## Verification performed

* Input hash and all six input block checksums verified.
* Dispatch self-check: 235 keys compared; exactly the two Grainy keys changed;
  all stock keys unchanged.
* Curve, primary-chain and secondary-chain hash tables retain at least one zero
  miss slot.
* Grainy I/II still resolve to the stock secondary chain.
* Output hash, block checksums, deterministic rebuild and round trip verified.
* Byte diff against official 1.6 is exactly the three words above.

## Camera test and interpretation

Before flashing anything, restore official 1.6. If the user chooses to flash
this probe:

* Shoot the same scene with stock Grainy Film I/II and with the probe.
* Check capture and playback for crashes or gallery corruption.

Interpretation:

* **Both Grainy I/II look obviously different and remain stable** — the
  monochrome curve handler is live on the known-good grain chain.
* **No visible change** — curve dispatch reaches Vintage but not Grainy, so
  the grain path is ignoring or overriding this handler.
* **Any fault** — restore official 1.6 and stop curve substitutions on existing
  filters.

This build is not camera-tested.
