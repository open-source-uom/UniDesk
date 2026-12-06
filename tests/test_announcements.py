"""Tests for the announcement parser, cache, fetcher, banner and page."""

import copy
import json

import pytest
from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtNetwork import QNetworkReply
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QFrame, QLabel, QScrollArea

from unidesk.helpers import ann_fetcher, text_data
from unidesk.ui.announcements_banner import AnnouncementsBanner
from unidesk.ui.announcements_page import build_announcements_page

KEYS = {"schema_version", "published_at", "title", "body"}
UI = text_data.load("ui_strings")


def _item(title="Title", body="Body", published_at="2026-11-19", schema_version=1):
    return {
        "schema_version": schema_version,
        "published_at": published_at,
        "title": title,
        "body": body,
    }


def _json(data):
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


class FakeReply(QObject):
    finished = pyqtSignal()

    def __init__(self, body=b"", status=200, error=None):
        super().__init__()
        self._body = body
        self._status = status
        self._error = (
            QNetworkReply.NetworkError.NoError if error is None else error
        )
        self.deleted = False

    def readAll(self):
        return self._body

    def error(self):
        return self._error

    def attribute(self, _attribute):
        return self._status

    def deleteLater(self):
        self.deleted = True


class FakeManager(QObject):
    def __init__(self, reply, parent=None):
        super().__init__(parent)
        self.reply = reply
        self.requests = []
        self.timeout = None

    def setTransferTimeout(self, timeout):
        self.timeout = timeout

    def get(self, request):
        self.requests.append(request)
        return self.reply


class FakeNetwork:
    def __init__(self):
        self.reply = FakeReply()
        self.managers = []

    def __call__(self, parent=None):
        manager = FakeManager(self.reply, parent)
        self.managers.append(manager)
        return manager


@pytest.fixture
def net(monkeypatch):
    fake = FakeNetwork()
    monkeypatch.setattr(ann_fetcher, "QNetworkAccessManager", fake)
    return fake


@pytest.fixture
def windows(qapp):
    created = []

    def make():
        from unidesk.ui.main_window import UniOSWelcome

        window = UniOSWelcome()
        created.append(window)
        return window

    yield make
    for window in created:
        window.close()
        window.deleteLater()


@pytest.fixture
def banners(qapp):
    created = []

    def make(items):
        banner = AnnouncementsBanner()
        banner.set_announcements(items)
        created.append(banner)
        return banner

    yield make
    for banner in created:
        banner.close()
        banner.deleteLater()


@pytest.fixture
def pages(qapp):
    created = []

    def make():
        page = build_announcements_page(lambda: None)
        page.resize(580, 500)
        page.show()
        qapp.processEvents()
        created.append(page)
        return page

    yield make
    for page in created:
        page.close()
        page.deleteLater()


def _settle(qapp):
    for _ in range(3):
        qapp.processEvents()


def _page_parts(page):
    scroll = page.findChild(QScrollArea)
    card = next(
        frame
        for frame in page.findChildren(QFrame)
        if frame.property("layout") == "card"
    )
    labels = {label.property("role"): label for label in card.findChildren(QLabel)}
    return scroll, card, labels


def _fetch(net, **reply_args):
    net.reply = FakeReply(**reply_args)
    fetcher = ann_fetcher.AnnouncementFetcher()
    received = []
    fetcher.announcement_ready.connect(received.append)
    fetcher.start()
    net.reply.finished.emit()
    return received


# Seed


def test_seed_has_exactly_four_valid_keys():
    item = ann_fetcher.seed_announcement()
    assert set(item) == KEYS
    assert isinstance(item["schema_version"], int)
    for key in ("published_at", "title", "body"):
        assert isinstance(item[key], str)
        assert item[key].strip()
    assert len(item["body"]) <= ann_fetcher._MAX_BODY_CHARS


# pick_latest


def test_pick_latest_single_object():
    item = _item(title="Only")
    assert ann_fetcher.pick_latest(item) == item


def test_pick_latest_bare_array_uses_newest_date():
    older = _item(title="Older", published_at="2026-01-01")
    newer = _item(title="Newer", published_at="2026-12-31")
    assert ann_fetcher.pick_latest([newer, older])["title"] == "Newer"


def test_pick_latest_wrapped_form_matches_bare_array():
    older = _item(title="Older", published_at="2026-01-01")
    newer = _item(title="Newer", published_at="2026-12-31")
    wrapped = {"announcements": [older, newer]}
    assert ann_fetcher.pick_latest(wrapped)["title"] == "Newer"


