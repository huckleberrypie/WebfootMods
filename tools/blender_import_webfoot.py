"""Blender add-on: import and export Webfoot DS models (.dss) and textures (.dstex).

Install: run tools/build_blender_addon.py and install the zip that it writes, see
tools/INSTALL_BLENDER_ADDON.md.  The add-on consists of this file (the package's
__init__), view_webfoot.py (parser, verified against the game) and webfoot_dss.py
(writer).  The format is described in docs/model-format.md of the port.

How a scene graph maps to Blender:
    0x12 render node             mesh object
    0x74 skinned shape           mesh with vertex groups and an Armature modifier
    bones                        one armature per file
    0x11, 0x14, 0x10             empty
    0x13 spline, 0xA0 camera     curve, camera
    0x21, 0x22 controllers       one action, a key per 30 fps frame
    0x23, 0x24 billboards        Copy Rotation from a helper on the camera
    0x90 to 0x94 materials       material slots, one material per texture or colour
The marker characters in front of a name (? - ^ *) stay in the object name.

Command line, without installing (saves .blend files):
    blender --background --python tools/blender_import_webfoot.py -- \
        --model PATH/TO/gamedata/Actors/walter/walter_stand.dss --output output
    blender --background --python tools/blender_import_webfoot.py -- \
        --all PATH/TO/gamedata --unpacked PATH/TO/gamedata --output output
"""
bl_info = {
    "name": "Webfoot DS Model Format",
    "author": "AGWebfoot",
    "version": (2, 0, 0),
    "blender": (5, 1, 0),
    "location": "File > Import/Export > Webfoot DS Model (.dss)",
    "description": "Import and export Webfoot DS models (.dss) and textures (.dstex)",
    "category": "Import-Export",
}

import argparse
import math
import os
import re
import sys

import bpy
import numpy as np
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, IntVectorProperty, PointerProperty,
                       StringProperty)
from bpy_extras.io_utils import ExportHelper, ImportHelper
from mathutils import Matrix, Quaternion, Vector

if __package__:
    from . import view_webfoot as vw
    from . import webfoot_dss as wd
else:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import view_webfoot as vw
    import webfoot_dss as wd

FPS = wd.FPS
SCREEN = (256, 192)
STOCK_BYTES = "webfoot_dstex"          # custom property: the original file of an image
MISSING = "webfoot_missing"            # custom property: placeholder for a texture not found
PATH_TIMES = "webfoot_times"           # custom property: key times of a spline
GREY = (18 / 31,) * 3
UV_NAME, COLOUR_NAME = "UVMap", "Col"
HELPER_COLLECTION = "Webfoot Billboard Helpers"
IDENTITY = Matrix.Identity(4)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def to_display(c):
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def to_matrix(m):
    """16 floats, column-major -> mathutils.Matrix."""
    return Matrix((m[0::4], m[1::4], m[2::4], m[3::4]))


def file_name(name):
    """Name for the file: Blender's numeric suffix (.001) is dropped.  Names in a
    file do not have to be unique, and no shipped name ends like that."""
    return re.sub(r"\.\d{3,}$", "", name)


def markers(name):
    return name[:len(name) - len(vw.name_flags(name)["bare_name"])]


