import argparse
import base64
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageStat


VIEWS = [
    ("overhead", [128, 420, 128], [128, 0, 128.02], 140),
    ("mercado", [64, 90, 107], [29, 81, 138], 0),
    ("templo", [158, 94, 61], [128, 82, 18], 0),
    ("embarcadero", [185, 92, 205], [227, 81, 239], 0),
    ("barrio", [57, 91, 229], [97, 81, 202], 0),
    ("calle", [31, 81.2, 143], [38, 81.2, 121], 0),
    ("portales", [105, 81.1, 78], [125, 82.8, 67], 0),
    ("ribera", [237, 81.45, 211], [222, 80.5, 240], 0),
    ("paseo", [161, 81.45, 240], [135, 81.9, 251], 0),
]

RENDER = """const U=CS.UnityEngine;const go=new U.GameObject("MexicoRecheckLens");let tex=null,target=null;const previous=U.RenderTexture.active;
try {const c=go.AddComponent(puer.$typeof(U.Camera));c.CopyFrom(U.Camera.main);c.enabled=false;c.aspect=1.6;c.fieldOfView=63;c.orthographic=SIZE>0;if(SIZE)c.orthographicSize=SIZE;c.nearClipPlane=.15;c.farClipPlane=700;go.transform.position=new U.Vector3(...POS);go.transform.LookAt(new U.Vector3(...DESTINATION));target=new U.RenderTexture(1152,720,24);target.Create();c.targetTexture=target;c.Render();U.RenderTexture.active=target;tex=new U.Texture2D(1152,720,U.TextureFormat.RGB24,false);tex.ReadPixels(new U.Rect(0,0,1152,720),0,0);tex.Apply();const bytes=U.ImageConversion.EncodeToJPG(tex,86);CS.System.IO.File.WriteAllBytes(U.Application.temporaryCachePath+"/mexico-recheck.jpg",bytes);return {width:tex.width,height:tex.height,bytes:bytes.Length};}
finally {U.RenderTexture.active=previous;U.Object.Destroy(go);if(tex)U.Object.Destroy(tex);if(target){target.Release();U.Object.Destroy(target);}}"""

RAYCAST = """const U=CS.UnityEngine;let rows=[],noHits=[],names={},minY=1e9,maxY=-1e9,sum=0;
for(let z=-120;z<=120;z+=12){for(let x=-120;x<=120;x+=12){const hits=U.Physics.RaycastAll(new U.Vector3(128+x,150,128+z),U.Vector3.down,150);let top=null,topY=-1e9;
for(let i=0;i<hits.Length;i++){const h=hits.get_Item(i),n=h.collider.gameObject.name;if(h.collider.isTrigger||/^(fresh-|district-|local-player|Avatar|ZAIZAI)/i.test(n))continue;if(h.point.y>topY){top=n;topY=h.point.y;}}
if(!top){noHits.push([x,z]);continue;}names[top]=(names[top]||0)+1;minY=Math.min(minY,topY);maxY=Math.max(maxY,topY);sum+=topY;rows.push([x,z,top,Math.round(topY*100)/100]);}}
return {samples:rows.length,noHits,minY,maxY,meanY:sum/rows.length,names,rows};"""


def cli(instance, runtime, *args):
    command = ["rtk", "proxy", "douyin-world", *args, "--instance", instance, "--runtime-id", runtime, "--json"]
    for attempt in range(3):
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0:
            return json.loads(result.stdout)["data"]
        if attempt == 2:
            raise RuntimeError(f"CLI 读取失败: {result.stdout[-2000:]} {result.stderr[-2000:]}")
    raise AssertionError("unreachable")


def evaluate(instance, runtime, source, scratch):
    scratch.write_text(source, encoding="utf-8")
    return cli(instance, runtime, "runtime", "js", "eval", "--file", str(scratch))["result"]


def capture(instance, runtime, name, position, target, size, out):
    source = RENDER.replace("SIZE", str(size)).replace("POS", json.dumps(position)).replace("DESTINATION", json.dumps(target))
    result = evaluate(instance, runtime, source, out / "render.js")
    length = result["bytes"]
    buffer = bytearray()
    for offset in range(0, length, 24000):
        count = min(length - offset, 24000)
        source = f'const p=CS.UnityEngine.Application.temporaryCachePath+"/mexico-recheck.jpg";const b=CS.System.IO.File.ReadAllBytes(p);const s=CS.System.Convert.ToBase64String(b,{offset},{count});return s;'
        buffer.extend(base64.b64decode(evaluate(instance, runtime, source, out / "part.js")))
    if len(buffer) != length:
        raise ValueError(f"截图回读长度不符 {name}")
    evaluate(instance, runtime, 'CS.System.IO.File.Delete(CS.UnityEngine.Application.temporaryCachePath+"/mexico-recheck.jpg");return true;', out / "part.js")
    (out / f"{name}.jpg").write_bytes(buffer)


def colors(path):
    image = Image.open(path).convert("RGB")
    hsv = image.convert("HSV")
    rgb = list(ImageStat.Stat(image).mean)
    sat = ImageStat.Stat(hsv).mean[1] / 255
    pixels = list(image.getdata())
    total = len(pixels)
    dark = sum(max(p) < 24 for p in pixels) / total
    bright = sum(min(p) > 245 for p in pixels) / total
    near_bright = sum(min(p) > 235 for p in pixels) / total
    contrast = sum(ImageStat.Stat(image).stddev) / 3
    return {"meanRGB": [round(v, 2) for v in rgb], "meanSaturation": round(sat, 4), "contrastStddev": round(contrast, 2), "darkFraction": round(dark, 5), "clippedWhiteFraction": round(bright, 5), "nearWhiteFraction": round(near_bright, 5)}


def contact_sheet(out):
    thumb_w, thumb_h = 576, 360
    sheet = Image.new("RGB", (thumb_w * 3, (thumb_h + 36) * 3), "white")
    draw = ImageDraw.Draw(sheet)
    for index, (name, *_rest) in enumerate(VIEWS):
        image = Image.open(out / f"{name}.jpg").convert("RGB").resize((thumb_w, thumb_h))
        x, y = (index % 3) * thumb_w, (index // 3) * (thumb_h + 36)
        sheet.paste(image, (x, y + 36))
        draw.text((x + 10, y + 10), name, fill="black")
    sheet.save(out / "contact-sheet.jpg", quality=90)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--runtime-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"instance": args.instance, "runtimeId": args.runtime_id, "views": {}}
    for view in VIEWS:
        capture(args.instance, args.runtime_id, *view, args.out)
        report["views"][view[0]] = colors(args.out / f"{view[0]}.jpg")
    report["terrainRaycast"] = evaluate(args.instance, args.runtime_id, RAYCAST, args.out / "raycast.js")
    report["tempHooks"] = cli(args.instance, args.runtime_id, "runtime", "verifyNoTempHooks")
    contact_sheet(args.out)
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name in ("render.js", "part.js", "raycast.js"):
        (args.out / name).unlink(missing_ok=True)
    print(json.dumps({"report": str(args.out / "report.json"), "contactSheet": str(args.out / "contact-sheet.jpg"), "noHits": len(report["terrainRaycast"]["noHits"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
