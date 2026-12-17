# SmartFix AI FastAPI backend

The backend contains the SQLAlchemy models, PostgreSQL session configuration,
Alembic migrations, profile APIs, and cookie-based authentication.

## Single environment file

Keep all project settings in the root `.env`, including Groq settings used by
the agent and database, Redis, and authentication settings used by the API.
Do not create a separate `backend/.env`. The same root file is loaded by the
agent and API; Docker Compose also reads it for service configuration. Start
from the tracked `.env.example`, then set unique local credentials in `.env`.
Never commit `.env` or use development credentials in production.

For local development, set `DATABASE_URL` to:

```text
postgresql+psycopg://smartfix:<your-password>@localhost:5433/smartfix
```

For Docker Compose, also set `DATABASE_URL_DOCKER` to the database service URL.
It uses the same PostgreSQL username/password, with `db:5432` as the host and
port. Set `POSTGRES_PASSWORD` to the same PostgreSQL password and choose a
strong, URL-safe `REDIS_PASSWORD`. Keep credentials and generated secrets in
the ignored root `.env`; never commit them. Existing PostgreSQL and Redis
volumes are preserved by the Compose configuration. The database port is
bound to localhost for local development.

Generate distinct `JWT_SECRET_KEY` and `CSRF_SECRET_KEY` values:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

In production, set `APP_ENV=production`, `COOKIE_SECURE=true`, and use HTTPS.
Configure `FRONTEND_ORIGINS` as a JSON array containing only exact trusted
frontend origins. Wildcard origins and production cookies without `Secure` are
rejected.

## Install dependencies and run migrations

From the project root:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Copy the root `.env.example` to `.env` and configure the database, Redis, Groq,
and authentication settings, then run:

```powershell
Set-Location backend
python -m alembic upgrade head
```

The initial migration creates the user and profile tables and enforces the
role/profile match with deferred PostgreSQL constraint triggers. Create a user
and its matching profile in the same database transaction.

## Start the services

Start the services without removing or resetting their data:

```powershell
docker compose up -d db redis
```

For the API in Docker Compose, configure the same root `.env`, then run:

```powershell
docker compose up -d --build backend
```

For local API execution, start PostgreSQL and Redis, then run from the project
root:

```powershell
python -m uvicorn app.main:app --app-dir backend --reload
```

The application requires Redis at startup and returns HTTP 503 rather than
bypassing session checks when Redis is unavailable. `/health` checks Redis.

## Authentication

`POST /api/v1/auth/login` verifies credentials and places the short-lived
access JWT and opaque refresh token in HttpOnly cookies. Refresh tokens are
random, rotated on every refresh, and only their SHA-256 digests are stored in
Redis. Reuse of a rotated refresh token revokes the associated session.

Authentication endpoints:

- `POST /api/v1/auth/google`
- `POST /api/v1/auth/verify-email`
- `POST /api/v1/auth/change-email`
- `POST /api/v1/auth/confirm-email-change`
- `POST /api/v1/auth/verify-email/resend`
- `POST /api/v1/auth/forgot-password`
- `POST /api/v1/auth/reset-password`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `POST /api/v1/auth/logout-all`
- `GET /api/v1/auth/me`
- `GET /api/v1/auth/csrf`

Password registrations remain unverified until the one-time email link is
confirmed. Login and protected routes reject unverified accounts. Verification
and password-reset tokens are high-entropy, stored only as hashes, expire, and
can be consumed once. Password reset revokes all active sessions. Forgot-
password responses do not disclose whether an email is registered, and resend
operations are rate-limited.

Changing an account email requires a CSRF-protected request and recent
reauthentication (current password, or a verified Google credential for a
Google-only account). The new address remains pending until its one-time
confirmation link is used. Confirmation invalidates active sessions. Profile
update endpoints reject direct email changes.

Set `SMTP_USERNAME`, `GMAIL_APP_PASSWORD`, and `SMTP_FROM_EMAIL` to deliver
verification, password-reset, and new-session alert emails. Use a Gmail App
Password (with 2-Step Verification enabled), not a normal account password.
Configure `FRONTEND_BASE_URL` to the UI origin that hosts the verification and
reset pages. Until SMTP is configured, auth links cannot be delivered.

Google sign-in uses a Google Identity Services ID credential posted to
`POST /api/v1/auth/google`. Set `GOOGLE_CLIENT_ID` and, when multiple web
clients are used, `GOOGLE_ALLOWED_CLIENT_IDS`. First-time Google signup also
requires the selected `role` and matching profile fields; Google-verified
accounts do not need a separate email-verification link. Successful logins,
including Google login, queue a new-session email alert.

After login, retain the returned `csrf_token` in frontend memory. Send it in
`X-CSRF-Token` for refresh, logout, logout-all, and authenticated profile
updates/deletes. After a page reload, call `GET /api/v1/auth/csrf`; the frontend
can retrieve the synchronizer token without exposing either auth cookie.
Refresh and logout also require CSRF validation. Do not put access or refresh
tokens in JavaScript storage or API response bodies.

