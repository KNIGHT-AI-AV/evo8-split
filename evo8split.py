"""EVO 8 Split: boot the Audient EVO 8 with outputs 3-4 fed by USB 3-4.

  python evo8split.py read stock.bin             save the firmware that is on your EVO 8
  python evo8split.py patch stock.bin split.bin  build the split image from stock v1.4.7
  python evo8split.py show FILE                  print the power-up routing inside an image
  python evo8split.py flash FILE --yes           write an image (split or stock) to the EVO 8
"""
import argparse
import sys

import evo8fw

KNOWN = {evo8fw.STOCK_V147_SHA256: "Audient stock v1.4.7", evo8fw.SPLIT_V147_SHA256: "EVO 8 Split (v1.4.7)"}


def show(path):
    raw = open(path, "rb").read()
    print(f"{path}: {KNOWN.get(evo8fw.sha256(raw), 'unknown build')}")
    for line in evo8fw.routing(raw):
        print("  ", line)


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
    fl.add_argument("--yes", action="store_true", help="really write the image")
    a = p.parse_args()

    if a.cmd == "show":
        show(a.file)

    elif a.cmd == "patch":
        out = evo8fw.make_split(open(a.stock, "rb").read())
        open(a.out, "wb").write(out)
        show(a.out)

    elif a.cmd == "read":
        import tusbaudio
        api = tusbaudio.Api()
        rev = tusbaudio.find_evo8(api)
        print(f"EVO 8 found (firmware {rev >> 8}.{(rev >> 4) & 15}.{rev & 15})")
        data = tusbaudio.read_firmware(api)
        open(a.out, "wb").write(data)
        print(f"saved {len(data)} bytes")
        if evo8fw.sha256(data) in KNOWN:
            show(a.out)
        else:
            print("This is not v1.4.7 (stock or split). The patch supports v1.4.7 only.")

    elif a.cmd == "flash":
        data = open(a.file, "rb").read()
        if evo8fw.sha256(data) not in KNOWN:
            sys.exit("Refusing: only Audient's stock v1.4.7 image or the tested split image can be flashed.")
        show(a.file)
        if not a.yes:
            sys.exit("Add --yes to write this image. Close the EVO app first and keep the USB cable in.")
        import tusbaudio
        api = tusbaudio.Api()
        tusbaudio.find_evo8(api)
        tusbaudio.write_firmware(api, data)
        if tusbaudio.read_firmware(api) != data:
            sys.exit("Read-back does not match. Flash your saved stock image again.")
        print("Done, read-back matches. Unplug the EVO 8, then plug it into your phone or computer.")


if __name__ == "__main__":
    main()
