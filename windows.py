"""Windows entry point for source checkouts and the self-contained release."""
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo


def main():
    # Windows redirected consoles may default to a legacy code page.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if getattr(sys, "frozen", False):
        home = Path(os.environ["LOCALAPPDATA"]) / "StockRadar"
    else:
        home = Path(__file__).resolve().parent
    home.mkdir(parents=True, exist_ok=True)
    os.chdir(home)
    ZoneInfo("America/New_York")
    import radar

    print("StockRadar  |  " + str(home), flush=True)
    if sys.argv[1:] == ["configure"]:
        import connect

        connect.setup()
        sys.argv[1:] = []
    if sys.argv[1:] == ["check"]:
        radar.configure()
        radar.e.init()
        assert radar.query({})["events"] is not None
        print("StockRadar check OK")
        return
    if not sys.argv[1:] and not os.getenv("STOCKRADAR_NO_BROWSER"):
        os.environ["STOCKRADAR_OPEN"] = "1"
    try:
        radar.main()
    except OSError as exc:
        if getattr(exc, "winerror", None) == 10048:
            print("Port 8765 is in use. Stop the existing instance before restarting.")
            raise SystemExit(1) from None
        raise


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print("StockRadar failed:", type(exc).__name__, file=sys.stderr)
        if sys.stdin.isatty():
            input("Press Enter to exit.")
        sys.exit(1)
