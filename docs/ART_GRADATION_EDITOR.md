# Narrow Gradation redirect in the ART direct-function editor

Status: **tool built, checksum-valid firmware produced, verified in OM-Emu
(E139); no camera test, nothing flashed.** Firmware: official E-M1 Mark III 1.6
`OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`). Runtime base
`0x60021020`; blob B `0x60c6c000`. Tool:
`tools/patch_art_gradation_editor.py`.

Related: [ART_GRADATION_PROP.md](ART_GRADATION_PROP.md) (the broad property hook
this replaces), [ART_GRADATION_PER_FILTER.md](ART_GRADATION_PER_FILTER.md) (the
per-filter table and selector), [ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md)
(the ART tone cell and its `0x69` editor record),
[ART_VARIANT_ID.md](ART_VARIANT_ID.md) (the variant identity used here),
[ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md),
[ART_TONE_SLOTS.md](ART_TONE_SLOTS.md).

## 1. Summary

* The broad hook at the scalar property getter/setter `0x6005fa9c` /
  `0x6005fb4d` runs in the capture path: in a lab capture it is hit 19,011
  times. The camera reboots on capture with it, exactly as reported.
* The ART Gradation picker's dial does **not** call the settings wrapper
  `0x602ca6c1`; it calls `0x602ca6ae` (`EXTHU d0; CALL 0x602cb975; RET 4`).
* This patch composes the ART SCP cell (`patch_art_gradation_scp`) and the
  per-filter storage/selector (`patch_art_gradation_per_filter`), and adds one
  hook at `0x602ca6ae` plus a stub in main-block padding. The stub writes the
  same per-filter slot and persistence mirror as the per-filter set stub, then
  runs the stock body, so the shared `0x8eb9/0x9961` value and every stock UI
  side effect still happen.
* The slot key no longer needs `KEYCELL`: the variant comes from the settings
  database (`0x9481` code, `0x44c1` subtype via a 25-byte index table), as
  measured in [ART_VARIANT_ID.md](ART_VARIANT_ID.md). The stub refreshes
  `KEYCELL` afterwards so the composed Gradation get at `0x602ca6a5`
  (UI-only) resolves the same slot.
* Nothing added by this patch is in the capture path: the same capture run has
  zero hits at `0x602ca6ae` and zero at the stub.

## 2. The editor call chain

### 2.1 From the SCP cell to the picker

Documented in ART_GRADATION_SCP_PATCH §5 and re-checked here:

```text
OK on the SCP cell
  0x60e7bf1d  CALL 0x60e7093d          ; display id of the cell at the cursor
  0x60e7bf24  MOVHU d0,(0x61ea0508)

  0x60e7ea81  MOV 18,d0                ; screen build after the handler
  0x60e7ea83  MOVHU (0x61ea0508),d1
  0x60e7ea89  CALL 0x60e7062d          ; kind-0x12 direct-function search

  0x60e7062d  search table 0x61243ed8 for d0 = 0x12
              entry 6 = {0x12, list 0x61240310, 227}
              search the 227 x 24 B records for d1 = display id
  0x60e7069e  CALL 0x60e7029d          ; on a hit, build the editor
```

`0x60e7029d` copies the 24-byte record into a new object and calls the
per-editor-class dispatcher:

```text
0x60e7039c  CALL 0x60e08e8b          ; d0 = record+12 (0x42), a0 = object
0x60e08e8b  scan 0x87 x {u32 id, u32 handler} at 0x611d7c10
            0x42 -> 0x60e10469
0x60e10469  build the in-place picker (0x60e10489):
            record+4 (0x1b) selects the picker descriptor in 0x611e5d30,
            option lists come from 0x611e5b50 (stride 0x14)
```

Measured at the `0x60e08e8b` stop while opening the ART Gradation editor:
`d0 = 0x42`, `a0 = 0x61b10130`, and the record's `0x17` field sits in the object
at `+4` (`read:0x61b10130:0x40` = `6003b161 17000000 …`). So `0x17` is not the
dispatch id; the picker is selected by the `0x42` field of the record.

