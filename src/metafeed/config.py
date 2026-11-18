"""Settings from environment variables. Secrets are read here only and never logged."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    mongo_uri: str
    mongo_db: str
    llm_base_url: str | None
    llm_api_key: str | None
    llm_model: str
    llm_price_in_per_mtok: float
    llm_price_out_per_mtok: float
    run_budget_usd: float
    refresh_minutes: int
    worker_interval_hours: float
    judge_top_n: int
    feed_cap: int
    window_hours: int
    dedupe_threshold: float
    user_agent: str
    llm_reasoning_effort: str | None = None
    outside_max: int = 5
    fetch_catalog: bool = True
    usso_base_url: str = "https://sso.getmirza.ir"
    auth_fake_user: str | None = None
    env: str = "development"
    web_dist: str = "/app/web/dist"
    user_call_budget_usd: float = 0.01
    user_calls_per_day: int = 30
    library_base_url: str = ""

    @property
    def real_llm(self) -> bool:
        return bool(self.llm_base_url and self.llm_api_key)

    def validate(self) -> None:
        """A real LLM without prices would make the budget guard blind; refuse to start."""
        if self.real_llm and (self.llm_price_in_per_mtok <= 0 or self.llm_price_out_per_mtok <= 0):
            raise ValueError(
                "METAFEED_LLM_PRICE_IN_PER_MTOK and METAFEED_LLM_PRICE_OUT_PER_MTOK must be "
                "positive when a real LLM is configured (the budget guard needs them)"
            )
        if self.run_budget_usd <= 0:
            raise ValueError("METAFEED_RUN_BUDGET_USD must be positive")
        if self.auth_fake_user and self.env == "production":
            raise ValueError("METAFEED_AUTH_FAKE_USER must not be set when METAFEED_ENV=production")

    def __repr__(self) -> str:  # keep the API key out of logs and tracebacks
        return f"Settings(mongo_db={self.mongo_db!r}, llm_model={self.llm_model!r})"


def load_settings(env: dict[str, str] | None = None) -> Settings:
    e = os.environ if env is None else env
    return Settings(
        mongo_uri=e.get("METAFEED_MONGO_URI", "mongodb://localhost:27017"),
        mongo_db=e.get("METAFEED_MONGO_DB", "metafeed"),
        llm_base_url=e.get("METAFEED_LLM_BASE_URL") or None,
        llm_api_key=e.get("METAFEED_LLM_API_KEY") or None,
        llm_model=e.get("METAFEED_LLM_MODEL", "cheap-model"),
        llm_price_in_per_mtok=float(e.get("METAFEED_LLM_PRICE_IN_PER_MTOK", "0")),
        llm_price_out_per_mtok=float(e.get("METAFEED_LLM_PRICE_OUT_PER_MTOK", "0")),
        run_budget_usd=float(e.get("METAFEED_RUN_BUDGET_USD", "0.20")),
        refresh_minutes=int(e.get("METAFEED_REFRESH_MINUTES", "360")),
        worker_interval_hours=float(e.get("METAFEED_WORKER_INTERVAL_HOURS", "6")),
        judge_top_n=int(e.get("METAFEED_JUDGE_TOP_N", "30")),
        feed_cap=int(e.get("METAFEED_FEED_CAP", "15")),
        window_hours=int(e.get("METAFEED_WINDOW_HOURS", "36")),
        dedupe_threshold=float(e.get("METAFEED_DEDUPE_THRESHOLD", "0.5")),
        llm_reasoning_effort=e.get("METAFEED_LLM_REASONING_EFFORT") or None,
        outside_max=int(e.get("METAFEED_OUTSIDE_MAX", "5")),
        fetch_catalog=e.get("METAFEED_FETCH_CATALOG", "1") not in ("0", "false", "no"),
        usso_base_url=(e.get("METAFEED_USSO_BASE_URL") or "https://sso.getmirza.ir").rstrip("/"),
        auth_fake_user=e.get("METAFEED_AUTH_FAKE_USER") or None,
        env=e.get("METAFEED_ENV", "development"),
        web_dist=e.get("METAFEED_WEB_DIST") or "/app/web/dist",
        user_call_budget_usd=float(e.get("METAFEED_USER_CALL_BUDGET_USD", "0.01")),
        user_calls_per_day=int(e.get("METAFEED_USER_CALLS_PER_DAY", "30")),
        library_base_url=(e.get("METAFEED_LIBRARY_BASE_URL") or "").strip().rstrip("/"),
        user_agent=e.get(
            "METAFEED_USER_AGENT",
            "metafeed/0.2 (feed reader; +https://github.com/getmirza/metafeed)",
        ),
    )
