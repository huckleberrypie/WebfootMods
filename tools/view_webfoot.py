#!/usr/bin/env python3
"""Display Webfoot DS model files (.dss) in a browser.

Parses the Webfoot scene-graph format (see docs/model-format.md of the port) and writes a
self-contained HTML file with an inline WebGL viewer (no external scripts).

The parser, transform evaluators, material rules, lighting and texture decoding
follow the game's ARM9 code.  Function addresses in the comments below refer to
arm9.bin (base 0x02000000) so each rule can be checked against the disassembly.

The HTML does not contain baked vertex frames.  It contains the scene graph, and
the embedded script evaluates it every frame, as the game does.  That is needed
for billboards, whose orientation depends on the camera.

This file is also a library: blender_import_webfoot.py and webfoot_dss.py import
it.  collect_geometry() returns geometry baked at one point in time.

Usage:
    python tools/view_webfoot.py meme_plaza/game/areas/meme_plaza/meme_plaza.dss
    python tools/view_webfoot.py FOLDER         # one HTML file per model
    python tools/view_webfoot.py MODEL.dss -o out.html --no-open
"""
import argparse
import base64
import csv
import json
import math
import os
import re
import struct
import sys
import webbrowser
import zlib

sys.setrecursionlimit(10000)

IDENTITY = [1.0, 0, 0, 0,  0, 1.0, 0, 0,  0, 0, 1.0, 0,  0, 0, 0, 1.0]

# Type byte -> Webfoot class name (factory table built by func_020284e0).
TYPE_NAMES = {
    0x10: 'GroupSceneNode',
    0x11: 'TransformSceneNode',
    0x12: 'RenderSceneNode',
    0x13: 'SplineSceneNode',
    0x14: 'HelperSceneNode',
    0x20: 'ConstantTransformController',
    0x21: 'PRSTransformController',
    0x22: 'SequenceTransformController',
    0x23: 'BillboardTransformController',
    0x24: 'UprightBillboardTransformController',
    0x30: 'ConstantPositionController',
    0x31: 'XYZPositionController',
    0x32: 'PathPositionController',
    0x40: 'ConstantRotationController',
    0x41: 'EulerXYZRotationController',
    0x50: 'ConstantScaleController',
    0x60: 'ConstantValueController',
    0x61: 'BezierValueController',
    0x62: 'LinearValueController',
    0x70: 'PTNCMeshShape',
    0x71: 'PTNMeshShape',
    0x72: 'PNCMeshShape',
    0x73: 'PNMeshShape',
    0x74: 'PTPhysiqueShape',
    0x75: 'AnimatedShape',
    0x80: 'BezierPath',
    0x90: 'CompositeMaterial',
    0x91: 'ConstantColourMaterial',
    0x92: 'BitmapMaterial',
    0x93: 'DummyMaterial',
    0x94: 'AnimatedMaterial',
    0xA0: 'CameraSceneNode',
}

NAMED_EXTRA = {0x10: 0, 0x11: 1, 0x12: 3, 0x13: 2, 0x14: 1}
# Only 0x20-0x24 are transform controllers.  0x40 and 0x50 are the rotation and
# scale parts of a 0x21 controller, and 0x80 is a spline path.
TRANSFORM_TYPES = {0x20, 0x21, 0x22, 0x23, 0x24}
MATERIAL_TYPES = {0x90, 0x91, 0x92, 0x93, 0x94}
STATIC_SHAPE_TYPES = {0x70: 16, 0x71: 12, 0x72: 12, 0x73: 8}
SHAPE_TYPES = {0x70, 0x71, 0x72, 0x73, 0x74, 0x75}

WHITE = (1.0, 1.0, 1.0)
DEFAULT_FLAT = (0.8, 0.65, 0.5)
# DummyMaterial colours, halfword table at 0x02092354.
DUMMY_COLOURS = (0xFC00, 0x83E0, 0x801F, 0xFFE0, 0xE41F, 0x83FF, 0xEF7B, 0xE318)
FRAME_RATE = 30.0

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_UNPACKED = os.path.join(PROJECT_ROOT, 'AGWebfoot_unpacked')
BS = chr(92)


def s32(b, off):
    return struct.unpack_from('<i', b, off)[0]


def u16(b, off):
    return struct.unpack_from('<H', b, off)[0]


def u8(b, off):
    return b[off]


# ---------------------------------------------------------------------------
# Matrices (4x4, 16 floats, column-major, column vectors)
# ---------------------------------------------------------------------------

def matrix_from_words(words):
    """12 fixed-point words -> 4x4.  Words 0-2, 3-5 and 6-8 are the images of
    the X, Y and Z axes, words 9-11 the translation."""
    w = [x / 4096.0 for x in words]
    return [w[0], w[1], w[2], 0.0, w[3], w[4], w[5], 0.0,
            w[6], w[7], w[8], 0.0, w[9], w[10], w[11], 1.0]


def mat_mul(a, b):
    # a, b are 16 floats column-major (4x4). return a @ b.
    r = [0.0] * 16
    for col in range(4):
        b0, b1, b2, b3 = b[col * 4:col * 4 + 4]
        for row in range(4):
            r[row + col * 4] = (a[row] * b0 + a[row + 4] * b1
                                + a[row + 8] * b2 + a[row + 12] * b3)
    return r


def mat_inverse(m):
    """Inverse of an affine 4x4 matrix (identity if it is singular)."""
    a, b, c = m[0], m[4], m[8]
    d, e, f = m[1], m[5], m[9]
    g, h, i = m[2], m[6], m[10]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        return list(IDENTITY)
    k = 1.0 / det
    r = [(e * i - f * h) * k, (f * g - d * i) * k, (d * h - e * g) * k, 0.0,
         (c * h - b * i) * k, (a * i - c * g) * k, (b * g - a * h) * k, 0.0,
         (b * f - c * e) * k, (c * d - a * f) * k, (a * e - b * d) * k, 0.0,
         0.0, 0.0, 0.0, 1.0]
    t = m[12:15]
    for row in range(3):
        r[12 + row] = -(r[row] * t[0] + r[row + 4] * t[1] + r[row + 8] * t[2])
    return r


def apply_mat(m, p):
    x, y, z = p
    return (
        m[0] * x + m[4] * y + m[8] * z + m[12],
        m[1] * x + m[5] * y + m[9] * z + m[13],
        m[2] * x + m[6] * y + m[10] * z + m[14],
    )


def rotate_vec(m, v):
    """Apply only the 3x3 part of m."""
    x, y, z = v
    return (m[0] * x + m[4] * y + m[8] * z,
            m[1] * x + m[5] * y + m[9] * z,
            m[2] * x + m[6] * y + m[10] * z)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def name_flags(name):
    """Decode the marker characters in front of a 0x12 node name.

    func_0202c8d4 skips any mix of '-', '?', '^' and '*' at the start of the
    name.  '?' clears the render flag (+0xb0) and '-' clears the pick/collision
    flag (+0xb1).  '^' and '*' have no effect at run time; in the data they mark
    nodes that use an upright (0x24) or full (0x23) billboard controller.
    """
    n = 0
    while n < len(name) and name[n] in '-?^*':
        n += 1
    marks = name[:n]
    return {'render': '?' not in marks, 'pick': '-' not in marks,
            'upright_billboard': '^' in marks, 'billboard': '*' in marks,
            'bare_name': name[n:]}


