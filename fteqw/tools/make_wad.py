#!/usr/bin/env python3
"""Packs the 128px qbsp stand-in textures into a WAD2 so ericw-tools qbsp knows texture sizes.

The BSP is compiled with -notex, so only names/sizes matter; the engine loads the
high-resolution replacements (textures/NAME.png + _norm/_gloss/_luma) at runtime.
"""
import argparse
import glob
import os
import struct
from PIL import Image


def palette_from(images):
    strip = Image.new("RGB", (64 * len(images), 64))
    for i, im in enumerate(images):
        strip.paste(im.resize((64, 64)), (64 * i, 0))
    pal_img = strip.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    pal = pal_img.getpalette()[:255 * 3]
    pal += [0] * (255 * 3 - len(pal))
    pal += [159, 91, 83]  # index 255: transparent colour in Quake palettes
    ref = Image.new("P", (1, 1))
    ref.putpalette(pal)
    return ref


def miptex(name, im, ref):
    w, h = im.size
    out = bytearray()
    header = struct.pack("<16sII4I", name.encode()[:15], w, h, 0, 0, 0, 0)
    offs = []
    data = bytearray()
    pos = 40
    for m in range(4):
        mw, mh = max(1, w >> m), max(1, h >> m)
        q = im.resize((mw, mh), Image.LANCZOS).quantize(palette=ref, dither=Image.Dither.NONE)
        offs.append(pos + len(data))
        data += q.tobytes()
    header = struct.pack("<16sII4I", name.encode()[:15], w, h, *offs)
    out += header + data
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="dir containing <name>.png stand-ins")
    ap.add_argument("--out", required=True, help="output .wad path")
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.src, "*.png")))
    images = [(os.path.splitext(os.path.basename(f))[0], Image.open(f).convert("RGB")) for f in files]
    ref = palette_from([im for _, im in images])
    lumps = []
    for name, im in images:
        lumps.append((name, miptex(name, im, ref)))
    body = bytearray()
    dirents = []
    pos = 12
    for name, data in lumps:
        dirents.append(struct.pack("<iiibbh16s", pos, len(data), len(data), 0x44, 0, 0, name.encode()[:15]))
        body += data
        pos += len(data)
    with open(a.out, "wb") as f:
        f.write(struct.pack("<4sii", b"WAD2", len(lumps), pos))
        f.write(body)
        f.write(b"".join(dirents))
    print("wad: %d textures -> %s" % (len(lumps), a.out))


if __name__ == "__main__":
    main()
