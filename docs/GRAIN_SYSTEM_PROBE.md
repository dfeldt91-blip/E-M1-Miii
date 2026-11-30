# Grain system / parameter probe (full)

Static reverse-engineering pass completed 2026-11-29. No firmware was built or
flashed for this probe. This document consolidates the existing Grainy Film
work with the new trace of the hidden Monochrome Creator **Granular** parameter.

Firmware base:

```text
OLY_E_139_1600_0000_0000.BIN
SHA-256 4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac
Runtime base 0x60021020
```

Evidence labels used below:

* **PROVEN** — exact ROM/data/disassembly path recovered.
* **CAMERA-PROVEN** — confirmed by a documented camera test.
* **INFERRED** — plausible hypothesis only; not a safe patch site.
* **NEGATIVE** — searched carefully; no supporting path found.

Plain block-0 file offsets are `runtime - 0x60021020`. Runtime addresses inside
the unpacked GUI blobs are labeled as blob A/B unpacked offsets instead.

---

## 1. Executive summary

There are **two distinct things called “grain”** in this firmware.

| System | What it is | Status |
|---|---|---|
| Hidden **Monochrome Creator Granular / Film Grain Effect** parameter | A setting/property value that reaches an imgpro parameter byte and generic request serialization | Static path **PROVEN**; camera-visible effect **UNPROVEN** |
| Art Filter **Grainy Film** chain | The rendered grain texture produced by Art Filter modules, curves, toning and ISP requests | Chain/strength dispatch **PROVEN**; downstream pixel kernel/Y-mask **NEGATIVE** |

Key conclusions:

1. **The hidden grain parameter is real.** Setting SID `0x3ce` maps to property
   `0xf769`, which fills snapshot byte `+26119`; the imgpro builder copies that
   byte to imgpro parameter `+5551` when the effective picture-mode type is
   `12` (Monochrome Creator). This is **PROVEN** statically.
2. **The hidden SCP “Film Grain Effect” cell is not the same proven path.**
   SCP record `0x3e` and property `0x8bf1` did not reach image code in the
   frame-switch tests. Do not treat that cell as an image toggle. **NEGATIVE**.
3. **Grain texture granularity follows the Art Filter chain, not the curve.**
   Camera test 1.741 showed Grainy II tone with Grainy I coarse grain when the
   carrier kept Grainy I’s chain. **CAMERA-PROVEN**.
4. **There is no proven numeric “grain strength” patch for Grainy Film.**
   The `job+0x15d4` signed strength byte belongs to the non-Grainy `0x80000`
   path, and no writer was found. **NEGATIVE** for a safe strength patch.
5. **Colour grain sites remain unsafe inference.** `0x1010`/`0x1060` flags look
   suspicious, but no Y-only kernel or channel mask was found. **INFERRED /
   NEGATIVE**.

---

## 2. System A — hidden Monochrome Creator Granular parameter

### 2.1 Names and resources

The hidden parameter appears under several names:

| Resource | Location | Value |
|---|---|---|
| English UI string IDs | block 1, file `0x24478a`–`0x244838` | `0xad4` “Film Grain Effect”; `0xad5` Off; `0xad6` Low; `0xad7` Medium; `0xad8` High |
| Art Filter names | block 1 English section | `0xa79` “Grainy Film@A050@”; `0xa7a` “Grainy Film@A051@” |
| Setting names | block 2, file `0x204c9c8`–`0x204ca64` | `MODE_MONOCHROME_CREATOR_GRANULAR` and `_SET1/_SET2/_SET3` |
| imgpro dump names | runtime `0x61623c37`, `0x61623c56`, `0x61623c75` | `ucMonochromeCreatorLevel`, `ucMonochromeCreatorGranular`, `chMonochromeCreatorShading` |
| logical mode name | runtime `0x6163be3b` | `mode_monochrome_creator_granular` |

