import base64
import hashlib
import hmac
import json
import asyncio
import contextlib
import logging
import os
import time
from pathlib import Path
from typing import Optional, Dict, Any

import httpx
from fastapi import FastAPI, Request, HTTPException, Depends
from urllib.parse import quote
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
import khqr_client

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
BOT_USERNAME = os.getenv("BOT_USERNAME", "VBZzPaybot").strip().lstrip("@")
def _parse_admin_ids() -> set[int]:
    raw = (
        os.getenv("ADMIN_ID", "")
        + ","
        + os.getenv("ADMIN_IDS", "")
        + ","
        + os.getenv("admin_id", "")
    )
    ids: set[int] = set()
    for part in raw.replace(";", ",").replace(" ", ",").split(","):
        p = part.strip()
        if p.isdigit():
            ids.add(int(p))
    return ids


ADMIN_IDS = _parse_admin_ids()
ADMIN_ID = next(iter(ADMIN_IDS), 0)


def is_admin_id(tid: int) -> bool:
    return int(tid) in _parse_admin_ids()
SESSION_SECRET = os.getenv("SESSION_SECRET", "") or (BOT_TOKEN + "_vbzz_session")
PUBLIC_BASE_URL = (os.getenv("PUBLIC_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "https://vbzz-pay.onrender.com").rstrip("/")

BASE_DIR = Path(__file__).parent
PUBLIC_DIR = BASE_DIR / "public"
OPENAPI_FILE = BASE_DIR / "khqrpay_aba_openapi.json"

db.init_db()
log = logging.getLogger("vbzz_pay")
_bot_task: Optional[asyncio.Task] = None
_bot_mode: str = "stopped"
_bot_error: str = ""
_tg_bot_module = None


async def _init_telegram_bot() -> None:
    global _bot_mode, _bot_error, _tg_bot_module
    if not BOT_TOKEN:
        _bot_mode = "missing_token"
        return
    try:
        import bot as tg_bot
        from aiogram import Bot
        if tg_bot.bot is None:
            tg_bot.bot = Bot(token=BOT_TOKEN)
        _tg_bot_module = tg_bot
        await tg_bot.setup_commands(tg_bot.bot)
        webhook_url = f"{PUBLIC_BASE_URL}/api/telegram/webhook"
        await tg_bot.bot.set_webhook(url=webhook_url, drop_pending_updates=True)
        _bot_mode = f"webhook:{webhook_url}"
        log.info("Telegram bot webhook set to %s", webhook_url)
    except Exception as e:
        _bot_mode = "error"
        _bot_error = str(e)
        log.exception("Telegram bot webhook init failed: %s", e)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    await _init_telegram_bot()
    yield


app = FastAPI(title="VBZZ PAY Multi-Merchant API", version="2.1.0", lifespan=lifespan)

if PUBLIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(PUBLIC_DIR)), name="static")


# -------------------- Auth Helpers --------------------
def verify_telegram_login(data: Dict[str, Any]) -> bool:
    """Real Telegram Login Widget HMAC-SHA256 verification."""
    if not BOT_TOKEN:
        return False
    received_hash = str(data.get("hash", "")).strip()
    if not received_hash:
        return False

    auth_date = int(data.get("auth_date", 0) or 0)
    if auth_date <= 0 or (time.time() - auth_date) > 86400:
        return False

    items = [f"{k}={v}" for k, v in sorted(data.items()) if k != "hash" and v is not None and v != ""]
    data_check_string = "\n".join(items)
    secret_key = hashlib.sha256(BOT_TOKEN.encode("utf-8")).digest()
    calc_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(calc_hash.lower(), received_hash.lower())


