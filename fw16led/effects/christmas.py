"""Christmas scene.

Left panel:  a Christmas tree with a glowing star and twinkling ornaments.
Right panel: countdown of days until Christmas Eve (Dec 24) and a present.
Snow falls on both, slides off branches and piles up on the ground.
"""
import datetime
import math
import random

from ..panels import H, W_PANEL

# S = star, T = tree, B = trunk. Sits at the bottom of the left panel.
TREE = [
    "....S....",
    "...SSS...",
    "....S....",
    "....T....",
    "...TTT...",
    "...TTT...",
    "..TTTTT..",
    "...TTT...",
    "..TTTTT..",
    "..TTTTT..",
    ".TTTTTTT.",
    "..TTTTT..",
    ".TTTTTTT.",
    ".TTTTTTT.",
    "TTTTTTTTT",
    ".TTTTTTT.",
    "TTTTTTTTT",
    "TTTTTTTTT",
    "TTTTTTTTT",
    "...BBB...",
    "...BBB...",
    "...BBB...",
]
# R = ribbon/bow, G = box. Sits at the bottom of the right panel.
GIFT = [
    "..R...R..",
    "...R.R...",
    "....R....",
    ".GGGRGGG.",
    ".G..R..G.",
    ".GGGRGGG.",
    ".G..R..G.",
    ".G..R..G.",
    ".GGGRGGG.",
]
HEART = [".X.X.", "XXXXX", "XXXXX", ".XXX.", "..X.."]
FONT = {
    "0": ["111", "101", "101", "101", "111"], "1": ["010", "110", "010", "010", "111"],
    "2": ["111", "001", "111", "100", "111"], "3": ["111", "001", "111", "001", "111"],
    "4": ["101", "101", "111", "001", "001"], "5": ["111", "100", "111", "001", "111"],
    "6": ["111", "100", "111", "101", "111"], "7": ["111", "001", "010", "010", "010"],
    "8": ["111", "101", "111", "101", "111"], "9": ["111", "101", "111", "001", "111"],
}


def days_until_christmas_eve(today):
    eve = datetime.date(today.year, 12, 24)
    if today > datetime.date(today.year, 12, 26):
        eve = datetime.date(today.year + 1, 12, 24)
    return max(0, (eve - today).days)


