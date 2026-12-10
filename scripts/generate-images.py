#!/usr/bin/env python3
"""Generates the App Store and driver PNG images with Pillow.

Usage: python3 scripts/generate-images.py   (from the app root)

App images:    250x175, 500x350, 1000x700  (isometric landscape: houses and
               sensor stations linked by radio)
Driver images: 75x75, 500x500, 1000x1000   (sensor kit in a patch of grass, on white)
Everything is drawn at 2x the largest size and scaled down for smooth edges.
"""

import math
import random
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


def blurred(image, paint, colour, blur):
    """Pastes a colour through a blurred mask that paint(draw) fills in."""
    mask = Image.new("L", image.size, 0)
    paint(ImageDraw.Draw(mask))
    image.paste(Image.new("RGB", image.size, colour), (0, 0), mask.filter(ImageFilter.GaussianBlur(blur)))


def tint(image, polygon, colour, alpha):
    """Lays a see-through colour over a polygon, like tinted plastic."""
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).polygon(polygon, fill=alpha)
    image.paste(Image.new("RGB", image.size, colour), (0, 0), mask)


class Camera:
    """Orthographic view from above: yaw turns the boxes, elevation tilts the view."""

    def __init__(self, ox, oy, k, elevation=35, yaw=25):
        e, t = math.radians(elevation), math.radians(yaw)
        self.ox, self.oy, self.k = ox, oy, k
        self.xv = (math.cos(t), math.sin(t) * math.sin(e))
        self.yv = (-math.sin(t), math.cos(t) * math.sin(e))
        self.zv = math.cos(e)
        self.flat = math.sin(e)  # height / width of a horizontal circle

    def p(self, x, y, z=0.0):
        return (self.ox + self.k * (x * self.xv[0] + y * self.yv[0]),
                self.oy + self.k * (x * self.xv[1] + y * self.yv[1] - z * self.zv))


SHIELD_WHITE = [(0, (192, 192, 206)), (0.3, (253, 253, 255)), (0.66, (240, 240, 247)), (1, (178, 178, 196))]
GREY_BOX = (222, 224, 222)
PCB_GREEN = (36, 128, 76)


def radiation_shield(image, cam, x, y, radius, height, plates):
    """Stacked white plates that keep sun and rain off the temperature sensor."""
    draw = ImageDraw.Draw(image)
    cx, cy = cam.p(x, y)
    rx = radius * cam.k
    ry = rx * cam.flat

    def level(z):
        return cy - z * cam.k * cam.zv

    def band(z0, z1, r):
        return arc_points(cx, level(z1), r, r * cam.flat, 0, 180) + arc_points(cx, level(z0), r, r * cam.flat, 180, 0)

    # mounting bracket with fins at the back right
    shaded(image, "rect", [cx + rx * 0.7, level(height - 0.5), cx + rx * 1.06, level(0.6)],
           [(0, (226, 226, 236)), (1, (180, 180, 198))])
    # foot ring
    shaded(image, "polygon", band(0, 0.32, rx * 1.06), SHIELD_WHITE)
    for a in (40, 90, 140):
        px_ = cx + rx * 1.06 * math.cos(math.radians(a))
        py_ = level(0.12) + ry * 1.06 * math.sin(math.radians(a))
        draw.rectangle([px_ - 9, py_ - 9, px_ + 9, py_ + 5], fill=(96, 96, 108))
    # dark core seen between the plates
    first, cap = 0.42, height - 0.8
    spacing = (cap - first) / (plates - 1)
    core = [(cx - rx * 0.9, level(cap)), (cx + rx * 0.9, level(cap))] + arc_points(cx, level(first), rx * 0.9,
                                                                                    ry * 0.9, 0, 180)
    shaded(image, "polygon", core, [(0, (104, 104, 120)), (0.35, (150, 150, 166)), (1, (96, 96, 112))])
    for i in range(plates - 1):
        z = first + i * spacing
        shaded(image, "polygon", band(z, z + spacing * 0.64, rx), SHIELD_WHITE)
        draw.line(arc_points(cx, level(z + spacing * 0.64), rx * 0.995, ry * 0.995, 15, 165),
                  fill=(255, 255, 255), width=3)
        # fin of the bracket sticking out between the plates
        fy = level(z + spacing * 0.9)
        draw.polygon([(cx + rx * 0.98, fy - 10), (cx + rx * 1.2, fy - 2), (cx + rx * 1.2, fy + 8), (cx + rx * 0.98, fy + 8)],
                     fill=(232, 232, 242))
        draw.line([(cx + rx * 0.98, fy + 8), (cx + rx * 1.2, fy + 8)], fill=(170, 170, 188), width=3)
    # domed cap
    shaded(image, "polygon", band(cap, height - 0.25, rx * 1.02), SHIELD_WHITE)
    dome = arc_points(cx, level(height - 0.25), rx * 1.02, ry * 1.02, 180, 360)
    dome = [(x_, y_ - (level(height - 0.25) - level(height)) * math.sin(math.acos(max(-1, min(1, (x_ - cx) / (rx * 1.02))))))
            for x_, y_ in dome]
    shaded(image, "polygon", dome + arc_points(cx, level(height - 0.25), rx * 1.02, ry * 1.02, 0, 180),
           [(0, (222, 222, 234)), (0.38, (255, 255, 255)), (1, (206, 206, 222))])
    shaded(image, "ellipse", [cx - rx * 0.62, level(height) - ry * 0.2, cx + rx * 0.2, level(height) + ry * 0.7],
           [(0, (248, 248, 252)), (0.5, (255, 255, 255)), (1, (244, 244, 250))])
    return cx, level(first)