class Parser:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.nodes = {}
        self.defined = set()
        self.dummy_count = 0

    def _need(self, size):
        if self.pos + size > len(self.data):
            raise ValueError('truncated data at %d (need %d bytes)' % (self.pos, size))

    def _take(self, fmt):
        size = struct.calcsize(fmt)
        self._need(size)
        v = struct.unpack_from(fmt, self.data, self.pos)
        self.pos += size
        return v

    def _bytes(self, size):
        self._need(size)
        b = self.data[self.pos:self.pos + size]
        self.pos += size
        return b

    def _name(self):
        return self._bytes(self._take('<B')[0]).decode('ascii', 'replace')

    def _refs(self, count):
        return [self.read_ref() for _ in range(count)]

    def _matrix(self):
        """52-byte matrix: 12 fixed-point words and a flags word."""
        w = self._take('<12iI')
        return list(w[:12]), w[12]

    def read_ref(self):
        """Read a node reference; the first use of an ID also defines the node
        (func_02028bbc)."""
        nid = self._take('<H')[0]
        if nid == 0:
            return None
        if nid in self.defined:
            return self.nodes[nid]
        typ = self._take('<B')[0]
        node = self.parse_payload(typ)
        node['id'] = nid
        node['type'] = typ
        self.nodes[nid] = node
        self.defined.add(nid)
        return node

    def parse_payload(self, typ):
        if typ in NAMED_EXTRA:
            name = self._name()
            children = self._refs(self._take('<H')[0])
            extra = self._refs(NAMED_EXTRA[typ])
            node = {'kind': 'named', 'name': name, 'children': children, 'extra': extra}
            if extra:
                node['transform'] = extra[0]
            if typ == 0x12:
                node['shape'], node['material'] = extra[1], extra[2]
                node['name_flags'] = name_flags(name)
            elif typ == 0x13:
                node['path'] = extra[1]
            return node
        if typ in (0x20, 0x40, 0x50):
            # Forward matrix, then its precomputed inverse.
            words0, flags0 = self._matrix()
            words1, flags1 = self._matrix()
            return {'kind': 'transform2', 'words': words0, 'extra': flags0,
                    'words2': words1, 'extra2': flags1, 'transforms': [words0, words1]}
        if typ == 0x22:
            fps, cnt = self._take('<IB')
            mats = [self._matrix() for _ in range(cnt)]
            return {'kind': 'transformArray', 'value': fps, 'fps': fps, 'count': cnt,
                    'transforms': [m[0] for m in mats], 'flags': [m[1] for m in mats]}
        if typ in (0x23, 0x24, 0x30):
            raw = self._bytes(12)
            return {'kind': 'raw12', 'raw': raw,
                    'offset': tuple(v / 4096.0 for v in struct.unpack('<3i', raw))}
        if typ in (0x21, 0x31, 0x41):
            return {'kind': 'refs3', 'refs': self._refs(3)}
        if typ == 0x32:
            param = self.read_ref()
            cnt = self._take('<B')[0]
            entries = []
            for _ in range(cnt):
                spline = self.read_ref()
                entries.append({'spline': spline, 'weight': self.read_ref()})
            return {'kind': 'pathPosition', 'param': param, 'count': cnt, 'entries': entries}
        if typ == 0x60:
            raw = self._bytes(4)
            return {'kind': 'raw4', 'raw': raw, 'value': s32(raw, 0) / 4096.0}
        if typ in (0x61, 0x62):
            cnt = self._take('<H')[0]
            size = 24 if typ == 0x61 else 12
            recs = [self._bytes(size) for _ in range(cnt)]
            keys = [tuple(v / 4096.0 for v in struct.unpack('<%di' % (size // 4), r))
                    for r in recs]
            return {'kind': 'records%d' % size, 'count': cnt, 'records': recs, 'keys': keys}
        if typ == 0x80:
            cnt = self._take('<H')[0]
            return {'kind': 'path', 'count': cnt,
                    'keys': [tuple(v / 4096.0 for v in self._take('<13i')) for _ in range(cnt)]}
        if typ in STATIC_SHAPE_TYPES:
            rec_size = STATIC_SHAPE_TYPES[typ]
            gc = self._take('<B')[0]
            scale = self._take('<3i')
            trans = self._take('<3i')
            groups = []
            for _ in range(gc):
                flag, vc = self._take('<BH')
                groups.append({'flag': flag, 'count': vc, 'raw': self._bytes(vc * rec_size),
                               'rec_size': rec_size})
            return {'kind': 'geom', 'type': typ, 'group_count': gc,
                    'pointA': scale, 'pointB': trans, 'groups': groups}
        if typ == 0x74:
            trans = self._take('<3i')
            scale = self._take('<3i')
            gc = self._take('<B')[0]
            groups = []
            for _ in range(gc):
                ref = self.read_ref()
                cnt = self._take('<H')[0]
                groups.append({'ref': ref, 'count': cnt, 'records': self._bytes(cnt * 20)})
            vertex_count, uv_count = self._take('<HH')
            uv_raw = self._bytes(uv_count * 4)
            vgroups = []
            for _ in range(self._take('<B')[0]):
                flag, tc = self._take('<BH')
                vgroups.append({'flag': flag, 'count': tc, 'raw': self._bytes(tc * 12)})
            return {'kind': 'geom74', 'pointA': trans, 'pointB': scale,
                    'group_count': gc, 'groups': groups,
                    'vertex_count': vertex_count, 'unused_count': vertex_count,
                    'uv_count': uv_count, 'uv_raw': uv_raw,
                    'index_count': uv_count, 'index_raw': uv_raw,
                    'vertex_group_count': len(vgroups), 'vertex_groups': vgroups}
        if typ == 0x75:
            fps, cnt = self._take('<IH')
            return {'kind': 'animShape', 'fps': fps, 'count': cnt, 'refs': self._refs(cnt)}
        if typ == 0x90:
            cnt = self._take('<H')[0]
            return {'kind': 'refsN', 'count': cnt, 'refs': self._refs(cnt)}
        if typ == 0x91:
            return {'kind': 'u16', 'value': self._take('<H')[0]}
        if typ == 0x92:
            name = self._name()
            meta = self._bytes(4)
            return {'kind': 'texture', 'name': name, 'meta': meta,
                    'dif_amb': struct.unpack('<I', meta)[0]}
        if typ == 0x93:
            # The game takes the next colour from a counter that runs from boot.
            colour = DUMMY_COLOURS[self.dummy_count & 7]
            self.dummy_count += 1
            return {'kind': 'empty', 'value': colour}
        if typ == 0x94:
            fps, offset, cnt = self._take('<iiH')
            return {'kind': 'ref94', 'a': fps, 'b': offset, 'fps': fps / 4096.0,
                    'time_offset': offset / 4096.0, 'count': cnt, 'refs': self._refs(cnt)}
        if typ == 0xA0:
            ref = self.read_ref()
            name = self._name()
            raw = self._bytes(64)
            return {'kind': 'A0', 'ref': ref, 'transform': ref, 'name': name, 'raw': raw,
                    'projection': [v / 4096.0 for v in struct.unpack('<16i', raw)]}
        raise ValueError('unsupported node type 0x%02x at pos %d' % (typ, self.pos))


def parse_model(path):
    with open(path, 'rb') as f:
        data = f.read()
    if len(data) < 5:
        raise ValueError('file too short')
    parser = Parser(data)
    node_count = u16(data, 0)
    root_id = u16(data, 2)
    root_type = u8(data, 4)
    parser.pos = 2
    root = parser.read_ref()
    if parser.pos != len(data):
        raise ValueError('trailing bytes: pos %d != %d' % (parser.pos, len(data)))
    if len(parser.nodes) != node_count:
        raise ValueError('node count mismatch: %d != %d' % (len(parser.nodes), node_count))
    return {
        'node_count': node_count, 'root_id': root_id, 'root_type': root_type,
        'root': root, 'nodes': parser.nodes, 'path': os.path.abspath(path),
    }


def is_transform_node(n):
    return n is not None and n['type'] in TRANSFORM_TYPES


def build_parents(model):
    """Map node id -> parent node id.

    Shapes and materials are mapped to the first render node that uses them.  A
    shape can be shared by several render nodes, so drawing code must loop over
    render_nodes(), not over shapes.
    """
    parent = {}

    def visit(n):
        for c in n.get('children', ()):
            if c is None:
                continue
            first = c['id'] not in parent
            parent.setdefault(c['id'], n['id'])
            if first:
                visit(c)
        for e in n.get('extra', ()):
            if e is not None and not is_transform_node(e):
                parent.setdefault(e['id'], n['id'])

    if model['root'] is not None and model['root']['kind'] == 'named':
        visit(model['root'])
    return parent


def render_nodes(model):
    return [n for _, n in sorted(model['nodes'].items()) if n['type'] == 0x12]


def hidden_nodes(model):
    """IDs of the 0x12 nodes that the game does not draw.

    RenderSceneNode::Draw (func_0202cbcc) returns before it draws the node and
    its children when the render flag is clear.  A '?' prefix clears the flag at
    load time, and the area loader clears it for every 'Trap_' node
    (func_0207aa7c).
    """
    hidden = set()

    def visit(n, off):
        if n is None or n['kind'] != 'named':
            return
        if n['type'] == 0x12:
            off = off or not n['name_flags']['render'] or n['name'].startswith('Trap_')
            if off:
                hidden.add(n['id'])
        for c in n['children']:
            visit(c, off)

    visit(model['root'], False)
    return hidden


# ---------------------------------------------------------------------------
# Controllers.  Times are in seconds.
# ---------------------------------------------------------------------------

def _segment(keys, t):
    """Wrap t to the duration (the time of the last key) and find its segment."""
    duration = keys[-1][0]
    if duration > 0:
        t = t % duration
    i = 0
    while i < len(keys) - 2 and keys[i + 1][0] < t:
        i += 1
    return i, t


def value_at(node, t):
    """Evaluate a 0x60, 0x61 or 0x62 value controller."""
    if node is None:
        return 0.0
    typ = node['type']
    if typ == 0x60:
        return node['value']
    keys = node.get('keys')
    if not keys:
        return 0.0
    i, t = _segment(keys, t)
    if typ == 0x61:                       # func_020302a8
        t0, inv_dt, c3, c2, c1, c0 = keys[i]
        u = (t - t0) * inv_dt
        return ((c3 * u + c2) * u + c1) * u + c0
    t0, slope, value = keys[i]            # func_0203054c
    return value + (t - t0) * slope


def path_point(path, param):
    """Evaluate a 0x80 Bezier path (func_02035ac0).

    A parameter past the last key returns the start point; the path does not
    clamp or repeat.
    """
    keys = path['keys']
    for i in range(len(keys) - 1):
        t0, t1 = keys[i][0], keys[i + 1][0]
        if param <= t1:
            u = (param - t0) / (t1 - t0) if t1 != t0 else 0.0
            k = keys[i]
            return tuple(((k[1 + a] * u + k[4 + a]) * u + k[7 + a]) * u + k[10 + a]
                         for a in range(3))
    return tuple(keys[0][10:13]) if keys else (0.0, 0.0, 0.0)


def euler_matrix(a, b, c):
    """0x41: rotate about X by a, then Y by b, then Z by c (func_0202fa90)."""
    ca, sa, cb, sb, cc, sc = (math.cos(a), math.sin(a), math.cos(b),
                              math.sin(b), math.cos(c), math.sin(c))
    return [cb * cc, cb * sc, -sb, 0.0,
            sa * sb * cc - ca * sc, sa * sb * sc + ca * cc, sa * cb, 0.0,
            ca * sb * cc + sa * sc, ca * sb * sc - sa * cc, ca * cb, 0.0,
            0.0, 0.0, 0.0, 1.0]


def controller_duration(node):
    """Length in seconds of one loop of a controller, shape or material."""
    if node is None:
        return 0.0
    typ = node['type']
    if typ in (0x22, 0x75, 0x94):
        return node['count'] / node['fps'] if node['count'] > 1 and node['fps'] else 0.0
    if typ in (0x61, 0x62):
        return node['keys'][-1][0] if node['keys'] else 0.0
    if typ in (0x21, 0x31, 0x41):
        return max(controller_duration(r) for r in node['refs'])
    if typ == 0x32:
        return max([controller_duration(node['param'])]
                   + [controller_duration(e['weight']) for e in node['entries']])
    return 0.0


def model_duration(model):
    """Longest loop of any controller in the model, in seconds."""
    return max([controller_duration(n) for n in model['nodes'].values()] or [0.0])


# View used when no camera is given: look along +Y with Z up.
FRONT_VIEW = ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0))


class Pose:
    """World matrices of a model at one time, as seen from one camera.

    view is (right, up, back): the camera's axes in world space.  Only billboards
    use it.
    """

    def __init__(self, model, time=0.0, view=None):
        self.model = model
        self.time = time
        self.parent = build_parents(model)
        self.view = view if view is not None else FRONT_VIEW
        self._world = {}

    def position(self, node):
        if node is None:
            return (0.0, 0.0, 0.0)
        typ = node['type']
        if typ == 0x30:
            return node['offset']
        if typ == 0x31:
            return tuple(value_at(r, self.time) for r in node['refs'])
        if typ == 0x32:                   # func_0202f374
            # The game keeps only 4 fractional bits of a weight and rounds each
            # weighted point down to an integer, so a blend of paths is coarse.
            param = value_at(node['param'], self.time)
            total, used, acc, last = 0, 0, [0, 0, 0], (0.0, 0.0, 0.0)
            for e in node['entries']:
                w = math.floor(value_at(e['weight'], self.time) * 16.0)
                if w == 0 or e['spline'] is None:
                    continue
                last = apply_mat(self.world(e['spline']['id']),
                                 path_point(e['spline']['path'], param))
                used += 1
                total += w
                for a in range(3):
                    acc[a] += math.floor(last[a] * w)
            return last if used <= 1 or total == 0 else tuple(a / total for a in acc)
        return (0.0, 0.0, 0.0)

    def rotation(self, node):
        if node is None:
            return list(IDENTITY)
        if node['type'] == 0x40:
            return matrix_from_words(node['words'])
        if node['type'] == 0x41:
            return euler_matrix(*(value_at(r, self.time) for r in node['refs']))
        return list(IDENTITY)

    def local(self, node):
        """Local matrix of a controller that does not depend on the camera."""
        if node is None:
            return list(IDENTITY)
        typ = node['type']
        if typ in (0x20, 0x40, 0x50):
            return matrix_from_words(node['words'])
        if typ == 0x22:                   # func_0202e3c8
            mats = node['transforms']
            if not mats:
                return list(IDENTITY)
            f = self.time * node['fps']
            i = math.floor(f)
            k = f - i
            i %= len(mats)
            a, b = mats[i], mats[(i + 1) % len(mats)]
            return matrix_from_words([x + (y - x) * k for x, y in zip(a, b)])
        if typ == 0x21:                   # func_0202de98: T * R * S
            pos, rot, scl = node['refs']
            m = self.rotation(rot)
            if scl is not None:
                m = mat_mul(m, matrix_from_words(scl['words']))
            p = self.position(pos)
            for a in range(3):
                m[12 + a] += p[a]
            return m
        if typ in (0x23, 0x24, 0x30):
            m = list(IDENTITY)
            m[12:15] = node['offset']
            return m
        return list(IDENTITY)

    def billboard(self, node, parent):
        """World matrix of a 0x23 or 0x24 controller.

        The offset goes through the parent matrix, but the parent's rotation and
        scale are dropped.
        """
        right, up, back = self.view
        if node['type'] == 0x23:          # func_0202d490
            x, y, z = tuple(-v for v in right), back, up
        else:                             # func_0202d6d8
            length = math.hypot(right[0], right[1])
            x = (-right[0] / length, -right[1] / length, 0.0) if length > 1e-6 else (1.0, 0.0, 0.0)
            y, z = (-x[1], x[0], 0.0), (0.0, 0.0, 1.0)
        t = apply_mat(parent, node['offset'])
        return [*x, 0.0, *y, 0.0, *z, 0.0, *t, 1.0]

    def world(self, nid):
        """World matrix of a node; a shape or material gets its render node's."""
        m = self._world.get(nid)
        if m is not None:
            return m
        node = self.model['nodes'].get(nid)
        if node is None:
            return list(IDENTITY)
        pid = self.parent.get(nid)
        parent = self.world(pid) if pid is not None else list(IDENTITY)
        tr = node.get('transform')
        if tr is None:
            m = parent
        elif tr['type'] in (0x23, 0x24):
            m = self.billboard(tr, parent)
        else:
            m = mat_mul(parent, self.local(tr))
        self._world[nid] = m
        return m

    def all(self):
        for nid in self.model['nodes']:
            self.world(nid)
        return self._world


def transform_from_node(node, frame_idx=0):
    """Local 4x4 matrix of a transform controller at a 30 fps frame number.

    Billboards need a camera and a parent; here they only give their offset.
    """
    pose = Pose.__new__(Pose)
    pose.model, pose.parent, pose._world = {'nodes': {}}, {}, {}
    pose.time, pose.view = frame_idx / FRAME_RATE, FRONT_VIEW
    return pose.local(node)


def local_transform(node):
    if node is None or node['kind'] != 'named':
        return list(IDENTITY)
    return transform_from_node(node.get('transform'))


def world_transforms(model, time=0.0, view=None):
    """Return ({node id: world matrix}, {node id: parent id})."""
    pose = Pose(model, time, view)
    return pose.all(), pose.parent


def world_transforms_for_frame(model, frame_idx):
    return world_transforms(model, frame_idx / FRAME_RATE)


def animation_frame_count(model):
    """Number of 30 fps frames in the longest transform animation, or 0.

    The game plays every stored frame of a 0x22 controller, including a last
    frame that repeats the first one.
    """
    longest = max([controller_duration(n) for n in model['nodes'].values()
                   if n['type'] in TRANSFORM_TYPES] or [0.0])
    return int(math.ceil(longest * FRAME_RATE - 1e-6))


# ---------------------------------------------------------------------------
# GX command words
# ---------------------------------------------------------------------------

def _s10(v):
    v &= 0x3FF
    return v - 1024 if v >= 512 else v


def unpack_vtx10(word):
    """Decode a packed GX VTX_10 word: three signed 10-bit fields, 1/64 scale."""
    return (_s10(word) / 64.0, _s10(word >> 10) / 64.0, _s10(word >> 20) / 64.0)


def sign16(v):
    v &= 0xFFFF
    return v - 65536 if v >= 32768 else v


def decode_texcoord(word):
    """Decode a packed GX TEXCOORD word to normalised (u, v).

    Low 16 bits are S, high 16 bits are T, each 1 sign + 11 integer + 4
    fractional bits (1 texel = 16 units).  The game also sets the texture
    matrix scale to (width << 8, height << 8, 0x1000), i.e. width/16 and
    height/16 in fixed point.  That scales 12.4 texel units by width/16, so
    the final normalised coordinate is signed16 / 256.  Values can be
    negative or outside 0..1; the GX sampler repeats.
    """
    return (sign16(word) / 256.0, sign16(word >> 16) / 256.0)


def unpack_normal(word):
    """Decode packed GX NORMAL command word (three signed 10-bit fields, 1/512)."""
    return (_s10(word) / 512.0, _s10(word >> 10) / 512.0, _s10(word >> 20) / 512.0)


def bgr555_color(v):
    """Decode a 15-bit BGR555 colour word to RGB floats (bit 15 is ignored)."""
    r = (v & 0x1F) / 31.0
    g = ((v >> 5) & 0x1F) / 31.0
    b = ((v >> 10) & 0x1F) / 31.0
    return (r, g, b)


# ---------------------------------------------------------------------------
# Textures
# ---------------------------------------------------------------------------

TEXTURE_FORMATS = {1: 'A3I5', 2: '4-colour', 3: '16-colour', 4: '256-colour',
                   6: 'A5I3', 7: 'direct'}


def decode_dstex(data):
    """Decode a .dstex texture file to RGBA bytes, linear row-major top-to-bottom.

    Header: u8 format at +0, u16 width at +1, u16 height at +3.
    Palette formats: u16 palette_count at +5, then palette_count BGR555 u16
    entries, then pixel data.  Format 7 is direct 16bpp BGR555, no palette.

    For formats 2, 3 and 4 the loader (func_0202af20) makes colour index 0
    transparent if bit 15 of palette entry 0 is clear.  Bit 15 of the other
    entries has no effect.
    """
    if len(data) < 7:
        return None
    fmt = data[0]
    w = u16(data, 1)
    h = u16(data, 3)
    if fmt not in TEXTURE_FORMATS or w == 0 or h == 0 or w > 1024 or h > 1024:
        return None
    n = w * h
    out = bytearray(n * 4)
    if fmt == 7:
        if 5 + n * 2 > len(data):
            return None
        colours = struct.unpack_from('<%dH' % n, data, 5)
        for i, v in enumerate(colours):
            # GX direct colour: bit 15 is the alpha bit.
            out[i * 4:i * 4 + 4] = _rgb8(v) + (b'\xff' if v & 0x8000 else b'\0')
        return {'w': w, 'h': h, 'rgba': bytes(out), 'format': fmt, 'translucent': False}

    pc = u16(data, 5)
    pos = 7 + pc * 2
    need = {2: (n + 3) // 4, 3: (n + 1) // 2}.get(fmt, n)
    if pc == 0 or pos + need > len(data):
        return None
    palette = [_rgb8(v) for v in struct.unpack_from('<%dH' % pc, data, 7)]
    px = data[pos:pos + need]
    if fmt == 1:      # A3I5: index bits 0-4, alpha bits 5-7
        table = [(b & 31, (b >> 5) * 255 // 7) for b in range(256)]
    elif fmt == 6:    # A5I3: index bits 0-2, alpha bits 3-7
        table = [(b & 7, (b >> 3) * 255 // 31) for b in range(256)]
    else:
        clear0 = not u16(data, 7) & 0x8000
        table = [(i, 0 if i == 0 and clear0 else 255) for i in range(256)]
    rgba = [(palette[i] if i < pc else b'\0\0\0') + bytes((a,)) for i, a in table]
    for i in range(n):
        if fmt == 2:                # 2bpp, low bits first
            b = (px[i >> 2] >> ((i & 3) * 2)) & 3
        elif fmt == 3:              # 4bpp, low nibble first
            b = (px[i >> 1] >> ((i & 1) * 4)) & 15
        else:
            b = px[i]
        out[i * 4:i * 4 + 4] = rgba[b]
    return {'w': w, 'h': h, 'rgba': bytes(out), 'format': fmt,
            'translucent': fmt in (1, 6)}


def _rgb8(v):
    return bytes(((v & 0x1F) * 255 // 31, ((v >> 5) & 0x1F) * 255 // 31,
                  ((v >> 10) & 0x1F) * 255 // 31))


class TextureStore:
    """Find and decode the .dstex files that a model uses.

    The game sets the current directory to the model's own folder
    (Actors\\<name>\\ or Areas\\<name>\\) and opens the texture by name, so a
    name is only unique inside one folder.  Folders ("prefixes") here are
    lower-case archive paths that end in a backslash.
    """

    def __init__(self, unpacked=DEFAULT_UNPACKED):
        self.unpacked = os.path.abspath(unpacked)
        self.manifest = {}
        self.folders = {}
        self.texture_cache = {}
        self.prefix_cache = {}
        self._words = None
        self._load_manifest()
        self._load_folders()

    def _load_manifest(self):
        mp = os.path.join(self.unpacked, '_manifest.csv')
        if not os.path.isfile(mp):
            return
        with open(mp, newline='', encoding='utf-8', errors='replace') as f:
            for row in csv.DictReader(f):
                try:
                    crc = int(row['crc'], 16)
                except (KeyError, TypeError, ValueError):
                    continue
                self.manifest[crc] = row.get('name') or ('%08X.bin' % crc)

    def _load_folders(self):
        """Index the extracted .dstex files: folder prefix -> {name: path}."""
        for dp, _, files in os.walk(self.unpacked):
            for fn in files:
                if fn.lower().endswith('.dstex'):
                    self.folders.setdefault(self._prefix_of(dp), {})[fn.lower()] = \
                        os.path.join(dp, fn)

    def _prefix_of(self, directory):
        try:
            rel = os.path.relpath(directory, self.unpacked)
        except ValueError:              # on another Windows drive
            return None
        return rel.replace('/', BS).lower() + BS

    def _script_words(self):
        """Folder-name candidates for archives that were extracted without names."""
        if self._words is None:
            words = set()
            for dp, _, files in os.walk(self.unpacked):
                for fn in files:
                    if not fn.lower().endswith(('.lua', '.bin')):
                        continue
                    try:
                        with open(os.path.join(dp, fn), 'rb') as f:
                            data = f.read()
                    except OSError:
                        continue
                    for m in re.finditer(rb'[A-Za-z0-9_]{2,40}', data):
                        words.add(m.group().decode('ascii').lower())
            self._words = words
        return self._words

    def _find_file(self, prefix, lname):
        """Path of a texture inside one folder, or None."""
        path = self.folders.get(prefix, {}).get(lname)
        if path is None:
            # The entry can be in the archive under another or no name.
            name = self.manifest.get(zlib.crc32((prefix + lname).encode()) & 0xFFFFFFFF)
            if name:
                path = os.path.join(self.unpacked, *name.split(BS))
                if not os.path.isfile(path):
                    path = None
        return path

    def resolve_prefix(self, model, texture_names):
        """Find the archive folder that a model's texture names belong to."""
        names = sorted(set(t.lower() for t in texture_names if t))
        if not names:
            return None
        path = model.get('path')
        directory = os.path.dirname(path) if path else ''
        key = (directory, tuple(names))
        if key in self.prefix_cache:
            return self.prefix_cache[key]

        def hits(prefix):
            return sum(self._find_file(prefix, n) is not None for n in names)

        best = None
        # A model that is still in its extracted folder uses that folder.
        if directory:
            own = self._prefix_of(directory)
            if own in self.folders and hits(own):
                best = own
        if best is None and self.folders:
            # A copied model: take the folder that has the most of its textures.
            # Folders with the same names can have different pictures, so prefer
            # a folder that holds a byte-identical model.
            score, _, prefix = max((hits(p), self._has_copy(p, path), p) for p in self.folders)
            if score:
                best = prefix
        if best is None or hits(best) == 0:
            for word in sorted(self._script_words()) if self.manifest else ():
                for kind in ('actors', 'areas'):
                    prefix = kind + BS + word + BS
                    if (zlib.crc32((prefix + names[0]).encode()) & 0xFFFFFFFF) in self.manifest:
                        if best is None or hits(prefix) > hits(best):
                            best = prefix
        self.prefix_cache[key] = best
        return best

    def _has_copy(self, prefix, path):
        if not path or not os.path.isfile(path):
            return False
        size = os.path.getsize(path)
        some_texture = next(iter(self.folders[prefix].values()))
        directory = os.path.dirname(some_texture)
        for fn in os.listdir(directory):
            full = os.path.join(directory, fn)
            if fn.lower().endswith('.dss') and os.path.getsize(full) == size:
                with open(full, 'rb') as a, open(path, 'rb') as b:
                    if a.read() == b.read():
                        return True
        return False

    def resolve_texture_path(self, prefix, name):
        """Return the archive path string for a texture name, or None."""
        if not name or not prefix:
            return None
        return prefix + name.lower()

    def get_texture(self, prefix, name):
        """Return the decoded texture for a 0x92 texture name, or None."""
        if not name or not prefix:
            return None
        key = (prefix, name.lower())
        if key not in self.texture_cache:
            tex = None
            path = self._find_file(*key)
            if path is not None:
                try:
                    with open(path, 'rb') as f:
                        tex = decode_dstex(f.read())
                except OSError:
                    tex = None
            self.texture_cache[key] = tex
        return self.texture_cache[key]


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------

def material_for_node(model, parent, nid):
    """Material of the (first) render node that uses a shape."""
    pn = model['nodes'].get(parent.get(nid))
    return pn.get('material') if pn is not None else None


def resolve_material(material, index, time=0.0):
    """Follow 0x90 and 0x94 materials down to a 0x91, 0x92 or 0x93 material.

    A composite material picks entry (index % count) and passes the same index
    on, so composites can be nested (func_02035e74).  An animated material picks
    entry int((time + offset) * fps) % count (func_0203614c).
    """
    while material is not None and material['type'] in (0x90, 0x94):
        refs = material['refs']
        if not refs:
            return None
        if material['type'] == 0x90:
            i = index
        else:
            i = math.floor((time + material['time_offset']) * material['fps'])
        material = refs[i % len(refs)]
    return material


def resolve_texture_name(material, flag, time=0.0):
    """Texture name (lower-case) that a geometry group uses, or None."""
    leaf = resolve_material(material, flag, time)
    if leaf is not None and leaf['type'] == 0x92 and leaf['name']:
        return leaf['name'].lower()
    return None


def material_colours(leaf):
    """(diffuse, ambient) of a 0x91, 0x92 or 0x93 material.

    The material writes GX DIF_AMB (0x040004C0): diffuse in the low half and
    ambient in the high half.  0x91 and 0x93 leave the ambient colour black.
    """
    if leaf is None:
        return DEFAULT_FLAT, (0.0, 0.0, 0.0)
    v = leaf['dif_amb'] if leaf['type'] == 0x92 else leaf['value']
    return bgr555_color(v), bgr555_color(v >> 16)


def material_flat_color(material):
    """Diffuse colour of an untextured material, or None."""
    if material is not None and material.get('type') in (0x91, 0x93):
        return bgr555_color(material['value'])
    return None


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def resolve_shape(shape, time=0.0):
    """Follow a 0x75 shape to the shape that it shows at a time, or None.

    An animated shape plays once: past its last entry it draws nothing
    (func_02035834).  Its loop flag at +0x0C is not in the file, and the
    constructor does not set it.
    """
    while shape is not None and shape['type'] == 0x75:
        i = math.floor(time * shape['fps'])
        shape = shape['refs'][i] if 0 <= i < len(shape['refs']) else None
    return shape


def face_normal(p0, p1, p2):
    ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    l = (nx * nx + ny * ny + nz * nz) ** 0.5
    if l < 1e-9:
        return (0.0, 1.0, 0.0)
    return (nx / l, ny / l, nz / l)


def static_groups(shape):
    """Decode a 0x70-0x73 shape to a list of vertex groups in node space.

    Each group is a triangle list: {'flag', 'count', 'pos', 'nrm', 'uv', 'col'},
    where uv and col are None if the vertex type does not have them.
    """
    if 'decoded' in shape:
        return shape['decoded']
    typ = shape['type']
    sx, sy, sz = (v / 4096.0 for v in shape['pointA'])
    tx, ty, tz = (v / 4096.0 for v in shape['pointB'])
    step = shape['groups'][0]['rec_size'] // 4 if shape['groups'] else 1
    # Word index of each attribute in the vertex record.
    i_uv, i_nrm, i_col = {0x70: (1, 2, 3), 0x71: (1, 2, None),
                          0x72: (None, 1, 2), 0x73: (None, 1, None)}[typ]
    out = []
    for g in shape['groups']:
        n = g['count']
        words = struct.unpack_from('<%dI' % (n * step), g['raw'], 0)
        pos = []
        for w in words[0::step]:
            x, y, z = unpack_vtx10(w)
            pos.append((x * sx + tx, y * sy + ty, z * sz + tz))
        out.append({
            'flag': g['flag'], 'count': n - n % 3, 'pos': pos,
            'nrm': [unpack_normal(w) for w in words[i_nrm::step]],
            'uv': [decode_texcoord(w) for w in words[i_uv::step]] if i_uv else None,
            'col': [bgr555_color(w) for w in words[i_col::step]] if i_col else None,
        })
    shape['decoded'] = out
    return out


def skin_vertices(shape, bone_matrices):
    """Skin a 0x74 shape (func_020347f8).  Return (positions, normals).

    bone_matrices maps a bone node id to its matrix relative to the space that
    the result should be in.  A record is [index, X, Y, Z, W]; X, Y and Z are
    already multiplied by the weight, and W is weight / scale.  An index >= 0
    starts a vertex and ~index adds to it.
    """
    n = shape['vertex_count']
    ox, oy, oz = (v / 4096.0 for v in shape['pointA'])
    sx, sy, sz = (v / 4096.0 for v in shape['pointB'])
    acc = [(0.0, 0.0, 0.0)] * n
    for g in shape['groups']:
        m = bone_matrices.get(g['ref']['id'] if g['ref'] else None, IDENTITY)
        tx, ty, tz = m[12] - ox, m[13] - oy, m[14] - oz
        for idx, x, y, z, w in struct.iter_unpack('<5i', g['records']):
            q = (m[0] * x + m[4] * y + m[8] * z + tx * w,
                 m[1] * x + m[5] * y + m[9] * z + ty * w,
                 m[2] * x + m[6] * y + m[10] * z + tz * w)
            if idx < 0:
                a = acc[~idx]
                acc[~idx] = (a[0] + q[0], a[1] + q[1], a[2] + q[2])
            else:
                acc[idx] = q
    pos = [(a[0] / 4096.0 * sx + ox, a[1] / 4096.0 * sy + oy, a[2] / 4096.0 * sz + oz)
           for a in acc]

    # The file has no normals.  The game adds up the area-weighted normals of the
    # triangles around each vertex and normalises the sum.
    nrm = [[0.0, 0.0, 0.0] for _ in range(n)]
    for vg in shape['vertex_groups']:
        for a, b, c, _, _, _ in struct.iter_unpack('<6H', vg['raw']):
            p, q, r = acc[a], acc[b], acc[c]
            ux, uy, uz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
            vx, vy, vz = r[0] - p[0], r[1] - p[1], r[2] - p[2]
            fx, fy, fz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            for i in (a, b, c):
                s = nrm[i]
                s[0] += fx
                s[1] += fy
                s[2] += fz
    normals = []
    for s in nrm:
        l = math.sqrt(s[0] * s[0] + s[1] * s[1] + s[2] * s[2])
        normals.append((s[0] / l, s[1] / l, s[2] / l) if l > 1e-12 else (0.0, 0.0, 0.0))
    return pos, normals


def geom74_vertices(node, wts):
    """World-space vertices of a 0x74 shape for a set of world matrices."""
    return skin_vertices(node, wts)[0]


def collect_geometry(model, texture_store=None, frame_wts=None, time=0.0):
    """Bake the model at one time to world-space triangle groups.

    Returns (points, groups, textures, stats, trigger_groups, texture_paths).
    groups maps a texture name (None for untextured triangles) to flat 'pos',
    'nrm', 'uv' and 'col' arrays.  trigger_groups has the same layout and holds
    the nodes that the game does not draw.  Pass frame_wts (from
    world_transforms) to use other node matrices than those at the given time.

    'col' is the prelit vertex colour of 0x70 textured triangles, white for other
    textured triangles, and the material's diffuse colour for the rest.
    """
    wts = frame_wts if frame_wts is not None else world_transforms(model, time)[0]
    hidden = hidden_nodes(model)
    points = []
    groups = {}
    trigger_groups = {}
    textures = {}
    texture_paths = {}
    stats = {'geom_nodes': 0, 'verts': 0, 'faces': 0, 'textured_faces': 0}

    names = sorted(set(n['name'].lower() for n in model['nodes'].values()
                       if n['type'] == 0x92 and n['name']))
    prefix = texture_store.resolve_prefix(model, names) if texture_store and names else None

    def get_tex(name):
        tex = texture_store.get_texture(prefix, name) if prefix and name else None
        if tex is not None and name not in textures:
            textures[name] = tex
            texture_paths[name] = texture_store.resolve_texture_path(prefix, name)
        return tex

    def add(rn, flag, pos, nrm, uv, col):
        """Add a triangle list; uv and col can be None."""
        leaf = resolve_material(rn['material'], flag, time)
        off = rn['id'] in hidden
        name = None if off else resolve_texture_name(leaf, flag)
        if get_tex(name) is None:
            name = None
        # A 0x70 vertex colour is only sent together with a bitmap material.
        if leaf is None or leaf['type'] != 0x92:
            col = None
        flat = WHITE if name is not None else material_colours(leaf)[0]
        g = (trigger_groups if off else groups).setdefault(
            name, {'pos': [], 'nrm': [], 'uv': [], 'col': []})
        for i in range(len(pos)):
            g['pos'].extend(pos[i])
            g['nrm'].extend(nrm[i])
            g['uv'].extend(uv[i] if uv and name is not None else (0.0, 0.0))
            g['col'].extend(col[i] if col else flat)
        stats['faces'] += len(pos) // 3
        if name is not None:
            stats['textured_faces'] += len(pos) // 3

    for rn in render_nodes(model):
        shape = resolve_shape(rn['shape'], time)
        if shape is None:
            continue
        stats['geom_nodes'] += 1
        if shape['type'] == 0x74:
            vs, ns = skin_vertices(shape, wts)
            points.extend(vs)
            stats['verts'] += len(vs)
            uv_table = [decode_texcoord(w) for w in
                        struct.unpack_from('<%dI' % shape['uv_count'], shape['uv_raw'], 0)]
            for vg in shape['vertex_groups']:
                tris = list(struct.iter_unpack('<6H', vg['raw']))
                corners = [(t[k], t[k + 3]) for t in tris for k in range(3)]
                add(rn, vg['flag'], [vs[v] for v, _ in corners], [ns[v] for v, _ in corners],
                    [uv_table[u] for _, u in corners], None)
            continue
        wmat = wts.get(rn['id'], IDENTITY)
        for g in static_groups(shape):
            n = g['count']
            pos = [apply_mat(wmat, p) for p in g['pos'][:n]]
            nrm = [rotate_vec(wmat, v) for v in g['nrm'][:n]]
            points.extend(pos)
            stats['verts'] += n
            add(rn, g['flag'], pos, nrm, g['uv'], g['col'])

    return points, groups, textures, stats, trigger_groups, texture_paths


# ---------------------------------------------------------------------------
# HTML export
# ---------------------------------------------------------------------------

def _b64(fmt, values):
    values = list(values)
    return base64.b64encode(struct.pack('<%d%s' % (len(values), fmt), *values)).decode('ascii')


def _flat(rows):
    return [v for row in rows for v in row]


def export_scene(model, texture_store=None):
    """Convert a model to the JSON structure that the embedded script evaluates."""
    nodes = model['nodes']
    hidden = hidden_nodes(model)
    names = sorted(set(n['name'].lower() for n in nodes.values()
                       if n['type'] == 0x92 and n['name']))
    prefix = texture_store.resolve_prefix(model, names) if texture_store and names else None
    scene = {'nodes': [], 'shapes': [], 'materials': [], 'draws': [], 'cameras': [],
             'splines': [], 'textures': {}, 'duration': model_duration(model)}
    index = {}         # node id -> index in scene['nodes']
    shape_index = {}
    material_index = {}

    def value(n):
        if n is None:
            return {'k': 'const', 'v': 0.0}
        if n['type'] == 0x60:
            return {'k': 'const', 'v': n['value']}
        return {'k': 'bezier' if n['type'] == 0x61 else 'linear', 'keys': n['keys']}

    def position(n):
        if n is None:
            return {'k': 'const', 'v': [0, 0, 0]}
        if n['type'] == 0x31:
            return {'k': 'xyz', 'v': [value(r) for r in n['refs']]}
        if n['type'] == 0x32:
            return {'k': 'path', 'param': value(n['param']),
                    'e': [{'n': index[e['spline']['id']], 'w': value(e['weight']),
                           'keys': e['spline']['path']['keys']}
                          for e in n['entries'] if e['spline'] is not None]}
        return {'k': 'const', 'v': n['offset']}

    def controller(n):
        if n is None:
            return None
        typ = n['type']
        if typ == 0x20:
            return {'k': 'const', 'm': matrix_from_words(n['words'])}
        if typ == 0x22:
            return {'k': 'seq', 'fps': n['fps'], 'n': n['count'],
                    'm': _b64('f', _flat([w / 4096.0 for w in t] for t in n['transforms']))}
        if typ in (0x23, 0x24):
            return {'k': 'billboard' if typ == 0x23 else 'upright', 'o': n['offset']}
        pos, rot, scl = n['refs']
        out = {'k': 'prs', 'p': position(pos)}
        if rot is not None and rot['type'] == 0x41:
            out['e'] = [value(r) for r in rot['refs']]
        elif rot is not None:
            out['r'] = matrix_from_words(rot['words'])
        if scl is not None:
            out['s'] = matrix_from_words(scl['words'])
        return out

    def number(n, parent):
        """Give every node an index, parents first."""
        if n is None or n['id'] in index:
            return
        index[n['id']] = len(scene['nodes'])
        scene['nodes'].append({'p': parent, 'name': n['name']})
        for c in n.get('children', ()):
            number(c, index[n['id']])

    def shape(n):
        if n is None:
            return None
        if n['id'] in shape_index:
            return shape_index[n['id']]
        if n['type'] == 0x75:
            out = {'k': 'anim', 'fps': n['fps'], 'r': [shape(r) for r in n['refs']]}
        elif n['type'] == 0x74:
            out = {'k': 'skin', 'nv': n['vertex_count'],
                   'o': [v / 4096.0 for v in n['pointA']],
                   's': [v / 4096.0 for v in n['pointB']],
                   'bones': [[index[g['ref']['id']] if g['ref'] else -1, g['count']]
                             for g in n['groups']],
                   'rec': base64.b64encode(b''.join(g['records'] for g in n['groups'])).decode(),
                   'uv': _b64('f', _flat(decode_texcoord(w) for w in struct.unpack_from(
                       '<%dI' % n['uv_count'], n['uv_raw'], 0))),
                   'g': [{'m': vg['flag'], 't': base64.b64encode(vg['raw']).decode()}
                         for vg in n['vertex_groups']]}
        else:
            out = {'k': 'static', 'g': []}
            for g in static_groups(n):
                c = g['count']
                out['g'].append({
                    'm': g['flag'], 'pos': _b64('f', _flat(g['pos'][:c])),
                    'nrm': _b64('f', _flat(g['nrm'][:c])),
                    'uv': _b64('f', _flat(g['uv'][:c])) if g['uv'] else None,
                    # Only PTNC vertices are drawn with their own colour.
                    'col': _b64('f', _flat(g['col'][:c])) if n['type'] == 0x70 else None})
        scene['shapes'].append(out)
        shape_index[n['id']] = len(scene['shapes']) - 1
        return shape_index[n['id']]

    def material(n):
        if n is None:
            return None
        if n['id'] in material_index:
            return material_index[n['id']]
        if n['type'] == 0x90:
            out = {'k': 'composite', 'r': [material(r) for r in n['refs']]}
        elif n['type'] == 0x94:
            out = {'k': 'anim', 'fps': n['fps'], 'o': n['time_offset'],
                   'r': [material(r) for r in n['refs']]}
        else:
            dif, amb = material_colours(n)
            out = {'k': 'leaf', 'd': dif, 'a': amb}
            if n['type'] == 0x92:
                name = n['name'].lower()
                out['t'] = name
                tex = texture_store.get_texture(prefix, name) if prefix else None
                if tex is not None and name not in scene['textures']:
                    scene['textures'][name] = {
                        'w': tex['w'], 'h': tex['h'], 'tr': tex['translucent'],
                        'path': texture_store.resolve_texture_path(prefix, name),
                        'data': base64.b64encode(tex['rgba']).decode('ascii')}
        scene['materials'].append(out)
        material_index[n['id']] = len(scene['materials']) - 1
        return material_index[n['id']]

    number(model['root'], -1)
    for n in nodes.values():
        # Bones or splines that are only reachable through a reference.
        if n['kind'] in ('named', 'A0'):
            number(n, -1)
    for nid, i in index.items():
        n = nodes[nid]
        scene['nodes'][i]['c'] = controller(n.get('transform'))
        if n['type'] == 0xA0:
            scene['cameras'].append({'n': i, 'name': n['name'], 'proj': n['projection']})
        elif n['type'] == 0x13 and n['path'] is not None:
            scene['splines'].append({'n': i, 'keys': n['path']['keys']})
        elif n['type'] == 0x12 and n['shape'] is not None:
            scene['draws'].append({'n': i, 's': shape(n['shape']), 'm': material(n['material']),
                                   'hidden': nid in hidden})
    return scene


# The scene-graph evaluator.  It has no DOM or WebGL code, so it can be run on its
# own.  It must give the same results as Pose, resolve_material and skin_vertices.
ENGINE_JS = r'''
"use strict";
function decode(s, T) {
  const b = atob(s), u = new Uint8Array(b.length);
  for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
  return new T(u.buffer);
}
function mod(a, n) { return ((a % n) + n) % n; }
const IDENTITY = [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1];

// 4x4 matrices are column-major and act on column vectors.
function mul(a, b) {
  const r = new Array(16);
  for (let c = 0; c < 16; c += 4) for (let i = 0; i < 4; i++)
    r[c + i] = a[i] * b[c] + a[i + 4] * b[c + 1] + a[i + 8] * b[c + 2] + a[i + 12] * b[c + 3];
  return r;
}
function point(m, p) {
  return [m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12],
          m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13],
          m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14]];
}
function inverse(m) {
  const a = m[0], b = m[4], c = m[8], d = m[1], e = m[5], f = m[9], g = m[2], h = m[6], i = m[10];
  const det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g);
  if (Math.abs(det) < 1e-12) return IDENTITY.slice();
  const k = 1 / det;
  const r = [(e * i - f * h) * k, (f * g - d * i) * k, (d * h - e * g) * k, 0,
             (c * h - b * i) * k, (a * i - c * g) * k, (b * g - a * h) * k, 0,
             (b * f - c * e) * k, (c * d - a * f) * k, (a * e - b * d) * k, 0, 0, 0, 0, 1];
  for (let j = 0; j < 3; j++) r[12 + j] = -(r[j] * m[12] + r[j + 4] * m[13] + r[j + 8] * m[14]);
  return r;
}

function valueAt(c, t) {
  if (c.k === 'const') return c.v;
  const K = c.keys;
  if (!K.length) return 0;
  const dur = K[K.length - 1][0];
  if (dur > 0) t = mod(t, dur);
  let i = 0;
  while (i < K.length - 2 && K[i + 1][0] < t) i++;
  const k = K[i];
  if (c.k === 'linear') return k[2] + (t - k[0]) * k[1];
  const u = (t - k[0]) * k[1];
  return ((k[2] * u + k[3]) * u + k[4]) * u + k[5];
}
function pathPoint(K, x) {
  for (let i = 0; i + 1 < K.length; i++) {
    const t0 = K[i][0], t1 = K[i + 1][0], k = K[i];
    if (x <= t1) {
      const u = t1 !== t0 ? (x - t0) / (t1 - t0) : 0;
      return [0, 1, 2].map(a => ((k[1 + a] * u + k[4 + a]) * u + k[7 + a]) * u + k[10 + a]);
    }
  }
  return K.length ? K[0].slice(10, 13) : [0, 0, 0];
}
function euler(a, b, c) {   // X first, then Y, then Z
  const ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b), cc = Math.cos(c), sc = Math.sin(c);
  return [cb * cc, cb * sc, -sb, 0,
          sa * sb * cc - ca * sc, sa * sb * sc + ca * cc, sa * cb, 0,
          ca * sb * cc + sa * sc, ca * sb * sc - sa * cc, ca * cb, 0, 0, 0, 0, 1];
}

class Scene {
  constructor(data) {
    this.nodes = data.nodes;
    this.shapes = data.shapes;
    this.materials = data.materials;
    this.world = this.nodes.map(() => IDENTITY);
    for (const n of this.nodes) if (n.c && n.c.k === 'seq') n.c.f = decode(n.c.m, Float32Array);
    for (const s of this.shapes) {
      if (s.k === 'skin') {
        s.reci = decode(s.rec, Int32Array);
        s.uvs = decode(s.uv, Float32Array);
        s.pos = new Float32Array(s.nv * 3);
        s.nrm = new Float32Array(s.nv * 3);
        for (const g of s.g) g.tri = decode(g.t, Uint16Array);
      } else if (s.k === 'static') {
        for (const g of s.g) for (const a of ['pos', 'nrm', 'uv', 'col']) if (g[a]) g[a] = decode(g[a], Float32Array);
      }
    }
  }

  position(p, t) {
    if (p.k === 'const') return p.v;
    if (p.k === 'xyz') return p.v.map(v => valueAt(v, t));
    const x = valueAt(p.param, t), acc = [0, 0, 0];
    let total = 0, used = 0, last = [0, 0, 0];
    for (const e of p.e) {
      const w = Math.floor(valueAt(e.w, t) * 16);
      if (w === 0) continue;
      last = point(this.world[e.n], pathPoint(e.keys, x));
      used++; total += w;
      for (let a = 0; a < 3; a++) acc[a] += Math.floor(last[a] * w);
    }
    return used <= 1 || total === 0 ? last : acc.map(a => a / total);
  }

  // World matrix of a controller below a parent matrix.
  // view = {right, up, back}: the camera axes in world space.
  apply(c, parent, t, view) {
    if (!c) return parent;
    switch (c.k) {
      case 'const': return mul(parent, c.m);
      case 'seq': {
        if (!c.n) return parent;
        const f = t * c.fps, i = Math.floor(f), k = f - i;
        const a = mod(i, c.n) * 12, b = mod(i + 1, c.n) * 12, m = IDENTITY.slice();
        for (let j = 0; j < 12; j++) m[j + Math.floor(j / 3)] = c.f[a + j] + (c.f[b + j] - c.f[a + j]) * k;
        return mul(parent, m);
      }
      case 'prs': {
        let m = c.e ? euler(...c.e.map(v => valueAt(v, t))) : (c.r || IDENTITY).slice();
        if (c.s) m = mul(m, c.s);
        const p = this.position(c.p, t);
        for (let a = 0; a < 3; a++) m[12 + a] += p[a];
        return mul(parent, m);
      }
      default: {               // billboard, upright
        const r = view.right, o = point(parent, c.o);
        let x, y, z;
        if (c.k === 'billboard') { x = r.map(v => -v); y = view.back; z = view.up; }
        else {
          const l = Math.hypot(r[0], r[1]);
          x = l > 1e-6 ? [-r[0] / l, -r[1] / l, 0] : [1, 0, 0];
          y = [-x[1], x[0], 0]; z = [0, 0, 1];
        }
        return [...x, 0, ...y, 0, ...z, 0, ...o, 1];
      }
    }
  }
  update(t, view) {
    this.nodes.forEach((n, i) => {
      this.world[i] = this.apply(n.c, n.p < 0 ? IDENTITY : this.world[n.p], t, view);
    });
  }

  material(i, index, t) {
    let m = i === null ? null : this.materials[i];
    while (m && m.k !== 'leaf') {
      if (!m.r.length) return null;
      const j = m.k === 'composite' ? index : Math.floor((t + m.o) * m.fps);
      const next = m.r[mod(j, m.r.length)];
      m = next === null ? null : this.materials[next];
    }
    return m;
  }
  // An animated shape plays once and then draws nothing.
  shape(i, t) {
    let s = i === null ? null : this.shapes[i];
    while (s && s.k === 'anim') {
      const next = s.r[Math.floor(t * s.fps)];
      s = next === null || next === undefined ? null : this.shapes[next];
    }
    return s;
  }

  // Skin a shape into the space of its render node.  The game packs each result
  // as VTX_10, so positions are rounded down to 1/64 of the shape's scale.  It
  // computes the normals before that, from the exact positions.
  skin(s, nodeWorld) {
    const inv = inverse(nodeWorld), P = s.pos, N = s.nrm, R = s.reci, o = s.o;
    let r = 0;
    for (const [bone, count] of s.bones) {
      const m = mul(inv, bone < 0 ? IDENTITY : this.world[bone]);
      const tx = m[12] - o[0], ty = m[13] - o[1], tz = m[14] - o[2];
      for (let e = r + count * 5; r < e; r += 5) {
        const x = R[r + 1], y = R[r + 2], z = R[r + 3], w = R[r + 4], add = R[r] < 0;
        const v = (add ? ~R[r] : R[r]) * 3;
        const px = (m[0] * x + m[4] * y + m[8] * z + tx * w) / 4096;
        const py = (m[1] * x + m[5] * y + m[9] * z + ty * w) / 4096;
        const pz = (m[2] * x + m[6] * y + m[10] * z + tz * w) / 4096;
        if (add) { P[v] += px; P[v + 1] += py; P[v + 2] += pz; }
        else { P[v] = px; P[v + 1] = py; P[v + 2] = pz; }
      }
    }
    N.fill(0);
    for (const g of s.g) {
      const T = g.tri;
      for (let i = 0; i < T.length; i += 6) {
        const a = T[i] * 3, b = T[i + 1] * 3, c = T[i + 2] * 3;
        const ux = P[b] - P[a], uy = P[b + 1] - P[a + 1], uz = P[b + 2] - P[a + 2];
        const vx = P[c] - P[a], vy = P[c + 1] - P[a + 1], vz = P[c + 2] - P[a + 2];
        const x = uy * vz - uz * vy, y = uz * vx - ux * vz, z = ux * vy - uy * vx;
        for (const j of [a, b, c]) { N[j] += x; N[j + 1] += y; N[j + 2] += z; }
      }
    }
    for (let i = 0; i < N.length; i += 3) {
      const l = Math.hypot(N[i], N[i + 1], N[i + 2]) || 1;
      N[i] /= l; N[i + 1] /= l; N[i + 2] /= l;
    }
    for (let i = 0; i < P.length; i++) P[i] = Math.floor(P[i] * 64) / 64 * s.s[i % 3] + o[i % 3];
  }
}

// Vector L for a node, so that the light level of a vertex is max(0, dot(normal, L)).
// The game has one white light that shines along the view direction.  It rotates
// that direction into node space, clamps it to the GX range, and sends it while the
// node's matrix is loaded, so the GX applies the matrix to both light and normal
// (func_0202c218).  Without scale this is the dot product with the camera's back axis.
function lightVector(m, back) {
  const at = v => [0, 4, 8].map(c => m[c] * v[0] + m[c + 1] * v[1] + m[c + 2] * v[2]);
  const l = at(back).map(v => Math.max(-1, Math.min(511 / 512, v)));
  return at([0, 1, 2].map(i => m[i] * l[0] + m[i + 4] * l[1] + m[i + 8] * l[2]));
}
'''


HTML_TEMPLATE = r'''<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>@TITLE@ - Webfoot model viewer</title>
<style>
html,body{margin:0;height:100%;background:#111;color:#ddd;font:12px sans-serif;overflow:hidden;}
canvas{display:block;width:100vw;height:100vh;}
.panel{position:fixed;background:rgba(0,0,0,.65);padding:8px 12px;border-radius:6px;}
#info{top:8px;left:8px;max-width:60%;line-height:1.45;}
#controls{bottom:8px;left:8px;}
#controls>*{margin-right:6px;}
button,select{background:#222;color:#ddd;border:1px solid #555;padding:5px 9px;border-radius:5px;cursor:pointer;font:inherit;}
#gallery{bottom:8px;right:8px;max-width:40vw;max-height:60vh;overflow:auto;}
#gallery:empty,#gallery.off{display:none;}
#gallery .item{display:inline-block;margin:4px;text-align:center;vertical-align:top;}
#gallery canvas{width:64px;height:64px;image-rendering:pixelated;border:1px solid #444;}
#gallery .name{font-size:10px;color:#ccc;width:64px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}
</style></head><body>
<canvas id="c"></canvas>
<div id="info" class="panel">@INFO@<br>Drag or arrows to rotate, scroll or W/S to zoom, A/D and Shift+W/S to pan, Q/E to roll, R to reset.</div>
<div id="controls" class="panel">
<select id="camera" title="Camera (C)"><option value="-1">Free camera</option></select>
<button id="play" title="Space"></button><span id="time"></span>
<button id="triggers" title="Nodes that the game does not draw (T)"></button>
<button id="textures"></button>
</div>
<div id="gallery" class="panel off"></div>
<script>
@ENGINE@
</script>
<script>
"use strict";
const DATA = @DATA@;
const scene = new Scene(DATA);
const $ = id => document.getElementById(id);
const canvas = $('c');
const gl = canvas.getContext('webgl', {stencil: true, antialias: true, preserveDrawingBuffer: true});
if (!gl) { $('info').innerHTML += '<br>WebGL is not available in this browser.'; throw new Error('no WebGL'); }

// ---- State.  "#cam=NAME&t=SECONDS&pause&triggers" in the address sets the start values.
const args = new URLSearchParams(location.hash.slice(1));
let time = parseFloat(args.get('t')) || 0, playing = !args.has('pause');
let showTriggers = args.has('triggers'), showGallery = false, camera = -1;
const animated = DATA.duration > 0;

// ---- Shaders
function program(vs, fs) {
  const p = gl.createProgram();
  for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const loc = {p};
  for (const n of ['aPos', 'aNrm', 'aCol', 'aUV']) loc[n] = gl.getAttribLocation(p, n);
  for (const n of ['uMVP', 'uLit', 'uLight', 'uDif', 'uAmb', 'uTex', 'uUseTex', 'uPass', 'uColour']) loc[n] = gl.getUniformLocation(p, n);
  return loc;
}
// Lighting is per vertex, as on the DS.  Lit colour = diffuse * level + ambient, clamped.
const mesh = program(`
attribute vec3 aPos, aNrm, aCol; attribute vec2 aUV;
uniform mat4 uMVP; uniform float uLit; uniform vec3 uLight, uDif, uAmb;
varying vec3 vCol; varying vec2 vUV;
void main() {
  vCol = uLit > 0.5 ? clamp(uDif * max(0.0, dot(aNrm, uLight)) + uAmb, 0.0, 1.0) : aCol;
  vUV = aUV; gl_Position = uMVP * vec4(aPos, 1.0);
}`, `
precision mediump float;
uniform sampler2D uTex; uniform float uUseTex, uPass;
varying vec3 vCol; varying vec2 vUV;
void main() {
  vec4 c = vec4(vCol, 1.0);
  if (uUseTex > 0.5) c *= texture2D(uTex, vUV);
  // Pass 0 draws the opaque pixels, pass 1 the translucent ones.
  if (uPass < 0.5 ? c.a < 0.99 : (c.a >= 0.99 || c.a < 0.01)) discard;
  gl_FragColor = c;
}`);
const flat = program('attribute vec3 aPos; uniform mat4 uMVP; void main() { gl_Position = uMVP * vec4(aPos, 1.0); }',
  'precision mediump float; uniform vec4 uColour; void main() { gl_FragColor = uColour; }');

// ---- Buffers and textures
function buffer(data, usage) {
  const b = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, usage || gl.STATIC_DRAW);
  return b;
}
for (const s of scene.shapes) {
  for (const g of s.g || []) {
    if (s.k === 'static') {
      g.n = g.pos.length / 3;
      g.buf = {aPos: buffer(g.pos), aNrm: buffer(g.nrm), aUV: g.uv && buffer(g.uv), aCol: g.col && buffer(g.col)};
    } else {
      g.n = g.tri.length / 2;
      g.corner = new Uint16Array(g.n);
      const uv = new Float32Array(g.n * 2);
      for (let i = 0; i < g.n; i++) {
        const t = Math.floor(i / 3) * 6 + i % 3, u = g.tri[t + 3] * 2;
        g.corner[i] = g.tri[t]; uv[i * 2] = s.uvs[u]; uv[i * 2 + 1] = s.uvs[u + 1];
      }
      g.p = new Float32Array(g.n * 3); g.q = new Float32Array(g.n * 3);
      g.buf = {aPos: buffer(g.p, gl.DYNAMIC_DRAW), aNrm: buffer(g.q, gl.DYNAMIC_DRAW), aUV: buffer(uv), aCol: null};
    }
  }
}
function uploadSkin(s) {
  for (const g of s.g) {
    for (let i = 0; i < g.n; i++) for (let a = 0; a < 3; a++) {
      g.p[i * 3 + a] = s.pos[g.corner[i] * 3 + a]; g.q[i * 3 + a] = s.nrm[g.corner[i] * 3 + a];
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, g.buf.aPos); gl.bufferSubData(gl.ARRAY_BUFFER, 0, g.p);
    gl.bindBuffer(gl.ARRAY_BUFFER, g.buf.aNrm); gl.bufferSubData(gl.ARRAY_BUFFER, 0, g.q);
  }
}
const textures = {};
for (const [name, t] of Object.entries(DATA.textures)) {
  const px = decode(t.data, Uint8Array), id = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, id);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, t.w, t.h, 0, gl.RGBA, gl.UNSIGNED_BYTE, px);
  // The DS does not filter textures, and the game sets repeat for S and T.
  const wrap = (t.w & (t.w - 1)) || (t.h & (t.h - 1)) ? gl.CLAMP_TO_EDGE : gl.REPEAT;
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrap);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
  textures[name] = {id, translucent: t.tr};
  const item = document.createElement('div'), cv = document.createElement('canvas'), label = document.createElement('div');
  item.className = 'item'; label.className = 'name'; label.textContent = name; item.title = t.path;
  cv.width = t.w; cv.height = t.h;
  cv.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(px.buffer), t.w, t.h), 0, 0);
  item.append(cv, label); $('gallery').append(item);
}
const splines = DATA.splines.map(s => {
  const p = [], end = s.keys[s.keys.length - 1][0];
  for (let i = 0; i <= 64; i++) p.push(...pathPoint(s.keys, end * i / 64));
  return {n: s.n, buf: buffer(new Float32Array(p))};
});

// ---- Free camera.  q turns camera space (X right, Y up, Z back) into world space (Z up).
const qmul = (a, b) => [a[3]*b[0]+a[0]*b[3]+a[1]*b[2]-a[2]*b[1], a[3]*b[1]-a[0]*b[2]+a[1]*b[3]+a[2]*b[0],
                        a[3]*b[2]+a[0]*b[1]-a[1]*b[0]+a[2]*b[3], a[3]*b[3]-a[0]*b[0]-a[1]*b[1]-a[2]*b[2]];
const qaxis = (x, y, z, a) => { const s = Math.sin(a / 2); return [x * s, y * s, z * s, Math.cos(a / 2)]; };
function qrot(q, v) {
  const [x, y, z, w] = q, tx = 2*(y*v[2]-z*v[1]), ty = 2*(z*v[0]-x*v[2]), tz = 2*(x*v[1]-y*v[0]);
  return [v[0]+w*tx+y*tz-z*ty, v[1]+w*ty+z*tx-x*tz, v[2]+w*tz+x*ty-y*tx];
}
let q, dist, target, radius = 1, centre = [0, 0, 0];
function turn(a, before) { q = before ? qmul(a, q) : qmul(q, a); const l = Math.hypot(...q); q = q.map(v => v / l); }
// Actors face +Y, so start on that side of a skinned model.
const yaw = scene.shapes.some(s => s.k === 'skin') ? Math.PI + 0.5 : 0.5;
function reset() { q = qmul(qaxis(0, 0, 1, yaw), qaxis(1, 0, 0, Math.PI / 2 - 0.3)); dist = radius * 2.4; target = centre.slice(); }
function axes() { return {right: qrot(q, [1, 0, 0]), up: qrot(q, [0, 1, 0]), back: qrot(q, [0, 0, 1])}; }
reset();

// ---- Fit the free camera to the drawn geometry
(function fit() {
  scene.update(time, axes());
  const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
  const anyDrawn = DATA.draws.some(d => !d.hidden);
  if (!anyDrawn) showTriggers = true;
  for (const d of DATA.draws) {
    if (d.hidden && anyDrawn) continue;
    const s = scene.shape(d.s, time), w = scene.world[d.n];
    if (!s) continue;
    if (s.k === 'skin') scene.skin(s, w);
    for (const P of s.k === 'skin' ? [s.pos] : s.g.map(g => g.pos)) for (let i = 0; i < P.length; i += 3) {
      const v = point(w, [P[i], P[i + 1], P[i + 2]]);
      for (let a = 0; a < 3; a++) { lo[a] = Math.min(lo[a], v[a]); hi[a] = Math.max(hi[a], v[a]); }
    }
  }
  if (lo[0] <= hi[0]) {
    centre = [0, 1, 2].map(a => (lo[a] + hi[a]) / 2);
    radius = Math.max(0.01, Math.hypot(...[0, 1, 2].map(a => hi[a] - lo[a])) / 2);
  }
  reset();
})();

// ---- Controls
DATA.cameras.forEach((c, i) => { const o = document.createElement('option'); o.value = i; o.textContent = c.name; $('camera').append(o); });
if (!DATA.cameras.length) $('camera').style.display = 'none';
if (!animated) { $('play').style.display = 'none'; $('time').style.display = 'none'; }
if (!DATA.draws.some(d => d.hidden) && !splines.length) $('triggers').style.display = 'none';
if (!Object.keys(textures).length) $('textures').style.display = 'none';
function labels() {
  $('camera').value = camera;
  $('play').textContent = playing ? 'Pause' : 'Play';
  $('triggers').textContent = 'Hidden nodes: ' + (showTriggers ? 'on' : 'off');
  $('textures').textContent = 'Textures: ' + (showGallery ? 'on' : 'off');
  $('gallery').classList.toggle('off', !showGallery);
}
camera = DATA.cameras.findIndex(c => c.name === args.get('cam'));
$('camera').onchange = e => { camera = +e.target.value; e.target.blur(); labels(); };
$('play').onclick = e => { playing = !playing; e.target.blur(); labels(); };
$('triggers').onclick = e => { showTriggers = !showTriggers; e.target.blur(); labels(); };
$('textures').onclick = e => { showGallery = !showGallery; e.target.blur(); labels(); };
labels();
const keys = {};
addEventListener('keydown', e => {
  const k = e.key.toLowerCase(); keys[k] = true;
  if (k.startsWith('arrow') || k === ' ') e.preventDefault();
  if (e.repeat) return;
  if (k === 'r') { camera = -1; reset(); }
  if (k === 't') showTriggers = !showTriggers;
  if (k === ' ') playing = !playing;
  if (k === 'c') camera = camera + 1 < DATA.cameras.length ? camera + 1 : -1;
  labels();
});
addEventListener('keyup', e => { keys[e.key.toLowerCase()] = false; });
addEventListener('blur', () => { for (const k in keys) keys[k] = false; });
let drag = null;
canvas.addEventListener('mousedown', e => { drag = [e.clientX, e.clientY]; });
addEventListener('mouseup', () => { drag = null; });
addEventListener('mousemove', e => {
  if (!drag) return;
  turn(qaxis(0, 0, 1, (drag[0] - e.clientX) * 0.01), true);
  turn(qaxis(1, 0, 0, (drag[1] - e.clientY) * 0.01), false);
  drag = [e.clientX, e.clientY];
});
const zoom = f => { dist = Math.max(radius * 0.02, Math.min(radius * 50, dist * f)); };
canvas.addEventListener('wheel', e => { e.preventDefault(); zoom(e.deltaY > 0 ? 1.1 : 0.9); }, {passive: false});
function moveKeys(dt) {
  const a = 2.4 * dt, pan = radius * 1.2 * dt, v = axes();
  if (keys.arrowleft) turn(qaxis(0, 0, 1, -a), true);
  if (keys.arrowright) turn(qaxis(0, 0, 1, a), true);
  if (keys.arrowup) turn(qaxis(1, 0, 0, -a), false);
  if (keys.arrowdown) turn(qaxis(1, 0, 0, a), false);
  if (keys.q) turn(qaxis(0, 0, 1, a), false);
  if (keys.e) turn(qaxis(0, 0, 1, -a), false);
  const move = (d, s) => { for (let i = 0; i < 3; i++) target[i] += d[i] * s; };
  if (keys.a) move(v.right, -pan);
  if (keys.d) move(v.right, pan);
  if (keys.w) keys.shift ? move(v.up, pan) : zoom(1 - dt);
  if (keys.s) keys.shift ? move(v.up, -pan) : zoom(1 + dt);
}

// ---- Drawing
function viewport() {
  const dpr = devicePixelRatio || 1, W = Math.floor(innerWidth * dpr), H = Math.floor(innerHeight * dpr);
  if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
  gl.viewport(0, 0, W, H);
  if (camera < 0) return W / H;
  // A scene camera's projection matrix is for the 256x192 DS screen.
  const w = Math.min(W, Math.floor(H * 4 / 3)), h = Math.min(H, Math.floor(W * 3 / 4));
  gl.viewport((W - w) >> 1, (H - h) >> 1, w, h);
  return 4 / 3;
}
function currentCamera(aspect) {
  if (camera >= 0) {
    // Camera nodes do not depend on the view, so this update can use any view.
    scene.update(time, axes());
    const c = DATA.cameras[camera], m = scene.world[c.n];
    return {right: m.slice(0, 3), up: m.slice(4, 7), back: m.slice(8, 11), viewProj: mul(c.proj, inverse(m))};
  }
  const v = axes(), eye = target.map((x, i) => x + v.back[i] * dist);
  const near = Math.max(dist * 0.01, radius * 0.002), far = dist + radius * 4, f = 1 / Math.tan(Math.PI / 7);
  const proj = [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0];
  v.viewProj = mul(proj, inverse([...v.right, 0, ...v.up, 0, ...v.back, 0, ...eye, 1]));
  return v;
}
function attribute(loc, buf, size, r, g, b) {
  if (loc < 0) return;
  if (!buf) { gl.disableVertexAttribArray(loc); gl.vertexAttrib3f(loc, r, g, b); return; }
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
}
function drawMesh(pass, list, view) {
  gl.useProgram(mesh.p);
  gl.uniform1i(mesh.uTex, 0);
  gl.uniform1f(mesh.uPass, pass);
  for (const {d, s} of list) {
    const m = scene.world[d.n];
    gl.uniformMatrix4fv(mesh.uMVP, false, mul(view.viewProj, m));
    gl.uniform3fv(mesh.uLight, lightVector(m, view.back));
    for (const g of s.g) {
      const leaf = scene.material(d.m, g.m, time);
      if (!leaf || !g.n) continue;
      const bitmap = 't' in leaf, tex = bitmap ? textures[leaf.t] : null;
      if (pass === 1 && !(tex && tex.translucent)) continue;
      // PTNC vertices with a bitmap use their own colour; everything else is lit.
      gl.uniform1f(mesh.uLit, bitmap && g.buf.aCol ? 0 : 1);
      gl.uniform3fv(mesh.uDif, leaf.d);
      gl.uniform3fv(mesh.uAmb, leaf.a);
      gl.uniform1f(mesh.uUseTex, tex ? 1 : 0);
      if (tex) gl.bindTexture(gl.TEXTURE_2D, tex.id);
      attribute(mesh.aPos, g.buf.aPos, 3, 0, 0, 0);
      attribute(mesh.aNrm, g.buf.aNrm, 3, 0, 0, 0);
      attribute(mesh.aCol, g.buf.aCol, 3, 1, 1, 1);
      attribute(mesh.aUV, g.buf.aUV, 2, 0, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, g.n);
    }
  }
}
function draw() {
  const view = currentCamera(viewport());
  gl.clearColor(0.09, 0.09, 0.1, 1);
  gl.depthMask(true);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
  scene.update(time, view);
  const list = [], hidden = [];
  for (const d of DATA.draws) {
    if (d.hidden && !showTriggers) continue;
    const s = scene.shape(d.s, time);
    if (!s) continue;
    if (s.k === 'skin') { scene.skin(s, scene.world[d.n]); uploadSkin(s); }
    (d.hidden ? hidden : list).push({d, s});
  }
  gl.enable(gl.DEPTH_TEST);
  gl.enable(gl.CULL_FACE);           // POLYGON_ATTR 0x001F0881: front faces only
  gl.disable(gl.BLEND);
  drawMesh(0, list, view);
  // Translucent pixels write depth.  All polygons have ID 0, and the DS does not
  // blend a translucent pixel over another one with the same ID.
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  gl.enable(gl.STENCIL_TEST);
  gl.stencilFunc(gl.EQUAL, 0, 255);
  gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR);
  drawMesh(1, list, view);
  gl.disable(gl.STENCIL_TEST);

  if (showTriggers) {
    gl.disable(gl.CULL_FACE);
    gl.depthMask(false);
    gl.useProgram(flat.p);
    for (const loc of [mesh.aNrm, mesh.aCol, mesh.aUV]) if (loc >= 0 && loc !== flat.aPos) gl.disableVertexAttribArray(loc);
    gl.uniform4f(flat.uColour, 0.85, 0.45, 0.2, 0.3);
    for (const {d, s} of hidden) {
      gl.uniformMatrix4fv(flat.uMVP, false, mul(view.viewProj, scene.world[d.n]));
      for (const g of s.g) { attribute(flat.aPos, g.buf.aPos, 3); gl.drawArrays(gl.TRIANGLES, 0, g.n); }
    }
    gl.uniform4f(flat.uColour, 0.3, 0.9, 1, 1);
    for (const s of splines) {
      gl.uniformMatrix4fv(flat.uMVP, false, mul(view.viewProj, scene.world[s.n]));
      attribute(flat.aPos, s.buf, 3); gl.drawArrays(gl.LINE_STRIP, 0, 65);
    }
  }
}
let last = performance.now();
function frame(now) {
  const dt = Math.min(0.1, Math.max(0, now - last) / 1000); last = now;
  if (playing) time += dt;
  if (animated) $('time').textContent = (time % DATA.duration).toFixed(2) + ' / ' + DATA.duration.toFixed(2) + ' s';
  moveKeys(dt);
  draw();
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
</script></body></html>
'''


def html_escape(text):
    return (text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;'))


def make_html(scene, title, info_lines):
    # "<" is escaped so that a node name cannot close the script element.
    data = json.dumps(scene, separators=(',', ':')).replace('<', '\\u003c')
    parts = {'TITLE': html_escape(title), 'ENGINE': ENGINE_JS, 'DATA': data,
             'INFO': '<br>'.join(html_escape(t) for t in info_lines)}
    return re.sub('@(TITLE|ENGINE|DATA|INFO)@', lambda m: parts[m.group(1)], HTML_TEMPLATE)


def make_no_geometry_html(path, model):
    named = []
    others = []
    for n in model['nodes'].values():
        if n['kind'] == 'named' and n.get('name'):
            named.append('%s (id %d)' % (n['name'], n['id']))
        elif n.get('name'):
            others.append('%s (0x%02x)' % (n['name'], n['type']))
    lines = [
        '%s has no renderable geometry.' % os.path.basename(path),
        'It contains %d nodes, but no render nodes (type 0x12) with a shape.' % model['node_count'],
    ]
    if named:
        lines.append('Named nodes: ' + ', '.join(named))
    if others:
        lines.append('Other nodes: ' + ', '.join(others))
    body = ''.join('<p>%s</p>' % html_escape(t) for t in lines)
    return ('<!DOCTYPE html>\n<html><head><meta charset="utf-8">'
            '<title>Webfoot model viewer - no geometry</title>\n'
            '<style>html,body{margin:0;height:100%;background:#111;color:#ddd;'
            'font-family:sans-serif;}main{display:flex;align-items:center;'
            'justify-content:center;height:100%;text-align:center;padding:24px;'
            'box-sizing:border-box;}p{font-size:18px;margin:8px 0;}</style>'
            '</head><body><main><div>' + body + '</div></main></body></html>')


def write_view(path, out_path, texture_store=None):
    model = parse_model(path)
    base = os.path.basename(path)
    scene = export_scene(model, texture_store)
    if not scene['draws']:
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write(make_no_geometry_html(path, model))
        print('%s: no renderable geometry (nodes=%d)' % (base, model['node_count']))
        print('Wrote', out_path)
        return out_path
    stats = collect_geometry(model, None)[3]
    drawn = sum(not d['hidden'] for d in scene['draws'])
    wanted = set(m['t'] for m in scene['materials'] if m.get('t'))
    info = ['%s: nodes=%d draws=%d hidden=%d verts=%d faces=%d textures=%d' % (
        base, model['node_count'], drawn, len(scene['draws']) - drawn,
        stats['verts'], stats['faces'], len(scene['textures']))]
    if scene['duration']:
        info.append('animation: %.2f s' % scene['duration'])
    missing = sorted(wanted - set(scene['textures']))
    if missing:
        info.append('textures not found: ' + ', '.join(missing))
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(make_html(scene, base, info))
    print('\n'.join(info))
    print('Wrote', out_path)
    return out_path


def main():
    ap = argparse.ArgumentParser(description='Display Webfoot DS models')
    ap.add_argument('input', help='model file or directory')
    ap.add_argument('-o', '--output', default=None,
                    help='output HTML file, or output directory for a directory input')
    ap.add_argument('--unpacked', default=DEFAULT_UNPACKED,
                    help='unpacked archive directory (default: %(default)s)')
    ap.add_argument('--no-open', action='store_true', help='do not open browser')
    args = ap.parse_args()

    texture_store = None
    if os.path.isdir(args.unpacked):
        texture_store = TextureStore(args.unpacked)

    written = []
    if os.path.isdir(args.input):
        out_dir = args.output if args.output else os.path.join(os.getcwd(), 'webfoot_views')
        os.makedirs(out_dir, exist_ok=True)
        names = [n for n in sorted(os.listdir(args.input))
                 if not n.startswith('.') and os.path.isfile(os.path.join(args.input, n))]
        # An extracted asset folder also holds textures; only open its models.
        if any(n.lower().endswith('.dss') for n in names):
            names = [n for n in names if n.lower().endswith('.dss')]
        for name in names:
            full = os.path.join(args.input, name)
            try:
                written.append(write_view(full, os.path.join(out_dir, name + '.html'),
                                          texture_store))
            except Exception as e:
                print('FAIL %s: %s' % (full, e), file=sys.stderr)
    else:
        out_path = args.output if args.output else os.path.join(
            os.getcwd(), os.path.basename(args.input) + '.html')
        written.append(write_view(args.input, out_path, texture_store))

    if not written:
        print('No models found.', file=sys.stderr)
        sys.exit(1)
    if not args.no_open:
        for p in written:
            webbrowser.open('file://' + os.path.abspath(p).replace(os.sep, '/'))


if __name__ == '__main__':
    main()
