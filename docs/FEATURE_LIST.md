# Features to add

The owner's list of firmware features to build, in order. Each moves to the mod builder app once it
works on the camera.

| # | Feature | What it should do | Status |
|---|---|---|---|
| 1 | **Sharpness as a linear scale** | −2 off, −1 25 %, 0 50 %, +1 75 %, +2 100 % (= stock +2). Stock −2 still sharpens. | **Done**: worked on the camera (1.680); in the app as `sharp_scale` |
| 2 | **100 % JPEG quality** | A JPEG compression step better than Super Fine (as close to no compression as the encoder allows). | On hold: scaler found; needs sample JPEGs |
| 3 | **C1–C4 remember photo / video** | Each C slot remembers whether the camera was in photo or video mode when it was saved; turning the dial to it opens that mode with its settings. (Stock already saves the movie settings, but Assign to Custom Mode is unavailable in movie mode and C positions are always photo.) | **Done**: worked on the camera (1.681); in the app as `cmode_video` |
| 4 | **Startup text** | A text the owner sets in the app (e.g. "Hello NAME", or name and phone number), shown when the camera switches on. Baked into the firmware, so it marks the camera as the owner's. | Dropped by the owner (would delay startup). |
| 5 | **Looks in Custom (Caduceus-style)** | Custom shoots a look picked on the computer (hue/saturation/lightness per colour, tone, later grain/split tone); later loaded from the card on the first half-press. | Removed from the app at the owner's request (stage 1 test 1.682: colour engine hook) |
| 6 | **240 fps slow motion** | High Speed movie runs the sensor in its 240 fps mode (LSSC) instead of 120 fps (MSSC). | 1.697 and 1.698: no change (still 120 fps). Paused: the value that drives the sensor is not found yet |
| 7 | **'_' in Edit Filename** | The Edit Filename character picker also offers '_', so names can start with an underscore. | **Done**: worked on the camera (1.700); in the app as `filename_underscore` |
| 8 | **Owner name in the menu** | The main menu title "Shooting Menu 1" shows the owner's name and phone, typed in the app. | **Done**: worked on the camera (1.701, '@' does not display); in the app as `owner_title` |
| 9 | **ISO-Auto down to L64** | ISO-Auto can choose ISO 64..160 in bright light; ISO-Auto Set Default offers L64, L80, L100, L125 and L160. | In the app as `iso_auto_low` (camera 1.706: M; 1.708/1.709: P/A/S; menu values 2.534, emulator-verified) |
| 10 | **Recording limit 9 h** | 29 min / 2 h movie limit raised to 9 h. | In the app as `rec_limit` (test 1.709) |
| 11 | **ISO-Auto up to 25600** | The ISO-Auto Upper Limit can be set to 12800 or 25600 instead of stopping at 6400. | **Done**: camera-tested on the owner's 1.6 camera; in the app as `iso_auto_high` |

## Leads

- **1:** settings `MODE_SHARP` and the per-mode `MODE_SHARP_VIVID/NATURAL/FLAT/MONOCHROME/SOFT/I_FINISH`
  (block 2 names). The image parameter builder (`0x60418d51..`, docs/FINDINGS.md) turns them into
  the sharpening strength; −2 needs to map to zero there. Caduceus E-P7 docs/SHARPENING_OFF.md did
  the same on the E-P7.
