from __future__ import annotations


def _clamp(x: float, low: float = 0.0, high: float = 10.0) -> float:
    return max(low, min(high, x))


def score_community(profile: dict | None, community_weight: float = 1.0) -> float:
    """Community fit score based on personal demographic preference data (ONS 2021 Census).
    This reflects the user's own stated preference - it is not a ranking or evaluation
    of any community. The metric and weight are fully configurable in HouseHunterSettings.
    To disable, set community_weight=0 in your config."""
    if not profile:
        return 5.0
    asian = float(profile.get("asian_pct_2021", 0))
    family = float(profile.get("family_score", 6))
    raw = _clamp((asian / 4.0) + (family / 2.0))
    # Scale by community_weight (1.0 = full effect, 0.0 = neutral midpoint 5.0)
    return raw * community_weight + 5.0 * (1.0 - community_weight)


def score_listing(
    listing: dict,
    area_profiles: dict[str, dict],
    schools: list[dict],
    max_price_gbp: int,
    community_weight: float = 1.0,
) -> dict:
    price = listing.get("price_gbp") or 0
    beds = listing.get("beds") or 0
    prop_type = (listing.get("property_type") or "").lower()
    area_key = listing.get("area_key") or ""
    station_miles = listing.get("station_distance_miles")

    if price <= 0:
        budget_score = 1.0
    elif price <= max_price_gbp:
        budget_score = 10.0 - (price / max_price_gbp) * 2.5
    else:
        overshoot = (price - max_price_gbp) / max_price_gbp
        budget_score = 5.0 - overshoot * 20.0
    budget_score = _clamp(budget_score)

    home_fit = 0.0
    if beds in (3, 4):
        home_fit += 5.0
    elif beds > 0:
        home_fit += 2.5
    if "detached" in prop_type:
        home_fit += 3.0
    elif "semi" in prop_type:
        home_fit += 2.6
    home_fit += 2.0 if listing.get("move_in_ready_hint") else 0.5
    home_fit_score = _clamp(home_fit)

    school_score = 3.0
    area_text = f"{listing.get('address','')} {listing.get('title','')} {listing.get('description','')}".lower()
    for s in schools:
        keywords = (s.get("area_keywords_csv") or "").split(",")
        if any(k.strip() and k.strip() in area_text for k in keywords):
            school_score = max(school_score, 10.0 - (s["priority"] - 1) * 2.5)
    school_score = _clamp(school_score)

    if station_miles is None:
        station_score = 5.5
    elif station_miles <= 0.6:
        station_score = 9.5
    elif station_miles <= 1.2:
        station_score = 8.0
    elif station_miles <= 2.0:
        station_score = 6.5
    else:
        station_score = 4.5

    profile = area_profiles.get(area_key)
    community_score = score_community(profile, community_weight=community_weight)

    total = (
        budget_score * 0.28
        + home_fit_score * 0.25
        + school_score * 0.24
        + station_score * 0.13
        + community_score * 0.10
    ) * 10.0

    notes = []
    if price and price > max_price_gbp:
        notes.append("Over budget")
    if beds not in (3, 4):
        notes.append("Beds not ideal")
    if not listing.get("move_in_ready_hint"):
        notes.append("Move-in-ready unclear")
    return {
        "total_score": round(_clamp(total, 0, 100), 2),
        "budget_score": round(budget_score, 2),
        "home_fit_score": round(home_fit_score, 2),
        "school_score": round(school_score, 2),
        "station_score": round(station_score, 2),
        "community_score": round(community_score, 2),
        "notes": "; ".join(notes) if notes else "Strong fit",
    }
