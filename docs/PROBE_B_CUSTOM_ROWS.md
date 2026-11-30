# Probe B: Custom virtual-ID rows for all seven slots (version `0x2900` / displayed `2.9`)

Status: **built, statically verified, camera-tested**. Probe B produced no
visible change over Probe A. Data-only experiment on top of Probe A; the user
restored official 1.6 and flashed it themselves.

## Why this shape

Static inspection of blob B showed that the Custom SCP selector at
`0x611c9ac4` has only six records keyed by the Custom base setting `0xd3`, and
is read by `0x60df498f` only for Custom (`0xd3` lookup). There is no per-main-GUI
selector table to repoint for all seven slots. The closest data-only experiment
is to change the live SCP cell-ID tables: each table has a lower half keyed by
main GUI value `7,0,1,2,5,3` and an upper half holding the Custom `0xd3` remap
virtual IDs for the same six base looks. Probe B copies the upper-half IDs into
the lower-half records.

## Build

```text
input    OLY_E_139_1600_0000_0000.BIN
sha256   4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
builder  python3 tools/patch_probe_b_custom_rows.py \
           OLY_E_139_1600_0000_0000.BIN \
           E1399999_ProbeB_CustomRows_v2900.BIN --version 0x2900 --report
output   E1399999_ProbeB_CustomRows_v2900.BIN
sha256   8d3e09add4b1dd55a30add07d3b078edb753a04123ee9ac948b815be5f5a6277
version  0x2900
```

## What changes

All Probe A validator changes are retained (`{6,0}` … `{6,6}`). In addition:

| Table | Cell | GUI order | Lower-half IDs → upper-half IDs |
|---|---|---|---|
| `0x611d6500` | contrast | 7,0,1,2,5,3 | `128,76,79,7c,b6,7f` → `12c,b9,bd,c1,c5,c9` |
| `0x611d6578` | sharpness | 7,0,1,2,5,3 | `127,75,78,7b,b5,7e` → `12b,b8,bc,c0,c4,c8` |
| `0x611d65f0` | saturation | 7,0,1,2,5 | `129,77,7a,7d,b7` → `12d,ba,be,c2,c6` |

Each record is `{u32 GUI, u32 setting_id}` at 8-byte stride. Only the low byte
of each setting ID changes (17 decompressed plaintext bytes). The compressed
blob B byte diff is large because the blob is recompressed; the decompressed
plaintext diff is exactly the 17 intended bytes.

**PROVEN (static):** stock table contents, exact ID substitutions, blob B
round-trip, validator state, checksums, deterministic rebuild.

**DISPROVED (camera):** copying the upper-half Custom virtual IDs into the
lower-half records did not change any visible behavior. The lower-half records
are therefore not the live cell-ID source for these standard GUI values, or the
values are overwritten later by the original per-slot path.

## Verification

- `python3 tools/olyfw.py verify` → `round trip OK`.
- `python3 tools/olyfw.py info` → six blocks, all checksums `OK`, version `0x2900`.
- Deterministic rebuild from official 1.6 produced the same SHA-256.
- Descrambled main block differs only in the Probe A validator bytes and version.
- Decompressed blob B differs in exactly 17 bytes, all the intended setting-ID
  low bytes.

## Camera result (user-reported, 2026-11-26)

The user restored official 1.6, flashed Probe B, and reported:

- SCP labels are **original**.
- Main menu labels are **original**.
- All seven slots are **monochrome**.
- Settings **vary between slots** and are the **original slot's settings**.
- EXIF reports **Monochrome** for the shots.

### Implication

Probe B is functionally identical to Probe A on the camera: the live cell-ID
table substitution had no visible effect. The data-only route cannot add
Custom-style rows or the six-look base picker. To get those, a code-assisted
change is required, but it must target the actual row/descriptor-selection
path (the `0x611c9ac4` `0xd3` selector / `0x60deaadf` descriptor bridge /
`0x60e07b18` live-cell lookup), not the table entries patched here. The old
SID-virtualization hook design does not by itself change labels or add rows,
so it needs redesign before a build.
