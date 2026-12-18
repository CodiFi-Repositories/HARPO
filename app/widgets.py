"""Small reusable widgets: flow layout, copy buttons, tiles, chips, badges."""
import html
import ipaddress

from PySide6.QtCore import Qt, QRect, QSize, QPoint, QPointF, Signal
from PySide6.QtGui import QFont, QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath, QKeySequence
from PySide6.QtWidgets import (QLayout, QWidget, QLabel, QPushButton, QFrame, QVBoxLayout, QLineEdit,
                               QHBoxLayout, QSizePolicy)

from theme import MONO_FONTS, TYPE_COLORS

MASK = "••••••••"
IP_MASK = "••••••••••"
_copy_handler = None


def set_copy_handler(fn):
    global _copy_handler
    _copy_handler = fn


def copy_value(value, what):
    if _copy_handler:
        _copy_handler(value, what)


def mono_font(size=10):
    f = QFont()
    f.setFamilies(MONO_FONTS)
    f.setPointSizeF(size)
    return f


def repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class FlowLayout(QLayout):
    """Lays children left-to-right and wraps them onto the next line when space runs out."""

    def __init__(self, parent=None, hspacing=6, vspacing=6):
        super().__init__(parent)
        self._items = []
        self._h, self._v = hspacing, vspacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _layout(self, rect, test):
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line = r.x(), r.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x + hint.width() > r.right() + 1 and line > 0:
                x = r.x()
                y += line + self._v
                line = 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._h
            line = max(line, hint.height())
        return y + line - rect.y() + m.bottom()


