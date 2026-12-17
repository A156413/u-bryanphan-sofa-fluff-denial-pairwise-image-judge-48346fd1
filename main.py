#!/usr/bin/env python3
"""The Defendant Rests His Paw.

A golden retriever sits bolt upright in front of a teal sofa whose right
cushion has clearly just exploded. One paw is raised like he is being
sworn in, a halo hovers at a guilty angle over a wig of cushion fluff,
and his speech bubble enters the only plea he knows.

Pure standard library. A small scanline painter (ellipses, rotated
ellipses, polygons, capsule strokes, clustered-circle fluff, a hand-cut
5x7 bitmap font) draws the scene on a 2x supersampled canvas, box
downsamples to 1024x1024 and writes a PNG to /output/entry.png, falling
back to ./output/entry.png when /output is not writable. Deterministic:
fluff placement uses a fixed-seed generator.
"""

import math
import os
import random
import struct
import zlib

OUT = 1024            # final square edge, pixels
SS = 2                # supersampling factor
DEV = OUT * SS        # device canvas edge

# palette ---------------------------------------------------------------
INK = (70, 44, 32)            # warm brown outline
WALL = (246, 226, 196)
WALL_DOT = (238, 210, 172)
FLOOR = (172, 110, 70)
FLOOR_LINE = (150, 92, 56)
RUG_RED = (196, 92, 78)
RUG_CREAM = (244, 222, 188)
TEAL = (38, 122, 128)
TEAL_DARK = (26, 92, 99)
TEAL_LITE = (84, 158, 160)
FLUFF = (255, 252, 247)
FLUFF_EDGE = (203, 213, 228)
COAT = (232, 170, 82)         # golden retriever
COAT_DARK = (196, 130, 56)
COAT_DEEP = (160, 98, 40)
CREAM = (255, 242, 218)
PINK = (244, 152, 156)
PINK_DEEP = (232, 122, 134)
RED = (198, 58, 58)
GOLD = (250, 199, 84)
WHITE = (255, 255, 255)


