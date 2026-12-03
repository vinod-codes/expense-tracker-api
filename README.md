# Expense Tracker API

A small REST API for recording personal expenses and reporting on them — record an expense in one call, then ask for a monthly report without doing the maths yourself.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) ![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB) ![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688) ![Tests: 10 passing](https://img.shields.io/badge/tests-10%20passing-brightgreen)

```text
$ curl 'localhost:8000/expenses/summary?month=2026-12'
{"month":"2026-12","total_spent":800.0,"transaction_count":2,"average_per_day":25.81,
 "days_in_month":31,"by_category":{"Travel":500.0,"Food":300.0}}

$ curl localhost:8000/expenses/export
id,amount,category,date,note
1,300.0,Food,2026-12-01,Lunch + coffee
2,500.0,Travel,2026-12-03,
```

## What it is

Tracking spending usually means a spreadsheet you forget to update. This API is the backend a budgeting app (or a simple CLI / frontend) would talk to: record an expense in one call, then ask for a monthly report — total spent, spend by category, and average spend per day — without doing the maths yourself. Filtering and CSV export make it easy to review or move the data elsewhere.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API is then at `http://127.0.0.1:8000`. Interactive docs (Swagger UI) at `http://127.0.0.1:8000/docs`. The database file `app/expenses.db` is created automatically on first start.

## API

| Method | Endpoint | Description |
| ------ | -------- | ----------- |
| POST | `/expenses` | Create an expense. `amount` must be > 0, `date` must be `YYYY-MM-DD`. |
| GET | `/expenses` | List, newest first. Filters: `?category=`, `?from=`, `?to=`. Pagination: `?page=` (1-based), `?limit=` (max 100). |
| GET | `/expenses/{id}` | One expense. Unknown id → 404. |
| PUT | `/expenses/{id}` | Replace an expense (same validation as create). |
| DELETE | `/expenses/{id}` | Delete. Returns 204. Unknown id → 404. |
| GET | `/expenses/summary?month=YYYY-MM` | Total spent, spend by category, transaction count, average per day. |
| GET | `/expenses/export` | Download the (optionally filtered) expenses as a CSV file. |

Validation errors return **422** with a clear message; unknown ids return **404**.

## Example session

Real output from a live run on 3 Dec 2026:

```bash
$ curl -X POST localhost:8000/expenses -H 'Content-Type: application/json' \
    -d '{"amount": 250.0, "category": "Food", "date": "2026-12-01", "note": "Lunch"}'
{"amount":250.0,"category":"Food","date":"2026-12-01","note":"Lunch","id":1}

$ curl -X POST localhost:8000/expenses -H 'Content-Type: application/json' \
    -d '{"amount": 500, "category": "Travel", "date": "2026-12-03"}'
{"amount":500.0,"category":"Travel","date":"2026-12-03","note":"","id":2}

$ curl -X POST localhost:8000/expenses -H 'Content-Type: application/json' \
    -d '{"amount": -50, "category": "Food", "date": "2026-12-01"}'
# → HTTP 422 (negative amount rejected)

$ curl -X PUT localhost:8000/expenses/1 -H 'Content-Type: application/json' \
    -d '{"amount": 300, "category": "Food", "date": "2026-12-01", "note": "Lunch + coffee"}'
{"amount":300.0,"category":"Food","date":"2026-12-01","note":"Lunch + coffee","id":1}

$ curl 'localhost:8000/expenses/summary?month=2026-12'
{"month":"2026-12","total_spent":800.0,"transaction_count":2,"average_per_day":25.81,
 "days_in_month":31,"by_category":{"Travel":500.0,"Food":300.0}}

$ curl localhost:8000/expenses/999
# → HTTP 404
```

Note on the summary maths: December has 31 days, so `average_per_day` is the month's total divided by 31 (days in the month, not just days with spending) — 800 / 31 = 25.81.

## Tech stack

| Layer | Technology | Why |
| ----- | ---------- | --- |
| HTTP | FastAPI 0.165.0 + Uvicorn | Routing, request validation (Pydantic), Swagger docs |
| Storage | SQLite via stdlib `sqlite3` | No ORM, plain SQL, so every query is readable |
| Tests | pytest 9.2.0 + FastAPI TestClient | Tests run against a throwaway database, never the real one |

## Project structure

```text
expense-tracker-api/
├── app/
│   ├── __init__.py
│   └── main.py          # all routes, validation and SQL in one readable file
├── tests/
│   └── test_expenses.py # 10 tests: CRUD, summary maths, validation, filters, export
├── requirements.txt
└── .gitignore           # *.db, __pycache__, .venv
```

## Testing

```bash
pytest tests/ -v
```

10 tests, all passing (verified 3 Dec 2026, FastAPI 0.165.0, pytest 9.2.0): full CRUD; summary maths asserted from hand-computed numbers (Food 100 + 200, Travel 500 → total 800, average 800/31 = 25.81, and a November expense that must not count); negative and zero amounts rejected (422); bad dates rejected; category/date filters; pagination with no overlap between pages; an empty-month summary; and CSV export (including export with a filter).

## Limits

- Single-user, no authentication — anyone who can reach the API can read and change all expenses.
- "Average per day" means total divided by days in the month, a deliberate choice, not an average over days with spending.
- SQLite is a single file on one machine; this is a learning project, not a multi-user service.
- Runs locally only — it is not deployed anywhere.

## Contributing

A personal project by Vinod Guruswamy. Issues and suggestions are welcome.

## License

MIT — see [LICENSE](LICENSE).
