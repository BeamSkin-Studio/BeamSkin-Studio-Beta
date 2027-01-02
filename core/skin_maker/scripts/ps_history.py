from __future__ import annotations

from typing import Optional

import numpy as np

from core.skin_maker.scripts.raster import Image, Item

STATES = 50
ROOM = 3 << 30
_APART = ("children", "parent", "mask", "image", "id")


def _equal(a, b) -> bool:
    try:
        return bool(a == b)
    except ValueError:
        return False


class Part:

    def __init__(self, item: Item, before: Optional["Part"]):
        self.item, self.same = item, before is not None
        self.values = {k: dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v for k, v in vars(item).items() if k not in _APART}
        px = self.values.get("_px")
        if px is not None:
            old = before.values.get("_px") if before is not None else None
            if old is not None and old.shape == px.shape and old.dtype == px.dtype and np.array_equal(old, px):
                self.values["_px"] = old
            else:
                self.values["_px"], self.same = px.copy(), False
        self.same = self.same and _equal({k: v for k, v in self.values.items() if k != "_px"}, {k: v for k, v in before.values.items() if k != "_px"})
        mask = getattr(item, "mask", None)
        self.mask = None if mask is None else Part(mask, before.mask if before is not None and before.mask is not None and before.mask.item is mask else None)
        self.children = None
        if self.mask is not None and not self.mask.same or before is not None and (self.mask is None) != (before.mask is None):
            self.same = False

    def walk(self):
        yield self
        if self.mask is not None:
            yield self.mask
        for one in self.children or ():
            yield from one.walk()

    def back(self, image: Image, parent=None) -> Item:
        item = self.item
        for k in [k for k in vars(item) if k not in _APART and k not in self.values]:
            delattr(item, k)
        now = vars(item).get("_px")
        for k, v in self.values.items():
            if k == "_px" and v is not None:
                v = now if now is not None and now.shape == v.shape and now.dtype == v.dtype and np.array_equal(now, v) else v.copy()
            vars(item)[k] = dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v
        item.image, item.parent, item.there = image, parent, True
        image.world.items[item.id] = item
        if hasattr(item, "mask"):
            item.mask = None if self.mask is None else self.mask.back(image)
        if self.children is not None:
            item.children = [one.back(image, item) for one in self.children]
        return item


class Kept:
    PLAIN = ("width", "height", "bits", "mode", "resolution", "active", "active_channel", "floating")

    def __init__(self, image: Image, before: Optional["Kept"] = None):
        old = {id(one.item): one for one in before.parts()} if before is not None else {}

        def part(item: Item) -> Part:
            made = Part(item, old.get(id(item)))
            if item.kind == "group":
                made.children = [part(one) for one in item.children]
            return made
        self.root, self.channels, self.paths = ([part(one) for one in items] for items in (image.root, image.channels, image.paths))
        self.plain = {k: getattr(image, k, None) for k in self.PLAIN}
        self.guides, self.notes, self.shown = dict(image.guides), {k: list(v) if isinstance(v, list) else v for k, v in image.notes.items()}, list(image.parts)
        chosen = image.selection
        if before is not None and chosen is not None and before.selection is not None and np.array_equal(chosen, before.selection):
            self.selection = before.selection
        else:
            self.selection = None if chosen is None else chosen.copy()
        self.same = before is not None and all(one.same for one in self.parts()) and [id(x.item) for x in self.parts()] == [id(x.item) for x in before.parts()] and self.selection is before.selection \
            and (self.plain, self.guides, self.shown) == (before.plain, before.guides, before.shown)

    def parts(self):
        for one in (*self.root, *self.channels, *self.paths):
            yield from one.walk()

    def arrays(self):
        for one in self.parts():
            if one.values.get("_px") is not None:
                yield one.values["_px"]
        if self.selection is not None:
            yield self.selection

    def texels(self, item: Item) -> Optional[tuple]:
        found = next((one for one in self.parts() if one.item is item), None) or next((one for one in self.parts() if one.item.kind == item.kind and one.values.get("name") == item.name), None)
        if found is None:
            return None
        px = found.values.get("_px")
        if px is None and found.values.get("_later") is not None:
            px = found.values["_later"][2]()
        return None if px is None else (px, found.values.get("x", 0), found.values.get("y", 0))

    def back(self, image: Image) -> None:
        there = {id(one.item) for one in self.parts()}
        for items in (image.layers(), image.channels, image.paths):
            for one in list(items):
                if id(one) not in there:
                    one.there = False
                    image.world.items.pop(one.id, None)
        for k, v in self.plain.items():
            setattr(image, k, v)
        image.root, image.channels, image.paths = ([one.back(image) for one in parts] for parts in (self.root, self.channels, self.paths))
        image.guides, image.parts = dict(self.guides), list(self.shown)
        image.notes.clear()
        image.notes.update({k: list(v) if isinstance(v, list) else v for k, v in self.notes.items()})
        image.selection = None if self.selection is None else self.selection.copy()


class State:
    def __init__(self, name: str, kept: Optional[Kept] = None, snapshot: bool = False):
        self.name, self.kept, self.snapshot = name, kept, snapshot


class History:

    def __init__(self, image: Image):
        self.image, self.states, self.at, self.snapshots = image, [State("Open")], 0, []

    def _last(self) -> Optional[Kept]:
        return next((one.kept for one in reversed(self.states[:self.at + 1]) if one.kept is not None), None)

    def before(self, name: str) -> None:
        self.now()
        del self.states[self.at + 1:]
        self.states.append(State(name))
        self.at += 1
        self._less()

    def now(self) -> State:
        state = self.states[self.at]
        kept = Kept(self.image, self._last())
        if state.kept is None:
            state.kept = kept
        elif not kept.same:
            del self.states[self.at + 1:]
            state = State(state.name, kept)
            self.states.append(state)
            self.at += 1
        return state

    def go(self, state: State) -> None:
        self.now()
        if state not in self.states:
            del self.states[self.at + 1:]
            self.states.append(State(state.name, state.kept))
            state = self.states[-1]
        self.at = self.states.index(state)
        state.kept.back(self.image)

    def step(self, by: int) -> None:
        self.now()
        self.go(self.states[max(0, min(len(self.states) - 1, self.at + by))])

    def snapshot(self, name: str = "") -> State:
        made = State(name or f"Snapshot {len(self.snapshots) + 1}", self.now().kept, True)
        self.snapshots.append(made)
        return made

    def every(self) -> list:
        return [*self.snapshots, *self.states]

    def source(self) -> State:
        return self.snapshots[0] if self.snapshots else self.states[0]

    def _less(self) -> None:
        def size():
            return sum({id(a): a.nbytes for one in self.every() if one.kept is not None for a in one.kept.arrays()}.values())
        while len(self.states) > 3 and self.at > 2 and (len(self.states) > STATES or size() > ROOM):
            del self.states[1]
            self.at -= 1
