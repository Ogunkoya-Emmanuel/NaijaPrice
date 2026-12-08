"""
Anonymous submitter identity (Fix 1: count people, not reports).

The browser creates a random device ID once and sends it as the
X-Device-Id header. We never store it raw: we store
sha256(salt + ":device:" + id), which

  - lets us tell "same device" from "different device", but
  - can't be reversed into the original ID, and
  - can't be matched against any other site's data (the salt is secret).

The client IP is hashed the same way but used ONLY for speed limits.
In Nigeria, MTN/Airtel/Glo put thousands of people behind one IP (carrier
NAT), so IP can't be treated as "one person".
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
    """
    Real client IP behind `trusted_proxy_count` reverse proxies.

    Proxies APPEND the address they saw to X-Forwarded-For, so the trustworthy
    entry is counted from the RIGHT. Anything further left was supplied by the
    client and could be made up - never trust the leftmost value.
    """
    n = get_settings().trusted_proxy_count
    xff = request.headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    if n > 0 and len(parts) >= n:
        return parts[-n]
    return request.client.host if request.client else "unknown"


def submitter_hashes(request: Request) -> tuple[str, str]:
    """Returns (submitter_hash, ip_hash) for this request.

    No valid X-Device-Id header (e.g. someone scripting the API directly)?
    Fall back to IP + browser signature, so they still count as one submitter
    rather than an unlimited number of anonymous ones.
    """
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
