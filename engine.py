"""Transactional ingestion and durable, at-least-once Telegram delivery."""
import hashlib, json, os, re, sqlite3, time
from contextlib import contextmanager, closing
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlencode, urlsplit
import sources as s

DATA = Path(os.getenv("DATA_DIR", "data"))
RULES = [
    (
        95,
        "Clinical / regulatory risk",
        "临床或监管风险",
        "negative",
        r"failed to meet|did not meet|not met|clinical hold|complete response letter|fda rejects|bankruptcy|recalls?\b|suspended|terminated",
    ),
    (
        95,
        "Clinical / approval milestone",
        "临床或审批进展",
        "positive",
        r"\bmet (?:its |the )?primary endpoint|fda approves|receives fda approval|positive top.line|primary endpoint (?:was )?met",
    ),
    (
        90,
        "Guidance raised",
        "上调业绩指引",
        "positive",
        r"raises (?:\w+ ){0,2}(guidance|outlook)|beats estimates",
    ),
    (
        90,
        "Guidance cut",
        "下调业绩指引",
        "negative",
        r"(lowers|cuts) (?:\w+ ){0,2}(guidance|outlook)|misses estimates",
    ),
    (90, "M&A", "并购交易", "neutral", r"acquisition|merger agreement|to acquire|takeover"),
    (
        85,
        "Disclosure risk",
        "披露风险",
        "negative",
        r"restatement|accounting irregularit|export restriction|sec investigation|^nt 10-[qk]",
    ),
    (
        80,
        "Earnings",
        "财报",
        "neutral",
        r"financial results|quarterly results|earnings|^(10-[qk]|20-f)",
    ),
    (
        75,
        "Financing / buyback",
        "融资或回购",
        "neutral",
        r"public offering|repurchase|buyback|424b5",
    ),
    (65, "Filing", "公司公告", "neutral", r"^8-k|^6-k"),
    (65, "Study update", "临床研究更新", "neutral", r"phase [123]|clinical trial|top.line"),
    (30, "News", "一般新闻", "neutral", r".*"),
]


def score(title):
    hits = [r for r in RULES if re.search(r[4], title, re.I)]
    n, en, zh, d, _ = hits[0]
    if (
        len({r[3] for r in hits} - {"neutral"}) > 1
        or re.search(r"\b(no|not|denies|may|could|seeks)\b", title, re.I)
        and d == "positive"
    ):
        d = "neutral"
        en = "Review context"
        zh = "需核实语境"
    return n, en, zh, d


@contextmanager
def db():
    with closing(sqlite3.connect(DATA / "radar.sqlite3", timeout=15)) as c:
        c.row_factory = sqlite3.Row
        with c:
            yield c


def init():
    DATA.mkdir(exist_ok=True, parents=True)
    with db() as c:
        c.executescript(
            """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS undated_seen(id TEXT PRIMARY KEY, last_seen REAL);
        CREATE TABLE IF NOT EXISTS events(
        id TEXT PRIMARY KEY,ticker TEXT,title TEXT,url TEXT,published TEXT,source TEXT,
        score INTEGER,en TEXT,zh TEXT,direction TEXT,received REAL,lag REAL,
        translated TEXT DEFAULT '',delivery TEXT,attempts INTEGER DEFAULT 0,
        due REAL DEFAULT 0,sent REAL, fingerprint TEXT);
        CREATE INDEX IF NOT EXISTS history ON events(received DESC);
        CREATE INDEX IF NOT EXISTS queue ON events(delivery,due);
        CREATE INDEX IF NOT EXISTS similar ON events(fingerprint,received);
        CREATE TABLE IF NOT EXISTS baseline(source TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT);
        """
        )


