#!/usr/bin/env python3
"""Rebuild every UZDoom showcase surface texture from CC0 Poly Haven photo scans.

Replaces the old procedural images in pk3/img, pk3/materials/{normal,specular,bright}
and pk3/models/tex (banner, sky panorama).  Nothing is synthesised from noise: each
texture is a resampled / colour-graded Poly Haven photo set (albedo + OpenGL normal +
roughness), and the composite surfaces (half-timbered facades, gables, striped
awnings, trimmed robes, the banner) are photo layers cut through the hand-made layout
masks in tools/cc0/layouts.  The sky dome is the `kiara_8_sunset` HDRI (real
mountains on the horizon, real sun), rotated onto the scene's sun direction.

Usage:  python3 uzdoom/tools/cc0_textures.py          (writes into uzdoom/pk3)
Requires numpy, scipy, Pillow, opencv-python-headless; downloads are cached in
tools/cc0/.cache.  Writes uzdoom/CREDITS-CC0.md.
"""
import os
import sys

import numpy as np
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "cc0"))
import materials as M  # noqa: E402
import polyhaven as ph  # noqa: E402

PK3 = os.path.join(ROOT, "uzdoom", "pk3")
SKY_HDRI = "kiara_8_sunset"
SUN_U = 1137 / 2048.0  # where the dome's sun sits (matches the ZScript light-shaft sun, az 200)


def save(m, name, spec_level=0.6, spec=None):
    ph.to_img(m.alb).save(os.path.join(PK3, "img", name + ".png"))
    ph.to_img(m.nrm).save(os.path.join(PK3, "materials", "normal", name + ".png"))
    s = m.spec_gloss(spec_level)[0] if spec is None else spec
    ph.to_img(s).save(os.path.join(PK3, "materials", "specular", name + ".png"))


# ------------------------------------------------------------------ plain photo surfaces
def plain():
    P = M.photo
    jobs = {
        # name: (Mat, spec level)
        "cobble": (P("cobblestone_floor_03", 512, 256), 0.7),
        "ashlar": (P("castle_wall_slates", 512, 256), 0.4),
        "slab": (P("monastery_stone_floor", 512, 512), 0.6),
        "rooftile": (P("clay_roof_tiles_02", 512, 256), 0.5),
        "planks": (P("wood_planks", 512, 512), 0.4),
        "grass": (P("leafy_grass", 512, 256).graded(sat=1.25, tint=(0.92, 1.0, 0.8)), 0.3),
        "dirt": (P("forest_ground_04", 512, 256), 0.3),
        "rock": (P("rock_face_03", 512, 512), 0.4),
        "iron": (P("rusty_metal_05", 256, 256).graded(sat=0.15).graded(recolor=c((50, 45, 42)), metal=0.6), 0.6),
        "bronze": (P("rusty_metal_03", 256, 256).graded(sat=0.6).graded(recolor=c((150, 112, 60)), metal=1.0), 0.8),
        "crate": (P("weathered_planks", 256, 256).graded(recolor=c((113, 83, 51))), 0.4),
        "bark": (P("bark_brown_01", 256, 256).graded(recolor=c((78, 60, 44))), 0.3),
        "skin": (P("cotton_jersey", 128, 128).graded(recolor=c((154, 114, 89))), 0.3),
    }
    for name, (m, lvl) in jobs.items():
        print("  ", name)
        save(m, name, lvl)


def c(rgb):
    return tuple(v / 255.0 for v in rgb)


def leaf_layer(size, tile):
    """RGBA tile cut from the leaf side of the tree_small_02 model atlas (the right
    side of that atlas is mip padding).  Alpha = leaf vs. black background."""
    atl = ph.model_tex("tree_small_02", "leaves", "diff", 1024)[:430, :430]
    rgba = np.dstack([atl, np.clip((atl.max(-1) - 0.06) * 10, 0, 1)])
    return M.tile_to(M.resize(rgba, (tile, tile)), (size, size), tile)


