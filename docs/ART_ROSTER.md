# ART roster: the declarative filter set for Mod Builder v2

Status: draft v0 (engine seed B0.2). Companion to the roadmap
(`/Users/daniel/.opencode/plan/art-filter-v2-roadmap.md`) and the atlas docs
`ART_FILTER_MENU.md`, `ART_FILTER_CHAIN.md`, `ART_FILTERS.md`,
`ART_STYLE_EDITOR.md`.

## Principle

The ART section of the builder never patches ad hoc. The photographer edits a
**roster** - a declarative list of the filters the camera should end up with -
and a **compiler** diffs that roster against stock firmware and emits a
consistent set of edits. Add, change, replace, remove and reorder all go
through the same path.

Every filter in the roster is **fully independent**: its own parameter tables,
its own chain, its own settings. Two filters may never share a mutable
resource unless the roster says so explicitly and the values are identical.

## Filter identity

```
identity = slot + name + icon
         + job key (code, variant)
         + dispatch handler (module chain)
         + parameter set (curve, colour A/B, matrix, coefficient, register)
         + settings / toggles
```

The variant byte is an internal ID only. The app always shows standalone named
filters, never I/II/III families.

## Base template

Version 2 populates every filter from one **base ART filter**:

- The base defines the resource layout (SCP rows, picker records, validator,
  direct-function mapping). The initial base is Pop Art's layout because its
  tone slots are free, but the image look is not inherited: curve, colour A/B,
  matrix, coefficient and register records are per-clone values.
- The Gradation cell and picker are keyed by cell id `0x69` and exist once for
  the whole camera. They are not cloned per filter.
- A roster entry is therefore: base layout + identity (key, name, icon, slot)
  + parameter set + optional chain modules + its own Gradation storage.
- **Invariant:** every clone shares the base's cell layout. Only identity and
  values/toggles differ; a clone that changes the cell set is refused.
- Per-filter Gradation is mandatory: each clone owns a distinct Gradation
  setting and Auto flag, with no aliasing to `0x69`/`0x8eb9` or another filter.

Stock filter looks become presets in the roster, not required pipelines.

## File format (JSON, draft)

```json
{
  "format": 1,
  "firmware": {
    "name": "OLY_E_139_1600_0000_0000.BIN",
    "sha256": "4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac"
  },
  "filters": [
    {
      "id": "stock_pop_art_1",
      "action": "keep",
      "slot": 0
    },
    {
      "id": "user_trix_400",
      "action": "create",
      "slot": 40,
      "name": "Tri-X 400",
      "icon": {"reuse": "scp_small:0x115c"},
      "key": "auto",
      "chain": ["grain_mono", "frame_vignette"],
      "params": {
        "curve": "preset:mono_film_trix",
        "colour_a": [0, 0, 0, 0, 0, 0],
        "colour_b": [0, 8, 0, 0, 0, 0],
        "matrix": null,
        "coefficient": "stock:default",
        "register_words": null
      },
      "settings": [],
      "cells": [
        {"slot": 21, "setting": "art_effect", "editor": "art_effect_picker"},
        {"slot": 22, "setting": "gradation", "editor": "gradation_picker"}
      ],
      "independence": "full",
      "status": "untested"
    },
    {
      "id": "user_diorama_dark",
      "action": "change",
      "target": "stock_diorama_2",
      "params": {"curve": "preset:hard_contrast"}
    },
    {
      "id": "user_new_pinhole",
      "action": "replace",
      "target": "stock_pinhole_3",
      "name": "Pinhole Noir",
      "chain": ["pinhole_texture", "frame_vignette"],
      "params": {"curve": "preset:low_key"}
    },
    {
      "id": "user_drop_instant",
      "action": "remove",
      "target": "stock_instant_film_1"
    }
  ]
}
```

Field notes:

| Field | Meaning |
|---|---|
| `id` | Stable app id for this roster entry |
| `action` | `keep`, `create`, `change`, `replace`, `remove` |
| `slot` | Menu position; omitted = append |
| `target` | Stock filter id (`stock_<name>_<variant>`) or an earlier roster id |
| `name`, `icon` | Menu identity; `reuse` takes a stock SCP icon id until new icon data exists |
| `key` | `{code, variant}` or `auto` (the allocator picks the next distinct key) |
| `chain` | Ordered module-catalog ids (see `ART_MODULE_CATALOG.md` when it lands) |
| `params` | `preset:<id>`, `stock:<table>`, or raw values |
| `settings` | Per-filter toggles; empty means inherit no global SIDs |
| `independence` | `full` by default; `allow_shared` must name the resource and value |
| `status` | `untested`, `emulator`, `tested` + build number |

## Operations

| Operation | Slot | Key | Name/icon | Tables | Chain | Settings | Released |
|---|---|---|---|---|---|---|---|
| `create` | new | allocated | new | cloned/allocated | new | new | - |
| `change` | same | same | optional | edited | optional | optional | old table values |
| `replace` | same | may change | new | new | new | new | previous filter's resources |
| `remove` | freed | freed or tombstoned | freed | freed | freed | freed | all of the filter |
| `reorder` | permuted | unchanged | unchanged | unchanged | unchanged | unchanged | - |

Open: whether `remove` frees the key for reuse or tombstones it (safer for
undo and for stale settings).

## Compiler pipeline

1. **Load** the stock atlas (resource graph, tables, handlers, settings).
2. **Resolve** the roster: expand `keep`, map `target` ids, check ordering.
3. **Validate** (below).
4. **Allocate**: keys, menu rows, name strings, icons, handlers, parameter
   tables, code stubs, free space.
5. **Emit** edits per subsystem: name lists, Live Control PM lists, main PM
   list + descriptor + selection map, SCP icon/text lists, validator alt list,
   settings map, chain tables/handlers, parameter tables, language strings.
6. **Build** the firmware (`modcore.build`-style: verify stock, apply, checksums).
7. **Verify**: block checksums, unpack round-trip, emulator smoke test,
   resource-budget report, stock restore still buildable.

## Validation rules (draft)

- Unique `id`, `slot` and job key across the roster.
- No two filters own the same mutable table, handler, setting ID or name string
  unless declared and identical.
- Resource budgets: menu records (~164 B per entry), language strings, blob B
  tail, main free space, chain module count.
- `requires` / `conflicts` between mods.
- A stock restore build is always available.
- Independence check: every filter must own its curve, colour A/B, matrix,
  coefficient record, register record, chain and settings. If a stock resource
  cannot be cloned yet, the compiler refuses and names the blocker (e.g. "the
  default colour table is shared with normal picture modes; clone not proven").

## Allocation strategy

| Resource | First choice | Then |
|---|---|---|
| Key | unused `(code, variant)` | hidden codes `0x59-0x63`, `0x6e-0x76` | extend dispatch tables / new codes |
| Menu row | relocate a list to blob B tail `0x612dcd17` | grow SCP/text/validator lists |
| Name string | language padding (74 B) | English trailer zero area | relocate the section |
| Icon | reuse a stock SCP icon | add icon data to blob A/B |
| Table | clone into free main RAM | extend the dispatch immediate |
| Handler | clone a handler | custom wrapper at `0x60383247` |

## Status and test metadata

Every roster filter and every generated build carries `status` and the test
build number, so the Studio can badge controls as proven / experimental /
untested and the README table can be generated from the same data.

## Open decisions

- `remove`: free the key or tombstone it.
- `replace`: same slot with a new key, or same key with a new look.
- Maximum roster size (measured in Phase 5, not assumed).
- Whether the stock 16 filters are editable in place or represented as
  immutable `keep` entries with `change` overlays.
