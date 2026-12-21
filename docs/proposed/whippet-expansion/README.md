# Whippet expansion pack (proposed)

Ten proposed expansion sheets for the line-drawn whippet, plus a GIF and a contact preview for each, and a manifest. The base sheet they build on is the bundled `Resources/Characters/whippet/atlas.png` (byte-identical to the pack's base sheet, so it is not duplicated here).

**Status: proposed.** The app does not load these yet. The validator only checks the base sheet, and it needs extending before any of these animations are enabled.

| Sheet | Grid | Frames |
| --- | --- | --- |
| `expansion/turning` | 8 × 2 | 16 |
| `expansion/circle-clockwise`, `expansion/circle-counterclockwise` | 8 × 2 | 16 each |
| `expansion/prance-right`, `expansion/prance-left` | 8 × 2 (8 + 4) | 12 each |
| `expansion/playbow-right`, `expansion/playbow-left` | 8 × 2 (8 + 4) | 12 each |
| `expansion/skid-right-to-left`, `expansion/skid-left-to-right` | 8 × 2 (8 + 4) | 12 each |
| `expansion/settle` | 8 × 1 | 8 |

Cells are 192 × 208, frames run at 120 ms, and every sheet shares one scale and a ground line at y = 198. `manifest.json` lists per-frame facing, paw-anchor measurements, file checks and every known discrepancy. `base-rows/` holds preview GIFs of the 11 base-sheet rows.

The frames are drawn in code from one 3D-rigged whippet (`src/`). To rebuild and re-check:

```sh
python3 src/build.py out && python3 src/verify.py out
```

Needs Python 3 with numpy, pillow, scipy, shapely and pycairo.
