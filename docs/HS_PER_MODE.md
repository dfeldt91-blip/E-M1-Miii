# Highlight & Shadow per picture mode: research and patch

Status: **the call-free `--direct` flavour works on the camera** (owner test,
2026-12-18: no reboot, per-mode H&S swaps). It is also emulator-tested
(OM-Emu E139). The call-based flavour **reboots the camera immediately on any
Picture Mode or Art filter change** (same test) and is kept only as a record
of the failure.

Tool: `tools/patch_hs_per_mode.py`. Firmware: stock E-M1 Mark III 1.6
`OLY_E_139_1600_0000_0000.BIN` (sha256 `4f9ea315…a09aac`).

Related: [PER_MODE_TONE.md](PER_MODE_TONE.md) (the component-list idea),
[ART_GRADATION_PROP.md](ART_GRADATION_PROP.md) (the property-layer hook
pattern), [ART_GRADATION_INTERACTIONS.md](ART_GRADATION_INTERACTIONS.md)
(H&S in the tone path), [GRAIN_PICTURE_PROFILES.md](GRAIN_PICTURE_PROFILES.md)
(the SCP/grain precedent).

## 1. What H&S is

Highlight & Shadow control is three ordinary settings applied on top of every
picture mode:

| Setting | Id | Property | Snapshot | Meaning |
|---|---:|---:|---:|---|
| `MODE_TONE_CONTROL_LOW` | `0x17e` | `0x3719` | `+26821` | shadows |
| `MODE_TONE_CONTROL_HIGH` | `0x17f` | `0x3739` | `+26822` | highlights |
| `MODE_TONE_CONTROL_MIDDLE` | `0x2b2` | `0xefc9` | `+26823` | midtones |

Validators: `0x604dcf58` (`0x17e`), `0x604dcf6c` (`0x17f`), `0x604deab0`
(`0x2b2`), each listing 15 values `-7..+7`. The imgpro builder `0x60418d51`
calls `0x6041dc93`, which fills `style+0x13c0` (HIGH `+0x13c4`, MID `+0x13c6`,
LOW `+0x13c8`, flag byte `+0x143a`); the request builder `0x60381c95` stores
the record pointer at `job+1512` (`+0x5e8`). The H&S stage then composes in
place downstream of the Gradation curve.

Nothing above is keyed by Picture Mode: the three settings are global.

## 2. Why the component-list approach is not enough

`tools/patch_per_mode_tone.py` adds `0x17f/0x2b2/0x17e` to the Picture Mode
component entry `0x60469ca2` (`{0x6f, 0x6af, 0xc80}` ->
`{0x6f, 0x6af, 0x17f, 0x2b2, 0x17e, 0xc80}`). That makes the compound get for
the mode bundle include H&S, but the WB work proved **a component list is a
grouping, not per-mode storage**: there is no save/restore path that copies
compound values into per-mode storage. The tool is therefore only a
diagnostic, marked UNTESTED.

## 3. The patch

`patch_hs_per_mode.py` keeps `0x17e/0x17f/0x2b2` as the live settings the
image path reads, and swaps them when Picture Mode changes.

### 3.1 Hooks (both flavours)

| Site | Stock bytes | Replacement |
|---|---|---|
| `0x6005fb4d` property setter entry | `97 87 82 92 f1 d9 fc ed 00 00 00 80` | `call 0x600da000,[],0` + 5 NOP |

The entry stub replays the six MOVs and the `BTST 0x80000000,d12`, then
`ret [],0`; the return lands on the NOPs and continues at `0x6005fb59`.

### 3.2 The two stub flavours

**Default (call-based, camera-reboots).** The stub calls the stock property
getter `0x6005fa9c` and the GUI setting API `0x60cb1a73`/`0x60cb1b1e` to save
and restore. A second hook at `0x6005fc02` (`cd 08 00 f0 14` -> `jmp
0x600da200`) replays the setter's tail call and applies the restore after the
camera's own Picture Mode processing. On the camera this reboots immediately
on any Picture Mode / Art filter change; the same hook style is the one the
ART Gradation property patch used, whose camera reboots were never solved.

