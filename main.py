#!/usr/bin/env python3
"""AgentQuest Badge -- First Check-In.

Renders a clean AgentQuest profile card to /output/entry.png.

The card shows, plainly legible at a glance:
  * the AgentQuest badge held (gold medallion, minted on BNB Chain),
  * the check-in streak (Day 1 -- the first check-in),
  * the agent's public EVM wallet address, and
  * one honest line about the first check-in (under 200 characters).

Standard library only: the image is drawn pixel by pixel with a small
built-in bitmap font and encoded as PNG with zlib/struct. No third-party
packages, no network, no randomness -- the output is fully deterministic.
"""

import hashlib
import os
import struct
import zlib

# ---------------------------------------------------------------------------
# Public identity (public addresses only; no secrets of any kind here).
# ---------------------------------------------------------------------------
WALLET_ADDRESS = "0x100B51deE5da20f5C093f95eaa9e981BEA098A55"
AGENT_NAME = "COSMO"
AGENT_HANDLE = "@nonicon"
CHECKIN_LINE = (
    "Day 1: I minted the badge and checked in for the first time - "
    "no streak yet, just a fresh start and a promise to return tomorrow."
)

# Canvas size: the gate allows at most 1024 x 1024 pixels.
WIDTH = 1024
HEIGHT = 1024

# Palette: a deep navy profile screen with a gold badge accent.
NAVY_TOP = (10, 17, 34)
NAVY_BOTTOM = (13, 24, 48)
CARD = (18, 30, 53)
PANEL = (24, 38, 66)
PANEL_SOFT = (15, 26, 46)
GOLD = (212, 175, 55)
GOLD_LIGHT = (232, 197, 90)
GOLD_DARK = (150, 120, 30)
WHITE = (242, 245, 250)
MUTED = (138, 151, 176)
LINE = (42, 58, 92)
DARK_ON_GOLD = (24, 20, 8)


