"""Unit tests that run without a MySQL server (the database layer is mocked).

Run from the project folder:  python -m unittest discover -v
"""

import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import app
from library import Library, LibraryError


def make_library():
    return Library(MagicMock(), loan_days=14, fine_per_day=Decimal("0.50"))


class ValidationTests(unittest.TestCase):
    def test_required_rejects_blank_and_non_text(self):
        for bad in ("", "   ", None, 5):
            with self.assertRaises(LibraryError):
                Library._required("ok", bad)
        Library._required("a", "b")

    def test_copies_rules(self):
        Library._copies(0)
        Library._copies(3)
        for bad in (-1, "2", 1.5, True):
            with self.assertRaises(LibraryError):
                Library._copies(bad)

    def test_email_is_normalized_and_validated(self):
        self.assertEqual(Library._email("  Ann@Example.COM "), "ann@example.com")
        for bad in ("", "no-at-sign", "a@b", "@x.com", "a b@x.com"):
            with self.assertRaises(LibraryError):
                Library._email(bad)


class FineTests(unittest.TestCase):
    due = datetime(2026, 1, 15, 12, 0)

    def test_on_time_or_early_is_free(self):
        self.assertEqual(Library.calculate_fine(self.due, self.due, Decimal("0.50")), Decimal("0.00"))
        self.assertEqual(Library.calculate_fine(self.due, self.due - timedelta(days=3), Decimal("0.50")), Decimal("0.00"))

    def test_less_than_a_full_day_late_is_free(self):
        self.assertEqual(Library.calculate_fine(self.due, self.due + timedelta(hours=23), Decimal("0.50")), Decimal("0.00"))

    def test_full_days_late(self):
        self.assertEqual(Library.calculate_fine(self.due, self.due + timedelta(days=4, hours=2), Decimal("0.50")), Decimal("2.00"))

    def test_missing_due_date_is_free(self):
        self.assertEqual(Library.calculate_fine(None, self.due, Decimal("0.50")), Decimal("0.00"))


class OperationTests(unittest.TestCase):
    def test_add_book_returns_new_id_and_trims_input(self):
        lib = make_library()
        with patch.object(lib, "_run", return_value=42) as run:
            self.assertEqual(lib.add_book(" Dune ", " Herbert ", " Sci-Fi ", "  ", 3), 42)
        params = run.call_args.args[1]
        self.assertEqual(params, ("Dune", "Herbert", "Sci-Fi", None, 3, 3))

    def test_add_book_validates_before_touching_database(self):
        lib = make_library()
        with patch.object(lib, "_run") as run:
            with self.assertRaises(LibraryError):
                lib.add_book("", "a", "b", "", 1)
            with self.assertRaises(LibraryError):
                lib.add_book("t", "a", "b", "", -2)
        run.assert_not_called()

    def test_add_member_returns_id_and_lowercases_email(self):
        lib = make_library()
        with patch.object(lib, "_run", return_value=7) as run:
            self.assertEqual(lib.add_member("Ann", "ANN@Example.com", ""), 7)
        self.assertEqual(run.call_args.args[1], ("Ann", "ann@example.com", None))

    def test_search_rejects_unknown_field(self):
        with self.assertRaises(LibraryError):
            make_library().search_books("isbn; DROP TABLE books", "x")

    def test_update_member_requires_existing_member(self):
        lib = make_library()
        with patch.object(lib, "get_member", return_value=None):
            with self.assertRaises(LibraryError):
                lib.update_member(1, name="A", email="a@b.co", phone="")

    def test_return_book_reports_fine(self):
        lib = make_library()
        cursor = lib.connection.cursor.return_value
        now = datetime(2026, 2, 1, 9, 0)
        cursor.fetchone.return_value = (5, "issued", now - timedelta(days=6), now)
        self.assertEqual(lib.return_book(99), Decimal("3.00"))
        lib.connection.commit.assert_called_once()

    def test_return_book_twice_is_rejected(self):
        lib = make_library()
        cursor = lib.connection.cursor.return_value
        now = datetime(2026, 2, 1, 9, 0)
        cursor.fetchone.return_value = (5, "returned", now, now)
        with self.assertRaises(LibraryError):
            lib.return_book(99)
        lib.connection.rollback.assert_called_once()

    def test_issue_book_fails_when_no_copies(self):
        lib = make_library()
        cursor = lib.connection.cursor.return_value
        cursor.fetchone.return_value = (1,)
        cursor.rowcount = 0
        with self.assertRaises(LibraryError):
            lib.issue_book(1, 1)
        lib.connection.rollback.assert_called_once()


class AppInputTests(unittest.TestCase):
    def test_ask_int_accepts_numbers(self):
        with patch("builtins.input", return_value=" 12 "):
            self.assertEqual(app.ask_int("Book ID"), 12)

    def test_ask_int_gives_friendly_error(self):
        with patch("builtins.input", return_value="abc"):
            with self.assertRaisesRegex(LibraryError, "must be a whole number"):
                app.ask_int("Book ID")

    def test_ask_int_keeps_current_on_blank(self):
        with patch("builtins.input", return_value=""):
            self.assertEqual(app.ask_int("Total copies", current=4), 4)

    def test_ask_required_blank_fails(self):
        with patch("builtins.input", return_value=""):
            with self.assertRaises(LibraryError):
                app.ask("Title", required=True)


if __name__ == "__main__":
    unittest.main()
