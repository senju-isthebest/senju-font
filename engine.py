import math, random
import numpy as np
from shapely.geometry import MultiPoint, LineString, Polygon, MultiPolygon
from shapely.ops import unary_union
from shapely import affinity

NIB_ANGLE = math.radians(35)
NIB_RATIO = 0.40
WMUL = 2.25


def catmull(pts, per=9):
    if len(pts) == 2:
        (x0, y0), (x1, y1) = pts
        n = max(4, int(math.hypot(x1 - x0, y1 - y0) / 10))
        return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]
    P = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        d = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        n = max(4, int(d / 14), per // 2)
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(pts[-1])
    return out


def polyline(pts):
    out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(2, int(math.hypot(x1 - x0, y1 - y0) / 10))
        for i in range(n):
            out.append((x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n))
    out.append(pts[-1])
    return out


def ellipse_pts(x, y, w, ang=NIB_ANGLE, ratio=NIB_RATIO, m=14):
    a = max(w, 2) / 2.0
    b = a * ratio
    phi = np.linspace(0, 2 * math.pi, m, endpoint=False)
    ex = a * np.cos(phi)
    ey = b * np.sin(phi)
    c, s = math.cos(ang), math.sin(ang)
    return np.column_stack([x + ex * c - ey * s, y + ex * s + ey * c])


def profile(t, w):
    w0, w1, w2 = w
    wm = 2 * w1 - (w0 + w2) / 2.0
    return (1 - t) ** 2 * w0 + 2 * t * (1 - t) * wm + t * t * w2


def stroke_geom(pts, w=(18, 46, 8), sharp=False, rng=None, scratch=False):
    dense = polyline(pts) if sharp else catmull(pts)
    N = len(dense)
    geoms, prev = [], None
    for i, (x, y) in enumerate(dense):
        t = i / max(1, N - 1)
        e = ellipse_pts(x, y, max(profile(t, w) * WMUL, 5))
        if prev is not None:
            geoms.append(MultiPoint(np.vstack([prev, e])).convex_hull)
        prev = e
    if not geoms:
        geoms.append(Polygon(prev))
    g = unary_union(geoms)
    if scratch and rng is not None and N > 14 and max(w) > 34:
        w = tuple(v * WMUL for v in w)
        cuts = []
        for _ in range(rng.choice([1, 2, 2, 3])):
            a = rng.uniform(0.12, 0.55)
            b = a + rng.uniform(0.18, 0.4)
            seg = dense[int(a * N):min(N, int(b * N))]
            if len(seg) < 4:
                continue
            d = rng.uniform(-0.3, 0.3) * max(w)
            off = []
            for j in range(len(seg)):
                p0 = seg[max(0, j - 1)]
                p1 = seg[min(len(seg) - 1, j + 1)]
                dx, dy = p1[0] - p0[0], p1[1] - p0[1]
                L = math.hypot(dx, dy) or 1
                off.append((seg[j][0] - dy / L * d, seg[j][1] + dx / L * d))
            cuts.append(LineString(off).buffer(rng.uniform(1.2, 2.6), cap_style=1))
        if cuts:
            g = g.difference(unary_union(cuts))
    return g


def dab(x, y, size=1.0, rng=None):
    return stroke_geom([(x - 16 * size, y - 13 * size), (x + 17 * size, y + 14 * size)], (27 * size, 35 * size, 25 * size), rng=None, scratch=False)


def ellipse_stroke(cx, cy, rx, ry, a0=0, a1=360, w=(30, 44, 22), n=None):
    n = n or max(8, int(abs(a1 - a0) / 24))
    pts = [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]
    return pts


class Glyph:
    def __init__(self):
        self.parts = []  # (kind, data)

    def s(self, pts, w=(18, 46, 8), sharp=False, scratch=False):
        self.parts.append(('s', pts, w, sharp, scratch))
        return self

    def e(self, cx, cy, rx, ry, a0=0, a1=360, w=(30, 44, 22)):
        self.parts.append(('s', ellipse_stroke(cx, cy, rx, ry, a0, a1), w, False, False))
        return self

    def d(self, x, y, size=1.0):
        self.parts.append(('d', x, y, size))
        return self

    def dots(self, n, x, y, below=False, gap=34):
        if n == 1:
            pos = [(x, y)]
        elif n == 2:
            pos = [(x - gap * 0.9, y + 6), (x + gap * 0.9, y - 6)]
        else:
            if below:
                pos = [(x - gap, y + 20), (x + gap, y + 20), (x, y - 26)]
            else:
                pos = [(x - gap, y - 18), (x + gap, y - 18), (x, y + 28)]
        for p in pos:
            self.d(p[0], p[1], 0.95)
        return self

    def geom(self, seed, slant=0):
        rng = random.Random(seed)
        gs = []
        for p in self.parts:
            if p[0] == 's':
                gs.append(stroke_geom(p[1], p[2], p[3], rng, p[4]))
            else:
                gs.append(dab(p[1], p[2], p[3]))
        g = unary_union(gs) if gs else Polygon()
        if slant and not g.is_empty:
            g = affinity.affine_transform(g, [1, math.tan(math.radians(slant)), 0, 1, 0, 0])
        return g
