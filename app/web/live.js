'use strict';

const get = id => document.getElementById(id);
// Five steps people can follow. Each step groups the pipeline's internal stages (log names on the right).
const steps = [
  ['Tìm nguồn', ['collection', 'upload'], 'Tìm link mới, dùng lại kết quả tìm kiếm trong 6 giờ, chấm điểm link bằng luật cố định và chọn vài tài liệu tốt nhất. Link còn lại được giữ trong lịch sử nguồn.'],
  ['Tải & đọc', ['validation', 'extraction', 'retrieval', 'intake', 'coverage'], 'Tải file gốc, nhận ra file trùng bằng hash, đọc chữ và bảng (đọc ảnh bằng OCR khi trang chỉ có menu hay ảnh), rồi kiểm tra tài liệu nói về công ty nào.'],
  ['AI trích xuất', ['mapping', 'insights'], 'AI chỉ đọc các đoạn có số liệu, tối đa 40 đoạn mỗi tài liệu, rồi đề xuất số liệu và ý chính kèm câu trích và trang nguồn.'],
  ['Kiểm chứng & lưu', ['verify', 'auto-review', 'publish', 'delivery'], 'Đối chiếu từng số với câu gốc, giữ trạng thái chờ duyệt, rồi lưu lô dữ liệu (Gold Parquet) trên máy.'],
  ['Lên bản tin', ['ui-export', 'summary', 'edition', 'pages'], 'Tạo dữ liệu cho bản tin, kiểm tra đủ các phần rồi mới công bố; so với lượt trước để đánh dấu mục Mới; sau đó đăng bản tin lên GitLab Pages.']
];
const AI_STEP = 2;
const UI_EXPORT_STEP = 4;
const guides = [
  {
    input: 'Từ khóa, trang theo dõi và lịch sử URL từ các lượt trước.',
    reason: 'Biết link nào mới, link nào đã đọc, link nào cần kiểm tra lại, để không tốn lượt đọc cho nội dung cũ.',
    output: 'Vài link điểm cao nhất chuyển sang bước tải. Các link khác nằm trong lịch sử nguồn cho lượt sau.',
    schema: ['query: string · cấu hình trang theo dõi · lịch sử URL', 'source_history.json · sources[] · web_search_queries[] trong review.json'],
    fields: [
      ['web_search_queries[0].query', 'string', 'Truy vấn thực hiện trong lô.'],
      ['sources[0].url', 'string', 'URL đầu tiên trong bản chụp lịch sử nguồn.'],
      ['sources[0].first_seen_at', 'datetime', 'Thời điểm URL được ghi nhận lần đầu.']
    ]
  },
  {
    input: 'URL đã chọn hoặc file bạn vừa tải lên.',
    reason: 'Hash cho biết file đã có hay vừa thay đổi. Đọc theo trang giữ được vị trí để mở lại chứng cứ. Kiểm tra công ty để không gán số sai chủ thể.',
    output: 'Các đoạn chứng cứ theo trang, kèm kết quả kiểm tra và công ty nhận diện được.',
    schema: ['url hoặc file PDF/HTML', 'file_versions · chunks[] · documents[].validation · reason_codes[] · entity_ids[]'],
    fields: [
      ['source_checks[0].sha256', 'string', 'Hash file gốc khi truy xuất theo URL.'],
      ['documents[0].validation', 'string | null', 'Kết quả kiểm tra tài liệu.'],
      ['documents[0].reason_codes', 'string[]', 'Lý do tài liệu được nhận, giữ lại hoặc loại.']
    ]
  },
  {
    input: 'Các đoạn có số liệu và tên chỉ tiêu, kèm danh sách công ty.',
    reason: 'Mỗi kết quả giữ câu gốc, kỳ và chủ thể để bước sau kiểm chứng được.',
    output: 'Số liệu đề xuất, ý chính và lỗi trích xuất nếu có.',
    schema: ['chunks[] · company_id · chỉ tiêu phù hợp', 'figures[] · research_insights[] · mapping_proposal_errors[]'],
    fields: [
      ['research_insights[0].headline', 'string', 'Tiêu đề do AI đề xuất từ nguồn.'],
      ['research_insights[0].source.page', 'integer | null', 'Trang PDF chứa dẫn chứng.'],
      ['mapping_proposal_errors[0]', 'object', 'Lỗi cấu trúc hoặc lỗi đề xuất số được ghi lại.']
    ]
  },
  {
    input: 'Số liệu đề xuất, đoạn nguồn và quy tắc kiểm chứng.',
    reason: 'Một số có thể đúng giá trị nhưng sai công ty, kỳ hay định nghĩa. Lưu theo lô giúp truy lại đúng phiên bản nguồn.',
    output: 'Quyết định cho từng số kèm lý do, và lô Gold Parquet trên máy.',
    schema: ['figures[] · quote · file_version_id', 'figure_decisions[] · review.json · Gold Parquet · batch.json'],
    fields: [
      ['figure_decisions[0].decision', 'string', 'Trạng thái kiểm chứng hoặc rà soát.'],
      ['figure_decisions[0].reason', 'string', 'Lý do ghi trên từng quyết định số liệu.'],
      ['batch_id', 'string', 'Mã lô Gold.']
    ]
  },
  {
    input: 'Lô Gold, dữ liệu rà soát và file nguồn.',
    reason: 'Bản tin cần một tệp gọn gồm bài tổng hợp, chỉ số, trạng thái duyệt và link chứng cứ đúng phiên bản.',
    output: 'latest.json và file chứng cứ. Bấm "Mở bản tin" để xem kết quả.',
    schema: ['Gold tables · review.json · file gốc', 'latest.json · news · observations[] · insights[] · evidence/'],
    fields: [
      ['batch.id', 'string', 'Mã lô mà giao diện đọc.'],
      ['review.pending', 'integer', 'Số bản ghi số liệu đang rà soát trong JSON.'],
      ['review.insights[0].source.url', 'string', 'Đường dẫn chứng cứ tương đối của một insight.']
    ]
  }
];
const uploadGuide = {
  input: 'File PDF hoặc HTML công khai do bạn tải lên.',
  reason: 'Ghi nhận đúng tài liệu bạn chọn và tách kết quả của lượt upload khỏi các lượt tìm nguồn.',
  output: 'Tài liệu đã đăng ký vào hàng xử lý của lượt upload.',
  schema: ['file: PDF | HTML · tên tài liệu', 'documents[] · id · title · file_version_id'],
  fields: [
    ['documents[0].id', 'string', 'Mã tài liệu đã đăng ký.'],
    ['documents[0].title', 'string', 'Tên tài liệu hiển thị.'],
    ['documents[0].file_version_id', 'string | null', 'Mã phiên bản sau khi đã lưu file gốc.']
  ]
};
const validationReasons = {
  readable_subject_confirmed: 'Đọc được nội dung và đã nhận diện công ty.',
  subject_requires_review: 'Chưa đủ căn cứ xác nhận công ty của tài liệu.',
  pages_require_review: 'Một số trang cần đối chiếu lại.',
  ocr_only_requires_review: 'Cần xác nhận nội dung vì tài liệu chỉ đọc được qua OCR.',
  ocr_confirmed: 'Kết quả OCR đã được xác nhận.',
  no_readable_evidence: 'Chưa có đoạn chứng cứ đủ rõ để sử dụng.',
  empty_document: 'Không có nội dung đọc được.',
  extraction_error: 'Có lỗi khi đọc tài liệu.',
  exact_duplicate: 'Nội dung trùng với tài liệu đã có.'
};
let poll;
let runId;
let lastLog = '';
let current;
let selectedStep = 0;
let snapshot;
let snapshotError;
let submitting = false;