def foliage():
    """Leaf mass: Poly Haven leaf-litter photo recoloured to living green, with the
    tree_small_02 leaf atlas photo layered on top."""
    base = M.photo("forest_leaves_03", 256, 128).graded(recolor=c((22, 38, 12)))
    leaves = leaf_layer(256, 256)
    a = leaves[..., 3:]
    out = base.alb * (1 - a) + leaves[..., :3] * 0.75 * a
    m = M.Mat(out, base.nrm, base.h, base.rough)
    save(m, "foliage", 0.35)


def water():
    """River-bed photo graded to deep teal for the fountain basin floor seen through
    the reflective surface; normals from the sand_02 ripple scan."""
    bed = M.photo("ganges_river_pebbles", 512, 512).graded(recolor=c((24, 61, 64)), sat=0.7)
    rip = M.photo("sand_02", 512, 256)
    m = M.Mat(bed.alb, rip.nrm, rip.h, np.full(rip.h.shape, 0.05, np.float32))
    save(m, "water", spec=np.full(bed.alb.shape, 0.8, np.float32))


# ------------------------------------------------------------------ composites
PLASTER = {  # colour of each street's limewash, kept from the original palette
    0: ("plastered_wall", (198, 183, 148)),
    1: ("yellow_plaster", (191, 152, 103)),
    2: ("red_plaster_weathered", (197, 162, 147)),
}
FACADES = ["facd0", "facd1", "facd2", "facw0", "facw1", "facw2", "facw3", "facw4", "facw5"]


def plaster(variant, size):
    asset, col = PLASTER[variant]
    return M.photo(asset, size, 256).graded(recolor=c(col))


def timber(labels, lab, size):
    """Beams: vertical-grain photo on posts, the same photo rotated on rails/braces."""
    v = M.photo("weathered_planks", size, 128).graded(recolor=c((62, 40, 24)))
    h = M.photo("weathered_planks", size, 128, rot=1).graded(recolor=c((62, 40, 24)))
    mask = labels == lab
    vert = ndi.binary_opening(mask, structure=np.ones((15, 1)))
    hor = mask & ~vert
    out = M.composite(np.where(vert, 1, np.where(hor, 2, 0)), {1: v, 2: h})
    return out


def facade(name, variant):
    L = M.layout(name)
    H, W = L.shape
    size = (W, H)
    wood = timber(L, 1, size)
    mats = {
        0: plaster(variant, size),
        1: wood,
        2: None,  # shutters: fitted per shutter below
        3: M.photo("rough_linen", size, 64).graded(recolor=c((255, 176, 82)), gain=1.0),   # lit curtain behind glass
        4: M.photo("rough_linen", size, 64).graded(recolor=c((26, 27, 38))),                # unlit window
        5: M.photo("dark_wooden_planks", size, 64).graded(gain=0.45),                       # glazing bars
        6: M.photo("monastery_stone_floor", size, 128),                                     # sills, door arch
        7: M.photo("castle_wall_slates", size, 128).graded(gain=0.85),                      # stone plinth
        8: None,
    }
    m = M.composite(L, mats, relief={0: 0, 1: 1.0, 2: 0.6, 3: -0.8, 4: -0.8, 5: -0.4, 6: 0.8, 7: 0.5, 8: -0.3})
    shutter = lambda w, h: M.fitted("wood_shutter", (w, h)).graded(recolor=c((40, 70, 52)))
    door = lambda w, h: M.fitted("rough_pine_door", (w, h)).graded(recolor=c((78, 48, 28)))
    M.paste_components(m, L, 2, shutter)
    M.paste_components(m, L, 8, door)
    # glass is glossy, everything else keeps its photo roughness
    m.rough[(L == 3) | (L == 4)] = 0.08
    save(m, name, 0.5)
    bright = os.path.join(PK3, "materials", "bright", name + ".png")
    lit = L == 3
    if os.path.exists(bright):  # brightmaps exist (and are referenced in GLDEFS) for lit facades only
        b = M.lum(m.alb)
        b = np.where(lit, np.clip(b / max(1e-3, b[lit].max()) * 1.1, 0, 1), 0.0)
        ph.to_img(np.dstack([b] * 3)).save(bright)


