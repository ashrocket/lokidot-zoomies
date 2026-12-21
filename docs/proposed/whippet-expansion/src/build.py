"""Render the whippet base sheet, expansion sheets, GIFs, contact previews and manifest."""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rig import build as build_geo, render_cell, bounds, project, ELEV  # noqa: E402
from anims import *  # noqa: E402,F401

OUT = sys.argv[1] if len(sys.argv) > 1 else "out"
CW, CH = 192, 208
PAD = 6           # empty pixels kept around every pose
LW, DLW = 2.3, 1.4
FRAME_MS = 120

BASE_ROWS = [
    ("idle", "Idle", [idle(i) for i in range(6)], "right"),
    ("run_right", "Running right", [run(i, 0) for i in range(8)], "right"),
    ("run_left", "Running left", [run(i, 180) for i in range(8)], "left"),
    ("waving", "Waving", [wave(i) for i in range(4)], "right (three-quarter, turned 30 deg toward viewer)"),
    ("jumping", "Jumping", [jump(i) for i in range(5)], "right"),
    ("failed", "Failed/disappointed", [disappointed(i) for i in range(8)], "right"),
    ("waiting", "Waiting", [waiting(i) for i in range(6)], "right (turned 15 deg toward viewer)"),
    ("working", "Working/thinking", [working(i) for i in range(6)], "right (turned 10 deg toward viewer)"),
    ("reviewing", "Reviewing/inspecting", [reviewing(i) for i in range(6)], "right"),
    ("look_1_8", "Head-look directions 1-8", [look(i) for i in range(8)], "body faces viewer; head 0-157.5 deg clockwise from up"),
    ("look_9_16", "Head-look directions 9-16", [look(i) for i in range(8, 16)], "body faces viewer; head 180-337.5 deg clockwise from up"),
]

EXPANSION = [
    ("turning", "Full-body turning", [turning(i) for i in range(16)], (8, 2),
     "16 orientations, yaw 0 to 337.5 in 22.5 deg steps: right, toward viewer, left, away"),
    ("circle-clockwise", "Tight circle running, clockwise", [circle(i, True) for i in range(16)], (8, 2),
     "clockwise seen from above; heading changes 22.5 deg per frame"),
    ("circle-counterclockwise", "Tight circle running, counterclockwise", [circle(i, False) for i in range(16)], (8, 2),
     "counterclockwise seen from above; heading changes 22.5 deg per frame"),
    ("prance-right", "Prancing hops, right", [prance(i, 0) for i in range(12)], (8, 2), "right"),
    ("prance-left", "Prancing hops, left", [prance(i, 180) for i in range(12)], (8, 2), "left"),
    ("playbow-right", "Play bow into sprint, right", [playbow(i, 0) for i in range(12)], (8, 2), "right"),
    ("playbow-left", "Play bow into sprint, left", [playbow(i, 180) for i in range(12)], (8, 2), "left"),
    ("skid-right-to-left", "Quick skid and reverse, right to left", [skid(i, True) for i in range(12)], (8, 2),
     "right, turning through the front view, then left"),
    ("skid-left-to-right", "Quick skid and reverse, left to right", [skid(i, False) for i in range(12)], (8, 2),
     "left, turning through the front view, then right"),
    ("settle", "Settle after zoomies", [settle(i) for i in range(8)], (8, 1), "right"),
]


def all_frames():
    for _, _, fr, *_ in BASE_ROWS:
        yield from fr
    for _, _, fr, *_ in EXPANSION:
        yield from fr


def global_fit():
    """One shared scale and paw baseline for every frame in the pack."""
    xmax = ymin = ymax = 0.0
    for p in all_frames():
        b = bounds(build_geo(p))
        xmax = max(xmax, abs(b[0]), abs(b[2]))
        ymin = min(ymin, b[1])
        ymax = max(ymax, b[3])
    edge = PAD + LW / 2 + 0.5
    s = min((CW / 2 - edge) / xmax, (CH - 2 * edge) / (ymax - ymin))
    s = math.floor(s * 10) / 10
    base_y = round(CH - edge - s * ymax)
    return s, base_y, (xmax, ymin, ymax)


def render(p, s, base_y):
    return render_cell(build_geo(p), s, (CW / 2, base_y), CW, CH, LW, DLW)


