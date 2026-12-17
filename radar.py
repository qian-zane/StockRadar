"""StockRadar 4 • single-instance local dashboard and scheduler."""
import os, json, time, sys, asyncio, threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl
from collections import defaultdict
from functools import partial
import sources as s
import engine as e

ROOT = Path(__file__).resolve().parent
STATUS = {}
LOCK = threading.Lock()


def configure():
    if Path(".env").exists():
        for line in Path(".env").read_text(encoding="utf-8-sig").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())
    e.DATA = Path(os.getenv("DATA_DIR", "data"))
    if not 0 <= int(os.getenv("ALERT_THRESHOLD", "75")) <= 100:
        raise ValueError("threshold")


def report(name, **fields):
    with LOCK:
        STATUS[name] = dict(time=time.time(), **fields)


def watch():
    group = set(e.setting("custom", []))
    if os.getenv("UNIVERSE") != "custom":
        group.update(s.POPULAR)
        for name in s.INDEXES:
            group.update(e.setting(name, []))
    return sorted(group)


def refresh(name):
    values = s.constituents(name)
    e.save(name, values)
    return len(values)


def filings():
    directory = e.setting("directory", {})
    if time.time() - directory.get("ts", 0) > 86400:
        directory = {"ts": time.time(), "map": s.directory()}
        e.save("directory", directory)
    mapping = defaultdict(list)
    missing = []
    for t in watch():
        cik = directory["map"].get(t)
        if cik:
            mapping[cik].append(t)
        else:
            missing.append(t)
    report("CIK", ok=True, count=len(watch()) - len(missing), missing=missing)
    if not mapping:
        raise ValueError("No CIK matches")
    return s.sec_current(mapping)


def collect(source, fn):
    rows = fn()
    e.ingest(source, rows)
    return len(rows)


