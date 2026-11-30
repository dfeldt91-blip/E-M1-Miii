# v10 residual trace and v11 map1 correction

Status: **static investigation only**. v11 was built and verified, but no
camera work was done and no flashing was performed. This document records why
the two v10 residuals are still open and which data-only correction was tried.

## 1. Corrected `map1` decode

The global `map1` table starts at runtime `0x61192600`. Records are
**[list_id, setting_id]** at `base + 8 * (setting_id - 1)`, not
`[setting_id, list_id]`.

Re-decoding the relevant records from stock 1.6 and v10:

| Setting | Role | Stock Monotone list | v10 i-Finish list | Result |
|---:|---|---:|---:|---|
| `0x7e` / `0x127` | Contrast | `0xf001` | `0xf852` | v10 keeps the i-Finish value; camera says Contrast works |
| `0x7f` / `0x128` | Sharpness | `0x7fff` | `0x7fff` | matches |
| `0x80` / `0x129` | Colour Filter | `0x7fff` | `0x7fff` | already matches |
| `0x81` / `0x12a` | Monochrome Color | `0x9403` | `0x9403` | already matches |
| `0x13b` / `0x136` | Gradation | `0xf830` | `0xf831` | near-match; camera says Gradation works |

**Proven v8/v10 defect:** `v8.patch_setting_defs` found a setting ID at an
even u32 and wrote the following odd u32. Because the record layout is
`[list_id, setting_id]`, that odd u32 belongs to the *next* setting. The
intended patches therefore landed one setting late:

| v10 address | v10 value | Setting actually changed | Intended setting |
|---|---:|---:|---:|
| `0x61192f38` | `0x7fff` | `0x128` | `0x127` |
| `0x61192f40` | `0x7fff` | `0x129` | `0x128` |
| `0x61192f48` | `0x9403` | `0x12a` | `0x129` |
| `0x61192f50` | `0x9404` | `0x12b` | `0x12a` |
| `0x61192fb0` | `0xf82d` | `0x137` | `0x136` |

The address table in `IFINISH_FULL_MONO_V8.md` and the `MAP1_ROWS` labels in
`tools/patch_ifinish_full_mono_v8.py` are shifted by one u32 for the same
reason. The camera result for v10 still stands; the label-to-address mapping
must not be reused as-is.

## 2. `defs2` records: correction to earlier note

Earlier notes in this file claimed that separate secondary (`count 8`)
`defs2` records were missing for the i-Finish IDs. That was **wrong**. The
`defs2` records are 24-byte records at 8-byte stride, so a window starting
8 bytes earlier produces a plausible-looking overlapping record. Those
windows are not independent tables.

Example stock bytes around `0x6119d7e8`:

```text
0x6119d7e8  00 00 00 00 08 00 00 00   # tail of previous record
0x6119d7f0  29 01 00 00 00 00 00 00   # defs2 setting 0x129
0x6119d7f8  01 00 00 00 31 00 00 00   # value 0x31
0x6119d800  00 00 00 00 08 00 00 00   # count 8 (shared with shifted window)
```

v8 patches the real 24-byte record at `0x6119d7f0`, changing the shared value
`0x31 -> 0x1b03` and count `8 -> 14`. The overlapping window at
`0x6119d7e8` changes as a side effect; it is not a separate record that was
left unpatched.

The real `defs2` copies in v10 are:

| v10 address | Setting | v10 value/count | Stock Monotone source |
|---|---:|---:|---|
| `0x6119d940` | `0x127` | `0x1b01` / 14 | `0x7e` |
| `0x6119d958` | `0x128` | `0x1b02` / 14 | `0x7f` |
| `0x6119d7f0` | `0x129` | `0x1b03` / 14 | `0x80` |
| `0x6119d808` | `0x12a` | `0x39` / 14 | `0x81` |
| `0x6119ca50` | `0x136` | `0x45e` / 8 | `0x13b` |

Therefore there is **no separate secondary `defs2` table to copy**, and no
free slot is needed for that route.

## 3. i-Finish strength cell

All three SCP descriptor groups containing the i-Finish ID order
`0x127, 0x128, 0x129, 0x136, 0x12a` were found and patched:

* `0x611bb620`
* `0x61270e4c`
* `0x6127f538`

The GUI-7 parameter descriptor at `0x611c1fc8` is also v4/v8/v10-patched from
`0x45` to `0x46`, selecting the stock Monotone parameter list. Yet the
strength/Effect cell still appears. Other `(enum 7, key 0x45)` records exist
at `0x60f2344c`, `0x610ca5b4` and `0x6124022c`, but their surrounding layouts
are different from `0x611c1fc4`; changing them is **INFERRED**, not proven,
and was deliberately excluded from v11.

## 4. v11 experiment

Because the `map1` off-by-one is proven, v11 keeps every v10 byte and changes
only four u32 values in the uncompressed GUI table:

| Address | v10 | v11 | Meaning |
|---|---:|---:|---|
| `0x61192f30` | `0xf852` | `0xf001` | `0x127` Contrast now uses stock Monotone list |
| `0x61192f50` | `0x9404` | `0xf869` | `0x12b` restored to stock |
| `0x61192fa8` | `0xf831` | `0xf830` | `0x136` Gradation now uses stock Monotone list |
| `0x61192fb0` | `0xf82d` | `0xf832` | `0x137` restored to stock |

v11 does **not** touch the validator compound, ALT list, stock Monotone
entry, `defs2`, SCP descriptors, parameter descriptor, menus, language block,
Art Filter chain, dispatch or code.

This is an experiment: the off-by-one correction is proven, but whether it
fixes the colour/filter or strength-cell residuals is **unproven until camera
testing**.

## PROVEN vs INFERRED

**PROVEN:**

* Record layouts and addresses quoted above.
* v10 `0x129` → `0x7fff` and `0x12a` → `0x9403`.
* The `map1` off-by-one in v8/v10.
* Real `defs2` copies for all five repurposed IDs.
* Only six uncompressed GUI bytes differ between v10 and v11.

**INFERRED:**

* That correcting the `map1` alignment improves the colour/filter cells.
* That the strength cell comes from another live GUI structure.
* That changing the other `(enum 7, key 0x45)` records would risk cross-talk.
