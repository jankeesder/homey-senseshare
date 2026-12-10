#!/usr/bin/env python3
"""Generates the App Store and driver PNG images with Pillow.

Usage: python3 scripts/generate-images.py   (from the app root)

App images:    250x175, 500x350, 1000x700  (isometric landscape: houses and
               sensor stations linked by radio)
Driver images: 75x75, 500x500, 1000x1000   (device on a white background)
Everything is drawn at 2x the largest size and scaled down for smooth edges.
"""

import math
from functools import partial
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
BRAND = (47, 125, 91)
BRAND_DARK = (31, 92, 66)
WHITE = (255, 255, 255)


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(colour, factor):
    return tuple(max(0, min(255, round(v * factor))) for v in colour)


def circle(cx, cy, r):
    return [cx - r, cy - r, cx + r, cy + r]


def vertical_gradient(size, top, bottom):
    width, height = size
    image = Image.new("RGB", size, top)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        draw.line([(0, y), (width, y)], fill=mix(top, bottom, y / max(1, height - 1)))
    return image


# ------------------------------------------------------------ app image parts

class Iso:
    """Isometric projection of tile coordinates (x, y on the ground, z up)."""

    def __init__(self, cx, cy, k):
        self.cx, self.cy, self.k = cx, cy, k

    def p(self, x, y, z=0.0):
        return (self.cx + (x - y) * 0.866 * self.k, self.cy + (x + y) * 0.5 * self.k - z * self.k)


def cloud(draw, cx, cy, s, fill):
    for dx, dy, rx, ry in ((0, 0.22, 0.95, 0.26), (-0.5, 0.05, 0.36, 0.32), (0.05, -0.12, 0.45, 0.42),
                           (0.55, 0.06, 0.34, 0.3)):
        draw.ellipse([cx + (dx - rx) * s, cy + (dy - ry) * s, cx + (dx + rx) * s, cy + (dy + ry) * s], fill=fill)


def iso_house(draw, iso, x0, x1, y0, y1, h, rise, wall, roof, window, ridge="x"):
    P = iso.p
    wall_left, wall_right = wall, shade(wall, 0.82)
    draw.polygon([P(x0, y1, 0), P(x1, y1, 0), P(x1, y1, h), P(x0, y1, h)], fill=wall_left)
    draw.polygon([P(x1, y0, 0), P(x1, y1, 0), P(x1, y1, h), P(x1, y0, h)], fill=wall_right)
    # windows and a door on the visible walls
    for xa, xb in ((x0 + 0.18 * (x1 - x0), x0 + 0.36 * (x1 - x0)), (x0 + 0.64 * (x1 - x0), x0 + 0.82 * (x1 - x0))):
        draw.polygon([P(xa, y1, h * 0.45), P(xb, y1, h * 0.45), P(xb, y1, h * 0.78), P(xa, y1, h * 0.78)], fill=window)
    xa, xb = x0 + 0.44 * (x1 - x0), x0 + 0.56 * (x1 - x0)
    draw.polygon([P(xa, y1, 0), P(xb, y1, 0), P(xb, y1, h * 0.62), P(xa, y1, h * 0.62)], fill=shade(roof, 0.7))
    ya, yb = y0 + 0.35 * (y1 - y0), y0 + 0.65 * (y1 - y0)
    draw.polygon([P(x1, ya, h * 0.45), P(x1, yb, h * 0.45), P(x1, yb, h * 0.78), P(x1, ya, h * 0.78)],
                 fill=shade(window, 0.88))
    light_roof, dark_roof = roof, shade(roof, 0.78)
    if ridge == "x":
        ym = (y0 + y1) / 2
        draw.polygon([P(x0, ym, h + rise), P(x1, ym, h + rise), P(x1, y0, h), P(x0, y0, h)], fill=dark_roof)
        draw.polygon([P(x1, y0, h), P(x1, y1, h), P(x1, ym, h + rise)], fill=wall_right)
        draw.polygon([P(x0 - 0.06, ym, h + rise), P(x1 + 0.06, ym, h + rise), P(x1 + 0.06, y1 + 0.08, h - 0.05),
                      P(x0 - 0.06, y1 + 0.08, h - 0.05)], fill=light_roof)
    else:
        xm = (x0 + x1) / 2
        draw.polygon([P(xm, y0, h + rise), P(xm, y1, h + rise), P(x0, y1, h), P(x0, y0, h)], fill=light_roof)
        draw.polygon([P(x0, y1, h), P(x1, y1, h), P(xm, y1, h + rise)], fill=wall_left)
        draw.polygon([P(xm, y0 - 0.06, h + rise), P(xm, y1 + 0.06, h + rise), P(x1 + 0.08, y1 + 0.06, h - 0.05),
                      P(x1 + 0.08, y0 - 0.06, h - 0.05)], fill=dark_roof)


