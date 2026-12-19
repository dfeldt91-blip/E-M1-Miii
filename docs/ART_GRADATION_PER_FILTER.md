# Per-ART-filter Gradation storage

Status: **tool built, checksum-valid firmware produced, selector, UI get/set and the
persistence mirror verified in OM-Emu (E139); no camera test, nothing flashed.** Firmware: stock
E-M1 Mark III 1.6 `OLY_E_139_1600_0000_0000.BIN`
(sha256 `4f9ea315…a09aac`). Tool:
`tools/patch_art_gradation_per_filter.py`.

Related: [ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md) (the storage
model and the required change), [ART_GRADATION_CONTROL.md](ART_GRADATION_CONTROL.md)
(the tone selector and the `art_gradation` patch),
[ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md) (the SCP Gradation
cell), [ART_SETTINGS.md](ART_SETTINGS.md), [ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md),
[ART_ROSTER.md](ART_ROSTER.md).

## Summary

* Requirement (owner): every ART filter has its own Gradation setting and Auto
  flag; no aliasing with another filter or another setting.
* This patch gives **9216 backing slots**, one per `(code, variant)` job key:
  `k = (code - 0x59) * 256 + variant`, code `0x59..0x7c`, variant `0..255`.
  The variant byte is a byte in the job key (`01 VV MM 00`,
  `ART_FILTER_MENU.md` §"Variant byte") and `patch_art_menu_add.py` accepts
  `1 <= variant <= 0xff`; the Picture Mode value `(gui << 8) | variant` and the
  SCP value `(variant << 16) | gui` both carry it, so 255 is the real cap.
  36 codes x 256 = 9216.
* Each slot is one `u16`: `{Auto << 8 | (Gradation list index + 1)}`, `0` = unset
  (Normal). Two adjacent slots never share a value cell, so two filters (or two
  variants, or a filter and its Auto flag) can never alias.
* The group is mirrored into the camera's 1 MiB settings state block
  (`0x62be0000`), which the firmware restores from flash at boot and saves at
  power-off, so the values survive a power cycle (§7).
* The tone selector `0x603df05c` is hooked at `0x603df14e` with **one merged
  stub**: it resolves the slot from the job key `d1 = 0x01VV00MM`, loads the
  packed value, converts it to the stock Gradation value, then runs
  `art_gradation`'s extended-curve mapping unchanged. The existing
  `art_gradation` stub is composed, not replaced.
* The Gradation UI get/set (`0x602ca6a5` / `0x602ca6c1`) is redirected for
  setting `0x69` (`MODE_TONE`) and `0x9f` (`MODE_TONE_REV`) while an ART filter
  is active. The redirect follows the last ART job key the tone selector saw
  (`KEYCELL`); without a selector run in ART mode it is inactive (§5.3).
* Verified in OM-Emu: two ART keys (including high variants IV/V) resolve to
  different slots and different curves; extended curves still map; a standard
  picture mode is unchanged.
  Not verified: persistence across a power cycle (the E139 port has no NVRAM).

## 1. What is stored, and where

### 1.1 Identity and slot index

The only place the firmware carries the full filter identity is the job key
`0x01VV00MM` (`ART_FILTER_MENU.md`): `MM` is the picture-mode code and `VV` the
variant byte. That key is in `d1` at the tone-selector hook, so the hook is the
keying point (`ART_GRADATION_STORAGE.md` §6 recommends exactly this).

```text
slot(code, variant) = (code - 0x59) * 256 + variant    code 0x59..0x7c, variant 0..255
```

Codes `0x64..0x6d` and `0x77..0x7c` are the 16 stock ART families; `0x6e..0x76`
are hidden codes inside the stock ART range check (100..124); `0x59..0x63` are
hidden codes outside it. Variant values 0..3 are the stock ones (III = 3);
`patch_art_menu_add.py` can create further variants of a stock family (Pop Art
IV/V = 4/5), so the full byte is covered. Keys with `MM` outside `0x59..0x7c`
fall back to the shared stock slot `0x8eb9/0`.

### 1.2 Packed value

One `u16` per slot:

