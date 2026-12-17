#!/bin/sh
set -eu
cd "$(dirname "$0")"
py=""
for exe in python3 /Library/Frameworks/Python.framework/Versions/3.*/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if "$exe" -c 'import sys;sys.exit(sys.version_info < (3,11))' 2>/dev/null; then py="$exe"; break; fi
done
if [ -z "$py" ]; then echo 'Install Python 3.11+ from python.org'; exit 1; fi
echo "Using $py"
if [ -r /etc/ssl/cert.pem ]; then export SSL_CERT_FILE="${SSL_CERT_FILE:-/etc/ssl/cert.pem}"; fi
if [ ! -f .env ]; then (umask 077; touch .env); fi
if [ "$(uname)" = Darwin ]; then
  (for i in 1 2 3 4 5; do sleep 1; if curl -fsS http://127.0.0.1:8765/health >/dev/null 2>&1; then open http://127.0.0.1:8765; break; fi; done) &
fi
exec "$py" radar.py
