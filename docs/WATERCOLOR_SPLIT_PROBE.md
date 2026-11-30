# Watercolor split probe — SUPERSEDED, DO NOT FLASH

This diagnostic (`0x1803`, `E1399999_WatercolorSplit.BIN`) changed Watercolor
II's chain handler to `0x6038497a`. After the related full probe (`0x1802`)
crashed on capture and corrupted gallery/live-view state, that chain swap is
considered unsafe.

Do **not** flash `E1399999_WatercolorSplit.BIN`. The binary has been removed
from the workspace. The safe follow-up is the 4-byte curve-only probe:
[CURVE_ONLY_PROBE.md](CURVE_ONLY_PROBE.md).

Historical detail: the split build differed from official 1.6 by two words,
`0x6052db2c` (chain) and `0x6053e608` (curve), and passed static checksum and
dispatch checks. Static safety was not sufficient to predict the camera crash.
