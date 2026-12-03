"""In-memory data store used instead of a real database."""
from dataclasses import dataclass


@dataclass
class User:
    id: int
    email: str
    password_hash: str
    session_version: int = 1


USERS: dict[int, User] = {
    1: User(id=1, email="anna@example.com", password_hash="hash:secret1"),
    2: User(id=2, email="bo@example.com", password_hash="hash:secret2"),
}

ORDERS: list[dict] = [
    {"id": 101, "user_id": 1, "amount": 250.0, "quantity": 5, "status": "paid", "date": "2026-11-02"},
    {"id": 102, "user_id": 1, "amount": 0.0, "quantity": 0, "status": "refunded", "date": "2026-11-15"},
    {"id": 103, "user_id": 2, "amount": 90.0, "quantity": 3, "status": "paid", "date": "2026-11-20"},
]


def get_user(user_id: int) -> User | None:
    return USERS.get(user_id)


def find_user_by_email(email: str) -> User | None:
    for user in USERS.values():
        if user.email == email:
            return user
    return None


def get_orders(user_id: int) -> list[dict]:
    return [order for order in ORDERS if order["user_id"] == user_id]


def get_order_ids(user_id: int) -> list[int]:
    return [order["id"] for order in ORDERS if order["user_id"] == user_id]


def get_order(order_id: int) -> dict | None:
    for order in ORDERS:
        if order["id"] == order_id:
            return order
    return None