@pytest.mark.parametrize(
    "data",
    [[], {"announcements": []}, "text", 42, None, {}],
)
def test_pick_latest_returns_none_for_empty_or_wrong_types(data):
    assert ann_fetcher.pick_latest(data) is None


def test_pick_latest_skips_invalid_newer_item():
    invalid = _item(title="Invalid", body="   ", published_at="2026-12-31")
    valid = _item(title="Valid", published_at="2026-01-01")
    assert ann_fetcher.pick_latest([invalid, valid])["title"] == "Valid"


def test_pick_latest_does_not_mutate_input():
    data = {"announcements": [_item(title="One"), _item(title="Two")]}
    snapshot = copy.deepcopy(data)
    ann_fetcher.pick_latest(data)
    assert data == snapshot


def test_pick_latest_same_day_uses_the_time():
    morning = _item(title="Morning", published_at="2026-11-19T09:00:00Z")
    evening = _item(title="Evening", published_at="2026-11-19T18:00:00Z")
    assert ann_fetcher.pick_latest([evening, morning])["title"] == "Evening"
    assert ann_fetcher.pick_latest([morning, evening])["title"] == "Evening"


def test_pick_latest_compares_date_only_and_full_timestamp():
    date_only = _item(title="Date only", published_at="2026-11-19")
    timestamp = _item(title="Timestamp", published_at="2026-11-19T10:00:00Z")
    assert ann_fetcher.pick_latest([date_only, timestamp])["title"] == "Timestamp"
    earlier = _item(title="Earlier", published_at="2026-11-18T23:00:00Z")
    assert ann_fetcher.pick_latest([date_only, earlier])["title"] == "Date only"


def test_pick_latest_parses_timestamps_with_explicit_offset():
    utc = _item(title="UTC", published_at="2026-11-19T10:00:00Z")
    offset = _item(title="Offset", published_at="2026-11-19T13:00:00+02:00")
    assert ann_fetcher.pick_latest([utc, offset])["title"] == "Offset"


def test_normalise_rejects_unparseable_timestamp():
    assert ann_fetcher._normalise(_item(published_at="2026-11-19T25:00:00Z")) is None


# parse_announcements


def test_parse_announcements_sorts_three_newest_first():
    oldest = _item(title="Oldest", published_at="2026-01-01")
    newest = _item(title="Newest", published_at="2026-12-31")
    middle = _item(title="Middle", published_at="2026-06-15")
    result = ann_fetcher.parse_announcements([middle, oldest, newest])
    assert [item["title"] for item in result] == ["Newest", "Middle", "Oldest"]


def test_parse_announcements_truncates_to_the_three_newest():
    items = [
        _item(title=f"Item {day}", published_at=f"2026-01-{day:02d}")
        for day in range(1, 11)
    ]
    result = ann_fetcher.parse_announcements({"announcements": items})
    assert [item["title"] for item in result] == ["Item 10", "Item 9", "Item 8"]


@pytest.mark.parametrize(
    "data",
    [
        b"not json",
        "text",
        42,
        None,
        {},
        [],
        {"announcements": []},
        {"announcements": "nope"},
    ],
)
def test_parse_announcements_returns_empty_for_garbage(data):
    assert ann_fetcher.parse_announcements(data) == []


def test_parse_announcements_accepts_bytes_and_a_single_object():
    item = _item(title="Single")
    assert ann_fetcher.parse_announcements(_json(item)) == [item]


def test_parse_payload_still_returns_the_newest_single_item():
    older = _item(title="Older", published_at="2026-01-01")
    newer = _item(title="Newer", published_at="2026-12-31")
    assert ann_fetcher.parse_payload(_json([older, newer])) == newer
    assert ann_fetcher.parse_payload("{not json") is None


# _normalise


def test_normalise_rejects_slash_date():
    assert ann_fetcher._normalise(_item(published_at="19/11/2026")) is None


def test_normalise_rejects_newer_schema_version():
    assert ann_fetcher._normalise(_item(schema_version=2)) is None


def test_normalise_preserves_long_body():
    raw = _item(body="a" * 1200)
    item = ann_fetcher._normalise(raw)
    assert item is not raw
    assert item["body"] == "a" * 1200


def test_normalise_rejects_body_over_rejection_bound():
    raw = _item(body="a" * (ann_fetcher._MAX_BODY_CHARS + 1))
    assert ann_fetcher._normalise(raw) is None


# Cache path


def test_cache_path_is_under_the_current_home(isolated_home):
    expected = isolated_home / ".unios" / "unidesk" / "announcements.json"
    assert ann_fetcher.cache_path() == expected


