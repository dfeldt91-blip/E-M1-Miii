# Per-picture-mode H/S/M via generated tone curves — design and gates

Status: **ABANDONED BY USER.** Every getter-hook variant camera-tested by the user rebooted, including the exact proven remap-only getter restored to its original `0x600d6200` address (`v4009`). The whole SID getter/setter-hook plus `0x607f` LUT approach is rejected; do not generate, flash, or wire any build from this design without a new user-approved approach.**

User-selected target: **three independent saved H/S/M values per picture mode/profile**
(Highlight, Shadow, Midtone), applied **on top of** that profile's existing Gradation
choice. Gradation remains `AUTO / Low Key / High Key / Normal` plus any curves added by
other mods. This is not the simpler “one curve preset per Gradation option” route and is
not a replacement for Gradation.

Base: official E-M1 Mark III 1.6 `OLY_E_139_1600_0000_0000.BIN`, SHA-256
`4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`.
Runtime base `0x60021020`. All addresses below are runtime addresses.

Evidence labels: **PROVEN** = decoded/camera-confirmed fact; **INFERRED** = strong static
reasoning but not camera-confirmed; **GATE** = must be satisfied before any build.

---

## 1. What “per profile” means here

**PROVEN:** the earlier `patch_per_profile_tone.py` route already saves three values per
picture profile. It virtualizes logical H/S/M SIDs `0x17e` (Shadow/Low), `0x17f`
(Highlight/High), and `0x2b2` (Midtone/Middle) through 21 inert class-7 physical property
SIDs:

- 7 profiles × `{low, high, mid}` = 21 signed-byte physical keys.
- Menu reads/writes of the logical H/S/M SIDs are redirected to the active profile’s
  physical key.
- Active profile comes from SID `0x6f`; GUI map is `{7,0,1,2,5,3,6}` → profile `0..6`.
- Camera reports for `v3000`/`v3200`: values vary per profile and persist in the menus.

**PROVEN:** this storage route did **not** affect rendering by itself. H/S/M keys are read
only by metadata/UI snapshot paths, not by the tone-curve selector.

**PROVEN:** `v3100` added a cached-rendering filler patch at `0x60347dc8` and boot-looped.
`v3200` isolated that patch and booted, so the cached-filler patch is camera-negative and
**REJECTED**.

Therefore this design keeps per-profile Gradation unchanged and adds an independent
per-profile H/S/M overlay. The user workflow would be:

1. Choose picture mode/profile.
2. Choose that profile's Gradation value as today (`AUTO`, Low Key, High Key, Normal, or a
   curve added by another mod).
3. Edit Highlight / Shadow / Midtones as today (logical SIDs unchanged).
4. The H/S/M values are saved in that profile’s separate physical slots.
5. Image setup first lets Gradation choose the base curve, then applies that profile’s H/S/M
   values to produce the final curve.
6. H/S/M `0/0/0` must leave the Gradation-selected curve unchanged.

---

## 2. Why the global H/S/M SIDs cannot be the renderer

**PROVEN:** logical H/S/M settings are global scalar signed values `-7..+7`:

| Axis | SID | Property key | Validator | Default |
|---|---:|---:|---:|---:|
| Shadow / Low | `0x17e` | `0x3719` | `0x604d957a` | `0` |
| Highlight / High | `0x17f` | `0x3739` | `0x604d9598` | `0` |
| Midtone / Middle | `0x2b2` | `0xefc9` | `0x604d9be8` | `0` |

**PROVEN:** they are absent from Picture Mode `0x6f`’s component list
(`0x60469ca2` = `{0x6f, 0x6af, 0xc80}`), which is why they behave globally today.

**PROVEN:** per-mode tone SIDs `0x136..0x13b` and Custom tone SIDs `0xbb..0xcc` store one
Gradation/base-tone scalar each, not H/S/M triples and not curve data. They are not a
three-axis storage substrate.

