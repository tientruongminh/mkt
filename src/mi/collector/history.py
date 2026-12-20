"""URL lifecycle independent of entities, indicators and publication schemas."""
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from mi.intake.intake import normalise_url


def settings(ctx):
    return ctx.settings.get('collector', {}).get('history', {})


def restricted(ctx, url):
    """True for a host marked paid or restricted in sources.yaml (access other than free).

    Download refuses these anyway; the collector must not pick them, and rechecks must not retry them."""
    host = (urlsplit(url).hostname or '').lower()
    host = host[4:] if host.startswith('www.') else host
    return any(host == source.domain or host.endswith('.' + source.domain)
               for source in ctx.reference.sources if source.access != 'free')


def observe(ctx, item, kind='document', stale=False):
    """Record a seen URL. stale=True marks a news link older than the lookback window: never picked."""
    url = normalise_url(item['url'])
    old = ctx.store.get_record('source_history', url) or {}
    now = datetime.now(timezone.utc).isoformat()
    row = dict(old, url=url, kind=kind, first_seen_at=old.get('first_seen_at', now),
               last_seen_at=now)
    row['metadata'] = dict(old.get('metadata') or {}, **{
        k: v for k, v in item.items() if k != 'url' and v is not None})
    row['published_at'] = item.get('published_at') or item.get('published') or old.get('published_at')
    if stale:
        row['stale'] = True
    ctx.store.put_record('source_history', url, row)
    return row


def checked(ctx, url, outcome, **details):
    row = ctx.store.get_record('source_history', url) or observe(ctx, {'url': url})
    now = datetime.now(timezone.utc)
    failures = row.get('failures', 0) + 1 if outcome == 'error' else 0
    hours = float((row.get('metadata') or {}).get('recheck_hours', settings(ctx).get('recheck_hours', 168)))
    error_class = None
    if failures:
        from mi.retrieval.fetcher import classify_failure      # lazy: fetcher imports this module
        error_class, retry_after = classify_failure(details.get('error'), row.pop('retry_after_seconds', None))
        if error_class == 'permanent':
            hours = 24 * float(settings(ctx).get('permanent_recheck_days', 365))
        elif retry_after is not None:
            hours = min(retry_after / 3600, hours)
        else:
            hours = min(float(settings(ctx).get('retry_hours', 6)) * 2 ** min(failures - 1, 8), hours)
    row.update(details)
    row.update(last_checked_at=now.isoformat(), outcome=outcome, failures=failures, error_class=error_class,
               next_check_at=(now + timedelta(hours=max(0, hours))).isoformat())
    if outcome in {'new', 'changed'}:
        row['content_changed_at'] = now.isoformat()
    ctx.store.put_record('source_history', url, row)
    ctx.store.put_record('source_checks', ctx.run_id + ':' + url, dict(row, run_id=ctx.run_id))


def due(ctx):
    """Bootstrap old state without modifying document identities or versions."""
    if settings(ctx).get('enabled', True) is False:
        return []
    docs = [d for d in ctx.store.all_documents() if d.url and not d.is_internal
            and not d.claimed.get('original_path')]
    for doc in docs:
        if not ctx.store.get_record('source_history', doc.url):
            observe(ctx, dict(doc.claimed, url=doc.url))
    now = datetime.now(timezone.utc).isoformat()
    rows = {r['url']: r for r in ctx.store.records('source_history')}
    candidates = []
    for doc in docs:
        row = rows.get(doc.url, {})
        if doc.status.value in {'submitted', 'queued', 'fetched', 'extracted'}:
            continue
        if row.get('next_check_at', '') > now or row.get('error_class') == 'permanent':
            continue                     # 404/410: not retried; transient errors wait for retry_after
        if restricted(ctx, doc.url):
            continue                     # paid or restricted source (e.g. FiinGroup): never retried
        candidates.append((row.get('last_checked_at', ''), doc.url, row))
    cap = max(0, int(settings(ctx).get('max_rechecks', 3)))
    return [dict(row.get('metadata') or {}, url=url) for _, url, row in sorted(candidates)[:cap]]


def eligible(ctx, item):
    row = ctx.store.get_record('source_history', item['url']) or {}
    if row.get('stale') or row.get('error_class') == 'permanent':
        return False
    return row.get('next_check_at', '') <= datetime.now(timezone.utc).isoformat()


