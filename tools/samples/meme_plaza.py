"""Sample package "meme_plaza": a small area with everything that an area can have,
and a character of its own.

    blender --background --python tools/samples/meme_plaza.py

It writes two .blend files to meme_plaza/source and the models and
textures to meme_plaza/game.  The scripts and the other files of the
package are written by hand.  Everything here is described in docs/making-areas.md
of the port.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shapes import (MODS, Canvas, Matrix, Rig, Shape, Vector, animated, bpy, camera, collection,   # noqa: E402
                    export, leg, marker, material, mix, np, ring, save, smooth, start, webfoot)

PACKAGE = os.path.join(MODS, "meme_plaza")
HALF = 14.0                     # the plane reaches from -14 to 14 metres
SUN = Vector((-0.42, -0.50, 0.76)).normalized()

INK, CREAM = (52, 44, 48), (250, 244, 226)
USAGE = {"NONCONTINUOUS": (86, 140, 204), "ONCE": (236, 190, 70), "ACTIVATE": (214, 84, 76),
         "ACTIVATEONCE": (226, 134, 58), "CONTINUOUS": (104, 176, 98)}


# ---------------------------------------------------------------------------
# Textures
# ---------------------------------------------------------------------------

def floor_picture():
    """Four by four metres of floor, with a line for every half metre."""
    c = Canvas(256, 256, (196, 214, 196))
    for i in range(2):
        c.rect(i * 128, (1 - i) * 128, i * 128 + 128, (1 - i) * 128 + 128, (214, 226, 204))
    for i in range(0, 257, 32):
        bold = i % 128 == 0
        for a, b in (((i, 0), (i, 256)), ((0, i), (256, i))):
            c.line(*a, *b, 3.0 if bold else 1.2, (138, 164, 150) if bold else (178, 198, 182))
    for x, y in ((10, 10), (138, 138)):
        c.text(x, y, "2 M", 1.4, (150, 176, 160))
    c.grain(0, 0, 256, 256, 0.012, 2, 2)
    return c.image("plaza_floor", 60)


PADS = {}


def pads_picture():
    """The plates on the floor. The small line is the kind of trap (its _Usage)."""
    c = Canvas(256, 256, (128, 128, 128))
    rows = (("EXIT", "NONCONTINUOUS"), ("STIRLING'S PLAN", "ONCE"), ("PAY RESPECTS", "ACTIVATE"),
            ("EGG COUNTER", "CONTINUOUS"), ("OPEN THE GATE", "ACTIVATEONCE"), ("SEE MY HOUSE", "NONCONTINUOUS"),
            ("START", ""), ("", ""))
    for i, (words, usage) in enumerate(rows):
        x, y = (i % 2) * 128, (i // 2) * 64
        base = USAGE.get(usage, (244, 238, 220))
        dark = tuple(v * 0.62 for v in base)
        c.rect(x, y, x + 128, y + 64, dark)
        c.rect(x + 3, y + 3, x + 125, y + 61, base)
        c.shade(x + 3, y + 3, x + 125, y + 61, lambda u, v: 1.10 - 0.16 * v)
        for k in range(0, 122, 12):
            c.polygon([(x + 3 + k, y + 3), (x + 9 + k, y + 3), (x + 6 + k, y + 9), (x + k, y + 9)], dark, 0.55)
            c.polygon([(x + 3 + k, y + 55), (x + 9 + k, y + 55), (x + 6 + k, y + 61), (x + k, y + 61)], dark, 0.55)
        size = min(2.4, 112 / max(1, len(words) * 6))
        c.text(x + 64, y + 28 - 3.5 * size - (4 if usage else 0), words, size, INK, centre=True)
        if usage:
            c.text(x + 64, y + 41, usage, 1.0, INK, 0.8, centre=True)
        PADS[words] = (x + 0.5, y + 0.5, x + 127.5, y + 63.5)
    return c.image("plaza_pads", 120)


SIGNS = {"eggs": (0, 0, 128, 96), "chart": (128, 0, 256, 96), "stone": (0, 96, 128, 160), "banner": (0, 160, 256, 208),
         "plan": (128, 96, 208, 160), "post": (208, 96, 256, 160), "back": (0, 208, 64, 256), "hen": (64, 208, 128, 256),
         "nest": (128, 208, 192, 256), "gold": (192, 208, 256, 256)}


def signs_picture():
    c = Canvas(256, 256, (150, 110, 74))

    def boards(box, colour, step):
        x0, y0, x1, y1 = box
        c.rect(*box, colour)
        for y in np.arange(y0, y1, step):
            c.line(x0, y, x1, y, 1.0, tuple(v * 0.72 for v in colour))
        c.grain(*box, 0.035, 12, 1)

    boards(SIGNS["eggs"], (196, 150, 98), 24)
    for i, words in enumerate(("ALL YOUR EGGS", "ARE BELONG", "TO US")):
        c.text(64.8, 16.8 + 24 * i, words, 1.5, (246, 226, 190), centre=True)
        c.text(64, 16 + 24 * i, words, 1.5, (96, 40, 36), centre=True)
    c.ellipse(110, 78, 7, 9, CREAM)
    c.ellipse(17, 78, 7, 9, CREAM)

    x, y = SIGNS["chart"][:2]                                   # a chart that only goes up
    c.rect(x, y, x + 128, y + 96, (28, 46, 74))
    for i in range(1, 8):
        c.line(x + i * 16, y, x + i * 16, y + 96, 0.6, (52, 78, 112))
        c.line(x, y + i * 12, x + 128, y + i * 12, 0.6, (52, 78, 112))
    line = [(6, 84), (22, 70), (34, 77), (50, 52), (62, 60), (84, 30), (94, 38), (112, 14)]
    c.lines([(x + a, y + b) for a, b in line], 4.2, (240, 132, 50))
    c.polygon([(x + 120, y + 4), (x + 118, y + 26), (x + 100, y + 10)], (240, 132, 50))
    c.text(x + 8, y + 8, "STONKS", 1.6, CREAM)
    c.text(x + 68, y + 84, "NOT ADVICE", 0.9, (150, 176, 206))

    x, y, x1, y1 = SIGNS["stone"]
    c.rect(x, y, x1, y1, (170, 168, 172))
    c.grain(x, y, x1, y1, 0.05, 2, 2)
    c.rect(x + 8, y + 8, x1 - 8, y1 - 8, (148, 146, 152))
    for i, (words, size) in enumerate((("THE LAST DOUGHNUT", 1.0), ("IT WAS ROUND", 1.0), ("IT WAS LOVED", 1.0))):
        c.text(x + 64, y + 15 + 13 * i, words, size, (64, 62, 72), centre=True)

    x, y, x1, y1 = SIGNS["banner"]
    c.rect(x, y, x1, y1, (170, 60, 66))
    c.rect(x, y + 3, x1, y + 6, (236, 200, 110))
    c.rect(x, y1 - 6, x1, y1 - 3, (236, 200, 110))
    c.text(128, y + 16, "SUCH PLAZA. VERY FLAT. WOW.", 1.45, CREAM, centre=True)

    x, y, x1, y1 = SIGNS["plan"]                                # Stirling's plan
    c.rect(x, y, x1, y1, (242, 234, 208))
    c.lines([(x + 8, y + 50), (x + 20, y + 30), (x + 34, y + 44), (x + 50, y + 22), (x + 62, y + 34)], 1.6, (60, 90, 160))
    c.lines([(x + 58, y + 10), (x + 70, y + 22)], 2.4, (196, 50, 50))
    c.lines([(x + 70, y + 10), (x + 58, y + 22)], 2.4, (196, 50, 50))
    c.ellipse(x + 8, y + 51, 3.4, 3.4, (60, 90, 160))
    c.text(x + 5, y + 5, "PLAN", 1.0, INK)
    c.text(x + 30, y + 54, "11 STEPS", 0.8, INK)

    boards(SIGNS["post"], (146, 106, 70), 16)
    boards(SIGNS["back"], (168, 124, 82), 12)
    x, y, x1, y1 = SIGNS["hen"]
    boards(SIGNS["hen"], (178, 78, 62), 8)
    c.ellipse(x + 32, y + 30, 13, 14, (44, 28, 28))
    c.rect(x + 19, y + 30, x + 45, y1, (44, 28, 28))
    x, y, x1, y1 = SIGNS["nest"]
    c.rect(x, y, x1, y1, (222, 190, 110))
    r = c.random
    for _ in range(130):
        a, b, t = r.uniform(x, x1), r.uniform(y, y1), r.uniform(0, math.pi)
        c.line(a, b, a + 9 * math.cos(t), b + 9 * math.sin(t), 0.9, ((250, 226, 150), (176, 140, 66))[r.integers(2)], 0.8)
    x, y, x1, y1 = SIGNS["gold"]
    c.rect(x - 1, y - 1, x1, y1, (244, 194, 52))
    c.shade(x, y, x1, y1, lambda u, v: 1.18 - 0.36 * v)
    c.glow(x + 40, y + 14, 12, 12, (255, 252, 220), 0.9)
    return c.image("plaza_signs")


PROPS = {"wood": (0, 0, 64, 32), "white": (64, 0, 128, 32), "stone": (0, 32, 64, 64), "icing": (64, 32, 128, 52), "sponge": (64, 52, 128, 72),
         "cloth": (0, 64, 64, 96), "glaze": (64, 72, 128, 96), "cocoa": (0, 96, 32, 128), "red": (32, 96, 64, 128), "stage": (64, 96, 128, 128)}


def props_picture():
    c = Canvas(128, 128, (160, 116, 76))
    for name, colour in (("wood", (166, 118, 74)), ("white", (236, 232, 222))):
        x0, y0, x1, y1 = PROPS[name]
        c.rect(x0, y0, x1, y1, colour)
        for y in range(y0, y1, 8):
            c.line(x0, y, x1, y, 1.0, tuple(v * 0.75 for v in colour))
        c.grain(x0, y0, x1, y1, 0.03, 9, 1)
    x0, y0, x1, y1 = PROPS["stone"]
    c.rect(x0, y0, x1, y1, (176, 172, 170))
    c.grain(x0, y0, x1, y1, 0.05, 2, 2)
    for y in (y0, y0 + 16):
        c.line(x0, y, x1, y, 1.2, (126, 122, 124))
        c.line(x0 + (16 if y == y0 else 48), y, x0 + (16 if y == y0 else 48), y + 16, 1.2, (126, 122, 124))
    x0, y0, x1, y1 = PROPS["sponge"]
    c.rect(x0, y0, x1, y1, (232, 190, 120))
    c.rect(x0, y0 + 8, x1, y0 + 11, (196, 60, 72))
    x0, y0, x1, y1 = PROPS["icing"]
    c.rect(x0, y0, x1, y1, (252, 244, 240))
    for x in range(x0, x1, 8):
        c.ellipse(x + 4, y1 - 1, 3.6, 6, (246, 196, 206))
    x0, y0, x1, y1 = PROPS["cloth"]
    c.rect(x0, y0, x1, y1, (246, 240, 230))
    for i in range(0, 64, 8):
        c.rect(x0 + i, y0, x0 + i + 4, y1, (204, 74, 74), 0.55)
        if i < 32:
            c.rect(x0, y0 + i, x1, y0 + i + 4, (204, 74, 74), 0.55)
    x0, y0, x1, y1 = PROPS["glaze"]                             # a doughnut: pink above, dough below
    c.rect(x0, y0, x1, y1, (218, 164, 96))
    c.rect(x0, y0, x1, y0 + 13, (238, 128, 168))
    for x in range(x0, x1, 10):
        c.ellipse(x + 5, y0 + 13, 4.6, 3.4, (238, 128, 168))
    r = c.random
    for _ in range(26):
        x, y, t = r.uniform(x0, x1), r.uniform(y0 + 1, y0 + 12), r.uniform(0, 3.1)
        c.line(x, y, x + 2.6 * math.cos(t), y + 2.6 * math.sin(t), 1.2, ((255, 250, 220), (110, 190, 220), (250, 210, 80))[r.integers(3)])
    c.rect(*PROPS["cocoa"], (112, 70, 48))
    c.rect(*PROPS["red"], (206, 66, 62))
    x0, y0, x1, y1 = PROPS["stage"]
    c.rect(x0, y0, x1, y1, (112, 76, 140))
    c.rect(x0, y1 - 7, x1, y1, (240, 204, 110))
    for x in range(x0 + 4, x1, 8):
        c.ellipse(x, y1 - 3.5, 1.8, 1.8, (255, 250, 220))
    return c.image("plaza_props", 200)


def fire_pictures(count=4):
    """The same flame a moment later each time. What is black here is transparent."""
    out = []
    for f in range(count):
        c = Canvas(64, 64, (255, 170, 40))
        t = 2 * math.pi * f / count
        h = 1 - c.y / 64                                        # 0 at the bottom
        sway = 32 + 5 * h * np.sin(h * 6 + t) + 2.5 * h * np.sin(h * 13 - 2 * t)
        half = (15 + 7 * np.sin(np.clip(h * 1.5, 0, 1) * math.pi)) * np.clip(1.04 - h, 0, 1) ** 0.75
        half = half * (1 + 0.16 * np.sin(h * 17 - t * 2))
        d = np.abs(c.x - sway) / np.maximum(half, 0.01)
        for edge, top, colour in ((1.0, 1.0, (222, 70, 30)), (0.78, 0.80, (244, 128, 36)), (0.54, 0.56, (252, 194, 60)), (0.30, 0.34, (255, 246, 190))):
            c.put((d < edge * np.clip(1.15 - h / top, 0, 1) ** 0.5) if edge < 1 else d < 1, colour)
        spark = (c.x - (14 + 9 * f)) ** 2 + (c.y - (22 - 5 * f)) ** 2 < 4
        c.put(spark, (255, 214, 90))
        out.append(c.image("plaza_fire_%d" % (f + 1), 12, solid=(d < 1) | spark))
    return out


# ---------------------------------------------------------------------------
# The area
# ---------------------------------------------------------------------------

def light(n, p):
    """Baked light for flat parts: the sun from the south-west and a little sky."""
    k = 0.60 + 0.34 * max(0.0, n.dot(SUN)) + 0.08 * max(0.0, n.z)
    return (min(1, k * 1.02), min(1, k), min(1, k * 0.97))


def turn(x, y, facing, z=0.0):
    """A place that looks to the given side: 0 north, 90 east."""
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(-math.radians(facing), 4, "Z")


def build_area():
    coll = collection("Meme_Plaza")
    sub = {}
    for name in ("Ground", "Things", "Traps", "Regions", "Places", "Cameras"):
        sub[name] = bpy.data.collections.new(name)
        coll.children.link(sub[name])
    ground = material("plaza_floor", floor_picture())
    pads, signs, props = material("plaza_pads", pads_picture()), material("plaza_signs", signs_picture()), material("plaza_props", props_picture())
    fire = animated("plaza_fire", fire_pictures(), 9)
    solid_things = []           # (x, y, radius) for the shadows on the floor

    def thing(name, shape, mats, smoothly=False, where="Things", origin=(0, 0, 0)):
        return shape.object(name, mats, sub[where], smooth=smoothly, origin=origin, lit=True)

    # ---- things

    s = Shape(128, 128)                                         # the edge
    for i in range(int(HALF)):                                  # stones of two metres, so that the texture fits
        a, b = -HALF + 2 * i, -HALF + 2 * i + 2
        for k in (-HALF, HALF - .3):
            s.block((a, k, 0), (b, k + .3, .35), {"": PROPS["stone"], "Z": (0, 32, 64, 48)}, light=light, sides="yYZ")
            s.block((k, a, 0), (k + .3, b, .35), {"": PROPS["stone"], "Z": (0, 32, 32, 64)}, light=light, sides="xXZ")
    thing("Curb", s, [props])

    def table(name, x, y, w, d, h, cloth=None):
        s = Shape(128, 128)
        s.block((x - w / 2, y - d / 2, h - .06), (x + w / 2, y + d / 2, h), PROPS[cloth or "wood"], light=light)
        for i in (-1, 1):
            for k in (-1, 1):
                a, b = x + i * (w / 2 - .08), y + k * (d / 2 - .08)
                s.block((a - .035, b - .035, 0), (a + .035, b + .035, h - .06), (0, 0, 8, 32), light=light, sides="xXyY")
        solid_things.append((x, y, max(w, d) * .75))
        return thing(name, s, [props])

    # Aunt Millie's cake
    table("Cake_Table", -8.4, -6, .8, 1.5, .74, "cloth")
    s = Shape(128, 128)
    s.tube([ring(.74, .24, .24, -6, -8.4), ring(.88, .24, .24, -6, -8.4)], PROPS["sponge"], 14, colour=(.86, .84, .82))
    s.tube([ring(.88, .25, .25, -6, -8.4), ring(.94, .25, .25, -6, -8.4), ring(.96, .22, .22, -6, -8.4)], PROPS["icing"], 14, top=True, colour=(.98, .96, .95))
    for k in range(5):
        a = 2 * math.pi * k / 5
        x, y = -8.4 + .14 * math.cos(a), -6 + .14 * math.sin(a)
        s.block((x - .012, y - .012, .95), (x + .012, y + .012, 1.05), PROPS["red"], light=light, sides="xXyYZ")
    thing("Cake", s, [props])

    # Roger's corner: a table with a mug, and three small fires
    table("Cocoa_Table", -8.5, 1.3, .7, .7, .60)
    s = Shape(128, 128)
    s.tube([ring(.60, .05, .05, 1.2, -8.45), ring(.70, .055, .055, 1.2, -8.45)], PROPS["red"], 8, colour=(.9, .88, .86))
    s.tube([ring(.690, .055, .055, 1.2, -8.45), ring(.691, .050, .050, 1.2, -8.45)], PROPS["cocoa"], 8, top=True, colour=(.95, .92, .9))
    thing("Mug", s, [props])
    for i, (x, y, size) in enumerate(((-8.3, 2.9, 1.0), (-10.4, 2.1, 1.35), (-9.7, -.7, .8))):
        s = Shape(64, 64)
        s.quad(((size / 2, 0, 0), (-size / 2, 0, 0), (-size / 2, 0, size), (size / 2, 0, size)), (0, 0, 64, 64))
        o = thing("-Flame%02d" % (i + 1), s, [fire], origin=(0, 0, 0))
        o.location, o.webfoot.billboard = (x, y, .01), "UPRIGHT"        # its +Y side turns to the camera

    # The monument of the last doughnut
    x, y = -3.6, 3.2
    s = Shape(256, 256)
    face = SIGNS["stone"]
    s.block((x - .62, y - .42, 0), (x + .62, y + .42, .22), (4, 98, 124, 110), light=light, sides="xXyYZ")
    s.block((x - .45, y - .30, .22), (x + .45, y + .30, 1.02), {"y": face, "": (2, 98, 60, 104)}, light=light, sides="xXyYZ")
    thing("Monument", s, [signs])
    solid_things.append((x, y, .95))
    s = Shape(128, 128)
    n, big, small = 14, .20, .085                               # the doughnut stands upright
    x0, y0, x1, y1 = PROPS["glaze"]

    def at(i, k):
        a, b = 2 * math.pi * i / n, 2 * math.pi * k / 8
        r = big + small * math.cos(b)
        return (x + r * math.sin(a), y - small * math.sin(b), 1.30 - r * math.cos(a))
    for i in range(n):
        for k in range(8):
            q = [at(i, k), at(i + 1, k), at(i + 1, k + 1), at(i, k + 1)]
            m = Vector(q[0]) * .5 + Vector(q[2]) * .5
            a = 2 * math.pi * (i + .5) / n
            out = (m - Vector((x + big * math.sin(a), y, 1.30 - big * math.cos(a)))).normalized()
            v = [y0 + 1 + (y1 - y0 - 2) * (.5 - .5 * math.sin(2 * math.pi * j / 8)) for j in (k, k + 1)]
            u = [x0 + (x1 - x0) * j / n for j in (i, i + 1)]
            index = [s.vert(p) for p in q]
            s.face(index, ((u[0], v[0]), (u[1], v[0]), (u[1], v[1]), (u[0], v[1])), 0, light(out, m))
            if (Vector(q[1]) - Vector(q[0])).cross(Vector(q[3]) - Vector(q[0])).dot(out) < 0:
                s.flip(len(s.faces) - 1)
    thing("Last_Doughnut", s, [props])

    # Signs. Kit reads them from the front (-Y before they are turned).
    def board(name, picture, x, y, facing, w, h, low, thick=.06):
        s, t = Shape(256, 256), turn(x, y, facing + 180)
        for i in (-1, 1):
            s.block((i * w * .36 - .05, thick / 2, 0), (i * w * .36 + .05, thick / 2 + .08, low + h * .9), SIGNS["post"], turn=t, light=light, sides="xXyYZ")
        s.block((-w / 2, -thick / 2, low), (w / 2, thick / 2, low + h), {"y": SIGNS[picture], "": (4, 212, 60, 224), "Y": SIGNS["back"]}, turn=t, light=light)
        solid_things.append((x, y, w * .45))
        return thing(name, s, [signs])
    board("Egg_Sign", "eggs", 8.8, -2.3, 270, 1.6, 1.2, .55)
    board("Chart", "chart", 0, 12.9, 180, 3.6, 2.4, .7)
    board("Plan_Board", "plan", 9.0, 8.9, 235, 1.1, .9, .75)

    # The stage
    s = Shape(128, 128)
    s.tube([ring(0, 2.3, 2.3, 10), ring(.12, 2.3, 2.3, 10)], (66, 122, 126, 127), 24, colour=(.95, .93, .9))
    s.tube([ring(.119, 2.3, 2.3, 10), ring(.12, 2.25, 2.25, 10)], (66, 98, 126, 118), 24, top=True, colour=(1, 1, 1))
    thing("Stage", s, [props], origin=(0, 10, 0))
    s = Shape(256, 256)
    s.block((-2.4, 11.95, 3.25), (2.4, 12.0, 4.0), {"y": SIGNS["banner"], "Y": SIGNS["banner"], "": (2, 166, 6, 200)}, light=light)
    for i in (-1, 1):
        s.block((i * 2.45 - .06, 11.9, 0), (i * 2.45 + .06, 12.02, 4.1), SIGNS["post"], light=light, sides="xXyYZ")
    thing("Banner", s, [signs])

    # The chicken coop: a fence with a gate, straw, a hen house and a nest
    ax, bx, ay, by = 9.8, 13.4, -.8, 3.8
    s = Shape(128, 128)

    def fence(x0, y0, x1, y1, name=None):
        s = Shape(128, 128)
        n = max(1, round(math.hypot(x1 - x0, y1 - y0) / .3))
        for i in range(n + 1):
            x, y = mix(x0, x1, i / n), mix(y0, y1, i / n)
            s.block((x - .035, y - .035, 0), (x + .035, y + .035, 1.0), (64, 0, 72, 32), light=light, sides="xXyYZ")
        for z in (.30, .75):
            s.block((min(x0, x1) - .025, min(y0, y1) - .025, z), (max(x0, x1) + .025, max(y0, y1) + .025, z + .08), (64, 0, 128, 8), light=light)
        return s
    gate = (1.0, 2.2)
    for k, line in enumerate(((ax, ay, bx, ay), (bx, ay, bx, by), (bx, by, ax, by), (ax, by, ax, gate[1]), (ax, gate[0], ax, ay))):
        thing("Fence%02d" % (k + 1), fence(*line), [props])
    thing("Gate", fence(ax, gate[0], ax, gate[1]), [props])
    s = Shape(256, 256)
    s.quad(((ax, ay, .012), (bx, ay, .012), (bx, by, .012), (ax, by, .012)), SIGNS["nest"], colour=(.92, .9, .86))
    thing("-Straw", s, [signs])
    s = Shape(256, 256)
    hx, hy = 12.75, .1
    s.block((hx - .5, hy - .6, 0), (hx + .5, hy + .6, .95), {"x": SIGNS["hen"], "": (66, 210, 126, 218)}, light=light, sides="xXyY")
    for i in (-1, 1):                                           # two halves of a roof, and the ends below it
        a, b = (hx + i * .62, hy - .7, .88), (hx + i * .62, hy + .7, .88)
        c, d = (hx, hy + .7, 1.42), (hx, hy - .7, 1.42)
        s.quad((a, b, c, d) if i > 0 else (b, a, d, c), (4, 212, 60, 252), colour=light(Vector((i * .66, 0, .75)), None))
    for i in (-1, 1):
        e = [s.vert(p) for p in ((hx - .5, hy + i * .6, .95), (hx + .5, hy + i * .6, .95), (hx, hy + i * .6, 1.40))]
        s.face(e if i < 0 else e[::-1], ((66, 217), (126, 217), (96, 210)), 0, light(Vector((0, i, 0)), None))
    thing("Hen_House", s, [signs])
    s = Shape(256, 256)
    s.tube([ring(.0, .30, .30, 2.9, 12.5), ring(.16, .36, .36, 2.9, 12.5), ring(.20, .28, .28, 2.9, 12.5), ring(.10, .16, .16, 2.9, 12.5)],
           SIGNS["nest"], 10, top=True, colour=(.9, .88, .84))
    thing("Nest", s, [signs], True)
    s = Shape(256, 256)                                         # Item_...: Kit can take it
    s.tube([ring(.13, .05, .05, 2.9, 12.5), ring(.18, .10, .10, 2.9, 12.5), ring(.25, .105, .105, 2.9, 12.5), ring(.33, .07, .07, 2.9, 12.5), ring(.37, .03, .03, 2.9, 12.5)],
           (194, 210, 254, 254), 10, bottom=True, top=.01, colour=(1, 1, 1))
    thing("Item_Meme_Plaza_Egg", s, [signs], True, origin=(12.5, 2.9, .13))

    # ---- traps: boxes that the game never draws, and a plate on the floor for most of them

    def trap(name, x, y, w, d, words=None, h=1.6, facing=0):
        s = Shape()
        s.block((-w / 2, -d / 2, 0), (w / 2, d / 2, h), (0, 0, 8, 8))
        o = s.object("Trap_" + name, [], sub["Traps"], smooth=False)
        o.location, o.display_type = (x, y, 0), "WIRE"
        if words:
            plate("-Plate_" + name, x, y, w, d, words, facing)

    def plate(name, x, y, w, d, words, facing=0):
        s, t = Shape(256, 256), turn(x, y, facing)
        if facing % 180:
            w, d = d, w
        s.quad([t @ Vector(p) for p in ((-w / 2, -d / 2, .02), (w / 2, -d / 2, .02), (w / 2, d / 2, .02), (-w / 2, d / 2, .02))], PADS[words])
        thing(name, s, [pads], where="Ground")
    trap("Exit", 0, -12.6, 2.6, 1.3, "EXIT", facing=180)
    trap("Plan", 5.4, 8.2, 1.2, 2.4, "STIRLING'S PLAN", facing=90)
    trap("Respects", -3.6, 1.9, 2.2, 1.1, "PAY RESPECTS")
    trap("Eggs", -3.4, -5.6, 2.6, 1.3, "EGG COUNTER")
    trap("Gate", 8.75, 2.5, 1.1, 2.2, "OPEN THE GATE", facing=90)
    trap("House", 3.4, -5.6, 2.6, 1.3, "SEE MY HOUSE")
    trap("Corner", 12.9, 12.9, 1.2, 1.2)
    plate("-Plate_Start", 0, -10, 2.2, 1.1, "START")

    # ---- regions: solid and invisible, because of the question mark

    def region(name, lo, hi):
        s = Shape()
        s.block(lo, hi, (0, 0, 8, 8))
        s.object("?" + name, [], sub["Regions"], smooth=False).display_type = "WIRE"
    region("Wall_North", (-HALF - .5, HALF - .3, 0), (HALF + .5, HALF + .2, 3))
    region("Wall_South", (-HALF - .5, -HALF - .2, 0), (HALF + .5, -HALF + .3, 3))
    region("Wall_East", (HALF - .3, -HALF, 0), (HALF + .2, HALF, 3))
    region("Wall_West", (-HALF - .2, -HALF, 0), (-HALF + .3, HALF, 3))
    region("Fire", (-8.7, 2.6, 0), (-7.9, 3.2, .95))
    for x, y, r in ((-10.4, 2.1, .4), (-9.7, -.7, .3)):
        region("Hot%d" % round(-x * 10), (x - r, y - r, 0), (x + r, y + r, 1))

    # ---- the plane, with shadows below the things

    s = Shape(256, 256)
    step = 1.0

    def shade(x, y):
        k = 1.0 - 0.10 * smooth(max(abs(x), abs(y)), 8, HALF)
        for a, b, r in solid_things:
            k = min(k, 1 - 0.34 * (1 - smooth(math.hypot(x - a, y - b), r * .55, r * 1.35)))
        return (k, k, k)
    n = round(2 * HALF / step)
    for i in range(n):
        for k in range(n):
            x, y = -HALF + i * step, -HALF + k * step
            p = [(x, y), (x + step, y), (x + step, y + step), (x, y + step)]
            u, v = (x * 64) % 256, (-y * 64) % 256
            s.face([s.vert((a, b, 0)) for a, b in p], ((u, v), (u + 64, v), (u + 64, v - 64), (u, v - 64)), 0, [shade(a, b) for a, b in p])
    thing("Plane", s, [ground], where="Ground")

    # ---- places and cameras

    place = {"Entry01": (0, -10, 0, 0), "Entry_Stage": (0, 6.4, 0, 0),
             "Spawn_MemeBot": (0, 10, .12, 180), "Spawn_AuntMillie": (-9.4, -6, 0, 90), "Spawn_Roger": (-9.3, .9, 0, 90),
             "Spawn_Ruthie": (-9.0, 8, 0, 90), "Spawn_Pigeon": (-7.4, 8.5, 0, 200), "Spawn_Charlie": (9.0, -6, 0, 270),
             "Spawn_Hendrick": (8.7, -.3, 0, 270), "Spawn_Stirling": (8.0, 8.2, 0, 270), "Spawn_Hen1": (11.2, .3, 0, 60), "Spawn_Hen2": (11.4, 3.0, 0, 200),
             "Waypoint_Charge1": (6.4, 5.2, 0, 150), "Waypoint_Charge2": (8.4, 4.2, 0, 120), "Waypoint_Hen1": (11.9, 1.6, 0, 0),
             "Waypoint_Hen2": (10.6, 1.9, 0, 0), "Waypoint_Table": (-7.3, -6, 0, 270)}
    for name, (x, y, z, facing) in place.items():
        marker(name, x, y, z, facing, sub["Places"])
    camera("Camera_Default", (0, -15, 2.4), (0, -10, 1.3), sub["Cameras"])
    camera("Camera_Tower", (-11.5, -12.5, 9.5), (1.0, 1.0, 0), sub["Cameras"])
    camera("Camera_Stage", (1.5, 6.6, 1.5), (-.1, 10, .95), sub["Cameras"])
    camera("Camera_Coop", (4.6, 1.0, 2.7), (10.6, 2.6, .5), sub["Cameras"])
    camera("Camera_Fire", (-5.6, -.4, 1.5), (-9.3, 1.3, .8), sub["Cameras"])
    camera("Camera_Table", (-6.0, -4.3, 1.55), (-9.0, -6.2, .95), sub["Cameras"])
    return coll


# ---------------------------------------------------------------------------
# MemeBot
# ---------------------------------------------------------------------------

def bot_pictures():
    c = Canvas(128, 128, (164, 176, 184))
    steel, dark, rivet = (164, 176, 184), (96, 106, 118), (206, 214, 220)
    c.shade(0, 0, 128, 128, lambda u, v: 1.06 - 0.12 * v)
    # body: front 0-64, 0-64; the other sides 64-128, 0-64
    for x in (0, 64):
        c.lines([(x + 2, 2), (x + 62, 2), (x + 62, 62), (x + 2, 62), (x + 2, 2)], 1.6, dark)
        for i in range(7):
            for y in (6, 58):
                c.ellipse(x + 8 + i * 8, y, 1.3, 1.3, rivet)
    c.rect(10, 12, 54, 30, (44, 56, 66))
    c.lines([(13, 26), (20, 22), (26, 24), (34, 18), (40, 20), (51, 14)], 1.8, (120, 230, 130))
    c.text(32, 34, "MEMEBOT", 0.9, INK, centre=True)
    for i, colour in enumerate(((220, 76, 66), (244, 196, 70), (92, 176, 104))):
        c.ellipse(18 + i * 14, 48, 4.4, 4.4, dark)
        c.ellipse(18 + i * 14, 47.6, 3.4, 3.4, colour)
    for y in range(18, 50, 6):
        c.line(78, y, 114, y, 2.0, dark)
    # limbs 0-32, 64-128; brass 32-64, 64-96; rubber 32-64, 96-128; red 64-96, 64-96; head 64-128, 96-128
    c.rect(0, 64, 32, 128, (138, 150, 160))
    for y in range(66, 128, 5):
        c.line(0, y, 32, y, 1.4, dark)
    c.rect(32, 64, 64, 96, (206, 164, 84))
    c.shade(32, 64, 64, 96, lambda u, v: 1.15 - 0.3 * v)
    c.rect(32, 96, 64, 128, (74, 70, 78))
    c.rect(64, 64, 96, 96, (214, 72, 66))
    c.glow(84, 72, 8, 8, (255, 220, 210), 0.9)
    c.rect(96, 64, 128, 96, steel)
    for i in range(4):
        c.line(102 + i * 6, 70, 102 + i * 6, 90, 2, dark)
    c.lines([(65, 97), (127, 97), (127, 127), (65, 127), (65, 97)], 1.4, dark)
    body = c.image("memebot", 120)
    faces = []
    for shut in (False, True):
        c = Canvas(64, 64, steel)
        c.rect(3, 3, 61, 61, dark)
        c.rect(5, 5, 59, 59, (30, 50, 60))
        glow = (150, 246, 200)
        for x in (21, 43):
            if shut:
                c.line(x - 7, 27, x + 7, 27, 3, glow)
            else:
                c.rect(x - 6, 17, x + 6, 34, glow)
                c.rect(x - 1 , 22, x + 4, 30, (30, 50, 60))
        c.lines([(16, 42), (22, 48), (32, 50), (42, 48), (48, 42)], 3.2, glow)
        for y in range(6, 60, 3):
            c.line(5, y, 59, y, 0.7, (20, 36, 46), 0.45)
        faces.append(c.image("memebot_face_%d" % (2 if shut else 1), 40))
    return body, faces


BOT = {"Body": ((0, 0, .50), (0, 0, .88), None), "Head": ((0, 0, .90), (0, 0, 1.22), "Body"), "Antenna": ((0, 0, 1.22), (0, 0, 1.42), "Head")}
for _s, _x in ((".L", -1), (".R", 1)):
    BOT |= {"UpperArm" + _s: ((_x * .245, 0, .82), (_x * .27, 0, .63), "Body"), "LowerArm" + _s: ((_x * .27, 0, .63), (_x * .27, 0, .42), "UpperArm" + _s),
            "UpperLeg" + _s: ((_x * .11, 0, .50), (_x * .11, 0, .29), "Body"), "LowerLeg" + _s: ((_x * .11, 0, .29), (_x * .11, 0, .08), "UpperLeg" + _s),
            "Foot" + _s: ((_x * .11, 0, .08), (_x * .11, .14, .03), "LowerLeg" + _s)}


def build_bot():
    coll = collection("MemeBot")
    rig = Rig("MemeBot_Skeleton", BOT, coll)
    body, faces = bot_pictures()
    mats = [material("MemeBot", body), animated("MemeBot_Face", [faces[0]] * 9 + [faces[1]], 5)]
    s = Shape(128, 128)
    side, limb, brass, rubber, red, head = (64, 0, 128, 64), (1, 65, 31, 127), (33, 65, 63, 95), (33, 97, 63, 127), (65, 65, 95, 95), (64, 96, 128, 128)
    s.block((-.21, -.15, .48), (.21, .15, .88), {"Y": (0, 0, 64, 64), "Z": (98, 66, 126, 94), "z": (98, 66, 126, 94), "": side}, "Body")
    s.tube([ring(.88, .07, .07), ring(.94, .07, .07)], rubber, 8, "Head")
    s.block((-.18, -.14, .93), (.18, .14, 1.22), {"": head}, "Head", sides="xXyzZ")
    s.size = 64, 64
    s.block((-.18, -.14, .93), (.18, .14, 1.22), (0, 0, 64, 64), "Head", sides="Y", mat=1)
    s.size = 128, 128
    for x in (-1, 1):                                           # ears
        s.block((x * .20 - .025, -.05, 1.02), (x * .20 + .025, .05, 1.13), brass, "Head")
    s.tube([ring(1.21, .012, .012), ring(1.36, .008, .008)], rubber, 5, lambda x, y, z: {"Antenna": 1.0})
    s.tube([ring(1.35, .012, .012), ring(1.365, .032, .032), ring(1.395, .040, .040), ring(1.425, .030, .030), ring(1.44, .008, .008)], red, 8, "Antenna", bottom=True, top=True)
    for m, x in ((".L", -1), (".R", 1)):
        ua, la, ul, ll, ft = ("%s%s" % (b, m) for b in ("UpperArm", "LowerArm", "UpperLeg", "LowerLeg", "Foot"))

        def arm(x_, y, z):
            k = smooth(.67 - z, 0, .08)
            return {ua: 1 - k, la: k}
        s.block((x * .245 - .05, -.06, .76), (x * .245 + .05, .06, .88), brass, ua)
        s.tube([ring(.46, .035, .035, 0, x * .27), ring(.60, .037, .037, 0, x * .27), ring(.66, .037, .037, 0, x * .265), ring(.78, .037, .037, 0, x * .25)], limb, 8, arm)
        s.block((x * .27 - .05, -.045, .41), (x * .27 + .05, .045, .47), brass, la)
        for i in (-1, 1):                                       # a hand with two fingers
            s.block((x * .27 + i * .035 - .013, -.03, .32), (x * .27 + i * .035 + .013, .03, .42), rubber, la)

        def shin(x_, y, z):
            k = smooth(.33 - z, 0, .08)
            return {ul: 1 - k, ll: k}
        s.tube([ring(.07, .042, .042, 0, x * .11), ring(.26, .042, .042, 0, x * .11), ring(.32, .042, .042, 0, x * .11), ring(.50, .042, .042, 0, x * .11)], limb, 8, shin)
        s.block((x * .11 - .075, -.08, 0), (x * .11 + .075, .16, .085), {"": rubber, "Z": brass}, ft)
    s.object("MemeBot", mats, coll, rig.obj, smooth=False)
    box = Shape()                                               # in Kit's way, and what a click has to hit; the question mark hides it
    box.block((-.27, -.17, 0), (.27, .17, 1.24), (0, 0, 8, 8))
    box.object("?Collision", [], coll, smooth=False).display_type = "WIRE"

    def feet(r=(0, .082, 0), l=(0, .082, 0), up=0.0, wide=0.0):
        a = {"hip": (0, .50 + up), "upper": .21, "lower": .21}
        return leg(".R", *r, out=-wide, **a) | leg(".L", *l, out=wide, **a)

    def clip(name, length, step, pose):
        rig.clip(name, {1 + f: pose((f % length) / length) for f in range(0, length + 1, step)})
    tau = 2 * math.pi

    def stand(t):
        w = math.sin(tau * t)
        return feet(up=-.006) | {"Body@": (0, 0, -.006), "Head": (0, 0, 9 * math.sin(tau * t) * smooth(abs(w), .3, .9)), "Antenna": (0, 9 * math.sin(tau * 3 * t), 0),
                                 "UpperArm.L": (3 * w, -5, 0), "UpperArm.R": (-3 * w, 5, 0), "LowerArm.L": (12, 0, 0), "LowerArm.R": (12, 0, 0)}

    def walk(t):
        def foot(k):
            k %= 1
            return (mix(.15, -.15, k * 2), .082, 0) if k < .5 else (mix(-.15, .15, k * 2 - 1), .082 + .07 * math.sin(math.pi * (k * 2 - 1)), 0)
        c = math.cos(tau * t)
        return feet(foot(t), foot(t + .5), -.026) | {"Body@": (0, 0, -.026 + .012 * abs(math.sin(tau * t))), "Body": (-2, 4 * math.sin(tau * t), 4 * c), "Head": (0, -3 * math.sin(tau * t), -4 * c),
                                                     "Antenna": (0, -14 * math.sin(tau * t), 0), "UpperArm.L": (24 * c, -4, 0), "UpperArm.R": (-24 * c, 4, 0), "LowerArm.L": (22, 0, 0), "LowerArm.R": (22, 0, 0)}

    def wave(t):
        on = smooth(t, 0, .15) * (1 - smooth(t, .85, 1))
        return feet(up=-.006) | {"Body@": (0, 0, -.006), "Body": (0, -4 * on, 0), "Head": (4 * on, 6 * on, 0), "Antenna": (0, 10 * on * math.sin(tau * 4 * t), 0),
                                 "UpperArm.R": (0, 5 - 125 * on, 0), "LowerArm.R": (12 * (1 - on), -on * (28 + 26 * math.sin(tau * 4 * t)), 0), "UpperArm.L": (0, -5, 0), "LowerArm.L": (12, 0, 0)}

    def dance(t):
        """Four steps to the side and the arms going round."""
        beat = math.sin(tau * 4 * t)
        side = math.sin(tau * t)
        lift = lambda k: (0, .082 + .10 * max(0.0, k), 0)
        up = -.030 - .024 * math.cos(tau * 4 * t)
        return feet(lift(math.sin(tau * 2 * t)), lift(-math.sin(tau * 2 * t)), up, 0) | {
            "Body@": (0, 0, up), "Body": (0, 9 * math.sin(tau * 2 * t), 26 * side), "Head": (6 * beat, -12 * math.sin(tau * 2 * t), -10 * side), "Antenna": (12 * beat, 16 * math.sin(tau * 2 * t), 0),
            "UpperArm.L": (40 + 40 * math.sin(tau * 2 * t), 10, 0), "LowerArm.L": (80 + 10 * beat, 0, 0),
            "UpperArm.R": (40 - 40 * math.sin(tau * 2 * t), -10, 0), "LowerArm.R": (80 - 10 * beat, 0, 0)}
    clip("MemeBot_walk", 24, 2, walk)
    clip("MemeBot_wave", 60, 2, wave)
    clip("MemeBot_dance", 80, 2, dance)
    clip("MemeBot_stand", 90, 3, stand)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 91
    export(coll, os.path.join(PACKAGE, "game", "actors", "meme_plaza_bot"))
    webfoot.assign_action(rig.obj, bpy.data.actions["MemeBot_stand"])
    bpy.context.scene.frame_set(1)


def map_picture(path):
    """The picture for Kit's map: the plaza from above, 4:3 like those of the game."""
    s = bpy.context.scene
    s.render.engine, s.display.shading.light, s.display.shading.color_type = "BLENDER_WORKBENCH", "FLAT", "TEXTURE"
    s.view_settings.view_transform = "Standard"
    s.render.resolution_x, s.render.resolution_y = 512, 384
    s.world = bpy.data.worlds.new("Sky")
    s.world.color = tuple(webfoot.to_linear(c / 255) for c in (174, 222, 255))
    for o in s.objects:
        o.hide_render = o.display_type == "WIRE"        # traps and regions
    above = camera("Map", (0, -29, 26), (0, -1.1, 0), angle=33)
    s.camera, s.render.filepath, s.render.image_settings.file_format = above, path, "PNG"
    s.render.image_settings.color_mode = "RGB"
    bpy.ops.render.render(write_still=True)
    s.render.filepath = "//../ui/plaza.png"        # no path of this computer in the file
    bpy.data.objects.remove(above)


def main():
    start()
    build_bot()
    save(os.path.join(PACKAGE, "source", "memebot.blend"))
    start()
    coll = build_area()
    export(coll, os.path.join(PACKAGE, "game", "areas", "meme_plaza"), "meme_plaza")
    map_picture(os.path.join(PACKAGE, "ui", "plaza.png"))
    bpy.context.scene.camera = bpy.data.objects["Camera_Tower"]
    save(os.path.join(PACKAGE, "source", "meme_plaza.blend"))


if __name__ == "__main__":
    main()
