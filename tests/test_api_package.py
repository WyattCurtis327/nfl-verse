from pathlib import Path

from common import PBP_DIR, ROOT


def test_download_modules_import_from_api_package():
    from api.download_nfelo import download_nfelo
    from api.download_odds import download_odds
    from api.download_pbp import PBP_DIR as pbp_from_api
    from api.download_rosters import download_rosters
    from api.download_schedules import download_schedules

    assert callable(download_nfelo)
    assert callable(download_odds)
    assert callable(download_rosters)
    assert callable(download_schedules)
    assert pbp_from_api == PBP_DIR
    assert PBP_DIR == ROOT / "data" / "landing" / "pbp"
    assert not (ROOT / "download_pbp.py").exists()
    assert (ROOT / "api" / "download_pbp.py").exists()


def test_pbp_downloader_points_at_repo_data_dir():
    from api import download_pbp

    assert download_pbp.PBP_DIR == ROOT / "data" / "landing" / "pbp"
    assert download_pbp.PBP_DIR.parent == ROOT / "data" / "landing"
    assert Path(download_pbp.__file__).parent == ROOT / "api"
