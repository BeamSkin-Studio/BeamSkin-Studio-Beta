from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as Xml
from dataclasses import asdict, dataclass, field
from typing import Optional

from core.skin_maker.scripts.raster import ScriptError

UXP, CEP = "uxp", "cep"
ENDINGS = (".ccx", ".zxp")
MANIFESTS = {UXP: ("manifest.json",), CEP: (os.path.join("CSXS", "manifest.xml"), os.path.join("csxs", "manifest.xml"))}
_SIZE = 300, 420


@dataclass
class Entry:
    id: str
    title: str
    kind: str = "panel"
    size: tuple = _SIZE
    least: tuple = (0, 0)
    page: str = ""
    script: str = ""
    node: bool = False


@dataclass
class About:
    kind: str
    folder: str
    id: str = ""
    name: str = ""
    version: str = ""
    author: str = ""
    page: str = ""
    entries: list = field(default_factory=list)
    modern: int = 2
    places: Optional[list] = None
    own_controls: bool = False


def kind_of(folder: str) -> str:
    for kind, names in MANIFESTS.items():
        for name in names:
            path = os.path.join(folder, name)
            if os.path.isfile(path) and (kind == CEP or _for_photoshop(path)):
                return kind
    return ""


def _for_photoshop(path: str) -> bool:
    try:
        found = _json(path)
    except ScriptError:
        return False
    return isinstance(found, dict) and "host" in found and ("main" in found or "entrypoints" in found or "uiEntryPoints" in found)


def manifest_of(folder: str) -> str:
    kind = kind_of(folder)
    return next((path for name in MANIFESTS.get(kind, ()) if os.path.isfile(path := os.path.join(folder, name))), "")


def about(folder: str) -> About:
    return _uxp(folder) if kind_of(folder) == UXP else _cep(folder)


def kept(about_: About) -> dict:
    return asdict(about_)


def read(folder: str, kept_: dict) -> About:
    entries = [Entry(**{**one, "size": tuple(one["size"]), "least": tuple(one["least"])}) for one in kept_["entries"]]
    return About(**{**kept_, "folder": folder, "entries": entries})


def files(folder: str) -> list:
    out = []
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d[0] != "." and d != "__MACOSX")
        out += [os.path.join(root, name) for name in sorted(names) if name[0] != "."]
    return out


def file_of(folder: str, name: str) -> Optional[str]:
    top = os.path.realpath(folder)
    path = os.path.realpath(os.path.join(top, *[part for part in name.replace("\\", "/").split("/") if part]))
    if os.path.commonprefix([os.path.normcase(path), os.path.normcase(top) + os.sep]) != os.path.normcase(top) + os.sep:
        return None
    if os.path.isfile(path):
        return path
    if os.sep == "/":
        here = top
        for part in name.replace("\\", "/").split("/"):
            if part and part != ".":
                try:
                    here = os.path.join(here, next(one for one in os.listdir(here) if one.casefold() == part.casefold()))
                except (OSError, StopIteration):
                    return None
        return here if os.path.isfile(here) else None
    return None


def _json(path: str):
    try:
        with open(path, "rb") as f:
            text = f.read(4 << 20).decode("utf-8-sig", "replace")
        try:
            return json.loads(text)
        except ValueError:
            text = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m[1] or "", text, flags=re.S)
            return json.loads(re.sub(r",(\s*[}\]])", r"\1", text))
    except (OSError, ValueError):
        raise ScriptError("Its manifest can’t be read.") from None


def _said(value, usual: str = "") -> str:
    if isinstance(value, dict):
        value = value.get("default") or value.get("en") or value.get("en-US") or next(iter(value.values()), "")
    return str(value or usual).strip()


def _whole(value, usual: float = 0) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return int(usual)


