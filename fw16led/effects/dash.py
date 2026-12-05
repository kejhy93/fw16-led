"""Dashboard: clocks and live hardware screens that rotate with transitions.

Screens (pick and order them with --screens):
    digital  big HH (left) / MM (right) digits, seconds bar on the bottom row
    binary   BCD binary clock: hours left, minutes right, seconds bar
    cpu      one bar per CPU thread (8 per panel) with peak dots
             header: total % | busiest thread %
    ram      liquid tanks: RAM left, swap right.  header: RAM % | swap %
    temp     thermometers C=CPU N=NVMe | G=GPU A=ambient (30-100 C), pulsing when hot
             header: CPU C | GPU C
    gpu      scrolling load history: I=integrated left, D=discrete right
             header: iGPU % | dGPU %  ("--" / OFF while the dGPU sleeps)
    fan      spinning rotors whose speed follows the real fan RPM, with airflow
             header: RPM/100 for each fan
    net      download falls down the left panel, upload rises on the right
             header: arrow + unit (B/K/M/G per second)
    bat      battery icon (pulses while charging, blinks when low) and charge %

The discrete GPU is only read while the gpu/temp screen is on, and only if it
is already awake, so the dashboard never wakes it. While one of those screens is
shown, polling it every 0.5 s may keep an awake dGPU from suspending.
"""
import argparse
import datetime
import glob
import math
import os
import random
import re
from collections import deque

from ..panels import W_PANEL

P = W_PANEL          # panel width (9)
BODY = 6             # first row below the 5-row header + 1 blank row
SAMPLE_EVERY = 0.5   # seconds between sensor reads
TRANS_TIME = 0.45    # seconds per transition
TITLE_TIME = 1.0     # seconds a title card is held

FONT = {
    "0": "111 101 101 101 111", "1": "010 110 010 010 111", "2": "111 001 111 100 111",
    "3": "111 001 111 001 111", "4": "101 101 111 001 001", "5": "111 100 111 001 111",
    "6": "111 100 111 101 111", "7": "111 001 010 010 010", "8": "111 101 111 101 111",
    "9": "111 101 111 001 111",
    "A": "010 101 111 101 101", "B": "110 101 110 101 110", "C": "111 100 100 100 111",
    "D": "110 101 101 101 110", "E": "111 100 110 100 111", "F": "111 100 110 100 100",
    "G": "111 100 101 101 111", "I": "111 010 010 010 111", "K": "101 101 110 101 101",
    "M": "101 111 111 101 101", "N": "110 101 101 101 101", "O": "111 101 101 101 111",
    "P": "111 101 111 100 100", "R": "110 101 110 101 101", "T": "111 010 010 010 010",
    "U": "101 101 101 101 111",
    "-": "000 000 111 000 000", " ": "000 000 000 000 000",
    "↓": "010 010 010 111 010", "↑": "010 111 010 010 010",
}
FONT = {k: v.split() for k, v in FONT.items()}

PCI_RE = re.compile(r"/[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.\d")


# ---------------------------------------------------------------- drawing

def blank(w, h):
    return [[0.0] * h for _ in range(w)]


def put(c, x, y, v):
    """Max-blend one pixel, silently clipping (also handles a single panel)."""
    if 0 <= x < len(c) and 0 <= y < len(c[0]) and v > c[x][y]:
        c[x][y] = v


def text(c, s, x, y, v=1.0, scale=1, gap=1):
    for ch in s:
        for gy, row in enumerate(FONT.get(ch, FONT[" "])):
            for gx, bit in enumerate(row):
                if bit == "1":
                    for sx in range(scale):
                        for sy in range(scale):
                            put(c, x + gx * scale + sx, y + gy * scale + sy, v)
        x += 3 * scale + gap