| Bits | Meaning |
|---:|---|
| 0-7 | index + 1 into the live Gradation option list (the SID `0x69` validator main list, extended by `art_gradation`); `0` = unset |
| 8 | Auto flag (same role as `0x9f` / `0x9961/0`) |

An unset slot (`0`) decodes as index 1 = Normal (the stock `setting:0x69`
start value), so a blank persistence area behaves like the stock default. The selector turns the packed word into the value the stock selector
expects: Auto -> `2`, otherwise `list[index]` (the entry's `i32` raw value,
`-1` = Low Key, `1` = High Key, `0` = Normal). Reading the list means the
extended values `art_gradation` adds are available without a second table.

### 1.3 Backing group layout and ownership

The live group lives in the blob-B tail, which is free
(`0x…dcd17..0x612f1000` in stock); the persistent mirror is in the settings
state block (§7). This mod owns **`0x612ec000-0x612f1000`**:

| Address | Size | Owner / content |
|---:|---:|---|
| `0x612ec000` | 4 | `KEYCELL`: last ART job key seen by the selector (`0` = no ART filter) |
| `0x612ec004` | 4 | reserved |
| `0x612ec008` | 2 | `CELL_END`: block data end the mirror was resolved from |
| `0x612ec00a` | 2 | reserved |
| `0x612ec00c` | 4 | `CELL_BASE`: resolved mirror base (`0` = none) |
| `0x612ec010` | 18432 | `TABLE`: 9216 × `u16` packed Gradation, slot `k` at `+2k` |
| `0x612f0810` | 0xf0 | free |
| `0x612f0900` | 172 | Gradation **get** stub (`--stubs-main`: `0x600df000`) |
| `0x612f0a00` | 209 | Gradation **set** stub (`--stubs-main`: `0x600df100`) |
| `0x612f0b00` | 253 | merged tone-selector stub |
| `0x612f0bfd` | … | free to `0x612f1000` |
| `0x62be0000 + data_end` | 18436 | persistent mirror (§7): magic `GRAP` + 9216 u16 |

Other owners in the same neighbourhood, for reference: `art_gradation` owns
`0x600dc000-0x600df000` (main), the panorama mod `0x600d3000-0x600d77d1`
(main), `art_gradation_scp` allocates from `0x612e0000` (blob-B tail). The
tool refuses unless its whole area is `0xff` after the `art_gradation` base
patch is applied.

### 1.4 Why an owned RAM group instead of property-map SID entries

`ART_GRADATION_STORAGE.md` §6 sketches "new property word + N map entries +
validator records". The static evidence against doing that in this firmware:

* The SID→`{property, index}` map at `0x604e4d90` is **full**: all `0x754`
  entries (`0..0x753`) are non-zero, and the three other served ranges
  (`0xbb8..0xbd7`, `0x2710..0x277f`, `0x3a98..0x3bac`) are full too. A new SID
  needs the map relocated, both `CMP` bounds patched and all four maps
  understood.
* The per-SID value-pointer cache at `0xa262ac3c` and the flag array at
  `0xa262d0d4` are SID-indexed; nothing documents spare capacity past `0x753`.
* The property value store is a separate RAM pool (`0x623ca800`-based) built
  from its own schema table at `0x60098b80`, not from the SID map: a SID map
  entry alone does not create storage. Reading an unregistered property returns
  `0` (verified: `0x6005fa9c(0x8eb9, 0)` and `0x6005fa9c(0x8ec2, 0)` both return
  `0` before the store is populated). The schema parser is not fully mapped
  (records are `{u16 id, u16 count, u16 values[count], u16 0}` but the walk
  crosses a `0xff` sentinel and a second section).
* The E139 OM-Emu port has no NVRAM (`S-NVRAM's sites are not placed`), so a
  persistence design could not be verified here at all.

The backing group therefore uses a fixed, owned RAM region addressed by
property-like ids (`P_GRAD` is the group, index `k`) through the stubs, with
the property/settings integration documented as the remaining step
(§7). No stock SID, validator, name row or menu resource is consumed, so
nothing aliases a stock setting.

