"""Small blocks of HTML shown on the dashboard."""
import time

from demo_app import db


def _load_order(order_id: int) -> dict:
    time.sleep(0.05)  # simulates a database round-trip
    return db.get_order(order_id)


def order_summary(user_id: int) -> str:
    order_ids = db.get_order_ids(user_id)
    orders = [_load_order(order_id) for order_id in order_ids]
    total = sum(order["amount"] for order in orders)
    return f"<p>{len(orders)} orders, total {total:.2f} DKK</p>"