def axis_matrix(armature):
    """Rotation from Blender's bone axes (Y along the bone) to the file's axes.

    3ds Max bones, which all shipped skeletons are, point along X.
    """
    if armature.webfoot.bone_axis == "X":
        return Matrix(((0, 1, 0, 0), (-1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
    return IDENTITY.copy()


def rigid(m):
    """m without its scale."""
    loc, rot, _ = m.decompose()
    return Matrix.LocRotScale(loc, rot, None)


def close(a, b, eps=1e-4):
    return all(abs(x - y) < eps for r, s in zip(a, b) for x, y in zip(r, s))


def find_unpacked(path):
    """Extracted archive that a model belongs to: the add-on preference, or a
    folder with the unpacker's manifest at or above the file."""
    addon = bpy.context.preferences.addons.get(__package__ or __name__)
    chosen = addon.preferences.unpacked_dir if addon and addon.preferences else ""
    if chosen and os.path.isdir(bpy.path.abspath(chosen)):
        return bpy.path.abspath(chosen)
    folder = os.path.dirname(os.path.abspath(path))
    while True:
        for d in (folder, os.path.join(folder, "AGWebfoot_unpacked")):
            if os.path.isfile(os.path.join(d, "_manifest.csv")):
                return d
        up = os.path.dirname(folder)
        if up == folder:
            return None
        folder = up


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------

def _get_marker(char):
    return lambda self: char in markers(self.id_data.name)


def _set_marker(char):
    def setter(self, value):
        name = self.id_data.name
        marks = markers(name)
        rest = name[len(marks):]
        marks = marks.replace(char, "")
        self.id_data.name = (char if value else "") + marks + rest
    return setter


class WebfootShapeFrame(bpy.types.PropertyGroup):
    mesh: PointerProperty(type=bpy.types.Mesh)


class WebfootObject(bpy.types.PropertyGroup):
    hidden: BoolProperty(
        name="Not Drawn (?)", get=_get_marker("?"), set=_set_marker("?"),
        description="The game does not draw this object or its children. "
                    "Used for collision boxes")
    no_pick: BoolProperty(
        name="No Collision or Touch (-)", get=_get_marker("-"), set=_set_marker("-"),
        description="Collision tests and stylus taps skip this object and its children")
    node_type: EnumProperty(
        name="Node Type", description="How an empty is stored",
        items=(("HELPER", "Helper", "Marker such as a waypoint, entry or spawn point"),
               ("TRANSFORM", "Transform", "Plain parent node"),
               ("GROUP", "Group", "Parent node without a transform of its own"),
               ("SKIP", "Do Not Export", "Only for use inside Blender")))
    billboard: EnumProperty(
        name="Billboard",
        items=(("NONE", "None", "Normal object"),
               ("FULL", "Full", "Always faces the camera"),
               ("UPRIGHT", "Upright", "Turns to the camera about the vertical axis")))
    bone_shape: BoolProperty(
        name="Is the Bone's Own Mesh",
        description="Store this mesh in the node of its parent bone, not in a child node")
    order: IntProperty(name="Order", description="Position among siblings in the file; 0 is last",
                       min=0)
    # Matrix words of the import, for objects that were not moved.
    words: IntVectorProperty(size=12)
    shape_frames: CollectionProperty(type=WebfootShapeFrame)
    shape_fps: IntProperty(name="Shape Frame Rate", default=FPS, min=1)


class WebfootMesh(bpy.types.PropertyGroup):
    # Scale and translation words that the positions were stored with.
    grid: IntVectorProperty(size=6)


def _material_changed(self, _context):
    refresh_material(self.id_data)


class WebfootTextureFrame(bpy.types.PropertyGroup):
    image: PointerProperty(type=bpy.types.Image)


class WebfootMaterial(bpy.types.PropertyGroup):
    kind: EnumProperty(
        name="Type",
        items=(("AUTO", "Automatic", "Bitmap if the nodes use an image, otherwise the "
                                     "base colour. The lighting colours below are the usual ones"),
               ("BITMAP", "Bitmap", "Texture with the lighting colours below"),
               ("FLAT", "Flat Colour", "The diffuse colour below, without a texture"),
               ("ANIMATED", "Animated Bitmap", "Cycles through a list of textures"),
               ("DUMMY", "Debug", "The game picks one of 8 bright colours")))
    diffuse: FloatVectorProperty(name="Diffuse", subtype="COLOR_GAMMA", size=3, min=0, max=1,
                                 default=GREY, update=_material_changed)
    ambient: FloatVectorProperty(name="Ambient", subtype="COLOR_GAMMA", size=3, min=0, max=1,
                                 default=GREY, update=_material_changed)
    fps: FloatProperty(name="Frame Rate", default=10.0, min=0.01, max=60.0)
    offset: FloatProperty(name="Time Offset", unit="TIME_ABSOLUTE")
    frames: CollectionProperty(type=WebfootTextureFrame)
    active_frame: IntProperty()


class WebfootImage(bpy.types.PropertyGroup):
    format: EnumProperty(
        name="DSTEX Format",
        items=(("AUTO", "Automatic", "Smallest format that suits the image"),
               ("2", "4 Colours", "2 bits per pixel"),
               ("3", "16 Colours", "4 bits per pixel"),
               ("4", "256 Colours", "8 bits per pixel"),
               ("1", "A3I5", "32 colours with 8 levels of transparency"),
               ("6", "A5I3", "8 colours with 32 levels of transparency"),
               ("7", "Direct Colour", "16 bits per pixel; no shipped texture uses it")))


class WebfootBone(bpy.types.PropertyGroup):
    node_type: EnumProperty(
        name="Node Type",
        items=(("TRANSFORM", "Transform", "Normal bone"),
               ("HELPER", "Helper", "End marker, such as the shipped '... Nub' bones"),
               ("GROUP", "Group", "Node without a transform of its own")))
    order: IntProperty(name="Order", min=0)


class WebfootArmature(bpy.types.PropertyGroup):
    bone_axis: EnumProperty(
        name="Stored Bone Axis",
        description="Axis that points along a bone in the file",
        items=(("Y", "Y", "Blender's own axes"),
               ("X", "X", "3ds Max axes, as in the shipped skeletons")))


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------

def shading_group():
    """Node group with the game's lighting.

    One white light shines along the view direction, and the GX multiplies the
    texture with clamp(diffuse * level + ambient), or with the vertex colour of a
    prelit mesh.  The game calculates with display values, not with linear light.
    """
    name = "Webfoot DS Shading"
    tree = bpy.data.node_groups.get(name)
    if tree is not None:
        return tree
    tree = bpy.data.node_groups.new(name, "ShaderNodeTree")
    for label, kind, value in (("Texture", "Color", (1, 1, 1, 1)), ("Alpha", "Float", 1.0),
                               ("Diffuse", "Color", (1, 1, 1, 1)), ("Ambient", "Color", (0, 0, 0, 1)),
                               ("Vertex Colour", "Color", (1, 1, 1, 1)), ("Prelit", "Float", 0.0)):
        tree.interface.new_socket(label, in_out="INPUT",
                                  socket_type="NodeSocket" + kind).default_value = value
    tree.interface.new_socket("Shader", in_out="OUTPUT", socket_type="NodeSocketShader")
    column = [0]

    def add(kind, inputs, **settings):
        n = tree.nodes.new(kind)
        n.location = (column[0], 0)
        column[0] += 180
        for k, v in settings.items():
            setattr(n, k, v)
        for i, v in inputs.items():
            if isinstance(v, bpy.types.NodeSocket):
                tree.links.new(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n

    def vector(operation, *args):
        return add("ShaderNodeVectorMath", dict(enumerate(args)), operation=operation).outputs[0]

    def display(socket):
        g = add("ShaderNodeGamma", {0: socket, 1: 1 / 2.4}).outputs[0]
        return vector("MAXIMUM", vector("MULTIPLY_ADD", g, (1.055,) * 3, (-0.055,) * 3), (0,) * 3)

    def linear(socket):
        c = vector("MULTIPLY_ADD", socket, (1 / 1.055,) * 3, (0.055 / 1.055,) * 3)
        return add("ShaderNodeGamma", {0: c, 1: 2.4}).outputs[0]

    inp = add("NodeGroupInput", {}).outputs
    normal = add("ShaderNodeNewGeometry", {}).outputs["Normal"]
    # Camera space of this node has Z pointing away from the viewer.
    facing = add("ShaderNodeVectorTransform", {0: normal}, vector_type="NORMAL",
                 convert_from="WORLD", convert_to="CAMERA").outputs[0]
    depth = add("ShaderNodeSeparateXYZ", {0: facing}).outputs[2]
    level = add("ShaderNodeMath", {0: depth, 1: -1.0}, operation="MULTIPLY", use_clamp=True).outputs[0]
    lit = add("ShaderNodeVectorMath", {0: display(inp["Diffuse"]), 3: level}, operation="SCALE").outputs[0]
    lit = vector("MINIMUM", vector("ADD", lit, display(inp["Ambient"])), (1,) * 3)
    light = add("ShaderNodeMix", {0: inp["Prelit"], 4: lit, 5: display(inp["Vertex Colour"])},
                data_type="VECTOR").outputs[1]
    colour = vector("MULTIPLY", display(inp["Texture"]), light)
    # The DS also blends display values: c * alpha + behind * (1 - alpha).
    # Blender adds linear light, so emit and let through what gives the same
    # result over black and over white.  It is exact for alpha 0 and 1.
    rest = add("ShaderNodeMath", {0: 1.0, 1: inp["Alpha"]}, operation="SUBTRACT").outputs[0]
    front = add("ShaderNodeVectorMath", {0: colour, 3: inp["Alpha"]}, operation="SCALE").outputs[0]
    over_black = linear(front)
    through = vector("SUBTRACT", linear(vector("ADD", front, rest)), over_black)
    # linear() is slightly above 0 for black; clear pixels must not glow.
    zero = add("ShaderNodeMath", {0: rest, 1: (0.055 / 1.055) ** 2.4}, operation="MULTIPLY").outputs[0]
    glow = add("ShaderNodeEmission", {0: vector("MAXIMUM", vector("SUBTRACT", over_black, zero), (0,) * 3)})
    clear = add("ShaderNodeBsdfTransparent", {0: through})
    both = add("ShaderNodeAddShader", {0: glow.outputs[0], 1: clear.outputs[0]}).outputs[0]
    add("NodeGroupOutput", {0: both})
    return tree


def _image_nodes(mat, images):
    """Colour and alpha sockets for one image, or for a cycle driven by the frame."""
    tree, s = mat.node_tree, mat.webfoot
    sockets = []
    for i, image in enumerate(images):
        n = tree.nodes.new("ShaderNodeTexImage")
        n.image, n.interpolation, n.location = image, "Closest", (-700, -300 * i)
        sockets.append((n.outputs[0], n.outputs[1]))
    colour, alpha = sockets[0]
    if len(sockets) > 1:
        clock = tree.nodes.new("ShaderNodeValue")
        clock.label, clock.location = "Texture Number", (-700, 200)
        # Blender evaluates this form without running Python.
        clock.outputs[0].driver_add("default_value").driver.expression = (
            "fmod(floor((frame / %d + %.6g) * %.6g), %d)" % (FPS, s.offset, s.fps, len(images)))
    for i, (c, a) in enumerate(sockets[1:], 1):
        pick = tree.nodes.new("ShaderNodeMath")
        pick.operation, pick.location = "COMPARE", (-400, -300 * i)
        pick.inputs[1].default_value, pick.inputs[2].default_value = i, 0.5
        tree.links.new(clock.outputs[0], pick.inputs[0])
        for kind, first, old, new in (("RGBA", 6, colour, c), ("FLOAT", 2, alpha, a)):
            mix = tree.nodes.new("ShaderNodeMix")
            mix.data_type, mix.location = kind, (-200, -300 * i - first * 20)
            tree.links.new(pick.outputs[0], mix.inputs[0])
            tree.links.new(old, mix.inputs[first])
            tree.links.new(new, mix.inputs[first + 1])
            if kind == "RGBA":
                colour = mix.outputs[2]
            else:
                alpha = mix.outputs[0]
    return colour, alpha


def is_prelit(mesh):
    """Whether the game shows the vertex colours of a mesh in place of its lighting."""
    return bool(mesh.color_attributes and mesh.uv_layers)


def build_nodes(mat, images, shading, prelit=False, translucent=False):
    """Create the shader nodes of a material.  prelit is for meshes with vertex
    colours; the nodes cannot find out by themselves."""
    tree = mat.node_tree
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    if shading == "GAME":
        shader = tree.nodes.new("ShaderNodeGroup")
        shader.node_tree, names = shading_group(), ("Texture", "Alpha")
    else:
        shader = tree.nodes.new("ShaderNodeBsdfPrincipled")
        names = ("Base Color", "Alpha")
        shader.inputs["Roughness"].default_value = 1.0
        shader.inputs["Specular IOR Level"].default_value = 0.0
    shader.location = (200, 0)
    tree.links.new(shader.outputs[0], out.inputs[0])
    if images:
        colour, alpha = _image_nodes(mat, images)
        if prelit:
            # Without a name this node reads the active colour attribute.
            vertex = tree.nodes.new("ShaderNodeVertexColor")
            vertex.location = (-200, 300)
            if shading == "GAME":
                tree.links.new(vertex.outputs[0], shader.inputs["Vertex Colour"])
                shader.inputs["Prelit"].default_value = 1.0
            else:
                mix = tree.nodes.new("ShaderNodeMix")
                mix.data_type, mix.blend_type, mix.location = "RGBA", "MULTIPLY", (0, 200)
                mix.inputs[0].default_value = 1.0
                tree.links.new(colour, mix.inputs[6])
                tree.links.new(vertex.outputs[0], mix.inputs[7])
                colour = mix.outputs[2]
        tree.links.new(colour, shader.inputs[names[0]])
        tree.links.new(alpha, shader.inputs[names[1]])
    # The game draws front faces only.
    mat.use_backface_culling = True
    mat.surface_render_method = "BLENDED" if translucent else "DITHERED"
    # The DS does not blend translucent pixels over each other, because all
    # polygons have the same ID.
    mat.use_transparency_overlap = False
    refresh_material(mat)


def refresh_material(mat):
    """Copy the lighting colours of a material to its nodes."""
    s = mat.webfoot
    if s.kind == "AUTO":
        return
    diffuse, ambient = ((*(to_linear(c) for c in v), 1.0) for v in (s.diffuse, s.ambient))
    mat.diffuse_color = diffuse if s.kind == "FLAT" else (0.8, 0.8, 0.8, 1.0)
    for n in mat.node_tree.nodes if mat.node_tree else ():
        if n.type == "GROUP" and n.node_tree and "Ambient" in n.inputs:
            n.inputs["Diffuse"].default_value = diffuse
            n.inputs["Ambient"].default_value = ambient
        elif n.type == "BSDF_PRINCIPLED" and s.kind in ("FLAT", "DUMMY"):
            n.inputs["Base Color"].default_value = diffuse


def material_image(mat):
    """Image that a material shows: the first one upstream of its output."""
    if mat.node_tree is None:
        return None
    todo = [n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output]
    seen = set()
    while todo:
        n = todo.pop(0)
        if n in seen:
            continue
        seen.add(n)
        if n.type == "TEX_IMAGE" and n.image is not None:
            return n.image
        todo += [link.from_node for i in n.inputs for link in i.links]
    return None


# ---------------------------------------------------------------------------
# Textures
# ---------------------------------------------------------------------------

def image_from_dstex(path, name=None):
    with open(path, "rb") as f:
        data = f.read()
    tex = vw.decode_dstex(data)
    if tex is None:
        raise ValueError("%s is not a .dstex texture" % path)
    w, h = tex["w"], tex["h"]
    image = bpy.data.images.new(name or os.path.basename(path), w, h, alpha=True)
    image.alpha_mode = "CHANNEL_PACKED"
    rows = np.frombuffer(tex["rgba"], np.uint8).reshape(h, w, 4)[::-1]
    image.pixels.foreach_set((rows / 255.0).astype(np.float32).ravel())
    image.update()
    image.pack()
    image[STOCK_BYTES] = data
    return image


def image_pixels(image, limit=1024):
    """RGBA bytes of an image, top row first, with sides that the DS accepts.
    Also returns whether the image had to be resized."""
    w, h = image.size
    if not w or not h:
        raise wd.DssError("image '%s' has no pixels; is its file missing?" % image.name)

    def side(n):
        # Nearest power of two, by ratio.
        return min(max(8, 2 ** math.floor(math.log2(n) + 0.5)), limit)

    size = (side(w), side(h))
    source = image
    if size != (w, h):
        source = image.copy()
        source.scale(*size)
    px = np.empty(size[0] * size[1] * 4, np.float32)
    source.pixels.foreach_get(px)
    if source is not image:
        bpy.data.images.remove(source)
    px = px.reshape(size[1], size[0], 4)[::-1]
    if image.is_float:
        c = np.clip(px[..., :3], 0, 1)
        px = np.dstack([np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055),
                        px[..., 3]])
    return np.rint(np.clip(px, 0, 1) * 255).astype(np.uint8), size != (w, h)


def dstex_from_image(image, limit=1024):
    """.dstex bytes of an image, and whether it had to be resized.  An imported
    texture that was not edited keeps its original bytes."""
    fmt = None if image.webfoot.format == "AUTO" else int(image.webfoot.format)
    stock = image.get(STOCK_BYTES)
    if isinstance(stock, bytes) and fmt in (None, stock[0]) and tuple(image.size) == vw_size(stock):
        if vw.decode_dstex(stock)["rgba"] == image_pixels(image)[0].tobytes():
            return stock, False
    px, resized = image_pixels(image, limit)
    return wd.encode_dstex(px, fmt), resized


def texture_file_name(image):
    name = file_name(image.name)
    stem, ext = os.path.splitext(name)
    if ext.lower() == ".dstex":
        return name
    known = {".png", ".tga", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".exr", ".psd", ".webp", ".dds"}
    stem = stem if ext.lower() in known else name
    return re.sub(r"[^A-Za-z0-9_\-+~ .]", "_", stem) + ".dstex"


# ---------------------------------------------------------------------------
# Billboards
# ---------------------------------------------------------------------------

def billboard_target(scene, upright):
    """Empty whose rotation is that of a 0x23 (or 0x24) billboard.

    0x23: X = -camera right, Y = camera back, Z = camera up.
    0x24: the same X without its vertical part, Z = world up.
    """
    coll = bpy.data.collections.get(HELPER_COLLECTION)
    if coll is None:
        coll = bpy.data.collections.new(HELPER_COLLECTION)
        view, side, up = (bpy.data.objects.new("Webfoot " + n, None)
                          for n in ("Billboard View", "Billboard Side", "Upright Billboard View"))
        for o in (view, side, up):
            o.webfoot.node_type = "SKIP"
            o.empty_display_size = 0.1
            o.hide_render = True
            coll.objects.link(o)
        side.parent, side.location = view, (1, 0, 0)
        up.constraints.new("COPY_LOCATION").target = view
        track = up.constraints.new("LOCKED_TRACK")
        track.target, track.track_axis, track.lock_axis = side, "TRACK_X", "LOCK_Z"
        coll["view"], coll["upright"] = view, up
    if HELPER_COLLECTION not in scene.collection.children:
        scene.collection.children.link(coll)
        aim_billboards(scene)
    return coll["upright" if upright else "view"]


def aim_billboards(scene):
    """Attach the billboard helpers to the active camera of the scene."""
    coll = bpy.data.collections.get(HELPER_COLLECTION)
    if coll is None:
        return
    view = coll["view"]
    view.parent = scene.camera
    view.matrix_parent_inverse = IDENTITY
    if scene.camera is not None:
        view.matrix_basis = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    else:                               # as seen from the front, looking along +Y
        view.matrix_basis = Matrix.Diagonal((-1, -1, 1, 1))


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------

def skeleton_nodes(model, parent):
    """IDs of the nodes that become bones: everything that a skinned mesh refers
    to, the nodes above, and the transform nodes below."""
    nodes, root = model["nodes"], model["root"]["id"]
    seeds = [g["ref"]["id"] for n in nodes.values() if n["type"] == 0x74
             for g in n["groups"] if g["ref"] is not None]
    if not seeds:
        seeds = [i for i, n in nodes.items() if n["kind"] == "named" and n["name"].lower() == "bip01"]
    bones = set()
    for nid in seeds:
        while nid is not None and nid != root and nid not in bones:
            bones.add(nid)
            nid = parent.get(nid)

    def visit(node, inside):
        for c in node.get("children", ()):
            if c is None:
                continue
            moves = (c.get("transform") or {}).get("type") in (0x21, 0x22)
            if inside and (c["type"] in (0x10, 0x11, 0x14) or (moves and c["type"] == 0x12)):
                bones.add(c["id"])
            visit(c, c["id"] in bones)

    visit(model["root"], False)
    return bones


def child_order(root):
    """{node id: position in the scene tree}.  The IDs do not give the order of
    siblings, because a mesh defines its bones before the tree lists them."""
    order = {}

    def visit(node):
        order[node["id"]] = len(order)
        for c in node.get("children", ()):
            if c is not None:
                visit(c)

    visit(root)
    return order


def sample_locals(model, ids, frames):
    """{node id: [local matrix per frame]}."""
    nodes = model["nodes"]
    out = {i: [] for i in ids}
    for f in range(frames):
        pose = vw.Pose(model, f / FPS)
        for i in ids:
            out[i].append(to_matrix(pose.local(nodes[i].get("transform"))))
    return out


def set_curves(owner, action, path, index_count, values, group=""):
    """Write one key per frame, or a single key for a channel that never changes."""
    values = np.asarray(values, np.float32)
    for i in range(index_count):
        v = values[:, i]
        if np.abs(v - v[0]).max() < 1e-6:
            v = v[:1]
        fc = action.fcurve_ensure_for_datablock(owner, path, index=i, group_name=group)
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(v))
        fc.keyframe_points.foreach_set("co", np.column_stack([np.arange(len(v)), v]).ravel())
        # The game interpolates linearly between frames.
        fc.keyframe_points.foreach_set("interpolation", [1] * len(v))
        fc.update()


def key_matrices(owner, action, prefix, matrices, group=""):
    loc, rot, scl = [], [], []
    for m in matrices:
        l, r, s = m.decompose()
        if rot:
            r.make_compatible(rot[-1])
        loc.append(l)
        rot.append(r)
        scl.append(s)
    set_curves(owner, action, prefix + "location", 3, loc, group)
    set_curves(owner, action, prefix + "rotation_quaternion", 4, rot, group)
    # Some shipped scales are 4095/4096.  That is rounding, not animation.
    if np.abs(np.array(scl) - 1.0).max() > 0.001:
        set_curves(owner, action, prefix + "scale", 3, scl, group)


def new_action(owner, name, frames):
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    action.use_frame_range = True
    action.frame_start, action.frame_end = 0, frames - 1
    action.use_cyclic = True
    (owner.animation_data or owner.animation_data_create()).action = action
    return action


def key_bones(arm, name, tracks, frames, keep_lengths=False):
    """Create an action from {bone name: [local matrix per frame]}.

    The matrices are the file's, relative to the parent bone.  They give the same
    motion for any rest pose.
    """
    action = new_action(arm, name, frames)
    axis = axis_matrix(arm.data)
    for bone_name, matrices in tracks.items():
        bone = arm.data.bones[bone_name]
        before = bone.matrix_local.inverted()
        if bone.parent is not None:
            before = before @ bone.parent.matrix_local @ axis.inverted()
        basis = [before @ m @ axis for m in matrices]
        if keep_lengths and bone.parent is not None:
            for m in basis:
                m.translation = (0, 0, 0)
        arm.pose.bones[bone_name].rotation_mode = "QUATERNION"
        key_matrices(arm, action, 'pose.bones["%s"].' % bpy.utils.escape_identifier(bone_name),
                     basis, bone_name)
    return action


def snap_rotation(m):
    """Matrix that turns m about its own origin to the nearest right angles, or
    the identity if it is far from them."""
    r = np.array(m)[:3, :3]
    s = np.zeros((3, 3))
    rows = np.abs(r).argmax(axis=0)
    s[rows, range(3)] = np.sign(r[rows, range(3)])
    if len(set(rows)) < 3 or np.linalg.det(s) < 0 or np.trace(s.T @ r) < 1 + 2 * math.cos(math.radians(35)):
        return np.eye(4)
    out = np.eye(4)
    out[:3, :3] = s @ r.T
    out[:3, 3] = np.array(m)[:3, 3] - out[:3, :3] @ np.array(m)[:3, 3]
    return out


class Importer:
    def __init__(self, context, shading="GAME", reorient=True, setup_scene=True, unpacked=None):
        self.context = context
        self.shading = shading
        self.reorient = reorient
        self.setup_scene = setup_scene
        self.unpacked = unpacked
        self.stores = {}
        self.images = {}
        self.materials = {}
        self.warnings = []

    # ---- textures and materials

    def texture_path(self, name):
        path = self.folder.get(name.lower())
        if path is None and self.store is not None:
            prefix = self.store.resolve_prefix(self.model, self.texture_names)
            path = self.store._find_file(prefix, name.lower()) if prefix else None
        return path

    def image(self, name):
        path = self.texture_path(name)
        key = path or name.lower()
        if key not in self.images:
            if path is not None:
                self.images[key] = image_from_dstex(path, name)
            else:
                self.warnings.append("texture %s not found" % name)
                image = self.images[key] = bpy.data.images.new(name, 8, 8)
                image.generated_color = (1, 0, 1, 1)
                image[MISSING] = True
        return self.images[key]

    def leaves(self, material, flag):
        """(material node, bitmap or colour nodes) that a geometry group shows."""
        while material is not None and material["type"] == 0x90:
            refs = material["refs"]
            material = refs[flag % len(refs)] if refs else None
        if material is not None and material["type"] == 0x94:
            return material, [vw.resolve_material(r, flag) for r in material["refs"]]
        return material, [material]

    def material(self, node, flag, prelit):
        """Blender material for a geometry group.  Nodes with equal content share it."""
        source, leaves = self.leaves(node, flag)

        def content(n):
            if n is None:
                return None
            if n["type"] == 0x92:
                return self.texture_path(n["name"]) or n["name"].lower(), n["dif_amb"]
            return n["type"], n["value"]

        moving = source is not None and source["type"] == 0x94
        leaf = leaves[0]
        bitmaps = [n for n in leaves if n is not None and n["type"] == 0x92]
        prelit = prelit and bool(bitmaps)
        key = (tuple(content(n) for n in leaves),
               (source["fps"], source["time_offset"]) if moving else None, prelit)
        if key in self.materials:
            return self.materials[key]
        if bitmaps:
            name = os.path.splitext(bitmaps[0]["name"])[0]
        elif leaf is not None and leaf["type"] == 0x93:
            name = "Debug"
        else:
            name = "Flat %02X%02X%02X" % tuple(round(c * 255) for c in vw.material_colours(leaf)[0])
        mat = bpy.data.materials.new(name)
        s = mat.webfoot
        if moving and len(bitmaps) != len(leaves):
            self.warnings.append("animated material %s: entries without a texture were dropped" % name)
        s.diffuse, s.ambient = vw.material_colours(bitmaps[0] if bitmaps else leaf)
        if moving and bitmaps:
            s.kind, s.fps, s.offset = "ANIMATED", source["fps"], source["time_offset"]
            for n in bitmaps:
                s.frames.add().image = self.image(n["name"])
        elif bitmaps:
            s.kind = "BITMAP"
        else:
            s.kind = "DUMMY" if leaf is not None and leaf["type"] == 0x93 else "FLAT"
        images = [self.image(n["name"]) for n in bitmaps]
        translucent = any((i.get(STOCK_BYTES) or b"\0")[0] in (1, 6) for i in images)
        build_nodes(mat, images, self.shading, prelit, translucent)
        self.materials[key] = mat
        return mat

    # ---- meshes

    def fill_mesh(self, mesh, verts, corners, group_of_face, flags):
        """Add faces and return the corner indices that were kept, in order.

        A triangle that uses one vertex twice has no area and is dropped.  A
        triangle on the same three vertices as an earlier one (the back of a
        two-sided surface) gets its own vertices, because Blender does not keep
        duplicate faces.  Returns also, for each vertex, the vertex it copies.
        """
        verts = [tuple(v) for v in verts]
        copy_of = list(range(len(verts)))
        faces, kept, slots, seen = [], [], [], set()
        for f, tri in enumerate(corners):
            tri = [int(v) for v in tri]
            key = frozenset(tri)
            if len(key) < 3:
                continue
            if key in seen:
                base = len(verts)
                verts += [verts[v] for v in tri]
                copy_of += tri
                tri = [base, base + 1, base + 2]
            seen.add(key)
            faces.append(tri)
            kept += [f * 3, f * 3 + 1, f * 3 + 2]
            slots.append(flags.index(group_of_face[f]))
        mesh.from_pydata(verts, [], faces)
        mesh.polygons.foreach_set("material_index", slots)
        mesh.shade_smooth()
        return np.array(kept, int), copy_of

    def static_mesh(self, shape, name):
        """(mesh, material index of each slot) for a 0x70 to 0x73 shape."""
        groups = [g for g in vw.static_groups(shape) if g["count"]]
        flags = sorted(set(g["flag"] for g in groups))
        mesh = bpy.data.meshes.new(name)
        mesh.webfoot.grid = shape["pointA"] + shape["pointB"]
        if not groups:
            return mesh, flags
        join = lambda key, size: np.array([v for g in groups for v in g[key][:g["count"]]],
                                          float).reshape(-1, size)
        verts, index = np.unique(join("pos", 3), axis=0, return_inverse=True)
        of_face = [g["flag"] for g in groups for _ in range(g["count"] // 3)]
        kept, _ = self.fill_mesh(mesh, verts, index.reshape(-1, 3), of_face, flags)
        if groups[0]["uv"] is not None:
            self.set_uvs(mesh, join("uv", 2)[kept])
        if groups[0]["col"] is not None:
            col = join("col", 3)[kept]
            layer = mesh.color_attributes.new(COLOUR_NAME, "BYTE_COLOR", "CORNER")
            layer.data.foreach_set("color_srgb", np.column_stack([col, np.ones(len(col))])
                                   .astype(np.float32).ravel())
        mesh.normals_split_custom_set([Vector(n).normalized() for n in join("nrm", 3)[kept]])
        mesh.update()
        return mesh, flags

    @staticmethod
    def set_uvs(mesh, uv):
        layer = mesh.uv_layers.new(name=UV_NAME)
        # The game's V axis points down.
        layer.uv.foreach_set("vector", (uv * (1, -1) + (0, 1)).astype(np.float32).ravel())

    def skinned_mesh(self, shape, name, verts):
        """(mesh, material index of each slot, source of each vertex)."""
        groups = [g for g in shape["vertex_groups"] if g["count"]]
        flags = sorted(set(g["flag"] for g in groups))
        mesh = bpy.data.meshes.new(name)
        if not groups:
            mesh.from_pydata(verts, [], [])
            return mesh, flags, list(range(len(verts)))
        rec = np.vstack([np.frombuffer(g["raw"], "<u2").reshape(-1, 6) for g in groups]).astype(int)
        of_face = [g["flag"] for g in groups for _ in range(g["count"])]
        kept, copy_of = self.fill_mesh(mesh, verts, rec[:, :3], of_face, flags)
        words = np.frombuffer(shape["uv_raw"], "<i2").reshape(-1, 2) / 256.0
        self.set_uvs(mesh, words[rec[:, 3:].ravel()[kept]])
        mesh.update()
        return mesh, flags, copy_of

    def shape_object(self, node, name):
        """Mesh object of a static render node."""
        shape = node["shape"]
        shapes = [shape]
        if shape is not None and shape["type"] == 0x75:
            shapes = [vw.resolve_shape(r) for r in shape["refs"]]
        shapes = [s for s in shapes if s is not None]
        for s in shapes:
            if s["id"] not in self.meshes:
                self.meshes[s["id"]] = self.static_mesh(s, name)
        built = [self.meshes[s["id"]] for s in shapes]
        mesh, flags = built[0] if built else (bpy.data.meshes.new(name), [])
        obj = bpy.data.objects.new(name, mesh)
        self.set_materials(obj, node["material"], flags)
        if shape is not None and shape["type"] == 0x75:
            obj.webfoot.shape_fps = shape["fps"]
            for m, f in built:
                obj.webfoot.shape_frames.add().mesh = m
                self.set_materials(bpy.data.objects.new("tmp", m), node["material"], f, True)
        return obj

    def set_materials(self, obj, material, flags, temporary=False):
        """Fill the slots.  Nodes can share a shape and use other materials, so
        only the first user puts its materials in the mesh."""
        mats = [self.material(material, f, is_prelit(obj.data)) for f in flags]
        if not obj.data.materials:
            for m in mats:
                obj.data.materials.append(m)
        else:
            for slot, m in zip(obj.material_slots, mats):
                if slot.material != m:
                    slot.link = "OBJECT"
                    slot.material = m
        if temporary:
            bpy.data.objects.remove(obj)

    # ---- skeleton

    def rest_pose(self, frames):
        """{bone node id: rest matrix, numpy, in the file's axes}."""
        ids = sorted(self.bones)
        nodes = self.model["nodes"]
        local = sample_locals(self.model, ids, frames)
        worlds = []
        for f in range(frames):
            pose = vw.Pose(self.model, f / FPS)
            worlds.append({i: np.array(to_matrix(pose.world(i))) for i in ids})
        rest, start = {}, 0
        for shape in (n for n in nodes.values() if n["type"] == 0x74):
            bones = [g["ref"]["id"] for g in shape["groups"]]
            at = {b: k for k, b in enumerate(bones)}
            joints = [(at[self.parent[b]], k, np.array(local[b][0])[:3, 3])
                      for b, k in at.items() if self.parent.get(b) in at]
            pos, weight = wd.skin_records(shape)
            pose, start = wd.recover_bind_pose(
                pos, weight, np.array([[w[b] for b in bones] for w in worlds]), joints)
            for b, k in at.items():
                rest.setdefault(b, pose[k])
        # Bones without vertices follow their neighbours.
        inner = {i: self.parent[i] for i in ids if self.parent.get(i) in self.bones}
        for _ in ids:
            for i, p in inner.items():
                if i in rest and p not in rest:
                    rest[p] = rest[i] @ np.linalg.inv(np.array(local[i][start]))

        def down(i):
            if i not in rest:
                rest[i] = (down(inner[i]) @ np.array(local[i][start]) if i in inner
                           else worlds[start][i])
            return rest[i]

        def top(i):
            while i in inner:
                i = inner[i]
            return i

        for i in ids:
            down(i)
        # Remove the lean that the root has in the start frame.
        turn = {t: snap_rotation(rest[t]) for t in ids if t not in inner}
        return {i: turn[top(i)] @ rest[i] for i in ids}

    def build_armature(self, name, coll, frames):
        nodes, ids = self.model["nodes"], sorted(self.bones)
        rest = self.rest_pose(frames)
        data = bpy.data.armatures.new(name)
        data.webfoot.bone_axis = "X" if self.reorient else "Y"
        arm = bpy.data.objects.new(name, data)
        coll.objects.link(arm)
        axis = axis_matrix(data)
        self.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        made = {}
        length = {}
        for i in ids:
            inv = np.linalg.inv(rest[i])
            reach = [float((inv @ rest[c["id"]])[0 if self.reorient else 1, 3])
                     for c in nodes[i].get("children", ()) if c["id"] in rest]
            length[i] = max(reach, default=0.0)
        for i in ids:
            size = length[i] if length[i] > 0.01 else 0.4 * length.get(self.parent.get(i), 0.0)
            b = data.edit_bones.new(nodes[i]["name"] or "Bone")
            b.tail = (0, max(size, 0.02), 0)
            b.matrix = Matrix(rest[i].tolist()) @ axis
            made[i] = b
        for i, b in made.items():
            b.parent = made.get(self.parent.get(i))
        self.bone_names = {i: b.name for i, b in made.items()}
        bpy.ops.object.mode_set(mode="OBJECT")
        types = {0x10: "GROUP", 0x14: "HELPER"}
        for i, n in self.bone_names.items():
            s = data.bones[n].webfoot
            s.node_type, s.order = types.get(nodes[i]["type"], "TRANSFORM"), self.order[i]
        return arm

    def skinned_object(self, node, name, arm):
        shape = node["shape"]
        pos, weight = wd.skin_records(shape)
        bones = [self.bone_names[g["ref"]["id"]] for g in shape["groups"]]
        # Use the matrices as Blender stores them, so that rounding cancels out.
        back = axis_matrix(arm.data).inverted()
        rest = np.array([arm.data.bones[b].matrix_local @ back for b in bones])
        verts = wd._blend(rest, pos, weight)[0]
        world = np.array(to_matrix(vw.Pose(self.model).world(node["id"])).inverted())
        verts = verts @ world[:3, :3].T + world[:3, 3]
        mesh, flags, copy_of = self.skinned_mesh(shape, name, verts.tolist())
        obj = bpy.data.objects.new(name, mesh)
        self.set_materials(obj, node["material"], flags)
        copies = {}
        for v, source in enumerate(copy_of):
            copies.setdefault(source, []).append(v)
        # The order of the groups is the order of the bones in the file.
        for b, bone in enumerate(bones):
            group = obj.vertex_groups.new(name=bone)
            for v in np.nonzero(weight[b] > 0)[0]:
                group.add(copies[int(v)], float(weight[b, v]), "REPLACE")
        obj.modifiers.new("Armature", "ARMATURE").object = arm
        # The game adds up the area-weighted normals of the deformed triangles.
        normals = obj.modifiers.new("Game Normals", "WEIGHTED_NORMAL")
        normals.mode, normals.weight, normals.keep_sharp = "FACE_AREA", 50, False
        return obj

    # ---- other nodes

    def camera_object(self, node, name):
        data = bpy.data.cameras.new(name)
        p = node["projection"]
        # 4:3 screen; the sensor width of a new camera is 36 mm.
        data.lens = p[0] * data.sensor_width / 2.0
        if abs(p[10] - 1.0) > 1e-6 and abs(p[10] + 1.0) > 1e-6:
            data.clip_start = p[14] / (p[10] - 1.0)
            data.clip_end = p[14] / (p[10] + 1.0)
        data.shift_x, data.shift_y = p[8] / 2.0, p[9] / 2.0 * SCREEN[1] / SCREEN[0]
        return bpy.data.objects.new(name, data)

    def curve_object(self, node, name):
        data = bpy.data.curves.new(name, "CURVE")
        data.dimensions = "3D"
        keys = node["path"]["keys"]
        if keys:
            spline = data.splines.new("BEZIER")
            spline.bezier_points.add(len(keys) - 1)
            for p in spline.bezier_points:
                p.handle_left_type = p.handle_right_type = "FREE"
            points = spline.bezier_points
            points[0].co = points[0].handle_left = keys[0][10:13]
            for a, b, k in zip(points, points[1:], keys):
                c3, c2, c1, c0 = (Vector(k[i:i + 3]) for i in (1, 4, 7, 10))
                a.handle_right = c0 + c1 / 3
                b.handle_left = c0 + c1 * 2 / 3 + c2 / 3
                b.co = c0 + c1 + c2 + c3
            points[-1].handle_right = points[-1].co
            data[PATH_TIMES] = [k[0] for k in keys]
        return bpy.data.objects.new(name, data)

    def make_object(self, node, arm):
        name, typ = node["name"], node["type"]
        if typ == 0x12:
            if node["shape"] is not None and node["shape"]["type"] == 0x74:
                return self.skinned_object(node, name, arm)
            return self.shape_object(node, name)
        if typ == 0xA0:
            return self.camera_object(node, name)
        if typ == 0x13:
            return self.curve_object(node, name)
        obj = bpy.data.objects.new(name, None)
        obj.empty_display_type, obj.empty_display_size = "ARROWS", 0.25
        obj.webfoot.node_type = {0x10: "GROUP", 0x11: "TRANSFORM"}.get(typ, "HELPER")
        return obj

    # ---- whole files

    def load(self, path):
        """Import a file into a new collection.  Returns (armature or None, objects)."""
        self.model = model = vw.parse_model(path)
        nodes, root = model["nodes"], model["root"]
        name = os.path.splitext(os.path.basename(path))[0]
        folder = os.path.dirname(os.path.abspath(path))
        self.folder = {f.lower(): os.path.join(folder, f) for f in os.listdir(folder)
                       if f.lower().endswith(".dstex")}
        self.texture_names = sorted(set(n["name"].lower() for n in nodes.values()
                                        if n["type"] == 0x92 and n["name"]))
        unpacked = self.unpacked or find_unpacked(path)
        if unpacked and unpacked not in self.stores:
            self.stores[unpacked] = vw.TextureStore(unpacked)
        self.store = self.stores.get(unpacked)
        self.meshes = {}
        self.parent = parent = vw.build_parents(model)
        self.order = child_order(root)
        self.bones = skeleton_nodes(model, parent)
        hidden = vw.hidden_nodes(model)
        frames = max(1, vw.animation_frame_count(model))
        base = to_matrix(vw.local_transform(root))

        coll = bpy.data.collections.new(name)
        self.context.scene.collection.children.link(coll)
        undrawn = None
        arm = self.build_armature(name, coll, frames) if self.bones else None

        objects = {}
        drawn = [n for i, n in sorted(nodes.items())
                 if (n["kind"] == "named" or n["type"] == 0xA0) and i != root["id"]
                 and (i not in self.bones or n["type"] == 0x12)]
        for n in drawn:
            obj = objects[n["id"]] = self.make_object(n, arm)
            obj.webfoot.order = self.order[n["id"]]
            if n["id"] in hidden:
                obj.display_type, obj.hide_render = "WIRE", True
                if undrawn is None:
                    undrawn = bpy.data.collections.new(name + " (not drawn)")
                    coll.children.link(undrawn)
                undrawn.objects.link(obj)
            else:
                coll.objects.link(obj)

        moving = [i for i, n in nodes.items() if i in objects and i not in self.bones
                  and (n.get("transform") or {}).get("type") in (0x21, 0x22)]
        tracks = sample_locals(model, moving + sorted(self.bones), frames)
        for i, obj in objects.items():
            self.place(nodes[i], obj, objects, arm, base, tracks.get(i), frames)
        if arm is not None:
            top = {i: [base @ m for m in tracks[i]] if parent.get(i) == root["id"] else tracks[i]
                   for i in self.bones}
            key_bones(arm, name, {self.bone_names[i]: m for i, m in top.items()}, frames)

        if self.setup_scene:
            self.prepare_scene(objects, frames)
        # The export writes the active collection.
        layer = self.context.view_layer
        layer.active_layer_collection = layer.layer_collection.children[coll.name]
        layer.update()
        return arm, list(objects.values())

    def place(self, node, obj, objects, arm, base, track, frames):
        """Set parent, transform and billboard constraint of an object."""
        pid = node["id"] if node["id"] in self.bones else self.parent.get(node["id"])
        local = base if pid == self.model["root"]["id"] else IDENTITY
        if pid in self.bones:
            bone = arm.data.bones[self.bone_names[pid]]
            obj.parent, obj.parent_type, obj.parent_bone = arm, "BONE", bone.name
            # Blender measures from the tail of the bone.
            obj.matrix_parent_inverse = (Matrix.Translation((0, -bone.length, 0))
                                         @ axis_matrix(arm.data).inverted())
            if pid == node["id"]:
                obj.webfoot.bone_shape = True
                obj.name = node["name"] + " (mesh)"
                return
        elif pid in objects:
            obj.parent = objects[pid]
        elif arm is not None and node["type"] == 0x12 and obj.vertex_groups:
            obj.parent = arm
        tr = node.get("transform")
        if tr is not None and tr["type"] in (0x23, 0x24):
            upright = tr["type"] == 0x24
            obj.webfoot.billboard = "UPRIGHT" if upright else "FULL"
            obj.location = local @ Vector(tr["offset"])
            con = obj.constraints.new("COPY_ROTATION")
            con.target = billboard_target(self.context.scene, upright)
            return
        if tr is not None and tr["type"] == 0x20:
            obj.webfoot.words = tr["words"]
        obj.matrix_basis = local @ to_matrix(vw.Pose(self.model).local(tr))
        track = [local @ m for m in track or ()]
        if track:
            obj.rotation_mode = "QUATERNION"
            key_matrices(obj, new_action(obj, obj.name, frames), "", track)
        if any(not close(m, Matrix.LocRotScale(*m.decompose()), 2e-3)
               for m in track or [obj.matrix_basis.copy()]):
            self.warnings.append("'%s' is sheared; Blender shows it without the shear" % node["name"])

    def prepare_scene(self, objects, frames):
        scene = self.context.scene
        scene.render.fps, scene.render.fps_base = FPS, 1.0
        if frames > 1:
            scene.frame_start, scene.frame_end = 0, frames - 1
            scene.frame_set(0)
        # The materials calculate display values.
        scene.view_settings.view_transform = "Standard"
        cameras = [o for o in objects.values() if o.type == "CAMERA"]
        if cameras:
            scene.render.resolution_x, scene.render.resolution_y = SCREEN
            if scene.camera is None:
                scene.camera = next((c for c in cameras if c.name.startswith("Camera_Default")),
                                    cameras[0])
        aim_billboards(scene)

    def load_animation(self, path, arm, keep_lengths=False):
        """Add the animation of a file to an armature, matching bones by name."""
        model = vw.parse_model(path)
        parent = vw.build_parents(model)
        frames = max(1, vw.animation_frame_count(model))
        names = {file_name(b.name): b.name for b in arm.data.bones}
        # Not every actor has a skinned mesh in each file, so go by the names.
        ids = {n["name"]: i for i, n in model["nodes"].items()
               if n["kind"] == "named" and n["name"] in names}
        if not ids:
            raise ValueError("%s has no bones in common with '%s'" % (os.path.basename(path), arm.name))
        lost = []
        for name in list(ids):
            up = arm.data.bones[names[name]].parent
            pid = parent.get(ids[name])
            if pid == model["root"]["id"]:
                pid = None
            if (ids.get(file_name(up.name)) if up else None) != pid:
                lost.append(name)
                del ids[name]
        if lost:
            self.warnings.append("%s: %d bones have another parent and were skipped (%s)" % (
                os.path.basename(path), len(lost), ", ".join(lost[:3])))
        tracks = sample_locals(model, list(ids.values()), frames)
        return key_bones(arm, os.path.splitext(os.path.basename(path))[0],
                         {names[n]: tracks[i] for n, i in ids.items()}, frames, keep_lengths)


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

class _Node:
    """A node of the file before it is written."""

    def __init__(self, name, order, obj=None, bone=None):
        self.name, self.order, self.obj, self.bone = name, order, obj, bone
        self.parent = None
        self.children = []
        self.world = []             # matrix per frame, as the game will have it
        self.bake = IDENTITY        # rest of the object's matrix, applied to its data
        self.mesh_obj = obj if obj is not None and obj.type == "MESH" else None


def armature_actions(arm):
    """Actions that animate at least one bone of an armature."""
    paths = {'pose.bones["%s"]' % bpy.utils.escape_identifier(b.name) for b in arm.data.bones}
    return [a for a in bpy.data.actions
            if any(fc.data_path.rpartition(".")[0] in paths
                   for layer in a.layers for strip in layer.strips
                   for bag in strip.channelbags for fc in bag.fcurves)]


def assign_action(owner, action):
    data = owner.animation_data or owner.animation_data_create()
    data.action = action
    if action is not None and data.action_slot is None and data.action_suitable_slots:
        data.action_slot = data.action_suitable_slots[0]


def mesh_corners(mesh):
    """Triangle corners of a mesh as arrays: loop index, vertex index, and the
    material index of each triangle."""
    mesh.calc_loop_triangles()
    n = len(mesh.loop_triangles)
    loops, verts, mats = np.empty(n * 3, np.int32), np.empty(n * 3, np.int32), np.empty(n, np.int32)
    mesh.loop_triangles.foreach_get("loops", loops)
    mesh.loop_triangles.foreach_get("vertices", verts)
    mesh.loop_triangles.foreach_get("material_index", mats)
    return loops, verts, mats


def mesh_array(collection, attribute, size):
    out = np.empty(len(collection) * size, np.float32)
    collection.foreach_get(attribute, out)
    return out.reshape(-1, size).astype(float)


def mesh_uvs(mesh, loops):
    layer = mesh.uv_layers.active
    if layer is None:
        return None
    return mesh_array(layer.uv, "vector", 2)[loops] * (1, -1) + (0, 1)


class Exporter:
    def __init__(self, context, objects, apply_modifiers=True, max_influences=6, max_texture=256):
        self.context = context
        self.scene = context.scene
        self.apply_modifiers = apply_modifiers
        self.max_influences = max_influences
        self.max_texture = max_texture
        self.still = False          # export the current pose without animation
        self.warnings = []
        self.textures = {}          # lower-case file name -> (file name, image)
        objects = [o for o in objects if o.webfoot.node_type != "SKIP"]
        self.arms = [o for o in objects if o.type == "ARMATURE"]
        self.objects = [o for o in objects if o.type in ("MESH", "EMPTY", "CAMERA", "CURVE")]
        for o in self.objects:
            arm = self.armature_of(o)
            if arm is not None and arm not in self.arms:
                self.arms.append(arm)
        other = sorted(set(o.type.lower() for o in objects) - {"mesh", "empty", "camera", "curve", "armature"})
        if other:
            self.warn("objects of these types were left out: " + ", ".join(other))
        if not self.objects and not self.arms:
            raise wd.DssError("there is nothing to export")

    def warn(self, text):
        if text not in self.warnings:
            self.warnings.append(text)

    @staticmethod
    def armature_of(obj):
        """Armature that deforms a mesh object, or None."""
        if obj.type != "MESH" or not obj.vertex_groups:
            return None
        return next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object), None)

    # ---- scene graph

    def times(self):
        """Scene frames to sample, one for each 30 fps frame of the file."""
        if self.still:
            return [self.scene.frame_current]
        spans = []
        for arm in self.arms:
            action = arm.animation_data and arm.animation_data.action
            if action:
                spans.append(tuple(action.frame_range))
        if not spans and any(o.animation_data and (o.animation_data.action or o.animation_data.drivers)
                             for o in self.objects + self.arms):
            spans.append((self.scene.frame_start, self.scene.frame_end))
        if not spans:
            return [self.scene.frame_current]
        start, end = min(s[0] for s in spans), max(s[1] for s in spans)
        rate = self.scene.render.fps / self.scene.render.fps_base
        count = max(1, round((end - start + 1) * FPS / rate))
        if count > wd.MAX_FRAMES:
            raise wd.DssError("the animation has %d frames at 30 fps; the limit is %d. Set the frame "
                              "range of the action" % (count, wd.MAX_FRAMES))
        return [start + i * rate / FPS for i in range(count)]

    def make_nodes(self):
        """Create a _Node for each object and bone and connect them."""
        nodes, bones = {}, {}
        for arm in self.arms:
            keep = set()
            users = {o.parent_bone for o in self.objects if o.parent == arm and o.parent_type == "BONE"}
            for b in arm.data.bones:
                if b.use_deform or b.name in users:
                    while b is not None and b not in keep:
                        keep.add(b)
                        b = b.parent
            for b in arm.data.bones:
                if b in keep:
                    bones[arm, b.name] = _Node(file_name(b.name), b.webfoot.order, bone=(arm, b))
        for o in self.objects:
            nodes[o] = _Node(file_name(o.name), o.webfoot.order, obj=o)

        def above(o):
            """Node that contains an object, looking past objects that have none."""
            while True:
                p = o.parent
                if p is None:
                    return None
                if o.parent_type == "BONE" and (p, o.parent_bone) in bones:
                    return bones[p, o.parent_bone]
                if p in nodes and p.type == "CAMERA":
                    self.warn("cameras cannot have children; '%s' was moved up" % o.name)
                elif p in nodes:
                    return nodes[p]
                o = p

        for o, n in list(nodes.items()):
            p = above(o)
            if o.webfoot.bone_shape and p is not None and p.bone and o.type == "MESH":
                if p.mesh_obj is None:
                    p.mesh_obj = o
                    nodes[o] = p        # children of the mesh go to the bone
                    continue
                self.warn("bone '%s' has more than one mesh of its own" % p.name)
            n.parent = p
        for (arm, _), n in bones.items():
            up = n.bone[1].parent
            n.parent = bones[arm, up.name] if up else above(arm)
        self.bones = bones
        everything = list(dict.fromkeys(list(bones.values()) + list(nodes.values())))
        for n in everything:
            if n.parent is not None:
                n.parent.children.append(n)
        for n in everything:
            n.children.sort(key=lambda c: (c.order or 1 << 30, c.name))
        self.nodes = everything
        self.node_of = nodes
        return sorted((n for n in everything if n.parent is None),
                      key=lambda c: (c.order or 1 << 30, c.name))

    def sample(self, times):
        """Record the matrices of all nodes at the given frames."""
        scene = self.scene
        now = scene.frame_current, scene.frame_subframe
        world = {o: [] for o in self.objects + self.arms}
        pose = {key: [] for key in self.bones}
        for t in times:
            if len(times) > 1:
                scene.frame_set(math.floor(t), subframe=t - math.floor(t))
            graph = self.context.evaluated_depsgraph_get()
            for o in world:
                world[o].append(o.evaluated_get(graph).matrix_world.copy())
            for arm in self.arms:
                live = arm.evaluated_get(graph).pose.bones
                for key in pose:
                    if key[0] == arm:
                        pose[key].append(live[key[1]].matrix.copy())
        if len(times) > 1:
            scene.frame_set(now[0], subframe=now[1])

        self.arm_scale = {}
        for arm in self.arms:
            s = world[arm][0].to_scale()
            if min(s) <= 0 or max(s) - min(s) > 0.001 * max(s):
                raise wd.DssError("apply the scale of armature '%s' first; it is not the same on "
                                  "all axes" % arm.name)
            self.arm_scale[arm] = sum(s) / 3
        for key, n in self.bones.items():
            arm = key[0]
            back = axis_matrix(arm.data).inverted() @ Matrix.Scale(1 / self.arm_scale[arm], 4)
            for w, p in zip(world[arm], pose[key]):
                m = w @ p @ back
                n.world.append(rigid(m) if max(abs(s - 1) for s in m.to_scale()) < 0.001 else m)
        for n in self.nodes:
            if n.obj is None or n.world:
                continue
            exact = world[n.obj]
            n.world = [rigid(m) for m in exact]
            # The scale goes into the mesh, because the game's lighting is wrong
            # for scaled nodes.  That is impossible if the scale is animated.
            n.bake = n.world[0].inverted() @ exact[0]
            if close(n.bake, IDENTITY, 1e-3):
                n.bake = IDENTITY       # only the rounding of an imported matrix
            if n.mesh_obj and not all(close(a.inverted() @ b, n.bake, 1e-3)
                                      for a, b in zip(n.world, exact)):
                n.world, n.bake = exact, IDENTITY.copy()
        for n in self.nodes:
            if n.bone and n.mesh_obj:
                n.bake = n.world[0].inverted() @ world[n.mesh_obj][0]
        self.object_world = world

    # ---- materials

    def bitmap(self, image, diffuse, ambient):
        name = texture_file_name(image)
        stem, n = os.path.splitext(name)[0], 1
        while self.textures.get(name.lower(), (name, image))[1] != image:
            n += 1
            name = "%s_%d.dstex" % (stem, n)
        self.textures[name.lower()] = (name, image)
        key = "bitmap", name, tuple(diffuse), tuple(ambient)
        return self.shared(key, lambda: wd.bitmap_material(name, diffuse, ambient))

    def shared(self, key, make):
        if key not in self.cache:
            self.cache[key] = make()
        return self.cache[key]

    def material(self, mat):
        if mat is None:
            return self.shared("none", lambda: wd.flat_material((0.8,) * 3))
        s = mat.webfoot
        image = material_image(mat)
        if s.kind == "ANIMATED":
            images = [f.image for f in s.frames if f.image]
            if images:
                refs = [self.bitmap(i, s.diffuse, s.ambient) for i in images]
                return self.shared(("animated", mat.name),
                                   lambda: wd.animated_material(refs, s.fps, s.offset))
            self.warn("animated material '%s' has no textures" % mat.name)
        elif s.kind == "DUMMY":
            return self.shared("dummy", wd.dummy_material)
        elif s.kind != "FLAT" and image is not None:
            if s.kind == "AUTO":
                return self.bitmap(image, GREY, GREY)
            return self.bitmap(image, s.diffuse, s.ambient)
        elif s.kind == "BITMAP":
            self.warn("material '%s' has no image texture; its diffuse colour is used" % mat.name)
        colour = tuple(s.diffuse)
        if s.kind == "AUTO":
            shader = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) \
                if mat.node_tree else None
            base = shader.inputs["Base Color"].default_value if shader else mat.diffuse_color
            colour = tuple(to_display(min(1.0, max(0.0, c))) for c in base[:3])
        return self.shared(("flat", wd.bgr555(colour)), lambda: wd.flat_material(colour))

    def slots(self, obj, used):
        """Material node for the slots in use.  The game loads every texture that
        a file mentions, so unused slots are left out."""
        mats = [s.material for s in obj.material_slots] or [None]
        refs = [self.material(mats[min(i, len(mats) - 1)]) for i in used] or [self.material(mats[0])]
        if len(refs) == 1:
            return refs[0]
        return self.shared(("composite", *(id(r) for r in refs)), lambda: wd.composite_material(refs))

    # ---- shapes

    def with_mesh(self, obj, function, skinned=False):
        """Call function(mesh) with the mesh to export."""
        if not self.apply_modifiers and not skinned:
            return function(obj.data)
        off = [m for m in obj.modifiers if skinned and m.show_viewport
               and (m.type in ("ARMATURE", "WEIGHTED_NORMAL") or not self.apply_modifiers)]
        for m in off:
            m.show_viewport = False
        try:
            self.context.view_layer.update()
            live = obj.evaluated_get(self.context.evaluated_depsgraph_get())
            try:
                return function(live.to_mesh())
            finally:
                live.to_mesh_clear()
        finally:
            for m in off:
                m.show_viewport = True

    def static_shape(self, node):
        obj = node.mesh_obj
        if obj.webfoot.shape_frames:
            parts = [self.static_data(f.mesh, node.bake) for f in obj.webfoot.shape_frames if f.mesh]
            # All frames share the material list, so number the slots alike.
            used = sorted(set(i for p in parts for i in p[1]))
            shapes = [self.finish_static(p, used) for p in parts]
            return wd.animated_shape(shapes, obj.webfoot.shape_fps), used
        plain = not self.apply_modifiers or not (obj.modifiers or obj.data.shape_keys)
        key = ("shape", obj.data.name if plain else obj.name,
               tuple(round(v, 5) for row in node.bake for v in row))

        def make():
            part = self.with_mesh(obj, lambda m: self.static_data(m, node.bake))
            return self.finish_static(part, part[1]), part[1]

        return self.shared(key, make)

    def static_data(self, mesh, bake):
        """(corner arrays, used slots, vertex grid of the import)."""
        loops, verts, mats = mesh_corners(mesh)
        if not len(loops):
            return None, [], None
        m = np.array(bake)
        pos = mesh_array(mesh.vertices, "co", 3)[verts]
        nrm = mesh_array(mesh.corner_normals, "vector", 3)[loops]
        grid = tuple(mesh.webfoot.grid)
        if not close(bake, IDENTITY, 1e-5):
            grid = None
            pos = pos @ m[:3, :3].T + m[:3, 3]
            nrm = nrm @ np.linalg.inv(m[:3, :3])
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-9)[:, None]
        uv = mesh_uvs(mesh, loops)
        layer = mesh.color_attributes.active_color
        col = None
        if layer is not None and layer.domain in ("CORNER", "POINT"):
            col = mesh_array(layer.data, "color_srgb", 4)[loops if layer.domain == "CORNER" else verts, :3]
        if np.linalg.det(m[:3, :3]) < 0:        # a mirrored mesh is inside out
            flip = np.arange(len(loops)).reshape(-1, 3)[:, ::-1].ravel()
            pos, nrm, uv, col = (a if a is None else a[flip] for a in (pos, nrm, uv, col))
        return (pos, nrm, uv, col, mats), sorted(set(mats.tolist())), grid

    def finish_static(self, part, used):
        arrays, _, grid = part
        if arrays is None:
            return wd.static_shape([])
        pos, nrm, uv, col, mats = arrays
        groups = []
        for k, slot in enumerate(used):
            pick = np.repeat(mats == slot, 3)
            if pick.any():
                groups.append((k, *(a if a is None else a[pick] for a in (pos, nrm, uv, col))))
        return wd.static_shape(groups, grid)

    def skinned_shape(self, node, arm):
        """0x74 shape and used slots of a mesh that an armature deforms."""
        obj = node.mesh_obj
        index_of = {}
        for g in obj.vertex_groups:
            if (arm, g.name) in self.bones and arm.data.bones[g.name].use_deform:
                index_of[g.index] = g.name
        if not index_of:
            raise wd.DssError("'%s' has no vertex group that is named like a bone of '%s'"
                              % (obj.name, arm.name))

        def read(mesh):
            loops, verts, mats = mesh_corners(mesh)
            weights = [[(g.group, g.weight) for g in v.groups if g.group in index_of and g.weight > 0]
                       for v in mesh.vertices]
            return (mesh_array(mesh.vertices, "co", 3), weights, verts.reshape(-1, 3), mats,
                    mesh_uvs(mesh, loops))

        co, weights, tris, mats, uv = self.with_mesh(obj, read, skinned=True)
        if not len(tris):
            raise wd.DssError("'%s' has no faces" % obj.name)
        bare = [i for i, w in enumerate(weights) if not w]
        if bare:
            home = min(index_of)
            self.warn("%d vertices of '%s' have no bone weight; they follow '%s'"
                      % (len(bare), obj.name, index_of[home]))
            for i in bare:
                weights[i] = [(home, 1.0)]
        if len(tris) > 2048:
            self.warn("'%s' has %d triangles; the DS can draw 2048 in a frame" % (obj.name, len(tris)))
        if uv is None:
            uv = np.zeros((len(tris) * 3, 2))

        to_arm = np.array(self.object_world[arm][0].inverted() @ self.object_world[obj][0])
        co = co @ to_arm[:3, :3].T + to_arm[:3, 3]
        records = {g: ([], []) for g in sorted(index_of)}
        for i, w in enumerate(weights):
            w = sorted(w, key=lambda x: -x[1])[:self.max_influences]
            total = sum(x[1] for x in w)
            for g, x in w:
                records[g][0].append(i)
                records[g][1].append(x / total)
        back = axis_matrix(arm.data).inverted()
        parts = []
        for g, (index, weight) in records.items():
            if index:
                name = index_of[g]
                inv = np.array((arm.data.bones[name].matrix_local @ back).inverted())
                local = (co[index] @ inv[:3, :3].T + inv[:3, 3]) * self.arm_scale[arm]
                parts.append((self.bones[arm, name], np.array(index), local, np.array(weight)))

        frames = []
        for f, world in enumerate(node.world):
            v = np.zeros((len(co), 3))
            for bone, index, local, weight in parts:
                m = np.array(world.inverted() @ bone.world[f])
                np.add.at(v, index, (local @ m[:3, :3].T + m[:3, 3]) * weight[:, None])
            frames.append(v)
        if np.linalg.det(to_arm[:3, :3]) < 0:
            tris = tris[:, ::-1]
            uv = uv.reshape(-1, 3, 2)[:, ::-1].reshape(-1, 2)
        used = sorted(set(mats.tolist()))
        groups = [(k, tris[mats == s], uv.reshape(-1, 3, 2)[mats == s]) for k, s in enumerate(used)]
        return wd.skin_shape([(self.build_node(b), *rest) for b, *rest in parts], len(co), groups,
                             wd.skin_bounds(frames)), used

    # ---- nodes

    def spline_path(self, node):
        data = node.obj.data
        spline = next((s for s in data.splines if s.type in ("BEZIER", "POLY")), None)
        if spline is None:
            raise wd.DssError("curve '%s' has no Bezier or poly spline" % node.name)
        if len(data.splines) > 1:
            self.warn("curve '%s': only one spline can be stored" % node.name)
        if spline.type == "BEZIER":
            pts = [[node.bake @ p for p in (b.handle_left, b.co, b.handle_right)]
                   for b in spline.bezier_points]
        else:
            pts = [[node.bake @ p.co.to_3d()] * 3 for p in spline.points]
        if spline.use_cyclic_u:
            pts.append(pts[0])
        if len(pts) < 2:
            raise wd.DssError("curve '%s' needs two points" % node.name)
        parts = [(a[1], a[2], b[0], b[1]) for a, b in zip(pts, pts[1:])]
        times = list(data.get(PATH_TIMES, ()))
        if len(times) != len(pts):
            # Like the shipped paths: from 0 to 1 in proportion to the length.
            size = []
            for p0, p1, p2, p3 in parts:
                line = [p0 * (1 - u) ** 3 + p1 * 3 * u * (1 - u) ** 2 + p2 * 3 * u * u * (1 - u)
                        + p3 * u ** 3 for u in (i / 16 for i in range(17))]
                size.append(max(1e-6, sum((b - a).length for a, b in zip(line, line[1:]))))
            times = [sum(size[:i]) / sum(size) for i in range(len(pts))]
        return wd.path(parts, times)

    def transform(self, node):
        up = node.parent.world if node.parent else [IDENTITY] * len(node.world)
        local = [a.inverted() @ b for a, b in zip(up, node.world)]
        kind = node.obj.webfoot.billboard if node.obj else "NONE"
        if kind != "NONE":
            return wd.billboard(local[0].translation, kind == "UPRIGHT")
        out = wd.transform(local)
        old = list(node.obj.webfoot.words) if node.obj else [0]
        # Rounding a rotation again can change its last digit, and that moves a
        # mesh that is far from its origin.
        if out["type"] == 0x20 and any(old) and max(
                abs(a - b) for a, b in zip(old, out["words"])) <= 1:
            out = wd.constant(to_matrix(vw.matrix_from_words(old)))
        return out

    def build_node(self, node):
        """Node dictionary for the writer.  Bones can be needed before their
        parent is written, so nodes are built once and kept."""
        if node in self.built:
            return self.built[node]
        out = self.built[node] = {}
        obj = node.obj
        group = "GROUP" in (obj.webfoot.node_type if obj and obj.type == "EMPTY" else "",
                            node.bone[1].webfoot.node_type if node.bone else "")
        if group and not node.mesh_obj:
            # A group has no transform; its children take the parent's space.
            node.world = node.parent.world if node.parent else [IDENTITY] * len(node.world)
        try:
            tr = None if group and not node.mesh_obj else self.transform(node)
            if node.mesh_obj:
                arm = self.armature_of(node.mesh_obj) if obj else None
                shape, used = self.skinned_shape(node, arm) if arm else self.static_shape(node)
                new = wd.named(0x12, node.name, [], tr, shape, self.slots(node.mesh_obj, used))
            elif obj is not None and obj.type == "CAMERA":
                graph = self.context.evaluated_depsgraph_get()
                new = wd.camera(node.name, tr, obj.calc_matrix_camera(graph, x=SCREEN[0], y=SCREEN[1]))
            elif obj is not None and obj.type == "CURVE":
                new = wd.named(0x13, node.name, [], tr, self.spline_path(node))
            elif group:
                new = wd.named(0x10, node.name, [])
            else:
                kind = (obj or node.bone[1]).webfoot.node_type
                new = wd.named(0x14 if kind == "HELPER" else 0x11, node.name, [], tr)
        except wd.DssError as e:
            text = str(e)
            raise wd.DssError(text if "'%s'" % node.name in text else "'%s': %s" % (node.name, text)) from None
        out.update(new)
        if "children" in out:
            out["children"] += [self.build_node(c) for c in node.children]
        return out

    def build(self):
        """Bytes of the .dss file for the current state of the scene."""
        self.built, self.cache = {}, {}
        self.context.view_layer.update()
        top = self.make_nodes()
        self.sample(self.times())
        root = wd.named(0x11, "Scene Root", [self.build_node(n) for n in top], wd.constant(IDENTITY))
        return wd.write_model(root)

    def write_textures(self, folder):
        """Write the textures of all models built so far.  Returns the number of
        files that changed."""
        count = 0
        for name, image in self.textures.values():
            if image.get(MISSING):
                self.warn("texture %s was missing at import and is not written" % name)
                continue
            data, resized = dstex_from_image(image, self.max_texture)
            if resized:
                self.warn("image '%s' was resized to %dx%d" % (image.name, *vw_size(data)))
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    if f.read() == data:
                        continue
            with open(path, "wb") as f:
                f.write(data)
            count += 1
        return count


