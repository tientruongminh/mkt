"""Curate a UI batch into the executive / risk dashboard view.

Runs inside the export step, after the batch payload is built and before latest.json is written.
It never calls the LLM: it only normalises, filters and groups what the pipeline already produced,
so the same batch always gives the same dashboard.

Layout contract kept for the UI:
- competitors are rows, indicators are columns (grouped by topic);
- the pinned rows are the benchmark (Home Credit) and the tier-1 competitors;
- every other company (new competitors, parent banks, unknown) goes to the "other" group.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import unquote, urlsplit

try:
    import yaml
except ImportError:  # The export still works with built-in defaults.
    yaml = None

CONFIG = Path(__file__).resolve().parents[2] / 'config'
# Pinned comparison group, read from entities.yaml (benchmark + active tier-0/1 competitors) on every build.
CORE_ORDER = ['hc', 'fe', 'hds', 'mc']
PCT_METRICS = {'npl_ratio', 'loan_growth', 'disbursement_growth'}
LEVEL_PCT = {'npl_ratio'}
RISK_TOPICS = ['npl', 'provisions', 'writeoffs']
TOPIC_PRIORITY = {topic: index for index, topic in enumerate(RISK_TOPICS + ['growth', 'profit', 'disbursement', 'other'])}

DEFAULT_TOPICS = [
    ('npl', 'Nợ xấu', ['npl_ratio', 'npl_balance']),
    ('growth', 'Tăng trưởng dư nợ', ['loan_growth', 'gross_loans']),
    ('disbursement', 'Giải ngân', ['disbursement', 'disbursement_growth']),
    ('provisions', 'Chi phí dự phòng', ['provision_expense']),
    ('writeoffs', 'Nợ đã xử lý', ['write_offs']),
    ('profit', 'Lợi nhuận', ['pre_tax_profit']),
]
DEFAULT_LABELS = {
    'npl_ratio': 'Tỷ lệ nợ xấu', 'npl_balance': 'Dư nợ xấu', 'loan_growth': 'Tăng trưởng dư nợ',
    'gross_loans': 'Dư nợ cho vay', 'disbursement': 'Doanh số giải ngân', 'disbursement_growth': 'Tăng trưởng giải ngân',
    'provision_expense': 'Chi phí dự phòng', 'write_offs': 'Nợ đã xử lý', 'pre_tax_profit': 'Lợi nhuận trước thuế',
}
SHORT_LABELS = {
    'npl_ratio': 'Tỷ lệ NPL', 'npl_balance': 'Dư nợ xấu', 'loan_growth': 'Tăng trưởng dư nợ',
    'gross_loans': 'Dư nợ cho vay', 'disbursement': 'Giải ngân', 'disbursement_growth': 'Tăng trưởng giải ngân',
    'provision_expense': 'Chi phí dự phòng', 'write_offs': 'Nợ đã xử lý', 'pre_tax_profit': 'LNTT',
}
RULES_VI = {
    'Ratio is not balance': 'Tỷ lệ không phải số dư.',
    'Definitions differ': 'Định nghĩa nợ xấu có thể khác nhau giữa các công ty.',
    'Group is not subsidiary': 'Số hợp nhất của ngân hàng mẹ không phải số của công ty tài chính con.',
    'Period is not publication date': 'Kỳ số liệu khác ngày công bố.',
    'Loan book is not disbursement': 'Dư nợ không phải doanh số giải ngân.',
    'Company is not market': 'Số của một công ty không phải số của thị trường.',
    'Whole book is not product': 'Toàn danh mục khác với từng sản phẩm.',
    'A compound rate is not an annual rate': 'Tốc độ kép (CAGR) không phải tốc độ một năm.',
}
REVIEW_REASONS = {
    'analyst_approval_required': 'Chờ analyst duyệt',
    'value_or_unit_unresolved': 'Chưa chuẩn hóa giá trị hoặc đơn vị',
    'source_period_unresolved': 'Chưa xác định kỳ số liệu',
    'scope_unresolved': 'Chưa rõ phạm vi (riêng lẻ hay hợp nhất)',
    'confirm_source_definition_and_denominator': 'Cần xác nhận định nghĩa và mẫu số',
    'gross_net_or_portfolio_unresolved': 'Chưa rõ gộp/ròng hoặc danh mục',
    'value_token_unresolved': 'Không tách được giá trị',
    'subject_unresolved': 'Chưa rõ công ty',
    'unresolved_row_column_or_units': 'Bảng: chưa rõ hàng, cột hoặc đơn vị',
    'conflicting_subject_context': 'Đoạn nguồn nhắc công ty khác',
    'growth_basis_unresolved': 'Chưa rõ mốc so sánh tăng trưởng',
    'quote_or_location_unresolved': 'Chưa định vị được câu trích',
}
EXCLUSIONS = {
    'no_period': 'Chưa xác định kỳ',
    'subject': 'Chủ thể chưa chắc chắn',
    'no_value': 'Không tách được giá trị số',
    'unit_mismatch': 'Đơn vị không khớp chỉ tiêu',
    'change_not_level': 'Là mức thay đổi, không phải mức',
    'before_scope': 'Trước kỳ theo dõi (FY2023)',
}
SCOPES = {'consolidated': 'Hợp nhất', 'standalone': 'Riêng lẻ', 'bank_only': 'Riêng ngân hàng', 'company': 'Công ty'}
ROLE_LABELS = {'benchmark': 'Mốc so sánh', 'competitor': 'Đối thủ', 'parent': 'Ngân hàng mẹ', 'sector': 'Toàn ngành'}
EMPTY_LABELS = {'not_searched': 'Chưa tìm kiếm', 'under_review': 'Tài liệu chờ rà soát', 'no_disclosure_found': 'Không công bố'}


def _pipeline_config():
    """The pipeline's own config reader (it merges watch_overrides.yaml), loaded by path."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('mi_config', CONFIG.parent / 'src' / 'mi' / 'core' / 'config.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_PUBLISHED = None


def _published_rules():
    """The collector's publication-date rules (stdlib only at import), loaded by path."""
    global _PUBLISHED
    if _PUBLISHED is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'mi_published', CONFIG.parent / 'src' / 'mi' / 'collector' / 'published.py')
        _PUBLISHED = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_PUBLISHED)
    return _PUBLISHED


def published_of(row):
    """{'at', 'precision', 'source'} for a source_history row, or None.

    Stored dates come from the page itself or the URL; rows collected before dates were kept
    still get a URL date here.
    """
    meta = row.get('metadata') or {}
    at = row.get('published_at')
    if at:
        return {'at': at, 'precision': meta.get('published_precision') or ('datetime' if 'T' in at else 'day'),
                'source': meta.get('published_source') or 'page'}
    guess = _published_rules().from_url(row.get('url') or '')
    return {'at': guess['published_at'], 'precision': guess['published_precision'], 'source': 'url'} if guess else None


def read_config(name):
    if yaml is None or not (CONFIG / name).is_file():
        return {}
    return _pipeline_config().load_yaml(name, CONFIG)


def core_order(entities):
    """Benchmark first, then active tier-1 competitors in file order."""
    rows = list(entities.values())
    bench = [row['id'] for row in rows if row.get('role') == 'benchmark']
    peers = [row['id'] for row in rows if row.get('role') == 'competitor' and row.get('active')
             and int(row.get('tier') if row.get('tier') is not None else 9) <= 1]
    return (bench + peers) or ['hc', 'fe', 'hds', 'mc']


