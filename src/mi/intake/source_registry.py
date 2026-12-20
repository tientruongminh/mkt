"""Look up declared publisher and access policy by hostname."""

from __future__ import annotations

from urllib.parse import urlsplit

from mi.core.models import Source


def lookup(ctx, url: str) -> Source | None:
    host = urlsplit(url).hostname or ""
    matches = [source for source in ctx.reference.sources
               if host == source.domain or host.endswith("." + source.domain)]
    return max(matches, key=lambda source: len(source.domain), default=None)
