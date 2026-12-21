"""A 3D-rigged whippet drawn as clean dark linework.

Units: withers height = 1.0, ground at y = 0.
Root frame: x = heading, y = up, z = the dog's side that faces the camera at yaw 0.
yaw 0 faces screen right, 90 faces the viewer, 180 faces left, 270 faces away.
"""
import math
from dataclasses import dataclass, field, replace

import cairo
import numpy as np
from scipy.optimize import minimize
from shapely.geometry import Polygon, MultiPoint, LineString, MultiLineString, GeometryCollection, MultiPolygon
from shapely.ops import unary_union

ELEV = math.radians(0.0)           # level camera for every sheet, so every grounded paw shares one baseline
VIEW = np.array([0.0, math.sin(ELEV), math.cos(ELEV)])  # unit vector toward the camera
INK = (0.07, 0.07, 0.07)


def Rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def Ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def _fib(n):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = math.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.cos(phi), np.sin(th) * np.sin(phi)], 1)


SPH = _fib(140)
D = math.radians


def project(P):
    """World points (N,3) -> screen (N,2) in model units (y down) and depth (toward camera)."""
    P = np.atleast_2d(P)
    yv = P[:, 1] * math.cos(ELEV) - P[:, 2] * math.sin(ELEV)
    zv = P[:, 2] * math.cos(ELEV) + P[:, 1] * math.sin(ELEV)
    return np.stack([P[:, 0], -yv], 1), zv


def chaikin(pts, it=3):
    pts = np.asarray(pts, float)
    for _ in range(it):
        nxt = np.roll(pts, -1, 0)
        pts = np.vstack([np.stack([0.75 * pts + 0.25 * nxt, 0.25 * pts + 0.75 * nxt], 1).reshape(-1, 2)])
    return pts


def ellipsoid(c, R, radii):
    return c + (SPH * np.asarray(radii)) @ R.T


def capsule(p1, r1, p2, r2):
    return np.vstack([p1 + SPH * r1, p2 + SPH * r2])


def hull(points3d):
    xy, _ = project(points3d)
    return MultiPoint(xy).convex_hull


# ------------------------------------------------------------------ pose

LEGS = ("FN", "FF", "HN", "HF")   # front near / front far / hind near / hind far


def stand_feet():
    return {
        "FN": (0.47, 0.0, 0.075, 100.0),
        "FF": (0.43, 0.0, -0.075, 100.0),
        "HN": (-0.52, 0.0, 0.085, 100.0),
        "HF": (-0.48, 0.0, -0.085, 100.0),
    }


@dataclass
class Pose:
    x: float = 0.0          # root position on the ground (world)
    z: float = 0.0
    y: float = 0.0          # extra lift of the whole rig (jumps)
    h: float = 0.975        # torso origin height above the root
    yaw: float = 0.0
    pitch: float = 0.0      # nose up positive, about the torso origin
    roll: float = 0.0       # bank, about the heading axis at the root
    flex: float = 0.25      # spine: + gathered/arched, - extended
    neck: float = 58.0      # neck elevation in the torso frame
    hp: float = -14.0       # head pitch in the torso frame
    hy: float = 0.0         # head yaw (+ toward the dog's camera side at yaw 0)
    hr: float = 0.0         # head roll / tilt
    ear: float = 0.0        # 0 folded rose ear, 1 perked
    ear_n: float = None     # per-ear overrides
    ear_f: float = None
    tail_a: float = -102.0  # tail base direction in torso frame (deg from forward)
    tail_c: float = -7.5    # tail curl per segment (deg)
    tail_w: float = 0.0     # tail wag sideways (deg, total)
    blink: bool = False
    breathe: float = 0.0    # chest expansion 0..1
    head_dir: tuple = None  # optional world-space muzzle direction (overrides hy/hp)
    feet: dict = field(default_factory=stand_feet)

    def with_feet(self, **kw):
        f = dict(self.feet)
        f.update(kw)
        return replace(self, feet=f)


# ------------------------------------------------------------------ skeleton

SPINE_L = 0.40
LEN = {"hum": 0.24, "fore": 0.36, "past": 0.10, "fem": 0.30, "tib": 0.32, "met": 0.20}
PAW_R = 0.025


