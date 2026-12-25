"""The settings file: where it is, what it may hold and how it is checked.

The accepted keys are built from the argparse options, so a new option works in
the file without extra code.
"""
import argparse
import json
import os
import stat
from typing import NamedTuple

from .options import shown

MAX_SIZE = 1 << 20      # bytes; a settings file is a few hundred


class SettingsError(Exception):
    """A settings file that cannot be used; the message names it."""


class Settings(NamedTuple):
    shared: dict        # dest -> value
    effects: dict       # effect name -> {dest -> value}


NO_SETTINGS = Settings({}, {})


class Schema(NamedTuple):
    shared: dict        # key -> argparse action
    effects: dict       # effect name -> {key -> argparse action}


def keys_of(parser):
    """{key: action} of the options of `parser` that are settings."""
    keys = {}
    for action in parser._actions:
        long = [s for s in action.option_strings if s.startswith("--")]
        if long and action.dest not in ("help", "config"):
            keys[long[0][2:]] = action
    return keys


def default_path():
    base = os.environ.get("XDG_CONFIG_HOME", "")
    if not os.path.isabs(base):     # unset, empty or relative: the XDG default
        base = os.path.expanduser("~/.config")
    return os.path.join(base, "fw16led", "config.json")


def find_path(given):
    """The settings file to use; `given` is the value of --config or None."""
    return default_path() if given is None else given


def read(path):
    """The bytes of the file, or None if there is none."""
    try:
        info = os.stat(path)
        if not stat.S_ISREG(info.st_mode):      # reading a pipe could block for ever
            raise SettingsError(f"{path}: not a regular file")
        with open(path, "rb") as f:
            data = f.read(MAX_SIZE + 1)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError) as e:
        raise SettingsError(f"{path}: cannot read it: {getattr(e, 'strerror', None) or e}")
    if len(data) > MAX_SIZE:
        raise SettingsError(f"{path}: too large to be a settings file")
    return data


def _no_duplicates(pairs):
    found = {}
    for key, value in pairs:
        if key in found:
            raise ValueError(f"key {shown(key)} appears twice in one object")
        found[key] = value
    return found


def _no_constant(name):
    raise ValueError(f"{name} is not a number in JSON")


def parse(data, path, schema):
    """Settings from the bytes of the file; all of it is checked."""
    try:
        top = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_no_duplicates,
                         parse_constant=_no_constant)
    except RecursionError:
        raise SettingsError(f"{path}: not a settings file: nested too deeply")
    except UnicodeDecodeError:
        raise SettingsError(f"{path}: not a settings file: not UTF-8 text")
    except ValueError as e:
        raise SettingsError(f"{path}: invalid JSON: {e}")

    def obj(value, where):
        if not isinstance(value, dict):
            raise SettingsError(f"{path}: {where}: must be an object {{...}}, not {shown(value)}")
        return value

    def known(value, names, where):
        for key in value:
            if key not in names:
                raise SettingsError(f"{path}: {where}: unknown key {shown(key)}; "
                                    f"expected one of {', '.join(names)}")
        return value

    def section(value, keys, where):
        values = {}
        for key, item in known(obj(value, where), keys, where).items():
            try:
                values[keys[key].dest] = convert(keys[key], item)
            except (ValueError, OverflowError) as e:
                raise SettingsError(f"{path}: {where}.{key}: {e}")
        return values

    known(obj(top, "the file"), ("shared", "effects"), "the file")
    shared = section(top.get("shared", {}), schema.shared, "shared")
    effects = known(obj(top.get("effects", {}), "effects"), tuple(schema.effects), "effects")
    return Settings(shared, {name: section(value, schema.effects[name], f"effects.{name}")
                             for name, value in effects.items()})


def convert(action, value):
    """The value of the option `action` for the JSON `value`; ValueError if wrong."""
    if action.nargs == 0:       # a flag
        if not isinstance(value, bool):
            raise ValueError(f"must be true or false, not {shown(value)}")
        if isinstance(action.const, bool):      # store_true, store_false
            return value if action.const else not value
        return value                            # BooleanOptionalAction
    if isinstance(action, argparse._AppendAction):
        if not isinstance(value, list) or not value:
            raise ValueError(f"must be a non-empty list, not {'[]' if value == [] else shown(value)}")
        return [_one(action, item) for item in value]
    return _one(action, value)


def _one(action, value):
    kind = action.type
    if hasattr(kind, "from_json"):
        result = kind.from_json(value)
    elif kind in (int, float):
        allowed = (int,) if kind is int else (int, float)
        # value - value is not 0 for infinity (1e999)
        if isinstance(value, bool) or not isinstance(value, allowed) or value - value != 0:
            raise ValueError(f"must be a number, not {shown(value)}")
        result = kind(value)
    elif not isinstance(value, str):
        raise ValueError(f"must be a string, not {shown(value)}")
    elif kind is None:
        result = value
    else:
        try:
            result = kind(value)
        except (TypeError, argparse.ArgumentTypeError) as e:
            raise ValueError(str(e))
    if action.choices is not None and result not in action.choices:
        raise ValueError(f"must be one of {', '.join(map(str, action.choices))}, not {shown(value)}")
    return result


def resolve(settings, effect, defaults, explicit):
    """The options of `effect`: command line, then its section, then the shared
    section, then the built-in default.

    `defaults`: the Namespace of the effect without options. `explicit`: only the
    options given on the command line.
    """
    values = dict(vars(defaults))
    values.update(settings.shared)
    values.update(settings.effects.get(effect, {}))
    values.update(explicit)
    return argparse.Namespace(**values)


def init(path, effects):
    """Write a starter file with empty sections; never overwrite one."""
    text = json.dumps({"shared": {}, "effects": {name: {} for name in effects}}, indent=2)
    try:
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
    except (OSError, ValueError) as e:
        raise SettingsError(f"{path}: cannot create its folder: {getattr(e, 'strerror', None) or e}")
    try:
        with open(path, "x", encoding="utf-8") as f:    # exclusive: fails if it exists
            f.write(text + "\n")
    except FileExistsError:
        raise SettingsError(f"{path}: already exists, not overwritten")
    except (OSError, ValueError) as e:
        raise SettingsError(f"{path}: cannot write it: {getattr(e, 'strerror', None) or e}")
