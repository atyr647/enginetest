"""Tiny brush-geometry kit that writes Valve-220 Quake .map files from convex hulls."""
import itertools
import math
import numpy as np

EPS = 0.05


def _plane(a, b, c):
    n = np.cross(b - a, c - a)
    l = np.linalg.norm(n)
    if l < 1e-9:
        return None
    n = n / l
    return n, float(np.dot(n, a))


class Brush:
    def __init__(self, faces):
        self.faces = faces  # list of (normal, dist, verts[list of np arrays], texinfo)


def hull(points, tex, scale=1.0):
    """Convex brush from a point cloud. `tex` is a name or a callable(normal)->(name, scale)."""
    pts = [np.array(p, dtype=float) for p in points]
    uniq = []
    for p in pts:
        if not any(np.linalg.norm(p - q) < 1e-6 for q in uniq):
            uniq.append(p)
    pts = uniq
    centroid = sum(pts) / len(pts)
    planes = []
    for a, b, c in itertools.combinations(pts, 3):
        pl = _plane(a, b, c)
        if pl is None:
            continue
        n, d = pl
        if np.dot(n, centroid) - d > 0:
            n, d = -n, -d
        side = [np.dot(n, p) - d for p in pts]
        if max(side) > EPS:
            continue
        if any(np.dot(n, m) > 1 - 1e-7 and abs(d - dm) < EPS for m, dm in planes):
            continue
        planes.append((n, d))
    faces = []
    for n, d in planes:
        on = [p for p in pts if abs(np.dot(n, p) - d) <= EPS]
        if len(on) < 3:
            continue
        if callable(tex):
            tname, tscale = tex(n)
        elif isinstance(tex, tuple):
            tname, tscale = tex
        else:
            tname, tscale = tex, scale
        faces.append((n, d, on, (tname, tscale)))
    if len(faces) < 4:
        raise ValueError("degenerate brush %r" % (points,))
    return Brush(faces)


def box(x0, y0, z0, x1, y1, z1, tex, scale=1.0):
    xa, xb = sorted((x0, x1))
    ya, yb = sorted((y0, y1))
    za, zb = sorted((z0, z1))
    pts = [(x, y, z) for x in (xa, xb) for y in (ya, yb) for z in (za, zb)]
    return hull(pts, tex, scale)


def prism(poly, z0, z1, tex, scale=1.0):
    pts = [(x, y, z0) for x, y in poly] + [(x, y, z1) for x, y in poly]
    return hull(pts, tex, scale)


