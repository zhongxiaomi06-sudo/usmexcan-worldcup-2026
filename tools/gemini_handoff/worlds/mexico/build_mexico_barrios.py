"""Construct the streets, arcades, market, gardens and landings around Estadio del Sol."""

from collections import defaultdict
from functools import lru_cache
import argparse
import json
import math
from pathlib import Path
import random

import numpy as np
from PIL import Image, ImageDraw
from build_sol_terrace import glb, encode_image

CREAM = "e2ce9f"
TERRA = "a25442"
JADE = "236962"
BLUE = "315b79"
IRON = "413e3b"
WOOD = "866049"
GOLD = "dfab54"
TAU = math.tau


@lru_cache(maxsize=None)
def color(rgb):
    return tuple(
        round((int(rgb[i : i + 2], 16) / 255) ** 2.2 * 255) for i in (0, 2, 4)
    ) + (255,)


class Mesh:
    def __init__(self, name):
        self.name = name
        self.points, self.normals, self.colors, self.uv = [], [], [], []
        self.faces = defaultdict(list)

    def face(self, points, paint, mat="paint", uv=None):
        v = np.array(points, dtype=float)
        normal = np.cross(v[1] - v[0], v[2] - v[0])
        length = np.linalg.norm(normal)
        if length < 1e-7:
            return
        first = len(self.points)
        self.points.extend(v)
        self.normals.extend([normal / length] * len(v))
        self.colors.extend([color(paint)] * len(v))
        self.uv.extend(uv or [(0, 0)] * len(v))
        for i in range(1, len(v) - 1):
            self.faces[mat].extend((first, first + i, first + i + 1))

    def box(self, x, y, z, w, h, d, paint):
        a, b = x - w / 2, x + w / 2
        c, e = z - d / 2, z + d / 2
        t = y + h
        for q in [
            [(a, t, e), (b, t, e), (b, t, c), (a, t, c)],
            [(a, y, e), (b, y, e), (b, t, e), (a, t, e)],
            [(b, y, c), (a, y, c), (a, t, c), (b, t, c)],
            [(a, y, c), (a, y, e), (a, t, e), (a, t, c)],
            [(b, y, e), (b, y, c), (b, t, c), (b, t, e)],
        ]:
            self.face(q, paint)

    def rings(self, x, z, levels, sides, paints, angle=0):
        rings = []
        for y, rx, rz in levels:
            rings.append(
                [
                    (
                        x + rx * math.cos(angle + i * TAU / sides),
                        y,
                        z + rz * math.sin(angle + i * TAU / sides),
                    )
                    for i in range(sides)
                ]
            )
        for k, (lower, upper) in enumerate(zip(rings, rings[1:])):
            for i in range(sides):
                j = (i + 1) % sides
                self.face(
                    [lower[j], lower[i], upper[i], upper[j]], paints[k % len(paints)]
                )
        self.face(list(reversed(rings[-1])), paints[-1])

    def beam(self, start, end, width, paint):
        a, b = np.asarray(start), np.asarray(end)
        axis = b - a
        axis = axis / np.linalg.norm(axis)
        side = np.cross(axis, [0, 1, 0] if abs(axis[1]) < 0.95 else [1, 0, 0])
        side *= width / (2 * np.linalg.norm(side))
        other = np.cross(axis, side)
        ends = [
            [p + side + other, p - side + other, p - side - other, p + side - other]
            for p in (a, b)
        ]
        for i in range(4):
            self.face(
                [ends[0][i], ends[0][(i + 1) % 4], ends[1][(i + 1) % 4], ends[1][i]],
                paint,
            )

    def write(self, path):
        doc = {
            "asset": {"version": "2.0", "generator": "Barrios del Sol"},
            "scene": 0,
            "scenes": [{"nodes": [0]}],
            "nodes": [{"name": self.name, "mesh": 0}],
            "meshes": [{"primitives": []}],
            "accessors": [],
            "bufferViews": [],
            "materials": [],
        }
        raw = bytearray()

        def view(blob, target=0):
            raw.extend(bytes(-len(raw) % 4))
            v = {"buffer": 0, "byteOffset": len(raw), "byteLength": len(blob)}
            if target:
                v["target"] = target
            doc["bufferViews"].append(v)
            raw.extend(blob)
            return len(doc["bufferViews"]) - 1

        def acc(data, dtype, comp, shape, target):
            a = np.asarray(data, dtype=dtype)
            meta = {
                "bufferView": view(a.tobytes(), target),
                "componentType": comp,
                "count": len(a),
                "type": shape,
            }
            if data is self.points:
                meta.update(min=a.min(axis=0).tolist(), max=a.max(axis=0).tolist())
            if data is self.colors:
                meta["normalized"] = True
            doc["accessors"].append(meta)
            return len(doc["accessors"]) - 1

        attrs = {
            "POSITION": acc(self.points, "<f4", 5126, "VEC3", 34962),
            "NORMAL": acc(self.normals, "<f4", 5126, "VEC3", 34962),
            "COLOR_0": acc(self.colors, "u1", 5121, "VEC4", 34962),
            "TEXCOORD_0": acc(self.uv, "<f4", 5126, "VEC2", 34962),
        }
        for name, indices in self.faces.items():
            material = {
                "name": name,
                "doubleSided": True,
                "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.94},
            }
            if name != "paint":
                idx = len(doc.setdefault("images", []))
                doc["images"].append(
                    {
                        "bufferView": view(surface_texture(name)),
                        "mimeType": "image/jpeg",
                    }
                )
                doc.setdefault("textures", []).append({"source": idx})
                material["pbrMetallicRoughness"]["baseColorTexture"] = {"index": idx}
            index = len(doc["materials"])
            doc["materials"].append(material)
            wide = len(self.points) > 65535
            doc["meshes"][0]["primitives"].append(
                {
                    "material": index,
                    "attributes": attrs,
                    "indices": acc(
                        indices,
                        "<u4" if wide else "<u2",
                        5125 if wide else 5123,
                        "SCALAR",
                        34963,
                    ),
                }
            )
        path.write_bytes(glb(doc, bytes(raw)))


