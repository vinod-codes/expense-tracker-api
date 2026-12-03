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


