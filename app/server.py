"""Run the PoC with the real pipeline and publish its outputs on this computer."""
import argparse
from collections import deque
from datetime import datetime, timezone
from getpass import getpass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import mimetypes
import os
import re
import shutil
import subprocess
import sys
from threading import Lock, Thread
from urllib.parse import unquote, urlsplit
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]      # project root (app/..)
APP = ROOT / 'app'
WEB = APP / 'web'                                 # dashboard and live page served at /
WEB_V2 = APP / 'web-v2'                           # report site served at /v2/ (reports from var/live/reports)
SCRIPTS = ROOT / 'scripts'
DATA = ROOT / 'var' / 'live'                      # state/, runs/, uploads/, logs/
LOGS = DATA / 'logs'                              # one <run id>.log per run
STATE = DATA / 'state'
REPORTS = DATA / 'reports'                        # web-v2 reports written by `python -m mi.report`
MAX_UPLOAD = 64 * 1024 * 1024
# GitLab Pages repository: every successful run is pushed there (MI_PUBLISH_PAGES=0 turns it off).
PAGES_REPO = Path(os.environ.get('MI_PAGES_REPO') or ROOT / 'var' / 'pages')
# Documents read per run: collector.max_documents in config/settings.yaml; MI_DOCUMENTS_PER_RUN overrides it.
DOCUMENTS_PER_RUN = os.environ.get('MI_DOCUMENTS_PER_RUN', '')
ASSETS = {'live.html', 'live.js',
          'market-intelligence.html', 'market-intelligence.js', 'market-demo-config.js'}
RUN_FILE = re.compile(r'/runs/([a-f0-9]{32})/(latest\.json|review\.json|source_history\.json|batch\.json|evidence/[a-f0-9]{64}\.(?:pdf|txt))')
RUN_LOG = re.compile(r'/runs/([a-f0-9]{32})/run\.log')
LOGO_FILE = re.compile(r'logos/[a-z0-9]+\.(?:svg|png|jpg)')   # company badges shown in the bulletin
V2_PAGE = re.compile(r'[a-z0-9-]+\.html|assets/[a-z0-9-]+\.(?:js|css|svg|png|woff2)')
REPORT_ID = r'(?:\d{4}(?:-(?:W\d{2}|\d{2}(?:-\d{2})?))?|nen-\d{4}-\d{2})'   # period ids, plus hand-written baselines
V2_REPORT = re.compile(r'reports/(?:index\.json|' + REPORT_ID + r'/(?:report\.json|[\w.-]+\.pdf))')
SERVER = {'port': None}                             # set in main(); the report step prints its PDF through it
LOCK = Lock()
MAX_LINES = 3000
RUN = {'status': 'idle', 'lines': deque(maxlen=MAX_LINES)}
LAYOUT = {'current': None}                        # RunLayout of the newest run (checklist page)
SECRET = ''


def backend_modules():
    """Fresh copies of the UI export code, so an edited backend takes effect without restarting."""
    import importlib
    import backend.editions, backend.dashboard, backend.watch, backend.sqlite_export
    for module in (backend.editions, backend.dashboard, backend.watch, backend.sqlite_export):
        importlib.reload(module)
    return backend.dashboard, backend.watch, backend.sqlite_export


def write_log(line, stream):
    clean = line.rstrip().replace(SECRET, '[REDACTED]') if SECRET else line.rstrip()
    print(clean, file=stream, flush=True)
    with LOCK:
        RUN['lines'].append(clean)
        # Arrival time per line (UTC ISO) for the live console; kept parallel to `lines`.
        RUN.setdefault('times', deque(maxlen=MAX_LINES)).append(datetime.now(timezone.utc).isoformat(timespec='seconds'))


