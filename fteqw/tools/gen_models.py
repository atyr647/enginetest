#!/usr/bin/env python3
"""Procedural IQM props for the FTE showcase (all original work).

Writes <gamedir>/models/{barrel,banner,tree,armillary,figure,lantern}.iqm plus their
material textures (albedo, _norm with height in alpha, _gloss, optional _luma).
Animated models: figure (idle breathing / weight shift / head turns), banner (skeletal
cloth wave), tree (wind sway), armillary (rotating rings).
"""
import argparse
import math
import os
import numpy as np
from PIL import Image
import proc as P
import iqm
from iqm import quat_axis, quat_mul, QID

TAU = 2 * math.pi
OUT = "."


# ------------------------------------------------------------------ textures
def write_mat(name, alb, h, gloss, strength, luma=None, alpha=None, spec=None):
    d = os.path.join(OUT, "models")
    os.makedirs(d, exist_ok=True)
    h = (h - h.min()) / max(1e-6, h.max() - h.min())
    if alpha is None:
        P.save_rgb(os.path.join(d, name + ".png"), alb)
    else:
        P.save_rgba(os.path.join(d, name + ".png"), alb, alpha)
    nrm = P.normal_from_height(h, strength)
    P.save_rgba(os.path.join(d, name + "_norm.png"), nrm * 0.5 + 0.5, h)
    if spec is None:
        spec = np.dstack([gloss * 0.3] * 3)
    P.save_rgba(os.path.join(d, name + "_gloss.png"), spec, gloss)
    if luma is not None:
        P.save_rgb(os.path.join(d, name + "_luma.png"), luma)


def wood(size, seed, stretch=18, dark=(0.17, 0.10, 0.05), light=(0.42, 0.28, 0.15)):
    n = P.fbm(size, 4, 6, seed)
    yy, xx = np.mgrid[0:size, 0:size] / size
    rings = np.sin((xx * stretch + n * 5.0) * TAU) * 0.5 + 0.5
    fibre = P.value_noise(size, 128, seed + 3)
    fibre = P.blur(np.repeat(fibre[:1, :], size, 0) * 0.6 + fibre * 0.4, 1)
    alb = P.lerp(np.array(dark), np.array(light), rings * 0.55 + fibre * 0.45)
    return alb, rings, fibre


def tex_barrel():
    S = 512
    alb, rings, fibre = wood(S, 31, 22)
    xx = np.mgrid[0:S, 0:S][1] / S
    nst = 6
    sx = (xx * nst) % 1.0
    gap = P.smoothstep(0.0, 0.03, np.minimum(sx, 1 - sx))
    r = P.rng(5)
    shade = r.uniform(0.75, 1.2, nst)[np.floor(xx * nst).astype(int) % nst]
    grime = P.fbm(S, 4, 5, 77)
    alb = alb * shade[..., None] * (0.3 + 0.7 * gap[..., None]) * (0.75 + 0.35 * grime[..., None])
    h = gap * (0.75 + 0.15 * rings + 0.1 * fibre)
    write_mat("barrel_wood", alb, h, 0.15 + 0.25 * gap * rings, 5.0)
    n = P.fbm(256, 8, 6, 12)
    rust = P.smoothstep(0.45, 0.75, P.fbm(256, 4, 6, 13))
    hammer = P.voronoi(256, 14, 14)[0]
    alb = P.lerp(np.array([0.10, 0.10, 0.11]), np.array([0.26, 0.25, 0.24]), n)
    alb = P.lerp(alb, np.array([0.40, 0.19, 0.08]), rust)
    gloss = 0.85 * (1 - rust) + 0.1
    spec = P.lerp(np.array([0.75, 0.75, 0.78]), np.array([0.08, 0.06, 0.05]), rust)
    write_mat("iron_band", alb, 0.6 + 0.3 * hammer - 0.2 * rust, gloss, 3.0, spec=spec)


def tex_banner():
    W, H = 256, 640
    yy, xx = np.mgrid[0:H, 0:W]
    u = xx / W
    v = yy / H
    weave = (np.sin(xx * math.pi * 0.9) * np.sin(yy * math.pi * 0.9)) * 0.5 + 0.5
    n = P.fbm(H, 4, 5, 90)[:, :W]
    field = np.array([0.42, 0.04, 0.05])
    gold = np.array([0.92, 0.68, 0.22])
    col = np.ones((H, W, 3)) * field
    border = (np.minimum(u, 1 - u) < 0.07) | (v < 0.04)
    col[border] = gold
    inner = (np.abs(np.minimum(u, 1 - u) - 0.095) < 0.008)
    col[inner & (v > 0.06)] = gold * 0.9
    # emblem: sun disc with rays above a chevron
    cx, cy = 0.5, 0.33
    du = (u - cx)
    dv = (v - cy) * H / W
    rr = np.sqrt(du * du + dv * dv)
    ang = np.arctan2(dv, du)
    rays = (rr < 0.30) & (np.cos(ang * 12) > 0.55) & (rr > 0.18)
    disc = rr < 0.16
    ring = np.abs(rr - 0.16) < 0.012
    col[rays | disc] = gold
    col[ring] = gold * 0.6
    face = (rr < 0.09)
    col[face] = gold * 1.05
    chev = np.abs(np.abs(u - 0.5) * 0.9 - (v - 0.58)) < 0.045
    col[chev & (v > 0.5) & (v < 0.92)] = gold
    shade = (0.82 + 0.22 * weave[..., None]) * (0.85 + 0.2 * n[..., None])
    alb = col * shade
    isgold = (np.abs(col - gold).sum(-1) < 0.3) | (np.abs(col - gold * 0.6).sum(-1) < 0.3)
    h = 0.4 + 0.3 * weave + 0.3 * isgold
    gloss = np.where(isgold, 0.55, 0.12)
    spec = np.where(isgold[..., None], gold * 0.6, 0.06)
    d = os.path.join(OUT, "models")
    os.makedirs(d, exist_ok=True)
    hh = (h - h.min()) / (h.max() - h.min())
    P.save_rgb(os.path.join(d, "banner_cloth.png"), alb)
    P.save_rgba(os.path.join(d, "banner_cloth_norm.png"), P.normal_from_height(hh, 2.0) * 0.5 + 0.5, hh)
    P.save_rgba(os.path.join(d, "banner_cloth_gloss.png"), spec * np.ones((H, W, 3)), gloss)


