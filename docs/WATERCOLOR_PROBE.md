# Watercolor dispatch probe (diagnostic, version 0x1802) — UNSAFE

Camera result: Watercolor I/II remained selectable, but selecting them kept the
previous look; capture crashed the camera; the gallery then alternated between
the first and last image with the glitch visible on the live view. Live view is
also off when the camera powers on while Watercolor is selected. Every other
Art Filter behaves properly (applies, captures, no glitching). Do **not** flash
`E1399999_WatercolorProbe.BIN`. Watercolor is a special, fragile test bed; the
follow-up moved to [Vintage I/II](VINTAGE_CURVE_PROBE.md).

`tools/patch_watercolor_probe.py` built this small diagnostic from official 1.6:

```text
E1399999_WatercolorProbe.BIN
SHA-256 297a7e7285ec4a2367b24b3c71c537c791b7b8969808c180f086f20796025d78
version 0x1802
```

This is **not** the named four-filter pack. It deliberately leaves the GUI,
language strings and all menu counts untouched, so the two entries keep the
stock names **Watercolor I** and **Watercolor II**, which are already known to
be selectable on the camera. The point is to test the processing dispatch
without depending on the new menu rows that failed in v2 and v3.

## Mapping

| Stock entry | New curve handler | Chain handler |
|---|---:|---:|
| Watercolor I `0x01010078` | `0x603df36e` (Silver Veil / Bleach Bypass I curve) | `0x6038497a` (grain) |
| Watercolor II `0x01020078` | `0x603df2c7` (Noir Grain / Dramatic Tone curve) | `0x6038497a` (grain) |

Watercolor-only colour parameters are reset from
`(0,0,60,0,-40,0)` / `(-1,8,0,0,-20,0)` to the default
`(0,0,0,0,0,0)` / `(-1,8,0,0,0,0)`. The two Watercolor coefficient record
pointers are changed from `0x60525458` to the default block `0x6051e9e4`.
No new hash slots, keys, lists or language IDs are used.

## Exact difference from official 1.6

Only block 0 changes. The decoded runtime image has 9 changed runs / 19 bytes:

| Address | Bytes | Meaning |
|---:|---:|---|
| `0x6051b23e`, `0x6051b242` | 3 | Watercolor colour A -> default |
| `0x6051b24e` | 2 | Watercolor colour B -> default |
| `0x6052db24`, `0x6052db2c` | 4 | primary chain slots 14/15 -> grain handler |
| `0x6053d218`, `0x6053d24c` | 6 | coefficient record pointers -> default block |
| `0x6053e608`, `0x6053e618` | 4 | curve slots 123/125 -> new curve handlers |

Block 1–5 are byte-identical to stock. The dispatch self-check compares 235
keys: exactly the two Watercolor keys changed; every stock lookup is unchanged.
All three hash tables keep a zero miss slot.

`tools/art_filter_dump.py` prints the static stock map and therefore still
labels these curves with their old conditional handlers. Use
`tools/patch_art_styles.py --probe` or a direct table read to verify the live
dispatch entries.

## Camera test

1. Flash/copy as card-root `E1399999.BIN`; the firmware screen should show `1.8`.
2. Confirm **Watercolor I** and **Watercolor II** are still present and selectable.
3. Shoot with each. Expected: both render monochrome, with different tones.

Interpretation:

* **Monochrome** -> the curve/chain dispatch works; the remaining problem is
  only making new named rows visible.
* **Still colour or no change** -> the dispatch/pipeline assumption is wrong;
  adding more GUI rows will not help.
* **Camera problems** -> restore `OLY_E_139_1600_0000_0000.BIN`; this build is
  diagnostic only.

This build is not camera-tested.