def vw_size(data):
    """Width and height in a .dstex header."""
    return vw.u16(data, 1), vw.u16(data, 3)


def export_file(exporter, path):
    data = exporter.build()
    with open(path, "wb") as f:
        f.write(data)
    # Read it back: a file that the parser rejects would crash the game.
    return data, vw.parse_model(path)


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def report(op, warnings):
    for w in warnings[:8]:
        op.report({"WARNING"}, w)
    if len(warnings) > 8:
        op.report({"WARNING"}, "%d more warnings are in the console" % (len(warnings) - 8))
    for w in warnings:
        print("Webfoot DS:", w)


def object_mode(context):
    if context.mode != "OBJECT" and bpy.ops.object.mode_set.poll():
        bpy.ops.object.mode_set(mode="OBJECT")


class IMPORT_SCENE_OT_webfoot(bpy.types.Operator, ImportHelper):
    """Import Webfoot DS models or character animations"""
    bl_idname = "import_scene.webfoot"
    bl_label = "Import Webfoot DS Model"
    bl_options = {"REGISTER", "UNDO", "PRESET"}

    filename_ext = ".dss"
    filter_glob: StringProperty(default="*.dss;*.bin", options={"HIDDEN"})
    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN", "SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"HIDDEN", "SKIP_SAVE"})

    mode: EnumProperty(
        name="Import As",
        items=(("MODEL", "Separate Models", "Each file becomes a collection"),
               ("ACTOR", "One Character", "The first file gives the mesh and skeleton; every file "
                                          "becomes an action. For the files of one Actors folder"),
               ("ANIMATION", "Animations Only", "Add each file as an action to the active armature")))
    shading: EnumProperty(
        name="Materials",
        items=(("GAME", "Game Shading", "Lighting as on the DS, from the view direction"),
               ("PRINCIPLED", "Principled BSDF", "Normal Blender materials, lit by the scene")))
    reorient: BoolProperty(
        name="Bones Along Y", default=True,
        description="Turn the bones so that they point to the next joint, as Blender expects. "
                    "The export turns them back")
    keep_lengths: BoolProperty(
        name="Keep Bone Lengths",
        description="Take only rotations from the file, except for the root. "
                    "For a character with other proportions")
    setup_scene: BoolProperty(
        name="Set Up Scene", default=True,
        description="Set 30 fps, the frame range, the Standard view transform and, for areas, "
                    "the DS resolution")

    def draw(self, _context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "mode")
        if self.mode == "ANIMATION":
            layout.prop(self, "keep_lengths")
        else:
            layout.prop(self, "shading")
            layout.prop(self, "reorient")
        layout.prop(self, "setup_scene")

    def invoke(self, context, _event):
        return self.invoke_popup(context)

    def execute(self, context):
        paths = [os.path.join(self.directory, f.name) for f in self.files if f.name] or [self.filepath]
        arm = context.active_object
        if self.mode == "ANIMATION" and (arm is None or arm.type != "ARMATURE"):
            self.report({"ERROR"}, "Select the armature that the animation is for")
            return {"CANCELLED"}
        object_mode(context)
        imp = Importer(context, self.shading, self.reorient, self.setup_scene)
        action = None
        done = 0
        for i, path in enumerate(paths):
            try:
                if self.mode == "ANIMATION" or (self.mode == "ACTOR" and i):
                    if arm is None:
                        raise ValueError("%s has no skeleton" % os.path.basename(paths[0]))
                    new = imp.load_animation(path, arm, self.mode == "ANIMATION" and self.keep_lengths)
                    action = action or new
                else:
                    arm, _ = imp.load(path)
                    action = arm and arm.animation_data.action
                done += 1
            except (OSError, ValueError) as e:
                self.report({"ERROR"}, "%s: %s" % (os.path.basename(path), e))
                if self.mode == "ACTOR" and not i:
                    break
        if arm is not None and action is not None:
            assign_action(arm, action)
            if self.setup_scene:
                context.scene.render.fps, context.scene.render.fps_base = FPS, 1.0
                context.scene.frame_start, context.scene.frame_end = (int(f) for f in action.frame_range)
        report(self, imp.warnings)
        if done:
            self.report({"INFO"}, "Imported %d file%s" % (done, "" if done == 1 else "s"))
        return {"FINISHED"} if done else {"CANCELLED"}