**PROVEN:** `patch_art_gradation.py` returns a whole `256 x u16` curve from the tone selector
at `0x603df14e`; camera tests confirm those curves affect live view and photos.

Conclusion: to get true three-axis H/S/M, we must both (a) keep per-profile scalar storage
and (b) add a new scalar-to-curve rendering path. Neither stock H/S/M nor stock Gradation
provides the complete path.

---

## 3. Candidate rendering hook

### 3.1 Primary candidate: post-selector hook at `0x603df610`

The tone-curve selector starts at `0x603df05c` and is called once here:

```text
603df605  47 04                  MOV a1,(4,SP)
603df607  82                     MOV d0,d2
603df608  92                     MOV a0,a2
603df609  f1 e9                  MOV d2,a1
603df60b  cd 51 fa f0 18         CALL 0x603df05c
603df610  93                     MOV a0,a3
603df611  bf 00                  CMP 0,a3
603df613  c9 0a                  BNE 0x603df61d
603df615  ...
```

Stock bytes at `0x603df610..0x603df614` are exactly:

```text
93 bf 00 c9 0a
```

That is `MOV a0,a3; CMP 0,a3; BNE 0x603df61d`. If the stock selector returned null,
`0x603df615` substitutes the identity curve `0x60508f06`; otherwise execution continues at
`0x603df61d` with `a3` = selected curve pointer.

A 5-byte MN103 `JMP` fits exactly. With the stub at `0x607f8a00`, the intended hook bytes are
`dc f0 93 41 00` (`JMP +0x4193f0`), matching the encoding used by `patch_aspect.py`.

**H1 toolchain note:** the MN103 binutils were found at
`/Users/daniel/Documents/Firmware Modding/third_party/mn103-binutils`. No installation was
needed; `tools/hsm_render_stub.py` uses it automatically via its fallback path.

The stub must:

1. Enter with `a0` = stock-selected curve pointer (possibly `0`), `a2` = job/request pointer,
   `d2` = caller’s flag/key pointer, `d3` = caller’s curve index, and `(4,SP)` = the caller’s
   already-allocated 512-byte curve buffer.
2. Preserve `d2`, `d3`, `a2`, and the caller’s stack frame. `a3` is only a temporary in the
   displaced instructions.
3. If `a0 == 0`, use the identity curve `0x60508f06` as the base curve.
4. Read active profile via original `0x602eeed1(0x6f)` and map it with the proven profile
   map.
5. Read the three active physical H/S/M values from the **16-bit SID cache** at
   `0xa2627d58 + physical_sid*2`, using the physical SIDs from
   `patch_per_profile_tone.py`, and sign-extend the low byte with `EXTB`. Do **not** read
   property-key byte arrays: the GUI write hook redirects values into the SID cache and
   never writes those arrays, which explains why previous builds saved values but did not
   render them.
6. Compose a modified `256 x u16` curve into the caller-owned buffer at `(4,SP)`.
7. Return that buffer pointer in `a0` and resume at `0x603df61d`, bypassing the stock null
   substitution because the stub has already produced a valid curve pointer.

Why this site is preferred:

- It runs **after** stock Gradation/art/Contrast selection, including any curve returned
  by `patch_art_gradation.py`, so the profile's Gradation choice remains the base curve and
  H/S/M is applied as an overlay. We do not duplicate the complex `0x603df193` hash switch
  or the art-filter special cases.
- It runs **before** the secondary remap at `0x603df625..0x603df64d`, so our curve still
  goes through stock normal-mode post-processing when that remap is active.
- It does not touch the boot-looping cached filler `0x60347dc8`.
- **PROVEN:** `CALL 0x603df605` has exactly one decoded site, `0x603df6a3`. The caller passes
  a curve destination buffer in `a1`; the wrapper saves it at its own `(4,SP)`, and stock
  itself writes 256 remapped `u16` values into that buffer at
  `0x603df63e..0x603df642`. The generated curve can therefore use that same caller-owned
  buffer instead of introducing a new global scratch pointer.
