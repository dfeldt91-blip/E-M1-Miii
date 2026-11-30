# Highlight / Shadow / Midtones (H&S Control) — static probe

Status: **static reverse engineering plus authorized builds**. No patch was
installed or tested on camera by the assistant; the user performs all flashing.
User reports: `v2b00`/`v2c00` bootlooped; `v2d00` was built but not flashed;
`v2e00` boots but H/S/M values remain global; `v2f00` boots and gives each
profile independent saved H/S/M values, but the borrowed storage keys are live
camera settings (out-of-range starting values, no negative values, SCP OK-button
failure, and transient missing OSD icons), and H/S/M changes do not affect
rendering. `E1399999_PerProfileTone_v3000.BIN` replaces the borrowed keys with
ranked, signed-byte storage; it boots, stores/displays per-profile values, and
avoids the `v2f00` side effects, but H/S/M still has no rendering effect. Static
tracing then found the real capture-time path: a cached-pointer filler at
`0x60347dc8` that `v3000` never patched. `E1399999_PerProfileTone_v3100.BIN`
replaced that filler with an active-profile reader and also fixed two bugs in
the `v3000` direct-read helper. The user reports that it **boot loops**, so it is
camera-negative and do-not-use. `E1399999_PerProfileTone_v3200.BIN` is an
isolation build: it keeps only the two direct-helper fixes and leaves the
cached rendering filler stock. User report: boots, H/S/M varies per profile,
rendering still has no effect, and negative values are still broken (same as
`v3000`). The boot result **PROVES** the cached-filler patch caused the
`v3100` boot loop.

## Base

Official firmware `OLY_E_139_1600_0000_0000.BIN`, SHA-256
`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`.
Runtime base `0x60021020`; blob addresses below are runtime addresses.

---

## 1. H/S/M in the settings core (PROVEN)

| Logical name | SID | Registry record | Validator list | Property entry | Key | Default |
|---|---:|---:|---:|---:|---:|---:|
| TONE_CONTROL_LOW (Shadow) | `0x17e` | `0x604dcf58` | `0x604d957a` | `0x604e5388` | `0x3719` | 0 |
| TONE_CONTROL_HIGH (Highlight) | `0x17f` | `0x604dcf6c` | `0x604d9598` | `0x604e538c` | `0x3739` | 0 |
| TONE_CONTROL_MIDDLE (Midtones) | `0x2b2` | `0x604deab0` | `0x604d9be8` | `0x604e5858` | `0xefc9` | 0 |

All three validator lists are 15 signed 16-bit values `-7..+7`
(30 bytes, 2-byte elements). Property entries come from the table at
`0x604e4d90 + 4*sid`: field `+0` is the property key, field `+2` is the
converter index/pro defaults selector. For all three H/S/M entries, and for
every borrowed or candidate physical entry checked, field `+2` is `0`.

No converter records exist for `0x17e`, `0x17f`, or `0x2b2` in the property
converter region `0x6046aa94..0x60471000` (324 records × 60 bytes); the property
entries are plain global values. The separate GUI converter table listed above
is a different layer and is discussed in the sign-path section below.

### Generic accessors (PROVEN)

```text
0x602eeec8 / 0x602eeec5  u16 get(sid)   -> 0x602eeed1
0x602eef32 / 0x602eef16  u16 set(sid,value)
0x602eef7d               reset-to-default
0x602eefbb               get-default
0x602eeff9(sid,&index)   SID -> {property key, index}
0x602efd7c(key,index)    -> 0x6005fa9c property get16
0x6005fa9c(key,index,a0) property get16; a0=0 => lookup by key
0x6005fb1b(key,a1)       raw byte get into a1
0x6005fb4d(key,index,a1) raw byte set from a1
```

For SIDs `0..0x753` the SID-to-property lookup uses `0x604e4d90 + 4*sid`.
H/S/M use property index `0`.

`0x602eeed1` (get) and `0x602eef32` (set) contain a special RAM-table path
at `0xa262ac38`, but the branch is taken only when `sid == 0x1770`. H/S/M go
through `0x602eeff9` and the property layer. The SID setter `0x602eef32` calls
`0x6005fb4d` directly, so a property-key hook must intercept `0x6005fb4d` to
cover normal menu writes.

### Direct property-key readers (PROVEN calls; role INFERRED)

These call `0x6005fa9c` with the H/S/M property keys directly, bypassing the
SID accessor:

| Site | Keys | Likely role (INFERRED) |
|---|---|---|
| `0x602c31b5`..`0x602c31ed` | `0x3719`, `0xefc9`, `0x3739` | build metadata byte block |
| `0x6035aea5`..`0x6035aedb` | `0x3719`, `0xefc9`, `0x3739` | build capture-info struct |
| `0x6147cebd`..`0x6147ceef` | `0x3739`, `0xefc9`, `0x3719` | build metadata block |

They all use property index `0`. A SID-only hook would miss them.

The final xref pass found **no direct property-key call in the image pipeline
or EXIF**. Other numeric hits such as `0x605d1288` are absolute RAM addresses
or misaligned data, not property-key calls. The three sites above are real code
(`MOV key,d0` followed by `CALL 0x6005fa9c`); their values are copied into
snapshot fields whose downstream consumers are traced in section 2, including
control/tag records and EXIF parameter logging.

All nine calls (three per site group) use the same `CALL 0x6005fa9c,[d2,d3],12`
encoding. `v2f00` left them untouched, which directly explains the user's
"H/S/M do nothing when changed" result: the menu and persisted SID value
changed, but `C+0x68c5/6/7` and `0x625b9fba/bb/bc` stayed global. The `0x3000`
builder patches exactly those nine call instructions to a helper that maps the
logical key to the active profile's physical key and then tail-calls the original
property getter. This is deliberately narrower than hooking `0x6005fa9c`
itself, which caused bootloops in `v2b00`..`v2e00`.

---

## 2. Confirmed H/S/M reads/writes outside the settings core

### Generic getter reads (PROVEN call sites)

`0x60d00909(d0=SID, a0=out)` is a generic getter with SID caches at
`0x6233f780`/`0x6233fa00`/`0x6233fc80` and a callback table pointer at
`0x6233f77c`. Confirmed call sites:

| Site | SIDs read |
|---|---|
| `0x60e1bf05`, `0x60e1bf15`, `0x60e1bf22` | `0x17f`, `0x17e`, `0x2b2` |
| `0x60e217ad`, `0x60e217ba`, `0x60e217c7` | `0x17f`, `0x2b2`, `0x17e` |
| `0x60e60d1a`, `0x60e60d27`, `0x60e60d34` | `0x17f`, `0x17e`, `0x2b2` |
| `0x60e60ed1`, `0x60e60ede`, `0x60e60eeb` | `0x17f`, `0x17e`, `0x2b2` |

These look like UI/state display or comparison paths. None was traced into the
image pipeline.

