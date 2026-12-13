# CPS KDP Category Master Database

Version 0.1.0 — 2026-12-13 — **PARTIAL_SEED**, not an official or comprehensive KDP taxonomy.

Internal shared publishing reference for B001, B002 and later CPS titles. The canonical source is `categories.json`; `category_db.py` builds a local SQLite database and searches exact observed paths, with no network access or external packages.

## Coverage

- 23 fully readable placement labels observed in the B002 US Kindle category picker (Business & Money > Industries).
- Two truncated labels and five B002 research terms are held separately in a verification queue. They must not be treated as selectable categories.
- Node IDs are unknown, not fabricated. Paperback, hardcover and other marketplaces have no verified rows yet.
- Transportation was checked in the screenshot; this is not a claim that KDP saved or published that choice.

## Usage

From this directory:

```sh
python category_db.py validate
python category_db.py build --db categories.sqlite3
python category_db.py search transportation --db categories.sqlite3
python category_db.py search operations --db categories.sqlite3
python category_db.py queue
```

The search only returns observed paths, not unverified suggestions. Rebuild after updating JSON. SQLite output is disposable and is not committed.

## Update and acceptance rules

Record each placement's exact full path, marketplace, format, observation date and evidence source. Record a node ID only when visible in reliable evidence. Keep store browse paths distinct from KDP picker paths. Check each proposed placement in the live picker before release. Preserve earlier evidence when categories change; mark outdated observations rather than silently claiming current availability. Select at most three relevant categories per title and format, as stated in official KDP guidance.

Sources: [KDP official guidance](https://kdp.amazon.com/en_US/help/topic/G200652170); [Nichaly discovery tool](https://nichaly.com/en/tools/categories) (reference only). Nichaly describes a 7,462-category US picker capture; no permission to redistribute its complete dataset has been verified, and the complete tree is not included. Do not scrape authenticated endpoints, store credentials or copy restricted datasets. Import only authorized data or independently observed category facts with provenance.

No CPS engine integration, publishing authorization, or KDP account change is implied by this reference.

## v0.2.0 historical reference layer

See [V020.md](V020.md) for historical search, book recommendations and optional local import. Existing observed-only SQLite workflow remains unchanged.

## v0.2.1

See [V021.md](V021.md) for exact full-path recommendations and checkout-free import. This supersedes the v0.2.0 import commands.

## v0.3.0 offline dashboard

See [V030.md](V030.md). Run `python dashboard.py --open` after local tests. Generated HTML stays out of Git.

## v0.3.1 draft restore and provisional profiles

See [V031.md](V031.md). No live KDP connection or publication authority.

## Current US Kindle picker evidence

See [PICKER_UPDATE_20261213.md](PICKER_UPDATE_20261213.md); 43 observed placements, scoped path correction.
