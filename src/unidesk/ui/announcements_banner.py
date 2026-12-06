"""@file announcements_banner.py
@brief Banner carousel with the newest announcements on the main page."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFontMetrics, QTextLayout, QTextOption
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from ..styles.loader import load_qss
from .widgets import qlabel

_MAX_LINES = 2
_ARROW_PREV = "\u2039"
_ARROW_NEXT = "\u203a"


def _elide_two_lines(text, font, width):
    """@brief Fits a body into at most two lines, eliding the second.
    @param text The body text.
    @param font The font used to measure the text.
    @param width Available width in pixels.
    @return The text with one newline at most, or the original text when it fits.
    """
    text = " ".join(text.split())
    if width <= 0 or not text:
        return text

    layout = QTextLayout(text, font)
    option = layout.textOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    layout.setTextOption(option)
    layout.beginLayout()
    lines = []
    while len(lines) <= _MAX_LINES:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        lines.append(line)
    layout.endLayout()

    if len(lines) <= _MAX_LINES:
        return text

    start = lines[1].textStart()
    first = text[:start].rstrip()
    second = QFontMetrics(font).elidedText(
        text[start:], Qt.TextElideMode.ElideRight, width
    )
    return f"{first}\n{second}"


class _ArrowButton(QPushButton):
    """@brief Arrow button that swallows its press so the banner does not open."""

    def mousePressEvent(self, event):  # pylint: disable=invalid-name
        """@brief Handles the press locally instead of letting it reach the frame.
        @param event The mouse press event.
        """
        super().mousePressEvent(event)
        event.accept()


class AnnouncementsBanner(QFrame):
    """@brief Card banner that pages through the newest announcements."""

    opened = pyqtSignal()

    def __init__(self):
        """@brief Builds the banner with its text, counter and arrows."""
        super().__init__()
        self._items = []
        self._index = 0

        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setProperty("layout", "card")
        self.setStyleSheet(load_qss("widgets/layout.qss"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 10)
        outer.setSpacing(8)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(4)
        self._title = qlabel("", role="card-title")
        self._body = qlabel("", role="body")
        for label in (self._title, self._body):
            label.setWordWrap(False)
            label.setMinimumWidth(0)
            label.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
            )
        text_layout.addWidget(self._title)
        text_layout.addWidget(self._body)
        outer.addLayout(text_layout, stretch=1)

        self._counter = qlabel("", role="muted")
        self._counter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self._counter, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._prev = self._build_arrow(_ARROW_PREV, -1)
        self._next = self._build_arrow(_ARROW_NEXT, 1)
        outer.addWidget(self._prev, alignment=Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(self._next, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._title.ensurePolished()
        self._body.ensurePolished()
        margins = outer.contentsMargins()
        self.setFixedHeight(
            margins.top()
            + self._title.fontMetrics().height()
            + text_layout.spacing()
            + (self._body.fontMetrics().lineSpacing() * _MAX_LINES)
            + margins.bottom()
        )

        self.set_announcements([])

    def _build_arrow(self, label, delta):
        """@brief Creates one arrow button wired to _step.
        @param label Glyph shown on the button.
        @param delta Direction passed to _step.
        @return The configured arrow button.
        """
        button = _ArrowButton(label)
        button.setFixedSize(34, 26)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setProperty("button", "nav")
        button.setStyleSheet(load_qss("widgets/controls.qss"))
        button.clicked.connect(lambda: self._step(delta))
        return button

    def set_announcements(self, items):
        """@brief Replaces the carousel content and resets it to the newest item.
        @param items Normalised announcements, newest first.
        """
        self._items = list(items)
        self._index = 0
        controls = len(self._items) > 1
        self._prev.setVisible(controls)
        self._next.setVisible(controls)
        self._counter.setVisible(controls)
        self.setVisible(bool(self._items))
        self.layout().activate()
        self._update_text()

    def current(self):
        """@brief Returns the announcement currently shown by the banner.
        @return The current item, or None when the banner is empty.
        """
        if not self._items:
            return None
        return self._items[self._index]

    def _step(self, delta):
        """@brief Moves the carousel by delta, wrapping at both ends.
        @param delta +1 for the next item, -1 for the previous one.
        """
        if len(self._items) < 2:
            return
        self._index = (self._index + delta) % len(self._items)
        self._update_text()

    def _update_text(self):
        """@brief Re-elides the title and body and refreshes the counter."""
        item = self.current()
        if item is None:
            self._title.setText("")
            self._body.setText("")
            self._counter.setText("")
            return

        width = self._body.width()
        title = item["title"]
        body = item["body"]
        if width > 0:
            title = self._title.fontMetrics().elidedText(
                title, Qt.TextElideMode.ElideRight, width
            )
            body = _elide_two_lines(body, self._body.font(), width)
        self._title.setText(title)
        self._body.setText(body)
        self._counter.setText(f"{self._index + 1} / {len(self._items)}")

    def resizeEvent(self, event):  # pylint: disable=invalid-name
        """@brief Re-elides the text whenever the banner changes width.
        @param event The resize event.
        """
        super().resizeEvent(event)
        self.layout().activate()
        self._update_text()

    def mousePressEvent(self, event):  # pylint: disable=invalid-name
        """@brief Opens the announcements page when the banner is clicked.
        @param event The mouse press event.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self.opened.emit()
            event.accept()
            return
        super().mousePressEvent(event)
