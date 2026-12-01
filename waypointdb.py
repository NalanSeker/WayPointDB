
import argparse
import os
import sqlite3
import sys
from datetime import date

DB = "waypoint.db"
WARN_PCT = 80.0  

SCHEMA = """
CREATE TABLE IF NOT EXISTS destinations (
    destination_id INTEGER PRIMARY KEY AUTOINCREMENT,
    city TEXT NOT NULL, country TEXT NOT NULL, timezone TEXT NOT NULL,
    UNIQUE (city, country));
CREATE TABLE IF NOT EXISTS trips (
    trip_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    destination_id INTEGER NOT NULL REFERENCES destinations(destination_id) ON DELETE RESTRICT,
    start_date TEXT NOT NULL, end_date TEXT NOT NULL,
    budget REAL NOT NULL CHECK (budget >= 0),
    currency TEXT NOT NULL CHECK (length(currency) = 3),
    CHECK (end_date >= start_date));
CREATE TABLE IF NOT EXISTS bookings (
    booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL REFERENCES trips(trip_id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('FLIGHT','TRAIN','HOTEL','ACTIVITY','OTHER')),
    provider TEXT NOT NULL,
    price REAL NOT NULL CHECK (price > 0),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','CONFIRMED','CANCELLED')));
CREATE TABLE IF NOT EXISTS expenses (
    expense_id INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id INTEGER NOT NULL REFERENCES trips(trip_id) ON DELETE CASCADE,
    booking_id INTEGER REFERENCES bookings(booking_id) ON DELETE SET NULL,
    category TEXT NOT NULL CHECK (category IN ('TRANSPORT','ACCOMMODATION','FOOD','TICKETS','OTHER')),
    description TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    incurred_on TEXT NOT NULL);
"""


class AppError(Exception):
    """Any user-facing problem (bad input, missing row, constraint)."""


def connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def one(conn, sql, args=()):
    row = conn.execute(sql, args).fetchone()
    if row is None:
        raise AppError("record not found")
    return row


def run(conn, sql, args=()):
    """Execute one write inside its own transaction; constraint errors become AppError."""
    try:
        with conn:
            return conn.execute(sql, args).lastrowid
    except sqlite3.IntegrityError as e:
        raise AppError(f"rejected by database: {e}")


def table(rows, cols):
    rows = [[str(r[c]) for c in cols] for r in rows]
    if not rows:
        return print("(no results)")
    w = [max(len(c), *(len(r[i]) for r in rows)) for i, c in enumerate(cols)]
    print("  ".join(c.ljust(w[i]) for i, c in enumerate(cols)))
    print("  ".join("-" * x for x in w))
    for r in rows:
        print("  ".join(v.ljust(w[i]) for i, v in enumerate(r)))


def num(text, name, positive=True):
    try:
        n = float(text)
    except (TypeError, ValueError):
        raise AppError(f"{name} must be a number (got {text!r})")
    if n < 0 or (positive and n == 0):
        raise AppError(f"{name} must be {'> 0' if positive else '>= 0'}")
    return n


def iso(text, name):
    try:
        return date.fromisoformat(text).isoformat()
    except (TypeError, ValueError):
        raise AppError(f"{name} must be YYYY-MM-DD (got {text!r})")



def budget_summary(conn, trip_id):
    t = one(conn, "SELECT * FROM trips WHERE trip_id=?", (trip_id,))
    spent = conn.execute("SELECT COALESCE(SUM(amount),0) FROM expenses WHERE trip_id=?", (trip_id,)).fetchone()[0]
    pct = 100 * spent / t["budget"] if t["budget"] else 100.0
    return t, spent, t["budget"] - spent, pct


