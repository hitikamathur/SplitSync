import os
import tempfile
import unittest
from unittest.mock import patch

import auth
import database
import logic
import seed
from email_service import send_payment_reminder_email


class SplitSyncCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = os.path.join(self.temp_dir.name, "test.db")
        database.init_db()

        conn = database.get_connection()
        with conn:
            cursor = conn.cursor()
            cursor.executemany(
                "INSERT INTO users (email, name, phone, salt, hash) VALUES (?, ?, ?, ?, ?)",
                [
                    ("alice@example.test", "Alice", "1111111111", "salt", "hash"),
                    ("bob@example.test", "Bob", "2222222222", "salt", "hash"),
                ],
            )
            cursor.execute(
                "INSERT INTO groups_data (name, category, owner) VALUES (?, ?, ?)",
                ("Weekend trip", "Travel", 1),
            )
            cursor.executemany(
                "INSERT INTO members (group_id, user_id) VALUES (?, ?)",
                [(1, 1), (1, 2)],
            )
            cursor.execute(
                "INSERT INTO expenses (group_id, title, amount, paid_by, date, category, notes) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (1, "Train tickets", 10001, 1, "2026-11-01", "Travel", ""),
            )
            cursor.executemany(
                "INSERT INTO splits (expense_id, user_id, share) VALUES (?, ?, ?)",
                [(1, 1, 5000), (1, 2, 5001)],
            )
        conn.close()

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_equal_split_distributes_remainder_without_losing_paise(self):
        ok, message, shares = logic.calculate_split_shares(1001, [1, 2, 3], "Equally", {})

        self.assertTrue(ok, message)
        self.assertEqual(shares, [(1, 334), (2, 334), (3, 333)])
        self.assertEqual(sum(value for _, value in shares), 1001)

    def test_percentage_split_reconciles_rounding(self):
        ok, message, shares = logic.calculate_split_shares(
            10001, [1, 2, 3], "By percentage", {1: "33.33", 2: "33.33", 3: "33.34"}
        )

        self.assertTrue(ok, message)
        self.assertEqual(sum(value for _, value in shares), 10001)

    def test_unequal_split_rejects_shares_that_do_not_match_total(self):
        ok, message, shares = logic.calculate_split_shares(
            1000, [1, 2], "Unequally by amount", {1: "2.50", 2: "6.00"}
        )

        self.assertFalse(ok)
        self.assertIn("less than total", message)
        self.assertEqual(shares, [])

    def test_group_balances_and_simplified_debt(self):
        balances = logic.get_group_balances(1)
        debts = logic.calculate_simplified_debts(1)

        self.assertEqual([(row["name"], row["net"]) for row in balances], [("Alice", 5001), ("Bob", -5001)])
        self.assertEqual(len(debts), 1)
        self.assertEqual((debts[0]["debtor_name"], debts[0]["creditor_name"], debts[0]["amount"]), ("Bob", "Alice", 5001))

    def test_currency_formatter_uses_indian_grouping(self):
        self.assertEqual(logic.format_inr(123456789), "₹12,34,567.89")

    def test_reminder_email_escapes_user_supplied_html(self):
        with patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASSWORD": ""}):
            result = send_payment_reminder_email(
                "<img src=x>", "debtor@example.test", "<b>Creditor</b>", "<script>Group</script>", "₹10.00", "<script>alert(1)</script>"
            )

        self.assertTrue(result["success"])
        self.assertNotIn("<script>", result["html_body"])
        self.assertIn("&lt;script&gt;", result["html_body"])

    def test_seed_demo_data_creates_user1_idempotently(self):
        ok1, _ = seed.seed_demo_data()
        ok2, _ = seed.seed_demo_data()
        self.assertTrue(ok1)
        self.assertTrue(ok2)

        logged_in, msg, user = auth.login_user("user1@splitsync.app", "password123")
        self.assertTrue(logged_in, msg)
        self.assertEqual(user["name"], "user1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
