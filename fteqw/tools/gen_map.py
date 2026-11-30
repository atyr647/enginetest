#!/usr/bin/env python3
"""Generates the showcase map: a hilltop fortress-town market plaza at dusk.

Writes maps/plaza.map (Valve 220) and maps/plaza.rtlights (FTE realtime light list).
All geometry is procedural; coordinates are Quake units (z up, plaza level z=0).
"""
import argparse
import math
import os
import numpy as np
import mapkit as K
from mapkit import box, prism, hull, ngon, ring_segments, beam

M = K.MapWriter()
DETAIL = []      # func_detail brushes (do not split the BSP)
RTLIGHTS = []    # lines for the .rtlights file
SUN_YAW, SUN_ELEV = 200.0, 9.0  # cc0_textures.py rotates the HDRI sun onto SUN_YAW


def T(name, tile=128.0, mode=None):
    s = tile / 128.0
    return (name, {"scale": s, "mode": mode} if mode else s)


def by_normal(top, side, bottom=None):
    def f(n):
        if n[2] > 0.7:
            return top
        if n[2] < -0.7:
            return bottom or side
        return side
    return f


COBBLE = T("cobble", 160)
FLAG = T("flagstone", 224)
WALL = T("stonewall", 160)
PLASTER = T("plaster", 192)
TIMBER = T("timber", 64)
PLANKS = T("planks", 128)
ROOF = T("rooftile", 112)
SLATE = T("slate", 96)
GRASS = T("grass", 256)
ROCK = T("rock", 384)
DIRT = T("dirt", 256)
IRON = T("iron", 64)
MARBLE = T("marble", 96)
WATER = T("*water_plaza", 256)
SKY = T("sky_dusk", 256)
WINDOW = T("window", 64, "fit")
CLIP = T("clip", 128)


def detail(*bs):
    for b in bs:
        if isinstance(b, (list, tuple)):
            DETAIL.extend(b)
        else:
            DETAIL.append(b)


def light(org, value, color, style=0, rt=None, baked=True, **extra):
    """Baked light entity and/or a realtime light entry."""
    if baked:
        keys = dict(origin=org, light=value, _color=color)
        if style:
            keys["style"] = style
        keys.update(extra)
        M.ent("light", **keys)
    if rt:
        radius = rt.get("radius", value * 1.6)
        col = rt.get("color", color)
        shadow = "" if rt.get("shadows", True) else "!"
        flags = 2  # LFLAG_REALTIMEMODE
        tail = []
        if "stylestring" in rt:
            tail.append("stylestring=%s" % rt["stylestring"])
        RTLIGHTS.append("%s%g %g %g %g %g %g %g 0 \"\" %g 0 0 0 %g 0 1 %g %d %s" % (
            shadow, org[0], org[1], org[2], radius, col[0] * rt.get("scale", 1.0), col[1] * rt.get("scale", 1.0),
            col[2] * rt.get("scale", 1.0), rt.get("corona", 0.0), rt.get("coronascale", 0.25),
            rt.get("specular", 1.0), flags, " ".join(tail)))


# ---------------------------------------------------------------- terrain
TOWN = (-736, -1276, 960, 960)  # x0 y0 x1 y1 footprint of the town plinth


def town_dist(x, y):
    x0, y0, x1, y1 = TOWN
    dx = max(x0 - x, 0, x - x1)
    dy = max(y0 - y, 0, y - y1)
    return math.hypot(dx, dy)


def noise2(x, y):
    v = 0.0
    amp = 1.0
    f = 1.0 / 900.0
    for i in range(5):
        v += amp * math.sin(x * f * (1.0 + 0.37 * i) + 1.7 * i) * math.cos(y * f * (1.13 + 0.29 * i) - 0.6 * i)
        amp *= 0.5
        f *= 2.03
    return v


def terrain_height(x, y):
    d = town_dist(x, y)
    if d <= 0:
        return -96.0
    west = max(0.0, min(1.0, (-x - 300) / 900.0))  # 1 on the sunset side
    drop = 1.0 - math.exp(-d / (420.0 - 160.0 * west))
    base = -96.0 - drop * (380.0 + 520.0 * west)
    r = max(abs(x), abs(y))
    ring = max(0.0, (r - 2300.0) / 1200.0)
    hills = ring * ring * (900.0 - 900.0 * west)  # west stays low: lake basin open to the horizon
    n = noise2(x, y) * (40.0 + 90.0 * min(1.0, d / 800.0))
    return base + hills + n


def build_terrain(extent=3520, cell=192):
    count = 0
    xs = list(range(-extent, extent + 1, cell))
    H = {}
    for x in xs:
        for y in xs:
            H[(x, y)] = round(terrain_height(x, y))

    def tex(n):
        if n[2] > 0.92:
            return GRASS
        if n[2] > 0.80:
            return DIRT
        if n[2] > 0.3:
            return ROCK
        return ROCK

    x0, y0, x1, y1 = TOWN
    for i in range(len(xs) - 1):
        for j in range(len(xs) - 1):
            ax, bx = xs[i], xs[i + 1]
            ay, by = xs[j], xs[j + 1]
            if ax >= x0 + 64 and bx <= x1 - 64 and ay >= y0 + 64 and by <= y1 - 64:
                continue  # entirely under the town
            c = {(px, py): H[(px, py)] for px in (ax, bx) for py in (ay, by)}
            zmin = min(c.values()) - 64
            if (i + j) % 2 == 0:
                tris = [((ax, ay), (bx, ay), (bx, by)), ((ax, ay), (bx, by), (ax, by))]
            else:
                tris = [((ax, ay), (bx, ay), (ax, by)), ((bx, ay), (bx, by), (ax, by))]
            for tri in tris:
                pts = [(px, py, c[(px, py)]) for px, py in tri] + [(px, py, zmin) for px, py in tri]
                DETAIL.append(hull(pts, tex))
                count += 1
    return count