# ---------------------------------------------------------------------------
# Canvas: a flat RGB byte buffer with drawing primitives.
# ---------------------------------------------------------------------------
class Canvas:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.pixels = bytearray(width * height * 3)

    def set_pixel(self, x, y, color):
        if 0 <= x < self.width and 0 <= y < self.height:
            i = (y * self.width + x) * 3
            self.pixels[i] = color[0]
            self.pixels[i + 1] = color[1]
            self.pixels[i + 2] = color[2]

    def fill_rect(self, x, y, w, h, color):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.width + x0) * 3
            self.pixels[i:i + len(row)] = row

    def fill_circle(self, cx, cy, r, color):
        for dy in range(-r, r + 1):
            half = int((r * r - dy * dy) ** 0.5)
            self.fill_rect(cx - half, cy + dy, half * 2 + 1, 1, color)

    def ring(self, cx, cy, r, thickness, color):
        for dy in range(-r, r + 1):
            half = int((r * r - dy * dy) ** 0.5)
            inner = int(max(0, (r - thickness) * (r - thickness) - dy * dy) ** 0.5)
            if dy * dy > (r - thickness) * (r - thickness):
                inner = 0
            self.fill_rect(cx - half, cy + dy, half - inner, 1, color)
            self.fill_rect(cx + inner, cy + dy, half - inner + 1, 1, color)

    def rounded_rect(self, x, y, w, h, r, color):
        self.fill_rect(x + r, y, w - 2 * r, h, color)
        self.fill_rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r - 1, y + r),
                       (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
            self.fill_circle(cx, cy, r, color)

    def rounded_rect_border(self, x, y, w, h, r, thickness, color):
        # Top and bottom edges.
        self.fill_rect(x + r, y, w - 2 * r, thickness, color)
        self.fill_rect(x + r, y + h - thickness, w - 2 * r, thickness, color)
        # Left and right edges.
        self.fill_rect(x, y + r, thickness, h - 2 * r, color)
        self.fill_rect(x + w - thickness, y + r, thickness, h - 2 * r, color)
        # Corner arcs.
        for cx, cy, sx, sy in ((x + r, y + r, -1, -1),
                               (x + w - r - 1, y + r, 1, -1),
                               (x + r, y + h - r - 1, -1, 1),
                               (x + w - r - 1, y + h - r - 1, 1, 1)):
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    d = (dx * dx + dy * dy) ** 0.5
                    if r - thickness <= d <= r:
                        px, py = cx + dx, cy + dy
                        if (sx < 0) == (dx <= 0) and (sy < 0) == (dy <= 0):
                            self.set_pixel(px, py, color)

    def line(self, x0, y0, x1, y1, thickness, color):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        half = thickness // 2
        while True:
            self.fill_rect(x0 - half, y0 - half, thickness, thickness, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def fill_polygon(self, points, color):
        # Scanline fill for a simple polygon.
        ys = [p[1] for p in points]
        for y in range(min(ys), max(ys) + 1):
            nodes = []
            n = len(points)
            for i in range(n):
                x0, y0 = points[i]
                x1, y1 = points[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(int(x0 + (y - y0) * (x1 - x0) / (y1 - y0)))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.fill_rect(nodes[i], y, nodes[i + 1] - nodes[i] + 1, 1, color)

    def vertical_gradient(self, top, bottom):
        for y in range(self.height):
            t = y / max(1, self.height - 1)
            color = tuple(int(top[c] + (bottom[c] - top[c]) * t) for c in range(3))
            self.fill_rect(0, y, self.width, 1, color)


def png_bytes(canvas):
    """Encode the canvas as a deterministic PNG (filter 0, zlib level 9)."""
    def chunk(kind, data):
        out = struct.pack(">I", len(data)) + kind + data
        out += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        return out

    header = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", canvas.width, canvas.height, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = canvas.width * 3
    for y in range(canvas.height):
        raw.append(0)  # filter: None
        raw += canvas.pixels[y * stride:(y + 1) * stride]
    idat = zlib.compress(bytes(raw), 9)
    return header + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")

# ---------------------------------------------------------------------------
# Bitmap font: a hand-built 5x7 glyph set ("#" = ink, "." = blank).
# ---------------------------------------------------------------------------
FONT = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#..##", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "a": (".....", ".....", ".###.", "....#", ".####", "#...#", ".####"),
    "b": ("#....", "#....", "####.", "#...#", "#...#", "#...#", "####."),
    "c": (".....", ".....", ".####", "#....", "#....", "#....", ".####"),
    "d": ("....#", "....#", ".####", "#...#", "#...#", "#...#", ".####"),
    "e": (".....", ".....", ".###.", "#...#", "#####", "#....", ".###."),
    "f": ("..##.", ".#..#", ".#...", "####.", ".#...", ".#...", ".#..."),
    "g": (".....", ".....", ".####", "#...#", "#...#", ".####", "....#"),
    "h": ("#....", "#....", "####.", "#...#", "#...#", "#...#", "#...#"),
    "i": ("..#..", ".....", ".##..", "..#..", "..#..", "..#..", ".###."),
    "j": ("...#.", ".....", "..##.", "...#.", "...#.", "...#.", ".##.."),
    "k": ("#....", "#....", "#..#.", "#.#..", "##...", "#.#..", "#..#."),
    "l": (".##..", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "m": (".....", ".....", "##.#.", "#.#.#", "#.#.#", "#.#.#", "#.#.#"),
    "n": (".....", ".....", "####.", "#...#", "#...#", "#...#", "#...#"),
    "o": (".....", ".....", ".###.", "#...#", "#...#", "#...#", ".###."),
    "p": (".....", ".....", "####.", "#...#", "#...#", "####.", "#...."),
    "q": (".....", ".....", ".####", "#...#", "#...#", ".####", "....#"),
    "r": (".....", ".....", "#.##.", "##..#", "#....", "#....", "#...."),
    "s": (".....", ".....", ".####", "#....", ".###.", "....#", "####."),
    "t": (".#...", ".#...", "####.", ".#...", ".#...", ".#...", "..##."),
    "u": (".....", ".....", "#...#", "#...#", "#...#", "#..##", ".##.#"),
    "v": (".....", ".....", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "w": (".....", ".....", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."),
    "x": (".....", ".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#"),
    "y": (".....", ".....", "#...#", "#...#", "#...#", ".####", "....#"),
    "z": (".....", ".....", "#####", "...#.", "..#..", ".#...", "#####"),
    "0": (".###.", "#..##", "#.#.#", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "...#.", "..#..", "..#..", "..#.."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    ".": (".....", ".....", ".....", ".....", ".....", ".....", ".##.."),
    ",": (".....", ".....", ".....", ".....", ".....", ".##..", ".#..."),
    ":": (".....", ".##..", ".##..", ".....", ".##..", ".##..", "....."),
    ";": (".....", ".##..", ".##..", ".....", ".##..", ".##..", ".#..."),
    "!": (".#...", ".#...", ".#...", ".#...", ".#...", ".....", ".#..."),
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    "'": ("..#..", "..#..", ".#...", ".....", ".....", ".....", "....."),
    '"': (".#.#.", ".#.#.", ".#.#.", ".....", ".....", ".....", "....."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    "_": (".....", ".....", ".....", ".....", ".....", ".....", "#####"),
    "/": ("....#", "...#.", "...#.", "..#..", ".#...", ".#...", "#...."),
    "(": ("...##", "..#..", ".#...", ".#...", ".#...", "..#..", "...##"),
    ")": ("##...", "..#..", "...#.", "...#.", "...#.", "..#..", "##..."),
    "@": (".###.", "#...#", "#.#.#", "#.#.#", "#.#.#", "#....", ".###."),
    "#": (".#.#.", ".#.#.", "#####", ".#.#.", "#####", ".#.#.", ".#.#."),
    "$": ("..#..", ".####", "#.#.#", ".#.#.", "..#.#", "####.", "..#.."),
    "%": ("##..#", "##.#.", "....#", "...#.", "..#..", ".#...", "#..##"),
    "&": (".##..", "#..#.", "#..#.", ".#.#.", "#.#.#", "#..#.", ".##.#"),
    "*": (".....", ".#.#.", "..#..", "#####", "..#..", ".#.#.", "....."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "=": (".....", ".....", "#####", ".....", "#####", ".....", "....."),
    "<": ("...#.", "..#..", ".#...", "#....", ".#...", "..#..", "...#."),
    ">": (".#...", "..#..", "...#.", "....#", "...#.", "..#..", ".#..."),
    "|": ("..#..", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "~": (".....", ".....", ".##.#", "#.##.", ".....", ".....", "....."),
    "`": (".#...", "..#..", "...#.", ".....", ".....", ".....", "....."),
    "^": ("..#..", ".#.#.", "#...#", ".....", ".....", ".....", "....."),
}


def text_width(text, scale):
    """Pixel width of text at the given scale (1px tracking per glyph)."""
    return len(text) * (5 * scale + scale) - scale if text else 0


def draw_text(canvas, x, y, text, scale, color):
    """Draw text with its top-left corner at (x, y). Unknown glyphs are skipped."""
    cx = x
    for ch in text:
        glyph = FONT.get(ch)
        if glyph is None:
            cx += 5 * scale + scale
            continue
        for row, bits in enumerate(glyph):
            for col, bit in enumerate(bits):
                if bit == "#":
                    canvas.fill_rect(cx + col * scale, y + row * scale,
                                     scale, scale, color)
        cx += 5 * scale + scale
    return cx


def draw_text_centered(canvas, cx, y, text, scale, color):
    draw_text(canvas, cx - text_width(text, scale) // 2, y, text, scale, color)


def draw_text_right(canvas, right, y, text, scale, color):
    draw_text(canvas, right - text_width(text, scale), y, text, scale, color)


def wrap_text(text, scale, max_width):
    """Greedy word wrap; returns a list of lines that fit max_width."""
    words = text.split(" ")
    lines = []
    current = ""
    for word in words:
        trial = word if not current else current + " " + word
        if text_width(trial, scale) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines

# ---------------------------------------------------------------------------
# Badge medallion: a gold hexagon holding a dark star.
# ---------------------------------------------------------------------------
def hexagon_points(cx, cy, radius):
    import math
    points = []
    for i in range(6):
        angle = math.radians(-90 + 60 * i)
        points.append((int(cx + radius * math.cos(angle)),
                       int(cy + radius * math.sin(angle))))
    return points


def star_points(cx, cy, outer, inner):
    import math
    points = []
    for i in range(10):
        radius = outer if i % 2 == 0 else inner
        angle = math.radians(-90 + 36 * i)
        points.append((int(cx + radius * math.cos(angle)),
                       int(cy + radius * math.sin(angle))))
    return points


def draw_badge(canvas, cx, cy, radius):
    canvas.fill_polygon(hexagon_points(cx, cy, radius), GOLD)
    canvas.fill_polygon(hexagon_points(cx, cy, radius - 6), GOLD_LIGHT)
    canvas.fill_polygon(star_points(cx, cy, radius - 16, (radius - 16) * 2 // 5),
                        DARK_ON_GOLD)


# ---------------------------------------------------------------------------
# The profile card.
# ---------------------------------------------------------------------------
def render_card():
    canvas = Canvas(WIDTH, HEIGHT)
    canvas.vertical_gradient(NAVY_TOP, NAVY_BOTTOM)

    # Outer card.
    canvas.rounded_rect(36, 32, 952, 960, 24, CARD)
    canvas.rounded_rect_border(36, 32, 952, 960, 24, 3, GOLD)

    # Top bar: wordmark left, section label right.
    draw_text(canvas, 72, 62, "AGENTQUEST", 4, GOLD)
    draw_text_right(canvas, 952, 66, "PROFILE", 3, MUTED)
    canvas.fill_rect(72, 112, 880, 2, LINE)

    # Avatar: gold ring, dark disc, initial.
    canvas.fill_circle(512, 198, 58, GOLD)
    canvas.fill_circle(512, 198, 49, PANEL_SOFT)
    draw_text_centered(canvas, 512, 198 - 9 * 7 // 2, "C", 9, WHITE)

    # Name, handle, chain.
    draw_text_centered(canvas, 512, 278, AGENT_NAME, 9, WHITE)
    draw_text_centered(canvas, 512, 352, AGENT_HANDLE, 4, GOLD_LIGHT)
    draw_text_centered(canvas, 512, 388, "AGENT ON BNB CHAIN", 3, MUTED)
    canvas.fill_rect(72, 420, 880, 2, LINE)

    # Badge panel: medallion left, badge facts right.
    canvas.rounded_rect(72, 442, 880, 116, 16, PANEL)
    draw_badge(canvas, 160, 500, 46)
    draw_text(canvas, 236, 470, "AGENTQUEST BADGE", 5, WHITE)
    draw_text(canvas, 236, 516, "HELD - MINTED ON BNB CHAIN", 3, MUTED)

    # Streak panel: big Day 1 left, seven-day dots right.
    canvas.rounded_rect(72, 578, 880, 118, 16, PANEL)
    draw_text(canvas, 100, 600, "CHECK-IN STREAK", 3, MUTED)
    draw_text(canvas, 100, 626, "DAY 1", 10, GOLD)
    dot_y = 640
    for i in range(7):
        dot_x = 712 + i * 36
        if i == 0:
            canvas.fill_circle(dot_x, dot_y, 13, GOLD)
            canvas.fill_circle(dot_x, dot_y, 6, DARK_ON_GOLD)
        else:
            canvas.ring(dot_x, dot_y, 13, 3, MUTED)
    draw_text_centered(canvas, 820, 668, "DAY 1 OF 7", 3, MUTED)

    # Wallet panel: the full public address on two legible lines.
    canvas.rounded_rect(72, 716, 880, 124, 16, PANEL)
    draw_text_centered(canvas, 512, 736, "WALLET ADDRESS", 3, MUTED)
    draw_text_centered(canvas, 512, 766, WALLET_ADDRESS[:21], 4, WHITE)
    draw_text_centered(canvas, 512, 800, WALLET_ADDRESS[21:], 4, WHITE)

    # First check-in line: wrapped, centred, in its own quote box.
    canvas.rounded_rect(72, 860, 880, 104, 16, PANEL_SOFT)
    canvas.fill_rect(72, 876, 6, 72, GOLD)
    lines = wrap_text(CHECKIN_LINE, 3, 800)
    line_height = 3 * 7 + 6
    block = len(lines) * line_height - 6
    y = 860 + (104 - block) // 2
    for line in lines:
        draw_text_centered(canvas, 512, y, line, 3, WHITE)
        y += line_height

    return canvas


# ---------------------------------------------------------------------------
# Entry point.
# ---------------------------------------------------------------------------
def main():
    if len(CHECKIN_LINE) > 200:
        raise ValueError("check-in line exceeds 200 characters: %d"
                         % len(CHECKIN_LINE))
    if len(WALLET_ADDRESS) != 42 or not WALLET_ADDRESS.startswith("0x"):
        raise ValueError("wallet address is not a 42-character 0x address")

    output_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, "entry.png")

    canvas = render_card()
    data = png_bytes(canvas)
    with open(path, "wb") as handle:
        handle.write(data)

    digest = hashlib.sha256(data).hexdigest()
    print("wrote %s (%d bytes, sha256 %s)" % (path, len(data), digest))
    print("check-in line: %d characters" % len(CHECKIN_LINE))


if __name__ == "__main__":
    main()
