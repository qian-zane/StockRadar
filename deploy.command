#!/bin/bash
set -eu
set -o pipefail
cd "$(dirname "$0")"
test -s .env || { echo '请先完成本地配置'; exit 1; }
printf '输入可信 Linux 服务器的 SSH 登录地址（user@host）: '
read -r host
printf '%s\n' "$host" | grep -Eq '^[a-zA-Z0-9_][a-zA-Z0-9_-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$' || exit 1
ssh "$host" 'set -e; docker compose version; docker info >/dev/null; umask 077; mkdir StockRadar'
COPYFILE_DISABLE=1 tar -cf - Dockerfile compose.yaml .dockerignore radar.py engine.py sources.py popular.txt app.js dashboard.html style.css probe.py .env | ssh "$host" 'set -e; cd StockRadar; umask 077; tar -xf -; chmod 600 .env; docker compose up -d --build --wait; docker compose ps'
echo '部署完成，浏览器打开 http://127.0.0.1:8766 。按 Control+C 仅关闭本地隧道。'
exec ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8766:127.0.0.1:8765 "$host"
