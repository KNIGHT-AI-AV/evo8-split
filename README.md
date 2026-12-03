# EVO 8 Split

Make an Audient EVO 8 start up with two separate stereo outputs: USB 1-2 on outputs 1-2 and headphone 1, USB 3-4 on outputs 3-4 and headphone 2. It works with an iPhone or iPad and no computer, so apps like Loopy Pro can send different mixes to each pair.

## Quick start (Windows)

1. Download `EVO8Split.exe` from the [latest release](https://github.com/KNIGHT-AI-AV/evo8-split/releases/latest).
2. Close the EVO app and plug the EVO 8 into the PC with its USB cable.
3. Double-click `EVO8Split.exe` and follow the steps.

It finds your EVO 8, saves a backup of its current firmware in `Documents\EVO8 Split`, and says what will change. Nothing is written until you type YES. When it's done, unplug the EVO 8 and plug it into your iPhone or iPad.

To undo it, run `EVO8Split.exe` again with the EVO 8 plugged into the PC and type RESTORE.

Windows may say the app is from an unknown publisher, because it is not code-signed. Choose More info, then Run anyway. You also need the Audient EVO driver on the PC, the same one the EVO app uses.

The steps are plain text, so they work with a screen reader such as NVDA or Narrator.

## Why I made this

I play live with Loopy Pro on an iPhone through an EVO 8. I need music and the click on outputs 1-2 and headphone 1, and music only on outputs 3-4 for the front of house.

The EVO 8 has no memory for its mixer. Every time it powers up, it copies USB 1-2 onto outputs 3-4 and ignores USB 3-4. On a computer the EVO app fixes that while it runs. On a phone there is no EVO app, so outputs 3-4 always mirrored 1-2. I had a show coming up and this interface was the one I had, so I changed the firmware's start-up routing.

## What it changes

Two numbers in the firmware's power-up routing. Nothing else.

| | Stock v1.4.7 | EVO 8 Split |
|---|---|---|
| Output 1 | USB 1 | USB 1 |
| Output 2 | USB 2 | USB 2 |
| Output 3 | USB 1 | USB 3 |
| Output 4 | USB 2 | USB 4 |

The headphone jacks follow their output pair, as before: headphone 1 follows outputs 1-2 and headphone 2 follows outputs 3-4. Inputs, gain, phantom power, buttons and sample rates are untouched. With the EVO app open on a computer, the app still sets the mix the way it always did.

## Tested

On my own EVO 8 (firmware v1.4.7), with an iPhone running Loopy Pro:
- metronome sent to 3-4 plays only in headphone 2, and to 1-2 only in headphone 1
- the split holds after a full power-off and after unplugging and plugging back in
- the firmware read back from the unit after flashing matches the patched image byte for byte

One unit, one person. Treat it as a hobby project, not a product.

## Supported firmware

| Firmware | Status |
|---|---|
| v1.4.7 | Tested on hardware (my unit) |
| v1.4.10 | Untested on hardware |
| v1.4.12 | Not tested by me; one user reports it working |

For v1.4.10 and v1.4.12 I have only checked the patch offline. It is the same two-value change in the same start-up code, both checksums are rebuilt, and the patched firmware unpacks to stock with exactly those two bytes different. One user has reported that the v1.4.12 patch works on their EVO 8. Nobody has reported flashing v1.4.10 yet. The tool labels both versions and needs an extra flag to flash them.

## Requirements

- Audient EVO 8 on firmware v1.4.7, v1.4.10 or v1.4.12 (the tool checks and refuses anything else)
- Windows PC with the Audient EVO driver installed
- Nothing else for `EVO8Split.exe`. To run the source instead, Python 3.10 or newer, no extra packages.

## Commands for scripting

The guided mode above is the easy way. The same tool also takes commands (`EVO8Split.exe` or `python evo8split.py`). Close the EVO app, connect the EVO 8 to the PC by USB, then:

```
python evo8split.py read backup.bin
python evo8split.py patch backup.bin split.bin
python evo8split.py flash split.bin --backup backup.bin --yes
```

1. `read` saves the firmware that is on your unit. Without a file name it saves to `Documents\EVO8 Split`. It never overwrites an existing file. Keep the backup, it is your way back. If it says the version is not supported, stop there.
2. `patch` only accepts an exact Audient stock image of a supported version and only writes the exact expected result.
3. `flash` needs the backup you saved with `read`, and it must be the stock image for the same version. Before writing, it reads the unit again and refuses unless the unit still holds that stock image or the split image. It then writes and reads the result back to confirm.
4. Unplug the EVO 8 and plug it into your phone.

On v1.4.10 or v1.4.12, `flash` also needs `--untested-ok`.

To go back to stock:

```
python evo8split.py flash backup.bin --backup backup.bin --yes
```

`python evo8split.py show FILE` says what any supported image does at power-up. `patch` and `show` also accept the `.img` file from Audient's update site.

Audient firmware updates replace this patch. If you install one and still want the split, run `read` and `patch` again for the new version, if it is supported.

## Risk

Writing firmware can brick a device. The tool checks every hash before it writes and reads the result back, and the change is two values in a start-up table. I flashed my own unit on v1.4.7 and it works. One user reports v1.4.12 working, and v1.4.10 is untested on hardware. Use it at your own risk.

## How it works

The firmware is stored nibble-swapped and compressed with a small LZ scheme. A routine at the end of the image unpacks it at boot. At power-up the code sets four mixer crosspoints, and the patch changes two of them. The image carries two CRC-32 checksums, and the tool recomputes both. Details are in [docs/how-it-works.md](docs/how-it-works.md).

## Not included

This repository contains no Audient firmware or software. The tool reads the firmware from your own unit, or you can use the file for your version from Audient's update site.

Not affiliated with or endorsed by Audient. "Audient" and "EVO" are their trademarks. Loopy Pro is made by A Tasty Pixel.

MIT license.
