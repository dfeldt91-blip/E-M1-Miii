Notice: Project is discontinued (in a good working state).
This app and the resulting modded firmware isn't buggy. I'm sure you'll find something useful.
However, this is likely the last time this will be updated. 

Also, you should reach out to those close to you. They might need you.
The world is unkind to a lot of people. I'm sorry if you're going through it as well.
- Daniel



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

## Latest Version (1.33)
1.32 does not offer new mods, only adds ability to upload a photo for use in creating two custom tone curves.

The latest release has a new UI and includes:

- **Menu/SCP Highlight Color:** can be set to any RGB value
- **Live View Icon Transparency:** can be set to Stock/25/50/75 percent
- **Saturation:** -2 Saturation fully desaturates Picture Profiles, -1 to 2 behave stock
- **Tone Curves:** a large selection added to the Gradation menu, two configurable custom slots via the app
- **High Res Mode:** Manual/Fill Flash in Handheld (TTL lens required)
- **Digital Teleconverter** works in High Res Mode (best results with sharpness set lower), Enabled 3x DTC, DTC button cycles through OFF/2x/3x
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

## Working on

- HSL (Hue/Saturation/Luminance) Editor is just about ported to the E-M1 MIII. Working on opening the editor.
- Red Night Mode - 100% functional in camera, building switch to enable in real time, then will release.
- Per-profile shadow / midtone / highlight settings - This is extremely difficult. I have it working in an emulator, but it will not boot in camera. Very frustrating.
- Full-sensor highlight/shadow metering
- Various picture and art profile mods

## Credits

Thank you to **Olympus**, **GitHub**, **OpenCode**, **Caduceus**, **Fishcu**, **Xdel** and many others whose work helped make this possible.

## Support

I don't have PayPal or other money apps for donations, but my three Kitty Kats put together an Amazon wishlist if you'd like to show appreciation for the effort:
https://www.amazon.com/hz/wishlist/ls/1W2EOKOSMBU49




<img width="980" height="695" alt="Screenshot 2026-12-11 at 10 09 53 AM" src="https://github.com/user-attachments/assets/1565101b-d41d-4f31-805d-39f94b5a04d4" />
<img width="984" height="694" alt="Screenshot 2026-12-11 at 10 10 07 AM" src="https://github.com/user-attachments/assets/d199aea7-d8ed-4fe6-a6d9-06a702240265" />
<img width="984" height="695" alt="Screenshot 2026-12-11 at 10 10 30 AM" src="https://github.com/user-attachments/assets/ff522883-f47e-4f1c-b471-03637217ff53" />
<img width="982" height="692" alt="Screenshot 2026-12-11 at 10 10 50 AM" src="https://github.com/user-attachments/assets/8f76f1d2-d7ec-4053-8dc2-bcc34f209959" />
<img width="981" height="692" alt="Screenshot 2026-12-11 at 10 11 08 AM" src="https://github.com/user-attachments/assets/79a82a5e-0940-404f-8987-47aea220a240" />
<img width="906" height="745" alt="Screenshot 2026-12-11 at 10 11 29 AM" src="https://github.com/user-attachments/assets/6e09e48b-4e0e-4fea-a5b1-73339ba4871d" />
