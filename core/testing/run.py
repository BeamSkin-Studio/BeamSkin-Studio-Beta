from __future__ import annotations

import collections
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from core import testing
from core.testing import game as games
from core.testing import mods, pictures

_ANSWER = 45
_START = 120
_CRASHES = 6
_MANY = 40


class Stopped(Exception):
    pass


class Run:
    FILES, STARTING, GAME, FINISHED = "files", "starting", "game", "finished"

    def __init__(self, items: list, store, game: games.Game, everything: bool = False, only_files: bool = False,
                 and_zip: bool = False, look: bool = False, second: Optional[games.Game] = None):
        self.items, self.store, self.game, self.second = items, store, game, second
        self.everything, self.only_files, self.and_zip, self.look = everything, only_files, and_zip, look
        self.events: collections.deque = collections.deque()
        self.phase, self.done, self.total = self.FILES, 0, len(items)
        self.error, self.began, self.game_items = "", time.time(), 0
        self.unchanged = 0
        self.games = 1
        self._stop, self._failed, self._counting = threading.Event(), threading.Event(), threading.Lock()
        self._thread = threading.Thread(target=self._run, name="testing", daemon=True)

    def start(self) -> "Run":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    @property
    def running(self) -> bool:
        return self.phase != self.FINISHED

    def _check(self) -> None:
        if self._stop.is_set() or self._failed.is_set():
            raise Stopped

    def _run(self) -> None:
        try:
            version = games.version()
            self._files(version)
            if self.only_files:
                return
            able = [item for item in self.items if item.config]
            left = [item for item in able if self.look or self.everything or self.store.needs_game(item.key)]
            self.game_items, self.unchanged = len(left), len(able) - len(left)
            if left:
                self.phase, self.done, self.total = self.STARTING, 0, len(left)
                parts = self._shared(left)
                self.games = len(parts)
                with ThreadPoolExecutor(len(parts), thread_name_prefix="testing game") as pool:
                    ends = [pool.submit(self._one_game, game, some) for game, some in parts]
                for end in sorted((end.exception() for end in ends if end.exception()), key=lambda e: isinstance(e, Stopped)):
                    raise end
        except Stopped:
            print("[DEBUG] testing: stopped by the user")
        except games.NoGame as e:
            self.error = str(e)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.error = f"The test failed. {type(e).__name__}: {e}"
        finally:
            self.store.save()
            self.phase = self.FINISHED

    def _files(self, version: str) -> None:
        cars = collections.OrderedDict()
        for item in self.items:
            cars.setdefault(item.body.carid, []).append(item)
        work = testing.folder("work")
        for name in os.listdir(work):
            if name.endswith((".pc", ".jpg")):
                os.remove(os.path.join(work, name))

        def one(carid: str, some: list) -> None:
            if self._stop.is_set():
                return
            mods.make(carid, some, games.made_folder(), work, and_zip=self.and_zip)
            for item in some:
                self.store.files_checked(item, version)
                self.events.append(item.key)
                self.done += 1
        with ThreadPoolExecutor(min(4, max(1, (os.cpu_count() or 2) // 2)), thread_name_prefix="testing") as pool:
            for future in [pool.submit(one, carid, some) for carid, some in cars.items()]:
                future.result()
        self.store.save()
        self._check()

    def _shared(self, items: list) -> list:
        cars = collections.OrderedDict()
        for item in items:
            cars.setdefault(item.body.carid, []).append(item)
        if self.look or self.second is None or len(items) < _MANY or len(cars) < 2 or not games.room_for_two():
            return [(self.game, items)]
        halves = [], []
        for some in sorted(cars.values(), key=len, reverse=True):
            min(halves, key=len).extend(some)
        return [(self.game, halves[0]), (self.second, halves[1])]

    def _one_game(self, game: games.Game, items: list) -> None:
        try:
            self._in_the_game(game, items)
        except BaseException:
            self._failed.set()
            raise
        finally:
            if not self.look or self._stop.is_set():
                game.stop()

    def _counted(self, item) -> None:
        self.events.append(item.key)
        with self._counting:
            self.done += 1

    def _ready(self, game: games.Game, items: list) -> None:
        carids = list(dict.fromkeys(item.body.carid for item in items))
        if not self.look:
            game.stop()
        new = game.add_vehicle_mods(carids)
        if game.take(carids) or new:
            game.stop()
        if game.running:
            return
        self._check()
        game.start()
        until = time.monotonic() + _START
        while not game.ready:
            self._check()
            if not game.running or time.monotonic() > until:
                game.stop()
                raise games.NoGame("BeamNG.drive did not start. Try to start it by hand once, then test again.")
            time.sleep(0.1)

    def _in_the_game(self, game: games.Game, items: list) -> None:
        left, crashed, crashes = collections.deque(items), collections.Counter(), 0
        while left:
            now = list(left)
            self._ready(game, now)
            self.phase = self.GAME
            job = game.send(now, look=self.look)
            if self.look:
                return
            index, last = 0, time.monotonic()
            while index < len(now):
                self._check()
                result = game.result(job, index + 1)
                if result is not None:
                    left.popleft()
                    self._got(game, now[index], result)
                    index, last = index + 1, time.monotonic()
                    continue
                if not game.running or time.monotonic() - last > _ANSWER:
                    break
                time.sleep(0.03)
            if index >= len(now):
                return
            if game.closed_by_hand:
                raise games.NoGame("BeamNG.drive was closed before the test was finished.")
            item, hangs = left.popleft(), game.running
            print(f"[WARNING] testing: BeamNG.drive {'hangs' if hangs else 'crashed'} at {item.key}")
            game.stop()
            crashes, crashed[item.key] = crashes + 1, crashed[item.key] + 1
            if crashed[item.key] < 2:
                left.append(item)
            else:
                self.store.seen_in_game(item, ["BeamNG.drive hangs with this skin." if hangs else "BeamNG.drive crashes with this skin."], {})
                self._counted(item)
            if crashes >= _CRASHES:
                raise games.NoGame(f"BeamNG.drive crashed {crashes} times. The rest was not tested.")

    def _got(self, game: games.Game, item, result: dict) -> None:
        found = games.judge(item, result, game.said_about(item.key))
        shots = {shot["name"]: game.picture(shot["file"]) for shot in result.get("pictures") or ()}
        try:
            lost = pictures.missing_colours(item.kind, list(shots.values()))
        except (OSError, ValueError) as e:
            print(f"[WARNING] testing: the pictures of {item.key}: {type(e).__name__}: {e}")
            shots, lost = {}, []
        if lost:
            found.append(f"The pictures do not show {' and '.join(lost)}.")
        self.store.seen_in_game(item, found, shots)
        self._counted(item)
