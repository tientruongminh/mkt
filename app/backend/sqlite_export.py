"""Publish a completed personal SQLite snapshot as static Pages JSON + evidence.

Runs offline after the pipeline, not inside a browser or a long-running server.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import uuid

from . import editions


def readable_html(raw: bytes, digest: str) -> bytes:
    """A saved web page as plain readable text: title, original link, article text. The raw HTML is never
    served (it is untrusted and unreadable as .txt); its sha256 is kept so the text can be traced to it."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:  # minimal fallback: drop tags
        text = re.sub(r'(?is)<(script|style|noscript)[^>]*>.*?</\1>|<[^>]+>', ' ', raw.decode('utf-8', 'replace'))
        return re.sub(r'[ \t]*\n\s*', '\n', re.sub(r'[ \t]+', ' ', text)).strip().encode('utf-8')
    soup = BeautifulSoup(raw, 'html.parser')
    title = soup.title.get_text(' ', strip=True) if soup.title else ''
    link = soup.find('link', rel='canonical') or soup.find('meta', property='og:url')
    origin = (link.get('href') or link.get('content') or '') if link else ''
    for node in soup(['script', 'style', 'noscript', 'nav', 'footer', 'header', 'aside', 'form']):
        node.decompose()
    root = soup.find('article') or soup.find('main') or soup.body or soup
    lines = []
    for node in root.find_all(['h1', 'h2', 'h3', 'h4', 'p', 'li', 'figcaption', 'tr']):
        if node.find_parent(['li', 'tr']) is not None:
            continue
        cells = node.find_all(['th', 'td'], recursive=False) if node.name == 'tr' else None
        text = ' | '.join(c.get_text(' ', strip=True) for c in cells) if cells else node.get_text(' ', strip=True)
        if text and (not lines or lines[-1] != text):
            lines.append(('## ' if node.name in {'h1', 'h2', 'h3', 'h4'} else '') + text)
    head = [title, f'Nguồn gốc: {origin}' if origin.startswith('https://') else '',
            f'Bản lưu dạng văn bản (đã bỏ mã HTML) · sha256 của trang đã tải: {digest}', '']
    return '\n'.join([line for line in head if line is not None] + lines).strip().encode('utf-8') + b'\n'
from .batch import batch_payload
from .dashboard import build_dashboard, check_dashboard


def atomic_write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    temporary.write_bytes(raw)
    temporary.replace(path)


def export(database, state, public):
    database, state, public = Path(database).resolve(), Path(state).resolve(), Path(public).resolve()
    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as db:
        db.execute('BEGIN')
        batch = db.execute('SELECT b.snapshot_id,b.batch_id,b.completed_at FROM batches b JOIN current_snapshot c ON b.snapshot_id=c.snapshot_id').fetchone()
        if not batch:
            raise ValueError('No completed SQLite snapshot')
        snapshot, batch_id, completed_at = batch
        tables = {}
        for kind, payload in db.execute('SELECT kind,payload FROM records WHERE snapshot_id=? ORDER BY row_number', (snapshot,)):
            tables.setdefault(kind, []).append(json.loads(payload))
    return export_tables(state, public, snapshot, batch_id, completed_at, tables)


