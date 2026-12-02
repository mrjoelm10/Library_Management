"""Command-line Library Management System backed by MySQL."""

from library import Library, LibraryError


def ask(prompt: str, *, required: bool = False, current: str | None = None) -> str:
    suffix = f" [{current}]" if current is not None else ""
    value = input(f"{prompt}{suffix}: ").strip()
    if not value and current is not None:
        return current
    if required and not value:
        raise LibraryError(f"{prompt} is required.")
    return value


def ask_int(prompt: str, *, current: int | None = None) -> int:
    """Ask for a whole number, with a friendly error if it is not one."""
    value = ask(prompt, required=True, current=None if current is None else str(current))
    try:
        return int(value)
    except ValueError:
        raise LibraryError(f"{prompt} must be a whole number.") from None


def show_rows(title: str, rows: list[dict]) -> None:
    print(f"\n{title} ({len(rows)})")
    if not rows:
        print("No records found.")
        return
    for row in rows:
        print(" | ".join(f"{key}: {value}" for key, value in row.items()))


def add_book(lib: Library) -> None:
    book_id = lib.add_book(ask("Title", required=True), ask("Author", required=True),
                           ask("Category", required=True), ask("ISBN (optional)"),
                           ask_int("Total copies"))
    print(f"Book added (Book ID {book_id}).")


def update_book(lib: Library) -> None:
    book_id = ask_int("Book ID")
    book = lib.get_book(book_id)
    if not book:
        raise LibraryError("Book not found.")
    changes = {key: ask(label, current=book[key] or "") for key, label in
               (("title", "Title"), ("author", "Author"), ("category", "Category"), ("isbn", "ISBN"))}
    copies = ask_int("Total copies", current=book["total_copies"])
    lib.update_book(book_id, **changes, total_copies=copies)
    print("Book updated.")


def delete_book(lib: Library) -> None:
    lib.delete_book(ask_int("Book ID"))
    print("Book deleted.")


def add_member(lib: Library) -> None:
    member_id = lib.add_member(ask("Full name", required=True), ask("Email", required=True),
                               ask("Phone (optional)"))
    print(f"Member registered (Member ID {member_id}).")


def update_member(lib: Library) -> None:
    member_id = ask_int("Member ID")
    member = lib.get_member(member_id)
    if not member:
        raise LibraryError("Member not found.")
    lib.update_member(member_id, name=ask("Full name", current=member["name"]),
                      email=ask("Email", current=member["email"]),
                      phone=ask("Phone", current=member["phone"] or ""))
    print("Member updated.")


def delete_member(lib: Library) -> None:
    lib.delete_member(ask_int("Member ID"))
    print("Member deleted.")


def issue_book(lib: Library) -> None:
    loan_id, due_at = lib.issue_book(ask_int("Book ID"), ask_int("Member ID"))
    print(f"Book issued (Loan ID {loan_id}). Due back: {due_at:%Y-%m-%d}.")


def return_book(lib: Library) -> None:
    fine = lib.return_book(ask_int("Loan ID"))
    print("Book returned.")
    if fine > 0:
        print(f"Late return fine owed: {fine}")


def search_books(lib: Library) -> None:
    field = ask("Search by title, author, or category", required=True).lower()
    if field not in {"title", "author", "category"}:
        raise LibraryError("Choose title, author, or category.")
    show_rows("Search results", lib.search_books(field, ask("Search text", required=True)))


def member_history(lib: Library) -> None:
    show_rows("Member loan history", lib.member_history(ask_int("Member ID")))


def all_reports(lib: Library) -> None:
    show_rows("Books", lib.list_books())
    show_rows("Members", lib.list_members())
    show_rows("Currently issued books", lib.list_issued())
    show_rows("Overdue books", lib.list_overdue())


def menu() -> None:
    print("""
=== LIBRARY MANAGEMENT SYSTEM ===
1. Add book                 2. View books
3. Update book              4. Delete book
5. Register member          6. View members
7. Update member            8. Delete member
9. Issue book              10. Return book
11. Search books           12. View currently issued books
13. View all reports       14. View overdue books
15. Member loan history     0. Exit
""")


def main() -> None:
    print("Connect to the configured MySQL database (see README.md).")
    try:
        with Library.from_environment() as lib:
            print("Connected to MySQL. Preparing the library tables...", flush=True)
            lib.initialize()
            actions = {
                "1": add_book,
                "2": lambda lib: show_rows("Books", lib.list_books()),
                "3": update_book,
                "4": delete_book,
                "5": add_member,
                "6": lambda lib: show_rows("Members", lib.list_members()),
                "7": update_member,
                "8": delete_member,
                "9": issue_book,
                "10": return_book,
                "11": search_books,
                "12": lambda lib: show_rows("Currently issued books", lib.list_issued()),
                "13": all_reports,
                "14": lambda lib: show_rows("Overdue books", lib.list_overdue()),
                "15": member_history,
            }
            while True:
                menu()
                choice = input("Select an option: ").strip()
                if choice == "0":
                    print("Goodbye!")
                    break
                try:
                    action = actions.get(choice)
                    if action is None:
                        print("Choose a number from 0 to 15.")
                    else:
                        action(lib)
                except LibraryError as exc:
                    print(f"Could not complete that action: {exc}")
    except LibraryError as exc:
        print(f"Database setup/connection error: {exc}")
    except Exception as exc:
        print(f"The application stopped during startup ({type(exc).__name__}): {exc}")


if __name__ == "__main__":
    main()
