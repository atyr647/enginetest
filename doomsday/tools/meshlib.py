"""Tiny mesh construction + OBJ / MD5 / MD2 writers (own code, MIT).

Authoring convention: Z up, X forward, units = Doom map units.
"""
import math
import struct

import numpy as np


class Mesh:
    def __init__(self):
        self.parts = {}     # material -> dict(v=[], uv=[], n=[], f=[], joint=[])
        self.order = []

    def part(self, mat):
        if mat not in self.parts:
            self.parts[mat] = dict(v=[], uv=[], n=[], f=[], joint=[])
            self.order.append(mat)
        return self.parts[mat]

    def tri(self, mat, verts, uvs, joint=0, normals=None):
        p = self.part(mat)
        base = len(p['v'])
        verts = [np.asarray(v, float) for v in verts]
        if normals is None:
            n = np.cross(verts[1] - verts[0], verts[2] - verts[0])
            ln = np.linalg.norm(n)
            n = n / ln if ln > 0 else np.array([0, 0, 1.0])
            normals = [n, n, n]
        for v, t, nn in zip(verts, uvs, normals):
            p['v'].append(v)
            p['uv'].append(t)
            p['n'].append(np.asarray(nn, float))
            p['joint'].append(joint)
        p['f'].append((base, base + 1, base + 2))

    def quad(self, mat, a, b, c, d, uva=(0, 0), uvb=(1, 0), uvc=(1, 1), uvd=(0, 1), joint=0, normals=None):
        """Counter-clockwise quad a-b-c-d (seen from outside)."""
        if normals is None:
            self.tri(mat, [a, b, c], [uva, uvb, uvc], joint)
            self.tri(mat, [a, c, d], [uva, uvc, uvd], joint)
        else:
            self.tri(mat, [a, b, c], [uva, uvb, uvc], joint, [normals[0], normals[1], normals[2]])
            self.tri(mat, [a, c, d], [uva, uvc, uvd], joint, [normals[0], normals[2], normals[3]])

    def box(self, mat, center, size, uvscale=1 / 32.0, joint=0, rot=None):
        cx, cy, cz = center
        sx, sy, sz = [s / 2 for s in size]
        P = lambda x, y, z: self._xf(np.array([x, y, z]), center, rot)
        faces = [
            ((-sx, -sy, -sz), (sx, -sy, -sz), (sx, -sy, sz), (-sx, -sy, sz), (2 * sx, 2 * sz)),   # -y
            ((sx, sy, -sz), (-sx, sy, -sz), (-sx, sy, sz), (sx, sy, sz), (2 * sx, 2 * sz)),       # +y
            ((sx, -sy, -sz), (sx, sy, -sz), (sx, sy, sz), (sx, -sy, sz), (2 * sy, 2 * sz)),       # +x
            ((-sx, sy, -sz), (-sx, -sy, -sz), (-sx, -sy, sz), (-sx, sy, sz), (2 * sy, 2 * sz)),   # -x
            ((-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz), (2 * sx, 2 * sy)),       # +z
            ((-sx, sy, -sz), (sx, sy, -sz), (sx, -sy, -sz), (-sx, -sy, -sz), (2 * sx, 2 * sy)),   # -z
        ]
        for a, b, c, d, (w, h) in faces:
            u, v = w * uvscale, h * uvscale
            self.quad(mat, P(*a), P(*b), P(*c), P(*d), (0, v), (u, v), (u, 0), (0, 0), joint)

    def _xf(self, local, center, rot):
        if rot is not None:
            local = rot @ local
        return local + np.asarray(center, float)

    def cylinder(self, mat, base, radius, height, seg=12, uvscale=1 / 32.0, caps=True, joint=0, radius_top=None,
                 rot=None):
        rt = radius if radius_top is None else radius_top
        circ = 2 * math.pi * max(radius, rt)
        for i in range(seg):
            a0 = 2 * math.pi * i / seg
            a1 = 2 * math.pi * (i + 1) / seg
            p = lambda a, r, z: self._xf(np.array([r * math.cos(a), r * math.sin(a), z]), base, rot)
            n0 = np.array([math.cos(a0), math.sin(a0), (radius - rt) / max(height, 1e-3)])
            n1 = np.array([math.cos(a1), math.sin(a1), (radius - rt) / max(height, 1e-3)])
            if rot is not None:
                n0, n1 = rot @ n0, rot @ n1
            u0, u1 = circ * uvscale * i / seg, circ * uvscale * (i + 1) / seg
            v = height * uvscale
            self.quad(mat, p(a0, radius, 0), p(a1, radius, 0), p(a1, rt, height), p(a0, rt, height),
                      (u0, v), (u1, v), (u1, 0), (u0, 0), joint, [n0, n1, n1, n0])
            if caps:
                c0 = self._xf(np.array([0, 0, 0.0]), base, rot)
                c1 = self._xf(np.array([0, 0, height]), base, rot)
                self.tri(mat, [c1, p(a0, rt, height), p(a1, rt, height)],
                         [(0.5, 0.5), (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0)),
                          (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1))], joint)
                self.tri(mat, [c0, p(a1, radius, 0), p(a0, radius, 0)],
                         [(0.5, 0.5), (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1)),
                          (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0))], joint)

    def sphere(self, mat, center, radius, seg=12, rings=8, uvscale=None, joint=0, squash=(1, 1, 1), noise=0.0,
               seed=0, hemi=False):
        rng = np.random.default_rng(seed)
        jit = {}

        def P(i, j):
            th = math.pi * j / rings * (0.5 if hemi else 1.0)
            ph = 2 * math.pi * (i % seg) / seg
            d = np.array([math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)])
            k = (i % seg, j)
            if noise and k not in jit:
                jit[k] = 1 + noise * (rng.random() - 0.5) * (0 if j in (0, rings) else 1)
            r = radius * (jit.get(k, 1.0))
            return np.asarray(center) + d * r * np.asarray(squash), d

        for j in range(rings):
            for i in range(seg):
                (a, na), (b, nb) = P(i, j), P(i + 1, j)
                (c, nc), (d, nd) = P(i + 1, j + 1), P(i, j + 1)
                uv = lambda ii, jj: (ii / seg * 2, jj / rings)
                self.quad(mat, d, c, b, a, uv(i, j + 1), uv(i + 1, j + 1), uv(i + 1, j), uv(i, j), joint,
                          [nd, nc, nb, na])

    def torus(self, mat, center, R, r, seg=24, sides=8, rot=None, joint=0):
        def P(i, j):
            u = 2 * math.pi * i / seg
            v = 2 * math.pi * j / sides
            n = np.array([math.cos(v) * math.cos(u), math.cos(v) * math.sin(u), math.sin(v)])
            p = np.array([(R + r * math.cos(v)) * math.cos(u), (R + r * math.cos(v)) * math.sin(u), r * math.sin(v)])
            if rot is not None:
                p, n = rot @ p, rot @ n
            return p + np.asarray(center), n

        for i in range(seg):
            for j in range(sides):
                (a, na), (b, nb), (c, nc), (d, nd) = P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)
                self.quad(mat, a, b, c, d, (i / seg * 4, j / sides), ((i + 1) / seg * 4, j / sides),
                          ((i + 1) / seg * 4, (j + 1) / sides), (i / seg * 4, (j + 1) / sides), joint, [na, nb, nc, nd])

    # ------------------------------------------------------------------ OBJ
    def write_obj(self, path, mtl_name, textures):
        lines = ['# generated by showcase meshlib (CC0)', 'mtllib %s' % mtl_name]
        vo = 1
        for k, mat in enumerate(self.order):
            p = self.parts[mat]
            lines.append('o part%d_%s' % (k, mat))
            for v in p['v']:
                lines.append('v %.4f %.4f %.4f' % tuple(v))
            for t in p['uv']:
                lines.append('vt %.5f %.5f' % (t[0], 1 - t[1]))
            for n in p['n']:
                lines.append('vn %.4f %.4f %.4f' % tuple(n))
            lines.append('usemtl %s' % mat)
            for f in p['f']:
                a, b, c = [i + vo for i in f]
                lines.append('f %d/%d/%d %d/%d/%d %d/%d/%d' % (a, a, a, b, b, b, c, c, c))
            vo += len(p['v'])
        open(path, 'w').write('\n'.join(lines) + '\n')
        mtl = []
        for mat in self.order:
            mtl += ['newmtl %s' % mat, 'Kd 1 1 1', 'Ks 0.2 0.2 0.2', 'Ns 32']
            if mat in textures:
                mtl.append('map_Kd %s' % textures[mat])
        open(path.rsplit('/', 1)[0] + '/' + mtl_name, 'w').write('\n'.join(mtl) + '\n')


