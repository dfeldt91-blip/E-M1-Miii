# Per-ART-filter Gradation persistence through the settings save/restore

Status: **tool built, checksum-valid firmware produced, hooks exercised in OM-Emu
(E139, stock 1.6); no camera test, nothing flashed.** Firmware: stock E-M1 Mark
III 1.6 `OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`). Tool:
`tools/patch_art_gradation_persist.py`.

Related: [ART_GRADATION_PROP.md](ART_GRADATION_PROP.md) (the property-layer
redirect and the removed raw mirror), [ART_GRADATION_PER_FILTER.md](ART_GRADATION_PER_FILTER.md)
(§7 the settings-block model and the old mirror), [ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md).

## Summary

* Goal: the per-filter Gradation table survives a power cycle **without our
  code accessing the 1 MiB settings state block** (`0x62be0000-0x62ce0000`) at
  runtime. The camera reboots when our code touches that block outside the
  firmware's own save/restore.
* The table is shuttled **only inside the two firmware routines that already
  own the block**:
  * **save** `0x60024b47` (writes the whole block to flash `0x4e920000`):
    hooked at its **entry**, before the checksum over `+0x40..+0xfffff` is
    computed, so the saved block checksum covers the table;
  * **restore** `0x614c7273` (copies the block from flash, validates magic,
    version and checksum): hooked **after the validity decision** at
    `0x614c732a`, so the table is only copied back when the block is valid.
* Payload at **`0x62c00000`** (block `+0x20000`): `u32 magic "GPS1"`, `u32 slot
  count`, then the `u16` table. The offset is above the settings registry's
  allocation bound (a `u16` at `0x62be0008`, so at most `0x62beffff`).
* The live table address and slot count are CLI parameters (`--table`,
  `--slots`), so this patch composes with the per-filter Gradation editor patch
  (`tools/patch_art_gradation_editor.py`), which owns the table.
* OM-Emu: a save stub call with a seeded table copied `GPS1`, 1152 and the
  table into the block; the restore stub copied it back; zeroing the magic left
  the table untouched; `trace:mem:0x62be0000:0x100000:rw` around a Gradation
  get/set recorded **0 hits**.

## 1. Design

### 1.1 Hook sites

| Routine | Entry | Hook at | Stock bytes | Replacement |
|---|---:|---:|---|---|
| settings save | `0x60024b47` | `0x60024b47` | `42 04 fc ac cc` (`mov d0,(4,sp)`; first 3 of `movhu (0x61ea5bcc),d0`) | `JMP 0x600d7800` (5 B) |
| settings restore | `0x614c7273` | `0x614c732a` | `fc a8 4d fd 38` (`movbu (0x6238fd4d),d0`, first 5 of 6) | `JMP 0x600d7900` (5 B) |

Both routines were disassembled from `work/main_runtime.bin`. Every branch
form (`call d16/d32`, `jmp d16/d32`, `bra`) was scanned for targets at either
entry:

* save callers: `0x603207ea`, `0x615fe312`, `0x615fe328`, `0x615fe33e`
  (the last three are the power paths; `0x615fe312` calls it with `d0 = 0`);
  one more apparent hit at `0x60c931e8` is inside compressed blob B, not code.
* restore callers: `0x601b1ac6` (boot init), `0x615fe2d9`, `0x615fe304`
  (power paths).

**Why the save entry.** The save routine computes the block checksum over
`+0x40..+0xfffff` into `*(0x62be0038)` and then writes the block to flash
(`0x6005c79c`, `d0 = 0x100000`, `a1 = 0x4e920000`). Copying at the entry is
before every checksum byte, and before the dirty-setting callbacks the routine
runs first. Hook bytes `42 04 fc ac cc` are the first two instructions; the
stub replays them and re-enters at `0x60024b4f`.

**Why `0x614c732a`.** The restore reads the block from flash, sums it, and
branches to `0x614c732a` only when the block's magic (`0x00676f6c`), version
(`2` at `+0x3c`) and checksum (`+0x38`) are all valid; the failure path clears
the block and rebuilds metadata (`0x60024ddf`) and then falls into the same
address. The stub therefore re-checks its own magic and slot count before
copying, so the cleared/rebuild path is a no-op. It replays `movbu
(0x6238fd4d),d0` and re-enters at `0x614c7330`.

### 1.2 Block payload

```text
0x62c00000  u32  magic 0x31535047 ("GPS1" in little-endian memory)
0x62c00004  u32  slot count (1152 by default)
0x62c00008  u16  table[slots]   (2304 B for 1152 slots)
```

* **Offset choice `0x62c00000` = block `+0x20000`.** The rebuild `0x60024ddf`
  records the registry allocation end as a `u16` at `0x62be0008`
  (`add 64,d3; movhu d3,(0x62be0008)` at `0x60024e9a`), so the allocation can
  never pass `0x62beffff`. `0x62c00000` is at least `0x10001` bytes above it.
  It is 16-byte aligned and inside the block's checksummed range, so the
  settings checksum protects the saved table.
* The magic is distinct from the removed mirror's `GRAP`, and the slot count
  makes a payload from a differently sized build a miss (the table is left as
  is).
