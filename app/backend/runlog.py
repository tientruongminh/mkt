"""Readable layout for a run log: a header, one banner per step, and a summary at the end.

The pipeline's own lines ("  <stage> <TAG> ...") pass through unchanged, because live.js and
mi.eval.scorecard parse them. Added lines never start with a stage name, so both ignore them.
"""
import re
import time
from datetime import datetime, timedelta, timezone

WIDTH = 80
RULE, THIN = '=' * WIDTH, '-' * WIDTH
VN = timezone(timedelta(hours=7))

# Steps in the order a run executes them. `publish` runs twice: after verify and after auto-review.
STEPS = [
    ('THU THẬP NGUỒN', ('collection', 'upload'),
     'tìm link (trang tin cố định, trang báo cáo, AI tìm web), chấm điểm, chọn tài liệu'),
    ('TẢI & ĐỌC TÀI LIỆU', ('intake', 'retrieval', 'extraction', 'validation', 'coverage'),
     'tải file gốc, bóc chữ và bảng, kiểm tra tài liệu nói về công ty nào'),
    ('AI TRÍCH SỐ LIỆU & KIỂM CHỨNG', ('mapping', 'verify', 'publish'),
     'AI đề xuất số liệu kèm câu trích; luật kiểm lại từng số'),
    ('AI VIẾT THẺ INSIGHT', ('insights', 'funnel'),
     'AI viết thẻ nhận định; mỗi thẻ phải có câu trích nguyên văn'),
    ('TỰ DUYỆT & LƯU LÔ GOLD', ('auto-review', 'publish', 'delivery'),
     'duyệt tự động mục qua kiểm chứng, ghi bảng Parquet'),
    ('DỰNG BẢN TIN', ('ui-export', 'edition', 'summary'),
     'dựng JSON cho giao diện, đánh số bản tin, đánh dấu mục Mới'),
    ('AI VIẾT BÁO CÁO & QUIZ', ('report',),
     'AI đọc số liệu và báo cáo các kỳ trước, viết báo cáo tuần, câu hỏi ôn tập; code kiểm lại từng con số'),
    ('ĐĂNG GITLAB PAGES', ('pages',),
     'dựng site tĩnh (chỉ nguồn công khai), commit và push'),
]
WATCHED = ('ERROR', 'STOPPED', 'WITHHELD', 'SKIP')
LINE = re.compile(r'^\s+([a-z][\w-]*)\s+([A-Z][A-Z-]+)\b\s?(.*)$')


def _clock(seconds):
    seconds = max(0, int(round(seconds)))
    return f'{seconds // 60} phút {seconds % 60:02d} giây' if seconds >= 60 else f'{seconds} giây'


def _values(text):
    return dict(re.findall(r'(\w+)=(\S+)', text))


