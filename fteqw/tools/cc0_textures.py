#!/usr/bin/env python3
"""Every FTEQW showcase surface, model skin and the skybox from CC0 Poly Haven photo scans.

Replaces the former procedural texture/sky generators and the texture half of
gen_models.py (run with --notex).  No noise synthesis: each material is a resampled / colour-graded
Poly Haven texture set (albedo, OpenGL normal, displacement -> height, roughness ->
gloss).  Patterned surfaces (awning stripes, leaded windows, the heraldic banner,
paper-lantern ribs) are photo fabrics/woods cut through simple geometric masks.
The skybox is the `kiara_8_sunset` HDRI (real mountain range, real sun) rotated onto
the map's sun yaw, with a mirrored calm lake below the horizon that continues the
map's own reflective lake.

Writes into <gamedir>:
  textures/NAME.png, NAME_norm.png (normal + height alpha), NAME_gloss.png (spec + gloss alpha),
  NAME_luma.png (emissive, optional);   models/*.png (same layout);   gfx/env/dusk_*.png
and 128px stand-ins into <qbsptex>/textures for qbsp.
"""
import argparse
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "cc0"))
sys.path.insert(0, HERE)
import materials as M  # noqa: E402
import polyhaven as ph  # noqa: E402
from gen_map import SUN_YAW  # noqa: E402

S = 512
NOMINAL = 128
SKY_HDRI = "kiara_8_sunset"
SKY_FACE = 1024


def c(rgb):
    return tuple(v / 255.0 for v in rgb)


def P(asset, size=S, tile=None, **kw):
    return M.photo(asset, size, tile or (size if isinstance(size, int) else max(size)), **kw)


def save_mat(path_noext, m, spec_level=0.5, luma=None, alpha=None, spec=None, gloss=None):
    s, g = m.spec_gloss(spec_level)
    if spec is not None:
        s = spec
    if gloss is not None:
        g = gloss
    if alpha is None:
        ph.to_img(m.alb).save(path_noext + ".png")
    else:
        ph.to_img(np.dstack([m.alb, alpha])).save(path_noext + ".png")
    ph.to_img(np.dstack([m.nrm, m.h])).save(path_noext + "_norm.png")
    ph.to_img(np.dstack([s, g])).save(path_noext + "_gloss.png")
    if luma is not None:
        ph.to_img(luma).save(path_noext + "_luma.png")


# ------------------------------------------------------------------ masks (geometry, not texture)
def stripes(size, n=8):
    xx = np.mgrid[0:size, 0:size][1] / size
    return (np.floor(xx * n) % 2).astype(np.uint8)


def window_mask(size=S):
    yy, xx = np.mgrid[0:size, 0:size] / size
    frame = np.minimum(np.minimum(xx, 1 - xx), np.minimum(yy, 1 - yy)) < 0.07
    gx, gy = (xx * 4) % 1.0, (yy * 6) % 1.0
    lead = (np.minimum(gx, 1 - gx) < 0.035) | (np.minimum(gy, 1 - gy) < 0.03)
    return np.where(frame, 1, np.where(lead, 2, 0)).astype(np.uint8)  # 0 glass, 1 frame, 2 lead


def banner_mask(W=256, H=640):
    """Heraldic layout of the old banner: gold border, sun-in-splendour, chevron."""
    yy, xx = np.mgrid[0:H, 0:W]
    u, v = xx / W, yy / H
    gold = (np.minimum(u, 1 - u) < 0.07) | (v < 0.04)
    gold |= (np.abs(np.minimum(u, 1 - u) - 0.095) < 0.008) & (v > 0.06)
    du, dv = u - 0.5, (v - 0.33) * H / W
    rr = np.hypot(du, dv)
    ang = np.arctan2(dv, du)
    gold |= ((rr < 0.30) & (np.cos(ang * 12) > 0.55) & (rr > 0.18)) | (rr < 0.16)
    chev = (np.abs(np.abs(u - 0.5) * 0.9 - (v - 0.58)) < 0.045) & (v > 0.5) & (v < 0.92)
    gold |= chev
    return gold.astype(np.uint8)