LAKE_Z = -760  # surface of the sunset-side lake (flush with the skybox's mirrored lake horizon)


def build_lake(e=3584, zb=-1400, x1=-820):
    """Reflective lake filling the low western basin out to the sky wall; terrain above
    LAKE_Z along x1 hides the brush's east edge (it becomes the shoreline)."""
    M.add(box(-e, -e, zb, x1, e, LAKE_Z, WATER))


# ---------------------------------------------------------------- sky shell
def build_sky(e=3584, zb=-1400, zt=2600, t=64):
    M.add(box(-e - t, -e - t, zt, e + t, e + t, zt + t, SKY))
    M.add(box(-e - t, -e - t, zb - t, e + t, e + t, zb, SKY))
    M.add(box(-e - t, -e - t, zb, -e, e + t, zt, SKY))
    M.add(box(e, -e - t, zb, e + t, e + t, zt, SKY))
    M.add(box(-e, -e - t, zb, e, -e, zt, SKY))
    M.add(box(-e, e, zb, e, e + t, zt, SKY))


# ---------------------------------------------------------------- helpers
def crenellate(x0, y0, x1, y1, z, h=44, merlon=48, gap=32, tex=WALL):
    """Merlons along a thin wall segment (axis aligned)."""
    horiz = abs(x1 - x0) > abs(y1 - y0)
    length = abs(x1 - x0) if horiz else abs(y1 - y0)
    pos = 0.0
    while pos + merlon <= length + 1:
        if horiz:
            a = min(x0, x1) + pos
            detail(box(a, y0, z, a + merlon, y1, z + h, tex))
        else:
            a = min(y0, y1) + pos
            detail(box(x0, a, z, x1, a + merlon, z + h, tex))
        pos += merlon + gap


def gable_roof(x0, y0, x1, y1, zeave, zridge, axis, tex, over=32, thick=10, gable_tex=PLASTER, zwall=None):
    """Two sloped slabs + triangular gable walls. axis='x' means ridge runs along x."""
    if axis == "x":
        ym = (y0 + y1) / 2
        xa, xb = x0 - over / 2, x1 + over / 2
        half = (y1 - y0) / 2 + over
        slope = (zridge - zeave) / ((y1 - y0) / 2)
        ze = zridge - slope * half
        for sgn in (-1, 1):
            ye = ym + sgn * half
            pts = []
            for x in (xa, xb):
                pts += [(x, ym, zridge + thick), (x, ye, ze + thick), (x, ym, zridge), (x, ye, ze)]
            detail(hull(pts, tex))
        for x in (x0, x1 - 8):
            pts = []
            for xx in (x, x + 8):
                pts += [(xx, y0, zeave), (xx, y1, zeave), (xx, ym, zridge)]
            detail(hull(pts, gable_tex))
    else:
        xm = (x0 + x1) / 2
        ya, yb = y0 - over / 2, y1 + over / 2
        half = (x1 - x0) / 2 + over
        slope = (zridge - zeave) / ((x1 - x0) / 2)
        ze = zridge - slope * half
        for sgn in (-1, 1):
            xe = xm + sgn * half
            pts = []
            for y in (ya, yb):
                pts += [(xm, y, zridge + thick), (xe, y, ze + thick), (xm, y, zridge), (xe, y, ze)]
            detail(hull(pts, tex))
        for y in (y0, y1 - 8):
            pts = []
            for yy in (y, y + 8):
                pts += [(x0, yy, zeave), (x1, yy, zeave), (xm, yy, zridge)]
            detail(hull(pts, gable_tex))


def window(x, y, z, w, h, facing, depth=3):
    """Glowing window + timber frame on a facade. facing: '+x','-x','+y','-y'."""
    f = 4
    if facing in ("+y", "-y"):
        sgn = 1 if facing == "+y" else -1
        y0, y1 = sorted((y, y + sgn * depth))
        detail(box(x, y0, z, x + w, y1, z + h, WINDOW))
        fy0, fy1 = sorted((y, y + sgn * (depth + 3)))
        detail(box(x - f, fy0, z - f, x + w + f, fy1, z, TIMBER))
        detail(box(x - f, fy0, z + h, x + w + f, fy1, z + h + f, TIMBER))
        detail(box(x - f, fy0, z, x, fy1, z + h, TIMBER))
        detail(box(x + w, fy0, z, x + w + f, fy1, z + h, TIMBER))
        return (x + w / 2, y + sgn * 24, z + h / 2)
    else:
        sgn = 1 if facing == "+x" else -1
        x0, x1 = sorted((x, x + sgn * depth))
        detail(box(x0, y, z, x1, y + w, z + h, WINDOW))
        fx0, fx1 = sorted((x, x + sgn * (depth + 3)))
        detail(box(fx0, y - f, z - f, fx1, y + w + f, z, TIMBER))
        detail(box(fx0, y - f, z + h, fx1, y + w + f, z + h + f, TIMBER))
        detail(box(fx0, y - f, z, fx1, y, z + h, TIMBER))
        detail(box(fx0, y + w, z, fx1, y + w + f, z + h, TIMBER))
        return (x + sgn * 24, y + w / 2, z + h / 2)


