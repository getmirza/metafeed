"""Command line: catalog and projects, run the pipeline once or as a worker, react, show, export."""

from __future__ import annotations

import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import typer

from metafeed.config import Settings, load_settings
from metafeed.db import acquire_lock, connect, ensure_indexes, release_lock
from metafeed.export import feed_markdown
from metafeed.fetch import Fetcher
from metafeed.llm import LLM, Budget, BudgetedLLM, FakeLLM, OpenAICompatibleLLM
from metafeed.log import log_event
from metafeed.projects import (
    ProjectError,
    add_source,
    load_catalog,
    load_projects,
    migrate_profiles,
    react,
)
from metafeed.stages import day_key, refresh_cluster, run_pipeline

app = typer.Typer(help="Metafeed: an RSS feed reader with project feeds.", no_args_is_help=True)
catalog_app = typer.Typer(help="The curated source catalog users pick from.")
projects_app = typer.Typer(help="Users' projects and their sources.")
app.add_typer(catalog_app, name="catalog")
app.add_typer(projects_app, name="projects")

LOCK_TTL = timedelta(hours=2)
SEED_DIR = Path(__file__).resolve().parents[2] / "seeds"


def build_llm(settings: Settings) -> LLM:
    """OpenAI-compatible gateway when configured; otherwise the fake, which the job record names."""
    if settings.real_llm:
        return OpenAICompatibleLLM(
            settings.llm_base_url,
            settings.llm_api_key,
            settings.llm_model,
            settings.llm_price_in_per_mtok,
            settings.llm_price_out_per_mtok,
            reasoning_effort=settings.llm_reasoning_effort,
        )
    return FakeLLM()


def call_recorder(db):
    """Store one document per LLM attempt: model, tokens, cost, latency. Never the prompt text."""

    def record(fields: dict) -> None:
        db.llm_calls.insert_one({**fields, "at": datetime.now(UTC)})

    return record


def _db(settings: Settings):
    db = connect(settings)
    ensure_indexes(db)
    return db


def _run_once(settings: Settings, project_ids: list[str] | None) -> int:
    settings.validate()
    db = _db(settings)
    now = datetime.now(UTC)
    trace_id = f"run-{uuid.uuid4().hex[:12]}"
    if not acquire_lock(db, trace_id, now, LOCK_TTL):
        log_event(trace_id, "run", "skipped_locked")
        return 2
    try:
        llm = BudgetedLLM(
            build_llm(settings), Budget(settings.run_budget_usd), recorder=call_recorder(db)
        )
        with httpx.Client(headers={"Accept": "*/*"}) as client:
            fetcher = Fetcher(
                client,
                settings.user_agent,
                host_min_interval={"rss.arxiv.org": 3.0, "export.arxiv.org": 3.0},
            )
            job = run_pipeline(db, settings, fetcher, llm, trace_id, now, project_ids)
        typer.echo(
            f"{trace_id} {job['status']} {job['duration_s']}s llm={job['llm_model']} "
            f"calls={job['llm_calls']} spent_usd={job['llm_spent_usd']}"
        )
        return 0 if job["status"] == "ok" else 1
    finally:
        release_lock(db, trace_id)


@app.command()
def run(
    project: list[str] = typer.Option(None, "--project", help="Project id; repeat for several."),
    all_projects: bool = typer.Option(False, "--all", help="Run for every project."),
) -> None:
    """Run the pipeline once."""
    if not project and not all_projects:
        raise typer.BadParameter("give --project <id> or --all")
    settings = load_settings()
    if not all_projects:
        db = connect(settings)
        missing = [p for p in project if db.projects.count_documents({"_id": p}) == 0]
        if missing:
            raise typer.BadParameter(f"unknown project(s): {', '.join(missing)}")
    raise typer.Exit(_run_once(settings, None if all_projects else list(project)))


@app.command()
def worker() -> None:
    """Run forever: one pipeline run every METAFEED_WORKER_INTERVAL_HOURS. A failed run is logged and retried next cycle."""
    settings = load_settings()
    while True:
        try:
            code = _run_once(settings, None)
            log_event(None, "worker", "cycle_done", exit_code=code)
        except Exception as exc:  # noqa: BLE001  keep the worker alive, record the failure
            log_event(None, "worker", "cycle_error", error=f"{type(exc).__name__}: {exc}"[:300])
        time.sleep(settings.worker_interval_hours * 3600)


@app.command()
def show(
    project: str = typer.Option(..., "--project"),
    day: str | None = typer.Option(None, "--day", help="YYYY-MM-DD in Asia/Tehran; default today."),
) -> None:
    """Print a project's feed for one day."""
    db = connect(load_settings())
    day = day or day_key(datetime.now(UTC))
    entries = list(db.feed_entries.find({"project_id": project, "day": day}).sort([("score", -1)]))
    if not entries:
        typer.echo(f"No feed entries for {project} on {day}.")
        return
    for n, e in enumerate(entries, 1):
        tag = " [suggested from outside]" if e.get("outside") else ""
        typer.echo(f"{n}. {e['title']}  (score {e['score']:.2f}, story {e['cluster_id']}){tag}")
        typer.echo(f"   why: {e['why_fa']}")
        typer.echo(f"   summary ({e.get('summary_model')}): {e['summary']}")
        for link in e.get("links", []):
            typer.echo(f"   - {link['url']} ({link['source_id']})")


