# Per-ART-filter Gradation at the property layer

Status: **tool built, checksum-valid firmware produced, audited in OM-Emu
(E139, stock 1.6); no camera test, nothing flashed.** Firmware: stock E-M1 Mark
III 1.6 `OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`). Tool:
`tools/patch_art_gradation_prop.py`.

Related: [ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md),
[ART_GRADATION_PER_FILTER.md](ART_GRADATION_PER_FILTER.md) (the UI-wrapper
predecessor and the settings-block model),
[ART_GRADATION_CONTROL.md](ART_GRADATION_CONTROL.md) (the tone selector),
[ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md) (the SCP Gradation cell
used to drive the real dial), [ART_EMU_PICTURE_MODE.md](ART_EMU_PICTURE_MODE.md),
[ART_SETTINGS.md](ART_SETTINGS.md), [ART_MENU_RESOURCES.md](ART_MENU_RESOURCES.md).

## Summary

* Every ART filter shares one Gradation property (`0x8eb9/0`, Auto flag
  `0x9961/0`). This patch gives each ART filter identity its own slot by
  hooking the **scalar property getter `0x6005fa9c` and setter `0x6005fb4d`**.
  The stock settings UI, the snapshot builder and the tone selector keep
  running their own code.
* The redirect resolves the **current picture mode at access time** (property
  `0x9481`), with a readiness guard: the descriptor key (`0x9481`) and the data
  pointer are validated before use, and an unready table reads as a miss and
  behaves exactly stock. The filter variant comes from `KEYCELL`, the job key
  seen by the tone selector.
* Slot `k = (code - 0x59) * 32 + (variant & 31)`, packed
  `{Auto << 8 | list index + 1}`: 1152 slots at `0x600d8020`.
* **No persistence mirror.** The stubs never access the 1 MiB settings state
  block (`0x62be0000-0x62ce0000`, traced: zero accesses). The table is a RAM
  cache; values last until power-off. Registry-backed persistence is designed
  in §5 but not implemented.
* Stubs and table are in main-block padding at `0x600d8010-0x600d9000`, below
  `art_gradation`, the LV stub, the panorama area and the vector table
  (§4).

## 1. The layer model

| Layer | Entry | Key | Used by |
|---|---|---|---|
| Settings | `0x602ca6a5` get / `0x602ca6c1` set | SID (`0x69`, `0x9f`) | menus, SCP |
| Settings core | `0x602cb8f4` / `0x602cbc89` | SID | ditto |
| **Property** | **`0x6005fa9c` get / `0x6005fb4d` set** | **`d0` = property id, `d1` = index, `a0` = optional base pointer (get) / data pointer (set), `a1` = value (set)** | image code, snapshot builder, settings core |
| Property value | `0x60060140` (read) / `0x6005fc0a` (write) | resolved data base + index | the two above |

`0x8eb9` and `0x9961` are single-byte properties, so every access uses index
`0`.

## 2. What the SCP dial calls (decoded)

One dial step in the ART Gradation editor produced four `0x6005fb4d` calls:

| # | `d0` | `d1` | `a0` | `a1` | Meaning |
|---:|---:|---:|---:|---:|---|
| 1 | `0x8b54` | `0x69` | `0x62440630` | `1` | staging/cache write for SID `0x69` |
| 2 | `0x8eb9` | `0` | `0` | `1` | **real Gradation write** |
| 3 | `0x8b54` | `0x9f` | `0x62440630` | `0` | staging write for SID `0x9f` |
| 4 | `0x9961` | `0` | `0` | `0` | **real Auto-flag write** |

`d0` is the property id; `0x8b54` is an internal staging array indexed by SID
(descriptor cached at `0x62124d78`, caller `0x602ef3dd`; `a2=0xc80` /
`a3=0x60469d2c` are its walk of the component list
`0x60469d2a = {0x69, 0x69, 0x9f, 0xc80}`). `d1` is the sub-index, `a0` the data
pointer (`0` = resolve from the map), `a1` the value. The hook therefore keys
on `d0 ∈ {0x8eb9, 0x9961}` and `d1 == 0`, not on `a0`.

## 3. Redirect design