def tex_tree():
    S = 512
    yy, xx = np.mgrid[0:S, 0:S] / S
    n = P.fbm(S, 4, 6, 41)
    ridges = P.ridged(S, 8, 5, 42)
    stretch = np.abs(np.sin((xx * 10 + n * 1.5) * math.pi))
    furrow = P.smoothstep(0.0, 0.5, stretch)
    alb = P.lerp(np.array([0.10, 0.08, 0.06]), np.array([0.36, 0.30, 0.24]), furrow * 0.7 + ridges * 0.3)
    moss = P.smoothstep(0.6, 0.8, P.fbm(S, 4, 5, 43)) * (1 - furrow)
    alb = P.lerp(alb, np.array([0.22, 0.30, 0.10]), moss * 0.6)
    write_mat("tree_bark", alb, furrow * 0.7 + ridges * 0.3, 0.1 + 0.1 * furrow, 8.0)
    # leaf atlas (RGBA, alpha-tested)
    L = 512
    img = np.zeros((L, L, 3))
    a = np.zeros((L, L))
    hgt = np.zeros((L, L))
    r = P.rng(44)
    yy, xx = np.mgrid[0:L, 0:L].astype(float)
    for i in range(260):
        cx, cy = r.uniform(30, L - 30, 2)
        dist = math.hypot(cx - L / 2, cy - L / 2) / (L / 2)
        if dist > 0.95 and r.random() < 0.8:
            continue
        ang = r.uniform(0, TAU)
        ln = r.uniform(26, 46) * (1.15 - 0.4 * dist)
        wd = ln * r.uniform(0.38, 0.5)
        dx, dy = xx - cx, yy - cy
        lx = dx * math.cos(ang) + dy * math.sin(ang)
        ly = -dx * math.sin(ang) + dy * math.cos(ang)
        t = lx / ln
        shape = (t > -0.5) & (t < 0.5)
        half = wd * 0.5 * np.sqrt(np.clip(1 - (2 * t) ** 2, 0, 1)) * (1 - 0.25 * (t + 0.5))
        m = shape & (np.abs(ly) < half)
        vein = np.exp(-(ly / 1.4) ** 2) * 0.25
        base = np.array([0.10, 0.20, 0.04]) * r.uniform(0.7, 1.3) + np.array([0.08, 0.06, 0.0]) * r.random()
        if r.random() < 0.15:
            base = np.array([0.40, 0.28, 0.06])  # a few autumn leaves
        shade = 0.75 + 0.5 * (lx / ln + 0.5) * 0.5 + (1 - dist) * 0.25
        c = base[None, None, :] * (shade + vein)[..., None]
        img = np.where(m[..., None], c, img)
        hgt = np.where(m, 0.5 + 0.5 * np.sqrt(np.clip(1 - (ly / np.maximum(half, 1e-3)) ** 2, 0, 1)) - vein, hgt)
        a = np.where(m, 1.0, a)
    # twigs
    for i in range(10):
        ang = r.uniform(0, TAU)
        for s in np.linspace(0, L * 0.45, 200):
            x = int(L / 2 + math.cos(ang) * s)
            y = int(L / 2 + math.sin(ang) * s)
            if 0 <= x < L - 2 and 0 <= y < L - 2 and a[y, x] < 0.5:
                img[y:y + 2, x:x + 2] = (0.16, 0.11, 0.07)
                a[y:y + 2, x:x + 2] = 1.0
    write_mat("tree_leaves", img, hgt, 0.25 * a, 2.0, alpha=a)


def tex_bronze():
    S = 512
    n = P.fbm(S, 4, 6, 51)
    pat = P.smoothstep(0.5, 0.72, P.fbm(S, 8, 6, 52))
    alb = P.lerp(np.array([0.55, 0.36, 0.16]), np.array([0.18, 0.42, 0.34]), pat) * (0.8 + 0.3 * n[..., None])
    gloss = 0.85 * (1 - pat) + 0.1
    spec = P.lerp(np.array([1.0, 0.72, 0.42]), np.array([0.12, 0.18, 0.15]), pat)
    write_mat("armillary_bronze", alb, 0.6 + 0.2 * n - 0.2 * pat, gloss, 2.0, spec=spec)
    yy, xx = np.mgrid[0:S, 0:S] / S
    lines = (np.abs(((xx * 24) % 1.0) - 0.5) > 0.47) | (np.abs(((yy * 12) % 1.0) - 0.5) > 0.47)
    alb = np.ones((S, S, 3)) * np.array([0.85, 0.62, 0.22]) * (0.8 + 0.3 * n[..., None])
    alb[lines] *= 0.45
    write_mat("armillary_gold", alb, 1.0 - lines * 0.5, np.full((S, S), 0.9), 2.0,
              spec=np.ones((S, S, 3)) * np.array([1.0, 0.8, 0.45]))


