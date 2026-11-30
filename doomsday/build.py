#!/usr/bin/env python3
"""Build the Doomsday 2.3 showcase: "hilltop fortress-town market plaza at dusk".

Outputs (in ./build/):
  showcase.wad                     MAP01-MAP06 (Hexen-format binary maps, one per viewpoint; see tools/mapgen.py), palettised fallback textures/flats, PNAMES/TEXTURE1, sprite
  showcase.pk3                     high-resolution replacements (textures/, flats/, lightmaps/)
  net.enginetest.showcase.pack/    Info (GL2 model + particle assets), defs/*.ded, models/ (OBJ, MD5, MD2)

Usage:  python3 build.py [--fast]     (--fast halves hi-res texture density)
Requires numpy, Pillow, shapely>=2 (pip install numpy pillow shapely).
"""
import io
import math
import os
import shutil
import sys
import zipfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))

import layout                                   # noqa: E402
import models as MD                             # noqa: E402
import textures as TX                           # noqa: E402
import wadlib                                   # noqa: E402
from meshlib import Mesh, rot_y                 # noqa: E402
from texlib import downsample, to8, fbm         # noqa: E402

OUT = os.path.join(HERE, 'build')
PACK_ID = 'net.enginetest.showcase'
PACK = os.path.join(OUT, PACK_ID + '.pack')
IWAD_CANDIDATES = ['/usr/share/games/doom/freedoom2.wad', '/usr/share/doom/freedoom2.wad',
                   os.path.join(HERE, 'freedoom2.wad')]
FAST = '--fast' in sys.argv
T = layout.T


def log(*a):
    print('[build]', *a, flush=True)


def png_bytes(arr):
    b = io.BytesIO()
    Image.fromarray(to8(arr)).save(b, 'PNG', optimize=False)
    return b.getvalue()


# --------------------------------------------------------------- textures ---

