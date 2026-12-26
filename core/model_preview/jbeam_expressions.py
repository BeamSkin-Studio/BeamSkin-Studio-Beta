from __future__ import annotations

import ast
import functools
import math
import re

ERRORS = (TypeError, ValueError, SyntaxError, ArithmeticError, RecursionError)

_TOKEN = re.compile(
    r"""(?P<text>"[^"]*"|'[^']*')|\$(?P<var>\w+)|(?P<op>~=|\.\.|\^)"""
    r"""|\.(?P<key>[A-Za-z_]\w*)|\b(?P<word>nil|true|false)\b""")
_LUA_TO_PYTHON = {"~=": "!=", "..": " >> ", "^": "**", "nil": "None", "true": "True", "false": "False"}
_ASSIGNMENT = re.compile(r"[^<>~=]=[^=]")


@functools.lru_cache(maxsize=16384)
def _parsed(expression: str):
    if _ASSIGNMENT.search(expression):
        raise ValueError("assignment in a JBeam expression")

    def replace(match):
        if match["text"]:
            return match["text"]
        if match["var"]:
            return "V_" + match["var"]
        if match["key"]:
            return ".K_" + match["key"]
        return _LUA_TO_PYTHON[match["op"] or match["word"]]

    return ast.parse(f"({_TOKEN.sub(replace, expression)})", mode="eval").body


def _true(value) -> bool:
    return value is not None and value is not False


def _number(value):
    if isinstance(value, str):
        return float(value)
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("arithmetic in a JBeam expression needs numbers")
    return value


