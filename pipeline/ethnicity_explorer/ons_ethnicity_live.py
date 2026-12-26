from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlparse
from urllib.request import Request, urlopen

POSTCODES_IO_LOOKUP_URL = "https://api.postcodes.io/postcodes/{postcode}"
NOMIS_TS021_CSV_URL = "https://www.nomisweb.co.uk/api/v01/dataset/C2021TS021.data.csv"
ONS_TS021_EDITION_URL = "https://api.beta.ons.gov.uk/v1/datasets/TS021/editions/2021"
ONS_TS021_DIRECT_CSV = "https://download.ons.gov.uk/downloads/datasets/TS021/editions/2021/versions/1.csv"
USER_AGENT = "Mozilla/5.0 (compatible; HouseHunterUK/1.0)"
STREETCHECK_URL = "https://www.streetcheck.co.uk/postcode/{postcode_slug}"


def _json_path(data_dir: Path) -> Path:
    return data_dir / "ethnicity_by_postcode.json"


def _db_path(data_dir: Path) -> Path:
    return data_dir / "ethnicity_2021.db"


def _request_json(url: str) -> dict:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _request_text(url: str) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=45) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _looks_like_html(text: str) -> bool:
    head = text.lstrip()[:120].lower()
    return head.startswith("<!doctype html") or head.startswith("<html")


def _safe_float(value: object) -> float:
    if value is None:
        return 0.0
    s = str(value).strip().replace(",", "")
    if not s:
        return 0.0
    try:
        return float(s)
    except Exception:
        return 0.0


def _pick_column(row: dict, include_terms: list[str], prefer_suffix: str = "") -> str | None:
    keys = list(row.keys())
    candidates = []
    for k in keys:
        lk = k.lower()
        if all(t in lk for t in include_terms):
            candidates.append(k)
    if not candidates:
        return None
    if prefer_suffix:
        for c in candidates:
            if c.lower().endswith(prefer_suffix):
                return c
    return candidates[0]


def _first_existing_column(row: dict, candidates: list[str]) -> str | None:
    for c in candidates:
        if c in row:
            return c
    lower_map = {k.lower(): k for k in row.keys()}
    for c in candidates:
        if c.lower() in lower_map:
            return lower_map[c.lower()]
    return None


def _name_to_group(name: str) -> str | None:
    n = (name or "").strip().lower().replace(":", " ").replace("-", " ")
    while "  " in n:
        n = n.replace("  ", " ")
    if not n:
        return None
    if n.startswith("total") or "all usual residents" in n:
        return "total"
    if "white" in n:
        return "white"
    if "asian" in n:
        return "asian"
    if "black" in n or "caribbean" in n or "african" in n:
        return "black"
    if "mixed" in n:
        return "mixed"
    if "other" in n:
        return "other"
    return None


