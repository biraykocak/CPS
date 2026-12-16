"""Deterministic search and profile policy shared with the offline dashboard."""
from functools import lru_cache

TRIM = " \t\r\n\v\f"

def fold(value):
    return value.casefold()

def query_text(value):
    return fold(value.strip(TRIM))

@lru_cache(maxsize=1)
def fold_table():
    # Pin browser folding to the Python runtime's Unicode data, not browser locale.
    return {chr(i): chr(i).casefold() for i in range(0x110000)
            if chr(i).casefold() != chr(i)}

def match_row(row, query):
    return (query in fold(" > ".join(row["path"])) or
            any(query in fold(value) for value in row["reference_ids"]) or
            query in fold(row["observed_id"] or ""))

def row_key(row):
    return row["status"] != "picker_observed", row["path"]

def resolve_paths(profile, marketplace, fmt):
    paths = profile["paths"]
    overrides = profile.get("scoped_path_overrides", {}).get(marketplace + "|" + fmt, {})
    unknown = overrides.keys() - paths.keys()
    if unknown:
        raise ValueError("Override source absent: " + ", ".join(sorted(unknown)))
    result = {}
    # Simultaneous mapping: each original path maps exactly once.
    # Identity mappings are harmless; many-to-one mappings are rejected.
    for old, score in paths.items():
        new = overrides.get(old, old)
        if new in result:
            raise ValueError("Override target collision: " + new)
        result[new] = score
    return result

def missing_paths(rows, paths):
    available = {" > ".join(row["path"]) for row in rows}
    return sorted(paths.keys() - available)