def test_cache_path_resolves_home_on_each_call(isolated_home, tmp_path, monkeypatch):
    first = ann_fetcher.cache_path()
    other_home = tmp_path / "other-home"
    other_home.mkdir()
    monkeypatch.setenv("HOME", str(other_home))
    second = ann_fetcher.cache_path()
    assert first != second
    assert second == other_home / ".unios" / "unidesk" / "announcements.json"


# Cache read/write


def test_cache_roundtrip_writes_the_envelope_with_a_list(isolated_home):
    item = _item(title="Cached", body="Cached body")
    ann_fetcher.save_cached_announcement(item)
    assert ann_fetcher.read_cached_announcement() == [item]
    raw = json.loads(ann_fetcher.cache_path().read_text(encoding="utf-8"))
    assert set(raw) == {"schema_version", "announcements"}
    assert raw["schema_version"] == 1
    assert raw["announcements"] == [item]
    assert set(raw["announcements"][0]) == KEYS


def test_old_single_object_cache_loads_as_one_item(isolated_home):
    item = _item(title="Old cache")
    path = ann_fetcher.cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
    assert ann_fetcher.read_cached_announcement() == [item]


def test_missing_cache_returns_an_empty_list(isolated_home):
    assert ann_fetcher.read_cached_announcement() == []


@pytest.mark.parametrize("text", ["", "{not json", "[]", "null"])
def test_corrupt_cache_returns_an_empty_list(isolated_home, text):
    path = ann_fetcher.cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    assert ann_fetcher.read_cached_announcement() == []


def test_cache_write_failure_is_silent(isolated_home, monkeypatch):
    blocker = isolated_home / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr(
        ann_fetcher, "cache_path", lambda: blocker / "announcements.json"
    )
    ann_fetcher.save_cached_announcement(_item())


# Fetcher


def test_start_issues_exactly_one_request_to_the_constant_url(qapp, net):
    fetcher = ann_fetcher.AnnouncementFetcher()
    fetcher.start()
    fetcher.start()
    assert len(net.managers) == 1
    manager = net.managers[0]
    assert len(manager.requests) == 1
    assert manager.requests[0].url().toString() == ann_fetcher.ANNOUNCEMENTS_URL
    assert manager.timeout == ann_fetcher._TRANSFER_TIMEOUT_MS


def test_200_wrapped_payload_emits_items_newest_first(qapp, net):
    older = _item(title="Older", published_at="2026-01-01")
    newer = _item(title="Newer", published_at="2026-12-31")
    received = _fetch(net, body=_json({"announcements": [older, newer]}))
    assert received == [[newer, older]]
    assert net.reply.deleted is True


@pytest.mark.parametrize(
    "reply_args",
    [
        {"body": b"not found", "status": 404},
        {"status": None, "error": QNetworkReply.NetworkError.TimeoutError},
        {
            "status": None,
            "error": QNetworkReply.NetworkError.ConnectionRefusedError,
        },
        {"body": b"{not json"},
        {"body": b""},
        {
            "body": _json(
                [
                    {"title": "", "body": ""},
                    {"title": "x", "published_at": "bad", "body": "y"},
                ]
            )
        },
    ],
)
def test_fetch_failures_are_silent(qapp, net, reply_args):
    assert _fetch(net, **reply_args) == []
    assert net.reply.deleted is True


# Banner


def test_banner_is_hidden_with_zero_items(banners):
    banner = banners([])
    assert banner.isHidden()
    assert banner.current() is None


def test_banner_with_one_item_shows_no_arrows_or_counter(banners):
    item = _item(title="Only")
    banner = banners([item])
    assert not banner.isHidden()
    assert banner.current() == item
    assert banner._prev.isHidden()
    assert banner._next.isHidden()
    assert banner._counter.isHidden()


def test_banner_wraps_forward_and_backward_with_three_items(banners):
    items = [_item(title=f"Item {n}") for n in range(3)]
    banner = banners(items)
    assert banner.current() == items[0]
    banner._next.click()
    assert banner.current() == items[1]
    banner._next.click()
    assert banner.current() == items[2]
    banner._next.click()
    assert banner.current() == items[0]
    banner._prev.click()
    assert banner.current() == items[2]


def test_banner_counter_text_tracks_the_position(banners):
    items = [_item(title=f"Item {n}") for n in range(3)]
    banner = banners(items)
    assert banner._counter.text() == "1 / 3"
    banner._next.click()
    assert banner._counter.text() == "2 / 3"
    banner._prev.click()
    assert banner._counter.text() == "1 / 3"


def test_banner_set_announcements_resets_to_the_newest(banners):
    items = [_item(title=f"Item {n}") for n in range(3)]
    banner = banners(items)
    banner._next.click()
    banner._next.click()
    assert banner.current() == items[2]
    banner.set_announcements(items)
    assert banner.current() == items[0]
    assert banner._counter.text() == "1 / 3"


