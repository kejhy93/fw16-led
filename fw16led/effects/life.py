"""Conway's Game of Life on a toroidal board spanning all modules.

Newborn cells flash bright, living cells glow steady, dead cells leave a fading
trail. The board reseeds when it dies out or falls into a loop.
"""
import random

from ..options import Number

# Pre-gamma brightness per cell state
BORN = 1.0
ALIVE = 0.79
TRAIL = [0.52, 0.37, 0.23]  # afterglow of recently dead cells

PATTERNS = {
    "glider": [(1, 0), (2, 1), (0, 2), (1, 2), (2, 2)],
    "rpent": [(1, 0), (2, 0), (0, 1), (1, 1), (1, 2)],
    "acorn": [(1, 0), (3, 1), (0, 2), (1, 2), (4, 2), (5, 2), (6, 2)],
    "lwss": [(1, 0), (4, 0), (0, 1), (0, 2), (4, 2), (0, 3), (1, 3), (2, 3), (3, 3)],
    "pulsar": [(c, r) for r in (0, 5, 7, 12) for c in (2, 3, 4, 8, 9, 10)]
              + [(c, r) for c in (0, 5, 7, 12) for r in (2, 3, 4, 8, 9, 10)],
}


class Life:
    name = "life"
    help = "Conway's Game of Life"
    defaults = {"fps": 30, "brightness": 120}

    @classmethod
    def add_args(cls, p):
        p.add_argument("--speed", type=Number(float, 0.1, 100), default=10,
                       help="generations per second, 0.1-100")
        p.add_argument("--density", type=Number(float, 0, 1), default=0.3,
                       help="random seed fill ratio, 0-1")
        p.add_argument("--pattern", choices=["random", *PATTERNS], default="random")
        p.add_argument("--linger", type=Number(float, 0, 3600), default=2.0,
                       help="seconds to show a settled board before reseeding, 0-3600")

    def __init__(self, width, height, args):
        self.w, self.h = width, height
        self.args = args
        self.acc = 0.0
        self.stuck_for = None
        self.reseed()

    def reseed(self):
        w, h = self.w, self.h
        if self.args.pattern == "random":
            self.cells = [[random.random() < self.args.density for _ in range(w)] for _ in range(h)]
        else:
            pts = PATTERNS[self.args.pattern]
            ox = (w - max(p[0] for p in pts) - 1) // 2
            oy = (h - max(p[1] for p in pts) - 1) // 2
            self.cells = [[False] * w for _ in range(h)]
            for px, py in pts:
                self.cells[(oy + py) % h][(ox + px) % w] = True
        # age > 0: alive for that many generations; < 0: dead for that many
        self.age = [[1 if c else -99 for c in row] for row in self.cells]
        self.history = []
        self.stuck_for = None

    def step(self):
        w, h, c = self.w, self.h, self.cells
        new = [[False] * w for _ in range(h)]
        for y in range(h):
            up, row, down = c[(y - 1) % h], c[y], c[(y + 1) % h]
            for x in range(w):
                l, r = (x - 1) % w, (x + 1) % w
                n = up[l] + up[x] + up[r] + row[l] + row[r] + down[l] + down[x] + down[r]
                new[y][x] = n == 3 or (n == 2 and row[x])
        for y in range(h):
            for x in range(w):
                a = self.age[y][x]
                if new[y][x]:
                    self.age[y][x] = a + 1 if a > 0 else 1
                else:
                    self.age[y][x] = a - 1 if a < 0 else -1
        self.cells = new

    def stagnant(self):
        """True if the board is empty or repeats a recent state."""
        if not any(any(r) for r in self.cells):
            return True
        key = tuple(tuple(r) for r in self.cells)
        if key in self.history:
            return True
        self.history.append(key)
        if len(self.history) > 30:
            self.history.pop(0)
        return False

    def update(self, dt):
        if self.stuck_for is not None:
            self.stuck_for += dt
            if self.stuck_for > self.args.linger:
                self.reseed()
            return
        self.acc += dt
        period = 1.0 / self.args.speed
        while self.acc >= period:
            self.acc -= period
            self.step()
            if self.stagnant():
                self.stuck_for = 0.0
                break

    def render(self, t):
        canvas = [[0.0] * self.h for _ in range(self.w)]
        for y in range(self.h):
            for x in range(self.w):
                a = self.age[y][x]
                if a == 1:
                    canvas[x][y] = BORN
                elif a > 1:
                    canvas[x][y] = ALIVE
                elif -a - 1 < len(TRAIL):
                    canvas[x][y] = TRAIL[-a - 1]
        return canvas