class Canvas:
    """Scanline painter. Public coordinates are final-image units
    (0..1024); internally everything is scaled by SS."""

    def __init__(self):
        self.px = bytearray(DEV * DEV * 3)

    # -- raw spans ------------------------------------------------------
    def _span(self, dy, dx0, dx1, rgb):
        if dy < 0 or dy >= DEV:
            return
        dx0 = max(0, dx0)
        dx1 = min(DEV - 1, dx1)
        if dx1 < dx0:
            return
        i = (dy * DEV + dx0) * 3
        self.px[i:i + (dx1 - dx0 + 1) * 3] = bytes(rgb) * (dx1 - dx0 + 1)

    def _dev_rows(self, y0, y1):
        return range(max(0, int(math.floor(y0 * SS))),
                     min(DEV, int(math.ceil(y1 * SS))))

    # -- shapes ---------------------------------------------------------
    def rect(self, x, y, w, h, rgb):
        for dy in self._dev_rows(y, y + h):
            self._span(dy, int(x * SS), int((x + w) * SS) - 1, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb):
        for dy in self._dev_rows(cy - ry, cy + ry):
            t = ((dy + 0.5) / SS - cy) / ry
            if abs(t) >= 1.0:
                continue
            half = rx * math.sqrt(1.0 - t * t)
            self._span(dy, int((cx - half) * SS),
                       int((cx + half) * SS) - 1, rgb)

    def rot_ellipse(self, cx, cy, rx, ry, deg, rgb):
        """Ellipse rotated by deg degrees (clockwise on screen)."""
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        reach = math.hypot(rx, ry)
        for dy in self._dev_rows(cy - reach, cy + reach):
            fy = (dy + 0.5) / SS - cy
            x = cx - reach
            run_start = None
            steps = int(2 * reach * SS)
            for s in range(steps + 1):
                fx = x + s / SS - cx
                u = fx * ca + fy * sa
                v = -fx * sa + fy * ca
                inside = (u / rx) ** 2 + (v / ry) ** 2 <= 1.0
                if inside and run_start is None:
                    run_start = s
                if not inside and run_start is not None:
                    self._span(dy, int((cx - reach) * SS) + run_start,
                               int((cx - reach) * SS) + s - 1, rgb)
                    run_start = None
            if run_start is not None:
                self._span(dy, int((cx - reach) * SS) + run_start,
                           int((cx - reach) * SS) + steps - 1, rgb)

    def poly(self, pts, rgb):
        """Filled polygon via even-odd scanline crossings."""
        ys = [p[1] for p in pts]
        for dy in self._dev_rows(min(ys), max(ys)):
            fy = (dy + 0.5) / SS
            hits = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= fy < y1) or (y1 <= fy < y0):
                    hits.append(x0 + (fy - y0) * (x1 - x0) / (y1 - y0))
            hits.sort()
            for i in range(0, len(hits) - 1, 2):
                self._span(dy, int(hits[i] * SS),
                           int(hits[i + 1] * SS) - 1, rgb)

    def capsule(self, x0, y0, x1, y1, r, rgb):
        """Thick stroke: circles stamped along the segment."""
        dist = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(dist / max(1.0, r * 0.35)))
        for i in range(n + 1):
            t = i / n
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                         r, r, rgb)

    def ring(self, cx, cy, rx, ry, width, rgb, deg=0):
        """Ellipse outline stamped as capsules along the rim."""
        steps = 90
        prev = None
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        for i in range(steps + 1):
            t = 2 * math.pi * i / steps
            u, v = rx * math.cos(t), ry * math.sin(t)
            p = (cx + u * ca - v * sa, cy + u * sa + v * ca)
            if prev is not None:
                self.capsule(prev[0], prev[1], p[0], p[1], width / 2, rgb)
            prev = p

    def blob(self, cx, cy, r, rgb, edge, rng, squash=0.82):
        """A puff of stuffing: clustered circles, edge pass then fill."""
        puffs = []
        for _ in range(7):
            ang = rng.uniform(0, 2 * math.pi)
            d = rng.uniform(0, r * 0.55)
            puffs.append((cx + d * math.cos(ang),
                          cy + d * math.sin(ang) * squash,
                          r * rng.uniform(0.42, 0.62)))
        puffs.append((cx, cy, r * 0.66))
        for (x, y, pr) in puffs:
            self.ellipse(x, y, pr + 2.5, (pr + 2.5) * squash, edge)
        for (x, y, pr) in puffs:
            self.ellipse(x, y, pr, pr * squash, rgb)
        for _ in range(2):
            gx = cx + rng.uniform(-0.4, 0.4) * r
            gy = cy + rng.uniform(-0.3, 0.3) * r
            self.capsule(gx - r * 0.18, gy, gx + r * 0.05,
                         gy + r * 0.16, 1.6, edge)

    # -- outlined composites --------------------------------------------
    def o_ellipse(self, cx, cy, rx, ry, rgb, w=4.0, ink=INK):
        self.ellipse(cx, cy, rx + w, ry + w, ink)
        self.ellipse(cx, cy, rx, ry, rgb)

    def o_rot(self, cx, cy, rx, ry, deg, rgb, w=4.0, ink=INK):
        self.rot_ellipse(cx, cy, rx + w, ry + w, deg, ink)
        self.rot_ellipse(cx, cy, rx, ry, deg, rgb)

    def o_poly(self, pts, rgb, w=4.0, ink=INK):
        self.poly(pts, rgb)
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]
            x1, y1 = pts[(i + 1) % n]
            self.capsule(x0, y0, x1, y1, w / 2, ink)

    def o_rect(self, x, y, w, h, rgb, lw=4.0, ink=INK, rad=0):
        if rad:
            self.round_rect(x - lw, y - lw, w + 2 * lw, h + 2 * lw,
                            rad + lw, ink)
            self.round_rect(x, y, w, h, rad, rgb)
        else:
            self.rect(x - lw, y - lw, w + 2 * lw, h + 2 * lw, ink)
            self.rect(x, y, w, h, rgb)

    def round_rect(self, x, y, w, h, rad, rgb):
        self.rect(x + rad, y, w - 2 * rad, h, rgb)
        self.rect(x, y + rad, w, h - 2 * rad, rgb)
        for (cx, cy) in ((x + rad, y + rad), (x + w - rad, y + rad),
                         (x + rad, y + h - rad),
                         (x + w - rad, y + h - rad)):
            self.ellipse(cx, cy, rad, rad, rgb)


# 5x7 bitmap font, only the glyphs the scene speaks ---------------------
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": [".....", ".....", ".....", ".....", ".....", ".....", "....."],
}


def draw_text(cv, text, cx, cy, scale, rgb):
    """Centered bitmap text; scale is final-image px per font pixel."""
    width = len(text) * 6 * scale - scale
    x = cx - width / 2
    y = cy - 3.5 * scale
    for ch in text:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "#":
                    cv.rect(x + col * scale, y + row * scale,
                            scale, scale, rgb)
        x += 6 * scale