function element(tag, text) {
  const result = document.createElement(tag);
  result.textContent = text;
  return result;
}

const ICONS = [
  'M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14zM21 21l-4.35-4.35',
  'M6 2h9l5 5v15H6zM14 2v6h6M9 13h8M9 17h8',
  'M12 3l1.8 4.7 4.7 1.8-4.7 1.8L12 16l-1.8-4.7-4.7-1.8 4.7-1.8zM19 15l.8 2.2 2.2.8-2.2.8L19 21l-.8-2.2-2.2-.8 2.2-.8z',
  'M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM8 12l3 3 5-6',
  'M3 4h18v12H3zM8 20h8M12 16v4'
];
const UPLOAD_ICON = 'M12 21V9M7 14l5-5 5 5M5 3h14';

function icon(path) {
  const span = element('span', '');
  span.className = 'ico';
  span.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + path + '"/></svg>';
  return span;
}

const stepButtons = steps.map(([title], index) => {
  const item = element('li', '');
  if (index === AI_STEP) item.dataset.step = 'ai';
  const button = element('button', '');
  button.type = 'button';
  const num = element('span', String(index + 1).padStart(2, '0'));
  num.className = 'num';
  const status = element('small', 'Chờ');
  status.className = 'st';
  const metric = element('em', '');
  metric.className = 'metric';
  const badge = element('span', '');
  badge.className = 'badge';
  button.append(num, icon(ICONS[index]), element('strong', title), status, metric, badge);
  button.addEventListener('click', () => {
    selectedStep = index;
    renderStep();
  });
  item.append(button);
  get('live-steps').append(item);
  return button;
});

function savedData() {
  const {review, history, gold, ui} = snapshot;
  const first = rows => rows?.slice(0, 3) || [];
  return [
    current.upload_name ? {documents: first(review.documents).map(({id, title, file_version_id}) =>
      ({id, title, file_version_id}))} : {web_search_queries: first(review.web_search_queries), sources: first(history.sources)},
    {...(current.upload_name ? {} : {source_checks: first(history.checks)}),
      documents: first(review.documents).map(({id, title, status, file_version_id, validation, reason_codes}) =>
        ({id, title, status, file_version_id, validation, reason_codes}))},
    {research_insights: first(review.research_insights), mapping_proposal_errors: first(review.mapping_proposal_errors)},
    {figure_decisions: first(review.figure_decisions), batch_id: gold.batch_id, tables: gold.tables},
    {schema_version: ui.schema_version, batch: ui.batch, export_version: ui.export_version,
      observations: first(ui.observations), insights: first(ui.insights),
      review: {pending: ui.review?.pending, candidates: first(ui.review?.candidates),
        insights: first(ui.review?.insights)}}
  ][selectedStep];
}

function renderStepGuide(guide, data) {
  get('step-input').textContent = guide.input;
  get('step-reason').textContent = guide.reason;
  get('step-output').textContent = guide.output;
  get('step-schema-input').textContent = guide.schema[0];
  get('step-schema-output').textContent = guide.schema[1];
  get('step-fields').replaceChildren(...guide.fields.map(([path, type, meaning]) => {
    const value = path.replace(/\[(\d+)\]/g, '.$1').split('.').reduce((node, key) => node?.[key], data);
    const display = value === undefined
      ? 'Chưa có trong dữ liệu hiển thị'
      : typeof value === 'string' ? value : JSON.stringify(value);
    const row = element('tr', '');
    row.append(element('td', path), element('td', type), element('td', meaning), element('td', display));
    return row;
  }));
}

