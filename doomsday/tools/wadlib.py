"""Minimal WAD reader/writer and Doom graphic encoders (own code, MIT)."""
import struct

import numpy as np


def read_wad(path):
    with open(path, 'rb') as f:
        data = f.read()
    ident, count, diroff = struct.unpack_from('<4sii', data, 0)
    lumps = []
    for i in range(count):
        pos, size, name = struct.unpack_from('<ii8s', data, diroff + 16 * i)
        lumps.append((name.rstrip(b'\0').decode('ascii', 'replace'), data[pos:pos + size]))
    return lumps


def find_lump(lumps, name):
    for n, d in reversed(lumps):
        if n.upper() == name.upper():
            return d
    raise KeyError(name)


class Wad:
    def __init__(self):
        self.lumps = []

    def add(self, name, data=b''):
        assert len(name) <= 8, name
        self.lumps.append((name.upper(), bytes(data)))

    def write(self, path):
        body = bytearray()
        directory = bytearray()
        offset = 12
        for name, data in self.lumps:
            directory += struct.pack('<ii8s', offset + len(body), len(data), name.encode('ascii'))
            body += data
        header = struct.pack('<4sii', b'PWAD', len(self.lumps), 12 + len(body))
        with open(path, 'wb') as f:
            f.write(header + body + directory)


def load_palette(iwad_lumps):
    pal = find_lump(iwad_lumps, 'PLAYPAL')[:768]
    return np.frombuffer(pal, dtype=np.uint8).reshape(256, 3).astype(np.int32)


def quantize(rgb, palette, exclude=(247,)):
    """Map an (h, w, 3) uint8 image to palette indices (nearest colour, light dithering)."""
    h, w, _ = rgb.shape
    pal = palette.copy()
    for e in exclude:
        pal[e] = (100000, 100000, 100000)
    px = rgb.reshape(-1, 3).astype(np.int32)
    out = np.empty(len(px), dtype=np.uint8)
    step = 8192
    for i in range(0, len(px), step):
        chunk = px[i:i + step]
        # Perceptual-ish weighting.
        d = ((chunk[:, None, :] - pal[None, :, :]) ** 2 * np.array([3, 4, 2])).sum(-1)
        out[i:i + step] = d.argmin(1)
    return out.reshape(h, w)


def doom_picture(indices, alpha=None, left=0, top=0):
    """Encode palette indices (h, w) into the Doom patch/picture format."""
    h, w = indices.shape
    assert h <= 254, 'tall patches unsupported'
    if alpha is None:
        alpha = np.ones((h, w), dtype=bool)
    header = struct.pack('<HHhh', w, h, left, top)
    columns = []
    for x in range(w):
        col = bytearray()
        y = 0
        while y < h:
            if not alpha[y, x]:
                y += 1
                continue
            start = y
            while y < h and alpha[y, x] and y - start < 128:
                y += 1
            run = indices[start:y, x]
            col += bytes([start, len(run), 0]) + bytes(run.tolist()) + b'\0'
        col += b'\xff'
        columns.append(bytes(col))
    offs = []
    pos = len(header) + 4 * w
    for c in columns:
        offs.append(pos)
        pos += len(c)
    return header + struct.pack('<%dI' % w, *offs) + b''.join(columns)


def pnames_lump(names):
    return struct.pack('<i', len(names)) + b''.join(n.upper().encode().ljust(8, b'\0') for n in names)


def read_pnames(data):
    n = struct.unpack_from('<i', data, 0)[0]
    return [data[4 + 8 * i:12 + 8 * i].rstrip(b'\0').decode('ascii', 'replace').upper() for i in range(n)]


def texture1_lump(textures):
    """textures: list of (name, width, height, [(patch_index, ox, oy), ...])"""
    count = len(textures)
    blobs = []
    for name, w, h, patches in textures:
        b = struct.pack('<8siHHiH', name.upper().encode().ljust(8, b'\0'), 0, w, h, 0, len(patches))
        for pidx, ox, oy in patches:
            b += struct.pack('<hhhhh', ox, oy, pidx, 1, 0)
        blobs.append(b)
    head = struct.pack('<i', count)
    offs = []
    pos = 4 + 4 * count
    for b in blobs:
        offs.append(pos)
        pos += len(b)
    return head + struct.pack('<%di' % count, *offs) + b''.join(blobs)
