#!/usr/bin/env python3
import argparse
import json
import math
import shutil
from pathlib import Path

import numpy as np
from pyproj import Transformer
from rasterio.transform import from_origin

CITIES = [
    {"id": "taipei", "label": "TAIPEI", "lon": 121.5636796, "lat": 25.0375198},
    {"id": "new-taipei", "label": "NEW TAIPEI", "lon": 121.4656619, "lat": 25.011997},
    {"id": "keelung", "label": "KEELUNG", "lon": 121.744652, "lat": 25.1317232},
    {"id": "taichung", "label": "TAICHUNG", "lon": 120.6478282, "lat": 24.163162},
    {"id": "tainan", "label": "TAINAN", "lon": 120.184982, "lat": 22.9912348},
    {"id": "kaohsiung", "label": "KAOHSIUNG", "lon": 120.3120375, "lat": 22.6203348},
    {"id": "hualien", "label": "HUALIEN", "lon": 121.60681, "lat": 23.982074},
    {"id": "taitung", "label": "TAITUNG", "lon": 121.1456538, "lat": 22.7560447},
    {"id": "pingtung", "label": "PINGTUNG", "lon": 120.4915932, "lat": 22.6628053},
]


def sample_height(dem, transform, resolution, easting, northing):
    x = (easting - transform.c) / resolution - 0.5
    y = (transform.f - northing) / resolution - 0.5
    x0, y0 = math.floor(x), math.floor(y)
    tx, ty = x - x0, y - y0
    total = 0.0
    weight_sum = 0.0
    for dx, dy, weight in [(0, 0, (1 - tx) * (1 - ty)), (1, 0, tx * (1 - ty)), (0, 1, (1 - tx) * ty), (1, 1, tx * ty)]:
        row, col = y0 + dy, x0 + dx
        if 0 <= row < dem.shape[0] and 0 <= col < dem.shape[1]:
            value = dem[row, col]
            if np.isfinite(value):
                total += max(0.0, float(value)) * weight
                weight_sum += weight
    return total / weight_sum if weight_sum else 0.0


def scad_number(value):
    return f"{value:.3f}".rstrip("0").rstrip(".")


def scad_point(point):
    return "[" + ",".join(scad_number(value) for value in point) + "]"