`tools/gradation_curves.py` intentionally reuses string IDs `0xad4..0xad8` as
Gradation curve labels; their stock text is only verified before being
overwritten. Do not infer a visible stock grain menu from those strings alone.

### 2.2 SID → property → validator map

`PROP_MAP` is at runtime `0x604e4d90` (file `0x4c3d70`): each entry is
`{u16 property, u16 index}` indexed by setting ID. Validator records are at
`0x604da438` (file `0x4b9418`), stride `0x14`, 1375 entries.

| Meaning | SID | Property | Validator record / allowed values |
|---|---:|---:|---|
| Monochrome Creator Granular (base, hidden) | `0x3ce` | `0xf769`, idx 0 | none; not directly editable |
| Granular SET1 / SET2 / SET3 | `0x3cf` / `0x3d0` / `0x3d1` | `0xf779`, idx 0/1/2 | `0x604df190`/`0x604df1a4`/`0x604df1b8`, signed bytes `[0,1,2,3]` |
| Mono level (base, hidden) | `0x3d8` | `0xf7a9`, idx 0 | none |
| Mono level SET1/2/3 | `0x3d9`–`0x3db` | `0xf7b9`, idx 0/1/2 | `0x604df1cc`…`0x604df1f4`, signed `[0,1,2,3]` |
| Shading (base, hidden) | `0x3dc` | `0xf7c9`, idx 0 | none |
| Shading SET1/2/3 | `0x3dd`–`0x3df` | `0xf7d9`, idx 0/1/2 | `0x604df208`…`0x604df230`, signed `[-5..+5]` |
| Monochrome Creator select | `0x3c7` | `0xf731`, idx 0 | `0x604dec04`, u8 `[0,1,2,3]` |

The `0xf769` value range is therefore `0=Off`, `1=Low`, `2=Medium`, `3=High`,
matching the `0xad5..0xad8` label order. This mapping is **PROVEN** by the
validator and label order; camera response strength per value is untested.

### 2.3 Static path into image parameters — PROVEN

```text
setting SID 0x3ce
  -> PROP_MAP entry {0xf769, 0}
  -> 0x6005fa9c(0xf769)
  -> settings snapshot byte +26119 (0x6607)
  -> builder 0x60419171 tests effective picture mode at snapshot +26087
  -> if mode == 12 (Monochrome Creator):
       snapshot +26118 -> imgpro +5550  (mono level)
       snapshot +26119 -> imgpro +5551  (granular)
       snapshot +26120 -> imgpro +5552  (shading)
  -> dump code 0x615e05c2 reads imgpro +5551 and prints
     "ucMonochromeCreatorGranular" at 0x61623c56
  -> generic packer 0x603502f0 copies imgpro +5551 to request +2132
```

Exact addresses:

| Step | Runtime | File | Evidence |
|---|---:|---:|---|
| snapshot fill from property `0xf7a9` | `0x602c3363` | `0x002a2343` | writes snapshot `+26118` |
| snapshot fill from property `0xf769` | `0x602c3379` | `0x002a2359` | writes snapshot `+26119` |
| snapshot fill from property `0xf7c9` | `0x602c338f` | `0x002a236f` | writes snapshot `+26120` |
| snapshot fill in second copy | `0x6147cff1`–`0x6147d028` | `0x0145bfd1`–`0x0145c008` | same three properties |
| builder branch for mode 12 | `0x60419171` | `0x003f8151` | `CMP 12`; copies three bytes |
| grain byte copy | `0x60419183`–`0x60419191` | `0x003f8163`–`0x003f8171` | `+26119` → `+5551` |
| dump of `+5551` | `0x615e05c2` | `0x015bf5a2` | `MOVBU (5551,a0),d0` |
| pack to request `+2132` | `0x603502f0` | `0x0032f2d0` | `MOVBU d0,(2132,a0)` |

