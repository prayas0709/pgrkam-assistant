# Punjab jobs assistant (sample data)

A small product-shaped demo: sign up, sign in, or continue as a guest, then ask an assistant about
Punjab government job listings and eligibility rules. Every answer cites the listing or rule it came
from, and it refuses when the sample dataset does not cover the question.

> **Not affiliated with PGRKAM or the Government of Punjab.** Every listing and rule in this repo is
> sample data written for the demo. Nothing here is an official notification, and nothing is scraped
> from pgrkam.com.

## What is in it

**Accounts.** Email and password sign-up and sign-in. Passwords are hashed with scrypt from the
Python standard library (`n=2^14, r=8, p=1`, 16-byte random salt per user) and compared in constant
time. Sessions are rows in the database, not signed cookies: signing out deletes the row, so a
replayed cookie stops working immediately. Sign-in is rate limited to five failed attempts per email
and per IP in a fifteen minute window.

**Guest mode.** One click opens the assistant with no account. A guest session lasts three hours and
gets the same history as a signed-in user, scoped to that session.

**API.** `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/auth/logout`, `POST /api/guest`,
`GET /api/me`, `POST /api/chat`, `GET /api/history`, `GET /api/corpus`, `GET /api/admin/usage`,
`GET /healthz`.

**History.** Every question and answer is stored against the account or guest session. Two accounts
cannot see each other's history; there is a test for it.

**Admin usage.** An admin account sees aggregate counts (accounts, guest sessions, active sessions,
questions, refusals, refusal rate), questions per day, and the last eight questions. No emails are
shown in that view.

## The assistant

Retrieval, not a language model, and it says so on the page. It scores the question against 18
documents (12 listings, 6 rules) with an IDF-weighted term match plus a phrase bonus, then answers
from the matched documents only:

- every non-refusal answer carries citations, and the page renders them as chips under the reply;
- a question the dataset does not cover is refused with a reason (`no_match`, `weak_match`);
- topics the dataset deliberately leaves out (pay, syllabus, results, cut-offs, admit cards) are
  refused as `topic_not_in_dataset` rather than answered from the nearest listing;
- a qualification question ("what can I apply for with 12th pass?") filters the listings by
  qualification and lists the matches.

Keeping it deterministic is what makes the citation and refusal behaviour testable. Swapping in a
model behind `assistant.answer()` would not change the API or the shape of the tests.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000. The database is SQLite at `data/app.db` (override with `DATABASE_PATH`).
Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` before first start to seed an admin account.

```bash
pip install -r requirements-dev.txt
python -m pytest -q      # 25 tests
```

## Deploy

`render.yaml` is included. Build `pip install -r requirements.txt`, start
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` in the
environment, and point `DATABASE_PATH` at a mounted disk if you want accounts to survive a redeploy.

## Limits

- The dataset is sample data I wrote: 12 listings and 6 rules, shaped like Punjab government posts
  but not real notifications. It is not a scrape, there is no live feed, and nothing is official.
- The assistant is keyword retrieval over 18 documents. It has no language model, so it cannot
  paraphrase, and a question phrased with words that do not appear in the documents will be refused
  even when the answer is in there.
- SQLite on a free instance without a disk resets on redeploy. Accounts created before a redeploy
  will be gone; guest sessions were always temporary.
- Rate limiting is per process and per database row, so it is right for one instance and would need
  a shared store behind several.
- No email verification, no password reset, no account deletion. Those are the next three things,
  not things I did.
- The admin view shows aggregates only. That is a choice, not a limitation of the schema.
