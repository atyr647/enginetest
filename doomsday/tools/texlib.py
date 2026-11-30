"""Procedural texture primitives (own code, MIT). All noise is tileable."""
import numpy as np


def rng(seed):
    return np.random.default_rng(seed)


def norm01(a):
    a = a - a.min()
    m = a.max()
    return a / m if m > 0 else a


def fbm(h, w, beta=2.0, seed=0, aniso=(1.0, 1.0), lowcut=0.0):
    """Tileable 1/f^beta noise via FFT, normalised to 0..1."""
    r = rng(seed)
    noise = r.standard_normal((h, w))
    F = np.fft.fft2(noise)
    fy = np.fft.fftfreq(h)[:, None] * h * aniso[1]
    fx = np.fft.fftfreq(w)[None, :] * w * aniso[0]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    amp = 1.0 / f ** (beta / 2.0)
    if lowcut > 0:
        amp *= 1.0 - np.exp(-(f / lowcut) ** 2)
    amp[0, 0] = 0
    out = np.real(np.fft.ifft2(F * amp))
    return norm01(out)


def lerp(a, b, t):
    t = np.asarray(t)
    if t.ndim == 2 and (np.ndim(a) in (1, 3) or np.ndim(b) in (1, 3)):
        t = t[..., None]
    return a + (b - a) * t


def ramp(t, stops):
    """Map scalar field t (0..1) through colour stops [(pos, (r,g,b)), ...]."""
    t = np.clip(t, 0, 1)
    out = np.zeros(t.shape + (3,))
    pos = [s[0] for s in stops]
    cols = [np.array(s[1], dtype=float) for s in stops]
    for i in range(len(stops) - 1):
        a, b = pos[i], pos[i + 1]
        m = (t >= a) & (t <= b)
        k = ((t - a) / max(b - a, 1e-6))[m][:, None]
        out[m] = cols[i] + (cols[i + 1] - cols[i]) * k
    out[t < pos[0]] = cols[0]
    out[t > pos[-1]] = cols[-1]
    return out


def voronoi(h, w, points, wrap=True):
    """Return (d1, d2, idx) distance to nearest and 2nd nearest point (pixel units)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d1 = np.full((h, w), 1e9, np.float32)
    d2 = np.full((h, w), 1e9, np.float32)
    idx = np.zeros((h, w), np.int32)
    for i, (py, px) in enumerate(points):
        dy = np.abs(yy - py)
        dx = np.abs(xx - px)
        if wrap:
            dy = np.minimum(dy, h - dy)
            dx = np.minimum(dx, w - dx)
        d = np.sqrt(dx * dx + dy * dy)
        closer = d < d1
        d2 = np.where(closer, d1, np.minimum(d2, d))
        idx = np.where(closer, i, idx)
        d1 = np.where(closer, d, d1)
    return d1, d2, idx


def jitter_grid(h, w, ny, nx, jitter, seed):
    r = rng(seed)
    pts = []
    for j in range(ny):
        for i in range(nx):
            py = (j + 0.5 + (r.random() - 0.5) * jitter) * h / ny
            px = (i + 0.5 + (r.random() - 0.5) * jitter) * w / nx
            pts.append((py % h, px % w))
    return pts


def shade(height, strength=2.0, light=(-0.6, -0.7, 0.6)):
    """Lambert-ish relief shading factor from a heightmap (tileable gradients)."""
    gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * 0.5
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * 0.5
    n = np.stack([-gx * strength, -gy * strength, np.ones_like(height)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    L = np.array(light, float)
    L /= np.linalg.norm(L)
    d = (n * L).sum(-1)
    flat = L[2]
    return np.clip(0.55 + 0.45 * (d - flat) / (1 - flat) + 0.45, 0.25, 1.6)


def normal_map(height, strength=4.0):
    gy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * 0.5
    gx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * 0.5
    n = np.stack([-gx * strength, gy * strength, np.ones_like(height)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return (n * 0.5 + 0.5)


def blur(a, r=1):
    out = a.copy()
    for _ in range(r):
        out = (out + np.roll(out, 1, 0) + np.roll(out, -1, 0) + np.roll(out, 1, 1) + np.roll(out, -1, 1)) / 5.0
    return out


def box_dist(h, w, y0, x0, y1, x1):
    """Signed-ish distance inside a rectangle (positive inside), pixel units."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return np.minimum.reduce([yy - y0, y1 - yy, xx - x0, x1 - xx])


def downsample(img, factor):
    """Area-average downsample by integer factor."""
    if factor == 1:
        return img
    h, w = img.shape[:2]
    rest = img.shape[2:]
    return img.reshape(h // factor, factor, w // factor, factor, *rest).mean(axis=(1, 3))


def to8(img):
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
