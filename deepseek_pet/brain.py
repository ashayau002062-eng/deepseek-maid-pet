"""Pure behavior scheduler. Time is supplied by the window and stops when hidden."""

from __future__ import annotations

import random
import time

REACTIONS = {"blink", "angry", "smile", "wake", "land"}


class PetBrain:
    def __init__(
        self, settings: dict, rng: random.Random | None = None, clock=time.monotonic
    ):
        self.s = settings
        self.rng = rng or random.Random()
        self._now = clock
        self.state = "idle"
        self.paused = False
        self.on_ground = True
        self.roam = True
        self.last_interaction = self._now()
        self.click_times: list[float] = []
        self.direction = 1
        self.walk_speed = 75.0
        self._walk_until = 0.0
        self._next_smile = self._after("smile_interval_sec", (20, 45))
        self._rest()

    def _after(self, key, default):
        return self._now() + self.rng.uniform(*self.s.get(key, default))

    def _rest(self):
        self.state = "idle"
        self._next_walk = self._after("walk_rest_sec", (6, 14))
        self._next_blink = self._after("blink_interval_sec", (3.5, 7))

    def _walk(self):
        self.direction = self.rng.choice([-1, 1])
        self.walk_speed = self.rng.uniform(*self.s.get("walk_speed_px_s", (68, 82)))
        self._walk_until = self._after("walk_burst_sec", (3.5, 6.5))
        self.state = "walk"

    def touch(self):
        self.last_interaction = self._now()
        self.click_times.clear()

    def register_click(self) -> str | None:
        if self.paused or self.state in {"dragged", "fall", "land", "wake", "angry"}:
            return None
        if self.state == "sleep":
            self.force_state("wake")
            return self.state
        now = self.last_interaction = self._now()
        window = self.s.get("click_window_ms", 1200) / 1000
        self.click_times = [t for t in self.click_times if now - t <= window]
        self.click_times.append(now)
        if len(self.click_times) >= self.s.get("clicks_for_angry", 3):
            # A rapid third tap must interrupt even an unfinished blink.
            self.force_state("angry")
        else:
            if self.state == "walk":
                self._rest()
            self.state = "blink"
        return self.state

    def start_drag(self):
        self.force_state("dragged")

    def end_drag(self, thrown: bool):
        self.force_state("fall" if thrown else "idle")

    def on_landed(self):
        if self.state == "fall":
            self.state = "land"

    def on_overlay_finished(self):
        if self.state not in REACTIONS:
            return
        if self.state == "blink":
            self.state = "idle"
            self._next_blink = self._after("blink_interval_sec", (3.5, 7))
        else:
            self._rest()
            self._next_smile = self._after("smile_interval_sec", (20, 45))

    def force_state(self, state: str):
        self.touch()
        if state == "idle":
            self._rest()
        elif state == "walk":
            self._walk()
        else:
            self.state = state

    def update(self):
        if self.paused or self.state not in {"idle", "walk"}:
            return
        now = self._now()
        if not self.on_ground:
            return
        if now - self.last_interaction >= self.s.get("sleep_after_sec", 60):
            self.state = "sleep"
        elif self.state == "walk":
            # Do not cut to a front view every few steps just to blink.
            if not self.roam or now >= self._walk_until:
                self._rest()
        elif now >= self._next_smile:
            self.state = "smile"
        elif self.roam and now >= self._next_walk:
            self._walk()
        elif now >= self._next_blink:
            self.state = "blink"
