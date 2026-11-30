#!/usr/bin/env python3
"""Photo-only material building blocks shared by the FTEQW and UZDoom asset tools.

Everything here starts from CC0 Poly Haven photo scans (albedo, OpenGL normal,
roughness, displacement) fetched by polyhaven.py.  The only operations applied
are resampling/tiling, colour grading (exposure / tint / saturation), and
compositing several photos together through hand-authored layout masks
(tools/cc0/layouts/*.png: which pixel of a facade is plaster, beam, shutter,
window pane, ...).  No noise or procedural pattern generators are used.

Sky panoramas come from Poly Haven HDRIs: rotated so the photographed sun sits
where each engine's sun light is, tone-mapped to LDR, and (optionally) with the
lower hemisphere replaced by a dimmed mirror image of the sky so the far
distance reads as a calm lake instead of the HDRI's tripod-level foreground.
"""
import math
import os

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import polyhaven as ph

HERE = os.path.dirname(os.path.abspath(__file__))
LAYOUTS = os.path.join(HERE, "layouts")


# ------------------------------------------------------------------ helpers
def lum(a):
    return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722


def resize(a, size):
    """Resize HxW[xC] float array to size=(W,H)."""
    if a.ndim == 2:
        return np.asarray(Image.fromarray(a.astype(np.float32), "F").resize(size, Image.LANCZOS))
    return np.dstack([resize(a[..., c], size) for c in range(a.shape[2])])


def tile_to(a, size, tile_px, offset=(0, 0)):
    """Resample one photo tile to tile_px square and repeat/crop it to size=(W,H)."""
    t = resize(a, (tile_px, tile_px))
    w, h = size
    ny = (h + offset[1]) // tile_px + 2
    nx = (w + offset[0]) // tile_px + 2
    reps = (ny, nx) + (1,) * (t.ndim - 2)
    big = np.tile(t, reps)
    return big[offset[1]:offset[1] + h, offset[0]:offset[0] + w]


def rot_normal(n, k):
    """Rotate a [0,1]-encoded tangent-space normal map image by k*90 deg CCW."""
    k %= 4
    n = np.rot90(n, k)
    x, y, z = n[..., 0] * 2 - 1, n[..., 1] * 2 - 1, n[..., 2]
    for _ in range(k):
        x, y = -y, x
    return np.dstack([x * 0.5 + 0.5, y * 0.5 + 0.5, z])