class ClickFrame(QFrame):
    clicked = Signal()
    rightClicked = Signal(QPoint)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.rect().contains(ev.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(ev)

    def contextMenuEvent(self, ev):
        self.rightClicked.emit(ev.globalPos())


class CopyChip(QPushButton):
    """A value you click to copy. style: ip | hit | plain | pwd | box"""
    OBJ = {"ip": "ChipIp", "hit": "ChipHit", "plain": "ChipPlain", "pwd": "ChipPwd", "box": "ChipBox"}

    def __init__(self, display, value, what, style="ip", mono=False, on_click=None):
        super().__init__(display if value else "—")
        self.setObjectName(self.OBJ[style])
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to copy" if value else "")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        if mono:
            self.setFont(mono_font())
        if not value:
            self.setEnabled(False)
            self.setObjectName("ChipPlain")
        self.clicked.connect(lambda: copy_value(value, what))
        if on_click:
            self.clicked.connect(on_click)


class Tile(QPushButton):
    """Label on top, value below; the whole tile copies the value."""

    def __init__(self, label, display, value, what, mono=False, ssh=False):
        super().__init__()
        self.setObjectName("TileSsh" if ssh else "Tile")
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to copy" if value else "")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 7, 10, 7)
        lay.setSpacing(2)
        lab = QLabel(label.upper())
        lab.setObjectName("TileLabelSsh" if ssh else "TileLabel")
        val = QLabel(display if value else "—")
        val.setWordWrap(True)
        val.setTextInteractionFlags(Qt.NoTextInteraction)
        if mono:
            val.setFont(mono_font(10.5))
        else:
            f = val.font()
            f.setPointSizeF(10.5)
            val.setFont(f)
        for w in (lab, val):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
            lay.addWidget(w)
        self.setMinimumHeight(52)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        if value:
            self.clicked.connect(lambda: copy_value(value, what))
        else:
            self.setEnabled(False)

    def sizeHint(self):
        return self.layout().sizeHint()


def chip(text, hit=False):
    w = QLabel(text)
    w.setObjectName("ModChipHit" if hit else "ModChip")
    return w


def env_badge(env):
    w = QLabel(env.upper())
    w.setObjectName("BadgeLive" if env == "Live" else "BadgeUAT" if env == "UAT" else "BadgeOther")
    w.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return w


def badge(text, obj):
    w = QLabel(text)
    w.setObjectName(obj)
    w.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return w


def monogram(app_type, size=38):
    letters = {"Keycloak": "KC", "ArgoCD": "AR", "Redis": "RD", "ClickHouse": "CH", "PostgreSQL": "PG",
               "MySQL": "MY", "MongoDB": "MG"}.get(app_type, "AP")
    bg, fg = TYPE_COLORS.get(app_type, TYPE_COLORS["Other"])
    w = QLabel(letters)
    w.setAlignment(Qt.AlignCenter)
    w.setFixedSize(size, size)
    w.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:8px; font-weight:700; font-size:13px;")
    return w


def bullets(notes, empty_text=""):
    """Bullet list as a word-wrapping label (long notes wrap onto the next line)."""
    if not notes:
        lab = QLabel(empty_text)
        lab.setObjectName("Muted")
        return lab
    rows = "".join(
        f"<tr><td valign='top' style='padding-right:6px'>•</td><td style='padding-bottom:3px'>{html.escape(n)}</td></tr>"
        for n in notes)
    lab = QLabel(f"<table cellspacing='0' cellpadding='0'>{rows}</table>")
    lab.setTextFormat(Qt.RichText)
    lab.setWordWrap(True)
    lab.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
    return lab


def flow_widget(widgets, hspacing=6, vspacing=6):
    w = QWidget()
    lay = FlowLayout(w, hspacing, vspacing)
    for x in widgets:
        lay.addWidget(x)
    w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    return w


def cell(widget, width):
    """Fixed-width table cell that keeps its content left-aligned."""
    box = QWidget()
    box.setFixedWidth(width)
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(widget)
    lay.addStretch(1)
    return box


def hline_layout(*widgets, spacing=8, margins=(0, 0, 0, 0)):
    lay = QHBoxLayout()
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    for w in widgets:
        if w is None:
            lay.addStretch(1)
        else:
            lay.addWidget(w)
    return lay


def looks_like_ip(value):
    """True for an IP address, optionally with a :port (these are masked on screen)."""
    v = str(value or "").strip()
    if not v:
        return False
    host = v
    if v.count(":") == 1:                       # 10.0.0.1:8123
        host = v.split(":")[0]
    host = host.strip("[]")
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def eye_icon(open_eye=True, color="#1D4ED8", size=18):
    """A small eye (or crossed-out eye) icon, drawn so it looks the same on Windows and Mac."""
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size * 2
    pen = QPen(QColor(color), s * 0.08)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    path = QPainterPath()
    path.moveTo(s * 0.08, s * 0.5)
    path.quadTo(s * 0.5, s * 0.08, s * 0.92, s * 0.5)
    path.quadTo(s * 0.5, s * 0.92, s * 0.08, s * 0.5)
    p.drawPath(path)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(s * 0.5, s * 0.5), s * 0.12, s * 0.12)
    if not open_eye:
        p.drawLine(QPointF(s * 0.15, s * 0.85), QPointF(s * 0.85, s * 0.15))
    p.end()
    return QIcon(pm)


class _PointEdit(QLineEdit):
    """One bullet point. Enter = new point below; Backspace on an empty point = remove it;
    pasting several lines makes several points."""
    enter = Signal()
    remove_me = Signal()
    up = Signal()
    down = Signal()
    paste_lines = Signal(list)

    def keyPressEvent(self, ev):
        k = ev.key()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            self.enter.emit()
            return
        if k == Qt.Key_Backspace and not self.text():
            self.remove_me.emit()
            return
        if k == Qt.Key_Up:
            self.up.emit()
            return
        if k == Qt.Key_Down:
            self.down.emit()
            return
        if ev.matches(QKeySequence.Paste):
            from PySide6.QtWidgets import QApplication
            text = QApplication.clipboard().text()
            if "\n" in text.strip():
                lines = [x.strip(" \t•-*") for x in text.replace("\r", "").split("\n")]
                self.paste_lines.emit([x for x in lines if x.strip()])
                return
        super().keyPressEvent(ev)