# scene ------------------------------------------------------------------
def room(cv, rng):
    cv.rect(0, 0, OUT, 692, WALL)
    for _ in range(46):                      # faint wallpaper dots
        cv.ellipse(rng.uniform(0, OUT), rng.uniform(0, 660),
                   5, 5, WALL_DOT)
    cv.rect(0, 692, OUT, OUT - 692, FLOOR)
    for y in (752, 824, 908, 984):           # floorboards
        cv.rect(0, y, OUT, 3, FLOOR_LINE)
    cv.rect(0, 668, OUT, 24, CREAM)          # baseboard
    cv.rect(0, 668, OUT, 4, INK)
    # oval rug, two rings
    cv.o_ellipse(512, 908, 448, 104, RUG_RED, w=4)
    cv.ellipse(512, 908, 408, 86, RUG_CREAM)
    cv.ellipse(512, 908, 330, 64, RUG_RED)
    cv.ellipse(512, 908, 292, 52, RUG_CREAM)
    # crooked paw portrait, knocked askew by the incident
    cv.o_poly([(52, 228), (196, 196), (228, 392), (84, 424)],
              (146, 96, 58), w=5)
    cv.poly([(74, 244), (184, 218), (208, 378), (98, 404)],
            (196, 226, 222))
    cv.poly([(78, 330), (140, 272), (204, 318), (208, 378), (98, 404)],
            (140, 196, 140))
    cv.o_ellipse(168, 252, 17, 17, GOLD, w=3)
    cv.ellipse(138, 352, 26, 21, COAT_DEEP)
    for (tx, ty) in ((106, 326), (130, 314), (156, 316), (176, 330)):
        cv.ellipse(tx, ty, 10, 13, COAT_DEEP)
    # floor lamp, shade tilted in sympathy
    cv.capsule(928, 408, 928, 700, 5, INK)
    cv.o_ellipse(928, 706, 52, 13, (120, 78, 52), w=3.5)
    cv.o_poly([(878, 404), (906, 296), (972, 306), (992, 396)],
              (250, 214, 140), w=4.5)
    cv.ellipse(934, 356, 26, 26, (255, 236, 180))


def sofa(cv, rng):
    # legs
    for lx in (168, 826):
        cv.o_rect(lx, 716, 30, 58, (120, 78, 52), lw=3.5)
    # backrest
    cv.o_rect(138, 348, 748, 330, TEAL, lw=5, rad=64)
    cv.round_rect(168, 376, 688, 120, 48, TEAL_LITE)
    cv.round_rect(168, 440, 688, 56, 28, TEAL)
    # arms
    cv.o_rect(112, 452, 128, 296, TEAL_DARK, lw=5, rad=52)
    cv.o_rect(784, 452, 128, 296, TEAL_DARK, lw=5, rad=52)
    cv.round_rect(132, 470, 88, 60, 30, TEAL)
    cv.round_rect(804, 470, 88, 60, 30, TEAL)
    # left seat cushion: smugly intact
    cv.o_rect(246, 560, 262, 128, TEAL_LITE, lw=4.5, rad=34)
    cv.capsule(278, 596, 476, 596, 3, TEAL_DARK)
    # right seat cushion: the crime scene. Torn cover, stuffing erupting.
    cv.o_rect(522, 560, 262, 128, TEAL_DARK, lw=4.5, rad=34)
    cv.poly([(540, 688), (560, 596), (610, 640), (648, 584),
             (700, 636), (742, 592), (770, 688)], TEAL)
    for (fx, fy, fr) in ((586, 592, 52), (664, 566, 62),
                         (736, 596, 50), (628, 624, 46),
                         (706, 630, 44), (772, 616, 46)):
        cv.blob(fx, fy, fr, FLUFF, FLUFF_EDGE, rng)
    # deflated cushion cover draped over the left arm, zipper gaping
    cv.o_poly([(128, 470), (196, 452), (222, 560), (206, 742),
               (172, 700), (146, 748), (124, 600)], TEAL, w=4.5)
    cv.capsule(172, 500, 178, 668, 3, CREAM)
    for i in range(7):
        zy = 516 + i * 22
        cv.capsule(160, zy, 192, zy + 8, 2.2, CREAM)
    cv.o_rect(166, 664, 22, 30, (190, 196, 206), lw=3)
    # (evidence tag is tied on after the dog sits down: see exhibit_tag)