def backlog(ctx):
    """Keep observed, unselected URLs available even when search no longer returns them."""
    known = {d.url for d in ctx.store.all_documents()}
    rows = ctx.store.records('source_history')
    if not isinstance(rows, list):
        return []
    pending = [r for r in rows if r.get('kind') == 'document' and r['url'] not in known and not r.get('stale')
               and not (r.get('metadata') or {}).get('likely_duplicate')]
    pending.sort(key=lambda r: r.get('first_seen_at', ''))
    cap = max(0, int(settings(ctx).get('max_backlog_candidates', 100)))
    return [dict(r.get('metadata') or {}, url=r['url']) for r in pending[:cap]]


# Link backlog: ranked links not picked yet, kept until they expire (news 7 days, reports 90 by default)
# so a link found once is not lost when a later search no longer returns it. The store cannot delete,
# so a picked or expired link gets a tombstone row {"url", "removed": reason}.
BACKLOG = 'link_backlog'
_BACKLOG_FIELDS = ('url', 'score', 'search_kind', 'company_id', 'title', 'published_at', 'published_precision',
                   'published_source', 'date_unknown', 'report_type', 'period', 'source_id', 'discovery_url',
                   'language')


def backlog_days(ctx, kind):
    days = ctx.settings.get('collector', {}).get('backlog_days', {})
    return float(days.get('news', 7) if kind == 'news' else days.get('report', 90))


def backlog_live(ctx, now=None):
    """(live rows, expired urls) of the link backlog. Old state is seeded once from source_history."""
    now = now or datetime.now(timezone.utc)
    rows = [r for r in ctx.store.records(BACKLOG) if isinstance(r, dict)]
    if not rows:
        rows = _seed_backlog(ctx, now)
    live, expired = [], []
    for row in rows:
        if row.get('removed') or not row.get('url'):
            continue
        (expired if row.get('expires_at', '') <= now.isoformat() else live).append(row)
    return live, [row['url'] for row in expired]


def _seed_backlog(ctx, now):
    known = {d.url for d in ctx.store.all_documents()}
    seeded = []
    for row in ctx.store.records('source_history'):
        meta = row.get('metadata') or {}
        if (row.get('kind') != 'document' or row['url'] in known or row.get('stale')
                or meta.get('likely_duplicate')):
            continue
        try:
            first = datetime.fromisoformat(row.get('first_seen_at') or now.isoformat())
        except ValueError:
            first = now
        kind = meta.get('search_kind') or 'report'
        expires = (first + timedelta(days=backlog_days(ctx, kind))).isoformat()
        if expires > now.isoformat():
            item = {k: meta.get(k) for k in _BACKLOG_FIELDS if meta.get(k) is not None}
            item.update(url=row['url'], published_at=row.get('published_at'), added_at=first.isoformat(),
                        expires_at=expires)
            ctx.store.put_record(BACKLOG, row['url'], item)
            seeded.append(item)
    ctx.store.put_record(BACKLOG, '~seeded', {'url': None, 'removed': 'marker', 'at': now.isoformat()})
    return seeded


def backlog_keep(ctx, rows, now=None):
    """Add or refresh unpicked links; a link keeps the expiry it got when first added."""
    now = now or datetime.now(timezone.utc)
    for row in rows:
        old = ctx.store.get_record(BACKLOG, row['url']) or {}
        live = old if old and not old.get('removed') else {}
        item = {k: row.get(k) for k in _BACKLOG_FIELDS if row.get(k) is not None}
        days = backlog_days(ctx, row.get('search_kind'))
        item.update(added_at=live.get('added_at', now.isoformat()),
                    expires_at=live.get('expires_at') or (now + timedelta(days=days)).isoformat())
        ctx.store.put_record(BACKLOG, row['url'], item)


def backlog_drop(ctx, urls, reason):
    """Tombstone links that were picked, expired, went stale or were read meanwhile."""
    at = datetime.now(timezone.utc).isoformat()
    for url in urls:
        old = ctx.store.get_record(BACKLOG, url)
        if old and not old.get('removed'):
            ctx.store.put_record(BACKLOG, url, {'url': url, 'removed': reason, 'removed_at': at})
