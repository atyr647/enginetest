"""Minimal Inter-Quake Model (IQM v2) writer.

Supports positions, texcoords, normals, tangents, blend indexes/weights, colours,
multiple meshes (one material each), a joint hierarchy, animated poses, named
animations and per-frame bounds - everything FTE's IQM loader understands.

Conventions: Quake axes (x forward, y left, z up), quaternions are (x, y, z, w).
Triangles are written in the order given; FTE treats IQM like Quake models
(clockwise front faces when seen from outside), use Model.tri(a, b, c) with
counter-clockwise outward order and the writer flips them.
"""
import math
import struct
import numpy as np

IQM_MAGIC = b"INTERQUAKEMODEL\0"
IQM_VERSION = 2
POSITION, TEXCOORD, NORMAL, TANGENT, BLENDINDEXES, BLENDWEIGHTS, COLOR = range(7)
UBYTE, FLOAT = 1, 7
IQM_LOOP = 1
FLIP_WINDING = True  # FTE culls IQM like other Quake models; set False if models render inside-out


# ------------------------------------------------------------------ quaternion helpers
def quat_axis(axis, angle):
    axis = np.asarray(axis, float)
    axis = axis / np.linalg.norm(axis)
    s = math.sin(angle / 2)
    return np.array([axis[0] * s, axis[1] * s, axis[2] * s, math.cos(angle / 2)])


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    ])


def quat_rotate(q, v):
    qv = np.array([v[0], v[1], v[2], 0.0])
    qc = np.array([-q[0], -q[1], -q[2], q[3]])
    r = quat_mul(quat_mul(q, qv), qc)
    return r[:3]


QID = np.array([0.0, 0.0, 0.0, 1.0])


class Joint:
    def __init__(self, name, parent, pos, rot=QID, scale=(1, 1, 1)):
        self.name = name
        self.parent = parent
        self.pos = np.asarray(pos, float)   # local translation relative to parent
        self.rot = np.asarray(rot, float)
        self.scale = np.asarray(scale, float)


