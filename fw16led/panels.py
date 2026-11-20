"""Talking to the Framework 16 LED Matrix input modules over USB serial.

Stdlib only. All detected modules are combined into one canvas, left to right,
9 columns per module x 34 rows.
"""
import glob
import os
import termios
import time
import tty

W_PANEL, H = 9, 34
MAGIC = bytes([0x32, 0xAC])
CMD_BRIGHTNESS = 0x00
CMD_SLEEP = 0x03
CMD_STAGE_COL = 0x07
CMD_COMMIT_COLS = 0x08

GAMMA = [round(255 * (i / 255) ** 2.2) for i in range(256)]


def find_panels():
    """Return LED Matrix serial devices ordered left to right.

    Sorted by physical USB path so the order is stable across boots. On this
    laptop that sort yields the RIGHT module first, hence the reverse.
    """
    devs = []
    for tty_dir in glob.glob("/sys/class/tty/ttyACM*"):
        try:
            with open(os.path.join(tty_dir, "device/../product")) as f:
                if "LED Matrix" not in f.read():
                    continue
        except OSError:
            continue
        usb_path = os.path.realpath(os.path.join(tty_dir, "device"))
        devs.append((usb_path, "/dev/" + os.path.basename(tty_dir)))
    return [dev for _, dev in sorted(devs)][::-1]


class Panel:
    def __init__(self, path):
        self.path = path
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY)
        tty.setraw(self.fd)
        attrs = termios.tcgetattr(self.fd)
        attrs[4] = attrs[5] = termios.B115200
        termios.tcsetattr(self.fd, termios.TCSANOW, attrs)

    def cmd(self, command, *params):
        # The firmware parses one command per USB packet, so every command must
        # be its own write() - batching them silently drops most of them.
        os.write(self.fd, MAGIC + bytes([command, *params]))

    def send_frame(self, cols):
        """cols: 9 lists of 34 raw LED values (0-255)."""
        for x, col in enumerate(cols):
            self.cmd(CMD_STAGE_COL, x, *col)
        self.cmd(CMD_COMMIT_COLS, 0)

    def close(self):
        os.close(self.fd)


class Display:
    """All modules as one canvas. Effects render canvas[x][y] floats in 0..1."""

    def __init__(self, paths, brightness=255):
        self.panels = [Panel(p) for p in paths]
        self.width = W_PANEL * len(self.panels)
        self.height = H
        for p in self.panels:
            p.cmd(CMD_SLEEP, 0)  # modules may be asleep: wake them
        time.sleep(0.1)
        self.set_brightness(brightness)

    def set_brightness(self, value):
        for p in self.panels:
            p.cmd(CMD_BRIGHTNESS, max(0, min(255, value)))

    def show(self, canvas):
        """Gamma-correct a 0..1 canvas and push it to the modules."""
        for i, p in enumerate(self.panels):
            p.send_frame([[GAMMA[max(0, min(255, int(v * 255)))] for v in col]
                          for col in canvas[i * W_PANEL:(i + 1) * W_PANEL]])

    def clear(self):
        blank = [[0] * H for _ in range(W_PANEL)]
        for p in self.panels:
            try:
                p.send_frame(blank)
            except OSError:
                pass

    def close(self):
        self.clear()
        for p in self.panels:
            try:
                p.close()
            except OSError:
                pass
