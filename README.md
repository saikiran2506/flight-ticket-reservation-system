# ✈ Flight Ticket Reservation System

A web-based flight booking app built with **Python, Flask and SQLite**.

## Features
- User registration, login, logout (hashed passwords)
- Search flights by origin, destination and optional date
- Book tickets with automatic unique seat allocation and a 6-character PNR
- Transaction-safe booking and cancellation (no overbooking)
- Printable e-ticket page
- "My Bookings" with cancellation
- Admin dashboard: add/delete flights, see bookings and revenue

## Project structure
```
app.py              Flask app, routes and database logic
templates/          Jinja2 HTML templates
static/style.css    Styling (light/dark aware)
tests/test_app.py   Pytest test suite
```

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

The database (`instance/flights.db`) is created automatically with sample flights.

**Default admin:** `admin@example.com` / `admin123` — change this before any real use.

## Run tests
```bash
pytest
```

## Configuration
Set a strong secret key in production: `export SECRET_KEY="your-random-string"`

## Possible improvements
CSRF protection (Flask-WTF), payment integration, multi-passenger bookings, email confirmations, seat map, PostgreSQL.

## License
MIT
