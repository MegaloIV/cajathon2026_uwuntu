import pandas as pd
import pytest

from scripts.export_fallback import export


def test_copies_existing_tables_only(tmp_path):
    (tmp_path / "processed").mkdir()
    pd.DataFrame({"scenario": ["normal"], "probability": [1.0]}).to_parquet(
        tmp_path / "processed" / "base_probabilities.parquet"
    )
    assert export(tmp_path) == ["base_probabilities"]
    saved = pd.read_json(tmp_path / "fallback" / "base_probabilities.json")
    assert saved.to_dict("records") == [{"scenario": "normal", "probability": 1.0}]


def test_refuses_heavy_tables(tmp_path, monkeypatch):
    (tmp_path / "processed").mkdir()
    pd.DataFrame({"x": range(10)}).to_parquet(tmp_path / "processed" / "shock.parquet")
    monkeypatch.setattr("scripts.export_fallback.MAX_BYTES", 10)
    with pytest.raises(SystemExit, match="demasiado"):
        export(tmp_path)
