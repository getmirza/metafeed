"""Stages 2-5 (normalise and dedupe, match, summarise, assemble) and the run orchestration.

Per project: candidates are recent stories from the project's own feeds, the catalog, and other
public projects' feeds. A cheap lexical prefilter ranks them; an LLM judge decides against the
project topic and the user's taste (what was added or rejected before). Stories the project
already reacted to, already showed on an earlier day, or that nearly repeat a reacted story are
never judged again. Summaries are written once per story and shared by all projects.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from pymongo.database import Database

from metafeed.dedupe import assign_clusters, from_list, make_minhash, to_list
from metafeed.llm import BudgetExceeded, LLMError
from metafeed.log import log_event
from metafeed.projects import project_settings, source_origins
from metafeed.text import content_hash, detect_lang, display_text, normalize_text, tokens

TEHRAN = ZoneInfo("Asia/Tehran")
STOPWORDS = frozenset(
    "و در از به با را که این آن های ها یک یا تا برای بر هم یه می یا است شد شده کرد خود "
    "the and of for in on to a an with from by is are new".split()
)
JUDGE_TEXT_CHARS = 1500
SUMMARY_TEXT_CHARS = 3000
TASTE_EXAMPLES = 8
NEAR_REPEAT_JACCARD = 0.3  # same story ~0.65, unrelated stories ~0.0 (see dedupe.py)
OWN_SOURCE_BONUS = 1.0  # one extra matched term: the user chose this feed
UNMATCHED_OWN_SCORE = 0.5  # judged only after every story that matched a term
OUTSIDE_MIN_TERMS = 2  # a story from outside the project needs two distinct topic terms
MAX_CONSECUTIVE_LLM_ERRORS = 3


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


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def refresh_cluster(db: Database, cluster_id: str) -> None:
    members = list(db.items.find({"cluster_id": cluster_id}).sort("published_at", 1))
    if not members:
        return
    first = min(
        members,
        key=lambda m: (
            _aware(m["published_at"]) or _aware(m["fetched_at"]),
            _aware(m["fetched_at"]),
        ),
    )
    rep_text = display_text(f"{first['title']}. {first['text']}")
    fetched = [_aware(m["fetched_at"]) for m in members]
    published = [_aware(m["published_at"]) for m in members if m.get("published_at")]
    # "fresh" is when the story appeared: the latest publish time, never later than first fetch
    fresh_at = min(max(published), min(fetched)) if published else min(fetched)
    db.clusters.update_one(
        {"_id": cluster_id},
        {
            "$set": {
                "title": display_text(first["title"]),
                "rep_item_id": first["_id"],
                "rep_source_id": first["source_id"],
                "rep_text": rep_text[:SUMMARY_TEXT_CHARS],
                "rep_text_norm": normalize_text(rep_text)[:JUDGE_TEXT_CHARS],
                "member_ids": [m["_id"] for m in members],
                "source_ids": sorted({m["source_id"] for m in members}),
                "links": [{"url": m["url"], "source_id": m["source_id"]} for m in members],
                "source_count": len({m["source_id"] for m in members}),
                "first_seen": min(fetched),
                "last_seen": max(fetched),
                "fresh_at": fresh_at,
                "lang": first.get("lang"),
            },
            "$setOnInsert": {"summary": None, "summary_model": None},
        },
        upsert=True,
    )


# ---------- stage 3: match (terms, taste, prefilter, LLM judge) ----------


@dataclass(frozen=True)
class Judgment:
    relevant: bool
    score: float
    why_fa: str


class JudgeParseError(LLMError):
    pass


def _input_line(payload: dict) -> str:
    return "INPUT_JSON: " + json.dumps(payload, ensure_ascii=False) + "\n"


def _json_object(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise JudgeParseError("no JSON object in model output")
    try:
        return json.loads(match.group(0))
    except ValueError as exc:
        raise JudgeParseError("bad JSON in model output") from exc


def _clean_terms(raw) -> list[str]:
    """Normalise terms; split "حافظه کاری (working memory)" or "a / b" into separate terms."""
    seen: dict[str, None] = {}
    for term in raw:
        for part in re.split(r"[()/،,;]", str(term)):
            t = normalize_text(part)
            if len(t) >= 2 and t not in STOPWORDS:
                seen.setdefault(t, None)
    return list(seen)


EXPAND_PROMPT = (
    "TASK: expand. A reader follows the topic below. List 20 to 30 (never more) words or short "
    "phrases that "
    "articles on this topic contain: first the everyday words that news headlines on this topic "
    "use, then more specific terms and names. Give Persian and English terms as separate list "
    "items (no parentheses). Leave out words that also appear in most unrelated news, such as "
    "country names or the words news, science, research, market. Reply with only one JSON "
    'object: {"terms": ["...", "..."]}.\n'
)


MAX_EXPANDED_TERMS = 30


def parse_terms(text: str) -> list[str]:
    """Terms from the expansion answer. A list cut off by the output cap keeps its complete items."""
    try:
        return [str(t) for t in _json_object(text).get("terms", [])]
    except (JudgeParseError, AttributeError):
        start = text.find("[")
        return re.findall(r'"([^"\n]{2,80})"', text[start:]) if start >= 0 else []


def topic_phrases(topic: str) -> list[str]:
    """The user's own words: the topic split at punctuation and «و». They are the strongest terms."""
    parts = re.split(r"[:：،,؛;.]|\s+و\s+|\s+and\s+", topic)
    return _clean_terms(p for p in parts if len(p.strip()) >= 3)