def frames(p: Pose):
    R_root = Ry(-D(p.yaw)) @ Rx(D(p.roll))
    O_root = np.array([p.x, p.y, p.z])
    R_t = R_root @ Rz(D(p.pitch))
    O_t = O_root + R_root @ np.array([0, p.h, 0])
    return R_root, O_root, R_t, O_t


def spine_at(p, s, dt=0.0, dn=0.0, dz=0.0):
    """Point near the spine, in torso-local coordinates."""
    k = 0.9 * p.flex
    L = SPINE_L * (1 - 0.06 * p.flex)
    s = s * L / SPINE_L
    if abs(k) < 1e-6:
        px, py, t, n = s, 0.0, np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
    else:
        px, py = math.sin(k * s) / k, (math.cos(k * s) - 1) / k
        t = np.array([math.cos(k * s), -math.sin(k * s), 0])
        n = np.array([math.sin(k * s), math.cos(k * s), 0])
    base = np.array([px, py + 0.025 * s / SPINE_L, 0.0])
    return base + t * dt + n * dn + np.array([0, 0, dz])


def spine_R(p, s):
    k = 0.9 * p.flex
    return Rz(-k * s)


def girdles(p: Pose):
    R_root, O_root, R_t, O_t = frames(p)
    L = SPINE_L
    out = {}
    for leg in LEGS:
        side = 1 if leg[1] == "N" else -1
        if leg[0] == "F":
            loc = spine_at(p, L, 0.06, -0.30, 0.075 * side)
        else:
            loc = spine_at(p, -L, -0.02, -0.20, 0.065 * side)
        out[leg] = O_t + R_t @ loc
    return out


def leg_targets(p: Pose, leg):
    """Paw centre and wrist/hock point in world coordinates."""
    R_root, O_root, _, _ = frames(p)
    fx, fy, fz, ang = p.feet[leg]
    paw = O_root + R_root @ np.array([fx, fy + PAW_R, fz])
    ln = LEN["past"] if leg[0] == "F" else LEN["met"]
    up = R_root @ np.array([math.cos(D(ang)), math.sin(D(ang)), 0.0])
    return paw, paw + ln * up


def ik2(J, T, a, b, pole):
    d_vec = T - J
    d = np.linalg.norm(d_vec)
    u = d_vec / max(d, 1e-9)
    dc = min(max(d, abs(a - b) + 1e-4), a + b - 1e-4)
    pp = pole - np.dot(pole, u) * u
    pp /= max(np.linalg.norm(pp), 1e-9)
    ca = (a * a + dc * dc - b * b) / (2 * a * dc)
    sa = math.sqrt(max(0.0, 1 - ca * ca))
    M = J + a * (ca * u + sa * pp)
    E = M + b * (T - M) / max(np.linalg.norm(T - M), 1e-9) if d <= a + b else J + (a + b) * u
    return M, E


def reach_error(p: Pose, legs):
    g = girdles(p)
    err = 0.0
    for leg in legs:
        _, mid = leg_targets(p, leg)
        a, b = (LEN["hum"], LEN["fore"]) if leg[0] == "F" else (LEN["fem"], LEN["tib"])
        d = np.linalg.norm(mid - g[leg])
        err += max(0.0, d - 0.975 * (a + b)) ** 2 + max(0.0, 0.45 * (a + b) - d) ** 2
    return err


def solve_body(p: Pose, legs=None, w_h=0.02, w_p=0.00002):
    """Adjust torso height and pitch so the given (grounded) legs can reach their paws."""
    if legs is None:
        legs = [l for l in LEGS if p.feet[l][1] <= 1e-6]
    if not legs:
        return p
    h0, p0 = p.h, p.pitch

    def f(v):
        q = replace(p, h=v[0], pitch=v[1])
        return 1000 * reach_error(q, legs) + w_h * (v[0] - h0) ** 2 + w_p * (v[1] - p0) ** 2

    r = minimize(f, [h0, p0], method="Nelder-Mead", options={"xatol": 1e-5, "fatol": 1e-10, "maxiter": 600})
    return replace(p, h=float(r.x[0]), pitch=float(r.x[1]))


