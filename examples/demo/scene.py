# SPDX-License-Identifier: GPL-3.0-or-later
"""Demo: a complete 16-second film with original lyrics (written for this skill).
Story: a girl waters flowers, a cloud invites her along, they arrive on a floating island at night,
meet a friend and laugh; the camera ends on the white cloud it started from, so the video loops."""
from engine import *

film = Film('words.json'); F, W = film.F, film.W
END = film.end
CUT = film.cloud_cut(F(6.9), F(7.8))          # returns the middle frame, where the picture is fully white
DAY, NIGHT = (1, CUT), (CUT, END)             # spans: which part of the film each object belongs to

# ---------------------------------------------------------------- scene 1: garden, day
land(-14, 26, DAY, path=(-10, 24))
for x, y, s in [(-5, 9, 1.3), (6, 10, 1.5), (12, 8, 1.2), (17, 13, 1.6), (1, 17, 1.3)]: tree(x, y, s, DAY)
house(-2.5, 15, DAY); house(9, 18, DAY, wall='#a9d6cf'); clouds(-14, 26, DAY)
flowers(45, -4, 6, -4, 3.5, 10, DAY, keep_clear=[(-1, 1, -9, 1.2)])

girl = Character((0, 0, 0), outfit='dress', hair='bun', top='#e8608a', trim='#ffd45e', skin='#c98d62', extras=('earrings',)).show((1, END))
girl.face(1, END, happy=[(F(3.2), F(4.0)), (F(12.4), END-10)])
girl.arms(F(1.4), F(1.8), (-1.2, 0, .1), (-2.4, 0, .2)); girl.look(F(1.4), F(1.8), -.25, 0, .3)
girl.arms(F(3.2), F(3.6)); girl.look(F(3.2), F(3.6))
girl.walk(F(4.1), F(6.8), (7.6, 0, 0))

# the friendly cloud: starts right in front of the camera, then leads the way
puff = box([(0, 0, 0, 2.2, 1.0, .9, '#ffffff'), (-.8, 0, -.1, 1.1, .9, .6, '#ffffff'), (.9, .05, -.1, 1.2, .9, .6, '#ffffff'), (.1, 0, .5, 1.1, .8, .5, '#ffffff'),
            (-.3, -.53, .08, .14, .04, .2, '#22130f'), (.3, -.53, .08, .14, .04, .2, '#22130f'), (0, -.53, -.16, .3, .04, .06, '#c0506a')], (0, -2.2, 2.0), name='puff')
to(puff, F(.4), F(1.4), location=(2.4, -.2, 3.4)); to(puff, F(4.0), F(6.8), location=(10.4, -.2, 3.8))

film.phrase([0, 1], at=(.4, .3, 5.6), out=F(4.0), size=.085, max_width=5.4, color=['#fffaf0', '#ee6f9c'], source=(2.4, -.2, 3.4))
film.phrase([2, 3, 4], at=(5.6, .3, 5.2), out=F(6.4), size=.075, max_width=4.6, color='#c22a3a')

# ---------------------------------------------------------------- scene 2: floating island, night
Z = 30
island(40, 2, Z, NIGHT); tree(37.4, 3.9, .9, NIGHT, z=Z, leaves=BLOSSOM); stars(5, 80, NIGHT, z=(14, 90)); moon(54, 74, NIGHT)
for i in range(8): cloud(26+i*4, R.uniform(12, 30), Z-R.uniform(4, 9), NIGHT, s=1.5, color='#c9d2f5')
linear(True); key(puff, CUT-1, location=puff.location); key(puff, CUT, location=(42.2, 1.6, Z+4.6)); linear(False)
girl.teleport(CUT, (39.1, .6, Z)); girl.turn(CUT, CUT+1, .35); girl.look(F(8.2), F(8.8), -.3, 0, .1); girl.look(F(11.2), F(11.8), 0, .1, .2)
friend = Character((41.0, .6, Z), -.35, outfit='jacket', hair='curly', top='#3f6fb5', trim='#fff4e2', bottom='#4a4f63', extras=('glasses',)).show(NIGHT)
friend.face(CUT, END, happy=[(F(12.6), END-10)]); friend.look(F(8.4), F(9.0), -.3, 0, -.1); friend.look(F(11.4), F(12.0), 0, -.1, -.2)
friend.arms(F(10.2), F(10.7), (0, 0, 0), (-2.6, 0, .2)); friend.arms(F(12.0), F(12.4)); girl.arms(F(12.2), F(12.6), (-1.4, 0, .5), (-1.4, 0, -.5))
rising_lanterns(16, 34, 46, 4, 12, F(8.6), END+1, z=Z-3)
point_light((40, -4, Z+4.5), 260)                                        # warm light on the faces: night scenes need it
film.phrase([5, 6], at=(40, .4, Z+6.4), out=F(12.0), size=.08, night=True); film.phrase([7], at=(40, .4, Z+4.5), out=F(12.0), size=.09, color='#ffd27a', night=True)
film.phrase([8, 9], at=(40, .4, Z+5.0), out=F(14.6), size=.085, color='#ffd27a', night=True)
to(puff, F(14.0), F(15.4), location=(40, -2.2, Z+2.0))                   # back in front of the camera for the loop

# ---------------------------------------------------------------- light and camera
film.light([(1, 'day'), (CUT-1, 'day'), (CUT, 'night'), (F(14.2), 'night'), (END, 'day')])        # dawn, so the last frame matches the first
film.camera([(1, (0, -3.1, 2.17), (0, 0, 2.17)), (F(.4), (0, -3.2, 2.17), (0, 0, 2.17)), (F(1.4), (-.3, -9.6, 2.8), (.2, 0, 3.9)), (F(3.9), (.6, -9.8, 2.8), (.4, 0, 3.9)),
             (F(5.4), (5.4, -9.8, 3.0), (5.4, 0, 3.9)), (F(6.6), (7.0, -9.8, 3.0), (7.0, 0, 4.0)), (CUT-1, (9, -9.6, 4.5), (9, 0, 6)), (CUT, (39, -13, Z+1), (40, 1, Z+3)), (F(8.4), (39.6, -10.6, Z+3), (40, 1, Z+4)),
             (F(11.8), (40.5, -9.8, Z+3), (40, 1, Z+4)), (F(14.0), (40, -8.8, Z+3), (40, 1, Z+3.6)), (END, (40, -3.1, Z+2.17), (40, 0, Z+2.17))])

film.run()