- **PROVEN:** no decoded comparison against the identity curve pointer `0x60508f06` was
  found; all three immediate uses only load it as a fallback curve.

**GATE H1 (closed statically):** the MN103 binutils were found at
`/Users/daniel/Documents/Firmware Modding/third_party/mn103-binutils`.
`tools/hsm_render_stub.py` assembles both stubs and decodes every instruction with
`tools/mn103/mn103.py`. The render hook is `dc f0 93 41 00`, preserving `d2/d3/a2` with
the 20-byte call mask; the 56-byte frame saves `a2/d3/d2`, the base pointer and the caller
buffer. The getter hook is `dc 2a 9e 50 00` plus four NOPs over the 9 stock bytes.

**GATE H2 (closed statically):** the caller-owned buffer at `(4,SP)` is already used by the
stock remap path for a full 512-byte curve, and the only wrapper call site stores the
returned pointer for later use. No global curve scratch slot is needed. Re-open this gate
if a future builder merges another patch that changes the `0x603df605` call signature.

### 3.2 Rejected/fallback hook at `0x603df14e`

`patch_art_gradation.py` proves that `0x603df14e` can return custom curves. But using it for
H/S/M would require reimplementing stock Gradation/art selection because we would replace
the read of `job+1797` before all stock branches. It is therefore a fallback only, and it
would conflict with the camera-proven Gradation-curve mod unless carefully merged.

### 3.3 Verified stubs

`tools/hsm_render_stub.py` is the static source of truth. It assembles and decodes:

| Stub | Address | Size | Entry |
|---|---|---|---|
| Render overlay | `0x607f8a00` | `0x148` | JMP at `0x603df610` (5 bytes replaced) |
| Tables | `0x607f8c00` | `0x4a` | 8 profile entries + 21 physical SIDs |
| Signed getter | `0x607f8d00` | `0x87` | JMP at `0x602eeed6` (9 bytes replaced) |
| Setter remap | `0x607f9000` | `0x62` | JMP at `0x602eef39` (9 bytes replaced) |

Render stub behaviour:

1. If `a0 == 0`, return identity exactly as stock at `0x603df650`; otherwise save `a0` as
   the base curve.
2. Call original SID getter `0x602eeed1` with SID `0x6f`; map GUI value `0..7` through
   `(1,2,3,5,6,4,6,0)` to profile `0..6`.
3. For axes `{shadow, highlight, midtone}` in storage order `{low, high, mid}`, load
   `sid = PHYSICAL_SIDS[3*profile + axis]` from `0x607f8c20`, then load `u16` from
   `0xa2627d58 + sid*2`, apply `EXTB`, and clamp to `-7..+7`.
4. If all three values are `0`, restore registers and jump to `0x603df61d` with the original
   base curve pointer unchanged.
5. Otherwise select the three 256-entry LUTs from the `0x607f3000` bank, compose 256 entries
   into the caller-owned buffer, restore registers, put that buffer pointer in `a0`, and jump
   to `0x603df61d`.

Signed-getter stub behaviour:

1. For logical SIDs `0x17e/0x17f/0x2b2`, resolve profile and axis, load the same
   `PHYSICAL_SIDS[3*profile + axis]` value from `0x607f8c20`, read `0xa2627d58 + sid*2`,
   apply `EXTB`, clamp to `-7..+7`, and return directly at `0x602eef13`.
2. For all other SIDs, reproduce the stock `0x1770` comparison and jump to `0x602eeddf`
   (fast) or `0x602eeeee` (nonfast). The replaced stock bytes are restored semantically.

The getter stub also replaces the old storage getter hook: it performs the logical-to-physical
SID remap and sign-extension in one pass. The setter hook keeps the proven remap stub, relocated
to `0x607f9000` so it cannot collide with Panorama's `0x600d6200` claim. All stubs and tables fit
inside the already-free `0x607f8a00..0x607f9100` allocation.

---

