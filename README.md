# EVO 8 Split

Make an Audient EVO 8 start up with two separate stereo outputs: USB 1-2 on outputs 1-2 and headphone 1, USB 3-4 on outputs 3-4 and headphone 2. It works with an iPhone or iPad and no computer, so apps like Loopy Pro can send different mixes to each pair.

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

On my own EVO 8, with an iPhone running Loopy Pro:
- metronome sent to 3-4 plays only in headphone 2, and to 1-2 only in headphone 1
- the split holds after a full power-off and after unplugging and plugging back in
- the firmware read back from the unit after flashing matches the patched image byte for byte

One unit, one person. Treat it as a hobby project, not a product.

## Requirements

- Audient EVO 8 on firmware v1.4.7 (the tool checks and refuses anything else)
- Windows PC with the Audient EVO driver installed
- Python 3.10 or newer, no extra packages

## Use

Close the EVO app, connect the EVO 8 to the PC by USB, then:

```
python evo8split.py read stock.bin
python evo8split.py patch stock.bin split.bin
python evo8split.py flash split.bin --yes
```

1. `read` saves the firmware that is on your unit. Keep `stock.bin`, it is your way back.
2. `patch` only accepts Audient's exact v1.4.7 image and only writes the exact image I tested.
3. `flash` writes it, then reads it back to confirm.
4. Unplug the EVO 8 and plug it into your phone.

To go back to stock:

```
python evo8split.py flash stock.bin --yes
```

`python evo8split.py show FILE` prints the power-up routing inside any v1.4.7 image.

Audient firmware updates replace this patch. If you install one and still want the split, flash `split.bin` again.

## Risk

Writing firmware can brick a device. The tool checks every hash before it writes and reads the result back, and the change is two values in a start-up table. I flashed my own unit with it and it works. Use it at your own risk.

## How it works

The firmware is stored nibble-swapped and compressed with a small LZ scheme. A routine at the end of the image unpacks it at boot. At power-up the code sets four mixer crosspoints, and the patch changes two of them. The image carries two CRC-32 checksums, and the tool recomputes both. Details are in [docs/how-it-works.md](docs/how-it-works.md).

## Not included

This repository contains no Audient firmware or software. The tool reads the firmware from your own unit, or you can use the v1.4.7 file from Audient's update site.

Not affiliated with or endorsed by Audient. "Audient" and "EVO" are their trademarks. Loopy Pro is made by A Tasty Pixel.

MIT license.
