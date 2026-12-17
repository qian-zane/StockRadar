"""Private local setup for StockRadar. Never echo credentials."""
import os, re, json, secrets, tempfile, time, sys
from pathlib import Path
from getpass import getpass
import engine, sources


def persist(updates):
    path = Path(".env")
    if path.is_symlink():
        raise ValueError()
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    lines = [line for line in lines if line.partition("=")[0].strip() not in updates]
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=".", prefix=".env.", delete=False
    ) as f:
        for line in lines:
            print(line, file=f)
        for key, value in updates.items():
            print(key + "=" + value, file=f)
    os.replace(f.name, path)
    os.chmod(path, 0o600)


def find_chat(rows, code):
    for row in rows:
        m = row.get("message", {})
        chat = m.get("chat", {})
        if (
            chat.get("type") == "private"
            and m.get("text", "").strip() == code
            and chat.get("id") == m.get("from", {}).get("id")
        ):
            return str(chat["id"])


def setup():
    if not sys.stdin.isatty():
        raise SystemExit("请在自己的终端运行")
    contact = input("SEC 联系人英文名和邮箱（空格隔开，直接回车跳过）: ").strip()
    if contact:
        if not re.fullmatch(
            r"[a-zA-Z0-9 ._-]+ +[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", contact
        ):
            print("格式不正确，已跳过 SEC。")
        else:
            persist({"SEC_USER_AGENT": contact})
            os.environ["SEC_USER_AGENT"] = contact
            try:
                companies = sources.directory()
                if not companies:
                    raise ValueError()
                sources.sec_current({companies["NVDA"]: ["NVDA"]})
                print("SEC 目录及申报源连接成功。")
            except Exception as exc:
                print(
                    "SEC 联系方式已保存，但验证失败，启动后会重试。",
                    type(exc).__name__,
                    getattr(exc, "code", ""),
                )
    token = getpass("粘贴新建的专用 Telegram Bot Token（输入隐藏，回车跳过）: ").strip()
    if not token:
        return
    if not re.fullmatch(r"[0-9]+:[a-zA-Z0-9_-]{25,}", token):
        raise SystemExit("Token 格式错误，请重新运行。")

    def api(method):
        reply = json.loads(
            sources.fetch("https://api.telegram.org/bot" + token + "/" + method, b"")
        )
        if not reply.get("ok"):
            raise ValueError()
        return reply["result"]

    username = api("getMe")["username"]
    code = "SR-" + secrets.token_hex(5)
    print("打开 https://t.me/" + username + " ，点 Start，私聊发送以下配对码（请勿分享）")
    print(code)
    input("发送完成后按回车，程序将发送一条测试消息。")
    chat = find_chat(api("getUpdates?timeout=5"), code)
    if not chat:
        raise SystemExit("没有匹配的私聊，请使用新建的专用机器人并重新配对。")
    updates = {"TELEGRAM_TOKEN": token, "TELEGRAM_CHAT_ID": chat}
    os.environ.update(updates)
    start = time.monotonic()
    engine.telegram("StockRadar 已连接 · Telegram delivery test")
    persist(updates)
    print("Telegram 接口已确认，耗时 %.2f 秒。请检查手机。" % (time.monotonic() - start))


if __name__ == "__main__":
    try:
        setup()
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("已取消。")
    except Exception as exc:
        raise SystemExit(
            "连接失败，未输出敏感信息。" + type(exc).__name__ + " " + str(getattr(exc, "code", ""))
        ) from None
