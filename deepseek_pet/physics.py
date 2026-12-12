"""纯 Python 物理: 重力/惯性/弹跳/任务栏行走. 不依赖 Qt, 可单测."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Body:
    x: float = 0.0  # 窗口左上角, 屏幕坐标
    y: float = 0.0
    w: float = 180.0
    h: float = 230.0
    vx: float = 0.0  # px/s
    vy: float = 0.0
    direction: int = 1  # 行走朝向: 1=右, -1=左(翻转精灵)
    on_ground: bool = True

    # 工作区边界 (availableGeometry): 底部即任务栏上沿
    left: float = 0.0
    right: float = 1920.0
    top: float = 0.0
    bottom: float = 1080.0  # 地面 y (宠物脚底)

    gravity: float = 1500.0
    bounce_damping: float = 0.42
    bounce_min_vy: float = 140.0

    @property
    def ground_y(self) -> float:
        return self.bottom - self.h

    def place_on_ground(self) -> None:
        self.y = self.ground_y
        self.vx = self.vy = 0.0
        self.on_ground = True

    def step(
        self, dt: float, walking: bool = False, walk_speed: float = 40.0
    ) -> str | None:
        """推进一帧. 返回事件: 'landed'|'bounced'|None."""
        if dt <= 0:
            return None
        dt = min(dt, 0.05)  # 防止切屏回来跳变
        event = None
        if walking and self.on_ground:
            if not self.vx:
                self.vx = self.direction * walk_speed
            self.direction = 1 if self.vx > 0 else -1
            self.x += self.vx * dt
            self.y = self.ground_y
        elif not self.on_ground:
            self.vy += self.gravity * dt
            # 限制下落速度防穿透
            self.vy = min(self.vy, 2200.0)
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.vx *= 1.0 - 0.24 * dt
            if self.y >= self.ground_y:
                self.y = self.ground_y
                impact = self.vy
                if impact > self.bounce_min_vy:
                    self.vy = -impact * self.bounce_damping
                    event = "bounced"
                    if abs(self.vy) < self.bounce_min_vy:
                        self.vy = 0.0
                        self.on_ground = True
                        self.vx = 0.0
                        event = "landed"
                else:
                    self.place_on_ground()
                    event = "landed"
        # 屏幕左右/顶部碰撞: 反弹或停靠并反向
        if self.x < self.left:
            self.x = self.left
            self.vx = abs(self.vx)
            if self.vx > 1:
                self.direction = 1
        elif self.x + self.w > self.right:
            self.x = self.right - self.w
            self.vx = -abs(self.vx)
            if self.vx < -1:
                self.direction = -1
        if self.y < self.top:
            self.y = self.top
            self.vy = abs(self.vy)
        return event

    def throw(self, vx: float, vy: float) -> None:
        self.vx = max(-1600.0, min(1600.0, vx))
        self.vy = max(-1800.0, min(600.0, vy))
        self.on_ground = False
        if self.vx > 20:
            self.direction = 1
        elif self.vx < -20:
            self.direction = -1
