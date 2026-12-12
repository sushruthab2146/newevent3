from __future__ import annotations

import sqlite3
from datetime import datetime, date
from pathlib import Path
from flask import Flask, g, redirect, render_template, request, url_for, flash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "event_manager.db"

app = Flask(__name__)
app.config["SECRET_KEY"] = "dev-secret-change-me"


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS venues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            location TEXT NOT NULL,
            capacity INTEGER NOT NULL,
            price_per_day REAL NOT NULL,
            contact TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Available'
        );

        CREATE TABLE IF NOT EXISTS vendors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            service_type TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT NOT NULL,
            price_range TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Available'
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            event_type TEXT NOT NULL,
            client_name TEXT NOT NULL,
            event_date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            venue_id INTEGER,
            budget REAL NOT NULL DEFAULT 0,
            notes TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Planning',
            FOREIGN KEY (venue_id) REFERENCES venues(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS guests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            rsvp_status TEXT NOT NULL DEFAULT 'Pending',
            meal_preference TEXT DEFAULT 'Standard',
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            assigned_to TEXT NOT NULL,
            due_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending',
            reminder TEXT NOT NULL DEFAULT 'No',
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            venue_id INTEGER NOT NULL,
            booking_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Confirmed',
            notes TEXT DEFAULT '',
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
            FOREIGN KEY (venue_id) REFERENCES venues(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS event_vendors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            vendor_id INTEGER NOT NULL,
            service_notes TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Assigned',
            UNIQUE(event_id, vendor_id),
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
            FOREIGN KEY (vendor_id) REFERENCES vendors(id) ON DELETE CASCADE
        );
        """
    )
    seed_data(db)
    db.commit()


def seed_data(db: sqlite3.Connection):
    if db.execute("SELECT COUNT(*) FROM venues").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO venues (name, location, capacity, price_per_day, contact, status) VALUES (?,?,?,?,?,?)",
            [
                ("Grand Palace Hall", "Downtown", 500, 2500, "555-1010", "Available"),
                ("Lakeside Garden", "North Lake", 200, 1500, "555-2020", "Available"),
                ("Skyline Conference Center", "Business Park", 300, 3200, "555-3030", "Available"),
            ],
        )
    if db.execute("SELECT COUNT(*) FROM vendors").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO vendors (name, service_type, phone, email, price_range, status) VALUES (?,?,?,?,?,?)",
            [
                ("Delight Caterers", "Catering", "555-1111", "delight@example.com", "$$", "Available"),
                ("Bloom Decor", "Decoration", "555-2222", "bloom@example.com", "$$", "Available"),
                ("SnapPro Photography", "Photography", "555-3333", "snapp@example.com", "$$$", "Available"),
                ("Rhythm DJ", "Entertainment", "555-4444", "rhythm@example.com", "$", "Available"),
            ],
        )


@app.before_request
def ensure_db():
    init_db()


def q(sql: str, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def run(sql: str, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


@app.route("/")
def dashboard():
    stats = {
        "events": q("SELECT COUNT(*) c FROM events", one=True)["c"],
        "upcoming": q("SELECT COUNT(*) c FROM events WHERE event_date >= date('now')", one=True)["c"],
        "venues": q("SELECT COUNT(*) c FROM venues", one=True)["c"],
        "vendors": q("SELECT COUNT(*) c FROM vendors", one=True)["c"],
        "pending_tasks": q("SELECT COUNT(*) c FROM tasks WHERE status != 'Completed'", one=True)["c"],
    }
    upcoming = q(
        """
        SELECT e.*, v.name AS venue_name
        FROM events e LEFT JOIN venues v ON e.venue_id = v.id
        WHERE e.event_date >= date('now')
        ORDER BY e.event_date ASC, e.start_time ASC LIMIT 5
        """
    )
    due_tasks = q(
        """
        SELECT t.*, e.name AS event_name
        FROM tasks t JOIN events e ON t.event_id = e.id
        WHERE t.status != 'Completed'
        ORDER BY t.due_date ASC LIMIT 5
        """
    )
    return render_template("dashboard.html", stats=stats, upcoming=upcoming, due_tasks=due_tasks, today=date.today().isoformat())


@app.route("/events")
def events():
    rows = q(
        """
        SELECT e.*, v.name AS venue_name,
          (SELECT COUNT(*) FROM guests g WHERE g.event_id=e.id) AS guest_count,
          (SELECT COUNT(*) FROM tasks t WHERE t.event_id=e.id AND t.status!='Completed') AS open_tasks
        FROM events e LEFT JOIN venues v ON e.venue_id = v.id
        ORDER BY e.event_date DESC
        """
    )
    venues = q("SELECT * FROM venues ORDER BY name")
    return render_template("events.html", events=rows, venues=venues)


@app.route("/events/create", methods=["POST"])
def create_event():
    f = request.form
    venue_id = f.get("venue_id") or None
    run(
        """INSERT INTO events (name,event_type,client_name,event_date,start_time,end_time,venue_id,budget,notes,status)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (f["name"], f["event_type"], f["client_name"], f["event_date"], f["start_time"], f["end_time"],
         venue_id, float(f.get("budget") or 0), f.get("notes", ""), f.get("status", "Planning")),
    )
    flash("Event created.", "success")
    return redirect(url_for("events"))


