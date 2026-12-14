# Task Management API

A per-user task management REST API built with **FastAPI**, **SQLAlchemy**, and **Pydantic**. Users register and log in to receive a JWT bearer token, then manage their own projects and tasks — with priorities, due dates, statuses, filtering, search, and pagination. Users can only ever see or modify their own data.

Built as a portfolio project demonstrating clean layered architecture, authentication, authorization (per-user data isolation), validation, and automated testing.

## Features

- **Authentication** — registration and login with salted PBKDF2-HMAC-SHA256 password hashing (600,000 iterations by default) and HS256 JWT bearer tokens with expiry
- **Per-user isolation** — every project and task belongs to one user; other users' resources return `404`, so their existence is not leaked
- **Projects** — group tasks into per-user projects/categories; deleting a project detaches (does not delete) its tasks
- **Tasks** — title, description, status (`todo` / `in_progress` / `done`), priority (`low` / `medium` / `high`), optional due date, optional project
- **Filtering, search & pagination** — filter by `status`, `priority`, and `project_id`; substring `search` over title and description; `limit`/`offset` pagination with a `total` count
- **Validation** — Pydantic schemas validate every request (email format, password length, enum values, pagination bounds, …) and return `422` with details on bad input
- **Interactive docs** — OpenAPI/Swagger UI at `/docs`, ReDoc at `/redoc`
- **Zero external services** — SQLite by default; point `DATABASE_URL` at another SQLAlchemy database to switch
- **Tested** — 23 pytest tests covering auth, CRUD, isolation, filtering, search, and pagination

## Tech stack

| Layer | Technology |
|---|---|
| Web framework | FastAPI (on Starlette / Uvicorn) |
| ORM | SQLAlchemy 2.x |
| Validation / schemas | Pydantic 2.x |
| Database | SQLite by default (`DATABASE_URL` to override) |
| Password hashing | `hashlib.pbkdf2_hmac` (PBKDF2-HMAC-SHA256, stdlib) |
| Tokens | HS256 JWT signed/verified with stdlib `hmac`/`hashlib`/`base64` |
| Tests | pytest + FastAPI `TestClient` |

> **Honest design note:** password hashing and JWT handling use only the Python standard library, so the project installs reliably with no fragile native dependencies. The implementation follows the standard formats (salted PBKDF2 with stored parameters; signed JWT with `exp` claim and constant-time signature comparison). A production service would normally use a well-reviewed library such as PyJWT and pwdlib (Argon2/bcrypt) instead of hand-rolled token code.

## Architecture

```
fastapi-task-management-api/
├── app/
│   ├── main.py          # FastAPI app, OpenAPI metadata, CORS, root/health routes
│   ├── database.py      # Engine, session factory, get_db dependency, init_db
│   ├── models.py        # SQLAlchemy models: User, Project, Task (+ enums)
│   ├── schemas.py       # Pydantic request/response schemas with validation
│   ├── auth.py          # PBKDF2 hashing, HS256 JWT, get_current_user dependency
│   └── routers/
│       ├── auth.py      # POST /auth/register, POST /auth/login, GET /auth/me
│       ├── projects.py  # Project CRUD (per-user)
│       └── tasks.py     # Task CRUD + filtering/search/pagination (per-user)
├── tests/
│   ├── conftest.py      # Throwaway test DB, fixtures, register/login helper
│   ├── test_auth.py     # Registration, login, wrong password, token checks
│   ├── test_tasks.py    # Task CRUD, isolation, filtering, search, pagination
│   └── test_projects.py # Project CRUD, isolation, task detachment on delete
├── requirements.txt
├── requirements-dev.txt # + pytest, httpx
├── Dockerfile
└── .env.example
```

Request flow: `router → Pydantic schema validation → get_current_user (JWT) → SQLAlchemy query scoped to the current user → Pydantic response schema`. Ownership is enforced in every query (`WHERE owner_id = current_user.id`), not just checked after fetching.

## Getting started

Requires Python 3.10+ (developed and tested on Python 3.12).