def window_light(pos, value=90):
    light(pos, value, (1.0, 0.70, 0.40), _dirt=-1)


def door(x0, y0, x1, y1, z0, z1):
    detail(box(x0, y0, z0, x1, y1, z1, T("timber", 96)))


def timber_facade(x0, x1, y, z0, z1, facing, step=96, floors=()):
    """Exposed half-timbering on a +y/-y facade."""
    sgn = 1 if facing == "+y" else -1
    ya, yb = sorted((y, y + sgn * 5))
    x = x0
    while x <= x1 - 8 + 0.1:
        detail(box(x, ya, z0, x + 8, yb, z1, TIMBER))
        x += step
    detail(box(x1 - 8, ya, z0, x1, yb, z1, TIMBER))
    for fz in floors:
        detail(box(x0, ya, fz - 6, x1, yb, fz + 6, TIMBER))


def timber_facade_x(y0, y1, x, z0, z1, facing, step=96, floors=()):
    sgn = 1 if facing == "+x" else -1
    xa, xb = sorted((x, x + sgn * 5))
    y = y0
    while y <= y1 - 8 + 0.1:
        detail(box(xa, y, z0, xb, y + 8, z1, TIMBER))
        y += step
    detail(box(xa, y1 - 8, z0, xb, y1, z1, TIMBER))
    for fz in floors:
        detail(box(xa, y0, fz - 6, xb, y1, fz + 6, TIMBER))


def stairs(x0, y0, x1, y1, z0, z1, direction, nsteps, tex=FLAG, base=-64):
    """Solid stair block. direction: axis the stairs climb along ('+x','-x','+y','-y')."""
    rise = (z1 - z0) / nsteps
    for i in range(nsteps):
        top = z0 + rise * (i + 1)
        if direction in ("+x", "-x"):
            run = (x1 - x0) / nsteps
            if direction == "+x":
                a, b = x0 + run * i, x0 + run * (i + 1)
            else:
                a, b = x1 - run * (i + 1), x1 - run * i
            detail(box(a, y0, base, b, y1, top, by_normal(tex, WALL)))
        else:
            run = (y1 - y0) / nsteps
            if direction == "+y":
                a, b = y0 + run * i, y0 + run * (i + 1)
            else:
                a, b = y1 - run * (i + 1), y1 - run * i
            detail(box(x0, a, base, x1, b, top, by_normal(tex, WALL)))


def lamp_post(x, y, rt=True, color=(1.0, 0.62, 0.30)):
    detail(box(x - 10, y - 10, 0, x + 10, y + 10, 12, IRON))
    detail(box(x - 4, y - 4, 12, x + 4, y + 4, 120, IRON))
    detail(box(x - 9, y - 9, 120, x + 9, y + 9, 124, IRON))
    # open lantern head: corner bars + a small glowing wick, so the light itself is in open air
    for cx in (-7, 5):
        for cy in (-7, 5):
            detail(box(x + cx, y + cy, 124, x + cx + 2, y + cy + 2, 142, IRON))
    detail(box(x - 2.5, y - 2.5, 124, x + 2.5, y + 2.5, 129, T("glow", 32)))
    detail(prism(ngon(x, y, 12, 4, math.pi / 4), 142, 150, IRON))
    org = (x, y, 135)
    light(org, 180, color, style=33, _dirt=-1,
          rt=dict(radius=380, color=color, scale=1.0, corona=0.5, coronascale=0.35) if rt else None)
    return org


def barrel(x, y, z=0):
    M.ent("misc_model", origin=(x, y, z), model="models/barrel.iqm", angle=(x * 7 + y * 3) % 360)


def crate(x, y, z, s=28):
    detail(box(x - s / 2, y - s / 2, z, x + s / 2, y + s / 2, z + s, T("planks", 64)))


def market_stall(cx, cy, yaw_deg, cloth):
    """Counter + four posts + sloped striped awning. yaw 0 = customers on -y side."""
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))

    def P(lx, ly, z):
        return (cx + lx * c - ly * s, cy + lx * s + ly * c, z)

    def lbox(lx0, ly0, lx1, ly1, z0, z1, tex):
        pts = [P(lx, ly, z) for lx in (lx0, lx1) for ly in (ly0, ly1) for z in (z0, z1)]
        detail(hull(pts, tex))

    w, d = 76, 44
    for lx in (-w, w):
        for ly in (-d, d):
            lbox(lx - 4, ly - 4, lx + 4, ly + 4, 0, 118 if ly < 0 else 140, TIMBER)
    lbox(-w + 4, -d - 2, w - 4, -d + 14, 0, 44, PLANKS)
    lbox(-w - 6, -d - 8, w + 6, -d + 20, 44, 50, PLANKS)
    lbox(-w + 4, d - 10, w - 4, d + 4, 0, 30, PLANKS)
    # awning: thin sloped slab from front (low) to back (high)
    pts = []
    for lx in (-w - 14, w + 14):
        for ly, z in ((-d - 34, 112), (d + 10, 146)):
            pts += [P(lx, ly, z), P(lx, ly, z + 3)]
    detail(hull(pts, T(cloth, 128)))
    # scalloped valance at the front
    for k in range(8):
        lx0 = -w - 14 + k * (2 * w + 28) / 8
        lx1 = lx0 + (2 * w + 28) / 8 - 3
        lbox(lx0, -d - 35, lx1, -d - 32, 98, 112, T(cloth, 128))
    # goods
    crate(*P(-40, -20, 50)[:2], 50, 22)
    crate(*P(-10, -18, 50)[:2], 50, 18)
    crate(*P(30, -22, 50)[:2], 50, 24)
    bx, by, _ = P(w + 30, d - 10, 0)
    barrel(bx, by)


