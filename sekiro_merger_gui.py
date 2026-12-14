#!/usr/bin/env python3
"""
Sekiro: Shadows Die Twice - Save Profile Merger (GUI)
=====================================================
Giao diện đồ họa (PySide6) cho sekiro_save_merger.

- Kéo thả file S0000.sl2 (hoặc thư mục Steam ID) vào ô bên trái mỗi panel,
  hoặc nhấn vào ô đó để chọn file.
- Kéo một slot nhân vật thả vào slot khác (cùng file hoặc file bên kia)
  để sao chép nhân vật.
- Thay đổi chỉ được ghi ra ổ đĩa khi nhấn "LƯU FILE" (tự tạo .backup trước).

Toàn bộ logic đọc/ghi file nằm ở sekiro_save_merger.py (core).
"""

import math
import os
import random
import shutil
import sys

from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QDrag, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient,
                           QRegion)
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

import sekiro_save_merger as core

APP_NAME = "Sekiro Save Merger"
APP_VERSION = "1.0.1"
MIME_SLOT = "application/x-sekiro-slot"
KANJI_NUM = "一二三四五六七八九十"

# Palette
C_TEXT = QColor(238, 232, 220)
C_LABEL = QColor(165, 157, 145)
C_MUTED = QColor(105, 99, 92)
C_RED = QColor(196, 48, 42)
C_ORANGE = QColor(232, 145, 45)
C_GREEN = QColor(150, 196, 128)


# ═══════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════

def resource_path(rel: str) -> str:
    """Resolve bundled resource path (works for source run and PyInstaller exe)."""
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def default_save_dir() -> str:
    d = os.path.join(os.environ.get('APPDATA', ''), 'Sekiro')
    return d if os.path.isdir(d) else os.path.expanduser('~')


def same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def make_backup(path: str) -> str:
    """Copy file to path.backup (or .backupN if it already exists)."""
    backup = path + ".backup"
    n = 1
    while os.path.exists(backup):
        backup = f"{path}.backup{n}"
        n += 1
    shutil.copy2(path, backup)
    return backup


def mime_local_path(mime: QMimeData):
    """Return the first local .sl2 file / directory path in a drag, else None."""
    if not mime.hasUrls():
        return None
    for url in mime.urls():
        p = url.toLocalFile()
        if p and (os.path.isdir(p) or p.lower().endswith('.sl2')):
            return p
    return None


def font(families, size, bold=False, italic=False) -> QFont:
    f = QFont()
    f.setFamilies(families)
    f.setPointSizeF(size)
    f.setBold(bold)
    f.setItalic(italic)
    return f


F_UI = ["Segoe UI", "Arial"]
F_SERIF = ["Georgia", "Times New Roman", "serif"]
F_KANJI = ["Yu Mincho", "MS Mincho", "SimSun", "serif"]


def brush_path(r: QRectF, rng: random.Random) -> QPainterPath:
    """Irregular 'ink brush stroke' shape, like the in-game load menu bars."""
    path = QPainterPath()
    l, t, rt, b = r.left(), r.top(), r.right(), r.bottom()
    steps = 28
    pts = []
    for i in range(steps + 1):                       # top edge →
        pts.append(QPointF(l + (rt - l) * i / steps, t + rng.uniform(0, 3.5)))
    for j in range(1, 7):                            # ragged right end ↓
        pts.append(QPointF(rt - rng.uniform(0, 14), t + (b - t) * j / 7))
    for i in range(steps + 1):                       # bottom edge ←
        pts.append(QPointF(rt - (rt - l) * i / steps, b - rng.uniform(0, 3.5)))
    for j in range(1, 7):                            # ragged left end ↑
        pts.append(QPointF(l + rng.uniform(0, 16), b - (b - t) * j / 7))
    path.moveTo(pts[0])
    for p in pts[1:]:
        path.lineTo(p)
    path.closeSubpath()
    return path


# ═══════════════════════════════════════════════════════════════
# Background with drifting embers
# ═══════════════════════════════════════════════════════════════

