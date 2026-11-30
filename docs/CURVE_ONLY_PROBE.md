# Curve-only Watercolor probe — SUPERSEDED, DO NOT FLASH

The user also reported that live view is off when the camera powers on while
Watercolor is selected, while every other Art Filter behaves properly. That
makes Watercolor a special, fragile test bed; use the
[Vintage curve probe](VINTAGE_CURVE_PROBE.md) instead. The binary
`E1399999_CurveOnly.BIN` has been removed from the workspace.

The full Watercolor probe (`0x1802`) was camera-tested:

* Watercolor I/II still appeared and were selectable.
* Selecting them kept the previous look instead of applying a new one.
* Capturing crashed the camera.
* The gallery then alternated between the first and last image, with the glitch
  visible on the live view.

Stock Watercolor worked before that build, so the `0x1802` chain swap is
corrupting the filter job. Do not use `E1399999_WatercolorProbe.BIN` or the
superseded `E1399999_WatercolorSplit.BIN`. Restore official 1.6 first:
`OLY_E_139_1600_0000_0000.BIN`.

`tools/patch_watercolor_probe.py --mode curve` builds the minimal follow-up:

```text
E1399999_CurveOnly.BIN
SHA-256 c312710e63d6536b79dedda5e3b05c9639a070302e4044ac2357638296ff4710
version 0x1804
```

| Entry | Curve handler | Chain / colour / coefficients |
|---|---:|---|
| Watercolor I `0x01010078` | `0x603df36e` (Silver Veil curve) | unchanged stock Watercolor |
| Watercolor II `0x01020078` | `0x603df2c7` (Noir Grain curve) | unchanged stock Watercolor |

This differs from official 1.6 by exactly **2 runs / 4 bytes**:

- `0x6053e608` — `0x603df2f5 -> 0x603df36e`
- `0x6053e618` — `0x603df319 -> 0x603df2c7`

Blocks 1–5 are byte-identical to stock. A 235-key dispatch self-check shows
only these two keys changed; every stock lookup and every zero miss slot is
preserved. All block checksums OK.

## Interpretation

* If Watercolor I/II still work and show different tones, the curve hash is
  safe and the `0x1802` crash came from the chain swap or the colour/coefficient
  reset.
* If they keep the previous look or crash again, even a curve-handler swap is
  unsafe on these keys. In that case the GUI-insertion approach should be
  abandoned; only in-place edits to already-working filters are viable.

This build is not camera-tested.
