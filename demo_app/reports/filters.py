"""Filtering helpers for reports."""
from datetime import datetime

DATE_FORMAT = "%Y-%m-%d"


def parse_date(value: str) -> datetime:
    return datetime.strptime(value, DATE_FORMAT)


def filter_by_date(orders: list[dict], start: str, end: str) -> list[dict]:
    start_date = parse_date(start)
    end_date = parse_date(end)
    return [order for order in orders if start_date <= parse_date(order["date"]) <= end_date]
