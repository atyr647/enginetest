"""Generate the showcase map (UDMF TEXTMAP) from painter-ordered shapes.

Own code (MIT). Requires shapely >= 2.
Each shape is a polygon plus a Sector description; later shapes override
earlier ones. Lines, sidedefs and textures are derived automatically.
"""
import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely import set_precision
from shapely.geometry import Polygon, box, Point, LineString, MultiPolygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

SKY = 'F_SKY1'
SKYH = 384          # outdoor sky ceiling height
GRID = 1.0


@dataclass
class Sec:
    floor: float = 0
    ceil: float = SKYH
    ftex: str = 'SCCOBB'
    ctex: str = SKY
    light: int = 160
    wall: str = 'SCASHLR'      # one-sided wall facing this sector (default)
    riser: str = 'SCASHLR'     # lower texture when this floor is the higher one
    upper: str = 'SCFORT'      # upper texture when this ceiling is the lower one
    special: int = 0
    tag: int = 0
    name: str = ''
    rail: str = ''             # mid texture on lines to sectors named in rail_to
    rail_to: tuple = ()
    solid: bool = False        # void: cuts a hole, 'wall' is its face texture
    anchor: tuple = None       # texture x-offset anchor (defaults to shape bounds min)


@dataclass
class Shape:
    geom: object
    sec: Sec
    region: object = None


@dataclass
class Thing:
    x: float
    y: float
    type: int
    angle: int = 0
    zoff: float = 0
    zabs: float = None


def octagon(cx, cy, r, rot=22.5):
    return Polygon([(cx + r * math.cos(math.radians(rot + 45 * i)), cy + r * math.sin(math.radians(rot + 45 * i)))
                    for i in range(8)])


def ngon(cx, cy, r, n, rot=0.0):
    return Polygon([(cx + r * math.cos(math.radians(rot + 360 / n * i)), cy + r * math.sin(math.radians(rot + 360 / n * i)))
                    for i in range(n)])