def enclosure(image, cam, box, lid, body, lid_side, lid_colour, lid_alpha, screw, contents):
    """A junction box with a see-through lid; contents(draw) paints what is inside."""
    x0, x1, y0, y1, h = box
    P = cam.p
    hb = h - lid
    shaded(image, "polygon", [P(x0, y1, 0), P(x1, y1, 0), P(x1, y1, hb), P(x0, y1, hb)],
           [(0, shade(body, 1.04)), (1, shade(body, 0.94))])
    shaded(image, "polygon", [P(x1, y0, 0), P(x1, y1, 0), P(x1, y1, hb), P(x1, y0, hb)],
           [(0, shade(body, 0.78)), (1, shade(body, 0.7))])

    # inside, seen through the lid: rim, inner walls, floor, then the contents
    top = [P(x0, y0, h), P(x1, y0, h), P(x1, y1, h), P(x0, y1, h)]
    w, floor = 0.14, 0.25
    layer = Image.new("RGB", image.size, shade(body, 1.05))
    ld = ImageDraw.Draw(layer)
    ld.polygon([P(x0 + w, y0 + w, floor), P(x1 - w, y0 + w, floor), P(x1 - w, y0 + w, h), P(x0 + w, y0 + w, h)],
               fill=shade(body, 0.9))
    ld.polygon([P(x0 + w, y0 + w, floor), P(x0 + w, y1 - w, floor), P(x0 + w, y1 - w, h), P(x0 + w, y0 + w, h)],
               fill=shade(body, 0.78))
    ld.polygon([P(x0 + w, y0 + w, floor), P(x1 - w, y0 + w, floor), P(x1 - w, y1 - w, floor), P(x0 + w, y1 - w, floor)],
               fill=shade(body, 0.95))
    contents(ld)
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).polygon(top, fill=255)
    image.paste(layer, (0, 0), mask)

    # the lid: tinted top with a frame and a glare, tinted sides, screws
    tint(image, top, lid_colour, lid_alpha)
    tint(image, [P(x0, y1, hb), P(x1, y1, hb), P(x1, y1, h), P(x0, y1, h)], lid_side, 220)
    tint(image, [P(x1, y0, hb), P(x1, y1, hb), P(x1, y1, h), P(x1, y0, h)], shade(lid_side, 0.85), 220)
    glare = [P(x0 + (x1 - x0) * 0.18, y0 + 0.05, h), P(x0 + (x1 - x0) * 0.34, y0 + 0.05, h),
             P(x0 + (x1 - x0) * 0.2, y1 - 0.05, h), P(x0 + (x1 - x0) * 0.04, y1 - 0.05, h)]
    tint(image, glare, WHITE, 70)
    draw = ImageDraw.Draw(image)
    inset = 0.2
    draw.polygon([P(x0 + inset, y0 + inset, h), P(x1 - inset, y0 + inset, h), P(x1 - inset, y1 - inset, h),
                  P(x0 + inset, y1 - inset, h)], outline=shade(lid_side, 0.8), width=5)
    draw.line([P(x0, y1, h), P(x1, y1, h), P(x1, y0, h)], fill=shade(lid_side, 1.12), width=4)
    draw.line([P(x0, y1, hb), P(x1, y1, hb), P(x1, y0, hb)], fill=shade(body, 0.62), width=4)
    for sx_, sy_ in ((x0 + 0.24, y0 + 0.24), (x1 - 0.24, y0 + 0.24), (x1 - 0.24, y1 - 0.24), (x0 + 0.24, y1 - 0.24)):
        cx, cy = P(sx_, sy_, h)
        r = cam.k * 0.1
        draw.ellipse([cx - r, cy - r * 0.75, cx + r, cy + r * 0.75], fill=screw)
        if screw[0] > 100:
            draw.line([(cx - r * 0.55, cy), (cx + r * 0.55, cy)], fill=shade(screw, 0.6), width=4)
            draw.line([(cx, cy - r * 0.45), (cx, cy + r * 0.45)], fill=shade(screw, 0.6), width=4)


