"""Stages 2-5 (normalise and dedupe, match, summarise, assemble) and the run orchestration."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from pymongo.database import Database

from metafeed.dedupe import assign_clusters, from_list, make_minhash, to_list
from metafeed.llm import BudgetExceeded, LLMError
from metafeed.log import log_event
from metafeed.text import content_hash, detect_lang, normalize_text, tokens

TEHRAN = ZoneInfo("Asia/Tehran")
STOPWORDS = frozenset(
    "و در از به با را که این آن های ها یک یا تا برای بر هم یه می یا the and of for in on to a an".split()
)
JUDGE_TEXT_CHARS = 1500


# ---------- stage 2: normalise and dedupe ----------


def normalize_stage(
    db: Database, now: datetime, dedupe_threshold: float, lookback_days: int = 7
) -> dict:
    pending = list(db.items.find({"normalized": False}).sort("fetched_at", 1))
    if not pending:
        return {"items_normalized": 0, "clusters_touched": 0}
    cutoff = now - timedelta(days=lookback_days)
    existing_docs = db.items.find(
        {"normalized": True, "cluster_id": {"$ne": None}, "fetched_at": {"$gte": cutoff}},
        {"cluster_id": 1, "signature": 1},
    )
    existing = [
        (d["_id"], d["cluster_id"], from_list(d["signature"]))
        for d in existing_docs
        if d.get("signature")
    ]
    new: list[tuple[str, object]] = []
    prepared: dict[str, dict] = {}
    for doc in pending:
        mh = make_minhash(doc["title"], doc["text"])
        prepared[doc["_id"]] = {
            "lang": detect_lang(f"{doc['title']} {doc['text']}"),
            "content_hash": content_hash(doc["text"] or doc["title"]),
            "signature": to_list(mh),
        }
        new.append((doc["_id"], mh))
    assignment = assign_clusters(new, existing, dedupe_threshold)
    for item_id_, cluster_id in assignment.items():
        db.items.update_one(
            {"_id": item_id_},
            {"$set": {**prepared[item_id_], "cluster_id": cluster_id, "normalized": True}},
        )
    touched = set(assignment.values())
    for cluster_id in touched:
        refresh_cluster(db, cluster_id)
    return {"items_normalized": len(assignment), "clusters_touched": len(touched)}


def refresh_cluster(db: Database, cluster_id: str) -> None:
    members = list(db.items.find({"cluster_id": cluster_id}).sort("published_at", 1))
    if not members:
        return
    first = min(members, key=lambda m: (m["published_at"] or m["fetched_at"], m["fetched_at"]))
    rep_text = normalize_text(f"{first['title']} {first['text']}")[:JUDGE_TEXT_CHARS]
    fetched = [m["fetched_at"] for m in members]
    sources = {m["source_id"] for m in members}
    db.clusters.update_one(
        {"_id": cluster_id},
        {
            "$set": {
                "title": first["title"],
                "rep_item_id": first["_id"],
                "rep_text_norm": rep_text,
                "member_ids": [m["_id"] for m in members],
                "links": [{"url": m["url"], "source_id": m["source_id"]} for m in members],
                "source_count": len(sources),
                "first_seen": min(fetched),
                "last_seen": max(fetched),
                "lang": first.get("lang"),
            },
            "$setOnInsert": {"summary": None, "summary_model": None},
        },
        upsert=True,
    )


# ---------- stage 3: match (prefilter, then LLM judge) ----------


@dataclass(frozen=True)
class Judgment:
    relevant: bool
    score: float
    why_fa: str


class JudgeParseError(LLMError):
    pass


def profile_terms(profile: dict) -> list[str]:
    """Interest words plus the profile's own expansion list. Expansion by an LLM is not in step 1."""
    terms: list[str] = []
    for word in tokens(profile.get("interests", "")):
        if len(word) >= 3 and word not in STOPWORDS:
            terms.append(word)
    for kw in profile.get("keywords", []) or []:
        terms.append(normalize_text(kw))
    seen: dict[str, None] = {}
    for t in terms:
        seen.setdefault(t, None)
    return list(seen)


def prefilter(rep_text_norm: str, terms: list[str]) -> tuple[float, list[str]]:
    matched = [t for t in terms if re.search(r"(?<!\w)" + re.escape(t), rep_text_norm)]
    return (len(matched) / len(terms) if terms else 0.0), matched


def parse_judgment(text: str) -> Judgment:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise JudgeParseError("no JSON object in judge output")
    try:
        data = json.loads(match.group(0))
        relevant = bool(data["relevant"])
        score = min(1.0, max(0.0, float(data["score"])))
        why = str(data.get("why_fa", "")).strip()
    except (ValueError, KeyError, TypeError) as exc:
        raise JudgeParseError(f"bad judge output: {type(exc).__name__}") from exc
    return Judgment(relevant=relevant, score=score, why_fa=why[:400])


