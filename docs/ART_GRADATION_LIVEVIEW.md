# ART Gradation in live view: why it does not update, and a selector patch

Status: **static analysis + OM-Emu call-harness verification; no camera test.**
Firmware: official E-M1 Mark III 1.6 `OLY_E_139_1600_0000_0000.BIN`
(sha256 `4f9ea315…a09aac`). Nothing was flashed or written to a camera.

Tool: `tools/patch_art_gradation_lv.py`.

Related: [ART_GRADATION_CONTROL.md](ART_GRADATION_CONTROL.md),
[ART_GRADATION_STORAGE.md](ART_GRADATION_STORAGE.md),
[ART_GRADATION_SCP_PATCH.md](ART_GRADATION_SCP_PATCH.md),
[ART_GRADATION_PASSES.md](ART_GRADATION_PASSES.md),
[ART_FILTER_CHAIN.md](ART_FILTER_CHAIN.md).

## 1. The symptom and the short answer

Owner camera test: with an ART filter active, changing Gradation changes the
taken photo but not live view.

Short answer: the tone-curve selector `0x603df05c` is shared by every image
path and trusts one byte of its job, `job+1797`. The still path builds a new
job for every shot and fills that byte from the Gradation property
`0x8eb9/0`, so a photo always follows the current setting. Live view's job is
prepared by the take state machine at LV start (and on filter changes) and is
not rebuilt when Gradation changes; the setting write updates the property
store but nothing invalidates the LV parameters. The patch makes the selector
re-read `0x8eb9/0` for ART keys, so a stale LV job no longer matters.

Confidence: the mechanism of the patch is lab-verified (section 5); the
statement that the LV job is stale is the best-supported hypothesis (section
4), not proven - the lab does not run the CPU2 live-view pipeline.

## 2. The shared tone path

Everything below is runtime addressing (main block base `0x60021020`).

```text
tone selector        0x603df05c
  build key word     job+8  -> d1 = 0x01VV00MM
  dispatch           job+1809, job+1808, pass word at job+12
  Gradation read     0x603df14e   movbu (1797,a0),d0 ; extb d0
                     -> 1 High Key, -1 Low Key, 2 Auto, else hash/art/normal
  wrapper            0x603df605 (only caller of the selector, 0x603df60b)
```

The selector is reached from the per-job parameter stage `0x603dff6b`
(`0x603dffff` calls `0x603df665`, which calls the wrapper at `0x603df6a3`),
and from a style builder at `0x603ca2cc`. The stage dispatcher
`0x603d9c31` picks the parameter function from the descriptor type at
`*(job+4)+16` and the variant at `*(job+4)+28 >> 8`; ART types 1/2 run
`0x603e02eb` / `0x603e031e`, both of which call `0x603dff6b`.

The still chain into `job+1797` is the documented one:

| Step | Site |
|---|---|
| ART snapshot: `0x8eb9/0` -> snapshot `+26054`, `0x9961/0` -> `+26056` | `0x6147b458`, `0x6147b444` |
| snapshot -> style record `+5524` (Gradation; Auto becomes 2) | `0x60419056`..`0x60419068` in `0x60418d51` |
| style `+5524` -> request `+1797` | `0x60381eb0` in `0x60381c95` |
| read | `0x603df14e` |

There is a second writer of `job+1797`, `0x6037e79f`, in the i-Finish
parameter builder `0x6037e332` (reached from `0x6041dd8e` when snapshot
`+26087 == 7`). It copies a byte from its own context, not from a setting read;
it is recorded so the chain above is not assumed to be the only producer.

## 3. Live view versus still - what the code shows

The take state machine is a table of 20-byte records at `0x60466300`:
`{id, name string, start fn, fn3, fn4}`. Measured records:

| id | name | start |
|---:|---|---|
| `0x0e` | `StlTake` | `0x602b93af` |
| `0x10` | `StlLiveTake` | `0x602bb037` |
| `0x11` | `LvCompTake` | `0x602b4f58` |
| `0x12` | `LvCompEnd` | `0x602b5326` |

* The still records build a job for the shot; the chain of section 2 then runs
  from the fresh snapshot.
* `LvCompTake` (`0x602b4f58`, no direct callers - it is a table entry)
  initialises the live-view composite: `0x602ad250` sets up the frame queues
  and the parameter tables (6 x 8 B, 3 x 52 B, 3 x 28 B registered through
  `0x602b1482`), then `0x602abb5b` fills the context at `0x621086xx`
  (`take_lv_comp_mem.c`) from the application's parameter record. The
  per-frame code (`0x602ac4ad`, `0x602ac638`, ...) only advances frame
  counters and sends messages to the consuming task (`0x6023961b`); it does
  not rebuild the style record, the snapshot or the job.