## 2. Code changes

### 2.1 Tone selector, merged with `art_gradation`

Site `0x603df14e`, stock `fa 40 05 07 10`
(`MOVBU (1797,a0),d0; EXTB d0`), replaced by a 5-byte `JMP 0x612f0b00`.
The tool first runs `tools/patch_art_gradation.py`'s `patch()` on the stock
main block (default options: the 19 designed curves + Custom1/2), finds the
stub it installed (`SITE + jmp displacement`), extracts its curve-table
address from the `MOV tab,a0` immediate, and installs the merged stub instead.

Merged stub (`0x612f0b00`, 253 B; addresses from the final build):

```text
612f0b00  ADD -20,SP
612f0b03  MOV d1,(0,SP)
612f0b05  MOV d2,(4,SP)
612f0b07  MOV d3,(8,SP)
612f0b09  MOV a0,(12,SP)
612f0b0b  MOV a1,(16,SP)
612f0b0d  MOV d1,d2
612f0b0e  EXTBU d2
612f0b0f  MOV d2,d0
612f0b10  CMP 89,d0
612f0b12  BGE 0x612f0b17
612f0b14  JMP 0x612f0bc8
612f0b17  CMP 125,d0
612f0b19  BLT 0x612f0b1e
612f0b1b  JMP 0x612f0bc8
612f0b1e  MOV d1,d3
612f0b1f  ASR 16,d3
612f0b22  EXTBU d3
612f0b23  ADD -89,d2
612f0b25  ASL 8,d2
612f0b28  ADD d2,d3
612f0b29  MOV 0x612ec000,a2
612f0b2f  MOV d1,(a2)
612f0b30  MOV 0x62be0008,a2
612f0b36  MOVHU (a2),d0
612f0b38  MOV 0x612ec008,a2
612f0b3e  MOV (a2),d1
612f0b3f  CMP d0,d1
612f0b40  BEQ 0x612f0b93
612f0b42  CMP 0,d0
612f0b44  BEQ 0x612f0b93
612f0b46  MOV d0,(a2)
612f0b47  MOV d0,d1
612f0b48  ADD 0x144,d1
612f0b4c  ADD 15,d1
612f0b4e  ASR 4,d1
612f0b51  ASL 4,d1
612f0b54  MOV 0x62be0000,d0
612f0b5a  ADD d1,d0
612f0b5b  MOV d0,a2
612f0b5d  MOV 0x612ec00c,a1
612f0b63  MOV d0,(a1)
612f0b64  MOV (a2),d1
612f0b65  MOV 0x50415247,d0
612f0b6b  CMP d0,d1
612f0b6c  BEQ 0x612f0b7c
612f0b6e  MOV d1,d0
612f0b6f  CMP 0,d0
612f0b71  BNE 0x612f0b93
612f0b73  MOV 0x50415247,d0
612f0b79  MOV d0,(a2)
612f0b7a  BRA 0x612f0b93
612f0b7c  ADD 4,a2
612f0b7e  MOV 0x612ec010,a1
612f0b84  MOV 0x2400,d1
612f0b87  MOVHU (a2),d0
612f0b89  MOVHU d0,(a1)
612f0b8b  ADD 2,a2
612f0b8d  ADD 2,a1
612f0b8f  ADD -1,d1
612f0b91  BNE 0x612f0b87
612f0b93  MOV (0,SP),d1
612f0b95  MOV 0x612ec010,a2
612f0b9b  ADD d3,d3
612f0b9c  MOVHU (d3,a2),d3
612f0b9e  MOV d3,d2
612f0b9f  ASR 8,d2
612f0ba2  AND 1,d2
612f0ba5  BEQ 0x612f0bab
612f0ba7  MOV 2,d0
612f0ba9  BRA 0x612f0bd5
612f0bab  EXTBU d3
612f0bac  MOV d3,d0
612f0bad  CMP 0,d0
612f0baf  BNE 0x612f0bb5
612f0bb1  MOV 1,d3
612f0bb3  BRA 0x612f0bb7
612f0bb5  ADD -1,d3
612f0bb7  MOV 0x604da80c,a2
612f0bbd  MOV (4,a2),a2
612f0bc0  ASL 6,d3
612f0bc3  MOV (d3,a2),d0
612f0bc5  EXTB d0
612f0bc6  BRA 0x612f0bd5
612f0bc8  MOV 0x612ec000,a2
612f0bce  CLR d3
612f0bcf  MOV d3,(a2)
612f0bd0  MOVBU (1797,a0),d0
612f0bd4  EXTB d0
612f0bd5  MOV (16,SP),a1
612f0bd7  MOV (12,SP),a0
612f0bd9  MOV (8,SP),d3
612f0bdb  MOV (4,SP),d2
612f0bdd  MOV (0,SP),d1
612f0bdf  ADD 20,SP
612f0be2  CMP 3,d0
612f0be4  BLT 0x612f0bf8
612f0be6  CMP 24,d0
612f0be8  BGE 0x612f0bf8
612f0bea  ADD -3,d0
612f0bec  ASL2 d0
612f0bed  MOV 0x600dc6a4,a0
612f0bf3  MOV (d0,a0),a0
612f0bf5  RET
612f0bf8  JMP 0x603df153
```

