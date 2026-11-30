#!/usr/bin/env python3
"""Procedural dusk skybox (6 cube faces, Quake/Q2 face convention) + scrolling cloud layers."""
import argparse
import math
import os
import numpy as np
import proc as P

SUN_YAW = 200.0  # degrees, Quake yaw of the direction *towards* the sun
SUN_ELEV = 9.0  # degrees above horizon


def sun_dir():
    y, e = math.radians(SUN_YAW), math.radians(SUN_ELEV)
    return np.array([math.cos(e) * math.cos(y), math.cos(e) * math.sin(y), math.sin(e)])


def sample(tex, u, v):
    """Bilinear, wrapping sample of a 2D array at continuous texel coords."""
    h, w = tex.shape
    u = u % w
    v = v % h
    x0 = np.floor(u).astype(int)
    y0 = np.floor(v).astype(int)
    fx = u - x0
    fy = v - y0
    x1 = (x0 + 1) % w
    y1 = (y0 + 1) % h
    a = tex[y0, x0] * (1 - fx) + tex[y0, x1] * fx
    b = tex[y1, x0] * (1 - fx) + tex[y1, x1] * fx
    return a * (1 - fy) + b * fy


def face_dirs(face, n):
    c = (np.arange(n) + 0.5) / n
    vv, uu = np.meshgrid(c, c, indexing="ij")
    s = 2 * uu - 1
    t = 1 - 2 * vv
    one = np.ones_like(s)
    # rt=+x, lf=-x, bk=+y, ft=-y, up=+z, dn=-z (see gl_warp.c st_to_vec)
    if face == "rt":
        d = (one, -s, t)
    elif face == "lf":
        d = (-one, s, t)
    elif face == "bk":
        d = (s, one, t)
    elif face == "ft":
        d = (-s, -one, t)
    elif face == "up":
        d = (-t, -s, one)
    else:
        d = (t, -s, -one)
    d = np.stack(d, -1)
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def sky_colour(d, cloud_tex, cloud_tex2):
    sd = sun_dir()
    dz = d[..., 2]
    el = np.arcsin(np.clip(dz, -1, 1))
    cs = np.clip((d * sd).sum(-1), -1, 1)
    az_close = np.clip(cs * 0.5 + 0.5, 0, 1) ** 2

    horizon = P.lerp(np.array([0.75, 0.42, 0.50]), np.array([1.6, 0.78, 0.30]), az_close)
    mid = P.lerp(np.array([0.34, 0.30, 0.58]), np.array([1.05, 0.52, 0.48]), az_close ** 1.2)
    zenith = np.array([0.10, 0.15, 0.38])
    t1 = P.smoothstep(0.0, 0.25, el)
    t2 = P.smoothstep(0.15, 1.2, el)
    col = P.lerp(P.lerp(horizon, mid, t1), zenith, t2)

    pos = np.clip(cs, 0, 1)
    glow = (pos ** 6) * 0.45 + (pos ** 48) * 1.4 + (pos ** 600) * 4.0
    col = col + glow[..., None] * np.array([1.0, 0.62, 0.30])
    disc = P.smoothstep(math.cos(math.radians(1.6)), math.cos(math.radians(1.2)), cs)
    col = P.lerp(col, np.array([3.0, 2.4, 1.6]), disc)

    # clouds on a virtual plane
    up = np.maximum(dz, 0.0)
    k = 1.0 / (up + 0.06)
    u = d[..., 0] * k * 300.0
    v = d[..., 1] * k * 300.0
    dens = sample(cloud_tex, u, v)
    dens2 = sample(cloud_tex2, u * 2.3 + 77, v * 2.3 + 31)
    cov = P.smoothstep(0.44, 0.72, dens * 0.75 + dens2 * 0.25)
    # self-shadowing: look a little toward the sun on the cloud plane
    sx, sy = sd[0], sd[1]
    dens_s = sample(cloud_tex, u + sx * 18, v + sy * 18)
    lit = np.clip((dens - dens_s) * 6.0 + 0.5, 0, 1)
    fade = P.smoothstep(0.01, 0.12, dz)
    cov = cov * fade
    under = P.lerp(np.array([0.36, 0.24, 0.38]), np.array([0.80, 0.38, 0.36]), az_close)
    rim = P.lerp(np.array([1.25, 0.62, 0.62]), np.array([2.4, 1.25, 0.55]), az_close)
    ccol = P.lerp(under, rim, lit * (0.4 + 0.6 * az_close))
    ccol = P.lerp(ccol, np.array([0.30, 0.26, 0.45]), t2 * 0.5)
    col = P.lerp(col, ccol, cov)

    # faint stars in the darker eastern zenith
    r = P.rng(5)
    star = sample(r.random((1024, 1024)) ** 400, u * 3, v * 3) * (1 - cov) * P.smoothstep(0.5, 1.2, el) * (1 - az_close) * 1.2
    col = col + star[..., None]

    # below the horizon: haze
    below = P.smoothstep(0.0, -0.25, dz)
    haze = P.lerp(np.array([0.62, 0.40, 0.40]), np.array([0.22, 0.16, 0.20]), below)
    col = np.where((dz < 0)[..., None], P.lerp(horizon * 0.8, haze, P.smoothstep(0, -0.08, dz)), col)
    return col


def tonemap(c):
    return 1.0 - np.exp(-c * 1.35)


def cloud_layer(seed, coverage, tint):
    n = P.fbm(512, 4, 7, seed)
    a = P.smoothstep(coverage, coverage + 0.25, n)
    s = P.fbm(512, 8, 5, seed + 1)
    rgb = P.lerp(np.array(tint) * 0.6, np.array(tint), s)
    return rgb, a * 0.7


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=1024)
    a = ap.parse_args()
    envdir = os.path.join(a.out, "gfx", "env")
    os.makedirs(envdir, exist_ok=True)
    cloud = P.fbm(1024, 4, 8, 42)
    cloud2 = P.fbm(1024, 8, 6, 43)
    for face in ("rt", "bk", "lf", "ft", "up", "dn"):
        print("sky face", face)
        d = face_dirs(face, a.size)
        col = tonemap(sky_colour(d, cloud, cloud2))
        # gentle dither to avoid banding in the gradient
        col = col + (P.rng(hash(face) % 1000).random(col.shape) - 0.5) / 255.0
        P.save_rgb(os.path.join(envdir, "dusk_%s.png" % face), col ** (1 / 1.0))
    sdir = os.path.join(a.out, "textures", "sky")
    os.makedirs(sdir, exist_ok=True)
    rgb, al = cloud_layer(70, 0.55, [1.0, 0.70, 0.62])
    P.save_rgba(os.path.join(sdir, "clouds1.png"), rgb, al)
    rgb, al = cloud_layer(80, 0.62, [0.95, 0.62, 0.70])
    P.save_rgba(os.path.join(sdir, "clouds2.png"), rgb, al * 0.8)


if __name__ == "__main__":
    main()