@app.command()
def export(
    project: str = typer.Option(..., "--project"),
    out: Path = typer.Option(..., "--out"),
    day: str | None = typer.Option(None, "--day"),
) -> None:
    """Write a project's feed for one day as Markdown (public content only)."""
    db = connect(load_settings())
    out.write_text(feed_markdown(db, project, day or day_key(datetime.now(UTC))), encoding="utf-8")
    typer.echo(f"wrote {out}")


@app.command(name="react")
def react_cmd(
    project: str = typer.Option(..., "--project"),
    story: str = typer.Option(..., "--story", help="Story (cluster) id from `show`."),
    kind: str = typer.Option(..., "--kind", help="add or reject"),
) -> None:
    """Add a story to the project's sources, or reject it ("not interested")."""
    db = _db(load_settings())
    try:
        react(db, project, story, kind, datetime.now(UTC))
    except ProjectError as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f"{kind} {story} in {project}")


@app.command()
def status(limit: int = typer.Option(5, "--limit")) -> None:
    """Summarise the last runs, their LLM cost, and failing sources."""
    db = connect(load_settings())
    for job in db.jobs.find({"kind": "run"}).sort("started_at", -1).limit(limit):
        typer.echo(
            f"{job['_id']}  {job.get('status')}  started {job.get('started_at')}  "
            f"{job.get('duration_s')}s  llm {job.get('llm_model')}  calls {job.get('llm_calls')}  "
            f"spent {job.get('llm_spent_usd')} (guard estimate {job.get('llm_estimated_usd')})"
        )
    for src in db.sources.find({"fail_count": {"$gt": 0}}):
        typer.echo(
            f"FAILING {src['_id']} fails={src['fail_count']} last_error={src.get('last_error')}"
        )
    for ps in db.project_sources.find({"kind": "item", "fail_count": {"$gt": 0}}):
        typer.echo(
            f"FAILING ARTICLE {ps['_id']} fails={ps['fail_count']} last_error={ps.get('last_error')}"
        )
    over = db.llm_calls.count_documents({"over_estimate": True})
    if over:
        typer.echo(f"WARNING {over} LLM calls cost more than the guard estimated: raise the prices")


@catalog_app.command("load")
def catalog_load(file: Path = typer.Option(SEED_DIR / "catalog.yaml", "--file")) -> None:
    """Upsert catalog feeds. Existing failure counters are kept."""
    db = _db(load_settings())
    typer.echo(f"loaded {load_catalog(db, file)} catalog sources")


@projects_app.command("load")
def projects_load(file: Path = typer.Option(SEED_DIR / "projects.yaml", "--file")) -> None:
    """Upsert users, projects and their sources from a YAML file (load the catalog first)."""
    db = _db(load_settings())
    try:
        count = load_projects(db, file, datetime.now(UTC))
    except ProjectError as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f"loaded {count} projects")


@projects_app.command("add-source")
def projects_add_source(
    project: str = typer.Option(..., "--project"),
    kind: str = typer.Option(..., "--kind", help="rss or item"),
    url: str = typer.Option(..., "--url"),
) -> None:
    """Add an RSS feed or one article to a project."""
    db = _db(load_settings())
    try:
        ps_id = add_source(db, project, kind, url, datetime.now(UTC))
    except ProjectError as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f"added {ps_id}")


@projects_app.command("migrate-profiles")
def projects_migrate(user: str = typer.Option("sample-user", "--user")) -> None:
    """One-off: turn step-1 profiles into projects owned by --user."""
    db = connect(load_settings())
    moved = migrate_profiles(db, user, datetime.now(UTC))
    ensure_indexes(db)
    stale = [c["_id"] for c in db.clusters.find({"fresh_at": {"$exists": False}}, {"_id": 1})]
    for cluster_id in stale:
        refresh_cluster(db, cluster_id)  # add display text and freshness to step-1 stories
    typer.echo(f"migrated {moved} profiles, refreshed {len(stale)} stories")


@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", "--host"),  # noqa: S104 - container; compose controls exposure
    port: int = typer.Option(8000, "--port"),
) -> None:
    """Run the HTTP API."""
    import uvicorn

    from metafeed.api.app import create_app

    settings = load_settings()
    api = create_app(settings, _db(settings))
    uvicorn.run(api, host=host, port=port, log_config=None, access_log=False)


def main() -> None:
    sys.exit(app())


if __name__ == "__main__":
    main()