## 4. Curve generation model (build-time generated, runtime composed)

### 4.1 Storage-to-curve mapping

For each axis, value `v` is signed `-7..+7`; table index is `v + 7`.

Three 15-entry axis banks are generated at build time. Each entry is a 256-word `u16` LUT
indexed by `base_curve_value >> 2` (10-bit curve value → 8-bit LUT index). Entries contain
10-bit output values `0..1023`.

Composition for each of the 256 curve points:

```text
y = base[i] >> 2
y = shadow_lut[shadow_index][y]
y = mid_lut[mid_index][y]
y = highlight_lut[highlight_index][y]
out[i] = y
```

With `H=S=M=0`, the stub must **bypass composition entirely** and return the stock-selected
base curve pointer unchanged. This is stronger than an identity LUT: it preserves the exact
Gradation curve even when the base curve's endpoints are not `0/1023`.

Non-zero values are expected to move the black/white points; that is the intended meaning of
Shadow and Highlight adjustment. Fixed endpoints are required of the axis LUTs themselves,
not of the composed curve.

### 4.2 Axis shape requirements (GATE C1 — closed statically)

For every axis and every value `-7..+7`:

- LUT output range is `0..1023`.
- LUT is non-decreasing; no folds/clipping at either end.
- `LUT[0] = 0`, `LUT[255] = 1023`.
- Shadow effect is strongest in low tones and vanishes near the top.
- Highlight effect is strongest in high tones and vanishes near the bottom.
- Midtone effect is centered around mid tone and vanishes at both ends.

**PROVEN:** `tools/hsm_curves.py` generates the 45 LUTs and verifies all
`15^3 = 3375` H/S/M combinations across five representative monotone base curves
(16,875 composed curves). Every LUT and every composed curve is within `0..1023` and
non-decreasing; the three non-zero axes peak in low, middle and high tones respectively.
The serialized bank is exactly `0x5a00` bytes. This is a static gate; it does not replace
camera testing.

### 4.3 Quantization gate (GATE C2 — resolved)

Use direct 8-bit lookup with `index = base_value >> 2` and no interpolation. Quantization
error is at most 3 levels of 1024 (`0.3%` of range) and only applies when H/S/M is non-zero.
The exact-neutral bypass in 4.1 means stock and mod-added Gradation curves are untouched at
`0/0/0`.

Interpolation and 1024-entry LUTs are rejected for the first implementation: they need
`0x16800` bytes for the bank (larger than the safe padding) and substantially more stub code.
A visual judgment of the 4-level quantization remains a **camera-test item**, not a build
blocker.

---

## 5. Memory allocation

**PROVEN:** `0x607f1884..0x607ff000` is all `0xff` in official 1.6 and is base-section
padding before blob A at `0x60803000`. It is not the boot-RAM pool at `0x600e0800+`.

Documented experimental INFO drafts use only `0x607f2000..0x607f2b00` and are not shipped
mods. This design starts above that region to avoid collision.

Proposed allocation:

| Purpose | Address | Size |
|---|---:|---:|
| Axis LUT bank: 3 axes × 15 × 256 u16 | `0x607f3000` | `0x5a00` (23,040 B) |
| Render stub, profile/SID tables, signed getter | `0x607f8a00` | through `0x607f8d87` |
| Relocated setter remap stub | `0x607f9000` | `0x62` bytes |
| End guard | `0x607f9100` | before `0x607ff000` free end |

No separate scratch curve is allocated: H2 is closed by writing the generated curve into the
caller-owned buffer at `(4,SP)`.

**PROVEN:** stock SHA-256 matches; `0x607f1884..0x607fefff` is one contiguous all-`0xff`
run (`0xd77c` bytes), and `0x607ff000` is the first non-free byte. The proposed
`0x607f3000..0x607f9100` allocation contains zero non-`0xff` bytes before patching, and
`0x607f9100..0x607ff000` remains free as a guard. No enabled builder mod claims `0x607f`;
the only `0x607f2xxx` claims belong to failed/unshipped INFO experiments. MN103 `JMP`
displacement from `0x603df610` to `0x607f8a00` is `0x4193f0`, within range.

