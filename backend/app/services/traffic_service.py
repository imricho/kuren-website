"""Privacy-conscious page-view counting (public website and published invitations).

What is stored: an hourly counter per (surface, invitation id or '', source category).
What is NOT stored: IP addresses, user agents, cookies, full referrers, paths, query
strings (so never a `?to=` guest name), or any per-visitor identifier. A page view is not
a person; unique visitors are not measured.

Dropped (not counted): known bots, crawlers and link-preview fetchers (WhatsApp, Facebook,
Telegram, ...), headless browsers, prefetch/prerender requests, clients over the per-address
rate limit, and invitation slugs that are not currently published.
"""

import random
import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Invitation, PageViewCount

_BOT_UA = re.compile(
    # Crawlers and link-preview fetchers. In-app browsers of chat/social apps (Instagram,
    # Facebook FBAN, LINE, LinkedInApp, Discord desktop) are people and are NOT matched.
    r"bot\b|bot/|crawl|spider|slurp|facebookexternalhit|facebookcatalog|whatsapp/|telegrambot|"
    r"discordbot|slackbot|slack-imgproxy|skypeuripreview|linkedinbot|pinterestbot|embedly|quora link|"
    r"outbrain|vkshare|w3c_validator|preview|headless|phantomjs|puppeteer|playwright|lighthouse|"
    r"pagespeed|curl/|wget/|python-requests|python-urllib|httpx|go-http-client|okhttp|java/|axios|"
    r"node-fetch|uptime|pingdom",
    re.IGNORECASE,
)

_SEARCH = ("google.", "bing.com", "yahoo.", "duckduckgo.com", "yandex.", "baidu.com", "ecosia.org", "search.brave.com")
_SOCIAL = ("facebook.com", "fb.com", "instagram.com", "tiktok.com", "twitter.com", "x.com", "t.co", "threads.net",
           "linkedin.com", "lnkd.in", "pinterest.", "youtube.com", "reddit.com")
_MESSAGING = ("whatsapp.com", "wa.me", "telegram.org", "t.me", "line.me", "discord.com", "slack.com")
_HOST = re.compile(r"^[a-z0-9.-]{1,253}$")


def is_bot(user_agent: str | None) -> bool:
    return not user_agent or bool(_BOT_UA.search(user_agent))


def is_prefetch(headers: dict[str, str]) -> bool:
    purpose = (headers.get("sec-purpose") or headers.get("purpose") or headers.get("x-moz") or "").lower()
    return "prefetch" in purpose or "prerender" in purpose


def _matches(host: str, domains: tuple[str, ...]) -> bool:
    for d in domains:
        if d.endswith("."):
            if host.startswith(d) or f".{d}" in f".{host}":
                return True
        elif host == d or host.endswith(f".{d}"):
            return True
    return False


def source_category(referrer_host: str | None, own_hosts: set[str]) -> str:
    host = (referrer_host or "").strip().lower().rstrip(".")
    if not host:
        return "direct"
    if not _HOST.match(host):
        return "other"
    if host in own_hosts or any(host.endswith(f".{h}") for h in own_hosts):
        return "internal"
    if _matches(host, _SEARCH):
        return "search"
    if _matches(host, _MESSAGING):
        return "messaging"
    if _matches(host, _SOCIAL):
        return "social"
    return "other"


def record_view(
    db: Session, *, surface: str, slug: str | None, source: str, retention_days: int, now: datetime | None = None,
) -> bool:
    """Count one page view. Returns False when it was not counted (unknown slug)."""
    path_key = ""
    if surface == "invitation":
        if not slug:
            return False
        invitation_id = db.scalar(
            select(Invitation.id).where(Invitation.slug == slug[:80], Invitation.status == "published")
        )
        if invitation_id is None:
            return False
        path_key = str(invitation_id)
    now = now or datetime.now(UTC)
    bucket = now.replace(minute=0, second=0, microsecond=0)
    stmt = insert(PageViewCount).values(
        bucket_start=bucket, surface=surface, path_key=path_key, source=source, views=1
    ).on_conflict_do_update(
        index_elements=["bucket_start", "surface", "path_key", "source"],
        set_={"views": PageViewCount.views + 1},
    )
    db.execute(stmt)
    if random.random() < 0.001:  # occasional retention pruning
        db.execute(delete(PageViewCount).where(PageViewCount.bucket_start < now - timedelta(days=retention_days)))
    db.commit()
    return True