`3 + N_EXT` is read from the composed image (`record+12 / record+14 - 4`), so
the merge follows whatever option set `art_gradation` installed. The extended
table `tab` is located from the composed stub, never assumed.

### 2.2 Gradation get

Site `0x602ca6a5`, stock `1c cd 4e 12 f0 14 df 00 04` (9 B), replaced by
`JMP 0x612f0900` + 4 NOPs. The stub (`0x612f0900`, 172 B):

* saves `d1,d2,d3,a0,a1,a2` and the SID;
* for SID `0x69`/`0x9f` with a valid `KEYCELL`, computes `k` and the replacement
  GUI value (`alt[index]` for `0x69` via the validator's alt list at
  `record+8`, the Auto bit for `0x9f`) into a frame slot;
* always runs the stock wrapper body `CALL 0x602cb8f4` with the stock frame
  `[d2,d3,a2,a3],20`, keeping its side effects, then replaces `d0` with the
  stored value when there is one. Nothing in the stock path is skipped.

### 2.3 Gradation set

Site `0x602ca6c1`, stock `82 1e 88 1d cd` (first 5 B of
`MOV d0,d2; EXTHU d2; MOV d2,d0; EXTHU d1; CALL 0x602cbc89`), replaced by
`JMP 0x612f0a00`. The stub (`0x612f0a00`, 221 B):

* redoes the four stock instructions;
* for SID `0x69`/`0x9f` with a valid key, updates only the matching field of the
  packed slot (value index from the GUI value via the alt list, or the Auto
  bit) and stores it back;
* writes the changed slot through to the persistence mirror (§7);
* then runs the stock set path `CALL 0x602cbc89` with frame
  `[d2,d3,a2,a3],20` and jumps to `0x602ca6ca`, so the shared slot, the UI
  refresh and the stock save notifications behave exactly as before.

The UI therefore edits the per-filter slot and the shared `0x69` slot together;
the shared slot is a mirror, never a source (the selector overrides it for ART
keys).

### 2.4 Register contract at the hook sites (hardware audit)

Stock, from `mn10300-elf-objdump` on `work/main_runtime.bin`:

```text
602ca6a5  exthu d0
602ca6a6  call 0x602cb8f4,[d2,d3,a2,a3],20
602ca6ab  ret [],4
602ca6c1  mov d0,d2
602ca6c2  exthu d2
602ca6c3  mov d2,d0
602ca6c4  exthu d1
602ca6c5  call 0x602cbc89,[d2,d3,a2,a3],20
602ca6ca  mov d0,d1
602ca6cb  mov d2,d0
602ca6cc  call 0x602dc6c4,[d2],8
602ca6d3  ret [d2],8
```

Deviations found in the first stubs and fixed:

