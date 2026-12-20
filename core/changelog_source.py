from __future__ import annotations

import ast
from typing import Optional

ENTRY_TYPES = ("title", "subtitle", "item", "note", "separator")


class ChangelogSourceError(ValueError):
    pass


def _value(node: ast.AST):
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int, float, bool, type(None))):
        return node.value
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_value(e) for e in node.elts]
    if isinstance(node, ast.Dict):
        out = {}
        for k, v in zip(node.keys, node.values):
            if not (isinstance(k, ast.Constant) and isinstance(k.value, str)):
                raise ChangelogSourceError("dictionary keys must be strings")
            out[k.value] = _value(v)
        return out
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _value(node.left), _value(node.right)
        if isinstance(left, str) and isinstance(right, str):
            return left + right
        raise ChangelogSourceError("only text can be joined with +")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ENTRY_TYPES:
        if node.keywords:
            raise ChangelogSourceError(f"{node.func.id}() takes no keyword arguments")
        args = [_value(a) for a in node.args]
        if node.func.id == "separator":
            if args:
                raise ChangelogSourceError("separator() takes no text")
            return {"type": "separator", "text": ""}
        if len(args) != 1 or not isinstance(args[0], str):
            raise ChangelogSourceError(f"{node.func.id}() takes one text")
        return {"type": node.func.id, "text": args[0]}
    raise ChangelogSourceError(f"not plain changelog data (line {getattr(node, 'lineno', '?')})")


def changelogs_node(tree: ast.Module) -> Optional[ast.List]:
    for stmt in tree.body:
        targets = []
        if isinstance(stmt, ast.Assign):
            targets, value = stmt.targets, stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets, value = [stmt.target], stmt.value
        if any(isinstance(t, ast.Name) and t.id == "CHANGELOGS" for t in targets):
            return value if isinstance(value, ast.List) else None
    return None


def parse_changelogs(source: str) -> list[dict]:
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        raise ChangelogSourceError(f"syntax error on line {e.lineno}") from e
    node = changelogs_node(tree)
    if node is None:
        raise ChangelogSourceError("no CHANGELOGS = [...] list")
    releases = _value(node)
    for rel in releases:
        if not (isinstance(rel, dict) and isinstance(rel.get("version"), str)
                and isinstance(rel.get("entries", []), list)):
            raise ChangelogSourceError("every release needs a version text and an entries list")
        for entry in rel.get("entries", []):
            if not (isinstance(entry, dict) and entry.get("type") in ENTRY_TYPES
                    and isinstance(entry.get("text", ""), str)):
                raise ChangelogSourceError(f"bad entry in {rel['version']}")
    return releases
