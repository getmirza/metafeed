# Metafeed v1 runbook

Only the service owner starts this stack on the real host.

## Start

1. Load the approved LLM settings into the current shell.

   Expected result: The shell has the base URL, API key, model, token prices, and run budget.

2. Export the settings.

   ```bash
   export METAFEED_LLM_BASE_URL METAFEED_LLM_API_KEY METAFEED_LLM_MODEL
   export METAFEED_LLM_REASONING_EFFORT METAFEED_LLM_PRICE_IN_PER_MTOK
   export METAFEED_LLM_PRICE_OUT_PER_MTOK METAFEED_RUN_BUDGET_USD METAFEED_LLM_NETWORK
   ```

   Expected result: Docker Compose can read the settings from the shell.

3. Start the stack.

   ```bash
   docker compose -f docker-compose.test.yml up -d --build
   ```

   Expected result: The `mongo`, `api`, and `worker` services start.

4. Load the catalog on the first start only.

   ```bash
   docker compose -f docker-compose.test.yml run --rm api metafeed catalog load
   ```

   Expected result: The command reports the number of catalog sources that it loaded.

5. Check the health endpoint.

   ```bash
   curl -i https://getmirza.ir/feed/api/v1/health
   ```

   Expected result: The response is HTTP 200 and `status` is `ok`.

v2 phase 1 adds no service, no environment variable that you must set, and no data migration.
New collections (`likes`, `seen`, `assist_cache`) and their indexes are created when the API or
worker starts. Item pictures arrive when a feed is next fetched (every `METAFEED_REFRESH_MINUTES`,
default 6 hours) or when a project run is started. Older stories keep no picture until then.
The web test address is `https://getmirza.ir/feed/`; `https://feed.getmirza.ir` redirects there.
After a v2 update, run the checks in `docs/v2/HUMAN_TEST.md`, "Start point" and part 1.

## Stop

1. Stop the stack.

   ```bash
   docker compose -f docker-compose.test.yml stop
   ```

   Expected result: All three services stop and the Mongo volume remains.

## Update

1. Save the current test image before the build.

   ```bash
   docker tag metafeed:test metafeed:previous
   ```

   Expected result: The current image is available as `metafeed:previous`.

2. Update the working tree to the approved revision.

   ```bash
   git pull --ff-only
   ```

   Expected result: The working tree contains the approved release.

3. Rebuild and start the stack.

   ```bash
   docker compose -f docker-compose.test.yml up -d --build
   ```

   Expected result: The API and worker use the new `metafeed:test` image.

4. Check the health endpoint.

   ```bash
   curl -i https://getmirza.ir/feed/api/v1/health
   ```

   Expected result: The response is HTTP 200 and `status` is `ok`.

5. Open `https://getmirza.ir/feed/` signed in.

   Expected result: The combined feed `همه` shows rows. After one fetch cycle, some rows show
   a picture.

## Roll back

1. Start the API and worker with the saved image.

   ```bash
   METAFEED_IMAGE_TAG=previous docker compose -f docker-compose.test.yml up -d --no-build api worker
   ```

   Expected result: The API and worker use `metafeed:previous`. Mongo and its data do not change.

2. Check the health endpoint.

   ```bash
   curl -i https://getmirza.ir/feed/api/v1/health
   ```

   Expected result: The response is HTTP 200 and `status` is `ok`.

## Read logs by trace ID

The API returns an `x-trace-id` response header. Application logs are JSON lines. Each line has
`ts`, `trace_id`, `stage`, and `event` fields. Other fields depend on the event.

1. Copy the `x-trace-id` value from the failed API response.

   Expected result: You have one trace ID for the request.

2. Search the API and worker logs.

   ```bash
   docker compose -f docker-compose.test.yml logs api worker | grep '<id>'
   ```

   Expected result: Matching JSON log lines show the request and its pipeline events.

## Interpret health results

The endpoint returns these fields:

1. Read `status`.

   Expected result: `ok` means the required checks passed. `unhealthy` means a required check failed.

2. Read `mongo`.

   Expected result: `true` means Mongo answered the ping. `false` means Mongo did not answer.

3. Read `last_job_finished_at`.

   Expected result: It is the finish time of the last run job, or `null` if no job has finished.

4. Read `worker_heartbeat_age_s`.

   Expected result: It is the worker heartbeat age in seconds, or `null` if no heartbeat exists.

HTTP 503 has two causes. Mongo did not answer, or the worker heartbeat is missing or older than two
worker intervals. The default limit is 12 hours.

1. Read the `mongo` value after HTTP 503.

   Expected result: `false` identifies a Mongo connection problem.

2. Read `worker_heartbeat_age_s` when `mongo` is `true`.

   Expected result: `null` or an age above the limit identifies a worker problem.

3. Read the service logs.

   ```bash
   docker compose -f docker-compose.test.yml logs mongo api worker
   ```

   Expected result: The logs show the connection or worker error to correct.

## When the feed is empty

1. Confirm that the page says `امروز چیز تازه‌ای برای این موضوع پیدا نشد.`

   Expected result: The run finished but found no eligible new story.

2. Check run and source status.

   ```bash
   docker compose -f docker-compose.test.yml run --rm api metafeed status
   ```

   Expected result: Recent jobs, run requests, worker age, and source failures are visible.

3. Open `منابع و تنظیمات` in the project.

   Expected result: The project topic and source list are visible.

4. Check that the topic describes the intended stories.

   Expected result: The topic is specific and accurate.

5. Check that the project has at least one valid RSS source.

   Expected result: At least one source can supply current stories.

6. Correct an invalid topic or source.

   Expected result: The project has useful inputs for the next run.

7. Select `ساخت فید` when the page offers it.

   Expected result: The page shows `در حال ساخت فید…` and then shows stories or the valid empty-feed message.

## When a source fails

1. Read the status output.

   ```bash
   docker compose -f docker-compose.test.yml run --rm api metafeed status
   ```

   Expected result: Each failed source appears on a `FAILING` or `FAILING ARTICLE` line.

2. Read `fails` and `last_error` on the relevant line.

   Expected result: You know the failure count and the last recorded cause.

3. Open the source URL from the host network.

   Expected result: The source responds, or its connection failure is confirmed.

4. Compare `last_error` with the source response and robots policy.

   Expected result: You identify whether the source is invalid, unavailable, or disallowed.

5. Correct or remove the source in `منابع و تنظیمات`.

   Expected result: The next eligible run no longer uses the bad source.

## When the LLM budget is hit

1. Read the status output.

   ```bash
   docker compose -f docker-compose.test.yml run --rm api metafeed status
   ```

   Expected result: The latest job is `partial` and shows its spend and guard estimate.

2. Search the job trace ID in the logs.

   ```bash
   docker compose -f docker-compose.test.yml logs api worker | grep '<id>'
   ```

   Expected result: A `stage_budget_stop` event shows the cap, spend, and next-call estimate.

3. Verify the configured token prices against the LLM provider prices.

   Expected result: The guard uses correct upper-bound prices.

4. Decide whether the remaining work justifies a higher spend cap.

   Expected result: The owner has an approved cap or keeps the current cap.

5. Export the approved `METAFEED_RUN_BUDGET_USD` value before the next start.

   Expected result: New API and worker containers receive the approved cap.
