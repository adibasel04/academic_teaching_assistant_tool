"""Interactive admin tool: add, view, update and delete students and course documents.

Run:  python manage.py

This is for you (the instructor/admin), not the LLM. The assistant in app.py
can only search course documents; it has no access to the students table.
"""

import re
import sqlite3

import database as db

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_CONTENT_CHARS = 20000


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------

def ask(prompt, default=None, required=True):
    """Ask for one line. Press Enter to keep the default (when updating)."""
    suffix = f" [{default}]" if default else ""
    while True:
        value = input(f"{prompt}{suffix}: ").strip()
        if not value and default is not None:
            return default
        if value or not required:
            return value
        print("  This field is required.")


def ask_email(default=None):
    while True:
        email = ask("Email", default)
        if EMAIL_RE.match(email):
            return email
        print("  That doesn't look like a valid email.")


def ask_id(prompt):
    value = input(f"{prompt}: ").strip()
    if value.isdigit() and int(value) > 0:
        return int(value)
    print("  Please enter a positive number.")
    return None


def ask_multiline(prompt, default=None):
    """Read several lines; finish with a line containing only END."""
    print(f"{prompt} (type END on its own line to finish"
          + (", or just END to keep the current text" if default else "") + "):")
    lines = []
    while True:
        line = input()
        if line.strip() == "END":
            break
        lines.append(line)
    text = "\n".join(lines).strip()
    if not text and default:
        return default
    if len(text) > MAX_CONTENT_CHARS:
        print(f"  Too long ({len(text)} chars); max is {MAX_CONTENT_CHARS}. Truncating.")
        text = text[:MAX_CONTENT_CHARS]
    return text


def confirm(prompt):
    return input(f"{prompt} (y/n): ").strip().lower() == "y"


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------

def show_students():
    students = db.list_students()
    if not students:
        print("\nNo students yet.")
        return
    print(f"\n{'ID':<4} {'Name':<25} {'Email':<30} Course")
    print("-" * 80)
    for s in students:
        print(f"{s['id']:<4} {s['name']:<25} {s['email']:<30} {s['course']}")


def add_student():
    print("\nAdd a student")
    name = ask("Name")
    email = ask_email()
    course = ask("Course")
    new_id = db.add_student(name, email, course)
    if new_id:
        print(f"  Added student #{new_id}: {name}")
    else:
        print("  A student with that email already exists.")


def update_student():
    show_students()
    student_id = ask_id("\nStudent ID to update")
    if student_id is None:
        return
    s = db.get_student(student_id)
    if not s:
        print("  Student not found.")
        return
    print("Press Enter to keep the current value.")
    name = ask("Name", s["name"])
    email = ask_email(s["email"])
    course = ask("Course", s["course"])
    try:
        db.update_student(student_id, name, email, course)
        print("  Student updated.")
    except sqlite3.IntegrityError:
        print("  Another student already uses that email.")


def delete_student():
    show_students()
    student_id = ask_id("\nStudent ID to delete")
    if student_id is None:
        return
    s = db.get_student(student_id)
    if not s:
        print("  Student not found.")
        return
    if confirm(f"Delete {s['name']} ({s['email']})?"):
        db.delete_student(student_id)
        print("  Deleted.")


# ---------------------------------------------------------------------------
# Course documents
# ---------------------------------------------------------------------------

def show_sources():
    sources = db.list_sources()
    if not sources:
        print("\nNo course documents yet.")
        return
    print(f"\n{'ID':<4} {'Title':<45} {'Course':<28} Chars")
    print("-" * 85)
    for s in sources:
        print(f"{s['id']:<4} {s['title'][:44]:<45} {s['course'][:27]:<28} {s['chars']}")


def view_source():
    show_sources()
    source_id = ask_id("\nDocument ID to view")
    if source_id is None:
        return
    s = db.get_source(source_id)
    if not s:
        print("  Document not found.")
        return
    print(f"\n#{s['id']} {s['title']}  ({s['course']})\n{'-' * 60}\n{s['content']}")


def add_source():
    print("\nAdd a course document")
    title = ask("Title")
    course = ask("Course")
    content = ask_multiline("Content")
    if not content:
        print("  Content can't be empty. Nothing saved.")
        return
    if db.add_source(title, course, content):
        print(f"  Added: {title}")
    else:
        print("  A document with that title and course already exists. Use Update instead.")


def update_source():
    show_sources()
    source_id = ask_id("\nDocument ID to update")
    if source_id is None:
        return
    s = db.get_source(source_id)
    if not s:
        print("  Document not found.")
        return
    print("Press Enter to keep the current value.")
    title = ask("Title", s["title"])
    course = ask("Course", s["course"])
    content = ask_multiline("New content", s["content"])
    try:
        db.update_source(source_id, title, course, content)
        print("  Document updated.")
    except sqlite3.IntegrityError:
        print("  Another document already has that title and course.")


def delete_source():
    show_sources()
    source_id = ask_id("\nDocument ID to delete")
    if source_id is None:
        return
    s = db.get_source(source_id)
    if not s:
        print("  Document not found.")
        return
    if confirm(f"Delete '{s['title']}'?"):
        db.delete_source(source_id)
        print("  Deleted.")


# ---------------------------------------------------------------------------
# Menu
# ---------------------------------------------------------------------------

MENU = {
    "1": ("List students", show_students),
    "2": ("Add student", add_student),
    "3": ("Update student", update_student),
    "4": ("Delete student", delete_student),
    "5": ("List course documents", show_sources),
    "6": ("View a course document", view_source),
    "7": ("Add course document", add_source),
    "8": ("Update course document", update_source),
    "9": ("Delete course document", delete_source),
}


def main():
    db.initialize_database()
    while True:
        print("\n" + "=" * 40)
        print("DATABASE MANAGER")
        print("=" * 40)
        for key, (label, _) in MENU.items():
            print(f" {key}. {label}")
        print(" 0. Exit")

        choice = input("\nChoose: ").strip()
        if choice == "0":
            break
        if choice in MENU:
            try:
                MENU[choice][1]()
            except (KeyboardInterrupt, EOFError):
                print("\n  Cancelled.")
        else:
            print("  Invalid choice.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
