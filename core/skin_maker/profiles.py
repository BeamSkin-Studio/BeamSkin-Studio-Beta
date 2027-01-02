from __future__ import annotations

from dataclasses import dataclass, field

_COMMON = {
    "new": ["Ctrl+N"], "open": ["Ctrl+O"], "save": ["Ctrl+S"], "save_as": ["Ctrl+Shift+S"],
    "print": ["Ctrl+P"], "close": ["Ctrl+W"], "undo": ["Ctrl+Z"], "cut": ["Ctrl+X"], "copy": ["Ctrl+C"], "paste": ["Ctrl+V"],
    "copy_merged": ["Ctrl+Shift+C"], "select_all": ["Ctrl+A"], "erase_selected": ["Del"], "swap_colors": ["X"],
    "size_down": ["["], "size_up": ["]"], "zoom_in": ["Ctrl++", "Ctrl+="], "zoom_out": ["Ctrl+-"],
    "next_document": ["Ctrl+Tab"], "previous_document": ["Ctrl+Shift+Tab"],
    "to_project": ["F9"], "toggle_template": ["F10"], "toggle_3d": ["F11"], "locate": ["F12"],
}


@dataclass(frozen=True)
class Mouse:
    zoom: str = "ctrl"
    sideways: str = "shift"
    pick: str = "ctrl"
    source: str = "ctrl"
    add: str = "shift"
    subtract: str = "ctrl"
    intersect: str = "ctrl+shift"
    invert: str = ""
    pan_key: str = "Space"
    right_button: str = "second"
    move_key: str = ""
    keep_ratio: bool = True
    far_nudge: int = 10
    numbers: bool = False
    copy: str = ""
    drag_outline: bool = False
    free_select: bool = False


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    tools: dict
    actions: dict
    mouse: Mouse
    menus: tuple
    toolbox: tuple
    columns: int
    options: str
    names: dict = field(default_factory=dict)
    tool_names: dict = field(default_factory=dict)
    docks: dict = field(default_factory=dict)
    widths: dict = field(default_factory=dict)
    floating: tuple = ()
    commands: tuple = ()
    gear: tuple = ()
    windows: bool = False
    colors: dict = field(default_factory=dict)
    pointers: bool = False
    thumbnails: bool = False
    backdrop: str = ""
    color_box: bool = False
    pixel_grid: bool = False
    layer_head: bool = True
    layer_buttons: tuple = ("layer_style", "mask_add", "*adjustment_layers", "layer_group", "layer_new", "layer_duplicate", "layer_merge",
                            "layer_up", "layer_down", "layer_delete")
    shift_cycles: bool = False
    strip: bool = False
    live_fill: bool = False
    presets: dict = field(default_factory=dict)
    paste_into: bool = False
    look: str = ""
    panels: tuple = ()
    adjust_panel: bool = False
    rulers: bool = False
    layout: int = 0
    open_steps: bool = False

    def keys(self, action: str) -> list:
        return list(self.actions.get(action, _COMMON.get(action, [])))

    def tool_key(self, tool: str) -> str:
        return next((key for key, tools in self.tools.items() if tool in tools), "")

    def tool_group(self, tool: str) -> tuple:
        for part in self.toolbox:
            for entry in part:
                if tool == entry or isinstance(entry, tuple) and tool in entry:
                    return entry if isinstance(entry, tuple) else (entry,)
        return (tool,)


_PROJECT = ("to_project", "to_other_skin")
_SMART = ("Smart object", "smart_new", "smart_copy", None, "smart_edit", "smart_export", "smart_replace", None, "smart_layers")
_TEMPLATE = ("toggle_template", "template_top", "stop_at_edges", "template_own", None, "toggle_3d", "locate")
_PLUGINS = ("Plugins", "plugins", "plugins_add", None, ("Edit the layer in", "edit_photoshop", "edit_gimp", "edit_paintnet"), None, "plugins_new",
            "plugins_folder", "plugins_guide", "plugins_reload")

_MODES = {"N": "normal", "I": "dissolve", "K": "darken", "M": "multiply", "B": "color_burn", "A": "linear_burn", "G": "lighten",
          "S": "screen", "D": "color_dodge", "W": "add", "O": "overlay", "F": "soft_light", "H": "hard_light", "V": "vivid_light",
          "J": "linear_light", "Z": "pin_light", "L": "hard_mix", "E": "difference", "X": "exclusion", "U": "hue", "T": "saturation",
          "C": "color", "Y": "luminosity"}