* The frame processing itself is done by the `MVR_IMG1` / `MVR_IMG2` /
  `MVR_IMG_POST` tasks (names at `0x6020f05f..`, ids `0x2005..` read from
  `0x60041936..`, registered at `0x601b0f7e..`). OM-Emu's own notes on E139
  record that MVR_IMG's through-image request builders run on CPU 2, which
  the lab does not run.

So the LV parameters are prepared once per LV session / filter change and
then consumed per frame, while a still shot prepares its own job. That is the
asymmetry that lets the photo follow a Gradation change and live view not.

The lab cannot decide this part: the CPU2 image path is not executed, and
attaching a scene to the through image on E139 raises a firmware error in the
lab (`0x50534dd1(0x0a01)` table mismatch), so no live-view frame can be
inspected. During idle live view and during an emulated still shot the
selector and the parameter stage were never reached on the main CPU
(breakpoints on `0x603df14e`, `0x603dff6b`, `0x60381eb0` never hit) - both
image paths are lab stand-ins.

## 4. The setting-change path and the root-cause hypothesis

`0x8eb9/0` is a property: the settings core stores it in the property hash
(`0xa26abdc8`); the entry for `0x8eb9` was read at `0xa26a8520`
(`{key 0x8eb9, 1, value ptr 0x62445f7f}`) and image code reads it on demand
through the getter `0x6005fa9c`.

The write chain for setting `0x69` is the settings core:
`0x602ca6c1` -> `0x602cbc89` -> `0x602dc6c4` / `0x602dc217` / `0x602dc24f`.
The per-setting descriptor is `0x604da80c` (`{0x69, 0x80, list, alt, 0x100,
64, type 6}`), which has no custom handler at `+20`. The chain returns to its
caller when the value is written; **no push notification to the image side was
found** in it. Image code (snapshot builder, selector) reads the property when
it happens to run.

In the lab a direct `0x602ca6c1(0x69, 2)` call did not change `setting:0x69`
or `0x8eb9/0` (it writes a working value; the editor's commit step was not
reproduced), so the UI-to-property write was not driven from the harness. The
property was poked directly for the selector tests (section 5).

Root-cause hypothesis (medium confidence):

1. `LvCompTake` prepares the LV parameter set once; `MVR_IMG` consumes it per
   frame on CPU2.
2. Changing Gradation updates the property store only. Nothing in that write
   marks the LV parameters dirty, so the LV job keeps its old `job+1797`.
3. The still path rebuilds its job from the snapshot for each shot, reading
   the property fresh, so the photo is correct.

The alternative - that the ART live-view path never applies the Gradation
stage at all (different from the still pipeline, as toning and grain already
differ between LV and photo) - cannot be excluded statically.

## 5. The patch

`tools/patch_art_gradation_lv.py` replaces the selector prologue
`0x603df05c..0x603df063` (8 bytes: `mov a1,(4,sp); mov 8,d3; add a0,d3;
mov d3,a1`) with `jmp` to a stub and 3 NOPs. The stub:

```text
600d9000  movbu (10,a0),d0        ; picture-mode code (key byte 2)
          cmp 0x64 / 0x6e / 0x77 / 0x7d, range check 0x64-0x6d, 0x77-0x7c
          (non-ART keys skip everything and redo the stock prologue)
          add -8,sp
          mov a0,(4,sp)           ; job
          mov a1,(0,sp)           ; caller's a1
          mov 0x8eb9,d0 ; mov 0,a0 ; clr d1
          call 0x6005fa9c,[d2,d3],12   ; property getter, stock call frame
          mov (4,sp),a0 ; mov (0,sp),a1 ; add 8,sp
          movbu d0,(1797,a0)      ; refresh Gradation for ART keys
          mov a1,(4,sp)           ; stock prologue, redone
          mov 8,d3 ; add a0,d3 ; mov d3,a1
          jmp 0x603df064
```

Addresses and sizes:

| Item | Address |
|---|---|
| Patch site (selector prologue) | `0x603df05c` |
| Continuation after the prologue | `0x603df064` |
| Stub (default; `--stub` moves it) | `0x600d9000`, 67 bytes |
| Property getter | `0x6005fa9c` |
| Gradation read (cross-checked) | `0x603df14e` |

