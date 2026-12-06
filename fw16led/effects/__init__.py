"""Effect registry.

An effect is a class with:
    name, help         -- CLI subcommand name and one-line description
    defaults           -- dict of overrides for shared options (fps, brightness)
    add_args(parser)   -- classmethod adding effect-specific options
    __init__(width, height, args)
    update(dt)         -- advance the simulation by dt seconds
    render(t)          -- return canvas[x][y] of floats in 0..1
"""
from .christmas import Christmas
from .dash import Dash
from .life import Life
from .rain import MatrixRain

EFFECTS = {cls.name: cls for cls in (MatrixRain, Christmas, Life, Dash)}
