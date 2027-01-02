from __future__ import annotations

import math
import os
import random
import re
import time
from typing import Callable, Optional

from core.skin_maker.scripts.raster import ScriptError


class Symbol(str):
    __slots__ = ()

    def __repr__(self):
        return str(self)


class Char(str):
    __slots__ = ()


class Nil:
    def __iter__(self):
        return iter(())

    def __bool__(self):
        return False

    def __repr__(self):
        return "()"


NIL = Nil()
_NOTHING = object()


class Pair:
    __slots__ = ("car", "cdr", "line")

    def __init__(self, car, cdr):
        self.car, self.cdr, self.line = car, cdr, 0

    def __iter__(self):
        now = self
        while isinstance(now, Pair):
            yield now.car
            now = now.cdr

    def __repr__(self):
        return written(self)


def listed(items, end=NIL):
    for item in reversed(list(items)):
        end = Pair(item, end)
    return end


class Values(tuple):
    pass


class Mistake(ScriptError):

    def __init__(self, text: str, thing=None):
        super().__init__(text)
        self.thing = thing


class _Jump(BaseException):
    def __init__(self, to, value):
        self.to, self.value = to, value


_TOKEN = re.compile(r"""\s+|;[^\n]*|\#!(?!default|eof|null|optional|rest|key)[^\n]*|\#\|.*?\|\#|(?P<quote>'|`|,@|,)|(?P<open>\#?\()|(?P<close>\))|(?P<text>"(?:\\.|[^"\\])*")
  |(?P<char>\#\\(?:x[0-9a-fA-F]+|[A-Za-z]+|.))|(?P<word>[^\s()"';`,]+)""", re.X | re.S)
_QUOTES = {"'": Symbol("quote"), "`": Symbol("quasiquote"), ",": Symbol("unquote"), ",@": Symbol("unquote-splicing")}
_CHARS = {"space": " ", "newline": "\n", "return": "\r", "tab": "\t", "nul": "\0", "null": "\0", "delete": "\x7f", "altmode": "\x1b", "backspace": "\b"}
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


def number(text: str, base: int = 10):
    if text[:2].lower() in ("#x", "#b", "#o", "#d"):
        base, text = {"x": 16, "b": 2, "o": 8, "d": 10}[text[1].lower()], text[2:]
    try:
        return int(text, base)
    except ValueError:
        if base != 10 or not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", text):
            return None
        return float(text)


def _unescaped(text: str) -> str:
    return re.sub(r"\\(x[0-9a-fA-F]{1,4}|[0-7]{1,3}|.)", lambda m: chr(int(m[1][1:], 16)) if m[1][0] == "x" and len(m[1]) > 1 else
                  chr(int(m[1], 8)) if m[1][0] in "01234567" else _ESCAPES.get(m[1], m[1]), text, flags=re.S)


def _word(text: str):
    if text[0] == "#":
        low = text.lower()
        if low in ("#t", "#true"):
            return True
        if low in ("#f", "#false"):
            return False
    found = number(text)
    return Symbol(text.lower() if text.isascii() and text.isupper() and False else text) if found is None else found


def read(source: str) -> list:
    out, open_, at, line = [], [], 0, 1

    def put(thing):
        while open_ and open_[-1][0] == "quote":
            thing = listed([_QUOTES[open_.pop()[1]], thing])
        if open_:
            open_[-1][1].append(thing)
        else:
            out.append((thing, begun[0]))
    begun = [1]
    while at < len(source):
        found = _TOKEN.match(source, at)
        if found is None:
            raise Mistake(f"Line {line}: {source[at:at + 12].splitlines()[0]!r} could not be read.")
        kind, text = found.lastgroup, found.group()
        if kind and not open_:
            begun[0] = line
        if kind == "quote":
            open_.append(("quote", text, line))
        elif kind == "open":
            open_.append((text, [], line))
        elif kind == "close":
            if not open_ or open_[-1][0] == "quote":
                raise Mistake(f"Line {line}: there is a “)” too many.")
            how, items, _line = open_.pop()
            if how == "#(":
                put(list(items))
            elif len(items) >= 3 and isinstance(items[-2], Symbol) and items[-2] == ".":
                put(listed(items[:-2], items[-1]))
            else:
                made = listed(items)
                if items:
                    made.line = _line
                put(made)
        elif kind == "text":
            put(_unescaped(text[1:-1]))
        elif kind == "char":
            name = text[2:]
            put(Char(name if len(name) == 1 else chr(int(name[1:], 16)) if re.fullmatch(r"x[0-9a-fA-F]+", name) else _CHARS.get(name.lower(), name[0])))
        elif kind == "word":
            put(_word(text))
        line += text.count("\n")
        at = found.end()
    if open_:
        raise Mistake(f"The “(” in line {open_[0][2]} is never closed.")
    return out


def shown(thing) -> str:
    if isinstance(thing, str):
        return str(thing)
    return written(thing, shown)


