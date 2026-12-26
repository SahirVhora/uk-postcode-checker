from __future__ import annotations
import re
from .postcode_client import lookup_postcode

UK_POSTCODE_RE = re.compile(r'[A-Z]{1,2}\d{1,2}[A-Z]?\s*\d[A-Z]{2}', re.IGNORECASE)

def extract_postcode(text: str) -> str | None:
    """Extract first UK postcode from a string like address or title."""
    m = UK_POSTCODE_RE.search(text)
    return m.group(0).strip() if m else None

def enrich_listing(listing: dict) -> dict:
    """Add lat/lon and area metadata to a listing dict using postcodes.io.
    Returns enriched copy; original is not modified.
    Safe to call - returns listing unchanged if no postcode found or API fails."""
    enriched = dict(listing)
    if enriched.get('latitude') and enriched.get('longitude'):
        return enriched  # already enriched
    address = listing.get('address', '') + ' ' + listing.get('title', '')
    postcode = extract_postcode(address)
    if not postcode:
        return enriched
    geo = lookup_postcode(postcode)
    if geo:
        enriched.update(geo)
    return enriched
