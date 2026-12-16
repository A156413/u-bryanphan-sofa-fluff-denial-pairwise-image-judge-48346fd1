#!/usr/bin/env python3
"""Sofa Fluff Denial: a golden retriever, sitting proudly amid exploded
sofa-cushion fluff, pretending nothing happened.

Pure-stdlib deterministic renderer: the scene is drawn with scanline
primitives on a 2x supersampled canvas, box-downsampled to 1024x1024 and
written as a PNG to /output/entry.png (falling back to ./output/entry.png
when /output is not writable, e.g. a local test run).
"""
import math
import os
import random
import struct
import zlib

SS = 2                 # supersampling factor
W = H = 1024           # final size
CW, CH = W * SS, H * SS

INK = (74, 44, 28)     # warm cartoon outline


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CH * 3)

    def _row(self, y, x0, x1, c):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, c):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self._row(yy, int(x * SS), int((x + w) * SS) - 1, c)

    def vgrad(self, x, y, w, h, top, bot):
        steps = int(h * SS)
        for i in range(steps):
            t = i / max(1, steps - 1)
            c = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
            self._row(int(y * SS) + i, int(x * SS), int((x + w) * SS) - 1, c)

    def ellipse(self, cx, cy, rx, ry, c, rot=0.0):
        if rot == 0.0:
            for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
                t = ((yy / SS) - cy) / ry
                if abs(t) > 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self._row(yy, int((cx - dx) * SS), int((cx + dx) * SS), c)
            return
        # rotated: stamp along the major axis with shrinking discs
        ca, sa = math.cos(rot), math.sin(rot)
        n = max(8, int(rx * SS / 2))
        for i in range(n + 1):
            t = -1 + 2 * i / n
            r = ry * math.sqrt(max(0.0, 1 - t * t))
            self.ellipse(cx + rx * t * ca, cy + rx * t * sa, r, r, c)

    def poly(self, pts, c):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for a, b in zip(xs[::2], xs[1::2]):
                self._row(yy, int(a), int(b), c)

    def line(self, x1, y1, x2, y2, w, c):
        dist = math.hypot(x2 - x1, y2 - y1)
        n = max(2, int(dist * SS / max(1.0, w * SS / 3)))
        for i in range(n + 1):
            t = i / n
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, w / 2, c)

    def path(self, pts, w, c, close=False):
        seq = pts + [pts[0]] if close else pts
        for (x1, y1), (x2, y2) in zip(seq, seq[1:]):
            self.line(x1, y1, x2, y2, w, c)

    def arc(self, cx, cy, rx, ry, a0, a1, w, c):
        n = max(8, int(abs(a1 - a0) * max(rx, ry) / 4))
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
                cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
        self.path(pts, w, c)

    def rrect(self, x, y, w, h, r, c, outline=0):
        if outline:
            self.rrect(x - outline, y - outline, w + 2 * outline,
                       h + 2 * outline, r + outline, INK)
        self.rect(x + r, y, w - 2 * r, h, c)
        self.rect(x, y + r, w, h - 2 * r, c)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.ellipse(cx, cy, r, r, c)

    def blob(self, cx, cy, rx, ry, c, outline=0, wobble=0.0, seed=0, rot=0.0):
        """Organic closed shape: radius modulated by a few harmonics."""
        rng = random.Random(seed)
        harm = [(rng.uniform(0.4, 1.0), rng.uniform(0, 6.28), k)
                for k in (2, 3, 5)]
        pts = []
        for i in range(72):
            a = i / 72 * 2 * math.pi
            m = 1 + wobble * sum(s * math.sin(k * a + p) for s, p, k in harm) / 2.4
            px, py = rx * m * math.cos(a), ry * m * math.sin(a)
            ca, sa = math.cos(rot), math.sin(rot)
            pts.append((cx + px * ca - py * sa, cy + px * sa + py * ca))
        if outline:
            self.path(pts, outline * 2, INK, close=True)
        self.poly(pts, c)
        return pts


