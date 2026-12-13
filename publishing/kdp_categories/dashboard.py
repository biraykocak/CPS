"""Generate an offline, read-only CPS KDP category browser."""
import argparse
import json
import webbrowser
from pathlib import Path
import catalog

ROOT = Path(__file__).resolve().parent
MARKER = "__CPS_DATA_PLACEHOLDER__"

def payload(reference):
    count = catalog.validate_reference(reference)
    observed = catalog.load_observed()
    profiles = catalog.read("book_profiles.json")["books"]
    markets = sorted({r["marketplace"] for r in observed["categories"]} | {"Amazon.com"})
    scopes = {}
    for market in markets:
        for fmt in ("kindle", "paperback", "hardcover"):
            scopes[market + "|" + fmt] = catalog.catalogue(reference, market, fmt)
    return {"historical_count": count, "observed_count": len(observed["categories"]),
            "source": reference["source"], "markets": markets, "profiles": profiles,
            "scopes": scopes, "mappings": catalog.read("book_mappings.json")["records"]}

def render(data, template):
    if template.count(MARKER) != 1:
        raise ValueError("Invalid dashboard template marker")
    encoded = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    encoded = encoded.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return template.replace(MARKER, encoded)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    local = ROOT / "historical_local.json"
    p.add_argument("--reference", type=Path, default=local if local.is_file() else ROOT / "historical_reference.json")
    p.add_argument("--output", type=Path, default=ROOT / "dashboard_local.html")
    p.add_argument("--open", action="store_true", help="Open the generated local HTML file")
    args = p.parse_args()
    ref = json.loads(args.reference.read_text(encoding="utf-8"))
    data = payload(ref)
    if args.output.resolve() in {args.reference.resolve(), (ROOT / "dashboard_template.html").resolve()}:
        p.error("Output must not overwrite source or template")
    args.output.write_text(render(data, (ROOT / "dashboard_template.html").read_text(encoding="utf-8")), encoding="utf-8")
    print(f"Built dashboard: {args.output.resolve()}")
    print(f"{data['historical_count']} historical placements; {data['observed_count']} picker observations. No live KDP connection.")
    if args.open:
        webbrowser.open(args.output.resolve().as_uri())

if __name__ == "__main__":
    main()
