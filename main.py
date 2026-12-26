#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot.

A focused octopus chef with a headband runs a busy ramen kitchen:
all eight arms work at once -- stirring, straining, ladling, chopping,
serving, seasoning, egg-placing and ticket-taking -- over a steaming
counter in warm lantern light.  Pure standard library: a small
scanline rasteriser renders the scene at 2x and box-downsamples it
to a 1024x1024 PNG written to /output/entry.png.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)


def blend(x, y, col, a):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        if a >= 255:
            buf[i], buf[i + 1], buf[i + 2] = col
        else:
            ia = 255 - a
            buf[i] = (col[0] * a + buf[i] * ia) // 255
            buf[i + 1] = (col[1] * a + buf[i + 1] * ia) // 255
            buf[i + 2] = (col[2] * a + buf[i + 2] * ia) // 255


def span(y, x0, x1, col, a=255):
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    j = (y * SW + x1 + 1) * 3
    if a >= 255:
        buf[i:j] = bytes(col) * (x1 - x0 + 1)
    else:
        seg = buf[i:j]
        for ch in range(3):
            table = _tables.get((col[ch], a))
            if table is None:
                ia = 255 - a
                table = bytes((col[ch] * a + v * ia) // 255 for v in range(256))
                _tables[(col[ch], a)] = table
            seg[ch::3] = seg[ch::3].translate(table)
        buf[i:j] = seg


_tables = {}


def rect(x, y, w, h, col, a=255):
    for yy in range(int(y * SS), int((y + h) * SS)):
        span(yy, int(x * SS), int((x + w) * SS) - 1, col, a)


def ellipse(cx, cy, rx, ry, col, a=255):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, int(cx - dx), int(cx + dx), col, a)


def circle(cx, cy, r, col, a=255):
    ellipse(cx, cy, r, r, col, a)


def polygon(pts, col, a=255):
    pts = [(x * SS, y * SS) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(yy, int(nodes[i]), int(nodes[i + 1]), col, a)


def capsule(x1, y1, x2, y2, r, col, a=255):
    """Thick line segment with round caps."""
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS / max(2, r * SS * 0.4)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, col, a)


def polyline(pts, r, col, a=255):
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, col, a)


def bez(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def curve(pts, r, col, a=255):
    """Smooth stroke through control points (Catmull-Rom-ish via beziers)."""
    if len(pts) < 3:
        polyline(pts, r, col, a)
        return
    ext = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(len(ext) - 3):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        polyline(bez(p1, c1, c2, p2, 24), r, col, a)


def tapered_curve(pts, r0, r1, col, a=255):
    """Stroke whose radius eases from r0 to r1 (tentacles)."""
    ext = [pts[0]] + list(pts) + [pts[-1]]
    path = []
    for i in range(len(ext) - 3):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        path.extend(bez(p1, c1, c2, p2, 30))
    n = len(path)
    for i, (x, y) in enumerate(path):
        t = i / max(1, n - 1)
        circle(x, y, r0 + (r1 - r0) * t, col, a)
    return path


def ring(cx, cy, r, wdt, col, a=255, a0=0, a1=360):
    steps = max(24, int(r * 2))
    pts = []
    for i in range(steps + 1):
        t = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    polyline(pts, wdt / 2, col, a)


# palette
INK = (58, 32, 28)
WALL_TOP = (74, 44, 40)
WALL_BOT = (122, 66, 44)
WOOD = (146, 92, 52)
WOOD_D = (104, 62, 36)
CREAM = (255, 240, 214)
CORAL = (238, 96, 78)
CORAL_D = (196, 66, 58)
CORAL_L = (255, 150, 122)
RED = (198, 40, 44)
GOLD = (250, 190, 84)


def background():
    for y in range(H):
        t = y / H
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t) for i in range(3))
        rect(0, y, W, 1, col)
    # warm radial glow behind the chef
    for r in range(560, 60, -22):
        ellipse(470, 430, r, r * 0.92, (255, 176, 92), 7)
    # wall planks
    for x in range(64, W, 128):
        rect(x, 0, 3, 760, (0, 0, 0), 36)
    # noren curtain across the top
    rect(0, 0, W, 26, WOOD_D)
    for i in range(5):
        x = 18 + i * 202
        rect(x, 26, 186, 118, (38, 84, 96))
        rect(x, 26, 186, 10, (30, 66, 76))
        # white ramen-bowl crest on each panel
        ring(x + 93, 74, 36, 7, CREAM, 235, 15, 165)
        capsule(x + 57, 74, x + 129, 74, 3.5, CREAM, 235)
        capsule(x + 72, 118, x + 114, 118, 3.5, CREAM, 235)
        curve([(x + 78, 58), (x + 70, 44), (x + 80, 34)], 3, CREAM, 200)
        curve([(x + 106, 58), (x + 98, 44), (x + 108, 34)], 3, CREAM, 200)
    # paper lanterns
    for cx, cy, r in ((120, 238, 52), (905, 226, 58), (512, 196, 40)):
        capsule(cx, 144, cx, cy - r, 3, INK)
        for rr in range(int(r * 2.1), int(r), -14):
            circle(cx, cy, rr, (255, 170, 80), 16)
        ellipse(cx, cy, r * 0.82, r, (250, 122, 62))
        ellipse(cx - r * 0.25, cy - r * 0.3, r * 0.4, r * 0.55, (255, 176, 96), 160)
        for k in (-0.55, -0.28, 0, 0.28, 0.55):
            curve([(cx + k * r * 0.82, cy - r * 0.92), (cx + k * r * 1.02, cy),
                   (cx + k * r * 0.82, cy + r * 0.92)], 2.2, (196, 74, 44), 170)
        rect(cx - 16, cy - r - 8, 32, 12, INK)
        rect(cx - 16, cy + r - 4, 32, 12, INK)
        # tassel
        polyline([(cx, cy + r + 8), (cx, cy + r + 34)], 3, GOLD)
        for dx in (-8, -4, 0, 4, 8):
            polyline([(cx, cy + r + 32), (cx + dx, cy + r + 58)], 2, GOLD)


