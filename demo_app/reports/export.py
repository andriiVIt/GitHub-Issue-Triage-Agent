"""CSV export of a user's orders."""
from demo_app import db
from demo_app.reports.filters import filter_by_date


def format_row(order: dict) -> str:
    unit_price = order["amount"] / order["quantity"]
    return f'{order["id"]},{order["date"]},{order["quantity"]},{unit_price:.2f},{order["amount"]:.2f}'


def build_csv(user_id: int, start: str | None = None, end: str | None = None) -> str:
    orders = db.get_orders(user_id)
    if start and end:
        orders = filter_by_date(orders, start, end)

    lines = ["id,date,quantity,unit_price,amount"]
    lines += [format_row(order) for order in orders]
    return "\n".join(lines)
