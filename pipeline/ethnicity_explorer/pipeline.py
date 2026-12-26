from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .config import HouseHunterSettings
from .providers import fetch_rightmove, fetch_zoopla
from .scoring import score_listing
from .seed_data import AREA_PROFILES, DEMO_LISTINGS, TARGET_SCHOOLS
from .enrichment import enrich_listing
from .storage import (
    active_listings,
    area_profile_map,
    init_db,
    insert_snapshot,
    latest_shortlist,
    mark_source_inactive_except,
    schools,
    seed_school_and_area_data,
    upsert_listing,
)


def _dashboard_path(data_dir: Path) -> Path:
    return data_dir / "dashboard.json"


def _run_state_path(data_dir: Path) -> Path:
    return data_dir / "run_state.json"


def _save_run_state(data_dir: Path, payload: dict) -> Path:
    path = _run_state_path(data_dir)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path


def _load_run_state(data_dir: Path) -> dict:
    path = _run_state_path(data_dir)
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def initialize(settings: HouseHunterSettings) -> None:
    settings.ensure_dirs()
    init_db(settings.data_dir)
    seed_school_and_area_data(settings.data_dir, TARGET_SCHOOLS, AREA_PROFILES)


def ingest_once(settings: HouseHunterSettings) -> dict:
    initialize(settings)
    counts: dict[str, int] = {"rightmove": 0, "zoopla": 0}
    errors: list[str] = []
    warnings: list[str] = []

    for source, fetcher, url in [
        ("rightmove", fetch_rightmove, settings.rightmove_search_url),
        ("zoopla", fetch_zoopla, settings.zoopla_search_url),
    ]:
        if not url.strip():
            warnings.append(f"{source}: search URL not configured")
            continue
        try:
            items = fetcher(url)
        except Exception as exc:
            items = []
            errors.append(f"{source}: fetch failed ({exc})")

        external_ids: set[str] = set()
        for item in items:
            upsert_listing(settings.data_dir, enrich_listing(item))
            external_ids.add(item["external_id"])
        if url.strip():
            mark_source_inactive_except(settings.data_dir, source, external_ids)
        counts[source] = len(items)
        if len(items) == 0:
            warnings.append(f"{source}: no listings parsed from page")

    result = {
        "ran_at_utc": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
        "warnings": warnings,
        "errors": errors,
    }
    _save_run_state(settings.data_dir, result)
    return result


def seed_demo_data(settings: HouseHunterSettings) -> int:
    initialize(settings)
    seen_at = datetime.now(timezone.utc).isoformat()
    for base in DEMO_LISTINGS:
        item = dict(base)
        item["seen_at_utc"] = seen_at
        upsert_listing(settings.data_dir, item)
    mark_source_inactive_except(settings.data_dir, "demo", {x["external_id"] for x in DEMO_LISTINGS})
    return len(DEMO_LISTINGS)


def score_active_listings(settings: HouseHunterSettings) -> int:
    initialize(settings)
    listings = active_listings(settings.data_dir)
    area_profiles = area_profile_map(settings.data_dir)
    school_rows = schools(settings.data_dir)
    now_iso = datetime.now(timezone.utc).isoformat()

    for l in listings:
        scored = score_listing(
            l,
            area_profiles=area_profiles,
            schools=school_rows,
            max_price_gbp=settings.max_price_gbp,
            community_weight=settings.community_weight,
        )
        scored["listing_id"] = l["id"]
        scored["scored_at_utc"] = now_iso
        insert_snapshot(settings.data_dir, scored)
    return len(listings)


def build_dashboard_json(settings: HouseHunterSettings) -> Path:
    initialize(settings)
    rows = latest_shortlist(settings.data_dir, limit=60)
    run_state = _load_run_state(settings.data_dir)
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "max_price_gbp": settings.max_price_gbp,
        "run_state": run_state,
        "rows": rows,
    }
    path = _dashboard_path(settings.data_dir)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path


def export_excel(settings: HouseHunterSettings, out_path: Path) -> Path:
    initialize(settings)
    rows = latest_shortlist(settings.data_dir, limit=200)
    try:
        from openpyxl import Workbook
    except Exception as exc:
        raise RuntimeError("Excel export requires openpyxl. Install with: pip install openpyxl") from exc

    wb = Workbook()
    ws = wb.active
    ws.title = "Shortlist"
    ws.append(
        [
            "total_score",
            "price_gbp",
            "beds",
            "property_type",
            "area_key",
            "station_distance_miles",
            "budget_score",
            "home_fit_score",
            "school_score",
            "station_score",
            "community_score",
            "notes",
            "title",
            "address",
            "url",
            "source",
        ]
    )
    for r in rows:
        ws.append(
            [
                r.get("total_score"),
                r.get("price_gbp"),
                r.get("beds"),
                r.get("property_type"),
                r.get("area_key"),
                r.get("station_distance_miles"),
                r.get("budget_score"),
                r.get("home_fit_score"),
                r.get("school_score"),
                r.get("snap_station_score"),
                r.get("community_score"),
                r.get("notes"),
                r.get("title"),
                r.get("address"),
                r.get("url"),
                r.get("source"),
            ]
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def run_hourly(settings: HouseHunterSettings) -> None:
    initialize(settings)
    interval_s = max(60, settings.refresh_minutes * 60)
    while True:
        ingest_once(settings)
        score_active_listings(settings)
        build_dashboard_json(settings)
        time.sleep(interval_s)
