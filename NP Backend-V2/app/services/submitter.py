"""Anonymous submitter identity.

The browser sends a random device ID in the X-Device-Id header. Only
sha256(salt + ":device:" + id) is stored, which distinguishes devices without
being reversible or linkable to other sites.

The client IP is hashed the same way and used only for rate limits, since
mobile carriers put many users behind one IP.
"""
import hashlib
import re
from fastapi import Request
from app.config import get_settings

_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _hash(kind: str, value: str) -> str:
    salt = get_settings().submitter_salt
    return hashlib.sha256(f"{salt}:{kind}:{value}".encode()).hexdigest()


def client_ip(request: Request) -> str:
    """Client IP behind `trusted_proxy_count` reverse proxies.

    Proxies append to X-Forwarded-For, so the trusted entry is counted from
    the right; values further left are client-supplied."""
    n = get_settings().trusted_proxy_count
    xff = request.headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    if n > 0 and len(parts) >= n:
        return parts[-n]
    return request.client.host if request.client else "unknown"


def submitter_hashes(request: Request) -> tuple[str, str]:
    """Returns (submitter_hash, ip_hash) for this request.

    Without a valid X-Device-Id, falls back to IP + user agent so the caller
    still counts as a single submitter."""
    ip = client_ip(request)
    ip_hash = _hash("ip", ip)

    device_id = request.headers.get("x-device-id", "").strip()
    if _DEVICE_ID_RE.match(device_id):
        return _hash("device", device_id), ip_hash

    user_agent = request.headers.get("user-agent", "")[:200]
    return _hash("fallback", f"{ip}|{user_agent}"), ip_hash


def demo_submitter_hash(n: int) -> str:
    """Distinct fake submitter for each simulated demo report."""
    return _hash("demo", str(n))