PHOTOSHOP = Profile(
    "photoshop", "Photoshop",
    tools={"V": ("move",), "M": ("select_rect", "select_ellipse"), "L": ("lasso", "polygon", "magnetic_lasso"),
           "W": ("quick_select", "wand"), "C": ("crop",), "I": ("picker", "measure"), "B": ("brush", "pencil", "recolor"),
           "S": ("clone", "pattern_stamp"), "Y": ("history_brush",), "J": ("spot_heal", "heal"), "E": ("eraser", "magic_eraser"),
           "G": ("gradient", "bucket"), "R": ("blur_brush", "sharpen_brush", "smudge"), "O": ("dodge", "burn", "sponge"),
           "P": ("pen",), "A": ("path_select", "direct_select"), "T": ("text",),
           "U": ("shape_rect", "shape_ellipse", "shape_triangle", "shape_polygon", "shape_line", "shape_custom"), "H": ("pan",), "Z": ("zoom",)},
    actions={
        "redo": ["Ctrl+Shift+Z"], "step_back": ["Ctrl+Alt+Z"], "import": ["Ctrl+Shift+O"],
        "save_as": ["Ctrl+Shift+S", "Ctrl+Alt+S"], "export": ["Ctrl+Alt+Shift+W", "Ctrl+Alt+Shift+S"], "paste_in_place": ["Ctrl+Shift+V"], "paste_into": ["Ctrl+Alt+Shift+V"],
        "fill": ["Shift+F5", "Shift+Backspace"], "fill_first": ["Alt+Backspace"], "fill_second": ["Ctrl+Backspace"],
        "fill_first_kept": ["Alt+Shift+Backspace"], "fill_second_kept": ["Ctrl+Shift+Backspace"],
        "layer_new": ["Ctrl+Shift+N", "Ctrl+Alt+Shift+N"], "layer_via_copy": ["Ctrl+J"], "layer_via_cut": ["Ctrl+Shift+J"],
        "layer_merge": ["Ctrl+E"], "merge_visible": ["Ctrl+Shift+E"], "stamp_visible": ["Ctrl+Alt+Shift+E"],
        "layer_group": ["Ctrl+G"], "layer_ungroup": ["Ctrl+Shift+G"], "layer_clip": ["Ctrl+Alt+G"],
        "layer_up": ["Ctrl+]"], "layer_down": ["Ctrl+["], "layer_top": ["Ctrl+Shift+]"], "layer_bottom": ["Ctrl+Shift+["],
        "go_up": ["Alt+]"], "go_down": ["Alt+["], "go_top": ["Alt+."], "go_bottom": ["Alt+,"],
        "layer_hide": ["Ctrl+,"], "layer_lock": ["Ctrl+/"], "layer_lock_alpha": ["/"],
        "transform": ["Ctrl+T"], "transform_again": ["Ctrl+Shift+T"], "transform_again_copy": ["Ctrl+Alt+Shift+T"],
        "layers_all": ["Ctrl+Alt+A"], "mode_next": ["Shift++", "Shift+="], "mode_previous": ["Shift+-"],
        **{f"mode:{mode}": [f"Alt+Shift+{letter}"] for letter, mode in _MODES.items()},
        "brush_next": ["."], "brush_previous": [","], "brush_first": ["Shift+,"], "brush_last": ["Shift+."],
        "deselect": ["Ctrl+D"], "reselect": ["Ctrl+Shift+D"], "select_invert": ["Ctrl+Shift+I", "Shift+F7"],
        "feather": ["Shift+F6"], "quick_mask": ["Q"],
        "default_colors": ["D"], "hardness_down": ["Shift+["], "hardness_up": ["Shift+]"],
        "levels": ["Ctrl+L"], "curves": ["Ctrl+M"], "hue_saturation": ["Ctrl+U"], "color_balance": ["Ctrl+B"],
        "black_white": ["Ctrl+Alt+Shift+B"], "invert": ["Ctrl+I"], "greyscale": ["Ctrl+Shift+U"],
        "auto_level": ["Ctrl+Shift+L"], "auto_contrast": ["Ctrl+Alt+Shift+L"], "auto_color": ["Ctrl+Shift+B"],
        "repeat_filter": ["Ctrl+Alt+F"], "image_size": ["Ctrl+Alt+I"], "canvas_size": ["Ctrl+Alt+C"],
        "zoom_fit": ["Ctrl+0"], "zoom_full": ["Ctrl+1", "Ctrl+Alt+0"], "mask_over": ["\\"],
        "rulers": ["Ctrl+R"], "grid": ["Ctrl+'"], "guides": ["Ctrl+;"],
        "snap": ["Ctrl+Shift+;"], "extras": ["Ctrl+H"], "hide_panels": ["Tab"], "hide_docks": ["Shift+Tab"], "screen_next": ["F"], "panel_brush_settings": ["F5"], "panel_color": ["F6"], "panel_layers": ["F7"],
        "channel_all": ["Ctrl+2"], "channel_red": ["Ctrl+3"], "channel_green": ["Ctrl+4"], "channel_blue": ["Ctrl+5"],
        "keys": ["Ctrl+Alt+Shift+K"],
    },
    mouse=Mouse(zoom="alt", sideways="ctrl", pick="alt", source="alt", add="shift", subtract="alt",
                intersect="alt+shift", right_button="menu", move_key="ctrl", numbers=True,
                copy="alt", drag_outline=True),
    menus=(
        ("File", "new", "open", "*recent", None, "close", "save", "save_as", None, "export", "import", None, *_PROJECT, None, "print"),
        ("Edit", "undo", "redo", "step_back", None, "cut", "copy", "copy_merged", "paste",
         ("Paste special", "paste_in_place", "paste_into"), "erase_selected", None, "fill", "stroke", None, "brush_new", "pattern_new", "shape_new", None, "transform",
         ("Transform", "transform_again", "transform_again_copy", None, "transform_skew", "transform_distort", "transform_perspective", None, "turn_half",
          "turn_right", "turn_left", None, "flip_h", "flip_v"), None, "swap_colors", "default_colors"),
        ("Image", ("Mode", "bits_8", "bits_16"), None, ("Adjustments", "brightness_contrast", "levels", "curves", "exposure", None, "vibrance", "hue_saturation",
                   "color_balance", "black_white", "photo_filter", "channel_mixer", "color_lookup", None, "invert", "posterize", "threshold",
                   "gradient_map", "selective_color", None, "shadows_highlights", None, "greyscale", "equalize", "*adjustments"),
         None, "auto_level", "auto_contrast", "auto_color", None, "image_size", "canvas_size",
         ("Image rotation", "image_half", "image_right", "image_left", None, "image_flip_h", "image_flip_v"), "crop", "trim", None,
         "colorable"),
        ("Layer", ("New", "layer_new", "layer_group", None, "layer_via_copy", "layer_via_cut"), "layer_duplicate", "layer_delete", None,
         "layer_rename", "layer_style", ("New adjustment layer", "*adjustment_layers"), None, _SMART, None,
         ("Layer mask", "mask_show", "mask_hide", None, "mask_selection", "mask_unselected", None, "mask_delete", "mask_apply", None,
          "mask_off", "mask_to_selection"), "layer_clip", None, "layer_rasterize", None, "layer_ungroup", "layer_hide", None,
         ("Arrange", "layer_top", "layer_up", "layer_down", "layer_bottom"),
         ("Align", "align_top", "align_middle", "align_bottom", None, "align_left", "align_center", "align_right"),
         ("Distribute", "spread_down", "spread_across"), "layer_lock", "layer_lock_alpha", None, "layer_merge",
         "merge_visible", "stamp_visible", "flatten"),
        ("Select", "select_all", "deselect", "reselect", "select_invert", None, "layers_all", None, "color_range", None,
         ("Modify", "border", "smooth", "expand", "contract", "feather"), "grow", "similar", None, "transform_selection", "quick_mask",
         None, "select_layer", None, "selection_load", "selection_save"),
        ("Filter", "repeat_filter", "reshow_filter", None,
         ("Blur", "average", "box_blur", "blur", "unfocus", "motion_blur", "radial_blur", "zoom_blur", "surface_blur", "bokeh"),
         ("Distort", "polar", "ripple", "bulge", "twist", "wave", "polar_inversion", "tile_reflection", "dents", "frosted_glass"),
         ("Noise", "add_noise", "median", "reduce_noise"),
         ("Pixelate", "halftone", "crystalize", "fragment", "pixelate", "pointillize"),
         ("Render", "clouds", "turbulence", "checkerboard", "stripes", "grid_lines", "julia", "mandelbrot"),
         ("Sharpen", "sharpen", "sharpen_simple"),
         ("Stylize", "edge_detect", "emboss", "oil_painting", "outline", "relief", "ink_sketch", "pencil_sketch", "wind", "solarize"),
         ("Other", "high_pass", "morphology", "offset", "color_to_alpha", "invert_alpha"), "*effects"),
        ("View", "zoom_in", "zoom_out", "zoom_fit", "zoom_selection", "zoom_full", None,
         ("Screen mode", "screen_0", "screen_1", "screen_2"), None, "extras", "rulers", "grid", "guides", "snap",
         "guides_clear", "grid_size", "mask_over", None, *_TEMPLATE),
        _PLUGINS,
        ("Window", ("Workspace", "*workspaces", None, "panels_reset"), None, "*panels", None, "hide_panels"),
        ("Help", "keys", "plugins_guide"),
    ),
    names={
        "bits_8": "8 Bits/Channel", "bits_16": "16 Bits/Channel", "import": "Place embedded...", "export": "Export as...", "erase_selected": "Clear", "transform": "Free transform",
        "step_back": "Toggle last state", "select_all": "All", "select_invert": "Inverse", "layer_group": "Group layers",
        "layer_ungroup": "Ungroup layers", "flatten": "Flatten image", "invert": "Invert", "greyscale": "Desaturate",
        "black_white": "Black and white...", "auto_level": "Auto tone", "blur": "Gaussian blur...", "unfocus": "Lens blur...",
        "sharpen": "Unsharp mask...", "sharpen_simple": "Sharpen...", "pixelate": "Mosaic...", "twist": "Twirl...", "bulge": "Spherize...",
        "crystalize": "Crystallize...", "edge_detect": "Find edges...", "oil_painting": "Oil paint...", "halftone": "Color halftone...",
        "zoom_fit": "Fit on screen", "zoom_full": "100%", "repeat_filter": "Last filter", "crop": "Crop", "image_half": "180°",
        "image_right": "90° clockwise", "image_left": "90° counterclockwise", "image_flip_h": "Flip canvas horizontally",
        "image_flip_v": "Flip canvas vertically", "layer_top": "Bring to front", "layer_up": "Bring forward",
        "layer_down": "Send backward", "layer_bottom": "Send to back", "layer_clip": "Create or release the clipping mask",
        "quick_mask": "Edit in quick mask mode", "morphology": "Maximum / minimum...", "selective_color": "Selective color...",
        "add_noise": "Add noise...", "brush_new": "Define brush preset...", "pattern_new": "Define pattern...",
        "shape_new": "Define custom shape...", "path_from_selection": "Make work path", "path_to_selection": "Make selection",
    },
    tool_names={"select_rect": "Rectangular marquee", "select_ellipse": "Elliptical marquee", "polygon": "Polygonal lasso",
                "picker": "Eyedropper", "bucket": "Paint bucket", "recolor": "Color replacement", "text": "Type", "pan": "Hand", "move": "Move"},
    toolbox=(("move", ("select_rect", "select_ellipse"), ("lasso", "polygon", "magnetic_lasso"), ("quick_select", "wand"), "crop",
              ("picker", "measure")),
             (("spot_heal", "heal"), ("brush", "pencil", "recolor"), ("clone", "pattern_stamp"), "history_brush", ("eraser", "magic_eraser"), ("gradient", "bucket"), ("blur_brush", "sharpen_brush", "smudge"),
              ("dodge", "burn", "sponge")),
             ("pen", "text", ("path_select", "direct_select"),
              ("shape_rect", "shape_ellipse", "shape_triangle", "shape_polygon", "shape_line", "shape_custom")), ("pan", "zoom")),
    columns=1, options="top", color_box=True, shift_cycles=True, presets={"pen": {"draw": "path", "make": "path"}},
    docks={"right": (("color", "swatches", "gradients", "patterns"), ("view3d", "properties", "adjustments", "history"), ("layers", "channels", "paths"))},
    widths={"right": 400}, adjust_panel=True,
    panels=("adjustments", "brushes", "brush_settings", "channels", "gradients", "paths", "patterns", "properties", "shapes", "styles"),
    layer_buttons=("layer_style", "mask_add", "*adjustment_layers", "layer_group", "layer_new", "layer_delete"),
    look="photoshop", layout=2, backdrop="#282828",
    colors={"app_bg": "#424242", "topbar_bg": "#535353", "frame_bg": "#535353", "card_bg": "#454545", "card_hover": "#626262",
            "border": "#3e3e3e", "accent": "#378ef0", "accent_hover": "#4f9df3", "accent_dim": "#2b5f96", "accent_text": "#ffffff",
            "text": "#eeeeee", "text_secondary": "#d4d4d4", "text_muted": "#969696", "title_bg": "#535353", "chosen": "#6b6b6b",
            "field_edge": "#686868", "bar_empty": "#454545", "bar_line": "#3e3e3e", "icon_on": "#eeeeee", "menu_over": "#1f75d8"})

