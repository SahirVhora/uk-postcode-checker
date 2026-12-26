from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from urllib.request import Request, urlopen


USER_AGENT = "Mozilla/5.0 (compatible; HouseHunterUK/1.0)"


def _fetch_text(url: str) -> str:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _extract_jsonld_blocks(html: str) -> list[dict]:
    blocks = re.findall(
        r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    out = []
    for block in blocks:
        try:
            parsed = json.loads(block.strip())
            if isinstance(parsed, dict):
                out.append(parsed)
            elif isinstance(parsed, list):
                out.extend([x for x in parsed if isinstance(x, dict)])
        except Exception as e:
            logger.debug("JSON-LD parse skipped: %s", e)
            continue
    return out


def _to_area_key(text: str | None) -> str | None:
    if not text:
        return None
    t = text.lower()
    candidates = [
        "shirley",
        "solihull",
        "monkspath",
        "knowle",
        "dorridge",
        "hall green",
    ]
    for c in candidates:
        if c in t:
            return c
    return None


def _move_in_hint(text: str | None) -> int:
    if not text:
        return 0
    t = text.lower()
    good = [
        "ready to move",
        "move in ready",
        "refurbished",
        "modern kitchen",
        "recently renovated",
    ]
    bad = [
        "requires modernisation",
        "renovation project",
        "in need of updating",
        "cash buyers only",
    ]
    score = 0
    if any(x in t for x in good):
        score += 1
    if any(x in t for x in bad):
        score -= 1
    return 1 if score > 0 else 0


def _parse_price(value: str | int | float | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    digits = re.sub(r"[^\d]", "", value)
    return int(digits) if digits else None


def _parse_beds(text: str | None) -> int | None:
    if not text:
        return None
    m = re.search(r"(\d+)\s*bed", text.lower())
    if m:
        return int(m.group(1))
    return None


def _extract_property_candidates(source: str, html: str, search_url: str) -> list[dict]:
    seen_at = datetime.now(timezone.utc).isoformat()
    blocks = _extract_jsonld_blocks(html)
    items: list[dict] = []

    for b in blocks:
        typ = str(b.get("@type", "")).lower()
        if "residence" not in typ and "house" not in typ and "product" not in typ:
            continue

        url = b.get("url") or search_url
        title = b.get("name") or b.get("description") or "Property listing"
        description = b.get("description") or ""
        address = ""
        addr = b.get("address")
        if isinstance(addr, dict):
            address = " ".join(
                [str(v) for v in addr.values() if isinstance(v, (str, int, float))]
            ).strip()

        offers = b.get("offers", {})
        if isinstance(offers, list):
            offers = offers[0] if offers else {}
        price = _parse_price(offers.get("price") if isinstance(offers, dict) else None)
        beds = _parse_beds(title) or _parse_beds(description)
        prop_type = (
            "detached"
            if "detached" in (title + " " + description).lower()
            else (
                "semi-detached"
                if "semi" in (title + " " + description).lower()
                else None
            )
        )
        external_id = re.sub(r"\W+", "-", url.lower())[:120]

        items.append(
            {
                "source": source,
                "external_id": external_id,
                "url": url,
                "title": title,
                "address": address,
                "area_key": _to_area_key(f"{address} {title} {description}"),
                "price_gbp": price,
                "beds": beds,
                "property_type": prop_type,
                "station_distance_miles": None,
                "move_in_ready_hint": _move_in_hint(f"{title} {description}"),
                "description": description,
                "seen_at_utc": seen_at,
            }
        )
    return items


def fetch_rightmove(search_url: str) -> list[dict]:
    if not search_url.strip():
        return []
    html = _fetch_text(search_url)
    return _extract_property_candidates("rightmove", html, search_url)


def fetch_zoopla(search_url: str) -> list[dict]:
    if not search_url.strip():
        return []
    html = _fetch_text(search_url)
    return _extract_property_candidates("zoopla", html, search_url)
