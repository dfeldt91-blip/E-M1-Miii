# The E-M1 Mark III Mod Builder App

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

- **Color Profile:** The Color Profile mod repurposes I-Enhanced as Color Profile and adds a custom button to enter the 12-channel saturation, luminance and hue editors. The I-Enhanced profile is named Color Profile. Each mode keeps its own saturation, luminance and hue values.
- **Highlight/Shadow/Midtones:** can be saved per Picture Profile and ART Filter (Reboots for Diorama? Disable Diorama I/II in the Picture Mode Settings on Page D1)
- **Menu/SCP Highlight Color:** can be set to any RGB value
- **Live View Icon Transparency:** can be set to Stock/25/50/75 percent
- **Saturation:** -2 Saturation fully desaturates Picture Profiles, -1 to 2 behave stock
- **Color Profile editor:** 12-channel saturation bars with signed -5..+5 values, 12-channel luminance bars, and 12-channel Hue Shifting bars with signed -7..+7 values, stored per Color Profile mode; toggle the pages from a custom button on live view (repurposes the Picture Mode button function); the front dial selects the channel and the rear dial changes the value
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

1. The Diorama I/II bug should be fixed now. If the camera reboots when you pass Diorama I/II in the picture profile menu on the SCP then disable it on Page D1 in the settings by unchecking Diorama I/II.

2. The Color Profile editor has a slight flicker when changing values. Plugging a USB in to the computer while the editor is open causes the editor to remain on screen until unplugged.

## Working on

- **Monochrome Profile?!** There is an odd graphics glitch with what looks like a wide transparent bar chart that is ever so slightly delayed so you can see the outline of the transparent glitch. I tried to get it figured out but wasn't able to a few weeks ago.

## Credits

Thank you to **Olympus**, **GitHub**, **OpenCode**, **Caduceus**, **Fishcu**, **Xdel** and many others whose work helped make this possible.

## Support

Thank you to ac6044cw on MU-43.com for donating to pay for a month of AI usage!
With his support, full HSL control (Hue/Saturation/Luminance) is now working on the E-M1 MIII.

If you would like to be a part of this project and support, please reach out and we can figure out a way for you to donate.