def octopus_body():
    """Big coral head/body centre stage, headband, focused face."""
    cx, cy = 452, 452
    # soft shadow / rim light
    ellipse(cx + 10, cy + 16, 196, 212, (90, 34, 30), 120)
    # mantle: dome with slightly squashed cheeks
    ellipse(cx, cy, 192, 208, CORAL)
    ellipse(cx - 118, cy + 96, 86, 96, CORAL)
    ellipse(cx + 118, cy + 96, 86, 96, CORAL)
    rect(cx - 192, cy + 60, 384, 330, CORAL)
    # belly shading + highlight
    ellipse(cx, cy + 168, 168, 92, CORAL_D, 90)
    ellipse(cx - 78, cy - 96, 92, 118, CORAL_L, 120)
    ellipse(cx - 104, cy - 128, 42, 62, (255, 196, 168), 150)
    # spots
    for x, y, r in ((330, 330, 15), (372, 286, 10), (566, 318, 13),
                    (596, 392, 9), (316, 430, 10), (540, 262, 8)):
        circle(x, y, r, CORAL_D, 130)
    # chef coat collar at the base of the head
    polygon([(cx - 150, 640), (cx + 150, 640), (cx + 118, 716), (cx - 118, 716)], CREAM)
    polygon([(cx - 150, 640), (cx, 700), (cx - 60, 716), (cx - 118, 716)], (238, 220, 196))
    polyline([(cx - 150, 640), (cx, 700), (cx + 150, 640)], 5, (196, 170, 140))
    for dx in (-52, 52):
        circle(cx + dx, 688, 7, INK)
    # headband (hachimaki): white band, red disc, fluttering tails
    polygon([(cx - 196, 330), (cx + 196, 330), (cx + 188, 392), (cx - 188, 392)], CREAM)
    rect(cx - 196, 330, 392, 10, (238, 220, 196))
    rect(cx - 192, 380, 384, 12, (226, 204, 176))
    circle(cx, 361, 27, RED)
    circle(cx - 8, 352, 8, (232, 96, 88), 180)
    # knot + tails flying left (motion!)
    circle(cx - 196, 356, 20, CREAM)
    polygon([(cx - 206, 344), (cx - 322, 292), (cx - 306, 336), (cx - 338, 352),
             (cx - 214, 384)], CREAM)
    polygon([(cx - 200, 372), (cx - 300, 404), (cx - 276, 434), (cx - 318, 452),
             (cx - 196, 404)], (244, 228, 202))
    # face: brows angled in concentration, eyes locked on the bowls
    polyline([(352, 446), (408, 462)], 10, INK)
    polyline([(552, 446), (496, 462)], 10, INK)
    for ex in (386, 518):
        ellipse(ex, 492, 34, 40, (255, 252, 244))
        circle(ex + 10, 500, 17, INK)
        circle(ex + 16, 492, 6, (255, 255, 255))
    # determined little mouth, tongue of effort at the corner
    curve([(424, 574), (452, 588), (482, 574)], 7, INK)
    ellipse(486, 582, 13, 9, (244, 120, 130))
    # blush + sweat drops flying
    ellipse(336, 548, 30, 16, (244, 110, 96), 150)
    ellipse(572, 548, 30, 16, (244, 110, 96), 150)
    for x, y, s in ((238, 330, 15), (664, 306, 17), (700, 392, 12), (214, 430, 11)):
        polygon([(x, y - s * 1.5), (x + s * 0.75, y + s * 0.5), (x, y + s),
                 (x - s * 0.75, y + s * 0.5)], (168, 224, 248), 230)
        circle(x, y + s * 0.35, s * 0.62, (168, 224, 248), 230)


