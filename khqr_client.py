import hashlib
import hmac
from typing import Dict, Any, Optional
import httpx

import db

BAKONG_API_BASE = "https://api-bakong.nbc.gov.kh"


class ApiNotConfiguredError(Exception):
    pass


def get_upstream_config(provider: str, custom_api_key: Optional[str] = None) -> Dict[str, str]:
    base_url = db.get_setting("upstream_base_url", "https://khqrpay.site").rstrip("/")
    if custom_api_key is not None and custom_api_key.strip():
        return {"base_url": base_url, "api_key": custom_api_key.strip()}
    key_name = "upstream_aba_key" if provider == "aba" else "upstream_bakong_key"
    api_key = db.get_setting(key_name, "").strip()
    return {"base_url": base_url, "api_key": api_key}


def verify_webhook_signature(raw_body: bytes, signature_header: str, secret: str) -> bool:
    if not secret or not signature_header:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    provided = signature_header.strip()
    if provided.startswith("sha256="):
        provided = provided[7:]
    return hmac.compare_digest(expected.lower(), provided.lower())


async def create_upstream_qr(
    provider: str,
    amount: float,
    currency: str = "USD",
    webhook_url: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    custom_api_key: Optional[str] = None,
    strict_custom_only: bool = False,
) -> Dict[str, Any]:
    if strict_custom_only and not (custom_api_key or "").strip():
        raise ApiNotConfiguredError(
            f"API Key នេះមិនទាន់បានភ្ជាប់ {provider.upper()} Key ផ្ទាល់ខ្លួនរបស់អ្នកនៅឡើយទេ។ សូមបញ្ចូល Upstream API Key (sk_...) របស់អ្នកផ្ទាល់!"
        )
    cfg = get_upstream_config(provider, custom_api_key=custom_api_key)
    if not cfg["api_key"]:
        raise ApiNotConfiguredError(
            f"មិនទាន់បានកំណត់ {provider.upper()} API Key នៅឡើយទេ។ សូមកំណត់ Key ជាមុនសិន (No fake QR generated)!"
        )

    endpoint = f"{cfg['base_url']}/api/v1/{'aba' if provider == 'aba' else 'bakong'}/create"
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key

    payload: Dict[str, Any] = {"amount": float(amount)}
    if currency:
        payload["currency"] = currency.upper()
    if webhook_url:
        payload["webhook"] = webhook_url

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(endpoint, headers=headers, json=payload)
        try:
            data = resp.json()
        except Exception:
            return {
                "ok": False,
                "code": 1,
                "error": "upstream_error",
                "msg": f"HTTP {resp.status_code} invalid response",
            }
        data["_http_status"] = resp.status_code
        return data


async def check_upstream_payment(
    provider: str,
    upstream_id: str,
    custom_api_key: Optional[str] = None,
) -> Dict[str, Any]:
    cfg = get_upstream_config(provider, custom_api_key=custom_api_key)
    if not cfg["api_key"]:
        raise ApiNotConfiguredError(
            f"មិនទាន់បានកំណត់ {provider.upper()} API Key នៅឡើយទេ។"
        )
    endpoint = f"{cfg['base_url']}/api/v1/payment"
    headers = {"Authorization": f"Bearer {cfg['api_key']}"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(endpoint, params={"id": upstream_id}, headers=headers)
        try:
            data = resp.json()
        except Exception:
            return {"ok": False, "code": 1, "error": "upstream_error", "msg": f"HTTP {resp.status_code}"}
        data["_http_status"] = resp.status_code
        return data


async def check_bakong_md5(md5_hash: str, bakong_token: str) -> Dict[str, Any]:
    """Direct Official Bakong Open API check: POST /v1/check_transaction_by_md5"""
    token = (bakong_token or "").strip()
    if not token:
        raise ApiNotConfiguredError("មិនទាន់បានកំណត់ Bakong Open API Token (JWT) នៅឡើយទេ។")
    url = f"{BAKONG_API_BASE}/v1/check_transaction_by_md5"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, headers=headers, json={"md5": md5_hash.strip()})
        try:
            data = resp.json()
        except Exception:
            return {"ok": False, "code": 1, "error": "bakong_api_error", "msg": f"HTTP {resp.status_code}"}
        # Bakong Open API: responseCode == 0 means transaction found / paid
        is_paid = data.get("responseCode") == 0 and bool(data.get("data"))
        return {
            "ok": True,
            "code": 0,
            "paid": is_paid,
            "status": "Paid" if is_paid else "Pending",
            "responseCode": data.get("responseCode"),
            "responseMessage": data.get("responseMessage"),
            "data": data.get("data"),
        }


async def check_upstream_health() -> Dict[str, Any]:
    base_url = db.get_setting("upstream_base_url", "https://khqrpay.site").rstrip("/")
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(f"{base_url}/health")
            return {"ok": resp.status_code == 200, "http_status": resp.status_code}
        except Exception as e:
            return {"ok": False, "error": str(e)}
