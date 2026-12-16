"""Strict validation of observed category data and editorial metadata.

Historical references and pending title-details evidence must not certify picker rows.
"""
from datetime import date
from policy import resolve_paths

FORMATS = frozenset(("kindle", "paperback", "hardcover"))
PICKER_SOURCE = "user_supplied_picker_screenshot"
TITLE_SOURCE = "user_supplied_title_details_screenshot"

def require(condition, message):
    if not condition:
        raise ValueError(message)

def obj(value, label):
    require(isinstance(value, dict), f"{label}: expected object")
    return value

def items(value, label):
    require(isinstance(value, list), f"{label}: expected list")
    return value

def string(value, label):
    require(isinstance(value, str) and bool(value.strip()) and value == value.strip(),
            f"{label}: expected nonempty trimmed string")
    return value

def day(value, label):
    string(value, label)
    try:
        require(date.fromisoformat(value).isoformat() == value, f"{label}: expected YYYY-MM-DD")
    except ValueError as exc:
        raise ValueError(f"{label}: invalid ISO date") from exc

def path(value, label, minimum=2):
    items(value, label)
    require(len(value) >= minimum, f"{label}: incomplete path")
    for part in value:
        string(part, label)
        require("…" not in part and "..." not in part and " > " not in part,
                f"{label}: truncated or ambiguous path")
    return tuple(value)

def scope(row, label):
    market = string(row.get("marketplace"), label + ".marketplace")
    parts = market.split(".")
    require(len(parts) >= 2 and parts[0] == "Amazon" and
            all(part.isascii() and part.isalpha() for part in parts[1:]),
            f"{label}: invalid marketplace")
    fmt = string(row.get("format"), label + ".format")
    require(fmt in FORMATS, f"{label}: unsupported format")
    return market, fmt

def source_lookup(data):
    sources = {}
    for row in items(data.get("sources"), "sources"):
        obj(row, "source")
        sid = string(row.get("id"), "source.id")
        require(sid not in sources, "Duplicate source ID: " + sid)
        kind = string(row.get("type"), sid + ".type")
        day(row.get("date"), sid + ".date")
        require(row.get("verification_status", "recorded") in ("recorded", "pending_original_review"),
                sid + ": invalid verification status")
        if row.get("verification_status") == "pending_original_review":
            require(kind == TITLE_SOURCE, sid + ": pending evidence must be title-details only")
        sources[sid] = row
    return sources

def picker_source(sources, sid, label):
    require(isinstance(sid, str) and sid in sources, label + ": unknown source")
    source = sources[sid]
    require(source["type"] == PICKER_SOURCE and source.get("verification_status", "recorded") == "recorded",
            label + ": requires recorded picker evidence")

def validate_observed(data):
    obj(data, "dataset")
    require(type(data.get("schema_version")) is int and data["schema_version"] == 1,
            "Unsupported observed schema")
    string(data.get("dataset_version"), "dataset_version")
    day(data.get("as_of"), "as_of")
    string(data.get("scope"), "scope")
    sources = source_lookup(data)
    ids, scoped = set(), {}
    for row in items(data.get("categories"), "categories"):
        obj(row, "category")
        ident = string(row.get("id"), "category.id")
        key = (*scope(row, ident), path(row.get("path"), ident))
        require(ident not in ids and key not in scoped, "Duplicate category ID or scoped path")
        require(row.get("status") == "picker_observed", ident + ": invalid status")
        picker_source(sources, row.get("source_id"), ident)
        day(row.get("observed_on"), ident + ".observed_on")
        require("node_id" in row, ident + ": missing node_id")
        if row["node_id"] is not None:
            string(row["node_id"], ident + ".node_id")
        require(isinstance(row.get("note"), str), ident + ": note must be string")
        ids.add(ident)
        scoped[key] = row
    queued = set()
    for row in items(data.get("verification_queue"), "verification_queue"):
        obj(row, "queue row")
        sc = scope(row, "queue")
        term = string(row.get("search_term"), "queue.search_term")
        book = row.get("book")
        if book is not None:
            string(book, "queue.book")
        status = row.get("status")
        require(status in ("unverified_candidate", "truncated_picker_label"), "Invalid queue status")
        require("source_id" in row, "Missing queue source_id")
        if status == "truncated_picker_label":
            require("…" in term or "..." in term, "Truncated queue label lacks ellipsis")
            picker_source(sources, row["source_id"], "queue")
        elif row["source_id"] is not None:
            require(isinstance(row["source_id"], str) and row["source_id"] in sources, "Unknown queue source")
        key = (book, *sc, term)
        require(key not in queued, "Duplicate queue item")
        queued.add(key)
    resolved = set()
    for row in items(data.get("resolved_queue"), "resolved_queue"):
        obj(row, "resolved row")
        sc = scope(row, "resolved")
        book = string(row.get("book"), "resolved.book")
        term = string(row.get("search_term"), "resolved.search_term")
        key = (book, *sc, term)
        require(key not in resolved and key not in queued, "Duplicate or still-open resolved item")
        require(row.get("status") == "resolved_picker_observation", "Invalid resolved status")
        picker_source(sources, row.get("source_id"), "resolved")
        placement = (*sc, path(row.get("path"), "resolved.path"))
        require(placement in scoped, "Resolved placement absent from observations")
        require(scoped[placement]["source_id"] == row["source_id"], "Resolved placement source mismatch")
        resolved.add(key)
    branch_keys = set()
    for row in items(data.get("branch_observations"), "branch_observations"):
        obj(row, "branch row")
        key = (*scope(row, "branch"), path(row.get("parent_path"), "branch.parent_path", 1))
        require(key not in branch_keys, "Duplicate branch observation")
        children = path(row.get("children"), "branch.children", 1)
        require(len(children) == len(set(children)), "Duplicate branch child")
        picker_source(sources, row.get("source_id"), "branch")
        day(row.get("observed_on"), "branch.observed_on")
        require(isinstance(row.get("note"), str), "Invalid branch note")
        branch_keys.add(key)
    return data

