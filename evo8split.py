"""EVO 8 Split: boot the Audient EVO 8 with outputs 3-4 fed by USB 3-4.

  python evo8split.py read backup.bin                       save the firmware that is on your EVO 8
  python evo8split.py patch backup.bin split.bin            build the split image from your stock backup
  python evo8split.py show FILE                             print the power-up routing inside an image
  python evo8split.py flash FILE --backup backup.bin --yes  write an image (split or stock) to the EVO 8
"""
import argparse
import sys

import evo8fw

NOTES = {
    "untested": "UNTESTED ON HARDWARE: the patch for this version has only been checked offline "
                "(2-byte change, checksums). Nobody has reported flashing it on a real EVO 8 yet.",
    "user-reported": "NOT TESTED BY THE AUTHOR: one user reports this version working on a real EVO 8. "
                     "It has been checked offline (2-byte change, checksums).",
}


def describe(raw, label):
    version, kind, lines = evo8fw.routing(raw)
    name = "Audient stock" if kind == "stock" else "EVO 8 Split"
    print(f"{label}: {name} v{version}  (SHA-256 {evo8fw.sha256(raw)})")
    for line in lines:
        print("   ", line)
    note = NOTES.get(evo8fw.VERSIONS[version]["status"])
    if note:
        print("   ", note)
    return version, kind


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("read").add_argument("out")
    pa = sub.add_parser("patch")
    pa.add_argument("stock")
    pa.add_argument("out")
    sub.add_parser("show").add_argument("file")
    fl = sub.add_parser("flash")
    fl.add_argument("file")
    fl.add_argument("--backup", required=True, help="the stock image you saved with `read`")
    fl.add_argument("--untested-ok", action="store_true", help="allow a version the author has not tested on hardware")
    fl.add_argument("--yes", action="store_true", help="really write the image")
    a = p.parse_args()

    if a.cmd == "show":
        describe(evo8fw.unwrap(open(a.file, "rb").read()), a.file)

    elif a.cmd == "patch":
        version, out = evo8fw.make_split(evo8fw.unwrap(open(a.stock, "rb").read()))
        open(a.out, "wb").write(out)
        describe(out, a.out)

    elif a.cmd == "read":
        import tusbaudio
        api = tusbaudio.Api()
        rev = tusbaudio.find_evo8(api)
        print(f"EVO 8 found (reports firmware {rev >> 8}.{(rev >> 4) & 15}.{rev & 15})")
        data = tusbaudio.read_firmware(api)
        open(a.out, "wb").write(data)
        print(f"saved {len(data)} bytes to {a.out}")
        if evo8fw.identify(data)[0]:
            describe(data, a.out)
        else:
            print(f"SHA-256 {evo8fw.sha256(data)}")
            print("This is not a supported stock or split build. Do not flash.")

    elif a.cmd == "flash":
        data = evo8fw.unwrap(open(a.file, "rb").read())
        version, kind = evo8fw.identify(data)
        if version is None:
            sys.exit("Refusing: the file is not a supported stock or split image.")
        backup = evo8fw.unwrap(open(a.backup, "rb").read())
        if evo8fw.identify(backup) != (version, "stock"):
            sys.exit(f"Refusing: --backup must be the stock v{version} image you saved with `read`.")
        describe(data, a.file)
        if not evo8fw.VERSIONS[version]["tested"] and not a.untested_ok:
            sys.exit("Refusing: add --untested-ok to flash a version the author has not tested on hardware.")
        if not a.yes:
            sys.exit("Add --yes to write this image. Close the EVO app first and keep the USB cable in.")
        import tusbaudio
        api = tusbaudio.Api()
        tusbaudio.find_evo8(api)
        current = tusbaudio.read_firmware(api)
        if current != backup and evo8fw.identify(current) != (version, "split"):
            sys.exit(f"Refusing: the EVO 8 does not hold stock or split v{version} right now "
                     f"(SHA-256 {evo8fw.sha256(current)}).")
        tusbaudio.write_firmware(api, data)
        if tusbaudio.read_firmware(api) != data:
            sys.exit("Read-back does not match. Flash your backup image again.")
        print("Done, read-back matches. Unplug the EVO 8, then plug it into your phone or computer.")


if __name__ == "__main__":
    main()