def topic_terms(db: Database, llm, project: dict, trace_id: str | None) -> list[str]:
    """LLM expansion of the topic, cached on the project until the topic changes."""
    key = hashlib.sha256(project["topic"].encode()).hexdigest()[:16]
    cached = project.get("terms_cache") or {}
    if cached.get("topic_hash") == key and cached.get("terms"):
        return cached["terms"]
    phrases = topic_phrases(project["topic"])
    result = llm.complete(
        EXPAND_PROMPT + _input_line({"task": "expand", "topic": project["topic"]}),
        max_output_tokens=600,
        trace_id=trace_id,
        stage="expand",
        project_id=project["_id"],
    )
    terms = _clean_terms(parse_terms(result.text))[:MAX_EXPANDED_TERMS]
    terms = list(dict.fromkeys([*phrases, *terms]))[:45]
    db.projects.update_one(
        {"_id": project["_id"]},
        {"$set": {"terms_cache": {"topic_hash": key, "terms": terms, "model": result.model}}},
    )
    return terms


@dataclass
class Taste:
    added_titles: list[str] = field(default_factory=list)
    rejected_titles: list[str] = field(default_factory=list)
    reacted_cluster_ids: set[str] = field(default_factory=set)
    reacted_signatures: list = field(default_factory=list)
    version: str = ""


def project_taste(db: Database, project: dict) -> Taste:
    """What the user already added or rejected in this project: examples for the judge, ids and
    signatures for exclusion, and a version that changes when either list changes."""
    taste = Taste()
    reactions = list(db.reactions.find({"project_id": project["_id"]}).sort("updated_at", -1))
    for r in reactions:
        taste.reacted_cluster_ids.add(r["cluster_id"])
        bucket = taste.added_titles if r["kind"] == "add" else taste.rejected_titles
        if len(bucket) < TASTE_EXAMPLES:
            bucket.append(r["title"])
    likes = list(db.likes.find({"project_id": project["_id"]}).sort("at", -1))
    for like in likes:  # liked titles share the list of added titles, without duplicates
        if len(taste.added_titles) < TASTE_EXAMPLES and like["title"] not in taste.added_titles:
            taste.added_titles.append(like["title"])
    added_items = [
        ps["item_id"]
        for ps in db.project_sources.find({"project_id": project["_id"], "kind": "item"})
    ]
    for item in db.items.find(
        {"_id": {"$in": added_items + [r["item_id"] for r in reactions]}},
        {"signature": 1, "title": 1},
    ):
        if item.get("signature"):
            taste.reacted_signatures.append(from_list(item["signature"]))
        if item["_id"] in added_items and item["title"] not in taste.added_titles:
            if len(taste.added_titles) < TASTE_EXAMPLES:
                taste.added_titles.append(item["title"])
    parts = [
        project["topic"],
        sorted((r["cluster_id"], r["kind"]) for r in reactions),
        sorted(added_items),
    ]
    if likes:  # only then, so projects without likes keep their version
        parts.append(sorted(like["cluster_id"] for like in likes))
    marker = json.dumps(parts)
    taste.version = hashlib.sha256(marker.encode()).hexdigest()[:12]
    return taste


