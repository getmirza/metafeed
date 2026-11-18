# metafeed

A feed reader that replaces social media, for content repurposing. Planned address:
feed.getmirza.ir. This step is the backend only (no UI, no sign-in) and reads **RSS only**.

## v1 and v2

Metafeed v2 (phase 1) is the same service with a feed-reader look: rows with pictures, a private
like, a combined feed over all projects, read/unread, a post page, one assistant menu, a project
page with settings, and a "me" page. See the [v2 plan](docs/v2/PLAN.md) and the
[v2 human test](docs/v2/HUMAN_TEST.md). The test address is `https://getmirza.ir/feed/`.

Metafeed v1 is a signed-in web feed for projects, daily story suggestions, reactions, questions,
and content rewrites. The owner runs the test stack at `getmirza.ir/feed/` (`feed.getmirza.ir` redirects there) with Mongo, an API service,
and a worker from `docker-compose.test.yml`. See the [operator runbook](docs/v1/RUNBOOK.md) and
the [human test](docs/v1/HUMAN_TEST.md).

## Model

- A **user** has several **projects** (also called libraries).
- A project is a **topic** the user chose plus a list of **sources** the user put in. A source is
  an ongoing RSS feed (`kind: rss`) or one article (`kind: item`). Anything the user adds from the
  feed goes into the same source list. Projects are public by default.
- Every day the system suggests stories in the project's feed, based on the topic and on what
  the user already added or rejected. The user can **add** a story (it becomes an `item` source)
  or **reject** it ("not interested"). Both are remembered: the story never comes back, and the
  judge sees them as the user's taste.
- Suggestions can come from outside the project's own feeds (the catalog, or feeds of other
  public projects). Those are marked `outside: true` with `origin: catalog | public_project`.
  Feeds that only private projects read are never suggested to anyone else.
- The **catalog** (`seeds/catalog.yaml`) is a curated list of RSS feeds users can pick from. It is
  not a global feed.

## Pipeline (one run)

1. **fetch**: every RSS feed used by any project, plus enabled catalog feeds
   (`METAFEED_FETCH_CATALOG`). One shared item store, so a feed used by several projects is fetched
   once. Single-item sources are fetched as article pages. robots.txt (RFC 9309), `Crawl-delay`,
   per-host politeness, bounded retries, per-source failure counter with backoff.
2. **normalize + dedupe**: canonical URL, MinHash clusters (one cluster = one story).
3. **match**, per project: the LLM expands the topic into search terms once (cached until the
   topic changes); the user's own topic phrases and words from added items are added. A lexical
   prefilter ranks recent stories (own feeds first; outside stories need two distinct terms).
   Stories the project reacted to, showed on an earlier day, or that nearly repeat a reacted story
   are skipped. The LLM judge decides against the topic and the user's added and rejected titles,
   and writes one Persian sentence on why the story is here. At most `METAFEED_JUDGE_TOP_N`
   stories per project per day are judged.
4. **summarize**: one Persian summary per story, cached and shared by all projects.
5. **assemble**: a finite daily feed per project (cap `METAFEED_FEED_CAP`, at most
   `METAFEED_OUTSIDE_MAX` outside suggestions). Entries the user reacted to today stay, marked.

Re-running on the same day is idempotent: no new LLM calls and no duplicate entries.

## Run (dev stack on uln)

```bash
docker compose -p metafeed-dev up -d mongo
docker compose -p metafeed-dev build app
R() { docker compose -p metafeed-dev run --rm app "$@"; }
R metafeed catalog load
R metafeed projects load                      # sample user and 3 sample projects
R metafeed projects migrate-profiles          # only for a step-1 database with `profiles`
R metafeed run --all                          # FakeLLM unless an LLM is configured (below)
R metafeed show --project ai-language-models
R metafeed react --project ai-language-models --story <id> --kind add|reject
R metafeed projects add-source --project ai-language-models --kind rss --url <feed url>
R metafeed export --project ai-language-models --out /tmp/feed.md
R metafeed status
docker compose -p metafeed-dev stop
```

