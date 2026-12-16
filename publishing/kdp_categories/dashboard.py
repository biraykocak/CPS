"""Generate an offline, read-only CPS KDP category browser."""
import argparse
import json
import os
import tempfile
import webbrowser
from pathlib import Path
import catalog
from policy import fold_table, missing_paths
from validation import FORMATS

ROOT = Path(__file__).resolve().parent
MARKER = "__CPS_DATA_PLACEHOLDER__"

def payload(reference):
    count = catalog.validate_reference(reference)
    observed = catalog.load_observed()
    profile_data = catalog.read("book_profiles.json")
    mapping_data = catalog.read("book_mappings.json")
    catalog.validate_editorial(profile_data, mapping_data, observed)
    profiles = profile_data["books"]
    markets = sorted({r["marketplace"] for r in observed["categories"]} | {"Amazon.com"})
    scopes = {}
    effective_profiles = {}
    profile_warnings = {}
    for market in markets:
        for fmt in sorted(FORMATS):
            scope = market + "|" + fmt
            rows = scopes[scope] = catalog.catalogue(reference, market, fmt)
            effective_profiles[scope] = {}
            profile_warnings[scope] = {}
            for book, profile in profiles.items():
                paths = catalog.profile_paths(profile, market, fmt)
                effective_profiles[scope][book] = paths
                profile_warnings[scope][book] = missing_paths(rows, paths)
    return {"historical_count": count, "observed_count": len(observed["categories"]),
            "source": reference["source"], "markets": markets, "profiles": profiles,
            "scopes": scopes, "mappings": mapping_data["records"],
            "effective_profiles": effective_profiles, "profile_warnings": profile_warnings,
            "fold_table": fold_table()}

def render(data, template):
    if template.count(MARKER) != 1:
        raise ValueError("Invalid dashboard template marker")
    encoded = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    encoded = encoded.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return template.replace(MARKER, encoded)

def write_dashboard(output, content, reference):
    """Reject unrelated files and replace a generated dashboard atomically."""
    target = Path(output).expanduser()
    if target.is_symlink():
        raise ValueError("Refusing symbolic-link HTML output")
    target = target.resolve()
    protected = {Path(reference).resolve(), *(p.resolve() for p in ROOT.iterdir()
                  if p.suffix.lower() in {".py", ".json", ".md"}),
                  (ROOT / "dashboard_template.html").resolve()}
    if target.suffix.lower() != ".html" or target in protected:
        raise ValueError("Output must be an HTML file, not a source or template")
    if not target.parent.is_dir():
        raise ValueError("Output parent directory does not exist")
    if target.exists():
        if not target.is_file() or target.stat().st_nlink > 1:
            raise ValueError("Output must be a regular, non-hard-linked file")
        try:
            with target.open(encoding="utf-8") as existing:
                prefix = existing.read(2048)
        except UnicodeError as exc:
            raise ValueError("Refusing to overwrite non-UTF-8 output") from exc
        if "<title>CPS | KDP Category Explorer</title>" not in prefix:
            raise ValueError("Refusing to overwrite an unrelated existing file")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                         dir=target.parent, suffix=".tmp",
                                         prefix=".cps-dashboard-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target

def main():
    p = argparse.ArgumentParser(description=__doc__)
    local = ROOT / "historical_local.json"
    p.add_argument("--reference", type=Path, default=local if local.is_file() else ROOT / "historical_reference.json")
    p.add_argument("--output", type=Path, default=ROOT / "dashboard_local.html")
    p.add_argument("--open", action="store_true", help="Open the generated local HTML file")
    args = p.parse_args()
    ref = json.loads(args.reference.read_text(encoding="utf-8"))
    data = payload(ref)
    try:
        output = write_dashboard(args.output, render(data, (ROOT / "dashboard_template.html").read_text(encoding="utf-8")), args.reference)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    print(f"Built dashboard: {output}")
    print(f"{data['historical_count']} historical placements; {data['observed_count']} picker observations. No live KDP connection.")
    if args.open:
        webbrowser.open(output.as_uri())

if __name__ == "__main__":
    main()
