# Verification • 2026-12-17

[Live adapter run](https://github.com/qian-zane/StockRadar/actions/runs/50073440468) · [Container and Python checks](https://github.com/qian-zane/StockRadar/actions/runs/50073440340)

A single GitHub-hosted sample, not a latency guarantee. Request time includes parsing. Age is the gap between the newest timestamp and sampling, not delivery delay. No synthetic news is used in these measurements.

| Source | Entries | Request + parse (ms) | Newest age (s) |
|---|---:|---:|---:|
| S&P 500 | 503 | 244 | — |
| Nasdaq 100 | 101 | 175 | — |
| NVIDIA | 20 | 102 | 249333 |
| AMD | 10 | 53 | 753090 |
| Micron | 10 | 179 | 78390 |
| FDA | 10 | 301 | — |
| ClinicalTrials.gov, ModernaTX | 50 | 610 | — |
| CNBC | 30 | 322 | 62 |
| Google News, NVDA query | 73 | 331 | 1911 |

The [first run](https://github.com/qian-zane/StockRadar/actions/runs/50071814990) caught two 404s and two layout changes. The Nasdaq table, FDA link pattern and Micron feed were corrected. Moderna direct RSS was removed after a second 404. The trial sponsor query changed from Moderna to ModernaTX. Local startup observed 560 distinct symbols and 909 stored rows at one checkpoint, including initial baselines.

Sixteen isolated tests passed locally and on Python 3.11 and 3.14 in CI. Test fixtures exercise RSS, Atom, FDA and constituent parsing, DST, scoring, watchlists, history, de-duplication, trial revisions, baseline suppression, restart persistence and Telegram rejection then acknowledgement. Fixtures do not establish external delivery reliability.

Docker Compose build, HTTP health, live adapter probe, restart, API read and Chrome capture passed. The initial restart check saw curl error 56 while the service was starting. CI now retries transient transport errors. The workflow fails if every news source is empty, but individual sources can fail independently. Inspect the logs.

## Outstanding validation

SEC live access needs an operator contact. Telegram real delivery requires a bot and destination. Neither was configured. Optional Argos translation, multi-day uptime and a persistent cloud deployment were not tested. Run the commands in the README on the intended host. For real alerts compare received minus publication, sent minus received, and the device arrival time separately. A Bot API acknowledgement is not proof of device receipt.

## RC2 checks

The suite now has 20 tests, including retention, priority pagination and live windows. Windows CI runs the source launcher, builds the x64 executable, starts it with an isolated Unicode profile, checks HTTP health, the API, SQLite and dashboard assets. This does not verify SmartScreen, desktop UI behaviour, personal Telegram credentials or individual language packs.
