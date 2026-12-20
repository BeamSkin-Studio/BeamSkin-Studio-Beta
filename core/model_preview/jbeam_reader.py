from __future__ import annotations

import ast
import json
import math
import os
import posixpath
import re
from dataclasses import dataclass, field


_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)
_TRAILING = re.compile(r",(\s*[\]}])")
_MISSING = re.compile(r'([\]}"\d])([ \t]*\r?\n\s*)(["\[{\-\d])')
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
    return _TOKEN.sub(lambda m: m.group() if m.group()[0] == '"' else " ", text)


class _Loose:

    def __init__(self, text: str):
        self.s = text
        self.i = 0
        self.n = len(text)

    def _ws(self):
        s, n = self.s, self.n
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n\ufeff,":
                self.i += 1
            elif c == "/" and s.startswith("//", self.i):
                j = s.find("\n", self.i)
                self.i = n if j < 0 else j + 1
            elif c == "/" and s.startswith("/*", self.i):
                j = s.find("*/", self.i + 2)
                self.i = n if j < 0 else j + 2
            else:
                break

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
        s, j = self.s, self.i + 1
        while j < self.n:
            ch = s[j]
            if ch == "\\":
                j += 2
                continue
            if ch == '"':
                break
            j += 1
        else:
            raise ValueError("unterminated string")
        raw = s[self.i:j + 1]
        self.i = j + 1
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
    fixed = _MISSING.sub(r"\1,\2\3", _TRAILING.sub(r"\1", cleaned))
    try:
        return json.loads(fixed, strict=False)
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
        options = {**local, **inline} if (local or inline) else {}
        out.append(cells + [options] if options else cells)
    return out


def _slot_variables(row) -> dict:
    for value in row:
        if not isinstance(value, dict):
            continue
        variables = value.get("variables")
        if isinstance(variables, dict):
            return {key: item for key, item in variables.items() if isinstance(key, str)}
    return {}


def _slot_transform_options(row) -> dict:
    options = {}
    for value in row:
        if not isinstance(value, dict):
            continue
        for key, item in value.items():
            if key == "ignoreNodeOffset" or (
                isinstance(key, str)
                and re.fullmatch(r"node(?:Rotate|Offset|Move)\d{0,2}", key)
            ):
                options[key] = item
    return options


def _slots(body: dict) -> list[SlotInfo]:
    out: list[SlotInfo] = []
    for row in _rows(body.get("slots2")):
        if not isinstance(row[0], str) or row[0] == "name":
            continue
        default = row[3] if len(row) > 3 and isinstance(row[3], str) else ""
        allow = row[1] if len(row) > 1 else ()
        if isinstance(allow, str):
            allow = (allow,)
        allow = tuple(a for a in allow if isinstance(a, str) and a) if isinstance(allow, (list, tuple)) else ()
        out.append(SlotInfo(
            row[0], default, allow, _slot_variables(row), _slot_transform_options(row),
        ))
    for row in _rows(body.get("slots")):
        if not isinstance(row[0], str) or row[0] == "type":
            continue
        default = row[1] if len(row) > 1 and isinstance(row[1], str) else ""
        out.append(SlotInfo(
            row[0], default, variables=_slot_variables(row),
            transform_options=_slot_transform_options(row),
        ))
    return out


def _meshes(body: dict) -> tuple:
    names: list[str] = []
    for row in _section_rows(body.get("flexbodies")):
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


def _component_value(path: str, components: dict) -> bool | int | float | str | None:
    value = components
    for name in path.split("."):
        if not isinstance(value, dict) or name not in value:
            raise ValueError(f"unknown JBeam component '$components.{path}'")
        value = value[name]
    if value is not None and not isinstance(value, (bool, int, float, str)):
        raise ValueError(f"JBeam component '$components.{path}' is not a scalar")
    return value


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


