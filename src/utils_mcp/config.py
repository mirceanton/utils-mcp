"""Environment-based configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class Settings:
    default_timezone: str = "Europe/Bucharest"
    host: str = "0.0.0.0"
    port: int = 8080


def load_settings() -> Settings:
    """Load settings and validate the configured IANA timezone."""
    timezone = os.environ.get("DEFAULT_TIMEZONE", "Europe/Bucharest")
    try:
        ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(
            f"DEFAULT_TIMEZONE must be a valid IANA timezone, e.g. Europe/Bucharest; got {timezone!r}."
        ) from None
    try:
        port = int(os.environ.get("PORT", "8080"))
    except ValueError:
        raise ValueError("PORT must be an integer.") from None
    if not 1 <= port <= 65535:
        raise ValueError("PORT must be between 1 and 65535.")
    return Settings(timezone, os.environ.get("HOST", "0.0.0.0"), port)
