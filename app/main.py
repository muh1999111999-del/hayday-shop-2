"""خادم موقع كاتلوج Hay Day + استقبال الطلبات وإرسالها لتيليقرام."""

from __future__ import annotations

import json
import logging
import os
import secrets
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import catalog, stock, telegram
from .models import OrderCreate

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("hayday_shop")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
IMAGES_MANIFEST = STATIC_DIR / "images" / "products" / "manifest.json"

app = FastAPI(title="Hay Day Shop", docs_url=None, redoc_url=None)

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "levi-admin").strip()
_admin_token: str | None = None

_image_cache: tuple[float, dict[str, str]] | None = None


def product_images() -> dict[str, str]:
    """خريطة معرّف المنتج -> رابط صورته من manifest.json (تُحدَّث تلقائياً)."""
    global _image_cache
    try:
        mtime = IMAGES_MANIFEST.stat().st_mtime
    except OSError:
        return {}

    if _image_cache is None or _image_cache[0] != mtime:
        try:
            raw = json.loads(IMAGES_MANIFEST.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        images = {
            str(key): f"/static/images/products/{value}"
            for key, value in raw.items()
            if isinstance(value, str)
            and value
            and "/" not in value
            and "\\" not in value
        }
        _image_cache = (mtime, images)

    return _image_cache[1]

# حد بسيط لمنع الإغراق: 5 طلبات كل 10 دقائق لكل IP
_RATE_LIMIT = 5
_RATE_WINDOW = 600
_recent: dict[str, list[float]] = {}


def _rate_limited(ip: str) -> bool:
    now = time.monotonic()
    hits = [t for t in _recent.get(ip, []) if now - t < _RATE_WINDOW]
    hits.append(now)
    _recent[ip] = hits
    return len(hits) > _RATE_LIMIT


@app.get("/api/catalog")
def read_catalog() -> dict:
    images = product_images()
    stock_data = stock.load()
    products = []
    for product in catalog.PRODUCTS:
        product_id = product["id"]
        pack_size = catalog.pack_size_for(product)
        item_stock = stock_data.get(
            product_id, {"available": True, "quantity": 999}
        )
        available = bool(item_stock["available"]) and item_stock["quantity"] > 0
        products.append(
            {
                **product,
                "image": images.get(product_id, ""),
                "pack_size": pack_size,
                "available": available,
                "stock": item_stock["quantity"],
            }
        )
    return {
        "shop_name": os.getenv("SHOP_NAME", "Hay Day Shop"),
        "owner_contact": os.getenv("OWNER_CONTACT", ""),
        "contact_type": "telegram",
        "configured": telegram.is_configured(),
        "categories": catalog.CATEGORIES,
        "products": products,
    }


def _require_admin(request: Request) -> None:
    global _admin_token
    if not ADMIN_PASSWORD:
        raise HTTPException(status_code=503, detail="Admin password is not configured")
    auth = request.headers.get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if not _admin_token or not secrets.compare_digest(token, _admin_token):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.post("/api/admin/login")
async def admin_login(payload: dict) -> dict:
    global _admin_token
    password = str(payload.get("password", "")).strip()
    if not secrets.compare_digest(password, ADMIN_PASSWORD):
        raise HTTPException(status_code=401, detail="Incorrect password")
    _admin_token = secrets.token_urlsafe(24)
    return {"token": _admin_token}


@app.get("/api/admin/stock")
def admin_read_stock(request: Request) -> dict:
    _require_admin(request)
    return {"stock": stock.load()}


@app.post("/api/admin/stock")
async def admin_update_stock(payload: dict, request: Request) -> dict:
    _require_admin(request)
    items = payload.get("items")
    if not isinstance(items, list):
        raise HTTPException(status_code=422, detail="Invalid data format")
    clean: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        entry: dict = {"id": str(item.get("id", "")).strip()}
        if "available" in item:
            entry["available"] = item["available"]
        if "quantity" in item:
            entry["quantity"] = item["quantity"]
        clean.append(entry)
    try:
        return {"stock": stock.update(clean)}
    except RuntimeError as exc:
        logger.error("Stock update failed: %s", exc)
        raise HTTPException(status_code=502, detail="Could not save changes. Please try again.")


@app.post("/api/orders")
async def create_order(payload: OrderCreate, request: Request) -> dict:
    # مصيدة البوتات: الحقل المخفي لازم يبقى فاضي
    if payload.website:
        raise HTTPException(status_code=400, detail="Invalid order.")

    ip = request.client.host if request.client else "unknown"
    if _rate_limited(ip):
        raise HTTPException(
            status_code=429,
            detail="Too many orders. Please wait a bit and try again.",
        )

    # التحقق من يوزر تيليقرام (@username)
    contact = payload.contact.strip()
    if not (contact.startswith("@") and 4 <= len(contact) <= 33 and contact[1:].replace("_","").isalnum()):
        raise HTTPException(
            status_code=422,
            detail="Enter a valid Telegram username like @username",
        )

    # دمج العناصر المتكررة والتحقق من وجودها في الكاتلوج والمتوفر
    merged: dict[str, int] = {}
    for item in payload.items:
        if item.id not in catalog.PRODUCT_BY_ID:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown item: {item.id}",
            )
        merged[item.id] = min(999, merged.get(item.id, 0) + item.quantity)

    stock_data = stock.load()
    for product_id, quantity in merged.items():
        item_stock = stock_data.get(product_id, {"available": True, "quantity": 999})
        name = catalog.PRODUCT_BY_ID[product_id]["name"]
        if not item_stock["available"] or item_stock["quantity"] <= 0:
            raise HTTPException(status_code=422, detail=f"Currently unavailable: {name}")
        if quantity > item_stock["quantity"]:
            raise HTTPException(
                status_code=422,
                detail=f"Requested quantity for {name} exceeds available stock ({item_stock['quantity']} packs)",
            )

    order_id = "HD2-" + secrets.token_hex(3).upper()
    lines = []
    for product_id, quantity in merged.items():
        product = catalog.PRODUCT_BY_ID[product_id]
        pack_size = catalog.pack_size_for(product)
        pack_text = product.get("pack_label") or f"pack of {pack_size}"
        lines.append(
            (
                product["emoji"],
                f"{product['name']} ({pack_text})",
                quantity,
            )
        )
    message = telegram.format_order(
        order_id=order_id,
        name=payload.name,
        contact=contact,
        notes=payload.notes,
        items=lines,
    )

    if not telegram.is_configured():
        logger.error("Order %s rejected: Telegram is not configured", order_id)
        raise HTTPException(
            status_code=503,
            detail="Orders are not enabled right now. Please contact us directly.",
        )

    images = product_images()
    photo_items = [
        (
            catalog.PRODUCT_BY_ID[product_id]["emoji"],
            catalog.PRODUCT_BY_ID[product_id]["name"],
            quantity,
            images.get(product_id, ""),
        )
        for product_id, quantity in merged.items()
    ]

    try:
        # أرسل تفاصيل الطلب كنص دائماً، ثم أرفق صور المنتجات (إن وُجدت) بدون كابشن طويل.
        await telegram.send_message(message)
        if photo_items and any(img for _, _, _, img in photo_items):
            try:
                await telegram.send_order_photos(photo_items, caption="")
            except Exception:
                logger.exception("Photo send failed for %s (text already sent)", order_id)
    except telegram.TelegramError:
        raise HTTPException(
            status_code=502,
            detail="Could not send the order. Please try again in a moment.",
        )

    logger.info("Order %s received (%s items)", order_id, len(lines))
    return {"order_id": order_id, "items": len(lines)}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
