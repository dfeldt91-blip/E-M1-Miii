# ART Gradation registry-backed persistence, round 2: the property store and the persisted stores

Status: **static analysis of stock E-M1 Mark III 1.6 plus OM-Emu E139 lab experiments.
No camera; nothing flashed.** Firmware: `OLY_E_139_1600_0000_0000.BIN` (sha256
`4f9ea315…a09aac`). Runtime base `0x60021020`, blob B `0x60c6c000`. OM-Emu
`~/om-emu`, E139, `--nvram off` (the E139 build places no S-NVRAM sites).

Related: [ART_GRADATION_PROP.md](ART_GRADATION_PROP.md) (the property-layer patch),
[ART_GRADATION_PER_FILTER.md](ART_GRADATION_PER_FILTER.md) (the 9216-slot patch and
its state-block mirror), [ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md) (the
setting family), [ART_SETTINGS.md](ART_SETTINGS.md), [FINDINGS.md](FINDINGS.md).

## 0. What this document settles

Three findings change the design space from the earlier docs.

1. **`0x62be0008` is not an allocation bound.** It is the *packed* size of the
   registered records (`0x40 + Σ record sizes`), not the end of the occupied
   area of the 1 MiB block. On a blank camera it reads `0x3b0` while the last
   registered record ends at block offset `0xff968`. The persistence mirror of
   `ART_GRADATION_PER_FILTER` was placed at `align16(0x62be0000 + data_end + 0x144)`,
   i.e. `0x62be04f4`, which lies **inside** the `MODE_TONE` record
   (`0x62be02d0..0x62be100c4`). That placement is unsafe on a camera regardless
   of the reboot.
2. **The 1 MiB block is only one of several persisted stores.** The property
   values used by the Gradation settings live in a property store whose
   persisted images include the *E store* (`0x62857000`, 384 KiB, flash
   `0x40080000`) and the *M store* (`0x628b7000`, 1.4 MiB, flash `0x400e0000`),
   validated and rebuilt by the registry bootstrap (`ElD./MlD.`). The 1 MiB
   block (`0x62be0000`, flash `0x4e920000`) is a separate image with its own
   120-entry registry. Runtime access to the E/M stores is ordinary property
   access, not raw block access.
3. **A new property group can be added through the store schema without moving
   any existing id.** Demonstrated in OM-Emu: appending `{0x8eb9, 1, 2}` to the
   E store schema and re-running the E store loader produced the descriptor
   `{key=0x8eb9, count=1, data=0x62857008}`; the stock property getter then read
   from the E store and the stock property setter wrote there (`3` written,
   read back `3`). No SID-map entry, no validator record and no 1 MiB-block
   offset was touched.

## 1. The property value store

### 1.1 The schema at `0x60098b80`

`0x60098b80` (file offset `0x77b60` in the main block) is a schema of the
property store. Its format is a stream of records:

```text
record = { u16 key, u16 count, u8 values[count * elem] }   aligned to 4
elem   = (key & 3) or 4 if (key & 3) == 0
```

* `key` is a property id (16-bit; the low two bits double as the element
  width). Examples: `0x8eb9 & 3 = 1` (Gradation is a byte), `0x6be9 & 3 = 1`,
  `0x562 & 3 = 2`, `0x3221 & 3 = 1`.
* `count` is the number of indices of the property.
* The stream is terminated by `{key=0, count=0}`.

Parsed with that rule the region is **528 records in `0x25f0` = 9712 bytes**,
ending at `0x6009b16c`; the next table starts at `0x6009b170`. The earlier
reading of "two sections separated by a zero" was an artefact of decoding the
values as fixed `u16`: there is one continuous record stream, and the zero at
`0x60099008` is only a record boundary.

At boot the whole 9712-byte stream is copied verbatim to **`0x623ea800`** by
`0x6005f23c` (`mov 2428,d0; call 0x6005d973`, source from `0xa26b5dcc`, target
`0x623ea800`). Descriptors point into that copy at the schema-relative offset:
property `0x562` (record at schema `+8`, values at `+12`) → `0x623ea80c`;
property `0x572` (record at `+0x20`, values at `+0x24`) → `0x623ea824`.

