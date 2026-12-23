"""Settings. They all come from environment variables, so the same build runs anywhere."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name, default):
    return field(default_factory=lambda: os.environ.get(name, default))


@dataclass
class Settings:
    database_url: str = _env("DATABASE_URL", "sqlite:///data/vetri.db")
    mode: str = _env("VETRI_MODE", "auto")  # live, samples, or auto (live if Google login works)
    project: str = _env("GOOGLE_CLOUD_PROJECT", "")
    location: str = _env("VETRI_LOCATION", "global")
    model: str = _env("VETRI_MODEL", "gemini-3.8-flash")
    password: str = _env("VETRI_PASSWORD", "")  # staff password; required when others can reach the server
    secret: str = _env("VETRI_SECRET", "")      # signs login cookies; share it between servers
    secure_cookie: bool = field(default_factory=lambda: os.environ.get("VETRI_SECURE_COOKIE", "") == "1")
    workers: int = field(default_factory=lambda: int(os.environ.get("VETRI_WORKERS", "4")))
    sample_delay: float = 0.9
