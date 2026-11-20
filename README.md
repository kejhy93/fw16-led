# fw16led

Effects for the Framework 16 LED Matrix input modules. Every detected module is
combined into one canvas, left to right (9×34 each, 18×34 for two). Python
standard library only.

```sh
fw16led rain        [--density 1.0] [--speed 1.0]
fw16led christmas   [--snow 1.0]
fw16led life        [--speed 10] [--density 0.3] [--pattern random|glider|rpent|acorn|lwss|pulsar] [--linger 2]
fw16led off
```

Shared options (after the effect name): `--fps`, `--brightness 0-255`,
`--swap` (flip left/right), `--port /dev/ttyACMx` (repeat for left then right).
Ctrl+C blanks the modules.

## Install

No install needed. `~/.local/bin/fw16led` is a symlink to `fw16led.sh`, which runs
the package from this folder. `matrix-rain` and `christmas-matrix` in
`~/.local/bin` are wrappers kept for old habits. Alternatively: `pip install --user -e .`

## Layout

- `fw16led/panels.py`: device discovery, serial protocol, gamma, multi-panel `Display`
- `fw16led/effects/`: one module per effect, registered in `effects/__init__.py`
- `fw16led/__main__.py`: CLI and frame loop
- `archive/`: the original standalone scripts

## Adding an effect

Create `fw16led/effects/<name>.py` with a class that has `name`, `help`,
`defaults` (e.g. `{"fps": 30, "brightness": 255}`), a classmethod
`add_args(parser)`, `__init__(width, height, args)`, `update(dt)` and
`render(t)`. `render` returns `canvas[x][y]` floats in 0..1, before gamma.
Then add it to `EFFECTS` in `effects/__init__.py`.

## Protocol notes

- The firmware parses one command per USB packet, so each command needs its own `write()`.
- Frames use greyscale columns: `32 AC 07 <col> <34 bytes>` ×9, then `32 AC 08 00` to commit.
- Wake the modules with `32 AC 03 00` first. They may be asleep.
- Sorting the modules by USB path puts the right one first on this laptop, so `find_panels()` reverses that order.
