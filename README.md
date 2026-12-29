# SnipLink

A URL shortener with click analytics, built with FastAPI and SQLAlchemy.

![SnipLink web page showing links and their stats](docs/screenshot.jpg)

## Features

- Register and log in, with Argon2 password hashing and JWT tokens
- Short links with a random or custom name and an optional expiry date
- Redirects that record each click
- Analytics: total clicks, clicks per day and top referrers
- Users can only see and manage their own links
- Only `http` and `https` URLs are accepted
- Rate limiting on link creation (10 requests per minute per user by default)
- A simple web page for all of the above

## Tech

Python 3.12, FastAPI, SQLAlchemy 2, SQLite, PyJWT, pwdlib (Argon2), pytest, and plain HTML, CSS and JavaScript.

## Run it

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Generate a secret and paste it into `.env` as `SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Start the app:

```bash
uvicorn app.main:app --reload
```

Open <http://localhost:8000>. Interactive API docs are at <http://localhost:8000/docs>.

### Settings

All settings are environment variables, and `.env.example` lists them. `SECRET_KEY` is required, and the app will not start without one of at least 32 characters.

### PostgreSQL

The database is chosen by `DATABASE_URL`, and the PostgreSQL driver is in `requirements.txt`:

```
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/sniplink
```

**The code is written to allow PostgreSQL, but it has only been tested on SQLite.** To run the tests on PostgreSQL, set `TEST_DATABASE_URL` to an empty database. The tests drop their tables, so never point it at real data.

## Tests

```bash
pytest
```

The 38 tests cover auth, ownership, redirects, expiry, duplicates, rate limits and analytics. They use a temporary SQLite database.

## API

| Method | Path | Login | What it does | Success | Main errors |
| --- | --- | --- | --- | --- | --- |
| POST | `/api/auth/register` | No | Create an account (JSON) | 201 | 409, 422 |
| POST | `/api/auth/login` | No | Get a token (form data) | 200 | 401 |
| POST | `/api/links` | Yes | Create a short link | 201 | 401, 409, 422, 429 |
| GET | `/api/links` | Yes | List your links | 200 | 401 |
| DELETE | `/api/links/{code}` | Yes | Delete your link and its clicks | 204 | 401, 404 |
| GET | `/api/links/{code}/analytics` | Yes | Stats for your link | 200 | 401, 404 |
| GET | `/{code}` | No | Record a click and redirect | 302 | 404, 410 (expired) |

Send the token as `Authorization: Bearer <token>`. Another user's link returns 404, not 403, so the API does not reveal that it exists.

Example body for creating a link (only `target_url` is required):

```json
{
  "target_url": "https://example.com/a/long/page",
  "custom_code": "my-link",
  "expires_at": "2030-01-31T18:00:00Z"
}
```

## Database design

```mermaid
erDiagram
    USERS ||--o{ LINKS : owns
    LINKS ||--o{ CLICKS : receives
    USERS {
        int id PK
        string username UK
        string password_hash
        datetime created_at
    }
    LINKS {
        int id PK
        string code UK
        text target_url
        int owner_id FK
        datetime created_at
        datetime expires_at "optional"
    }
    CLICKS {
        int id PK
        int link_id FK
        datetime clicked_at
        string referrer
    }
```

- `links.code` is unique, so the database itself prevents two links from sharing a name.
- `clicks` has an index on `(link_id, clicked_at)`, because analytics always looks up the clicks of one link.
- Deleting a link deletes its clicks (`ON DELETE CASCADE`).
- All times are stored in UTC.

## Project layout

```
app/
  main.py          creates the app and connects the routers
  config.py        settings from environment variables
  database.py      engine and session
  models.py        tables
  schemas.py       request and response shapes, validation
  security.py      password hashing, JWT, current user
  rate_limit.py    sliding-window rate limiter
  routers/         auth, links and redirect endpoints
  static/          web page
tests/             pytest tests
```

## Limitations

- The rate limiter keeps its counts in memory. They reset on restart and are not shared between server processes. Redis would fix this.
- Login and registration are not rate limited.
- Tokens cannot be cancelled before they expire (60 minutes by default). Logging out only removes the token from the browser.
- Every redirect counts as a click, including bots and repeat visits.
- Referrers depend on the browser sending the `Referer` header. Many do not, and those clicks count as "Direct".
- Days in analytics are UTC days, and days without clicks are left out.
- Target URLs are not checked against lists of harmful sites.
- Listing links has no pagination.
- Tables are created on startup. There is no migration tool, so schema changes would need one such as Alembic.
