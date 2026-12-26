from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import HouseHunterSettings
from .ethnicity import build_json_from_default_csv, import_ethnicity_csv, write_demo_csv
from .ons_ethnicity_live import debug_fetch_columns, download_full_ethnicity_2021, fetch_and_cache_ethnicity
from .pipeline import (
    build_dashboard_json,
    export_excel,
    ingest_once,
    initialize,
    run_hourly,
    score_active_listings,
    seed_demo_data,
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Shirley/Solihull house hunter app")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    sub.add_parser("ingest-once")
    sub.add_parser("score")
    sub.add_parser("refresh-once")
    sub.add_parser("demo-seed")
    sub.add_parser("dashboard")
    sub.add_parser("ethnicity-seed-demo")
    sub.add_parser("ethnicity-build-json")
    imp = sub.add_parser("ethnicity-import-csv")
    imp.add_argument("--file", required=True, help="CSV path with columns: postcode,total_population,white,asian,black,mixed,other")
    live = sub.add_parser("ethnicity-fetch-ons")
    live.add_argument("--postcode", required=True, help="UK postcode (e.g. B90 3AA)")
    dbg = sub.add_parser("ethnicity-debug-ons")
    dbg.add_argument("--postcode", required=True, help="UK postcode (e.g. B90 3AA)")
    sub.add_parser("ethnicity-download-2021")
    x = sub.add_parser("excel")
    x.add_argument("--out", default=None)
    h = sub.add_parser("hourly")
    h.add_argument("--minutes", type=int, default=None)
    w = sub.add_parser("serve-web")
    w.add_argument("--port", type=int, default=8080)
    return p


def _serve_web(port: int, settings: HouseHunterSettings) -> None:
    import http.server
    import os
    import socketserver

    ALLOWED_EXTENSIONS = {".html", ".css", ".js", ".json", ".png", ".ico", ".svg", ".woff", ".woff2"}

    class SafeHTTPHandler(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/api/ethnicity":
                q = parse_qs(parsed.query).get("postcode", [""])[0].strip()
                if not q:
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "postcode query param is required"}).encode("utf-8"))
                    return
                try:
                    row, _ = fetch_and_cache_ethnicity(settings.data_dir, q)
                    body = {"ok": True, "row": row}
                    self.send_response(200)
                except Exception as exc:
                    body = {"ok": False, "error": str(exc)}
                    self.send_response(502)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(body).encode("utf-8"))
                return
            # Block access to .db and other non-allowed file types
            path = self.path.split("?")[0].split("#")[0]
            ext = os.path.splitext(path)[1].lower()
            if ext not in ALLOWED_EXTENSIONS:
                self.send_error(403, "Access denied")
                return
            super().do_GET()

    with socketserver.TCPServer(("", port), SafeHTTPHandler) as httpd:
        print(f"Serving web on http://localhost:{port}/house_hunter_uk/web/index.html")
        httpd.serve_forever()


def main() -> None:
    args = build_parser().parse_args()
    settings = HouseHunterSettings()
    settings.ensure_dirs()

    if args.cmd == "init":
        initialize(settings)
        print(f"Initialized database in {settings.data_dir}")
        return

    if args.cmd == "ingest-once":
        result = ingest_once(settings)
        print(f"Ingest complete: {result['counts']} | warnings={len(result['warnings'])} | errors={len(result['errors'])}")
        for w in result["warnings"]:
            print(f"- warning: {w}")
        for e in result["errors"]:
            print(f"- error: {e}")
        return

    if args.cmd == "score":
        n = score_active_listings(settings)
        print(f"Scored active listings: {n}")
        return

    if args.cmd == "refresh-once":
        result = ingest_once(settings)
        n = score_active_listings(settings)
        path = build_dashboard_json(settings)
        print(
            f"Refresh complete | ingest={result['counts']} | scored={n} | dashboard={path} "
            f"| warnings={len(result['warnings'])} | errors={len(result['errors'])}"
        )
        for w in result["warnings"]:
            print(f"- warning: {w}")
        for e in result["errors"]:
            print(f"- error: {e}")
        return

    if args.cmd == "demo-seed":
        n = seed_demo_data(settings)
        scored = score_active_listings(settings)
        path = build_dashboard_json(settings)
        print(f"Demo seeded={n}, scored={scored}, dashboard={path}")
        return

    if args.cmd == "dashboard":
        path = build_dashboard_json(settings)
        print(f"Wrote dashboard: {path}")
        return

    if args.cmd == "ethnicity-seed-demo":
        path = write_demo_csv(settings.data_dir)
        json_path, row_count = build_json_from_default_csv(settings.data_dir)
        print(f"Wrote demo CSV: {path}")
        print(f"Wrote ethnicity JSON: {json_path} | rows={row_count}")
        return

    if args.cmd == "ethnicity-build-json":
        json_path, row_count = build_json_from_default_csv(settings.data_dir)
        print(f"Wrote ethnicity JSON: {json_path} | rows={row_count}")
        return

    if args.cmd == "ethnicity-import-csv":
        csv_file = Path(args.file)
        if not csv_file.exists():
            print(f"CSV not found: {csv_file}")
            return
        json_path, row_count = import_ethnicity_csv(csv_file, settings.data_dir)
        print(f"Imported CSV and wrote JSON: {json_path} | rows={row_count}")
        return

    if args.cmd == "ethnicity-fetch-ons":
        try:
            row, path = fetch_and_cache_ethnicity(settings.data_dir, args.postcode)
        except Exception as exc:
            print(f"Failed live ONS fetch: {exc}")
            return
        print(
            f"Fetched {row['postcode']} from real source | total_population={row['total_population']} | "
            f"geography={row.get('geography_code','')} | cache={path}"
        )
        return

    if args.cmd == "ethnicity-debug-ons":
        try:
            info = debug_fetch_columns(args.postcode)
        except Exception as exc:
            print(f"Debug fetch failed: {exc}")
            return
        print(f"postcode={info['postcode']} geography={info['geography_code']} rows={info['row_count']}")
        print(f"columns={info['columns']}")
        print("sample_rows:")
        for r in info["sample_rows"]:
            print(r)
        return

    if args.cmd == "ethnicity-download-2021":
        try:
            stats = download_full_ethnicity_2021(settings.data_dir)
        except Exception as exc:
            print(f"Full download failed: {exc}")
            return
        print(
            f"Loaded full 2021 ethnicity DB: geographies={stats['geographies_loaded']} "
            f"updated_at={stats['updated_at_utc']}"
        )
        return

    if args.cmd == "excel":
        if args.out:
            out = Path(args.out)
        else:
            out = settings.data_dir / f"shortlist_{date.today().isoformat()}.xlsx"
        try:
            written = export_excel(settings, out)
        except RuntimeError as exc:
            print(str(exc))
            return
        print(f"Wrote Excel: {written}")
        return

    if args.cmd == "hourly":
        if args.minutes is not None:
            object.__setattr__(settings, "refresh_minutes", int(args.minutes))
        run_hourly(settings)
        return

    if args.cmd == "serve-web":
        _serve_web(args.port, settings)
        return


if __name__ == "__main__":
    main()