def tex_figure():
    S = 512
    yy, xx = np.mgrid[0:S, 0:S]
    weave = (np.sin(xx * math.pi * 0.5) * np.sin(yy * math.pi * 0.5)) * 0.5 + 0.5
    n = P.fbm(S, 4, 6, 61)
    folds = P.fbm(S, 8, 3, 62)
    fold = np.sin((xx / S * 14 + folds * 2.5) * math.pi) * 0.5 + 0.5
    dirt = P.smoothstep(0.75, 1.0, yy / S) * (0.5 + 0.5 * n)
    alb = P.lerp(np.array([0.10, 0.15, 0.20]), np.array([0.22, 0.30, 0.38]), n * 0.5 + fold * 0.5)
    alb = alb * (0.85 + 0.2 * weave[..., None])
    alb = P.lerp(alb, np.array([0.18, 0.14, 0.10]), dirt * 0.6)
    trim = (yy / S > 0.93) & (yy / S < 0.97)
    alb[trim] = np.array([0.60, 0.45, 0.15]) * (0.8 + 0.3 * weave[trim][..., None])
    write_mat("figure_cloth", alb, fold * 0.6 + weave * 0.2 + n * 0.2, 0.12 + 0.05 * weave, 5.0)
    alb = P.lerp(np.array([0.36, 0.17, 0.08]), np.array([0.52, 0.26, 0.12]), n)
    write_mat("figure_cloak", alb * (0.85 + 0.2 * weave[..., None]), fold * 0.7 + weave * 0.3, 0.1 + 0.05 * weave, 5.0)
    S2 = 256
    n2 = P.fbm(S2, 8, 5, 63)
    alb = P.lerp(np.array([0.62, 0.42, 0.32]), np.array([0.80, 0.58, 0.46]), n2)
    write_mat("figure_skin", alb, n2 * 0.3, 0.25 + 0.1 * n2, 1.0)
    alb = P.lerp(np.array([0.16, 0.09, 0.05]), np.array([0.32, 0.20, 0.10]), n2)
    write_mat("figure_leather", alb, n2, 0.3 + 0.3 * n2, 3.0)


def tex_lantern():
    W, H = 256, 256
    yy, xx = np.mgrid[0:H, 0:W] / np.array([H, W])[:, None, None]
    ribs = np.abs(((yy * 7) % 1.0) - 0.5) > 0.46
    seams = np.abs(((xx * 8) % 1.0) - 0.5) > 0.485
    n = P.fbm(256, 8, 5, 71)
    paper = np.ones((H, W, 3)) * np.array([1.0, 0.95, 0.85]) * (0.88 + 0.12 * n[..., None])
    # brighter in the middle band (the candle inside)
    glow = np.exp(-((yy - 0.55) / 0.32) ** 2)
    paper *= (0.65 + 0.35 * glow)[..., None]
    paper[ribs] *= 0.45
    paper[seams] *= 0.7
    # painted motif band
    motif = (np.abs(yy - 0.5) < 0.06) & (np.sin(xx * TAU * 8) > 0.3)
    paper[motif] *= 0.55
    d = os.path.join(OUT, "models")
    P.save_rgb(os.path.join(d, "lantern_paper.png"), paper)
    alb, rings, fibre = wood(128, 72, 6)
    write_mat("lantern_wood", alb, rings * 0.5 + fibre * 0.5, 0.2 * rings, 2.0)


# ------------------------------------------------------------------ geometry kit
def lathe(m, profile, seg, jw, urep=1.0, a0=0.0, a1=TAU, center=(0, 0, 0), vscale=None, flip=False, vofs=0.0):
    """Surface of revolution around +z. profile: [(r, z)] bottom->top."""
    pr = np.array(profile, float)
    cum = np.concatenate([[0], np.cumsum(np.hypot(np.diff(pr[:, 0]), np.diff(pr[:, 1])))])
    vs = cum / (vscale or cum[-1])
    rows = []
    c = np.array(center, float)
    for i, (r, z) in enumerate(pr):
        ia, ib = max(0, i - 1), min(len(pr) - 1, i + 1)
        dr, dz = pr[ib, 0] - pr[ia, 0], pr[ib, 1] - pr[ia, 1]
        nr, nz = dz, -dr
        l = math.hypot(nr, nz) or 1.0
        nr, nz = nr / l, nz / l
        row = []
        for j in range(seg + 1):
            a = a0 + (a1 - a0) * j / seg
            ca, sa = math.cos(a), math.sin(a)
            p = c + np.array([r * ca, r * sa, z])
            nrm = np.array([nr * ca, nr * sa, nz])
            if flip:
                nrm = -nrm
            row.append(m.vert(p, (urep * j / seg, vofs + 1.0 - vs[i]), nrm, weights=jw(p)))
        rows.append(row)
    for i in range(len(pr) - 1):
        for j in range(seg):
            a, b, cc, d = rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]
            if flip:
                m.quad(a, d, cc, b)
            else:
                m.quad(a, b, cc, d)
    return rows


def frames_along(points):
    pts = [np.array(p, float) for p in points]
    T = []
    for i in range(len(pts)):
        a, b = pts[max(0, i - 1)], pts[min(len(pts) - 1, i + 1)]
        t = b - a
        T.append(t / np.linalg.norm(t))
    up = np.array([0, 0, 1.0]) if abs(T[0][2]) < 0.9 else np.array([1.0, 0, 0])
    N = np.cross(up, T[0])
    N /= np.linalg.norm(N)
    out = []
    for t in T:
        N = N - t * np.dot(N, t)
        N /= np.linalg.norm(N)
        B = np.cross(t, N)
        out.append((t, N, B))
    return pts, out


