"""Pose sequences for every animation in the pack."""
import math
from dataclasses import replace, fields

import numpy as np

from rig import Pose, LEGS, solve_body, girdles, stand_feet

TAU = 2 * math.pi


def lerp_pose(a: Pose, b: Pose, t: float) -> Pose:
    kw = {}
    for f in fields(Pose):
        va, vb = getattr(a, f.name), getattr(b, f.name)
        if f.name == "feet":
            kw["feet"] = {k: tuple((1 - t) * np.array(va[k]) + t * np.array(vb[k])) for k in LEGS}
        elif isinstance(va, bool):
            kw[f.name] = vb if t >= 0.5 else va
        elif f.name == "head_dir":
            kw[f.name] = vb if t >= 0.5 else va
        elif va is None or vb is None:
            ea = a.ear if va is None else va
            eb = b.ear if vb is None else vb
            kw[f.name] = None if (va is None and vb is None) else (1 - t) * ea + t * eb
        else:
            kw[f.name] = (1 - t) * va + t * vb
    return Pose(**kw)


# ------------------------------------------------------------------ idle / stand

def idle(i, n=6):
    t = i / n
    s = math.sin(TAU * t)
    return Pose(breathe=0.5 + 0.5 * s, h=0.975 - 0.006 * s, tail_w=7 * math.sin(TAU * t + 0.6),
                tail_a=-102 + 7 * math.sin(TAU * t + 0.6), tail_c=-7.5 + 1.5 * math.cos(TAU * t),
                hp=-14 + 4 * math.sin(TAU * t + 1.0), neck=58 + 2.5 * s,
                ear_n=0.35 if i == 3 else None, blink=(i == 4))


IDLE0 = idle(0)

# ------------------------------------------------------------------ gallop

FRONT_KEYS = [(0.00, 0.80, 0.00, 115), (0.11, 0.50, 0.00, 95), (0.22, 0.20, 0.00, 60),
              (0.32, 0.05, 0.16, 20), (0.45, 0.25, 0.34, 30), (0.62, 0.58, 0.40, 90),
              (0.80, 0.88, 0.24, 150), (0.92, 0.85, 0.08, 135)]
HIND_KEYS = [(0.00, 0.12, 0.00, 125), (0.11, -0.18, 0.00, 100), (0.22, -0.50, 0.00, 50),
             (0.34, -0.82, 0.18, 15), (0.45, -0.85, 0.30, 25), (0.60, -0.50, 0.42, 120),
             (0.75, -0.08, 0.34, 150), (0.90, 0.16, 0.12, 140)]
TOUCH = {"FF": 0.12, "FN": 0.20, "HF": 0.52, "HN": 0.60}
LAT = {"FN": 0.075, "FF": -0.075, "HN": 0.08, "HF": -0.08}


def _track(keys, u):
    u %= 1.0
    ks = keys + [(keys[0][0] + 1.0,) + keys[0][1:]]
    for (u0, *a), (u1, *b) in zip(ks[:-1], ks[1:]):
        if u0 <= u <= u1:
            w = (u - u0) / (u1 - u0)
            out = [(1 - w) * x + w * y for x, y in zip(a, b)]
            if a[1] == 0 and b[1] == 0:
                out[1] = 0.0
            return out
    raise ValueError(u)


def gallop(t, yaw=0.0, solve=True):
    feet = {}
    for leg in LEGS:
        keys = FRONT_KEYS if leg[0] == "F" else HIND_KEYS
        x, y, ang = _track(keys, t - TOUCH[leg])
        feet[leg] = (x, y, LAT[leg], ang)
    flex = 0.2 + 0.8 * math.cos(TAU * (t - 0.47))
    p = Pose(yaw=yaw, h=0.88, flex=flex, neck=40 + 4 * math.cos(TAU * (t - 0.1)),
             hp=-6 + 4 * math.sin(TAU * t), ear=0.0, tail_a=-150 + 8 * math.cos(TAU * t), tail_c=2.5,
             tail_w=4 * math.sin(TAU * t), pitch=3 * math.cos(TAU * (t - 0.05)), feet=feet)
    grounded = [l for l in LEGS if feet[l][1] <= 1e-6]
    if solve and grounded:
        p = solve_body(p, grounded, w_h=0.05, w_p=0.0002)
    elif not grounded:
        p = replace(p, h=0.91)
    return p


