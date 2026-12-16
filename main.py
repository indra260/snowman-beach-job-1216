#!/usr/bin/env python3
"""Snowman on his first beach job: the melting ice cream seller.

One original 1024x1024 picture, drawn entirely with the Python standard
library: flat vector-style shapes rasterised at 2x and box-downsampled
for smooth edges, then encoded with a hand-written PNG writer.
No external assets, no fonts, no text, fully deterministic.
"""
import math
import os
import struct
import sys
import zlib

S = 2            # supersampling factor
W = 1024 * S     # internal canvas width
H = 1024 * S     # internal canvas height

# palette (named tokens for the scene)
INK = (43, 52, 84)          # deep navy outline
SKY_TOP = (64, 178, 224)
SKY_LOW = (186, 238, 245)
SUN = (255, 201, 60)
SUN_CORE = (255, 226, 110)
SEA = (28, 160, 178)
SEA_DEEP = (18, 128, 158)
FOAM = (240, 253, 253)
SAND = (250, 222, 158)
SAND_DARK = (238, 196, 116)
SNOW = (253, 254, 255)
SNOW_SHADE = (196, 224, 242)
SNOW_DEEP = (158, 198, 232)
CARROT = (245, 124, 32)
CARROT_DARK = (214, 92, 20)
SCARF = (232, 72, 84)
SCARF_DARK = (196, 48, 66)
TEAL = (24, 168, 160)
PINK = (248, 130, 160)
CREAM = (255, 246, 224)
CONE = (222, 164, 92)
CONE_DARK = (186, 126, 62)
TWIG = (110, 72, 44)
CHEEK = (252, 170, 170)
PUDDLE = (150, 212, 238)
CRAB = (240, 92, 70)
CRAB_DARK = (204, 64, 48)
GOLD = (252, 196, 64)


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(H)]

    def span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        self.rows[y][x0 * 3:x1 * 3] = bytes(color) * (x1 - x0)

    def rect(self, x, y, w, h, color):
        x0, x1 = round(x * S), round((x + w) * S)
        for yy in range(round(y * S), round((y + h) * S)):
            self.span(yy, x0, x1, color)

    def vgrad(self, y0, y1, top, bottom, x0=0, x1=1024):
        ya, yb = round(y0 * S), round(y1 * S)
        for yy in range(ya, yb):
            t = (yy - ya) / max(1, yb - ya - 1)
            self.span(yy, round(x0 * S), round(x1 * S), lerp(top, bottom, t))

    def ellipse(self, cx, cy, rx, ry, color):
        cyy = cy * S
        for yy in range(round((cy - ry) * S), round((cy + ry) * S)):
            t = (yy + 0.5 - cyy) / (ry * S)
            if abs(t) >= 1:
                continue
            dx = rx * S * math.sqrt(1 - t * t)
            self.span(yy, round(cx * S - dx), round(cx * S + dx), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def ring(self, cx, cy, rx, ry, wdt, color):
        self.ellipse(cx, cy, rx, ry, color)
        self.ellipse(cx, cy, rx - wdt, ry - wdt, SNOW)  # placeholder, unused

    def polygon(self, pts, color):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        for yy in range(max(0, int(min(ys))), min(H, int(max(ys)) + 1)):
            yc = yy + 0.5
            xs = []
            n = len(p)
            for i in range(n):
                x1, y1 = p[i]
                x2, y2 = p[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, round(xs[i]), round(xs[i + 1]), color)

    def line(self, x1, y1, x2, y2, wdt, color):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln * wdt / 2, dx / ln * wdt / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
        self.circle(x1, y1, wdt / 2, color)
        self.circle(x2, y2, wdt / 2, color)

    def polyline(self, pts, wdt, color):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      wdt, color)

    def arc(self, cx, cy, rx, ry, a0, a1, wdt, color, steps=48):
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.polyline(pts, wdt, color)

    def bezier(self, p0, p1, p2, p3, wdt, color, steps=40):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            u = 1 - t
            x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
            y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
            pts.append((x, y))
        self.polyline(pts, wdt, color)

    def blob(self, cx, cy, rx, ry, wobble, color, phase=0.0):
        pts = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            r = 1 + wobble * math.sin(3 * a + phase) + wobble * 0.6 * math.sin(5 * a + phase * 2)
            pts.append((cx + rx * r * math.cos(a), cy + ry * r * math.sin(a)))
        self.polygon(pts, color)