# ---------------------------------------------------------------- town
def build_town():
    x0, y0, x1, y1 = TOWN
    # hilltop plinth (retaining walls / bedrock)
    # (split around the canal cut so the canal is open air, not inside solid rock)
    M.add(box(x0, y0, -560, x1, -880, -64, by_normal(DIRT, ROCK)))
    M.add(box(x0, -560, -560, x1, y1, -64, by_normal(DIRT, ROCK)))
    M.add(box(x0, -880, -560, x1, -560, -340, by_normal(DIRT, ROCK)))

    # ground slabs
    M.add(box(-640, -600, -64, 960, 960, 0, by_normal(COBBLE, WALL)))   # plaza + north/east strips
    M.add(box(-640, -1180, -64, 960, -816, 0, by_normal(COBBLE, WALL)))  # south bank
    detail(box(-640, -1180, -2, -40, -900, 0, GRASS))  # garden lawn overlay

    build_canal()
    build_bridge()
    build_walls()
    build_north()
    build_east()
    build_south()
    build_plaza()


def build_canal():
    xa, xb = -640, 960
    M.add(box(xa, -880, -340, xb, -560, -288, by_normal(DIRT, WALL)))       # canal bed
    M.add(box(xa, -600, -288, xb, -560, -64, WALL))                          # north quay wall (below slab)
    M.add(box(xa, -880, -288, xb, -816, -64, WALL))                          # south quay wall
    M.add(box(xa, -664, -288, 300, -600, -160, by_normal(FLAG, WALL)))      # towpath
    stairs(300, -664, 580, -600, -160, 0, "+x", 10, base=-288)
    M.add(box(580, -664, -288, xb, -600, 0, by_normal(FLAG, WALL)))         # landing
    M.add(box(xa, -816, -288, xb, -664, -184, WATER))                        # water
    M.add(box(960, -880, -340, 1056, -560, 40, WALL))                        # east end wall
    # mooring rings / posts on the towpath for scale
    for x in (-500, -260, 160):
        detail(box(x - 6, -620, -160, x + 6, -608, -132, IRON))
    # balustrades
    for (a, b) in ((-640, -112), (112, 300), (300, 580), (700, 960)):
        bal(a, b, -600, -588)
    for (a, b) in ((-640, -112), (112, 960)):
        bal(a, b, -828, -816)
    # torch under the bridge on the towpath wall
    detail(box(-142, -604, -112, -130, -600, -84, IRON))
    org = (-136, -612, -78)
    M.ent("misc_emitter", origin=org, effect="showcase.torchfire", count=1)
    light(org, 200, (1.0, 0.55, 0.25), style=33,
          rt=dict(radius=360, color=(1.0, 0.55, 0.25), scale=1.8, corona=0.4,
                  stylestring="mmnmmommommnonmmonqnmmo"))


def bal(a, b, ya, yb):
    detail(box(a, ya, 0, b, yb, 6, by_normal(FLAG, WALL)))
    detail(box(a, ya - 2, 30, b, yb + 2, 38, by_normal(FLAG, WALL)))
    x = a + 10
    while x < b - 12:
        detail(prism(ngon(x + 4, (ya + yb) / 2, 5, 6), 6, 30, MARBLE))
        x += 18


def arch_height(y, yc=-708.0, R=141.6, spring=-100.0, rise=50.0):
    dy = y - yc
    v = R * R - dy * dy
    if v < 0:
        return spring
    return spring + math.sqrt(v) - (R - rise)


def build_bridge():
    xa, xb = -112, 112
    n = 14
    ys = np.linspace(-600, -816, n + 1)
    for i in range(n):
        ya, yb = ys[i], ys[i + 1]
        za, zb = arch_height(ya), arch_height(yb)
        pts = []
        for x in (xa, xb):
            pts += [(x, ya, za), (x, yb, zb), (x, ya, -40), (x, yb, -40)]
        detail(hull(pts, lambda nn: FLAG if nn[2] < -0.5 else WALL))
        # voussoir ring (slightly proud of the faces)
        for x0, x1 in ((xa - 4, xa), (xb, xb + 4)):
            pts = []
            for x in (x0, x1):
                pts += [(x, ya, za - 2), (x, yb, zb - 2), (x, ya, za + 18), (x, yb, zb + 18)]
            detail(hull(pts, FLAG))
    detail(box(xa, -880, -40, xb, -560, 0, by_normal(FLAG, WALL)))
    # parapets with coping
    for x0, x1 in ((xa, xa + 16), (xb - 16, xb)):
        detail(box(x0, -880, 0, x1, -560, 36, WALL))
        detail(box(x0 - 3, -884, 36, x1 + 3, -556, 44, by_normal(FLAG, WALL)))
    # end posts with lamps
    for y in (-552, -888):
        for x in (xa + 8, xb - 8):
            detail(box(x - 14, y - 14, 0, x + 14, y + 14, 56, WALL))
            detail(box(x - 17, y - 17, 56, x + 17, y + 17, 62, FLAG))
    lamp_post(xa - 30, -540, rt=True)
    lamp_post(xb + 30, -900, rt=True)


