from __future__ import annotations

import os
from dataclasses import dataclass


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    orchestrator_base_url: str
    orchestrator_api_key: str
    control_center_password: str
    session_secret: str
    tasks_db_path: str
    background_workers: int = 2
    orchestrator_timeout_seconds: float = 600.0
    cookie_secure: bool = True
    session_max_age_seconds: int = 43_200

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            orchestrator_base_url=os.getenv(
                "ORCHESTRATOR_BASE_URL",
                "https://copilot-claude-orchestrator.onrender.com",
            ).rstrip("/"),
            orchestrator_api_key=os.getenv("ORCHESTRATOR_API_KEY", ""),
            control_center_password=os.getenv("CONTROL_CENTER_PASSWORD", ""),
            session_secret=os.getenv("SESSION_SECRET", ""),
            tasks_db_path=os.getenv("TASKS_DB_PATH", "/tmp/control-center.db"),
            background_workers=max(0, int(os.getenv("BACKGROUND_WORKERS", "2"))),
            orchestrator_timeout_seconds=float(
                os.getenv("ORCHESTRATOR_TIMEOUT_SECONDS", "600")
            ),
            cookie_secure=_bool_env("COOKIE_SECURE", True),
            session_max_age_seconds=int(
                os.getenv("SESSION_MAX_AGE_SECONDS", "43200")
            ),
        )

    def configuration_errors(self) -> list[str]:
        errors: list[str] = []
        if not self.orchestrator_api_key:
            errors.append("ORCHESTRATOR_API_KEY is not set")
        if not self.control_center_password:
            errors.append("CONTROL_CENTER_PASSWORD is not set")
        if len(self.session_secret) < 32:
            errors.append("SESSION_SECRET must contain at least 32 characters")
        return errors