def _eval_numeric(node) -> int | float | str | bool | None:
    if isinstance(node, ast.Expression):
        return _eval_numeric(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str, bool, type(None))):
        return node.value
    if isinstance(node, ast.BinOp):
        left, right = _eval_numeric(node.left), _eval_numeric(node.right)
        if (isinstance(left, bool) or not isinstance(left, (int, float))
                or isinstance(right, bool) or not isinstance(right, (int, float))):
            raise ValueError("arithmetic in JBeam expressions requires numeric values")
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left**right
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            result = None
            for value in node.values:
                result = _eval_numeric(value)
                if not result:
                    return result
            return result
        if isinstance(node.op, ast.Or):
            for value in node.values:
                result = _eval_numeric(value)
                if result:
                    return result
            return result
    if isinstance(node, ast.Compare) and len(node.ops) == len(node.comparators) == 1:
        left, right = _eval_numeric(node.left), _eval_numeric(node.comparators[0])
        operator = node.ops[0]
        if isinstance(operator, ast.Eq):
            return left == right
        if isinstance(operator, ast.NotEq):
            return left != right
        if isinstance(operator, ast.Lt):
            return left < right
        if isinstance(operator, ast.LtE):
            return left <= right
        if isinstance(operator, ast.Gt):
            return left > right
        if isinstance(operator, ast.GtE):
            return left >= right
    if isinstance(node, ast.UnaryOp):
        value = _eval_numeric(node.operand)
        if isinstance(node.op, ast.UAdd):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("unary plus in JBeam expressions requires a numeric value")
            return value
        if isinstance(node.op, ast.USub):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("unary minus in JBeam expressions requires a numeric value")
            return -value
        if isinstance(node.op, ast.Not):
            return not value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id == "case" and len(node.args) >= 2 and not node.keywords:
            selector = _eval_numeric(node.args[0])
            choices = [_eval_numeric(arg) for arg in node.args[1:]]
            if isinstance(selector, bool):
                index = 0 if selector else 1
            elif isinstance(selector, (int, float)):
                index = math.floor(selector) - 1
            else:
                index = len(choices) - 1
            selected = choices[index] if 0 <= index < len(choices) else None
            return choices[-1] if selected is None or selected is False else selected
        if node.func.id == "random" and not node.args and not node.keywords:
            return 0.0
        if node.func.id == "round" and len(node.args) in (1, 2) and not node.keywords:
            value = _eval_numeric(node.args[0])
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("round() in a JBeam expression requires a numeric value")
            digits = 0
            if len(node.args) == 2:
                digits_value = _eval_numeric(node.args[1])
                if isinstance(digits_value, bool) or not isinstance(digits_value, int):
                    raise ValueError("round() precision in a JBeam expression must be an integer")
                digits = digits_value
            return round(value, digits)
    raise ValueError("unsupported operation in JBeam numeric expression")


def _normalize_expression(expression: str) -> str:
    expression = expression.replace("~=", "!=")
    expression = re.sub(r"\bnil\b", "None", expression)
    expression = re.sub(r"\btrue\b", "True", expression)
    return re.sub(r"\bfalse\b", "False", expression)


def _component_expression(expression: str, components: dict, allow_missing: bool) -> str:
    component_pattern = re.compile(r"\$components(?:\.[A-Za-z_]\w*)+")

    def replace_component(match):
        try:
            value = _component_value(match.group()[len("$components."):], components)
        except ValueError as error:
            if allow_missing and str(error).startswith("unknown JBeam component"):
                value = None
            else:
                raise
        return repr(value)

    return _normalize_expression(component_pattern.sub(replace_component, expression))


def _eval_concat(node):
    if isinstance(node, ast.Expression):
        return _eval_concat(node.body)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _eval_concat(node.left), _eval_concat(node.right)
        if isinstance(left, str) or isinstance(right, str):
            return str(left) + str(right)
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            return left + right
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str)):
        return node.value
    return _eval_numeric(node)


def _expression_value(
    expression: str,
    components: dict,
    variables: dict | None = None,
    allow_missing: bool = False,
    resolving: frozenset[str] = frozenset(),
):
    expression = _component_expression(expression, components, allow_missing)
    variables = variables or {}
    variable_pattern = re.compile(r"\$(?!components\b)[A-Za-z_]\w*")

    def replace_variable(match):
        variable = match.group()
        if variable not in variables:
            if allow_missing:
                return "None"
            raise ValueError(f"unknown JBeam variable {variable!r}")
        if variable in resolving:
            raise ValueError(f"cyclic JBeam variable reference {variable!r}")
        value = variables[variable]
        if isinstance(value, str) and value.startswith("$="):
            value = _expression_value(
                value[2:].strip(), components, variables, allow_missing,
                resolving | {variable},
            )
        elif isinstance(value, str) and re.fullmatch(r"\$[A-Za-z_]\w*", value):
            value = _expression_value(
                value, components, variables, allow_missing, resolving | {variable})
        return repr(value)

    expression = variable_pattern.sub(replace_variable, expression)
    if "$" in expression:
        raise ValueError("unsupported variable in JBeam expression")
    if ".." in expression:
        return _eval_concat(ast.parse(re.sub(r"\.\.", "+", expression), mode="eval"))
    return _eval_numeric(ast.parse(expression, mode="eval"))


