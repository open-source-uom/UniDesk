"""@file announcements_page.py
@brief Announcements page showing the current announcement."""

import math

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import (
    QAbstractTextDocumentLayout,
    QPainter,
    QPalette,
    QTextDocument,
    QTextOption,
)
from PyQt6.QtWidgets import QLabel, QScrollArea, QSizePolicy

from ..helpers import ann_fetcher
from ..helpers.text_data import load
from ..styles.loader import load_qss
from .widgets import card, qlabel, scroll_page

UI = load("ui_strings")


class _WrappedLabel(QLabel):
    """@brief Label that wraps inside unbroken words and reports its full height."""

    def __init__(self, text, role):
        """@brief Creates the label with the shared role stylesheet.
        @param text Text shown by the label.
        @param role Style role, for example "card-title" or "body".
        """
        super().__init__(text)
        self.setProperty("role", role)
        self.setStyleSheet(load_qss("widgets/labels.qss"))
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setMinimumWidth(0)
        self.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.ensurePolished()

    def _document(self, width):
        """@brief Lays the text out at the given width.
        @param width Available width in pixels.
        @return The configured QTextDocument.
        """
        document = QTextDocument()
        document.setDocumentMargin(0)
        document.setDefaultFont(self.font())
        document.setPlainText(self.text())
        option = document.defaultTextOption()
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        document.setDefaultTextOption(option)
        document.setTextWidth(max(width, 1))
        return document

    def heightForWidth(self, width):  # pylint: disable=invalid-name
        """@brief Returns the height needed to show the whole text at width.
        @param width Available width in pixels.
        @return The wrapped height in pixels.
        """
        if width <= 0:
            return self.fontMetrics().height()
        return math.ceil(self._document(width).size().height())

    def hasHeightForWidth(self):  # pylint: disable=invalid-name
        """@brief Tells layouts to use heightForWidth for this label.
        @return Always True.
        """
        return True

    def sizeHint(self):  # pylint: disable=invalid-name
        """@brief Returns a width-aware size hint.
        @return The current width and the wrapped height.
        """
        width = self.width()
        if width <= 0:
            width = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self):  # pylint: disable=invalid-name
        """@brief Returns the smallest useful size for the label.
        @return Zero width and one line of height.
        """
        return QSize(0, self.fontMetrics().height())

    def paintEvent(self, _event):  # pylint: disable=invalid-name
        """@brief Draws the wrapped text with the role colour.
        @param _event The paint event.
        """
        painter = QPainter(self)
        context = QAbstractTextDocumentLayout.PaintContext()
        palette = self.palette()
        palette.setColor(
            QPalette.ColorRole.Text,
            palette.color(self.foregroundRole()),
        )
        context.palette = palette
        document = self._document(self.width())
        document.documentLayout().draw(painter, context)
        painter.end()


def _render(layout, item):
    """@brief Fills the page content above the trailing stretch.
    @param layout The page content layout.
    @param item The announcement to show, or None for the empty line.
    """
    while layout.count() > 1:
        child = layout.takeAt(0)
        widget = child.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()

    if item is None:
        layout.insertWidget(
            layout.count() - 1,
            qlabel(UI["announcements_empty"], role="muted"),
        )
        return

    frame, fl = card(spacing=4)
    fl.addWidget(_WrappedLabel(item["title"], "card-title"))
    fl.addWidget(qlabel(item["published_at"][:10], role="muted"))
    fl.addWidget(_WrappedLabel(item["body"], "body"))
    layout.insertWidget(layout.count() - 1, frame)


def build_announcements_page(on_back):
    """@brief Creates the announcements page with the current announcement.
    @param on_back Callback run when Back is clicked.
    @return The page widget, with a set_announcement(item) method for in-place updates.
    """
    widget, cl = scroll_page(on_back, UI["announcements_page_title"])
    scroll = widget.findChild(QScrollArea)
    if scroll is not None:
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
    cl.addStretch()

    shown = {"item": ann_fetcher.current_announcement()}
    _render(cl, shown["item"])

    def set_announcement(item):
        if item == shown["item"]:
            return False
        _render(cl, item)
        shown["item"] = item
        return True

    widget.set_announcement = set_announcement
    return widget