def tube(m, points, radii, seg, jw, urep=1.0, vrep=1.0, closed=False, cap_end=False):
    pts, fr = frames_along(points)
    rows = []
    lens = np.concatenate([[0], np.cumsum([np.linalg.norm(pts[i + 1] - pts[i]) for i in range(len(pts) - 1)])])
    for i, (p, (t, N, B)) in enumerate(zip(pts, fr)):
        row = []
        for j in range(seg + 1):
            a = TAU * j / seg
            d = N * math.cos(a) + B * math.sin(a)
            v = p + d * radii[i]
            row.append(m.vert(v, (urep * j / seg, lens[i] * vrep), d, weights=jw(v)))
        rows.append(row)
    n = len(pts) if closed else len(pts) - 1
    for i in range(n):
        i2 = (i + 1) % len(pts)
        for j in range(seg):
            m.quad(rows[i][j], rows[i][j + 1], rows[i2][j + 1], rows[i2][j])
    if cap_end:
        t = fr[-1][0]
        c = m.vert(pts[-1] + t * radii[-1] * 0.5, (0.5, lens[-1] * vrep), t, weights=jw(pts[-1]))
        for j in range(seg):
            m.tri(rows[-1][j], rows[-1][j + 1], c)
    return rows


def torus(m, R, r, seg, rseg, jw, rot=None, center=(0, 0, 0), urep=4.0):
    pts = [(R * math.cos(TAU * k / seg), R * math.sin(TAU * k / seg), 0) for k in range(seg)]
    if rot is not None:
        pts = [iqm.quat_rotate(rot, p) for p in pts]
    pts = [np.array(p) + np.array(center) for p in pts]
    return tube(m, pts + [pts[0]], [r] * (seg + 1), rseg, jw, urep=1.0, vrep=urep / (TAU * R))


def boxm(m, c, half, jw, axes=None, uvscale=1 / 32.0):
    c = np.array(c, float)
    ax = axes or (np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0]))
    for k in range(3):
        for sgn in (-1, 1):
            n = ax[k] * sgn
            u = ax[(k + 1) % 3] * half[(k + 1) % 3]
            v = ax[(k + 2) % 3] * half[(k + 2) % 3]
            if sgn < 0:
                u = -u
            o = c + n * half[k]
            corners = [o - u - v, o + u - v, o + u + v, o - u + v]
            ids = []
            for p, (s, t) in zip(corners, ((0, 1), (1, 1), (1, 0), (0, 0))):
                ids.append(m.vert(p, (s * 2 * half[(k + 1) % 3] * uvscale, t * 2 * half[(k + 2) % 3] * uvscale), n,
                                  weights=jw(p)))
            m.quad(*ids)


def card(m, c, u, v, jw, uv0=(0, 0), uv1=(1, 1), normal=None):
    """Double-sided quad centred on c spanning +-u, +-v."""
    c, u, v = (np.array(x, float) for x in (c, u, v))
    n = np.cross(u, v)
    n /= np.linalg.norm(n)
    nn = normal if normal is not None else n
    corners = [c - u - v, c + u - v, c + u + v, c - u + v]
    uvs = [(uv0[0], uv1[1]), (uv1[0], uv1[1]), (uv1[0], uv0[1]), (uv0[0], uv0[1])]
    a = [m.vert(p, t, nn, weights=jw(p)) for p, t in zip(corners, uvs)]
    m.quad(*a)
    b = [m.vert(p, t, -np.asarray(nn) if normal is None else nn, weights=jw(p)) for p, t in zip(corners, uvs)]
    m.quad(b[0], b[3], b[2], b[1])


def rigid(j):
    return lambda p: [(j, 1.0)]


def save(m, name):
    path = os.path.join(OUT, "models", name + ".iqm")
    info = m.write(path, comment="FTE showcase procedural model: " + name)
    print("model %-10s %5d verts %5d tris %3d joints %4d frames" % (name, info["verts"], info["tris"], info["joints"], info["frames"]))


def periodic(nframes, fn):
    return [fn(TAU * f / nframes) for f in range(nframes)]


# ------------------------------------------------------------------ models
def model_barrel():
    m = iqm.Model()
    m.joint("root", -1, (0, 0, 0))
    j = rigid(0)
    H = 40.0

    def rad(z):
        return 12.0 + 3.2 * math.sin(math.pi * z / H)
    m.mesh("staves", "models/barrel_wood")
    prof = [(rad(z), z) for z in np.linspace(0, H, 13)]
    lathe(m, prof, 28, j, urep=4.0)
    # inner rim + lids
    lathe(m, [(rad(H) - 1.2, H - 2.5), (rad(H), H)], 28, j, urep=4.0, flip=True)
    lathe(m, [(0.0, H - 2.5), (rad(H) - 1.2, H - 2.5)], 28, j, urep=1.0, flip=True)
    lathe(m, [(rad(0), 0.0), (0.0, 0.0)], 28, j, urep=1.0)
    m.mesh("hoops", "models/iron_band")
    for zc in (3.0, 11.0, 29.0, 37.0):
        prof = []
        for z in np.linspace(zc - 1.4, zc + 1.4, 3):
            prof.append((rad(z) + 0.7, z))
        lathe(m, [(rad(zc - 1.4), zc - 1.4)] + prof + [(rad(zc + 1.4), zc + 1.4)], 28, j, urep=6.0)
    save(m, "barrel")


def model_lantern():
    m = iqm.Model()
    m.joint("root", -1, (0, 0, 0))
    j = rigid(0)
    m.mesh("paper", "models/lantern_paper")
    prof = []
    for k in range(15):
        t = k / 14
        a = math.pi * t
        prof.append((max(2.6, 9.5 * math.sin(a)), -24.0 + 18.0 * t))
    prof[0] = (2.6, -24.0)
    prof[-1] = (2.6, -6.0)
    lathe(m, prof, 16, j, urep=1.0)
    m.mesh("wood", "models/lantern_wood")
    lathe(m, [(0.0, -26.0), (3.4, -26.0), (3.4, -23.0), (2.4, -22.5)], 12, j)
    lathe(m, [(2.4, -7.5), (3.4, -7.0), (3.4, -4.5), (0.0, -4.5)], 12, j)
    torus(m, 1.6, 0.35, 10, 5, j, rot=quat_axis((1, 0, 0), math.pi / 2), center=(0, 0, -2.6))
    # tassel
    tube(m, [(0, 0, -26), (0, 0, -32)], [0.6, 0.9], 6, j, cap_end=True)
    save(m, "lantern")