def kitchen():
    """Shelf with jars, menu tags, stove with the big broth pot, counter."""
    # shelf left with jars and stacked bowls
    rect(756, 452, 232, 14, WOOD_D)
    for x, col in ((778, (214, 84, 60)), (826, (240, 176, 76)), (874, (96, 160, 110))):
        rect(x, 398, 36, 54, col)
        rect(x - 3, 388, 42, 12, WOOD_D)
        ellipse(x + 18, 416, 10, 14, (255, 255, 255), 90)
    for k in range(3):
        ring(950, 444 - k * 13, 20, 6, (52, 96, 140), 255, 10, 170)
    # stove + big broth pot, left foreground
    rect(52, 716, 292, 74, (70, 62, 66))
    rect(52, 716, 292, 12, (96, 88, 92))
    for fx in (110, 198, 286):
        polygon([(fx - 16, 752), (fx, 724), (fx + 16, 752)], (250, 140, 52))
        polygon([(fx - 8, 752), (fx, 734), (fx + 8, 752)], GOLD)
    # pot body
    polygon([(66, 612), (330, 612), (312, 724), (84, 724)], (88, 94, 104))
    polygon([(66, 612), (150, 612), (138, 724), (84, 724)], (116, 124, 136))
    ellipse(198, 612, 132, 30, (62, 68, 78))
    ellipse(198, 610, 118, 24, (244, 166, 72))          # glowing broth
    ellipse(198, 608, 92, 17, (252, 196, 104))
    for x, y, r in ((140, 606, 12), (212, 616, 15), (262, 604, 10), (178, 600, 8)):
        circle(x, y, r, (255, 226, 160), 200)            # broth bubbles / oil
    capsule(66, 648, 40, 640, 9, (62, 68, 78))           # handles
    capsule(330, 648, 356, 640, 9, (62, 68, 78))
    # counter: top slab + wooden front with panels
    rect(0, 772, W, 34, (178, 118, 70))
    rect(0, 772, W, 8, (214, 156, 96))
    rect(0, 806, W, H - 806, WOOD)
    for x in range(0, W, 170):
        rect(x + 14, 828, 142, 160, WOOD_D, 110)
        rect(x + 24, 838, 122, 140, WOOD, 255)
    rect(0, 806, W, 6, WOOD_D)
    # red counter curtain strip with white dots
    rect(0, 966, W, 58, (170, 44, 46))
    for x in range(40, W, 84):
        circle(x, 995, 11, CREAM, 220)


def arm(pts, r0=24, r1=11):
    """One tentacle: dark under-stroke, coral body, pale suckers, curled tip."""
    tapered_curve(pts, r0 + 5, r1 + 4, CORAL_D)
    path = tapered_curve(pts, r0, r1, CORAL)
    tapered_curve([(x - r0 * 0.28, y - r0 * 0.3) for x, y in pts],
                  r0 * 0.42, r1 * 0.4, CORAL_L, 110)
    n = len(path)
    for i in range(14, n - 6, 11):
        x, y = path[i]
        t = i / n
        circle(x, y + (r0 + (r1 - r0) * t) * 0.45, 5.5 - 2.5 * t, (255, 205, 182), 220)
    return path[-1]


