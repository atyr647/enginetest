"""Procedural 3D props for the showcase (own work, CC0).

Writes OBJ (+MTL) / MD5 / MD2 files and their textures (diffuse, normal,
specular, emissive) into the package, and returns Info asset snippets.
"""
import math
import os

import numpy as np
from PIL import Image

from meshlib import Mesh, rot_x, rot_y, rot_z, quat_from_euler, write_md5, write_md2
from texlib import fbm, ramp, voronoi, jitter_grid, normal_map, blur, rng, to8, lerp
import textures as TX

TEX = 512


def save(img, path):
    Image.fromarray(to8(img)).save(path)


# ------------------------------------------------------------- materials ---

def m_wood(seed=1, dark=False):
    h = w = TEX
    g = fbm(h, w, 2.2, seed, aniso=(1.0, 0.08))
    lo, mid, hi = ((0.16, 0.09, 0.05), (0.28, 0.17, 0.09), (0.40, 0.26, 0.15)) if dark else \
                  ((0.30, 0.19, 0.10), (0.48, 0.32, 0.18), (0.64, 0.46, 0.28))
    col = ramp(g, [(0, lo), (0.5, mid), (1, hi)])
    xx = np.arange(w)[None, :]
    seam = (np.abs((xx % 128) - 64) > 61) * np.ones((h, 1))
    col *= (1 - 0.6 * seam)[..., None]
    hgt = g * 0.4 + (1 - seam) * 0.6
    return col, normal_map(blur(hgt, 1), 6), np.full((h, w, 4), 0.12), None


