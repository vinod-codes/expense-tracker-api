"""Tests for the Expense Tracker API.

Each test runs against a fresh, empty temporary database so tests never
touch the real expenses.db and never depend on each other's data.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import DB_PATH, app, init_db


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Point the app at a throwaway DB file for every test."""
    test_db = tmp_path / "test_expenses.db"
    monkeypatch.setattr("app.main.DB_PATH", test_db)
    init_db(test_db)
    yield


@pytest.fixture
def client():
    return TestClient(app)


def add(client, amount, category, date, note=""):
    resp = client.post(
        "/expenses",
        json={"amount": amount, "category": category, "date": date, "note": note},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- CRUD ---------------------------------------------------------------


def test_create_and_get(client):
    created = add(client, 250.0, "Food", "2026-12-01", "Lunch")
    assert created["id"] == 1
    assert created["amount"] == 250.0
    assert created["category"] == "Food"

    got = client.get(f"/expenses/{created['id']}")
    assert got.status_code == 200
    assert got.json() == created


def test_update_and_delete(client):
    created = add(client, 100.0, "Travel", "2026-12-02")

    updated = client.put(
        f"/expenses/{created['id']}",
        json={"amount": 180.0, "category": "Travel", "date": "2026-12-02",
              "note": "Auto fare"},
    )
    assert updated.status_code == 200
    assert updated.json()["amount"] == 180.0
    assert updated.json()["note"] == "Auto fare"

    deleted = client.delete(f"/expenses/{created['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/expenses/{created['id']}").status_code == 404


def test_unknown_id_returns_404(client):
    assert client.get("/expenses/999").status_code == 404
    assert client.delete("/expenses/999").status_code == 404
    assert client.put("/expenses/999", json={
        "amount": 10, "category": "Food", "date": "2026-12-01"}).status_code == 404


# --- Validation ---------------------------------------------------------


def test_negative_amount_rejected(client):
    resp = client.post("/expenses", json={
        "amount": -50, "category": "Food", "date": "2026-12-01"})
    assert resp.status_code == 422


def test_zero_amount_rejected(client):
    resp = client.post("/expenses", json={
        "amount": 0, "category": "Food", "date": "2026-12-01"})
    assert resp.status_code == 422


def test_bad_date_rejected(client):
    resp = client.post("/expenses", json={
        "amount": 50, "category": "Food", "date": "01-12-2026"})
    assert resp.status_code == 422
    resp = client.post("/expenses", json={
        "amount": 50, "category": "Food", "date": "2026-02-30"})  # no such day
    assert resp.status_code == 422


# --- Filters & pagination -----------------------------------------------


def test_filters_and_pagination(client):
    add(client, 100, "Food", "2026-12-01")
    add(client, 200, "Food", "2026-12-05")
    add(client, 500, "Travel", "2026-12-03")
    add(client, 50, "Food", "2026-11-28")  # different month

    by_cat = client.get("/expenses?category=Food")
    assert len(by_cat.json()) == 3

    by_range = client.get("/expenses?from=2026-12-01&to=2026-12-03")
    assert len(by_range.json()) == 2  # 100 Food + 500 Travel

    page1 = client.get("/expenses?page=1&limit=2")
    page2 = client.get("/expenses?page=2&limit=2")
    assert len(page1.json()) == 2
    assert len(page2.json()) == 2
    ids1 = {e["id"] for e in page1.json()}
    ids2 = {e["id"] for e in page2.json()}
    assert not ids1 & ids2  # no overlap between pages


# --- Summary maths (verified by hand) -----------------------------------


def test_summary_maths(client):
    # December 2026 has 31 days.
    # Food: 100 + 200 = 300 ; Travel: 500 ; total = 800 over 3 transactions.
    add(client, 100, "Food", "2026-12-01")
    add(client, 200, "Food", "2026-12-05")
    add(client, 500, "Travel", "2026-12-03")
    add(client, 999, "Food", "2026-11-30")  # other month — must not count

    resp = client.get("/expenses/summary?month=2026-12")
    assert resp.status_code == 200
    s = resp.json()
    assert s["total_spent"] == 800
    assert s["transaction_count"] == 3
    assert s["by_category"] == {"Food": 300, "Travel": 500}
    assert s["days_in_month"] == 31
    assert s["average_per_day"] == round(800 / 31, 2)  # 25.81


def test_summary_empty_month(client):
    s = client.get("/expenses/summary?month=2026-12").json()
    assert s["total_spent"] == 0
    assert s["transaction_count"] == 0
    assert s["by_category"] == {}
    assert s["average_per_day"] == 0


# --- Export ---------------------------------------------------------------


def test_export_csv(client):
    add(client, 100, "Food", "2026-12-01", "Lunch")
    add(client, 500, "Travel", "2026-12-03")

    resp = client.get("/expenses/export")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers["content-type"]
    lines = resp.text.strip().splitlines()
    assert lines[0] == "id,amount,category,date,note"
    assert len(lines) == 3  # header + 2 rows
    assert "Food" in lines[1] and "Travel" in lines[2]

    # Export respects filters too.
    resp = client.get("/expenses/export?category=Food")
    assert len(resp.text.strip().splitlines()) == 2
