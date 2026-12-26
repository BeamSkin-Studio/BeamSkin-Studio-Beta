from __future__ import annotations

import json
import math
import os
import posixpath
import re
import sys
import threading
import zipfile
from dataclasses import dataclass, field

import numpy as np

from .jbeam_expressions import ERRORS as EXPRESSION_ERRORS, evaluate, resolve


_TEXT = r'"[^"\\]*+(?:\\.[^"\\]*+)*+"'
_STRING = re.compile(_TEXT, re.S)
_CODE = re.compile(
    r'[^"/]*+(?:(?:' + _TEXT + r'|"|/(?!/|\*.*?\*/))[^"/]*+)*+', re.S)
_BLANK = re.compile(r'(?:[ \t\r\n\ufeff,]++|//[^\n]*+\n?|/\*(?:.*?\*/|.*))*+', re.S)
_MAY_SKIP = frozenset(" \t\r\n\ufeff,/")
_TRAILING = re.compile(r",(?=\s*+[\]}])")
_VALUE_END = r'(?:' + _TEXT + r'|[^\s"\[\]{},:]++|[\]}])'
_COMMAS_FINE = re.compile(
    r'(?:\s++|[\[{:]++(?!\s*+,)|' + _VALUE_END + r'(?:\s*+,(?=\s*+[^\s,\]}:])|(?=\s*+[\]}:])))*+', re.S)
