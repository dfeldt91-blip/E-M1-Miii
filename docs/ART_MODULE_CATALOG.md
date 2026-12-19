# ART module catalog

Probe A2.1/A2.2 of the ART v2 roadmap. Static, read-only analysis of the stock
E-M1 Mark III firmware 1.6 (`OLY_E_139_1600_0000_0000.BIN`). Nothing was
patched or flashed.

All addresses are runtime addresses of the main block; file offset =
address − `0x60021020`. Sources: [ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md),
[ART_FILTER_KERNELS.md](ART_FILTER_KERNELS.md), `tools/patch_art_styles.py`
(`CHAIN_HANDLERS`, `MODULE_SEMANTICS`), `tools/art_filter_effects.py` and
`tools/art_filter_dump.py`. Every module address was cross-checked against the
stock firmware as a 4-byte immediate (see
[Cross-check against stock firmware](#cross-check-against-stock-firmware)).

## Scope and counts

* 58 chain modules are named by the handler summaries / module tables
  (`CHAIN_HANDLERS`, `MODULE_SEMANTICS`, `ART_FILTER_CHAIN.md`).
* 6 more word-0 modules are appended by the common tail
  (`0x60384f0e..0x60385404`), giving **64 module addresses** in the catalog.
* 64/64 are present in the stock main block as 4-byte immediates.
* 94 documented module → handler references were checked; 93 match, 1 does not
  (`0x603884e2` under handler `0x6038497a`).

## Safety legend

| Tag | Meaning |
|---|---|
| **safe** | The docs publish this as a camera-test patch site. Removal still needs one camera test: `0x603843b0` is an end-marker/cleanup module, not a proven no-op. |
| **inference only** | The docs mark the change as unproven (grain, colour-grain flags, end-marker substitution, or no published site). |
| **never patch globally** | Shared helper, worker, builder or tail module. Only edit a single 4-byte immediate inside one handler, if at all. |

Combinations mean both apply (e.g. `safe + never patch globally` = safe at the
listed handler site, but the module itself is shared and must not be changed
globally).

Handler refs in the module table are abbreviated to the last four hex digits
(`45c1` = `0x603845c1`). `builder` = prologue
`0x60384438..0x6038452x`, `epilogue` = `0x60385404..0x6038543a`, `tail` =
common tail `0x60384f0e..0x60385404`.

## Dispatch context

`field = *(job+0x2c2c)` is the picture-mode key `0x01VV00MM`
(`VV` = variant, `MM` = Art code). The builder checks the secondary table
first, then the primary table, then falls back to the generic handler:

* Secondary `0x6052dbb0`, 16 entries, for `0x01010068 <= field <= 0x0102007b`,
  residual `r2 = field - 0x01010067`.
* Primary `0x6052dab0`, 32 entries, for `12 <= field <= 0x0102007b`,
  residual `r1 = field - 11`.
* Generic handler `0x60384ec7`.

The lookup is a **linear probe with exact key compare and wraparound**, not a
single index compare: the entry index is `residual & 31` (or `& 15`), then the
stored key is compared and the probe advances (wrapping to the table start)
until the key matches or a zero slot is hit. This is why e.g.
`0x0101005d` and `0x0102005d` can both live in the 32-entry primary table even
though they share an index.

Of the 31 stock Art Filter entries `(code, variant)`:

* 9 hit the secondary table: Grainy Film I/II, Dramatic Tone I/II,
  Gentle Sepia I, Key Line I/II, Bleach Bypass I/II.
* 7 hit the primary table: Diorama I/II, Watercolor I/II, Vintage I/II,
  Instant Film I.
* 15 fall through to the generic handler: Pop Art I/II, Soft Focus I,
  Pale & Light Color I/II, Light Tone I, Pin Hole I/II/III, Cross Process I/II,
  Vintage III, Partial Color I/II/III.
* The low codes `0x64-0x67` (Pop Art, Soft Focus, Pale & Light, Light Tone) miss
  both tables, as the chain doc records; their real builder path is still
  unknown.

Builder prologue slot layout (proven from `0x603844c2..0x60384528`, guarded by
`byte[job+21] == 2`):

| Path | Slot 0 word 1 | Slot 1 word 0 | Slot 2 word 0 | Slot 3 word 0 |
|---|---|---|---|---|
| `job+21 == 2` | `0x6038441d` thunk | `0x60383ccb` | `0x60383c5b` | `0x60383cd9` |
| otherwise | `0x6038441d` thunk | `0x60383c69` | – | – |

Slot word 1 callbacks come from `0x60388c36` (mask → pointer); they are not
word-0 modules and are not catalogued individually here.

## Module catalog

### Dispatch, builder and cleanup

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x60384345` | `0x363325` | undecoded generic-chain helper (calls `0x60398535`) | – | `4ec7` | generic v2 keys (conditional) | yes | yes | never patch globally |
| `0x60384353` | `0x363333` | secondary grain/key dispatcher; builds four slots, reads `job+0x2c2c` | – | `4a38`, `4abc`, `4ec7`, epilogue | Diorama I/II, generic v2, epilogue fixup | yes | yes | never patch globally |
| `0x603843b0` | `0x363390` | end-marker/cleanup; reads `job+0x2c30`, clears slot state, calls `0x603836bc` | – | `468e`, epilogue | Dramatic Tone II; any chain ending in `0x60384353` | yes | yes | never patch globally |

### Grain and spatial setup

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x603839fd` | `0x3629dd` | grain init A (keeps PRNG state) | `job+0x2af0`, `job+0x2c30` | `45c1`, `472e`, `497a`, `4b1c` | Grainy Film I/II | yes (2) | yes | inference only + never patch globally |
| `0x60383a1f` | `0x3629ff` | grain init B (clears PRNG) | `job+0x3788` xorshift | `45c1`, `497a` | Grainy Film I/II | yes (2) | yes | inference only + never patch globally |
| `0x60383c5b` | `0x362c3b` | grain dispatcher wrapper → `0x603985de` | forwards | `45c1`, `468e`, `47bc`, `4858`, `497a`, `4a38`, `4abc`, `4b6d`, `4cc4`, `4ec7`, builder | Grainy I/II, Dramatic I/II, Gentle Sepia, Diorama I/II, generic v2 | yes (many) | yes | inference only + never patch globally |
| `0x60383c69` | `0x362c49` | chain-tail updater A (rewrites last slot word 1) | – | `45c1`, `472e`, `4cee`, `4d7f`, `4e05`, builder | Grainy I/II, Instant Film, all non-v2 keys via builder | yes | yes (handler spans; one xref site wrong) | never patch globally |
| `0x60383ccb` | `0x362cab` | variant-II slot 0 updater, continuation `0x60383d46` | – | builder | all v2 keys (inference) | yes | yes (builder site) | never patch globally |
| `0x60383cd9` | `0x362cb9` | variant-II slot 2 updater, continuation `0x60383d46` | – | builder | all v2 keys (inference) | yes | yes (builder site) | never patch globally |
| `0x60383d99` | `0x362d79` | type `0x305` grain wrapper | layer `0x305`, flags `0x1060`, then `0x302`/`0x1000` | `497a`, `4a38`, `4c53`*, `4cee`, `4d7f`*, `4e05`, `4ec7`* (*observed only) | Diorama I/II, Watercolor I/II*, Instant Film, generic | yes | yes (handler spans; two xref sites wrong) | inference only + never patch globally |
| `0x603880f0` | `0x3670d0` | variant-I word 1 partner (slot word 1) | chain word 1 only | `45c1`, `497a` | Grainy Film I/II | yes | yes | inference only + never patch globally |
| `0x60388169` | `0x367149` | grain layer setup | type `0x302`, flags `0x1010` | `45c1`, `497a` | Grainy Film I/II | yes | yes | inference only + never patch globally |
| `0x60388295` | `0x367275` | grain continuation setup | type `0x302`, flags `0x1010`, allocator `0x101` | `45c1`, `497a` | Grainy Film I/II | yes | yes | inference only + never patch globally |
| `0x60388384` | `0x367364` | grain-family module | – | `497a` | no stock key | no | yes | inference only |
| `0x603884e2` | `0x3674c2` | grain finalizer | allocator `0x1010`, layer `0x302`/`0x1000` | `45c1` (documented `497a` **absent**) | Grainy Film I/II | yes | partial | inference only + never patch globally |

### Key Line

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x603867f7` | `0x3657d7` | Key Line staging, gate `job+0x2c4b`, callback `0x60386f08` | ID `0x1050`, pass `0x500` | `47f4`, `4ba2` | Key Line I/II | yes (2) | yes | safe |
| `0x6038685b` | `0x36583b` | Key Line line/threshold pass `0x501` | `0x1051`, mode `0x304`, align `0x40` | `4ba2` | no stock key (primary shadowed) | no | yes | safe (documented, unreachable) |
| `0x6038696b` | `0x36594b` | Key Line follow-up pass `0x502` | `0x1051`, mode `0x304` | `4ba2` | no stock key (primary shadowed) | no | yes | safe (documented, unreachable) |
| `0x60386a81` | `0x365a61` | Key Line fill/setup pass `0x503`; writes `0x1000002` at record `+0x1a0c` | `0x1052`, mode `0x302` | `47f4`, `4ba2` | Key Line I/II | yes (2) | yes | safe |
| `0x60386bab` | `0x365b8b` | Key Line combine pass `0x504` | `0x1000`, resources `0x1051`+`0x1052` | `4ba2` | no stock key (primary shadowed) | no | yes | safe (documented, unreachable) |
| `0x60386d06` | `0x365ce6` | Key Line alternate combine pass `0x504` | `0x1000`, resource `0x1052` | `4ba2` | no stock key (primary shadowed) | no | yes | safe (documented, unreachable) |
| `0x60386d77` | `0x365d57` | Key Line short-path final pass `0x505` | `0x1000`, resource `0x1052` | `4ba2` | no stock key (primary shadowed) | no | yes | inference only |
| `0x60386e97` | `0x365e77` | Key Line short-path slot patcher for pass `0x505` | resource `0x1052` | `47f4` | Key Line I/II | yes (2) | yes | safe |

### Diorama

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x6038619b` | `0x36517b` | Diorama setup | type `0x302`, `0x1000`, `0x1000002` | `4a38` | Diorama I/II | yes (2) | yes | safe |
| `0x6038605d` | `0x36503d` | Diorama companion | flags `0x1070`, type `0x1000` | `4a38` | Diorama I/II | yes (2) | yes | safe |

### Watercolor

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x60387606` | `0x3665e6` | Watercolor first spatial/wash pass `0x600` | `0x1040`, mode `0x304`, align `0x40` | `4c53` | Watercolor I/II | yes (2) | yes | safe |
| `0x60387716` | `0x3666f6` | Watercolor second spatial/wash pass `0x601` | `0x1041`, mode `0x302` | `4c53` | Watercolor I/II | yes (2) | yes | safe |
| `0x6038781d` | `0x3667fd` | Watercolor combine pass `0x602` | `0x1000`, resources `0x1040`+`0x1041` | `4c53` | Watercolor I/II | yes (2) | yes | safe |
| `0x60387978` | `0x366958` | Watercolor texture/spatial pass; pointer tables `0x604fb2f4`, `0x604fb2e4`, `0x604fb304` | `0x10b0`, mode `0x304` | `4c53` | Watercolor I/II | yes (2) | yes | safe at handler + never patch globally (worker `0x10b0`) |

### Dramatic Tone

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x6038621c` | `0x3651fc` | Dramatic Tone staging, pass `0x400`, callback `0x603863f6` | ID `0x1000002` | `468e`, `4abc` | Dramatic Tone I/II | yes (2) | yes | safe |
| `0x60386283` | `0x365263` | Dramatic Tone main local-contrast pass `0x401` | `0x1000`, mode `0x302` | `468e`, `4abc` | Dramatic Tone I/II | yes (2) | yes | safe |
| `0x6038639c` | `0x36537c` | callback installer for pass `0x401`, callback `0x6038640a` | – | `468e` | Dramatic Tone I/II | yes (2) | yes | safe |

### Toning, Bleach, Vintage and Instant Film

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x60385b6b` | `0x364b4b` | undecoded short-chain module | – | `4d71` | no stock key | no | yes | inference only |
| `0x60385dbe` | `0x364d9e` | Bleach Bypass I pass installer, passes `0xa00`/`0xa01`/`0xa02` via `0x60385fc4`/`0x60385f31` | `0x1000`, mode `0x302` | `48a2` | Bleach Bypass I | no (1) | yes | safe |
| `0x60385e18` | `0x364df8` | undecoded Bleach Bypass II module | – | `48dd`, `4d7f` | Bleach Bypass II | no (1) | yes | safe (handler immediate) |
| `0x60385f31` | `0x364f11` | bleach pass helper (`0xa01`); also loaded by Bleach II | – | `48dd`, `4d7f` (+ `0x60385f07`) | Bleach Bypass I/II | yes (2) | yes | safe at handler + never patch globally |
| `0x60385f5b` | `0x364f3b` | undecoded Bleach Bypass II module | – | `4d7f` | no stock key | no | yes | inference only |
| `0x60386442` | `0x365422` | first sepia/toning pass `0x200`/`0x201` | `0x1030`, mode `0x302` | `47bc`, `4b6d` | Gentle Sepia I | handler-shared | yes | inference only |
| `0x6038655b` | `0x36553b` | final sepia/toning pass `0x201` | `0x1000`, resource `0x1030` | `4b6d` | no stock key | no | yes | inference only |
| `0x603866da` | `0x3656ba` | sepia slot finisher for pass `0x201`, gate `job+0x19`, callback `0x603867b4` | – | `47bc` | Gentle Sepia I | no | yes | inference only |
| `0x603870db` | `0x3660bb` | extra bleach/instant pass; alternate descriptor when `job+0x19==2` | `0x1000`, mode `0x302` | `4d7f`, `4e05` | Instant Film I | no (1) | yes | safe (Instant Film site) |
| `0x60387254` | `0x366234` | Pop Art / Cross / other setup | type `0x304`, flags `0x10a0` | `4858`, `48dd`, `4e05` | Bleach Bypass II, Instant Film I | yes (2) | yes | safe + never patch globally |
| `0x60387a4c` | `0x366a2c` | Instant Film texture pass | `0x10b0`, mode `0x304` | `4e05` | Instant Film I | no (1) | yes | safe at handler + never patch globally (worker `0x10b0`) |
| `0x60387afa` | `0x366ada` | Instant Film chain module; also word-1 target for mask `0x1800` | – | `4e05` | Instant Film I | no (1) | yes | inference only |
| `0x60387c2a` | `0x366c0a` | Instant Film multi-pass finalizer, passes `0xb00`-`0xb04` | `0x1000`, resource `0x10b0`, mode `0x305` | `4e05` | Instant Film I | no (1) | yes | safe at handler + never patch globally |
| `0x60388596` | `0x367576` | Vintage final pass; 17-word copy gated by `job+0x2c4d` and `job+0x19` | `0x1000`, mode `0x302` | `4d63` | Vintage I/II | yes (2) | yes | safe |

### Undecoded handler modules

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x60386fc2` | `0x365fa2` | Pop Art / Diorama setup | type `0x302`, `0x1000` | `4858`, `4cc4` | no stock key (Pop Art hint only) | no | yes | inference only + never patch globally |
| `0x6038735f` | `0x36633f` | undecoded | – | `4cee` | no stock key | no | yes | inference only |
| `0x6038746f` | `0x36644f` | undecoded | – | `4cee` | no stock key | no | yes | inference only |
| `0x603875f5` | `0x3665d5` | undecoded | – | `4cee` | no stock key | no | yes | inference only |
| `0x60387d61` | `0x366d41` | undecoded Instant Film module | – | `4e05` | Instant Film I | no (1) | yes | inference only |
| `0x60387da2` | `0x366d82` | undecoded Instant Film module | – | `4e05` | Instant Film I | no (1) | yes | inference only |
| `0x60387daf` | `0x366d8f` | undecoded Instant Film module | – | `4e05` | Instant Film I | no (1) | yes | inference only |
| `0x60387dfb` | `0x366ddb` | undecoded Instant Film module | – | `4e05` | Instant Film I | no (1) | yes | inference only |
| `0x60387e0f` | `0x366def` | undecoded Instant Film module | – | `4e05` | Instant Film I | no (1) | yes | inference only |
| `0x60387e4e` | `0x366e2e` | undecoded | – | `472e`, `4b1c` | no stock key | no | yes | inference only |
| `0x60387f68` | `0x366f48` | undecoded | – | `472e`, `4b1c` | no stock key | no | yes | inference only |
| `0x60388076` | `0x367056` | undecoded | – | `472e` | no stock key | no | yes | inference only |

### Common-tail modules

Appended after every handler by `0x60384f0e..0x60385404` when the corresponding
job flag is set:

| Module | File offset | Role / pass | Worker / resource | Handler refs | Filters reached | Shared | Verified | Safety |
|---|---|---|---|---|---|---|---|---|
| `0x60388db8` | `0x367d98` | flag `0x20000` tail module | – | tail | all filters (flag `0x20000`) | yes | yes | never patch globally |
| `0x60388dca` | `0x367daa` | flag `0x20000` tail module | – | tail | all filters (flag `0x20000`) | yes | yes | never patch globally |
| `0x60388ddc` | `0x367dbc` | flag `0x40000` tail module | – | tail | all filters (flag `0x40000`) | yes | yes | never patch globally |
| `0x60388dee` | `0x367dce` | flag `0x40000` tail module | – | tail | all filters (flag `0x40000`) | yes | yes | never patch globally |
| `0x6038abd9` | `0x369bb9` | `job+0x2c45` tail module (`{0,1,2,3,8}` with flag `0x40`) | – | tail | all filters (conditional) | yes | yes | never patch globally |
| `0x60388afa` | `0x367ada` | flag `0x1800` tail module; also word-1 helper target | – | tail, flag helper | all filters (flag `0x1800`) | yes | yes | never patch globally |

## Dispatch handler sections

One section per entry of `CHAIN_HANDLERS`. “Filters” is the set of stock
`(code, variant)` Art Filter entries that reach the handler, computed from the
documented dispatch rules and the stock tables (verified against the
residual-to-filter table in `ART_FILTER_CHAIN.md`). “Chain” quotes the
conditional module writes from `ART_FILTER_CHAIN.md`.

### `0x603845c1` (file `0x3635a1`)

* **Dispatch:** secondary residuals `1`, `0x10001` → **Grainy Film I/II**.
* **Chain:** `0x60383c69` for grain-like flags; otherwise `0x603839fd` /
  `0x60383a1f`; if `job+21==2` → `0x60388169`, `0x60383c5b`, `0x60388295`;
  else `0x60388169` / `0x603880f0`; then `0x603884e2`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x6038468e` (file `0x36366e`)

* **Dispatch:** secondary residuals `6`, `0x10006` → **Dramatic Tone I/II**.
* **Chain:** optional `0x6038621c`; `job+21==2` → `0x60386283`,
  `0x60383c5b`, `0x603843b0`; else `0x6038639c`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x6038472e` (file `0x36370e`)

* **Dispatch:** secondary residual `0xf` → **no stock Art Filter key**
  (residual `0xf` is code `0x76`).
* **Chain:** grain-like → `0x60383c69`; else `0x603839fd`, `0x60387e4e`,
  `0x60387f68`, `0x60388076`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x603847bc` (file `0x36379c`)

* **Dispatch:** secondary residual `5` → **Gentle Sepia I**.
* **Chain:** `0x60386442`, optional `0x60383c5b`, then `0x603866da`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x603847f4` (file `0x3637d4`)

* **Dispatch:** secondary residuals `0x10`, `0x10010` → **Key Line I/II**.
* **Chain:** `0x603867f7`, `0x60386a81`, `0x60386e97`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384858` (file `0x363838`)

* **Dispatch:** secondary residuals `8`, `0xe` → **no stock Art Filter key**
  (codes `0x6f`, `0x75`).
* **Chain:** `0x60386fc2`, optional `0x60383c5b`, then `0x60387254`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x603848a2` (file `0x363882`)

* **Dispatch:** secondary residual `0x14` → **Bleach Bypass I**.
* **Chain:** `0x60385dbe`.
* **Cross-check:** the documented immediate is present in the handler span.

### `0x603848dd` (file `0x3638bd`)

* **Dispatch:** secondary residual `0x10014` → **Bleach Bypass II**.
* **Chain:** only if `job+0x2c38 == 0` → `0x60385e18`, `0x60385f31`,
  `0x60387254`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384927` (file `0x363907`)

* **Dispatch:** not a chain handler. It is the secondary miss/range
  continuation: it tests the `(20,SP)` flag; if set it jumps to the epilogue
  `0x60385433`, otherwise to the primary check `0x60384931`.
* **Filters:** transiently entered by the 22 stock entries that do not hit the
  secondary table; it never builds a chain itself.
* **Chain:** none.

### `0x6038497a` (file `0x36395a`)

* **Dispatch:** primary residuals `0x0101005d`, `0x0102005d` → **no stock Art
  Filter key** (Grainy Film shadows them via the secondary table).
* **Chain:** `0x60383d99` or grain-like `0x603839fd` / `0x60383a1f`,
  `0x60388169`, `0x60383c5b`, `0x60388295`, `0x603884e2`, `0x60388384`.
* **Cross-check: MISMATCH.** `0x603884e2` has no immediate anywhere in this
  handler (its only occurrence in the block is `0x6038467a`, inside
  `0x603845c1`). The handler does load `0x60388384` at `0x60384a2d`.
  Conversely `0x603880f0` is loaded at `0x60384a1d` but is not listed in the
  handler summary.

### `0x60384a38` (file `0x363a18`)

* **Dispatch:** primary residuals `0x0101005f`, `0x0102005f` → **Diorama I/II**.
* **Chain:** `job+0x2c45 in 0..3` → `0x6038619b`, `0x60383c5b`,
  `0x60384353`, `0x6038605d`, `0x60383d99`; else `0x60383d99`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384abc` (file `0x363a9c`)

* **Dispatch:** primary residuals `0x01010062`, `0x01020062` → **no stock Art
  Filter key** (Dramatic Tone shadows them).
* **Chain:** `0x6038621c`, then `0x60386283` (plus `0x60383c5b`,
  `0x60384353` when `job+21==2`).
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384b1c` (file `0x363afc`)

* **Dispatch:** primary residual `0x0101006b` → **no stock Art Filter key**
  (code `0x76`).
* **Chain:** grain-like → `0x603839fd`, `0x60387e4e`, `0x60387f68`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384b6d` (file `0x363b4d`)

* **Dispatch:** primary residual `0x01010061` → **no stock Art Filter key**
  (Gentle Sepia shadows it).
* **Chain:** `0x60386442`, optional `0x60383c5b`, then `0x6038655b`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384ba2` (file `0x363b82`)

* **Dispatch:** primary residuals `0x0101006c`, `0x0102006c` → **no stock Art
  Filter key** (Key Line shadows them).
* **Chain:** short grain-like `0x603867f7`, `0x60386a81`, `0x60386d77`;
  otherwise full line chain `0x603867f7`, `0x6038685b`, `0x60386a81`,
  `0x6038696b`, `0x60386bab`, `0x60386d06`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384c53` (file `0x363c33`)

* **Dispatch:** primary residuals `0x0101006d`, `0x0102006d` → **Watercolor I/II**.
* **Chain:** `0x60387606`, `0x60387716`, `0x6038781d`, `0x60387978`.
* **Cross-check:** every documented immediate is present in the handler span.
  Extra: `0x60383d99` is loaded at `0x60384c73` but is not listed in the
  summary.

### `0x60384cc4` (file `0x363ca4`)

* **Dispatch:** primary residuals `0x01010064`, `0x0101006a` → **no stock Art
  Filter key** (codes `0x6f`, `0x75`, shadowed by the secondary table).
* **Chain:** `0x60386fc2`, optional `0x60383c5b`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384cee` (file `0x363cce`)

* **Dispatch:** primary residual `1` → **no stock Art Filter key** (code `0x0c`).
* **Chain:** `0x60383d99` / `0x60383c69` / `0x603875f5` or `0x6038735f`,
  `0x6038746f`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384d63` (file `0x363d43`)

* **Dispatch:** primary residuals `0x0101006e`, `0x0102006e` → **Vintage I/II**.
* **Chain:** `0x60388596`.
* **Cross-check:** the documented immediate is present in the handler span.

### `0x60384d71` (file `0x363d51`)

* **Dispatch:** primary residual `0x01010070` → **no stock Art Filter key**
  (Bleach Bypass I shadows it).
* **Chain:** `0x60385b6b`.
* **Cross-check:** the documented immediate is present in the handler span.

### `0x60384d7f` (file `0x363d5f`)

* **Dispatch:** primary residual `0x01020070` → **no stock Art Filter key**
  (Bleach Bypass II shadows it).
* **Chain:** `0x60383c69`, `0x60385f5b`, … or `0x60385e18`, `0x60385f31`,
  `0x603870db`.
* **Cross-check:** every documented immediate is present in the handler span.
  Extra: `0x60383d99` is loaded at `0x60384da5` but is not listed.

### `0x60384e05` (file `0x363de5`)

* **Dispatch:** primary residual `0x01010071` → **Instant Film I**.
* **Chain:** `0x60387a4c`, then grain-like `0x60383d99`, `0x60383c69`,
  `0x60387d61` or the `0x60387c2a`/`0x60387dfb`/`0x60387afa`/`0x60387da2`
  path, ending `0x60387c2a`, `0x60387daf`, `0x603870db`, `0x60387254`,
  `0x60387e0f`.
* **Cross-check:** every documented immediate is present in the handler span.

### `0x60384ec7` (file `0x363ea7`) - generic

* **Dispatch:** primary zero slots → **15 stock entries**: Pop Art I/II,
  Soft Focus I, Pale & Light Color I/II, Light Tone I, Pin Hole I/II/III,
  Cross Process I/II, Vintage III, Partial Color I/II/III.
* **Chain:** if `job+21==2` → `0x60384345`, `0x60383c5b`, `0x60384353`;
  otherwise `0x60383d99`. Then the common tail adds flag-driven modules
  (`0x60388db8`/`0x60388dca`, `0x60388ddc`/`0x60388dee`, `0x6038abd9`,
  `0x60388afa`).
* **Cross-check:** every documented immediate is present. Extra:
  `0x60383d99` at `0x60384f06` (the else branch, which the summary omits).

## Cross-check against stock firmware

Method: the stock firmware was unpacked with `tools/olyfw.py`; the main block
starts at runtime `0x60021020`. For each handler in `CHAIN_HANDLERS` the code
span is `[handler, next handler)`, with the last handler ending at the common
tail `0x60384f0e`. Every module address was searched as a little-endian 4-byte
immediate in that span (and in the whole block to distinguish "wrong handler"
from "absent"). All scripts were throwaway files under `/tmp`; nothing in the
repository was modified.

Results:

* 64/64 catalogued modules occur as 4-byte immediates in the stock main block.
* 94 documented module → handler references: 93 found in the documented
  handler span, 1 not (`0x603884e2` under `0x6038497a`).
* The two builder-prologue references (`0x60383ccb` at `0x603844ea`,
  `0x60383cd9` at `0x603844fc`) match at their exact sites.
* Observed but undocumented handler references:
  * `0x60383d99` at `0x60384c73` (handler `0x60384c53`),
  * `0x60383d99` at `0x60384da5` (handler `0x60384d7f`),
  * `0x60383d99` at `0x60384f06` (handler `0x60384ec7`),
  * `0x603880f0` at `0x60384a1d` (handler `0x6038497a`).
* Documented xref sites that do not hold the claimed immediate:
  * `0x60383c69`: the docs give `0x603845da`; that is `MOV d2,d0`. The actual
    instruction at `0x603845e2` loads it (immediate at `0x603845e4`).
  * `0x60383d99`: the docs give `0x60384a02`, `0x60384a1b`; those immediates
    are `0x60388295` and `0x603880f0`. The actual `0x60383d99` site in that
    handler is `0x6038499a`.
* Module immediates outside handler spans (expected builder/epilogue/helper
  sites): `0x60383c5b` at `0x603844f5`, `0x60383c69` at `0x60384519`,
  `0x60383ccb` at `0x603844ec`, `0x60383cd9` at `0x603844fe`,
  `0x60384353` at `0x6038541f`, `0x603843b0` at `0x6038542b`,
  `0x60385f31` at `0x60385f07` (inside the Bleach I installer).

## Contradictions between the docs

1. **`0x603884e2` in handler `0x6038497a`.** The handler summary in
   `ART_FILTER_CHAIN.md` lists it, but the same document's module table only
   proves `0x60384678` (inside `0x603845c1`), and the firmware has no such
   immediate in `0x6038497a`. The handler summary is wrong.
2. **`0x60383d99` xrefs.** `ART_FILTER_CHAIN.md` (and
   `patch_art_styles.MODULE_SEMANTICS`) give `0x60384a02`, `0x60384a1b`;
   those instructions load `0x60388295` and `0x603880f0`. The real site in
   that handler is `0x6038499a`.
3. **`0x60383c69` xref.** The docs give `0x603845da`; the immediate is at
   `0x603845e4` (instruction `0x603845e2`). The other listed site `0x60384517` is correct (builder
   prologue).
4. **Handler summaries are incomplete.** `0x60383d99` is loaded in
   `0x60384c53`, `0x60384d7f` and `0x60384ec7`, and `0x603880f0` in
   `0x6038497a`, but none of these are listed in the corresponding summary
   bullets. The summaries are presented as proven handler contents.
5. **Pop Art patch sites vs dispatch.** `ART_FILTER_CHAIN.md` and
   `tools/art_filter_effects.py` list `0x6038485d`/`0x60384887`/`0x60384cc9`
   as Pop Art effect-pass sites. The dispatch section proves Pop Art I/II
   (`0x64`) miss both tables and use the generic handler, so the handlers
   `0x60384858`/`0x60384cc4` that contain all three of those sites are not
   reached by any stock key. This is the known low-code builder-path gap, but the patch
   table presents them as Pop Art sites without that caveat.
6. **Key Line "primary path" sites.** `0x60384c04`, `0x60384c1f`,
   `0x60384c37`, `0x60384c4b` are in `0x60384ba2`, but Key Line keys hit the
   secondary handler `0x603847f4`, so the primary path is shadowed. The chain
   doc says secondary wins elsewhere; the patch table does not repeat it for
   these rows.
7. **`CHAIN_HANDLERS` vs the chain doc.** The tool summaries omit modules that
   `ART_FILTER_CHAIN.md` lists: `0x603845c1` omits `0x60383c5b` and
   `0x60388295`; `0x6038497a` omits `0x603839fd`, `0x60383a1f`,
   `0x60383c5b`; `0x60384ba2` omits `0x6038685b`, `0x6038696b`,
   `0x60386bab`, `0x60386d06`;
   `0x60384e05` omits nine modules; `0x60384ec7` omits `0x60383c5b`,
   `0x60384345`, `0x60384353`.
8. **Table lookup description.** The docs describe `index = (r1 & 31) * 8` as
   if it were a single compare. The code is a linear probe with exact key
   compare and wraparound (e.g. both `0x0101005d` and `0x0102005d` live in the
   32-entry primary table). The residual table still works, but the index
   formula alone does not predict every hit.

## Open unknowns

Modules whose semantic role is still undecoded (no entry in
`MODULE_SEMANTICS` and no documented effect):

| Module | What is known | What is missing |
|---|---|---|
| `0x60384345` | generic-chain helper, calls `0x60398535`, only on `job+21==2` | what it does to the image |
| `0x60385b6b` | only loaded by `0x60384d71` (no stock key) | effect |
| `0x60385e18` | Bleach Bypass II handler, `job+0x2c38==0` | pass ID and effect |
| `0x60385f31` | bleach pass helper (`0xa01`), used by Bleach I installer and Bleach II | full descriptor/effect |
| `0x60385f5b` | only loaded by `0x60384d7f` (no stock key) | effect |
| `0x6038735f` | only loaded by `0x60384cee` (no stock key) | effect |
| `0x6038746f` | only loaded by `0x60384cee` (no stock key) | effect |
| `0x603875f5` | only loaded by `0x60384cee` (no stock key) | effect |
| `0x60387afa` | Instant Film chain; also word-1 target for mask `0x1800` | pass ID and effect |
| `0x60387d61` | Instant Film chain | effect |
| `0x60387da2` | Instant Film chain | effect |
| `0x60387daf` | Instant Film chain | effect |
| `0x60387dfb` | Instant Film chain | effect |
| `0x60387e0f` | Instant Film chain | effect |
| `0x60387e4e` | handlers `0x6038472e` / `0x60384b1c` | effect |
| `0x60387f68` | handlers `0x6038472e` / `0x60384b1c` | effect |
| `0x60388076` | handler `0x6038472e` | effect |
| `0x60388384` | handler `0x6038497a`; grain family per `ART_FILTERS.md` | effect |
| `0x60388db8` | common tail, flag `0x20000` | effect |
| `0x60388dca` | common tail, flag `0x20000` | effect |
| `0x60388ddc` | common tail, flag `0x40000` | effect |
| `0x60388dee` | common tail, flag `0x40000` | effect |
| `0x6038abd9` | common tail, flag `0x40` + `job+0x2c45` | effect |

Partially decoded, still missing a visual meaning: `0x603843b0` (cleanup /
end marker), `0x603866da` (sepia slot finisher), `0x603870db` (extra pass),
`0x60387afa`, and the `0x60383ccb`/`0x60383cd9` variant-II updaters.

System-level unknowns that block the module → effect mapping:

* The builder path for low codes `0x64-0x67` (Pop Art, Soft Focus, Pale &
  Light, Light Tone); they miss both hash tables, so their documented module
  hints cannot be attributed yet.
* The downstream grain/colour kernel; no Y-only pixel kernel has been proven,
  so the `0x1010`/`0x1060` layer-flag interpretations remain inference.
* The mapping from named filters/settings to the 3×3 blur generator
  `0x603dc04a` (`job+0x296`) and the `0xb00`-`0xb05` wrappers.
* The writer of `job+0x15d4` (grain strength) and which setting writes
  `job+0x296`.
