# metafeed

Personal content feed pipeline for Mirza users. Step 1: backend only (no UI, no sign-in).

Pipeline per run: fetch open sources → normalise and dedupe (MinHash clusters) → match each
profile (lexical prefilter, then an LLM judge that returns `relevant`, `score`, `why_fa`) →
summarise each selected cluster once (shared by profiles) → assemble today's feed (capped).

## Run (dev stack)

```bash
docker compose -p metafeed-dev up -d mongo
docker compose -p metafeed-dev build app
docker compose -p metafeed-dev run --rm app metafeed sources load
docker compose -p metafeed-dev run --rm app metafeed profiles load
docker compose -p metafeed-dev run --rm app metafeed run --all
docker compose -p metafeed-dev run --rm app metafeed show --profile ai-language-models
docker compose -p metafeed-dev run --rm app metafeed status
docker compose -p metafeed-dev run --rm app metafeed worker   # loop, one run at a time
```

Tests and lint (in the container, against the dev Mongo):

```bash
docker compose -p metafeed-dev run --rm app sh -c 'ruff check --no-cache src tests && pytest -q -p no:cacheprovider'
```

## Configuration (environment)

| Variable | Default | Meaning |
|---|---|---|
| `METAFEED_MONGO_URI`, `METAFEED_MONGO_DB` | `mongodb://localhost:27017`, `metafeed` | Database |
| `METAFEED_LLM_BASE_URL`, `METAFEED_LLM_API_KEY`, `METAFEED_LLM_MODEL` | unset, unset, `cheap-model` | OpenAI-compatible gateway. Unset base URL or key means the built-in fake LLM is used; the job record names the model. |
| `METAFEED_LLM_PRICE_IN_PER_MTOK`, `METAFEED_LLM_PRICE_OUT_PER_MTOK` | `0`, `0` | USD per million tokens, used for the budget guard |
| `METAFEED_RUN_BUDGET_USD` | `0.20` | Hard cap per run; a call is refused before it would exceed it |
| `METAFEED_REFRESH_MINUTES` | `360` | Source refresh interval; doubles per consecutive failure (max x16) |
| `METAFEED_WORKER_INTERVAL_HOURS` | `6` | Worker cycle |
| `METAFEED_JUDGE_TOP_N`, `METAFEED_FEED_CAP`, `METAFEED_WINDOW_HOURS` | `10`, `15`, `36` | Judge calls per profile per run; feed size; "new today" window |
| `METAFEED_DEDUPE_THRESHOLD` | `0.5` | MinHash Jaccard threshold for the same story |

## Data

`sources`, `profiles` (seeded from `seeds/`), `items` (unique by canonical URL), `clusters`
(one story), `judgments` (one per profile and cluster; cached so reruns do not pay again),
`clusters.summary` (cached per cluster), `feed_entries` (unique per profile, day and cluster),
`jobs` (one per run, with per-stage status, counts and errors), `locks` (single run at a time).

## Source rules

- Only sources listed in `seeds/sources.yaml`. Each has a `terms_note`; the owner must confirm terms.
- robots.txt is read per host (RFC 9309: 4xx means no restrictions, 5xx blocks fetching) and
  `Crawl-delay` is honoured. Disallowed sources are recorded as failures and not fetched.
- A failing source never stops the run; its failure counter and last error are on the source.
