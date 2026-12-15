import base64
import datetime
import os
from typing import Tuple

from auth import derive_key
from database import get_connection

SAMPLE_USERS = [
    ("user1", "user1@splitsync.app", "9876543210", "password123"),
    ("Aarav", "aarav@splitsync.app", "9876543211", "password123"),
    ("Maya", "maya@splitsync.app", "9876543212", "password123"),
]


def _ensure_user(cursor, name: str, email: str, phone: str, password: str) -> int:
    cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
    row = cursor.fetchone()
    if row:
        return row["id"]

    salt = os.urandom(16)
    salt_b64 = base64.b64encode(salt).decode("utf-8")
    hash_b64 = derive_key(password, salt)
    cursor.execute(
        "INSERT INTO users (name, email, phone, salt, hash) VALUES (?, ?, ?, ?, ?)",
        (name, email, phone, salt_b64, hash_b64),
    )
    return cursor.lastrowid


def seed_demo_data(user_id: int = 0, force: bool = False) -> Tuple[bool, str]:
    """Seed the default sample user (user1) and sample trip data when not present."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE email = ?", ("user1@splitsync.app",))
        existing = cursor.fetchone()
        if existing and not force:
            return True, "Sample user already exists."

        with conn:
            u1_id = _ensure_user(cursor, *SAMPLE_USERS[0])
            aarav_id = _ensure_user(cursor, *SAMPLE_USERS[1])
            maya_id = _ensure_user(cursor, *SAMPLE_USERS[2])

            cursor.execute(
                "SELECT id FROM groups_data WHERE owner = ? AND name = ?",
                (u1_id, "Sample Weekend Trip"),
            )
            grp_row = cursor.fetchone()
            if grp_row:
                return True, "Sample data already seeded."

            cursor.execute(
                "INSERT INTO groups_data (name, category, description, owner, budget, budget_type) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "Sample Weekend Trip",
                    "Travel",
                    "Sample expenses across two months for quick testing.",
                    u1_id,
                    2500000,
                    "total",
                ),
            )
            group_id = cursor.lastrowid

            for member_id in (u1_id, aarav_id, maya_id):
                cursor.execute(
                    "INSERT OR IGNORE INTO members (group_id, user_id) VALUES (?, ?)",
                    (group_id, member_id),
                )

            today = datetime.date.today()
            first_of_this_month = today.replace(day=1)
            prev_month = (first_of_this_month - datetime.timedelta(days=1)).replace(day=1)

            sample_expenses = [
                ("Hotel", "Travel", 900000, prev_month.replace(day=5).isoformat(), u1_id),
                ("Dinner", "Food", 180000, prev_month.replace(day=11).isoformat(), aarav_id),
                ("Cinema", "Entertainment", 120000, prev_month.replace(day=18).isoformat(), maya_id),
                ("Train tickets", "Travel", 360000, today.replace(day=min(today.day, 3)).isoformat(), aarav_id),
                ("Lunch", "Food", 150000, today.replace(day=min(today.day, 8)).isoformat(), u1_id),
                ("Concert", "Entertainment", 240000, today.replace(day=min(today.day, 13)).isoformat(), maya_id),
            ]

            members = (u1_id, aarav_id, maya_id)
            for title, category, amount_paise, date_str, payer_id in sample_expenses:
                cursor.execute(
                    "INSERT INTO expenses (group_id, title, amount, paid_by, date, category, notes) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (group_id, title, amount_paise, payer_id, date_str, category, "Sample data"),
                )
                expense_id = cursor.lastrowid
                each = amount_paise // len(members)
                rem = amount_paise % len(members)
                for idx, member_id in enumerate(members):
                    share = each + (1 if idx < rem else 0)
                    cursor.execute(
                        "INSERT INTO splits (expense_id, user_id, share) VALUES (?, ?, ?)",
                        (expense_id, member_id, share),
                    )

            cursor.execute(
                "INSERT INTO activity (group_id, description) VALUES (?, ?)",
                (group_id, "Sample trip expenses loaded for user1, Aarav, and Maya."),
            )

        return True, "Sample user and trip data seeded."
    finally:
        conn.close()