def run(i, yaw=0.0):
    return gallop(i / 8, yaw)


# ------------------------------------------------------------------ sit

def sit_pose(pitch=40.0, hip_y=0.21, yaw=0.0, **kw):
    p = Pose(yaw=yaw, pitch=pitch, flex=kw.pop("flex", 0.35), neck=kw.pop("neck", 62),
             hp=kw.pop("hp", -52), tail_a=kw.pop("tail_a", -202), tail_c=kw.pop("tail_c", 2.5), **kw)
    # find torso height so that the hip joints sit at hip_y
    lo, hi = 0.1, 1.5
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        hy = girdles(replace(p, h=mid))["HN"][1]
        lo, hi = (mid, hi) if hy < hip_y else (lo, mid)
    p = replace(p, h=mid)
    g = girdles(replace(p, yaw=0.0, x=0.0, z=0.0))
    feet = {
        "FN": (g["FN"][0] + 0.03, 0.0, 0.07, 95.0),
        "FF": (g["FF"][0] + 0.00, 0.0, -0.07, 95.0),
        "HN": (g["HN"][0] + 0.20, 0.0, 0.09, 178.0),
        "HF": (g["HF"][0] + 0.17, 0.0, -0.09, 178.0),
    }
    return replace(p, feet=feet)


SIT = sit_pose()


# ------------------------------------------------------------------ base rows

def wave(i):
    raise_ = [(0.66, 0.46, 0.11, 20), (0.70, 0.64, 0.14, 60), (0.66, 0.74, 0.19, 110), (0.76, 0.56, 0.08, 35)][i]
    p = sit_pose(yaw=30, hy=[18, 20, 22, 14][i], hr=[4, 10, 14, 2][i], ear=[0.3, 0.35, 0.45, 0.25][i], tail_w=[-14, 0, 14, 0][i],
                 hp=-48)
    gx = p.feet["FN"][0]
    return p.with_feet(FN=(gx + raise_[0] - 0.47 + 0.06, raise_[1], raise_[2], raise_[3]))


def jump(i):
    stand = IDLE0
    if i == 0:
        return solve_body(replace(stand, h=0.80, flex=0.75, pitch=-4, neck=50, hp=-22, tail_a=-120, ear=0.2))
    if i == 1:
        p = replace(stand, flex=-0.3, pitch=24, neck=52, hp=-10, ear=0.1, tail_a=-160, tail_c=2,
                    feet={"FN": (0.48, 0.42, 0.075, 30), "FF": (0.44, 0.38, -0.075, 30),
                          "HN": (-0.72, 0.0, 0.085, 45), "HF": (-0.68, 0.0, -0.085, 45)})
        return solve_body(p, ["HN", "HF"])
    if i == 2:
        return replace(stand, y=0.40, h=0.88, flex=0.7, pitch=2, neck=50, hp=-12, ear=0.5, tail_a=-150, tail_c=4,
                       feet={"FN": (0.36, 0.30, 0.075, 25), "FF": (0.33, 0.27, -0.075, 25),
                             "HN": (-0.22, 0.26, 0.085, 150), "HF": (-0.26, 0.22, -0.085, 150)})
    if i == 3:
        return replace(stand, y=0.24, h=0.90, flex=0.0, pitch=-14, neck=50, hp=-22, ear=0.8, tail_a=-135, tail_c=6,
                       feet={"FN": (0.62, -0.14, 0.075, 120), "FF": (0.56, -0.10, -0.075, 115),
                             "HN": (-0.60, 0.10, 0.085, 70), "HF": (-0.64, 0.14, -0.085, 70)})
    p = replace(stand, flex=0.45, pitch=-9, neck=50, hp=-20, ear=0.5, tail_a=-125,
                feet={"FN": (0.55, 0.0, 0.075, 105), "FF": (0.50, 0.0, -0.075, 105),
                      "HN": (-0.38, 0.10, 0.085, 120), "HF": (-0.42, 0.13, -0.085, 120)})
    return solve_body(p, ["FN", "FF"])


