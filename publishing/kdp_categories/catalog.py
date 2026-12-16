"""CPS historical category reference and editorial ranking, standard library only."""
import argparse
import json
import subprocess
from pathlib import Path
from category_db import load as load_observed
from validation import validate_editorial, FORMATS
from policy import resolve_paths, missing_paths, match_row, query_text, row_key
import sys

ROOT = Path(__file__).resolve().parent
PIN = "fa58136bb7113d45aa29711f815d39abef240a36"

def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))

def upstream_import(directory, output):
    directory = Path(directory).resolve()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(directory), *args], text=True, encoding="utf-8").strip()
    if git("rev-parse", "--verify", PIN + "^{commit}") != PIN:
        raise ValueError("Pinned upstream commit is unavailable")
    files = git("ls-tree", "-r", "--name-only", PIN, "flat").splitlines()
    rows = {}
    for f in files:
        if not f.endswith(".json"):
            continue
        node = json.loads(git("show", PIN + ":" + f))
        path = node.get("path")
        if not path or not isinstance(path, list) or not all(isinstance(p, str) and p.strip() for p in path):
            continue
        for leaf in node.get("leafs", []):
            name, nid = leaf.get("name"), leaf.get("id")
            if not isinstance(name, str) or not name.strip() or nid is None:
                raise ValueError("Incomplete leaf in " + f)
            full = [*path, name]
            key = (tuple(full), str(nid))
            rows[key] = {"path": full, "node_id": str(nid), "source_file": f}
    result = read("historical_reference.json")
    result["source"]["scope"] = "All leaf placements extractable from pinned flat JSON files with explicit parent paths; not a completeness guarantee."
    result["categories"] = sorted(rows.values(), key=lambda r: (r["path"], r["node_id"]))
    validate_reference(result)
    Path(output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Imported {len(rows)} historical placements from {len(files)} tracked files; not live KDP verification")

def validate_reference(data):
    source = data["source"]
    if source["commit"] != PIN or source["status"] != "historical_reference":
        raise ValueError("Invalid reference provenance")
    if source["format"] != "unknown" or source["marketplace"] != "unknown":
        raise ValueError("Unverified scope must remain unknown")
    seen = set()
    for row in data["categories"]:
        path = row["path"]
        if not isinstance(path, list) or len(path) < 2 or any(not isinstance(p, str) or not p.strip() for p in path):
            raise ValueError("Invalid path")
        if not isinstance(row["node_id"], str) or not row["node_id"].strip():
            raise ValueError("Missing reference node ID")
        key = (tuple(path), row["node_id"])
        if key in seen:
            raise ValueError("Duplicate reference placement")
        seen.add(key)
    return len(seen)

def catalogue(reference, marketplace, fmt):
    validate_reference(reference)
    observed = [r for r in load_observed()["categories"] if r["marketplace"] == marketplace and r["format"] == fmt]
    grouped = {}
    for r in reference["categories"]:
        grouped.setdefault(tuple(r["path"]), set()).add(r["node_id"])
    result = {}
    for path, ids in grouped.items():
        result[path] = {"path": list(path), "status": "historical_reference_scope_unknown", "reference_ids": sorted(ids), "observed_id": None}
    for r in observed:
        path = tuple(r["path"])
        result[path] = {"path": list(path), "status": "picker_observed", "reference_ids": sorted(grouped.get(path, set())), "observed_id": r["node_id"]}
    return list(result.values())

def profile_paths(profile, marketplace, fmt):
    return resolve_paths(profile, marketplace, fmt)

def recommend(rows, paths):
    scored = []
    for r in rows:
        score = paths.get(" > ".join(r["path"]), 0)
        if score:
            scored.append((score, r))
    return sorted(scored, key=lambda item: (-item[0], *row_key(item[1])))

def show(row, score=None):
    prefix = f"{score} | " if score is not None else ""
    print(prefix + " > ".join(row["path"]) + " | " + row["status"] +
          " | observed ID: " + str(row["observed_id"] or "unknown") +
          " | historical IDs: " + (", ".join(row["reference_ids"]) or "none"))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    local = ROOT / "historical_local.json"
    p.add_argument("--reference", default=str(local if local.is_file() else ROOT / "historical_reference.json"))
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    i = sub.add_parser("import-upstream")
    i.add_argument("directory")
    i.add_argument("--output", default=str(ROOT / "historical_local.json"))
    for name in ("search", "recommend"):
        q = sub.add_parser(name)
        q.add_argument("query")
        q.add_argument("--marketplace", default="Amazon.com")
        q.add_argument("--format", choices=sorted(FORMATS), default="kindle")
    a = p.parse_args()
    if a.cmd == "import-upstream":
        upstream_import(a.directory, a.output)
        return
    ref = json.loads(Path(a.reference).read_text(encoding="utf-8"))
    count = validate_reference(ref)
    if a.cmd == "validate":
        observed = load_observed()
        validate_editorial(read("book_profiles.json"), read("book_mappings.json"), observed)
        print(f"PASS: {count} historical placements; {len(load_observed()['categories'])} picker observations")
        return
    rows = catalogue(ref, a.marketplace, a.format)
    if a.cmd == "search":
        matches = [r for r in rows if match_row(r, query_text(a.query))]
        for row in sorted(matches, key=row_key):
            show(row)
    else:
        profiles = read("book_profiles.json")["books"]
        if a.query not in profiles:
            p.error("Unknown book profile; add verified subject terms first")
        try:
            paths = profile_paths(profiles[a.query], a.marketplace, a.format)
        except ValueError as exc:
            p.error(str(exc))
        for missing in missing_paths(rows, paths):
            print("WARNING: profile path absent from this catalogue: " + missing, file=sys.stderr)
        matches = recommend(rows, paths)
        for score, row in matches:
            show(row, score)
    print("Verify availability in the live KDP picker before selection.")

if __name__ == "__main__":
    main()
