"""Build and search the CPS category reference; standard library only."""
import argparse
import json
import sqlite3
from pathlib import Path
from datetime import date

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "categories.json"

def load():
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    sources = {s["id"] for s in data["sources"]}
    ids, keys = set(), set()
    for row in data["categories"]:
        key = (row["marketplace"], row["format"], tuple(row["path"]))
        if row["id"] in ids or key in keys:
            raise ValueError("Duplicate category ID or scoped path")
        if row["status"] != "picker_observed" or row["source_id"] not in sources:
            raise ValueError("Category must have picker evidence")
        if not row["path"] or any(not isinstance(p, str) or not p.strip() or "…" in p for p in row["path"]):
            raise ValueError("Incomplete category path")
        date.fromisoformat(row["observed_on"])
        ids.add(row["id"])
        keys.add(key)
    for row in data["verification_queue"]:
        if row["status"] not in ("unverified_candidate", "truncated_picker_label"):
            raise ValueError("Invalid queue status")
    return data

def build(data, db):
    with sqlite3.connect(db) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS categories (
            id TEXT PRIMARY KEY, marketplace TEXT NOT NULL, format TEXT NOT NULL,
            path TEXT NOT NULL, node_id TEXT, status TEXT NOT NULL,
            observed_on TEXT NOT NULL, source_id TEXT NOT NULL, note TEXT NOT NULL,
            UNIQUE(marketplace, format, path))""")
        conn.execute("DELETE FROM categories")
        conn.executemany("INSERT INTO categories VALUES (?,?,?,?,?,?,?,?,?)", [
            (r["id"], r["marketplace"], r["format"], " > ".join(r["path"]),
             r["node_id"], r["status"], r["observed_on"], r["source_id"], r["note"])
            for r in data["categories"]])
    print(f"Built {len(data['categories'])} observed rows: {db}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    sub.add_parser("queue")
    b = sub.add_parser("build")
    b.add_argument("--db", default="categories.sqlite3")
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--db", default="categories.sqlite3")
    s.add_argument("--marketplace", default="Amazon.com")
    s.add_argument("--format", choices=["kindle", "paperback", "hardcover"], default="kindle")
    args = parser.parse_args()
    data = load()
    if args.cmd == "validate":
        print(f"PASS: {len(data['categories'])} observed; {len(data['verification_queue'])} queued")
    elif args.cmd == "queue":
        print(json.dumps(data["verification_queue"], ensure_ascii=False, indent=2))
    elif args.cmd == "build":
        build(data, args.db)
    else:
        if not Path(args.db).is_file():
            parser.error("Build the database first")
        with sqlite3.connect(args.db) as conn:
            rows = conn.execute(
                "SELECT path, observed_on, node_id FROM categories "
                "WHERE marketplace=? AND format=? AND instr(lower(path), lower(?))>0 "
                "ORDER BY path", (args.marketplace, args.format, args.query)).fetchall()
        for path, observed, node_id in rows:
            print(f"{path} | observed {observed} | node {node_id or 'unknown'}")
        print(f"{len(rows)} observed matches; verify live in KDP before selection")

if __name__ == "__main__":
    main()
