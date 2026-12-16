"""Build and search the CPS category reference; standard library only."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from validation import FORMATS, validate_observed
from policy import fold, query_text

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "categories.json"
DEFAULT_DB = ROOT / "categories.sqlite3"
APPLICATION_ID = 0x4350534B  # CPSK
SCHEMA = """CREATE TABLE IF NOT EXISTS categories (
    id TEXT PRIMARY KEY, marketplace TEXT NOT NULL, format TEXT NOT NULL,
    path TEXT NOT NULL, node_id TEXT, status TEXT NOT NULL,
    observed_on TEXT NOT NULL, source_id TEXT NOT NULL, note TEXT NOT NULL,
    UNIQUE(marketplace, format, path))"""
COLUMNS = ("id", "marketplace", "format", "path", "node_id", "status",
           "observed_on", "source_id", "note")

def load():
    return validate_observed(json.loads(SOURCE.read_text(encoding="utf-8")))

def checked_path(db, *, write=False):
    target = Path(db).expanduser()
    if target.is_symlink():
        raise ValueError("Refusing a symbolic-link database target")
    target = target.resolve()
    if target.suffix.lower() not in {".sqlite3", ".sqlite", ".db"}:
        raise ValueError("Database output must use .sqlite3, .sqlite or .db")
    if not target.parent.is_dir():
        raise ValueError("Database parent directory does not exist")
    if target.exists():
        if not target.is_file():
            raise ValueError("Database target is not a regular file")
        if write and target.stat().st_nlink > 1:
            raise ValueError("Refusing a hard-linked database target")
    return target

def check_database(conn):
    """Accept only a CPS database or an exact legacy CPS schema."""
    app_id = conn.execute("PRAGMA application_id").fetchone()[0]
    if app_id not in (0, APPLICATION_ID):
        raise ValueError("Refusing a database owned by another application")
    objects = conn.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE substr(name, 1, 7) <> 'sqlite_'"
    ).fetchall()
    if len(objects) != 1 or objects[0][:2] != ("table", "categories"):
        raise ValueError("Refusing unrelated or unexpected database schema")
    # Compare with the known schema itself, including constraints.
    expected = " ".join(SCHEMA.replace("IF NOT EXISTS ", "").split()).casefold()
    actual = " ".join((objects[0][2] or "").split()).casefold()
    if actual != expected:
        raise ValueError("Refusing unexpected categories table definition")
    if tuple(row[1] for row in conn.execute("PRAGMA table_info(categories)")) != COLUMNS:
        raise ValueError("Unexpected categories columns")

def build(data, db=DEFAULT_DB):
    validate_observed(data)
    target = checked_path(db, write=True)
    # Reserve a new file exclusively; never initialize an unrelated existing file.
    created = False
    try:
        with target.open("xb"):
            pass
        created = True
    except FileExistsError:
        pass
    try:
        with closing(sqlite3.connect(target.as_uri() + "?mode=rw", uri=True)) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                if created:
                    conn.execute(SCHEMA)
                else:
                    check_database(conn)
                conn.execute(f"PRAGMA application_id={APPLICATION_ID}")
                conn.execute("DELETE FROM categories")
                conn.executemany("INSERT INTO categories VALUES (?,?,?,?,?,?,?,?,?)", [
                    (r["id"], r["marketplace"], r["format"], " > ".join(r["path"]),
                     r["node_id"], r["status"], r["observed_on"], r["source_id"], r["note"])
                    for r in data["categories"]])
    except Exception:
        if created:
            target.unlink(missing_ok=True)
        raise
    print(f"Built {len(data['categories'])} observed rows: {target}")

def search(db, query, marketplace="Amazon.com", fmt="kindle"):
    target = checked_path(db)
    if not target.is_file():
        raise ValueError("Build the database first")
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as conn:
        check_database(conn)
        rows = conn.execute(
            "SELECT path, observed_on, node_id FROM categories "
            "WHERE marketplace=? AND format=?", (marketplace, fmt)).fetchall()
        q = query_text(query)
        return sorted((row for row in rows if q in fold(row[0]) or q in fold(row[2] or "")),
                      key=lambda row: row[0].split(" > "))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    sub.add_parser("queue")
    b = sub.add_parser("build")
    b.add_argument("--db", type=Path, default=DEFAULT_DB)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--db", type=Path, default=DEFAULT_DB)
    s.add_argument("--marketplace", default="Amazon.com")
    s.add_argument("--format", choices=sorted(FORMATS), default="kindle")
    args = parser.parse_args()
    try:
        data = load()
        if args.cmd == "validate":
            print(f"PASS: {len(data['categories'])} observed; {len(data['verification_queue'])} queued")
        elif args.cmd == "queue":
            print(json.dumps(data["verification_queue"], ensure_ascii=False, indent=2))
        elif args.cmd == "build":
            build(data, args.db)
        else:
            rows = search(args.db, args.query, args.marketplace, args.format)
            for path, observed, node_id in rows:
                print(f"{path} | observed {observed} | node {node_id or 'unknown'}")
            print(f"{len(rows)} observed matches; verify live in KDP before selection")
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))

if __name__ == "__main__":
    main()