* The block's own data end was `0` in the lab boot (empty registry), i.e. the
  registry had allocated nothing; the offset argument does not depend on it.

### 1.3 Stub behaviour and register contract

Save stub (`0x600d7800`, 91 B):

```text
mov d0,(4,sp)                 ; replay: keep the caller's argument
add -24,sp ; save d1,d2,d3,a0,a1,a2
write magic and slot count at the block offset
copy slots x u16 from the live table to block offset + 8
restore d1,d2,d3,a0,a1,a2 ; add 24,sp
movhu (0x61ea5bcc),d0         ; replay
jmp 0x60024b4f
```

Restore stub (`0x600d7900`, 93 B):

```text
add -24,sp ; save d1,d2,d3,a0,a1,a2
if u32[offset] != magic       -> done
if u32[offset+4] != slots     -> done
copy slots x u16 from block offset + 8 to the live table
done: restore d1,d2,d3,a0,a1,a2 ; add 24,sp
movbu (0x6238fd4d),d0          ; replay
jmp 0x614c7330
```

No firmware call is made from either stub, no stack is left behind, and every
register except the replayed `d0` is unchanged at the re-entry point. The
table loop uses `d0` as counter and `d1` as the data register (the emulator's
`CMP imm8,Dn` decode needs `n == 0`, so all counts are in `d0`).

### 1.4 Placement and ownership

Stubs are in main-block `0xff` padding at **`0x600d7800-0x600d8000`** (save
stub `0x600d7800`, restore stub `0x600d7900`), documented free in
[ART_GRADATION_PROP.md](ART_GRADATION_PROP.md) §4. It sits below the prop
patch's `0x600d8010-0x600d9000`, `art_gradation`, the LV stub, the panorama
area and the vector table. The tool checks the whole range is `0xff` in the
input.

The table is not written by this patch: the companion patch owns it. Default
`0x600d8020` is the table of `tools/patch_art_gradation_prop.py`.

### 1.5 Composition

* `--table ADDR` / `--slots N`: the live table and its size.
* `--block-offset ADDR`: default `0x62c00000`.
* `--table-in-use`: skips the "table area is stock 0xff" check, for chaining
  after a companion patch has already initialized the table. Without it the
  tool refuses a non-padding table area (a wrong address would otherwise go
  unnoticed).
* The table owner must not clear the table at runtime after the boot restore
  (the prop patch only writes zeros at patch time, so the restored values win).

## 2. Verification

### 2.1 Static (tool checks)

* Input is the official 1.6 file (size + full sha256) with all block checksums
  good; output block checksums are re-unpacked and checked.
* Both hook sites match stock; the owned area and (by default) the table area
  are `0xff`; the block offset is 16-byte aligned, above the `u16` bound and
  inside the checksummed range; the table is inside the main block and does
  not overlap the stub area.
* Runtime diff against stock is only: `0x60024b47+5`, `0x614c732a+5`,
  `0x600d7800-0x600d785a` (save stub), `0x600d7900-0x600d795d` (restore stub).
* A scan of the patched image finds exactly one `jmp` reference to each stub
  (`0x60024b47 -> 0x600d7800`, `0x614c732a -> 0x600d7900`); no other code can
  enter them.
* A scan of every branch form finds no target in the middle of either hooked
  5-byte range (only the routine entries themselves, from the callers in
  §1.1).

### 2.2 OM-Emu E139 (`--nvram off`, `--main` of the built `.BIN`)

The lab has a stand-in for the save routine at its entry (`S-SETSAVE (block)`),
and `S-FSNAND` models only the file-system area (`0x40660000`, 393216 bytes),
not the settings flash at `0x4e920000`. So the two hook *entries* cannot be
called directly; the stubs are exercised from their own addresses, and the
stock continuation runs for real.

**Save copy** (call the save stub with the save routine's own frame; stop just
before the flash write, which S-FSNAND refuses):

```sh
node emu/bin/session.mjs --model E139 --nvram off --main /tmp/art_persist.BIN 'wait:3000' \
  'write:0x600d8020=112233445566778899aabbccddeeff00' \
  'call:0x600d7800:d0=0,frame=0xe0/20,limit=20000000,stop=0x60024be5' \
  'read:0x62c00000:40' 'read:0x62be0038:4'
```

| Read | Result |
|---|---|
| call | ended at stop `0x60024be5` after 5249875 steps; `sp = 0x8a1fffec` = the call frame's `SP_TOP-20`; stand-ins `memset` x3, `K-CFLUSH` |
| `0x62c00000:40` | `47505331 80040000 1122334455667788 99aabbccddeeff00 ffff…` (`GPS1`, 1152, the seeded 16 table bytes, then the untouched `0xffff` padding) |
| `0x62be0038:4` | `6774b9cb` = `0xcbb97467`, the block checksum recomputed over the block **including** the payload |

The call fails if it is allowed to reach the flash write:
`S-FSNAND: NAND access … at flash 0x4e920000 … only the file system's area
(0x40660000, 393216 bytes) is modelled`.