def load_config():
    """Entities and indicator dictionary from the pipeline config, with defaults if unavailable."""
    entities, topics = {}, []
    for row in read_config('entities.yaml').get('entities', []):
        entities[row['id']] = row
    if read_config('indicators.yaml'):
        data = read_config('indicators.yaml')
        rows = {row['id']: row for row in data.get('indicators', []) if isinstance(row, dict) and row.get('id')}
        labels = {key: row.get('label_vi') for key, row in rows.items()}
        for topic in data.get('topics', []):
            topics.append({
                'id': topic['id'], 'label': topic.get('label_vi') or topic['id'],
                'indicators': [indicator_meta(key, rows.get(key, {}), labels.get(key)) for key in topic.get('indicators', [])],
                'rules': [{'level': level, 'text': RULES_VI.get(text, text)} for level, text in topic.get('rules') or []],
            })
    if not topics:
        topics = [{'id': topic, 'label': label, 'rules': [],
                   'indicators': [indicator_meta(key, {}, None) for key in keys]}
                  for topic, label, keys in DEFAULT_TOPICS]
    return entities, topics


def indicator_meta(key, row, label):
    """Everything the UI needs to pick a chart template for an indicator it has never seen."""
    unit = str(row.get('unit') or ('%' if key in PCT_METRICS else 'VND bn'))
    polarity = row.get('higher_is_better')
    return {'id': key, 'label': label or row.get('label_vi') or DEFAULT_LABELS.get(key, key),
            'short': SHORT_LABELS.get(key, label or key),
            'kind': 'pct' if unit == '%' else 'amount', 'unit': unit,
            'measure': row.get('measure') or ('ratio' if unit == '%' else 'stock'),
            'time_basis': row.get('time_basis') or '',
            'higher_is_better': polarity if isinstance(polarity, bool) else None,
            'chart': row.get('chart') if row.get('chart') in ('stat', 'bars', 'trend') else None,
            'definition': row.get('definition') or ''}


NUMBER = re.compile(r'\d+(?:[.,]\d+)*')


def parse_number(text):
    token = NUMBER.search(text or '')
    if not token:
        return None
    raw = token.group()
    if re.fullmatch(r'\d{1,3}(?:[.,]\d{3})+', raw):
        raw = re.sub(r'[.,]', '', raw)  # thousands separators: 961,414 or 16.600
    elif raw.count(',') == 1 and '.' not in raw:
        raw = raw.replace(',', '.')  # Vietnamese decimal comma
    else:
        raw = raw.replace(',', '')
    try:
        return float(raw)
    except ValueError:
        return None


def normalise_value(row):
    """Value in the indicator's unit: percent, or billions of VND."""
    text = ' '.join(str(row.get(key) or '') for key in ('raw_value', 'raw_unit', 'display_text'))
    lowered = text.lower()
    if row.get('value') is not None and row.get('unit') in ('%', 'VND bn'):
        return float(row['value']), row['unit']
    value = parse_number(str(row.get('raw_value') or '')) or parse_number(row.get('display_text'))
    if value is None:
        return None, None
    if '%' in text:
        return value, '%'
    if re.search(r'trillion|nghìn tỷ|ngàn tỷ', lowered):
        return value * 1000, 'VND bn'
    if re.search(r'billion|tỷ|\bbn\b', lowered):
        return value, 'VND bn'
    return value, None


def qualifier_of(text):
    lowered = (text or '').lower()
    if re.search(r'more than|over |surpass|exceed|above|hơn|vượt|trên', lowered):
        return 'hơn'
    if re.search(r'nearly|almost|around|about|approximately|gần|khoảng|xấp xỉ', lowered):
        return 'gần'
    if re.search(r'below|under|less than|dưới|thấp hơn', lowered):
        return 'dưới'
    return ''


def fmt_number(value, decimals):
    text = f'{value:,.{decimals}f}'
    return text.replace(',', '§').replace('.', ',').replace('§', '.')


def display_of(value, unit, qualifier=''):
    if unit == '%':
        text = fmt_number(value, 2 if abs(value) < 10 and round(value, 1) != value else 1).rstrip('0').rstrip(',') + '%'
    elif value >= 10000:
        text = fmt_number(value / 1000, 1).rstrip('0').rstrip(',') + ' nghìn tỷ'
    else:
        text = fmt_number(value, 0) + ' tỷ'
    return (qualifier + ' ' + text).strip()


def normalise_period(period, period_type=None):
    """FY2024 stays; year-end YTD becomes the fiscal year (change versus the start of the year)."""
    if not period:
        return None, None, ''
    match = re.search(r'(20\d{2})', str(period))
    year = int(match.group(1)) if match else None
    note = ''
    ytd = re.fullmatch(r'YTD (20\d{2})-12', str(period))
    if ytd:
        return 'FY' + ytd.group(1), year, 'so với đầu năm'
    if str(period).startswith('YTD'):
        month = re.search(r'-(\d{2})', str(period))
        return str(period), year, ('lũy kế đến tháng ' + month.group(1).lstrip('0')) if month else 'lũy kế'
    return str(period), year, note


def period_label(period):
    if not period:
        return 'Chưa rõ kỳ'
    match = re.fullmatch(r'FY(20\d{2})', period)
    if match:
        return 'Năm ' + match.group(1)
    match = re.fullmatch(r'(Q[1-4])\s*(20\d{2})', period) or re.fullmatch(r'(20\d{2})\s*(Q[1-4])', period)
    return period.replace('YTD', 'Lũy kế') if not match else period


def period_key(period):
    year = re.search(r'(20\d{2})', period or '')
    quarter = re.search(r'Q([1-4])', period or '')
    return (int(year.group(1)) if year else 0, int(quarter.group(1)) if quarter else 4, period or '')


def evidence_url(url, page, content_type=None):
    base = (url or '').split('#', 1)[0]
    if not re.fullmatch(r'\./evidence/[0-9a-f]{64}\.(?:pdf|txt)', base):
        return None
    return base + (f'#page={page}' if base.endswith('.pdf') and isinstance(page, int) and page > 0 else '')


