from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "build/gemini/mexico/movement-recheck-20261121/single-map/cover"
STADIUM = ROOT / "build/gemini/mexico/movement-recheck-20261121/single-map/foreground-player.png"
PYRAMID = ROOT / "build/gemini/mexico/movement-recheck-20261121/single-map/exploration/pyramid.jpg"
CN = "/System/Library/Fonts/Hiragino Sans GB.ttc"
LATIN = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
GREEN = (8, 55, 51)
JADE = (28, 126, 103)
GOLD = (230, 179, 91)
IVORY = (250, 239, 211)
RED = (188, 71, 57)


def font(size, latin=False):
    return ImageFont.truetype(LATIN if latin else CN, size)


def grade(image):
    image = ImageEnhance.Color(image).enhance(1.13)
    image = ImageEnhance.Contrast(image).enhance(1.08)
    image = ImageEnhance.Sharpness(image).enhance(1.16)
    return image


def sun(draw, center, radius, width):
    x, y = center
    for fraction in (1.0, 0.78, 0.55):
        r = radius * fraction
        draw.ellipse((x-r, y-r, x+r, y+r), outline=GOLD, width=width)
    for index in range(24):
        import math
        angle = math.tau * index / 24
        x1, y1 = x + math.cos(angle) * radius * 1.12, y + math.sin(angle) * radius * 1.12
        x2, y2 = x + math.cos(angle) * radius * 1.25, y + math.sin(angle) * radius * 1.25
        draw.line((x1, y1, x2, y2), fill=GOLD, width=width)


def base(size, focus):
    width, height = size
    source = Image.open(STADIUM).convert("RGB")
    source = source.crop((320, 420, 2500, 1120))
    image = grade(source)
    image = ImageOps.fit(image, size, Image.Resampling.LANCZOS, centering=focus)
    return image


def master():
    size = (1600, 900)
    image = base(size, (0.52, 0.48))
    overlay = Image.new("RGBA", size)
    pixels = overlay.load()
    for x in range(950):
        alpha = int(248 * max(0, 1 - x / 950) ** 1.35)
        for y in range(900):
            pixels[x, y] = (*GREEN, alpha)
    image = Image.alpha_composite(image.convert("RGBA"), overlay)
    inset = grade(Image.open(PYRAMID).convert("RGB"))
    inset = ImageOps.fit(inset, (480, 270), Image.Resampling.LANCZOS, centering=(0.58, 0.52))
    mask = Image.new("L", inset.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 479, 269), radius=28, fill=255)
    image.paste(inset, (1040, 560), mask)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((1034, 554, 1526, 836), radius=34, outline=IVORY, width=4)
    draw.rectangle((72, 102, 86, 438), fill=GOLD)
    draw.rectangle((72, 448, 86, 514), fill=RED)
    draw.text((120, 116), "MÉXICO · 2026", font=font(32, True), fill=GOLD)
    draw.text((112, 210), "墨西哥足球", font=font(94), fill=IVORY)
    draw.text((120, 344), "踢球 · 探索 · 收集 · 回场变强", font=font(34), fill=(196, 232, 211))
    draw.line((120, 420, 654, 420), fill=GOLD, width=3)
    draw.text((120, 462), "FÚTBOL Y CALLES", font=font(30, True), fill=IVORY)
    draw.text((1066, 848), "太阳金字塔 · 墨西哥街区", font=font(24), fill=IVORY)
    sun(draw, (1450, 140), 72, 3)
    draw.text((72, 810), "实况对抗 / 美食补给 / 金徽成长", font=font(25), fill=IVORY)
    image.convert("RGB").save(OUT / "cover-master.png", optimize=True)


def square(size, name, thumb=False):
    image = base((size, size), (0.50, 0.46))
    shade = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(shade)
    draw.rectangle((0, 0, size, int(size * 0.40)), fill=(*GREEN, 238))
    draw.rectangle((0, int(size * 0.40), size, int(size * 0.52)), fill=(*GREEN, 105))
    image = Image.alpha_composite(image.convert("RGBA"), shade)
    draw = ImageDraw.Draw(image)
    margin = int(size * 0.065)
    title_size = int(size * (0.095 if not thumb else 0.105))
    draw.rectangle((margin, margin, margin + max(3, size // 180), margin + int(size * 0.23)), fill=GOLD)
    draw.text((margin * 1.65, margin * 0.95), "墨西哥足球", font=font(title_size), fill=IVORY)
    draw.text((margin * 1.65, margin * 0.95 + title_size * 1.30), "踢球 · 探索 · 收集 · 回场变强", font=font(int(size * 0.035)), fill=(196, 232, 211))
    draw.text((margin * 1.65, margin * 0.95 + title_size * 1.30 + int(size * 0.065)), "FÚTBOL Y CALLES", font=font(int(size * 0.028), True), fill=GOLD)
    draw.rectangle((margin, size - margin - int(size * 0.055), size - margin, size - margin), fill=(*GREEN, 215))
    draw.text((margin * 1.25, size - margin - int(size * 0.048)), "墨西哥街区 · 太阳金徽 · 美食补给", font=font(int(size * 0.030)), fill=IVORY)
    image.convert("RGB").save(OUT / name, optimize=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    master()
    square(1800, "cover-1800.png")
    square(338, "cover-338.png", True)
    master_image = Image.open(OUT / "cover-master.png")
    master_image.resize((1125, 630), Image.Resampling.LANCZOS).save(OUT / "cover-1125.png", optimize=True)
    contact = Image.new("RGB", (1570, 720), (238, 232, 216))
    contact.paste(Image.open(OUT / "cover-1125.png"), (30, 30))
    contact.paste(Image.open(OUT / "cover-1800.png").resize((300, 300)), (1190, 30))
    contact.paste(Image.open(OUT / "cover-338.png"), (1190, 360))
    contact.save(OUT / "cover-review.jpg", quality=92)


if __name__ == "__main__":
    main()
