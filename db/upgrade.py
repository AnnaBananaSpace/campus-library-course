"""Idempotent upgrade for a stopped application, after backing up its database."""
import os
import sys
from pathlib import Path
from sqlalchemy import create_engine, text

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent / "backend"))
from circulation import rows, resize, take, change


def migrate(conn, demo=False):
    for query in (root / "research.sql").read_text(encoding="utf8").split(";"):
        if query.strip():
            conn.execute(text(query))
    for query in (root / "services.sql").read_text(encoding="utf-8-sig").split(";"):
        if query.strip():
            conn.execute(text(query))
    if demo and not rows(conn, "SELECT id FROM projects LIMIT 1"):
        for query in (root / "research_demo.sql").read_text(encoding="utf-8-sig").split(";"):
            if query.strip():
                conn.execute(text(query))
    for query in (root / "circulation.sql").read_text(encoding="utf-8").split(";"):
        if query.strip():
            conn.execute(text(query))
    for book in rows(conn,"SELECT id,stock_total FROM books ORDER BY id FOR UPDATE"):
        key=book["id"]
        resize(conn,key,book["stock_total"])
        # Closed historical entries have no known physical barcode. Only map open loans.
        for loan in rows(conn,"""SELECT l.id,l.reader_id FROM loans l LEFT JOIN loan_items i ON i.loan_id=l.id
                 WHERE l.book_id=:book AND l.returned_on IS NULL AND i.loan_id IS NULL ORDER BY l.id""",book=key):
            copy=take(conn,key,loan["reader_id"])
            change(conn,"INSERT INTO loan_items(loan_id,copy_id) VALUES(:id,:copy)",id=loan["id"],copy=copy)


if __name__ == "__main__":
    with create_engine(os.environ["LIBRARY_DATABASE_URL"]).begin() as conn:
        migrate(conn, "--demo" in sys.argv)
    print("流通表和在借单册已核对")