# ---------------------------------------------------------------- fluff
def puff(cv, cx, cy, r, seed, shade=True):
    """One cloud of cushion stuffing: shaded lobes with a soft outline."""
    rng = random.Random(seed)
    lobes = [(0, 0, 1.0), (-0.62, 0.18, 0.66), (0.62, 0.15, 0.7),
             (-0.3, -0.42, 0.62), (0.34, -0.4, 0.66), (0.05, 0.42, 0.72)]
    if shade:
        for dx, dy, s in lobes:
            cv.ellipse(cx + dx * r, cy + dy * r + r * 0.16,
                       r * s, r * s * 0.82, (196, 205, 224))
    for dx, dy, s in lobes:
        jx, jy = rng.uniform(-0.05, 0.05) * r, rng.uniform(-0.05, 0.05) * r
        cv.ellipse(cx + dx * r + jx, cy + dy * r + jy,
                   r * s, r * s * 0.84, (252, 250, 244))
    # a couple of inner curls so it reads as stuffing, not snow
    for k in range(2):
        a = rng.uniform(0, 6.28)
        cv.arc(cx + math.cos(a) * r * 0.35, cy + math.sin(a) * r * 0.28,
               r * 0.3, r * 0.2, a, a + 3.6, max(2.0, r * 0.07),
               (214, 220, 236))


# ---------------------------------------------------------------- text
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def text(cv, s, cx, cy, scale, c):
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    cv.rrect(x + gx * scale, cy + gy * scale,
                             scale * 1.06, scale * 1.06, scale * 0.32, c)
        x += 6 * scale