def written(thing, inner: Optional[Callable] = None) -> str:
    inner = inner or written
    if thing is True or thing is False:
        return "#t" if thing else "#f"
    if isinstance(thing, Char):
        return "#\\" + {" ": "space", "\n": "newline", "\t": "tab"}.get(thing, str(thing))
    if isinstance(thing, Symbol):
        return str(thing)
    if isinstance(thing, str):
        return '"' + thing.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(thing, float):
        return str(int(thing)) + ".0" if thing.is_integer() and abs(thing) < 1e15 else f"{thing:.10g}"
    if isinstance(thing, Pair):
        parts, now = [], thing
        while isinstance(now, Pair):
            parts.append(inner(now.car))
            now = now.cdr
        return "(" + " ".join(parts) + ("" if now is NIL else " . " + inner(now)) + ")"
    if isinstance(thing, list):
        return "#(" + " ".join(inner(one) for one in thing) + ")"
    if thing is _NOTHING or thing is None:
        return "#<unspecified>"
    return "()" if thing is NIL else "#<procedure>" if callable(thing) else str(thing)


class Env:
    __slots__ = ("vars", "up")

    def __init__(self, vars_: dict, up: Optional["Env"]):
        self.vars, self.up = vars_, up

    def holder(self, name):
        env = self
        while env is not None:
            if name in env.vars:
                return env.vars
            env = env.up
        raise Mistake(f"The script uses “{name}”, which is not there.", name)


class Lambda:
    __slots__ = ("names", "rest", "body", "env", "name")

    def __init__(self, names, rest, body, env, name=""):
        self.names, self.rest, self.body, self.env, self.name = names, rest, body, env, name

    def bind(self, args: list) -> Env:
        count = len(self.names)
        if len(args) < count or self.rest is None and len(args) > count:
            if len(args) < count:
                raise Mistake(f"“{self.name or 'lambda'}” needs {count} arguments and got {len(args)}.")
            args = args[:count]
        vars_ = dict(zip(self.names, args))
        if self.rest is not None:
            vars_[self.rest] = listed(args[count:])
        return Env(vars_, self.env)

    def __call__(self, *args):
        return run(self.body, self.bind(list(args)))


class _Tail:
    __slots__ = ("code", "env")

    def __init__(self, code, env):
        self.code, self.env = code, env


def run(code: Callable, env: Env):
    made = code(env)
    while type(made) is _Tail:
        made = made.code(made.env)
    return made


def true(value) -> bool:
    return value is not False


S = Symbol


class Scheme:
    def __init__(self, folder: str = "", say: Callable = lambda text: None, look: Callable = lambda: None):
        self.folder, self.say, self.look = folder, say, look
        self.macros: dict = {}
        self.globals = Env({}, None)
        self._steps = 0
        self._catches: list = []
        self._random = random.Random(0)
        self.globals.vars.update({S(name): value for name, value in _words(self).items()})

    def run(self, source: str, name: str = ""):
        result = _NOTHING
        for thing, line in read(source):
            try:
                result = self.eval(thing)
            except RecursionError:
                raise Mistake(f"Line {line}: the script calls itself too often.") from None
            except ScriptError as e:
                if not getattr(e, "at", None):
                    e.at = line
                raise
        return result

    def eval(self, thing, env: Optional[Env] = None):
        return run(self.made(thing, False), env or self.globals)

    def bound(self, name) -> bool:
        return name in self.globals.vars or name in self.macros or name in _SPECIAL

    def missing(self, name):
        raise Mistake(f"The script uses “{name}”, which is not there.", name)

    def call(self, what, *args):
        if isinstance(what, Lambda) or callable(what):
            return what(*args)
        raise Mistake(f"{written(what)} is no function.")

    def body(self, items, tail: bool = True) -> Callable:
        items = [self.made(item, tail and i == len(items) - 1) for i, item in enumerate(items)] if items else [lambda env: _NOTHING]
        if len(items) == 1:
            return items[0]
        first, last = items[:-1], items[-1]

        def several(env):
            for one in first:
                made = one(env)
                while type(made) is _Tail:
                    made = made.code(made.env)
            return last(env)
        return several

    def made(self, thing, tail: bool) -> Callable:
        if isinstance(thing, Symbol):
            def look_up(env):
                while env is not None:
                    if thing in env.vars:
                        return env.vars[thing]
                    env = env.up
                return self.missing(thing)
            return look_up
        if not isinstance(thing, Pair):
            return lambda env: thing
        head = thing.car
        if isinstance(head, Symbol):
            special = _SPECIAL.get(head)
            if special is not None:
                items = list(thing.cdr)
                try:
                    return special(self, items, tail)
                except (IndexError, TypeError, AttributeError, ValueError):
                    raise Mistake(f"This “{head}” is not complete: {written(thing)[:120]}") from None
            if head in self.macros:
                return self.made(self.macros[head](*list(thing.cdr)), tail)
        what, args = self.made(head, False), [self.made(arg, False) for arg in thing.cdr]
        name, line = str(head) if isinstance(head, Symbol) else "", thing.line

        def call(env):
            self._steps += 1
            if not self._steps & 1023:
                self.look()
            f = what(env)
            given = []
            for arg in args:
                value = arg(env)
                while type(value) is _Tail:
                    value = value.code(value.env)
                given.append(value)
            while type(f) is _Tail:
                f = f.code(f.env)
            if type(f) is Lambda:
                if tail:
                    return _Tail(f.body, f.bind(given))
                made = f.body(f.bind(given))
                while type(made) is _Tail:
                    made = made.code(made.env)
                return made
            if not callable(f):
                raise Mistake(f"{name or written(f)} is no function.")
            try:
                return f(*given)
            except ScriptError as e:
                if not getattr(e, "at", None) and line:
                    e.at = line
                raise
            except TypeError as e:
                if "positional argument" in str(e):
                    raise Mistake(f"“{name}” does not take {len(given)} arguments.") from None
                raise Mistake(f"“{name}” cannot work with {' '.join(written(g)[:40] for g in given)}.") from None
            except (ValueError, IndexError, ZeroDivisionError, OverflowError, AttributeError) as e:
                raise Mistake(f"“{name}”: {e}") from None
        return call


