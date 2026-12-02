"""Database operations for the Library Management System."""

import os
from decimal import Decimal, InvalidOperation
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv
from mysql.connector import Error


class LibraryError(Exception):
    """A user-friendly application or database error."""


class Library:
    def __init__(self, connection, loan_days=14, fine_per_day=Decimal("0.50")):
        self.connection = connection
        self.loan_days = loan_days
        self.fine_per_day = Decimal(fine_per_day)

    @classmethod
    def from_environment(cls):
        # Resolve settings relative to this file so launching from another
        # working directory does not silently skip the project's .env file.
        load_dotenv(Path(__file__).with_name(".env"))
        required = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
        missing = [key for key in required if not os.getenv(key)]
        if missing:
            raise LibraryError("Set these values in .env: " + ", ".join(missing))
        try:
            loan_days = int(os.getenv("LOAN_DAYS", "14"))
            fine_per_day = Decimal(os.getenv("FINE_PER_DAY", "0.50"))
            if loan_days < 1 or fine_per_day < 0:
                raise ValueError
        except (ValueError, InvalidOperation) as exc:
            raise LibraryError(
                "LOAN_DAYS must be a whole number of 1 or more and FINE_PER_DAY a number of 0 or more."
            ) from exc
        try:
            conn = mysql.connector.connect(
                host=os.getenv("DB_HOST"), port=int(os.getenv("DB_PORT", "3306")),
                user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"),
                database=os.getenv("DB_NAME"), charset="utf8mb4", autocommit=False,
                # Use the pure-Python implementation for predictable behavior
                # across Windows Python installations.
                use_pure=True,
            )
            return cls(conn, loan_days, fine_per_day)
        except (Error, ValueError, OSError) as exc:
            raise LibraryError(f"Could not connect to MySQL: {exc}") from exc

    def close(self):
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _run(self, sql, params=(), *, fetch=None):
        """Run one statement. Returns rows for fetches, otherwise the new row ID."""
        cursor = self.connection.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)
            if fetch == "all":
                result = cursor.fetchall()
            elif fetch == "one":
                result = cursor.fetchone()
            else:
                result = cursor.lastrowid
            # Always end the transaction so later reads see other users' changes.
            self.connection.commit()
            return result
        except Error as exc:
            self.connection.rollback()
            if exc.errno == 1062:
                raise LibraryError("That ISBN or email is already in use.") from exc
            if exc.errno == 1451:
                raise LibraryError("This record has loan history and cannot be deleted.") from exc
            raise LibraryError(f"MySQL error: {exc}") from exc
        finally:
            cursor.close()

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _column_exists(cursor, table, column):
        cursor.execute(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema=DATABASE() AND table_name=%s AND column_name=%s",
            (table, column),
        )
        return cursor.fetchone()[0] > 0

    def initialize(self):
        """Create tables if needed and upgrade older databases.

        The selected database must already exist.
        """
        raw = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
        # Drop full-line comments so a stray ';' in one cannot split a statement.
        schema = "\n".join(line for line in raw.splitlines() if not line.strip().startswith("--"))
        cursor = self.connection.cursor()
        try:
            for statement in schema.split(";"):
                statement = statement.strip()
                if statement:
                    cursor.execute(statement)
            # Upgrade databases created before due dates and fines existed.
            if not self._column_exists(cursor, "loans", "due_at"):
                cursor.execute("ALTER TABLE loans ADD COLUMN due_at TIMESTAMP NULL AFTER issued_at")
            if not self._column_exists(cursor, "loans", "fine_amount"):
                cursor.execute("ALTER TABLE loans ADD COLUMN fine_amount DECIMAL(8,2) NOT NULL DEFAULT 0.00")
            cursor.execute(
                "UPDATE loans SET due_at=DATE_ADD(issued_at, INTERVAL %s DAY) WHERE due_at IS NULL",
                (self.loan_days,),
            )
            self.connection.commit()
        except Error as exc:
            self.connection.rollback()
            raise LibraryError(f"Could not initialize tables: {exc}") from exc
        finally:
            cursor.close()

    # ------------------------------------------------------------- validation
    @staticmethod
    def _required(*values):
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise LibraryError("Required text fields cannot be empty.")

    @staticmethod
    def _copies(value):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise LibraryError("Copy count must be a whole number, zero or greater.")

    @staticmethod
    def _email(value):
        value = value.strip().lower()
        local, _, domain = value.partition("@")
        if not local or "." not in domain or " " in value:
            raise LibraryError("Enter a valid email address.")
        return value

    @staticmethod
    def calculate_fine(due_at, returned_at, fine_per_day):
        """Fine for each full day a book is returned after its due date."""
        if due_at is None or returned_at <= due_at:
            return Decimal("0.00")
        days_late = (returned_at - due_at).days
        return (Decimal(days_late) * Decimal(fine_per_day)).quantize(Decimal("0.01"))

    # ------------------------------------------------------------------ books
    def add_book(self, title, author, category, isbn, total_copies):
        """Add a book and return its new book ID."""
        self._required(title, author, category)
        self._copies(total_copies)
        return self._run(
            "INSERT INTO books(title,author,category,isbn,total_copies,available_copies) VALUES(%s,%s,%s,%s,%s,%s)",
            (title.strip(), author.strip(), category.strip(), isbn.strip() or None, total_copies, total_copies),
        )

    def get_book(self, book_id):
        return self._run("SELECT * FROM books WHERE book_id=%s", (book_id,), fetch="one")

    def list_books(self):
        return self._run("SELECT * FROM books ORDER BY title, book_id", fetch="all")

    def search_books(self, field, text):
        if field not in {"title", "author", "category"}:
            raise LibraryError("Invalid search field.")
        return self._run(f"SELECT * FROM books WHERE {field} LIKE %s ORDER BY title", (f"%{text}%",), fetch="all")

    def update_book(self, book_id, *, title, author, category, isbn, total_copies):
        self._required(title, author, category)
        self._copies(total_copies)
        cursor = self.connection.cursor()
        try:
            cursor.execute("SELECT available_copies FROM books WHERE book_id=%s FOR UPDATE", (book_id,))
            if not cursor.fetchone():
                raise LibraryError("Book not found.")
            cursor.execute("SELECT COUNT(*) FROM loans WHERE book_id=%s AND status='issued'", (book_id,))
            active_loans = cursor.fetchone()[0]
            if total_copies < active_loans:
                raise LibraryError("Total copies cannot be lower than the number currently on loan.")
            cursor.execute(
                "UPDATE books SET title=%s,author=%s,category=%s,isbn=%s,total_copies=%s,available_copies=%s WHERE book_id=%s",
                (title.strip(), author.strip(), category.strip(), isbn.strip() or None,
                 total_copies, total_copies - active_loans, book_id),
            )
            self.connection.commit()
        except (Error, LibraryError) as exc:
            self.connection.rollback()
            if isinstance(exc, LibraryError):
                raise
            if exc.errno == 1062:
                raise LibraryError("That ISBN is already in use.") from exc
            raise LibraryError(f"Could not update book: {exc}") from exc
        finally:
            cursor.close()

    def delete_book(self, book_id):
        self._run("DELETE FROM books WHERE book_id=%s", (book_id,))

    # ---------------------------------------------------------------- members
    def add_member(self, name, email, phone):
        """Register a member and return the new member ID."""
        self._required(name, email)
        return self._run(
            "INSERT INTO members(name,email,phone) VALUES(%s,%s,%s)",
            (name.strip(), self._email(email), phone.strip() or None),
        )

    def get_member(self, member_id):
        return self._run("SELECT * FROM members WHERE member_id=%s", (member_id,), fetch="one")

    def list_members(self):
        return self._run("SELECT * FROM members ORDER BY name, member_id", fetch="all")

    def update_member(self, member_id, *, name, email, phone):
        self._required(name, email)
        if not self.get_member(member_id):
            raise LibraryError("Member not found.")
        self._run(
            "UPDATE members SET name=%s,email=%s,phone=%s WHERE member_id=%s",
            (name.strip(), self._email(email), phone.strip() or None, member_id),
        )

    def delete_member(self, member_id):
        self._run("DELETE FROM members WHERE member_id=%s", (member_id,))

    # ------------------------------------------------------------------ loans
    def issue_book(self, book_id, member_id):
        """Issue a book and return (loan_id, due_at)."""
        cursor = self.connection.cursor()
        try:
            cursor.execute("SELECT book_id FROM books WHERE book_id=%s FOR UPDATE", (book_id,))
            if not cursor.fetchone():
                raise LibraryError("Book not found.")
            cursor.execute("SELECT member_id FROM members WHERE member_id=%s", (member_id,))
            if not cursor.fetchone():
                raise LibraryError("Member not found.")
            cursor.execute(
                "UPDATE books SET available_copies=available_copies-1 WHERE book_id=%s AND available_copies>0",
                (book_id,),
            )
            if cursor.rowcount != 1:
                raise LibraryError("No copies of this book are currently available.")
            cursor.execute(
                "INSERT INTO loans(book_id,member_id,due_at) VALUES(%s,%s,DATE_ADD(CURRENT_TIMESTAMP, INTERVAL %s DAY))",
                (book_id, member_id, self.loan_days),
            )
            loan_id = cursor.lastrowid
            cursor.execute("SELECT due_at FROM loans WHERE loan_id=%s", (loan_id,))
            due_at = cursor.fetchone()[0]
            self.connection.commit()
            return loan_id, due_at
        except (Error, LibraryError) as exc:
            self.connection.rollback()
            if isinstance(exc, LibraryError):
                raise
            raise LibraryError(f"Could not issue book: {exc}") from exc
        finally:
            cursor.close()

    def return_book(self, loan_id):
        """Return a loan and give back the fine owed (Decimal, 0.00 if on time)."""
        cursor = self.connection.cursor()
        try:
            cursor.execute(
                "SELECT book_id,status,due_at,CURRENT_TIMESTAMP FROM loans WHERE loan_id=%s FOR UPDATE",
                (loan_id,),
            )
            loan = cursor.fetchone()
            if not loan:
                raise LibraryError("Loan not found.")
            book_id, status, due_at, now = loan
            if status == "returned":
                raise LibraryError("This book has already been returned.")
            fine = self.calculate_fine(due_at, now, self.fine_per_day)
            cursor.execute(
                "UPDATE loans SET status='returned',returned_at=%s,fine_amount=%s WHERE loan_id=%s",
                (now, fine, loan_id),
            )
            cursor.execute("UPDATE books SET available_copies=available_copies+1 WHERE book_id=%s", (book_id,))
            self.connection.commit()
            return fine
        except (Error, LibraryError) as exc:
            self.connection.rollback()
            if isinstance(exc, LibraryError):
                raise
            raise LibraryError(f"Could not return book: {exc}") from exc
        finally:
            cursor.close()

    def list_issued(self):
        return self._run(
            "SELECT l.loan_id,b.book_id,b.title,m.member_id,m.name AS member_name,l.issued_at,l.due_at,"
            "IF(l.due_at < CURRENT_TIMESTAMP,'Yes','No') AS overdue "
            "FROM loans l JOIN books b ON b.book_id=l.book_id JOIN members m ON m.member_id=l.member_id "
            "WHERE l.status='issued' ORDER BY l.issued_at",
            fetch="all",
        )

    def list_overdue(self):
        rows = self._run(
            "SELECT l.loan_id,b.title,m.member_id,m.name AS member_name,m.email,l.due_at,"
            "TIMESTAMPDIFF(DAY,l.due_at,CURRENT_TIMESTAMP) AS days_overdue "
            "FROM loans l JOIN books b ON b.book_id=l.book_id JOIN members m ON m.member_id=l.member_id "
            "WHERE l.status='issued' AND l.due_at < CURRENT_TIMESTAMP ORDER BY l.due_at",
            fetch="all",
        )
        for row in rows:
            row["accrued_fine"] = (Decimal(row["days_overdue"]) * self.fine_per_day).quantize(Decimal("0.01"))
        return rows

    def member_history(self, member_id):
        if not self.get_member(member_id):
            raise LibraryError("Member not found.")
        return self._run(
            "SELECT l.loan_id,b.title,l.issued_at,l.due_at,l.returned_at,l.status,l.fine_amount "
            "FROM loans l JOIN books b ON b.book_id=l.book_id WHERE l.member_id=%s ORDER BY l.issued_at DESC",
            (member_id,),
            fetch="all",
        )
