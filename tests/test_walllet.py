"""Unit tests for the current wallet helper API.

These tests use fake connections and never touch a real database.
"""

import os
import sys
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, ROOT)

from Wallet import (  # noqa: E402
    check_for_sufficent_funds,
    get_balance,
    get_transaction_history,
    transfer_money,
    update_money,
)


def fake_connection(fetchone=None, fetchall=None, rowcount=1):
    cur = MagicMock()
    cur.fetchone.return_value = fetchone
    cur.fetchall.return_value = fetchall or []
    cur.rowcount = rowcount
    conn = MagicMock()
    conn.cursor.return_value = cur
    return conn, cur


def test_get_balance_existing_user():
    conn, cur = fake_connection(fetchone=(Decimal("20.50"),))
    assert get_balance(cur, 2) == 20.5


def test_get_balance_missing_user():
    conn, cur = fake_connection(fetchone=None)
    assert get_balance(cur, 999) is None


def test_check_for_sufficient_funds():
    cur = MagicMock()
    cur.fetchone.side_effect = [(100,)]
    assert check_for_sufficent_funds(cur, 1, 50) is True


def test_check_for_sufficient_funds_rejects_shortfall():
    cur = MagicMock()
    cur.fetchone.side_effect = [(100,)]
    assert check_for_sufficent_funds(cur, 1, 150) is False


def test_update_money_commits():
    conn, cur = fake_connection(rowcount=1)
    update_money(conn, cur, 1, 75)
    cur.execute.assert_called_once()
    conn.commit.assert_called_once()


def test_transfer_money_success_and_records_transaction():
    conn, cur = fake_connection(fetchall=[(1, 100), (2, 20)])
    assert transfer_money(conn, 1, 2, 50) == 0
    assert cur.execute.call_count >= 3
    conn.commit.assert_called_once()


def test_transfer_money_rejects_insufficient_funds_without_commit():
    conn, cur = fake_connection(fetchall=[(1, 10), (2, 20)])
    assert transfer_money(conn, 1, 2, 50) == 1
    conn.rollback.assert_called_once()
    conn.commit.assert_not_called()


def test_transfer_money_rejects_unknown_seller():
    conn, cur = fake_connection(fetchall=[(1, 100)])
    assert transfer_money(conn, 1, 2, 50) == 1
    conn.rollback.assert_called_once()


def test_transfer_money_rejects_self_transfer_and_invalid_amount():
    conn, cur = fake_connection(fetchall=[(1, 100)])
    assert transfer_money(conn, 1, 1, 50) == 1
    assert transfer_money(conn, 1, 2, 0) == 1
    assert conn.commit.call_count == 0


def test_wallet_transfer_endpoint_requires_session(monkeypatch):
    import application

    monkeypatch.setattr(application, "current_session_user_id", lambda: None)
    client = application.app.test_client()
    response = client.post("/api/wallet/transfer", json={"buyer_id": 1, "seller_id": 2, "amount": 5})
    assert response.status_code == 401


def test_transaction_history_maps_rows():
    cur = MagicMock()
    cur.fetchall.return_value = [(1, 1, 2, "alice", "bob", Decimal("5.00"), "deposit", None)]
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    assert get_transaction_history(lambda: conn, 1) == [{
        "id": 1,
        "from_user_id": 1,
        "to_user_id": 2,
        "from_username": "alice",
        "to_username": "bob",
        "amount": 5.0,
        "type": "deposit",
        "created_at": None,
    }]