The inverse packer at `0x6034fe07` (file `0x0032ede7`) copies request
`+2104..` back to imgpro `+5520..`, confirming `+5550..+5552` is part of a
standard parameter packing area, not a Grainy-only scratch field. Scans of the
downstream readers of request `+2131..+2133` found only generic copy/serialize
moves (for example `0x606d87bd`); no arithmetic, mask or pixel loop consumes
the grain byte in a way that would prove an image effect. **NEGATIVE** for a
proven pixel-level grain consumer.

### 2.4 Hidden SCP cell `0x3e` and property `0x8bf1`

The GUI has a hidden SCP cell with record id `0x3e`:

* first SCP table base `0x611eeb9c`, row at `0x611ef048` (blob B unpacked offset
  `0x00583048`), id field `0x3e`, value lists `0x611eb29c` / `0x611eb2cc`,
  count `4`.
* both lists are four `Off/Low/Medium/High`-style entries.
* no code xref was found from image construction to this row.

`0x6005fa9c(0x8bf1)` fills snapshot `+26086` at `0x6147cf07`–`0x6147cf17`.
Frame-switch probes with this property did not reach image code. This matches
the earlier note in `ART_FILTER_MENU.md`: hidden Film Grain `0x3e` and property
`0x8bf1` are not usable image-code toggles. **NEGATIVE**.

This is separate from the `0xf769` path above: the SCP cell is a dead/UI-side
artifact; the Monochrome Creator Granular property is a real imgpro parameter.

### 2.5 Existing injection route — `patch_profile_menu.py --test4`

`tools/patch_profile_menu.py --test4` already swaps the hidden base mappings
with the editable SET1 mappings:

```text
0x3ce (prop 0xf769) <-> 0x3cf (prop 0xf779)   granular
0x3d8 (prop 0xf7a9) <-> 0x3d9 (prop 0xf7b9)   mono level
0x3dc (prop 0xf7c9) <-> 0x3dd (prop 0xf7d9)   shading
```

In Custom’s Monotone submenu it maps “Sharpness” to grain SET1 `0x3cf` and
“Contrast” to shading SET1 `0x3dd`; for i-Finish, “Contrast” maps to level SET1
`0x3d9`. The code remap is **PROVEN** statically. A camera test of `--test4`
with Mono Profile 1–3 is still the key open experiment: does changing this
byte visibly change rendered grain, or only serialized metadata?

### 2.6 System A verdict

* **PROVEN**: hidden granular setting → property `0xf769` → snapshot `+26119` →
  imgpro `+5551` → generic request `+2132`.
* **PROVEN**: validator range is `0..3`; labels are Off/Low/Medium/High.
* **NEGATIVE**: hidden SCP cell `0x3e` / property `0x8bf1` do not reach image code.
* **UNPROVEN**: whether any camera output visibly changes when `+5551` changes.

---

## 3. System B — Art Filter Grainy Film rendering

### 3.1 Identity and dispatch — PROVEN

| Item | Value |
|---|---|
| Art code | `0x68` |
| Grainy Film I key / SID / setting ID | `0x01010068` / `0xa79` / `0x418` |
| Grainy Film II key / SID / setting ID | `0x01020068` / `0xa7a` / `0x419` |
| Secondary chain hash | `0x6052dbb0` (file `0x0050cb90`) |
| Residual `1` and `0x10001` chain | `0x603845c1` (file `0x003635a1`) |
| Primary chain hash | `0x6052dab0` (file `0x0050ca90`) |
| Other grain primary chain | `0x6038497a` |
| Chain builder | `0x60384438` |
| Chain slots | `job+0x2ae8`, stride `12` |
| Chain consumer | `0x60381146` |
| Picture-mode key field | `job+0x2c2c` |

### 3.2 Curves and toning — PROVEN

