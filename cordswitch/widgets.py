import os

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QObject,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget


class MergedSlidingTabBar(QWidget):
    currentChanged = Signal(int)

    def __init__(self, labels, parent=None):
        super().__init__(parent)
        self._labels = list(labels)
        self._current = 0
        self._hovered = -1
        self._font = QFont("Segoe UI", 9, QFont.DemiBold)
        self.setFixedHeight(36)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

        r0 = self._segment_rect(0)
        self._pill_x = r0.x()
        self._pill_w = r0.width()

        self._anim_group = QParallelAnimationGroup(self)
        self._anim_x = QPropertyAnimation(self, b"pillX", self)
        self._anim_x.setDuration(200)
        self._anim_x.setEasingCurve(QEasingCurve.OutCubic)
        self._anim_w = QPropertyAnimation(self, b"pillW", self)
        self._anim_w.setDuration(200)
        self._anim_w.setEasingCurve(QEasingCurve.OutCubic)
        self._anim_group.addAnimation(self._anim_x)
        self._anim_group.addAnimation(self._anim_w)

    def _get_pill_x(self):
        return self._pill_x

    def _set_pill_x(self, val):
        self._pill_x = float(val)
        self.update()

    pillX = Property(float, _get_pill_x, _set_pill_x)

    def _get_pill_w(self):
        return self._pill_w

    def _set_pill_w(self, val):
        self._pill_w = float(val)
        self.update()

    pillW = Property(float, _get_pill_w, _set_pill_w)

    def _segment_rect(self, index: int) -> QRectF:
        fm = QFontMetrics(self._font)
        x = 0.5
        gap = 4.0
        for i, lbl in enumerate(self._labels):
            w = max(84.0, float(fm.horizontalAdvance(lbl) + 30))
            if i == index:
                return QRectF(x, 1.0, w, self.height() - 1.0)
            x += w + gap
        return QRectF(0.5, 1.0, 90.0, self.height() - 1.0)

    def setTabText(self, index: int, text: str):
        if 0 <= index < len(self._labels):
            self._labels[index] = text
            r = self._segment_rect(self._current)
            self._pill_x = r.x()
            self._pill_w = r.width()
            self.update()

    def setCurrentIndex(self, index: int, animate: bool = True):
        if not (0 <= index < len(self._labels)):
            return
        changed = index != self._current
        self._current = index
        target = self._segment_rect(index)

        if animate and self.isVisible():
            self._anim_group.stop()
            self._anim_x.setStartValue(self._pill_x)
            self._anim_x.setEndValue(target.x())
            self._anim_w.setStartValue(self._pill_w)
            self._anim_w.setEndValue(target.width())
            self._anim_group.start()
        else:
            self._pill_x = target.x()
            self._pill_w = target.width()
            self.update()

        if changed:
            self.currentChanged.emit(index)

    def mouseMoveEvent(self, event):
        pos = event.position()
        hov = -1
        for i in range(len(self._labels)):
            if self._segment_rect(i).contains(pos):
                hov = i
                break
        if hov != self._hovered:
            self._hovered = hov
            self.update()

    def leaveEvent(self, event):
        if self._hovered != -1:
            self._hovered = -1
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.position()
            for i in range(len(self._labels)):
                if self._segment_rect(i).contains(pos):
                    self.setCurrentIndex(i, animate=True)
                    break

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        for i in range(len(self._labels)):
            if i == self._current:
                continue
            r = self._segment_rect(i)
            if i == self._hovered:
                path = QPainterPath()
                rad = 7.0
                x, y, w, h = r.x(), r.y() + 1.0, r.width(), self.height() - 4.0
                path.moveTo(x, y + h)
                path.lineTo(x, y + rad)
                path.quadTo(x, y, x + rad, y)
                path.lineTo(x + w - rad, y)
                path.quadTo(x + w, y, x + w, y + rad)
                path.lineTo(x + w, y + h)
                path.closeSubpath()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#23262C"))
                p.drawPath(path)

        x = self._pill_x
        y = 0.5
        w = self._pill_w
        h = float(self.height())
        rad = 7.0

        fill_path = QPainterPath()
        fill_path.moveTo(x, h)
        fill_path.lineTo(x, y + rad)
        fill_path.quadTo(x, y, x + rad, y)
        fill_path.lineTo(x + w - rad, y)
        fill_path.quadTo(x + w, y, x + w, y + rad)
        fill_path.lineTo(x + w, h)
        fill_path.closeSubpath()

        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#202328"))
        p.drawPath(fill_path)

        border_path = QPainterPath()
        border_path.moveTo(x, h - 1.5)
        border_path.lineTo(x, y + rad)
        border_path.quadTo(x, y, x + rad, y)
        border_path.lineTo(x + w - rad, y)
        border_path.quadTo(x + w, y, x + w, y + rad)
        border_path.lineTo(x + w, h - 1.5)
        p.setPen(QPen(QColor("#2D3038"), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawPath(border_path)

        p.setFont(self._font)
        for i, text in enumerate(self._labels):
            r = self._segment_rect(i)
            text_rect = QRectF(r.x(), r.y(), r.width(), self.height() - 3.0)
            if i == self._current:
                p.setPen(QColor("#FFFFFF"))
            elif i == self._hovered:
                p.setPen(QColor("#E6E8EC"))
            else:
                p.setPen(QColor("#8E94A0"))
            p.drawText(text_rect, Qt.AlignCenter, text)

        p.end()


def make_circle_avatar(path: str, letter: str, size: int = 44) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)

    clip = QPainterPath()
    clip.addEllipse(0, 0, size, size)
    p.setClipPath(clip)

    loaded = False
    if path and os.path.isfile(path):
        src = QPixmap(path)
        if not src.isNull():
            p.drawPixmap(0, 0, size, size, src.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
            loaded = True

    if not loaded:
        p.fillRect(0, 0, size, size, QColor("#5865F2"))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(QFont("Segoe UI", int(size * 0.38), QFont.Bold))
        p.drawText(0, 0, size, size, Qt.AlignCenter, (letter or "C")[:1].upper())

    p.end()
    return pm


class FnWorker(QObject):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args):
        super().__init__()
        self._fn = fn
        self._args = args

    def run(self):
        try:
            res = self._fn(*self._args)
            self.finished.emit(res)
        except Exception as ex:
            self.failed.emit(str(ex))
