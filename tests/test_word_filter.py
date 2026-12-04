"""Tests for the inappropriate language filter (word_filter.py and the routes that call it).

Scope:    usernames (sign-up and profile change), listing titles (create and edit),
          and messages. Each blocked request must return 400 with a clear message and
          must save nothing. Clean text must still be saved.
Cases:    TC-WORD-001 to TC-WORD-014, TC-WORD-017 and TC-WORD-018 from the Test
          Specification, section 3.2.1.27. TC-WORD-015 (deployed site) and TC-WORD-016
          (error shown on the page) cannot run here and are done by hand.
Known gap: TC-WORD-018 is marked xfail(strict=True). It describes what the filter should
          do but does not do yet. It shows as "xfailed" in the pytest summary. If the
          filter is extended, it will turn into a failure that says to remove the marker.
Run:      CLOUDMART_TEST_DSN="host=127.0.0.1 port=5432 dbname=cloudmart_test user=postgres password=..." pytest tests/test_word_filter.py -v
Safety:   the database is wiped before every test, so its name must contain "test".

Author: Claude (Anthropic)
"""

import os
import sys

import psycopg
import pytest

for key, value in {"AWS_REGION": "us-east-1", "AWS_ACCESS_KEY_ID": "x", "AWS_SECRET_ACCESS_KEY": "x",
                   "BUCKET_NAME": "x", "ADMIN_BOOTSTRAP_TOKEN": "x"}.items():
    os.environ.setdefault(key, value)

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import application as appmod  # noqa: E402
from db_helpers import reset_database  # noqa: E402

DSN = os.getenv("CLOUDMART_TEST_DSN")
pytestmark = pytest.mark.skipif(not DSN or "test" not in DSN.lower(),
                                reason="set CLOUDMART_TEST_DSN to a throwaway database with test in its name")

BAD_WORD = "damn"
USERNAME_MESSAGE = "Username contains inappropriate language."
TITLE_MESSAGE = "Title contains inappropriate language."
MESSAGE_MESSAGE = "Message contains inappropriate language."


def query(sql, args=()):
    """Run a SELECT on the test database and return every row."""
    conn = psycopg.connect(DSN)
    cur = conn.cursor()
    cur.execute(sql, args)
    rows = cur.fetchall()
    conn.close()
    return rows


def run(sql, args=()):
    """Run one write statement on the test database and commit it."""
    conn = psycopg.connect(DSN)
    cur = conn.cursor()
    cur.execute(sql, args)
    conn.commit()
    conn.close()


@pytest.fixture(autouse=True)
def database(monkeypatch):
    """Point the app at the throwaway database and rebuild its tables."""
    monkeypatch.setattr(appmod, "get_db_connection", lambda: psycopg.connect(DSN))
    reset_database(DSN)
    appmod.init_db()
    appmod.app.config["TESTING"] = True


@pytest.fixture
def client():
    """Flask test client, used in place of Postman."""
    return appmod.app.test_client()


@pytest.fixture
def people():
    """Create a seller, a buyer and an admin. Returns their ids by username."""
    for name, role in (("seller", "user"), ("buyer", "user"), ("admin", "admin")):
        run("INSERT INTO users (email, username, password_hash, role) VALUES (%s, %s, 'x', %s)",
            (name + "@my.hamptonu.edu", name, role))
    return {row[1]: row[0] for row in query("SELECT id, username FROM users")}


def sign_in(client, user_id):
    """Give the test client a signed-in session, as logging in would."""
    with client.session_transaction() as session:
        session["user_id"] = user_id


def add_listing(seller_id, title="Plain Lamp"):
    """Insert one active listing owned by the seller and return its id."""
    run("INSERT INTO listings (user_id, title, price, category, condition, image, seller, status) "
        "VALUES (%s, %s, 20, 'Furniture', 'Used', 'img', 'seller', 'active')", (seller_id, title))
    return query("SELECT MAX(id) FROM listings")[0][0]


def register(client, username, email="pirate@my.hamptonu.edu"):
    """POST a sign-up request."""
    return client.post("/api/auth/register",
                       json={"email": email, "username": username, "password": "password123"})