def iso_shadow(draw, iso, x, y, r, fill):
    gx, gy = iso.p(x, y)
    R = r * iso.k
    draw.ellipse([gx - R * 0.95, gy - R * 0.5, gx + R * 0.95, gy + R * 0.5], fill=fill)


def iso_tree(draw, iso, x, y, h, r, leaf, light, trunk, shadow):
    iso_shadow(draw, iso, x + 0.1, y + 0.1, r, shadow)
    ground, top = iso.p(x, y), iso.p(x, y, h)
    draw.line([ground, top], fill=trunk, width=round(iso.k * 0.1))
    R = r * iso.k
    draw.ellipse(circle(top[0], top[1], R), fill=leaf)
    draw.ellipse([top[0] - R * 0.72, top[1] - R * 0.8, top[0] + R * 0.1, top[1] - R * 0.05], fill=light)


def iso_pine(draw, iso, x, y, h, r, leaf, light, trunk, shadow):
    iso_shadow(draw, iso, x + 0.1, y + 0.1, r * 0.8, shadow)
    R = r * iso.k
    draw.line([iso.p(x, y), iso.p(x, y, h * 0.3)], fill=trunk, width=round(iso.k * 0.1))
    for t0, f in ((0.2, 1.0), (0.45, 0.8), (0.68, 0.58)):
        base = iso.p(x, y, h * t0)
        top = iso.p(x, y, h * (t0 + 0.42))
        draw.polygon([top, (base[0] - R * f, base[1]), (base[0] + R * f, base[1])], fill=leaf)
        draw.polygon([top, (base[0] - R * f, base[1]), (base[0] - R * f * 0.1, base[1])], fill=light)


def iso_station(draw, iso, x, y, pole, b, body, vent, shadow):
    """Sensor box on a pole with an antenna. Returns the antenna tip."""
    P = iso.p
    iso_shadow(draw, iso, x + 0.08, y + 0.08, 0.22, shadow)
    draw.line([P(x, y, 0), P(x, y, pole)], fill=shade(body, 0.75), width=round(iso.k * 0.07))
    x0, x1, y0, y1, z0, z1 = x - b / 2, x + b / 2, y - b / 2, y + b / 2, pole, pole + b
    draw.polygon([P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)], fill=body)
    draw.polygon([P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)], fill=shade(body, 0.8))
    draw.polygon([P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)], fill=body)
    for i in range(3):
        z = z0 + b * (0.25 + 0.22 * i)
        draw.polygon([P(x0 + b * 0.18, y1, z), P(x1 - b * 0.18, y1, z), P(x1 - b * 0.18, y1, z + b * 0.08),
                      P(x0 + b * 0.18, y1, z + b * 0.08)], fill=vent)
    base = P(x1 - b * 0.15, y0 + b * 0.15, z1)
    tip = P(x1 - b * 0.15, y0 + b * 0.15, z1 + b * 0.9)
    draw.line([base, tip], fill=body, width=round(iso.k * 0.05))
    return tip


