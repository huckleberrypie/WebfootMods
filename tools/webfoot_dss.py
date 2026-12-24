#!/usr/bin/env python3
"""Write Webfoot DS models (.dss) and textures (.dstex).

This is the counterpart of the parser in view_webfoot.py and uses the same node
dictionaries: write_model() turns a parsed or a newly built scene graph into a
file.  The format is described in docs/model-format.md of the port.

The module does not need Blender.  The functions that take vertex or pixel data
need numpy, which Blender ships.

Check that every shipped model survives a parse and write unchanged:
    python tools/webfoot_dss.py PATH/TO/gamedata
"""
import math
import os
import struct
import sys

try:
    from . import view_webfoot as vw
except ImportError:
    import view_webfoot as vw

FPS = 30                      # every shipped sequence uses this rate
MAX_FRAMES = 255              # u8 frame count of a 0x22 controller
DEFAULT_DIF_AMB = 0x4A52CA52  # 18/31 grey for both, with the usual bit 15
IDENTITY_AXES = [4096, 0, 0, 0, 4096, 0, 0, 0, 4096]
TEXTURE_SIZES = (8, 16, 32, 64, 128, 256, 512, 1024)


class DssError(ValueError):
    """The data cannot be stored in the format."""


def fx(value):
    """Float -> signed 32-bit fixed point with 12 fractional bits."""
    v = math.floor(value * 4096.0 + 0.5)
    if not -0x80000000 <= v <= 0x7FFFFFFF:
        raise DssError('value %g is outside the fixed-point range' % value)
    return v


# ---------------------------------------------------------------------------
# Serialiser
# ---------------------------------------------------------------------------

class _Writer:
    def __init__(self):
        self.out = bytearray()
        self.ids = {}

    def pack(self, fmt, *values):
        try:
            self.out += struct.pack(fmt, *values)
        except struct.error as e:
            raise DssError('value out of range: %s' % e) from None

    def name(self, text):
        try:
            raw = text.encode('ascii')
        except UnicodeEncodeError:
            raise DssError('name %r is not plain ASCII' % text) from None
        if len(raw) > 255:
            raise DssError('name %r is longer than 255 characters' % text)
        self.pack('<B', len(raw))
        self.out += raw

    def refs(self, nodes):
        for n in nodes:
            self.ref(n)

    def matrix(self, words, flags):
        self.pack('<12iI', *words, flags)

    def ref(self, node):
        """Write a reference.  The first use of a node also defines it, and IDs
        count up in that order, as in the shipped files."""
        if node is None:
            return self.pack('<H', 0)
        nid = self.ids.get(id(node))
        if nid is not None:
            return self.pack('<H', nid)
        nid = self.ids[id(node)] = len(self.ids) + 1
        self.pack('<HB', nid, node['type'])
        self.payload(node, node['type'])

    def payload(self, n, typ):
        if typ in vw.NAMED_EXTRA:
            self.name(n['name'])
            self.pack('<H', len(n['children']))
            self.refs(n['children'])
            self.refs(n['extra'])
        elif typ in (0x20, 0x40, 0x50):
            self.matrix(n['words'], n['extra'])
            self.matrix(n['words2'], n['extra2'])
        elif typ == 0x22:
            self.pack('<IB', n['fps'], len(n['transforms']))
            for words, flags in zip(n['transforms'], n['flags']):
                self.matrix(words, flags)
        elif typ in (0x23, 0x24, 0x30):
            self.pack('<3i', *(fx(v) for v in n['offset']))
        elif typ in (0x21, 0x31, 0x41):
            self.refs(n['refs'])
        elif typ == 0x32:
            self.ref(n['param'])
            self.pack('<B', len(n['entries']))
            for e in n['entries']:
                self.refs((e['spline'], e['weight']))
        elif typ == 0x60:
            self.pack('<i', fx(n['value']))
        elif typ in (0x61, 0x62, 0x80):
            self.pack('<H', len(n['keys']))
            for key in n['keys']:
                self.pack('<%di' % len(key), *(fx(v) for v in key))
        elif typ in vw.STATIC_SHAPE_TYPES:
            self.pack('<B', len(n['groups']))
            self.pack('<6i', *n['pointA'], *n['pointB'])
            for g in n['groups']:
                self.pack('<BH', g['flag'], g['count'])
                self.out += g['raw']
        elif typ == 0x74:
            self.pack('<6i', *n['pointA'], *n['pointB'])
            self.pack('<B', len(n['groups']))
            for g in n['groups']:
                self.ref(g['ref'])
                self.pack('<H', g['count'])
                self.out += g['records']
            self.pack('<HH', n['vertex_count'], n['uv_count'])
            self.out += n['uv_raw']
            self.pack('<B', len(n['vertex_groups']))
            for g in n['vertex_groups']:
                self.pack('<BH', g['flag'], g['count'])
                self.out += g['raw']
        elif typ == 0x75:
            self.pack('<IH', n['fps'], len(n['refs']))
            self.refs(n['refs'])
        elif typ == 0x90:
            self.pack('<H', len(n['refs']))
            self.refs(n['refs'])
        elif typ == 0x91:
            self.pack('<H', n['value'])
        elif typ == 0x92:
            self.name(n['name'])
            self.pack('<I', n['dif_amb'])
        elif typ == 0x93:
            pass
        elif typ == 0x94:
            self.pack('<iiH', fx(n['fps']), fx(n['time_offset']), len(n['refs']))
            self.refs(n['refs'])
        elif typ == 0xA0:
            self.ref(n['transform'])
            self.name(n['name'])
            self.pack('<16i', *(fx(v) for v in n['projection']))
        else:
            raise DssError('unknown node type 0x%02X' % typ)


