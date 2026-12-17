# Changelog

## 4.0.0-rc.1 · 2026-12-17

* Replaced V3 per-feed threads with asyncio scheduling and bounded workers.
* Added daily index refresh, FDA, trial revisions, CNBC and persistent custom lists.
* Added independent alert acknowledgements, retries and delivery metrics.
* Introduced bilingual history, local translation hook, Docker Compose and CI.
* Changed configuration to environment variables. Use a new data directory.
  Old config.json and V3 databases are deliberately never read automatically.
