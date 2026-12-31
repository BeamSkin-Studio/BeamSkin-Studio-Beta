from __future__ import annotations

EXAMPLES = (
    ("Duotone (JSON, an adjustment)", "duotone.json", """{
  "api": 1,
  "name": "Duotone",
  "author": "",
  "version": "1.0",
  "about": "Dark and light parts get a color each.",
  "adjustment": true,
  "settings": [
    {"id": "dark", "name": "Dark parts", "type": "color", "default": "#101d42"},
    {"id": "light", "name": "Light parts", "type": "color", "default": "#ffd60a"},
    {"id": "amount", "name": "Amount", "type": "int", "min": 0, "max": 100, "default": 100, "unit": "%"}
  ],
  "steps": [
    {
      "pixel": {
        "let": {"t": "luma(r, g, b)"},
        "r": "mix(dark.r, light.r, t)",
        "g": "mix(dark.g, light.g, t)",
        "b": "mix(dark.b, light.b, t)"
      },
      "opacity": "=amount / 100"
    }
  ]
}
"""),
    ("Racing stripes (JSON, draws a pattern)", "racing_stripes.json", """{
  "api": 1,
  "name": "Racing stripes",
  "author": "",
  "version": "1.0",
  "about": "Stripes in the first color, over what is there.",
  "menu": "Patterns",
  "settings": [
    {"id": "size", "name": "Width", "type": "int", "min": 4, "max": 2000, "default": 160, "unit": "px", "fine": true},
    {"id": "gap", "name": "Gap", "type": "int", "min": 0, "max": 2000, "default": 160, "unit": "px", "fine": true},
    {"id": "tilt", "name": "Angle", "type": "angle", "default": 30},
    {"id": "soft", "name": "Soft edge", "type": "int", "min": 1, "max": 200, "default": 1, "unit": "px"},
    {"id": "ink", "name": "Color", "type": "color", "default": "first"}
  ],
  "steps": [
    {
      "pixel": {
        "let": {
          "way": "(x - cx) * cos(radians(tilt)) - (y - cy) * sin(radians(tilt))",
          "at": "abs(mod(way, size + gap) - (size + gap) / 2)",
          "t": "clamp((size / 2 - at) / soft + 0.5)",
          "alpha": "t + a * (1 - t)"
        },
        "r": "(ink.r * t + r * a * (1 - t)) / max(alpha, 0.001)",
        "g": "(ink.g * t + g * a * (1 - t)) / max(alpha, 0.001)",
        "b": "(ink.b * t + b * a * (1 - t)) / max(alpha, 0.001)",
        "a": "alpha"
      }
    }
  ]
}
"""),
    ("Ripple (JSON, moves pixels)", "ripple.json", """{
  "api": 1,
  "name": "Ripple",
  "author": "",
  "version": "1.0",
  "about": "Waves over the picture.",
  "menu": "Distort",
  "settings": [
    {"id": "length", "name": "Wave length", "type": "int", "min": 4, "max": 2000, "default": 200, "unit": "px", "fine": true},
    {"id": "strength", "name": "Strength", "type": "int", "min": 0, "max": 500, "default": 30, "unit": "px", "fine": true}
  ],
  "steps": [
    {
      "move": {
        "x": "x + sin(y / length * 2 * pi) * strength",
        "y": "y + sin(x / length * 2 * pi) * strength",
        "edge": "mirror"
      }
    }
  ]
}
"""),
    ("Halftone (Python)", "halftone.py", '''"""Dots that are larger where the picture is darker."""
import numpy as np
import skinmaker as sm

PLUGIN = {
    "api": 1,
    "name": "Halftone",
    "author": "",
    "version": "1.0",
    "about": "Dots that are larger where the picture is darker.",
    "menu": "Stylize",
    "settings": [
        {"id": "size", "name": "Dot size", "type": "int", "min": 4, "max": 400, "default": 32, "unit": "px", "fine": True},
        {"id": "turn", "name": "Angle", "type": "angle", "default": 45},
        {"id": "ink", "name": "Dots", "type": "color", "default": "first"},
        {"id": "paper", "name": "Background", "type": "color", "default": "second"},
    ],
}


def render(src, ctx):
    s = ctx.settings
    # the middle of the dot every pixel belongs to
    x, y = sm.rotate(ctx.x, ctx.y, s.turn)
    mx, my = (np.floor(x / s.size) + 0.5) * s.size, (np.floor(y / s.size) + 0.5) * s.size
    # how dark the picture is there
    dark = 1 - sm.luma(ctx.sample(*sm.rotate(mx, my, -s.turn)))
    radius = np.sqrt(dark) * s.size * 0.71
    edge = max(1.0, 1 / ctx.scale)                      # one pixel of what is shown
    dot = sm.clamp((radius - np.hypot(x - mx, y - my)) / edge + 0.5)
    out = np.empty_like(src)
    out[..., :3] = sm.mix(s.paper[:3], s.ink[:3], dot[..., None])
    out[..., 3] = src[..., 3]
    return out
'''),
    ("Carbon fiber (Python, draws a pattern)", "carbon_fiber.py", '''"""A woven pattern."""
import numpy as np
import skinmaker as sm

PLUGIN = {
    "api": 1,
    "name": "Carbon fiber",
    "author": "",
    "version": "1.0",
    "about": "A woven pattern for hoods, roofs and spoilers. Select where it should be first.",
    "menu": "Patterns",
    "settings": [
        {"id": "size", "name": "Thread width", "type": "int", "min": 4, "max": 200, "default": 24, "unit": "px", "fine": True},
        {"id": "color", "name": "Color", "type": "color", "default": "#26282b"},
        {"id": "shine", "name": "Shine", "type": "int", "min": 0, "max": 100, "default": 55, "unit": "%"},
        {"id": "strands", "name": "Strands", "type": "int", "min": 0, "max": 100, "default": 30, "unit": "%"},
    ],
}


def render(src, ctx):
    s = ctx.settings
    column, row = np.floor(ctx.x / s.size), np.floor(ctx.y / s.size)
    fx, fy = ctx.x / s.size - column, ctx.y / s.size - row
    upright = (column + row) % 4 < 2                    # two over, two under
    along, across = np.where(upright, fy, fx), np.where(upright, fx, fy)
    light = 0.55 + 0.45 * np.sin(np.pi * (0.15 + 0.7 * across))
    light *= np.where(upright, 1.0, 0.62)
    light += s.shine / 100 * 0.5 * np.exp(-((along - 0.5) * 3.2) ** 2) * np.where(upright, 1.0, 0.35)
    if s.size * ctx.scale > 6:                          # (too fine to be seen in a small preview)
        light *= 1 - s.strands / 100 * 0.35 * (np.sin(across * 2 * np.pi * 5) * 0.5 + 0.5)
    out = np.ones_like(src)
    out[..., :3] = np.array(s.color[:3]) * light[..., None] * 1.5
    return sm.clamp(out)
'''),
    ("Dirt (Python, uses noise)", "dirt.py", '''"""Dust and mud, more of it towards the bottom of the selection."""
import numpy as np
import skinmaker as sm

PLUGIN = {
    "api": 1,
    "name": "Dirt",
    "author": "",
    "version": "1.0",
    "about": "Dust and mud over the picture.",
    "menu": "Photo",
    "settings": [
        {"id": "amount", "name": "Amount", "type": "int", "min": 0, "max": 100, "default": 45, "unit": "%"},
        {"id": "size", "name": "Size", "type": "int", "min": 10, "max": 2000, "default": 400, "unit": "px", "fine": True},
        {"id": "color", "name": "Color", "type": "color", "default": "#6b5a43"},
        {"id": "seed", "name": "Pattern", "type": "seed", "default": 7},
    ],
}


def render(src, ctx):
    s = ctx.settings
    clouds = sm.noise(ctx.x, ctx.y, s.size, s.seed, octaves=6)
    grain = sm.random(ctx.x, ctx.y, s.seed) if ctx.scale == 1 else 0.5
    level = 1 - s.amount / 100
    cover = sm.smoothstep(level - 0.15, level + 0.25, clouds) * (0.75 + 0.25 * grain)
    out = src.copy()
    out[..., :3] = sm.mix(src[..., :3], np.array(s.color[:3]), cover[..., None] * 0.9)
    return out
'''),
)

