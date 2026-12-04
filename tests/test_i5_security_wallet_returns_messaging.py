"""Iteration 5 coverage for authorization, wallet, returns, and message images.

The endpoint tests that do not need PostgreSQL run with Flask's test client.
The balance/refund integration cases are intentionally gated by
``CLOUDMART_TEST_DSN`` so they can never touch a real database.
"""

import io
import os
import sys
from unittest.mock import MagicMock

import pytest
import psycopg

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)
import application as appmod  # noqa: E402
from db_helpers import reset_database  # noqa: E402


@pytest.fixture
def client(monkeypatch):
    appmod.app.config["TESTING"] = True
    monkeypatch.setattr(appmod, "current_session_user_id", lambda: None)
    monkeypatch.setattr(appmod, "current_session_is_admin", lambda: False)
    monkeypatch.setattr(appmod, "cleanup_expired_pins", lambda: 0)
    return appmod.app.test_client()


@pytest.fixture
def image_client(monkeypatch):
    appmod.app.config["TESTING"] = True
    appmod.s3 = MagicMock()
    return appmod.app.test_client()


def upload(image_client, name="photo.png", mime="image/png", data=b"image-data"):
    return image_client.post(
        "/api/uploads/message",
        data={"file": (io.BytesIO(data), name)},
        content_type="multipart/form-data",
    )


# Messaging image attachments
def test_tc_msg_026_valid_image_attachment(image_client):
    """TC-MSG-026: a valid image is accepted and stored."""
    response = upload(image_client)
    assert response.status_code == 201
    assert response.get_json()["imageUrl"].startswith("/api/message-images/messages/")
    appmod.s3.put_object.assert_called_once()


def test_tc_msg_027_non_image_is_rejected(image_client):
    """TC-MSG-027: a non-image attachment is rejected."""
    response = upload(image_client, "notes.txt", "text/plain", b"not an image")
    assert response.status_code == 400


def test_tc_msg_028_oversized_image_is_rejected(image_client):
    """TC-MSG-028: images larger than 8 MB are rejected."""
    response = upload(image_client, data=b"x" * (8 * 1024 * 1024 + 1))
    assert response.status_code == 400
    assert "8 MB" in response.get_json()["error"]


def test_tc_msg_029_fabricated_image_url_is_rejected(client, monkeypatch):
    """TC-MSG-029: a fabricated image URL cannot be attached to a message."""
    monkeypatch.setattr(appmod, "current_session_user_id", lambda: 1)
    response = client.post("/api/messages", json={
        "sender_id": 1, "receiver_id": 2, "listing_id": 3,
        "body": "look", "image_url": "https://example.com/fake.png",
    })
    assert response.status_code == 400


def test_tc_msg_030_message_image_url_is_scoped_to_message_storage(client, monkeypatch):
    """TC-MSG-030: message attachments must use the message-image path."""
    monkeypatch.setattr(appmod, "current_session_user_id", lambda: 1)
    response = client.post("/api/messages", json={
        "sender_id": 1, "receiver_id": 2, "listing_id": 3,
        "body": "look", "image_url": "/api/listing-images/listings/x.png",
    })
    assert response.status_code == 400


# Session-based authorization
def test_tc_sec_006_listing_edit_cannot_use_browser_identity(client):
    """TC-SEC-006: listing edit requires an authenticated session."""
    response = client.put("/api/listings/1", json={"user_id": 1, "role": "admin"})
    assert response.status_code == 401


def test_tc_sec_007_listing_delete_and_reactivate_cannot_use_browser_identity(client):
    """TC-SEC-007: delete/reactivate require an authenticated session."""
    assert client.delete("/api/listings/1", json={"user_id": 1, "role": "admin"}).status_code == 401
    assert client.put("/api/listings/1/mark-active", json={"user_id": 1, "role": "admin"}).status_code == 401


def test_tc_sec_008_pin_cannot_use_browser_identity(client):
    """TC-SEC-008: PIN access requires the authenticated session."""
    assert client.get("/api/listings/1/get-pin?user_id=1&role=admin").status_code == 401


