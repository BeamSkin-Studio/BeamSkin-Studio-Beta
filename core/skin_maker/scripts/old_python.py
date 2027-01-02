from __future__ import annotations

import ast
import functools
import importlib
import math
import re
import sys
import types
from typing import Optional

_TOKEN = re.compile(r'''(?P<space>[ \t\f]+|\\\r?\n)|(?P<comment>\#[^\n]*)|(?P<text>(?:[uUbB]?[rR]?|[rR][bB])(?:"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\'|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'))|
(?P<number>0[xX][0-9a-fA-F]+[lL]?|0[bB][01]+[lL]?|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[jJlL]?)|(?P<name>[^\W\d]\w*)|(?P<line>\r?\n)|(?P<sign><>|\*\*=?|//=?|>>=?|<<=?|[-+*/%&|^=!<>]=|.)''', re.S | re.X)
_OPEN, _CLOSE = "([{", ")]}"


def _tokens(source: str) -> list:
    return [[found.lastgroup, found.group()] for found in _TOKEN.finditer(source)]


def _join(tokens: list) -> str:
    return "".join(text for _kind, text in tokens)


def _split(tokens: list, signs: str) -> list:
    parts, depth = [[]], 0
    for token in tokens:
        if token[0] == "sign" and token[1] in _OPEN:
            depth += 1
        elif token[0] == "sign" and token[1] in _CLOSE:
            depth -= 1
        if not depth and token[1] == signs and token[0] in ("sign", "name"):
            parts.append([])
        else:
            parts[-1].append(token)
    return parts


def _bare(tokens: list) -> list:
    start, end = 0, len(tokens)
    while start < end and tokens[start][0] == "space":
        start += 1
    while end > start and tokens[end - 1][0] in ("space", "comment"):
        end -= 1
    return tokens[start:end]


def _statement(tokens: list) -> list:
    at = next((i for i, t in enumerate(tokens) if t[0] != "space"), None)
    if at is None or tokens[at][0] != "name":
        return tokens
    word, before, rest = tokens[at][1], tokens[:at], tokens[at + 1:]
    tail = []
    while rest and rest[-1][0] in ("space", "comment"):
        tail.insert(0, rest.pop())
    inner = _bare(rest)
    if word == "print" and not (inner and inner[0][1] in ("=", ".", "+=")):
        where = ""
        if inner and inner[0][1] == ">>":
            first, *more = _split(inner[1:], ",")
            where, inner = f", file={_join(_bare(first))}", _bare([t for i, part in enumerate(more) for t in ([["sign", ","]] if i else []) + part])
        end = ', end=" "' if inner and inner[-1][1] == "," else ""
        text = _join(inner[:-1] if end else inner)
        return before + [["sign", f"print({text}{where if text else where.lstrip(', ')}{end})"]] + tail
    if word == "exec" and inner and inner[0][1] != "(":
        parts = [_join(_bare(p)) for p in _split(inner, "in")]
        more = ", ".join(_join(_bare(p)) for p in _split(_split(inner, "in")[1], ",")) if len(parts) > 1 else ""
        return before + [["sign", f"exec({parts[0]}{', ' + more if more else ''})"]] + tail
    if word == "raise" and inner:
        parts = [_join(_bare(p)) for p in _split(inner, ",")]
        if len(parts) > 1:
            return before + [["sign", f"raise {parts[0]}({parts[1]})" if parts[1] != "None" else f"raise {parts[0]}"]] + tail
    if word == "except" and inner:
        head, colon, body = inner, None, []
        depth = 0
        for i, token in enumerate(inner):
            depth += (token[1] in _OPEN) - (token[1] in _CLOSE) if token[0] == "sign" else 0
            if not depth and token[1] == ":":
                head, colon, body = inner[:i], token, inner[i + 1:]
                break
        parts = _split(head, ",")
        if len(parts) == 2 and colon:
            return before + [["sign", f"except {_join(_bare(parts[0]))} as {_join(_bare(parts[1]))}:"]] + (_statement(body) if body else []) + tail
    return before + [tokens[at]] + rest + tail