def build_walls():
    # west curtain wall with wall walk at z=224
    wx0, wx1 = -736, -640
    M.add(box(wx0, -1276, -560, wx1, 960, 224, by_normal(FLAG, WALL)))
    detail(box(wx0, -1276, 224, wx0 + 20, 960, 262, WALL))
    crenellate(wx0, -1196, wx0 + 20, 880, 262)
    detail(box(wx1 - 6, -1180, 224, wx1, 96, 232, WALL))
    detail(box(wx1 - 6, 140, 224, wx1, 880, 232, WALL))
    # stairs from plaza up to the wall walk (climb north along the inner face)
    stairs(-640, -200, -568, 136, 0, 224, "+y", 14, base=-64)
    detail(box(-568, -200, 0, -560, 136, 10, WALL))
    # south curtain wall (lower, no walk)
    M.add(box(-736, -1276, -560, 960, -1180, 176, by_normal(FLAG, WALL)))
    crenellate(-640, -1276, 880, -1256, 176)
    # towers
    for (tx, ty, roof) in ((-688, 1010, True), (-688, -1228, False)):
        poly = ngon(tx, ty, 150, 8, math.pi / 8)
        M.add(prism(poly, -560, 384, by_normal(FLAG, WALL)))
        detail(prism(ngon(tx, ty, 158, 8, math.pi / 8), 384, 398, FLAG))
        if roof:
            pts = [(x, y, 398) for x, y in ngon(tx, ty, 176, 8, math.pi / 8)] + [(tx, ty, 700)]
            detail(hull(pts, SLATE))
            detail(prism(ngon(tx, ty, 6, 6), 700, 760, IRON))
        else:
            for k in range(8):
                a = math.pi / 8 + k * math.pi / 4
                cx, cy = tx + 146 * math.cos(a), ty + 146 * math.sin(a)
                detail(prism(ngon(cx, cy, 22, 4, a + math.pi / 4), 398, 444, WALL))
        # slit windows
        for k in range(3):
            a = math.pi + (k - 1) * math.pi / 4
            cx, cy = tx + 151 * math.cos(a), ty + 151 * math.sin(a)
            detail(prism(ngon(cx, cy, 6, 4, a + math.pi / 4), 120 + 90 * k, 170 + 90 * k, T("window", 64)))
    # banners on the north tower and along the wall
    M.ent("misc_model", origin=(-536, 1010, 360), model="models/banner.iqm", angle=0, scale=1.0)
    M.ent("misc_model", origin=(-634, 420, 214), model="models/banner.iqm", angle=0, scale=0.8)
    M.ent("misc_model", origin=(-634, -520, 214), model="models/banner.iqm", angle=0, scale=0.8)
    # braziers on the wall walk
    for by in (560, -760):
        brazier(-688, by, 224)


def brazier(x, y, z):
    for k in range(3):
        a = k * 2 * math.pi / 3
        detail(beam((x + 18 * math.cos(a), y + 18 * math.sin(a), z), (x + 10 * math.cos(a), y + 10 * math.sin(a), z + 30), 4, IRON))
    detail(prism(ngon(x, y, 22, 8), z + 30, z + 36, IRON))
    for seg in ring_segments(x, y, 18, 24, 8, z + 36, z + 50, IRON):
        detail(seg)
    org = (x, y, z + 46)
    M.ent("misc_emitter", origin=org, effect="showcase.brazier", count=1)
    light((x, y, z + 70), 260, (1.0, 0.50, 0.18), style=33,
          rt=dict(radius=520, color=(1.0, 0.50, 0.18), scale=2.0, corona=0.6, coronascale=0.5,
                  stylestring="mmnmmommommnonmmonqnmmo"))


