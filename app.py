"""Flight Ticket Reservation System - Flask + SQLite."""
import os
import secrets
import sqlite3
import string
from datetime import datetime, timedelta
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS flights (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    flight_no TEXT NOT NULL,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    departure TEXT NOT NULL,
    arrival TEXT NOT NULL,
    price REAL NOT NULL,
    seats_total INTEGER NOT NULL,
    seats_available INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pnr TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    flight_id INTEGER NOT NULL REFERENCES flights(id),
    passenger_name TEXT NOT NULL,
    passenger_age INTEGER NOT NULL,
    seat_no INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'CONFIRMED',
    booked_at TEXT NOT NULL
);
"""


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-change-me"),
        DATABASE=os.path.join(app.instance_path, "flights.db"),
    )
    if config:
        app.config.update(config)
    os.makedirs(app.instance_path, exist_ok=True)

    # ---------- database helpers ----------
    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"], isolation_level=None)
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = sqlite3.connect(app.config["DATABASE"])
        db.executescript(SCHEMA)
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            db.execute(
                "INSERT INTO users (name,email,password_hash,is_admin) VALUES (?,?,?,1)",
                ("Admin", "admin@example.com", generate_password_hash("admin123")))
        if db.execute("SELECT COUNT(*) FROM flights").fetchone()[0] == 0:
            base = datetime.now().replace(minute=0, second=0, microsecond=0)
            routes = [
                ("AI101", "Chennai", "Delhi", 2, 6, 2.8, 5400, 60),
                ("6E202", "Chennai", "Mumbai", 3, 7, 2.0, 3900, 60),
                ("SG303", "Delhi", "Bengaluru", 4, 9, 2.7, 4800, 50),
                ("AI404", "Mumbai", "Chennai", 5, 14, 2.0, 4100, 60),
                ("6E505", "Bengaluru", "Hyderabad", 6, 18, 1.2, 2600, 40),
                ("UK606", "Delhi", "Chennai", 7, 20, 2.9, 5600, 50),
            ]
            for no, o, d, days, hour, dur, price, seats in routes:
                dep = (base + timedelta(days=days)).replace(hour=hour)
                arr = dep + timedelta(hours=dur)
                db.execute(
                    "INSERT INTO flights (flight_no,origin,destination,departure,arrival,"
                    "price,seats_total,seats_available) VALUES (?,?,?,?,?,?,?,?)",
                    (no, o, d, dep.strftime("%Y-%m-%dT%H:%M"),
                     arr.strftime("%Y-%m-%dT%H:%M"), price, seats, seats))
        db.commit()
        db.close()

    init_db()

    # ---------- auth helpers ----------
    @app.before_request
    def load_user():
        g.user = None
        if "user_id" in session:
            g.user = get_db().execute(
                "SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()

    def login_required(view):
        @wraps(view)
        def wrapped(*a, **kw):
            if g.user is None:
                flash("Please log in first.", "error")
                return redirect(url_for("login", next=request.path))
            return view(*a, **kw)
        return wrapped

    def admin_required(view):
        @wraps(view)
        @login_required
        def wrapped(*a, **kw):
            if not g.user["is_admin"]:
                abort(403)
            return view(*a, **kw)
        return wrapped

    @app.template_filter("dt")
    def fmt_dt(value):
        return datetime.strptime(value, "%Y-%m-%dT%H:%M").strftime("%d %b %Y, %H:%M")

    def new_pnr(db):
        alphabet = string.ascii_uppercase + string.digits
        while True:
            pnr = "".join(secrets.choice(alphabet) for _ in range(6))
            if not db.execute("SELECT 1 FROM bookings WHERE pnr=?", (pnr,)).fetchone():
                return pnr

    # ---------- public pages ----------
    @app.route("/")
    def index():
        db = get_db()
        cities = sorted({r[0] for r in db.execute(
            "SELECT origin FROM flights UNION SELECT destination FROM flights")})
        return render_template("index.html", cities=cities)

    @app.route("/search")
    def search():
        origin = request.args.get("origin", "").strip()
        dest = request.args.get("destination", "").strip()
        date = request.args.get("date", "").strip()
        sql = ("SELECT * FROM flights WHERE lower(origin)=lower(?) "
               "AND lower(destination)=lower(?) AND departure >= ?")
        params = [origin, dest, datetime.now().strftime("%Y-%m-%dT%H:%M")]
        if date:
            sql += " AND substr(departure,1,10)=?"
            params.append(date)
        flights = get_db().execute(sql + " ORDER BY departure", params).fetchall()
        return render_template("search.html", flights=flights,
                               origin=origin, dest=dest, date=date)

    # ---------- accounts ----------
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            name = request.form["name"].strip()
            email = request.form["email"].strip().lower()
            pw = request.form["password"]
            if not name or not email or len(pw) < 6:
                flash("Fill all fields; password needs 6+ characters.", "error")
            else:
                try:
                    get_db().execute(
                        "INSERT INTO users (name,email,password_hash) VALUES (?,?,?)",
                        (name, email, generate_password_hash(pw)))
                    flash("Account created. Please log in.", "success")
                    return redirect(url_for("login"))
                except sqlite3.IntegrityError:
                    flash("That email is already registered.", "error")
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form["email"].strip().lower()
            user = get_db().execute(
                "SELECT * FROM users WHERE email=?", (email,)).fetchone()
            if user and check_password_hash(user["password_hash"], request.form["password"]):
                session.clear()
                session["user_id"] = user["id"]
                nxt = request.args.get("next", "")
                return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//")
                                else url_for("index"))
            flash("Invalid email or password.", "error")
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    # ---------- booking ----------
    @app.route("/book/<int:flight_id>", methods=["GET", "POST"])
    @login_required
    def book(flight_id):
        db = get_db()
        flight = db.execute("SELECT * FROM flights WHERE id=?", (flight_id,)).fetchone()
        if flight is None:
            abort(404)
        if request.method == "POST":
            name = request.form["passenger_name"].strip()
            try:
                age = int(request.form["passenger_age"])
            except ValueError:
                age = -1
            if not name or not (0 < age < 120):
                flash("Enter a valid passenger name and age.", "error")
                return render_template("book.html", flight=flight)
            db.execute("BEGIN IMMEDIATE")
            try:
                f = db.execute("SELECT * FROM flights WHERE id=?", (flight_id,)).fetchone()
                if f["seats_available"] < 1:
                    db.execute("ROLLBACK")
                    flash("Sorry, this flight is fully booked.", "error")
                    return redirect(url_for("index"))
                taken = {r[0] for r in db.execute(
                    "SELECT seat_no FROM bookings WHERE flight_id=? AND status='CONFIRMED'",
                    (flight_id,))}
                seat = next(s for s in range(1, f["seats_total"] + 1) if s not in taken)
                pnr = new_pnr(db)
                cur = db.execute(
                    "INSERT INTO bookings (pnr,user_id,flight_id,passenger_name,"
                    "passenger_age,seat_no,booked_at) VALUES (?,?,?,?,?,?,?)",
                    (pnr, g.user["id"], flight_id, name, age, seat,
                     datetime.now().strftime("%Y-%m-%dT%H:%M")))
                db.execute("UPDATE flights SET seats_available=seats_available-1 WHERE id=?",
                           (flight_id,))
                db.execute("COMMIT")
            except Exception:
                db.execute("ROLLBACK")
                raise
            flash("Booking confirmed!", "success")
            return redirect(url_for("ticket", booking_id=cur.lastrowid))
        return render_template("book.html", flight=flight)

    @app.route("/bookings")
    @login_required
    def my_bookings():
        rows = get_db().execute(
            "SELECT b.*, f.flight_no, f.origin, f.destination, f.departure, f.price "
            "FROM bookings b JOIN flights f ON f.id=b.flight_id "
            "WHERE b.user_id=? ORDER BY b.id DESC", (g.user["id"],)).fetchall()
        return render_template("bookings.html", bookings=rows)

    @app.route("/ticket/<int:booking_id>")
    @login_required
    def ticket(booking_id):
        b = get_db().execute(
            "SELECT b.*, f.flight_no, f.origin, f.destination, f.departure, f.arrival, "
            "f.price, u.name AS account_name FROM bookings b "
            "JOIN flights f ON f.id=b.flight_id JOIN users u ON u.id=b.user_id "
            "WHERE b.id=?", (booking_id,)).fetchone()
        if b is None or (b["user_id"] != g.user["id"] and not g.user["is_admin"]):
            abort(404)
        return render_template("ticket.html", b=b)

    @app.route("/cancel/<int:booking_id>", methods=["POST"])
    @login_required
    def cancel(booking_id):
        db = get_db()
        db.execute("BEGIN IMMEDIATE")
        try:
            b = db.execute(
                "SELECT * FROM bookings WHERE id=? AND user_id=? AND status='CONFIRMED'",
                (booking_id, g.user["id"])).fetchone()
            if b:
                db.execute("UPDATE bookings SET status='CANCELLED' WHERE id=?", (booking_id,))
                db.execute("UPDATE flights SET seats_available=seats_available+1 WHERE id=?",
                           (b["flight_id"],))
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
        flash("Booking cancelled." if b else "Nothing to cancel.", "success" if b else "error")
        return redirect(url_for("my_bookings"))

    # ---------- admin ----------
    @app.route("/admin")
    @admin_required
    def admin():
        db = get_db()
        flights = db.execute("SELECT * FROM flights ORDER BY departure").fetchall()
        stats = db.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(f.price),0) AS revenue FROM bookings b "
            "JOIN flights f ON f.id=b.flight_id WHERE b.status='CONFIRMED'").fetchone()
        return render_template("admin.html", flights=flights, stats=stats)

    @app.route("/admin/flights/add", methods=["POST"])
    @admin_required
    def add_flight():
        f = request.form
        try:
            seats = int(f["seats"])
            price = float(f["price"])
            datetime.strptime(f["departure"], "%Y-%m-%dT%H:%M")
            datetime.strptime(f["arrival"], "%Y-%m-%dT%H:%M")
            assert seats > 0 and price >= 0
        except (ValueError, KeyError, AssertionError):
            flash("Invalid flight details.", "error")
            return redirect(url_for("admin"))
        get_db().execute(
            "INSERT INTO flights (flight_no,origin,destination,departure,arrival,price,"
            "seats_total,seats_available) VALUES (?,?,?,?,?,?,?,?)",
            (f["flight_no"].strip().upper(), f["origin"].strip(), f["destination"].strip(),
             f["departure"], f["arrival"], price, seats, seats))
        flash("Flight added.", "success")
        return redirect(url_for("admin"))

    @app.route("/admin/flights/<int:flight_id>/delete", methods=["POST"])
    @admin_required
    def delete_flight(flight_id):
        db = get_db()
        if db.execute("SELECT 1 FROM bookings WHERE flight_id=? AND status='CONFIRMED'",
                      (flight_id,)).fetchone():
            flash("Cannot delete a flight with confirmed bookings.", "error")
        else:
            db.execute("DELETE FROM bookings WHERE flight_id=?", (flight_id,))
            db.execute("DELETE FROM flights WHERE id=?", (flight_id,))
            flash("Flight deleted.", "success")
        return redirect(url_for("admin"))

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