class Backdrop(QWidget):
    """Central widget: Sekiro artwork + dark overlay + animated embers."""

    def __init__(self):
        super().__init__()
        self._src = QPixmap(resource_path(os.path.join('assets', 'background.jpg')))
        self._scaled = None
        self._embers = []
        self._rng = random.Random()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)

    def resizeEvent(self, e):
        self._scaled = None
        super().resizeEvent(e)

    def _spawn(self):
        w, h = self.width(), self.height()
        rng = self._rng
        # Biased toward the right side (where the character / fire is)
        x = w * (1 - rng.random() ** 1.8)
        self._embers.append({
            'x': x, 'y': h + 4,
            'vx': rng.uniform(-0.6, 0.15), 'vy': -rng.uniform(0.5, 1.6),
            'life': 0, 'max': rng.uniform(140, 300),
            'size': rng.uniform(1.0, 2.8), 'phase': rng.uniform(0, 6.28),
        })

    @staticmethod
    def _ember_rect(e):
        s = e['size'] * 5 + 2
        return QRectF(e['x'] - s, e['y'] - s, 2 * s, 2 * s).toAlignedRect()

    def _tick(self):
        if not self.isVisible():
            return
        if len(self._embers) < 50 and self._rng.random() < 0.55:
            self._spawn()
        region = QRegion()
        alive = []
        for e in self._embers:
            region += self._ember_rect(e)
            e['life'] += 1
            e['x'] += e['vx'] + 0.35 * math.sin(e['life'] / 22 + e['phase'])
            e['y'] += e['vy']
            if e['life'] < e['max'] and e['y'] > -10:
                alive.append(e)
                region += self._ember_rect(e)
        self._embers = alive
        if not region.isEmpty():
            self.update(region)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor(7, 7, 9))

        if not self._src.isNull():
            dpr = self.devicePixelRatioF()
            if self._scaled is None:
                self._scaled = self._src.scaled(int(w * dpr), int(h * dpr),
                                                Qt.KeepAspectRatioByExpanding,
                                                Qt.SmoothTransformation)
                self._scaled.setDevicePixelRatio(dpr)
            sw = self._scaled.width() / dpr
            sh = self._scaled.height() / dpr
            p.drawPixmap(QPointF(w - sw, (h - sh) / 2), self._scaled)

        # Darken left side more (art is on the right) + vignette
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0.0, QColor(0, 0, 0, 175))
        g.setColorAt(0.55, QColor(0, 0, 0, 105))
        g.setColorAt(1.0, QColor(0, 0, 0, 55))
        p.fillRect(self.rect(), g)
        g2 = QLinearGradient(0, 0, 0, h)
        g2.setColorAt(0.0, QColor(0, 0, 0, 0))
        g2.setColorAt(0.75, QColor(0, 0, 0, 40))
        g2.setColorAt(1.0, QColor(20, 4, 2, 150))
        p.fillRect(self.rect(), g2)

        # Embers
        p.setPen(Qt.NoPen)
        for e in self._embers:
            a = math.sin(math.pi * e['life'] / e['max'])
            if a <= 0:
                continue
            r = e['size'] * 5
            rg = QRadialGradient(QPointF(e['x'], e['y']), r)
            rg.setColorAt(0.0, QColor(255, 196, 110, int(235 * a)))
            rg.setColorAt(0.25, QColor(245, 120, 40, int(150 * a)))
            rg.setColorAt(1.0, QColor(200, 50, 10, 0))
            p.setBrush(rg)
            p.drawEllipse(QPointF(e['x'], e['y']), r, r)


# ═══════════════════════════════════════════════════════════════
# File drop zone
# ═══════════════════════════════════════════════════════════════