def build_north():
    # B1: two storeys, timber framed, gable along x
    b0, b1, ya, yb = -640, -256, 640, 960
    M.add(box(b0, ya, -64, b1, yb, 288, PLASTER))
    timber_facade(b0, b1, ya, 0, 288, "-y", step=96, floors=(144, 284))
    gable_roof(b0, ya, b1, yb, 288, 440, "x", ROOF)
    door(-480, ya - 4, -420, ya, 0, 104)
    for wx in (-608, -376, -320):
        window_light(window(wx, ya, 40, 40, 64, "-y"))
    for wx in (-600, -500, -390, -320):
        p = window(wx, ya, 184, 40, 60, "-y")
        if wx in (-500, -320):
            window_light(p)

    # B2: arcade (loggia) below, room above, balcony on the front
    a0, a1 = -256, 160
    M.add(box(a0, 800, -64, a1, 960, 368, PLASTER))                 # back block
    detail(box(a0, 640, 0, a0 + 24, 800, 176, WALL))                  # side walls of arcade
    detail(box(a1 - 24, 640, 0, a1, 800, 176, WALL))
    # arcade columns + arches facing the plaza (y=640)
    bays = 4
    bw = (a1 - a0 - 48) / bays
    for k in range(bays + 1):
        cx = a0 + 24 + k * bw
        if 0 < k < bays:
            detail(box(cx - 14, 640, 0, cx + 14, 668, 112, MARBLE))
            detail(box(cx - 18, 636, 0, cx + 18, 672, 12, FLAG))
            detail(box(cx - 18, 636, 104, cx + 18, 672, 116, FLAG))
    for k in range(bays):
        ca, cb = a0 + 24 + k * bw, a0 + 24 + (k + 1) * bw
        ra = 14 if k > 0 else 0
        rb = 14 if k < bays - 1 else 0
        xa, xb = ca + ra, cb - rb
        r = (xb - xa) / 2
        xm = (xa + xb) / 2
        seg = 8
        for s in range(seg):
            t0, t1 = math.pi * s / seg, math.pi * (s + 1) / seg
            pa = (xm - r * math.cos(t0), 116 + r * math.sin(t0) * 0.55)
            pb = (xm - r * math.cos(t1), 116 + r * math.sin(t1) * 0.55)
            pts = []
            for y in (640, 668):
                pts += [(pa[0], y, pa[1]), (pb[0], y, pb[1]), (pa[0], y, 176), (pb[0], y, 176)]
            detail(hull(pts, lambda nn: FLAG if nn[2] < -0.3 else WALL))
    # upper floor slab (with stair hole) and room
    detail(box(a0, 640, 176, a1, 720, 192, by_normal(PLANKS, TIMBER, TIMBER)))
    detail(box(a0, 720, 176, -200, 800, 192, by_normal(PLANKS, TIMBER, TIMBER)))
    detail(box(140, 720, 176, a1, 800, 192, by_normal(PLANKS, TIMBER, TIMBER)))
    stairs(-200, 724, 140, 796, 0, 192, "-x", 12, tex=PLANKS, base=0)
    detail(box(a0, 640, 0, a1, 800, 2, FLAG))
    # upper room walls (front wall with balcony door + windows)
    detail(box(a0, 640, 192, -80, 656, 368, PLASTER))
    detail(box(-20, 640, 192, a1, 656, 368, PLASTER))
    detail(box(-80, 640, 300, -20, 656, 368, PLASTER))
    detail(box(a0, 656, 192, a0 + 16, 800, 368, PLASTER))
    detail(box(a1 - 16, 656, 192, a1, 800, 368, PLASTER))
    detail(box(a0, 640, 368, a1, 800, 384, by_normal(PLANKS, PLASTER, TIMBER)))
    timber_facade(a0, a1, 640, 192, 368, "-y", step=104, floors=(368,))
    for wx in (-216, -150, 40, 100):
        window(wx, 640, 236, 36, 56, "-y")
    gable_roof(a0, 640, a1, 960, 384, 500, "x", ROOF)
    # balcony
    detail(box(a0, 592, 176, a1, 640, 192, by_normal(PLANKS, TIMBER, TIMBER)))
    detail(box(a0, 592, 192, a1, 596, 228, IRON))
    for x in range(a0 + 4, a1, 24):
        detail(box(x, 593, 192, x + 3, 595, 228, IRON))
    for x in (a0 + 20, -48, a1 - 20):
        detail(beam((x, 640, 120), (x, 600, 176), 10, TIMBER))
    # interior lights
    light((-40, 720, 150), 180, (1.0, 0.72, 0.45), style=33, rt=dict(radius=360, scale=1.4, corona=0.2))
    light((-90, 720, 330), 170, (1.0, 0.68, 0.40), style=33, rt=dict(radius=320, scale=1.4))
    # hanging lantern under the arcade (CSQC animated)
    M.ent("misc_swinglantern", origin=(60, 700, 172), length=44, _color="1 0.75 0.45", radius=300)

    # B3: tall, jettied upper storeys, slate roof
    c0, c1 = 160, 960
    M.add(box(c0, 680, -64, c1, 960, 140, PLASTER))
    detail(box(c0, 656, 140, c1, 960, 280, PLASTER))
    detail(box(c0, 632, 280, c1, 960, 420, PLASTER))
    for z, y in ((140, 656), (280, 632)):
        detail(box(c0, y, z - 10, c1, y + 24, z, TIMBER))
        for x in range(c0 + 40, c1, 120):
            detail(beam((x, y + 24, z - 40), (x, y - 2, z - 6), 10, TIMBER))
    timber_facade(c0, c1, 656, 140, 280, "-y", step=80)
    timber_facade(c0, c1, 632, 280, 420, "-y", step=80, floors=(420,))
    gable_roof(c0, 632, c1, 960, 420, 640, "x", SLATE, gable_tex=PLASTER)
    door(260, 676, 320, 680, 0, 108)
    door(700, 676, 760, 680, 0, 108)
    for wx in (200, 380, 470, 560, 830):
        p = window(wx, 680, 36, 40, 66, "-y")
        if wx in (380, 560):
            window_light(p)
    for wx in range(200, 940, 120):
        p = window(wx, 656, 176, 44, 70, "-y")
        if wx in (320, 680):
            window_light(p)
    for wx in range(230, 940, 120):
        p = window(wx, 632, 316, 40, 64, "-y")
        if wx in (470,):
            window_light(p)


def build_east():
    # B4 (south part of the east side)
    M.add(box(640, -600, -64, 960, -64, 300, PLASTER))
    timber_facade_x(-600, -64, 640, 0, 300, "-x", step=96, floors=(150, 296))
    gable_roof(640, -600, 960, -64, 300, 450, "y", ROOF)
    door(636, -360, 640, -300, 0, 104)
    for wy in (-560, -470, -220, -140):
        p = window(640, wy, 40, 40, 64, "-x")
        if wy == -220:
            window_light(p)
    for wy in (-560, -440, -320, -200):
        p = window(640, wy, 190, 40, 60, "-x")
        if wy in (-440,):
            window_light(p)
    # alley climbing east between B4 and B5
    stairs(672, -64, 864, 96, 0, 96, "+x", 6, base=-64)
    M.add(box(864, -64, -64, 960, 96, 96, by_normal(FLAG, WALL)))
    M.add(box(940, -64, 96, 960, 96, 320, WALL))
    detail(box(864, -64, 96, 876, 96, 132, WALL))
    lamp_post(910, 60, rt=True, color=(0.55, 0.75, 1.0))
    # B5 (north part), three storeys
    M.add(box(640, 96, -64, 960, 640, 400, PLASTER))
    timber_facade_x(96, 640, 640, 0, 400, "-x", step=90, floors=(140, 270, 396))
    gable_roof(640, 96, 960, 640, 400, 560, "y", ROOF)
    door(636, 300, 640, 360, 0, 108)
    for wy in (140, 220, 420, 520):
        p = window(640, wy, 36, 40, 66, "-x")
        if wy in (220, 520):
            window_light(p)
    for wy in range(130, 620, 100):
        p = window(640, wy, 176, 40, 62, "-x")
        if wy in (330,):
            window_light(p)
    for wy in range(160, 620, 100):
        p = window(640, wy, 306, 40, 60, "-x")
        if wy in (260, 460):
            window_light(p)