| Item | Runtime | File | Stock / meaning |
|---|---:|---:|---|
| Curve table | `0x6053e22c` | `0x0051d20c` | 128 entries |
| Grainy I curve slot | `0x6053e528` | `0x0051d508` | `0x603df256` |
| Grainy II curve slot | `0x6053e588` | `0x0051d568` | `0x603df2ae` |
| Toning hash | `0x6053e67c` | `0x0051d65c` | 16 `{key-4, handler}` records |
| Grainy I/II toning slots | `0x6053e69c` / `0x6053e6a4` | `0x0051d67c` / `0x0051d684` | handler `0x603dfd4a` = always grey |
| Default colour handler | `0x603dfdc7` | `0x003beda7` | colour unless caller mono flag |
| No-toning handler | `0x603dfe11` | `0x003bedf1` | ignores mono flag |
| Photo pass compare | `0x603dfef3` / `0x603dfefb` | `0x003beed3` / `0x003beedb` | `0x1010068` / `0x1020068` |

`tools/patch_grainy_probe.py` (v0x1807) changes only the two curve handler words
at `0x6053e528` and `0x6053e588`, keeping the stock grain chain.

### 3.3 Grain modules — PROVEN handler contents

| Module | Runtime | File | Role |
|---|---:|---:|---|
| grain init A | `0x603839fd` | `0x003629dd` | keeps PRNG state (`job+0x2af0`, `job+0x2c30`) |
| grain init B | `0x60383a1f` | `0x003629ff` | clears PRNG; xorshift at `job+0x3788` |
| grain dispatcher | `0x60383c5b` | `0x00362c3b` | wrapper → `0x603985de` |
| type `0x305` grain wrapper | `0x60383d99` | `0x00362d79` | layer flags `0x1060` |
| grain layer setup | `0x60388169` | `0x00367149` | layer flags `0x1010`, variant I/II |
| grain continuation setup | `0x60388295` | `0x00367275` | layer flags `0x1010`, allocator `0x101` |
| grain finalizer | `0x603884e2` | `0x003674c2` | layer `0x302`/`0x1000` |
| secondary grain/key dispatcher | `0x60384353` | `0x00363333` | builds four slots, reads `job+0x2c2c` |

`0x603884e8` and `0x6038838b` also contain `0x1010`, but there it is an
allocator count, not a layer flag. Do not patch those for colour.

### 3.4 Strength path — PROVEN, but not proven to control Grainy

Flag `0x80000` in helper `0x60388c36` selects word1 handler `0x60388813`:

```asm
60388819  MOVSBU (0x15d4,a2),d0   ; signed strength byte
```

Behaviour:

* reads signed byte `job+0x15d4`, clamps to `-5..+5`;
* sign table `0x6052dc30` (file `0x0050cc10`) selects callback family;
* divisor table `0x604fb35e` (file `0x004da33e`) starts
  `928, 952, 976, 1000, 1024, 246, 258, …`;
* computes `d2 = 0x100000 / divisor`, `d3 = 0xc00` for active strengths;
* writes request `+1838/+1842/+1829` (mode 0) or `+656/+680/+661` (mode 3);
* strength `0` uses `0x60388856`, effectively no grain.

A full image scan found **no writer** at displacement `0x15d4`; the only proven
reader is this non-Grainy `0x80000` path. Do not patch the shared tables or
assume this byte tunes Grainy Film. **NEGATIVE** as a Grainy patch site.

### 3.5 Downstream path and negative result

The proven `job+16 == 0x2000` path is:

```text
Grainy key
  -> Add Effects 4
  -> job+16 = 0x2000
  -> 0x60388c36
  -> 0x6052dc30[4] = 0x603887bb
  -> request+0x214 = 16 words copied from job+14236
  -> request+1838 = 0x500
  -> 0x603e3f11: 0x500 + 0xfefd = 0x3fd
  -> 0x6053e98c[0x3fd] -> 0x603e3f70 -> category 13
  -> 0x603cf4a6
```

`0x603887bb` is a parameter-copy routine, not a pixel kernel. The `0x2000`
word0 handlers `0x60388169`, `0x60388295`, `0x60388384`, `0x603884e2` are setup,
continuation and cleanup functions. No Grainy-only channel mask or Y-only pixel
loop was found. These earlier colour-grain candidates are **INFERRED / UNSAFE**:

