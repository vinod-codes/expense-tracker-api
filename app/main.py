"""
Expense Tracker API.

A small REST API for recording personal expenses and reporting on them.

Stack: FastAPI + stdlib sqlite3 (no ORM — plain SQL, easy to explain).
Storage: a SQLite file (expenses.db) created next to this module.

Run:
    uvicorn app.main:app --reload
"""

import calendar
import csv
import io
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

DB_PATH = Path(__file__).with_name("expenses.db")


def init_db(path: Path = DB_PATH) -> None:
    """Create the expenses table if it does not exist yet."""
    with sqlite3.connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                amount   REAL    NOT NULL CHECK (amount > 0),
                category TEXT    NOT NULL,
                date     TEXT    NOT NULL,   -- stored as YYYY-MM-DD
                note     TEXT    DEFAULT ''
            )
            """
        )


@contextmanager
def get_conn():
    """Yield a connection with dict-like rows, always closed afterwards."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Models (validation happens here — bad input never reaches the DB)
# ---------------------------------------------------------------------------


class ExpenseIn(BaseModel):
    """Payload for creating / replacing an expense."""

    amount: float = Field(..., gt=0, description="Must be greater than 0")
    category: str = Field(..., min_length=1, max_length=50)
    date: date  # Pydantic rejects anything that is not a real YYYY-MM-DD date
    note: str = ""

    @field_validator("category")
    @classmethod
    def strip_category(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("category must not be blank")
        return v


class ExpenseOut(ExpenseIn):
    """An expense as stored, plus its id."""

    id: int


def row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "amount": row["amount"],
        "category": row["category"],
        "date": row["date"],
        "note": row["note"] or "",
    }


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="Expense Tracker API")


@app.on_event("startup")
def _startup() -> None:
    init_db()


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


@app.post("/expenses", response_model=ExpenseOut, status_code=201)
def create_expense(payload: ExpenseIn):
    """Add one expense. amount must be > 0, date must be YYYY-MM-DD."""
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO expenses (amount, category, date, note) VALUES (?, ?, ?, ?)",
            (payload.amount, payload.category, payload.date.isoformat(), payload.note),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM expenses WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return row_to_dict(row)


@app.get("/expenses", response_model=list[ExpenseOut])
def list_expenses(
    category: str | None = Query(default=None, description="Exact category match"),
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
):
    """List expenses, newest first. Filters: category, from/to dates.
    Pagination: page (1-based) and limit (max 100 per page)."""
    where, params = [], []
    if category:
        where.append("category = ?")
        params.append(category)
    if from_date:
        where.append("date >= ?")
        params.append(from_date.isoformat())
    if to_date:
        where.append("date <= ?")
        params.append(to_date.isoformat())
    sql = "SELECT * FROM expenses"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY date DESC, id DESC LIMIT ? OFFSET ?"
    params += [limit, (page - 1) * limit]
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [row_to_dict(r) for r in rows]


@app.get("/expenses/summary")
def monthly_summary(month: str = Query(..., pattern=r"^\d{4}-\d{2}$",
                                        description="Month as YYYY-MM")):
    """Monthly report: total spent, spend by category, transaction count,
    and average spend per day (days in the month, not just days with spend)."""
    year, mon = int(month[:4]), int(month[5:7])
    if not 1 <= mon <= 12:
        raise HTTPException(status_code=422, detail="month must be a valid YYYY-MM")
    days_in_month = calendar.monthrange(year, mon)[1]
    start, end = f"{month}-01", f"{month}-{days_in_month:02d}"
    with get_conn() as conn:
        total_row = conn.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(amount), 0) AS total"
            " FROM expenses WHERE date BETWEEN ? AND ?",
            (start, end),
        ).fetchone()
        by_cat = conn.execute(
            "SELECT category, SUM(amount) AS total FROM expenses"
            " WHERE date BETWEEN ? AND ? GROUP BY category ORDER BY total DESC",
            (start, end),
        ).fetchall()
    total = round(total_row["total"], 2)
    return {
        "month": month,
        "total_spent": total,
        "transaction_count": total_row["n"],
        "average_per_day": round(total / days_in_month, 2),
        "days_in_month": days_in_month,
        "by_category": {r["category"]: round(r["total"], 2) for r in by_cat},
    }


@app.get("/expenses/export")
def export_csv(
    category: str | None = None,
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
):
    """Download the (optionally filtered) expenses as a CSV file."""
    where, params = [], []
    if category:
        where.append("category = ?")
        params.append(category)
    if from_date:
        where.append("date >= ?")
        params.append(from_date.isoformat())
    if to_date:
        where.append("date <= ?")
        params.append(to_date.isoformat())
    sql = "SELECT * FROM expenses"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY date ASC, id ASC"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "amount", "category", "date", "note"])
    for r in rows:
        writer.writerow([r["id"], r["amount"], r["category"], r["date"], r["note"]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=expenses.csv"},
    )


@app.get("/expenses/{expense_id}", response_model=ExpenseOut)
def get_expense(expense_id: int):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="expense not found")
    return row_to_dict(row)


@app.put("/expenses/{expense_id}", response_model=ExpenseOut)
def update_expense(expense_id: int, payload: ExpenseIn):
    """Replace an expense entirely (same validation as creation)."""
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE expenses SET amount = ?, category = ?, date = ?, note = ?"
            " WHERE id = ?",
            (payload.amount, payload.category, payload.date.isoformat(),
             payload.note, expense_id),
        )
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="expense not found")
        row = conn.execute(
            "SELECT * FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone()
    return row_to_dict(row)


@app.delete("/expenses/{expense_id}", status_code=204)
def delete_expense(expense_id: int):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="expense not found")
    return Response(status_code=204)
