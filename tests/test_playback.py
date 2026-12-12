"""Regression checks for motion, native Qt events, and the artwork on screen."""

import random
import unittest
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from deepseek_pet.brain import PetBrain
from deepseek_pet.config import PetConfig
from deepseek_pet.physics import Body
from deepseek_pet.sprites import SpriteLibrary
from deepseek_pet.window import PetWindow


class TestTiming(unittest.TestCase):
    def test_walk_is_pixels_per_second(self):
        for fps in (24, 60, 120):
            b = Body(x=150, vx=48)
            for _ in range(fps):
                b.step(1 / fps, walking=True)
            self.assertAlmostEqual(b.x, 198)

    def test_smile_has_a_cooldown(self):
        t = 0.0
        brain = PetBrain({"smile_interval_sec": [2, 2]}, random.Random(0), lambda: t)
        t = 2.0
        brain.update()
        self.assertEqual(brain.state, "smile")
        brain.on_overlay_finished()
        for _ in range(100):
            brain.update()
            self.assertEqual(brain.state, "idle")

    def test_walk_not_interrupted_by_automatic_blink(self):
        t = 0.0
        brain = PetBrain({"blink_interval_sec": [0.1, 0.1]}, clock=lambda: t)
        brain.force_state("walk")
        t = 1.0
        brain.update()
        self.assertEqual(brain.state, "walk")


class TestPlayback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        cfg = PetConfig.load()
        self.win = PetWindow(
            cfg, SpriteLibrary(cfg.animations, cfg.frames_dir), testing=True
        )
        self.addCleanup(self.win.deleteLater)
        self.addCleanup(self.win.close)

    def test_fast_clicks_during_blink(self):
        w = self.win
        left = Qt.MouseButton.LeftButton
        QTest.mouseClick(w, left)
        self.assertEqual(w.brain.state, "blink")
        QTest.mouseDClick(w, left)
        QTest.mouseRelease(w, left)
        self.assertEqual(w.brain.state, "blink")
        QTest.mouseClick(w, left)
        self.assertEqual(w.brain.state, "angry")

    def test_sleep_and_wake_sequence(self):
        w = self.win
        w.play("sleep")
        for _ in range(14):
            w.advance(0.1)
        self.assertEqual(w._frame_pos, 2)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton)
        self.assertEqual(w.brain.state, "wake")
        for _ in range(15):
            w.advance(0.1)
        self.assertEqual(w.brain.state, "idle")

    def test_drag_hold_release_and_recover(self):
        w = self.win
        w.show()
        QTest.mousePress(w, Qt.MouseButton.LeftButton)
        QTest.mouseMove(w, QPoint(15, -50))
        self.assertEqual(w.brain.state, "dragged")
        QTest.qWait(130)
        QTest.mouseRelease(w, Qt.MouseButton.LeftButton)
        self.assertEqual(w.brain.state, "fall")
        self.assertEqual(w.body.vx, 0)
        seen = set()
        for _ in range(210):
            w.advance(1 / 60)
            seen.add(w.brain.state)
        self.assertTrue({"land", "idle"}.issubset(seen))
        self.assertEqual(w.body.y, w.body.ground_y)

    def test_pause_hide_and_resume(self):
        w = self.win
        w.show()
        self.assertTrue(w.timer.isActive())
        w.toggle_pause()
        self.assertFalse(w.timer.isActive())
        w.toggle_pause()
        w.hide()
        self.assertFalse(w.timer.isActive())
        w.show()
        self.assertTrue(w.timer.isActive())

    @patch.object(PetConfig, "save_user")
    def test_resize_preserves_ground_and_screen(self, save):
        w = self.win
        w.body.x = w.body.right - w.height_px
        w.set_height(420)
        self.assertEqual(w.geometry().bottom() + 1, w.body.bottom)
        self.assertEqual(w.geometry().right() + 1, w.body.right)
        save.assert_called_once_with({"pet_height_px": 420})

    def test_rendered_poses_are_full_length(self):
        w = self.win
        for state in ("idle", "blink", "smile", "angry", "walk", "dragged", "sleep"):
            w.play(state)
            for i in range(len(w.cfg.animations[state].frame_indices)):
                w._frame_pos = i
                img = w.grab().toImage()
                self.assertEqual(img.pixelColor(0, 0).alpha(), 0)
                self.assertEqual(
                    img.pixelColor(img.width() // 2, img.height() // 2).alpha(), 255
                )
                if state in {"idle", "blink", "smile"}:
                    # Shoes on both sides and transparent space between them.
                    alpha = [
                        img.pixelColor(
                            round(img.width() * x), round(img.height() * 0.953)
                        ).alpha()
                        for x in (0.38, 0.48, 0.57)
                    ]
                    self.assertEqual(alpha, [255, 0, 255], (state, i, alpha))

    def test_menu_is_refreshable(self):
        w = self.win
        w._fill_menu()
        before = len(w.menu.actions())
        w.play("sleep")
        w._fill_menu()
        self.assertEqual(len(w.menu.actions()), before)
        self.assertIn("叫醒她", [a.text() for a in w.menu.actions()])