def m_cloth(color, seed=10):
    h = w = TEX
    xx = np.arange(w)[None, :] * np.ones((h, 1))
    yy = np.arange(h)[:, None] * np.ones((1, w))
    stripe = ((xx // 64) % 2).astype(float)
    base = np.array(color)
    cream = np.array([0.90, 0.85, 0.72])
    col = lerp(base, cream, stripe)
    weave = (np.sin(xx * 1.6) * np.sin(yy * 1.6)) * 0.5 + 0.5
    n = fbm(h, w, 2.0, seed)
    col *= (0.82 + 0.12 * weave[..., None] + 0.12 * n[..., None])
    return col, normal_map(weave * 0.3 + n * 0.4, 3), np.full((h, w, 4), 0.06), None


def m_iron(seed=20):
    h = w = TEX
    n = fbm(h, w, 2.0, seed)
    n2 = fbm(h, w, 2.8, seed + 1)
    rust = np.clip((fbm(h, w, 1.6, seed + 2) - 0.6) * 3, 0, 1)
    col = lerp(np.array([0.13, 0.13, 0.14]) * (0.8 + 0.5 * n[..., None]), np.array([0.40, 0.20, 0.09]), rust[..., None])
    spec = np.zeros((h, w, 4))
    spec[..., :3] = (0.55 * (1 - rust) + 0.05)[..., None]
    spec[..., 3] = 0.5 * (1 - rust)
    return col, normal_map(n2 * 0.6 + n * 0.4, 5), spec, None


def m_bronze(seed=30):
    h = w = TEX
    n = fbm(h, w, 2.0, seed)
    pat = np.clip((fbm(h, w, 1.5, seed + 1) - 0.5) * 2.5, 0, 1)
    col = lerp(np.array([0.55, 0.36, 0.16]) * (0.85 + 0.3 * n[..., None]), np.array([0.25, 0.48, 0.40]), pat[..., None] * 0.75)
    spec = np.zeros((h, w, 4))
    spec[..., :3] = (np.array([1.0, 0.8, 0.5]) * (1 - pat[..., None] * 0.8))
    spec[..., 3] = 0.8 - 0.6 * pat
    return col, normal_map(n * 0.5, 4), spec, None


def m_stone(seed=40):
    h = w = TEX
    col = TX.stone_blocks(4, 128, 128, [32, 32, 32, 32], 40, 80, (0.74, 0.68, 0.58), (0.04, 0.04, 0.05), seed)
    n = fbm(h, w, 2.4, seed + 5)
    return col, normal_map(n * 0.5, 3), np.full((h, w, 4), 0.08), None


def m_roof(seed=50):
    col = TX.flat_rooftiles(8)
    h, w = col.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    row = 64
    tw = 64
    rid = (yy // row).astype(int)
    lx = (xx + (rid % 2) * tw / 2) % tw
    ly = yy % row
    dome = np.sin(lx / tw * np.pi) * (ly / row) ** 0.6
    spec = np.zeros((h, w, 4))
    spec[..., :3] = 0.18 * dome[..., None]
    spec[..., 3] = 0.3
    return col, normal_map(dome, 6), spec, None


def m_plaster(seed=60):
    col, n2 = TX.plaster(TEX, TEX, seed)
    xx = np.arange(TEX)[None, :] * np.ones((TEX, 1))
    beam = (np.abs((xx % 256) - 128) > 116)
    col = np.where(beam[..., None], np.array([0.25, 0.16, 0.09]), col)
    return col, normal_map(n2 * 0.3 + beam * 0.5, 3), np.full((TEX, TEX, 4), 0.05), None


def m_bark(seed=70):
    h = w = TEX
    g = fbm(h, w, 2.0, seed, aniso=(1.0, 0.1))
    col = ramp(g, [(0, (0.13, 0.09, 0.06)), (0.6, (0.30, 0.22, 0.15)), (1, (0.42, 0.33, 0.24))])
    return col, normal_map(g, 8), np.full((h, w, 4), 0.05), None


def m_leaves(seed=80):
    h = w = TEX
    pts = jitter_grid(h, w, 18, 18, 1.0, seed)
    d1, d2, idx = voronoi(h, w, pts)
    r = rng(seed + 1)
    tone = r.uniform(0.6, 1.2, len(pts))
    n = fbm(h, w, 1.8, seed + 2)
    col = ramp(n, [(0, (0.10, 0.20, 0.06)), (0.6, (0.22, 0.38, 0.10)), (1, (0.45, 0.50, 0.15))])
    col *= tone[idx][..., None] * (0.55 + 0.45 * np.clip((d2 - d1) / 6, 0, 1))[..., None]
    hgt = np.clip((d2 - d1) / 8, 0, 1)
    spec = np.zeros((h, w, 4))
    spec[..., :3] = 0.15
    spec[..., 3] = 0.4
    return col, normal_map(hgt, 4), spec, None


def m_coals(seed=90):
    h = w = TEX
    pts = jitter_grid(h, w, 10, 10, 1.0, seed)
    d1, d2, idx = voronoi(h, w, pts)
    crack = np.exp(-((d2 - d1) / 5.0) ** 2)
    n = fbm(h, w, 2.0, seed + 1)
    col = np.array([0.06, 0.05, 0.05]) * (0.6 + 0.8 * n[..., None])
    emis = np.zeros((h, w, 3))
    heat = np.clip(crack * 1.3 + (n - 0.5) * 0.6, 0, 1)
    emis = ramp(heat, [(0, (0, 0, 0)), (0.4, (0.6, 0.1, 0.0)), (0.8, (1.0, 0.45, 0.05)), (1, (1.0, 0.85, 0.4))])
    return col + emis * 0.3, normal_map(1 - crack, 4), np.full((h, w, 4), 0.1), emis


def m_glass(seed=100):
    h = w = TEX
    n = fbm(h, w, 2.0, seed)
    yy = np.linspace(0, 1, h)[:, None] * np.ones((1, w))
    col = np.stack([0.95 + 0 * n, 0.65 + 0.1 * n, 0.30 + 0.1 * n], -1)
    emis = col * (0.8 + 0.2 * (1 - yy))[..., None]
    return col, normal_map(n * 0.2, 2), np.full((h, w, 4), 0.6), emis


def m_goods(seed=110):
    h = w = TEX
    pts = jitter_grid(h, w, 8, 8, 0.8, seed)
    d1, d2, idx = voronoi(h, w, pts)
    r = rng(seed + 1)
    pal = np.array([(0.75, 0.15, 0.10), (0.95, 0.55, 0.10), (0.55, 0.65, 0.15), (0.80, 0.70, 0.20), (0.45, 0.15, 0.35)])
    c = pal[r.integers(0, len(pal), len(pts))][idx]
    dome = np.clip(1 - d1 / 30, 0, 1)
    col = c * (0.35 + 0.75 * dome[..., None])
    spec = np.zeros((h, w, 4))
    spec[..., :3] = 0.5 * dome[..., None]
    spec[..., 3] = 0.6
    return col, normal_map(dome, 6), spec, None


def m_tunic(color, seed=120):
    h = w = TEX
    n = fbm(h, w, 2.2, seed)
    weave = (np.sin(np.arange(w)[None, :] * 2.1) * np.sin(np.arange(h)[:, None] * 2.1)) * 0.5 + 0.5
    col = np.array(color) * (0.75 + 0.2 * n[..., None] + 0.1 * weave[..., None])
    return col, normal_map(weave * 0.3, 2), np.full((h, w, 4), 0.05), None


def m_skin(seed=130):
    h = w = TEX
    n = fbm(h, w, 2.0, seed)
    col = np.array([0.78, 0.58, 0.45]) * (0.9 + 0.15 * n[..., None])
    spec = np.zeros((h, w, 4))
    spec[..., :3] = 0.2
    spec[..., 3] = 0.3
    return col, normal_map(n * 0.2, 2), spec, None


def m_banner(color, seed=140):
    h = w = TEX
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    n = fbm(h, w, 2.0, seed)
    base = np.array(color) * (0.85 + 0.2 * n[..., None])
    # Neutral geometric pattern: border band + chevrons (no heraldic meaning).
    chev = (np.abs(((yy + np.abs(xx - w / 2)) % 128) - 64) < 10) & (yy > 60) & (yy < h - 90)
    border = (xx < 24) | (xx > w - 24)
    gold = np.array([0.85, 0.66, 0.25]) * (0.85 + 0.25 * n[..., None])
    col = np.where((chev | border)[..., None], gold, base)
    # Swallowtail fringe at the bottom handled by geometry.
    weave = (np.sin(xx * 1.7) * np.sin(yy * 1.7)) * 0.5 + 0.5
    col *= (0.85 + 0.15 * weave[..., None])
    hgt = weave * 0.2 + (chev | border) * 0.3
    spec = np.zeros((h, w, 4))
    spec[..., :3] = np.where((chev | border)[..., None], 0.5, 0.05)
    spec[..., 3] = 0.6
    return col, normal_map(hgt, 3), spec, None


def m_water(seed=150):
    h = w = TEX
    n1 = fbm(h, w, 2.2, seed)
    n2 = fbm(h, w, 2.6, seed + 1)
    col = np.stack([0.20 + 0.1 * n1, 0.45 + 0.15 * n1, 0.50 + 0.15 * n2], -1)
    spec = np.ones((h, w, 4))
    spec[..., 3] = 1.0
    return col, normal_map(n1 * 0.6 + n2 * 0.4, 10), spec, None


MATERIALS = {
    'wood': lambda: m_wood(1), 'darkwood': lambda: m_wood(2, dark=True),
    'cloth_red': lambda: m_cloth((0.62, 0.12, 0.10), 10), 'cloth_green': lambda: m_cloth((0.15, 0.40, 0.18), 11),
    'cloth_blue': lambda: m_cloth((0.14, 0.24, 0.52), 12),
    'iron': m_iron, 'bronze': m_bronze, 'stone': m_stone, 'roof': m_roof, 'plaster': m_plaster,
    'bark': m_bark, 'leaves': m_leaves, 'coals': m_coals, 'glass': m_glass, 'goods': m_goods,
    'tunic_a': lambda: m_tunic((0.30, 0.22, 0.45), 120), 'tunic_b': lambda: m_tunic((0.45, 0.30, 0.15), 121),
    'skin': m_skin, 'banner_a': lambda: m_banner((0.45, 0.07, 0.08), 140),
    'banner_b': lambda: m_banner((0.08, 0.18, 0.40), 141), 'water': m_water,
}


def write_materials(outdir):
    os.makedirs(outdir, exist_ok=True)
    info = {}
    for name, fn in MATERIALS.items():
        col, nrm, spec, emis = fn()
        save(col, os.path.join(outdir, '%s.png' % name))
        save(nrm, os.path.join(outdir, '%s_n.png' % name))
        s = spec if spec.ndim == 3 else np.repeat(spec[..., None], 4, -1)
        Image.fromarray(to8(s)).save(os.path.join(outdir, '%s_s.png' % name))
        maps = dict(diffuseMap='%s.png' % name, normalMap='%s_n.png' % name, specularMap='%s_s.png' % name)
        if emis is not None:
            save(emis, os.path.join(outdir, '%s_e.png' % name))
            maps['emissiveMap'] = '%s_e.png' % name
        info[name] = maps
    return info


# ----------------------------------------------------------------- models ---

def stall(cloth):
    m = Mesh()
    W, D, H = 120, 76, 112
    for sx in (-1, 1):
        for sy in (-1, 1):
            hgt = H if sy > 0 else H - 22
            m.cylinder('wood', (sx * (W / 2 - 4), sy * (D / 2 - 4), 0), 3, hgt, seg=8)
    # Counter.
    m.box('wood', (0, -D / 2 + 18, 34), (W - 4, 30, 4))
    m.box('darkwood', (0, -D / 2 + 18, 17), (W - 10, 26, 30))
    # Goods on the counter: crates and produce mounds.
    for k in range(4):
        x = -W / 2 + 18 + k * 28
        m.box('wood', (x, -D / 2 + 18, 40), (22, 18, 8))
        m.sphere('goods', (x, -D / 2 + 18, 44), 9, seg=10, rings=5, squash=(1.1, 0.9, 0.5), noise=0.3, seed=k, hemi=True)
    # Canopy: sloped cloth from back (high) to front (low), with valance.
    zb, zf = H + 2, H - 20
    yb, yf = D / 2 + 6, -D / 2 - 14
    a, b, c, d = (-W / 2 - 8, yf, zf), (W / 2 + 8, yf, zf), (W / 2 + 8, yb, zb), (-W / 2 - 8, yb, zb)
    L = math.hypot(yb - yf, zb - zf)
    m.quad(cloth, a, b, c, d, (0, L / 64), ((W + 16) / 64, L / 64), ((W + 16) / 64, 0), (0, 0))
    m.quad(cloth, d, c, b, a, (0, 0), ((W + 16) / 64, 0), ((W + 16) / 64, L / 64), (0, L / 64))
    # Scalloped valance hanging from the front edge.
    nsc = 8
    for i in range(nsc):
        x0 = -W / 2 - 8 + (W + 16) * i / nsc
        x1 = -W / 2 - 8 + (W + 16) * (i + 1) / nsc
        xm = (x0 + x1) / 2
        p0, p1 = np.array([x0, yf, zf]), np.array([x1, yf, zf])
        pm = np.array([xm, yf - 1, zf - 14])
        p0b, p1b = np.array([x0, yf, zf - 8]), np.array([x1, yf, zf - 8])
        u0, u1 = i / nsc * (W + 16) / 64, (i + 1) / nsc * (W + 16) / 64
        m.quad(cloth, p0b, p1b, p1, p0, (u0, 0.2), (u1, 0.2), (u1, 0), (u0, 0))
        m.tri(cloth, [p0b, pm, p1b], [(u0, 0.2), ((u0 + u1) / 2, 0.35), (u1, 0.2)])
        m.quad(cloth, p0, p1, p1b, p0b, (u0, 0), (u1, 0), (u1, 0.2), (u0, 0.2))
        m.tri(cloth, [p1b, pm, p0b], [(u1, 0.2), ((u0 + u1) / 2, 0.35), (u0, 0.2)])
    # Back cloth panel.
    m.quad(cloth, (-W / 2, D / 2 - 2, 40), (W / 2, D / 2 - 2, 40), (W / 2, D / 2 - 2, H), (-W / 2, D / 2 - 2, H),
           (0, 1.1), (1.9, 1.1), (1.9, 0), (0, 0))
    m.quad(cloth, (W / 2, D / 2 - 2, 40), (-W / 2, D / 2 - 2, 40), (-W / 2, D / 2 - 2, H), (W / 2, D / 2 - 2, H),
           (0, 1.1), (1.9, 1.1), (1.9, 0), (0, 0))
    return m


def statue():
    """Abstract bronze armillary sphere on a fluted column (neutral benchmark prop)."""
    m = Mesh()
    m.cylinder('stone', (0, 0, 0), 22, 6, seg=16, uvscale=1 / 48)
    m.cylinder('stone', (0, 0, 6), 18, 4, seg=16, uvscale=1 / 48)
    for i in range(12):
        a = 2 * math.pi * i / 12
        m.cylinder('stone', (10 * math.cos(a), 10 * math.sin(a), 10), 3.2, 46, seg=6, uvscale=1 / 48)
    m.cylinder('stone', (0, 0, 10), 9, 46, seg=12, uvscale=1 / 48)
    m.cylinder('stone', (0, 0, 56), 15, 5, seg=16, uvscale=1 / 48)
    cz = 88
    m.sphere('bronze', (0, 0, cz), 8, seg=16, rings=10)
    m.cylinder('bronze', (0, 0, 61), 2.2, 52, seg=8)
    m.torus('bronze', (0, 0, cz), 26, 1.8, seg=36, sides=6)
    m.torus('bronze', (0, 0, cz), 26, 1.8, seg=36, sides=6, rot=rot_x(90))
    m.torus('bronze', (0, 0, cz), 26, 1.8, seg=36, sides=6, rot=rot_y(90))
    m.torus('bronze', (0, 0, cz), 22, 2.6, seg=36, sides=6, rot=rot_x(23.5) @ rot_y(12))
    m.torus('bronze', (0, 0, cz), 30, 1.2, seg=40, sides=6, rot=rot_x(-35))
    return m


def brazier():
    m = Mesh()
    for i in range(3):
        a = 2 * math.pi * i / 3
        top = np.array([12 * math.cos(a), 12 * math.sin(a), 30])
        bot = np.array([20 * math.cos(a), 20 * math.sin(a), 0])
        d = top - bot
        L = np.linalg.norm(d)
        ax = d / L
        # Build rotation taking Z to ax.
        z = np.array([0, 0, 1.0])
        v = np.cross(z, ax)
        s, c = np.linalg.norm(v), z @ ax
        vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        R = np.eye(3) + vx + vx @ vx * ((1 - c) / (s * s))
        m.cylinder('iron', bot, 1.8, L, seg=6, rot=R)
    m.cylinder('iron', (0, 0, 28), 9, 4, seg=16, radius_top=20)
    m.cylinder('iron', (0, 0, 32), 20, 10, seg=16, radius_top=22, caps=False)
    m.torus('iron', (0, 0, 42), 22, 1.6, seg=24, sides=5)
    m.cylinder('coals', (0, 0, 34), 19, 6, seg=16, radius_top=17)
    m.sphere('coals', (0, 0, 40), 16, seg=14, rings=6, squash=(1, 1, 0.35), noise=0.5, seed=3, hemi=True)
    return m


def lamppost():
    m = Mesh()
    m.cylinder('stone', (0, 0, 0), 10, 10, seg=8, uvscale=1 / 48)
    m.cylinder('iron', (0, 0, 10), 3, 92, seg=8)
    m.torus('iron', (0, 0, 40), 3.4, 1, seg=10, sides=4)
    m.cylinder('iron', (0, 0, 102), 7, 3, seg=8)
    # Lantern cage: glass core + iron frame.
    m.cylinder('glass', (0, 0, 105), 6, 16, seg=6, radius_top=7.5)
    for i in range(6):
        a = 2 * math.pi * i / 6 + math.pi / 6
        m.box('iron', (7 * math.cos(a), 7 * math.sin(a), 113), (1.4, 1.4, 17))
    m.cylinder('iron', (0, 0, 121), 10, 6, seg=6, radius_top=2)
    m.torus('iron', (0, 0, 129), 2.5, 0.8, seg=8, sides=4, rot=rot_x(90))
    return m


def lantern():
    m = Mesh()
    m.cylinder('iron', (0, 0, 12), 0.8, 22, seg=4)
    m.cylinder('iron', (0, 0, 8), 6, 5, seg=6, radius_top=1.5)
    m.cylinder('glass', (0, 0, -6), 4.5, 14, seg=6, radius_top=5.5)
    for i in range(6):
        a = 2 * math.pi * i / 6
        m.box('iron', (5.5 * math.cos(a), 5.5 * math.sin(a), 1), (1, 1, 15))
    m.cylinder('iron', (0, 0, -8), 6, 2, seg=6)
    return m


def barrel():
    m = Mesh()
    seg = 14
    prof = [(0, 11), (8, 13), (18, 14), (28, 13), (36, 11)]
    for (z0, r0), (z1, r1) in zip(prof[:-1], prof[1:]):
        m.cylinder('darkwood', (0, 0, z0), r0, z1 - z0, seg=seg, radius_top=r1, caps=False, uvscale=1 / 24)
    m.cylinder('wood', (0, 0, 35.5), 11, 0.5, seg=seg)
    for z, r in ((5, 12.5), (31, 12.5), (14, 14.1), (22, 14.1)):
        m.cylinder('iron', (0, 0, z - 1.2), r + 0.4, 2.4, seg=seg, caps=False)
    return m


def crate():
    m = Mesh()
    m.box('wood', (0, 0, 14), (28, 28, 28), uvscale=1 / 28)
    for z in (1.5, 26.5):
        for sx, sy, sxs, sys_ in ((0, -14.5, 30, 2), (0, 14.5, 30, 2), (-14.5, 0, 2, 30), (14.5, 0, 2, 30)):
            m.box('darkwood', (sx, sy, z), (sxs, sys_, 3), uvscale=1 / 28)
    return m


def roof(L, D, H=96, over=14, chimney=True):
    """Gable roof, ridge along X. Origin at footprint centre, z=0 at eaves."""
    m = Mesh()
    x0, x1 = -L / 2 - over, L / 2 + over
    y0, y1 = -D / 2 - over, D / 2 + over
    zr = H
    ze = -over * H / (D / 2)
    slope = math.hypot(D / 2 + over, H - ze)
    # Two slopes (top side and underside).
    u = (x1 - x0) / 64
    v = slope / 64
    m.quad('roof', (x0, y0, ze), (x1, y0, ze), (x1, 0, zr), (x0, 0, zr), (0, v), (u, v), (u, 0), (0, 0))
    m.quad('roof', (x1, y1, ze), (x0, y1, ze), (x0, 0, zr), (x1, 0, zr), (0, v), (u, v), (u, 0), (0, 0))
    m.quad('darkwood', (x1, y0, ze), (x0, y0, ze), (x0, 0, zr), (x1, 0, zr), (0, v), (u, v), (u, 0), (0, 0))
    m.quad('darkwood', (x0, y1, ze), (x1, y1, ze), (x1, 0, zr), (x0, 0, zr), (0, v), (u, v), (u, 0), (0, 0))
    # Ridge cap.
    m.box('roof', (0, 0, zr + 1), (x1 - x0, 10, 4), uvscale=1 / 64)
    # Gable end walls (plaster with timber).
    for sx in (-1, 1):
        x = sx * L / 2
        a, b, c = (x, -D / 2, 0), (x, D / 2, 0), (x, 0, H * (D / 2) / (D / 2 + 0) * 1.0 - 4)
        if sx > 0:
            m.tri('plaster', [a, b, c], [(0, 1), (D / 128, 1), (D / 256, 0)])
        else:
            m.tri('plaster', [b, a, c], [(D / 128, 1), (0, 1), (D / 256, 0)])
    # Fascia boards along the eaves.
    for sy in (-1, 1):
        m.box('darkwood', (0, sy * (D / 2 + over), ze - 2), (x1 - x0, 3, 6), uvscale=1 / 64)
    if chimney:
        cx, cy = L / 2 - 50, D / 4
        m.box('stone', (cx, cy, H * 0.75), (24, 24, H * 0.9), uvscale=1 / 48)
        m.box('stone', (cx, cy, H * 1.2 + 2), (30, 30, 6), uvscale=1 / 48)
    return m


def tree(seed=0):
    m = Mesh()
    r = np.random.default_rng(seed)
    m.cylinder('bark', (0, 0, 0), 9, 70, seg=8, radius_top=5, uvscale=1 / 32)
    for k in range(3):
        a = r.uniform(0, 2 * math.pi)
        m.cylinder('bark', (0, 0, 40 + k * 10), 3.5, 40, seg=6, radius_top=1.5,
                   rot=rot_z(math.degrees(a)) @ rot_y(45))
    blobs = [(0, 0, 110, 46), (26, 10, 90, 34), (-24, -8, 92, 36), (6, -22, 130, 30), (-10, 20, 125, 32)]
    for i, (x, y, z, rad) in enumerate(blobs):
        m.sphere('leaves', (x, y, z), rad, seg=12, rings=8, noise=0.35, seed=seed * 10 + i, squash=(1, 1, 0.85))
    return m


def banner_mesh(cloth, W=40, H=96, nx=6, ny=16):
    """Hanging banner on a horizontal pole; cloth faces +X (front). Top at z=0."""
    m = Mesh()
    m.cylinder('iron', (0, -W / 2 - 6, 2), 1.5, W + 12, seg=6, rot=rot_x(-90))
    for s in (-1, 1):
        m.sphere('iron', (0, s * (W / 2 + 6), 2), 2.5, seg=6, rings=4)
    for j in range(ny):
        for i in range(nx):
            def P(ii, jj):
                y = -W / 2 + W * ii / nx
                z = -H * jj / ny
                if jj == ny:
                    # Swallowtail: notch in the middle.
                    z += 14 * (1 - abs(ii / nx - 0.5) * 2)
                return np.array([0.0, y, z])
            a, b, c, d = P(i, j + 1), P(i + 1, j + 1), P(i + 1, j), P(i, j)
            uv = lambda ii, jj: (ii / nx, jj / ny)
            n = np.array([1.0, 0, 0])
            m.quad(cloth, a, b, c, d, uv(i, j + 1), uv(i + 1, j + 1), uv(i + 1, j), uv(i, j), normals=[n, n, n, n])
            m.quad(cloth, b, a, d, c, uv(i + 1, j + 1), uv(i, j + 1), uv(i, j), uv(i + 1, j), normals=[-n, -n, -n, -n])
    return m


def water_disc(R=158, seg=32, rings=6):
    m = Mesh()
    for j in range(rings):
        r0, r1 = R * j / rings, R * (j + 1) / rings
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            P = lambda r, a: np.array([r * math.cos(a), r * math.sin(a), 0.0])
            uv = lambda p: (p[0] / 96.0, p[1] / 96.0)
            n = np.array([0, 0, 1.0])
            pa, pb, pc, pd = P(r0, a0), P(r0, a1), P(r1, a1), P(r1, a0)
            m.quad('water', pa, pd, pc, pb, uv(pa), uv(pd), uv(pc), uv(pb), normals=[n, n, n, n])
    return m


# ---------------------------------------------------------------- figure ---

def figure():
    """Stylised mannequin with rigid skinning for MD5 skeletal animation."""
    J = [('root', -1, (0, 0, 0)), ('pelvis', 0, (0, 0, 30)), ('spine', 1, (0, 0, 36)), ('chest', 2, (0, 0, 46)),
         ('neck', 3, (0, 0, 54)), ('head', 4, (0, 0, 57)),
         ('shoulder_l', 3, (0, 9, 52)), ('elbow_l', 6, (0, 11, 40)), ('hand_l', 7, (2, 11, 29)),
         ('shoulder_r', 3, (0, -9, 52)), ('elbow_r', 9, (0, -11, 40)), ('hand_r', 10, (2, -11, 29)),
         ('hip_l', 1, (0, 4.5, 29)), ('knee_l', 12, (0, 4.5, 15)), ('foot_l', 13, (0, 4.5, 1.5)),
         ('hip_r', 1, (0, -4.5, 29)), ('knee_r', 15, (0, -4.5, 15)), ('foot_r', 16, (0, -4.5, 1.5))]
    jid = {n: i for i, (n, p, pos) in enumerate(J)}
    m = Mesh()
    tun, sk = 'tunic_a', 'skin'
    # Torso (tunic), pelvis/skirt, head, limbs.
    m.cylinder(tun, (0, 0, 22), 9, 14, seg=10, radius_top=7.5, joint=jid['pelvis'])
    m.cylinder(tun, (0, 0, 36), 7.5, 10, seg=10, radius_top=9.5, joint=jid['spine'])
    m.cylinder(tun, (0, 0, 46), 9.5, 6, seg=10, radius_top=6, joint=jid['chest'])
    m.cylinder(sk, (0, 0, 52), 2.4, 5, seg=8, joint=jid['neck'])
    m.sphere(sk, (0.5, 0, 61.5), 5.2, seg=12, rings=8, squash=(1.0, 0.92, 1.15), joint=jid['head'])
    m.sphere('tunic_b', (0, 0, 64.5), 5.6, seg=12, rings=6, squash=(1.05, 1.0, 0.8), joint=jid['head'], hemi=True)
    for s, tag in ((1, 'l'), (-1, 'r')):
        m.cylinder(tun, (0, s * 11, 40), 2.6, 12, seg=8, radius_top=3.0, joint=jid['shoulder_' + tag])
        m.cylinder(sk, (0, s * 11, 30), 2.0, 10, seg=8, radius_top=2.4, joint=jid['elbow_' + tag])
        m.sphere(sk, (1.5, s * 11, 27.5), 2.4, seg=8, rings=5, joint=jid['hand_' + tag])
        m.cylinder('tunic_b', (0, s * 4.5, 15), 3.2, 14, seg=8, radius_top=3.8, joint=jid['hip_' + tag])
        m.cylinder('tunic_b', (0, s * 4.5, 2.5), 2.6, 12.5, seg=8, radius_top=3.0, joint=jid['knee_' + tag])
        m.box('darkwood', (2.5, s * 4.5, 1.25), (9, 4.5, 2.5), joint=jid['foot_' + tag])

    # Idle animation: breathing, weight shift, head look-around, arm gestures. 4 s loop @ 24 fps.
    nf = 96
    frames = []
    for f in range(nf):
        t = 2 * math.pi * f / nf
        rot = {n: (0.0, 0.0, 0.0) for n, _, _ in J}
        off_extra = {n: np.zeros(3) for n, _, _ in J}
        rot['pelvis'] = (2.0 * math.sin(t), 0.0, 3.0 * math.sin(t))
        off_extra['pelvis'] = np.array([0, 1.0 * math.sin(t), 0.25 * math.sin(2 * t)])
        rot['spine'] = (-1.5 * math.sin(t), 1.5 * math.sin(2 * t), -2.0 * math.sin(t))
        rot['chest'] = (0.0, 2.0 * math.sin(2 * t + 0.5), 0.0)
        rot['head'] = (4.0 * math.sin(t * 2 + 1), 6.0 * math.sin(t + 2), 30.0 * math.sin(t) * abs(math.sin(t)))
        rot['shoulder_l'] = (-6 - 4 * math.sin(t), -12 - 4 * math.sin(2 * t), 0)
        rot['elbow_l'] = (0, -20 - 10 * math.sin(2 * t), 0)
        g = max(0.0, math.sin(t - 1.0)) ** 2
        rot['shoulder_r'] = (6 + 10 * g, -15 - 55 * g, 10 * g)
        rot['elbow_r'] = (0, -25 - 60 * g, 15 * g)
        rot['hand_r'] = (20 * g * math.sin(6 * t), 0, 0)
        rot['hip_l'] = (-2.0 * math.sin(t), 0, 0)
        rot['hip_r'] = (-2.0 * math.sin(t), 0, 0)
        fr = []
        for n, parent, pos in J:
            off = np.asarray(pos, float) - (np.asarray(J[parent][2], float) if parent >= 0 else 0)
            off = off + off_extra[n]
            fr.append((off, quat_from_euler(*rot[n])))
        frames.append(fr)
    return m, J, frames


# ------------------------------------------------------------ sky model ---

def mountains_md2(path, skin_path, radius, seed, height=(40, 210), base=-120, seg=96):
    r = np.random.default_rng(seed)
    angles = np.linspace(0, 2 * math.pi, seg, endpoint=False)
    prof = np.zeros(seg)
    for k, amp in ((2, 0.5), (5, 0.3), (11, 0.15), (23, 0.07)):
        ph = r.uniform(0, 2 * math.pi)
        prof += amp * np.sin(angles * k + ph)
    prof = (prof - prof.min()) / (prof.max() - prof.min())
    # Lower the range in the sunset direction so the sun stays visible.
    hts = height[0] + (height[1] - height[0]) * prof
    verts = []
    tris = []
    uvs = []
    for i, a in enumerate(angles):
        verts.append((radius * math.cos(a), radius * math.sin(a), base))
        verts.append((radius * math.cos(a), radius * math.sin(a), hts[i]))
    for i in range(seg):
        j = (i + 1) % seg
        a0, a1, b0, b1 = 2 * i, 2 * i + 1, 2 * j, 2 * j + 1
        u0, u1 = i / seg, (i + 1) / seg
        t0, t1 = 1 - (hts[i] - base) / (height[1] - base), 1 - (hts[j] - base) / (height[1] - base)
        # Faces point inwards (towards the viewer at the centre).
        tris.append((a0, b1, b0))
        uvs.append(((u0, 0.999), (u1, t1), (u1, 0.999)))
        tris.append((a0, a1, b1))
        uvs.append(((u0, 0.999), (u0, t0), (u1, t1)))
    write_md2(path, [np.array(verts)], tris, uvs, 256, 256, os.path.basename(skin_path))
    # Skin: vertical gradient, bright rim at the top (atmospheric haze).
    v = np.linspace(0, 1, 256)[:, None] * np.ones((1, 256))
    n = fbm(256, 256, 2.0, seed + 5)
    col = ramp(v, [(0, (0.42, 0.30, 0.42)), (0.25, (0.30, 0.22, 0.36)), (1, (0.12, 0.10, 0.18))])
    col *= (0.9 + 0.2 * n[..., None])
    save(col, skin_path)