PAINTNET = Profile(
    "paintnet", "Paint.NET",
    tools={"S": ("select_rect", "lasso", "select_ellipse", "wand"), "M": ("move", "move_selection"), "Z": ("zoom",),
           "H": ("pan",), "F": ("bucket",), "G": ("gradient",), "B": ("brush",), "E": ("eraser",),
           "P": ("pencil",), "K": ("picker",), "L": ("clone",), "R": ("recolor",), "T": ("text",),
           "O": ("pen", "shape")},
    actions={
        "redo": ["Ctrl+Y"], "paste_new_layer": ["Ctrl+Shift+V"], "paste_new_image": ["Ctrl+Alt+V"],
        "layer_new": ["Ctrl+Shift+N"], "layer_duplicate": ["Ctrl+Shift+D"], "layer_delete": ["Ctrl+Shift+Del"],
        "layer_merge": ["Ctrl+M"], "flatten": ["Ctrl+Shift+F"], "layer_properties": ["F4"], "layer_hide": ["Ctrl+,"],
        "go_up": ["Alt+PgUp"], "go_down": ["Alt+PgDown"], "go_top": ["Ctrl+Alt+PgUp"], "go_bottom": ["Ctrl+Alt+PgDown"],
        "layer_up": ["Alt+Shift+PgUp"], "layer_down": ["Alt+Shift+PgDown"], "layer_top": ["Ctrl+Alt+Shift+PgUp"],
        "layer_bottom": ["Ctrl+Alt+Shift+PgDown"], "transform": ["Ctrl+Shift+Z"],
        "deselect": ["Ctrl+D"], "select_invert": ["Ctrl+I"], "fill_first": ["Backspace"], "fill_second": ["Shift+Backspace"],
        "auto_level": ["Ctrl+Shift+L"], "greyscale": ["Ctrl+Shift+G"], "brightness_contrast": ["Ctrl+Shift+T"],
        "curves": ["Ctrl+Shift+M"], "hue_saturation": ["Ctrl+Shift+U"], "invert_alpha": ["Ctrl+Alt+I"],
        "invert": ["Ctrl+Shift+I"], "levels": ["Ctrl+L"], "posterize": ["Ctrl+Shift+P"], "sepia": ["Ctrl+Shift+E"],
        "repeat_filter": ["Ctrl+F"], "image_size": ["Ctrl+R"], "canvas_size": ["Ctrl+Shift+R"], "crop": ["Ctrl+Shift+X"],
        "image_right": ["Ctrl+H"], "image_left": ["Ctrl+G"], "zoom_fit": ["Ctrl+B"], "zoom_selection": ["Ctrl+Shift+B"],
        "zoom_full": ["Ctrl+0"], "size_down_far": ["Ctrl+["], "size_up_far": ["Ctrl+]"], "swap_active": ["C"],
        "panel_tools": ["F5"], "panel_history": ["F6"], "panel_layers": ["F7"], "panel_color": ["F8"],
        "next_document": ["Ctrl+Tab", "Ctrl+PgDown"], "previous_document": ["Ctrl+Shift+Tab", "Ctrl+PgUp"],
    },
    mouse=Mouse(zoom="ctrl", sideways="shift", pick="", source="ctrl", add="ctrl", subtract="alt",
                intersect="alt+right", invert="ctrl+right", right_button="second", keep_ratio=False, copy="ctrl"),
    menus=(
        ("File", "new", "open", "*recent", "close", None, "save", "save_as", "export", None, *_PROJECT, None, "print"),
        ("Edit", "undo", "redo", None, "cut", "copy", "copy_merged", "paste", "paste_new_layer", "paste_new_image", None,
         "erase_selected", "fill_first", "fill_second", "stroke", "brush_new", None, "select_invert", "select_all", "deselect",
         ("Modify the selection", "feather", "expand", "contract", "border", "smooth", None, "color_range", "select_layer"), None,
         "swap_colors", "default_colors"),
        ("View", "zoom_in", "zoom_out", "zoom_fit", "zoom_selection", "zoom_full", None, "grid", "rulers", "guides", "snap",
         "guides_clear", "grid_size", "mask_over", None, *_TEMPLATE, None, ("Panels", "*panels", None, "hide_panels", "panels_reset")),
        ("Image", "crop", "image_size", "canvas_size", None, "image_flip_h", "image_flip_v", None, "image_right", "image_left",
         "image_half", None, "flatten", None, ("Bits per channel", "bits_8", "bits_16"), "colorable"),
        ("Layers", "layer_new", "layer_delete", "layer_duplicate", "layer_merge", "import", None, "flip_h", "flip_v", None, "transform",
         ("Transform", "transform_skew", "transform_distort", "transform_perspective", None, "turn_right", "turn_left", "turn_half"), None,
         ("Mask and group", "layer_group", "layer_ungroup", None, "mask_show", "mask_selection", "mask_apply", "mask_delete", "mask_off",
          None, "layer_clip", "merge_visible", "layer_rasterize"), _SMART,
         ("Arrange", "go_top", "go_up", "go_down", "go_bottom", None, "layer_top", "layer_up", "layer_down", "layer_bottom"), None,
         "layer_hide", "layer_lock", "layer_style", ("New adjustment layer", "*adjustment_layers"), "layer_properties"),
        ("Adjustments", "auto_level", "greyscale", "brightness_contrast", "curves", "exposure", "shadows_highlights", "hue_saturation",
         "invert_alpha", "invert", "levels", "posterize", "sepia", "temperature", None, "*adjustments"),
        ("Effects", "repeat_filter", None,
         ("Artistic", "ink_sketch", "oil_painting", "pencil_sketch"),
         ("Blurs", "bokeh", "box_blur", "fragment", "blur", "motion_blur", "radial_blur", "surface_blur", "unfocus", "zoom_blur"),
         ("Color", "color_to_alpha", "solarize", "average"),
         ("Distort", "bulge", "crystalize", "dents", "frosted_glass", "morphology", "offset", "pixelate", "polar", "polar_inversion",
          "ripple", "tile_reflection", "twist", "wave"),
         ("Noise", "add_noise", "median", "reduce_noise"),
         ("Object", "drop_shadow", "object_outline"),
         ("Photo", "glow", "high_pass", "sharpen_simple", "sharpen", "soften_portrait", "vignette"),
         ("Render", "checkerboard", "clouds", "grid_lines", "julia", "mandelbrot", "stripes", "turbulence"),
         ("Stylize", "edge_detect", "emboss", "halftone", "outline", "pointillize", "relief", "wind"), "*effects"),
    ),
    gear=(("Workspace", "*workspaces"), _PLUGINS, None, "hide_panels", "panels_reset", None, "keys"),
    names={
        "erase_selected": "Erase selection", "fill_first": "Fill selection", "fill_second": "Fill selection with the second color",
        "select_invert": "Invert selection", "copy_merged": "Copy flattened", "crop": "Crop to selection", "image_size": "Resize...",
        "layer_new": "Add new layer", "layer_merge": "Merge layer down", "import": "Import from file...", "transform": "Rotate / zoom",
        "greyscale": "Black and white", "black_white": "Black and white (mixer)...",
        "zoom_fit": "Zoom to window", "zoom_selection": "Zoom to selection", "zoom_full": "Actual size", "grid": "Pixel grid",
        "repeat_filter": "Repeat last effect", "sharpen": "Sharpen (unsharp mask)...", "sharpen_simple": "Sharpen...",
        "shadows_highlights": "Highlights / shadows...", "temperature": "Temperature / tint...", "layer_hide": "Toggle layer visibility",
        "go_top": "Go to top layer", "go_up": "Go to layer above", "go_down": "Go to layer below", "go_bottom": "Go to bottom layer",
        "layer_top": "Move layer to top", "layer_up": "Move layer up", "layer_down": "Move layer down",
        "layer_bottom": "Move layer to bottom", "image_right": "Rotate 90° clockwise", "image_left": "Rotate 90° counterclockwise",
        "image_half": "Rotate 180°",
    },
    tool_names={"select_rect": "Rectangle select", "move": "Move selected pixels", "move_selection": "Move selection",
                "lasso": "Lasso select", "polygon": "Polygon select", "pan": "Pan", "bucket": "Paint bucket", "brush": "Paintbrush",
                "pen": "Line / curve", "shape": "Shapes"},
    toolbox=(("select_rect", "move", "lasso", "move_selection", "select_ellipse", "zoom", "wand", "pan", "bucket", "gradient",
              "brush", "eraser", "pencil", "picker", "clone", "recolor", "text", "pen", "shape"),
             ("crop", "polygon", "heal", "smudge", "blur_brush", "sharpen_brush", "dodge", "burn", "sponge")),
    columns=2, options="top", paste_into=True, pixel_grid=True, layer_head=False,
    layer_buttons=("layer_new", "layer_delete", "layer_duplicate", "layer_merge", "layer_up", "layer_down", "layer_properties"),
    docks={"right": (("view3d",),)}, widths={"right": 460},
    floating=(("tools", "left", "top", 52, 1), ("layers", "left", "under", 180, 0),
              ("color", "right", "top", 208, 1), ("history", "right", "bottom", 182, 300)),
    commands=("new", "open", "save", None, "print", None, "cut", "copy", "paste", "crop", "deselect", None, "undo", "redo", None,
              "grid", "rulers"),
    strip=True, live_fill=True, open_steps=True, presets={"pen": {"draw": "line"}},
    windows=True, pointers=True, thumbnails=True, backdrop="#303030",
    colors={"app_bg": "#202020", "topbar_bg": "#202020", "frame_bg": "#282828", "card_bg": "#1c1c1c", "card_hover": "#3a3a3a",
            "border": "#4a4a4e", "accent": "#0078d7", "accent_hover": "#1a8ae0", "accent_dim": "#104c7a", "accent_text": "#ffffff",
            "text": "#ffffff", "text_secondary": "#c8c8c8", "text_muted": "#797979", "title_bg": "#000000", "chosen": "#14507e",
            "bar_empty": "#cccccc", "bar_text": "#1b1b1b", "field_edge": "#ffffff", "bar_line": "#66666a"})