def blend_normals(base, detail, strength=1.0):
    """Whiteout blend of two [0,1] normal maps."""
    a = base * 2 - 1
    b = detail * 2 - 1
    b[..., :2] *= strength
    n = np.dstack([a[..., 0] + b[..., 0], a[..., 1] + b[..., 1], a[..., 2] * np.maximum(b[..., 2], 1e-3)])
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def normal_from_height(h, strength):
    """Tangent-space normal (OpenGL / G-up) from a height field (used for layout bevels only)."""
    gy, gx = np.gradient(h)
    n = np.dstack([-gx * strength, gy * strength, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * 0.5 + 0.5


def saturate(a, s):
    l = lum(a)[..., None]
    return l + (a - l) * s


# ------------------------------------------------------------------ materials
class Mat:
    """alb: HxWx3 sRGB [0,1]; nrm: HxWx3 [0,1] GL normal; h: HxW [0,1]; rough: HxW [0,1]; metal: HxW."""

    def __init__(self, alb, nrm, h, rough, metal=None):
        self.alb, self.nrm, self.h, self.rough = alb, nrm, h, rough
        self.metal = np.zeros_like(h) if metal is None else metal

    @property
    def size(self):
        return self.alb.shape[1], self.alb.shape[0]

    def graded(self, gain=1.0, tint=None, sat=1.0, recolor=None, rough_add=0.0, metal=None):
        a = self.alb
        if recolor is not None:
            m = a.reshape(-1, 3).mean(0)
            a = a * (np.array(recolor, np.float32) / np.maximum(m, 1e-3))
        if sat != 1.0:
            a = saturate(a, sat)
        if tint is not None:
            a = a * np.array(tint, np.float32)
        a = np.clip(a * gain, 0, 1)
        r = np.clip(self.rough + rough_add, 0.02, 1.0)
        mt = self.metal if metal is None else np.full_like(self.h, metal)
        return Mat(a, self.nrm, self.h, r, mt)

    def spec_gloss(self, level=0.5):
        """(specular RGB, gloss) derived from the photo roughness (and metalness)."""
        g = 1.0 - self.rough
        dielectric = np.dstack([g * g * level] * 3)
        metallic = self.alb * g[..., None]
        spec = dielectric * (1 - self.metal[..., None]) + metallic * self.metal[..., None]
        return np.clip(spec, 0, 1), np.clip(g, 0, 1)


def photo(asset, size=512, tile_px=None, rot=0, res="1k", offset=(0, 0), nrm_strength=1.0):
    """Load a Poly Haven texture set as a Mat of size (W,H) (int -> square)."""
    if isinstance(size, int):
        size = (size, size)
    if tile_px is None:
        tile_px = max(size)
    alb = ph.tex(asset, "diff", res=res)
    nrm = ph.tex(asset, "nor_gl", res=res)
    rough = ph.tex(asset, "rough", res=res, mode="L") if ph.has_map(asset, "rough", res) else np.full(alb.shape[:2], 0.8, np.float32)
    h = ph.tex(asset, "disp", res=res, mode="L") if ph.has_map(asset, "disp", res) else lum(alb)
    if rot:
        alb, rough, h = np.rot90(alb, rot), np.rot90(rough, rot), np.rot90(h, rot)
        nrm = rot_normal(nrm, rot)
    if nrm_strength != 1.0:
        flat = np.zeros_like(nrm)
        flat[..., :2] = 0.5
        flat[..., 2] = 1.0
        nrm = blend_normals(flat, nrm, nrm_strength)
    t = lambda a: tile_to(np.ascontiguousarray(a), size, tile_px, offset)
    nrm = t(nrm)
    nrm = nrm * 2 - 1
    nrm /= np.maximum(np.linalg.norm(nrm, axis=-1, keepdims=True), 1e-6)
    return Mat(np.clip(t(alb), 0, 1), nrm * 0.5 + 0.5, np.clip(t(h), 0, 1), np.clip(t(rough), 0, 1))


def fitted(asset, box, rot=0, res="1k"):
    """A whole photo (e.g. a door) stretched into box=(W,H)."""
    m = photo(asset, (1024, 1024), 1024, rot=rot, res=res)
    return Mat(resize(m.alb, box), resize(m.nrm, box), resize(m.h, box), resize(m.rough, box))


def layout(name):
    return np.asarray(Image.open(os.path.join(LAYOUTS, name + ".png")))


def composite(labels, mats, relief=None, bevel=3.0, blur=1.2):
    """Fill each label region with its Mat.  `relief` maps label -> relative height,
    used to bevel the borders between regions (beams standing proud of plaster,
    window panes recessed) so the joins catch light."""
    H, W = labels.shape
    alb = np.zeros((H, W, 3), np.float32)
    nrm = np.zeros((H, W, 3), np.float32)
    h = np.zeros((H, W), np.float32)
    rough = np.ones((H, W), np.float32)
    metal = np.zeros((H, W), np.float32)
    for lab, m in mats.items():
        if m is None:
            continue
        sel = labels == lab
        if not sel.any():
            continue
        if isinstance(m, tuple):  # (Mat, (x0, y0)) placed at an offset (fitted photo)
            m, (x0, y0) = m
            ys, xs = np.nonzero(sel)
            src = lambda a: a[ys - y0, xs - x0]
        else:
            ys, xs = np.nonzero(sel)
            src = lambda a: a[ys, xs]
        alb[ys, xs] = src(m.alb)
        nrm[ys, xs] = src(m.nrm)
        h[ys, xs] = src(m.h)
        rough[ys, xs] = src(m.rough)
        metal[ys, xs] = src(m.metal)
    if relief:
        rel = np.zeros((H, W), np.float32)
        for lab, v in relief.items():
            rel[labels == lab] = v
        rel = ndi.gaussian_filter(rel, blur)
        nrm = blend_normals(normal_from_height(rel, bevel), nrm)
        h = np.clip(h * 0.35 + (rel - rel.min()) / max(1e-6, np.ptp(rel)) * 0.65, 0, 1)
    return Mat(alb, nrm, h, rough, metal)


def box_of(mask):
    ys, xs = np.nonzero(mask)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def per_component(labels, lab, make):
    """Place a separately fitted photo into every connected region of `lab`
    (e.g. one door photo per doorway).  make(w, h) -> Mat."""
    comp, n = ndi.label(labels == lab)
    out = []
    for i in range(1, n + 1):
        x0, y0, x1, y1 = box_of(comp == i)
        out.append((comp == i, make(x1 - x0, y1 - y0), (x0, y0)))
    return out


def paste_components(base, labels, lab, make):
    for sel, m, (x0, y0) in per_component(labels, lab, make):
        ys, xs = np.nonzero(sel)
        base.alb[ys, xs] = m.alb[ys - y0, xs - x0]
        base.nrm[ys, xs] = blend_normals(base.nrm[ys, xs][None], m.nrm[ys - y0, xs - x0][None])[0]
        base.rough[ys, xs] = m.rough[ys - y0, xs - x0]
    return base


# ------------------------------------------------------------------ sky
def sky_equirect(name, width, height, sun_u_target=None, exposure=None, res="2k",
                 below="mirror", warmth=(1.0, 1.0, 1.0), lake=(0.30, 0.36, 0.42)):
    """Tone-mapped LDR equirect (horizon at v=0.5) from a Poly Haven HDRI.

    sun_u_target: horizontal position (0..1) the HDRI's brightest pixel (the sun)
    is rotated to.  below="mirror" replaces the lower hemisphere by a dimmed,
    softened reflection of the sky (a calm lake reaching the horizon)."""
    hdr = ph.hdri(name, res)
    H, W = hdr.shape[:2]
    l = lum(hdr)
    sy, sx = np.unravel_index(np.argmax(ndi.uniform_filter(l, 5)), l.shape)
    if sun_u_target is not None:
        hdr = np.roll(hdr, int(round(sun_u_target * W - sx)), axis=1)
    sky = hdr[: H // 2]
    if exposure is None:
        band = lum(sky[int(H * 0.30):int(H * 0.48)])
        exposure = 0.32 / max(1e-4, float(np.median(band)))
    x = hdr * exposure * np.array(warmth, np.float32)
    # filmic-ish shoulder; keeps the sun disc white-hot while the sky stays saturated
    x = x / (1.0 + x / 6.0)
    x = 1.0 - np.exp(-x * 1.1)
    ldr = np.clip(x, 0, 1) ** (1 / 2.2)
    if below == "mirror":
        top = ldr[: H // 2]
        refl = top[::-1]
        refl = ndi.gaussian_filter(refl, (2.5, 1.2, 0))
        depth = np.linspace(0, 1, H - H // 2)[:, None, None]
        fres = 0.55 * np.exp(-depth * 5.0) + 0.12          # brighter grazing reflection at the horizon
        water = np.array(lake, np.float32) * (1 - depth * 0.6)
        bottom = refl * fres + water * (1 - fres) * 0.6
        ldr = np.concatenate([top, bottom], 0)
    out = resize(ldr.astype(np.float32), (width, height))
    return np.clip(out, 0, 1), exposure


def equirect_lookup(equi, dirs, yaw0_u, yaw0_deg):
    """Sample an equirect (horizon at v=0.5) along world directions (Quake axes:
    x fwd, y left, z up).  u increases clockwise seen from above; yaw0_u is the u at
    which Quake yaw yaw0_deg lies."""
    H, W = equi.shape[:2]
    yaw = np.degrees(np.arctan2(dirs[..., 1], dirs[..., 0]))
    el = np.degrees(np.arcsin(np.clip(dirs[..., 2], -1, 1)))
    u = (yaw0_u - (yaw - yaw0_deg) / 360.0) % 1.0
    v = 0.5 - el / 180.0
    px = u * W - 0.5
    py = np.clip(v * H - 0.5, 0, H - 1)
    out = np.zeros(dirs.shape[:-1] + (3,), np.float32)
    for c in range(3):
        out[..., c] = ndi.map_coordinates(equi[..., c], [py, px], order=1, mode="grid-wrap")
    return out
