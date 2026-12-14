"""In-memory cache for GET responses that change rarely.

ASGI middleware (inside the gzip layer, so it stores plain JSON):
  - GET requests matching a rule are served from memory when a fresh copy
    exists (`X-Cache: HIT`), otherwise computed and stored (`X-Cache: MISS`).
  - Crowd-price responses expire quickly and are cleared after every
    successful price submission.
  - Each cached response gets a Cache-Control header for browsers.

Only 200 responses are stored; at most MAX_ENTRIES are kept.
"""
import re
import threading
import time
from collections import OrderedDict

# (path pattern, group, seconds kept on the server, Cache-Control for browsers)
RULES = [
    # Reference data: changes only when official data is (re)loaded
    (re.compile(r"^/commodities/?(\d+)?$"), "static", 3600, "public, max-age=600"),
    (re.compile(r"^/markets/?(\d+)?$"), "static", 3600, "public, max-age=600"),
    (re.compile(r"^/prices/trends/\d+$"), "static", 3600, "public, max-age=600"),
    (re.compile(r"^/prices/anomalies/\d+$"), "static", 3600, "public, max-age=600"),
    (re.compile(r"^/forecast/meta/model-performance$"), "static", 3600, "public, max-age=600"),
    # Forecast detail: based on official data; recomputed at most every 10 min
    (re.compile(r"^/forecast/\d+$"), "forecast", 600, "no-cache"),
    # Crowd prices: short-lived, and cleared on every successful submission
    (re.compile(r"^/map/markets$"), "crowd", 120, "no-cache"),
    (re.compile(r"^/prices/compare$"), "crowd", 120, "no-cache"),
    (re.compile(r"^/prices/latest/\d+$"), "crowd", 120, "no-cache"),
    (re.compile(r"^/prices/nowcast/\d+$"), "crowd", 600, "no-cache"),
]
CLEAR_ON_SUCCESS = {("POST", "/prices/submit"): ("crowd",)}
MAX_ENTRIES = 1000

_lock = threading.Lock()
_store: "OrderedDict[str, tuple]" = OrderedDict()  # key -> (expires, group, status, headers, body)


def _rule_for(path: str):
    for pattern, group, ttl, browser in RULES:
        if pattern.match(path):
            return group, ttl, browser
    return None


def clear_group(*groups: str) -> None:
    with _lock:
        for key in [k for k, v in _store.items() if v[1] in groups]:
            del _store[key]


def clear_all() -> None:
    with _lock:
        _store.clear()


def _with_headers(headers: list, extra: dict) -> list:
    drop = {k.lower().encode() for k in extra}
    kept = [(k, v) for k, v in headers if k.lower() not in drop]
    return kept + [(k.lower().encode(), v.encode()) for k, v in extra.items()]


class ResponseCacheMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        method, path = scope["method"], scope["path"]

        # A successful submission invalidates crowd responses
        groups_to_clear = CLEAR_ON_SUCCESS.get((method, path.rstrip("/")))
        if groups_to_clear:
            status = {}

            async def send_tracking(message):
                if message["type"] == "http.response.start":
                    status["code"] = message["status"]
                await send(message)

            await self.app(scope, receive, send_tracking)
            if 200 <= status.get("code", 0) < 300:
                clear_group(*groups_to_clear)
            return

        rule = _rule_for(path) if method == "GET" else None
        if rule is None:
            return await self.app(scope, receive, send)
        group, ttl, browser_policy = rule

        key = path + "?" + scope.get("query_string", b"").decode()
        now = time.monotonic()
        with _lock:
            entry = _store.get(key)
            if entry and entry[0] <= now:
                del _store[key]
                entry = None
        if entry:
            _exp, _grp, status_code, headers, body = entry
            await send({
                "type": "http.response.start",
                "status": status_code,
                "headers": _with_headers(headers, {"X-Cache": "HIT", "Cache-Control": browser_policy}),
            })
            await send({"type": "http.response.body", "body": body})
            return

        captured = {"status": None, "headers": [], "chunks": []}

        async def send_capturing(message):
            if message["type"] == "http.response.start":
                captured["status"] = message["status"]
                captured["headers"] = list(message.get("headers", []))
                if message["status"] == 200:
                    message = {**message, "headers": _with_headers(
                        captured["headers"], {"X-Cache": "MISS", "Cache-Control": browser_policy})}
            elif message["type"] == "http.response.body":
                captured["chunks"].append(message.get("body", b""))
                if not message.get("more_body", False) and captured["status"] == 200:
                    with _lock:
                        _store[key] = (time.monotonic() + ttl, group, 200,
                                       captured["headers"], b"".join(captured["chunks"]))
                        _store.move_to_end(key)
                        while len(_store) > MAX_ENTRIES:
                            _store.popitem(last=False)
            await send(message)

        await self.app(scope, receive, send_capturing)