def taste_terms(taste: Taste) -> list[str]:
    """Salient words from titles the user added: more like what the user kept."""
    words = [w for t in taste.added_titles for w in tokens(t) if len(w) >= 4]
    return _clean_terms(w for w in words if w not in STOPWORDS)[:20]


def prefilter(
    rep_text_norm: str, terms: list[str], title_norm: str = ""
) -> tuple[float, list[str]]:
    """Score = distinct matched terms, counting a term in the title twice. Returns (score, matched)."""

    def has(term: str, text: str) -> bool:
        return re.search(r"(?<!\w)" + re.escape(term), text) is not None

    matched = [t for t in terms if has(t, rep_text_norm)]
    in_title = [t for t in matched if title_norm and has(t, title_norm)]
    return float(len(matched) + len(in_title)), matched


def parse_judgment(text: str) -> Judgment:
    data = _json_object(text)
    try:
        raw = data["relevant"]
        if isinstance(raw, str):  # "false" must not become True
            if raw.strip().lower() not in ("true", "false"):
                raise ValueError("relevant is not a boolean")
            raw = raw.strip().lower() == "true"
        relevant = bool(raw)
        score = min(1.0, max(0.0, float(data["score"])))
        why = str(data.get("why_fa", "")).strip()
    except (ValueError, KeyError, TypeError) as exc:
        raise JudgeParseError(f"bad judge output: {type(exc).__name__}") from exc
    return Judgment(relevant=relevant, score=score, why_fa=display_text(why)[:300])


JUDGE_PROMPT = (
    "TASK: judge. Decide whether one news or content item belongs in a reader's project feed.\n"
    "The project has a topic. `added` are items the reader kept; `rejected` are items the reader "
    "marked as not interesting. Mark the item relevant only when it is clearly about the topic, "
    "brings something new compared with `added`, and is not like the `rejected` items. "
    "General news that only mentions the topic in passing is not relevant.\n"
    'Reply with only one JSON object: {"relevant": true|false, "score": number from 0 to 1, '
    '"why_fa": "one short Persian sentence that tells the reader why this item is here (or why '
    'not), at most 25 words, with correct Persian half-spaces"}.\n'
    "Use only the given text. Do not invent facts.\n"
)


def judge_prompt(project: dict, cluster: dict, terms: list[str], taste: Taste) -> str:
    payload = {
        "task": "judge",
        "topic": project["topic"],
        "terms": terms,
        "added": taste.added_titles,
        "rejected": taste.rejected_titles,
        "title": cluster["title"],
        "text": cluster.get("rep_text", "")[:JUDGE_TEXT_CHARS],
    }
    return JUDGE_PROMPT + _input_line(payload)


def shown_before(db: Database, project_id: str, day: str) -> set[str]:
    """Stories this project's feed showed on an earlier day (kept even if later dropped)."""
    return set(
        db.shown.distinct("cluster_id", {"project_id": project_id, "first_day": {"$lt": day}})
    )


