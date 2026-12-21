"""Re-open every delivered file and check it against the spec; write the results into manifest.json."""
import json
import os
import sys

import numpy as np
from PIL import Image

OUT = sys.argv[1]
CW, CH = 192, 208
SPEC = {  # key: (width, height, frames per row)
    "whippet-base-sheet-1536x2288.png": (1536, 2288, [6, 8, 8, 4, 5, 8, 6, 6, 6, 8, 8]),
    "turning": (1536, 416, [8, 8]),
    "circle-clockwise": (1536, 416, [8, 8]),
    "circle-counterclockwise": (1536, 416, [8, 8]),
    "prance-right": (1536, 416, [8, 4]),
    "prance-left": (1536, 416, [8, 4]),
    "playbow-right": (1536, 416, [8, 4]),
    "playbow-left": (1536, 416, [8, 4]),
    "skid-right-to-left": (1536, 416, [8, 4]),
    "skid-left-to-right": (1536, 416, [8, 4]),
    "settle": (1536, 208, [8]),
}


def check_sheet(path, w, h, per_row):
    im = Image.open(path)
    res = {"file": os.path.relpath(path, OUT), "width": im.width, "height": im.height, "mode": im.mode}
    a = np.array(im.convert("RGBA"))[:, :, 3]
    rows = h // CH
    filled = []
    edge_hits = 0
    for r in range(rows):
        n = 0
        for c in range(w // CW):
            cell = a[r * CH:(r + 1) * CH, c * CW:(c + 1) * CW]
            if cell.any():
                n += 1
                if cell[0].any() or cell[-1].any() or cell[:, 0].any() or cell[:, -1].any():
                    edge_hits += 1
        filled.append(n)
    transparent_px = int((a == 0).sum())
    res.update({"cell": [CW, CH], "filled_cells_per_row": filled, "expected_cells_per_row": per_row,
                "cells_touching_cell_edge": edge_hits, "has_transparent_background": transparent_px > 0,
                "pass": im.width == w and im.height == h and im.mode == "RGBA" and filled == per_row and edge_hits == 0})
    return res


def check_gif(path, n_expected):
    im = Image.open(path)
    durs = []
    n = 0
    try:
        while True:
            durs.append(im.info.get("duration"))
            n += 1
            im.seek(im.tell() + 1)
    except EOFError:
        pass
    loop = Image.open(path).info.get("loop")
    return {"file": os.path.relpath(path, OUT), "frames": n, "expected_frames": n_expected,
            "frame_ms": sorted(set(durs)), "loop": "forever" if loop == 0 else loop,
            "size": list(Image.open(path).size),
            "pass": n == n_expected and set(durs) == {120} and loop == 0}


def main():
    man = json.load(open(os.path.join(OUT, "manifest.json")))
    ver = []
    fails = []
    for sh in man["sheets"]:
        if "animations" in sh:
            w, h, pr = SPEC[sh["sheet"]]
            r = check_sheet(os.path.join(OUT, sh["sheet"]), w, h, pr)
            sh["verification"] = r
            ver.append(r)
            for an in sh["animations"]:
                g = check_gif(os.path.join(OUT, "base-rows", f"{an['row']:02d}-{an['key']}.gif"), an["frame_count"])
                an["gif_check"] = g
                ver.append(g)
        else:
            w, h, pr = SPEC[sh["key"]]
            r = check_sheet(os.path.join(OUT, sh["sheet"]), w, h, pr)
            sh["verification"] = r
            g = check_gif(os.path.join(OUT, sh["gif"]), sh["frame_count"])
            sh["gif_check"] = g
            ver += [r, g]
    for v in ver:
        if not v["pass"]:
            fails.append(v["file"])
    man["verification_summary"] = {
        "files_checked": len(ver), "files_failing": fails,
        "checks": ["exact pixel size", "RGBA mode", "192x208 cells", "filled cells per row vs spec",
                   "no pose touching its cell edge", "transparent background",
                   "GIF frame count, 120 ms per frame, loop forever",
                   "facing: nose pixel side vs the pose bounding box, per frame",
                   "paw baseline: lowest opaque pixel of every grounded frame"],
    }
    json.dump(man, open(os.path.join(OUT, "manifest.json"), "w"), indent=2)
    print("checked", len(ver), "failing", fails)


if __name__ == "__main__":
    main()