def _connect_db(data_dir: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path(data_dir))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS geography_ethnicity_2021 (
            geography_code TEXT PRIMARY KEY,
            geography_name TEXT,
            total_population REAL NOT NULL,
            white REAL NOT NULL,
            asian REAL NOT NULL,
            black REAL NOT NULL,
            mixed REAL NOT NULL,
            other REAL NOT NULL,
            source TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL
        )
        """
    )
    return conn


def _load_json(data_dir: Path) -> dict:
    path = _json_path(data_dir)
    if not path.exists():
        return {"source_csv": "", "row_count": 0, "rows": []}
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _save_json(data_dir: Path, payload: dict) -> Path:
    path = _json_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload["row_count"] = len(payload.get("rows", []))
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path


def _norm_postcode(pc: str) -> str:
    return pc.strip().upper()


def _outcode(pc: str) -> str:
    return _norm_postcode(pc).split(" ")[0]


def _postcode_slug(pc: str) -> str:
    return _norm_postcode(pc).replace(" ", "").lower()


def _ons_latest_version_metadata() -> tuple[str, dict]:
    edition = _request_json(ONS_TS021_EDITION_URL)
    links = edition.get("links") or {}
    latest = links.get("latest_version")
    latest_href = latest.get("href") if isinstance(latest, dict) else None
    if not latest_href:
        raise RuntimeError("ONS TS021 latest version link not found")
    meta = _request_json(latest_href)
    return latest_href, meta


def postcode_to_geography(postcode: str) -> dict:
    pc = _norm_postcode(postcode)
    pio = _request_json(POSTCODES_IO_LOOKUP_URL.format(postcode=quote(pc)))
    result = pio.get("result")
    if not result:
        raise ValueError(f"Postcode not found: {pc}")
    codes = result.get("codes", {}) or {}
    # admin_district = LTLA code (Exxxxxxxx) - matches ONS TS021 CSV "Lower Tier Local Authorities Code"
    geography_code = codes.get("admin_district") or codes.get("lsoa") or codes.get("msoa")
    if not geography_code:
        raise ValueError(f"No supported geography code available for postcode: {pc}")
    return {"postcode": pc, "geography_code": geography_code, "admin_district": codes.get("admin_district", "")}


def _normalize_csv_rows(raw_rows: list[dict]) -> list[dict]:
    if not raw_rows:
        return []
    first = raw_rows[0]
    geo_code_col = _pick_column(first, ["geography", "code"]) or _first_existing_column(first, ["GEOGRAPHY", "geography"]) or "GEOGRAPHY_CODE"
    geo_name_col = _pick_column(first, ["geography", "name"]) or _first_existing_column(first, ["GEOGRAPHY_NAME", "geography_name"]) or "GEOGRAPHY_NAME"
    eth_name_col = (
        _pick_column(first, ["eth", "name"], prefer_suffix="_name")
        or _first_existing_column(first, ["C_ETHP21_NAME", "ETHNIC_GROUP_NAME"])
        or "C_ETHP21_NAME"
    )
    eth_code_col = _pick_column(first, ["eth", "code"]) or _first_existing_column(first, ["C_ETHP21_CODE"])
    obs_col = _pick_column(first, ["obs", "value"]) or _first_existing_column(first, ["OBS_VALUE", "observation"]) or "OBS_VALUE"

    # Handle "wide" CSV shape where each ethnicity is a separate column.
    # Example columns could include "White", "Asian", "Black", "Mixed", "Other", "Total".
    wide_keys = [k for k in first.keys() if _name_to_group(k)]
    if len(wide_keys) >= 3 and (eth_name_col not in first and eth_code_col is None):
        rows = []
        for r in raw_rows:
            geo_code = r.get(geo_code_col)
            geo_name = r.get(geo_name_col)
            for k in wide_keys:
                grp = _name_to_group(k)
                if not grp:
                    continue
                code_map = {"total": "1", "white": "2", "asian": "3", "black": "4", "mixed": "5", "other": "6"}
                rows.append(
                    {
                        "geography_code": geo_code,
                        "geography_name": geo_name,
                        "ethnic_group_name": grp.title(),
                        "ethnic_group_code": code_map.get(grp),
                        "obs_value": r.get(k) or 0,
                    }
                )
        return rows

    rows = []
    for r in raw_rows:
        rows.append(
            {
                "geography_code": r.get(geo_code_col),
                "geography_name": r.get(geo_name_col),
                "ethnic_group_name": r.get(eth_name_col),
                "ethnic_group_code": r.get(eth_code_col) if eth_code_col else None,
                "obs_value": r.get(obs_col) or 0,
            }
        )
    return rows


def _fetch_ts021_rows(geography_code: str) -> list[dict]:
    # Primary: ONS direct CSV download (always works, no auth needed)
    # Filter to the geography_code (LTLA / admin_district code)
    try:
        text = _request_text(ONS_TS021_DIRECT_CSV)
        if not _looks_like_html(text):
            import csv as _csv, io as _io
            raw_rows = [dict(r) for r in _csv.DictReader(_io.StringIO(text)) if r]
            # CSV columns: "Lower Tier Local Authorities Code", "Lower Tier Local Authorities",
            #              "Ethnic group (20 categories) Code", "Ethnic group (20 categories)", "Observation"
            geo_col = next((c for c in (raw_rows[0].keys() if raw_rows else []) if "code" in c.lower() and "local" in c.lower()), None)
            eth_name_col = next((c for c in (raw_rows[0].keys() if raw_rows else []) if "ethnic" in c.lower() and "categor" in c.lower() and "code" not in c.lower()), None)
            obs_col = next((c for c in (raw_rows[0].keys() if raw_rows else []) if "observation" in c.lower()), None)
            if geo_col and eth_name_col and obs_col:
                filtered = [
                    {
                        "geography_code": r.get(geo_col, "").strip(),
                        "geography_name": "",
                        "ethnic_group_name": r.get(eth_name_col, "").strip(),
                        "ethnic_group_code": None,
                        "obs_value": r.get(obs_col, 0),
                    }
                    for r in raw_rows
                    if r.get(geo_col, "").strip() == geography_code
                ]
                if filtered:
                    return filtered
    except Exception:
        pass

    # Fallback: old NOMIS CSV path (usually returns HTML but worth trying)
    params = {"date": "latest", "geography": geography_code, "measures": "20100"}
    csv_url = f"{NOMIS_TS021_CSV_URL}?{urlencode(params)}"
    text = _request_text(csv_url)
    if not _looks_like_html(text):
        rows = [dict(r) for r in csv.DictReader(io.StringIO(text)) if r]
        norm = _normalize_csv_rows(rows)
        if norm:
            return norm

    latest_href, meta = _ons_latest_version_metadata()

    # Try observations endpoint filtered by geography.
    try:
        ons_url = f"{latest_href}/observations?{urlencode({'geography': geography_code})}"
        payload = _request_json(ons_url)
        observations = payload.get("observations") or payload.get("items") or payload.get("data") or []
        out = []
        for obs in observations:
            dims = obs.get("dimensions") or {}
            geo = dims.get("geography") or {}
            eth = dims.get("ethnic_group") or {}
            out.append(
                {
                    "geography_code": geo.get("id") or geography_code,
                    "geography_name": geo.get("label") or "",
                    "ethnic_group_name": eth.get("label") or "",
                    "ethnic_group_code": eth.get("id") or "",
                    "obs_value": obs.get("observation") or obs.get("value") or 0,
                }
            )
        if out:
            return out
    except Exception:
        pass

    # Fallback to ONS latest CSV download then filter this geography.
    csv_href = (((meta.get("downloads") or {}).get("csv") or {}).get("href"))
    if isinstance(csv_href, str) and csv_href:
        text = _request_text(csv_href)
        if not _looks_like_html(text):
            raw_rows = [dict(r) for r in csv.DictReader(io.StringIO(text)) if r]
            norm = _normalize_csv_rows(raw_rows)
            norm = [r for r in norm if str(r.get("geography_code", "")).strip() == geography_code]
            if norm:
                return norm

    return []


def _broad_from_rows(rows: list[dict]) -> tuple[dict[str, float], float]:
    agg = {"white": 0.0, "asian": 0.0, "black": 0.0, "mixed": 0.0, "other": 0.0}
    total = 0.0

    for r in rows:
        value = _safe_float(r.get("obs_value"))
        grp = _name_to_group(str(r.get("ethnic_group_name", "")))
        if grp is None:
            code = str(r.get("ethnic_group_code", "")).strip()
            code_map = {"1": "total", "2": "white", "3": "asian", "4": "black", "5": "mixed", "6": "other"}
            grp = code_map.get(code)
        if not grp:
            continue
        if grp == "total":
            total += value
        else:
            agg[grp] += value

    if total <= 0:
        total = sum(agg.values())
    return agg, total


def fetch_ethnicity_for_geography(postcode: str, geography_code: str) -> dict:
    normalized = _fetch_ts021_rows(geography_code)
    if not normalized:
        raise ValueError(f"No TS021 rows returned for geography code: {geography_code}")
    counts_raw, total = _broad_from_rows(normalized)
    if total <= 0:
        raise ValueError(f"Invalid total for postcode: {postcode}")
    counts = {k: int(round(v)) for k, v in counts_raw.items()}
    percentages = {k: round((float(v) / total) * 100.0, 2) for k, v in counts_raw.items()}
    return {
        "postcode": _outcode(postcode),
        "query_postcode": _norm_postcode(postcode),
        "total_population": int(round(total)),
        "counts": counts,
        "percentages": percentages,
        "geography_code": geography_code,
        "geography_name": normalized[0].get("geography_name") or "",
        "source": "ONS Census 2021 TS021 (download.ons.gov.uk) via postcodes.io geography lookup",
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def fetch_ethnicity_from_streetcheck(postcode: str) -> dict:
    """
    Best-effort fallback parser from public postcode profile pages.
    Expects percentages for White/Asian/Black/Mixed/Other on the page.
    """
    slug = _postcode_slug(postcode)
    url = STREETCHECK_URL.format(postcode_slug=slug)
    html = _request_text(url)

    # Grab a nearby total population number if available.
    total_match = re.search(r"population[^0-9]{0,20}([0-9][0-9,]*)", html, flags=re.IGNORECASE)
    total = int(total_match.group(1).replace(",", "")) if total_match else 0

    def find_pct(label: str) -> float:
        pattern = rf"{label}[^0-9%]{{0,60}}([0-9]+(?:\.[0-9]+)?)\s*%"
        m = re.search(pattern, html, flags=re.IGNORECASE)
        return float(m.group(1)) if m else 0.0

    percentages = {
        "white": find_pct("white"),
        "asian": find_pct("asian"),
        "black": find_pct("black"),
        "mixed": find_pct("mixed"),
        "other": find_pct("other"),
    }
    pct_sum = sum(percentages.values())
    if pct_sum <= 0:
        raise ValueError(f"StreetCheck fallback did not find ethnicity percentages for postcode: {postcode}")

    if total <= 0:
        # Keep output usable even if total population wasn't parsable from page.
        total = 10000

    counts = {k: int(round((v / 100.0) * total)) for k, v in percentages.items()}
    return {
        "postcode": _outcode(postcode),
        "query_postcode": _norm_postcode(postcode),
        "total_population": int(total),
        "counts": counts,
        "percentages": {k: round(v, 2) for k, v in percentages.items()},
        "geography_code": "",
        "geography_name": "",
        "source": "StreetCheck fallback (postcode profile page)",
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def fetch_ethnicity_from_ons(postcode: str) -> dict:
    info = postcode_to_geography(postcode)
    return fetch_ethnicity_for_geography(info["postcode"], info["geography_code"])


def _aggregate_rows_for_db(rows: list[dict]) -> dict[str, dict[str, float | str]]:
    agg: dict[str, dict[str, float | str]] = {}
    for r in rows:
        geo = str(r.get("geography_code", "")).strip()
        if not geo:
            continue
        if geo not in agg:
            agg[geo] = {
                "geography_name": str(r.get("geography_name", "")).strip(),
                "total": 0.0,
                "white": 0.0,
                "asian": 0.0,
                "black": 0.0,
                "mixed": 0.0,
                "other": 0.0,
            }
        value = _safe_float(r.get("obs_value"))
        grp = _name_to_group(str(r.get("ethnic_group_name", "")))
        if grp is None:
            code = str(r.get("ethnic_group_code", "")).strip()
            code_map = {"1": "total", "2": "white", "3": "asian", "4": "black", "5": "mixed", "6": "other"}
            grp = code_map.get(code)
        if grp:
            agg[geo][grp] = float(agg[geo][grp]) + value
    return agg


def _rows_from_nomis_full_csv() -> list[dict]:
    params = {
        "date": "latest",
        "measures": "20100",
        "select": "GEOGRAPHY_CODE,GEOGRAPHY_NAME,C_ETHP21_CODE,C_ETHP21_NAME,ETHNIC_GROUP_NAME,OBS_VALUE",
    }
    csv_url = f"{NOMIS_TS021_CSV_URL}?{urlencode(params)}"
    text = _request_text(csv_url)
    if _looks_like_html(text):
        return []
    raw_rows = [dict(r) for r in csv.DictReader(io.StringIO(text)) if r]
    return _normalize_csv_rows(raw_rows)


def _rows_from_ons_full_api() -> list[dict]:
    latest_href, _ = _ons_latest_version_metadata()
    rows: list[dict] = []
    next_url = f"{latest_href}/observations?{urlencode({'limit': 10000, 'offset': 0})}"
    pages = 0
    while next_url and pages < 1000:
        payload = _request_json(next_url)
        observations = payload.get("observations") or payload.get("items") or payload.get("data") or []
        for obs in observations:
            dims = obs.get("dimensions") or {}
            geo = dims.get("geography") or {}
            eth = dims.get("ethnic_group") or {}
            rows.append(
                {
                    "geography_code": geo.get("id") or "",
                    "geography_name": geo.get("label") or "",
                    "ethnic_group_name": eth.get("label") or "",
                    "ethnic_group_code": eth.get("id") or "",
                    "obs_value": obs.get("observation") or obs.get("value") or 0,
                }
            )
        links = payload.get("links") or {}
        nxt = links.get("next")
        if isinstance(nxt, dict):
            nxt = nxt.get("href")
        if isinstance(nxt, str) and nxt:
            next_url = nxt if nxt.startswith("http") else f"https://api.beta.ons.gov.uk{nxt}"
        else:
            if observations:
                parsed = urlparse(next_url)
                qs = dict((k, v[0]) for k, v in parse_qs(parsed.query).items())
                offset = int(qs.get("offset", "0")) + int(qs.get("limit", "10000"))
                qs["offset"] = str(offset)
                next_url = f"{latest_href}/observations?{urlencode(qs)}"
            else:
                next_url = ""
        pages += 1
    return rows


def download_full_ethnicity_2021(data_dir: Path) -> dict:
    rows = _rows_from_nomis_full_csv()
    source = "NOMIS C2021TS021 full download"
    if not rows:
        # Try ONS CSV download link.
        try:
            _, meta = _ons_latest_version_metadata()
            csv_href = (((meta.get("downloads") or {}).get("csv") or {}).get("href"))
        except Exception:
            csv_href = None
        if isinstance(csv_href, str) and csv_href:
            text = _request_text(csv_href)
            if not _looks_like_html(text):
                rows = _normalize_csv_rows([dict(r) for r in csv.DictReader(io.StringIO(text)) if r])
                if rows:
                    source = "ONS TS021 latest version CSV download"
        if not rows:
            rows = _rows_from_ons_full_api()
            source = "ONS TS021 observations API full download"
    if not rows:
        raise RuntimeError("Full download returned no rows from NOMIS or ONS API.")

    agg = _aggregate_rows_for_db(rows)
    if not agg:
        raise RuntimeError("Full download returned rows, but no valid geography aggregates were parsed.")

    updated_at = datetime.now(timezone.utc).isoformat()
    with _connect_db(data_dir) as conn:
        inserted = 0
        for geo, v in agg.items():
            total = float(v["total"])
            if total <= 0:
                total = float(v["white"]) + float(v["asian"]) + float(v["black"]) + float(v["mixed"]) + float(v["other"])
            if total <= 0:
                continue
            conn.execute(
                """
                INSERT INTO geography_ethnicity_2021(
                    geography_code, geography_name, total_population, white, asian, black, mixed, other, source, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(geography_code) DO UPDATE SET
                    geography_name=excluded.geography_name,
                    total_population=excluded.total_population,
                    white=excluded.white,
                    asian=excluded.asian,
                    black=excluded.black,
                    mixed=excluded.mixed,
                    other=excluded.other,
                    source=excluded.source,
                    updated_at_utc=excluded.updated_at_utc
                """,
                (
                    geo,
                    str(v["geography_name"]),
                    total,
                    float(v["white"]),
                    float(v["asian"]),
                    float(v["black"]),
                    float(v["mixed"]),
                    float(v["other"]),
                    source,
                    updated_at,
                ),
            )
            inserted += 1
        conn.commit()

    if inserted == 0:
        raise RuntimeError("Full download completed but inserted 0 geographies. Source format may have changed.")
    return {"geographies_loaded": inserted, "updated_at_utc": updated_at}


def get_ethnicity_from_local_db(data_dir: Path, geography_code: str) -> dict | None:
    with _connect_db(data_dir) as conn:
        row = conn.execute(
            "SELECT geography_code, geography_name, total_population, white, asian, black, mixed, other, source, updated_at_utc "
            "FROM geography_ethnicity_2021 WHERE geography_code=?",
            (geography_code,),
        ).fetchone()
    if not row:
        return None
    total = float(row["total_population"])
    counts = {
        "white": int(round(float(row["white"]))),
        "asian": int(round(float(row["asian"]))),
        "black": int(round(float(row["black"]))),
        "mixed": int(round(float(row["mixed"]))),
        "other": int(round(float(row["other"]))),
    }
    percentages = {
        k: round((float(v) / total) * 100.0, 2) if total > 0 else 0.0
        for k, v in {
            "white": float(row["white"]),
            "asian": float(row["asian"]),
            "black": float(row["black"]),
            "mixed": float(row["mixed"]),
            "other": float(row["other"]),
        }.items()
    }
    return {
        "geography_code": row["geography_code"],
        "geography_name": row["geography_name"] or "",
        "total_population": int(round(total)),
        "counts": counts,
        "percentages": percentages,
        "source": row["source"],
        "fetched_at_utc": row["updated_at_utc"],
    }


def upsert_ethnicity_cache(data_dir: Path, row: dict) -> Path:
    payload = _load_json(data_dir)
    existing = payload.get("rows", [])
    pc = _outcode(row.get("postcode", ""))
    merged = [r for r in existing if _outcode(str(r.get("postcode", ""))) != pc]
    merged.append(row)
    merged.sort(key=lambda r: _outcode(str(r.get("postcode", ""))))
    payload["rows"] = merged
    payload["source_csv"] = payload.get("source_csv") or "live-ons"
    return _save_json(data_dir, payload)


def fetch_and_cache_ethnicity(data_dir, postcode: str) -> tuple[dict, Path]:
    data_dir = Path(data_dir)  # accept str or Path
    info = postcode_to_geography(postcode)
    row = get_ethnicity_from_local_db(data_dir, info["geography_code"])
    if row:
        row = {
            **row,
            "postcode": _outcode(info["postcode"]),
            "query_postcode": info["postcode"],
        }
    else:
        try:
            row = fetch_ethnicity_for_geography(info["postcode"], info["geography_code"])
        except Exception:
            # Last fallback so postcode lookup can still return a useful ethnicity estimate.
            row = fetch_ethnicity_from_streetcheck(info["postcode"])
    path = upsert_ethnicity_cache(data_dir, row)
    return row, path


def debug_fetch_columns(postcode: str) -> dict:
    pc = _norm_postcode(postcode)
    info = postcode_to_geography(pc)
    geography_code = info["geography_code"]

    params = {"date": "latest", "geography": geography_code, "measures": "20100"}
    csv_url = f"{NOMIS_TS021_CSV_URL}?{urlencode(params)}"
    text = _request_text(csv_url)
    if _looks_like_html(text):
        out = {
            "postcode": pc,
            "geography_code": geography_code,
            "csv_url": csv_url,
            "columns": [],
            "sample_rows": [],
            "row_count": 0,
            "note": "NOMIS returned HTML page; fallback ONS API/CSV should be used.",
        }
        try:
            latest_href, meta = _ons_latest_version_metadata()
            out["ons_latest_href"] = latest_href
            out["ons_downloads"] = list((meta.get("downloads") or {}).keys())
            ons_url = f"{latest_href}/observations?{urlencode({'geography': geography_code})}"
            payload = _request_json(ons_url)
            observations = payload.get("observations") or payload.get("items") or payload.get("data") or []
            out["ons_observations_count"] = len(observations)
            out["ons_payload_keys"] = list(payload.keys())
        except Exception as exc:
            out["ons_error"] = str(exc)
        return out

    rows = [dict(r) for r in csv.DictReader(io.StringIO(text)) if r]
    sample = rows[:5]
    return {
        "postcode": pc,
        "geography_code": geography_code,
        "csv_url": csv_url,
        "columns": list(sample[0].keys()) if sample else [],
        "sample_rows": sample,
        "row_count": len(rows),
    }