def scad_items(items):
    return "[" + ",".join("[" + json.dumps(item["label"]) + "," + scad_point(item["position"]) + "]" for item in items) + "]"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--baked-terrain", action="store_true")
    args = parser.parse_args()

    manifest = json.loads((args.input / "manifest.json").read_text(encoding="utf-8"))
    dem = np.load(args.input / "elevation-meter.npy")
    anchors = json.loads((args.input / "anchors.json").read_text(encoding="utf-8"))
    resolution = manifest["demResolutionMeters"]
    min_e, _, _, max_n = manifest["projectedBounds"]
    transform = from_origin(min_e, max_n, resolution, resolution)
    center_e = manifest["originTwd97"]["easting"]
    center_n = manifest["originTwd97"]["northing"]
    scale = manifest["horizontalScale"]
    vertical = manifest["verticalExaggeration"]

    for directory in ["terrain", "networks"]:
        source = args.input / "scad" / directory
        target = args.target / "scad" / directory
        target.mkdir(parents=True, exist_ok=True)
        for old_file in target.glob("*.scad"):
            old_file.unlink()
        for path in source.glob("*.scad"):
            shutil.copyfile(path, target / path.name)

    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3826", always_xy=True)
    located = {}
    for item in anchors + CITIES:
        easting = item["twd97"]["easting"] if "twd97" in item else None
        northing = item["twd97"]["northing"] if "twd97" in item else None
        if easting is None:
            easting, northing = transformer.transform(item["lon"], item["lat"])
        height = sample_height(dem, transform, resolution, easting, northing)
        label = item.get("label", item["id"].upper())
        located[item["id"]] = {
            "label": label,
            "position": [
                (easting - center_e) * scale,
                (northing - center_n) * scale,
                height * scale * vertical,
            ],
            "lon": item["lon"],
            "lat": item["lat"],
            "heightMeters": height,
        }

    anchor_items = [located[item["id"]] for item in anchors]
    city_items = [located[item["id"]] for item in CITIES]
    (args.input / "located-points.json").write_text(
        json.dumps(located, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    road_paths = json.loads((args.input / "networks.json").read_text(encoding="utf-8"))
    longest_rail = max(range(len(road_paths["railways"]["features"])), key=lambda i: road_paths["railways"]["features"][i]["points"])
    terrain_dir = args.input / "scad" / "terrain"
    imports = []
    functions = []
    for kind in ["points", "faces", "colors"]:
        count = len(list(terrain_dir.glob(f"{kind}-*.scad")))
        imports.extend(f"use <scad/terrain/{kind}-{index}.scad>" for index in range(count))
        calls = ",".join(f"taiwan_{kind}_{index}()" for index in range(count))
        functions.append(f"function taiwan_{kind}() = concat({calls});")
    terrain_visual = "" if args.baked_terrain else "world_visual_form(id=\"taiwan-landform\",importance=\"primary\",structure_kind=\"landform\")\nworld_surface(id=\"taiwan-ground\",tags=[\"walkable\"])\n  world_colored_polyhedron(points=taiwan_points(),faces=taiwan_faces(),colors=taiwan_colors());\n"
    scene = f'''{"\n".join(imports)}
use <scad/networks/roads.scad>
use <scad/networks/railways.scad>
{"\n".join(functions)}
world_map_bounds=[220,400];
world_seed=20261117;
ANCHORS={scad_items(anchor_items)};
CITIES={scad_items(city_items)};

module network_segment(a,b,width,thickness) {{
  dx=b[0]-a[0]; dy=b[1]-a[1];
  length=sqrt(dx*dx+dy*dy);
  if(length>0.001)
    translate([(a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2])
      rotate([0,0,atan2(dy,dx)])
        cube([length,width,thickness],center=true);
}}
module draw_network(paths,width,thickness) {{
  for(path=paths)
    for(i=[0:len(path)-2])
      network_segment(path[i],path[i+1],width,thickness);
}}
module place_label(item,size) {{
  translate([item[1][0],item[1][1],item[1][2]])
    linear_extrude(height=0.04)
      text(item[0],size=size,halign="left",valign="center");
}}
module documentary_pin(item) {{
  translate(item[1]) {{
    world_material([0.72,0.12,0.055],roughness=0.42)
      cylinder(h=4,r=0.55,$fn=16);
    world_material([0.95,0.32,0.12],roughness=0.3)
      translate([0,0,4]) sphere(r=1.15,$fn=20);
  }}
  translate([0,0,4.15]) place_label(item,2.1);
}}
module city_marker(item) {{
  translate(item[1])
    world_material([0.9,0.82,0.55],roughness=0.55)
      cylinder(h=1.2,r=0.35,$fn=12);
  translate([0.7,0,0.18]) place_label(item,1.55);
}}

world_material([0.035,0.19,0.31,0.96],roughness=0.2,metalness=0.08)
  translate([0,0,-0.24]) cube([225,405,0.24],center=true);

{terrain_visual}world_collider(id="taiwan-ground-collider",tags=["walkable","gameplay"],visual=false)
  polyhedron(points=taiwan_points(),faces=taiwan_faces());

world_material([0.72,0.61,0.38],roughness=0.82)
  draw_network(taiwan_road_paths(),0.22,0.055);
world_material([0.82,0.84,0.79],roughness=0.5,metalness=0.12)
  draw_network(taiwan_rail_paths(),0.12,0.07);

for(item=CITIES) city_marker(item);
for(item=ANCHORS) documentary_pin(item);

world_traversal_route(id="rail-geographic-route",role="primary",
  points=taiwan_rail_paths()[{longest_rail}],capsule=[0.5,1.8],sample_spacing=0.5,
  max_slope_degrees=35,max_step_height=0.25);
'''
    (args.target / "scene.scad").write_text(scene, encoding="utf-8")
    total = sum(path.stat().st_size for path in args.target.rglob("*.scad"))
    print(json.dumps({
        "target": str(args.target),
        "anchors": len(anchor_items),
        "cities": len(city_items),
        "longestRailPath": longest_rail,
        "scadBytes": total,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