def build_records(batch, period_from):
    records = []
    for row in batch.get('observations') or []:
        source = row.get('source') or {}
        period, year, note = normalise_period(row.get('period'))
        records.append({
            'id': row['id'], 'company_id': row['company_id'], 'indicator_id': row['indicator_id'],
            'period': period, 'year': year, 'period_note': note, 'value': row.get('value'), 'unit': row.get('unit'),
            'display': row.get('display'), 'qualifier': row.get('qualifier') or '', 'scope': '', 'scope_label': '',
            'status': 'approved' if row.get('status') != 'test_fixture' else 'test', 'review_reasons': [], 'issues': [],
            'quote': source.get('quote'), 'page': source.get('page'),
            'source': {'title': source.get('title'), 'publisher': source.get('publisher'), 'sha256': source.get('sha256'),
                       'url': evidence_url(source.get('url'), source.get('page'))},
        })
    for row in (batch.get('review') or {}).get('candidates') or []:
        reasons = [part.strip() for part in (row.get('reason') or '').split(';') if part.strip()]
        metric = row.get('metric')
        value, unit = normalise_value(row)
        period, year, note = normalise_period(row.get('period'), row.get('period_type'))
        wording = ' '.join(str(row.get(key) or '') for key in ('display_text', 'raw_value'))
        qualifier = qualifier_of(row.get('display_text'))
        issues = []
        if not period:
            issues.append('no_period')
        elif year and period_from and year < period_from:
            issues.append('before_scope')
        if {'subject_unresolved', 'conflicting_subject_context'} & set(reasons):
            issues.append('subject')
        if value is None or 'value_token_unresolved' in reasons:
            issues.append('no_value')
        elif (metric in PCT_METRICS) != (unit == '%') or unit is None:
            issues.append('unit_mismatch')
        if metric in LEVEL_PCT and re.search(r'declin|increas|decreas|improv|rose|fell|giảm|tăng', wording, re.I):
            issues.append('change_not_level')
        digest = re.search(r'([0-9a-f]{64})', row.get('source_url') or '')
        records.append({
            'id': row['id'], 'company_id': row.get('company_id'), 'indicator_id': metric,
            'period': period, 'year': year, 'period_note': note, 'value': value, 'unit': unit,
            'display': display_of(value, unit, qualifier) if value is not None and unit else (row.get('display_text') or ''),
            'qualifier': qualifier, 'scope': row.get('entity_scope') or '',
            'scope_label': SCOPES.get(row.get('entity_scope') or '', ''),
            'status': 'pending', 'review_reasons': [REVIEW_REASONS.get(code, code) for code in reasons],
            'review_codes': reasons, 'issues': issues, 'quote': row.get('source_wording'), 'page': row.get('page'),
            'source': {'title': None, 'publisher': row.get('publisher'), 'sha256': digest.group(1) if digest else None,
                       'url': evidence_url(row.get('source_url'), row.get('page'))},
        })
    # Merge duplicates: same company, indicator, period, value and unit, keeping every source page.
    merged = {}
    for record in records:
        if record['issues'] or record['value'] is None:
            key = ('raw', record['id'])
        else:
            key = (record['company_id'], record['indicator_id'], record['period'], round(record['value'], 3), record['unit'])
        if key not in merged:
            merged[key] = dict(record, evidence=[])
        target = merged[key]
        if record['status'] == 'approved' and target['status'] != 'approved':
            evidence = target['evidence']
            merged[key] = target = dict(record, evidence=evidence)
        target['evidence'].append({'page': record['page'], 'quote': record['quote'], 'url': record['source']['url'],
                                   'publisher': record['source']['publisher'], 'record_id': record['id']})
    result = list(merged.values())
    for record in result:
        record['eligible'] = not record['issues'] and record['value'] is not None
        record['issue_labels'] = [EXCLUSIONS[code] for code in record['issues']]
    return result


def rank(record):
    """Best representative for a cell: approved, company-level scope, most sources, fewest open questions."""
    scope_rank = {'company': 0, 'standalone': 1, '': 1, 'unknown': 1, 'bank_only': 2, 'consolidated': 3}
    return (record['status'] != 'approved', scope_rank.get(record['scope'], 1), -len(record['evidence']),
            len(record.get('review_codes') or []))


# ---------- News desk: the front page of the daily edition ----------
VN_TIME = timezone(timedelta(hours=7))
PUBLISHERS = {
    'cafef.vn': 'CafeF', 'cafebiz.vn': 'CafeBiz', 'vnexpress.net': 'VnExpress', 'baodautu.vn': 'Báo Đầu tư',
    'thanhnien.vn': 'Thanh Niên', 'tuoitre.vn': 'Tuổi Trẻ', 'znews.vn': 'Znews', 'dantri.com.vn': 'Dân trí',
    'vietstock.vn': 'Vietstock', 'baomoi.com': 'Báo Mới', 'theinvestor.vn': 'The Investor', 'vir.com.vn': 'VIR',
    'congluan.vn': 'Công Luận', 'thanhtra.com.vn': 'Thanh tra', 'tinnhanhchungkhoan.vn': 'Tin nhanh Chứng khoán',
    'vneconomy.vn': 'VnEconomy', 'baochinhphu.vn': 'Báo Chính phủ', 'vov.vn': 'VOV', 'moneyf.vn': 'MoneyF',
    'doanhnghiepbiz.vn': 'Doanh nghiệp Biz', 'doanhnhanvn.vn': 'Doanh nhân VN', 'nguoiquansat.vn': 'Người Quan sát',
    'homecredit.vn': 'Home Credit', 'homecredit.net': 'Home Credit Group', 'vpbank.com.vn': 'VPBank',
    'hdbank.com.vn': 'HDBank', 'mbbank.com.vn': 'MB', 'fecredit.com.vn': 'FE CREDIT', 'vietcredit.com.vn': 'VietCredit',
    'visrating.com': 'VIS Rating', 'fiinratings.vn': 'FiinRatings', 'fiingroup.vn': 'FiinGroup', 'fiinresearch.vn': 'FiinResearch',
    'fiingate.vn': 'FiinGate', 'fiinpro.com': 'FiinPro', 'hnx.vn': 'HNX', 'sbv.gov.vn': 'NHNN', 'vnba.org.vn': 'Hiệp hội Ngân hàng',
    'vcci.com.vn': 'VCCI', 'vcc.gov.vn': 'Ủy ban Cạnh tranh', 'luatvietnam.vn': 'Luật Việt Nam', 'prnewswire.com': 'PR Newswire',
    'tmr.vn': 'TMR', 'vdsc.com.vn': 'Rồng Việt (VDSC)', 'fpts.com.vn': 'FPTS', 'vietcap.com.vn': 'Vietcap', 'phs.vn': 'PHS',
    'gtht.com.vn': 'Guotai Junan VN', 'shinhanfinance.com.vn': 'Shinhan Finance', 'tala.co': 'Tala', 'div.gov.vn': 'DIV',
    'thoibaonganhang.vn': 'Thời báo Ngân hàng', 'vietnamnews.vn': 'Việt Nam News', 'vietnam.vn': 'Vietnam.vn',
    'vietnambiz.vn': 'VietnamBiz', 'vietnamplus.vn': 'VietnamPlus', 'thitruongbiz.vn': 'Thị trường Biz', 'investing.com': 'Investing.com',
    'hdsaison.com.vn': 'HD SAISON', 'smfg.co.jp': 'SMFG', 'mediacdn.vn': 'CafeF', 'scbx.com': 'SCBX', 'nhandan.vn': 'Nhân Dân',
    'tapchikinhtetaichinh.vn': 'Tạp chí Kinh tế Tài chính', 'quanlynhanuoc.vn': 'Quản lý Nhà nước', 'visa.com.vn': 'Visa',
}
NEWS_TOPICS = [
    ('risk', 'Rủi ro & nợ xấu', r'nợ xấu|\bnpl\b|dự phòng|rủi ro|nợ quá hạn|bad debt|non-performing|provision|write-?off|vỡ nợ|xử lý nợ|lừa đảo|sự cố|incident'),
    ('regulation', 'Quy định', r'ngân hàng nhà nước|\bnhnn\b|quy định|luật|nghị định|thông tư|decree|circular|regulat|central bank|state bank|chính phủ|quốc hội|hạn mức'),
    ('results', 'Kết quả kinh doanh', r'\blãi\b|lợi nhuận|profit|doanh thu|revenue|\broe\b|kết quả kinh doanh|earnings|thua lỗ|\blỗ\b|báo lãi|business results'),
    ('product', 'Sản phẩm & hợp tác', r'hợp tác|ra mắt|partner|launch|ký kết|nền tảng|platform|fintech|\bbnpl\b|mua trước trả sau|thẻ tín dụng|ứng dụng'),
    ('growth', 'Tăng trưởng & thị phần', r'dư nợ|tăng trưởng|giải ngân|loan|credit growth|thị phần|market share|khách hàng'),
]
REPORT_TYPES = {'annual_report', 'sustainability_report', 'rating_report', 'financial_statement'}