def _params(names):
    given, rest = [], None
    if isinstance(names, Symbol):
        return given, names
    while isinstance(names, Pair):
        given.append(names.car)
        names = names.cdr
    return given, names if isinstance(names, Symbol) else None


def _lambda(s, items, tail, name=""):
    names, rest = _params(items[0])
    body = s.body(items[1:])
    return lambda env: Lambda(names, rest, body, env, name)


def _define(s, items, tail):
    name = items[0]
    if isinstance(name, Pair):
        if isinstance(name.car, Pair):
            return _define(s, [name.car, listed([S("lambda"), name.cdr, *items[1:]])], tail)
        value = _lambda(s, [name.cdr, *items[1:]], False, str(name.car))
        name = name.car
    else:
        value = s.made(items[1], False) if len(items) > 1 else lambda env: _NOTHING

    def define(env):
        made = run(value, env)
        if type(made) is Lambda and not made.name:
            made.name = str(name)
        env.vars[name] = made
        return name
    return define


def _set(s, items, tail):
    name, value = items[0], s.made(items[1], False)

    def put(env):
        made = run(value, env)
        env.holder(name)[name] = made
        return made
    return put


def _if(s, items, tail):
    test, yes = s.made(items[0], False), s.made(items[1], tail)
    no = s.made(items[2], tail) if len(items) > 2 else lambda env: _NOTHING
    return lambda env: yes(env) if run(test, env) is not False else no(env)


def _cond(s, items, tail):
    parts = []
    for clause in items:
        test, *rest = list(clause)
        if rest and isinstance(rest[0], Symbol) and rest[0] == "=>":
            parts.append((s.made(test, False), s.made(rest[1], False), True))
        else:
            parts.append((None if isinstance(test, Symbol) and test == "else" else s.made(test, False), s.body(rest, tail) if rest else None, False))

    def choose(env):
        for test, body, given in parts:
            found = True if test is None else run(test, env)
            if found is not False:
                return found if body is None else s.call(run(body, env), found) if given else body(env)
        return _NOTHING
    return choose


def _case(s, items, tail):
    key, parts = s.made(items[0], False), []
    for clause in items[1:]:
        wanted, *rest = list(clause)
        parts.append((None if isinstance(wanted, Symbol) else list(wanted), s.body(rest, tail)))

    def choose(env):
        value = run(key, env)
        for wanted, body in parts:
            if wanted is None or any(eqv(value, one) for one in wanted):
                return body(env)
        return _NOTHING
    return choose


def _bindings(items):
    out = []
    for one in items:
        if isinstance(one, Symbol):
            out.append((one, NIL))
        else:
            parts = list(one)
            out.append((parts[0], parts[1] if len(parts) > 1 else NIL))
    return out


def _let(s, items, tail):
    if isinstance(items[0], Symbol):
        name, pairs = items[0], _bindings(items[1])
        values, body, names = [s.made(v, False) for _n, v in pairs], s.body(items[2:]), [n for n, _v in pairs]

        def loop(env):
            inner = Env({}, env)
            made = inner.vars[name] = Lambda(names, None, body, inner, str(name))
            return _Tail(body, made.bind([run(v, env) for v in values]))
        return loop if tail else lambda env: run(loop, env)
    pairs = [(n, s.made(v, False)) for n, v in _bindings(items[0])]
    body = s.body(items[1:], tail)
    return lambda env: body(Env({n: run(v, env) for n, v in pairs}, env))


def _let_star(s, items, tail):
    pairs, body = [(n, s.made(v, False)) for n, v in _bindings(items[0])], s.body(items[1:], tail)

    def let(env):
        inner = Env({}, env)
        for name, value in pairs:
            made = run(value, inner)
            if name in inner.vars:
                inner = Env({}, inner)
            inner.vars[name] = made
        return body(inner)
    return let


def _letrec(s, items, tail):
    pairs, body = [(n, s.made(v, False)) for n, v in _bindings(items[0])], s.body(items[1:], tail)

    def let(env):
        inner = Env({n: _NOTHING for n, _v in pairs}, env)
        for name, value in pairs:
            inner.vars[name] = run(value, inner)
        return body(inner)
    return let