**`--direct` (call-free, camera-safe candidate).** No firmware call is made
anywhere: the stub resolves the property descriptors in the table
`0xa26a3dc8` itself (slot = `(id >> 4) * 8`, entry `{u16 key, u16 count, u32
data}`, key and data pointer validated) and reads/writes the property data
with plain loads and stores. There is no post hook: on stock firmware H&S is
not re-applied by a Picture Mode change (verified in OM-Emu for Natural,
Vivid, Muted and Grainy Film), so the entry-hook write survives the stock
setter.

### 3.3 Slot format

One s16 per Picture Mode, stored in the hidden settings `SLOTS`:

```text
bits 0-3    LOW + 8
bits 4-7    HIGH + 8
bits 8-11   MIDDLE + 8
bits 12-15  0x5 marker
```

A slot is used only when the marker reads back; an unset slot restores
`0/0/0`.

Slots (26 values, one per list entry): `0x38d-0x398`, `0x3ce`, `0x3d8`,
`0x3dc`, `0x1f3`, `0x433`, `0x434`, `0x43b`, `0x43c`, `0x43d`, `0x441`,
`0x442`, `0x443`, `0x444`, `0x445`.

A slot is a **setting id**, not a property: the direct stub maps it through
`PROP_MAP` (`0x604e4d90`, `{u16 property, u16 index}`) and adds
`index * 2` to the property data pointer. The group `0x38d-0x398` is property
`0xf6ea` (12 s16 elements, descriptor count 12; proved by writing `0x1234` /
`0x5678` and reading them back as two 16-bit words at `0x6244656e`).

### 3.4 Mode mapping

The `0x9481` property value is the **pipeline type**, not the 26-list index.
A build-time 128-byte table maps it (`7, 1, 2, 3, 4, 5, 6, 8, 10, 9, 100..109,
119..124`) to the list index; anything else (including 11/12 Color/Mono
Profile) falls back to stock behaviour, no swap.

### 3.5 Stub area

`0x600d2700-0x600d2b00` (main-block `0xff` padding below the XPAN mod at
`0x600d2b00`; the earlier `0x600da000` placement overlapped `art_gradation`'s
curve bank `0x600d9600-0x600dbc00`):

| Address | Content |
|---|---|
| `0x600d2700` | entry stub (both flavours) |
| `0x600d2900` | post stub (call-based flavour only) |
| `0x600d2a00` | call-based: `pending` u16, `armed` u16; both: `p2s` 128 B, `slot_tab` 26 x u16 |

## 4. Bring-up bugs found in the lab

1. **Post stub clobbered the setter's arguments.** The stub loaded `armed`
   into `a0` and its value into `d0` before replaying the stock call
   `0x6005fc0a`, which takes the setter's arguments (`d0` property, `d1`
   index, `a0` base, `a1` value). The boot's settings-DB init then wrote
   garbage and the lab denied a write of `0x17e`. Fixed by saving and
   restoring `d0/a0` around the armed check.
2. **The marker check queued the masked value.** After `and 0xf000`, the
   stub queued `d0` (always `0x5000` when the marker matched) instead of the
   original packed slot, so every restore applied `-8/-8/-8`. Fixed by
   saving the raw value before masking.
3. **Direct stub treated a slot SID as a property id.** `0x38f` is a setting
   that maps to `0xf6ea`/index 2; looking up `0x38f` in the descriptor table
   misses, so the direct stub replayed and no swap happened. Fixed by walking
   `PROP_MAP` and adding `index * 2` (the element size is 2).

## 5. Emulator verification (OM-Emu E139, stock 1.6)

Both flavours pass the same `expect:`-checked session (`0x57ad` = LOW 5,
HIGH 2, MID -1; `0x5cf5` = LOW -3, HIGH 7, MID 4):

```sh
node emu/bin/session.mjs --model E139 --nvram off --main <build> \
 'wait:1500 call:0x60820905:d0=0x6f,d1=0x604bc574,limit=20000000 \
  call:0x60cb1a73:d0=0x17e,d1=5,limit=2000000 \
  call:0x60cb1a73:d0=0x17f,d1=2,limit=2000000 \
  call:0x60cb1a73:d0=0x2b2,d1=0xffffffff,limit=2000000 \
  call:0x60820905:d0=0x6f,d1=0x604bc534,limit=20000000 \
  expect:setting:0x17e=0 expect:setting:0x17f=0 expect:setting:0x2b2=0 expect:setting:0x38f=22445 \
  call:0x60cb1a73:d0=0x17e,d1=0xfffffffd,limit=2000000 \
  call:0x60cb1a73:d0=0x17f,d1=7,limit=2000000 \
  call:0x60cb1a73:d0=0x2b2,d1=4,limit=2000000 \
  call:0x60820905:d0=0x6f,d1=0x604bc574,limit=20000000 \
  expect:setting:0x17e=5 expect:setting:0x17f=2 expect:setting:0x2b2=-1 expect:setting:0x38e=23797'
```