- **2:** quantisation scaler `0x603e4cb8..0x603e4d1d` (same as the E-P7's `0x603b6120`, caduceus
  docs/JPEG_QUALITY.md): `Sf` = job +20 (u16, `usJpegSf`; 0 -> caller default in d2), cached at
  `0xa26e00ec`; for luma and chroma, entry = min(255, (base x Sf + 128) >> 8), no lower clamp, into
  a stack table that then goes to the JPEG engine (`0x99901200..`) and the DQT header
  (`0x60328eb4`, template `ff db 00 c5` at `0x604e94d0`). Base tables (pointers at `0x6053eb3c`):
  luma `0x6053eb4c`, chroma `0x6053eb8c` = the JPEG Annex K Q50 tables, transposed. All-1 tables
  (true 100 %) need a min-1 clamp (base 10..121: no single Sf gives all 1s). The job also has
  `ulJpegTargetSize` / `ulJpegCodeSize` (+12/+16), so a rate control probably raises Sf for detailed
  scenes; the E-P7 measured Super Fine at Sf 0-3 (all 1s) for most files, 5-11 for detailed ones.
  Settings: compression per quality slot `MODE_SHQ_Q/HQ_Q/SQ1_Q/SQ2_Q` (0xb-0xe, values 0..2); UI
  strings SF/F/N/B. Open: where Sf is chosen per compression, and the rate control.
- **3:** solved by `tools/patch_cmode_video.py`: the menu's changeable check `0x608d522f` greyed
  out Reset / Custom Modes (0xd1d), Assign (0x13df) and Recall (0x13e0) in movie mode; with it
  answering yes, the stock save/recall keeps the movie exposure mode (camera 1.681).
- **4 (dropped):** stock has Copyright Settings (`MODE_COPYRIGHT_ONOFF`, artist/copyright names in EXIF).
  The startup text needs a string the app writes into the firmware and a place to draw it at power-on.
  Lead: an API module `LogoScreen` (`drawImage`, `existImage`, `regist`, `unregist`; name table
  `0x602633cc`, API source `OlyApiLogoScreen.cpp`, getter `0x608a16b0`, vtable `0x60b69df8`,
  wrappers around `0x608a1646` calling `0x608c3d30` / `0x608c3d3c`) and callback names
  `CBC_DRAW_OPENING_IMAGE` / `CBS_END_LOGO_IMAGE`: a power-on opening image may exist. If it does,
  the app can render the owner's text into that image (Pillow). Fallback: a text message posted
  once at power-on, with a replaced message string. Findings: the OpnScr functions are only
  reached from the debug command shell (`sdk api ... drawImage`), not at power-on; timed GUI
  messages go through `0x60ed18cd` (e.g. 0xb37 at `0x60eb11fc`).