#### Cache behaviour (PROVEN)

`0x60d00909` has a cache-hit branch that returns before either callback site:

```text
60d0096d  MOVHU (a0),d1         ; cached SID
60d0096f  CMP d0,d1
60d00970  BNE 0x60d0097b        ; miss -> callback path
60d00972  MOV (4,a0),d0         ; cached value
60d00977  MOV d0,(a0)           ; *out = cached value
60d00978  CLR d0
60d00979  BRA 0x60d009bf        ; return
```

The skipped callback sites are `0x60d00980` and `0x60d009af`. Therefore a
cache hit bypasses the property getter entirely.

The miss path is also resolved:

```text
0x60d00894 -> 0x608a8852 creates object at 0x621c97e4
              vtable 0x60b6a654, +8 = 0x608a8ccf
0x60d00980 / 0x60d009af -> CALLS (vtable+8) = 0x608a8ccf
0x608a8ce5 -> 0x608d57a2 -> 0x602ca6a5 -> 0x602cb8f4
0x602cb916 / 0x602cb93d / 0x602cb956 -> 0x602eeec8
0x602eeec9 -> 0x602eeed1 -> 0x602eeff9 -> 0x602efd7c -> 0x6005fa9c
```

For H/S/M this chain reaches the property getter at `0x6005fa9c`. The
direct-RAM shortcut in `0x602eeed1` applies only to `sid == 0x1770`.

### Snapshot fields, control records, and logging (PROVEN consumers; tag naming INFERRED)

The three direct property readers write into a large capture/state struct `C`:

| Location | Meaning | Key / SID | Store site |
|---|---|---|---|
| `C+0x68c5` | LOW / Shadow | `0x3719` / `0x17e` | `0x602c31c4` |
| `C+0x68c6` | HIGH / Highlight | `0x3739` / `0x17f` | `0x602c31ed` |
| `C+0x68c7` | MID / Midtones | `0xefc9` / `0x2b2` | `0x602c31da` |

A second writer stores the same values to absolute RAM bytes:

| Address | Meaning | Store site |
|---|---|---|
| `0x625b9fba` | LOW / Shadow | `0x6035aeb2` |
| `0x625b9fbb` | MID / Midtones | `0x6035aec8` |
| `0x625b9fbc` | HIGH / Highlight | `0x6035aedb` |

No direct read xrefs for `0x625b9fba/bb/bc` were found; alias-based consumption
is **INFERRED** and unobserved.

Confirmed copy/read sites:

| Site | Action |
|---|---|
| `0x602c493f..0x602c4a13`, `0x602c4b87..0x602c4b9c` | copy cached `C+0x68c5/6/7` into output offsets `+0x26/+0x28/+0x27` |
| `0x60411db9..0x60411ebc` | copy source offsets `+0x26/+0x28/+0x27` into `C+0x68c5/7/6` |
| `0x6041dc93..0x6041dd8b` | sign-extend cached bytes into `u16` words; set a flag if any is nonzero, with fallback mode logic |
| `0x6041f2b6..0x6041fdbf` | control-ID consumer; writes signed values to destination `+0xcaa/+0xcb2/+0xcba` |
| `0x6147cebd`, `0x6147dae9`, `0x6147f5a0` | second metadata snapshot/read family |
| `0x615f8304`, `0x615f87e5` | flag-gated EXIF-parameter logger reads (see below) |

Strongest consumer found so far is the control/tag builder in function
`0x6032b0ce..0x6032cb53` (wrapper `0x60329884..0x60329889`). At
`0x6032b634..0x6032b67c`, records are written at `(8,SP)+0xca8`:

```text
0x8301 <- i16[C+0x68c6] HIGH, signed value at +0xcaa, min -7, max +7
0x8302 <- i16[C+0x68c5] LOW,  signed value at +0xcb2, min -7, max +7
0x8303 <- i16[C+0x68c7] MID,  signed value at +0xcba, min -7, max +7
```

The 16-bit control-ID consumer at `0x6041fc63` maps the same three IDs and
writes the signed values to `+0xcaa/+0xcb2/+0xcba`. `0x6043ab28` validates
control IDs `0x8300..0x8304`, and `0x6043a458` restricts the wider ID space to
`0x8100..0x84ff`. This is **PROVEN** evidence that `0x8301/0x8302/0x8303` are
image-processing control IDs.

Emission at `0x6032b5de..0x6032b622` is allowed for mode words
`{3,4,5,6,0x4c,0x4d,0x59,0x5a,0x24,0x25}`; otherwise `0x604105c7` is called
with `C+0x65e7` and emission happens only if the result is `>0`.

MakerNote/EXIF tag naming remains **INFERRED**: ExifTool's public Olympus
MakerNote IDs do not include these values. A direct call from these records into
a tone-curve or imgpro stage is also **UNPROVEN**; the records and their
consumers are proven, but the final rendering effect is not.

### EXIF parameter logging (PROVEN from strings and call shape)

Two flag-gated logger paths read the cached fields:

```text
0x615f8168, called from 0x6147da8c
  if byte 0x6238f828 >= 1:
    BGE 0x615f8171 tail-branches to logger body 0x615f8176
    header "exifparam"
    0x615f8304 HIGH / 0x615f8316 MID / 0x615f8328 LOW
    names "mode_tone_control_high/middle/low"

0x615f86e9, called from 0x6147f4d7
  if byte 0x6238f828 >= 1:
    BGE 0x615f86f2 tail-branches to logger body 0x615f86f7
    header "TPC RAW PARAM->exifparam"
    0x615f87e5 LOW / 0x615f87f7 MID / 0x615f8809 HIGH
    same three names
```

The full xref scan found no additional callers or branch entries for these two
loggers. `0x6147f577..0x6147f614` is a writer for the
`play_exif_send_pc_set_tone_control` in/out path, not a value consumer.

### Writes / change queue (PROVEN telemetry; not a settings writer)

`0x60137783(d0=SID, d1=value)` writes `{SID, value}` into a RAM queue around
`0x620af1b4`/`0x620af1c4` and calls the installed callback at
`0x620af1cc` (`CALLS (a0)` at `0x601377c0`). Confirmed calls:

| Site | SID |
|---|---|
| `0x6013ca16` | `0x17e` |
| `0x6013ca47` | `0x17f` |

The statically installed callback set comes from `0x60137992` / `0x60137a0a`:

```text
0x6017142d 0x60171456 0x6017147f 0x601714ab
0x601714d4 0x60171500 0x60137b05 default 0x600233d3
```

These read hardware/telemetry sources such as `0x9b0006c0/c4/d0/d4`,
`0x98e0009c >> 5`, and `0x9890014c`; the dump path `0x60137853` calls
format/log helpers `0x60024012`, `0x60024042`, `0x6002405c`, `0x600236fa`.
No chain from `0x60137783` to `0x602eef32`, `0x6005fb4d`, or any property
setter was found. This is **PROVEN for the statically enumerated callback
set**; dynamic replacement of `0x620af1cc` is **UNPROVEN**. No equivalent
confirmed `0x2b2` write path was found.