def steam(x, y, s=1.0, a=200):
    for dx, ph in ((-24, 0.0), (2, 0.55), (26, 1.1)):
        pts = [(x + dx + 9 * math.sin(k * 0.72 + ph), y - k * 19 * s)
               for k in range(6)]
        curve(pts, 5.5 * s, (255, 244, 228), int(a * 0.55))
        curve(pts, 2.6 * s, (255, 252, 244), int(a * 0.8))


def arms_left():
    # arm 1: stirring the big pot with a long spoon
    arm([(322, 736), (272, 652), (252, 566)])
    capsule(252, 566, 238, 602, 7, WOOD_D)               # spoon handle
    ellipse(236, 606, 20, 11, WOOD)
    # arm 2: lifting a noodle strainer, dripping, over the pot
    arm([(286, 606), (182, 500), (128, 424), (124, 362)])
    capsule(124, 362, 166, 406, 6, WOOD_D)
    ellipse(198, 430, 56, 20, (120, 128, 140))           # strainer basket
    ellipse(198, 422, 56, 20, (70, 76, 88))
    ellipse(198, 420, 48, 16, (250, 214, 140))           # noodles inside
    for dx in (-34, -16, 2, 20, 36):                    # noodle strands hanging
        curve([(198 + dx, 430), (194 + dx, 464), (202 + dx, 494)], 3.4, (250, 214, 140))
    for x, y in ((164, 514), (208, 530), (240, 508)):    # drips
        polygon([(x, y - 12), (x + 6, y + 4), (x, y + 9), (x - 6, y + 4)],
                (252, 206, 120), 235)
        circle(x, y + 3, 5, (252, 206, 120), 235)
    # arm 3: seasoning shaker over the first counter bowl
    arm([(340, 772), (362, 716), (388, 688)])
    polygon([(370, 640), (406, 640), (402, 690), (374, 690)], (214, 84, 60))
    rect(370, 628, 36, 14, (90, 90, 96))
    for x, y in ((380, 706), (394, 718), (368, 722), (406, 706), (388, 732)):
        circle(x, y, 3, (120, 200, 110))
    # arm 4: placing a halved egg, yolk up, over the second bowl
    arm([(540, 776), (566, 716), (574, 668)])
    ellipse(560, 652, 27, 20, (255, 250, 238))
    circle(560, 650, 11, (250, 168, 44))
    circle(556, 646, 4, (255, 206, 110))


def bowl(x, y, s=1.0, col=(52, 96, 140)):
    """Ramen bowl: foot, body, broth, noodle swirl, toppings."""
    ellipse(x, y + 44 * s, 34 * s, 9 * s, (40, 44, 56))
    polygon([(x - 78 * s, y), (x + 78 * s, y), (x + 46 * s, y + 42 * s),
             (x - 46 * s, y + 42 * s)], col)
    polygon([(x - 78 * s, y), (x - 30 * s, y), (x - 22 * s, y + 42 * s),
             (x - 46 * s, y + 42 * s)], (255, 255, 255), 46)
    ellipse(x, y, 78 * s, 19 * s, (255, 248, 232))
    ellipse(x, y, 68 * s, 15 * s, (246, 178, 84))
    for dx, dy, r in ((-30, -2, 17), (4, 3, 20), (36, -3, 15)):
        ring(x + dx * s, y + dy * s, r * s, 5 * s, (252, 222, 152), 255, 0, 330)
    # narutomaki slice + green onion rings + nori
    circle(x - 44 * s, y - 6 * s, 13 * s, (255, 250, 240))
    ring(x - 44 * s, y - 6 * s, 7 * s, 4 * s, (244, 120, 150), 255, 0, 300)
    for dx, dy in ((18, -8), (30, 2), (-8, -10)):
        ring(x + dx * s, y + dy * s, 5 * s, 3 * s, (92, 184, 96))
    polygon([(x + 44 * s, y - 34 * s), (x + 68 * s, y - 28 * s),
             (x + 60 * s, y + 2 * s), (x + 40 * s, y - 4 * s)], (34, 66, 54))


