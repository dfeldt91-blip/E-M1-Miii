# i-Finish SCP label fingerprint build (version `0x1d00` / displayed `1.D`)

This is a **label-only diagnostic**, not a conversion build. It does not try to
fix i-Finish. Its only purpose is to find which language string IDs are behind
the cells displayed in the i-Finish SCP.

If the camera shows a marker such as `S0100`, that means the cell is using
English language string ID `0x0100`. This tells us which setting/string path is
actually live instead of guessing from static tables.

## Status

**Camera-tested: successful diagnostic.** The user restored official 1.6,
flashed this build, and reported the SCP labels below. This does not fix the
i-Finish conversion, but it proves which language string IDs are live for the
displayed i-Finish cells. Do not flash again unless explicitly requested.
Restore official 1.6 before any further work.

```text
input   OLY_E_139_1600_0000_0000.BIN
sha256  4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac

output  E1399999_IFinishFingerprint.BIN
sha256  be1b0c8f7d0e78709bc64138c0be0b4b0be926ed3074d5f1100c8d58673340c6
version 0x1d00 (camera should display 1.D)
```

## What changed

Builder: `tools/patch_ifinish_fingerprint.py`

Only block 1 English UI strings and the main block version field changed:

| String ID | Stock text | Marker |
|---:|---|---|
| `0x005b` | `Contrast` | `S005B` |
| `0x0100` | `Sharpness` | `S0100` |
| `0x00e3` | `Saturation` | `S00E3` |
| `0x0236` | `Saturation` | `S0236` |
| `0x0266` | `Effect` | `S0266` |
| `0x0247` | `@A033@Dramatic Tone` | `@A033@S0247` |
| `0x0248` | `Gradation` | `S0248` |
| `0x0249` | `Color Filter` | `S0249` |
| `0x02f8` | `Filter Type` | `S02F8` |
| `0x024a` | `Monochrome Color` | `S024A` |
| `0x003e` | `Dramatic Tone` | `S003E` |
| `0x008c` | `Gradation High Key` | `S008C` |
| `0x008d` | `Gradation Low Key` | `S008D` |
| `0x008e` | `Gradation Normal` | `S008E` |

Icon prefix codes are preserved where present.

Deliberately **not changed**:

* setting IDs;
* validators;
* SCP lists or selectors;
* custom-setting pointers;
* Picture Mode menus;
* Art Filter chains, curves or dispatch;
* blocks 2–5.

## Verification performed

```sh
python3 tools/patch_ifinish_fingerprint.py \
  OLY_E_139_1600_0000_0000.BIN E1399999_IFinishFingerprint.BIN \
  --version 0x1d00 --report
python3 tools/olyfw.py info E1399999_IFinishFingerprint.BIN
python3 tools/olyfw.py verify E1399999_IFinishFingerprint.BIN
```

Results:

* All six block checksums are `OK`.
* `olyfw.py verify` rebuilds a byte-identical file.
* An independent rebuild has the same SHA-256 `be1b0c…3340c6`.
* Block 0 plain data is byte-identical to stock; only the version head/tail
  fields changed.
* Block 1 differs only in the 14 marker strings and the block checksum tail.
* Blocks 2–5 are byte-identical to stock.
* All 14 markers round-trip from the rebuilt language section.

## Camera result

The user restored official 1.6, flashed this `1.D` build, and reported the
labels shown in the **i-Finish** SCP:

| Displayed cell | Marker |
|---|---|
| Sharpness | `S0100` |
| Contrast | `S005B` |
| Saturation | `S00E3` |
| Gradation/Tone | `S0248` |
| I-enhance effect strength | `S0266` |

Gradation option values reported:

* Auto -> `Shadow Adj` (this text was **not** one of the marked strings; stock
  English string ID `0x00ff` is `Shadow Adj`);
* Normal -> `S008E`;
* High -> `S008C`;
* Low -> `S008D`.

The I-enhance effect options (Low / Standard / High) were unchanged from stock,
which is expected because those value strings were not marked by this build.

For stock **Monotone**, the user reported that Contrast, Sharpness and Gradation
use the same markers (`S005B`, `S0100`, `S0248`), with the remaining two cells
as:

* color tone -> `S0249`;
* color filter -> `S024A`.

These are exactly the label IDs in the stock Monotone SCP descriptor group.
The static English table names them `Color Filter` (`0x249`) and
`Monochrome Color` (`0x24a`); the camera-facing wording is recorded verbatim
above.

## What this proves

**PROVEN:**

* The build changes only version metadata and English string data.
* No firmware logic or setting path is modified.
* The output is checksum-safe and deterministic.
* The live i-Finish SCP cells use string IDs `0x0100`, `0x005b`, `0x00e3`,
  `0x0248` and `0x0266`.
* The live stock Monotone SCP cells use `0x005b`, `0x0100`, `0x0249`, `0x024a`
  and `0x0248`.
* These IDs match the per-cell descriptor records at `0x611bb618`,
  `0x61270e44` and `0x6127f530` (and their stock Monotone counterparts at
  `0x611bb90c`, `0x61271138` and `0x6127f824`).

**CAMERA-DISPROVED:**

* Replacing the i-Finish descriptor group with the stock Monotone group in
  [IFINISH_FULL_MONO_V3.md](IFINISH_FULL_MONO_V3.md) changed the labels but did
  not replace the live SCP cells. The descriptor groups are therefore proven as
  label sources only, not as the live cell-list source.
