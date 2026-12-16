"""Renders the picture. Usage: python3 render.py out.mp4 [--frames a,b,c --still dir] [--scale s]"""
import math, sys, subprocess, os
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from timeline import *

SS = 2  # supersample


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease(t, a, b):
    return smooth((t - a) / (b - a))


def lerp(a, b, u):
    return a + (b - a) * u


def lerpc(c1, c2, u):
    return tuple(int(lerp(x, y, u)) for x, y in zip(c1, c2))


# ---------------------------------------------------------------- motion

def crawl(t):
    """tail_x, head_x"""
    if t <= CRAWL_START:
        k, ph = 0, 0.0
    elif t >= CRAWL_END:
        k, ph = N_CYCLES, 0.0
    else:
        c = (t - CRAWL_START) / CYCLE
        k, ph = int(c), c - int(c)
    tail = TAIL_X0 + STEP * k + STEP * smooth((ph - 0.5) * 2) * (ph >= 0.5)
    head = TAIL_X0 + BODY_L + STEP * k + STEP * smooth(ph * 2)
    if ph >= 0.5:
        head = TAIL_X0 + BODY_L + STEP * (k + 1)
    # ending: snail carries on slowly with its passenger
    if t > T_SMILE + 0.3:
        d = 22 * (t - T_SMILE - 0.3)
        tail += d
        head += d
    return tail, head


def catmull(pts, u):
    n = len(pts) - 1
    u = clamp(u) * n
    i = min(int(u), n - 1)
    f = u - i
    p0 = pts[max(i - 1, 0)]; p1 = pts[i]; p2 = pts[i + 1]; p3 = pts[min(i + 2, n)]
    def c(a, b, cc, d):
        return 0.5 * (2 * b + (-a + cc) * f + (2 * a - 5 * b + 4 * cc - d) * f * f + (-a + 3 * b - 3 * cc + d) * f ** 3)
    return c(p0[0], p1[0], p2[0], p3[0]), c(p0[1], p1[1], p2[1], p3[1])


def shell_geom(t):
    tail, head = crawl(t)
    sx = tail + 75
    r = 72
    sy = GY - 38 - r * 0.82
    return sx, sy, r


def bug_pos(t):
    """ladybug centre and its tilt."""
    rest = (BERRY_X, GY - 34)
    if t < T_LIFT:
        return rest
    sx, sy, r = shell_geom(T_LAND)
    land = (sx + 4, sy - r - 18)
    if t >= T_LAND:
        sx, sy, r = shell_geom(t)
        return (sx + 4, sy - r - 18)
    pts = [rest, (BERRY_X - 10, GY - 230), (500, 470), (330, 430), (230, 560), (300, 680), land]
    u = ease(t, T_LIFT, T_LAND) * 0.85 + 0.15 * (t - T_LIFT) / (T_LAND - T_LIFT)
    return catmull(pts, u)


def look_target(t):
    if t < T_TWITCH:
        return (BERRY_X, GY - 40)
    return bug_pos(t)


# ---------------------------------------------------------------- drawing