function renderStep() {
  const [title, stages, method] = steps[selectedStep];
  stepButtons.forEach((button, index) => button.setAttribute('aria-pressed', index === selectedStep));
  const fromUpload = current?.upload_name && selectedStep === 0;
  get('step-title').textContent = fromUpload ? 'Nhận file tải lên' : title;
  get('step-method').textContent = fromUpload ? 'Pipeline lấy PDF hoặc HTML bạn vừa gửi để xử lý.' : method;
  const lines = (current?.lines || []).filter(line => stages.includes(line.trimStart().split(/\s+/, 1)[0]));
  get('step-log-panel').hidden = !lines.length;
  get('step-log').textContent = lines.join('\n');
  const data = snapshot ? savedData() : null;
  renderStepGuide(fromUpload ? uploadGuide : guides[selectedStep], data);
  get('step-data').hidden = data === null;
  get('step-data').textContent = data === null ? '' : JSON.stringify(data, null, 2);
  renderUiArtifacts(selectedStep === UI_EXPORT_STEP ? data : null);
  const displayLink = get('step-open-output');
  displayLink.hidden = selectedStep !== UI_EXPORT_STEP || current?.status !== 'completed';
  if (!displayLink.hidden) displayLink.href = resultUrl(current.id);
  const summary = (current?.lines || []).findLast(line => /^\s*summary\s+DONE\b/.test(line));
  if (selectedStep === 1 && data?.documents.length) {
    get('step-state').textContent = data.documents.map(doc => {
      const reason = (doc.reason_codes || []).map(code => validationReasons[code] || code).join(' ');
      return `${doc.title || doc.id} · ${doc.validation || doc.status}.${reason ? ' ' + reason : ''}`;
    }).join('\n');
  } else if (selectedStep === UI_EXPORT_STEP && data) {
    const review = snapshot.ui.review;
    get('step-state').textContent = (summary ? summaryText(summary) + '\n' : '') + `Lô có ${snapshot.ui.observations.length} số và ${snapshot.ui.insights.length} insight đã xuất bản, ` +
      `cùng ${review?.candidates?.length || 0} số và ${review?.insights?.length || 0} insight trong phần rà soát. ` +
      'Bên dưới là tối đa 3 bản ghi thật của mỗi nhóm.';
  } else if (selectedStep === AI_STEP) {
    const finished = lines.findLast(line => /^\s*insights\s+DONE\b/.test(line));
    const failed = Number(/\bfailed=(\d+)/.exec(finished || '')?.[1] || 0);
    const total = /\bbatches=(\d+)/.exec(finished || '')?.[1];
    const skipped = lines.some(line => /^\s*mapping\s+DONE\b.*\bseen=0\b/.test(line));
    const held = snapshot?.review.documents?.some(doc => doc.reason_codes?.includes('subject_requires_review'));
    const messages = [];
    if (skipped) messages.push(held ? 'Trích số bỏ qua tài liệu vì chưa xác nhận được công ty.' : 'Bước trích số chưa có tài liệu đủ điều kiện.');
    if (failed) messages.push(`Insight gặp lỗi ở ${failed}/${total || '?'} nhóm đoạn trích. Mở log riêng của bước để xem tiến độ.`);
    get('step-state').textContent = messages.join(' ') || (data ? 'Insight và lỗi trích số đã lưu. Xem số liệu qua bước Kiểm chứng.'
      : snapshotError || 'Kết quả sẽ hiện khi lượt chạy hoàn tất.');
  } else {
    get('step-state').textContent = data
      ? 'Dữ liệu lô đã lưu · tối đa 3 bản ghi mỗi nhóm. Tệp đầy đủ ở cuối trang.'
      : snapshotError || (current?.status === 'completed' ? 'Đang đọc các tệp của lô…'
        : lines.length ? 'Dữ liệu được lưu khi lượt chạy hoàn tất.' : 'Chưa có dữ liệu cho bước này.');
  }
}

