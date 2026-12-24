"""Building blocks for the two sample packages with models: painted textures,
simple meshes, skeletons and clips.  It runs inside Blender (5.1 or later):

    blender --background --python tools/samples/detective_kit.py
    blender --background --python tools/samples/meme_plaza.py

You do not need these scripts to make a package.  They only show where the
.blend files of the samples come from, and that a model can also be written as a
program.  Units are metres, Z is up and characters look along +Y.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
MODS = os.path.dirname(TOOLS)                # the folder with the packages
sys.path.insert(0, TOOLS)
import blender_import_webfoot as webfoot     # noqa: E402  (the add-on)


# ---------------------------------------------------------------------------
# Painting
# ---------------------------------------------------------------------------

# Seven rows of five dots for each letter.
FONT = {
    "A": "0E11111F111111", "B": "1E11111E11111E", "C": "0E11101010110E", "D": "1C12111111121C",
    "E": "1F10101E10101F", "F": "1F10101E101010", "G": "0E11101711110F", "H": "1111111F111111",
    "I": "0E04040404040E", "J": "0702020202120C", "K": "11121418141211", "L": "1010101010101F",
    "M": "111B1515111111", "N": "11191513111111", "O": "0E11111111110E", "P": "1E11111E101010",
    "Q": "0E11111115120D", "R": "1E11111E141211", "S": "0F10100E01011E", "T": "1F040404040404",
    "U": "1111111111110E", "V": "11111111110A04", "W": "1111111515150A", "X": "11110A040A1111",
    "Y": "1111110A040404", "Z": "1F01020408101F", "0": "0E11131519110E", "1": "040C040404040E",
    "2": "0E11010204081F", "3": "1F02040201110E", "4": "02060A121F0202", "5": "1F101E0101110E",
    "6": "0608101E11110E", "7": "1F010204080808", "8": "0E11110E11110E", "9": "0E11110F01020C",
    "!": "04040404000004", "?": "0E110102040004", ".": "000000000C0C00", ",": "000000000C0408",
    "'": "0C040800000000", "-": "0000001F000000", "+": "0004041F040400", ":": "000C0C000C0C00",
    "<": "02040810080402", ">": "08040201020408", "/": "00010204081000", "#": "0A0A1F0A1F0A0A",
    "(": "02040808080402", ")": "08040202020408", "=": "00001F001F0000", "%": "18190204081303",
}


class Canvas:
    """A picture to paint on.  Coordinates are pixels from the top left corner.
    It is painted at three times its size and averaged, for smooth edges."""
    BIG = 3

    def __init__(self, width, height, colour=(0, 0, 0)):
        self.w, self.h = width, height
        b = self.BIG
        self.a = np.empty((height * b, width * b, 3))
        self.a[:] = colour
        self.y, self.x = np.mgrid[0:height * b, 0:width * b] / b + 0.5 / b
        self.random = np.random.default_rng(1934)

    def put(self, mask, colour, alpha=1.0):
        m = np.clip(mask.astype(float), 0, 1)[..., None] * alpha
        self.a = self.a * (1 - m) + np.array(colour, float) * m

    def inside(self, x0, y0, x1, y1):
        return (self.x >= x0) & (self.x < x1) & (self.y >= y0) & (self.y < y1)

    def rect(self, x0, y0, x1, y1, colour, alpha=1.0):
        self.put(self.inside(x0, y0, x1, y1), colour, alpha)

    def ellipse(self, x, y, rx, ry, colour, alpha=1.0, within=None):
        m = ((self.x - x) / rx) ** 2 + ((self.y - y) / ry) ** 2 <= 1
        self.put(m if within is None else m & within, colour, alpha)

    def glow(self, x, y, rx, ry, colour, alpha=1.0, within=None):
        d = np.sqrt(((self.x - x) / rx) ** 2 + ((self.y - y) / ry) ** 2)
        m = np.clip(1 - d, 0, 1)
        self.put(m if within is None else m * within, colour, alpha)

    def line(self, x0, y0, x1, y1, width, colour, alpha=1.0):
        dx, dy = x1 - x0, y1 - y0
        t = np.clip(((self.x - x0) * dx + (self.y - y0) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
        self.put(np.hypot(self.x - x0 - t * dx, self.y - y0 - t * dy) <= width / 2, colour, alpha)

    def lines(self, points, width, colour, alpha=1.0):
        for a, b in zip(points, points[1:]):
            self.line(*a, *b, width, colour, alpha)

    def polygon(self, points, colour, alpha=1.0):
        m = np.zeros(self.x.shape, bool)
        for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
            if y0 != y1:
                m ^= ((y0 > self.y) != (y1 > self.y)) & (
                    self.x < (x1 - x0) * (self.y - y0) / (y1 - y0) + x0)
        self.put(m, colour, alpha)

    def shade(self, x0, y0, x1, y1, amount):
        """Multiplies a rectangle by an array or a function of (u, v), 0 to 1."""
        m = self.inside(x0, y0, x1, y1)
        u, v = (self.x - x0) / (x1 - x0), (self.y - y0) / (y1 - y0)
        self.a = np.where(m[..., None], self.a * np.broadcast_to(amount(u, v), m.shape)[..., None], self.a)

    def grain(self, x0, y0, x1, y1, strength, sx=1, sy=1):
        """Noise with spots of sx * sy pixels."""
        n = self.random.normal(1, strength, (int(self.h / sy) + 2, int(self.w / sx) + 2))
        noise = n[(self.y / sy).astype(int), (self.x / sx).astype(int)]
        m = self.inside(x0, y0, x1, y1)
        self.a = np.where(m[..., None], self.a * noise[..., None], self.a)

    def text(self, x, y, words, size, colour, alpha=1.0, centre=False):
        """size is the size of one dot; a letter is five dots wide and seven high."""
        if centre:
            x -= (len(words) * 6 - 1) * size / 2
        for k, c in enumerate(words.upper()):
            rows = bytes.fromhex(FONT.get(c, "00" * 7))
            for r, bits in enumerate(rows):
                for i in range(5):
                    if bits >> (4 - i) & 1:
                        self.rect(x + (k * 6 + i) * size, y + r * size,
                                  x + (k * 6 + i + 1) * size, y + (r + 1) * size, colour, alpha)

    def pixels(self):
        b = self.BIG
        return np.clip(self.a.reshape(self.h, b, self.w, b, 3).mean(axis=(1, 3)), 0, 255)

    def image(self, name, colours=250, solid=None):
        """Makes a packed Blender image.  The game's textures have a palette of up
        to 256 colours, so the colours are reduced here.  solid: where the picture
        can be seen, as an array of the size of self.x; the rest is transparent."""
        a = reduce_colours(self.pixels(), colours)
        out = np.ones((self.h, self.w, 4), np.float32)
        out[..., :3] = a[::-1] / 255
        if solid is not None:
            b = self.BIG
            part = solid.astype(float).reshape(self.h, b, self.w, b).mean(axis=(1, 3))
            out[..., 3] = (part > 0.5)[::-1]
        im = bpy.data.images.new(name, self.w, self.h, alpha=solid is not None)
        im.pixels.foreach_set(out.ravel())
        im.update()
        im.pack()
        return im


def reduce_colours(a, count):
    """The best few colours of the 32768 that the DS has (k-means)."""
    px = np.rint(a.reshape(-1, 3) / 255 * 31)
    kinds, back, n = np.unique(px, axis=0, return_inverse=True, return_counts=True)
    if len(kinds) > count:
        mid = kinds[np.argsort(-n)[np.linspace(0, len(kinds) - 1, count).astype(int)]].astype(float)
        for _ in range(12):
            near = ((kinds[:, None] - mid[None]) ** 2).sum(-1).argmin(1)
            for k in range(count):
                if (near == k).any():
                    mid[k] = np.average(kinds[near == k], axis=0, weights=n[near == k])
        kinds = np.rint(mid)[((kinds[:, None] - mid[None]) ** 2).sum(-1).argmin(1)]
    return kinds[back.ravel()].reshape(a.shape) * 255 / 31


def material(name, image):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 1
    if isinstance(image, tuple):
        shader.inputs["Base Color"].default_value = (*(webfoot.to_linear(c / 255) for c in image), 1)
        return mat
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image, node.location = image, (-400, 300)
    node.interpolation = "Closest"
    tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    if image.depth == 32 and image.alpha_mode != "NONE":
        tree.links.new(node.outputs["Alpha"], shader.inputs["Alpha"])
    return mat


def animated(name, images, fps):
    """A material that shows one texture after the other."""
    mat = material(name, images[0])
    mat.webfoot.kind, mat.webfoot.fps = "ANIMATED", fps
    for im in images:
        mat.webfoot.frames.add().image = im
    return mat


# ---------------------------------------------------------------------------
# Meshes
# ---------------------------------------------------------------------------

def ring(z, rx, ry, y=0.0, x=0.0, weight=None):
    """One cross-section of a tube: an ellipse at the height z."""
    return {"c": (x, y, z), "r": (rx, ry), "w": weight}


class Shape:
    """Collects vertices, faces, texture coordinates, bone weights and colours."""

    def __init__(self, width=256, height=256):
        self.size = width, height
        self.verts, self.weights, self.faces, self.uvs, self.mats, self.cols = [], [], [], [], [], []

    def vert(self, p, w=None):
        self.verts.append(tuple(p))
        self.weights.append({w: 1.0} if isinstance(w, str) else dict(w or {}))
        return len(self.verts) - 1

    def face(self, index, uv, mat=0, colour=None):
        """uv is in pixels of the texture, from the top left corner.  colour: one for
        the face, or a list with one for each corner."""
        w, h = self.size
        self.faces.append(tuple(index))
        self.uvs.append([(x / w, 1 - y / h) for x, y in uv])
        self.mats.append(mat)
        self.cols.append(colour or (1, 1, 1))

    def flip(self, first):
        for k in range(first, len(self.faces)):
            self.faces[k], self.uvs[k] = self.faces[k][::-1], self.uvs[k][::-1]

    def tube(self, rings, box, segments=8, weight=None, a0=0.0, a1=1.0, bottom=False, top=False,
             inside=False, bump=None, rows=None, mat=0, colour=None):
        """A skin around rings that lie above each other.

        box: the part of the texture (x0, y0, x1, y1).  Its left edge is at the
        back; the front of the figure is in the middle.  a0 and a1 leave a gap
        open (0 is the back, 0.25 the figure's right side, 0.5 the front).
        weight: a bone, a dictionary {bone: share}, or a function of (x, y, z);
        a ring's own "w" goes first.  bottom, top: close the end.
        bump: {(ring, segment): (dx, dy, dz)} moves single vertices.
        """
        first, whole = len(self.faces), a1 - a0 > 0.999
        x0, y0, x1, y1 = box
        z = [r["c"][2] for r in rings]
        length = [0.0]
        for a, b in zip(rings, rings[1:]):
            length.append(length[-1] + math.dist((*a["c"], *a["r"]), (*b["c"], *b["r"])))
        rows = rows or [y1 + (y0 - y1) * s / length[-1] for s in length]
        count = segments if whole else segments + 1
        grid = []
        for i, r in enumerate(rings):
            line = []
            for k in range(count):
                a = (a0 + (a1 - a0) * k / segments) * 2 * math.pi
                d = (bump or {}).get((i, k), (0, 0, 0))
                p = (r["c"][0] + math.sin(a) * r["r"][0] + d[0],
                     r["c"][1] - math.cos(a) * r["r"][1] + d[1], r["c"][2] + d[2])
                w = r["w"] or weight
                line.append(self.vert(p, w(*p) if callable(w) else w))
            grid.append(line)

        def u(k):
            return x0 + (x1 - x0) * k / segments
        for i in range(len(rings) - 1):
            for k in range(segments):
                n = (k + 1) % count
                self.face((grid[i][k], grid[i][n], grid[i + 1][n], grid[i + 1][k]),
                          ((u(k), rows[i]), (u(k + 1), rows[i]), (u(k + 1), rows[i + 1]), (u(k), rows[i + 1])),
                          mat, colour)
        for end, use in ((0, bottom), (-1, top)):
            if use:
                r = rings[end]
                lift = use if isinstance(use, float) else 0.0
                p = (r["c"][0], r["c"][1], r["c"][2] + (lift if end else -lift))
                w = r["w"] or weight
                m = self.vert(p, w(*p) if callable(w) else w)
                for k in range(segments):
                    n = (k + 1) % count
                    tri = (grid[end][k], grid[end][n], m) if end else (grid[end][n], grid[end][k], m)
                    uv = ((u(k), rows[end]), (u(k + 1), rows[end]), (u(k + 0.5), rows[end] + (1 if end else -1)))
                    self.face(tri, uv if end else (uv[1], uv[0], uv[2]), mat, colour)
        if (z[-1] < z[0]) != inside:
            self.flip(first)
        return grid

    def quad(self, points, box, weight=None, both=False, mat=0, colour=None):
        """Four points, counterclockwise from the lower left as seen from the front."""
        x0, y0, x1, y1 = box
        i = [self.vert(p, weight) for p in points]
        self.face(i, ((x0, y1), (x1, y1), (x1, y0), (x0, y0)), mat, colour)
        if both:
            i = [self.vert(p, weight) for p in points]
            self.face(i[::-1], ((x0, y0), (x1, y0), (x1, y1), (x0, y1)), mat, colour)

    def block(self, lo, hi, box, weight=None, turn=None, mat=0, sides="xXyYzZ", light=None):
        """A box between two corners.  box: one part of the texture for all sides,
        or a dictionary with the sides x X y Y z Z (small letter: lower end) and
        "" for the rest.  light: a function (normal, point) -> colour."""
        (a, b, c), (d, e, f) = lo, hi
        faces = {"x": ((a, e, c), (a, b, c), (a, b, f), (a, e, f)), "X": ((d, b, c), (d, e, c), (d, e, f), (d, b, f)),
                 "y": ((a, b, c), (d, b, c), (d, b, f), (a, b, f)), "Y": ((d, e, c), (a, e, c), (a, e, f), (d, e, f)),
                 "z": ((a, e, c), (d, e, c), (d, b, c), (a, b, c)), "Z": ((a, b, f), (d, b, f), (d, e, f), (a, e, f))}
        normal = {"x": (-1, 0, 0), "X": (1, 0, 0), "y": (0, -1, 0), "Y": (0, 1, 0), "z": (0, 0, -1), "Z": (0, 0, 1)}
        for s in sides:
            p = [Vector(q) for q in faces[s]]
            n = Vector(normal[s])
            if turn is not None:
                p, n = [turn @ q for q in p], turn.to_3x3() @ n
            uv = box.get(s, box.get("")) if isinstance(box, dict) else box
            self.quad(p, uv, weight, mat=mat, colour=light(n, p[0]) if light else None)

    def object(self, name, materials, collection=None, armature=None, smooth=True, origin=(0, 0, 0), lit=False):
        mesh = bpy.data.meshes.new(name)
        o = Vector(origin)
        mesh.from_pydata([tuple(Vector(v) - o) for v in self.verts], [], self.faces)
        layer = mesh.uv_layers.new(name="UVMap")
        layer.uv.foreach_set("vector", np.array([c for f in self.uvs for c in f], np.float32).ravel())
        if lit:         # a colour attribute stands for baked light
            col = mesh.color_attributes.new("Light", "BYTE_COLOR", "CORNER")
            col.data.foreach_set("color_srgb", np.array(
                [(*(c[i] if isinstance(c, list) else c), 1) for f, c in zip(self.faces, self.cols)
                 for i in range(len(f))], np.float32).ravel())
        for m in materials:
            mesh.materials.append(m)
        mesh.polygons.foreach_set("material_index", self.mats)
        mesh.polygons.foreach_set("use_smooth", [smooth] * len(self.faces))
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        obj.location = o
        (collection or bpy.context.scene.collection).objects.link(obj)
        if armature:
            for bone in armature.data.bones:
                index = [i for i, w in enumerate(self.weights) if w.get(bone.name, 0) > 0]
                if index:
                    group = obj.vertex_groups.new(name=bone.name)
                    for i in index:
                        group.add([i], self.weights[i][bone.name], "REPLACE")
            obj.parent = armature
            obj.modifiers.new("Armature", "ARMATURE").object = armature
        return obj


# ---------------------------------------------------------------------------
# Skeleton and clips
# ---------------------------------------------------------------------------

def smooth(x, lo=0.0, hi=1.0):
    t = min(1.0, max(0.0, (x - lo) / (hi - lo)))
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


class Rig:
    """bones: {name: (head, tail, parent)}, parents first."""

    def __init__(self, name, bones, collection=None):
        data = bpy.data.armatures.new(name)
        self.obj = bpy.data.objects.new(name, data)
        (collection or bpy.context.scene.collection).objects.link(self.obj)
        bpy.context.view_layer.objects.active = self.obj
        bpy.ops.object.mode_set(mode="EDIT")
        for b, (head, tail, parent) in bones.items():
            e = data.edit_bones.new(b)
            e.head, e.tail = head, tail
            if parent:
                e.parent = data.edit_bones[parent]
        bpy.ops.object.mode_set(mode="OBJECT")
        data.display_type = "STICK"
        self.obj.show_in_front = True

    def clip(self, name, keys):
        """keys: {frame: {bone: (x, y, z)}}, in degrees around the axes of the
        figure: +x bends the upper body back and swings a leg forward.  "bone@"
        moves a bone, in metres.  The first and the last key should be the same,
        then the clip repeats without a jump."""
        obj, action = self.obj, bpy.data.actions.new(name)
        action.use_fake_user = True
        obj.animation_data_create()
        webfoot.assign_action(obj, action)
        used = sorted({b.rstrip("@") for pose in keys.values() for b in pose})
        moved = {b.rstrip("@") for pose in keys.values() for b in pose if b.endswith("@")}
        last = {}
        for frame, pose in sorted(keys.items()):
            for bone in used:
                pb = obj.pose.bones[bone]
                rest = pb.bone.matrix_local.to_quaternion()
                x, y, z = (math.radians(v) for v in pose.get(bone, (0, 0, 0)))
                q = rest.inverted() @ Euler((x, y, z)).to_quaternion() @ rest
                if bone in last and last[bone].dot(q) < 0:
                    q.negate()
                last[bone] = q
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = q
                pb.keyframe_insert("rotation_quaternion", frame=frame, group=bone)
                if bone in moved:
                    pb.location = rest.inverted() @ Vector(pose.get(bone + "@", (0, 0, 0)))
                    pb.keyframe_insert("location", frame=frame, group=bone)
        for bag in action.layers[0].strips[0].channelbags:
            for curve in bag.fcurves:       # makes the ends of the curves fit together
                curve.modifiers.new("CYCLES")
        return action

    def rest(self):
        """Shows the first clip again."""
        for pb in self.obj.pose.bones:
            pb.matrix_basis = Matrix()


def leg(side, y, z, foot=0.0, hip=(0.0, 0.76), upper=0.39, lower=0.29, out=0.0):
    """Angles that bring an ankle to (y, z).  side: ".L" or ".R".  foot: the angle
    of the sole; more than 0 lifts the toes.  hip: (y, z) of the hip joint."""
    ty, tz = y - hip[0], z - hip[1]
    d = min(math.hypot(ty, tz), (upper + lower) * 0.9995)
    thigh = math.atan2(ty, -tz) + math.acos((upper ** 2 + d * d - lower ** 2) / (2 * upper * d))
    knee = math.pi - math.acos((upper ** 2 + lower ** 2 - d * d) / (2 * upper * lower))
    t, k = math.degrees(thigh), math.degrees(knee)
    return {"UpperLeg" + side: (t, out, 0), "LowerLeg" + side: (-k, 0, 0), "Foot" + side: (foot - t + k, 0, 0)}


# ---------------------------------------------------------------------------
# Areas
# ---------------------------------------------------------------------------

def marker(name, x, y, z=0.0, facing=0.0, coll=None):
    """An empty: a place for scripts.  facing: 0 is north (+Y), 90 east (+X)."""
    o = bpy.data.objects.new(name, None)
    o.empty_display_type, o.empty_display_size = "ARROWS", 0.6
    o.location, o.rotation_euler = (x, y, z), (0, 0, -math.radians(facing))
    (coll or bpy.context.scene.collection).objects.link(o)
    return o


def camera(name, eye, target, coll=None, angle=47.5):
    """angle: the height of the picture in degrees, as in the areas of the game."""
    data = bpy.data.cameras.new(name)
    data.sensor_fit, data.angle, data.clip_start, data.clip_end = "VERTICAL", math.radians(angle), 0.1, 100
    o = bpy.data.objects.new(name, data)
    o.location = eye
    o.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    (coll or bpy.context.scene.collection).objects.link(o)
    return o


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

def start():
    """An empty scene with the add-on's settings."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if not hasattr(bpy.types.Object, "webfoot"):
        webfoot.register()
    bpy.context.scene.render.fps = 30
    bpy.context.scene.unit_settings.system = "METRIC"


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def export(coll, folder, name=None, textures=256):
    """Writes the collection as name.dss, or every action of its armature as one
    file, together with the textures: what File > Export > Webfoot DS Model does."""
    os.makedirs(folder, exist_ok=True)
    e = webfoot.Exporter(bpy.context, list(coll.all_objects), max_texture=textures)
    arm = e.arms[0] if e.arms else None
    names = [name] if name else []
    if arm and not name:
        for action in webfoot.armature_actions(arm):
            webfoot.assign_action(arm, action)
            webfoot.export_file(e, os.path.join(folder, action.name + ".dss"))
            names.append(action.name)
    else:
        webfoot.export_file(e, os.path.join(folder, name + ".dss"))
    e.write_textures(folder)
    for w in e.warnings:
        print("warning:", w)
    print("wrote", ", ".join(names), "to", os.path.relpath(folder, MODS))


def save(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    print("saved", os.path.relpath(path, MODS))
