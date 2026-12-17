# Deny Everything: The Cat on the Keyboard

A single-frame picture-book scene drawn entirely with the Python standard
library: a big orange tabby caught sitting on a keyboard, one paw raised
toward the viewer in a "not me" gesture, the other paw planted on the keys
next to a squashed red ENTER key, while the monitor behind it shows the
keyboard-mash (`ASDFGHJKL;` …) it has just sent to everyone. A popped-off
keycap and sweat drops complete the caught-in-the-act moment.

## How it works

`main.py` rasterises the scene from vector primitives (ellipses, polygons,
rounded rectangles, thick strokes, arcs) plus a small hand-defined 5×7
bitmap font for the on-screen gibberish and key labels. It renders at 2×
supersampling and box-downsamples for anti-aliasing, then writes the PNG
by hand using `zlib` and `struct` — no third-party packages (no PIL/numpy)
are needed.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1024×1024, well under 1 MiB) to `/output/`, or to
`$MAKEFUN_OUTPUT_DIR` when that environment variable is set. The output
directory is created if missing, the file mode is `0644`, and repeated
runs produce byte-identical output. Runtime is about a second.