def text_of(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return format(value, ".14g")
    return str(value)


def _case(selector, *choices):
    if isinstance(selector, bool):
        index = 0 if selector else 1
    elif isinstance(selector, (int, float)):
        index = math.floor(selector) - 1
    else:
        index = len(choices) - 1
    picked = choices[index] if 0 <= index < len(choices) else None
    return picked if _true(picked) else choices[-1]


def _smoothstep(x):
    x = min(max(x, 0), 1)
    return x * x * (3 - 2 * x)


_FUNCTIONS = {
    "case": _case,
    "round": lambda x, *_: math.floor(x + 0.5),
    "square": lambda x: x * x,
    "clamp": lambda x, low, high: min(max(x, low), high),
    "sign": lambda x: (x > 0) - (x < 0),
    "smoothstep": _smoothstep,
    "random": lambda *limits: limits[0] if len(limits) > 1 else (1 if limits else 0.0),
    "abs": abs, "min": min, "max": max, "pow": pow,
    "log10": math.log10, "fmod": math.fmod, "ldexp": math.ldexp,
    "rad": math.radians, "deg": math.degrees,
    **{name: getattr(math, name) for name in (
        "floor", "ceil", "sqrt", "exp", "log", "sin", "cos", "tan", "asin", "acos", "atan",
        "atan2", "sinh", "cosh", "tanh")},
}
_CONSTANTS = {"pi": math.pi, "huge": math.inf}


class _Evaluation:
    __slots__ = ("components", "variables", "resolving")

    def __init__(self, components, variables, resolving=frozenset()):
        self.components = components
        self.variables = variables
        self.resolving = resolving

    def variable(self, name: str):
        value = self.variables.get(name)
        if isinstance(value, str) and value.startswith("$") and name not in self.resolving:
            return _resolved(value, self.components, self.variables, self.resolving | {name})
        return value

    def value(self, node):
        kind = type(node)
        if kind is ast.Constant:
            return node.value
        if kind is ast.Name:
            if node.id == "V_components":
                return self.components
            if node.id.startswith("V_"):
                return self.variable("$" + node.id[2:])
            return _CONSTANTS.get(node.id)
        if kind is ast.Attribute:
            table = self.value(node.value)
            if not isinstance(table, dict):
                raise ValueError("indexing a value that is no table in a JBeam expression")
            return table.get(node.attr[2:])
        if kind is ast.BinOp:
            left, right = self.value(node.left), self.value(node.right)
            operator = type(node.op)
            if operator is ast.RShift:
                if None in (left, right) or isinstance(left, bool) or isinstance(right, bool):
                    raise ValueError("a text in a JBeam expression is put together from nil")
                return text_of(left) + text_of(right)
            left, right = _number(left), _number(right)
            if operator is ast.Add:
                return left + right
            if operator is ast.Sub:
                return left - right
            if operator is ast.Mult:
                return left * right
            if operator is ast.Div:
                return left / right
            if operator is ast.Mod:
                return left % right
            if operator is ast.Pow:
                return left ** right
        if kind is ast.BoolOp:
            stop = isinstance(node.op, ast.Or)
            for part in node.values:
                result = self.value(part)
                if _true(result) is stop:
                    break
            return result
        if kind is ast.Compare and len(node.ops) == 1:
            left, right = self.value(node.left), self.value(node.comparators[0])
            operator = type(node.ops[0])
            if operator in (ast.Eq, ast.NotEq):
                same = isinstance(left, bool) == isinstance(right, bool) and left == right
                return same is (operator is ast.Eq)
            if not (isinstance(left, str) and isinstance(right, str)) and (
                    isinstance(left, str) or isinstance(right, str)):
                raise ValueError("a JBeam expression compares a text with a number")
            if not isinstance(left, str):
                left, right = _number(left), _number(right)
            if operator is ast.Lt:
                return left < right
            if operator is ast.LtE:
                return left <= right
            if operator is ast.Gt:
                return left > right
            if operator is ast.GtE:
                return left >= right
        if kind is ast.UnaryOp:
            value = self.value(node.operand)
            if isinstance(node.op, ast.Not):
                return not _true(value)
            if isinstance(node.op, ast.USub):
                return -_number(value)
        if kind is ast.Call and not node.keywords and isinstance(node.func, (ast.Name, ast.Attribute)):
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr[2:]
            if name in _FUNCTIONS:
                arguments = [self.value(argument) for argument in node.args]
                if name != "case":
                    arguments = [_number(argument) for argument in arguments]
                return _FUNCTIONS[name](*arguments)
        raise ValueError("unsupported operation in a JBeam expression")


def evaluate(expression: str, components: dict | None = None, variables: dict | None = None):
    if expression.startswith("$="):
        expression = expression[2:]
    return _Evaluation(components or {}, variables or {}).value(_parsed(expression.strip()))


def _resolved(value: str, components: dict, variables: dict, resolving=frozenset()):
    kind = value[1:2]
    if kind == "=":
        try:
            return _Evaluation(components, variables, resolving).value(_parsed(value[2:].strip()))
        except ERRORS:
            return None
    if kind == ".":
        return (f"{text_of(variables.get('$prefix'))}{value[2:]}"
                f"{text_of(variables.get('$suffix'))}")
    if value.startswith("$>>"):
        names = value[3:].split(".")
        found = components if names[0] == "components" else None
        for name in names[1:]:
            found = found.get(name) if isinstance(found, dict) else None
        return found
    if kind in ("+", "<", ">", "*"):
        return value
    return _Evaluation(components, variables, resolving).variable(value)


def resolve(value, components: dict | None = None, variables: dict | None = None):
    if isinstance(value, str) and value.startswith("$"):
        return _resolved(value, components or {}, variables or {})
    return value


def resolve_tree(value, components: dict, variables: dict):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            new_key = resolve(key, components, variables)
            out[key if new_key is None or isinstance(new_key, dict) else new_key] = (
                resolve_tree(item, components, variables))
        return out
    if isinstance(value, (list, tuple)):
        return [resolve_tree(item, components, variables) for item in value]
    return resolve(value, components, variables)


def slot_scope(slot_variables: dict, scope: dict, components: dict) -> dict:
    if not slot_variables:
        return scope
    scope = dict(scope)
    waiting = dict(slot_variables)
    passed = True
    while waiting and passed:
        passed = False
        for name, value in list(waiting.items()):
            if isinstance(value, str) and value.startswith("$"):
                if value[1:2] == "=":
                    try:
                        value = evaluate(value, components, scope)
                    except ERRORS:
                        continue
                elif value[1:2] in ("+", "<", ">"):
                    continue
                else:
                    value = resolve(value, components, scope)
            passed = True
            del waiting[name]
            if value is not None:
                scope[name] = value
    return scope


def variable_values(rows, chosen: dict, components: dict, scope: dict) -> dict:
    values = {}
    for row in rows:
        name = row.get("name")
        if not isinstance(name, str) or row.get("type") != "range":
            continue
        low, high, default = (resolve(row.get(key), components, scope)
                              for key in ("min", "max", "default"))
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (low, high, default)):
            continue
        value = chosen.get(name, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            value = default
        values[name] = min(max(value, min(low, high)), max(low, high))
    return values