def _rep_source(db: Database, cluster: dict) -> str | None:
    if cluster.get("rep_source_id"):
        return cluster["rep_source_id"]
    rep = db.items.find_one({"_id": cluster.get("rep_item_id")}, {"source_id": 1})
    return rep["source_id"] if rep else None


def _origin(db: Database, cluster: dict, origins: dict[str, str]) -> str | None:
    """How this project may read the story, or None when it may not.

    The story's title, text and summary come from its lead item, so the lead item's feed must be
    readable too; otherwise a private feed's item could reach another project through a cluster.
    """
    if _rep_source(db, cluster) not in origins:
        return None
    kinds = {origins.get(sid) for sid in cluster.get("source_ids", [])} - {None}
    for kind in ("own", "catalog", "public_project"):
        if kind in kinds:
            return kind
    return None


def _readable_links(cluster: dict, origins: dict[str, str]) -> list[dict]:
    return [link for link in cluster.get("links", []) if link["source_id"] in origins]


def _near_repeat(cluster: dict, db: Database, signatures: list) -> bool:
    if not signatures:
        return False
    rep = db.items.find_one({"_id": cluster["rep_item_id"]}, {"signature": 1})
    if not rep or not rep.get("signature"):
        return False
    mh = from_list(rep["signature"])
    return any(mh.jaccard(other) >= NEAR_REPEAT_JACCARD for other in signatures)


def match_stage(
    db: Database,
    llm,
    project: dict,
    now: datetime,
    top_n: int,
    window_hours: int,
    trace_id: str | None = None,
) -> dict:
    pid = project["_id"]
    taste = project_taste(db, project)
    terms = list(dict.fromkeys([*topic_terms(db, llm, project, trace_id), *taste_terms(taste)]))
    origins = source_origins(db, project)
    outside_enabled = project_settings(project, 0)["outside_enabled"]
    day = day_key(now)
    excluded = taste.reacted_cluster_ids | shown_before(db, pid, day)
    # at most top_n judge calls per project per day, counted per call (re-judging after a reaction
    # counts too), so re-runs on the same day cannot keep paying
    usage = db.judge_usage.find_one({"_id": f"{pid}:{day}"}) or {}
    allowance = max(0, top_n - usage.get("calls", 0))
    current = {
        j["cluster_id"]
        for j in db.judgments.find({"project_id": pid, "taste_version": taste.version})
    }
    window_start = now - timedelta(hours=window_hours)
    counts = {
        "terms": len(terms),
        "window": 0,
        "excluded": 0,
        "near_repeat": 0,
        "candidates": 0,
        "judged": 0,
        "relevant": 0,
        "parse_errors": 0,
        "llm_errors": 0,
    }
    candidates = []
    for cluster in db.clusters.find({"fresh_at": {"$gte": window_start}}):
        counts["window"] += 1
        origin = _origin(db, cluster, origins)
        if origin is None:
            continue
        if cluster["_id"] in excluded:
            counts["excluded"] += 1
            continue
        if cluster["_id"] in current:
            continue
        score, matched = prefilter(
            cluster.get("rep_text_norm", ""), terms, normalize_text(cluster["title"])
        )
        if origin == "own":
            score = score + OWN_SOURCE_BONUS if matched else UNMATCHED_OWN_SCORE
        elif not outside_enabled or len(matched) < OUTSIDE_MIN_TERMS:
            continue
        candidates.append((score, cluster, origin))
    candidates.sort(key=lambda c: (-c[0], c[1]["_id"]))
    counts["candidates"] = len(candidates)
    consecutive_errors = 0
    attempts = 0
    for _score, cluster, origin in candidates:
        if attempts >= allowance:
            break
        if _near_repeat(cluster, db, taste.reacted_signatures):
            counts["near_repeat"] += 1
            continue
        attempts += 1
        db.judge_usage.update_one(
            {"_id": f"{pid}:{day}"},
            {"$inc": {"calls": 1}, "$set": {"project_id": pid, "day": day}},
            upsert=True,
        )
        try:
            result = llm.complete(
                judge_prompt(project, cluster, terms, taste),
                max_output_tokens=600,
                trace_id=trace_id,
                stage="judge",
                project_id=pid,
                cluster_id=cluster["_id"],
            )
            judgment = parse_judgment(result.text)
        except BudgetExceeded:
            raise
        except JudgeParseError as exc:
            counts["parse_errors"] += 1
            log_event(trace_id, "match", "judge_parse_error", project_id=pid, error=str(exc))
            # cache as not relevant so a re-run does not pay for the same bad answer again
            judgment, result = Judgment(False, 0.0, ""), None
        except LLMError as exc:
            counts["llm_errors"] += 1
            consecutive_errors += 1
            log_event(trace_id, "match", "judge_llm_error", project_id=pid, error=str(exc))
            if consecutive_errors >= MAX_CONSECUTIVE_LLM_ERRORS:
                raise
            continue
        consecutive_errors = 0
        db.judgments.update_one(
            {"_id": f"{pid}:{cluster['_id']}"},
            {
                "$set": {
                    "project_id": pid,
                    "cluster_id": cluster["_id"],
                    "relevant": judgment.relevant,
                    "score": judgment.score,
                    "why_fa": judgment.why_fa,
                    "origin": origin,
                    "taste_version": taste.version,
                    "day": day,
                    "model": result.model if result else None,
                    "parse_error": result is None,
                    "created_at": now,
                }
            },
            upsert=True,
        )
        counts["judged"] += 1
        counts["relevant"] += int(judgment.relevant)
    return counts