def dog(cv, rng):
    # tail thumping behind, tip cream
    cv.capsule(742, 792, 838, 664, 30, INK)
    cv.capsule(742, 792, 838, 664, 25, COAT)
    cv.capsule(806, 706, 838, 664, 24, CREAM)
    # haunches and seated body
    cv.o_ellipse(368, 796, 118, 128, COAT, w=5)
    cv.o_ellipse(656, 796, 118, 128, COAT, w=5)
    cv.o_ellipse(512, 730, 168, 196, COAT, w=5)
    # cream chest bib, wobbly edge
    cv.ellipse(512, 756, 92, 150, CREAM)
    cv.ellipse(452, 700, 40, 74, CREAM)
    cv.ellipse(574, 716, 38, 66, CREAM)
    # hind paws with toe beans, front and center
    for px in (356, 668):
        cv.o_ellipse(px, 918, 82, 40, COAT, w=4.5)
        cv.ellipse(px, 932, 34, 17, PINK)
        for tx in (-44, 0, 44):
            cv.ellipse(px + tx, 900, 15, 12, PINK)
    # one front leg planted straight: the picture of obedience
    cv.o_rect(420, 700, 66, 212, COAT, lw=4.5, rad=30)
    cv.o_ellipse(453, 922, 52, 34, COAT, w=4.5)
    for tx in (-22, 0, 22):
        cv.capsule(453 + tx, 906, 453 + tx, 928, 2.6, INK)
    # the other paw raised, sworn in, beans to the viewer
    cv.capsule(596, 706, 716, 624, 34, INK)
    cv.capsule(596, 706, 716, 624, 28, COAT)
    cv.o_ellipse(746, 592, 56, 62, COAT, w=4.5)
    cv.ellipse(746, 610, 32, 30, PINK)
    for (tx, ty) in ((710, 562), (738, 548), (768, 552), (788, 572)):
        cv.ellipse(tx, ty, 12, 15, PINK)
    # ears first so the head overlaps their tops
    cv.o_rot(356, 470, 52, 128, 10, COAT_DARK, w=5)
    cv.o_rot(668, 470, 52, 128, -10, COAT_DARK, w=5)
    cv.rot_ellipse(362, 492, 30, 92, 10, COAT_DEEP)
    cv.rot_ellipse(662, 492, 30, 92, -10, COAT_DEEP)
    # head
    cv.o_ellipse(512, 452, 172, 156, COAT, w=5)
    cv.ellipse(512, 372, 120, 62, COAT)
    # muzzle
    cv.o_ellipse(512, 540, 96, 74, CREAM, w=4)
    cv.o_ellipse(512, 506, 42, 30, (52, 36, 30), w=3.5)
    cv.ellipse(496, 494, 13, 8, (140, 116, 104))
    # mouth: small, tight, saying nothing; tongue escaping anyway
    cv.capsule(512, 536, 512, 556, 3, INK)
    cv.capsule(512, 556, 478, 570, 3.5, INK)
    cv.capsule(512, 556, 546, 570, 3.5, INK)
    cv.o_rot(548, 588, 20, 34, -8, PINK, w=3.5)
    cv.capsule(548, 566, 546, 606, 2.2, PINK_DEEP)
    # scrap of sofa fabric still in his mouth. He has never seen it.
    cv.o_poly([(420, 566), (478, 548), (492, 596), (452, 626),
               (416, 606)], TEAL, w=4)
    cv.capsule(432, 584, 466, 574, 2.4, CREAM)
    cv.capsule(440, 602, 468, 592, 2.4, CREAM)
    # blush: the only confession he will make
    cv.ellipse(392, 532, 34, 20, PINK)
    cv.ellipse(632, 532, 34, 20, PINK)
    # big innocent eyes, glancing sideways at the damage
    for ex in (440, 584):
        cv.o_ellipse(ex, 452, 42, 50, WHITE, w=4)
        cv.ellipse(ex + 13, 460, 21, 26, (74, 44, 28))
        cv.ellipse(ex + 13, 460, 11, 14, (30, 20, 16))
        cv.ellipse(ex + 20, 448, 7, 9, WHITE)
        cv.ellipse(ex + 4, 474, 4, 5, WHITE)
    # raised brows: who, me?
    cv.capsule(398, 384, 478, 368, 7, COAT_DEEP)
    cv.capsule(626, 384, 546, 368, 7, COAT_DEEP)
    # collar: a curved band stamped along the bottom of an ellipse
    prev = None
    for i in range(41):
        t = math.pi * (0.08 + 0.84 * i / 40)
        p = (512 + 124 * math.cos(t), 596 + 62 * math.sin(t))
        if prev is not None:
            cv.capsule(prev[0], prev[1], p[0], p[1], 17, INK)
        prev = p
    prev = None
    for i in range(41):
        t = math.pi * (0.08 + 0.84 * i / 40)
        p = (512 + 124 * math.cos(t), 596 + 62 * math.sin(t))
        if prev is not None:
            cv.capsule(prev[0], prev[1], p[0], p[1], 13, RED)
        prev = p
    cv.o_ellipse(512, 668, 27, 27, GOLD, w=3.5)
    cv.ellipse(512, 674, 11, 9, COAT_DEEP)
    for (tx, ty) in ((496, 660), (508, 654), (520, 656), (528, 664)):
        cv.ellipse(tx, ty, 4.5, 5.5, COAT_DEEP)
    # a wig of fluff he is definitely not wearing
    for (fx, fy, fr) in ((428, 316, 46), (500, 296, 54),
                         (566, 314, 42)):
        cv.blob(fx, fy, fr, FLUFF, FLUFF_EDGE, rng)
    cv.blob(556, 500, 20, FLUFF, FLUFF_EDGE, rng)   # one on the nose
    # halo, tilted at an angle no angel would sign off on
    cv.ring(606, 252, 88, 26, 13, INK, deg=-12)
    cv.ring(606, 252, 88, 26, 8, GOLD, deg=-12)
    for (sx, sy) in ((492, 214), (726, 300), (672, 196)):
        cv.poly([(sx, sy - 16), (sx + 4, sy - 4), (sx + 16, sy),
                 (sx + 4, sy + 4), (sx, sy + 16), (sx - 4, sy + 4),
                 (sx - 16, sy), (sx - 4, sy - 4)], GOLD)


