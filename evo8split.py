"""EVO 8 Split: boot the Audient EVO 8 with outputs 3-4 fed by USB 3-4.

Run it with no arguments (or double-click EVO8Split.exe) for the guided mode.

Commands for scripting:
  evo8split read [FILE]                          save the firmware that is on your EVO 8 (never overwrites)
  evo8split patch BACKUP OUT                     build the split image from your stock backup
  evo8split show FILE                            say what an image does at power-up
  evo8split download VERSION                     get Audient's stock firmware (1.4.7, 1.4.10 or 1.4.12), checked
  evo8split flash FILE --backup BACKUP --yes     write an image (split or stock) to the EVO 8
"""
import argparse
import datetime
import hashlib
import os
import sys

import evo8fw

NOTES = {
    "untested": "Not tested on hardware: the patch for this version has only been checked offline. "
                "Nobody has reported flashing it on a real EVO 8 yet.",
    "user-reported": "Not tested by the author: one user reports this version working on a real EVO 8. "
                     "It has also been checked offline.",
}
BACKUP_DIR = os.path.join(os.path.expanduser("~"), "Documents", "EVO8 Split")
DEBUG = False


class Stop(Exception):
    """Stop the run with a plain message (not an error in the program)."""


def say(*lines):
    for line in lines:
        print(line, flush=True)


def rev_text(rev):
    return f"{rev >> 8}.{(rev >> 4) & 15}.{rev & 15}"


def describe(raw, label=None):
    """Say, in plain words, what an image is and what it does at power-up."""
    version, kind, lines = evo8fw.routing(raw)
    name = "Audient's stock firmware" if kind == "stock" else "EVO 8 Split firmware"
    say(f"{label + ': ' if label else ''}{name}, version {version}.")
    for line in lines:
        say(f"  {line}.")
    note = NOTES.get(evo8fw.VERSIONS[version]["status"])
    if note:
        say(f"  {note}")
    return version, kind


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def load(path):
    try:
        return evo8fw.unwrap(read_bytes(path))
    except FileNotFoundError:
        raise Stop(f"Can't find the file {path}.")


