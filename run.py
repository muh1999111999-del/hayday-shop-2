"""تشغيل الموقع محلياً: python run.py"""

from __future__ import annotations

import os
import sys
import threading
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_dotenv(path: Path) -> None:
    """قراءة بسيطة لملف .env دون مكتبات إضافية."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    load_dotenv(BASE_DIR / ".env")

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8770"))
    url = f"http://{host}:{port}"

    if os.getenv("OPEN_BROWSER", "1") != "0":
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    print(f"Hay Day Shop يعمل على: {url}")
    if os.getenv("TELEGRAM_MOCK") == "1":
        print("وضع التجربة TELEGRAM_MOCK=1: الطلبات تُسجّل في الكونسول فقط.")
    elif not os.getenv("TELEGRAM_BOT_TOKEN"):
        print("تنبيه: TELEGRAM_BOT_TOKEN غير مضبوط — إرسال الطلبات متوقف.")

    import uvicorn

    uvicorn.run("app.main:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