# ------------------------------------------------------------------ world materials
def world_materials():
    lin_warm = lambda: P("rough_linen", S, 128).graded(recolor=c((255, 190, 110)))
    mats = {
        "cobble": (P("cobblestone_floor_03", S, 512), 0.6),
        "flagstone": (P("monastery_stone_floor", S, 512), 0.5),
        "stonewall": (P("castle_wall_slates", S, 512), 0.4),
        "plaster": (P("plastered_wall", S, 512).graded(recolor=c((172, 160, 132))), 0.3),
        "timber": (P("dark_wooden_planks", S, 512), 0.4),
        "planks": (P("wood_planks", S, 512), 0.4),
        "rooftile": (P("clay_roof_tiles_02", S, 512), 0.5),
        "slate": (P("roof_slates_02", S, 512), 0.6),
        "grass": (P("leafy_grass", S, 512).graded(sat=1.2, tint=(0.95, 1.0, 0.85)), 0.3),
        "rock": (P("rock_face_03", S, 512), 0.4),
        "dirt": (P("forest_ground_04", S, 512), 0.3),
        "iron": (P("rusty_metal_05", S, 512).graded(sat=0.15).graded(recolor=c((52, 48, 45)), metal=0.6), 0.6),
        "marble": (P("marble_01", S, 512).graded(gain=0.7), 0.7),
        "bronze": (P("rusty_metal_03", S, 512).graded(sat=0.6).graded(recolor=c((150, 112, 60)), metal=1.0), 0.8),
    }
    out = {k: (m, lvl, None) for k, (m, lvl) in mats.items()}

    cloths = {
        "cloth_red": (("velour_velvet", (150, 24, 18)), ("rough_linen", (205, 192, 158))),
        "cloth_blue": (("denim_fabric", (28, 52, 118)), ("rough_linen", (205, 192, 160))),
        "cloth_green": (("poly_wool_herringbone", (34, 92, 40)), ("waffle_pique_cotton", (196, 172, 98))),
        "cloth_gold": (("waffle_pique_cotton", (190, 134, 34)), ("velour_velvet", (110, 26, 60))),
    }
    st = stripes(S)
    for name, ((a1, c1), (a2, c2)) in cloths.items():
        m = M.composite(st, {0: P(a1, S, 256).graded(recolor=c(c1)), 1: P(a2, S, 256).graded(recolor=c(c2))},
                        relief={0: 0.0, 1: 0.3}, bevel=1.5)
        out[name] = (m, 0.2, None)

    wm = window_mask()
    glass = lin_warm()
    m = M.composite(wm, {0: glass.graded(gain=0.35), 1: P("dark_wooden_planks", S, 256),
                         2: P("rusty_metal_05", S, 256).graded(sat=0.1, gain=0.4)},
                    relief={0: -0.6, 1: 1.0, 2: 0.4})
    m.rough[wm == 0] = 0.08
    luma = np.where((wm == 0)[..., None], glass.alb * 0.95, 0.0)
    out["window"] = (m, 0.5, luma)

    # canal / lake water: dark teal river-bed scan seen through altwater's refraction,
    # surface ripples from the sand_02 ripple scan
    bed = P("ganges_river_pebbles", S, 512).graded(recolor=c((22, 52, 58)), sat=0.7)
    rip = P("sand_02", S, 512, nrm_strength=0.6)
    out["water_plaza"] = (M.Mat(bed.alb, rip.nrm, rip.h, np.full(rip.h.shape, 0.02, np.float32)), 1.0, None)

    glow = P("rough_linen", S, 256).graded(recolor=c((255, 170, 80)))
    out["glow"] = (glow, 0.0, glow.alb)
    return out


def write_world(texdir, qdir):
    for name, (m, lvl, luma) in world_materials().items():
        print("material", name)
        save_mat(os.path.join(texdir, name), m, lvl, luma=luma)
        small = Image.fromarray((np.clip(m.alb, 0, 1) * 255 + 0.5).astype(np.uint8)).resize((NOMINAL, NOMINAL), Image.LANCZOS)
        qname = ("*" + name) if name.startswith("water") else name
        small.save(os.path.join(qdir, qname + ".png"))
    for special in ("sky_dusk", "clip", "trigger", "skip", "caulk"):
        Image.new("RGB", (NOMINAL, NOMINAL), (90, 90, 120)).save(os.path.join(qdir, special + ".png"))


