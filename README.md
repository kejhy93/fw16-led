# fw16led

Effects for the Framework 16 LED Matrix input modules. Every detected module is
combined into one canvas, left to right (9×34 each, 18×34 for two). Python
standard library only.

```sh
fw16led rain        [--density 1.0] [--speed 1.0]
fw16led christmas   [--snow 1.0]
fw16led life        [--speed 10] [--density 0.3] [--pattern random|glider|rpent|acorn|lwss|pulsar] [--linger 2]
fw16led dash        [--screens digital,cpu,ram,temp,gpu,binary,fan,net,bat,claude] [--duration 15]
                    [--transition slide|fade|none] [--no-titles] [--12h]
                    [--alert-temp 0] [--alert-battery 10]
fw16led off
fw16led config init|path    # see "Settings"
fw16led claude-statusline   # for Claude Code, see "Claude limits"
```

All effects take `--fps 1-240`, `--brightness 0-255`, `--swap`, `--port` and `--config`. To avoid
repeating options on each run, put them in the [settings file](#settings).

### dash

Rotates through clock, hardware and Claude limit screens (default brightness 120, 15 s per screen). All but the clocks open
with a title card (CPU, RAM, ...), and most show two numbers in the top rows (left | right).

**By default dash starts Claude Code**, if it is installed, to read your subscription limits;
Claude Code contacts Anthropic. Leave `claude` out of `--screens` to turn that off (see
[Claude limits](#claude-limits)).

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
| `claude`  | embers for the Claude 5-hour (left) and weekly (right) limit, with the time to reset (title card `AI`) | % used / % used |

¹ More than 16 threads are averaged in 16 groups of neighbouring threads, one bar each.
² A rolling history of the last 11 s of samples. The dGPU only has readings while
`gpu` or `temp` is shown (see below); the rest of its history is empty. GPU load and
temperature come from the amdgpu driver (`gpu_busy_percent`); other GPUs show `--`.

#### What the screens look like

Rendered from the real code with fixed sensor values. Each block is both modules side by side
(18×34 LEDs); `│` is the gap between them. `██` bright, `▓▓` medium, `░░` dim.

<details>
<summary>Title card</summary>

Shown for a second before each hardware screen (here `CPU`). Letters are stacked top to bottom, mirrored on both modules.

```
  ████████████     │     ████████████
  ████████████     │     ████████████
  ████             │     ████
  ████             │     ████
  ████             │     ████
  ████             │     ████
  ████             │     ████
  ████             │     ████
  ████████████     │     ████████████
  ████████████     │     ████████████
                   │
                   │
  ████████████     │     ████████████
  ████████████     │     ████████████
  ████    ████     │     ████    ████
  ████    ████     │     ████    ████
  ████████████     │     ████████████
  ████████████     │     ████████████
  ████             │     ████
  ████             │     ████
  ████             │     ████
  ████             │     ████
                   │
                   │
  ████    ████     │     ████    ████
  ████    ████     │     ████    ████
  ████    ████     │     ████    ████
  ████    ████     │     ████    ████
  ████    ████     │     ████    ████
  ████    ████     │     ████    ████
  ████    ████     │     ████    ████
  ████    ████     │     ████    ████
  ████████████     │     ████████████
  ████████████     │     ████████████
```

</details>

<details>
<summary>`digital`, 13:47:30</summary>

Hours on the left module (1 over 3), minutes on the right (4 over 7). The bottom row is the seconds bar: half full at :30.

```
      ██████       │ ██████      ██████
      ██████       │ ██████      ██████
      ██████       │ ██████      ██████
████████████       │ ██████      ██████
████████████       │ ██████      ██████
████████████       │ ██████      ██████
      ██████       │ ██████████████████
      ██████       │ ██████████████████
      ██████       │ ██████████████████
      ██████       │             ██████
      ██████       │             ██████
      ██████       │             ██████
██████████████████ │             ██████
██████████████████ │             ██████
██████████████████ │             ██████
                   │
                   │
██████████████████ │ ██████████████████
██████████████████ │ ██████████████████
██████████████████ │ ██████████████████
            ██████ │             ██████
            ██████ │             ██████
            ██████ │             ██████
██████████████████ │       ██████
██████████████████ │       ██████
██████████████████ │       ██████
            ██████ │       ██████
            ██████ │       ██████
            ██████ │       ██████
██████████████████ │       ██████
██████████████████ │       ██████
██████████████████ │       ██████
                   │
██████████████████ │
```

</details>

<details>
<summary>`binary`, 13:47:30</summary>

Squares are worth 8, 4, 2, 1 from top to bottom; add up the lit ones in each column. Left: hour tens **1**, hour ones **3** (2+1). Right: minute tens **4**, minute ones **7** (4+2+1). Unlit squares show as dim outlines. Hour tens only has the 2 and 1 squares, minute tens only 4, 2, 1.

```
          ░░░░░░░░ │           ░░░░░░░░
          ░░    ░░ │           ░░    ░░
          ░░    ░░ │           ░░    ░░
          ░░    ░░ │           ░░    ░░
          ░░    ░░ │           ░░    ░░
          ░░░░░░░░ │           ░░░░░░░░
                   │
                   │
          ░░░░░░░░ │ ████████  ████████
          ░░    ░░ │ ████████  ████████
          ░░    ░░ │ ████████  ████████
          ░░    ░░ │ ████████  ████████
          ░░    ░░ │ ████████  ████████
          ░░░░░░░░ │ ████████  ████████
                   │
                   │
░░░░░░░░  ████████ │ ░░░░░░░░  ████████
░░    ░░  ████████ │ ░░    ░░  ████████
░░    ░░  ████████ │ ░░    ░░  ████████
░░    ░░  ████████ │ ░░    ░░  ████████
░░    ░░  ████████ │ ░░    ░░  ████████
░░░░░░░░  ████████ │ ░░░░░░░░  ████████
                   │
                   │
████████  ████████ │ ░░░░░░░░  ████████
████████  ████████ │ ░░    ░░  ████████
████████  ████████ │ ░░    ░░  ████████
████████  ████████ │ ░░    ░░  ████████
████████  ████████ │ ░░    ░░  ████████
████████  ████████ │ ░░░░░░░░  ████████
                   │
                   │
                   │
██████████████████ │
```

</details>

<details>
<summary>`cpu`, 16 threads, 37 % total, busiest thread 92 %</summary>

One bar per thread, 8 per module, with a peak dot that lingers above each bar. Header: total % | busiest thread %.

```
  ██████  ██████   │   ██████  ██████
      ██      ██   │   ██  ██      ██
  ██████    ██     │   ██████  ██████
      ██    ██     │       ██  ██
  ██████    ██     │   ██████  ██████
                   │
                   │
                   │
██                 │
██                 │
██                 │
██                 │       ██
██                 │       ██
██                 │       ██
██                 │       ██
██      ██         │       ██
██      ██         │       ██
██      ██         │       ██
██      ██         │   ██  ██
██      ██         │   ██  ██
██      ██         │   ██  ██      ██
██      ██         │   ██  ██      ██
██  ██  ██         │   ██  ██      ██
██  ██  ██         │   ██  ██      ██
██  ██  ██         │   ██  ██  ██  ██
██  ██  ██    ██   │   ██  ██  ██  ██
██  ██  ██    ▓▓   │   ██  ██  ██  ██
██  ██  ████  ▓▓   │   ██  ██  ██  ████
██  ██  ██▓▓  ▓▓   │   ██  ██████  ██▓▓
██████  ██▓▓  ▓▓   │   ██  ██▓▓██  ██▓▓
██▓▓██  ██▓▓  ▓▓   │   ██████▓▓██  ██▓▓
██▓▓██████▓▓  ▓▓   │   ██▓▓██▓▓██████▓▓
██▓▓██▓▓██▓▓██▓▓   │   ██▓▓██▓▓██▓▓██▓▓
██▓▓██▓▓██▓▓██▓▓   │   ██▓▓██▓▓██▓▓██▓▓
```

</details>

<details>
<summary>`ram`, RAM 62 %, swap 18 %</summary>

Liquid tanks with a moving surface and rising bubbles. RAM on the left, swap on the right (empty tank if there is no swap).

```
  ██████  ██████   │     ██    ██████
  ██          ██   │   ████    ██  ██
  ██████  ██████   │     ██    ██████
  ██  ██  ██       │     ██    ██  ██
  ██████  ██████   │   ██████  ██████
                   │
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░              ░░ │ ░░              ░░
░░  ░░▓▓▓▓      ░░ │ ░░              ░░
░░████▓▓▓▓██▓▓▓▓░░ │ ░░              ░░
░░▓▓▓▓▓▓▓▓▓▓██▓▓░░ │ ░░              ░░
░░▓▓██▓▓▓▓▓▓▓▓▓▓░░ │ ░░              ░░
░░▓▓▓▓▓▓▓▓▓▓▓▓██░░ │ ░░              ░░
░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░ │ ░░              ░░
░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░ │ ░░              ░░
░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░ │ ░░              ░░
░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░ │ ░░              ░░
░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░ │ ░░              ░░
░░██▓▓▓▓▓▓▓▓▓▓▓▓░░ │ ░░              ░░
░░▓▓▓▓▓▓▓▓▓▓██▓▓░░ │ ░░░░            ░░
░░▓▓▓▓▓▓▓▓▓▓██▓▓░░ │ ░░████▓▓    ▓▓██░░
░░▓▓██▓▓▓▓▓▓▓▓▓▓░░ │ ░░▓▓▓▓▓▓████▓▓▓▓░░
░░▓▓▓▓▓▓▓▓▓▓▓▓██░░ │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░ │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░ │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
░░░░░░░░░░░░░░░░░░ │ ░░░░░░░░░░░░░░░░░░
```

</details>

<details>
<summary>`temp`, CPU 68 °C, NVMe 41 °C, GPU 52 °C, ambient 33 °C</summary>

Thermometers from 30 to 100 °C, letters underneath: C N | G A. They pulse at 80 °C and above. Header: CPU °C | GPU °C.

```
  ██████  ██████   │   ██████  ██████
  ██      ██  ██   │   ██          ██
  ██████  ██████   │   ██████  ██████
  ██  ██  ██  ██   │       ██  ██
  ██████  ██████   │   ██████  ██████
                   │
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
    ░░      ░░     │     ░░      ░░
  ██████    ░░     │     ░░      ░░
  ██████    ░░     │     ░░      ░░
  ██████    ░░     │     ░░      ░░
  ██████    ░░     │     ░░      ░░
  ██████    ░░     │     ░░      ░░
  ██████    ░░     │   ▓▓▓▓▓▓    ░░
  ██████    ░░     │   ██████    ░░
  ██████    ░░     │   ██████    ░░
  ██████  ░░░░░░   │   ██████    ░░
  ██████  ██████   │   ██████    ░░
  ██████  ██████   │   ██████    ░░
  ██████  ██████   │   ██████  ██████
                   │
  ██████  ████     │   ██████    ██
  ██      ██  ██   │   ██      ██  ██
  ██      ██  ██   │   ██  ██  ██████
  ██      ██  ██   │   ██  ██  ██  ██
  ██████  ██  ██   │   ██████  ██  ██
```

</details>

<details>
<summary>`gpu`, iGPU 35 %, dGPU 72 %</summary>

Scrolling load history, newest at the bottom; the wider the row, the busier the GPU. I = integrated (left), D = discrete (right). While the dGPU is suspended the right side shows OFF.

```
  ██████  ██████   │   ██████  ██████
      ██  ██       │       ██      ██
  ██████  ██████   │     ██    ██████
      ██      ██   │     ██    ██
  ██████  ██████   │     ██    ██████
                   │
      ▓▓▓▓▓▓       │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
    ░░▓▓▓▓▓▓░░     │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
    ░░▓▓▓▓▓▓░░     │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
    ▓▓▓▓▓▓▓▓▓▓     │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
    ▓▓▓▓▓▓▓▓▓▓     │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
    ▓▓▓▓▓▓▓▓▓▓     │ ░░▓▓▓▓▓▓▓▓▓▓▓▓▓▓░░
    ▓▓▓▓▓▓▓▓▓▓     │   ▓▓▓▓▓▓▓▓▓▓▓▓▓▓
    ▓▓▓▓▓▓▓▓▓▓     │   ▓▓▓▓▓▓▓▓▓▓▓▓▓▓
    ░░▓▓▓▓▓▓░░     │   ▓▓▓▓▓▓▓▓▓▓▓▓▓▓
      ▓▓▓▓▓▓       │   ░░▓▓▓▓▓▓▓▓▓▓░░
      ▓▓██▓▓       │   ░░██████████░░
      ░░██░░       │     ██████████
      ░░██░░       │     ██████████
        ██         │     ▓▓██████▓▓
        ██         │     ▓▓██████▓▓
        ██         │     ▓▓██████▓▓
        ██         │     ▓▓██████▓▓
      ░░██░░       │     ██████████
      ██████       │     ██████████
      ██████       │     ██████████
    ▓▓██████▓▓     │   ░░██████████░░
    ██████████     │   ▓▓██████████▓▓
                   │
      ██████       │       ████
        ██         │       ██  ██
        ██         │       ██  ██
        ██         │       ██  ██
      ██████       │       ████
```

</details>

<details>
<summary>`fan`, 2600 and 3100 RPM</summary>

Rotors spin at a speed that follows the real fan RPM, with airflow streaks below. Header: RPM / 100 for each fan.

```
  ██████  ██████   │   ██████    ██
      ██  ██       │       ██  ████
  ██████  ██████   │   ██████    ██
  ██      ██  ██   │       ██    ██
  ██████  ██████   │   ██████  ██████
                   │
                   │
                   │
      ░░░░░░       │       ░░░░░░
  ░░░░      ░░░░   │   ░░░░░░▓▓░░░░░░
░░░░          ░░░░ │ ░░    ░░██░░    ░░
░░▓▓░░      ▓▓▓▓░░ │ ░░      ██      ░░
░░▓▓██░░██▓▓██▓▓░░ │         ██
      ██████       │       ██████
        ██         │ ░░▓▓██▓▓██▓▓██▓▓░░
░░      ██      ░░ │ ░░▓▓░░      ▓▓▓▓░░
░░    ░░██░░    ░░ │ ░░░░          ░░░░
  ░░░░░░▓▓▓▓░░░░   │   ░░░░      ░░░░
      ░░░░░░       │       ░░░░░░
  ░░      ░░       │   ░░  ▓▓
  ▓▓      ░░       │   ░░  ▓▓      ░░
  ░░░░    ▓▓       │   ▓▓          ░░
  ▓▓░░░░           │   ░░          ▓▓
    ▓▓░░  ░░       │   ▓▓
      ▓▓  ░░░░     │   ▓▓      ░░
          ▓▓░░░░   │       ░░  ░░
      ░░    ▓▓░░   │       ░░░░▓▓
      ░░      ▓▓   │       ▓▓░░    ░░
      ▓▓      ░░   │   ░░    ▓▓    ░░
      ░░    ░░▓▓   │   ░░          ▓▓
      ▓▓    ░░     │   ▓▓
      ░░░░  ▓▓     │   ▓▓  ░░
    ░░▓▓░░         │       ░░  ░░
    ░░  ▓▓         │       ▓▓  ░░
```

</details>

<details>
<summary>`net`, 4.2 MB/s down, 85 kB/s up</summary>

Download falls down the left module, upload rises up the right; more traffic means more and faster drops. Header: arrow + unit (B, K, M, G per second).

```
    ██    ██  ██   │     ██    ██  ██
    ██    ██████   │   ██████  ██  ██
    ██    ██████   │     ██    ████
  ██████  ██  ██   │     ██    ██  ██
    ██    ██  ██   │     ██    ██  ██
                   │
      ██    ░░     │
░░          ██     │ ██
░░                 │ ██      ██
██            ░░   │ ██      ░░
              ░░   │ ░░      ░░
      ░░      ██   │ ░░
      ░░           │
  ░░  ██           │
░░░░               │         ██    ████
░░██               │         ░░    ░░░░
██          ░░     │         ░░    ░░░░
            ░░     │               ██
          ░░██     │               ░░
          ░░       │   ██          ░░
      ░░  ██       │   ░░        ██
      ░░           │ ██░░        ░░
      ██           │ ░░          ░░
      ░░           │ ░░    ████
      ░░           │       ░░░░    ██
      ██           │       ░░░░    ░░
      ██           │               ░░██
      ░░           │                 ░░
      ██           │     ██          ░░
    ░░             │ ██  ░░
    ░░  ░░         │ ░░  ░░
    ██  ░░         │ ░░  ██
    ░░  ██         │   ██░░
    ░░             │ ██░░░░
```

</details>

<details>
<summary>`bat`, 73 %, charging</summary>

Battery icon on the left (a bright band travels up while charging, the fill blinks when low), the percentage on the right.

```
      ▓▓▓▓▓▓       │ ██████████████████
      ▓▓▓▓▓▓       │ ██████████████████
▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │ ██████████████████
▓▓              ▓▓ │             ██████
▓▓              ▓▓ │             ██████
▓▓              ▓▓ │             ██████
▓▓              ▓▓ │       ██████
▓▓              ▓▓ │       ██████
▓▓              ▓▓ │       ██████
▓▓              ▓▓ │       ██████
▓▓              ▓▓ │       ██████
▓▓  ░░░░░░░░░░  ▓▓ │       ██████
▓▓  ██████████  ▓▓ │       ██████
▓▓  ██████████  ▓▓ │       ██████
▓▓  ██████████  ▓▓ │       ██████
▓▓  ██████████  ▓▓ │
▓▓  ██████████  ▓▓ │
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓  ██████████  ▓▓ │             ██████
▓▓  ██████████  ▓▓ │             ██████
▓▓  ██████████  ▓▓ │             ██████
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓  ██████████  ▓▓ │             ██████
▓▓  ██████████  ▓▓ │             ██████
▓▓  ██████████  ▓▓ │             ██████
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓  ██████████  ▓▓ │ ██████████████████
▓▓              ▓▓ │
▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓ │
```

</details>

<details>
<summary>`claude`, 5-hour limit 41 % (resets in 1 h 50 min), weekly 75 % (in 6 days 4 hours)</summary>

The higher the pile of embers, the more of the limit is used; sparks rise from its top. The two
bottom lines count down to the reset: hours over minutes (`1H` `50`), or from 24 hours up, days over
hours (`6D` `04`). From 10 to 23 hours the minutes do not fit, so only the hours are shown (`23` `H`).

```
  ██  ██    ██     │   ██████  ██████
  ██  ██  ████     │       ██  ██
  ██████    ██     │     ██    ██████
      ██    ██     │     ██        ██
      ██  ██████   │     ██    ██████
                   │
                   │
                   │
                   │
                   │ ░░▓▓░░  ░░░░    ░░
                   │ ██░░██░░▓▓██░░▓▓██
                   │ ▓▓░░▓▓▓▓▓▓▓▓██████
                   │ ██▓▓░░██▓▓▓▓░░████
    ██             │ ░░░░▓▓▓▓██▓▓██░░▓▓
██░░               │ ████▓▓██░░░░▓▓░░░░
▓▓██▓▓  ▓▓██    ██ │ ▓▓██░░░░▓▓▓▓░░▓▓░░
░░▓▓░░▓▓░░░░▓▓▓▓██ │ ░░▓▓▓▓██▓▓░░░░▓▓░░
░░░░▓▓░░██░░▓▓░░██ │ ░░░░░░▓▓██░░░░▓▓▓▓
██▓▓░░▓▓░░▓▓██▓▓██ │ ▓▓▓▓▓▓░░▓▓░░██▓▓██
░░▓▓██▓▓▓▓░░░░▓▓░░ │ ████░░░░░░▓▓░░██░░
██░░▓▓██░░▓▓▓▓░░░░ │ ░░░░██░░░░░░░░░░░░
▓▓░░██▓▓▓▓▓▓▓▓░░▓▓ │ ▓▓▓▓▓▓▓▓▓▓▓▓░░▓▓▓▓
                   │
    ██    ██  ██   │   ██████  ████
  ████    ██  ██   │   ██      ██  ██
    ██    ██████   │   ██████  ██  ██
    ██    ██  ██   │   ██  ██  ██  ██
  ██████  ██  ██   │   ██████  ████
                   │
  ██████  ██████   │   ██████  ██  ██
  ██      ██  ██   │   ██  ██  ██  ██
  ██████  ██  ██   │   ██  ██  ██████
      ██  ██  ██   │   ██  ██      ██
  ██████  ██████   │   ██████      ██
```

</details>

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

#### Claude limits

The `claude` screen shows how much of a Claude subscription's two limits is used: the 5-hour
limit on the left module and the weekly limit (all models) on the right. With a single module
only the 5-hour limit is visible. It is last in the default rotation; use it elsewhere with
`--screens digital,claude,bat`, or alone with `--screens claude`.

| panel shows | meaning |
|---|---|
| percentage, embers, countdown | how much is used and how long until the reset |
| no percentage, full pulsing embers, countdown | the limit is used up (100 %) |
| `0` without a countdown | nothing used, or the reset time has passed |
| `--`, nothing else | no data |

**Where the numbers come from.** While `claude` is in the rotation, dash runs
`claude --safe-mode -p "/usage" --no-session-persistence` in the background when it starts and
then every 5 minutes. This starts Claude Code, which contacts Anthropic; it sends no prompt to a
model. `--safe-mode` keeps your plugins, hooks and MCP servers out of it, and fw16led never
handles your login token. Leave `claude` out of `--screens` to turn this off, for example
`--screens digital,cpu,ram,temp,gpu,binary,fan,net,bat`, or out of `screens` in the
[settings file](#settings). A running dash starts or stops the checks when the file changes.

`--` usually means that Claude Code is not installed or not on the `PATH` of the process running
dash, that it is not signed in with a subscription, or that the first check has not finished yet.
None of these prints a message. A limit you have not used shows `0`, not `--`. If the text of
`/usage` cannot be read, dash prints one message saying that its format may have changed: it is
meant for people, and using it this way was not found in Claude Code's documentation.

**Fallback (optional).** Claude Code passes the limits to its
[status line command](https://code.claude.com/docs/en/statusline).
`fw16led claude-statusline` reads that data, saves the limits in
`~/.local/state/fw16led/claude-limits.json` (or under `$XDG_STATE_HOME`) and prints a line such
as `5h 7% · week 41%` for Claude Code to show. It does not use the modules. Add this to
`~/.claude/settings.json` (use the full path to `fw16led` if it is not on your `PATH`):

```json
{
  "statusLine": {"type": "command", "command": "fw16led claude-statusline"}
}
```

To keep a status line you already have, point `statusLine` at a small script that passes the data
to both, and make it executable (`chmod +x`):

```sh
#!/bin/sh
input=$(cat)
printf '%s' "$input" | fw16led claude-statusline >/dev/null   # save the limits
printf '%s' "$input" | ~/.claude/my-statusline.sh             # your current status line command
```

The saved limits are only updated while a normal Claude Code chat is open. dash uses them when
`/usage` fails or cannot be read, if they are newer than its own last good reading: a later reset,
or more used before the same reset. Until a limit's
reset time, the last reading is shown however old it is; after it, `0` (or `--` if `/usage` is
failing and nothing is saved).

Shared options (after the effect name): `--fps`, `--brightness 0-255`,
`--swap` (flip left/right), `--port /dev/ttyACMx` (repeat for left then right).
Ctrl+C blanks the modules.

## Settings

Every setting can be kept in one JSON file instead of being given on each run. Copying that file
is the backup. `fw16led config init` writes a starter file and `fw16led config path` prints where
it is. The first of these that applies is used; files are never merged:

1. `--config FILE` (after the effect name)
2. `$XDG_CONFIG_HOME/fw16led/config.json`, if that variable is an absolute path
3. `~/.config/fw16led/config.json`

It is an error if the file named with `--config` does not exist; without the other two, the
built-in defaults apply. There are no named profiles: keep, say, a day and a night file and pick
one with `--config`. A systemd **user** service finds the same file as your shell. A **system**
service runs as root by default and needs `--config` with the full path.

```json
{
  "shared": {
    "swap": true,
    "brightness": 150
  },
  "effects": {
    "rain": { "density": 1.5 },
    "dash": {
      "brightness": 100,
      "screens": ["digital", "cpu", "ram", "bat"],
      "duration": 20,
      "titles": false,
      "12h": true
    }
  }
}
```

A setting given on the command line wins over the effect's section, which wins over `shared`,
which wins over the built-in default. So a `brightness` in `shared` also applies to effects whose
default differs. `--no-swap`, `--no-12h` and `--titles` turn a flag from the file back. `--port`
replaces the ports of the file.

The keys are the long option names without the dashes (`fw16led dash --help` lists an effect's).
Every key and section is optional:

| key | where | value | default |
|---|---|---|---|
| `fps` | `shared`, any effect | 1 to 240 | 30 |
| `brightness` | `shared`, any effect | whole number, 0 to 255 | 255 (`rain`, `christmas`), 120 (`life`, `dash`) |
| `swap` | `shared`, any effect | `true` / `false` | `false` |
| `port` | `shared`, any effect | list of devices, left then right | auto-detect |
| `density` | `rain` | 0 to 100 | 1 |
| `speed` | `rain` | 0 to 100 | 1 |
| `snow` | `christmas` | 0 to 100 | 1 |
| `speed` | `life` | generations per second, 0.1 to 100 | 10 |
| `density` | `life` | 0 to 1 | 0.3 |
| `pattern` | `life` | `"random"`, `"glider"`, `"rpent"`, `"acorn"`, `"lwss"`, `"pulsar"` | `"random"` |
| `linger` | `life` | seconds, 0 to 3600 | 2 |
| `screens` | `dash` | list of [screen names](#dash), at least one | all of them |
| `duration` | `dash` | seconds, 1 to 86400 | 15 |
| `transition` | `dash` | `"slide"`, `"fade"`, `"none"` | `"slide"` |
| `titles` | `dash` | `true` / `false` | `true` |
| `12h` | `dash` | `true` / `false` | `false` |
| `alert-temp` | `dash` | C, 0 to 150 (0 = off) | 0 |
| `alert-battery` | `dash` | whole number, 0 to 100 % (0 = off) | 10 |

The same ranges apply on the command line. The whole file is checked, including the sections of
other effects: a mistake (invalid JSON, a comment, an unknown or repeated key, a wrong value)
stops fw16led at startup with a message naming the file and the key. `fw16led off` uses `port`
from the `shared` section of a valid file, and ignores a broken one and auto-detects.
`claude-statusline` never reads the file.

`port` belongs to one machine: device paths such as `/dev/ttyACM0` can change after a reboot and
differ between machines, so leave it out unless auto-detection does not work.

### Changing the file while an effect runs

Every running effect notices within about a second that the file was changed or created, and
takes on the new settings. There is nothing to turn on.

- `dash` switches at the end of the current screen, or 20 seconds after noticing the change if
  that comes first, and comes in with its usual transition. The rotation continues after the
  current screen (or starts over if that screen was removed). During an alert the new settings
  apply behind it, and the alert screen stays unless they end the alert.
- `rain`, `christmas` and `life` fade out, restart and fade in. If only the brightness changed,
  it moves to the new level without a restart, so a running Game of Life is kept.
- `port` and `swap` take effect at the next start.
- A file with a mistake is reported once and ignored; the effect keeps running. Deleting the
  file keeps the current settings. Command line options keep overriding the file.

## Install

fw16led runs on Linux only (it talks to the modules over `/dev/ttyACM*` and
reads `/sys`). Releases are on the
[Releases page](https://github.com/kejhy93/fw16-led/releases).

**Standalone binary (Linux x86_64, no Python needed)**: put the latest
`fw16led` in `~/.local/bin`:

```sh
mkdir -p ~/.local/bin && curl -fsSL https://api.github.com/repos/kejhy93/fw16-led/releases/latest | grep -o 'https://[^"]*-linux-x86_64\.tar\.gz' | xargs curl -fsSL | tar -xz --strip-components=1 --wildcards -C ~/.local/bin '*/fw16led'
```

or, with the GitHub CLI:

```sh
mkdir -p ~/.local/bin && gh release download -R kejhy93/fw16-led -p '*-linux-x86_64.tar.gz' -O - | tar -xz --strip-components=1 --wildcards -C ~/.local/bin '*/fw16led'
```

**Nightly build**: the `nightly` pre-release is rebuilt from every commit to
`main`. It has the newest changes but may be broken:

```sh
mkdir -p ~/.local/bin && curl -fsSL https://github.com/kejhy93/fw16-led/releases/download/nightly/fw16led-nightly-linux-x86_64.tar.gz | tar -xz --strip-components=1 -C ~/.local/bin fw16led-nightly-linux-x86_64/fw16led
```

**With pipx (any Python >= 3.9)**:

```sh
pipx install git+https://github.com/kejhy93/fw16-led@vX.Y.Z   # a release tag, or the .whl from a release
```

**From a clone**: no install needed. Symlink `fw16led.sh` into your PATH (it runs
the package from the clone), e.g. `mkdir -p ~/.local/bin && ln -s "$PWD/fw16led.sh" ~/.local/bin/fw16led`,
or `pip install --user -e .`

Check with `fw16led --version`. Your user needs read/write access to the
serial devices; if you get "Permission denied", add yourself to the group that
owns `/dev/ttyACM*` (usually `dialout`, or `uucp` on Arch) and log in again.

### Verifying a download

Each release (nightly included) has a `SHA256SUMS` file and a build
provenance attestation for every asset, `SHA256SUMS` included. The binaries
are not code-signed, so check them like this, in the folder you downloaded
to:

```sh
gh attestation verify SHA256SUMS -R kejhy93/fw16-led
sha256sum -c SHA256SUMS --ignore-missing
gh attestation verify fw16led-vX.Y.Z-linux-x86_64.tar.gz -R kejhy93/fw16-led   # or fw16led-nightly-linux-x86_64.tar.gz
```

### Releasing

1. Bump `__version__` in `fw16led/__init__.py` and move the `[Unreleased]`
   notes in `CHANGELOG.md` to a new `## [x.y.z] - YYYY-MM-DD` section.
2. Commit to `main`, then `git tag vx.y.z && git push origin vx.y.z`. The
   tag must match `__version__` or the build fails. For a pre-release tag
   only the part before the `-` must match (`v1.2.3-rc.1` with
   `__version__ = "1.2.3"`).
3. The Release workflow builds the binary tarball, wheel and sdist, and
   creates a draft release with them, `SHA256SUMS` and provenance
   attestations. Its notes are the version's `CHANGELOG.md` section followed
   by GitHub's generated notes since the previous stable release, grouped by
   PR label (see `.github/release.yml`). Review it on GitHub and publish.
   Tags like `vx.y.z-rc.1` become pre-releases, and their generated notes
   start at the previous release of any kind. If the run fails, re-run it:
   it completes the existing draft, and never changes a published release.
   Never move or reuse a tag; fix a bad release with a new patch version.

Every push to `main` also updates the `nightly` pre-release with just the
binary tarball and `SHA256SUMS`: the workflow uploads the new files, removes
stale ones, and then moves the `nightly` tag to the new commit. That tag is
the only one that ever moves. A newer push cancels an older build but never a
nightly that is already publishing. Nightly is never marked "Latest", so the
install commands above keep getting the newest `vX.Y.Z` release.

GitHub refuses to let the workflow move a tag across commits that change
`.github/workflows/*`. If that happens, the nightly job fails with an error,
the new binary is still published, but the `nightly` tag stays on the old
commit until it is moved by hand:
`git fetch origin && git push -f origin origin/main:refs/tags/nightly`.

"Run workflow" on the Actions tab builds the same assets as a workflow
artifact (kept for 7 days), without creating a release.

## Layout

- `fw16led/panels.py`: device discovery, serial protocol, gamma, multi-panel `Display`
- `fw16led/effects/`: one module per effect, registered in `effects/__init__.py`.
  `dash/` is a package: `sensors.py` (/proc and /sys readings), `screens.py`,
  `draw.py` (canvas helpers) and the scheduler in `__init__.py`
- `fw16led/settings.py`: the settings file (location, checks, precedence, `config init`)
- `fw16led/options.py`: value checks shared by the command line and the settings file
- `fw16led/run.py`: frame loop and reload
- `fw16led/claude.py`: Claude limit readers (`/usage`, the status line file) and `claude-statusline`
- `fw16led/font.py`: the 3x5 pixel font shared by the effects
- `fw16led/__main__.py`: CLI and startup
- `archive/`: the original standalone scripts
- `packaging/` and `.github/workflows/release.yml`: release builds (PyInstaller binary, wheel, sdist)
- `.github/release.yml`: categories for the generated release notes
- `CHANGELOG.md`: release history, copied into each release's notes
- `LICENSE`: MIT license, shipped in the binary tarball

## Adding an effect

Create `fw16led/effects/<name>.py` (or a package `fw16led/effects/<name>/`, as
`dash` is) with a class that has `name`, `help`, `defaults` (e.g.
`{"fps": 30, "brightness": 255}`), a classmethod `add_args(parser)`,
`__init__(width, height, args)`, `update(dt)` and `render(t)`. `render` returns `canvas[x][y]` floats in 0..1, before gamma.
Then add it to `EFFECTS` in `effects/__init__.py`.

Each option is also a setting. Give a number a `type=Number(...)` from `fw16led/options.py`,
use `choices` or `argparse.BooleanOptionalAction` where they fit, and list the key under
[Settings](#settings). See `effects/__init__.py` for how an effect takes part in a reload.

## Protocol notes

- The firmware parses one command per USB packet, so each command needs its own `write()`.
- Frames use greyscale columns: `32 AC 07 <col> <34 bytes>` ×9, then `32 AC 08 00` to commit.
- Wake the modules with `32 AC 03 00` first. They may be asleep.
- Sorting the modules by USB path puts the right one first on this laptop, so `find_panels()` reverses that order.

## License

MIT. See [LICENSE](LICENSE).