### 1.2 The descriptor table

Runtime `0xa26a3dc8` (and a second table `0xa26abdc8`, searched first when the
flag `0xa26a3dc4` is non-zero) is an array of 4096 8-byte entries:

```text
{ u16 key, u16 count, u32 data }
slot = key >> 4          (only one key per 16-id group can exist)
```

* The table is cleared at `0x6005ebeb` and filled at boot by
  `0x6005eab3`/`0x6005eb51` from the schemas. A duplicate key is logged and
  overwritten.
* `0x6005fa9c(d0=id, d1=index, a0=optional base)` is the getter: it reads
  `{count, data}` from the slot, bounds-checks the index, and reads one element
  of width `id & 3` (sign rule from bit 3 of the id).
* `0x6005fb4d(d0=id, d1=index, a0=base, a1=value)` is the setter.
* `0x6005fa72(id)` resolves an id to its slot and dispatches through the
  slot's handler table; `0x60060140` / `0x6005fc0a` are the raw value
  read/write.

`0xa26a3dc8` held **2377 objects** in the blank E139 session. The tone ones:

| property | count | data pointer |
|---|---:|---:|
| `0x8eb9` Gradation value | 1 | `0x62445f7f` |
| `0x9961` Gradation Auto | 1 | `0x624460a0` |
| `0x6be9` per-mode tone | 6 | `0x6241edb4` |
| `0x6bf1` per-mode Auto | 6 | `0x6241edba` |
| `0x9481` picture-mode code | 1 | `0x62446010` |
| `0x8b54` SID staging array | 0x76c | `0x62440630` |

### 1.3 Where the data comes from

The store is assembled at boot from several sources, all walked with the same
record format:

* **ROM schemas** copied into RAM pools: `0x600808f4` (inline), `0x60098b80`
  (copied to `0x623ea800`), `0x6009b170`, `0x60080878`, `0x6009ccf0`,
  `0x600a1b1c`.
* **Persisted stores**, described in section 2: E (`0xa2857000`, `0x60000`),
  M (`0xa28b7000`, `0x160000`), B (`0x6245e800`, 56 bytes), F (`0xa2837000`,
  `0x20000`).

The store loaders are `0x6005ee78` (E read), `0x6005eea8` (E init),
`0x6005ef7c` (M read), `0x6005efac` (M init), `0x6005f012` and `0x6005f080`
(F). A store's first `u16` is its format (`3` for E, `2` for M, `0x0a` for B),
the second is a check halfword, and `0x6005d8a9` validates `{format matches,
u16 sum over the store == 0}`. An invalid image is rebuilt from its template
and the bootstrap prints `ElD.`/`MlD.` (valid images print `ElR.`/`MlR.`).
The E store template is at `0x600cb4e0` (`{3,0,0}` header only on stock), the
M store template at `0x600cb510`.

## 2. The persisted images

### 2.1 The 1 MiB settings state block (`0x62be0000` → flash `0x4e920000`)

Unchanged facts from the earlier docs, with corrections:

* 1 MiB at `0x62be0000..0x62ce0000`, saved whole at power-off by `0x60024b47`
  and restored whole at boot by `0x614c7273`.
* Header: `u32 magic 0x00676f6c` at `+0`, `u16` fields at `+4/+6`, packed size at
  `+8`, `+0xc`/`+0xe` (block size 0x28, record count), `+0x2e..0x37` time,
  `u32 checksum` at `+0x38` over `+0x40..+0x100000`, `u16 2` at `+0x3c`.
* Registry at `0x61ea55e0`: **a copy of the static 120-entry template at
  `0x60285320`**, made at boot by board preload #2
  `[file 0x2317e0, size 0x331a0, runtime 0x61e72ac0]`. Entry
  `{u16 id, u8 type, u8 core, u32 capacity, u32 offset}`; ids 0..0x77, indexed
  by id (`base + id*12`). 55 entries are used on stock.
* Block record at `0x62be0040 + offset`:
  `{u16 id, u16 type, u32 size, u32 refcount, data[size]}`. Type 0 is a fixed
  16-byte record; type 1 is variable, `capacity` is the bound.
