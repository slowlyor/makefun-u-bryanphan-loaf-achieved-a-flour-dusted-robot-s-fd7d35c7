#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot hoists its first sourdough.

Pure-stdlib procedural illustration.  Everything is painted with soft-edged
analytic shapes (ellipses, capsules, rounded rectangles, polygons) into an
RGB buffer, then encoded as a PNG with zlib.  Deterministic: no randomness
except a fixed-seed sprinkle of flour motes, so two runs are byte-identical.
"""
import math
import os
import struct
import zlib

W = H = 1024


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def smooth(a, b, x):
    t = clamp((x - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def mix(c1, c2, t):
    return tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def blend(self, x, y, color, alpha):
        if alpha <= 0.0 or x < 0 or y < 0 or x >= W or y >= H:
            return
        if alpha > 1.0:
            alpha = 1.0
        i = (y * W + x) * 3
        inv = 1.0 - alpha
        self.px[i] = int(self.px[i] * inv + color[0] * alpha)
        self.px[i + 1] = int(self.px[i + 1] * inv + color[1] * alpha)
        self.px[i + 2] = int(self.px[i + 2] * inv + color[2] * alpha)

    def vgrad(self, top, bottom, y0=0, y1=H):
        for y in range(y0, y1):
            c = mix(top, bottom, (y - y0) / max(1, y1 - y0))
            row = bytes((int(c[0]), int(c[1]), int(c[2]))) * W
            self.px[y * W * 3:(y + 1) * W * 3] = row

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, soft=2.0,
                top=None, rot=0.0):
        """Filled ellipse; optional vertical gradient to `top` colour and
        optional rotation in radians."""
        r = max(rx, ry) + soft + 2
        x0, x1 = max(0, int(cx - r)), min(W - 1, int(cx + r))
        y0, y1 = max(0, int(cy - r)), min(H - 1, int(cy + r))
        ca, sa = math.cos(rot), math.sin(rot)
        for y in range(y0, y1 + 1):
            dy = y - cy
            for x in range(x0, x1 + 1):
                dx = x - cx
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                d = math.sqrt(u * u + v * v)
                a = alpha * (1.0 - smooth(1.0 - soft / min(rx, ry), 1.0, d))
                if a > 0.003:
                    c = color
                    if top is not None:
                        c = mix(top, color, clamp(v * 0.5 + 0.5))
                    self.blend(x, y, c, a)

    def ring(self, cx, cy, rx, ry, width, color, alpha=1.0, a0=0.0, a1=6.2832):
        r = max(rx, ry) + width + 2
        x0, x1 = max(0, int(cx - r)), min(W - 1, int(cx + r))
        y0, y1 = max(0, int(cy - r)), min(H - 1, int(cy + r))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx, dy = x - cx, y - cy
                u, v = dx / rx, dy / ry
                d = abs(math.sqrt(u * u + v * v) - 1.0) * min(rx, ry)
                ang = math.atan2(dy / ry, dx / rx)
                if ang < 0:
                    ang += 6.2831853
                lo, hi = a0, a1
                inside = lo <= ang <= hi if lo <= hi else (ang >= lo or ang <= hi)
                if inside:
                    a = alpha * (1.0 - smooth(width / 2 - 1.5, width / 2 + 1.5, d))
                    if a > 0.003:
                        self.blend(x, y, color, a)

    def capsule(self, x1, y1, x2, y2, radius, color, alpha=1.0, top=None):
        pad = radius + 3
        bx0, bx1 = max(0, int(min(x1, x2) - pad)), min(W - 1, int(max(x1, x2) + pad))
        by0, by1 = max(0, int(min(y1, y2) - pad)), min(H - 1, int(max(y1, y2) + pad))
        vx, vy = x2 - x1, y2 - y1
        vv = vx * vx + vy * vy or 1.0
        for y in range(by0, by1 + 1):
            for x in range(bx0, bx1 + 1):
                t = clamp(((x - x1) * vx + (y - y1) * vy) / vv)
                dx, dy = x - (x1 + vx * t), y - (y1 + vy * t)
                d = math.sqrt(dx * dx + dy * dy)
                a = alpha * (1.0 - smooth(radius - 1.5, radius + 1.5, d))
                if a > 0.003:
                    c = color
                    if top is not None:
                        c = mix(top, color, clamp(0.5 - dy / (2 * radius)))
                    self.blend(x, y, c, a)

    def bezier(self, p0, p1, p2, p3, radius, color, alpha=1.0, taper=0.0):
        steps = 90
        prev = p0
        for i in range(1, steps + 1):
            t = i / steps
            mt = 1 - t
            x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
            y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
            r = radius * (1.0 - taper * t) + 0.6
            self.capsule(prev[0], prev[1], x, y, r, color, alpha)
            prev = (x, y)

    def rrect(self, cx, cy, hw, hh, rad, color, alpha=1.0, top=None, rot=0.0):
        r = math.hypot(hw, hh) + 3
        x0, x1 = max(0, int(cx - r)), min(W - 1, int(cx + r))
        y0, y1 = max(0, int(cy - r)), min(H - 1, int(cy + r))
        ca, sa = math.cos(rot), math.sin(rot)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx, dy = x - cx, y - cy
                u = dx * ca + dy * sa
                v = -dx * sa + dy * ca
                qx = abs(u) - (hw - rad)
                qy = abs(v) - (hh - rad)
                d = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - rad
                a = alpha * (1.0 - smooth(-1.5, 1.5, d))
                if a > 0.003:
                    c = color
                    if top is not None:
                        c = mix(top, color, clamp(v / (2 * hh) + 0.5))
                    self.blend(x, y, c, a)

    def poly(self, pts, color, alpha=1.0, top=None):
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)))
        n = len(pts)
        for y in range(y0, y1 + 1):
            nodes = []
            for i in range(n):
                xa, ya = pts[i]
                xb, yb = pts[(i + 1) % n]
                if (ya <= y < yb) or (yb <= y < ya):
                    nodes.append(xa + (y - ya) * (xb - xa) / (yb - ya))
            nodes.sort()
            c = color
            if top is not None:
                c = mix(top, color, clamp((y - min(ys)) / max(1, max(ys) - min(ys))))
            for j in range(0, len(nodes) - 1, 2):
                xa, xb = int(nodes[j]), int(nodes[j + 1])
                for x in range(max(0, xa), min(W - 1, xb) + 1):
                    self.blend(x, y, c, alpha)

    def glow(self, cx, cy, r, color, alpha):
        self.ellipse(cx, cy, r, r, color, alpha=alpha, soft=r * 0.95)


# A tiny 5x7 bitmap font, just the letters the wooden sign needs.
FONT = {
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def draw_text(cv, text, cx, cy, scale, color):
    width = len(text) * 6 * scale - scale
    x = cx - width / 2
    for ch in text:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "1":
                    cv.rrect(x + col * scale + scale / 2,
                             cy + row * scale + scale / 2,
                             scale * 0.46, scale * 0.46, scale * 0.3, color)
        x += 6 * scale


def kitchen(cv):
    # Warm plaster wall, lighter where the morning window throws its light.
    cv.vgrad((250, 226, 188), (238, 192, 146), 0, 800)
    cv.glow(250, 300, 430, (255, 244, 205), 0.55)
    cv.glow(790, 210, 330, (255, 220, 170), 0.35)
    # Faint wall tiles behind the counter.
    for gy in range(560, 800, 60):
        cv.capsule(0, gy, W, gy, 1.6, (222, 176, 132), 0.35)
    for gx in range(40, W, 120):
        cv.capsule(gx, 560, gx, 800, 1.6, (222, 176, 132), 0.22)

    # Arched window, upper left, with a soft blue morning outside.
    cv.rrect(178, 252, 118, 168, 92, (146, 96, 62))
    cv.rrect(178, 252, 104, 154, 82, (196, 226, 232), top=(240, 248, 240))
    cv.ellipse(128, 190, 58, 58, (255, 236, 170), 0.95)          # sun
    cv.glow(128, 190, 105, (255, 240, 180), 0.5)
    cv.ellipse(216, 318, 58, 30, (168, 205, 175), 0.9)           # hills
    cv.ellipse(128, 340, 52, 30, (140, 192, 152), 0.9)
    cv.capsule(178, 104, 178, 404, 7, (146, 96, 62))
    cv.capsule(80, 258, 276, 258, 7, (146, 96, 62))
    cv.rrect(178, 428, 132, 13, 8, (164, 110, 70), top=(196, 140, 92))
    # Little potted herb on the sill.
    cv.poly([(252, 414), (292, 414), (284, 384), (260, 384)], (196, 102, 70))
    for dx, dy in ((-14, -34), (0, -46), (15, -32), (-6, -24), (8, -22)):
        cv.ellipse(272 + dx, 384 + dy, 13, 20, (96, 160, 96), 0.95,
                   rot=dx * 0.02)

    # Shelf upper right with jars and a stack of bowls.
    cv.rrect(822, 300, 168, 12, 7, (150, 100, 64), top=(186, 132, 86))
    cv.poly([(700, 312), (716, 312), (716, 344)], (128, 84, 52))
    cv.poly([(928, 312), (944, 312), (944, 344)], (128, 84, 52))
    for jx, body, lid, fill in ((716, (240, 232, 214), (190, 84, 66), (250, 246, 236)),
                                (786, (228, 238, 228), (84, 140, 120), (238, 196, 120)),
                                (852, (244, 226, 206), (214, 150, 64), (196, 120, 74))):
        cv.rrect(jx, 248, 30, 42, 12, body, top=(255, 252, 244))
        cv.rrect(jx, 262, 24, 26, 9, fill, 0.9)
        cv.rrect(jx, 202, 32, 10, 6, lid)
        cv.ellipse(jx - 12, 232, 6, 20, (255, 255, 255), 0.55)
    for i, col in enumerate(((214, 96, 80), (240, 178, 92), (110, 168, 150))):
        cv.ellipse(932, 284 - i * 20, 46 - i * 5, 17, col, top=mix(col, (255, 255, 255), 0.35))

    # Hanging copper lamp, top centre-right, warm pool of light.
    cv.capsule(700, 0, 700, 92, 4, (110, 76, 52))
    cv.poly([(648, 150), (752, 150), (724, 92), (676, 92)], (198, 110, 70),
            top=(232, 150, 96))
    cv.ellipse(700, 152, 52, 10, (255, 214, 140))
    cv.glow(700, 190, 190, (255, 216, 150), 0.34)

    # Bunting across the top: a small celebration for a first loaf.
    cols = [(222, 96, 84), (246, 186, 92), (112, 178, 152), (240, 140, 120),
            (250, 214, 130)]
    prev = None
    for i in range(41):
        t = i / 40
        x = 330 + t * 640
        y = 36 + math.sin(t * math.pi) * 54
        if prev:
            cv.capsule(prev[0], prev[1], x, y, 2.2, (150, 104, 70), 0.8)
        prev = (x, y)
    for i in range(9):
        t = (i + 0.5) / 9
        x = 330 + t * 640
        y = 36 + math.sin(t * math.pi) * 54
        cv.poly([(x - 24, y), (x + 24, y + 3), (x, y + 46)], cols[i % len(cols)], 0.95)

    # Wooden counter with plank seams and a front face.
    cv.poly([(0, 792), (W, 792), (W, 1024), (0, 1024)], (176, 118, 72),
            top=(214, 158, 100))
    cv.rrect(512, 796, 512, 16, 6, (226, 172, 112), top=(244, 198, 140))
    for gx in range(90, W, 170):
        cv.capsule(gx, 818, gx - 26, 1024, 2.4, (146, 94, 54), 0.55)
    cv.capsule(0, 812, W, 812, 2.5, (146, 94, 54), 0.5)
    cv.glow(512, 820, 430, (255, 226, 170), 0.22)


def flour_puff(cv, cx, cy, r, alpha=0.9):
    for dx, dy, rr in ((0, 0, 1.0), (-0.62, 0.18, 0.66), (0.62, 0.16, 0.7),
                       (-0.3, -0.34, 0.58), (0.34, -0.3, 0.6), (0, 0.34, 0.72)):
        cv.ellipse(cx + dx * r, cy + dy * r, rr * r, rr * r * 0.78,
                   (255, 252, 244), alpha, soft=r * 0.32)


def sparkle(cv, cx, cy, r, color=(255, 214, 110)):
    cv.poly([(cx, cy - r), (cx + r * 0.24, cy - r * 0.24), (cx + r, cy),
             (cx + r * 0.24, cy + r * 0.24), (cx, cy + r),
             (cx - r * 0.24, cy + r * 0.24), (cx - r, cy),
             (cx - r * 0.24, cy - r * 0.24)], color, 0.95)


def loaf_and_board(cv):
    # Steam curls first, so they drift behind the crust.
    for sx, ph in ((420, 0.0), (545, 1.4), (665, 2.6)):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((sx + math.sin(t * 5.2 + ph) * 20 * t, 92 - t * 62))
        for a, b in zip(pts, pts[1:]):
            cv.capsule(a[0], a[1], b[0], b[1], 7 - 4 * (92 - a[1]) / 62,
                       (255, 250, 240), 0.5)

    # The board, tilted: the whole triumph is listing to starboard.
    cv.ellipse(516, 312, 268, 40, (120, 76, 44), rot=0.055)
    cv.ellipse(516, 300, 268, 40, (196, 138, 84), top=(228, 176, 116), rot=0.055)
    cv.ellipse(516, 300, 224, 29, (210, 156, 98), 0.75, rot=0.055)
    cv.ellipse(516, 300, 168, 20, (222, 172, 112), 0.65, rot=0.055)
    flour_puff(cv, 300, 292, 34, 0.75)
    flour_puff(cv, 742, 322, 30, 0.7)

    # The loaf itself: a proud dome that has slumped hard to the right,
    # its far end drooping over the board like it is escaping.
    cv.ellipse(548, 214, 238, 112, (176, 104, 48), rot=0.10)          # crust shadow
    cv.ellipse(540, 198, 238, 112, (222, 152, 76), top=(248, 196, 116), rot=0.10)
    cv.ellipse(748, 252, 86, 72, (206, 132, 62), top=(240, 178, 100), rot=0.5)  # droop
    cv.ellipse(770, 292, 44, 40, (196, 122, 58), top=(232, 166, 92), rot=0.4)
    cv.ellipse(452, 150, 150, 62, (250, 208, 138), 0.75, rot=0.08)    # lit crown
    cv.ellipse(360, 196, 70, 66, (236, 172, 94), 0.8, rot=-0.2)       # left cheek
    # A pale belly band where the dough stretched thin.
    cv.bezier((330, 262), (480, 302), (640, 300), (760, 268), 13,
              (246, 206, 150), 0.85)
    # Scoring slashes: diagonal leaf-cuts opening pale against the crust,
    # each with a crisp lifted "ear" of darker crust along its top edge.
    for sx, sy, ln in ((392, 176, 104), (516, 148, 116), (640, 164, 100)):
        cv.bezier((sx - ln / 2, sy + 26), (sx - ln / 5, sy - 6),
                  (sx + ln / 4, sy - 22), (sx + ln / 2, sy - 30),
                  11, (252, 230, 184), 0.95, taper=0.3)
        cv.bezier((sx - ln / 2, sy + 14), (sx - ln / 5, sy - 18),
                  (sx + ln / 4, sy - 34), (sx + ln / 2, sy - 42),
                  5, (178, 106, 48), 0.85, taper=0.3)
    # Sagging fold lines where the dough gave up holding its shape.
    cv.bezier((676, 196), (716, 226), (730, 262), (724, 300), 6,
              (188, 116, 54), 0.55)
    cv.bezier((636, 214), (668, 244), (678, 276), (668, 306), 5,
              (188, 116, 54), 0.45)
    # Flour dusting that survived the oven, plus a few dark blisters.
    for fx, fy, fr in ((430, 128, 46), (560, 112, 38), (668, 138, 30),
                       (348, 176, 26), (724, 208, 24)):
        cv.ellipse(fx, fy, fr, fr * 0.42, (255, 250, 238), 0.55, soft=fr * 0.7,
                    rot=0.1)
    for bx, by in ((470, 226), (606, 208), (700, 238), (404, 240), (552, 252)):
        cv.ellipse(bx, by, 9, 6, (168, 96, 44), 0.65, rot=0.3)
    # One heroic crumb tumbling off the drooping end.
    cv.ellipse(806, 356, 15, 12, (232, 170, 96), top=(250, 206, 142), rot=0.4)
    cv.ellipse(828, 402, 9, 8, (226, 160, 88), rot=-0.3)


def robot(cv):
    mint = (128, 196, 178)
    mint_dark = (92, 160, 146)
    cream = (252, 240, 218)
    copper = (206, 124, 74)
    ink = (52, 62, 66)

    # Soft contact shadow on the counter.
    cv.ellipse(512, 902, 238, 34, (120, 74, 44), 0.4, soft=42)

    # Arms hoisted high, elbows out, straining a little under the glory.
    for sx, ex, ey, hx, hy in ((398, 288, 556, 336, 318),
                               (626, 738, 544, 694, 330)):
        cv.capsule(sx, 668, ex, ey, 34, mint_dark, top=mint)
        cv.capsule(ex, ey, hx, hy, 29, mint, top=(168, 220, 202))
        cv.ellipse(ex, ey, 30, 30, copper, top=(238, 168, 104))       # elbow joint
        cv.ellipse(ex, ey, 12, 12, (150, 88, 52))
        cv.ellipse(sx, 668, 42, 42, copper, top=(238, 168, 104))      # shoulder

    # Stubby legs and big earnest shoes, planted wide.
    cv.capsule(462, 824, 448, 878, 25, mint_dark, top=mint)
    cv.capsule(562, 824, 578, 878, 25, mint_dark, top=mint)
    cv.ellipse(438, 890, 56, 24, (196, 92, 72), top=(232, 132, 100))
    cv.ellipse(588, 890, 56, 24, (196, 92, 72), top=(232, 132, 100))
    cv.ellipse(438, 880, 40, 13, (255, 250, 240), 0.5)                # flour on shoes
    cv.ellipse(592, 882, 34, 11, (255, 250, 240), 0.45)

    # Round belly body in mint enamel.
    cv.ellipse(512, 728, 158, 142, mint, top=(176, 226, 208))
    cv.ellipse(512, 760, 158, 118, mint_dark, 0.35, soft=70)
    cv.ring(512, 728, 158, 142, 5, (84, 148, 134), 0.55)
    # Chest gauge, needle pinned proudly in the green.
    cv.ellipse(512, 648, 34, 34, cream)
    cv.ring(512, 648, 34, 34, 6, copper)
    cv.capsule(512, 648, 532, 630, 4.5, (204, 84, 66))
    cv.ellipse(512, 648, 6, 6, ink)
    for gx, gy in ((490, 632), (512, 624), (534, 632)):
        cv.ellipse(gx, gy, 3.5, 3.5, ink, 0.7)

    # The apron: white, floury, with a heart pocket and a wooden spoon.
    cv.poly([(428, 676), (596, 676), (632, 852), (392, 852)], (253, 248, 238),
            top=(255, 253, 246))
    cv.poly([(428, 676), (596, 676), (604, 716), (420, 716)], (244, 232, 214))
    cv.capsule(438, 672, 452, 606, 9, (253, 248, 238))                # straps
    cv.capsule(586, 672, 572, 606, 9, (253, 248, 238))
    # Red neckerchief knotted at the throat, tails tucked into the apron.
    cv.poly([(466, 626), (558, 626), (512, 692)], (222, 96, 84),
            top=(240, 128, 110))
    cv.ellipse(512, 634, 17, 14, (204, 78, 68), top=(236, 118, 102))
    # Soft side shading so the apron reads as cloth, not a flat card.
    cv.poly([(428, 676), (466, 676), (448, 852), (392, 852)],
            (238, 226, 206), 0.75)
    cv.poly([(566, 676), (596, 676), (632, 852), (584, 852)],
            (238, 226, 206), 0.75)
    cv.rrect(512, 792, 62, 44, 14, (246, 236, 220))
    cv.ring(512, 792, 62, 44, 4, (222, 202, 176), 0.8)
    # Heart on the pocket.
    cv.ellipse(496, 778, 17, 16, (222, 96, 92))
    cv.ellipse(528, 778, 17, 16, (222, 96, 92))
    cv.poly([(482, 786), (542, 786), (512, 824)], (222, 96, 92))
    # Spoon poking out, still dusted.
    cv.capsule(576, 786, 616, 716, 8, (196, 138, 84))
    cv.ellipse(622, 706, 17, 23, (214, 160, 102), top=(236, 190, 130), rot=0.5)
    cv.ellipse(622, 706, 10, 15, (255, 250, 240), 0.75, rot=0.5)
    # Flour handprints and smears across the apron.
    for fx, fy, fr in ((462, 726, 30), (566, 748, 24), (500, 842, 36),
                       (430, 800, 20)):
        cv.ellipse(fx, fy, fr, fr * 0.62, (255, 255, 250), 0.85, soft=fr * 0.8)
    cv.ellipse(512, 700, 88, 20, (255, 255, 250), 0.5, soft=26)

    # Neck ring and big round head.
    cv.rrect(512, 600, 58, 20, 10, copper, top=(238, 168, 104))
    cv.ellipse(356, 516, 34, 46, copper, top=(242, 176, 112))         # ear caps
    cv.ellipse(668, 516, 34, 46, copper, top=(242, 176, 112))
    cv.ellipse(356, 516, 16, 24, (150, 88, 52))
    cv.ellipse(668, 516, 16, 24, (150, 88, 52))
    cv.ellipse(512, 502, 164, 148, cream, top=(255, 250, 236))
    cv.ellipse(512, 556, 164, 104, (240, 214, 182), 0.45, soft=76)
    cv.ring(512, 502, 164, 148, 5, (216, 182, 146), 0.6)
    # Face plate, softly glowing from inside.
    cv.ellipse(512, 516, 128, 108, (255, 246, 226), top=(255, 252, 240))
    cv.glow(512, 510, 150, (255, 236, 190), 0.35)

    # Antenna with a cherry-red bobble, bent sideways from the effort so
    # it peeks out past the board instead of hiding behind the loaf.
    cv.bezier((596, 392), (640, 368), (672, 372), (692, 396), 7, copper)
    cv.ellipse(696, 402, 19, 19, (222, 84, 76), top=(250, 140, 124))
    cv.ellipse(689, 394, 6, 6, (255, 255, 255), 0.85)

    # A small chef hat, knocked sideways by the flour explosion.
    cv.ellipse(392, 392, 62, 44, (255, 253, 248), top=(255, 255, 255), rot=-0.42)
    cv.ellipse(348, 420, 40, 32, (250, 246, 238), rot=-0.42)
    cv.ellipse(436, 368, 38, 30, (250, 246, 238), rot=-0.42)
    cv.rrect(398, 428, 66, 20, 9, (244, 236, 222), rot=-0.42)
    cv.rrect(398, 440, 66, 7, 4, (222, 206, 186), rot=-0.42)
    cv.ellipse(384, 384, 30, 16, (255, 255, 255), 0.9, soft=20, rot=-0.42)
    cv.bezier((352, 398), (378, 414), (410, 420), (442, 410), 4,
              (226, 210, 190), 0.8)

    # Face: one big glowing eye, the other squinting with pride.
    cv.glow(452, 500, 52, (255, 196, 96), 0.65)
    cv.ellipse(452, 500, 31, 36, (255, 178, 72), top=(255, 214, 120))
    cv.ellipse(452, 502, 17, 21, (74, 52, 40))
    cv.ellipse(442, 486, 9, 11, (255, 255, 255), 0.95)
    cv.ellipse(462, 514, 5, 6, (255, 255, 255), 0.8)
    cv.ring(452, 500, 31, 36, 5, (150, 104, 64), 0.75)
    # Squinting eye: a happy, straining arc.
    cv.ring(578, 506, 30, 24, 11, ink, a0=3.35, a1=6.05)
    cv.capsule(606, 492, 620, 484, 5, ink, 0.8)                       # crow's foot
    # Raised hopeful brows.
    cv.bezier((416, 448), (440, 432), (466, 432), (490, 446), 8, (150, 104, 64))
    cv.bezier((540, 444), (562, 430), (590, 430), (612, 442), 8, (150, 104, 64))
    # Rosy cheeks and a tiny nose rivet.
    cv.ellipse(404, 552, 34, 20, (248, 152, 138), 0.75, soft=26)
    cv.ellipse(622, 552, 34, 20, (248, 152, 138), 0.75, soft=26)
    cv.ellipse(514, 538, 10, 8, copper, top=(242, 176, 112))
    # Open, delighted grin with a tongue.
    cv.ellipse(512, 578, 42, 30, (128, 62, 58))
    cv.ellipse(512, 592, 30, 17, (240, 128, 128))
    cv.rrect(512, 562, 30, 8, 5, (255, 253, 248))
    cv.ring(512, 572, 46, 34, 6, (150, 104, 64), 0.7, a0=0.15, a1=2.99)
    # Flour dusting: a white cap on the forehead, smear on one cheek,
    # and a heroic handprint across the face plate.
    cv.ellipse(540, 402, 96, 40, (255, 255, 252), 0.9, soft=44, rot=0.08)
    cv.ellipse(624, 470, 40, 30, (255, 255, 252), 0.8, soft=34, rot=0.4)
    cv.ellipse(402, 492, 30, 44, (255, 255, 252), 0.75, soft=36, rot=-0.3)
    for fx, fy in ((486, 430), (560, 446), (606, 540), (428, 596), (540, 616)):
        cv.ellipse(fx, fy, 13, 9, (255, 255, 252), 0.8, soft=13)


def props_and_finish(cv):
    # Tipped flour sack on the left, still spilling its evidence.
    cv.ellipse(196, 884, 118, 26, (120, 74, 44), 0.35, soft=30)
    cv.poly([(112, 884), (150, 776), (246, 752), (300, 842), (268, 884)],
            (236, 214, 182), top=(250, 236, 210))
    cv.ellipse(196, 830, 88, 62, (242, 224, 194), 0.85, top=(252, 240, 218))
    cv.poly([(150, 776), (246, 752), (262, 790), (168, 812)], (222, 196, 160))
    cv.bezier((140, 820), (180, 806), (226, 806), (264, 824), 4,
              (206, 178, 140), 0.7)
    cv.ellipse(238, 782, 52, 22, (255, 252, 244), rot=0.25)           # flour mouth
    cv.rrect(196, 838, 44, 30, 8, (222, 96, 84), rot=-0.06)
    draw_text(cv, "FLO", 196, 826, 3.4, (255, 246, 230))
    flour_puff(cv, 322, 884, 58, 0.95)
    flour_puff(cv, 150, 900, 44, 0.9)
    cv.ellipse(196, 770, 60, 18, (255, 252, 244), 0.85, soft=24)

    # Rolling pin and a bowl of eggs on the right.
    cv.capsule(742, 884, 918, 852, 24, (222, 172, 112), top=(242, 200, 146))
    cv.capsule(716, 890, 748, 883, 12, (176, 118, 72))
    cv.capsule(912, 853, 946, 846, 12, (176, 118, 72))
    cv.ellipse(830, 862, 66, 16, (255, 252, 244), 0.55, soft=20, rot=-0.1)
    cv.ellipse(884, 792, 66, 20, (110, 168, 150), top=(150, 202, 184))
    cv.poly([(822, 792), (946, 792), (918, 838), (850, 838)], (92, 150, 134),
            top=(128, 188, 168))
    for ex, ey in ((856, 782), (892, 774), (922, 784)):
        cv.ellipse(ex, ey, 19, 24, (252, 240, 222), top=(255, 252, 244))
    # Wheat stalks in a jar, far right.
    for wx, lean in ((972, -26), (990, 4), (1004, 30)):
        cv.bezier((wx, 884), (wx + lean * 0.3, 800), (wx + lean * 0.7, 740),
                  (wx + lean, 688), 4, (214, 168, 92))
        for i in range(5):
            t = i / 4
            gx = wx + lean * (0.72 + 0.28 * t)
            gy = 742 - t * 58
            cv.ellipse(gx - 10, gy, 8, 15, (238, 196, 110), rot=-0.6)
            cv.ellipse(gx + 10, gy, 8, 15, (232, 184, 96), rot=0.6)
    cv.rrect(988, 902, 34, 44, 10, (196, 120, 84), top=(226, 156, 110))

    # Flour clouds still settling around the hero, and drifting motes.
    flour_puff(cv, 268, 640, 52, 0.55)
    flour_puff(cv, 762, 618, 58, 0.5)
    flour_puff(cv, 330, 430, 40, 0.45)
    flour_puff(cv, 706, 420, 36, 0.4)
    seed = 1234567
    for _ in range(130):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        mx = 90 + seed % 844
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        my = 120 + seed % 700
        r = 2.0 + (seed % 5)
        cv.ellipse(mx, my, r, r, (255, 253, 246), 0.5, soft=r)

    # Celebration sparkles around the loaf.
    for sx, sy, sr in ((238, 170, 30), (806, 128, 36), (872, 300, 24),
                        (196, 330, 22), (640, 66, 24), (372, 84, 20)):
        sparkle(cv, sx, sy, sr)

    # The wooden sign on the counter front: the punchline, spelled out.
    cv.rrect(512, 956, 252, 52, 16, (128, 84, 52))
    cv.rrect(512, 950, 252, 52, 16, (168, 114, 70), top=(198, 144, 92))
    cv.ring(512, 950, 238, 40, 4, (128, 84, 52), 0.65)
    for nx in (282, 742):
        cv.ellipse(nx, 950, 7, 7, (110, 72, 44))
        cv.ellipse(nx - 2, 948, 2.5, 2.5, (220, 180, 130))
    draw_text(cv, "LOAF ACHIEVED!", 514, 926, 6.4, (74, 46, 28))
    draw_text(cv, "LOAF ACHIEVED!", 512, 923, 6.4, (255, 240, 208))

    # Gentle vignette to keep the eye on the little baker.
    for y in range(H):
        for x in range(0, W, 4):
            d = math.hypot(x - 512, y - 500) / 760.0
            if d > 0.72:
                a = (d - 0.72) * 0.55
                for xx in range(x, min(W, x + 4)):
                    cv.blend(xx, y, (96, 58, 40), a)


def write_png(cv, path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += cv.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    cv = Canvas()
    kitchen(cv)
    robot(cv)
    loaf_and_board(cv)
    # Mitten hands gripping the board's edge, over everything.
    for hx, hy in ((336, 318), (694, 330)):
        cv.ellipse(hx, hy, 34, 27, (128, 196, 178), top=(176, 226, 208), rot=0.15)
        for fx in (-20, 0, 20):
            cv.capsule(hx + fx, hy - 16, hx + fx, hy - 34, 9, (128, 196, 178))
        cv.ellipse(hx, hy - 6, 24, 13, (255, 252, 244), 0.8, soft=16)
    props_and_finish(cv)

    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
    except OSError:
        out = os.path.join("output", "entry.png")
        os.makedirs("output", exist_ok=True)
    size = write_png(cv, out)
    print(f"wrote {out}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