- **5:** the E-M1 III colour engine is the E-P7's: selector `0x603def13..` checks key 11, `add 0x718,a3`,
  COLOR table `0x60529b50`, builder call `0x603def9a` (`cd 8f fd f0 60`) -> `0x603ded29`; output 12 x 24 B
  records at +688 (hue +18, lightness +22), control +976. Port of fishcu's PEN-F `image_parameters`
  (Caduceus HSL). Custom (Picture Mode entry 6) -> pipeline 11 as in the 1.595 repurpose.
  Long list (all looks in Custom's base-mode list, `--all31`, 1.692-1.695): 31/19 entries shown with names,
  but choosing any entry past the sixth restarts the camera (new values 64+, 4/6/8..30; filter pairs
  16+, colour+filter, Monotone filters + other picture types all crash). Dropped; next: SD-card loader.
- **6:** sensor driver `cam.c` states (jump table `0x6160efbc`): 3 HSSC, 4 MSSC, 5 LSSC (240 fps), 6 CLIP,
  7 HSHR, ... Cam command modes (`0x6013cd3c`): 0 HSSC, 1 MSSC, 2 LSSC, 3 CLIP, 4 HSHR, 6 4K, 7 C4K, 11 HQ.
  The exposure movie set-up `0x60437545..` takes the mode from `0x62167f30` and lets the debug override
  `0x60445254` ("exp movie cap 5/6" = LSSC, byte `0x6216c4ac`) replace it. Live view already uses 240 fps
  AE tables (`0x604325b7..`: 0xbf00/01/0a/0b with 240), so LSSC is real on this sensor. 1.697 set mode 2
  where the override would apply and the mode is 1: camera still 120 fps (clip 23.98p, 5x). 1.698 hooks the
  mode builder `0x60436f1e` (end `0x60436f3b`): 1 MSSC -> 2 LSSC and 9 MSPD -> 10 LSPD, in every mode.
  Camera 1.698: still 120 fps (10 s -> about 48 s at 23.98p), so the exposure mode record does not drive the
  sensor in High Speed movie. Next leads: the cam request queue (`0x6013b028`, list type 3 = frame rate at +8
  compared with `0x6016e037`), and module `0x6016....` with its own mode copy `0x620c7860` (set at
  `0x60163e56` from request+4; enum printed at `0x6016ada1`: STILL_HS 0, MOVIE_HS 1, HSSC 2, MSSC 3, LSSC 4,
  CLIP 5, HSHR 6, MSHR 7, 4K 8, C4K 9, PD 10, MSPD 11, LSPD 12, HQ 13, FULL 14, STILL 16; table `0x601f2950`).
- **7:** settings 0x93..0x9a `MODE_FILENAME_CUSTOM_SRGB1..4` / `_ADOBE1..4` (one character each, 0x20 = Off);
  read by `0x602cca00`; name builder `0x6065268f` ('P', month, day, number, then the custom characters, no
  check). Picker list `0x6129554c` (37 records: Off, 0-9, A-Z), descriptors `0x61295740` / `0x61295754`.
  1.699: 38-entry list at `0x600d9000` with '_' (UTF-16 '_' at `0x600411fe`): no '_' on the camera. The
  settings layer has its own list: records `0x604dc29c` + 20 x k -> 37 bytes at `0x604d9178`. 1.700 adds '_'
  there too (38 bytes at `0x600d9200`).
- **8:** English language section (block 1 entry 8): UTF-16 strings, then a u32 RAM pointer per string id
  (table at section offset `0x32c9c`, 3929 entries, RAM base `0xa402b560`), 74 zero bytes, then the
  `OlympusLanguage_enutft` trailer. `tools/patch_owner_title.py` writes the text into that padding (max 36
  characters) and repoints string `0x2e1` "Shooting Menu 1". '@' starts icon codes (`@A024@`), so emails fail.
  The Certification page (menu item `0x13be`, strings `0xa6e`/`0xabb`) shows images, not text.
- **9:** `tools/patch_iso_auto_low.py`: ISO-Auto floors 0x600 (ISO 200) -> 0x455 (L64) at `0x604372ca`,
  `0x60434633` (M) and the ISO-Auto base `0x60433c7e`. Setting 0x68d (stills Default) gets its own 21-value
  list at `0x600d9280` and number list at `0x600d92c0` (L64, L80, L100, L125, L160, 200..6400); the
  Default GUI label table at `0x61268dc0` (22 rows 25600..200, descriptors `0x61268f6c` / `0x61268f8c`)
  is replaced by a 27-row table at `0x600d9400` (strings at `0x600d9560`) and descriptor count +12 becomes
  27 / pointer +24 becomes `0x600d9400`. The old “Default 200 -> L64” stubs are no longer installed;
  200 stays the floor and L64..L160 are explicit floors. High ISO is different: see lead 11.
- **10:** `tools/patch_rec_limit.py`: `0x603442f5` (1740 s / 7200 s per movie type, as Caduceus E-P7) and the
  1740 s caps at `0x603435bb` and `0x60352732` -> 32400 s.
- **11:** `tools/patch_iso_auto_high.py`: the ISO-Auto picker already has 22 labelled rows per column
  (blob B `0x61268cb8` / `0x61268dc0`, descriptors `0x61268f6c` / `0x61268f8c`, including 12800 and 25600);
  only the setting values stop at 6400. The Upper Limit records `0x604dbf90` / `0x604dbfa4` are repointed to
  an 18-value copy of the stock list plus `0xc00` (12800) and `0xd00` (25600) at `0x600d9320` / `0x600d9360`.
  The ISO-Auto base already clamps its result to `0xd00`, so no code patch is needed; Default is left at
  6400 and the two clamps that still stop at `0xb00` only affect Default/floor. Built as a generator mod so
  it can also run on top of `iso_auto_low` (the optional L64 menu lists are merged in).
