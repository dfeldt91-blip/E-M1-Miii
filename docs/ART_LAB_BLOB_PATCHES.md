# Running blob-B (GUI) edits in the OM-Emu lab

Question: how to boot E139 firmware whose blob B (the GUI blob, runtime base `0x60c6c000`) is
changed, in the OM-Emu lab (`~/om-emu/emu`), without the `PatchHooked` refusal:

```text
NavError: S-CAMAPP CA_MAIN: lab hook S-LOG reached at 0x60ed16e5 (disasm 0x50eb06c5),
on bytes the patch overlay changed (body 0x00eb06ac+76): the lab's stand-in would run
in place of the patched code
```

**Supported: yes, with a different carrier for the same edits.** The lab applies E-M1 III Mod
Builder pack (`mods.json`) block-0 edits to the *expanded run-time image*, so the changed ranges
it audits are the edit sites, not the whole recompressed container. With the mod's `generator`
field removed, `art_gradation` boots and its SCP menus run. Plain `--patch` JSON and `--main`
cannot carry a decompressed-blob edit without recompression, and there is no option that disables
the hook rule.

## Working command

The pack must carry the mod's `edits` and no `generator` (the lab refuses a generated mod even
when it has edits, `src/fw/patch.mjs:225`). The generator only fills the optional Custom1/Custom2
curve slots; with empty options it writes nothing (`tools/modcore.py`, `_user_curves`).

```sh
cd /Users/daniel/om-emu

# A one-mod pack from the E-M1-Miii builder pack, with the generator field dropped.
python3 - <<'PY'
import json
d = json.load(open('/Users/daniel/E-M1-Miii/builder/mods.json'))
m = next(x for x in d['mods'] if x['id'] == 'art_gradation')
m.pop('generator', None)
json.dump({'format': 1, 'firmware': d['firmware'], 'mods': [m]}, open('/tmp/art_pack.json', 'w'))
PY

# Boot it.
node emu/bin/session.mjs --model E139 --patch /tmp/art_pack.json#art_gradation wait:1500
```

`FILE#id` is split only when the literal path with `#` does not exist
(`checks/lib/env.mjs:43`), so quote the argument. Every tool that takes `--patch` parses the
`#` form, but `bin/debug.mjs` loads the main code block alone, so a pack with block-1 edits (as
this one has) is refused there.

A GUI path that exercises the SCP Gradation lists (the same session used below):

```sh
node emu/bin/session.mjs --model E139 --patch /tmp/art_pack.json#art_gradation \
  'wait:1500 break:0x60e0751d ok right resume right resume right resume break:off \
   sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 sub_dial:-1 \
   wait:300 setting:0x6f read:0x603df14e:5 read:0x600d9600:16'
```

Observed with the pack: `setting:0x6f` = 8, `read:0x603df14e:5` = `dcb2d5cfff` (the mod's stub
jump), `read:0x600d9600:16` = `e100e300e500e700ea00ec00ee00f000` (the first curve), and the
summary's `patch_audit.hooks` is `[]`. The boot, MENU open and the nine-dial-step SCP walk all
passed.

## Why the .BIN / `--main` route fails

`--main FILE` takes a whole patched main block (or `.BIN`) and turns every run of differing
*stored* bytes into a patch (`src/fw/patch.mjs mainFilePatches` -> `mainPatches` -> `runsOf`).
Recompressing blob B changes its compressed bytes throughout the container. Reproduced here by
building the same mod with `tools/patch_art_gradation.py` (to a temp dir, nothing flashed) and
running it as a container:

```text
session.mjs: patched firmware: 10846 patches (370221 bytes changed) ...
NavError: S-CAMAPP CA_MAIN: lab hook S-LOG reached at 0x60ed16e5 (disasm 0x50eb06c5),
on bytes the patch overlay changed (body 0x00eb06ac+76): ...
```

The hook rule is `src/lab/patchaudit.mjs` `PatchRanges.refuseHook` (line 98): a lab hook reached
at a pc whose instruction overlaps a changed byte stops the session. It is unconditional except
for a hook's own pass-through flag.

## 1. The `--patch FILE` overlay format

- Plain patch JSON `{block, offset, old, new}`: `offset` is into the block's body **as unpacked,
  before `src/fw/expand.mjs`** (`emu/README.md` "Patch overlays", 1101-1109;
  `src/fw/patch.mjs:14`). Block 0 is the main code block and block 1 the resource block where it
  follows the main block. Block 1 edits work (within the part the lab reads), but a blob-B edit
  can only be expressed as the compressed bytes it must become: recompression, wide changed
  runs, hook refusal.
- `--main FILE` / a `.BIN`: runs of differing stored bytes, same result (above).
- `mods.json` packs are the exception: a block-0 edit is a run-time address in the image with the
  containers decoded in place (`src/fw/expand.mjs expandBlobs`; `emu/README.md` 1146-1166;
  `src/fw/patch.mjs:42-46`, `image: true` at line 235). `applyPatches` returns the image's
  changed offsets as `changed` (`src/fw/patch.mjs:397`), which is why the hook at
  `0x60ed16e5` is no longer "on patched bytes".