### With a real LLM (dev)

The app joins the gateway's Docker network through `docker-compose.llm.yml`. Put the key in the
environment of the shell that runs compose, from the approved secret store. Never write it in a
file, a command line you share, or a log.

```bash
export METAFEED_LLM_NETWORK=<gateway docker network>
export METAFEED_LLM_BASE_URL=http://<gateway container>:<port>/v1
export METAFEED_LLM_MODEL=cl/deepseek/deepseek-v4-flash METAFEED_LLM_REASONING_EFFORT=none
export METAFEED_LLM_PRICE_IN_PER_MTOK=0.5 METAFEED_LLM_PRICE_OUT_PER_MTOK=2.0   # upper bounds
export METAFEED_LLM_API_KEY=...   # from the secret store, not typed into history
docker compose -p metafeed-dev -f docker-compose.yml -f docker-compose.llm.yml run --rm app metafeed run --all
```

Tests and lint (in the container, against the dev Mongo):

```bash
docker compose -p metafeed-dev run --rm app sh -c 'ruff check --no-cache src tests && ruff format --check --no-cache src tests && pytest -q -p no:cacheprovider'
```

## Configuration (environment)

| Variable | Default | Meaning |
|---|---|---|
| `METAFEED_MONGO_URI`, `METAFEED_MONGO_DB` | `mongodb://localhost:27017`, `metafeed` | Database |
| `METAFEED_LLM_BASE_URL`, `METAFEED_LLM_API_KEY`, `METAFEED_LLM_MODEL` | unset, unset, `cheap-model` | OpenAI-compatible gateway. Unset URL or key means the built-in fake LLM; the job record names the model. |
| `METAFEED_LLM_REASONING_EFFORT` | unset | Sent as `reasoning_effort` when set (for example `none`) |
| `METAFEED_LLM_PRICE_IN_PER_MTOK`, `METAFEED_LLM_PRICE_OUT_PER_MTOK` | `0`, `0` | USD per million tokens for the budget guard. Must be positive with a real LLM, or the run refuses to start. Use upper bounds. |
| `METAFEED_RUN_BUDGET_USD` | `0.20` | Hard cap per run. Each call (and each retry) is refused before it is sent when spent + its estimate would pass the cap. The estimate is an upper bound (prompt UTF-8 bytes and the full output cap at the configured prices). A failed attempt counts its estimate as spent; a success counts the gateway-reported cost. Calls that cost more than estimated are flagged (`over_estimate`) and `metafeed status` warns. |
| `METAFEED_REFRESH_MINUTES` | `360` | Feed refresh interval; doubles per consecutive failure (max x16) |
| `METAFEED_WORKER_INTERVAL_HOURS` | `6` | Worker cycle |
| `METAFEED_JUDGE_TOP_N`, `METAFEED_FEED_CAP`, `METAFEED_WINDOW_HOURS` | `30`, `15`, `36` | Judge calls per project per day (re-judging after a reaction counts); feed size; "new" window |
| `METAFEED_OUTSIDE_MAX` | `5` | Most outside suggestions in one day's feed |
| `METAFEED_FETCH_CATALOG` | `1` | Also fetch enabled catalog feeds (so outside suggestions exist) |
| `METAFEED_DEDUPE_THRESHOLD` | `0.5` | MinHash Jaccard threshold for the same story |
| `METAFEED_USER_CALLS_PER_DAY`, `METAFEED_USER_CALL_BUDGET_USD` | `30`, `0.01` | Per user and UTC day, the number of LLM calls in the assistant, ask and rewrite together; and the spend cap of one such call. `why` and stored answers cost no call. |
| `METAFEED_LIBRARY_BASE_URL` | empty | Root of the Mirza toolkit API, for example `http://ai-toolkit-app-1:8000/api/ai/v1` inside Docker (network `traefik-net`) or `https://getmirza.ir/api/ai/v1` from outside. Empty turns the library sync off and Metafeed works alone. |
| `METAFEED_USSO_BASE_URL` | `https://sso.getmirza.ir` | Mirza sign-in service; JWKS at `<base>/.well-known/jwks.json` |
| `METAFEED_AUTH_FAKE_USER` | unset | Tests and local runs only: this id is the signed-in user. Refused when `METAFEED_ENV=production`. |
| `METAFEED_ENV` | `development` | Set `production` on any shared address |

