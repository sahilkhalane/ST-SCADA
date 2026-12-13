# Simulated workload results

Measurements on 13 December 2026. These are development observations, not production capacity guarantees. No customer network, industrial device or production dataset was used.

The Cloud VM reported AMD EPYC 7763, a four-CPU quota, 16 GiB cgroup limit, Debian 13, Python 3.12.14, Node 24.22.3 and Chromium 156.0.8078.79. Headless Chromium, acquisition, API and databases shared the host. Other development and build tasks ran during portions of the tests.

## Reference implementation

[legacy.py](../benchmarks/legacy.py) ran the reference server at 86deeaeeab6cafd44cc033a3ecdd1e16fed74583 against MongoDB 7 in a private loopback container. It seeded 1,000 tags and measured the existing simulator, with no browser viewers. Five batches produced 5,000 readings. The intervals were 4.906, 6.912, 4.778 and 4.992 s. Its configured sleep was two seconds after loop processing. This baseline measures the acquisition loop only. It cannot establish an end-to-end speedup relative to the next test.

## Fifteen-minute stress run

[Browser harness](../frontend/perf/run.mjs) and [minute samples](../benchmarks/results.json). A separate PostgreSQL 16 Alpine container, worker and API processed 1,000 active signals, targeting one update per tag per second. Ten Chromium pages in one context each subscribed to 150 signals and rendered 150 SVG Value instruments at 1560 × 960. The controlled harness uses the real Value component, authenticated WebSocket and a synchronous React commit. It omits the navigation shell, general-purpose editor and complex animated machinery. Frames are measured from source sample timestamp through two animation frame callbacks. These callbacks include browser scheduling delays and are a paint proxy.

| Measure | Observed |
|---|---|
| Observation interval | 900.102 seconds |
| Rows stored within the 900-second measurement window | 900,000 |
| Timestamps and batch sizes | 900 timestamps, minimum and maximum 1,000 rows per batch |
| Connected viewers at final sample | 10 |
| Visible SVG instruments at each recorded sample | 1,500 across 10 pages |
| WebSocket sequence breaks detected | 0 |
| Frame callbacks, including initial frames | 9,024 |
| Cumulative p95 sample to frame | **2,314 ms**, missed the 1,000 ms target |
| Summed JS heap at minute samples | 49 MB initially, 41 MB at end |

The count reconciliation covers the simulated source. A current-value feed can coalesce multiple changes and is not a replay mechanism. The heap figures do not measure all browser, worker or database memory. There is no multi-day soak result. To repeat, create a separate empty database named scada_benchmark, provide its DATABASE_URL and ADMIN_PASSWORD, run alembic upgrade head, python -m app.database.partitions and python -m app.database.benchmark from backend. Start its worker and API on loopback port 8102 with COOKIE_SECURE=false. From frontend run node perf/run.mjs with the same ADMIN_PASSWORD and CHROME pointing to a local Chromium executable.

The SQL check used a fixed UTC interval and grouped by acquisition timestamp.

```sql
SELECT min(n), max(n), sum(n), count(*)
FROM (
 SELECT ts, count(*) AS n FROM readings
 WHERE ts >= '2026-12-13T17:05:05.646Z' AND ts < '2026-12-13T17:20:05.646Z'
 GROUP BY ts
) measured;
```

A separate [diagnostic run](../benchmarks/independent.json) used ten independent browser contexts. At 60 seconds, p95 through DOM commit was 764 ms and the second-frame p95 was 850 ms. The Cloud disk fault interrupted this follow-up before its planned second minute. This short observation does not supersede the completed test. Browser tab scheduling deserves further profiling.

## Editor and history

Subsequent measurements used a freshly initialized PostgreSQL 16.16 instance in writable temporary memory after the original Cloud disk stopped accepting writes.

| Workload | Median | p95 | Interpretation |
|---|---:|---:|---|
| [Development editor](../benchmarks/editor-dev.json) | 134.5 ms | 265.7 ms | Before symbol library memoization |
| [Production frontend with another browser test](../benchmarks/editor-concurrent.json) | 56.1 ms | 136.4 ms | Missed 100 ms |
| [Production frontend in isolation](../benchmarks/editor.json) | 48.7 ms | 82.5 ms | Met 100 ms in this run |
| Single-tag warm 24-hour API trend | 384.9 ms | 502.4 ms | Met two seconds for the API only |

[Editor test](../frontend/perf/editor.mjs) creates a temporary diagram with 150 bound value objects at 1920 × 1080. It measures 100 alternating synthetic arrow-key moves from keydown to SVG transform change plus two animation frames. The test removes its diagram afterwards. Set ADMIN_EMAIL, ADMIN_PASSWORD, BASE_URL and CHROME to the isolated demo values, then run node perf/editor.mjs in frontend. Build mode and concurrent workload varied. No improvement is attributed to a single change. Pointer drag, dense piping and 4K interaction latency remain unmeasured.

[Trend test](../benchmarks/trend.py) ran an authenticated in-process ASGI request over 86,400 one-second synthetic points, one tag and 650 buckets. There were 1,300 extrema points returned. The first request took 492.0 ms. The ten warm response times in milliseconds were 388.6, 370.9, 355.0, 436.9, 351.3, 374.4, 415.9, 502.4, 381.3 and 425.3. The p95 uses nearest rank. Network transit and ECharts paint are excluded. For reproduction, use another fresh scada_benchmark database prepared by the benchmark seed with the worker stopped, and run PYTHONPATH=. python ../benchmarks/trend.py from backend.

## Phase 2 follow-up

The [15-minute rerun](../benchmarks/sustained.json) used 10 independent Chromium contexts with a single test identity, one visible page per context, 150 bound SVG values per page, 1,000 one-second simulated tags and the same frame proxy. Shared feed snapshots coalesce changes across viewers. Set SEPARATE=1, MINUTES=15 and RESULTS to a new file path for the browser harness. Readings were counted over the half-open interval starting at 2026-12-13T19:25:47.482Z and ending 900 seconds later.

| Measure | Observed |
|---|---|
| Duration | 900.167 seconds |
| Database | 900 batches of exactly 1,000 rows, 900,000 total |
| Browser | 9,020 callbacks across 10 connected viewers, zero sequence gaps |
| Sample to React commit / second frame p95 | 333 ms / 391 ms |
| Summed sampled JS heap | 37–44 MB, 43 MB at completion |
| Eight concurrent warm API trends | 218 ms maximum over 16 minute samples, 21–921 minimum source points per line in a 24-hour query window |

A separate 24-hour test queried 8 synthetic series of 86,400 one-second readings each with 650 buckets. Authenticated ASGI requests ran concurrently on the local PostgreSQL restore. The first group took 1,142 ms. Warm groups took 1,055, 955, 1,010, 1,173, 1,121 and 950 ms. The API result excludes wire latency and chart rendering.

The [first editor pass](../benchmarks/editor-operations.json) exceeded 100 ms p95. With memoized choices and reduced editor repaint scope, the [repeat](../benchmarks/editor-tuned.json) gave a 49 ms median, 92.4 ms p95 and 368.6 ms maximum over 100 interactions. Results vary with competing work. The full monitoring shell, long-running process memory, real network jitter and a 24-hour soak still need deployment testing.