def export_local(run_id, state):
    # Reuse the same UI payload builder with the completed local batch as input.
    # The Hadoop receipt is only required by the Jupyter orchestrator.
    from backend.storage import LocalFiles, read_marker, read_table
    export_tables = backend_modules()[2].export_tables

    review_bytes = (state / 'review.json').read_bytes()
    review = json.loads(review_bytes)
    edition = json.loads((state / 'completed.json').read_text(encoding='utf-8'))
    batch_id = edition['batch']['id']
    files = LocalFiles(state / 'gold')
    marker = read_marker(files, batch_id)
    tables = {'gold_' + name: read_table(files, marker, name) for name in marker['tables']}
    tables['review_figures'] = review['figure_decisions']
    tables['research_insights'] = review['research_insights']
    snapshot_id = sha256(review_bytes).hexdigest()
    version = sha256((snapshot_id + ':' + batch_id).encode()).hexdigest()
    target = DATA / 'runs' / run_id
    payload = export_tables(state, target, snapshot_id, batch_id, marker['completed_at'], tables,
                            export_version=version, strict=True)
    shutil.copyfile(state / 'review.json', target / 'review.json')
    shutil.copyfile(state / 'source_history.json', target / 'source_history.json')
    shutil.copyfile(state / 'gold' / 'v1' / 'commits' / (batch_id + '.json'), target / 'batch.json')
    history = json.loads((target / 'source_history.json').read_text(encoding='utf-8'))
    return {'batch_id': batch_id, 'snapshot_id': snapshot_id, 'documents': len(review['documents']),
            'figures': len(review['figure_decisions']), 'insights': len(review['research_insights']),
            'visible_figures': len(payload['observations']) + len(payload['review']['candidates']),
            'visible_insights': len(payload['insights']) + len(payload['review']['insights']),
            'sources': len(history['sources']), 'checks': len(history['checks']),
            'edition': {key: payload['dashboard']['run_edition'][key] for key in ('number', 'counts', 'previous')}}


def publish_pages(run_id, out):
    """Push the new edition to the GitLab Pages repo (publish_pages.py). Never fails the run itself."""
    if os.environ.get('MI_PUBLISH_PAGES', '1') == '0':
        out('  pages       SKIPPED  MI_PUBLISH_PAGES=0')
        return 'off'
    if not (PAGES_REPO / '.git').is_dir():
        out(f'  pages       SKIPPED  no Pages repository at {PAGES_REPO.name}')
        return 'off'
    command = [sys.executable, '-u', str(SCRIPTS / 'publish_pages.py'), '--run', run_id, '--repo', str(PAGES_REPO)]
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding='utf-8', errors='replace') as process:
        for line in process.stdout:
            out(line)
        return 'failed' if process.wait() else 'published'


def write_report(run_id, out):
    """Weekly report + quiz for web-v2 (python -m mi.report). Never fails the run itself.

    About 8 model calls a week, cached by input; MI_REPORT_AI=0 builds it from data only."""
    if os.environ.get('MI_REPORT', '1') == '0':
        out('  report      SKIPPED  MI_REPORT=0')
        return 'off'
    command = [sys.executable, '-u', '-m', 'mi.report', '--run-dir', str(DATA / 'runs' / run_id),
               '--out', str(REPORTS), '--kind', os.environ.get('MI_REPORT_KIND', 'week'),
               '--prior-dir', str(WEB_V2 / 'reports')]           # the baseline report is the first point of comparison
    if os.environ.get('MI_REPORT_AI', '1') == '0':
        command.append('--no-ai')
    env = dict(os.environ, PYTHONIOENCODING='utf-8',
               PYTHONPATH=os.pathsep.join(filter(None, [str(ROOT / 'src'), os.environ.get('PYTHONPATH')])))
    with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding='utf-8', errors='replace') as process:
        for line in process.stdout:
            out(line)
        if process.wait():
            out('  report      WARN     report writer stopped; the bulletin is unchanged')
            return 'failed'
    print_report_pdf(out)
    newest = newest_report_id()
    if newest and SERVER['port']:
        out(f"  report      OPEN     http://127.0.0.1:{SERVER['port']}/v2/index.html?r={newest}")
    return 'written'


def newest_report_id():
    """Id of the report the last run wrote (first row of this computer's index.json), or None."""
    try:
        rows = json.loads((REPORTS / 'index.json').read_text(encoding='utf-8')).get('reports') or []
    except (OSError, ValueError):
        return None
    newest = max(rows, key=lambda row: (str(row.get('published', ''))[-4:], str(row.get('published', ''))[3:5],
                                        str(row.get('published', ''))[:2], row.get('number', 0)), default=None)
    report_id = (newest or {}).get('id', '')
    return report_id if re.fullmatch(REPORT_ID, report_id) else None