def setting(key, default):
    with db() as c:
        row = c.execute("SELECT v FROM settings WHERE k=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default


def save(key, value):
    with db() as c:
        c.execute(
            "INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value))
        )


def session(now):
    dt = datetime.fromtimestamp(now, ZoneInfo("America/New_York"))
    if dt.weekday() >= 5:
        return "closed"
    m = dt.hour * 60 + dt.minute
    return (
        "pre"
        if 240 <= m < 570
        else "regular"
        if 570 <= m < 960
        else "post"
        if 960 <= m < 1200
        else "closed"
    )


def enabled():
    return bool(os.getenv("TELEGRAM_TOKEN") and os.getenv("TELEGRAM_CHAT_ID"))


def retention_seconds():
    days = int(os.getenv("RETENTION_DAYS", "3"))
    if days < 1:
        raise ValueError("RETENTION_DAYS must be positive")
    return days * 86400


def ingest(source, items):
    now = time.time()
    cutoff = now - retention_seconds()
    notify = session(now) in os.getenv(
        "ALERT_SESSIONS", "pre,regular,post,closed"
    ).split(",")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        first = c.execute(
            "INSERT OR IGNORE INTO baseline VALUES (?)", (source,)
        ).rowcount
        added = 0
        for ticker, title, url, date in reversed(items):
            if urlsplit(url).scheme not in ("https", "http"):
                continue
            n, en, zh, d = score(title)
            stamp = s.timestamp(date)
            if stamp is not None and stamp < cutoff:
                continue
            lag = now - stamp if stamp is not None else None
            # Filings and registry revisions need distinct accession / update identities.
            primary = source == "SEC" or source.startswith("Trial ")
            key = url.split("#")[0] + (date if source.startswith("Trial ") else "")
            ident = hashlib.sha256(key.encode()).hexdigest()
            if (
                lag is None
                and c.execute(
                    "UPDATE undated_seen SET last_seen=? WHERE id=?", (now, ident)
                ).rowcount
            ):
                continue
            fp = (
                ident
                if primary
                else re.sub(r"\W+", "", re.split(" - ", title)[0].casefold())
            )
            if (
                len(fp) > 20
                and c.execute(
                    "SELECT 1 FROM events WHERE fingerprint=? AND received>?",
                    (fp, now - 86400),
                ).fetchone()
            ):
                continue
            send = (
                not first
                and notify
                and enabled()
                and n >= int(os.getenv("ALERT_THRESHOLD", "75"))
                and (lag is None or -300 <= lag <= 86400)
            )
            added += c.execute(
                """INSERT OR IGNORE INTO events
            (id,ticker,title,url,published,source,score,en,zh,direction,received,lag,delivery,fingerprint)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    ident,
                    ticker,
                    title,
                    url,
                    date,
                    source,
                    n,
                    en,
                    zh,
                    d,
                    now,
                    lag,
                    "queued" if send else "silent",
                    fp,
                ),
            ).rowcount
        return added


def telegram(message):
    if not enabled():
        raise RuntimeError("Telegram disabled")
    body = urlencode(
        {
            "chat_id": os.environ["TELEGRAM_CHAT_ID"],
            "text": message[:4000],
            "disable_web_page_preview": "true",
        }
    ).encode()
    reply = json.loads(
        s.fetch(
            "https://api.telegram.org/bot"
            + os.environ["TELEGRAM_TOKEN"]
            + "/sendMessage",
            body,
        )
    )
    if not reply.get("ok") or not reply.get("result", {}).get("message_id"):
        raise ValueError("No acknowledgement")


def deliver():
    if not enabled():
        return
    with db() as c:
        r = c.execute(
            "SELECT * FROM events WHERE delivery='queued' AND due<=? ORDER BY score DESC, received LIMIT 1",
            (time.time(),),
        ).fetchone()
    if not r:
        return
    try:
        telegram(
            f"[{r['ticker']}] {r['score']} • {r['direction']} • {r['zh']}\n{r['title']}\n{r['translated']}\n{r['source']} {r['published']}\n{r['url']}"
        )
    except Exception as exc:
        retry = (
            int(getattr(exc, "headers", {}).get("Retry-After", "0") or 0)
            if str(getattr(exc, "headers", {}).get("Retry-After", "")).isdigit()
            else 0
        )
        wait = max(retry, min(3600, 5 * 2 ** min(10, r["attempts"])))
        with db() as c:
            c.execute(
                "UPDATE events SET attempts=attempts+1,due=?,delivery=? WHERE id=?",
                (
                    time.time() + wait,
                    "failed" if r["attempts"] >= 9 else "queued",
                    r["id"],
                ),
            )
        return
    with db() as c:
        c.execute(
            "UPDATE events SET delivery='sent',sent=? WHERE id=?",
            (time.time(), r["id"]),
        )


def translate_one():
    import argostranslate.translate as translator

    with db() as c:
        r = c.execute(
            "SELECT id,title FROM events WHERE translated='' ORDER BY received DESC,score DESC LIMIT 1"
        ).fetchone()
    if r:
        translated = translator.translate(r["title"], "en", "zh")
        with db() as c:
            c.execute(
                "UPDATE events SET translated=? WHERE id=?", (translated, r["id"])
            )
