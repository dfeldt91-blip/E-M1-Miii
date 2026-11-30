# Vintage extreme curve probe (diagnostic, version 0x1806)

The subtle Vintage curve probe (`0x1805`) was camera-tested:

* Vintage I/II captured normally.
* Playback worked.
* No reboot, gallery or live-view problems.
* The user could not tell whether the tone change was visible.

That proves the two-word curve-handler edit is safe on Vintage, but not yet
whether it reaches the renderer. This probe uses unmistakable stock curves,
still with no chain/colour/coefficient/GUI changes.

```text
E1399999_VintageExtreme.BIN
SHA-256 358bef6049419a56b605ffa45f5d19ce71722d933f65a4d746815a5b26daf1bb
version 0x1806
```

| Entry | Curve handler | Curve | Chain / colour / coefficients |
|---|---:|---|---|
| Vintage I `0x01010079` | `0x603df23b` | Pale&Light I curve `0x6050b7a2` | unchanged stock Vintage |
| Vintage II `0x01020079` | `0x603df232` | Pop Art I curve `0x6050b566` | unchanged stock Vintage |

This differs from official 1.6 by exactly **2 runs / 4 bytes**:

- `0x6053e290` — `0x603df34a -> 0x603df23b`
- `0x6053e298` — `0x603df353 -> 0x603df232`

Blocks 1–5 are byte-identical. A 235-key dispatch self-check shows only the two
Vintage keys changed; all stock lookups and zero miss slots are preserved. All
block checksums OK, and a deterministic rebuild matches the SHA-256 above.

## Expected appearance

These are luminance curves only. Neither entry becomes monochrome, and neither
gains Pop Art's colour matrix. They keep their Vintage colour processing.

| Input | Stock Vintage I | Pale&Light I (Vintage I now) | Stock Vintage II | Pop Art I (Vintage II now) |
|---:|---:|---:|---:|---:|
| 0 | 0 | 184 | 0 | 0 |
| 64 | 100 | 277 | 94 | 48 |
| 128 | 187 | 365 | 182 | 100 |
| 256 | 324 | 529 | 321 | 222 |
| 512 | 553 | 805 | 527 | 512 |
| 768 | 788 | 969 | 722 | 802 |
| 896 | 907 | 1006 | 836 | 924 |
| 1023 | 1023 | 1023 | 992 | 1023 |

Expected:

* **Vintage I** should become obviously washed/high-key: lifted blacks, pale
  shadows, much brighter midtones.
* **Vintage II** should become strongly contrasty/S-curved: darker shadows than
  stock Vintage, normal midtones, brighter highlights.

## Interpretation

* **Both look obviously different, capture/playback still work** -> the curve
  hash is live and safe on Vintage. The original subtle probe simply changed
  too little to notice.
* **They still look exactly like stock Vintage** -> the curve handler is not
  reaching the Vintage image path. Curve dispatch is boot-safe but visually
  ineffective here.
* **Any crash/gallery problem** -> stop curve/chain substitution tests on
  existing filters and restore official 1.6.

This build is not camera-tested. Restore official 1.6 before flashing anything
else.