class MapBuilder:
    def __init__(self):
        self.shapes = []
        self.things = []

    def add(self, geom, sec):
        geom = set_precision(geom, GRID)
        if not geom.is_empty:
            self.shapes.append(Shape(geom, sec))
        return sec

    def thing(self, x, y, type, angle=0, zoff=0, zabs=None):
        self.things.append(Thing(x, y, type, angle, zoff, zabs))

    # ------------------------------------------------------------------
    def resolve(self):
        covered = None
        for s in reversed(self.shapes):
            if covered is None:
                s.region = s.geom
                covered = s.geom
            else:
                s.region = s.geom.difference(covered, grid_size=GRID)
                covered = covered.union(s.geom, grid_size=GRID)
        self.shapes = [s for s in self.shapes if s.region is not None and not s.region.is_empty
                       and s.region.area > 1.0]
        polys = []
        owners = []
        for i, s in enumerate(self.shapes):
            geoms = s.region.geoms if hasattr(s.region, 'geoms') else [s.region]
            for g in geoms:
                if isinstance(g, Polygon) and g.area > 0.5:
                    polys.append(g)
                    owners.append(i)
        self.polys, self.owners = polys, owners
        self.tree = STRtree(polys)

    def shape_at(self, x, y):
        p = Point(x, y)
        for idx in self.tree.query(p):
            if self.polys[idx].covers(p):
                return self.owners[idx]
        return None

    def floor_at(self, x, y):
        i = self.shape_at(x, y)
        return self.shapes[i].sec.floor if i is not None else 0

    # ------------------------------------------------------------------
    def build(self):
        self.resolve()
        boundaries = shapely.union_all([p.boundary for p in self.polys], grid_size=GRID)
        segs = []
        lines = boundaries.geoms if hasattr(boundaries, 'geoms') else [boundaries]
        for ln in lines:
            cs = list(ln.coords)
            for a, b in zip(cs[:-1], cs[1:]):
                if a != b:
                    segs.append((a, b))

        # Classify the planar faces formed by the noded boundaries. Sampling the painter-ordered
        # shapes directly can miss slivers (grid snapping leaves tiny gaps/overlaps), which yields
        # dangling lines and one-sided lines whose back faces a sector -- this crashes Doomsday's
        # sky-fix renderer and confuses node builders. Each face takes the owner of its interior
        # point; small unowned slivers are merged into the neighbour sharing the longest border.
        faces = [f for f in shapely.get_parts(shapely.polygonize(list(lines))) if f.area > 1e-6]
        face_owner = [self.shape_at(*f.point_on_surface().coords[0]) for f in faces]
        ftree = STRtree(faces)
        for _ in range(4):
            changed = False
            for fi, f in enumerate(faces):
                if face_owner[fi] is not None or f.area > 4096:
                    continue
                best, blen = None, 0.0
                for nj in ftree.query(f.buffer(0.01)):
                    if nj == fi or face_owner[nj] is None:
                        continue
                    shared = f.boundary.intersection(faces[nj].boundary).length
                    if shared > blen:
                        best, blen = face_owner[nj], shared
                if best is not None:
                    face_owner[fi] = best
                    changed = True
            if not changed:
                break

        def side_shape(x, y):
            pt = Point(x, y)
            for fi in ftree.query(pt):
                if faces[fi].contains(pt):
                    return face_owner[fi]
            return None

        vid = {}
        verts = []

        def V(p):
            key = (round(p[0], 3), round(p[1], 3))
            if key not in vid:
                vid[key] = len(verts)
                verts.append(key)
            return vid[key]

        sectors = []
        sec_index = {}

        def S(shape_idx):
            sec = self.shapes[shape_idx].sec
            if id(sec) not in sec_index:
                sec_index[id(sec)] = len(sectors)
                sectors.append(sec)
            return sec_index[id(sec)]

        linedefs = []
        sidedefs = []
        eps = 0.05
        for a, b in segs:
            ax, ay = a
            bx, by = b
            dx, dy = bx - ax, by - ay
            L = math.hypot(dx, dy)
            if L < 0.01:
                continue
            nx, ny = dy / L, -dx / L          # right-hand normal
            mx, my = (ax + bx) / 2, (ay + by) / 2
            r = side_shape(mx + nx * eps, my + ny * eps)
            l = side_shape(mx - nx * eps, my - ny * eps)
            rs = self.shapes[r].sec if r is not None else None
            ls = self.shapes[l].sec if l is not None else None
            r_open = rs is not None and not rs.solid
            l_open = ls is not None and not ls.solid
            if not r_open and not l_open:
                continue
            if r == l:
                continue
            if rs is not None and ls is not None and rs is ls:
                continue
            if not r_open:
                # Flip so that the open sector is on the front (right) side.
                a, b = b, a
                ax, ay, bx, by = bx, by, ax, ay
                dx, dy = -dx, -dy
                r, l = l, r
                rs, ls = ls, rs
                r_open, l_open = l_open, r_open
            front_sec = rs
            ux, uy = dx / L, dy / L

            def xoff(owner_idx, x0=ax, y0=ay):
                sh = self.shapes[owner_idx] if owner_idx is not None else None
                if sh is not None:
                    anc = sh.sec.anchor or (sh.geom.bounds[0], sh.geom.bounds[1])
                else:
                    anc = (0, 0)
                v = (x0 - anc[0]) * ux + (y0 - anc[1]) * uy
                return int(round(v))

            line = {'v1': V(a), 'v2': V(b)}
            if not l_open:
                face = ls.wall if ls is not None else front_sec.wall
                owner = l if ls is not None else r
                sd = {'sector': S(r), 'texturemiddle': face, 'offsetx': xoff(owner)}
                sidedefs.append(sd)
                line['sidefront'] = len(sidedefs) - 1
                line['blocking'] = True
            else:
                back_sec = ls
                fs = {'sector': S(r)}
                bs = {'sector': S(l)}
                # Front side textures (seen from front sector).
                if back_sec.floor > front_sec.floor:
                    fs['texturebottom'] = back_sec.riser
                    fs['offsetx'] = xoff(l)
                if front_sec.floor > back_sec.floor:
                    bs['texturebottom'] = front_sec.riser
                    bs['offsetx'] = -xoff(r, bx, by)
                both_sky = front_sec.ctex == SKY and back_sec.ctex == SKY
                if back_sec.ceil < front_sec.ceil and not both_sky:
                    fs['texturetop'] = back_sec.upper
                    fs['offsetx'] = xoff(l)
                if front_sec.ceil < back_sec.ceil and not both_sky:
                    bs['texturetop'] = front_sec.upper
                    bs['offsetx'] = -xoff(r, bx, by)
                rail = None
                if front_sec.rail and back_sec.name in front_sec.rail_to:
                    rail = front_sec.rail
                elif back_sec.rail and front_sec.name in back_sec.rail_to:
                    rail = back_sec.rail
                if rail:
                    fs['texturemiddle'] = rail
                    bs['texturemiddle'] = rail
                    fs.setdefault('offsetx', xoff(r))
                    line['blocking'] = True
                    line['dontpegbottom'] = True
                sidedefs.append(fs)
                line['sidefront'] = len(sidedefs) - 1
                sidedefs.append(bs)
                line['sideback'] = len(sidedefs) - 1
                line['twosided'] = True
            linedefs.append(line)

        self.out_verts, self.out_lines, self.out_sides, self.out_sectors = verts, linedefs, sidedefs, sectors
        return self

    # ------------------------------------------------------------------
    def textmap(self):
        o = ['namespace = "doom";', '']

        def blk(kind, kv):
            o.append(kind)
            o.append('{')
            for k, v in kv.items():
                if isinstance(v, bool):
                    o.append('%s = %s;' % (k, 'true' if v else 'false'))
                elif isinstance(v, str):
                    o.append('%s = "%s";' % (k, v))
                elif isinstance(v, float):
                    o.append('%s = %.3f;' % (k, v))
                else:
                    o.append('%s = %d;' % (k, v))
            o.append('}')
            o.append('')

        for t in self.things:
            # Doomsday spawns UDMF things relative to the floor (MSF_Z_FLOOR).
            z = t.zabs - self.floor_at(t.x, t.y) if t.zabs is not None else t.zoff
            kv = {'x': float(t.x), 'y': float(t.y), 'z': float(z), 'angle': t.angle, 'type': t.type}
            for k in ('skill1', 'skill2', 'skill3', 'skill4', 'skill5', 'single', 'coop', 'dm'):
                kv[k] = True
            blk('thing', kv)
        for x, y in self.out_verts:
            blk('vertex', {'x': float(x), 'y': float(y)})
        for ln in self.out_lines:
            blk('linedef', ln)
        for sd in self.out_sides:
            kv = {'sector': sd['sector']}
            # Omit absent textures: Doomsday would treat "-" as a texture name.
            for k in ('texturetop', 'texturemiddle', 'texturebottom'):
                if sd.get(k):
                    kv[k] = sd[k]
            if sd.get('offsetx'):
                kv['offsetx'] = sd['offsetx']
            blk('sidedef', kv)
        for s in self.out_sectors:
            kv = {'heightfloor': int(s.floor), 'heightceiling': int(s.ceil), 'texturefloor': s.ftex,
                  'textureceiling': s.ctex, 'lightlevel': int(s.light)}
            if s.special:
                kv['special'] = s.special
            if s.tag:
                kv['id'] = s.tag
            blk('sector', kv)
        return '\n'.join(o) + '\n'

    def hexen_lumps(self):
        """Binary Hexen-format map lumps (in WAD order, after the map marker).

        Doomsday 2.3.1's UDMF importer adds every sidedef to the *front* side of its line, so
        two-sided UDMF lines lose their back side (wrong textures, crash in the sky-fix renderer).
        The Hexen format keeps per-thing Z (floor-relative) and is imported correctly; a minimal
        BEHAVIOR lump marks the map as Hexen format. Doomsday builds its own BSP and blockmap.
        """
        import struct

        def name8(s):
            return (s or '-').upper().encode('ascii')[:8].ljust(8, b'\0')

        things = bytearray()
        for i, t in enumerate(self.things):
            z = t.zabs - self.floor_at(t.x, t.y) if t.zabs is not None else t.zoff
            # flags: all skills (0x7) + single/coop/deathmatch (0x700)
            things += struct.pack('<hhhhhhhB5B', 0, int(round(t.x)), int(round(t.y)), int(round(z)),
                                  int(t.angle), t.type, 0x707, 0, 0, 0, 0, 0, 0)
        lines = bytearray()
        for ln in self.out_lines:
            fl = 0
            if ln.get('blocking'):
                fl |= 0x1
            if ln.get('twosided'):
                fl |= 0x4
            if ln.get('dontpegtop'):
                fl |= 0x8
            if ln.get('dontpegbottom'):
                fl |= 0x10
            lines += struct.pack('<hhhB5Bhh', ln['v1'], ln['v2'], fl, 0, 0, 0, 0, 0, 0,
                                 ln['sidefront'], ln.get('sideback', -1))
        sides = bytearray()
        for sd in self.out_sides:
            sides += struct.pack('<hh8s8s8sh', int(sd.get('offsetx', 0)), int(sd.get('offsety', 0)),
                                 name8(sd.get('texturetop')), name8(sd.get('texturebottom')),
                                 name8(sd.get('texturemiddle')), sd['sector'])
        verts = bytearray()
        for x, y in self.out_verts:
            assert float(x).is_integer() and float(y).is_integer() and abs(x) < 32768 and abs(y) < 32768, (x, y)
            verts += struct.pack('<hh', int(x), int(y))
        secs = bytearray()
        for s in self.out_sectors:
            secs += struct.pack('<hh8s8shhh', int(s.floor), int(s.ceil), name8(s.ftex), name8(s.ctex),
                                int(s.light), int(s.special or 0), int(s.tag or 0))
        behavior = b'ACS\0' + struct.pack('<ii', 8, 0)
        return [('THINGS', bytes(things)), ('LINEDEFS', bytes(lines)), ('SIDEDEFS', bytes(sides)),
                ('VERTEXES', bytes(verts)), ('SECTORS', bytes(secs)), ('BEHAVIOR', behavior)]

    def stats(self):
        return 'vertices=%d lines=%d sides=%d sectors=%d things=%d' % (
            len(self.out_verts), len(self.out_lines), len(self.out_sides), len(self.out_sectors), len(self.things))
