"""@file announcements_page.py
@brief Announcements page showing the current announcement."""

from ..helpers import ann_fetcher
from ..helpers.text_data import load
from .widgets import card, qlabel, scroll_page

UI = load("ui_strings")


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
    fl.addWidget(qlabel(item["title"], role="card-title"))
    fl.addWidget(qlabel(item["published_at"][:10], role="muted"))
    fl.addWidget(qlabel(item["body"], role="body", wrap=True))
    layout.insertWidget(layout.count() - 1, frame)


def build_announcements_page(on_back):
    """@brief Creates the announcements page with the current announcement.
    @param on_back Callback run when Back is clicked.
    @return The page widget, with a set_announcement(item) method for in-place updates.
    """
    widget, cl = scroll_page(on_back, UI["announcements_page_title"])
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