class DropZone(QWidget):
    fileChosen = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setFixedSize(124, 124)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Kéo thả file S0000.sl2 (hoặc thư mục Steam ID) vào đây,\nhoặc nhấn để chọn file")
        self._hover = False
        self._drag = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            path, _ = QFileDialog.getOpenFileName(
                self, "Chọn file save Sekiro", default_save_dir(),
                "Sekiro save (*.sl2);;Tất cả file (*)")
            if path:
                self.fileChosen.emit(path)

    def dragEnterEvent(self, e):
        if mime_local_path(e.mimeData()):
            self._drag = True
            self.update()
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self._drag = False
        self.update()

    def dropEvent(self, e):
        self._drag = False
        self.update()
        p = mime_local_path(e.mimeData())
        if p:
            e.acceptProposedAction()
            QTimer.singleShot(0, lambda: self.fileChosen.emit(p))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        active = self._hover or self._drag
        p.setBrush(QColor(232, 145, 45, 40) if self._drag else QColor(0, 0, 0, 140))
        pen = QPen(C_ORANGE if active else QColor(110, 96, 82), 1.6, Qt.DashLine)
        p.setPen(pen)
        p.drawRoundedRect(r, 8, 8)

        # Arrow icon
        cx, cy = r.center().x(), r.top() + 40
        col = C_ORANGE if active else QColor(170, 158, 142)
        p.setPen(QPen(col, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(cx, cy - 16), QPointF(cx, cy + 8))
        p.drawLine(QPointF(cx - 9, cy - 1), QPointF(cx, cy + 8))
        p.drawLine(QPointF(cx + 9, cy - 1), QPointF(cx, cy + 8))
        p.drawLine(QPointF(cx - 16, cy + 16), QPointF(cx + 16, cy + 16))

        p.setFont(font(F_SERIF, 11, bold=True))
        p.setPen(C_TEXT if active else QColor(205, 196, 182))
        p.drawText(QRectF(r.left(), cy + 22, r.width(), 20), Qt.AlignCenter, ".SL2")
        p.setFont(font(F_UI, 8))
        p.setPen(C_LABEL)
        p.drawText(QRectF(r.left(), cy + 42, r.width(), 32), Qt.AlignCenter,
                   "Kéo thả hoặc\nnhấn để chọn")


# ═══════════════════════════════════════════════════════════════
# Slot card (brush-stroke bar like the in-game Load Game menu)
# ═══════════════════════════════════════════════════════════════

class SlotCard(QWidget):
    def __init__(self, panel, slot: int):
        super().__init__()
        self.panel = panel
        self.slot = slot
        self.info = None
        self.modified = False
        self._hover = False
        self._drop_hl = False
        self._press = None
        self._cache = None
        self._cache_key = None
        self.setAcceptDrops(True)
        self.setFixedHeight(86)
        self.setMinimumWidth(420)

    @property
    def active(self) -> bool:
        return bool(self.info and self.info.get('active'))

    def set_info(self, info, modified: bool):
        self.info = info
        self.modified = modified
        if self.active:
            self.setCursor(Qt.OpenHandCursor)
            tip = "Kéo slot này thả vào slot khác để sao chép nhân vật"
            if not info.get('summary_ok', True):
                tip += (f"\n\n⚠ Menu Load Game trong game sẽ hiện Play Time {info.get('menu_playtime')}"
                        f"\n   nhưng dữ liệu nhân vật là {info.get('playtime')}."
                        "\n   (Bản ghi tóm tắt bị lệch — merge lại slot này hoặc vào game lưu lại.)")
            self.setToolTip(tip)
        else:
            self.unsetCursor()
            self.setToolTip("Slot trống — có thể thả nhân vật vào đây" if info else "")
        self.update()

    # ── hover ──
    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    # ── drag source ──
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = e.position().toPoint()

    def mouseReleaseEvent(self, e):
        self._press = None

    def mouseMoveEvent(self, e):
        if self._press is None or not self.active:
            return
        if (e.position().toPoint() - self._press).manhattanLength() < QApplication.startDragDistance():
            return
        hot = self._press
        self._press = None
        mime = QMimeData()
        mime.setData(MIME_SLOT, f"{self.panel.pid}:{self.slot}".encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        pm = self.grab()
        ghost = QPixmap(pm.size())
        ghost.setDevicePixelRatio(pm.devicePixelRatio())
        ghost.fill(Qt.transparent)
        gp = QPainter(ghost)
        gp.setOpacity(0.75)
        gp.drawPixmap(0, 0, pm)
        gp.end()
        drag.setPixmap(ghost)
        drag.setHotSpot(hot)
        drag.exec(Qt.CopyAction)

    # ── drop target ──
    @staticmethod
    def _parse(mime: QMimeData):
        if not mime.hasFormat(MIME_SLOT):
            return None
        try:
            pid, slot = bytes(mime.data(MIME_SLOT)).decode().split(':')
            return int(pid), int(slot)
        except ValueError:
            return None

    def _can_accept(self, mime) -> bool:
        src = self._parse(mime)
        return (src is not None and self.panel.save is not None
                and src != (self.panel.pid, self.slot))

    def dragEnterEvent(self, e):
        if self._can_accept(e.mimeData()):
            self._drop_hl = True
            self.update()
            e.acceptProposedAction()
        else:
            e.ignore()   # let file drops propagate to the panel

    def dragMoveEvent(self, e):
        if self._can_accept(e.mimeData()):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self._drop_hl = False
        self.update()

    def dropEvent(self, e):
        self._drop_hl = False
        self.update()
        src = self._parse(e.mimeData())
        if src and self._can_accept(e.mimeData()):
            e.acceptProposedAction()
            # Defer: never open modal dialogs inside the OLE drop handler
            QTimer.singleShot(0, lambda: self.panel.slot_dropped.emit(src[0], src[1], self.slot))

    # ── painting ──
    def _info_key(self):
        i = self.info
        if not i:
            return None
        return (i.get('active'), i.get('visible'), i.get('playtime'), i.get('vitality'),
                i.get('attack_power'), i.get('last_saved'), i.get('menu_playtime'))

    def paintEvent(self, _):
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr, self._hover, self._drop_hl,
               self.modified, self._info_key())
        if key != self._cache_key or self._cache is None:
            self._cache = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            self._cache.setDevicePixelRatio(dpr)
            self._cache.fill(Qt.transparent)
            cp = QPainter(self._cache)
            self._render(cp)
            cp.end()
            self._cache_key = key
        p = QPainter(self)
        p.drawPixmap(0, 0, self._cache)

    def _render(self, p: QPainter):
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        r = QRectF(0, 0, self.width(), self.height()).adjusted(3, 4, -6, -4)
        rng = random.Random(self.slot * 7919 + self.panel.pid * 104729)
        path = brush_path(r, rng)
        active, hl = self.active, self._drop_hl

        g = QLinearGradient(r.topLeft(), r.topRight())
        if hl:
            g.setColorAt(0.0, QColor(248, 176, 64, 250))
            g.setColorAt(0.55, QColor(224, 122, 30, 245))
            g.setColorAt(1.0, QColor(120, 48, 10, 215))
        elif active:
            b = 44 if self._hover else 32
            g.setColorAt(0.0, QColor(b + 10, b + 6, b + 6, 245))
            g.setColorAt(0.5, QColor(b, b - 2, b - 1, 240))
            g.setColorAt(1.0, QColor(16, 14, 15, 220))
        else:
            g.setColorAt(0.0, QColor(26, 24, 25, 185 if self._hover else 160))
            g.setColorAt(1.0, QColor(12, 11, 12, 110))
        p.fillPath(path, g)

        # Brush bristle streaks
        for _ in range(8):
            y = r.top() + rng.uniform(6, r.height() - 6)
            x1 = r.left() + rng.uniform(0, 60)
            x2 = r.right() - rng.uniform(10, 90)
            a = rng.randint(22, 48) if hl else rng.randint(7, 20)
            col = QColor(255, 232, 190, a) if hl else QColor(255, 255, 255, a)
            p.setPen(QPen(col, rng.uniform(0.6, 1.8)))
            p.drawLine(QPointF(x1, y), QPointF(x2, y))

        if self.modified and not hl:
            p.setPen(QPen(QColor(232, 145, 45, 210), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

        dark = QColor(34, 18, 6)
        txt = dark if hl else C_TEXT
        lab = QColor(80, 42, 12) if hl else C_LABEL

        # Kanji slot badge
        badge = QRectF(r.left() + 12, r.top() + 4, 48, r.height() * 0.62)
        p.setFont(font(F_KANJI, 22, bold=True))
        if hl:
            p.setPen(QColor(90, 22, 8))
        else:
            p.setPen(C_RED if active else QColor(92, 44, 40))
        p.drawText(badge, Qt.AlignCenter, KANJI_NUM[self.slot - 1])
        p.setFont(font(F_UI, 7.5, bold=True))
        p.setPen(lab if active or hl else C_MUTED)
        p.drawText(QRectF(badge.left() - 6, badge.bottom() - 2, badge.width() + 12, 16),
                   Qt.AlignCenter, f"SLOT {self.slot}")

        x0 = r.left() + 76
        content_w = r.right() - 22 - x0

        if not self.info:
            return
        if not active:
            p.setFont(font(F_SERIF, 11, italic=True))
            p.setPen(dark if hl else C_MUTED)
            p.drawText(QRectF(x0, r.top(), content_w, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                       "Thả nhân vật vào đây" if hl else "— Slot trống —")
            return

        y1 = r.top() + r.height() * 0.30
        y2 = r.top() + r.height() * 0.72
        col2 = x0 + content_w * 0.57

        # Divider line (like in-game)
        p.setPen(QPen(QColor(0, 0, 0, 70) if hl else QColor(255, 255, 255, 38), 1))
        p.drawLine(QPointF(x0 - 4, (y1 + y2) / 2), QPointF(r.right() - 34, (y1 + y2) / 2))
        p.drawLine(QPointF(col2 - 10, y1 - 9), QPointF(col2 - 10, y1 + 9))
        p.drawLine(QPointF(col2 - 10, y2 - 9), QPointF(col2 - 10, y2 + 9))

        def label(x, y, s):
            p.setFont(font(F_UI, 9))
            p.setPen(lab)
            p.drawText(QRectF(x, y - 12, 200, 24), Qt.AlignVCenter | Qt.AlignLeft, s)

        def value(x, y, s, w=220, align=Qt.AlignLeft, color=None):
            p.setFont(font(F_SERIF, 11))
            p.setPen(color or txt)
            p.drawText(QRectF(x, y - 12, w, 24), Qt.AlignVCenter | align, s)

        info = self.info
        mismatch = not info.get('summary_ok', True)
        label(x0, y1, "Last Saved")
        value(x0 + 84, y1, info.get('last_saved', '?'))
        label(x0, y2, "Play Time")
        value(x0 + 84, y2, info.get('playtime', '?'),
              color=(QColor(110, 20, 10) if hl else C_ORANGE) if mismatch else None)
        if mismatch:
            p.setFont(font(F_UI, 8, bold=True))
            p.setPen(QColor(110, 20, 10) if hl else C_ORANGE)
            p.drawText(QRectF(x0 + 84 + 62, y2 - 12, col2 - 12 - (x0 + 146), 24),
                       Qt.AlignVCenter | Qt.AlignLeft,
                       f"⚠ {info.get('menu_playtime', '?')}")

        # Status
        if info.get('visible'):
            status, scol = "● Hiện trong game", (QColor(40, 70, 20) if hl else C_GREEN)
        else:
            status, scol = "● Đang ẩn", (QColor(110, 20, 10) if hl else QColor(225, 92, 80))
        p.setFont(font(F_UI, 9, bold=True))
        p.setPen(scol)
        p.drawText(QRectF(col2, y1 - 12, 200, 24), Qt.AlignVCenter | Qt.AlignLeft, status)
        if self.modified:
            p.setPen(dark if hl else C_ORANGE)
            p.drawText(QRectF(col2, y1 - 12, r.right() - 30 - col2, 24),
                       Qt.AlignVCenter | Qt.AlignRight, "★ chưa lưu")

        label(col2, y2, "Vitality")
        value(col2 + 50, y2, str(info.get('vitality', '?')), w=26, align=Qt.AlignRight)
        label(col2 + 90, y2, "Attack")
        value(col2 + 134, y2, str(info.get('attack_power', '?')), w=26, align=Qt.AlignRight)


# ═══════════════════════════════════════════════════════════════
# Save panel (one per file)
# ═══════════════════════════════════════════════════════════════

class SavePanel(QFrame):
    slot_dropped = Signal(int, int, int)   # src_pid, src_slot, dst_slot

    def __init__(self, pid: int, title: str, main):
        super().__init__()
        self.pid = pid
        self.title = title
        self.main = main
        self.save = None
        self.dirty = False
        self.modified = set()
        self.setObjectName("panel")
        self.setAcceptDrops(True)

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 12, 14)
        v.setSpacing(10)

        head = QHBoxLayout()
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("panelTitle")
        head.addWidget(self.title_lbl)
        head.addStretch(1)
        self.summary_lbl = QLabel("")
        self.summary_lbl.setObjectName("summary")
        head.addWidget(self.summary_lbl)
        v.addLayout(head)

        top = QHBoxLayout()
        top.setSpacing(14)
        self.drop = DropZone()
        self.drop.fileChosen.connect(self.load_file)
        top.addWidget(self.drop)

        form = QVBoxLayout()
        form.setSpacing(4)
        form.addWidget(self._caption("ĐƯỜNG DẪN FILE"))
        prow = QHBoxLayout()
        prow.setSpacing(6)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Chưa chọn file — kéo thả S0000.sl2 vào ô bên trái")
        self.path_edit.setToolTip("Có thể sửa đường dẫn rồi nhấn Enter để tải")
        self.path_edit.returnPressed.connect(lambda: self.load_file(self.path_edit.text()))
        prow.addWidget(self.path_edit, 1)
        self.reload_btn = QPushButton("⟳")
        self.reload_btn.setObjectName("iconBtn")
        self.reload_btn.setFixedWidth(38)
        self.reload_btn.setToolTip("Tải lại file từ ổ đĩa (bỏ các thay đổi chưa lưu)")
        self.reload_btn.clicked.connect(self.reload)
        prow.addWidget(self.reload_btn)
        form.addLayout(prow)
        form.addSpacing(6)
        form.addWidget(self._caption("STEAM64 ID"))
        self.steam_edit = QLineEdit()
        self.steam_edit.setReadOnly(True)
        self.steam_edit.setPlaceholderText("—")
        self.steam_edit.setToolTip("Steam64 ID của file này. Nhân vật chép vào sẽ được tự đổi sang ID này.")
        form.addWidget(self.steam_edit)
        form.addStretch(1)
        top.addLayout(form, 1)
        v.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        container = QWidget()
        container.setObjectName("slotContainer")
        cl = QVBoxLayout(container)
        cl.setContentsMargins(0, 2, 6, 2)
        cl.setSpacing(4)
        self.cards = [SlotCard(self, i) for i in range(1, core.MAX_SLOTS + 1)]
        for c in self.cards:
            cl.addWidget(c)
        cl.addStretch(1)
        self.scroll.setWidget(container)
        self.scroll.viewport().setObjectName("slotViewport")
        v.addWidget(self.scroll, 1)

        self.save_btn = QPushButton("LƯU FILE")
        self.save_btn.setObjectName("saveBtn")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self.do_save)
        v.addWidget(self.save_btn)

        self.refresh()

    @staticmethod
    def _caption(text):
        lbl = QLabel(text)
        lbl.setObjectName("caption")
        return lbl

    # ── file drop anywhere on the panel ──
    def dragEnterEvent(self, e):
        if mime_local_path(e.mimeData()):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e):
        p = mime_local_path(e.mimeData())
        if p:
            e.acceptProposedAction()
            QTimer.singleShot(0, lambda: self.load_file(p))

    # ── state ──
    def confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        r = QMessageBox.question(
            self, APP_NAME,
            f"{self.title} có thay đổi chưa lưu.\nBỏ các thay đổi này?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return r == QMessageBox.Yes

    def load_file(self, path: str, force: bool = False):
        path = (path or "").strip().strip('"').strip("'")
        if not path:
            return
        path = os.path.abspath(core.resolve_save_path(path))
        if not force and not self.confirm_discard():
            self.refresh()
            return
        if not os.path.isfile(path):
            QMessageBox.warning(self, APP_NAME, f"Không tìm thấy file:\n{path}")
            self.refresh()
            return
        try:
            sf = core.SekiroSaveFile(path)
        except Exception as ex:
            QMessageBox.critical(self, APP_NAME, f"Không đọc được file save:\n{path}\n\n{ex}")
            self.refresh()
            return

        other = self.main.other_panel(self.pid)
        if other.save is not None and same_path(other.save.filepath, sf.filepath):
            QMessageBox.information(
                self, APP_NAME,
                "File này đang được mở ở cả hai bên.\n"
                "Hãy cẩn thận: lưu bên này sẽ ghi đè thay đổi chưa lưu của bên kia.")

        self.save = sf
        self.dirty = False
        self.modified.clear()
        self.refresh()
        self.main.status(f"Đã tải {self.title}: {sf.filepath}")

    def reload(self):
        if self.save is not None:
            if self.confirm_discard():
                self.load_file(self.save.filepath, force=True)
        elif self.path_edit.text().strip():
            self.load_file(self.path_edit.text())

    def mark_modified(self, slot: int):
        self.dirty = True
        self.modified.add(slot)
        self.refresh()

    def refresh(self):
        dirty_mark = "  ●" if self.dirty else ""
        self.title_lbl.setText(f"{self.title.upper()}{dirty_mark}")
        if self.save is None:
            self.path_edit.setText("")
            self.steam_edit.setText("")
            self.summary_lbl.setText("")
            for c in self.cards:
                c.set_info(None, False)
            self.save_btn.setEnabled(False)
            self.save_btn.setText("LƯU FILE")
            self.reload_btn.setEnabled(False)
            return

        self.path_edit.setText(self.save.filepath)
        self.path_edit.setCursorPosition(len(self.save.filepath))
        self.steam_edit.setText(str(self.save.steam_id))
        n_active = n_visible = n_bad = 0
        for c in self.cards:
            info = self.save.get_slot_info(c.slot)
            n_active += info['active']
            n_visible += info['active'] and info['visible']
            n_bad += info['active'] and not info.get('summary_ok', True)
            c.set_info(info, c.slot in self.modified)
        summary = f"{n_active} slot có dữ liệu  ·  {n_visible} hiện trong game"
        if n_bad:
            summary += f"  ·  <span style='color:#e8912d'>⚠ {n_bad} slot lệch tóm tắt</span>"
        self.summary_lbl.setText(summary)
        self.save_btn.setEnabled(self.dirty)
        self.save_btn.setText("LƯU FILE  ●" if self.dirty else "LƯU FILE")
        self.reload_btn.setEnabled(True)

    def do_save(self):
        if self.save is None or not self.dirty:
            return
        path = self.save.filepath
        try:
            backup = make_backup(path)
            self.save.save(path)
            checks = core.SekiroSaveFile(path).verify_checksums()
        except Exception as ex:
            QMessageBox.critical(self, APP_NAME, f"Lưu file thất bại:\n{ex}")
            return

        bad = [str(c['slot']) for c in checks if not c['valid']]
        self.save = core.SekiroSaveFile(path)
        self.dirty = False
        self.modified.clear()
        self.refresh()

        if bad:
            QMessageBox.warning(
                self, APP_NAME,
                f"Đã lưu nhưng checksum sai ở: {', '.join(bad)}\n"
                f"Bạn có thể khôi phục từ bản sao lưu:\n{backup}")
        else:
            QMessageBox.information(
                self, APP_NAME,
                "✓ Đã lưu thành công, tất cả checksum MD5 hợp lệ.\n\n"
                f"Bản sao lưu: {backup}\n\n"
                "Nhớ TẮT Steam Cloud trước khi vào game để Steam không ghi đè file.")
        self.main.status(f"Đã lưu {self.title} → {path}  (backup: {os.path.basename(backup)})")


# ═══════════════════════════════════════════════════════════════
# Main window
# ═══════════════════════════════════════════════════════════════

STYLE = """
QWidget { color: #ece6da; font-family: 'Segoe UI'; font-size: 10pt; }
QMainWindow, QDialog, QMessageBox { background: #141214; }
#panel {
    background: rgba(10, 9, 11, 182);
    border: 1px solid rgba(232, 145, 45, 55);
    border-radius: 6px;
}
#panelTitle {
    font-family: Georgia, 'Times New Roman'; font-size: 15pt; font-weight: bold;
    color: #f2ead9; letter-spacing: 3px;
}
#summary { color: #a59d91; font-size: 9pt; }
#caption { color: #c9a25f; font-size: 8pt; font-weight: bold; letter-spacing: 1px; }
#headerTitle { font-family: Georgia, 'Times New Roman'; font-size: 20pt; font-weight: bold; color: #f4ecdc; letter-spacing: 4px; }
#headerKanji { font-family: 'Yu Mincho', 'MS Mincho'; font-size: 26pt; font-weight: bold; color: #c4302a; }
#headerHint { color: #b9b1a4; font-size: 9pt; }
QLineEdit {
    background: rgba(0, 0, 0, 165); border: 1px solid #4d443b; border-radius: 3px;
    padding: 6px 8px; selection-background-color: #a8261f;
}
QLineEdit:focus { border-color: #e8912d; }
QLineEdit[readOnly="true"] { color: #e3b964; font-family: Consolas, 'Courier New'; font-size: 11pt; }
QPushButton {
    background: #26211f; border: 1px solid #5a4e44; border-radius: 3px; padding: 7px 14px;
}
QPushButton:hover { border-color: #e8912d; background: #2f2825; }
QPushButton:disabled { color: #5e5851; border-color: #3a3430; }
#iconBtn { font-size: 13pt; padding: 3px; }
#saveBtn {
    font-family: Georgia, 'Times New Roman'; font-size: 11pt; font-weight: bold; letter-spacing: 3px;
    padding: 10px; color: #fff4e6; border: 1px solid #c4453a;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #9c2420, stop:1 #5e1210);
}
#saveBtn:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #c02f28, stop:1 #761714); border-color: #f0a050; }
#saveBtn:disabled { color: #6b645b; border-color: #3a3430; background: rgba(30, 27, 26, 200); }
QScrollArea, #slotViewport, #slotContainer { background: transparent; border: none; }
QScrollBar:vertical { background: rgba(0, 0, 0, 100); width: 10px; margin: 2px; border-radius: 4px; }
QScrollBar::handle:vertical { background: #6e2a22; min-height: 36px; border-radius: 4px; }
QScrollBar::handle:vertical:hover { background: #c4302a; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QStatusBar { background: #0c0b0c; color: #b0a89b; border-top: 1px solid #2c2622; }
QToolTip { background: #1d1a19; color: #ece6da; border: 1px solid #e8912d; padding: 4px; }
QMessageBox QLabel { color: #ece6da; }
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.resize(1240, 860)
        self.setMinimumSize(1080, 700)

        bg = Backdrop()
        self.setCentralWidget(bg)
        root = QVBoxLayout(bg)
        root.setContentsMargins(18, 10, 18, 14)
        root.setSpacing(10)

        # Header
        header = QHBoxLayout()
        kanji = QLabel("隻狼")
        kanji.setObjectName("headerKanji")
        title = QLabel("SEKIRO  SAVE  MERGER")
        title.setObjectName("headerTitle")
        header.addWidget(kanji)
        header.addSpacing(10)
        header.addWidget(title)
        header.addStretch(1)
        hint = QLabel("Kéo một slot thả sang slot khác để sao chép nhân vật  ·  "
                      "Nhấn LƯU FILE để ghi  ·  Nhớ tắt Steam Cloud")
        hint.setObjectName("headerHint")
        header.addWidget(hint)
        root.addLayout(header)

        # Panels
        body = QHBoxLayout()
        body.setSpacing(16)
        self.panels = [SavePanel(0, "Save 1", self), SavePanel(1, "Save 2", self)]
        for p in self.panels:
            p.slot_dropped.connect(lambda s_pid, s_slot, d_slot, dst=p.pid:
                                   self.on_slot_drop(s_pid, s_slot, dst, d_slot))
            body.addWidget(p, 1)
        root.addLayout(body, 1)

        self.status("Sẵn sàng — kéo thả file S0000.sl2 vào ô ở mỗi panel để bắt đầu.")

    def other_panel(self, pid: int) -> SavePanel:
        return self.panels[1 - pid]

    def status(self, msg: str):
        self.statusBar().showMessage(msg)

    def on_slot_drop(self, src_pid: int, src_slot: int, dst_pid: int, dst_slot: int):
        sp, dp = self.panels[src_pid], self.panels[dst_pid]
        if sp.save is None or dp.save is None:
            return
        si = sp.save.get_slot_info(src_slot)
        di = dp.save.get_slot_info(dst_slot)
        if not si['active']:
            return

        msg = (f"Sao chép  Slot {src_slot} ({sp.title})  →  Slot {dst_slot} ({dp.title})?\n\n"
               f"Nhân vật nguồn:\n"
               f"   Play Time {si.get('playtime')}   ·   Vitality {si.get('vitality')}   ·   "
               f"Attack {si.get('attack_power')}\n"
               f"   Last Saved {si.get('last_saved')}\n")
        if di['active']:
            state = "đang hiện" if di['visible'] else "đang ẨN"
            msg += (f"\n⚠ Slot đích ({state}) đang có dữ liệu sẽ bị GHI ĐÈ:\n"
                    f"   Play Time {di.get('playtime')}   ·   Last Saved {di.get('last_saved')}\n")
        if sp.save.steam_id != dp.save.steam_id:
            msg += f"\nSteam64 ID sẽ được đổi sang {dp.save.steam_id}.\n"
        msg += f"\nThay đổi chỉ được ghi ra ổ đĩa khi bạn nhấn LƯU FILE ở {dp.title}."

        if QMessageBox.question(self, APP_NAME, msg, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.Yes) != QMessageBox.Yes:
            return
        try:
            core.merge_slot(sp.save, src_slot, dp.save, dst_slot)
        except Exception as ex:
            QMessageBox.critical(self, APP_NAME, f"Sao chép thất bại:\n{ex}")
            return
        dp.mark_modified(dst_slot)
        self.status(f"Đã chép Slot {src_slot} ({sp.title}) → Slot {dst_slot} ({dp.title}) "
                    f"— nhấn LƯU FILE để ghi ra ổ đĩa.")

    def closeEvent(self, e):
        dirty = [p.title for p in self.panels if p.dirty]
        if dirty:
            r = QMessageBox.question(
                self, APP_NAME,
                f"{', '.join(dirty)} có thay đổi chưa lưu.\nThoát mà không lưu?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                e.ignore()
                return
        e.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyleSheet(STYLE)
    w = MainWindow()
    w.show()
    # Optional: open files passed on the command line / dropped onto the exe
    for i, arg in enumerate(sys.argv[1:3]):
        w.panels[i].load_file(arg)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
