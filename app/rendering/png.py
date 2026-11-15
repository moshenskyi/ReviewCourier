import struct
import zlib

CARD_WIDTH = 1200
MAX_CARD_HEIGHT = 2400
MAX_PNG_BYTES = 10 * 1024 * 1024


def valid_card_png(image: bytes) -> bool:
    """Validate the bounded, 8-bit RGB/RGBA PNG format emitted by Chromium."""
    if not image.startswith(b"\x89PNG\r\n\x1a\n") or len(image) > MAX_PNG_BYTES:
        return False
    offset = 8
    compressed = bytearray()
    width = height = channels = 0
    while offset + 12 <= len(image):
        size = int.from_bytes(image[offset : offset + 4])
        kind = image[offset + 4 : offset + 8]
        end = offset + 8 + size
        if end + 4 > len(image):
            return False
        data = image[offset + 8 : end]
        if zlib.crc32(kind + data) != int.from_bytes(image[end : end + 4]):
            return False
        if offset == 8:
            if kind != b"IHDR" or size != 13:
                return False
            width, height, depth, color, compression, filtering, interlace = struct.unpack(
                ">IIBBBBB", data
            )
            if (
                width != CARD_WIDTH
                or not 300 <= height <= MAX_CARD_HEIGHT
                or depth != 8
                or color not in (2, 6)
                or (compression, filtering, interlace) != (0, 0, 0)
            ):
                return False
            channels = 3 if color == 2 else 4
        elif kind == b"IHDR":
            return False
        elif kind == b"IDAT":
            compressed.extend(data)
        elif kind == b"IEND":
            if size or end + 4 != len(image) or not compressed:
                return False
            row_size = width * channels + 1
            try:
                decoder = zlib.decompressobj()
                pixels = decoder.decompress(compressed, height * row_size + 1)
            except zlib.error:
                return False
            return (
                decoder.eof
                and not decoder.unused_data
                and len(pixels) == height * row_size
                and all(pixels[row] <= 4 for row in range(0, len(pixels), row_size))
            )
        offset = end + 4
    return False