* **SET continuation.** The stub restored `d1`/`d2` from the caller's saved
  registers before jumping to `0x602ca6ca`. The continuation needs
  `d2 = EXTHU(original d0 = SID)`, and the core call needs
  `d0 = SID`, `d1 = EXTHU(GUI value)`. It now rebuilds exactly the stock
  prologue state before the call.
* **GET early return.** The first stub returned the backing value without
  running the core at all (and its range-miss path passed `d0 = code byte`
  instead of the SID). Redesigned: the core always runs with `d0 = SID`, and
  only the returned `d0` is replaced. No stock side effect is skipped.

The call mask and stack argument (`[d2,d3,a2,a3],20`) match stock in both
stubs, `GET` still returns with `ret [],4`, and the SET continuation still
reaches `0x602ca6ca` with the stock register state.

## 3. Addresses

| What | Address | Notes |
|---|---:|---|
| Tone-selector stock read | `0x603df14e` | composes with `art_gradation` |
| `art_gradation` stub (composed) | `0x600dc700` | located from the site jump |
| `art_gradation` curve table | `0x600dc6a4` | located from `MOV tab,a0` |
| Gradation validator record | `0x604da80c` | main list `+4`, alt `+8`, size `+12`, elem `+14` |
| Gradation get wrapper | `0x602ca6a5` | → `0x602cb8f4` |
| Gradation set wrapper | `0x602ca6c1` | → `0x602cbc89`, `0x602dc6c4` |
| Backing group | `0x612ec000-0x612f1000` | blob-B tail, owned by this mod |
| Slot table | `0x612ec010` | 9216 × u16 |
| Last-key cell | `0x612ec000` | u32 |
| Get / set / selector stubs | `0x612f0900` / `0x612f0a00` / `0x612f0b00` | |

Runtime base `0x60021020`; blob B base `0x60c6c000`, header at main offset
`0xc4afe0`.

## 4. Building

```sh
cd /Users/daniel/E-M1-Miii
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_per_filter.py \
  ~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN /tmp/art_per_filter.BIN \
  --version 0x1715
```

`--version` sets the main block header/trailer version (BCD) as in the other
tools. The tool prints the slot count, the stub addresses and the blob-B
compressed sizes, and rebuilds every block checksum.

It refuses (exit 1, `refusing to patch: ...`) when:

* the input is not the official 1.6 file (size and full sha256),
* a block checksum is bad,
* the stock bytes at `0x603df14e`, `0x602ca6a5` or `0x602ca6c1` differ,
* `art_gradation`'s stub or curve table cannot be located,
* the owned area is not free, or the blob does not round-trip through
  `olycompress`.

## 5. Verification

### 5.1 Static

* Output `olyfw` block checksums: all OK (the tool re-unpacks its own output).
* Runtime-image diff against stock: the `art_gradation` base edits plus this
  mod's runs - `0x602ca6a5` (9 B), `0x602ca6c1` (5 B), `0x603df14e` (5 B),
  `0x612ec000` (8 B), `0x612ec010` (18432 B), `0x612f0900` (172 B),
  `0x612f0a00` (221 B), `0x612f0b00` (225 B).
* Every stub area byte is checked `0xff` before it is written; blob B is
  recompressed and decoded back.

### 5.2 OM-Emu (E139, `--nvram off`, stock run-time image + this pack)

Harness: write `01 VV MM 00` at `job+8` and the same key at `job+0x2c2c`,
`{contrast, gradation}` at `job+1796`, call `0x603df05c` with `a0=a1=job`
(job buffer in this mod's own free area), and read the returned `a0` (the
curve pointer) and `d0`. UI checks call `0x602ca6a5` (`d0` = setting) and
`0x602ca6c1` (`d0` = setting, `d1` = GUI value). Backing slots are read at
`0x612ec010 + 2k` (live) and `0x62bef004 + 2k` (mirror).

