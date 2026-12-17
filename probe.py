"""One non-notifying sample, reporting HTTP + parse latency separately from age."""
import json, os, time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import sources as s


def measure(pair):
    name, fn = pair
    start = time.monotonic()
    try:
        rows = fn()
        stamps = [s.timestamp(r[3]) for r in rows if isinstance(r, tuple)]
        latest = max(filter(None, stamps), default=None)
        result = dict(
            count=len(rows),
            latest_age_s=round(time.time() - latest) if latest else None,
        )
    except Exception as exc:
        result = dict(error=type(exc).__name__, code=getattr(exc, "code", None))
    result.update(source=name, ms=round((time.monotonic() - start) * 1000))
    print(json.dumps(result), flush=True)
    return result


def run():
    jobs = {n: partial(s.constituents, n) for n in s.INDEXES}
    jobs.update({t: partial(s.feed, t, u) for t, u in s.IR.items()})
    jobs.update(
        FDA=s.fda,
        CNBC=partial(s.feed, "Market", s.MEDIA),
        ClinicalTrials=partial(s.studies, "MRNA"),
        Google=partial(s.google, "NVDA"),
    )
    if "@" in os.getenv("SEC_USER_AGENT", ""):
        jobs["SEC"] = lambda: s.sec_current(
            {c: [t] for t, c in s.directory().items() if t in s.POPULAR}
        )
    else:
        print("SEC skipped: contact required")
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(measure, jobs.items()))
    if not any(r.get("count") for r in results if r["source"] not in s.INDEXES):
        raise SystemExit(1)


if __name__ == "__main__":
    run()