* Accessor `0x600249f6(id, len, src)` appends `len` bytes and grows the size
  field; it only runs while `0x6238fd4c == 8` (the restore state). `0x60024969(id)`
  resets a record (size 0, refcount++).
* Save `0x60024b47`: walk the save callbacks at `0x61ea5bcc`, checksum, write
  1 MiB to the flash window. Restore `0x614c7273`: read 1 MiB, validate
  (`magic`, `+0x3c == 2`, checksum), else clear and rebuild with `0x60024ddf`;
  then walk the callbacks at `0x61ea5b90`.

**Correction (proved in OM-Emu).** After a stock rebuild the header reads
`data_end = 0x3b0` while record `0x77` ends at offset `0xff968` (offset relative
to `0x62be0040`). `data_end` is the sum of the record sizes, i.e. the size of
the packed image that `0x60024bf7` produces, not the end of the block's
occupied area. It is a `u16` and can never describe the ~1 MiB layout.

The stock type-1 records, with the block space they reserve:

| id | name | capacity | offset |
|---:|---|---:|---:|
| `0x69` | MODE_TONE | `0xfde8` (65000) | `0x290` |
| `0x6a` | MODE_EXPOSE_PREVIEW | `0x4650` (18000) | `0x10090` |
| `0x6b` | MODE_CUSTOM_WB_KELVIN_1 | `0x19c8` (6600) | `0x146f0` |
| `0x70` | MODE_ISO_LIMITER | `0xb4` (180) | `0x16110` |
| `0x71` | MODE_STB_REV_EXPREV_LINKAGE | `0x7080` (28800) | `0x161d0` |
| `0x72` | MODE_STB_SYNC | `0x7080` | `0x1d260` |
| `0x73` | MODE_DEEP_POWER_OFF | `0x7080` | `0x242f0` |
| `0x74` | MODE_DIRECT_BUTTON_ACTIVE_TIME | `0x1c20` (7200) | `0xfdbc0` |
| `0x75` | MODE_CONTRAST_VIVID | `0xd2820` (862240) | `0x2b380` |
| `0x76` | MODE_SHARP_VIVID | `0x23` (35) | `0xff800` |
| `0x77` | MODE_SATURATION_LEVEL_VIVID | `0x12c` (300) | `0xff830` |

The remaining 0x658 bytes after `0xff968` are the only unreserved space in the
block.

### 2.2 The E and M stores (`0x62857000` / `0x628b7000`)

| | E store | M store |
|---|---:|---:|
| cached / uncached base | `0x62857000` / `0xa2857000` | `0x628b7000` / `0xa28b7000` |
| size | `0x60000` (384 KiB) | `0x160000` (1.4 MiB) |
| flash image | `0x40080000` | `0x400e0000` |
| format halfword | 3 | 2 |
| ROM template | `0x600cb4e0` | `0x600cb510` |
| loader | `0x6005ee78` / `0x6005eea8` | `0x6005ef7c` / `0x6005efac` |

The store image is `{u16 format, u16 check, u32 0, records…}` with
`{u16 id, u16 count, values[count*elem]}` records, the same record rule as
section 1.1. `0x6005f55a` walks a store schema and reserves the records inside
the store (`a3` is the running allocation pointer), creating descriptor
entries; `0x6005f434` copies a ROM schema into a store. Saving is content-driven
(the flash layer writes a store when the RAM object differs from its flash
slot), and the camera's settings save requests both stores (E 1, M 1).

In the blank OM-Emu session the store init had not yet run at the headless start
screen (the region reads zero); when the loader is invoked explicitly on a blank
image it writes only the header, so the store is almost entirely free.

## 3. How the tone settings persist, end to end

### 3.1 Identity

| SID | name | property/index | Auto SID → property |
|---:|---|---|---|
| `0x69` | MODE_TONE | `0x8eb9/0` | `0x9f` → `0x9961/0` |
| `0x136` | MODE_TONE_I_FINISH | `0x6be9/0` | `0x718` → `0x6bf1/0` |
| `0x137` | MODE_TONE_VIVID | `0x6be9/1` | `0x719` → `0x6bf1/1` |
| `0x138` | MODE_TONE_NATURAL | `0x6be9/2` | `0x71a` → `0x6bf1/2` |
| `0x139` | MODE_TONE_FLAT | `0x6be9/3` | `0x71b` → `0x6bf1/3` |
| `0x13a` | MODE_TONE_SOFT | `0x6be9/4` | `0x71c` → `0x6bf1/4` |
| `0x13b` | MODE_TONE_MONOCHROME | `0x6be9/5` | `0x71d` → `0x6bf1/5` |