JUDGE_PROMPT = (
    "TASK: judge. You decide whether one news or content item fits a reader's interests.\n"
    'Reply with only one JSON object: {"relevant": true|false, "score": number from 0 to 1, '
    '"why_fa": "one short Persian sentence on why it fits or does not"}.\n'
    "Use only the item text. Do not invent facts.\n"
)


def judge_prompt(profile: dict, cluster: dict, terms: list[str]) -> str:
    payload = {
        "task": "judge",
        "interests": profile.get("interests", ""),
        "terms": terms,
        "title": cluster["title"],
        "text": cluster["rep_text_norm"],
    }
    return JUDGE_PROMPT + "INPUT_JSON: " + json.dumps(payload, ensure_ascii=False) + "\n"


def match_stage(
    db: Database, llm, profile: dict, now: datetime, top_n: int, window_hours: int
) -> dict:
    terms = profile_terms(profile)
    judged = {
        j["cluster_id"]
        for j in db.judgments.find({"profile_id": profile["_id"]}, {"cluster_id": 1})
    }
    window_start = now - timedelta(hours=window_hours)
    candidates = []
    if terms:
        for cluster in db.clusters.find({"first_seen": {"$gte": window_start}}):
            if cluster["_id"] in judged:
                continue
            score, matched = prefilter(cluster.get("rep_text_norm", ""), terms)
            if matched:
                candidates.append((score, cluster))
    candidates.sort(key=lambda pair: (-pair[0], pair[1]["_id"]))
    counts = {"candidates": len(candidates), "judged": 0, "relevant": 0, "parse_errors": 0}
    for _score, cluster in candidates[:top_n]:
        result = llm.complete(judge_prompt(profile, cluster, terms), max_output_tokens=200)
        try:
            judgment = parse_judgment(result.text)
        except JudgeParseError as exc:
            counts["parse_errors"] += 1
            log_event(None, "match", "judge_parse_error", profile_id=profile["_id"], error=str(exc))
            continue
        db.judgments.update_one(
            {"_id": f"{profile['_id']}:{cluster['_id']}"},
            {
                "$set": {
                    "profile_id": profile["_id"],
                    "cluster_id": cluster["_id"],
                    "relevant": judgment.relevant,
                    "score": judgment.score,
                    "why_fa": judgment.why_fa,
                    "model": result.model,
                    "created_at": now,
                }
            },
            upsert=True,
        )
        counts["judged"] += 1
        counts["relevant"] += int(judgment.relevant)
    return counts


# ---------- stage 4: summarise (cached per cluster, shared by profiles) ----------

SUMMARY_PROMPT = (
    "TASK: summarize. Write a Persian summary of the item in two or three sentences.\n"
    "Use only the item text. Do not add facts. Reply with the summary text only.\n"
)


def selected_clusters(
    db: Database, profile_id: str, now: datetime, cap: int, window_hours: int
) -> list[dict]:
    window_start = now - timedelta(hours=window_hours)
    judgments = list(
        db.judgments.find({"profile_id": profile_id, "relevant": True}).sort([("score", -1)])
    )
    if not judgments:
        return []
    cluster_ids = [j["cluster_id"] for j in judgments]
    clusters = {
        c["_id"]: c
        for c in db.clusters.find(
            {"_id": {"$in": cluster_ids}, "first_seen": {"$gte": window_start}}
        )
    }
    chosen = []
    for j in judgments:
        cluster = clusters.get(j["cluster_id"])
        if cluster is None:
            continue
        chosen.append((j, cluster))
    chosen.sort(key=lambda pair: (-pair[0]["score"], pair[1]["_id"]))
    return chosen[:cap]


def summarize_stage(
    db: Database, llm, profile: dict, now: datetime, cap: int, window_hours: int
) -> dict:
    counts = {"selected": 0, "summarized": 0, "cached": 0, "errors": 0}
    for _j, cluster in selected_clusters(db, profile["_id"], now, cap, window_hours):
        counts["selected"] += 1
        if cluster.get("summary"):
            counts["cached"] += 1
            continue
        payload = {"task": "summarize", "title": cluster["title"], "text": cluster["rep_text_norm"]}
        prompt = SUMMARY_PROMPT + "INPUT_JSON: " + json.dumps(payload, ensure_ascii=False) + "\n"
        result = llm.complete(prompt, max_output_tokens=300)
        summary = result.text.strip()
        if not summary:
            counts["errors"] += 1
            continue
        db.clusters.update_one(
            {"_id": cluster["_id"]}, {"$set": {"summary": summary, "summary_model": result.model}}
        )
        counts["summarized"] += 1
    return counts


# ---------- stage 5: assemble the daily feed ----------


def day_key(now: datetime) -> str:
    return now.astimezone(TEHRAN).date().isoformat()


