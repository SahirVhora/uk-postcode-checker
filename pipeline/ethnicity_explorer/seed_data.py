from __future__ import annotations

TARGET_SCHOOLS = [
    {
        "name": "Tudor Grange Academy Solihull",
        "priority": 1,
        "ofsted_band": "outstanding_or_high",
        "area_keywords": ["solihull", "shirley", "monkspath"],
    },
    {
        "name": "Alderbrook School",
        "priority": 2,
        "ofsted_band": "good_or_better",
        "area_keywords": ["solihull", "shirley", "monkspath"],
    },
    {
        "name": "Arden Academy",
        "priority": 2,
        "ofsted_band": "good_or_better",
        "area_keywords": ["knowle", "dorridge", "solihull"],
    },
]

# Local area profile seed. Asian percentages are approximate placeholders for initial ranking,
# and should be replaced by your preferred ONS 2021 census geography once you finalize output.
AREA_PROFILES = [
    {"area_key": "shirley", "asian_pct_2021": 24.0, "family_score": 8.3, "station_score": 7.8},
    {"area_key": "solihull", "asian_pct_2021": 20.0, "family_score": 8.9, "station_score": 8.8},
    {"area_key": "monkspath", "asian_pct_2021": 18.0, "family_score": 8.7, "station_score": 7.1},
    {"area_key": "knowle", "asian_pct_2021": 8.0, "family_score": 8.5, "station_score": 8.4},
    {"area_key": "dorridge", "asian_pct_2021": 7.0, "family_score": 8.4, "station_score": 8.5},
    {"area_key": "hall_green", "asian_pct_2021": 32.0, "family_score": 7.2, "station_score": 7.6},
]

DEMO_LISTINGS = [
    {
        "source": "demo",
        "external_id": "demo-solihull-1",
        "url": "https://example.com/demo-solihull-1",
        "title": "4 bed detached house near Solihull station",
        "address": "Solihull, B91",
        "area_key": "solihull",
        "price_gbp": 515000,
        "beds": 4,
        "property_type": "detached",
        "station_distance_miles": 0.7,
        "move_in_ready_hint": 1,
        "description": "Modern finish, ready to move in.",
    },
    {
        "source": "demo",
        "external_id": "demo-shirley-1",
        "url": "https://example.com/demo-shirley-1",
        "title": "3 bed semi-detached family home in Shirley",
        "address": "Shirley, B90",
        "area_key": "shirley",
        "price_gbp": 469950,
        "beds": 3,
        "property_type": "semi-detached",
        "station_distance_miles": 1.1,
        "move_in_ready_hint": 1,
        "description": "Recently refurbished kitchen and bathrooms.",
    },
    {
        "source": "demo",
        "external_id": "demo-knowle-1",
        "url": "https://example.com/demo-knowle-1",
        "title": "4 bed detached property in Knowle",
        "address": "Knowle, B93",
        "area_key": "knowle",
        "price_gbp": 540000,
        "beds": 4,
        "property_type": "detached",
        "station_distance_miles": 1.8,
        "move_in_ready_hint": 0,
        "description": "Spacious home, minor updating required.",
    },
]