def gland(image, centre, r, axis=(-0.42, 0.52)):
    """A cable gland sticking out of a wall towards the viewer. Returns the cable exit."""
    draw = ImageDraw.Draw(image)
    cx, cy = centre
    ex, ey = cx + axis[0] * r * 1.1, cy + axis[1] * r * 1.1
    draw.polygon([(cx - r * 0.9, cy), (cx + r * 0.9, cy), (ex + r * 0.8, ey), (ex - r * 0.8, ey)], fill=(196, 198, 196))
    draw.ellipse([cx - r * 1.1, cy - r, cx + r * 1.1, cy + r], fill=(206, 208, 206))
    shaded(image, "ellipse", [ex - r * 0.85, ey - r * 0.8, ex + r * 0.85, ey + r * 0.8],
           [(0, (176, 178, 176)), (0.4, (236, 238, 236)), (1, (168, 170, 168))])
    draw.ellipse([ex - r * 0.42, ey - r * 0.4, ex + r * 0.42, ey + r * 0.4], fill=(40, 42, 44))
    return ex, ey


def curve_points(points, steps=60):
    """A smooth curve through a start point, control points and an end point."""
    n = len(points) - 1
    out = []
    for i in range(steps + 1):
        t = i / steps
        x = y = 0.0
        for j, (px_, py_) in enumerate(points):
            b = math.comb(n, j) * (1 - t) ** (n - j) * t ** j
            x += b * px_
            y += b * py_
        out.append((x, y))
    return out