### Strong call-shape reads (PROVEN call shape, callee not fully decoded)

| Site | SIDs | Notes |
|---|---|---|
| `0x60e26717`, `0x60e2672b`, `0x60e2673f` | `0x17f`, `0x17e`, `0x2b2` | virtual getter via object from `0x608a8852`; values passed to `0x60ed18cd` |
| `0x60eaa80b`..`0x60eaa8dc` | all three | same getter pattern; values mapped via `0x60e08ee0` |
| `0x6097faa7` | `0x17f` | virtual call, compares returned value |
| `0x60413eb7` | `0x17e` | trace argument only; `0x17e` is stored at `(8,SP)` before the `rec_file.c` logger call `0x60422f0b` |

`0x60413eb7` is now **rejected** as a H/S/M read. `0x17e` is written as a trace
argument at `(8,SP)` immediately before `0x60422f0b`; the string passed to that
call is `rec_file.c` (`0x60546f60`), and the surrounding code is the REC trace
logger. The `0x600514ac` call inside `0x60422f0b` is a generic logger accessor,
not a tone-stage read.

Many other `MOV 0x17e/0x17f/0x2b2,d0` hits are log arguments, descriptor
constants, index-to-SID tables, or UI binding object metadata, not value reads.

---

## 3. Why H/S/M is global today (PROVEN)

Picture Mode identity is a compound assembled from the component table at
`0x60469774` (144 entries × 34 bytes, sentinel `0xc80`):

```text
0x60469ca2 = { 0x006f, 0x06af, 0x0c80, ... }   // 0x6f + FILTER
```

H/S/M SIDs are **not** components of `0x6f`, nor of any other component row.
The mode getter `0x602cb8f4(0x6f)` builds that two-component compound and
reverse-maps it through `0x602dc296` to a GUI value using the 26 × 64-byte
validator list at `0x604bc4f4` and ALT list at `0x604ae834`
(GUI values `7,0,1,2,5,3,6` for the seven stock slots).

Mode-switch/apply code:

```text
mcon down/up 0x602cb5f9 / 0x602cb74c
  -> current compound 0x602cbb47
  -> reverse lookup 0x602dc296
  -> validator step 0x602dbed0 / 0x602dbf0b
  -> generic setter 0x602cc1df -> 0x602cbb10 (write components)
```

There is **no generic “snapshot all components into a per-mode bank”** routine.
Per-mode behaviour is implemented with dedicated SIDs per mode plus dedicated
per-mode handlers.

The 64-entry mode handler table at `0x604965b4` selects 25 distinct handlers.
Every handler was disassembled; **none references `0x17e`, `0x17f`, or
`0x2b2`**. That is the direct static reason H/S/M stays global.

---

## 4. Existing per-mode machinery and storage (PROVEN / INFERRED)

| Item | Address |
|---|---|
| Mode handler jump table | `0x604965b4` |
| Per-mode value collector | `0x602da9c4(bank, mode, &struct)` |
| Per-mode value applier | `0x602db0b7(bank, mode)` |
| Banked get dispatcher | `0x602cd78b(group, type, sid)` |
| Banked set dispatcher | `0x602cd7a4(group, type, sid, value)` |
| Getter function-pointer group | `0x60470578` |
| Setter function-pointer group | `0x60470590` |
| `0x6f` converter record | `0x6046b1d8` → `0x602d7d30`, `0x602d9be5` |

`0x602d7d30` reads the current `0x6f` GUI mode and calls
`0x602db0b7(0, mode)`. The bank argument is `d0`, mode is `d1`; callers with
`d0=1` apply the per-mode stored bank rather than the current bank.

### Property arrays relevant to per-mode storage (index math PROVEN; semantics INFERRED)

```text
0x8b54  get 0x602ef3b7(sid)              set 0x602ef3dd(sid,value)
        index = sid; property object pointer at RAM 0x62124d78
        This is a simple current-value property, not a per-slot bank.

0x8b64  get 0x602ef365(sid,slot)          set 0x602ef38e(sid,slot,value)
        index = slot*0x754 + sid; property object pointer at RAM 0x62124d74
        Used by per-mode handlers, e.g. 0x602d566c..0x602d5744.

0x85d4  get 0x602ef334(sid,bank,slot)
        index = bank*0xea8 + slot*0x754 + sid
        Copy loops: 0x602ef2bc (0x85d4 -> 0x8b64),
                    0x602ef2f8 (0x8b64 -> 0x85d4).
```

`0x602ef557` / `0x602ef601` are simple RAM-table get/set at
`0x62127214 + 4*sid`; they are **not** the banked property accessor.
This corrects the earlier `0x8b54` “banked” interpretation.

#### Slot capacity (PROVEN) — `slot = G` is rejected

External `{key,count}` descriptors:

| Address | Key | Count | Meaning |
|---|---:|---:|---|
| `0x600a2c0c` | `0x85d4` | `0x8598` | `9 * 0xea8` = 9 banks × 2 slots |
| `0x600c4510` | `0x8b54` | `0x076c` | `0x754 + 0x18` |
| `0x600c62c4` | `0x8b64` | `0x0ed8` | `2 * 0x754 + 0x30` |

So `0x8b64` allocates only slots `0` and `1`; `slot = 2` starts at index
`0xea8`, beyond the declared array. `0x85d4` allocates 9 banks × 2 slots.
Stock initialization at `0x602db61e..0x602db62f` writes only slots `0` and
`1`; the bank copy loops at `0x602ef2bc`/`0x602ef2f8` span exactly `0xea8`
entries. The table-driven callers at `0x602db84d` also contain no slot byte
`>= 2` for H/S/M — all three H/S/M SIDs are slot `0` in outer tables `3`, `4`,
and `5`.

No decoded instruction passes the GUI `G` from `0x602cb8f4(0x6f)` as `slot` to
`0x602ef334`/`0x602ef365`/`0x602ef38e`. Using `slot = G` for seven profiles
would write outside the declared property array. **Option A as previously
stated is rejected.**

`bank = G` is also not justified: `0x85d4` banks `1..8` are mapped to SIDs
`0xbb8..0xbbf` at `0x602d5ccf`, i.e. camera-mode banks, and all 9 banks are
initialized from `0x8b64` at `0x602db6eb..0x602db701`.

#### Persistence infrastructure (PROVEN chain; power-cycle UNPROVEN)

The `0x85d4`, `0x8b54`, and `0x8b64` backing pointers are class-7 RAM
(`0x6241e800..0x6245e7ff`):

```text
0x85d4 -> 0x6241ef1c
0x8b54 -> 0x62440630
0x8b64 -> 0x624423e0
```