def build_textures(wad, pk3, palette, iwad_pnames):
    """Hi-res PNGs into the PK3 (Textures/Flats schemes) plus palettised fallbacks in the WAD."""
    patches, texdefs = [], []
    base = len(iwad_pnames)
    for name, (wu, hu, gen, ppu) in TX.WALLS.items():
        S = max(1, ppu // 2) if FAST else ppu
        img = gen(S)
        pk3['textures/%s.png' % name] = png_bytes(img)
        lo = downsample(img, S)
        rgb = to8(lo[..., :3])
        alpha = lo[..., 3] > 0.5 if lo.shape[-1] == 4 else None
        idx = wadlib.quantize(rgb, palette)
        # Split into patches of at most 128 rows (Doom patches are limited to < 255 rows).
        parts = []
        for y0 in range(0, hu, 128):
            pname = 'SP%04d' % len(patches)
            sub = idx[y0:y0 + 128]
            sa = alpha[y0:y0 + 128] if alpha is not None else None
            patches.append((pname, wadlib.doom_picture(sub, sa)))
            parts.append((base + len(patches) - 1, 0, y0))
        texdefs.append((name, wu, hu, parts))
        log('texture', name, img.shape[1], 'x', img.shape[0])
    wad.add('PNAMES', wadlib.pnames_lump(list(iwad_pnames) + [p for p, _ in patches]))
    wad.add('TEXTURE1', wadlib.texture1_lump(texdefs))
    wad.add('P_START')
    for p, d in patches:
        wad.add(p, d)
    wad.add('P_END')
    wad.add('F_START')
    for name, (gen, ppu) in TX.FLATS.items():
        S = max(1, ppu // 2) if FAST else ppu
        img = gen(S)
        pk3['flats/%s.png' % name] = png_bytes(img)
        lo = to8(downsample(img, S)[..., :3])
        wad.add(name, bytes(wadlib.quantize(lo, palette).tobytes()))
        log('flat', name, img.shape[1])
    wad.add('F_END')


def build_lightmaps(pk3):
    """Shiny (environment) map for water reflections and a soft flare for halos."""
    h, w = 128, 256
    v = np.linspace(0, 1, h)[:, None] * np.ones((1, w))
    sky = np.stack([0.25 + 0.75 * v, 0.18 + 0.42 * v, 0.30 + 0.05 * v], -1)
    n = fbm(h, w, 2.4, 901)
    sky *= (0.8 + 0.4 * n[..., None])
    pk3['lightmaps/SCSHINY.png'] = png_bytes(np.clip(sky, 0, 1))
    yy, xx = np.mgrid[0:128, 0:128] / 127.0 * 2 - 1
    d = np.sqrt(xx * xx + yy * yy)
    a = np.clip(1 - d, 0, 1) ** 2
    pk3['lightmaps/SCFLARE.png'] = png_bytes(np.stack([a, a, a], -1))


def particle_textures(dst):
    os.makedirs(dst, exist_ok=True)
    yy, xx = np.mgrid[0:64, 0:64] / 63.0 * 2 - 1
    d = np.sqrt(xx * xx + yy * yy)
    # 00: soft puff (smoke, spray)
    n = fbm(64, 64, 2.0, 950)
    puff = np.clip(1 - d, 0, 1) ** 1.6 * (0.6 + 0.6 * n)
    Image.fromarray(to8(np.dstack([np.ones_like(d)] * 3 + [np.clip(puff, 0, 1)]))).save(os.path.join(dst, 'puff.png'))
    # 01: flame tongue (bright core, tapered top)
    fx = xx / np.clip(1.0 - (yy + 1) * 0.35, 0.2, 1)
    fd = np.sqrt(fx * fx + (yy * 0.8) ** 2)
    fl = np.clip(1 - fd, 0, 1) ** 1.3
    col = np.dstack([np.ones_like(fl), 0.55 + 0.45 * fl, 0.15 + 0.6 * fl ** 3, fl])
    Image.fromarray(to8(col)).save(os.path.join(dst, 'flame.png'))
    # 02: glow dot (fireflies, embers)
    g = np.exp(-d * d * 9)
    Image.fromarray(to8(np.dstack([np.ones_like(g)] * 3 + [g]))).save(os.path.join(dst, 'glow.png'))


# ------------------------------------------------------------------ models ---

def wall_torch():
    """Iron wall bracket with a pitch-soaked torch; flames come from particles."""
    m = Mesh()
    m.box('iron', (-2, 0, -6), (4, 10, 18))                           # wall plate (against the wall, -X)
    m.box('iron', (6, 0, -2), (16, 2.5, 2.5))                         # arm
    m.torus('iron', (12, 0, 0), 4, 1.0, seg=10, sides=4)              # ring
    m.cylinder('darkwood', (12, 0, -12), 2.2, 24, seg=8, radius_top=3.0, rot=rot_y(-12))
    m.cylinder('coals', (14.5, 0, 11), 3.6, 5, seg=8, radius_top=3.0, rot=rot_y(-12))
    return m


PROPS = {
    # key: (mesh factory, radius, height, solid)
    'TORCH': (wall_torch, 8, 16, False),
    'BRAZIER': (MD.brazier, 20, 44, True),
    'LAMPPOST': (MD.lamppost, 10, 128, True),
    'STALL1': (lambda: MD.stall('cloth_red'), 48, 96, True),
    'STALL2': (lambda: MD.stall('cloth_green'), 48, 96, True),
    'STALL3': (lambda: MD.stall('cloth_blue'), 48, 96, True),
    'STATUE': (MD.statue, 24, 120, True),
    'BANNER': (lambda: MD.banner_mesh('banner_a'), 8, 16, False),
    'ROOFN': (lambda: MD.roof(300, 256), 8, 16, False),
    'ROOFW': (lambda: MD.roof(200, 256), 8, 16, False),
    'ROOFE1': (lambda: MD.roof(240, 256), 8, 16, False),
    'ROOFE2': (lambda: MD.roof(240, 220), 8, 16, False),
    'LANTERN': (MD.lantern, 6, 16, False),
    'BARREL': (MD.barrel, 14, 36, True),
    'CRATE': (MD.crate, 16, 28, True),
    'TREE': (lambda: MD.tree(3), 12, 140, True),
    'WATERSURF': (MD.water_disc, 8, 4, False),
}
EFFECT_ONLY = {'SMOKE': 4, 'FIREFLY': 4, 'FOUNTAIN': 4, 'SUNFLARE': 4}


def build_models(materials):
    mdir = os.path.join(PACK, 'models')
    os.makedirs(mdir, exist_ok=True)
    info = []
    # Props are written as single-joint MD5 meshes: Doomsday 2.3's asset importer reads OBJ files
    # past EOF (ModelDrawable/NativeFile bug), while MD5 loads reliably and supports per-mesh materials.
    from meshlib import write_md5
    for key, (fn, *_r) in PROPS.items():
        mesh = fn()
        base = os.path.join(mdir, key.lower())
        write_md5(base + '.md5mesh', base + '.md5anim', mesh, [('root', -1, (0, 0, 0))],
                  [[((0, 0, 0), (0, 0, 0, 1))]], shader_names={m: materials[m]['diffuseMap'] for m in mesh.order})
        info.append(model_asset(key, 'models/%s.md5mesh' % key.lower(), mesh.order, materials))
        log('model', key, sum(len(mesh.parts[m]['f']) for m in mesh.order), 'tris')
    # Skeletal townsfolk (MD5 mesh + idle animation, 18 joints).
    mesh, J, frames = MD.figure()
    write_md5(os.path.join(mdir, 'figure.md5mesh'), os.path.join(mdir, 'figure.md5anim'), mesh, J, frames,
              shader_names={m: materials[m]['diffuseMap'] for m in mesh.order})
    info.append(model_asset('FIGURE', 'models/figure.md5mesh', mesh.order, materials,
                            extra='    group animation {\n'
                                  '        state SC_FIGURE { sequence @0 {} }\n'
                                  '    }\n'))
    return info


def model_asset(key, path, order, materials, extra=''):
    s = ['asset model.thing.sc_%s {' % key.lower(),
         '    path = "%s"' % path,
         '    front <1, 0, 0>',
         '    up    <0, 0, 1>',
         '    material {']
    for k, mat in enumerate(order):
        maps = materials.get(mat)
        if not maps:
            continue
        s.append('        @%d {' % k)
        for mk in ('diffuseMap', 'normalMap', 'specularMap', 'emissiveMap'):
            if mk in maps:
                s.append('            %s = "models/%s"' % (mk, maps[mk]))
        s.append('        }')
    s.append('    }')
    if extra:
        s.append(extra.rstrip('\n'))
    s.append('}')
    return '\n'.join(s)


# --------------------------------------------------------------------- DED ---

FIRE = (1.0, 0.62, 0.28)


def ded_things():
    o = ['# Showcase things (generated by build.py)', 'Header { Version = 6; }', '',
         'Sprite { ID = "SCPR"; }', '']
    flick = [1.0, 0.92, 1.06, 0.95]
    lit = {'TORCH': 4, 'BRAZIER': 4, 'LAMPPOST': 1, 'LANTERN': 4, 'SUNFLARE': 1, 'FIREFLY': 1}
    allkeys = list(PROPS) + list(EFFECT_ONLY) + ['FIGURE']
    for key in allkeys:
        if key in PROPS:
            _, rad, hgt, solid = PROPS[key]
        elif key == 'FIGURE':
            rad, hgt, solid = 12, 64, True
        else:
            rad, hgt, solid = EFFECT_ONLY[key], 8, False
        flags = ['nogravity'] + (['solid'] if solid else ['noblockmap'])
        sid = 'SC_' + key
        o += ['Thing {', '  ID = "SC_%s";' % key, '  DoomEd number = %d;' % T[key],
              '  Spawn state = "%s";' % sid, '  Radius = %d;' % rad, '  Height = %d;' % hgt,
              '  Mass = 1000;', '  Spawn health = 1000;', '  Flags = %s;' % ' | '.join(flags), '}', '']
        n = lit.get(key, 0)
        if n <= 1:
            o += ['State {', '  ID = "%s";' % sid, '  Sprite = "SCPR";', '  Frame = 0;'] + \
                 (['  Flags = fullbright;'] if n else []) + ['  Tics = -1;', '  Next state = "%s";' % sid, '}', '']
        else:
            names = [sid] + ['%s_%d' % (sid, i) for i in range(1, n)]
            for i, nm in enumerate(names):
                o += ['State {', '  ID = "%s";' % nm, '  Sprite = "SCPR";', '  Frame = 0;', '  Flags = fullbright;',
                      '  Tics = %d;' % (3 + i % 2), '  Next state = "%s";' % names[(i + 1) % n], '}', '']
    return '\n'.join(o) + '\n'


def ded_lights():
    o = ['# Dynamic lights attached to showcase things', 'Header { Version = 6; }', '']

    def light(state, size, yoff, col, flags=None, halo=None):
        s = ['Light {', '  State = "%s";' % state, '  Size = %.3f;' % size, '  Y Offset = %.1f;' % yoff,
             '  Color { %.3f %.3f %.3f }' % col]
        if flags:
            s.append('  Flags = %s;' % flags)
        if halo:
            s.append('  Halo radius = %.2f;' % halo)
        s.append('}')
        return s + ['']

    flick = [1.0, 0.9, 1.08, 0.94]
    for i, f in enumerate(flick):
        st = 'SC_TORCH' if i == 0 else 'SC_TORCH_%d' % i
        o += light(st, 1.5 * f, -22, FIRE)
        st = 'SC_BRAZIER' if i == 0 else 'SC_BRAZIER_%d' % i
        o += light(st, 2.4 * f, -54, (1.0, 0.55, 0.22))
        st = 'SC_LANTERN' if i == 0 else 'SC_LANTERN_%d' % i
        o += light(st, 0.9 * (0.97 + 0.03 * f), 2, (1.0, 0.74, 0.40))
    o += light('SC_LAMPPOST', 1.25, -114, (1.0, 0.80, 0.50))
    o += light('SC_FIREFLY', 0.18, -6, (0.75, 1.0, 0.35), flags='nohalo')
    o += light('SC_SUNFLARE', 6.0, -1, (1.0, 0.72, 0.42), halo=2.5)
    return '\n'.join(o) + '\n'


def stage(t, flags, tics, radius, col, rnd=0.2, resist=None, grav=None, extra=()):
    s = ['  Stage {', '    Type = "%s";' % t]
    if flags:
        s.append('    Flags = "%s";' % flags)
    if tics is not None:
        s.append('    Tics = %d; Rnd = %.2f;' % (tics, rnd))
    s.append('    Radius = %.2f;' % radius)
    s.append('    Color { %.3f %.3f %.3f %.3f }' % col)
    if resist is not None:
        s.append('    Resistance = %.3f;' % resist)
    if grav is not None:
        s.append('    Gravity = %.3f;' % grav)
    s += ['    %s' % e for e in extra]
    s.append('  }')
    return s


def gen(state, flags, center, particles, rate, stages, speed=0, speed_rnd=0, vec=(0, 0, 0), vec_rnd=0,
        spawn_radius=None, extra=()):
    s = ['Generator {', '  State = "%s";' % state, '  Flags = "%s";' % flags,
         '  Center { %g %g %g }' % center, '  Spawn age = -1;', '  Max age = -1;',
         '  Particles = %d;' % particles, '  Spawn rate = %.3f;' % rate, '  Spawn Rnd = 0.3;',
         '  Speed = %.2f;' % speed, '  Speed Rnd = %.2f;' % speed_rnd,
         '  Vector { %g %g %g }' % vec, '  Vector Rnd = %.2f;' % vec_rnd, '  Presim = 140;']
    if spawn_radius:
        s.append('  Spawn radius = %g;' % spawn_radius)
    s += ['  %s' % e for e in extra]
    for st in stages:
        s += st
    s += ['}', '']
    return s


def ded_particles():
    o = ['# Particle effects', 'Header { Version = 6; }', '']
    # Pt tex ids: 00 puff, 01 flame, 02 glow
    flame = lambda scale: [
        stage('pt_tex01', 'ptf_bright', 6, 3.5 * scale, (1.0, 0.85, 0.45, 0.95), resist=0.04, grav=-0.06),
        stage('pt_tex01', 'ptf_bright', 10, 5.0 * scale, (1.0, 0.50, 0.15, 0.80), resist=0.05, grav=-0.08),
        stage('pt_tex00', '', 40, 7.0 * scale, (0.25, 0.22, 0.22, 0.35), resist=0.03, grav=-0.03),
        stage('pt_tex00', '', None, 12.0 * scale, (0.2, 0.2, 0.22, 0.0)),
    ]
    ember = [stage('pt_tex02', 'ptf_bright', 35, 0.9, (1.0, 0.6, 0.2, 1.0), resist=0.01, grav=-0.04),
             stage('pt_tex02', 'ptf_bright', None, 0.4, (1.0, 0.3, 0.1, 0.0))]
    o += gen('SC_TORCH', 'gnf_blend gnf_spawn', (14, 0, 15), 60, 1.2, flame(0.8), speed=0.6, speed_rnd=0.5,
             vec=(0, 0, 1), vec_rnd=0.6, spawn_radius=2)
    o += gen('SC_TORCH', 'gnf_blend gnf_spawn', (14, 0, 16), 12, 0.15, ember, speed=1.2, speed_rnd=0.6,
             vec=(0, 0, 1), vec_rnd=0.8)
    o += gen('SC_BRAZIER', 'gnf_blend gnf_spawn', (0, 0, 44), 140, 3.0, flame(1.7), speed=0.8, speed_rnd=0.6,
             vec=(0, 0, 1), vec_rnd=0.5, spawn_radius=12)
    o += gen('SC_BRAZIER', 'gnf_blend gnf_spawn', (0, 0, 46), 30, 0.4, ember, speed=2.0, speed_rnd=0.6,
             vec=(0, 0, 1), vec_rnd=0.9, spawn_radius=10)
    # Chimney smoke drifting with the evening wind.
    o += gen('SC_SMOKE', 'gnf_spawn', (0, 0, 0), 90, 0.35,
             [stage('pt_tex00', '', 70, 8, (0.30, 0.28, 0.30, 0.45), resist=0.01, grav=-0.012),
              stage('pt_tex00', '', 140, 26, (0.36, 0.32, 0.38, 0.25), resist=0.005, grav=-0.006),
              stage('pt_tex00', '', None, 44, (0.4, 0.36, 0.42, 0.0))],
             speed=0.5, speed_rnd=0.3, vec=(0.6, 0.3, 1), vec_rnd=0.3, spawn_radius=6)
    # Fountain: spray jets falling back into the basin + fine mist.
    o += gen('SC_FOUNTAIN', 'gnf_blend gnf_spawn', (0, 0, 0), 260, 4.0,
             [stage('pt_point', 'ptf_bright', 50, 1.4, (0.75, 0.85, 0.95, 0.8), resist=0.002, grav=0.16,
                    extra=['Bounce = 0;']),
              stage('pt_point', '', None, 1.0, (0.7, 0.8, 0.95, 0.0))],
             speed=3.2, speed_rnd=0.3, vec=(0, 0, 1.4), vec_rnd=1.0)
    o += gen('SC_FOUNTAIN', 'gnf_spawn', (0, 0, -120), 60, 0.5,
             [stage('pt_tex00', '', 60, 12, (0.8, 0.85, 0.95, 0.10), resist=0.02, grav=-0.01),
              stage('pt_tex00', '', None, 30, (0.8, 0.85, 0.95, 0.0))],
             speed=0.4, speed_rnd=0.5, vec_rnd=1.0, spawn_radius=120)
    # Fireflies over the valley terraces.
    o += gen('SC_FIREFLY', 'gnf_blend gnf_spawn', (0, 0, 0), 14, 0.08,
             [stage('pt_tex02', 'ptf_bright', 120, 1.6, (0.8, 1.0, 0.4, 1.0), resist=0.002, grav=0.0, rnd=0.5),
              stage('pt_tex02', 'ptf_bright', None, 0.4, (0.6, 1.0, 0.3, 0.0))],
             speed=0.25, speed_rnd=1.0, vec_rnd=1.0, spawn_radius=60)
    return '\n'.join(o) + '\n'


# Viewpoints (x, y, angle, title); MAP01 is the default walk-in start.
VIEWS = [
    (0, 620, 270, 'plaza'),
    (-300, -610, 75, 'wall walk'),
    (880, -270, 90, 'arcade'),
    (-960, -470, 90, 'canal'),
    (150, -610, 250, 'valley'),
    (-560, 120, 350, 'market'),
]


def ded_world():
    o = ['# Sky, map info, sector light colours, surface decorations', 'Header { Version = 6; }', '']
    # Mountain ring rendered as a sky model (beyond all geometry).
    o += ['Model {', '  ID = "SC_MOUNTAINS";', '  State = "";',
          '  Md2 { File = "scmountains.md2"; Skin file = "scmountains.png"; }', '}', '']
    o += ['Sky {', '  ID = "SC_DUSK";', '  Flags = sphere;', '  Height = 0.75;', '  Horizon offset = -0.05;',
          '  Light color { 1.0 0.62 0.42 }',
          '  Layer 1 { Flags = enable; Material = "textures:SCSKY1"; Offset speed = 0; }',
          '  Layer 2 { Flags = enable | mask; Material = "textures:SCSKY2"; Offset speed = 0.25; Color limit = 0.1; }',
          '  Model { ID = "SC_MOUNTAINS"; Layer = 1; Yaw = 0; Yaw speed = 0; Color { 0.95 0.85 1.0 1 } }',
          '}', '']
    cvars = ' '.join([
        'rend-light-ambient 0;', 'rend-light-radius-scale 1.6;', 'rend-light-radius-max 512;', 'rend-light-num 0;',
        'rend-light-bright 1;', 'rend-light-decor 1;', 'rend-light-decor-bright 1.4;',
        'rend-light-attenuation 1024;', 'rend-light-sky 1;', 'rend-light-sky-auto 1;',
        'rend-fakeradio 1;', 'rend-fakeradio-darkness 1.5;', 'rend-shadow 1;', 'rend-shadow-darkness 1.2;',
        'rend-glow 2;', 'rend-glow-height 2.5;', 'rend-glow-wall 1;', 'rend-halo 5;', 'rend-halo-bright 55;',
        'rend-halo-size 70;', 'rend-halo-realistic 1;', 'rend-bloom 1;', 'rend-bloom-intensity 0.55;',
        'rend-bloom-threshold 0.35;', 'rend-bloom-dispersion 1.2;', 'rend-vignette 1;', 'rend-vignette-darkness 1.2;',
        'rend-vignette-width 1.3;', 'rend-particle 1;', 'rend-particle-max 0;', 'rend-particle-rate 1;',
        'rend-particle-diffuse 4;', 'rend-model 1;', 'rend-model-lights 10;', 'rend-model-distance 0;', 'rend-model-precache 1;', 'rend-tex-detail 1;', 'rend-tex-shiny 1;',
        'rend-tex-filter-anisotropic -1;', 'rend-tex-filter-mag 1;', 'rend-mobj-smooth-turn 1;',
        'rend-camera-smooth 1;',
        'rend-dev-sky-always 0;', 'rend-sprite-noz 0;',
        # Clean first-person view: no status bar, HUD widgets, crosshair or messages.
        'view-size 13;', 'hud-ammo 0;', 'hud-armor 0;', 'hud-face 0;', 'hud-health 0;', 'hud-keys 0;',
        'hud-frags 0;', 'hud-title 0;', 'view-cross-type 0;', 'msg-show 0;', 'view-bob-height 0.6;'])
    for n, (_, _, _, title) in enumerate(VIEWS, 1):
        o += ['Map Info {', '  ID = "MAP%02d";' % n, '  Title = "Hilltop market at dusk: %s";' % title,
              '  Author = "enginetest";', '  Sky = "SC_DUSK";', '  Flags = fog;', '  Fog color R = 0.42;',
              '  Fog color G = 0.28;', '  Fog color B = 0.34;', '  Fog start = 700;', '  Fog end = 4200;',
              '  Fog density = 0.00035;', '  Ambient light = 0.0;', '  Gravity = 1.0;',
              '  Execute = "%s";' % cvars, '}', '']
    # XG sector types: coloured ambient light per area (a..z = 0..1).
    xg = {3001: ('plaza', 'v', 's', 'w'), 3002: ('warm interior', 'z', 'p', 'j'),
          3003: ('valley dusk', 's', 'p', 'v'), 3004: ('canal', 'n', 'q', 'v'), 3005: ('alcove', 'w', 'q', 'n')}
    for sid, (cm, r, g, b) in xg.items():
        o += ['Sector {', '  ID = %d;' % sid, '  Comment = "%s";' % cm, '  Red fn = "%s";' % r,
              '  Green fn = "%s";' % g, '  Blue fn = "%s";' % b, '}', '']
    # Window light decorations (glowing panes cast light onto the plaza).
    TX.WINDOW_LIGHTS.setdefault('SCSHOP', [])
    for tex, lights in TX.WINDOW_LIGHTS.items():
        if not lights:
            continue
        o += ['Decoration {', '  Material = "textures:%s";' % tex, '  Flags = pwad | ext;']
        for (lx, ly) in lights[:16]:
            o += ['  Light {', '    Offset { %.1f %.1f }' % (lx, ly), '    Distance = 10;',
                  '    Color { 1.0 0.70 0.36 }', '    Radius = 0.42;', '    Halo radius = 0.22;', '  }']
        o += ['}', '']
    # Water: animated flats, environment reflection.
    o += ['Group {', '  Flags = smooth;'] + ['  Flat { ID = "SCWAT%d"; Tics = 10; }' % i for i in range(1, 5)] + \
         ['}', '']
    for i in range(1, 5):
        o += ['Reflection {', '  Flat = "SCWAT%d";' % i, '  Flags = pwad | ext;', '  Shininess = 0.75;',
              '  Min color { 0.10 0.08 0.10 }', '  Blending mode = add;', '  Shiny map = "SCSHINY";', '}', '']
    for t, s in (('SCFLAG', 0.12), ('SCCOBB', 0.10)):
        o += ['Reflection {', '  Flat = "%s";' % t, '  Flags = pwad | ext;', '  Shininess = %.2f;' % s,
              '  Min color { 0 0 0 }', '  Blending mode = add;', '  Shiny map = "SCSHINY";', '}', '']
    return '\n'.join(o) + '\n'


# -------------------------------------------------------------------- main ---

def main():
    iwad = next((p for p in IWAD_CANDIDATES if os.path.exists(p)), None)
    if not iwad:
        sys.exit('freedoom2.wad not found (apt install freedoom, or copy it next to build.py)')
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(os.path.join(PACK, 'defs'))
    iwad_lumps = wadlib.read_wad(iwad)
    palette = wadlib.load_palette(iwad_lumps)
    iwad_pnames = wadlib.read_pnames(wadlib.find_lump(iwad_lumps, 'PNAMES'))

    wad = wadlib.Wad()
    log('map')
    mb = layout.build().build()
    # Dusk: darker ambient sector light so torches, lanterns and window glow carry the scene.
    for sec in mb.out_sectors:
        sec.light = int(sec.light * 0.8)
    log(mb.stats())
    # One map per viewpoint (same geometry, different player start): -warp N jumps straight to a view.
    player = next(t for t in mb.things if t.type == layout.T['PLAYER'])
    for n, (x, y, angle, _) in enumerate(VIEWS, 1):
        player.x, player.y, player.angle = x, y, angle
        wad.add('MAP%02d' % n)
        for name, data in mb.hexen_lumps():
            wad.add(name, data)

    pk3 = {}
    build_textures(wad, pk3, palette, iwad_pnames)
    build_lightmaps(pk3)

    # Sprite used by every showcase thing: fully transparent (models/particles do the drawing).
    wad.add('S_START')
    wad.add('SCPRA0', wadlib.doom_picture(np.zeros((8, 8), np.uint8), np.zeros((8, 8), bool), left=4, top=0))
    # Blank the starting pistol's sprites so the first-person view shows no Doom weapon.
    for spr in ('PISGA0', 'PISGB0', 'PISGC0', 'PISGD0', 'PISGE0', 'PISFA0'):
        wad.add(spr, wadlib.doom_picture(np.zeros((8, 8), np.uint8), np.zeros((8, 8), bool), left=4, top=0))
    wad.add('S_END')
    wad.write(os.path.join(OUT, 'showcase.wad'))

    # Sky mountains (classic MD2 sky model): files under models/ in a PK3 map into the Models scheme.
    tmp = os.path.join(OUT, '_tmp')
    os.makedirs(tmp, exist_ok=True)
    MD.mountains_md2(os.path.join(tmp, 'scmountains.md2'), os.path.join(tmp, 'scmountains.png'),
                     radius=1800, seed=11, height=(30, 230), base=-500)
    for f in ('scmountains.md2', 'scmountains.png'):
        pk3['models/' + f] = open(os.path.join(tmp, f), 'rb').read()
    shutil.rmtree(tmp)
    with zipfile.ZipFile(os.path.join(OUT, 'showcase.pk3'), 'w', zipfile.ZIP_DEFLATED) as z:
        for k in sorted(pk3):
            z.writestr(k, pk3[k])

    log('materials')
    materials = MD.write_materials(os.path.join(PACK, 'models'))
    assets = build_models(materials)
    particle_textures(os.path.join(PACK, 'particles'))
    info = ['title: Hilltop market at dusk (engine showcase)', 'version: 1.0', 'license: CC0 / MIT',
            'tags: doom2 showcase', 'defsPath: defs', '']
    for i, n in enumerate(('puff', 'flame', 'glow')):
        info += ['asset texture.particle.%02d { path = "particles/%s.png" }' % (i, n)]
    info += [''] + assets
    open(os.path.join(PACK, 'Info'), 'w').write('\n'.join(info) + '\n')
    for name, text in (('10_things.ded', ded_things()), ('20_lights.ded', ded_lights()),
                       ('30_particles.ded', ded_particles()), ('40_world.ded', ded_world())):
        open(os.path.join(PACK, 'defs', name), 'w').write(text)
    log('done ->', OUT)


if __name__ == '__main__':
    main()
