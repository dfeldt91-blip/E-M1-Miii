# Building the ART Gradation test firmware

`tools/build_art_test.py` assembles the flashable test file for the ART Gradation work from the
official E-M1 Mark III 1.6 firmware. It never flashes anything and never writes to the camera.

## Usage

```sh
# from the repository root; stock is ~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN
python3 tools/build_art_test.py --out work/E1399999_art_test.BIN
```

Options:

| Option | Meaning |
|---|---|
| `--out FILE` | output `.BIN` (required) |
| `--version V` | main-block version, BCD (default `0x1790` = 1.7.9.0) |
| `--mods ID[,ID...]` | mods from `builder/mods.json` (default `art_gradation`; `all` or `none` also work) |
| `--scp` / `--no-scp` | apply the ART SCP Gradation patch (default on) |
| `--extra TOOL` | run another patch tool on the result, repeatable, in the order given |
| `--lab` | write `<out>.lab.json` and run the ART SCP check in OM-Emu |
| `--no-stock-check` | the input is already patched: skip the official-1.6 sha256 check |
| `--stock FILE` | the official 1.6 file (default as above; `EM1III_STOCK` also works) |

An extra is a path or a tool name under `tools/` (`--extra patch_art_gradation_lv.py` or
`--extra patch_art_gradation_lv`). Each is run as `TOOL IN OUT` on the current result.
`MN10300_BIN` is passed through (defaulted to `~/toolchains/mn10300-elf/bin` when it exists).

### The final firmware

With the pieces available today (the extended Gradation curves + the SCP Gradation cell):

```sh
python3 tools/build_art_test.py --out work/E1399999_art_test.BIN
```

When the per-filter storage, live-view refresh and cell-display tools are ready, add them in
order:

```sh
python3 tools/build_art_test.py --out work/E1399999_art_test.BIN \
  --extra patch_art_gradation_per_filter.py \
  --extra patch_art_gradation_lv.py \
  --extra patch_art_gradation_cell.py
```

The output is `E1399999.BIN`-style card firmware: rename/copy it to the card updater's name only
when you are ready to flash.

## What the build does

1. Reads the stock file and checks its sha256 against `modcore.STOCK_SHA256`
   (`--no-stock-check` skips this one check).
2. Applies the selected `builder/mods.json` mods through `tools/modcore.py` (each mod's own
   stock-digest check still runs), with the version in the block-0 head/tail.
3. Applies `tools/patch_art_gradation_scp.py` to the main block: slot 22 of the SCP tone group
   becomes setting `0x69` (Gradation) for ART filters without their own slot-22 parameter, the
   stub is placed in the blob-B tail, and the direct-function list gets the `0x69` record so OK
   opens the Gradation editor.
4. Runs every `--extra` tool on the result.
5. Rebuilds the version and every block checksum, verifies size, checksums, model id, version,
   every mod edit and the SCP site/stub/list, then prints the sha256 and version.

## Verified in the lab (2026-12-17)

Nothing was flashed. The current test build (`art_gradation` + the SCP patch, version `0x1790`) is

```text
sha256 8d21cf07c9397b6cd3c619de7823d77d6db361fffccec715460e704f9d8782de
version 0x1790 (1.7.9.0)
```

(the lab run wrote it to `/tmp`; the hash does not depend on the output path).

`--lab` writes `<out>.lab.json`, a two-mod pack for OM-Emu: the `art_gradation` edits with the
generator dropped (the lab refuses generated mods) plus the SCP edits as `art_gradation_scp`
(derived with `modcore.diff` / `modcore.stock_digest`, as in
[ART_LAB_BLOB_PATCHES.md](ART_LAB_BLOB_PATCHES.md)). It then runs the section 7 sequence of
[ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md) on
`--patch <pack>#art_gradation,art_gradation_scp`:

| Check | Result |
|---|---|
| Boot with both mods | ok, `patch_audit.hooks: []` (`art_gradation` 81 edits, `art_gradation_scp` 4 edits) |
| ART filter reached from the SCP (Picture Mode cell, 9 sub-dial steps) | Pop Art |
| Tone group reached (`down down`) | ok |
| OK on the patched cell | opens `SS_MENU_LV/ID_ST_MENU_FUNC_DIRECT` (the Gradation editor) |
| `setting:0x69` before / after one sub-dial step | 1 -> 2 |
| `setting:0x138` (Natural Gradation) | 1 -> 1, untouched |
| property `0x8eb9/0` before / after | 0 -> 1 |

The text harness (`tools/art_ui_text.mjs`, same navigation on stock) also runs:
`summary ok: true`. It has no `--patch` option yet, so today it prints the stock baseline, not the
patched screen's texts.

`--no-scp`, `--version 0x1715`, `--mods none` and `--extra` were exercised too (the no-SCP build is
`0570d350…`).

## What remains

* `tools/patch_art_gradation_per_filter.py`, `patch_art_gradation_lv.py` and
  `patch_art_gradation_cell.py` do not exist yet; they plug in through `--extra`.
* Camera test: none of this was flashed. The updater's acceptance, the SCP drawing, the Gradation
  interaction with ART, persistence across a restart and the image path in ART are unproven on
  hardware (see [ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md) section 9).
* `tools/art_ui_text.mjs` needs a patch option to read the patched screen's texts instead of the
  stock baseline.
* The lab pack currently carries only `art_gradation` + `art_gradation_scp`; when extras change
  blob B too, extend the pack if their UI should be checked in the lab.
