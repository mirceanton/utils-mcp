# utils-mcp

A small MCP server for reliable local date/time answers, relative-period resolution, calendar arithmetic, and exact decimal calculations. Use it instead of guessing today's date or doing money arithmetic in binary floats.

## Tools

- `get_current_datetime(timezone?)` — current date/time with timezone offset and ISO week.
- `resolve_period(period, n?, timezone?, reference_date?)` — inclusive dates for calendar periods. Weeks are ISO Monday–Sunday. `last_n_days` ends today (inclusive); `last_n_months` means the previous full calendar months, excluding the current month.
- `date_add(date, days?, weeks?, months?, years?)` — calendar-aware date arithmetic, clamping month/year overflow to month end.
- `date_diff(start, end)` — signed elapsed days/weeks and signed business days (start inclusive, end exclusive).
- `calculate(expression)` — safe exact decimal arithmetic. `round` uses `ROUND_HALF_EVEN`.

## Configuration

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `DEFAULT_TIMEZONE` | `Europe/Bucharest` | Default IANA timezone |
| `HOST` | `0.0.0.0` | Bind address |
| `PORT` | `8080` | HTTP port |
| `LOG_LEVEL` | `INFO` | Logging verbosity |

## Run

With [uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run utils-mcp
```

With Docker:

```sh
docker build -t utils-mcp .
docker run --rm --read-only --tmpfs /tmp -p 8080:8080 utils-mcp
```

Health check: `GET /healthz`. MCP endpoint: `POST /mcp`.

OpenCode v2 configuration:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "utils": {
        "type": "remote",
        "url": "http://localhost:8080/mcp",
        "oauth": false
      }
    }
  }
}
```

## Development

```sh
uv sync
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```
