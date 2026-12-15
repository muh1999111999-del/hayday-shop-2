"""إرسال الطلبات إلى بوت تيليقرام.

التوكن ومعرف المحادثة يُقرآن من متغيرات البيئة فقط، ولا يظهران في الواجهة.
"""

from __future__ import annotations

import html
import logging
import os
from datetime import datetime, timezone

import httpx

logger = logging.getLogger("hayday_shop.telegram")


class TelegramNotConfigured(Exception):
    """لم يتم ضبط توكن البوت أو معرف المحادثة."""


class TelegramError(Exception):
    """فشل إرسال الرسالة إلى تيليقرام."""


def _config() -> tuple[str, str]:
    return (
        os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        os.getenv("TELEGRAM_CHAT_ID", "").strip(),
    )


def is_configured() -> bool:
    token, chat_id = _config()
    if os.getenv("TELEGRAM_MOCK", "") == "1":
        return True
    return bool(token and chat_id)


def format_order(
    order_id: str,
    name: str,
    contact: str,
    notes: str,
    items: list[tuple[str, str, int]],
) -> str:
    """تجهيز نص الرسالة. items = [(emoji, اسم المنتج, الكمية)]."""
    total_pieces = sum(quantity for _, _, quantity in items)
    contact_clean = contact.strip()
    contact_line = html.escape(contact_clean)
    # جعل يوزر التيليقرام رابطاً قابل للضغط
    if contact_clean.startswith("@") and len(contact_clean) > 1:
        uname = contact_clean[1:]
        contact_line = '<a href="https://t.me/{}">{}</a>'.format(
            html.escape(uname), html.escape(contact_clean)
        )
    lines = [
        "🛒 <b>New order</b> — <code>{}</code>".format(html.escape(order_id)),
        "",
        "👤 Name: {}".format(html.escape(name)),
        "💬 Telegram: {}".format(contact_line),
    ]
    if notes:
        lines.append("📝 Notes: {}".format(html.escape(notes)))

    lines += ["", "📦 <b>Items ({}):</b>".format(len(items))]
    for emoji, product_name, quantity in items:
        lines.append(
            "• {} {} × {}".format(emoji, html.escape(product_name), quantity)
        )

    lines += [
        "",
        "──────────",
        "🔢 Total packs: {}".format(total_pieces),
        "🕒 {}".format(
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        ),
    ]
    return "\n".join(lines)


async def send_message(text: str) -> None:
    """إرسال رسالة نصية إلى محادثة البوت."""
    if os.getenv("TELEGRAM_MOCK", "") == "1":
        logger.info("TELEGRAM_MOCK order:\n%s", text)
        return

    token, chat_id = _config()
    if not token or not chat_id:
        raise TelegramNotConfigured

    api_base = os.getenv("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
    url = f"{api_base}/bot{token}/sendMessage"

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                url,
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
    except httpx.HTTPError as exc:
        logger.error("Telegram request failed: %s", exc)
        raise TelegramError from exc

    if response.status_code != 200:
        logger.error(
            "Telegram rejected message (%s): %s",
            response.status_code,
            response.text[:500],
        )
        raise TelegramError


def _public_base() -> str:
    base = (os.getenv("PUBLIC_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
    return base


async def send_order_photos(
    items: list[tuple[str, str, int, str]],
    caption: str = "",
) -> None:
    """إرسال صور المنتجات المطلوبة كبوم صور. items = [(emoji, name, qty, image_path)]."""
    if os.getenv("TELEGRAM_MOCK", "") == "1":
        logger.info("TELEGRAM_MOCK photos: %s", [n for _, n, _, _ in items])
        return

    token, chat_id = _config()
    if not token or not chat_id:
        raise TelegramNotConfigured

    base = _public_base()
    if not base:
        return  # لا يوجد عنوان عام معروف — نتجاوز الصور بصمت

    # جهّز قائمة الوسائط (صور عامة فقط)
    media: list[dict[str, str]] = []
    for emoji, name, qty, image_path in items:
        if not image_path:
            continue
        photo_url = image_path if image_path.startswith("http") else (base + image_path)
        # تيليقرام يقبل JPG/PNG/WEBP عبر URL
        item = {"type": "photo", "media": photo_url, "caption": f"{emoji} {name} × {qty}"}
        media.append(item)

    if not media:
        return

    api_base = os.getenv("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")

    # أضف الكابشن الكامل على أول صورة فقط إن وُجد
    if caption:
        media[0]["caption"] = caption
        media[0]["parse_mode"] = "HTML"

    # تيليقرام يسمح حتى 10 عناصر لكل مجموعة
    chunks = [media[i:i + 10] for i in range(0, len(media), 10)]
    async with httpx.AsyncClient(timeout=30) as client:
        for idx, chunk in enumerate(chunks):
            # الكابشن الكامل على أول مجموعة فقط
            if idx > 0 and caption:
                # أزل الكابشن الكبير عن المجموعات التالية
                for m in chunk:
                    m.pop("parse_mode", None)
            try:
                if len(chunk) == 1:
                    one = chunk[0]
                    payload = {
                        "chat_id": chat_id,
                        "photo": one["media"],
                        "caption": one.get("caption", ""),
                    }
                    if one.get("parse_mode"):
                        payload["parse_mode"] = one["parse_mode"]
                    resp = await client.post(f"{api_base}/bot{token}/sendPhoto", json=payload)
                else:
                    resp = await client.post(
                        f"{api_base}/bot{token}/sendMediaGroup",
                        json={"chat_id": chat_id, "media": chunk},
                    )
            except httpx.HTTPError as exc:
                logger.error("Telegram photo send failed: %s", exc)
                return  # لا نفشل الطلب بسبب الصور

            if resp.status_code != 200:
                logger.error("Telegram photo rejected (%s): %s", resp.status_code, resp.text[:500])
                return
