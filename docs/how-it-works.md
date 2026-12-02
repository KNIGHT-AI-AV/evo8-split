# How it works

Notes on the EVO 8 v1.4.7 firmware image (73,472 bytes, the file Audient's update server serves for v1.4.7, and the same bytes the unit returns over DFU).

## Storage

Every byte in the file has its two nibbles swapped. Swapping them back gives a normal XMOS boot image that starts with the tag 0x0FF51DE.

## Header and checksums

Header words (little-endian, after the swap):

| Word | Meaning |
|---|---|
| 0 | tag 0x0FF51DE |
| 1 | CRC of the first page |
| 2 | CRC of the whole image |
| 3 | feature bits |
| 4, 6 | image length |
| 11, 12 | offsets of the switch-setup and core headers |

Both checksums are standard CRC-32 (zlib) of 4 zero bytes followed by the image from offset 0x0C. Word 1 runs to offset 0x100, and word 2 to the image length. The boot loader also checks the tag and the feature bits. There is no signature. If a checksum fails, the loader boots the previous or factory image.

## Compressed payload

The application starts at offset 0x7A0. A short stub copies the image up in RAM and calls a decompressor stored at the end of the image. The compressed stream runs from 0x7D6 to 0x11D7C and unpacks to RAM at 0x40000.

The stream is plain bytes, except for three marker bytes that start copy tokens:

| Marker | Bytes | Length | Distance back |
|---|---|---|---|
| 0x9E | b | `(b >> 4) + 3` | `(b & 15) * 2` |
| 0xDF | b | `(b >> 6) + 3` | `((b & 63) + 15) * 2` |
| 0xBB | b, b2 | `(b >> 3) + 3` | `((((b & 7) << 8) + b2) + 15) * 2` |

A marker followed by 0 is the marker byte itself.

## The routing

The mixer has 4 mixes (one per output) and 10 inputs: analog inputs 1-4, then USB playback 1-6. Weights sit in a table indexed by `mix * 10 + input`. At power-up the firmware clears the table and sets four entries to unity gain:

| Stock index | Meaning | Split index | Meaning |
|---|---|---|---|
| 4 | Out1 <- USB 1 | 4 | Out1 <- USB 1 |
| 15 | Out2 <- USB 2 | 15 | Out2 <- USB 2 |
| 24 | Out3 <- USB 1 | 26 | Out3 <- USB 3 |
| 35 | Out4 <- USB 2 | 37 | Out4 <- USB 4 |

In the unpacked code these are `ldc r2, N` instructions at RAM 0x4D0E2 and 0x4D0F6. The patch changes 0x18 to 0x1A and 0x23 to 0x25.

## Keeping the stream the same length

The decompressor finds the end of the stream from its own position, so the compressed stream has to keep its exact length. One of the two changed bytes sat inside a copy token, which costs one extra byte to re-encode. Elsewhere, two adjacent copy tokens can be written as one token with the same output, which saves that byte back. The tool unpacks the old and new streams and confirms that only the two intended bytes differ.

## Flashing

The Audient Windows driver exposes DFU functions (`TUSBAUDIO_StartDfuUpload`, `TUSBAUDIO_StartDfuDownload` and others) in `audientusbaudioapi_x64.dll`. The DFU calls take a device index, not a handle. `tusbaudio.py` calls them through ctypes. Reading back from a stock unit returns the same 73,472 bytes as Audient's v1.4.7 download.