def waves(draw, tip, s, colour, count=2):
    cx, cy = tip
    for i in range(count):
        draw.arc(circle(cx, cy, s * (0.24 + 0.2 * i)), start=205, end=335, fill=colour, width=max(2, round(s * 0.06)))


def link_dots(a, b, lift, gap, steps=400):
    """Evenly spaced points on an upward arc from a to b, without the ends."""
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - lift)
    curve = []
    for i in range(steps + 1):
        t = i / steps
        curve.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * mid[0] + t * t * b[0],
                      (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * mid[1] + t * t * b[1]))
    dots, travelled = [], 0.0
    for p, q in zip(curve, curve[1:]):
        travelled += math.dist(p, q)
        if travelled >= gap:
            dots.append(q)
            travelled = 0.0
    return dots[1:-1]


def river_x(y):
    return 6.4 - 0.25 * y + 0.8 * math.sin(y * 0.75)


def app_image():
    """A floating piece of land with a village, a farm, a river and fields.
    Four sensor stations, at houses and out in the landscape, form a radio mesh."""
    width, height = 2000, 1400
    image = vertical_gradient((width, height), (206, 234, 244), (232, 246, 238))
    shadow_mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(shadow_mask).ellipse([260, 1250, 1740, 1370], fill=90)
    image.paste(Image.new("RGB", image.size, (120, 160, 150)), (0, 0), shadow_mask.filter(ImageFilter.GaussianBlur(40)))
    draw = ImageDraw.Draw(image)
    cloud(draw, 300, 260, 120, WHITE)
    cloud(draw, 1720, 330, 95, WHITE)

    n, thickness = 10, 0.75
    iso = Iso(1000, 290, 92)
    P = iso.p

    # the tile: grass on top, a grass edge and soil on the sides
    draw.polygon([P(0, n, 0), P(n, n, 0), P(n, n, -0.16), P(0, n, -0.16)], fill=(96, 166, 110))
    draw.polygon([P(n, 0, 0), P(n, n, 0), P(n, n, -0.16), P(n, 0, -0.16)], fill=(78, 144, 96))
    draw.polygon([P(0, n, -0.16), P(n, n, -0.16), P(n, n, -thickness), P(0, n, -thickness)], fill=(176, 128, 92))
    draw.polygon([P(n, 0, -0.16), P(n, n, -0.16), P(n, n, -thickness), P(n, 0, -thickness)], fill=(146, 104, 76))
    draw.polygon([P(0, 0), P(n, 0), P(n, n), P(0, n)], fill=(128, 196, 140))

    for (x0, x1, y0, y1), crop in (((7.4, 8.5, 0.4, 2.3), (210, 206, 120)), ((8.65, 9.7, 0.4, 2.3), (160, 204, 116)),
                                   ((7.4, 8.5, 2.45, 4.4), (150, 196, 110)), ((8.65, 9.7, 2.45, 4.4), (220, 190, 110))):
        draw.polygon([P(x0, y0), P(x1, y0), P(x1, y1), P(x0, y1)], fill=crop)
        for i in range(1, 6):
            row = y0 + (y1 - y0) * i / 6
            draw.line([P(x0 + 0.05, row), P(x1 - 0.05, row)], fill=shade(crop, 0.88), width=4)

    # river, with its cut in the front side
    half = 0.48
    ys = [i / 20 * n for i in range(21)]
    draw.polygon([P(river_x(y) - half, y) for y in ys] + [P(river_x(y) + half, y) for y in reversed(ys)],
                 fill=(96, 170, 220))
    draw.line([P(river_x(y) + 0.12, y) for y in ys], fill=(160, 210, 238), width=8)
    rx = river_x(n)
    draw.polygon([P(rx - half, n, 0), P(rx + half, n, 0), P(rx + half, n, -0.12), P(rx - half, n, -0.12)],
                 fill=(80, 150, 200))

    # path from the village over a bridge to the farm
    draw.line([P(x, y) for x, y in ((2.2, 2.4), (3.6, 4.6), (4.6, 5.6), (6.0, 6.2), (7.2, 6.6))],
              fill=(226, 212, 168), width=16, joint="curve")
    bx = river_x(5.75)
    draw.polygon([P(bx - 0.7, 5.5, 0.05), P(bx + 0.7, 5.8, 0.05), P(bx + 0.7, 6.1, 0.05), P(bx - 0.7, 5.8, 0.05)],
                 fill=(150, 104, 72))

    # everything standing on the tile, drawn back to front
    shadow, trunk = (108, 176, 122), (120, 90, 66)
    objects = []
    for x0, x1, y0, y1, h, rise, wall, roof, ridge in (
            (1.0, 2.1, 1.0, 1.8, 0.75, 0.45, (250, 244, 232), (204, 88, 66), "x"),
            (2.7, 3.5, 2.9, 3.9, 0.7, 0.42, (246, 238, 222), (90, 96, 110), "y"),
            (0.9, 1.8, 3.6, 4.5, 0.65, 0.4, (250, 244, 232), (186, 78, 58), "x"),
            (7.0, 8.4, 6.1, 7.3, 0.9, 0.6, (196, 74, 62), (88, 88, 98), "y"),
            (8.0, 9.0, 8.0, 8.8, 0.7, 0.42, (250, 244, 232), (204, 88, 66), "x")):
        objects.append((x1 + y1 - 0.4, partial(iso_house, draw, iso, x0, x1, y0, y1, h, rise, wall, roof,
                                               (176, 214, 232), ridge)))
    for x, y, h, r in ((0.5, 0.5, 1.0, 0.42), (3.3, 0.7, 0.9, 0.38), (4.2, 2.0, 1.1, 0.45), (0.5, 2.5, 0.9, 0.36),
                       (1.2, 6.3, 1.0, 0.42), (2.4, 9.0, 0.9, 0.4), (0.8, 8.3, 0.8, 0.34), (5.6, 9.4, 0.9, 0.36)):
        objects.append((x + y, partial(iso_tree, draw, iso, x, y, h, r, (70, 150, 96), (104, 182, 120), trunk, shadow)))
    for x, y in ((9.4, 5.2), (9.5, 6.3), (6.3, 8.6), (7.2, 9.4), (5.4, 0.4)):
        objects.append((x + y, partial(iso_pine, draw, iso, x, y, 1.3, 0.34, (54, 128, 84), (76, 152, 102), trunk,
                                       shadow)))
    tips = {}

    def place_station(key, x, y, pole):
        tips[key] = iso_station(draw, iso, x, y, pole, 0.42, WHITE, BRAND, shadow)

    for key, x, y, pole in (("village", 2.5, 1.55, 0.85), ("field", 8.57, 2.37, 0.95), ("meadow", 3.0, 7.6, 0.85),
                            ("farm", 6.3, 7.4, 0.9)):
        objects.append((x + y, partial(place_station, key, x, y, pole)))
    for _, paint in sorted(objects, key=lambda item: item[0]):
        paint()

    # radio waves and the dotted links between the stations
    for tip in tips.values():
        waves(draw, tip, 90, BRAND)
    for a, b in (("village", "field"), ("village", "meadow"), ("meadow", "farm"), ("farm", "field")):
        for x, y in link_dots(tips[a], tips[b], math.dist(tips[a], tips[b]) * 0.25, 30):
            draw.ellipse(circle(x, y, 8), fill=BRAND_DARK)
    return image


