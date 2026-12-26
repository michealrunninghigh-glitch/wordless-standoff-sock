#!/usr/bin/env python3
"""Wordless standoff: a robot vacuum vs one stubborn sock.

Pure-standard-library cartoon renderer. Draws at 2x and box-downsamples
to a deterministic 1024x1024 PNG in $MAKEFUN_OUTPUT_DIR (default /output).
No text anywhere in the picture.
"""
import math
import os
import struct
import zlib

SS = 2
W = 1024
H = 1024


def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def set(self, x, y, col, alpha=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.px[i], self.px[i + 1], self.px[i + 2] = col
            else:
                a = alpha
                self.px[i] = int(self.px[i] * (1 - a) + col[0] * a)
                self.px[i + 1] = int(self.px[i + 1] * (1 - a) + col[1] * a)
                self.px[i + 2] = int(self.px[i + 2] * (1 - a) + col[2] * a)

    def vgrad(self, x0, y0, x1, y1, top, bot):
        x0, y0, x1, y1 = int(x0 * SS), int(y0 * SS), int(x1 * SS), int(y1 * SS)
        span = max(1, y1 - y0)
        for y in range(max(0, y0), min(self.h, y1)):
            col = mix(top, bot, (y - y0) / span)
            row = y * self.w * 3
            seg = bytes(col) * (min(self.w, x1) - max(0, x0))
            start = row + max(0, x0) * 3
            self.px[start:start + len(seg)] = seg

    def rect(self, x0, y0, x1, y1, col, alpha=1.0):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry) + 1
        for y in range(max(0, y0), min(self.h, y1)):
            t = (y - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(max(0.0, 1 - t * t))
            xa, xb = int(cx - dx), int(cx + dx)
            if alpha >= 1.0:
                xa2, xb2 = max(0, xa), min(self.w, xb)
                if xb2 > xa2:
                    i = (y * self.w + xa2) * 3
                    seg = bytes(col) * (xb2 - xa2)
                    self.px[i:i + len(seg)] = seg
            else:
                for x in range(max(0, xa), min(self.w, xb)):
                    self.set(x, y, col, alpha)

    def ring(self, cx, cy, rx, ry, width, col, alpha=1.0, a0=0.0, a1=360.0):
        steps = max(24, int(abs(a1 - a0) * 2))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            x = cx + rx * math.cos(a)
            y = cy + ry * math.sin(a)
            self.ellipse(x, y, width / 2, width / 2, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(pts)
        for y in range(max(0, y0), min(self.h, y1)):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    nodes.append(x1 + (yc - y1p) / (y2p - y1p) * (x2 - x1))
            nodes.sort()
            for k in range(0, len(nodes) - 1, 2):
                xa, xb = int(nodes[k]), int(nodes[k + 1])
                if alpha >= 1.0:
                    xa2, xb2 = max(0, xa), min(self.w, xb)
                    if xb2 > xa2:
                        i = (y * self.w + xa2) * 3
                        seg = bytes(col) * (xb2 - xa2)
                        self.px[i:i + len(seg)] = seg
                else:
                    for x in range(max(0, xa), min(self.w, xb)):
                        self.set(x, y, col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=1.0):
        # capsule via sampled discs
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist * SS / max(1.0, width * SS * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2, width / 2, col, alpha)

    def polyline(self, pts, width, col, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, col, alpha)


def bez(p0, p1, p2, p3, n=28):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def shape(*segs):
    pts = []
    for s in segs:
        pts.extend(s[:-1] if pts else s)
    return pts


def write_png(path, cv):
    # box downsample SSxSS -> W x H
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * cv.w + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += cv.px[i]
                    g += cv.px[i + 1]
                    b += cv.px[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


INK = hx("#3a2418")
CREAM = hx("#fff3d6")


def dust_puff(cv, cx, cy, r, col, alpha=0.85):
    for dx, dy, rr in [(-0.7, 0.15, 0.62), (0, -0.25, 0.85), (0.75, 0.1, 0.6),
                       (-0.25, 0.35, 0.7), (0.4, 0.38, 0.55)]:
        cv.ellipse(cx + dx * r, cy + dy * r, rr * r, rr * r * 0.78, col, alpha)


def draw_room(cv, variant):
    sil = variant == 3
    if sil:
        cv.vgrad(0, 0, W, 640, hx("#f7b733"), hx("#e2642e"))
        cv.ellipse(512, 470, 330, 330, hx("#ffd97a"))
        cv.ellipse(512, 470, 292, 292, hx("#ffe9a8"))
    else:
        cv.vgrad(0, 0, W, 590, hx("#f6ddae"), hx("#eebd84"))
        # window with blinds + high-noon sun
        cv.rect(372, 52, 652, 392, hx("#8a5a34"))
        cv.rect(390, 70, 634, 374, hx("#ffe6a3"))
        cv.ellipse(512, 190, 86, 86, hx("#fff3b0"))
        for i in range(7):
            y = 92 + i * 40
            cv.rect(390, y, 634, y + 13, hx("#d99a55"), 0.75)
        cv.rect(502, 70, 522, 374, hx("#8a5a34"))
        # crooked picture (a tiny desert scene, no words) + cactus on sill
        cv.poly([(96, 120), (268, 96), (282, 238), (110, 262)], hx("#7a4a28"))
        cv.poly([(112, 132), (254, 112), (266, 226), (124, 246)], hx("#f2c879"))
        cv.ellipse(190, 168, 34, 34, hx("#e8843c"))
        cv.poly([(112, 232), (180, 188), (238, 220), (266, 226), (124, 246)],
                hx("#b45f35"))
        cv.poly([(700, 330), (748, 330), (740, 392), (708, 392)], hx("#b4522e"))
        cv.line(724, 332, 724, 262, 26, hx("#3f7d4e"))
        cv.line(724, 300, 692, 300, 18, hx("#3f7d4e"))
        cv.line(692, 300, 692, 272, 18, hx("#3f7d4e"))
        cv.line(724, 286, 756, 286, 18, hx("#3f7d4e"))
        cv.line(756, 286, 756, 256, 18, hx("#3f7d4e"))
        # sofa back behind the rug
        cv.rect(36, 452, 988, 612, hx("#7d8f6a"))
        cv.rect(36, 452, 988, 492, hx("#93a67e"))
        for x in (300, 512, 724):
            cv.line(x, 470, x, 600, 7, hx("#66775a"), 0.8)
        cv.ellipse(120, 520, 92, 66, hx("#a3b48c"))
        cv.ellipse(904, 520, 92, 66, hx("#a3b48c"))
        cv.rect(788, 512, 866, 568, hx("#c96f4a"))
        cv.rect(158, 512, 236, 568, hx("#d9a441"))
        # wall clock, hands at high noon (no numerals)
        cv.ellipse(862, 168, 62, 62, hx("#7a4a28"))
        cv.ellipse(862, 168, 52, 52, CREAM)
        cv.line(862, 168, 862, 126, 8, INK)
        cv.line(862, 168, 850, 138, 9, INK)
        cv.ellipse(862, 168, 7, 7, hx("#b23a2e"))
    # floorboards
    cv.vgrad(0, 590, W, H, hx("#a96a3c"), hx("#7c4a26"))
    for i in range(-4, 9):
        cv.line(512 + i * 46, 590, 512 + i * 190, 1024, 5, hx("#6e3f20"), 0.55)
    for y in (660, 760, 890):
        cv.line(0, y, W, y, 4, hx("#6e3f20"), 0.35)
    # sun rays onto the rug
    if not sil:
        cv.poly([(420, 374), (604, 374), (800, 900), (224, 900)],
                hx("#fff0b8"), 0.20)
    # rug: layered trapezoid with border + diamonds + fringe
    rug = [(176, 618), (848, 618), (986, 986), (38, 986)]
    cv.poly(rug, hx("#8e2f32"))
    cv.poly([(206, 642), (818, 642), (938, 958), (86, 958)], hx("#e8cf9e"))
    cv.poly([(238, 666), (786, 666), (890, 930), (134, 930)], hx("#a63a3a"))
    for i, x in enumerate(range(300, 760, 92)):
        y = 700
        cv.poly([(x, y - 20), (x + 26, y), (x, y + 20), (x - 26, y)],
                hx("#e8cf9e"), 0.85)
    for x in range(70, 970, 36):
        cv.line(x, 986, x - 8, 1016, 6, hx("#e8cf9e"))
    cv.ellipse(512, 838, 400, 118, hx("#ffdf9e"), 0.20)


def draw_vacuum(cv, cx, cy, s, sil=False):
    body = hx("#2e1c12") if sil else hx("#274b57")
    top = hx("#3a2418") if sil else hx("#3d6b74")
    lid = hx("#46301e") if sil else hx("#5b8a8f")
    cv.ellipse(cx + 14 * s, cy + 74 * s, 198 * s, 34 * s, hx("#4a1f1f"), 0.35)
    dust_puff(cv, cx - 196 * s, cy + 52 * s, 44 * s, hx("#e8d9b8"), 0.8)
    dust_puff(cv, cx - 238 * s, cy + 66 * s, 30 * s, hx("#e8d9b8"), 0.65)
    # side brush first (behind bumper): bristles splayed like a gun hand
    hub = (cx + 172 * s, cy + 62 * s)
    for ang, ln in [(-30, 74), (-8, 86), (14, 88), (36, 78)]:
        a = math.radians(ang)
        tip = (hub[0] + ln * s * math.cos(a), hub[1] + ln * s * math.sin(a))
        cv.line(hub[0], hub[1], tip[0], tip[1], 12 * s, INK)
        cv.line(hub[0], hub[1], tip[0], tip[1], 6 * s, hx("#f2b33d"))
    # body disc
    cv.ellipse(cx, cy + 26 * s, 196 * s, 82 * s, INK)
    cv.ellipse(cx, cy + 18 * s, 192 * s, 80 * s, body)
    cv.ellipse(cx, cy - 8 * s, 184 * s, 72 * s, top)
    cv.ellipse(cx - 6 * s, cy - 16 * s, 150 * s, 54 * s, lid)
    cv.ring(cx - 6 * s, cy - 16 * s, 150 * s, 54 * s, 5 * s, INK, 0.55)
    cv.ellipse(cx - 62 * s, cy - 34 * s, 88 * s, 30 * s, hx("#ffffff"), 0.20)
    # lidar turret + button + sensor dots
    cv.ellipse(cx - 104 * s, cy - 52 * s, 42 * s, 26 * s, INK)
    cv.ellipse(cx - 104 * s, cy - 58 * s, 40 * s, 24 * s, body)
    cv.ellipse(cx - 104 * s, cy - 64 * s, 26 * s, 14 * s, hx("#f2b33d") if not sil else INK)
    cv.ellipse(cx + 34 * s, cy - 44 * s, 17 * s, 10 * s, hx("#f2b33d"))
    for dx in (-30, 0, 30):
        cv.ellipse(cx + (70 + dx) * s, cy - 30 * s, 6 * s, 4 * s, INK, 0.7)
    # front bumper arc facing the sock
    cv.ring(cx, cy + 10 * s, 188 * s, 76 * s, 15 * s, INK, 1.0, -52, 52)
    cv.ring(cx, cy + 10 * s, 188 * s, 76 * s, 8 * s, hx("#d9d3c3"), 1.0, -48, 48)
    # angry glowing eyes on the front, pupils locked right
    for ex, ey in [(104, 2), (146, 14)]:
        cv.ellipse(cx + ex * s, cy + ey * s, 20 * s, 14 * s, INK)
        cv.ellipse(cx + ex * s, cy + ey * s, 17 * s, 11 * s, hx("#ffb02e"))
        cv.ellipse(cx + (ex + 8) * s, cy + ey * s, 6.5 * s, 8.5 * s, INK)
        cv.ellipse(cx + (ex + 10) * s, cy + (ey - 4) * s, 2.4 * s, 2.4 * s, CREAM)
    cv.line(cx + 86 * s, cy - 22 * s, cx + 118 * s, cy - 13 * s, 10 * s, INK)
    cv.line(cx + 130 * s, cy - 11 * s, cx + 160 * s, cy - 3 * s, 10 * s, INK)
    # cowboy hat, tilted, low over the lidar
    hx0, hy0 = cx - 66 * s, cy - 78 * s
    cv.ellipse(hx0, hy0, 104 * s, 26 * s, INK)
    cv.ellipse(hx0, hy0 - 4 * s, 102 * s, 24 * s, hx("#8a5a34") if not sil else INK)
    crown = shape(bez((hx0 - 58 * s, hy0 - 6 * s), (hx0 - 54 * s, hy0 - 66 * s),
                      (hx0 - 20 * s, hy0 - 82 * s), (hx0, hy0 - 66 * s)),
                  bez((hx0, hy0 - 66 * s), (hx0 + 22 * s, hy0 - 84 * s),
                      (hx0 + 56 * s, hy0 - 64 * s), (hx0 + 58 * s, hy0 - 6 * s)),
                  [(hx0 + 58 * s, hy0 - 6 * s), (hx0 - 58 * s, hy0 - 6 * s)])
    cv.poly(crown, hx("#a06a3c") if not sil else INK)
    cv.polyline(crown + [crown[0]], 6 * s, INK)
    cv.line(hx0 - 56 * s, hy0 - 16 * s, hx0 + 56 * s, hy0 - 16 * s, 13 * s,
            hx("#b23a2e"))
    # brush hub on top of bumper
    cv.ellipse(hub[0], hub[1], 17 * s, 17 * s, INK)
    cv.ellipse(hub[0], hub[1], 12 * s, 12 * s, hx("#d9d3c3"))


def sock_silhouette(cx, base, s):
    top = base - 348 * s
    return shape(
        bez((cx - 62 * s, top), (cx - 30 * s, top - 16 * s),
            (cx + 34 * s, top - 16 * s), (cx + 62 * s, top)),
        bez((cx + 62 * s, top), (cx + 66 * s, top + 130 * s),
            (cx + 70 * s, base - 150 * s), (cx + 86 * s, base - 96 * s)),
        bez((cx + 86 * s, base - 96 * s), (cx + 92 * s, base - 44 * s),
            (cx + 66 * s, base - 8 * s), (cx + 22 * s, base - 4 * s)),
        bez((cx + 22 * s, base - 4 * s), (cx - 60 * s, base + 2 * s),
            (cx - 138 * s, base - 2 * s), (cx - 156 * s, base - 34 * s)),
        bez((cx - 156 * s, base - 34 * s), (cx - 166 * s, base - 74 * s),
            (cx - 132 * s, base - 92 * s), (cx - 92 * s, base - 96 * s)),
        bez((cx - 92 * s, base - 96 * s), (cx - 66 * s, base - 100 * s),
            (cx - 60 * s, base - 150 * s), (cx - 60 * s, base - 210 * s)),
        bez((cx - 60 * s, base - 210 * s), (cx - 60 * s, top + 70 * s),
            (cx - 62 * s, top + 30 * s), (cx - 62 * s, top)))


def draw_sock(cv, cx, base, s, sil=False):
    top = base - 348 * s
    fabric = hx("#2e1c12") if sil else hx("#fff1d4")
    shade = hx("#2e1c12") if sil else hx("#f0d9ae")
    cv.ellipse(cx - 24 * s, base + 12 * s, 150 * s, 26 * s, hx("#4a1f1f"), 0.35)
    # arms akimbo (behind body): dark outline pass, then fabric pass
    for side in (-1, 1):
        pts = [(cx + side * 56 * s, base - 196 * s),
               (cx + side * 122 * s, base - 140 * s),
               (cx + side * 64 * s, base - 96 * s)]
        cv.polyline(pts, 30 * s, INK)
        cv.polyline(pts, 20 * s, fabric)
        cv.ellipse(pts[1][0], pts[1][1], 15 * s, 15 * s, fabric)
    body = sock_silhouette(cx, base, s)
    cv.poly(body, fabric)
    # soft shading on the back edge + heel patch + toe cap
    cv.poly([(cx + 34 * s, top + 6 * s), (cx + 62 * s, top + 4 * s),
             (cx + 86 * s, base - 96 * s), (cx + 60 * s, base - 20 * s),
             (cx + 30 * s, base - 60 * s)], shade, 0.8)
    cv.ellipse(cx + 66 * s, base - 58 * s, 24 * s, 36 * s, hx("#d94f3d"))
    cv.poly(shape(bez((cx - 156 * s, base - 34 * s), (cx - 166 * s, base - 74 * s),
                      (cx - 132 * s, base - 92 * s), (cx - 104 * s, base - 94 * s)),
                  [(cx - 104 * s, base - 94 * s), (cx - 108 * s, base - 6 * s),
                   (cx - 140 * s, base - 8 * s)]), hx("#d94f3d"))
    # cuff stripes + ribbing
    cv.rect(cx - 61 * s, top + 2 * s, cx + 63 * s, top + 30 * s, hx("#d94f3d"))
    cv.rect(cx - 61 * s, top + 38 * s, cx + 64 * s, top + 58 * s, hx("#2e7d86"))
    cv.rect(cx - 61 * s, top + 66 * s, cx + 64 * s, top + 80 * s, hx("#d94f3d"))
    for i in range(7):
        x = cx + (-48 + i * 16) * s
        cv.line(x, top + 4 * s, x, top + 82 * s, 4 * s, INK, 0.28)
    cv.polyline(body + [body[0]], 8 * s, INK)
    # red bandana knot fluttering behind
    cv.poly([(cx + 56 * s, top + 90 * s), (cx + 112 * s, top + 84 * s),
             (cx + 92 * s, top + 112 * s), (cx + 116 * s, top + 134 * s),
             (cx + 60 * s, top + 124 * s)], hx("#b23a2e"))
    cv.polyline([(cx + 56 * s, top + 90 * s), (cx + 112 * s, top + 84 * s),
                 (cx + 92 * s, top + 112 * s), (cx + 116 * s, top + 134 * s),
                 (cx + 60 * s, top + 124 * s)], 5 * s, INK)
    cv.ellipse(cx + 60 * s, top + 104 * s, 13 * s, 13 * s, hx("#8e2f32"))
    # face: narrowed eyes glaring left, brows slammed down, flat mouth
    fy = top + 138 * s
    for ex in (-30, 24):
        cv.ellipse(cx + ex * s, fy, 19 * s, 15 * s, CREAM)
        cv.ellipse(cx + (ex - 9) * s, fy + 2 * s, 8 * s, 10 * s, INK)
        cv.ellipse(cx + (ex - 12) * s, fy - 3 * s, 3 * s, 3 * s, CREAM)
    cv.line(cx - 52 * s, fy - 34 * s, cx - 8 * s, fy - 16 * s, 12 * s, INK)
    cv.line(cx + 46 * s, fy - 34 * s, cx + 4 * s, fy - 16 * s, 12 * s, INK)
    cv.line(cx - 26 * s, fy + 44 * s, cx + 20 * s, fy + 40 * s, 8 * s, INK)
    cv.ellipse(cx - 48 * s, fy + 30 * s, 13 * s, 8 * s, hx("#f2a08a"), 0.8)
    # one sweat bead: stubborn, but feeling the heat
    cv.poly(shape(bez((cx - 84 * s, top + 96 * s), (cx - 96 * s, top + 122 * s),
                      (cx - 94 * s, top + 140 * s), (cx - 82 * s, top + 142 * s)),
                  bez((cx - 82 * s, top + 142 * s), (cx - 70 * s, top + 140 * s),
                      (cx - 70 * s, top + 120 * s), (cx - 84 * s, top + 96 * s))),
            hx("#7ec8e3"))
    dust_puff(cv, cx + 92 * s, base - 6 * s, 26 * s, hx("#e8d9b8"), 0.75)


def draw_tumbleweed(cv, cx, cy, r):
    cv.ellipse(cx, cy + r * 0.82, r * 0.9, r * 0.22, hx("#4a1f1f"), 0.3)
    cv.ellipse(cx, cy, r * 0.72, r * 0.66, hx("#c9a35f"), 0.45)
    for i in range(14):
        a = i * 27
        cv.ring(cx, cy, r * (0.5 + 0.07 * (i % 4)), r * (0.46 + 0.07 * (i % 3)),
                6, hx("#a67c3f"), 0.95, a, a + 230)
    for i in range(9):
        a = math.radians(i * 41 + 15)
        cv.line(cx, cy, cx + r * 0.92 * math.cos(a),
                cy + r * 0.85 * math.sin(a), 5, hx("#8a6530"), 0.95)


def draw_bunny(cv, cx, cy, r):
    dust_puff(cv, cx, cy, r, hx("#cfc4ae"), 0.95)
    for ex in (-0.32, 0.32):
        cv.ellipse(cx + ex * r, cy - 0.08 * r, 0.13 * r, 0.16 * r, INK)
    cv.ring(cx, cy + 0.18 * r, 0.3 * r, 0.22 * r, 4, INK, 0.8, 20, 160)


def draw_scene(cv, variant=1):
    draw_room(cv, variant)
    sil = variant == 3
    if variant == 2:
        draw_vacuum(cv, 258, 742, 1.32)
        draw_sock(cv, 768, 852, 0.84)
        draw_tumbleweed(cv, 560, 884, 40)
    elif sil:
        draw_vacuum(cv, 292, 756, 1.05, sil=True)
        draw_sock(cv, 742, 858, 1.02, sil=True)
        draw_tumbleweed(cv, 522, 872, 46)
    else:
        draw_vacuum(cv, 288, 744, 1.08)
        draw_sock(cv, 744, 858, 1.02)
        draw_tumbleweed(cv, 518, 902, 50)
        draw_bunny(cv, 128, 592, 30)
        draw_bunny(cv, 896, 594, 26)
    # tension spark midway between the two glares
    sx, sy = 516, 668
    cv.poly([(sx, sy - 34), (sx + 9, sy - 9), (sx + 34, sy), (sx + 9, sy + 9),
             (sx, sy + 34), (sx - 9, sy + 9), (sx - 34, sy), (sx - 9, sy - 9)],
            hx("#fff3b0"))
    cv.polyline([(sx, sy - 34), (sx + 9, sy - 9), (sx + 34, sy), (sx + 9, sy + 9),
                 (sx, sy + 34), (sx - 9, sy + 9), (sx - 34, sy), (sx - 9, sy - 9),
                 (sx, sy - 34)], 4, INK, 0.7)


def main():
    cv = Canvas(W * SS, H * SS)
    draw_scene(cv, 1)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), cv)


if __name__ == "__main__":
    main()
