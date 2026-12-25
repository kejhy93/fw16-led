"""Effect registry.

An effect is a class with:
    name, help         -- CLI subcommand name and one-line description
    defaults           -- dict of overrides for shared options (fps, brightness)
    add_args(parser)   -- classmethod adding effect-specific options
    __init__(width, height, args)
    update(dt)         -- advance the simulation by dt seconds
    render(t)          -- return canvas[x][y] of floats in 0..1

Options get a `type` from fw16led/options.py (or an argparse `choices` or flag
action), so that the command line and the settings file check them alike.

When the settings file changes, the main loop (fw16led/run.py) fades the effect
out, constructs it again with the new options and fades it in. An effect that
picks its own moment instead has:
    reload(args, due, applied)
                       -- switch to the options `args` at a fitting moment, at the
                          latest once due() is true, and call applied() then.
                          reload(None) drops a switch that is still waiting.
"""
from .christmas import Christmas
from .dash import Dash
from .life import Life
from .rain import MatrixRain

EFFECTS = {cls.name: cls for cls in (MatrixRain, Christmas, Life, Dash)}