# --------------------------------------------------------- driver image parts

def gradient_image(size, stops, horizontal=True):
    """An image of the given size filled with a linear gradient through stops."""
    w, h = max(1, size[0]), max(1, size[1])
    n = w if horizontal else h
    colours = []
    for i in range(n):
        t = i / max(1, n - 1)
        colour = stops[-1][1]
        for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
            if t <= p1:
                colour = mix(c0, c1, 0 if p1 == p0 else max(0.0, (t - p0) / (p1 - p0)))
                break
        colours.append(colour)
    line = Image.new("RGB", (n, 1) if horizontal else (1, n))
    line.putdata(colours)
    return line.resize((w, h), Image.NEAREST)


def shaded(image, kind, geometry, stops, horizontal=True, radius=0):
    """Fills a polygon, ellipse or (rounded) rectangle with a gradient."""
    if kind == "polygon":
        xs, ys = [p[0] for p in geometry], [p[1] for p in geometry]
    else:
        xs, ys = [geometry[0], geometry[2]], [geometry[1], geometry[3]]
    x0, y0 = math.floor(min(xs)), math.floor(min(ys))
    x1, y1 = math.ceil(max(xs)) + 1, math.ceil(max(ys)) + 1
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    md = ImageDraw.Draw(mask)
    if kind == "polygon":
        md.polygon([(x - x0, y - y0) for x, y in geometry], fill=255)
    else:
        box = [geometry[0] - x0, geometry[1] - y0, geometry[2] - x0, geometry[3] - y0]
        if kind == "ellipse":
            md.ellipse(box, fill=255)
        else:
            md.rounded_rectangle(box, radius=radius, fill=255)
    image.paste(gradient_image(mask.size, stops, horizontal), (x0, y0), mask)