def model_banner():
    m = iqm.Model()
    root = m.joint("root", -1, (0, 0, 0))
    W, Hh = 60.0, 150.0
    X = 34.0
    cols = [-W / 2, 0.0, W / 2]
    NR = 6
    seg = Hh / NR
    chains = []
    for c, y in enumerate(cols):
        ids = []
        parent = root
        for k in range(NR + 1):
            pos = (X, y, -3.0) if k == 0 else (0, 0, -seg)
            parent = m.joint("c%d_%d" % (c, k), parent, pos)
            ids.append(parent)
        chains.append(ids)

    def cloth_w(p):
        y, z = p[1], p[2]
        fc = np.clip((y + W / 2) / (W / 2), 0, 1.999)
        c0 = int(fc)
        tc = fc - c0
        fr = np.clip((-3.0 - z) / seg, 0, NR - 0.001)
        r0 = int(fr)
        tr = fr - r0
        w = [(chains[c0][r0], (1 - tc) * (1 - tr)), (chains[c0][r0 + 1], (1 - tc) * tr),
             (chains[c0 + 1][r0], tc * (1 - tr)), (chains[c0 + 1][r0 + 1], tc * tr)]
        return [x for x in w if x[1] > 1e-4] or [(chains[c0][r0], 1.0)]

    m.mesh("cloth", "models/banner_cloth")
    NX, NZ = 12, 30
    grid = {}
    for side in (1, -1):
        for i in range(NX + 1):
            for k in range(NZ + 1):
                u = i / NX
                y = -W / 2 + W * u
                # swallowtail: centre of the bottom edge is cut upward
                cut = 26.0 * (1 - abs(2 * u - 1))
                zb = -3.0 - Hh + cut
                z = -3.0 + (zb + 3.0) * k / NZ
                v = (-3.0 - z) / Hh
                p = (X + side * 0.15, y, z)
                grid[(side, i, k)] = m.vert(p, (u if side > 0 else 1 - u, v), (side, 0, 0), weights=cloth_w(p))
        for i in range(NX):
            for k in range(NZ):
                a, b, c, d = grid[(side, i, k + 1)], grid[(side, i + 1, k + 1)], grid[(side, i + 1, k)], grid[(side, i, k)]
                if side > 0:
                    m.quad(a, d, c, b)
                else:
                    m.quad(a, b, c, d)
    m.mesh("pole", "models/iron_band")
    tube(m, [(-2, 0, -3), (X + 4, 0, -3)], [1.4, 1.2], 8, rigid(root), cap_end=True)
    tube(m, [(X - 1, -W / 2 - 4, -1.5), (X - 1, W / 2 + 4, -1.5)], [1.1, 1.1], 8, rigid(root))
    for y in (-W / 2 - 4, W / 2 + 4):
        lathe(m, [(0.0, -3.5), (1.9, -2.5), (1.9, 0.5), (0.0, 1.5)], 8, rigid(root), center=(X - 1, y, -1.5))
    tube(m, [(0, 0, -16), (X * 0.7, 0, -3.5)], [0.9, 0.9], 6, rigid(root))
    lathe(m, [(0.0, -8.0), (5.0, -8.0), (5.0, 8.0), (0.0, 8.0)], 4, rigid(root), center=(0, 0, -6), a0=math.pi / 4,
          a1=math.pi / 4 + TAU)

    # cloth wave: rotation about y (billow out from the wall) + slight twist, phase travelling down/across
    NF = 64

    def pose(ph):
        f = m.bind_frame()
        for c, ids in enumerate(chains):
            for k, jid in enumerate(ids):
                if k == 0:
                    continue
                amp = 0.05 + 0.035 * k
                a = amp * math.sin(ph - k * 0.75 + c * 0.6) + 0.025 * math.sin(2 * ph + c)
                tw = 0.06 * math.sin(ph * 2 - k * 0.9 + c * 1.3)
                q = quat_mul(quat_axis((0, 1, 0), -a - 0.01 * k), quat_axis((1, 0, 0), tw))
                f[jid] = (f[jid][0], q, f[jid][2])
        return f
    m.anim("wave", periodic(NF, pose), fps=16.0)
    save(m, "banner")


