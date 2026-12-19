# ART roster compiler: implementation notes

Status: **skeleton (B3 seed), read-only.** `tools/art_roster.py` validates a
declarative ART roster, resolves it against the stock atlas, allocates keys and
menu slots, enforces per-filter independence, computes a resource budget and
emits a build PLAN. It does not patch firmware: the PLAN is JSON describing the
edits a later mutator must apply.

Firmware: stock E-M1 Mark III 1.6
`OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`). No camera, no flash,
no firmware write. The atlas is read from `work/art_atlas.json` when present,
otherwise from `tools/art_atlas.py` (`build_graph`).

Related: [ART_ROSTER.md](ART_ROSTER.md) (schema v0),
[ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md) (resource graph),
[ART_DISPATCH.md](ART_DISPATCH.md) (chain tables),
[ART_SETTINGS.md](ART_SETTINGS.md) (setting aliasing),
[ART_MODULE_CATALOG.md](ART_MODULE_CATALOG.md) (chain modules).

## 1. What the tool is

```text
stock atlas ──> StockModel ──> schema validator ──> Resolver
                                                   │  keep/create/change/
                                                   │  replace/remove/reorder
                                                   ├─> independence audit
                                                   ├─> subsystem planner
                                                   └─> budget ──> PLAN JSON
```

`StockModel` is the stock roster: **32 menu entries** (31 Art filters plus the
ART BKT row) and **48 key candidates** (16 menu codes × 3 variants), taken from
the atlas. The compiler treats the roster as a **delta** on that stock menu:
stock rows stay unless the roster removes them, and the operations run in
document order. An empty `filters` list is therefore "stock unchanged", and a
stock roster with 32 `keep` operations round-trips with zero edits.

The 48 candidates are the key space; only 31 are in the menu. The other **17
unused variants** are the resource-only ceiling for new filters (48 Art filter
menu entries total). Hidden codes `0x59-0x63` / `0x6e-0x76` are the second
tier, and codes above `0x7c` the third.

## 2. Commands

```sh
# the stock roster (32 menu entries, 48 candidates, unused variants, resources)
python3 tools/art_roster.py stock --json stock.json

# validate one roster (schema + resolution + independence + a budget line)
python3 tools/art_roster.py check my_roster.json

# schema only, no atlas/firmware needed
python3 tools/art_roster.py check my_roster.json --schema-only

# resolve, allocate and emit the build PLAN
python3 tools/art_roster.py plan my_roster.json --json plan.json

# exit 1 if any budget item is over or blocked
python3 tools/art_roster.py plan my_roster.json --json plan.json --strict-budget

# built-in tests, no firmware and no atlas file needed
python3 tools/art_roster.py --selftest
```

Common options: `--atlas PATH` (art_atlas JSON) and `--firmware PATH` (build the
atlas from a stock firmware if no atlas exists). `check --json OUT` writes the
diagnostics; `plan --allow-errors` writes a plan even when validation failed.

Exit codes: `0` success (warnings allowed), `1` validation/budget error,
`2` usage or missing input.

## 3. Roster format accepted

Top level: `format` (must be 1), optional `firmware` `{name, sha256}`, `filters`
(list), `budget` (overrides, section 7), `metadata`, `notes`. Unknown fields are
rejected unless prefixed `x_`.

Each filter accepts `id`, `action`, `slot`, `target`, `name`, `icon`, `key`,
`chain`, `params`, `settings`, `independence`, `status`, `shared`, `reuse_key`,
`kind`, `notes`. `id` must be unique and match
`[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}`.

| Field | Accepted |
|---|---|
| `action` | `keep`, `create`, `change`, `replace`, `remove`, `reorder` |
| `slot` | non-negative integer menu index |
| `target` | stock id (`stock_<family>_<variant>`) or an **earlier** roster id; underscore/case-insensitive fallback (`stock_pinhole_3` finds `stock_pin_hole_3`) |
| `key` | `"auto"`, `0x01010064`, `"0x64/1"`, or `{code, variant}` |
| `icon` | string, or object with `reuse`, `large`, `new`/`id`, `size` (`small`, `large`, `both`) |
| `chain` | list of module ids (catalog address `0x603839fd` or a symbolic id), no duplicates |
| `params` | `curve`, `colour_a`, `colour_b`, `matrix`, `coefficient`, `register_words`, `gradation`; `null`, a list, `preset:<id>`, `stock:<default|identity|0x…>` or curve points |
| `settings` | list of setting ids, `"new"`, `{id}`, or `{new: {name, gui, effect, property}}` |
| `independence` | `"full"` (default), `"allow_shared"` + `shared`, or `{mode, resources}` |
| `status` | `untested`, `emulator`, `tested`, `tested:<build>` or `{state, build}` |

