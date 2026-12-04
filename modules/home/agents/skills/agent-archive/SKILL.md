---
name: agent-archive
description: "Load whenever there is a need to work with AI usage on this system or look at past agent data (sessions, threads, tool calls, shell commands, tokens, models, latency, or proxy traffic) across hosts. Queries the central ClickHouse session archive on Vesta instead of scanning local SQLite/JSONL stores."
---

# Agent Session Archive (ClickHouse)

Every host (`ceres`, `vesta`, `pallas`) ships its agent sessions hourly into ClickHouse on Vesta (`services.agent-archive`). Query it first whenever looking at AI usage, past commands, tool calls, tokens, or session history — including retired accounts (`.claude-remote`, `.codex-remote`, `.omp/profiles/*`) and offline hosts like `pallas`.

## Endpoint and Access

- **HTTP API**: `https://clickhouse.sgiath.dev/` (Nebula overlay only; no credentials needed — the `default` user is `readonly=2`).
- `clickhouse-client` is not on `PATH` on client hosts; query with `curl`:

```bash
curl -sS https://clickhouse.sgiath.dev/ --data-binary @- <<'SQL'
SELECT tool, count() AS rows, min(ts) AS first_ts, max(ts) AS last_ts
FROM agents.commands
WHERE ts >= '2025-01-01'
GROUP BY tool
ORDER BY rows DESC
FORMAT PrettyCompact
SQL
```

Use `FORMAT TabSeparatedWithNames` or `FORMAT JSONEachRow` when piping into Python/jq. Live dashboards over the same tables are in Grafana at `https://grafana.sgiath.dev` (folder `Agents`, definitions in `~/nixos/modules/nixos/services/agent-archive/dashboards/`).

## Tables and Views (Start Normalized)

Query the derived `agents` tables first; avoid scanning `archive.raw` unless you need raw records or a tool not yet normalized.

| Table / View | Engine & Sort Key | What It Contains |
| --- | --- | --- |
| `agents.commands` | `MergeTree`, `ORDER BY (tool, ts)` | One row per executed shell command across `claude`, `codex` (including commands run inside Codex code-mode scripts), `antigravity`, `opencode` (incl. Feb–Jun recovered hooks), `omp`, `omo`, `pi`, `prime`, `cursor`, `muse`, `grok`. Columns: `tool, host, session_id, request_id, call_id, ts, command, exit_code, duration_ms`. |
| `agents.tool_calls` | `MergeTree`, `ORDER BY (tool, ts)` | Every model-issued tool call (`tool, host, session_id, request_id, call_id, ts, name, input, is_error, output_bytes, duration_ms`). |
| `agents.requests` | `MergeTree`, `ORDER BY (tool, ts)` | Every model API request with disjoint token counts (`input_tokens`, `cache_read_tokens`, `cache_write_tokens`, `output_tokens`, `reasoning_tokens`), `account`, `is_subagent`, `model`, `cwd`, `duration_ms`, `ttft_ms`, `stop_reason`, `tool_calls`. |
| `agents.sessions` | `View` on `agents.requests` | Per `(tool, session_id)` summary: `host, account, is_subagent, model, cwd, started, last_request, requests` and token totals. Join `commands` / `tool_calls` here on `(tool, session_id)` when you need `cwd`, `model`, or `account`. Use `agents.opencode_recovered_sessions` for recovered Feb–Jun OpenCode hook sessions (no request rows). |
| `agents.cliproxy_requests` | `View` on `archive.cliproxy` | Near-real-time (1 s lag) upstream executions through CLIProxyAPI since 2026-11-06: `at, credential, provider, requested_model, model, response_model, failed, status_code, latency_ms, ttft_ms, reasoning_effort`, and token breakdown (`input_tokens` includes cache reads; `input_uncached_tokens` is fresh input). |
| `agents.claude_request_timing`, `agents.codex_response_timing`, `agents.tool_timing` | `View` on `otel.*` | Near-real-time OpenTelemetry timing for Claude Code and Codex since 2026-10-14 (`duration_ms`, `ttft_ms`, tool `execution_ms` vs permission `blocked_ms`). Raw tables: `otel.otel_traces`, `otel.otel_logs`. |
| `archive.raw` | `ReplacingMergeTree(position)`, `PARTITION BY toYYYYMM(ingested_at)`, `ORDER BY (tool, host, source, generation, key)` | Verbatim backup of all shipped stores (~10M+ rows / ~9 GiB), including tools not normalized in `agents.*`: `t3` (`.t3/userdata/statev2.sqlite#orchestration_events`), `hermes`, `zed` (zstd+base64 `data`), `browse`, `openclaw`, `goose`, `fx`, plus full tool outputs/artifacts and Cursor workspace prompts. |