def model_tree():
    m = iqm.Model()
    r = P.rng(7)
    root = m.joint("root", -1, (0, 0, 0))
    t1 = m.joint("trunk1", root, (0, 0, 90))
    t2 = m.joint("trunk2", t1, (4, 2, 80))
    world = {root: np.zeros(3), t1: np.array([0, 0, 90.0]), t2: np.array([4, 2, 170.0])}

    def trunk_w(p):
        z = p[2]
        if z < 90:
            return [(root, 1 - z / 90 * 0.6), (t1, z / 90 * 0.6)]
        if z < 170:
            f = (z - 90) / 80
            return [(t1, 1 - f), (t2, f)]
        return [(t2, 1.0)]

    m.mesh("bark", "models/tree_bark")
    tpts = [(0, 0, -6), (0, 0, 10), (1, 0, 60), (2, 1, 110), (4, 2, 170), (5, 3, 220), (4, 4, 250)]
    trad = [18, 13, 10, 8.5, 7, 5, 3]
    tube(m, tpts, trad, 14, trunk_w, urep=2.0, vrep=1 / 96.0)
    # root flares
    for k in range(5):
        a = k * TAU / 5 + 0.3
        d = np.array([math.cos(a), math.sin(a), 0])
        tube(m, [tuple(d * 6 + (0, 0, 22)), tuple(d * 18 + (0, 0, 4)), tuple(d * 30 + (0, 0, -4))], [5, 4, 1.5], 6,
             rigid(root), vrep=1 / 64.0)
    branches = []
    for k in range(8):
        a = k * TAU / 8 * 1.0 + r.uniform(-0.3, 0.3)
        zb = 120 + k * 15 + r.uniform(-8, 8)
        base_j = t1 if zb < 170 else t2
        start = np.array([math.cos(a) * 3, math.sin(a) * 3, zb]) + (np.array([2, 1, 0]) if zb > 120 else 0)
        ln = r.uniform(80, 120) * (1.0 - 0.25 * k / 8)
        d = np.array([math.cos(a), math.sin(a), r.uniform(0.5, 0.9)])
        d /= np.linalg.norm(d)
        end = start + d * ln
        mid = (start + end) / 2 + np.array([0, 0, 10])
        bj = m.joint("branch%d" % k, base_j, mid - world[base_j])
        world[bj] = mid
        pts = [start, start + (mid - start) * 0.5, mid, mid + (end - mid) * 0.5, end]
        jw = (lambda bj_, bb_: (lambda p: [(bb_, 0.5), (bj_, 0.5)] if p[2] < 0 else [(bj_, 1.0)]))(bj, base_j)
        tube(m, pts, [5.5, 4.2, 3.2, 2.2, 1.0], 7, jw, vrep=1 / 64.0)
        branches.append((bj, start, mid, end))
        # twigs
        for t in range(2):
            o = mid + (end - mid) * r.uniform(0.0, 0.6)
            dd = d + r.uniform(-0.8, 0.8, 3) + np.array([0, 0, 0.3])
            dd /= np.linalg.norm(dd)
            tube(m, [o, o + dd * 40], [1.6, 0.5], 5, rigid(bj), vrep=1 / 64.0)
            branches.append((bj, o, o, o + dd * 40))
    m.mesh("leaves", "models/tree_leaves")
    for bj, s, mid, e in branches:
        for c in range(4):
            cpos = mid + (e - mid) * r.uniform(0.3, 1.1) + r.uniform(-16, 16, 3)
            size = r.uniform(26, 40)
            for q in range(3):
                a = r.uniform(0, math.pi)
                tilt = r.uniform(-0.6, 0.6)
                u = np.array([math.cos(a), math.sin(a), 0]) * size
                v = np.array([-math.sin(a) * math.sin(tilt), math.cos(a) * math.sin(tilt), math.cos(tilt)]) * size
                nn = (cpos - np.array([0, 0, 200.0]))
                nn = nn / np.linalg.norm(nn) * 0.6 + np.array([0, 0, 0.8])
                card(m, cpos, u, v, rigid(bj), normal=nn / np.linalg.norm(nn))
    # crown filler around the top of the trunk
    for c in range(12):
        a = r.uniform(0, TAU)
        cpos = np.array([math.cos(a) * r.uniform(10, 50), math.sin(a) * r.uniform(10, 50), r.uniform(220, 280)])
        size = r.uniform(30, 44)
        for q in range(3):
            aa = q * math.pi / 3 + a
            card(m, cpos, np.array([math.cos(aa), math.sin(aa), 0]) * size, np.array([0, 0, size]), rigid(t2),
                 normal=np.array([math.cos(a) * 0.5, math.sin(a) * 0.5, 0.86]))

    NF = 60

    def pose(ph):
        f = m.bind_frame()
        f[t1] = (f[t1][0], quat_mul(quat_axis((1, 0, 0), 0.012 * math.sin(ph)), quat_axis((0, 1, 0), 0.016 * math.sin(ph + 0.7))), f[t1][2])
        f[t2] = (f[t2][0], quat_mul(quat_axis((1, 0, 0), 0.02 * math.sin(ph + 0.4)), quat_axis((0, 1, 0), 0.025 * math.sin(ph + 1.2))), f[t2][2])
        for i, (bj, s, mid, e) in enumerate(branches[::3]):
            ax = np.cross(mid - s if np.linalg.norm(mid - s) > 1 else np.array([1.0, 0, 0]), [0, 0, 1.0])
            if np.linalg.norm(ax) < 1e-6:
                ax = np.array([1.0, 0, 0])
            f[bj] = (f[bj][0], quat_axis(ax, 0.05 * math.sin(2 * ph + i * 1.3) + 0.02 * math.sin(3 * ph + i)), f[bj][2])
        return f
    m.anim("sway", periodic(NF, pose), fps=15.0)
    save(m, "tree")