def rot_z(deg):
    a = math.radians(deg)
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])


def rot_x(deg):
    a = math.radians(deg)
    return np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])


def rot_y(deg):
    a = math.radians(deg)
    return np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])


# ---------------------------------------------------------------------- MD5

def quat_from_euler(rx, ry, rz):
    """Rotation about X, then Y, then Z (degrees) -> (x, y, z, w)."""
    def q(axis, deg):
        a = math.radians(deg) / 2
        s = math.sin(a)
        return np.array([axis[0] * s, axis[1] * s, axis[2] * s, math.cos(a)])

    def mul(a, b):
        ax, ay, az, aw = a
        bx, by, bz, bw = b
        return np.array([aw * bx + ax * bw + ay * bz - az * by,
                         aw * by - ax * bz + ay * bw + az * bx,
                         aw * bz + ax * by - ay * bx + az * bw,
                         aw * bw - ax * bx - ay * by - az * bz])

    return mul(q((0, 0, 1), rz), mul(q((0, 1, 0), ry), q((1, 0, 0), rx)))


def md5_q(q):
    q = np.asarray(q, float)
    q = q / np.linalg.norm(q)
    if q[3] > 0:
        q = -q
    return q[:3]


def write_md5(mesh_path, anim_path, mesh, joints, frames, fps=24, shader_names=None):
    """joints: list of (name, parent_index, pos_xyz) in bind pose (identity orientation).
    frames: list of per-frame lists of (local_offset_xyz, quat_xyzw) per joint (parent-relative).
    Vertices of each part are rigidly bound to part['joint']."""
    out = ['MD5Version 10', 'commandline "showcase meshlib"', '',
           'numJoints %d' % len(joints), 'numMeshes %d' % len(mesh.order), '', 'joints {']
    for name, parent, pos in joints:
        out.append('\t"%s"\t%d ( %.4f %.4f %.4f ) ( 0 0 0 )' % (name, parent, *pos))
    out.append('}')
    for mat in mesh.order:
        p = mesh.parts[mat]
        out += ['', 'mesh {', '\tshader "%s"' % ((shader_names or {}).get(mat, mat)), '',
                '\tnumverts %d' % len(p['v'])]
        for i, t in enumerate(p['uv']):
            out.append('\tvert %d ( %.5f %.5f ) %d 1' % (i, t[0], t[1], i))
        out.append('')
        out.append('\tnumtris %d' % len(p['f']))
        for i, (a, b, c) in enumerate(p['f']):
            out.append('\ttri %d %d %d %d' % (i, a, c, b))
        out.append('')
        out.append('\tnumweights %d' % len(p['v']))
        for i, (v, j) in enumerate(zip(p['v'], p['joint'])):
            lp = v - np.asarray(joints[j][2])
            out.append('\tweight %d %d 1.0 ( %.4f %.4f %.4f )' % (i, j, *lp))
        out.append('}')
    open(mesh_path, 'w').write('\n'.join(out) + '\n')

    allv = np.concatenate([np.array(mesh.parts[m]['v']) for m in mesh.order])
    lo, hi = allv.min(0) - 8, allv.max(0) + 8
    a = ['MD5Version 10', 'commandline "showcase meshlib"', '',
         'numFrames %d' % len(frames), 'numJoints %d' % len(joints), 'frameRate %d' % fps,
         'numAnimatedComponents %d' % (6 * len(joints)), '', 'hierarchy {']
    for i, (name, parent, pos) in enumerate(joints):
        a.append('\t"%s"\t%d 63 %d' % (name, parent, 6 * i))
    a += ['}', '', 'bounds {']
    for _ in frames:
        a.append('\t( %.3f %.3f %.3f ) ( %.3f %.3f %.3f )' % (*lo, *hi))
    a += ['}', '', 'baseframe {']
    for i, (name, parent, pos) in enumerate(joints):
        off = np.asarray(pos) - (np.asarray(joints[parent][2]) if parent >= 0 else 0)
        a.append('\t( %.4f %.4f %.4f ) ( 0 0 0 )' % tuple(off))
    a.append('}')
    for fi, fr in enumerate(frames):
        a += ['', 'frame %d {' % fi]
        for off, q in fr:
            qx, qy, qz = md5_q(q)
            a.append('\t%.5f %.5f %.5f %.6f %.6f %.6f' % (off[0], off[1], off[2], qx, qy, qz))
        a.append('}')
    open(anim_path, 'w').write('\n'.join(a) + '\n')


