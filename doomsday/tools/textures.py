"""Procedural texture set for the showcase (own work, CC0).

Each generator takes S (pixels per world unit) and returns float RGB(A) in 0..1
of shape (h_units*S, w_units*S, 3|4). Hi-res output uses S=4 (walls) / S=8
(flats); the retro WAD versions are area-downsampled to S=1 and palettised.
"""
import numpy as np

from texlib import (fbm, ramp, voronoi, jitter_grid, shade, blur, box_dist, rng, norm01, lerp)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def grain(h, w, seed, stretch=12.0):
    return fbm(h, w, beta=2.2, seed=seed, aniso=(1.0, stretch))


# ----------------------------------------------------------------- blocks ---

def block_layout(h, w, rows, minw, maxw, seed):
    """Running-bond blocks. Returns (block id map, edge distance map) in px."""
    r = rng(seed)
    ids = np.zeros((h, w), np.int32)
    edge = np.zeros((h, w), np.float32)
    xx = np.arange(w)[None, :].astype(np.float32)
    y0 = 0
    bid = 0
    for rh in rows:
        y1 = y0 + rh
        widths = []
        while sum(widths) < w:
            widths.append(int(r.uniform(minw, maxw)))
        widths[-1] -= sum(widths) - w
        if widths[-1] < minw * 0.5 and len(widths) > 1:
            last = widths.pop()
            widths[-1] += last
        shift = int(r.uniform(0, w))
        xs = np.cumsum([0] + widths)
        band_ids = np.zeros(w, np.int32)
        band_edge = np.zeros(w, np.float32)
        for i in range(len(widths)):
            a, b = xs[i], xs[i + 1]
            cols = (np.arange(a, b) + shift) % w
            band_ids[cols] = bid + i
            local = np.arange(a, b)
            band_edge[cols] = np.minimum(local - a + 0.5, b - local - 0.5)
        bid += len(widths)
        yy = np.arange(y0, y1)[:, None].astype(np.float32)
        ey = np.minimum(yy - y0 + 0.5, y1 - yy - 0.5)
        ids[y0:y1] = band_ids[None, :]
        edge[y0:y1] = np.minimum(ey, band_edge[None, :])
        y0 = y1
    return ids, edge


def stone_blocks(S, wu, hu, rows_u, minw_u, maxw_u, base, var, seed, mortar_u=1.2, rough=1.0):
    h, w = hu * S, wu * S
    ids, edge = block_layout(h, w, [int(r * S) for r in rows_u], minw_u * S, maxw_u * S, seed)
    r = rng(seed + 1)
    nblocks = ids.max() + 1
    tint = (r.normal(0, 1, (nblocks, 3)) * np.array(var) * 0.35 + 1.0) * (r.normal(0, 0.05, (nblocks, 1)) + 1.0)
    bright = r.uniform(0.85, 1.10, nblocks)
    n1 = fbm(h, w, 1.8, seed + 2)
    n2 = fbm(h, w, 2.6, seed + 3)
    chip = (fbm(h, w, 1.4, seed + 4) - 0.5) * 2.2 * S * rough
    e = edge + chip * 0.35
    m = mortar_u * S
    body = smooth(m * 0.6, m * 1.6 + S * 1.2, e)
    height = body * (0.75 + 0.25 * n2) + 0.08 * n1
    col = np.array(base)[None, None, :] * tint[ids] * bright[ids][..., None]
    col = col * (0.78 + 0.42 * n1[..., None]) * (0.9 + 0.2 * n2[..., None])
    mortar = np.array([0.30, 0.27, 0.24]) * (0.8 + 0.4 * n2[..., None])
    col = lerp(mortar, col, body)
    col *= shade(blur(height, 1) * S * 1.5, strength=1.0)[..., None]
    # Grime towards the bottom.
    yy = np.linspace(0, 1, h)[:, None, None]
    col *= 1.0 - 0.18 * yy ** 3 * (0.5 + n1[..., None])
    return np.clip(col, 0, 1)


def tex_ashlar(S):
    return stone_blocks(S, 128, 128, [32, 24, 32, 16, 24], 36, 72,
                        (0.78, 0.66, 0.50), (0.05, 0.05, 0.06), 11)


def tex_steps(S):
    # Stair riser: one course of slabs with a worn top lip.
    col = stone_blocks(S, 64, 16, [16], 40, 64, (0.70, 0.62, 0.52), (0.04, 0.04, 0.05), 21, mortar_u=0.8)
    h = col.shape[0]
    lip = np.linspace(1.25, 0.85, h)[:, None, None]
    return np.clip(col * lip, 0, 1)