```bash
git clone https://github.com/muhammadsaadafzal1-code/fastapi-task-management-api.git
cd fastapi-task-management-api

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open:

- API root: <http://127.0.0.1:8000/>
- Interactive docs: <http://127.0.0.1:8000/docs>
- Health check: <http://127.0.0.1:8000/health>

The SQLite database file (`task_management.db`) and its tables are created automatically on startup.

### Configuration

Configuration is read from environment variables (see `.env.example`). The app does not load `.env` files automatically — export the variables in your shell or pass them to your process manager / Docker.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./task_management.db` | SQLAlchemy database URL |
| `JWT_SECRET_KEY` | `dev-only-secret-change-me` | JWT signing secret — **must be overridden outside local development** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` (24 hours) | Access token lifetime |
| `PASSWORD_HASH_ITERATIONS` | `600000` | PBKDF2 iterations for password hashing |

Generate a strong secret with:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Docker

```bash
docker build -t task-management-api .
docker run -e JWT_SECRET_KEY=<long-random-secret> -p 8000:8000 task-management-api
```

## API reference

All `/projects` and `/tasks` endpoints, plus `GET /auth/me`, require an `Authorization: Bearer <token>` header.

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/` | — | API information |
| `GET` | `/health` | — | Health check |
| `POST` | `/auth/register` | — | Register a new user (`201`; `409` if email taken) |
| `POST` | `/auth/login` | — | Log in, receive a bearer token (`401` on bad credentials) |
| `GET` | `/auth/me` | Bearer | Current user's profile |
| `POST` | `/projects` | Bearer | Create a project (`201`) |
| `GET` | `/projects` | Bearer | List your projects |
| `GET` | `/projects/{id}` | Bearer | Get one of your projects (`404` if not yours) |
| `PUT` | `/projects/{id}` | Bearer | Replace a project |
| `PATCH` | `/projects/{id}` | Bearer | Partially update a project |
| `DELETE` | `/projects/{id}` | Bearer | Delete a project; its tasks are kept, unassigned (`204`) |
| `POST` | `/tasks` | Bearer | Create a task (`201`) |
| `GET` | `/tasks` | Bearer | List your tasks with filtering/search/pagination |
| `GET` | `/tasks/{id}` | Bearer | Get one of your tasks (`404` if not yours) |
| `PUT` | `/tasks/{id}` | Bearer | Replace a task |
| `PATCH` | `/tasks/{id}` | Bearer | Partially update a task |
| `DELETE` | `/tasks/{id}` | Bearer | Delete a task (`204`) |

`GET /tasks` query parameters: `status` (`todo`/`in_progress`/`done`), `priority` (`low`/`medium`/`high`), `project_id`, `search` (substring match on title/description), `limit` (1–100, default 20), `offset` (default 0). The response is `{ "items": [...], "total": N, "limit": L, "offset": O }`, newest first.

## Example usage

Register:

```bash
curl -X POST http://127.0.0.1:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"name": "Muhammad Saad Afzal", "email": "saad@example.com", "password": "supersecret1"}'
```

```json
{"id": 1, "name": "Muhammad Saad Afzal", "email": "saad@example.com", "created_at": "2026-12-14T13:03:24.024347"}
```

Log in and capture the token:

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email": "saad@example.com", "password": "supersecret1"}' \
  | python3 -c 'import sys, json; print(json.load(sys.stdin)["access_token"])')
```

```json
{"access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...", "token_type": "bearer"}
```

Create a project and a task in it:

```bash
curl -X POST http://127.0.0.1:8000/projects \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name": "Portfolio", "description": "GitHub portfolio work"}'

curl -X POST http://127.0.0.1:8000/tasks \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title": "Finish FastAPI project", "priority": "high", "due_date": "2026-12-31", "project_id": 1}'
```

```json
{"id": 1, "title": "Finish FastAPI project", "description": null, "status": "todo", "priority": "high", "due_date": "2026-12-31", "project_id": 1, "owner_id": 1, "created_at": "2026-12-14T13:03:24.459558", "updated_at": "2026-12-14T13:03:24.459564"}
```

List tasks with filtering and pagination:

```bash
curl "http://127.0.0.1:8000/tasks?status=todo&priority=high&limit=10&offset=0" \
  -H "Authorization: Bearer $TOKEN"
```

```json
{"items": [{"id": 1, "title": "Finish FastAPI project", "description": null, "status": "todo", "priority": "high", "due_date": "2026-12-31", "project_id": 1, "owner_id": 1, "created_at": "2026-12-14T13:03:24.459558", "updated_at": "2026-12-14T13:03:24.459564"}], "total": 1, "limit": 10, "offset": 0}
```

Update a task's status:

```bash
curl -X PATCH http://127.0.0.1:8000/tasks/1 \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"status": "done"}'
```

## Running the tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

The suite (23 tests) runs against a throwaway SQLite database with low-iteration password hashing for speed, and covers registration/login, wrong-password and unknown-email rejection, unauthenticated and tampered-token rejection, task and project CRUD, per-user isolation, filtering, search, and pagination.

## Known simplifications

- Tables are created with SQLAlchemy `create_all` on startup; a production service would use migrations (e.g. Alembic).
- CORS is permissive (`allow_origins=["*"]`) for local development; restrict it to your frontend's origin when deploying.
- Access tokens are stateless and cannot be revoked before expiry; there is no refresh-token flow.
- Email validation is a simple format check (no `email-validator` dependency, no confirmation emails).
- Switching `DATABASE_URL` to PostgreSQL also requires installing a driver (e.g. `psycopg`), which is not in `requirements.txt`.

## License

MIT — see [LICENSE](LICENSE).

## Author

**Muhammad Saad Afzal** — [github.com/muhammadsaadafzal1-code](https://github.com/muhammadsaadafzal1-code)
