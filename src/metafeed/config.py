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
        judge_top_n=int(e.get("METAFEED_JUDGE_TOP_N", "10")),
        feed_cap=int(e.get("METAFEED_FEED_CAP", "15")),
        window_hours=int(e.get("METAFEED_WINDOW_HOURS", "36")),
        dedupe_threshold=float(e.get("METAFEED_DEDUPE_THRESHOLD", "0.5")),
        user_agent=e.get(
            "METAFEED_USER_AGENT",
            "metafeed/0.1 (personal feed reader; +https://github.com/getmirza/metafeed)",
        ),
    )
