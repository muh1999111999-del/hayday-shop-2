"""Stock/availability storage for the Hay Day shop.

without env vars: local ``app/stock.json`` (development).
with STOCK_REPO + STOCK_GITHUB_TOKEN: GitHub Contents API (persistent on Render).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import threading
import time
from pathlib import Path

import httpx

from . import catalog

BASE_DIR = Path(__file__).resolve().parent
STOCK_FILE = BASE_DIR / "stock.json"

GITHUB_REPO = os.getenv("STOCK_REPO", "").strip()
GITHUB_TOKEN = os.getenv("STOCK_GITHUB_TOKEN", "").strip()
GITHUB_PATH = os.getenv("STOCK_GITHUB_PATH", "app/stock.json").strip()
CACHE_SECONDS = 10

logger = logging.getLogger("hayday_shop.stock")

_LOCK = threading.Lock()
_cache: tuple[float, dict[str, dict]] | None = None


def _use_github() -> bool:
    return bool(GITHUB_REPO and GITHUB_TOKEN)


def _defaults() -> dict[str, dict]:
    return {
        product["id"]: {"available": True, "quantity": 999}
        for product in catalog.PRODUCTS
    }


def _normalize(raw: object) -> dict[str, dict]:
    data = _defaults()
    if not isinstance(raw, dict):
        return data

    for product_id, current in data.items():
        value = raw.get(product_id)
        if not isinstance(value, dict):
            continue
        available = value.get("available", current["available"])
        quantity = value.get("quantity", current["quantity"])
        if isinstance(available, bool):
            current["available"] = available
        elif isinstance(available, int):
            current["available"] = bool(available)
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            quantity = 0
        current["quantity"] = max(0, min(999999, quantity))
    return data


def _read_local() -> dict[str, dict]:
    try:
        return _normalize(json.loads(STOCK_FILE.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError):
        return _defaults()


def _github_url() -> str:
    return (
        "https://api.github.com/repos/"
        f"{GITHUB_REPO}/contents/{GITHUB_PATH}"
    )


def _github_get() -> tuple[dict[str, dict], str | None]:
    """Return (stock, file sha). sha is None when the file does not exist yet."""
    with httpx.Client(timeout=12) as client:
        response = client.get(
            _github_url(),
            headers={
                "Authorization": f"Bearer {GITHUB_TOKEN}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            params={"ref": "main"},
        )

    if response.status_code == 404:
        return _defaults(), None
    if response.status_code != 200:
        raise RuntimeError(
            f"GitHub stock read failed ({response.status_code})"
        )

    payload = response.json()
    content = base64.b64decode(payload.get("content", "")).decode("utf-8-sig")
    return _normalize(json.loads(content)), payload.get("sha")


def _github_save(data: dict[str, dict]) -> None:
    _, sha = _github_get()
    content = base64.b64encode(
        json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    ).decode("ascii")

    body: dict[str, object] = {
        "message": "Update shop availability via admin panel",
        "content": content,
        "branch": "main",
    }
    if sha:
        body["sha"] = sha

    with httpx.Client(timeout=12) as client:
        response = client.put(
            _github_url(),
            headers={
                "Authorization": f"Bearer {GITHUB_TOKEN}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json=body,
        )
    if response.status_code not in (200, 201):
        raise RuntimeError(
            f"GitHub stock write failed ({response.status_code}): "
            f"{response.text[:200]}"
        )


def load() -> dict[str, dict]:
    global _cache
    with _LOCK:
        if _use_github():
            now = time.monotonic()
            if _cache and now - _cache[0] < CACHE_SECONDS:
                return json.loads(json.dumps(_cache[1]))
            try:
                data, _ = _github_get()
            except Exception:
                logger.exception("Could not read stock from GitHub; using cache/local")
                return _cache[1] if _cache else _read_local()
            _cache = (now, json.loads(json.dumps(data)))
            return data
        return _read_local()


def _apply_updates(data: dict[str, dict], items: list[dict]) -> dict[str, dict]:
    for item in items:
        product_id = str(item.get("id", "")).strip()
        if product_id not in data:
            continue
        if "available" in item:
            available = item["available"]
            if isinstance(available, bool):
                data[product_id]["available"] = available
            elif isinstance(available, int):
                data[product_id]["available"] = bool(available)
        if "quantity" in item:
            try:
                quantity = int(item["quantity"])
            except (TypeError, ValueError):
                continue
            data[product_id]["quantity"] = max(0, min(999999, quantity))
    return data


def update(items: list[dict]) -> dict[str, dict]:
    global _cache
    with _LOCK:
        if _use_github():
            data, _ = _github_get()
            data = _apply_updates(data, items)
            _github_save(data)
            _cache = (time.monotonic(), json.loads(json.dumps(data)))
            return data

        data = _read_local()
        data = _apply_updates(data, items)
        STOCK_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return data
