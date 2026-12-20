import json
import os
from pathlib import Path
from urllib.parse import urlsplit

mode = os.environ.get('MI_DATA_MODE', 'static')
if mode not in ('static', 'api'):
    raise SystemExit('MI_DATA_MODE must be static or api')
if mode == 'static':
    latest = Path('public/data/latest.json')
    if not latest.is_file():
        raise SystemExit('No exported data. Run EXPORT_UI.ps1 in market-intel-local, then commit public/data and public/evidence.')
    data = json.loads(latest.read_text(encoding='utf-8'))
    if data.get('schema_version') != 1 or not data.get('batch', {}).get('id'):
        raise SystemExit('Invalid exported batch')
    Path('public/mi-config.js').write_text('window.MI_API_BASE = "";\nwindow.MI_DATA_URL = "./data/latest.json";\n', encoding='utf-8')
    raise SystemExit(0)

url = os.environ.get('MI_API_BASE', '').rstrip('/')
parts = urlsplit(url)
if (parts.scheme != 'https' or not parts.hostname or parts.username or parts.password
        or parts.path or parts.query or parts.fragment):
    raise SystemExit('Set MI_API_BASE to the HTTPS backend origin, e.g. https://mi-api.company.net')
Path('public/mi-config.js').write_text('window.MI_API_BASE = ' + json.dumps(url) + ';\n', encoding='utf-8')
