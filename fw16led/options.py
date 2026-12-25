"""Value types for options that are both command line options and settings.

Each is an argparse `type=` (called with the command line text) and checks a
value from the settings file with `from_json`, so both follow the same rules.
"""
import argparse
import math
import os


def shown(value):
    """`value` for an error message: short, and safe for any JSON value."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    text = repr(value)
    return text if len(text) <= 60 else text[:57] + "..."


class Number:
    """A whole (`kind=int`) or any finite (`kind=float`) number from `lo` to `hi`."""

    def __init__(self, kind, lo, hi):
        self.kind, self.lo, self.hi = kind, lo, hi

    def _wanted(self):
        return "a whole number" if self.kind is int else "a number"

    def _check(self, value):
        # a whole number of any size compares fine; isfinite() would overflow on it
        if isinstance(value, float) and not math.isfinite(value) or not self.lo <= value <= self.hi:
            raise ValueError(f"must be between {self.lo} and {self.hi}, not {shown(value)}")
        return self.kind(value)

    def __call__(self, text):
        try:
            value = self.kind(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"must be {self._wanted()}, not {shown(text)}")
        try:
            return self._check(value)
        except ValueError as e:
            raise argparse.ArgumentTypeError(str(e))

    def from_json(self, value):
        allowed = (int,) if self.kind is int else (int, float)
        if isinstance(value, bool) or not isinstance(value, allowed):
            raise ValueError(f"must be {self._wanted()}, not {shown(value)}")
        return self._check(value)


class DevicePath:
    """One serial device."""

    def __call__(self, text):
        try:
            return self.from_json(text)
        except ValueError as e:
            raise argparse.ArgumentTypeError(str(e))

    def from_json(self, value):
        if not isinstance(value, str) or not value or "\0" in value:
            raise ValueError(f"must be a device path, not {shown(value)}")
        try:
            os.fsencode(value)
        except UnicodeError:
            raise ValueError(f"must be a device path, not {shown(value)}")
        return value