| Check | Expected | Result |
|---|---|---|
| mirror before any ART run | unclaimed | `0x62bef000 = 00000000` |
| Pop Art I `0x01010064` (slot 2817), blank slots | Normal -> own ART curve | `a0 = 0x6050b566`; magic now `47524150` |
| mirror slot 2817 = 5 (index 4), same key | extended curve `tab[0]` | `a0 = 0x600d9600` |
| UI get `0x69` while slot 2817 = 5 | `alt[4]` = 4 | `d0 = 4` |
| UI set `0x69` = 1 | slot 2817 = stored 2 | mirror `0x62bf0606 = 0002` |
| Soft Focus `0x01010065` (slot 3073), blank slot | Normal -> own ART curve | `a0 = 0x6050b306` |
| UI set `0x69` = 2 on Soft Focus | stored 3, live and mirror | `0x612ed812 = 0003`, `0x62bf0806 = 0003` |
| selector again, same key | High Key | `a0 = 0x6050af06` |
| Pop Art slot after the Soft Focus edits | unchanged | `0x62bf0606 = 0002` |
| Pop Art III `0x01036400` (slot 2819), mirror `0x62bf060a` = 5 | extended curve `tab[0]` | `a0 = 0x600d9600`; UI get `0x69` = 4 |
| Pop Art IV `0x01046400` (slot 2820), mirror `0x62bf060c` = 5 | extended curve `tab[0]` | `a0 = 0x600d9600` |
| Pop Art V `0x01056400` (slot 2821), mirror `0x62bf060e` = 6 | extended curve `tab[1]` | `a0 = 0x600d9800` |
| UI set `0x69` = 1 with Pop Art IV active | only slot 2820 changes | `0x62bf060c = 0002`, slot 2819 stays `0005` |
| Standard PM `0x0200001a`, Gradation Normal | stock | `a0 = 0x60508f06` (same as stock) |
| Standard PM, Gradation 3 | same as `art_gradation` alone | `a0 = 0x6050a306` (identical baseline run) |
| foreign mirror word `0xdeadbeef` | never touched or used | word and slot unchanged, RAM-only |
| UI get `0x69` with no ART key | stock value | `d0 = 1` |

The high-variant rows pre-seed the mirror before the first selector run, because
the mirror is loaded once per boot (`MIRROR_LOADED`); later changes go through
the UI set stub, which writes both copies.

Two ART keys read different slots and returned different curves, variants III,
IV and V included; changing one slot never changed the other; a standard
picture mode took the stock path (including the unchanged `art_gradation`
extended mapping). The mirror was claimed, loaded (pre-seeded mirror -> live
table -> curve), and written through.


### 5.3 Selector-first integration and the KEYCELL dependency

A combined per-filter + SCP lab walk (the SCP Gradation cell from
`ART_GRADATION_SCP_PATCH.md` plus this patch) opened the Gradation picker and
the dial moved setting `0x69` (1 -> 2), but the per-filter table at
`0x612ec068..` stayed `0100010001000100` (every u16 slot = 1). Cause: the tone
selector had not run for an ART key in that headless session (no live view), so
`KEYCELL` was `0` and the UI redirect was inactive.

Reproduction and the selector-first run in OM-Emu (E139, `--nvram off`,
current 9216-slot build, Pop Art I = slot 2817):

| Step | mirror slot 2817 (`0x62bf0606`) | `KEYCELL` |
|---|---:|---:|
| blank session | `0x0000` | `0` |
| UI set `0x69` = 2, **no selector run** | `0x0000` | `0` |
| selector, key `0x01010064` | `0x0000` | `0x01010064` |
| UI set `0x69` = 2 | **`0x0003`** | `0x01010064` |
| UI get `0x69` | returns `2` | |
| selector with standard PM key `0x0200001a` | unchanged | `0` |
| UI set `0x69` = 2 after that | `0x0003` (unchanged) | `0` |
| ART mode, key `0x01010068` (slot 3841), `ok` opens the ART select screen, UI set `0x69` = 2 | slot 3841 `0x612ede12 = 0x0003` | kept |

* **Redirect active:** no before any selector run; **yes** after a selector run
  for an ART key, and it stays active across opening the ART select screen; it
  is cleared when the selector next runs for a non-ART key.
* **Slot before/after:** `0x0000 -> 0x0003` (GUI 2); the write landed in the
  filter's own slot. The set stub also runs the stock path, so the shared slot
  keeps its stock behaviour; the per-filter slot is what the ART selector reads.
