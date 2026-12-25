# fw16led

Effects for the Framework 16 LED Matrix modules. Linux only, Python >= 3.9.

## Where to look

- `GLOSSARY.md`: project terms and the words to avoid. Use them in code, docs and commits.
- `README.md` (long, grep for the heading): `## Layout`, `## Adding an effect`,
  `## Protocol notes`, `### Releasing`, and `### dash` for screens and options.
- `fw16led/effects/__init__.py`: the interface every effect implements, and the registry.

## Rules

- Runtime code uses the standard library only; `dependencies` stays empty.
- Effects never touch the hardware: `render(t)` returns `canvas[x][y]` floats in
  0..1, and `Display` in `panels.py` applies gamma and sends it.
- Advance animations by `dt` in `update(dt)`, not by counting frames.
- Send each firmware command in its own `write()`; batched commands are silently dropped.
- Sensor readings can be missing: `Sensors` values are then `None` or empty, and
  screens must still render.
- dash must never wake a suspended discrete GPU. Only screens with `wants_dgpu`
  cause it to be read, and only while it is awake.
- When CLI options or dash screens change, update `README.md` and the docstring in
  `fw16led/__main__.py`. Record user-visible changes under `[Unreleased]` in `CHANGELOG.md`.

## Checking a change

There are no automated tests or linter. Without the hardware, render every effect
on one and two panels:

```sh
python3 - <<'PY'
from fw16led.__main__ import build_parser
from fw16led.effects import EFFECTS

for name, cls in EFFECTS.items():
    for width in (9, 18):
        effect = cls(width, 34, build_parser().parse_args([name]))
        for i in range(300):
            effect.update(0.1)
            canvas = effect.render(i * 0.1)
            assert len(canvas) == width and all(len(col) == 34 for col in canvas)
        print("ok", name, width)
PY
```

This only catches crashes and wrong canvas sizes. To see an effect on the panels,
run `./fw16led.sh <effect>`; it takes over the real modules until Ctrl+C, then
blanks them.

## Releases

- Every push to `main` publishes a nightly build. Pushing a `v*` tag creates a draft release.
- The version lives only in `fw16led/__init__.py`. Follow `### Releasing` in `README.md`.
- Never move or reuse a version tag.
