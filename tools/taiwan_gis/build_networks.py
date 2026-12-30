#!/usr/bin/env python3
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyogrio.raw import read
from pyproj import Transformer
from rasterio.transform import from_origin
from shapely import from_wkb, line_merge, union_all
from shapely import transform as transform_geometry


def sample_height(dem, transform, resolution, easting, northing):
    col = int((easting - transform.c) / resolution)
    row = int((transform.f - northing) / resolution)
    if 0 <= row < dem.shape[0] and 0 <= col < dem.shape[1]:
        value = dem[row, col]
        if np.isfinite(value):
            return max(0.0, float(value))
    return 0.0


def convert_layer(path, layer, where, transformer, dem, transform, resolution, origin, scale, simplify, min_length):
    _, _, geometries, rows = read(
        path,
        layer=layer,
        columns=["fclass"],
        where=where,
        bbox=(120.0, 21.85, 122.05, 25.35),
    )
    def project(coordinates):
        coordinates = np.asarray(coordinates)
        easting, northing = transformer(coordinates[:, 0], coordinates[:, 1])
        return np.column_stack((easting, northing))

    groups = {}
    for wkb, category in zip(geometries, rows[0]):
        geometry = transform_geometry(from_wkb(wkb), project)
        if not geometry.is_empty:
            groups.setdefault(str(category), []).append(geometry)

    paths = []
    records = []
    center_e, center_n = origin
    for category, parts_to_merge in groups.items():
        merged = line_merge(union_all(parts_to_merge))
        parts = [merged] if merged.geom_type == "LineString" else list(merged.geoms)
        for part in parts:
            if part.length < min_length:
                continue
            part = part.simplify(simplify, preserve_topology=False)
            path_points = []
            for easting, northing in part.coords:
                height = sample_height(dem, transform, resolution, easting, northing)
                path_points.append([
                    round((easting - center_e) * scale, 3),
                    round((northing - center_n) * scale, 3),
                    round(height * scale + 0.025, 3),
                ])
            if len(path_points) < 2:
                continue
            paths.append(path_points)
            records.append({
                "class": category,
                "sourceFeatures": len(parts_to_merge),
                "points": len(path_points),
            })
    return paths, records


def write_path_scad(path, function_name, paths):
    content = "function " + function_name + "() = [" + ",".join(
        "[" + ",".join("[" + ",".join(str(value) for value in point) + "]" for point in line) + "]"
        for line in paths
    ) + "];\n"
    path.write_text(content, encoding="utf-8")
    return len(content.encode("utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpkg", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--simplify", type=float, default=1000)
    args = parser.parse_args()

    manifest = json.loads((args.output / "manifest.json").read_text(encoding="utf-8"))
    dem = np.load(args.output / "elevation-meter.npy")
    resolution = manifest["demResolutionMeters"]
    min_e, _, _, max_n = manifest["projectedBounds"]
    transform = from_origin(min_e, max_n, resolution, resolution)
    origin = (manifest["originTwd97"]["easting"], manifest["originTwd97"]["northing"])
    scale = manifest["horizontalScale"]
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True).transform

    roads, road_records = convert_layer(
        args.gpkg, "gis_osm_roads_free", "fclass IN ('motorway','trunk','primary')",
        transformer, dem, transform, resolution, origin, scale, args.simplify, 4000,
    )
    rails, rail_records = convert_layer(
        args.gpkg, "gis_osm_railways_free", "fclass = 'rail'",
        transformer, dem, transform, resolution, origin, scale, args.simplify, 8000,
    )

    network_dir = args.output / "scad" / "networks"
    network_dir.mkdir(parents=True, exist_ok=True)
    sizes = {
        "roads.scad": write_path_scad(network_dir / "roads.scad", "taiwan_road_paths", roads),
        "railways.scad": write_path_scad(network_dir / "railways.scad", "taiwan_rail_paths", rails),
    }
    result = {
        "source": "OpenStreetMap contributors, Geofabrik Taiwan extract",
        "crs": "EPSG:4326 to EPSG:3826",
        "simplifyToleranceMeters": args.simplify,
        "roads": {"paths": len(roads), "points": sum(map(len, roads)), "features": road_records},
        "railways": {"paths": len(rails), "points": sum(map(len, rails)), "features": rail_records},
        "scadSourceBytes": sizes,
    }
    (args.output / "networks.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    image = Image.open(args.output / "terrain-preview.png").convert("RGB")
    draw = ImageDraw.Draw(image)
    image_scale = image.width / dem.shape[1]
    for paths, color, width in [(roads, (235, 190, 95), 1), (rails, (240, 240, 235), 1)]:
        for line in paths:
            pixels = []
            for x, y, _ in line:
                easting = x / scale + origin[0]
                northing = y / scale + origin[1]
                pixels.append((
                    (easting - transform.c) / resolution * image_scale,
                    (transform.f - northing) / resolution * image_scale,
                ))
            draw.line(pixels, fill=color, width=width, joint="curve")
    image.save(args.output / "terrain-networks-preview.png")
    print(json.dumps({
        "roads": {"paths": len(roads), "points": sum(map(len, roads))},
        "railways": {"paths": len(rails), "points": sum(map(len, rails))},
        "scadSourceBytes": sizes,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