def translated(source: str) -> str:
    source = source.replace("\r\n", "\n").replace("\r", "\n")
    source = re.sub(r"(?m)^[ \t]+", lambda m: m.group().expandtabs(8), source)
    out, line, depth, ticks = [], [], 0, False
    tokens = _tokens(source)

    def end():
        out.extend(_statement(line))
        line.clear()
    for i, (kind, text) in enumerate(tokens):
        if kind == "number":
            if text[-1] in "lL":
                text = text[:-1]
            if re.fullmatch(r"0\d+", text) and text.strip("0"):
                text = f"0o{text.lstrip('0')}"
        elif kind == "text" and text[:2].lower() == "ur":
            text = text[1:]
        elif kind == "sign":
            if text == "<>":
                text = "!="
            elif text == "`":
                text, ticks = ")" if ticks else "repr(", not ticks
            elif text in _OPEN:
                depth += 1
            elif text in _CLOSE:
                depth -= 1
        if kind == "line" and depth <= 0:
            end()
            out.append([kind, text])
            depth = 0
        elif kind == "sign" and text == ";" and depth <= 0:
            end()
            out.append([kind, text])
        elif kind == "sign" and text == ":" and depth <= 0 and _heads(line) and _more(tokens, i + 1):
            line.append([kind, text])
            if next(t[1] for t in line if t[0] != "space") == "except":
                continue
            out.extend(line)
            line.clear()
        else:
            line.append([kind, text])
    end()
    return _join(out)


def _heads(line: list) -> bool:
    first = next((t[1] for t in line if t[0] != "space"), "")
    return first in ("if", "elif", "else", "for", "while", "try", "finally", "with", "def", "class", "except") and not any(t[1] == "lambda" for t in line)


def _more(tokens: list, at: int) -> bool:
    while at < len(tokens) and tokens[at][0] in ("space", "comment"):
        at += 1
    return at < len(tokens) and tokens[at][0] != "line"


_LISTS = {"keys", "values", "items"}
_WALKS = {"iteritems": "items", "itervalues": "values", "iterkeys": "keys", "viewitems": "items", "viewkeys": "keys", "viewvalues": "values"}
_HERE = "__old_python__"


class _Meaning(ast.NodeTransformer):

    def __init__(self, floors: bool):
        self.floors = floors

    @staticmethod
    def _ask(name: str, *args) -> ast.Call:
        return ast.Call(ast.Attribute(ast.Name(_HERE, ast.Load()), name, ast.Load()), list(args), [])

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Div) and self.floors:
            return ast.copy_location(self._ask("divided", node.left, node.right), node)
        return node

    def visit_AugAssign(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Div) and self.floors:
            now = ast.parse(ast.unparse(node.target), mode="eval").body
            return ast.copy_location(ast.Assign([node.target], self._ask("divided", now, node.value)), node)
        return node

    def visit_Call(self, node):
        self.generic_visit(node)
        f = node.func
        if isinstance(f, ast.Attribute) and (f.attr in _LISTS and not node.args or f.attr in _WALKS or f.attr in ("has_key", "next", "sort", "decode", "encode", "tostring", "fromstring")):
            return ast.copy_location(ast.Call(self._ask("method", f.value, ast.Constant(f.attr)), node.args, node.keywords), node)
        return node


def compiled(source: str, path: str):
    try:
        tree = ast.parse(source, path)
    except (SyntaxError, ValueError):
        tree = ast.parse(translated(source), path)
    later = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "division" for a in n.names) for n in tree.body)
    tree = ast.fix_missing_locations(_Meaning(not later).visit(tree))
    return compile(tree, path, "exec", dont_inherit=True)