class BulletListEditor(QWidget):
    """Edits a list as bullet points: each point is its own line with a • in front.
    Press Enter for a new point, or click "+ Add point"."""

    def __init__(self, items=None, placeholder="", add_text="Add point"):
        super().__init__()
        from PySide6.QtWidgets import QScrollArea
        self.placeholder = placeholder
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        box = QWidget()
        box.setObjectName("BulletInner")
        self.rows_layout = QVBoxLayout(box)
        self.rows_layout.setContentsMargins(8, 6, 8, 6)
        self.rows_layout.setSpacing(2)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(box)
        self.scroll.setObjectName("BulletBox")
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)
        add = QPushButton(f"＋  {add_text}   ↵")
        add.setObjectName("AddPoint")
        add.setCursor(Qt.PointingHandCursor)
        add.setToolTip("Adds a new point (or press Enter at the end of a point)")
        add.clicked.connect(lambda: self.add_row(focus=True))
        outer.addWidget(add, 0, Qt.AlignLeft)
        self.rows = []
        for text in (items or []):
            self.add_row(text)
        if not self.rows:
            self.add_row()
        self._fit()

    ROW_H, MAX_ROWS = 34, 6

    def _fit(self):
        """Grow with the points (up to MAX_ROWS), then scroll."""
        shown = min(max(len(self.rows), 1), self.MAX_ROWS)
        self.scroll.setFixedHeight(shown * self.ROW_H + 16)

    def add_row(self, text="", after=None, focus=False):
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        dot = QLabel("•")
        dot.setObjectName("BulletDot")
        dot.setFixedWidth(14)
        dot.setAlignment(Qt.AlignCenter)
        edit = _PointEdit(text)
        edit.setObjectName("PointEdit")
        edit.setPlaceholderText(self.placeholder)
        rm = QPushButton("×")
        rm.setObjectName("PointRemove")
        rm.setCursor(Qt.PointingHandCursor)
        rm.setToolTip("Remove this point")
        rm.setFixedSize(24, 24)
        lay.addWidget(dot)
        lay.addWidget(edit, 1)
        lay.addWidget(rm)
        idx = self.rows.index(after) + 1 if after in self.rows else len(self.rows)
        entry = (row, edit)
        self.rows.insert(idx, entry)
        self.rows_layout.insertWidget(idx, row)
        edit.enter.connect(lambda: self.add_row(after=entry, focus=True))
        edit.remove_me.connect(lambda: self.remove_row(entry, focus_prev=True))
        edit.up.connect(lambda: self._move_focus(entry, -1))
        edit.down.connect(lambda: self._move_focus(entry, 1))
        rm.clicked.connect(lambda: self.remove_row(entry))
        row.setFixedHeight(self.ROW_H - 2)
        if hasattr(self, "scroll"):
            self._fit()
        edit.paste_lines.connect(lambda lines: self._paste(entry, lines))
        if focus:
            edit.setFocus()
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(row))
        return entry

    def _paste(self, entry, lines):
        """Pasting several lines turns each line into its own point."""
        if not lines:
            return
        row, edit = entry
        edit.insert(lines[0])
        last = entry
        for p in lines[1:]:
            last = self.add_row(p, after=last)
        last[1].setFocus()

    def remove_row(self, entry, focus_prev=False):
        if entry not in self.rows:
            return
        i = self.rows.index(entry)
        if len(self.rows) == 1:                 # always keep one empty point to type in
            entry[1].clear()
            return
        self.rows.remove(entry)
        entry[0].deleteLater()
        self._fit()
        if focus_prev:
            target = self.rows[max(0, i - 1)][1]
            target.setFocus()
            target.setCursorPosition(len(target.text()))

    def _move_focus(self, entry, step):
        i = self.rows.index(entry) + step
        if 0 <= i < len(self.rows):
            self.rows[i][1].setFocus()

    def values(self):
        return [e.text().strip() for _, e in self.rows if e.text().strip()]