def _uxp(folder: str) -> About:
    found = _json(manifest_of(folder))
    hosts = found.get("host")
    hosts = hosts if isinstance(hosts, list) else [hosts] if isinstance(hosts, dict) else []
    ours = [one for one in hosts if isinstance(one, dict) and str(one.get("app", "")).upper() in ("PS", "PHXS", "PHOTOSHOP")]
    if hosts and not ours:
        raise ScriptError("It was made for another program than Photoshop.")
    more = ours[0].get("data") if ours and isinstance(ours[0].get("data"), dict) else {}
    name = _said(found.get("name"), os.path.basename(folder))
    out = About(UXP, folder, str(found.get("id", "")), name, str(found.get("version", "")), _said(found.get("author")),
                str(found.get("main") or "index.html").replace("\\", "/").lstrip("./"), modern=_whole(more.get("apiVersion"), 1 if _whole(found.get("manifestVersion"), 4) < 5 else 2))
    if _whole(found.get("manifestVersion"), 4) >= 5:
        wants = (found.get("requiredPermissions") or {}).get("network") or {}
        wants = wants.get("domains") if isinstance(wants, dict) else wants
        out.places = None if wants == "all" else [str(one) for one in wants] if isinstance(wants, list) else []
    out.own_controls = bool((found.get("featureFlags") or {}).get("enableSWCSupport"))
    for one in found.get("entrypoints") or found.get("uiEntryPoints") or ():
        if not isinstance(one, dict) or one.get("type") not in ("panel", "command"):
            continue
        id_, size, least = str(one.get("id") or one.get("commandId") or one.get("panelId") or ""), one.get("preferredDockedSize") or one.get("preferredFloatingSize") or {}, one.get("minimumSize") or {}
        low = _whole(least.get("width")), _whole(least.get("height"))
        out.entries.append(Entry(id_, _said(one.get("label"), name).replace("&", ""), one["type"], (max(_whole(size.get("width"), _SIZE[0]), low[0]), max(_whole(size.get("height"), _SIZE[1]), low[1])), low, out.page))
    if not out.entries:
        out.entries.append(Entry("", name, "panel", page=out.page))
    return out


def _texts(root, path: str) -> list:
    return [(one.text or "").strip() for one in root.findall(path) if (one.text or "").strip()]


def _plain(root):
    for one in root.iter():
        one.tag = str(one.tag).rpartition("}")[2]
    return root


def _cep(folder: str) -> About:
    try:
        with open(manifest_of(folder), "rb") as f:
            text = f.read(4 << 20)
        if b"<!DOCTYPE" in text or b"<!ENTITY" in text:
            raise ScriptError("Its manifest can’t be read.")
        root = _plain(Xml.fromstring(text))
    except (OSError, Xml.ParseError, ValueError):
        raise ScriptError("Its manifest can’t be read.") from None
    names = {one.get("Name", "").upper() for one in root.iter("Host")}
    if names and not names & {"PHXS", "PHSP"}:
        raise ScriptError("It was made for another program than Photoshop.")
    title = root.get("ExtensionBundleName") or ""
    out = About(CEP, folder, root.get("ExtensionBundleId", ""), title, root.get("ExtensionBundleVersion", ""), _author(root))
    for one in root.findall("DispatchInfoList/Extension"):
        for info in one.findall("DispatchInfo"):
            host = (info.get("Host") or "").upper()
            page = next(iter(_texts(info, "Resources/MainPath")), "").replace("\\", "/")
            if host and host not in ("PHXS", "PHSP") or not page:
                continue
            kind = next(iter(_texts(info, "UI/Type")), "Panel").lower()
            size = [_whole(next(iter(_texts(info, f"UI/Geometry/Size/{name}")), 0), usual) or usual for name, usual in (("Width", _SIZE[0]), ("Height", _SIZE[1]))]
            least = [_whole(next(iter(_texts(info, f"UI/Geometry/MinSize/{name}")), 0)) for name in ("Width", "Height")]
            menu = next(iter(_texts(info, "UI/Menu")), "")
            hidden = kind == "custom" or next(iter(_texts(info, "Lifecycle/AutoVisible")), "true").lower() == "false"
            script = next(iter(_texts(info, "Resources/ScriptPath")), "").replace("\\", "/")
            out.entries.append(Entry(one.get("Id", ""), _menu_text(menu) or title or one.get("Id", "").rpartition(".")[2], "hidden" if hidden and not menu else {"modaldialog": "dialog", "modeless": "window"}.get(kind, "panel"),
                                     tuple(size), tuple(least), _tidy(page), _tidy(script), any("--enable-nodejs" in text for text in _texts(info, "Resources/CEFCommandLine/Parameter"))))
            break
    if not out.entries:
        raise ScriptError("It was made for another program than Photoshop.")
    out.name = out.name or out.entries[0].title or os.path.basename(folder)
    return out


def _menu_text(text: str) -> str:
    return "" if text.startswith("%") else text.replace("&", "").strip()


def _author(root) -> str:
    return next(iter(_texts(root, "Author")), "")


def _tidy(path: str) -> str:
    return "/".join(part for part in path.split("/") if part not in ("", "."))


__all__ = ["About", "CEP", "ENDINGS", "Entry", "MANIFESTS", "UXP", "about", "file_of", "files", "kept", "kind_of", "manifest_of", "read"]
