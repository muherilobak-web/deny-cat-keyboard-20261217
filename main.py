#!/usr/bin/env python3
"""Deny Everything: The Cat on the Keyboard.

Draws a single 1024x1024 picture-book style scene with nothing but the
Python standard library: a big orange tabby caught on a keyboard, one paw
raised in denial, the other planted on the keys, and a glowing monitor
behind it showing the keyboard-mash it just sent to everyone.

The scene is rasterised from vector primitives (ellipses, polygons,
rounded rectangles, thick strokes and a small hand-defined bitmap font)
at 2x supersampling, then box-downsampled for anti-aliasing and written
as a PNG by hand (zlib + struct). Output is fully deterministic.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
NAVY = (24, 34, 64)
NAVY2 = (34, 48, 88)
GLOW = (86, 178, 220)
FRAME = (22, 26, 38)
SCREEN = (224, 246, 252)
SCREEN2 = (190, 230, 246)
INK = (26, 30, 48)
ORANGE = (244, 146, 44)
ORANGE_D = (206, 102, 24)
ORANGE_L = (255, 184, 92)
CREAM = (255, 238, 210)
PINK = (250, 128, 150)
PINK_D = (226, 84, 112)
WHITE = (255, 255, 255)
BLACK = (20, 18, 24)
RED = (228, 48, 58)
RED_D = (176, 28, 40)
KEY = (238, 240, 246)
KEY_D = (198, 204, 218)
BOARD = (42, 48, 72)
BOARD_D = (28, 32, 52)
YELLOW = (255, 204, 64)
BLUE_DROP = (110, 200, 250)

# ------------------------------------------------------------- bitmap font
# 5x7 glyphs, only the characters the scene needs.
FONT = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    ";": ("00000", "00110", "00110", "00000", "00110", "00110", "01000"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "?": ("01110", "10001", "00001", "00010", "00100", "00000", "00100"),
    " ": ("00000",) * 7,
}


class Canvas:
    """Flat RGB bytearray with span-fill primitive rasterisers.

    All public coordinates are in final-image (1024) space; they are
    scaled by SS internally.
    """

    def __init__(self, color):
        self.px = bytearray(bytes(color) * (W * H))

    # -- low level ------------------------------------------------------
    def _span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        start = (y * W + x0) * 3
        self.px[start:start + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, color):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self._span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(y0, y1 + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._span(yy, int(cx - dx), int(cx + dx), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, points, color):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            nodes = []
            for i in range(n):
                x1, y1e = pts[i]
                x2, y2e = pts[(i + 1) % n]
                if y1e == y2e:
                    continue
                if (y1e <= yy < y2e) or (y2e <= yy < y1e):
                    nodes.append(x1 + (yy - y1e) * (x2 - x1) / (y2e - y1e))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(nodes[i]), int(nodes[i + 1]), color)

    def rounded_rect(self, x, y, w, h, r, color):
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    def line(self, x1, y1, x2, y2, width, color):
        """Thick stroke: stamp circles along the segment."""
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(1.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2.0, color)

    def polyline(self, points, width, color):
        for i in range(len(points) - 1):
            self.line(points[i][0], points[i][1],
                      points[i + 1][0], points[i + 1][1], width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 6))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.line(prev[0], prev[1], p[0], p[1], width, color)
            prev = p

    def text(self, x, y, s, scale, color):
        """Bitmap text; scale = pixels per font cell (final-image space)."""
        cx = x
        for ch in s.upper():
            glyph = FONT.get(ch, FONT[" "])
            for row_i, row in enumerate(glyph):
                for col_i, bit in enumerate(row):
                    if bit == "1":
                        self.rect(cx + col_i * scale, y + row_i * scale,
                                  scale, scale, color)
            cx += 6 * scale
        return cx - x

    def text_width(self, s, scale):
        return len(s) * 6 * scale - scale

    def text_centered(self, cx, y, s, scale, color):
        self.text(cx - self.text_width(s, scale) / 2.0, y, s, scale, color)


# ------------------------------------------------------------------- scene
def draw_background(c):
    c.rect(0, 0, SIZE, SIZE, NAVY)
    # soft radial-ish glow behind the monitor / cat (concentric ellipses)
    for r, col in ((620, NAVY2), (500, (42, 60, 104)), (390, (52, 74, 120))):
        c.ellipse(560, 420, r, r * 0.82, col)
    # floor band
    c.rect(0, 880, SIZE, 144, (16, 22, 44))
    # a few big soft stars / dust dots so the wall is not dead flat
    for x, y, r in ((70, 90, 7), (150, 180, 5), (60, 320, 5),
                    (940, 560, 6), (880, 640, 5), (120, 60, 5)):
        c.circle(x, y, r, (120, 150, 205))


def draw_monitor(c):
    # glow halo
    c.rounded_rect(528, 44, 472, 452, 36, GLOW)
    # frame + screen
    c.rounded_rect(548, 60, 436, 420, 28, FRAME)
    c.rounded_rect(572, 84, 388, 344, 16, SCREEN)
    c.rect(572, 84, 388, 56, SCREEN2)
    # window dots
    for i, col in enumerate((RED, YELLOW, (80, 200, 120))):
        c.circle(606 + i * 40, 112, 13, col)
    # gibberish keyboard-mash, big and legible
    c.text(616, 158, "ASDFGHJKL;", 5.6, INK)
    c.text(616, 218, "SDFGHJKL;A", 5.6, INK)
    c.text(616, 278, "JJJJ ASDF!", 5.6, INK)
    # the twist: it already went out to everybody
    c.rounded_rect(584, 356, 364, 58, 14, RED)
    c.text_centered(792, 368, "SENT TO ALL!", 4.4, WHITE)
    # stand (mostly hidden behind cat / keyboard)
    c.rect(736, 480, 60, 90, FRAME)
    c.rounded_rect(676, 562, 180, 26, 12, FRAME)


def draw_keyboard(c):
    # board as a shallow trapezoid for a hint of perspective
    c.polygon([(36, 796), (988, 796), (1016, 1010), (8, 1010)], BOARD_D)
    c.polygon([(52, 782), (972, 782), (996, 994), (28, 994)], BOARD)
    rows = [
        ("ASDFGHJKL;", 800, 56),
        ("SDFGHJKL;A", 868, 60),
        ("ASDFGHJKL;", 940, 60),
    ]
    for letters, y, kh in rows:
        n = len(letters)
        kw = 84
        gap = 8
        total = n * kw + (n - 1) * gap
        x = (SIZE - total) / 2.0
        for ch in letters:
            # key shadow then cap
            c.rounded_rect(x, y + 6, kw, kh, 12, KEY_D)
            c.rounded_rect(x, y, kw, kh, 12, KEY)
            c.text_centered(x + kw / 2.0, y + kh / 2.0 - 14, ch, 4.0, INK)
            x += kw + gap


def draw_enter_key(c):
    """Wide red ENTER key, visibly pressed down under the planted paw."""
    # socket / shadow showing it is depressed
    c.rounded_rect(768, 872, 198, 66, 14, RED_D)
    c.rounded_rect(768, 880, 198, 60, 14, RED)
    # legend nudged right so the paw pressing the key's left edge
    # never covers any letter
    c.text_centered(884, 894, "ENTER", 4.4, WHITE)


def draw_cat_body(c):
    # chest / body behind the keyboard (kept above the board's bottom
    # edge so no orange sliver peeks out underneath it)
    c.ellipse(400, 796, 300, 196, ORANGE)
    c.ellipse(400, 826, 190, 138, CREAM)


def draw_cat_head(c):
    cx, cy = 362, 466
    # ears
    c.polygon([(128, 344), (172, 112), (322, 240)], ORANGE)
    c.polygon([(596, 344), (552, 112), (402, 240)], ORANGE)
    c.polygon([(174, 314), (198, 172), (288, 252)], PINK)
    c.polygon([(550, 314), (526, 172), (436, 252)], PINK)
    # head
    c.ellipse(cx, cy, 278, 252, ORANGE)
    # cheek fluff tufts
    for sx in (-1, 1):
        c.polygon([(cx + sx * 250, cy + 40), (cx + sx * 330, cy + 96),
                   (cx + sx * 238, cy + 130)], ORANGE)
    # forehead tabby stripes
    for dx, tilt in ((-110, -26), (-38, -8), (38, 8), (110, 26)):
        c.line(cx + dx, cy - 238, cx + dx + tilt, cy - 150, 26, ORANGE_D)
    # side stripes
    for sx in (-1, 1):
        c.line(cx + sx * 252, cy - 30, cx + sx * 196, cy - 6, 20, ORANGE_D)
        c.line(cx + sx * 258, cy + 46, cx + sx * 202, cy + 58, 20, ORANGE_D)
    # cream muzzle
    c.ellipse(cx, cy + 138, 168, 112, CREAM)
    # raised innocent brows
    c.arc(cx - 118, cy - 96, 74, 44, math.pi * 1.08, math.pi * 1.92, 17, ORANGE_D)
    c.arc(cx + 118, cy - 96, 74, 44, math.pi * 1.08, math.pi * 1.92, 17, ORANGE_D)
    # big round eyes staring at the viewer
    for sx in (-1, 1):
        ex = cx + sx * 118
        c.ellipse(ex, cy - 18, 72, 84, WHITE)
        # pupils drift a touch toward the monitor: guilty, but denying it
        c.ellipse(ex + 9, cy - 8, 44, 56, (74, 150, 90))  # iris
        c.ellipse(ex + 11, cy - 6, 26, 42, BLACK)         # pupil
        c.circle(ex - 6, cy - 34, 13, WHITE)              # highlights
        c.circle(ex + 24, cy + 14, 7, WHITE)
    # nose
    c.polygon([(cx - 30, cy + 84), (cx + 30, cy + 84), (cx, cy + 118)], PINK_D)
    # small round "o" mouth of denial
    c.ellipse(cx, cy + 162, 30, 36, (120, 44, 52))
    c.ellipse(cx, cy + 176, 18, 16, PINK)
    # whiskers
    for sx in (-1, 1):
        for dy, tilt in ((-6, -34), (26, 0), (58, 34)):
            c.line(cx + sx * 96, cy + 108 + dy,
                   cx + sx * 300, cy + 108 + dy + tilt, 7, WHITE)


def draw_raised_paw(c):
    """Left paw held up toward the viewer: the universal 'not me' stop."""
    # arm coming from the body
    c.line(226, 812, 144, 678, 100, ORANGE)
    # paw pad facing viewer
    c.ellipse(138, 626, 94, 106, ORANGE)
    c.ellipse(138, 652, 52, 44, PINK)                     # main pad
    for dx, dy in ((-58, -58), (-20, -78), (20, -78), (58, -58)):
        c.ellipse(138 + dx, 626 + dy, 19, 26, PINK)      # toe beans
    # denial motion arcs beside the paw
    for r in (128, 164):
        c.arc(138, 626, r, r, math.pi * 0.72, math.pi * 1.28, 13, YELLOW)


def draw_planted_paw(c):
    """Right paw planted squarely on the keys, squashing ENTER.

    The paw sits a little further right and lower than the arm's natural
    landing spot, so its outer toes overlap the left edge of the red
    ENTER key and the key reads as pressed by the paw itself, while the
    ENTER legend (nudged right in draw_enter_key) stays fully visible.
    """
    px, py = 694, 892          # paw centre, shifted onto ENTER's edge
    # forearm reaching down to the keyboard, ending under the paw
    c.line(536, 706, px - 22, py - 34, 116, ORANGE)
    for t in (0.25, 0.5, 0.75):                            # arm stripes
        x = 536 + (px - 22 - 536) * t
        y = 706 + (py - 34 - 706) * t
        c.line(x - 34, y - 26, x + 34, y + 26, 18, ORANGE_D)
    # paw blob over the keys
    c.ellipse(px, py, 122, 82, ORANGE)
    c.ellipse(px, py - 20, 98, 60, ORANGE_L)
    for dx in (-78, -27, 27, 78):                          # toe bumps
        c.circle(px + dx, py + 50, 34, ORANGE)
    # toe separations + little claws gripping the keys
    for dx in (-64, -22, 22, 64):
        c.line(px + dx, py + 16, px + dx, py + 60, 9, ORANGE_D)
        c.polygon([(px + dx - 9, py + 70), (px + dx + 9, py + 70),
                   (px + dx, py + 92)], WHITE)


def draw_extras(c):
    # sweat drops of the caught culprit
    for x, y, s in ((84, 238, 1.0), (58, 404, 0.7)):
        c.polygon([(x, y - 34 * s), (x - 20 * s, y + 16 * s),
                   (x + 20 * s, y + 16 * s)], BLUE_DROP)
        c.circle(x, y + 16 * s, 20 * s, BLUE_DROP)
        c.circle(x - 7 * s, y + 8 * s, 6 * s, WHITE)
    # one keycap popped clean off, flying: dark outline, bevelled face,
    # and the little cross stem underneath so it reads as a key, not paper
    c.polygon([(854, 532), (966, 510), (982, 612), (870, 634)], BOARD_D)
    c.polygon([(862, 536), (962, 516), (976, 608), (876, 628)], KEY)
    c.polygon([(880, 550), (946, 536), (956, 596), (890, 610)], (250, 251, 253))
    c.text_centered(919, 548, "!", 6.4, RED)
    c.line(902, 630, 936, 624, 10, KEY_D)
    c.line(919, 618, 919, 640, 10, KEY_D)
    for dx, dy in ((-70, 30), (-86, 74), (-58, 112)):
        c.line(918 + dx, 578 + dy, 918 + dx + 34, 578 + dy - 18, 9, YELLOW)


def render():
    c = Canvas(NAVY)
    draw_background(c)
    draw_monitor(c)
    draw_cat_body(c)
    draw_cat_head(c)
    draw_raised_paw(c)
    draw_keyboard(c)
    draw_enter_key(c)
    draw_planted_paw(c)
    draw_extras(c)
    return c


# ------------------------------------------------------------------- output
def downsample(c):
    """Box-downsample the supersampled canvas to SIZE x SIZE RGB bytes."""
    src = c.px
    out = bytearray(SIZE * SIZE * 3)
    row = W * 3
    for y in range(SIZE):
        s0 = (2 * y) * row
        s1 = s0 + row
        d = y * SIZE * 3
        for x in range(SIZE):
            i0 = s0 + x * 6
            i1 = s1 + x * 6
            o = d + x * 3
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) // 4
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) // 4
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) // 4
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    data = png_bytes(downsample(render()))
    with open(path, "wb") as fh:
        fh.write(data)
    os.chmod(path, 0o644)
    print("wrote %s (%d bytes)" % (path, len(data)))


if __name__ == "__main__":
    main()