def arc_points(cx, cy, rx, ry, a0, a1, n=120):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def soft_shadow(image, box, strength, blur):
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).ellipse(box, fill=strength)
    image.paste(Image.new("RGB", image.size, (40, 44, 48)), (0, 0), mask.filter(ImageFilter.GaussianBlur(blur)))


STEEL = [(0, (112, 116, 121)), (0.32, (236, 238, 239)), (0.52, (204, 207, 210)), (1, (104, 108, 113))]
WHITE_PLASTIC = [(0, (178, 182, 186)), (0.28, (252, 252, 252)), (0.62, (240, 241, 242)), (1, (164, 168, 172))]
BLACK_RUBBER = [(0, (22, 23, 25)), (0.4, (78, 81, 86)), (1, (20, 21, 23))]


def driver_image():
    """An outdoor sensor station as a product shot: a multi-plate radiation
    shield for the temperature and humidity sensor, a weatherproof box with
    the electronics and a radio antenna, on a steel pole."""
    size = 2000
    image = Image.new("RGB", (size, size), WHITE)
    draw = ImageDraw.Draw(image)
    dx = 110
    px, pr = 1080 + dx, 42           # pole centre and radius
    top, base = 220, 1790

    soft_shadow(image, [px - 360, base - 20, px + 360, base + 70], 70, 28)
    draw = ImageDraw.Draw(image)

    # steel pole with a cap and a base plate
    shaded(image, "rect", [px - pr, top, px + pr, base], STEEL)
    shaded(image, "ellipse", [px - pr, top - 14, px + pr, top + 14], [(0, (60, 62, 66)), (1, (40, 42, 45))])
    shaded(image, "polygon", arc_points(px, base, 170, 38, 0, 180) + arc_points(px, base + 26, 170, 38, 180, 0),
           [(0, (96, 100, 104)), (0.4, (190, 193, 196)), (1, (90, 94, 98))])
    shaded(image, "ellipse", [px - 170, base - 38, px + 170, base + 38], [(0, (170, 174, 178)), (0.4, (226, 228, 230)),
                                                                          (1, (160, 164, 168))])
    shaded(image, "rect", [px - pr, base - 120, px + pr, base], STEEL)
    for bx in (-118, 118):
        draw.ellipse(circle(px + bx, base + 8, 13), fill=(86, 90, 94))

    # radiation shield on an arm
    sx, y0, rx, ry, gap, band, plates = 700 + dx, 330, 300, 62, 66, 30, 8
    arm_y = y0 + gap * 3
    shaded(image, "rect", [sx + rx * 0.5, arm_y - 18, px, arm_y + 18],
           [(0, (210, 212, 214)), (0.5, (150, 154, 158)), (1, (96, 100, 104))], horizontal=False)
    shaded(image, "rect", [px - pr - 8, arm_y - 40, px + pr + 8, arm_y + 40], STEEL, radius=10)
    for by in (arm_y - 22, arm_y + 22):
        draw.ellipse(circle(px + pr + 14, by, 11), fill=(90, 94, 98))
    last = y0 + gap * (plates - 1)
    core = [(sx - rx * 0.86, y0), (sx + rx * 0.86, y0)] + arc_points(sx, last, rx * 0.86, ry * 0.86, 0, 180)
    shaded(image, "polygon", core, [(0, (70, 74, 78)), (0.35, (140, 144, 148)), (1, (62, 65, 69))])
    for i in range(plates):
        y = y0 + gap * i
        if i < plates - 1:
            # the shadow under each plate makes the gaps look deep
            shaded(image, "polygon", arc_points(sx, y + band, rx * 0.86, ry * 0.86, 0, 180)
                   + arc_points(sx, y + band + 20, rx * 0.86, ry * 0.86, 180, 0),
                   [(0, (40, 43, 47)), (0.4, (72, 76, 80)), (1, (36, 39, 43))])
        shaded(image, "polygon", arc_points(sx, y, rx, ry, 0, 180) + arc_points(sx, y + band, rx, ry, 180, 0),
               WHITE_PLASTIC)
        draw.line(arc_points(sx, y + band, rx, ry, 0, 180), fill=(168, 172, 176), width=3)
    shaded(image, "ellipse", [sx - rx, y0 - ry, sx + rx, y0 + ry], [(0, (214, 217, 220)), (0.35, (255, 255, 255)),
                                                                 (1, (196, 200, 204))])
    shaded(image, "ellipse", [sx - rx * 0.45, y0 - ry * 0.45, sx + rx * 0.45, y0 + ry * 0.45],
           [(0, (236, 238, 240)), (0.4, (255, 255, 255)), (1, (222, 225, 228))])
    shaded(image, "rect", [sx - 22, y0 - 26, sx + 22, y0 + 2], [(0, (120, 124, 128)), (0.4, (220, 222, 224)),
                                                              (1, (110, 114, 118))])
    shaded(image, "ellipse", [sx - 22, y0 - 34, sx + 22, y0 - 18], [(0, (170, 174, 178)), (1, (230, 232, 234))])

    # weatherproof box, slightly turned, in front of the pole
    bx0, bx1, by0, by1, depth_x, depth_y = 860 + dx, 1250 + dx, 980, 1420, 90, -45
    cable = [(sx, last + ry + band - 6), (sx + 10, by1 + 170), (bx0 + 90, by1 + 52)]
    curve = []
    for i in range(61):
        t = i / 60
        curve.append(((1 - t) ** 2 * cable[0][0] + 2 * (1 - t) * t * cable[1][0] + t * t * cable[2][0],
                      (1 - t) ** 2 * cable[0][1] + 2 * (1 - t) * t * cable[1][1] + t * t * cable[2][1]))
    draw.line(curve, fill=(46, 48, 52), width=18, joint="curve")
    draw.line([(x - 4, y - 3) for x, y in curve], fill=(96, 100, 106), width=4, joint="curve")

    shaded(image, "polygon", [(bx1, by0), (bx1 + depth_x, by0 + depth_y), (bx1 + depth_x, by1 + depth_y), (bx1, by1)],
           [(0, (178, 182, 186)), (1, (150, 154, 158))])
    shaded(image, "polygon", [(bx0, by0), (bx0 + depth_x, by0 + depth_y), (bx1 + depth_x, by0 + depth_y), (bx1, by0)],
           [(0, (236, 238, 240)), (1, (250, 251, 252))])
    shaded(image, "rect", [bx0, by0, bx1, by1], [(0, (246, 247, 248)), (0.55, (232, 234, 236)), (1, (214, 217, 220))],
           radius=18)
    draw.rounded_rectangle([bx0 + 24, by0 + 24, bx1 - 24, by1 - 24], radius=22, outline=(196, 199, 202), width=5)
    for sx_, sy_ in ((bx0 + 52, by0 + 52), (bx1 - 52, by0 + 52), (bx0 + 52, by1 - 52), (bx1 - 52, by1 - 52)):
        shaded(image, "ellipse", [sx_ - 15, sy_ - 15, sx_ + 15, sy_ + 15], [(0, (150, 154, 158)), (1, (214, 217, 220))])
        draw.line([(sx_ - 9, sy_ + 6), (sx_ + 9, sy_ - 6)], fill=(110, 114, 118), width=4)
    # pressure vent on the side, status light on the front
    vx, vy = bx1 + depth_x / 2, (by0 + by1) / 2 + depth_y / 2
    shaded(image, "ellipse", [vx - 22, vy - 34, vx + 22, vy + 34], [(0, (90, 94, 98)), (1, (150, 154, 158))])
    glow_mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(glow_mask).ellipse(circle(bx1 - 80, by0 + 110, 26), fill=150)
    image.paste(Image.new("RGB", image.size, (120, 230, 160)), (0, 0), glow_mask.filter(ImageFilter.GaussianBlur(14)))
    draw = ImageDraw.Draw(image)
    draw.ellipse(circle(bx1 - 80, by0 + 110, 12), fill=(40, 190, 110))
    draw.ellipse(circle(bx1 - 84, by0 + 106, 4), fill=(200, 255, 220))
    # cable glands under the box
    for gx in (bx0 + 90, bx1 - 90):
        shaded(image, "rect", [gx - 30, by1, gx + 30, by1 + 26], BLACK_RUBBER)
        shaded(image, "rect", [gx - 20, by1 + 26, gx + 20, by1 + 56], BLACK_RUBBER, radius=6)
    # power cable down along the pole, held by two cable ties
    power = [(bx1 - 90, by1 + 56), (bx1 - 92, by1 + 110), (px + pr + 12, by1 + 200), (px + pr + 10, base - 40)]
    draw.line(power, fill=(46, 48, 52), width=16, joint="curve")
    draw.line([(x - 4, y) for x, y in power], fill=(96, 100, 106), width=4, joint="curve")
    for ty in (base - 110,):
        shaded(image, "rect", [px - pr - 4, ty - 9, px + pr + 26, ty + 9], [(0, (30, 31, 34)), (0.4, (84, 86, 90)),
                                                                        (1, (26, 27, 30))])

    # radio antenna on the top of the box
    ax, ay = bx1 - 10 + depth_x * 0.5, by0 + depth_y * 0.5
    shaded(image, "rect", [ax - 26, ay - 40, ax + 26, ay + 4], BLACK_RUBBER, radius=8)
    shaded(image, "ellipse", [ax - 30, ay - 70, ax + 30, ay - 20], BLACK_RUBBER)
    shaded(image, "rect", [ax - 20, ay - 380, ax + 20, ay - 50], BLACK_RUBBER, radius=20)
    for ry_ in (ay - 300, ay - 200):
        draw.line([(ax - 19, ry_), (ax + 19, ry_)], fill=(52, 54, 58), width=4)
    return image


def save(image, path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.resize(size, Image.LANCZOS).save(path, optimize=True)
    print(f"wrote {path.relative_to(ROOT)} {size[0]}x{size[1]}")


def main():
    app = app_image()
    for name, size in (("small", (250, 175)), ("large", (500, 350)), ("xlarge", (1000, 700))):
        save(app, ROOT / "assets" / "images" / f"{name}.png", size)

    driver = driver_image()
    for name, size in (("small", (75, 75)), ("large", (500, 500)), ("xlarge", (1000, 1000))):
        save(driver, ROOT / "drivers" / "sensebox" / "assets" / "images" / f"{name}.png", size)


if __name__ == "__main__":
    main()
