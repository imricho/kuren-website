"""The API's own request counts, error classes and latency, per route group.

A pure ASGI middleware tallies each request in memory; a background thread adds the tallies
to `request_metrics_hourly` once a minute (an upsert that ADDS, so several workers and
replicas combine correctly). Up to a minute of tallies is lost if a process dies.

Limitations (documented for the dashboard): only requests that reach the API are measured
(an outage in front of it — DNS, proxy, crashed process — is invisible here), latency is
server-side processing time, and p95 is reported as a histogram bucket bound.
Nothing about the request itself (path parameters, client address, body) is stored.
"""

import logging
import re
import threading
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert

from app.models.admin import LATENCY_BOUNDS_MS

logger = logging.getLogger(__name__)

_BUCKET_COLUMNS = ("le_100", "le_250", "le_500", "le_1000", "le_2500", "gt_2500")
_COUNTERS = ("requests", "client_errors", "server_errors", "duration_ms_sum", *_BUCKET_COLUMNS)
#: Unflushed (hour, group) buckets kept in memory while the database is unreachable.
_MAX_PENDING_BUCKETS = 24 * 7 * 5


def route_group(method: str, path: str, prefix: str) -> str | None:
    """The monitored group of a request, or None when it is not an API request."""
    if not path.startswith(prefix + "/"):
        return None
    rest = path[len(prefix):]
    if re.fullmatch(r"/public/(?:invitations|weddings)/[^/]+/rsvp(?:/mine)?", rest) and method in ("POST", "PUT"):
        return "rsvp_submit"
    if re.fullmatch(r"/(?:invitations|weddings)/[^/]+/publish", rest) and method == "POST":
        return "publish"
    if re.fullmatch(r"/(?:invitations|weddings)/[^/]+/assets", rest) and method == "POST":
        return "upload"
    if re.fullmatch(r"/public/(?:invitations|weddings)/[^/]+", rest) and method == "GET":
        return "public_invitation"
    return "api_other"


class RequestMetricsRecorder:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tallies: dict[tuple[datetime, str], dict[str, int]] = defaultdict(lambda: dict.fromkeys(_COUNTERS, 0))

    def observe(self, group: str, status: int, duration_ms: float, now: datetime | None = None) -> None:
        bucket = (now or datetime.now(UTC)).replace(minute=0, second=0, microsecond=0)
        column = _BUCKET_COLUMNS[-1]
        for bound, name in zip(LATENCY_BOUNDS_MS, _BUCKET_COLUMNS, strict=False):
            if duration_ms <= bound:
                column = name
                break
        with self._lock:
            t = self._tallies[(bucket, group)]
            t["requests"] += 1
            t["client_errors"] += int(400 <= status < 500)
            t["server_errors"] += int(status >= 500)
            t["duration_ms_sum"] += int(duration_ms)
            t[column] += 1

    def take(self) -> dict[tuple[datetime, str], dict[str, int]]:
        with self._lock:
            tallies, self._tallies = self._tallies, defaultdict(lambda: dict.fromkeys(_COUNTERS, 0))
        return dict(tallies)

    def restore(self, tallies: dict[tuple[datetime, str], dict[str, int]]) -> None:
        """Put back tallies that could not be stored (newest kept, bounded)."""
        with self._lock:
            for key, counts in sorted(tallies.items(), reverse=True):
                if key not in self._tallies and len(self._tallies) >= _MAX_PENDING_BUCKETS:
                    continue
                t = self._tallies[key]
                for c, v in counts.items():
                    t[c] += v

    def flush(self, session_factory: Callable[[], Any], retention_days: int | None = None) -> int:
        from app.models import RequestMetricHourly

        tallies = self.take()
        if not tallies:
            return 0
        try:
            with session_factory() as db:
                for (bucket, group), counts in tallies.items():
                    stmt = insert(RequestMetricHourly).values(bucket_start=bucket, route_group=group, **counts)
                    stmt = stmt.on_conflict_do_update(
                        index_elements=["bucket_start", "route_group"],
                        set_={c: getattr(RequestMetricHourly, c) + stmt.excluded[c] for c in _COUNTERS},
                    )
                    db.execute(stmt)
                if retention_days:
                    db.execute(delete(RequestMetricHourly).where(
                        RequestMetricHourly.bucket_start < datetime.now(UTC) - timedelta(days=retention_days)
                    ))
                db.commit()
        except Exception:
            logger.warning("Could not store request metrics; keeping %d buckets for the next attempt", len(tallies))
            self.restore(tallies)
            return 0
        return len(tallies)


recorder = RequestMetricsRecorder()


class RequestMetricsMiddleware:
    def __init__(self, app: Any, prefix: str, recorder: RequestMetricsRecorder = recorder) -> None:
        self.app = app
        self.prefix = prefix
        self.recorder = recorder

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        group = route_group(scope["method"], scope["path"], self.prefix)
        if group is None:
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status_holder: dict[str, int | None] = {"status": None}

        async def send_wrapper(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except BaseException:
            # A failure after the response started (e.g. the client went away mid-body)
            # keeps the status that was sent; only a failure before it is a server error.
            if status_holder["status"] is None:
                status_holder["status"] = 500
            raise
        finally:
            self.recorder.observe(group, status_holder["status"] or 500, (time.perf_counter() - started) * 1000)


class _Flusher(threading.Thread):
    def __init__(self, interval: float) -> None:
        super().__init__(name="request-metrics-flusher", daemon=True)
        self.interval = interval
        self.stopped = threading.Event()

    def run(self) -> None:
        from app.core.config import get_settings
        from app.db.session import SessionLocal

        retention = get_settings().analytics_retention_days
        while not self.stopped.wait(self.interval):
            recorder.flush(SessionLocal, retention)
        recorder.flush(SessionLocal, retention)


_flusher: _Flusher | None = None


def start_flusher(interval: float = 60.0) -> None:
    global _flusher
    if _flusher is None or not _flusher.is_alive():
        _flusher = _Flusher(interval)
        _flusher.start()


def stop_flusher() -> None:
    global _flusher
    if _flusher is not None:
        _flusher.stopped.set()
        _flusher.join(timeout=5)
        _flusher = None