def test_tc_sec_009_return_cannot_use_browser_identity(client):
    """TC-SEC-009: return endpoints cannot use a browser-supplied user ID."""
    assert client.get("/api/returns/seller/1").status_code == 403
    assert client.post("/api/returns/request", json={"listing_id": 1, "buyer_id": 1, "reason": "bad"}).status_code == 400


def test_tc_sec_010_wishlist_cannot_use_browser_identity(client):
    """TC-SEC-010: wishlist access requires the authenticated session."""
    assert client.get("/api/wishlist?user_id=1").status_code == 401
    assert client.post("/api/wishlist", json={"user_id": 1, "listing_id": 1}).status_code == 401


def test_tc_sec_011_messaging_cannot_use_browser_identity(client):
    """TC-SEC-011: messages cannot be sent by spoofing sender_id."""
    response = client.post("/api/messages", json={
        "sender_id": 1, "receiver_id": 2, "listing_id": 3, "body": "spoof",
    })
    assert response.status_code == 400
    assert client.get("/api/messages/chats?user_id=1").status_code == 401


def test_tc_sec_012_wallet_cannot_use_browser_identity(client):
    """TC-SEC-012: wallet actions require the authenticated session."""
    assert client.get("/api/wallet/balance?user_id=1").status_code == 401
    assert client.post("/api/wallet/adjust", json={"user_id": 1, "action": "add", "amount": 5}).status_code == 401
    assert client.post("/api/wallet/transfer", json={"buyer_id": 1, "seller_id": 2, "amount": 5}).status_code == 401


# Return and wallet integration cases require a disposable PostgreSQL database.
DSN = os.getenv("CLOUDMART_TEST_DSN")
@pytest.fixture
def world(monkeypatch):
    if not DSN or "test" not in DSN.lower():
        pytest.skip("requires CLOUDMART_TEST_DSN pointing to a disposable test database")
    monkeypatch.setattr(appmod, "get_db_connection", lambda: psycopg.connect(DSN))
    reset_database(DSN)
    appmod.init_db()
    appmod.app.config["TESTING"] = True
    with psycopg.connect(DSN) as conn:
        conn.execute("TRUNCATE transactions, return_requests, wishlist, listings, messages, action_logs, users RESTART IDENTITY CASCADE")
        conn.execute("INSERT INTO users (email, username, password_hash, pirate_dollars, role) VALUES "
                     "('seller@my.hamptonu.edu', 'seller', 'x', 100, 'user'), "
                     "('buyer@my.hamptonu.edu', 'buyer', 'x', 100, 'user')")
        seller, buyer = conn.execute("SELECT id FROM users ORDER BY id").fetchall()
        seller_id, buyer_id = seller[0], buyer[0]
        conn.execute("INSERT INTO listings (user_id, title, price, category, condition, image, seller, status) "
                     "VALUES (%s, 'Test item', 10, 'Books', 'New', 'img', 'seller', 'active')", (seller_id,))
        listing_id = conn.execute("SELECT id FROM listings").fetchone()[0]
        conn.commit()
    return {"client": appmod.app.test_client(), "seller": seller_id, "buyer": buyer_id, "listing": listing_id}


def login_as(world, user_id):
    with world["client"].session_transaction() as sess:
        sess["user_id"] = user_id
        sess["role"] = "user"


def db_value(sql, args=()):
    with psycopg.connect(DSN) as conn:
        return conn.execute(sql, args).fetchone()[0]


def complete_sale(world):
    login_as(world, world["buyer"])
    assert world["client"].post(f"/api/listings/{world['listing']}/initiate-purchase", json={}).status_code == 200
    pin = db_value("SELECT verification_pin FROM listings WHERE id = %s", (world["listing"],))
    login_as(world, world["seller"])
    assert world["client"].post(f"/api/listings/{world['listing']}/confirm-purchase", json={"pin": pin}).status_code == 200


def request_return(world):
    login_as(world, world["buyer"])
    return world["client"].post("/api/returns/request", json={"listing_id": world["listing"], "reason": "not needed"})