* **Dependency:** `KEYCELL` is written by the selector stub on every ART job
  key and cleared on every non-ART key. Live view (or any tone job) in ART mode
  supplies it continuously; a headless session that only opens the picker never
  runs the selector. A camera test should check that opening the SCP / ART
  settings / Gradation picker while an ART filter is active does not clear
  `KEYCELL`, that the dial edits the active filter's slot, that changing filter
  switches the edited slot, and that the value survives a power cycle
  (persistence is separate, §7).

### 5.4 What is not proven

1. **Persistence round trip.** The mirror is inside the settings state block
   that the firmware saves and restores (§7), but the E139 OM-Emu port has no
   NVRAM (`S-NVRAM` not placed), so the save/restore across a power cycle was
   not run. The camera test is in §7.
2. **The real SCP picker.** The combined SCP walk was run outside this tool's
   lab script (the finding in §5.3); this pass did not re-run it selector-first.
   The selector-first check here used a direct call of the UI set wrapper and
   the ART select screen.
3. **UI variant identity.** The UI stubs key on `KEYCELL`, the last job key the
   selector resolved. Live view runs the selector continuously, so it is the
   active filter; a user who changes the filter and edits Gradation before any
   tone job runs would edit the previous filter, and a non-ART tone job clears
   the redirect (§5.3). Playback/MySet paths are not traced.
4. **Hidden codes `0x59..0x63`.** Their slots exist, but the stock selector
   only reads `job+1797` for the ART range 100..124; a test with code `0x59`
   did not consume its slot. They would need the ART range check extended.
5. **Camera behaviour.** Nothing was flashed; the updater, the SCP drawing and
   the interaction with the ART look are untested on hardware.

### 5.5 Camera reboot report and fix

Report: with both UI hooks active the camera reboots when OK is pressed on the
ART Gradation SCP cell; stock UI hooks do not reboot; the per-filter selector
stub alone is stable on camera; `--no-persist` still reboots.

Ranked suspects:

1. **SET continuation register state** - a definite deviation (above), fixed.
   On the camera this feeds a wrong SID into `0x602dc6c4`; the lab direct call
   passed because the harness leaves sentinels (`d2 = 0x22222222`) where the
   SCP task has live state.
2. **GET range-miss path** - a definite deviation (above), fixed.
3. **Stack depth** - the GET stub keeps a 32 B frame across the stock 20 B call
   frame (52 B total). No lab evidence against it; the stock settings functions
   use frames of 0x1c-0x28 B or more, so it is ranked below 1-2.
4. **Stub location in the extreme blob-B tail** - the selector stub executes
   from the same tail on the camera and is stable, so this is ranked last.
   `--stubs-main` builds the UI stubs at `0x600df000`/`0x600df100`
   (main-block padding, outside `art_gradation` `0x600dc000-0x600df000` and the
   LV area `0x600d9000`) for a camera A/B.

Camera after the fix: no reboot (the register-contract fix holds), but the
per-filter values did not survive a power cycle with the fixed-offset mirror.
The mirror was therefore changed to the dynamic placement after the block's data
end (§7.2); `power:off` was traced to hit the block save once, so the block is
saved and the problem was the fixed offset / load-once flag, not the save.

Lab after the dynamic change (E139, block data end seeded to `0x2000`, base
`0x62be2150`): pre-seeded mirror slot 3073 = 5 -> selector loads live slot 3073
= 5 and returns `tab[0] = 0x600d9600`; `set 0x69 = 2` -> mirror slot 3073 = 3
and live slot = 3; `CELL_BASE = 0x62be2150`. With `data_end = 0` the selector
claims nothing (`CELL_BASE = 0`).

Camera test: flash the default build, press OK on the ART Gradation cell for
two different filters and change each value; if it still reboots, flash the
`--stubs-main` build and repeat. Then check persistence (§7.3).

Builds (block checksums verified by the tool):