@lru_cache(maxsize=None)
def surface_texture(name):
    bases = {
        "adoquin": (146, 124, 103),
        "recinto": (89, 103, 102),
        "cantera": (186, 148, 111),
        "huerto": (109, 129, 83),
        "canal": (51, 126, 127),
        "tezontle": (154, 105, 87),
    }
    rng = random.Random(name)
    image = Image.new("RGB", (256, 256), tuple(max(0, c - 22) for c in bases[name]))
    p = ImageDraw.Draw(image)

    def tone(delta):
        return tuple(max(0, min(255, v + delta)) for v in bases[name])

    if name in ("huerto", "canal", "tezontle"):
        p.rectangle((0, 0, 256, 256), fill=tone(0))
        for _ in range(3700):
            x, y = rng.randrange(256), rng.randrange(256)
            length = rng.randrange(2, 17) if name == "canal" else rng.randrange(1, 5)
            p.line(
                (x, y, x + length, y + (1 if name != "canal" else 0)),
                fill=tone(rng.randrange(-16, 17)),
                width=1,
            )
    else:
        h, w = 32, 64
        for row in range(256 // h):
            for col in range(-1, 5):
                x = col * w + (row % 2) * w // 2
                y = row * h
                d = rng.randrange(-9, 10)
                p.rounded_rectangle(
                    (x + 1, y + 1, x + w - 1, y + h - 1),
                    radius=3,
                    fill=tone(d),
                    outline=tone(d - 7),
                )
                p.line((x + 4, y + 2, x + w - 4, y + 2), fill=tone(d + 5))
        for _ in range(3200):
            x, y = rng.randrange(256), rng.randrange(256)
            rgb = image.getpixel((x, y))
            d = rng.randrange(-8, 9)
            p.point((x, y), fill=tuple(v + d for v in rgb))
    return encode_image(image, "JPEG", quality=86)


def surface():
    m = Mesh("Calzadas patios y canales")
    size = 2
    for z in range(-128, 128, size):
        strips = []
        for x in range(-128, 128, size):
            u, v = x + 1, z + 1
            ax, az = abs(u), abs(v)
            if ax < 54 and az < 36:
                continue
            if abs(ax - 52) < 11 and abs(az - 68) < 11:
                continue
            outer = min(128 - ax, 128 - az)
            ring = max(ax - 66, az - 49)
            water = (
                (u > 91 and v > 84 and u + v > 192)
                or (u > 90 and v < -89 and u - v > 189)
                or (-27 < u < 28 and 89 < v < 110)
            )
            garden = (ax > 77 and az > 66) or (az > 86 and ax > 25) or outer < 6
            stone = (
                abs(ring - 5) < 3
                or abs(az - 77) < 3
                or abs(ax - 102) < 3
                or abs(outer - 8) < 2.8
                or ax < 5
                or az < 4
            )
            kind = (
                "canal"
                if water
                else (
                    "recinto"
                    if stone
                    else "tezontle"
                    if az > 82 and v < 0 and ax < 26
                    else "huerto"
                    if garden
                    else "cantera"
                    if ax > 72 and az < 35
                    else "adoquin"
                )
            )
            tint = "ffffff"
            if (
                not water
                and not stone
                and (
                    abs(ring - 9) < 1
                    or abs(ax - 105) < 1
                    or abs(az - 80) < 1
                    or abs(outer - 11) < 1
                )
            ):
                kind = "cantera"
                tint = "f1daab"
            if water and (x + z) % 22 == 0:
                tint = "e1f2ef"
            if strips and strips[-1][1] == x and strips[-1][2:] == [kind, tint]:
                strips[-1][1] = x + size
            else:
                strips.append([x, x + size, kind, tint])
        for first, last, kind, tint in strips:
            # Preserve metre-based UVs when joining adjacent stretches of identical paving.
            pts = [
                (-first, 0.087, z),
                (-last, 0.087, z),
                (-last, 0.087, z + size),
                (-first, 0.087, z + size),
            ]
            m.face(pts, tint, kind, [(p[0] / 4, p[2] / 4) for p in pts])
    return m


def agave(m, x, y, z, s):
    for i in range(13):
        a = i * 2.4
        r = (0.9 if i < 8 else 0.54) * s
        h = (0.64 if i < 8 else 0.94) * s
        dx, dz = math.cos(a), math.sin(a)
        side = 0.16 * s
        base = (x, y, z)
        l = (x + 0.33 * r * dx - side * dz, y + 0.20 * s, z + 0.33 * r * dz + side * dx)
        rgt = (
            x + 0.33 * r * dx + side * dz,
            y + 0.20 * s,
            z + 0.33 * r * dz - side * dx,
        )
        tip = (x + r * dx, y + h, z + r * dz)
        ridge = (x + 0.54 * r * dx, y + 0.25 * s, z + 0.54 * r * dz)
        for tri, c in [
            ([base, l, ridge], "628c79"),
            ([l, tip, ridge], "7fa591"),
            ([ridge, tip, rgt], "447761"),
            ([ridge, rgt, base], "416d60"),
        ]:
            m.face(tri, c)


def tree(m, x, z, s, flower=False):
    m.rings(
        x,
        z,
        [
            (0.15, 0.28 * s, 0.26 * s),
            (2.4 * s, 0.23 * s, 0.21 * s),
            (3.45 * s, 0.14 * s, 0.13 * s),
        ],
        8,
        [WOOD, "765642"],
    )
    pal = (
        ["789377", "557c67", "6c9177", "849c76"]
        if not flower
        else ["aa87ad", "876e96", "ae91b5", "9582a6"]
    )
    for i in range(6):
        a = i * 2.4
        r = (0.5 if i == 5 else 1.42) * s
        px = x + math.cos(a) * r
        pz = z + math.sin(a) * r
        y = (4.25 + ((i * 7) % 4) * 0.26 + (1 if i == 5 else 0)) * s
        m.beam((x, 2.4 * s, z), (px, y, pz), 0.24 * s, WOOD)
        m.rings(
            px,
            pz,
            [
                (y - 1.35 * s, 0.62 * s, 0.61 * s),
                (y - 0.55 * s, 1.42 * s, 1.36 * s),
                (y + 0.22 * s, 1.55 * s, 1.46 * s),
                (y + 0.91 * s, 0.87 * s, 0.95 * s),
                (y + 1.05 * s, 0.42 * s, 0.4 * s),
            ],
            7,
            [pal[(i + 1) % 4], pal[i % 4], pal[i % 4], pal[(i + 2) % 4]],
            a,
        )


def garden():
    m = Mesh("Jardin de jacarandas")
    m.box(0, 0.02, 0, 8, 0.24, 3.5, "ad8d72")
    m.box(0, 0.26, 0, 7.64, 0.09, 3.14, "876c56")
    tree(m, -1.2, 0.1, 1.22, True)
    for x, z, s in [(2, 0, 1.3), (3, 0.75, 0.77), (-3, -0.65, 0.8)]:
        agave(m, x, 0.35, z, s)
    for x in [-3.2, 2.5]:
        for i in range(6):
            a = i * 2.4
            px = x + 0.55 * math.cos(a)
            pz = -1 + 0.33 * math.sin(a)
            m.beam((px, 0.32, pz), (px, 0.68, pz), 0.04, JADE)
            m.rings(
                px,
                pz,
                [(0.59, 0.09, 0.09), (0.69, 0.18, 0.18), (0.78, 0.11, 0.11)],
                6,
                [TERRA, GOLD],
            )
    return m


def arch(m, x, y, z, r, paint):
    top = y + r + 0.3
    for i in range(12):
        a = math.pi * i / 12
        b = math.pi * (i + 1) / 12
        p = (x + r * math.cos(a), y + r * math.sin(a))
        q = (x + r * math.cos(b), y + r * math.sin(b))
        m.face(
            [(p[0], p[1], z), (p[0], top, z), (q[0], top, z), (q[0], q[1], z)], paint
        )
        rr = r + 0.17
        m.face(
            [
                (p[0], p[1], z + 0.025),
                (x + rr * math.cos(a), y + rr * math.sin(a), z + 0.025),
                (x + rr * math.cos(b), y + rr * math.sin(b), z + 0.025),
                (q[0], q[1], z + 0.025),
            ],
            CREAM if i % 2 else "d4b885",
        )
        m.face(
            [
                (p[0], p[1], z),
                (q[0], q[1], z),
                (q[0], q[1], z - 0.34),
                (p[0], p[1], z - 0.34),
            ],
            "bd986e",
        )


def arcade():
    m = Mesh("Portal de la Casona")
    m.box(0, 0.015, 0, 12.8, 0.17, 3.4, "bda78c")
    m.box(0, 3.88, -0.1, 12.8, 0.24, 3.5, TERRA)
    for x in (-6, -3, 0, 3, 6):
        m.box(x, 0.17, 1.29, 0.57, 0.37, 0.58, CREAM)
        m.box(x, 0.54, 1.29, 0.35, 1.64, 0.36, "ceac7c")
        m.box(x, 2.14, 1.29, 0.54, 0.19, 0.57, CREAM)
    for i, x in enumerate((-4.5, -1.5, 1.5, 4.5)):
        arch(m, x, 2.25, 1.46, 1.33, JADE)
        m.box(x, 3.91, 1.58, 3.04, 0.21, 0.2, CREAM)
        for j in range(8):
            k = x - 1.32 + j * 0.375
            m.face(
                [(k - 0.16, 3.80, 1.49), (k, 3.69, 1.49), (k + 0.16, 3.80, 1.49)], GOLD
            )
        if i % 2 == 0:
            m.box(x, 0.22, -0.67, 1.75, 0.54, 0.51, BLUE)
            agave(m, x, 0.75, -0.67, 0.7)
        else:
            for k in [-0.6, 0.6]:
                m.box(x + k, 0.18, -0.6, 0.12, 0.45, 0.4, IRON)
            m.box(x, 0.63, -0.6, 1.8, 0.12, 0.51, WOOD)
    # Clay pantiles form both eaves and the visible ridgeline at street level.
    for j in range(30):
        x = -6.35 + j * 0.43
        c = TERRA if j % 3 else "bb7350"
        m.beam((x, 4.1, -1.78), (x, 4.47, 0), 0.15, c)
        m.beam((x, 4.47, 0), (x, 4.1, 1.78), 0.15, c)
    for z in [-1.76, 1.76]:
        m.face(
            [(-6.55, 4.07, z), (6.55, 4.07, z), (6.55, 4.41, 0), (-6.55, 4.41, 0)],
            "a45c47",
        )
    return m


def mercado():
    m = Mesh("Puestos y frutas")
    rng = random.Random(19)
    for idx, x in enumerate((-3.0, 2.8)):
        c = [JADE, TERRA][idx]
        for dx in (-2.45, 2.45):
            for z in (-1.16, 1.16):
                m.box(x + dx, 0, z, 0.115, 3.05, 0.115, WOOD)
        for j in range(10):
            xx = x - 2.7 + j * 0.54
            paint = CREAM if j % 2 == 0 else c
            for z in (-1.57, 1.57):
                m.face(
                    [
                        (xx, 2.98, z),
                        (xx + 0.54, 2.98, z),
                        (xx + 0.54, 3.6, 0),
                        (xx, 3.6, 0),
                    ],
                    paint,
                )
            m.face(
                [
                    (xx, 3, 1.57),
                    (xx + 0.54, 3, 1.57),
                    (xx + 0.49, 2.72, 1.57),
                    (xx + 0.26, 2.65, 1.57),
                    (xx + 0.05, 2.72, 1.57),
                ],
                paint,
            )
        m.box(x, 0, 0.28, 4.53, 1.01, 1.36, "99724b")
        m.box(x, 1.01, 0.28, 4.72, 0.10, 1.52, CREAM)
        for j in range(4):
            xx = x - 1.68 + j * 1.12
            m.box(xx, 1.11, 0.28, 1.05, 0.18, 1.22, WOOD)
            for k in range(7):
                px = xx + rng.uniform(-0.36, 0.36)
                pz = 0.28 + rng.uniform(-0.42, 0.42)
                fruit = ["dd9145", "b75246", "8da94e", "b5a154"][(j + idx) % 4]
                m.rings(
                    px,
                    pz,
                    [(1.26, 0.12, 0.11), (1.38, 0.16, 0.15), (1.48, 0.10, 0.09)],
                    6,
                    [fruit],
                )
            for dz in [-0.62, 0.62]:
                m.box(xx, 1.23, 0.28 + dz, 1.12, 0.13, 0.055, "ce9f66")
    for k in range(12):
        x = -5.3 + k * 0.93
        y = 3.69 + 0.33 * (x / 5.4) ** 2
        m.beam((x - 0.46, y + 0.03, 0), (x + 0.47, y - 0.01, 0), 0.036, IRON)
        m.face(
            [
                (x - 0.31, y, 0),
                (x + 0.31, y, 0),
                (x + 0.27, y - 0.37, 0),
                (x, y - 0.55, 0),
                (x - 0.27, y - 0.37, 0),
            ],
            [GOLD, JADE, TERRA, BLUE][k % 4],
        )
    return m


def landing():
    m = Mesh("Embarcadero de flores")
    for j in range(29):
        m.box(
            -4.9 + j * 0.35,
            0.18,
            0,
            0.338,
            0.11,
            2.5,
            ["997457", "ab8667", "aa805b"][j % 3],
        )
    for x in (-4.86, 0, 4.86):
        for z in (-1.1, 1.1):
            m.rings(
                x,
                z,
                [(0, 0.13, 0.13), (1.18, 0.13, 0.13), (1.22, 0.16, 0.16)],
                8,
                [WOOD, CREAM],
            )
            m.rings(x, z, [(0.85, 0.14, 0.14), (0.96, 0.14, 0.14)], 8, [JADE])
    for x in (-4.86, 0):
        for dz in [-1.1]:
            m.beam((x, 0.96, dz), (x + 2.43, 0.65, dz), 0.055, CREAM)
            m.beam((x + 2.43, 0.65, dz), (x + 4.86, 0.96, dz), 0.055, CREAM)
    for x in [-4, 4]:
        m.rings(
            x,
            0.04,
            [
                (0.27, 0.24, 0.25),
                (0.40, 0.36, 0.36),
                (0.68, 0.40, 0.40),
                (0.79, 0.43, 0.43),
            ],
            10,
            [BLUE, JADE, CREAM],
        )
        agave(m, x, 0.79, 0, 0.66)
    for x in [-2, 2]:
        m.box(x, 0.27, -0.2, 0.18, 0.37, 0.75, IRON)
    m.box(0, 0.64, -0.2, 4.85, 0.12, 0.81, WOOD)
    m.box(0, 1.08, -0.61, 4.85, 0.29, 0.10, JADE)
    return m


def pavilion():
    m = Mesh("Quiosco de la alameda")
    m.rings(
        0,
        0,
        [(0, 4.4, 4.4), (0.22, 4.4, 4.4), (0.24, 3.95, 3.95), (0.55, 3.95, 3.95)],
        8,
        ["a78462", CREAM, BLUE],
        math.pi / 8,
    )
    for i in range(8):
        a = (i + 0.5) * TAU / 8
        x, z = 3.35 * math.cos(a), 3.35 * math.sin(a)
        m.rings(
            x,
            z,
            [
                (0.55, 0.25, 0.25),
                (0.84, 0.21, 0.21),
                (0.91, 0.125, 0.125),
                (3.95, 0.125, 0.125),
                (4.12, 0.24, 0.24),
            ],
            8,
            [CREAM, JADE, JADE, GOLD],
        )
        a2 = (i + 1.5) * TAU / 8
        nx, nz = 3.35 * math.cos(a2), 3.35 * math.sin(a2)
        if i % 2 == 0:
            for h in [0.84, 1.56]:
                m.beam((x, h, z), (nx, h, nz), 0.085, JADE)
            for k in range(1, 6):
                u = k / 6
                m.beam(
                    (x + (nx - x) * u, 0.83, z + (nz - z) * u),
                    (x + (nx - x) * u, 1.55, z + (nz - z) * u),
                    0.049,
                    IRON,
                )
        for k in range(4):
            u = (k + 0.5) / 4
            xx = x + (nx - x) * u
            zz = z + (nz - z) * u
            m.rings(
                xx,
                zz,
                [(3.72, 0.04, 0.04), (3.84, 0.09, 0.09), (4.12, 0.08, 0.08)],
                6,
                [GOLD, CREAM],
            )
    m.rings(
        0,
        0,
        [
            (4.12, 4.33, 4.33),
            (4.32, 4.43, 4.43),
            (4.40, 4.37, 4.37),
            (5.15, 3.1, 3.1),
            (5.85, 2.36, 2.36),
            (6.42, 1.78, 1.78),
            (6.68, 0.86, 0.86),
            (6.74, 0.56, 0.56),
        ],
        8,
        [BLUE, CREAM, JADE, "337a72", "438c80", "5c9c87", GOLD],
        math.pi / 8,
    )
    m.rings(
        0,
        0,
        [
            (6.73, 0.43, 0.43),
            (7.0, 0.43, 0.43),
            (7.25, 0.21, 0.21),
            (7.7, 0.045, 0.045),
        ],
        8,
        [GOLD, CREAM, GOLD],
    )
    return m


def alameda():
    m = Mesh("Alameda de cantera")
    m.box(0, 0, 0, 12, 0.23, 3.0, "b19c84")
    m.box(0, 0.23, 0, 11.7, 0.06, 2.66, "94816b")
    tree(m, -3.5, 0, 1.18)
    tree(m, 3.7, -0.08, 0.95)
    for x in (-0.73, 0.73):
        m.box(x, 0.29, 0.4, 0.14, 0.44, 0.54, IRON)
    for z in (0.15, 0.37, 0.59):
        m.box(0, 0.72, z, 2.16, 0.14, 0.18, WOOD)
    m.box(0, 1.03, -0.07, 2.16, 0.22, 0.10, JADE)
    agave(m, -1.83, 0.3, -0.3, 0.8)
    return m


def stela():
    m = Mesh("Patio del sol")
    m.box(0, 0.03, 0, 5.4, 0.24, 3.3, "a78165")
    m.box(0, 0.27, 0, 4.7, 0.26, 2.75, "c09672")
    m.box(0, 0.53, 0, 3.8, 0.28, 2.14, "a27e69")
    m.box(0, 0.81, 0, 2.48, 2.67, 1.10, "b86650")
    m.box(0, 1.02, 0.575, 2.15, 2.26, 0.08, "885c50")
    m.box(0, 3.48, 0, 3.05, 0.28, 1.46, CREAM)
    for i in range(18):
        a = i * TAU / 18
        dx, dy = math.cos(a), math.sin(a)
        m.face(
            [
                (0.56 * dx - 0.08 * dy, 2.17 + 0.56 * dy + 0.08 * dx, 0.626),
                (0.91 * dx, 2.17 + 0.91 * dy, 0.626),
                (0.56 * dx + 0.08 * dy, 2.17 + 0.56 * dy - 0.08 * dx, 0.626),
            ],
            GOLD,
        )
    for i in range(18):
        a = i * TAU / 18
        b = (i + 1) * TAU / 18
        m.face(
            [
                (0, 2.17, 0.627),
                (0.45 * math.cos(a), 2.17 + 0.45 * math.sin(a), 0.627),
                (0.45 * math.cos(b), 2.17 + 0.45 * math.sin(b), 0.627),
            ],
            "d8a65f",
        )
    for x in (-1.79, 1.79):
        agave(m, x, 0.56, 0, 0.72)
    return m


def valley():
    m = Mesh("Sierras y pueblos del valle")
    rng = random.Random(81)
    count = 144

    # Each ridge occupies its own ring. The lower silhouette in front leaves the high peaks visible.
    def crest(a, layer):
        peaks = [
            (0.47, 0.16, 35),
            (1.12, 0.27, 21),
            (2.68, 0.24, 28),
            (3.72, 0.20, 31),
            (5.32, 0.22, 33),
        ]
        height = 0
        for center, width, rise in peaks:
            delta = math.atan2(math.sin(a - center), math.cos(a - center))
            height += rise * math.exp(-0.5 * (delta / width) ** 2)
        return (
            height + 4 * math.sin(7 * a + layer) + 2.6 * math.sin(13 * a + 0.7 * layer)
        )

    layers = [
        (0, -0.27, 0, "72896d"),
        (155, -0.36, 0, "81936d"),
        (179, 2, 0.21, "78906f"),
        (201, 6, 0.39, "657f70"),
        (225, 2, 0.35, "749281"),
        (253, 14, 0.69, "758b88"),
        (275, 9, 0.54, "8a9e9a"),
        (296, 19, 1.2, "8a9b9b"),
    ]
    rings = []
    for k, (radius, h, strength, c) in enumerate(layers):
        row = []
        for i in range(count):
            a = TAU * i / count
            cos, sin = math.cos(a), math.sin(a)
            r = (
                127.96 / max(abs(cos), abs(sin))
                if k == 0
                else max(
                    radius + 3 * math.sin(5 * a + k),
                    128 / max(abs(cos), abs(sin)) + k * 0.2,
                )
            )
            row.append((r * cos, h + strength * crest(a, k), r * sin))
        if rings:
            for i in range(count):
                j = (i + 1) % count
                quad = [rings[-1][i], row[i], row[j], rings[-1][j]]
                m.face(list(reversed(quad)), c)
        rings.append(row)
    for i in range(95):
        a = TAU * (i + rng.random() * 0.65) / 95
        distance = 136 / max(abs(math.cos(a)), abs(math.sin(a))) + rng.randrange(2, 15)
        x = distance * math.cos(a)
        z = distance * math.sin(a)
        w = rng.uniform(4, 8)
        h = rng.uniform(2.7, 5.6)
        depth = rng.uniform(4, 6)
        c = rng.choice(["b68d72", "cead88", "b9ad93", "9baf9b", "ba8f78"])
        m.box(x, -0.25, z, w, h, depth, c)
        m.box(x, h - 0.26, z, w + 0.23, 0.23, depth + 0.23, "996e59")
        for dx in (-0.29 * w, 0.29 * w):
            for side in (-1, 1):
                m.box(
                    x + dx, h * 0.36, z + side * depth * 0.5, 0.8, 1.03, 0.07, "686c62"
                )
        if i % 5 == 0:
            m.rings(
                x + w * 0.18,
                z,
                [(h, 0.61, 0.61), (h + 1.14, 0.58, 0.58), (h + 1.30, 0.44, 0.44)],
                9,
                ["68716b", "858b78"],
            )
    return m


MODELS = {
    "valle": valley,
    "calzadas": surface,
    "portal": arcade,
    "tianguis": mercado,
    "jacaranda": garden,
    "muelle": landing,
    "quiosco": pavilion,
    "alameda": alameda,
    "estela": stela,
}


def layout(nodes):
    old = {
        n["basic"]["nodeName"]: n["basic"] for n in nodes if n["basic"]["parentId"] == 1
    }
    placements = []

    def add(model, parent, x=0, z=0, yaw=0, scale=1):
        assert parent == "worldcup-root" or parent in old, parent
        placements.append(
            dict(
                model=model,
                parent=parent,
                name=f"barrio-{model}-{len(placements) + 1:03d}",
                x=x,
                y=0,
                z=z,
                yaw=yaw,
                scale=scale,
                collision=model not in ("calzadas", "valle"),
            )
        )

    add("calzadas", "worldcup-root")
    add("valle", "worldcup-root")
    for name in sorted(old):
        if name.startswith("mex-casona-"):
            add("portal", name, 0, 5.6)
        if name.startswith("mex-grove-") and int(name[-2:]) % 2 == 1:
            add("jacaranda", name, 0, 6.0, 16)
    for name, x, z, yaw in [
        ("mex-shop-taqueria", -2, 8.4, 0),
        ("mex-shop-tricolor", 2, 8.4, 0),
        ("mex-mariachi-stage", -10, -6, 90),
        ("district-transit-canopy-01", -12, 6.5, 0),
        ("mex-fanbus-11", 0, 7.4, 180),
        ("mex-fanbus-14", 0, 7.4, 0),
        ("mex-lucha-ring", -12, -7, 90),
        ("mex-trophy-shrine-east", 1, 12, 180),
    ]:
        add("tianguis", name, x, z, yaw)
    for name in sorted(old):
        if name.startswith("mex-boat-"):
            add("muelle", name, 4.9, 0, 90)
    for x, z, yaw in [
        (-106, -58, 90),
        (-104, 57, 0),
        (32, -114, 0),
        (-53, 111, 0),
        (79, -109, 0),
        (111, 74, 90),
        (28, 99, 0),
        (-112, 5, 0),
    ]:
        add("quiosco", "worldcup-root", x, z, yaw)
    for x in [-110, -84, -55, -30, 0, 30, 55, 84, 110]:
        for z in [-123, 123]:
            add("alameda", "worldcup-root", x, z, 0)
    for z in [-99, -76, -47, -22, 0, 22, 47, 76, 99]:
        for x in [-123, 123]:
            add("alameda", "worldcup-root", x, z, 90)
    for x, z, yaw in [
        (-41, -53, 0),
        (41, -53, 0),
        (-41, 54, 0),
        (41, 54, 0),
        (-68, -44, 90),
        (-68, 43, 90),
        (72, -15, 90),
        (72, 15, 90),
        (-99, -31, 0),
        (-99, 31, 0),
        (10, 84, 0),
        (-11, -79, 0),
        (70, 81, 0),
        (-68, -91, 0),
    ]:
        add("alameda", "worldcup-root", x, z, yaw)
    for parent in [
        "mex-pyramid-sol",
        "mex-trophy-shrine-mirador",
        "mex-trophy-shrine-east",
        "mex-lucha-ring",
    ]:
        distance = 18 if parent == "mex-pyramid-sol" else 8
        for x in [-distance, distance]:
            add("estela", parent, x, 7)
    return placements


def build(prefab, output):
    output.mkdir(exist_ok=True, parents=True)
    nodes = json.loads(prefab.read_text())["nodeTransformDatas"]
    places = layout(nodes)
    for name, builder in MODELS.items():
        builder().write(output / (name + ".glb"))
    (output / "layout.json").write_text(
        json.dumps(places, ensure_ascii=False, indent=2) + "\n"
    )
    return places


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefab", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.prefab, args.output)