def find_chrome():
    """Chrome or Chromium for printing the report to PDF; None when the machine has neither."""
    names = [os.environ.get('MI_CHROME'), 'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome']
    for name in filter(None, names):
        found = shutil.which(name) or (name if Path(name).is_file() else None)
        if found:
            return found
    for path in (r'C:\Program Files\Google\Chrome\Application\chrome.exe',
                 r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe'):
        if Path(path).is_file():
            return path
    return None


def print_report_pdf(out):
    """Print the newest report's full version to PDF and list it in index.json. Best effort: never fails the run."""
    chrome, port = find_chrome(), SERVER['port']
    if not chrome or not port:
        out('  report-pdf  SKIPPED  ' + ('no Chrome/Chromium on this machine' if not chrome else 'server port unknown'))
        return
    try:
        index = json.loads((REPORTS / 'index.json').read_text(encoding='utf-8'))
        entry = max(index['reports'], key=lambda row: (row.get('published', '')[-4:], row.get('published', '')[3:5],
                                                         row.get('published', '')[:2], row.get('number', 0)))
        report_id = entry['id']
        if not re.fullmatch(REPORT_ID, report_id):
            raise ValueError('unexpected report id')
        target = REPORTS / report_id / f"MI-So{entry.get('number', 0)}-{report_id}.pdf"
        for old in (REPORTS / report_id).glob('*.pdf'):
            old.unlink()
        url = f'http://127.0.0.1:{port}/v2/ban-day-du.html?r={report_id}'
        subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-pdf-header-footer', '--virtual-time-budget=8000',
                        f'--print-to-pdf={target.resolve()}', url], check=True, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not target.is_file():
            raise RuntimeError('Chrome wrote no file')
        entry['files'] = [{'label': 'Tải PDF', 'href': f'reports/{report_id}/{target.name}'}]
        (REPORTS / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding='utf-8')
        out(f'  report-pdf  DONE     {target.name} {target.stat().st_size // 1024} KB')
    except Exception as error:  # noqa: BLE001 - the PDF is a convenience, the report itself is already written
        out(f'  report-pdf  WARN     {type(error).__name__}: {error}')


