"""Network adapters. A row is (symbols, headline, canonical URL, published)."""
import html, json, os, re, time
import urllib.request as http
from urllib.parse import urlencode, urljoin, urlsplit
from html.parser import HTMLParser
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

POPULAR = set(Path(__file__).with_name("popular.txt").read_text().split())
INDEXES = {
    "S&P 500": ("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", 490),
    "Nasdaq 100": ("https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies", 95),
}
IR = {
    "NVDA": "https://nvidianews.nvidia.com/releases.xml",
    "MU": "https://investors.micron.com/rss/PressRelease.aspx?LanguageId=1",
    "MRNA": "https://news.modernatx.com/rss/PressRelease.aspx?LanguageId=1",
    "AMD": "https://ir.amd.com/news-events/press-releases/rss",
}
FDA = "https://www.fda.gov/news-events/fda-newsroom/press-announcements"
MEDIA = "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114"
SPONSORS = {
    "MRNA": "Moderna",
    "PFE": "Pfizer",
    "LLY": "Eli Lilly",
    "BNTX": "BioNTech",
    "ABBV": "AbbVie",
    "GILD": "Gilead",
    "AMGN": "Amgen",
    "REGN": "Regeneron",
    "BMY": "Bristol Myers Squibb",
}


def fetch(url, data=None):
    host = urlsplit(url).hostname
    if urlsplit(url).scheme != "https" or not host:
        raise ValueError("HTTPS required")
    ua = "StockRadar/4.0 (+https://github.com/qian-zane/StockRadar)"
    if host == "www.sec.gov":
        contact = os.getenv("SEC_USER_AGENT", "")
        if "@" not in contact:
            raise ValueError("SEC contact required")
        ua += " " + contact
    with http.urlopen(
        http.Request(url, data=data, headers={"User-Agent": ua}), timeout=15
    ) as response:
        b = response.read(8000001)
        if len(b) > 8000000:
            raise ValueError("Oversize response")
        return b


def timestamp(s):
    if len(s) < 15:
        return None
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        try:
            dt = parsedate_to_datetime(s)
        except (TypeError, ValueError, OverflowError):
            return None
    return dt.timestamp() if dt.tzinfo else None


def symbol(s):
    s = s.strip().upper().replace(".", "-")
    if not re.fullmatch("[A-Z][A-Z0-9-]{0,9}", s):
        raise ValueError("Invalid symbol")
    return s


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.col = None
        self.row = []
        self.values = set()

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.col = None
        if tag == "tr":
            self.row = []
        if tag in ("th", "td"):
            self.row.append("")

    def handle_data(self, s):
        if self.row:
            self.row[-1] += s

    def handle_endtag(self, tag):
        if tag == "table":
            self.col = None
        if tag != "tr":
            return
        row = [re.sub(r"\[.*?\]", "", s).strip() for s in self.row]
        for i, s in enumerate(row):
            if s.lower() in ("ticker", "symbol", "ticker symbol") and any(
                x.lower() in ("company", "security") for x in row
            ):
                self.col = i
                return
        if self.col is not None and self.col < len(row):
            try:
                self.values.add(symbol(row[self.col]))
            except ValueError:
                pass


def constituents(name):
    url, minimum = INDEXES[name]
    p = Tables()
    p.feed(fetch(url).decode())
    if not minimum <= len(p.values) <= minimum + 25:
        raise ValueError("Unexpected index size")
    return sorted(p.values)


def feed(label, url):
    b = fetch(url)
    if b"<!DOCTYPE" in b.upper():
        raise ValueError("DTD")
    root = ET.fromstring(b)
    items = root.findall(".//{*}item") + root.findall(".//{*}entry")
    rows = []
    for item in items:

        def field(key):
            return (item.findtext("{*}" + key) or "").strip()

        title = html.unescape(field("title"))
        link = item.find("{*}link")
        href = (link.get("href") or link.text or "").strip() if link is not None else ""
        date = field("pubDate") or field("published") or field("updated")
        if title and href and urlsplit(urljoin(url, href)).scheme in ("http", "https"):
            rows.append((label, title[:1000], urljoin(url, href), date))
    if not rows:
        raise ValueError("No usable entries")
    return rows[:100]


class Announcements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.link = None
        self.rows = {}

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = urljoin(FDA, dict(attrs).get("href") or "")
            if (
                href.startswith(
                    (FDA + "/", "https://www.fda.gov/news-events/press-announcements/")
                )
                and len(href) > len(FDA) + 5
            ):
                self.link = href
                self.title = ""

    def handle_data(self, s):
        if self.link:
            self.title += s

    def handle_endtag(self, tag):
        if tag == "a" and self.link:
            if self.title.strip():
                self.rows[self.link] = " ".join(self.title.split())
            self.link = None


def fda():
    p = Announcements()
    p.feed(fetch(FDA).decode())
    if not p.rows:
        raise ValueError("FDA page changed")
    return [("FDA", t, u, "") for u, t in p.rows.items()]


def studies(ticker):
    q = urlencode(
        {
            "query.spons": SPONSORS[ticker],
            "sort": "LastUpdatePostDate:desc",
            "pageSize": 50,
        }
    )
    results = json.loads(fetch("https://clinicaltrials.gov/api/v2/studies?" + q))[
        "studies"
    ]
    rows = []
    for item in results:
        p = item["protocolSection"]
        i = p["identificationModule"]
        s = p["statusModule"]
        rows.append(
            (
                ticker,
                "Clinical trial • " + s["overallStatus"] + " • " + i["briefTitle"],
                "https://clinicaltrials.gov/study/" + i["nctId"],
                s["lastUpdatePostDateStruct"]["date"],
            )
        )
    if not rows:
        raise ValueError("Empty study response")
    return rows


def directory():
    return {
        r["ticker"]: str(int(r["cik_str"]))
        for r in json.loads(
            fetch("https://www.sec.gov/files/company_tickers.json")
        ).values()
    }


def sec_current(mapping):
    rows = []
    for start in (0, 100, 200):
        time.sleep(0.35)
        formlist = feed(
            "",
            f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&count=100&start={start}&output=atom",
        )
        for _, title, url, date in formlist:
            m = re.search(r"\((\d{1,10})\)", title)
            if (
                m
                and str(int(m[1])) in mapping
                and re.match(
                    r"^(8-K|10-Q|10-K|NT 10-[QK]|6-K|20-F|S-3|424B5|SC 13D)\b", title
                )
            ):
                rows.append(
                    (",".join(sorted(mapping[str(int(m[1]))])), title, url, date)
                )
        if len(formlist) < 100:
            break
    return rows


def google(t):
    q = urlencode(
        {"q": f'"{t}" stock when:1d', "hl": "en-US", "gl": "US", "ceid": "US:en"}
    )
    return feed(t, "https://news.google.com/rss/search?" + q)
