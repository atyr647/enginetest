#!/usr/bin/env python3
"""Procedurally generates every surface material used by the showcase map.

For each material NAME this writes (into <gamedir>/textures/):
  NAME.png        albedo (sRGB)
  NAME_norm.png   tangent-space normal map, alpha = height (FTE offset/parallax mapping)
  NAME_gloss.png  specular colour, alpha = glossiness
  NAME_luma.png   (optional) emissive/fullbright layer
and a 128x128 stand-in into <qbsptex>/textures/NAME.png so qbsp knows the nominal
texture size (the BSP is compiled with -notex; FTE loads the high-res set at runtime).
"""
import argparse
import os
import numpy as np
from PIL import Image
import proc as P

S = 512  # texture resolution
NOMINAL = 128  # size recorded in the BSP (texture-space scale reference)


def ashlar(size, rows, cols_min, cols_max, mortar, seed, bevel=0.06, chip=0.35):
    """Staggered rectangular blocks. Returns (height, block_id, edge_dist)."""
    r = P.rng(seed)
    h = np.zeros((size, size))
    bid = np.zeros((size, size))
    edge = np.zeros((size, size))
    yy, xx = np.mgrid[0:size, 0:size] / size
    row_h = 1.0 / rows
    for ri in range(rows):
        y0 = ri * row_h
        ncols = r.integers(cols_min, cols_max + 1)
        widths = r.uniform(0.6, 1.4, ncols)
        widths = widths / widths.sum()
        x0 = r.random()
        edges = np.concatenate([[0], np.cumsum(widths)])
        inrow = (yy >= y0) & (yy < y0 + row_h)
        fy = (yy - y0) / row_h
        for ci in range(ncols):
            a, b = edges[ci], edges[ci + 1]
            lx = (xx - x0 - a) % 1.0
            w = b - a
            m = inrow & (lx < w)
            fx = lx / w
            dx = np.minimum(fx, 1 - fx) * w
            dy = np.minimum(fy, 1 - fy) * row_h
            d = np.minimum(dx, dy)
            edge = np.where(m, d, edge)
            bid = np.where(m, r.random(), bid)
    noise = P.fbm(size, 8, 5, seed + 7)
    d = edge - mortar - (noise - 0.5) * chip * mortar * 2
    h = P.smoothstep(0, bevel, d)
    return h, bid, edge


def mat_cobble(seed=1):
    f1, f2, cid = P.voronoi(S, 9, seed, 0.9)
    e = f2 - f1
    n = P.fbm(S, 8, 6, seed + 3)
    stone = P.smoothstep(0.04, 0.32, e + (n - 0.5) * 0.12)
    dome = np.sqrt(np.clip(stone, 0, 1))
    h = dome * 0.8 + P.fbm(S, 32, 4, seed + 9) * 0.2 * stone
    base = P.lerp(np.array([0.36, 0.33, 0.30]), np.array([0.55, 0.50, 0.44]), cid)
    warm = P.lerp(base, np.array([0.52, 0.40, 0.30]), (P.value_noise(S, 4, seed + 5) > 0.6) * 0.5)
    grime = P.fbm(S, 16, 5, seed + 11)
    alb = warm * (0.75 + 0.35 * n[..., None]) * (0.85 + 0.15 * h[..., None])
    mortar = np.array([0.17, 0.15, 0.12]) * (0.7 + 0.6 * grime[..., None])
    alb = P.lerp(mortar, alb, stone)
    gloss = 0.25 + 0.45 * stone * (1 - grime)
    spec = np.dstack([gloss * 0.35] * 3)
    return alb, h, spec, gloss, 6.0


def mat_flagstone(seed=2):
    h, bid, edge = ashlar(S, 4, 2, 3, 0.006, seed, bevel=0.025, chip=0.6)
    n = P.fbm(S, 8, 6, seed + 1)
    pits = P.smoothstep(0.62, 0.75, P.fbm(S, 32, 3, seed + 4))
    base = P.lerp(np.array([0.45, 0.42, 0.38]), np.array([0.60, 0.56, 0.50]), bid)
    alb = base * (0.8 + 0.3 * n[..., None]) * (1 - 0.25 * pits[..., None])
    alb = P.lerp(np.array([0.16, 0.14, 0.12]), alb, h)
    hh = h * (0.85 + 0.15 * n) - pits * 0.08
    gloss = 0.3 + 0.3 * h
    return alb, hh, np.dstack([gloss * 0.3] * 3), gloss, 5.0