def exhibit_tag(cv):
    """Evidence tag tied to the right sofa arm, drawn last so the
    defendant's tail cannot sit on the paperwork."""
    cv.capsule(846, 640, 866, 672, 2.5, INK)
    cv.o_rect(756, 668, 176, 48, CREAM, lw=3.5, rad=10)
    cv.o_ellipse(844, 680, 6, 6, WHITE, w=2.5)
    draw_text(cv, "EXHIBIT A", 844, 700, 3.05, RED)


def bubble(cv):
    # tail first, bubble body overlaps its base
    cv.o_poly([(612, 158), (668, 158), (626, 238)], WHITE, w=4.5)
    cv.rect(614, 146, 52, 16, WHITE)
    cv.o_rect(132, 32, 760, 142, WHITE, lw=5, rad=54)
    draw_text(cv, "IT WAS LIKE THIS", 512, 80, 6.9, INK)
    draw_text(cv, "WHEN I GOT HERE.", 512, 132, 6.9, INK)


def fluff_storm(cv, rng):
    # airborne evidence
    for (fx, fy, fr) in ((268, 318, 34), (764, 320, 38),
                         (330, 214, 24), (700, 206, 26),
                         (186, 438, 30), (852, 440, 32),
                         (880, 560, 36), (140, 596, 34)):
        cv.blob(fx, fy, fr, FLUFF, FLUFF_EDGE, rng)
    # drifts piled across the rug and floor
    for (fx, fy, fr) in ((150, 856, 52), (238, 822, 44),
                         (876, 828, 54), (796, 900, 48),
                         (196, 944, 58), (330, 972, 52),
                         (512, 982, 56), (700, 966, 54),
                         (858, 950, 58), (104, 958, 40),
                         (922, 972, 44), (404, 690, 30),
                         (648, 756, 28), (262, 716, 34),
                         (852, 752, 26), (168, 766, 30)):
        cv.blob(fx, fy, fr, FLUFF, FLUFF_EDGE, rng)


def render():
    rng = random.Random(48346)      # fixed seed: same crime every run
    cv = Canvas()
    room(cv, rng)
    sofa(cv, rng)
    dog(cv, rng)
    exhibit_tag(cv)
    bubble(cv)
    fluff_storm(cv, rng)
    # box downsample DEV -> OUT
    src = cv.px
    out = bytearray(OUT * OUT * 3)
    for y in range(OUT):
        row0 = (2 * y) * DEV * 3
        row1 = (2 * y + 1) * DEV * 3
        dst = y * OUT * 3
        for x in range(OUT):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            j = dst + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] +
                          src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] +
                          src[i1 + 2] + src[i1 + 5]) >> 2
    return bytes(out)


def png_bytes(rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)                       # filter: none
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    data = png_bytes(render())
    assert len(data) <= 1024 * 1024, "entry.png over the 1 MiB gate"
    for target in ("/output/entry.png", "output/entry.png"):
        try:
            folder = os.path.dirname(target)
            if folder:
                os.makedirs(folder, exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(data)
            os.chmod(target, 0o644)         # file only, never the folder
            print("wrote %s (%d bytes, %dx%d)"
                  % (target, len(data), OUT, OUT))
            return
        except OSError:
            continue
    raise SystemExit("no writable output location")


if __name__ == "__main__":
    main()