def _do(s, items, tail):
    loops = [list(one) for one in items[0]]
    first = [(one[0], s.made(one[1], False)) for one in loops]
    steps = [(one[0], s.made(one[2], False)) for one in loops if len(one) > 2]
    test, *rest = list(items[1])
    test, done, body = s.made(test, False), s.body(rest, tail), s.body(items[2:], False)

    def loop(env):
        inner = Env({n: run(v, env) for n, v in first}, env)
        while run(test, inner) is False:
            s.look()
            run(body, inner)
            inner = Env({**inner.vars, **{n: run(v, inner) for n, v in steps}}, env)
        return done(inner)
    return loop


def _while(s, items, tail):
    test, body = s.made(items[0], False), s.body(items[1:], False)

    def loop(env):
        while run(test, env) is not False:
            s.look()
            run(body, env)
        return _NOTHING
    return loop


def _and(s, items, tail):
    made = [s.made(item, False) for item in items]

    def every(env):
        value = True
        for one in made:
            value = run(one, env)
            if value is False:
                return False
        return value
    return every


def _or(s, items, tail):
    made = [s.made(item, False) for item in items]

    def some(env):
        for one in made:
            value = run(one, env)
            if value is not False:
                return value
        return False
    return some


def _quasi(s, items, tail):
    def made(thing, deep):
        if isinstance(thing, list):
            inner = made(listed(thing), deep)
            return lambda env: list(inner(env))
        if not isinstance(thing, Pair):
            return lambda env: thing
        if isinstance(thing.car, Symbol) and thing.car in ("unquote", "quasiquote"):
            if thing.car == "unquote" and deep == 1:
                code = s.made(thing.cdr.car, False)
                return lambda env: run(code, env)
            inner, word = made(thing.cdr, deep + (1 if thing.car == "quasiquote" else -1)), thing.car
            return lambda env: Pair(word, inner(env))
        rest = made(thing.cdr, deep)
        if isinstance(thing.car, Pair) and isinstance(thing.car.car, Symbol) and thing.car.car == "unquote-splicing" and deep == 1:
            code = s.made(thing.car.cdr.car, False)
            return lambda env: listed(run(code, env), rest(env))
        first = made(thing.car, deep)
        return lambda env: Pair(first(env), rest(env))
    return made(items[0], 1)


def _macro(s, items, tail):
    name = items[0]
    if isinstance(name, Pair):
        made, name = run(_lambda(s, [name.cdr, *items[1:]], False), s.globals), name.car
    else:
        made = s.eval(items[1])
        if isinstance(made, Lambda) and len(made.names) == 1 and made.rest is None and isinstance(items[1], Pair) and items[1].car == "macro":
            whole_ = made
            made = lambda *args: whole_(listed([name, *args]))
    s.macros[name] = made
    return lambda env: name


def _catch(s, items, tail):
    other, body = s.made(items[0], False), s.body(items[1:], False)

    def attempt(env):
        try:
            return run(body, env)
        except ScriptError as e:
            found = run(other, env)
            return s.call(found, str(e)) if isinstance(found, Lambda) else found
    return attempt


def _delay(s, items, tail):
    code = s.made(items[0], False)

    def later(env):
        kept: list = []

        def force():
            if not kept:
                kept.append(run(code, env))
            return kept[0]
        force.promise = True
        return force
    return later


def _values(s, items, tail):
    parts = [(_params(names), s.made(code, False)) for names, code in ((one.car, one.cdr.car) for one in items[0])]
    body = s.body(items[1:], tail)

    def let(env):
        for (names, rest), code in parts:
            made = run(code, env)
            env = Lambda(names, rest, None, env).bind(list(made) if isinstance(made, Values) else [made])
        return body(env)
    return let


def _string_set(s, items, tail):
    place = s.made(items[1], False)
    char = s.made(items[2], False)

    def put(env):
        holder, at = env.holder(items[0]), run(place, env)
        old = holder[items[0]]
        holder[items[0]] = old[:at] + str(run(char, env)) + old[at + 1:]
        return _NOTHING
    return put


_SPECIAL = {S(name): make for name, make in {
    "quote": lambda s, i, t: (lambda env: i[0]), "quasiquote": _quasi, "lambda": _lambda, "macro": _lambda, "define": _define, "set!": _set, "if": _if,
    "cond": _cond, "case": _case, "let": _let, "let*": _let_star, "letrec": _letrec, "letrec*": _letrec, "do": _do, "while": _while, "and": _and, "or": _or,
    "begin": lambda s, i, t: s.body(i, t), "prog1": lambda s, i, t: (lambda first, rest: lambda env: [run(first, env), run(rest, env)][0])(s.made(i[0], False), s.body(i[1:], False)),
    "when": lambda s, i, t: _if(s, [i[0], Pair(S("begin"), listed(i[1:]))], t),
    "unless": lambda s, i, t: _if(s, [listed([S("not"), i[0]]), Pair(S("begin"), listed(i[1:]))], t),
    "define-macro": _macro, "catch": _catch, "delay": _delay, "let-values": _values, "let*-values": _values, "string-set!": _string_set,
    "define-with-return": lambda s, i, t: _define(s, [i[0], listed([S("call/cc"), Pair(S("lambda"), Pair(listed([S("return")]), listed(i[1:])))])], t),
}.items()}