def _vn(stamp):
    try:
        value = datetime.fromisoformat(str(stamp).replace('Z', '+00:00'))
    except ValueError:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(VN_TIME)


def _publisher(host):
    host = (host or '').lower()
    for domain, name in PUBLISHERS.items():
        if host == domain or host.endswith('.' + domain):
            return name
    return re.sub(r'^(www\d?|m|en|e|news|static\d?|cdn|file|owa|rs|cms)\.', '', host) or 'Nguồn khác'


def _clean_title(title, publisher):
    text = re.sub(r'[​﻿]', '', title or '').strip()
    text = re.split(r'\s+\|\s+', text)[0]
    parts = re.split(r'\s+[-–]\s+', text)
    if len(parts) > 1 and (len(parts[-1].split()) <= 3 or publisher.lower() in parts[-1].lower()
                           or re.search(r'tạp chí|\bbáo\b|\.vn|\.com|news|online', parts[-1], re.I)):
        text = ' - '.join(parts[:-1])
    return re.sub(r'\s+', ' ', text).strip(' -–|')


def _entity_patterns(entities):
    patterns = {}
    for key, row in entities.items():
        if row.get('role') == 'sector':
            continue
        names = {row.get('name') or '', *(row.get('aliases') or [])}
        if key == 'fe':
            names |= {'FE Credit', 'FECREDIT'}
        if key == 'hds':
            names |= {'HD Saison', 'HDSaison'}
        names = sorted((name for name in names if len(name) >= 3), key=len, reverse=True)
        if names:
            patterns[key] = re.compile(r'(?<![\w])(?:' + '|'.join(re.escape(name) for name in names) + r')(?![\w])', re.I)
    return patterns


def _words(text):
    text = unicodedata.normalize('NFKD', (text or '').casefold().replace('đ', 'd'))
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return set(re.findall(r'[a-z0-9]+', text))


def _figures(text):
    # Values in a headline, without years: '512 tỷ năm 2024' and '512 tỷ' state the same figure.
    return {n for n in re.findall(r'\d+(?:[.,]\d+)?', text or '') if not re.fullmatch(r'20\d{2}', n)}


def _merge_repeated_points(rows):
    """The same fact quoted on several pages of one document becomes one point (first kept, pages merged)."""
    kept = []
    for row in rows:
        numbers = _figures(row.get('headline'))
        words = _words(row.get('headline'))
        twin = None
        for other in kept:
            if (other['company_id'], other['topic_id']) != (row['company_id'], row['topic_id']):
                continue
            other_numbers = _figures(other.get('headline'))
            other_words = _words(other.get('headline'))
            same_numbers = numbers and numbers == other_numbers
            similar = not numbers and not other_numbers and words and len(words & other_words) / len(words | other_words) >= 0.6
            if same_numbers or similar:
                twin = other
                break
        if twin is None:
            kept.append(dict(row, also_pages=[]))
        elif isinstance(row.get('page'), int) and row['page'] != twin.get('page'):
            twin['also_pages'].append(row['page'])
    return kept