def ngon(cx, cy, r, n, rot=0.0):
    return [(cx + r * math.cos(rot + 2 * math.pi * i / n), cy + r * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]


def ring_segments(cx, cy, r0, r1, n, z0, z1, tex, scale=1.0, rot=0.0):
    out = []
    for i in range(n):
        a0 = rot + 2 * math.pi * i / n
        a1 = rot + 2 * math.pi * (i + 1) / n
        pts = []
        for a in (a0, a1):
            for r in (r0, r1):
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        out.append(prism(pts, z0, z1, tex, scale))
    return out


def beam(p0, p1, w, tex, scale=1.0):
    """Square-section beam from p0 to p1."""
    p0 = np.array(p0, float)
    p1 = np.array(p1, float)
    d = p1 - p0
    d /= np.linalg.norm(d)
    up = np.array([0, 0, 1.0]) if abs(d[2]) < 0.9 else np.array([1.0, 0, 0])
    a = np.cross(d, up)
    a /= np.linalg.norm(a)
    b = np.cross(a, d)
    h = w / 2
    pts = []
    for p in (p0, p1):
        for sa in (-h, h):
            for sb in (-h, h):
                pts.append(p + a * sa + b * sb)
    return hull(pts, tex, scale)


def tex_axes(n):
    n = np.asarray(n)
    if abs(n[2]) > 0.7:
        u = np.array([1.0, 0, 0])
        v = np.array([0, -1.0, 0])
        if abs(n[2]) < 0.999:  # sloped: align v down the slope
            h = np.array([n[0], n[1], 0.0])
            h /= np.linalg.norm(h)
            u = np.array([-h[1], h[0], 0.0])
            v = np.cross(n, u)
            if v[2] > 0:
                v = -v
        return u, v
    h = np.array([n[0], n[1], 0.0])
    if np.linalg.norm(h) < 1e-6:
        h = np.array([1.0, 0, 0])
    h /= np.linalg.norm(h)
    u = np.array([-h[1], h[0], 0.0])
    v = np.cross(n, u)
    if v[2] > 0:
        v = -v
    v /= np.linalg.norm(v)
    return u, v


def fmt(x):
    s = "%.4f" % x
    s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def brush_text(b):
    lines = ["{"]
    for n, d, verts, (tname, tscale) in b.faces:
        # pick three well-separated verts on the face, ordered so (p2-p0)x(p1-p0) == outward n
        p0 = verts[0]
        best = None
        for i, j in itertools.combinations(range(1, len(verts)), 2):
            c = np.cross(verts[i] - p0, verts[j] - p0)
            area = np.linalg.norm(c)
            if best is None or area > best[0]:
                best = (area, i, j, c)
        _, i, j, c = best
        p1, p2 = verts[i], verts[j]
        if np.dot(np.cross(p2 - p0, p1 - p0), n) < 0:
            p1, p2 = p2, p1
        u, v = tex_axes(n)
        mode = None
        if isinstance(tscale, dict):
            mode = tscale.get("mode")
            tscale = tscale.get("scale", 1.0)
        if isinstance(tscale, (tuple, list)):
            su, sv = tscale
        else:
            su = sv = tscale
        ou = ov = 0.0
        if mode in ("align", "fit"):
            us = [np.dot(p, u) for p in verts]
            vs = [np.dot(p, v) for p in verts]
            if mode == "fit":
                su = max(1e-3, (max(us) - min(us)) / 128.0)
                sv = max(1e-3, (max(vs) - min(vs)) / 128.0)
            ou = (-min(us) / su) % 128.0
            ov = (-min(vs) / sv) % 128.0
        pt = lambda p: "( %s %s %s )" % (fmt(p[0]), fmt(p[1]), fmt(p[2]))
        lines.append("%s %s %s %s [ %s %s %s %s ] [ %s %s %s %s ] 0 %s %s" % (
            pt(p0), pt(p1), pt(p2), tname,
            fmt(u[0]), fmt(u[1]), fmt(u[2]), fmt(ou), fmt(v[0]), fmt(v[1]), fmt(v[2]), fmt(ov), fmt(su), fmt(sv)))
    lines.append("}")
    return "\n".join(lines)


class MapWriter:
    def __init__(self):
        self.world = []
        self.worldkeys = {}
        self.entities = []  # (keys, brushes)

    def add(self, *brushes):
        for b in brushes:
            if isinstance(b, (list, tuple)):
                self.world.extend(b)
            else:
                self.world.append(b)

    def ent(self, classname, brushes=None, **keys):
        k = {"classname": classname}
        for key, val in keys.items():
            if isinstance(val, (tuple, list)):
                val = " ".join(fmt(float(x)) for x in val)
            k[key] = str(val)
        bl = []
        if brushes:
            for b in brushes:
                if isinstance(b, (list, tuple)):
                    bl.extend(b)
                else:
                    bl.append(b)
        self.entities.append((k, bl))

    def text(self):
        out = ["// generated by tools/gen_map.py - do not edit by hand", "{"]
        wk = {"classname": "worldspawn", "mapversion": "220"}
        wk.update(self.worldkeys)
        for k, v in wk.items():
            out.append('"%s" "%s"' % (k, v))
        for b in self.world:
            out.append(brush_text(b))
        out.append("}")
        for keys, brushes in self.entities:
            out.append("{")
            for k, v in keys.items():
                out.append('"%s" "%s"' % (k, v))
            for b in brushes:
                out.append(brush_text(b))
            out.append("}")
        return "\n".join(out) + "\n"
