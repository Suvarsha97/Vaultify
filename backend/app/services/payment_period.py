"""Which dates a question about payments is about, and which payments fall in them.

    "How many dues do I have in December?"   -> 1 Dec - 31 Dec (this year, or next year if
                                                December has already passed)
    "What do I have to pay this month?"      -> today - the last day of this month
    "Any bills next month?"                  -> the whole of next month
    "Payments in the next 30 days?"          -> today - today + 30 days
    "What payments are due this week?"       -> the next 7 days (also the default)

Monthly payments are stored once, with their NEXT due date, so a period longer than a
month counts each monthly payment once per month it falls in (rent on the 5th of every
month appears in December and again in January). Fixed rules only: no AI decides dates.
"""

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import PaymentFrequency
from app.db.models import ScheduledPayment

DEFAULT_DAYS = 7
MAX_DAYS = 366  # Penny looks at most a year ahead

_MONTHS = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}
_MONTHS.update({name.lower(): number for number, name in enumerate(calendar.month_abbr) if name})
_MONTHS["sept"] = 9
_MONTH_NAMES = sorted(_MONTHS, key=len, reverse=True)  # "september" before "sep"
# "may" is also an ordinary word ("may I know..."): it counts as a month only after a
# preposition ("in May") or before a year ("May 2027"). Every other name counts anywhere.
_MONTH = re.compile(
    r"\b(?:(?P<prep>in|for|of|during|till|until|by|before|from)\s+(?:the\s+month\s+of\s+)?)?"
    r"(?P<name>" + "|".join(_MONTH_NAMES) + r")\b\.?(?:\s*,?\s*(?P<year>20\d\d))?"
)
_COUNT = re.compile(
    r"\b(?:next|coming|upcoming|following|within|in)?\s*"
    r"(?P<n>\d{1,3})\s*(?P<unit>days?|weeks?|months?)\b"
)


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # inclusive
    label: str  # "in the next 7 days", "in December 2026", "for the rest of November 2026"
    past: bool = False  # the whole period is before today (nothing scheduled can be due)


def _month_end(day: date) -> date:
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


def _shift_month(year: int, month: int, by: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + by
    return index // 12, index % 12 + 1


def _on_day(year: int, month: int, day: int) -> date:
    """That day of the month, or the month's last day if it is shorter (31 -> 30 Nov)."""
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _next_days(today: date, days: int) -> Period:
    days = max(1, min(days, MAX_DAYS))
    word = "day" if days == 1 else "days"
    return Period(today, today + timedelta(days=days), f"in the next {days} {word}")


def _whole_month(year: int, month: int, today: date) -> Period:
    first = date(year, month, 1)
    last = _month_end(first)
    name = f"{calendar.month_name[month]} {year}"
    if last < today:
        return Period(first, last, f"in {name}", past=True)
    if first <= today:
        return Period(today, last, f"for the rest of {name}")
    return Period(first, last, f"in {name}")


def period_for(message: str, today: date | None = None) -> Period:
    """The dates a payments question is about (the next 7 days when it names none)."""
    today = today or date.today()
    text = " ".join(message.lower().split())

    if re.search(r"\btoday\b", text):
        return Period(today, today, "today")
    if re.search(r"\btomorrow\b", text):
        day = today + timedelta(days=1)
        return Period(day, day, "tomorrow")
    if re.search(r"\b(this|current|rest of the|end of the|end of this) month\b", text):
        return _whole_month(today.year, today.month, today)
    if re.search(r"\bnext month\b", text):
        return _whole_month(*_shift_month(today.year, today.month, 1), today)
    if re.search(r"\bnext week\b", text):
        start = today + timedelta(days=7 - today.weekday())  # next Monday
        end = start + timedelta(days=6)
        return Period(start, end, f"next week ({start.day} {start:%b} - {end.day} {end:%b})")
    if re.search(r"\b(this|current|rest of the|end of the|end of this) year\b", text):
        end = min(date(today.year, 12, 31), today + timedelta(days=MAX_DAYS))
        return Period(today, end, f"for the rest of {today.year}")

    count = _COUNT.search(text)
    if count:
        n, unit = int(count["n"]), count["unit"].rstrip("s")
        if unit == "week":
            return _next_days(today, n * 7)
        if unit == "month":
            year, month = _shift_month(today.year, today.month, n)
            end = min(_on_day(year, month, today.day), today + timedelta(days=MAX_DAYS))
            word = "month" if n == 1 else "months"
            return Period(today, end, f"in the next {n} {word}")
        return _next_days(today, n)

    for match in _MONTH.finditer(text):
        name = match["name"]
        if name == "may" and not (match["prep"] or match["year"]):
            continue  # "may I know..." is not the month
        month = _MONTHS[name]
        if match["year"]:
            year = int(match["year"])
        else:  # the next time this month comes round (this month counts as now)
            year = today.year if month >= today.month else today.year + 1
        return _whole_month(year, month, today)

    return _next_days(today, DEFAULT_DAYS)


def occurrences(payment: ScheduledPayment, period: Period, today: date) -> list[date]:
    """The dates this payment is due within the period. A monthly payment repeats on the
    same day each month; a past date has already been paid (simulated auto-pay)."""
    first = payment.due_date
    if payment.frequency != PaymentFrequency.MONTHLY:
        return [first] if today <= first and period.start <= first <= period.end else []
    found: list[date] = []
    for step in range(0, 40):  # at most a little over three years of months
        year, month = _shift_month(first.year, first.month, step)
        due = _on_day(year, month, first.day)
        if due > period.end:
            break
        if due >= today and due >= period.start:
            found.append(due)
    return found


def due_in(
    db: Session, customer_id: int, period: Period, today: date | None = None
) -> list[tuple[date, ScheduledPayment]]:
    """Every (date, payment) in the period, in date order."""
    today = today or date.today()
    payments = db.scalars(
        select(ScheduledPayment)
        .where(ScheduledPayment.customer_id == customer_id)
        .order_by(ScheduledPayment.payment_id)
    )
    found = [(day, p) for p in payments for day in occurrences(p, period, today)]
    return sorted(found, key=lambda item: (item[0], item[1].payment_id))