class RunLayout:
    """Feed every raw line through `feed`; it emits the raw line plus the added layout lines."""

    def __init__(self, run_id, emit, on_change=None):
        self.run_id, self.emit, self.on_change = run_id, emit, on_change
        self.mode = '-'
        self.wall_started = datetime.now(VN).isoformat(timespec='seconds')
        self.status = 'running'
        self.board = [{'title': title, 'purpose': purpose, 'status': 'pending', 'started': None,
                       'seconds': None, 'warnings': {}, 'note': '', 'lines': 0}
                      for title, _, purpose in STEPS]
        self.last = ''
        self.started = time.monotonic()
        self.step = -1
        self.step_started = self.started
        self.step_counts = {}
        self.durations = {}
        self.counts = dict.fromkeys(WATCHED, 0)
        self.facts = {}
        self.finished = False

    # -- layout pieces --------------------------------------------------------------------------
    def _now(self):
        elapsed = time.monotonic() - self.started
        return f'{datetime.now(VN):%H:%M:%S} (+{int(elapsed) // 60:02d}:{int(elapsed) % 60:02d})'

    def _header(self, mode):
        started = datetime.now(VN)
        for text in ('', RULE,
                     f' MARKET INTELLIGENCE · LƯỢT {self.run_id[:8]} · chế độ {mode}',
                     f' Bắt đầu {started:%Y-%m-%d %H:%M:%S} giờ VN · {len(STEPS)} bước · '
                     f'log đầy đủ: var/live/logs/{self.run_id}.log',
                     RULE):
            self.emit(text)

    def _open(self, index):
        self._close()
        self.step, self.step_started, self.step_counts = index, time.monotonic(), {}
        for earlier in self.board[:index]:
            if earlier['status'] == 'pending':
                earlier['status'] = 'skipped'
        row = self.board[index]
        row['status'], row['started'] = 'running', row['started'] or datetime.now(VN).isoformat(timespec='seconds')
        self._changed()
        title, stages, purpose = STEPS[index]
        label = f' BƯỚC {index + 1}/{len(STEPS)} · {title}'
        clock = self._now()
        self.emit('')
        self.emit(RULE)
        self.emit(label + ' ' * max(1, WIDTH - len(label) - len(clock) - 1) + clock)
        self.emit(f' Việc: {purpose}')
        self.emit(' Các stage: ' + ' → '.join(dict.fromkeys(stages)))
        self.emit(THIN)

    def _close(self):
        if self.step < 0:
            return
        took = time.monotonic() - self.step_started
        self.durations[self.step] = self.durations.get(self.step, 0) + took
        row = self.board[self.step]
        row['seconds'] = round(self.durations[self.step], 1)
        row['status'] = 'warning' if self.step_counts.get('ERROR') or self.step_counts.get('STOPPED') else 'done'
        row['warnings'] = {tag: n for tag, n in self.step_counts.items() if n}
        self._changed()
        flags = ' · '.join(f'{tag} {n}' for tag, n in self.step_counts.items() if n)
        self.emit(f'  ── xong bước {self.step + 1}/{len(STEPS)} sau {took:.1f} giây'
                  + (f' · cần xem: {flags}' if flags else ' · không có cảnh báo'))
        self.step = -1

    def _next_step(self, stage):
        """The first step at or after the current one that runs this stage (steps only move forward)."""
        start = max(self.step, 0)
        for index in range(start, len(STEPS)):
            if stage in STEPS[index][1]:
                return index
        return None

    # -- facts for the summary --------------------------------------------------------------------
    def _remember(self, stage, tag, rest):
        if tag in self.counts:
            self.counts[tag] += 1
            if self.step >= 0:
                self.step_counts[tag] = self.step_counts.get(tag, 0) + 1
        if stage == 'collection' and tag == 'SKIP' and 'restricted_source' in rest:
            self.facts['restricted'] = self.facts.get('restricted', 0) + 1
        if tag in {'DONE', 'LINKS'} and stage in {'funnel', 'insights', 'summary', 'edition', 'pages', 'report'}:
            self.facts.setdefault(stage, {}).update(_values(rest))
        if stage == 'collection' and tag == 'LINKS' and 'observed=' in rest:
            self.facts['collection'] = _values(rest)
        if stage == 'auto-review' and tag == 'DONE':
            self.facts['auto'] = {k: v for k, v in re.findall(r"'(\w+)': (\d+)", rest)}
        if stage == 'report' and tag == 'SCORE':
            self.facts['report_score'] = _values(rest)
        if stage == 'pages' and tag in {'SKIPPED', 'STOPPED'}:
            self.facts['pages_problem'] = f'{tag} {rest.strip()}'[:70]

    def _summary(self, status):
        get = lambda part, key: (self.facts.get(part) or {}).get(key, '-')
        funnel, auto = self.facts.get('funnel') or {}, self.facts.get('auto') or {}
        pages = (self.facts.get('pages_problem') or
                 (f"commit {get('pages', 'commit')} · đã push" if get('pages', 'pushed') == '1'
                  else 'không có thay đổi để push' if get('pages', 'unchanged') == '1'
                  else f"commit {get('pages', 'commit')} · chưa push" if get('pages', 'commit') != '-' else '-'))
        new_insights = get('summary', 'new_insights')
        if new_insights == '-':
            new_insights = get('insights', 'insights')     # summary line missing (e.g. a run that stopped)
        timing = ' · '.join(f'B{i + 1} {self.durations[i]:.0f}s' for i in sorted(self.durations))
        rows = [
            ('Thu thập', f"{get('collection', 'observed')} link · đã có {get('collection', 'already_downloaded')} · "
                         f"chọn {funnel.get('selected', '-')} · bỏ qua nguồn hạn chế {self.facts.get('restricted', 0)}"),
            ('Tài liệu', f"tải {funnel.get('fetched', '-')} · lỗi tải {funnel.get('failed', '-')} · "
                         f"nhận {funnel.get('accept', '-')} · giữ {funnel.get('hold', '-')} · loại {funnel.get('reject', '-')}"),
            ('Số liệu', f"mới {get('summary', 'new_figures')} · tự duyệt {auto.get('figures_approved', '-')} · "
                        f"đang chờ duyệt {auto.get('figures_held', '-')}"),
            ('Insight', f"mới {new_insights} · tự duyệt {auto.get('insights_approved', '-')} · "
                        f"lô cũ chưa đọc lại {get('insights', 'stale')}"),
            ('Bản tin', f"#{get('edition', 'number')} (trước đó #{get('edition', 'previous')})"),
            ('Báo cáo', f"{get('report', 'id')} · {get('report', 'stories')} câu chuyện · {get('report', 'quiz')} câu hỏi · "
                        f"{get('report', 'cards')} thẻ · AI {'có' if get('report', 'by_model') == '1' else 'không'}"
                        + (f" · tự chấm {get('report_score', 'average')} {'đạt' if get('report_score', 'pass') == 'yes' else 'chưa đạt'}"
                           if self.facts.get('report_score') else '')),
            ('GitLab', pages),
            ('Cần xem', ' · '.join(f'{tag} {n}' for tag, n in self.counts.items() if tag != 'SKIP')
                        + f" · SKIP {self.counts['SKIP']} (bỏ qua có chủ đích, không phải lỗi)"),
            ('Thời gian', timing or '-'),
        ]
        self.emit('')
        self.emit(RULE)
        self.emit(f' TÓM TẮT LƯỢT {self.run_id[:8]} · {status} · tổng {_clock(time.monotonic() - self.started)}')
        self.emit(THIN)
        for label, value in rows:
            self.emit(f' {label:<10} {value}')
        self.emit(RULE)

    # -- structured progress (the checklist page) --------------------------------------------------
    def progress(self):
        current = self.step if self.step >= 0 else None
        return {'id': self.run_id, 'mode': self.mode, 'status': self.status, 'started': self.wall_started,
                'elapsed': round(time.monotonic() - self.started, 1), 'current': current,
                'running_for': round(time.monotonic() - self.step_started, 1) if current is not None else None,
                'last': self.last, 'steps': [dict(row) for row in self.board],
                'summary': {key: value for key, value in self.facts.items() if isinstance(value, (dict, str, int))}}

    def _changed(self):
        if self.on_change:
            try:
                self.on_change(self.progress())
            except Exception:       # the checklist file is a convenience; never break the run for it
                pass

    def _note(self, stage, tag, rest):
        if self.step < 0 or tag not in {'DONE', 'LINKS', 'INFO'}:
            return
        values = _values(rest)
        keep = {k: v for k, v in values.items() if k not in {'utc', 'run'} and len(v) <= 24}
        if keep:
            self.board[self.step]['note'] = ' · '.join(f'{k} {v}' for k, v in list(keep.items())[:6])

    # -- entry point ------------------------------------------------------------------------------
    def feed(self, raw):
        for line in raw.rstrip('\n').split('\n'):
            match = LINE.match(line)
            stage, tag, rest = match.groups() if match else (None, None, '')
            if stage == 'demo' and tag == 'START':
                self.mode = _values(rest).get('mode', '-')
                self._header(self.mode)
            elif stage and stage != 'demo':
                index = self._next_step(stage)
                if index is not None and index != self.step:
                    self._open(index)
            if stage == 'demo' and tag in {'DONE', 'STOPPED'}:
                stopped_at = self.step
                self._close()
                if tag == 'STOPPED' and stopped_at >= 0:
                    self.board[stopped_at]['status'] = 'failed'
            if stage:
                self._remember(stage, tag, rest)
                if stage != 'demo':
                    self._note(stage, tag, rest)
                    if self.step >= 0:
                        self.board[self.step]['lines'] += 1
                    self.last = f'{stage} {tag} {rest}'.strip()[:160]
            self.emit(line)
            if stage == 'demo' and tag in {'DONE', 'STOPPED'} and not self.finished:
                self.finished = True
                self.status = 'completed' if tag == 'DONE' else 'failed'
                for row in self.board:
                    if row['status'] == 'pending':
                        row['status'] = 'skipped' if tag == 'DONE' else 'pending'
                self._summary('HOÀN TẤT' if tag == 'DONE' else 'DỪNG GIỮA CHỪNG')
                self._changed()