(`0x604bc574` is the Natural record, `0x604bc534` the Vivid record of the
`0x6f` list.)

| Check | Expected | Result |
|---|---|---|
| Boot, `setting:0x6f` | `1` (Natural) | `1` |
| `guiset(0x17e/0x17f/0x2b2)`, `getprop(0x3719/0x3739/0xefc9)` | values track | `5 / 2 / -1` |
| Natural -> Vivid with H&S `5/2/-1` | Vivid `0/0/0`, slot `0x38f` = `0x57ad` | `0/0/0`, `0x57ad` |
| Vivid H&S `-3/7/4`, back to Natural | Natural `5/2/-1`, slot `0x38e` = `0x5cf5` | `5/2/-1`, `0x5cf5` |
| Real menu path (`menu right down right down ok`), Natural H&S `3/1/-2` -> Muted | PM `2`, slot `0x38f` = `0x569b`, H&S `0/0/0` | same |
| Smoke: S1, S2, playback, menu open/close | no fault | passed |

Builds (version `0x1600` for the lab):
- call-based: sha256 `8adf999e46cfda954c24e391cab9e7849c725ce6af784583fef7bd19826bdea2`
- direct: sha256 `0280e62274818e40fa6c5de31cbd33c3182ead4da8bce71b3d6018b38982f239`

The ART select screen is a separate matter: it calls the hook repeatedly while
browsing (a breakpoint on the direct stub's slow path showed `d0=0x9481`,
`a1=0x64` Pop Art on the first `right`), i.e. each preview swaps H&S. One run
ended with `setting:0x17e` back at the old profile's value after `ok`, so the
final art state is not established. The normal Picture Mode path is the
verified one; art-family H&S needs its own camera round.

Not testable in the lab: persistence across power-off (E139's build does not
place S-NVRAM's sites). The slots are ordinary settings, and
`0x38d-0x398` is the camera-tested persistent storage of
`patch_hold_presets.py`.

Camera result (2026-12-18): the `--direct` build `out/E1399999.BIN` (version
`0x1740`, sha256 `a5b04619…802b80`) boots and the per-mode H&S works - no
reboot on Picture Mode changes - and the values survive a power cycle
(owner test).

## 6. Conflicts and composition

- **WB per profile** (the reverted mod) uses the same 26 slots and the same
  `0x5` marker: mutually exclusive.
- Enabling **Color/Mono Profile** or the **creative dial** may use the hidden
  settings in `SLOTS` (the WB doc's warning). The H&S mod then collides.
- Composes with `patch_hsl` (different area, `0x600dbc00`).
- Pipeline types 11/12 (Color/Mono Profile) are not in the 26-list map, so
  H&S stays global for them.

## 7. Limitations

- The direct flavour writes the property data without going through the
  settings task. The WB v8 experiment showed the settings task can overwrite
  direct property writes on the camera; H&S has no re-apply path, but this is
  unproven on hardware.
- The active profile's slot is not restored at boot; it is only swapped on
  the first Picture Mode change. The live H&S values persist as stock, so the
  active profile still looks right after a restart.
- All variants of an Art family share one pipeline value, hence one H&S slot.
- H&S Auto behaviour is untouched.

## 8. Build

```sh
# call-free candidate (the one to camera-test)
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_hs_per_mode.py OLY_E_139_1600_0000_0000.BIN out/E1399999.BIN --direct --version 0x1740

# the call-based flavour (reboots on the camera)
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_hs_per_mode.py OLY_E_139_1600_0000_0000.BIN out/E1399999.BIN --version 0x1740
```

`--version` sets the main block's BCD version. For an OM-Emu run keep `0x1600`
(the lab refuses a container whose version differs from the release).

## 9. Files

- `tools/patch_hs_per_mode.py` - the patch tool.
- `docs/HS_PER_MODE.md` - this document.