def model_armillary():
    m = iqm.Model()
    root = m.joint("root", -1, (0, 0, 0))
    tilt = quat_axis((0, 1, 0), math.radians(-28))
    axis_j = m.joint("axis", root, (0, 0, 0), tilt)
    ring_j = m.joint("rings", axis_j, (0, 0, 0))
    ecl_j = m.joint("ecliptic", axis_j, (0, 0, 0))
    jr = rigid(root)
    m.mesh("bronze", "models/armillary_bronze")
    # pedestal: lion-foot base turned stem
    prof = [(0.0, -52), (15, -52), (15, -48), (11, -46), (6, -42), (4.5, -36), (6.5, -33), (4, -30), (3.2, -24)]
    lathe(m, prof, 20, jr, urep=2.0)
    # meridian half-ring support (fixed)
    pts = []
    for k in range(25):
        a = -math.pi / 2 + math.pi * k / 24 - 0.2
        pts.append((44 * math.cos(a), 0, 44 * math.sin(a)))
    pts = [iqm.quat_rotate(tilt, p) for p in pts]
    tube(m, pts, [2.0] * len(pts), 8, jr, vrep=1 / 20.0)
    tube(m, [(0, 0, -24), tuple(iqm.quat_rotate(tilt, (0, 0, -44)))], [3.0, 2.0], 8, jr)
    # horizon ring on three short legs
    torus(m, 50, 1.8, 48, 8, jr, center=(0, 0, -6))
    for k in range(3):
        a = k * TAU / 3 + 0.5
        tube(m, [(0, 0, -26), (math.cos(a) * 49, math.sin(a) * 49, -7)], [1.3, 1.0], 6, jr)
    # rotating rings (equatorial, colures) around the polar axis
    jrg = rigid(ring_j)
    torus(m, 40, 1.4, 48, 8, jrg)
    torus(m, 40, 1.2, 48, 8, jrg, rot=quat_axis((1, 0, 0), math.pi / 2))
    torus(m, 40, 1.2, 48, 8, jrg, rot=quat_axis((0, 1, 0), math.pi / 2))
    for lat in (23.4, -23.4, 66.5, -66.5):
        rr = 40 * math.cos(math.radians(lat))
        torus(m, rr, 0.7, 40, 6, jrg, center=(0, 0, 40 * math.sin(math.radians(lat))))
    # ecliptic band (wider, counter rotating)
    jec = rigid(ecl_j)
    eq = quat_axis((1, 0, 0), math.radians(23.4))
    band = []
    for k in range(49):
        a = TAU * k / 48
        band.append(iqm.quat_rotate(eq, (36 * math.cos(a), 36 * math.sin(a), 0)))
    tube(m, band, [2.4] * len(band), 6, jec, vrep=1 / 10.0)
    # polar axis + globe
    tube(m, [(0, 0, -46), (0, 0, 52)], [1.0, 1.0], 8, rigid(axis_j), cap_end=True)
    m.mesh("gold", "models/armillary_gold")
    sph = [(max(0.01, 9 * math.sin(math.pi * k / 16)), -9 * math.cos(math.pi * k / 16)) for k in range(17)]
    lathe(m, sph, 24, jrg, urep=1.0)
    lathe(m, [(0.0, 50), (3.0, 53), (0.0, 60)], 12, rigid(axis_j))
    lathe(m, [(0.0, -60), (3.0, -53), (0.0, -50)], 12, rigid(axis_j))

    NF = 120

    def pose(ph):
        f = m.bind_frame()
        f[ring_j] = (f[ring_j][0], quat_axis((0, 0, 1), ph), f[ring_j][2])
        f[ecl_j] = (f[ecl_j][0], quat_axis((0, 0, 1), -ph * 2), f[ecl_j][2])
        return f
    # quaternion sampling of a full turn needs enough frames for lerp; 120 frames = 3 deg steps
    m.anim("spin", periodic(NF, pose), fps=6.0)
    save(m, "armillary")


