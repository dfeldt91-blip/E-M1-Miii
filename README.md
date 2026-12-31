# **CALL TO ACTION:**
I no longer have access to the AI model that was used to make this project happen for free.
I am not in a position to pay for AI usage, so this project is back on HOLD.
If you would like to support the project, I am setting up a way to donate to the AI fund.
A one month subscription to SubQ AI is $50.

I am porting the PEN-F Color Profiles to the E-M1 MIII. The Color Profile editor opens from a custom button (the repurposed Picture Mode button function) on live view and shows 12 full-width bars with each channel's value below it. The live image stays visible and the stock live-view HUD is hidden while it is open; press the button again to close it. The build is lab-verified in OM-Emu and needs camera testing.
The next step is hue shifting and luminance control for full HSL control in camera. 
IF you can help financially, this will go much faster because as of right now I do not have access to an AI that is capable of doing this.

# E-M1 Mark III Mod Builder

Build a custom, unofficial firmware bundle for the Olympus **OM-D E-M1 Mark III** camera.

**Download the latest app:** https://github.com/dfeldt91-blip/E-M1-Miii/releases

> ⚠️ **This is unofficial.** Modifying and flashing your camera's firmware is done entirely at your own risk.

## What it does

- Downloads the official **version 1.6 firmware** from Olympus/OM Digital Solutions' update server and verifies it.
- Lets you pick the mods you want and builds the `E1399999.BIN` update file.
- Walks you through installing it on the camera.
- Can also build a **stock 1.6** file with no mods, if you want to go back.
- Available as a Mac or Windows app, or as a Python script from this repository.

No firmware is stored here — the mods are edit lists applied to your own download.

## What this project covers

This is for the **E-M1 Mark III only**. I don't own other camera models and can't make or test mods for them — unless, of course, you want to send me a camera to test on and pay for return shipping. If you're looking for custom firmware for another body, check the [OM Firmware Atlas](https://xulfr.github.io/om-firmware-atlas/views/cameras/).

## This app includes:

- **Highlight/Shadow/Midtones:** can be saved per Picture Profile and ART Filter (if it reboots for Diorama, disable Diorama I/II in the Picture Mode Settings on Page D1)
- **Menu/SCP Highlight Color:** can be set to any RGB value
- **Live View Icon Transparency:** can be set to Stock/25/50/75 percent
- **Saturation:** -2 Saturation fully desaturates Picture Profiles, -1 to 2 behave stock
- **Color Profile editor:** 12-channel saturation bars with signed -5..+5 values; toggle it from a custom button on live view (repurposes the Picture Mode button function)
- **Tone Curves:** a large selection added to the Gradation menu, two configurable custom slots via the app
- **High Res Mode:** Manual/Fill Flash in Handheld (TTL lens required)
- **Digital Teleconverter:** works in High Res Mode (best results with sharpness set lower), Enabled 3x DTC, DTC button cycles through OFF/2x/3x
- **Aspect:** XPAN 65:24 - OR - 2:1 aspect can be added (not both currently)
- **White Border:** an Art Filter effect with adjustable border width
- **Focus Stacking:** in-camera, with all lenses
- **Auto-ISO:** can be set to low ISO 64, max ISO 25600
- **Video:** recording limit raised from 29 minutes to 9 hours
- **Custom C1-C4:** video mode can be saved
- **Art Filter:** monochrome Key Line II
- **Custom Buttons:** more options for the right and down buttons
- **Underscore** as an option in custom filenames
- **Custom text** at the top of the first menu page — I use mine for name/phone in case it's lost or stolen; it survives a factory reset

## BUGS​

The Diorama I/II bug should be fixed now. If the camera reboots when you pass Diorama I/II in the picture profile menu on the SCP then disable it on Page D1 in the settings by unchecking Diorama I/II.

## Working on

- **HSL Color Profile** - The Color Profile editor draws 12 full-width channel-coloured bars with the signed value under each bar; inactive channels are dim/transparent and the selected channel is bright with a white underline. A custom button (the repurposed Picture Mode button function) toggles it over live view, hiding the live-view HUD while keeping the live image; UP/DOWN edit the selected channel, LEFT/RIGHT and the dials select a channel, and the same button or OK/MENU/INFO closes it. Build `out/E1399999_cp_2518_editor_fix.BIN` (also `out/E1399999.BIN`, version `0x2518`). Raw arrow/dial input is caught in the stock key translator, drawing is deferred to the end of the GUI event through the stock OSD flush, and the channel palette is written directly into both VSC palette banks and refreshed on every active OSD flush and GUI event while active. The same button or a first shutter half-press closes it. Camera testing is pending. Hue shifting and luminance control are the next HSL step.

## Credits

Thank you to **Olympus**, **GitHub**, **OpenCode**, **Caduceus**, **Fishcu**, **Xdel** and many others whose work helped make this possible.

## Support

I don't have PayPal or other money apps for donations, but my three Kitty Kats put together an Amazon wishlist if you'd like to show appreciation for the effort:
https://www.amazon.com/hz/wishlist/ls/1W2EOKOSMBU49
