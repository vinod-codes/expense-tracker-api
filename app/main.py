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