def eqv(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b and isinstance(a, int) == isinstance(b, int)
    if isinstance(a, (Symbol, Char)) or isinstance(b, (Symbol, Char)):
        return type(a) is type(b) and a == b
    return a is b or isinstance(a, str) and isinstance(b, str) and not a and not b


def equal(a, b) -> bool:
    while isinstance(a, Pair) and isinstance(b, Pair):
        if not equal(a.car, b.car):
            return False
        a, b = a.cdr, b.cdr
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(equal, a, b))
    return eqv(a, b) or type(a) is str and type(b) is str and a == b


def _num(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    if isinstance(value, bool):
        return int(value)
    raise Mistake(f"{written(value)[:60]} is no number.")


def _chain(test):
    def all_(*args):
        args = [_num(a) for a in args]
        return all(test(a, b) for a, b in zip(args, args[1:]))
    return all_


def _words(s: Scheme) -> dict:
    def product(*args):
        out = 1
        for a in args:
            out *= _num(a)
        return out

    def divided(first, *rest):
        out = _num(first)
        for by in [_num(b) for b in rest] if rest else [out]:
            out = out if rest else 1
            if by == 0:
                raise Mistake("Something is divided by 0.")
            out = out // by if isinstance(out, int) and isinstance(by, int) and out % by == 0 else out / by
        return out

    def minus(first, *rest):
        return -_num(first) if not rest else _num(first) - sum(_num(r) for r in rest)

    def quotient(a, b):
        if b == 0:
            raise Mistake("Something is divided by 0.")
        made = abs(a) // abs(b)
        return made if (a < 0) == (b < 0) else -made

    def rounded(v):
        v = _num(v)
        return v if isinstance(v, int) else float(round(v))

    def power(a, b):
        a, b = _num(a), _num(b)
        made = a ** b
        return made if not isinstance(made, complex) else math.nan

    def text_number(v, base=10):
        if base == 10 or isinstance(v, float):
            return written(v) if not (isinstance(v, float) and v.is_integer()) else written(v)
        digits, n = "", abs(int(v))
        while n or not digits:
            digits, n = "0123456789abcdefghijklmnopqrstuvwxyz"[n % base] + digits, n // base
        return ("-" if v < 0 else "") + digits

    def append(*lists):
        if not lists:
            return NIL
        out = lists[-1]
        for one in reversed(lists[:-1]):
            out = listed(one, out)
        return out

    def tail(thing, count):
        for _ in range(count):
            if not isinstance(thing, Pair):
                raise Mistake("The list is too short.")
            thing = thing.cdr
        return thing

    def reach(path):
        def get(thing):
            whole_ = thing
            for step in reversed(path):
                if not isinstance(thing, Pair):
                    raise Mistake(f"c{path}r: {written(whole_)[:60]} is not such a list.")
                thing = thing.car if step == "a" else thing.cdr
            return thing
        return get

    def member(same):
        def find(item, items, *_more):
            while isinstance(items, Pair):
                if same(item, items.car):
                    return items
                items = items.cdr
            return False
        return find

    def assoc(same):
        def find(key, items, *_more):
            for one in items:
                if isinstance(one, Pair) and same(key, one.car):
                    return one
            return False
        return find

    def mapped(f, *lists):
        return listed([s.call(f, *args) for args in zip(*lists)])

    def each(f, *lists):
        for args in zip(*lists):
            s.call(f, *args)
        return True

    def apply(f, *args):
        return s.call(f, *args[:-1], *list(args[-1]))

    def escape(f):
        mark = object()

        def leave(*values):
            raise _Jump(mark, values[0] if len(values) == 1 else Values(values))
        try:
            return s.call(f, leave)
        except _Jump as jump:
            if jump.to is mark:
                return jump.value
            raise

    def error(*args):
        raise Mistake(" ".join(shown(a) for a in args) or "The script stopped.")

    def put(vector, at, value):
        vector[int(at)] = value
        return vector

    def get(vector, at):
        if not 0 <= at < len(vector):
            raise Mistake(f"There is no place {at} in an array of {len(vector)}.")
        return vector[int(at)]

    def car_set(pair, value):
        pair.car = value
        return pair

    def cdr_set(pair, value):
        pair.cdr = value
        return pair

    def compare(kind, test, fold=False):
        def all_(*args):
            for a in args:
                if not isinstance(a, kind):
                    raise Mistake(f"{written(a)[:60]} is not a {'character' if kind is Char else 'text'}.")
            args = [str(a).lower() if fold else str(a) for a in args]
            return all(test(a, b) for a, b in zip(args, args[1:]))
        return all_

    def chance(top=None):
        if top is None:
            return s._random.randrange(1 << 31)
        return s._random.randrange(max(1, int(top))) if isinstance(top, int) else s._random.random() * top

    def seed(value=None):
        s._random = random.Random(value)
        return True

    def split(text, sep):
        return listed(text.split(sep) if sep else list(text))

    def inside(path):
        made = os.path.normpath(os.path.join(s.folder, str(path)))
        if not s.folder or os.path.commonpath([os.path.abspath(s.folder), os.path.abspath(made)]) != os.path.abspath(s.folder):
            raise Mistake(f"Scripts can only use files that lie beside them, not “{path}”.")
        return made

    def load(path):
        with open(inside(path), encoding="utf-8", errors="replace") as f:
            s.run(f.read())
        return True

    class Port:
        def __init__(self, text="", path=None):
            self.text, self.at, self.path, self.out = text, 0, path, []

        def close(self):
            if self.path is not None:
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write("".join(self.out))
                self.path = None
            return True

    def open_in(path):
        try:
            with open(inside(path), encoding="utf-8", errors="replace") as f:
                return Port(f.read())
        except OSError:
            return False

    now: dict = {"in": Port(), "out": None}

    def say(text, port=None):
        port = port or now["out"]
        port.out.append(text) if isinstance(port, Port) else s.say(text)
        return True

    def char(port=None, keep=False):
        port = port or now["in"]
        if port.at >= len(port.text):
            return EOF
        port.at += not keep
        return Char(port.text[port.at - (not keep)])

    def line(port=None):
        port = port or now["in"]
        if port.at >= len(port.text):
            return EOF
        end = port.text.find("\n", port.at)
        end = len(port.text) if end < 0 else end
        text, port.at = port.text[port.at:end], end + 1
        return text

    def thing(port=None):
        port = port or now["in"]
        if not hasattr(port, "things"):
            port.things = [t for t, _line in read(port.text)]
        return port.things.pop(0) if port.things else EOF

    def into(port, f):
        old, now["out"] = now["out"], port
        try:
            s.call(f)
        finally:
            now["out"] = old
        return True

    def to_text(f):
        port = Port()
        into(port, f)
        return "".join(port.out)

    EOF = S("#<EOF>")
    whole_number = lambda v: isinstance(v, int) and not isinstance(v, bool) or isinstance(v, float) and v.is_integer()
    is_number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    text = lambda v: isinstance(v, str) and not isinstance(v, (Symbol, Char))

    def real(f):
        return lambda v: f(float(_num(v)))

    def size(items):
        count = 0
        while isinstance(items, Pair):
            count, items = count + 1, items.cdr
        return count

    def delete(item, items):
        return listed([one for one in items if not equal(one, item)])

    def today(*_args):
        t = time.localtime()
        return listed([t.tm_year - 1900, t.tm_mon - 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec])

    words = {
        "+": lambda *a: sum(_num(x) for x in a), "-": minus, "*": product, "/": divided, "=": _chain(lambda a, b: a == b), "<": _chain(lambda a, b: a < b),
        ">": _chain(lambda a, b: a > b), "<=": _chain(lambda a, b: a <= b), ">=": _chain(lambda a, b: a >= b), "quotient": quotient,
        "remainder": lambda a, b: a - b * quotient(a, b) if isinstance(a, int) and isinstance(b, int) else math.fmod(a, b),
        "modulo": lambda a, b: a % b, "fmod": lambda a, b: math.fmod(a, b), "abs": lambda a: abs(_num(a)), "max": lambda *a: max(a), "min": lambda *a: min(a), "pow": power,
        "expt": power, "exp": real(math.exp), "log": lambda v, b=None: math.log(v) if b is None else math.log(v, b), "sin": real(math.sin), "cos": real(math.cos),
        "tan": real(math.tan), "asin": real(math.asin), "acos": real(math.acos), "atan": lambda y, x=None: math.atan(y) if x is None else math.atan2(y, x),
        "sqrt": real(math.sqrt), "floor": lambda v: float(math.floor(v)) if isinstance(v, float) else v, "ceiling": lambda v: float(math.ceil(v)) if isinstance(v, float) else v,
        "truncate": lambda v: float(math.trunc(v)) if isinstance(v, float) else v, "trunc": lambda v: math.trunc(v), "round": rounded, "ceil": lambda v: float(math.ceil(v)),
        "inexact->exact": lambda v: int(v) if float(v).is_integer() else v, "exact->inexact": lambda v: float(v), "exact": lambda v: int(v) if float(v).is_integer() else v,
        "inexact": float, "gcd": lambda *a: math.gcd(*map(int, a)), "lcm": lambda *a: math.lcm(*map(int, a)), "square": lambda v: v * v, "1+": lambda v: v + 1, "-1+": lambda v: v - 1,
        "number?": is_number, "integer?": whole_number, "real?": is_number, "rational?": is_number, "exact?": lambda v: isinstance(v, int), "inexact?": lambda v: isinstance(v, float),
        "zero?": lambda v: _num(v) == 0, "positive?": lambda v: _num(v) > 0, "negative?": lambda v: _num(v) < 0, "odd?": lambda v: int(v) % 2 == 1, "even?": lambda v: int(v) % 2 == 0,
        "nan?": lambda v: v != v, "rand": chance, "random": chance, "srand": seed, "msrg-rand": chance, "random-next": chance, "realtime": lambda: int(time.time()),
        "number->string": text_number, "string->number": lambda t, b=10: next((n for n in [number(str(t).strip(), b)] if n is not None), False),
        "logand": lambda *a: __import__("functools").reduce(lambda x, y: x & y, map(int, a)), "logior": lambda *a: __import__("functools").reduce(lambda x, y: x | y, map(int, a)),
        "logxor": lambda *a: __import__("functools").reduce(lambda x, y: x ^ y, map(int, a)), "lognot": lambda a: ~int(a), "ash": lambda a, b: int(a) << b if b >= 0 else int(a) >> -b,
        "not": lambda v: v is False, "boolean?": lambda v: isinstance(v, bool), "eq?": eqv, "eqv?": eqv, "equal?": equal, "eq": eqv, "equal": equal,
        "cons": Pair, "list": lambda *a: listed(a), "cons*": lambda *a: listed(a[:-1], a[-1]), "list*": lambda *a: listed(a[:-1], a[-1]), "append": append, "set-car!": car_set,
        "set-cdr!": cdr_set, "null?": lambda v: v is NIL, "pair?": lambda v: isinstance(v, Pair), "list?": lambda v: v is NIL or isinstance(v, Pair),
        "length": size, "reverse": lambda items: listed(reversed(list(items))), "reverse!": lambda items: listed(reversed(list(items))), "list-tail": tail, "nth": lambda n, items: list(items)[n],
        "nth-cdr": lambda n, items: tail(items, n), "nthcdr": lambda n, items: tail(items, n), "list-ref": lambda items, n: tail(items, n).car, "last": lambda items: listed(list(items)[-1:]), "last-pair": lambda items: tail(items, size(items) - 1),
        "butlast": lambda items: listed(list(items)[:-1]), "list-copy": lambda items: listed(list(items)), "iota": lambda n, a=0, by=1: listed([a + i * by for i in range(n)]), "delete": delete, "delq": delete,
        "memq": member(eqv), "memv": member(eqv), "member": member(equal), "assq": assoc(eqv), "assv": assoc(eqv), "assoc": assoc(equal), "ass": lambda k, items, f: assoc(lambda a, b: true(s.call(f, a, b)))(k, items),
        "map": mapped, "mapcar": mapped, "for-each": each, "foreach": each, "vector-map": lambda f, *v: list(mapped(f, *v)), "vector-for-each": each, "apply": apply, "filter": lambda f, items: listed([i for i in items if true(s.call(f, i))]),
        "reduce": lambda f, first, items: __import__("functools").reduce(lambda a, b: s.call(f, b, a), list(items)[1:], list(items)[0]) if items is not NIL else first,
        "fold": lambda f, first, items: __import__("functools").reduce(lambda a, b: s.call(f, b, a), items, first), "fold-left": lambda f, first, items: __import__("functools").reduce(lambda a, b: s.call(f, a, b), items, first),
        "fold-right": lambda f, first, items: __import__("functools").reduce(lambda a, b: s.call(f, b, a), reversed(list(items)), first), "list-head": lambda items, n: listed(list(items)[:n]),
        "sort": lambda items, f: (listed if not isinstance(items, list) else list)(sorted(items, key=__import__("functools").cmp_to_key(lambda a, b: -1 if true(s.call(f, a, b)) else 1 if true(s.call(f, b, a)) else 0))),
        "call-with-current-continuation": escape, "call/cc": escape, "values": lambda *v: v[0] if len(v) == 1 else Values(v), "call-with-values": lambda a, b: (lambda v: s.call(b, *v) if isinstance(v, Values) else s.call(b, v))(s.call(a)),
        "dynamic-wind": lambda a, b, c: [s.call(a), s.call(b), s.call(c)][1], "force": lambda p: p() if getattr(p, "promise", False) else p, "procedure?": callable, "closure?": lambda v: isinstance(v, Lambda), "macro?": lambda v: v in s.macros,
        "eval": lambda thing_, *_e: s.eval(thing_), "error": error, "quit": lambda *a: error("The script stopped."), "throw": error, "symbol?": lambda v: isinstance(v, Symbol), "symbol->string": str, "string->symbol": S,
        "gensym": lambda: S(f"gensym-{chance()}"), "symbol-append": lambda *a: S("".join(a)), "defined?": lambda v, *_e: s.bound(v), "symbol-bound?": lambda v, *_e: s.bound(v), "void": lambda *a: _NOTHING,
        "string?": text, "string": lambda *a: "".join(a), "make-string": lambda n, c=" ": str(c) * n, "string-length": len, "string-ref": lambda t, i: Char(t[i]) if 0 <= i < len(t) else error("There is no such letter."),
        "string-append": lambda *a: "".join(a if all(isinstance(x, str) for x in a) else error("string-append needs texts:", *a)), "strcat": lambda *a: "".join(map(str, a)), "substring": lambda t, a, b=None: str(t[a:b]), "string-copy": str,
        "string-upcase": str.upper, "string-downcase": str.lower, "string->list": lambda t: listed(Char(c) for c in t), "list->string": lambda items: "".join(items), "string->vector": lambda t: [Char(c) for c in t],
        "string-search": lambda a, b: (lambda at: False if at < 0 else at)(b.find(a)), "string-index": lambda t, c, *_m: (lambda at: False if at < 0 else at)(t.find(str(c))), "string-contains": lambda t, a: (lambda at: False if at < 0 else at)(t.find(a)),
        "string-trim": str.strip, "string-trim-left": str.lstrip, "string-trim-right": str.rstrip, "strbreakup": split, "string-split": lambda t, c: split(t, str(c)), "unbreakupstr": lambda items, sep: sep.join(items), "string-null?": lambda t: not t,
        "string-prefix?": lambda a, t: t.startswith(a), "string-suffix?": lambda a, t: t.endswith(a), "strcmp": lambda a, b: (a > b) - (a < b), "string-reverse": lambda t: t[::-1], "string-join": lambda items, sep=" ": sep.join(items),
        "char?": lambda v: isinstance(v, Char), "char->integer": ord, "integer->char": lambda n: Char(chr(n)), "char-upcase": lambda c: Char(c.upper()), "char-downcase": lambda c: Char(c.lower()), "char-alphabetic?": str.isalpha,
        "char-numeric?": str.isdigit, "char-whitespace?": str.isspace, "char-upper-case?": str.isupper, "char-lower-case?": str.islower,
        "vector": lambda *a: list(a), "make-vector": lambda n, v=0: [v] * int(n), "cons-array": lambda n, kind=0: [0 if kind != S("string") else ""] * int(n), "make-array": lambda n, *_a: [0] * int(n), "vector-length": len, "vector-ref": get,
        "vector-set!": put, "aref": get, "aset": put, "vector->list": listed, "list->vector": list, "vector?": lambda v: isinstance(v, list), "vector-fill!": lambda v, x: v.__setitem__(slice(None), [x] * len(v)) or v, "vector-append": lambda *a: sum(a, []),
        "vector-grow": lambda v, n: v + [0] * (n - len(v)), "subvector": lambda v, a, b: v[a:b], "vector-copy": lambda v, a=0, b=None: v[a:b], "symbol-value": lambda n, *_e: s.globals.holder(n)[n], "environment?": lambda v: False, "the-environment": lambda: NIL,
        "interaction-environment": lambda: NIL, "current-environment": lambda: NIL, "put": lambda n, k, v: s.globals.vars.__setitem__(S(f"{n}\0{k}"), v) or v, "get": lambda n, k: s.globals.vars.get(S(f"{n}\0{k}"), NIL),
        "display": lambda v, port=None: say(shown(v), port), "write": lambda v, port=None: say(written(v), port), "print": lambda v, port=None: say(written(v) + "\n", port), "newline": lambda port=None: say("\n", port), "write-string": lambda v, port=None: say(str(v), port),
        "write-char": lambda v, port=None: say(str(v), port), "puts": lambda v: say(str(v)), "load": load, "file-exists?": lambda p: os.path.exists(inside(p)), "open-input-file": open_in, "open-output-file": lambda p: Port(path=inside(p)),
        "open-input-string": Port, "open-output-string": lambda *_a: Port(), "get-output-string": lambda p: "".join(p.out), "close-port": Port.close, "close-input-port": Port.close, "close-output-port": Port.close, "input-port?": lambda p: isinstance(p, Port),
        "output-port?": lambda p: isinstance(p, Port), "port?": lambda p: isinstance(p, Port), "read-char": char, "peek-char": lambda port=None: char(port, True), "read-line": line, "read": thing, "char-ready?": lambda port=None: True, "eof-object?": lambda v: v is EOF, "eof-object": lambda: EOF,
        "current-input-port": lambda: now["in"], "current-output-port": lambda: now["out"] or NIL, "with-output-to-string": to_text, "call-with-output-string": lambda f: (lambda p: [s.call(f, p), "".join(p.out)][1])(Port()),
        "call-with-input-file": lambda p, f: s.call(f, open_in(p)), "call-with-output-file": lambda p, f: (lambda port: [s.call(f, port), port.close()][0])(Port(path=inside(p))), "gc": lambda *_a: True, "gc-verbose": lambda *_a: False, "tracing": lambda *_a: 0,
        "time": today, "gettimeofday": lambda: listed([int(time.time()), int(time.time() * 1e6) % 1000000]), "current-time": lambda: int(time.time()), "usleep": lambda *_a: True, "getenv": lambda *_a: "", "verbose": lambda *_a: 0,
        "nil": NIL, "#!default": NIL, "t": True, "the_environment": NIL, "*pi*": math.pi, "*e*": math.e, "pi": math.pi, "TRUE": 1, "FALSE": 0, "*error-hook*": error, "*gensym-counter*": 0, "stdin": NIL, "stdout": NIL, "DIR-SEPARATOR": "/", "SEARCHPATH-SEPARATOR": ";",
    }
    words.update({f"string{sign}{fold}?": compare(str, test, bool(fold)) for sign, test in _SIGNS.items() for fold in ("",)})
    words.update({f"string-ci{sign}?": compare(str, test, True) for sign, test in _SIGNS.items()})
    words.update({f"char{sign}?": compare(Char, test) for sign, test in _SIGNS.items()})
    words.update({f"char-ci{sign}?": compare(Char, test, True) for sign, test in _SIGNS.items()})
    for length in range(1, 5):
        for i in range(1 << length):
            path = "".join("ad"[i >> b & 1] for b in range(length))
            words[f"c{path}r"] = reach(path)
    for i, name in enumerate(("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")):
        words[name] = lambda items, n=i: tail(items, n).car
    return words


_SIGNS = {"=": lambda a, b: a == b, "<": lambda a, b: a < b, ">": lambda a, b: a > b, "<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b}