# ---------- stage 4: summarise (cached per cluster, shared by projects) ----------

SUMMARY_PROMPT = (
    "TASK: summarize. Write a Persian summary of the item in two or three plain sentences.\n"
    "Use only the item text. Do not add facts. Use correct Persian spelling with half-spaces "
    "(for example «می‌شود», «مدل‌های»). Reply with the summary text only, no heading.\n"
)
SUMMARY_WITH_TITLE_PROMPT = (
    "TASK: summarize. Write a Persian title and summary of the item.\n"
    "Use only the item text. Do not add facts. Use correct Persian spelling with half-spaces "
    "(for example «می‌شود», «مدل‌های»). Reply in two parts: the first line must be "
    "`TITLE: <Persian title>` with a title of at most 14 words, followed by a Persian summary "
    "in two or three plain sentences with no heading.\n"
)
TITLE_LINE = re.compile(
    r"^\s*(?:[#>*_`~-]+\s*)*(?:title|عنوان)\s*(?:[*_`~]+)?\s*[:：]\s*(.*?)\s*$",
    re.IGNORECASE,
)


def selected_clusters(
    db: Database,
    project_id: str,
    now: datetime,
    cap: int,
    window_hours: int,
    outside_max: int,
    excluded: set[str],
    origins: dict[str, str],
) -> list[tuple[dict, dict, str]]:
    """Today's picks as (judgment, cluster, origin): relevant judgments, best first, outside
    suggestions limited to `outside_max`. Readability is checked again here, so a feed that turned
    private since the judgment no longer leaks."""
    window_start = now - timedelta(hours=window_hours)
    judgments = [
        j
        for j in db.judgments.find({"project_id": project_id, "relevant": True})
        if j["cluster_id"] not in excluded
    ]
    if not judgments:
        return []
    clusters = {
        c["_id"]: c
        for c in db.clusters.find(
            {
                "_id": {"$in": [j["cluster_id"] for j in judgments]},
                "fresh_at": {"$gte": window_start},
            }
        )
    }
    ranked = sorted(
        ((j, clusters[j["cluster_id"]]) for j in judgments if j["cluster_id"] in clusters),
        key=lambda pair: (-pair[0]["score"], pair[1]["_id"]),
    )
    chosen, outside = [], 0
    for j, c in ranked:
        if len(chosen) >= cap:
            break
        origin = _origin(db, c, origins)
        if origin is None:
            continue
        if origin != "own":
            if outside >= outside_max:
                continue
            outside += 1
        chosen.append((j, c, origin))
    return chosen


