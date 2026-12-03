# Changelog

## 0.2.1

- v1.4.12: one user reports the patch working on a real EVO 8. The README and the tool now say so. It is still not tested by me, and flashing it still needs `--untested-ok`.
- v1.4.10 is still untested on hardware.

## 0.2.0

- Added firmware v1.4.10 and v1.4.12. Both are untested on hardware, and the tool says so and needs `--untested-ok` to flash them.
- Each version is locked to Audient's stock image by SHA-256, and every patched image must unpack to stock with exactly two bytes different.
- `flash` now needs `--backup`, the stock image you saved with `read`. It reads the unit again before writing and refuses unless the unit still holds that stock image or the split image.
- `patch` and `show` accept Audient's `.img` downloads.
- The v1.4.7 split image is unchanged.

## 0.1.0

- First release: v1.4.7, tested on hardware.