def mat_stonewall(seed=3):
    h, bid, edge = ashlar(S, 6, 2, 4, 0.008, seed, bevel=0.03, chip=0.9)
    n = P.fbm(S, 8, 6, seed + 1)
    rough = P.fbm(S, 64, 3, seed + 2)
    bulge = P.smoothstep(0.0, 0.12, edge) * 0.25
    base = P.lerp(np.array([0.50, 0.44, 0.36]), np.array([0.66, 0.60, 0.50]), bid)
    stain = P.smoothstep(0.45, 0.8, P.fbm(S, 4, 5, seed + 6))
    alb = base * (0.78 + 0.32 * n[..., None]) * (1 - 0.3 * stain[..., None])
    alb = P.lerp(np.array([0.22, 0.20, 0.17]), alb, h)
    hh = h * (0.7 + bulge + 0.1 * rough)
    gloss = 0.15 + 0.25 * h * (1 - stain)
    return alb, hh, np.dstack([gloss * 0.25] * 3), gloss, 7.0


def mat_plaster(seed=4):
    n = P.fbm(S, 4, 7, seed)
    fine = P.fbm(S, 64, 3, seed + 1)
    patch = P.smoothstep(0.66, 0.70, P.fbm(S, 3, 6, seed + 2))
    bh, bid, _ = ashlar(S, 10, 4, 5, 0.01, seed + 3, bevel=0.02)
    brick = P.lerp(np.array([0.28, 0.16, 0.12]), np.array([0.55, 0.30, 0.20]), bid) * bh[..., None]
    plaster = P.lerp(np.array([0.70, 0.66, 0.58]), np.array([0.86, 0.82, 0.74]), n)
    streak = P.value_noise(S, 16, seed + 9)
    streak = np.repeat(streak[:1, :], S, 0) * np.linspace(0.2, 1.0, S)[:, None]
    plaster = plaster * (1 - 0.18 * streak[..., None]) * (0.95 + 0.08 * fine[..., None])
    alb = P.lerp(plaster, brick, patch)
    h = (1 - patch) * (0.75 + 0.15 * n + 0.1 * fine) + patch * bh * 0.5
    gloss = 0.1 + 0.1 * (1 - patch)
    return alb, h, np.dstack([gloss * 0.2] * 3), gloss, 4.0


def wood_grain(size, seed, stretch=24):
    n = P.fbm(size, 4, 6, seed)
    yy, xx = np.mgrid[0:size, 0:size] / size
    rings = np.sin((xx * stretch + n * 6.0) * np.pi * 2) * 0.5 + 0.5
    fibre = P.value_noise(size, 128, seed + 3)
    fibre = P.blur(np.repeat(fibre[:1, :], size, 0) * 0.5 + fibre * 0.5, 1)
    return rings, fibre, n


def mat_timber(seed=5):
    rings, fibre, n = wood_grain(S, seed, 10)
    crack = P.smoothstep(0.93, 0.98, P.ridged(S, 6, 4, seed + 4)) * P.smoothstep(0.4, 0.6, P.value_noise(S, 4, seed + 8))
    alb = P.lerp(np.array([0.16, 0.10, 0.06]), np.array([0.32, 0.21, 0.12]), rings * 0.6 + fibre * 0.4)
    alb = alb * (1 - 0.7 * crack[..., None])
    h = 0.6 + 0.2 * rings + 0.15 * fibre - 0.5 * crack
    gloss = 0.25 + 0.2 * rings
    return alb, h, np.dstack([gloss * 0.25] * 3), gloss, 5.0


def mat_planks(seed=6):
    rings, fibre, n = wood_grain(S, seed, 30)
    rings = rings.T
    fibre = fibre.T
    r = P.rng(seed)
    yy, xx = np.mgrid[0:S, 0:S] / S
    nplank = 6
    row = np.floor(yy * nplank).astype(int)
    fy = yy * nplank - row
    shade = r.uniform(0.75, 1.15, nplank)[row]
    offs = r.random(nplank)[row]
    seamx = ((xx + offs) % 1.0)
    seam = P.smoothstep(0.0, 0.04, np.minimum(fy, 1 - fy)) * P.smoothstep(0.0, 0.006, np.minimum(seamx, 1 - seamx))
    alb = P.lerp(np.array([0.30, 0.19, 0.10]), np.array([0.52, 0.36, 0.20]), rings * 0.5 + fibre * 0.5)
    alb = alb * shade[..., None] * (0.35 + 0.65 * seam[..., None])
    h = seam * (0.7 + 0.2 * rings + 0.1 * fibre)
    gloss = 0.3 * seam + 0.1
    return alb, h, np.dstack([gloss * 0.3] * 3), gloss, 5.0