def export_tables(state, public, snapshot, batch_id, completed_at, tables, export_version=None, strict=False):
    """strict: fail instead of publishing a batch without a complete dashboard view (demo runs)."""
    state, public = Path(state).resolve(), Path(public).resolve()
    if not re.fullmatch(r'[0-9a-f]{64}', snapshot):
        raise ValueError('Invalid snapshot ID')
    evidence_files = {}

    def evidence(digest, page=None):
        if not re.fullmatch(r'[0-9a-f]{64}', digest or ''):
            raise ValueError('Invalid evidence hash')
        path = state / 'originals/originals' / digest
        if not path.is_file():
            path = state / 'gold/v1/originals/sha256' / (digest + '.pdf')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Evidence checksum mismatch')
        pdf = b'%PDF-' in raw[:1024]
        # Do not serve untrusted HTML as an active page on the UI origin.
        extension = '.pdf' if pdf else '.txt'
        relative = 'evidence/' + digest + extension
        evidence_files[relative] = raw if pdf else readable_html(raw, digest)
        return './' + relative + (f'#page={page}' if pdf and isinstance(page, int) and page > 0 else '')

    reader = lambda name: tables.get('gold_' + name, [])
    marker = {'batch_id': batch_id, 'completed_at': completed_at,
              'tables': {key[5:]: {} for key in tables if key.startswith('gold_')}}
    result = batch_payload(None, marker, lambda kind, row, digest, page: evidence(digest, page), reader=reader)
    candidates, insights = [], []
    figure_fields = ('id', 'company_id', 'metric', 'period', 'period_type', 'period_start', 'period_end',
                     'raw_value', 'raw_unit', 'value', 'unit', 'display_text', 'qualifier', 'decision',
                     'reason', 'page', 'source_wording', 'file_version_id', 'document_id', 'publisher',
                     'entity_scope', 'value_type', 'approval_mode')
    for row in tables.get('review_figures', []):
        if row.get('decision') != 'under_review' or row.get('raw_value') in (None, ''):
            continue
        digest = (row.get('source') or {}).get('sha256') or row.get('file_version_id', '').rsplit('-', 1)[-1]
        item = {key: row.get(key) for key in figure_fields}
        item['source_url'] = evidence(digest)
        candidates.append(item)
    insight_fields = ('id', 'company_id', 'company_name', 'indicator_id', 'indicator_label', 'topic_id',
                      'headline', 'summary', 'period', 'report_period', 'status', 'approval_mode')
    source_fields = ('page', 'quote', 'title', 'publisher', 'sha256', 'file_version_id', 'document_id', 'content_type')
    for row in tables.get('research_insights', []):
        if row.get('status') != 'under_review' and not (row.get('status') == 'approved' and row.get('approval_mode') == 'automatic'):
            continue
        item = {key: row.get(key) for key in insight_fields}
        source = row.get('source') or {}
        item['source'] = {key: source.get(key) for key in source_fields}
        digest = source.get('sha256') or row.get('file_version_id', '').rsplit('-', 1)[-1]
        item['source']['url'] = evidence(digest)
        insights.append(item)
    result['review'] = {'snapshot_id': snapshot, 'pending': len(candidates), 'candidates': candidates, 'insights': insights}
    result['export_version'] = export_version or snapshot
    save_edition = None
    try:
        # Curated executive/risk view (deterministic, no AI). The raw tables above stay unchanged.
        history_path = state / 'source_history.json'
        history = json.loads(history_path.read_text(encoding='utf-8')) if history_path.is_file() else None
        review_path = state / 'review.json'
        review = json.loads(review_path.read_text(encoding='utf-8')) if review_path.is_file() else None
        result['dashboard'] = build_dashboard(result, history, review)
        # Edition: what this export adds compared with the previous one (demo: one folder per run).
        run = public.name if re.fullmatch(r'[0-9a-f]{32}', public.name) else result['export_version'][:16]
        result['dashboard']['run_edition'], save_edition = editions.prepare(
            state / 'editions.json', run, result['dashboard'], history)       # stamped with the export time
        check_dashboard(result['dashboard'])
    except Exception as error:  # The batch is still valid without the curated view.
        if strict:
            raise
        save_edition = None      # an incomplete view is not an edition
        print('Dashboard view skipped:', type(error).__name__, error, flush=True)
    raw =(json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    # Validate everything first; latest changes only after evidence and versioned JSON exist.
    for relative, data in evidence_files.items():
        atomic_write(public / relative, data)
    atomic_write(public / 'data/snapshots' / (result['export_version'] + '.json'), raw)
    atomic_write(public / 'data/latest.json', raw)
    if save_edition:
        save_edition()          # only now: a failed export never becomes an edition
    print('Pages export:', public / 'data/latest.json', '| PDF/text:', len(evidence_files), flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', required=True)
    parser.add_argument('--state', required=True)
    parser.add_argument('--public', default='public')
    args = parser.parse_args()
    export(args.database, args.state, args.public)