```text
0x603881dc  flags 0x1010 -> 0x1000
0x603882f8  flags 0x1010 -> 0x1000
0x60383e48  flags 0x1060 -> 0x1000
0x6038463d  module 0x60383c5b -> 0x60384434
```

Do not patch shared dispatcher/worker tables
(`0x6037d71e`, `0x6037d7f7`, `0x6037db33`, `0x60396713`, worker IDs
`0x1000`/`0x10b0`, pointer tables `0x604fb2f4`/`0x604fb2e4`/`0x604fb304`).

### 3.6 Camera evidence

* **1.731**: default colour toning handler gave colour live view but mono photos.
* **1.732**: photo-pass mono flag cleared; photos still mono.
* **1.733**: no toning plus skipped photo-pass call; photos still grey.
  Therefore the grain chain itself outputs luminance only. **CAMERA-PROVEN**.
* **1.741**: Grainy I carrier/chain with Grainy II curve gave Grainy II tone but
  Grainy I coarse grain. Curve and texture are separate. **CAMERA-PROVEN**.
* Chain substitution into other carriers caused restarts or failed saves.
  **CAMERA-PROVEN negative**.

---

## 4. Consolidated parameter inventory

| User-visible idea | Firmware object | Reaches image code? | Safe to patch? |
|---|---|---|---|
| Film Grain Effect Off/Low/Med/High | SCP cell `0x3e`, strings `0xad4..0xad8` | not proven; negative for cell | no |
| Monochrome Creator Granular | SID `0x3ce`, prop `0xf769`, imgpro `+5551` | yes, to parameter packing | mapping swap only as experiment |
| Grainy tone curve | curve slots `0x6053e528`/`0x6053e588` | yes | yes, single-handler swap, camera-proven safe |
| Grainy mono vs colour toning | hash `0x6053e67c` | yes | experimental; colour still mono |
| Grain texture granularity | chain `0x603845c1` / `0x6038497a`, modules | yes | chain substitution unsafe outside proven carrier |
| Numeric strength `-5..+5` | `job+0x15d4`, `0x60388813` | proven only for non-Grainy `0x80000` path | no proven writer; do not patch |
| Colour grain | flags `0x1010`/`0x1060` | no kernel/mask proven | no |

---

## 5. Recommended next experiments

1. Build `--test4` with Mono Profile 1–3 and camera-test whether `0xf769`
   values visibly change grain. This is the cleanest test of the hidden
   parameter.
2. Search the compressed blobs for a writer of `job+0x15d4` and derive its
   setting source; without that, the strength path is not tunable.
3. Decode category-13 register setup at `0x603cf4a6` to see whether the 16 words
   from `job+14236` are grain coefficients or generic layer parameters.
4. Map SCP `0x3e` label IDs to the exact setting record on this body; confirm
   whether any body exposes it as a real menu item.
5. If colour grain is still wanted, prove a downstream channel mask before
   patching `0x1010`/`0x1060`; current patches are guesswork.

---

## 6. Related documents

* `docs/GRAINY_MONO_CURVES.md` — curve-only v0x1807 probe.
* `docs/ART_FILTERS.md` — camera tests 1.731–1.733 and 1.741.
* `docs/ART_FILTER_CHAIN.md` — module/strength chain map.
* `docs/ART_FILTER_KERNELS.md` — downstream negative result.
* `docs/ART_FILTER_MENU.md` — SCP/setting data, hidden `0x3e` note.
* `docs/FINDINGS.md` — imgpro `+5550..+5552` discovery.
* `docs/MOD_IDEAS.md` — proposed Film Grain cell and colour-grain idea.

Most of these are untracked work product in the working tree; this probe adds
only `docs/GRAIN_SYSTEM_PROBE.md` and does not overwrite them.