def build_south():
    # B6 on the south bank
    M.add(box(300, -1180, -64, 960, -960, 280, PLASTER))
    timber_facade(300, 960, -960, 0, 280, "+y", step=110, floors=(140, 276))
    gable_roof(300, -1180, 960, -960, 280, 400, "x", ROOF)
    for wx in (360, 480, 640, 760, 880):
        p = window(wx, -960, 36, 40, 66, "+y")
        if wx in (480, 760):
            window_light(p)
        p = window(wx, -960, 176, 40, 60, "+y")
    door(560, -960, 620, -956, 0, 108)
    # garden: low hedges + well
    for (a, b, c, d) in ((-600, -1150, -380, -1120), (-300, -1150, -60, -1120), (-620, -1120, -590, -930)):
        detail(box(a, b, 0, c, d, 40, by_normal(GRASS, T("grass", 96))))
    for seg in ring_segments(-330, -1010, 34, 46, 10, 0, 40, WALL):
        detail(seg)
    detail(box(-382, -1014, 40, -278, -1006, 120, TIMBER))
    M.ent("misc_model", origin=(-460, -1000, 0), model="models/tree.iqm", angle=30, scale=1.0)
    M.ent("misc_model", origin=(-160, -1070, 0), model="models/tree.iqm", angle=200, scale=0.8)
    M.ent("misc_emitter", origin=(-330, -1010, 60), effect="showcase.fireflies", count=1)
    lamp_post(200, -930, rt=True)


def build_plaza():
    # fountain
    fx, fy = 0, 40
    for seg in ring_segments(fx, fy, 176, 204, 8, 0, 34, by_normal(MARBLE, FLAG), rot=math.pi / 8):
        detail(seg)
    for seg in ring_segments(fx, fy, 172, 208, 8, 34, 40, MARBLE, rot=math.pi / 8):
        detail(seg)
    M.add(prism(ngon(fx, fy, 176, 8, math.pi / 8), -8, 24, WATER))
    detail(prism(ngon(fx, fy, 176, 8, math.pi / 8), -16, -8, FLAG))
    detail(prism(ngon(fx, fy, 40, 8, math.pi / 8), -8, 96, MARBLE))
    detail(prism(ngon(fx, fy, 76, 8, math.pi / 8), 96, 108, T("bronze", 96)))
    for seg in ring_segments(fx, fy, 70, 78, 8, 108, 116, T("bronze", 96), rot=math.pi / 8):
        detail(seg)
    detail(prism(ngon(fx, fy, 18, 8, math.pi / 8), 108, 170, MARBLE))
    detail(prism(ngon(fx, fy, 30, 8, math.pi / 8), 170, 178, MARBLE))
    M.ent("misc_model", origin=(fx, fy, 230), model="models/armillary.iqm", angle=0, scale=1.0)
    M.ent("misc_emitter", origin=(fx, fy, 112), effect="showcase.fountain", count=1)
    M.ent("misc_emitter", origin=(fx, fy, 26), effect="showcase.fountainmist", count=1)
    light((fx, fy - 100, 34), 150, (0.55, 0.80, 1.0), style=33, _dirt=-1,
          rt=dict(radius=300, color=(0.45, 0.75, 1.0), scale=1.2, shadows=False))

    # lamp posts around the plaza
    for k in range(6):
        a = math.radians(30 + 60 * k)
        lamp_post(fx + 330 * math.cos(a), fy + 330 * math.sin(a), rt=True)
    # market stalls
    market_stall(-400, -280, 0, "cloth_red")
    market_stall(-170, -330, 0, "cloth_blue")
    market_stall(330, -300, 15, "cloth_green")
    market_stall(440, 340, 200, "cloth_gold")
    market_stall(-440, 360, 160, "cloth_blue")
    for (x, y) in ((-560, -420), (-530, -440), (560, 520), (590, 480), (200, 560)):
        barrel(x, y)
    for (x, y, z) in ((-520, 560, 0), (-490, 560, 0), (-505, 560, 28), (560, -420, 0)):
        crate(x, y, z, 30)
    # standing figures
    M.ent("misc_model", origin=(-170, -322, 0), model="models/figure.iqm", angle=270)
    M.ent("misc_model", origin=(250, 120, 0), model="models/figure.iqm", angle=200, frame=0)
    M.ent("misc_model", origin=(-680, 300, 224), model="models/figure.iqm", angle=180)

    # festival lantern strings across the plaza
    strings = [((-600, 632, 250), (628, 150, 250)), ((-628, -380, 230), (628, -330, 240))]
    colors = [(1.0, 0.25, 0.2), (1.0, 0.75, 0.2), (0.3, 1.0, 0.4), (0.3, 0.5, 1.0), (1.0, 0.35, 0.9)]
    n_rt = 0
    for si, (p0, p1) in enumerate(strings):
        p0 = np.array(p0, float)
        p1 = np.array(p1, float)
        N = 6
        prev = p0
        for k in range(1, N + 1):
            t = k / N
            p = p0 + (p1 - p0) * t
            p[2] -= math.sin(math.pi * t) * 50
            detail(beam(prev, p, 1.5, T("timber", 32)))
            prev = p
        for k in range(1, N):
            t = k / N
            p = p0 + (p1 - p0) * t
            p[2] -= math.sin(math.pi * t) * 50 + 14
            col = colors[(k + si * 2) % len(colors)]
            M.ent("misc_model", origin=tuple(p), model="models/lantern.iqm", angle=k * 40,
                  _color="%g %g %g" % col)
            use_rt = (k % 2 == 1)
            light(tuple(p), 110, col, style=33, _dirt=-1,
                  rt=dict(radius=260, color=col, scale=1.4, corona=0.6, coronascale=0.25) if use_rt else None)
            n_rt += int(use_rt)