| Build | sha256 |
|---|---|
| default (`--version 0x1715`) | `297e41a50784365c180d03f545899737e84988a0988ec4be18393dabcb192e84` |
| `--stubs-main` | `7ab9a19fecb87883a67f786c2a2b2905e4f090a24d090438be468af779031e9f` |
| `--no-persist` | `76cbdaf04262e878d11f5f5c786079053eb66afc80b19a5153e61400a502aaaa` |

## 6. Risks

* The get/set hooks replace the first bytes of widely used settings wrappers;
  the stock paths are re-run from the stubs, but a wrong frame/register
  contract would show first in the menus. The emulator boot and the direct
  calls pass.
* The selector stub runs per tone job. It calls no firmware function (only
  reads tables), so it cannot re-enter the settings layer.
* Blob-B tail ownership: another mod allocating in `0x612ec000-0x612f1000`
  would collide; the tool checks the area is `0xff` and the docs must keep the
  ownership table current.
* The persistence mirror's offset in the state block is not assigned by the
  settings registry; a setting serialized at the same offset would collide.
  The magic check backs off from foreign non-zero data, but a zero-valued
  foreign field could be claimed (§7.3).

## 7. Persistence

### 7.1 How the camera persists settings (static)

* The settings image lives in a 1 MiB state block at `0x62be0000-0x62ce0000`.
  At boot `0x614c7273` copies the block from its flash image (`0x4e920000`),
  checks the magic `0x00676f6c` at `+0` and a checksum at `+0x38` over
  `+0x40..+0xfffc0`, and clears the block if either fails. At power-off
  `0x60024b47` rebuilds the metadata and writes the whole block back.
* The per-setting registry at `0x61ea55e0` holds 12-byte entries
  `{u16 id, u8 flags, u8 core, u32 ?, u32 block offset}` (offset relative to
  `0x62be0044`); `0x60024969`/`0x60024a1b` mark a setting dirty through it and
  `0x60024c9b` walks it when the block is saved. The table is empty in every
  lab session (read after boot and after menu open/close), so its allocation
  source and the offsets it assigns cannot be read here.

### 7.2 What this patch implements

The mirror is placed **after the block's own data end**, not at a guessed offset.
The rebuild `0x60024ddf` records the allocation end in the `u16` at `0x62be0008`,
so:

```text
mirror base = align16(0x62be0000 + data_end + 0x144)
mirror      = u32 magic GRAP (0x50415247) + 9216 u16 slots, same encoding
```

* The selector reads `data_end`; when it differs from the cached value
  (`CELL_END`, `0x612ec008`) it recomputes the base (`CELL_BASE`,
  `0x612ec00c`) and, if the magic is present, copies the mirror into the live
  table. `data_end = 0` (no valid block yet) is ignored, so a late restore is
  followed: the next ART run sees the new data end and reloads.
* If the magic word is `0` the selector claims the area by writing the magic;
  any other value is left alone (the patch then works RAM-only).
* The Gradation set stub writes every change through to the mirror at
  `CELL_BASE + 4 + 2k`.

Why this survives: the block is written whole to flash at power-off (traced:
`trace:0x60024b47` hits once on `power:off`) and restored whole at boot
(`0x614c7273`). The serializer only writes registered fields, which end at
`data_end`; the mirror starts after it, so it cannot be clobbered by the current
registry. The previous fixed offset (`0x62bef000`) could collide with a
registered field, and the once-per-boot load flag could miss a late restore;
both are gone.

### 7.3 Camera test (required)

1. Select Pop Art I, set Gradation to High Key (and Auto on); select Soft Focus,
   set it to Low Key; leave a third filter (e.g. Pin Hole I) at Normal.
2. Power off (wait for the save), power on.
3. Each filter must show its own Gradation (and Auto); the third must still be
   Normal.
4. If a value resets, the block offset or the save path is still wrong: with
   the dynamic base that would mean the restored `data_end` does not describe
   the allocation, or the block is rebuilt after our claim.

## 8. Files

* `tools/patch_art_gradation_per_filter.py` - the patch tool.
* `docs/ART_GRADATION_PER_FILTER.md` - this document.
