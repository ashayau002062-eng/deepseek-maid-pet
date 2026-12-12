"""纯逻辑测试 (无 GUI): 状态机触发 + 物理. 运行: python -m unittest discover -s tests -v"""

import random
import unittest

from deepseek_pet.brain import PetBrain
from deepseek_pet.config import PetConfig
from deepseek_pet.physics import Body

SETTINGS = {
    "sleep_after_sec": 60,
    "click_window_ms": 1200,
    "clicks_for_angry": 3,
    "blink_interval_sec": [1000, 1000],
    "smile_interval_sec": [1000, 1000],
    "walk_burst_sec": [5, 12],
    "walk_rest_sec": [0.01, 0.02],
    "walk_speed_px_s": [28, 55],
}


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def make_brain():
    clock = Clock()
    brain = PetBrain(SETTINGS, rng=random.Random(42), clock=clock)
    return brain, clock


class TestConfig(unittest.TestCase):
    def test_loads_all_animations(self):
        cfg = PetConfig.load()
        for name in [
            "idle",
            "blink",
            "walk",
            "angry",
            "smile",
            "sleep",
            "wake",
            "dragged",
            "fall",
            "land",
        ]:
            self.assertIn(name, cfg.animations, name)
        self.assertEqual(cfg.animations["walk"].frame_indices, list(range(8)))
        self.assertEqual(cfg.animations["angry"].loop, "once")


class TestBrain(unittest.TestCase):
    def test_single_click_blinks_then_returns(self):
        brain, _ = make_brain()
        self.assertEqual(brain.register_click(), "blink")
        self.assertEqual(brain.state, "blink")
        brain.on_overlay_finished()
        self.assertEqual(brain.state, "idle")

    def test_three_rapid_clicks_angry(self):
        brain, clock = make_brain()
        brain.register_click()
        brain.on_overlay_finished()
        clock.t += 0.2
        brain.register_click()
        brain.on_overlay_finished()
        clock.t += 0.2
        self.assertEqual(brain.register_click(), "angry")
        self.assertEqual(brain.state, "angry")

    def test_slow_clicks_do_not_angry(self):
        brain, clock = make_brain()
        for _ in range(3):
            brain.register_click()
            brain.on_overlay_finished()
            clock.t += 2.0  # 超出 click_window
        self.assertNotEqual(brain.state, "angry")

    def test_sleep_after_timeout_and_wake(self):
        brain, clock = make_brain()
        clock.t += 61
        brain.update()
        self.assertEqual(brain.state, "sleep")
        self.assertEqual(brain.register_click(), "wake")
        brain.on_overlay_finished()
        self.assertEqual(brain.state, "idle")

    def test_no_sleep_while_airborne(self):
        brain, clock = make_brain()
        brain.on_ground = False
        clock.t += 61
        brain.update()
        self.assertNotEqual(brain.state, "sleep")

    def test_walk_then_rest(self):
        brain, clock = make_brain()
        brain._next_walk = 0.0
        brain.update()
        self.assertEqual(brain.state, "walk")
        clock.t += 20  # 超过 burst(≤12s) 但未到 sleep(60s)
        brain.update()
        self.assertEqual(brain.state, "idle")

    def test_drag_and_throw_states(self):
        brain, _ = make_brain()
        brain.start_drag()
        self.assertEqual(brain.state, "dragged")
        brain.end_drag(thrown=True)
        self.assertEqual(brain.state, "fall")
        brain.on_landed()
        self.assertEqual(brain.state, "land")
        brain.on_overlay_finished()
        self.assertEqual(brain.state, "idle")

    def test_smile_triggered_when_due(self):
        brain, _clock = make_brain()
        brain._next_smile = 0.0
        brain.update()
        self.assertEqual(brain.state, "smile")


class TestPhysics(unittest.TestCase):
    def make_body(self, grounded=True):
        b = Body(x=100, y=800, w=160, h=230, left=0, right=1920, top=0, bottom=1030)
        if grounded:
            b.place_on_ground()
        else:
            b.on_ground = False
            b.vy = 0.0
        return b

    def test_gravity_falls_and_lands(self):
        b = self.make_body(grounded=False)
        events = []
        for _ in range(300):
            e = b.step(1 / 60)
            if e:
                events.append(e)
            if b.on_ground:
                break
        self.assertTrue(b.on_ground)
        self.assertEqual(b.y, b.ground_y)
        self.assertIn("landed", events)

    def test_bounce_before_settle(self):
        b = self.make_body(grounded=False)
        b.y = b.ground_y - 300
        b.vy = 900
        events = [b.step(1 / 60) for _ in range(30)]
        self.assertIn("bounced", events)

    def test_walk_moves_and_turns_at_edge(self):
        b = self.make_body()
        b.vx = -40
        for _ in range(200):
            b.step(1 / 60, walking=True)
            if b.x <= b.left:
                break
        self.assertEqual(b.x, b.left)
        self.assertGreater(b.vx, 0)  # 已反向

    def test_throw_clamps_speed(self):
        b = self.make_body()
        b.throw(99999, -99999)
        self.assertLessEqual(b.vx, 1600)
        self.assertGreaterEqual(b.vy, -1800)
        self.assertFalse(b.on_ground)


if __name__ == "__main__":
    unittest.main()
