# Engine guide

`scene.py` starts with `from engine import *` and ends with `film.run()`. See `examples/demo/scene.py` for a complete film.

## Space and time
- +X right, +Y away from the camera, +Z up. The ground is z=0. The camera normally sits at negative Y.
- One person is about 3.8 tall. Words usually sit at z 4.5 to 6.6, just above the head, at y about 0.3.
- Everything is timed in **frames** (30 per second, first frame is 1).
  `F = film.F` turns clip seconds into a frame. `W = film.W` gives the frame on which word number i is sung.
- At distance d the picture shows **0.72 x d** across and **1.29 x d** up and down. At d=10 that is 7.2 x 12.9.
- A **span** is `(first_frame, last_frame)`. Give every object the span in which it can be seen. This keeps rendering fast.

## Film
```python
film = Film('words.json')                       # film.end is the last frame
film.phrase([0,1,2], at=(x, y, z), out=frame, size=.075, color='#fffaf0', max_width=5.4)
```
- `ids` are word numbers. They are laid out on one line, centred on x, standing on z. Each word assembles as it is sung.
- `out` is the frame when the line scatters: at least 12 frames after its last word, ideally when the next line starts.
- `size` is the block size: .075 to .1 normally, .12 for a big single word, .05 to .06 in close-ups. `max_width` shrinks to fit.
- `color` can be a list with one colour per word. `night=True` makes words glow softly. Use it in dark scenes.
- `source=(x,y,z)`: where the blocks fly out from (a letter, a hand, a lamp). `parent=empty`: words travel with it, and `at` becomes relative to it.
- `film.width(['word','word'], size)` measures a line.
- `film.title('Name or message', at=(x,y,z), on=frame, out=None, size=.075, color=, night=)` shows block text that is not sung, such as an end card. `out=None` keeps it until the end.

```python
film.camera([(frame, (cam x,y,z), (look-at x,y,z)), ...])      # one list for the whole film, one continuous move
film.light([(1,'day'), (400,'day'), (480,'dusk'), (560,'night')])   # repeat a mood to hold it; also 'pink' 'dawn' 'overcast'
CUT = film.cloud_cut(f0, f1)     # white cloud pass about 25-30 frames long; returns the fully white middle frame
```
Do every jump (camera, characters, light) between `CUT-1` and `CUT`, and end/start the spans of the two places at `CUT`.
A custom light mood is `(horizon, zenith, sky strength, sun strength, sun colour)`.

## Moving things
```python
to(o, f0, f1, location=(x,y,z))     # hold until f0, arrive at f1. Preferred. Call in time order for each object
key(o, f, scale=(1,1,1))            # one raw key. Properties: location, rotation_euler, scale
linear(True) ... linear(False)      # constant speed for keys made in between
win(o, (a,b), (c,d))                # visible only in these spans
```
To make something appear: `o.scale=(0,0,0); to(o, f, f+8, scale=(1,1,1))`.

## Building
```python
box([(cx,cy,cz, sx,sy,sz, '#hex'), (.., '#hex', (rx,ry,rz))], loc=(0,0,0), parent=None, jit=.05, mat=MATTE)
```
One object from many boxes. Build **any** prop this way (car, piano, temple, train, phone) as a small function in `scene.py`.
Materials: `MATTE`, `GLOW` (lamps), `WATER`, `STAR`, `MOON`. `obj(mesh_, loc)` places a shared mesh; `empty(loc)` is an invisible handle.

Ready-made (each ends with one or more spans):
`land(x0,x1,span, hole=(xa,xb,ya,yb), path=(xa,xb), colors=GRASS)` `water(x0,x1,y0,y1,span)` (inside a hole) `tree(x,y,size,span, leaves=LEAVES|BLOSSOM, z=0)`
`house(x,y,span, s=1.2, wall=, roof=, door=)` `cloud(x,y,z,span)` `clouds(x0,x1,span)` `stars(x0,x1,span, z=(12,60))` `moon(x,z,span)` `island(x,y,z,span)`
`flowers(n,x0,x1,y0,y1,start,span, colors=, keep_clear=[(xa,xb,ya,yb)])` `rising_lanterns(n,x0,x1,y0,y1,start,end)` `point_light((x,y,z), power, frames=[(f,power)])`
`build_blocks([[boxes],[boxes],...], start, step, span)` makes blocks rain in and assemble; list the groups from bottom to top.
`p = paper_plane(); follow = fly(p, [(frame,(x,y,z)),...])` flies along a path; use `parent=follow` for words that travel with it. Works for birds or kites too.
Change ground and leaf colours for the season or place: sand, snow, autumn, city paving.

## Characters
```python
a = Character((0,0,0), rz=0, outfit='kurta', hair='short', skin='#b87850', hair_color='#2a1a14',
              top='#e2a42c', bottom='#f5efe2', trim='#8c2f39', shoes='#7a4526', extras=('glasses',), scale=1).show((1, 400))
```
- outfit: `kurta shirt jacket dress saree`. hair: `short long bun curly bald`. extras: `glasses beard cap turban earrings bindi scarf`. `scale=.7` makes a child.
- `rz=0` faces the camera, `math.pi/2` faces right, `-math.pi/2` left, `math.pi` away. Three-quarter views (about .6) show the face best.
- `a.face(f0, f1, happy=[(x,y)])` blinks and smiles: call it once per character.
- `a.walk(f0, f1, (x,y,0))` `a.turn(f0,f1,rz)` `a.move(f0,f1,loc)` `a.sit(f0,f1,loc)` `a.stand(f0,f1)` `a.teleport(CUT, loc)`
- `a.look(f0,f1, x, y, z)`: x + is down, - is up; y tilts; z turns. `a.arms(f0,f1, left, right)`: each is (x,y,z); x -1.5 is straight ahead, -2.7 up, 0 hanging.
- `a.hold(thing, side=1)` puts an object in a hand. Parts: `a.root a.head a.arm[0] a.arm[1] a.legs`.
- Call the methods of one character in time order, and do not overlap `walk` with `arms` unless `free_arms=False`.
