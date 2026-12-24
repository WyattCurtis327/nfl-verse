from datetime import datetime
from pathlib import Path

import pandas as pd

from predictions.store import save_prediction_csv


def test_save_prediction_csv_writes_timestamped_file(tmp_path: Path):
    frame = pd.DataFrame(
        [
            {
                "game_id": "2026_01_NE_SEA",
                "model_id": "ensemble",
                "spread_pick": "SEA",
            }
        ]
    )
    when = datetime(2026, 8, 16, 17, 4, 9)

    dest = save_prediction_csv(frame, directory=tmp_path, when=when)

    assert dest == tmp_path / "20260816_17_04_09.csv"
    assert dest.is_file()
    saved = pd.read_csv(dest)
    assert list(saved.columns) == ["game_id", "model_id", "spread_pick"]
    assert saved.iloc[0]["spread_pick"] == "SEA"


def test_save_prediction_csv_creates_missing_folder(tmp_path: Path):
    directory = tmp_path / "predictions"
    frame = pd.DataFrame([{"game_id": "2026_01_NE_SEA"}])

    dest = save_prediction_csv(frame, directory=directory, when=datetime(2026, 1, 2, 3, 4, 5))

    assert dest == directory / "20260102_03_04_05.csv"
    assert dest.is_file()


def test_save_prediction_csv_skips_empty_frame(tmp_path: Path):
    dest = save_prediction_csv(pd.DataFrame(), directory=tmp_path, when=datetime(2026, 8, 16, 12, 0, 0))

    assert dest is None
    assert list(tmp_path.iterdir()) == []