```text
key      = d1 at 0x603df074 = 01 VV MM 00      (bytes: 0x01, variant, code, 0x00)
code     = (key >> 8)  & 0xff
variant  = (key >> 16) & 0xff
k        = (code - 0x59) * 32 + variant        code 0x59..0x7c, variant 0..31
```

One `u16` per slot: bits 0-7 = Gradation list index + 1 (`0` = unset = index 1,
Normal), bit 8 = Auto flag. Reads return the list entry's raw `i32`
(`TONEREC + 4`, read at run time so an `art_gradation`-extended list works) or
the Auto bit; writes store the Auto bit or the index of the written raw value
(search from the highest index down, matching the stock `setting:0x69 = 1` for
raw Normal).

### 3.1 Current picture mode, with the readiness guard

The Picture Mode code is read from property `0x9481`'s descriptor with the same
lookup the stock getter makes: table `0xa26a3dc8`, stride 8,
slot = `(id >> 4) * 8`, `slot = {u16 key, u16 count, u32 data}`.

The stub validates both fields before dereferencing:

```text
slot = 0xa26a3dc8 + (0x9481 >> 4) * 8
if u16[slot] != 0x9481      -> miss (stock)
if u32[slot+4] == 0         -> miss (stock)
code = u8[u32[slot+4]]
```

If the settings system is not ready the table holds no valid `0x9481` record,
the stub reads as a miss and behaves exactly stock: no dereference of an
unvalidated pointer, no extra memory beyond the descriptor slot itself, no
stack use. Codes `0x64..0x7c` are ART; anything else is stock.

### 3.2 Stubs and area

Owned area: **`0x600d8010-0x600d9000`** (main-block `0xff` padding).

| Address | Size | Content |
|---:|---:|---|
| `0x600d8010` | 4 | `KEYCELL`, last ART job key (u32) |
| `0x600d8020` | 2304 | `TABLE`, 1152 x u16 |
| `0x600d8a10` | 243 | property **get** stub |
| `0x600d8c10` | 287 | property **set** stub |
| `0x600d8e10` | 22 | selector `KEYCELL` stub |

Hook sites:

| Site | Stock bytes | Replacement |
|---|---|---|
| `0x6005fa9c` get | `87 82 b0 00 c9 12` (+`1c`) | `JMP 0x600d8a10` + 2 NOP |
| `0x6005fb4d` set | `97 87 82 92 f1 d9` | `JMP 0x600d8c10` + NOP |
| `0x603df074` selector | `fa 60 2e 07 f2 19` | `JMP 0x600d8e10` + NOP |

**General path** (every property access): two compares; if the property is not
Gradation the stub reloads `d0` and re-enters stock after the replaced bytes.
No memory access, no stack frame, no register change beyond what stock does
(`d3`/`d2` are set exactly as the stock prologue sets them).

**Slow path** (Gradation only): a 32-byte frame saves `d0,d1,d2,d3,a2`
(plus `a1` for the setter, `a0` for both), resolves the picture mode as above,
and then:

* get: returns the per-filter value through the stock return
  (`ret [d2,d3],12`) when the picture mode is ART, or restores every saved
  register and re-enters stock after redoing the stock prologue.
* set: always finishes with the stock prologue and body after writing the
  per-filter slot, so every stock side effect of the write (staging, caches,
  notifications) still runs; the shared `0x8eb9`/`0x9961` value is updated as
  stock does, and the get hook returns the per-filter slot.

No firmware call is made from either stub.

## 4. Owner map of the main-block padding

`0x600d24f0-0x600dffff` is the documented usable padding
([FINDINGS.md](FINDINGS.md)). Current owners:

| Range | Owner |
|---|---|
| `0x600d24f0-0x600d2aff` | free |
| `0x600d2b00` | XPAN mod |
| `0x600d3000-0x600d77d1` | panorama mod |
| `0x600d7800-0x600d7fff` | free |
| `0x600d8000-0x600d800f` | 16 zero bytes, not ours, left alone |
| `0x600d8010-0x600d9000` | **this mod** |
| `0x600d9000` | LV Gradation stub (`patch_art_gradation_lv`) |
| `0x600dc000-0x600df000` | `art_gradation` |
| `0x600df000-0x600e0000` | free |
| `0x600e0000` | vector table |

The previous `0x600df000-0x600e0000` placement was moved down because the top of
the padding is adjacent to the vector page and boot RAM pools; the lower range
is documented free and checked `0xff` by the tool.

