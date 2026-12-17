# StockRadar

[![CI](https://github.com/qian-zane/StockRadar/actions/workflows/ci.yml/badge.svg)](https://github.com/qian-zane/StockRadar/actions/workflows/ci.yml)
[![MIT](https://img.shields.io/badge/license-MIT-55c9a1)](LICENSE)
[简体中文](README.zh-CN.md) · [Test report](TESTING.md) · [Releases](https://github.com/qian-zane/StockRadar/releases)

A self-hosted US equity news desk for people who want to go straight from a headline to its source. Browse filings, earnings, trial updates and financial news in one searchable timeline. Python 3.11+, SQLite and a browser are enough. No paid API, OpenAI calls, tracking or hosted account required.

![StockRadar dashboard captured in Chrome against a live Docker instance](https://github.com/qian-zane/StockRadar/releases/download/v4.0.0-rc.2/dashboard.png)

## Windows 10 / 11 x64

Download [StockRadar-Windows-x64.zip](https://github.com/qian-zane/StockRadar/releases/download/v4.0.0-rc.2/StockRadar-Windows-x64.zip), verify SHA256SUMS, extract it and double-click **StockRadar.exe**. Keep the terminal open. The executable is unsigned. To use the source instead, install Python 3.11+ and run **Start.cmd**. It creates a local virtual environment and installs tzdata if needed.

Stop the app before running **Configure.cmd** to pair a dedicated Telegram bot or add a SEC contact. Configuration starts the monitor on completion. The EXE stores data and .env in %LOCALAPPDATA%/StockRadar. The source version uses its project directory. Never share either folder with private data.

## Quick start

macOS or Linux with Python 3.11+ and a system time zone database

```sh
git clone https://github.com/qian-zane/StockRadar.git
cd StockRadar
sh start.command
```

Open [localhost](http://127.0.0.1:8765). On macOS the launcher opens the browser automatically. Stop with Ctrl+C. Starting from a ZIP works too.

Choose **Watchlist** to add symbols. Use an exact ticker, a headline fragment, score, direction, source or a time window to filter stored history. Press Enter to search. Rows link to the original source. Times on the right are local receipt times. The dashboard refreshes every five seconds when the filters are idle.

## News desk

All stored news appears by default, newest arrivals first. Select a live window for dated releases only. Filter by priority (65+, 80+, 90+) or sort by score. The ticker rotates every seven seconds. Pause or scroll down to hold your place. The local refresh interval is independent of provider polling. In Chinese mode, supported Chrome installations can translate headlines locally after a language download. Original titles remain visible. Browser translations do not change Telegram messages.

## What is monitored

| Adapter | Schedule after completion | Scope |
|---|---|---|
| Company IR | 90 s | NVDA, AMD, MU, plus EXTRA_FEEDS |
| SEC EDGAR | 30 s | Current Atom feed, up to 300 filings, matched via daily CIK map. Requires contact |
| FDA | 5 min | Agency press announcements, not every drug decision |
| ClinicalTrials.gov | 2 min per sponsor rotation | Latest 50 records per query across nine sponsor keywords. Sponsor matches may include collaborators |
| CNBC | 2 min | Broad market headlines |
| Google News | 5 s per symbol | One in three slots prioritizes custom symbols and MRNA, MU, NVDA, AVGO, GOOG, MRVL |
| Index lists | Daily | Wikipedia S&P 500 and Nasdaq-100 tables plus 141 V3 symbols. Cached after validation |

Daily constituents are best effort, not licensed real-time membership. Share classes and overlap affect counts. Failed refreshes retain the last good index list. No initial cache means only bundled and custom names are available. A symbol in the universe does not imply direct IR coverage. A full media pass over 560 names takes at least 70 minutes before network delays. Empty feeds, throttling and outages can extend it. Keep MEDIA=0 if you do not want symbol queries sent to Google.

## Deployment

```sh
# Fresh checkout only. Preserve existing .env files.
test -f .env || cp .env.example .env
chmod 600 .env
docker compose up -d --build --wait
docker compose logs --tail 30
```

Docker restarts the service on exit unless explicitly stopped. Health checks alone do not restart a hung process. Stop with `docker compose down`. The named volume survives. Native runs use data/ separately. Use one process per database. Back up the stopped volume before upgrading. V3 databases and config.json are not imported.

For a free-tier Linux VM, use an existing instance with Docker Compose and persistent disk. Check quotas and egress charges first. Run the commands above on the VM and forward from your computer with `ssh -N -L 8765:127.0.0.1:8765 user@host`. Keep port 8765 private. This single-user console has no login, TLS or internet-facing hardening. Cloud availability and free allowances can change.

## Configuration

Edit .env locally, one key=value per line, without shell quotes. Restart after changes. Never commit credentials or publish logs containing them.

| Setting | Meaning |
|---|---|
| SEC_USER_AGENT | Your organization or name and working contact email. Sent to SEC. Leave empty to disable |
| TELEGRAM_TOKEN, TELEGRAM_CHAT_ID | Set both after starting the bot in the target chat. Headlines, links and ticker labels leave your machine when enabled |
| ALERT_THRESHOLD | 0–100, default 75. Rules in engine.py rank clinical risk at 95, guidance changes at 90 and earnings at 80 |
| ALERT_SESSIONS | Comma-separated pre,regular,post,closed. Defaults to all. New York weekdays 04:00 / 09:30 / 16:00 / 20:00. No holiday or early-close calendar |
| UNIVERSE | all or custom. Custom limits symbol-based queries. Global FDA and CNBC remain active. Restart for custom IR changes |
| EXTRA_FEEDS | Trusted HTTPS RSS/Atom map, e.g. {"SYMBOL":"https://example.org/news.xml"}. Replace with a real endpoint |
| MEDIA, RETENTION_DAYS | Google rotation on by default. History defaults to 3 days. Unsent failures persist |
| TRANSLATE | Set 1 only after installing local Argos Translate with an English to Chinese language pack |

Chinese event labels work offline. For full headline translation use a separate Python environment, install `argostranslate` and the en → zh model via [Argos Translate](https://github.com/argosopentech/argos-translate), then run that environment's Python with radar.py. The base image excludes models. Translation runs asynchronously and may finish after an alert.

## Delivery and diagnostics

First successful poll per source establishes a silent baseline. Later matches queue when collected in an enabled session. Known timestamps older than 24 hours or more than five minutes ahead are suppressed. Missing timestamps cannot be age-checked. Session settings govern enqueue time, not retries. No retroactive alerts for disabled destinations. Telegram must acknowledge a message ID before success. A crash between acknowledgement and local commit can duplicate a message.

```sh
python3 radar.py probe       # one real sample, no Telegram delivery
python3 radar.py test-alert  # sends one real test message to the configured chat
python3 radar.py retry       # requeue failed deliveries after fixing configuration
python3 -m unittest -v
```

Run inside Compose by prefixing the corresponding Python command with `docker compose exec radar`. The delivery worker retries up to ten total attempts. /health measures HTTP liveness. Check /api for per-source status, missing CIKs, queue counts, receipt timestamps and provider acknowledgement times. Avoid sharing API output.

## Architecture

```mermaid
flowchart TD
  A[Daily index and CIK refresh] --> B[Symbol universe]
  B --> C[EDGAR and media rotation]
  D[IR, FDA and trials] --> E[Async scheduler and thread pool]
  C --> E
  E --> F[Normalize, deduplicate and score]
  F --> G[(SQLite WAL)]
  G --> H[Bilingual local dashboard]
  G --> I[Delivery queue]
  I --> J[Telegram]
  J -->|Acknowledgement| G
  G --> K[Optional local Argos]
  K --> G
```

URL identity and 24-hour normalized title matching reduce repeats. Reworded stories may survive and similar headlines may collapse. Source tags indicate search context, not verified issuer attribution. SEC entries are filing titles, not full-text earnings analysis. Trial updates are registry changes, not proof of efficacy. Scores are heuristic review priorities, not probabilities or investment advice. Check originals and respect provider terms. MIT applies to the code only.

[Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [MIT](LICENSE)
