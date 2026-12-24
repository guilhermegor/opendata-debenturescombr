"""Unit tests for the daily-cache eviction helper (no network)."""

from pathlib import Path

import pytest

from opendata_debenturescombr._internal.utils.daily_cache import evict_daily_entry


def _deny_unlink(self: Path, *, missing_ok: bool = False) -> None:
    """Stand in for ``Path.unlink`` on a read-only cache."""
    raise PermissionError("read-only cache")


def test_evict_daily_entry_removes_the_file_holding_the_refused_bytes(tmp_path: Path) -> None:
    """The file still holding the refused bytes is deleted."""
    path_cached = tmp_path / "entry.txt"
    path_cached.write_bytes(b"bad")
    evict_daily_entry(path_cached, bytes_seen=b"bad")
    assert not path_cached.exists()


def test_evict_daily_entry_keeps_a_copy_another_process_published(tmp_path: Path) -> None:
    """A good copy that replaced the refused one is not deleted."""
    path_cached = tmp_path / "entry.txt"
    path_cached.write_bytes(b"good")
    evict_daily_entry(path_cached, bytes_seen=b"bad")
    assert path_cached.read_bytes() == b"good"


def test_evict_daily_entry_ignores_a_file_already_gone(tmp_path: Path) -> None:
    """Another process evicting first is no error."""
    assert evict_daily_entry(tmp_path / "gone.txt", bytes_seen=b"bad") is None


def test_evict_daily_entry_swallows_a_permission_error(
    tmp_path: Path, *, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file that cannot be removed leaves the caller's own result or error untouched."""
    path_cached = tmp_path / "entry.txt"
    path_cached.write_bytes(b"bad")

    monkeypatch.setattr(Path, "unlink", _deny_unlink)
    evict_daily_entry(path_cached, bytes_seen=b"bad")
    assert path_cached.read_bytes() == b"bad"
