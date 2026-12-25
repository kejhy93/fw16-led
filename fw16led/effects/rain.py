"""Matrix-style falling code."""
import math
import random

from ..options import Number


class Drop:
    def __init__(self, height, speed_mul, initial=False):
        self.height = height
        self.speed = random.uniform(8, 28) * speed_mul       # rows per second
        self.length = random.randint(5, 22)                   # trail length
        self.y = random.uniform(-height, height) if initial else random.uniform(-12, -1)
        self.head_glow = random.uniform(0.85, 1.0)

    def dead(self):
        return self.y - self.length > self.height


class MatrixRain:
    name = "rain"
    help = "Matrix-style falling code"
    defaults = {"fps": 30, "brightness": 255}

    @classmethod
    def add_args(cls, p):
        p.add_argument("--density", type=Number(float, 0, 100), default=1.0,
                       help="how often new drops spawn, 0-100")
        p.add_argument("--speed", type=Number(float, 0, 100), default=1.0,
                       help="fall speed multiplier, 0-100")

    def __init__(self, width, height, args):
        self.w, self.h = width, height
        self.density, self.speed = args.density, args.speed
        self.drops = [[Drop(height, self.speed, initial=True)] if random.random() < 0.6 else []
                      for _ in range(width)]
        # per-pixel "character" flicker: static noise that slowly mutates, like changing glyphs
        self.glyph = [[random.uniform(0.55, 1.0) for _ in range(height)] for _ in range(width)]

    def update(self, dt):
        for x in range(self.w):
            col_drops = self.drops[x]
            for d in col_drops:
                d.y += d.speed * dt
            col_drops[:] = [d for d in col_drops if not d.dead()]
            # spawn: at most one drop near the top per column at a time
            if (not col_drops or min(d.y for d in col_drops) > 14) and \
                    random.random() < 0.9 * self.density * dt:
                col_drops.append(Drop(self.h, self.speed))
            g = self.glyph[x]
            for _ in range(2):
                if random.random() < 0.5:
                    g[random.randrange(self.h)] = random.uniform(0.55, 1.0)

    def render(self, t):
        canvas = [[0.0] * self.h for _ in range(self.w)]
        for x in range(self.w):
            c, g = canvas[x], self.glyph[x]
            for d in self.drops[x]:
                head = int(d.y)
                for i in range(d.length + 1):
                    y = head - i
                    if 0 <= y < self.h:
                        v = d.head_glow if i == 0 else 0.55 * math.exp(-3.2 * i / d.length) * g[y]
                        if v > c[y]:
                            c[y] = v
        return canvas
