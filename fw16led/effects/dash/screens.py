"""The dash screens. Each renders a full canvas; most use the left panel for one
reading and the right panel for its partner, mirrored around the keyboard."""
import datetime
import math
import random
import time
from collections import deque

from ...claude import ClaudeUsage
from .draw import (BODY, COLUMN_BOTTOM, PANEL_W, approach, big_digits, blank, clamp01, col,
                   header, labelled_column, put, seconds_bar, stacked, text, two_digits, vbar)
from .sensors import AMBIENT, CPU, DGPU, GPU_TEMP, IGPU, NVME

MAX_CPU_BARS = 16    # more threads than this are averaged in 16 groups of neighbours


def clock_hour(now, twelve_hour):
    return now.hour % 12 or 12 if twelve_hour else now.hour


class Screen:
    title = None          # title card word, or None for no card
    wants_dgpu = False    # True if this screen shows dGPU readings

    def __init__(self, dash):
        self.dash, self.sensors, self.w, self.h = dash, dash.sensors, dash.w, dash.h

    def update(self, dt):
        """Animate; called every frame."""

    def sampled(self):
        """Called after every sensor sample."""


class Title(Screen):
    def __init__(self, dash, word):
        super().__init__(dash)
        self.word = word

    def render(self, t):
        c = blank(self.w, self.h)
        for x in (1, col(1, 2)):                     # mirrored around the keyboard
            stacked(c, self.word, x)
        return c


class Digital(Screen):
    def render(self, t):
        c, now = blank(self.w, self.h), datetime.datetime.now()
        for panel, s in enumerate((f"{clock_hour(now, self.dash.twelve_hour):02d}", f"{now.minute:02d}")):
            big_digits(c, s, col(panel, 0))
        seconds_bar(c, now, self.h - 1)
        return c