Action rules enforced by the schema:

* `create`: no `target`; `name` required.
* `keep`: keeps the entry in place; any identity field is allowed only if it
  equals the stock value (otherwise use `change`).
* `change`: `target` required; no `key` (use `replace`); `slot` must match the
  target slot (use `reorder`).
* `replace`: `target` and the new `name` required; `slot` must match.
* `remove`: `target` required; no identity fields; `reuse_key` optional.
* `reorder`: `target` and `slot` required; no identity fields.

Parameter shapes are checked: curve 256 values 0..1023, colour A/B 6 signed
16-bit words each, matrix 9 words, coefficient 13 words, register 16 words
0..0xffffff. Names longer than 36 characters get a warning (the language budget,
section 7).

## 4. Resolution rules

Operations run in document order (`keep` is a no-op that can pin an entry,
`create` inserts, `change`/`replace` rewrite in place, `remove` deletes,
`reorder` moves with shifting). Specific rules:

* `create` with no slot appends at `max(slot)+1`. An explicit slot must be free
  and must not leave a hole (no gap past the next free position).
* `change`/`replace` rename the menu entry to the roster `id`; the old id stops
  resolving. `replace` may change the key (`key: "auto"` or explicit); by
  default it keeps the target key.
* `remove` frees the slot. Its key is **tombstoned** by default (safer for stale
  settings and undo); `reuse_key: true` frees it for the allocator.
* `reorder` inserts the target at the destination index and shifts the entries
  between old and new position, keeping the menu dense.
* Duplicate `id`, `slot` and job key are errors in the input and again in the
  final menu. Menu holes left by `remove` are warnings; `reorder` can compact
  them.

Key allocation for `create` (and `replace` with `key: "auto"`), in order:

1. the 17 unused variants (resource-only, no dispatch work),
2. hidden codes `0x59-0x63` / `0x6e-0x76` (60 keys; warning, needs menu work),
3. a new code from `0x7d` upward (warning; needs dispatch-range and validator
   work).

Tombstoned keys are skipped unless an entry names them explicitly after a
`reuse_key` release. A new key gets a Picture Mode GUI: the stock GUI of its
code when the code is a menu code, otherwise the next free GUI byte (which adds
a validator entry).

A base clone keeps the stock handler of its key. Variant-III keys already
dispatch to the generic handler `0x60384ec7`, which is the base-filter design,
so a variant-III base clone needs **no dispatch range patch**. Only a custom
`chain` (a chain the roster installs, rather than the stock base chain) needs a
dispatch entry, and only then does a variant-III or above-`0x7c` key need the
range-check patch.

## 5. Independence model

Every resolved filter exposes **claims** on mutable per-filter state:

| Claim | Value |
|---|---|
| `table:<stage>` | `stock:<address>` when the roster references a stock table, or a raw/preset clone value |
| `setting:<id>` | the setting id |
| `name` | the display name |
| `icon` | the id of newly allocated icon data (stock icon reuse is not claimed) |
| `gradation` | the per-filter Gradation group |

**Chain handlers are not claimed.** They are stateless code: two filters may
share the generic handler `0x60384ec7` (or any other handler) safely, because
only the per-filter state - tables, settings, Gradation, name/icon - differs.
Rosters that request the same chain share one handler identity
(`chain:<digest>`); a roster that requests no chain inherits the stock handler
of its key, which for variant-III keys is the generic handler.

Two entries conflict when they claim the same resource **with the same value**.
The conflict is an error unless both declare `allow_shared` for that resource
and the declared values are identical. Different values are not sharing (each
gets its own table), except that a declared-but-different pair is reported as
`shared_values_differ`.

```json
{
  "id": "user_trix_400",
  "action": "create",
  "name": "Tri-X 400",
  "params": {"curve": "stock:0x6050cfa2"},
  "independence": "allow_shared",
  "shared": [{"resource": "table:curve", "value": "stock:0x6050cfa2"}]
}
```

`shared` resources may be written as `table:curve`, `curve`, `name`,
`setting:0x414`, `icon` or `gradation` (`handler` is accepted for compatibility
but has no effect, since handlers are shareable). The tool compares against the
value it computed, so a declaration cannot silently allow a different table.

Two extra audits go beyond pairwise roster claims:

* **Stock table users.** If an entry references a stock table that a stock
  filter still in the menu uses, the plan reports `stock_table_shared` (error,
  or warning when the entry declares `allow_shared`). This is the "clone not
  proven" blocker.
* **Setting aliasing.** Reusing a stock setting id is reported as
  `setting_aliases_stock`: the toggle is shared with that filter family unless
  the setting is cloned.