def merged_index():
    """Reports written on this computer first, then the ones shipped with the site (e.g. the baseline) not overridden."""
    def read(folder):
        try:
            return json.loads((folder / 'index.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {'reports': []}
    local, shipped = read(REPORTS), read(WEB_V2 / 'reports')
    ids = {row.get('id') for row in local.get('reports', [])}
    merged = dict(shipped, **local)
    merged['schedule'] = dict(shipped.get('schedule') or {}, **(local.get('schedule') or {}))
    merged['reports'] = local.get('reports', []) + [row for row in shipped.get('reports', []) if row.get('id') not in ids]
    return merged


def save_progress(run_id, progress):
    """Checklist snapshot beside the log, so a finished run still shows its ticks."""
    target = LOGS / f'{run_id}.progress.json'
    temporary = target.with_suffix('.tmp')
    temporary.write_text(json.dumps(progress, ensure_ascii=False), encoding='utf-8')
    temporary.replace(target)


def run_local(run_id, *, resume=False, upload=None):
    DATA.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS / f'{run_id}.log').open('w', encoding='utf-8') as log:
        from backend.runlog import RunLayout
        layout = RunLayout(run_id, lambda text: write_log(text, log),
                           on_change=lambda progress: save_progress(run_id, progress))
        LAYOUT['current'] = layout
        out = layout.feed                                               # header, step banners, summary
        try:
            mode = 'upload' if upload is not None else 'resume' if resume else 'auto_collect'
            out(f'  demo        START    run={run_id} mode={mode} utc={datetime.now(timezone.utc).isoformat()}')
            # Owner's choice (13/12/2026): cards that pass the evidence checks are approved automatically.
            env = dict(os.environ, PYTHONIOENCODING='utf-8', MI_AUTO_APPROVE='1')
            state = STATE if upload is None else upload.parent / 'state'
            (state / 'run_summary.json').unlink(missing_ok=True)
            command = [sys.executable, '-u', str(SCRIPTS / 'run_pipeline.py'), 'sync', '--state-dir', str(state)]
            if upload is not None:
                command.extend(['--local-document', str(upload)])
            elif resume:
                command.append('--resume')
            else:
                if DOCUMENTS_PER_RUN.isdigit():
                    command.extend(['--limit', DOCUMENTS_PER_RUN])
            with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace') as process:
                for line in process.stdout:
                    out(line)
                if process.wait():
                    raise RuntimeError('Pipeline dừng. Xem bước báo lỗi trong log.')
            out('  ui-export   START    Building the local UI JSON')
            counts = export_local(run_id, state)
            out('  ui-export   DONE     Local JSON and evidence are ready')
            edition = counts['edition']
            out(f"  edition     DONE     number={edition['number']} " + ' '.join(
                f'{key}_new={value}' for key, value in edition['counts'].items() if key != 'cells_changed')
                + f" cells_changed={edition['counts']['cells_changed']}"
                + (f" previous={edition['previous']['number']}" if edition['previous'] else ' previous=none'))
            try:
                summary = json.loads((state / 'run_summary.json').read_text(encoding='utf-8'))
                out('  summary     DONE     ' + ' '.join(
                    f'{key}={summary[key]}' for key in ('documents', 'new_figures', 'new_insights', 'passages_sent', 'reason')
                    if key in summary))
            except (OSError, ValueError):
                pass
            report = write_report(run_id, out) if upload is None else 'skipped'
            pages = publish_pages(run_id, out) if upload is None else 'skipped'
            receipt = {'id': run_id, 'status': 'completed', 'counts': counts, 'pages': pages, 'report': report,
                       'result': '/runs/' + run_id + '/latest.json'}
            if upload is not None:
                receipt['upload_name'] = RUN['upload_name']
            (DATA / 'runs' / run_id / 'run.json').write_text(json.dumps(receipt), encoding='utf-8')
            out(f'  demo        DONE     utc={datetime.now(timezone.utc).isoformat()}')
            with LOCK:
                RUN.update(receipt)
        except Exception as error:
            out(f'  demo        STOPPED  utc={datetime.now(timezone.utc).isoformat()} {error}')
            with LOCK:
                RUN.update(status='failed', error='Quá trình chạy dừng. Xem log để biết bước lỗi.')


class DemoHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, payload):
        raw = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def send_file(self, path):
        try:
            file = path.open('rb')
        except FileNotFoundError:
            self.send_error(404)
            return
        with file:
            content_type = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
            if path.suffix in {'.html', '.js', '.json', '.txt'}:
                content_type += '; charset=utf-8'
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
            self.send_header('Content-Length', str(os.fstat(file.fileno()).st_size))
            self.end_headers()
            shutil.copyfileobj(file, self.wfile)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/api/run':
            with LOCK:
                snapshot = dict(RUN, lines=list(RUN['lines']), times=list(RUN.get('times') or []))
            self.reply(200, snapshot)
            return
        if path == '/api/progress':
            # Vertical checklist: the running (or newest) run, or ?run=<id> from its saved snapshot.
            query = dict(part.split('=', 1) for part in urlsplit(self.path).query.split('&') if '=' in part)
            wanted = query.get('run', '')
            layout = LAYOUT['current']
            if layout is not None and wanted in {'', layout.run_id}:
                with LOCK:
                    snapshot = layout.progress()
                self.reply(200, snapshot)
                return
            if not wanted:
                logs = sorted(LOGS.glob('*.progress.json'), key=lambda f: f.stat().st_mtime, reverse=True)
                wanted = logs[0].name.split('.')[0] if logs else ''
            if re.fullmatch(r'[a-f0-9]{32}', wanted) and (LOGS / f'{wanted}.progress.json').is_file():
                self.send_file(LOGS / f'{wanted}.progress.json')
                return
            from backend.runlog import STEPS
            self.reply(200, {'id': None, 'status': 'idle', 'steps': [
                {'title': title, 'purpose': purpose, 'status': 'pending'} for title, _, purpose in STEPS]})
            return
        if path in {'/v2', '/v2/'}:
            self.send_response(302)
            self.send_header('Location', '/v2/index.html')
            self.end_headers()
            return
        if path.startswith('/v2/'):
            file = path.removeprefix('/v2/')
            if V2_PAGE.fullmatch(file):
                self.send_file(WEB_V2 / file)
                return
            if file == 'reports/index.json':
                self.reply(200, merged_index())
                return
            if V2_REPORT.fullmatch(file):
                # Reports from runs on this computer first; the sample reports shipped with the site after.
                local = REPORTS / file.removeprefix('reports/')
                self.send_file(local if local.is_file() else WEB_V2 / file)
                return
            self.send_error(404)
            return
        if path == '/api/editions':
            # Successful runs in order (ledger written only after a complete export), newest last.
            from backend.editions import summaries
            self.reply(200, {'editions': summaries(STATE / 'editions.json')})
            return
        if path == '/api/logs':
            entries = []
            for log in LOGS.glob('*.log'):
                if not re.fullmatch(r'[a-f0-9]{32}', log.stem):
                    continue
                try:
                    modified = log.stat().st_mtime
                except FileNotFoundError:
                    continue
                entries.append((modified, log.stem))
            self.reply(200, {'logs': [
                {'id': run_id, 'updated_at': datetime.fromtimestamp(modified, timezone.utc).isoformat()}
                for modified, run_id in sorted(entries, reverse=True)[:20]
            ]})
            return
        log_match = RUN_LOG.fullmatch(path)
        if log_match:
            try:
                raw = (LOGS / (log_match[1] + '.log')).read_bytes()
            except FileNotFoundError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        file = 'live.html' if path in {'/', '/index.html', '/output.html'} else path.removeprefix('/')
        if file in ASSETS or LOGO_FILE.fullmatch(file):
            self.send_file(WEB / file)
            return
        match = RUN_FILE.fullmatch(path)
        if match:
            run_id, name = match.groups()
            folder = DATA / 'runs' / run_id
            # Only expose a complete local export.
            if (folder / 'batch.json').is_file():
                self.send_file(folder / ('data/latest.json' if name == 'latest.json' else name))
                return
        self.send_error(404)

    def watch_decision(self):
        # Follow / dismiss a proposed company or indicator: writes config/watch_overrides.yaml only.
        # No pipeline run and no AI call; the next run uses the new watchlist.
        dashboard, watch, _ = backend_modules()
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 4096:
                raise ValueError('Yêu cầu không hợp lệ.')
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError('Yêu cầu không hợp lệ.')
            entities, topics = dashboard.load_config()
            result = watch.apply(payload, entities, topics)
        except (ValueError, json.JSONDecodeError) as error:
            self.reply(400, {'error': str(error) if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError) else 'Yêu cầu không hợp lệ.'})
            return
        run = payload.get('run')
        if isinstance(run, str) and re.fullmatch(r'[a-f0-9]{32}', run):
            latest = DATA / 'runs' / run / 'data' / 'latest.json'
            if latest.is_file():
                dashboard.rebuild(latest)
                result['rebuilt'] = run
        self.reply(200, result)

    def do_POST(self):
        if self.path not in {'/api/run', '/api/upload', '/api/watch'}:
            self.send_error(404)
            return
        expected = f'http://127.0.0.1:{self.server.server_port}'
        if (self.headers.get('Host') != expected.removeprefix('http://') or
                self.headers.get('Origin') not in {None, expected} or self.headers.get('X-MI-Demo') != 'local'):
            self.reply(403, {'error': 'Mở demo qua địa chỉ 127.0.0.1 được in trong terminal.'})
            return
        if self.path == '/api/watch':
            self.watch_decision()
            return
        if not SECRET:
            self.reply(409, {'error': 'Chưa có API key gateway trong phiên chạy demo.'})
            return
        upload_name = None
        if self.path == '/api/upload':
            if self.headers.get('X-MI-Public-Document') != 'yes':
                self.reply(400, {'error': 'Xác nhận đây là tài liệu công khai trước khi gửi.'})
                return
            upload_name = unquote(self.headers.get('X-MI-File-Name', ''))
            if not 1 <= len(upload_name) <= 200 or any(c in upload_name for c in '/\\\x00\r\n'):
                self.reply(400, {'error': 'Tên file không hợp lệ.'})
                return
            suffix = Path(upload_name).suffix.lower()
            if suffix not in {'.pdf', '.html', '.htm'}:
                self.reply(415, {'error': 'Chọn file PDF hoặc HTML.'})
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                size = 0
            if not 0 < size <= MAX_UPLOAD:
                self.reply(413, {'error': 'File phải có dữ liệu và không vượt quá 64 MB.'})
                return
            self.connection.settimeout(20)
            try:
                raw = self.rfile.read(size)
            except TimeoutError:
                self.reply(408, {'error': 'Quá thời gian nhận file.'})
                return
            pdf = b'%PDF-' in raw[:1024]
            html = re.search(rb'<(?:!doctype\s+html|html\b|head\b|body\b|main\b|article\b)', raw[:65536], re.I)
            if len(raw) != size or not (pdf if suffix == '.pdf' else html and not pdf):
                self.reply(415, {'error': 'Nội dung file không khớp định dạng PDF hoặc HTML.'})
                return
        with LOCK:
            busy = RUN['status'] == 'running'
            if busy:
                run_id = RUN['id']
            else:
                run_id = uuid4().hex
                RUN.clear()
                RUN.update(status='running', id=run_id, lines=deque(maxlen=MAX_LINES))
                if upload_name is not None:
                    RUN['upload_name'] = upload_name
        if busy:
            self.reply(409, {'id': run_id, 'error': 'Đang có một lượt chạy. Theo dõi log bên dưới.'})
            return
        upload = None
        if upload_name is not None:
            safe_name = re.sub(r'[^\w.-]', '_', Path(upload_name).stem)[:64]
            upload = DATA / 'uploads' / run_id / ('input-' + safe_name + suffix)
            try:
                upload.parent.mkdir(parents=True)
                upload.write_bytes(raw)
            except OSError:
                with LOCK:
                    RUN.update(status='failed', error='Không lưu được file trên máy.')
                self.reply(500, {'error': RUN['error']})
                return
        Thread(target=run_local, args=(run_id,), kwargs={'upload': upload}, daemon=True).start()
        self.reply(202, {'id': run_id})