def save_backup(data, path=None):
    """Save firmware read from the unit without ever overwriting a file. Returns the path.
    Default: Documents\\EVO8 Split, named by version and kind. An identical earlier backup is reused."""
    if path:
        if os.path.exists(path):
            raise Stop(f"{path} already exists. Choose a new file name so your earlier backup is kept.")
        with open(path, "xb") as f:
            f.write(data)
        return path
    os.makedirs(BACKUP_DIR, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    for name in sorted(os.listdir(BACKUP_DIR)):
        full = os.path.join(BACKUP_DIR, name)
        if name.endswith(".bin") and os.path.isfile(full) and evo8fw.sha256(read_bytes(full)) == digest:
            return full
    version, kind = evo8fw.identify(data)
    tag = f"v{version}-{kind}" if version else f"unknown-{digest[:8]}"
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    full = os.path.join(BACKUP_DIR, f"EVO8-backup-{tag}-{stamp}.bin")
    with open(full, "xb") as f:
        f.write(data)
    return full


def find_stock_backup(version):
    """A saved stock backup for this version in the backup folder, or None."""
    if not os.path.isdir(BACKUP_DIR):
        return None
    for name in sorted(os.listdir(BACKUP_DIR), reverse=True):
        full = os.path.join(BACKUP_DIR, name)
        if name.endswith(".bin") and evo8fw.identify(read_bytes(full)) == (version, "stock"):
            return full
    return None


CATALOG = "https://update.audient.com/products.json"


def _get(url):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "evo8-split"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def download_stock(version, fetch=None):
    """Download Audient's own stock firmware for `version` from Audient's update site, check it against the
    known SHA-256, and save it in the backup folder. Returns the path."""
    import json
    if version not in evo8fw.VERSIONS:
        raise Stop(f"Version {version} is not supported. Supported: {', '.join(evo8fw.VERSIONS)}.")
    fetch = fetch or _get
    try:
        catalog = json.loads(fetch(CATALOG))
        product = next(p for p in catalog["products"] if p.get("slug") == "evo8")
        url = next(r["binary"]["url"] for c in product["components"] for r in c["releases"]
                   if r.get("version") == f"v{version}")
        data = evo8fw.unwrap(fetch(url))
    except StopIteration:
        raise Stop(f"Audient's update site does not list version {version} for the EVO 8 any more.")
    except (OSError, ValueError, KeyError, TypeError):
        raise Stop("Could not download from Audient's update site. Check the internet connection and try again.")
    if evo8fw.identify(data) != (version, "stock"):
        raise Stop("The file from Audient's update site is not the expected stock firmware, so it was not used.")
    return save_backup(data)


def check_evo_app(tusbaudio, interactive):
    if not tusbaudio.evo_app_running():
        return
    if not interactive:
        raise Stop("The EVO app is open. Close it (including from the system tray) and run this again.")
    answer = input("The EVO app is open and can block the firmware update. Close it now? Type Y and press Enter: ")
    if answer.strip().lower() not in ("y", "yes"):
        raise Stop("Close the EVO app, then run EVO 8 Split again.")
    if not tusbaudio.close_evo_app():
        raise Stop("The EVO app did not close. Close it from the system tray, then run EVO 8 Split again.")
    say("The EVO app is closed.")


def write_and_verify(tusbaudio, api, image):
    say("Writing the firmware. This takes about 20 seconds. Keep the USB cable in.")
    tusbaudio.write_firmware(api, image)
    say("Checking what the EVO 8 now holds.")
    if tusbaudio.read_firmware(api) != image:
        raise Stop("The EVO 8 did not keep the new firmware. Run EVO 8 Split again. Your backup is safe.")


def guided():
    import tusbaudio
    say("EVO 8 Split",
        "This makes your EVO 8 start up with outputs 3 and 4 playing USB 3 and 4, separate from outputs 1 and 2, "
        "so it works with an iPhone or iPad and no computer.",
        "It saves a backup of your current firmware first, asks before changing anything, and checks the result.",
        "Writing firmware has a small risk. Use it at your own risk.", "")
    say("Step 1 of 4: finding your EVO 8.")
    api = tusbaudio.Api()
    check_evo_app(tusbaudio, interactive=True)
    rev = tusbaudio.find_evo8(api)
    say(f"EVO 8 found, firmware {rev_text(rev)}.", "", "Step 2 of 4: reading its firmware. This takes about 15 seconds.")
    current = tusbaudio.read_firmware(api)
    version, kind = evo8fw.identify(current)
    if version is None:
        path = save_backup(current)
        raise Stop(f"Your EVO 8 runs firmware {rev_text(rev)}, which this tool does not support. Nothing was changed, "
                   f"and a copy is saved at {path}. Next step: update the EVO 8 to 1.4.7 or 1.4.12 with Audient's "
                   "own tools (the EVO app, or Audient's firmware updater), close them, then run EVO 8 Split again. "
                   "1.4.7 is tested on hardware, and one user reports 1.4.12 working.")
    say("")
    describe(current, "Your EVO 8 has")
    if kind == "split":
        backup = find_stock_backup(version)
        say("", "Your EVO 8 already has the split. Nothing needs to change.")
        where = (f"from your backup at {backup}" if backup else
                 f"by downloading Audient's stock version {version} from Audient's update site")
        answer = input(f"To put Audient's stock firmware back {where}, type RESTORE and press Enter. "
                       "To leave it as it is, just press Enter: ")
        if answer.strip().upper() != "RESTORE":
            say("Left as it is.")
            return
        if not backup:
            say("Downloading and checking Audient's stock firmware.")
            backup = download_stock(version)
            say(f"Saved at {backup}.")
        write_and_verify(tusbaudio, api, read_bytes(backup))
        say("Done. Your EVO 8 has Audient's stock firmware again. Unplug it and plug it back in.")
        return
    path = save_backup(current)
    say("", f"Step 3 of 4: your backup is saved at {path}. Keep it; it is your way back to stock.")
    version, split = evo8fw.make_split(current)
    say("", "After the update:")
    describe(split)
    say("", "Step 4 of 4: write the new firmware.")
    word = "YES" if evo8fw.VERSIONS[version]["tested"] else "UNTESTED"
    if word == "UNTESTED":
        say(f"Version {version} has not been tested by the author on hardware.")
    answer = input(f"Type {word} and press Enter to write it. To stop, just press Enter: ")
    if answer.strip().upper() != word:
        say("Stopped. Nothing was changed.")
        return
    write_and_verify(tusbaudio, api, split)
    say("", "Done. The update is written and checked.",
        "Unplug the EVO 8, then plug it into your iPhone or iPad.",
        "Outputs 1 and 2 and headphone 1 play USB 1 and 2. Outputs 3 and 4 and headphone 2 play USB 3 and 4.",
        "To undo it later, run EVO 8 Split again with the EVO 8 plugged into this PC and choose RESTORE.")


def main():
    global DEBUG
    if len(sys.argv) == 1:
        try:
            guided()
        except KeyboardInterrupt:
            say("Stopped.")
        except Exception as e:
            report_error(e)
        finally:
            try:
                input("\nPress Enter to close.")
            except EOFError:
                pass
        return

    p = argparse.ArgumentParser(prog="evo8split", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--debug", action="store_true", help="show driver codes on errors")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("read").add_argument("out", nargs="?", help="file to save to (default: Documents\\EVO8 Split)")
    pa = sub.add_parser("patch")
    pa.add_argument("stock")
    pa.add_argument("out")
    sub.add_parser("show").add_argument("file")
    sub.add_parser("download").add_argument("version", help="1.4.7, 1.4.10 or 1.4.12")
    fl = sub.add_parser("flash")
    fl.add_argument("file")
    fl.add_argument("--backup", required=True, help="the stock image you saved with `read`")
    fl.add_argument("--untested-ok", action="store_true", help="allow a version the author has not tested on hardware")
    fl.add_argument("--yes", action="store_true", help="really write the image")
    a = p.parse_args()
    DEBUG = a.debug
    try:
        run(a)
    except Exception as e:
        report_error(e)
        sys.exit(1)


def run(a):
    if a.cmd == "show":
        describe(load(a.file), a.file)

    elif a.cmd == "download":
        version = a.version.lstrip("v")
        path = download_stock(version)
        say(f"Saved Audient's stock firmware {version} at {path}.")
        describe(read_bytes(path))

    elif a.cmd == "patch":
        version, out = evo8fw.make_split(load(a.stock))
        if os.path.exists(a.out):
            raise Stop(f"{a.out} already exists. Choose a new file name.")
        with open(a.out, "xb") as f:
            f.write(out)
        describe(out, a.out)

    elif a.cmd == "read":
        import tusbaudio
        api = tusbaudio.Api()
        check_evo_app(tusbaudio, interactive=False)
        tusbaudio.find_evo8(api)
        data = tusbaudio.read_firmware(api)
        path = save_backup(data, a.out)
        say(f"Saved to {path}.")
        if evo8fw.identify(data)[0]:
            describe(data)
        else:
            say("This firmware version is not supported. Do not flash. Supported: 1.4.7, 1.4.10 and 1.4.12.")

    elif a.cmd == "flash":
        data = load(a.file)
        version, kind = evo8fw.identify(data)
        if version is None:
            raise Stop("That file is not a supported stock or split image, so it will not be written.")
        backup = load(a.backup)
        if evo8fw.identify(backup) != (version, "stock"):
            raise Stop(f"The backup must be the stock version {version} firmware you saved with read.")
        describe(data, a.file)
        if not evo8fw.VERSIONS[version]["tested"] and not a.untested_ok:
            raise Stop("The author has not tested this version on hardware. Add --untested-ok to write it anyway.")
        if not a.yes:
            raise Stop("Add --yes to write this image. Close the EVO app first and keep the USB cable in.")
        import tusbaudio
        api = tusbaudio.Api()
        check_evo_app(tusbaudio, interactive=False)
        tusbaudio.find_evo8(api)
        current = tusbaudio.read_firmware(api)
        if current != backup and evo8fw.identify(current) != (version, "split"):
            raise Stop(f"The EVO 8 does not hold version {version} right now, so nothing was written.")
        write_and_verify(tusbaudio, api, data)
        say("Done. The update is written and checked. Unplug the EVO 8, then plug it into your phone or computer.")


def report_error(e):
    try:
        import tusbaudio
        evo_error = isinstance(e, tusbaudio.EvoError)
    except Exception:
        evo_error = False
    if isinstance(e, Stop) or evo_error:
        say(str(e))
        if DEBUG and getattr(e, "code", None) is not None:
            say(f"(driver code {e.code:#010x})")
    elif isinstance(e, ValueError):
        say(f"That file can't be used: {e}.")
    elif isinstance(e, KeyboardInterrupt):
        say("Stopped.")
    else:
        say("Something unexpected went wrong. Nothing more was written. Details for a bug report:", repr(e))


if __name__ == "__main__":
    main()