Stock icon reuse is deliberate zero-byte sharing. Newly allocated icon data is
exclusive (two filters may not own the same new icon without `allow_shared`).
Duplicate display names and identical name+icon identities are reported as
warnings even when they have distinct SIDs.

## 6. The PLAN

`plan` emits `art-roster-plan`:

```json
{
  "format": 1,
  "kind": "art-roster-plan",
  "firmware": {"name": "...", "sha256": "..."},
  "roster": {"path": "...", "sha256": "..."},
  "summary": {"filters": 10, "menu_rows": 42, "created": 10, "removed": 0,
              "changed": 0, "replaced": 0, "new_handlers": 0,
              "new_gradation": 10, "language_bytes": 160},
  "menu": [{"id": "...", "slot": 32, "key": "0x01030064", "gui": 8,
            "pm_value": 2051, "scp_value": 196616, "origin": null}],
  "keys": {"allocated": [], "tombstoned": [], "unused_left": [],
           "ownership": {}},
  "subsystems": {
    "name_lists": {"relocate_to": "0x612dcd17", "rebase_cond": true, "edits": []},
    "live_pm": {"edits": []},
    "main_pm": {"edits": []},
    "scp_icon_text": {"edits": []},
    "validator": {"edits": []},
    "settings": {"edits": []},
    "chain": {"edits": [], "placements": [], "module_counts": {}},
    "parameter_tables": {"edits": []},
    "language": {"edits": []},
    "icons": {"edits": []},
    "gradation": {"edits": []}
  },
  "budget": {"items": [], "over": [], "blocked": [], "unproven": []},
  "diagnostics": [{"severity": "error", "code": "...", "message": "...", "path": "..."}]
}
```

Subsystem edits are requirements, not bytes:

* **name_lists**: append/rewrite/tombstone the six 12-byte name records, with
  `cond` rebasing and relocation to the blob-B tail.
* **live_pm**: append/remove/edit the three 54-row Picture Mode copies and
  their descriptor counts.
* **main_pm**: append/remove rows, descriptor count and row base, selection-map
  entries, the `CMP 42` immediate at `0x60eca403`, and value/label edits.
* **scp_icon_text**: append/remove/edit both SCP icon lists, the SCP text list
  and the master/text counts.
* **validator**: new GUI bytes need a main entry, an alt entry and a `size`
  update.
* **settings**: new 16-byte map records (map relocated), the `CMP 37` bound at
  `0x60deb8b5`, property-map entries, block-2 name rows and colortone switch
  cases.
* **chain**: for a custom `chain` only - insert/edit the dispatch hash entry
  (simulating the probe path), or report `range_patch_required` for variant III
  / codes above `0x7c`, and list per-filter module counts. Base clones reuse the
  stock handler and produce no chain edits.
* **parameter_tables**: one allocation per new curve/colour/matrix/coefficient/
  register record, with byte sizes.
* **language**: new UTF-16 strings with SID and byte cost, or in-place rewrites.
* **icons**: stock reuse or new icon data.
* **gradation**: one per-filter group per create/replace, marked unproven.

## 7. Budget model

The budget is computed from the documented costs. Defaults can be overridden in
the roster's `budget` object (all optional):

| Item | Used | Capacity | Notes |
|---|---|---|---|
| `menu_rows` | final menu rows | 49 | 32 stock rows + 17 unused variants |
| `menu_entry_bytes` | `164 × created` | – | 13 records × 12 B + 8 B map |
| `blob_b_tail` | `0x1f2c` relocation base + `164 × created` + `16 × new settings` + `handler_stub_bytes × distinct custom chain handlers` + validator copies | `0x41c5` minus reserved | shared with every blob-B mod |
| `language_gap` | new name bytes | 74 | 37 UTF-16 units |
| `language_post_trailer` | name bytes after the gap | `0x162` | display **not proven** |
| `icons` | table copy `0xa1b8` once + `28 + pixels` per new icon | `0x15ab62` | block-1 icon area |
| `chain_slots` | dispatch entries for custom chains | 16 | 4 free secondary + 12 free primary; base clones need none |
| `dispatch_range_patch` | custom-chain keys outside the range checks | – | variant III / code > `0x7c` only |
| `chain_modules` | longest chain | unmeasured | A2.3 |
| `handler_clones` | distinct custom chain handlers | unproven | A1.8/A2.6 |
| `setting_records` | new settings | – | 16 B each |
| `setting_indices` | new settings | 0 | no free `0xf901`/`0xed61`/`0x44c1` index documented |
| `gradation_groups` | create + replace | 0 | per-filter Gradation storage does not exist |
| `validator_entries` | new GUI bytes | – | 64 B main + 4 B alt each |
| `parameter_table_bytes` | sum of allocated tables | – | curve 512, colour 12, matrix 18, coefficient 52, register 100 |