class Model:
    def __init__(self):
        self.pos = []
        self.uv = []
        self.nrm = []
        self.col = []
        self.bidx = []
        self.bw = []
        self.meshes = []   # [name, material, first_vert, nverts, first_tri, ntris]
        self.tris = []
        self.joints = []
        self.anims = []    # (name, frames[list of list of (t, q, s) per joint], fps, loop)
        self.cur = None

    # ---- building
    def mesh(self, name, material):
        self.cur = [name, material, len(self.pos), 0, len(self.tris), 0]
        self.meshes.append(self.cur)

    def vert(self, p, uv, n, joint=0, weights=None, col=(1, 1, 1, 1)):
        self.pos.append(np.asarray(p, float))
        self.uv.append(np.asarray(uv, float))
        n = np.asarray(n, float)
        ln = np.linalg.norm(n)
        self.nrm.append(n / ln if ln > 1e-9 else np.array([0, 0, 1.0]))
        self.col.append(col)
        if weights is None:
            weights = [(joint, 1.0)]
        weights = [(j, w) for j, w in weights if w > 1e-5] or [(weights[0][0], 1.0)]
        merged = {}
        for j, w in weights:
            merged[j] = merged.get(j, 0.0) + w
        weights = sorted(merged.items(), key=lambda w: -w[1])[:4]
        tot = sum(w for _, w in weights) or 1.0
        idx = [j for j, _ in weights] + [0] * (4 - len(weights))
        wts = [w / tot for _, w in weights] + [0.0] * (4 - len(weights))
        # quantise to bytes summing to 255
        q = [int(round(w * 255)) for w in wts]
        q[0] += 255 - sum(q)
        self.bidx.append(idx)
        self.bw.append(q)
        self.cur[3] += 1
        return len(self.pos) - 1

    def tri(self, a, b, c):
        """Counter-clockwise (outward facing, right-handed) triangle."""
        self.tris.append((a, c, b) if FLIP_WINDING else (a, b, c))
        self.cur[5] += 1

    def quad(self, a, b, c, d):
        self.tri(a, b, c)
        self.tri(a, c, d)

    def joint(self, name, parent, pos, rot=QID, scale=(1, 1, 1)):
        self.joints.append(Joint(name, parent, pos, rot, scale))
        return len(self.joints) - 1

    def joint_world(self):
        """World-space (rot, pos) of every joint in the bind pose."""
        out = []
        for j in self.joints:
            if j.parent < 0:
                out.append((j.rot, j.pos))
            else:
                pr, pp = out[j.parent]
                out.append((quat_mul(pr, j.rot), pp + quat_rotate(pr, j.pos)))
        return out

    def anim(self, name, frames, fps=20.0, loop=True):
        """frames: list (per frame) of list (per joint) of (translate, quat, scale) LOCAL transforms."""
        self.anims.append((name, frames, fps, loop))

    def bind_frame(self):
        return [(j.pos.copy(), j.rot.copy(), j.scale.copy()) for j in self.joints]

    # ---- output
    def tangents(self):
        pos = np.array(self.pos)
        uv = np.array(self.uv)
        nrm = np.array(self.nrm)
        tan = np.zeros_like(pos)
        bit = np.zeros_like(pos)
        for a, b, c in self.tris:
            e1, e2 = pos[b] - pos[a], pos[c] - pos[a]
            d1, d2 = uv[b] - uv[a], uv[c] - uv[a]
            r = d1[0] * d2[1] - d2[0] * d1[1]
            if abs(r) < 1e-12:
                continue
            r = 1.0 / r
            t = (e1 * d2[1] - e2 * d1[1]) * r
            bt = (e2 * d1[0] - e1 * d2[0]) * r
            for v in (a, b, c):
                tan[v] += t
                bit[v] += bt
        out = np.zeros((len(pos), 4))
        for i in range(len(pos)):
            n = nrm[i]
            t = tan[i] - n * np.dot(n, tan[i])
            l = np.linalg.norm(t)
            if l < 1e-9:
                t = np.cross(n, [0, 0, 1.0]) if abs(n[2]) < 0.9 else np.cross(n, [1.0, 0, 0])
                l = np.linalg.norm(t)
            t /= l
            w = -1.0 if np.dot(np.cross(n, t), bit[i]) < 0 else 1.0
            out[i] = (t[0], t[1], t[2], w)
        return out

    def write(self, path, comment="procedural showcase model"):
        text = bytearray(b"\0")
        names = {}

        def s(x):
            if x not in names:
                names[x] = len(text)
                text.extend(x.encode() + b"\0")
            return names[x]

        nv = len(self.pos)
        pos = np.array(self.pos, np.float32)
        uv = np.array(self.uv, np.float32)
        nrm = np.array(self.nrm, np.float32)
        tan = self.tangents().astype(np.float32)
        col = (np.clip(np.array(self.col, float), 0, 1) * 255 + 0.5).astype(np.uint8)
        if not self.joints:
            self.joint("root", -1, (0, 0, 0))
        bidx = np.array(self.bidx, np.uint8)
        bw = np.array(self.bw, np.uint8)

        meshes = b"".join(struct.pack("<6I", s(m[0]), s(m[1]), m[2], m[3], m[4], m[5]) for m in self.meshes)
        tris = np.array(self.tris, np.uint32).tobytes()
        joints = b"".join(struct.pack("<Ii10f", s(j.name), j.parent, *j.pos, *j.rot, *j.scale) for j in self.joints)

        # ---- animation: poses + frame data
        allframes = []
        anims = []
        for name, frames, fps, loop in self.anims:
            anims.append(struct.pack("<3IfI", s(name), len(allframes), len(frames), fps, IQM_LOOP if loop else 0))
            for f in frames:
                # keep quaternion hemisphere consistent with the bind pose
                fixed = []
                for ji, (t, q, sc) in enumerate(f):
                    q = np.asarray(q, float)
                    q = q / np.linalg.norm(q)
                    if np.dot(q, self.joints[ji].rot) < 0:
                        q = -q
                    fixed.append(np.concatenate([np.asarray(t, float), q, np.asarray(sc, float)]))
                allframes.append(fixed)
        poses = b""
        framedata = b""
        nchan = 0
        if allframes:
            arr = np.array(allframes)  # frames x joints x 10
            nf, nj, _ = arr.shape
            offs = arr.min(0)
            rng = arr.max(0) - offs
            masks = rng > 1e-6
            scales = np.where(masks, rng / 65535.0, 0.0)
            pb = []
            for ji in range(nj):
                mask = 0
                for c in range(10):
                    if masks[ji, c]:
                        mask |= 1 << c
                pb.append(struct.pack("<iI20f", self.joints[ji].parent, mask, *offs[ji], *scales[ji]))
            poses = b"".join(pb)
            fd = []
            for fi in range(nf):
                for ji in range(nj):
                    for c in range(10):
                        if masks[ji, c]:
                            fd.append(int(round((arr[fi, ji, c] - offs[ji, c]) / scales[ji, c])))
            nchan = int(masks.sum())
            framedata = np.clip(np.array(fd, np.int64), 0, 65535).astype(np.uint16).tobytes()

        # bounds per frame (from bind pose, padded)
        mn, mx = pos.min(0), pos.max(0)
        pad = 0.1 * (mx - mn) + 4
        mn, mx = mn - pad, mx + pad
        xy = float(np.sqrt((pos[:, :2] ** 2).sum(1)).max())
        rad = float(np.sqrt((pos ** 2).sum(1)).max())
        nframes = len(allframes)
        bounds = b"".join(struct.pack("<8f", *mn, *mx, xy * 1.1, rad * 1.1) for _ in range(nframes))

        s(comment)
        arrays = [
            (POSITION, FLOAT, 3, pos.tobytes()),
            (TEXCOORD, FLOAT, 2, uv.tobytes()),
            (NORMAL, FLOAT, 3, nrm.tobytes()),
            (TANGENT, FLOAT, 4, tan.tobytes()),
            (BLENDINDEXES, UBYTE, 4, bidx.tobytes()),
            (BLENDWEIGHTS, UBYTE, 4, bw.tobytes()),
            (COLOR, UBYTE, 4, col.tobytes()),
        ]
        comment_b = comment.encode() + b"\0"

        def align(n):
            return (n + 3) & ~3

        hdr_size = 16 + 27 * 4
        ofs = hdr_size
        ofs_text = ofs
        ofs = align(ofs + len(text))
        ofs_meshes = ofs
        ofs = align(ofs + len(meshes))
        ofs_va = ofs
        ofs = align(ofs + 20 * len(arrays))
        va_offsets = []
        for _, _, _, data in arrays:
            va_offsets.append(ofs)
            ofs = align(ofs + len(data))
        ofs_tris = ofs
        ofs = align(ofs + len(tris))
        ofs_joints = ofs
        ofs = align(ofs + len(joints))
        ofs_poses = ofs
        ofs = align(ofs + len(poses))
        ofs_anims = ofs
        ofs = align(ofs + sum(len(a) for a in anims))
        ofs_frames = ofs
        ofs = align(ofs + len(framedata))
        ofs_bounds = ofs
        ofs = align(ofs + len(bounds))
        ofs_comment = ofs
        ofs = ofs + len(comment_b)
        filesize = ofs

        hdr = IQM_MAGIC + struct.pack(
            "<27I", IQM_VERSION, filesize, 0,
            len(text), ofs_text,
            len(self.meshes), ofs_meshes,
            len(arrays), nv, ofs_va,
            len(self.tris), ofs_tris, 0,
            len(self.joints), ofs_joints,
            len(self.joints) if allframes else 0, ofs_poses if allframes else 0,
            len(anims), ofs_anims if anims else 0,
            nframes, nchan, ofs_frames if allframes else 0, ofs_bounds if allframes else 0,
            len(comment_b), ofs_comment,
            0, 0)
        out = bytearray(filesize)

        def put(o, b):
            out[o:o + len(b)] = b

        put(0, hdr)
        put(ofs_text, bytes(text))
        put(ofs_meshes, meshes)
        va = b"".join(struct.pack("<5I", t, 0, f, n, o) for (t, f, n, _), o in zip(arrays, va_offsets))
        put(ofs_va, va)
        for (_, _, _, data), o in zip(arrays, va_offsets):
            put(o, data)
        put(ofs_tris, tris)
        put(ofs_joints, joints)
        put(ofs_poses, poses)
        put(ofs_anims, b"".join(anims))
        put(ofs_frames, framedata)
        put(ofs_bounds, bounds)
        put(ofs_comment, comment_b)
        with open(path, "wb") as f:
            f.write(bytes(out))
        return dict(verts=nv, tris=len(self.tris), joints=len(self.joints), frames=nframes)
