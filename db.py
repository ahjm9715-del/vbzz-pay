import os
import sqlite3
import secrets
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

DB_PATH = os.getenv("DATABASE_PATH", "vbzz_pay.db")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        telegram_id INTEGER PRIMARY KEY,
        username TEXT DEFAULT '',
        first_name TEXT DEFAULT '',
        last_name TEXT DEFAULT '',
        photo_url TEXT DEFAULT '',
        group_id TEXT DEFAULT '',
        plan_name TEXT DEFAULT 'Free',
        plan_limit INTEGER DEFAULT 3100,
        requests_used INTEGER DEFAULT 0,
        max_keys INTEGER DEFAULT 2,
        is_banned INTEGER DEFAULT 0,
        lang TEXT DEFAULT 'km',
        created_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS api_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER NOT NULL,
        provider TEXT NOT NULL,
        product_name TEXT NOT NULL,
        account_ref TEXT NOT NULL,
        api_key TEXT UNIQUE NOT NULL,
        upstream_key TEXT DEFAULT '',
        bakong_token TEXT DEFAULT '',
        webhook_url TEXT DEFAULT '',
        tg_chat_id TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        FOREIGN KEY (telegram_id) REFERENCES users (telegram_id)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS payments (
        id TEXT PRIMARY KEY,
        upstream_id TEXT DEFAULT '',
        md5_hash TEXT DEFAULT '',
        telegram_id INTEGER NOT NULL,
        api_key_id INTEGER,
        provider TEXT NOT NULL,
        product_name TEXT NOT NULL,
        amount REAL NOT NULL,
        currency TEXT DEFAULT 'USD',
        status TEXT DEFAULT 'Pending',
        purpose TEXT DEFAULT 'api',
        plan_target TEXT DEFAULT '',
        qr_image TEXT DEFAULT '',
        qr_string TEXT DEFAULT '',
        aba_deeplink TEXT DEFAULT '',
        webhook_url TEXT DEFAULT '',
        group_notified INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        paid_at TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """)

    # Safe migrations for existing databases
    _ensure_column(conn, "api_keys", "upstream_key", "TEXT DEFAULT ''")
    _ensure_column(conn, "api_keys", "bakong_token", "TEXT DEFAULT ''")
    _ensure_column(conn, "payments", "md5_hash", "TEXT DEFAULT ''")
    _ensure_column(conn, "users", "lang", "TEXT DEFAULT 'km'")

    defaults = {
        "site_name": os.getenv("SITE_NAME", "VBZZ PAY"),
        "site_avatar": "",
        "upstream_base_url": os.getenv("UPSTREAM_BASE_URL", "https://khqrpay.site"),
        "upstream_aba_key": os.getenv("KHQRPAY_ABA_KEY", ""),
        "upstream_bakong_key": os.getenv("KHQRPAY_BAKONG_KEY", ""),
        "webhook_secret": os.getenv("WEBHOOK_SECRET", ""),
    }
    for k, v in defaults.items():
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    conn.commit()
    conn.close()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_setting(key: str, default: str = "") -> str:
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    conn = get_conn()
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()
    conn.close()


def upsert_user(
    telegram_id: int,
    username: str = "",
    first_name: str = "",
    last_name: str = "",
    photo_url: str = "",
) -> Dict[str, Any]:
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)).fetchone()
    if row is None:
        conn.execute(
            """INSERT INTO users (telegram_id, username, first_name, last_name, photo_url, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (telegram_id, username or "", first_name or "", last_name or "", photo_url or "", now_iso()),
        )
    else:
        conn.execute(
            """UPDATE users SET username = ?, first_name = ?, last_name = ?,
               photo_url = CASE WHEN ? != '' THEN ? ELSE photo_url END
               WHERE telegram_id = ?""",
            (username or "", first_name or "", last_name or "", photo_url or "", photo_url or "", telegram_id),
        )
    conn.commit()
    out = dict(conn.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)).fetchone())
    conn.close()
    return out


