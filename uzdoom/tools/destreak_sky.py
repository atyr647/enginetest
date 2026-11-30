#!/usr/bin/env python3
"""Remove the vertical streak artefacts baked into the UZDoom showcase sky panorama.

The equirectangular dusk panorama (pk3/models/tex/skypan.png, also patched into the SCSKY
texture) has bright vertical smears in the band between the stars and the horizon. The clean
sky there is a smooth glow that only fades with horizontal distance from the sun, so each row
of the band is rebuilt from a symmetric, monotonically non-increasing (outward from the sun)
profile, which drops every bump. Stars above the band and the mountain silhouette at the
horizon are left untouched; the band edges are feathered into the original image.

Usage:  python3 tools/destreak_sky.py [path/to/skypan.png]
Requires numpy and Pillow.
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(HERE, '..', 'pk3', 'models', 'tex', 'skypan.png')

# band to rebuild, as fractions of the image height (equator = horizon at 0.5)
BAND_TOP, BAND_BOTTOM, FEATHER, FEATHER_BOTTOM = 0.14, 0.468, 0.03, 0.005


def box_blur(a, r, axis):
    if r <= 0:
        return a
    k = np.ones(2 * r + 1) / (2 * r + 1)
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r, r)
    p = np.pad(a, pad, mode='edge')
    return np.apply_along_axis(lambda v: np.convolve(v, k, mode='valid'), axis, p)


def destreak(img):
    a = img.astype(np.float64)
    h, w, _ = a.shape
    lum = a.mean(axis=2)
    horizon = int(h * 0.5)
    # sun: brightest point just above the horizon
    win = lum[horizon - h // 16:horizon]
    sy, sx = np.unravel_index(win.argmax(), win.shape)
    sy += horizon - h // 16

    y0, y1 = int(h * BAND_TOP), int(h * BAND_BOTTOM)
    half = w // 2
    d = np.arange(half + 1)
    right = (sx + d) % w
    left = (sx - d) % w
    cols = np.arange(w)
    dist = np.minimum((cols - sx) % w, (sx - cols) % w)
    out = a.copy()
    for y in range(y0, y1):
        prof = np.minimum(a[y, right], a[y, left])            # symmetric about the sun
        prof = np.minimum.accumulate(prof, axis=0)             # non-increasing outward
        prof = box_blur(prof, max(1, w // 256), axis=0)
        out[y] = prof[dist]
    out[y0:y1] = box_blur(out[y0:y1], max(1, h // 256), axis=0)

    # feather the band edges back into the untouched image
    f, fb = max(1, int(h * FEATHER)), max(1, int(h * FEATHER_BOTTOM))
    for y in range(y0, y1):
        t = min(1.0, (y - y0) / f, (y1 - 1 - y) / fb)
        out[y] = a[y] * (1 - t) + out[y] * t
    return np.clip(out + 0.5, 0, 255).astype(np.uint8), (sx, sy)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    img = np.asarray(Image.open(path).convert('RGB'))
    fixed, sun = destreak(img)
    Image.fromarray(fixed).save(path, optimize=True)
    print('destreaked %s (%dx%d, sun at %d,%d)' % (path, img.shape[1], img.shape[0], sun[0], sun[1]))


if __name__ == '__main__':
    main()
