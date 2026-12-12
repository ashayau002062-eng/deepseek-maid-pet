"""Lazy, DPI-aware access to the registered sprite set."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap


class SpriteLibrary:
    def __init__(self, animations: dict, frames_dir: Path):
        self.animations = animations
        self.frames_dir = frames_dir
        self.icon = QIcon(str(frames_dir.parent / "app.ico"))
        self._frames: dict[str, tuple[int, QPixmap]] = {}

    def load(self, name: str, pixels: int) -> QPixmap:
        # One physical resolution at a time. Never scale an already scaled image.
        pixels = min(512, pixels)
        if name not in self._frames or self._frames[name][0] != pixels:
            path = self.frames_dir / f"{name}.png"
            pix = QPixmap(str(path))
            if pix.isNull():
                raise RuntimeError(
                    f"缺少或损坏的动画帧：{path}，请运行 tools/prepare_sprites.py"
                )
            if pix.height() != pixels:
                pix = pix.scaledToHeight(
                    pixels, Qt.TransformationMode.SmoothTransformation
                )
            self._frames[name] = (pixels, pix)
        return self._frames[name][1]

    def frame(self, state: str, pos: int, pixels: int) -> QPixmap:
        anim = self.animations[state]
        index = anim.frame_indices[pos]
        return self.load(f"{anim.prefix}_{index:02d}", pixels)
