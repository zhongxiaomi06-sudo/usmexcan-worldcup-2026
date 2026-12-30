"""HeightMap_*.data 地形高度图读写。

格式（已对真实项目验证，world-cup 场景 264196 字节）：
    257×257 个 little-endian float32，按行优先存储，无文件头。
    与 SplatMap 的 257×257 分辨率一致。

值域观测为 0.0 ~ 0.31（归一化高度，乘地形高度系数得米制高度）。
读写保持纯标准库，heights 用扁平 list[float]（行优先）。
"""

from __future__ import annotations

import math
import struct

DEFAULT_SIZE = 257


class HeightmapFormatError(ValueError):
    """HeightMap 数据不合法。"""


def detect_size(byte_len: int) -> int:
    """由字节数反推边长：byte_len 必须等于 4 * size * size。"""
    if byte_len <= 0 or byte_len % 4 != 0:
        raise HeightmapFormatError(f"字节数 {byte_len} 不是 float32 方阵")
    samples = byte_len // 4
    size = math.isqrt(samples)
    if size * size != samples:
        raise HeightmapFormatError(f"采样数 {samples} 不是完全平方")
    return size


def read_heightmap(data: bytes) -> tuple[int, list[float]]:
    """解析高度图，返回 (边长, 扁平高度列表[行优先])。"""
    size = detect_size(len(data))
    heights = list(struct.unpack(f"<{size * size}f", data))
    return size, heights


def write_heightmap(size: int, heights: list[float]) -> bytes:
    """把 (边长, 扁平高度列表) 写回二进制。"""
    if len(heights) != size * size:
        raise HeightmapFormatError(f"高度数 {len(heights)} 与边长 {size} 不匹配")
    return struct.pack(f"<{size * size}f", *heights)


def flat_heights(size: int = DEFAULT_SIZE, value: float = 0.0) -> list[float]:
    """生成平地高度列表。"""
    return [value] * (size * size)
