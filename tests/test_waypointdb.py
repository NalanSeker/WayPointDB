import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP = PROJECT_ROOT / "waypointdb.py"


class WayPointDBTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_waypoint.db"

    def tearDown(self):
        self.temp_dir.cleanup()

    def run_app(self, *args):
        return subprocess.run(
            [sys.executable, str(APP), "--db", str(self.db_path), *args],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
        )

    def seed_database(self):
        result = self.run_app("seed")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_seed_creates_sample_trips(self):
        self.seed_database()
        conn = sqlite3.connect(self.db_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(count, 2)

    def test_seed_is_idempotent(self):
        self.seed_database()
        self.seed_database()
        conn = sqlite3.connect(self.db_path)
        try:
            count = conn.execute("SELECT COUNT(*) FROM trips").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(count, 2)

    def test_negative_budget_is_rejected(self):
        self.seed_database()
        result = self.run_app("trip", "budget-set", "1", "-500")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("amount must be >= 0", result.stderr)

    def test_invalid_trip_date_is_rejected(self):
        self.seed_database()
        result = self.run_app(
            "trip", "add",
            "--title", "Invalid Date Trip",
            "--city", "Rome",
            "--start", "2027-15-40",
            "--end", "2027-12-20",
            "--budget", "500",
            "--currency", "EUR",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("YYYY-MM-DD", result.stderr)

    def test_confirming_booking_creates_expense(self):
        self.seed_database()
        result = self.run_app("booking", "confirm", "2")
        self.assertEqual(result.returncode, 0, result.stderr)
        conn = sqlite3.connect(self.db_path)
        try:
            status = conn.execute(
                "SELECT status FROM bookings WHERE booking_id = 2"
            ).fetchone()[0]
            expense_count = conn.execute(
                "SELECT COUNT(*) FROM expenses WHERE booking_id = 2"
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(status, "CONFIRMED")
        self.assertEqual(expense_count, 1)

    def test_invalid_confirmation_date_rolls_back(self):
        self.seed_database()
        result = self.run_app(
            "booking", "confirm", "2", "--on", "2027-15-40"
        )
        self.assertNotEqual(result.returncode, 0)
        conn = sqlite3.connect(self.db_path)
        try:
            status = conn.execute(
                "SELECT status FROM bookings WHERE booking_id = 2"
            ).fetchone()[0]
            expense_count = conn.execute(
                "SELECT COUNT(*) FROM expenses WHERE booking_id = 2"
            ).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(status, "PENDING")
        self.assertEqual(expense_count, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
