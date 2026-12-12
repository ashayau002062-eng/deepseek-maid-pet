"""DeepSeek 拟人桌宠 · Windows desktop companion."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from deepseek_pet.config import PetConfig
from deepseek_pet.sprites import SpriteLibrary
from deepseek_pet.window import PetWindow


def run_selftest(win: PetWindow) -> int:
    """Run the production playback and physics at fixed intervals, isolated from user settings."""
    out = Path.cwd() / "selftest_output"
    out.mkdir(exist_ok=True)
    win.timer.stop()
    results = []

    def capture(name):
        image = win.grab().toImage()
        if (
            image.isNull()
            or image.pixelColor(0, 0).alpha()
            or not image.save(str(out / f"{name}.png"))
        ):
            raise RuntimeError(f"Invalid render: {name}")
        results.append(name)

    for state in (
        "idle",
        "blink",
        "walk",
        "angry",
        "smile",
        "sleep",
        "wake",
        "dragged",
    ):
        win.play(state)
        for _ in range(
            {
                "idle": 0,
                "blink": 5,
                "walk": 13,
                "angry": 56,
                "smile": 71,
                "sleep": 86,
                "wake": 5,
                "dragged": 35,
            }[state]
        ):
            win.advance(1 / 60)
        if win.brain.state != state:
            raise RuntimeError(f"Unexpected state: {win.brain.state}, expected {state}")
        capture(state)
    win.body.y -= 260
    win.body.throw(-160, 0)
    win.play("fall")
    capture("fall")
    for _ in range(240):
        win.advance(1 / 60)
        if win.brain.state == "land" and "land" not in results:
            capture("land")
        if win.brain.state == "idle":
            break
    if (
        not win.body.on_ground
        or win.brain.state != "idle"
        or set(results) != set(win.cfg.animations)
    ):
        raise RuntimeError(f"Playback failure: {results}")
    capture("recovered")
    summary = "SELFTEST_PASS: " + ", ".join(results)
    (out / "result.txt").write_text(summary, encoding="utf8")
    print(summary)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="DeepSeek 拟人桌宠")
    parser.add_argument("--autostart", action="store_true")
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="检查动作、透明渲染与落地，截图到当前目录",
    )
    args, _ = parser.parse_known_args()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    cfg = PetConfig.load()
    win = PetWindow(
        cfg, SpriteLibrary(cfg.animations, cfg.frames_dir), testing=args.selftest
    )
    if args.selftest:
        return run_selftest(win)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
