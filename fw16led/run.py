"""The main loop: draws the effect and reloads the settings file while it runs."""
import argparse
import os
import sys
import time

from . import settings

CHECK_EVERY = 1.0       # seconds between looks at the settings file
WAIT_LIMIT = 20.0       # an effect that reloads by itself waits at most this long
FADE_TIME = 0.5         # seconds to fade out, and again to fade in
GLIDE_TIME = 1.0        # seconds to move to a new brightness
NEXT_START = ("port", "swap")   # settings a running effect does not take on


def say(message):
    try:
        print(f"fw16led: {message}", file=sys.stderr, flush=True)
    except (OSError, ValueError):   # e.g. the terminal is gone: keep running
        pass


def _signature(path):
    """Changes when the file is written or replaced; None if there is none."""
    try:
        s = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError) as e:
        return ("error", str(e))
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


class Watcher:
    """Watches the path of the settings file (not an open file, which would miss
    an editor replacing it).

    `active` are the options the effect runs with, `waiting` changed ones it has
    not taken on yet (None if there are none).
    """

    def __init__(self, path, required, schema, effect, defaults, explicit):
        self.path, self.schema = path, schema
        self.effect, self.defaults, self.explicit = effect, defaults, explicit
        self.seen = _signature(path)    # before reading, so no change is missed
        data = settings.read(path)
        if data is None and required:
            raise settings.SettingsError(f"{path}: no such file")
        self.active = self._resolve(data)
        self.waiting = None
        self.bad = None             # the last rejected version, reported once
        self.at_start = {k: getattr(self.active, k) for k in NEXT_START}
        self.announced = dict(self.at_start)

    def _resolve(self, data):
        found = settings.NO_SETTINGS if data is None else settings.parse(data, self.path, self.schema)
        return settings.resolve(found, self.effect, self.defaults, self.explicit)

    def check(self):
        """Look at the file; True if `waiting` changed."""
        signature = _signature(self.path)
        if signature == self.seen:
            return False
        self.seen = signature
        data = None
        try:
            data = settings.read(self.path)
            if data is None:        # deleted: everything stays as it is
                self.bad = None     # a file created later is reported again
                return False
            new = self._resolve(data)
        except settings.SettingsError as e:
            version = (data, str(e) if data is None else None)
            if version != self.bad:
                self.bad = version
                say(f"settings not reloaded: {e}")
            return False
        self.bad = None

        later = [k for k in NEXT_START if getattr(new, k) != self.announced[k]]
        self.announced = {k: getattr(new, k) for k in NEXT_START}
        later = [k for k in later if self.announced[k] != self.at_start[k]]
        if later:
            say(f"the new {' and '.join(later)} setting takes effect at the next start")
        new = argparse.Namespace(**dict(vars(new), **self.at_start))

        if new == self.active:
            new = None
        changed = new != self.waiting
        self.waiting = new
        return changed

    def applied(self, args):
        self.active, self.waiting = args, None


def brightness_of(args):
    return 255 if args.brightness is None else args.brightness


class Fade:
    """A value moving linearly to a target, in real time (not capped per frame)."""

    def __init__(self, value):
        self.start = self.target = value
        self.began, self.length = 0.0, 0.0

    def at(self, now):
        if not self.length:
            return self.target
        part = min(1.0, max(0.0, (now - self.began) / self.length))
        return self.start + (self.target - self.start) * part

    def to(self, target, now, length):
        self.start, self.target = self.at(now), target
        self.began, self.length = now, length

    def jump(self, value):
        self.start = self.target = value
        self.length = 0.0


class Runner:
    """Runs one effect. `args` are its options; `watcher` may be None."""

    def __init__(self, display, cls, args, watcher=None, clock=time.monotonic, sleep=time.sleep):
        self.display, self.cls, self.watcher = display, cls, watcher
        self.clock, self.sleep = clock, sleep
        self.effect = cls(display.width, display.height, args)
        self.args = args
        self.frame_time = 1.0 / args.fps
        self.sent = brightness_of(args)     # the brightness the panels have
        self.brightness = Fade(self.sent)
        self.level = Fade(1.0)              # of the canvas, for a restart
        self.restarting = False             # fading out to restart
        self.noticed = None                 # when the waiting change was noticed
        self.start = self.last = self.checked = clock()

    def run(self, running):
        while running():
            now = self.clock()
            self.frame(now)
            pause = self.frame_time - (self.clock() - now)
            if pause > 0:
                self.sleep(pause)

    def frame(self, now):
        if self.watcher and now - self.checked >= CHECK_EVERY:
            self.checked = now
            if self.watcher.check():
                self.changed(now)
        if self.restarting and self.level.at(now) <= 0:
            self.restart(now)
            return
        self.effect.update(min(now - self.last, 0.1))
        self.last = now
        canvas = self.effect.render(now - self.start)   # may follow a reload in update
        level = self.level.at(now)
        if level < 1:
            canvas = [[v * level for v in column] for column in canvas]
        self.send_brightness(now)
        self.display.show(canvas)

    def send_brightness(self, now):
        value = int(round(self.brightness.at(now)))
        if value != self.sent:
            self.display.set_brightness(value)
            self.sent = value

    # -- reloading
    def changed(self, now):
        """The watcher has a new (or no longer any) waiting change."""
        new = self.watcher.waiting
        if hasattr(self.effect, "reload"):
            self.hand_over(new, now)
        elif new is None:
            self.stay(now)
        elif dict(vars(new), brightness=None) == dict(vars(self.args), brightness=None):
            say("settings reloaded: moving to the new brightness")
            self.stay(now)
            self.args = new
            self.watcher.applied(new)
            self.brightness.to(brightness_of(new), now, GLIDE_TIME)
        elif not self.restarting:
            say("settings changed: restarting the effect")
            self.restarting = True
            self.level.to(0.0, now, FADE_TIME)

    def stay(self, now):
        """Call off a restart and fade back in."""
        if self.restarting:
            self.restarting = False
            self.level.to(1.0, now, FADE_TIME)

    def hand_over(self, new, now):
        """Give the change to an effect that picks its own moment."""
        if new is None:
            say("the settings file matches the running settings again, nothing to reload")
            self.noticed = None
            self.effect.reload(None)
            return
        if self.noticed is None:    # a later change does not extend the limit
            self.noticed = now
        noticed = self.noticed
        say("settings changed, they apply after this screen")
        self.effect.reload(new, lambda: self.clock() - noticed >= WAIT_LIMIT,
                           lambda: self.take_on(new))

    def take_on(self, new):
        """Everything outside the effect that changes with a reload."""
        self.args = new
        self.watcher.applied(new)
        self.noticed = None
        self.frame_time = 1.0 / new.fps
        self.brightness.jump(brightness_of(new))
        self.send_brightness(self.clock())

    def restart(self, now):
        """At the dark point: take on the new settings and fade in."""
        self.display.show([[0.0] * self.display.height for _ in range(self.display.width)])
        self.restarting = False
        self.take_on(self.watcher.waiting)
        self.effect = self.cls(self.display.width, self.display.height, self.args)
        self.level.jump(0.0)
        self.level.to(1.0, now, FADE_TIME)
        self.start = self.last = now