def _excluded_for_selection(db: Database, project_id: str, day: str) -> set[str]:
    reacted = set(db.reactions.distinct("cluster_id", {"project_id": project_id}))
    return reacted | shown_before(db, project_id, day)


def _todays_reacted(db: Database, project_id: str, day: str) -> dict[str, str]:
    """Entries in today's feed that the user already reacted to: they keep their place."""
    reacted = {r["cluster_id"]: r["kind"] for r in db.reactions.find({"project_id": project_id})}
    return {
        e["cluster_id"]: reacted[e["cluster_id"]]
        for e in db.feed_entries.find({"project_id": project_id, "day": day})
        if e["cluster_id"] in reacted
    }


def clean_summary(text: str) -> str:
    text = re.sub(r"^\s*(خلاصه|summary)\s*[:：]\s*", "", text.strip(), flags=re.IGNORECASE)
    return display_text(text.replace("**", ""))


def summarize_stage(
    db: Database,
    llm,
    project: dict,
    now: datetime,
    cap: int,
    window_hours: int,
    outside_max: int,
    trace_id: str | None = None,
) -> dict:
    counts = {"selected": 0, "summarized": 0, "cached": 0, "errors": 0}
    pid, day = project["_id"], day_key(now)
    room = max(0, cap - len(_todays_reacted(db, pid, day)))  # same room as assemble
    excluded = _excluded_for_selection(db, pid, day)
    origins = source_origins(db, project)
    picks = selected_clusters(db, pid, now, room, window_hours, outside_max, excluded, origins)
    consecutive_errors = 0
    for _j, cluster, _origin_kind in picks:
        counts["selected"] += 1
        if cluster.get("summary"):
            counts["cached"] += 1
            continue
        payload = {"task": "summarize", "title": cluster["title"], "text": cluster["rep_text"]}
        prompt = SUMMARY_PROMPT if cluster.get("lang") == "fa" else SUMMARY_WITH_TITLE_PROMPT
        try:
            result = llm.complete(
                prompt + _input_line(payload),
                max_output_tokens=900,
                trace_id=trace_id,
                stage="summarize",
                project_id=project["_id"],
                cluster_id=cluster["_id"],
            )
        except BudgetExceeded:
            raise
        except LLMError as exc:
            counts["errors"] += 1
            consecutive_errors += 1
            log_event(trace_id, "summarize", "llm_error", cluster_id=cluster["_id"], error=str(exc))
            if consecutive_errors >= MAX_CONSECUTIVE_LLM_ERRORS:
                raise
            continue
        summary_text = result.text
        title_fa = None
        if cluster.get("lang") != "fa":
            lines = summary_text.strip().splitlines()
            title_match = TITLE_LINE.match(lines[0]) if lines else None
            if title_match:
                raw_title = title_match.group(1).replace("**", "").replace("__", "")
                title_fa = display_text(raw_title.strip(" \t*_`#~\"'«»“”"))
                title_fa = " ".join(title_fa.split()[:14]) or None
                summary_text = "\n".join(lines[1:])
        summary = clean_summary(summary_text)
        if not summary:
            counts["errors"] += 1
            consecutive_errors += 1
            log_event(trace_id, "summarize", "empty_summary", cluster_id=cluster["_id"])
            if consecutive_errors >= MAX_CONSECUTIVE_LLM_ERRORS:
                raise LLMError("summaries keep coming back empty")
            continue
        consecutive_errors = 0
        fields = {"summary": summary, "summary_model": result.model}
        if title_fa:
            fields["title_fa"] = title_fa
        db.clusters.update_one(
            {"_id": cluster["_id"]},
            {"$set": fields},
        )
        counts["summarized"] += 1
    return counts


