"""Readers for the Claude subscription limits (stdlib only).

Two sources: `claude -p "/usage"`, run in the background while dash is running,
and the file written by `fw16led claude-statusline` from Claude Code's status
line data. `ClaudeUsage` chooses between them. It hands out `LimitState`s, so a
reader for another agent only has to offer the same `start`, `reload` and
`limits` methods. fw16led never touches a login token.
"""
import atexit
import datetime
import json
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import NamedTuple, Optional

CHECK_EVERY = 300.0     # seconds between /usage checks
CHECK_TIMEOUT = 30.0    # a check that takes longer has failed
USAGE_COMMAND = ("claude", "--safe-mode", "-p", "/usage", "--no-session-persistence")

# the two limits, in panel order: 5-hour and weekly (the status line's key names)
FIVE_HOUR, WEEK = "five_hour", "seven_day"
KEYS = (FIVE_HOUR, WEEK)
PERIOD = {FIVE_HOUR: 5 * 3600, WEEK: 7 * 86400}
LINE_START = {FIVE_HOUR: "Current session:", WEEK: "Current week (all models):"}
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",   # not strptime: that follows the locale
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
RESET_RE = re.compile(r"\bresets\s+([A-Z][a-z]{2}) (\d{1,2}),? (\d{1,2})(?::(\d\d))?\s*([ap]m) \(UTC\)$")
PERCENT_RE = re.compile(r"\s*(\d{1,3}(?:\.\d+)?)% used\b")


class Reading(NamedTuple):
    used: float          # percent, 0..100
    resets_at: Optional[float]   # Unix time; None = unused, no period running
    read_at: float       # Unix time


class LimitState(NamedTuple):
    used: Optional[float]           # percent; None = no data
    resets_at: Optional[float]      # None = no data, unused, or the reset time has passed


NO_DATA = LimitState(None, None)


def _plausible(key, used, resets_at, now, past=None):
    """Sane percentage and reset time. `past`: how long ago the reset may be."""
    for v in (used, resets_at):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            return False
    if past is not None and resets_at < now - past:
        return False
    margin = 3600 if key == FIVE_HOUR else 86400
    return 0 <= used <= 100 and 0 < resets_at <= now + PERIOD[key] + margin


# -- /usage text

def parse_reset(month, day, hour, minute, ampm, now):
    """Unix time of a UTC "Dec 25, 3:10pm", in the year that puts it closest to `now`."""
    if month not in MONTHS or not 1 <= hour <= 12:
        return None
    hour = hour % 12 + (12 if ampm == "pm" else 0)
    year = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).year
    times = []
    for y in (year - 1, year, year + 1):
        try:
            times.append(datetime.datetime(y, MONTHS.index(month) + 1, day, hour, minute,
                                           tzinfo=datetime.timezone.utc).timestamp())
        except ValueError:      # no such date (or Feb 29 outside a leap year)
            pass
    return min(times, key=lambda t: abs(t - now)) if times else None


def parse_usage(output, now):
    """(readings by key, keys that could not be read) from `/usage` output.

    A limit is read only if its percentage and reset time both make sense. Only
    an unused limit (0 %) may come without a reset time.
    """
    readings, unreadable = {}, []
    lines = [line.strip() for line in output.splitlines()]
    for key in KEYS:
        line = next((s for s in lines if s.startswith(LINE_START[key])), None)
        if line is None:
            unreadable.append(key)
            continue
        rest = line[len(LINE_START[key]):]
        percent, reset = PERCENT_RE.match(rest), RESET_RE.search(rest)
        if percent and reset:
            month, day, hour, minute, ampm = reset.groups()
            used = float(percent[1])
            resets_at = parse_reset(month, int(day), int(hour), int(minute or 0), ampm, now)
            # allow a reset just passed: the text is only precise to the minute
            if resets_at is not None and _plausible(key, used, resets_at, now, past=600):
                readings[key] = Reading(used, resets_at, now)
                continue
        elif percent and float(percent[1]) == 0 and "resets" not in rest:
            readings[key] = Reading(0.0, None, now)
            continue
        unreadable.append(key)
    return readings, unreadable


def not_signed_in(output):
    """A cost summary instead of limits, which `/usage` prints when not signed in."""
    return (re.match(r"\s*(Estimated|Total) cost:", output) is not None
            and "Total duration (API)" in output
            and not any(start in output for start in LINE_START.values()))


# -- the file written by claude-statusline

def state_file():
    base = os.environ.get("XDG_STATE_HOME", "")
    if not os.path.isabs(base):     # unset, empty or relative: the XDG default
        base = os.path.expanduser("~/.local/state")
    return os.path.join(base, "fw16led", "claude-limits.json")