def tex_fortress(S):
    wu, hu = 128, 128
    h, w = hu * S, wu * S
    pts = jitter_grid(h, w, 5, 3, 0.8, 31)
    # Stretch: stones wider than tall.
    d1, d2, idx = voronoi(h, w, pts)
    e = (d2 - d1) * 0.5
    r = rng(32)
    tint = r.normal(0, 0.06, (len(pts), 3)) + 1
    br = r.uniform(0.75, 1.1, len(pts))
    n1 = fbm(h, w, 1.7, 33)
    n2 = fbm(h, w, 2.8, 34)
    e = e + (fbm(h, w, 1.5, 35) - 0.5) * 3.0 * S
    body = smooth(S * 1.0, S * 4.0, e)
    height = body * (0.6 + 0.4 * n1) + 0.25 * n2 * body
    base = np.array([0.52, 0.49, 0.45])
    col = base * tint[idx] * br[idx][..., None] * (0.75 + 0.5 * n2[..., None])
    moss = np.array([0.30, 0.36, 0.18])
    yy = np.linspace(0, 1, h)[:, None]
    mossmask = np.clip((n1 - 0.55) * 3 + yy * 0.8 - 0.4, 0, 1) * (1 - body * 0.5)
    col = lerp(col, moss, mossmask[..., None] * 0.8)
    mortar = np.array([0.22, 0.21, 0.19]) * (0.7 + 0.6 * n1[..., None])
    col = lerp(mortar, col, body)
    col *= shade(blur(height, 2) * S * 3, 1.0)[..., None]
    return np.clip(col, 0, 1)


def tex_rock(S):
    wu, hu = 128, 64
    h, w = hu * S, wu * S
    strata = fbm(h, w, 2.0, 41, aniso=(0.15, 1.0))
    n = fbm(h, w, 2.4, 42)
    pts = jitter_grid(h, w, 3, 6, 0.9, 43)
    d1, d2, idx = voronoi(h, w, pts)
    crack = smooth(0, S * 2.0, d2 - d1)
    height = 0.6 * strata + 0.3 * n + 0.3 * crack
    col = ramp(0.5 * strata + 0.5 * n, [(0, (0.28, 0.24, 0.20)), (0.5, (0.47, 0.41, 0.33)), (1, (0.62, 0.56, 0.47))])
    col *= (0.6 + 0.4 * crack)[..., None]
    col *= shade(blur(height, 2) * S * 4, 1.0)[..., None]
    # Grass fringe hanging over the top edge.
    yy = np.arange(h)[:, None] / S
    fringe = (yy < 3 + 6 * fbm(h, w, 1.2, 44, aniso=(1, 0.05))) * 1.0
    grass = ramp(fbm(h, w, 2.0, 45), [(0, (0.16, 0.26, 0.08)), (1, (0.40, 0.50, 0.18))])
    col = lerp(col, grass, blur(fringe, 1)[..., None])
    return np.clip(col, 0, 1)


