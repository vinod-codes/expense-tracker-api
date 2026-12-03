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
