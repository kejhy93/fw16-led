"""dash: clocks and live hardware screens that rotate with transitions.

The screens and options are documented in the README ("### dash"); run
`fw16led dash --help` for the option list.

The discrete GPU is only read while a screen that shows it (gpu, temp) is on the
panels, and only if it is already awake, so the dashboard never wakes it. While
one of those screens is shown, polling it every 0.5 s may keep an awake dGPU from
suspending.

The claude screen starts `claude` in the background (see fw16led/claude.py), only
when it is in the rotation.
"""
import argparse

from ...options import Number, shown
from .screens import SCREENS, Title
from .sensors import SAMPLE_EVERY, Sensors

TRANS_TIME = 0.45    # seconds per transition
TITLE_TIME = 1.0     # seconds a title card is held
ALERT_HOLD = 3.0     # seconds an alert holds while its reading is unavailable
DEFAULT_SCREENS = "digital,cpu,ram,temp,gpu,binary,fan,net,bat,claude"


class ScreenList:
    """A rotation: comma-separated on the command line, a list in the settings file."""

    def __call__(self, text):
        try:
            return self.from_json([n.strip() for n in text.split(",") if n.strip()])
        except ValueError as e:
            raise argparse.ArgumentTypeError(str(e))

    def from_json(self, value):
        if not isinstance(value, list):
            raise ValueError(f"must be a list of screen names, not {shown(value)}")
        bad = [shown(n) for n in value if not isinstance(n, str) or n not in SCREENS]
        if bad or not value:
            raise ValueError(f"unknown screen(s) {', '.join(bad) or '(none)'}; "
                             f"choose from {', '.join(SCREENS)}")
        return ",".join(value)


def position_after(old, idx, new):
    """Where the rotation `new` continues after entry `idx` of `old`: behind the
    same screen (the same one of its appearances, if possible), or at the start
    if that screen is gone."""
    places = [i for i, name in enumerate(new) if name == old[idx]]
    if not places:
        return 0
    return (places[min(old[:idx].count(old[idx]), len(places) - 1)] + 1) % len(new)


