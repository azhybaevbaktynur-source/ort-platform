"""Finik QR (ELQR) client: the signed create-payment call and the webhook signature check (docs/designs/finik-payments.md).

Finik's scheme (finik.kg/en/documentation, Web SDK + Payments Gateway "Getting started"): RSA-SHA256 (PKCS#1 v1.5),
Base64, over the canonical string

    lowercase(method) \\n unquote(path) \\n host:<host>&<x-api-* headers sorted, "name:value"> [\\n query] \\n body

where `query` (only when there are parameters) is `quote(unquote(k))=quote(unquote(v))` sorted by name and joined by
`&`, and `body` is the JSON object with only its TOP-LEVEL keys sorted (nested objects keep their order),
`separators=(",", ":")`, `ensure_ascii=False`; "" for no body. This is byte for byte what Finik's own reference
library (`mancho-devs/python-authorizer` `Signer`) builds; it is reimplemented here on `cryptography` (already pinned)
instead of installing that package from git (an unpinned `pycryptodome` and a top-level `tests` package with it).
`tests/lms/test_finik_payments.py` pins the canonical string with a fixed vector.

Nothing here reads a key from disk: the keys come only from the environment (`settings.FINIK_*`)."""
from __future__ import annotations

import base64
import binascii
import functools
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Mapping, Optional
from urllib.parse import quote, unquote, urlsplit

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from app.core.config import settings

log = logging.getLogger(__name__)

# Finik's two acquiring hosts: a signed request never goes anywhere else (a mistyped or tampered env var fails closed)
BASE_URLS = ("https://api.acquiring.averspay.kg", "https://beta.api.acquiring.averspay.kg")
PAYMENT_PATH = "/v1/payment"
TIMEOUT_S = 15.0
WEBHOOK_SKEW_MS = 5 * 60 * 1000  # Finik's example window: ±5 minutes
WEBHOOK_MAX_BYTES = 64 * 1024
NAME_EN = "BilimSpace Pro"


class FinikError(Exception):
    """The create-payment call failed (network, an answer other than a redirect to a Finik page)."""


@dataclass(frozen=True)
class Config:
    base_url: str
    api_key: str
    account_id: str
    private_key: rsa.RSAPrivateKey
    webhook_public_key: rsa.RSAPublicKey
    webhook_url: str
    webhook_host: str
    webhook_path: str


def _pem(raw: str) -> bytes:
    return raw.replace("\\n", "\n").strip().encode("utf-8")


def digits(value: str, max_len: int) -> bool:
    """ASCII digits only and short (`"²".isdigit()` is true and a 5000-digit string breaks `int`): no 500s from headers."""
    return value.isascii() and value.isdigit() and len(value) <= max_len


def config() -> Optional[Config]:
    """The Finik settings when every one is present and valid, else None (online payment is then off). Parsed once
    per distinct set of values (the offer asks on every /pro view); a problem is logged once, never the values."""
    return _config(settings.FINIK_BASE_URL, settings.FINIK_API_KEY, settings.FINIK_ACCOUNT_ID,
                   settings.FINIK_PRIVATE_KEY, settings.FINIK_WEBHOOK_PUBLIC_KEY, settings.FINIK_WEBHOOK_URL)


@functools.lru_cache(maxsize=4)
def _config(base: str, api_key: str, account: str, private_pem: str, public_pem: str, hook: str) -> Optional[Config]:
    base, api_key, account, hook = base.strip().rstrip("/"), api_key.strip(), account.strip(), hook.strip()
    if not (base and api_key and account and hook and private_pem.strip() and public_pem.strip()):
        return None
    if base not in BASE_URLS:
        log.error("FINIK_BASE_URL is not a Finik acquiring host; online payment is off")
        return None
    parts = urlsplit(hook)
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment or not parts.path.startswith("/"):
        log.error("FINIK_WEBHOOK_URL must be an https address without query; online payment is off")
        return None
    try:
        private_key = serialization.load_pem_private_key(_pem(private_pem), password=None)
        public_key = serialization.load_pem_public_key(_pem(public_pem))
    except (ValueError, TypeError):
        log.error("A Finik PEM key does not load; online payment is off")
        return None
    if not isinstance(private_key, rsa.RSAPrivateKey) or not isinstance(public_key, rsa.RSAPublicKey):
        log.error("Finik keys must be RSA; online payment is off")
        return None
    return Config(base, api_key, account, private_key, public_key, hook, parts.netloc, parts.path)


# ------------------------------------------------------------------ the canonical string

def _head(*, method: str, path: str, host: str, headers: Mapping[str, str],
          query: Optional[Mapping[str, str]]) -> str:
    """Every line of the canonical string before the body line, with the separating newline."""
    x_api = sorted((k.lower(), str(v)) for k, v in headers.items() if k.lower().startswith("x-api-"))
    parts = [method.lower(), unquote(path or ""), "&".join([f"host:{host}", *(f"{k}:{v}" for k, v in x_api)])]
    if query:
        parts.append("&".join(f"{quote(unquote(k))}={quote(unquote(query[k] or ''))}" for k in sorted(query)))
    return "\n".join(parts) + "\n"


