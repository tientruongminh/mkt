"""Export a Hadoop-confirmed pipeline batch for Pages; requires Python 3.9+."""
import argparse
import hashlib
import json
from pathlib import Path
from backend.sqlite_export import export_tables
from backend.storage import LocalFiles, read_marker, read_table


def update(state, public):
    state = Path(state).resolve()
    loaded = json.loads((state / 'hadoop_loaded.json').read_text(encoding='utf-8'))
    raw = (state / 'review.json').read_bytes()
    snapshot = hashlib.sha256(raw).hexdigest()
    if snapshot != loaded['snapshot_id']:
        raise ValueError('review.json differs from the snapshot successfully loaded into Hadoop')
    review = json.loads(raw)
    files = LocalFiles(state / 'gold')
    marker = read_marker(files, loaded['batch_id'])
    tables = {'gold_' + name: read_table(files, marker, name) for name in marker['tables']}
    tables['review_figures'] = review.get('figure_decisions', [])
    tables['research_insights'] = review.get('research_insights', [])
    version = hashlib.sha256((snapshot + ':' + loaded['batch_id']).encode()).hexdigest()
    return export_tables(state, public, snapshot, loaded['batch_id'], marker['completed_at'], tables, export_version=version)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Export UI files only; no AI, Spark or Git push.')
    parser.add_argument('--state', type=Path, default=Path(__file__).resolve().parents[1] / 'var' / 'notebook-pilot')
    parser.add_argument('--public', type=Path, default=Path(__file__).resolve().parents[1] / 'var' / 'notebook-public')
    args = parser.parse_args()
    update(args.state, args.public)