def build_news(history, signals, companies, entities, completed_at=None, documents=None):
    """Front page of the edition: today's collected articles as briefs, AI insights as stories.

    Article headlines are the publishers' own titles (cleaned, never rewritten); the company tag
    comes from the title itself, not from the search query that found the link.
    """
    patterns = _entity_patterns(entities)
    names = {company['id']: company['name'] for company in companies}
    core = set(CORE_ORDER)
    briefs, reports, seen_titles, seen_reports = [], [], {}, set()
    for row in (history or {}).get('sources') or []:
        url = row.get('url') or ''
        parts = urlsplit(url)
        seen = _vn(row.get('first_seen_at'))
        if parts.scheme != 'https' or not seen:
            continue
        meta = row.get('metadata') or {}
        publisher = _publisher(parts.hostname)
        title = _clean_title(meta.get('title'), publisher)
        path = unquote(parts.path).lower()
        is_report = path.endswith('.pdf') or meta.get('report_type') in REPORT_TYPES
        mentioned = [key for key, pattern in patterns.items() if pattern.search(title)]
        mentioned.sort(key=lambda key: (key not in core, CORE_ORDER.index(key) if key in core else 9))
        lowered = title.lower()
        topic = next(((key, label) for key, label, words in NEWS_TOPICS if re.search(words, lowered)), ('market', 'Thị trường'))
        item = {'title': title, 'url': url, 'publisher': publisher, 'company_ids': mentioned,
                'company_id': mentioned[0] if mentioned else None,
                'company_name': (names.get(mentioned[0]) or entities.get(mentioned[0], {}).get('name')) if mentioned else None,
                'topic_id': topic[0], 'topic_label': topic[1], 'risk': topic[0] in ('risk', 'regulation'),
                'collected_at': seen.isoformat(), 'date': seen.date().isoformat(), 'time': seen.strftime('%H:%M'),
                'published': published_of(row)}
        if is_report:
            if len(re.sub(r'[^A-Za-zÀ-ỹ]', '', title)) < 12 or re.fullmatch(r'[\d\s#]*(annual report|báo cáo)?[\s\d]*', lowered):
                stem = re.sub(r'[-_]+', ' ', unquote(parts.path.rsplit('/', 1)[-1]).rsplit('.', 1)[0])
                item['title'] = (title + ' · ' if title else '') + stem[:90]
            item['title'] = re.sub(r'^[#\s\d·]+(?=[^\d\s#·])', '', item['title']).strip()
            item['kind'] = 'report'
            report_key = re.sub(r'\W+', ' ', item['title'].lower()).strip()
            if report_key not in seen_reports:
                seen_reports.add(report_key)
                reports.append(item)
            continue
        if len(title) < 15:
            continue
        key = re.sub(r'\W+', ' ', lowered).strip()[:80]
        if key in seen_titles:  # same story syndicated by several sites
            seen_titles[key]['more_sources'].append({'publisher': publisher, 'url': url})
            continue
        item['kind'] = 'article'
        item['more_sources'] = []
        seen_titles[key] = item
        briefs.append(item)

    # Newest found day first (each run's finds lead); within a day, newest publication first.
    briefs.sort(key=lambda item: (item['date'], (item['published'] or {}).get('at') or '', item['collected_at']), reverse=True)
    reports.sort(key=lambda item: (item['date'], item['company_id'] in core), reverse=True)
    dates = sorted({item['date'] for item in briefs + reports}, reverse=True)
    edition_date = dates[0] if dates else None
    last_seen = max((stamp for stamp in (_vn(row.get('last_seen_at')) for row in (history or {}).get('sources') or []) if stamp),
                    default=None)
    updated = last_seen or _vn(completed_at)
    today = [item for item in briefs if item['date'] == edition_date]
    window = today if len(today) >= 5 else briefs
    mentions = {}
    for item in window:
        for key in item['company_ids'][:2]:
            mentions[key] = mentions.get(key, 0) + 1

    # Stories: current, de-duplicated AI insights. Lead first, then up to 3 on different companies.
    # Articles: one per source document. Every insight from the same document goes into the same
    # article (never split into several stories); the source is shown once, in full.
    seen_at, origin, published_at = {}, {}, {}
    for row in [*((history or {}).get('sources') or []), *((history or {}).get('checks') or [])]:
        digest = row.get('sha256') or row.get('content_sha256')
        stamp = _vn(row.get('first_seen_at'))
        if digest and digest not in published_at:
            found = published_of(row)
            if found:
                published_at[digest] = found
        if digest and stamp:
            seen_at[digest] = min(seen_at.get(digest, stamp), stamp)
        if digest and (row.get('final_url') or row.get('url')):
            origin.setdefault(digest, row.get('final_url') or row.get('url'))
    groups = {}
    for row in signals:
        if row['historic']:
            continue
        key = row['source'].get('sha256') or row['id']
        groups.setdefault(key, []).append(row)  # signals arrive risk-first, newest first
    articles = []
    label = lambda row: row['topic_label'] if row['topic_id'] != 'other' else 'Hoạt động & chiến lược'
    for key, rows in groups.items():
        rows = _merge_repeated_points(rows)
        lead = rows[0]
        doc = (documents or {}).get(key) or {}
        source = lead['source']
        years = [row['year'] for row in rows if row['year']]
        ids = list(dict.fromkeys(row['company_id'] for row in rows if row['company_id']))
        pages = sorted({row['page'] for row in rows if isinstance(row.get('page'), int)})
        stamp = seen_at.get(key)
        link = origin.get(key) or ''
        parts = urlsplit(link)
        file_name = unquote(parts.path.rsplit('/', 1)[-1]) if parts.scheme == 'https' else ''
        articles.append({
            'id': key, 'company_id': lead['company_id'], 'company_ids': ids,
            'topic_id': lead['topic_id'], 'topic_label': label(lead),
            'topics': list(dict.fromkeys(label(row) for row in rows)),
            'year': max(years) if years else None,
            'period_label': ('Năm ' + str(max(years))) if years else 'Chưa rõ kỳ',
            'status': 'approved' if all(row['status'] == 'approved' for row in rows) else 'pending',
            'headline': lead['headline'], 'summary': lead['summary'],
            'points': [{'signal_id': row['id'], 'headline': row['headline'], 'summary': row['summary'],
                        'quote': row['quote'], 'page': row['page'], 'topic_id': row['topic_id'], 'topic_label': label(row), 'theme': row.get('theme'),
                        'period_label': row['period_label'], 'status': row['status'], 'company_id': row['company_id'],
                        'also_pages': row.get('also_pages') or [],
                        'url': row['source'].get('url')} for row in rows],
            'source': {'sha256': source.get('sha256'), 'title': doc.get('title') or source.get('title') or 'Tài liệu nguồn',
                       'publisher': doc.get('publisher') or source.get('publisher') or (_publisher(parts.hostname) if parts.hostname else None),
                       'origin_url': link if parts.scheme == 'https' else None, 'origin_host': parts.hostname, 'file_name': file_name,
                       'url': evidence_url((source.get('url') or '').split('#')[0], None), 'pages': pages,
                       'figures': doc.get('figures', 0),
                       'collected_at': stamp.isoformat() if stamp else None,
                       'published': published_at.get(key)},
        })
    # Competitor news leads (readers know their own company), then newest period, then the richest article.
    articles.sort(key=lambda row: (row['company_id'] == 'hc', row['year'] is None, -(row['year'] or 0), -len(row['points'])))
    # Newest collection day first, so each new run's articles lead and older ones move down the page.
    articles.sort(key=lambda row: (row['source']['collected_at'] or '')[:10], reverse=True)

    return {
        'edition': {'date': edition_date, 'number': len(dates),
                    'updated_at': updated.isoformat() if updated else None,
                    'articles_today': len(today), 'articles_total': len(briefs), 'reports_total': len(reports)},
        'articles': articles,
        'briefs': briefs,
        'reports': reports,
        'mentions': dict(sorted(mentions.items(), key=lambda item: -item[1])),
        'entity_names': {**{row['company_id']: row.get('company_name') or row['company_id']
                            for row in signals if row.get('company_id')},  # incl. lenders the AI discovered
                         **{key: names.get(key) or entities.get(key, {}).get('name') or key
                            for item in briefs + reports for key in item['company_ids']}},
        'mentions_scope': 'today' if window is today else 'all',
        'archive': [{'date': date, 'articles': sum(item['date'] == date for item in briefs),
                     'reports': sum(item['date'] == date for item in reports)} for date in dates],
    }


DOC_STATUS = {
    'submitted': ('queued', 'Chờ tải'), 'queued': ('queued', 'Chờ tải'), 'fetched': ('queued', 'Đã tải, chờ đọc'),
    'extracted': ('queued', 'Đã đọc, chờ kiểm tra'), 'not_accessible': ('failed', 'Không truy cập được'),
    'accepted': ('used', 'Đọc xong'), 'mapped': ('used', 'Đọc xong'), 'verified': ('used', 'Đọc xong'),
    'published': ('used', 'Đọc xong'), 'held': ('held', 'Giữ lại chờ xác nhận'), 'rejected': ('rejected', 'Bị loại'),
}
DOC_REASONS = {
    'readable_subject_confirmed': 'Đọc được, đã nhận diện công ty',
    'pages_require_review': 'Một số trang cần đối chiếu',
    'ocr_only_requires_review': 'Chỉ đọc được qua OCR, cần xác nhận',
    'ocr_confirmed': 'OCR đã được xác nhận',
    'subject_requires_review': 'Chưa xác nhận được công ty',
    'duplicate_content': 'Trùng nội dung tài liệu đã có',
    'exact_duplicate': 'Trùng nội dung tài liệu đã có',
    'no_readable_evidence': 'Không có đoạn đọc được',
    'empty_document': 'Không có nội dung',
    'extraction_error': 'Lỗi khi đọc',
}


def _host(url):
    return (urlsplit(url or '').hostname or '').removeprefix('www.')


def _doc_title(title, url):
    title = re.sub(r'[\u200b\ufeff]', '', title or '')
    title = re.sub(r'^[#\s\d]+(?=[^\d\s])', '', title).strip()
    if len(title) < 8 or title.lower() in {'tải pdf', 'download', 'pdf', 'xem thêm'}:
        name = unquote(urlsplit(url or '').path.rsplit('/', 1)[-1])
        name = re.sub(r'\.(pdf|html?)$', '', name, flags=re.I).replace('-', ' ').replace('_', ' ').strip()
        title = name or title or 'Tài liệu'
    return title


