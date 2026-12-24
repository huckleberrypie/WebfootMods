"""Sample package "detective_kit": another model, texture and set of clips for Kit.

    blender --background --python tools/samples/detective_kit.py

It writes detective_kit/source/detective_kit.blend and the files in
detective_kit/game/actors/kit.  Everything is made here; nothing comes
from the game.  What the game expects from Kit: docs/making-characters.md of the port.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shapes import (MODS, Canvas, Matrix, Rig, Shape, Vector, collection, export, leg, material,   # noqa: E402
                    mix, ring, save, smooth, start)

PACKAGE = os.path.join(MODS, "detective_kit")

SKIN, HAIR = (242, 196, 160), (232, 192, 104)
COAT, COAT_DARK, LINE = (201, 164, 112), (166, 128, 82), (112, 82, 52)
LEATHER, HAT, BAND = (104, 62, 38), (128, 90, 58), (62, 40, 34)
SCARF, BOOT, STOCKING = (190, 42, 46), (92, 54, 36), (236, 228, 208)

# Parts of the texture: x0, y0, x1, y1
HEAD, BODY, SLEEVE = (0, 0, 256, 88), (0, 88, 160, 200), (160, 88, 208, 168)
SKIN_BOX, LEG, HAIR_BOX = (210, 90, 222, 166), (224, 88, 256, 168), (0, 200, 96, 256)
CROWN, BRIM, SCARF_BOX = (96, 200, 192, 228), (96, 228, 192, 256), (192, 168, 256, 200)
BOOT_BOX, GLASS, BRASS, DARK = (192, 200, 240, 256), (241, 201, 255, 215), (241, 217, 255, 229), (241, 231, 255, 243)


# ---------------------------------------------------------------------------
# Texture
# ---------------------------------------------------------------------------

def paint():
    c = Canvas(256, 256, COAT)

    # Hair: strands
    x0, y0, x1, y1 = HAIR_BOX
    c.rect(*HAIR_BOX, HAIR)
    r = c.random
    for _ in range(90):
        x, y, light = r.uniform(x0, x1), r.uniform(y0 - 20, y1), r.random() < 0.55
        c.line(x, y, x + r.uniform(-1.5, 1.5), y + r.uniform(14, 40), r.uniform(0.7, 1.6),
               (250, 218, 138) if light else (196, 148, 66), 0.5)
    c.rect(x1, y0, x1 + 1, y1, HAT)
    c.shade(x0, y0, x1, y1, lambda u, v: 1.04 - 0.16 * smooth_all(v))

    # Head: a strip around it. The nose is at x = 128, the back of the head at both ends.
    c.rect(*HEAD, SKIN)
    c.shade(*HEAD, lambda u, v: 1.03 - 0.10 * abs(u - 0.5) * 2 - 0.10 * (v > 0.8) * (v - 0.8) * 5)
    c.glow(128 - 27, 53, 13, 9, (232, 128, 112), 0.55)
    c.glow(128 + 27, 53, 13, 9, (232, 128, 112), 0.55)
    for s in (-1, 1):
        x = 128 + s * 16.5
        c.ellipse(x, 40, 6.8, 7.0, (250, 248, 244))
        c.ellipse(x - s * 0.8, 40.6, 4.4, 5.4, (70, 116, 172))
        c.ellipse(x - s * 0.8, 41, 2.5, 3.4, (28, 34, 52))
        c.ellipse(x - s * 0.8 - 1.4, 38.6, 1.3, 1.5, (255, 255, 255))
        c.lines([(x - 7.6, 37.5), (x - 4, 33.4), (x + 1, 32.4), (x + 5, 33.8), (x + 7.6, 37.8)], 2.0, (92, 56, 40))
        c.lines([(x - 5, 46.6), (x, 47.6), (x + 5, 46.6)], 0.8, (206, 146, 118))
        b = 26.0
        c.lines([(x - s * 7, b + 1.4), (x, b - 1.2), (x + s * 7.4, b + 1.4)], 2.2, (178, 134, 70))
        c.ellipse(128 + s * 2.3, 54.6, 1.0, 0.8, (196, 130, 104))
    c.lines([(128 - 3, 50), (128 - 3.4, 53.6)], 0.9, (222, 166, 134))
    c.lines([(128 - 9.5, 62.4), (128 - 5, 65.0), (128, 65.8), (128 + 5, 65.0), (128 + 9.5, 61.4)], 1.9, (176, 72, 70))
    c.lines([(128 - 4, 69.4), (128 + 4, 69.4)], 1.0, (222, 164, 136))
    for x, y in ((-10, 52), (-14, 55), (-7, 56), (-18, 51), (10, 52), (14, 55), (7, 56), (18, 51), (-3, 47), (4, 48)):
        c.ellipse(128 + x, y, 0.8, 0.8, (206, 140, 98))
    for x in (56, 200):                     # ears
        c.ellipse(x, 46, 5, 8, (232, 178, 142))
        c.ellipse(x, 46, 2.6, 5, (208, 146, 114))

    # Coat: a strip around the body from the collar (top) to the hem. The front is at x = 80.
    x0, y0, x1, y1 = BODY
    c.rect(*BODY, COAT)
    c.shade(x0, y0, x1, y1, lambda u, v: 0.97 + 0.05 * abs((u * 2 % 1) - 0.5) * 2)
    belt = 134
    c.shade(x0, belt, x1, y1, lambda u, v: 1 + 0.07 * (0.2 + v) * _wave(u * 9 + 0.18 * _wave(v * 1.3)))
    c.shade(x0, y1 - 14, x1, y1, lambda u, v: 1 - 0.13 * v)
    c.polygon([(66, 88), (94, 88), (80, 113)], (244, 240, 230))           # blouse
    c.polygon([(63, 88), (69, 88), (81, 112), (77, 119), (57, 104), (64, 101)], COAT_DARK)  # lapels
    c.polygon([(97, 88), (91, 88), (79, 112), (83, 119), (103, 104), (96, 101)], COAT_DARK)
    c.lines([(63, 88), (57, 104), (77, 119)], 1.0, LINE)
    c.lines([(97, 88), (103, 104), (83, 119)], 1.0, LINE)
    c.line(86, 116, 86, 200, 1.1, LINE)                                 # the edge of the front
    for y in (122, 147, 160, 173):                                      # two rows of buttons
        for x in (72.5, 92):
            c.ellipse(x, y, 2.3, 2.3, LINE)
            c.ellipse(x - 0.3, y - 0.3, 1.6, 1.6, (136, 96, 58))
            c.ellipse(x - 0.7, y - 0.8, 0.6, 0.6, (222, 188, 140))
    for x in (46, 106):                                                 # pockets
        c.rect(x, 148, x + 17, 155, COAT_DARK)
        c.lines([(x, 148), (x + 17, 148), (x + 17, 155), (x, 155), (x, 148)], 0.9, LINE)
        c.ellipse(x + 8.5, 152.6, 1.1, 1.1, LINE)
    c.line(4, 196.5, 156, 196.5, 0.7, LINE, 0.6)                        # stitches at the hem
    for x in (1, 159):                                                  # the slit at the back
        c.line(x, 160, x, 200, 1.6, LINE)
    c.lines([(20, 90), (34, 106), (0, 106)], 0.9, LINE, 0.7)            # the cape over the shoulders
    c.lines([(140, 90), (126, 106), (160, 106)], 0.9, LINE, 0.7)
    c.rect(x0, belt - 4, x1, belt + 4, LEATHER)                         # belt
    c.line(x0, belt - 4, x1, belt - 4, 0.9, (70, 40, 26))
    c.line(x0, belt + 4, x1, belt + 4, 0.9, (70, 40, 26))
    c.rect(75, belt - 5, 87, belt + 5, (214, 176, 84))
    c.rect(77.4, belt - 2.8, 84.6, belt + 2.8, LEATHER)
    c.line(81, belt, 87, belt, 1.2, (240, 208, 120))
    for x in (30, 130):
        c.rect(x - 1.5, belt - 6, x + 1.5, belt + 6, COAT_DARK)
    c.grain(x0, y0, x1, y1, 0.018, 1.5, 1.5)

    # Sleeve, from the shoulder (top) to the cuff
    x0, y0, x1, y1 = SLEEVE
    c.rect(*SLEEVE, COAT)
    c.shade(*SLEEVE, lambda u, v: 1 - 0.10 * abs(u - 0.5) * 2 + 0.03 * _wave(v * 5))
    c.rect(x0, y1 - 17, x1, y1, COAT_DARK)
    c.line(x0, y1 - 17, x1, y1 - 17, 1.0, LINE)
    c.rect(x0, y1 - 12, x1, y1 - 8, LEATHER)
    c.ellipse(x0 + 24, y1 - 10, 2.4, 2.4, (214, 176, 84))
    c.grain(*SLEEVE, 0.018, 1.5, 1.5)

    c.rect(208, 88, 224, 168, SKIN)
    x0, y0, x1, y1 = LEG
    c.rect(*LEG, STOCKING)
    for y in range(y0, y1, 5):
        c.line(x0, y, x1, y, 0.9, (214, 202, 178))
    c.shade(*LEG, lambda u, v: 1 - 0.12 * abs(u - 0.5) * 2)

    # Hat
    for box in (CROWN, BRIM):
        c.rect(*box, HAT)
        c.grain(*box, 0.05, 1, 1)
    c.shade(*CROWN, lambda u, v: 1.06 - 0.12 * v)
    c.rect(CROWN[0], 219, CROWN[2], 228, BAND)
    c.line(CROWN[0], 219, CROWN[2], 219, 0.8, (44, 28, 24))
    c.polygon([(118, 219), (126, 219), (128, 228), (116, 228)], (92, 60, 50))
    c.polygon([(121, 222), (124, 206), (131, 201), (128, 210), (125, 222)], SCARF)    # a red feather
    c.line(122.5, 223, 129, 203, 0.7, (250, 150, 130))
    c.line(BRIM[0], 254.6, BRIM[2], 254.6, 2.0, (92, 62, 40))
    c.line(BRIM[0], 229, BRIM[2], 229, 2.0, (86, 58, 40))

    # Scarf: knitted
    x0, y0, x1, y1 = SCARF_BOX
    c.rect(*SCARF_BOX, SCARF)
    for y in range(y0, y1, 4):
        for x in range(x0, x1, 4):
            c.lines([(x, y), (x + 2, y + 2.4), (x + 4, y)], 0.9, (146, 26, 34), 0.8)
    c.rect(x0, y0 + 24, x1, y0 + 28, (244, 226, 190))

    x0, y0, x1, y1 = BOOT_BOX
    c.rect(*BOOT_BOX, BOOT)
    c.shade(*BOOT_BOX, lambda u, v: 1.12 - 0.2 * v)
    c.rect(x0, y1 - 6, x1, y1, (52, 32, 26))
    c.rect(x0, y0, x1, y0 + 4, (124, 80, 54))
    for y in range(y0 + 8, y0 + 34, 6):
        c.line(212, y, 220, y + 3, 1.2, (222, 200, 160))
        c.line(220, y, 212, y + 3, 1.2, (222, 200, 160))

    c.rect(240, 200, 256, 256, (150, 196, 214))
    c.glow(246, 205, 6, 6, (240, 250, 255), 0.9)
    c.rect(240, 216, 256, 230, (216, 172, 76))
    c.line(240, 220, 256, 220, 2, (250, 220, 140))
    c.rect(240, 230, 256, 256, (58, 42, 34))
    return c.image("detective_kit")


def _wave(x):
    import numpy as np
    return np.sin(np.asarray(x) * 2 * math.pi)


def smooth_all(x):
    import numpy as np
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------------------
# Skeleton
# ---------------------------------------------------------------------------

BONES = {
    "Hips": ((0, 0, 0.76), (0, 0, 0.88), None),
    "Spine": ((0, 0, 0.88), (0, 0, 1.00), "Hips"),
    "Chest": ((0, 0, 1.00), (0, 0, 1.12), "Spine"),
    "Neck": ((0, 0, 1.12), (0, 0.005, 1.18), "Chest"),
    "Head": ((0, 0.005, 1.18), (0, 0.005, 1.40), "Neck"),
}
for _s, _x in ((".L", -1), (".R", 1)):
    BONES |= {
        "UpperArm" + _s: ((_x * 0.105, 0, 1.085), (_x * 0.150, -0.005, 0.905), "Chest"),
        "LowerArm" + _s: ((_x * 0.150, -0.005, 0.905), (_x * 0.190, 0.015, 0.755), "UpperArm" + _s),
        "Hand" + _s: ((_x * 0.190, 0.015, 0.755), (_x * 0.202, 0.03, 0.675), "LowerArm" + _s),
        "UpperLeg" + _s: ((_x * 0.06, 0, 0.76), (_x * 0.063, 0, 0.37), "Hips"),
        "LowerLeg" + _s: ((_x * 0.063, 0, 0.37), (_x * 0.063, 0, 0.08), "UpperLeg" + _s),
        "Foot" + _s: ((_x * 0.063, 0, 0.08), (_x * 0.063, 0.12, 0.02), "LowerLeg" + _s),
    }


# ---------------------------------------------------------------------------
# Mesh
# ---------------------------------------------------------------------------

def coat_weight(x, y, z):
    """The skirt of the coat follows the legs, more and more towards the hem."""
    if z >= 1.0:
        k = smooth(z, 1.0, 1.06)
        return {"Chest": k * 0.5 + 0.5, "Spine": 0.5 - k * 0.5} if k < 1 else {"Chest": 1}
    if z >= 0.86:
        k = smooth(z, 0.86, 1.0)
        return {"Hips": (1 - k) * 0.5, "Spine": 0.5, "Chest": k * 0.5}
    down = 0.72 * smooth(0.84 - z, 0, 0.36)
    right = smooth(x, -0.09, 0.09)
    return {"Hips": 1 - down, "UpperLeg.R": down * right, "UpperLeg.L": down * (1 - right)}


def build(rig, mat, coll):
    s = Shape()

    # Head. Ring 3 has the nose, ring 1 the chin.
    face = [ring(1.158, .030, .034, .010), ring(1.176, .054, .064, .012), ring(1.204, .076, .084, .008),
            ring(1.240, .089, .095, .006), ring(1.278, .094, .101, .004), ring(1.318, .090, .098, .002),
            ring(1.352, .074, .082, .000), ring(1.376, .044, .050, .000)]
    s.tube(face, HEAD, 14, "Head", bottom=True, top=0.008, bump={
        (3, 7): (0, .016, -.004), (1, 7): (0, .008, 0), (4, 7): (0, -.004, 0), (2, 7): (0, -.003, 0)},
        rows=[88, 80, 68, 53, 38, 23, 9, 2])
    s.tube([ring(1.105, .040, .042), ring(1.165, .034, .036, .004)], SKIN_BOX, 8,
           lambda x, y, z: {"Neck": 1.0})

    # Hair: a bob around the back and the sides, with its edges pulled in to the face, and a fringe
    gap = 0.335
    bob = [ring(1.186, .092, .090, -.010), ring(1.196, .108, .110, -.012), ring(1.240, .114, .120, -.012),
           ring(1.285, .110, .120, -.008), ring(1.330, .106, .112, -.004), ring(1.362, .090, .096, -.002)]
    edge = {}
    for i in range(len(bob)):
        for k, side in ((0, -1), (12, 1)):
            edge[i, k] = (side * -0.031, -0.003, 0)
    s.tube(bob, HAIR_BOX, 12, "Head", a0=-gap, a1=gap, bump=edge)
    s.tube(bob[:3], (4, 236, 92, 252), 12, "Head", a0=-gap, a1=gap, bump=edge, inside=True)
    s.tube([ring(1.300, .097, .108, .007), ring(1.322, .100, .109, .004), ring(1.350, .084, .092, .001)],
           (4, 204, 92, 232), 6, "Head", a0=gap - .015, a1=1.015 - gap, bump={(0, 1): (0, 0, .010), (0, 4): (0, 0, .008)})

    # Hat, tilted a little
    tilt = Matrix.Translation((0, 0, 1.335)) @ Matrix.Rotation(math.radians(-5), 4, "X") \
        @ Matrix.Rotation(math.radians(4), 4, "Y") @ Matrix.Translation((0, 0, -1.335))
    first = len(s.verts)
    s.tube([ring(1.338, .108, .116), ring(1.366, .106, .114), ring(1.424, .096, .106, .004), ring(1.436, .076, .088, .004)],
           CROWN, 12, "Head", top=-0.016)
    s.tube([ring(1.338, .108, .116), ring(1.332, .176, .196, .010)], (BRIM[0], 238, BRIM[2], 256), 12, "Head", rows=[238, 256])
    s.tube([ring(1.331, .176, .196, .010), ring(1.333, .100, .108)], (BRIM[0], 228, BRIM[2], 238), 12, "Head", rows=[228, 238], inside=True)
    for i in range(first, len(s.verts)):
        s.verts[i] = tuple(tilt @ Vector(s.verts[i]))

    # Coat
    s.tube([ring(.440, .176, .150, .000), ring(.530, .164, .138), ring(.640, .150, .122), ring(.745, .130, .104),
            ring(.835, .106, .084), ring(.885, .097, .076), ring(.930, .102, .078), ring(1.000, .114, .084),
            ring(1.060, .122, .084), ring(1.096, .112, .072), ring(1.118, .074, .058), ring(1.140, .058, .056)],
           BODY, 14, coat_weight, rows=[200, 185, 169, 154, 141, 134, 127, 116, 106, 98, 92, 88])
    s.tube([ring(.440, .176, .150), ring(.520, .150, .125)], DARK, 14, coat_weight, inside=True)
    s.tube([ring(.519, .152, .127), ring(.520, .150, .125)], DARK, 14, coat_weight, bottom=True)

    # Scarf and its end over the shoulder
    s.tube([ring(1.108, .076, .070, .002), ring(1.120, .092, .086, .004), ring(1.146, .088, .084, .006), ring(1.166, .066, .068, .006)],
           (192, 168, 256, 191), 12, lambda x, y, z: {"Neck": .5, "Chest": .5})
    end = Matrix.Translation((-.056, .080, 1.125)) @ Matrix.Rotation(math.radians(-6), 4, "Y") @ Matrix.Rotation(math.radians(7), 4, "X")
    s.block((-.026, -.010, -.150), (.026, .010, .004), {"": (192, 170, 212, 200), "Z": (192, 170, 196, 174), "z": (192, 192, 196, 196)},
            "Chest", turn=end)

    for side, m in ((".L", -1), (".R", 1)):
        upper, lower, hand = "UpperArm" + side, "LowerArm" + side, "Hand" + side

        def arm(x, y, z):
            if z > 1.05:
                k = 0.65 + 0.35 * smooth(1.13 - z, 0, 0.08)
                return {upper: k, "Chest": 1 - k}
            k = smooth(0.955 - z, 0, 0.10)
            return {upper: 1 - k, lower: k}
        s.tube([ring(.762, .034, .036, .013, m * .188), ring(.800, .037, .039, .009, m * .178), ring(.860, .035, .038, .002, m * .163),
                ring(.905, .036, .039, -.004, m * .152), ring(.950, .038, .041, -.004, m * .140), ring(1.020, .041, .045, -.002, m * .122),
                ring(1.075, .042, .048, .000, m * .108), ring(1.110, .030, .036, .000, m * .094)],
               SLEEVE, 8, arm, bottom=True, top=0.008)
        s.tube([ring(.664, .012, .020, .030, m * .202), ring(.684, .021, .032, .028, m * .202), ring(.716, .023, .034, .022, m * .197),
                ring(.746, .018, .024, .016, m * .191), ring(.772, .017, .022, .012, m * .187)], SKIN_BOX, 6,
               lambda x, y, z: {hand: 1.0} if z < .75 else {hand: .5, lower: .5}, bottom=True)

        thigh, calf, foot = "UpperLeg" + side, "LowerLeg" + side, "Foot" + side

        def shin(x, y, z):
            if z > 0.12:
                k = smooth(0.43 - z, 0, 0.12)
                return {thigh: 1 - k, calf: k}
            return {calf: .5, foot: .5} if z > 0.085 else {foot: 1}
        x = m * .063
        s.tube([ring(.150, .034, .038, 0, x), ring(.240, .041, .048, -.004, x), ring(.320, .038, .044, -.002, x), ring(.370, .040, .046, .002, x),
                ring(.420, .043, .049, .002, x), ring(.560, .052, .058, .000, x)], LEG, 8, shin)
        s.tube([ring(.000, .042, .088, .034, x), ring(.026, .046, .095, .036, x), ring(.060, .042, .074, .020, x), ring(.092, .038, .048, .002, x),
                ring(.150, .040, .045, -.001, x), ring(.196, .046, .052, -.003, x)], BOOT_BOX, 10, shin, bottom=True,
               rows=[256, 250, 238, 226, 212, 200])

    # A magnifying glass in the right hand. The glass is flat and has a front and a back.
    hold = Matrix.Translation((.204, .036, .700)) @ Matrix.Rotation(math.radians(-20), 4, "X") @ Matrix.Rotation(math.radians(38), 4, "Y")

    def held(points, box, both=False):
        s.quad([tuple(hold @ Vector(p)) for p in points], box, "Hand.R", both)
    s.block((-.008, -.035, -.008), (.008, .075, .008), DARK, "Hand.R", turn=hold)
    n, mid, r0, r1 = 10, .128, .045, .055
    for k in range(n):
        a, b = (2 * math.pi * i / n for i in (k, k + 1))

        def at(angle, r, z):
            return (math.sin(angle) * r, mid - math.cos(angle) * r, z)
        held((at(a, r0, .005), at(a, r1, .005), at(b, r1, .005), at(b, r0, .005)), BRASS)
        held((at(b, r0, -.005), at(b, r1, -.005), at(a, r1, -.005), at(a, r0, -.005)), BRASS)
        held((at(a, r1, .005), at(a, r1, -.005), at(b, r1, -.005), at(b, r1, .005)), BRASS)
    x0, y0, x1, y1 = GLASS
    for z in (.001, -.001):
        rim = [(math.sin(2 * math.pi * i / n) * r0, mid - math.cos(2 * math.pi * i / n) * r0, z) for i in range(n)]
        i = [s.vert(tuple(hold @ Vector(p)), "Hand.R") for p in rim]
        uv = [(mix(x0, x1, .5 + p[0] / r0 / 2), mix(y0, y1, .5 - (p[1] - mid) / r0 / 2)) for p in rim]
        s.face(i if z > 0 else i[::-1], uv if z > 0 else uv[::-1])
    return s.object("Detective_Kit", [mat], coll, rig.obj)


# ---------------------------------------------------------------------------
# Clips
# ---------------------------------------------------------------------------

def merge(*parts):
    out = {}
    for p in parts:
        out.update(p)
    return out


GLASS_ARM = {"UpperArm.R": (24, 4, 0), "LowerArm.R": (82, 0, 12), "Hand.R": (8, 0, 0)}


def cycle(length, step, pose):
    """Keys every few frames; the last one is the first again."""
    return {1 + f: pose((f % length) / length) for f in range(0, length + 1, step)}


def walk(length, back=False):
    def foot(t, side):
        t %= 1
        t = 1 - t if back else t
        if t < 0.56:                        # on the ground, going back below her
            k = t / 0.56
            y, z, tilt = mix(.25, -.27, k), .082, mix(14, 0, smooth(k, 0, .25)) - 34 * smooth(k, .62, 1)
            z += .075 * smooth(k, .62, 1) + .012 * (1 - smooth(k, 0, .2))
        else:                               # in the air, going forward
            k = (t - 0.56) / 0.44
            y, z = mix(-.27, .25, smooth(k)), .082 + .075 * (1 - smooth(k, 0, .8)) + .085 * math.sin(math.pi * min(1, k * 1.05)) + .012 * k
            tilt = mix(-34, 14, smooth(k, .1, .9))
        return y, z, tilt

    def pose(t):
        up = -.030 + .018 * math.cos(4 * math.pi * (t - .30))
        turn = math.cos(2 * math.pi * (t - .02))        # 1: the right foot is in front
        if back:
            turn = math.cos(2 * math.pi * (t + .02))
        hip = (0, .76 + up)
        r, l = foot(t, 1), foot(t + .5, -1)
        out = merge(leg(".R", r[0], r[1], r[2], hip), leg(".L", l[0], l[1], l[2], hip))
        out.update({"Hips@": (0, 0, up), "Hips": (0, 2 * math.sin(2 * math.pi * t), 5 * turn),
                    "Spine": (-3 if not back else 2, 0, -4 * turn), "Chest": (-2, 0, -5 * turn), "Head": (3, 0, 4 * turn),
                    "UpperArm.L": (26 * turn, -3, 0), "LowerArm.L": (22 + 10 * turn, 0, 0),
                    "UpperArm.R": (10 - 14 * turn, 3, 0), "LowerArm.R": (66 - 6 * turn, 0, 8), "Hand.R": (4, 0, 0)})
        return out
    return cycle(length, 2, pose)


def run(length):
    def foot(t):
        t %= 1
        if t < 0.36:
            k = t / 0.36
            return mix(.20, -.30, k), .085 + .10 * smooth(k, .55, 1), mix(8, -40, smooth(k, .4, 1))
        k = (t - 0.36) / 0.64
        return mix(-.30, .20, smooth(k)) - .10 * math.sin(math.pi * k), .085 + .10 * (1 - smooth(k, 0, .7)) + .24 * math.sin(math.pi * k ** .8), mix(-40, 8, smooth(k, .3, 1))

    def pose(t):
        up, turn = -.045 + .030 * math.cos(4 * math.pi * (t - .43)), math.cos(2 * math.pi * t)
        hip = (0, .76 + up)
        r, l = foot(t), foot(t + .5)
        out = merge(leg(".R", *r, hip), leg(".L", *l, hip))
        out.update({"Hips@": (0, 0, up), "Hips": (-4, 0, 8 * turn), "Spine": (-6, 0, -7 * turn), "Chest": (-5, 0, -8 * turn), "Head": (12, 0, 7 * turn),
                    "UpperArm.L": (46 * turn - 6, -8, 0), "LowerArm.L": (78 + 12 * turn, 0, 0),
                    "UpperArm.R": (-40 * turn - 2, 8, 0), "LowerArm.R": (78 - 12 * turn, 0, 6)})
        return out
    return cycle(length, 1, pose)


def skip(length):
    """Two hops, each with the other knee up."""
    def pose(t):
        half, side = (t * 2) % 1, 1 if t < .5 else -1
        air = math.sin(math.pi * smooth(half, .12, .92))
        up, swing = -.035 + .15 * air, math.cos(2 * math.pi * (t - .20))
        hip = (0, .76 + up)
        stand = leg(".R" if side > 0 else ".L", mix(.06, -.10, half), .082 + .145 * air, -28 * air, hip)
        lift = leg(".L" if side > 0 else ".R", .02 + .16 * smooth(half, 0, .4) - .12 * smooth(half, .6, 1), .10 + .30 * math.sin(math.pi * smooth(half, -.15, 1.1)), -24, hip)
        out = merge(stand, lift)
        out.update({"Hips@": (0, 0, up), "Hips": (0, 0, 6 * swing), "Spine": (-3, 0, -4 * swing), "Head": (4, 4 * swing, 0),
                    "UpperArm.L": (38 * swing, -14, 0), "LowerArm.L": (34, 0, 0), "UpperArm.R": (-26 * swing + 8, 12, 0), "LowerArm.R": (58, 0, 6)})
        return out
    return cycle(length, 2, pose)


def turn_round(length):
    def pose(t):
        def foot(k):
            k %= 1
            return leg_height(k)
        r, l = foot(t), foot(t + .5)
        out = merge(leg(".R", 0, .082 + r, -r * 120, (0, .75)), leg(".L", 0, .082 + l, -l * 120, (0, .75)), GLASS_ARM)
        out.update({"Hips@": (0, 0, -.010), "Head": (0, 0, 0), "UpperArm.L": (6 * math.sin(2 * math.pi * t), -3, 0), "LowerArm.L": (14, 0, 0)})
        return out

    def leg_height(k):
        return .055 * max(0.0, math.sin(2 * math.pi * k)) ** .8
    return cycle(length, 2, pose)


def stand():
    """Two seconds: she breathes, and looks through the glass for a moment."""
    legs = merge(leg(".R", .012, .081, 0, (0, .756)), leg(".L", -.012, .081, 0, (0, .756)))

    def pose(breath, look, side=0.0):
        return merge(legs, GLASS_ARM, {
            "Hips@": (0, 0, -.004), "Spine": (1.5 * breath, 0, 0), "Chest": (1.5 * breath - 4 * look, 0, 3 * side), "Neck": (-6 * look, 0, 0),
            "Head": (-4 * look, 0, 10 * side), "UpperArm.L": (-3 + 2 * breath, -4, 0), "LowerArm.L": (16, 0, 0),
            "UpperArm.R": (24 + 14 * look, 4, 6 * look), "LowerArm.R": (82 + 16 * look, 0, 12 + 10 * look)})
    return {1: pose(0, 0), 11: pose(1, 0, .4), 24: pose(.2, 1, 0), 38: pose(1, 1, -.3), 50: pose(.4, .1, -.2), 61: pose(0, 0)}


def sit():
    """The seat is 0.5 m high, as for all chairs of the game."""
    legs = merge(leg(".R", .30, .125, 6, (0, .50), out=4), leg(".L", .28, .125, 6, (0, .50), out=-4))

    def pose(breath):
        return merge(legs, {"Hips@": (0, 0, -.26), "Hips": (0, 0, 0), "Spine": (-3 + 1.5 * breath, 0, 0), "Chest": (1.5 * breath, 0, 0), "Head": (-6, 0, 6 * breath),
                            "UpperArm.L": (12, 4, 0), "LowerArm.L": (48, 0, -26), "UpperArm.R": (14, 0, 0), "LowerArm.R": (78, 0, 16), "Hand.R": (6, 0, 0)})
    return {1: pose(0), 16: pose(1), 31: pose(0), 46: pose(-1), 61: pose(0)}


def main():
    start()
    coll = collection("Detective_Kit")
    rig = Rig("Kit_Skeleton", BONES, coll)
    build(rig, material("Detective_Kit", paint()), coll)
    # These are the names of Kit's files in the game. See Actors/Kit.lua.
    clips = {"Kit_walk": walk(20), "Kit_run": run(14), "Kit_turn": turn_round(20),
             "Kit_walkbackwards": walk(24, True), "Kit_sit": sit(), "Kit_skip": skip(32), "Kit_stand": stand()}
    for name, keys in clips.items():
        rig.clip(name, keys)
    scene = __import__("bpy").context.scene
    scene.frame_start, scene.frame_end = 1, 61
    export(coll, os.path.join(PACKAGE, "game", "actors", "kit"))
    from shapes import bpy, webfoot
    webfoot.assign_action(rig.obj, bpy.data.actions["Kit_stand"])
    scene.frame_set(1)
    save(os.path.join(PACKAGE, "source", "detective_kit.blend"))


if __name__ == "__main__":
    main()
