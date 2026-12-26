"""Runtime configuration, read from the environment with local defaults."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    db_path: Path
    freshness_threshold_hours: float = 48.0
    row_count_drop_threshold: float = 0.5  # fail if a mart shrinks by >50%

    @classmethod
    def from_env(cls, db_path: str | Path | None = None) -> "Settings":
        resolved = Path(
            db_path
            or os.environ.get("ANALYTICS_DB_PATH")
            or PROJECT_ROOT / "data" / "analytics.db"
        )
        return cls(
            db_path=resolved,
            freshness_threshold_hours=float(
                os.environ.get("ANALYTICS_FRESHNESS_HOURS", "48")
            ),
        )