def build_ops(history, review, records, signals, companies, topics):
    """Counts for the data desk: links, documents, figures and insights by company and indicator."""
    history = history or {}
    review = review or {}
    names = {row['id']: row['name'] for row in companies}
    sources = [row for row in history.get('sources') or [] if isinstance(row.get('url'), str)]
    docs = [row for row in review.get('documents') or [] if isinstance(row, dict)]
    queries = [row for row in review.get('web_search_queries') or [] if isinstance(row, dict)]
    read_urls = {row.get('url') for row in docs}

    def company_of(row):
        company = (row.get('metadata') or {}).get('company_id') or (row.get('claimed') or {}).get('company_id')
        return company if company in CORE_ORDER else 'other'

    groups = {}
    for doc in docs:
        groups.setdefault(DOC_STATUS.get(doc.get('status'), ('queued', 'Đang xử lý'))[0], []).append(doc)
    link_pdf = sum(urlsplit(row['url']).path.lower().endswith('.pdf') for row in sources)
    days = {}
    for row in sources:
        day = (row.get('first_seen_at') or '')[:10]
        if day:
            days[day] = days.get(day, 0) + 1

    by_company = {key: {'id': key, 'name': names.get(key) or ('Khác' if key == 'other' else key), 'links': 0,
                        'documents': 0, 'used': 0, 'rejected': 0, 'figures': 0, 'eligible': 0,
                        'approved': 0, 'insights': 0} for key in [*CORE_ORDER, 'other']}
    for row in sources:
        by_company[company_of(row)]['links'] += 1
    for doc in docs:
        entities = [entity for entity in (doc.get('entity_ids') or []) if entity in CORE_ORDER] or [company_of(doc)]
        state = DOC_STATUS.get(doc.get('status'), ('queued', ''))[0]
        for entity in entities:
            by_company[entity]['documents'] += 1
            by_company[entity]['used'] += state == 'used'
            by_company[entity]['rejected'] += state in {'rejected', 'held', 'failed'}
    for record in records:
        row = by_company[record['company_id'] if record['company_id'] in CORE_ORDER else 'other']
        row['figures'] += 1
        row['eligible'] += bool(record['eligible'])
        row['approved'] += record['status'] == 'approved'
    for signal in signals:
        by_company[signal['company_id'] if signal['company_id'] in CORE_ORDER else 'other']['insights'] += 1

    by_indicator = []
    for topic in topics:
        for item in topic['indicators']:
            rows = [record for record in records if record['indicator_id'] == item['id']]
            by_indicator.append({
                'id': item['id'], 'label': item['label'], 'topic': topic['label'], 'figures': len(rows),
                'eligible': sum(bool(row['eligible']) for row in rows),
                'approved': sum(row['status'] == 'approved' for row in rows),
                'companies': sorted({row['company_id'] for row in rows if row['eligible'] and row['company_id'] in CORE_ORDER},
                                    key=CORE_ORDER.index),
            })

    hosts = {}
    for row in sources:
        host = _host(row['url'])
        entry = hosts.setdefault(host, {'host': host, 'publisher': _publisher(host), 'links': 0, 'read': 0})
        entry['links'] += 1
        entry['read'] += row['url'] in read_urls

    per_doc = {}
    for key, rows in (('figures', review.get('figure_decisions')), ('insights', review.get('research_insights'))):
        for row in rows or []:
            entry = per_doc.setdefault(row.get('document_id'), {'figures': 0, 'insights': 0})
            entry[key] += 1
    document_rows = []
    for doc in docs:
        state, label = DOC_STATUS.get(doc.get('status'), ('queued', 'Đang xử lý'))
        url = doc.get('url') or ''
        document_rows.append({
            'title': _doc_title(doc.get('title'), url),
            'publisher': doc.get('publisher') or _publisher(_host(url)), 'url': url if url.startswith('https://') else None,
            'company': company_of(doc) if not doc.get('entity_ids') else next(
                (entity for entity in doc['entity_ids'] if entity in CORE_ORDER), 'other'),
            'type': doc.get('source_type'), 'period': doc.get('period'), 'state': state, 'status_label': label,
            'reasons': [DOC_REASONS.get(code, code) for code in doc.get('reason_codes') or []],
            'collected_at': doc.get('created_at'),
            **per_doc.get(doc.get('id'), {'figures': 0, 'insights': 0}),
        })
    document_rows.sort(key=lambda row: row['collected_at'] or '', reverse=True)

    return {
        'links': {'total': len(sources), 'pdf': link_pdf, 'articles': len(sources) - link_pdf,
                  'selected': len(docs), 'waiting': max(0, len(sources) - len(read_urls & {row['url'] for row in sources})),
                  'by_day': [{'day': day, 'count': days[day]} for day in sorted(days)]},
        'documents': {'total': len(docs), **{key: len(groups.get(key, [])) for key in ('used', 'held', 'rejected', 'failed', 'queued')}},
        'searches': {'total': len(queries), 'errors': sum(row.get('outcome') == 'error' for row in queries),
                     'empty': sum(row.get('outcome') == 'no_results' for row in queries),
                     'runs': len({row.get('run_id') for row in queries if row.get('run_id')})},
        'figures': {'total': len(records), 'eligible': sum(bool(row['eligible']) for row in records),
                    'approved': sum(row['status'] == 'approved' for row in records)},
        'insights': len(signals),
        'by_company': [by_company[key] for key in [*CORE_ORDER, 'other']],
        'by_indicator': by_indicator,
        'by_host': sorted(hosts.values(), key=lambda row: (-row['links'], row['host']))[:12],
        'hosts_total': len(hosts),
        'document_rows': document_rows,
    }


def _slug(text):
    text = unicodedata.normalize('NFKD', (text or '').casefold().replace('đ', 'd'))
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r'[^a-z0-9]+', '_', text).strip('_')[:40]