def disappointed(i):
    stand = IDLE0
    slump = sit_pose(neck=10, hp=-88, flex=0.7, ear=0.0, ear_n=0.0)
    seq = [
        replace(stand),
        replace(stand, hp=-24, neck=52, tail_a=-96),
        replace(stand, hp=-34, neck=44, tail_a=-84, tail_c=5, h=0.965),
        replace(stand, hp=-40, neck=36, tail_a=-76, tail_c=7, h=0.95, flex=0.5),
    ]
    if i < 4:
        return seq[i]
    w = {4: 0.33, 5: 0.66, 6: 1.0, 7: 1.0}[i]
    p = lerp_pose(replace(seq[3], tail_a=-100), slump, w)
    if i == 7:
        p = replace(p, hp=-94, neck=6, breathe=1.0, blink=True)
    return p


def waiting(i):
    return sit_pose(yaw=15, hy=[0, 10, 22, 32, 14, -18][i], tail_w=[-12, -4, 6, 12, 4, -6][i],
                    ear=[0.0, 0.15, 0.35, 0.15, 0.0, 0.0][i], blink=(i == 4), hp=-50 + [0, 2, 4, 2, 0, -2][i])


def working(i):
    p = sit_pose(yaw=10, hr=[0, 9, 17, 12, -5, -12][i], hp=-44 + [0, 4, 8, 11, -5, -2][i],
                 ear_n=[0.1, 0.4, 0.6, 0.4, 0.1, 0.0][i], ear_f=[0.1, 0.1, 0.2, 0.1, 0.3, 0.45][i],
                 tail_w=[0, 3, 6, 3, 0, -3][i])
    if i in (1, 2, 3):
        fx = p.feet["FN"][0]
        lift = [0, 0.05, 0.10, 0.07][i]
        p = p.with_feet(FN=(fx + 0.04, lift, 0.07, 95 - 300 * lift))
    return p


def reviewing(i):
    hy = [-12, -4, 6, 14, 6, -6][i]
    p = replace(IDLE0, neck=-22 + [0, -6, -2, 4, -3, 3][i], hp=-38 + [0, -5, 2, 4, -4, 1][i], hy=hy, flex=0.45,
                h=0.95, ear=0.15, tail_a=-150, tail_c=-6, tail_w=[-10, -2, 8, 12, 4, -6][i],
                blink=False)
    if i == 3:
        p = p.with_feet(FN=(0.55, 0.06, 0.075, 70))
    return p


def look(i):
    a = math.radians(22.5 * i)          # 0 = up, clockwise on screen
    d = (math.sin(a), math.cos(a), 0.55)      # screen right, up, toward the camera
    return sit_pose(yaw=90, neck=16 + 10 * math.cos(a), head_dir=d, ear=0.3)


# ------------------------------------------------------------------ expansion

def turning(i):
    return replace(IDLE0, yaw=22.5 * i)


def circle(i, clockwise=True, r=0.30, bank=14.0):
    """Gallop around a small circle centred on the cell anchor, seen from the fixed camera.
    Clockwise is defined looking down from above with the camera at the bottom of the map."""
    phi0 = math.pi / 2                       # start at the far side of the circle, heading right (CW)
    dphi = -TAU / 16 if clockwise else TAU / 16
    phi = phi0 + dphi * i
    # top-down map: (x, w) with w = away from camera = -z
    px, pw = r * math.cos(phi), r * math.sin(phi)
    s = -1 if clockwise else 1
    hx, hw = -s * math.sin(phi) * -1, s * math.cos(phi)
    hx, hw = (math.sin(phi), -math.cos(phi)) if clockwise else (-math.sin(phi), math.cos(phi))
    yaw = math.degrees(math.atan2(-hw, hx))
    p = gallop(((i % 8) / 8), yaw)
    # lean toward the centre: centre direction in the dog's local lateral axis (+z local)
    cz_world = np.array([-px, 0, pw])        # centre minus position, in (x, y, z) with z = -w
    lat = np.array([-math.sin(math.radians(yaw)), 0, math.cos(math.radians(yaw))])  # local +z in world
    roll = bank if np.dot(cz_world, lat) > 0 else -bank
    return replace(p, x=px, z=-pw, roll=roll)


