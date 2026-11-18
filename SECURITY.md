# Security notes

- Keep `.env`, `.streamlit/secrets.toml`, and local SQLite databases out of Git. The supplied archive included a populated `splitsync.db`; it was not copied into this repository.
- Set `OCR_SPACE_API_KEY` in the local environment only if receipt image OCR is needed.
- Configure SMTP values through environment variables. Never commit working SMTP credentials.
- Reminder emails contain user-entered names and notes; the app escapes these values before inserting them into HTML.
- The bundled Streamlit config leaves CORS and XSRF protections at Streamlit's secure defaults.
