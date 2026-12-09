"""MCP server exposing date and exact decimal utilities."""

from __future__ import annotations

import logging
import os
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import starlette.requests
import starlette.responses
import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field

from .config import Settings, load_settings
from .logic import UtilityError, current_datetime
from .logic import calculate as evaluate
from .logic import date_add as add_date
from .logic import date_diff as diff_dates
from .logic import resolve_period as get_period

logger = logging.getLogger(__name__)
PERIODS = Literal[
    "today",
    "yesterday",
    "this_week",
    "last_week",
    "this_month",
    "last_month",
    "this_quarter",
    "last_quarter",
    "this_year",
    "last_year",
    "month_to_date",
    "quarter_to_date",
    "year_to_date",
    "last_n_days",
    "last_n_months",
]
INSTRUCTIONS = (
    "Call get_current_datetime instead of assuming today's date. "
    "Use resolve_period for relative periods, and calculate for any money arithmetic."
)


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ToolError(f"Invalid date {value!r}; use YYYY-MM-DD.") from None


def create_server(settings: Settings, clock=None) -> MCPServer:
    """Create the configured server. clock is injectable and should return an aware datetime."""
    now = clock or (lambda: datetime.now(UTC))
    server = MCPServer(name="utils", instructions=INSTRUCTIONS)
    annotation = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)

    @server.tool(
        name="get_current_datetime",
        description=(
            "Get the current date and time in an IANA timezone, including offset, weekday, "
            "ISO week, and Unix timestamp. Defaults to configured timezone."
        ),
        annotations=annotation,
        structured_output=True,
    )
    def get_current_datetime(
        timezone: Annotated[
            str | None,
            Field(description="IANA timezone such as Europe/Bucharest; defaults to server configuration."),
        ] = None,
    ) -> dict[str, object]:
        """Return current local datetime fields; invalid timezones produce a useful error."""
        try:
            return current_datetime(timezone or settings.default_timezone, now())
        except UtilityError as exc:
            raise ToolError(str(exc)) from None

    @server.tool(
        name="resolve_period",
        description=(
            "Resolve a relative calendar period to inclusive YYYY-MM-DD dates. Weeks are ISO "
            "Monday–Sunday. last_n_days ends today (inclusive); last_n_months means "
            "the full calendar months before this month. reference_date overrides today."
        ),
        annotations=annotation,
        structured_output=True,
    )
    def resolve_period(
        period: PERIODS,
        n: Annotated[
            int | None,
            Field(description="Required 1..3660 for last_n_days/last_n_months; forbidden otherwise."),
        ] = None,
        timezone: str | None = None,
        reference_date: Annotated[
            str | None, Field(description="Optional YYYY-MM-DD date to use as today.")
        ] = None,
    ) -> dict[str, object]:
        """Return period start/end, inclusive day count, label, reference date, and timezone."""
        zone = timezone or settings.default_timezone
        try:
            ZoneInfo(zone)
        except Exception:
            raise ToolError(
                f"Invalid timezone {zone!r}; use an IANA name such as Europe/Bucharest."
            ) from None
        ref = _date(reference_date) if reference_date else now().astimezone(ZoneInfo(zone)).date()
        try:
            start, end, label = get_period(period, ref, n)
        except UtilityError as exc:
            raise ToolError(str(exc)) from None
        return {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "days": (end - start).days + 1,
            "label": label,
            "reference_date": ref.isoformat(),
            "timezone": zone,
        }

    @server.tool(
        name="date_add",
        description=(
            "Add signed days, weeks, months, or years to an ISO date. "
            "Month/year overflow clamps to month end."
        ),
        annotations=annotation,
        structured_output=True,
    )
    def date_add(date: str, days: int = 0, weeks: int = 0, months: int = 0, years: int = 0) -> dict[str, str]:
        """Return the resulting ISO date and weekday."""
        result = add_date(_date(date), days, weeks, months, years)
        return {"date": result.isoformat(), "weekday": result.strftime("%A")}

    @server.tool(
        name="date_diff",
        description=(
            "Compare two ISO dates. days is end minus start; business_days count weekdays "
            "from start inclusive to end exclusive, with sign."
        ),
        annotations=annotation,
        structured_output=True,
    )
    def date_diff(start: str, end: str) -> dict[str, object]:
        """Return signed days, weeks rounded to two decimals, and signed business days."""
        return diff_dates(_date(start), _date(end))

    @server.tool(
        name="calculate",
        description=(
            "Evaluate safe exact decimal arithmetic. Supports + - * / // %, unary signs, "
            "integer powers |e|<=100, round (ROUND_HALF_EVEN), abs, min, max, sum. "
            "No names or other Python syntax. Results use plain decimal notation when the "
            "adjusted exponent is between -50 and 50 (or for zero), and scientific notation "
            "outside that range to keep results compact."
        ),
        annotations=annotation,
        structured_output=True,
    )
    def calculate(
        expression: Annotated[
            str,
            Field(
                description="Arithmetic expression up to 2000 characters; use decimal literals, e.g. 0.1+0.2."
            ),
        ],
    ) -> dict[str, str]:
        """Return the input expression and exact normalized decimal result."""
        try:
            return {"expression": expression, "result": evaluate(expression)}
        except UtilityError as exc:
            raise ToolError(str(exc)) from None

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(request: starlette.requests.Request) -> starlette.responses.Response:
        """Return a JSON health check payload."""
        return starlette.responses.JSONResponse({"status": "ok"})

    return server


def create_app(settings: Settings, clock=None):
    """Build the stateless streamable-HTTP Starlette app."""
    return create_server(settings, clock).streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True, json_response=True, host=settings.host
    )


def main() -> None:
    """Start the HTTP server."""
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = load_settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