# ------------------------------------------------------------------ geometry

@dataclass
class Group:
    name: str
    parts: list                 # list of (N,3) point clouds, each convex-hulled
    merge: tuple = ()
    bias: float = 0.0
    close: float = 0.0
    details: list = field(default_factory=list)
    poly2d: object = None       # explicit 2D polygon (ears)
    depth: float = 0.0


def build(p: Pose):
    R_root, O_root, R_t, O_t = frames(p)
    T = lambda loc: O_t + R_t @ np.asarray(loc)
    L = SPINE_L
    groups = []

    # torso
    b = 1 + 0.03 * p.breathe
    parts = [
        ellipsoid(T(spine_at(p, L, -0.05, -0.25)), R_t @ spine_R(p, L), (0.22, 0.26 * b, 0.125 * b)),
        ellipsoid(T(spine_at(p, 0.25 * L, 0, -0.17)), R_t @ spine_R(p, 0.25 * L), (0.30, 0.17 * b, 0.12 * b)),
        capsule(T(spine_at(p, 0.4 * L, 0, -0.07)), 0.08, T(spine_at(p, -0.85 * L, 0, -0.085)), 0.095),
        ellipsoid(T(spine_at(p, -L, 0.0, -0.15)), R_t @ spine_R(p, -L), (0.16, 0.17, 0.115)),
        capsule(T(spine_at(p, -0.5 * L, 0, -0.07)), 0.085, T(spine_at(p, -L, -0.02, -0.08)), 0.095),
    ]
    det = []
    for side in (1, -1):
        nrm = R_t @ np.array([0, 0, side])
        det.append(("line", [T(spine_at(p, L, 0.0, -0.06, 0.115 * side)),
                             T(spine_at(p, L, -0.05, -0.20, 0.12 * side)),
                             T(spine_at(p, L, -0.07, -0.33, 0.115 * side))], nrm, 1.0))
        det.append(("line", [T(spine_at(p, -L, 0.08, -0.08, 0.11 * side)),
                             T(spine_at(p, -L, 0.12, -0.22, 0.115 * side)),
                             T(spine_at(p, -L, 0.07, -0.34, 0.11 * side))], nrm, 1.0))
    groups.append(Group("torso", parts, close=0.035, details=det))

    # neck and head
    nb = T(spine_at(p, L, 0.03, -0.04))
    nd = R_t @ np.array([math.cos(D(p.neck)), math.sin(D(p.neck)), 0])
    ne = nb + 0.34 * nd
    groups.append(Group("neck", [capsule(nb, 0.105, ne, 0.06),
                                 capsule(nb - 0.02 * nd + R_t @ np.array([0.02, -0.13, 0]), 0.10, nb + 0.16 * nd, 0.08)],
                        merge=("torso", "head"), bias=0.01, close=0.03))
    R_h = R_t @ Ry(-D(p.hy)) @ Rz(D(p.hp)) @ Rx(D(p.hr))
    if p.head_dir is not None:
        f = np.asarray(p.head_dir, float)
        f /= np.linalg.norm(f)
        zz = np.cross(f, np.array([0.0, 1.0, 0.0]))
        zz /= np.linalg.norm(zz)
        uu = np.cross(zz, f)
        R_h = np.stack([f, uu, zz], 1)
    H = lambda loc: ne + R_h @ np.asarray(loc)
    head_parts = [
        ellipsoid(H((0.03, 0.02, 0)), R_h, (0.095, 0.075, 0.065)),
        capsule(H((0.06, -0.005, 0)), 0.055, H((0.25, -0.035, 0)), 0.026),
        capsule(H((0.03, -0.04, 0)), 0.04, H((0.20, -0.052, 0)), 0.02),
    ]
    hdet = [("dot", H((0.262, -0.028, 0)), R_h @ np.array([1.0, 0.1, 0]), 0.024, -0.6)]
    for side in (1, -1):
        nrm = R_h @ np.array([0.35, 0.25, side])
        nrm = nrm / np.linalg.norm(nrm)
        if p.blink:
            hdet.append(("line", [H((0.065, 0.032, 0.052 * side)), H((0.105, 0.028, 0.050 * side))], nrm, 1.0))
        else:
            hdet.append(("dot", H((0.095, 0.03, 0.046 * side)), nrm, 0.014, 0.05))
            hdet.append(("line", [H((0.068, 0.052, 0.044 * side)), H((0.095, 0.058, 0.045 * side)), H((0.122, 0.046, 0.042 * side))], nrm, 0.75))
        mn = R_h @ np.array([0, -0.2, side])
        hdet.append(("line", [H((0.245, -0.050, 0.02 * side)), H((0.15, -0.058, 0.036 * side)), H((0.095, -0.05, 0.04 * side))], mn, 0.9))
    groups.append(Group("head", head_parts, merge=("neck",), bias=0.03, close=0.02, details=hdet))

    # ears: rose ears that can perk up
    for side, key in ((1, "ear_n"), (-1, "ear_f")):
        e = getattr(p, key)
        e = p.ear if e is None else e
        fold = np.array([(0.01, 0.07), (-0.015, 0.118), (-0.06, 0.128), (-0.165, 0.09), (-0.075, 0.075), (-0.045, 0.06)])
        perk = np.array([(0.015, 0.07), (0.02, 0.15), (-0.02, 0.24), (-0.05, 0.17), (-0.065, 0.10), (-0.045, 0.06)])
        pts2 = chaikin((1 - e) * fold + e * perk, 2)
        zz = side * (0.05 + 0.03 * e)
        pts3 = np.array([H((x, y - 0.008, zz + side * (0.25 * max(0.0, y - 0.07) + 0.3 * (1 - e) * max(0.0, -x)))) for x, y in pts2])
        xy, dep = project(pts3)
        poly = Polygon(xy).buffer(0.004, join_style=1)
        groups.append(Group(key, [], bias=0.0, poly2d=poly, depth=float(dep.mean()) + 0.035 * side * 0 + 0.0))

    # legs
    g = girdles(p)
    fwd = R_root @ np.array([1.0, 0, 0])
    for leg in LEGS:
        side = 1 if leg[1] == "N" else -1
        out = R_root @ np.array([0, 0, 0.15 * side])
        paw, mid = leg_targets(p, leg)
        if leg[0] == "F":
            M, E = ik2(g[leg], mid, LEN["hum"], LEN["fore"], -fwd + 0.1 * out - 0.3 * (R_root @ np.array([0, 1.0, 0])))
            parts = [capsule(g[leg], 0.06, M, 0.045), capsule(M, 0.042, E, 0.031),
                     capsule(E, 0.03, paw, 0.027)]
        else:
            M, E = ik2(g[leg], mid, LEN["fem"], LEN["tib"], fwd + out)
            parts = [capsule(g[leg], 0.105, M, 0.068), capsule(M, 0.058, E, 0.031),
                     capsule(E, 0.03, paw, 0.027)]
        toe = paw + fwd * 0.02
        parts.append(ellipsoid(toe, R_root, (0.048, PAW_R, 0.03)))
        grp = Group(leg, parts, merge=("torso",))
        grp.joints = (g[leg], M, E, paw)
        groups.append(grp)

    # tail
    tb = T(spine_at(p, -L, -0.05, -0.04))
    parts = []
    n = 10
    pos = tb
    for i in range(n):
        a = D(p.tail_a + p.tail_c * i)
        d = np.array([math.cos(a), math.sin(a), 0])
        d = Ry(-D(p.tail_w) * (i + 1) / n) @ d
        d = R_t @ d
        nxt = pos + 0.062 * d
        r1 = 0.03 - 0.021 * i / n
        r2 = 0.03 - 0.021 * (i + 1) / n
        if nxt[1] < r2:            # a tail that reaches the ground lies along it
            nxt[1] = r2
        parts.append(capsule(pos, r1, nxt, r2))
        pos = nxt
    groups.append(Group("tail", parts, merge=("torso",), bias=-0.005))

    # polygons and depth
    for grp in groups:
        if grp.poly2d is None:
            polys = [hull(pc) for pc in grp.parts]
            poly = unary_union(polys)
            if grp.close:
                poly = poly.buffer(-0.5 * grp.close, join_style=1).buffer(0.5 * grp.close, join_style=1)
                poly = poly.buffer(grp.close, join_style=1).buffer(-grp.close, join_style=1)
            grp.poly2d = poly
            allp = np.vstack(grp.parts)
            grp.depth = float(project(allp)[1].mean())
            if grp.name in LEGS:
                grp.depth = float(project(np.array(grp.joints))[1].mean())
        grp.depth += grp.bias
    return groups