def mat_rooftile(seed=7):
    r = P.rng(seed)
    yy, xx = np.mgrid[0:S, 0:S] / S
    rows, cols = 8, 6
    row = np.floor(yy * rows).astype(int)
    fy = yy * rows - row
    xo = (xx * cols + (row % 2) * 0.5)
    col = np.floor(xo).astype(int) % cols
    fx = xo - np.floor(xo)
    curve = np.sin(fx * np.pi) ** 0.6
    lap = 1 - fy  # top of each row is under the previous row
    h = 0.35 + 0.45 * curve * (0.3 + 0.7 * lap)
    edge = P.smoothstep(0.0, 0.08, fy)
    h = h * (0.6 + 0.4 * edge)
    tid = r.random((rows, cols))[row, col]
    n = P.fbm(S, 8, 5, seed + 1)
    moss = P.smoothstep(0.6, 0.75, P.fbm(S, 4, 6, seed + 2)) * (1 - curve * 0.5)
    alb = P.lerp(np.array([0.45, 0.17, 0.09]), np.array([0.70, 0.33, 0.17]), tid)
    alb = alb * (0.75 + 0.35 * n[..., None]) * (0.55 + 0.45 * lap[..., None] * edge[..., None] + 0.2)
    alb = P.lerp(alb, np.array([0.25, 0.28, 0.12]), moss * 0.7)
    gloss = 0.3 * (1 - moss)
    return alb, h + n * 0.05, np.dstack([gloss * 0.3] * 3), gloss, 8.0


def mat_slate(seed=8):
    h, bid, edge = ashlar(S, 10, 4, 6, 0.004, seed, bevel=0.01, chip=0.4)
    yy = np.mgrid[0:S, 0:S][0] / S
    fy = (yy * 10) % 1.0
    lap = 1 - fy
    n = P.fbm(S, 16, 5, seed + 1)
    alb = P.lerp(np.array([0.16, 0.18, 0.22]), np.array([0.30, 0.32, 0.38]), bid) * (0.8 + 0.3 * n[..., None])
    hh = h * (0.4 + 0.6 * lap)
    gloss = 0.5 * h
    return alb, hh, np.dstack([gloss * 0.4] * 3), gloss, 6.0


def mat_grass(seed=9):
    n = P.fbm(S, 4, 7, seed)
    blades = P.value_noise(S, 256, seed + 1)
    clump = P.fbm(S, 16, 4, seed + 2)
    dirt = P.smoothstep(0.58, 0.72, P.fbm(S, 3, 6, seed + 3))
    g = P.lerp(np.array([0.16, 0.22, 0.07]), np.array([0.36, 0.40, 0.14]), clump * 0.6 + blades * 0.4)
    g = P.lerp(g, np.array([0.42, 0.38, 0.16]), P.smoothstep(0.55, 0.8, n) * 0.6)
    d = np.array([0.30, 0.23, 0.15]) * (0.8 + 0.4 * blades[..., None])
    alb = P.lerp(g, d, dirt)
    h = 0.5 + 0.3 * blades * (1 - dirt) + 0.2 * clump
    gloss = 0.08 + 0.05 * blades
    return alb, h, np.dstack([gloss * 0.2] * 3), gloss, 3.0


def mat_rock(seed=10):
    rd = P.ridged(S, 4, 7, seed)
    yy = np.mgrid[0:S, 0:S][0] / S
    strata = np.sin((yy * 9 + P.fbm(S, 4, 4, seed + 1) * 2.0) * np.pi * 2) * 0.5 + 0.5
    n = P.fbm(S, 16, 5, seed + 2)
    alb = P.lerp(np.array([0.30, 0.27, 0.24]), np.array([0.55, 0.50, 0.44]), rd * 0.6 + strata * 0.25 + n * 0.15)
    lichen = P.smoothstep(0.65, 0.8, P.fbm(S, 8, 5, seed + 3))
    alb = P.lerp(alb, np.array([0.45, 0.44, 0.25]), lichen * 0.5)
    h = rd * 0.6 + strata * 0.25 + n * 0.15
    gloss = 0.2 + 0.2 * rd
    return alb, h, np.dstack([gloss * 0.25] * 3), gloss, 9.0