def body_line(body: Optional[dict]) -> str:
    """The JSON object with only its top-level keys sorted, compact, non-ASCII kept; "" for no body."""
    return json.dumps({k: body[k] for k in sorted(body)}, separators=(",", ":"), ensure_ascii=False) if body else ""


def canonical(*, method: str, path: str, host: str, headers: Mapping[str, str],
              query: Optional[Mapping[str, str]], body: Optional[dict]) -> str:
    """The string Finik signs (module docstring). `headers`: every header; only `x-api-*` ones are taken."""
    return _head(method=method, path=path, host=host, headers=headers, query=query) + body_line(body)


def sign(private_key: rsa.RSAPrivateKey, data: str) -> str:
    return base64.b64encode(private_key.sign(data.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())).decode("ascii")


def signature_ok(public_key: rsa.RSAPublicKey, data: str, signature: str) -> bool:
    try:
        raw = base64.b64decode(signature.strip(), validate=True)
    except (binascii.Error, ValueError):
        return False
    try:
        public_key.verify(raw, data.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
        return True
    except InvalidSignature:
        return False


# ------------------------------------------------------------------ create a payment

def checkout_host_ok(url: str) -> bool:
    """Only an https page on a Finik domain is handed to the browser (never an arbitrary redirect target)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host == "finik.kg" or host.endswith(".finik.kg"))


def create_payment(cfg: Config, *, payment_id: str, amount_kgs: int, description: str, redirect_url: str,
                   lang: str, transport: Optional[httpx.BaseTransport] = None) -> str:
    """`POST /v1/payment` (CardType FINIK_QR, a fixed amount); returns the checkout address from the 302 `Location`."""
    body = {
        "Amount": int(amount_kgs),
        "CardType": "FINIK_QR",
        "PaymentId": payment_id,
        "RedirectUrl": redirect_url,
        "Lang": lang,
        "Data": {"accountId": cfg.account_id, "name_en": NAME_EN, "webhookUrl": cfg.webhook_url,
                 "description": description},
    }
    timestamp = str(int(time.time() * 1000))
    sig_headers = {"x-api-key": cfg.api_key, "x-api-timestamp": timestamp}
    data = canonical(method="POST", path=PAYMENT_PATH, host=urlsplit(cfg.base_url).netloc, headers=sig_headers,
                     query=None, body=body)
    payload = body_line(body).encode("utf-8")
    headers = {"content-type": "application/json", **sig_headers, "signature": sign(cfg.private_key, data)}
    try:
        with httpx.Client(timeout=TIMEOUT_S, follow_redirects=False, transport=transport) as client:
            r = client.post(f"{cfg.base_url}{PAYMENT_PATH}", content=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise FinikError(f"network: {type(exc).__name__}") from exc
    location = r.headers.get("location", "")
    if r.status_code in (301, 302, 303) and location and checkout_host_ok(location):
        return location
    # the body may echo our request; log only the status and Finik's error message, cut short
    message = ""
    try:
        err = r.json()
        if isinstance(err, dict):
            message = str(err.get("ErrorMessage") or err.get("message") or "")[:200]
    except ValueError:
        pass
    raise FinikError(f"HTTP {r.status_code}{' ' + message if message else ''}"
                     f"{' (location not a Finik page)' if location and not checkout_host_ok(location) else ''}")


# ------------------------------------------------------------------ the webhook

def verify_webhook(cfg: Config, *, headers: Mapping[str, str], query: Mapping[str, str], raw_body: bytes,
                   now_ms: Optional[int] = None) -> Optional[dict]:
    """The parsed body when the request is Finik's: a fresh `x-api-timestamp` (±5 min) and a valid `signature` over
    the canonical string built with OUR public webhook host and path (from `FINIK_WEBHOOK_URL`, never the request's
    Host header). None otherwise. The body line is first Finik's documented form (the JSON re-serialised with sorted
    top-level keys), then the raw bytes as sent (in case the sender signs those); either way the service acts on the
    same parsed object, so the second form cannot admit a different body."""
    low = {k.lower(): v for k, v in headers.items()}
    signature = (low.get("signature") or "").strip()
    stamp = (low.get("x-api-timestamp") or "").strip()
    if not signature or not digits(stamp, 16) or len(raw_body) > WEBHOOK_MAX_BYTES:
        return None
    now = int(time.time() * 1000) if now_ms is None else now_ms
    if abs(now - int(stamp)) > WEBHOOK_SKEW_MS:
        return None
    try:
        text = raw_body.decode("utf-8")
        body = json.loads(text)
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(body, dict) or not body:
        return None
    head = _head(method="POST", path=cfg.webhook_path, host=cfg.webhook_host, headers=low, query=dict(query) or None)
    for line in (body_line(body), text):
        if signature_ok(cfg.webhook_public_key, head + line, signature):
            return body
    return None


__all__ = ["Config", "FinikError", "config", "canonical", "sign", "signature_ok", "checkout_host_ok",
           "create_payment", "verify_webhook", "BASE_URLS", "WEBHOOK_MAX_BYTES"]
