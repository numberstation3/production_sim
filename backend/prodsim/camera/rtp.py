"""JPEG pictures in RTP packets, RFC 2435."""

from __future__ import annotations

import secrets
import struct

TYPE = 26  # payload type of JPEG
CLOCK = 90_000  # steps of the time stamps in a second
LARGEST = 2040  # the size of a picture is given in blocks of 8 pixels, in one byte each
PART = 1400  # bytes of the picture in a packet

_RTP = struct.Struct(">BBHII")


def split(jpeg: bytes) -> tuple[int, int, bytes, bytes]:
    """Width, height, quantization tables and coded data of a JPEG file."""
    tables: dict[int, bytes] = {}
    width = height = 0
    at = 2
    while True:
        marker, length = jpeg[at + 1], int.from_bytes(jpeg[at + 2 : at + 4])
        body = jpeg[at + 4 : at + 2 + length]
        at += 2 + length
        if marker == 0xDB:
            for k in range(0, len(body), 65):
                tables[body[k]] = body[k + 1 : k + 65]
        elif marker == 0xC0:
            height, width = struct.unpack_from(">HH", body, 1)
        elif marker == 0xDA:
            return width, height, tables[0] + tables[1], jpeg[at:]


class Packer:
    """Numbers the packets of one viewer."""

    def __init__(self) -> None:
        self.source = secrets.randbits(32)
        self.number = secrets.randbits(16)

    def pack(self, jpeg: bytes, t: float) -> list[bytes]:
        """Packets of a picture. The JPEG must have three colours, 4:2:0, and the usual Huffman tables."""
        width, height, tables, data = split(jpeg)
        # larger pictures have the size 0, the receiver has to know it from the SDP
        size = bytes([width // 8, height // 8]) if max(width, height) <= LARGEST else b"\0\0"
        stamp = int(t * CLOCK) % 2**32
        packets = []
        for at in range(0, len(data), PART):
            last = at + PART >= len(data)
            head = _RTP.pack(0x80, TYPE | last << 7, self.number, stamp, self.source)
            head += at.to_bytes(4) + b"\x01\xff" + size  # type 1 = 4:2:0, Q 255 = tables in each picture
            if at == 0:
                head += struct.pack(">HH", 0, len(tables)) + tables
            packets.append(head + data[at : at + PART])
            self.number = (self.number + 1) % 2**16
        return packets