## 5. Persistence

### 5.1 What was removed

The raw mirror in the settings state block is gone. The stubs contain no
reference to `0x62be0000-0x62ce0000`, and a trace of that whole range during a
Gradation get and set shows **zero accesses** (§7.3). Whatever role that block
access had in the camera reboot, it is removed.

Consequence: the per-filter table is volatile. It lives in main-block DRAM,
which the boot reloads from the firmware image, so values reset at power-off.
The shared `0x8eb9`/`0x9961` settings still persist as stock (the last value
written when the per-filter redirect was not active).

### 5.2 Registry-backed persistence: design and why it is not implemented

Goal: make the camera's own settings save/restore persist the per-filter
values by registering them, instead of keeping a raw mirror.

What the audit found:

* The settings state block is saved and restored whole
  ([ART_GRADATION_PER_FILTER.md](ART_GRADATION_PER_FILTER.md) §7.1): save
  `0x60024b47` writes `0x100000` bytes to `0x4e920000`, restore `0x614c7273`
  reads them back. The per-setting registry `0x61ea55e0` decides which fields
  are serialized, and `0x60024ddf` records the allocation end as a **u16** at
  `0x62be0008`.
* The SID→`{property, index}` map at `0x604e4d90` is **full** (`0x754` entries,
  all non-zero; bounds `CMP 0x753` at `0x602ef002`/`0x602ef24e`). A new setting
  id needs the map relocated and both bounds repointed.
* The property value store is a separate pool built at boot by the code at
  `0x6005ec17` from the schema at `0x60098b80` (records
  `{u16 id, u16 count, u16 values[count], u16 0}`), with pool descriptors such
  as `0xa2837000`, `0xa2a97000`, `0xa2a17000` and allocator space at
  `0x623ca800` (`0x1fffc` free). The schema's id space and the SID map's
  property space are not the same namespace and the schema's second section is
  not fully mapped, so a new group's storage cannot be added with confidence.
* The 37-record setting→SCP map at `0x611c22b8` and its `CMP 37` consumer
  (`0x60deb8b5`) only matter if the new group needs a menu/SCP row. A pure
  backing group would not need a record there, but would still need block-2
  name rows for any user-visible setting.

A complete design would therefore be: add one property to the value-store
schema with `N` value indices plus `N` Auto indices, add `N` SID-map entries
(relocating the map), add validator records for each SID (or a shared one),
and make the registry serialize the group. `N` for the full 36 x 32 identity
table is 1152 + 1152, which is large but within the store's capacity; a
smaller variant cap is possible. This is not implemented because the reboot
is the blocker and the schema is not mapped well enough to do it safely; doing
it speculatively would add another unverifiable failure mode.

### 5.3 Setter-only option (considered, rejected)

Hooking only the setter would avoid the getter hook at startup, but the image
path reads Gradation through the getter: without the get hook the image always
uses the shared `0x8eb9`, so per-filter values would never reach the picture.
The Gradation cell would also display the shared value. Rejected; the get hook
is required for the feature.

## 6. Camera-failure audit

Reported: (1) per-filter values do not persist between filter changes,
(2) settings are not saved across a restart, (3) the camera reboots around
capture or Picture Mode selection in every picture mode (still true with no
mirror: once at startup, then on a Gradation change).