def write_model(root):
    """Serialise the scene graph below a root node to the bytes of a .dss file."""
    w = _Writer()
    w.ref(root)
    if len(w.ids) > 0xFFFF:
        raise DssError('the model has %d nodes; the limit is 65535' % len(w.ids))
    return struct.pack('<H', len(w.ids)) + bytes(w.out)


# ---------------------------------------------------------------------------
# Node builders.  A matrix is anything that can be read as m[row][column].
# ---------------------------------------------------------------------------

def matrix_words(m):
    return [fx(m[r][c]) for c in range(4) for r in range(3)]


def matrix_flags(words):
    """Terms that the engine can skip: 1 no scale, 2 no rotation, 4 no
    translation.  The shipped files always set every flag that applies."""
    if words[:9] == IDENTITY_AXES:
        flags = 3
    elif not any(words[i] for i in (1, 2, 3, 5, 6, 7)):
        flags = 2
    else:
        # A rotation has unit axes that are at right angles.  Allow for rounding.
        axes = [[v / 4096.0 for v in words[i:i + 3]] for i in (0, 3, 6)]
        dots = [sum(a * b for a, b in zip(axes[i], axes[j])) - (i == j)
                for i in range(3) for j in range(i, 3)]
        flags = 1 if max(abs(d) for d in dots) < 0.004 else 0
    return flags | (0 if any(words[9:12]) else 4)


def constant(m, typ=0x20):
    """0x20, 0x40 or 0x50: a matrix and its inverse."""
    words = matrix_words(m)
    inv = vw.mat_inverse(vw.matrix_from_words(words))
    words2 = [fx(inv[c * 4 + r]) for c in range(4) for r in range(3)]
    return {'type': typ, 'kind': 'transform2', 'words': words, 'extra': matrix_flags(words),
            'words2': words2, 'extra2': matrix_flags(words2)}


def transform(matrices, fps=FPS):
    """0x20 for a matrix that never changes, otherwise 0x22 with one per frame."""
    words = [matrix_words(m) for m in matrices]
    # A difference of one step is rounding.
    if all(max(v) - min(v) <= 1 for v in zip(*words)):
        return constant(matrices[0])
    if len(words) > MAX_FRAMES:
        raise DssError('an animation has %d frames; the limit is %d' % (len(words), MAX_FRAMES))
    return {'type': 0x22, 'kind': 'transformArray', 'fps': fps, 'count': len(words),
            'transforms': words, 'flags': [matrix_flags(w) for w in words]}


def billboard(offset, upright):
    return {'type': 0x24 if upright else 0x23, 'kind': 'raw12', 'offset': tuple(offset)}


def named(typ, name, children, *extra):
    """0x10 to 0x14.  extra: transform; shape and material, or path."""
    node = {'type': typ, 'kind': 'named', 'name': name, 'children': children,
            'extra': list(extra)}
    if extra:
        node['transform'] = extra[0]
    if typ == 0x12:
        node['shape'], node['material'] = extra[1:]
        node['name_flags'] = vw.name_flags(name)
    elif typ == 0x13:
        node['path'] = extra[1]
    return node