_COMMAS_NEXT = re.compile(r'(' + _VALUE_END + r')|[\[{:]?', re.S)
_COMMAS = re.compile(r'[ \t\r\n,]*+')
_DECODER = json.JSONDecoder(strict=False)
_NUM = re.compile(r"^-?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
_BARE = re.compile(r'[^\s,\]\}\[\{:"]+')
_WHEEL_SECTIONS = (
    "wheels",
    "monoHubWheels",
    "hubWheelsTSV",
    "hubWheelsTSI",
    "hubWheels",
    "pressureWheels",
)


def _strip_comments(text: str) -> str:
    if "//" not in text and "/*" not in text:
        return text
    out = []
    at = 0
    while True:
        end = _CODE.match(text, at).end()
        out.append(text[at:end])
        if end >= len(text):
            break
        out.append(" ")
        if text[end + 1] == "/":
            at = text.find("\n", end)
            if at < 0:
                break
        else:
            at = text.find("*/", end + 2) + 2
    return "".join(out)


def _set_commas(text: str) -> str:
    out = []
    at, n = 0, len(text)
    while at < n:
        found = _COMMAS_NEXT.match(text, _COMMAS_FINE.match(text, at).end())
        end = found.end()
        out.append(text[at:end])
        at = _COMMAS.match(text, end).end()
        if at == end and found.start() == end:
            raise ValueError("unterminated string")
        if found.group(1) and at < n and text[at] not in "]}:":
            out.append(",")
    return "".join(out)


class _Loose:

    def __init__(self, text: str):
        self.s = text
        self.i = 0
        self.n = len(text)

    def _ws(self):
        if self.s[self.i:self.i + 1] in _MAY_SKIP:
            self.i = _BLANK.match(self.s, self.i).end()

    def parse(self):
        return self.value(0)

    def value(self, depth: int):
        if depth > 200:
            raise ValueError("nesting too deep")
        self._ws()
        if self.i >= self.n:
            raise ValueError("unexpected end of file")
        c = self.s[self.i]
        if c == "{":
            return self._obj(depth)
        if c == "[":
            return self._arr(depth)
        if c == '"':
            return self._str()
        m = _BARE.match(self.s, self.i)
        if not m:
            raise ValueError(f"unexpected {c!r} at offset {self.i}")
        self.i = m.end()
        tok = m.group()
        if tok == "true":
            return True
        if tok == "false":
            return False
        if tok == "null":
            return None
        if _NUM.match(tok):
            return float(tok) if any(ch in tok for ch in ".eE") else int(tok)
        return tok

    def _str(self):
        m = _STRING.match(self.s, self.i)
        if m is None:
            raise ValueError("unterminated string")
        raw = m.group()
        self.i = m.end()
        if "\\" not in raw:
            return raw[1:-1]
        try:
            return json.loads(raw, strict=False)
        except ValueError:
            return raw[1:-1]

    def _obj(self, depth: int):
        self.i += 1
        out = {}
        while True:
            self._ws()
            if self.i >= self.n:
                raise ValueError("unterminated object")
            if self.s[self.i] == "}":
                self.i += 1
                return out
            key = self.value(depth + 1)
            self._ws()
            if self.i < self.n and self.s[self.i] == ":":
                self.i += 1
            else:
                raise ValueError(f"expected ':' at offset {self.i}")
            out[str(key)] = self.value(depth + 1)

    def _arr(self, depth: int):
        self.i += 1
        out = []
        while True:
            self._ws()
            if self.i >= self.n:
                raise ValueError("unterminated array")
            if self.s[self.i] == "]":
                self.i += 1
                return out
            out.append(self.value(depth + 1))


def parse_loose_json(text: str):
    text = text.lstrip("\ufeff")
    cleaned = _strip_comments(text)
    try:
        return json.loads(_TRAILING.sub("", cleaned), strict=False)
    except ValueError:
        pass
    try:
        fixed = _set_commas(cleaned).lstrip(" \t\r\n")
        if fixed[:1] in ("{", "["):
            return _DECODER.raw_decode(fixed)[0]
    except ValueError:
        pass
    return _Loose(text).parse()


def decode_bytes(data: bytes) -> str:
    return data.decode("utf-8-sig", errors="replace")


@dataclass
class SlotInfo:
    name: str
    default: str = ""
    allow_types: tuple = ()
    variables: dict = field(default_factory=dict)
    transform_options: dict = field(default_factory=dict)
    deny_types: tuple = ()
    by_name: bool = False
    max_recursion: int | None = None


@dataclass(frozen=True)
class FlexbodyPlacement:
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    position_from_anchor: bool = False
    node_transform_only: bool = False
    wheel_anchored: bool = False
    anchor_groups: tuple[str, ...] = ()
    is_prop: bool = False
    game_exact: bool = False
    node_local: bool = False
    node_local_rotation: bool = False
    from_node_origin: bool = False
    transformed: bool = False


def _is_skin_part(body: dict) -> bool:
    slot_type = body.get("slotType")
    types = slot_type if isinstance(slot_type, (list, tuple)) else (slot_type,)
    return any(isinstance(t, str) and ("skin_" in t or t == "paint_design") for t in types)


def _skin_name(body: dict) -> str:
    if not _is_skin_part(body):
        return body.get("skinName") if isinstance(body.get("skinName"), str) else ""
    for key in ("skinName", "globalSkin"):
        if isinstance(body.get(key), str) and body.get(key):
            return body[key]
    return ""


def _skin_slot(body: dict) -> str:
    if not _is_skin_part(body):
        return ""
    skin_type = body.get("skinType")
    slot = skin_type if isinstance(skin_type, str) and skin_type else body.get("slotType")
    if slot == "paint_design" or not isinstance(slot, str):
        slot = ""
    return slot or "skin"

@dataclass
class PartInfo:
    name: str
    file: str
    description: str = ""
    slot_type: str = ""
    slot_types: tuple = ()
    skin_name: str = ""
    skin_slot: str = ""
    default_colors: tuple = ()
    plate_format: str = ""
    slots: list[SlotInfo] = field(default_factory=list)
    meshes: tuple = ()
    flexbody_rows: tuple = ()
    prop_rows: tuple = ()
    node_rows: tuple = ()
    pressure_wheel_rows: tuple = ()
    wheel_rows: tuple = ()
    wheel_sections: tuple = ()
    components: dict = field(default_factory=dict)
    variables: dict = field(default_factory=dict)
    variable_rows: tuple = ()
    slot_type_list: bool = False
    left_options: dict = field(default_factory=dict)
    glow_off: dict = field(default_factory=dict)


GAME_FORMULA = os.environ.get("BEAMSKIN_GAME_FORMULA", "1") != "0"


def _glow_off(body: dict) -> dict:
    glow = body.get("glowMap")
    if not isinstance(glow, dict):
        return {}
    return {str(name).casefold(): entry["off"] for name, entry in glow.items()
            if isinstance(entry, dict) and isinstance(entry.get("off"), str) and entry["off"]}


def _rows(value):
    return [r for r in value if isinstance(r, list) and r] if isinstance(value, list) else []


class RowOptions(dict):
    pass


def _section_rows(value):
    if not isinstance(value, list):
        return []
    out = []
    header = None
    local: dict = {}
    for row in value:
        if isinstance(row, dict):
            local.update(row)
            continue
        if not isinstance(row, list) or not row:
            continue
        if header is None:
            header = row
            out.append(row)
            continue
        width = len(header)
        inline: dict = {}
        cells = []
        for position, cell in enumerate(row):
            if position >= width and isinstance(cell, dict):
                if not inline:
                    inline = cell
                continue
            cells.append(cell)
        options = RowOptions({**local, **inline}) if (local or inline) else None
        out.append(cells + [options] if options else cells)
    return out


def _left_options(value) -> dict:
    options: dict = {}
    for row in value[1:] if isinstance(value, list) else ():
        if isinstance(row, dict):
            options.update(row)
    return options


def _slot_variables(row) -> dict:
    variables = _row_options(row).get("variables")
    if not isinstance(variables, dict):
        return {}
    return {key: item for key, item in variables.items() if isinstance(key, str)}


_NODE_OPTION = re.compile(r"node(?:Rotate|Offset|Move)\d{0,2}")
_PLACE_OPTIONS = frozenset(("ignoreNodeOffset", "disable", "pos", "rot", "scale"))


def place_options(options: dict) -> dict:
    return {
        key: item for key, item in options.items()
        if key in _PLACE_OPTIONS or (isinstance(key, str) and _NODE_OPTION.fullmatch(key))
    }


def _slot_transform_options(row) -> dict:
    return place_options(_row_options(row))


def _max_recursion(row) -> int | None:
    value = _row_options(row).get("maxRecursion")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _slots(body: dict) -> list[SlotInfo]:
    def types(cell) -> tuple:
        if isinstance(cell, str):
            cell = (cell,)
        return tuple(t for t in cell if isinstance(t, str) and t) if isinstance(cell, (list, tuple)) else ()

    out: list[SlotInfo] = []
    table = body.get("slots")
    rows = _section_rows(body.get("slots2")) if table is None else []
    by_name = bool(rows) and rows[0][0] == "type"
    for row in rows[1:]:
        if not isinstance(row[0], str) or not row[0]:
            continue
        out.append(SlotInfo(
            row[0], row[3] if len(row) > 3 and isinstance(row[3], str) else "",
            types(row[1]) if len(row) > 1 else (), _slot_variables(row), _slot_transform_options(row),
            types(row[2]) if len(row) > 2 else (), by_name, _max_recursion(row),
        ))
    if rows:
        return out
    if isinstance(table, list) and table:
        first = table[0][0] if isinstance(table[0], list) and table[0] else None
        if first != "type":
            table = [["type", "default", "description"], *table]
    for row in _section_rows(table)[1:]:
        if not isinstance(row[0], str) or not row[0]:
            continue
        default = row[1] if len(row) > 1 and isinstance(row[1], str) else ""
        out.append(SlotInfo(
            row[0], default, variables=_slot_variables(row),
            transform_options=_slot_transform_options(row), by_name=True,
            max_recursion=_max_recursion(row),
        ))
    return out


def _flexbody_rows(body: dict) -> list:
    rows = _section_rows(body.get("flexbodies"))
    if rows and rows[0][0] != "mesh":
        rows[0] = ["mesh", "[group]:", "nonFlexMaterials"]
    return rows


def _meshes(body: dict) -> tuple:
    names: list[str] = []
    for row in _flexbody_rows(body):
        if isinstance(row[0], str) and row[0] != "mesh" and row[0]:
            names.append(row[0])
    prop_rows = _section_rows(body.get("props"))
    col = 1
    for row in prop_rows:
        if row[0] == "func" and "mesh" in row:
            col = row.index("mesh")
            break
    for row in prop_rows:
        if row[0] == "func":
            continue
        if len(row) > col and isinstance(row[col], str) and row[col]:
            names.append(row[col])
    return tuple(dict.fromkeys(names))


def _variable_values(body: dict) -> dict:
    raw_variables = body.get("variables")
    if isinstance(raw_variables, dict):
        return {key: value for key, value in raw_variables.items() if isinstance(key, str)}
    rows = _rows(raw_variables)
    if len(rows) < 2 or not isinstance(rows[0], list):
        return {}
    columns = {
        str(name).casefold().rstrip(":"): index
        for index, name in enumerate(rows[0])
        if isinstance(name, str)
    }
    name_index, default_index = columns.get("name"), columns.get("default")
    if name_index is None or default_index is None:
        return {}
    values = {}
    for row in rows[1:]:
        if (len(row) <= max(name_index, default_index)
                or not isinstance(row[name_index], str)
                or not row[name_index].startswith("$")):
            continue
        values[row[name_index]] = row[default_index]
    return values


_VARIABLE_COLUMNS = ("name", "type", "unit", "category", "default", "min", "max", "title", "description")


def _variable_rows(value) -> tuple:
    rows = _section_rows(value)
    if len(rows) < 2:
        return ()
    columns = [name if isinstance(name, str) else "" for name in rows[0]]
    if "name" not in columns or "default" not in columns:
        columns = _VARIABLE_COLUMNS
    return tuple({**_row_options(row), **dict(zip(columns, row))} for row in rows[1:])


def _row_options(row) -> dict:
    return row[-1] if row and isinstance(row[-1], RowOptions) else {}


def _row_is_disabled(
    row,
    components: dict,
    errors: list[str],
    variables: dict | None = None,
    inherited_options: dict | None = None,
) -> bool:
    disabled = _row_options(row).get("disable", (inherited_options or {}).get("disable"))
    if isinstance(disabled, str) and disabled.startswith("$="):
        try:
            disabled = evaluate(disabled, components, variables)
        except EXPRESSION_ERRORS as error:
            errors.append(f"{row[0]}: could not evaluate disable condition ({error})")
            return False
    return resolve(disabled, components, variables) is True


def _resolve_mesh_name(mesh, components: dict, errors: list[str], variables: dict | None = None):
    if not isinstance(mesh, str) or not mesh.startswith("$"):
        return mesh
    try:
        resolved = (evaluate if mesh.startswith("$=") else resolve)(mesh, components, variables)
    except EXPRESSION_ERRORS as error:
        errors.append(f"{mesh}: could not resolve mesh name ({error})")
        return ""
    if not isinstance(resolved, str) or not resolved:
        errors.append(f"{mesh}: mesh expression did not produce a name")
        return ""
    return resolved


def active_flexbody_rows(
    rows,
    components: dict | None = None,
    variables: dict | None = None,
    inherited_options: dict | None = None,
    node_groups=None,
) -> tuple[tuple, tuple[str, ...]]:
    components = components or {}
    variables = variables or {}
    active = []
    errors = []
    for row in _rows(list(rows) if isinstance(rows, tuple) else rows):
        if not isinstance(row[0], str) or row[0] == "mesh":
            active.append(row)
            continue
        if _row_is_disabled(row, components, errors, variables, inherited_options):
            continue
        if node_groups is not None and node_groups.isdisjoint(
                group_names(row[1] if len(row) > 1 else (), components, variables)):
            continue
        mesh = _resolve_mesh_name(row[0], components, errors, variables)
        if not mesh:
            continue
        if mesh != row[0]:
            row = [mesh, *row[1:]]
        active.append(row)
    return tuple(active), tuple(errors)


_PROP_COLUMNS = ("func", "mesh", "idref", "idx", "idy", "baserotation", "rotation", "translation",
                 "min", "max", "offset", "multiplier")


def active_prop_rows(
    rows,
    components: dict | None = None,
    variables: dict | None = None,
    inherited_options: dict | None = None,
) -> tuple[tuple[dict, ...], tuple[str, ...]]:
    components = components or {}
    variables = variables or {}
    rows = _rows(list(rows) if isinstance(rows, tuple) else rows)
    columns = {"mesh": 1}
    for row in rows:
        if row[0] == "func" and "mesh" in row:
            columns = {
                str(name).casefold().rstrip(":"): index
                for index, name in enumerate(row)
                if isinstance(name, str)
            }
            for index, name in enumerate(_PROP_COLUMNS[:len(row)]):
                if name not in columns:
                    columns[name] = index
            break
    active = []
    errors = []
    for row in rows:
        mesh_index = columns.get("mesh", 1)
        if (row[0] == "func" or len(row) <= mesh_index
                or _row_is_disabled(row, components, errors, variables, inherited_options)):
            continue
        mesh = _resolve_mesh_name(row[mesh_index], components, errors, variables)
        if not isinstance(mesh, str) or not mesh:
            continue
        prop = {str(key).casefold(): value for key, value in _row_options(row).items()}
        prop.update({
            key: row[index]
            for key, index in columns.items()
            if index < len(row) and not isinstance(row[index], dict)
            or index < len(row) and key in ("baserotation", "rotation", "translation")
        })
        prop["mesh"] = mesh
        active.append(prop)
    return tuple(active), tuple(errors)


def active_prop_mesh_names(
    rows,
    components: dict | None = None,
    variables: dict | None = None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    props, row_errors = active_prop_rows(rows, components, variables)
    return tuple(dict.fromkeys(prop["mesh"] for prop in props)), row_errors


def resolve_prop_rows(
    rows,
    node_positions: dict[str, tuple[float, float, float]],
    components: dict | None = None,
    variables: dict | None = None,
    inherited_options: dict | None = None,
) -> tuple[tuple[dict, ...], tuple[str, ...]]:
    components = components or {}
    variables = variables or {}
    if isinstance(rows, (list, tuple)) and rows and isinstance(rows[0], dict):
        props, row_errors = tuple(rows), ()
    else:
        props, row_errors = active_prop_rows(rows, components, variables)
    errors = list(row_errors)
    resolved = []

    def node_id(value):
        value = resolve(value, components, variables)
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError("node reference is not a string or number")
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return str(value)

    vector_fields = (
        "translation", "rotation", "translationoffset", "basetranslation",
        "baserotation", "basetranslationglobal", "baserotationglobal",
        "translationglobal", "basetranslationglobalelastic", "basetranslationglobalrigid",
    )
    for prop in props:
        try:
            if "translation" not in prop or "rotation" not in prop:
                raise ValueError("prop requires translation and rotation")
            ref_id = node_id(prop.get("idref"))
            x_id = node_id(prop.get("idx"))
            y_id = node_id(prop.get("idy"))
            ref, xp, yp = (
                node_positions.get(ref_id),
                node_positions.get(x_id),
                node_positions.get(y_id),
            )
            if ref is None or xp is None or yp is None:
                raise ValueError(f"unresolved prop node frame {ref_id}/{x_id}/{y_id}")
            output = {
                "mesh": prop["mesh"],
                "func": prop.get("func"),
                "refPos": ref,
                "xPos": xp,
                "yPos": yp,
            }
            output_keys = {
                "translationoffset": "translationOffset",
                "basetranslation": "baseTranslation",
                "baserotation": "baseRotation",
                "basetranslationglobal": "baseTranslationGlobal",
                "baserotationglobal": "baseRotationGlobal",
                "translationglobal": "translationGlobal",
            }
            for key in vector_fields:
                vector = resolve(prop.get(key), components, variables)
                if isinstance(vector, (dict, list, tuple)):
                    output[output_keys.get(key, key)] = _vector3(
                        vector, (0.0, 0.0, 0.0), components, variables
                    )
            for key in ("min", "max", "offset", "multiplier"):
                if prop.get(key) is not None:
                    output[key] = _numeric_value(prop[key], components, variables)
            if resolve(prop.get("translationusemeters"), components, variables) is True:
                output["translationUseMeters"] = True
            for key in ("basetranslationglobalelastic", "basetranslationglobalrigid"):
                if key in output:
                    output["baseTranslationGlobal"] = output.pop(key)
            if "baseTranslationGlobal" in output:
                options = dict(inherited_options or {})
                for key, value in prop.items():
                    match = re.fullmatch(r"node(rotate|offset|move)(\d{0,2})", str(key))
                    if match:
                        options[f"node{match.group(1).capitalize()}{match.group(2)}"] = value
                    elif key == "ignorenodeoffset":
                        options["ignoreNodeOffset"] = value
                output["baseTranslationGlobal"], _ = _apply_jbeam_node_transforms(
                    output["baseTranslationGlobal"], (0.0, 0.0, 0.0), options,
                    components, variables,
                )
            resolved.append(output)
        except EXPRESSION_ERRORS as error:
            errors.append(f"{prop.get('mesh', 'prop')}: skipped invalid prop placement ({error})")
    return tuple(resolved), tuple(errors)


def _numeric_value(value, components: dict, variables: dict | None = None) -> float:
    if isinstance(value, str) and value.startswith("$="):
        value = evaluate(value, components, variables)
    value = resolve(value, components, variables)
    if value is None:
        raise ValueError("a JBeam value is missing")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("coordinates must be finite")
    return result


def _vector3(
    value,
    default: tuple[float, float, float],
    components: dict,
    variables: dict | None = None,
) -> tuple[float, float, float]:
    value = resolve(value, components, variables)
    if value is None:
        return default
    if isinstance(value, dict):
        raw = [value.get(axis, default[i]) for i, axis in enumerate(("x", "y", "z"))]
    elif isinstance(value, (list, tuple)) and len(value) >= 3:
        raw = value[:3]
    else:
        raise ValueError("expected three coordinates")
    return tuple(_numeric_value(component, components, variables) for component in raw)


def _quat_from_euler(x: float, y: float, z: float) -> tuple[float, float, float, float]:
    x, y, z = x * 0.5, y * 0.5, z * 0.5
    sx, cx = math.sin(x), math.cos(x)
    sy, cy = math.sin(y), math.cos(y)
    sz, cz = math.sin(z), math.cos(z)
    return (
        cz * sx * cy - sz * cx * sy,
        cz * cx * sy + sz * sx * cy,
        sz * cx * cy + cz * sx * sy,
        cz * cx * cy - sz * sx * sy,
    )


def _quat_multiply(
    left: tuple[float, float, float, float],
    right: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    lx, ly, lz, lw = left
    rx, ry, rz, rw = right
    return (
        lw * rx + lx * rw + ly * rz - lz * ry,
        lw * ry - lx * rz + ly * rw + lz * rx,
        lw * rz + lx * ry - ly * rx + lz * rw,
        lw * rw - lx * rx - ly * ry - lz * rz,
    )


def _quat_rotate(
    quaternion: tuple[float, float, float, float],
    vector: tuple[float, float, float],
) -> tuple[float, float, float]:
    qx, qy, qz, qw = quaternion
    vx, vy, vz = vector
    uv = (qy * vz - qz * vy, qz * vx - qx * vz, qx * vy - qy * vx)
    uuv = (
        qy * uv[2] - qz * uv[1],
        qz * uv[0] - qx * uv[2],
        qx * uv[1] - qy * uv[0],
    )
    return tuple(
        value + 2.0 * (double_cross - qw * cross)
        for value, cross, double_cross in zip(vector, uv, uuv)
    )


def _quat_to_euler(
    quaternion: tuple[float, float, float, float],
) -> tuple[float, float, float]:
    x, y, z, w = quaternion
    xx, yy, zz, ww = x * x, y * y, z * z, w * w
    cxsy, cxcy = 2.0 * (w * y - x * z), ww - xx - yy + zz
    cx = math.sqrt(cxsy * cxsy + cxcy * cxcy)
    ex = math.atan2(2.0 * (y * z + w * x), cx)
    if cx < 1e-7:
        return ex, 0.0, math.atan2(2.0 * (x * y + w * z), ww + xx - yy - zz)
    return (
        ex,
        math.atan2(cxsy, cxcy),
        math.atan2(2.0 * (w * z - x * y), ww - xx + yy - zz),
    )


def _apply_jbeam_node_transforms(
    position: tuple[float, float, float],
    rotation: tuple[float, float, float],
    options: dict,
    components: dict,
    variables: dict | None = None,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    node_rotations: dict[int, tuple[float, float, float, float]] = {}
    node_offsets: dict[int, tuple[float, float, float]] = {}
    node_moves: dict[int, tuple[float, float, float]] = {}
    pivots: dict[int, tuple[float, float, float]] = {}
    ignore_node_offset = bool(options.get("ignoreNodeOffset"))

    for key, value in options.items():
        match = isinstance(key, str) and re.fullmatch(r"node(Rotate|Offset|Move)(\d{0,2})", key)
        if not match:
            continue
        value = resolve(value, components, variables)
        if not isinstance(value, dict) or not all(axis in value for axis in ("x", "y", "z")):
            continue
        kind, index_text = match.groups()
        index = int(index_text) if index_text else 0
        try:
            vector = _vector3(value, (0.0, 0.0, 0.0), components, variables)
        except EXPRESSION_ERRORS:
            continue
        if kind == "Rotate":
            node_rotations[index] = _quat_from_euler(*(
                math.radians(-coordinate) for coordinate in vector
            ))
            pivots[index] = tuple(
                _numeric_value(value.get(axis, 0.0), components, variables)
                for axis in ("px", "py", "pz")
            )
        elif kind == "Offset" and not ignore_node_offset:
            node_offsets[index] = vector
        elif kind == "Move":
            node_moves[index] = vector

    if not node_rotations and not node_offsets and not node_moves:
        return position, rotation

    total_position = [0.0, 0.0, 0.0]
    combined_rotation = (0.0, 0.0, 0.0, 1.0)
    position_x_sign = (position[0] > 0.0) - (position[0] < 0.0)
    for index in sorted(node_rotations.keys() | node_offsets.keys() | node_moves.keys()):
        node_rotation = node_rotations.get(index)
        if node_rotation is not None:
            pivot = pivots[index]
            rotated_pivot = _quat_rotate(node_rotation, pivot)
            pivot_translation = tuple(a - b for a, b in zip(pivot, rotated_pivot))
            pivot_translation = _quat_rotate(combined_rotation, pivot_translation)
            total_position = [a + b for a, b in zip(total_position, pivot_translation)]
            combined_rotation = _quat_multiply(node_rotation, combined_rotation)

        node_offset = node_offsets.get(index)
        if node_offset is not None:
            offset = _quat_rotate(
                combined_rotation,
                (position_x_sign * node_offset[0], node_offset[1], node_offset[2]),
            )
            total_position = [a + b for a, b in zip(total_position, offset)]

        node_move = node_moves.get(index)
        if node_move is not None:
            move = _quat_rotate(combined_rotation, node_move)
            total_position = [a + b for a, b in zip(total_position, move)]

    if node_rotations:
        rotated_position = _quat_rotate(combined_rotation, position)
        position = tuple(a + b for a, b in zip(rotated_position, total_position))
        flexbody_rotation = _quat_from_euler(*(
            math.radians(-coordinate) for coordinate in rotation
        ))
        combined_flexbody_rotation = _quat_multiply(combined_rotation, flexbody_rotation)
        euler = _quat_to_euler(combined_flexbody_rotation)
        rotation = tuple(-math.degrees(coordinate) for coordinate in euler)
    else:
        position = tuple(a + b for a, b in zip(position, total_position))
    return position, rotation


def jbeam_node_positions(
    rows,
    components: dict | None = None,
    variables: dict | None = None,
    inherited_options: dict | None = None,
    groups: dict | None = None,
) -> dict[str, tuple[float, float, float]]:
    if not rows:
        return {}
    header = rows[0]
    if not isinstance(header, list):
        return {}
    columns = {
        str(name).casefold().rstrip(":"): index
        for index, name in enumerate(header)
        if isinstance(name, str)
    }
    id_index = columns.get("id")
    axis_indices = tuple(columns.get(f"pos{axis}") for axis in ("x", "y", "z"))
    if id_index is None or any(index is None for index in axis_indices):
        return {}

    positions = {}
    for row in rows[1:]:
        if not isinstance(row, list) or len(row) <= max((id_index, *axis_indices)):
            continue
        node_id = resolve(row[id_index], components, variables)
        if not isinstance(node_id, str) or not node_id or node_id == "id":
            continue
        if _row_is_disabled(row, components or {}, [], variables, inherited_options):
            continue
        try:
            position = tuple(
                _numeric_value(row[index], components or {}, variables)
                for index in axis_indices
            )
            options = dict(inherited_options or {})
            options.update(_row_options(row))
            position, _ = _apply_jbeam_node_transforms(
                position, (0.0, 0.0, 0.0), options,
                components or {}, variables,
            )
        except EXPRESSION_ERRORS:
            continue
        positions[node_id] = position
        if groups is not None:
            groups[node_id] = group_names(options.get("group"), components, variables)
    return positions


def group_names(groups, components: dict | None = None, variables: dict | None = None) -> list:
    if isinstance(groups, str):
        groups = (groups,)
    if not isinstance(groups, (list, tuple)):
        return []
    names = (resolve(group, components, variables) for group in groups)
    return [name for name in names if isinstance(name, str)]


def wheel_node_groups(rows, components: dict | None = None, variables: dict | None = None) -> set:
    if not rows or not isinstance(rows[0], list):
        return set()
    columns = {index: name for index, name in enumerate(rows[0]) if isinstance(name, str)}
    found: set = set()
    for row in rows[1:]:
        if _row_is_disabled(row, components or {}, [], variables):
            continue
        cells = {**_row_options(row), **{name: row[index] for index, name in columns.items()
                                         if index < len(row)}}
        for name, value in cells.items():
            if str(name).casefold().strip("[]:").endswith("group"):
                found.update(group_names(value, components, variables))
    return found


def wheel_group_positions(
    rows,
    node_positions: dict[str, tuple[float, float, float]],
    components: dict | None = None,
    variables: dict | None = None,
    swap_nodes: bool = False,
    pressure_wheel: bool = False,
) -> dict[str, tuple[float, float, float]]:
    if not rows or not isinstance(rows[0], list):
        return {}
    components = components or {}
    variables = variables or {}
    columns = {
        str(name).casefold().rstrip(":"): index
        for index, name in enumerate(rows[0])
        if isinstance(name, str)
    }
    group_indices = tuple(
        index for index in (columns.get("hubgroup"), columns.get("group"))
        if index is not None
    )
    node_indices = (columns.get("node1"), columns.get("node2"))
    if not group_indices or any(index is None for index in node_indices):
        return {}

    def numeric(row, key, default):
        options = {
            str(name).casefold().rstrip(":"): value
            for name, value in _row_options(row).items()
        }
        index = columns.get(key)
        value = row[index] if index is not None and index < len(row) else options.get(key)
        if value is None:
            return default
        try:
            return _numeric_value(value, components, variables)
        except EXPRESSION_ERRORS:
            return default

    positions = {}
    for row in rows[1:]:
        if not isinstance(row, list):
            continue
        if any(index >= len(row) for index in (*group_indices, *node_indices)):
            continue
        first = node_positions.get(row[node_indices[0]])
        second = node_positions.get(row[node_indices[1]])
        if first is None or second is None:
            continue
        if swap_nodes and first[2] > second[2]:
            first, second = second, first
        axis = tuple(b - a for a, b in zip(first, second))
        axis_length = math.sqrt(sum(value * value for value in axis))
        if axis_length <= 1e-9:
            continue
        axis = tuple(value / axis_length for value in axis)
        midpoint = tuple((a + b) / 2 for a, b in zip(first, second))
        if pressure_wheel:
            offset_from_node = numeric(row, "offsetfromnode", 0.0)
            hub_width = numeric(row, "hubwidth", axis_length)
            if offset_from_node == 1:
                midpoint = tuple(
                    a + 0.5 * hub_width * direction for a, direction in zip(first, axis)
                )
            elif offset_from_node == 2:
                midpoint = tuple(
                    b - 0.5 * hub_width * direction for b, direction in zip(second, axis)
                )
        wheel_offset = numeric(row, "wheeloffset", 0.0)
        midpoint = tuple(
            coordinate + wheel_offset * direction
            for coordinate, direction in zip(midpoint, axis)
        )
        for index in group_indices:
            group = row[index]
            if isinstance(group, str) and group:
                positions[group] = midpoint
    return positions


def wheel_anchor_group(
    groups: tuple[str, ...],
    group_positions: dict[str, tuple[float, float, float]],
) -> str | None:
    for group in groups:
        if group in group_positions:
            return group
    for group in groups:
        folded = group.casefold()
        if folded.startswith("wheelhub_"):
            candidate = "wheel_" + group[len("wheelhub_"):]
        elif "_hub_" in folded:
            candidate = "wheel_" + group[folded.rfind("_hub_") + len("_hub_"):]
        else:
            continue
        if candidate in group_positions:
            return candidate
    return None


def flexbody_group_names(groups, variables: dict | None = None) -> tuple[str, ...]:
    return tuple(name for name in group_names(groups, None, variables) if name)


def flexbody_placements(
    rows,
    components: dict | None = None,
    group_positions: dict[str, tuple[float, float, float]] | None = None,
    variables: dict | None = None,
    inherited_options: dict | None = None,
) -> tuple[dict[str, tuple[FlexbodyPlacement, ...]], tuple[str, ...]]:
    placements: dict[str, list[FlexbodyPlacement]] = {}
    errors: list[str] = []
    components = components or {}
    group_positions = group_positions or {}
    as_authored: set[str] = set()
    for row in _rows(list(rows) if isinstance(rows, tuple) else rows):
        mesh = row[0]
        if not isinstance(mesh, str) or mesh in ("mesh", "func") or not mesh:
            continue
        options = {key: value for key, value in {**(inherited_options or {}), **_row_options(row)}.items()
                   if value != ""}
        keys = {str(key).casefold(): key for key in options}
        groups = row[1] if len(row) > 1 else ()
        resolved_groups = flexbody_group_names(groups, variables)
        anchor_groups = tuple(dict.fromkeys(
            candidate
            for group in resolved_groups
            for candidate in (
                group if group in group_positions
                else wheel_anchor_group((group,), group_positions),
            )
            if candidate is not None
        ))
        anchor_group = anchor_groups[0] if anchor_groups else None
        anchor = group_positions.get(anchor_group)
        position_key = keys.get("pos", keys.get("position"))
        has_node_transform = any(
            isinstance(key, str)
            and re.fullmatch(r"node(?:Rotate|Offset|Move)\d{0,2}", key)
            for key in options
        )
        has_authored_transform = bool(
            keys.keys() & {"pos", "position", "rot", "rotation", "scale"}
        )
        if (
            (anchor is None or GAME_FORMULA)
            and not has_authored_transform
            and not has_node_transform
        ):
            as_authored.add(mesh)
            continue
        rotation_key = keys.get("rot", keys.get("rotation"))
        try:
            position = _vector3(
                options.get(position_key),
                (0.0, 0.0, 0.0), components, variables,
            )
            rotation = _vector3(
                options.get(rotation_key) if rotation_key is not None else None,
                (0.0, 0.0, 0.0),
                components, variables,
            )
            scale = _vector3(
                options.get(keys.get("scale")),
                (1.0, 1.0, 1.0), components, variables,
            )
            if anchor is not None and position_key is None and not GAME_FORMULA:
                position = anchor
            position, rotation = _apply_jbeam_node_transforms(
                position, rotation, options, components, variables,
            )
        except EXPRESSION_ERRORS as e:
            if anchor is None:
                errors.append(f"{mesh}: ignored invalid flexbody placement ({e})")
                continue
            try:
                position = anchor
                try:
                    rotation = _vector3(
                        options.get(rotation_key) if rotation_key is not None else None,
                        (0.0, 0.0, 0.0), components, variables,
                    )
                except (TypeError, ValueError):
                    rotation = (0.0, 0.0, 0.0)
                try:
                    scale = _vector3(
                        options.get(keys.get("scale")),
                        (1.0, 1.0, 1.0), components, variables,
                    )
                except (TypeError, ValueError):
                    scale = (1.0, 1.0, 1.0)
                position, rotation = _apply_jbeam_node_transforms(
                    position, rotation, options, components, variables,
                )
            except EXPRESSION_ERRORS as fallback_error:
                errors.append(
                    f"{mesh}: ignored invalid flexbody placement ({e}); "
                    f"wheel-group fallback failed ({fallback_error})"
                )
                continue
            errors.append(
                f"{mesh}: invalid flexbody placement ({e}); used wheel-group anchor "
                f"{anchor_group!r}"
            )
        placement = FlexbodyPlacement(
            position,
            rotation,
            scale,
            position_from_anchor=anchor is not None and position_key is None and not GAME_FORMULA,
            node_transform_only=has_node_transform and not has_authored_transform,
            wheel_anchored=anchor is not None,
            anchor_groups=anchor_groups,
            transformed=True,
        )
        placements.setdefault(mesh, []).append(placement)
    if GAME_FORMULA:
        for mesh in as_authored & placements.keys():
            placements[mesh].insert(0, FlexbodyPlacement())
    return {
        name: tuple(dict.fromkeys(items))
        for name, items in placements.items()
    }, tuple(errors)


def parts_from_data(vpath: str, data) -> list[PartInfo]:
    out: list[PartInfo] = []
    if not isinstance(data, dict):
        return out
    for name, body in data.items():
        if not isinstance(body, dict):
            continue
        info = body.get("information")
        desc = info.get("name", "") if isinstance(info, dict) and isinstance(info.get("name"), str) else ""
        slot_type = body.get("slotType")
        if isinstance(slot_type, (list, tuple)):
            types = tuple(t for t in slot_type if isinstance(t, str) and t)
            slot_type = types[0] if types else ""
        else:
            types = (slot_type,) if isinstance(slot_type, str) and slot_type else ()
        out.append(PartInfo(
            name=name, file=vpath, description=desc,
            slot_type=slot_type if isinstance(slot_type, str) else "",
            slot_types=types,
            skin_name=_skin_name(body),
            skin_slot=_skin_slot(body),
            default_colors=tuple(body.get(k) for k in ("default_color", "default_color_2", "default_color_3")
                                 if isinstance(body.get(k), str) and body.get(k)),
            plate_format=body.get("licenseplateFormat") if isinstance(body.get("licenseplateFormat"), str) else "",
            slots=_slots(body), meshes=_meshes(body),
            flexbody_rows=tuple(_flexbody_rows(body)),
            prop_rows=tuple(_section_rows(body.get("props"))),
            node_rows=tuple(_section_rows(body.get("nodes"))),
            pressure_wheel_rows=tuple(_section_rows(body.get("pressureWheels"))),
            wheel_rows=tuple(_section_rows(body.get("wheels"))),
            wheel_sections=tuple(
                (section, tuple(_section_rows(body.get(section))))
                for section in _WHEEL_SECTIONS
                if body.get(section)
            ),
            components=body.get("components") if isinstance(body.get("components"), dict) else {},
            variables=_variable_values(body),
            variable_rows=_variable_rows(body.get("variables")),
            slot_type_list=isinstance(body.get("slotType"), (list, tuple)),
            left_options={
                section: options for section in ("flexbodies", "props", "nodes")
                if (options := _left_options(body.get(section)))
            },
            glow_off=_glow_off(body),
        ))
    return out


@dataclass
class VehicleIndex:
    parts: dict[str, PartInfo] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    files: int = 0
    part_variables: dict[str, dict] = field(default_factory=dict)
    part_transform_options: dict[str, dict] = field(default_factory=dict)
    part_slot_chains: dict[str, tuple[str, ...]] = field(default_factory=dict)
    components: dict = field(default_factory=dict)
    instance_originals: dict = field(default_factory=dict)
    seen_files: set = field(default_factory=set)
    own_files: frozenset = frozenset()
    added: int = 0

    def size(self) -> int:
        return self.added + sum(1 for part in self.instance_originals.values() if part is None)

    def main_part(self) -> str:
        if isinstance(self.parts, _OwnParts):
            name = self.parts.only_main_part()
            if name:
                return name
        for p in self.parts.values():
            if p.slot_type == "main":
                return p.name
        return ""


_FILE_CACHE: dict[tuple, list[PartInfo]] = {}

_DEFINES = re.compile(rb'"(?=[\s,]*+(?::[\s,]*+[{/]|/))')


class _Texts:

    def __init__(self, files: list):
        self._bytes = b"".join(files)
        self._ends = np.cumsum(np.fromiter(map(len, files), np.int64, len(files)))
        letters = np.frombuffer(self._bytes, np.uint8)
        marks = np.flatnonzero(letters == 34)
        marks = marks.astype(np.int32 if len(letters) < 1 << 31 else np.int64)
        self._starts = marks[:-1] + 1
        sizes = np.minimum(np.diff(marks) - 1, 255).astype(np.uint16)
        self._kinds = sizes << 8 | letters[marks[1:] - 1]

    def __getitem__(self, number: int) -> bytes:
        return self._bytes[self._ends[number - 1] if number else 0:self._ends[number]]

    def mentioning(self, names, defining: bool = False) -> set:
        if any(b'"' in name for name in names):
            texts = [b'"' + name + b'"' for name in names]
            return {i for i in range(len(self._ends)) if any(text in self[i] for text in texts)}
        wanted = {name: min(len(name), 255) for name in names if name}
        letters = np.frombuffer(self._bytes, np.uint8)
        kinds = np.zeros(1 << 16, bool)
        kinds[[size << 8 | name[-1] for name, size in wanted.items()]] = True
        found = np.flatnonzero(kinds[self._kinds])
        starts, sizes = self._starts[found], self._kinds[found] >> 8
        kinds[:] = False
        kinds[[size << 8 | name[size >> 1] for name, size in wanted.items()]] = True
        found = np.flatnonzero(kinds[sizes << 8 | letters[starts + (sizes >> 1)]])
        starts = starts[found]
        numbers = np.searchsorted(self._ends, starts, side="right")
        out = set()
        for number, start in zip(numbers.tolist(), starts.tolist()):
            if number in out:
                continue
            end = self._bytes.find(b'"', start)
            if (self._bytes[start:end] in wanted and end < self._ends[number]
                    and (not defining or _DEFINES.match(self._bytes, end))):
                out.add(number)
        return out


_TEXTS: dict[tuple, tuple] = {}
_TEXTS_LOCK = threading.Lock()


_BUNDLES: dict[str, dict] = {}
_DIRTY: set = set()
_BUNDLE_LOCK = threading.RLock()


def _defined(raw: bytes) -> set:
    names = set()
    for close in _DEFINES.finditer(raw):
        end = close.start()
        begin = raw.rfind(b'"', 0, end) + 1
        if begin:
            names.add(raw[begin:end])
    return names


class _Definitions:

    def __init__(self, files: list, raws: list):
        self.stamps = {stamp for (_vpath, stamp), raw in zip(files, raws) if raw is not None}
        self._names: dict[bytes, list] = {}
        for (_vpath, stamp), raw in zip(files, raws):
            for name in _defined(raw or b""):
                self._names.setdefault(name, []).append(stamp)

    def defining(self, names) -> set:
        return {stamp for name in names for stamp in self._names.get(name.encode("utf-8"), ())}


_COMMON = _Definitions([], [])


def _quoted(raw: bytes) -> bytes:
    names = _defined(raw)
    return b"".join(b'"' + text + (b'":{' if text in names else b'"')
                    for text in sorted(set(raw.split(b'"')[1:-1])))


def _bundle_path(root: str) -> str:
    from . import disk_cache
    sig = disk_cache.code_signature(sys.modules[__name__])
    return disk_cache.path_for("jbeam", disk_cache.key_for("jbeam", 3, os.path.normcase(root), sig), ".bin")


def _read_bundle(path: str) -> dict:
    with open(path, "rb") as f:
        blob = f.read()
    cut = blob.index(b"\n")
    header = json.loads(blob[:cut])
    base = cut + 1
    bundle = {}
    for low, (version, texts, offset, length) in header.items():
        data = blob[base + offset: base + offset + length] if length >= 0 else None
        if data is not None and len(data) != length:
            raise ValueError("truncated")
        bundle[low] = [version, texts, data]
    return bundle


def _bundle(root: str) -> dict:
    with _BUNDLE_LOCK:
        bundle = _BUNDLES.get(root)
        if bundle is None:
            bundle = {}
            try:
                path = _bundle_path(root)
                if os.path.isfile(path):
                    bundle = _read_bundle(path)
                    from . import disk_cache
                    disk_cache.touch(path)
            except Exception as e:
                print(f"[DEBUG] jbeam cache unreadable, reading the files again: {type(e).__name__}: {e}")
                bundle = {}
            _BUNDLES[root] = bundle
        return bundle


def _entry(root: str, low: str, version: list):
    entry = _bundle(root).get(low)
    if version and isinstance(entry, list) and len(entry) == 3 and entry[0] == version:
        return entry
    return None


def _decoded(blob):
    if blob is None:
        return None
    try:
        return json.loads(blob)
    except ValueError:
        return None


def _store(root: str, low: str, version: list, texts, data) -> None:
    from . import disk_cache
    if not version or not disk_cache.enabled():
        return
    try:
        blob = json.dumps(data, separators=(",", ":")).encode("ascii") if data is not None else None
    except (TypeError, ValueError):
        blob = None
    with _BUNDLE_LOCK:
        old = _entry(root, low, version)
        if blob is None and old is not None:
            blob = old[2]
        _bundle(root)[low] = [version, texts, blob]
        _DIRTY.add(root)


def _flush_soon() -> None:
    if _DIRTY:
        from . import disk_cache
        disk_cache.later("jbeam", flush_disk_cache)


def flush_disk_cache() -> None:
    from . import disk_cache
    if not disk_cache.enabled():
        return
    with _BUNDLE_LOCK:
        todo = [(root, list(_BUNDLES.get(root, {}).items())) for root in _DIRTY]
        _DIRTY.clear()
    jobs = []
    for root, entries in todo:
        header, parts, offset = {}, [], 0
        for low, entry in entries:
            version, texts, data = entry
            if not isinstance(texts, str):
                raw = texts if isinstance(texts, bytes) else texts[0][texts[1]]
                texts = entry[1] = _quoted(raw).decode("latin-1")
            length = len(data) if data is not None else -1
            header[low] = [version, texts, offset, length]
            if data is not None:
                parts.append(data)
                offset += length
        jobs.append((_bundle_path(root), json.dumps(header, separators=(",", ":")).encode("ascii"), parts))
    for path, head, parts in jobs:
        def write(f, head=head, parts=parts):
            f.write(head)
            f.write(b"\n")
            for part in parts:
                f.write(part)
        try:
            disk_cache.write_atomic(path, write)
        except Exception as e:
            print(f"[DEBUG] jbeam cache: not stored: {type(e).__name__}: {e}")


def _version(vfs, vpath: str) -> list:
    get_version = getattr(vfs, "version", None)
    return get_version(vpath) if get_version is not None else []


def _stamped(vfs, vpaths: list) -> list:
    stamps = getattr(vfs, "stamps", None)
    return list(zip(vpaths, stamps(vpaths) if stamps else map(vfs.stamp, vpaths)))


def _make_searchable(vfs, files: list) -> None:
    from . import disk_cache
    with _TEXTS_LOCK:
        known, unknown = [], []
        for vpath, stamp in files:
            if stamp in _TEXTS:
                continue
            entry = _entry(stamp[0], stamp[2], _version(vfs, vpath)) if _bundle(stamp[0]) else None
            if entry is not None and isinstance(entry[1], str):
                known.append((vpath, stamp, entry[1]))
            else:
                unknown.append((vpath, stamp))
        if known:
            texts = _Texts([text.encode("latin-1") for _vpath, _stamp, text in known])
            for number, (_vpath, stamp, _text) in enumerate(known):
                _TEXTS[stamp] = (texts, number, False)
        if unknown:
            read_many = getattr(vfs, "read_many", None)
            names = [vpath for vpath, _stamp in unknown]
            raws = read_many(names) if read_many else [vfs.read(vpath) for vpath in names]
            texts = _Texts([raw or b"" for raw in raws])
            keep = disk_cache.enabled()
            for number, ((vpath, stamp), raw) in enumerate(zip(unknown, raws)):
                _TEXTS[stamp] = (texts, number, True) if raw is not None else None
                if keep and raw is not None:
                    _store(stamp[0], stamp[2], _version(vfs, vpath), (texts, number), None)


def _mentioning(files: list, only_names, defining: bool) -> set:
    names = [name.encode("utf-8") for name in only_names]
    out: set = set()
    groups: dict = {}
    for _vpath, stamp in files:
        place = _TEXTS[stamp]
        if place is None:
            out.add(stamp)
        else:
            groups.setdefault(id(place[0]), (place[0], {}))[1][place[1]] = stamp
    for texts, stamps in groups.values():
        out.update(stamps[number] for number in texts.mentioning(names, defining) if number in stamps)
    return out


def _file_data(vfs, vpath: str, stamp: tuple, raw: bytes | None = None):
    root, low, version = stamp[0], stamp[2], _version(vfs, vpath)
    entry = _entry(root, low, version)
    data = _decoded(entry[2]) if entry is not None else None
    if data is None:
        texts, number, whole = _TEXTS.get(stamp) or (None, 0, False)
        if raw is None and whole:
            raw = texts[number]
        if raw is None or not getattr(vfs, "intact", lambda *_: True)(vpath, raw):
            raw = vfs.read(vpath)
        data = parse_loose_json(decode_bytes(raw))
        _store(root, low, version, raw, data)
    return data


def _is_unread(vfs, vpath: str, stamp: tuple) -> bool:
    if stamp in _FILE_CACHE or _TEXTS.get(stamp):
        return False
    entry = _entry(stamp[0], stamp[2], _version(vfs, vpath))
    return entry is None or entry[2] is None


def _file_parts(vfs, vpath: str, stamp: tuple, index: VehicleIndex, raw: bytes | None = None) -> list:
    parts = _FILE_CACHE.get(stamp)
    if parts is None:
        try:
            parts = parts_from_data(vpath, _file_data(vfs, vpath, stamp, raw))
        except (ValueError, OSError, KeyError, RuntimeError, zipfile.BadZipFile) as e:
            index.errors.append(f"{vpath}: {e}")
            parts = []
        _FILE_CACHE[stamp] = parts
    index.files += 1
    return parts


def _load_files(vfs, vpaths: list, index: VehicleIndex, only_names, defining: bool = False) -> None:
    files = unknown = _stamped(vfs, vpaths)
    mentioned: set = set()
    if defining and not any('"' in name for name in only_names):
        mentioned = _COMMON.defining(only_names)
        unknown = [file for file in files if file[1] not in _COMMON.stamps]
    if unknown:
        _make_searchable(vfs, unknown)
        mentioned |= _mentioning(unknown, only_names, defining)
    files = [file for file in files if file[1] in mentioned]
    ahead = [vpath for vpath, stamp in files if _is_unread(vfs, vpath, stamp)]
    if ahead and hasattr(vfs, "read_ahead"):
        vfs.read_ahead(ahead)
    for vpath, stamp in files:
        index.seen_files.add(vpath.lower())
        for part in _file_parts(vfs, vpath, stamp, index):
            known = index.parts.get(part.name)
            if known is None:
                index.added += 1
            elif known.file.lower() in index.own_files:
                continue
            index.parts[part.name] = part
    if ahead and hasattr(vfs, "forget_ahead"):
        vfs.forget_ahead(ahead)


_PART_BODY = re.compile(rb":[\s,]*+[{/]")
_IN_FRONT = b" \t\r\n\f\v,"
_PLACES: dict[tuple, tuple] = {}


def _part_places(raws: list) -> tuple:
    names: dict = {}
    unclear = []
    for number, raw in enumerate(raws):
        clear = raw is not None
        for found in _PART_BODY.finditer(raw or b""):
            end = found.start()
            if raw[end - 1:end] != b'"':
                end = len(raw[:end].rstrip(_IN_FRONT))
                if raw[end - 1:end] != b'"':
                    clear = False
                    continue
            name = raw[raw.rfind(b'"', 0, end - 1) + 1:end - 1]
            if b"\\" in name:
                clear = False
            names.setdefault(name.decode("utf-8", errors="replace"), []).append(number)
        if not clear:
            unclear.append(number)
    return names, unclear


class _OwnParts(dict):

    def __init__(self, vfs, files: list, index: VehicleIndex):
        super().__init__()
        self._vfs, self._index = vfs, index
        self._files = files
        self._raws: list = []
        self._absent: set = set()
        key = tuple(stamp for _vpath, stamp in files)
        places = _PLACES.get(key)
        if places is None:
            self._raws = self._read_all()
            places = _part_places(self._raws)
            while len(_PLACES) >= 8:
                _PLACES.pop(next(iter(_PLACES)), None)
            _PLACES[key] = places
        self._names, self._unclear = places

    def _read_all(self) -> list:
        names = [vpath for vpath, _stamp in self._files]
        read_many = getattr(self._vfs, "read_many", None)
        return read_many(names) if read_many else [self._vfs.read(vpath) for vpath in names]

    def _parts_in(self, number: int) -> list:
        vpath, stamp = self._files[number]
        return _file_parts(self._vfs, vpath, stamp, self._index,
                           self._raws[number] if self._raws else None)

    def _complete(self) -> None:
        if self._files is None:
            return
        put_in = dict(super().items())
        if not self._raws and any(stamp not in _FILE_CACHE for _vpath, stamp in self._files):
            self._raws = self._read_all()
        parts = [part for number in range(len(self._files)) for part in self._parts_in(number)]
        self._files, self._raws = None, []
        super().clear()
        for part in parts:
            self[part.name] = part
        self.update(put_in)

    def only_main_part(self) -> str:
        if self._files is None:
            return ""
        raws = self._raws or self._read_all()
        names = {part.name for number, raw in enumerate(raws)
                 if number in self._unclear or b'"main"' in (raw or b"")
                 for part in self._parts_in(number)
                 if part.slot_type == "main" and self.get(part.name).slot_type == "main"}
        return names.pop() if len(names) == 1 else ""

    def get(self, name, default=None):
        part = super().get(name)
        if part is None and self._files is not None and name not in self._absent:
            for number in sorted({*self._names.get(name, ()), *self._unclear}, reverse=True):
                part = next((p for p in self._parts_in(number) if p.name == name), None)
                if part is not None:
                    self[name] = part
                    break
            else:
                self._absent.add(name)
        return default if part is None else part

    def __getitem__(self, name):
        part = self.get(name)
        if part is None:
            raise KeyError(name)
        return part

    def __contains__(self, name) -> bool:
        return self.get(name) is not None

    def setdefault(self, name, default=None):
        part = self.get(name)
        if part is None:
            part = self[name] = default
        return part

    def __iter__(self):
        self._complete()
        return super().__iter__()

    def __len__(self) -> int:
        self._complete()
        return super().__len__()

    def keys(self):
        self._complete()
        return super().keys()

    def values(self):
        self._complete()
        return super().values()

    def items(self):
        self._complete()
        return super().items()


def build_part_index(vfs, carid: str, only_names=None) -> VehicleIndex:
    index = VehicleIndex()
    seen: dict[str, str] = {}
    for prefix in (f"vehicles/{carid}/", f"vehicles/common/{carid}/"):
        for vpath in vfs.files(prefix, ".jbeam"):
            seen.setdefault(vpath.lower(), vpath)
    if only_names is not None:
        _load_files(vfs, list(seen.values()), index, only_names)
    else:
        index.seen_files.update(seen)
        index.own_files = frozenset(seen)
        index.parts = _OwnParts(vfs, _stamped(vfs, list(seen.values())), index)
    _flush_soon()
    return index


_SHARED_DIRS = ("vehicles/common/",)


def _common_files(vfs) -> list:
    return _stamped(vfs, [vpath for prefix in _SHARED_DIRS for vpath in vfs.files(prefix, ".jbeam")])


def index_common(vfs) -> None:
    global _COMMON
    files = _common_files(vfs)
    _COMMON = _Definitions(files, vfs.read_many([vpath for vpath, _stamp in files]))


def common_is_indexed() -> bool:
    return bool(_COMMON.stamps)


def read_common_ahead(vfs) -> None:
    _make_searchable(vfs, _common_files(vfs))


def add_common_parts(
    vfs, index: VehicleIndex, only_names, shared_dirs=_SHARED_DIRS, defining: bool = False
) -> None:
    for prefix in shared_dirs:
        _load_files(vfs, [vpath for vpath in vfs.files(prefix, ".jbeam")
                          if vpath.lower() not in index.seen_files], index, only_names, defining)
    _flush_soon()


def part_fits(slot: SlotInfo, part: PartInfo) -> bool:
    if slot.by_name:
        if part.slot_type_list:
            return slot.name not in part.slot_types
        return part.slot_type == slot.name
    types = part.slot_types
    if not any(t in slot.allow_types for t in types):
        return False
    return not (part.slot_type_list and any(t in slot.deny_types for t in types))


def slot_accepts(slot: SlotInfo, part: PartInfo) -> bool:
    types = part.slot_types or ((part.slot_type,) if part.slot_type else ())
    return any(t == slot.name or t in slot.allow_types for t in types)


def dir_of(vpath: str) -> str:
    return posixpath.dirname(vpath) + "/"
