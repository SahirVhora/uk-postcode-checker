"""Check council map citations from the admissions seed without running the pipeline."""
import csv
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests

SEED = Path(__file__).resolve().parents[1] / "data/seed/admissions_history.csv"


def check_map(url, session):
    for _ in range(6):
        parts = urlsplit(url)
        if parts.scheme != "https" or not (parts.hostname or "").endswith(".gov.uk"):
            raise ValueError("expected an HTTPS council citation")
        if parts.path.rstrip("/").lower() in {"", "/home", "/homepage", "/index.html"}:
            raise ValueError("citation leads to a generic council homepage")
        with session.get(url, stream=True, allow_redirects=False, timeout=(5, 20)) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers["Location"])
                continue
            response.raise_for_status()
            if b"%PDF-" not in next(response.iter_content(1024), b""):
                raise ValueError("expected a catchment map PDF")
            return
    raise ValueError("too many redirects")


def main():
    with SEED.open(encoding="utf-8", newline="") as source:
        urls = sorted({row["source_url"] for row in csv.DictReader(source)
                       if row["entry_point"] == "catchment_map"})
    if not urls:
        raise SystemExit("No catchment map citations found.")
    failures = []
    with requests.Session() as session:
        for url in urls:
            try:
                check_map(url, session)
            except (requests.RequestException, ValueError) as error:
                failures.append(f"{url}: {error}")
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"Verified {len(urls)} council map PDF citations.")


if __name__ == "__main__":
    main()