class Binary(Screen):
    ROW_PITCH = 8   # rows per bit cell

    def __init__(self, dash):
        super().__init__(dash)
        self.cells = {}  # (panel, col, bit) -> animated 0..1

    def columns(self, now):
        """(panel, x in panel, digit value, highest bit that can ever be set)"""
        hour = clock_hour(now, self.dash.twelve_hour)
        return [(0, 0, hour // 10, 0 if self.dash.twelve_hour else 1), (0, 5, hour % 10, 3),
                (1, 0, now.minute // 10, 2), (1, 5, now.minute % 10, 3)]

    def update(self, dt):
        for panel, x, val, top in self.columns(datetime.datetime.now()):
            for bit in range(top + 1):
                k = (panel, x, bit)
                self.cells[k] = approach(self.cells.get(k, 0.0), float(val >> bit & 1), dt, 12)

    def render(self, t):
        c, now = blank(self.w, self.h), datetime.datetime.now()
        for panel, x0, _, top in self.columns(now):
            for bit in range(top + 1):
                lvl = self.cells.get((panel, x0, bit), 0.0)
                y0 = (3 - bit) * self.ROW_PITCH
                for dx in range(4):
                    for dy in range(6):
                        edge = dx in (0, 3) or dy in (0, 5)
                        put(c, col(panel, x0 + dx), y0 + dy, max(0.3, lvl) if edge else lvl)
        seconds_bar(c, now, self.h - 1)
        return c


class Cpu(Screen):
    title = "CPU"

    def __init__(self, dash):
        super().__init__(dash)
        self.bars, self.peaks, self.hold = [], [], []

    def targets(self):
        cores = self.sensors.cores or [0.0]
        if len(cores) > MAX_CPU_BARS:  # 16 contiguous groups, sizes differing by at most 1
            edges = [i * len(cores) // MAX_CPU_BARS for i in range(MAX_CPU_BARS + 1)]
            cores = [sum(cores[a:b]) / (b - a) for a, b in zip(edges, edges[1:])]
        return cores

    def update(self, dt):
        targets = self.targets()
        if len(self.bars) != len(targets):
            self.bars, self.peaks, self.hold = [0.0] * len(targets), [0.0] * len(targets), [0.0] * len(targets)
        for i, v in enumerate(targets):
            self.bars[i] = approach(self.bars[i], v, dt, 6)
            if self.bars[i] >= self.peaks[i]:
                self.peaks[i], self.hold[i] = self.bars[i], 1.0
            elif self.hold[i] > 0:
                self.hold[i] -= dt
            else:
                self.peaks[i] = max(self.bars[i], self.peaks[i] - 0.25 * dt)

    def render(self, t):
        c = blank(self.w, self.h)
        header(c, 0, two_digits(self.sensors.cpu_total * 100))
        header(c, 1, two_digits(max(self.sensors.cores, default=0) * 100))
        n = len(self.bars)
        left = (n + 1) // 2
        height, bottom = self.h - BODY, self.h - 1
        for i in range(n):
            panel, j = (0, i) if i < left else (1, i - left)
            m = left if panel == 0 else n - left
            bw = max(1, 8 // max(1, m))
            # leave the free column next to the keyboard
            x0 = j * bw if panel == 0 else col(1, PANEL_W - m * bw + j * bw)
            for dx in range(bw):
                vbar(c, x0 + dx, bottom, height, self.bars[i], 1.0 if i % 2 == 0 else 0.7)
                if self.peaks[i] > 0.04:
                    put(c, x0 + dx, bottom - min(height - 1, int(self.peaks[i] * height)), 1.0)
        return c


class Tank:
    """Liquid tank filling one panel below the header, with rising bubbles."""

    def __init__(self, h):
        self.rows = h - BODY - 2          # inside the walls and floor
        self.level, self.bubbles = 0.0, []  # bubble: [x, y_from_bottom]

    def update(self, dt, target):
        self.level = approach(self.level, target or 0.0, dt, 3)
        surf = self.level * self.rows
        for b in self.bubbles:
            b[1] += 5 * dt
        self.bubbles = [b for b in self.bubbles if b[1] < surf - 1]
        if surf > 3 and random.random() < dt * (1 + 3 * self.level):
            self.bubbles.append([random.randint(1, PANEL_W - 2), 0.0])

    def render(self, c, x0, t, present, phase):
        bottom = len(c[0]) - 1
        for y in range(BODY, bottom + 1):
            put(c, x0, y, 0.3)
            put(c, x0 + PANEL_W - 1, y, 0.3)
        for x in range(x0, x0 + PANEL_W):
            put(c, x, bottom, 0.3)
        if not present:
            return
        for x in range(1, PANEL_W - 1):
            wave = 0.6 * math.sin(t * 2.5 + x * 0.9 + phase) if self.level > 0.02 else 0
            surf = self.level * self.rows + wave
            for i in range(self.rows):
                f = clamp01(surf - i)
                put(c, x0 + x, bottom - 1 - i, (0.9 if surf - i < 1.5 else 0.55) * f)
        for bx, by in self.bubbles:
            put(c, x0 + bx, bottom - 1 - int(by), 1.0)


class Ram(Screen):
    title = "RAM"

    def __init__(self, dash):
        super().__init__(dash)
        self.ram, self.swap = Tank(self.h), Tank(self.h)

    def update(self, dt):
        self.ram.update(dt, self.sensors.ram)
        self.swap.update(dt, self.sensors.swap)

    def render(self, t):
        c = blank(self.w, self.h)
        swap = self.sensors.swap
        header(c, 0, two_digits(self.sensors.ram * 100))
        header(c, 1, two_digits(None if swap is None else swap * 100))
        self.ram.render(c, 0, t, True, 0.0)
        self.swap.render(c, col(1, 0), t, swap is not None, 2.0)
        return c


class Temp(Screen):
    title = "TMP"
    wants_dgpu = True
    LAYOUT = ((0, 1, CPU), (0, 5, NVME), (1, 1, GPU_TEMP), (1, 5, AMBIENT))
    LO, HI = 30.0, 100.0

    def __init__(self, dash):
        super().__init__(dash)
        self.level = {}

    def update(self, dt):
        for _, _, k in self.LAYOUT:
            v = self.sensors.temps.get(k)
            target = 0.0 if v is None else clamp01((v - self.LO) / (self.HI - self.LO))
            self.level[k] = approach(self.level.get(k, 0.0), target, dt, 4)

    def render(self, t):
        c = blank(self.w, self.h)
        temps = self.sensors.temps
        header(c, 0, two_digits(temps.get(CPU)))
        header(c, 1, two_digits(temps.get(GPU_TEMP)))
        height = COLUMN_BOTTOM + 1 - BODY
        for panel, x, k in self.LAYOUT:
            v = temps.get(k)
            x0 = col(panel, x)
            labelled_column(c, x0, k, v is not None)
            if v is None:
                continue
            bright = 0.75
            if v >= 80:  # pulse, faster the hotter it gets
                bright = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 2 * math.pi * (0.5 + (v - 80) / 10)))
            for dx in range(3):
                vbar(c, x0 + dx, COLUMN_BOTTOM, height, self.level[k], bright)
            for y in range(BODY, COLUMN_BOTTOM + 1):  # glass tube
                put(c, x0 + 1, y, 0.25)
        return c


class Gpu(Screen):
    title = "GPU"
    wants_dgpu = True

    def __init__(self, dash):
        super().__init__(dash)
        self.rows = COLUMN_BOTTOM + 1 - BODY
        self.hist = {k: deque([0.0] * self.rows, maxlen=self.rows) for k in (IGPU, DGPU)}

    def sampled(self):
        for k, hist in self.hist.items():
            v = self.sensors.gpu[k]
            hist.append(None if v is None else v / 100)

    def render(self, t):
        c = blank(self.w, self.h)
        s = self.sensors
        header(c, 0, two_digits(s.gpu[IGPU]))
        header(c, 1, two_digits(s.gpu[DGPU]) if s.has_dgpu else "  ")
        for panel, k, present in ((0, IGPU, s.has_igpu), (1, DGPU, s.has_dgpu)):
            labelled_column(c, col(panel, 3), k, present)
            if k == DGPU and present and not s.dgpu_awake:
                for i, ch in enumerate("OFF"):  # dGPU is runtime-suspended
                    text(c, ch, col(panel, 3), BODY + 2 + i * 7, 0.45)
                continue
            for i, v in enumerate(self.hist[k]):
                if not v:
                    continue
                half = v * PANEL_W / 2
                bright = 0.45 + 0.55 * (i + 1) / self.rows  # newest (bottom) brightest
                for x in range(PANEL_W):
                    put(c, col(panel, x), BODY + i,
                        bright * clamp01(half - abs(x + 0.5 - PANEL_W / 2) + 0.5))
        return c


class Fan(Screen):
    title = "FAN"
    CENTER_Y = 13   # rotor centre row

    def __init__(self, dash):
        super().__init__(dash)
        self.rpm, self.phase, self.air = [0.0, 0.0], [0.0, 0.0], [[], []]

    def reading(self, i):
        """RPM of fan `i`, or None if it is missing or unreadable."""
        fans = self.sensors.fans
        return fans[i] if i < len(fans) else None

    def update(self, dt):
        for i in range(2):
            self.rpm[i] = approach(self.rpm[i], self.reading(i) or 0, dt, 2)
            # rpm/1500 rev/s stays under the 3-blade aliasing limit at 30 fps
            self.phase[i] = (self.phase[i] + self.rpm[i] / 1500 * 2 * math.pi * dt) % (2 * math.pi)
            speed = 8 + self.rpm[i] / 200
            for a in self.air[i]:
                a[1] += speed * dt
            self.air[i] = [a for a in self.air[i] if a[1] < self.h + 3]
            if random.random() < dt * self.rpm[i] / 150:
                self.air[i].append([random.randint(1, PANEL_W - 2), float(self.CENTER_Y + 6)])

    def render(self, t):
        c = blank(self.w, self.h)
        cy = self.CENTER_Y
        for i in range(2):
            x0, rpm = col(i, 0), self.reading(i)
            header(c, i, two_digits(None if rpm is None else rpm / 100))
            if rpm is None:
                continue
            for x in range(PANEL_W):
                for y in range(cy - 5, cy + 6):
                    dx, dy = x - PANEL_W // 2, y - cy
                    r = math.hypot(dx, dy)
                    if r < 1.2:
                        put(c, x0 + x, y, 1.0)
                    elif r <= 4.4:
                        blade = math.cos(3 * (math.atan2(dy, dx) - self.phase[i]))
                        put(c, x0 + x, y, clamp01((blade - 0.25) / 0.75) * (1.1 - r / 8))
                    elif r <= 5.2:
                        put(c, x0 + x, y, 0.25)  # housing ring
            for ax, ay in self.air[i]:
                for k in range(3):
                    if ay - k >= cy + 6:
                        put(c, x0 + ax, int(ay) - k, 0.6 - 0.18 * k)
        return c


def rate_unit(bps):
    for unit, size in (("G", 1e9), ("M", 1e6), ("K", 1e3)):
        if bps >= size:
            return unit
    return "B"


class Net(Screen):
    title = "NET"

    def __init__(self, dash):
        super().__init__(dash)
        self.drops = [[], []]  # [x, y, speed]

    @staticmethod
    def intensity(bps):  # ~300 B/s -> 0, ~30 MB/s -> 1
        return clamp01((math.log10(bps + 1) - 2.5) / 5)

    def update(self, dt):
        for i, bps in enumerate((self.sensors.rx, self.sensors.tx)):
            k = self.intensity(bps)
            for d in self.drops[i]:
                d[1] += d[2] * dt
            self.drops[i] = [d for d in self.drops[i] if d[1] < self.h - BODY + 4]
            if bps > 0 and random.random() < dt * (1 + 40 * k):
                self.drops[i].append([random.randint(0, PANEL_W - 1), 0.0, random.uniform(10, 16) + 30 * k])

    def render(self, t):
        c = blank(self.w, self.h)
        header(c, 0, "↓" + rate_unit(self.sensors.rx))
        header(c, 1, "↑" + rate_unit(self.sensors.tx))
        span = self.h - BODY
        for i in range(2):
            for x, pos, _ in self.drops[i]:
                for k in range(4):
                    p = int(pos) - k
                    if 0 <= p < span:
                        y = BODY + p if i == 0 else self.h - 1 - p  # down vs up
                        put(c, col(i, x), y, 1.0 if k == 0 else 0.5 - 0.13 * k)
        return c


class Battery(Screen):
    title = "BAT"

    def __init__(self, dash):
        super().__init__(dash)
        self.level = 0.0

    def update(self, dt):
        if self.sensors.bat:
            self.level = approach(self.level, self.sensors.bat.capacity / 100, dt, 3)

    def render(self, t):
        c = blank(self.w, self.h)
        bat = self.sensors.bat
        if not bat:
            header(c, 0, "--")
            header(c, 1, "--")
            return c
        for x in range(3, 6):                       # nub
            put(c, x, 0, 0.5)
            put(c, x, 1, 0.5)
        for y in range(2, self.h):                  # outline
            put(c, 0, y, 0.5)
            put(c, PANEL_W - 1, y, 0.5)
        for x in range(PANEL_W):
            put(c, x, 2, 0.5)
            put(c, x, self.h - 1, 0.5)
        low = self.sensors.battery_low(max(15, self.dash.alert_battery))  # never None here
        bright = 0.8 if not low else 0.35 + 0.55 * (math.sin(t * 2 * math.pi) > 0)
        bottom = self.h - 3
        rows = bottom - 3                           # inside the outline
        fill = self.level * rows
        band = (t / 1.5 % 1) * (rows + 6) - 3       # charging pulse travelling up
        for i in range(rows):
            v = bright * clamp01(fill - i)
            if bat.charging and v > 0:
                v = min(1.0, v + 0.5 * max(0.0, 1 - abs(i - band) / 3))
            for x in range(2, 7):
                put(c, x, bottom - i, v)
        if bat.capacity >= 100:
            stacked(c, "100", col(1, 2))
        else:
            big_digits(c, f"{bat.capacity:02d}", col(1, 0))
        return c


def countdown(seconds):
    """Two lines for the time to a reset, always with a unit letter: "6D" "04"
    (days, hours) or "3H" "24" (hours, minutes). From 10 to 23 hours the minutes
    do not fit: "23" " H". Rounded up to the minute."""
    minutes = max(0, math.ceil(seconds / 60))
    hours = minutes // 60
    if hours >= 24:
        return f"{min(9, hours // 24)}D", f"{hours % 24:02d}"
    if hours >= 10:
        return str(hours), " H"
    return f"{hours}H", f"{minutes % 60:02d}"


class Embers:
    """Glowing pile in the middle of one panel, as high as the limit is used,
    with sparks rising from its top."""

    ROWS = 16          # BODY .. BODY + ROWS - 1

    def __init__(self):
        self.level, self.used_up, self.present = 0.0, False, False
        self.sparks = []   # [x, rows above the floor, speed]
        # (phase, speed) of each ember's flicker
        self.cells = [[(random.uniform(0, 2 * math.pi), random.uniform(1.5, 4.0))
                       for _ in range(self.ROWS)] for _ in range(PANEL_W)]

    def surface(self, x, t):
        """Height of the pile in rows at column `x`: uneven, except empty or full."""
        rows = self.level * self.ROWS
        uneven = clamp01(min(rows, self.ROWS - rows) / 2)
        return max(0.6, rows + uneven * 0.8 * math.sin(x * 1.7 + 0.4 * math.sin(t * 0.7 + x)))

    def update(self, dt, used):
        """`used`: percent, or None for no data."""
        self.present = bool(used)     # nothing to show at 0 % or without data
        self.used_up = self.present and used >= 100
        if not self.present:
            self.level, self.sparks = 0.0, []
            return
        self.level = 1.0 if self.used_up else approach(self.level, used / 100, dt, 3)
        for s in self.sparks:
            s[1] += s[2] * dt
        self.sparks = [s for s in self.sparks if s[1] < self.ROWS] if not self.used_up else []
        top = self.level * self.ROWS
        if not self.used_up and top < self.ROWS - 1 and random.random() < dt * (0.7 + 3 * self.level):
            self.sparks.append([random.randrange(PANEL_W), top, random.uniform(4, 8)])

    def render(self, c, x0, t):
        if not self.present:
            return
        floor = BODY + self.ROWS - 1
        pulse = 0.5 + 0.5 * math.sin(t * 2 * math.pi * 0.8)
        for x in range(PANEL_W):
            surf = self.ROWS if self.used_up else self.surface(x, t)
            for i in range(self.ROWS):
                fill = clamp01(surf - i)
                if not fill:
                    break
                phase, speed = self.cells[x][i]
                flicker = 0.5 + 0.5 * math.sin(t * speed + phase)
                if self.used_up:
                    v = (0.3 + 0.7 * pulse) * (0.75 + 0.25 * flicker)
                else:
                    v = 0.35 + 0.4 * flicker ** 2 + (0.25 if surf - i < 1.5 else 0.0)
                put(c, x0 + x, floor - i, v * fill)
        for x, pos, _ in self.sparks:
            above = pos - self.surface(x, t)
            if above >= 0:
                put(c, x0 + x, floor - int(pos), max(0.3, 1.0 - above / 10))


class Claude(Screen):
    """Claude limits: 5-hour on the left panel, weekly on the right."""

    title = "AI"

    def __init__(self, dash):
        super().__init__(dash)
        self.usage = ClaudeUsage()
        self.usage.start()     # only screens in the rotation are constructed
        self.embers = Embers(), Embers()

    def sampled(self):
        self.usage.reload()

    def update(self, dt):
        for embers, limit in zip(self.embers, self.usage.limits(time.time())):
            embers.update(dt, limit.used)

    def render(self, t):
        c, now = blank(self.w, self.h), time.time()
        for panel, (embers, limit) in enumerate(zip(self.embers, self.usage.limits(now))):
            if limit.used is None:
                header(c, panel, "--")
                continue
            if limit.used < 100:
                header(c, panel, two_digits(min(99, int(limit.used + 1e-6))))  # 99.6 is not used up
            embers.render(c, col(panel, 0), t)
            if limit.used > 0 and limit.resets_at is not None:
                for y, line in zip((self.h - 11, self.h - 5), countdown(limit.resets_at - now)):
                    text(c, line, col(panel, 1), y)
        return c


SCREENS = {"digital": Digital, "binary": Binary, "cpu": Cpu, "ram": Ram, "temp": Temp,
           "gpu": Gpu, "fan": Fan, "net": Net, "bat": Battery,
           "claude": Claude}
