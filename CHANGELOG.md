# Changelog

## 0.4.1

- If a write does not finish, the message now says only what is known: don't unplug the EVO 8, run EVO 8 Split again, or restore your saved backup. It no longer claims the EVO keeps working on its previous firmware, which has not been proven on the EVO 8.
- The format notes now say the checksum fallback is XMOS's documented behaviour, not tested on the EVO 8.

## 0.4.0

- RESTORE works without a backup: it downloads Audient's stock firmware for your version from Audient's update site and checks it against the known fingerprint first. New `download` command does the same.
- Unsupported firmware now gets a next step: update to 1.4.7 or 1.4.12 with Audient's own tools, then run EVO 8 Split again.
- New guide: using the split EVO 8 with an iPhone or iPad, including Loopy Pro.
- README: Uninstall and Questions sections, including what to do on a Mac.

## 0.3.0

- Guided mode: run `EVO8Split.exe` (or the script with no arguments) and follow the steps. It finds the EVO 8, offers to close the EVO app, saves a backup, says what will change, writes only after you type YES (UNTESTED for versions not tested on hardware), checks the result, and tells you what to do next. Run it again and type RESTORE to put stock firmware back.
- `EVO8Split.exe` on the release: no Python needed.
- Errors now say what happened and what to do, in plain words.
- Output reads well with a screen reader: "Output 3 plays USB 3".
- Backups are never overwritten. Without a file name they go to `Documents\EVO8 Split`, named by version and kind, and an identical backup is reused.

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