The stub sits in the `0xff` padding below the vector table
(`0x600d24f0-0x600dffff`, see `docs/FINDINGS.md`), not in the
`0x600dc000-0x600df000` range used by `patch_art_gradation.py` /
`patch_frame_switch.py`, so it can be combined with `art_gradation`: that
patch hooks `0x603df14e`, this one `0x603df05c`. If another mod has already
taken the stub area, the tool refuses instead of overwriting it.

Build:

```sh
cd /Users/daniel/E-M1-Miii
MN10300_BIN=~/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_lv.py \
  ~/.em1iii-mod-builder/OLY_E_139_1600_0000_0000.BIN /tmp/art_gradation_lv.BIN
```

`--version 0x1715` also raises the main block's version (BCD) like the other
tools. The tool refuses on a bad block checksum, different stock bytes at the
site / getter, a Gradation read (`0x603df14e`) that is neither stock nor a jump
into the free padding (so it composes with the other Gradation patches), a
non-`0xff` stub area, or a repacked container that does not decode back to the
edit.

Composition: `patch_art_gradation.py` and the per-filter storage patch hook
`0x603df14e`; this patch hooks `0x603df05c`. Both run in one selector call -
this stub first (it writes `job+1797`), then theirs (it maps the value to a
curve). Their patches may already have taken the stub area; the tool refuses
rather than overwrite it. The cross-check of the Gradation read accepts stock
bytes or a jump into a documented owned area:

| Range | Owner |
|---|---|
| `0x600d24f0-0x600dffff` | main-block padding: `art_gradation`, frame switch, this patch |
| `0x612ec000-0x612f1000` | blob-B tail: per-filter Gradation storage (`patch_art_gradation_per_filter.py`, selector stub `0x612f0b00`) |

Combined build:

```sh
python3 tools/build_art_test.py --out work/E1399999_art_test_lv.BIN \
  --extra patch_art_gradation_lv.py
```

### Verification

Static: the output container passes every block checksum; the runtime-image
diff against stock is exactly the 8 site bytes (`dc a4 9f cf ff cb cb cb` =
`jmp 0x600d9000`) and the stub. No branch targets the replaced range or
`0x603df064` (only `0x603df60b` calls the selector).

OM-Emu (E139, stock firmware as the control; the property was poked at
`0x62445f7f` because the settings write could not be driven from the
harness - the runs are reported as `POKED`). Crafted jobs: key word at
`job+8`, `job+1797 = 0` (stale Normal), pass 0, contrast 0, type/variant 0.
The call harness returns the curve pointer in `a0`.

| Key | `0x8eb9/0` | Stock `a0` | Patched `a0` |
|---|---:|---|---|
| Soft Focus I `0x01010065` | 1 High Key | `0x6050b306` | `0x6050af06` (High Key) |
| Soft Focus I | 0 Normal | `0x6050b306` | `0x6050b306` |
| Soft Focus I | -1 Low Key | `0x6050b106` | `0x6050b106` |
| Pop Art II `0x01020064` | 1 | `0x6050c9a2` | `0x6050af06` |
| normal PM `0x0200001a` | 1 | `0x60508f06` | `0x60508f06` (unchanged) |

So with a stale job byte the patched selector follows the live property for ART
keys, keeps the stock result when the property is Normal or Low Key, and does
not touch non-ART keys.

### Combined with art_gradation

The combined firmware `work/E1399999_art_test_lv.BIN` (art_gradation + SCP
patch + this patch, version 0x1790, sha256 `0a56ed53…`) builds and passes the
build tool's checks. The lab cannot open it as it is:

* `--main` refuses the container because its version field is 0x1790, not
  v1.6's 0x1600.
* With 0x1600 the open still stops: art_gradation's blob-B menu edits change
  bytes at the lab's S-LOG hook (`0x60ed16e5`), and the lab's hook rule refuses
  a patch overlay on hooked bytes. This is a pre-existing limit of the
  art_gradation menu edits, not of this patch.

For the lab an image-only variant was used: the art_gradation build with blob B
restored to stock (GUI edits dropped, image edits kept), version 0x1600, then
this tool applied on top (`ag_lv_imgonly.BIN`, sha256 `68b2123d…`). The
combined selector then gives:

| Key (stale `job+1797 = 0`) | `0x8eb9/0` | Combined `a0` |
|---|---:|---|
| Soft Focus I `0x01010065` | 1 High Key | `0x6050af06` (High Key) |
| Soft Focus I | 3 extended | `0x600d9600` (art_gradation's first extended curve) |
| normal PM `0x0200001a` | 1 | `0x60508f06` (unchanged) |

The extended row shows the ordering: this stub writes 3 into `job+1797`, then
art_gradation's stub at `0x603df14e` maps it to its curve - both patches run in
one selector call.

### Combined with per-filter storage

The stack builds and applies:

```sh
MN10300_BIN=$HOME/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_per_filter.py STOCK /tmp/pf2.BIN --version 0x1600
MN10300_BIN=$HOME/toolchains/mn10300-elf/bin \
  python3 tools/patch_art_gradation_lv.py /tmp/pf2.BIN /tmp/pf2_lv.BIN --version 0x1600
```

| Build | sha256 |
|---|---|
| `/tmp/pf2.BIN` (art_gradation + per-filter, selector stub `0x612f0b00`, table `0x612ec010`, 9216 slots) | `287f1c47…`, version 0x1600 |
| `/tmp/pf2_lv.BIN` (+ this patch) | `72338e0c…`, version 0x1600 |

The full build stops at the same S-LOG hook rule, so the lab ran a hybrid: the
patched blob-B tail `0x612ec000-0x612f1000` kept, the rest of blob B restored
to stock (`pf2_lv_imgonly.BIN`). It opens, and the merged per-filter selector
stub runs (`0x612ec000` reads `01010065` after the call). For Soft Focus I
`k = (0x65 - 0x59) << 8 | 1 = 3073`, so its table entry is `0x612ed812`
(mirror at `0x62bf0806`); the packed value is `{auto << 8 | index + 1}`:

| Soft Focus I, stale `job+1797 = 0` | table value | `a0` |
|---|---:|---:|
| Normal (index 1) | `0x0001` | `0x6050b306` |
| High Key (index 2) | `0x0003` | `0x6050af06` |
| Low Key (index 3) | `0x0004` | `0x6050b106` |
| normal PM `0x0200001a` | - | `0x60508f06` |

Important composition fact: with per-filter storage installed the merged stub
resolves ART Gradation from its own table (`0x612ec010`, updated by its UI set
stub and mirrored at `0x62bef004`) and ignores `job+1797` for ART keys. This
patch's prologue refresh is therefore bypassed in that build - per-filter's
per-call table read is what keeps live view current there. This patch is the
live-view refresh for stock and art_gradation builds, and is harmless
alongside per-filter.

## 6. What remains unproven

1. **Camera behaviour.** The patch is unflashed. It fixes the curve the
   selector returns; whether live view re-runs the selector every frame (the
   premise) can only be shown on a camera or with a CPU2-capable lab.
2. **Root cause.** The LV job being prepared once is inferred from the take
   state machine structure; the exact cached object (snapshot, style record or
   request) was not located.
3. **Calling the getter from CPU2.** The getter is a plain RAM hash read and
   the patch restores the caller's `a0`/`a1` and uses the stock call frame
   `[d2,d3],12`, but it runs in the image pipeline where the stock code did not
   call it; interrupt context and CPU2 memory coherency are unverified.
4. **Interactions.** With `art_gradation` the composition is lab-verified on
   the image-only variant (section 5); with per-filter storage the merged stub
   owns the ART value and this patch's refresh is bypassed for ART keys. The
   full `work/E1399999_art_test_lv.BIN` with the SCP patch cannot be opened in
   the current lab.
5. **The ART live-view pipeline may simply not apply the Gradation stage**;
   the patch would then have no visible effect and the fix would have to be
   in the LV art parameter path.

Next camera test: ART filter + High Key in live view; if live view changes,
also check Normal and Low Key, and one extended curve with `art_gradation`
combined.

## Proven vs inferred

Proven (code, tables, lab):

* The selector reads `job+1797` and is shared by every image path; its only
  caller is the wrapper `0x603df605`.
* The still chain `0x8eb9` -> snapshot `+26054` -> style `+5524` -> job
  `+1797`, and the second `job+1797` writer in the i-Finish path.
* The take table with `LvCompTake` / `LvCompEnd` / `StlTake`, and that
  `LvCompTake` sets up the LV context and per-frame code does not rebuild it.
* The property store entry for `0x8eb9` and that image code reads it live
  through `0x6005fa9c`.
* The patch builds, passes all container checksums, and in the lab returns the
  live property's curve for ART keys on a stale job (table above), including
  on top of `art_gradation` (image-only variant: High Key and an extended
  value both resolve through the two stubs).

Inferred (design, not built or not seen):

* That the LV job keeps a stale `job+1797` (or a stale upstream style record)
  as the reason live view does not change.
* That live view re-invokes the selector for every frame, so the patch fixes
  it.
* The CPU2 context being safe for the getter call.