def _row_options(row) -> dict:
    options = {}
    for value in row[1:]:
        if isinstance(value, dict):
            options.update(value)
    return options


def _row_is_disabled(
    row,
    components: dict,
    errors: list[str],
    variables: dict | None = None,
) -> bool:
    options = _row_options(row)
    disabled = options.get("disable", False)
    if isinstance(disabled, str) and disabled.startswith("$="):
        try:
            disabled = _expression_value(
                disabled[2:].strip(), components, variables, True)
        except (TypeError, ValueError, SyntaxError, ZeroDivisionError) as error:
            errors.append(f"{row[0]}: could not evaluate disable condition ({error})")
            return False
    return bool(disabled)


def _resolve_mesh_name(mesh, components: dict, errors: list[str], variables: dict | None = None):
    if not isinstance(mesh, str) or not mesh.startswith("$="):
        return mesh
    try:
        resolved = _expression_value(mesh[2:].strip(), components, variables, True)
    except (TypeError, ValueError, SyntaxError, ZeroDivisionError) as error:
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
) -> tuple[tuple, tuple[str, ...]]:
    components = components or {}
    variables = variables or {}
    active = []
    errors = []
    for row in _rows(list(rows) if isinstance(rows, tuple) else rows):
        if not isinstance(row[0], str) or row[0] == "mesh":
            active.append(row)
            continue
        if _row_is_disabled(row, components, errors, variables):
            continue
        mesh = _resolve_mesh_name(row[0], components, errors, variables)
        if not mesh:
            continue
        if mesh != row[0]:
            row = [mesh, *row[1:]]
        active.append(row)
    return tuple(active), tuple(errors)