| # | Finding | Status |
|---|---|---|
| 3 | Two real stub bugs were found in the audit and fixed: the set slow path **clobbered `a0`** and never restored it (settings-DB init logged `0x1c007009` in OM-Emu), and an intermediate design **called the getter from inside the getter**, which is not reentrant in the SCP context (A/B: OK stopped opening the editor with the call, opened without it). The general path is now memoryless and allocation-free. The reported startup and Gradation-change reboots persist on camera with the mirror gone, so the remaining suspect is the stub location/execution context, which the lab cannot reproduce (E139's real image pipeline is not modelled). Lower padding was chosen to reduce the vector/boot-pool risk. | Fixed bugs; camera reboot still unproven |
| 1 | Root cause: `KEYCELL` is the last key the tone selector saw, so a Gradation write right after a filter change went to the previous filter's slot. The redirect now resolves the current picture mode at access time; `KEYCELL` only supplies the variant when its code matches. OM-Emu: after a picture-mode switch the reads follow the new mode (stock profile: stock; Pop Art: ART slot). | Family-level fixed; variant still needs a selector run |
| 2 | With the mirror removed, per-filter values are RAM-only by design. The whole state block is saved/restored, but the lab cannot test a round trip (no NVRAM on E139; S-FSNAND refuses the restore's asynchronous read), and registry-backed persistence is not implemented (§5.2). | Volatile until the registry design is implemented and camera-tested |

Only a camera can confirm: that the reboot is gone in capture and Picture Mode
selection, that variants keep their own values across filter changes, and that
any future registry-backed group survives a power cycle. Nothing needs to be
flashed to investigate further; these are camera observations.

## 7. Verification (OM-Emu E139, `--nvram off`, `--main` of the built `.BIN`)

### 7.1 Property layer and redirect

| Check | Expected | Result |
|---|---|---|
| stock baseline: `setting:0x69`, get `0x8eb9`, get `0x9961`, get `0x6be9/2` | `1, 0, 0, 0` | `1, 0, 0, 0` |
| normal-PM key, PM Natural, get `0x8eb9` with `a0=0`, `a0=<data base>`, `a0=<data base>, d1=1` | stock `0, 0, 0` | `0, 0, 0` (d2,d3,a2,a3 as stock) |
| get `0x6be9/2` and `0x82a9` with `a0=<data base>` | stock `0` | `0` |
| PM Pop Art, ART key, slot 353 = 3: get `0x8eb9` with `a0=0` / `a0=<data base>` | `1` / `1` | `1` / `1` |
| variant 2 (slot 354 = 2) then variant 1: UI get `0x69` | `1` then `2` | `1` then `2` |
| set `0x9961` `a1=1` | auto bit set | get `0x9961` = `1` |
| switch PM to i-Finish (`setting:0x6f` = 7) | get `0x8eb9` = `0` | `0` |
| PM descriptor key zeroed / data pointer zeroed | stock, no fault | stock `0`, no fault; restored -> `1` |

### 7.2 The real SCP dial (stock UI path)

Combined lab pack (`grad_prop` + `art_gradation_scp`). Route: SCP, Picture
Mode cell, nine sub-dial steps to Pop Art, `down down`, set the ART key, `ok`,
one sub-dial step.

| Read | Before | After one dial step |
|---|---:|---:|
| Gradation property byte `0x62445f7f` | `00` | **`00` (unchanged)** |
| per-filter slot 353 (`0x600d82e2`) | `0200` | **`0300`** |
| `setting:0x69` (UI get) | `1` | **`2`** |
| property get `0x8eb9` (via the hook) | `0` | **`1`** |

### 7.3 No settings-state-block access

`trace:mem:0x62be0000:0x100000:rw` armed around a Gradation get and set:
**0 hits** for both. The mirror is gone.

## 8. Composition and risks

* Composes with `art_gradation` (`0x603df14e`) and `art_gradation_lv`
  (`0x603df05c`); alternative to `art_gradation_per_filter`, not stackable.
* The owned area is checked free on the stock input only; another mod
  allocating `0x600d8010-0x600d9000` would collide at runtime.
* The variant comes from `KEYCELL`; a variant change before a tone job runs
  uses variant 1.
* Variants 32..255 and codes outside `0x59..0x7c` fall back to the stock
  shared property.
* No persistence: values reset at power-off.
* The camera reboot is not reproduced in the lab; the lower stub address and
  the readiness guard are mitigations with static and lab support only.

## 9. Building

```sh
cd /Users/daniel/E-M1-Miii
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_prop.py \
  ~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN /tmp/art_prop.BIN [--version 0x1715]
```

Refuses when the input is not the official 1.6 file, a block checksum is bad, a
stock byte at one of the three sites differs, or the owned area is not `0xff`.

| Build | sha256 |
|---|---|
| lab-verified (`0x1600`) | `8fdd6c4b25c0e15d695616f9dd3f6b2e1cdf1eefda55b848f635708513f5350b` |
| camera version (`0x1715`) | `fc39ea2460ebbc14b725e62fbff79170adf55fb013b083de3256c28d7efe2160` |

## 10. Files

* `tools/patch_art_gradation_prop.py` - the patch tool.
* `docs/ART_GRADATION_PROP.md` - this document.
