"""Tests for the saved UniDesk preferences (HOME is redirected by conftest)."""

from fnmatch import translate
import json
import os

import pytest

from unidesk.helpers import settings


def test_no_saved_language_by_default():
    assert settings.load_language() is None


def test_language_round_trip():
    settings.save_language("el")
    assert settings.load_language() == "el"


def test_corrupt_file_is_ignored():
    path = settings._settings_path()
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        f.write("{not json")
    assert settings.load_language() is None


def test_non_dict_json_is_ignored():
    path = settings._settings_path()
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(["el"], f)
    assert settings.load_language() is None


def test_save_keeps_other_keys():
    path = settings._settings_path()
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"other": 1}, f)
    settings.save_language("el")
    with open(path, encoding="utf-8") as f:
        assert json.load(f) == {"other": 1, "language": "el"}


def test_unwritable_location_does_not_raise(isolated_home):
    # A regular file where the ~/.config directory should be makes makedirs fail.
    (isolated_home / ".config").write_text("not a directory")
    settings.save_language("el")  # must not raise
    assert settings.load_language() is None


def test_does_not_touch_the_shared_academic_profile(isolated_home):
    settings.save_language("el")
    assert not (isolated_home / ".unios").exists()

def test_xdg_config_home_is_used(monkeypatch, tmp_path):
    xdg = tmp_path / "xdg"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    settings.save_language("el")
    assert (xdg / "unidesk" / "settings.json").is_file()
    assert settings.load_language() == "el"


@pytest.mark.parametrize("value", ["", "relative/path"])
def test_empty_or_relative_xdg_config_home_falls_back_to_dot_config(
    monkeypatch, isolated_home, value
):
    monkeypatch.setenv("XDG_CONFIG_HOME", value)
    settings.save_language("el")
    assert (isolated_home / ".config" / "unidesk" / "settings.json").is_file()