def active_prop_rows(
    rows,
    components: dict | None = None,
    variables: dict | None = None,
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
            break
    active = []
    errors = []
    for row in rows:
        mesh_index = columns.get("mesh", 1)
        if (row[0] == "func" or len(row) <= mesh_index
                or _row_is_disabled(row, components, errors, variables)):
            continue
        mesh = _resolve_mesh_name(row[mesh_index], components, errors, variables)
        if not isinstance(mesh, str) or not mesh:
            continue
        prop = {
            key: row[index]
            for key, index in columns.items()
            if index < len(row) and key != "func"
        }
        prop.update({
            str(key).casefold(): value
            for key, value in _row_options(row).items()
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
        if isinstance(value, str) and value.startswith("$"):
            expression = value[2:].strip() if value.startswith("$=") else value
            value = _expression_value(expression, components, variables, True)
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError("node reference is not a string or number")
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        return str(value)

    vector_fields = (
        "translation", "rotation", "translationoffset", "basetranslation",
        "baserotation", "basetranslationglobal", "baserotationglobal",
        "translationglobal",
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
                if key in prop:
                    output[output_keys.get(key, key)] = _vector3(
                        prop[key], (0.0, 0.0, 0.0), components, variables
                    )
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
        except (TypeError, ValueError, SyntaxError, ZeroDivisionError) as error:
            errors.append(f"{prop.get('mesh', 'prop')}: skipped invalid prop placement ({error})")
    return tuple(resolved), tuple(errors)


def _numeric_value(value, components: dict, variables: dict | None = None,
                   resolving: frozenset[str] = frozenset()) -> float:
    variables = variables or {}

    def variable_value(name: str) -> float:
        if name not in variables:
            raise ValueError(f"unknown JBeam variable {name!r}")
        if name in resolving:
            raise ValueError(f"cyclic JBeam variable reference {name!r}")
        return _numeric_value(variables[name], components, variables, resolving | {name})

    if isinstance(value, str):
        if value.startswith("$="):
            result = _expression_value(
                value[2:].strip(), components, variables, allow_missing=True,
                resolving=resolving,
            )
        elif value.startswith("$"):
            result = variable_value(value)
        else:
            result = float(value)
    else:
        result = float(value)
    if isinstance(result, bool):
        result = float(result)
    elif not isinstance(result, (int, float)):
        raise ValueError("JBeam expression did not produce a number")
    result = float(result)
    if not math.isfinite(result):
        raise ValueError("coordinates must be finite")
    return result


def _vector3(
    value,
    default: tuple[float, float, float],
    components: dict,
    variables: dict | None = None,
) -> tuple[float, float, float]:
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
        value + 2.0 * (qw * cross + double_cross)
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
        if not isinstance(key, str) or not isinstance(value, dict):
            continue
        match = re.fullmatch(r"node(Rotate|Offset|Move)(\d{0,2})", key)
        if match is None or not all(axis in value for axis in ("x", "y", "z")):
            continue
        kind, index_text = match.groups()
        index = int(index_text) if index_text else 0
        vector = _vector3(value, (0.0, 0.0, 0.0), components, variables)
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
        node_id = row[id_index]
        if not isinstance(node_id, str) or not node_id or node_id == "id":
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
        except (TypeError, ValueError, SyntaxError, ZeroDivisionError):
            continue
        positions[node_id] = position
    return positions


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
        except (TypeError, ValueError, SyntaxError, ZeroDivisionError):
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
    variables = variables or {}
    if isinstance(groups, str):
        groups = (groups,)
    if not isinstance(groups, (list, tuple)):
        return ()

    resolved_groups = []
    for group in groups:
        if not isinstance(group, str):
            continue
        value = group
        seen: set[str] = set()
        while isinstance(value, str):
            expression = value[2:].strip() if value.startswith("$=") else value
            match = re.fullmatch(r"\$[A-Za-z_]\w*", expression)
            if match is None:
                value = expression if value.startswith("$=") else value
                break
            variable = match.group()
            if variable in seen or variable not in variables:
                value = ""
                break
            seen.add(variable)
            value = variables[variable]
        if isinstance(value, str) and value:
            resolved_groups.append(value)
    return tuple(resolved_groups)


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
    for row in _rows(list(rows) if isinstance(rows, tuple) else rows):
        mesh = row[0]
        if not isinstance(mesh, str) or mesh in ("mesh", "func") or not mesh:
            continue
        options = dict(inherited_options or {})
        options.update(_row_options(row))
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
        except (TypeError, ValueError) as e:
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
            except (TypeError, ValueError) as fallback_error:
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
        )
        placements.setdefault(mesh, []).append(placement)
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
            flexbody_rows=tuple(_section_rows(body.get("flexbodies"))),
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
    instance_originals: dict = field(default_factory=dict)

    def main_part(self) -> str:
        for p in self.parts.values():
            if p.slot_type == "main":
                return p.name
        return ""


_FILE_CACHE: dict[tuple, list[PartInfo]] = {}


def _load_file(vfs, vpath: str, index: VehicleIndex, only_names=None):
    stamp = vfs.stamp(vpath)
    cached = _FILE_CACHE.get(stamp)
    if cached is None:
        try:
            raw = vfs.read(vpath)
            if only_names is not None and not any(b'"' + n.encode("utf-8") + b'"' in raw for n in only_names):
                return
            data = parse_loose_json(decode_bytes(raw))
            cached = parts_from_data(vpath, data)
        except (ValueError, OSError, KeyError) as e:
            index.errors.append(f"{vpath}: {e}")
            cached = []
        _FILE_CACHE[stamp] = cached
    index.files += 1
    for p in cached:
        index.parts[p.name] = p


def build_part_index(vfs, carid: str, only_names=None) -> VehicleIndex:
    index = VehicleIndex()
    seen: set[str] = set()
    for prefix in (f"vehicles/{carid}/", f"vehicles/common/{carid}/"):
        for vpath in vfs.files(prefix, ".jbeam"):
            if vpath.lower() not in seen:
                seen.add(vpath.lower())
                _load_file(vfs, vpath, index, only_names)
    return index


def add_common_parts(
    vfs, index: VehicleIndex, shared_dirs=("vehicles/common/",), only_names=None
) -> None:
    known = {p.file.lower() for p in index.parts.values()}
    for prefix in shared_dirs:
        for vpath in vfs.files(prefix, ".jbeam"):
            if vpath.lower() not in known:
                _load_file(vfs, vpath, index, only_names)


def slot_accepts(slot: SlotInfo, part: PartInfo) -> bool:
    types = part.slot_types or ((part.slot_type,) if part.slot_type else ())
    return any(t == slot.name or t in slot.allow_types for t in types)


def dir_of(vpath: str) -> str:
    return posixpath.dirname(vpath) + "/"
