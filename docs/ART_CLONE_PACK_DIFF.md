# Exact byte-diff audit: official 1.6 -> MonoPack v3

This is a static, machine-generated audit of the currently built flash candidate.
It compares `OLY_E_139_1600_0000_0000.BIN` (official 1.6) with
`E1399999_MonoPack_v3.BIN` (version `0x1801`).

```text
stock SHA-256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
build  SHA-256 78e5b5acf95ecc8caff6f5202a97f957d781597477175a160d935660ce7022ca
```

All six block checksums are OK in both files. The uncompressed block bodies
2–5 are byte-identical. Block 1 differs only in the language section. The
compressed block 0 body differs extensively, as expected after recompressing a
modified GUI blob; the meaningful comparison is the decoded runtime image.

## Decoded runtime image (block 0)

```text
changed runs: 1328
changed bytes: 13018
runs outside the expected regions: 0
```

Expected regions and observed change counts:

| Region | Purpose | Changed bytes |
|---|---|---:|
| `0x60384581..0x60384586` | secondary-chain upper bound | 2 |
| `0x6052dab0..0x6052dbaf` | primary chain hash | 10 |
| `0x6052dbb0..0x6052dc2f` | secondary chain hash | 9 |
| `0x6053e22c..0x6053e42b` | tone-curve hash | 19 |
| `0x60eca3d8..0x60eca407` | selection-map pointer + loop bound | 4 |
| `0x60c6c000..0x612df00b` | GUI blob B: relocated lists and pointer rebasing | 12974 |

The table byte counts are smaller than the number of table slots because most
hash slots are unchanged. No byte outside these six regions changed. In
particular, every stock curve/chain lookup is unchanged; see the dispatch
self-check in `tools/patch_art_clones.py` (239 keys, four intended changes).

## Language block (block 1)

```text
changed runs: 44
changed bytes: 52
runs outside the owner-title language section: 0
```

The four `u32` pointer-table entries for string IDs `0xf1e..0xf21` change, and
the four UTF-16 strings are written into zero-filled space in the same section.
Nothing else in block 1 changes.

## Verification command summary

```sh
python3 tools/art_filter_dump.py E1399999_MonoPack_v3.BIN out.md
python3 tools/patch_art_styles.py E1399999_MonoPack_v3.BIN --probe
python3 tools/olyfw.py info E1399999_MonoPack_v3.BIN
python3 tools/olyfw.py verify E1399999_MonoPack_v3.BIN
```

The independent GUI/count/hash checks are summarised in
[ART_CLONE_PACK.md](ART_CLONE_PACK.md).