def model_figure():
    m = iqm.Model()
    J = {}
    J["root"] = m.joint("root", -1, (0, 0, 0))
    J["pelvis"] = m.joint("pelvis", J["root"], (0, 0, 31))
    J["spine"] = m.joint("spine", J["pelvis"], (0, 0, 8))
    J["chest"] = m.joint("chest", J["spine"], (0, 0, 7))
    J["neck"] = m.joint("neck", J["chest"], (0, 0, 6))
    J["head"] = m.joint("head", J["neck"], (0.5, 0, 3))
    for side, sgn in (("L", 1), ("R", -1)):
        J["sh" + side] = m.joint("shoulder" + side, J["chest"], (0, sgn * 9.5, 2))
        J["el" + side] = m.joint("elbow" + side, J["sh" + side], (1.5, sgn * 1.5, -10))
        J["ha" + side] = m.joint("hand" + side, J["el" + side], (3.5, sgn * -1.0, -8.5))
    W = {k: v for k, v in J.items()}

    def body_w(p):
        z = p[2]
        if z < 14:
            return [(W["root"], 1 - z / 14 * 0.5), (W["pelvis"], z / 14 * 0.5)]
        if z < 31:
            f = (z - 14) / 17
            return [(W["root"], 0.5 * (1 - f)), (W["pelvis"], 0.5 + 0.5 * f)]
        if z < 39:
            f = (z - 31) / 8
            return [(W["pelvis"], 1 - f), (W["spine"], f)]
        if z < 46:
            f = (z - 39) / 7
            return [(W["spine"], 1 - f), (W["chest"], f)]
        if z < 52:
            f = (z - 46) / 6
            return [(W["chest"], 1 - f), (W["neck"], f)]
        return [(W["neck"], 0.3), (W["head"], 0.7)] if z < 54 else [(W["head"], 1.0)]

    m.mesh("robe", "models/figure_cloth")
    r = P.rng(3)
    prof = []
    for z in np.linspace(0, 48, 17):
        if z < 31:
            rad = 7.5 + 5.6 * (1 - z / 31) ** 1.4
        elif z < 44:
            rad = 7.2 + 1.8 * math.sin((z - 31) / 13 * math.pi * 0.5)
        else:
            rad = 9.0 - (z - 44) * 1.1
        prof.append((rad, z))
    # slightly oval torso: scale y by 1.12 after lathe via custom loop
    rows = lathe(m, prof, 24, body_w, urep=2.0)
    for row in rows:
        for vi in row:
            p = m.pos[vi]
            p[0] *= 0.82
            p[1] *= 1.08
            # hem folds
            if p[2] < 12:
                a = math.atan2(p[1], p[0])
                k = 1 + 0.06 * math.sin(a * 9) * (1 - p[2] / 12)
                p[0] *= k
                p[1] *= k
    lathe(m, [(0.0, 0.3), (prof[0][0] * 0.95, 0.3)], 24, body_w, flip=True)
    # sleeves
    for side, sgn in (("L", 1), ("R", -1)):
        s = np.array([0, sgn * 9.5, 48])
        e = s + np.array([1.5, sgn * 1.5, -10])
        h = e + np.array([3.5, -sgn * 1.0, -8.5])

        def arm_w(p, side=side, s=s, e=e):
            d = p[2]
            if d > s[2] - 3:
                return [(W["chest"], 0.5), (W["sh" + side], 0.5)]
            if d > e[2] + 1:
                return [(W["sh" + side], 1.0)]
            if d > e[2] - 2:
                return [(W["sh" + side], 0.5), (W["el" + side], 0.5)]
            return [(W["el" + side], 1.0)]
        tube(m, [s + (0, -sgn * 1.0, 1.5), s, e, h + (0, 0, 2.5)], [3.4, 3.4, 3.0, 3.9], 10, arm_w, vrep=1 / 30.0)
        m.mesh("hand" + side, "models/figure_skin")
        hp = h + np.array([0.5, 0, 0.5])
        sph = [(max(0.01, 1.8 * math.sin(math.pi * k / 8)), -2.4 * math.cos(math.pi * k / 8)) for k in range(9)]
        lathe(m, sph, 10, rigid(W["ha" + side]), center=hp)
        m.mesh("robe2" + side, "models/figure_cloth")
    # head + hood
    m.mesh("face", "models/figure_skin")
    hc = np.array([1.0, 0, 56.2])
    sph = [(max(0.01, 3.6 * math.sin(math.pi * k / 12)), -4.4 * math.cos(math.pi * k / 12)) for k in range(13)]
    lathe(m, sph, 16, rigid(W["head"]), center=hc)
    tube(m, [hc + (0, 0, -4.5), hc + (-0.5, 0, -8)], [2.2, 2.6], 10, rigid(W["neck"]))
    # nose
    lathe(m, [(0.0, -1.2), (0.7, -0.6), (0.5, 0.6), (0.0, 1.0)], 6, rigid(W["head"]), center=hc + (3.7, 0, 0))
    m.mesh("hood", "models/figure_cloak")
    hood = []
    for k in range(13):
        t = k / 12
        a = math.pi * t
        hood.append((max(0.01, 5.0 * math.sin(a)), -6.5 * math.cos(a)))
    rows = lathe(m, hood, 18, rigid(W["head"]), center=hc + (-1.2, 0, 0.6), a0=math.radians(55), a1=math.radians(305))
    lathe(m, hood, 18, rigid(W["head"]), center=hc + (-1.2, 0, 0.6), a0=math.radians(55), a1=math.radians(305), flip=True)
    # cloak: open at the front, from shoulders to calves
    cl = []
    for z in np.linspace(10, 51, 12):
        rad = 10.8 + (51 - z) * 0.16 if z < 49 else 10.8 - (z - 49) * 2.0
        cl.append((rad, z))
    lathe(m, cl, 20, body_w, a0=math.radians(70), a1=math.radians(290), urep=2.0)
    lathe(m, cl, 20, body_w, a0=math.radians(70), a1=math.radians(290), urep=2.0, flip=True)
    for vi in range(m.cur[2], len(m.pos)):
        m.pos[vi][0] *= 0.8
    m.mesh("belt", "models/figure_leather")
    torus(m, 7.9, 0.9, 24, 6, rigid(W["pelvis"]), center=(0, 0, 33))
    for v in range(m.cur[2], len(m.pos)):
        m.pos[v][0] *= 0.84
        m.pos[v][1] *= 1.08
    boxm(m, (6.6, 2.5, 30.5), (1.0, 2.2, 2.8), rigid(W["pelvis"]))  # pouch
    # boots peeking out under the robe
    for sgn in (1, -1):
        boxm(m, (3.0, sgn * 3.2, 1.6), (4.6, 2.2, 1.6), rigid(W["root"]))

    NF = 80

    def pose(ph):
        f = m.bind_frame()
        br = math.sin(2 * ph)
        f[W["pelvis"]] = (f[W["pelvis"]][0] + np.array([0, 0.5 * math.sin(ph), 0.15 * br]),
                          quat_axis((1, 0, 0), 0.025 * math.sin(ph)), f[W["pelvis"]][2])
        f[W["spine"]] = (f[W["spine"]][0], quat_mul(quat_axis((1, 0, 0), -0.02 * math.sin(ph)), quat_axis((0, 1, 0), 0.02 * br)), f[W["spine"]][2])
        f[W["chest"]] = (f[W["chest"]][0], quat_axis((0, 1, 0), -0.015 * br), np.array([1 + 0.025 * br, 1 + 0.02 * br, 1.0]))
        look = 0.35 * math.sin(ph) + 0.12 * math.sin(3 * ph + 1)
        f[W["head"]] = (f[W["head"]][0], quat_mul(quat_axis((0, 0, 1), look), quat_axis((0, 1, 0), 0.06 * math.sin(2 * ph + 0.5))), f[W["head"]][2])
        for side, sgn in (("L", 1), ("R", -1)):
            f[W["sh" + side]] = (f[W["sh" + side]][0], quat_axis((0, 1, 0), -0.06 + 0.04 * math.sin(ph + (0 if sgn > 0 else math.pi))), f[W["sh" + side]][2])
            f[W["el" + side]] = (f[W["el" + side]][0], quat_axis((0, 1, 0), -0.25 + 0.05 * br), f[W["el" + side]][2])
        return f
    m.anim("idle", periodic(NF, pose), fps=16.0)
    save(m, "figure")


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="game dir")
    ap.add_argument("--notex", action="store_true", help="skip texture generation")
    a = ap.parse_args()
    OUT = a.out
    os.makedirs(os.path.join(OUT, "models"), exist_ok=True)
    if not a.notex:
        tex_barrel()
        tex_banner()
        tex_tree()
        tex_bronze()
        tex_figure()
        tex_lantern()
    model_barrel()
    model_lantern()
    model_banner()
    model_tree()
    model_armillary()
    model_figure()


if __name__ == "__main__":
    main()