def test_tc_ret_009_approved_return_refunds_buyer_and_reactivates_listing(world):
    """TC-RET-009: approval refunds buyer, charges seller, and reactivates listing."""
    complete_sale(world)
    assert request_return(world).status_code == 201
    login_as(world, world["seller"])
    response = world["client"].put("/api/returns/1/review", json={"action": "approve"})
    assert response.status_code == 200
    assert db_value("SELECT pirate_dollars FROM users WHERE id = %s", (world["buyer"],)) == 100
    assert db_value("SELECT pirate_dollars FROM users WHERE id = %s", (world["seller"],)) == 100
    assert db_value("SELECT status FROM listings WHERE id = %s", (world["listing"],)) == "active"
    assert db_value("SELECT COUNT(*) FROM transactions WHERE type = 'refund'") == 1


def test_tc_ret_010_denied_return_changes_no_balances(world):
    """TC-RET-010: denial does not create a refund or change balances."""
    complete_sale(world)
    assert request_return(world).status_code == 201
    login_as(world, world["seller"])
    assert world["client"].put("/api/returns/1/review", json={"action": "deny"}).status_code == 200
    assert db_value("SELECT pirate_dollars FROM users WHERE id = %s", (world["buyer"],)) == 90
    assert db_value("SELECT pirate_dollars FROM users WHERE id = %s", (world["seller"],)) == 110
    assert db_value("SELECT COUNT(*) FROM transactions WHERE type = 'refund'") == 0


def test_tc_ret_011_insufficient_seller_funds_are_atomic(world):
    """TC-RET-011: insufficient seller funds leave the request unchanged."""
    complete_sale(world)
    with psycopg.connect(DSN) as conn:
        conn.execute("UPDATE users SET pirate_dollars = 0 WHERE id = %s", (world["seller"],))
        conn.commit()
    assert request_return(world).status_code == 201
    login_as(world, world["seller"])
    assert world["client"].put("/api/returns/1/review", json={"action": "approve"}).status_code == 400
    assert db_value("SELECT status FROM return_requests WHERE id = 1") == "pending"
    assert db_value("SELECT status FROM listings WHERE id = %s", (world["listing"],)) == "sold"


def test_tc_ret_012_duplicate_return_review_is_rejected(world):
    """TC-RET-012: a return cannot be refunded twice."""
    complete_sale(world)
    assert request_return(world).status_code == 201
    login_as(world, world["seller"])
    assert world["client"].put("/api/returns/1/review", json={"action": "approve"}).status_code == 200
    assert world["client"].put("/api/returns/1/review", json={"action": "approve"}).status_code == 400
    assert db_value("SELECT COUNT(*) FROM transactions WHERE type = 'refund'") == 1


def test_tc_bal_003_add_money_records_deposit(world):
    """TC-BAL-003: adding money updates balance and history."""
    login_as(world, world["buyer"])
    assert world["client"].post("/api/wallet/adjust", json={"action": "add", "amount": 25}).status_code == 200
    assert db_value("SELECT pirate_dollars FROM users WHERE id = %s", (world["buyer"],)) == 125
    assert db_value("SELECT type FROM transactions ORDER BY id DESC LIMIT 1") == "deposit"


def test_tc_bal_006_remove_money_records_withdrawal(world):
    """TC-BAL-006: removing money updates balance and history."""
    login_as(world, world["buyer"])
    assert world["client"].post("/api/wallet/adjust", json={"action": "remove", "amount": 25}).status_code == 200
    assert db_value("SELECT pirate_dollars FROM users WHERE id = %s", (world["buyer"],)) == 75
    assert db_value("SELECT type FROM transactions ORDER BY id DESC LIMIT 1") == "withdrawal"


def test_tc_bal_007_invalid_amount_is_rejected(client, monkeypatch):
    """TC-BAL-007: invalid amounts are rejected before database access."""
    monkeypatch.setattr(appmod, "current_session_user_id", lambda: 1)
    for amount in (0, -1, "abc", float("inf")):
        response = client.post("/api/wallet/adjust", json={"action": "add", "amount": amount})
        assert response.status_code == 400


def test_tc_bal_008_transaction_history_is_scoped_to_logged_in_user(world):
    """TC-BAL-008: history returns only the authenticated user's records."""
    login_as(world, world["buyer"])
    world["client"].post("/api/wallet/adjust", json={"action": "add", "amount": 25})
    response = world["client"].get("/api/wallet/history?user_id=999")
    assert response.status_code == 200
    assert all(row["to_user_id"] == world["buyer"] for row in response.get_json())