List all views and sizes anytime with:

```sql
SELECT database, name, engine, total_rows, formatReadableSize(total_bytes) AS size
FROM system.tables
WHERE database IN ('archive', 'agents', 'otel')
ORDER BY database, name
FORMAT PrettyCompact
```

## Querying Efficiently

1. **Filter on the sort key first.** On `agents.{commands,tool_calls,requests}`, filter by `ts` (and `tool` when known). On `archive.raw`, always filter by `tool` (and `host` / `source` / `ingested_at` when possible) before parsing `record`.
2. **Deduplicate `archive.raw` with `argMax`, not `FINAL`.** `archive.raw` is partitioned by ingest month, so `ReplacingMergeTree` only collapses within one month:
   ```sql
   SELECT host, source, key, argMax(record, position) AS record
   FROM archive.raw
   WHERE tool = 'hermes' AND source LIKE '%#sessions'
   GROUP BY host, source, generation, key
   ```
3. **Filter out epoch-0 timestamps.** `grok` (and a few early `codex` rows) store `1970-01-01 00:00:00` in `agents.commands` when the source lacked a timestamp. Include `ts >= '2025-01-01'` in date-range and time-series queries.
4. **Watch for non-execution text matches in `agents.commands`.** Substring or regex matches on `command` also hit heredocs, `rg`/`grep`, and inline scripts writing docs. Exclude or inspect those when counting real invocations of a CLI tool.
5. **Check freshness before falling back to local stores.**
   - Host shippers (`agent-archive.timer`) run hourly (`:00` + up to 10 m jitter); `agents.{requests,tool_calls,commands}` refresh hourly at `:30`. Check `SELECT view, last_success_time, next_refresh_time FROM system.view_refreshes`.
   - `otel.*` and `agents.cliproxy_requests` are near-real-time.
   - Only read local stores directly (e.g. `~/.t3/userdata/statev2.sqlite` read-only via `sqlite3.connect('file:...?mode=ro', uri=True)`) when you need activity from the last ~90 minutes or T3-only projections (thread titles, parent/subagent lineage, `scheduled_tasks`) not yet normalized into `agents.*`.

## Common Patterns

**Find shell commands across all hosts and harnesses with project `cwd`:**

```sql
SELECT
    c.ts,
    c.host,
    c.tool,
    s.cwd,
    left(c.command, 200) AS cmd
FROM agents.commands AS c
LEFT JOIN agents.sessions AS s USING (tool, session_id)
WHERE c.ts >= now() - INTERVAL 60 DAY
  AND positionCaseInsensitive(c.command, 'kubectl') > 0
ORDER BY c.ts DESC
LIMIT 50
FORMAT TabSeparatedWithNames
```

**Weekly token and request usage by tool/model:**

```sql
SELECT
    toStartOfWeek(ts, 1) AS week,
    tool,
    model,
    count() AS requests,
    sum(input_tokens + cache_read_tokens + cache_write_tokens + output_tokens) AS total_tokens
FROM agents.requests
WHERE ts >= now() - INTERVAL 8 WEEK
GROUP BY week, tool, model
ORDER BY week DESC, requests DESC
FORMAT PrettyCompact
```

## Source Definitions

When checking exact column extraction, parser edge cases, or which local stores are shipped:

- Server config, ClickHouse users, and OTel collector: `~/nixos/modules/nixos/services/agent-archive.nix`
- Raw and per-tool SQL schemas: `~/nixos/modules/nixos/services/agent-archive/*.sql`
- Host shipper (`SOURCES` and `--discover`): `~/nixos/modules/home/agents/archive.nix` and `~/nixos/modules/home/agents/archive/ship.py`