**Restore copy** (enter the restore stub at its hook address with the restore
routine's frame; the flash read cannot be modelled, see below):

```sh
node emu/bin/session.mjs --model E139 --nvram off --main /tmp/art_persist.BIN 'wait:3000' \
  'write:0x600d8020=112233445566778899aabbccddeeff00' \
  'call:0x600d7800:d0=0,frame=0xe0/20,limit=20000000,stop=0x60024be5' \
  'write:0x600d8020=deadbeefdeadbeefdeadbeefdeadbeef' \
  'call:0x614c7273:entry=0x614c732a,frame=0xf0/28,limit=500000' \
  'read:0x600d8020:16' \
  'write:0x62c00000=00000000' \
  'write:0x600d8020=cafebabecafebabecafebabecafebabe' \
  'call:0x614c7273:entry=0x614c732a,frame=0xf0/28,limit=500000' \
  'read:0x600d8020:16'
```

| Check | Expected | Result |
|---|---|---|
| table after the save copy, before restore | `deadbeef…` | `deadbeef…` |
| restore with valid magic/count | table repopulated | `112233445566778899aabbccddeeff00` |
| restore call | returns through the stock `ret`, frame `[d2,d3,a2,a3],28` | `end: return`, `d2/d3/a2/a3` as the harness gave them |
| magic zeroed, table changed | no copy | `cafebabe…` unchanged |

The full restore entry `call:0x614c7273` reaches the flash read and is refused:
`S-FSNAND: NAND access 0x100 of 1048576 bytes at flash 0x4e920000 from
0x614c72cc … only the file system's area (0x40660000, 393216 bytes) is
modelled`. That is why the stub is entered at `0x614c732a`, after the read and
the validity decision.

**No block access outside the hooks.** `trace:mem:0x62be0000:0x100000:rw`
armed around property get/set calls of `0x8eb9/0` and `0x9961/0` and a
`setting:0x69` read: trace counts `{}` (0 hits). The same trace over a menu
open/close and the same calls: 0 hits. A separate trace of
`0x62c00000:0x1000:rw` across menu open/close, a setting read and a Gradation
get/set: 0 hits, so the chosen offset is untouched by those stock paths.

**Combined with the prop patch** (`patch_art_gradation_prop.py` then this patch
on the same main block, `--table-in-use`; build sha256
`845c84073c6e59636fd7316cc220d783000f8857538e95d965097aa582862b9f`):

| Check | Result |
|---|---|
| block trace around the prop-hooked Gradation get/set | 0 hits |
| seed table, save stub to the flash write | block `GPS1`, 1152, seeded values |
| change table, restore stub at `0x614c732a` | table back to the seeded values |

### 2.3 What the lab cannot do

* **Run the save hook entry.** `S-SETSAVE (block)` stands in for the routine at
  `0x60024b47`; a call there is refused with `PatchHooked … the lab's stand-in
  would run in place of the patched code`. The stub was called directly
  instead; the 5-byte hook jump is verified statically.
* **Run the restore entry.** `S-FSNAND` does not model the settings flash at
  `0x4e920000`. The stub was entered at `0x614c732a` instead.
* **A full save → power-off → boot → restore round trip.** Needs a camera
  (the E139 port has no NVRAM).

## 3. Camera test (required)

1. With the per-filter table populated (e.g. Pop Art I = High Key, Soft Focus =
   Low Key), power off and wait for the save, power on.
2. Each filter must still show its own value.
3. If it resets: check whether the save hook ran (it is at every save call),
   whether the restore hook saw the magic (a cleared block means the settings
   checksum did not validate), and whether a later boot-time save ran before
   the restore. The boot order is assumed from the firmware design: a save
   before the restore would already wipe every stock setting, so it cannot
   normally happen.

## 4. Risks

* The region above the registry allocation is assumed unused by other block
  users. The `u16` bound and the zero trace at the offset support it, but only
  the camera confirms it. If another subsystem uses `0x62c00000`, choose
  another `--block-offset`.
* The restore hook runs at every restore, including resume-from-standby paths;
  it only writes the table when the block is valid and carries the magic.
* Entering at a mid-function address in the lab (`0x614c732a`) skips the
  prologue's stack locals; the continuation we tested does not read them, but
  it is a lab entry, not a camera path.
* The stubs execute from main-block padding in the same context as the stock
  save/restore routines; nothing is called, so no re-entrancy is introduced.
* The table is not initialized by this patch; without a companion patch the
  table area is stock `0xff` and a save stores `0xffff` words.

## 5. Building

```sh
cd /Users/daniel/E-M1-Miii
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_persist.py \
  ~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN /tmp/art_persist.BIN [--version 0x1715]
```

| Build | sha256 |
|---|---|
| lab-verified (`0x1600`) | `28ad85a28294822b93b9866ec16ace61e02db387d06eb64d34590e1657efeffe` |
| camera version (`0x1715`) | `2c9f4eb8da4b336f0ae74e38b0aededab645e24cf071f92a704a51c546997cbc` |

## 6. Files

* `tools/patch_art_gradation_persist.py` - the patch tool.
* `docs/ART_GRADATION_PERSIST.md` - this document.
