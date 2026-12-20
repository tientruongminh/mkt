"""Spark-kernel entry point. Pipeline executes in a separate Python 3.9 process."""
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from datetime import datetime


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def pipeline_env():
    """Keep server package paths, but exclude the Spark kernel's Python 3.6 libs."""
    env = dict(os.environ)
    legacy = re.compile(r'python3[./\\]6(?:[/\\]|$)', re.I)
    paths = env.get('PYTHONPATH')
    if paths is not None:
        kept = [p for p in paths.split(os.pathsep) if p and not legacy.search(p)]
        if kept:
            env['PYTHONPATH'] = os.pathsep.join(kept)
        else:
            env.pop('PYTHONPATH', None)
    # Use the selected executable's own prefix, not the parent kernel's prefix.
    env.pop('PYTHONHOME', None)
    env['PYTHONUNBUFFERED'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    return env


def stream(command, root):
    # Explicit pipe makes child logs visible in Jupyter cell output.
    env = pipeline_env()
    process = subprocess.Popen(command, cwd=str(root), env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, universal_newlines=True,
                               encoding='utf-8', errors='replace', bufsize=1)
    try:
        for line in process.stdout:
            print(line, end='', flush=True)
        code = process.wait()
        if code:
            raise RuntimeError('Child command stopped (exit {}). See step logs above.'.format(code))
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        process.stdout.close()


def export_ui(root, python39, state, ui_dir=None):
    root, state = Path(root).resolve(), Path(state).resolve()
    ui = Path(ui_dir).resolve() if ui_dir else root / 'app'
    status = state / 'ui_export.json'
    save(status, {'status': 'running', 'public': str(ui / 'public')})
    print('  ui-export   START', flush=True)
    try:
        if not (ui / 'update_data.py').is_file():
            raise ValueError('Missing app/update_data.py. Upload the app folder or set UI_DIR.')
        stream([str(python39), '-u', str(ui / 'update_data.py'), '--state', str(state),
                '--public', str(ui / 'public')], ui)
    except BaseException:
        save(status, {'status': 'failed', 'public': str(ui / 'public'),
                      'message': 'UI export failed. Hadoop receipt is preserved; retry export_ui only.'})
        raise
    save(status, {'status': 'success', 'public': str(ui / 'public'),
                  'completed_at': datetime.utcnow().isoformat() + 'Z'})
    print('  ui-export   DONE', ui / 'public/data/latest.json', flush=True)
    return str(ui / 'public')


def run_all(spark, root, python39, database, hdfs_root, limit=12,
            upload_only=False, resume=False, state=None, loader=None, ui_dir=None):
    root = Path(root).resolve()
    state = Path(state).resolve() if state else root / 'var/notebook-pilot'
    state.mkdir(parents=True, exist_ok=True)
    lock = state / 'end_to_end.lock'
    # Do not let two notebooks change the same export during upload.
    with lock.open('x') as handle:
        handle.write(str(os.getpid()))
    try:
        return _run(spark, root, python39, database, hdfs_root, limit,
                    upload_only, resume, state, loader=loader, ui_dir=ui_dir)
    finally:
        lock.unlink()


def _run(spark, root, python39, database, hdfs_root, limit, upload_only, resume, state, loader=None, ui_dir=None):
    sys.path.insert(0, str(root / 'deploy' / 'hadoop_handoff'))
    from hadoop_loader import HadoopLoader
    if loader is not None:
        if loader.database != database or loader.root != hdfs_root:
            raise ValueError('Loader and notebook configuration differ')
        # Fail before any paid pipeline calls if the manual tables are missing/wrong.
        loader.create_tables()
    receipt_path = state / 'pipeline_ready.json'
    if not upload_only:
        # Invalidate any previous receipt before starting, including preflight failures.
        save(receipt_path, {'status': 'running'})
        try:
            if not 1 <= int(limit) <= 30:
                raise ValueError('limit must be between 1 and 30')
            stream([str(python39), '-c',
                    'import sys; assert sys.version_info >= (3,9), "Need Python 3.9+"; '
                    'import yaml, pymupdf, bs4, pyarrow; print("Python pipeline:", sys.executable)'], root)
            command = [str(python39), '-u', str(root / 'scripts' / 'run_pipeline.py'),
                       'sync', '--limit', str(limit), '--state-dir', str(state)]
            if resume:
                command.append('--resume')
            stream(command, root)
            edition = json.loads((state / 'completed.json').read_text(encoding='utf-8'))
            batch = edition['batch']['id']
            import re
            if not re.fullmatch(r'[A-Za-z0-9_-]+', batch):
                raise ValueError('Invalid batch ID')
            paths = ['review.json', 'completed.json', 'gold/v1/commits/' + batch + '.json']
            receipt = {'status': 'ready', 'batch_id': batch,
                       'files': {p: digest(state / p) for p in paths}}
            save(receipt_path, receipt)
        except BaseException:
            save(receipt_path, {'status': 'failed'})
            raise
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    if receipt.get('status') != 'ready':
        raise ValueError('No successful pipeline export. Run again with upload_only=False.')
    for path, expected in receipt['files'].items():
        if digest(state / path) != expected:
            raise ValueError('Output changed since pipeline completed: ' + path)
    print('  hadoop      START', flush=True)
    if loader is None:
        loader = HadoopLoader(spark, database, hdfs_root)
        loader.create_tables()
    batch = loader.load_gold(state, batch_id=receipt['batch_id'])
    snapshot = loader.load_review(state, batch)
    result = {'batch_id': batch, 'snapshot_id': snapshot, 'database': database,
              'hdfs_root': hdfs_root, 'completed_at': datetime.utcnow().isoformat() + 'Z'}
    if hasattr(loader, 'prefix'):
        result['table_prefix'] = loader.prefix
        result['table_locations'] = loader.locations
    save(state / 'hadoop_loaded.json', result)
    print('  hadoop      DONE', flush=True)
    print('Batch:', batch, '\nSnapshot:', snapshot, '\nDatabase:', database, flush=True)
    result['ui_public'] = export_ui(root, python39, state, ui_dir)
    return result