def mat_dirt(seed=11):
    n = P.fbm(S, 8, 7, seed)
    f1, f2, cid = P.voronoi(S, 24, seed + 1)
    pebble = P.smoothstep(0.25, 0.05, f1) * (cid > 0.6)
    alb = P.lerp(np.array([0.24, 0.18, 0.12]), np.array([0.42, 0.33, 0.22]), n)
    alb = P.lerp(alb, np.array([0.50, 0.47, 0.42]) * (0.8 + 0.4 * cid[..., None]), pebble)
    h = 0.4 + 0.3 * n + 0.4 * pebble
    gloss = 0.1 + 0.3 * pebble
    return alb, h, np.dstack([gloss * 0.25] * 3), gloss, 4.0


def mat_cloth(c1, c2, seed):
    yy, xx = np.mgrid[0:S, 0:S] / S
    stripes = (np.floor(xx * 8) % 2).astype(float)
    weave = (np.sin(xx * S * np.pi * 0.5) * np.sin(yy * S * np.pi * 0.5)) * 0.5 + 0.5
    n = P.fbm(S, 4, 5, seed)
    fade = P.fbm(S, 2, 4, seed + 1)
    alb = P.lerp(np.array(c1), np.array(c2), stripes) * (0.85 + 0.15 * weave[..., None]) * (0.8 + 0.3 * n[..., None])
    alb = P.lerp(alb, alb.mean(-1, keepdims=True) * np.array([1.05, 1.0, 0.9]), fade * 0.25)
    h = 0.5 + 0.3 * weave + 0.2 * n
    gloss = 0.12 + 0.05 * weave
    return alb, h, np.dstack([gloss * 0.2] * 3), gloss, 1.5


def mat_iron(seed=12):
    n = P.fbm(S, 8, 6, seed)
    rust = P.smoothstep(0.5, 0.75, P.fbm(S, 4, 7, seed + 1))
    hammer = P.voronoi(S, 20, seed + 2)[0]
    alb = P.lerp(np.array([0.12, 0.12, 0.13]), np.array([0.24, 0.23, 0.22]), n)
    alb = P.lerp(alb, np.array([0.38, 0.18, 0.08]) * (0.7 + 0.5 * n[..., None]), rust)
    h = 0.6 + 0.2 * hammer - 0.1 * rust
    gloss = 0.85 * (1 - rust) + 0.1
    spec = P.lerp(np.array([0.7, 0.7, 0.72]), np.array([0.1, 0.08, 0.06]), rust)
    return alb, h, spec, gloss, 3.0


def mat_marble(seed=13):
    n = P.fbm(S, 4, 7, seed)
    yy, xx = np.mgrid[0:S, 0:S] / S
    veins = np.abs(np.sin((xx + yy * 0.5 + n * 1.6) * np.pi * 5))
    veins = P.smoothstep(0.0, 0.08, veins)
    alb = P.lerp(np.array([0.48, 0.45, 0.42]), np.array([0.85, 0.82, 0.77]), veins * (0.8 + 0.2 * n))
    h = 0.6 + 0.1 * n
    gloss = 0.8 * np.ones_like(n)
    return alb, h, np.dstack([gloss * 0.5] * 3), gloss, 1.0


def mat_window(seed=14):
    """Leaded window: dark frame + warm emissive panes (luma)."""
    yy, xx = np.mgrid[0:S, 0:S] / S
    frame = np.minimum(np.minimum(xx, 1 - xx), np.minimum(yy, 1 - yy)) < 0.07
    gx = (xx * 4) % 1.0
    gy = (yy * 6) % 1.0
    lead = (np.minimum(gx, 1 - gx) < 0.035) | (np.minimum(gy, 1 - gy) < 0.03)
    n = P.fbm(S, 8, 5, seed)
    glass = P.lerp(np.array([0.85, 0.55, 0.25]), np.array([1.0, 0.78, 0.42]), n)
    solid = frame | lead
    wood = np.array([0.16, 0.10, 0.06])
    alb = np.where(solid[..., None], wood, glass * 0.35)
    luma = np.where(solid[..., None], 0.0, glass * (0.7 + 0.3 * n[..., None]))
    h = np.where(solid, 0.9, 0.4)
    gloss = np.where(solid, 0.2, 0.9)
    return alb, h, np.dstack([gloss * 0.5] * 3), gloss, 4.0, luma


