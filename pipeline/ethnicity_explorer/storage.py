from __future__ import annotations

import sqlite3
import logging
from pathlib import Path


def db_path(data_dir: Path) -> Path:
    return data_dir / "house_hunter.db"


def connect(data_dir: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(data_dir))
    conn.execute("PRAGMA journal_mode = WAL")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(data_dir: Path) -> None:
    with connect(data_dir) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS listings(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                external_id TEXT NOT NULL,
                url TEXT NOT NULL,
                title TEXT,
                address TEXT,
                area_key TEXT,
                price_gbp INTEGER,
                beds INTEGER,
                property_type TEXT,
                station_distance_miles REAL,
                move_in_ready_hint INTEGER NOT NULL DEFAULT 0,
                description TEXT,
                first_seen_utc TEXT NOT NULL,
                last_seen_utc TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                UNIQUE(source, external_id)
            );

            CREATE TABLE IF NOT EXISTS schools(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                priority INTEGER NOT NULL,
                ofsted_band TEXT,
                area_keywords_csv TEXT
            );

            CREATE TABLE IF NOT EXISTS area_profiles(
                area_key TEXT PRIMARY KEY,
                asian_pct_2021 REAL NOT NULL,
                family_score REAL NOT NULL,
                station_score REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS scored_snapshots(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                scored_at_utc TEXT NOT NULL,
                total_score REAL NOT NULL,
                budget_score REAL NOT NULL,
                home_fit_score REAL NOT NULL,
                school_score REAL NOT NULL,
                station_score REAL NOT NULL,
                community_score REAL NOT NULL,
                notes TEXT,
                FOREIGN KEY(listing_id) REFERENCES listings(id)
            );

            CREATE INDEX IF NOT EXISTS idx_listings_active_price ON listings(is_active, price_gbp);
            CREATE INDEX IF NOT EXISTS idx_snapshots_listing_time ON scored_snapshots(listing_id, scored_at_utc);
            """
        )
        conn.commit()
        _run_migrations(conn)


def upsert_listing(data_dir: Path, item: dict) -> None:
    with connect(data_dir) as conn:
        conn.execute(
            """
            INSERT INTO listings(
                source, external_id, url, title, address, area_key, price_gbp, beds,
                property_type, station_distance_miles, move_in_ready_hint, description,
                first_seen_utc, last_seen_utc, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(source, external_id) DO UPDATE SET
                url=excluded.url,
                title=excluded.title,
                address=excluded.address,
                area_key=excluded.area_key,
                price_gbp=excluded.price_gbp,
                beds=excluded.beds,
                property_type=excluded.property_type,
                station_distance_miles=excluded.station_distance_miles,
                move_in_ready_hint=excluded.move_in_ready_hint,
                description=excluded.description,
                last_seen_utc=excluded.last_seen_utc,
                is_active=1
            """,
            (
                item["source"],
                item["external_id"],
                item["url"],
                item.get("title"),
                item.get("address"),
                item.get("area_key"),
                item.get("price_gbp"),
                item.get("beds"),
                item.get("property_type"),
                item.get("station_distance_miles"),
                int(bool(item.get("move_in_ready_hint", 0))),
                item.get("description"),
                item["seen_at_utc"],
                item["seen_at_utc"],
            ),
        )
        conn.commit()


def mark_source_inactive_except(
    data_dir: Path, source: str, external_ids: set[str]
) -> None:
    if not external_ids:
        logging.warning(
            "mark_source_inactive_except called with empty set - skipping deactivation to avoid wiping all listings"
        )
        return
    with connect(data_dir) as conn:
        rows = conn.execute(
            "SELECT external_id FROM listings WHERE source=? AND is_active=1", (source,)
        ).fetchall()
        for row in rows:
            if row["external_id"] not in external_ids:
                conn.execute(
                    "UPDATE listings SET is_active=0 WHERE source=? AND external_id=?",
                    (source, row["external_id"]),
                )
        conn.commit()


def _run_migrations(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_version (
            version INTEGER NOT NULL,
            applied_at TEXT NOT NULL
        )
    """)
    row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
    current = row[0] if row[0] else 0
    migrations: list[tuple[int, str]] = [
        # (version, sql)
        # Add future migrations here as tuples
    ]
    for ver, sql in migrations:
        if current < ver:
            conn.execute(sql)
            conn.execute(
                "INSERT INTO schema_version VALUES (?, datetime('now'))", (ver,)
            )
    conn.commit()


def seed_school_and_area_data(
    data_dir: Path, schools: list[dict], area_profiles: list[dict]
) -> None:
    with connect(data_dir) as conn:
        for s in schools:
            conn.execute(
                """
                INSERT INTO schools(name, priority, ofsted_band, area_keywords_csv)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    priority=excluded.priority,
                    ofsted_band=excluded.ofsted_band,
                    area_keywords_csv=excluded.area_keywords_csv
                """,
                (
                    s["name"],
                    s["priority"],
                    s.get("ofsted_band"),
                    ",".join(s.get("area_keywords", [])),
                ),
            )
        for a in area_profiles:
            conn.execute(
                """
                INSERT INTO area_profiles(area_key, asian_pct_2021, family_score, station_score)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(area_key) DO UPDATE SET
                    asian_pct_2021=excluded.asian_pct_2021,
                    family_score=excluded.family_score,
                    station_score=excluded.station_score
                """,
                (
                    a["area_key"],
                    a["asian_pct_2021"],
                    a["family_score"],
                    a["station_score"],
                ),
            )
        conn.commit()


def active_listings(data_dir: Path) -> list[dict]:
    with connect(data_dir) as conn:
        rows = conn.execute(
            "SELECT id, source, external_id, url, title, address, area_key, price_gbp, "
            "beds, property_type, station_distance_miles, move_in_ready_hint, description, "
            "first_seen_utc, last_seen_utc, is_active "
            "FROM listings WHERE is_active=1"
        ).fetchall()
    return [dict(r) for r in rows]


def area_profile_map(data_dir: Path) -> dict[str, dict]:
    with connect(data_dir) as conn:
        rows = conn.execute(
            "SELECT area_key, asian_pct_2021, family_score, station_score FROM area_profiles"
        ).fetchall()
    return {r["area_key"]: dict(r) for r in rows}


def schools(data_dir: Path) -> list[dict]:
    with connect(data_dir) as conn:
        rows = conn.execute(
            "SELECT id, name, priority, ofsted_band, area_keywords_csv "
            "FROM schools ORDER BY priority, name"
        ).fetchall()
    return [dict(r) for r in rows]


def insert_snapshot(data_dir: Path, snapshot: dict) -> None:
    with connect(data_dir) as conn:
        conn.execute(
            """
            INSERT INTO scored_snapshots(
                listing_id, scored_at_utc, total_score, budget_score, home_fit_score,
                school_score, station_score, community_score, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot["listing_id"],
                snapshot["scored_at_utc"],
                snapshot["total_score"],
                snapshot["budget_score"],
                snapshot["home_fit_score"],
                snapshot["school_score"],
                snapshot["station_score"],
                snapshot["community_score"],
                snapshot["notes"],
            ),
        )
        conn.commit()


def latest_shortlist(data_dir: Path, limit: int = 40) -> list[dict]:
    with connect(data_dir) as conn:
        rows = conn.execute(
            """
            SELECT
                l.id, l.source, l.external_id, l.url, l.title, l.address, l.area_key,
                l.price_gbp, l.beds, l.property_type, l.station_distance_miles,
                l.move_in_ready_hint, l.description, l.first_seen_utc, l.last_seen_utc, l.is_active,
                s.total_score, s.budget_score, s.home_fit_score, s.school_score,
                s.station_score AS snap_station_score, s.community_score, s.notes, s.scored_at_utc
            FROM listings l
            JOIN scored_snapshots s ON s.listing_id=l.id
            JOIN (
                SELECT listing_id, MAX(scored_at_utc) AS max_scored
                FROM scored_snapshots
                GROUP BY listing_id
            ) last ON last.listing_id=s.listing_id AND last.max_scored=s.scored_at_utc
            WHERE l.is_active=1
            ORDER BY s.total_score DESC, l.price_gbp ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]