@app.route("/events/<int:event_id>")
def event_detail(event_id: int):
    event = q(
        "SELECT e.*, v.name AS venue_name, v.location AS venue_location FROM events e LEFT JOIN venues v ON e.venue_id=v.id WHERE e.id=?",
        (event_id,), one=True,
    )
    if not event:
        flash("Event not found.", "error")
        return redirect(url_for("events"))
    guests = q("SELECT * FROM guests WHERE event_id=? ORDER BY id DESC", (event_id,))
    tasks = q("SELECT * FROM tasks WHERE event_id=? ORDER BY due_date ASC", (event_id,))
    assigned = q(
        """SELECT ev.*, v.name, v.service_type, v.phone, v.email
           FROM event_vendors ev JOIN vendors v ON ev.vendor_id=v.id WHERE ev.event_id=? ORDER BY v.service_type""",
        (event_id,),
    )
    bookings = q(
        """SELECT b.*, v.name AS venue_name FROM bookings b JOIN venues v ON b.venue_id=v.id
           WHERE b.event_id=? ORDER BY b.booking_date DESC""",
        (event_id,),
    )
    all_venues = q("SELECT * FROM venues ORDER BY name")
    all_vendors = q("SELECT * FROM vendors ORDER BY service_type, name")
    assigned_ids = {r["vendor_id"] for r in assigned}
    available_vendors = [v for v in all_vendors if v["id"] not in assigned_ids]
    return render_template(
        "event_detail.html", event=event, guests=guests, tasks=tasks, assigned_vendors=assigned,
        bookings=bookings, venues=all_venues, vendors=available_vendors,
    )


@app.route("/events/<int:event_id>/update", methods=["POST"])
def update_event(event_id: int):
    f = request.form
    venue_id = f.get("venue_id") or None
    run(
        """UPDATE events SET name=?,event_type=?,client_name=?,event_date=?,start_time=?,end_time=?,
           venue_id=?,budget=?,notes=?,status=? WHERE id=?""",
        (f["name"], f["event_type"], f["client_name"], f["event_date"], f["start_time"], f["end_time"],
         venue_id, float(f.get("budget") or 0), f.get("notes", ""), f.get("status", "Planning"), event_id),
    )
    flash("Event updated.", "success")
    return redirect(url_for("event_detail", event_id=event_id))


@app.route("/events/<int:event_id>/delete", methods=["POST"])
def delete_event(event_id: int):
    run("DELETE FROM events WHERE id=?", (event_id,))
    flash("Event deleted.", "success")
    return redirect(url_for("events"))


@app.route("/events/<int:event_id>/guests/add", methods=["POST"])
def add_guest(event_id: int):
    f = request.form
    run(
        "INSERT INTO guests (event_id,name,email,phone,rsvp_status,meal_preference) VALUES (?,?,?,?,?,?)",
        (event_id, f["name"], f.get("email"), f.get("phone"), f.get("rsvp_status", "Pending"), f.get("meal_preference", "Standard")),
    )
    flash("Guest added.", "success")
    return redirect(url_for("event_detail", event_id=event_id))


@app.route("/guests/<int:guest_id>/rsvp", methods=["POST"])
def update_rsvp(guest_id: int):
    guest = q("SELECT * FROM guests WHERE id=?", (guest_id,), one=True)
    if not guest:
        return redirect(url_for("events"))
    run("UPDATE guests SET rsvp_status=? WHERE id=?", (request.form["rsvp_status"], guest_id))
    return redirect(url_for("event_detail", event_id=guest["event_id"]))


@app.route("/guests/<int:guest_id>/delete", methods=["POST"])
def delete_guest(guest_id: int):
    guest = q("SELECT * FROM guests WHERE id=?", (guest_id,), one=True)
    if guest:
        run("DELETE FROM guests WHERE id=?", (guest_id,))
        return redirect(url_for("event_detail", event_id=guest["event_id"]))
    return redirect(url_for("events"))


@app.route("/events/<int:event_id>/tasks/add", methods=["POST"])
def add_task(event_id: int):
    f = request.form
    run(
        "INSERT INTO tasks (event_id,title,assigned_to,due_date,status,reminder) VALUES (?,?,?,?,?,?)",
        (event_id, f["title"], f["assigned_to"], f["due_date"], f.get("status", "Pending"), f.get("reminder", "No")),
    )
    flash("Task added.", "success")
    return redirect(url_for("event_detail", event_id=event_id))


@app.route("/tasks/<int:task_id>/status", methods=["POST"])
def update_task_status(task_id: int):
    task = q("SELECT * FROM tasks WHERE id=?", (task_id,), one=True)
    if not task:
        return redirect(url_for("events"))
    run("UPDATE tasks SET status=? WHERE id=?", (request.form["status"], task_id))
    return redirect(url_for("event_detail", event_id=task["event_id"]))


