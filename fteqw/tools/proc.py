"""Small procedural-texture toolkit (numpy only). All output is original work."""
import numpy as np
from PIL import Image


def rng(seed):
    return np.random.default_rng(seed)


def _fade(t):
    return t * t * t * (t * (t * 6 - 15) + 10)


def value_noise(size, period, seed):
    """Tileable value noise in [0,1]; `period` lattice cells across the image."""
    r = rng(seed)
    lat = r.random((period, period))
    coords = np.arange(size) * period / size
    i0 = np.floor(coords).astype(int)
    f = _fade(coords - i0)
    i1 = (i0 + 1) % period
    i0 = i0 % period
    fy, fx = np.meshgrid(f, f, indexing="ij")
    a = lat[np.ix_(i0, i0)]
    b = lat[np.ix_(i0, i1)]
    c = lat[np.ix_(i1, i0)]
    d = lat[np.ix_(i1, i1)]
    top = a + (b - a) * fx
    bot = c + (d - c) * fx
    return top + (bot - top) * fy


def fbm(size, period, octaves, seed, gain=0.5):
    total = np.zeros((size, size))
    amp, norm = 1.0, 0.0
    for o in range(octaves):
        p = period * (2 ** o)
        if p > size:
            break
        total += amp * value_noise(size, p, seed + o * 101)
        norm += amp
        amp *= gain
    return total / norm


def ridged(size, period, octaves, seed):
    n = fbm(size, period, octaves, seed)
    return 1.0 - np.abs(n * 2 - 1)


def voronoi(size, cells, seed, jitter=0.85):
    """Tileable Worley noise. Returns (F1, F2, cell_id) with distances in cell units."""
    r = rng(seed)
    pts = 0.5 + (r.random((cells, cells, 2)) - 0.5) * jitter
    ids = r.random((cells, cells))
    coords = (np.arange(size) + 0.5) * cells / size
    py, px = np.meshgrid(coords, coords, indexing="ij")
    cy = np.floor(py).astype(int)
    cx = np.floor(px).astype(int)
    f1 = np.full((size, size), 1e9)
    f2 = np.full((size, size), 1e9)
    cid = np.zeros((size, size))
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            ny = cy + dy
            nx = cx + dx
            wy = ny % cells
            wx = nx % cells
            fpy = ny + pts[wy, wx, 0]
            fpx = nx + pts[wy, wx, 1]
            d = np.sqrt((py - fpy) ** 2 + (px - fpx) ** 2)
            closer = d < f1
            f2 = np.where(closer, f1, np.minimum(f2, d))
            cid = np.where(closer, ids[wy, wx], cid)
            f1 = np.where(closer, d, f1)
    return f1, f2, cid


def blur(img, radius=1):
    out = img.copy()
    for _ in range(radius):
        out = (out + np.roll(out, 1, 0) + np.roll(out, -1, 0) + np.roll(out, 1, 1) + np.roll(out, -1, 1)) / 5.0
    return out


def normal_from_height(h, strength):
    """Tangent-space normal map (OpenGL convention, +Y up in texture)."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5 * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5 * strength
    nx = -dx
    ny = dy
    nz = np.ones_like(h)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / l, ny / l, nz / l], -1)


def lerp(a, b, t):
    t = np.asarray(t)
    if np.ndim(a) and np.ndim(t) == 2 and np.ndim(a) == 1:
        t = t[..., None]
    if np.ndim(t) == 2:
        t = t[..., None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def to8(a):
    return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)


def save_rgb(path, rgb):
    Image.fromarray(to8(rgb), "RGB").save(path, optimize=True)


def save_rgba(path, rgb, a):
    Image.fromarray(np.dstack([to8(rgb), to8(a)]), "RGBA").save(path, optimize=True)


def save_l(path, a):
    Image.fromarray(to8(a), "L").save(path, optimize=True)
