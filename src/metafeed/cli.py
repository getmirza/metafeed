"""Command line: load seeds, run the pipeline once or as a worker, show a feed, summarise status."""

from __future__ import annotations

import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import typer
import yaml

from metafeed.config import Settings, load_settings
from metafeed.db import acquire_lock, connect, ensure_indexes, release_lock
from metafeed.fetch import Fetcher
from metafeed.llm import LLM, Budget, BudgetedLLM, FakeLLM, OpenAICompatibleLLM
from metafeed.log import log_event
from metafeed.stages import day_key, run_pipeline

app = typer.Typer(help="Metafeed step 1: open-source feed pipeline.", no_args_is_help=True)
sources_app = typer.Typer(help="Manage sources.")
profiles_app = typer.Typer(help="Manage profiles.")
app.add_typer(sources_app, name="sources")
app.add_typer(profiles_app, name="profiles")

LOCK_TTL = timedelta(hours=2)
SEED_DIR = Path(__file__).resolve().parents[2] / "seeds"


def build_llm(settings: Settings) -> LLM:
    """OpenAI-compatible gateway when configured; otherwise the fake, which the job record names."""
    if settings.llm_base_url and settings.llm_api_key:
        return OpenAICompatibleLLM(
            settings.llm_base_url,
            settings.llm_api_key,
            settings.llm_model,
            settings.llm_price_in_per_mtok,
            settings.llm_price_out_per_mtok,
        )
    return FakeLLM()


def _run_once(
    settings: Settings, profile_ids: list[str] | None, source_ids: list[str] | None
) -> int:
    db = connect(settings)
    ensure_indexes(db)
    now = datetime.now(UTC)
    trace_id = f"run-{uuid.uuid4().hex[:12]}"
    if not acquire_lock(db, trace_id, now, LOCK_TTL):
        log_event(trace_id, "run", "skipped_locked")
        return 2
    try:
        base = build_llm(settings)
        budget = Budget(settings.run_budget_usd)
        llm = BudgetedLLM(base, budget)
        with httpx.Client(headers={"Accept": "*/*"}) as client:
            fetcher = Fetcher(
                client,
                settings.user_agent,
                host_min_interval={"export.arxiv.org": 3.0},
            )
            job = run_pipeline(db, settings, fetcher, llm, trace_id, now, profile_ids, source_ids)
        return 0 if job["status"] == "ok" else 1
    finally:
        release_lock(db, trace_id)


@app.command()
def run(
    profile: list[str] = typer.Option(None, "--profile", help="Profile id; repeat for several."),
    all_profiles: bool = typer.Option(False, "--all", help="Run for every profile."),
) -> None:
    """Run the pipeline once."""
    if not profile and not all_profiles:
        raise typer.BadParameter("give --profile <id> or --all")
    settings = load_settings()
    if not all_profiles:
        db = connect(settings)
        missing = [p for p in profile if db.profiles.count_documents({"_id": p}) == 0]
        if missing:
            raise typer.BadParameter(f"unknown profile(s): {', '.join(missing)}")
    raise typer.Exit(_run_once(settings, None if all_profiles else list(profile), None))


@app.command()
def worker() -> None:
    """Run forever: one pipeline run every METAFEED_WORKER_INTERVAL_HOURS. A failed run is logged and retried next cycle."""
    settings = load_settings()
    while True:
        try:
            code = _run_once(settings, None, None)
            log_event(None, "worker", "cycle_done", exit_code=code)
        except Exception as exc:  # noqa: BLE001  keep the worker alive, record the failure
            log_event(None, "worker", "cycle_error", error=f"{type(exc).__name__}: {exc}"[:300])
        time.sleep(settings.worker_interval_hours * 3600)


@app.command()
def show(
    profile: str = typer.Option(..., "--profile"),
    day: str | None = typer.Option(None, "--day", help="YYYY-MM-DD in Asia/Tehran; default today."),
) -> None:
    """Print a profile's feed for one day."""
    settings = load_settings()
    db = connect(settings)
    day = day or day_key(datetime.now(UTC))
    entries = list(db.feed_entries.find({"profile_id": profile, "day": day}).sort([("score", -1)]))
    if not entries:
        typer.echo(f"No feed entries for {profile} on {day}.")
        return
    for n, e in enumerate(entries, 1):
        typer.echo(f"{n}. {e['title']}  (score {e['score']:.2f})")
        typer.echo(f"   why: {e['why_fa']}")
        typer.echo(f"   summary ({e.get('summary_model')}): {e['summary']}")
        for link in e.get("links", []):
            typer.echo(f"   - {link['url']} ({link['source_id']})")


@app.command()
def status(limit: int = typer.Option(5, "--limit")) -> None:
    """Summarise the last runs and failing sources."""
    settings = load_settings()
    db = connect(settings)
    for job in db.jobs.find({"kind": "run"}).sort("started_at", -1).limit(limit):
        typer.echo(
            f"{job['_id']}  {job.get('status')}  started {job.get('started_at')}  llm {job.get('llm_model')}  spent {job.get('llm_spent_usd')}"
        )
    for src in db.sources.find({"fail_count": {"$gt": 0}}):
        typer.echo(
            f"FAILING {src['_id']} fails={src['fail_count']} last_error={src.get('last_error')}"
        )


@sources_app.command("load")
def sources_load(file: Path = typer.Option(SEED_DIR / "sources.yaml", "--file")) -> None:
    """Upsert sources from a YAML seed file. Existing failure counters are kept."""
    settings = load_settings()
    db = connect(settings)
    ensure_indexes(db)
    data = yaml.safe_load(file.read_text(encoding="utf-8"))
    for src in data["sources"]:
        doc = {k: v for k, v in src.items() if k != "id"}
        db.sources.update_one(
            {"_id": src["id"]},
            {
                "$set": doc,
                "$setOnInsert": {"fail_count": 0, "last_error": None, "last_attempt_at": None},
            },
            upsert=True,
        )
    typer.echo(f"loaded {len(data['sources'])} sources")


@profiles_app.command("load")
def profiles_load(file: Path = typer.Option(SEED_DIR / "profiles.yaml", "--file")) -> None:
    """Upsert profiles from a YAML file."""
    settings = load_settings()
    db = connect(settings)
    ensure_indexes(db)
    data = yaml.safe_load(file.read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    for prof in data["profiles"]:
        doc = {k: v for k, v in prof.items() if k != "id"}
        db.profiles.update_one(
            {"_id": prof["id"]},
            {"$set": {**doc, "updated_at": now}, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
    typer.echo(f"loaded {len(data['profiles'])} profiles")


def main() -> None:
    sys.exit(app())


if __name__ == "__main__":
    main()