GIMP = Profile(
    "gimp", "GIMP",
    tools={"M": ("move",), "R": ("select_rect",), "E": ("select_ellipse",), "F": ("lasso",),
           "I": ("magnetic_lasso",), "U": ("wand",), "Shift+O": ("select_color",), "Shift+C": ("crop",), "Shift+B": ("bucket",),
           "G": ("gradient",), "N": ("pencil",), "P": ("brush",), "A": ("airbrush",), "Shift+M": ("measure",), "Shift+E": ("eraser",), "C": ("clone",), "H": ("heal",), "S": ("smudge",),
           "Shift+U": ("blur_brush", "sharpen_brush"), "Shift+D": ("dodge", "burn", "sponge"), "B": ("pen",), "T": ("text",),
           "O": ("picker",), "Z": ("zoom",)},
    actions={
        "redo": ["Ctrl+Y"], "import": ["Ctrl+Alt+O"], "export": ["Ctrl+Shift+E"], "to_project": ["Ctrl+E", "F9"],
        "paste_in_place": ["Ctrl+Alt+V"], "paste_new_image": ["Ctrl+Shift+V"],
        "layer_new": ["Ctrl+Shift+N"], "layer_duplicate": ["Ctrl+Shift+D"], "merge_visible": ["Ctrl+M"],
        "go_up": ["PgUp"], "go_down": ["PgDown"], "go_top": ["Home"], "go_bottom": ["End"],
        "transform": ["Shift+T"], "transform_skew": ["Shift+H"], "transform_perspective": ["Shift+P"], "flip_h": ["Shift+F"],
        "offset": ["Ctrl+Shift+O"], "deselect": ["Ctrl+Shift+A"], "select_invert": ["Ctrl+I"], "quick_mask": ["Shift+Q"],
        "fill_first": ["Ctrl+,"], "fill_second": ["Ctrl+."], "default_colors": ["D"], "repeat_filter": ["Ctrl+F"],
        "reshow_filter": ["Ctrl+Shift+F"], "zoom_in": ["+", "=", "Ctrl++"], "zoom_out": ["-", "Ctrl+-"],
        "zoom_fit": ["Ctrl+Shift+J"], "zoom_full": ["1"], "rulers": ["Ctrl+Shift+R"], "guides": ["Ctrl+Shift+T"],
        "extras": ["Ctrl+T"], "hide_panels": ["Tab"], "panel_layers": ["Ctrl+L"], "image_duplicate": ["Ctrl+D"],
        "screen_gimp": ["F11"], "toggle_3d": ["Ctrl+F11"],
    },
    mouse=Mouse(zoom="ctrl", sideways="shift", pick="ctrl", source="ctrl", add="shift", subtract="ctrl",
                intersect="ctrl+shift", right_button="menu", keep_ratio=False, far_nudge=25, free_select=True, drag_outline=True),
    menus=(
        ("File", "new", "open", "import", "*recent", None, "save", "save_as", None, "export", None, *_PROJECT, None, "print", None, "close"),
        ("Edit", "undo", "redo", None, "cut", "copy", "copy_merged", "paste", "paste_in_place",
         ("Paste as", "paste_new_layer", "paste_new_image", None, "brush_new", "pattern_new"), None, "erase_selected", "fill_first", "fill_second",
         "stroke", "path_fill", "path_stroke", None,
         "swap_colors", "default_colors"),
        ("Select", "select_all", "deselect", "select_invert", "color_range", None, "feather", "sharpen_selection", "contract", "expand",
         "border", "holes", "smooth", None, "transform_selection", "quick_mask", None, "selection_save", "selection_load", None,
         "path_from_selection", "path_to_selection"),
        ("View", "zoom_in", "zoom_out", "zoom_fit", "zoom_selection", "zoom_full", None, "extras", "guides", "grid", "snap",
         "guides_clear", "grid_size", "mask_over", "rulers", None, "screen_gimp", None, *_TEMPLATE),
        ("Image", "image_duplicate", None, ("Precision", "bits_8", "bits_16"), None, ("Transform", "image_flip_h", "image_flip_v", None, "image_right", "image_left", "image_half"),
         "canvas_size", "image_size", None, "crop", "trim", None, "merge_visible", "flatten", None, "colorable"),
        ("Layer", "layer_new", "stamp_visible", "layer_group", None, "layer_duplicate", "layer_merge", "layer_delete", None,
         ("Stack", "go_up", "go_down", "go_top", "go_bottom", None, "layer_up", "layer_down", "layer_top", "layer_bottom"),
         ("Mask", "mask_show", "mask_hide", "mask_selection", None, "mask_apply", "mask_delete", None, "mask_off", "mask_to_selection"),
         ("Transparency", "color_to_alpha", "invert_alpha", None, "select_layer"),
         ("Transform", "flip_h", "flip_v", None, "turn_right", "turn_left", "turn_half", None, "transform", "transform_skew",
          "transform_distort", "transform_perspective", None, "offset"),
         ("Align", "align_left", "align_center", "align_right", None, "align_top", "align_middle", "align_bottom", None, "spread_across",
          "spread_down"), None, "layer_style", ("New adjustment layer", "*adjustment_layers"),
         "layer_clip", "layer_rename", "layer_hide", "layer_lock", "layer_ungroup", "layer_rasterize", _SMART),
        ("Colors", "color_balance", "temperature", "hue_saturation", "vibrance", "exposure", "shadows_highlights", "brightness_contrast",
         "levels", "curves", None, "invert", None, ("Auto", "equalize", "auto_color", "auto_level", "auto_contrast"),
         ("Components", "channel_mixer", "selective_color"), ("Desaturate", "black_white", "greyscale", "sepia"),
         ("Map", "gradient_map", "photo_filter", "color_lookup"), None, "threshold", "posterize", "color_to_alpha", "*adjustments"),
        ("Tools", "*tools", None, "default_colors", "swap_colors"),
        ("Filters", "repeat_filter", "reshow_filter", None,
         ("Blur", "blur", "box_blur", "unfocus", "median", "pixelate", "surface_blur", "radial_blur", "motion_blur", "zoom_blur", "bokeh",
          "fragment", "average"),
         ("Enhance", "high_pass", "reduce_noise", "sharpen", "sharpen_simple"),
         ("Distort", "emboss", "halftone", "polar", "polar_inversion", "ripple", "bulge", "wave", "twist", "wind", "dents", "crystalize",
          "tile_reflection", "relief", "offset"),
         ("Light and shadow", "drop_shadow", "object_outline", "vignette", "glow"),
         ("Noise", "add_noise", "frosted_glass"),
         ("Edge-detect", "edge_detect", "outline"),
         ("Generic", "morphology", "solarize"),
         ("Artistic", "ink_sketch", "oil_painting", "pencil_sketch", "pointillize", "soften_portrait"),
         ("Render", "clouds", "turbulence", "checkerboard", "grid_lines", "stripes", "julia", "mandelbrot"), "*effects", None, _PLUGINS),
        ("Windows", ("Workspace", "*workspaces"), None, "*panels", None, "hide_panels", "panels_reset"),
        ("Help", "keys", "plugins_guide"),
    ),
    names={
        "bits_8": "8-bit integer", "bits_16": "16-bit integer", "import": "Open as layers...", "export": "Export as...", "copy_merged": "Copy visible",
        "paste_new_layer": "New layer", "paste_new_image": "New image", "erase_selected": "Clear", "fill_first": "Fill with FG color",
        "fill_second": "Fill with BG color", "stroke": "Stroke selection...", "select_all": "All", "deselect": "None",
        "select_invert": "Invert", "color_range": "By color...", "contract": "Shrink...", "expand": "Grow...",
        "quick_mask": "Toggle quick mask", "image_size": "Scale image...", "crop": "Crop to selection", "trim": "Crop to content",
        "merge_visible": "Merge visible layers", "flatten": "Flatten image", "layer_new": "New layer",
        "stamp_visible": "New from visible", "layer_group": "New layer group", "layer_style": "Layer effects...",
        "go_up": "Select previous layer", "go_down": "Select next layer", "go_top": "Select top layer", "go_bottom": "Select bottom layer",
        "layer_up": "Raise layer", "layer_down": "Lower layer", "layer_top": "Layer to top", "layer_bottom": "Layer to bottom",
        "mask_show": "Add white mask", "mask_hide": "Add black mask", "mask_selection": "Add mask from the selection",
        "mask_apply": "Apply layer mask", "mask_delete": "Delete layer mask", "mask_off": "Disable layer mask",
        "mask_to_selection": "Mask to selection", "select_layer": "Alpha to selection", "transform": "Unified transform",
        "transform_skew": "Shear", "transform_perspective": "Perspective", "invert": "Invert", "greyscale": "Desaturate",
        "black_white": "Color to gray...", "auto_level": "Stretch contrast", "auto_contrast": "Stretch contrast (all channels together)",
        "auto_color": "White balance", "temperature": "Color temperature...", "shadows_highlights": "Shadows-highlights...",
        "pixelate": "Pixelize...", "median": "Median blur...", "unfocus": "Lens blur...", "surface_blur": "Selective Gaussian blur...",
        "radial_blur": "Circular motion blur...", "motion_blur": "Linear motion blur...", "zoom_blur": "Zoom motion blur...",
        "reduce_noise": "Noise reduction...", "sharpen": "Sharpen (unsharp mask)...", "sharpen_simple": "Sharpen...",
        "halftone": "Newsprint...", "polar": "Polar coordinates...", "bulge": "Spherize...", "twist": "Whirl and pinch...",
        "add_noise": "RGB noise...", "frosted_glass": "Spread...", "oil_painting": "Oilify...", "glow": "Softglow...",
        "morphology": "Dilate / erode...", "repeat_filter": "Repeat last", "reshow_filter": "Re-show last...", "zoom_full": "1:1 (100%)",
        "zoom_fit": "Fit image in window", "extras": "Show selection and layer outlines", "guides": "Show guides", "grid": "Show grid",
        "snap": "Snap to guides and grid", "rulers": "Show rulers", "image_duplicate": "Duplicate", "grid_lines": "Grid...",
        "clouds": "Solid noise...", "turbulence": "Plasma...", "brush_new": "New brush...", "selection_save": "Save to channel...",
        "selection_load": "From a channel...", "path_from_selection": "To path", "path_to_selection": "From path", "path_stroke": "Stroke path",
        "path_fill": "Fill path",
    },
    tool_names={"magnetic_lasso": "Scissors select", "measure": "Measure", "lasso": "Free select", "wand": "Fuzzy select", "bucket": "Bucket fill",
                "brush": "Paintbrush", "heal": "Heal", "pen": "Paths", "blur_brush": "Blur", "sharpen_brush": "Sharpen", "move": "Move and unified transform",
                "clone": "Clone"},
    toolbox=(("move", ("select_rect", "select_ellipse"), ("lasso", "magnetic_lasso"), ("wand", "select_color"), "crop", ("bucket", "gradient"),
              ("brush", "pencil", "airbrush"), "eraser", ("clone", "heal"), ("smudge", "blur_brush", "sharpen_brush"), ("dodge", "burn", "sponge", "recolor"), "pen", "text",
              "shape", ("picker", "measure"), ("zoom", "pan")),),
    columns=6, options="dock", color_box=True, presets={"pen": {"draw": "path", "make": "path"}},
    docks={"left": (("tools",), ("options", "history")),
           "right": (("view3d", "brushes", "patterns", "fonts", "color", "swatches"), ("layers", "channels", "paths"))},
    panels=("brushes", "channels", "fonts", "gradients", "paths", "patterns"),
    widths={"left": 236, "right": 400},
    layer_buttons=("layer_new", "layer_group", "layer_up", "layer_down", "layer_duplicate", "layer_merge", "mask_add", "layer_delete"),
    look="gimp", rulers=True, thumbnails=True, layout=2, backdrop="#3c3c3c",
    colors={"app_bg": "#3c3c3c", "topbar_bg": "#3c3c3c", "frame_bg": "#3c3c3c", "card_bg": "#2a2a2a", "card_hover": "#646464",
            "border": "#1a1a1a", "accent": "#8c8c8c", "accent_hover": "#a0a0a0", "accent_dim": "#646464", "accent_text": "#ffffff",
            "text": "#dcdcdc", "text_secondary": "#c4c4c4", "text_muted": "#8a8a8a", "title_bg": "#1e1e1e", "chosen": "#373737",
            "field_edge": "#1a1a1a", "bar_empty": "#242424", "bar_line": "#282828", "icon_on": "#dcdcdc", "menu_over": "#646464"})

PROFILES = {p.id: p for p in (PHOTOSHOP, PAINTNET, GIMP)}


def clashes(profile: Profile) -> list:
    used, out = {}, []
    for action in {*_COMMON, *profile.actions}:
        for key in profile.keys(action):
            used.setdefault(key.casefold(), []).append(action)
    for key, tools in profile.tools.items():
        used.setdefault(key.casefold(), []).append("/".join(tools))
        if len(tools) > 1 and not key.startswith("Shift+") and f"Shift+{key}" not in profile.tools:
            used.setdefault(f"shift+{key}".casefold(), []).append("next " + tools[0])
    for key, users in used.items():
        if len(users) > 1:
            out.append((key, users))
    return out
