from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageCms


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "media" / "generated_requested_images"
PHOTO_SOURCE = (
    Path.home()
    / ".codex"
    / "generated_images"
    / "01a06fd6-a958-7e32-babc-53b5b2dc707b"
    / "call_s0OHg6NUo0CdUiSgkSWF0rrW.png"
)

BRICK = "#B03D25"
KHAKI = "#D9C486"
INK = "#040000"
CREAM = "#F3ECDC"
HONEY = "#E3AC14"
GOLD = "#E0A83A"
GREEN = "#21A35B"
TEAL = "#0F5963"
ORANGE = "#C8652C"

FONT_REGULAR = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def srgb_profile() -> bytes | None:
    try:
        return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    except Exception:
        return None


SRGB = srgb_profile()


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold else FONT_REGULAR
    return ImageFont.truetype(path, size=size)


def save_rgb(img: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if img.mode != "RGB":
        bg = Image.new("RGB", img.size, CREAM)
        if "A" in img.getbands():
            bg.paste(img, mask=img.getchannel("A"))
            img = bg
        else:
            img = img.convert("RGB")
    kwargs = {"icc_profile": SRGB} if SRGB else {}
    img.save(path, "PNG", optimize=True, **kwargs)


def text_center(
    draw: ImageDraw.ImageDraw,
    box: tuple[float, float, float, float],
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: str,
) -> None:
    bbox = draw.textbbox((0, 0), text, font=fnt)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = box[0] + (box[2] - box[0] - tw) / 2
    y = box[1] + (box[3] - box[1] - th) / 2
    draw.text((x, y), text, font=fnt, fill=fill)


def paste_logo(
    base: Image.Image,
    variant: str,
    x: int,
    y: int,
    width: int,
) -> None:
    name = {
        "ink": "CORD_最终Logo.png",
        "brick": "CORD_最终Logo_砖红.png",
        "khaki": "CORD_最终Logo_浅卡其.png",
    }[variant]
    logo = Image.open(ROOT / "CORD门店logo设计" / name).convert("RGBA")
    ratio = logo.height / logo.width
    resized = logo.resize((width, int(width * ratio)), Image.Resampling.LANCZOS)
    base.paste(resized, (x, y), resized)


def draw_marker(filename: str, w: int, h: int, label: str) -> None:
    img = Image.new("RGB", (w, h), "#E7E7E2")
    d = ImageDraw.Draw(img)
    thin = max(1, round(min(w, h) / 500))
    med = max(3, round(min(w, h) / 260))
    heavy = max(5, round(min(w, h) / 150))

    for i in range(11):
        x = round(i * w / 10)
        y = round(i * h / 10)
        d.line([(x, 0), (x, h)], fill="#B8B8B0", width=thin)
        d.line([(0, y), (w, y)], fill="#B8B8B0", width=thin)

    cx, cy = w / 2, h / 2
    d.line([(cx, 0), (cx, h)], fill=INK, width=med)
    d.line([(0, cy), (w, cy)], fill=INK, width=med)
    r = min(w, h) * 0.085
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=INK, width=med)

    m5x, m5y = w * 0.05, h * 0.05
    m10x, m10y = w * 0.10, h * 0.10
    d.rectangle((m5x, m5y, w - m5x, h - m5y), outline=BRICK, width=heavy)
    d.rectangle((m10x, m10y, w - m10x, h - m10y), outline=GREEN, width=heavy)

    nf = font(round(min(w, h) * 0.095), True)
    positions = [
        (m10x + heavy * 2, m10y + heavy),
        (w - m10x - heavy * 2, m10y + heavy),
        (m10x + heavy * 2, h - m10y - heavy),
        (w - m10x - heavy * 2, h - m10y - heavy),
    ]
    anchors = ["la", "ra", "ld", "rd"]
    for num, pos, anchor in zip(("1", "2", "3", "4"), positions, anchors):
        d.text(pos, num, font=nf, fill=INK, anchor=anchor)

    label_f = font(round(min(w, h) * 0.032), True)
    label_box = (w * 0.10, h * 0.90, w * 0.90, h * 0.97)
    d.rounded_rectangle(label_box, radius=0, fill="#F2F2EE", outline="#CCCCBE", width=thin)
    text_center(d, label_box, label, label_f, INK)
    save_rgb(img, OUT / filename)