def build_watch(entities, topics, signals, news, review):
    """Companies and indicators worth following, counted by rule. A person decides; nothing is added here."""
    overrides = _pipeline_config().load_overrides(CONFIG) if yaml is not None else {}
    decided = {row.get('key') for row in (overrides.get('dismissed') or []) + (overrides.get('followed') or [])
               if isinstance(row, dict)}
    core = set(CORE_ORDER)

    companies = {}
    def company(company_id, name):
        entity = entities.get(company_id) or {}
        return companies.setdefault(company_id, {
            'key': 'company:' + company_id, 'id': company_id, 'name': entity.get('name') or name or company_id,
            'known': bool(entity), 'active': bool(entity.get('active')), 'tier': entity.get('tier'),
            'insights': 0, 'documents': set(), 'press': 0, 'examples': []})
    for signal in signals:
        company_id = signal.get('company_id')
        role = (entities.get(company_id) or {}).get('role')
        if not company_id or company_id in core or (role and role != 'competitor'):
            continue
        entry = company(company_id, signal.get('company_name'))
        entry['insights'] += 1
        if signal['source'].get('sha256'):
            entry['documents'].add(signal['source']['sha256'])
        if len(entry['examples']) < 3:
            entry['examples'].append({'text': signal['headline'], 'source': signal['source'].get('title'),
                                      'publisher': signal['source'].get('publisher')})
    for brief in news.get('briefs') or []:
        for company_id in brief.get('company_ids') or []:
            if company_id in core or (entities.get(company_id) or {}).get('role') != 'competitor':
                continue
            entry = company(company_id, None)
            entry['press'] += 1
            if len(entry['examples']) < 3:
                entry['examples'].append({'text': brief['title'], 'source': None, 'publisher': brief.get('publisher')})
    company_rows = []
    for entry in companies.values():
        if entry['key'] in decided or (entry['active'] and entry['id'] in core):
            continue
        entry['documents'] = len(entry['documents'])
        entry['score'] = entry['insights'] * 2 + entry['documents'] * 3 + entry['press']
        entry['status'] = ('Đang theo dõi ở nhóm Khác' if entry['active'] else
                           'Có trong danh mục, chưa theo dõi' if entry['known'] else 'Công ty mới, AI phát hiện')
        company_rows.append(entry)
    company_rows.sort(key=lambda row: (-row['score'], row['name']))

    known_terms = set()
    for topic in topics:
        for item in topic['indicators']:
            known_terms.update({_slug(item['id']), _slug(item['label']), _slug(item.get('short'))})
    metrics = {}
    names = {key: (entities.get(key) or {}).get('name') or key for key in entities}
    for row in (review or {}).get('metric_suggestions') or []:
        slug = _slug(row.get('metric_name'))
        if not slug or slug in known_terms or 'indicator:' + slug in decided:
            continue
        entry = metrics.setdefault(slug, {'key': 'indicator:' + slug, 'id': slug, 'name': row['metric_name'],
                                          'count': 0, 'companies': set(), 'documents': set(), 'units': {}, 'examples': []})
        entry['count'] += 1
        entry['documents'].add(row.get('file_version_id'))
        if row.get('company_id'):
            entry['companies'].add(names.get(row['company_id'], row['company_id']))
        unit = (row.get('raw_unit') or '').strip()
        if unit:
            entry['units'][unit] = entry['units'].get(unit, 0) + 1
        if len(entry['examples']) < 3:
            entry['examples'].append({'value': row.get('raw_value'), 'unit': unit, 'quote': row.get('quote'),
                                      'page': row.get('page'), 'source': row.get('title'),
                                      'company': names.get(row.get('company_id')) if row.get('company_id') else None})
    indicator_rows = []
    for entry in metrics.values():
        unit = max(entry['units'], key=entry['units'].get) if entry['units'] else ''
        entry.update(companies=sorted(entry['companies']), documents=len(entry['documents']),
                     unit_guess='%' if '%' in unit or 'percent' in unit.lower() else 'VND bn' if unit else '%',
                     units=sorted(entry['units'], key=entry['units'].get, reverse=True))
        indicator_rows.append(entry)
    indicator_rows.sort(key=lambda row: (-row['count'], -len(row['companies']), row['name']))

    followed = []
    for row in overrides.get('followed') or []:
        if isinstance(row, dict):
            followed.append({key: row.get(key) for key in ('key', 'kind', 'id', 'name', 'group', 'at')})
    return {'companies': company_rows[:12], 'indicators': indicator_rows[:12], 'followed': followed[::-1],
            'topics': [{'id': topic['id'], 'label': topic['label']} for topic in topics],
            'core': list(CORE_ORDER)}


def build_dashboard(batch, source_history=None, review=None):
    global CORE_ORDER
    entities, topics = load_config()
    CORE_ORDER = core_order(entities)
    period_from = 2023
    records = build_records(batch, period_from)
    names = {row.get('id'): row.get('name') for row in batch.get('companies') or []}
    for row in (batch.get('review') or {}).get('insights') or []:
        names.setdefault(row.get('company_id'), row.get('company_name'))
    present = {record['company_id'] for record in records} | {
        row.get('company_id') for row in ((batch.get('review') or {}).get('insights') or []) + (batch.get('insights') or [])}
    present.discard(None)

    companies = []
    for company_id in CORE_ORDER:
        entity = entities.get(company_id, {})
        companies.append({'id': company_id, 'name': entity.get('name') or names.get(company_id) or company_id,
                          'group': 'core', 'role': entity.get('role', 'competitor'),
                          'role_label': ROLE_LABELS.get(entity.get('role'), 'Đối thủ'), 'benchmark': company_id == 'hc'})
    for company_id in sorted(present - set(CORE_ORDER),
                             key=lambda key: (entities.get(key, {}).get('role') == 'parent', (entities.get(key, {}).get('name') or names.get(key) or key).lower())):
        entity = entities.get(company_id, {})
        role = entity.get('role', 'competitor')
        companies.append({'id': company_id, 'name': entity.get('name') or names.get(company_id) or company_id,
                          'group': 'other', 'role': role,
                          'role_label': 'Đối thủ mới' if role == 'competitor' else ROLE_LABELS.get(role, 'Khác'),
                          'benchmark': False, 'parent_note': role == 'parent'})

    indicator_ids = [item['id'] for topic in topics for item in topic['indicators']]
    empty = {}
    for row in batch.get('empty_cells') or []:
        empty.setdefault((row['company_id'], row['indicator_id']), []).append(row)

    cells = []
    conflicts = 0
    for company in companies:
        for indicator_id in indicator_ids:
            mine = [record for record in records if record['eligible'] and record['company_id'] == company['id']
                    and record['indicator_id'] == indicator_id]
            if mine:
                periods = sorted({record['period'] for record in mine}, key=period_key)
                history = []
                for period in periods:
                    best = sorted([record for record in mine if record['period'] == period], key=rank)[0]
                    history.append({'period': period, 'label': period_label(period), 'record_id': best['id'],
                                    'value': best['value'], 'display': best['display'], 'status': best['status']})
                latest_period = periods[-1]
                same = sorted([record for record in mine if record['period'] == latest_period], key=rank)
                best = same[0]
                rivals = [record for record in same[1:] if (record['scope'] or 'unknown') == (best['scope'] or 'unknown')
                          and abs(record['value'] - best['value']) > 1e-9]
                conflicts += bool(rivals)
                cells.append({'company_id': company['id'], 'indicator_id': indicator_id, 'record_id': best['id'],
                              'period': latest_period, 'history': history,
                              'conflict_ids': [record['id'] for record in rivals],
                              'other_ids': [record['id'] for record in same[1:]]})
                continue
            gaps = sorted(empty.get((company['id'], indicator_id), []), key=lambda row: period_key(row['period']))
            pending_raw = any(record['company_id'] == company['id'] and record['indicator_id'] == indicator_id for record in records)
            reason = 'needs_review' if pending_raw else (gaps[-1]['reason'] if gaps else 'not_searched')
            label = 'Cần rà soát' if pending_raw else EMPTY_LABELS.get(reason, gaps[-1].get('reason_label') if gaps else 'Chưa tìm kiếm')
            if any(row['reason'] == 'under_review' for row in gaps) and not pending_raw:
                reason, label = 'under_review', EMPTY_LABELS['under_review']
            cells.append({'company_id': company['id'], 'indicator_id': indicator_id, 'record_id': None,
                          'gap': {'reason': reason, 'label': label}})

    # Signals: qualitative insights, de-duplicated and ordered for a risk-first reading.
    topic_labels = {topic['id']: topic['label'] for topic in topics}
    signals, seen = [], set()
    raw_insights = [dict(row, status=row.get('status') or 'approved') for row in batch.get('insights') or []] + \
                   list((batch.get('review') or {}).get('insights') or [])
    for row in raw_insights:
        text = ' '.join(str(row.get(key) or '') for key in ('period', 'report_period', 'headline', 'summary'))
        years = [int(year) for year in re.findall(r'\b(20\d{2})\b', ' '.join(str(row.get(key) or '') for key in ('period', 'report_period')))] or \
                [int(year) for year in re.findall(r'\b(20\d{2})\b', row.get('headline') or '')]
        year = max(years) if years else None
        numbers = tuple(sorted(set(re.findall(r'\d+(?:[.,]\d+)?', row.get('headline') or ''))))
        key = (row.get('company_id'), row.get('topic_id'), year, numbers or (row.get('headline') or '').lower()[:40])
        if key in seen:
            continue
        seen.add(key)
        source = row.get('source') or {}
        topic = row.get('topic_id') or 'other'
        historic = bool(year and year < period_from)
        group = 'core' if row.get('company_id') in CORE_ORDER else 'other'
        signals.append({
            'id': row.get('id'), 'company_id': row.get('company_id'),
            'company_name': next((company['name'] for company in companies if company['id'] == row.get('company_id')), row.get('company_name')),
            'topic_id': topic, 'topic_label': topic_labels.get(topic) or row.get('indicator_label') or 'Chủ đề khác',
            'theme': row.get('indicator_label') if topic == 'other' else None,
            'headline': row.get('headline') or row.get('indicator_label'), 'summary': row.get('summary'),
            'year': year, 'period_label': ('Năm ' + str(year)) if year else 'Chưa rõ kỳ', 'historic': historic,
            'status': 'approved' if row.get('status') == 'approved' else 'pending',
            'auto': row.get('approval_mode') == 'automatic', 'group': group,
            'quote': source.get('quote'), 'page': source.get('page'),
            'source': {'title': source.get('title'), 'publisher': source.get('publisher'), 'sha256': source.get('sha256'),
                       'url': evidence_url(source.get('url'), source.get('page'))},
        })
    signals.sort(key=lambda row: (row['historic'], row['group'] != 'core', TOPIC_PRIORITY.get(row['topic_id'], 9),
                                  -(row['year'] or 0)))

    # Documents behind everything shown.
    documents = {}
    for item in [*records, *signals]:
        sha = item['source'].get('sha256')
        if not sha:
            continue
        doc = documents.setdefault(sha, {'sha256': sha, 'title': None, 'publisher': None, 'pages': set(),
                                         'companies': set(), 'figures': 0, 'insights': 0,
                                         'url': evidence_url((item['source'].get('url') or '').split('#')[0], None)})
        doc['title'] = doc['title'] or item['source'].get('title')
        doc['publisher'] = doc['publisher'] or item['source'].get('publisher')
        if isinstance(item.get('page'), int):
            doc['pages'].add(item['page'])
        doc['companies'].add(item['company_id'])
        doc['figures' if 'indicator_id' in item else 'insights'] += 1
    for doc in documents.values():
        title = re.sub(r'[​﻿]', '', doc['title'] or '')
        title = re.sub(r'^[#\s\d]+(?=[^\d\s])', '', title).strip()  # '# Title' or '30  ANNUAL REPORT' (page header)
        doc['title'] = title or ((doc['publisher'] or 'Tài liệu') + ' · tài liệu nguồn')
        doc['pages'] = sorted(doc['pages'])
        doc['companies'] = sorted(company for company in doc['companies'] if company)

    eligible = [record for record in records if record['eligible']]
    core_cells = [cell for cell in cells if cell['company_id'] in CORE_ORDER]
    excluded, pending_reasons = {}, {}
    for record in records:
        for label in record['issue_labels']:
            excluded[label] = excluded.get(label, 0) + 1
        if record['status'] == 'pending':
            for label in record['review_reasons']:
                if label != REVIEW_REASONS['analyst_approval_required']:
                    pending_reasons[label] = pending_reasons.get(label, 0) + 1
    raw_count = len((batch.get('review') or {}).get('candidates') or []) + len(batch.get('observations') or [])
    latest_years = [record['year'] for record in eligible if record['year']]
    news = build_news(source_history, signals, companies, entities, (batch.get('batch') or {}).get('completed_at'), documents)
    return {
        'version': 1,
        'period_from': 'FY%d' % period_from,
        'latest_year': max(latest_years) if latest_years else None,
        'topics': topics,
        'companies': companies,
        'records': records,
        'cells': cells,
        'signals': signals,
        'news': news,
        'documents': sorted(documents.values(), key=lambda doc: (-(doc['figures'] + doc['insights']), doc['title'] or '')),
        'watch': build_watch(entities, topics, signals, news, review),
        'ops': build_ops(source_history, review, records, signals, companies, topics),
        'quality': {
            'extracted': raw_count,
            'unique': len(records),
            'eligible': len(eligible),
            'approved': sum(record['status'] == 'approved' for record in records),
            'pending': sum(record['status'] == 'pending' for record in records),
            'excluded': dict(sorted(excluded.items(), key=lambda item: -item[1])),
            'pending_reasons': dict(sorted(pending_reasons.items(), key=lambda item: -item[1])),
            'conflicts': conflicts,
            'coverage': {'filled': sum(bool(cell['record_id']) for cell in core_cells), 'total': len(core_cells)},
            'documents': len(documents),
            'signals': len(signals),
        },
    }


