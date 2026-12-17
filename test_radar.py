"""Offline fixtures only. Never import or mutate operator state."""
import os, tempfile, unittest, json
from pathlib import Path
from unittest.mock import patch
import radar as r
from radar import e, s


def item(k):
    return (
        "MU",
        "Company raises guidance for fiscal year " + str(k),
        "https://example.org/" + str(k),
        "",
    )


class TestRadar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(e, "DATA", Path(tmp.name)))
        self.enterContext(
            patch.dict(
                os.environ,
                {"TELEGRAM_TOKEN": "fixture", "TELEGRAM_CHAT_ID": "fixture"},
                clear=True,
            )
        )
        e.init()

    def queue(self):
        e.ingest("IR", [item(1)])
        e.ingest("IR", [item(2)])

    def test_baseline(self):
        self.queue()
        self.assertEqual(r.query({})["delivery"], {"silent": 1, "queued": 1})

    def test_restart(self):
        self.queue()
        e.init()
        self.assertEqual(e.ingest("IR", [item(2)]), 0)

    def test_retry(self):
        self.queue()
        with patch.object(s, "fetch", return_value=b'{"ok":false}'):
            e.deliver()
        self.assertEqual(r.query({})["delivery"]["queued"], 1)
        with e.db() as c:
            c.execute("UPDATE events SET due=0")
        with patch.object(
            s, "fetch", return_value=b'{"ok":true,"result":{"message_id":1}}'
        ) as mock:
            e.deliver()
            e.deliver()
            mock.assert_called_once()
        self.assertEqual(r.query({})["delivery"]["sent"], 1)

    def test_disabled(self):
        os.environ.clear()
        self.queue()
        self.assertEqual(r.query({})["delivery"], {"silent": 2})

    def test_rules(self):
        for title, d in [
            ("FDA approves treatment", "positive"),
            ("did not meet primary endpoint", "negative"),
            ("FDA approves drug but company cuts guidance", "neutral"),
            ("10-K - example", "neutral"),
        ]:
            self.assertEqual(e.score(title)[3], d)

    def test_rss(self):
        with patch.object(
            s,
            "fetch",
            return_value=b"<rss><channel><item><title>A &amp; B</title><link>/a</link></item></channel></rss>",
        ):
            self.assertEqual(
                s.feed("MU", "https://example.org")[0][1:3],
                ("A & B", "https://example.org/a"),
            )

    def test_sec(self):
        with patch.object(
            s,
            "fetch",
            return_value=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>8-K - Example (000123)</title><link href="https://example.org/1"/></entry></feed>',
        ):
            self.assertEqual(s.sec_current({"123": ["MU"]})[0][0], "MU")

    def test_invalid(self):
        with patch.object(s, "fetch", return_value=b"<html/>"), self.assertRaises(
            ValueError
        ):
            s.feed("X", "https://example.org")

    def test_fda(self):
        with patch.object(
            s,
            "fetch",
            return_value=b'<a href="/news-events/press-announcements/example-announcement">Example</a>',
        ):
            self.assertEqual(s.fda()[0][1], "Example")

    def test_dst(self):
        for day, hour in [("2026-12-17", "14"), ("2026-07-16", "13")]:
            self.assertEqual(
                e.session(s.timestamp(day + "T" + hour + ":30:00Z")), "regular"
            )
            self.assertEqual(
                e.session(s.timestamp(day + "T" + hour + ":29:00Z")), "pre"
            )

    def test_watch(self):
        e.save("custom", [s.symbol("brk.b")])
        os.environ["UNIVERSE"] = "custom"
        self.assertEqual(r.watch(), ["BRK-B"])
        with self.assertRaises(ValueError):
            s.symbol("bad&")

    def test_history(self):
        e.ingest("X", [item(k) for k in range(56)])
        self.assertTrue(r.query({"q": "guidance", "ticker": "MU"})["more"])
        self.assertEqual(len(r.query({"offset": "50"})["events"]), 6)
        self.assertFalse(r.query({"source": "X' OR 1=1 --"})["events"])

    def test_cross_source(self):
        x = item(1)
        e.ingest("X", [x])
        self.assertEqual(
            e.ingest("Y", [(x[0], x[1] + " - Other", "https://example.org/else", "")]),
            0,
        )

    def test_trial_revision(self):
        x = item(1)
        self.assertEqual(
            e.ingest("Trial MU", [(*x[:3], d) for d in ["2026-01-01", "2026-01-02"]]), 2
        )

    def test_no_script(self):
        self.assertEqual(e.ingest("X", [("X", "test", "javascript:void(0)", "")]), 0)

    def test_index(self):
        p = s.Tables()
        p.feed(
            "<table><tr><th>Company</th><th>Ticker</th></tr><tr><td>X</td><td>BRK.B</td></tr></table>"
        )
        self.assertEqual(p.values, {"BRK-B"})

    def test_priority_across_pages(self):
        e.ingest(
            "news",
            [("MU", "FDA approves treatment", "https://example.org/important", "")],
        )
        e.ingest(
            "news",
            [
                ("MU", f"Market update for company {i}", f"https://example.org/{i}", "")
                for i in range(55)
            ],
        )
        self.assertEqual(r.query({})["events"][0]["score"], 30)
        self.assertEqual(r.query({"sort": "priority"})["events"][0]["score"], 95)
        self.assertEqual(len(r.query({"min": "90"})["events"]), 1)

    def test_live_window_preserves_history(self):
        now = e.time.time()
        e.ingest("X", [item(i) for i in range(5)])
        with e.db() as c:
            for i, age in enumerate([60, 3601, 0, -60, None]):
                c.execute(
                    "UPDATE events SET received=?,lag=? WHERE url=?",
                    (now, age, item(i)[2]),
                )
        rows = r.query({"live": "1", "since": now - 3600})["events"]
        self.assertEqual([x["lag"] for x in rows], [0, 60])
        self.assertEqual(len(r.query({})["events"]), 5)
        self.assertEqual(len(r.query({"live": "1", "since": now - 30})["events"]), 1)

    def test_live_sort_priority(self):
        e.ingest("X", [item(1), item(2)])
        with e.db() as c:
            c.execute("UPDATE events SET lag=40,score=30")
            c.execute("UPDATE events SET lag=70,score=95 WHERE url=?", (item(2)[2],))
        self.assertEqual(r.query({"live": "1"})["events"][0]["score"], 30)
        self.assertEqual(
            r.query({"live": "1", "sort": "priority"})["events"][0]["score"], 95
        )

    def test_retention(self):
        os.environ["RETENTION_DAYS"] = "3"
        e.ingest("IR", [item(i) for i in range(6)])
        with e.db() as c:
            for i, status in enumerate(["silent", "sent", "queued", "failed"]):
                c.execute(
                    "UPDATE events SET delivery=?, received=received-259201 WHERE url=?",
                    (status, item(i)[2]),
                )
            c.execute("UPDATE events SET lag=260000 WHERE url=?", (item(4)[2],))
        self.assertEqual(r.cleanup(), 3)
        self.assertEqual(r.cleanup(), 0)
        self.assertEqual(e.ingest("IR", [item(0), item(1)]), 0)
        self.assertEqual(e.ingest("IR", [(*item(7)[:3], "2020-02-01T00:00:00Z")]), 0)
        self.assertEqual(len(r.query({})["events"]), 3)
        os.environ["RETENTION_DAYS"] = "0"
        with self.assertRaises(ValueError):
            r.cleanup()
