from __future__ import annotations

import csv
import json
from pathlib import Path


DEMO_ETHNICITY_ROWS = [
    {"postcode": "B90", "total_population": 38920, "white": 26715, "asian": 8720, "black": 1620, "mixed": 1210, "other": 655},
    {"postcode": "B91", "total_population": 31640, "white": 23710, "asian": 4660, "black": 1320, "mixed": 1020, "other": 930},
    {"postcode": "B92", "total_population": 30110, "white": 21490, "asian": 4860, "black": 1720, "mixed": 1140, "other": 900},
    {"postcode": "B93", "total_population": 19630, "white": 16690, "asian": 1140, "black": 430, "mixed": 750, "other": 620},
    {"postcode": "B94", "total_population": 15480, "white": 13620, "asian": 710, "black": 240, "mixed": 510, "other": 400},
]


def _outcode(postcode: str) -> str:
    return postcode.strip().upper().split(" ")[0]


def _to_float(value: str | float | int | None) -> float:
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    return float(s) if s else 0.0


def _json_path(data_dir: Path) -> Path:
    return data_dir / "ethnicity_by_postcode.json"


def _csv_path(data_dir: Path) -> Path:
    return data_dir / "ethnicity_by_postcode.csv"


def write_demo_csv(data_dir: Path) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = _csv_path(data_dir)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["postcode", "total_population", "white", "asian", "black", "mixed", "other"])
        for r in DEMO_ETHNICITY_ROWS:
            writer.writerow(
                [
                    r["postcode"],
                    r["total_population"],
                    r["white"],
                    r["asian"],
                    r["black"],
                    r["mixed"],
                    r["other"],
                ]
            )
    return path


def _normalize_rows(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        postcode = _outcode(str(r.get("postcode", "")))
        if not postcode:
            continue
        total = _to_float(r.get("total_population"))
        white = _to_float(r.get("white"))
        asian = _to_float(r.get("asian"))
        black = _to_float(r.get("black"))
        mixed = _to_float(r.get("mixed"))
        other = _to_float(r.get("other"))
        if total <= 0:
            total = white + asian + black + mixed + other
        if total <= 0:
            continue
        out.append(
            {
                "postcode": postcode,
                "total_population": int(round(total)),
                "counts": {
                    "white": int(round(white)),
                    "asian": int(round(asian)),
                    "black": int(round(black)),
                    "mixed": int(round(mixed)),
                    "other": int(round(other)),
                },
                "percentages": {
                    "white": round((white / total) * 100, 2),
                    "asian": round((asian / total) * 100, 2),
                    "black": round((black / total) * 100, 2),
                    "mixed": round((mixed / total) * 100, 2),
                    "other": round((other / total) * 100, 2),
                },
            }
        )
    out.sort(key=lambda x: x["postcode"])
    return out


def import_ethnicity_csv(csv_file: Path, data_dir: Path) -> tuple[Path, int]:
    with csv_file.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = [dict(r) for r in reader]
    normalized = _normalize_rows(rows)
    path = _json_path(data_dir)
    payload = {
        "source_csv": str(csv_file),
        "row_count": len(normalized),
        "rows": normalized,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path, len(normalized)


def build_json_from_default_csv(data_dir: Path) -> tuple[Path, int]:
    path = _csv_path(data_dir)
    if not path.exists():
        write_demo_csv(data_dir)
    return import_ethnicity_csv(path, data_dir)

