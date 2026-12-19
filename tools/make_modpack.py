#!/usr/bin/env python3
"""Regenerate builder/mods.json from the patch tools (developer step, not needed by users).

  MN10300_BIN=.../bin python3 tools/make_modpack.py OLY_E_139_1600_0000_0000.BIN [builder/mods.json]

Runs every patch tool below on the official 1.6 file on its own, expands both olycompress blobs of the
result and records the changed bytes as {runtime address, new bytes}. Only new bytes are stored, plus
a SHA-256 of the stock bytes under each mod's edits (so the builder can tell if the base is wrong
without the pack containing OM's firmware). Fails if two mods touch the same byte, or if all mods
applied together differ from running the tools one after another.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import olyfw  # noqa: E402
import modcore  # noqa: E402

# id, tool, extra args, title, description, camera status, requires
MODS = [
    ("mono_creator", "patch_mono_creator.py", [], "Monochrome Creator picture mode",
     "The Monotone Picture Mode becomes the Monochrome Creator pipeline (type 12, "
     "profile SET1), so the creator's level, film grain and vignette (shading) are "
     "applied. The mode's two SCP cells become Film Grain (Off/Low/Medium/High) and "
     "Shading (-5..+5) instead of the stock Monotone filter and colour.",
     "Not tested on the camera yet; built and checked in the E-M1 III emulator.", []),
    ("panorama", "patch_aspect.py", ["--stage18"], "XPAN Aspect (65:24) with XPAN icons",
     "Adds a 65:24 Panorama aspect (menu, live-view frame, AF areas, ORF frame) with its own "
     "\"XPAN\" icons in the Super Control Panel.",
     "Aspect worked on the camera (1.5 build); icons: 1.666 (XPAN in the SCP option lists, "
     "main SCP cell shows a 17:9 label).", []),
    ("stack_any_lens", "patch_stack_any_lens.py", [], "Focus stacking with any lens",
     "Removes the lens check for in-camera focus stacking (the change in E1399999_Focus_Stack.BIN).",
     "Worked on the camera (1.5 build).", []),
    ("keyline_mono", "patch_keyline_mono.py", [], "Key Line II in black and white",
     "Art filter Key Line II gets a grey (monochrome) toning instead of colour.",
     "Worked on the camera (1.5 build).", []),
    ("arrow_keys", "patch_buttons.py", [], "More arrow-key functions",
     "The arrow keys can be assigned 25 functions for stills and 15 for movies.",
     "Not tested on the camera yet.", []),
    ("joystick_magnify", "patch_joystick_magnify.py", [], "Magnify on the joystick center button",
     "Adds Magnify as a fourth choice for the joystick center button (next to Off, Home and AF "
     "Area Select), so the button can enlarge the live view for checking focus.",
     "Not tested on the camera yet.", []),
    ("picture_mode_button", "patch_picture_mode_button.py", [], "Picture Mode on a custom button",
     "Adds 'Picture Mode' to the Button Function picker. Pressing the assigned button cycles "
     "i-Enhance -> Vivid -> Natural -> Muted -> Portrait -> Monochrome -> Custom; Soft Focus, art "
     "filters and the rest of the stock Picture Mode list are skipped. The stock cycle table is "
     "kept unchanged so the camera keeps the button assignment.",
     "Five-profile version worked on the camera (test 1.755); Portrait/Custom expansion needs re-test.", []),
    ("hhrs_flash", "patch_hhrs_flash.py", [], "Flash in handheld High Res",
     "Allows the flash setting in handheld High Res Shot and offers both Fill In and Manual flash "
     "with every flash type (tripod and handheld).",
     "Flash worked on the camera (1.5 build); Fill In + Manual for all flash types: test 1.745.", []),
    ("dtc_highres", "patch_dtc_highres.py", [], "Digital Teleconverter in High Res",
     "Keeps Digital Teleconverter enabled in the special drive modes where stock forces it off, "
     "including the High Res variants. Camera-tested (1.F): the shot completes and plays back; "
     "output resolution not yet measured.",
     "Camera-tested (1.F); DTC allowed in High Res, shot and playback OK.", []),
    ("dtc_cycle", "patch_dtc_cycle.py", [], "Digital Teleconverter 1x/2x/3x cycle",
     "The Digital Teleconverter button cycles 1x -> 2x -> 3x instead of turning 2x on and off. "
     "A stub advances setting 0x21 (100/200/300) and keeps 0x22 in sync; the rest of the stock "
     "handler still runs.",
     "Not tested on the camera yet.", []),
    ("hires_art", "patch_hires_art.py", [], "Art filters in High Res",
     "Allows art filters and e-Portrait with High Res Shot. The JPEG gets the filter's colour and "
     "tone, but High Res Shot has no art-effect pass.",
     "Worked on the camera (1.5 build), colour only.", []),
    ("scp_menu", "patch_scp_menu.py", [], "SCP button cell opens the main menu",
     "The bottom-right cell of the Super Control Panel (Button Function) opens the main menu instead, "
     "like pressing MENU on the SCP.",
     "Worked on the camera (1.6 build 1.679, menu and title).", []),
    ("sharp_scale", "patch_sharp_off.py", [], "Sharpness -2 = off (linear scale)",
     "Sharpness becomes a straight scale of the stock +2 strength: -2 off, -1 25 %, 0 50 %, +1 75 %, "
     "+2 100 %. Stock -2 still sharpens. Flat and Log video keep their stock sharpening.",
     "Worked on the camera (1.6 build 1.680).", []),
    ("sat_zero", "patch_sat_zero.py", [], "Saturation -2 = zero (monochrome)",
     "Picture Mode Saturation -2 becomes zero saturation (fully desaturated) instead of the stock low value. "
     "-1, 0, +1 and +2 stay stock. Flat and Log keep their stock handling.",
     "Camera-tested: -2 is zero saturation, -1 to +2 work as stock.", []),
    ("sat_range", "patch_sat_range.py", [], "Saturation -5..+5 in single steps",
     "Picture Mode Saturation gets the full -5..+5 scale in steps of one: -5 is zero saturation "
     "(monochrome), 0 is the stock neutral and +5 is the stock maximum. -2..+2 keep their stock "
     "look, in every picture mode. The menu, the SCP and all picture modes use the same 11-step scale.",
     "Not tested on the camera yet.", []),
    ("hs_per_mode", "patch_hs_per_mode.py", ["--direct"], "Highlight & Shadow per picture mode",
     "Highlight & Shadow Control keeps its own LOW/MIDDLE/HIGH values for every Picture Mode and "
     "swaps them when the mode changes, so each profile comes back with its own shadow, midtone "
     "and highlight adjustment. The swap runs at the property layer and writes the property data "
     "directly (no firmware calls); the values are stored per profile and survive a power cycle.",
     "Works on the camera (2026-12-18): per-mode H&S, no reboot, survives a power cycle.", []),
    ("cmode_video", "patch_cmode_video.py", [], "Custom Modes C1-C4 in video",
     "Assign to Custom Mode also works with the dial on movie. A C slot saved there opens in video "
     "mode with its movie settings; a slot saved in a photo mode stays photo.",
     "Worked on the camera (1.6 build 1.681).", []),
    ("filename_underscore", "patch_filename_char.py", [], "Underscore in Edit Filename",
     "Edit Filename also offers '_' (after Z), for sRGB and Adobe RGB, so a file name can start with "
     "an underscore. Note: by the DCF standard a leading '_' marks Adobe RGB files.",
     "Worked on the camera (1.6 build 1.700).", []),
    ("iso_auto_low", "patch_iso_auto_low.py", [], "ISO-Auto down to L64",
     "ISO-Auto can go down to ISO 64 instead of stopping at 200. In M it always can; in P, A and S set "
     "ISO-Auto Default to 200 for no floor (Default 250 or higher still works as the floor). Upper Limit "
     "and the menus are unchanged.",
     "Camera: M down to 64 (1.706); P/A/S version in 1.708/1.709.", []),
    ("rec_limit", "patch_rec_limit.py", [], "Movie recording limit 9 hours",
     "Raises the 29-minute (and 2-hour) movie recording limit to 9 hours. The camera still starts a new "
     "file at the file-size limit; card space, battery and the heat cut-out still stop recording. Same "
     "change as Caduceus' camera-tested E-P7 patch.",
     "Built into test 1.709.", []),
    ("art_gradation", "patch_art_gradation.py", [], "More tone curves in Gradation",
     "Gradation (every picture mode, menu and Super Control Panel) gets 19 more curves after Low Key, from "
     "washed out to contrasty: Faded Matte, Washed Out, Soft Matte, Airy Pastel, Low Con Film, Faded Blacks, "
     "Cine Rolloff, Matte S Curve, Neutral Soft, Bright Open, Soft S Curve, Film S Curve, Crisp, Dark Moody, Punchy S Curve, Slide Film, "
     "Hard S Curve, Crushed Silver, Graphic (names in English menus). Highlight & Shadow Control applies on top. "
     "Two more options, Custom1 and Custom2, take your own curves: draw them with 'Edit curve' (empty = no change). "
     "The small Gradation cell in the SCP grid shows AUTO for all the new options; Contrast has no effect with them.",
     "Art curve version worked on the camera (1.719 / 1.728); user slots 1.740; designed set: test 1.741.", []),
    ("drive_single_toggle", "patch_drive_single_toggle.py", [],
     "Mechanical Single checkbox in j/Y Settings (v2 test)",
     "Adds a labelled 'Single' checkbox for mechanical Single in j/Y Settings (Custom Menu D2). "
     "Unchecking it makes Single unavailable in the Drive/SCP picker. The v2 camera test showed the "
     "option greyed out but its row still drawn.",
     "v2 camera test: checkbox appears; unchecking greys Single out in the SCP Drive picker, but the row remains visible.", []),
]


# Generated at build time by the app (tools/modcore.py GENERATORS): id, title, description, status,
# requires, options {name: {label, default, min, max}}
GENERATED = [
    ("white_frame", "Frame art effect: plain white border (also in Panorama)",
     "The Frame art effect becomes a clean white border instead of the grungy film edge. When the Panorama "
     "mod is enabled, the white border is added there too.",
     "Worked on the camera (1.6 builds 1.664 white border, 1.665 Panorama).", [],
     {"width_pct": {"label": "Border width (% of the short side)", "default": 3, "min": 0.5, "max": 20}}),
    ("owner_title", "Owner name and phone in the main menu",
     "The 'Shooting Menu 1' title at the top of the main menu shows your text instead, e.g. your name "
     "and phone number, so a lost or stolen camera can be traced back to you. Up to 36 characters; "
     "'@' (email) does not display. English menus only.",
     "Worked on the camera (1.6 build 1.701; an email with @ did not display).", [],
     {"text": {"label": "Owner text (name, phone)", "default": "", "text": True, "max_len": 36}}),
    ("iso_auto_high", "AUTO ISO Upper Limit up to 25600",
     "ISO-Auto Upper Limit also offers 12800 and 25600 in photo and movie modes. The picker already has "
     "labels for them; this enables the corresponding values. ISO-Auto Default still stops at 6400. "
     "Can be combined with the L64 mod. Camera-tested on 1.6.",
     "Camera-tested on 1.6 by the owner: Upper Limit offers 12800/25600 and reaches them.", [], {}),
    ("menu_colour", "Menu Highlight Color",
     "The menu and SCP selection highlight can be any color instead of the stock yellow. Pick a color "
     "with the RGB picker (Stock keeps the original). Rotates the accent colors of the camera's menu "
     "palettes, keeping their shades and transparency.",
     "EXPERIMENTAL: not camera-tested. Palette entries verified in the 1.6 firmware image; the menu and "
     "SCP were run in an E-M1 III emulator.", [],
     {"colour": {"label": "Highlight color", "default": "", "rgb": True}}),
    ("lv_overlay_alpha", "Live View Overlay Transparency",
     "The white icons, marks and text drawn over the live view become translucent instead of bright "
     "white. One palette entry paints the whole overlay; this lowers its opacity by 25, 50 or 75 per cent.",
     "EXPERIMENTAL: not camera-tested. The overlay entry was identified in an E-M1 III emulator (one "
     "entry paints all 8,586 white overlay pixels).", [],
     {"level": {"label": "Icon transparency", "default": "50",
                "choices": [["off", "Off (stock)"], ["25", "25% transparent"], ["50", "50% transparent"],
                            ["75", "75% transparent"]]}}),
]


def run_tool(tool, args, src, dst):
    r = subprocess.run([sys.executable, os.path.join(HERE, tool), src, dst] + args,
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("%s failed:\n%s%s" % (tool, r.stdout, r.stderr))


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    src = argv[0]
    dst = argv[1] if len(argv) > 1 else os.path.join(HERE, "..", "builder", "mods.json")
    fw = olyfw.read(src)
    sha = hashlib.sha256(fw).hexdigest()
    if sha != modcore.STOCK_SHA256:
        sys.exit("not the official 1.6 file (sha256 %s)" % sha)
    sblocks = olyfw.unpack_blocks(fw)
    stock = modcore.runtime_image(sblocks[0]["plain"])
    splains = [b["plain"] for b in sblocks]
    pack = {"format": 1, "firmware": {"name": modcore.STOCK_NAME, "sha256": sha, "size": len(fw)}, "mods": []}
    owner = {}
    merged = [bytearray(stock)] + [bytearray(p) for p in splains[1:]]
    with tempfile.TemporaryDirectory() as tmp:
        for mid, tool, args, title, desc, status, req in MODS:
            out = os.path.join(tmp, mid + ".BIN")
            run_tool(tool, args, src, out)
            edits = modcore.block_diffs(sblocks, olyfw.unpack_blocks(olyfw.read(out)))
            for blk, a, new in edits:
                o = a - modcore.BASE if blk == 0 else a
                for x in range(o, o + len(new)):
                    if (blk, x) in owner:
                        sys.exit("%s and %s both change block %d %#x" % (owner[(blk, x)], mid, blk, a))
                    owner[(blk, x)] = mid
                merged[blk][o:o + len(new)] = new
            pack["mods"].append({
                "id": mid, "title": title, "description": desc, "camera": status, "requires": req,
                "stock_sha256": modcore.stock_digest(stock, edits, splains),
                "edits": [[blk, "%#x" % a, new.hex()] for blk, a, new in edits]})
            print("%-15s %3d edits %6d bytes  blocks %s" % (mid, len(edits), sum(len(n) for b, a, n in edits),
                                                         sorted({b for b, a, n in edits})))
        # all tools one after another must give the same image as the merged edit lists
        cur = src
        for mid, tool, args, *_ in MODS:
            nxt = os.path.join(tmp, "chain_" + mid + ".BIN")
            run_tool(tool, args, cur, nxt)
            cur = nxt
        cb = olyfw.unpack_blocks(olyfw.read(cur))
        chain = [modcore.runtime_image(cb[0]["plain"])] + [b["plain"] for b in cb[1:]]
        if chain != [bytes(x) for x in merged]:
            sys.exit("merged edit lists differ from the chained tools")
        print("merged edit lists == chained tools")
    for m in pack["mods"]:                 # edit-list mods that also run a build-time generator
        if m["id"] == "art_gradation":
            m["generator"] = "art_gradation"
            m["options"] = {"curve%d" % i: {"label": "Custom%d curve (in:out points, 0-255)" % i, "default": "",
                                            "text": True, "curve": True} for i in (1, 2)}
        elif m["id"] == "panorama":         # XPAN icons are part of the one Panorama option
            m["generator"] = "panorama_icons"
    for mid, title, desc, status, req, opts in GENERATED:
        pack["mods"].append({"id": mid, "title": title, "description": desc, "camera": status, "requires": req,
                             "generator": mid, "options": opts})
    with open(dst, "w") as fh:
        json.dump(pack, fh, indent=1)
        fh.write("\n")
    print("wrote", dst)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