The SID→property map `0x604e4d90` is full: 0x754 entries, zero all-zero entries,
946 distinct properties. The 14 tone SIDs share the validator/list shape
`0x604da80c` (list `0x604bcdf4`, alt `0x604ae8c4`, size `0x100`, elem 64,
type 6); the settings layer stores a list index, the property layer the raw
`i32` of the selected entry (`ART_GRADATION_STORAGE.md` §1-2).

### 3.2 Read/write at runtime

* UI / SCP: `0x602ca6a5` get, `0x602ca6c1` set → core `0x602cb8f4` /
  `0x602cbc89` → property `0x6005fa9c` / `0x6005fb4d`.
* Image: `0x6147b444..468` reads `0x9961/0` and `0x8eb9/0` into snapshot
  `+26056`/`+26054`; style `+5524`; job `+1797`; selector `0x603df05c`
  (`0x603df14e`).

Both paths read the descriptor's data pointer. In the blank session that is the
RAM pool (`0x62445f7f` for `0x8eb9`, `0x6241edb4` for `0x6be9`). After a boot
with a valid persisted store the descriptor points into the store image
instead (proved for a new id in §4), so the same code reads and writes the
persisted copy directly.

### 3.3 Save and restore

* Save: the settings DB save (`0x502aa1a9` on E139) reaches the block
  preparation (`0x60024bf7`) and the block save (`0x60024b47`, traced once at
  `power:off`), and the store save that writes the E and M images to
  `0x40080000`/`0x400e0000`. Per-subsystem save callbacks append their live data
  to registry records through `0x600249f6`; e.g. `0x6032077c` appends **13
  bytes to id `0x69`**, which is why MODE_TONE's 65000-byte record only ever
  holds a short log.
* Restore: `0x614c7273` loads the 1 MiB image (or rebuilds it), and the
  registry bootstrap loads/validates the E/M images; the property-store init
  then rebuilds the descriptor table from the store contents, and the restore
  callbacks at `0x61ea5b90` run in the `state == 8` window (the only window in
  which the `0x600249f6` accessor accepts writes).

Proven: record format, registry template and offsets, accessor semantics, save
caller, restore validation, descriptor rebuild from a store schema, property
get/set through an E-store-backed descriptor.
Inferred: which record holds each tone setting's bytes and the exact reset /
re-append order of the callbacks (the accessor is append-only; the reset
`0x60024969` is called elsewhere).

## 4. Adding a new property group: what must be extended

The E-store path was executed in OM-Emu:

```sh
cd ~/om-emu
node emu/bin/session.mjs --model E139 --nvram off 'wait:4000' \
  write:0x600cb4e8=b98e01000200000000000000 \
  'call:0x6005eea8:frame=0/4' \
  read:0xa26a8520:8 read:0x62857008:8 \
  'call:0x6005fa9c:d0=0x8eb9,d1=0' \
  'call:0x6005fb4d:d0=0x8eb9,d1=0,a1=3' \
  read:0x62857008:8 'call:0x6005fa9c:d0=0x8eb9,d1=0'
```

Result: descriptor slot `0x8eb` = `{key=0x8eb9, count=1, data=0x62857008}`, the
getter read `0`, the setter wrote `3` into the E store, and the getter read
`3` back.

Requirements and the exact records that must be extended:

1. **A free property id `K`.** `(K>>4)` must be free in `0xa26a3dc8` (the
   primary table is consulted first when `0xa26a3dc4 != 0`), and preferably no
   SID maps to `K`. On stock E139 the descriptor slot 2 (`0x20..0x2f`) is free
   and no SID uses `0x20..0x24`, `0x2a`, `0x2d`, `0x2e`. `K & 3` chooses the
   element width (`2` for `u16`).
