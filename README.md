(Pictured UI not in app yet, next release!)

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

- **Highlight/Shadow/Midtones:** can be saved per Picture Profile and ART Filter
- **Menu/SCP Highlight Color:** can be set to any RGB value
- **Live View Icon Transparency:** can be set to Stock/25/50/75 percent
- **Saturation:** -2 Saturation fully desaturates Picture Profiles, -1 to 2 behave stock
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

For some reason, Diorama I/II are causing the camera to reboot if you scroll to them in the Picture Profile/Art Filter list. I am not sure what is causing it but will look into it. So if you are going to flash the firmware and have the same issue, disable Diorama I/II ART Filters in the menu system:
- Press MENU > Tab 5 (Gear/Cog) > Page D1 > Picture Mode Settings > uncheck Diorama I/II

## Working on

- **Gradation options in Art Filters** - Currently functions, SCP cell is blank but opens on OK press, per filter gradation storage not working yet.
- HSL (Hue/Saturation/Luminance) Editor is just about ported to the E-M1 MIII. Working on opening the editor.
- **Red Night Mode** - 100% functional in camera, building switch to enable in real time, then will release.
- Full-sensor highlight/shadow metering
- Various picture and art profile mods

## Credits

Thank you to **Olympus**, **GitHub**, **OpenCode**, **Caduceus**, **Fishcu**, **Xdel** and many others whose work helped make this possible.

## Support

I don't have PayPal or other money apps for donations, but my three Kitty Kats put together an Amazon wishlist if you'd like to show appreciation for the effort:
https://www.amazon.com/hz/wishlist/ls/1W2EOKOSMBU49



<img width="1080" height="860" alt="Screenshot 2026-12-19 at 5 14 19 PM" src="https://github.com/user-attachments/assets/bb895aad-ab9f-48b3-ae1f-f0ab0b07fc38" />
<img width="1070" height="856" alt="Screenshot 2026-12-19 at 5 14 28 PM" src="https://github.com/user-attachments/assets/8b3ca75f-1d32-4a2e-be47-4c43674d39aa" />
<img width="1073" height="852" alt="Screenshot 2026-12-19 at 5 14 37 PM" src="https://github.com/user-attachments/assets/de97f2d8-d35f-441b-ba15-4dff15f8d106" />
<img width="1077" height="859" alt="Screenshot 2026-12-19 at 5 14 46 PM" src="https://github.com/user-attachments/assets/593ba902-f8a0-4a6b-8315-4a8f12e1cc36" />
<img width="1072" height="855" alt="Screenshot 2026-12-19 at 5 14 55 PM" src="https://github.com/user-attachments/assets/daec91b2-0838-4c62-8408-8b0b4e7eeace" />