def show_alert(conn, trip_id):
    """Rule: spent > budget -> OVER BUDGET; spent >= 80% -> WARNING; otherwise silent."""
    t, spent, left, pct = budget_summary(conn, trip_id)
    cur = t["currency"]
    if left < 0:
        print(f"\n*** ALERT [OVER BUDGET]: '{t['title']}' is over by {-left:.2f} {cur} ({pct:.1f}% used).")
        print(f"    Next step: raise it with `trip budget-set {trip_id} <amount>` or review `expense list {trip_id}`.")
    elif pct >= WARN_PCT:
        print(f"\n*** ALERT [WARNING]: '{t['title']}' used {pct:.1f}% of budget ({left:.2f} {cur} left).")
        print(f"    Next step: review spending with `trip budget {trip_id}`.")


def cmd_engine(conn, a):
    n = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
    print(f"Database engine : SQLite {sqlite3.sqlite_version} (file: {a.db})")
    print(f"Workload detail : one planner, one writer, {n} trips - small relational data.")
    print("Why SQLite      : no server, one portable file that persists, foreign keys + ACID")
    print("                  transactions (confirming a booking + its expense = both or neither).")


def cmd_trip(conn, a):
    if a.sub == "list":
        table(conn.execute("""SELECT t.trip_id, t.title, d.city, t.start_date, t.end_date, t.budget, t.currency
                              FROM trips t JOIN destinations d USING (destination_id) ORDER BY t.start_date"""),
              ["trip_id", "title", "city", "start_date", "end_date", "budget", "currency"])
    elif a.sub == "add":
        d = one(conn, "SELECT destination_id FROM destinations WHERE city=?", (a.city,))
        s, e = iso(a.start, "start"), iso(a.end, "end")
        print("Created trip", run(conn, "INSERT INTO trips (title,destination_id,start_date,end_date,budget,currency)"
                                  " VALUES (?,?,?,?,?,?)",
                                  (a.title, d[0], s, e, num(a.budget, "budget", False), a.currency.upper())))
    elif a.sub == "budget":
        t, spent, left, pct = budget_summary(conn, a.id)
        print(f"{t['title']} [{t['currency']}]  budget={t['budget']:.2f}  spent={spent:.2f}  "
              f"remaining={left:.2f}  used={pct:.1f}%  ({'OVER_BUDGET' if left < 0 else 'WITHIN_BUDGET'})")
        table(conn.execute("SELECT category, COUNT(*) AS n, SUM(amount) AS total FROM expenses "
                           "WHERE trip_id=? GROUP BY category ORDER BY total DESC", (a.id,)), ["category", "n", "total"])
        show_alert(conn, a.id)
    elif a.sub == "budget-set":
        one(conn, "SELECT 1 FROM trips WHERE trip_id=?", (a.id,))
        run(conn, "UPDATE trips SET budget=? WHERE trip_id=?", (num(a.amount, "amount", False), a.id))
        print("Budget updated.")
        show_alert(conn, a.id)
    elif a.sub == "delete":
        one(conn, "SELECT 1 FROM trips WHERE trip_id=?", (a.id,))
        run(conn, "DELETE FROM trips WHERE trip_id=?", (a.id,))
        print("Deleted trip", a.id, "(its bookings and expenses cascade)")