**GATE M1 (closed statically):** `tools/patch_per_mode_hsm.py` asserts the exact free byte
ranges and stub bounds before writing, and `tools/verify_per_mode_hsm.py` bounds every runtime
diff to the reviewed windows. This mod must not be co-built with the failed experimental INFO
drafts that use `0x607f2xxx`. The lower alternative `0x600dbc00..0x600dc000` is stock-free but
is rejected: it is boundary-adjacent to `art_gradation` and sits in the crowded
`0x600d8000..0x600df000` claim zone.

**GATE M2:** if H2 is ever reopened and separate scratch slots become required, allocate
seven `0x200` slots (3,584 B) by extending the region above `0x607f9000`, and re-run M1.
It is not needed for the current design.

---

## 6. Storage layer retained from the old route

Keep only the proven storage parts of `patch_per_profile_tone.py`:

- SID-layer getter/setter hooks at `0x602eeed6` / `0x602eef39`.
- 21 physical class-7 SID/key pairs, profile-major: profile `0..6` × `{low, high, mid}`.
- GUI profile map `(1,2,3,5,6,4,6,0)` indexed by GUI value `0..7`.
- The setter remap stub, relocated to `0x607f9000` to avoid the Panorama claim at
  `0x600d6200`.
- The nine narrow direct property-key call-site redirects are **omitted**: the renderer and UI
  now read the SID cache, so EXIF/metadata remains stock-global. This is deliberately outside
  the rendering/UI scope.
- `--direct-only` behavior: **never** patch `0x60347dc8`.
- No hook of shared property getter entry `0x6005fa9c`; that caused boot loops in
  `v2b00..v2e00`.

### 6.1 Hard sign gate (GATE S1)

**PROVEN camera-negative:** negative values are broken in `v3000`/`v3200`; `-2` shows as
`+254` in live view and blanks the curve editor.

**PROVEN root cause (this pass):** the SID cache is a `u16` array at
`0xa2627d58 + sid*2`. The setter stores `MOVHU d0,(-12000,a0)` at `0x602eef4d`; the getter
loads `MOVHU (-12000,a2),d0` at `0x602eeee8` and returns without `EXTB`. A signed `-2`
therefore becomes `0xfffe` in the cache and is read back as the **positive** word
`0x0000fffe`. The GUI formatter at `0x60e60dbf..0x60e60de0` tests the full word's sign and
takes the low byte, so it records sign `1` plus `0xfe` and displays `+254`. The curve editor
compares the same full word to its signed table and finds no match, so the curve is blank.
This single mechanism explains both reported symptoms.

**PROVEN second root cause (why nothing rendered):** the GUI write hook redirects logical
H/S/M writes into the remapped **SID cache**. The 21 selected property keys are byte arrays
in a different structure reached through `0x6005fa9c`; no decoded immediate write to them
exists. The previous renderer read those property keys, so it always saw the default `0`.
The new render stub reads the SID cache instead, which is the storage the UI actually
updates.

**PROVEN fix:**

- The render stub applies `EXTB` to each SID-cache word before clamping to `-7..+7`.
- A second stub at `0x607f8d00` replaces the 9 getter bytes at `0x602eeed6..0x602eede`.
  For logical SIDs `0x17e/0x17f/0x2b2` it reads the same physical SID cell, applies `EXTB`,
  and returns at `0x602eef13`. For every other SID it reproduces the stock `0x1770`
  comparison and jumps to `0x602eeddf` or `0x602eeeee`. No generic `MOVBU`/`EXTBU` site and
  no UI formatter is patched.

`tools/hsm_render_stub.py` assembles and decodes both stubs, so this is a statically verified
fix, not a formatter-only mask. Camera confirmation is still required.