2. **A record in the E store schema.** For a blank store: append
   `{K, count, values}` before the terminator of the template whose records
   start at `0x600cb4e8`.
   For a camera with a valid image: the template is not consulted, so the
   record must be appended to the image stream at boot (or the data placed at
   a fixed store offset and the descriptor registered by a stub). The walker's
   terminator branch is `0x6005f59e: cc c0 00` (`jmp 0x6005f65e`); `a3` there
   is the stream's end, and the pool descriptor is `0xa26b5de4`.
3. **Capacity.** E store `0x60000`, records packed from `+8`. A `1152 × u16`
   record needs 2304 data bytes; the free tail of the *1 MiB block* is only
   0x658 bytes, but the E store is 384 KiB and essentially empty on a blank
   camera. A stub must check `a3 + need <= 0x60000` before reserving.
4. **No SID-map change** if the group is addressed as a property directly. If
   a SID is wanted, the map at `0x604e4d90` must be relocated (it is full) and
   the bounds at `0x602ef002`/`0x602ef24e` repointed - avoid.
5. **No 1 MiB registry change.** Do not touch its offsets or `data_end`.
6. **Checksum.** The store's `u16` sum must be zero at boot; the save fixes the
   check halfword at `+2`. Writing the store at runtime and losing power
   before a save leaves flash untouched (the old image is still valid).

## 5. Persisted-but-unused arrays

The 1 MiB block's type-1 records are append logs sized far above their writers:

| id | name | capacity | observed writer |
|---:|---|---:|---|
| `0x69` | MODE_TONE | 65000 | 13 B at `0x6032077c` |
| `0x6a` | MODE_EXPOSE_PREVIEW | 18000 | 6 B at `0x60062622`/`0x60062653` |
| `0x6b` | MODE_CUSTOM_WB_KELVIN_1 | 6600 | 22 B at `0x6022f8e9` |
| `0x70` | MODE_ISO_LIMITER | 180 | 9 B at `0x60c931df` |
| `0x71` | MODE_STB_REV_EXPREV_LINKAGE | 28800 | 10 B at `0x6006b0dd`/`0x6006b104` |
| `0x72` | MODE_STB_SYNC | 28800 | 10 B at `0x60062690`/`0x600626b1` |
| `0x73` | MODE_DEEP_POWER_OFF | 28800 | 10 B at `0x60067434`/`0x600675aa` |
| `0x74` | MODE_DIRECT_BUTTON_ACTIVE_TIME | 7200 | - |
| `0x75` | MODE_CONTRAST_VIVID | 862240 | 80 B at `0x603289d0` |
| `0x76` | MODE_SHARP_VIVID | 35 | 7 B at `0x60024665` |
| `0x77` | MODE_SATURATION_LEVEL_VIVID | 300 | 60 at `0x60065270` |

These are shared append logs; their reset/re-append lifecycle is not fully
traced, and a second writer would share the same size field. The E store is the
better host: it is a whole 384 KiB region with per-record descriptors, and on a
blank camera only its header is used.

The other candidates from the earlier audit do not help. The 37-record
setting→SCP map at `0x611c22b8` (consumer `CMP 37` at `0x60deb8b5`) is a
menu/SCP row binding, not a value store: editing it changes which row edits
which SID, it adds no persisted bytes. The custom-tone slots (`0xbb/0xbf/0xc3/
0xc7/0xcc`, `0x12e`, `0xd0`) are live settings with their own persisted values,
not unused storage. The 14 tone validator records are all reachable and the SID
map is full, so there is no unused validator to repurpose either.

## 6. Concrete design

Goal: 1152 per-filter Gradation slots persisted by the camera's own store
save/restore, addressed only through stock APIs or plain property RAM.

```text
K        = 0x22                    (u16 elements, descriptor slot 2, no SID uses it)
TABLE    = 0x6285f008              (E store + 0x5f008, cached alias)
META     = 0x6285f000              (u32 magic 'GRA2', u16 version, u16 count=1152)
extent   = 0x6285f000 + 8 + 2304 = 0x6285f908   (< E store end 0x628b7000)
descriptor 0xa26a3dd8 = {key=0x22, count=0x480, data=0x6285f008}
```

