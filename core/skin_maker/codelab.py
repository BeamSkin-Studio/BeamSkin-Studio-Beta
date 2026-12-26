from __future__ import annotations

import keyword
import re
from types import SimpleNamespace

from core.skin_maker.codelab_run import MODES


class NotPossible(Exception):
    pass


INTS = {"byte": (8, False), "sbyte": (8, True), "short": (16, True), "ushort": (16, False), "int": (32, True), "uint": (32, False),
        "long": (64, True)}
REALS = ("float", "double", "decimal")
_ALIASES = {"ColorBgra": "Color", "ColorBgra32": "Color", "Color": "Color", "SrgbColorA": "Color", "ManagedColor": "Color",
            "HsvColor": "Hsv", "Rectangle": "Area", "RectInt32": "Area", "Int32": "int", "Double": "double", "Single": "double",
            "Boolean": "bool", "Byte": "byte", "String": "string", "Point": "Pair", "PointInt32": "Pair", "Point2Int32": "Pair",
            "Surface": "Surface", "Random": "Random", "PdnRegion": "Area", "float": "double", "decimal": "double", "Int64": "long",
            "UInt32": "uint", "IntSliderControl": "int", "DoubleSliderControl": "double", "CheckboxControl": "bool",
            "ColorWheelControl": "Color", "AngleControl": "double", "PanSliderControl": "Pair", "ListBoxControl": "byte",
            "RadioButtonControl": "byte", "ReseedButtonControl": "byte", "UserBlendOp": "Blend", "BinaryPixelOp": "Blend",
            "LayerBlendMode": "Blend", "BlendMode": "Blend", "CompositionOp": "Blend", "Pair": "Pair", "Vector2Double": "Pair",
            "Vector2Float": "Pair", "Point2Double": "Pair", "Point2Float": "Pair", "UnaryPixelOp": "Unary", "PixelOp": "Unary",
            "TextboxControl": "string", "MultiLineTextboxControl": "string", "PropertyCollection": "Nothing",
            "PropertyBasedEffectConfigToken": "Token", "GaussianBlurEffect": "Blur", "IBitmapLock": "Surface", "RegionPtr": "Surface",
            "IEffectInputBitmap": "Surface", "IBitmapSource": "Surface", "IBitmapEffectOutput": "Surface", "RegionPtrOffsetView": "Surface",
            "SizeInt32": "Area", "Size": "Area", "RegionPtr32": "Surface", "IBitmap": "Surface"}
_PLAIN = {*INTS, *REALS, "bool", "string", "void", "var", "ulong", "char", "object"}
_ZERO = {"bool": "False", "string": '""', "Color": "cs.CLEAR", "Hsv": "cs.Hsv(0, 0, 0)", "Pair": "(0.0, 0.0)", "double": "0.0",
         "Area": "src.selection", "Blend": '"Normal"', "Random": "cs.Random(src)"}
_COLORS = """AliceBlue F0F8FF AntiqueWhite FAEBD7 Aqua 00FFFF Aquamarine 7FFFD4 Azure F0FFFF Beige F5F5DC Bisque FFE4C4 Black 000000
BlanchedAlmond FFEBCD Blue 0000FF BlueViolet 8A2BE2 Brown A52A2A BurlyWood DEB887 CadetBlue 5F9EA0 Chartreuse 7FFF00 Chocolate D2691E
Coral FF7F50 CornflowerBlue 6495ED Cornsilk FFF8DC Crimson DC143C Cyan 00FFFF DarkBlue 00008B DarkCyan 008B8B DarkGoldenrod B8860B
DarkGray A9A9A9 DarkGreen 006400 DarkKhaki BDB76B DarkMagenta 8B008B DarkOliveGreen 556B2F DarkOrange FF8C00 DarkOrchid 9932CC
DarkRed 8B0000 DarkSalmon E9967A DarkSeaGreen 8FBC8F DarkSlateBlue 483D8B DarkSlateGray 2F4F4F DarkTurquoise 00CED1 DarkViolet 9400D3
DeepPink FF1493 DeepSkyBlue 00BFFF DimGray 696969 DodgerBlue 1E90FF Firebrick B22222 FloralWhite FFFAF0 ForestGreen 228B22
Fuchsia FF00FF Gainsboro DCDCDC GhostWhite F8F8FF Gold FFD700 Goldenrod DAA520 Gray 808080 Green 008000 GreenYellow ADFF2F
Honeydew F0FFF0 HotPink FF69B4 IndianRed CD5C5C Indigo 4B0082 Ivory FFFFF0 Khaki F0E68C Lavender E6E6FA LavenderBlush FFF0F5
LawnGreen 7CFC00 LemonChiffon FFFACD LightBlue ADD8E6 LightCoral F08080 LightCyan E0FFFF LightGoldenrodYellow FAFAD2 LightGray D3D3D3
LightGreen 90EE90 LightPink FFB6C1 LightSalmon FFA07A LightSeaGreen 20B2AA LightSkyBlue 87CEFA LightSlateGray 778899
LightSteelBlue B0C4DE LightYellow FFFFE0 Lime 00FF00 LimeGreen 32CD32 Linen FAF0E6 Magenta FF00FF Maroon 800000 MediumAquamarine 66CDAA
MediumBlue 0000CD MediumOrchid BA55D3 MediumPurple 9370DB MediumSeaGreen 3CB371 MediumSlateBlue 7B68EE MediumSpringGreen 00FA9A
MediumTurquoise 48D1CC MediumVioletRed C71585 MidnightBlue 191970 MintCream F5FFFA MistyRose FFE4E1 Moccasin FFE4B5 NavajoWhite FFDEAD
Navy 000080 OldLace FDF5E6 Olive 808000 OliveDrab 6B8E23 Orange FFA500 OrangeRed FF4500 Orchid DA70D6 PaleGoldenrod EEE8AA
PaleGreen 98FB98 PaleTurquoise AFEEEE PaleVioletRed DB7093 PapayaWhip FFEFD5 PeachPuff FFDAB9 Peru CD853F Pink FFC0CB Plum DDA0DD
PowderBlue B0E0E6 Purple 800080 Red FF0000 RosyBrown BC8F8F RoyalBlue 4169E1 SaddleBrown 8B4513 Salmon FA8072 SandyBrown F4A460
SeaGreen 2E8B57 SeaShell FFF5EE Sienna A0522D Silver C0C0C0 SkyBlue 87CEEB SlateBlue 6A5ACD SlateGray 708090 Snow FFFAFA
SpringGreen 00FF7F SteelBlue 4682B4 Tan D2B48C Teal 008080 Thistle D8BFD8 Tomato FF6347 Turquoise 40E0D0 Violet EE82EE Wheat F5DEB3
White FFFFFF WhiteSmoke F5F5F5 Yellow FFFF00 YellowGreen 9ACD32"""
COLORS = dict(zip(_COLORS.split()[::2], _COLORS.split()[1::2]))
_MATH = {"Sqrt": "sqrt", "Sin": "sin", "Cos": "cos", "Tan": "tan", "Asin": "arcsin", "Acos": "arccos", "Atan": "arctan", "Sinh": "sinh",
         "Cosh": "cosh", "Tanh": "tanh", "Exp": "exp", "Log10": "log10", "Log2": "log2", "Floor": "floor", "Ceiling": "ceil",
         "Truncate": "trunc", "Cbrt": "cbrt", "Atan2": "arctan2"}
_NUMBERS = {"Math.PI": "np.pi", "Math.E": "np.e", "Math.Tau": "(2 * np.pi)", "double.MaxValue": "1.7976931348623157e308",
            "double.MinValue": "-1.7976931348623157e308", "double.Epsilon": "5e-324", "float.MaxValue": "3.4028235e38",
            "float.MinValue": "-3.4028235e38", "float.Epsilon": "1.4e-45", "double.NaN": "np.nan", "double.PositiveInfinity": "np.inf",
            "double.NegativeInfinity": "-np.inf"}


_TOKEN = re.compile(r"""
    (?P<space>\s+|//[^\n]*|/\*.*?\*/|\#[^\n]*)
  | (?P<number>0[xX][0-9a-fA-F_]+[uUlL]*|(?:\d[\d_]*\.\d[\d_]*|\.\d[\d_]*|\d[\d_]*)(?:[eE][+-]?\d+)?[fFdDmMuUlL]*)
  | (?P<name>@?[^\W\d]\w*)
  | (?P<text>@"(?:[^"]|"")*"|\$?@?"(?:\\.|[^"\\\n])*")
  | (?P<char>'(?:\\.|[^'\\])+')
  | (?P<sign><<=|>>=|\?\?=|=>|\+\+|--|&&|\|\||==|!=|<=|>=|\+=|-=|\*=|/=|%=|&=|\|=|\^=|<<|\?\?|\?\.|[-+*/%&|^!~<>=?:;,.(){}\[\]])
""", re.X | re.S)


def _tokens(text: str) -> list:
    out, at, line = [], 0, 1
    while at < len(text):
        found = _TOKEN.match(text, at)
        if found is None:
            raise NotPossible(f"Line {line}: {text[at:at + 12].splitlines()[0]!r} could not be read.")
        if found.lastgroup != "space":
            value = found.group()
            out.append(SimpleNamespace(kind=found.lastgroup, text="." if value == "?." else value.lstrip("@") if found.lastgroup == "name" else value,
                                       line=line))
        line += found.group().count("\n")
        at = found.end()
    out += [SimpleNamespace(kind="end", text="the end of the script", line=line)] * 4
    return out


def N(kind, line, **what):
    return SimpleNamespace(kind=kind, line=line, **what)


_LEVELS = (("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!="), ("<", ">", "<=", ">="), ("<<", ">>"), ("+", "-"), ("*", "/", "%"))
_MODIFIERS = {"public", "private", "protected", "internal", "static", "readonly", "const", "unsafe", "override", "sealed", "virtual", "new"}


