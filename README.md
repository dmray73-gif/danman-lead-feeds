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