GUIDE = """# Plugins for the Live Skin Maker

Every file here is an entry in the menus: `name.json`, `name.py`, or a folder with a `plugin.json`.
A change is noticed as soon as you go back to the Skin Maker. "New plugin" there makes a file from an example.

JSON plugins can only calculate, so they work right away. A Python plugin is a program that can do anything on
your computer: the Skin Maker asks before it starts one, and again after the file was changed.


## What a plugin says about itself

    "api": 1                          the version of this system
    "name": "Halftone"                in the menu. A text can also be one for each language: {"en": "...", "es": "..."}
    "author", "version", "about"      shown in the dialog
    "menu": "Stylize"                 the submenu it goes to
    "adjustment": true                puts it with the adjustments instead of the effects
    "settings": [ ... ]               what the user can set, in this order

In JSON this is the file itself. In Python it is `PLUGIN = {...}`, and the function `render(src, ctx)`.


## Settings

    {"id": "size", "name": "Size", "type": "int", "min": 1, "max": 100, "default": 20, "unit": "px"}

    int, float      a slider. "fine": true makes it finer at the small end
    bool            a check box
    choice          "choices": ["Soft", "Hard"] gives 0 or 1; [["s", "Soft"], ["h", "Hard"]] gives "s" or "h"
    color           "default": "#ff6600", "first" or "second" (the two colors of the user)
    angle           -180 to 180 degrees
    point           a place, "default": [0, 0] is the middle, [-1, -1] the top left of what is selected
    seed            a number for random patterns, with a button for a new one
    text            a line of text (Python only)

    "help": "..."                     a tooltip
    "when": {"kind": ["h"]}           only shown while another setting has one of these values

A setting's id cannot be one of the names that formulas have already (r, g, b, a, x, y, u, v, width, height ...).


## JSON: steps

They are done one after the other. Each has one of these, and optionally "opacity" (0 to 1) and "blend" (the name of
a blend mode: "multiply", "screen", "overlay" ...). Values can be numbers or formulas like "=radius * 2".

    {"filter": "blur", "radius": "=size"}           a filter of the app with its settings
    {"pixel": {"r": "...", "g": "...", "b": "...", "a": "..."}}     a formula for each channel
    {"pixel": {"rgb": "1 - c"}}                     the same formula for red, green and blue; c is the channel
    {"pixel": {"let": {"t": "luma(r, g, b)"}, "r": "t"}}            helpers, worked out first
    {"move": {"x": "x + 10", "y": "y", "edge": "clamp"}}            where each pixel takes its color from
    {"kernel": [[0, -1, 0], [-1, 5, -1], [0, -1, 0]], "divide": 1, "add": 0}

Names in formulas: r g b a (0 to 1), x y (pixels), u v (0 to 1 over the picture), width height, left top right bottom and
cx cy (what is selected and its middle), your settings (color.r, color.g, color.b, color.a, point.x, point.y),
first.r ... second.b, pi, e.

Functions: sin cos tan asin acos atan atan2 radians degrees sqrt pow exp log abs sign floor ceil round fract mod min max hypot
clamp(x, low, high) mix(a, b, t) step(edge, x) smoothstep(low, high, x) where(condition, a, b)
luma(r, g, b) hue(r, g, b) saturation(r, g, b) value(r, g, b) random(x, y, seed) noise(x, y, size, seed, octaves)

Also: + - * / // % **, < <= > >= == !=, and, or, not, a if condition else b.

The filters of the app and their settings:

%FILTERS%


## Python

    import numpy as np
    import skinmaker as sm

    PLUGIN = {"api": 1, "name": "Negative", "settings": []}

    def render(src, ctx):
        out = src.copy()
        out[..., :3] = 1 - src[..., :3]
        return out

`src` is a numpy array (height, width, 4): red, green, blue, alpha from 0 to 1. Return one of the same size ((height, width, 3)
keeps the alpha). The picture is worked out in pieces, on several threads and, while the dialog is open, in the size that is
shown. So use `ctx.x` and `ctx.y`, not the size of `src`, and keep nothing between two calls.

    ctx.settings.size       the settings. Colors are (r, g, b, a) from 0 to 1
    ctx.x, ctx.y            which column and row of the full picture each pixel is in (arrays)
    ctx.u, ctx.v            the same from 0 to 1
    ctx.width, ctx.height   the size of the full picture
    ctx.scale               1 in full size, 0.25 while the preview is four times smaller. Radii: size * ctx.scale
    ctx.selection           left, top, right, bottom of what is selected; ctx.center: its middle
    ctx.spot(point)         where a "point" setting is, in pixels
    ctx.first, ctx.second   the two colors of the user
    ctx.sample(x, y, edge="clamp", smooth=True)     the colors at other places of the picture
    ctx.overview(size=512)  the whole picture made small, for what depends on all of it
    ctx.prepared            what your function prepare(ctx) returned; it is called once for each choice of settings

More entries of PLUGIN:

    "reach": 10             so many pixels around are needed too (sm.blur needs about 3 times its radius). Can be a
                            formula with the settings: "size * 3". `src` is larger then; return the same larger size
    "whole": True           render gets the whole picture at once (up to 8192 x 8192 pixels, slower)
    "format": "uint8"       src has numbers from 0 to 255

In skinmaker: blur(picture, radius), median(picture, radius), kernel(picture, weights), noise(x, y, size, seed, octaves),
random(x, y, seed), luma(picture), to_hsv, from_hsv, mix(a, b, t), clamp, step, smoothstep, rotate(x, y, degrees, middle),
over(above, below), blend(below, above, mode, opacity), PluginError("a message for the user").

numpy and PIL can be imported, and the usual small modules of Python (math, random, colorsys, itertools ...).


## Paint.NET and Photoshop

Plugins for Paint.NET (.dll) and Photoshop filters (.8bf) run here as they are, without these programs, on Windows: Plugins >
Add plugins and presets. The source of a CodeLab script (.cs) can be turned into a Python plugin in the same place. The result
is a normal .py file that you can read and change.
What works: loops that store every pixel in dst[x,y], everything that is calculated with numbers, colors and arrays,
src[x,y] of any pixel, functions of your own, blend modes, random numbers, a Gaussian blur in PreRender.
What does not: text and drawing with Graphics, pointers, files, changing pixels next to x and y, and variables that
take a value along from one pixel to the next. You are told the line that is in the way.
"""


def guide(filters: dict) -> str:
    lines = []
    for f in filters.values():
        if f.id.startswith("plugin."):
            continue
        parts = []
        for p in f.params:
            if p.kind in ("int", "float", "angle"):
                parts.append(f"{p.key} ({p.low:g} to {p.high:g})")
            elif p.kind == "choice":
                parts.append(f"{p.key} ({', '.join(str(c[0]) for c in p.choices)})")
            elif p.kind != "curve":
                parts.append(f"{p.key} ({p.kind})")
        lines.append(f"    {f.id:22} {', '.join(parts)}".rstrip())
    return GUIDE.replace("%FILTERS%", "\n".join(lines))