class _Parser:
    def __init__(self, text: str):
        self.tokens, self.at = _tokens(text), 0

    @property
    def token(self):
        return self.tokens[self.at]

    def fail(self, why: str = "", token=None):
        token = token or self.token
        raise NotPossible(f"Line {token.line}: " + (why or f"“{token.text}” was not expected here."))

    def sees(self, *texts) -> bool:
        return self.token.text in texts and self.token.kind in ("sign", "name")

    def take(self, *texts) -> bool:
        if self.sees(*texts):
            self.at += 1
            return True
        return False

    def need(self, text: str):
        if not self.take(text):
            self.fail(f"“{text}” was expected before “{self.token.text}”.")

    def name(self) -> str:
        if self.token.kind != "name":
            self.fail()
        self.at += 1
        return self.tokens[self.at - 1].text

    def type(self):
        start = self.at
        if self.token.kind != "name" or self.token.text in ("return", "new", "if", "else", "for", "while", "do", "switch", "break", "case"):
            return None
        name = self.name()
        while self.sees(".") and self.tokens[self.at + 1].kind == "name":
            self.at += 1
            name = self.name() if name not in ("UserBlendOps", "UnaryPixelOps") else f"{name}.{self.name()}"
        if self.sees("<"):
            self.at += 1
            while True:
                if self.type() is None:
                    self.at = start
                    return None
                if not self.take(","):
                    break
            if not self.take(">"):
                self.at = start
                return None
        self.take("?") if self.tokens[self.at + 1].kind == "name" and self.sees("?") and self.tokens[self.at + 2].text in "=;" else None
        if self.sees("*") and self.tokens[self.at + 1].kind == "name" and self.tokens[self.at + 2].text == "=" and name in _ALIASES:
            self.fail("pointers cannot be converted. Use src[x,y] and dst[x,y].")
        sizes = 0
        while self.sees("[") and self.tokens[self.at + 1].text in ("]", ","):
            if sizes:
                self.fail("arrays of arrays cannot be converted.")
            self.at += 1
            sizes = 1
            while self.take(","):
                sizes += 1
            self.need("]")
        return name, sizes

    def expression(self):
        left = self.binary(0)
        if self.sees("?"):
            line = self.token.line
            self.at += 1
            a = self.expression()
            self.need(":")
            return N("choose", line, test=left, a=a, b=self.expression())
        if self.sees("=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "<<=", ">>="):
            sign, line = self.token.text, self.token.line
            self.at += 1
            return N("assign", line, target=left, sign=sign[:-1], value=self.expression())
        if self.sees("??", "??=", "=>", "is", "as", "switch", "with"):
            self.fail(f"“{self.token.text}” cannot be converted.")
        return left

    def _sign(self, signs) -> str:
        token = self.token
        if token.kind == "sign" and token.text == ">" and self.tokens[self.at + 1].text in (">", ">=") and self._joined():
            both = ">" + self.tokens[self.at + 1].text
            return both if both in signs else ""
        return token.text if token.kind == "sign" and token.text in signs else ""

    def _joined(self) -> bool:
        return self.tokens[self.at + 1].line == self.token.line

    def binary(self, level: int):
        if level == len(_LEVELS):
            return self.unary()
        left = self.binary(level + 1)
        while sign := self._sign(_LEVELS[level]):
            line = self.token.line
            self.at += 2 if sign == ">>" else 1
            left = N("binary", line, sign=sign, a=left, b=self.binary(level + 1))
        return left

    def unary(self):
        token = self.token
        if token.kind == "sign":
            if self.take("-", "+", "!", "~"):
                return N("unary", token.line, sign=token.text, a=self.unary())
            if self.take("++", "--"):
                return N("assign", token.line, target=self.unary(), sign=token.text[0], value=N("number", token.line, text="1"), step=True)
            if self.sees("&", "*"):
                self.fail("pointers cannot be converted. Use src[x,y] and dst[x,y].")
            if token.text == "(":
                start = self.at
                self.at += 1
                kind = self.type()
                if kind and self.take(")") and (kind[0] in _PLAIN or kind[0] in _ALIASES) and (
                        self.token.kind in ("name", "number", "text") or self.sees("(") or self.sees("-", "!", "~") and kind[0] in _PLAIN):
                    return N("cast", token.line, type=kind, a=self.unary())
                self.at = start
        return self.after(self.primary())

    def primary(self):
        token = self.token
        self.at += 1
        if token.kind == "number":
            return N("number", token.line, text=token.text)
        if token.kind == "text":
            if token.text[0] == "$":
                self.fail("texts with $ cannot be converted.", token)
            text = token.text[2:-1].replace('""', '"') if token.text[0] == "@" else re.sub(
                r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(m.group(1), m.group(1)), token.text[1:-1])
            return N("text", token.line, text=text)
        if token.kind == "sign" and token.text == "(":
            inside = self.expression()
            self.need(")")
            return inside
        if token.kind != "name":
            self.fail(token=token)
        if token.text in ("true", "false"):
            return N("bool", token.line, value=token.text == "true")
        if token.text == "null":
            return N("null", token.line)
        if token.text in ("this", "base"):
            self.need(".")
            return self.primary()
        if token.text == "new":
            return self.made(token.line)
        if token.text in ("checked", "unchecked") and self.take("("):
            inside = self.expression()
            self.need(")")
            return inside
        if token.text in ("stackalloc", "typeof", "delegate", "await", "from", "sizeof", "default"):
            self.fail(f"“{token.text}” cannot be converted.", token)
        return N("name", token.line, name=token.text)

    def made(self, line: int):
        if self.take("["):
            while self.take(","):
                pass
            self.need("]")
            return N("array", line, type=None, sizes=[], items=self.items())
        kind = self.type()
        if kind is None:
            if self.sees("("):
                self.fail("“new(...)” without a type cannot be converted.")
            self.fail()
        name, dimensions = kind
        if dimensions:
            return N("array", line, type=name, sizes=[], items=self.items())
        if self.take("["):
            sizes = self.list_("]")
            return N("array", line, type=name, sizes=sizes, items=self.items() if self.sees("{") else None)
        return N("new", line, type=name, items=self.list_(")") if self.take("(") else [])

    def items(self) -> list:
        self.need("{")
        out = []
        while not self.take("}"):
            out.append(self.items() if self.sees("{") else self.expression())
            if not self.take(","):
                self.need("}")
                break
        return out

    def list_(self, end: str) -> list:
        out = []
        while not self.take(end):
            how = self.name() if self.sees("out", "ref", "in") else ""
            if how == "out":
                start, kind = self.at, self.type()
                if kind and self.token.kind == "name":
                    line = self.token.line
                    out.append(N("fresh", line, type=kind, name=self.name()))
                    if not self.take(","):
                        self.need(end)
                        break
                    continue
                self.at = start
            if self.token.kind == "name" and self.tokens[self.at + 1].text == ":":
                self.fail("arguments with names cannot be converted.")
            value = self.expression()
            out.append(N("out", value.line, a=value) if how in ("out", "ref") else value)
            if not self.take(","):
                self.need(end)
                break
        return out

    def after(self, value):
        while True:
            line = self.token.line
            if self.take("."):
                value = N("member", line, a=value, name=self.name())
            elif self.take("["):
                value = N("index", line, a=value, at=self.list_("]"))
            elif self.take("("):
                value = N("call", line, a=value, items=self.list_(")"))
            elif self.sees("<") and value.kind == "member" and value.name in ("Lock", "GetSourceBitmap", "Cast", "AsRegionPtr", "Create"):
                start = self.at
                self.at += 1
                if self.type() is None or self.take(",") and self.type() is None or not self.take(">"):
                    self.at = start
                    return value
            elif self.sees("++", "--"):
                sign = self.token.text[0]
                self.at += 1
                value = N("assign", line, target=value, sign=sign, value=N("number", line, text="1"), step=True)
            else:
                return value

    def block(self) -> list:
        self.need("{")
        out = []
        while not self.take("}"):
            if self.token.kind == "end":
                self.fail("a “}” is missing.")
            out.append(self.statement())
        return out

    def body(self) -> list:
        return self.block() if self.sees("{") else [self.statement()]

    def statement(self):
        token, line = self.token, self.token.line
        if self.sees("{"):
            return N("block", line, body=self.block())
        if self.take(";"):
            return N("block", line, body=[])
        if token.kind == "name":
            word = token.text
            if self.take("if"):
                self.need("(")
                test = self.expression()
                self.need(")")
                then = self.body()
                other = self.body() if self.take("else") else []
                return N("if", line, test=test, then=then, other=other)
            if self.take("for"):
                self.need("(")
                first = [] if self.take(";") else self.simple(";")
                test = None if self.sees(";") else self.expression()
                self.need(";")
                step = []
                while not self.take(")"):
                    step.append(N("do", line, a=self.expression()))
                    self.take(",")
                return N("for", line, first=first, test=test, step=step, body=self.body(), late=False)
            if self.take("while"):
                self.need("(")
                test = self.expression()
                self.need(")")
                return N("for", line, first=[], test=test, step=[], body=self.body(), late=False)
            if self.take("do"):
                body = self.body()
                self.need("while")
                self.need("(")
                test = self.expression()
                self.need(")")
                self.need(";")
                return N("for", line, first=[], test=test, step=[], body=body, late=True)
            if self.take("switch"):
                return self.switch(line)
            if self.take("return"):
                value = None if self.sees(";") else self.expression()
                self.need(";")
                return N("return", line, a=value)
            if self.take("break", "continue"):
                self.need(";")
                return N(word, line)
            if word in ("unsafe", "checked", "unchecked") and self.tokens[self.at + 1].text == "{":
                self.at += 1
                return N("block", line, body=self.block())
            if word == "using" and self.tokens[self.at + 1].text == "(":
                self.at += 2
                first = self.simple(")")
                return N("block", line, body=[*first, *self.body()])
            if self.take("using"):
                pass
            elif word in ("foreach", "goto", "try", "throw", "lock", "fixed", "yield"):
                self.fail(f"“{word}” cannot be converted.")
        many = self.simple(";")
        return many[0] if len(many) == 1 else N("several", line, body=many)

    def switch(self, line):
        self.need("(")
        value = self.expression()
        self.need(")")
        self.need("{")
        parts = []
        while not self.take("}"):
            labels, body = [], []
            while self.sees("case", "default"):
                if self.take("default"):
                    labels.append(None)
                else:
                    self.at += 1
                    labels.append(self.binary(0))
                    if self.sees("when"):
                        self.fail("“when” cannot be converted.")
                self.need(":")
            if not labels:
                self.fail()
            while not self.sees("case", "default", "}"):
                body.append(self.statement())
            if len(body) == 1 and body[0].kind == "block":
                body = body[0].body
            parts.append((labels, body))
        return N("switch", line, a=value, parts=parts)

    def simple(self, end: str) -> list:
        line = self.token.line
        while self.sees("const", "readonly", "static", "scoped"):
            self.at += 1
        start, kind = self.at, self.type()
        if kind and self.token.kind == "name" and self.tokens[self.at + 1].text in ("=", ";", ",", "in"):
            out = []
            while True:
                name, value = self.name(), None
                if self.take("="):
                    value = N("array", self.token.line, type=kind[0], sizes=[], items=self.items()) if self.sees("{") else self.expression()
                out.append(N("declare", line, type=kind, name=name, value=value))
                if not self.take(","):
                    break
            self.need(end)
            return out
        self.at = start
        out = [N("do", line, a=self.expression())]
        while self.take(","):
            out.append(N("do", line, a=self.expression()))
        self.need(end)
        return out

    def script(self) -> tuple:
        fields, functions = [], []
        while self.token.kind != "end":
            line, words = self.token.line, set()
            if self.take(";"):
                continue
            if self.take("["):
                self._until("]")
                continue
            while self.token.kind == "name" and self.token.text in _MODIFIERS:
                words.add(self.name())
            if self.take("using"):
                self._until(";")
                continue
            if self.sees("class", "struct", "enum", "interface", "delegate", "event"):
                self.fail(f"“{self.token.text}” cannot be converted.")
            kind = self.type()
            if kind is None or self.token.kind != "name":
                self.fail()
            if self.tokens[self.at + 1].text == "(":
                name = self.name()
                if name not in ("OnRender", "Render", "PreRender") and ("override" in words or name == "Dispose"):
                    self._skip()
                    continue
                self.at += 1
                functions.append(N("function", line, type=kind, name=name, params=self.params(), body=self.function_body()))
                continue
            while True:
                name, value = self.name(), None
                if self.take("="):
                    value = N("array", self.token.line, type=kind[0], sizes=[], items=self.items()) if self.sees("{") else self.expression()
                fields.append(N("declare", line, type=kind, name=name, value=value))
                if not self.take(","):
                    break
            self.need(";")
        return fields, functions

    def params(self) -> list:
        out = []
        while not self.take(")"):
            how = self.name() if self.sees("out", "ref", "in") else ""
            kind = self.type()
            if kind is None:
                self.fail()
            name = self.name()
            if self.sees("="):
                self.fail("arguments with a default cannot be converted.")
            out.append(N("param", self.token.line, type=kind, name=name, out=how in ("out", "ref")))
            self.take(",")
        return out

    def function_body(self) -> list:
        if self.take("=>"):
            value = self.expression()
            self.need(";")
            return [N("return", value.line, a=value)]
        return self.block()

    def _until(self, *texts) -> None:
        while not self.take(*texts):
            if self.token.kind == "end":
                self.fail()
            self.at += 1

    def _skip(self) -> None:
        self._until("{", ";")
        self.at -= 1
        depth = 0
        while True:
            token = self.token
            if token.kind == "end":
                self.fail("a “}” is missing.")
            self.at += 1
            depth += (token.text == "{") - (token.text == "}")
            if depth == 0:
                return


def _parts(node):
    if isinstance(node, (list, tuple)):
        for item in node:
            if isinstance(item, (SimpleNamespace, list, tuple)):
                yield from _parts(item) if isinstance(item, (list, tuple)) else (item,)
    elif isinstance(node, SimpleNamespace):
        for value in vars(node).values():
            if isinstance(value, SimpleNamespace):
                yield value
            elif isinstance(value, (list, tuple)):
                yield from _parts(value)


def _all(node):
    for part in _parts(node):
        yield part
        yield from _all(part)


def _root(node):
    while node.kind in ("member", "index"):
        node = node.a
    return node.name if node.kind == "name" else ""


def _stops(body, inner=False) -> set:
    out = set()
    for node in body if isinstance(body, (list, tuple)) else [body]:
        if node.kind in ("break", "continue", "return"):
            out.add(node.kind)
        elif node.kind == "if":
            out |= _stops(node.then) | _stops(node.other)
        elif node.kind in ("block", "several"):
            out |= _stops(node.body)
        elif node.kind == "for":
            out |= _stops(node.body) & {"return"}
        elif node.kind == "switch":
            for _labels, part in node.parts:
                out |= _stops(part) - {"break"}
    return out


def _is_cancel(node) -> bool:
    return node.kind == "name" and node.name == "IsCancelRequested" or node.kind == "member" and node.name in (
        "IsCancelRequested", "IsCancellationRequested")


def _without_cancel(body: list) -> list:
    out = []
    for node in body:
        if node.kind == "if" and _is_cancel(node.test):
            out += _without_cancel(node.other)
            continue
        for key in ("body", "then", "other"):
            if hasattr(node, key):
                setattr(node, key, _without_cancel(getattr(node, key)))
        if node.kind == "switch":
            node.parts = [(labels, _without_cancel(part)) for labels, part in node.parts]
        out.append(node)
    return out


_SETTING = re.compile(r"^\s*(?:(?:public|private|static)\s+)*([A-Za-z_][\w.]*(?:\s*<[^>=]*>)?)\s+(\w+)\s*=\s*(.*?)\s*;\s*(?://\s*(.*?)\s*)?$")
_TAKEN = {"r", "g", "b", "a", "c", "x", "y", "u", "v", "width", "height", "first", "second", "left", "top", "right", "bottom", "cx", "cy",
          "pi", "e", "filter", "pixel", "kernel", "move", "opacity", "blend", "divide", "add", "smooth", "edge", "src", "ctx", "cs", "sm", "np",
          "dst", "render"}


def _setting(line: str, number: int):
    found = _SETTING.match(line)
    if not found:
        if line.split("//")[0].strip():
            raise NotPossible(f"Line {number}: this setting could not be read: {line.strip()[:60]}")
        return None
    kind, name, value, about = re.sub(r"\s", "", found[1]), found[2], found[3], found[4] or ""
    wanted = re.search(r"\{\s*(!?)\s*(\w+)\s*\}", about)
    about = re.sub(r"\{[^}]*\}", "", about).strip()
    limits = re.match(r"\[([^\]]*)\]\s*", about)
    label = (about[limits.end():] if limits else about).strip()
    limits = [v.strip() for v in limits[1].split(",")] if limits else []
    choices = [part.strip() for part in label.split("|")]
    out = {"id": name if name not in _TAKEN and not keyword.iskeyword(name) else name + "_", "name": (choices[0] if len(choices) > 1 else label) or name}

    def figure(text, other):
        found = re.fullmatch(r"\(?([-+]?\s*(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)[fFdDmM]?\)?", str(text))
        return float(found[1].replace(" ", "")) if found else other
    base = _ALIASES.get(kind.split("<")[0].split(".")[-1], kind.split("<")[0])
    if kind == "ReseedButtonControl" or base == "byte" and len(choices) < 2 and limits == ["255"]:
        out.update(type="seed", default=int(figure(value, 0)) + 1)
        base = "byte"
    elif kind == "AngleControl" or base == "double" and limits[:2] == ["-180", "180"]:
        low, high = (figure(v, d) for v, d in zip([*limits, "", ""], (-180.0, 180.0)))
        out.update({"type": "angle"} if (low, high) == (-180, 180) else {"type": "float", "min": low, "max": high, "unit": "°"}, default=figure(value, 0))
    elif base == "byte" and len(choices) > 1:
        out.update(type="choice", choices=choices[1:], default=min(int(figure(value, 0)), len(choices) - 2))
    elif base in ("int", "byte", "double"):
        low, high = figure(limits[0], 0) if limits else 0, figure(limits[1], 100) if len(limits) > 1 else 100
        if not low < high:
            low, high = 0, 100
        whole = base != "double"
        out.update(type="int" if whole else "float", min=int(low) if whole else low, max=int(high) if whole else high,
                   default=int(figure(value, low)) if whole else figure(value, low))
    elif base == "bool":
        out.update(type="bool", default=value == "true")
    elif base == "Color":
        given = re.search(r"From(?:Bgra?|Rgba?)\w*\((\s*\d+\s*(?:,\s*\d+\s*){2,3})\)", value)
        color = limits[0].replace("?", "") if limits else ""
        if color.startswith(("PrimaryColor", "SecondaryColor")):
            default = "first" if color.startswith("P") else "second"
        elif color in COLORS:
            default = "#" + COLORS[color].lower()
        elif given:
            numbers = [min(255, int(v)) for v in given[1].split(",")[:4]]
            numbers[:3] = numbers[2::-1] if "Bgr" in given[0] else numbers[:3]
            default = "#" + "".join(f"{v:02x}" for v in numbers)
        else:
            default = "first" if "Primary" in value else "second" if "Secondary" in value else "#" + COLORS.get(value.rpartition(".")[2], "000000").lower()
        out.update(type="color", default=default)
    elif base == "Pair":
        numbers = [figure(v, 0) for v in re.findall(r"[-+]?[\d.]+", value.partition("(")[2])][:2]
        out.update(type="point", default=[min(1, max(-1, v)) for v in (numbers + [0, 0])[:2]])
    elif base == "Blend":
        default = next((m for m in MODES if m + "BlendOp" in value or value.endswith("." + m) or f".{m})" in value), "Normal")
        out.update(type="choice", choices=[[m, re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m).capitalize()] for m in MODES], default=default)
    elif base == "string":
        out.update(type="text", default=value.strip('@"').replace("\\n", "\n").replace('\\"', '"'))
    else:
        raise NotPossible(f"Line {number}: a setting of the type {kind} cannot be converted.")
    return name, base, out, wanted