def media():
    names = watch()
    if not names:
        return 0
    cursor = e.setting("cursor", 0)
    priority = sorted(
        set(names)
        & (
            set(e.setting("custom", []))
            | {"MRNA", "MU", "NVDA", "AVGO", "GOOG", "MRVL"}
        )
    )
    if priority and cursor % 3 == 2:
        t = priority[(cursor // 3) % len(priority)]
    else:
        t = names[(cursor - cursor // 3) % len(names)]
    e.save("cursor", cursor + 1)
    return collect("Google " + t, partial(s.google, t))


def trials():
    names = sorted(set(watch()) & s.SPONSORS.keys())
    if not names:
        return 0
    cursor = e.setting("sponsor", 0)
    ticker = names[cursor % len(names)]
    e.save("sponsor", cursor + 1)
    return collect("Trial " + ticker, partial(s.studies, ticker))


def cleanup():
    now = time.time()
    cutoff = now - e.retention_seconds()
    expired = "delivery IN ('silent','sent') AND (received<? OR received-lag<?)"
    with e.db() as c:
        c.execute("BEGIN IMMEDIATE")
        # Keep only hashes for recurring undated items, avoiding repeat alerts.
        c.execute(
            "INSERT OR REPLACE INTO undated_seen SELECT id,? FROM events WHERE lag IS NULL AND "
            + expired,
            (now, cutoff, cutoff),
        )
        removed = c.execute(
            "DELETE FROM events WHERE " + expired, (cutoff, cutoff)
        ).rowcount
        c.execute("DELETE FROM undated_seen WHERE last_seen<?", (cutoff,))
    return removed


async def worker(name, fn, interval, quiet=False):
    delay = interval
    while True:
        start = time.monotonic()
        try:
            count = await asyncio.to_thread(fn)
            if not quiet:
                report(
                    name,
                    ok=True,
                    count=count,
                    ms=round((time.monotonic() - start) * 1000),
                )
            delay = interval
        except Exception as exc:
            report(
                name,
                ok=False,
                error=type(exc).__name__,
                code=getattr(exc, "code", None),
            )
            delay = (
                interval
                if name == "Google" and isinstance(exc, ValueError)
                else min(900, max(15, delay * 2))
            )
        await asyncio.sleep(delay)


async def schedule():
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(10))
    jobs = [
        worker("Telegram", e.deliver, 1.1, True),
        worker("Retention", cleanup, 3600, True),
    ]
    if os.getenv("UNIVERSE") != "custom":
        jobs.extend(worker(n, partial(refresh, n), 86400) for n in s.INDEXES)
    if "@" in os.getenv("SEC_USER_AGENT", ""):
        jobs.append(worker("SEC", partial(collect, "SEC", filings), 30))
    else:
        report("SEC", ok=False, error="SEC_USER_AGENT")
    for t, u in {**s.IR, **json.loads(os.getenv("EXTRA_FEEDS", "{}"))}.items():
        if os.getenv("UNIVERSE") != "custom" or t in watch():
            jobs.append(
                worker(
                    "IR " + t, partial(collect, "IR " + t, partial(s.feed, t, u)), 90
                )
            )
    jobs.extend(
        [
            worker("FDA", partial(collect, "FDA", s.fda), 300),
            worker("ClinicalTrials", trials, 120),
            worker(
                "CNBC",
                partial(collect, "CNBC", partial(s.feed, "Market", s.MEDIA)),
                120,
            ),
        ]
    )
    if os.getenv("MEDIA", "1") == "1":
        jobs.append(worker("Google", media, 5))
    if os.getenv("TRANSLATE") == "1":
        jobs.append(worker("Argos", e.translate_one, 1, True))
    await asyncio.gather(*jobs)


def query(params):
    where = ["score>=?", "received>=?"]
    values = [int(params.get("min", 0)), float(params.get("since", 0))]
    live = params.get("live") == "1"
    if live:
        # A newly discovered article can be days old. Only rank dated headlines.
        where[1] = "received-lag BETWEEN ? AND ?"
        values.append(time.time())
    for field in ("direction", "source"):
        if params.get(field):
            where.append(field + "=?")
            values.append(params[field])
    if params.get("ticker"):
        where.append("instr(','||ticker||',',?)>0")
        values.append("," + s.symbol(params["ticker"]) + ",")
    if params.get("q"):
        where.append("instr(lower(title||' '||translated||' '||zh),lower(?))>0")
        values.append(params["q"][:150])
    priority = params.get("sort") == "priority"
    order = "score DESC,received DESC,id" if priority else "received DESC,score DESC,id"
    if live:
        order = (
            "score DESC," if priority else ""
        ) + "received-lag DESC,received DESC,id"
    offset = max(0, int(params.get("offset", 0)))
    with e.db() as c:
        rows = [
            dict(r)
            for r in c.execute(
                "SELECT * FROM events WHERE "
                + " AND ".join(where)
                + f" ORDER BY {order} LIMIT 51 OFFSET ?",
                values + [offset],
            )
        ]
        counts = dict(
            c.execute("SELECT delivery,count(*) FROM events GROUP BY delivery")
        )
        sources = [
            r[0]
            for r in c.execute("SELECT DISTINCT source FROM events ORDER BY source")
        ]
        total, important = c.execute(
            "SELECT count(*),count(CASE WHEN score>=80 THEN 1 END) FROM events WHERE received>?",
            (time.time() - 86400,),
        ).fetchone()
    with LOCK:
        status = STATUS.copy()
    return dict(
        events=rows[:50],
        live=live,
        sort="priority" if priority else "recent",
        more=len(rows) > 50,
        status=status,
        watchlist=watch(),
        custom=e.setting("custom", []),
        sources=sources,
        total=total,
        important=important,
        delivery=counts,
        telegram=e.enabled(),
        session=e.session(time.time()),
    )


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def allowed(self):
        return self.headers.get("Host", "").split(":")[0] in (
            "127.0.0.1",
            "localhost",
        ) and self.headers.get("Sec-Fetch-Site", "none") in ("same-origin", "none")

    def respond(self, data, mime="application/json", code=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        url = urlsplit(self.path)
        if url.path == "/health":
            return self.respond({"ok": True})
        if url.path == "/api":
            try:
                return self.respond(
                    query(dict(parse_qsl(url.query, max_num_fields=12)))
                )
            except (ValueError, OverflowError):
                return self.send_error(400)
        assets = {
            "/": ("dashboard.html", "text/html"),
            "/app.js": ("app.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"),
        }
        if url.path not in assets:
            return self.send_error(404)
        path, mime = assets[url.path]
        self.respond((ROOT / path).read_bytes(), mime)

    def do_POST(self):
        if (
            not self.allowed()
            or self.path != "/watch"
            or self.headers.get("X-Radar") != "1"
        ):
            return self.send_error(403)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 16384:
                raise ValueError()
            items = json.loads(self.rfile.read(n))
            if not isinstance(items, list) or len(items) > 1000:
                raise ValueError()
            e.save("custom", sorted({s.symbol(t) for t in items}))
            self.respond({"ok": True})
        except (ValueError, AttributeError):
            self.send_error(400)


def main():
    configure()
    if sys.argv[1:] == ["probe"]:
        import probe

        return probe.run()
    if sys.argv[1:] == ["test-alert"]:
        start = time.monotonic()
        try:
            e.telegram("StockRadar • delivery test / 推送测试")
        except Exception as exc:
            raise SystemExit("Not acknowledged: " + type(exc).__name__) from None
        return print("Telegram acknowledged in %.3fs" % (time.monotonic() - start))
    e.init()
    if sys.argv[1:] == ["retry"]:
        with e.db() as c:
            c.execute(
                "UPDATE events SET attempts=0,due=0,delivery='queued' WHERE delivery='failed'"
            )
        return
    server = ThreadingHTTPServer((os.getenv("BIND", "127.0.0.1"), 8765), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("StockRadar • http://127.0.0.1:8765", flush=True)
    if os.getenv("STOCKRADAR_OPEN") == "1":
        import webbrowser
        webbrowser.open("http://127.0.0.1:8765/")
    asyncio.run(schedule())


if __name__ == "__main__":
    main()