# ---------- stage 5: assemble the daily feed ----------


def day_key(now: datetime) -> str:
    return now.astimezone(TEHRAN).date().isoformat()


def assemble_stage(
    db: Database, project: dict, now: datetime, cap: int, window_hours: int, outside_max: int
) -> dict:
    """Write today's finite feed. Entries the user already reacted to today stay, marked."""
    pid = project["_id"]
    day = day_key(now)
    reacted = _todays_reacted(db, pid, day)
    kept_reacted = list(reacted)
    for cid in kept_reacted:
        db.feed_entries.update_one(
            {"_id": f"{pid}:{day}:{cid}"}, {"$set": {"reaction": reacted[cid], "updated_at": now}}
        )
    room = max(0, cap - len(kept_reacted))
    excluded = _excluded_for_selection(db, pid, day)
    origins = source_origins(db, project)
    chosen = [
        (j, c, o)
        for j, c, o in selected_clusters(
            db, pid, now, room, window_hours, outside_max, excluded, origins
        )
        if c.get("summary")
    ]
    for j, cluster, origin in chosen:
        title = cluster.get("title_fa") or cluster["title"]
        original_title = cluster["title"] if title != cluster["title"] else None
        lead = (
            db.items.find_one({"_id": cluster.get("rep_item_id")}, {"image_url": 1, "kind": 1})
            or {}
        )
        db.feed_entries.update_one(
            {"_id": f"{pid}:{day}:{cluster['_id']}"},
            {
                "$set": {
                    "project_id": pid,
                    "day": day,
                    "cluster_id": cluster["_id"],
                    "title": title,
                    "original_title": original_title,
                    "score": j["score"],
                    "why_fa": j["why_fa"],
                    "origin": origin,
                    "outside": origin != "own",
                    "summary": cluster["summary"],
                    "summary_model": cluster.get("summary_model"),
                    "judge_model": j.get("model"),
                    "links": _readable_links(cluster, origins),
                    "fresh_at": cluster.get("fresh_at"),
                    "image_url": lead.get("image_url"),
                    "kind": lead.get("kind") or "article",
                    "reaction": None,
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
        db.shown.update_one(
            {"_id": f"{pid}:{cluster['_id']}"},
            {"$setOnInsert": {"project_id": pid, "cluster_id": cluster["_id"], "first_day": day}},
            upsert=True,
        )
    keep = {c["_id"] for _j, c, _o in chosen} | set(kept_reacted)
    db.feed_entries.delete_many({"project_id": pid, "day": day, "cluster_id": {"$nin": list(keep)}})
    return {
        "entries": len(keep),
        "outside": sum(1 for _j, _c, o in chosen if o != "own"),
        "day": day,
    }


# ---------- orchestration ----------


def run_project_stages(db, llm, project, now, settings, trace_id: str, stages: dict) -> list[str]:
    """Run match, summarise and assemble for one project. Returns the status of each stage run.

    A failed or budget-stopped stage ends this project's remaining stages only; other projects
    still run. A budget stop still assembles what is already judged and summarised.
    """
    pid = project["_id"]
    own = project_settings(project, settings.feed_cap)
    cap = min(own["feed_cap"], settings.feed_cap)
    outside_max = settings.outside_max if own["outside_enabled"] else 0
    plan = (
        (
            "match",
            lambda: match_stage(
                db, llm, project, now, settings.judge_top_n, settings.window_hours, trace_id
            ),
        ),
        (
            "summarize",
            lambda: summarize_stage(
                db,
                llm,
                project,
                now,
                cap,
                settings.window_hours,
                outside_max,
                trace_id,
            ),
        ),
        (
            "assemble",
            lambda: assemble_stage(db, project, now, cap, settings.window_hours, outside_max),
        ),
    )
    statuses: list[str] = []
    stop = False
    for name, fn in plan:
        if stop and name != "assemble":
            continue
        started = time.monotonic()
        try:
            counts, status, error = fn(), "ok", None
        except BudgetExceeded as exc:
            counts, status, error = {}, "budget_stop", str(exc)
        except Exception as exc:  # noqa: BLE001  record the failure and move on to the next project
            counts, status, error = {}, "failed", f"{type(exc).__name__}: {exc}"[:300]
        stages.setdefault(name, {})[pid] = {
            "status": status,
            "counts": counts,
            "error": error,
            "duration_ms": int((time.monotonic() - started) * 1000),
        }
        statuses.append(status)
        log_event(trace_id, name, f"stage_{status}", project_id=pid, counts=counts, error=error)
        if status == "failed":
            break
        if status == "budget_stop":
            stop = True
    return statuses


ERROR_COUNTS = ("errors", "parse_errors", "llm_errors")


def _counted_errors(stages: dict) -> int:
    """Errors a stage survived (it still reports ok): they make the run "partial", not silent."""
    total = 0
    for per_project in stages.values():
        for record in per_project.values() if isinstance(per_project, dict) else []:
            if isinstance(record, dict):
                counts = record.get("counts") or {}
                total += sum(int(counts.get(k, 0)) for k in ERROR_COUNTS)
    return total


def run_pipeline(
    db: Database,
    settings,
    fetcher,
    llm,
    trace_id: str,
    now: datetime | None = None,
    project_ids: list[str] | None = None,
) -> dict:
    """One full run: fetch, normalise, then per project match, summarise and assemble.

    Job status: "ok" when every stage and source succeeded; "partial" when any source or stage
    failed or the budget stopped work; "failed" when no stage succeeded.
    """
    from metafeed.fetch import fetch_single_items, fetch_stage
    from metafeed.projects import fetchable_source_ids

    now = now or datetime.now(UTC)
    stages: dict = {}
    job = {
        "_id": trace_id,
        "kind": "run",
        "status": "running",
        "started_at": now,
        "project_ids": project_ids,
        "llm_model": llm.model,
        "budget_usd": getattr(getattr(llm, "budget", None), "cap_usd", None),
    }
    db.jobs.replace_one({"_id": trace_id}, job, upsert=True)
    wall = time.monotonic()

    statuses: list[str] = []
    for name, fn in (
        (
            "fetch",
            lambda: fetch_stage(
                db,
                fetcher,
                now,
                settings.refresh_minutes,
                trace_id,
                fetchable_source_ids(db, settings.fetch_catalog),
            ),
        ),
        ("fetch_items", lambda: fetch_single_items(db, fetcher, now, trace_id)),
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

    query = {"_id": {"$in": project_ids}} if project_ids else {}
    for project in list(db.projects.find(query).sort("_id", 1)):
        statuses += run_project_stages(db, llm, project, now, settings, trace_id, stages)

    source_failures = stages.get("fetch", {}).get("counts", {}).get("sources_failed", 0)
    item_failures = stages.get("fetch_items", {}).get("counts", {}).get("items_failed", 0)
    if (
        all(s == "ok" for s in statuses)
        and not source_failures
        and not item_failures
        and not _counted_errors(stages)
    ):
        status = "ok"
    elif "ok" in statuses or "budget_stop" in statuses:
        status = "partial"
    else:
        status = "failed"
    job.update(
        {
            "status": status,
            "ended_at": datetime.now(UTC),
            "duration_s": round(time.monotonic() - wall, 1),
            "stages": stages,
            "llm_calls": getattr(llm, "calls", None),
            "llm_spent_usd": round(getattr(getattr(llm, "budget", None), "spent_usd", 0.0), 6),
            "llm_estimated_usd": round(getattr(llm, "estimated_usd", 0.0), 6),
        }
    )
    db.jobs.replace_one({"_id": trace_id}, job, upsert=True)
    log_event(trace_id, "run", "run_finished", status=status)
    return job