def tex_wood_wall(S):
    wu, hu = 128, 128
    h, w = hu * S, wu * S
    plank = 16 * S
    xx = np.arange(w)[None, :]
    pid = (xx // plank).repeat(h, 0)
    g = grain(h, w, 51, stretch=0.08)
    r = rng(52)
    tone = r.uniform(0.75, 1.15, w // plank + 1)
    col = ramp(g, [(0, (0.28, 0.17, 0.09)), (0.5, (0.46, 0.30, 0.17)), (1, (0.60, 0.42, 0.25))])
    col *= tone[pid][..., None]
    seam = smooth(0, S * 1.2, np.minimum(xx % plank, plank - xx % plank) * np.ones((h, 1)))
    col *= (0.35 + 0.65 * seam)[..., None]
    # Nails at the cross battens.
    yy = np.arange(h)[:, None]
    for by in (16, 112):
        batten = np.abs(yy - by * S) < 5 * S
        col = np.where(batten[..., None], col * 0.82, col)
    return np.clip(col, 0, 1)


# ------------------------------------------------------------- facades ------

WINDOW_LIGHTS = {}


def plaster(h, w, seed, base=(0.86, 0.80, 0.68)):
    n1 = fbm(h, w, 1.6, seed)
    n2 = fbm(h, w, 3.0, seed + 1)
    stain = np.clip((fbm(h, w, 1.3, seed + 2) - 0.6) * 2.5, 0, 1)
    col = np.array(base) * (0.88 + 0.16 * n1[..., None] + 0.06 * n2[..., None])
    col = lerp(col, np.array([0.55, 0.50, 0.40]), stain[..., None] * 0.5)
    return col, n2


def draw_beam(col, height, mask_fn, wood, S):
    m = mask_fn
    col[:] = np.where(m[..., None], wood, col)
    height[:] = np.where(m, 1.0, height)


def window(col, height, S, x0u, y0u, wu, hu, seed, lights, name, arch=False):
    h, w = col.shape[:2]
    x0, y0, x1, y1 = x0u * S, y0u * S, (x0u + wu) * S, (y0u + hu) * S
    yy, xx = np.mgrid[0:h, 0:w]
    inside = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1)
    if arch:
        cx, r = (x0 + x1) / 2, (x1 - x0) / 2
        top = (yy < y0 + r) & ((xx - cx) ** 2 + (yy - (y0 + r)) ** 2 > r * r)
        inside &= ~top
    # Frame / reveal.
    fr = 3 * S
    d = box_dist(h, w, y0, x0, y1, x1)
    frame = inside & (d < fr)
    # Panes: warm interior glow with soft gradient.
    gx = (xx - x0) / max(x1 - x0, 1)
    gy = (yy - y0) / max(y1 - y0, 1)
    glow = 1.0 - 0.55 * ((gx - 0.5) ** 2 + (gy - 0.65) ** 2) * 2
    n = fbm(h, w, 2.0, seed)
    pane = np.stack([1.0 * glow, 0.72 * glow + 0.05 * n, 0.32 * glow + 0.05 * n], -1)
    # Mullions (cross) and leaded diamonds.
    midx, midy = (x0 + x1) / 2, y0 + (y1 - y0) * 0.45
    mull = (np.abs(xx - midx) < 1.2 * S) | (np.abs(yy - midy) < 1.2 * S)
    lead = (np.abs(((xx - x0) + (yy - y0)) % (6 * S) - 3 * S) < 0.25 * S) | \
           (np.abs(((xx - x0) - (yy - y0)) % (6 * S) - 3 * S) < 0.25 * S)
    dark = np.array([0.12, 0.08, 0.05])
    wood = np.array([0.30, 0.19, 0.10])
    col[:] = np.where((inside & ~frame)[..., None], pane, col)
    col[:] = np.where((inside & ~frame & lead)[..., None], pane * 0.55, col)
    col[:] = np.where((inside & ~frame & mull)[..., None], dark, col)
    col[:] = np.where(frame[..., None], wood * (0.7 + 0.5 * n[..., None]), col)
    height[:] = np.where(inside & ~frame, 0.0, height)
    height[:] = np.where(frame, 0.8, height)
    # Sill.
    sill = (xx >= x0 - 2 * S) & (xx < x1 + 2 * S) & (yy >= y1) & (yy < y1 + 3 * S)
    col[:] = np.where(sill[..., None], np.array([0.62, 0.56, 0.46]) * (0.8 + 0.3 * n[..., None]), col)
    height[:] = np.where(sill, 1.0, height)
    lights.append((x0u + wu / 2, y0u + hu * 0.55))


def door(col, height, S, x0u, y0u, wu, hu, seed):
    h, w = col.shape[:2]
    x0, y0, x1, y1 = x0u * S, y0u * S, (x0u + wu) * S, (y0u + hu) * S
    yy, xx = np.mgrid[0:h, 0:w]
    cx, r = (x0 + x1) / 2, (x1 - x0) / 2
    inside = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1)
    inside &= ~((yy < y0 + r) & ((xx - cx) ** 2 + (yy - (y0 + r)) ** 2 > r * r))
    outer = (xx >= x0 - 4 * S) & (xx < x1 + 4 * S) & (yy >= y0 - 4 * S) & (yy < y1)
    outer &= ~((yy < y0 + r) & ((xx - cx) ** 2 + (yy - (y0 + r)) ** 2 > (r + 4 * S) ** 2))
    g = grain(h, w, seed, stretch=0.1)
    planks = ramp(g, [(0, (0.22, 0.12, 0.06)), (1, (0.45, 0.28, 0.14))])
    seam = smooth(0, S, np.abs(((xx - x0) % (8 * S)) - 4 * S) - 3 * S + S)
    planks *= (0.55 + 0.45 * (1 - seam))[..., None]
    stone = np.array([0.66, 0.58, 0.47]) * (0.8 + 0.3 * fbm(h, w, 2, seed + 1)[..., None])
    col[:] = np.where((outer & ~inside)[..., None], stone, col)
    col[:] = np.where(inside[..., None], planks, col)
    iron = np.array([0.10, 0.10, 0.11])
    for by in (y0 + (y1 - y0) * 0.35, y0 + (y1 - y0) * 0.75):
        band = inside & (np.abs(yy - by) < 1.5 * S)
        col[:] = np.where(band[..., None], iron, col)
    ring = inside & (np.abs(np.sqrt((xx - (x1 - 8 * S)) ** 2 + (yy - (y0 + (y1 - y0) * 0.55)) ** 2) - 2.5 * S) < 0.6 * S)
    col[:] = np.where(ring[..., None], np.array([0.55, 0.45, 0.20]), col)
    height[:] = np.where(outer & ~inside, 1.0, height)
    height[:] = np.where(inside, 0.3, height)


