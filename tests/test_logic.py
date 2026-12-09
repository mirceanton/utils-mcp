import random
from datetime import UTC, date, timedelta

import pytest

from utils_mcp.logic import UtilityError, calculate, current_datetime, date_add, date_diff, resolve_period


@pytest.mark.parametrize(
    ("period", "ref", "expected"),
    [
        ("today", date(2026, 1, 15), ("2026-01-15", "2026-01-15")),
        ("yesterday", date(2026, 1, 15), ("2026-01-14", "2026-01-14")),
        ("this_week", date(2026, 1, 1), ("2025-12-29", "2026-01-04")),
        ("last_week", date(2026, 1, 1), ("2025-12-22", "2025-12-28")),
        ("this_month", date(2026, 1, 15), ("2026-01-01", "2026-01-31")),
        ("last_month", date(2026, 1, 15), ("2025-12-01", "2025-12-31")),
        ("this_quarter", date(2026, 3, 31), ("2026-01-01", "2026-03-31")),
        ("last_quarter", date(2026, 1, 15), ("2025-10-01", "2025-12-31")),
        ("this_year", date(2026, 2, 1), ("2026-01-01", "2026-12-31")),
        ("last_year", date(2026, 2, 1), ("2025-01-01", "2025-12-31")),
        ("month_to_date", date(2026, 1, 15), ("2026-01-01", "2026-01-15")),
        ("quarter_to_date", date(2026, 1, 15), ("2026-01-01", "2026-01-15")),
        ("year_to_date", date(2026, 1, 15), ("2026-01-01", "2026-01-15")),
        ("last_n_days", date(2026, 1, 15), ("2026-01-13", "2026-01-15")),
        ("last_n_months", date(2026, 1, 15), ("2025-10-01", "2025-12-31")),
    ],
)
def test_periods(period, ref, expected):
    start, end, _ = resolve_period(period, ref, 3 if period.startswith("last_n_") else None)
    assert (start.isoformat(), end.isoformat()) == expected


def test_calendar_and_timezone():
    assert date_add(date(2028, 2, 29), years=1) == date(2029, 2, 28)
    from datetime import datetime

    result = current_datetime("Europe/Bucharest", datetime(2026, 12, 31, 23, 30, tzinfo=UTC))
    assert result["date"] == "2027-01-01"
    assert result["utc_offset"] == "+02:00"


def test_date_diff_signs():
    assert date_diff(date(2026, 1, 2), date(2026, 1, 5)) == {"days": 3, "weeks": 0.43, "business_days": 1}
    assert date_diff(date(2026, 1, 5), date(2026, 1, 2)) == {
        "days": -3,
        "weeks": -0.43,
        "business_days": -1,
    }
    assert date_diff(date(2026, 1, 5), date(2026, 1, 9))["business_days"] == 4
    assert date_diff(date(2026, 1, 9), date(2026, 1, 5))["business_days"] == -4


def test_date_diff_business_days_matches_loop_and_scales_to_extremes():
    rng = random.Random(20261209)
    base = date(2026, 1, 1).toordinal()
    for _ in range(100):
        start = date.fromordinal(base + rng.randrange(3650))
        end = date.fromordinal(base + rng.randrange(3650))
        delta = (end - start).days
        step = 1 if delta >= 0 else -1
        loop_business = (
            sum(1 for offset in range(abs(delta)) if (start + timedelta(days=step * offset)).weekday() < 5)
            * step
        )
        assert date_diff(start, end)["business_days"] == loop_business

    extreme = date_diff(date.min, date.max)
    assert extreme["days"] == 3_652_058
    assert extreme["business_days"] == 2_608_614


def test_decimal_calculation():
    assert calculate("0.1+0.2") == "0.3"
    assert calculate("sum(12.50, 7.25, -3.10)") == "16.65"
    assert calculate("round(2.675, 2)") == "2.68"
    assert calculate("1E+2") == "100"
    assert calculate("10**50") == "1" + "0" * 50
    assert calculate("10**100") == "1E+100"
    assert calculate("1e999999") == "1E+999999"
    assert calculate("1e-999999") == "1E-999999"
    assert len(calculate("((9**100)**100)**100")) < 100


@pytest.mark.parametrize(
    "expr", ["__import__('os')", "a+1", "(1).real", '"x"', "[1,2]", "2**1000", "1/0", "1" * 3000, "1_000"]
)
def test_unsafe_calculation_rejected(expr):
    with pytest.raises(UtilityError):
        calculate(expr)