def cable(draw, points, width, colour=(34, 36, 38), shine=(92, 96, 100)):
    pts = curve_points(points)
    draw.line(pts, fill=colour, width=width, joint="curve")
    draw.line([(x - width * 0.18, y - width * 0.18) for x, y in pts], fill=shine, width=max(2, width // 5),
              joint="curve")


def blade(draw, x, y, h, lean, w, colour):
    draw.polygon([(x - w / 2, y), (x + lean * 0.35 - w * 0.2, y - h * 0.55), (x + lean, y - h),
                  (x + lean * 0.35 + w * 0.2, y - h * 0.55), (x + w / 2, y)], fill=colour)


def daisy(draw, x, y, r, petal=(255, 255, 255), heart=(248, 196, 40), squash=0.62, petals=11):
    for i in range(petals):
        a = 2 * math.pi * i / petals
        pts = []
        for j in range(16):
            t = 2 * math.pi * j / 16
            px_, py_ = r * (0.55 + 0.45 * math.cos(t)), r * 0.2 * math.sin(t)
            pts.append((x + px_ * math.cos(a) - py_ * math.sin(a), y + (px_ * math.sin(a) + py_ * math.cos(a)) * squash))
        draw.polygon(pts, fill=petal)
    draw.ellipse([x - r * 0.3, y - r * 0.3 * squash, x + r * 0.3, y + r * 0.3 * squash], fill=heart)


def buttercup(draw, x, y, r):
    for i in range(5):
        a = 2 * math.pi * i / 5 - math.pi / 2
        draw.ellipse(circle(x + r * 0.45 * math.cos(a), y + r * 0.45 * math.sin(a) * 0.7, r * 0.42),
                     fill=(250, 208, 36))
    draw.ellipse(circle(x, y, r * 0.22), fill=(214, 160, 20))


def clover(draw, x, y, r, colour=(84, 158, 74)):
    for a in (-90, 30, 150):
        ax, ay = x + r * 0.55 * math.cos(math.radians(a)), y + r * 0.55 * math.sin(math.radians(a)) * 0.65
        draw.ellipse([ax - r * 0.5, ay - r * 0.36, ax + r * 0.5, ay + r * 0.36], fill=colour)


def driver_image():
    """A senseBox-style sensor kit standing in a patch of grass on a white
    background: radiation shield, main box with the electronics under a clear
    lid, and a fine dust sensor box with its air tube."""
    size = 2000
    image = Image.new("RGB", (size, size), WHITE)
    cam = Camera(806, 1210, 160)
    P = cam.p
    rng = random.Random(7)
    greens = [(86, 158, 70), (108, 176, 80), (72, 140, 62), (128, 188, 92), (96, 168, 74)]

    # a patch of meadow under the kit
    gcx, gcy = P(1.4, 0.6)
    grx, gry = 860, 320
    patch = []
    for i in range(72):
        a = 2 * math.pi * i / 72
        wobble = 1 + 0.05 * math.sin(a * 5 + 1) + 0.03 * math.sin(a * 11)
        patch.append((gcx + grx * wobble * math.cos(a), gcy + gry * wobble * math.sin(a)))
    blurred(image, lambda d: d.polygon([(x, y + 30) for x, y in patch], fill=90), (150, 170, 150), 30)
    shaded(image, "polygon", patch, [(0, (150, 200, 108)), (0.55, (124, 186, 92)), (1, (98, 164, 80))],
           horizontal=False)
    draw = ImageDraw.Draw(image)
    for _ in range(420):
        a = rng.uniform(0, 2 * math.pi)
        d = math.sqrt(rng.uniform(0, 1)) * 0.92
        x, y = gcx + grx * d * math.cos(a), gcy + gry * d * math.sin(a)
        blade(draw, x, y, rng.uniform(14, 34), rng.uniform(-8, 8), 5, rng.choice(greens))
    # tall grass behind the kit
    for i in range(70):
        a = math.pi + math.pi * i / 69
        x = gcx + grx * 0.97 * math.cos(a) + rng.uniform(-14, 14)
        y = gcy + gry * 0.97 * math.sin(a) + rng.uniform(0, 14)
        blade(draw, x, y, rng.uniform(60, 150), rng.uniform(-40, 40), rng.uniform(9, 14), rng.choice(greens))
    for x, y, h, lean in ((gcx - 760, gcy - 70, 420, -60), (gcx - 700, gcy - 140, 340, 30), (gcx + 720, gcy - 160, 380, 50),
                          (gcx + 800, gcy - 80, 300, 80)):
        blade(draw, x, y, h, lean, 12, (96, 160, 74))
        for k in range(6):
            sx_, sy_ = x + lean * (0.75 + k * 0.05), y - h * (0.72 + k * 0.05)
            draw.ellipse([sx_ - 7, sy_ - 12, sx_ + 7, sy_ + 12], fill=(170, 160, 96))

    # contact shadows on the grass
    sh_col = (70, 124, 58)
    blurred(image, lambda d: d.ellipse([P(-1.9, -1.8)[0] - 190, P(-1.9, -1.8)[1] - 60, P(-1.9, -1.8)[0] + 230,
                                        P(-1.9, -1.8)[1] + 90], fill=170), sh_col, 22)
    blurred(image, lambda d: d.polygon([P(1.0, -2.6), P(5.6, -2.6), P(5.6, -0.1), P(1.0, -0.1)], fill=170), sh_col, 24)
    blurred(image, lambda d: d.polygon([P(0.6, 0.9), P(3.4, 0.9), P(3.4, 3.6), P(0.6, 3.6)], fill=170), sh_col, 24)

    # radiation shield with the temperature and humidity sensor
    shield_x, shield_y = -2.1, -2.0
    shield_foot = radiation_shield(image, cam, shield_x, shield_y, 1.05, 4.0, 10)

    # main box with the microcontroller under a clear lid
    def main_contents(d):
        board, sensor = 1.3, 1.75
        for sx_, sy_ in ((1.6, -2.2), (4.0, -2.2), (1.6, -1.0), (4.0, -1.0)):
            d.line([P(sx_, sy_, 0.27), P(sx_, sy_, board)], fill=(250, 250, 250), width=10)
        d.polygon([P(1.4, -2.35, board), P(4.2, -2.35, board), P(4.2, -0.85, board), P(1.4, -0.85, board)],
                  fill=PCB_GREEN)
        d.polygon([P(1.4, -0.85, board), P(4.2, -0.85, board), P(4.2, -0.85, board - 0.06), P(1.4, -0.85, board - 0.06)],
                  fill=(24, 92, 54))
        for cx_, cy_, sw, sh_ in ((1.8, -2.1, 0.55, 0.45), (2.7, -1.5, 0.4, 0.4), (1.8, -1.35, 0.3, 0.3)):
            d.polygon([P(cx_, cy_, board), P(cx_ + sw, cy_, board), P(cx_ + sw, cy_ + sh_, board),
                       P(cx_, cy_ + sh_, board)], fill=(30, 32, 34))
        d.polygon([P(1.5, -1.05, board), P(2.5, -1.05, board), P(2.5, -0.9, board), P(1.5, -0.9, board)],
                  fill=(240, 240, 232))
        for colour, off in (((220, 60, 50), 0.0), ((60, 110, 220), 0.12), ((240, 200, 50), 0.24), ((245, 245, 245), 0.36)):
            d.line(curve_points([P(3.0, -1.1 - off, board), P(3.6, -1.0 - off, board + 0.3), P(4.4, -1.6 - off, sensor)]),
                   fill=colour, width=6)
        for sx_, sy_ in ((3.9, -2.1), (4.9, -2.1), (4.9, -1.2)):
            d.line([P(sx_, sy_, board), P(sx_, sy_, sensor)], fill=(250, 250, 250), width=9)
        d.polygon([P(3.8, -2.25, sensor), P(5.0, -2.25, sensor), P(5.0, -1.1, sensor), P(3.8, -1.1, sensor)],
                  fill=(52, 156, 92))
        d.polygon([P(4.25, -1.85, sensor), P(4.55, -1.85, sensor), P(4.55, -1.55, sensor), P(4.25, -1.55, sensor)],
                  fill=(28, 30, 32))
        d.polygon([P(3.9, -1.3, sensor), P(4.9, -1.3, sensor), P(4.9, -1.18, sensor), P(3.9, -1.18, sensor)],
                  fill=(236, 236, 228))

    enclosure(image, cam, (1.0, 5.4, -2.6, -0.2, 2.2), 0.42, GREY_BOX, (214, 222, 226), (226, 236, 240), 70,
              (196, 198, 200), main_contents)
    draw = ImageDraw.Draw(image)
    main_gland = gland(image, P(4.2, -0.2, 1.0), 34)
    # cable from the shield, splitting into coloured wires at the gland
    cable(draw, [shield_foot, (shield_foot[0] + 60, shield_foot[1] + 260), (main_gland[0] - 420, main_gland[1] + 140),
                 (main_gland[0] - 90, main_gland[1] + 10)], 20)
    for i, colour in enumerate(((210, 56, 48), (246, 200, 48), (60, 110, 220), (245, 245, 245), (34, 36, 38))):
        d0 = (main_gland[0] - 92, main_gland[1] + 10)
        draw.line(curve_points([d0, (d0[0] + 40, d0[1] - 30 + i * 12), (main_gland[0] - 10, main_gland[1] - 6 + i * 4)],
                               20), fill=colour, width=6)
    second_gland = gland(image, P(3.65, -0.2, 0.75), 30)
    cable(draw, [second_gland, (second_gland[0] - 40, second_gland[1] + 120), P(1.9, 0.9, 0.9)], 18)

    # fine dust sensor box with a smoked lid and an air tube
    def dust_contents(d):
        fz = 0.27
        top_z = 1.05
        d.polygon([P(0.95, 1.25, top_z), P(2.85, 1.25, top_z), P(2.85, 3.0, top_z), P(0.95, 3.0, top_z)],
                  fill=(36, 38, 40))
        d.polygon([P(0.95, 3.0, fz), P(2.85, 3.0, fz), P(2.85, 3.0, top_z), P(0.95, 3.0, top_z)], fill=(24, 25, 27))
        d.polygon([P(1.25, 1.55, top_z), P(2.55, 1.55, top_z), P(2.55, 2.7, top_z), P(1.25, 2.7, top_z)],
                  fill=(196, 200, 204))
        cx_, cy_ = P(2.2, 1.85, top_z)
        d.ellipse([cx_ - 30, cy_ - 20, cx_ + 30, cy_ + 20], fill=(60, 62, 66))
    enclosure(image, cam, (0.6, 3.4, 0.9, 3.6, 1.9), 0.48, GREY_BOX, (78, 82, 88), (60, 64, 70), 120, (28, 28, 30),
              dust_contents)
    draw = ImageDraw.Draw(image)
    tube_start = gland(image, P(3.4, 2.2, 0.85), 30, axis=(0.9, 0.24))
    tube = curve_points([tube_start, (tube_start[0] + 120, tube_start[1] + 30), (tube_start[0] + 200, tube_start[1] + 150)])
    draw.line(tube, fill=(212, 214, 220), width=34, joint="curve")
    draw.line([(x - 6, y - 4) for x, y in tube], fill=(246, 248, 252), width=12, joint="curve")
    knock = P(1.4, 3.6, 0.7)
    draw.ellipse([knock[0] - 46, knock[1] - 40, knock[0] + 46, knock[1] + 40], outline=shade(GREY_BOX, 0.82), width=5)

    # grass and flowers in front of the kit
    for i in range(110):
        a = math.pi * i / 109
        x = gcx + grx * 0.98 * math.cos(a) + rng.uniform(-14, 14)
        y = gcy + gry * 0.98 * math.sin(a) + rng.uniform(-10, 6)
        blade(draw, x, y, rng.uniform(30, 80), rng.uniform(-24, 24), rng.uniform(8, 12), rng.choice(greens))
    for x, y in ((gcx - 520, gcy + 170), (gcx + 520, gcy + 210), (gcx + 140, gcy + 300), (gcx - 640, gcy - 40)):
        clover(draw, x, y, 30)
    for x, y, r in ((gcx - 420, gcy + 230, 38), (gcx - 330, gcy + 280, 30), (gcx + 380, gcy + 260, 36),
                    (gcx + 700, gcy + 80, 32), (gcx - 700, gcy + 60, 34), (gcx + 60, gcy + 320, 28)):
        daisy(draw, x, y, r)
    for x, y, r in ((gcx - 560, gcy + 120, 24), (gcx + 600, gcy + 170, 26), (gcx - 250, gcy + 300, 22),
                    (gcx + 260, gcy + 320, 22)):
        buttercup(draw, x, y, r)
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
        save(driver, ROOT / "drivers" / "opensensemap" / "assets" / "images" / f"{name}.png", size)


if __name__ == "__main__":
    main()