def camera(name, tr, projection):
    """projection is a 4x4 matrix, m[row][column]."""
    return {'type': 0xA0, 'kind': 'A0', 'name': name, 'transform': tr,
            'projection': [projection[r][c] for c in range(4) for r in range(4)]}


def path(points, times):
    """0x80 from cubic Bezier segments [(p0, p1, p2, p3), ...] and one time per
    key (segments + 1)."""
    keys = []
    for t, (p0, p1, p2, p3) in zip(times, points):
        c3 = [d - a + 3 * (b - c) for a, b, c, d in zip(p0, p1, p2, p3)]
        c2 = [3 * (a - 2 * b + c) for a, b, c in zip(p0, p1, p2)]
        c1 = [3 * (b - a) for a, b in zip(p0, p1)]
        keys.append((t, *c3, *c2, *c1, *p0))
    # The last key only marks the end; the game never evaluates it.
    keys.append((times[-1], *[0.0] * 9, *points[-1][3]))
    return {'type': 0x80, 'kind': 'path', 'count': len(keys), 'keys': keys}


def bgr555(rgb):
    """Three floats from 0 to 1 -> 15-bit colour."""
    r, g, b = (min(31, max(0, math.floor(c * 31 + 0.5))) for c in rgb)
    return r | g << 5 | b << 10


def flat_material(rgb):
    return {'type': 0x91, 'kind': 'u16', 'value': bgr555(rgb) | 0x8000}


def dummy_material():
    return {'type': 0x93, 'kind': 'empty', 'value': vw.DUMMY_COLOURS[0]}


def bitmap_material(name, diffuse, ambient):
    # The two high bits are copied from DEFAULT_DIF_AMB, which nearly every
    # shipped material uses.
    return {'type': 0x92, 'kind': 'texture', 'name': name,
            'dif_amb': bgr555(diffuse) | 0x8000 | bgr555(ambient) << 16}


def composite_material(refs):
    if len(refs) > 256:
        raise DssError('a mesh uses %d materials; the limit is 256' % len(refs))
    return {'type': 0x90, 'kind': 'refsN', 'count': len(refs), 'refs': refs}


def animated_material(refs, fps, offset):
    return {'type': 0x94, 'kind': 'ref94', 'count': len(refs), 'refs': refs,
            'fps': fps, 'time_offset': offset}


def animated_shape(shapes, fps):
    return {'type': 0x75, 'kind': 'animShape', 'fps': int(fps), 'count': len(shapes),
            'refs': shapes}


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def _pack10(v):
    import numpy as np
    v = v.astype(np.int64) & 0x3FF
    return (v[:, 0] | v[:, 1] << 10 | v[:, 2] << 20).astype(np.uint32)


def _pack_uv(uv):
    """Pack triangle corners to TEXCOORD words.

    Textures repeat, so a triangle that is outside the signed 16-bit range is
    moved back by a whole number of textures.
    """
    import numpy as np
    st = np.rint(uv * 256.0).astype(np.int64).reshape(-1, 3, 2)
    far = (np.abs(st) > 0x7FFF).any(axis=1)
    shift = np.rint(st.mean(axis=1) / 256.0).astype(np.int64) * 256
    st = (st - np.where(far, shift, 0)[:, None, :]).reshape(-1, 2)
    if len(st) and np.abs(st).max() > 0x7FFF:
        raise DssError('a triangle repeats its texture more than 128 times')
    return ((st[:, 0] & 0xFFFF) | (st[:, 1] & 0xFFFF) << 16).astype(np.uint32)


def vertex_grid(points, old=None):
    """Choose the (scale, translation) words that map VTX_10 values to points.

    Positions are stored as steps of scale / 64 from -512 to 511.  The scale is
    at least 1/16, as in the shipped files.  old is the grid that the mesh was
    imported with; it is kept if all points still lie on it, so that an unedited
    mesh is written without any rounding.
    """
    import numpy as np
    if old is not None and old[0] > 0:
        s, t = np.array(old[:3]) / 4096.0, np.array(old[3:]) / 4096.0
        q = (points - t) / s * 64.0
        r = np.rint(q)
        if np.abs(q - r).max() < 0.05 and r.min() >= -512 and r.max() <= 511:
            return list(old[:3]), list(old[3:])
    lo, hi = points.min(axis=0), points.max(axis=0)
    scale = [max(256, math.ceil((h - l) * 4096.0 * 64.0 / 1023.0)) for l, h in zip(lo, hi)]
    # Half a step above the centre, so that both ends fall on a step.
    trans = [fx((l + h) / 2.0 + (s / 4096.0 / 128.0 if h > l else 0.0))
             for l, h, s in zip(lo, hi, scale)]
    return scale, trans


