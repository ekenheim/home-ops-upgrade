"""Keeps overlapping paper from turning black.

One piece can hold several outlines that overlap, such as a helmet and its brim,
with their tops at exactly the same height. On the processor Cycles then lets the
one shade the other, and the overlap comes out black (an NVIDIA card does not).
Lifting the later outline by a hair solves it: a paper is .055 thick.
"""
from collections import Counter, defaultdict

LIFT = 0.0002
EDGE = 0.001  # outlines that only touch do not count


def lift(meshes):
    """Returns how many outlines were lifted."""
    total = 0
    for me in meshes:
        if me.shape_keys or len(me.polygons) < 2:
            continue
        flat = defaultdict(list)
        for f in me.polygons:
            if f.normal.z > 0.9999:
                v = [me.vertices[i].co for i in f.vertices]
                x, y = [p.x for p in v], [p.y for p in v]
                flat[round(v[0].z, 5)].append((min(x), max(x), min(y), max(y), list(f.vertices)))
        for tops in flat.values():
            used = Counter(i for t in tops for i in t[4])
            level = []
            for n, (x0, x1, y0, y1, corners) in enumerate(tops):
                below = [
                    level[m]
                    for m, (a0, a1, b0, b1, _) in enumerate(tops[:n])
                    if min(x1, a1) - max(x0, a0) > EDGE and min(y1, b1) - max(y0, b0) > EDGE
                ]
                # Outlines that share corners are one surface, not two papers.
                level.append(1 + max(below) if below and all(used[i] == 1 for i in corners) else 0)
                if level[n]:
                    total += 1
                    for i in corners:
                        me.vertices[i].co.z += LIFT * level[n]
        me.update()
    return total