def outlined_ellipse(c, cx, cy, rx, ry, fill, ow=5):
    c.ellipse(cx, cy, rx + ow, ry + ow, INK)
    c.ellipse(cx, cy, rx, ry, fill)


def drip(c, x, y, length, wdt, color=PUDDLE):
    """A melting drip: rounded head tapering to a falling drop."""
    c.polygon([(x - wdt, y), (x + wdt, y), (x + wdt * 0.45, y + length),
               (x - wdt * 0.45, y + length)], color)
    c.ellipse(x, y + length, wdt * 0.75, wdt * 1.05, color)
    c.circle(x - wdt * 0.25, y + length - wdt * 0.3, wdt * 0.22, FOAM)


def scoop_cone(c, x, y, scale, flavours):
    """Ice cream cone with stacked scoops; (x, y) is the cone tip."""
    wdt = 34 * scale
    top = y - 92 * scale
    c.polygon([(x - wdt, top), (x + wdt, top), (x, y)], INK)
    c.polygon([(x - wdt + 4, top + 2), (x + wdt - 4, top + 2), (x, y - 6)], CONE)
    for i in range(-2, 3):  # waffle cross-hatch
        c.line(x + i * 13 * scale, top + 4, x + i * 4 * scale, y - 16 * scale,
               3.5 * scale, CONE_DARK)
        c.line(x - wdt + 6, top + 22 * scale + abs(i) * 8 * scale,
               x + wdt - 6, top + 22 * scale + abs(i) * 8 * scale,
               3 * scale, CONE_DARK)
    sy = top
    for col in flavours:
        r = 36 * scale
        outlined_ellipse(c, x, sy - r * 0.55, r, r * 0.92, col, 4)
        for k in range(5):  # scalloped scoop edge
            c.circle(x - r + (k + 0.5) * 2 * r / 5, sy - 2, r * 0.24, col)
        c.ellipse(x - r * 0.35, sy - r * 0.95, r * 0.32, r * 0.2, FOAM)
        sy -= r * 1.35