class Christmas:
    name = "christmas"
    help = "Christmas tree, countdown to Christmas Eve, falling snow"
    defaults = {"fps": 30, "brightness": 255}

    @classmethod
    def add_args(cls, p):
        p.add_argument("--snow", type=float, default=1.0, help="snowfall intensity multiplier")

    def __init__(self, width, height, args):
        self.width = width
        self.snow_rate = args.snow
        self.static = {}      # (x, y) -> kind; solid objects snow can land on
        self.ornaments = []   # (x, y, phase, freq)
        self.flakes = []      # [x, y_float, speed]
        self.settled = {}     # (x, y) -> True
        self.countdown_cells = set()
        self.last_day = None

        top = H - len(TREE)
        for r, row in enumerate(TREE):
            for x, ch in enumerate(row):
                if ch != ".":
                    self.static[(x, top + r)] = ch
        tree_px = [p for p, k in self.static.items() if k == "T"]
        self.tree_edge = {(x, y) for (x, y) in tree_px
                          if any(self.static.get(n) not in ("T", "B")
                                 for n in ((x - 1, y), (x + 1, y), (x, y - 1)))}
        for (x, y) in random.sample(tree_px, 16):
            self.ornaments.append((x, y, random.uniform(0, 2 * math.pi), random.uniform(0.4, 1.3)))

        if width > W_PANEL:
            ox, top = W_PANEL, H - len(GIFT)
            for r, row in enumerate(GIFT):
                for x, ch in enumerate(row):
                    if ch != ".":
                        self.static[(ox + x, top + r)] = ch

    def update_countdown(self):
        today = datetime.date.today()
        if today == self.last_day or self.width <= W_PANEL:
            return
        self.last_day = today
        for p in self.countdown_cells:
            self.static.pop(p, None)
        self.countdown_cells = set()
        days = days_until_christmas_eve(today)
        if days == 0:
            glyphs, gw = [HEART], 5
        elif days < 100:
            glyphs = [[row.replace("1", "X").replace("0", ".") for row in FONT[c]] for c in str(days)]
            gw = 4 * len(glyphs) - 1
        else:
            return
        x0, y0 = W_PANEL + (W_PANEL - gw) // 2, 2
        for i, g in enumerate(glyphs):
            for r, row in enumerate(g):
                for c, ch in enumerate(row):
                    if ch == "X":
                        p = (x0 + i * 4 + c, y0 + r)
                        self.static[p] = "D" if days else "H"
                        self.countdown_cells.add(p)

    def blocked(self, x, y):
        return y >= H or not (0 <= x < self.width) or (x, y) in self.static or (x, y) in self.settled

    def step_flake(self, f):
        """Advance one row. Returns False if the flake is finished (settled or gone)."""
        x, y = f[0], int(f[1])
        if random.random() < 0.15:               # wind wobble
            nx = x + random.choice((-1, 1))
            if not self.blocked(nx, y):
                x = f[0] = nx
        if not self.blocked(x, y + 1):
            return True
        # slide off edges like sand
        for dx in random.sample((-1, 1), 2):
            if not self.blocked(x + dx, y + 1) and not self.blocked(x + dx, y):
                f[0] = x + dx
                return True
        on_object = (x, y + 1) in self.static
        if y >= 0 and (y >= H - 3 or on_object) and not self.blocked(x, y):
            self.settled[(x, y)] = True
        return False

    def update(self, dt):
        self.update_countdown()
        # spawn
        expected = 3.0 * self.snow_rate * dt * self.width / 18
        while expected > 0:
            if random.random() < expected:
                self.flakes.append([random.randrange(self.width), -1.0, random.uniform(3.5, 7.5)])
            expected -= 1
        alive = []
        for f in self.flakes:
            prev = int(f[1])
            f[1] += f[2] * dt
            ok = True
            for _ in range(int(f[1]) - prev):
                f[1] = min(f[1], prev + 1 + 0.999)  # never skip past an obstacle
                if not self.step_flake(f):
                    ok = False
                    break
                prev += 1
            if ok and f[1] < H:
                alive.append(f)
        self.flakes = alive
        # melt: only exposed snow (nothing settled on top), ground snow lasts longer
        for (x, y) in list(self.settled):
            if (x, y - 1) in self.settled:
                continue
            rate = 1 / 120 if y >= H - 3 else 1 / 45
            if random.random() < rate * dt:
                del self.settled[(x, y)]

    def render(self, t):
        c = [[0.0] * H for _ in range(self.width)]
        for (x, y), k in self.static.items():
            # values are pre-gamma (2.2): 0.3 -> ~7% LED, 0.55 -> ~27%
            if k == "T":
                c[x][y] = 0.6 if (x, y) in self.tree_edge else 0.38
            elif k == "B":
                c[x][y] = 0.45
            elif k == "S":
                centre = (x, y) == (4, H - len(TREE) + 1)
                pulse = 0.65 + 0.35 * math.sin(t * 2.2)
                c[x][y] = 1.0 if centre else pulse * (0.9 if random.random() > 0.03 else 0.2)
            elif k == "G":
                c[x][y] = 0.45
            elif k == "R":
                c[x][y] = 0.55 + 0.25 * math.sin(t * 1.5)
            elif k == "D":
                c[x][y] = 0.9
            elif k == "H":
                c[x][y] = 0.4 + 0.6 * abs(math.sin(t * 2.5))
        for x, y, ph, fr in self.ornaments:
            # blink between a dark "hole" in the tree and full brightness for contrast
            s = math.sin(t * fr * 2 * math.pi + ph)
            c[x][y] = 1.0 * s * s if s > 0 else 0.0
        for (x, y) in self.settled:
            c[x][y] = max(c[x][y], 0.75)
        for x, y, _ in self.flakes:
            yi = int(y)
            if 0 <= yi < H:
                c[x][yi] = max(c[x][yi], 0.8)
        return c
