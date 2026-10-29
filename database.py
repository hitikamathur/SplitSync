import os
import sqlite3
from typing import Optional

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "splitsync.db")

def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def init_db(db_path: Optional[str] = None) -> None:
    """Initialize database tables matching the Android SQLite schema."""
    conn = get_connection(db_path)
    with conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                salt TEXT NOT NULL,
                hash TEXT NOT NULL
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS groups_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT,
                description TEXT,
                owner INTEGER REFERENCES users(id),
                budget INTEGER DEFAULT 0,
                budget_type TEXT DEFAULT 'total'
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS members (
                group_id INTEGER REFERENCES groups_data(id) ON DELETE CASCADE,
                user_id INTEGER REFERENCES users(id),
                PRIMARY KEY(group_id, user_id)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER REFERENCES groups_data(id) ON DELETE CASCADE,
                title TEXT,
                amount INTEGER,
                paid_by INTEGER REFERENCES users(id),
                date TEXT,
                category TEXT,
                notes TEXT
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS splits (
                expense_id INTEGER REFERENCES expenses(id) ON DELETE CASCADE,
                user_id INTEGER REFERENCES users(id),
                share INTEGER,
                PRIMARY KEY(expense_id, user_id)
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settlements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER REFERENCES groups_data(id),
                payer INTEGER REFERENCES users(id),
                payee INTEGER REFERENCES users(id),
                amount INTEGER,
                date TEXT
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER,
                description TEXT,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER REFERENCES groups_data(id),
                payer INTEGER REFERENCES users(id),
                payee INTEGER REFERENCES users(id),
                amount INTEGER,
                trigger_at INTEGER,
                created TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS network_sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER REFERENCES users(id),
                expires INTEGER
            );
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS expense_group_idx ON expenses(group_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS splits_user_idx ON splits(user_id);")

        # Automatic schema migration for budget & budget_type
        cursor.execute("PRAGMA table_info(groups_data);")
        existing_cols = [row["name"] for row in cursor.fetchall()]
        if "budget" not in existing_cols:
            cursor.execute("ALTER TABLE groups_data ADD COLUMN budget INTEGER DEFAULT 0;")
        if "budget_type" not in existing_cols:
            cursor.execute("ALTER TABLE groups_data ADD COLUMN budget_type TEXT DEFAULT 'total';")

        # Automatic schema migration for reminders
        cursor.execute("PRAGMA table_info(reminders);")
        rem_cols = [row["name"] for row in cursor.fetchall()]
        if "status" not in rem_cols:
            cursor.execute("ALTER TABLE reminders ADD COLUMN status TEXT DEFAULT 'pending';")
        if "message" not in rem_cols:
            cursor.execute("ALTER TABLE reminders ADD COLUMN message TEXT DEFAULT '';")
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at:", DB_PATH)