def rgba_layer(size: tuple[int, int]) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    return layer, ImageDraw.Draw(layer)


def draw_color_stress(filename: str, bg: str, accents: tuple[str, str], dark: bool = False) -> None:
    w = h = 1200
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    a1, a2 = accents
    d.pieslice((-160, -90, 560, 630), start=0, end=90, fill=a1)
    d.ellipse((770, 108, 1132, 470), fill=a2)
    d.rectangle((126, 774, 458, 1034), fill=a1)
    d.rectangle((822, 822, 1038, 1018), fill=a2)
    d.arc((174, 164, 1042, 1032), 14, 320, fill=a2, width=24)
    d.arc((286, 282, 916, 912), 198, 70, fill=a1, width=16)
    if dark:
        overlay, od = rgba_layer((w, h))
        od.rectangle((0, 0, w, h), fill=(4, 0, 0, 8))
        od.ellipse((196, 234, 438, 476), fill=(243, 236, 220, 12))
        od.rectangle((956, 122, 1046, 1068), fill=(217, 196, 134, 8))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    save_rgb(img, OUT / filename)


def copy_photo_stress() -> None:
    src = Image.open(PHOTO_SOURCE).convert("RGB")
    if src.width != src.height:
        raise ValueError(f"C06 source must be square; got {src.size}")
    img = src.resize((1200, 1200), Image.Resampling.LANCZOS)
    save_rgb(img, OUT / "C06_multicolor_photo.png")


def draw_calibration() -> None:
    w, h = 1920, 1080
    img = Image.new("RGB", (w, h), "#EFECE4")
    d = ImageDraw.Draw(img)
    colors = [BRICK, KHAKI, INK, CREAM, HONEY, GOLD]
    top, bottom = 120, 820
    left, right = 90, w - 90
    gap = 18
    block_w = (right - left - gap * 5) / 6
    f = font(34, True)
    title_f = font(44, True)
    d.text((90, 58), "CORD BRAND COLOR CALIBRATION", font=title_f, fill=INK)
    for i, col in enumerate(colors):
        x0 = left + i * (block_w + gap)
        x1 = x0 + block_w
        d.rectangle((x0, top, x1, bottom), fill=col)
        label_box = (x0, bottom + 28, x1, bottom + 98)
        d.rectangle(label_box, fill=INK if col in (CREAM, KHAKI, HONEY, GOLD) else CREAM)
        fill = CREAM if col in (CREAM, KHAKI, HONEY, GOLD) else INK
        text_center(d, label_box, col.upper(), f, fill)
    save_rgb(img, OUT / "K01_brand_color_calibration.png")


def soften_shape(img: Image.Image, shape: Image.Image) -> None:
    blurred = shape.filter(ImageFilter.GaussianBlur(22))
    img.alpha_composite(blurred)


def draw_promotion() -> None:
    w, h = 1920, 1080
    img = Image.new("RGBA", (w, h), KHAKI)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 1160, h), fill=BRICK)
    d.rectangle((1160, 0, w, h), fill=CREAM)
    d.ellipse((-230, 450, 780, 1450), fill="#C55334")
    d.ellipse((920, -210, 1620, 490), fill="#E7D39B")

    bag = [(312, 238), (770, 188), (858, 792), (252, 846)]
    d.polygon(bag, fill="#D9C486")
    d.polygon([(312, 238), (770, 188), (735, 300), (340, 342)], fill="#EAD99F")
    d.polygon([(770, 188), (858, 792), (790, 828), (735, 300)], fill="#BCA360")
    d.rounded_rectangle((406, 408, 732, 640), radius=0, fill=CREAM)
    d.text((454, 452), "ETHIOPIA", font=font(58, True), fill=INK)
    d.text((454, 523), "GUJI", font=font(76, True), fill=BRICK)

    d.ellipse((790, 604, 1114, 928), fill="#FAF6EA")
    d.ellipse((842, 656, 1062, 876), fill="#2B170F")
    d.ellipse((880, 690, 1024, 834), fill="#4A2A18")
    d.arc((730, 646, 870, 870), 88, 275, fill=CREAM, width=36)

    paste_logo(img, "ink", 1264, 138, 292)
    d.text((1264, 414), "ETHIOPIA GUJI", font=font(74, True), fill=INK)
    d.text((1268, 524), "FILTER COFFEE", font=font(38, True), fill=BRICK)
    d.text((1268, 611), "JASMINE / BERGAMOT / HONEY", font=font(30, False), fill=INK)
    d.text((1268, 884), "CORD COFFEE", font=font(28, True), fill=BRICK)
    save_rgb(img, OUT / "P01_promotion_coffee_16x9.png")