def listing_body(user_id, title, category="Furniture"):
    """A complete, valid listing payload with the given title."""
    return {"user_id": user_id, "title": title, "price": 20, "category": category,
            "condition": "Used", "image": "img"}


def count(table):
    """Count the rows in a table."""
    return query("SELECT COUNT(*) FROM " + table)[0][0]


# ---------------------------------------------------------------- usernames at sign-up

def test_word_001_clean_username_is_accepted(client):
    """Scenario: Register with the username PirateAce and a valid Hampton email.

    Expected: 201 and the username is saved.
    """
    response = register(client, "PirateAce")
    assert response.status_code == 201
    assert query("SELECT username FROM users") == [("PirateAce",)]


def test_word_002_inappropriate_username_is_blocked(client):
    """Scenario: Register with the username damn.

    Expected: 400 with the username message, and no new row in the users table.
    """
    response = register(client, BAD_WORD)
    assert response.status_code == 400
    assert response.get_json()["error"] == USERNAME_MESSAGE
    assert count("users") == 0


def test_word_003_capital_letters_do_not_get_around_the_filter(client):
    """Scenario: Register with the username DaMn.

    Expected: Blocked with the same message as TC-WORD-002.
    """
    response = register(client, "DaMn")
    assert response.status_code == 400
    assert response.get_json()["error"] == USERNAME_MESSAGE
    assert count("users") == 0


def test_word_004_symbol_swap_is_caught(client):
    """Scenario: Register with the username d@mn.

    Expected: Blocked with the same message as TC-WORD-002.
    """
    response = register(client, "d@mn")
    assert response.status_code == 400
    assert response.get_json()["error"] == USERNAME_MESSAGE
    assert count("users") == 0


# ---------------------------------------------------------------- listing titles

def test_word_005_clean_listing_title_is_accepted(client, people):
    """Scenario: Create a listing titled Grandma's Futon.

    Expected: 201. The apostrophe is not treated as inappropriate.
    """
    response = client.post("/api/listings", json=listing_body(people["seller"], "Grandma's Futon"))
    assert response.status_code == 201
    assert query("SELECT title FROM listings") == [("Grandma's Futon",)]


def test_word_006_inappropriate_listing_title_is_blocked(client, people):
    """Scenario: Create a listing titled Damn Good Lamp.

    Expected: 400 with the title message, and no new listing saved.
    """
    response = client.post("/api/listings", json=listing_body(people["seller"], "Damn Good Lamp"))
    assert response.status_code == 400
    assert response.get_json()["error"] == TITLE_MESSAGE
    assert count("listings") == 0


def test_word_007_harmless_words_are_not_blocked(client, people):
    """Scenario: Create a listing titled Scunthorpe Class Ring.

    Expected: 201. Words that only contain a flagged string are allowed.
    """
    response = client.post("/api/listings",
                           json=listing_body(people["seller"], "Scunthorpe Class Ring", "Bags & Accessories"))
    assert response.status_code == 201
    assert query("SELECT title FROM listings") == [("Scunthorpe Class Ring",)]


def test_word_008_editing_a_title_is_also_checked(client, people):
    """Scenario: The seller edits an active listing and changes the title to Damn Good Lamp.

    Expected: 400 with the title message. The saved title is unchanged.
    """
    listing_id = add_listing(people["seller"])
    sign_in(client, people["seller"])
    body = listing_body(people["seller"], "Damn Good Lamp")
    body["role"] = "user"
    response = client.put("/api/listings/%s" % listing_id, json=body)
    assert response.status_code == 400
    assert response.get_json()["error"] == TITLE_MESSAGE
    assert query("SELECT title FROM listings WHERE id = %s", (listing_id,)) == [("Plain Lamp",)]


def test_word_009_admin_edits_are_also_checked(client, people):
    """Scenario: An admin edits another user's listing and changes the title to Damn Good Lamp.

    Expected: 400 with the title message. The saved title is unchanged.
    """
    listing_id = add_listing(people["seller"])
    sign_in(client, people["admin"])
    body = listing_body(people["admin"], "Damn Good Lamp")
    body["role"] = "admin"
    response = client.put("/api/listings/%s" % listing_id, json=body)
    assert response.status_code == 400
    assert response.get_json()["error"] == TITLE_MESSAGE
    assert query("SELECT title FROM listings WHERE id = %s", (listing_id,)) == [("Plain Lamp",)]


