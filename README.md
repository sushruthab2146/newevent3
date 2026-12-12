# Eventra - Event Management Application (Python/Flask)

A lightweight event management web app for planning functions (weddings, corporate events, birthdays, cultural programs). It covers event planning, scheduling/task management, guest management, and venue/vendor coordination with a SQLite database.

## Features
- **Dashboard**: overview stats, upcoming events, and pending task reminders
- **Event Planning**: create/update/delete events with type, client, schedule, budget, status, and notes
- **Scheduling & Task Management**: assign tasks per event with due dates, status tracking, and reminder flag
- **Guest Management**: add guests, track RSVP (Pending/Accepted/Declined) and meal preferences
- **Venue Management**: venue directory with capacity, pricing, availability, and booking
- **Vendor Management**: vendor directory (catering, decoration, photography, etc.) and assignment to events
- **Booking conflict check**: prevents double-booking a venue for the same event date

## Tech Stack
- **Backend**: Python 3, Flask
- **Database**: SQLite (auto-created as `event_manager.db`)
- **Frontend**: Jinja2 templates, custom CSS (responsive)

## Project Structure
```
app.py                 # Flask app, routes, DB schema/seed
templates/
  base.html            # Layout & navigation
  dashboard.html       # Dashboard
  events.html          # Event list + create form
  event_detail.html    # Event detail: tasks, guests, vendors, booking
  venues.html          # Venue directory
  vendors.html         # Vendor directory
static/
  style.css            # Styles
requirements.txt
README.md
```

## Setup & Run
1. **Install dependency**
   ```bash
   pip install -r requirements.txt
   ```
2. **Run the app**
   ```bash
   python app.py
   ```
3. Open http://127.0.0.1:5000 in your browser.

The SQLite database (`event_manager.db`) is created automatically on first run with sample venues and vendors.

## Core Modules (mapped to case study)
1. **Requirement Analysis & Planning** – modules for events, guests, tasks, venues, vendors, bookings
2. **System Design & Architecture** – Flask routes + SQLite relational schema with foreign keys
3. **Frontend & Backend Development** – server-rendered UI with forms and CRUD actions
4. **Core Functionalities Implementation** – scheduling/tasks, guest RSVP, venue booking, vendor assignment
5. **Testing & Debugging** – manual verification via `python -m py_compile app.py` and running the app

## Notes
- Default secret key is for local development only; change `SECRET_KEY` for production use.
- Delete `event_manager.db` to reset the app to a fresh seeded state.