## Data

`users`, `projects` (`user_id`, `library_id` (the Mirza library of the project, set when the sync is on), `title`, `topic`, `visibility`, `created`, cached `terms_cache`, and
`settings`: `outside_enabled` default true, `feed_cap` 3 to 15 with `METAFEED_FEED_CAP` as the
default, `in_all_feed` default true; a missing key means the default),
`project_sources` (`project_id`, `kind` rss|item, `url`, `source_id` or `item_id`,
`added_from_item_id`), `reactions` (`user_id`, `project_id`, `cluster_id`, `item_id`, `kind`
add|reject; `library_source_id` is the saved link in the Mirza library), `library_outbox` (library changes not yet sent: `user_id`, `op` project|story|archive, `project_id`, `status` pending|failed, `rev`, `attempts`, `next_try_at` (waits 1 min, 5 min, then 30 min after failures), `last_error`; holds no token), `library_leases` (one flush per user at a time), `likes` (`user_id`, `project_id`, `cluster_id`, `title`, `at`; private, unique per
user, project and story; taste for the judge, never a source), `seen` (`user_id`, `cluster_id`,
`at`; set when a post is opened or a reaction is made), `assist_cache` (`_id` =
`<story>:<action>`, `text`, `at`; the answer of the assistant actions `summary` and `notes`,
shared by all users; never expires; `ask` and rewrite are not cached), `user_calls` (`user_id`, `day`, `kind`, `cost`; one per LLM
call of a user, counted against the daily cap), `sources` (fetch registry: one per feed URL; catalog feeds have `catalog: true`),
`items` (unique by canonical URL; `image_url`, https only, and `kind` article|video, set on fetch), `clusters` (one story; cached `summary`; `rep_text` keeps
half-spaces for people and the LLM, `rep_text_norm` is the matching key only), `judgments` (per
project and story, with `taste_version`, `origin`, `day`), `feed_entries` (per project, day and
story; `outside`, `origin`, `reaction`), `shown` (first day each story reached a project's feed;
it never returns after that), `judge_usage` (judge calls per project and day), `llm_calls` (one per attempt: trace id, stage, project,
story, model, tokens, cost, cost source, latency; never prompt text), `jobs` (per run: per-stage
status, counts, errors, duration, calls, spend), `locks` (one run at a time).

## Mirza library

A project is a Mirza library. Creating a project makes a library with its title; renaming renames it;
deleting archives it (links are never deleted). «نگه دار» saves the story's source link in the
library (`client_ref` `metafeed-<project>-<story>`, so a repeat is safe); «نخواستم» after it removes
that link. The RSS source list stays in Metafeed. The call uses the caller's own sign-in token (the
`Authorization` bearer header, the `usso-access-token` cookie, or `x-api-key`); it is never stored or
logged. The Metafeed write comes first; each library change is sent after the response, with a 5 s
timeout. A failed change stays in `library_outbox` and is sent again on the same user's next signed-in
request. Every sync writes a log line (`stage` library: user, project, operation, result).

## Source rules

- Catalog feeds are RSS only. Each has a `terms_note`; the owner must confirm terms.
- robots.txt is read per host (RFC 9309: 4xx means no restrictions, 5xx blocks fetching) and
  `Crawl-delay` is honoured. Disallowed sources are recorded as failures and not fetched.
- A failing source or article never stops the run; its failure is on the source record. A single
  article that failed 3 times is not fetched again (`metafeed status` lists it).
- A story is shown to a project only when its lead item's feed is readable by that project, and
  links from feeds the project may not read are removed. Readability is checked again at
  assembly, so a feed that turns private stops reaching others at once.