def draw_event() -> None:
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), INK)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w, h), fill="#070302")
    for x, col, alpha in [(180, BRICK, 150), (540, HONEY, 130), (870, "#7B1F16", 120)]:
        layer, ld = rgba_layer((w, h))
        ld.polygon([(x - 140, 0), (x + 120, 0), (x + 360, h), (x - 420, h)], fill=(*ImageColor(col), alpha))
        soften_shape(img, layer)
    for y in (780, 940, 1100, 1260):
        d.arc((-180, y - 190, 1260, y + 190), 8, 172, fill="#B03D25", width=10)
    d.rectangle((0, 1298, w, h), fill="#110605")
    for i in range(5):
        yy = 1315 + i * 72
        d.line((70, yy, 1010, yy + 46), fill="#28130D", width=14)

    safe_x, safe_y = round(w * 0.10), round(h * 0.10)
    paste_logo(img, "khaki", safe_x, safe_y, 224)
    d.text((safe_x, 520), "NIGHT", font=font(118, True), fill=CREAM)
    d.text((safe_x, 648), "LISTENING", font=font(88, True), fill=HONEY)
    d.text((safe_x, 764), "SESSION", font=font(88, True), fill=CREAM)
    d.text((safe_x, 1502), "SEP 20 / 20:30", font=font(48, True), fill=HONEY)
    d.text((safe_x, 1586), "CORD MUSIC SHARE", font=font(34, True), fill=CREAM)
    save_rgb(img, OUT / "P02_store_event_9x16.png")


def ImageColor(hex_color: str) -> tuple[int, int, int]:
    hex_color = hex_color.strip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))


