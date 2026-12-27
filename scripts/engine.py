# SPDX-License-Identifier: GPL-3.0-or-later
"""Voxel lyric video engine (Blender bpy + Cycles).

A scene file does:   from engine import *;  film = Film(...);  ...build...;  film.run()
All times are FRAMES unless a name says seconds. Frame 1 is second 0 of the clip.
Axes: +X right, +Y away from camera, +Z up. Characters face the camera (-Y) at rz=0.
"""
import bpy, addon_utils, json, math, os, random, sys, time
from mathutils import Vector, Euler
from bpy_extras.object_utils import world_to_camera_view

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(HERE, '..', 'resources', 'Baloo2.ttf')
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
addon_utils.enable('cycles'); S.render.engine = 'CYCLES'
_KP = bpy.context.preferences.edit
R = random.Random(11)

# ------------------------------------------------------------------ colour / material
def lin(h):
    h = h.lstrip('#'); c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1,)

def _mat(name, rough=.8, glow=0):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    b = next(q for q in nt.nodes if q.type == 'BSDF_PRINCIPLED'); b.inputs['Roughness'].default_value = rough
    a = nt.nodes.new('ShaderNodeVertexColor'); a.layer_name = 'Col'
    nt.links.new(a.outputs['Color'], b.inputs['Base Color'])
    if glow:
        nt.links.new(a.outputs['Color'], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = glow
    return m
MATTE = _mat('matte'); WATER = _mat('water', .12); GLOW = _mat('glow', .8, 1.15)
TEXT_NIGHT = _mat('textnight', .8, .75); STAR = _mat('star', .8, 3); MOON = _mat('moon', .8, .9)

# ------------------------------------------------------------------ boxes
_F = [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
_C = [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]

def mesh(L, jit=0, mat=None, name='m'):
    """One mesh from many boxes. Each box: (cx,cy,cz, sx,sy,sz, '#hex'[, (rx,ry,rz)])."""
    V = []; P = []; C = []
    for q in L:
        x, y, z, sx, sy, sz, h = q[:7]; e = Euler(q[7]) if len(q) > 7 else None; n = len(V)
        for a, b, c in _C:
            v = Vector((a*sx/2, b*sy/2, c*sz/2))
            if e: v.rotate(e)
            V.append((v.x+x, v.y+y, v.z+z))
        P += [tuple(i+n for i in f) for f in _F]
        c = lin(h); k = 1 + R.uniform(-jit, jit); C += [c[0]*k, c[1]*k, c[2]*k, 1] * 24
    return _mk(name, V, P, C, mat or MATTE)

def _mk(name, V, P, C, mat):
    me = bpy.data.meshes.new(name); me.from_pydata(V, [], P)
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER'); ca.data.foreach_set('color', C)
    me.materials.append(mat); return me

def obj(me, loc=(0,0,0), parent=None, name='o'):
    o = bpy.data.objects.new(name, me); S.collection.objects.link(o); o.location = loc; o.parent = parent; return o

def box(L, loc=(0,0,0), parent=None, jit=0, mat=None, name='o'):
    return obj(mesh(L, jit, mat, name), loc, parent, name)

def empty(loc=(0,0,0), parent=None): return obj(None, loc, parent, 'empty')

# ------------------------------------------------------------------ animation
def win(o, *spans):
    """Only show object o inside the given (first,last) frame spans. Always use this: it keeps renders fast."""
    def k(f, hide):
        o.hide_render = hide; o.keyframe_insert('hide_render', frame=f)
        o.hide_viewport = hide; o.keyframe_insert('hide_viewport', frame=f)
    if int(spans[0][0]) > 1: k(1, True)
    for a, b in spans:
        k(max(1, int(a)), False)
        if b < S.frame_end: k(int(b), True)
    return o

def key(o, f, **kw):
    """Set properties and key them at frame f:  key(o, 30, location=(0,0,1), scale=(1,1,1))"""
    for p, v in kw.items(): setattr(o, p, v); o.keyframe_insert(p, frame=f)

def to(o, f0, f1, **kw):
    """Hold the current value until f0, then move to the new value by f1.
    Call in time order for each object: 'current' means the last value you set.
    This is the safe way to animate: it prevents slow drifting between far-apart keys."""
    for p, v in kw.items(): o.keyframe_insert(p, frame=f0); setattr(o, p, v); o.keyframe_insert(p, frame=f1)

def linear(on): _KP.keyframe_new_interpolation_type = 'LINEAR' if on else 'BEZIER'
linear(False)

# ------------------------------------------------------------------ text
class _Font:
    """Shapes text with HarfBuzz (correct Hindi conjuncts and vowel signs on every OS) and rasterises it."""
    def __init__(s, path=FONT, px=19, weight=800):
        import uharfbuzz as hb
        s.hb = hb; s.face = hb.Face(hb.Blob.from_file_path(path)); s.font = hb.Font(s.face)
        try: s.font.set_variations({'wght': weight})
        except Exception: pass
        s.px = px; s.cache = {}
    def cells(s, text):
        """-> (list of (col,row) filled cells, row 0 on the baseline; width in cols)"""
        if text in s.cache: return s.cache[text]
        from PIL import Image, ImageDraw
        import numpy as np
        hb = s.hb; buf = hb.Buffer(); buf.add_str(text); buf.guess_segment_properties(); hb.shape(s.font, buf, {})
        ss = 8; k = s.px * ss / s.face.upem; polys = []; X = 0
        class Pen:
            def __init__(p): p.c = []; p.cur = []
            def moveTo(p, a): p.cur = [a]
            def lineTo(p, a): p.cur.append(a)
            def qCurveTo(p, *pts):
                pts = list(pts); a = p.cur[-1]
                while pts:
                    q = pts.pop(0)
                    e = pts.pop(0) if len(pts) == 1 else (((q[0]+pts[0][0])/2, (q[1]+pts[0][1])/2) if pts else q)
                    for i in range(1, 9):
                        t = i/8; p.cur.append(((1-t)**2*a[0]+2*t*(1-t)*q[0]+t*t*e[0], (1-t)**2*a[1]+2*t*(1-t)*q[1]+t*t*e[1]))
                    a = e
            def curveTo(p, b, c, d):
                a = p.cur[-1]
                for i in range(1, 11):
                    t = i/10; u = 1-t
                    p.cur.append(tuple(u**3*a[j]+3*u*u*t*b[j]+3*u*t*t*c[j]+t**3*d[j] for j in (0, 1)))
            def closePath(p):
                if len(p.cur) > 2: p.c.append(p.cur)
                p.cur = []
            endPath = closePath
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            if info.codepoint == 0: raise ValueError(f'The font has no glyph for a character in "{text}". Use a font that supports this script (Film(font=...)).')
            pen = Pen(); s.font.draw_glyph_with_pen(info.codepoint, pen)
            for c in pen.c: polys.append([((X+pos.x_offset+x)*k, (pos.y_offset+y)*k) for x, y in c])
            X += pos.x_advance
        if not polys: raise ValueError(f'Nothing to draw for "{text}"')
        pad = 4*ss; x0 = min(x for c in polys for x, _ in c); W = int(max(x for c in polys for x, _ in c)-x0)+3*pad
        up = 40*ss; H = 64*ss; wind = np.zeros((H, W), np.int16)
        for c in polys:
            q = [(x-x0+pad, up-y) for x, y in c]
            area = sum(q[i-1][0]*q[i][1]-q[i][0]*q[i-1][1] for i in range(len(q)))
            im = Image.new('1', (W, H)); ImageDraw.Draw(im).polygon(q, fill=1); wind += np.array(im, dtype=np.int16) * (1 if area > 0 else -1)
        a = (wind != 0)[:, :W//ss*ss].reshape(H//ss, ss, W//ss, ss).mean((1, 3)) > .44
        P = [(int(i), 39-int(j)) for j, i in zip(*np.nonzero(a))]; m = min(i for i, _ in P)
        P = [(i-m, j) for i, j in P]; s.cache[text] = (P, max(i for i, _ in P)+1); return s.cache[text]

# ------------------------------------------------------------------ props
GRASS = ['#6fae45', '#64a33e', '#7cb84f', '#5c9a3a']; LEAVES = ['#4c8f3a', '#5da345', '#3f7f33']
BLOSSOM = ['#f2a0bd', '#f7c6d6', '#e988aa']; FLOWERS = ['#f27fa5', '#fff4e2', '#ff9d5c', '#f7c6d6', '#ffd45e']

def land(x0, x1, *spans, hole=None, path=None, colors=GRASS, blades=True, hills=True, path_colors=('#d9b98a','#cfae7d','#e0c396')):
    """Ground from x0 to x1. hole=(xa,xb,ya,yb) leaves a gap (e.g. for a lake). path=(xa,xb) draws a path along y=0.
    Two lands must not be visible at the same time if they overlap: their hills reach 30 past each end."""
    G = []; s = 1.5
    for i in range(int((x1-x0)/s)):
        for j in range(-6, 17):
            x = x0+i*s; y = j*s
            if hole and hole[0] < x < hole[1] and hole[2] < y < hole[3]: continue
            c = R.choice(list(path_colors)) if path and path[0] < x < path[1] and abs(y) < .8 else R.choice(colors)
            G.append((x, y, -.3+R.uniform(-.04, .04), s, s, .6, c))
    if blades:
        for _ in range(int((x1-x0)*20)):
            x, y = R.uniform(x0, x1), R.uniform(-7, 16); h = R.uniform(.12, .35)
            if hole and hole[0]-1 < x < hole[1]+1 and hole[2]-1 < y < hole[3]+1: continue
            if path and abs(y) < 1.6 and path[0]-1 < x < path[1]+1: continue
            G.append((x, y, h/2, .06, .06, h, R.choice(colors)))
    if hills:
        for i in range(int((x0-30)/2), int((x1+30)/2)):
            for r, (yy, b, a, c) in enumerate([(27, 2.5, 1.5, '#9cc58d'), (35, 5, 2.5, '#a9cdbb'), (46, 8, 4, '#b9d6dc')]):
                h = round((b+a*math.sin(i*.5+r*2)+a*.4*math.sin(i*1.3+r))*2)/2; G.append((i*2, yy, h/2, 2, 3, h, c))
    return win(box(G, jit=.05, name='land'), *spans)

def water(x0, x1, y0, y1, *spans, color='#2f7fae'):
    return win(box([((x0+x1)/2, (y0+y1)/2, -.42, x1-x0, y1-y0, .3, color)], mat=WATER, name='water'), *spans)

def tree(x, y, s, *spans, z=0, leaves=LEAVES, trunk='#8a5a3a'):
    L = [(x, y, z+1.2*s, .5*s, .5*s, 2.4*s, trunk)]
    for _ in range(42):
        t, u = R.uniform(0, 6.28), R.uniform(-1, 1); r = 1.5*s*math.sqrt(1-u*u)
        L.append((x+r*math.cos(t), y+r*math.sin(t), z+3.3*s+u*1.1*s, .95*s, .95*s, .8*s, R.choice(leaves)))
    return win(box(L, jit=.06, name='tree'), *spans)

def house(x, y, *spans, s=1.2, wall='#f3dfb6', roof='#d9694f', door='#a33a3a', window='#3e8f96', z=0):
    L = [(x, y, z+1.3*s, 3.4*s, 2.6*s, 2.6*s, wall), (x, y-1.32*s, z+.8*s, .8*s, .1, 1.6*s, door)]
    L += [(x+k*1.1*s, y-1.32*s, z+1.5*s, .6*s, .1, .6*s, window) for k in (-1, 1)]
    for k in range(6): L.append((x, y, z+2.7*s+k*.28*s, (3.9-k*.62)*s, (3.1-k*.45)*s, .28*s, roof))
    return win(box(L, jit=.05, name='house'), *spans)

def cloud(x, y, z, *spans, s=1.1, color='#ffffff'):
    return win(box([(x+R.uniform(-2, 2)*s, y+R.uniform(-.7, .7)*s, z+R.uniform(-.4, .4)*s, R.uniform(1.5, 3)*s, 1.5*s, R.uniform(.6, 1.1)*s, color) for _ in range(7)], name='cloud'), *spans)

def clouds(x0, x1, *spans, color='#ffffff'):
    for i in range(int((x1-x0)/6)+1): cloud(x0+i*6+R.uniform(-1, 1), 34+R.uniform(0, 8), 12+R.uniform(0, 8), *spans, color=color)

def stars(x0, x1, *spans, z=(12, 60), n=280):
    return win(box([(R.uniform(x0, x1), 68+R.uniform(0, 3), R.uniform(*z), .17, .17, .17, '#ffffff') for _ in range(n)], mat=STAR, name='stars'), *spans)

def moon(x, z, *spans): return win(box([(x, 60, z, 5, 1, 7, '#fff2c8'), (x, 60.05, z, 7, 1, 5, '#fff2c8')], mat=MOON, name='moon'), *spans)

def island(x, y, z, *spans, colors=GRASS):
    L = []
    for i in range(-5, 6):
        for j in range(-4, 5):
            r = math.hypot(i/5.4, j/4.4)
            if r < 1:
                L.append((x+i*.8, y+j*.8, z-.25, .8, .8, .5, R.choice(colors))); d = (1-r)*3.4+R.uniform(.2, .7)
                L.append((x+i*.8, y+j*.8, z-.5-d/2, .8, .8, d, R.choice(['#7d6a5c', '#6d5b50', '#8b7767'])))
    return win(box(L, jit=.05, name='island'), *spans)

def flower_mesh(color='#f27fa5', h=.6):
    L = [(0, 0, h/2, .05, .05, h, '#4f8f33'), (.1, 0, h*.45, .2, .03, .09, '#5fa544', (0, -.5, 0))]
    for k in range(6): t = k*math.pi/3; L.append((.16*math.cos(t), -.02, h+.16*math.sin(t), .2, .05, .13, color, (0, -t, 0)))
    return mesh(L+[(0, -.06, h, .12, .07, .12, '#ffd45e')], name='flower')

def flowers(n, x0, x1, y0, y1, start, *spans, colors=FLOWERS, spread=40, keep_clear=()):
    """n flowers pop up from frame `start` over `spread` frames. keep_clear: list of (xa,xb,ya,yb) areas."""
    ms = [flower_mesh(c, h) for c in colors for h in (.55, .85)]; made = tries = 0
    while made < n and tries < n*50:
        tries += 1; x, y = R.uniform(x0, x1), R.uniform(y0, y1)
        if any(a < x < b and c < y < d for a, b, c, d in keep_clear): continue
        o = obj(R.choice(ms), (x, y, 0), name='flower'); z = R.uniform(-.4, .4); k = R.uniform(1.1, 1.5); s = start+R.uniform(0, spread)
        o.scale = (0, 0, 0); key(o, s, scale=(0, 0, 0), rotation_euler=(-.15, 0, z-1.5)); key(o, s+8, scale=(1.25*k,)*3, rotation_euler=(-.15, 0, z+.2)); key(o, s+13, scale=(k,)*3, rotation_euler=(-.15, 0, z))
        win(o, *spans); made += 1

def lantern_mesh(): return mesh([(0, 0, 0, .42, .42, .5, '#ff9a35'), (0, 0, .29, .3, .3, .08, '#ffc46a')], mat=GLOW, name='lantern')

def rising_lanterns(n, x0, x1, y0, y1, start, end, z=-.1):
    m = lantern_mesh()
    for _ in range(n):
        x, y = R.uniform(x0, x1), R.uniform(y0, y1); s = R.uniform(.7, 1.5); st = start+R.uniform(0, 70)
        o = obj(m, (x, y, z), name='lantern'); o.scale = (0, 0, 0); to(o, st-14, st, scale=(s,)*3)
        linear(True); to(o, st, end, location=(x+R.uniform(-1.5, 3), y, z+R.uniform(.075, .12)*(end-st))); linear(False); win(o, (st-16, end))

def paper_plane():
    m = _mk('plane', [(0,-.7,0),(-.5,.5,.12),(0,.5,0),(.5,.5,.12),(0,.5,-.25)], [(0,2,1),(0,3,2),(0,4,2)], [1,1,.97,1]*6+[.7,.78,.9,1]*3, TEXT_NIGHT)
    return obj(m, name='plane')

def fly(o, path, bank=.35):
    """Move o along [(frame,(x,y,z)),...] with its -Y side facing forward. Returns an empty that follows the
    same path without rotating: parent words to it so they travel along."""
    fol = empty(); prev = None
    for i, (f, p) in enumerate(path):
        d = Vector(path[min(len(path)-1, i+1)][1]) - Vector(path[max(0, i-1)][1]); q = d.to_track_quat('-Y', 'Z').to_euler(); q.rotate_axis('Y', bank*math.sin(i*1.7))
        if prev: q.make_compatible(prev)
        prev = q.copy(); key(o, f, location=p, rotation_euler=q); key(fol, f, location=p)
    return fol

def point_light(loc, power, color='#ffb060', parent=None, frames=None):
    """Warm fill light. frames=[(frame, power), ...] animates it. Use one near faces in night scenes."""
    l = bpy.data.lights.new('p', 'POINT'); l.energy = power; l.color = lin(color)[:3]; l.shadow_soft_size = .5
    o = obj(l, loc, parent, 'light')
    for f, e in frames or []: l.energy = e; l.keyframe_insert('energy', frame=f)
    return o

def build_blocks(groups, start, step, *spans, drop=10):
    """Blocks rain in and assemble. groups: list of box lists, in build order. Returns the frame when done."""
    s = start
    for L in groups:
        o = box(L, jit=.03, name='build'); o.location = (R.uniform(-1.5, 1.5), R.uniform(-2, 0), 11+R.uniform(0, 3)); o.rotation_euler = (0, R.uniform(-.3, .3), 0)
        o.keyframe_insert('location', frame=s); o.keyframe_insert('rotation_euler', frame=s); key(o, s+drop, location=(0, 0, 0), rotation_euler=(0, 0, 0))
        win(o, (max(int(s), int(spans[0][0])), spans[0][1]), *spans[1:]); s += step
    return s+drop

# ------------------------------------------------------------------ characters
class Character:
    """Blocky person about 3.8 tall. Arms hang at rotation 0; negative x rotation raises them forward (-1.5 level, -2.7 up).
    outfit: 'kurta' 'shirt' 'jacket' 'dress' 'saree'.  hair: 'short' 'long' 'bun' 'curly' 'bald'.
    colours: skin hair_color top bottom trim shoes.  extras: any of 'glasses' 'beard' 'cap' 'turban' 'earrings' 'bindi' 'scarf'."""
    def __init__(s, loc=(0,0,0), rz=0, outfit='kurta', hair='short', skin='#b87850', hair_color='#2a1a14', top='#e2a42c', bottom='#f5efe2', trim='#8c2f39', shoes='#7a4526', extras=(), scale=1):
        HR = hair_color; s.parts = []
        def bx(L, loc=(0,0,0), p=None): o = box(L, loc, p, name='char'); s.parts.append(o); return o
        s.root = empty(loc); s.root.rotation_euler = (0, 0, rz); s.root.scale = (scale,)*3; r = s.root
        skirt = outfit in ('dress', 'saree')
        s.legs = [bx([(0,0,-.45,.42,.45,1.0, skin if outfit == 'dress' else bottom), (0,-.1,-1.0,.44,.66,.2,shoes)], (x,0,1.1), r) for x in (-.27, .27)]
        if skirt:
            B = [(0,0,1.8,1.05,.58,1.4,top), (0,0,.98,1.3,.9,.75,top if outfit == 'dress' else bottom), (0,0,.6,1.34,.94,.12,trim), (0,0,1.32,1.07,.6,.1,trim)]
            if outfit == 'saree': B += [(0,0,.4,1.24,.86,.5,bottom), (0,-.31,1.85,.3,.05,1.5,bottom,(0,.55,0)), (.35,.33,1.8,.5,.06,1.7,bottom)]
        elif outfit == 'kurta': B = [(0,0,1.75,1.15,.6,1.5,top), (0,0,1.03,1.19,.64,.1,trim), (0,-.31,2.2,.12,.04,.5,trim)]
        elif outfit == 'jacket': B = [(0,0,1.85,1.15,.6,1.3,top), (0,-.29,1.85,.36,.06,1.3,trim), (0,0,1.2,1.0,.56,.2,bottom)]
        else: B = [(0,0,1.85,1.12,.58,1.3,top), (0,0,1.2,1.0,.56,.2,bottom), (0,-.3,2.42,.4,.05,.14,trim)]
        if 'scarf' in extras: B += [(0,0,2.45,.95,.74,.2,trim), (.22,-.36,2.05,.2,.06,.7,trim)]
        bx(B, (0,0,0), r)
        H = [(0,0,.55,1.15,1.05,1.1,skin), (-.4,-.53,.33,.17,.02,.09,'#dd8060'), (.4,-.53,.33,.17,.02,.09,'#dd8060'), (0,-.57,.42,.13,.12,.14,skin),
             (0,-.535,.2,.3,.03,.06,'#6d2323'), (-.17,-.535,.24,.06,.03,.06,'#6d2323'), (.17,-.535,.24,.06,.03,.06,'#6d2323')]
        H += [(k*.27,-.535,.82 if skirt else .79,.24,.03,.045,HR,(0,k*.05,0)) for k in (-1, 1)]
        if hair != 'bald': H += [(0,.06,1.13,1.27,1.15,.28,HR), (0,.45,.7,1.27,.3,.9,HR)]
        hat = 'cap' in extras or 'turban' in extras
        if hair == 'short' and not hat: H += [(-.28,-.5,1.0,.55,.2,.24,HR,(0,.25,0)), (.3,-.5,1.05,.5,.16,.16,HR)]
        if hair in ('long', 'bun') and not hat: H += [(-.32,-.5,1.02,.5,.14,.2,HR,(0,-.3,0)), (.32,-.5,1.02,.5,.14,.2,HR,(0,.3,0))]
        if hair == 'long': H += [(-.6,.12,.35,.12,.8,1.5,HR), (.6,.12,.35,.12,.8,1.5,HR), (0,.55,-.1,.95,.22,1.9,HR)]
        if hair == 'bun': H += [(0,.7,1.15,.55,.45,.55,HR)]
        if hair == 'curly': H += [(R.uniform(-.6,.6),R.uniform(-.45,.6),1.15+R.uniform(0,.3),.36,.36,.36,HR) for _ in range(22)]
        if 'glasses' in extras: H += [q for k in (-1, 1) for q in ((k*.27,-.56,.74,.36,.03,.05,'#1b1b1b'), (k*.27,-.56,.4,.36,.03,.05,'#1b1b1b'), (k*.44,-.56,.57,.05,.03,.38,'#1b1b1b'), (k*.1,-.56,.57,.05,.03,.38,'#1b1b1b'))]
        if 'beard' in extras: H += [(0,-.47,.04,1.17,.16,.2,HR), (-.52,-.4,.2,.13,.3,.4,HR), (.52,-.4,.2,.13,.3,.4,HR), (0,-.55,.31,.4,.04,.06,HR)]
        if 'cap' in extras: H += [(0,.03,1.24,1.32,1.2,.34,trim), (0,-.75,1.12,.9,.5,.08,trim)]
        if 'turban' in extras: H += [(0,.03,1.15,1.36,1.24,.34,trim), (0,.05,1.42,1.2,1.08,.26,trim), (0,-.58,1.2,.3,.06,.36,top)]
        if 'earrings' in extras: H += [(k*.62,-.32,.2,.08,.1,.18,'#f2b84b') for k in (-1, 1)]
        if 'bindi' in extras: H += [(0,-.54,.86,.07,.02,.07,'#b01e2e')]
        s.head = bx(H, (0,0,2.5), r)
        s.eyes = [bx([(0,0,0,.25,.03,.24,'#ffffff'), (0,-.015,-.01,.15,.03,.19,'#22130f'), (.04,-.03,.04,.05,.02,.05,'#ffffff')], (x,-.535,.57), s.head) for x in (-.27, .27)]
        s.smile = [bx([(-.07,0,0,.2,.03,.06,'#22130f',(0,-.6,0)), (.07,0,0,.2,.03,.06,'#22130f',(0,.6,0))], (x,-.54,.57), s.head) for x in (-.27, .27)]
        for h in s.smile: h.scale = (0, 0, 0)
        s.arm = [bx([(0,0,-.32,.34,.36,.8,top), (0,0,-.86,.28,.3,.34,skin)], (x,0,2.35), r) for x in (-.75, .75)]
    def show(s, *spans):
        """Frames in which the character is visible."""
        for p in s.parts: win(p, *spans)
        return s
    def hold(s, me, side=1, offset=(0,-.1,-1.0), scale=1):
        """Attach an object made with box()/obj() to a hand. side 0 = screen left, 1 = screen right."""
        me.parent = s.arm[side]; me.location = offset; me.scale = (scale,)*3; return me
    def face(s, f0, f1, happy=()):
        """Blinks between f0 and f1; happy=[(a,b),...] shows closed smiling eyes."""
        f = f0+40
        for e in s.eyes: key(e, 1, scale=(1,1,1))
        for h in s.smile: key(h, 1, scale=(0,0,0))
        while f < f1:
            if not any(a-8 < f < b+8 for a, b in happy):
                for e in s.eyes: key(e, f, scale=(1,1,1)); key(e, f+3, scale=(1,1,.1)); key(e, f+6, scale=(1,1,1))
            f += R.randint(70, 120)
        for a, b in happy:
            for e in s.eyes: key(e, a, scale=(1,1,1)); key(e, a+3, scale=(1,1,0)); key(e, b, scale=(1,1,0)); key(e, b+3, scale=(1,1,1))
            for h in s.smile: key(h, a+2, scale=(0,0,0)); key(h, a+4, scale=(1,1,1)); key(h, b, scale=(1,1,1)); key(h, b+2, scale=(0,0,0))
        return s
    def arms(s, f0, f1, left=(0,0,0), right=(0,0,0)): to(s.arm[0], f0, f1, rotation_euler=left); to(s.arm[1], f0, f1, rotation_euler=right)
    def leg(s, f0, f1, l=0, r=0): to(s.legs[0], f0, f1, rotation_euler=(l,0,0)); to(s.legs[1], f0, f1, rotation_euler=(r,0,0))
    def look(s, f0, f1, x=0, y=0, z=0):
        """x: + down / - up.  y: tilt.  z: turn."""
        to(s.head, f0, f1, rotation_euler=(x, y, z))
    def turn(s, f0, f1, z): to(s.root, f0, f1, rotation_euler=(0, 0, z))
    def move(s, f0, f1, loc): to(s.root, f0, f1, location=loc)
    def sit(s, f0, f1, loc=None):
        """Sit on something about 0.75 high."""
        if loc: s.move(f0, f1, loc)
        s.leg(f0, f1, -1.45, -1.45)
    def stand(s, f0, f1): s.leg(f0, f1)
    def teleport(s, f, loc):
        """Jump to another place. Only do this inside a cloud cut or while hidden."""
        linear(True); s.root.keyframe_insert('location', frame=f-1); key(s.root, f, location=loc); linear(False)
    def walk(s, f0, f1, dst, step=9, free_arms=True):
        """Walk in a straight line. About 0.1-0.2 units per frame looks natural."""
        d = Vector(dst)-s.root.location; a = math.atan2(d.y, d.x)+math.pi/2
        if a > math.pi: a -= 2*math.pi
        s.turn(f0-6, f0+4, a-.25 if d.x > 0 else a+.25)
        linear(True); to(s.root, f0, f1, location=dst); linear(False); k = 0; f = f0; s.leg(f0-1, f0)
        while f+step < f1:
            f += step; g = .62*(1 if k % 2 else -1); k += 1
            key(s.legs[0], f, rotation_euler=(g,0,0)); key(s.legs[1], f, rotation_euler=(-g,0,0))
            if free_arms: key(s.arm[0], f, rotation_euler=(-g*.8,0,0)); key(s.arm[1], f, rotation_euler=(g*.8,0,0))
        s.leg(f, f1+4)
        if free_arms: s.arms(f, f1+4)

# ------------------------------------------------------------------ film
LIGHTS = {  # horizon, zenith, sky strength, sun strength, sun colour
    'day': ('#b4d2f0', '#6da4e6', .95, 3.6, '#fff0d8'), 'dusk': ('#ffb487', '#5a63b0', .8, 2.3, '#ffb27a'),
    'night': ('#454d92', '#0d1440', 1.15, 1.5, '#9db4ff'), 'pink': ('#f7a9bd', '#403c8c', .85, 2.2, '#ffc8b0'),
    'dawn': ('#ffd9b0', '#8fb4e8', .9, 2.8, '#ffd9a8'), 'overcast': ('#c9d3dc', '#94a5b8', 1.1, 1.4, '#eef2ff')}

class Film:
    def __init__(s, words='words.json', seconds=None, fps=30, seed=11, font=None, size=(1080, 1920)):
        """words: words.json from "vlv.py align" (path relative to the scene file) or a list of (text, start_seconds)."""
        R.seed(seed); s.fps = fps; s.dir = os.path.dirname(os.path.abspath(sys.argv[0])); s.size = size
        if isinstance(words, str):
            j = json.load(open(os.path.join(s.dir, words), encoding='utf-8')); seconds = seconds or j['seconds']; s.words = [dict(w) for w in j['words']]
        else: s.words = [dict(text=t, start=a) for t, a in words]
        if not seconds: raise ValueError('Give Film(seconds=...)')
        s.end = round(seconds*fps); S.frame_start = 1; S.frame_end = s.end; S.render.fps = fps
        s.font = _Font(font or FONT); s.used = {}; s.placed = []; S.render.resolution_x, S.render.resolution_y = size; s._setup_camera(); s._setup_light(); s._card = None
    def F(s, sec): return round(sec*s.fps)+1
    def W(s, i):
        """Frame on which word i is sung."""
        return s.F(s.words[i]['start'])
    # ---- words
    def width(s, texts, size=.075): return sum(s.font.cells(t)[1]*size for t in texts)+size*7*(len(texts)-1)
    def phrase(s, ids, at, out, size=.075, color='#fffaf0', night=False, parent=None, source=None, max_width=None):
        """Place words on one line. ids: word numbers. at=(centre x, y, baseline z). out: frame when they scatter.
        size: size of one block. color: one colour or a list with one per word. night=True makes them glow softly.
        source=(x,y,z): point the blocks fly out from. max_width shrinks the line to fit."""
        T = [s.words[i]['text'] for i in ids]; w = s.width(T, size)
        if max_width and w > max_width: size *= max_width/w; w = max_width
        x = at[0]-w/2; col = [color]*len(ids) if isinstance(color, str) else color
        for n, i in enumerate(ids):
            if i in s.used: print(f'WARNING word {i} "{T[n]}" is placed twice')
            s.used[i] = 1; on = s.W(i)
            if out < on+12: print(f'WARNING word {i} "{T[n]}" leaves at frame {out}, too soon after it is sung at {on}')
            s._word(i, T[n], on, out, x, at[1], at[2], size, col[n], TEXT_NIGHT if night else MATTE, parent, source); x += (s.font.cells(T[n])[1]+7)*size
        return w
    def title(s, text, at, on, out=None, size=.075, color='#fffaf0', night=False, parent=None, source=None, max_width=5.4):
        """Block text that is not sung: a name, a message, the end card. on = frame when it is complete. out=None keeps it to the end."""
        T = text.split(); w = s.width(T, size)
        if max_width and w > max_width: size *= max_width/w; w = max_width
        x = at[0]-w/2; out = out or s.end+30; s.titles = getattr(s, 'titles', 0)+1
        for n, t in enumerate(T):
            s._word(f'title{s.titles}_{n}', t, on, out, x, at[1], at[2], size, color, TEXT_NIGHT if night else MATTE, parent, source); x += (s.font.cells(t)[1]+7)*size
        return w
    def _word(s, i, t, on, out, x, y, z, vs, col, mat, par, src):
        P, w = s.font.cells(t); K = 5; G = [[] for _ in range(K)]; c0 = lin(col)
        for p in P: G[min(K-1, max(0, int(p[0]/w*K+R.uniform(-.9, .9))))].append(p)
        for g, L in enumerate(G):
            if not L: continue
            V = []; Pn = []; C = []; a0 = []; a1 = []; a2 = []
            for ci, cj in L:
                c = Vector((x+(ci+.5)*vs, y+R.uniform(-.01, .01), z+(cj+.5)*vs)); n = len(V)
                sr = Vector(src) if src else Vector((x+w*vs/2+R.uniform(-1, 1), y-.6, z-2.6)); md = c.lerp(sr, .35)+Vector((R.uniform(-1, 1), R.uniform(-1, .1), R.uniform(-.3, .8)))
                e = Euler([R.uniform(-2, 2) for _ in range(3)]); ou = c+Vector((R.uniform(-1.6, 1.6), R.uniform(-1.4, .4), R.uniform(-.6, 1.6)))
                for a, b, d in _C:
                    v = Vector((a*vs*.49, b*vs*1.4, d*vs*.49)); V.append(c+v); a0.append(sr); r = v.copy(); r.rotate(e); a1.append(md+r*.9); a2.append(ou)
                Pn += [tuple(q+n for q in f) for f in _F]; k = 1+R.uniform(-.09, .09); C += [c0[0]*k, c0[1]*k, c0[2]*k, 1]*24
            o = obj(_mk('word', V, Pn, C, mat), (0,0,0), par, f'word{i}'); o.shape_key_add(name='B'); ks = []
            for nme, arr in (('from', a0), ('fly', a1), ('out', a2)):
                q = o.shape_key_add(name=nme, from_mix=False); q.data.foreach_set('co', [u for v in arr for u in v]); ks.append(q)
            st = on-10+g*1.6
            def kv(q, f, v): q.value = v; q.keyframe_insert('value', frame=f)
            kv(ks[0], st, 1); kv(ks[0], st+5, 0); kv(ks[1], st, 0); kv(ks[1], st+5, 1); kv(ks[1], st+11, 0); kv(ks[2], out+g*.6, 0); kv(ks[2], out+9+g*.6, 1)
            win(o, (int(st), int(out+13)))
        pts = R.sample(P, min(40, len(P))); s.placed.append(dict(i=i, text=t, on=on, out=out, par=par, pts=[Vector((x+(a+.5)*vs, y-vs*1.5, z+(b+.5)*vs)) for a, b in pts]))
    # ---- camera
    def _setup_camera(s):
        s.cam = obj(bpy.data.cameras.new('cam'), name='cam'); S.camera = s.cam; d = s.cam.data; d.lens = 28; d.sensor_fit = 'VERTICAL'; d.sensor_height = 36; d.clip_end = 300; d.clip_start = .05
        s.target = empty(); c = s.cam.constraints.new('TRACK_TO'); c.target = s.target; c.track_axis = 'TRACK_NEGATIVE_Z'; c.up_axis = 'UP_Y'
    def camera(s, keys):
        """keys: [(frame, (camera x,y,z), (look-at x,y,z)), ...]. At distance d a 9:16 view is 0.72*d wide and 1.29*d tall."""
        for f, a, b in keys: key(s.cam, f, location=a); key(s.target, f, location=b)
    def cloud_cut(s, f0, f1, color=(.97, .97, 1)):
        """White cloud pass that is fully opaque in the middle third. Hide scene swaps and teleports there."""
        if not s._card:
            m = bpy.data.materials.new('card'); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear(); N = nt.nodes.new
            o, x, t, e = N('ShaderNodeOutputMaterial'), N('ShaderNodeMixShader'), N('ShaderNodeBsdfTransparent'), N('ShaderNodeEmission'); e.inputs[0].default_value = (*color, 1)
            nt.links.new(t.outputs[0], x.inputs[1]); nt.links.new(e.outputs[0], x.inputs[2]); nt.links.new(x.outputs[0], o.inputs[0]); s._mix = x.inputs[0]
            me = bpy.data.meshes.new('card'); me.from_pydata([(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)], [], [(0,1,2,3)]); me.materials.append(m)
            s._card = obj(me, (0,0,-.5), s.cam, 'card'); s._card.visible_shadow = s._card.visible_diffuse = s._card.visible_glossy = False; s.cuts = []
        t = (f1-f0)/3; s.cuts.append((f0, f1))
        for f, v in ((f0, 0), (f0+t, 1), (f1-t, 1), (f1, 0)): s._mix.default_value = v; s._mix.keyframe_insert('default_value', frame=f)
        return round((f0+f1)/2)
    # ---- light
    def _setup_light(s):
        s.sun = bpy.data.lights.new('sun', 'SUN'); s.sun.angle = .03; o = obj(s.sun, name='sun'); o.rotation_euler = (.75, .1, -.65)
        w = bpy.data.worlds.new('w'); S.world = w; w.use_nodes = True; nt = w.node_tree; s.bg = next(n for n in nt.nodes if n.type == 'BACKGROUND')
        tc, sp, mr, s.sky = (nt.nodes.new(n) for n in ('ShaderNodeTexCoord', 'ShaderNodeSeparateXYZ', 'ShaderNodeMapRange', 'ShaderNodeMixRGB')); mr.inputs[1].default_value = .02; mr.inputs[2].default_value = .62
        nt.links.new(tc.outputs['Generated'], sp.inputs[0]); nt.links.new(sp.outputs[2], mr.inputs[0]); nt.links.new(mr.outputs[0], s.sky.inputs[0]); nt.links.new(s.sky.outputs[0], s.bg.inputs[0])
        S.view_settings.view_transform = 'Standard'; s.light([(1, 'day')])
    def light(s, keys):
        """keys: [(frame, 'day'|'dusk'|'night'|'pink'|'dawn'|'overcast' or a custom tuple), ...]. Repeat a mood to hold it."""
        for f, m in keys:
            h, z, b, e, c = LIGHTS[m] if isinstance(m, str) else m
            for q, v in ((s.sky.inputs[1], lin(h)), (s.sky.inputs[2], lin(z)), (s.bg.inputs[1], b)): q.default_value = v; q.keyframe_insert('default_value', frame=f)
            s.sun.energy = e; s.sun.keyframe_insert('energy', frame=f); s.sun.color = lin(c)[:3]; s.sun.keyframe_insert('color', frame=f)
    # ---- checks
    def check(s):
        """Find words that are missing, cut off, hidden behind something, or overlapping another word."""
        bad = 0; info = {}
        for i, w in enumerate(s.words):
            if i not in s.used: print(f'PROBLEM word {i} "{w["text"]}" is never shown'); bad += 1
        for p in s.placed:
            last = min(p['out'], s.end)
            for f in sorted({min(p['on']+6, s.end), (p['on']+6+last)//2, last-2}):
                if not 1 <= f <= s.end or f < p['on']+4: continue
                info.setdefault(f, []).append(p)
        for f in sorted(info):
            S.frame_set(f); dg = bpy.context.evaluated_depsgraph_get(); cam = s.cam.matrix_world.translation
            if any(a+(b-a)*.15 < f < b-(b-a)*.15 for a, b in getattr(s, 'cuts', [])): continue
            for p in info[f]:
                M = p['par'].matrix_world if p['par'] else None; off = hid = 0; who = {}
                for q in p['pts']:
                    v = M @ q if M else q; c = world_to_camera_view(S, s.cam, v)
                    if not (.02 < c.x < .98 and .02 < c.y < .98 and c.z > 0): off += 1; continue
                    d = v-cam; u = d.normalized(); at = .06; hit = True
                    while hit:                                   # look through the cloud card
                        hit, h, _, _, o, _ = S.ray_cast(dg, cam+u*at, u, distance=max(.001, d.length-at-.06))
                        if not hit or o.name.split('.')[0] != 'card': break
                        at = (h-cam).length+.01
                    if hit and o.name.split('.')[0] not in (f'word{p["i"]}',): hid += 1; k = o.name.split('.')[0]; who[k] = who.get(k, 0)+1
                n = len(p['pts']); when = 'as it is sung' if f < p['on']+8 else 'later'
                if off/n > .12: print(f'PROBLEM frame {f}: word {p["i"]} "{p["text"]}" is {off*100//n}% outside the picture ({when})'); bad += 1
                if hid/n > .12: print(f'PROBLEM frame {f}: word {p["i"]} "{p["text"]}" is {hid*100//n}% hidden by {max(who, key=who.get)} ({when})'); bad += 1
        print(f'CHECK {len(s.words)} words, {bad} problem(s)'); return bad
    # ---- output
    def run(s):
        """Must be the last line of the scene file."""
        if s._card: win(s._card, *sorted(s.cuts))
        a = json.loads(os.environ.get('VLV_JOB', '{"mode":"check"}'))
        if a['mode'] == 'info': print('INFO '+json.dumps(dict(frames=s.end, fps=s.fps))); return
        if a['mode'] == 'check': s.check(); return
        r = S.render; r.resolution_x, r.resolution_y = s.size; r.resolution_percentage = a['percent']; r.image_settings.file_format = 'PNG'; r.use_persistent_data = True
        r.use_motion_blur = a['blur']; r.motion_blur_shutter = .5; c = S.cycles; c.samples = a['samples']; c.use_denoising = True; c.adaptive_threshold = a.get('threshold', .1)
        c.max_bounces = 3; c.diffuse_bounces = 2; c.transparent_max_bounces = 4; c.denoising_prefilter = 'FAST'; c.denoising_quality = 'FAST'
        dev = 'CPU'
        if a['device'] != 'cpu': dev = use_gpu()
        if dev == 'CPU': c.device = 'CPU'; r.threads_mode = 'FIXED'; r.threads = a['threads']
        print('DEVICE', dev, flush=True)
        if a['device'] == 'gpu' and dev == 'CPU': print('PROBLEM no usable GPU found'); sys.exit(3)
        os.makedirs(a['out'], exist_ok=True)
        for f in a['frames']:
            p = os.path.join(a['out'], f'f{f:05d}.png')
            if os.path.exists(p): continue
            t = time.time(); S.frame_set(f); r.filepath = p[:-4]+'.part.png'; bpy.ops.render.render(write_still=True); os.replace(r.filepath, p); print('FRAME', f, round(time.time()-t, 2), flush=True)

def use_gpu():
    """Turn on the best available GPU backend. Returns its name, or 'CPU'."""
    try: pr = bpy.context.preferences.addons['cycles'].preferences
    except Exception: return 'CPU'
    for t in ('OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI'):
        try: pr.compute_device_type = t; pr.refresh_devices() if hasattr(pr, 'refresh_devices') else pr.get_devices()
        except Exception: continue
        g = [d for d in pr.devices if d.type == t]
        if g:
            for d in pr.devices: d.use = d.type == t
            S.cycles.device = 'GPU'
            try: S.cycles.denoiser = 'OPTIX' if t == 'OPTIX' else 'OPENIMAGEDENOISE'
            except Exception: pass
            try: S.cycles.denoising_use_gpu = True
            except Exception: pass
            return f'{t} ({", ".join(d.name for d in g)})'
    return 'CPU'