- Pack rules: `firmware.name` must be the model's `.BIN` name; `stock_sha256` is checked over the
  stock bytes under the edits in order (block 0's from the expanded image); a named mod's
  `requires` must be named too; main-block-as-stored patches and image patches cannot mix.

## 2. The "ported" hooks mechanism

No. `patch_audit.ported` is a **report**, not a control: it lists the model's ported addresses and
facts (`src/fw/ports.mjs` `PORTS`/`FACTS`) that lie on patched bytes, which the lab calls or reads
as patched (`emu/README.md` 1208-1212, "reported, not refused";
`src/lab/patchaudit.mjs auditTables`, 103-129). It cannot port, disable or exempt a hook.

Hooks are installed by `src/lab/hle.mjs` `hook`/`hook_rt` and the rule is checked at their entry
(`hle.mjs:305`). No tool has an option to remove a hook (`bin/session.mjs` usage lists none, and
neither do play/nav/debug/modelcheck). An E143 address the port cannot place becomes the
`UNMAPPED` sentinel and makes the hook *refuse at install* (`src/fw/model.mjs:25-50`,
`refuseUnmapped`), not skip it.

## 3. Tolerating patched bytes under a hook / comparing decompressed content

No supported option.

- The only exemption is a hook's own `pass` flag, a pass-through observer that reads, records and
  single-steps the instruction (`src/lab/hle.mjs:96-99`; `emu/README.md` 1199-1207). It is decided
  in `src/lab` code, not by a run option. S-LOG is not one: `src/lab/menu.mjs:362` installs it
  without `pass`.
- `--strict off` only controls the separate strict memory-access classes
  (`emu/README.md` "Strict mode", 1294; `src/lab/strict.mjs`). `--loaded off` only turns off the
  loaded-ranges mode. `--osd-errors report` only affects OSD refusals.
- The error text exists only in `src/lab/patchaudit.mjs` (`refuseHook`, line 98). Every host sets
  `patchRanges: fw.changed` whenever an overlay is given (`host/session.mjs:572`,
  `host/navcli.mjs:144`, `host/labworker.mjs:48`, `bin/modelcheck.mjs:235`), with no option to
  drop it.
- Comparing decompressed content happens only for the mods.json image edits, which is the route
  above.

## 4. Alternatives if the pack route cannot be used

- **Direct call of the fill routine.** `bin/session.mjs` and the debug API have a `call` op that
  runs firmware functions natively with registers and memory prepared (`emu/README.md` "The debug
  API", 1473-1475; `src/debug/call.mjs`). Call the per-picture-mode fill `0x60e07844` with a
  synthetic SCP object in scratch (`mem`, `regs` `a0`, `read`, `scratch`) on stock firmware: no
  blob-B patch, so no hook rule. `docs/ART_GRADATION_SCP.md` section 2 documents the object
  layout, the fill routine and working breakpoint sessions. This validates the routine's answer
  to the object, not the menu drawing.
- **Text capture on stock as a baseline.** `bin/nav.mjs` puts every step's texts in its
  `session.json`, and `host/session.mjs` is the supported scripting API for reading the drawn
  text (`docs/ART_UI_CAPTURE.md` sections 2-3). Compare the stock Gradation list with the pack
  run's.
- **Breakpoint comparison.** Break at the fill return `0x60e07805` or the row decoder
  `0x60e08efa` in a stock run and in the pack run, and compare the SCP object / decoded rows
  (`docs/ART_GRADATION_SCP.md` section 7, `docs/ART_UI_CAPTURE.md`).

## Evidence

Commands run for this note, all against the stock E139 block in `~/om-emu/fw` (nothing flashed,
no firmware on disk changed; temp files under the OS temp dir only):

1. `--main` of `art_gradation.BIN` (built by `tools/patch_art_gradation.py`):
   `10846 patches (370221 bytes changed)`, then the S-LOG `PatchHooked` error above.
2. `--patch mods_static.json#art_gradation` (the full builder pack, generator dropped):
   `81 patches (14303 bytes changed)`, `patch_audit: {"hooks":[],"ported":[],...}`, boot to
   `SS_COMMON/ID_ST_CA_REQ_DISP`, then `menu` to `SS_MENU/ID_ST_MENU`.
3. `--patch art_pack.json#art_gradation` (the one-mod pack from the command above): same
   81 patches / 14303 bytes, boot and SCP walk, `setting:0x6f` = 8, the stub and curve bytes
   read back, `patch_audit.hooks` empty.

Source references: `emu/README.md` 1041-1109 (patch overlays), 1146-1166 (mods.json packs),
1194-1212 (hook rule and `ported`), 1294 (strict mode), 1473-1475 (`call`), 1882
(`test_mods.mjs`), and `src/fw/patch.mjs`, `src/lab/patchaudit.mjs`, `src/lab/hle.mjs`,
`src/fw/model.mjs`, `checks/lib/env.mjs`.