REQUIRED = ('topics', 'companies', 'records', 'cells', 'signals', 'news', 'ops', 'watch', 'run_edition')


def check_dashboard(dashboard):
    """The UI needs every block; a view missing one must not be published as a successful run."""
    missing = [key for key in REQUIRED if key not in (dashboard or {})]
    if missing:
        raise ValueError('dashboard view incomplete: missing ' + ', '.join(missing))
    return dashboard


def _editions():
    try:
        from . import editions
    except ImportError:          # run as a script: backend/ is on sys.path
        import editions
    return editions


def rebuild(path, append=False):
    """Rebuild the dashboard block of one exported latest.json in place (demo layout).

    The run keeps its place in the edition ledger (var/live/state/editions.json); append=True
    adds runs that are missing from it, for a one-off backfill in run order.
    """
    batch = json.loads(path.read_text(encoding='utf-8'))
    run = path.parent.parent
    read = lambda name: json.loads((run / name).read_text(encoding='utf-8')) if (run / name).is_file() else None
    history = read('source_history.json')
    previous = (batch.get('dashboard') or {}).get('run_edition')
    batch['dashboard'] = build_dashboard(batch, history, read('review.json'))
    ledger = run.parent.parent / 'state' / 'editions.json'
    receipt = read('run.json') or {}
    save = None
    if not receipt.get('upload_name'):
        listed = any(row.get('run') == run.name for row in _editions().summaries(ledger))
        if listed or append:
            receipt_file = run / 'run.json'
            finished = (datetime.fromtimestamp(receipt_file.stat().st_mtime, timezone.utc).isoformat()
                        if receipt_file.is_file() else None)
            batch['dashboard']['run_edition'], save = _editions().prepare(
                ledger, run.name, batch['dashboard'], history, finished)
    if 'run_edition' not in batch['dashboard'] and previous:
        batch['dashboard']['run_edition'] = previous
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(batch, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)
    if save:
        save()
    return batch['dashboard']


def main():
    parser = argparse.ArgumentParser(description='Add the dashboard view to an exported latest.json (no AI calls).')
    parser.add_argument('latest', nargs='+', type=Path)
    parser.add_argument('--append-editions', action='store_true', help='add runs missing from the edition ledger, in the order given')
    args = parser.parse_args()
    for path in args.latest:
        # Demo layout: runs/<id>/data/latest.json next to runs/<id>/source_history.json
        dashboard = rebuild(path, append=args.append_editions)
        quality = dashboard['quality']
        edition = dashboard.get('run_edition') or {}
        print(f"{path}: {quality['eligible']}/{quality['unique']} eligible, coverage "
              f"{quality['coverage']['filled']}/{quality['coverage']['total']}, {quality['signals']} signals"
              + (f", edition #{edition['number']} new={edition['counts']}" if edition else ''))


if __name__ == '__main__':
    main()
