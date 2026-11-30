#!/usr/bin/env python3
"""Fetch CC0 Poly Haven textures / HDRIs and load them as numpy arrays.

polyhaven.com itself is not reachable from the build sandbox, so assets are
pulled from the byte-identical GitHub mirror at github.com/zuujis-cc0
(one repo per Poly Haven category, each with a MANIFEST.tsv listing
path / size / sha256 / original dl.polyhaven.org URL).  Every download is
verified against the manifest sha256 before use.

All Poly Haven assets are CC0 (https://polyhaven.com/license).  Downloads are
cached in tools/cc0/.cache (gitignored); only derived, engine-sized images are
committed.
"""
import hashlib
import os
import sys
import urllib.request

import numpy as np
from PIL import Image

RAW = "https://raw.githubusercontent.com/zuujis-cc0/{repo}/main/{path}"
CACHE = os.environ.get("CC0_CACHE", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache"))

TEX_CATS = (
    ["stone"] + ["stone-%d" % i for i in range(2, 6)]
    + ["wood"] + ["wood-%d" % i for i in range(2, 5)]
    + ["brick-and-block"] + ["brick-and-block-%d" % i for i in range(2, 5)]
    + ["ground-and-terrain"] + ["ground-and-terrain-%d" % i for i in range(2, 6)]
    + ["textiles-and-leather", "textiles-and-leather-2", "textiles-and-leather-3"]
    + ["metal", "ceramic", "organic", "plastic-and-rubber", "asphalt-and-bitumen", "paper-and-card"]
    + ["concrete"] + ["concrete-%d" % i for i in range(2, 5)]
)
HDRI_CATS = ["mountains-and-hills", "pure-skies", "coast-and-water", "fields-and-countryside"]
MODEL_CATS = ["nature", "nature-2", "nature-3", "nature-4", "nature-5", "lighting"]

_index = None
USED = {}  # asset -> original polyhaven URL(s) actually used (for credits)


def _get(url, dst):
    tmp = dst + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "enginetest-cc0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(tmp, dst)


def _manifest(repo):
    p = os.path.join(CACHE, "manifests", repo + ".tsv")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        _get(RAW.format(repo=repo, path="MANIFEST.tsv"), p)
    out = {}
    with open(p, encoding="utf-8") as f:
        next(f)
        for line in f:
            c = line.rstrip("\n").split("\t")
            if len(c) >= 5:
                out[c[0]] = (int(c[1]), c[2], c[4])
    return out


def _load_index():
    global _index
    if _index is None:
        _index = {}
        for cat in TEX_CATS:
            repo = "polyhaven-textures-" + cat
            for path, meta in _manifest(repo).items():
                _index[path] = (repo, meta)
        for cat in HDRI_CATS:
            repo = "polyhaven-hdris-" + cat
            for path, meta in _manifest(repo).items():
                _index[path] = (repo, meta)
        for cat in MODEL_CATS:
            repo = "polyhaven-models-" + cat
            for path, meta in _manifest(repo).items():
                _index[path] = (repo, meta)
    return _index


def fetch_path(path):
    idx = _load_index()
    if path not in idx:
        raise KeyError("not in Poly Haven mirror manifests: " + path)
    repo, (size, sha, src) = idx[path]
    dst = os.path.join(CACHE, repo, path)
    ok = os.path.exists(dst) and os.path.getsize(dst) == size
    if ok:
        ok = hashlib.sha256(open(dst, "rb").read()).hexdigest() == sha
    if not ok:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        print("  fetch", path, file=sys.stderr)
        _get(RAW.format(repo=repo, path=path), dst)
        h = hashlib.sha256(open(dst, "rb").read()).hexdigest()
        if h != sha:
            os.remove(dst)
            raise IOError("sha256 mismatch for %s" % path)
    USED.setdefault(path.split("/")[0], set()).add(src)
    return dst


def tex_path(asset, kind, res="1k"):
    """kind: diff | nor_gl | rough | ao | disp | arm"""
    idx = _load_index()
    for ext in ("jpg", "png"):
        p = "%s/%s/%s_%s_%s.%s" % (asset, res, asset, kind, res, ext)
        if p in idx:
            return fetch_path(p)
    raise KeyError("%s has no %s map at %s" % (asset, kind, res))


def model_tex(asset, part, kind="diff", size=None, res="1k", mode="RGB"):
    """Load a texture map shipped with a Poly Haven model (e.g. a leaf atlas)."""
    stem = asset + ("_" + part if part else "")
    path = "%s/%s/textures/%s_%s_%s.jpg" % (asset, res, stem, kind, res)
    im = Image.open(fetch_path(path)).convert(mode)
    if size is not None:
        im = im.resize((size, size) if isinstance(size, int) else size, Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def has_map(asset, kind, res="1k"):
    idx = _load_index()
    return any("%s/%s/%s_%s_%s.%s" % (asset, res, asset, kind, res, e) in idx for e in ("jpg", "png"))


def tex(asset, kind="diff", size=None, res="1k", mode="RGB"):
    """Load a texture map as float32 array in [0,1] (HxWxC, or HxW for mode L)."""
    im = Image.open(tex_path(asset, kind, res)).convert(mode)
    if size is not None:
        if isinstance(size, int):
            size = (size, size)
        im = im.resize(size, Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def hdri(name, res="2k"):
    """Load an equirectangular HDRI as linear float32 RGB (HxWx3)."""
    import cv2  # opencv reads Radiance .hdr

    p = fetch_path("%s/%s_%s.hdr" % (name, name, res))
    a = cv2.imread(p, cv2.IMREAD_UNCHANGED)
    if a is None:
        raise IOError("could not decode " + p)
    return a[:, :, ::-1].astype(np.float32).copy()


def to_img(a, mode=None):
    a = np.clip(a, 0.0, 1.0)
    return Image.fromarray((a * 255.0 + 0.5).astype(np.uint8), mode)


def write_credits(path, title):
    with open(path, "w", encoding="utf-8") as f:
        f.write("# %s\n\n" % title)
        f.write("All photo textures and sky panoramas are CC0 assets from Poly Haven\n")
        f.write("(https://polyhaven.com, license: https://polyhaven.com/license), fetched via the\n")
        f.write("sha256-verified GitHub mirror https://github.com/zuujis-cc0 by tools/cc0/polyhaven.py.\n\n")
        f.write("| asset | source files |\n|---|---|\n")
        for a in sorted(USED):
            f.write("| [%s](https://polyhaven.com/a/%s) | %s |\n" % (a, a, " ".join(
                "`%s`" % s.rsplit("/", 1)[-1] for s in sorted(USED[a]))))
