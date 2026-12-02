"""Audient EVO 8 firmware image handling: decode, decompress, checksum, patch.

Works only on images you supply. No Audient code is included in this project.
Format notes are in docs/how-it-works.md.
"""
import hashlib
import struct
import zlib

STOCK_V147_SHA256 = "7c0e5ceca86dfa6bb279918a61ad04f66b77ca9dbcf95fe8725af2e059acdd3f"
SPLIT_V147_SHA256 = "8f517741c549d21caa3cc057d7ec93915b183ffdb0d5ac08b3d75a5cda432e02"
IMAGE_SIZE = 73472
TAG = 0x0FF51DE

# v1.4.7 layout (offsets in the decoded image)
STREAM_START, STREAM_END = 0x7D6, 0x11D7C   # compressed application payload
# Power-up routing: four "ldc r2, <index>" instructions in the unpacked payload,
# index = mix * 10 + input. Mixes 0..3 feed outputs 1..4.
# Inputs 0..3 are the analog inputs, 4..9 are USB playback 1..6.
ROUTING_SITES = (0xD0BA, 0xD0CE, 0xD0E2, 0xD0F6)

# Verified edits to the v1.4.7 compressed stream (offsets inside the stream).
# 1) Out3 <- USB 3: ldc r2,0x18 -> ldc r2,0x1a (one copy token re-encoded as a shorter copy plus a literal)
# 2) Out4 <- USB 4: ldc r2,0x23 -> ldc r2,0x25 (literal byte)
# 3) two copy tokens merged into one with identical output, so the stream keeps its length
EDITS = (
    (38403, bytes.fromhex("9e3a"), bytes.fromhex("9e2a9a")),
    (38411, bytes.fromhex("a3"), bytes.fromhex("a5")),
    (69216, bytes.fromhex("9ef19ea1"), bytes.fromhex("bbe000")),
)

MARKERS = (0x9E, 0xDF, 0xBB)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def nibswap(data):
    """Flash stores every byte with its nibbles swapped (quad-SPI layout). The swap is its own inverse."""
    return bytes(((c & 0x0F) << 4) | (c >> 4) for c in data)


def decompress(src):
    """Payload LZ codec, as implemented by the decompressor at the end of the image.

    Marker byte M, then b. If b == 0 the output is the literal byte M. Otherwise:
      M=0x9E: length (b>>4)+3, distance (b&15)*2
      M=0xDF: length (b>>6)+3, distance ((b&63)+15)*2
      M=0xBB: one more byte b2; length (b>>3)+3, distance ((((b&7)<<8)|b2)+15)*2
    """
    out = bytearray()
    i = 0
    while i < len(src):
        c = src[i]
        i += 1
        if c not in MARKERS:
            out.append(c)
            continue
        b = src[i]
        i += 1
        if b == 0:
            out.append(c)
            continue
        if c == 0x9E:
            length, dist = (b >> 4) + 3, (b & 15) * 2
        elif c == 0xDF:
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


def check_image(raw):
    """Return (decoded, problems) for a raw flash image."""
    if len(raw) != IMAGE_SIZE:
        return None, [f"size {len(raw)} is not {IMAGE_SIZE}"]
    dec = nibswap(raw)
    problems = []
    if struct.unpack_from("<I", dec, 0)[0] != TAG:
        problems.append("not an XMOS boot image")
    elif checksums(dec) != struct.unpack_from("<II", dec, 4):
        problems.append("checksum mismatch")
    return dec, problems


def routing(raw):
    """Return the four power-up crosspoints as text, e.g. 'Out3 <- USB 3'."""
    dec, problems = check_image(raw)
    if problems:
        raise ValueError("; ".join(problems))
    ram = decompress(dec[STREAM_START:STREAM_END])
    lines = []
    for site in ROUTING_SITES:
        lo, hi = ram[site], ram[site + 1]
        if hi == 0x68:                      # ldc r2, u6
            index = lo & 0x3F
        elif (lo, hi) == (0x98, 0xA7):      # mkmsk r2, 4 (= 15)
            index = 15
        else:
            raise ValueError("unexpected code at a routing site (not v1.4.7?)")
        mix, inp = divmod(index, 10)
        source = f"USB {inp - 3}" if inp >= 4 else f"Input {inp + 1}"
        lines.append(f"Out{mix + 1} <- {source}")
    return lines


def make_split(stock_raw):
    """Apply the split-output patch to the exact stock v1.4.7 image and verify the result."""
    if sha256(stock_raw) != STOCK_V147_SHA256:
        raise ValueError("input is not Audient's stock EVO 8 v1.4.7 image (SHA-256 mismatch)")
    dec = bytearray(nibswap(stock_raw))
    stream = bytes(dec[STREAM_START:STREAM_END])
    new, pos = bytearray(), 0
    for offset, old, rep in EDITS:
        if stream[offset:offset + len(old)] != old:
            raise ValueError("unexpected stream content")
        new += stream[pos:offset] + rep
        pos = offset + len(old)
    new += stream[pos:]
    if len(new) != len(stream):
        raise ValueError("stream length changed")
    before, after = decompress(stream), decompress(bytes(new))
    changed = [i for i in range(len(before)) if before[i] != after[i]]
    if len(before) != len(after) or changed != [0xD0E2, 0xD0F6]:
        raise ValueError("patched code differs in unexpected places")
    dec[STREAM_START:STREAM_END] = new
    struct.pack_into("<II", dec, 4, *checksums(bytes(dec)))
    out = nibswap(bytes(dec))
    if sha256(out) != SPLIT_V147_SHA256:
        raise ValueError("result does not match the tested split image")
    return out