def header(c, panel, s, v=1.0):
    """Up to two 3x5 glyphs centred on rows 0-4 of a panel."""
    text(c, s, panel * P + (P - (4 * len(s) - 1)) // 2, 0, v)


def two(value):
    return "--" if value is None else str(max(0, min(99, int(round(value))))).rjust(2)


def clamp01(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def approach(cur, target, dt, rate):
    return cur + (target - cur) * (1 - math.exp(-rate * dt))


def seconds_bar(c, now, y):
    filled = (now.second + now.microsecond / 1e6) / 60 * len(c)
    for x in range(len(c)):
        put(c, x, y, 0.75 * clamp01(filled - x))


def vbar(c, x, bottom, height, level, v):
    """Vertical bar filling `level` (0..1) of `height` rows upward from `bottom`."""
    fill = level * height
    for i in range(height):
        put(c, x, bottom - i, v * clamp01(fill - i))


# ---------------------------------------------------------------- sensors

def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def _read_int(path):
    try:
        return int(_read(path))
    except (TypeError, ValueError):
        return None


class Sensors:
    """Reads /proc and /sys. Every value is None/empty when unavailable."""

    def __init__(self):
        self.cores, self.cpu_total = [], 0.0
        self.ram, self.swap = 0.0, None
        self.temps = {}                  # letter -> degrees C or None
        self.gpu = {"I": None, "D": None}
        self.dgpu_awake = False
        self.fans = []
        self.rx = self.tx = 0.0          # bytes/s
        self.bat = None                  # (capacity, charging, plugged)
        self._stat = self._net = None
        self._discover()
        self.sample(dgpu=False)

    def _discover(self):
        gpus = []
        for card in glob.glob("/sys/class/drm/card*"):
            busy = card + "/device/gpu_busy_percent"
            if re.fullmatch(r"card\d+", os.path.basename(card)) and os.path.exists(busy):
                dev = os.path.realpath(card + "/device")
                gpus.append((len(PCI_RE.findall(dev)), dev, busy))
        gpus.sort()  # the discrete GPU sits behind more PCI bridges
        self.igpu = gpus[0] if gpus else None
        self.dgpu = gpus[-1] if len(gpus) > 1 else None

        cpu, cros_cpu, nvme, amb, gi, gd, fans, other_fans = [], [], [], [], [], [], [], []
        for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
            name = _read(h + "/name")
            dev = os.path.realpath(h + "/device") if os.path.exists(h + "/device") else ""
            t = {}
            for p in sorted(glob.glob(h + "/temp*_input")):
                t[_read(p[:-6] + "_label") or os.path.basename(p)] = p
            first = next(iter(t.values()), None)
            if name == "k10temp":
                cpu.append(t.get("Tctl", first))
            elif name == "coretemp":
                cpu.append(t.get("Package id 0", first))
            elif name == "nvme":
                nvme.append(t.get("Composite", first))
            elif name == "cros_ec":
                amb += [p for l, p in t.items() if l.startswith("ambient")][:1]
                cros_cpu += [p for l, p in t.items() if l.startswith("cpu")][:1]
                fans += sorted(glob.glob(h + "/fan*_input"))
            elif name == "amdgpu":
                p = t.get("junction", t.get("edge", first))
                if self.dgpu and dev == self.dgpu[1]:
                    gd.append(p)
                elif self.igpu and dev == self.igpu[1]:
                    gi.append(p)
            else:
                other_fans += sorted(glob.glob(h + "/fan*_input"))
        self.temp_paths = {"C": cpu or cros_cpu, "N": nvme, "A": amb}
        self.gpu_temp_paths = (gd, True) if self.dgpu else (gi, False)
        self.fan_paths = fans or other_fans

        self.bat_paths, self.mains = [], []
        for ps in sorted(glob.glob("/sys/class/power_supply/*")):
            kind = _read(ps + "/type")
            # scope=Device marks peripherals (mice, headsets), not system batteries
            if kind == "Battery" and _read(ps + "/present") != "0" and _read(ps + "/scope") != "Device":
                self.bat_paths.append(ps)
            elif kind == "Mains":
                self.mains.append(ps)

    def sample(self, dgpu, dt=SAMPLE_EVERY):
        # CPU: busy fraction per thread from /proc/stat deltas
        stat = {}
        try:
            with open("/proc/stat") as f:
                for line in f:
                    if line.startswith("cpu"):
                        p = line.split()
                        vals = [int(v) for v in p[1:9]]
                        stat[p[0]] = (sum(vals), vals[3] + vals[4])
        except (OSError, ValueError, IndexError):
            stat = {}
        ok = "cpu" in stat  # unreadable: keep the last readings and the old baseline
        if ok and self._stat:
            def busy(k):
                t0, i0 = self._stat.get(k, stat[k])
                t1, i1 = stat[k]
                return clamp01(1 - (i1 - i0) / (t1 - t0)) if t1 > t0 else 0.0
            self.cpu_total = busy("cpu")
            self.cores = [busy(k) for k in sorted((k for k in stat if k != "cpu"),
                                                   key=lambda k: int(k[3:]))]
        if ok:
            self._stat = stat

        mem = {}
        try:
            with open("/proc/meminfo") as f:
                for line in f:
                    k, v = line.split(":", 1)
                    mem[k] = int(v.split()[0])
        except (OSError, ValueError, IndexError):
            mem = {}
        if mem.get("MemTotal"):
            self.ram = 1 - mem.get("MemAvailable", 0) / mem["MemTotal"]
            st = mem.get("SwapTotal", 0)
            self.swap = (1 - mem.get("SwapFree", 0) / st) if st else None

        # Never wake a runtime-suspended dGPU: only read it when it is known to be up.
        # "unsupported" = runtime PM disabled, so the device is always powered.
        # An unreadable status is not proof it is awake.
        self.dgpu_awake = bool(self.dgpu) and \
            _read(self.dgpu[1] + "/power/runtime_status") in ("active", "unsupported")
        read_d = dgpu and self.dgpu_awake

        def hottest(paths):
            vals = [v for v in (_read_int(p) for p in paths if p) if v is not None]
            return max(vals) / 1000 if vals else None
        self.temps = {k: hottest(v) for k, v in self.temp_paths.items()}
        paths, is_d = self.gpu_temp_paths
        self.temps["G"] = hottest(paths) if (read_d or not is_d) else None

        self.gpu["I"] = _read_int(self.igpu[2]) if self.igpu else None
        self.gpu["D"] = _read_int(self.dgpu[2]) if read_d else None

        self.fans = [v for v in (_read_int(p) for p in self.fan_paths) if v is not None]

        rx = tx = 0
        try:
            with open("/proc/net/dev") as f:
                for line in f.readlines()[2:]:
                    name, data = line.rsplit(":", 1)  # names may contain ':'
                    if os.path.exists(f"/sys/class/net/{name.strip()}/device"):  # physical NICs only
                        d = data.split()
                        rx += int(d[0])
                        tx += int(d[8])
        except (OSError, ValueError, IndexError):
            rx = None  # keep the old baseline so the next good read isn't a fake burst
        if rx is not None:
            if self._net and dt > 0:
                self.rx = max(0, rx - self._net[0]) / dt
                self.tx = max(0, tx - self._net[1]) / dt
            self._net = (rx, tx)

        if self.bat_paths:
            # Combine every pack: charge-weighted capacity, falling back to a plain
            # average when packs don't report energy/charge.
            caps, now, full, statuses = [], 0, 0, []
            for b in self.bat_paths:
                cap = _read_int(b + "/capacity")
                if cap is None:
                    continue
                caps.append(cap)
                statuses.append(_read(b + "/status") or "")
                n = _read_int(b + "/energy_now") or _read_int(b + "/charge_now")
                f = _read_int(b + "/energy_full") or _read_int(b + "/charge_full")
                if n is not None and f:
                    now, full = now + n, full + f
            if not caps:
                self.bat = None
            else:
                cap = round(100 * now / full) if full and len(caps) > 1 else round(sum(caps) / len(caps))
                plugged = any(s in ("Charging", "Full", "Not charging") for s in statuses) or \
                    any(_read(m + "/online") == "1" for m in self.mains)
                self.bat = (min(100, cap), "Charging" in statuses, plugged)


# ---------------------------------------------------------------- screens

class Screen:
    title = None

    def __init__(self, dash):
        self.d, self.s, self.w, self.h = dash, dash.sensors, dash.w, dash.h

    def update(self, dt):
        pass


class Digital(Screen):
    def render(self, t):
        c, now = blank(self.w, self.h), datetime.datetime.now()
        hour = now.hour % 12 or 12 if self.d.twelve else now.hour
        for panel, s in enumerate((f"{hour:02d}", f"{now.minute:02d}")):
            text(c, s[0], panel * P, 0, scale=3)
            text(c, s[1], panel * P, 17, scale=3)
        seconds_bar(c, now, self.h - 1)
        return c


class Binary(Screen):
    # (panel, x in panel, value getter, highest bit that can ever be set)
    def __init__(self, dash):
        super().__init__(dash)
        self.cells = {}  # (panel, col, bit) -> animated 0..1

    def columns(self, now):
        hour = now.hour % 12 or 12 if self.d.twelve else now.hour
        return [(0, 0, hour // 10, 0 if self.d.twelve else 1), (0, 5, hour % 10, 3),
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
                y0 = (3 - bit) * 8
                for dx in range(4):
                    for dy in range(6):
                        edge = dx in (0, 3) or dy in (0, 5)
                        put(c, panel * P + x0 + dx, y0 + dy, max(0.3, lvl) if edge else lvl)
        seconds_bar(c, now, self.h - 1)
        return c


class Title(Screen):
    def __init__(self, dash, word):
        super().__init__(dash)
        self.word = word

    def render(self, t):
        c = blank(self.w, self.h)
        for panel, x in ((0, 1), (1, P + 2)):  # mirrored around the keyboard
            for i, ch in enumerate(self.word[:3]):
                text(c, ch, x, i * 12, scale=2)
        return c


class Cpu(Screen):
    title = "CPU"

    def __init__(self, dash):
        super().__init__(dash)
        self.bars, self.peaks, self.hold = [], [], []

    def targets(self):
        cores = self.s.cores or [0.0]
        if len(cores) > 16:  # average neighbours down to 16 bars
            n = math.ceil(len(cores) / 16)
            cores = [sum(cores[i:i + n]) / len(cores[i:i + n]) for i in range(0, len(cores), n)]
        return cores

    def update(self, dt):
        tg = self.targets()
        if len(self.bars) != len(tg):
            self.bars, self.peaks, self.hold = [0.0] * len(tg), [0.0] * len(tg), [0.0] * len(tg)
        for i, v in enumerate(tg):
            self.bars[i] = approach(self.bars[i], v, dt, 6)
            if self.bars[i] >= self.peaks[i]:
                self.peaks[i], self.hold[i] = self.bars[i], 1.0
            elif self.hold[i] > 0:
                self.hold[i] -= dt
            else:
                self.peaks[i] = max(self.bars[i], self.peaks[i] - 0.25 * dt)

    def render(self, t):
        c = blank(self.w, self.h)
        header(c, 0, two(self.s.cpu_total * 100))
        header(c, 1, two(max(self.s.cores, default=0) * 100))
        n = len(self.bars)
        left = (n + 1) // 2
        height, bottom = self.h - BODY, self.h - 1
        for i in range(n):
            panel, j = (0, i) if i < left else (1, i - left)
            m = left if panel == 0 else n - left
            bw = max(1, 8 // max(1, m))
            x0 = j * bw if panel == 0 else P + (P - m * bw) + j * bw  # free column next to the keyboard
            for dx in range(bw):
                vbar(c, x0 + dx, bottom, height, self.bars[i], 1.0 if i % 2 == 0 else 0.7)
                if self.peaks[i] > 0.04:
                    put(c, x0 + dx, bottom - min(height - 1, int(self.peaks[i] * height)), 1.0)
        return c


class Tank:
    def __init__(self):
        self.level, self.bubbles = 0.0, []  # bubble: [x, y_from_bottom]

    def update(self, dt, target):
        self.level = approach(self.level, target or 0.0, dt, 3)
        surf = self.level * 26
        for b in self.bubbles:
            b[1] += 5 * dt
        self.bubbles = [b for b in self.bubbles if b[1] < surf - 1]
        if surf > 3 and random.random() < dt * (1 + 3 * self.level):
            self.bubbles.append([random.randint(1, 7), 0.0])

    def render(self, c, x0, t, present, phase):
        bottom = len(c[0]) - 1
        for y in range(BODY, bottom + 1):
            put(c, x0, y, 0.3)
            put(c, x0 + P - 1, y, 0.3)
        for x in range(x0, x0 + P):
            put(c, x, bottom, 0.3)
        if not present:
            return
        for x in range(1, P - 1):
            surf = self.level * 26 + (0.6 * math.sin(t * 2.5 + x * 0.9 + phase) if self.level > 0.02 else 0)
            for i in range(26):
                f = clamp01(surf - i)
                put(c, x0 + x, bottom - 1 - i, (0.9 if surf - i < 1.5 else 0.55) * f)
        for bx, by in self.bubbles:
            put(c, x0 + bx, bottom - 1 - int(by), 1.0)


class Ram(Screen):
    title = "RAM"

    def __init__(self, dash):
        super().__init__(dash)
        self.ram, self.swap = Tank(), Tank()

    def update(self, dt):
        self.ram.update(dt, self.s.ram)
        self.swap.update(dt, self.s.swap)

    def render(self, t):
        c = blank(self.w, self.h)
        header(c, 0, two(self.s.ram * 100))
        header(c, 1, two(None if self.s.swap is None else self.s.swap * 100))
        self.ram.render(c, 0, t, True, 0.0)
        self.swap.render(c, P, t, self.s.swap is not None, 2.0)
        return c


def labelled_column(c, x0, letter, present):
    """Letter on the bottom 5 rows, under a column that spans BODY..27."""
    text(c, letter, x0, 29, 1.0 if present else 0.3)


class Temp(Screen):
    title = "TMP"
    LAYOUT = ((0, 1, "C"), (0, 5, "N"), (1, 1, "G"), (1, 5, "A"))
    LO, HI = 30.0, 100.0

    def __init__(self, dash):
        super().__init__(dash)
        self.level = {}

    def update(self, dt):
        for _, _, k in self.LAYOUT:
            v = self.s.temps.get(k)
            target = 0.0 if v is None else clamp01((v - self.LO) / (self.HI - self.LO))
            self.level[k] = approach(self.level.get(k, 0.0), target, dt, 4)

    def render(self, t):
        c = blank(self.w, self.h)
        header(c, 0, two(self.s.temps.get("C")))
        header(c, 1, two(self.s.temps.get("G")))
        height, bottom = 28 - BODY, 27
        for panel, x, k in self.LAYOUT:
            v = self.s.temps.get(k)
            x0 = panel * P + x
            labelled_column(c, x0, k, v is not None)
            if v is None:
                continue
            bright = 0.75
            if v >= 80:  # pulse, faster the hotter it gets
                bright = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 2 * math.pi * (0.5 + (v - 80) / 10)))
            for dx in range(3):
                vbar(c, x0 + dx, bottom, height, self.level[k], bright)
            for y in range(BODY, bottom + 1):  # glass tube
                put(c, x0 + 1, y, 0.25)
        return c


class Gpu(Screen):
    title = "GPU"
    ROWS = 28 - BODY

    def __init__(self, dash):
        super().__init__(dash)
        self.hist = {k: deque([0.0] * self.ROWS, maxlen=self.ROWS) for k in "ID"}
        self.d.on_sample.append(self.sampled)

    def sampled(self):
        for k in "ID":
            v = self.s.gpu[k]
            self.hist[k].append(None if v is None else v / 100)

    def render(self, t):
        c = blank(self.w, self.h)
        has_d = self.s.dgpu is not None
        header(c, 0, two(self.s.gpu["I"]))
        header(c, 1, two(self.s.gpu["D"]) if has_d else "  ")
        for panel, k in ((0, "I"), (1, "D")):
            present = (self.s.igpu if k == "I" else self.s.dgpu) is not None
            labelled_column(c, panel * P + 3, k, present)
            if k == "D" and has_d and not self.s.dgpu_awake:
                for i, ch in enumerate("OFF"):  # dGPU is runtime-suspended
                    text(c, ch, panel * P + 3, BODY + 2 + i * 7, 0.45)
                continue
            for i, v in enumerate(self.hist[k]):
                if not v:
                    continue
                half = v * P / 2
                bright = 0.45 + 0.55 * (i + 1) / self.ROWS  # newest (bottom) brightest
                for x in range(P):
                    put(c, panel * P + x, BODY + i, bright * clamp01(half - abs(x + 0.5 - P / 2) + 0.5))
        return c


class Fan(Screen):
    title = "FAN"
    CY = 13

    def __init__(self, dash):
        super().__init__(dash)
        self.rpm, self.phase, self.air = [0.0, 0.0], [0.0, 0.0], [[], []]

    def update(self, dt):
        for i in range(2):
            target = self.s.fans[i] if i < len(self.s.fans) else 0
            self.rpm[i] = approach(self.rpm[i], target, dt, 2)
            # rpm/1500 rev/s stays under the 3-blade aliasing limit at 30 fps
            self.phase[i] = (self.phase[i] + self.rpm[i] / 1500 * 2 * math.pi * dt) % (2 * math.pi)
            speed = 8 + self.rpm[i] / 200
            for a in self.air[i]:
                a[1] += speed * dt
            self.air[i] = [a for a in self.air[i] if a[1] < self.h + 3]
            if random.random() < dt * self.rpm[i] / 150:
                self.air[i].append([random.randint(1, 7), float(self.CY + 6)])

    def render(self, t):
        c = blank(self.w, self.h)
        for i in range(2):
            x0 = i * P
            present = i < len(self.s.fans)
            header(c, i, two(self.s.fans[i] / 100) if present else "--")
            if not present:
                continue
            for x in range(P):
                for y in range(self.CY - 5, self.CY + 6):
                    dx, dy = x - 4, y - self.CY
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
                    if ay - k >= self.CY + 6:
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
        for i, bps in enumerate((self.s.rx, self.s.tx)):
            k = self.intensity(bps)
            for d in self.drops[i]:
                d[1] += d[2] * dt
            self.drops[i] = [d for d in self.drops[i] if d[1] < self.h - BODY + 4]
            if bps > 0 and random.random() < dt * (1 + 40 * k):
                self.drops[i].append([random.randint(0, P - 1), 0.0, random.uniform(10, 16) + 30 * k])

    def render(self, t):
        c = blank(self.w, self.h)
        header(c, 0, "↓" + rate_unit(self.s.rx))
        header(c, 1, "↑" + rate_unit(self.s.tx))
        span = self.h - BODY
        for i in range(2):
            for x, pos, _ in self.drops[i]:
                for k in range(4):
                    p = int(pos) - k
                    if 0 <= p < span:
                        y = BODY + p if i == 0 else self.h - 1 - p  # down vs up
                        put(c, i * P + x, y, 1.0 if k == 0 else 0.5 - 0.13 * k)
        return c


class Battery(Screen):
    title = "BAT"

    def __init__(self, dash):
        super().__init__(dash)
        self.level = 0.0

    def update(self, dt):
        if self.s.bat:
            self.level = approach(self.level, self.s.bat[0] / 100, dt, 3)

    def render(self, t):
        c = blank(self.w, self.h)
        bat = self.s.bat
        if not bat:
            header(c, 0, "--")
            header(c, 1, "--")
            return c
        cap, charging, plugged = bat
        for x in range(3, 6):                       # nub
            put(c, x, 0, 0.5)
            put(c, x, 1, 0.5)
        for y in range(2, self.h):                  # outline
            put(c, 0, y, 0.5)
            put(c, P - 1, y, 0.5)
        for x in range(P):
            put(c, x, 2, 0.5)
            put(c, x, self.h - 1, 0.5)
        low = not plugged and cap <= max(15, self.d.alert_battery)
        bright = 0.8 if not low else 0.35 + 0.55 * (math.sin(t * 2 * math.pi) > 0)
        rows, bottom = 28, self.h - 3
        fill = self.level * rows
        band = (t / 1.5 % 1) * (rows + 6) - 3       # charging pulse travelling up
        for i in range(rows):
            v = bright * clamp01(fill - i)
            if charging and v > 0:
                v = min(1.0, v + 0.5 * max(0.0, 1 - abs(i - band) / 3))
            for x in range(2, 7):
                put(c, x, bottom - i, v)
        if cap >= 100:
            for i, ch in enumerate("100"):
                text(c, ch, P + 2, i * 12, scale=2)
        else:
            s = f"{cap:02d}"
            text(c, s[0], P, 0, scale=3)
            text(c, s[1], P, 17, scale=3)
        return c


SCREENS = {"digital": Digital, "binary": Binary, "cpu": Cpu, "ram": Ram, "temp": Temp,
           "gpu": Gpu, "fan": Fan, "net": Net, "bat": Battery}
DEFAULT_SCREENS = "digital,cpu,ram,temp,gpu,binary,fan,net,bat"


# ---------------------------------------------------------------- effect

class Dash:
    name = "dash"
    help = "rotating clock + system monitor (CPU, RAM, temps, GPU, fans, network, battery)"
    defaults = {"fps": 30, "brightness": 120}

    @classmethod
    def add_args(cls, p):
        p.add_argument("--screens", default=DEFAULT_SCREENS,
                       help=f"comma-separated rotation from: {', '.join(SCREENS)} "
                            f"(default: {DEFAULT_SCREENS})")
        p.add_argument("--duration", type=float, default=15.0, help="seconds per screen (default 15)")
        p.add_argument("--transition", choices=("slide", "fade", "none"), default="slide",
                       help="how screens change (default slide)")
        p.add_argument("--titles", action=argparse.BooleanOptionalAction, default=True,
                       help="show a title card (CPU, RAM, ...) before each hardware screen")
        p.add_argument("--12h", dest="twelve", action="store_true", help="12-hour clock")
        p.add_argument("--alert-temp", type=float, default=0,
                       help="jump to the temp screen while CPU is at or above this many C (0 = off)")
        p.add_argument("--alert-battery", type=int, default=10,
                       help="jump to the battery screen when discharging at or below this %% (0 = off)")

    def __init__(self, width, height, args):
        self.w, self.h = width, height
        self.twelve = args.twelve
        self.duration = max(1.0, args.duration)
        self.transition = args.transition
        self.titles = args.titles
        self.alert_temp, self.alert_battery = args.alert_temp, args.alert_battery

        names = [n.strip() for n in args.screens.split(",") if n.strip()]
        bad = [n for n in names if n not in SCREENS]
        if bad or not names:
            raise SystemExit(f"fw16led dash: unknown screen(s) {', '.join(bad) or '(none)'}; "
                             f"choose from {', '.join(SCREENS)}")
        self.on_sample = []
        self.sensors = Sensors()
        self.screens = {n: SCREENS[n](self) for n in set(names) | {"temp", "bat"}}
        self.order = names
        self.idx = 0
        self.target = self.screens[names[0]]  # the real screen being shown / headed to
        self.cur, self.nxt, self.pending = self.target, None, None
        if self.titles and self.target.title:  # open on its title card like every other screen
            self.cur, self.pending = Title(self, self.target.title), self.target
        self.p = self.elapsed = 0.0
        self.since_sample = 0.0

    # -- scheduling
    def go(self, screen):
        self.target = screen
        if self.titles and screen.title:
            self.start(Title(self, screen.title))
            self.pending = screen
        else:
            self.start(screen)
            self.pending = None

    def start(self, scene):
        if self.transition == "none":
            self.cur, self.nxt = scene, None
        else:
            self.nxt, self.p = scene, 0.0
        self.elapsed = 0.0

    def alert(self):
        s = self.sensors
        t = s.temps.get("C")
        if self.alert_temp and t is not None and t >= self.alert_temp:
            return self.screens["temp"]
        if self.alert_battery and s.bat and not s.bat[2] and s.bat[0] <= self.alert_battery:
            return self.screens["bat"]
        return None

    def update(self, dt):
        self.since_sample += dt
        if self.since_sample >= SAMPLE_EVERY:
            want_d = any(isinstance(s, (Gpu, Temp)) for s in (self.cur, self.nxt))
            self.sensors.sample(want_d, self.since_sample)
            self.since_sample = 0.0
            for cb in self.on_sample:
                cb()
        for sc in self.screens.values():
            sc.update(dt)

        self.elapsed += dt
        if self.nxt is not None:
            self.p += dt / TRANS_TIME
            if self.p >= 1:
                self.cur, self.nxt, self.elapsed = self.nxt, None, 0.0
            return
        if self.pending is not None:
            if self.elapsed >= TITLE_TIME:
                scene, self.pending = self.pending, None
                self.start(scene)
            return
        alert = self.alert()
        if alert is not None:
            if alert is not self.target:
                self.go(alert)
            return  # hold on the alert screen while it lasts
        if self.target is not self.screens[self.order[self.idx]]:
            self.idx = (self.idx + 1) % len(self.order)  # alert ended: carry on rotating
            self.go(self.screens[self.order[self.idx]])
        elif len(self.order) > 1 and self.elapsed >= self.duration:
            self.idx = (self.idx + 1) % len(self.order)
            self.go(self.screens[self.order[self.idx]])

    # -- drawing
    def render(self, t):
        a = self.cur.render(t)
        if self.nxt is None:
            return a
        b = self.nxt.render(t)
        p = self.p * self.p * (3 - 2 * self.p)  # smoothstep
        if self.transition == "fade":
            return [[ca[y] * (1 - p) + cb[y] * p for y in range(self.h)] for ca, cb in zip(a, b)]
        shift = int(p * self.h)  # slide: old moves up, new comes in from below
        return [[ca[y + shift] if y + shift < self.h else cb[y + shift - self.h]
                 for y in range(self.h)] for ca, cb in zip(a, b)]