The 164-byte entry cost is the documented `13 × 12 + 8`: six name-list
records, three Live Control PM rows, one SCP text row, one main PM row, two SCP
icon rows and the selection-map pair. The `0x1f2c` tail base is the static copy
of all those lists (6 × 628 + 3 × 652 + 48 + 0x384 + 2 × 648 + 0xc alignment);
it is charged once when the plan needs any menu-list edit.

Statuses: `ok`, `warn` (>80 % or unproven area used), `over` (used > capacity),
`blocked` (capacity proven 0), `unproven` (capacity not measured), `info`
(report only).

### Worked example: 10 base clones

A roster of ten `create` entries (distinct names, reused stock icons, no chain
override - they are base clones - and a curve + colour A/B each) on stock 1.6:

| Item | Result |
|---|---|
| menu rows | 42 / 49 ok |
| blob-B tail | 9620 / 16837 B ok (relocation base 7980 + 1640 menu, no handler stubs) |
| language gap | 74 / 74 warn (gap full) |
| language post-trailer | 86 / 354 warn (display unproven) |
| chain slots | 0 / 16 ok |
| dispatch range patch | 0 |
| handler clones | 0 |
| chain modules | 0 (longest chain) |
| gradation groups | 10 / 0 **blocked** |
| parameter tables | 5360 B |

So ten base clones fit the byte budgets comfortably and need no dispatch work,
but the roster is not buildable yet: per-filter Gradation is mandatory and has
no storage, and the remaining names have to live in the post-trailer area whose
display is not proven. Adding the same custom chain to every entry would add
one shared handler clone (64 B) plus a dispatch entry per key (variant-III keys
need the range patch first).

## 8. What is validated, and what is not

Validated: JSON shape and field names, action rules, id/slot/key uniqueness,
target ordering, key/slot availability, parameter shapes, chain module syntax,
setting shapes, independence claims and declarations, stock table sharing,
budget arithmetic, dispatch probe placement for custom chains.

Not validated (no data or not implemented):

* raw parameter semantics (the tables are values, not a visual meaning),
* whether a chain of modules actually renders or is safe (module catalog has
  open semantics),
* language strings outside the Art name SIDs (the next SID after the Art names
  may already be used by another subsystem),
* block-2 setting-name rows and property indices (only counted),
* icon visual choice (reuse ids are not cross-checked visually),
* runtime limits (modules per chain, memory, heat),
* the actual byte patches: this tool emits no edits.

## 9. Current limits and next steps

Limits:

* 17 unused variants (48 Art filters); hidden codes and new codes need more work.
* 49 menu rows including ART BKT.
* 74-byte language gap, then the unproven post-trailer area; section growth is a
  relocation task.
* `0x41c5` bytes of blob-B tail shared by every mod.
* No free setting index, no per-filter Gradation storage.
* Custom-chain handler cloning, validator expansion and chain-table growth are
  unproven (base clones need none of them).

Next steps:

1. **Mutators** (B4): turn each subsystem edit into checked byte edits with
   stock-byte verification, one transaction per roster operation.
2. **Allocator proofs**: handler clone for custom chains (A1.8/A2.6),
   validator expansion (A5.10), PM/SCP count growth (A5.8/A5.9), selection map
   (A5.11), language relocation (A5.6), per-filter Gradation storage.
3. **Module catalog as data**: replace symbolic chain ids with a machine
   readable catalog so chain validation checks roles and costs.
4. **Preset library**: resolve `preset:<id>` to concrete curve/colour values.
5. **Emulator harness** (B0.3): apply a plan in OM-Emu, dump the menu/SCP rows,
   compare with the plan.
6. **Studio integration**: the roster JSON is the app's document format; the
   plan is the preview/diff model.

## 10. Selftest coverage

`--selftest` (35 checks) builds a synthetic atlas (no firmware) and checks:
stock roster counts (32 entries, 48 candidates, 17 unused), stock round-trip
with zero edits, schema rejection of a bad action and duplicate ids, auto key
allocation, identical chains sharing one handler clone, new-icon exclusivity,
explicit stock-key refusal, occupied-slot refusal, shared-table refusal and
`allow_shared` acceptance, slot reuse after remove, reorder density,
`change`-cannot-change-key, replace keeping its slot, forward-target refusal,
and the 10-filter base-clone budget (9620 B tail, no chain slot, no range patch,
no handler clone, language gap full, Gradation blocked, 7 unused variants left).
When `work/art_atlas.json` exists it repeats the stock round-trip and the
10-filter plan on the real stock graph.
