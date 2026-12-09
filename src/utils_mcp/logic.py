"""Pure date and exact decimal utility functions."""

from __future__ import annotations

import ast
import calendar
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, DecimalException, localcontext
from zoneinfo import ZoneInfo


class UtilityError(ValueError):
    """Invalid tool argument or unsupported expression."""


def current_datetime(timezone: str, instant: datetime) -> dict[str, object]:
    try:
        local = instant.astimezone(ZoneInfo(timezone))
    except Exception:
        raise UtilityError(
            f"Invalid timezone {timezone!r}; use an IANA name such as Europe/Bucharest."
        ) from None
    offset = local.strftime("%z")
    return {
        "datetime": local.isoformat(),
        "date": local.date().isoformat(),
        "time": local.strftime("%H:%M:%S"),
        "weekday": local.strftime("%A"),
        "iso_week": local.isocalendar().week,
        "timezone": timezone,
        "utc_offset": f"{offset[:3]}:{offset[3:]}",
        "unix": int(local.timestamp()),
    }


def resolve_period(period: str, today: date, n: int | None = None) -> tuple[date, date, str]:
    if period in ("last_n_days", "last_n_months"):
        if n is None or not 1 <= n <= 3660:
            raise UtilityError("n is required for last_n periods and must be between 1 and 3660.")
    elif n is not None:
        raise UtilityError("n is only accepted for last_n_days and last_n_months.")
    month_start = today.replace(day=1)
    quarter_month = ((today.month - 1) // 3) * 3 + 1
    quarter_start = date(today.year, quarter_month, 1)
    year_start = date(today.year, 1, 1)
    if period == "today":
        start = end = today
    elif period == "yesterday":
        start = end = today - timedelta(days=1)
    elif period == "this_week":
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=6)
    elif period == "last_week":
        end = today - timedelta(days=today.weekday() + 1)
        start = end - timedelta(days=6)
    elif period == "this_month":
        start = month_start
        end = date(today.year, today.month, calendar.monthrange(today.year, today.month)[1])
    elif period == "last_month":
        end = month_start - timedelta(days=1)
        start = end.replace(day=1)
    elif period == "this_quarter":
        start = quarter_start
        end = date(today.year, quarter_month + 2, calendar.monthrange(today.year, quarter_month + 2)[1])
    elif period == "last_quarter":
        end = quarter_start - timedelta(days=1)
        start = date(end.year, ((end.month - 1) // 3) * 3 + 1, 1)
    elif period == "this_year":
        start = year_start
        end = date(today.year, 12, 31)
    elif period == "last_year":
        start = date(today.year - 1, 1, 1)
        end = date(today.year - 1, 12, 31)
    elif period == "month_to_date":
        start = month_start
        end = today
    elif period == "quarter_to_date":
        start = quarter_start
        end = today
    elif period == "year_to_date":
        start = year_start
        end = today
    elif period == "last_n_days":
        start = today - timedelta(days=n - 1)
        end = today
    elif period == "last_n_months":
        end = month_start - timedelta(days=1)
        idx = today.year * 12 + today.month - 1 - n
        start = date(idx // 12, idx % 12 + 1, 1)
    else:
        raise UtilityError(f"Unsupported period {period!r}.")
    return start, end, period.replace("_", " ")


def add_months(value: date, months: int) -> date:
    idx = value.year * 12 + value.month - 1 + months
    year, month = divmod(idx, 12)
    month += 1
    return value.replace(year=year, month=month, day=min(value.day, calendar.monthrange(year, month)[1]))


def date_add(value: date, days: int = 0, weeks: int = 0, months: int = 0, years: int = 0) -> date:
    value = add_months(value, years * 12 + months)
    return value + timedelta(days=days + weeks * 7)


def date_diff(start: date, end: date) -> dict[str, object]:
    delta = (end - start).days
    span = abs(delta)
    weeks, remaining_days = divmod(span, 7)
    step = 1 if delta >= 0 else -1
    business = weeks * 5 + sum(
        1 for offset in range(remaining_days) if (start.weekday() + step * offset) % 7 < 5
    )
    if delta < 0:
        business = -business
    return {"days": delta, "weeks": round(delta / 7, 2), "business_days": business}


def calculate(expression: str) -> str:
    source = expression.strip()
    if len(source) > 2000 or not source or "_" in source:
        raise UtilityError(
            "Expression must be non-empty, at most 2000 characters, and contain no digit separators."
        )
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError:
        raise UtilityError("Invalid arithmetic expression.") from None

    def visit(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            segment = ast.get_source_segment(source, node)
            if segment is None:
                raise UtilityError("Invalid numeric literal.")
            return Decimal(segment)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = visit(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
        ):
            a, b = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow):
                if b != b.to_integral_value() or abs(b) > 100:
                    raise UtilityError("Exponent must be an integer with absolute value at most 100.")
                return a ** int(b)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div):
                return a / b
            if isinstance(node.op, ast.FloorDiv):
                return a // b
            return a % b
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"round", "abs", "min", "max", "sum"}
            and not node.keywords
        ):
            args = [visit(arg) for arg in node.args]
            if node.func.id == "round":
                if not 1 <= len(args) <= 2 or (len(args) == 2 and args[1] != args[1].to_integral_value()):
                    raise UtilityError("round expects round(x, ndigits=0).")
                digits = int(args[1]) if len(args) == 2 else 0
                return args[0].quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_EVEN)
            if node.func.id == "abs" and len(args) == 1:
                return abs(args[0])
            if node.func.id == "min" and args:
                return min(args)
            if node.func.id == "max" and args:
                return max(args)
            if node.func.id == "sum":
                return sum(args, Decimal(0))
        raise UtilityError(
            "Unsupported expression. Use numeric literals, arithmetic operators, "
            "and round/abs/min/max/sum only."
        )

    try:
        with localcontext() as ctx:
            ctx.prec = 50
            result = visit(tree.body)
            normalized = result.normalize()
            if normalized.is_zero() or -50 <= normalized.adjusted() <= 50:
                rendered = format(normalized, "f")
            else:
                rendered = format(normalized, "E")
            if "." in rendered:
                rendered = rendered.rstrip("0").rstrip(".")
            return rendered or "0"
    except (DecimalException, ZeroDivisionError, OverflowError):
        raise UtilityError(
            "Decimal arithmetic failed (possibly division by zero or out-of-range value)."
        ) from None
