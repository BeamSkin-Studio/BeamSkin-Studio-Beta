from __future__ import annotations

import os
import re
import unicodedata
from typing import Callable, Optional

try:
    from core.localization import t
except ImportError:
    def t(_key, default="", **kw):
        return default.format(**kw)

MOST = 60
MOST_PATH = 250
_NOT_ALLOWED = '\\/:*?"<>|'
_RESERVED = re.compile(r"(con|prn|aux|nul|conin\$|conout\$|com[0-9\u00b9\u00b2\u00b3]|lpt[0-9\u00b9\u00b2\u00b3])\s*(\..*)?$", re.I)


class NameProblem(ValueError):

    def __init__(self, user_message: str, detail: str = ""):
        super().__init__(detail or user_message)
        self.user_message = user_message


def clean(name) -> str:
    text = "".join(" " if c in "\t\n\r\u2028\u2029" else c for c in str(name or "")
                   if c in "\t\n\r\u2028\u2029" or unicodedata.category(c) not in ("Cc", "Cs"))
    return text.strip()


def problem(name: str) -> str:
    text = clean(name)
    if not text:
        return t("names.empty", default="Enter a name.")
    wrong = sorted({c for c in text if c in _NOT_ALLOWED})
    if wrong:
        return t("names.characters", chars=" ".join(wrong), default="Not allowed in a name: {chars}")
    if text.startswith(".") or text.endswith(".") or ".." in re.sub(r"\s+", "", text):
        return t("names.dots", default="A name can\u2019t start or end with a dot, or have two dots in a row.")
    if not any(unicodedata.category(c)[0] in "LNS" for c in text):
        return t("names.letters", default="A name needs at least one letter or number.")
    if _RESERVED.match(text):
        return t("names.reserved", name=text, default="Windows keeps the name \u201c{name}\u201d for itself. Use another one.")
    if len(text) > MOST:
        return t("names.long", count=len(text), most=MOST, default="Too long: {count} characters, {most} are possible.")
    return ""


def id_problem(name: str) -> str:
    text = clean(name)
    found = problem(text)
    if not found and not re.fullmatch(r"[A-Za-z0-9_\-. ]+", text):
        return t("names.id_letters", default="Only letters from A to Z, numbers, - and _ can be in it.")
    return found


def _short(name: str) -> str:
    text = clean(name)
    return text if len(text) <= 40 else f"{text[:38]}\u2026"


def same_folder(name: str, others) -> str:
    from core.colorable_ops import sanitize_folder_name
    folder = sanitize_folder_name(clean(name)).lower()
    return next((other for other in others if sanitize_folder_name(clean(other)).lower() == folder), "")


def check_project(project: dict) -> None:
    why = problem(project.get("mod_name", ""))
    if why:
        raise NameProblem(t("names.mod_needs_another", name=_short(project.get("mod_name", "")), reason=why,
                            default="The mod needs another name than \u201c{name}\u201d. {reason}"))
    for key, car in (project.get("cars") or {}).items():
        body = car.get("base_carid", key), (car.get("variant_suffix") or "").lower()
        vehicle, before = car.get("display_name") or body[0], []
        for skin in car.get("skins") or ():
            name = skin.get("name", "")
            why = problem(name)
            if not clean(name):
                raise NameProblem(t("names.skin_without", vehicle=vehicle, default="A skin of {vehicle} has no name."))
            if why:
                raise NameProblem(t("names.skin_needs_another", name=_short(name), vehicle=vehicle, reason=why,
                                    default="The skin \u201c{name}\u201d ({vehicle}) needs another name. {reason}"))
            other = same_folder(name, before)
            if other:
                raise NameProblem(taken(name, other, vehicle))
            before.append(name)


def taken(name: str, other: str, vehicle: str = "") -> str:
    if clean(name) == clean(other):
        return t("names.taken", name=clean(name), vehicle=vehicle,
                 default="{vehicle} already has a skin called \u201c{name}\u201d. Give each skin its own name.")
    return t("names.taken_almost", name=clean(name), other=clean(other), vehicle=vehicle,
             default="\u201c{name}\u201d and \u201c{other}\u201d ({vehicle}) are too alike: their files would get the same folder. "
                     "Give one of them another name.")


def check_paths(folder: str, files, packed: bool, exists: Optional[Callable] = None) -> None:
    longest = os.path.abspath(folder)
    if not packed:
        longest = max((os.path.join(longest, name) for name in files), key=len, default=longest)
    if len(longest) > MOST_PATH:
        raise NameProblem(t("names.path", count=len(longest), most=MOST_PATH, default=(
            "The names are too long together: a file of the mod would have a path of {count} characters, and BeamNG.drive "
            "opens at most {most}. Use a shorter name for the mod or the skin, or make a ZIP file instead of an unpacked mod.")), longest)