def test_banner_arrow_click_does_not_open_the_page(banners, qapp):
    items = [_item(title=f"Item {n}") for n in range(3)]
    banner = banners(items)
    banner.show()
    qapp.processEvents()
    opened = []
    banner.opened.connect(lambda: opened.append(True))
    QTest.mouseClick(banner._next, Qt.MouseButton.LeftButton)
    assert opened == []
    assert banner.current() == items[1]


def test_banner_body_click_opens_the_page_on_the_shown_item(
    windows, monkeypatch, qapp
):
    items = [
        _item(title="First", body="First body", published_at="2026-01-03"),
        _item(title="Second", body="Second body", published_at="2026-01-02"),
        _item(title="Third", body="Third body", published_at="2026-01-01"),
    ]
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", lambda: items)
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: None)
    window = windows()
    window.show()
    qapp.processEvents()
    banner = window._announcements_banner
    banner._next.click()
    assert banner.current()["title"] == "Second"

    opened = []
    banner.opened.connect(lambda: opened.append(True))
    QTest.mouseClick(banner._body, Qt.MouseButton.LeftButton)

    assert opened == [True]
    assert window._stack.currentIndex() == window._page_indices[
        UI["announcements_page_title"]
    ]
    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])
    texts = [label.text() for label in page.findChildren(QLabel)]
    assert "Second" in texts
    assert "Second body" in texts
    assert "First" not in texts


def test_banner_elides_the_body_to_two_lines(banners, qapp):
    banner = banners([_item(body="word " * 200)])
    banner.show()
    qapp.processEvents()
    banner.resize(500, banner.height())
    qapp.processEvents()

    text = banner._body.text()
    assert text.count("\n") == 1
    assert text.endswith("…")


def test_banner_re_elides_the_body_on_resize(banners, qapp):
    banner = banners([_item(body="word " * 200)])
    banner.show()
    qapp.processEvents()
    banner.resize(600, banner.height())
    qapp.processEvents()
    wide = banner._body.text()
    banner.resize(300, banner.height())
    qapp.processEvents()
    narrow = banner._body.text()

    assert narrow != wide
    assert narrow.count("\n") == 1
    assert narrow.endswith("…")


def test_banner_is_the_first_widget_above_the_hero(windows, monkeypatch):
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", list)
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: _item())
    window = windows()

    layout = window._stack.widget(0).layout()
    assert layout.itemAt(0).widget() is window._announcements_banner
    assert layout.itemAt(1).widget().property("layout") == "hero"


# Announcements page


def test_long_unbroken_body_does_not_scroll_horizontally(pages, qapp):
    page = pages()
    page.set_announcement(_item(body="α" * 500))
    _settle(qapp)

    scroll, card, _ = _page_parts(page)
    assert scroll.horizontalScrollBar().maximum() == 0
    assert card.width() <= scroll.viewport().width()


def test_long_unbroken_title_stays_inside_the_card(pages, qapp):
    page = pages()
    page.set_announcement(_item(title="T" * 196))
    _settle(qapp)

    scroll, card, labels = _page_parts(page)
    title = labels["card-title"]
    assert scroll.horizontalScrollBar().maximum() == 0
    assert title.geometry().right() <= card.contentsRect().right()
    assert title.height() >= title.heightForWidth(title.width())


def test_long_body_is_fully_reachable_vertically(pages, qapp):
    page = pages()
    page.set_announcement(_item(body="α" * 3960))
    _settle(qapp)

    scroll, _, labels = _page_parts(page)
    body = labels["body"]
    bar = scroll.verticalScrollBar()
    assert bar.maximum() > 0
    assert body.height() >= body.heightForWidth(body.width())

    bar.setValue(bar.maximum())
    qapp.processEvents()
    assert bar.value() == bar.maximum()
    bottom = body.mapTo(scroll.viewport(), body.rect().bottomLeft()).y()
    assert bottom <= scroll.viewport().height()


def test_announcements_page_renders_title_date_and_body(windows, monkeypatch):
    item = _item(
        title="Page title",
        published_at="2026-11-19",
        body="Page body",
    )
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", lambda: [item])
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: None)
    window = windows()

    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])
    texts = [label.text() for label in page.findChildren(QLabel)]
    assert item["title"] in texts
    assert item["published_at"] in texts
    assert item["body"] in texts
    assert page.findChildren(QScrollArea)


