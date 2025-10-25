# pymailsender

A FastAPI microservice for dispatching transactional emails with environment-driven configuration, structured logging, and automatic persistence of delivery attempts in SQLite via SQLAlchemy.

## Features

- `.env`-driven SMTP configuration validated on startup.
- Synchronous and background email delivery helpers built on `smtplib`.
- Structured logging with configurable verbosity (`LOG_LEVEL`).
- Automatic recording of each dispatch attempt (status + error message) in `dispatched_emails` table.
- Ready-to-run HTTP client snippets in `apiendpoints.http`.
- Bash helper (`sendemail.sh`) for quick manual testing.

## Prerequisites

- Python 3.12+
- A running SMTP server or credentials for a third-party SMTP provider.

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Configure environment variables (either export them or edit `.env`). At minimum:

- `MAIL_HOST`, `MAIL_PORT`, `MAIL_USERNAME`, `MAIL_PASSWORD`
- `MAIL_FROM_ADDRESS`, `MAIL_FROM_NAME`
- Optional: `DATABASE_URL` (defaults to `sqlite:///emails.db`), `LOG_LEVEL`

The app automatically loads `.env` and creates the SQLite database/tables on start.

## Running the Service

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Quick Smoke Test

Send a queued email via the provided script (uses `/send-email`):

```bash
./sendemail.sh
```

To review persisted records:

```bash
sqlite3 emails.db 'SELECT id, subject, status, created_at FROM dispatched_emails;'
```

## API Endpoints

| Method | Path              | Description                              |
|--------|-------------------|------------------------------------------|
| GET    | `/`               | Service banner + helpful links.          |
| GET    | `/health`         | Health probe including config validity.  |
| GET    | `/config`         | Masked view of active mail configuration.|
| POST   | `/send-email`     | Queue an email (background task).        |
| POST   | `/send-email-sync`| Send immediately (synchronous call).     |

See `apiendpoints.http` for ready-to-run REST Client snippets (VS Code/IntelliJ HTTP client compatible) covering GET/POST/PUT/DELETE.

### Request Payload

```jsonc
{
  "to": ["recipient@example.com"],
  "subject": "Subject line",
  "body": "Plain text body",
  "html_body": "<p>Optional HTML body</p>",
  "cc": ["cc@example.com"],
  "bcc": ["bcc@example.com"]
}
```

## Persistence Model

`dispatched_emails` columns:

- `id` – auto increment primary key.
- `subject`, `body`, `html_body` – captured content.
- `recipients`, `cc`, `bcc` – comma-separated lists.
- `status` – `sent`, `auth_failed`, `smtp_error`, or `error`.
- `error_message` – populated on failures.
- `created_at` – UTC timestamp.

Records are written regardless of outcome, enabling audit and retry strategies.

## Logging

Logs follow the format `timestamp severity logger - message`. Adjust verbosity with `LOG_LEVEL` (e.g., `DEBUG`, `INFO`, `ERROR`). SMTP connection attempts, successes, and failures are all logged.

## Local Development Tips

- Use `apiendpoints.http` during development to exercise all endpoints quickly.
- Replace the sample recipients before issuing real requests to avoid sending to placeholder addresses.
- Consider rotating or vaulting SMTP credentials; avoid committing real secrets.