def sign_session(telegram_id: int) -> str:
    payload = {"tid": telegram_id, "iat": int(time.time()), "exp": int(time.time()) + 7 * 86400}
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8").rstrip("=")
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session(token: str) -> Optional[int]:
    if not token or "." not in token:
        return None
    raw, sig = token.split(".", 1)
    expected = hmac.new(SESSION_SECRET.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.lower(), sig.lower()):
        return None
    padded = raw + "=" * (-len(raw) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < time.time():
        return None
    return int(payload["tid"])


def get_current_user(request: Request) -> Dict[str, Any]:
    token = request.cookies.get("vbzz_session", "")
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:].strip()
    tid = verify_session(token)
    if not tid:
        raise HTTPException(status_code=401, detail={"ok": False, "code": 1, "error": "unauthorized", "msg": "សូម Login ជាមួយ Telegram ជាមុនសិន"})
    user = db.get_user(tid)
    if not user:
        raise HTTPException(status_code=401, detail={"ok": False, "code": 1, "error": "unauthorized", "msg": "រកមិនឃើញគណនី"})
    if user.get("is_banned"):
        raise HTTPException(status_code=403, detail={"ok": False, "code": 1, "error": "banned", "msg": "គណនីរបស់អ្នកត្រូវបានបិទ (Banned)"})
    return user


