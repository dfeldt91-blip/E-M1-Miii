# Keys, the Menu button and Delete

Goal: make the Delete (trash) button enter the main menu from Live View.

Status: **key tables decoded; patch implemented at the shared key-translation
table**. No build has been camera-tested. All addresses are runtime addresses
of the E-M1 Mark III 1.6 main block with both `olycompress` blobs expanded
(`tools/modcore.py` base `0x60021020`). Input is the official 1.6 file
`OLY_E_139_1600_0000_0000.BIN`
(sha256 `4f9ea315a2f2280dd5746abc39b5e4b038f183836eadfbe9d96b266e49a09aac`);
the modded image in the working tree was not used.

Tags: **proven** = read from the stock image (the probe checks it), **inferred**
= reasoned from structure, **?** = unknown.

## 1. Physical key matrix (UI_IN)

The key entries are 8-byte records `{u32 code, u8 type, u8 polarity, u16}`
(type 2 = key, type 1 = switch). The group holding the shooting keys sits at
`0x601cc4b4..0x601cc62c` (proven by `tools/probe_keys.py`, which finds every
known code exactly once at this stride):

| Entry | Code | Name | Type | Polarity |
|---:|---:|---|---:|---:|
| `0x601cc4b4` | `0x120a` | REC | 2 | 0 |
| `0x601cc4dc` | `0x0089` | MENU | 2 | 0 |
| `0x601cc504` | `0x0008` | RIGHT | 2 | 0 |
| `0x601cc50c` | `0x0006` | DOWN | 2 | 0 |
| `0x601cc514` | `0x0007` | LEFT | 2 | 0 |
| `0x601cc51c` | `0x0005` | UP | 2 | 0 |
| `0x601cc52c` | `0x1205` | INFO | 2 | 0 |
| `0x601cc534` | `0x0087` | PLAY | 2 | 0 |
| `0x601cc53c` | `0x0084` | DEL | 2 | 0 |
| `0x601cc5bc` | `0x0004` | OK | 2 | 0 |

Stock bytes: MENU `89 00 00 00 02 00 00 00` at `0x601cc4dc`, DEL
`84 00 00 00 02 00 00 00` at `0x601cc53c`. The codes are the same family
constants as the OM-1 documentation (`docs/om1-input-spec.md` in `/Users/daniel/om-emu`),
which is a different body but the same input module.

## 2. Raw code -> EV table

`0x608d377e` is the key translator (proven: it loads the table base at
`0x608d378c`/`0x608d3792`, scans `{u32 raw code, u32 EV id}` and returns the EV).
It is reached through the vtable at `0x60b7bfd4`, slot 26 (`0x60b7c03c`).

The table is at `0x60b7b6f0` (blob A), 213 entries, zero-terminated at
`0x60b7bd98` (proven). Relevant rows:

| Address | Raw code | EV id | EV name |
|---:|---:|---:|---|
| `0x60b7b798` | `0x02000089` | `0x48` | `EV_PRESS_MENU_KEY` |
| `0x60b7b7a0` | `0x02010089` | `0x49` | `EV_RELEASE_MENU_KEY` |
| `0x60b7b7b8` | `0x02000084` | `0x54` | `EV_PRESS_DEL_KEY` |
| `0x60b7b7c0` | `0x02010084` | `0x55` | `EV_RELEASE_DEL_KEY` |

EV names come from the `{u32 id, u32 char*}` table at `0x60b08bb8`
(420 entries, ids up to `0x1f4`, proven). Each key has a 4-id block:
press, release, long press, repeat (`0x48..0x4b` Menu, `0x54..0x57` Delete).

The translator is shared by every screen: it takes only the raw code, with no
mode argument (proven from its code). The raw -> EV entries for Delete are
unique in the table (proven by the patch's check).

## 3. GUI messages

UI_IN/EV messages reach the GUI as `sendEvent` indices; the index -> message
map is `{u32 index, u16 message, u16 0}` at `0x611925fc` (324 entries up to
`0x6119301c`, proven). Message names are `{u16 message, u16 0, u32 char*}`
records in blob B (e.g. `0x612acd40`).

| Message | Name | sendEvent index |
|---:|---|---:|
| `0x900e` | `EVT_KEY_MENU_ON` | `0x17` |
| `0x900f` | `EVT_KEY_MENU_OFF` | `0x19` |
| `0x9016` | `EVT_KEY_DELETE_ON` | `0x27` |
| `0x9017` | `EVT_KEY_DELETE_OFF` | `0x29` |

## 4. Live View dispatch

The GUI state registry at `0x612a9a90` holds 12-byte records
`{u16 id, u16, u32 name, u32 sub-table}` (read by `0x60ed19cb`, stride 12,
proven). Id 4 is `SS_MENU_LV` (`0x612a99da`, sub-table `0x612a8044`), whose
entries are the Live View sub-states (`ID_ST_SCP_PREPARE`,
`ID_ST_MENU_LV_CNTL`, ..., `ID_GUISCR_ST_SSMENULV_END`).

A full-image scan for compares/loads of `0x9016` finds 9 sites (none in the
SsMenuLv code `0x60e7c5fe..0x60e7f83b`, anchored by its debug strings such as
`doCmd_SsMenuLv_FuncDirect_EvtKeyOkOn`): **proven by scan** that the Live View
menu state machine does not consume `EVT_KEY_DELETE_ON`. The common menu event
handler `doCmd_SsMenu_Evt` (`0x60e7a766`, vtable `0x61246f84`) does test
`0x900e` at `0x60e7a7fd` and logs `EVT_KEY_MENU_ON is blocked`
(`0x6124921c`, code `0x60e7a815`) on a blocked path; Menu otherwise enters the
menu. So in Live View, Menu enters the main menu while Delete has no handler
there (inferred from the scan plus the handler code).

The known `EVT_KEY_DELETE_ON` consumers are playback/edit screens (e.g. the
Album Edit View at `0x60e67b13`, whose vtable is followed by
`[GUI][SM]startAlbumEditView()`).

## 5. Patch options

There is no per-mode key table: the raw -> EV table and the key matrix are
shared by Live View, playback and the menu. A data-only patch therefore cannot
be limited to Live View.

* **Implemented** (`tools/patch_delete_to_menu.py`): in the raw -> EV table,
  map Delete to Menu:
  `0x60b7b7bc 0x54 -> 0x48` and `0x60b7b7c4 0x55 -> 0x49`. Blob A is
  unpacked, edited and repacked; checksums are rebuilt. The runtime image
  differs from stock in exactly these two bytes (verified).
* Alternative, not implemented: change the key matrix code at
  `0x601cc53c` from `0x0084` to `0x0089` (main block only, 4 bytes). UI_IN
  would then report the Delete key as Menu, including for its long-press and
  repeat logic, at the cost of losing the raw Delete identity.

Side effect of either patch: Delete becomes a second Menu button in every
mode, so in playback it opens the menu instead of the erase screen. Limiting
it to Live View would need code, not a table edit (see section 4).

## 6. Verification

`tools/probe_keys.py FW.BIN` prints the key entries and each key's
press/release EV chain and refuses a build whose anchors differ. It prints
Delete as `EV_PRESS_MENU_KEY`/`EV_RELEASE_MENU_KEY` on the patched output and
`EV_PRESS_DEL_KEY`/`EV_RELEASE_DEL_KEY` on stock.

Not done: build, install or camera test. The side effect in playback and the
long-press behaviour of the remapped key are unverified on hardware.