## Customer marketplace

Apply the current Alembic head before using marketplace APIs. Customers can
edit their own profile and saved addresses at `GET/PATCH
/api/v1/customers/me` and `GET/POST /api/v1/customers/me/addresses`; address
updates and deletes use the address ID under that same path. The default saved
address is maintained by setting `is_default` on an address.

Customer-only discovery endpoints are `GET /api/v1/marketplace/categories`,
`GET /api/v1/marketplace/professionals`, and
`GET /api/v1/marketplace/professionals/{worker_id}`. Discovery supports text
search (`q`), category, provider type, city, location/radius, availability,
rating, price, sorting, and pagination. Listings expose only published
profiles with active services; private email addresses and phone numbers are
not returned.

Workers manage their own public profile, priced services, and portfolio through
`/api/v1/workers/me/marketplace`, `/api/v1/workers/me/services`, and
`/api/v1/workers/me/portfolio`. A profile can be published only after it has
an active service and a service city or location. These write operations
require the worker role and CSRF token. Customers can review a professional
only for their own completed request with an assigned worker, using
`POST /api/v1/requests/{request_id}/review`.

The marketplace profile page is for discovery and comparison; creating a
service request still uses the existing general request workflow and does not
assign it directly to the viewed professional.

## Service requests

Apply the new request tables before using these endpoints:

```powershell
Set-Location backend
python -m alembic upgrade head
```

Customers create a request with `POST /api/v1/requests` as multipart form data:
`description` is required; `images` can be repeated and `audio` is optional.
Requests start as `pending`. Customers can list their own requests at
`GET /api/v1/requests/my`, view one at `GET /api/v1/requests/{request_id}`,
and cancel a pending request at
`POST /api/v1/requests/{request_id}/cancel`.

Workers can list available requests at `GET /api/v1/worker/requests`, list
their assignments at `GET /api/v1/worker/requests/my`, and accept or reject a
request using `POST /api/v1/worker/requests/{request_id}/accept` or
`POST /api/v1/worker/requests/{request_id}/reject`. Acceptance is atomic;
requests rejected by a worker remain available to other workers.

Mutating endpoints require the authenticated session's `X-CSRF-Token`.
Images are limited to five per request and 5 MiB each; audio is limited to
25 MiB. Supported images are GIF, JPEG, PNG, and WebP. Supported audio is
MP3, M4A, OGG, WAV, WebM, and FLAC. Uploads are stored under the configured
`REQUEST_UPLOAD_DIR` (default `uploads/requests`); image URLs returned by the
API require authentication and access to that request. Audio is stored for
future integration but has no download or playback endpoint yet. Limits can
be adjusted with `REQUEST_MAX_IMAGES`, `REQUEST_IMAGE_MAX_BYTES`, and
`REQUEST_AUDIO_MAX_BYTES` in the root `.env`.

Run backend tests, including service request coverage, with:

```powershell
python -m pytest backend\tests
```

Browser requests must use `credentials: "include"` so cookies are sent. For
state-changing requests, also send the returned CSRF token:

```javascript
fetch("https://api.example.com/api/v1/auth/logout", {
  method: "POST",
  credentials: "include",
  headers: { "X-CSRF-Token": csrfToken },
});
```

Scalar documentation is at `/docs`; cookies are not entered into the docs
authorization box. Use a browser or an HTTP client that retains cookies.

## Customer and worker CRUD API

Open Scalar API documentation at
[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). The OpenAPI JSON is
at `/openapi.json`, and ReDoc is at `/redoc`.

Routes are prefixed with `/api/v1`:

- `POST /customers/register` and `POST /workers/register`
- `GET`, `PUT`, `PATCH`, and `DELETE /customers/{customer_id}`
- `GET`, `PUT`, and `DELETE /workers/{worker_id}`

The IDs in these paths are profile UUIDs. Registration accepts the email,
password, and corresponding profile fields. Passwords are Argon2-hashed and
never included in responses. `PUT` replaces all editable profile fields,
except account email, which must use the dedicated verified email-change flow.
Customer `PATCH` updates only the fields supplied;
unsupplied values are preserved and `null` values are rejected. Duplicate
emails return HTTP 409; missing profiles return HTTP 404. Registration is
public and requires email verification before the account can sign in or use
protected APIs. Profile reads require authentication; profile updates/deletes
require authentication and CSRF validation.

Expected API errors use an `error` object containing a stable `code`, readable
`message`, and relevant `details`, plus the request `path`. Validation errors
identify the invalid fields and omit submitted values. Database constraint
errors return a safe conflict response without exposing SQL or constraint names.

## Security tests

Install the test dependencies and run the isolated authentication flow tests:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest backend\tests
```

The tests use an in-memory SQLite user/customer schema and a Redis test double;
they do not require Docker or modify the configured PostgreSQL database or
Redis volume.
