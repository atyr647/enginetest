#!/usr/bin/env python3
"""Procedural particle sprites for game/particles/showcase.cfg.

Writes GAMEDIR/textures/particles/{flame,smoke,glow,spark,droplet,mist}.png (RGBA, premultiplied-friendly
soft shapes; colour is white so the particle scripts tint them).
"""
import argparse
import os

import numpy as np
from PIL import Image


N = 128


def grid(n=N):
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    return (x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1


def noise(n, scale, seed):
    rng = np.random.default_rng(seed)
    acc = np.zeros((n, n), np.float32)
    amp = 1.0
    for o in range(5):
        k = int(scale * 2 ** o)
        g = rng.random((k + 1, k + 1)).astype(np.float32)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((n, n), Image.BICUBIC)
        acc += amp * (np.asarray(im, np.float32) / 255.0)
        amp *= 0.5
    acc -= acc.min()
    return acc / max(acc.max(), 1e-6)


def save(path, rgb, a):
    a = np.clip(a, 0, 1)
    rgba = np.dstack([np.clip(rgb, 0, 1)] * 3 + [a]) if np.ndim(rgb) == 2 else np.dstack([np.clip(rgb, 0, 1), a])
    Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), "RGBA").save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="game dir")
    a = ap.parse_args()
    d = os.path.join(a.out, "textures", "particles")
    os.makedirs(d, exist_ok=True)
    x, y = grid()
    r = np.sqrt(x * x + y * y)

    # flame tongue: teardrop, brighter core, wispy noise edge
    n = noise(N, 3, 1)
    yy = (y + 1) / 2  # 0 top .. 1 bottom
    width = 0.15 + 0.55 * np.clip(yy, 0, 1) ** 0.7
    shape = 1 - np.clip(np.abs(x) / width, 0, 1)
    shape *= np.clip((yy - 0.02) * 3, 0, 1) * np.clip((1.0 - yy) * 4, 0, 1)
    shape = np.clip(shape * (0.6 + 0.8 * n), 0, 1) ** 1.3
    core = np.exp(-((x / 0.25) ** 2 + ((yy - 0.7) / 0.25) ** 2))
    save(os.path.join(d, "flame.png"), np.clip(shape + core, 0, 1), np.clip(shape * 1.2, 0, 1))

    # smoke puff: lumpy noise ball
    n = noise(N, 4, 2)
    ball = np.clip(1 - r, 0, 1) ** 1.5
    save(os.path.join(d, "smoke.png"), 0.75 + 0.25 * n, np.clip(ball * (0.35 + 0.9 * n) - 0.08, 0, 1))

    # soft glow dot (embers, fireflies, coronas)
    g = np.exp(-(r / 0.28) ** 2) + 0.35 * np.exp(-(r / 0.6) ** 2)
    save(os.path.join(d, "glow.png"), np.ones_like(r), np.clip(g, 0, 1) * np.clip(1 - r, 0, 1))

    # spark streak (for texturedspark)
    s = np.exp(-(x / 0.18) ** 2) * np.clip(1 - np.abs(y), 0, 1)
    save(os.path.join(d, "spark.png"), np.ones_like(r), np.clip(s, 0, 1))

    # water droplet: bright rim highlight on a faint body
    body = np.clip(1 - r / 0.8, 0, 1)
    hl = np.exp(-(((x + 0.25) / 0.18) ** 2 + ((y + 0.25) / 0.18) ** 2))
    save(os.path.join(d, "droplet.png"), np.clip(0.7 + hl, 0, 1), np.clip(body ** 0.7 * 0.55 + hl * 0.6, 0, 1))

    # mist: very soft wide noise blob
    n = noise(N, 2, 3)
    m = np.clip(1 - r, 0, 1) ** 2 * (0.5 + 0.5 * n)
    save(os.path.join(d, "mist.png"), np.ones_like(r), np.clip(m, 0, 1))
    print("particle sprites ->", d)


if __name__ == "__main__":
    main()