### 2.2 The dial's value commit

One sub-dial step on the ART Gradation picker, with the `mdr` register (the
return address stored by each `CALL`) recorded at every stop:

```text
0x608a992a  CALL 0x608d606a         ; mdr at 0x608d606a = 0x608a9931
0x608d60a1  CALL 0x602ca6ae         ; mdr at 0x602ca6ae = 0x608d60a8
0x602ca6af  CALL 0x602cb975         ; mdr at 0x602cb975 = 0x602ca6b4
0x602cb8e4  CALL 0x602eef1b         ; mdr = 0x602cb8eb
0x602eef2a  CALL 0x602eef32         ; mdr = 0x602eef2f
0x602eef73  CALL 0x6005fb4d         ; mdr = 0x602eef7a
            d0=0x8eb9 d1=0 a0=0 a1=1 ; the real Gradation write
```

`0x602ca6ae` is the settings-layer wrapper the picker calls; `0x602ca6c1`
(ART_GRADATION_PROP's UI hook) is never reached in this session. `0x608d606a`
also has a second entry, the vtable trampoline `0x6080f300`
(`0x6080f30b CALLS (a1)`, method at vtable+16), so it is shared picker
machinery, not a Gradation-specific function.

### 2.3 The displayed value read

```text
0x608d57c1  CALL 0x602ca6a5         ; mdr at 0x602ca6a5 = 0x608d57c8
            d0 = 0x69, d1 = 0x28 at editor open; d1 = 0 after the dial
0x602ca6a6  CALL 0x602cb8f4
0x602efd7c  EXTHU d0; EXTHU d1; CALL 0x6005fa9c; RET 4
```

The read is a shared UI helper (`0x608d57a2`), not editor-specific.

## 3. What is live at the get/set

Neither the property get/set nor the SID wrappers carry the ART variant in a
register or on the stack (ART_VARIANT_ID §1, measured at the real `0x8eb9/0`
write). The synchronous source is the settings database:

* picture-mode code: byte of property `0x9481`,
* ART family: GUI -> family map `0x611d6a44`, joined with the `0x6f`
  validator lists (code -> GUI),
* subtype (1-based): property `0x44c1`, index from a 25-byte
  code -> index table, `0xff` = single-variant family,
* `0x44c1` descriptor slot `0xa26a6028` (key `0x44c1`, count 13).

`KEYCELL` is the job key the tone selector saw; it is stale after a filter
change until the next tone job and is not used as the identity here.

## 4. Options considered

### 4.1 Option 2 - bind the ART tone cell to a distinct setting id

The direct record's third field is the setting the picker edits. Rebinding it
was tested in the lab (minimal SCP patch, record at `0x612e0100 + 24*227`,
field +8 changed):

| record setting | dial result |
|---|---|
| `0x138` (MODE_TONE_NATURAL) | `setting:0x138` 1 -> 2, `0x69` unchanged |
| `0x414` (Pop Art I ONOFF) | `setting:0x414` 1 -> 0, `0x69` unchanged |
| `0x9f` (MODE_TONE_REV) | `setting:0x9f` 1 -> 0, `0x69` unchanged |

So the stock editor fully follows the record's setting id with **no code hook
at all** - the display and the dial both rebind. What is missing is a setting
whose property is a per-filter slot:

* the SID -> property map `0x604e4d90` is full (all `0x754` entries non-zero,
  bounds `CMP 0x753` at `0x602ef002`/`0x602ef24e`), so a new SID needs the map
  relocated;
* a SID map entry alone does not create storage: the property store is built
  from the schema at `0x60098b80`, which is not fully mapped
  (ART_GRADATION_PER_FILTER §1.4);
* every existing multi-index property that could hold a slot backs a live
  setting - `0x6be9` (six standard-PM tones), `0xf901`/`0xed61` (ART ONOFFs),
  `0x44c1` (family subtype / Art Effect). Binding the tone cell to one of them
  aliases that feature; the `0x138` row above literally changed Natural's
  Gradation. Pointing the SID at `0x8b54` (the per-SID staging array) or
  `0x8eb9` with another index does not make it per-filter either: the index is
  fixed by the map entry.

This is the "new property group + map entries + validators" design of
ART_GRADATION_STORAGE §6 / ART_GRADATION_PER_FILTER §5.2, which is not
implementable from the mapped data without a speculative schema change.
**Rejected for this patch.**

### 4.2 Option 3 - hook only the editor's call site

| Candidate | Scope | Problem |
|---|---|---|
| `0x608a992a` (commit call) | direct-function handler only | set side only; the display read has no counterpart here |
| `0x608d606a` (commit helper) | shared picker method (2 static callers + vtable) | not editor-unique |
| `0x608d57c1` (display get) | shared UI helper | not editor-unique |
| `0x602ca6ae` (settings wrapper) | shared UI wrapper, 6 static callers in blob A | not editor-unique, but **never in the capture path** |
| `0x602ca6a5` (settings wrapper) | shared UI wrapper | same; already hooked by the per-filter patch |

No site is both editor-unique and complete: the editor's internals are generic
picker framework code. The requirement that matters - nothing in the capture
path - is met by the settings-layer wrappers, which is where the existing
per-filter UI hooks already live and which have no lab capture hits. The chosen
write site is `0x602ca6ae`, the function the ART Gradation dial actually calls.

## 5. The patch

### 5.1 Composition

`tools/patch_art_gradation_editor.py` runs, on the stock input:

1. `patch_art_gradation_scp.patch` - ART tone cell, `0x69` direct record,
   Gradation SCP icons/text;
2. `patch_art_gradation_per_filter.patch` - `art_gradation` curves, the
   per-filter 9216-slot table at `0x612ec010`, `KEYCELL` at `0x612ec000`, the
   tone-selector stub, the UI get at `0x602ca6a5` and the UI set at
   `0x602ca6c1`;
3. this mod - hook `0x602ca6ae`, stub `0x600df800`, subtype table `0x600dfb00`.

The tool refuses if the input is not the official 1.6 file, a block checksum is
bad, the stock bytes at `0x602ca6ae` differ, or the stub/table areas are not
`0xff`.

### 5.2 Hook site

```text
0x602ca6ae  1c cd c6 12 e0 10 df 00 04   exthu d0
                                        call 0x602cb975,[d2,d3,a2],0x10
                                        ret [],4
            ->
0x602ca6ae  dc <disp32>                 jmp 0x600df800
0x602ca6b3  cb cb cb cb                 4 nop
```

Stub (321 bytes, main-block `0xff` padding `0x600df800`; the owner map of
ART_GRADATION_PROP §4 lists `0x600df000-0x600e0000` as free, and the per-filter
`--stubs-main` option uses only `0x600df000`/`0x600df100`):

* saves `d0,d1,d2,d3,a2`;
* if `d0` is not `0x69`/`0x9f`, restores and runs the stock body;
* resolves `code`, `variant`, `k` (§5.3), reads the packed slot, converts the
  GUI value (or the Auto bit) and stores the slot and the persistence mirror;
* writes `KEYCELL = 0x01000000 | variant<<16 | code`;
* restores and runs `EXTHU d0; CALL 0x602cb975,[d2,d3,a2],0x10; RET [],4`.

### 5.3 Variant identity and slot formula

```text
code    = u8[ u32[0xa26a8808+4] ]          ; 0x9481 descriptor slot (validated key/pointer)
if code not in 0x64..0x7c:                  stock (no redirect)
idx     = SUBIDX[code - 0x64]               ; 25-byte table at 0x600dfb00, 0xff = single
variant = 1
if idx != 0xff:                             ; 0x44c1 descriptor slot 0xa26a6028
    if u16[slot] == 0x44c1 and u32[slot+4] != 0 and idx < u16[slot+2]:
        variant = u8[ u32[slot+4] + idx ]
        if variant == 0: variant = 1
k       = (code - 0x59) * 256 + variant     ; 9216-slot per-filter table
slot    = u16[0x612ec010 + 2k]              ; { Auto<<8 | list index + 1 }, 0 = unset
```

`SUBIDX` (indexed `code-0x64`):

```text
code 64 65 66 67 68 69 6a 6b 6c 6d 6e 6f 70 71 72 73 74 75 76 77 78 79 7a 7b 7c
idx  01 ff 04 ff 02 03 09 05 ff 06 ff ff ff ff ff ff ff ff ff 07 08 0a 0b 0c ff
```

Every validation failure falls back to `variant = 1`, the camera's own value
for single-variant families and hidden codes. The stub makes no firmware call.

### 5.4 What changes in the final image (our own regions)

Diff against the same build without step 3:

| Address | Size |
|---|---:|
| `0x600df800` | 321 B stub |
| `0x600dfb00` | 25 B subtype table (`0xff` bytes shared with stock split the diff) |
| `0x602ca6ae` | 9 B hook |

## 6. Lab verification (OM-Emu E139, `--nvram off`, pack route)

Pack built from the tool output with `modcore.diff` of the runtime images and
`modcore.stock_digest` as `stock_sha256`, no generator
(ART_LAB_BLOB_PATCHES route). Route: SCP, sub-dial on the Picture Mode cell
`N` steps, `down down`, `ok`, one sub-dial step.

| Check | Expected | Result |
|---|---|---|
| boot with the pack | running | pass |
| 9 PM steps (Pop Art II), editor dial | slot 2818 `0 -> 3` | `0x612ed614 = 0300` |
| same run, `KEYCELL` written by the stub | `01 02 00 64` | `0x01020064` |
| same run, `setting:0x69` (get hook) | `2` | `2` |
| same run, shared `0x8eb9/0` after the dial | `1` (stock body ran) | `1` |
| 18 PM steps (Pin Hole III), editor dial | slot 4099 `0 -> 3` | `0x612ee016 = 0300`, `KEYCELL = 0x01030069` |
| mirror write (`CELL_BASE` poked to a magic area) | slot and mirror equal | `0x612ed614 = 0300`, mirror `0300` |
| capture (`s1`, 4 s), trace `0x6005fa9c`, `0x602ca6ae`, stub | getter many, wrappers none | 19,011 getter hits; 0 at `0x602ca6ae`; 0 at `0x600df800` |

The two executed variant paths are Pop Art II (2) and Pin Hole III (3); both
match ART_VARIANT_ID §4. The single-family fallback (`SUBIDX = 0xff -> 1`) was
not separately executed through this hook: on the SCP route the Soft Focus and
Light Tone tone cells did not land on the Gradation cell, so their dial never
reached the hook. That is a navigation limitation of the route, not of the
identity code; the fallback is the documented rule and the same code path the
two variant cases use.

## 7. What only the camera can confirm

1. That the reboot is gone on a Gradation change, on capture and on Picture
   Mode selection. The lab cannot reproduce the reboot; this patch removes the
   only hook that the lab shows in the capture path, but that is an argument,
   not a measurement on hardware.
2. That the `0x44c1` subtype always equals the job key's variant byte in every
   path (MySet, playback, USB, restore). ART_VARIANT_ID §7 lists this as
   inferred.
3. Persistence across a power cycle. The mirror is the per-filter patch's
   dynamic placement after the settings block data end; E139 has no NVRAM.
4. That the ART look with the selector and the picker's value agree on a real
   image.

## 8. Builds

| Build | sha256 |
|---|---|
| default (`0x1600`, lab-verified) | `d55095ee5608df45b0038da6f90eb573d53314b2328c7498a42c85e69546e7f9` |
| camera version (`--version 0x1715`) | `886c3f3e135bc972480ceb4090d9221f3ca548206b1a3b4b4f657c45a1719547` |

```sh
cd /Users/daniel/E-M1-Miii
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_editor.py \
  ~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN /tmp/art_gradation_editor.BIN
```

The default build is reproducible (two runs, same sha256); every block checksum
is checked by the tool on its output.

## 9. Files

* `tools/patch_art_gradation_editor.py` - the patch tool.
* `docs/ART_GRADATION_EDITOR.md` - this document.
