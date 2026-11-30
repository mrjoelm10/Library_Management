# Library Management System

A beginner-friendly command-line project using Python and MySQL. It supports book and member CRUD, issuing and returning books with due dates and late fines, title/author/category searches, overdue reports, and member loan history. Book copies are adjusted automatically, and loan changes use database transactions.

## Requirements

- Python 3.10 or newer
- MySQL Server 8.0 or newer, running locally or on a host you can access
- A MySQL database and user with permission to create and alter tables and read/write rows in that database

## 1. Create the database

Sign in to MySQL as an administrator and run:

```sql
CREATE DATABASE library_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'library_user'@'localhost' IDENTIFIED BY 'choose_a_password';
GRANT ALL PRIVILEGES ON library_db.* TO 'library_user'@'localhost';
```

If the MySQL server is on another machine, use the appropriate MySQL account host instead of `localhost` and set `DB_HOST` accordingly.

## 2. Install and configure

Open a terminal in this project folder:

```bash
python -m venv .venv
```

Activate it, then install dependencies:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set the connection values to match your MySQL setup. Keep `.env` private; it is excluded from version control.

Optional loan settings in `.env`:

| Setting | Default | Meaning |
|---|---|---|
| `LOAN_DAYS` | `14` | Days a book can be borrowed before it is due |
| `FINE_PER_DAY` | `0.50` | Fine for each full day a book is returned late |

## 3. Start the application

```bash
python app.py
```

On the first run, the application creates its tables in the selected database. Choose a menu number to manage books and members, issue or return books, search the catalog, or view reports. When issuing, use a Book ID and Member ID shown in the book and member lists. When returning, use the Loan ID shown when the book was issued or in the currently issued books report.

## 4. Run the tests

The tests mock the database, so no MySQL server is needed:

```bash
python -m unittest discover -v
```

## Project files

- `app.py` — interactive menu and input/output
- `library.py` — MySQL connection and application operations
- `schema.sql` — books, members, and loan table definitions
- `.env.example` — database and loan settings template
- `.gitignore` — keeps `.env`, `.venv`, and caches out of version control
- `tests/test_library.py` — unit tests for validation, fines, and loan logic

## Notes

- Each book record stores total and available copy counts.
- An issue is recorded only when a member and book exist and a copy is available. Each loan gets a due date.
- Returning a loan restores one available copy and records any late fine. A loan cannot be returned twice.
- Fines are charged per full day late; returning less than a day late costs nothing.
- Menu options 12 and 14 show which loans are overdue; option 15 shows a member's full loan history.
- Records with loan history are protected from deletion so reports remain accurate.
- Duplicate ISBNs and member email addresses are rejected. Emails are stored in lowercase. Leave ISBN blank when it is not known.
- Databases created with the earlier version are upgraded automatically on startup: due dates and fines are added, and existing open loans get a due date based on `LOAN_DAYS`.
- To remove the project data, back up first and drop the `library_db` database manually; table creation itself does not erase existing records.
