# Whippet sprite pack source

Rebuild everything (needs Python 3 with numpy, pillow, scipy, shapely, pycairo):

    python3 build.py <out_dir> && python3 verify.py <out_dir>

- rig.py: the 3D whippet model and line renderer
- anims.py: every pose sequence
- build.py: sheets, GIFs, contact previews, manifest
- verify.py: re-opens every file and checks it against the prompt