**REJECTED sign targets:** global `MOVBU`/`EXTBU` sites, the GUI formatter, the cached filler
`0x60347dc8`, and the plausible-but-unproven thunk pair `0x60347de5` / `0x6032d901`.

---

## 7. Rejected routes

| Route | Status | Reason |
|---|---|---|
| Add H/S/M SIDs to Picture Mode component row `0x60469ca2` | Unproven / not chosen | Save path and UI not established; does not create renderer. |
| Virtualize logical H/S/M SIDs only | Camera-negative | `v2f00`, `v3000`, `v3200` save/display but do not render. |
| Hook shared property getter `0x6005fa9c` | Camera-negative | `v2b00..v2e00` bootlooped. |
| Patch cached filler `0x60347dc8` | Camera-negative | `v3100` bootlooped; `v3200` isolation proves cause. |
| GUI formatter sign patch | Rejected | Reinterprets legitimate `0xfe`; does not fix rendering. |
| Global `MOVBU`/`EXTBU` patch | Rejected | Same pattern is used by unrelated settings. |
| `0x60347de5` / `0x6032d901` thunk patch | Rejected for now | Plausible zero-extension pattern, but no decoded H/S/M link. |
| Use per-mode Gradation scalar as three axes | Wrong substrate | Stores one scalar, not three values. |
| Place data at `0x600e0800+` | Rejected | Boot RAM pool; `1.715` boot-looped. |
| Use panorama area `0x600d3000..0x600d77d1` | Rejected | Occupied. |
| Assume version `0x3400` is fresh | Rejected | Consumed/withdrawn versions must be audited first. |

---

## 8. Build and verification gates

Both `0x3e00` and `0x3f00` candidates were camera-negative: the user reported immediate
reboot for each. Static review then found real defects the earlier verifier missed. Camera
isolation was decisive: version-only `0x4000` boots; old getter-only `0x4004` reboots. The
cause is that `CALL 0x602eeed1,[d2,d3,a2],20` reserves and overwrites offsets `0..19` of
the caller's frame, while the old stubs saved live registers at `8/12/16`. The current sources
move all post-CALL state to offsets `>=20` (render frame 56 bytes, getter frame 28 bytes) and
add verifier checks for this invariant. All gates below are satisfied statically for the
corrected in-memory `0x3f01` candidate. A new full BIN still requires explicit authorization.

1. **G1 Base** — input is official 1.6 with correct SHA-256; block checksums valid.
2. **G2 Version** — **resolved**: `0x3e00` and `0x3f00` are consumed/camera-negative; use
   `0x3f01`. The audit found `0x2500..0x3f00` consumed, withdrawn or camera-negative,
   including omitted do-not-use labels `0x3404` and `0x3d00`.
3. **H1 Hook** — **closed statically**: `tools/hsm_render_stub.py` assembles and decodes all
   instructions, locks the 20-byte call masks, 56/28-byte frames, table bounds, u16 loop,
   exact hook bytes, the stock null-curve exit to `0x603df650`, and forbids local stores in
   offsets `0..19` before the nested getter call.
4. **H2 Hook** — **closed statically**: the caller-owned `(4,SP)` buffer is the curve
   destination; no global scratch pointer.
5. **C1/C2 Curve** — **closed statically**: `tools/hsm_curves.py` verifies all 3375
   combinations; direct `base >> 2` lookup with exact neutral bypass is the chosen policy.
   The per-axis stride is `0x1e00`, not the earlier mistaken `0x780` comment.
6. **M1 Memory** — **closed statically** for the proposed range; the patch tool asserts the
   free bytes and collision list. M2 is not needed.
7. **S1 Sign** — **closed statically** after fixing three real bugs: the renderer/getter now
   resolve `PHYSICAL_SIDS[3*profile+axis]` before indexing `0xa2627d58 + sid*2` (they had
   incorrectly used the ordinal `0..20` as the SID), the UI getter clamps `EXTB` to `-7..+7`,
   and all values needed after the nested getter call live above its 20-byte frame. Ordinary
   SIDs still tail-call the stock paths.
