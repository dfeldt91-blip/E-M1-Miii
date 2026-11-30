# Vintage curve probe (diagnostic, version 0x1805)

Additional camera observations on the failed Watercolor probe:

* Live view is “off” when the camera is powered on while Watercolor is selected.
* Every other Art Filter behaves properly: it applies normally, captures work,
  and there is no gallery or live-view glitching.

So Watercolor is a special, already-fragile case; it is a poor test bed for
curve/chain substitution. Vintage I/II are known to work normally, so this
probe moves the same two curve handlers onto those entries instead.

```text
E1399999_VintageCurve.BIN
SHA-256 397fd399ff7b75e79195e9958dceef0f51707ef2d583baff5ffdbc1ca3826b2a
version 0x1805
```

| Entry | Curve handler | Chain / colour / coefficients |
|---|---:|---|
| Vintage I `0x01010079` | `0x603df36e` (Silver Veil curve) | unchanged stock Vintage |
| Vintage II `0x01020079` | `0x603df2c7` (Noir Grain curve) | unchanged stock Vintage |

This differs from official 1.6 by exactly **2 runs / 3 bytes**:

- `0x6053e290` — `0x603df34a -> 0x603df36e`
- `0x6053e298` — `0x603df353 -> 0x603df2c7`

Blocks 1–5 are byte-identical. A 235-key dispatch self-check shows only the two
Vintage keys changed; all stock lookups and zero miss slots are preserved. All
block checksums OK.

## Expected appearance

This changes luminance only, not hue or saturation. Both entries should still
look like Vintage, because the Vintage chain and colour data are untouched.
The usual Vintage curve lifts shadows heavily (input 128 -> output 187); the
new curves are nearly linear there:

| Input | Stock Vintage I | Silver Veil curve (Vintage I now) | Stock Vintage II | Dramatic Tone curve (Vintage II now) |
|---:|---:|---:|---:|---:|
| 64 | 100 | 64 | 94 | 64 |
| 128 | 187 | 128 | 182 | 128 |
| 512 | 553 | 512 | 527 | 514 |
| 768 | 788 | 737 | 722 | 835 |
| 896 | 907 | 872 | 836 | 946 |

So expect deeper shadows and stronger contrast than stock Vintage; Vintage II
should be punchier in the highlights than Vintage I. They should **not** be
monochrome — a curve cannot remove colour.

## Camera result and interpretation

Camera-tested by the user: Vintage I/II took photos and played them back
normally, with no reboot issues. The subtle tonal difference was not obvious.
So the two-word curve edit is safe on Vintage, but visibility is unproven.

The follow-up is the [Vintage extreme curve probe](VINTAGE_EXTREME_PROBE.md),
which uses unmistakably different stock curves on the same two entries.

Unsafe earlier Watercolor probe binaries have been removed from the workspace.