def draw():
    c = Canvas()

    # ---------- sky, sun, clouds ----------
    c.vgrad(0, 430, SKY_TOP, SKY_LOW)
    # sun with triangular rays, top right, beating down on him
    sx, sy = 862, 138
    for i in range(12):
        a = 2 * math.pi * i / 12 + 0.18
        a1, a2 = a - 0.11, a + 0.11
        c.polygon([(sx + 96 * math.cos(a1), sy + 96 * math.sin(a1)),
                   (sx + 168 * math.cos(a), sy + 168 * math.sin(a)),
                   (sx + 96 * math.cos(a2), sy + 96 * math.sin(a2))], SUN)
    c.circle(sx, sy, 102, SUN)
    c.circle(sx, sy, 84, SUN_CORE)
    c.arc(sx, sy + 6, 40, 34, 25, 155, 7, (214, 150, 40))   # smug sun grin
    c.circle(sx - 34, sy - 22, 8, (214, 150, 40))
    c.circle(sx + 34, sy - 22, 8, (214, 150, 40))
    for cx, cy, sc in [(150, 110, 1.0), (430, 74, 0.72), (640, 168, 0.55)]:
        for dx, dy, r in [(-58, 10, 34), (0, -12, 46), (58, 8, 36), (0, 16, 42)]:
            c.circle(cx + dx * sc, cy + dy * sc, r * sc, FOAM)
        c.ellipse(cx, cy + 22 * sc, 92 * sc, 24 * sc, FOAM)
    # seagulls
    for gx, gy, gs in [(250, 205, 1.0), (560, 130, 0.7)]:
        c.arc(gx - 20 * gs, gy, 22 * gs, 13 * gs, 200, 345, 5, INK)
        c.arc(gx + 20 * gs, gy, 22 * gs, 13 * gs, 195, 340, 5, INK)

    # ---------- sea ----------
    c.vgrad(408, 600, SEA, SEA_DEEP)
    c.rect(0, 404, 1024, 8, FOAM)
    seed = 1234567

    def rnd():
        nonlocal seed
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        return seed / 0x7FFFFFFF

    for i in range(46):  # sparkles / wave dashes
        x, y = rnd() * 1000 + 10, 428 + rnd() * 150
        ln = 18 + rnd() * 42
        c.line(x, y, x + ln, y, 5, FOAM if i % 3 else (120, 220, 226))
    # little sailboat, far left
    c.polygon([(92, 470), (92, 408), (140, 470)], FOAM)
    c.polygon([(84, 470), (84, 424), (52, 470)], PINK)
    c.polygon([(44, 478), (152, 478), (132, 502), (64, 502)], SCARF_DARK)
    c.line(88, 404, 88, 480, 6, INK)

    # ---------- sand ----------
    c.vgrad(588, 1024, SAND, SAND_DARK)
    for i in range(26):  # foam scallops at the shoreline
        c.ellipse(20 + i * 40, 596 + (10 if i % 2 else 0), 30, 13, FOAM)
    for i in range(240):  # sand speckle
        x, y = rnd() * 1024, 620 + rnd() * 390
        c.circle(x, y, 2.2 + rnd() * 2.4, SAND_DARK if i % 2 else (255, 240, 196))

    # beach ball, left foreground
    bx, by, br = 118, 884, 66
    c.circle(bx, by, br + 5, INK)
    c.circle(bx, by, br, FOAM)
    c.polygon([(bx, by - br), (bx + br * 0.82, by - br * 0.55), (bx + br * 0.5, by + br * 0.8),
               (bx, by + br)], SCARF)
    c.polygon([(bx, by - br), (bx - br * 0.85, by - br * 0.5), (bx - br * 0.45, by + br * 0.82),
               (bx, by + br)], TEAL)
    c.circle(bx, by - br + 8, 13, GOLD)
    c.ellipse(bx - 24, by - 30, 16, 10, FOAM)
    # starfish + shells
    for cx, cy, col in [(238, 952, (248, 150, 80)), (905, 962, PINK)]:
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 34 if i % 2 == 0 else 15
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        c.polygon(pts, col)
        c.circle(cx, cy, 6, FOAM)
    c.ellipse(330, 972, 26, 17, PINK)
    c.arc(330, 972, 17, 10, 180, 360, 4, SCARF_DARK)

    # ---------- ice cream cart, right ----------
    # umbrella
    ux, uy = 792, 330
    c.line(ux, uy, ux + 26, 700, 11, TWIG)
    for i in range(6):
        a0 = math.pi + i * math.pi / 6
        a1 = math.pi + (i + 1) * math.pi / 6
        pts = [(ux, uy)]
        for k in range(9):
            a = a0 + (a1 - a0) * k / 8
            pts.append((ux + 218 * math.cos(a), uy + 150 * math.sin(a)))
        c.polygon(pts, SCARF if i % 2 == 0 else CREAM)
    for i in range(7):  # scalloped umbrella edge
        ex = ux - 218 + i * 72.6
        c.circle(ex + 36, uy + 4, 17, SCARF if i % 2 == 0 else CREAM)
    c.circle(ux, uy - 152, 13, GOLD)
    c.line(ux, uy - 140, ux, uy - 118, 7, TWIG)
    # cart body
    c.rect(636, 640, 330, 196, INK)
    c.rect(644, 648, 314, 180, CREAM)
    for i in range(6):
        if i % 2 == 0:
            c.rect(644 + i * 52.3, 648, 52.3, 180, PINK)
    c.rect(624, 612, 354, 36, INK)
    c.rect(632, 618, 338, 24, TEAL)
    # display tubs of flavours on top
    for i, col in enumerate([PINK, (150, 226, 170), (255, 214, 110), (170, 160, 240)]):
        tx = 676 + i * 82
        c.rect(tx - 34, 566, 68, 50, INK)
        c.rect(tx - 29, 571, 58, 40, (214, 232, 240))
        c.ellipse(tx, 572, 30, 15, col)
        c.circle(tx - 12, 562, 11, col)
        c.circle(tx + 12, 564, 9, col)
    # cone sign on the cart front (picture, no words)
    scoop_cone(c, 801, 806, 0.78, [(150, 226, 170), PINK])
    # wheels + handle
    for wx in (700, 902):
        c.circle(wx, 862, 42, INK)
        c.circle(wx, 862, 30, (120, 130, 150))
        c.circle(wx, 862, 11, GOLD)
        for a in range(0, 360, 60):
            c.line(wx, 862, wx + 27 * math.cos(math.radians(a)),
                   862 + 27 * math.sin(math.radians(a)), 6, INK)
    c.line(636, 690, 588, 656, 12, TWIG)
    c.line(588, 656, 588, 626, 12, TWIG)

    # ---------- the snowman seller ----------
    # his shadow and the puddle he is becoming
    c.ellipse(392, 946, 252, 40, (226, 184, 104))
    c.blob(392, 940, 238, 42, 0.05, PUDDLE, phase=1.2)
    c.blob(392, 934, 196, 32, 0.05, (178, 228, 248), phase=2.6)
    c.ellipse(300, 930, 62, 11, FOAM)
    c.ellipse(500, 948, 44, 9, FOAM)
    for px, py, pr in [(168, 918, 17), (622, 922, 13), (560, 964, 19), (226, 968, 12)]:
        c.blob(px, py, pr, pr * 0.45, 0.12, PUDDLE, phase=px)

    # slumped base, torso, head (he is sinking, but smiling)
    outlined_ellipse(c, 392, 818, 196, 132, SNOW, 6)
    c.ellipse(500, 896, 76, 36, SNOW_SHADE)
    c.ellipse(392, 818, 196, 132, SNOW) if False else None
    c.ellipse(300, 756, 92, 54, SNOW)
    outlined_ellipse(c, 388, 626, 148, 128, SNOW, 6)
    c.ellipse(478, 694, 58, 50, SNOW_SHADE)
    c.ellipse(318, 574, 66, 42, SNOW)
    # apron over the torso: soft bib, neck straps, first-day badge
    c.line(330, 578, 356, 524, 13, TEAL)
    c.line(448, 578, 424, 524, 13, TEAL)
    c.polygon([(312, 560), (464, 560), (500, 752), (276, 752)], INK)
    c.polygon([(320, 568), (456, 568), (490, 744), (286, 744)], (255, 251, 240))
    c.polygon([(320, 568), (456, 568), (462, 614), (314, 614)], TEAL)
    c.circle(432, 592, 17, GOLD)            # blank first-day badge
    c.circle(432, 592, 12, CREAM)
    scoop_cone(c, 432, 600, 0.16, [PINK])
    c.rect(344, 664, 88, 62, INK)           # apron pocket
    c.rect(350, 670, 76, 50, (18, 140, 134))
    scoop_cone(c, 388, 722, 0.42, [(255, 214, 110)])  # spare cone in pocket
    c.line(330, 624, 316, 736, 4, (214, 206, 188))   # apron stitching
    c.line(446, 624, 460, 736, 4, (214, 206, 188))
    c.polygon([(276, 700), (232, 678), (238, 724)], TEAL)  # waist bow
    c.polygon([(276, 700), (234, 730), (262, 748)], TEAL)
    c.circle(276, 706, 11, (18, 140, 134))
    # one coal button has slid right off the apron, trailing meltwater
    c.line(452, 640, 478, 700, 9, SNOW_DEEP)
    c.circle(482, 714, 13, INK)
    c.circle(478, 710, 4, FOAM)

    # waving twig arm (left), fingers spread, dripping
    c.line(262, 612, 150, 496, 17, TWIG)
    for fx, fy in [(104, 448), (138, 430), (176, 442)]:
        c.line(150, 496, fx, fy, 11, TWIG)
        drip(c, fx, fy + 6, 26, 7)
    # serving arm (right) holding a cone out to the customer
    c.line(514, 620, 636, 548, 17, TWIG)
    for fx, fy in [(664, 516), (676, 552)]:
        c.line(636, 548, fx, fy, 11, TWIG)
    scoop_cone(c, 652, 540, 1.05, [(150, 226, 170), PINK])
    c.line(636, 548, 624, 500, 10, TWIG)    # fingers gripping the cone
    c.line(642, 552, 668, 506, 10, TWIG)
    drip(c, 612, 428, 44, 9)                # the scoop is melting too
    drip(c, 692, 452, 34, 8)

    # head, tilted bravely toward the sun
    outlined_ellipse(c, 396, 408, 128, 118, SNOW, 6)
    c.ellipse(486, 470, 40, 38, SNOW_SHADE)
    c.ellipse(332, 350, 52, 34, SNOW)
    # vendor paper hat, sliding off sideways in the heat
    c.polygon([(322, 330), (340, 262), (452, 244), (476, 316)], INK)
    c.polygon([(330, 326), (346, 270), (446, 254), (466, 312)], CREAM)
    for i in range(4):  # hat stripes
        c.line(362 + i * 28, 266 - i * 4, 352 + i * 30, 322 - i * 3, 9, PINK)
    c.ellipse(398, 330, 104, 22, INK)       # brim
    c.ellipse(398, 326, 98, 18, TEAL)
    drip(c, 306, 344, 30, 8)
    # determined raised brows, eyes glancing up at the sun
    c.line(316, 378, 364, 362, 11, INK)
    c.line(430, 358, 478, 372, 11, INK)
    c.circle(346, 398, 15, INK)
    c.circle(452, 392, 15, INK)
    c.circle(352, 390, 5.5, FOAM)
    c.circle(458, 384, 5.5, FOAM)
    # drooping carrot nose, bending in the heat
    c.polygon([(390, 410), (478, 432), (552, 492), (538, 512), (462, 466),
               (398, 448)], INK)
    c.polygon([(398, 416), (476, 438), (540, 494), (532, 504), (464, 458),
               (404, 442)], CARROT)
    c.line(448, 432, 452, 454, 6, CARROT_DARK)
    c.line(498, 462, 506, 480, 6, CARROT_DARK)
    drip(c, 536, 510, 32, 8)
    # huge brave grin, cheeks, one tooth
    c.polygon([(338, 444), (452, 438), (430, 494), (396, 506), (360, 490)], INK)
    c.polygon([(348, 448), (442, 443), (424, 486), (396, 496), (368, 484)],
              (146, 52, 64))
    c.ellipse(396, 484, 30, 13, PINK)       # tongue
    c.polygon([(360, 448), (388, 447), (386, 472), (364, 471)], FOAM)  # tooth
    c.ellipse(298, 458, 30, 19, CHEEK)
    c.ellipse(500, 446, 26, 17, CHEEK)
    # melt drips running off his head and chin
    drip(c, 282, 440, 52, 10)
    drip(c, 420, 524, 36, 9)
    for dx, dy in [(250, 540), (540, 540), (300, 300), (530, 320)]:
        drip(c, dx, dy, 22, 7)

    # scarf, soaked and sagging, one tail in the puddle
    c.ellipse(392, 528, 118, 34, INK)
    c.ellipse(392, 524, 112, 30, SCARF)
    for i in range(5):
        c.line(306 + i * 44, 502, 316 + i * 44, 548, 13, SCARF_DARK)
    c.polygon([(468, 540), (524, 552), (512, 700), (452, 688)], INK)
    c.polygon([(474, 548), (516, 558), (506, 690), (460, 680)], SCARF)
    for i in range(3):
        c.line(466 + i * 4, 586 + i * 36, 512 - i * 2, 594 + i * 36, 12, SCARF_DARK)
    for i in range(4):  # fringe
        c.line(464 + i * 13, 688, 460 + i * 13, 716, 7, SCARF_DARK)
    drip(c, 486, 716, 26, 8)

    # heat shimmer curls beside him
    for hx, hy in [(196, 640), (596, 700), (222, 420)]:
        pts = [(hx + 14 * math.sin(t * 2.4), hy - t * 34) for t in
               [i / 10 for i in range(11)]]
        c.polyline(pts, 8, (255, 150, 70))

    # ---------- crab customer, coin ready ----------
    cx, cy = 634, 952
    c.ellipse(cx, cy + 34, 86, 16, (226, 184, 104))
    for i, sgn in enumerate([-1, 1]):
        for k in range(3):
            c.line(cx + sgn * 52, cy + 12 + k * 6,
                   cx + sgn * (92 + k * 8), cy + 34 + k * 4, 11, CRAB_DARK)
    c.line(cx - 56, cy - 6, cx - 102, cy - 52, 15, CRAB)
    c.circle(cx - 112, cy - 66, 30, CRAB)
    c.polygon([(cx - 138, cy - 84), (cx - 104, cy - 66), (cx - 132, cy - 44)], SAND)
    c.line(cx + 56, cy - 6, cx + 96, cy - 78, 15, CRAB)
    c.circle(cx + 104, cy - 96, 27, CRAB)
    c.polygon([(cx + 84, cy - 116), (cx + 112, cy - 96), (cx + 82, cy - 78)], SAND)
    # the coin held high
    c.circle(cx + 104, cy - 140, 26, INK)
    c.circle(cx + 104, cy - 140, 21, GOLD)
    c.circle(cx + 104, cy - 140, 12, (255, 224, 130))
    outlined_ellipse(c, cx, cy, 72, 48, CRAB, 5)
    c.ellipse(cx, cy + 18, 44, 24, (252, 190, 160))
    for ex in (cx - 26, cx + 26):  # eye stalks looking up at the cone
        c.line(ex, cy - 40, ex - 6, cy - 78, 9, CRAB_DARK)
        c.circle(ex - 8, cy - 88, 16, FOAM)
        c.circle(ex - 12, cy - 94, 8, INK)
        c.circle(ex - 15, cy - 97, 3, FOAM)
    c.arc(cx, cy - 6, 26, 18, 20, 160, 7, INK)
    c.ellipse(cx - 44, cy + 2, 15, 10, CHEEK)
    c.ellipse(cx + 44, cy + 2, 15, 10, CHEEK)

    return c


def downsample(c):
    """Box-downsample the 2x canvas to 1024x1024 RGB bytes."""
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0, r1 = c.rows[2 * y], c.rows[2 * y + 1]
        base = y * 1024 * 3
        for x in range(1024):
            i = x * 6
            o = base + x * 3
            out[o] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3] + 2) >> 2
            out[o + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1] + r1[i + 4] + 2) >> 2
            out[o + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2] + r1[i + 5] + 2) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    rgb = downsample(draw())
    if len(sys.argv) > 1:
        write_png(sys.argv[1], rgb)
        return
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", rgb)
    except OSError:
        write_png("entry.png", rgb)


if __name__ == "__main__":
    main()
