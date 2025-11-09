import os
import hmac
import base64
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, Request, Response, Header
from fastapi.responses import JSONResponse

SHOPIFY_WEBHOOK_SECRET = os.getenv("SHOPIFY_WEBHOOK_SECRET", "")
ALLOWED_SHOP = os.getenv("ALLOWED_SHOP")
DB_PATH = os.getenv("DATABASE_URL", "sqlite:///./data.db")

if DB_PATH.startswith("sqlite:///"):
    SQLITE_FILE = DB_PATH.replace("sqlite:///", "")
else:
    SQLITE_FILE = "./data.db"

os.makedirs(os.path.dirname(SQLITE_FILE) or ".", exist_ok=True)

app = FastAPI(title="Shopify Webhooks (FastAPI)")

def get_db():
    conn = sqlite3.connect(SQLITE_FILE)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS deliveries (
            webhook_id TEXT PRIMARY KEY,
            topic TEXT,
            shop_domain TEXT,
            received_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT,
            shop_domain TEXT,
            payload_json TEXT,
            created_at TEXT
        )
    """)
    conn.commit()
    conn.close()

init_db()

def secure_compare(a: str, b: str) -> bool:
    try:
        return hmac.compare_digest(a, b)
    except Exception:
        return False

def valid_shopify_hmac(raw_body: bytes, hmac_header: Optional[str], secret: str) -> bool:
    if not hmac_header or not secret:
        return False
    digest = base64.b64encode(hmac.new(secret.encode(), raw_body, hashlib.sha256).digest()).decode()
    return secure_compare(digest, hmac_header)

def already_processed(webhook_id: Optional[str]) -> bool:
    if not webhook_id:
        return False
    conn = get_db()
    cur = conn.execute("SELECT webhook_id FROM deliveries WHERE webhook_id = ?", (webhook_id,))
    row = cur.fetchone()
    conn.close()
    return row is not None

def mark_processed(webhook_id: str, topic: str, shop_domain: str):
    conn = get_db()
    conn.execute(
        "INSERT OR IGNORE INTO deliveries (webhook_id, topic, shop_domain, received_at) VALUES (?, ?, ?, ?)",
        (webhook_id, topic or "", shop_domain or "", datetime.now(timezone.utc).isoformat())
    )
    conn.commit()
    conn.close()

def store_event(topic: str, shop_domain: str, payload: dict):
    conn = get_db()
    conn.execute(
        "INSERT INTO events (topic, shop_domain, payload_json, created_at) VALUES (?, ?, ?, ?)",
        (topic or "", shop_domain or "", json.dumps(payload, ensure_ascii=False), datetime.now(timezone.utc).isoformat())
    )
    conn.commit()
    conn.close()

def process_event(topic: str, payload: dict):
    if topic == "orders/create":
        order_number = payload.get("order_number")
        email = payload.get("email")
        print(f"[orders/create] order_number={order_number} email={email}")
    elif topic == "orders/updated":
        order_number = payload.get("order_number")
        financial_status = payload.get("financial_status")
        print(f"[orders/updated] order_number={order_number} financial_status={financial_status}")
    elif topic in ("fulfillments/create", "fulfillments/update"):
        print(f"[{topic}] recebido.")
    elif topic == "refunds/create":
        print("[refunds/create] recebido.")
    else:
        print(f"[{topic}] tópico não tratado explicitamente.")

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/webhooks/shopify")
async def shopify_webhook(
    request: Request,
    x_shopify_hmac_sha256: Optional[str] = Header(default=None),
    x_shopify_topic: Optional[str] = Header(default=None),
    x_shopify_webhook_id: Optional[str] = Header(default=None),
    x_shopify_shop_domain: Optional[str] = Header(default=None),
):
    raw = await request.body()

    if not valid_shopify_hmac(raw, x_shopify_hmac_sha256, SHOPIFY_WEBHOOK_SECRET):
        return Response(status_code=401)

    if ALLOWED_SHOP and x_shopify_shop_domain and (x_shopify_shop_domain != ALLOWED_SHOP):
        return Response(status_code=403)

    if x_shopify_webhook_id and already_processed(x_shopify_webhook_id):
        return Response(status_code=200)

    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        payload = {}

    topic = (x_shopify_topic or "").strip()
    shop = (x_shopify_shop_domain or "").strip()

    store_event(topic, shop, payload)

    if x_shopify_webhook_id:
        mark_processed(x_shopify_webhook_id, topic, shop)

    try:
        process_event(topic, payload)
    except Exception as e:
        print("Erro no processamento:", e)

    return Response(status_code=200)
