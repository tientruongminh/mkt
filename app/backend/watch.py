"""Apply a person's "Theo dõi / Bỏ qua" decision to config/watch_overrides.yaml.

The curated entities.yaml and indicators.yaml are never edited. Every decision is one entry in the
overlay, so undo only removes that entry. The pipeline and the dashboard merge the overlay on load.
"""
from datetime import datetime, timezone
import re
from threading import Lock

import yaml

from .dashboard import CONFIG, _slug

FILE = CONFIG / 'watch_overrides.yaml'
HEADER = ('# Managed by the "Đề xuất theo dõi" buttons in the bulletin (Nguồn & dữ liệu tab).\n'
          '# Merged on top of entities.yaml and indicators.yaml. Remove an entry to undo it.\n')
ADDED_TOPIC = {'id': 'added', 'label_vi': 'Chỉ tiêu bổ sung', 'label_en': 'Added indicators'}
KEY = re.compile(r'^(company|indicator):[a-z0-9_-]{1,60}$')
LOCK = Lock()


def read():
    if not FILE.is_file():
        return {}
    return yaml.safe_load(FILE.read_text(encoding='utf-8')) or {}


def write(data):
    for key in ('entities', 'indicators', 'topics', 'followed', 'dismissed'):
        data.setdefault(key, [])
    temporary = FILE.with_suffix('.tmp')
    temporary.write_text(HEADER + yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding='utf-8')
    temporary.replace(FILE)


def _text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit or any(c in value for c in '\r\n\x00'):
        raise ValueError('Giá trị không hợp lệ.')
    return value.strip()


def apply(payload, entities, topics):
    """payload: {action: follow|dismiss|undo, key, name?, group?, label_vi?, topic?, unit?, higher_is_better?}"""
    action, key = payload.get('action'), payload.get('key')
    if action not in {'follow', 'dismiss', 'undo'} or not isinstance(key, str) or not KEY.fullmatch(key):
        raise ValueError('Yêu cầu không hợp lệ.')
    kind, ident = key.split(':', 1)
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    with LOCK:
        data = read()
        for name in ('entities', 'indicators', 'topics', 'followed', 'dismissed'):
            data[name] = [row for row in data.get(name) or [] if isinstance(row, dict)]
        if action == 'undo':
            data['followed'] = [row for row in data['followed'] if row.get('key') != key]
            data['dismissed'] = [row for row in data['dismissed'] if row.get('key') != key]
            if kind == 'company':
                data['entities'] = [row for row in data['entities'] if row.get('id') != ident]
            else:
                data['indicators'] = [row for row in data['indicators'] if row.get('id') != ident]
                for topic in data['topics']:
                    topic['indicators'] = [item for item in topic.get('indicators') or [] if item != ident]
                data['topics'] = [topic for topic in data['topics'] if topic.get('indicators')]
            write(data)
            return {'key': key, 'state': 'undone'}
        if any(row.get('key') == key for row in data['followed'] + data['dismissed']):
            raise ValueError('Đề xuất này đã được xử lý.')
        name = _text(payload.get('name'), 120)
        if action == 'dismiss':
            data['dismissed'].append({'key': key, 'kind': kind, 'id': ident, 'name': name, 'at': now})
            write(data)
            return {'key': key, 'state': 'dismissed'}
        if kind == 'company':
            group = payload.get('group')
            if group not in {'core', 'other'}:
                raise ValueError('Chọn nhóm chính hoặc nhóm Khác.')
            tier = 1 if group == 'core' else 2
            if ident in entities:
                if entities[ident].get('role') != 'competitor':
                    raise ValueError('Chỉ theo dõi được công ty cho vay tiêu dùng.')
                data['entities'].append({'id': ident, 'active': True, 'tier': tier})
            else:
                data['entities'].append({'id': ident, 'name': name, 'role': 'competitor', 'tier': tier,
                                         'active': True, 'parent': None, 'aliases': [name],
                                         'note': 'Thêm từ đề xuất theo dõi ' + now[:10]})
            data['followed'].append({'key': key, 'kind': kind, 'id': ident, 'name': name, 'group': group, 'at': now})
        else:
            label = _text(payload.get('label_vi'), 80)
            unit = payload.get('unit')
            if unit not in {'%', 'VND bn'}:
                raise ValueError('Chọn đơn vị % hoặc tỷ đồng.')
            polarity = payload.get('higher_is_better')
            if polarity not in {True, False, None}:
                raise ValueError('Chiều tốt/xấu không hợp lệ.')
            topic_id = payload.get('topic') or 'added'
            known_topics = {topic['id'] for topic in topics}
            if topic_id != 'added' and topic_id not in known_topics:
                raise ValueError('Nhóm chỉ tiêu không tồn tại.')
            ident = _slug(ident) or ident
            data['indicators'].append({
                'id': ident, 'topic': topic_id, 'label_en': name, 'label_vi': label, 'unit': unit,
                'measure': 'ratio' if unit == '%' else 'stock', 'higher_is_better': polarity, 'status': 'draft',
                'definition': f'Bổ sung từ đề xuất theo dõi ngày {now[:10]}; định nghĩa cần chủ sở hữu xác nhận.',
                'synonyms_vi': [label], 'synonyms_en': [name], 'matching_terms': [name],
            })
            target = next((topic for topic in data['topics'] if topic.get('id') == topic_id), None)
            if target is None:
                target = dict(ADDED_TOPIC, indicators=[]) if topic_id == 'added' and 'added' not in known_topics else {'id': topic_id, 'indicators': []}
                data['topics'].append(target)
            target.setdefault('indicators', []).append(ident)
            data['followed'].append({'key': key, 'kind': kind, 'id': ident, 'name': label, 'group': topic_id, 'at': now})
        write(data)
        return {'key': key, 'state': 'followed'}
