"""fw16led - effects for the Framework 16 LED Matrix input modules.

    fw16led rain [--density 1.0] [--speed 1.0]
    fw16led christmas [--snow 1.0]
    fw16led life [--speed 10] [--pattern acorn]
    fw16led dash [--screens digital,cpu,ram,temp,gpu,binary,fan,net,bat,claude] [--duration 15]
    fw16led off
    fw16led config init|path [--config FILE]
    fw16led claude-statusline

Shared options (after the effect name): --fps, --brightness, --swap/--no-swap,
--port, --config. `off` takes all but --fps. fw16led --version prints the version.

Settings can be kept in a JSON file, $XDG_CONFIG_HOME/fw16led/config.json or
~/.config/fw16led/config.json (--config FILE uses another one). Its keys are the
long option names without the dashes, in a "shared" section and one section per
effect under "effects"; the command line overrides it. `config init` writes a
starter file and `config path` prints its location. A running effect reloads the
file when it changes. See the README.

The `claude` screen of dash (in the default rotation) starts Claude Code
(`claude -p "/usage"`) every 5 minutes, which contacts Anthropic; leave it out of
--screens to turn that off. `claude-statusline` does not use the modules: set it
as Claude Code's status line command to save the limits as a fallback.
"""
import argparse
import os
import signal
import sys
import termios

from . import __version__, settings
from .claude import run_statusline
from .effects import EFFECTS
from .options import DevicePath, Number
from .panels import Display, find_panels
from .run import Runner, Watcher, say


def shared_options():
    """Parent parser with the options common to the effects and `off`.

    Build one per subparser: parents= shares the option objects, so
    set_defaults() on one subparser would change the default for all of them.
    """
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--brightness", type=Number(int, 0, 255),
                        help="global module brightness 0-255")
    common.add_argument("--swap", action=argparse.BooleanOptionalAction, default=False,
                        help="swap left/right module order")
    common.add_argument("--port", action="append", type=DevicePath(),
                        help="serial device, repeat for left then right (default: auto-detect)")
    add_config_option(common)
    return common


def add_config_option(parser):
    parser.add_argument("--config", metavar="FILE",
                        help="settings file (default: ~/.config/fw16led/config.json)")


def add_fps_option(parser):
    parser.add_argument("--fps", type=Number(float, 1, 240), help="frames per second, 1-240")


def build_parser():
    ap = argparse.ArgumentParser(prog="fw16led", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = ap.add_subparsers(dest="effect", required=True, metavar="EFFECT")

    ap.effect_parsers = {}
    for cls in EFFECTS.values():
        p = sub.add_parser(cls.name, help=cls.help, description=cls.help,
                           parents=[shared_options()])
        add_fps_option(p)
        cls.add_args(p)
        p.set_defaults(**cls.defaults)
        ap.effect_parsers[cls.name] = p

    sub.add_parser("off", help="blank the modules", parents=[shared_options()])
    config = sub.add_parser("config", help="create or locate the settings file")
    actions = config.add_subparsers(dest="action", required=True, metavar="ACTION")
    for name, text in (("init", "write a starter settings file"),
                       ("path", "print the location of the settings file")):
        add_config_option(actions.add_parser(name, help=text, description=text))
    sub.add_parser("claude-statusline",
                   help="save the Claude limits from Claude Code's status line data on stdin")
    return ap


def schema(parser):
    """What the settings file may hold, taken from the options of `parser`."""
    common = shared_options()
    add_fps_option(common)
    return settings.Schema(settings.keys_of(common),
                           {name: settings.keys_of(p) for name, p in parser.effect_parsers.items()})


def explicit_options(argv):
    """Only the options given on the command line, even ones equal to a default."""
    parser = build_parser()
    subparsers = list(parser.effect_parsers.values())
    for p in subparsers:
        for action in p._actions:
            action.default = argparse.SUPPRESS
        p._defaults.clear()
    given = vars(parser.parse_args(argv))
    given.pop("effect")
    given.pop("config", None)
    return given


def print_with_path(path, before=""):
    """Print `before` and `path` with the bytes of the path as they are: a file
    name need not be valid text. Does nothing if stdout is closed; raises
    OSError if it cannot be written."""
    out = sys.stdout
    if out is None:
        return
    try:
        out.buffer.write(before.encode() + os.fsencode(path) + b"\n")
        out.buffer.flush()
    except OSError:
        # what is still buffered would fail again, loudly, when Python exits
        os.dup2(os.open(os.devnull, os.O_WRONLY), out.fileno())
        raise


def run_config(args):
    path = settings.find_path(args.config)
    path = os.path.abspath(path) if path else path
    done = ""
    try:
        if args.action == "init":
            settings.init(path, EFFECTS)
            done = f"wrote {path}, but "    # an error below must not hide that
            print_with_path(path, "Wrote ")
        else:
            print_with_path(path)
    except settings.SettingsError as e:
        sys.exit(f"fw16led: {e}")
    except OSError as e:
        sys.exit(f"fw16led: {done}cannot write to standard output: {e.strerror}")


def off_ports(args, parser):
    """Ports for `off`: from the command line or a valid settings file. A broken
    file must not keep the modules from being blanked."""
    path = settings.find_path(args.config)
    if args.config is not None and not os.path.exists(path):
        sys.exit(f"fw16led: {path}: no such file")
    if args.port:
        return args.port
    try:
        data = settings.read(path)
        if data is not None:
            return settings.parse(data, path, schema(parser)).shared.get("port")
    except settings.SettingsError as e:
        say(f"ignoring the settings file: {e}")
    return None


def open_display(paths, brightness):
    try:
        return Display(paths, brightness)
    except (OSError, termios.error) as e:
        sys.exit(f"fw16led: cannot open the LED Matrix on {', '.join(paths)}: {e}")


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.effect == "claude-statusline":   # no modules and no settings file
        run_statusline()
        return
    if args.effect == "config":              # no modules needed
        run_config(args)
        return

    watcher = None
    if args.effect == "off":
        args.port = off_ports(args, parser)
    else:
        try:        # before the panels are touched
            watcher = Watcher(settings.find_path(args.config), args.config is not None,
                              schema(parser), args.effect, parser.parse_args([args.effect]),
                              explicit_options(argv))
        except settings.SettingsError as e:
            sys.exit(f"fw16led: {e}")
        args = watcher.active

    paths = args.port or find_panels()
    if not paths:
        sys.exit("No LED Matrix modules found")
    if args.swap:
        paths = paths[::-1]
    display = open_display(paths, args.brightness if args.brightness is not None else 255)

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
        Runner(display, EFFECTS[args.effect], args, watcher).run(lambda: running)
    finally:
        display.close()


if __name__ == "__main__":
    main()