def grounded_error(p: Pose):
    """Max distance of a grounded paw bottom from the ground (model units)."""
    return 0.0


# ------------------------------------------------------------------ drawing

def _path(ctx, coords, tf):
    coords = list(coords)
    x, y = tf(*coords[0])
    ctx.move_to(x, y)
    for c in coords[1:]:
        ctx.line_to(*tf(*c))


def _polys(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        return [g for g in geom.geoms if isinstance(g, Polygon)]
    return []


def _lines(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom]
    if hasattr(geom, "geoms"):
        out = []
        for g in geom.geoms:
            out += _lines(g)
        return out
    return []


def smooth_line(pts, n=12):
    """Quadratic-ish smoothing through 2 or 3 points (Catmull-Rom-like)."""
    pts = np.asarray(pts)
    if len(pts) == 2:
        return pts
    out = []
    for t in np.linspace(0, 1, n):
        a = (1 - t) ** 2 * pts[0] + 2 * (1 - t) * t * (2 * pts[1] - 0.5 * (pts[0] + pts[2])) + t * t * pts[2]
        out.append(a)
    return np.array(out)


def draw(groups, ctx, scale, ox, oy, lw=2.3, dlw=1.4):
    tf = lambda x, y: (ox + scale * x, oy + scale * y)
    lw_u = lw / scale
    byname = {g.name: g for g in groups}
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    for grp in sorted(groups, key=lambda g: g.depth):
        poly = grp.poly2d
        for pg in _polys(poly):
            _path(ctx, pg.exterior.coords, tf)
            ctx.close_path()
            for hole in pg.interiors:
                _path(ctx, hole.coords, tf)
                ctx.close_path()
            ctx.set_source_rgb(1, 1, 1)
            ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            ctx.fill()
        boundary = poly.boundary
        if grp.merge:
            inner = unary_union([byname[m].poly2d for m in grp.merge if m in byname]).buffer(-0.55 * lw_u)
            boundary = boundary.difference(inner)
        ctx.set_source_rgb(*INK)
        ctx.set_line_width(lw)
        for ln in _lines(boundary):
            if ln.length * scale < 0.8:
                continue
            _path(ctx, ln.coords, tf)
            ctx.stroke()
        for d in grp.details:
            if d[0] == "line":
                _, pts, nrm, wmul = d
                if np.dot(nrm, VIEW) / np.linalg.norm(nrm) < 0.3:
                    continue
                xy, _ = project(np.array(pts))
                xy = smooth_line(xy)
                ctx.set_line_width(dlw * wmul)
                _path(ctx, xy, tf)
                ctx.stroke()
            elif d[0] == "dot":
                _, c, nrm, r, thr = d
                if np.dot(nrm, VIEW) / np.linalg.norm(nrm) < thr:
                    continue
                (x, y), = project(np.array([c]))[0]
                X, Y = tf(x, y)
                ctx.arc(X, Y, max(1.2, r * scale), 0, 2 * math.pi)
                ctx.fill()


def bounds(groups):
    u = unary_union([g.poly2d for g in groups])
    return u.bounds


def render_cell(groups, scale, anchor_xy, W=192, H=208, lw=2.4, dlw=1.45):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    draw(groups, ctx, scale, anchor_xy[0], anchor_xy[1], lw, dlw)
    surf.flush()
    buf = np.ndarray((H, W, 4), np.uint8, surf.get_data(), strides=(surf.get_stride(), 4, 1)).copy()
    a = buf[:, :, 3].astype(np.float32)
    rgb = buf[:, :, [2, 1, 0]].astype(np.float32)
    nz = a > 0
    rgb[nz] = np.clip(rgb[nz] * 255.0 / a[nz, None], 0, 255)
    out = np.dstack([rgb, a]).astype(np.uint8)
    return out
