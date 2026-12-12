"""Transparent desktop pet. Physics, sprite registration and input use logical pixels."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from . import autostart
from .brain import PetBrain
from .config import PetConfig
from .physics import Body
from .sprites import SpriteLibrary


class PetWindow(QWidget):
    def __init__(self, cfg: PetConfig, library: SpriteLibrary, *, testing=False):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        # On Windows, Qt's translucent layered window already passes alpha-zero
        # pixels through. Toggling WS_EX_TRANSPARENT on a timer loses fast taps.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("DeepSeek 拟人桌宠")
        self.setWindowIcon(library.icon)
        self.cfg = cfg
        self.lib = library
        if not testing:
            cfg.load_user()
        self.min_h = cfg.s("min_height_px")
        self.max_h = cfg.s("max_height_px")
        self.height_px = max(self.min_h, min(self.max_h, int(cfg.s("pet_height_px"))))
        self.speed = max(0.5, min(2.0, float(cfg.s("speed", cfg.s("speed_default")))))
        self._time = self._motion = self._elapsed = 0.0
        self._tap = -1.0
        self._last_tick = time.monotonic()
        self.brain = PetBrain(cfg.settings, clock=lambda: self._time)
        self.brain.roam = cfg.s("roam", True)
        self._press: QPoint | None = None
        self._dragging = False
        self._drag_history: list[tuple[float, QPoint]] = []
        self._lean = 0.0
        self._state = "idle"
        self._frame_pos = 0
        self.body = Body(
            w=self.height_px,
            h=self.height_px,
            gravity=cfg.s("gravity_px_s2"),
            bounce_damping=cfg.s("bounce_damping"),
            bounce_min_vy=cfg.s("bounce_min_vy"),
        )
        self._bounds(QGuiApplication.primaryScreen())
        self.body.x = self.body.right - self.height_px - 60
        self.body.place_on_ground()
        self._position()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.menu = QMenu(self)
        self.menu.setStyleSheet("""
            QMenu {background:#f8fbff; color:#1e3651; border:1px solid #becfe3;
                   padding:6px; font: 10pt 'Microsoft YaHei UI';}
            QMenu::item {padding:6px 26px 6px 20px; border-radius:5px;}
            QMenu::item:selected {background:#deefff; color:#12569b;}
            QMenu::item:disabled {color:#75889e;}
            QMenu::separator {height:1px; background:#dfe8f2; margin:5px 8px;}
        """)
        self.menu.aboutToShow.connect(self._fill_menu)
        self.tray = QSystemTrayIcon(library.icon, self)
        self.tray.setToolTip("深海女仆 · 单击显示或隐藏，右键设置")
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._tray_click)
        if not testing and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.screenRemoved.connect(self._screen_changed)
            app.screenAdded.connect(self._watch_screen)
            for screen in app.screens():
                self._watch_screen(screen)
            app.aboutToQuit.connect(self.tray.hide)

    def _watch_screen(self, screen):
        screen.availableGeometryChanged.connect(self._screen_changed)
        screen.geometryChanged.connect(self._screen_changed)

    def _screen_changed(self, *_):
        self._bounds(
            QGuiApplication.screenAt(self.geometry().center())
            or QGuiApplication.primaryScreen()
        )
        self._position()
        self.update()

    def _bounds(self, screen):
        r = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1040)
        self.body.left, self.body.top = r.x(), r.y()
        self.body.right, self.body.bottom = r.x() + r.width(), r.y() + r.height()

    def _position(self):
        b = self.body
        b.x = max(b.left, min(b.right - b.w, b.x))
        b.y = b.ground_y if b.on_ground else max(b.top, min(b.ground_y, b.y))
        self.setGeometry(round(b.x), round(b.y), self.height_px, self.height_px)

    def showEvent(self, event):
        self._last_tick = time.monotonic()
        self._schedule()
        super().showEvent(event)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def _schedule(self):
        if self.brain.paused or not self.isVisible():
            self.timer.stop()
            return
        ms = (
            16
            if self._state in {"walk", "dragged", "fall", "land", "blink"}
            else (65 if self._state == "sleep" else 33)
        )
        if not self.timer.isActive() or ms != self.timer.interval():
            self.timer.start(ms)

    def _restart(self):
        self._state = self.brain.state
        self._elapsed = 0.0
        self._frame_pos = 0
        self._schedule()
        self.update()

    def _tick(self):
        now = time.monotonic()
        dt = min(now - self._last_tick, 0.15)
        self._last_tick = now
        if (
            self.brain.paused
            or self.menu.isVisible()
            or (self._press is not None and not self._dragging)
        ):
            return
        self.advance(dt)

    def _move_body(self, dt: float):
        brain, b = self.brain, self.body
        walking = brain.state == "walk" and b.on_ground
        if self._dragging:
            self._lean *= math.exp(-dt * 6)
        elif walking or not b.on_ground:
            if walking:
                b.vx = (
                    brain.direction
                    * brain.walk_speed
                    * self.speed
                    * self.height_px
                    / 230
                )
            # Integrate all elapsed time, including delayed timer callbacks.
            remaining = dt
            while remaining > 0:
                step = min(remaining, 1 / 90)
                remaining -= step
                event = b.step(step, walking=walking)
                if event == "landed":
                    brain.on_landed()
                    self._restart()
                    break
            if walking:
                brain.direction = b.direction
            self._position()

    def advance(self, dt: float):
        self._time += dt
        self._motion += dt * self.speed
        brain = self.brain
        brain.on_ground = self.body.on_ground
        brain.update()
        if self._state != brain.state:
            self._restart()
        self._move_body(dt)
        self._elapsed += dt * self.speed
        anim = self.cfg.animations[brain.state]
        count = len(anim.frame_indices)
        index = int(self._elapsed * anim.fps)
        if anim.loop == "once" and index >= count:
            brain.on_overlay_finished()
            self._restart()
        elif anim.loop == "hold":
            self._frame_pos = min(index, count - 1)
        elif anim.loop == "pingpong" and count > 1:
            self._frame_pos = count - 1 - abs(index % (2 * count - 2) - (count - 1))
        else:
            self._frame_pos = index % count
        self.update()

    def paintEvent(self, event):
        state = self._state
        pixels = round(self.height_px * self.devicePixelRatioF())
        if state in {"idle", "blink", "smile", "sleep", "dragged", "land"}:
            pixels = min(512, 2 * pixels)
        pix = self.lib.frame(state, self._frame_pos, pixels)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.scale(self.height_px / 512, self.height_px / 512)
            box = QRectF(0, 0, 512, 512)
            if state in {"idle", "blink", "smile"}:
                fin = self.lib.load("fin_00", pixels)
                p.save()
                p.translate(347, 401)
                p.rotate(-5 + 6 * math.sin(self._motion * 2.35))
                p.translate(-347, -401)
                p.drawPixmap(box, fin, QRectF(fin.rect()))
                p.restore()
            if state in {"idle", "blink", "smile", "sleep"}:
                breath = math.sin(self._motion * (1.55 if state == "sleep" else 2.12))
                p.translate(256, 512)
                p.scale(1 - 0.003 * breath, 1 + 0.009 * breath)
                p.translate(-256, -512)
            elif state == "walk" and self.body.direction < 0:
                p.translate(512, 0)
                p.scale(-1, 1)
            elif state == "dragged":
                p.translate(256, 42)
                p.rotate(self._lean + 1.3 * math.sin(self._motion * 6))
                p.translate(-256, -42)
            elif state == "land":
                squash = (
                    0.09 * math.sin(self._elapsed * 24) * math.exp(-self._elapsed * 9)
                )
                p.translate(256, 512)
                p.scale(1 + squash * 0.6, 1 - squash)
                p.translate(-256, -512)
            p.drawPixmap(box, pix, QRectF(pix.rect()))
            age = (self._time - self._tap) / 0.46
            if 0 <= age < 1 and state in {"blink", "idle"}:
                self._sparkles(p, age)

    @staticmethod
    def _sparkles(p, age):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(1 - age**2)
        p.setPen(QPen(QColor("#fff9ef"), 2))
        for x, y, r, color in [
            (138, 104, 17, "#ffc861"),
            (105, 133, 10, "#89e6fa"),
            (155, 65, 8, "#ffe29c"),
        ]:
            p.setBrush(QColor(color))
            r *= 0.65 + 0.5 * math.sin(age * math.pi)
            p.drawPolygon(
                QPolygonF(
                    [
                        QPointF(x + r * dx, y - 40 * age + r * dy)
                        for dx, dy in [
                            (0, -1.25),
                            (0.25, -0.27),
                            (1, 0),
                            (0.25, 0.27),
                            (0, 1.25),
                            (-0.25, 0.27),
                            (-1, 0),
                            (-0.25, -0.27),
                        ]
                    ]
                )
            )

    def mousePressEvent(self, event):
        g = event.globalPosition().toPoint()
        if event.button() == Qt.MouseButton.RightButton and self._press is None:
            self.menu.popup(g)
        elif event.button() == Qt.MouseButton.LeftButton and not self.brain.paused:
            self._press = g
            self._offset = g - self.pos()
            self._press_time = time.monotonic()
            self._drag_history = [(self._press_time, g)]
        event.accept()

    def mouseDoubleClickEvent(self, event):
        # Qt substitutes DoubleClick for the second press; count only releases.
        self.mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        g = event.globalPosition().toPoint()
        if not self._dragging:
            if (g - self._press).manhattanLength() < QApplication.startDragDistance():
                return
            self._dragging = True
            self.brain.start_drag()
            self.body.on_ground = False
            self._restart()
        screen = QGuiApplication.screenAt(g)
        if screen:
            self._bounds(screen)
        self.body.x, self.body.y = (g - self._offset).toTuple()
        self._position()
        now = time.monotonic()
        self._drag_history = [(t, pt) for t, pt in self._drag_history if now - t < 0.12]
        self._drag_history.append((now, g))
        self._lean = max(-2.3, min(2.3, (g.x() - self._drag_history[0][1].x()) * 0.05))
        event.accept()

    def _throw_velocity(self):
        now = time.monotonic()
        if now - self._drag_history[-1][0] > 0.075:
            return 0.0, 0.0
        hist = [(t, pt) for t, pt in self._drag_history if now - t <= 0.12]
        if len(hist) < 2:
            return 0.0, 0.0
        dt = max(0.016, now - hist[0][0])
        delta = hist[-1][1] - hist[0][1]
        return delta.x() / dt * 0.72, delta.y() / dt * 0.72

    def mouseReleaseEvent(self, event):
        if self._press is None or event.button() != Qt.MouseButton.LeftButton:
            return
        self._press = None
        if self._dragging:
            self._dragging = False
            vx, vy = self._throw_velocity()
            thrown = self.body.y < self.body.ground_y - 3 or vy < -130
            if thrown:
                self.body.throw(vx, vy)
            else:
                self.body.place_on_ground()
                self._position()
            self.brain.end_drag(thrown)
            self._restart()
        elif time.monotonic() - self._press_time < 0.6:
            reaction = self.brain.register_click()
            if reaction:
                if reaction == "blink":
                    self._tap = self._time
                self._restart()
        event.accept()

    def wheelEvent(self, event):
        if self._press is None and event.angleDelta().y():
            self.set_height(
                self.height_px + (15 if event.angleDelta().y() > 0 else -15)
            )
            event.accept()

    def _tray_click(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_visible()

    def _fill_menu(self):
        m = self.menu
        for action in m.actions():
            submenu = action.menu()
            if submenu is not None:
                submenu.deleteLater()
        m.clear()
        m.addAction(self.lib.icon, "深海女仆  ·  DeepSeek").setEnabled(False)
        m.addSeparator()
        ready = self.body.on_ground and not self.brain.paused
        if self.brain.state == "sleep":
            m.addAction("叫醒她", lambda: self.play("wake")).setEnabled(ready)
        else:
            m.addAction("打个盹", lambda: self.play("sleep")).setEnabled(ready)
        actions = m.addMenu("互动")
        actions.setEnabled(ready)
        for label, state in [
            ("眨眨眼", "blink"),
            ("笑一个", "smile"),
            ("逗她生气", "angry"),
            ("散散步", "walk"),
        ]:
            action = actions.addAction(label)
            action.triggered.connect(lambda checked=False, s=state: self.play(s))
            action.setEnabled(state != "walk" or self.brain.roam)
        roam = m.addAction("沿任务栏散步")
        roam.setCheckable(True)
        roam.setChecked(self.brain.roam)
        roam.triggered.connect(self._set_roam)
        m.addSeparator()
        sizes = m.addMenu(f"大小    {self.height_px} px")
        sizes.addAction("放大", lambda: self.set_height(self.height_px + 30))
        sizes.addAction("缩小", lambda: self.set_height(self.height_px - 30))
        sizes.addSeparator()
        for h in (140, 180, 230, 280, 320, 420):
            action = sizes.addAction(f"{h} px")
            action.setCheckable(True)
            action.setChecked(h == self.height_px)
            action.triggered.connect(lambda checked=False, v=h: self.set_height(v))
        speed = m.addMenu(f"速度    {self.speed:g}×")
        for opt in self.cfg.s("speed_options"):
            action = speed.addAction(f"{opt:g}×")
            action.setCheckable(True)
            action.setChecked(opt == self.speed)
            action.triggered.connect(lambda checked=False, v=opt: self.set_speed(v))
        m.addAction("继续" if self.brain.paused else "暂停", self.toggle_pause)
        if self.tray.isVisible():
            m.addAction(
                "隐藏到托盘" if self.isVisible() else "显示桌宠", self.toggle_visible
            )
        auto = m.addAction("开机自启动")
        auto.setCheckable(True)
        auto.setChecked(autostart.is_enabled())
        auto.triggered.connect(autostart.set_enabled)
        m.addSeparator()
        m.addAction("退出", QGuiApplication.quit)

    def _set_roam(self, enabled):
        self.brain.roam = enabled
        self.cfg.save_user({"roam": enabled})
        if not enabled and self._state == "walk":
            self.play("idle")

    def play(self, state):
        self.brain.force_state(state)
        self._restart()

    def toggle_pause(self):
        self.brain.paused = not self.brain.paused
        self._last_tick = time.monotonic()
        self._schedule()

    def toggle_visible(self):
        self.setVisible(not self.isVisible())

    def set_height(self, h):
        h = max(self.min_h, min(self.max_h, int(h)))
        self.body.x += (self.height_px - h) / 2
        self.body.y += self.height_px - h
        self.body.w = self.body.h = self.height_px = h
        self._position()
        self.update()
        self.cfg.save_user({"pet_height_px": h})

    def set_speed(self, v):
        self.speed = float(v)
        self.cfg.save_user({"speed": self.speed})