def gable(i):
    name = "gable%d" % i
    L = M.layout(name)
    size = (L.shape[1], L.shape[0])
    m = M.composite(L, {0: plaster(i, size), 1: timber(L, 1, size)}, relief={0: 0, 1: 1.0})
    save(m, name, 0.4)


STRIPES = {
    # name: {label: (asset, colour)}  (label 0 = the lighter stripe in the layout)
    "cloth0": {0: ("rough_linen", (190, 179, 152)), 1: ("velour_velvet", (123, 22, 17))},
    "cloth1": {0: ("rough_linen", (188, 172, 121)), 1: ("denim_fabric", (26, 49, 100))},
    "cloth2": {0: ("waffle_pique_cotton", (182, 140, 56)), 1: ("poly_wool_herringbone", (44, 78, 33))},
    "robe0": {0: ("waffle_pique_cotton", (147, 122, 73)), 1: ("poly_wool_herringbone", (68, 50, 79))},
    "robe1": {0: ("waffle_pique_cotton", (143, 119, 71)), 1: ("rough_linen", (55, 70, 48))},
    "robe2": {0: ("waffle_pique_cotton", (145, 121, 72)), 1: ("fabric_leather_01", (101, 67, 40))},
}


def textiles():
    for name, parts in STRIPES.items():
        L = M.layout(name)
        size = (L.shape[1], L.shape[0])
        mats = {k: M.photo(a, size, 128).graded(recolor=c(col)) for k, (a, col) in parts.items()}
        m = M.composite(L, mats, relief={0: 0.3, 1: 0.0}, bevel=1.5)
        print("  ", name)
        save(m, name, 0.25)


def banner():
    L = M.layout("banner")
    size = (L.shape[1], L.shape[0])
    m = M.composite(L, {0: M.photo("velour_velvet", size, 128).graded(recolor=c((128, 18, 22))),
                        1: M.photo("waffle_pique_cotton", size, 64).graded(recolor=c((214, 160, 58))),
                        2: M.photo("velour_velvet", size, 128).graded(recolor=c((128, 18, 22)))},
                    relief={0: 0.0, 1: 0.5, 2: 0.0}, bevel=1.5)
    a = ph.to_img(np.dstack([m.alb, (L != 2).astype(np.float32)]), "RGBA")
    a.save(os.path.join(PK3, "models", "tex", "banner.png"))
    ph.to_img(m.nrm).save(os.path.join(PK3, "materials", "normal", "banner.png"))


def sky():
    e, ex = M.sky_equirect(SKY_HDRI, 2048, 1024, sun_u_target=SUN_U, warmth=(1.06, 1.0, 0.92))
    ph.to_img(e).save(os.path.join(PK3, "models", "tex", "skypan.png"))
    print("   sky exposure %.3f" % ex)


def main():
    for d in ("img", "materials/normal", "materials/specular", "materials/bright", "models/tex"):
        os.makedirs(os.path.join(PK3, d), exist_ok=True)
    print("plain photo materials")
    plain()
    foliage()
    water()
    print("facades / gables")
    for i, n in enumerate(FACADES):
        print("  ", n)
        facade(n, i % 3)
    for i in range(3):
        gable(i)
    print("textiles")
    textiles()
    banner()
    print("sky")
    sky()
    ph.write_credits(os.path.join(ROOT, "uzdoom", "CREDITS-CC0.md"), "UZDoom showcase - CC0 photo sources")


if __name__ == "__main__":
    main()