def _bytes(v) -> bytes:
    return v.encode("latin-1", "replace") if isinstance(v, str) else bytes(v)


class _Help:
    @staticmethod
    def divided(a, b):
        if isinstance(a, int) and isinstance(b, int):
            return a // b
        return a / b

    @staticmethod
    def method(thing, name):
        if name in _LISTS and isinstance(thing, dict):
            return lambda: list(getattr(thing, name)())
        if name in _WALKS and isinstance(thing, dict):
            return lambda: iter(list(getattr(thing, _WALKS[name])()))
        if name == "has_key" and isinstance(thing, dict):
            return lambda key: key in thing
        if name == "next" and not hasattr(thing, "next"):
            return lambda: next(thing)
        if name == "sort" and isinstance(thing, list):
            def sort(compare=None, key=None, reverse=False):
                thing.sort(key=functools.cmp_to_key(compare) if compare else key, reverse=reverse)
            return sort
        if name in ("decode", "encode") and isinstance(thing, str):
            def coded(form="ascii", errors="strict"):
                form = form.lower().replace("-", "").replace("_", "")
                if form == "hex":
                    return bytes.fromhex(thing).decode("latin-1") if name == "decode" else _bytes(thing).hex()
                if form == "base64":
                    import base64
                    return base64.b64decode(thing).decode("latin-1") if name == "decode" else base64.encodebytes(_bytes(thing)).decode("ascii")
                if name == "decode" and form in ("utf8", "utf") and all(ord(c) < 256 for c in thing):
                    try:
                        return thing.encode("latin-1").decode("utf-8")
                    except UnicodeDecodeError:
                        pass
                return thing
            return coded
        if name == "tostring" and not hasattr(thing, "tostring") and hasattr(thing, "tobytes"):
            return lambda *a: thing.tobytes(*a).decode("latin-1")
        return getattr(thing, name)


def _round(x, places=0):
    much = 10.0 ** places
    return math.copysign(math.floor(abs(x) * much + 0.5) / much, x)


def _map(fn, *lists):
    if len(lists) > 1:
        import itertools
        return [args if fn is None else fn(*args) for args in itertools.zip_longest(*lists)]
    return [one if fn is None else fn(one) for one in lists[0]]


def _filter(fn, some):
    made = [one for one in some if (one if fn is None else fn(one))]
    return "".join(made) if isinstance(some, str) else tuple(made) if isinstance(some, tuple) else made


def _sorted(some, cmp=None, key=None, reverse=False):
    return sorted(some, key=functools.cmp_to_key(cmp) if cmp else key, reverse=reverse)


def _open(path, mode="r", buffering=-1):
    return open(path, mode.replace("b", "").replace("U", "") or "r", encoding="latin-1" if "b" in mode else "utf-8", errors="replace", newline="" if "b" in mode else None)


def _text(v="", *_form):
    return v.decode("latin-1") if isinstance(v, bytes) else str(v)


def names() -> dict:
    def execfile(path, place=None):
        with open(path, encoding="utf-8", errors="replace") as f:
            exec(compiled(f.read(), path), place if place is not None else {**names()})
    return {"unicode": _text, "basestring": str, "long": int, "xrange": range, "raw_input": lambda _text="": "", "unichr": chr, "reduce": functools.reduce, "file": _open, "open": _open,
            "cmp": lambda a, b: (a > b) - (a < b), "apply": lambda f, args=(), named={}: f(*args, **named), "execfile": execfile, "intern": sys.intern, "buffer": memoryview,
            "map": _map, "filter": _filter, "zip": lambda *some: list(zip(*some)), "range": lambda *some: list(range(*(int(v) for v in some))), "round": _round, "sorted": _sorted,
            "reload": importlib.reload, "callable": callable, _HERE: _Help}