def prance(i, yaw=0.0):
    st = replace(IDLE0, ear=0.2, tail_a=-128, tail_c=-4)
    F = lambda a, b, c, d: {"FN": a, "FF": b, "HN": c, "HF": d}
    if i == 0:
        p = st
    elif i == 1:
        p = solve_body(replace(st, h=0.89, flex=0.5, hp=-20, neck=54, ear=0.3))
    elif i == 2:
        p = solve_body(replace(st, h=0.80, flex=0.75, pitch=-3, neck=50, hp=-26, tail_a=-122, ear=0.3))
    elif i == 3:
        p = solve_body(replace(st, flex=-0.15, pitch=18, neck=56, hp=-10, ear=0.1, tail_a=-150,
                               feet=F((0.52, 0.30, 0.075, 35), (0.48, 0.26, -0.075, 35),
                                      (-0.64, 0.0, 0.085, 60), (-0.60, 0.0, -0.085, 60))), ["HN", "HF"])
    elif i == 4:
        p = replace(st, y=0.17, h=0.92, flex=0.1, pitch=12, neck=56, hp=-10, ear=0.15, tail_a=-150,
                    feet=F((0.44, 0.26, 0.075, 28), (0.41, 0.22, -0.075, 28),
                           (-0.62, 0.04, 0.085, 55), (-0.58, 0.06, -0.085, 55)))
    elif i == 5:
        p = replace(st, y=0.30, h=0.90, flex=0.55, pitch=4, neck=56, hp=-12, ear=0.5, tail_a=-140,
                    feet=F((0.40, 0.28, 0.075, 22), (0.37, 0.25, -0.075, 22),
                           (-0.28, 0.22, 0.085, 145), (-0.32, 0.19, -0.085, 145)))
    elif i == 6:
        p = replace(st, y=0.26, h=0.90, flex=0.5, pitch=-2, neck=55, hp=-14, ear=0.75, tail_a=-125, tail_c=-8,
                    feet=F((0.44, 0.22, 0.075, 40), (0.41, 0.20, -0.075, 40),
                           (-0.32, 0.18, 0.085, 140), (-0.36, 0.16, -0.085, 140)))
    elif i == 7:
        p = replace(st, y=0.12, h=0.93, flex=0.2, pitch=-6, neck=54, hp=-18, ear=0.8, tail_a=-118, tail_c=-8,
                    feet=F((0.52, -0.08, 0.075, 110), (0.48, -0.06, -0.075, 110),
                           (-0.44, 0.08, 0.085, 115), (-0.48, 0.10, -0.085, 115)))
    elif i == 8:
        p = solve_body(replace(st, flex=0.3, pitch=-5, neck=52, hp=-20, ear=0.6,
                               feet=F((0.50, 0.0, 0.075, 103), (0.46, 0.0, -0.075, 103),
                                      (-0.48, 0.06, 0.085, 108), (-0.46, 0.08, -0.085, 108))), ["FN", "FF"])
    elif i == 9:
        p = solve_body(replace(st, h=0.84, flex=0.6, neck=50, hp=-22, ear=0.45, tail_a=-120))
    elif i == 10:
        p = solve_body(replace(st, h=0.92, flex=0.4, neck=55, hp=-17, ear=0.3))
    else:
        p = solve_body(replace(st, h=0.96, ear=0.22, neck=57, hp=-15))
    return replace(p, yaw=yaw)


def bow_pose(depth=1.0, **kw):
    p = replace(IDLE0, pitch=-28 * depth, neck=72, hp=22 * depth - 10 * (1 - depth), ear=0.45,
                tail_a=-140 + 170 * depth * 0 + 150 * depth, tail_c=-4,
                feet={"FN": (0.47 + 0.33 * depth, 0.0, 0.075, 100 + 66 * depth),
                      "FF": (0.43 + 0.33 * depth, 0.0, -0.075, 100 + 62 * depth),
                      "HN": (-0.52, 0.0, 0.085, 100), "HF": (-0.48, 0.0, -0.085, 100)})
    p = replace(p, h=0.975 - 0.25 * depth, **kw)
    return solve_body(p, w_h=0.002, w_p=0.002)


