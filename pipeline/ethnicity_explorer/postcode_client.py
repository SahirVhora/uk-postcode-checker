from __future__ import annotations
import json
from urllib.request import urlopen
from urllib.error import URLError


def lookup_postcode(postcode: str) -> dict | None:
    """Fetch lat/lon, admin district, parliamentary constituency from postcodes.io.
    Returns dict with keys: latitude, longitude, admin_district, parliamentary_constituency
    or None on failure."""
    clean = postcode.replace(" ", "").upper()
    url = f"https://api.postcodes.io/postcodes/{clean}"
    try:
        with urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read().decode())
        if data.get("status") == 200:
            result = data["result"]
            return {
                "latitude": result.get("latitude"),
                "longitude": result.get("longitude"),
                "admin_district": result.get("admin_district"),
                "parliamentary_constituency": result.get("parliamentary_constituency"),
            }
    except (URLError, Exception) as e:
        logger.warning("Postcode lookup failed for %s: %s", postcode, e)
    return None


def bulk_lookup_postcodes(postcodes: list[str]) -> dict[str, dict]:
    """Bulk lookup postcodes in chunks of 100. Returns dict keyed by original postcode."""
    if not postcodes:
        return {}
    import urllib.request

    out = {}
    for i in range(0, len(postcodes), 100):
        chunk = postcodes[i : i + 100]
        url = "https://api.postcodes.io/postcodes"
        payload = json.dumps({"postcodes": chunk}).encode()
        try:
            req = urllib.request.Request(
                url, data=payload, headers={"Content-Type": "application/json"}
            )
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode())
            for item in data.get("result", []):
                query = item.get("query", "")
                result = item.get("result")
                if result:
                    out[query] = {
                        "latitude": result.get("latitude"),
                        "longitude": result.get("longitude"),
                        "admin_district": result.get("admin_district"),
                        "parliamentary_constituency": result.get(
                            "parliamentary_constituency"
                        ),
                    }
        except Exception as e:
            logger.warning("Bulk postcode lookup failed: %s", e)
    return out