def cmd_booking(conn, a):
    if a.sub == "list":
        table(conn.execute("SELECT booking_id, kind, provider, price, status FROM bookings WHERE trip_id=?",
                           (a.trip_id,)), ["booking_id", "kind", "provider", "price", "status"])
    elif a.sub == "add":
        one(conn, "SELECT 1 FROM trips WHERE trip_id=?", (a.trip_id,))
        print("Created booking", run(conn, "INSERT INTO bookings (trip_id,kind,provider,price) VALUES (?,?,?,?)",
                                     (a.trip_id, a.kind.upper(), a.provider, num(a.price, "price"))))
    elif a.sub == "confirm":
        kinds = {"FLIGHT": "TRANSPORT", "TRAIN": "TRANSPORT", "HOTEL": "ACCOMMODATION", "ACTIVITY": "TICKETS"}
        b = one(conn, "SELECT * FROM bookings WHERE booking_id=?", (a.id,))
        if b["status"] != "PENDING":
            raise AppError(f"booking {a.id} is {b['status']}; only PENDING bookings can be confirmed")
        with conn:   # one transaction: status change + expense, both or neither
            conn.execute("UPDATE bookings SET status='CONFIRMED' WHERE booking_id=?", (a.id,))
            eid = conn.execute("INSERT INTO expenses (trip_id,booking_id,category,description,amount,incurred_on)"
                               " VALUES (?,?,?,?,?,?)",
                               (b["trip_id"], a.id, kinds.get(b["kind"], "OTHER"),
                                f"{b['kind'].title()} - {b['provider']}", b["price"],
                                iso(a.on, "on") if a.on else date.today().isoformat())).lastrowid
        print(f"Confirmed booking {a.id}; expense {eid} recorded.")
        show_alert(conn, b["trip_id"])


def cmd_expense(conn, a):
    if a.sub == "list":
        table(conn.execute("SELECT expense_id, incurred_on, category, description, amount FROM expenses "
                           "WHERE trip_id=? ORDER BY incurred_on, expense_id", (a.trip_id,)),
              ["expense_id", "incurred_on", "category", "description", "amount"])
    elif a.sub == "add":
        one(conn, "SELECT 1 FROM trips WHERE trip_id=?", (a.trip_id,))
        print("Created expense", run(conn, "INSERT INTO expenses (trip_id,category,description,amount,incurred_on)"
                                     " VALUES (?,?,?,?,?)",
                                     (a.trip_id, a.category.upper(), a.description, num(a.amount, "amount"),
                                      iso(a.on, "on") if a.on else date.today().isoformat())))
        show_alert(conn, a.trip_id)


def cmd_trace(conn, a):
    """Follow a link between actual records: expense -> booking -> trip -> destination."""
    e = one(conn, "SELECT * FROM expenses WHERE expense_id=?", (a.expense_id,))
    print(f"Expense  #{e['expense_id']}  {e['description']}  {e['amount']}  (booking_id={e['booking_id']})")
    if e["booking_id"]:
        b = one(conn, "SELECT * FROM bookings WHERE booking_id=?", (e["booking_id"],))
        print(f"  -> Booking #{b['booking_id']}  {b['kind']} {b['provider']}  {b['price']}  {b['status']}")
    else:
        print("  -> (not linked to a booking)")
    t = one(conn, "SELECT t.*, d.city, d.country, d.timezone FROM trips t JOIN destinations d USING (destination_id)"
                  " WHERE trip_id=?", (e["trip_id"],))
    print(f"  -> Trip    #{t['trip_id']}  {t['title']}  budget {t['budget']} {t['currency']}")
    print(f"  -> Destination  {t['city']}, {t['country']} ({t['timezone']})")


def cmd_seed(conn, a):
    with conn:
        conn.executemany("INSERT OR IGNORE INTO destinations (city,country,timezone) VALUES (?,?,?)",
                         [("Istanbul", "Turkiye", "Europe/Istanbul"), ("Rome", "Italy", "Europe/Rome"),
                          ("Kyoto", "Japan", "Asia/Tokyo")])
        conn.execute("INSERT OR IGNORE INTO trips (title,destination_id,start_date,end_date,budget,currency) "
                     "SELECT 'Istanbul Spring Getaway', destination_id, '2027-04-10', '2027-04-17', 1800, 'EUR' "
                     "FROM destinations WHERE city='Istanbul'")
        conn.execute("INSERT OR IGNORE INTO trips (title,destination_id,start_date,end_date,budget,currency) "
                     "SELECT 'Rome Weekend', destination_id, '2027-05-01', '2027-05-04', 600, 'EUR' "
                     "FROM destinations WHERE city='Rome'")
        if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0:
            conn.execute("INSERT INTO bookings (trip_id,kind,provider,price,status) VALUES (1,'FLIGHT','Turkish Airlines',420,'CONFIRMED')")
            conn.execute("INSERT INTO bookings (trip_id,kind,provider,price) VALUES (1,'HOTEL','Pera Palace Hotel',780)")
            conn.execute("INSERT INTO bookings (trip_id,kind,provider,price) VALUES (2,'TRAIN','Trenitalia',55)")
            conn.execute("INSERT INTO expenses (trip_id,booking_id,category,description,amount,incurred_on) "
                         "VALUES (1,1,'TRANSPORT','Flight LHE-IST',420,'2027-02-01')")
            conn.execute("INSERT INTO expenses (trip_id,category,description,amount,incurred_on) "
                         "VALUES (1,'TICKETS','Museum pass',45.5,'2027-04-11')")
    print("Seed complete (safe to run again).")