def mat_water(seed=15):
    n1 = P.fbm(S, 4, 6, seed)
    n2 = P.fbm(S, 8, 5, seed + 1)
    h = n1 * 0.6 + n2 * 0.4
    alb = P.lerp(np.array([0.05, 0.12, 0.14]), np.array([0.10, 0.22, 0.24]), h)
    gloss = np.ones_like(h)
    return alb, h, np.dstack([gloss] * 3), gloss, 10.0


def mat_glow(seed=16):
    n = P.fbm(S // 4, 4, 4, seed)
    alb = P.lerp(np.array([1.0, 0.55, 0.2]), np.array([1.0, 0.85, 0.5]), n)
    return alb, np.full(n.shape, 0.5), np.dstack([n * 0] * 3), n * 0, 1.0, alb


def mat_bronze(seed=17):
    n = P.fbm(S, 4, 6, seed)
    pat = P.smoothstep(0.45, 0.7, P.fbm(S, 8, 6, seed + 1))
    alb = P.lerp(np.array([0.42, 0.28, 0.14]), np.array([0.20, 0.42, 0.34]), pat) * (0.8 + 0.3 * n[..., None])
    h = 0.6 + 0.2 * n
    gloss = 0.75 * (1 - pat) + 0.15
    spec = P.lerp(np.array([0.9, 0.65, 0.4]), np.array([0.15, 0.2, 0.18]), pat)
    return alb, h, spec, gloss, 2.0


MATERIALS = {
    "cobble": mat_cobble,
    "flagstone": mat_flagstone,
    "stonewall": mat_stonewall,
    "plaster": mat_plaster,
    "timber": mat_timber,
    "planks": mat_planks,
    "rooftile": mat_rooftile,
    "slate": mat_slate,
    "grass": mat_grass,
    "rock": mat_rock,
    "dirt": mat_dirt,
    "cloth_red": lambda: mat_cloth([0.62, 0.10, 0.08], [0.85, 0.78, 0.62], 20),
    "cloth_blue": lambda: mat_cloth([0.10, 0.20, 0.50], [0.85, 0.80, 0.66], 21),
    "cloth_green": lambda: mat_cloth([0.12, 0.38, 0.16], [0.80, 0.72, 0.40], 22),
    "cloth_gold": lambda: mat_cloth([0.75, 0.52, 0.10], [0.45, 0.10, 0.25], 23),
    "iron": mat_iron,
    "marble": mat_marble,
    "window": mat_window,
    "water_plaza": mat_water,
    "glow": mat_glow,
    "bronze": mat_bronze,
}


# albedo trims so bright stone/plaster doesn't clip under the low dusk sun + bloom
ALBEDO_GAIN = {"marble": 0.7, "plaster": 0.8}


def write_material(name, result, texdir, qbspdir):
    luma = None
    if len(result) == 6:
        alb, h, spec, gloss, strength, luma = result
    else:
        alb, h, spec, gloss, strength = result
    alb = alb * ALBEDO_GAIN.get(name, 1.0)
    h = (h - h.min()) / max(1e-6, h.max() - h.min())
    nrm = P.normal_from_height(h, strength)
    P.save_rgb(os.path.join(texdir, name + ".png"), alb)
    P.save_rgba(os.path.join(texdir, name + "_norm.png"), nrm * 0.5 + 0.5, h)
    P.save_rgba(os.path.join(texdir, name + "_gloss.png"), spec, gloss)
    if luma is not None:
        P.save_rgb(os.path.join(texdir, name + "_luma.png"), luma)
    small = Image.fromarray(P.to8(alb)).resize((NOMINAL, NOMINAL), Image.LANCZOS)
    qname = ("*" + name) if name.startswith("water") else name
    small.save(os.path.join(qbspdir, qname + ".png"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="game dir (textures/ is created inside)")
    ap.add_argument("--qbsptex", required=True, help="dir for qbsp stand-in textures")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    texdir = os.path.join(a.out, "textures")
    qdir = os.path.join(a.qbsptex, "textures")
    os.makedirs(texdir, exist_ok=True)
    os.makedirs(qdir, exist_ok=True)
    for name, fn in MATERIALS.items():
        if a.only and name not in a.only:
            continue
        print("material", name)
        write_material(name, fn(), texdir, qdir)
    # nominal-size stand-ins for engine-special textures
    for special in ("sky_dusk", "clip", "trigger", "skip", "caulk"):
        Image.new("RGB", (NOMINAL, NOMINAL), (90, 90, 120)).save(os.path.join(qdir, special + ".png"))


if __name__ == "__main__":
    main()