def arms_right():
    # arm 5: ladle pouring a golden broth arc into the third bowl
    arm([(612, 640), (712, 572), (796, 552)])
    capsule(796, 552, 846, 584, 6, WOOD_D)
    ellipse(860, 594, 26, 15, (120, 128, 140))
    ellipse(860, 588, 22, 11, (250, 196, 104))
    curve([(880, 600), (904, 618), (912, 642)], 8, (250, 196, 104), 230)
    curve([(872, 602), (892, 620), (898, 640)], 3.5, (255, 226, 160), 230)
    # arm 6: knife chopping green onions on a board, pieces flying
    rect(700, 748, 150, 18, (214, 172, 116))
    rect(700, 748, 150, 6, (232, 196, 142))
    for x, y in ((736, 742), (762, 736), (788, 744), (812, 738)):
        ring(x, y, 6, 3.5, (92, 184, 96))
    capsule(716, 744, 752, 740, 8, (92, 184, 96))
    arm([(648, 776), (716, 712), (762, 686)])
    polygon([(756, 692), (824, 664), (830, 682), (770, 706)], (206, 214, 224))
    capsule(756, 692, 734, 676, 8, WOOD_D)
    for x, y in ((796, 700), (822, 716), (772, 712)):
        ring(x, y, 5, 3, (120, 206, 118))
    # arm 7: serving a finished bowl out to the right, steam trailing
    arm([(630, 700), (760, 660), (872, 646)])
    bowl(918, 618, 0.92, RED)
    # arm 8: grabbing the next order ticket off the rail, top right
    arm([(596, 520), (700, 420), (792, 344), (838, 330)])
    rect(824, 268, 52, 74, (255, 250, 238))
    rect(824, 268, 52, 12, RED)
    for k in range(3):
        rect(836, 292 + k * 16, 28, 6, (120, 84, 58), 200)
    capsule(700, 262, 980, 262, 4, INK)                  # ticket rail
    for x in (716, 760, 924, 962):
        rect(x, 266, 34, 52, (246, 226, 186))
        rect(x, 266, 34, 9, (52, 96, 140))


def counter_bowls():
    bowl(426, 744, 1.0, (52, 96, 140))
    bowl(612, 744, 1.0, (38, 120, 110))


