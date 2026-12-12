"""配置加载: config/animations.json (动画帧数/速度/循环/触发) + 用户 settings.json (缩放/速度/自启)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def base_dir() -> Path:
    """源码运行=项目根; PyInstaller 冻结=_MEIPASS."""
    if getattr(sys, "frozen", False):
        return Path(vars(sys)["_MEIPASS"])
    return Path(__file__).resolve().parent.parent


def user_settings_path() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        d = Path(appdata) / "DeepSeekPet"
    else:
        d = base_dir() / ".deepseek_pet"
    d.mkdir(parents=True, exist_ok=True)
    return d / "settings.json"


@dataclass
class AnimDef:
    name: str
    prefix: str
    frame_count: int
    frame_indices: list
    fps: float
    loop: str  # loop | once | pingpong
    next: (
        str | None
    )  # once 播完后状态: None=保持当前, "return"=回进入前状态, 其他=该状态名
    sheet: str = ""
    rows: int = 1
    cols: int = 1
    trigger: str = ""


@dataclass
class PetConfig:
    settings: dict = field(default_factory=dict)
    animations: dict = field(default_factory=dict)  # name -> AnimDef
    root: Path = field(default_factory=lambda: base_dir())

    @classmethod
    def load(cls, path: Path | None = None) -> PetConfig:
        p = path or (base_dir() / "config" / "animations.json")
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"动画配置读取失败：{p}") from exc
        anims = {}
        for name, a in data.get("animations", {}).items():
            idx = a.get("frame_indices") or list(range(int(a["frame_count"])))
            anims[name] = AnimDef(
                name=name,
                prefix=a["prefix"],
                frame_count=int(a["frame_count"]),
                frame_indices=[int(i) for i in idx],
                fps=float(a.get("fps", 6)),
                loop=a.get("loop", "loop"),
                next=a.get("next"),
                sheet=a.get("sheet", ""),
                rows=int(a.get("rows", 1)),
                cols=int(a.get("cols", 1)),
                trigger=a.get("trigger", ""),
            )
        return cls(settings=data.get("settings", {}), animations=anims, root=base_dir())

    def s(self, key: str, default: Any = None) -> Any:
        # 用户 settings 覆盖默认
        if hasattr(self, "_user") and self._user and key in self._user:
            return self._user[key]
        return self.settings.get(key, default)

    def load_user(self) -> dict:
        p = user_settings_path()
        try:
            data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
            self._user = data if isinstance(data, dict) else {}
            for key in ("pet_height_px", "speed"):
                if not isinstance(self._user.get(key), (int, float)):
                    self._user.pop(key, None)
        except (OSError, json.JSONDecodeError):
            self._user = {}
        return self._user

    _user: dict = field(default_factory=dict, repr=False)

    def save_user(self, patch: dict) -> None:
        self.load_user()
        self._user.update(patch)
        user_settings_path().write_text(
            json.dumps(self._user, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    @property
    def frames_dir(self) -> Path:
        return self.root / "assets" / "frames"
