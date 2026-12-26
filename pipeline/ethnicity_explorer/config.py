from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HouseHunterSettings:
    data_dir: Path = Path(os.getenv("HOUSE_HUNTER_DATA_DIR", "house_data"))
    max_price_gbp: int = int(os.getenv("HOUSE_HUNTER_MAX_PRICE_GBP", "525000"))
    refresh_minutes: int = int(os.getenv("HOUSE_HUNTER_REFRESH_MINUTES", "60"))
    rightmove_search_url: str = os.getenv("RIGHTMOVE_SEARCH_URL", "")
    zoopla_search_url: str = os.getenv("ZOOPLA_SEARCH_URL", "")
    community_weight: float = float(os.getenv("HOUSE_HUNTER_COMMUNITY_WEIGHT", "1.0"))

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