class D:
    def __init__(self, img):
        self.img = img
        self.d = ImageDraw.Draw(img)

    def P(self, pts):
        return [(x * SS, y * SS) for x, y in pts]

    def ellipse(self, cx, cy, rx, ry, fill, outline=None, w=0):
        self.d.ellipse([(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS],
                       fill=fill, outline=outline, width=int(w * SS))

    def poly(self, pts, fill, outline=None, w=0):
        self.d.polygon(self.P(pts), fill=fill, outline=outline, width=int(w * SS) if outline else 0)

    def line(self, pts, fill, w):
        self.d.line(self.P(pts), fill=fill, width=int(w * SS), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.ellipse(x, y, w / 2, w / 2, fill)


def sky(t, dusk):
    ys = np.linspace(0, 1, H * SS)[:, None]
    top = np.array(lerpc((110, 175, 235), (48, 40, 100), dusk), float)
    bot = np.array(lerpc((205, 232, 246), (252, 150, 95), dusk), float)
    col = top + (bot - top) * (ys ** 0.8)[..., None]
    arr = np.broadcast_to(col, (H * SS, W * SS, 3)).astype(np.uint8)
    return Image.fromarray(np.ascontiguousarray(arr), "RGB").convert("RGBA")


def draw_background(img, t, dusk):
    d = D(img)
    # sun
    su = ease(t, 0, 14.0)
    sxp, syp = lerp(560, 600, su), lerp(250, GY - 60, su)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gd = D(glow)
    gd.ellipse(sxp, syp, 120, 120, lerpc((255, 250, 220), (255, 190, 110), dusk) + (90,))
    glow = glow.filter(ImageFilter.GaussianBlur(40 * SS))
    img.alpha_composite(glow)
    d.ellipse(sxp, syp, 55, 55, lerpc((255, 248, 215), (255, 170, 90), dusk))
    # stars at the very end
    rng = np.random.default_rng(3)
    sa = ease(t, 12.0, 15.0)
    if sa > 0:
        for _ in range(40):
            x, y = rng.uniform(0, W), rng.uniform(40, 520)
            tw = 0.6 + 0.4 * math.sin(t * 3 + x)
            d.ellipse(x, y, 1.6, 1.6, (255, 255, 240, int(220 * sa * tw)))
    # clouds
    for i, (cx, cy, s) in enumerate([(140, 300, 1.0), (520, 180, 0.8), (380, 420, 0.6)]):
        cx = (cx + 9 * t * (1 + i * 0.3)) % (W + 300) - 150
        col = lerpc((255, 255, 255), (250, 175, 150), dusk) + (230,)
        for dx, dy, r in [(-50, 10, 38), (0, 0, 52), (55, 12, 36), (20, 22, 40)]:
            d.ellipse(cx + dx * s, cy + dy * s, r * s * 1.3, r * s, col)
    # hills
    hc1 = lerpc((140, 190, 120), (95, 80, 120), dusk)
    hc2 = lerpc((110, 170, 95), (70, 70, 95), dusk)
    d.ellipse(150, GY + 120, 520, 260, hc1)
    d.ellipse(700, GY + 140, 420, 230, hc2)
    # tree on far hill
    tc = lerpc((70, 120, 70), (50, 45, 70), dusk)
    d.poly([(612, GY - 80), (620, GY - 190), (628, GY - 80)], lerpc((100, 80, 60), (50, 40, 55), dusk))
    d.ellipse(620, GY - 210, 48, 52, tc)
    # ground
    gc = lerpc((96, 158, 74), (60, 82, 70), dusk)
    d.d.rectangle([0, GY * SS, W * SS, H * SS], fill=gc)
    gc2 = lerpc((84, 140, 64), (50, 70, 62), dusk)
    for i in range(6):
        y = GY + 40 + i * 60
        d.d.rectangle([0, y * SS, W * SS, (y + 18 + i * 4) * SS], fill=gc2)


def grass(d, dusk, front, t):
    rng = np.random.default_rng(11 if front else 7)
    col = lerpc((70, 140, 55), (40, 70, 50), dusk) if front else lerpc((110, 175, 85), (70, 95, 75), dusk)
    n = 26 if front else 40
    for _ in range(n):
        x = rng.uniform(-10, W + 10)
        if front and 120 < x < 660 and rng.uniform() < 0.7:
            continue
        h = rng.uniform(20, 55) if not front else rng.uniform(40, 110)
        base = GY + (rng.uniform(20, 60) if front else rng.uniform(-4, 6))
        sway = 6 * math.sin(t * 1.5 + x * 0.05)
        d.poly([(x - 5, base), (x + sway + rng.uniform(-8, 8), base - h), (x + 5, base)], col)


def draw_snail(img, t, dusk):
    d = D(img)
    tail, head = crawl(t)
    body = lerpc((214, 214, 140), (170, 150, 140), dusk)
    bodyd = lerpc((160, 160, 95), (120, 100, 105), dusk)
    lean = 10 * ease(t, T_MOUTH, T_MOUTH + 0.4) * (1 - ease(t, T_RECOIL, T_RECOIL + 0.2))
    recoil = 22 * ease(t, T_RECOIL, T_RECOIL + 0.15) * (1 - ease(t, 11.6, 12.4))
    hx = head + lean - recoil
    hy = GY - 64 - 4 * math.sin(max(0, t - CRAWL_START) / CYCLE * 2 * math.pi) * (t < CRAWL_END)
    # body silhouette
    top, bot = [], []
    for i in range(41):
        u = i / 40
        x = lerp(tail - 10, hx - 8, u)
        h = 8 + 44 * u ** 1.6
        top.append((x, GY - h))
    pts = [(tail - 14, GY - 2)] + top + [(hx + 22, GY - 50), (hx + 30, GY - 2)]
    d.poly(pts, body, bodyd, 4)
    # foot sole line
    d.line([(tail - 6, GY - 3), (hx + 24, GY - 3)], bodyd, 3)
    # eye stalks
    shock = ease(t, T_RECOIL, T_RECOIL + 0.12) * (1 - ease(t, 11.0, 11.8))
    tx, ty = look_target(t)
    for k, (ox, base_ang) in enumerate([(-10, -100), (10, -72)]):
        bx, by = hx + ox, hy - 22
        ang_t = math.degrees(math.atan2(ty - by, tx - bx))
        # stalks lean toward target but stay mostly upright
        ang = base_ang + 0.35 * ((ang_t - base_ang + 180) % 360 - 180)
        ang += 5 * math.sin(t * 2.2 + k)
        L = 62 * (1 - 0.45 * shock) + 14 * ease(t, 2.5, 3.0) * (1 - ease(t, 4.0, 4.5))
        ex = bx + L * math.cos(math.radians(ang))
        ey = by + L * math.sin(math.radians(ang))
        mx = (bx + ex) / 2 + 6 * math.sin(t * 3 + k)
        my = (by + ey) / 2
        d.line([(bx, by), (mx, my), (ex, ey)], body, 9)
        er = 13 * (1 + 0.35 * shock)
        d.ellipse(ex, ey, er, er, (255, 255, 255), bodyd, 2)
        pa = math.atan2(ty - ey, tx - ex)
        pr = 6 * (1 - 0.3 * shock)
        d.ellipse(ex + 5 * math.cos(pa), ey + 5 * math.sin(pa), pr, pr, (30, 25, 30))
        d.ellipse(ex + 5 * math.cos(pa) - 2, ey + 5 * math.sin(pa) - 2, 1.8, 1.8, (255, 255, 255))
    # mouth
    mo = ease(t, T_MOUTH, T_MOUTH + 0.3) * (1 - ease(t, T_RECOIL, T_RECOIL + 0.1))
    mx, my = hx + 18, hy + 10
    if mo > 0.05:
        d.ellipse(mx, my, 7, 3 + 7 * mo, (90, 40, 50))
    elif t > T_RECOIL and t < 11.8:
        d.ellipse(mx, my + 1, 4, 4, (90, 40, 50))  # "o"
    else:
        smile = 1 + 1.5 * ease(t, T_SMILE, T_SMILE + 0.4)
        d.d.arc([(mx - 8) * SS, (my - 6 * smile) * SS, (mx + 8) * SS, (my + 6 * smile) * SS],
                20, 160, fill=(90, 40, 50), width=3 * SS)
    # cheek at the end
    if t > T_SMILE:
        d.ellipse(hx + 4, hy + 6, 7, 4, (240, 140, 140, int(150 * ease(t, T_SMILE, T_SMILE + 0.5))))
    # shell
    sx, sy, r = shell_geom(t)
    droop = 6 * ease(t, 11.2, 11.8) * (1 - ease(t, T_LAND - 0.2, T_LAND))
    squash = 0
    if t >= T_LAND:
        squash = 6 * math.exp(-(t - T_LAND) * 6) * math.cos((t - T_LAND) * 30)
    sy += droop + squash
    sc = lerpc((205, 120, 70), (160, 90, 80), dusk)
    sd = lerpc((140, 70, 40), (100, 55, 60), dusk)
    d.ellipse(sx, sy, r, r - squash * 0.6, sc, sd, 4)
    sp = []
    for i in range(140):
        th = i / 139 * 2.3 * 2 * math.pi
        rr = r * 0.86 * (1 - th / (2.3 * 2 * math.pi))
        sp.append((sx + rr * math.cos(th + 1.0), sy + rr * math.sin(th + 1.0)))
    d.line(sp, sd, 5)
    d.ellipse(sx - r * 0.45, sy - r * 0.5, 14, 8, (255, 220, 190, 120))


def draw_bug(img, t, dusk):
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = D(lay)
    bx, by = bug_pos(t)
    red = lerpc((222, 40, 45), (185, 40, 60), dusk)
    redd = lerpc((150, 20, 30), (110, 20, 45), dusk)
    seed = lerpc((250, 225, 110), (230, 190, 110), dusk)
    op = ease(t, T_OPEN, T_OPEN + 0.3) * (1 - ease(t, T_LAND + 0.1, T_LAND + 0.5))
    flying = T_LIFT <= t < T_LAND
    twitch = 4 * math.sin((t - T_TWITCH) * 50) * math.exp(-(t - T_TWITCH) * 8) if t > T_TWITCH else 0
    rx, ry = 72, 64
    # facing: right at rest; follows flight direction
    face = 1
    if flying:
        a, b = bug_pos(t - 0.03), bug_pos(t + 0.03)
        face = 1 if b[0] >= a[0] else -1
    elif t >= T_LAND:
        face = 1
    # head (hidden under leaf while a "berry")
    hv = ease(t, T_OPEN + 0.05, T_OPEN + 0.3)
    hxp = bx + face * (rx - 10 + 22 * hv)
    hyp = by + 14 - 6 * hv
    if hv > 0:
        d.ellipse(hxp, hyp, 30, 26, (25, 22, 30))
        for k in (-1, 1):
            d.line([(hxp + face * 6, hyp - 18), (hxp + face * (18 + 6 * k), hyp - 46 - 4 * math.sin(t * 8 + k))],
                   (25, 22, 30), 4)
        d.ellipse(hxp + face * 10, hyp - 6, 9, 10, (255, 255, 255))
        d.ellipse(hxp + face * 13, hyp - 5, 4.5, 5, (20, 20, 25))
        # legs
        for k in range(3):
            lx = bx + face * (-30 + 30 * k)
            dangle = 10 if flying else 0
            d.line([(lx, by + 18), (lx - face * 6, by + 34 + dangle), (lx + face * 2, by + 44 + dangle)],
                   (25, 22, 30), 4)
    # wings (flap)
    if t > T_BUZZ and t < T_LAND + 0.25:
        wa = ease(t, T_BUZZ, T_BUZZ + 0.2) * (1 - ease(t, T_LAND, T_LAND + 0.25))
        flap = math.sin(t * 2 * math.pi * 12)
        for k in (0, 1):
            ang = math.radians(-90 - face * (25 + 35 * flap) + face * k * 22)
            wl = 120 * wa
            cxw = bx - face * 10 + 0.5 * wl * math.cos(ang)
            cyw = by - 30 + 0.5 * wl * math.sin(ang)
            wing = Image.new("RGBA", lay.size, (0, 0, 0, 0))
            wd = D(wing)
            wd.ellipse(cxw, cyw, wl * 0.5, wl * 0.22, (235, 245, 255, int(150 * wa)), (200, 220, 240, int(200 * wa)), 2)
            wing = wing.rotate(-math.degrees(ang), center=(cxw * SS, cyw * SS), resample=Image.BICUBIC)
            lay.alpha_composite(wing)
    # elytra: dome that splits into two lifted halves
    def half(sign, lift_deg):
        pts = []
        for i in range(30):
            a = math.pi * (i / 29) * 0.5
            x = rx * math.cos(a) * sign
            y = -ry * math.sin(a)
            pts.append((x, y))
        pts.append((0, 0))
        # rotate around hinge at front-top
        hx0, hy0 = face * rx * 0.55, -ry * 0.75
        th = math.radians(lift_deg) * -face
        out = []
        for x, y in pts:
            x2, y2 = x * face, y
            xr = hx0 + (x2 - hx0) * math.cos(th) - (y2 - hy0) * math.sin(th)
            yr = hy0 + (x2 - hx0) * math.sin(th) + (y2 - hy0) * math.cos(th)
            out.append((bx + xr + twitch, by + 14 + yr))
        return out
    # base (belly) slightly darker
    d.ellipse(bx + twitch, by + 14, rx * 0.92, 18, redd)
    for sign, lift in ((-1, 55 * op), (1, 25 * op)):
        pts = half(sign, lift)
        d.poly(pts, red, redd, 3)
        # seeds / spots move with the half
        for (u, v) in [(0.3, 0.35), (0.65, 0.3), (0.5, 0.7), (0.15, 0.7), (0.85, 0.65)]:
            idx = int(u * 28)
            px = lerp(pts[-1][0], pts[idx][0], 0.4 + 0.5 * v)
            py = lerp(pts[-1][1], pts[idx][1], 0.4 + 0.5 * v)
            d.ellipse(px, py, 4.5, 6, seed)
    # highlight
    if op < 0.5:
        d.ellipse(bx - 22 + twitch, by - 26, 16, 9, (255, 220, 220, int(130 * (1 - op * 2))))
    # leaf cap: sits over the head, slides off and tumbles
    lt = ease(t, T_OPEN, T_OPEN + 0.9)
    lx = bx + 40 + 90 * lt + twitch * (1 - lt)
    ly = by - 52 + 4 + (GY - (by - 52) - 6) * lt ** 2 if t < T_LIFT else lerp(by - 48, GY - 8, lt ** 2)
    if t >= T_OPEN:
        lx = BERRY_X + 40 + 90 * lt
        ly = lerp(GY - 34 - 48, GY - 8, lt ** 1.5)
    rot = 200 * lt
    leaf = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    ld = D(leaf)
    lc = lerpc((70, 160, 60), (55, 100, 60), dusk)
    for k in range(5):
        a = math.radians(-90 + (k - 2) * 38)
        ld.poly([(lx, ly), (lx + 46 * math.cos(a - 0.25), ly + 46 * math.sin(a - 0.25) + 30),
                 (lx + 58 * math.cos(a), ly + 58 * math.sin(a) + 34),
                 (lx + 46 * math.cos(a + 0.25), ly + 46 * math.sin(a + 0.25) + 30)], lc)
    ld.line([(lx, ly + 12), (lx - 4, ly - 18)], lerpc((60, 130, 50), (45, 85, 50), dusk), 6)
    if rot:
        leaf = leaf.rotate(-rot, center=(lx * SS, ly * SS), resample=Image.BICUBIC)
    lay.alpha_composite(leaf)
    img.alpha_composite(lay)


def draw_fireflies(img, t):
    a = ease(t, 12.6, 14.0)
    if a <= 0:
        return
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = D(lay)
    rng = np.random.default_rng(5)
    for i in range(12):
        x0, y0 = rng.uniform(40, 680), rng.uniform(600, 1100)
        x = x0 + 30 * math.sin(t * 0.7 + i)
        y = y0 + 20 * math.cos(t * 0.9 + i * 2)
        b = a * (0.5 + 0.5 * math.sin(t * 4 + i * 1.7))
        d.ellipse(x, y, 10, 10, (255, 240, 120, int(90 * b)))
    lay = lay.filter(ImageFilter.GaussianBlur(6 * SS))
    d2 = D(lay)
    for i in range(12):
        pass
    img.alpha_composite(lay)


CAM = [  # t, cx, cy, zoom
    (0.0, 360, 640, 1.0), (3.0, 380, 650, 1.25), (9.0, 500, 690, 1.5), (10.2, 520, 690, 1.55),
    (11.3, 420, 640, 1.12), (12.6, 400, 690, 1.5), (15.0, 420, 680, 1.38)]


def camera(t):
    for a, b in zip(CAM, CAM[1:]):
        if t <= b[0]:
            u = ease(t, a[0], b[0])
            return [lerp(a[i], b[i], u) for i in (1, 2, 3)]
    return CAM[-1][1:]


def frame(n):
    t = n / FPS
    dusk = smooth(t / 13.5) * 0.95
    img = sky(t, dusk)
    draw_background(img, t, dusk)
    d = D(img)
    grass(d, dusk, False, t)
    behind_shell = t >= T_LAND
    if not behind_shell:
        draw_snail(img, t, dusk)
        draw_bug(img, t, dusk)
    else:
        draw_snail(img, t, dusk)
        draw_bug(img, t, dusk)
    grass(d, dusk, True, t)
    draw_fireflies(img, t)
    # soft vignette + fade
    cx, cy, z = camera(t)
    vw, vh = W / z, H / z
    cx = clamp(cx, vw / 2, W - vw / 2); cy = clamp(cy, vh / 2, H - vh / 2)
    box = [int((cx - vw / 2) * SS), int((cy - vh / 2) * SS), int((cx + vw / 2) * SS), int((cy + vh / 2) * SS)]
    img = img.crop(box).resize((W, H), Image.LANCZOS).convert("RGB")
    arr = np.asarray(img).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    v = 1 - 0.28 * (((xx - W / 2) / (W / 1.2)) ** 2 + ((yy - H / 2) / (H / 1.2)) ** 2)
    arr *= v[..., None]
    fade = (1 - ease(t, T_FADE, DUR - 0.05)) * ease(t, 0, 0.4)
    arr *= fade
    return np.clip(arr, 0, 255).astype(np.uint8)


def main():
    out = sys.argv[1]
    if "--still" in sys.argv:
        frames = [int(x) for x in sys.argv[sys.argv.index("--frames") + 1].split(",")]
        os.makedirs(out, exist_ok=True)
        with Pool(4) as p:
            for n, a in zip(frames, p.map(frame, frames)):
                Image.fromarray(a).save(f"{out}/f{n:04d}.png")
        return
    N = int(DUR * FPS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
                           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", out],
                          stdin=subprocess.PIPE)
    with Pool(4) as p:
        for a in p.imap(frame, range(N), chunksize=4):
            ff.stdin.write(a.tobytes())
    ff.stdin.close()
    ff.wait()


if __name__ == "__main__":
    main()