def cmd_reset(conn, a):
    conn.close()
    if os.path.exists(a.db):
        os.remove(a.db)
    c = connect(a.db)
    cmd_seed(c, a)
    c.close()
    print("Database reset to the demo data.")


def cmd_demo(conn, a):
    exe = f"python {os.path.basename(sys.argv[0])}"
    print(f"""WEEK 11 DEMO SCRIPT  (run `{exe} reset` first)
1. Database choice      {exe} engine
2. Entity organization  {exe} trace 1        (expense -> booking -> trip -> destination)
3. Predict:  "Trip 1 has 1800 EUR; 465.50 is spent. Does a 700 EUR dinner plus the 780 EUR hotel break the budget?"
4. Run the action       {exe} expense add 1 --category FOOD --description "Big dinner" --amount 700
                        {exe} booking confirm 2          -> OVER BUDGET alert + next step
5. Input changes the decision: {exe} trip budget-set 1 2500   -> alert disappears (and `trip budget-set 1 2000` -> warning)
6. Reopen the app       {exe} trip budget 1    (saved data is still there)""")


def build_parser():
    p = argparse.ArgumentParser(prog="waypointdb", description="WayPointDB travel & budget manager")
    p.add_argument("--db", default=DB)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("engine", cmd_engine), ("seed", cmd_seed), ("reset", cmd_reset), ("demo", cmd_demo)):
        sub.add_parser(name).set_defaults(fn=fn)
    x = sub.add_parser("trace"); x.add_argument("expense_id", type=int); x.set_defaults(fn=cmd_trace)

    def group(name, fn):
        g = sub.add_parser(name); g.set_defaults(fn=fn)
        return g.add_subparsers(dest="sub", required=True)

    t = group("trip", cmd_trip)
    t.add_parser("list")
    x = t.add_parser("add")
    for f in ("title", "city", "start", "end", "budget", "currency"):
        x.add_argument(f"--{f}", required=True)
    for n in ("budget", "delete"):
        t.add_parser(n).add_argument("id", type=int)
    x = t.add_parser("budget-set"); x.add_argument("id", type=int); x.add_argument("amount")

    b = group("booking", cmd_booking)
    b.add_parser("list").add_argument("trip_id", type=int)
    x = b.add_parser("add"); x.add_argument("trip_id", type=int)
    for f in ("kind", "provider", "price"):
        x.add_argument(f"--{f}", required=True)
    x = b.add_parser("confirm"); x.add_argument("id", type=int); x.add_argument("--on")

    e = group("expense", cmd_expense)
    e.add_parser("list").add_argument("trip_id", type=int)
    x = e.add_parser("add"); x.add_argument("trip_id", type=int)
    for f in ("category", "description", "amount"):
        x.add_argument(f"--{f}", required=True)
    x.add_argument("--on", help="YYYY-MM-DD (default today)")
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    conn = connect(a.db)
    try:
        a.fn(conn, a)
        return 0
    except AppError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    finally:
        try:
            conn.close()
        except sqlite3.Error:
            pass


if __name__ == "__main__":
    sys.exit(main())
