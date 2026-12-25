"""fw16led - effects for the Framework 16 LED Matrix input modules.

    fw16led rain [--density 1.0] [--speed 1.0]
    fw16led christmas [--snow 1.0]
    fw16led life [--speed 10] [--pattern acorn]
    fw16led dash [--screens digital,cpu,ram,temp,gpu,binary,fan,net,bat,claude] [--duration 15]
    fw16led off
    fw16led claude-statusline

Shared options (after the effect name): --fps, --brightness, --swap, --port.
fw16led --version prints the version.

The `claude` screen of dash (in the default rotation) starts Claude Code
(`claude -p "/usage"`) every 5 minutes, which contacts Anthropic; leave it out of
--screens to turn that off. `claude-statusline` does not use the modules: set it
as Claude Code's status line command to save the limits as a fallback.
"""
import argparse
import signal
import sys
import time

from . import __version__
from .claude import run_statusline
from .effects import EFFECTS
from .panels import Display, find_panels


def shared_options():
    """Parent parser with the options common to the effects and `off`.

    Build one per subparser: parents= shares the option objects, so
    set_defaults() on one subparser would change the default for all of them.
    """
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--brightness", type=int, help="global module brightness 0-255")
    common.add_argument("--swap", action="store_true", help="swap left/right module order")
    common.add_argument("--port", action="append",
                        help="serial device, repeat for left then right (default: auto-detect)")
    return common


def build_parser():
    ap = argparse.ArgumentParser(prog="fw16led", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="effect", required=True, metavar="EFFECT")

    for cls in EFFECTS.values():
        p = sub.add_parser(cls.name, help=cls.help, description=cls.help,
                           parents=[shared_options()])
        p.add_argument("--fps", type=float, help="frames per second")
        cls.add_args(p)
        p.set_defaults(**cls.defaults)

    sub.add_parser("off", help="blank the modules", parents=[shared_options()])
    sub.add_parser("claude-statusline",
                   help="save the Claude limits from Claude Code's status line data on stdin")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.effect == "claude-statusline":   # no modules needed
        run_statusline()
        return

    paths = args.port or find_panels()
    if not paths:
        sys.exit("No LED Matrix modules found")
    if args.swap:
        paths = paths[::-1]
    display = Display(paths, args.brightness if args.brightness is not None else 255)

    if args.effect == "off":
        display.close()
        return

    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:   # terminal closed; nohup ignores it
        signal.signal(signal.SIGHUP, stop)

    try:
        # inside the try: an effect rejecting its options must still blank the panels
        effect = EFFECTS[args.effect](display.width, display.height, args)
        frame_time = 1.0 / args.fps
        start = last = time.monotonic()
        while running:
            now = time.monotonic()
            effect.update(min(now - last, 0.1))
            last = now
            display.show(effect.render(now - start))
            sleep = frame_time - (time.monotonic() - now)
            if sleep > 0:
                time.sleep(sleep)
    finally:
        display.close()


if __name__ == "__main__":
    main()