def load_saved(now):
    """Readings by key from the saved file; {} if it is missing or corrupt."""
    try:
        with open(state_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        return {}
    saved = {}
    for key in KEYS:
        try:
            entry = data[key]
            used, resets_at, read_at = entry["used_percentage"], entry["resets_at"], entry["saved_at"]
            if _plausible(key, used, resets_at, now) and math.isfinite(read_at):
                saved[key] = Reading(used, resets_at, read_at)
        except (KeyError, TypeError, OverflowError):
            pass
    return saved


def write_saved(readings):
    """Replace the saved file atomically, so dash never reads half a file."""
    path = state_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = {key: {"used_percentage": r.used, "resets_at": r.resets_at, "saved_at": r.read_at}
            for key, r in readings.items()}
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".claude-limits-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# -- fw16led claude-statusline

def status_line(stdin_data, now):
    """Save the limits in Claude Code's status line JSON; return the line to show."""
    saved = load_saved(now)
    try:
        limits = json.loads(stdin_data)["rate_limits"]
    except (ValueError, KeyError, TypeError, RecursionError):
        limits = None
    new = {}
    for key in KEYS:
        try:
            used, resets_at = limits[key]["used_percentage"], limits[key]["resets_at"]
            if _plausible(key, used, resets_at, now):
                new[key] = Reading(used, resets_at, now)
        except (KeyError, TypeError, OverflowError):
            pass
    if new:
        saved.update(new)   # a limit that is absent keeps its saved reading
        try:
            write_saved(saved)
        except OSError:
            pass

    def percent(key):
        r = saved.get(key)
        return "--" if r is None else f"{0 if r.resets_at <= now else int(r.used + 1e-6)}%"
    return f"5h {percent(FIVE_HOUR)} · week {percent(WEEK)}"


def run_statusline():
    """The `claude-statusline` command. Never fails: Claude Code shows its output."""
    try:
        data = b"" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.buffer.read()
    except (OSError, ValueError):
        data = b""
    try:
        line = status_line(data, time.time())
    except Exception:       # whatever went wrong, keep the status line quiet
        line = "5h -- · week --"
    try:
        sys.stdout.buffer.write((line + "\n").encode("utf-8"))  # whatever the locale
        sys.stdout.flush()
    except (OSError, AttributeError, ValueError):
        pass


# -- running /usage

_children = set()


def _kill(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)   # its own session: helpers go too
    except OSError:
        pass


@atexit.register
def _kill_children():
    """Do not leave a running check behind when fw16led exits."""
    for proc in list(_children):
        _kill(proc)


def _child_env():
    env = dict(os.environ, TZ="UTC")
    if getattr(sys, "frozen", False):   # PyInstaller binary: undo its library path
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
    return env


def run_usage():
    """Output of one `/usage` check, or None if it failed or timed out."""
    home = os.path.expanduser("~")      # not whatever project dash was started in
    try:
        proc = subprocess.Popen(USAGE_COMMAND, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env=_child_env(), start_new_session=True,
                                cwd=home if os.path.isdir(home) else None,
                                encoding="utf-8", errors="replace")
    except OSError:
        return None
    _children.add(proc)
    try:
        output, _ = proc.communicate(timeout=CHECK_TIMEOUT)
        return output if proc.returncode == 0 else None
    except subprocess.TimeoutExpired:
        _kill(proc)
        try:
            proc.communicate(timeout=5)     # reap it
        except subprocess.TimeoutExpired:
            pass
        return None
    finally:
        _children.discard(proc)


class ClaudeUsage:
    """Chooses, for each limit, between `/usage` and the saved file."""

    def __init__(self):
        self.last_good = {}     # key -> Reading from /usage
        self.current = set()    # keys the latest check read
        self.failed = set()     # keys the latest check should have read but did not
        self.warned = False
        self.saved = {}
        self.lock = threading.Lock()
        self.reload()

    def start(self):
        """Check now and every CHECK_EVERY seconds, in the background."""
        threading.Thread(target=self._run, name="claude-usage", daemon=True).start()

    def _run(self):
        pause = threading.Event()
        while True:
            began = time.monotonic()
            try:
                self.check()
            except Exception as e:      # never let one bad check end the checking
                print(f"fw16led: Claude usage check failed: {e!r}", file=sys.stderr)
            pause.wait(max(1.0, CHECK_EVERY - (time.monotonic() - began)))

    def check(self):
        """Run `/usage` once and take in the result (blocks)."""
        output = run_usage()
        now = time.time()
        if output is None or not_signed_in(output):
            readings, failed = {}, set(KEYS)
            unrecognised = False
        else:
            readings, unreadable = parse_usage(output, now)
            failed = set(unreadable)
            unrecognised = bool(failed)
        with self.lock:
            self.last_good.update(readings)
            self.current, self.failed = set(readings), failed
        if unrecognised and not self.warned:
            self.warned = True
            self._warn(failed, now)

    def _warn(self, failed, now):
        saved = load_saved(now)
        if failed & saved.keys():
            instead = "using the limits saved by `fw16led claude-statusline` where they are newer"
        else:
            instead = "the `fw16led claude-statusline` fallback is not in use (nothing saved)"
        print(f"fw16led: cannot read the Claude limits from `/usage`, its format may have changed; "
              f"{instead}.", file=sys.stderr, flush=True)

    def reload(self):
        """Reread the saved file."""
        self.saved = load_saved(time.time())

    def limits(self, now):
        """(5-hour, weekly) LimitState at Unix time `now`."""
        return tuple(self._limit(key, now) for key in KEYS)

    def _limit(self, key, now):
        with self.lock:
            good, current, failed = self.last_good.get(key), key in self.current, key in self.failed
        saved = self.saved.get(key)
        if current:
            r = good
        else:
            r = max((x for x in (good, saved) if x is not None), key=lambda x: x.read_at, default=None)
        if r is None:
            return NO_DATA
        if r.resets_at is None or r.resets_at <= now:
            # a broken source must not look like zero usage
            return NO_DATA if failed and saved is None else LimitState(0.0, None)
        return LimitState(r.used, r.resets_at)