def build_entities():
    sd = (math.cos(math.radians(SUN_YAW)) * math.cos(math.radians(SUN_ELEV)),
          math.sin(math.radians(SUN_YAW)) * math.cos(math.radians(SUN_ELEV)),
          math.sin(math.radians(SUN_ELEV)))
    M.worldkeys.update({
        "message": "FTEQW engine showcase - hilltop plaza at dusk",
        "sky": "dusk_",
        "wad": "showcase.wad",
        "_sunlight": "300",
        "_sun_mangle": "%g %g 0" % ((SUN_YAW + 180) % 360, -SUN_ELEV),
        "_sunlight_color": "1.0 0.60 0.34",
        "_sunlight_penumbra": "1.2",
        "_sunlight2": "75",
        "_sunlight2_color": "0.50 0.52 0.85",
        "_sunlight3": "18",
        "_sunlight3_color": "0.55 0.40 0.35",
        "_dirt": "1",
        "_dirtscale": "1.6",
        "_dirtgain": "0.8",
        "_bounce": "1",
        "_bouncescale": "1.2",
        "_bouncecolorscale": "0.6",
        "_minlight": "6",
        "_minlight_color": "0.6 0.65 1.0",
        "_phong": "1",
    })
    M.ent("info_player_start", origin=(0, -380, 24), angle=90)
    M.ent("info_player_deathmatch", origin=(0, -380, 24), angle=90)
    # realtime sun (orthographic shadow-mapped light) for model/dynamic shadows
    RTLIGHTS.insert(0, "# sun is driven from CSQC (see csqc showcase.qc)")

    # camera path + screenshot views (read by CSQC)
    path = [
        # (x, y, z, pitch, yaw, seconds-from-start)
        (0, -1060, 420, 18, 90, 0),
        (-200, -900, 300, 10, 70, 4),
        (-420, -720, 150, 2, 45, 8),
        (-560, -740, -125, -2, 0, 12),
        (-300, -740, -125, -2, 0, 15),
        (60, -740, -125, 4, 5, 18),
        (420, -740, -110, -2, 20, 21),
        (680, -690, 60, -6, 100, 24),
        (420, -200, 70, -2, 150, 27),
        (200, 100, 90, 4, 160, 30),
        (-80, 400, 100, 8, 230, 33),
        (-200, 560, 90, 2, 110, 36),
        (-60, 700, 230, 4, 270, 39),
        (-300, 450, 260, 10, 220, 42),
        (-600, 300, 300, 6, 180, 45),
        (-690, 0, 300, 2, 200, 48),
        (-690, -400, 320, 4, 140, 51),
        (-300, -300, 520, 30, 60, 55),
        (200, -500, 700, 38, 100, 60),
    ]
    for i, (x, y, z, p, yw, t) in enumerate(path):
        M.ent("info_campath", origin=(x, y, z), angles=(p, yw, 0), time=t, index=i)
    shots = {
        "plaza": ((-420, -520, 120), (6, 50, 0)),
        "water": ((-180, -740, -125), (2, 0, 0)),
        "bridge": ((260, -700, -120), (-14, 160, 0)),
        "wallwalk": ((-690, -300, 290), (8, 75, 0)),
        "arcade": ((-120, 560, 110), (4, 60, 0)),
        "overview": ((-200, -1100, 640), (32, 70, 0)),
        "fountain": ((150, -200, 90), (-4, 110, 0)),
        "sunset": ((1300, 150, 560), (16, 208, 0)),
    }
    for name, (o, a) in shots.items():
        M.ent("info_shot", origin=o, angles=a, targetname=name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="output directory for plaza.map/.rtlights")
    ap.add_argument("--cell", type=int, default=192)
    a = ap.parse_args()
    build_sky()
    n = build_terrain(cell=a.cell)
    build_lake()
    build_town()
    build_entities()
    M.ent("func_detail", DETAIL)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "plaza.map"), "w") as f:
        f.write(M.text())
    with open(os.path.join(a.out, "plaza.rtlights"), "w") as f:
        f.write("\n".join(RTLIGHTS) + "\n")
    print("terrain brushes %d, detail brushes %d, world brushes %d, rtlights %d" % (
        n, len(DETAIL), len(M.world), len([l for l in RTLIGHTS if not l.startswith('#')])))


if __name__ == "__main__":
    main()
