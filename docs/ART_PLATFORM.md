# ART platform: one base filter, then clones

Status: **platform build assembled and lab-checked in OM-Emu (E139); no camera
test.** Base filter: **Pale & Light Color I** (GUI `0x0a`, code `0x66`,
variant 1, roster row 3, tone family `0x16d`, setting `0x416`).

Firmware: `work/E1399999_palelight_platform.BIN`
(sha256 `91e348b40d58d633a212f02957519ab26fb76e9c5133dff7c3af9da68b4a569a`,
version `0x1715`). It contains `art_gradation` (19 designed curves + Custom1/2),
`art_gradation_scp` (Gradation in the ART SCP tone cell and its direct-function
record) and the ART roster reduced to Pale & Light Color I by
`tools/patch_art_prune.py --roster-only`.

## Why Pale & Light Color I

* Its tone family (`0x16d`) is already in the 12-entry Art map the SCP
  Gradation stub uses, so the Gradation cell resolves for it with no extra
  enrollment.
* It is a single-variant stock family with an ordinary chain: no grain,
  vignette or frame module has to be neutralised before the Gradation curve is
  tested.
* Its two ONOFF settings (`0x416`, `0x417`) and its SCP icon/text rows are stock
  and unchanged.

## What the platform build does and does not do

Included:

* the ART roster at `0x611cdeec` walks one row (four `CMP 32` bounds -> 1), and
  row 0 is Pale & Light's row;
* the ART entry table row 0 is the matching Pale & Light row;
* Gradation in the ART SCP cell opens the stock Gradation editor and the dial
  writes `0x69` (property `0x8eb9/0`), verified in the lab: `0x69` 1 -> 2,
  `0x8eb9/0` 0 -> 1, `0x138` untouched, `patch_audit.hooks []`.

Not included / not done:

* The ordinary **Picture Mode menu** still lists the other ART filters. That
  menu is built from a separate GUI resource (the displayed labels are
  language-section strings; pruning the validator, main PM list, Live PM lists,
  SCP icon lists, roster or name lists did not change it). The ART roster is the
  single-entry platform; the stock PM menu entries are presets that do not
  participate in it.
* No per-filter storage, no persistence, no property get/set hooks. Those are
  the parts that produced the camera reboots; they are added one at a time from
  here.

## Clone architecture (next phase)

Each clone is a distinct ART identity, so it gets a distinct slot:

```text
slot k = (code - 0x59) * 256 + variant
value  = { Auto << 8 | Gradation list index + 1 }   (u16)
```

Persistence follows `ART_GRADATION_REGISTRY2.md` §6: one E-store property group
(`K = 0x22`, `1152 x u16`), registered by a boot stub at the E-store walker
terminator and addressed only through the stock property getter/setter. This
does not touch the 1 MiB settings state block, which is what rebooted the
camera. No raw mirror, no fixed offset in the block.

Cloning Pale & Light into other slots needs new `(code, variant)` identities.
The ART select screen's per-family variant counter currently focuses extra
variants only in the Pop Art family (`ART_MENU_ADD.md` §7), so either that
counter is fixed or clones are selected through the main Picture Mode list
until it is.

## Debugging on the camera

Use the `owner_title` mechanism as a beacon: the "Shooting Menu 1" title is a
language string, and a stub can write one UTF-16 letter into a scratch copy.
Give each stage a letter (for example `A` selector entered, `b` slot resolved,
`C` UI set hook, `d` mirror written, `E` restore read), so a reboot or a wrong
value names the last stage that ran instead of requiring a guess. This is the
same technique used in earlier projects.

## Build recipe

```sh
python3 tools/build_art_test.py --out /tmp/art_base.BIN --version 0x1715
python3 tools/patch_art_prune.py /tmp/art_base.BIN work/E1399999_palelight_platform.BIN \
  --roster-only --no-stock-check --version 0x1715
```

`tools/patch_art_prune.py` also has the full list-prune mode (main PM, selection
map, Live PM, SCP icons, `0x6f` validator) for experiments; it is not part of the
platform build.

## Base-profile clone build (2026-12-18)

`work/E1399999_base_profiles.BIN`
(sha256 `13f298949ed35095ecaa01764251e4a76753b27da430175da3f206ec820cf40a`,
version `0x1715`): every stock ART family keeps only its variant-I profile
(roster 17 rows: 16 base profiles + ART BKT; entry table 16 rows), and every
variant-I profile has Pale & Light Color I's curve, colour A/B, identity
matrix (where the family has one) and register words copied in by
`tools/patch_art_styles.py`. Main PM 64 -> 49, selection map 42 -> 19, Live PM
54 -> 38, SCP icons 54 -> 39. The ART SCP Gradation walk still passes in
OM-Emu (`0x69` 1 -> 2, `0x8eb9/0` 0 -> 1, `0x138` untouched).

Not cloned: chain/effect modules (grain, frame, special passes), coefficient
records, and Key Line I (it has no editable curve/colour tables). The PM menu's
label list is separate from the pruned rows, so some stock names can still be
drawn. No camera test.

## Full clone by identity (2026-12-18)

`work/E1399999_alias_base.BIN`
(sha256 `3e2035de6391f5aa4b211d415a23a986ed3c79d1d0ef85eedc13342b5f0864bc`,
version `0x1715`): `tools/patch_art_clone.py --alias` points every ART picture-mode
validator entry (main code -> `0x66`, alt GUI -> `0x0a`), so every ART selection
genuinely loads Pale & Light Color I - settings, tone group and image profile -
instead of rewriting the job identity. `ART_SCP_FORCE_TONE=1` makes the SCP stub
write `0x69` into slot 22 even when the mode has a real slot-22 parameter, so
Pale & Light's cell is the Gradation cell. The base-profile prune is applied on
top. Lab: SCP Gradation cell opens, `0x69` 1 -> 2, `0x8eb9/0` 0 -> 1. This
replaces the constructor-hook clone, which rebooted the camera.