class Dash:
    name = "dash"
    help = "rotating clock + system monitor (CPU, RAM, temps, GPU, fans, network, battery, Claude)"
    defaults = {"fps": 30, "brightness": 120}

    @classmethod
    def add_args(cls, p):
        p.add_argument("--screens", type=ScreenList(), default=DEFAULT_SCREENS,
                       help=f"comma-separated rotation from: {', '.join(SCREENS)} "
                            f"(default: {DEFAULT_SCREENS})")
        p.add_argument("--duration", type=Number(float, 1, 86400), default=15.0,
                       help="seconds per screen, 1-86400 (default 15)")
        p.add_argument("--transition", choices=("slide", "fade", "none"), default="slide",
                       help="how screens change (default slide)")
        p.add_argument("--titles", action=argparse.BooleanOptionalAction, default=True,
                       help="show a title card (CPU, RAM, ...) before each hardware screen")
        p.add_argument("--12h", dest="twelve_hour", action=argparse.BooleanOptionalAction,
                       default=False, help="12-hour clock")
        p.add_argument("--alert-temp", type=Number(float, 0, 150), default=0,
                       help="jump to the temp screen while CPU is at or above this many C (0 = off)")
        p.add_argument("--alert-battery", type=Number(int, 0, 100), default=10,
                       help="jump to the battery screen when discharging at or below this %% (0 = off)")

    def __init__(self, width, height, args):
        self.w, self.h = width, height
        names = self.configure(args)
        self.sensors = Sensors()
        self.screens = {n: SCREENS[n](self) for n in set(names) | {"temp", "bat"}}
        self.order = names
        self.idx = 0
        self.target = self.screens[names[0]]  # the real screen being shown / headed to
        self.cur, self.nxt, self.pending = self.target, None, None
        if self.titles and self.target.title:  # open on its title card like every other screen
            self.cur, self.pending = Title(self, self.target.title), self.target
        self.progress = self.elapsed = 0.0
        self.alerting = None   # screen of the active alert
        self.unavailable = 0.0  # seconds the active alert's reading has been missing
        self.since_sample = 0.0
        self.waiting = None    # (args, due, applied) of a reload not yet done
        self.interrupted = None  # (rotation, index) at the first reload behind an alert

    def configure(self, args):
        """Take the options from `args`; return the screen names of the rotation."""
        names = [n.strip() for n in args.screens.split(",") if n.strip()]
        bad = [n for n in names if n not in SCREENS]
        if bad or not names:
            raise SystemExit(f"fw16led dash: unknown screen(s) {', '.join(bad) or '(none)'}; "
                             f"choose from {', '.join(SCREENS)}")
        self.twelve_hour = args.twelve_hour
        self.duration = args.duration
        self.transition = args.transition
        self.titles = args.titles
        self.alert_temp, self.alert_battery = args.alert_temp, args.alert_battery
        return names

    # -- reloading
    def reload(self, args, due=None, applied=None):
        """Take on `args` at the end of this screen, or once `due()` is true,
        and call `applied` then. None drops a waiting reload."""
        self.waiting = None if args is None else (args, due, applied)

    def reload_now(self, alert):
        """Is this the moment for the waiting reload? Only asked between a title
        card or transition and the next."""
        if self.waiting is None:
            return False
        if self.waiting[1]():
            return True
        return (alert is None and self.target is self.screens[self.order[self.idx]]
                and self.elapsed >= self.duration)

    def apply_reload(self):
        """Switch to the waiting options and return the (rotation, index) it
        continued from. The sensors and the screens stay, so graphs keep their
        history."""
        args, _, applied = self.waiting
        self.waiting = None
        old, names = self.order, self.configure(args)
        for name in names:
            if name not in self.screens:
                self.screens[name] = SCREENS[name](self)    # a new claude screen starts its reader
        claude = self.screens.get("claude")
        if claude is not None:
            if "claude" in names:
                claude.usage.start()
            else:
                claude.usage.stop()
        # Behind an alert the rotation has not moved on, so further reloads there
        # continue from the same place and skip no screen that was never shown.
        origin = self.interrupted or (old, self.idx)
        self.idx = position_after(*origin, names)
        self.order = names
        applied()
        return origin

    # -- scheduling
    def show(self, screen):
        """Head to `screen`, through its title card if titles are on."""
        self.target = screen
        if self.titles and screen.title:
            self.transition_to(Title(self, screen.title))
            self.pending = screen
        else:
            self.transition_to(screen)
            self.pending = None

    def transition_to(self, scene):
        """Start the visual change from the current scene to `scene`."""
        if self.transition == "none":
            self.cur, self.nxt = scene, None
        else:
            self.nxt, self.progress = scene, 0.0
        self.elapsed = 0.0

    def alert(self, dt):
        """Screen an alert wants, or None. An active alert holds through up to
        ALERT_HOLD s of unavailable readings; a valid reading clears it sooner."""
        for screen, state in ((self.screens["temp"], self.sensors.cpu_hot(self.alert_temp)),
                              (self.screens["bat"], self.sensors.battery_low(self.alert_battery))):
            if state:
                self.alerting, self.unavailable = screen, 0.0
                return screen
            if state is None and self.alerting is screen and self.unavailable < ALERT_HOLD:
                self.unavailable += dt
                return screen
        self.alerting = None
        return None

    def update(self, dt):
        self.since_sample += dt
        if self.since_sample >= SAMPLE_EVERY:
            on_panels = (self.cur, self.nxt)
            self.sensors.sample(any(s is not None and s.wants_dgpu for s in on_panels))
            self.since_sample = 0.0
            for sc in self.screens.values():
                sc.sampled()
        for sc in self.screens.values():
            sc.update(dt)

        self.elapsed += dt
        if self.nxt is not None:
            self.progress += dt / TRANS_TIME
            if self.progress >= 1:
                self.cur, self.nxt, self.elapsed = self.nxt, None, 0.0
            return
        if self.pending is not None:
            if self.elapsed >= TITLE_TIME:
                scene, self.pending = self.pending, None
                self.transition_to(scene)
            return
        alert = self.alert(dt)
        if self.reload_now(alert):
            origin = self.apply_reload()
            alert = self.alert(0)   # the new options may start or end one
            if alert is not None:
                self.interrupted = origin
            else:       # come in with a transition
                self.show(self.screens[self.order[self.idx]])
                return
        if alert is not None:
            if alert is not self.target:
                self.show(alert)
            return  # hold on the alert screen while it lasts
        self.interrupted = None     # the rotation goes on
        scheduled = self.screens[self.order[self.idx]]
        if self.target is not scheduled:
            self.show(scheduled)  # alert ended: resume the screen it interrupted
        elif self.elapsed >= self.duration:
            if len(self.order) > 1:
                self.idx = (self.idx + 1) % len(self.order)
                self.show(self.screens[self.order[self.idx]])
            else:
                self.elapsed = 0.0      # a single screen ends too, for a waiting reload

    # -- drawing
    def render(self, t):
        old = self.cur.render(t)
        if self.nxt is None:
            return old
        new = self.nxt.render(t)
        mix = self.progress * self.progress * (3 - 2 * self.progress)  # smoothstep
        if self.transition == "fade":
            return [[co[y] * (1 - mix) + cn[y] * mix for y in range(self.h)] for co, cn in zip(old, new)]
        shift = int(mix * self.h)  # slide: old moves up, new comes in from below
        return [[co[y + shift] if y + shift < self.h else cn[y + shift - self.h]
                 for y in range(self.h)] for co, cn in zip(old, new)]