def test_announcements_page_shows_only_the_date_for_a_timestamp(windows, monkeypatch):
    item = _item(published_at="2026-11-19T10:00:00Z")
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", lambda: [item])
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: None)
    window = windows()

    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])
    texts = [label.text() for label in page.findChildren(QLabel)]
    assert "2026-11-19" in texts
    assert item["published_at"] not in texts


def test_long_body_is_preserved_in_full_in_cache_and_on_the_page(
    windows, monkeypatch, isolated_home
):
    body = ("long " * 299) + "long"
    item = _item(body=body)
    ann_fetcher.save_cached_announcement(item)
    assert ann_fetcher.read_cached_announcement()[0]["body"] == body
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: None)
    window = windows()

    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])
    texts = [label.text() for label in page.findChildren(QLabel)]
    assert body in texts


def test_announcements_page_prefers_cached_announcement(windows, monkeypatch):
    cached = _item(title="Cached title")
    seed = _item(title="Seed title")
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", lambda: [cached])
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: seed)
    window = windows()

    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])
    texts = [label.text() for label in page.findChildren(QLabel)]
    assert cached["title"] in texts
    assert seed["title"] not in texts


def test_announcements_page_shows_empty_line_when_nothing_is_available(
    windows, monkeypatch
):
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", list)
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: None)
    window = windows()

    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])
    empty = next(
        label
        for label in page.findChildren(QLabel)
        if label.text() == UI["announcements_empty"]
    )
    assert empty.property("role") == "muted"


# Cache updates


def test_same_fetched_item_is_saved_only_once(windows, monkeypatch):
    saved = []
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", list)
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: None)
    monkeypatch.setattr(ann_fetcher, "save_cached_announcement", saved.append)
    window = windows()
    item = _item(title="Fetched")
    window._on_announcement_fetched([item])
    window._on_announcement_fetched([item])
    assert saved == [[item]]


def test_fetched_item_equal_to_rendered_seed_is_not_saved(windows, monkeypatch):
    saved = []
    seed = _item(title="Seed title")
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", list)
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: seed)
    monkeypatch.setattr(ann_fetcher, "save_cached_announcement", saved.append)
    window = windows()
    window._on_announcement_fetched([seed])
    assert saved == []


def test_window_starts_no_fetch_until_asked(windows, net, monkeypatch):
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", list)
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: _item())
    window = windows()
    assert net.managers == []
    window.start_announcements()
    assert len(net.managers) == 1
    assert len(net.managers[0].requests) == 1


def test_fetched_announcement_updates_built_page_without_restart(
    windows, net, monkeypatch
):
    seed = _item(title="Seed title", body="Old body")
    fetched = _item(title="Fetched title", body="New body")
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", list)
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: seed)
    net.reply = FakeReply(body=_json(fetched), status=200)
    window = windows()
    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])
    index_before = window._stack.currentIndex()

    window.start_announcements()
    net.reply.finished.emit()

    assert window._stack.widget(window._page_indices[UI["announcements_page_title"]]) is page
    assert window._stack.currentIndex() == index_before
    texts = [label.text() for label in page.findChildren(QLabel)]
    assert fetched["title"] in texts
    assert fetched["body"] in texts
    assert seed["title"] not in texts
    assert seed["body"] not in texts


def test_identical_fetched_announcement_does_not_rerender_the_page(
    windows, net, monkeypatch
):
    item = _item(title="Same title", body="Same body")
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", list)
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: item)
    net.reply = FakeReply(body=_json(item), status=200)
    window = windows()
    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])
    before = [id(label) for label in page.findChildren(QLabel)]

    window.start_announcements()
    net.reply.finished.emit()

    after = [id(label) for label in page.findChildren(QLabel)]
    assert after == before


def test_oversized_body_rejects_payload_and_keeps_previous_announcement(
    windows, net, monkeypatch
):
    previous = _item(title="Previous title", body="Previous body")
    oversized = _item(
        title="Oversized title",
        body="a" * (ann_fetcher._MAX_BODY_CHARS + 1),
    )
    saved = []
    monkeypatch.setattr(ann_fetcher, "read_cached_announcement", lambda: [previous])
    monkeypatch.setattr(ann_fetcher, "seed_announcement", lambda: None)
    monkeypatch.setattr(ann_fetcher, "save_cached_announcement", saved.append)
    net.reply = FakeReply(body=_json(oversized), status=200)
    window = windows()
    page = window._stack.widget(window._page_indices[UI["announcements_page_title"]])

    window.start_announcements()
    net.reply.finished.emit()

    assert saved == []
    texts = [label.text() for label in page.findChildren(QLabel)]
    assert previous["title"] in texts
    assert previous["body"] in texts
    assert oversized["title"] not in texts