def assemble_stage(db: Database, profile: dict, now: datetime, cap: int, window_hours: int) -> dict:
    day = day_key(now)
    chosen = [
        (j, c)
        for j, c in selected_clusters(db, profile["_id"], now, cap, window_hours)
        if c.get("summary")
    ]
    keep = {c["_id"] for _j, c in chosen}
    for j, cluster in chosen:
        db.feed_entries.update_one(
            {"_id": f"{profile['_id']}:{day}:{cluster['_id']}"},
            {
                "$set": {
                    "profile_id": profile["_id"],
                    "day": day,
                    "cluster_id": cluster["_id"],
                    "title": cluster["title"],
                    "score": j["score"],
                    "why_fa": j["why_fa"],
                    "summary": cluster["summary"],
                    "summary_model": cluster.get("summary_model"),
                    "links": cluster.get("links", []),
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
    db.feed_entries.delete_many(
        {"profile_id": profile["_id"], "day": day, "cluster_id": {"$nin": list(keep)}}
    )
    return {"entries": len(chosen), "day": day}


# ---------- orchestration ----------


def run_profile_stages(db, llm, profile, now, settings, trace_id: str, stages: dict) -> list[str]:
    """Run match, summarise and assemble for one profile. Returns the status of each stage run.

    A failed or budget-stopped stage ends this profile's remaining stages only; other profiles still run.
    """
    pid = profile["_id"]
    plan = (
        (
            "match",
            lambda: match_stage(db, llm, profile, now, settings.judge_top_n, settings.window_hours),
        ),
        (
            "summarize",
            lambda: summarize_stage(
                db, llm, profile, now, settings.feed_cap, settings.window_hours
            ),
        ),
        (
            "assemble",
            lambda: assemble_stage(db, profile, now, settings.feed_cap, settings.window_hours),
        ),
    )
    statuses: list[str] = []
    for name, fn in plan:
        started = time.monotonic()
        try:
            counts, status, error = fn(), "ok", None
        except BudgetExceeded as exc:
            counts, status, error = {}, "budget_stop", str(exc)
        except Exception as exc:  # noqa: BLE001  record the failure and move on to the next profile
            counts, status, error = {}, "failed", f"{type(exc).__name__}: {exc}"[:300]
        stages.setdefault(name, {})[pid] = {
            "status": status,
            "counts": counts,
            "error": error,
            "duration_ms": int((time.monotonic() - started) * 1000),
        }
        statuses.append(status)
        log_event(trace_id, name, f"stage_{status}", profile_id=pid, counts=counts, error=error)
        if status != "ok":
            break
    return statuses


def run_pipeline(
    db: Database,
    settings,
    fetcher,
    llm,
    trace_id: str,
    now: datetime | None = None,
    profile_ids: list[str] | None = None,
    source_ids: list[str] | None = None,
) -> dict:
    """One full run: fetch, normalise, then per profile match, summarise and assemble.

    Job status: "ok" when every stage and source succeeded; "partial" when any source or stage
    failed or the budget stopped work; "failed" when the run itself could not start its stages.
    """
    from metafeed.fetch import fetch_stage  # local import keeps module graph simple

    now = now or datetime.now(UTC)
    stages: dict = {}
    job = {
        "_id": trace_id,
        "kind": "run",
        "status": "running",
        "started_at": now,
        "profile_ids": profile_ids,
        "source_ids": source_ids,
        "llm_model": llm.model,
    }
    db.jobs.replace_one({"_id": trace_id}, job, upsert=True)

    statuses: list[str] = []
    for name, fn in (
        (
            "fetch",
            lambda: fetch_stage(db, fetcher, now, settings.refresh_minutes, trace_id, source_ids),
        ),
        ("normalize", lambda: normalize_stage(db, now, settings.dedupe_threshold)),
    ):
        started = time.monotonic()
        try:
            counts = fn()
            stages[name] = {
                "status": "ok",
                "counts": counts,
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
            statuses.append("ok")
        except Exception as exc:  # noqa: BLE001
            stages[name] = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:300]}
            statuses.append("failed")
            log_event(trace_id, name, "stage_failed", error=stages[name]["error"])

    profile_query = {"_id": {"$in": profile_ids}} if profile_ids else {}
    for profile in list(db.profiles.find(profile_query)):
        statuses += run_profile_stages(db, llm, profile, now, settings, trace_id, stages)

    source_failures = stages.get("fetch", {}).get("counts", {}).get("sources_failed", 0)
    if all(s == "ok" for s in statuses) and not source_failures:
        status = "ok"
    elif "ok" in statuses or "budget_stop" in statuses:
        status = "partial"
    else:
        status = "failed"
    job.update(
        {
            "status": status,
            "ended_at": datetime.now(UTC),
            "stages": stages,
            "llm_calls": getattr(llm, "calls", None),
            "llm_spent_usd": round(getattr(getattr(llm, "budget", None), "spent_usd", 0.0), 6),
        }
    )
    db.jobs.replace_one({"_id": trace_id}, job, upsert=True)
    log_event(trace_id, "run", "run_finished", status=status)
    return job
