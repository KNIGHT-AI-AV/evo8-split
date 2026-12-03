"""Audient EVO 8 firmware image handling: decode, decompress, checksum, patch.

Works only on images you supply. No Audient code is included in this project.
Format notes are in docs/how-it-works.md.
"""
import hashlib
import struct
import zlib

IMAGE_SIZE = 73472
TAG = 0x0FF51DE
IMG_MAGIC = b"AUDIENT_FIRMWARE"   # 40-byte wrapper on Audient's .img downloads

# Per-version data. Each version is locked to Audient's stock image by SHA-256, and the patch
# must reproduce the listed split image exactly.
#   markers: copy-token marker bytes (short, mid, long); the compressor picks them per build
#   stream:  compressed payload bounds in the decoded image
#   sites:   the four "ldc r2, <index>" routing instructions in the unpacked payload
#   edits:   (stream offset, old bytes, new bytes); the stream keeps its exact length
VERSIONS = {
    "1.4.7": dict(
        tested=True, status="tested",
        stock="7c0e5ceca86dfa6bb279918a61ad04f66b77ca9dbcf95fe8725af2e059acdd3f",
        split="8f517741c549d21caa3cc057d7ec93915b183ffdb0d5ac08b3d75a5cda432e02",
        markers=(0x9E, 0xDF, 0xBB), stream=(0x7D6, 0x11D7C), sites=(0xD0BA, 0xD0CE, 0xD0E2, 0xD0F6),
        edits=((38403, "9e3a", "9e2a9a"), (38411, "a3", "a5"), (69216, "9ef19ea1", "bbe000")),
    ),
    "1.4.10": dict(
        tested=False, status="untested",
        stock="7194be9a5ebb626a8eab7ae53e13c3d7a929b35247ff9ec64c37a9920c14498f",
        split="b91ea4e543a60ce0c2f75686b68f780c22cf02e90f7bef0276ebc526020e3857",
        markers=(0xBB, 0x9E, 0xA9), stream=(0x7D6, 0x11D96), sites=(0xD0D2, 0xD0E6, 0xD0FA, 0xD10E),
        edits=((38436, "bb3a", "bb2a9a"), (38444, "a3", "a5"), (43345, "bbf1bb91", "a9d800")),
    ),
    "1.4.12": dict(
        tested=False, status="user-reported",
        stock="53f4765e96746560f7c0ee7fa0fc417bd80e4fa1f4110aa52481139c702dbcbe",
        split="1e2660d9f68dd38c441f765bdae1e214c7d69607a1a51d8bc5f89e997e93bcfe",
        markers=(0xDF, 0x9E, 0xA9), stream=(0x7D6, 0x11D86), sites=(0xD0CA, 0xD0DE, 0xD0F2, 0xD106),
        edits=((38407, "df3a", "df2a9a"), (38415, "a3", "a5"), (69227, "dff1dfa1", "a9e000")),
    ),
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def unwrap(data):
    """Accept a raw image or Audient's .img download (strip the 40-byte wrapper)."""
    if data[:16] == IMG_MAGIC:
        offset, size = struct.unpack_from("<II", data, 0x20)
        return data[offset:offset + size]
    return data


def identify(raw):
    """Return (version, kind) with kind 'stock' or 'split', or (None, None)."""
    h = sha256(raw)
    for version, v in VERSIONS.items():
        if h == v["stock"]:
            return version, "stock"
        if h == v["split"]:
            return version, "split"
    return None, None


def nibswap(data):
    """Flash stores every byte with its nibbles swapped (quad-SPI layout). The swap is its own inverse."""
    return bytes(((c & 0x0F) << 4) | (c >> 4) for c in data)


def decompress(src, markers):
    """Payload LZ codec, as implemented by the decompressor at the end of the image.

    Marker byte M, then b. If b == 0 the output is the literal byte M. Otherwise:
      short marker: length (b>>4)+3, distance (b&15)*2
      mid marker:   length (b>>6)+3, distance ((b&63)+15)*2
      long marker:  one more byte b2; length (b>>3)+3, distance ((((b&7)<<8)|b2)+15)*2
    """
    short, mid, _long = markers
    out = bytearray()
    i = 0
    while i < len(src):
        c = src[i]
        i += 1
        if c not in markers:
            out.append(c)
            continue
        b = src[i]
        i += 1
        if b == 0:
            out.append(c)
            continue
        if c == short:
            length, dist = (b >> 4) + 3, (b & 15) * 2
        elif c == mid:
            length, dist = (b >> 6) + 3, ((b & 63) + 15) * 2
        else:
            b2 = src[i]
            i += 1
            length, dist = (b >> 3) + 3, ((((b & 7) << 8) | b2) + 15) * 2
        if dist == 0 or dist > len(out):
            raise ValueError("corrupt stream")
        for _ in range(length):
            out.append(out[-dist])
    return bytes(out)


def checksums(decoded):
    """XMOS boot image CRCs: word 1 covers the first page, word 2 the whole image.
    Standard CRC-32 of 4 zero bytes followed by the image from offset 0x0C."""
    size = struct.unpack_from("<I", decoded, 0x18)[0]  # header word 6, image length
    word1 = zlib.crc32(b"\0" * 4 + decoded[0x0C:0x100])
    word2 = zlib.crc32(b"\0" * 4 + decoded[0x0C:size])
    return word1, word2


def unpack(raw, version):
    v = VERSIONS[version]
    dec = nibswap(raw)
    if struct.unpack_from("<I", dec, 0)[0] != TAG or checksums(dec) != struct.unpack_from("<II", dec, 4):
        raise ValueError("bad image header or checksum")
    start, end = v["stream"]
    return dec, decompress(dec[start:end], v["markers"])


def routing(raw):
    """Return (version, kind, lines) where lines are the four power-up crosspoints in plain words,
    e.g. 'Output 3 plays USB 3'. Plain words so screen readers read them cleanly."""
    version, kind = identify(raw)
    if version is None:
        raise ValueError("unknown image: not a supported stock or split build")
    _, ram = unpack(raw, version)
    lines = []
    for site in VERSIONS[version]["sites"]:
        lo, hi = ram[site], ram[site + 1]
        if hi == 0x68:                      # ldc r2, u6
            index = lo & 0x3F
        elif (lo, hi) == (0x98, 0xA7):      # mkmsk r2, 4 (= 15)
            index = 15
        else:
            raise ValueError("unexpected code at a routing site")
        mix, inp = divmod(index, 10)
        source = f"USB {inp - 3}" if inp >= 4 else f"input {inp + 1}"
        lines.append(f"Output {mix + 1} plays {source}")
    return version, kind, lines


def make_split(stock_raw):
    """Apply the split-output patch to an exact stock image. Returns (version, image)."""
    version, kind = identify(stock_raw)
    if kind != "stock":
        raise ValueError("input is not a supported Audient stock image (SHA-256 mismatch)")
    v = VERSIONS[version]
    dec, before = unpack(stock_raw, version)
    dec = bytearray(dec)
    start, end = v["stream"]
    stream = bytes(dec[start:end])
    new, pos = bytearray(), 0
    for offset, old, rep in v["edits"]:
        old, rep = bytes.fromhex(old), bytes.fromhex(rep)
        if stream[offset:offset + len(old)] != old:
            raise ValueError("unexpected stream content")
        new += stream[pos:offset] + rep
        pos = offset + len(old)
    new += stream[pos:]
    if len(new) != len(stream):
        raise ValueError("stream length changed")
    after = decompress(bytes(new), v["markers"])
    changed = [i for i in range(len(before)) if before[i] != after[i]]
    if len(before) != len(after) or changed != [v["sites"][2], v["sites"][3]]:
        raise ValueError("patched code differs in unexpected places")
    dec[start:end] = new
    struct.pack_into("<II", dec, 4, *checksums(bytes(dec)))
    out = nibswap(bytes(dec))
    if sha256(out) != v["split"]:
        raise ValueError("result does not match the expected split image")
    return version, out
