# WayPointDB – Relational Travel and Budget Manager

## 1. Project Overview

WayPointDB is a Python command-line application that helps users manage trips, destinations, bookings, and travel expenses using a relational SQLite database.

The application provides budget tracking, spending summaries, booking confirmation, and automatic budget alerts.

## 2. Technologies Used

- Python
- SQLite
- argparse
- SQL

The application uses Python's built-in libraries and does not require an external database server.

## 3. Database Structure

The application contains four relational tables:

| Table | Description |
|---|---|
| destinations | Stores destination cities, countries, and time zones |
| trips | Stores trip information, dates, budgets, and currencies |
| bookings | Stores flight, train, hotel, and activity bookings |
| expenses | Stores travel expenses and optional booking references |

The database uses primary keys, foreign keys, UNIQUE constraints, CHECK constraints, and referential actions such as CASCADE, RESTRICT, and SET NULL.

## 4. Main Features

- Create, list, update budgets, and delete trips.
- Add and list bookings.
- Confirm pending bookings.
- Automatically create an expense when a booking is confirmed.
- Add and list travel expenses.
- Calculate total spending and remaining budget.
- Generate warnings when spending reaches 80% of the budget.
- Generate an over-budget alert when expenses exceed the budget.
- Trace relationships between expenses, bookings, trips, and destinations.
- Store data persistently in an SQLite database.
- Use parameterized SQL queries and database transactions.

## 5. Installation

Requirements:
- Python 3.10 or later

Clone the repository:

```bash
git clone https://github.com/NalanSeker/WayPointDB.git
cd WayPointDB
```

No external Python packages are required.

## 6. Usage

Initialize the database and display the database information:

```bash
python waypointdb.py engine
```

Insert the sample data:

```bash
python waypointdb.py seed
```

List trips:

```bash
python waypointdb.py trip list
```

Show a trip's budget summary:

```bash
python waypointdb.py trip budget 1
```

Add a new trip:

```bash
python waypointdb.py trip add --title "Kyoto Autumn" --city Kyoto --start 2027-11-01 --end 2027-11-10 --budget 3000 --currency USD
```

Add a booking:

```bash
python waypointdb.py booking add 1 --kind FLIGHT --provider "Example Airline" --price 500
```

List bookings:

```bash
python waypointdb.py booking list 1
```

Confirm a booking:

```bash
python waypointdb.py booking confirm 2
```

Add an expense:

```bash
python waypointdb.py expense add 1 --category FOOD --description "Dinner" --amount 50
```

List expenses:

```bash
python waypointdb.py expense list 1
```

Trace an expense's relationships:

```bash
python waypointdb.py trace 1
```

Update a trip budget:

```bash
python waypointdb.py trip budget-set 1 2500
```

Delete a trip:

```bash
python waypointdb.py trip delete 1
```

Display all available commands:

```bash
python waypointdb.py --help
```

## 7. Business Logic and Transactions

WayPointDB includes a budget monitoring rule:

- Below 80% budget usage: no alert.
- At or above 80%: warning alert.
- Above 100%: over-budget alert.

When a pending booking is confirmed, its status is updated and a corresponding expense is recorded within the same database transaction.

If the operation fails, the transaction is rolled back to prevent partial updates.

## 8. Database Persistence

All records are stored in `waypoint.db`.

Each command connects to the database file, performs the requested operation, and closes the connection. Data remains available when the application is restarted.

## 9. Testing

The project includes automated tests using Python's built-in unittest framework.

Run the tests with:

```bash
python -m unittest discover -s tests -v 
```

## 10. Demo Commands

To display the demonstration instructions:

```bash
python waypointdb.py demo
```

To reset the database to its sample data:

```bash
python waypointdb.py reset
```

**Warning:** The reset command deletes the existing database file and recreates it with the demonstration data. Existing changes will be lost.

## 11. Project Structure

WayPointDB/
│
├── waypointdb.py
├── README.md
├── .gitignore
├── tests/
│
└── contributions/
    ├── NALAN_SEKER_2309011153_NalanSeker.md
    ├── ELIFSU_BASIBUYUK_2509011065_elifsubasibuyuk.md
    ├── ABDULLAH_AZIZ_2609011046_catnoirabdullah1.md
    └── HATEM_MOHAMED_2309015061_hatemmohamed21.md