def _settings(text: str) -> tuple:
    lines, out = text.splitlines(), []
    start = next((i for i, line in enumerate(lines) if re.match(r"\s*#region\s+UICode", line)), None)
    if start is not None:
        end = next((i for i in range(start, len(lines)) if re.match(r"\s*#endregion", lines[i])), None)
        if end is None:
            raise NotPossible("The end of the settings (#endregion) is missing.")
        places = range(start + 1, end)
    else:
        places = [i for i, line in enumerate(lines) if re.match(r"\s*\S+\s+Amount\d+\s*=", line)]
    for i in places:
        found = _setting(lines[i], i + 1)
        lines[i] = ""
        if found is not None:
            out.append(found)
    seen = {}
    for name, _base, setting, wanted in out:
        if wanted and seen.get(wanted[2], {}).get("type") == "bool":
            setting["when"] = {seen[wanted[2]]["id"]: not wanted[1]}
        seen[name] = setting
    return [found[:3] for found in out], "\n".join(lines)


class E:

    def __init__(self, code: str, type_: str, tight: bool = True, wide: bool = False):
        self.code, self.type, self.tight, self.wide = code, type_, tight, wide

    def __str__(self):
        return self.code if self.tight else f"({self.code})"

    @property
    def fixed(self) -> bool:
        return bool(re.fullmatch(r"-?[\d.]+(e[+-]?\d+)?", self.code))


class Var:
    def __init__(self, code: str, type_: str, sizes: int = 0, axis: str = "", field: bool = False, wide: bool = False):
        self.code, self.type, self.sizes, self.axis, self.field, self.wide = code, type_, sizes, axis, field, wide