def playbow(i, yaw=0.0):
    if i == 0:
        p = replace(IDLE0, ear=0.3, tail_a=-135, tail_c=-5, tail_w=10)
    elif i == 1:
        p = bow_pose(0.45, tail_w=-12)
    elif i == 2:
        p = bow_pose(1.0, tail_w=16, tail_a=158)
    elif i == 3:
        p = bow_pose(1.0, tail_w=-16, tail_a=128, hr=12, hy=10, ear=0.6)
    elif i == 4:
        p = bow_pose(1.05, tail_w=14, tail_a=150, hr=4, neck=66)
    elif i == 5:
        p = bow_pose(0.7, tail_w=-6)
        p = solve_body(p.with_feet(HN=(-0.38, 0.0, 0.085, 115), HF=(-0.34, 0.0, -0.085, 115)), w_h=0.002, w_p=0.002)
    elif i == 6:
        p = replace(IDLE0, flex=-0.35, pitch=16, neck=48, hp=-8, ear=0.1, tail_a=-160, tail_c=2,
                    feet={"FN": (0.62, 0.26, 0.075, 40), "FF": (0.56, 0.22, -0.075, 40),
                          "HN": (-0.66, 0.0, 0.085, 55), "HF": (-0.62, 0.0, -0.085, 55)})
        p = solve_body(p, ["HN", "HF"])
    elif i == 7:
        p = gallop(3 / 8)
    else:
        p = gallop((i - 4) / 8)
    return replace(p, yaw=yaw)


def skid(i, right_to_left=True):
    def Y(yaw):
        return yaw if right_to_left else 180.0 - yaw
    if i == 0:
        p = gallop(6 / 8)
    elif i == 1:
        p = gallop(7 / 8)
    elif i in (2, 3):
        d = 0 if i == 2 else 1
        p = replace(IDLE0, flex=0.6 + 0.1 * d, pitch=5 + 4 * d, neck=50, hp=-6, ear=0.35, tail_a=-150, tail_c=3,
                    feet={"FN": (0.80, 0.0, 0.075, 150), "FF": (0.74, 0.0, -0.075, 145),
                          "HN": (-0.04 + 0.04 * d, 0.0, 0.085, 140), "HF": (-0.10 + 0.04 * d, 0.0, -0.085, 140)})
        p = replace(p, h=0.80 - 0.04 * d)
        p = solve_body(p, w_h=0.01, w_p=0.002)
    elif 4 <= i <= 8:
        yaw = {4: 35, 5: 70, 6: 105, 7: 140, 8: 170}[i]
        crouch = replace(IDLE0, h=0.86, flex=0.6, neck=52, hp=-12, ear=0.35, tail_a=-135, tail_w=10,
                         hy=[30, 30, 25, 18, 5][i - 4])
        p = solve_body(replace(crouch, yaw=yaw))
        return replace(p, yaw=Y(yaw), hy=p.hy if right_to_left else -p.hy)
    elif i == 9:
        p = replace(IDLE0, flex=-0.3, pitch=14, neck=46, hp=-8, ear=0.05, tail_a=-160, tail_c=2,
                    feet={"FN": (0.60, 0.24, 0.075, 40), "FF": (0.55, 0.20, -0.075, 40),
                          "HN": (-0.64, 0.0, 0.085, 55), "HF": (-0.60, 0.0, -0.085, 55)})
        p = solve_body(p, ["HN", "HF"])
        return replace(p, yaw=Y(180))
    else:
        p = gallop((i - 10) / 8)
        return replace(p, yaw=Y(180))
    return replace(p, yaw=Y(0))


def settle(i):
    alert = replace(IDLE0, ear=0.85, tail_a=-150, tail_c=-6, neck=70, hp=-4, breathe=1.0, h=0.985, flex=0.15)
    w = [0.0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1.0][i]
    p = lerp_pose(alert, IDLE0, w)
    if i < 7:
        p = replace(p, breathe=(1.0 if i % 2 == 0 else 0.2) * (1 - w) + 0.5 * w,
                    tail_w=14 * (1 - w) * (1 if i % 2 == 0 else -1))
    return p if i < 7 else IDLE0