def get_user(telegram_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_all_users() -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def set_user_group(telegram_id: int, group_id: str) -> None:
    conn = get_conn()
    conn.execute("UPDATE users SET group_id = ? WHERE telegram_id = ?", (group_id.strip(), telegram_id))
    conn.commit()
    conn.close()


def set_user_banned(telegram_id: int, banned: bool) -> bool:
    conn = get_conn()
    cur = conn.execute("UPDATE users SET is_banned = ? WHERE telegram_id = ?", (1 if banned else 0, telegram_id))
    conn.commit()
    changed = cur.rowcount > 0
    conn.close()
    return changed


def activate_user_plan(telegram_id: int, plan_name: str) -> None:
    plans = {
        "Free": (3100, 2),
        "Starter": (300000, 5),
        "Pro": (3000000, 20),
        "Scale": (30000000, 50),
        "Unlimited": (-1, 100),
    }
    req_limit, max_keys = plans.get(plan_name, (300000, 5))
    conn = get_conn()
    conn.execute(
        "UPDATE users SET plan_name = ?, plan_limit = ?, max_keys = ?, requests_used = 0 WHERE telegram_id = ?",
        (plan_name, req_limit, max_keys, telegram_id),
    )
    conn.commit()
    conn.close()


def generate_api_key() -> str:
    return "VB_live_" + secrets.token_urlsafe(36)


def mask_secret(val: str) -> str:
    v = (val or "").strip()
    if not v:
        return ""
    if len(v) <= 8:
        return "****"
    return v[:4] + "…" + v[-4:]


def serialize_key_safe(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "telegram_id": row["telegram_id"],
        "provider": row["provider"],
        "product_name": row["product_name"],
        "account_ref": row["account_ref"],
        "api_key": row["api_key"],
        "has_upstream_key": bool((row.get("upstream_key") or "").strip()),
        "upstream_key_masked": mask_secret(row.get("upstream_key", "")),
        "has_bakong_token": bool((row.get("bakong_token") or "").strip()),
        "bakong_token_masked": mask_secret(row.get("bakong_token", "")),
        "webhook_url": row.get("webhook_url", ""),
        "tg_chat_id": row.get("tg_chat_id", ""),
        "created_at": row["created_at"],
    }


def create_api_key(
    telegram_id: int,
    provider: str,
    product_name: str,
    account_ref: str,
    upstream_key: str = "",
    bakong_token: str = "",
    webhook_url: str = "",
    tg_chat_id: str = "",
) -> Dict[str, Any]:
    api_key = generate_api_key()
    conn = get_conn()
    cur = conn.execute(
        """INSERT INTO api_keys (
               telegram_id, provider, product_name, account_ref, api_key,
               upstream_key, bakong_token, webhook_url, tg_chat_id, created_at
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            telegram_id, provider, product_name, account_ref, api_key,
            upstream_key.strip(), bakong_token.strip(), webhook_url.strip(), tg_chat_id.strip(), now_iso(),
        ),
    )
    conn.commit()
    row = dict(conn.execute("SELECT * FROM api_keys WHERE id = ?", (cur.lastrowid,)).fetchone())
    conn.close()
    return row


def get_user_api_keys(telegram_id: int) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM api_keys WHERE telegram_id = ? ORDER BY id DESC",
        (telegram_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_api_key_by_id(key_id: int) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute("SELECT * FROM api_keys WHERE id = ?", (key_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_api_key_row(api_key: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute("SELECT * FROM api_keys WHERE api_key = ?", (api_key,)).fetchone()
    conn.close()
    return dict(row) if row else None


def delete_api_key(telegram_id: int, key_id: int) -> bool:
    conn = get_conn()
    cur = conn.execute("DELETE FROM api_keys WHERE id = ? AND telegram_id = ?", (key_id, telegram_id))
    conn.commit()
    ok = cur.rowcount > 0
    conn.close()
    return ok


def increment_user_requests(telegram_id: int) -> None:
    conn = get_conn()
    conn.execute("UPDATE users SET requests_used = requests_used + 1 WHERE telegram_id = ?", (telegram_id,))
    conn.commit()
    conn.close()


def make_vb_payment_id() -> str:
    digits = "".join(str(secrets.randbelow(10)) for _ in range(12))
    return "VB" + digits


def create_payment_record(data: Dict[str, Any]) -> Dict[str, Any]:
    conn = get_conn()
    conn.execute(
        """INSERT INTO payments (
            id, upstream_id, md5_hash, telegram_id, api_key_id, provider, product_name,
            amount, currency, status, purpose, plan_target, qr_image, qr_string,
            aba_deeplink, webhook_url, group_notified, created_at, paid_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, '')""",
        (
            data["id"],
            data.get("upstream_id", ""),
            data.get("md5_hash", ""),
            data["telegram_id"],
            data.get("api_key_id"),
            data["provider"],
            data["product_name"],
            float(data["amount"]),
            data.get("currency", "USD"),
            data.get("status", "Pending"),
            data.get("purpose", "api"),
            data.get("plan_target", ""),
            data.get("qr_image", ""),
            data.get("qr_string", ""),
            data.get("aba_deeplink", ""),
            data.get("webhook_url", ""),
            now_iso(),
        ),
    )
    conn.commit()
    row = dict(conn.execute("SELECT * FROM payments WHERE id = ?", (data["id"],)).fetchone())
    conn.close()
    return row


def get_payment(payment_id: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM payments WHERE id = ? OR upstream_id = ?",
        (payment_id, payment_id),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_payments(telegram_id: int, limit: int = 30) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM payments WHERE telegram_id = ? ORDER BY created_at DESC LIMIT ?",
        (telegram_id, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_payment_status(payment_id: str, status: str) -> Optional[Dict[str, Any]]:
    conn = get_conn()
    paid_at = now_iso() if status == "Paid" else ""
    conn.execute(
        "UPDATE payments SET status = ?, paid_at = CASE WHEN ? != '' THEN ? ELSE paid_at END WHERE id = ? OR upstream_id = ?",
        (status, paid_at, paid_at, payment_id, payment_id),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM payments WHERE id = ? OR upstream_id = ?",
        (payment_id, payment_id),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def mark_group_notified(payment_id: str) -> None:
    conn = get_conn()
    conn.execute("UPDATE payments SET group_notified = 1 WHERE id = ?", (payment_id,))
    conn.commit()
    conn.close()


def get_stats() -> Dict[str, Any]:
    conn = get_conn()
    total_users = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
    banned_users = conn.execute("SELECT COUNT(*) c FROM users WHERE is_banned = 1").fetchone()["c"]
    total_keys = conn.execute("SELECT COUNT(*) c FROM api_keys").fetchone()["c"]
    total_payments = conn.execute("SELECT COUNT(*) c FROM payments").fetchone()["c"]
    paid_payments = conn.execute("SELECT COUNT(*) c FROM payments WHERE status = 'Paid'").fetchone()["c"]
    paid_volume = conn.execute("SELECT COALESCE(SUM(amount), 0) s FROM payments WHERE status = 'Paid' AND currency = 'USD'").fetchone()["s"]
    conn.close()
    return {
        "total_users": total_users,
        "banned_users": banned_users,
        "total_keys": total_keys,
        "total_payments": total_payments,
        "paid_payments": paid_payments,
        "paid_volume_usd": round(float(paid_volume), 2),
    }


DEFAULT_MAINTENANCE_MSG = "🚨 វេបសាយកំពង់ស្ថិតក្នុងការអាប់គ្រេតបន្ថែមសូមកុំទាន់ប្រើប្រាស់រង់ចាំគ្រុមការងាយើងអាប់គ្រេតរួចរយះពេល 3-6 ថ្ងៃ"

DEFAULT_PLAN_PRICES = {
    "Starter": {"month": 1.00, "year": 10.00, "lifetime": 29.00},
    "Pro": {"month": 2.50, "year": 25.00, "lifetime": 69.00},
    "Scale": {"month": 5.00, "year": 50.00, "lifetime": 149.00},
    "Unlimited": {"month": 9.99, "year": 99.00, "lifetime": 299.00},
}


def get_plan_prices() -> Dict[str, Dict[str, float]]:
    import json
    raw = get_setting("plan_prices_json", "")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return DEFAULT_PLAN_PRICES


def set_plan_price(plan_name: str, monthly_price: float) -> Dict[str, Dict[str, float]]:
    import json
    prices = get_plan_prices()
    if plan_name in prices:
        prices[plan_name]["month"] = round(float(monthly_price), 2)
    else:
        prices[plan_name] = {"month": round(float(monthly_price), 2), "year": round(float(monthly_price) * 10, 2), "lifetime": round(float(monthly_price) * 29, 2)}
    set_setting("plan_prices_json", json.dumps(prices))
    return prices


def reset_user_plan(telegram_id: int) -> bool:
    conn = get_conn()
    cur = conn.execute(
        "UPDATE users SET plan_name = 'Free', plan_limit = 3100, max_keys = 2, requests_used = 0 WHERE telegram_id = ?",
        (telegram_id,),
    )
    conn.commit()
    ok = cur.rowcount > 0
    conn.close()
    return ok


VALID_LANGS = ("km", "en", "zh")


def normalize_lang(lang: str) -> str:
    l = (lang or "").strip().lower()
    if l in VALID_LANGS:
        return l
    if l.startswith("en"):
        return "en"
    if l.startswith("zh") or "cn" in l:
        return "zh"
    return "km"


def get_user_lang(telegram_id: int) -> str:
    u = get_user(telegram_id)
    if u and u.get("lang") in VALID_LANGS:
        return u["lang"]
    return normalize_lang(get_setting("default_lang", "km"))


def set_user_lang(telegram_id: int, lang: str) -> str:
    nl = normalize_lang(lang)
    conn = get_conn()
    conn.execute("UPDATE users SET lang = ? WHERE telegram_id = ?", (nl, telegram_id))
    conn.commit()
    conn.close()
    return nl