def customers():
    """Hungry cat customer right, crab helper left, counter sign."""
    # cat peeking up at the served bowl, paws on the counter edge
    cx, cy = 934, 872
    polygon([(cx - 62, cy - 58), (cx - 54, cy - 118), (cx - 14, cy - 80)], (96, 92, 104))
    polygon([(cx + 62, cy - 58), (cx + 54, cy - 118), (cx + 14, cy - 80)], (96, 92, 104))
    polygon([(cx - 52, cy - 70), (cx - 48, cy - 102), (cx - 24, cy - 78)], (244, 160, 170))
    polygon([(cx + 52, cy - 70), (cx + 48, cy - 102), (cx + 24, cy - 78)], (244, 160, 170))
    ellipse(cx, cy, 74, 66, (116, 110, 122))
    ellipse(cx, cy + 26, 44, 34, (232, 226, 220))
    for ex in (cx - 30, cx + 30):                        # eyes locked upward
        ellipse(ex, cy - 16, 15, 19, (255, 252, 244))
        circle(ex - 3, cy - 24, 8, INK)
        circle(ex - 6, cy - 28, 3, (255, 255, 255))
    polygon([(cx - 7, cy + 12), (cx + 7, cy + 12), (cx, cy + 21)], (226, 110, 130))
    curve([(cx, cy + 21), (cx - 12, cy + 32), (cx - 24, cy + 28)], 4, INK)
    curve([(cx, cy + 21), (cx + 12, cy + 32), (cx + 24, cy + 28)], 4, INK)
    polygon([(cx + 16, cy + 34), (cx + 26, cy + 34), (cx + 21, cy + 58)],
            (168, 224, 248), 220)                        # drool
    for sx in (-1, 1):                                   # whiskers
        for dy in (4, 16):
            polyline([(cx + sx * 40, cy + dy), (cx + sx * 84, cy + dy - 6)], 3,
                     (232, 226, 220), 200)
    ellipse(cx - 66, cy - 30, 20, 14, (232, 226, 220))   # paws up
    ellipse(cx + 62, cy - 38, 20, 14, (232, 226, 220))
    # crab helper bottom-left holding chopsticks, waiting for its bowl
    kx, ky = 104, 916
    ellipse(kx, ky, 56, 40, (226, 84, 62))
    ellipse(kx, ky + 12, 40, 26, (244, 130, 96))
    for sx in (-1, 1):
        capsule(kx + sx * 18, ky - 34, kx + sx * 24, ky - 62, 6, (226, 84, 62))
        circle(kx + sx * 25, ky - 68, 13, (255, 252, 244))
        circle(kx + sx * 25, ky - 70, 6, INK)
        circle(kx + sx * 72, ky - 26, 24, (226, 84, 62))  # claws
        polygon([(kx + sx * 72, ky - 50), (kx + sx * 96, ky - 66),
                 (kx + sx * 88, ky - 34)], (244, 130, 96))
        for k in range(3):
            polyline([(kx + sx * 48, ky + 22 + k * 4),
                      (kx + sx * (78 + k * 8), ky + 44 + k * 6)], 7, (196, 66, 58))
    curve([(kx - 16, ky + 2), (kx, ky + 12), (kx + 16, ky + 2)], 5, INK)
    capsule(kx + 88, ky - 60, kx + 128, ky - 96, 4, WOOD_D)   # chopsticks
    capsule(kx + 96, ky - 52, kx + 142, ky - 80, 4, WOOD_D)
    # wooden sign on the counter front: bowl mark + three stars
    rect(392, 856, 240, 84, (74, 46, 32))
    rect(402, 866, 220, 64, (246, 226, 186))
    ring(462, 892, 26, 6, RED, 255, 12, 168)
    capsule(436, 892, 488, 892, 4, RED)
    capsule(448, 922, 476, 922, 4, RED)
    for x in (530, 566, 602):
        polygon([(x, 880), (x + 7, 896), (x + 24, 897), (x + 11, 908),
                 (x + 15, 924), (x, 914), (x - 15, 924), (x - 11, 908),
                 (x - 24, 897), (x - 7, 896)], GOLD)


def finishing():
    """Motion lines, sparkles, chilli string, warm vignette."""
    for x, y, dx, dy in ((786, 306, -34, 14), (800, 344, -38, 4), (788, 380, -32, -8),
                         (852, 652, 30, -16), (862, 692, 34, -4)):
        polyline([(x, y), (x + dx, y + dy)], 4, (255, 226, 170), 200)
    for x, y, r in ((846, 540, 13), (978, 556, 10), (120, 300, 9), (688, 300, 9)):
        polygon([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
                 (x + r * 0.28, y + r * 0.28), (x, y + r), (x - r * 0.28, y + r * 0.28),
                 (x - r, y), (x - r * 0.28, y - r * 0.28)], (255, 226, 150), 235)
    # string of chillies + garlic on the left wall
    capsule(52, 452, 52, 586, 3, (90, 120, 70))
    for k in range(5):
        y = 470 + k * 28
        curve([(52, y), (66, y + 12), (60, y + 30)], 7, RED if k % 2 == 0 else (240, 232, 214))
    # vignette: darken corners in soft steps
    for i in range(9):
        a = 10 + i * 3
        rect(0, i * 7, W, 7, (30, 14, 10), a)
        rect(0, H - (i + 1) * 7, W, 7, (30, 14, 10), a)
        rect(i * 7, 0, 7, H, (30, 14, 10), a)
        rect(W - (i + 1) * 7, 0, 7, H, (30, 14, 10), a)


def save(path):
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * SW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            o = (y * W + x) * 3
            n = SS * SS
            out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
    raw = b"".join(b"\x00" + bytes(out[y * W * 3:(y + 1) * W * 3]) for y in range(H))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    octopus_body()
    kitchen()
    arms_left()
    arms_right()
    counter_bowls()
    steam(150, 592, 1.15, 190)
    steam(262, 592, 0.95, 170)
    steam(426, 726, 0.8, 200)
    steam(612, 726, 0.8, 200)
    steam(918, 600, 0.85, 200)
    customers()
    finishing()
    size = save(os.environ.get("ENTRY_OUT", "/output/entry.png"))
    print("wrote", size, "bytes")


if __name__ == "__main__":
    main()