def main():
    global SECRET
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--once', action='store_true', help='Run once from the terminal and exit.')
    parser.add_argument('--resume', action='store_true', help='With --once, process the saved queue without new searches.')
    parser.add_argument('--view', action='store_true',
                        help='Only serve the UI and saved reports: no run dependencies, no API key, runs disabled.')
    args = parser.parse_args()
    if args.resume and not args.once:
        parser.error('--resume requires --once')
    if args.view and args.once:
        parser.error('--view cannot be combined with --once')
    if not (SCRIPTS / 'run_pipeline.py').is_file():
        parser.error('Missing scripts/run_pipeline.py. Run from a complete project checkout.')
    sys.path.insert(0, str(APP))
    if not args.view:
        import yaml, bs4, pymupdf, pyarrow  # Check runtime dependencies before a browser run.
        if not os.environ.get('OPENAI_API_KEY') and sys.stdin.isatty():
            os.environ['OPENAI_API_KEY'] = getpass('Gateway API key (hidden): ')
        SECRET = os.environ.get('OPENAI_API_KEY', '')
    if args.once:
        if not SECRET:
            parser.error('Missing OPENAI_API_KEY')
        run_id = uuid4().hex
        RUN.update(status='running', id=run_id)
        run_local(run_id, resume=args.resume)
        print('Run:', run_id, '|', RUN['status'], flush=True)
        raise SystemExit(0 if RUN['status'] == 'completed' else 1)
    receipts = sorted((DATA / 'runs').glob('*/run.json'), key=lambda p: p.stat().st_mtime, reverse=True)
    if receipts:
        previous = json.loads(receipts[0].read_text(encoding='utf-8'))
        log_path = LOGS / (previous['id'] + '.log')
        with log_path.open(encoding='utf-8') as log:
            RUN.update(previous, lines=deque((line.rstrip() for line in log), maxlen=MAX_LINES))
    SERVER['port'] = args.port
    with ThreadingHTTPServer(('127.0.0.1', args.port), DemoHandler) as server:
        print(f'Open http://127.0.0.1:{server.server_port}/' + ('v2/' if args.view else 'live.html'), flush=True)
        newest = newest_report_id()
        print(f'Báo cáo (web-v2): http://127.0.0.1:{server.server_port}/v2/index.html'
              + (f'?r={newest}' if newest else '') + '  ·  chạy pipeline: /v2/chay-pipeline.html', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