def static_shape(groups, old_grid=None):
    """Build a 0x70 to 0x73 shape.

    groups: [(material index, positions, normals, uvs or None, colours or None)],
    with one row for each triangle corner.  The attributes that are present
    select the type.  uv is in the game's convention (V down), colours are 0..1.
    """
    import numpy as np
    has_uv = bool(groups) and groups[0][3] is not None
    has_col = bool(groups) and groups[0][4] is not None
    typ = (0x70 if has_col else 0x71) if has_uv else (0x72 if has_col else 0x73)
    size = vw.STATIC_SHAPE_TYPES[typ]
    if groups:
        scale, trans = vertex_grid(np.vstack([g[1] for g in groups]), old_grid)
    else:
        scale, trans = [256] * 3, [0] * 3
    s, t = np.array(scale) / 4096.0, np.array(trans) / 4096.0
    out = []
    for index, pos, nrm, uv, col in groups:
        words = [_pack10(np.clip(np.rint((pos - t) / s * 64.0), -512, 511))]
        if has_uv:
            words.append(_pack_uv(uv))
        # The shipped files store 1.0 as 510 and -1.0 as -511.
        words.append(_pack10(np.clip(np.floor(nrm * 510.99), -511, 510)))
        if has_col:
            c = np.clip(np.floor(col * 31 + 0.5), 0, 31).astype(np.uint32)
            words.append(c[:, 0] | c[:, 1] << 5 | c[:, 2] << 10)
        if len(pos) > 0xFFFF:
            raise DssError('%d triangles use one material; the limit is 21845' % (len(pos) // 3))
        out.append({'flag': index, 'count': len(pos), 'rec_size': size,
                    'raw': np.stack(words, axis=1).astype('<u4').tobytes()})
    if len(out) > 255:
        raise DssError('a mesh uses %d materials; the limit is 255' % len(out))
    return {'type': typ, 'kind': 'geom', 'group_count': len(out), 'groups': out,
            'pointA': tuple(scale), 'pointB': tuple(trans)}


def skin_bounds(frames):
    """(translation, scale) words for a skinned mesh.

    frames: vertex positions in node space, one array per animation frame.  The
    rule is the one of the shipped files: the centre of the bounds over the whole
    animation, and 2.5 times the largest half extent.  The game also uses the
    result as the bounding box of the actor.
    """
    import numpy as np
    lo = np.min([f.min(axis=0) for f in frames], axis=0)
    hi = np.max([f.max(axis=0) for f in frames], axis=0)
    scale = max(1.0 / 64.0, float((hi - lo).max()) / 2.0 * 2.5 / 8.0)
    return [fx(v) for v in (lo + hi) / 2.0], fx(scale)


def skin_shape(bones, vertex_count, groups, bounds):
    """Build a 0x74 shape.

    bones: [(bone node, vertex indices, positions in bone space, weights)]; the
    weights of a vertex must add up to 1.
    groups: [(material index, (n, 3) vertex indices, (n, 3, 2) uvs)].

    The game keeps the vertex records of only one of an actor's animation files
    (func_02034658), so all of them must list the same bones in the same order.
    """
    import numpy as np
    if vertex_count > 0xFFFF:
        raise DssError('a skinned mesh has %d vertices; the limit is 65535' % vertex_count)
    if len(bones) > 255:
        raise DssError('a skinned mesh uses %d bones; the limit is 255' % len(bones))
    trans, scale = bounds
    # W is weight / scale.  Give the rounding error to the largest weight, so
    # that the sum is the same for every vertex.
    one = 4096.0 * 4096.0 / scale
    which = np.concatenate([np.full(len(b[1]), k) for k, b in enumerate(bones)])
    index = np.concatenate([b[1] for b in bones]).astype(np.int64)
    local = np.vstack([b[2] for b in bones])
    exact = np.concatenate([b[3] for b in bones]) * one
    w = np.rint(exact).astype(np.int64)
    missing = int(round(one)) - np.bincount(index, w, vertex_count).astype(np.int64)
    order = np.lexsort((-exact, index))
    first = order[np.unique(index[order], return_index=True)[1]]
    if len(first) != vertex_count:
        raise DssError('%d vertices have no bone weight' % (vertex_count - len(first)))
    w[first] += missing[index[first]]
    xyz = np.rint(local * w[:, None]).astype(np.int64)
    # The first record of a vertex starts it; the others add to it.
    start = np.zeros(len(index), bool)
    start[np.unique(index, return_index=True)[1]] = True
    rec = np.column_stack([np.where(start, index, ~index), xyz, w])
    if np.abs(rec).max() > 0x7FFFFFFF:
        raise DssError('a skinned mesh is too large')

    corner_uv = (np.vstack([g[2].reshape(-1, 2) for g in groups]) if groups
                 else np.zeros((0, 2)))
    table, uv_index = np.unique(_pack_uv(corner_uv), return_inverse=True)
    if len(table) > 0xFFFF:
        raise DssError('a skinned mesh has %d texture coordinates; the limit is 65535' % len(table))
    out, at = [], 0
    for index, tris, _ in groups:
        n = len(tris)
        uvs = uv_index[at:at + n * 3].reshape(n, 3)
        at += n * 3
        if n > 0xFFFF:
            raise DssError('%d triangles use one material; the limit is 65535' % n)
        out.append({'flag': index, 'count': n,
                    'raw': np.hstack([tris, uvs]).astype('<u2').tobytes()})
    return {'type': 0x74, 'kind': 'geom74', 'pointA': tuple(trans), 'pointB': (scale,) * 3,
            'group_count': len(bones),
            'groups': [{'ref': b[0], 'count': len(b[1]),
                        'records': rec[which == k].astype('<i4').tobytes()}
                       for k, b in enumerate(bones)],
            'vertex_count': vertex_count, 'uv_count': len(table),
            'uv_raw': table.astype('<u4').tobytes(), 'vertex_groups': out}


# ---------------------------------------------------------------------------
# Bind pose
# ---------------------------------------------------------------------------

def skin_records(shape):
    """Records of a 0x74 shape as (positions in bone space, weights), arrays of
    shape (bones, vertices, 3) and (bones, vertices)."""
    import numpy as np
    pos = np.zeros((len(shape['groups']), shape['vertex_count'], 3))
    weight = np.zeros(pos.shape[:2])
    for b, g in enumerate(shape['groups']):
        r = np.frombuffer(g['records'], '<i4').reshape(-1, 5).astype(float)
        i = r[:, 0].astype(int)
        i = np.where(i < 0, ~i, i)
        # A vertex can have more than one record for the same bone.
        np.add.at(pos[b], i, r[:, 1:4])
        np.add.at(weight[b], i, r[:, 4])
        pos[b] /= np.where(weight[b] > 0, weight[b], 1.0)[:, None]
    weight /= np.maximum(weight.sum(axis=0), 1.0)
    return pos, weight


def _blend(pose, pos, weight):
    """(blended vertices, each bone's own idea of each vertex)."""
    import numpy as np
    q = np.einsum('bij,bvj->bvi', pose[:, :3, :3], pos) + pose[:, None, :3, 3]
    return (weight[..., None] * q).sum(axis=0), q


def _cross(v):
    """Matrices that map x to v cross x."""
    import numpy as np
    m = np.zeros((len(v), 3, 3))
    m[:, 0, 1], m[:, 0, 2], m[:, 1, 2] = -v[:, 2], v[:, 1], -v[:, 0]
    m[:, 1, 0], m[:, 2, 0], m[:, 2, 1] = v[:, 2], -v[:, 1], v[:, 0]
    return m


def recover_bind_pose(pos, weight, poses, joints, iterations=60, joint_weight=0.1):
    """Find bone matrices for which the influences of each vertex agree.

    The format stores vertices in bone space and has no bind pose, but a rest
    pose is needed to edit the mesh.  In the bind pose all bones of a vertex put
    it in the same place, and the joints are where the animation has them.  This
    solves for that with the Levenberg-Marquardt method, starting from the
    animation frame that comes closest.  Bones that share no vertices keep their
    place in that frame.

    poses: (frames, bones, 4, 4).  joints: [(parent, child, child origin in
    parent space)].  Returns (bones, 4, 4) and the index of the start frame.
    """
    import numpy as np
    count = len(weight)
    bone, vert = np.nonzero(weight * ((weight > 0).sum(axis=0) > 1))
    w, p = weight[bone, vert], pos[bone, vert]
    ja = np.array([j[0] for j in joints], int)
    jc = np.array([j[1] for j in joints], int)
    jo = np.array([j[2] for j in joints], float).reshape(-1, 3)
    # The joints only have to hold where a shared vertex can move them.
    rec, jnt = np.arange(len(bone)), np.arange(len(joints))

    def residuals(rot, org):
        turned = np.einsum('kij,kj->ki', rot[bone], p)
        x = turned + org[bone]
        mean = np.zeros((weight.shape[1], 3))
        np.add.at(mean, vert, w[:, None] * x)
        arm = np.einsum('kij,kj->ki', rot[ja], jo)
        r = np.concatenate([(w[:, None] * (x - mean[vert])).ravel(),
                            (joint_weight * (arm + org[ja] - org[jc])).ravel()])
        return r, turned, arm

    def cost(pose):
        r = residuals(pose[:, :3, :3], pose[:, :3, 3])[0]
        return r @ r

    start = min(range(len(poses)), key=lambda f: cost(np.asarray(poses[f], float)))
    pose = np.array(poses[start], float)
    if not len(bone):
        return pose, start
    rot, org = pose[:, :3, :3], pose[:, :3, 3]
    r, turned, arm = residuals(rot, org)
    damping, eye = 1e-3, np.eye(3)
    for _ in range(iterations):
        # Unknowns: a translation and a small rotation for each bone.
        d = np.zeros((len(bone), 3, count, 6))
        d[rec, :, bone, :3] = eye
        d[rec, :, bone, 3:] = -_cross(turned)
        mean = np.zeros((weight.shape[1], 3, count, 6))
        np.add.at(mean, vert, w[:, None, None, None] * d)
        d = w[:, None, None, None] * (d - mean[vert])
        g = np.zeros((len(joints), 3, count, 6))
        g[jnt, :, ja, :3] = joint_weight * eye
        g[jnt, :, ja, 3:] = -joint_weight * _cross(arm)
        g[jnt, :, jc, :3] -= joint_weight * eye
        jac = np.concatenate([d, g]).reshape(len(r), -1)
        a, b = jac.T @ jac, -jac.T @ r
        old = r @ r
        while damping < 1e6:
            step = np.linalg.solve(a + damping * np.eye(len(a)), b).reshape(count, 6)
            angle = np.linalg.norm(step[:, 3:], axis=1)
            k = _cross(step[:, 3:] / np.maximum(angle, 1e-12)[:, None])
            turn = (eye + np.sin(angle)[:, None, None] * k
                    + (1 - np.cos(angle))[:, None, None] * (k @ k))
            trial = residuals(turn @ rot, org + step[:, :3])
            if trial[0] @ trial[0] < old:
                break
            damping *= 4
        else:
            break
        rot, org = turn @ rot, org + step[:, :3]
        r, turned, arm = trial
        damping = max(damping / 8, 1e-9)
        if old - r @ r < 1e-6 * old:
            break
    pose[:, :3, :3], pose[:, :3, 3] = rot, org
    return pose, start

# ---------------------------------------------------------------------------
# Textures
# ---------------------------------------------------------------------------

def _reduce_colours(colours, counts, limit):
    """Median cut with a k-means pass.  colours: (n, 3) 5-bit values.
    Returns (palette, index of each colour)."""
    import numpy as np
    if len(colours) <= limit:
        return colours, np.arange(len(colours))
    c = colours.astype(float)
    boxes = [np.arange(len(c))]
    while len(boxes) < limit:
        # Split the box with the largest weighted variance along its worst axis.
        score = [(counts[b][:, None] * (c[b] - np.average(c[b], axis=0, weights=counts[b])) ** 2)
                 .sum(axis=0) if len(b) > 1 else np.zeros(3) for b in boxes]
        k = int(np.argmax([s.max() for s in score]))
        if score[k].max() <= 0:
            break
        b = boxes.pop(k)
        b = b[np.argsort(c[b][:, int(np.argmax(score[k]))], kind='stable')]
        cum = np.cumsum(counts[b])
        cut = min(max(1, int(np.searchsorted(cum, cum[-1] / 2.0))), len(b) - 1)
        boxes += [b[:cut], b[cut:]]
    centre = np.array([np.average(c[b], axis=0, weights=counts[b]) for b in boxes])
    for _ in range(8):
        near = ((c[:, None] - centre[None]) ** 2).sum(axis=2).argmin(axis=1)
        for k in range(len(centre)):
            if (near == k).any():
                centre[k] = np.average(c[near == k], axis=0, weights=counts[near == k])
    palette = np.clip(np.rint(centre), 0, 31).astype(np.int64)
    near = ((c[:, None] - palette[None]) ** 2).sum(axis=2).argmin(axis=1)
    return palette, near


def encode_dstex(rgba, fmt=None):
    """Encode an image as a .dstex file.

    rgba: (height, width, 4) uint8 array, top row first.  fmt is a format number
    from vw.TEXTURE_FORMATS, or None for the smallest one that suits the image:
    A5I3 or A3I5 if it has partial transparency, else 4, 16 or 256 colours.
    """
    import numpy as np
    h, w = rgba.shape[:2]
    if w not in TEXTURE_SIZES or h not in TEXTURE_SIZES:
        raise DssError('texture size %dx%d: each side must be a power of two from 8 to 1024'
                       % (w, h))
    if fmt is not None and fmt not in vw.TEXTURE_FORMATS:
        raise DssError('unknown texture format %r' % fmt)
    flat = rgba.reshape(-1, 4).astype(np.int64)
    rgb = (flat[:, :3] * 31 + 127) // 255
    alpha = flat[:, 3]
    translucent = ((alpha > 8) & (alpha < 247)).any()
    if fmt == 7:
        value = rgb @ (1, 32, 1024) | np.where(alpha >= 128, 0x8000, 0)
        return struct.pack('<BHH', fmt, w, h) + value.astype('<u2').tobytes()

    by_alpha = fmt in (1, 6) or (fmt is None and translucent)
    seen = alpha > 0 if by_alpha else alpha >= 128
    keys, inverse, counts = np.unique(rgb[seen] @ (1, 32, 1024), return_inverse=True,
                                      return_counts=True)
    colours = np.stack([keys & 31, keys >> 5 & 31, keys >> 10], axis=1)
    clear = 0 if by_alpha or seen.all() else 1      # entry 0 is the transparent one
    if fmt is None:
        if by_alpha:
            fmt = 6 if len(colours) <= 8 else 1
        else:
            need = len(colours) + clear
            fmt = 2 if need <= 4 else 3 if need <= 16 else 4
    limit = {1: 32, 2: 4, 3: 16, 4: 256, 6: 8}[fmt] - clear
    palette, near = _reduce_colours(colours, counts, limit)
    pixels = np.zeros(w * h, np.int64)
    pixels[seen] = near[inverse] + clear
    words = [0] * clear + [int(v) | 0x8000 for v in palette @ (1, 32, 1024)]
    words = words or [0]
    if fmt == 1:
        pixels |= (alpha * 7 + 127) // 255 << 5
    elif fmt == 6:
        pixels |= (alpha * 31 + 127) // 255 << 3
    elif fmt == 2:
        pixels = pixels.reshape(-1, 4) @ (1, 4, 16, 64)
    elif fmt == 3:
        pixels = pixels.reshape(-1, 2) @ (1, 16)
    return (struct.pack('<BHHH', fmt, w, h, len(words)) + struct.pack('<%dH' % len(words), *words)
            + pixels.astype(np.uint8).tobytes())


# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    good = bad = 0
    for top in sys.argv[1:]:
        paths = [top] if os.path.isfile(top) else sorted(
            os.path.join(dp, fn) for dp, _, files in os.walk(top)
            for fn in files if fn.lower().endswith(('.dss', '.bin')))
        for path in paths:
            with open(path, 'rb') as f:
                data = f.read()
            if path.lower().endswith('.bin') and b'Scene Root' not in data[:32]:
                continue
            same = write_model(vw.parse_model(path)['root']) == data
            good, bad = good + same, bad + (not same)
            if not same:
                print('DIFFERENT', path)
    print('%d files written back unchanged, %d different' % (good, bad))
    sys.exit(1 if bad or not good else 0)


if __name__ == '__main__':
    main()