class _Writer:
    def __init__(self, settings: list, fields: list, functions: list):
        self.lines, self.depth, self.count = [], 1, 0
        self.scopes = [{}]
        self.functions = {f.name: f for f in functions}
        self.fields, self.reach = fields, "0"
        self.frames, self.function, self.pixels, self.writes = [], None, 0, {}
        self.radius, self.blur, self.used_random = {}, {}, False
        for name, base, setting in settings:
            var = self.declare(name, base, field=True)
            value = f"ctx.settings.{setting['id']}"
            self.line(f"{var.code} = " + (f"cs.color({value})" if base == "Color" else f"int({value})" if setting["type"] == "bool" and base != "bool" else value))
            var.setting = setting

    def fail(self, node, why: str):
        raise NotPossible(f"Line {node.line}: {why}")

    def line(self, text: str) -> None:
        self.lines.append("    " * self.depth + text)

    def fresh(self, stem: str) -> str:
        self.count += 1
        return f"{stem}{self.count}_"

    def declare(self, name: str, type_: str, sizes: int = 0, field: bool = False) -> Var:
        there = {v.code for scope in self.scopes for v in scope.values()}
        code = name + "_" if keyword.iskeyword(name) or keyword.issoftkeyword(name) or name.startswith("__") or name in dir(__builtins__) or name in (
            "np", "sm", "cs", "ctx", "src", "render", "PLUGIN", "min", "max", "int", "float", "sum") or name.rstrip("_") in self.functions else name
        while code in there:
            code += "_"
        var = Var(code, type_, sizes, field=field)
        self.scopes[-1][name] = var
        return var

    def find(self, name: str):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def type_of(self, node, kind: tuple) -> str:
        name = kind[0]
        if name.startswith(("UserBlendOps.",)):
            return "Blend"
        if name.startswith("UnaryPixelOps."):
            return "Unary"
        name = _ALIASES.get(name, name)
        if name in INTS or name in ("double", "bool", "string", "void", "var") or name in _ALIASES.values():
            return name
        self.fail(node, f"“{kind[0]}” cannot be converted.")

    def narrowed(self, code: E, type_: str) -> str:
        if code.type == type_ or code.type in INTS and (type_ == "long" and code.fixed or type_ == "int" and INTS[code.type][0] < 32):
            return code.code
        if type_ == "byte":
            return code.code if code.fixed and code.code.isdigit() and int(code.code) < 256 else f"cs.byte({code.code})"
        if type_ == "int" and code.type not in ("long", "uint"):
            return f"cs.whole({code.code})"
        if type_ == "long":
            return f"cs.long({code.code})"
        if code.fixed and code.type == "int" and code.code.isdigit():
            return code.code
        return f"cs.wrap({code.code}, {INTS[type_][0]}, {INTS[type_][1]})"

    def as_type(self, value: E, type_: str, node) -> str:
        if type_ == value.type or type_ == "var":
            return value.code
        if type_ == "double" and value.type in INTS:
            return value.code + ".0" if value.fixed else f"cs.real({value.code})"
        if type_ in INTS and value.type in (*INTS, "double"):
            return self.narrowed(value, type_)
        if type_ == "Blend" and value.type == "Unary" or type_ == "Unary" and value.type == "Blend":
            return value.code
        self.fail(node, f"a value of the type {value.type} cannot be stored as {type_}.")

    def number(self, node) -> E:
        value = self.value(node)
        if value.type not in INTS and value.type != "double":
            self.fail(node, f"a number was expected, not {value.type}.")
        return value

    def value(self, node) -> E:
        return getattr(self, "_" + node.kind + "_value", self._unknown)(node)

    def _unknown(self, node) -> E:
        self.fail(node, "this cannot be converted.")

    def _number_value(self, node) -> E:
        text = node.text.replace("_", "").lower()
        if text.startswith("0x"):
            number = int(text.rstrip("ul"), 16)
            return E(str(number), "long" if "l" in text else "uint" if "u" in text or number > 0x7FFFFFFF else "int")
        if text[-1] in "fdm" or "." in text or "e" in text:
            return E(repr(float(text.rstrip("fdmul"))), "double")
        number = int(text.rstrip("ul"))
        return E(str(number), "long" if "l" in text or number > 0xFFFFFFFF else "uint" if "u" in text or number > 0x7FFFFFFF else "int")

    def _text_value(self, node) -> E:
        return E(repr(node.text), "string")

    def _bool_value(self, node) -> E:
        return E(str(node.value), "bool")

    def _null_value(self, node) -> E:
        return E("None", "null")

    def _name_value(self, node) -> E:
        var = self.find(node.name)
        if var is None:
            if _is_cancel(node):
                return E("False", "bool")
            if node.name in ("EnvironmentParameters", "Environment"):
                return E("", "Environment")
            self.fail(node, f"“{node.name}” cannot be converted.")
        return E(var.code, var.type + "[]" * bool(var.sizes), wide=var.wide)

    def _path(self, node) -> str:
        names = []
        while node.kind == "member":
            names.append(node.name)
            node = node.a
        if node.kind != "name" or self.find(node.name) is not None:
            return ""
        names.append(node.name)
        names.reverse()
        if "MathF" in names:
            names[names.index("MathF")] = "Math"
        while len(names) > 2 and names[0] in ("System", "Drawing", "PaintDotNet", "Imaging", "Rendering"):
            names.pop(0)
        return ".".join(names)

    def _member_value(self, node) -> E:
        path = self._path(node)
        head, _, last = path.partition(".")
        if path in _NUMBERS:
            return E(_NUMBERS[path], "double", tight=_NUMBERS[path][0] != "-")
        if last in ("MaxValue", "MinValue") and _ALIASES.get(head, head) in INTS:
            bits, signed = INTS[_ALIASES.get(head, head)]
            low, high = (-(1 << bits - 1), (1 << bits - 1) - 1) if signed else (0, (1 << bits) - 1)
            return E(str(high if last == "MaxValue" else low), _ALIASES.get(head, head), last == "MaxValue" or not signed)
        if head in ("ColorBgra", "ColorBgra32", "Color", "ManagedColor", "SrgbColors", "Colors"):
            if last in ("Transparent", "TransparentBlack", "Zero", "Empty"):
                return E("cs.CLEAR" if last != "Transparent" else "cs.Color(255, 255, 255, 0)", "Color")
            if last in COLORS:
                r, g, b = (int(COLORS[last][i:i + 2], 16) for i in (0, 2, 4))
                return E(f"cs.Color({b}, {g}, {r}, 255)", "Color")
        if head in ("LayerBlendMode", "BlendMode") and last in MODES:
            return E(f'"{last}"', "Blend")
        if path.startswith(("EnvironmentParameters.", "Environment.")):
            return self._environment(node, last)
        if path.endswith(".PropertyNames.Radius"):
            return E("radius", "Property")
        if path:
            self.fail(node, f"“{path}” cannot be converted.")
        of = self.value(node.a)
        name, made = node.name, None
        if of.type == "Color":
            made = {"R": "r", "G": "g", "B": "b", "A": "a"}.get(name) and E(f"{of}.{name.lower()}", "byte")
        elif of.type == "Hsv":
            made = {"Hue": "h", "Saturation": "s", "Value": "v"}.get(name) and E(f"{of}.{name[0].lower()}", "int")
        elif of.type == "Pair":
            made = {"First": 0, "Second": 1, "X": 0, "Y": 1}.get(name) is not None and E(f"{of}[{int(name in ('Second', 'Y'))}]", "double")
        elif of.type == "Area":
            made = self._area(of, name)
        elif of.type == "Surface":
            if name in ("Width", "Height"):
                made = E(f"ctx.{name.lower()}", "int", wide=True)
            elif name in ("Bounds", "Size"):
                made = E("rect" if of.code == "out" else "cs.Area(0, 0, ctx.width, ctx.height)", "Area", wide=True)
        elif of.type.endswith("[]") and name == "Length":
            made = E(f"{of}.length", "int")
        elif of.type == "string" and name == "Length":
            made = E(f"len({of.code})", "int")
        elif of.type == "Environment":
            made = self._environment(node, name)
        if not made:
            self.fail(node, f"“{name}” cannot be converted.")
        return made

    def _area(self, of: E, name: str):
        if name in ("Left", "Top", "Right", "Bottom"):
            return E(f"{of}.{name.lower()}", "int", wide=True)
        if name in ("X", "Y"):
            return E(f"{of}.{'left' if name == 'X' else 'top'}", "int", wide=True)
        if name in ("Width", "Height"):
            if of.code.startswith("cs.Area(0, 0, ctx"):
                return E(f"ctx.{name.lower()}", "int", wide=True)
            a, b = ("right", "left") if name == "Width" else ("bottom", "top")
            return E(f"{of}.{a} - {of}.{b}", "int", False, True)
        if name in ("Size", "Location", "Bounds"):
            return of
        return None

    def _environment(self, node, last: str) -> E:
        if last in ("PrimaryColor", "SecondaryColor"):
            return E(f"cs.color(ctx.{'first' if last[0] == 'P' else 'second'})", "Color")
        if last in ("SelectionBounds", "Selection.RenderBounds", "Selection.GeometryBounds", "Selection"):
            return E("src.selection", "Area", wide=True)
        for start in ("Selection.RenderBounds.", "SelectionBounds."):
            if last.startswith(start):
                return self._area(E("src.selection", "Area"), last[len(start):]) or self.fail(node, f"“{last}” cannot be converted.")
        if last in ("Document.Size", "CanvasSize", "Document"):
            return E("cs.Area(0, 0, ctx.width, ctx.height)", "Area", wide=True)
        if last in ("Document.Size.Width", "Document.Size.Height", "CanvasSize.Width", "CanvasSize.Height"):
            return E(f"ctx.{last.rpartition('.')[2].lower()}", "int", wide=True)
        self.fail(node, f"“{last}” cannot be converted.")

    def _index_value(self, node) -> E:
        of = self.value(node.a)
        if of.type == "Surface":
            if len(node.at) != 2:
                self.fail(node, "a picture needs [x, y].")
            here = all(self._axis(at) == axis for at, axis in zip(node.at, "xy"))
            if of.code == "src":
                if here:
                    return E("src.here", "Color")
                return E(f"src.at({', '.join(self.whole_number(at).code for at in node.at)})", "Color")
            if not here:
                self.fail(node, f"only {self._shown(node.a)}[x, y] of a picture that was calculated can be read, not other pixels of it.")
            return E(of.code, "Color")
        at = ", ".join(self.whole_number(i).code for i in node.at)
        if of.type == "Color":
            return E(f"{of}.channel({at})", "byte")
        if of.type.endswith("[]"):
            return E(f"{of}.get({at})", of.type[:-2])
        self.fail(node, f"[...] of {of.type} cannot be converted.")

    def _shown(self, node) -> str:
        return node.name if node.kind == "name" else "dst"

    def whole_number(self, node) -> E:
        value = self.number(node)
        return value if value.type in INTS else E(f"cs.whole({value.code})", "int")

    def _axis(self, node) -> str:
        var = self.find(node.name) if node.kind == "name" else None
        return var.axis if var is not None else ""

    def _unary_value(self, node) -> E:
        if node.sign == "!":
            return E(f"cs.no({self.truth(node.a).code})", "bool")
        a = self.number(node.a)
        type_ = "double" if a.type == "double" else "long" if a.type in ("uint", "long") else "int"
        if node.sign == "+":
            return a
        if node.sign == "~":
            return E(f"~{a}", a.type if a.type in ("uint", "long") else "int", False) if a.type != "uint" else E(f"cs.wrap(~{a}, 32, False)", "uint")
        return E(f"-{a}", type_, False)

    def truth(self, node) -> E:
        value = self.value(node)
        if value.type != "bool":
            self.fail(node, f"a condition was expected, not {value.type}.")
        return value

    def _binary_value(self, node) -> E:
        sign = node.sign
        if sign in ("&&", "||"):
            a, b = self.truth(node.a), self.truth(node.b)
            if sign == "&&":
                return E(f"cs.both({a.code}, {b.code})", "bool")
            return E(f"{a} | {b}", "bool", False)
        return self.calculated(node, sign, self.value(node.a), self.value(node.b))

    def calculated(self, node, sign: str, a: E, b: E) -> E:
        types, wide = (a.type, b.type), a.wide or b.wide
        if "null" in types and sign in ("==", "!="):
            return E("True", "bool")
        if a.type == b.type and a.type in ("bool", "Color", "string", "Blend") and sign in ("==", "!="):
            same = {"Color": f"{a}.same({b.code})", "bool": f"np.equal({a.code}, {b.code})"}.get(a.type, f"({a} == {b})")
            return E(same if sign == "==" else f"cs.no({same})", "bool")
        if types == ("bool", "bool") and sign in ("&", "|", "^"):
            return E(f"{a} {sign} {b}", "bool", False)
        if "string" in types and sign == "+":
            return E(f"{a if a.type == 'string' else f'str({a.code})'} + {b if b.type == 'string' else f'str({b.code})'}", "string", False)
        if not all(t in INTS or t == "double" for t in types):
            self.fail(node, f"“{sign}” between {a.type} and {b.type} cannot be converted.")
        if sign in ("<", ">", "<=", ">=", "==", "!="):
            if sign in ("==", "!="):
                return E(f"{a} {sign} {b}", "bool", False)
            return E(f"{a} {sign} {b}", "bool", False)
        if "double" in types:
            if sign == "/":
                exact = b.fixed and float(b.code) != 0
                return E(f"{a} / {b}" if exact else f"cs.per({a.code}, {b.code})", "double", not exact, wide)
            if sign == "%":
                return E(f"cs.mod({a.code}, {b.code})", "double", wide=wide)
            if sign not in ("+", "-", "*"):
                self.fail(node, f"“{sign}” needs whole numbers.")
            return E(f"{a} {sign} {b}", "double", False, wide)
        if sign in ("<<", ">>"):
            type_ = a.type if a.type in ("uint", "long") else "int"
            code = E(f"{a} {sign} ({b.code} & {63 if type_ == 'long' else 31})" if not b.fixed else f"{a} {sign} {b}", type_, False, wide)
            return code if sign == ">>" or type_ != "uint" else E(f"cs.wrap({code.code}, 32, False)", "uint", wide=wide)
        small = [t if t in ("uint", "long") else "int" for t in types]
        if "long" in small or sorted(small) == ["int", "uint"] and not (a.fixed and a.type == "int" or b.fixed and b.type == "int"):
            type_ = "long"
            a, b = (v if v.fixed or v.type == "long" else E(f"cs.long({v.code})", "long") for v in (a, b))
        else:
            type_ = "uint" if "uint" in small else "int"
            if type_ == "uint":
                a, b = (v if v.fixed or v.type == "uint" else E(f"cs.long({v.code})", "uint") for v in (a, b))
        if sign in ("/", "%"):
            return E(f"cs.{'div' if sign == '/' else 'mod'}({a.code}, {b.code})", type_, wide=wide)
        code = f"{a} {sign} {b}"
        if type_ == "uint" and sign in ("+", "-", "*"):
            return E(f"cs.wrap({code}, 32, False)", "uint", wide=wide)
        return E(code, type_, False, wide)

    def _choose_value(self, node) -> E:
        test, a, b = self.truth(node.test), self.value(node.a), self.value(node.b)
        type_ = a.type
        if a.type != b.type:
            if not all(v.type in INTS or v.type == "double" for v in (a, b)):
                self.fail(node, f"“? :” with {a.type} and {b.type} cannot be converted.")
            type_ = "double" if "double" in (a.type, b.type) else "long" if "long" in (a.type, b.type) else "int"
        return E(f"cs.pick({test.code}, {self.as_type(a, type_, node)}, {self.as_type(b, type_, node)})", type_)

    def _cast_value(self, node) -> E:
        type_, a = self.type_of(node, node.type), self.value(node.a)
        if type_ in INTS and (a.type in INTS or a.type == "double"):
            return E(self.narrowed(a, type_), type_, a.tight or a.code != self.narrowed(a, type_), a.wide)
        if type_ == "double" and a.type in INTS:
            return E(self.as_type(a, type_, node), type_, wide=a.wide)
        if type_ == a.type:
            return a
        self.fail(node, f"{a.type} cannot be made into {node.type[0]}.")

    def _assign_value(self, node) -> E:
        self.fail(node, "a value cannot be stored and used in the same step. Write it as two steps." if not getattr(node, "step", False)
                  else "“++” and “--” can only stand on their own.")

    def _new_value(self, node) -> E:
        items = [self.value(i) for i in node.items] if node.type not in ("Surface", "PropertyBasedEffectConfigToken", "RenderArgs") else []
        name = node.type.rpartition(".")[2]
        if node.type.startswith("UserBlendOps."):
            if name.removesuffix("BlendOp") in MODES:
                return E(f'"{name.removesuffix("BlendOp")}"', "Blend")
        elif node.type.startswith("UnaryPixelOps."):
            if name in ("Desaturate", "Invert") and not items:
                return E("cs.gray" if name == "Desaturate" else "cs.inverted", "Unary")
            if name == "HueSaturationLightness" and len(items) == 3:
                return E(f"(lambda c, how=({', '.join(i.code for i in items)}): cs.turned(c, *how))", "Unary")
        elif name == "Random":
            return E(f"cs.Random(src{''.join(', ' + i.code for i in items[:1])})", "Random")
        elif name == "HsvColor" and len(items) == 3:
            return E(f"cs.Hsv({', '.join(i.code for i in items)})", "Hsv")
        elif name in ("Point", "Pair", "Point2Int32", "Vector2Double", "Vector2Float", "Point2Double", "Point2Float") and len(items) == 2:
            return E(f"({', '.join(i.code for i in items)})", "Pair")
        elif name in ("Rectangle", "RectInt32") and len(items) == 4:
            x, y, width, height = items
            return E(f"cs.Area({x.code}, {y.code}, {x} + {width}, {y} + {height})", "Area")
        elif name in ("ColorBgra", "ColorBgra32"):
            return E(f"cs.Color({', '.join(i.code for i in items)}{', 255' * (len(items) == 3)})", "Color") if items else E("cs.CLEAR", "Color")
        elif name == "Surface":
            return E("cs.CLEAR", "NewSurface")
        elif name == "GaussianBlurEffect":
            return E("", "Blur")
        elif name == "PropertyBasedEffectConfigToken":
            return E("", "Token")
        self.fail(node, f"“new {node.type}” cannot be converted.")

    def _array_value(self, node) -> E:
        items, sizes = node.items, []
        if items is None:
            type_ = self.type_of(node, (node.type, 0))
            if type_ not in _ZERO and type_ not in INTS:
                self.fail(node, f"an array of {node.type} cannot be converted.")
            sizes = [self.whole_number(s).code for s in node.sizes]
            return E(f"cs.Array.new(({', '.join(sizes)},), {_ZERO.get(type_, '0')})", type_ + "[]")
        while True:
            sizes.append(len(items))
            if not items or not isinstance(items[0], list):
                break
            items = [i for row in items for i in row]
            sizes[-1:] = [sizes[-1]]
        whole = []
        size = 1
        for count in sizes:
            whole.append(count // size)
            size = count
        values = [self.value(i) for i in items]
        type_ = self.type_of(node, (node.type, 0)) if node.type else next((v.type for v in values if v.type == "double"), values[0].type if values else "int")
        return E(f"cs.Array(({', '.join(map(str, whole))},), [{', '.join(self.as_type(v, type_, node) for v in values)}])", type_ + "[]")

    def _call_value(self, node) -> E:
        if any(i.kind in ("out", "fresh") for i in node.items):
            self.fail(node, "a function with “out” or “ref” can only be called on its own or for one variable.")
        if node.a.kind == "name":
            if node.a.name in self.functions:
                return self.own(node)
            self.fail(node, f"“{node.a.name}” cannot be converted.")
        if node.a.kind != "member":
            self.fail(node, "this call cannot be converted.")
        path = self._path(node.a)
        made = self._static(node, path) if path else None
        if made is None and not (path and path.split(".")[0] not in ("EnvironmentParameters", "Environment")):
            made = self._method(node, self.value(node.a.a), node.a.name)
        if made is None:
            self.fail(node, f"“{path or node.a.name}” cannot be converted.")
        return made

    def _static(self, node, path: str):
        head, _, name = path.rpartition(".")
        if head in ("EnvironmentParameters", "Environment") or path.startswith("Environment."):
            if name in ("GetSelection", "GetSelectionAsPdnRegion"):
                return E("src.selection", "Area", wide=True)
            if name.startswith("GetSourceBitmap"):
                return E("src", "Surface")
            return None
        items = [self.value(i) for i in node.items]
        codes, numbers = [i.code for i in items], all(i.type in INTS or i.type == "double" for i in items)
        joined = ", ".join(codes)
        if head == "Math" and numbers and items:
            if name in _MATH:
                return E(f'cs.number("{_MATH[name]}", {joined})', "double")
            type_ = "double" if any(i.type == "double" for i in items) else "long" if any(i.type in ("long", "uint") for i in items) else "int"
            simple = {"Min": "cs.lesser", "Max": "cs.greater", "Clamp": "cs.limit", "Abs": "abs"}.get(name)
            if simple:
                return E(f"{simple}({joined})", type_)
            if name == "Pow":
                return E(f"cs.power({joined})", "double")
            if name == "Log":
                return E(f'cs.number("log", {codes[0]})' + (f' / cs.number("log", {codes[1]})' if len(codes) > 1 else ""), "double", len(codes) == 1)
            if name == "Round":
                return E(f'cs.number("round", {codes[0]}{", " + codes[1] if len(codes) > 1 and items[1].type == "int" else ""})', "double")
            if name == "Sign":
                return E(f'cs.whole(cs.number("sign", {joined}))', "int")
        if name in ("ClampToByte", "Clamp") and numbers and head in ("Int32Util", "DoubleUtil", "FloatUtil", "SingleUtil", "Utility"):
            if name == "ClampToByte":
                return E(f"cs.limit(cs.whole({codes[0]}), 0, 255)", "byte")
            return E(f"cs.limit({joined})", "double" if any(i.type == "double" for i in items) else "int")
        if head in ("Convert", "int", "double") and name in ("ToInt32", "ToDouble", "ToByte") and numbers:
            code = {"ToInt32": f'cs.whole(cs.number("round", {joined}))', "ToDouble": f"cs.real({joined})",
                    "ToByte": f'cs.byte(cs.number("round", {joined}))'}[name]
            return E(code, {"ToInt32": "int", "ToDouble": "double", "ToByte": "byte"}[name])
        if head in ("ColorBgra", "ColorBgra32", "Color", "ManagedColor"):
            return self._color(name, items, codes)
        if head == "HsvColor" and name in ("FromColor", "FromColorBgra") and items:
            return E(f"{items[0]}.hsv()", "Hsv")
        if head in ("RandomNumber", "RandomNumberGenerator"):
            self.used_random = True
            return self._method(node, E("chance", "Random"), name)
        if head == "Pair" and name == "Create" or name == "Create" and head in ("Point", "Vector2Double"):
            return E(f"({joined})", "Pair")
        if head == "LayerBlendModeUtil" and name == "CreateCompositionOp" or head.startswith("UserBlendOps") and name == "CreateBlendOp":
            return items[0] if items and items[0].type == "Blend" else None
        if head.startswith("UserBlendOps.") and name == "ApplyStatic" and head[13:].removesuffix("BlendOp") in MODES and len(codes) == 2:
            return E(f'cs.blend("{head[13:].removesuffix("BlendOp")}", {joined})', "Color")
        if path in ("double.IsNaN", "float.IsNaN"):
            return E(f"np.isnan({joined})", "bool")
        return None

    def _color(self, name: str, items: list, codes: list):
        order = {"FromBgr": (0, 1, 2), "FromBgra": (0, 1, 2, 3), "FromBgraClamped": (0, 1, 2, 3), "FromBgrClamped": (0, 1, 2),
                 "FromRgb": (2, 1, 0), "FromRgba": (2, 1, 0, 3), "FromArgb": (3, 2, 1, 0) if len(items) == 4 else (2, 1, 0)}.get(name)
        if order and len(items) == len(order) and all(i.type in INTS or i.type == "double" for i in items):
            maker = "cs.clamped" if "Clamped" in name else "cs.Color"
            if maker == "cs.Color":
                codes = [i.code if i.type == "byte" else self.narrowed(i, "byte") for i in items]
            return E(f"{maker}({', '.join(codes[i] for i in order)}{', 255' if len(order) == 3 else ''})", "Color")
        if name == "FromColor" and items and items[0].type == "Color":
            return items[0]
        if name == "FromArgb" and len(items) == 2 and items[1].type == "Color":
            return E(f'{items[1]}.but(True, "a", {self.narrowed(items[0], "byte")})', "Color")
        if name == "Lerp" and len(items) == 3:
            return E(f"cs.lerp({', '.join(codes)})", "Color")
        return None

    def _method(self, node, of: E, name: str):
        if of.type in ("Blur", "Token", "Nothing"):
            return E("", "Nothing")
        if of.type == "Surface":
            if name in ("Lock", "AsRegionPtr", "OffsetView", "LockBgra32", "Cast", "AsRegion", "ToBitmap"):
                return of
            if name == "GetPoint":
                return self._index_value(N("index", node.line, a=node.a.a, at=node.items))
            if name.startswith("GetBilinearSample") and of.code == "src" and len(node.items) >= 2:
                edge = {"GetBilinearSample": "none", "GetBilinearSampleClamped": "clamp", "GetBilinearSampleWrapped": "wrap",
                        "GetBilinearSampleReflected": "mirror"}.get(name)
                if edge:
                    return E(f'src.smooth({self.number(node.items[0]).code}, {self.number(node.items[1]).code}, "{edge}")', "Color")
            return None
        items = [self.value(i) for i in node.items]
        joined = ", ".join(i.code for i in items)
        if of.type == "Color":
            if name == "GetIntensityByte":
                return E(f"{of}.intensity", "byte")
            if name == "GetIntensity":
                return E(f"{of}.intensity / 255", "double", False)
            if name in ("ToColor", "ToColorBgra", "GetBgra32", "GetSrgb", "ToColorBgra32"):
                return of
            if name == "NewAlpha" and len(items) == 1:
                return E(f'{of}.but(True, "a", {self.narrowed(items[0], "byte")})', "Color")
            if name == "ToHsvColor":
                return E(f"{of}.hsv()", "Hsv")
            if name == "Equals" and items and items[0].type == "Color":
                return E(f"{of}.same({joined})", "bool")
        if of.type == "Hsv" and name in ("ToColor", "ToColorBgra"):
            return E(f"{of}.color()", "Color")
        if of.type == "Blend" and name == "Apply" and len(items) == 2 and items[0].type == items[1].type == "Color":
            return E(f"cs.blend({of.code}, {joined})", "Color")
        if of.type == "Unary" and name == "Apply" and len(items) == 1 and items[0].type == "Color":
            return E(f"{of}({joined})", "Color")
        if of.type == "Random":
            single = "" if self.pixels or self.function else "True"
            if name in ("NextDouble", "NextSingle"):
                return E(f"{of}.number({single})", "double")
            if name == "Next" and len(items) <= 2:
                items = ["0", "2147483647"] if not items else ["0", items[0].code] if len(items) == 1 else [i.code for i in items]
                return E(f"{of}.between({', '.join(items)}{', True' if single else ''})", "int")
        if of.type == "Area":
            if name in ("GetBoundsInt", "GetBounds", "GetSelection", "GetSelectionAsPdnRegion"):
                return of
            if name in ("Contains", "IsVisible") and len(items) in (1, 2):
                return E(f"{of}.holds({joined if len(items) == 2 else '*' + str(items[0])})", "bool")
        if of.type.endswith("[]") and name == "GetLength":
            return E(f"{of}.sizes[{joined}]", "int")
        return None

    def own(self, node) -> E:
        function = self.functions[node.a.name]
        if len(node.items) != len(function.params):
            self.fail(node, f"“{function.name}” needs {len(function.params)} values.")
        codes = [self.mask or "True"] if self.needs_mask(function) else []
        for item, param in zip(node.items, function.params):
            if item.kind == "fresh":
                var = self.declare(item.name, self.type_of(item, item.type) if item.type[0] != "var" else self.type_of(param, param.type))
                codes.append(_ZERO.get(var.type, "0"))
                continue
            value = self.value(item.a if item.kind == "out" else item)
            type_ = self.type_of(param, param.type) + "[]" * bool(param.type[1])
            if type_ == "Surface" and value.code != "src":
                self.fail(node, "only src can be given to a function, not a picture that was calculated.")
            codes.append(value.code if type_ == "Surface" else self.as_type(value, type_, node))
        return E(f"{function.name}_({', '.join(codes)})", self.type_of(function, function.type) + "[]" * bool(function.type[1]))

    def needs_mask(self, function) -> bool:
        return bool(self.changes(function)) or any(n.kind == "for" for n in _all(function.body))

    def changes(self, function, seen=()) -> set:
        if function.name in seen:
            raise NotPossible(f"Line {function.line}: “{function.name}” calls itself. That cannot be converted.")
        if function.name not in self.writes:
            own = {p.name for p in function.params} | {n.name for n in _all(function.body) if n.kind in ("declare", "fresh")}
            fields = {f.name for f in self.fields}
            out = {_root(n.target) for n in _all(function.body) if n.kind == "assign"} & fields - own
            for n in _all(function.body):
                if n.kind == "call" and n.a.kind == "name" and n.a.name in self.functions:
                    out |= self.changes(self.functions[n.a.name], (*seen, function.name))
            self.writes[function.name] = out
        return self.writes[function.name]

    mask = ""

    def body(self, statements: list) -> None:
        self.scopes.append({})
        before = len(self.lines)
        self.several(statements)
        if len(self.lines) == before:
            self.line("pass")
        self.scopes.pop()

    def several(self, statements: list) -> None:
        for i, node in enumerate(statements):
            getattr(self, "do_" + node.kind)(node)
            if node.kind in ("break", "continue", "return"):
                return
            left = _stops(node)
            if left and i + 1 < len(statements):
                frame = self.frames[-1]
                mask = self.fresh("m")
                self.line(f"{mask} = {f'cs.both({self.mask}, {frame.go})' if self.mask else frame.go}")
                self.mask = mask

    def do_block(self, node) -> None:
        if node.body:
            self.scopes.append({})
            self.several(node.body)
            self.scopes.pop()

    def do_several(self, node) -> None:
        self.several(node.body)

    def do_declare(self, node) -> None:
        type_ = self.type_of(node, node.type)
        if node.value is not None and self._called_out(node.value):
            var = self.declare(node.name, type_ if type_ != "var" else self.type_of(node, self.functions[node.value.a.name].type), node.type[1])
            self._with_outs(node.value, var.code)
            return
        if node.value is None or node.value.kind == "null":
            var = self.declare(node.name, type_, node.type[1])
            if type_ in ("Surface", "Token", "Blur", "Nothing"):
                self._no_code(node, var, type_)
            elif not var.sizes:
                self.line(f"{var.code} = {_ZERO.get(type_, '0')}")
            else:
                self.line(f"{var.code} = cs.Array((0,), [])")
            return
        value = self.value(node.value)
        if type_ == "var":
            type_ = value.type.removesuffix("[]")
        if value.type in ("Surface", "NewSurface", "Token", "Blur", "Nothing"):
            var = self.declare(node.name, "Surface" if value.type == "NewSurface" else value.type)
            if value.type == "Surface":
                var.code = value.code
            else:
                self._no_code(node, var, var.type)
            return
        if value.type == type_ == "Area" and re.fullmatch(r"rect|src\.selection|cs\.Area\(0, 0, ctx\.width, ctx\.height\)", value.code):
            var = self.declare(node.name, "Area")
            var.code, var.wide, var.fixed = value.code, True, True
            return
        is_array = value.type.endswith("[]")
        if is_array != bool(node.type[1]) and node.type[0] != "var":
            self.fail(node, f"a value of the type {value.type} cannot be stored here.")
        code = value.code if is_array else self.as_type(value, type_, node)
        var = self.declare(node.name, type_, int(is_array))
        var.wide = value.wide
        self.line(f"{var.code} = {code}")

    def _no_code(self, node, var, type_: str) -> None:
        if type_ == "Surface":
            self.line(f"{var.code} = cs.CLEAR")

    def _called_out(self, node) -> bool:
        return node.kind == "call" and node.a.kind == "name" and node.a.name in self.functions and any(p.out for p in self.functions[node.a.name].params)

    def _with_outs(self, node, target: str) -> None:
        function = self.functions[node.a.name]
        call = self.own(node)
        names, after = [target or "_"], []
        for item, param in zip(node.items, function.params):
            if not param.out:
                continue
            if item.kind == "fresh":
                names.append(self.find(item.name).code)
            elif item.kind == "out":
                name = self.fresh("got")
                names.append(name)
                after.append((item.a, E(name, self.type_of(param, param.type))))
            else:
                self.fail(node, "“out” or “ref” is missing.")
        self.line(f"{', '.join(names)} = {call.code}")
        for target_, value in after:
            self.store(target_, value)

    def do_do(self, node) -> None:
        a = node.a
        if a.kind == "assign":
            if a.value.kind == "assign" and not a.sign:
                self.do_do(N("do", node.line, a=a.value))
                self.store(a.target, self.value(a.value.target))
                return
            if not a.sign and self._called_out(a.value):
                name = self.fresh("got")
                self._with_outs(a.value, name)
                self.store(a.target, E(name, self.type_of(node, self.functions[a.value.a.name].type)))
                return
            if a.target.kind == "member" and a.target.name == "EnvironmentParameters":
                return
            if a.value.kind == "null":
                return
            if a.sign:
                old = self.value(a.target)
                value = self.calculated(node, a.sign, old, self.value(a.value))
                self.store(a.target, E(self.as_type(value, old.type, node), old.type, wide=old.wide))
            else:
                self.store(a.target, self.value(a.value))
            return
        if a.kind != "call":
            self.fail(node, "this cannot be converted.")
        if self._called_out(a):
            self._with_outs(a, "")
            return
        if self._special(a):
            return
        value = self.value(a)
        if value.code:
            self.line(value.code)

    def _special(self, node) -> bool:
        if node.a.kind != "member":
            return False
        name, items = node.a.name, node.items
        if name in ("Dispose", "WriteLine", "Write") or self._path(node.a) == "Debug.Assert":
            return True
        if self._path(node.a) == "Array.Sort" and len(items) == 1:
            self.line(f"{self.value(items[0])}.sort()")
            return True
        if self._path(node.a):
            return False
        of = self.value(node.a.a)
        if of.type == "Surface" and name in ("CopySurface", "CopyFrom") and items:
            self.picture(node, node.a.a, self.pixels_of(items[0]))
            return True
        if of.type == "Surface" and name in ("Clear", "Fill") and items:
            self.picture(node, node.a.a, self.value(items[-1]).code)
            return True
        if of.type == "Blend" and name == "Apply" and len(items) >= 3:
            pictures = [i for i in items if self.value(i).type == "Surface"]
            if len(pictures) == 2:
                pictures.insert(1, pictures[0])
            if len(pictures) == 3:
                self.picture(node, pictures[0], f"cs.blend({of.code}, {self.pixels_of(pictures[1])}, {self.pixels_of(pictures[2])})")
                return True
        if of.type == "Unary" and name == "Apply" and len(items) >= 2:
            pictures = [i for i in items if self.value(i).type == "Surface"]
            if pictures:
                self.picture(node, pictures[0], f"{of}({self.pixels_of(pictures[-1])})")
                return True
        if of.type == "Token" and name == "SetPropertyValue" and len(items) == 2 and self.value(items[0]).code == "radius":
            self.radius[_root(node.a.a)] = self.number(items[1])
            self._reach(items[1])
            return True
        if of.type == "Blur" and name == "SetRenderInfo" and len(items) == 3:
            self.blur[_root(node.a.a)] = [i.items[0] if i.kind == "new" and i.items else i for i in items]
            return True
        if of.type == "Blur" and name == "Render":
            if _root(node.a.a) not in self.blur:
                self.fail(node, "SetRenderInfo is missing before this.")
            token, target, source = self.blur[_root(node.a.a)]
            radius = self.radius.get(_root(token), E("2", "int"))
            self.picture(node, target, f"src.blurred({self.pixels_of(source)}, {radius.code})")
            return True
        return False

    def _reach(self, node) -> None:
        def text(n):
            if n.kind == "number":
                return self._number_value(n).code
            if n.kind == "binary" and n.sign in "+-*/":
                return f"({text(n.a)} {n.sign} {text(n.b)})"
            if n.kind == "cast":
                return text(n.a)
            var = self.find(n.name) if n.kind == "name" else None
            if var is None or not hasattr(var, "setting") or var.setting["type"] not in ("int", "float"):
                self.fail(n, "the radius of the blur can only be calculated from the settings.")
            return var.setting["id"]
        code = text(node)
        self.reach = f"{code} * 1.5 + 2" if self.reach == "0" else f"max({self.reach}, {code} * 1.5 + 2)"

    def pixels_of(self, node) -> str:
        value = self.value(node)
        if value.type != "Surface":
            self.fail(node, "a picture was expected.")
        return "src.here" if value.code == "src" else value.code

    def picture(self, node, target, code: str) -> None:
        var = self.value(target).code
        if var == "src":
            self.fail(node, "src cannot be changed.")
        self.line(f"{var} = {self.changed(var, code)}")

    def changed(self, old: str, new: str) -> str:
        return f"cs.put({self.mask}, {old}, {new})" if self.mask else new

    def store(self, target, value: E) -> None:
        if target.kind == "name":
            var = self.find(target.name)
            if var is None:
                self.fail(target, f"“{target.name}” cannot be converted.")
            if value.type == "Surface" or var.type in ("Token", "Blur", "Nothing"):
                if var.type == "Surface":
                    self.fail(target, "a picture can only be given a name where it is declared. Use CopySurface to copy it.")
                return
            if value.type == "NewSurface":
                self.line(f"{var.code} = cs.CLEAR")
                return
            if var.axis:
                self.fail(target, "a loop over the pixels must go to every one of them.")
            if var.sizes:
                self.line(f"{var.code} = {value.code}")
                return
            if hasattr(var, "fixed"):
                self.fail(target, f"“{target.name}” cannot be changed later.")
            var.wide = var.wide or value.wide
            self.line(f"{var.code} = {self.changed(var.code, self.as_type(value, var.type, target))}")
            return
        if target.kind == "member":
            of = self.value(target.a)
            part = {"Color": {"R": "r", "G": "g", "B": "b", "A": "a"}, "Hsv": {"Hue": "h", "Saturation": "s", "Value": "v"}}.get(of.type, {}).get(target.name)
            if part is None:
                self.fail(target, f"“{target.name}” cannot be changed.")
            code = self.as_type(value, "byte" if of.type == "Color" else "int", target)
            self._replace(target.a, E(f'{of}.but({self.mask or "True"}, "{part}", {code})', of.type))
            return
        if target.kind == "index":
            of = self.value(target.a)
            if of.type == "Surface":
                if of.code == "src":
                    self.fail(target, "src cannot be changed.")
                if [self._axis(at) for at in target.at] != ["x", "y"]:
                    self.fail(target, f"only {self._shown(target.a)}[x, y] itself can be changed, in loops over x and y, not pixels next to it.")
                if value.type != "Color":
                    self.fail(target, "a color was expected.")
                self.line(f"{of.code} = {self.changed(of.code, value.code)}")
                return
            at = ", ".join(self.whole_number(i).code for i in target.at)
            if of.type == "Color" and len(target.at) == 1:
                self._replace(target.a, E(f'{of}.but_channel({self.mask or "True"}, {at}, {self.as_type(value, "byte", target)})', "Color"))
                return
            if of.type.endswith("[]"):
                self.line(f"{of}.put({self.mask or 'True'}, {self.as_type(value, of.type[:-2], target)}, {at})")
                return
        self.fail(target, "nothing can be stored here.")

    def _replace(self, target, value: E) -> None:
        mask, self.mask = self.mask, ""
        self.store(target, value)
        self.mask = mask

    def do_if(self, node) -> None:
        test, mask = self.truth(node.test).code, self.mask
        if test == "True":
            self.do_block(N("block", node.line, body=node.then))
            return
        then = self.fresh("m")
        self.line(f"{then} = {f'cs.both({mask}, {test})' if mask else test}")
        if node.then:
            self.line(f"if cs.some({then}):")
            self._inside(then, node.then)
        if node.other:
            other = self.fresh("m")
            self.line(f"{other} = {f'cs.minus({mask}, {then})' if mask else f'cs.no({then})'}")
            self.line(f"if cs.some({other}):")
            self._inside(other, node.other)
        self.mask = mask

    def _inside(self, mask: str, statements: list) -> None:
        before, self.mask = self.mask, mask
        self.depth += 1
        self.body(statements)
        self.depth -= 1
        self.mask = before

    def do_switch(self, node) -> None:
        value, mask, name = self.value(node.a), self.mask, self.fresh("k")
        self.line(f"{name} = {value.code}")
        parts, taken = [], []
        for labels, body in node.parts:
            tests = []
            for label in labels:
                if label is not None:
                    tests.append(self.calculated(node, "==", E(name, value.type), self.value(label)).code)
            found = ""
            if tests:
                found = self.fresh("m")
                self.line(f"{found} = " + " | ".join(f"({t})" for t in tests) if len(tests) > 1 else f"{found} = {tests[0]}")
                taken.append(found)
            parts.append((found, None in labels, body))
        for found, other, body in parts:
            if other:
                rest = " | ".join(taken)
                found = self.fresh("m")
                self.line(f"{found} = {f'cs.no({rest})' if rest else 'True'}")
                if len(parts) > 1 and any(p[1] and p[0] for p in parts):
                    own = next(p[0] for p in parts if p[1])
                    self.line(f"{found} = {found} | {own}")
            if body and body[-1].kind == "break":
                body = body[:-1]
            elif body and body[-1].kind not in ("return", "continue") and not _stops(body[-1:]) :
                self.fail(body[-1], "a “break;” is missing at the end of this case.")
            if mask:
                self.line(f"{found} = cs.both({mask}, {found})")
            if not body:
                continue
            frame = None
            if "break" in _stops(body):
                frame = SimpleNamespace(kind="switch", go=self.fresh("go"), on="", grid=False)
                self.line(f"{frame.go} = {found}")
                self.frames.append(frame)
            self.line(f"if cs.some({found}):")
            self._inside(found, body)
            if frame:
                self.frames.pop()
        self.mask = mask

    def _leave(self, node, frames: list) -> None:
        names = dict.fromkeys(name for f in frames for name in (f.on, f.go) if name)
        for name in names:
            self.line(f"{name} = {f'cs.minus({name}, {self.mask})' if self.mask else 'False'}")

    def do_break(self, node) -> None:
        for i in range(len(self.frames) - 1, -1, -1):
            if self.frames[i].kind in ("loop", "switch"):
                if self.frames[i].grid:
                    self.fail(node, "“break” in the loop over the pixels cannot be converted.")
                self._leave(node, self.frames[i:])
                return
        self.fail(node, "“break” does not belong here.")

    def do_continue(self, node) -> None:
        for i in range(len(self.frames) - 1, -1, -1):
            if self.frames[i].kind == "loop":
                inner = self.frames[i]
                self._leave(node, [*self.frames[i + 1:], SimpleNamespace(on="", go=inner.go)])
                return
        self.fail(node, "“continue” does not belong here.")

    def do_return(self, node) -> None:
        if any(f.grid for f in self.frames):
            self.fail(node, "“return” in the loop over the pixels cannot be converted. Use “continue”.")
        function = self.function
        if node.a is not None and function is not None:
            code = self.as_type(self.value(node.a), function.result, node)
            self.line(f"result_ = {self.changed('result_', code)}")
        self._leave(node, self.frames)

    def do_for(self, node) -> None:
        axis = self._grid_axis(node)
        if axis:
            self._grid(node, axis)
            return
        mask = self.mask
        self.scopes.append({})
        self.several(node.first)
        own = {n.name for n in node.first if n.kind == "declare"}
        if node.test is not None and self.truth(node.test).wide or any(self._is_wide(n) for n in ([node.test] if node.test is not None else [])):
            self.fail(node, "this loop goes over the whole picture to find something out. Only loops that store every pixel in dst[x, y] can be converted.")
        if any(n.kind == "declare" for n in _all(node.body)) or True:
            on, rounds, stops = self.fresh("on"), self.fresh("rounds"), _stops(node.body)
        frame = SimpleNamespace(kind="loop", on=on, go=self.fresh("go") if stops else "", grid=False)
        self.line(f"{on} = {mask or 'True'}")
        self.line(f"{rounds} = cs.Rounds()")
        self.line("while True:")
        self.depth += 1

        def test():
            if node.test is not None:
                self.line(f"{on} = cs.both({on}, {self.truth(node.test).code})")
            self.line(f"if not cs.some({on}):")
            self.line("    break")
        if not node.late:
            test()
        self.line(f"{rounds}.next()")
        self.frames.append(frame)
        if frame.go:
            self.line(f"{frame.go} = {on}")
        self.mask = on
        self.scopes.append({})
        self.several(node.body)
        self.scopes.pop()
        self.frames.pop()
        for step in node.step:
            self.mask = "" if step.a.kind == "assign" and _root(step.a.target) in own else on
            self.do_do(step)
        if node.late:
            test()
        self.depth -= 1
        self.scopes.pop()
        self.mask = mask

    def _is_wide(self, node) -> bool:
        for part in [node, *_all(node)]:
            if part.kind == "name":
                var = self.find(part.name)
                if var is not None and var.wide:
                    return True
            if part.kind == "member" and part.name in ("Width", "Height", "Right", "Bottom", "Left", "Top"):
                return True
        return False

    def _grid_axis(self, node) -> str:
        if len(node.first) != 1 or node.test is None or node.late:
            return ""
        first = node.first[0]
        name = first.name if first.kind == "declare" else _root(first.a.target) if first.kind == "do" and first.a.kind == "assign" else ""
        if not name:
            return ""
        for part in _all(node.body):
            if part.kind == "assign":
                target = part.target
                while target.kind == "member":
                    target = target.a
                if target.kind == "index" and len(target.at) == 2 and self._maybe_surface(target.a):
                    for at, axis in zip(target.at, "xy"):
                        if at.kind == "name" and at.name == name or self.pixels < 2 and any(p.kind == "name" and p.name == name for p in _all(at)):
                            return axis
        return ""

    def _maybe_surface(self, node) -> bool:
        var = self.find(node.name) if node.kind == "name" else None
        return var is not None and var.type == "Surface"

    def _grid(self, node, axis: str) -> None:
        first, test, step = node.first[0], node.test, node.step
        name = first.name if first.kind == "declare" else _root(first.a.target)
        start = first.value if first.kind == "declare" else first.a.value
        plain = len(step) == 1 and step[0].a.kind == "assign" and step[0].a.sign == "+" and _root(step[0].a.target) == name and (
            step[0].a.value.kind == "number" and step[0].a.value.text == "1")
        if not plain or test.kind != "binary" or test.sign not in ("<", "<=") or test.a.kind != "name" or test.a.name != name or start is None:
            self.fail(node, f"a loop over the pixels must look like: for (int {name} = rect.{'Left' if axis == 'x' else 'Top'}; "
                            f"{name} < rect.{'Right' if axis == 'x' else 'Bottom'}; {name}++)")
        self._look_for_carried(node, name)
        low, high = self.whole_number(start), self.whole_number(test.b)
        edges = ("left", "right", "width") if axis == "x" else ("top", "bottom", "height")
        everything = low.code in ("0", f"rect.{edges[0]}") and high.code in (f"ctx.{edges[2]}", f"rect.{edges[1]}")
        mask = self.mask
        self.scopes.append({})
        var = self.declare(name, "int") if first.kind == "declare" else self.find(name)
        if var is None:
            self.fail(node, f"“{name}” cannot be converted.")
        var.axis = axis
        self.line(f"{var.code} = src.{axis}")
        if not everything:
            here = self.fresh("m")
            inside = f"cs.within({var.code}, {low.code}, {high.code}{' + 1' if test.sign == '<=' else ''})"
            self.line(f"{here} = {f'cs.both({mask}, {inside})' if mask else inside}")
            self.mask = here
        frame = SimpleNamespace(kind="loop", on="", go=self.fresh("go") if "continue" in _stops(node.body) else "", grid=True)
        if frame.go:
            self.line(f"{frame.go} = {self.mask or 'True'}")
        self.frames.append(frame)
        self.pixels += 1
        self.several(node.body)
        self.pixels -= 1
        self.frames.pop()
        self.scopes.pop()
        if first.kind != "declare":
            var.axis = ""
        self.mask = mask

    def _look_for_carried(self, loop, own: str) -> None:
        inside = {n.name for n in _all(loop.body) if n.kind in ("declare", "fresh")}
        stored = set()
        for n in _all(loop.body):
            if n.kind == "assign":
                stored.add(_root(n.target))
            elif n.kind == "out":
                stored.add(_root(n.a))
            elif n.kind == "call" and n.a.kind == "name" and n.a.name in self.functions:
                stored |= self.changes(self.functions[n.a.name])
        risky = set()
        for name in stored - inside - {own}:
            var = self.find(name)
            if var is not None and var.type not in ("Surface", "Random") and not var.axis:
                risky.add(name)
        if not risky:
            return

        def read(node, have: set) -> None:
            if node.kind == "name":
                if node.name in risky and node.name not in have:
                    self.fail(node, f"“{node.name}” takes a value along from one pixel to the next. That cannot be converted.")
                return
            if node.kind == "assign":
                read(node.value, have)
                target, name = node.target, _root(node.target)
                for part in _all(target):
                    if part.kind == "index":
                        read(part.at if isinstance(part.at, SimpleNamespace) else N("list", part.line, items=part.at), have)
                if target.kind == "index":
                    read(N("list", node.line, items=target.at), have)
                partly = target.kind == "member" or target.kind == "index" and not (self.find(name) and self.find(name).sizes)
                if node.sign or partly:
                    read(N("name", node.line, name=name), have)
                have.add(name)
                return
            if node.kind == "call" and node.a.kind == "name" and node.a.name in self.functions:
                for item in node.items:
                    if item.kind == "out":
                        have.add(_root(item.a))
                    elif item.kind != "fresh":
                        read(item, have)
                for name in self.changes(self.functions[node.a.name]) & risky - have:
                    read(N("name", node.line, name=name), have)
                return
            for part in _parts(node):
                read(part, have)

        def follow(statements, have: set) -> set:
            for node in statements:
                if node.kind == "if":
                    read(node.test, have)
                    ways = [follow(part, set(have)) for part in (node.then, node.other) if not _stops(part[-1:]) or not part]
                    have |= set.intersection(*ways) if ways else set()
                elif node.kind == "switch":
                    read(node.a, have)
                    ways = [follow(part, set(have)) for _labels, part in node.parts]
                    if any(None in labels for labels, _part in node.parts):
                        have |= set.intersection(*ways)
                elif node.kind == "for":
                    follow(node.first, have)
                    if node.test is not None:
                        read(node.test, have)
                    after = follow([*node.body, *node.step], set(have))
                    var = {name for name in after if self.find(name) and self.find(name).sizes}
                    have |= after if node.late or self._grid_axis(node) else var
                elif node.kind in ("block", "several"):
                    follow(node.body, have)
                elif node.kind in ("break", "continue"):
                    return have
                else:
                    for part in _parts(node):
                        read(part, have)
            return have
        follow(loop.body, set())

    def write_function(self, function) -> None:
        result = self.type_of(function, function.type)
        outs = [p for p in function.params if p.out]
        function.result = result
        self.function = function
        self.scopes.append({})
        params, before = [], self.mask
        self.mask = ""
        if self.needs_mask(function):
            self.mask = "m0_"
            params.append("m0_")
        for p in function.params:
            var = self.declare(p.name, self.type_of(p, p.type), p.type[1])
            if var.type == "Surface":
                var.code = "src"
                params.append("_src")
            else:
                params.append(var.code)
        self.line(f"def {function.name}_({', '.join(params)}):")
        self.depth += 1
        changed = sorted(self.find(name).code for name in self.changes(function) if not self.find(name).sizes)
        if changed:
            self.line(f"nonlocal {', '.join(changed)}")
        body = _without_cancel(function.body)
        if len(body) and body[-1].kind == "return" and not _stops(body[:-1]) and not outs and body[-1].a is not None:
            self.several(body[:-1])
            self.line(f"return {self.as_type(self.value(body[-1].a), result + '[]' * bool(function.type[1]), body[-1])}")
        else:
            if result != "void":
                self.line(f"result_ = {_ZERO.get(result, '0')}")
            frame = SimpleNamespace(kind="function", on="", go="go_" if _stops(body) else "", grid=False)
            if frame.go:
                self.line(f"go_ = {self.mask or 'True'}")
            self.frames = [frame]
            self.several(body)
            self.frames = []
            results = ["result_" if result != "void" else "None"] * bool(outs or result != "void") + [self.find(p.name).code for p in outs]
            if results:
                self.line(f"return {', '.join(results)}")
        self.depth -= 1
        self.line("")
        self.scopes.pop()
        self.function, self.mask = None, before

    def write_render(self, function, before: bool = False) -> None:
        self.scopes.append({})
        surfaces = [p for p in function.params if self.type_of(p, p.type) == "Surface"]
        areas = [p for p in function.params if self.type_of(p, p.type) == "Area"]
        if len(surfaces) + len(areas) != len(function.params) or not surfaces or len(surfaces) > 2:
            self.fail(function, f"{function.name} has other parameters than a CodeLab script.")
        for p, code in zip(surfaces, ("out", "src")):
            self.scopes[-1][p.name] = Var(code, "Surface")
        for p in areas:
            self.scopes[-1][p.name] = Var("rect", "Area", wide=True)
        body = _without_cancel(function.body)
        frame = SimpleNamespace(kind="function", on="", go=self.fresh("go") if _stops(body[:-1]) else "", grid=False)
        if frame.go:
            self.line(f"{frame.go} = True")
        self.frames = [frame]
        self.several(body)
        self.frames, self.mask = [], ""
        self.scopes.pop()


def _header(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        found = re.match(r"\s*//\s*(Name|Submenu|Author|Version|Desc|Title)\s*:\s*(.*?)\s*$", line, re.I)
        if found and found[2]:
            out.setdefault(found[1].lower(), found[2])
        elif line.strip() and not line.strip().startswith("//"):
            break
    return out


def file_name(stem: str) -> str:
    return (re.sub(r"[^\w -]+", "_", stem).strip(" _") or "effect") + ".py"


def convert(text: str, stem: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if len(text) > 400_000:
        raise NotPossible("This script is too long.")
    try:
        out = _convert(text, stem)
        compile(out, stem, "exec")
        return out
    except SyntaxError:
        raise NotPossible("Something in this script cannot be converted.") from None
    except RecursionError:
        raise NotPossible("This script is nested too deeply.") from None


def _convert(text: str, stem: str) -> str:
    about = _header(text)
    settings, script = _settings(text)
    fields, functions = _Parser(script).script()
    by_name = {f.name: f for f in functions}
    if len(by_name) != len(functions):
        twice = next(f for f in functions if by_name[f.name] is not f)
        raise NotPossible(f"Line {twice.line}: there are two functions with the name “{twice.name}”. That cannot be converted.")
    render, prepare = by_name.pop("Render", None) or by_name.pop("OnRender", None), by_name.pop("PreRender", None)
    if render is None:
        raise NotPossible("There is no Render function in it. Only the source of effects made with CodeLab can be converted.")
    writer = _Writer(settings, fields, list(by_name.values()))
    for field in fields:
        type_ = writer.type_of(field, field.type)
        if type_ == "var":
            writer.fail(field, "“var” does not belong here.")
        writer.declare(field.name, type_, field.type[1], field=True)
    for function in by_name.values():
        writer.write_function(function)
    for field in fields:
        var = writer.find(field.name)
        if var.type in ("Token", "Blur", "Nothing"):
            continue
        if field.value is None or field.value.kind == "null":
            value = "cs.CLEAR" if var.type == "Surface" else "cs.Array((0,), [])" if var.sizes else _ZERO.get(var.type, "0")
        else:
            made = writer.value(field.value)
            value = made.code if made.type.endswith("[]") or made.type == "NewSurface" else writer.as_type(made, var.type, field)
        writer.line(f"{var.code} = {value}")
    for function in (prepare, render):
        if function is not None:
            writer.write_render(function, function is prepare)

    name = about.get("name") or about.get("title") or stem
    seed = next((s["id"] for _n, _b, s in settings if s["type"] == "seed"), None)
    plugin = {"api": 1, "name": name, "author": about.get("author", ""), "version": about.get("version", ""), "about": about.get("desc", ""),
              "menu": about.get("submenu", ""), "format": "uint8"}
    lines = [f"    {key!r}: {value!r}," for key, value in plugin.items() if value != ""]
    if writer.reach != "0":
        lines.append(f'    "reach": {writer.reach!r},')
    lines.append('    "settings": [')
    lines += [f"        {setting!r}," for _name, _base, setting in settings]
    lines.append("    ],")
    first = ["    src = cs.Source(src, ctx)", "    out, rect = src.here, src.area"]
    if writer.used_random:
        first.append(f"    chance = cs.Random(src{f', ctx.settings.{seed}' if seed else ''})")
    title = re.sub(r'["\\]+', "'", f"{name}, converted from the CodeLab script {stem}.cs")
    return "\n".join([f'"""{title}. You can change it like any other plugin."""', "import numpy as np", "", "from core.skin_maker import codelab_run as cs", "",
                      "PLUGIN = {", *(re.sub(r"^    '(\w+)'", r'    "\1"', line) for line in lines), "}", "", "",
                      "def render(src, ctx):", '    with np.errstate(all="ignore"):', "        return calculate(src, ctx)", "", "",
                      "def calculate(src, ctx):", *first, *writer.lines, "    return src.finish(out)", ""])
