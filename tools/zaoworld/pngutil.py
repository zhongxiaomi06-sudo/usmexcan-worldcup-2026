"""纯标准库 PNG 写入器（RGBA8，无滤波）。

只供 build_pitch.py 画 MatCoverTex 用，不引入 Pillow 依赖。
"""

from __future__ import annotations

import binascii
import struct
import zlib
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _chunk(tag: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + tag
        + payload
        + struct.pack(">I", binascii.crc32(tag + payload) & 0xFFFFFFFF)
    )


def encode_png(width: int, height: int, rgba: bytes | bytearray) -> bytes:
    """把 RGBA 像素缓冲（行优先，每像素 4 字节）编码为 PNG。"""
    if len(rgba) != width * height * 4:
        raise ValueError(f"像素缓冲 {len(rgba)} 与 {width}x{height} 不匹配")
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)  # 8bit RGBA
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # filter: None
        raw += rgba[y * stride : (y + 1) * stride]
    return PNG_MAGIC + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw))) + _chunk(b"IEND", b"")


def write_png(path: str | Path, width: int, height: int, rgba: bytes | bytearray) -> None:
    Path(path).write_bytes(encode_png(width, height, rgba))
