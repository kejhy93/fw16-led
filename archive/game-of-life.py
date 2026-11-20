#!/usr/bin/env python3
"""Conway's Game of Life across both Framework 16 LED Matrix input modules.

The two 9x34 panels are treated as one 18x34 toroidal board. Newly born cells
flash bright, living cells glow steady, and dead cells leave a fading trail
(uses the panels' 8-bit greyscale column mode). The board reseeds itself when
it dies out or settles into a loop.

Pure standard library - no pyserial needed.

Usage:
    ./life.py                      # auto-detect panels, random soup
    ./life.py --fps 15 --pattern acorn
    ./life.py --swap               # if left/right halves are flipped
    ./life.py --port /dev/ttyACM0  # single panel only
"""

import argparse
import glob
import os
import random
import signal
import sys
import termios
import time

W_PANEL, H = 9, 34
MAGIC = bytes([0x32, 0xAC])
CMD_BRIGHTNESS = 0x00
CMD_SLEEP = 0x03
CMD_STAGE_COL = 0x07
CMD_FLUSH_COLS = 0x08

# Brightness levels for each cell state (0-255 greyscale)
BORN = 255
ALIVE = 150
TRAIL = [60, 28, 10]  # fading afterglow of recently dead cells

PATTERNS = {
    # (x, y) offsets, centred on the board at load time
    "glider": [(1, 0), (2, 1), (0, 2), (1, 2), (2, 2)],
    "rpent": [(1, 0), (2, 0), (0, 1), (1, 1), (1, 2)],
    "acorn": [(1, 0), (3, 1), (0, 2), (1, 2), (4, 2), (5, 2), (6, 2)],
    "pulsar": [(c, r) for r in (0, 5, 7, 12) for c in (2, 3, 4, 8, 9, 10)]
              + [(c, r) for c in (0, 5, 7, 12) for r in (2, 3, 4, 8, 9, 10)],
    "lwss": [(1, 0), (4, 0), (0, 1), (0, 2), (4, 2), (0, 3), (1, 3), (2, 3), (3, 3)],
}


class Panel:
    def __init__(self, path):
        self.path = path
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
        attrs = termios.tcgetattr(self.fd)
        # raw mode: no echo, no line processing, no CR/LF translation
        attrs[0] = 0
        attrs[1] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0
        attrs[4] = attrs[5] = termios.B115200
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)

    def cmd(self, command, *params):
        # One command per write: the firmware parses one command per USB read.
        os.write(self.fd, MAGIC + bytes([command, *params]))
        time.sleep(0.0005)

    def draw(self, columns):
        """columns: list of 9 lists of 34 greyscale values."""
        for x, col in enumerate(columns):
            self.cmd(CMD_STAGE_COL, x, *col)
        self.cmd(CMD_FLUSH_COLS, 0)

    def clear(self):
        self.draw([[0] * H for _ in range(W_PANEL)])

    def close(self):
        os.close(self.fd)


def find_panels():
    found = []
    for dev in sorted(glob.glob("/dev/ttyACM*")):
        name = os.path.basename(dev)
        try:
            with open(f"/sys/class/tty/{name}/device/../idVendor") as f:
                vid = f.read().strip()
            with open(f"/sys/class/tty/{name}/device/../idProduct") as f:
                pid = f.read().strip()
        except OSError:
            continue
        if vid == "32ac" and pid == "0020":
            found.append(dev)
    return found


class Life:
    def __init__(self, width, height):
        self.w, self.h = width, height
        self.cells = [[False] * width for _ in range(height)]
        self.age = [[0] * width for _ in range(height)]  # >0 alive gens, <0 dead gens
        self.history = []

    def seed_random(self, density=0.3):
        for y in range(self.h):
            for x in range(self.w):
                self.cells[y][x] = random.random() < density
        self._reset_ages()

    def seed_pattern(self, name):
        pts = PATTERNS[name]
        pw = max(p[0] for p in pts) + 1
        ph = max(p[1] for p in pts) + 1
        ox, oy = (self.w - pw) // 2, (self.h - ph) // 2
        self.cells = [[False] * self.w for _ in range(self.h)]
        for px, py in pts:
            self.cells[(oy + py) % self.h][(ox + px) % self.w] = True
        self._reset_ages()

    def _reset_ages(self):
        self.age = [[1 if c else -99 for c in row] for row in self.cells]
        self.history = []

    def step(self):
        w, h, c = self.w, self.h, self.cells
        new = [[False] * w for _ in range(h)]
        for y in range(h):
            up, down = c[(y - 1) % h], c[(y + 1) % h]
            row = c[y]
            for x in range(w):
                l, r = (x - 1) % w, (x + 1) % w
                n = (up[l] + up[x] + up[r] + row[l] + row[r]
                     + down[l] + down[x] + down[r])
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
        """True if the board is empty or repeating a recent state."""
        key = tuple(tuple(r) for r in self.cells)
        if not any(any(r) for r in self.cells):
            return True
        if key in self.history:
            return True
        self.history.append(key)
        if len(self.history) > 30:
            self.history.pop(0)
        return False

    def brightness(self, x, y):
        a = self.age[y][x]
        if a == 1:
            return BORN
        if a > 1:
            return ALIVE
        d = -a - 1
        return TRAIL[d] if d < len(TRAIL) else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", action="append",
                    help="serial device (repeat for left then right); default: auto")
    ap.add_argument("--swap", action="store_true", help="swap left/right panels")
    ap.add_argument("--fps", type=float, default=10)
    ap.add_argument("--brightness", type=int, default=120, help="global 0-255")
    ap.add_argument("--density", type=float, default=0.3)
    ap.add_argument("--pattern", choices=["random", *PATTERNS], default="random")
    ap.add_argument("--linger", type=float, default=2.0,
                    help="seconds to keep showing a stagnant board before reseeding")
    args = ap.parse_args()

    ports = args.port or find_panels()
    if not ports:
        sys.exit("No LED Matrix modules found (VID:PID 32ac:0020).")
    if args.swap:
        ports = ports[::-1]
    panels = [Panel(p) for p in ports[:2]]
    print(f"Panels (left→right): {', '.join(p.path for p in panels)}")

    for p in panels:
        p.cmd(CMD_SLEEP, 0)  # wake up
        p.cmd(CMD_BRIGHTNESS, max(0, min(255, args.brightness)))

    life = Life(W_PANEL * len(panels), H)

    def reseed():
        if args.pattern == "random":
            life.seed_random(args.density)
        else:
            life.seed_pattern(args.pattern)

    def shutdown(*_):
        for p in panels:
            try:
                p.clear()
                p.close()
            except OSError:
                pass
        print("\nbye")
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    reseed()
    frame_time = 1.0 / args.fps
    gen, stuck_since = 0, None
    while True:
        t0 = time.monotonic()
        for i, p in enumerate(panels):
            cols = [[life.brightness(i * W_PANEL + x, y) for y in range(H)]
                    for x in range(W_PANEL)]
            p.draw(cols)

        if stuck_since is None and life.stagnant():
            stuck_since = t0
        if stuck_since is not None and t0 - stuck_since > args.linger:
            print(f"  settled after {gen} generations, reseeding")
            reseed()
            gen, stuck_since = 0, None
        else:
            life.step()
            gen += 1

        time.sleep(max(0.0, frame_time - (time.monotonic() - t0)))


if __name__ == "__main__":
    main()
