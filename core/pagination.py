"""Keyset ("load more") pagination on (created_at, id), newest first.

Unlike page numbers it never makes Postgres scan and skip earlier rows, and it
needs no COUNT(*). The cursor is opaque to users, and anything malformed simply
means "start from the top".
"""

import base64
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlencode

from django.db.models import Q, QuerySet


@dataclass
class Page:
    items: list[Any]
    next_cursor: str | None


def _encode(created_at: datetime, pk: int) -> str:
    raw = f"{created_at.isoformat()}|{pk}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(cursor: str) -> tuple[datetime, int] | None:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        stamp, pk = raw.split("|")
        return datetime.fromisoformat(stamp), int(pk)
    except (ValueError, UnicodeDecodeError):
        return None


def keyset_page(qs: QuerySet[Any], cursor: str | None, size: int) -> Page:
    qs = qs.order_by("-created_at", "-pk")
    position = _decode(cursor) if cursor else None
    if position is not None:
        created_at, pk = position
        qs = qs.filter(Q(created_at__lt=created_at) | Q(created_at=created_at, pk__lt=pk))
    rows = list(qs[: size + 1])  # one extra row tells us whether there's more
    items = rows[:size]
    more = len(rows) > size
    return Page(items, _encode(items[-1].created_at, items[-1].pk) if more else None)


def more_url(page: Page, **params: str) -> str:
    """The "load more" link for the next page, keeping filters like ?tab= or ?show=."""
    if page.next_cursor is None:
        return ""
    return "?" + urlencode({**params, "cursor": page.next_cursor})