function renderUiArtifacts(data) {
  const panel = get('step-ui-links');
  panel.hidden = !data;
  if (!data) return;
  const base = new URL('/runs/' + encodeURIComponent(current.id) + '/latest.json', location.href);
  get('step-open-json').href = base.href;
  const rows = [...data.observations, ...data.insights, ...data.review.candidates, ...data.review.insights];
  const links = new Map();
  for (const row of rows) {
    const raw = row.source?.url || row.source_url;
    if (!/^\.\/evidence\/[0-9a-f]{64}\.(?:pdf|txt)(?:#page=[1-9]\d*)?$/.test(raw || '')) continue;
    const url = new URL(raw, base);
    const page = row.source?.page ?? row.page;
    const pdf = url.pathname.endsWith('.pdf');
    if (pdf && Number.isInteger(page) && page > 0 && !url.hash) url.hash = 'page=' + page;
    if (!links.has(url.href)) {
      const anchor = element('a', pdf ? (url.hash ? 'Mở PDF · trang ' + url.hash.slice(6) : 'Mở PDF nguồn') : 'Mở bản HTML dạng văn bản');
      anchor.href = url.href;
      anchor.target = '_blank';
      anchor.rel = 'noopener noreferrer';
      const item = element('li', '');
      item.append(anchor);
      links.set(url.href, item);
    }
  }
  get('step-evidence-list').replaceChildren(...links.values());
  get('step-evidence').hidden = !links.size;
}

function resultUrl(id) {
  return 'market-intelligence.html?run=' + encodeURIComponent(id) + '#brief';
}

function renderSourceLinks(listId, urls) {
  get(listId).replaceChildren(...Array.from(urls, url => {
    const item = element('li', '');
    const anchor = element('a', url);
    anchor.href = url;
    anchor.target = '_blank';
    anchor.rel = 'noopener noreferrer';
    item.append(anchor);
    return item;
  }));
}

async function loadSnapshot(id) {
  try {
    const files = {'review': 'review.json', 'history': 'source_history.json', 'gold': 'batch.json', 'ui': 'latest.json'};
    const payload = await Promise.all(Object.entries(files).map(async ([key, file]) => {
      const response = await fetch('/runs/' + encodeURIComponent(id) + '/' + file, {cache: 'no-store'});
      if (!response.ok) throw new Error(file + ' (HTTP ' + response.status + ')');
      return [key, await response.json()];
    }));
    if (current?.id !== id || current.status !== 'completed') return;
    snapshot = Object.fromEntries(payload);
  } catch (error) {
    if (current?.id !== id || current.status !== 'completed') return;
    snapshotError = 'Không đọc được dữ liệu lô: ' + error.message;
  }
  const doc = snapshot?.review.documents?.[0];
  const documentStatus = get('document-status');
  documentStatus.hidden = !current.upload_name || !doc;
  if (!documentStatus.hidden) {
    documentStatus.textContent = 'Trạng thái tài liệu: ' + doc.status +
      (doc.reason_codes?.length ? ' · ' + doc.reason_codes.join(', ') : '');
  }
  if (current) renderLive(current, current.lines || [], -1);
  renderStep();
}

function updateControls() {
  const blocked = submitting || current?.status === 'running';
  get('run').disabled = blocked;
  get('upload').disabled = blocked || !get('public-document').checked;
}

function logUrl(id) {
  return '/runs/' + encodeURIComponent(id) + '/run.log';
}

async function loadLogHistory() {
  const list = get('log-list');
  try {
    const response = await fetch('/api/logs', {cache: 'no-store'});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const {logs} = await response.json();
    const format = new Intl.DateTimeFormat('vi-VN', {
      dateStyle: 'short', timeStyle: 'medium', timeZone: 'Asia/Ho_Chi_Minh'
    });
    list.replaceChildren(...logs.map(({id, updated_at}) => {
      const item = element('li', format.format(new Date(updated_at)) + ' · ' + id.slice(0, 8) + ' · ');
      const link = element('a', 'Mở log');
      link.href = logUrl(id);
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      item.append(link);
      return item;
    }));
    if (!logs.length) list.append(element('li', 'Chưa có lượt nào được ghi log.'));
  } catch (error) {
    list.replaceChildren(element('li', 'Không đọc được lịch sử log (' + error.message + ').'));
  }
}

function render(state) {
  const changed = current?.id !== state.id || current?.status !== state.status;
  if (current?.id !== state.id) {
    snapshot = undefined;
    snapshotError = undefined;
  }
  current = state;
  const lines = state.lines || [];
  const hasLog = /^[0-9a-f]{32}$/.test(state.id) && lines.length > 0;
  get('current-log-links').hidden = !hasLog;
  if (hasLog) {
    const href = logUrl(state.id);
    get('view-log').href = href;
    get('download-log').href = href;
    get('download-log').download = 'pipeline-' + state.id + '.log';
  }
  if (changed && get('log-history').open) loadLogHistory();
  updateControls();
  get('run-status').textContent = state.error || ({
    idle: 'Sẵn sàng', running: 'Đang chạy thật', completed: 'Đã xuất kết quả local'
  })[state.status] || '';
  get('run-status').classList.toggle('error', Boolean(state.error));
  get('run-status').dataset.state = state.status || 'idle';
  const phases = lines.map(line => /^\s*(\S+)\s+(START|DONE|STOPPED)\b/.exec(line)).filter(Boolean);
  const active = phases.findLast(([, stage]) => steps.some(([, names]) => names.includes(stage)))?.[1];
  const progress = steps.findIndex(([, names]) => names.includes(active));
  stepButtons.forEach((button, index) => {
    const [, names] = steps[index];
    const events = phases.filter(([, stage]) => names.includes(stage));
    const last = events.at(-1)?.[2];
    const running = index === progress && last === 'START' && state.status === 'running';
    const failed = last === 'STOPPED' || (index === progress && last === 'START' && state.status === 'failed');
    const done = last === 'DONE';
    const ready = index === UI_EXPORT_STEP && state.status === 'completed';
    button.parentElement.dataset.state = ready ? 'ready' : failed ? 'failed'
      : done ? 'done' : running ? 'active' : 'pending';
    button.querySelector('.st').textContent = ready ? 'Xong · mở bản tin'
      : failed ? 'Lỗi · xem log' : running ? 'Đang xử lý…' : done ? 'Xong'
        : state.status === 'completed' ? 'Bỏ qua' : 'Chờ';
    button.querySelector('.metric').textContent = stepMetric(index, lines, state);
  });
  // Connector between two steps: solid once both ends are reached, animated while data flows into the active step.
  stepButtons.forEach((button, index) => {
    const here = button.parentElement.dataset.state;
    const next = stepButtons[index + 1]?.parentElement.dataset.state;
    const reached = s => ['done', 'active', 'ready', 'failed', 'architecture'].includes(s);
    button.parentElement.dataset.link = next === 'active' ? 'flow'
      : reached(here) && reached(next) && state.status !== 'idle' ? 'done' : '';
  });
  stepButtons[0].querySelector('strong').textContent = state.upload_name ? 'Nhận file tải lên' : steps[0][0];
  stepButtons[0].querySelector('.ico').replaceWith(icon(state.upload_name ? UPLOAD_ICON : ICONS[0]));
  renderLive(state, lines, progress);
  get('uploaded-source').hidden = !state.upload_name;
  get('uploaded-source').textContent = state.upload_name || '';
  get('no-source').hidden = Boolean(state.upload_name) || lines.some(line => /^\s*collection\s+LINK\s+https?:\/\//.test(line));
  const log = lines.join('\n');
  if (lastLog !== log) {
    const selected = new Set(lines.map(line => /^\s*collection\s+LINK\s+(https?:\/\/\S+)/.exec(line)?.[1]).filter(Boolean));
    const discovered = new Set(lines.map(line => /^\s*collection\s+FOUND\s+\S+\s+(https?:\/\/\S+)/.exec(line)?.[1]).filter(Boolean));
    renderSourceLinks('sources', selected);
    renderSourceLinks('discovered-links', discovered);
    get('discovered-links-panel').hidden = !discovered.size;
    get('discovered-links-title').textContent = `Link phát hiện được (${discovered.size})`;
    get('log').textContent = log || 'Chờ lệnh chạy.';
    get('log').scrollTop = get('log').scrollHeight;
    lastLog = log;
  }
  get('results').hidden = state.status !== 'completed';
  if (!snapshot) get('document-status').hidden = true;
  if (state.status === 'completed' && runId !== state.id) {
    runId = state.id;
    loadSnapshot(runId);
    const c = state.counts;
    get('counts').textContent = c.documents + ' tài liệu trong lô · ' + c.figures + ' quyết định số, ' +
      c.insights + ' insight trong Review · JSON của UI có ' + c.visible_figures + ' bản ghi số và ' +
      c.visible_insights + ' insight, gồm cả bản ghi đang rà soát.';
    get('open-output').href = resultUrl(runId);
    get('files').replaceChildren(...[
      ['latest.json', 'Dữ liệu giao diện, đã ghép số liệu và nguồn'],
      ['review.json', 'Bản ghi trích xuất, trạng thái và lý do'],
      ['source_history.json', 'Lịch sử URL và các lần kiểm tra'],
      ['batch.json', 'Manifest Gold, số dòng và checksum theo bảng']
    ].map(([name, description]) => {
      const item = element('li', '');
      const anchor = element('a', name);
      anchor.href = '/runs/' + runId + '/' + name;
      anchor.target = '_blank';
      anchor.rel = 'noopener noreferrer';
      item.append(anchor, document.createTextNode(' — ' + description));
      return item;
    }));
  }
  renderConsole(state);
  renderStep();
}

// ---------- Live visualisation (reads only the log lines the server already returns) ----------
const STAGE_LABEL = {
  sync: 'pipeline', upload: 'nhận file', intake: 'nhận URL', retrieval: 'tải file gốc', extraction: 'đọc nội dung',
  validation: 'kiểm tra tài liệu', coverage: 'tính ô còn trống', mapping: 'AI trích số liệu', verify: 'kiểm chứng',
  publish: 'lưu lô', insights: 'AI trích insight', delivery: 'xuất Gold Parquet', 'ui-export': 'xuất dữ liệu giao diện', pages: 'đăng lên GitLab'
};
const MOVED = {
  queued: 'xếp hàng', fetched: 'đã tải', rejected: 'bị loại', extracted: 'đã đọc', accepted: 'đạt', held: 'giữ lại',
  gaps: 'ô trống', mapped: 'đã trích', verified: 'đã kiểm', unchanged: 'không đổi', published: 'đã xuất', failed: 'lỗi'
};
let clockStart;
let clockEnd;
let clockTimer;
let feedKeys = new Set();

const stageOf = line => line.trimStart().split(/\s+/, 1)[0];
const seconds = text => {
  const value = Number(text);
  return value >= 60 ? Math.floor(value / 60) + ' phút ' + Math.round(value % 60) + ' giây' : value.toFixed(1).replace('.', ',') + ' giây';
};
const host = url => { try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return url; } };
const fileName = url => { try { return decodeURIComponent(new URL(url).pathname.split('/').pop()) || host(url); } catch { return url; } };
function movedText(raw) {
  return (raw || '').split(',').filter(part => part && part !== '-').map(part => {
    const [key, count] = part.split(':');
    return count + ' ' + (MOVED[key] || key);
  }).join(', ');
}

function describe(line) {
  const match = /^\s*(\S+)\s+(\S+)\s*(.*)$/.exec(line);
  if (!match) return null;
  const [, stage, kind, rest] = match;
  const url = /(https?:\/\/\S+)/.exec(rest)?.[1];
  const time = /^([\d.]+)s\b/.exec(rest)?.[1];
  if (stage === 'demo') {
    if (kind === 'START') return {text: 'Bắt đầu lượt chạy mới'};
    if (kind === 'DONE') return {tone: 'ok', text: 'Hoàn tất. Dữ liệu sẵn sàng hiển thị trên Market Intelligence'};
    if (kind === 'STOPPED') return {tone: 'bad', text: 'Lượt chạy dừng. Xem bước có dấu đỏ'};
    return null;
  }
  if (stage === 'collection') {
    if (kind === 'START') return {text: 'Bắt đầu tìm báo cáo và bài viết công khai'};
    if (kind === 'ERROR') return {tone: 'bad', text: 'Truy vấn lỗi: ' + (/reason=(.*)$/.exec(rest)?.[1] || rest)};
    if (kind === 'FOUND' && url) return {tone: 'find', text: 'Phát hiện nguồn · ' + host(url)};
    if (kind === 'LINK' && url) return {tone: 'ok', text: 'Chọn tài liệu để xử lý · ' + fileName(url)};
    if (kind === 'LINKS') {
      const query = /searched=(\d+) queries=(\d+) links=(\d+) errors=(\d+)/.exec(rest);
      if (query) return {tone: +query[4] ? 'bad' : '', text: `Truy vấn ${query[1]}/${query[2]} · ${query[3]} link` + (+query[4] ? ` · ${query[4]} lỗi` : '')};
      const observed = /observed=(\d+)/.exec(rest);
      if (observed) return {text: `Đã ghi nhận ${observed[1]} link vào lịch sử nguồn`};
    }
    if (kind === 'DONE') return {tone: 'ok', text: 'Tìm nguồn xong' + (time ? ' · ' + seconds(time) : '')};
    return null;
  }
  if (stage === 'summary' && kind === 'DONE') return {tone: /\bnew_figures=0\b/.test(rest) ? 'bad' : 'ok', text: summaryText(line)};
  if (stage === 'edition' && kind === 'DONE') return {tone: 'ok', text: editionText(line)};
  if (stage === 'upload' && kind === 'DONE') return {tone: 'ok', text: 'Đã nhận file ' + rest.trim()};
  if (stage === 'insights' && kind === 'LINKS') {
    const batch = /insights=(\d+) failed=(\d+)/.exec(rest);
    return batch && {tone: +batch[2] ? 'bad' : 'ai', text: `AI đọc một nhóm đoạn trích · ${batch[1]} insight` + (+batch[2] ? ` · ${batch[2]} nhóm lỗi` : '')};
  }
  const label = STAGE_LABEL[stage];
  if (!label) return null;
  if (kind === 'START') return {tone: stage === 'mapping' || stage === 'insights' ? 'ai' : '', text: 'Bắt đầu ' + label};
  if (kind === 'DONE') {
    const moved = movedText(/moved=(\S+)/.exec(rest)?.[1]);
    const insights = /insights=(\d+)/.exec(rest)?.[1];
    return {tone: 'ok', text: 'Xong ' + label + (time ? ' · ' + seconds(time) : '') + (moved ? ' · ' + moved : '') +
      (insights !== undefined ? ' · ' + insights + ' insight' : '')};
  }
  if (kind === 'STOPPED') return {tone: 'bad', text: 'Dừng ở bước ' + label + ': ' + rest.replace(/^[\d.]+s\s*/, '')};
  return null;
}

const REASONS = {
  no_new_documents: 'không có tài liệu mới đủ điều kiện',
  not_readable: 'tài liệu không đọc được chữ',
  subject_unconfirmed: 'chưa xác nhận được công ty của tài liệu',
  no_matching_passages: 'không có đoạn nào vừa có số vừa có tên chỉ tiêu',
  no_figures_proposed: 'AI không thấy số liệu nào được công bố rõ'
};
function editionText(line) {
  const value = key => Number(new RegExp('\\b' + key + '=(\\d+)').exec(line)?.[1] || 0);
  const number = value('number');
  if (/previous=none/.test(line)) return `Lượt cập nhật #${number}: lượt đầu tiên.`;
  const parts = [['links_new', 'link mới'], ['documents_new', 'tài liệu'], ['records_new', 'số liệu'], ['signals_new', 'ý chính'], ['articles_new', 'bài tổng hợp']]
    .map(([key, label]) => `+${value(key)} ${label}`);
  const changed = value('cells_changed');
  return `Lượt cập nhật #${number}, so với lượt #${value('previous')}: ${parts.join(' · ')}${changed ? ` · ${changed} số đổi giá trị` : ''}.`;
}
function summaryText(line) {
  const value = key => new RegExp('\\b' + key + '=(\\S+)').exec(line)?.[1];
  const added = Number(value('new_figures') || 0);
  const parts = [`Lượt này: ${value('documents') || 0} tài liệu đã đọc`, `+${added} số liệu`, `+${value('new_insights') || 0} ý chính`];
  const reason = value('reason');
  return parts.join(' · ') + (added === 0 && reason ? '. Lý do không có số mới: ' + (REASONS[reason] || reason) : '');
}

function stepMetric(index, lines, state) {
  const names = steps[index][1];
  const mine = lines.filter(line => names.includes(stageOf(line)));
  if (!mine.length) return '';
  if (index === 0) {
    if (state.upload_name) return '1 file';
    const observed = mine.map(line => /observed=(\d+)/.exec(line)?.[1]).filter(Boolean).at(-1);
    const query = mine.map(line => /searched=(\d+) queries=(\d+)/.exec(line)).filter(Boolean).at(-1);
    return observed ? observed + ' link' : query ? `truy vấn ${query[1]}/${query[2]}` : '';
  }
  if (index === AI_STEP) {
    // Insights may come from cache in a rerun, so the completed batch totals are the honest figure.
    if (state.status === 'completed' && state.counts) return `${state.counts.figures} số · ${state.counts.insights} insight`;
    const insights = mine.map(line => /insights=(\d+)/.exec(line)?.[1]).filter(Boolean).at(-1);
    if (insights !== undefined) return insights + ' insight';
  }
  if (index === UI_EXPORT_STEP) {
    const summary = mine.findLast(line => /^\s*summary\s+DONE\b/.test(line));
    const added = /\bnew_figures=(\d+)/.exec(summary || '')?.[1];
    if (added !== undefined) return '+' + added + ' số liệu';
    return mine.some(line => /\bDONE\b/.test(line)) ? 'latest.json' : '';
  }
  if (names.includes('delivery') && mine.some(line => /^\s*delivery\s+DONE/.test(line))) return 'Gold Parquet';
  // Prefer the step's main stage (e.g. validation over coverage).
  for (const name of names) {
    const moved = mine.filter(line => stageOf(line) === name)
      .map(line => /\bDONE\b.*moved=(\S+)/.exec(line)?.[1]).filter(value => value && value !== '-').at(-1);
    if (moved) return movedText(moved).split(', ')[0];
  }
  return '';
}

function setKpi(id, value) {
  const node = get(id);
  const text = value === undefined || value === null || value === '' ? '–' : String(value);
  if (node.textContent === text) return;
  node.textContent = text;
  node.parentElement.classList.remove('bump');
  void node.offsetWidth;
  node.parentElement.classList.add('bump');
}

function tickClock() {
  const node = get('kpi-time');
  if (!clockStart) { node.textContent = '–'; return; }
  const total = Math.max(0, Math.round(((clockEnd || Date.now()) - clockStart) / 1000));
  node.textContent = String(Math.floor(total / 60)).padStart(2, '0') + ':' + String(total % 60).padStart(2, '0');
}

function renderLive(state, lines, progress) {
  // Clock: from the demo START line to its DONE/STOPPED line, ticking while the run is live.
  const stamp = kind => /utc=(\S+)/.exec(lines.find(line => new RegExp('^\\s*demo\\s+' + kind + '\\b').test(line)) || '')?.[1];
  const started = stamp('START');
  const ended = stamp('DONE') || stamp('STOPPED');
  clockStart = started ? Date.parse(started) : state.status === 'running' ? clockStart || Date.now() : undefined;
  clockEnd = ended ? Date.parse(ended) : state.status === 'running' ? undefined : clockStart && Date.now();
  clearInterval(clockTimer);
  if (state.status === 'running') clockTimer = setInterval(tickClock, 1000);
  tickClock();

  // Banner: which step is live and how far it has gone.
  const banner = get('stage-banner');
  const bar = get('stage-bar');
  const events = lines.map(describe).filter(Boolean);
  const latest = events.at(-1);
  const failed = state.status === 'failed';
  banner.dataset.state = state.status || 'idle';
  let ratio = null;
  if (state.status === 'completed') {
    get('stage-index').textContent = '✓';
    get('stage-now').textContent = 'Hoàn tất toàn bộ pipeline';
    const c = state.counts || {};
    get('stage-detail').textContent = `${c.documents ?? 0} tài liệu · ${c.figures ?? 0} số liệu đề xuất · ${c.insights ?? 0} insight, kèm chứng cứ trang nguồn.`;
    ratio = 1;
  } else if (state.status === 'running' || failed) {
    const index = Math.max(progress, 0);
    get('stage-index').textContent = (index + 1) + '/' + steps.length;
    get('stage-now').textContent = (failed ? 'Dừng ở bước: ' : 'Đang chạy: ') + stepButtons[index].querySelector('strong').textContent;
    get('stage-detail').textContent = failed ? (state.error || latest?.text || '') : latest?.text || 'Đang khởi động…';
    const mine = lines.filter(line => steps[index][1].includes(stageOf(line)));
    const query = mine.map(line => /searched=(\d+) queries=(\d+)/.exec(line)).filter(Boolean).at(-1);
    const batches = /batches=(\d+)/.exec(mine.filter(line => /^\s*insights\s+LINKS/.test(line)).at(-1) || '')?.[1];
    const doneBatches = mine.filter(line => /^\s*insights\s+LINKS/.test(line)).length;
    ratio = failed ? (index + 1) / steps.length
      : index === 0 && query ? Number(query[1]) / Number(query[2])
        : index === AI_STEP && batches ? doneBatches / Number(batches) : null;
  } else {
    get('stage-index').textContent = '–';
    get('stage-now').textContent = 'Sẵn sàng chạy';
    get('stage-detail').textContent = 'Bấm Chạy Auto Collect hoặc chọn một file để bắt đầu.';
    ratio = 0;
  }
  bar.dataset.mode = ratio === null ? 'indeterminate' : 'value';
  bar.firstElementChild.style.width = ratio === null ? '' : Math.round(Math.min(1, ratio) * 100) + '%';

  // KPIs: live from the log while running, exact from the batch once it is completed.
  const lastNumber = (pattern, filter) => lines.filter(line => !filter || filter.test(line))
    .map(line => pattern.exec(line)?.[1]).filter(Boolean).at(-1);
  const query = lines.map(line => /searched=(\d+) queries=(\d+)/.exec(line)).filter(Boolean).at(-1);
  const found = new Set(lines.map(line => /^\s*collection\s+FOUND\s+\S+\s+(https?:\/\/\S+)/.exec(line)?.[1]).filter(Boolean)).size;
  const c = state.status === 'completed' ? state.counts || {} : {};
  setKpi('kpi-queries', state.upload_name ? 'File' : query ? query[1] + '/' + query[2] : undefined);
  setKpi('kpi-links', state.upload_name ? '–' : lastNumber(/observed=(\d+)/) ?? (found || undefined));
  setKpi('kpi-docs', c.documents ?? lastNumber(/seen=(\d+)/, /^\s*intake\s+DONE/));
  setKpi('kpi-figures', c.figures);
  setKpi('kpi-insights', c.insights ?? lastNumber(/insights=(\d+)/, /^\s*insights\s/));
  setKpi('kpi-evidence', snapshot?.ui ? new Set([...snapshot.ui.observations, ...snapshot.ui.insights,
    ...(snapshot.ui.review?.candidates || []), ...(snapshot.ui.review?.insights || [])]
    .map(row => row.source?.sha256 || row.source_url).filter(Boolean)).size : undefined);

  // Activity feed: newest first, new events slide in.
  const feed = get('activity');
  const keyed = lines.map((line, index) => [index + ':' + line, describe(line)]).filter(([, event]) => event).slice(-14).reverse();
  if (!keyed.length) {
    feed.replaceChildren(Object.assign(element('li', 'Chưa có sự kiện. Bắt đầu một lượt chạy để theo dõi.'), {className: 'empty'}));
    feedKeys = new Set();
    return;
  }
  const fresh = new Set(keyed.map(([key]) => key));
  if ([...fresh].every(key => feedKeys.has(key)) && fresh.size === feedKeys.size) return;
  feed.replaceChildren(...keyed.map(([key, event]) => {
    const item = element('li', event.text);
    if (event.tone) item.dataset.tone = event.tone;
    if (feedKeys.size && !feedKeys.has(key)) item.className = 'new';
    return item;
  }));
  feedKeys = fresh;
}

const fold = text => String(text || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();

// ---------- Realtime log console ----------
const CONSOLE_NOISE = new Set(['FOUND', 'SCORE', 'LINK', 'LINKS', 'CHUNKS', 'RECHECK']);
const consoleState = {step: 'all', main: false, follow: true, query: '', shown: 0, runId: null, rendered: ''};
const KNOWN_STAGES = new Set([...steps.flatMap(([, names]) => names), 'demo', 'sync']);

function parseLine(line) {
  const match = /^\s*(\S+)\s+([A-Z][A-Z-]+)\b\s?(.*)$/.exec(line);
  if (match && KNOWN_STAGES.has(match[1])) return {stage: match[1], kind: match[2], text: match[3].trim()};
  return {stage: 'system', kind: 'INFO', text: line.trim()};
}
const stepIndexOf = stage => steps.findIndex(([, names]) => names.includes(stage));
function consoleTime(iso) {
  if (!iso) return '';
  return new Intl.DateTimeFormat('vi-VN', {hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false, timeZone: 'Asia/Ho_Chi_Minh'}).format(new Date(iso));
}

function renderConsoleChips(entries) {
  const counts = steps.map((_, index) => entries.filter(entry => entry.step === index).length);
  const chips = [['all', 'Tất cả', entries.length], ...steps.map(([title], index) => [String(index), (index + 1) + '. ' + title, counts[index]])];
  get('console-steps').replaceChildren(...chips.map(([value, label, count]) => {
    const button = element('button', label);
    button.type = 'button';
    button.setAttribute('aria-pressed', String(consoleState.step === value));
    button.append(element('small', String(count)));
    button.addEventListener('click', () => { consoleState.step = value; consoleState.rendered = ''; renderConsole(current); });
    return button;
  }));
}

function renderConsole(state) {
  const box = get('console');
  const lines = state?.lines || [];
  const times = state?.times || [];
  const offset = lines.length - times.length;    // lines read back from a file have no arrival time
  const entries = lines.map((line, index) => ({index, line, time: index >= offset ? times[index - offset] : null, ...parseLine(line)}))
    .filter(entry => entry.text || entry.kind !== 'INFO')
    .map(entry => ({...entry, step: stepIndexOf(entry.stage)}));
  if (consoleState.runId !== state?.id) { consoleState.runId = state?.id; consoleState.shown = 0; consoleState.rendered = ''; }
  renderConsoleChips(entries);
  const words = fold(consoleState.query).split(/\s+/).filter(Boolean);
  const visible = entries.filter(entry => (consoleState.step === 'all' || String(entry.step) === consoleState.step)
    && (!consoleState.main || !CONSOLE_NOISE.has(entry.kind))
    && words.every(word => fold(entry.line).includes(word)));
  const key = [state?.id, lines.length, consoleState.step, consoleState.main, consoleState.query].join('|');
  get('console-count').textContent = `${lines.length} dòng` + (visible.length !== entries.length ? ` · đang hiện ${visible.length}` : '');
  const dot = get('console-dot');
  dot.dataset.state = state?.status || 'idle';
  const last = times.at(-1);
  get('console-status').textContent = state?.status === 'running'
    ? `Đang ghi log trực tiếp${last ? ' · dòng mới nhất lúc ' + consoleTime(last) : ''}`
    : state?.status === 'failed' ? 'Lượt chạy dừng vì lỗi. Dòng màu đỏ cho biết bước lỗi.'
      : state?.status === 'completed' ? 'Lượt chạy đã hoàn tất.' : 'Chờ lệnh chạy.';
  if (consoleState.rendered === key) return;
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  const previous = consoleState.shown;
  if (!visible.length) {
    box.replaceChildren(Object.assign(element('div', lines.length ? 'Không có dòng nào khớp bộ lọc.' : 'Chưa có log. Bắt đầu một lượt chạy để xem log trực tiếp.'), {className: 'empty'}));
  } else {
    box.replaceChildren(...visible.map(entry => {
      const row = element('div', '');
      row.className = 'row' + (previous && entry.index >= previous ? ' new' : '');
      row.dataset.k = entry.kind;
      const stepName = entry.step >= 0 ? steps[entry.step][0] : 'Hệ thống';
      const stage = element('span', stepName + (entry.stage !== 'system' ? ' · ' + entry.stage : ''));
      stage.className = 's';
      stage.title = stage.textContent;
      const time = element('span', consoleTime(entry.time) || '–');
      time.className = 't';
      const kind = element('span', entry.kind);
      kind.className = 'k';
      kind.dataset.k = entry.kind;
      const text = element('span', entry.text);
      text.className = 'm';
      row.append(time, stage, kind, text);
      return row;
    }));
  }
  consoleState.shown = lines.length;
  consoleState.rendered = key;
  if (consoleState.follow && (nearBottom || !previous)) box.scrollTop = box.scrollHeight;
  get('console-jump').hidden = consoleState.follow || nearBottom;
}

get('console-main').addEventListener('change', event => { consoleState.main = event.target.checked; renderConsole(current); });
get('console-follow').addEventListener('change', event => {
  consoleState.follow = event.target.checked;
  if (consoleState.follow) get('console').scrollTop = get('console').scrollHeight;
  get('console-jump').hidden = true;
});
get('console-q').addEventListener('input', event => { consoleState.query = event.target.value; renderConsole(current); });
get('console-jump').addEventListener('click', () => { get('console').scrollTop = get('console').scrollHeight; get('console-jump').hidden = true; });
get('console').addEventListener('scroll', () => {
  const box = get('console');
  if (box.scrollHeight - box.scrollTop - box.clientHeight > 40 && current?.status === 'running') get('console-jump').hidden = false;
});

function schedule() {
  clearTimeout(poll);
  poll = setTimeout(refresh, 800);
}

async function refresh() {
  try {
    const response = await fetch('/api/run', {cache: 'no-store'});
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const state = await response.json();
    render(state);
    if (state.status === 'running') schedule();
  } catch {
    get('run-status').textContent = 'Không kết nối được. Chạy scripts/run_live.ps1 rồi tải lại trang.';
    updateControls();
  }
}

async function start(file) {
  submitting = true;
  updateControls();
  get('run-status').textContent = 'Đang gửi lệnh chạy…';
  try {
    if (file && (file.size === 0 || file.size > 64 * 1024 * 1024)) {
      throw new Error('File phải có dữ liệu và không vượt quá 64 MB.');
    }
    const headers = {'X-MI-Demo': 'local'};
    if (file) {
      headers['X-MI-File-Name'] = encodeURIComponent(file.name);
      headers['X-MI-Public-Document'] = 'yes';
    }
    const response = await fetch(file ? '/api/upload' : '/api/run',
      {method: 'POST', headers, body: file});
    const data = await response.json();
    if (!response.ok) {
      if (response.status === 409 && data.error?.startsWith('Đang có')) return refresh();
      throw new Error(data.error);
    }
    await refresh();
  } catch (error) {
    get('run-status').textContent = error.message || 'Không kết nối được với Python.';
  } finally {
    submitting = false;
    updateControls();
  }
}

get('run').addEventListener('click', () => start());
get('log-history').addEventListener('toggle', event => {
  if (event.target.open) loadLogHistory();
});
get('public-document').addEventListener('change', updateControls);
get('upload').addEventListener('change', event => {
  const file = event.target.files[0];
  event.target.value = '';
  if (file) start(file);
});
renderStep();
refresh();