@app.route("/tasks/<int:task_id>/delete", methods=["POST"])
def delete_task(task_id: int):
    task = q("SELECT * FROM tasks WHERE id=?", (task_id,), one=True)
    if task:
        run("DELETE FROM tasks WHERE id=?", (task_id,))
        return redirect(url_for("event_detail", event_id=task["event_id"]))
    return redirect(url_for("events"))


@app.route("/venues")
def venues():
    rows = q(
        """SELECT v.*,
           (SELECT COUNT(*) FROM bookings b WHERE b.venue_id=v.id AND b.status='Confirmed') AS bookings_count
           FROM venues v ORDER BY v.name"""
    )
    return render_template("venues.html", venues=rows)


@app.route("/venues/add", methods=["POST"])
def add_venue():
    f = request.form
    run(
        "INSERT INTO venues (name,location,capacity,price_per_day,contact,status) VALUES (?,?,?,?,?,?)",
        (f["name"], f["location"], int(f["capacity"]), float(f["price_per_day"]), f["contact"], f.get("status", "Available")),
    )
    flash("Venue added.", "success")
    return redirect(url_for("venues"))


@app.route("/venues/<int:venue_id>/delete", methods=["POST"])
def delete_venue(venue_id: int):
    run("DELETE FROM venues WHERE id=?", (venue_id,))
    flash("Venue removed.", "success")
    return redirect(url_for("venues"))


@app.route("/vendors")
def vendors():
    rows = q("SELECT * FROM vendors ORDER BY service_type, name")
    return render_template("vendors.html", vendors=rows)


@app.route("/vendors/add", methods=["POST"])
def add_vendor():
    f = request.form
    run(
        "INSERT INTO vendors (name,service_type,phone,email,price_range,status) VALUES (?,?,?,?,?,?)",
        (f["name"], f["service_type"], f["phone"], f["email"], f["price_range"], f.get("status", "Available")),
    )
    flash("Vendor added.", "success")
    return redirect(url_for("vendors"))


@app.route("/vendors/<int:vendor_id>/delete", methods=["POST"])
def delete_vendor(vendor_id: int):
    run("DELETE FROM vendors WHERE id=?", (vendor_id,))
    flash("Vendor removed.", "success")
    return redirect(url_for("vendors"))


@app.route("/events/<int:event_id>/vendors/assign", methods=["POST"])
def assign_vendor(event_id: int):
    f = request.form
    try:
        run(
            "INSERT INTO event_vendors (event_id,vendor_id,service_notes,status) VALUES (?,?,?,?)",
            (event_id, int(f["vendor_id"]), f.get("service_notes", ""), "Assigned"),
        )
        flash("Vendor assigned to event.", "success")
    except sqlite3.IntegrityError:
        flash("Vendor already assigned.", "error")
    return redirect(url_for("event_detail", event_id=event_id))


@app.route("/event-vendors/<int:ev_id>/delete", methods=["POST"])
def remove_event_vendor(ev_id: int):
    row = q("SELECT event_id FROM event_vendors WHERE id=?", (ev_id,), one=True)
    if row:
        run("DELETE FROM event_vendors WHERE id=?", (ev_id,))
        return redirect(url_for("event_detail", event_id=row["event_id"]))
    return redirect(url_for("events"))


@app.route("/events/<int:event_id>/bookings/add", methods=["POST"])
def add_booking(event_id: int):
    f = request.form
    venue_id = int(f["venue_id"])
    conflict = q(
        """SELECT b.id FROM bookings b JOIN events e ON b.event_id=e.id
           WHERE b.venue_id=? AND b.status='Confirmed' AND e.event_date=(
               SELECT event_date FROM events WHERE id=?
           ) AND b.event_id!=?""",
        (venue_id, event_id, event_id), one=True,
    )
    if conflict:
        flash("Venue is already booked for that date.", "error")
        return redirect(url_for("event_detail", event_id=event_id))
    run(
        "INSERT INTO bookings (event_id,venue_id,booking_date,status,notes) VALUES (?,?,?,?,?)",
        (event_id, venue_id, f.get("booking_date") or date.today().isoformat(), "Confirmed", f.get("notes", "")),
    )
    run("UPDATE events SET venue_id=? WHERE id=?", (venue_id, event_id))
    flash("Venue booked for event.", "success")
    return redirect(url_for("event_detail", event_id=event_id))


@app.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
def cancel_booking(booking_id: int):
    row = q("SELECT event_id FROM bookings WHERE id=?", (booking_id,), one=True)
    if row:
        run("UPDATE bookings SET status='Cancelled' WHERE id=?", (booking_id,))
        return redirect(url_for("event_detail", event_id=row["event_id"]))
    return redirect(url_for("events"))


@app.template_filter("is_past")
def is_past(value):
    try:
        return value < date.today().isoformat()
    except Exception:
        return False


if __name__ == "__main__":
    with app.app_context():
        init_db()
    app.run(debug=True)
