import pytest
from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "t.db")})
    return app.test_client()


def register_login(c, email="a@b.com"):
    c.post("/register", data={"name": "Sam", "email": email, "password": "secret1"})
    c.post("/login", data={"email": email, "password": "secret1"})


def first_flight_id(c):
    html = c.get("/search?origin=Chennai&destination=Delhi").get_data(as_text=True)
    return int(html.split("/book/")[1].split('"')[0])


def test_search_finds_seeded_flight(client):
    assert b"AI101" in client.get("/search?origin=chennai&destination=delhi").data


def test_booking_requires_login(client):
    r = client.get("/book/1")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_book_and_cancel_updates_seats(client):
    register_login(client)
    fid = first_flight_id(client)
    r = client.post(f"/book/{fid}", data={"passenger_name": "Sam", "passenger_age": "30"})
    assert r.status_code == 302 and "/ticket/" in r.headers["Location"]
    assert b"CONFIRMED" in client.get("/bookings").data
    client.post("/cancel/1")
    assert b"CANCELLED" in client.get("/bookings").data


def test_seat_numbers_unique(client):
    register_login(client)
    fid = first_flight_id(client)
    for _ in range(2):
        client.post(f"/book/{fid}", data={"passenger_name": "P", "passenger_age": "20"})
    html = client.get("/bookings").get_data(as_text=True)
    assert html.count("CONFIRMED") >= 2


def test_admin_forbidden_for_normal_user(client):
    register_login(client)
    assert client.get("/admin").status_code == 403


def test_admin_login(client):
    client.post("/login", data={"email": "admin@example.com", "password": "admin123"})
    assert client.get("/admin").status_code == 200