1. **Boot registration stub** hooked at the E store walker terminator
   (`0x6005f59e: cc c0 00` → `jmp stub`), running on every E store walk
   (template and image paths):
   * if `a3 > 0x6285f000` (the store stream already reaches the tail), skip;
   * if the slot `0xa26a3dd8` is non-zero with another key, skip (no override);
   * if `META` has no `GRA2` magic, write magic/version/count and a default
     table (all slots 0 = Normal);
   * if the slot is empty, write `{0x22, 0x480, 0x6285f008}`;
   * jump back to `0x6005f65e` with the same stack/register contract.
2. **Runtime stubs** (the existing ART Gradation property hooks at
   `0x6005fa9c`/`0x6005fb4d`, or the selector at `0x603df074`): use
   `0x6005fa9c(0x22, k)` / `0x6005fb4d(0x22, k, 0, value)` for slot
   `k = (code - 0x59) * 32 + (variant & 31)`; no direct access to the settings
   block, and no private RAM table. Lab check: with the descriptor above, index
   0 and index 1151 round-tripped through the stock getter/setter and index
   1152 was refused.
3. **Persistence** is automatic: the E store is saved to `0x40080000` at
   power-off (E flag 1, content-compared) and read back at boot; the stub
   re-registers the descriptor after each boot.

Risks, ranked:

* The E store save's exact extent and trigger are read from the settings spec
  (whole `0x60000`, E 1) but not observed in the E139 lab (the save path is
  stood in). If only part of the store is saved, the tail would not persist.
* The real E store image may be fuller than a blank one; the stub's
  `a3 > 0x6285f000` check protects against overlapping records, but if the
  image is already that full there is no room.
* `K = 0x22` might be used by a future stock image record; the slot check
  protects the descriptor, not an image record of the same id.
* Without a `power:off` save the tail changes are lost, as any setting change.
* A crash before the save leaves the old valid flash image; that is safe.

## 7. Lab evidence (OM-Emu E139, `--nvram off`)

| Experiment | Result |
|---|---|
| registry dump `0x61ea55e0:0x5a0` | 55 entries, ids 0..0x77, type-1 capacities/offsets as §2.1 |
| descriptor dump `0xa26a3dc8:0x8000` | 2377 objects; tone entries as §1.2 |
| `power:off` with `trace:0x60024b47` | one hit, `S-SETSAVE (block)` |
| `call:0x60024ddf` on a blank block | `data_end = 0x3b0`, count 55 |
| accessor `0x600249f6(0x20, 16, 0x60098b80)` | record at block `0xffa40`, size 0x10 |
| restore callbacks `0x614c734e` with a new id | record `0x6a` appended (size 0x10→0x16), no descriptor created |
| E template record `{0x8eb9,1,2}` + `0x6005eea8` | descriptor `{0x8eb9,1,0x62857008}`; get 0 → set 3 → get 3 |
| E template record `{0x20,4,1,2,3,4}` + `0x6005eea8` | descriptor `{0x20,4,0x62857008}` (values zero-filled by the store walker) |
| hand-written descriptor `{0x22, 0x480, 0x6285f008}` (E store tail) | set index 0 = `0x1234`, index 1151 = `0xabcd`; getter reads both back; index 1152 returns 0 |

## 8. Confidence

| Claim | Confidence |
|---|---|
| schema format, elem size, 528 records / 0x25f0 bytes, copy to `0x623ea800` | high (parsed and matched against 2377 descriptors) |
| descriptor table layout, slot rule, getter/setter | high (code + lab calls) |
| registry template location and 12-byte entry format | high (static template matches the runtime table byte for byte) |
| `data_end` is the packed size, not an allocation bound | high (0x3b0 vs 0xff968 on the same block) |
| E/M stores are loaded from flash `0x40080000`/`0x400e0000` and validated by format + u16 sum | high for the load; the save is from the settings spec (D) |
| a schema record creates a store-backed property | high (executed: descriptor, get and set) |
| which record holds each tone setting's persisted bytes | medium-low (inferred from the callback writers) |
| the E store tail survives a camera power cycle | medium (design of the store; not observable in the E139 lab) |
| a 1152-index group can be added without breaking ids | medium-high for the property layer; the room in a real E store image is unverified |
