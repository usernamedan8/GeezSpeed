"""Custom-painted gauge and start button."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

ARC_START = 210.0   # degrees, counter-clockwise from 3 o'clock
ARC_SWEEP = 240.0

# (full scale, major step) in MB/s
SCALES = [(400, 50), (1000, 100), (2000, 250), (4000, 500), (8000, 1000),
          (16000, 2000), (32000, 4000)]


def _metal(center: QPointF, angle: float = -45) -> QConicalGradient:
    g = QConicalGradient(center, angle)
    for i, col in enumerate(["#e4e6e9", "#6b6f75", "#f6f7f8", "#55595f"] * 2 + ["#e4e6e9"]):
        g.setColorAt(i / 8, QColor(col))
    return g


class Gauge(QWidget):
    def __init__(self, title: str, accent: str, parent=None):
        super().__init__(parent)
        self.title = title
        self.accent = QColor(accent)
        self._value = 0.0
        self._target = 0.0
        self._active = False
        self.set_scale(8000)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._timer = QTimer(self, interval=16, timeout=self._tick)
        self._timer.start()

    # ---- state ------------------------------------------------------------
    def set_scale(self, full_scale: int):
        for mx, step in SCALES:
            if mx >= full_scale:
                self.max, self.step = mx, step
                break
        else:
            self.max, self.step = SCALES[-1]
        self.update()

    def set_target(self, mbps: float):
        self._target = max(0.0, mbps)
        if self._target > self.max * 0.97 and self.max < SCALES[-1][0]:
            self.set_scale(self.max + 1)

    def set_active(self, on: bool):
        if on != self._active:
            self._active = on
            self.update()

    def _tick(self):
        d = self._target - self._value
        if abs(d) < 0.05:
            if self._value != self._target:
                self._value = self._target
                self.update()
            return
        self._value += d * 0.14
        self.update()

    # ---- painting ---------------------------------------------------------
    def _pt(self, c: QPointF, r: float, deg: float) -> QPointF:
        a = math.radians(deg)
        return QPointF(c.x() + r * math.cos(a), c.y() - r * math.sin(a))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        side = min(self.width(), self.height())
        r = side / 2 - 6
        c = QPointF(self.width() / 2, self.height() / 2)
        p.setPen(Qt.NoPen)

        # drop shadow
        sh = QRadialGradient(c + QPointF(0, r * 0.04), r * 1.03)
        sh.setColorAt(0.9, QColor(0, 0, 0, 150))
        sh.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(sh)
        p.drawEllipse(c + QPointF(0, r * 0.04), r * 1.03, r * 1.03)

        # brushed-metal bezel, dark lip, face
        p.setBrush(_metal(c))
        p.drawEllipse(c, r, r)
        p.setBrush(QColor("#0a0b0d"))
        p.drawEllipse(c, r * 0.925, r * 0.925)
        face = QRadialGradient(c - QPointF(0, r * 0.3), r * 1.25)
        face.setColorAt(0.0, QColor("#3a3e45"))
        face.setColorAt(0.5, QColor("#1b1d21"))
        face.setColorAt(1.0, QColor("#07080a"))
        p.setBrush(face)
        p.drawEllipse(c, r * 0.905, r * 0.905)

        frac = min(self._value / self.max, 1.0)

        # coloured band
        br = r * 0.815
        rect = QRectF(c.x() - br, c.y() - br, 2 * br, 2 * br)
        p.setPen(QPen(QColor("#24272c"), r * 0.04, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(rect, int(ARC_START * 16), int(-ARC_SWEEP * 16))
        if frac > 0.001:
            glow = QColor(self.accent)
            glow.setAlpha(70 if self._active else 35)
            p.setPen(QPen(glow, r * 0.075, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(rect, int(ARC_START * 16), int(-ARC_SWEEP * frac * 16))
            band = QColor(self.accent)
            if not self._active:
                band = band.darker(150)
            p.setPen(QPen(band, r * 0.04, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(rect, int(ARC_START * 16), int(-ARC_SWEEP * frac * 16))

        # ticks and numbers
        majors = self.max // self.step
        minors_per = 5
        n = majors * minors_per
        f = QFont(self.font())
        f.setPixelSize(max(9, int(r * 0.07)))
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        for i in range(n + 1):
            t = i / n
            deg = ARC_START - ARC_SWEEP * t
            major = i % minors_per == 0
            r1 = r * 0.865
            r2 = r * (0.745 if major else 0.80)
            col = QColor("#eceef0") if major else QColor("#7d828a")
            p.setPen(QPen(col, r * (0.014 if major else 0.007), Qt.SolidLine, Qt.FlatCap))
            p.drawLine(self._pt(c, r1, deg), self._pt(c, r2, deg))
            if major:
                val = int(round(t * self.max))
                txt = f"{val / 1000:g}k" if val >= 1000 and self.max >= 8000 else str(val)
                tp = self._pt(c, r * 0.63, deg)
                p.setPen(QColor("#d4d7db"))
                p.drawText(QRectF(tp.x() - r * 0.2, tp.y() - r * 0.06, r * 0.4, r * 0.12),
                           Qt.AlignCenter, txt)

        # title + unit
        f.setPixelSize(int(r * 0.095))
        f.setWeight(QFont.Bold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, r * 0.02)
        p.setFont(f)
        p.setPen(self.accent if self._active else QColor("#aeb3ba"))
        p.drawText(QRectF(c.x() - r * 0.5, c.y() - r * 0.42, r, r * 0.14), Qt.AlignCenter,
                   self.title)
        f.setPixelSize(int(r * 0.055))
        f.setWeight(QFont.Medium)
        f.setLetterSpacing(QFont.AbsoluteSpacing, r * 0.01)
        p.setFont(f)
        p.setPen(QColor("#80868e"))
        p.drawText(QRectF(c.x() - r * 0.5, c.y() - r * 0.29, r, r * 0.09), Qt.AlignCenter,
                   "MB/s")

        # digital readout
        box = QRectF(c.x() - r * 0.42, c.y() + r * 0.36, r * 0.84, r * 0.3)
        g = QLinearGradient(box.topLeft(), box.bottomLeft())
        g.setColorAt(0, QColor("#020304"))
        g.setColorAt(1, QColor("#121418"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#2e3238"), max(1.0, r * 0.006)))
        p.drawRoundedRect(box, r * 0.05, r * 0.05)
        f.setPixelSize(int(r * 0.16))
        f.setWeight(QFont.DemiBold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0)
        f.setStyleHint(QFont.Monospace)
        p.setFont(f)
        txt_col = QColor("#ffffff") if self._active else QColor("#c8ccd2")
        p.setPen(txt_col)
        p.drawText(box, Qt.AlignCenter, f"{self._value:,.1f}" if self._value < 1000
                   else f"{self._value:,.0f}")

        # needle
        deg = ARC_START - ARC_SWEEP * frac
        p.save()
        p.translate(c)
        p.rotate(-deg)
        needle = QPolygonF([QPointF(-r * 0.15, -r * 0.028), QPointF(r * 0.78, -r * 0.008),
                            QPointF(r * 0.84, 0), QPointF(r * 0.78, r * 0.008),
                            QPointF(-r * 0.15, r * 0.028)])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 120))
        p.drawPolygon(needle.translated(r * 0.015, r * 0.03))
        ng = QLinearGradient(QPointF(0, -r * 0.03), QPointF(0, r * 0.03))
        ng.setColorAt(0, self.accent.lighter(135))
        ng.setColorAt(0.5, self.accent)
        ng.setColorAt(1, self.accent.darker(160))
        p.setBrush(ng)
        p.drawPolygon(needle)
        p.restore()
        p.setPen(Qt.NoPen)

        # hub
        p.setBrush(_metal(c, 30))
        p.drawEllipse(c, r * 0.085, r * 0.085)
        hub = QRadialGradient(c - QPointF(r * 0.015, r * 0.015), r * 0.05)
        hub.setColorAt(0, QColor("#4a4e55"))
        hub.setColorAt(1, QColor("#121316"))
        p.setBrush(hub)
        p.drawEllipse(c, r * 0.05, r * 0.05)

        # glass reflection
        path = QPainterPath()
        path.addEllipse(c, r * 0.9, r * 0.9)
        hl = QPainterPath()
        hl.addEllipse(QRectF(c.x() - r * 0.75, c.y() - r * 0.9, r * 1.5, r * 0.95))
        gl = QLinearGradient(QPointF(0, c.y() - r * 0.9), QPointF(0, c.y()))
        gl.setColorAt(0, QColor(255, 255, 255, 28))
        gl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(gl)
        p.drawPath(path.intersected(hl))
        p.end()


class StartButton(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(156, 156)
        self._running = False
        self._pulse = 0.0
        self._timer = QTimer(self, interval=30, timeout=self._anim)

    def set_running(self, on: bool):
        self._running = on
        if on:
            self._timer.start()
        else:
            self._timer.stop()
            self._pulse = 0.0
        self.update()

    def _anim(self):
        self._pulse = (self._pulse + 0.045) % (2 * math.pi)
        self.update()

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = min(self.width(), self.height()) / 2 - 4
        hover = self.underMouse() and self.isEnabled()
        p.setPen(Qt.NoPen)

        # glow ring
        accent = QColor("#ff5b3a") if self._running else QColor("#3ad1ff")
        strength = (0.55 + 0.45 * math.sin(self._pulse)) if self._running else (0.6 if hover else 0.3)
        glow = QRadialGradient(c, r)
        gc = QColor(accent)
        gc.setAlphaF(0.55 * strength)
        glow.setColorAt(0.82, gc)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(glow)
        p.drawEllipse(c, r, r)

        # bezel
        p.setBrush(_metal(c, 20))
        p.drawEllipse(c, r * 0.86, r * 0.86)
        p.setBrush(QColor("#08090b"))
        p.drawEllipse(c, r * 0.78, r * 0.78)

        # cap
        pressed = self.isDown()
        cap = QRadialGradient(c - QPointF(0, r * 0.35), r * 1.0)
        top = "#3b3f46" if not pressed else "#202328"
        if hover and not pressed:
            top = "#474c54"
        cap.setColorAt(0, QColor(top))
        cap.setColorAt(1, QColor("#0e0f12"))
        p.setBrush(cap)
        p.drawEllipse(c, r * 0.745, r * 0.745)

        # accent ring on the cap
        ring = QColor(accent)
        ring.setAlphaF(0.35 + 0.65 * strength if self._running else (0.9 if hover else 0.6))
        p.setPen(QPen(ring, r * 0.025))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r * 0.66, r * 0.66)

        # label
        f = QFont(self.font())
        f.setPixelSize(int(r * 0.24))
        f.setWeight(QFont.Bold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, r * 0.03)
        p.setFont(f)
        p.setPen(QColor("#ffffff") if self.isEnabled() else QColor("#6b7078"))
        text = "STOP" if self._running else "START"
        p.drawText(QRectF(c.x() - r, c.y() - r * 0.2, 2 * r, r * 0.4), Qt.AlignCenter, text)

        # gloss
        gl = QLinearGradient(QPointF(0, c.y() - r * 0.75), QPointF(0, c.y()))
        gl.setColorAt(0, QColor(255, 255, 255, 40))
        gl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(gl)
        p.drawEllipse(QRectF(c.x() - r * 0.6, c.y() - r * 0.72, r * 1.2, r * 0.7))
        p.end()