# ---------------------------------------------------------------- scene
def room(cv):
    cv.vgrad(0, 0, 1024, 700, (250, 226, 190), (244, 199, 152))
    # wallpaper dots
    for gy in range(40, 680, 92):
        for gx in range(46 + (gy // 92 % 2) * 46, 1024, 92):
            cv.ellipse(gx, gy, 5, 5, (240, 208, 164))
    # floor + rug
    cv.vgrad(0, 700, 1024, 324, (176, 118, 76), (140, 88, 54))
    for i in range(6):
        cv.line(0, 742 + i * 52, 1024, 742 + i * 52, 3, (150, 98, 62))
    cv.ellipse(512, 905, 470, 118, (164, 62, 58))
    cv.ellipse(512, 905, 430, 100, (188, 78, 66))
    cv.ellipse(512, 905, 356, 78, (214, 120, 92))
    # crooked picture frame, knocked askew by the "accident"
    cv.poly([(66, 238), (262, 214), (282, 388), (86, 412)], INK)
    cv.poly([(78, 248), (254, 227), (271, 376), (96, 399)], (255, 244, 214))
    cv.poly([(108, 378), (168, 288), (212, 343), (240, 298), (264, 368)],
            (126, 178, 150))
    cv.ellipse(232, 262, 20, 20, (250, 196, 84))
    # window light, right
    cv.poly([(790, 60), (968, 60), (968, 330), (790, 330)], INK)
    cv.poly([(802, 72), (956, 72), (956, 318), (802, 318)], (196, 228, 240))
    cv.line(879, 72, 879, 318, 10, INK)
    cv.line(802, 195, 956, 195, 10, INK)
    cv.ellipse(905, 120, 30, 30, (255, 220, 120))
    cv.poly([(790, 60), (838, 60), (824, 330), (790, 330)], (198, 84, 76))
    cv.poly([(968, 60), (922, 60), (936, 330), (968, 330)], (198, 84, 76))


def sofa(cv):
    teal, dark, light = (52, 128, 132), (36, 98, 104), (86, 160, 162)
    # backrest
    cv.rrect(150, 360, 724, 330, 56, dark, outline=7)
    cv.rrect(172, 382, 680, 290, 44, teal)
    # back cushions: left intact, right burst open
    cv.rrect(196, 404, 300, 220, 40, light, outline=6)
    cv.rrect(528, 404, 300, 220, 40, light, outline=6)
    for bx, by in ((346, 514),):
        cv.ellipse(bx, by, 13, 13, dark)
        cv.ellipse(bx, by, 6, 6, INK)
    cv.blob(268, 470, 58, 44, (24, 62, 68), outline=5, wobble=0.36, seed=8)
    puff(cv, 262, 452, 40, seed=110)
    puff(cv, 306, 486, 34, seed=111)
    # the burst: torn hole with stuffing erupting from the right cushion
    cv.blob(686, 500, 132, 104, (24, 62, 68), outline=5, wobble=0.32, seed=7)
    for i, (fx, fy, fr) in enumerate(((612, 452, 56), (700, 418, 66),
                                      (772, 478, 60), (668, 528, 62),
                                      (740, 556, 50), (600, 536, 46),
                                      (812, 420, 44))):
        puff(cv, fx, fy, fr, seed=100 + i)
    # torn fabric flaps curling back from the hole
    for pts in ([(586, 452), (540, 402), (596, 416)],
                [(762, 448), (818, 408), (786, 474)],
                [(640, 596), (612, 652), (676, 620)]):
        cv.poly(pts, dark)
        cv.path(pts + [pts[0]], 5, INK)
    # exposed springs bouncing out of the seat
    for sx, ph in ((640, 0.0), (742, 1.4)):
        pts = [(sx + 26 * math.sin(ph + t * 9), 652 - t * 130)
               for t in [i / 40 for i in range(41)]]
        cv.path(pts, 10, (70, 78, 92))
        cv.path(pts, 4, (170, 180, 196))
    # seat base + arms
    cv.rrect(150, 612, 724, 150, 40, dark, outline=7)
    cv.rrect(172, 626, 680, 66, 30, teal)
    cv.rrect(108, 486, 128, 286, 52, teal, outline=7)
    cv.rrect(788, 486, 128, 286, 52, teal, outline=7)
    cv.ellipse(172, 540, 40, 30, light)
    cv.ellipse(852, 540, 40, 30, light)
    # little wooden feet
    for fx in (196, 800):
        cv.poly([(fx, 758), (fx + 34, 758), (fx + 28, 800), (fx + 6, 800)],
                (110, 70, 42))
    # a second cushion, disembowelled on the floor at left
    cv.blob(196, 842, 128, 62, light, outline=6, wobble=0.14, seed=11,
            rot=-0.1)
    cv.blob(214, 830, 66, 34, (24, 62, 68), wobble=0.4, seed=12, rot=-0.1)
    # the emptied cushion cover, draped deflated over the left arm like a
    # shed skin, zipper gaping -- Exhibit B
    cv.poly([(118, 512), (196, 478), (238, 520), (226, 664), (186, 700),
             (150, 652), (128, 700), (104, 640)], light)
    cv.path([(118, 512), (196, 478), (238, 520), (226, 664), (186, 700),
             (150, 652), (128, 700), (104, 640)], 6, INK, close=True)
    for i in range(7):  # zipper teeth down the drape
        zy = 540 + i * 20
        cv.line(168, zy, 184, zy + 8, 5, (220, 224, 232))
        cv.line(184, zy, 168, zy + 8, 5, (220, 224, 232))
    cv.ellipse(176, 528, 10, 14, (170, 180, 196))  # zipper pull
    cv.arc(176, 528, 10, 14, 0, 6.29, 4, INK)
    puff(cv, 200, 812, 44, seed=120)
    puff(cv, 262, 838, 36, seed=121)
    puff(cv, 140, 846, 34, seed=122)


def dog(cv):
    gold, deep, cream = (232, 168, 84), (198, 128, 52), (252, 226, 176)
    # tail sweeping out to the right, feathered, mid-wag
    cv.blob(756, 856, 128, 44, deep, outline=6, wobble=0.18, seed=21,
            rot=-0.32)
    cv.blob(770, 846, 104, 32, gold, wobble=0.2, seed=22, rot=-0.32)
    for i in range(3):
        cv.arc(724 + i * 44, 838 - i * 16, 34, 16, 3.4, 5.6, 5, deep)
    for r_ in (46, 72):  # tail-wag motion arcs: thrilled, not guilty
        cv.arc(806, 800, r_, r_ * 0.62, -0.9, 0.5, 6, (196, 150, 104))
    # haunches
    cv.blob(356, 812, 104, 118, gold, outline=7, wobble=0.1, seed=23)
    cv.blob(668, 812, 104, 118, gold, outline=7, wobble=0.1, seed=24)
    cv.blob(352, 820, 70, 84, (240, 184, 102), wobble=0.12, seed=25)
    cv.blob(672, 820, 70, 84, (240, 184, 102), wobble=0.12, seed=26)
    # torso, chest held high and proud
    cv.blob(512, 690, 168, 212, gold, outline=7, wobble=0.06, seed=27)
    cv.blob(512, 716, 104, 168, cream, wobble=0.16, seed=28)
    for i in range(4):  # chest feathering
        cv.arc(470 + (i % 2) * 84, 640 + i * 62, 40, 24, 0.3, 2.8, 5,
               (236, 196, 130))
    # front legs planted straight and proper, like a good boy
    for lx in (446,):
        cv.rrect(lx - 34, 724, 68, 196, 32, gold, outline=6)
        cv.ellipse(lx, 924, 52, 30, cream)
        cv.path([(lx - 52, 924), (lx - 40, 898), (lx + 40, 898),
                 (lx + 52, 924), (lx + 40, 946), (lx - 40, 946)], 6, INK,
                close=True)
        for tx in (-18, 18):
            cv.line(lx + tx, 916, lx + tx, 940, 5, INK)
    # right foreleg raised paw-out in a solemn oath: "I swear, not me."
    cv.line(600, 780, 692, 668, 80, INK)    # outlined leg, darker than torso
    cv.line(600, 780, 692, 668, 64, (240, 184, 102))
    cv.ellipse(716, 632, 56, 62, cream)               # paw facing viewer
    cv.arc(716, 632, 56, 62, 0, 6.29, 7, INK)
    cv.ellipse(716, 656, 24, 19, (232, 138, 138))     # main pad
    for tx, ty in ((-34, 606), (-12, 592), (12, 592), (34, 606)):
        cv.ellipse(716 + tx, ty, 10, 13, (232, 138, 138))  # toe beans
    # hind paws peeking out at the sides
    for px, flip in ((300, -1), (724, 1)):
        cv.ellipse(px, 930, 62, 30, cream)
        cv.arc(px, 930, 62, 30, 0, 6.29, 6, INK)
        for tx in (-24, 0, 24):
            cv.line(px + tx, 918, px + tx, 942, 5, INK)
    # ears: long, floppy, darker gold, framing the face
    cv.blob(366, 420, 62, 128, deep, outline=7, wobble=0.14, seed=31,
            rot=0.16)
    cv.blob(658, 420, 62, 128, deep, outline=7, wobble=0.14, seed=32,
            rot=-0.16)
    cv.blob(374, 436, 36, 92, (214, 150, 72), wobble=0.16, seed=33, rot=0.16)
    cv.blob(650, 436, 36, 92, (214, 150, 72), wobble=0.16, seed=34, rot=-0.16)
    # head, chin up
    cv.blob(512, 408, 162, 148, gold, outline=7, wobble=0.05, seed=35)
    cv.blob(512, 372, 128, 104, (240, 184, 102), wobble=0.06, seed=36)
    # cheek fluff
    cv.blob(392, 486, 62, 54, cream, wobble=0.22, seed=37)
    cv.blob(632, 486, 62, 54, cream, wobble=0.22, seed=38)
    cv.ellipse(414, 500, 30, 17, (246, 176, 150))  # blush: caught, glowing
    cv.ellipse(610, 500, 30, 17, (246, 176, 150))
    # muzzle
    cv.blob(512, 486, 92, 66, cream, outline=6, wobble=0.08, seed=39)
    cv.ellipse(512, 452, 42, 30, (58, 38, 34))          # nose
    cv.ellipse(496, 442, 14, 9, (150, 116, 104))        # nose shine
    cv.line(512, 480, 512, 502, 6, INK)
    # the smirk: one corner lifted, pure denial
    cv.arc(486, 492, 30, 20, 0.2, 2.4, 7, INK)
    cv.arc(540, 490, 30, 22, 0.7, 3.0, 7, INK)
    cv.line(566, 498, 584, 486, 7, INK)
    # tiny tongue tip poking out the other corner, concentrating hard
    cv.blob(452, 512, 17, 22, (240, 128, 140), outline=5, wobble=0.1, seed=41)
    cv.line(452, 498, 452, 524, 4, (206, 92, 108))
    # eyes glancing sideways, away from the evidence
    for ex in (448, 576):
        cv.ellipse(ex, 392, 30, 34, (255, 252, 246))
        cv.arc(ex, 392, 30, 34, 0, 6.29, 6, INK)
        cv.ellipse(ex - 13, 384, 15, 17, (52, 34, 26))  # pupil, hard left
        cv.ellipse(ex - 18, 377, 5, 6, (255, 255, 255))
        cv.arc(ex, 366, 32, 20, 3.5, 5.9, 8, INK)       # heavy innocent lid
    # eyebrows raised to maximum innocence
    cv.arc(448, 318, 40, 22, 3.6, 5.8, 9, deep)   # one brow higher: who, ME?
    cv.arc(576, 338, 40, 22, 3.6, 5.8, 9, deep)
    # forehead wrinkles of concern (for the sofa, obviously)
    cv.arc(512, 318, 52, 20, 3.7, 5.7, 5, deep)
    cv.poly([(578, 500), (624, 486), (612, 528), (584, 524)], (52, 128, 132))
    cv.path([(578, 500), (624, 486), (612, 528), (584, 524)], 5, INK, close=True)
    # red collar with a gold tag
    cv.arc(512, 528, 118, 62, 0.25, 2.9, 30, (192, 52, 48))
    cv.arc(512, 528, 118, 62, 0.25, 2.9, 30, (192, 52, 48))
    cv.ellipse(512, 592, 24, 24, (246, 196, 84))
    cv.arc(512, 592, 24, 24, 0, 6.29, 5, INK)
    cv.ellipse(512, 592, 9, 9, (214, 158, 52))
    # evidence: a puff of fluff worn as a hat, under the halo
    puff(cv, 428, 262, 40, seed=140)
    # a tilted angel halo, worn with total sincerity, plus proud sparkles
    cv.arc(524, 240, 96, 23, 0, 6.29, 19, (198, 140, 44))
    cv.arc(524, 240, 96, 23, 0, 6.29, 12, (252, 214, 110))
    cv.arc(524, 234, 96, 23, 3.4, 5.6, 5, (255, 240, 180))
    for sx, sy, sr in ((372, 212, 17), (664, 196, 14), (700, 282, 11)):
        cv.poly([(sx, sy - sr), (sx + sr * 0.28, sy - sr * 0.28),
                 (sx + sr, sy), (sx + sr * 0.28, sy + sr * 0.28),
                 (sx, sy + sr), (sx - sr * 0.28, sy + sr * 0.28),
                 (sx - sr, sy), (sx - sr * 0.28, sy - sr * 0.28)],
                (250, 204, 92))
    puff(cv, 556, 436, 17, seed=143)  # one wisp still stuck to the nose
    puff(cv, 650, 330, 30, seed=141)
    puff(cv, 408, 566, 26, seed=142)


def scatter(cv):
    rng = random.Random(99)
    # fluff drifts on the floor around the scene of the crime
    floor = [(120, 940, 40), (250, 972, 48), (420, 978, 42), (640, 976, 50),
             (830, 962, 46), (946, 920, 40), (880, 852, 38), (150, 770, 34),
             (900, 770, 36), (330, 906, 30), (712, 910, 32)]
    for i, (x, y, r) in enumerate(floor):
        puff(cv, x, y, r, seed=200 + i)
    # fluff still airborne, drifting down
    air = [(238, 330, 30), (330, 238, 24), (700, 250, 28), (820, 380, 32),
           (150, 520, 26), (890, 560, 28), (610, 150, 22), (420, 120, 20)]
    for i, (x, y, r) in enumerate(air):
        puff(cv, x, y, r, seed=240 + i)
    # tiny stray wisps everywhere
    for i in range(46):
        x, y = rng.uniform(40, 984), rng.uniform(90, 990)
        r = rng.uniform(6, 15)
        cv.ellipse(x, y, r, r * 0.7, (252, 250, 244))
    # two sofa buttons, launched
    for bx, by in ((300, 430), (742, 330)):
        cv.ellipse(bx, by, 13, 13, (36, 98, 104))
        cv.arc(bx, by, 13, 13, 0, 6.29, 4, INK)
        for dx, dy in ((-4, -4), (4, -4), (-4, 4), (4, 4)):
            cv.ellipse(bx + dx, by + dy, 2.4, 2.4, INK)
        cv.arc(bx - 34, by + 26, 30, 18, 4.2, 5.8, 4, (196, 160, 120))


def bubble(cv):
    # speech bubble, top centre-left, tail pointing at the accused
    cv.poly([(470, 196), (420, 268), (512, 210)], (255, 255, 252))
    cv.path([(470, 196), (420, 268), (512, 210)], 6, INK)
    cv.rrect(212, 44, 600, 158, 46, (255, 255, 252), outline=7)
    text(cv, "IT WAS LIKE THIS", 512, 76, 5.6, (58, 38, 30))
    text(cv, "WHEN I GOT HERE.", 512, 132, 5.6, (58, 38, 30))


def render():
    cv = Canvas()
    room(cv)
    sofa(cv)
    scatter(cv)
    dog(cv)
    bubble(cv)
    # box downsample SSxSS -> 1024x1024
    out = bytearray(W * H * 3)
    src = cv.px
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                i = ((y * SS + dy) * CW + x * SS) * 3
                for dx in range(SS):
                    j = i + dx * 3
                    r += src[j]
                    g += src[j + 1]
                    b += src[j + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
    return bytes(out)


def png_bytes(rgb):
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3]
                   for y in range(H))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    data = png_bytes(render())
    for folder in ("/output", os.path.join(os.getcwd(), "output")):
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "entry.png")
            with open(path, "wb") as fh:
                fh.write(data)
            os.chmod(path, 0o644)
            print(f"wrote {path} ({len(data)} bytes, {W}x{H})")
            return
        except OSError:
            continue
    raise SystemExit("no writable output folder")


if __name__ == "__main__":
    main()