# ------------------------------------------------------------------ model skins
def write_models(mdir):
    o = lambda n: os.path.join(mdir, n)
    print("model skins")
    save_mat(o("barrel_wood"), P("wooden_barrel", S, 512, rot=1), 0.4)
    save_mat(o("iron_band"), P("rusty_metal_05", 256, 256).graded(sat=0.15).graded(recolor=c((48, 44, 42)), metal=0.6), 0.6)

    bm = banner_mask()
    W, H = 256, 640
    ban = M.composite(bm, {0: P("velour_velvet", (W, H), 256).graded(recolor=c((112, 14, 16))),
                           1: P("waffle_pique_cotton", (W, H), 96).graded(recolor=c((222, 168, 60)), metal=0.0)},
                      relief={0: 0.0, 1: 0.6}, bevel=1.5)
    sg = np.where((bm == 1)[..., None], ban.alb * 0.6, 0.05)
    save_mat(o("banner_cloth"), ban, spec=sg, gloss=np.where(bm == 1, 0.55, 0.15))

    save_mat(o("tree_bark"), P("bark_brown_01", S, 512), 0.3)
    atl = ph.model_tex("tree_small_02", "leaves", "diff", 1024)[:430, :430]
    atn = ph.model_tex("tree_small_02", "leaves", "nor_gl", 1024)[:430, :430]
    atl, atn = M.resize(atl, (S, S)), M.resize(atn, (S, S))
    a = np.clip((atl.max(-1) - 0.06) * 10, 0, 1)
    leaves = M.Mat(atl * 0.85, atn, M.lum(atl), np.full(a.shape, 0.6, np.float32))
    save_mat(o("tree_leaves"), leaves, 0.4, alpha=a)

    save_mat(o("armillary_bronze"), P("rusty_metal_03", S, 512).graded(sat=0.6).graded(recolor=c((150, 110, 58)), metal=1.0), 0.8)
    gold = P("rusty_metal_03", S, 512).graded(sat=0.8).graded(recolor=c((205, 152, 60)), metal=1.0, rough_add=-0.35)
    save_mat(o("armillary_gold"), gold, 0.9)

    # villager clothing: wool tunic with a woven gold hem band near v = 0.93..0.97
    yy = np.mgrid[0:S, 0:S][0] / S
    hem = ((yy > 0.93) & (yy < 0.97)).astype(np.uint8)
    tunic = M.composite(hem, {0: P("poly_wool_herringbone", S, 256).graded(recolor=c((40, 58, 80))),
                              1: P("waffle_pique_cotton", S, 64).graded(recolor=c((160, 118, 40)))},
                        relief={0: 0.0, 1: 0.4}, bevel=1.5)
    save_mat(o("figure_cloth"), tunic, 0.2)
    save_mat(o("figure_cloak"), P("poly_wool_herringbone", S, 256).graded(recolor=c((104, 50, 24))), 0.2)
    save_mat(o("figure_skin"), P("cotton_jersey", 256, 256).graded(recolor=c((176, 124, 96))), 0.3)
    save_mat(o("figure_leather"), P("fabric_leather_01", 256, 256).graded(recolor=c((64, 38, 20))), 0.5)
    save_mat(o("lantern_wood"), P("dark_wooden_planks", 128, 128), 0.3)

    # oiled-paper lantern shade: linen scan, bamboo ribs/seams from the wood scan
    yy, xx = np.mgrid[0:256, 0:256] / 256.0
    ribs = (np.abs(((yy * 7) % 1.0) - 0.5) > 0.46) | (np.abs(((xx * 8) % 1.0) - 0.5) > 0.485)
    paper = P("rough_linen", 256, 128).graded(recolor=c((250, 238, 212))).alb
    bamboo = P("dark_wooden_planks", 256, 128).graded(gain=0.8).alb
    glow = np.exp(-((yy - 0.55) / 0.32) ** 2)
    paper = paper * (0.65 + 0.35 * glow)[..., None]
    ph.to_img(np.where(ribs[..., None], bamboo, paper)).save(o("lantern_paper") + ".png")


# ------------------------------------------------------------------ skybox
def face_dirs(face, n):
    """World directions of a cube face's texel centres (Quake/Q2 sky face convention)."""
    cc = (np.arange(n) + 0.5) / n
    vv, uu = np.meshgrid(cc, cc, indexing="ij")
    s = 2 * uu - 1
    t = 1 - 2 * vv
    one = np.ones_like(s)
    # rt=+x, lf=-x, bk=+y, ft=-y, up=+z, dn=-z (see gl_warp.c st_to_vec)
    d = {"rt": (one, -s, t), "lf": (-one, s, t), "bk": (s, one, t), "ft": (-s, -one, t),
         "up": (-t, -s, one), "dn": (t, -s, -one)}[face]
    d = np.stack(d, -1)
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def write_sky(envdir):
    print("skybox from HDRI", SKY_HDRI)
    equi, ex = M.sky_equirect(SKY_HDRI, 4096, 2048, sun_u_target=0.5, warmth=(1.06, 1.0, 0.92))
    print("   exposure %.3f" % ex)
    for face in ("rt", "bk", "lf", "ft", "up", "dn"):
        col = M.equirect_lookup(equi, face_dirs(face, SKY_FACE), 0.5, SUN_YAW)
        ph.to_img(col).save(os.path.join(envdir, "dusk_%s.png" % face))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="game dir")
    ap.add_argument("--qbsptex", required=True, help="dir for qbsp stand-in textures")
    ap.add_argument("--credits", help="write a CC0 credits markdown file here")
    a = ap.parse_args()
    texdir = os.path.join(a.out, "textures")
    qdir = os.path.join(a.qbsptex, "textures")
    mdir = os.path.join(a.out, "models")
    envdir = os.path.join(a.out, "gfx", "env")
    for d in (texdir, qdir, mdir, envdir):
        os.makedirs(d, exist_ok=True)
    write_world(texdir, qdir)
    write_models(mdir)
    write_sky(envdir)
    if a.credits:
        ph.write_credits(a.credits, "FTEQW showcase - CC0 photo sources")


if __name__ == "__main__":
    main()