def draw_ambient() -> None:
    w, h = 1920, 1080
    low_w, low_h = 480, 270
    pixels = []
    cream = ImageColor(CREAM)
    khaki = ImageColor(KHAKI)
    for y in range(low_h):
        for x in range(low_w):
            nx = x / (low_w - 1)
            ny = y / (low_h - 1)
            t = 0.16 + 0.23 * nx + 0.25 * ny
            window_glow = math.exp(-((nx - 0.26) ** 2 / 0.060 + (ny - 0.18) ** 2 / 0.110)) * 0.25
            breath = math.exp(-((nx - 0.70) ** 2 / 0.090 + (ny - 0.47) ** 2 / 0.120)) * 0.10
            t = max(0, min(1, t - window_glow + breath))
            r = round(cream[0] * (1 - t) + khaki[0] * t)
            g = round(cream[1] * (1 - t) + khaki[1] * t)
            b = round(cream[2] * (1 - t) + khaki[2] * t)
            pixels.append((r, g, b, 255))
    img = Image.new("RGBA", (low_w, low_h))
    img.putdata(pixels)
    img = img.resize((w, h), Image.Resampling.BICUBIC)

    soft, sd = rgba_layer((w, h))
    sd.ellipse((-150, -430, 1060, 820), fill=(255, 252, 242, 84))
    sd.ellipse((515, -220, 1575, 860), fill=(176, 61, 37, 20))
    sd.ellipse((1045, 205, 1845, 1005), fill=(224, 168, 58, 22))
    sd.ellipse((80, 620, 980, 1270), fill=(255, 255, 255, 38))
    img.alpha_composite(soft.filter(ImageFilter.GaussianBlur(46)))

    line_layer, ld = rgba_layer((w, h))
    ld.ellipse((280, -250, 1285, 830), outline=(176, 61, 37, 72), width=42)
    ld.ellipse((446, -120, 1125, 630), outline=(255, 255, 255, 98), width=30)
    ld.ellipse((535, -45, 1005, 565), outline=(217, 196, 134, 76), width=20)
    for offset, alpha, width_line in ((0, 44, 8), (90, 34, 7), (180, 26, 6), (270, 20, 5)):
        ld.arc((610 + offset, 165 + offset // 5, 1845 + offset, 675 + offset // 3), 184, 352, fill=(176, 61, 37, alpha), width=width_line)
    ld.ellipse((1320, 384, 1418, 482), fill=(176, 61, 37, 214))
    ld.ellipse((1492, 316, 1540, 364), fill=(224, 168, 58, 198))
    ld.ellipse((1252, 510, 1278, 536), fill=(217, 196, 134, 156))
    img.alpha_composite(line_layer.filter(ImageFilter.GaussianBlur(2)))

    d = ImageDraw.Draw(img)
    paste_logo(img, "brick", 192, 124, 210)
    save_rgb(img, OUT / "P03_ambient_brand_16x9.png")


def generate_all() -> None:
    markers = [
        ("T01_ratio_1x1_1200.png", 1200, 1200, "1:1 · 1200×1200"),
        ("T02_ratio_3x4_1200x1600.png", 1200, 1600, "3:4 · 1200×1600"),
        ("T03_ratio_4x3_1600x1200.png", 1600, 1200, "4:3 · 1600×1200"),
        ("T04_ratio_2x3_1200x1800.png", 1200, 1800, "2:3 · 1200×1800"),
        ("T05_ratio_9x16_1080x1920.png", 1080, 1920, "9:16 · 1080×1920"),
        ("T06_ratio_9x19-5_1080x2340.png", 1080, 2340, "9:19.5 · 1080×2340"),
        ("F01_fullscreen_16x9_1920x1080.png", 1920, 1080, "16:9 · 1920×1080"),
        ("F02_fullscreen_16x10_1920x1200.png", 1920, 1200, "16:10 · 1920×1200"),
    ]
    for item in markers:
        draw_marker(*item)

    draw_color_stress("C01_khaki_dominant.png", KHAKI, (BRICK, INK))
    draw_color_stress("C02_ink_dark.png", "#080504", (KHAKI, "#1E1510"), True)
    draw_color_stress("C03_cream_bright.png", CREAM, ("#E5D6A5", BRICK))
    draw_color_stress("C04_brick_red.png", BRICK, (INK, KHAKI))
    draw_color_stress("C05_cool_teal.png", TEAL, (ORANGE, CREAM))
    copy_photo_stress()

    draw_calibration()
    draw_promotion()
    draw_event()
    draw_ambient()


def verify() -> None:
    expected = {
        "T01_ratio_1x1_1200.png": (1200, 1200),
        "T02_ratio_3x4_1200x1600.png": (1200, 1600),
        "T03_ratio_4x3_1600x1200.png": (1600, 1200),
        "T04_ratio_2x3_1200x1800.png": (1200, 1800),
        "T05_ratio_9x16_1080x1920.png": (1080, 1920),
        "T06_ratio_9x19-5_1080x2340.png": (1080, 2340),
        "C01_khaki_dominant.png": (1200, 1200),
        "C02_ink_dark.png": (1200, 1200),
        "C03_cream_bright.png": (1200, 1200),
        "C04_brick_red.png": (1200, 1200),
        "C05_cool_teal.png": (1200, 1200),
        "C06_multicolor_photo.png": (1200, 1200),
        "F01_fullscreen_16x9_1920x1080.png": (1920, 1080),
        "F02_fullscreen_16x10_1920x1200.png": (1920, 1200),
        "P01_promotion_coffee_16x9.png": (1920, 1080),
        "P02_store_event_9x16.png": (1080, 1920),
        "P03_ambient_brand_16x9.png": (1920, 1080),
        "K01_brand_color_calibration.png": (1920, 1080),
    }
    missing = []
    for name, size in expected.items():
        path = OUT / name
        if not path.exists():
            missing.append(name)
            continue
        with Image.open(path) as im:
            print(f"{name}: {im.size[0]}x{im.size[1]} {im.mode}")
            if im.size != size:
                raise SystemExit(f"wrong size for {name}: {im.size} != {size}")
    if missing:
        raise SystemExit(f"missing files: {missing}")


if __name__ == "__main__":
    generate_all()
    verify()