8. **V1 Verifier** — **closed statically**: `tools/verify_per_mode_hsm.py` rebuilds the
   candidate in memory, checks version labels, checksums, repack, remote blocks, exact hooks,
   exact payloads, every diff window, stock sentinels, deterministic SHA-256
   `3de77659bec6bf9238cf2746afc38860518c90dfa14e9dac11b06f989d4a56f3`, and the corrected
   physical-SID/null-exit/call-frame invariants.
9. **D1 Diff** — **closed statically**: the verifier bounds all 97 diff ranges inside five
   reviewed windows; the only code bytes changed are the three narrow hooks and the four
   assembled stubs/tables/LUTs.
10. **G3 Gradation** — pending user-performed camera test: verify H/S/M applies after, not
    instead of, the selected Gradation curve; `0/0/0` must return the unmodified Gradation
    curve pointer; mod-added Gradation options must still work.

---

## 9. Camera test plan (user-performed only)

After a gated build exists, the user—not the assistant—would flash and test:

1. Boot, live view, photo capture, and power cycle.
2. For each picture mode/profile, set distinct H/S/M values and confirm they persist.
3. Confirm changing each axis alone changes rendering in the expected tonal region.
4. Confirm `0/0/0` renders identically to stock for that picture mode/Gradation.
5. Confirm positive values, then negative values; the UI and curve editor should now show them
   correctly because the getter stub sign-extends the SID-cache word.
6. Confirm art filters and extended Gradation curves are unaffected if those mods are
   enabled.
7. Confirm no SCP/menu icon or OK-button regressions.

---

## 10. Current decision

The target is approved as **true three-axis H/S/M per picture mode, layered on top of the
existing per-profile Gradation choice**.

Both generated full candidates are **rejected**:

- `em1iii_per_mode_hsm_v3e00.BIN` — immediate reboot.
- `em1iii_per_mode_hsm_v3f00.BIN` — immediate reboot after the first round of fixes.

Static re-audit and camera isolation found why the earlier verification was insufficient:

1. The render stub replaced stock's null-curve exit. Stock returns identity directly at
   `0x603df650` and skips the secondary remap; the old stub always resumed at `0x603df61d`.
2. The renderer and UI getter used `3*profile+axis` as a literal SID number, reading cache
   cells `0..20` instead of the physical SIDs from `0x607f8c20`.
3. The UI getter did not clamp the sign-extended byte to `-7..+7`.
4. `LUT_STRIDE` was correctly `0x1e00` in code but incorrectly documented as `0x780`.
5. The decisive boot-loop cause: both stubs called `0x602eeed1` with
   `[d2,d3,a2],20`, whose call frame overwrites caller offsets `0..19`; the old getter saved
   its original SID, `a2`, axis, and `d3` at `8/12/16/20`, and the render stub saved `a2` at
   `16`. Those values were corrupted before use. The fixed getter frame is 28 bytes with
   axis at `20` and original `d3` at `24`; the fixed render frame keeps every pre-CALL saved
   value at `20` or above.

Camera isolation results so far: version-only `0x4000` boots; old getter-only `0x4004`
reboots. Fixed getter-only `0x4005`, setter-only `0x4003`, and fixed render-only `0x4006`
are available for user testing; no setter or render result has been reported yet.

The corrected in-memory rebuild passed by `tools/verify_per_mode_hsm.py` is:

```text
sha256 3de77659bec6bf9238cf2746afc38860518c90dfa14e9dac11b06f989d4a56f3
version 0x3f01
render stub 0x148 bytes, getter stub 0x87 bytes, setter stub 0x62 bytes
```

No `0x3f01` full BIN has been generated yet. The patch tool is **not** wired into
`builder/mods.json`, and the assistant has not flashed or camera-tested anything. The rejected
`0x3e00` and `0x3f00` BINs should not be flashed again; restore known-good firmware first.