Raw writes through `0x6005fc0a` set dirty byte `0xa26b9ffa`
(`0x6005fc78`/`0x6005fdbb`). The commit chain is:

```text
0x600604d4 checks 0xa26b9ffa
  -> 0x6005cb1b -> 0x6005c372
     -> 0x6005c6c2(bank 1..28, sub 0..1)
        -> 0x60022627 -> 0x60022948 ERASE -> 0x600227da WRITE
```

Strings `"ERASE"`, `"WRITE"`, `"erase_error_status :"`, and
`"write_error_status :"` are installed in that path. This proves a concrete
dirty-byte-to-flash commit mechanism; actual power-cycle survival remains
**UNPROVEN** statically.

---

## 5. Candidate design: per-profile H/S/M

Requirement: H/S/M is stored separately for each picture profile. Example:
Monochrome has one `{low,high,mid}` triple and Vivid has another. The user
does not require a specific storage mechanism, only that switching profiles
selects and applies that profile's saved values. Persistence across power
cycles is assumed.

### Rejected: data-only component-list extension

Adding `0x17f,0x2b2,0x17e` to the `0x6f` row
(`{0x6f,0x6af,0x17f,0x2b2,0x17e,0xc80}`) is **not sufficient** and is likely
harmful:

1. The compound now contains live H/S/M values, so reverse lookup against the
   64-byte validator entries will fail whenever H/S/M is non-zero.
2. Mode switching would write whatever H/S/M values are in the validator slots,
   but the H/S/M menu still edits the global SIDs, so user edits would not
   persist per profile.
3. It does not add H/S/M to the mode handlers in `0x604965b4`.

### Preferred: property-key virtualization (static-validated, camera-untested)

Because H/S/M is ultimately identified by three unique property keys, the
broadest hook point is the property layer rather than the SID layer.

1. Get the active profile `G` from `0x602cb8f4(0x6f)`. It reads only components
   `0x6f` and `0x6af`, so it should not recurse into H/S/M.
   The raw GUI values `{7,0,1,2,5,3,6}` are **PROVEN** as a u32 array at
   `0x604ae834`. Mapping them to Option-B table indexes `0..6` is our own
   implementation choice, **not** a stock mapping; it is not the
   `0x8b64`/`0x85d4` `slot` dimension (see capacity rejection below).
2. Hook property get/set for keys `0x3719`, `0x3739`, `0xefc9` (index `0`) and
   translate to a per-profile physical key `P[G][key]`:
   - getter: `0x6005fa9c` / wrapper `0x602efd7c`
   - raw byte get: `0x6005fb1b` (rare; not used by the normal SID setter)
   - setter: `0x6005fb4d` (called directly by `0x602eef32`)
   This covers the generic SID path, the three direct property-key metadata
   readers, and the UI getter miss path (traced to `0x6005fa9c`).
3. Handle the separate cache layer:
   - `0x60d00909` caches SID values at `0x6233f780`/`0x6233fa00`/`0x6233fc80`;
     a cache hit **PROVEN** returns before the miss callback and bypasses the
     property getter. Smallest proven patch: change one byte at `0x60d00969`
     from `0xc3` (`BLE 0x60d00980`) to `0xca` (`BRA` to the same miss path).
     This forces every enabled lookup through the miss callback and avoids
     stale values. Main-block file offset: `0xcdf949`. No profile-switch patch
     is then required.
   - `0x60137783` is **PROVEN** to be a telemetry/change queue, not a settings
     writer; do not rely on it to reach the property setter.
4. If patching the property layer is undesirable, the narrower alternative is
   to hook the SID accessors (`0x602eeec8`/`0x602eef32`, including dispatcher
   pointers at `0x6047057c`/`0x60470594`) **and** patch the three direct
   property-key sites plus the `0x60d00909` cache path. With the corrected
   setter path, however, the property-key pair is sufficient for all traced
   H/S/M paths; global exhaustiveness remains **INFERRED**.

#### Storage options

- **Option A (REJECTED):** use per-slot property `0x8b64` via
  `0x602ef365(sid,slot)` / `0x602ef38e(sid,slot,value)` with `slot = G` and
  `sid = 0x17e/0x17f/0x2b2`. Rejected: `0x8b64` declares only slots `0` and
  `1`; `slot = 2..6` writes past the declared property array, and no stock
  code maps GUI `G` to `slot`. `bank = G` is also rejected because `0x85d4`
  banks `1..8` are camera-mode banks. This supersedes both the earlier
  `0x8b54` suggestion and the earlier "fewest new records" framing.
- **Option B (selected for `0x3000`):** allocate 21 physical property SIDs/keys
  and have the SID and property-key hooks translate `P[G][]`. The first 21 pairs
  tried in `v2f00` were:
  ```text
  0x001e/0x8ef1 0x0025/0x8461 0x0029/0x8601 0x002b/0x8541
  0x002e/0x8ca1 0x0039/0x87f2 0x0045/0x8ce1 0x0057/0x8e61
  0x0058/0x88f9 0x006a/0x8ec1 0x006c/0x8a71 0x006d/0x8f31
  0x0074/0x9511 0x00a0/0x9981 0x00a8/0x9a12 0x0105/0x92b2
  0x0108/0x92e2 0x0109/0x92f1 0x010f/0x30a1 0x0115/0x2871
  0x011c/0x4fc1
  ```
  Their property entries are at runtime `0x604e4e08..0x604e5200`
  (file `0x4c4de8..0x4c51e0`), and all 21 converters/defaults are `0`.
   **Rejected after the `v2f00` camera report**: several are unsigned or 16-bit
   and are live camera settings.

  The `0x3000` table is profile-major, `{low,high,mid}`:
  ```text
  0x006e/0x8fc1 0x0732/0xb9a1 0x0736/0xb9f1 0x06f3/0x9d29
  0x06f5/0x9d59 0x0714/0x67a9 0x0433/0xeba1 0x0704/0x9f21
  0x0733/0xb9b1 0x0744/0x5381 0x0432/0xeb91 0x059f/0x4be1
  0x05c5/0x19b1 0x0575/0x53d1 0x025f/0xe991 0x06e7/0x97d1
  0x06a4/0x81f1 0x0731/0xb991 0x033c/0x8b71 0x0472/0x5371
  0x057b/0x5951
  ```
  All 21 are unique, disjoint from the logical H/S/M SIDs and keys, disjoint
  from the rejected `v2f00` draft set, converter `0`, signed 8-bit, and have a
  clean `count=1`/`default=0` descriptor. A linear MN103 decode of the stock
  runtime found **zero** decoded `imm16`/`imm32` references to each physical
  key; decoded immediate references to the physical SIDs are `2..11` and were
  ranked lowest among eligible pairs. Exact backing addresses and absence of
  data-only consumers remain **INFERRED**.

#### Option B persistence validation (PROVEN)

