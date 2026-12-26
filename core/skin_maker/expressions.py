from __future__ import annotations

import ast
import operator
from functools import lru_cache

import numpy as np

from core.skin_maker import plugin_api as sm


class BadFormula(ValueError):
    pass


def _power(a, b):
    with np.errstate(all="ignore"):
        return np.power(np.asarray(a, np.float32), b)


def _divided(a, b):
    with np.errstate(all="ignore"):
        return np.nan_to_num(np.true_divide(a, b), nan=0.0, posinf=1e9, neginf=-1e9)


def _rest(a, b):
    with np.errstate(all="ignore"):
        return np.nan_to_num(np.mod(np.asarray(a, np.float32), b))


_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: _divided, ast.Mod: _rest,
           ast.FloorDiv: lambda a, b: np.floor(_divided(a, b)), ast.Pow: _power}
_COMPARE = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Eq: operator.eq,
            ast.NotEq: operator.ne}


def _hsv(part):
    return lambda r, g, b: sm.to_hsv(np.stack(np.broadcast_arrays(*(np.asarray(v, np.float32) for v in (r, g, b))), -1))[..., part]


def _quiet(fn):
    def work(*args):
        with np.errstate(all="ignore"):
            return np.nan_to_num(fn(*args))
    return work


FUNCTIONS = {
    "sin": (np.sin, 1, 1), "cos": (np.cos, 1, 1), "tan": (_quiet(np.tan), 1, 1), "asin": (_quiet(np.arcsin), 1, 1),
    "acos": (_quiet(np.arccos), 1, 1), "atan": (np.arctan, 1, 1), "atan2": (np.arctan2, 2, 2),
    "radians": (np.radians, 1, 1), "degrees": (np.degrees, 1, 1), "hypot": (np.hypot, 2, 2),
    "sqrt": (_quiet(np.sqrt), 1, 1), "exp": (_quiet(np.exp), 1, 1), "log": (_quiet(np.log), 1, 1), "pow": (_power, 2, 2),
    "abs": (np.abs, 1, 1), "sign": (np.sign, 1, 1), "floor": (np.floor, 1, 1), "ceil": (np.ceil, 1, 1), "round": (np.round, 1, 1),
    "fract": (lambda a: a - np.floor(a), 1, 1), "mod": (_rest, 2, 2),
    "min": (lambda *a: _folded(np.minimum, a), 2, 8), "max": (lambda *a: _folded(np.maximum, a), 2, 8),
    "clamp": (sm.clamp, 1, 3), "mix": (lambda a, b, t: a + (b - a) * t, 3, 3), "step": (sm.step, 2, 2),
    "smoothstep": (sm.smoothstep, 3, 3), "where": (np.where, 3, 3),
    "luma": (lambda r, g, b: 0.299 * r + 0.587 * g + 0.114 * b, 3, 3),
    "hue": (_hsv(0), 3, 3), "saturation": (_hsv(1), 3, 3), "value": (_hsv(2), 3, 3),
    "random": (sm.random, 2, 3), "noise": (lambda x, y, size=100, seed=0, octaves=4: sm.noise(
        x, y, *(float(np.max(v)) for v in (size, seed, octaves))), 2, 5),
}
CONSTANTS = {"pi": np.pi, "e": np.e}


def _folded(fn, values):
    out = values[0]
    for value in values[1:]:
        out = fn(out, value)
    return out


@lru_cache(maxsize=512)
def _tree(text: str) -> ast.AST:
    try:
        tree = ast.parse(text.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise BadFormula(f"This formula cannot be read: {text}") from None
    if sum(1 for _ in ast.walk(tree)) > 2000:
        raise BadFormula("This formula is too long.")
    return tree


def check(text, names) -> None:
    if isinstance(text, (int, float)):
        return
    if not isinstance(text, str):
        raise BadFormula(f"A formula must be a text or a number, not {text!r}.")
    for node in ast.walk(_tree(text)):
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else ""
            if name not in FUNCTIONS or node.keywords:
                raise BadFormula(f"There is no function “{name or ast.unparse(node.func)}”: {text}")
            _fn, least, most = FUNCTIONS[name]
            if not least <= len(node.args) <= most:
                wanted = least if least == most else f"{least} to {most}"
                raise BadFormula(f"{name}() takes {wanted} values, not {len(node.args)}: {text}")
        elif isinstance(node, ast.Attribute):
            full = f"{node.value.id}.{node.attr}" if isinstance(node.value, ast.Name) else ""
            if full not in names:
                raise BadFormula(f"There is no value “{full or ast.unparse(node)}”: {text}")
        elif isinstance(node, ast.Name):
            if node.id not in names and node.id not in CONSTANTS and node.id not in FUNCTIONS and not any(
                    n.startswith(node.id + ".") for n in names):
                raise BadFormula(f"There is no value “{node.id}”: {text}")
        elif isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float, bool)):
                raise BadFormula(f"Only numbers can be used: {text}")
        elif not isinstance(node, (ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.operator, ast.unaryop,
                                   ast.boolop, ast.cmpop, ast.expr_context)):
            raise BadFormula(f"This cannot be used in a formula: {ast.unparse(node)}")
        elif isinstance(node, (ast.MatMult, ast.LShift, ast.RShift, ast.BitOr, ast.BitXor, ast.BitAnd, ast.Invert, ast.Is,
                               ast.IsNot, ast.In, ast.NotIn)):
            raise BadFormula(f"This sign cannot be used in a formula: {text}")


def evaluate(text, names: dict):
    return float(text) if isinstance(text, (int, float)) else _value(_tree(text), names, text)


def _value(node, names, text):
    kind = type(node)
    if kind is ast.Constant:
        return float(node.value)
    if kind is ast.Name:
        found = names.get(node.id, CONSTANTS.get(node.id))
        if found is None:
            raise BadFormula(f"There is no value “{node.id}”: {text}")
        return found
    if kind is ast.Attribute and isinstance(node.value, ast.Name):
        found = names.get(f"{node.value.id}.{node.attr}")
        if found is None:
            raise BadFormula(f"There is no value “{node.value.id}.{node.attr}”: {text}")
        return found
    if kind is ast.BinOp and type(node.op) in _BINARY:
        return _BINARY[type(node.op)](_value(node.left, names, text), _value(node.right, names, text))
    if kind is ast.UnaryOp:
        value = _value(node.operand, names, text)
        return np.logical_not(value) if isinstance(node.op, ast.Not) else -np.asarray(value, np.float32) if isinstance(
            node.op, ast.USub) else value
    if kind is ast.BoolOp:
        values = [np.asarray(_value(v, names, text)) != 0 for v in node.values]
        return _folded(np.logical_and if isinstance(node.op, ast.And) else np.logical_or, values)
    if kind is ast.Compare:
        left, out = _value(node.left, names, text), None
        for op, right in zip(node.ops, node.comparators):
            if type(op) not in _COMPARE:
                break
            right = _value(right, names, text)
            now = _COMPARE[type(op)](left, right)
            out, left = now if out is None else np.logical_and(out, now), right
        else:
            return out
    if kind is ast.IfExp:
        return np.where(np.asarray(_value(node.test, names, text)) != 0, _value(node.body, names, text),
                        _value(node.orelse, names, text))
    if kind is ast.Call and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and not node.keywords:
        return FUNCTIONS[node.func.id][0](*(_value(a, names, text) for a in node.args))
    raise BadFormula(f"This cannot be used in a formula: {text}")