def timber_facade(S, seed, variant):
    wu, hu = 256, 192
    h, w = hu * S, wu * S
    lights = []
    col, n2 = plaster(h, w, seed, base=[(0.86, 0.80, 0.68), (0.82, 0.74, 0.62), (0.88, 0.84, 0.74)][variant])
    height = 0.6 + 0.1 * n2
    yy, xx = np.mgrid[0:h, 0:w]
    g = grain(h, w, seed + 5, stretch=0.1)
    gh = grain(h, w, seed + 6, stretch=10.0)
    woodv = ramp(g, [(0, (0.16, 0.10, 0.06)), (1, (0.36, 0.23, 0.13))])
    woodh = ramp(gh, [(0, (0.16, 0.10, 0.06)), (1, (0.36, 0.23, 0.13))])
    floor_y = 96
    if variant == 2:
        # Stone ground floor.
        stone = stone_blocks(S, 256, 96, [24, 24, 24, 24], 30, 60, (0.70, 0.62, 0.50), (0.05, 0.05, 0.06), seed + 9)
        col[floor_y * S:] = stone
        height[floor_y * S:] = 0.9
    bw = 5 * S
    beams_h = [(0, 6), (floor_y - 6, 8), (hu - 6, 6)] if variant != 2 else [(0, 6), (floor_y - 8, 8)]
    for y0, th in beams_h:
        m = (yy >= y0 * S) & (yy < (y0 + th) * S)
        col[m] = woodh[m]
        height[m] = 1.0
    posts = [0, 64, 128, 192] if variant != 1 else [0, 85, 170]
    top_limit = floor_y * S if variant == 2 else h
    for px in posts:
        m = (np.abs(xx - (px * S + bw // 2)) < bw // 2 + 1) & (yy < top_limit)
        col[m] = woodv[m]
        height[m] = 1.0
    # Diagonal braces in window-free panels (pairs form a "man" figure).
    braces = {0: [(192, 256, 1), (64, 128, 0), (64, 128, 1)],
              1: [],
              2: [(0, 30, 0), (226, 256, 1)]}[variant]
    for x0u, x1u, d in braces:
        x0, x1 = x0u * S + bw, x1u * S
        y0, y1 = 6 * S, (floor_y - 6) * S
        t = (xx - x0) / max(x1 - x0, 1)
        line_y = y1 - t * (y1 - y0) if d == 0 else y0 + t * (y1 - y0)
        m = (xx >= x0) & (xx < x1) & (np.abs(yy - line_y) < bw * 0.7) & (yy > y0) & (yy < y1)
        col[m] = woodv[m]
        height[m] = 1.0
    # Windows upstairs.
    if variant == 0:
        window(col, height, S, 20, 22, 34, 44, seed + 20, lights, 'a')
        window(col, height, S, 148, 22, 34, 44, seed + 21, lights, 'b')
        window(col, height, S, 84, 30, 28, 36, seed + 22, lights, 'c')
        door(col, height, S, 150, 116, 48, 76, seed + 23)
        window(col, height, S, 30, 118, 50, 40, seed + 24, lights, 'd', arch=True)
    elif variant == 1:
        window(col, height, S, 22, 24, 40, 46, seed + 20, lights, 'a')
        window(col, height, S, 108, 24, 40, 46, seed + 21, lights, 'b')
        window(col, height, S, 194, 24, 40, 46, seed + 22, lights, 'c')
        door(col, height, S, 26, 112, 50, 80, seed + 23)
        window(col, height, S, 110, 112, 120, 44, seed + 24, lights, 'shop')
    else:
        window(col, height, S, 30, 20, 36, 46, seed + 20, lights, 'a')
        window(col, height, S, 110, 20, 36, 46, seed + 21, lights, 'b')
        window(col, height, S, 190, 20, 36, 46, seed + 22, lights, 'c')
        door(col, height, S, 104, 114, 48, 78, seed + 23)
        window(col, height, S, 30, 120, 40, 40, seed + 24, lights, 'd', arch=True)
        window(col, height, S, 186, 120, 40, 40, seed + 25, lights, 'e', arch=True)
    col *= shade(blur(height, 2) * S * 2.0, 1.0)[..., None]
    # Weathering: rain streaks, damp splash zone, soot under the eaves.
    streak = fbm(h, w, 2.0, seed + 40, aniso=(1.0, 8.0))
    dirt = fbm(h, w, 1.5, seed + 41)
    ry = yy / h
    grime = 0.22 * np.clip((streak - 0.45) * 2.5, 0, 1) + 0.25 * ry ** 4 + 0.18 * np.clip(0.12 - ry, 0, 1) / 0.12
    grime *= 0.6 + 0.8 * dirt
    col *= (1.0 - np.clip(grime, 0, 0.6))[..., None]
    col = lerp(col, col * np.array([0.92, 0.95, 0.85]), np.clip((dirt - 0.6) * 2, 0, 1) * ry)
    return np.clip(col, 0, 1), lights


def tex_facade_a(S):
    c, l = timber_facade(S, 100, 0)
    WINDOW_LIGHTS['SCFACA'] = l
    return c


def tex_facade_b(S):
    c, l = timber_facade(S, 200, 1)
    WINDOW_LIGHTS['SCFACB'] = l
    return c


def tex_facade_c(S):
    c, l = timber_facade(S, 300, 2)
    WINDOW_LIGHTS['SCFACC'] = l
    return c


def tex_facade_upper(S):
    """Upper storeys above the east arcade (upper texture, anchored at the top).

    A full timber storey with lit windows over a jettied beam and a plaster
    band, 256 units tall so it spans from the arcade roof to the sky line."""
    c, l = timber_facade(S, 350, 1)
    h, w = c.shape[:2]
    band, _ = plaster(64 * S, w, 351, base=(0.80, 0.74, 0.62))
    g = grain(64 * S, w, 352, stretch=10.0)
    beam = ramp(g, [(0, (0.14, 0.09, 0.05)), (1, (0.32, 0.20, 0.11))])
    yy = np.arange(64 * S)[:, None]
    band = np.where((yy < 10 * S)[..., None], beam, band)
    band *= (1.0 - 0.35 * np.clip((yy - 40 * S) / (24 * S), 0, 1))[..., None]
    WINDOW_LIGHTS['SCFACU'] = l
    return np.clip(np.concatenate([c, band], 0), 0, 1)


def tex_shopfront(S):
    """Arcade back wall: stone pilasters, lit shop window and door."""
    wu, hu = 128, 128
    h, w = hu * S, wu * S
    col = stone_blocks(S, wu, hu, [16] * 8, 24, 40, (0.72, 0.64, 0.52), (0.04, 0.04, 0.05), 401, mortar_u=0.8)
    height = np.full((h, w), 0.8)
    lights = []
    window(col, height, S, 12, 40, 52, 44, 402, lights, 'shop', arch=True)
    door(col, height, S, 76, 46, 40, 82, 403)
    col *= shade(blur(height, 2) * S * 2.0, 1.0)[..., None]
    WINDOW_LIGHTS['SCSHOP'] = lights
    return np.clip(col, 0, 1)


def tex_gate(S):
    wu, hu = 128, 128
    h, w = hu * S, wu * S
    yy, xx = np.mgrid[0:h, 0:w]
    g = grain(h, w, 501, stretch=0.08)
    col = ramp(g, [(0, (0.20, 0.11, 0.05)), (1, (0.42, 0.26, 0.13))])
    seam = np.abs(((xx) % (12 * S)) - 6 * S) > 5.3 * S
    col = np.where(seam[..., None], col * 0.4, col)
    mid = np.abs(xx - w / 2) < 1.5 * S
    col = np.where(mid[..., None], col * 0.2, col)
    iron = np.array([0.09, 0.09, 0.10])
    for by in (20, 64, 108):
        band = np.abs(yy - by * S) < 3 * S
        col = np.where(band[..., None], iron * (0.8 + 0.4 * fbm(h, w, 2, 502)[..., None]), col)
        for sx in range(6, 128, 12):
            stud = (xx - sx * S) ** 2 + (yy - by * S) ** 2 < (1.6 * S) ** 2
            col = np.where(stud[..., None], np.array([0.35, 0.33, 0.30]), col)
    hgt = 0.5 + 0.5 * seam
    col *= shade(blur(hgt.astype(float), 2) * S * 2, 1.0)[..., None]
    return np.clip(col, 0, 1)


def tex_balustrade(S):
    """Masked mid-texture: stone balustrade (RGBA)."""
    wu, hu = 64, 32
    h, w = hu * S, wu * S
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    n = fbm(h, w, 2.0, 601)
    rail = yy < 5 * S
    base = yy >= h - 4 * S
    lx = (xx % (8 * S)) - 4 * S
    t = (yy - 5 * S) / (h - 9 * S)
    prof = 1.0 * S + 1.6 * S * np.sin(np.clip(t, 0, 1) * np.pi) ** 1.5
    bal = (np.abs(lx) < prof) & ~rail & ~base
    solid = rail | base | bal
    stone = np.array([0.80, 0.73, 0.62]) * (0.8 + 0.3 * n[..., None])
    sh = np.where(bal, 0.7 + 0.5 * np.cos(np.clip(lx / np.maximum(prof, 1), -1, 1) * np.pi / 2), 1.0)
    sh = np.where(rail, np.linspace(1.2, 0.8, h)[:, None] * np.ones((1, w)), sh)
    col = stone * sh[..., None]
    a = solid.astype(float)
    return np.concatenate([np.clip(col, 0, 1), a[..., None]], -1)


# ---------------------------------------------------------------- flats -----

def flat_cobbles(S, seed=701, tone=(0.55, 0.52, 0.48)):
    wu = 64
    h = w = wu * S
    pts = jitter_grid(h, w, 9, 9, 0.85, seed)
    d1, d2, idx = voronoi(h, w, pts)
    e = (d2 - d1) * 0.5
    r = rng(seed + 1)
    tint = (r.normal(0, 0.025, (len(pts), 3)) + 1) * (r.normal(0, 0.06, (len(pts), 1)) + 1)
    br = r.uniform(0.72, 1.12, len(pts))
    n1 = fbm(h, w, 1.8, seed + 2)
    n2 = fbm(h, w, 2.8, seed + 3)
    dome = smooth(0, S * 3.2, e)
    height = dome * (0.8 + 0.2 * n2)
    col = np.array(tone) * tint[idx] * br[idx][..., None] * (0.8 + 0.35 * n2[..., None])
    gap = np.array([0.16, 0.14, 0.12]) * (0.7 + 0.6 * n1[..., None])
    col = lerp(gap, col, smooth(0, S * 1.2, e)[..., None])
    col *= shade(blur(height, 1) * S * 2.5, 1.0)[..., None]
    col *= (0.85 + 0.25 * n1[..., None])
    return np.clip(col, 0, 1)


def flat_flagstone(S, seed=711, tone=(0.66, 0.60, 0.52)):
    wu = 64
    h = w = wu * S
    ids, edge = block_layout(h, w, [32 * S, 32 * S], 24 * S, 44 * S, seed)
    r = rng(seed + 1)
    nb = ids.max() + 1
    tint = (r.normal(0, 0.02, (nb, 3)) + 1) * (r.normal(0, 0.06, (nb, 1)) + 1)
    n1 = fbm(h, w, 1.6, seed + 2)
    n2 = fbm(h, w, 3.0, seed + 3)
    body = smooth(S * 0.5, S * 2.0, edge + (n1 - 0.5) * S)
    col = np.array(tone) * tint[ids] * (0.8 + 0.3 * n2[..., None])
    crack = np.abs(fbm(h, w, 2.2, seed + 4) - 0.5) < 0.006
    col = np.where(crack[..., None], col * 0.6, col)
    col = lerp(np.array([0.2, 0.18, 0.16]), col, body[..., None])
    col *= shade(blur(body * 0.8 + 0.2 * n2, 1) * S * 2, 1.0)[..., None]
    return np.clip(col, 0, 1)


def flat_steptread(S):
    return flat_flagstone(S, seed=721, tone=(0.74, 0.68, 0.58))


def flat_grass(S, seed=731):
    wu = 64
    h = w = wu * S
    n1 = fbm(h, w, 1.5, seed)
    n2 = fbm(h, w, 2.5, seed + 1)
    blades = fbm(h, w, 0.6, seed + 2)
    col = ramp(0.55 * n1 + 0.45 * n2, [(0, (0.12, 0.20, 0.06)), (0.45, (0.24, 0.36, 0.10)),
                                       (0.8, (0.42, 0.48, 0.16)), (1, (0.58, 0.55, 0.26))])
    col *= (0.75 + 0.5 * blades[..., None])
    dirt = np.clip((fbm(h, w, 1.4, seed + 3) - 0.68) * 4, 0, 1)
    col = lerp(col, np.array([0.36, 0.28, 0.18]) * (0.8 + 0.4 * n2[..., None]), dirt[..., None])
    return np.clip(col, 0, 1)


def flat_dirt(S, seed=741):
    wu = 64
    h = w = wu * S
    n1 = fbm(h, w, 1.6, seed)
    n2 = fbm(h, w, 2.8, seed + 1)
    col = ramp(0.6 * n1 + 0.4 * n2, [(0, (0.24, 0.18, 0.12)), (0.6, (0.42, 0.33, 0.22)), (1, (0.55, 0.46, 0.33))])
    pts = jitter_grid(h, w, 14, 14, 1.0, seed + 2)
    d1, d2, idx = voronoi(h, w, pts)
    peb = d1 < S * (0.6 + rng(seed + 3).random(len(pts))[idx] * 1.0)
    col = np.where(peb[..., None], col * 1.25, col)
    col *= shade(blur(peb * 0.6 + 0.4 * n2, 1) * S, 1.0)[..., None]
    return np.clip(col, 0, 1)


def flat_water(S, frame, nframes=4, seed=751):
    wu = 64
    h = w = wu * S
    t = 2 * np.pi * frame / nframes
    caustic = np.zeros((h, w))
    for layer, (n, scale, amp) in enumerate([(14, 1.0, 0.7), (40, 0.6, 0.45)]):
        r = rng(seed + layer * 17)
        base_pts = r.random((n, 2)) * [h, w]
        rad = r.uniform(2, 5, n) * S * scale
        ph = r.random(n) * 2 * np.pi
        pts = [((p[0] + rd * np.sin(t + q)) % h, (p[1] + rd * np.cos(t + q)) % w)
               for p, rd, q in zip(base_pts, rad, ph)]
        d1, d2, _ = voronoi(h, w, pts)
        caustic += amp * np.exp(-((d2 - d1) / (S * 0.9 * scale)) ** 2)
    caustic = blur(caustic, 2)
    # Swell: slow large-scale brightness waves that loop over the frames.
    sw1 = fbm(h, w, 2.4, seed + 3)
    sw2 = fbm(h, w, 2.4, seed + 4)
    swell = np.cos(t) * (sw1 - 0.5) + np.sin(t) * (sw2 - 0.5)
    deep = np.array([0.03, 0.12, 0.16])
    shallow = np.array([0.08, 0.27, 0.31])
    col = lerp(deep, shallow, np.clip(0.5 + swell * 0.9 + 0.3 * (fbm(h, w, 1.6, seed + 9) - 0.5), 0, 1))
    col += caustic[..., None] * np.array([0.10, 0.20, 0.19])
    return np.clip(col, 0, 1)


def flat_planks(S, seed=761):
    wu = 64
    h = w = wu * S
    pw = 8 * S
    yy, xx = np.mgrid[0:h, 0:w]
    g = grain(h, w, seed, stretch=10.0)
    pid = yy // pw
    r = rng(seed + 1)
    tone = r.uniform(0.75, 1.15, h // pw + 1)
    off = r.integers(0, w, h // pw + 1)
    col = ramp(g, [(0, (0.26, 0.16, 0.08)), (0.5, (0.44, 0.29, 0.16)), (1, (0.58, 0.40, 0.23))])
    col *= tone[pid][..., None]
    seam = np.minimum(yy % pw, pw - yy % pw) < 0.6 * S
    butt = np.abs(((xx + off[pid]) % (32 * S))) < 0.6 * S
    col = np.where((seam | butt)[..., None], col * 0.3, col)
    return np.clip(col, 0, 1)


def flat_rooftiles(S, seed=771):
    wu = 64
    h = w = wu * S
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    row = 8 * S
    tw = 8 * S
    rid = (yy // row).astype(int)
    lx = (xx + (rid % 2) * tw / 2) % tw
    ly = yy % row
    dome = np.sin(lx / tw * np.pi) * (ly / row) ** 0.6
    r = rng(seed)
    tint = r.uniform(0.75, 1.15, (h // row + 1, w // tw + 2))
    tid = ((xx + (rid % 2) * tw / 2) // tw).astype(int)
    n = fbm(h, w, 2.4, seed + 1)
    col = np.array([0.58, 0.26, 0.16]) * tint[rid, tid][..., None] * (0.75 + 0.4 * n[..., None])
    col *= (0.35 + 0.75 * dome)[..., None]
    return np.clip(col, 0, 1)


def flat_ceiling(S, seed=781):
    wu = 64
    h = w = wu * S
    yy, xx = np.mgrid[0:h, 0:w]
    base = flat_planks(S, seed)
    beam = (xx % (32 * S)) < 6 * S
    g = grain(h, w, seed + 5, stretch=0.1)
    wood = ramp(g, [(0, (0.14, 0.08, 0.04)), (1, (0.30, 0.19, 0.10))])
    return np.where(beam[..., None], wood, base * 0.75)


def flat_rockground(S, seed=791):
    wu = 64
    h = w = wu * S
    n1 = fbm(h, w, 1.7, seed)
    pts = jitter_grid(h, w, 5, 5, 0.9, seed + 1)
    d1, d2, idx = voronoi(h, w, pts)
    e = smooth(0, S * 2.5, d2 - d1)
    col = ramp(n1, [(0, (0.30, 0.27, 0.23)), (1, (0.55, 0.50, 0.43))]) * (0.5 + 0.5 * e[..., None])
    grass = flat_grass(S, seed + 7)
    m = np.clip((fbm(h, w, 1.3, seed + 3) - 0.5) * 3 + (1 - e) * 0.6, 0, 1)
    col = lerp(col, grass, m[..., None])
    col *= shade(blur(e * 0.7 + n1 * 0.3, 1) * S * 2, 1.0)[..., None]
    return np.clip(col, 0, 1)


# ------------------------------------------------------------------ sky ----

SUN_U = 0.18   # horizontal position of the sun in the panorama (0..1)


def sky_base(wpx, hpx, seed=801):
    """Sunset gradient panorama (no clouds). v=0 is the zenith side, v=1 horizon."""
    v = np.linspace(0, 1, hpx)[:, None] * np.ones((1, wpx))
    u = np.linspace(0, 1, wpx, endpoint=False)[None, :] * np.ones((hpx, 1))
    col = ramp(v, [(0.0, (0.07, 0.07, 0.20)), (0.30, (0.20, 0.14, 0.34)), (0.55, (0.52, 0.24, 0.40)),
                   (0.75, (0.90, 0.40, 0.28)), (0.90, (1.0, 0.62, 0.30)), (1.0, (1.0, 0.82, 0.50))])
    du = np.minimum(np.abs(u - SUN_U), 1 - np.abs(u - SUN_U)) * 4.0
    dv = (1 - v) * 1.4
    d = np.sqrt(du * du + dv * dv)
    glow = np.exp(-d * 3.0) * 0.9 + np.exp(-d * 12) * 0.8
    disc = smooth(0.045, 0.03, d)
    col += glow[..., None] * np.array([1.0, 0.55, 0.25])
    col = lerp(col, np.array([1.0, 0.95, 0.80]), disc[..., None])
    return np.clip(col, 0, 1), d


def sky_clouds(wpx, hpx, seed=811, density=0.55):
    v = np.linspace(0, 1, hpx)[:, None] * np.ones((1, wpx))
    u = np.linspace(0, 1, wpx, endpoint=False)[None, :] * np.ones((hpx, 1))
    n = fbm(hpx, wpx, 2.3, seed, aniso=(4.0, 1.0))
    n2 = fbm(hpx, wpx, 2.6, seed + 1, aniso=(2.5, 1.0))
    c = np.clip((0.65 * n + 0.35 * n2 - (1 - density)) * 3.0, 0, 1)
    # Thin out towards the zenith and horizon.
    c *= smooth(0.05, 0.3, v) * smooth(1.0, 0.75, v)
    du = np.minimum(np.abs(u - SUN_U), 1 - np.abs(u - SUN_U)) * 4.0
    sunside = np.exp(-du * 1.5)
    under = ramp(v, [(0, (0.30, 0.20, 0.38)), (0.6, (0.70, 0.32, 0.36)), (1, (1.0, 0.55, 0.30))])
    lit = np.array([1.0, 0.70, 0.45])
    col = lerp(under * 0.8, lit, (sunside * 0.7 * (1 - n2 * 0.5))[..., None])
    col *= (0.75 + 0.35 * n2[..., None])
    return np.clip(col, 0, 1), c


def tex_sky(S):
    # Sky texture logical size 1024x200 (one full panorama, see sky DED).
    wpx, hpx = 1024 * S, 200 * S
    base, _ = sky_base(wpx, hpx)
    ccol, ca = sky_clouds(wpx, hpx, density=0.42)
    col = lerp(base, ccol, (ca * 0.85)[..., None])
    return col


def tex_sky_clouds(S):
    wpx, hpx = 1024 * S, 200 * S
    ccol, ca = sky_clouds(wpx, hpx, seed=821, density=0.5)
    return np.concatenate([ccol, ca[..., None]], -1)


# --------------------------------------------------------------- registry ---

# name: (kind, width_units, height_units, generator, hires_px_per_unit)
WALLS = {
    'SCASHLR': (128, 128, tex_ashlar, 4),
    'SCSTEPR': (64, 16, tex_steps, 4),
    'SCFORT':  (128, 128, tex_fortress, 4),
    'SCROCK':  (128, 64, tex_rock, 4),
    'SCWOOD':  (128, 128, tex_wood_wall, 4),
    'SCFACA':  (256, 192, tex_facade_a, 4),
    'SCFACB':  (256, 192, tex_facade_b, 4),
    'SCFACC':  (256, 192, tex_facade_c, 4),
    'SCFACU':  (256, 256, tex_facade_upper, 4),
    'SCSHOP':  (128, 128, tex_shopfront, 4),
    'SCGATE':  (128, 128, tex_gate, 4),
    'SCBALU':  (64, 32, tex_balustrade, 8),
    'SCSKY1':  (1024, 200, tex_sky, 2),
    'SCSKY2':  (1024, 200, tex_sky_clouds, 2),
}

FLATS = {
    'SCCOBB': (flat_cobbles, 8),
    'SCFLAG': (flat_flagstone, 8),
    'SCSTEP': (flat_steptread, 8),
    'SCGRAS': (flat_grass, 8),
    'SCDIRT': (flat_dirt, 8),
    'SCPLNK': (flat_planks, 8),
    'SCROOF': (flat_rooftiles, 8),
    'SCCEIL': (flat_ceiling, 8),
    'SCRKGR': (flat_rockground, 8),
    'SCWAT1': (lambda S: flat_water(S, 0), 8),
    'SCWAT2': (lambda S: flat_water(S, 1), 8),
    'SCWAT3': (lambda S: flat_water(S, 2), 8),
    'SCWAT4': (lambda S: flat_water(S, 3), 8),
}
