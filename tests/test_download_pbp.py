from pathlib import Path

from api import download_pbp


def test_skips_existing_past_season_without_download(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(download_pbp, "PBP_DIR", tmp_path)
    dest = tmp_path / "play_by_play_2020.parquet"
    dest.write_bytes(b"already-have")
    called: list[str] = []

    def fake_request(url: str, dest: Path | None = None) -> bytes | None:
        called.append(url)
        return None

    monkeypatch.setattr(download_pbp, "_request", fake_request)
    msg = download_pbp.download_one(
        {"name": "play_by_play_2020.parquet", "size": 9999, "url": "http://example/2020"},
        current_season=2026,
    )
    assert msg.startswith("skip")
    assert called == []
    assert dest.read_bytes() == b"already-have"


def test_downloads_missing_past_season(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(download_pbp, "PBP_DIR", tmp_path)
    dest = tmp_path / "play_by_play_2020.parquet"

    def fake_request(url: str, dest: Path | None = None) -> bytes | None:
        assert dest is not None
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"x" * 4)
        return None

    monkeypatch.setattr(download_pbp, "_request", fake_request)
    msg = download_pbp.download_one(
        {"name": "play_by_play_2020.parquet", "size": 4, "url": "http://example/2020"},
        current_season=2026,
    )
    assert msg.startswith("ok")
    assert dest.exists()
    assert dest.stat().st_size == 4


def test_refreshes_current_season_when_size_differs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(download_pbp, "PBP_DIR", tmp_path)
    dest = tmp_path / "play_by_play_2026.parquet"
    dest.write_bytes(b"stale")

    def fake_request(url: str, dest: Path | None = None) -> bytes | None:
        assert dest is not None
        dest.write_bytes(b"fresh!")
        return None

    monkeypatch.setattr(download_pbp, "_request", fake_request)
    msg = download_pbp.download_one(
        {"name": "play_by_play_2026.parquet", "size": 6, "url": "http://example/2026"},
        current_season=2026,
    )
    assert msg.startswith("ok")
    assert dest.read_bytes() == b"fresh!"


def test_skips_current_season_when_size_matches(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(download_pbp, "PBP_DIR", tmp_path)
    dest = tmp_path / "play_by_play_2026.parquet"
    dest.write_bytes(b"fresh!")
    called: list[str] = []

    def fake_request(url: str, dest: Path | None = None) -> bytes | None:
        called.append(url)
        return None

    monkeypatch.setattr(download_pbp, "_request", fake_request)
    msg = download_pbp.download_one(
        {"name": "play_by_play_2026.parquet", "size": 6, "url": "http://example/2026"},
        current_season=2026,
    )
    assert msg.startswith("skip")
    assert called == []


def test_force_redownloads_existing_past_season(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(download_pbp, "PBP_DIR", tmp_path)
    dest = tmp_path / "play_by_play_2020.parquet"
    dest.write_bytes(b"old")

    def fake_request(url: str, dest: Path | None = None) -> bytes | None:
        assert dest is not None
        dest.write_bytes(b"new!")
        return None

    monkeypatch.setattr(download_pbp, "_request", fake_request)
    msg = download_pbp.download_one(
        {"name": "play_by_play_2020.parquet", "size": 4, "url": "http://example/2020"},
        current_season=2026,
        force=True,
    )
    assert msg.startswith("ok")
    assert dest.read_bytes() == b"new!"


def test_current_season_is_max_year_on_release() -> None:
    assets = [
        {"name": "play_by_play_2024.parquet", "size": 1, "url": "u"},
        {"name": "play_by_play_2026.parquet", "size": 1, "url": "u"},
        {"name": "other.parquet", "size": 1, "url": "u"},
    ]
    assert download_pbp.current_pbp_season(assets) == 2026
