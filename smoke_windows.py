"""Exercise the release binary from a clean Windows profile in CI."""
import os, subprocess, tempfile, time, json
from pathlib import Path
from urllib.request import urlopen

with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp) / "快讯 test"
    home.mkdir()
    env = dict(os.environ, LOCALAPPDATA=str(home), STOCKRADAR_NO_BROWSER="1", MEDIA="0")
    exe = str(Path("dist/StockRadar.exe").resolve())
    proc = subprocess.Popen([exe], env=env)
    try:
        for _ in range(45):
            if proc.poll() is not None:
                raise RuntimeError("Early exit")
            try:
                with urlopen("http://127.0.0.1:8765/health", timeout=2) as response:
                    if json.load(response)["ok"]:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise TimeoutError("Windows startup")
        for path, needle in [
            ("/", b"StockRadar"),
            ("/app.js", b"rotate"),
            ("/style.css", b".event"),
            ("/api", b"watchlist"),
        ]:
            with urlopen("http://127.0.0.1:8765" + path, timeout=10) as response:
                assert needle in response.read(), path
        assert (home / "StockRadar/data/radar.sqlite3").is_file()
        print("Windows binary, Unicode profile, SQLite, dashboard and API OK")
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], check=True)
            proc.wait(timeout=15)