# ---------------------------------------------------------------------- MD2

MD2_NORMALS = None


def _md2_normals():
    global MD2_NORMALS
    if MD2_NORMALS is None:
        # Approximate the 162-entry anorms table with a Fibonacci sphere.
        pts = []
        n = 162
        for i in range(n):
            z = 1 - 2 * (i + 0.5) / n
            r = math.sqrt(1 - z * z)
            phi = i * math.pi * (3 - math.sqrt(5))
            pts.append((r * math.cos(phi), r * math.sin(phi), z))
        MD2_NORMALS = np.array(pts)
    return MD2_NORMALS


def write_md2(path, frames_verts, tris, uvs, skin_w, skin_h, skin_name, normals=None):
    """frames_verts: list of (N,3) arrays; tris: list of (a,b,c) vertex indices; uvs: per-tri-corner
    list of ((u,v),(u,v),(u,v)) in 0..1."""
    nv = len(frames_verts[0])
    st = []
    st_idx = {}
    tri_st = []
    for tuv in uvs:
        ids = []
        for (u, v) in tuv:
            key = (int(u * skin_w), int(v * skin_h))
            if key not in st_idx:
                st_idx[key] = len(st)
                st.append(key)
            ids.append(st_idx[key])
        tri_st.append(ids)
    # Doomsday renders MD2 from the GL command list only: one 3-vertex strip per triangle,
    # emitted in both windings so culling convention does not matter.
    glc = bytearray()
    for (a, b, c), tuv in zip(tris, uvs):
        for order in ((0, 1, 2), (0, 2, 1)):
            glc += struct.pack('<i', 3)
            for k in order:
                idx = (a, b, c)[k]
                u, v = tuv[k]
                glc += struct.pack('<ffi', u, v, idx)
    glc += struct.pack('<i', 0)
    framesize = 40 + 4 * nv
    hdr_size = 68
    ofs_skins = hdr_size
    ofs_st = ofs_skins + 64
    ofs_tris = ofs_st + 4 * len(st)
    ofs_frames = ofs_tris + 12 * len(tris)
    ofs_glcmds = ofs_frames + framesize * len(frames_verts)
    ofs_end = ofs_glcmds + len(glc)
    out = bytearray()
    out += struct.pack('<4si', b'IDP2', 8)
    out += struct.pack('<iiiiiiiiiiiiiii', skin_w, skin_h, framesize, 1, nv, len(st), len(tris), len(glc) // 4,
                       len(frames_verts), ofs_skins, ofs_st, ofs_tris, ofs_frames, ofs_glcmds, ofs_end)
    out += skin_name.encode().ljust(64, b'\0')
    for s, t in st:
        out += struct.pack('<hh', s, t)
    for (a, b, c), (sa, sb, sc) in zip(tris, tri_st):
        out += struct.pack('<hhhhhh', a, b, c, sa, sb, sc)
    anorm = _md2_normals()
    for fi, fv in enumerate(frames_verts):
        fv = np.asarray(fv, float)
        lo = fv.min(0)
        hi = fv.max(0)
        scale = np.maximum((hi - lo) / 255.0, 1e-6)
        out += struct.pack('<3f3f16s', *scale, *lo, ('frame%d' % fi).encode().ljust(16, b'\0'))
        if normals is None:
            vn = np.zeros_like(fv)
            for a, b, c in tris:
                n = np.cross(fv[b] - fv[a], fv[c] - fv[a])
                vn[[a, b, c]] += n
            vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-9)
        else:
            vn = normals
        q = np.clip(np.round((fv - lo) / scale), 0, 255).astype(int)
        for i in range(nv):
            ni = int(np.argmax(anorm @ vn[i]))
            out += struct.pack('<BBBB', q[i, 0], q[i, 1], q[i, 2], ni)
    out += glc
    open(path, 'wb').write(out)
