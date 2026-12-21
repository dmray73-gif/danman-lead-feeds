# DanMan lead feeds

Free daily feeds of Utah building activity for DanMan Leads. They run on GitHub Actions, cost nothing and use no AI.

- **Planning agendas, all of Utah**: the Utah Public Notice Website (utah.gov/pmn) carries every city, town and county planning commission, council and design-review agenda. Each day the feed reads new agendas and packets and keeps the subdivisions, site plans, multifamily and commercial items, with the companies named.
- **Permits**: Salt Lake City (Accela portal), city permit map layers (ArcGIS), and the monthly permit PDF reports cities post.

Output: `data/latest.json` (rolling 45 days) and `data/YYYY-MM-DD.json` (each day's new items). DanMan Leads' Lead Finder and Permit Watch routines read `data/latest.json` first, before spending any web searches.

Rules: public pages only, robots.txt respected, about one request per second per site, identifying user agent, no logins or CAPTCHAs.

Add a source: edit `sources.json`. Run now: Actions → lead-feeds → Run workflow (`daily`, or `discover` to find more public bodies).

## Dec 14 2026 changes
- `data/candidates.json`: a short list (up to 60) of real company names from the last 21 days, scored. Generic phrases,
  zone names, government bodies and engineers are filtered out. The weekly DanMan Leads run reads only this file.
- `data/health.json`: when each source last found something. A source quiet for 10 days (40 for monthly PDF reports)
  is listed under `stale`, and the weekly run puts it on Dan's HQ to-do list.
- Riverton's report page moved; Orem's monthly file is found by name; West Jordan no longer posts monthly reports (dropped).


## Dec 20 2026 changes (Dan: "do 1, 3 and the error reporting, plus fix A for Summit County")
- Provo's map server drops connections from GitHub's servers, so `arcgis:provo-current-projects` is replaced by `arcgis:utah-county`
  (Utah County's countywide permit points, its cities included). The layer, date field and field map are found from the service;
  the real names land in `state/arcgis_fields.json`.
- Salt Lake City's Accela search returned no rows; replaced by `socrata:salt-lake-city` (found in the opendata.utah.gov catalog;
  columns in `state/socrata_fields.json`).
- Summit County is read from its live Issued Building Permits page (`pdf:summit-county`, html). The list names no contractor, so
  new houses go to `builderLookups` in `data/candidates.json` for the weekly DanMan Leads run to look up the builder.
- A source that comes back empty because it was blocked, unreachable or answered with an error now reports `ok: false` with the
  reason (it used to say ok with 0 items).

## Dec 21 2026 changes (Dan: "permit repair")
- Riverton: its page lists January first and only two files were read, so nothing after February ever came in. Now the newest
  months are read, from the XLSX (it has the contractor column).
- Builders named on permit lists (Orem, Riverton) now reach `data/candidates.json`; before, only agenda names did. New homes,
  multifamily, commercial, tenant finish and additions only; owner-builders and trades are left out.
- Summit County: the county posts its list weeks late, so the 21-day window always came out empty. `builderLookups` now covers
  permits from the last 90 days, four new ones a week (`state/lookups_served.json`), one per subdivision and day.
- Still not working: Utah County/Provo (the county's permit map is published with no layers) and Salt Lake City (state open-data portal unreachable).
- Ogden added: monthly report with the general contractor and business phone on each new building (`format: ogden`). Owners, private
  people and emails are never saved.