def validate_editorial(profiles, mappings, observed):
    validate_observed(observed)
    sources = source_lookup(observed)
    books = obj(obj(profiles, "profiles").get("books"), "books")
    require(bool(books), "No book profiles")
    for book, profile in books.items():
        string(book, "book ID")
        obj(profile, book)
        string(profile.get("title"), book + ".title")
        paths = obj(profile.get("paths"), book + ".paths")
        require(bool(paths), book + ": empty paths")
        for key, score in paths.items():
            path(string(key, book + ".path").split(" > "), book + ".path")
            require(type(score) is int and score > 0, book + ": invalid score")
        for sc, overrides in obj(profile.get("scoped_path_overrides", {}), "overrides").items():
            parts = string(sc, "override scope").split("|")
            require(len(parts) == 2, "Invalid override scope")
            scope(dict(zip(("marketplace", "format"), parts)), "override")
            for old, new in obj(overrides, "override map").items():
                require(old in paths, "Override source absent from profile")
                path(string(new, "override target").split(" > "), "override target")
            resolve_paths(profile, *parts)
    for row in observed["verification_queue"] + observed["resolved_queue"]:
        require(row.get("book") is None or row["book"] in books, "Unknown queue book")
    known = {(*scope(r, "category"), tuple(r["path"])) for r in observed["categories"]}
    seen, groups = set(), {}
    for row in items(obj(mappings, "mappings").get("records"), "mapping records"):
        obj(row, "mapping")
        book = string(row.get("book"), "mapping.book")
        require(book in books, "Unknown mapping book")
        sc = scope(row, "mapping")
        placement = path(row.get("path"), "mapping.path")
        require((*sc, placement) in known, "Mapping path has no scoped picker observation")
        status = row.get("status")
        require(status in ("picker_checked_not_saved", "current_title_category_observed"), "Invalid mapping status")
        day(row.get("observed_on"), "mapping.observed_on")
        string(row.get("evidence"), "mapping.evidence")
        sid = row.get("source_id")
        require(isinstance(sid, str) and sid in sources, "Unknown mapping source")
        if status == "picker_checked_not_saved":
            picker_source(sources, sid, "mapping")
            require(not row.get("selection_group"), "Checkbox history cannot certify a selection group")
        else:
            require(sources[sid]["type"] == TITLE_SOURCE, "Current title mapping requires title-details evidence")
            group = string(row.get("selection_group"), "mapping.selection_group")
            group_key = (book, *sc, sid, row["observed_on"])
            existing_key, placements = groups.setdefault(group, (group_key, set()))
            require(existing_key == group_key and placement not in placements, "Inconsistent selection group")
            placements.add(placement)
            require(len(placements) <= 3, "Selection group exceeds three categories")
        key = (book, *sc, placement, status, sid, row["observed_on"])
        require(key not in seen, "Duplicate mapping")
        seen.add(key)
    return mappings
