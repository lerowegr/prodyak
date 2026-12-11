#!/usr/bin/env python3
"""Set the Telegram bot menu button to the PRODяк Mini App.

Usage:
  TELEGRAM_BOT_TOKEN=123:ABC TELEGRAM_PUBLIC_URL=https://game.example.ru \
    python3 tools/telegram_bot.py

The game itself needs a public HTTPS address; Telegram does not open Mini Apps
over plain HTTP. Player links from the host panel can be sent in Telegram as
normal links or as web_app buttons.
"""
import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


def call(token, method, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=data,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=20) as response:
            result = json.load(response)
    except HTTPError as error:
        try:
            result = json.load(error)
        except ValueError:
            result = {"description": error.reason}
    except URLError as error:
        sys.exit(f"Telegram API недоступен: {error.reason}")
    if not result.get("ok"):
        sys.exit(f"Telegram API: {result.get('description', 'неизвестная ошибка')}")
    return result["result"]


def main():
    parser = argparse.ArgumentParser(description="Настроить кнопку меню Telegram-бота")
    parser.add_argument("--url", default=os.environ.get("TELEGRAM_PUBLIC_URL", ""),
                        help="Публичный HTTPS-адрес игры (или TELEGRAM_PUBLIC_URL)")
    parser.add_argument("--path", default="/", help="Путь Mini App, по умолчанию /")
    parser.add_argument("--text", default="Играть", help="Текст кнопки меню")
    args = parser.parse_args()

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        sys.exit("Задайте TELEGRAM_BOT_TOKEN.")
    if not args.url:
        sys.exit("Задайте TELEGRAM_PUBLIC_URL или --url.")
    if not 1 <= len(args.text) <= 64:
        sys.exit("Текст кнопки должен быть от 1 до 64 символов.")

    parsed = urlparse(args.url)
    local = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
        sys.exit("Для Telegram Mini App нужен HTTPS-адрес (кроме localhost).")
    app_url = urljoin(args.url.rstrip("/") + "/", args.path.lstrip("/"))

    bot = call(token, "getMe")
    call(token, "setChatMenuButton", {
        "menu_button": {
            "type": "web_app",
            "text": args.text,
            "web_app": {"url": app_url},
        }
    })
    username = bot.get("username", "")
    print(f"Бот: @{username}")
    print(f"Кнопка меню: {args.text} → {app_url}")
    if username:
        print(f"Прямая ссылка: https://t.me/{username}?startapp")


if __name__ == "__main__":
    main()
