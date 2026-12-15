# SplitSync

SplitSync is a group expense-sharing app built with Python, Streamlit, and SQLite. It supports group expenses, configurable splits, balances, debt simplification, settlements, payment reminders, budgets, and spending summaries.

## Live Demo & Sample Credentials

- **Live App:** https://splitsync-fpc7tehaae6ihe2jmnnf5e.streamlit.app/
- **Username:** `user1`
- **Email:** `user1@splitsync.app`
- **Password:** `password123`

On startup, `seed.py` automatically seeds `user1` (`user1@splitsync.app`) along with sample groupmates (`Aarav` and `Maya`) and a `"Sample Weekend Trip"` group so you can explore balances, splits, settlements, and analytics right away. You can also register your own account from the **Create Account** tab.

## Run locally

1. Create and activate a Python virtual environment.
2. Install the dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Start the app:

   ```powershell
   streamlit run app.py
   ```

   On Windows, you can also double-click `run.bat` after installing the dependencies.

The app initializes a local SQLite database named `splitsync.db` the first time it runs. That database is intentionally excluded from Git because it can contain account and expense data.

## Optional integrations

Receipt image OCR uses OCR.space only when `OCR_SPACE_API_KEY` is set in the environment. PDF text extraction uses `pypdf`.

Payment reminders use a simulated delivery mode by default. To enable SMTP, set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, and `SMTP_PASSWORD` in the environment. Do not commit real credentials; `.env` and Streamlit secrets files are ignored by Git.

## Main files

- `app.py`: Streamlit interface and navigation.
- `auth.py`: registration, login, and password hashing.
- `database.py`: SQLite schema and initialization.
- `logic.py`: expense splits, balances, settlements, reminders, and budgets.
- `email_service.py`: simulated and optional SMTP reminder delivery.
- `styles.py`: app styling.
- `seed.py`: idempotent sample user (`user1`) and trip data seeding.
- `tests/`: focused checks for split calculations, balances, and email rendering.