Descriptor parser correction: `0x6005d862` returns `(key & 3) or 4` as the
alignment, not a count-derived value. With that correction, the class-7
descriptor source `0x600a1b24..0x600cb4dc` contains 1096 records. All 21
candidate keys **and** the three H/S/M keys already have `count=1` class-7
descriptors, backing base `0x6241e808`, class 7 by `0x6005f97d`, and therefore
set dirty byte `0xa26b9ffa` at `0x6005fc78`. The commit chain
`0x600604d4 -> 0x6005cb1b -> 0x6005c372 -> 0x6005c6c2 -> 0x60022627 -> ERASE/WRITE`
applies. No descriptor patch is needed.

No backing collisions were found among the checked keys across the parsed
descriptors. Width follows `key & 7` in `0x6005fc1c..0x6005fc26`: `2` means
16-bit, otherwise 8-bit. The existing H/S/M keys are signed 8-bit and already
represent `-7..+7`, so the replacement keys must also be signed 8-bit:
`(key & 0x100) != 0` and `(key & 7) != 2`. The `v2f00` failures showed that
unsigned and 16-bit borrowed keys are unsafe; the builder now rejects them.
It also requires a clean `count=1`/`default=0` descriptor, converter `0`, no
reuse of the rejected draft set, zero decoded immediate key xrefs, and at most
11 decoded immediate SID xrefs. Raw byte-pattern scans were abandoned because
they produce many false positives in a 27 MB image; decoded MN103 immediates
are used instead.

Option A is rejected by descriptor capacity and by the lack of any GUI-to-slot
mapping. Option B avoids overloading an existing property array and has
**PROVEN** static persistence. It still requires a validated translation table
and remains **camera-unproven**.

### `v2f00` result and the `0x3000` correction

`v2f00` proved that the SID-layer translation gives each profile independent,
persisted menu values, but it borrowed live camera property keys. The user
reported out-of-range starting values, inability to set negatives, an SCP OK
button failure, and transient missing OSD icons. Those are consistent with
unsigned/16-bit backing on the borrowed keys; the signed-byte key constraints
are now part of the builder's table validation.

`v2f00` also left the nine direct property-key readers untouched, which
explains why H/S/M changes did not affect rendering. The `0x3000` builder keeps
the proven SID-layer hook sites and additionally patches those nine
`CALL 0x6005fa9c,[d2,d3],12` sites to a narrow helper at `0x600d6500`. The
helper reads the active GUI profile through the unpatched SID getter, maps it
with the same `PROFILE_MAP`, substitutes the active physical key, and tail-calls
the original property getter. It does not hook the shared property getter
entry point, which is the pattern that bootlooped in `v2b00`..`v2e00`.

The `v3000` rendering effect remained **INFERRED** until the user reported that
it still did nothing. Static tracing then proved that rendering does not use
the nine direct property-key reads. It uses a cached-pointer path: the 36-record
table at `0x604f12e4` binds keys to RAM cells, the walker at `0x60347b7d` fills
those cells via `0x6005fa72`, and the filler at `0x60347dc8` copies the cached
H/S/M values into struct offsets `+29/+30/+31`. `v3000` left that filler stock.

Two bugs in the `v3000` direct-read helper were also found: it called the SID
getter with the property key instead of SID `0x6f`, and it computed a `2*p+tone`
table index instead of `3*p+tone`. Both are corrected in `0x3100`.

The `0x3100` build used the same replacement table and passed static checks,
but the user reports a **boot loop**. It is camera-negative and do-not-use. The
leading **INFERRED** cause is re-entry into the property machinery from
capture/setup context: both the new cached-filler helper and the corrected
direct-read helper call the SID getter for profile `0x6f` on paths that were
previously stock. Stack masks and return adjustments were checked and are
consistent.

`0x3200` isolated the variables. It keeps the two direct-helper fixes and
leaves `0x60347dc8` stock. Static checks passed, output SHA-256
`377cbc8ac5c0a0c0bc32983ba4b9b403237e0b93cb6661ccaa6bda4a43c217b1`. The user
reports that it **boots**, so the cached-filler patch is **PROVEN** to be the
cause of the `v3100` boot loop; the corrected direct-read helper is safe to
boot. H/S/M still varies per profile, and rendering still has no effect.

Negative values remain broken and were also broken in `v3000`, so this is not a
`v3200` regression. Trying a negative value makes the curve graphic blank;
after setting the blank value, live view shows `+254` and `25`, SCP shows `+2`
for all three, and the curve editor shows blank. `+254` is the unsigned byte
form of `-2`, so at least one UI path is reading the replacement physical key
as unsigned. The static "signed 8-bit" key filter is therefore insufficient for
these entries; exact sign handling remains **UNPROVEN** and needs a separate
fix before negative H/S/M can be considered supported.

#### Static sign-path findings (not yet a fix)

The canonical property getter is sign-correct for the selected keys
(**PROVEN**). `0x60060140(key,index,out)` tests `BTST 8,d3`; when bit 8 of the
key is set and `(key & 7) != 2`, it reads a byte with `MOVBU (d2,a0),d0` and then
`EXTB d0`. All 21 replacement keys satisfy both conditions, so
`0x6005fa9c -> 0x60060140` returns `-2` as `0xfffffffe`, not `+254`.

The canonical setter also writes the right byte (**PROVEN**).
`0x6005fc0a` narrows the stored value with `MOVBU d1,(a2)` /
`MOVBU d1,(d2,a0)`; `-2` is written as `0xfe`. The SID miss path
`0x602eeec8 -> 0x602eeed1 -> 0x602eeff9 -> 0x602ef249 -> 0x602efd7c` only
zero-extends the key/index before calling that getter, and the generic cache
stores/reads a full word (`0x60d009a5` `MOV d2,(4,a3)`, `0x60d00972`
`MOV (4,a0),d0`), so neither path truncates the sign (**PROVEN**).

The nine direct property-key sites redirect by `v3200` now call the signed
getter through `PROPGET_STUB` and store only the low byte into
`C+0x68c5/+0x68c6/+0x68c7` (**PROVEN**). Several downstream consumers correctly
sign-extend those bytes with `EXTB`/`EXTH` (`0x6032b634..0x6032b67c`,
`0x6041dc93..0x6041dd8b`, `0x6041fc63..`, `0x615f8304..0x615f8333`).

The cached-snapshot copy layer is now **PROVEN not to be the sign bug**.
`0x602c493f` and `0x602c4b87` load `C+0x68c5/+0x68c6/+0x68c7` with `MOVBU` and
store the same byte to snapshot offsets `+0x26/+0x27/+0x28`; the byte store
truncates back to `0xfe`, so inserting `EXTB` would be a semantic no-op. The
sole decoded reader of those snapshot fields, `0x60411db9..0x60411ebc`, is also
byte-to-byte. Decoded xrefs are exhaustive for direct references; alias-based
access remains **UNPROVEN in principle** but is not a viable patch point. The
absolute byte cells `0x625b9fba/bb/bc` are written at
`0x6035aeb2`/`0x6035aec8`/`0x6035aedb` and have no direct readers; their
downstream role is **INFERRED** only. Patching any of these sites is
**REJECTED**.