# ---------------------------------------------------------------- profile username

def test_word_010_inappropriate_new_username_is_blocked(client, people):
    """Scenario: A signed-in user changes their profile username to damn.

    Expected: 400 with the username message. The old username stays.
    """
    sign_in(client, people["seller"])
    response = client.put("/api/users/%s/profile" % people["seller"],
                          json={"user_id": people["seller"], "role": "user", "username": BAD_WORD})
    assert response.status_code == 400
    assert response.get_json()["error"] == USERNAME_MESSAGE
    assert query("SELECT username FROM users WHERE id = %s", (people["seller"],)) == [("seller",)]


def test_word_011_clean_new_username_is_accepted(client, people):
    """Scenario: A signed-in user changes their profile username to PirateAce2.

    Expected: 200 and the username is updated.
    """
    sign_in(client, people["seller"])
    response = client.put("/api/users/%s/profile" % people["seller"],
                          json={"user_id": people["seller"], "role": "user", "username": "PirateAce2"})
    assert response.status_code == 200
    assert response.get_json()["user"]["username"] == "PirateAce2"
    assert query("SELECT username FROM users WHERE id = %s", (people["seller"],)) == [("PirateAce2",)]


# ---------------------------------------------------------------- messages

def send(client, people, listing_id, body="", image_url=None):
    """The buyer messages the seller about a listing."""
    payload = {"sender_id": people["buyer"], "receiver_id": people["seller"],
               "listing_id": listing_id, "body": body}
    if image_url:
        payload["image_url"] = image_url
    sign_in(client, people["buyer"])
    return client.post("/api/messages", json=payload)


def test_word_012_clean_message_is_sent(client, people):
    """Scenario: The buyer sends the seller "Is this still available?" about an active listing.

    Expected: 201. The message is saved with is_read false.
    """
    listing_id = add_listing(people["seller"])
    response = send(client, people, listing_id, "Is this still available?")
    assert response.status_code == 201
    assert query("SELECT body, is_read FROM messages") == [("Is this still available?", False)]


def test_word_013_inappropriate_message_is_blocked(client, people):
    """Scenario: The buyer sends the seller "Damn, I want this".

    Expected: 400 with the message text, and no new row in the messages table.
    """
    listing_id = add_listing(people["seller"])
    response = send(client, people, listing_id, "Damn, I want this")
    assert response.status_code == 400
    assert response.get_json()["error"] == MESSAGE_MESSAGE
    assert count("messages") == 0


def test_word_014_image_only_message_is_not_affected(client, people):
    """Scenario: The buyer sends a message with an image and an empty body.

    Expected: 201. The message is saved. The filter does not reject an empty body.
    """
    listing_id = add_listing(people["seller"])
    response = send(client, people, listing_id, body="", image_url="/api/message-images/messages/pic.png")
    assert response.status_code == 201
    assert count("messages") == 1


# ---------------------------------------------------------------- added numbers, and the known gap

def test_word_017_flagged_word_with_extra_characters_is_blocked(client):
    """Scenario: Register with the username damn99.

    Expected: 400 with the username message, and no new row in the users table.
    """
    response = register(client, "damn99")
    assert response.status_code == 400
    assert response.get_json()["error"] == USERNAME_MESSAGE
    assert count("users") == 0


@pytest.mark.xfail(strict=True, reason="Known gap: return reasons are not filtered.")
def test_word_018_other_text_boxes_are_not_filtered(client, people):
    """Scenario: The buyer submits a return request whose reason contains damn.

    Expected: Blocked. Known gap: the filter is only on usernames, titles and messages.
    """
    listing_id = add_listing(people["seller"])
    run("UPDATE listings SET status = 'sold', buyer_email = %s WHERE id = %s",
        ("buyer@my.hamptonu.edu", listing_id))
    sign_in(client, people["buyer"])
    response = client.post("/api/returns/request", json={
        "listing_id": listing_id, "buyer_id": people["buyer"],
        "buyer_email": "buyer@my.hamptonu.edu", "reason": "This is damn broken"})
    assert response.status_code == 400
    assert count("return_requests") == 0
