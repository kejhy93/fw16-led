# fw16led

Effects for the Framework 16 LED Matrix input modules. Every detected module is
combined into one canvas, left to right (9×34 each, 18×34 for two). Python
standard library only.

```sh
fw16led rain        [--density 1.0] [--speed 1.0]
fw16led christmas   [--snow 1.0]
fw16led life        [--speed 10] [--density 0.3] [--pattern random|glider|rpent|acorn|lwss|pulsar] [--linger 2]
fw16led dash        [--screens digital,cpu,ram,temp,gpu,binary,fan,net,bat] [--duration 15]
                    [--transition slide|fade|none] [--no-titles] [--12h]
                    [--alert-temp 0] [--alert-battery 10]
fw16led off
```

### dash

Rotates through clock and hardware screens (default brightness 120, 15 s per screen). Hardware screens open with a title card
(CPU, RAM, ...) and show two numbers in the top rows (left | right):

| screen    | shows                                                        | header              |
|-----------|--------------------------------------------------------------|---------------------|
| `digital` | big HH (left) and MM (right), seconds bar on the bottom row  |                     |
| `binary`  | BCD binary clock, hours left, minutes right, seconds bar     |                     |
| `cpu`     | one bar per thread (8 per panel) with peak dots ¹            | total % / busiest % |
| `ram`     | liquid tanks: RAM left, swap right                           | RAM % / swap %      |
| `temp`    | thermometers C=CPU N=NVMe / G=GPU A=ambient, 30-100 C        | CPU C / GPU C       |
| `gpu`     | scrolling load history, I=iGPU left, D=dGPU right ²          | iGPU % / dGPU %     |
| `fan`     | rotors spinning at the real fan RPM, with airflow            | RPM/100 per fan     |
| `net`     | download falls down the left, upload rises on the right      | arrow + B/K/M/G     |
| `bat`     | battery icon (pulses when charging, blinks when low) + %     |                     |

¹ More than 16 threads are averaged in 16 groups of neighbouring threads, one bar each.
² A rolling history of the last 11 s of samples. The dGPU only has readings while
`gpu` or `temp` is shown (see below); the rest of its history is empty. GPU load and
temperature come from the amdgpu driver (`gpu_busy_percent`); other GPUs show `--`.

`--screens cpu` keeps a single screen. `--alert-temp N` jumps to `temp` while the CPU is at
or above N C, and `--alert-battery N` jumps to `bat` when discharging at or below N %. When the alert
clears, the screen it interrupted comes back. An alert holds through up to 3 s of
unavailable readings.
The dGPU is only read while `gpu` or `temp` is shown, and only if it is already awake,
so it can still runtime-suspend. (While dash is on those screens, polling may keep an
awake dGPU from suspending.)
`G` is the dGPU when there is one, otherwise the iGPU.

dash is laid out for two modules (left half / right half of each screen). With a
single module only the left half of each screen is shown.

Shared options (after the effect name): `--fps`, `--brightness 0-255`,
`--swap` (flip left/right), `--port /dev/ttyACMx` (repeat for left then right).
Ctrl+C blanks the modules.

## Install

No install needed. `~/.local/bin/fw16led` is a symlink to `fw16led.sh`, which runs
the package from this folder. `matrix-rain` and `christmas-matrix` in
`~/.local/bin` are wrappers kept for old habits. Alternatively: `pip install --user -e .`

## Layout

- `fw16led/panels.py`: device discovery, serial protocol, gamma, multi-panel `Display`
- `fw16led/effects/`: one module per effect, registered in `effects/__init__.py`.
  `dash/` is a package: `sensors.py` (/proc and /sys readings), `screens.py`,
  `draw.py` (canvas helpers) and the scheduler in `__init__.py`
- `fw16led/font.py`: the 3x5 pixel font shared by the effects
- `fw16led/__main__.py`: CLI and frame loop
- `archive/`: the original standalone scripts

## Adding an effect

Create `fw16led/effects/<name>.py` (or a package `fw16led/effects/<name>/`, as
`dash` is) with a class that has `name`, `help`, `defaults` (e.g.
`{"fps": 30, "brightness": 255}`), a classmethod `add_args(parser)`,
`__init__(width, height, args)`, `update(dt)` and `render(t)`. `render` returns `canvas[x][y]` floats in 0..1, before gamma.
Then add it to `EFFECTS` in `effects/__init__.py`.

## Protocol notes

- The firmware parses one command per USB packet, so each command needs its own `write()`.
- Frames use greyscale columns: `32 AC 07 <col> <34 bytes>` ×9, then `32 AC 08 00` to commit.
- Wake the modules with `32 AC 03 00` first. They may be asleep.
- Sorting the modules by USB path puts the right one first on this laptop, so `find_panels()` reverses that order.