The earlier GUI-converter hypothesis is also resolved and **REJECTED**. The
H/S/M GUI descriptor records at `0x604da438` indexes 552, 553, and 902 do have
type byte `4` and signed `u16` tables (`0x604d957a`, `0x604d9598`,
`0x604d9be8`) containing `-7..+7`, but their `+8` pointer is `0`. `0x602dbfba`
returns the original value when that pointer is null, so those tables are not
applied to the returned H/S/M value (**PROVEN**). The separate property
converter region `0x6046aa94..0x60471000` is not involved.

The GUI formatter path is now **PROVEN sign-correct and rejected as the root
cause**. Dispatcher `0x60e5ff67` compares the active SID from `*(a0+0x62c)` to
`0x17f`, `0x17e`, and `0x2b2` and calls `0x60e60cce` only for those three;
everything else goes to `0x60e60eb4` (**PROVEN**). `0x60e60cce` reads SIDs
`0x6f`, `0x17f`, `0x17e`, and `0x2b2` through `0x60d00909` as full 32-bit words,
then encodes sign and magnitude: positive stores sign `1` plus the raw low byte,
negative stores sign `2` plus `UDF00 -1,d0` (magnitude), with flags
`0x10000`/`0x20000` (**PROVEN**). A correct input `0xfffffffe` therefore records
`-2`, while an already-unsigned input `0x000000fe` records `+254`. The formatter
is a revealer of the unsigned value, not its creator. A formatter-side sign
trampoline is **REJECTED**: it would mask one symptom, would not fix the curve
path, and would reinterpret any legitimate `0xfe` word as `-2`.

The curve editor symptom is consistent with the same unsigned value.
`0x60e217d2..0x60e217f9` reads full-word cache values and calls
`0x60e225d9`, which compares them to full-word keys in the table at
`0x611f4898` (**PROVEN**). That table maps `0xfffffff9..0xffffffff` to curve
points `5..7`, `0` to `7`, and `0x1..0x7` to ascending ranges. A correct `-2`
(`0xfffffffe`) matches the negative row; `+254` (`0x000000fe`) matches no row,
so no points are written and the curve is blank (**INFERRED** widget mapping).
The SCP display of `+2` is **INFERRED** to come from the formatter's
sign/magnitude representation; final widget ownership remains **UNPROVEN**.

The generic SID getter/cache path itself is **PROVEN not to be the source** of
`+254`. Its body is byte-identical between stock and `v3200`. Cache entries are
8 bytes: `+0` is a `u16` logical SID key and `+4` is a full 32-bit value. On a
hit, `0x60d00972` loads that full word and no byte truncation occurs; on a miss,
`0x60d009a5` stores the callback's full word into `+4`. The `v3200` hook remaps
only logical `0x17e/0x17f/0x2b2` to signed-byte physical keys, for which
`0x60060140` sign-extends `0xfe` to `0xfffffffe` before the value reaches the
cache. The property-table `+2` word is an index, not a sign descriptor. Sign-
conditioned stubs at the hit and miss return points are byte-feasible, but are
**REJECTED** as redundant and unproven. No per-H/S/M-write cache invalidation
was found (**INFERRED**), which affects freshness across profile changes but
not sign correctness.

`0x6005fb1b` is a generic raw byte-array copy (`MOVBU (a0),d0` /
`MOVBU d0,(a2)`), not an H/S/M-specific getter (**PROVEN**); its callers include
`0x6005e0d3`, `0x601a2b57`, `0x602dca5f`, `0x602efdbd`, `0x60427669`,
`0x60665b54`, `0x607efd96`, `0x61462d06`, and `0x615d3f79`. Patching it
globally would be unsafe, so it is **REJECTED**.

**Final decision:** the cached copy layer, GUI converter tables, canonical
getter/setter, SID cache, GUI formatter, and curve table are all sign-correct
on the traced paths. No instruction site that turns `-2` into `0x000000fe`
was found; alias/dynamic consumers and final GUI widget ownership remain
**UNPROVEN**. No acceptable low-risk sign-only patch exists from this evidence,
so **no `v3300` firmware build was made or delivered**.

---

## 6. Open items before any build

1. ~~Confirm whether `0x60413eb7 -> 0x60422f0b -> 0x600514ac` is the real image
   pipeline consumption point.~~ **Rejected**: this is the `rec_file.c` trace
   logger; `0x17e` is only a trace argument.
2. ~~Decide the implementation mapping from raw GUI values
   `{7,0,1,2,5,3,6}` to Option-B table indexes `0..6`.~~ Fixed as
   `(1,2,3,5,6,4,6,0)`; this is our own table, not a stock mapping. Class-7
   persistence is **PROVEN** statically; actual power-cycle survival is
   **PROVEN by `v2f00` camera report** for the borrowed-key table and remains
   **UNPROVEN** for the replacement inert-key table until retested.
3. ~~Verify the `0x60d00909` cache callback path and the `0x60137783` write
   queue.~~ Cache hit bypass and miss chain are **PROVEN**; `0x60137783` is
   **PROVEN** telemetry only for the static callback set. Dynamic callback
   replacement remains **UNPROVEN**.
4. ~~Decide Option A vs Option B.~~ Option A is **REJECTED**; Option B is the
   only remaining low-risk static candidate.
5. ~~Only then propose a probe build; the user performs all flashing.~~ Several
   probe builds have been created; the user performs all flashing.
6. Identify the precise, narrow picture-mode switch event before adding SD file
   I/O; validate FS/mount/task preconditions at that site. No SD-file layer is
   used by `0x3200`; storage stays in the stock class-7 property system.
7. ~~Confirm on camera whether `0x3200` boots.~~ It boots, so the
   `0x60347dc8` cached-rendering patch is **PROVEN** to be the `v3100` boot-loop
   cause and remains **REJECTED**.
8. ~~Fix negative H/S/M values before considering this feature complete.~~
   **Closed with no safe build.** The replacement keys wrap to `+254` for `-2`
   on camera, but all decoded read paths are sign-correct and no low-risk
   sign-only patch is PROVEN. `0x3300` remains reserved for a narrow sign-only
   fix with `--direct-only`; no `v3300` was built. The separate seven-slot route
   is documented in `docs/V3300_ROUTE_RESEARCH.md` and must not be conflated
   with this H/S/M track.

---

## 7. SD-card settings file — static feasibility

### Reusable SD/file APIs (PROVEN)

The firmware has a generic `fileif_*` layer with many stock callers:

| API | Address |
|---|---:|
| `fileif_fopen` | `0x6066cbc3` |
| `fileif_fclose` | `0x6066cbcc` |
| `fileif_fwrite` | `0x6066cc48` |
| `fileif_fread` | `0x6066cd52` |
| `fileif_fseek` | `0x6066ce4a` |
| `fileif_filesize_get` | `0x6066d84f` |
| `fileif_exists` | `0x6066de61` |
| `fileif_remove` | `0x6066cf88` |
| attributes get/set | `0x6066d403` / `0x6066d4b7` |
| path formatter | `0x6066de24` |
| mount/unmount/format | `0x6066dafc` / `0x6066db74` / `0x6066dc63` |

`0x6066cbc3` clears `d0` and calls open core `0x6066df5f`. The core selects a
direct backend `0x6067c22f` when state is `0`; otherwise it allocates an
`0x80`-byte request and queues command `0x10001` through `0x60054b45`. Queue
IDs include `0x10001` open, `0x10002` close, `0x10003` write, `0x10004` flush,
`0x10005` read, `0x10008` seek, and `0x1000a` remove.

The media table at `0x6079200c` contains `{0,"sd","SD Card Media 1st SLOT"}`,
`{1,"sd2","SD Card Media 2nd SLOT"}`, and `{0xff,"unknown",...}`. Selected
media is stored at `0x61e80890`.

### Stock readers found, but none is a settings parser

| Reader | Address | What it does |
|---|---|---|
| Debug `filetest` | `0x6066b582` | formats `%c:\%s`, uses `TESTFILE.BIN`, exercises fopen/read/write/seek/remove |
| DCF PS-data | `0x6064db3e` | opens DCF node, reads `0x200` bytes, validates `OLPS` magic, parses LE32 fields |
| `C:\WEV_CFG.txt` | `0x613d8590` | TTCP/Wi-Fi throughput diagnostics, not key/value settings |
| DSP/calibration CSVs | various | `\PRM\SPLIGHT1.CSV`, `DSCPRM%02d\...PRMDT.CSV`, etc. |

No stock `.CFG`/`.INI` key/value settings loader and no picture-mode settings
file reader was found. This is **PROVEN** for the scanned strings/call sites;
a hidden or dynamically named reader remains **UNPROVEN**.

### Custom precedent (PROVEN in existing mod tooling)

`tools/patch_looks.py` already implements an SD loader:

```text
Hook:       0x6081795c in HLS_EVENT task loop
Stock call: cd 7c 00 f0 24 -> dispatch 0x608179d8
Resume:     0x60817961
Trigger:    event 0x02000100 (shutter half-press / TRIG1)
Guard:      TRIED halfword at 0xa1e8a13e, once per power-on
APIs:       fopen 0x6066cbc3, malloc 0x600237bd,
            fread 0x6066cd52, fclose 0x6066cbcc
File:       C:\EM1MOD\LOOKS.BIN
Format:     "EM1L", u8 version=1, u8 count=6, u16 0,
            6 x 60 bytes of look data
RAM:        copies to uncached 0xa... alias; pointer/magic in
            0x61e83150/90/b4/cc + 2
```

The tool notes that writing into firmware sections restarted the camera in
firmware 1.616, so the loader uses malloc'd RAM and an uncached alias. This is
a strong precedent for using the stock file APIs safely, but it is custom-build
evidence, not stock dynamic proof.

### Applying SD-loaded values on profile switch (INFERRED)

A safe architecture is:

1. **Load once** from SD at a known safe event (the `LOOKS.BIN` half-press hook
   is the best proven precedent), validate magic/version/count, and cache the
   seven profile records in RAM.
2. **On profile switch**, read the active GUI value with `0x602cb8f4(0x6f)` and
   map `{7,0,1,2,5,3,6}` to indexes `0..6`.
3. Apply LOW/HIGH/MID via the canonical setter `0x602eef32(sid,value)` with a
   recursion guard.
4. Invalidate the `0x60d00909` SID caches after accepted writes.

**This can bypass Option B entirely (INFERRED):** if the SD file is the storage
medium, the seven H/S/M triples need only exist in that file; on switch, copy
the selected triple into the three global SIDs. Option B is only needed if the
per-profile values must also live in firmware property storage. If menu edits
must persist back to the card, add a write-back path: hook `0x602eef32` to
update the cached active record and mark it dirty, then save on a safe event,
with a guard to prevent the loader's own writes from re-entering the saver.

Do **not** put unguarded file I/O inside `0x602cb8f4` (236 direct xrefs) or
`0x602db0b7` (46 direct xrefs, broad setting mutation). The narrow vtable
thunks `0x602ca68b` / `0x602ca694` point to the inc/dec helpers
`0x602cb5f9` / `0x602cb74c` and have only two direct callers each, but their
picture-mode specificity is **UNPROVEN**.

Suggested custom file format:

```text
C:\EM1MOD\HSMMODES.BIN
"EM1P", u8 version=1, u8 count=7, u16 reserved,
7 x {i16 low, i16 high, i16 mid}   // -7..+7 each
```

If the file must be re-read on every switch rather than loaded once, the same
loader can be invoked from a verified narrow switch thunk, but FS/mount/task
preconditions there are **UNPROVEN** and reentrancy protection is mandatory.

---

## 8. Built probe firmware (static build only)

`tools/patch_per_profile_tone.py` creates:

```text
E1399999_PerProfileTone_v3200.BIN
version 0x3200 (--direct-only)
sha256 377cbc8ac5c0a0c0bc32983ba4b9b403237e0b93cb6661ccaa6bda4a43c217b1

Superseded/camera-negative:
E1399999_PerProfileTone_v3100.BIN
version 0x3100
sha256 cef7d56734e0e1d84720c2e54eafbb1fde9d4e54998ebad35b427a141a37f6cd
user report: boot loop
```

`v2b00` bootlooped from a missing `SP` restore. `v2c00` fixed `SP` but still
bootlooped. `v2d00` removed the cache bypass but still used the mode getter.
`v2e00` replaced that with `0x602eeec8(0x6f)`, but all four still patched the
shared key getter/setter at `0x6005fa9c`/`0x6005fb4d`, which is reached during
early boot and re-enters the property machinery from inside the hook. `v2f00`
instead hooks the SID-layer comparison sites `0x602eeed6`/`0x602eef39`, the
same pattern used by the camera-safe `0x2a00` build. Do not use `v2b00` through
`v2e00`.

What this H/S/M isolation `0x3200` changes (PROVEN by static inspection of the
generated file; this is not `E1399999_SevenCustomSlots_v3200`):

- `0x602eeed6` getter comparison jumps to a stub at `0x600d6200` (98 bytes).
- `0x602eef39` setter comparison jumps to a stub at `0x600d6300` (98 bytes).
- Shared key entries `0x6005fa9c` and `0x6005fb4d` remain stock.
- Physical SID table at `0x600d6400` and key table at `0x600d6440`: 21 u16
  entries each, profile-major, `{low,high,mid}` order.