class EXPORT_SCENE_OT_webfoot(bpy.types.Operator, ExportHelper):
    """Export a Webfoot DS model with its textures"""
    bl_idname = "export_scene.webfoot"
    bl_label = "Export Webfoot DS Model"
    bl_options = {"REGISTER", "PRESET"}

    filename_ext = ".dss"
    filter_glob: StringProperty(default="*.dss", options={"HIDDEN"})
    scope: EnumProperty(
        name="Export",
        items=(("COLLECTION", "Active Collection", "The active collection and the ones inside it"),
               ("SELECTION", "Selected Objects", ""),
               ("SCENE", "Whole Scene", "")))
    animation: EnumProperty(
        name="Animation",
        items=(("ACTIVE", "Active Action", "One file with the current animation"),
               ("ALL", "All Actions", "The game loads one model for each animation, so write one "
                                      "file for each action of the armature, named after it"),
               ("NONE", "Current Pose", "A model that does not move")))
    apply_modifiers: BoolProperty(name="Apply Modifiers", default=True)
    max_influences: IntProperty(
        name="Bones per Vertex", default=6, min=1, max=16,
        description="Weights beyond this number are dropped. The shipped models use up to 6")
    textures: BoolProperty(name="Write Textures", default=True,
                           description="Write the .dstex files next to the model")
    max_texture: EnumProperty(
        name="Largest Texture", default="256",
        description="Larger images are scaled down. The shipped textures have up to 65536 pixels, "
                    "which is 256x256. Imported textures that were not edited keep their size",
        items=[(str(n), str(n), "") for n in (64, 128, 256, 512, 1024)])

    def draw(self, _context):
        layout = self.layout
        layout.use_property_split = True
        for name in ("scope", "animation", "apply_modifiers", "max_influences", "textures"):
            layout.prop(self, name)
        sub = layout.row()
        sub.enabled = self.textures
        sub.prop(self, "max_texture")

    def execute(self, context):
        object_mode(context)
        objects = {"COLLECTION": context.collection.all_objects,
                   "SELECTION": context.selected_objects,
                   "SCENE": context.scene.objects}[self.scope]
        try:
            exporter = Exporter(context, list(objects), self.apply_modifiers, self.max_influences,
                                int(self.max_texture))
            sizes = self.write_models(exporter)
            count = exporter.write_textures(os.path.dirname(self.filepath)) if self.textures else 0
        except (OSError, ValueError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        report(self, exporter.warnings)
        self.report({"INFO"}, "Wrote %s and %d texture%s" % (
            ", ".join(sizes), count, "" if count == 1 else "s"))
        return {"FINISHED"}

    def write_models(self, exporter):
        def save(path):
            data, model = export_file(exporter, path)
            shapes = [n for n in model["nodes"].values() if n["type"] in vw.SHAPE_TYPES]
            tris = sum(g["count"] for n in shapes for g in n.get("vertex_groups", ()))
            tris += sum(g["count"] // 3 for n in shapes if n["type"] in vw.STATIC_SHAPE_TYPES
                        for g in n["groups"])
            return "%s (%d triangles, %.0f KB)" % (os.path.basename(path), tris, len(data) / 1024)

        if self.animation == "ACTIVE" or (self.animation == "ALL" and not exporter.arms):
            return [save(self.filepath)]
        if self.animation == "NONE":
            exporter.still = True
            return [save(self.filepath)]
        if len(exporter.arms) > 1:
            raise wd.DssError("'All Actions' needs exactly one armature; there are %d"
                              % len(exporter.arms))
        arm = exporter.arms[0]
        actions = armature_actions(arm)
        if not actions:
            raise wd.DssError("'%s' has no actions" % arm.name)
        before = arm.animation_data and arm.animation_data.action
        out = []
        try:
            for action in actions:
                assign_action(arm, action)
                name = bpy.path.clean_name(file_name(action.name))
                out.append(save(os.path.join(os.path.dirname(self.filepath), name + ".dss")))
        finally:
            assign_action(arm, before)
        return out


class WEBFOOT_OT_import_texture(bpy.types.Operator, ImportHelper):
    """Open Webfoot DS textures as images"""
    bl_idname = "webfoot.import_texture"
    bl_label = "Import Webfoot DS Texture"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".dstex"
    filter_glob: StringProperty(default="*.dstex", options={"HIDDEN"})
    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN", "SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        paths = [os.path.join(self.directory, f.name) for f in self.files if f.name] or [self.filepath]
        image = None
        for path in paths:
            try:
                image = image_from_dstex(path)
            except (OSError, ValueError) as e:
                self.report({"ERROR"}, str(e))
        if image is not None and context.area and context.area.type == "IMAGE_EDITOR":
            context.space_data.image = image
        return {"FINISHED"} if image is not None else {"CANCELLED"}


class WEBFOOT_OT_export_texture(bpy.types.Operator, ExportHelper):
    """Save the image as a Webfoot DS texture"""
    bl_idname = "webfoot.export_texture"
    bl_label = "Export Webfoot DS Texture"

    filename_ext = ".dstex"
    filter_glob: StringProperty(default="*.dstex", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return getattr(context.space_data, "image", None) is not None

    def invoke(self, context, event):
        self.filepath = texture_file_name(context.space_data.image)
        return super().invoke(context, event)

    def execute(self, context):
        image = context.space_data.image
        try:
            data, resized = dstex_from_image(image)
            with open(self.filepath, "wb") as f:
                f.write(data)
        except (OSError, ValueError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if resized:
            self.report({"WARNING"}, "The image was resized to %dx%d" % vw_size(data))
        self.report({"INFO"}, "Wrote %s, %s" % (os.path.basename(self.filepath),
                                               vw.TEXTURE_FORMATS[data[0]]))
        return {"FINISHED"}


class WEBFOOT_OT_aim_billboards(bpy.types.Operator):
    """Turn the billboards to the active camera of the scene"""
    bl_idname = "webfoot.aim_billboards"
    bl_label = "Billboards Face Active Camera"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        for o in context.scene.objects:
            if o.webfoot.billboard == "NONE":
                continue
            target = billboard_target(context.scene, o.webfoot.billboard == "UPRIGHT")
            con = next((c for c in o.constraints if c.type == "COPY_ROTATION"), None)
            (con or o.constraints.new("COPY_ROTATION")).target = target
        aim_billboards(context.scene)
        return {"FINISHED"}


class WEBFOOT_OT_texture_frame(bpy.types.Operator):
    """Add or remove a texture of an animated material"""
    bl_idname = "webfoot.texture_frame"
    bl_label = "Texture Frame"
    bl_options = {"INTERNAL", "UNDO"}

    remove: BoolProperty()

    def execute(self, context):
        s = context.material.webfoot
        if self.remove:
            s.frames.remove(s.active_frame)
            s.active_frame = max(0, min(s.active_frame, len(s.frames) - 1))
        else:
            s.frames.add()
            s.active_frame = len(s.frames) - 1
        return {"FINISHED"}


class WEBFOOT_OT_material_nodes(bpy.types.Operator):
    """Replace the nodes of this material with the shading of the game"""
    bl_idname = "webfoot.material_nodes"
    bl_label = "Use Game Shading"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        mat = context.material
        s = mat.webfoot
        image = material_image(mat)
        if s.kind == "ANIMATED":
            images = [f.image for f in s.frames if f.image]
        else:
            images = [image] if image and s.kind in ("AUTO", "BITMAP") else []
        if s.kind == "AUTO":
            if not images:
                shader = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                base = shader.inputs["Base Color"].default_value if shader else mat.diffuse_color
                s.diffuse, s.ambient = [to_display(min(1, max(0, c))) for c in base[:3]], (0, 0, 0)
            s.kind = "BITMAP" if images else "FLAT"
        obj = context.object
        prelit = obj is not None and obj.type == "MESH" and is_prelit(obj.data)
        see_through = any(vw.decode_dstex(dstex_from_image(i)[0])["translucent"]
                          for i in images if i.size[0])
        build_nodes(mat, images, "GAME", prelit, see_through)
        return {"FINISHED"}


# ---------------------------------------------------------------------------
# User interface
# ---------------------------------------------------------------------------

class WebfootPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__ or __name__
    unpacked_dir: StringProperty(
        name="Unpacked Archive", subtype="DIR_PATH",
        description="Folder with the files of FileSystem.pak. Only needed for models that are "
                    "not in the same folder as their textures")

    def draw(self, _context):
        self.layout.prop(self, "unpacked_dir")


class _Panel:
    bl_label = "Webfoot DS"
    bl_space_type = "PROPERTIES"
    bl_region_type = "WINDOW"
    bl_options = {"DEFAULT_CLOSED"}


class OBJECT_PT_webfoot(_Panel, bpy.types.Panel):
    bl_context = "object"

    @classmethod
    def poll(cls, context):
        return context.object and context.object.type in ("MESH", "EMPTY", "CAMERA", "CURVE")

    def draw(self, context):
        layout, obj = self.layout, context.object
        layout.use_property_split = True
        s = obj.webfoot
        if obj.type == "MESH":
            layout.prop(s, "hidden")
            layout.prop(s, "no_pick")
            layout.prop(s, "billboard")
            if s.shape_frames:
                layout.label(text="Animated shape with %d meshes" % len(s.shape_frames))
                layout.prop(s, "shape_fps")
            if s.billboard != "NONE":
                layout.operator(WEBFOOT_OT_aim_billboards.bl_idname)
            if obj.parent_type == "BONE":
                layout.prop(s, "bone_shape")
        elif obj.type == "EMPTY":
            layout.prop(s, "node_type")
        layout.prop(s, "order")


class DATA_PT_webfoot(_Panel, bpy.types.Panel):
    bl_context = "data"

    @classmethod
    def poll(cls, context):
        return context.armature is not None

    def draw(self, context):
        self.layout.use_property_split = True
        self.layout.prop(context.armature.webfoot, "bone_axis")


class BONE_PT_webfoot(_Panel, bpy.types.Panel):
    bl_context = "bone"

    @classmethod
    def poll(cls, context):
        return context.bone is not None

    def draw(self, context):
        self.layout.use_property_split = True
        self.layout.prop(context.bone.webfoot, "node_type")
        self.layout.prop(context.bone.webfoot, "order")


class MATERIAL_UL_webfoot_frames(bpy.types.UIList):
    def draw_item(self, _context, layout, _data, item, _icon, _active, _prop, _index):
        layout.prop(item, "image", text="")


class MATERIAL_PT_webfoot(_Panel, bpy.types.Panel):
    bl_context = "material"

    @classmethod
    def poll(cls, context):
        return context.material is not None

    def draw(self, context):
        layout, mat = self.layout, context.material
        layout.use_property_split = True
        s = mat.webfoot
        layout.prop(s, "kind")
        if s.kind in ("BITMAP", "ANIMATED", "FLAT"):
            layout.prop(s, "diffuse")
        if s.kind in ("BITMAP", "ANIMATED"):
            layout.prop(s, "ambient")
        if s.kind == "ANIMATED":
            layout.prop(s, "fps")
            layout.prop(s, "offset")
            row = layout.row()
            row.template_list("MATERIAL_UL_webfoot_frames", "", s, "frames", s, "active_frame", rows=3)
            col = row.column(align=True)
            col.operator(WEBFOOT_OT_texture_frame.bl_idname, text="", icon="ADD").remove = False
            col.operator(WEBFOOT_OT_texture_frame.bl_idname, text="", icon="REMOVE").remove = True
        elif s.kind in ("AUTO", "BITMAP"):
            image = material_image(mat)
            if image is not None:
                layout.label(text=texture_file_name(image), icon="IMAGE_DATA")
                layout.prop(image.webfoot, "format")
        layout.operator(WEBFOOT_OT_material_nodes.bl_idname)


class IO_FH_webfoot(bpy.types.FileHandler):
    bl_idname = "IO_FH_webfoot"
    bl_label = "Webfoot DS Model"
    bl_import_operator = IMPORT_SCENE_OT_webfoot.bl_idname
    bl_file_extensions = ".dss"

    @classmethod
    def poll_drop(cls, context):
        return context.area and context.area.type in ("VIEW_3D", "OUTLINER")


def _menu_import(self, _context):
    self.layout.operator(IMPORT_SCENE_OT_webfoot.bl_idname, text="Webfoot DS Model (.dss)")
    self.layout.operator(WEBFOOT_OT_import_texture.bl_idname, text="Webfoot DS Texture (.dstex)")


def _menu_export(self, _context):
    self.layout.operator(EXPORT_SCENE_OT_webfoot.bl_idname, text="Webfoot DS Model (.dss)")


def _menu_image(self, _context):
    self.layout.separator()
    self.layout.operator(WEBFOOT_OT_import_texture.bl_idname, text="Open Webfoot DS Texture...")
    self.layout.operator(WEBFOOT_OT_export_texture.bl_idname, text="Save as Webfoot DS Texture...")


CLASSES = (WebfootShapeFrame, WebfootObject, WebfootMesh, WebfootTextureFrame, WebfootMaterial,
           WebfootImage, WebfootBone, WebfootArmature, WebfootPreferences,
           IMPORT_SCENE_OT_webfoot, EXPORT_SCENE_OT_webfoot, WEBFOOT_OT_import_texture,
           WEBFOOT_OT_export_texture, WEBFOOT_OT_aim_billboards, WEBFOOT_OT_texture_frame,
           WEBFOOT_OT_material_nodes, OBJECT_PT_webfoot, DATA_PT_webfoot, BONE_PT_webfoot,
           MATERIAL_UL_webfoot_frames, MATERIAL_PT_webfoot, IO_FH_webfoot)
PROPERTIES = ((bpy.types.Object, WebfootObject), (bpy.types.Mesh, WebfootMesh),
              (bpy.types.Material, WebfootMaterial), (bpy.types.Image, WebfootImage),
              (bpy.types.Bone, WebfootBone), (bpy.types.Armature, WebfootArmature))
MENUS = ((bpy.types.TOPBAR_MT_file_import, _menu_import),
         (bpy.types.TOPBAR_MT_file_export, _menu_export),
         (bpy.types.IMAGE_MT_image, _menu_image))


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    for owner, group in PROPERTIES:
        owner.webfoot = PointerProperty(type=group)
    for menu, draw in MENUS:
        menu.append(draw)


def unregister():
    for menu, draw in MENUS:
        menu.remove(draw)
    for owner, _ in PROPERTIES:
        del owner.webfoot
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    p = argparse.ArgumentParser(description="Convert Webfoot DS models to .blend files")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--model", help="one model file")
    group.add_argument("--all", dest="folder", help="every model in a folder and its subfolders")
    p.add_argument("--unpacked", help="extracted archive, for textures (default: found from the model)")
    p.add_argument("--output", default=os.path.join(here, "output"), help="folder for the .blend files")
    args = p.parse_args(argv)
    register()
    if args.model:
        paths = [args.model]
    else:
        paths = [os.path.join(d, f) for d, _, files in sorted(os.walk(args.folder))
                 for f in sorted(files) if f.lower().endswith((".dss", ".bin"))]
    os.makedirs(args.output, exist_ok=True)
    for path in paths:
        if path.lower().endswith(".bin"):
            with open(path, "rb") as f:
                if b"Scene Root" not in f.read(32):
                    continue
        # Not read_factory_settings(): that would unregister the classes.
        bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
        imp = Importer(bpy.context, unpacked=args.unpacked)
        imp.load(path)
        for w in imp.warnings:
            print("Webfoot DS:", w)
        out = os.path.join(os.path.abspath(args.output),
                           os.path.splitext(os.path.basename(path))[0] + ".blend")
        bpy.ops.wm.save_as_mainfile(filepath=out)
        print("Saved", out)


if __name__ == "__main__":
    main()