class _Like(types.ModuleType):

    def __init__(self, name: str, of: Optional[str] = None, **more):
        super().__init__(name)
        self.__dict__["_of"] = importlib.import_module(of) if of else None
        self.__dict__.update(more)

    def __getattr__(self, name):
        if self._of is None or name.startswith("__"):
            raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")
        return getattr(self._of, name)


def _array_module() -> types.ModuleType:
    import array

    class Array(array.array):
        def __new__(cls, form, start=()):
            return super().__new__(cls, "u" if form == "c" else form, start if form in "uc" or not isinstance(start, (str, bytes)) else _bytes(start))

        def tostring(self):
            return self.tobytes().decode("latin-1")

        def fromstring(self, text):
            self.frombytes(_bytes(text))

        def __getitem__(self, at):
            found = super().__getitem__(at)
            return Array(self.typecode, found) if isinstance(at, slice) else found
    return _Like("array", "array", array=Array, ArrayType=Array)


def _struct_module() -> types.ModuleType:
    import struct
    as_bytes = lambda args: [_bytes(a) if isinstance(a, str) else a for a in args]
    return _Like("struct", "struct", pack=lambda form, *args: struct.pack(form, *as_bytes(args)).decode("latin-1"),
                 unpack=lambda form, text: tuple(v.decode("latin-1") if isinstance(v, bytes) else v for v in struct.unpack(form, _bytes(text))))


def _string_module() -> types.ModuleType:
    import string
    more = {name: (lambda text, *args, n=name: getattr(text, n)(*args)) for name in ("split", "strip", "lstrip", "rstrip", "replace", "upper", "lower", "find", "rfind", "count", "index", "zfill", "ljust", "rjust",
                                                                                       "center", "capitalize", "swapcase", "expandtabs", "translate")}
    return _Like("string", "string", letters=string.ascii_letters, lowercase=string.ascii_lowercase, uppercase=string.ascii_uppercase, join=lambda some, by=" ": by.join(some),
                 atoi=lambda text, base=10: int(text, base), atof=float, atol=int, maketrans=str.maketrans, **more)


def _numpy_module() -> types.ModuleType:
    import numpy
    take = lambda text, dtype=float, count=-1, *more, **how: numpy.frombuffer(_bytes(text), dtype, count, **{k: v for k, v in how.items() if k == "offset"}).copy()
    gone = {name: kind for name, kind in (("int", int), ("float", float), ("bool", bool), ("object", object), ("str", str), ("complex", complex))}
    return _Like("numpy", "numpy", frombuffer=take, fromstring=lambda text, dtype=float, count=-1, sep="": numpy.fromstring(text, dtype, count, sep=sep) if sep else take(text, dtype, count), **gone)


def _commands_module() -> types.ModuleType:
    import subprocess
    return _Like("commands", getoutput=subprocess.getoutput, getstatusoutput=subprocess.getstatusoutput)


_NEW_NAMES = {"ConfigParser": "configparser", "cPickle": "pickle", "Queue": "queue", "__builtin__": "builtins", "urllib2": "urllib.request", "urlparse": "urllib.parse", "HTMLParser": "html.parser",
              "httplib": "http.client", "thread": "_thread", "htmlentitydefs": "html.entities", "xmlrpclib": "xmlrpc.client", "SocketServer": "socketserver", "copy_reg": "copyreg"}
_MADE = {"array": _array_module, "struct": _struct_module, "string": _string_module, "numpy": _numpy_module, "commands": _commands_module}


def module(name: str) -> Optional[types.ModuleType]:
    if name in _MADE:
        return _MADE[name]()
    if name in _NEW_NAMES:
        return _Like(name, _NEW_NAMES[name])
    if name in ("StringIO", "cStringIO"):
        import io

        class StringIO(io.StringIO):
            def __init__(self, text=""):
                super().__init__(text if isinstance(text, str) else text.decode("latin-1"), newline="")

            def write(self, text):
                return super().write(text if isinstance(text, str) else text.decode("latin-1"))
        return _Like(name, StringIO=StringIO)
    return None