- GUI profile map at `0x600d6470`: GUI `{7,0,1,2,5,3,6}` -> index `0..6`.
- Nine direct property-key calls are redirected to the corrected helper at
  `0x600d6500` (87 bytes).
- The cached rendering filler at `0x60347dc8` is deliberately left stock in
  `--direct-only` mode. The `0x3100` patch there bootlooped and is excluded
  from this isolation build.
- Logical SIDs `0x17e` / `0x17f` / `0x2b2` are translated to
  `P[profile][tone]` by calling the unpatched SID getter for SID `0x6f`; SID
  `0x6f` is not H/S/M, so it falls through the hook untouched.
- Cache byte `0x60d00969` is left stock (`0xc3`, `BLE`); the optional
  `--cache-bypass` flag changes it to `0xca` (`BRA`) and is off by default.
- Stock class-7 descriptors are reused; no descriptor table, validator,
  registry, converter, menu, EXIF, or mode-handler edits are included.

Build verification performed:

- Official 1.6 input SHA-256 checked.
- All firmware block checksums checked before and after.
- Blob B round-trip checked after recompression.
- Runtime-image round trip checked against the patched image.
- Version bytes `0x3200` checked in both block header and tail.
- Generated stubs, SID/key tables, GUI map, and corrected property-key helper
  disassembled and inspected; stock cached rendering filler and free helper
  space confirmed; only expected runtime bytes changed.
- Deterministic rebuild produced the same SHA-256.

### Camera result for `v2f00` (user report)

`v2f00` boots, and each profile can set and save H/S/M separately. It is still
rejected as unsafe/incomplete:

- Some values started out of range (`+8`, `+30`) and reset to a valid value only
  after the first edit.
- Negative values could not be set.
- The SCP did not come up with the OK button.
- About half the OSD icons disappeared for a few seconds after power-cycle.
- Changing H/S/M did not change rendering.

The first four symptoms are consistent with the borrowed physical keys being
**live camera settings with unsigned or 16-bit backing**. The last symptom is
explained by the three direct property-key readers at
`0x602c31bb/0x602c31d1/0x602c31e4`, `0x6035aeab/0x6035aec1/0x6035aed4`, and
`0x6147cec3/0x6147ced7/0x6147cee8`: they call `0x6005fa9c` with the logical
keys, bypass the SID hook, and populate the capture/EXIF snapshot fields. The
SID-layer translation therefore changed the menu/persisted value but not the
consumer fields.

The user flashes; no build was installed or tested on camera by the assistant.

### Camera result for `v3000` (user report)

`v3000` boots. SCP/menu H/S/M values are separate per profile and the displayed
numbers follow profile switches. The replacement storage keys therefore avoid
the proven `v2f00` failure modes: no out-of-range starting values, no inability
to set negatives, no SCP OK-button failure, and no OSD icon loss were reported.

However, changing H/S/M still has **no effect on rendering**. The nine
direct property-key patches are therefore **PROVEN insufficient**: they are not
the actual capture-time consumer, or another cached/table-driven path still
feeds the image pipeline the global value. EXIF tag behavior was not checked by
the user. Static tracing subsequently identified the cached-pointer filler at
`0x60347dc8`; that finding is documented above.

### Camera result for `v3100` (user report)

`v3100` **boot loops**. It is camera-negative and do-not-use. The boot loop is
most likely tied to the new active-profile reads from capture/setup context
(**INFERRED**); stack masks and return adjustments were statically consistent.

### Camera result for `v3200` (user report)

`v3200` boots. H/S/M values vary between profiles, confirming that the
corrected direct-read helper is safe and that per-profile storage still works.
Rendering still has no effect, as expected for a build without the cached
rendering patch.

Negative H/S/M values are still broken and were also broken in `v3000`. When a
negative value is selected, the curve graphic disappears. Saving the blank
value makes live view show `+254` and `25`; reopening SCP shows `+2` for all
three, and the curve editor shows blank. This is **PROVEN** camera evidence that
the replacement physical keys are being interpreted as unsigned on at least one
path, despite the static signed-key filter. Negative-value support remains
**UNPROVEN** and is a separate problem from rendering.

---

## Key addresses (quick reference)

| Item | Address |
|---|---:|
| Registry (20-byte records, count `0x58e`) | `0x604da438` |
| LOW / HIGH / MIDDLE registry records | `0x604dcf58` / `0x604dcf6c` / `0x604deab0` |
| Validator lists (15 × i16, `-7..+7`) | `0x604d957a` / `0x604d9598` / `0x604d9be8` |
| Property-key table | `0x604e4d90 + 4*sid` |
| `0x6f` component row | `0x60469ca2` |
| `0x6f` validator / ALT lists | `0x604bc4f4` / `0x604ae834` |
| Mode getter / reverse lookup | `0x602cb8f4` / `0x602dc296` |
| Mode handler table | `0x604965b4` |
| Per-mode collect / apply | `0x602da9c4` / `0x602db0b7` |
| Banked get/set dispatchers | `0x602cd78b` / `0x602cd7a4` |
| SID get/set table pointers | `0x6047057c` / `0x60470594` |
| Per-slot property `0x8b64` get/set | `0x602ef365` / `0x602ef38e` |
| Nested property `0x85d4` get | `0x602ef334` |
| Slot descriptors | `0x600c62c4` (`0x8b64`), `0x600a2c0c` (`0x85d4`) |
| Dirty byte / flash commit | `0xa26b9ffa` -> `0x6005cb1b` -> `0x60022627` |
| Generic UI getter / telemetry queue | `0x60d00909` / `0x60137783` |
| UI getter miss callback | `0x608a8ccf` -> `0x608d57a2` -> `0x602eeed1` |
| Rejected REC trace lead | `0x60413eb7` -> `0x60422f0b` (`rec_file.c`) |
| Tagged H/S/M records | `0x8301`/`0x8302`/`0x8303` at `0x6032b620` |
| Control-ID validator / resolver | `0x6043ab28` / `0x6043a458` |
| EXIF parameter loggers | `0x615f8168` / `0x615f86e9` |
| SD fopen / fread / fclose | `0x6066cbc3` / `0x6066cd52` / `0x6066cbcc` |
| Custom SD loader hook | `0x6081795c` (`C:\EM1MOD\LOOKS.BIN`) |
| SD media table / selection | `0x6079200c` / `0x61e80890` |
| Built getter / setter stubs | `0x600d6200` / `0x600d6300` |
| Built physical SID / key tables | `0x600d6400` / `0x600d6440` |
| Built direct-read helper | `0x600d6500` |
| Cached H/S/M pointer table / walker | `0x604f12e4` / `0x60347b7d` |
| Cached rendering filler / rejected replacement | `0x60347dc8` -> `0x600d6600` / `0x600d6700` (bootlooped) |
| Built cache patch byte | `0x60d00969` |
