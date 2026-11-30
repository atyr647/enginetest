"""Scene layout: "hilltop fortress-town market plaza at dusk" benchmark brief.

Coordinates are Doom map units (+y = north). The sun sets in the south-west,
over the valley seen from the wall walk.
"""
import math

import numpy as np
from shapely.geometry import Polygon, box

from mapgen import MapBuilder, Sec, octagon, ngon, SKY, SKYH

# Thing types (DoomEdNums) - must match pack/defs/things.ded
T = dict(PLAYER=1, TORCH=20001, BRAZIER=20002, LAMPPOST=20003, STALL1=20004, STALL2=20005, STALL3=20006,
         STATUE=20007, FOUNTAIN=20008, BANNER=20009, FIGURE=20010, ROOFN=20011, ROOFW=20012,
         SMOKE=20013, FIREFLY=20014, LANTERN=20015, BARREL=20016, CRATE=20017, TREE=20018,
         SUNFLARE=20019, ROOFE1=20020, ROOFE2=20022, WATERSURF=20021)

# XG sector types for coloured ambient light (pack/defs/xg.ded)
XG_PLAZA, XG_WARM, XG_VALLEY, XG_CANAL, XG_ALCOVE = 3001, 3002, 3003, 3004, 3005


def build():
    m = MapBuilder()

    # ---------------------------------------------------------------- valley
    # Terraced hillside south of the wall: many narrow bands with noisy edges
    # approximate a slope (Doomsday has no sloped planes).
    rs = np.random.default_rng(7)
    xs = np.linspace(-1800, 1800, 73)
    nb = 30
    border = Sec(floor=-760, ceil=-760, ftex='SCRKGR', ctex=SKY, light=170, name='border',
                 riser='SCROCK', wall='SCROCK')
    m.add(box(-1900, -3000, 1900, -700), border)
    prev = None
    phase = rs.random(4) * 6.28
    y_edges = []
    for i in range(nb + 1):
        base = -712 - i * 66 - (i ** 1.35) * 4
        ys = base + 26 * np.sin(xs / 260 + phase[0] + i * 0.7) + 14 * np.sin(xs / 97 + phase[1] + i * 1.3)
        y_edges.append(ys)
    path_x = lambda yy: 140 * math.sin(yy / 380.0) - 120
    for i in range(nb):
        top = list(zip(xs, y_edges[i]))
        bot = list(zip(xs[::-1], y_edges[i + 1][::-1]))
        poly = Polygon(top + bot).buffer(0)
        floor = -28 - i * 18 - int(i ** 1.25)
        light = min(196, 168 + i)
        ftex = 'SCRKGR' if i < 3 else ('SCGRAS' if i % 5 else 'SCRKGR')
        band = Sec(floor=floor, ceil=SKYH, ftex=ftex, light=light, riser='SCROCK', name='valley',
                   special=XG_VALLEY)
        m.add(poly.intersection(box(-1700, -2800, 1700, -700)), band)
        # A winding dirt track down the slope.
        yc = float(np.mean(y_edges[i]))
        px = path_x(yc)
        trk = Polygon([(px - 40, y_edges[i].max() + 30), (px + 40, y_edges[i].max() + 30),
                       (path_x(yc - 66) + 40, y_edges[i + 1].min() - 30), (path_x(yc - 66) - 40, y_edges[i + 1].min() - 30)])
        m.add(trk.intersection(poly), Sec(floor=floor, ceil=SKYH, ftex='SCDIRT', light=light, riser='SCROCK',
                                         name='valley', special=XG_VALLEY))
        if i % 3 == 1 and i > 2:
            for k in range(3):
                fx = rs.uniform(-1300, 1300)
                fy = float(np.interp(fx, xs, (y_edges[i] + y_edges[i + 1]) / 2))
                m.thing(fx, fy, T['FIREFLY'], zoff=24)
        if 3 < i < nb - 2 and i % 2 == 0:
            for k in range(2):
                tx = rs.uniform(-1500, 1500)
                if abs(tx - px) < 160:
                    continue
                ty = float(np.interp(tx, xs, (y_edges[i] + y_edges[i + 1]) / 2))
                m.thing(tx, ty, T['TREE'], angle=int(rs.uniform(0, 360)))

    # Sun flare: far beyond the valley in the south-west, high in the sky.
    m.thing(-1350, -2650, T['SUNFLARE'], zabs=40)

    # ------------------------------------------------------------- town base
    plaza = Sec(floor=0, ftex='SCCOBB', light=168, name='plaza', special=XG_PLAZA, wall='SCFORT')
    m.add(box(-840, -520, 760, 760), plaza)

    # ----------------------------------------------------------- town wall
    walk = Sec(floor=160, ftex='SCFLAG', light=184, riser='SCFORT', wall='SCFORT', name='walk',
               special=XG_PLAZA, rail='SCBALU', rail_to=('plaza',))
    m.add(box(-1240, -684, 1240, -520), walk)
    parapet = Sec(floor=192, ftex='SCFLAG', light=184, riser='SCFORT', wall='SCFORT', name='parapet', special=XG_PLAZA)
    m.add(box(-1240, -708, 1240, -684), parapet)
    merlon = Sec(floor=244, ftex='SCFLAG', light=184, riser='SCFORT', wall='SCFORT', name='merlon', special=XG_PLAZA)
    for x in range(-1232, 1232, 64):
        m.add(box(x, -708, x + 32, -684), merlon)
    # Corner towers at both ends of the wall walk.
    for sx in (-1, 1):
        cx = sx * 1176
        tower = Sec(floor=208, ftex='SCFLAG', light=184, riser='SCFORT', wall='SCFORT', name='tower', special=XG_PLAZA)
        m.add(box(cx - 72, -736, cx + 72, -576), tower)
        tm = Sec(floor=264, ftex='SCFLAG', light=184, riser='SCFORT', wall='SCFORT', name='tmerlon', special=XG_PLAZA)
        for k in range(5):
            m.add(box(cx - 72 + k * 32, -736, cx - 56 + k * 32, -720), tm)
        for k in range(2):
            a, b = 1040 + 32 * k, 1072 + 32 * k
            g = box(a, -680, b, -600) if sx > 0 else box(-b, -680, -a, -600)
            m.add(g, Sec(floor=176 + k * 16, ftex='SCSTEP', light=184, riser='SCSTEPR', name='tstep',
                         special=XG_PLAZA))
        m.thing(cx, -656, T['BRAZIER'], zoff=0)
        m.thing(cx - 40, -600, T['BANNER'], angle=90, zabs=200)

    # Gatehouse recess with a closed gate.
    alcove = Sec(floor=0, ceil=144, ftex='SCFLAG', ctex='SCFLAG', light=128, riser='SCFORT', upper='SCFORT',
                 wall='SCFORT', name='alcove', special=XG_ALCOVE)
    m.add(box(-96, -568, 96, -520), alcove)
    m.add(box(-64, -584, 64, -568), Sec(solid=True, wall='SCGATE'))

    # Stairs up to the wall walk (east and west, 9 steps of 16).
    for sx in (-1, 1):
        for k in range(9):
            x0 = 360 + k * 48
            fl = 16 * (k + 1)
            st = Sec(floor=fl, ftex='SCSTEP', light=172, riser='SCSTEPR', name='stair', special=XG_PLAZA,
                     rail='SCBALU', rail_to=('plaza',) if fl >= 64 else ())
            g = box(x0, -520, x0 + 48, -456) if sx > 0 else box(-x0 - 48, -520, -x0, -456)
            m.add(g, st)
        land = Sec(floor=160, ftex='SCFLAG', light=176, riser='SCASHLR', name='stair', special=XG_PLAZA,
                   rail='SCBALU', rail_to=('plaza',))
        m.add(box(792, -520, 840, -456) if sx > 0 else box(-840, -520, -792, -456), land)
        # Braziers at the foot of each stair.
        m.thing(sx * 330, -490, T['BRAZIER'])

    # Torches on the inner face of the wall.
    for x in (-560, -240, 240, 560, -1000, 1000):
        m.thing(x, -514, T['TORCH'], angle=90, zabs=120)
    m.thing(-128, -514, T['TORCH'], angle=90, zabs=96)
    m.thing(128, -514, T['TORCH'], angle=90, zabs=96)
    # Banners hanging from the wall walk.
    for x in (-680, -180, 180, 680):
        m.thing(x, -512, T['BANNER'], angle=90, zabs=152)

    # ------------------------------------------------------------- canal
    quayw = Sec(floor=0, ftex='SCFLAG', light=160, riser='SCASHLR', name='quay', special=XG_PLAZA)
    m.add(box(-1000, -520, -920, 760), quayw)
    canal = Sec(floor=-56, ftex='SCWAT1', light=150, riser='SCASHLR', name='canal', special=XG_CANAL)
    m.add(box(-920, -520, -840, 760), canal)
    # Humped bridge: slices rising to the middle, with balustrades.
    hump = [6, 12, 16, 16, 12, 6]
    for k, h in enumerate(hump):
        x0 = -920 + k * (80 / len(hump))
        bsec = Sec(floor=h, ftex='SCPLNK', light=164, riser='SCSTEPR', name='bridge', special=XG_PLAZA,
                   rail='SCBALU', rail_to=('canal',))
        m.add(box(x0, 40, x0 + 80 / len(hump), 136), bsec)
    m.thing(-930, 30, T['LAMPPOST'])
    m.thing(-830, 146, T['LAMPPOST'])

    # ----------------------------------------------------------- buildings
    def building(g, tex, eave=192, roof=None, roof_xy=None, roof_angle=0, smoke=None):
        sec = Sec(floor=eave, ftex='SCROOF', light=168, riser=tex, wall=tex, name='building', special=XG_PLAZA)
        x0, y0, x1, y1 = g.bounds
        sec.anchor = (x0, y0)
        m.add(g, sec)
        if roof:
            rx, ry = roof_xy or ((x0 + x1) / 2, (y0 + y1) / 2)
            m.thing(rx, ry, T[roof], angle=roof_angle, zabs=eave)
        if smoke:
            m.thing(smoke[0], smoke[1], T['SMOKE'], zabs=eave + 150)
        return sec

    # North row (facades face south onto the plaza).
    fronts = [700, 716, 696, 712, 700, 708]
    texs = ['SCFACA', 'SCFACC', 'SCFACB', 'SCFACC', 'SCFACA', 'SCFACB']
    for k in range(6):
        x0 = -760 + 256 * k
        y0 = fronts[k]
        g = box(x0, y0, x0 + 256, 1000)
        sec = building(g, texs[k], roof='ROOFN', roof_xy=(x0 + 128, y0 + 150), roof_angle=270,
                       smoke=(x0 + 200, y0 + 210) if k % 2 == 0 else None)
        # The facade texture is anchored at the building's left corner when seen from the south.
        sec.anchor = (x0 + 256, y0)
    m.add(box(-1000, 760, -760, 1000), Sec(floor=192, ftex='SCROOF', riser='SCFACB', wall='SCFACB', name='building',
                                            special=XG_PLAZA, anchor=(-760, 760)))
    m.thing(-880, 880, T['ROOFE1'], angle=0, zabs=192)
    # West row (facades face east onto the canal quay).
    for k in range(5):
        y0 = -520 + 256 * k
        g = box(-1200, y0, -1000, y0 + 256)
        sec = building(g, ['SCFACB', 'SCFACA', 'SCFACC', 'SCFACA', 'SCFACB'][k], roof='ROOFW',
                       roof_xy=(-1100, y0 + 128), roof_angle=0, smoke=(-1140, y0 + 60) if k % 2 else None)
        sec.anchor = (-1000, y0)
    # East: arcade building (shops behind a colonnade) plus corner houses.
    arcade = Sec(floor=8, ceil=136, ftex='SCPLNK', ctex='SCCEIL', light=120, riser='SCSTEPR', upper='SCFACU',
                 wall='SCSHOP', name='arcade', special=XG_WARM, anchor=(760, -300))
    m.add(box(760, -300, 1000, 500), arcade)
    for k in range(7):
        py = -300 + 16 + k * 128 if k < 6 else 500 - 24
        m.add(box(760, py - 4, 784, py + 20) if k < 6 else box(760, 476, 784, 500), Sec(solid=True, wall='SCASHLR'))
    for k in range(6):
        m.thing(830, -236 + k * 128, T['LANTERN'], zabs=104)
    m.add(box(1000, -300, 1100, 500), Sec(solid=True, wall='SCSHOP'))
    e1 = building(box(760, 500, 1000, 760), 'SCFACA', roof='ROOFE1', roof_angle=180)
    e1.anchor = (760, 760)
    e2 = building(box(760, -520, 1000, -300), 'SCFACC', roof='ROOFE2', roof_angle=180, smoke=(900, -380))
    e2.anchor = (760, -300)

    # -------------------------------------------------------------- fountain
    fx, fy = 0, 110
    rim = Sec(floor=24, ftex='SCFLAG', light=172, riser='SCASHLR', name='rim', special=XG_PLAZA)
    m.add(octagon(fx, fy, 184), rim)
    water = Sec(floor=6, ftex='SCWAT1', light=168, riser='SCASHLR', name='water', special=XG_CANAL)
    m.add(octagon(fx, fy, 160), water)
    ped = Sec(floor=56, ftex='SCFLAG', light=176, riser='SCASHLR', name='ped', special=XG_PLAZA)
    m.add(octagon(fx, fy, 36), ped)
    m.thing(fx, fy, T['STATUE'], angle=270, zabs=56)
    m.thing(fx, fy, T['FOUNTAIN'], zabs=150)
    m.thing(fx, fy, T['WATERSURF'], zabs=7)
    # Fountain basin corners: low lamps.
    for a in range(4):
        ang = math.radians(45 + 90 * a)
        m.thing(fx + 230 * math.cos(ang), fy + 230 * math.sin(ang), T['LAMPPOST'])

    # ---------------------------------------------------------------- market
    stalls = [(-420, 330, 'STALL1', 300), (420, 330, 'STALL2', 240), (-470, -160, 'STALL3', 30),
              (470, -160, 'STALL1', 150), (-120, 470, 'STALL2', 270), (160, -250, 'STALL3', 90)]
    for sx, sy, st, ang in stalls:
        m.thing(sx, sy, T[st], angle=ang)
        a = math.radians(ang)
        m.thing(sx + 70 * math.cos(a) - 50 * math.sin(a), sy + 70 * math.sin(a) + 50 * math.cos(a), T['BARREL'])
        m.thing(sx + 60 * math.cos(a) + 60 * math.sin(a), sy + 60 * math.sin(a) - 60 * math.cos(a), T['CRATE'],
                angle=ang + 17)
    m.thing(-330, 300, T['FIGURE'], angle=200)
    m.thing(530, -110, T['FIGURE'], angle=200)
    m.thing(340, 360, T['FIGURE'], angle=300)
    for (x, y) in [(-700, 600), (600, 600), (-700, -380), (640, -380), (700, 120), (-760, 120)]:
        m.thing(x, y, T['LAMPPOST'])
    for (x, y) in [(-640, 660), (-260, 655), (260, 660), (600, 664)]:
        m.thing(x, y, T['TORCH'], angle=270, zabs=112)

    # ---------------------------------------------------------------- player
    m.thing(0, 620, T['PLAYER'], angle=270)
    return m


if __name__ == '__main__':
    mb = build().build()
    print(mb.stats())