def require_admin(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if not is_admin_id(int(user["telegram_id"])):
        raise HTTPException(status_code=403, detail={"ok": False, "code": 1, "error": "forbidden", "msg": "សម្រាប់តែ Admin ប៉ុណ្ណោះ"})
    return user


def resolve_api_key_owner(request: Request) -> Optional[Dict[str, Any]]:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    raw_key = auth[7:].strip()
    if raw_key.startswith("VB_live_"):
        return db.get_api_key_row(raw_key)
    return None


# -------------------- Telegram Notifier --------------------
async def tg_send_message(chat_id: str, text: str) -> bool:
    if not BOT_TOKEN or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    async with httpx.AsyncClient(timeout=12.0) as client:
        try:
            r = await client.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"})
            return r.status_code == 200
        except Exception:
            return False


async def notify_group_receipt(payment: Dict[str, Any]) -> None:
    if payment.get("group_notified"):
        return
    owner = db.get_user(int(payment["telegram_id"]))
    if not owner:
        return
    target_chat = (owner.get("group_id") or "").strip()
    if not target_chat:
        return

    text = (
        f"🧾 <b>វិក្កយប័ត្របង់ប្រាក់ជោគជ័យ (PAID)</b>\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"• <b>Payment ID:</b> <code>{payment['id']}</code>\n"
        f"• <b>Product:</b> {payment['product_name']}\n"
        f"• <b>Provider:</b> {payment['provider'].upper()}\n"
        f"• <b>Amount:</b> <b>{float(payment['amount']):.2f} {payment['currency']}</b>\n"
        f"• <b>Status:</b> ✅ Paid\n"
        f"• <b>Time:</b> {payment.get('paid_at') or db.now_iso()}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"Powered by {db.get_setting('site_name', 'VBZZ PAY')}"
    )
    ok = await tg_send_message(target_chat, text)
    if ok:
        db.mark_group_notified(payment["id"])


async def finalize_paid_payment(payment: Dict[str, Any]) -> None:
    if payment.get("purpose") == "plan" and payment.get("plan_target"):
        db.activate_user_plan(int(payment["telegram_id"]), payment["plan_target"])
    await notify_group_receipt(payment)


# -------------------- Public / Frontend Routes --------------------
@app.get("/")
async def index():
    f = PUBLIC_DIR / "index.html"
    return FileResponse(str(f if f.exists() else BASE_DIR / "index.html"))


@app.get("/health")
async def health():
    return {
        "ok": True,
        "code": 0,
        "msg": "success",
        "service": db.get_setting("site_name", "VBZZ PAY"),
        "mode": "multi_merchant",
        "bot_username": BOT_USERNAME,
        "telegram_auth_ready": bool(BOT_TOKEN),
        "admin_configured": len(_parse_admin_ids()) > 0,
        "bot_mode": _bot_mode,
        "bot_error": _bot_error,
        "bot_running": _bot_mode.startswith("webhook:"),
        "aba_configured": bool(db.get_setting("upstream_aba_key", "").strip()),
        "bakong_configured": bool(db.get_setting("upstream_bakong_key", "").strip()),
    }


@app.get("/api/public/config")
async def public_config():
    return {
        "ok": True,
        "site_name": db.get_setting("site_name", "VBZz PAY"),
        "site_avatar": db.get_setting("site_avatar", ""),
        "site_theme": db.get_setting("site_theme", "green"),
        "default_lang": db.get_setting("default_lang", "km"),
        "maintenance_mode": db.get_setting("maintenance_mode", "0") == "1",
        "maintenance_message": db.get_setting("maintenance_message", db.DEFAULT_MAINTENANCE_MSG),
        "plan_prices": db.get_plan_prices(),
        "bot_username": BOT_USERNAME,
        "telegram_auth_ready": bool(BOT_TOKEN),
        "aba_configured": bool(db.get_setting("upstream_aba_key", "").strip()),
        "bakong_configured": bool(db.get_setting("upstream_bakong_key", "").strip()),
    }


@app.get("/openapi.json")
async def get_openapi_json():
    if OPENAPI_FILE.exists():
        return FileResponse(str(OPENAPI_FILE), media_type="application/json", filename="khqrpay_aba_openapi.json")
    return app.openapi()


# -------------------- Telegram Login --------------------
@app.post("/api/auth/telegram")
async def auth_telegram(request: Request):
    if not BOT_TOKEN:
        return JSONResponse(
            status_code=503,
            content={"ok": False, "code": 1, "error": "bot_token_missing", "msg": "Server មិនទាន់បានកំណត់ BOT_TOKEN នៅឡើយទេ។"},
        )
    data = await request.json()
    if not verify_telegram_login(data):
        return JSONResponse(
            status_code=401,
            content={"ok": False, "code": 1, "error": "invalid_telegram_auth", "msg": "Telegram Login Signature មិនត្រឹមត្រូវ ឬផុតកំណត់។"},
        )
    tid = int(data["id"])
    user = db.upsert_user(
        telegram_id=tid,
        username=data.get("username", ""),
        first_name=data.get("first_name", ""),
        last_name=data.get("last_name", ""),
        photo_url=data.get("photo_url", ""),
    )
    if user.get("is_banned"):
        return JSONResponse(status_code=403, content={"ok": False, "code": 1, "error": "banned", "msg": "គណនីរបស់អ្នកត្រូវបានបេន។"})

    token = sign_session(tid)
    resp = JSONResponse(content={"ok": True, "token": token, "user": user, "is_admin": is_admin_id(tid)})
    resp.set_cookie("vbzz_session", token, httponly=True, samesite="lax", max_age=7 * 86400)
    return resp


@app.post("/api/auth/logout")
async def auth_logout():
    resp = JSONResponse(content={"ok": True})
    resp.delete_cookie("vbzz_session")
    return resp


@app.get("/api/me")
async def api_me(user: Dict[str, Any] = Depends(get_current_user)):
    tid = int(user["telegram_id"])
    return {
        "ok": True,
        "user": user,
        "is_admin": is_admin_id(tid),
        "lang": db.get_user_lang(tid),
        "your_telegram_id": tid,
        "admin_configured": len(_parse_admin_ids()) > 0,
        "keys": [db.serialize_key_safe(k) for k in db.get_user_api_keys(tid)],
        "payments": db.get_user_payments(tid, limit=50),
        "aba_configured": bool(db.get_setting("upstream_aba_key", "").strip()),
        "bakong_configured": bool(db.get_setting("upstream_bakong_key", "").strip()),
    }


class LangBody(BaseModel):
    lang: str


@app.post("/api/me/lang")
async def api_set_me_lang(body: LangBody, user: Dict[str, Any] = Depends(get_current_user)):
    nl = db.set_user_lang(int(user["telegram_id"]), body.lang)
    return {"ok": True, "lang": nl}

# -------------------- Multi-Merchant API Keys --------------------
class CreateKeyBody(BaseModel):
    provider: str
    product_name: str
    account_ref: str
    upstream_key: str = ""
    bakong_token: str = ""
    webhook_url: str = ""
    tg_chat_id: str = ""


@app.post("/api/keys")
async def api_create_key(body: CreateKeyBody, user: Dict[str, Any] = Depends(get_current_user)):
    provider = body.provider.lower().strip()
    if provider not in ("aba", "bakong"):
        raise HTTPException(status_code=400, detail={"ok": False, "error": "invalid_provider", "msg": "Provider ត្រូវតែជា aba ឬ bakong"})
    existing = db.get_user_api_keys(int(user["telegram_id"]))
    if len(existing) >= int(user.get("max_keys", 2)):
        raise HTTPException(status_code=403, detail={"ok": False, "error": "key_limit_reached", "msg": "អ្នកបានប្រើចំនួន API Keys អស់កំណត់ហើយ។ សូមទិញកញ្ចប់បន្ថែម!"})
    row = db.create_api_key(
        telegram_id=int(user["telegram_id"]),
        provider=provider,
        product_name=body.product_name.strip()[:25],
        account_ref=body.account_ref.strip(),
        upstream_key=body.upstream_key.strip(),
        bakong_token=body.bakong_token.strip(),
        webhook_url=body.webhook_url.strip(),
        tg_chat_id=body.tg_chat_id.strip(),
    )
    return {"ok": True, "key": db.serialize_key_safe(row)}


@app.delete("/api/keys/{key_id}")
async def api_delete_key(key_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    ok = db.delete_api_key(int(user["telegram_id"]), key_id)
    if not ok:
        raise HTTPException(status_code=404, detail={"ok": False, "error": "not_found"})
    return {"ok": True}


class GroupBody(BaseModel):
    group_id: str


@app.post("/api/me/group")
async def api_set_group(body: GroupBody, user: Dict[str, Any] = Depends(get_current_user)):
    db.set_user_group(int(user["telegram_id"]), body.group_id)
    return {"ok": True, "group_id": body.group_id.strip()}


# -------------------- Payment Creation & Checking (Multi-Merchant!) --------------------
async def _handle_create_qr(provider: str, request: Request) -> JSONResponse:
    if db.get_setting("maintenance_mode", "0") == "1":
        return JSONResponse(status_code=503, content={"ok": False, "code": 1, "error": "maintenance", "msg": db.get_setting("maintenance_message", db.DEFAULT_MAINTENANCE_MSG)})
    body = await request.json()
    purpose = str(body.get("purpose", "api"))

    # 1. Resolve merchant key owner (Bearer VB_live_... OR logged-in session)
    key_row = resolve_api_key_owner(request)
    if key_row:
        owner = db.get_user(int(key_row["telegram_id"]))
        if not owner or owner.get("is_banned"):
            return JSONResponse(status_code=403, content={"ok": False, "code": 1, "error": "unauthorized", "msg": "Key owner banned/invalid"})
    else:
        owner = get_current_user(request)
        key_id = body.get("key_id")
        if key_id:
            candidate = db.get_api_key_by_id(int(key_id))
            if candidate and int(candidate["telegram_id"]) == int(owner["telegram_id"]):
                key_row = candidate

    amount = float(body.get("amount", 0) or 0)
    if str(body.get("purpose", "api")) == "plan" and body.get("plan_target"):
        pprices = db.get_plan_prices()
        pt = str(body.get("plan_target"))
        if pt in pprices:
            amount = float(pprices[pt]["month"])
    if amount < 0.01 or amount > 10000:
        return JSONResponse(
            status_code=400,
            content={"ok": False, "code": 1, "error": "invalid_amount", "msg": "Amount must be between 0.01 and 10000."},
        )

    plan_limit = int(owner.get("plan_limit", 3100))
    if plan_limit >= 0 and int(owner.get("requests_used", 0)) >= plan_limit:
        return JSONResponse(
            status_code=429,
            content={"ok": False, "code": 1, "error": "monthly_request_limit_reached", "msg": "អស់កូតាស្នើសុំប្រចាំខែហើយ។ សូមទិញកញ្ចប់បន្ថែម!"},
        )

    currency = str(body.get("currency", "USD")).upper()
    product_name = str(body.get("product_name") or (key_row["product_name"] if key_row else db.get_setting("site_name", "VBZZ PAY")))[:25]
    plan_target = str(body.get("plan_target", ""))
    webhook_url = str(body.get("webhook") or body.get("webhook_url") or (key_row["webhook_url"] if key_row else ""))
    idempotency_key = request.headers.get("Idempotency-Key") or db.make_vb_payment_id()

    # CRITICAL:
    # - Buying a VBZZ PAY plan (purpose == "plan") uses the ADMIN's platform key.
    # - Merchant API calls (purpose == "api" with a selected key_row) use THAT USER's own upstream_key!
    use_custom_key = None
    strict_custom = False
    if purpose != "plan" and key_row is not None:
        use_custom_key = (key_row.get("upstream_key") or "").strip()
        strict_custom = True

    try:
        upstream = await khqr_client.create_upstream_qr(
            provider=provider,
            amount=amount,
            currency=currency,
            webhook_url=f"{PUBLIC_BASE_URL}/api/v1/webhook/khqrpay",
            idempotency_key=idempotency_key,
            custom_api_key=use_custom_key,
            strict_custom_only=strict_custom,
        )
    except khqr_client.ApiNotConfiguredError as e:
        return JSONResponse(
            status_code=503,
            content={"ok": False, "code": 1, "error": "api_not_configured", "msg": str(e)},
        )

    if not upstream.get("ok"):
        return JSONResponse(
            status_code=int(upstream.get("_http_status", 502) or 502),
            content={
                "ok": False,
                "code": 1,
                "error": upstream.get("error", "upstream_error"),
                "msg": upstream.get("msg", "Failed to create QR"),
            },
        )

    vb_id = db.make_vb_payment_id()
    record = db.create_payment_record({
        "id": vb_id,
        "upstream_id": str(upstream.get("id", "")),
        "md5_hash": str(upstream.get("md5", "")),
        "telegram_id": int(owner["telegram_id"]),
        "api_key_id": key_row["id"] if key_row else None,
        "provider": provider,
        "product_name": product_name,
        "amount": amount,
        "currency": currency,
        "status": "Pending",
        "purpose": purpose,
        "plan_target": plan_target,
        "qr_image": upstream.get("qr_image", ""),
        "qr_string": upstream.get("qr", ""),
        "aba_deeplink": upstream.get("aba_deeplink", ""),
        "webhook_url": webhook_url,
    })
    db.increment_user_requests(int(owner["telegram_id"]))

    return JSONResponse(
        content={
            "ok": True,
            "code": 0,
            "msg": "success",
            "id": record["id"],
            "provider": provider,
            "product_name": product_name,
            "amount": amount,
            "currency": currency,
            "status": "Pending",
            "qr": record["qr_string"],
            "qr_image": record["qr_image"],
            "md5": record.get("md5_hash", ""),
            "aba_deeplink": _build_aba_deeplink(record),
            "open_aba_url": f"{PUBLIC_BASE_URL}/open-aba/{record['id']}" if provider == "aba" else "",
            "checkout_url": f"{PUBLIC_BASE_URL}/?pay={record['id']}",
            "expires_at": upstream.get("expires_at", ""),
        }
    )


@app.post("/api/v1/aba/create")
async def create_aba_qr(request: Request):
    return await _handle_create_qr("aba", request)


@app.post("/api/v1/bakong/create")
async def create_bakong_qr(request: Request):
    return await _handle_create_qr("bakong", request)


@app.post("/api/v1/bakong/check-md5")
async def check_bakong_md5_route(request: Request):
    key_row = resolve_api_key_owner(request)
    if not key_row:
        owner = get_current_user(request)
        body = await request.json()
        key_id = body.get("key_id")
        if key_id:
            candidate = db.get_api_key_by_id(int(key_id))
            if candidate and int(candidate["telegram_id"]) == int(owner["telegram_id"]):
                key_row = candidate
    else:
        body = await request.json()

    md5_hash = str(body.get("md5", "")).strip()
    if not md5_hash:
        return JSONResponse(status_code=400, content={"ok": False, "error": "invalid_md5", "msg": "សូមបញ្ចូល md5 hash"})
    token = (key_row.get("bakong_token") if key_row else "") or str(body.get("bakong_token", "")).strip()
    try:
        res = await khqr_client.check_bakong_md5(md5_hash, token)
        return JSONResponse(content=res)
    except khqr_client.ApiNotConfiguredError as e:
        return JSONResponse(status_code=503, content={"ok": False, "error": "api_not_configured", "msg": str(e)})


@app.get("/api/v1/payment")
async def check_payment(id: str, request: Request):
    key_row = resolve_api_key_owner(request)
    if not key_row:
        get_current_user(request)

    payment = db.get_payment(id.strip())
    if not payment:
        return JSONResponse(status_code=404, content={"ok": False, "code": 1, "error": "payment_not_found", "msg": "Payment ID not found"})

    # Look up the merchant's own key for live verification
    p_key = db.get_api_key_by_id(int(payment["api_key_id"])) if payment.get("api_key_id") else None
    custom_up_key = (p_key.get("upstream_key") or "").strip() if p_key else None
    bakong_token = (p_key.get("bakong_token") or "").strip() if p_key else ""

    if payment["status"] == "Pending":
        # 1) Direct Official Bakong Open API check if user saved a Bakong JWT token and we have md5
        if bakong_token and payment.get("md5_hash"):
            try:
                bk = await khqr_client.check_bakong_md5(payment["md5_hash"], bakong_token)
                if bk.get("paid"):
                    payment = db.update_payment_status(payment["id"], "Paid") or payment
                    await finalize_paid_payment(payment)
            except khqr_client.ApiNotConfiguredError:
                pass
        # 2) Upstream check using THAT merchant's own key (or Admin's key for plan purchases)
        elif payment.get("upstream_id"):
            try:
                up = await khqr_client.check_upstream_payment(
                    payment["provider"],
                    payment["upstream_id"],
                    custom_api_key=custom_up_key if payment.get("purpose") != "plan" else None,
                )
                up_status = str(up.get("status", "")).strip()
                if up_status in ("Paid", "Expired", "Failed") and up_status != payment["status"]:
                    payment = db.update_payment_status(payment["id"], up_status) or payment
                    if up_status == "Paid":
                        await finalize_paid_payment(payment)
            except khqr_client.ApiNotConfiguredError:
                pass

    return {
        "ok": True,
        "code": 0,
        "msg": "success",
        "id": payment["id"],
        "provider": payment["provider"],
        "product_name": payment["product_name"],
        "amount": payment["amount"],
        "currency": payment["currency"],
        "status": payment["status"],
        "md5": payment.get("md5_hash") or None,
        "paid_at": payment.get("paid_at") or None,
    }


@app.get("/api/v1/payments")
async def list_payments(user: Dict[str, Any] = Depends(get_current_user)):
    return {"ok": True, "code": 0, "msg": "success", "payments": db.get_user_payments(int(user["telegram_id"]), limit=50)}


# -------------------- Signed Webhook Receiver --------------------
@app.post("/api/v1/webhook/khqrpay")
async def webhook_khqrpay(request: Request):
    raw_body = await request.body()
    secret = db.get_setting("webhook_secret", "").strip()
    sig = request.headers.get("X-Webhook-Signature", "")
    if secret and not khqr_client.verify_webhook_signature(raw_body, sig, secret):
        return JSONResponse(status_code=401, content={"ok": False, "code": 1, "error": "invalid_signature", "msg": "Invalid X-Webhook-Signature"})

    data = await request.json()
    up_id = str(data.get("id", "")).strip()
    new_status = str(data.get("status", "")).strip()
    if not up_id or not new_status:
        return JSONResponse(status_code=400, content={"ok": False, "code": 1, "error": "invalid_payload"})

    payment = db.update_payment_status(up_id, new_status)
    if payment and new_status == "Paid":
        await finalize_paid_payment(payment)
    return {"ok": True, "code": 0, "msg": "success"}


# -------------------- Admin-Only Routes --------------------
@app.get("/api/admin/overview")
async def admin_overview(admin: Dict[str, Any] = Depends(require_admin)):
    return {
        "ok": True,
        "stats": db.get_stats(),
        "users": db.get_all_users(),
        "config": {
            "site_name": db.get_setting("site_name", "VBZZ PAY"),
            "site_avatar": db.get_setting("site_avatar", ""),
            "aba_configured": bool(db.get_setting("upstream_aba_key", "").strip()),
            "bakong_configured": bool(db.get_setting("upstream_bakong_key", "").strip()),
            "webhook_configured": bool(db.get_setting("webhook_secret", "").strip()),
        },
        "upstream_health": await khqr_client.check_upstream_health(),
    }


class AdminProfileBody(BaseModel):
    site_name: str
    site_avatar: str = ""


@app.post("/api/admin/profile")
async def admin_update_profile(body: AdminProfileBody, admin: Dict[str, Any] = Depends(require_admin)):
    db.set_setting("site_name", body.site_name.strip() or "VBZZ PAY")
    if body.site_avatar is not None:
        db.set_setting("site_avatar", body.site_avatar.strip())
    return {"ok": True, "site_name": db.get_setting("site_name"), "site_avatar": db.get_setting("site_avatar")}


class AdminConfigBody(BaseModel):
    upstream_aba_key: str = ""
    upstream_bakong_key: str = ""
    webhook_secret: str = ""


@app.post("/api/admin/config")
async def admin_update_config(body: AdminConfigBody, admin: Dict[str, Any] = Depends(require_admin)):
    if body.upstream_aba_key.strip():
        db.set_setting("upstream_aba_key", body.upstream_aba_key.strip())
    if body.upstream_bakong_key.strip():
        db.set_setting("upstream_bakong_key", body.upstream_bakong_key.strip())
    if body.webhook_secret.strip():
        db.set_setting("webhook_secret", body.webhook_secret.strip())
    return {
        "ok": True,
        "aba_configured": bool(db.get_setting("upstream_aba_key", "").strip()),
        "bakong_configured": bool(db.get_setting("upstream_bakong_key", "").strip()),
        "webhook_configured": bool(db.get_setting("webhook_secret", "").strip()),
    }


class BroadcastBody(BaseModel):
    message: str


@app.post("/api/admin/broadcast")
async def admin_broadcast(body: BroadcastBody, admin: Dict[str, Any] = Depends(require_admin)):
    text = body.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail={"ok": False, "msg": "សូមបញ្ចូលសារ"})
    users = db.get_all_users()
    sent, failed = 0, 0
    for u in users:
        ok = await tg_send_message(str(u["telegram_id"]), text)
        if ok:
            sent += 1
        else:
            failed += 1
    return {"ok": True, "sent": sent, "failed": failed}


class BanBody(BaseModel):
    telegram_id: int
    banned: bool


@app.post("/api/admin/ban")
async def admin_ban(body: BanBody, admin: Dict[str, Any] = Depends(require_admin)):
    ok = db.set_user_banned(body.telegram_id, body.banned)
    return {"ok": ok, "telegram_id": body.telegram_id, "banned": body.banned}


# -------------------- Telegram Bot Webhook (Always-on on Render!) --------------------
@app.post("/api/telegram/webhook")
async def telegram_bot_webhook(request: Request):
    if not BOT_TOKEN or _tg_bot_module is None or _tg_bot_module.bot is None:
        return {"ok": False, "error": "bot_not_ready"}
    from aiogram.types import Update
    payload = await request.json()
    update = Update.model_validate(payload, context={"bot": _tg_bot_module.bot})
    await _tg_bot_module.dp.feed_update(_tg_bot_module.bot, update)
    return {"ok": True}


def _build_aba_deeplink(payment: Dict[str, Any]) -> str:
    dl = (payment.get("aba_deeplink") or "").strip()
    if dl and ("open.ababank.com" in dl or dl.startswith("abamobilebank://")):
        return dl
    qr = (payment.get("qr_string") or "").strip()
    if qr:
        return f"https://open.ababank.com/deep-link?type=payway&qrcode={quote(qr, safe='')}"
    return ""


@app.get("/api/v1/aba/deeplink")
async def get_aba_deeplink(id: str, request: Request):
    key_row = resolve_api_key_owner(request)
    if not key_row:
        get_current_user(request)
    payment = db.get_payment(id.strip())
    if not payment:
        return JSONResponse(status_code=404, content={"ok": False, "code": 1, "error": "payment_not_found", "msg": "Payment ID not found"})
    dl = _build_aba_deeplink(payment)
    if not dl:
        return JSONResponse(status_code=400, content={"ok": False, "code": 1, "error": "deeplink_unavailable", "msg": "No QR/deeplink available for this payment"})
    return {
        "ok": True,
        "code": 0,
        "id": payment["id"],
        "aba_deeplink": dl,
        "open_url": f"{PUBLIC_BASE_URL}/open-aba/{payment['id']}",
    }


@app.get("/open-aba/{payment_id}")
async def open_aba_redirect(payment_id: str):
    payment = db.get_payment(payment_id.strip())
    if not payment:
        return JSONResponse(status_code=404, content={"ok": False, "error": "payment_not_found", "msg": "Payment ID not found"})
    dl = _build_aba_deeplink(payment)
    if not dl:
        return JSONResponse(status_code=400, content={"ok": False, "error": "deeplink_unavailable"})
    return RedirectResponse(url=dl, status_code=302)
