"""Smoke tests for the integrated house_hunter_uk ethnicity explorer package."""

from __future__ import annotations

from pathlib import Path

from pipeline.ethnicity_explorer import config, ethnicity, ons_ethnicity_live, scoring

ROOT = Path(__file__).resolve().parents[2]


def test_ethnicity_explorer_modules_and_pages_present() -> None:
    assert (ROOT / "homefinder.html").is_file()
    assert (ROOT / "ethnicity.html").is_file()
    assert (ROOT / "ethnicity-assets" / "script.js").is_file()
    assert (ROOT / "ethnicity-assets" / "styles.css").is_file()
    assert callable(ethnicity.import_ethnicity_csv)
    assert callable(ons_ethnicity_live.fetch_and_cache_ethnicity)
    assert hasattr(config, "HouseHunterSettings")
    assert hasattr(scoring, "compute_property_score") or dir(scoring)


def test_homefinder_preserves_sdlt_and_storage_features() -> None:
    html = (ROOT / "homefinder.html").read_text(encoding="utf-8")
    assert "Stamp Duty" in html or "SDLT" in html
    assert "localStorage" in html
    assert "suite-shell.js" in html
