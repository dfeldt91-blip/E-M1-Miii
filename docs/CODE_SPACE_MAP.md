# E-M1 III code-space map

This is the single source of truth for where new mod code/data may be placed.

Rules:

- MN103 code must live in the loaded firmware image. Do **not** execute from `malloc()` RAM.
- `malloc()` is only for mutable tables/state. All readers must validate a handle/magic and fall back to the flashed table.
- Never write into the loaded firmware image at runtime.
- A range is usable only if it is inside the expanded runtime image (`0x60021020..0x612f1000`) and verified FF/padding or proven dead stock code.
- Before claiming stock code, cut its entry pointers and run a reference scan over all aliases.
- Every new claim needs 16-byte FF guards where the neighbours are FF.
- Runtime RAM pools and vector space are forbidden.

## Verified usable regions

| Region | End-exclusive | Size | Status |
|---|---:|---:|---|
| `BASE0` `0x600d24f0` | `0x600d8000` | `0x5b10` (23,312) | Verified all `0xff` in stock. This is the crowded area the old builder keeps using. |
| `BASE1` `0x600d8010` | `0x600e0000` | `0x7ff0` (32,752) | Verified all `0xff`. `0x600d8000..0x600d800f` is not FF; `0x600e0000` is the vector table. |
| `PRE_BLOB_A` `0x607f1884` | `0x607ff000` | `0xd77c` (55,164) | Verified all `0xff` before blob A. Unused by current builder mods. |
| `BLOB_B_TAIL` `0x612d47b8` | `0x612f1000` | `0x1c848` (116,808) | Verified all `0xff` tail of blob B. Prefer `SAFE_BLOB_B_TAIL` below. |
| `SAFE_BLOB_B_TAIL` `0x612dcd17` | `0x612f1000` | `0x142e9` (82,665) | Recommended allocation window in the blob-B tail; avoids stale aligned references near the older base. |

## Forbidden / do not assume free

| Range | Reason |
|---|---|
| `0x600e0000..` | Vector table and boot RAM pools. Test 1.715 boot-looped after placing data at `0x600e1000`. |
| `0x602859a0`, `0x6028f0c4`, `0x60292804`, `0x6029952c`, `0x600e0800` and onward | Boot-code RAM pool registration; FF bytes there are runtime RAM and are overwritten at boot. |
| `0x60803000..0x60c6c000`, `0x60c6c000..0x612f1000` | Decompressed blob A/B images. Only their verified FF tails above are free. |
| `0xa0xxxxxx` / `0x61xxxxxx` | Cached/uncached RAM aliases, heap and `.bss`; never firmware code space. |

## Compatibility reservations

These are not necessarily used by the current selected mods, but must not be reused by a new claim if the corresponding existing design may be built later.

| Range | Owner |
|---|---|
| `0x600d5a00..0x600d5d00` | look-library engine/stubs |
| `0x600d8010..0x600d8800` | look-library fallback colour/SCP tables and helpers |
| `0x600d8800..0x600d8a48` | seven-custom-slot work area |
| `0x600d8a50..0x600d8ff0` | art-stage editor work area |
| `0x600d9000..` | filename picker / look-library territory |
| `0x600dec00..0x600df000` | art-gradation curve slots |

## Allocation order

1. `PRE_BLOB_A` and `SAFE_BLOB_B_TAIL` for new large code/data blocks. They are unused by the current builder and do not compete with the crowded `0x600dxxxx` hole.
2. `BASE0`/`BASE1` only for tiny stubs that need to stay near existing code.
3. Heap for generated/mutable data only, never executable code.

Use `python3 tools/code_space.py --mods all` to see current occupancy and free ranges.