def sheet(frames, cols, rows, s, base_y, row_counts=None):
    img = np.zeros((rows * CH, cols * CW, 4), np.uint8)
    cells = []
    k = 0
    row_counts = row_counts or [min(cols, len(frames) - r * cols) for r in range(rows)]
    for r, n in enumerate(row_counts):
        for c in range(n):
            cell = render(frames[k], s, base_y)
            img[r * CH:(r + 1) * CH, c * CW:(c + 1) * CW] = cell
            cells.append((r, c, cell))
            k += 1
    return img, cells


def contact(img, cols, rows):
    """Preview: the sheet over alternating light cell backgrounds, no text and no lines."""
    bg = np.zeros_like(img)
    for r in range(rows):
        for c in range(cols):
            shade = (247, 247, 247) if (r + c) % 2 == 0 else (229, 237, 247)
            bg[r * CH:(r + 1) * CH, c * CW:(c + 1) * CW, :3] = shade
            bg[r * CH:(r + 1) * CH, c * CW:(c + 1) * CW, 3] = 255
    out = Image.fromarray(bg, "RGBA")
    out.alpha_composite(Image.fromarray(img, "RGBA"))
    return out.convert("RGB")


def gif(cells, path):
    frames = []
    for _, _, cell in cells:
        im = Image.new("RGBA", (CW, CH), (255, 255, 255, 255))
        im.alpha_composite(Image.fromarray(cell, "RGBA"))
        frames.append(im.convert("RGB").quantize(colors=32, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=FRAME_MS, loop=0, disposal=2, optimize=False)


# ------------------------------------------------------------------ measurement

def measure_cell(cell, base_y):
    a = cell[:, :, 3]
    ys, xs = np.nonzero(a > 0)
    if len(ys) == 0:
        return None
    m = {
        "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
        "touches_cell_edge": bool(xs.min() == 0 or ys.min() == 0 or xs.max() == CW - 1 or ys.max() == CH - 1),
        "min_margin_px": int(min(xs.min(), ys.min(), CW - 1 - xs.max(), CH - 1 - ys.max())),
        "lowest_opaque_y": int(ys.max()),
    }
    return m


def nose_facing(p):
    """Screen direction of the muzzle from the rig: 'right', 'left', 'toward viewer' or 'away'."""
    g = {gr.name: gr for gr in build_geo(p)}
    head = g["head"].poly2d.centroid
    yaw = p.yaw % 360
    return yaw


def pixel_facing(cell, p, s, base_y):
    """Where the nose lands in the delivered cell relative to the pose's opaque bounding box.
    The nose point comes from the rig, projected into the cell; it counts only if that pixel is inked."""
    g = {gr.name: gr for gr in build_geo(p)}
    nose = g["head"].details[0][1]
    (x, y), = project(np.array([nose]))[0]
    px, py = int(round(CW / 2 + s * x)), int(round(base_y + s * y))
    a = cell[:, :, 3]
    ys, xs = np.nonzero(a > 40)
    win = cell[max(0, py - 1):py + 2, max(0, px - 1):px + 2]
    inked = bool(((win[:, :, 3] > 150) & (win[:, :, :3].max(2) < 100)).any())
    if not inked:
        return "nose hidden"
    cx = 0.5 * (xs.min() + xs.max())
    d = px - cx
    if abs(d) < 0.12 * (xs.max() - xs.min()):
        return "centre"
    return "right" if d > 0 else "left"


def yaw_word(yaw):
    y = yaw % 360
    if y < 22.5 or y >= 337.5:
        return "right"
    if y < 67.5:
        return "right, three-quarter toward viewer"
    if y < 112.5:
        return "toward viewer"
    if y < 157.5:
        return "left, three-quarter toward viewer"
    if y < 202.5:
        return "left"
    if y < 247.5:
        return "left, three-quarter away"
    if y < 292.5:
        return "away from viewer"
    return "right, three-quarter away"


def grounded(p):
    return any(p.feet[l][1] <= 1e-6 for l in p.feet) and abs(p.y) < 1e-6


def duplicate_check(cells):
    arrs = [c[2].astype(np.int16) for c in cells]
    worst = None
    for i in range(len(arrs)):
        for j in range(i + 1, len(arrs)):
            d = float(np.abs(arrs[i] - arrs[j]).mean())
            if worst is None or d < worst[0]:
                worst = (d, i, j)
    return worst


def describe(frames, cells, base_y, expected_facing, s):
    per = []
    issues = []
    lows = []
    for k, (p, (r, c, cell)) in enumerate(zip(frames, cells)):
        m = measure_cell(cell, base_y)
        if m is None:
            issues.append(f"frame {k} is empty")
            continue
        pf = pixel_facing(cell, p, s, base_y)
        entry = {"frame": k, "row": r, "col": c, "yaw_deg": round(p.yaw % 360, 1),
                 "facing": yaw_word(p.yaw), "nose_side_in_pixels": pf,
                 "grounded": grounded(p), "lowest_opaque_y": m["lowest_opaque_y"],
                 "min_margin_px": m["min_margin_px"]}
        per.append(entry)
        if m["touches_cell_edge"]:
            issues.append(f"frame {k} touches the cell edge")
        if entry["grounded"]:
            lows.append(m["lowest_opaque_y"])
        word = yaw_word(p.yaw)
        if word in ("right", "left") and pf in ("right", "left") and pf != word:
            issues.append(f"frame {k}: rig says {word} but head pixels sit on the {pf}")
    return per, issues, lows


def main():
    os.makedirs(OUT, exist_ok=True)
    s, base_y, ext = global_fit()
    print("scale px/unit", s, "baseline", base_y, "extent", ext)
    manifest = {
        "format": "PROPOSED",
        "status": "Proposed new format. Not validated by the existing validator (base-sheet only) and not approved or enabled in any app.",
        "character": "Whippet, from the line-drawn reference: clean dark linework on transparent background, no shading.",
        "method": ("Frames are drawn procedurally from one 3D-rigged whippet model (Python, pycairo, shapely) and rendered "
                   "straight into 192x208 cells: one shared scale, one camera (10 deg above horizontal, orthographic), "
                   "one paw baseline. No image generator was used, so every turn and facing is a real 3D rotation of the same model."),
        "render": {"scale_px_per_withers_height": s, "camera_elevation_deg": 10, "outline_px": LW, "detail_line_px": DLW,
                   "cell_padding_px": PAD, "ink_rgb": [18, 18, 18], "body_fill": "opaque white inside the outline"},
        "timing": {"frame_ms": FRAME_MS, "fps": round(1000 / FRAME_MS, 2), "loop": True},
        "paw_ground_anchor": {
            "value": base_y, "unit": "px", "axis": "cell-local Y, from the top of the cell",
            "measured_as": ("The rig's ground plane projected at the dog's root (centre of the torso) for every frame. "
                            "Paws of the near-side legs sit up to about 2 px below this line and far-side paws up to about 2 px "
                            "above it because the camera looks down 10 deg; the outline adds about 1 px. Per-frame lowest opaque "
                            "pixels are listed for each animation."),
            "anchor_x": CW // 2,
        },
        "sheets": [],
        "discrepancies": [],
    }

    # ---- base sheet
    base = np.zeros((11 * CH, 8 * CW, 4), np.uint8)
    base_entry = {"sheet": "whippet-base-sheet-1536x2288.png", "width": 1536, "height": 2288, "mode": "RGBA",
                  "columns": 8, "rows": 11, "cell": [CW, CH], "animations": []}
    os.makedirs(os.path.join(OUT, "base-rows"), exist_ok=True)
    for r, (key, title, frames, facing) in enumerate(BASE_ROWS):
        cells = []
        for c, p in enumerate(frames):
            cell = render(p, s, base_y)
            base[r * CH:(r + 1) * CH, c * CW:(c + 1) * CW] = cell
            cells.append((r, c, cell))
        per, issues, lows = describe(frames, cells, base_y, facing, s)
        dup = duplicate_check(cells)
        gif(cells, os.path.join(OUT, "base-rows", f"{r + 1:02d}-{key}.gif"))
        base_entry["animations"].append({
            "row": r + 1, "name": title, "key": key, "frame_count": len(frames), "facing": facing,
            "frame_ms": FRAME_MS, "loop": True,
            "paw_ground_anchor": {"value": base_y, "unit": "px", "grounded_frames_lowest_opaque_y": lows},
            "most_similar_frame_pair": {"frames": [dup[1], dup[2]], "mean_abs_rgba_diff": round(dup[0], 2)} if dup else None,
            "frames": per, "issues": issues})
        manifest["discrepancies"] += [f"base row {r + 1} ({title}): {x}" for x in issues]
    Image.fromarray(base, "RGBA").save(os.path.join(OUT, base_entry["sheet"]))
    contact(base, 8, 11).save(os.path.join(OUT, "whippet-base-sheet-contact.png"))
    manifest["sheets"].append(base_entry)

    # ---- expansion sheets
    for key, title, frames, (cols, rows), facing in EXPANSION:
        d = os.path.join(OUT, "expansion", key)
        os.makedirs(d, exist_ok=True)
        img, cells = sheet(frames, cols, rows, s, base_y)
        fn = f"{key}.png"
        Image.fromarray(img, "RGBA").save(os.path.join(d, fn))
        contact(img, cols, rows).save(os.path.join(d, f"{key}-contact.png"))
        gif(cells, os.path.join(d, f"{key}.gif"))
        per, issues, lows = describe(frames, cells, base_y, facing, s)
        dup = duplicate_check(cells)
        row_counts = [sum(1 for e in per if e["row"] == r) for r in range(rows)]
        entry = {"name": title, "key": key, "sheet": f"expansion/{key}/{fn}", "gif": f"expansion/{key}/{key}.gif",
                 "contact": f"expansion/{key}/{key}-contact.png", "width": cols * CW, "height": rows * CH, "mode": "RGBA",
                 "columns": cols, "rows": rows, "cell": [CW, CH], "frames_per_row": row_counts,
                 "frame_count": len(frames), "facing": facing, "frame_ms": FRAME_MS, "fps": round(1000 / FRAME_MS, 2),
                 "loop": True,
                 "paw_ground_anchor": {"value": base_y, "unit": "px", "grounded_frames_lowest_opaque_y": lows},
                 "most_similar_frame_pair": {"frames": [dup[1], dup[2]], "mean_abs_rgba_diff": round(dup[0], 2)},
                 "frames": per, "issues": issues}
        manifest["sheets"].append(entry)
        manifest["discrepancies"] += [f"{key}: {x}" for x in issues]
    manifest["discrepancies"] += [
        "Style: frames are code-drawn linework of a rigged whippet in the reference's style (dark outline, no shading, "
        "deep chest, tucked waist, folded rose ears, long curved tail). The reference's hand-drawn muscle lines and ear detail "
        "are simplified to an outline plus a few interior lines so they stay legible at 192x208.",
        "No image generator was used: none available here could take the reference image as input.",
        "Left-facing prancing and play bow are rendered from the same 3D rig turned 180 deg, not pixel-mirrored copies; "
        "the base row 3 run-left is rendered the same way.",
        "Play bow frames 7-11 reuse the run-right cycle poses 3-7 by design, so the clip hands off into run frame 0. "
        "Skid frames 0-1 are run poses 6-7 and frames 10-11 are opposite-direction run poses 0-1, for the same reason.",
        "Settle frame 7 is identical to base idle frame 0 by design (the spec asks it to end on the base idle pose).",
        "Prancing frames 0 and 11 are both near-standing so the hop loops; they differ only slightly.",
        "Subtle loops (idle, waiting, working, settle) move only the head, ears, tail and breathing, so their frames differ "
        "by small amounts; see most_similar_frame_pair for each.",
        "Paw anchor: every grounded frame's lowest opaque pixel is y=199 (ground line 198 plus outline) except circle "
        "running (197-200, from banking into the turn) and the deepest play bow frames (200, forearms resting on the ground).",
        "Head-look rows: the dog sits facing the viewer and the 16 directions are screen directions, 0 deg = up, clockwise "
        "in 22.5 deg steps.",
        "Circle running: clockwise and counterclockwise are defined looking down from above. The camera is level, so the "
        "circle shows as the dog swinging left and right around the cell centre while it turns through every heading.",
        "Expansion GIFs and the extra base-row GIFs are composited on white because GIF cannot store soft transparency; the "
        "PNG sheets are transparent.",
        "Base-row GIFs in base-rows/ are extra previews beyond the 10 GIFs the prompt asks for.",
    ]
    with open(os.path.join(OUT, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    print("issues:", len(manifest["discrepancies"]))
    for x in manifest["discrepancies"]:
        print(" -", x)


if __name__ == "__main__":
    main()
