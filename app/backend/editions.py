"""Edition ledger: what each successful export added compared with the one before it.

One entry per export, kept in <state>/editions.json, holding the stable keys of what that
export contained. Comparing an entry with the previous one gives "new since last run":

  links      URL of every collected link (source history)
  documents  URL of every document the pipeline read
  records    figure record id (one extracted number with its quote)
  signals    insight id (one AI point with its quote)
  articles   source document sha256 (one article per document)
  cells      company|indicator|period -> value shown in the data table (detects changed numbers)

Rule-based, no AI. The ledger is saved only after the export files are written, so a failed
export never becomes an edition.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

KINDS = ('links', 'documents', 'records', 'signals', 'articles')


def keys_of(dashboard, history):
    cells = {}
    for cell in dashboard.get('cells') or []:
        for row in cell.get('history') or []:
            if row.get('value') is not None and row.get('period'):
                cells[f"{cell['company_id']}|{cell['indicator_id']}|{row['period']}"] = {
                    'value': row['value'], 'display': row.get('display')}
    news = dashboard.get('news') or {}
    return {
        'links': sorted({row['url'] for row in (history or {}).get('sources') or [] if row.get('url')}),
        'documents': sorted({row['url'] for row in (dashboard.get('ops') or {}).get('document_rows') or [] if row.get('url')}),
        'records': sorted({row['id'] for row in dashboard.get('records') or []}),
        'signals': sorted({row['id'] for row in dashboard.get('signals') or [] if not row.get('historic')}),
        'articles': sorted({row['id'] for row in news.get('articles') or []}),
        'cells': cells,
    }


def _load(path):
    try:
        rows = json.loads(Path(path).read_text(encoding='utf-8'))
        return rows if isinstance(rows, list) else []
    except (OSError, ValueError):
        return []


def _summary(entry):
    return {key: entry.get(key) for key in ('number', 'run', 'completed_at', 'counts')}


def prepare(ledger_path, run, dashboard, history, completed_at=None):
    """Return (edition block for the UI, save function). Call save() only after the export is written."""
    ledger = _load(ledger_path)
    current = keys_of(dashboard, history)
    position = next((i for i, entry in enumerate(ledger) if entry.get('run') == run), None)
    if position is None:
        position = len(ledger)
        entry = {'run': run, 'completed_at': completed_at or datetime.now(timezone.utc).isoformat()}
        ledger.append(entry)
    entry = ledger[position]
    entry['number'] = position + 1
    entry['keys'] = current
    previous = ledger[position - 1] if position else None
    before = (previous or {}).get('keys') or {}
    new = {kind: [key for key in current[kind] if key not in set(before.get(kind) or [])] if previous else []
           for kind in KINDS}
    changed = {}
    for key, now in current['cells'].items():
        old = (before.get('cells') or {}).get(key)
        if previous and old and old.get('value') != now.get('value'):
            changed[key] = {'from': old.get('display') or old.get('value'), 'to': now.get('display') or now.get('value')}
    counts = {kind: len(new[kind]) for kind in KINDS} | {'cells_changed': len(changed)}
    totals = {kind: len(current[kind]) for kind in KINDS}
    entry['counts'] = counts
    entry['totals'] = totals
    edition = {
        'number': entry['number'], 'run': run, 'completed_at': entry['completed_at'],
        'previous': _summary(previous) if previous else None,
        'counts': counts, 'totals': totals, 'new': new, 'changed': changed,
        'runs': [_summary(row) for row in ledger],
    }

    def save():
        path = Path(ledger_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
        temporary.write_text(json.dumps(ledger, ensure_ascii=False) + '\n', encoding='utf-8')
        temporary.replace(path)

    return edition, save


def summaries(ledger_path):
    return [_summary(row) for row in _load(ledger_path)]
