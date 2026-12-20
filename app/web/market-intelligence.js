'use strict';
// Market Intelligence daily edition: front page (news), indicators, competitors, sources.
// Reads latest.json and its curated `dashboard` block (built at export time, no AI).
// Charts are chosen by rule from indicator metadata and the data available, never per indicator,
// so a new indicator in indicators.yaml appears here without UI changes.

const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));
const batchUrl = window.MI_DATA_URL || $('meta[name="mi-batch-url"]')?.content;
const TZ = 'Asia/Ho_Chi_Minh';

let batch;
let dash;
let news;
let failure = '';
const state = {newsCompany: 'all', newsTopic: 'all', query: '', linkQuery: ''};
const by = {};

// ---------- Data access ----------
function index() {
  by.record = new Map(dash.records.map(row => [row.id, row]));
  by.company = new Map(dash.companies.map(row => [row.id, row]));
  by.signal = new Map(dash.signals.map(row => [row.id, row]));
  by.article = new Map(news.articles.map(row => [row.id, row]));
  by.indicator = new Map();
  by.topicOf = new Map();
  for (const topic of dash.topics) {
    for (const item of topic.indicators) {
      by.indicator.set(item.id, item);
      by.topicOf.set(item.id, topic);
    }
  }
  by.cell = new Map(dash.cells.map(cell => [cell.company_id + '|' + cell.indicator_id, cell]));
  by.doc = new Map(dash.documents.map(doc => [doc.sha256, doc]));
  // Edition: what this run added compared with the previous successful run.
  const edition = dash.run_edition;
  by.fresh = Object.fromEntries(Object.entries(edition?.new || {}).map(([kind, keys]) => [kind, new Set(keys)]));
  by.changed = new Map();
  for (const cell of dash.cells) {
    for (const point of cell.history || []) {
      const change = edition?.changed?.[`${cell.company_id}|${cell.indicator_id}|${point.period}`];
      if (change && point.record_id) by.changed.set(point.record_id, change);
    }
  }
}
const isNew = (kind, key) => Boolean(by.fresh?.[kind]?.has(key));
const newBadge = (kind, key) => isNew(kind, key) ? '<span class="new" title="Mới so với lượt cập nhật trước">Mới</span>' : '';

// ---------- Edition: "since the previous run" ----------
const EDITION_PARTS = [['links', 'link mới', 'sources'], ['documents', 'tài liệu mới xử lý', 'sources'],
  ['records', 'số liệu mới', 'data'], ['signals', 'ý chính mới', 'news'], ['articles', 'bài tổng hợp mới', 'news']];
function editionBox() {
  const edition = dash.run_edition;
  if (!edition) return '';
  const when = iso => iso ? timeOf(iso, true) : '';
  const counts = edition.counts || {};
  const parts = EDITION_PARTS.map(([kind, label, view]) => `<a class="ed-n${counts[kind] ? '' : ' zero'}" href="#${view}"><b>+${counts[kind] || 0}</b> ${label}</a>`);
  if (counts.cells_changed) parts.push(`<a class="ed-n" href="#data"><b>${counts.cells_changed}</b> số đổi giá trị</a>`);
  const nothing = edition.previous && !Object.values(counts).some(Boolean);
  return `<section class="edition-box" aria-label="Cập nhật so với lượt trước">
    <div class="ed-h"><span class="kicker">Lượt cập nhật #${edition.number}</span> <span class="note">xong lúc ${esc(when(edition.completed_at))}</span>
      ${edition.previous ? `<span class="note">· so với lượt #${edition.previous.number} (${esc(when(edition.previous.completed_at))})</span>` : '<span class="note">· lượt đầu tiên, chưa có lượt trước để so</span>'}</div>
    ${edition.previous ? (nothing ? '<p class="ed-none">Lượt này không có dữ liệu mới so với lượt trước (không có link hay tài liệu mới đọc được). Bản tin giữ nguyên.</p>'
      : `<div class="ed-row">${parts.join('')}</div>`) : ''}
  </section>`;
}
function runMenu() {
  const runs = (dash.run_edition?.runs || []).filter(row => /^[0-9a-f]{32}$/.test(row.run || ''));
  if (runs.length < 2) return '';
  const current = dash.run_edition.run;
  return `<label class="run-menu">Xem lượt <select data-run-menu>${runs.slice().reverse().map(row =>
    `<option value="${esc(row.run)}"${row.run === current ? ' selected' : ''}>#${row.number} · ${esc(timeOf(row.completed_at, true))}${row.counts && Object.values(row.counts).some(Boolean) ? '' : ' · không có mới'}</option>`).join('')}</select></label>`;
}
const cellOf = (company, indicator) => by.cell.get(company + '|' + indicator);
const recordOf = (company, indicator) => { const cell = cellOf(company, indicator); return cell?.record_id ? by.record.get(cell.record_id) : null; };
const indicators = () => dash.topics.flatMap(topic => topic.indicators);
const core = () => dash.companies.filter(row => row.group === 'core');
const others = () => dash.companies.filter(row => row.group === 'other');
const isCore = id => by.company.get(id)?.group === 'core';
const companyName = id => by.company.get(id)?.name || news.entity_names?.[id] || id;
const shortName = id => ({hc: 'Home Credit', fe: 'FE CREDIT', hds: 'HD SAISON', mc: 'Mcredit'}[id] || companyName(id));
// Company badges: initials on the company's colour, so a row or tag is recognised at a glance.
// Site icons from each company's official website live in ./logos/; a company without one keeps its initials badge.
const LOGO = {hc: ['HC', '#d71a2f'], fe: ['FE', '#00843d'], hds: ['HD', '#e07b00'], mc: ['MC', '#0b5cab']};
const LOGO_FILES = {hc: 'hc.svg', fe: 'fe.jpg', hds: 'hds.png', mc: 'mc.png', vpbank: 'vpbank.png', shbf: 'shbf.png',
  shb: 'shb.png', hdbank: 'hdbank.png', mb: 'mb.png', svfc: 'svfc.png', tcb: 'tcb.png'};
function initials(name) {
  const words = String(name || '?').replace(/(^|\s)(công ty|tài chính|tnhh|ngân hàng|finance|vietnam|việt nam)(?=\s|$)/gi, ' ').trim().split(/\s+/).filter(Boolean);
  if (words.length > 1) return words.slice(0, 2).map(word => word[0]).join('').toUpperCase();
  const word = words[0] || '?';
  const caps = word.replace(/bank$/i, '').match(/[A-ZĐ]/g) || [];   // HDBank -> HD, SHB -> SHB, VPBank -> VP
  return (caps.length >= 2 ? caps.slice(0, 3).join('') : word.slice(0, 2)).toUpperCase();
}
function logo(id, size = '') {
  const name = id ? companyName(id) : 'Thị trường';
  const file = (window.MI_LOGO_FILES || {})[id] || (LOGO_FILES[id] && './logos/' + LOGO_FILES[id]);
  if (file) return `<img class="logo img ${size}" src="${esc(file)}" alt="" title="${esc(name)}">`;
  const [text, colour] = !id ? ['◎', '#5b6472'] : LOGO[id] || [initials(name), '#6b7584'];
  return `<span class="logo ${size}" style="--c:${colour}" title="${esc(name)}" aria-hidden="true">${esc(text)}</span>`;
}

// ---------- Formatting ----------
const periodText = period => !period ? 'Chưa rõ kỳ' : /^FY(\d{4})$/.test(period) ? 'Năm ' + period.slice(2) : period;
const periodKey = period => { const y = /(20\d{2})/.exec(period || ''); const q = /Q([1-4])/.exec(period || ''); return (y ? +y[1] : 0) * 10 + (q ? +q[1] : 5); };
function timeOf(iso, withDate = false) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: TZ})
    .formatToParts(date).map(part => [part.type, part.value]));
  return `${parts.hour}:${parts.minute}` + (withDate ? ` ${parts.day}/${parts.month}` : '');
}
// Publication date: from the page's own metadata, else a date written in its URL. Precision varies.
function pubText(published) {
  if (!published?.at) return '';
  const [y, m, d] = published.at.slice(0, 10).split('-');
  if (published.precision === 'month') return `T${+m}/${y}`;
  if (published.precision === 'datetime') return `${timeOf(published.at)} ${d}/${m}/${y}`;
  return `${d}/${m}/${y}`;
}
function pubChip(published) {
  if (!published?.at) return '<span class="pub none" title="Trang gốc không ghi ngày đăng; giờ bên trái là lúc hệ thống phát hiện link">Chưa rõ ngày đăng</span>';
  const how = published.source === 'page' ? 'Ngày ghi trên trang gốc' : 'Ngày đọc từ đường dẫn (URL), có thể là ngày tải tệp lên';
  return `<span class="pub" title="${how}">Đăng ${esc(pubText(published))}${published.source === 'url' ? '*' : ''}</span>`;
}
// When the system first found this article's link (earliest sighting of the same content), shown beside "Đăng".
function collectChip(iso) {
  const date = new Date(iso || '');
  if (!iso || Number.isNaN(date.getTime())) return '';
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZone: TZ})
    .formatToParts(date).map(part => [part.type, part.value]));
  return `<span class="dot"></span><span class="pub" title="Lúc hệ thống thu thập bài này về">Thu thập ${p.hour}:${p.minute} ${p.day}/${p.month}/${p.year}</span>`;
}
function dayTitle(isoDate) {
  const date = new Date(isoDate + 'T12:00:00+07:00');
  if (Number.isNaN(date.getTime())) return isoDate || '';
  const text = new Intl.DateTimeFormat('vi-VN', {weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric', timeZone: TZ}).format(date);
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// ---------- Links (evidence stays local, articles open the publisher's page) ----------
function evidenceHref(url) {
  // Static site (GitLab Pages): saved PDFs are not published, links point at the public original.
  if (window.MI_STATIC && /^https:\/\//.test(url || '')) return externalHref(url);
  if (!/^\.\/evidence\/[0-9a-f]{64}\.(?:pdf|txt)(?:#page=[1-9]\d*)?$/.test(url || '')) return '';
  return new URL(url, new URL(batchUrl, location.href)).href;
}
function externalHref(url) {
  try { const parsed = new URL(url); return parsed.protocol === 'https:' ? parsed.href : ''; } catch { return ''; }
}
function sourceLink(source, page, label) {
  const href = evidenceHref(source?.url);
  if (!href) return '<span class="note">Không có liên kết nguồn</span>';
  const text = label || (href.includes('.pdf') ? (page ? `Mở PDF · trang ${page}` : 'Mở PDF') : 'Mở bài viết');
  return `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(text)} ↗</a>`;
}
const docTitle = source => by.doc.get(source?.sha256)?.title || source?.title || source?.publisher || 'Tài liệu nguồn';

function statusChip(status) {
  if (status === 'approved') return '<span class="chip good"><span class="mark good">✓</span>Đã duyệt</span>';
  if (status === 'test') return '<span class="chip warn">Dữ liệu kiểm thử</span>';
  return '<span class="chip warn"><span class="mark warn">◷</span>Chờ duyệt</span>';
}
const statusMark = (status, conflict) => conflict ? '<span class="mark bad" title="Có giá trị khác cùng kỳ">!</span>'
  : status === 'approved' ? '<span class="mark good" title="Đã duyệt">✓</span>'
    : '<span class="mark warn" title="Chờ duyệt">◷</span>';
const companyTag = id => id ? `<span class="tag${id === 'hc' ? '' : ' peer'}">${logo(id, 'sm')}${esc(isCore(id) ? shortName(id) : 'Khác · ' + companyName(id))}</span>` : `<span class="tag peer">${logo(null, 'sm')}Thị trường</span>`;

// ---------- News helpers ----------
const SIGNAL_TO_NEWS = {npl: 'risk', provisions: 'risk', writeoffs: 'risk', profit: 'results', growth: 'growth', disbursement: 'growth'};
// Press coverage of the same company on the same subject: matched by company and topic, never by AI.
function relatedBriefs(article, limit = 4) {
  const topics = new Set(article.points.map(point => SIGNAL_TO_NEWS[point.topic_id]).filter(Boolean));
  if (!topics.size) return [];
  return news.briefs.filter(item => item.company_ids.includes(article.company_id) && topics.has(item.topic_id)).slice(0, limit);
}
function briefItem(item, {compact = false, date = false, words = []} = {}) {
  const href = externalHref(item.url);
  const more = item.more_sources?.length ? `<span class="dot"></span><span>+${item.more_sources.length} nguồn</span>` : '';
  return `<li><div class="t"><time datetime="${esc(item.collected_at)}" title="Giờ hệ thống phát hiện link">${esc(date ? timeOf(item.collected_at, true) : item.time)}</time><div>
    ${href ? `<a class="h" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${newBadge('links', item.url)}${hl(item.title, words)}</a>` : `<span class="h">${newBadge('links', item.url)}${hl(item.title, words)}</span>`}
    <div class="meta">${pubChip(item.published)}<span class="dot"></span>${companyTag(item.company_id)}<span class="dot"></span><span>${esc(item.publisher)}</span>${compact ? '' : `<span class="dot"></span><span>${esc(item.topic_label)}</span>`}${more}</div></div></div></li>`;
}

// Accent-insensitive keyword search: "no xau" finds "nợ xấu", every word must match.
const fold = text => String(text || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
const tokens = query => fold(query).split(/\s+/).filter(Boolean);
// Short words (≤3 letters, "no", "hc") must be whole words; longer ones match the start of a word
// ("loi nhuan" finds "lợi nhuận", "no" does not find "not").
const escRe = text => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const wordRe = word => new RegExp('(?<![a-z0-9])' + escRe(word) + (word.length <= 3 ? '(?![a-z0-9])' : ''), 'g');
const phraseRe = words => new RegExp('(?<![a-z0-9])' + words.map(escRe).join('[^a-z0-9]+') + (words[words.length - 1].length <= 3 ? '(?![a-z0-9])' : ''), 'g');
const hasWord = (hay, word) => { const re = wordRe(word); return re.test(hay); };
const matches = (words, ...fields) => { const hay = fold(fields.flat().join(' ')); return words.every(word => hasWord(hay, word)); };
const briefText = item => [item.title, item.publisher, item.topic_label, item.company_ids.map(companyName)];

// Highlight search words in the original text (accent-insensitive: "no xau" marks "nợ xấu").
// Each original character folds to at most one character, so folded positions map back 1:1.
function foldMap(text) {
  const chars = [...String(text || '')];
  let folded = '';
  const origin = [];
  chars.forEach((char, i) => { const f = fold(char); for (const c of f) { folded += c; origin.push(i); } });
  return {chars, folded, origin};
}
function matchRanges(text, words) {
  const {chars, folded, origin} = foldMap(text);
  const ranges = [];
  const collect = re => { for (const m of folded.matchAll(re)) if (m[0]) ranges.push([origin[m.index], origin[m.index + m[0].length - 1] + 1]); };
  // The whole phrase when the text has it ("nợ xấu"); otherwise each word on its own.
  if (words.length > 1) collect(phraseRe(words));
  // Single words only when this text has all of them (no stray "nợ" for "nợ xấu").
  if (!ranges.length && words.every(word => hasWord(folded, word))) words.forEach(word => collect(wordRe(word)));
  ranges.sort((a, b) => a[0] - b[0]);
  const merged = [];
  for (const range of ranges) {
    const last = merged[merged.length - 1];
    if (last && range[0] <= last[1]) last[1] = Math.max(last[1], range[1]); else merged.push([...range]);
  }
  return {chars, ranges: merged};
}
function hl(text, words) {
  if (!words?.length || !text) return esc(text || '');
  const {chars, ranges} = matchRanges(text, words);
  let out = '', from = 0;
  for (const [start, end] of ranges) {
    out += esc(chars.slice(from, start).join('')) + '<mark>' + esc(chars.slice(start, end).join('')) + '</mark>';
    from = end;
  }
  return out + esc(chars.slice(from).join(''));
}
// A short window of text around the first match, highlighted.
function snippet(text, words, size = 220) {
  if (!text) return '';
  const {chars, ranges} = matchRanges(text, words);
  if (!ranges.length || chars.length <= size) return hl(text, words);
  const start = Math.max(0, Math.min(ranges[0][0] - 60, chars.length - size));
  const piece = chars.slice(start, start + size).join('');
  return (start ? '… ' : '') + hl(piece, words) + (start + size < chars.length ? ' …' : '');
}
// Score of a text for the search: 0 unless it has every word; the full phrase ranks first.
const hits = (words, ...fields) => {
  const hay = fold(fields.flat().filter(Boolean).join(' '));
  if (!words.length || !words.every(word => hasWord(hay, word))) return 0;
  return 1 + (words.length > 1 && phraseRe(words).test(hay) ? 10 : 0) + [...hay.matchAll(wordRe(words[0]))].length / 100;
};
const articleText = article => [article.headline, article.summary, article.topics, article.source.title, article.source.publisher,
  article.company_ids.map(companyName), article.points.map(point => [point.headline, point.summary])];

// ---------- Articles: one per source document ----------
function sourceBox(article, {full = false} = {}) {
  const s = article.source;
  const saved = evidenceHref(s.url);
  const origin = externalHref(s.origin_url);
  const pages = s.pages.length ? `trích từ trang ${s.pages.slice(0, full ? 40 : 8).join(', ')}${!full && s.pages.length > 8 ? ` (+${s.pages.length - 8})` : ''}` : '';
  return `<div class="srcbox"><span class="lbl">Nguồn</span><div>
    <b>${esc(s.title)}</b>${s.publisher ? ` · ${esc(s.publisher)}` : ''}
    <div class="note">${[s.file_name ? 'Tệp ' + esc(s.file_name) : '', s.origin_host ? esc(s.origin_host) : '', s.published?.at ? 'đăng ' + esc(pubText(s.published)) + (s.published.source === 'url' ? ' (theo URL)' : '') : 'chưa rõ ngày đăng', s.collected_at ? 'thu thập ' + esc(timeOf(s.collected_at, true)) : '', pages, s.figures ? `${s.figures} số liệu đã trích` : ''].filter(Boolean).join(' · ')}</div>
    <div class="links">${saved ? `<a href="${esc(saved)}" target="_blank" rel="noopener noreferrer">Mở bản lưu ↗</a>` : ''}${origin ? `<a href="${esc(origin)}" target="_blank" rel="noopener noreferrer">Trang gốc ↗</a>` : ''}</div>
  </div></div>`;
}
const articleMeta = article => `<div class="meta">${article.company_ids.map(companyTag).join('<span class="dot"></span>')}<span class="dot"></span>${pubChip(article.source.published)}${collectChip(article.source.collected_at)}</div>`;

function leadStory(article) {
  const points = article.points.slice(1, 5);
  const press = relatedBriefs(article);
  return `<article class="lead">
    <div class="kicker">${newBadge('articles', article.id)}Tin chính · ${esc(article.topics.slice(0, 3).join(' · '))}</div>
    <h2><button type="button" data-article="${esc(article.id)}">${esc(article.headline)}</button></h2>
    ${articleMeta(article)}
    ${article.summary ? `<p class="dek" style="margin-top:12px">${esc(article.summary)}</p>` : ''}
    ${points.length ? `<div class="points"><b>Các ý chính khác trong tài liệu</b><ul>${points.map(point => `<li><span class="pt">${esc(point.topic_label)}</span><div><b>${esc(point.headline)}</b>${point.summary ? `<p>${esc(point.summary)}</p>` : ''}</div></li>`).join('')}</ul></div>` : ''}
    ${sourceBox(article)}
    <div class="lead-foot"><button type="button" class="btn" data-article="${esc(article.id)}">Đọc toàn bài · ${article.points.length} ý, kèm trích dẫn →</button></div>
    ${press.length ? `<div class="also"><b>Báo chí đưa tin cùng chủ đề</b>${press.map(item => `<a href="${esc(externalHref(item.url))}" target="_blank" rel="noopener noreferrer">${esc(item.title)} <span class="note">· ${esc(item.publisher)}</span></a>`).join('')}</div>` : ''}
  </article>`;
}
function storyCard(article) {
  return `<article class="story"><div class="kicker">${newBadge('articles', article.id)}${esc(article.topic_label)}</div>
    <h3><button type="button" data-article="${esc(article.id)}">${esc(article.headline)}</button></h3>
    ${article.summary ? `<p>${esc(article.summary)}</p>` : ''}
    ${otherPoints(article, 2)}
    <div class="meta">${companyTag(article.company_id)}<span class="dot"></span>${pubChip(article.source.published)}${collectChip(article.source.collected_at)}</div>
    <div class="src-line">Nguồn: <b>${esc(article.source.title)}</b>${article.source.publisher ? ' · ' + esc(article.source.publisher) : ''} · ${article.points.length} ý</div></article>`;
}

// ---------- Front page ----------
function ticker() {
  const preferred = ['npl_ratio', 'pre_tax_profit', 'loan_growth', 'gross_loans'];
  const order = [...preferred, ...indicators().map(item => item.id).filter(id => !preferred.includes(id))];
  const items = [];
  for (const indicatorId of order) {
    for (const company of core()) {
      const record = recordOf(company.id, indicatorId);
      if (record && items.length < 7) items.push({company, indicatorId, record, cell: cellOf(company.id, indicatorId)});
    }
  }
  if (!items.length) return '';
  return `<div class="ticker" aria-label="Chỉ số đáng chú ý"><span class="lbl">Chỉ số</span>${items.map(({company, indicatorId, record, cell}) =>
    `<button type="button" data-cell="${esc(company.id)}|${esc(indicatorId)}"><b>${esc(shortName(company.id))}</b> ${esc(by.indicator.get(indicatorId).short)} <b class="num">${esc(record.display)}</b><small>${esc(periodText(cell.period))}</small></button>`).join('')}</div>`;
}

const dayOf = article => (article.source.collected_at || '').slice(0, 10);
// Cards show the first point as headline; list the other points so the card matches the full article.
function otherPoints(article, limit = 3) {
  const rest = article.points.slice(1);
  if (!rest.length) return '';
  return `<div class="more-pts"><b>Cũng trong bài:</b><ul>${rest.slice(0, limit).map(point => `<li><span class="pt">${esc(point.topic_label)}</span> ${esc(point.headline)}</li>`).join('')}${rest.length > limit ? `<li class="note">+${rest.length - limit} ý khác</li>` : ''}</ul></div>`;
}
function sideCard(article) {
  return `<article class="side-card"><div class="kicker">${newBadge('articles', article.id)}${esc(article.topic_label)}</div>
    <h3><button type="button" data-article="${esc(article.id)}">${esc(article.headline)}</button></h3>
    ${article.summary ? `<p>${esc(article.summary)}</p>` : ''}
    ${otherPoints(article, 2)}
    <div class="meta">${companyTag(article.company_id)}<span class="dot"></span>${pubChip(article.source.published)}${collectChip(article.source.collected_at)}</div>
    <div class="src-line">Nguồn: <b>${esc(article.source.title)}</b>${article.source.publisher ? ' · ' + esc(article.source.publisher) : ''} · ${article.points.length} ý</div></article>`;
}
// While searching: the points below the headline that contain the words, with title and snippet.
function matchedPoints(article, words) {
  const found = article.points.slice(1)
    .map(point => ({point, score: hits(words, point.headline, point.summary, point.quote, point.topic_label)}))
    .filter(row => row.score).sort((a, b) => b.score - a.score);
  if (!found.length) return '';
  return `<div class="more-pts hit-pts"><b>Khớp “${esc(state.query)}” trong bài (${found.length} ý):</b><ul>${found.slice(0, 4).map(({point}) => {
    const body = [point.summary, point.quote].find(text => matchRanges(text || '', words).ranges.length) || point.summary;
    return `<li><button type="button" class="hit" data-article="${esc(article.id)}"><span class="pt">${esc(point.topic_label)}</span> <span class="hh">${hl(point.headline, words)}</span></button>${body ? `<p>${snippet(body, words)}</p>` : ''}${point.page ? `<span class="note">trang ${esc(point.page)}</span>` : ''}</li>`;
  }).join('')}${found.length > 4 ? `<li class="note">+${found.length - 4} ý khớp khác</li>` : ''}</ul></div>`;
}
function archiveCard(article, words = []) {
  const searched = words.length ? matchedPoints(article, words) : '';
  return `<article class="arch${isNew('articles', article.id) ? ' is-new' : ''}"><div class="kicker">${newBadge('articles', article.id)}${article.topics.slice(0, 3).map(topic => hl(topic, words)).join(' · ')}</div>
    <h3><button type="button" data-article="${esc(article.id)}">${hl(article.headline, words)}</button></h3>
    ${article.summary ? `<p>${words.length ? snippet(article.summary, words, 320) : esc(article.summary)}</p>` : ''}
    ${searched || otherPoints(article)}
    <div class="meta">${article.company_ids.map(companyTag).join('<span class="dot"></span>')}<span class="dot"></span>${pubChip(article.source.published)}${collectChip(article.source.collected_at)}</div>
    <div class="src-line">Nguồn: <b>${esc(article.source.title)}</b>${article.source.publisher ? ' · ' + esc(article.source.publisher) : ''}${article.source.published?.at ? ' · đăng ' + esc(pubText(article.source.published)) : ''}${article.source.collected_at ? ' · thu thập ' + esc(timeOf(article.source.collected_at, true)) : ''}</div></article>`;
}

// ---------- Front page: today's edition only ----------
function home() {
  const latestDay = news.articles.length ? dayOf(news.articles[0]) : '';
  // Articles new in this run lead the page, then the rest of the latest day.
  const today = news.articles.filter(article => isNew('articles', article.id) || dayOf(article) === latestDay)
    .sort((a, b) => isNew('articles', b.id) - isNew('articles', a.id));
  const older = news.articles.length - today.length;
  const [lead, ...rest] = today;
  return `${editionBox()}${ticker()}
  <form class="home-search" role="search" data-search-form><input type="search" name="q" placeholder="Tìm trong các bài tổng hợp: tên công ty, chủ đề, từ khóa… (vd: nợ xấu, Mcredit, lợi nhuận)" aria-label="Tìm trong bản tin" value="${esc(state.query)}"><button type="submit">Tìm</button></form>
  ${lead ? `<div class="grid front">
    <div>${leadStory(lead)}</div>
    <aside class="rule-l">${rest.slice(0, 3).map(sideCard).join('') || '<p class="note">Chỉ có một bài tổng hợp trong số này.</p>'}</aside>
  </div>
  ${rest.length > 3 ? `<section class="more-articles"><div class="section-h"><h2>Các bài khác trong số này</h2><span>${rest.length - 3} bài</span></div><div class="arch-grid">${rest.slice(3).map(article => archiveCard(article)).join('')}</div></section>` : ''}
  <p class="edition-foot">${older ? `Các bài của những số trước (${older} bài) nằm trong mục <a href="#news">Tin tức →</a>` : 'Đây là số đầu tiên. Các bài của những số sau sẽ được lưu trong mục <a href="#news">Tin tức</a>.'}</p>`
  : '<div class="empty-state"><b>Chưa có bài tổng hợp cho số này</b>Chạy pipeline để đọc tài liệu mới.</div>'}`;
}

// ---------- News: archive of every summary article, with keyword search ----------
function newsResults() {
  const words = tokens(state.query);
  const companyOk = ids => state.newsCompany === 'all' || (state.newsCompany === 'other' ? ids.some(id => id && !isCore(id)) : ids.includes(state.newsCompany));
  const list = news.articles.filter(article => companyOk(article.company_ids) && (state.newsTopic === 'all' || article.topics.includes(state.newsTopic))
    && matches(words, articleText(article)));
  const days = [...new Set(list.map(dayOf))];
  const summary = words.length ? `<p class="result-line"><b>${list.length}</b> bài tổng hợp có “${esc(state.query)}” <button type="button" class="linkbtn" data-clear-search>Xóa tìm kiếm</button></p>` : '';
  return `${summary}${days.length ? days.map(day => `<h2 class="day-h">${esc(day ? dayTitle(day) : 'Chưa rõ ngày')}</h2><div class="arch-grid">${list.filter(article => dayOf(article) === day).map(article => archiveCard(article, words)).join('')}</div>`).join('')
    : '<p class="note" style="margin-top:16px">Không có bài phù hợp. Thử từ khóa khác hoặc bỏ bộ lọc.</p>'}`;
}
function newsView() {
  const companies = [['all', 'Tất cả'], ...core().map(row => [row.id, shortName(row.id), logo(row.id, 'sm')]), ['other', 'Khác']];
  const topics = [['all', 'Tất cả'], ...[...new Set(news.articles.flatMap(article => article.topics))].map(label => [label, label])];
  const chips = (rows, key) => rows.map(([id, label, mark = '']) => `<button type="button" data-filter="${key}|${esc(id)}" aria-pressed="${state[key] === id}">${mark}${esc(label)}</button>`).join('');
  const days = new Set(news.articles.map(dayOf)).size;
  return `<div class="page-h"><div class="kicker">Tin tức</div><h1>Kho bài tổng hợp</h1></div>
    <div class="news-search"><input type="search" id="news-q" placeholder="Tìm theo từ khóa: nợ xấu, Mcredit, lợi nhuận 2025… (không cần gõ dấu)" aria-label="Tìm bài theo từ khóa" value="${esc(state.query)}" autocomplete="off"></div>
    <div class="filters"><span>Công ty</span>${chips(companies, 'newsCompany')}</div>
    <div class="filters"><span>Chủ đề</span>${chips(topics, 'newsTopic')}</div>
    <div id="news-results">${newsResults()}</div>`;
}

// ---------- Collected links (inputs of the pipeline), shown under Sources ----------
function linkResults() {
  const words = tokens(state.linkQuery);
  const items = [...news.briefs, ...news.reports].filter(item => matches(words, briefText(item)))
    .sort((a, b) => b.collected_at.localeCompare(a.collected_at));
  const days = [...new Set(items.map(item => item.date))];
  const dated = items.filter(item => item.published?.at).length;
  return `<p class="note" style="margin:8px 0 0">${items.length} link${words.length ? ` có “${esc(state.linkQuery)}”` : ''} · tiêu đề gốc của nơi đăng, chưa được đọc nội dung · ${dated}/${items.length} có ngày đăng (* = đọc từ URL) · nhóm theo ngày hệ thống phát hiện</p>
    ${days.map(day => `<h3 class="day-h" style="font-size:17px">${esc(dayTitle(day))}</h3><ul class="briefs">${items.filter(item => item.date === day).map(item => briefItem(item, {words})).join('')}</ul>`).join('')}`;
}

// ---------- Indicators ----------
function indicatorData(item) {
  const coreRows = core().map(company => ({company, cell: cellOf(company.id, item.id)}));
  const otherRows = others().map(company => ({company, cell: cellOf(company.id, item.id)})).filter(row => row.cell?.record_id);
  const withData = [...coreRows, ...otherRows].filter(row => row.cell?.record_id);
  // Comparison period: where most tier-1 companies have a value (all companies only if none do).
  const coreData = coreRows.filter(row => row.cell?.record_id);
  const counts = {};
  for (const row of coreData.length ? coreData : withData) counts[row.cell.period] = (counts[row.cell.period] || 0) + 1;
  const period = Object.keys(counts).sort((a, b) => counts[b] - counts[a] || periodKey(b) - periodKey(a))[0] || null;
  const multiPeriod = withData.some(row => row.cell.history.length >= 2);
  // Template by rule: how many tier-1 companies have a value. "Other" is reference only, never the hero.
  const template = item.chart || (coreData.length === 0 ? 'empty' : coreData.length === 1 ? 'stat' : 'bars');
  return {coreRows, otherRows, withData, coreData, period, multiPeriod, template, coreFilled: coreData.length};
}

function insightLine(item, data) {
  const same = data.coreData.filter(row => row.cell.period === data.period).map(row => ({row, record: by.record.get(row.cell.record_id)}));
  const reference = data.otherRows.length ? ` Nhóm Khác (${esc(data.otherRows.map(row => row.company.name).join(', '))}) chỉ để tham khảo.` : '';
  if (same.length < 2) {
    const missing = data.coreRows.filter(row => !row.cell?.record_id).map(row => shortName(row.company.id));
    if (!data.coreData.length) return data.otherRows.length ? `Chưa có số của ${core().length} công ty chính.${reference}` : '';
    return `Trong ${core().length} công ty chính mới có số của ${esc(data.coreData.map(row => shortName(row.company.id)).join(', '))}. ${missing.length ? 'Chưa có số để so sánh với ' + esc(missing.join(', ')) + '.' : ''}${reference}`;
  }
  const sorted = [...same].sort((a, b) => b.record.value - a.record.value);
  const top = sorted[0], low = sorted[sorted.length - 1];
  let text = `Trong ${same.length} công ty có số ${esc(periodText(data.period).toLowerCase())}, ${esc(shortName(top.row.company.id))} cao nhất (${esc(top.record.display)}), ${esc(shortName(low.row.company.id))} thấp nhất (${esc(low.record.display)}).`;
  const hc = sorted.findIndex(entry => entry.row.company.id === 'hc');
  if (hc >= 0) text += ` Home Credit đứng thứ ${hc + 1}/${same.length}${item.higher_is_better === false ? ' (chỉ số này càng thấp càng tốt)' : item.higher_is_better === true ? ' (chỉ số này càng cao càng tốt)' : ''}.`;
  return text + reference;
}

function matrixCell(company, indicatorId) {
  const cell = cellOf(company, indicatorId);
  if (!cell) return '<td><span class="cell empty">–</span></td>';
  if (!cell.record_id) {
    return cell.gap.reason === 'needs_review'
      ? `<td><button type="button" class="cell empty review" data-gap="${esc(company)}|${esc(indicatorId)}">${esc(cell.gap.label)}</button></td>`
      : `<td><span class="cell empty">${esc(cell.gap.label)}</span></td>`;
  }
  const record = by.record.get(cell.record_id);
  return `<td><button type="button" class="cell" data-cell="${esc(company)}|${esc(indicatorId)}"><span class="v num">${esc(record.display)} ${statusMark(record.status, cell.conflict_ids.length)}</span><span class="p">${esc(periodText(cell.period))}</span></button></td>`;
}
function matrix() {
  const items = indicators();
  const row = (company, klass = '') => `<tr class="${klass}"><th scope="row"><a href="#data/company/${esc(company.id)}" style="text-decoration:none">${logo(company.id, 'sm')}${esc(company.name)}</a><small>${esc(company.role_label)}</small></th>${items.map(item => matrixCell(company.id, item.id)).join('')}</tr>`;
  return `<div class="matrix-wrap"><table class="matrix"><thead><tr class="topics"><th></th>${dash.topics.map(topic => `<th colspan="${topic.indicators.length}">${esc(topic.label)}</th>`).join('')}</tr>
    <tr class="inds"><th>Công ty</th>${items.map(item => `<th><a href="#data/indicator/${esc(item.id)}" style="text-decoration:none">${esc(item.short)}</a></th>`).join('')}</tr></thead><tbody>
    ${core().map(company => row(company, company.benchmark ? 'bench' : '')).join('')}
    ${others().length ? `<tr class="group"><th colspan="${items.length + 1}">Khác · công ty mới hoặc ngân hàng mẹ</th></tr>${others().map(company => row(company)).join('')}` : ''}
  </tbody></table></div>`;
}

// ---------- Số liệu: one tab, two ways to read the same table ----------
function companyList() {
  const known = new Set(dash.companies.map(row => row.id));
  const fromNews = Object.keys(news.entity_names || {}).filter(id => !known.has(id) && news.briefs.some(item => item.company_ids.includes(id)))
    .map(id => ({id, name: news.entity_names[id], group: 'news', role_label: 'Chỉ xuất hiện trên tin tức'}));
  return {coreRows: core(), otherRows: [...others(), ...fromNews]};
}

const valueCell = point => point
  ? `<td class="num${isNew('records', point.record_id) ? ' is-new' : ''}"><button type="button" class="cellbtn" data-record="${esc(point.record_id)}">${esc(point.display)} ${statusMark(point.status)}</button>${newBadge('records', point.record_id)}${by.changed.has(point.record_id) ? `<small class="changed">đã đổi từ ${esc(by.changed.get(point.record_id).from)}</small>` : ''}</td>`
  : '<td><span class="note">–</span></td>';
const gapCell = (companyId, indicatorId, cell) => cell?.gap?.reason === 'needs_review'
  ? `<button type="button" class="cellbtn note" data-gap="${esc(companyId)}|${esc(indicatorId)}">◷ ${esc(cell.gap.label)}</button>`
  : `<span class="note">${esc(cell?.gap?.label || 'Chưa thu thập')}</span>`;
const sortPeriods = list => [...new Set(list)].sort((a, b) => periodKey(a) - periodKey(b));

function switcher(mode, id) {
  const link = (target, label) => `<a href="#data/${target}${id && target === mode ? '/' + encodeURIComponent(id) : ''}" role="button" aria-pressed="${mode === target}">${label}</a>`;
  return `<div class="switch" role="group" aria-label="Cách xem">${link('indicator', 'Theo chỉ số')}${link('company', 'Theo công ty')}</div>`;
}

function byIndicator(requested) {
  const coverageOf = item => core().filter(company => cellOf(company.id, item.id)?.record_id).length;
  const item = by.indicator.get(requested) || indicators().find(row => coverageOf(row) > 0) || indicators()[0];
  const topic = by.topicOf.get(item.id);
  const data = indicatorData(item);
  const nav = dash.topics.map(group => `<h4>${esc(group.label)}</h4>${group.indicators.map(row => `<a href="#data/indicator/${esc(row.id)}" ${row.id === item.id ? 'aria-current="page"' : ''}><span>${esc(row.label)}</span><small>${coverageOf(row)}/${core().length}</small></a>`).join('')}`).join('');
  const rows = [...data.coreRows, ...data.otherRows];
  const periods = sortPeriods(rows.flatMap(row => row.cell?.history?.map(point => point.period) || []));
  const line = ({company, cell}) => `<tr class="${company.id === 'hc' ? 'hc' : ''}"><th scope="row"><a href="#data/company/${esc(company.id)}">${logo(company.id, 'sm')}${esc(company.name)}</a></th>
    ${periods.length && cell?.record_id ? periods.map(period => valueCell(cell.history.find(point => point.period === period))).join('')
      : `<td colspan="${Math.max(1, periods.length)}">${gapCell(company.id, item.id, cell)}</td>`}</tr>`;
  const polarity = item.higher_is_better === false ? 'Càng thấp càng tốt.' : item.higher_is_better === true ? 'Càng cao càng tốt.' : '';
  const insight = insightLine(item, data);
  return `<div class="ind-layout"><nav class="side" aria-label="Chỉ số">${nav}</nav>
  <section>
    <div class="chart-h"><div><div class="kicker">${esc(topic.label)}</div><h2>${esc(item.label)}</h2></div>
      <div class="cover">Có số <b>${data.coreFilled}/${core().length}</b> công ty chính${data.otherRows.length ? ` · +${data.otherRows.length} khác` : ''}</div></div>
    <p class="note" style="margin:0 0 10px">${esc(item.unit === '%' ? 'Đơn vị: %' : 'Đơn vị: tỷ đồng')}${item.time_basis ? ' · ' + esc(item.time_basis) : ''}${polarity ? ' · ' + polarity : ''}${item.definition ? ' · ' + esc(item.definition) : ''}</p>
    ${insight ? `<p class="insight-line">${insight}</p>` : ''}
    <div class="matrix-wrap"><table class="history"><thead><tr><th>Công ty</th>${periods.length ? periods.map(period => `<th>${esc(periodText(period))}</th>`).join('') : '<th>Trạng thái</th>'}</tr></thead><tbody>
      ${data.coreRows.map(line).join('')}
      ${data.otherRows.length ? `<tr class="group"><th colspan="${Math.max(1, periods.length) + 1}">Khác · chỉ để tham khảo, không so sánh trực tiếp</th></tr>${data.otherRows.map(line).join('')}` : ''}
    </tbody></table></div>    ${(topic.rules || []).length ? `<ul class="rules">${topic.rules.map(rule => `<li><span class="mark ${rule.level === 'bad' ? 'bad' : 'warn'}">${rule.level === 'bad' ? '!' : 'i'}</span><span>${esc(rule.text)}</span></li>`).join('')}</ul>` : ''}
  </section></div>`;
}

function byCompany(requested) {
  const {coreRows, otherRows} = companyList();
  const selected = [...coreRows, ...otherRows].find(row => row.id === requested) || coreRows[0];
  const filledOf = id => indicators().filter(item => cellOf(id, item.id)?.record_id).length;
  const nav = rows => rows.map(row => `<a href="#data/company/${esc(row.id)}" ${row.id === selected.id ? 'aria-current="page"' : ''}><span>${logo(row.id, 'sm')}${esc(row.name)}</span><small>${filledOf(row.id)}/${indicators().length}</small></a>`).join('');
  const periods = sortPeriods(indicators().flatMap(item => cellOf(selected.id, item.id)?.history?.map(point => point.period) || []));
  const compare = selected.id !== 'hc';
  const body = dash.topics.map(topic => `<tr class="group"><th colspan="${Math.max(1, periods.length) + 1 + compare}">${esc(topic.label)}</th></tr>${topic.indicators.map(item => {
    const cell = cellOf(selected.id, item.id);
    const hc = compare ? recordOf('hc', item.id) : null;
    const values = periods.length && cell?.record_id ? periods.map(period => valueCell(cell.history.find(point => point.period === period))).join('')
      : `<td colspan="${Math.max(1, periods.length)}">${gapCell(selected.id, item.id, cell)}</td>`;
    return `<tr><th scope="row"><a href="#data/indicator/${esc(item.id)}">${esc(item.label)}</a></th>${values}${compare ? `<td class="num">${hc ? `${esc(hc.display)} <small class="note">${esc(periodText(cellOf('hc', item.id).period))}</small>` : '<span class="note">–</span>'}</td>` : ''}</tr>`;
  }).join('')}`).join('');
  const articles = news.articles.filter(article => article.company_ids.includes(selected.id));
  const timeline = news.briefs.filter(item => item.company_ids.includes(selected.id)).slice(0, 10);
  const parked = dash.records.filter(row => row.company_id === selected.id && !row.eligible);
  return `<div class="ind-layout"><nav class="side" aria-label="Công ty"><h4>Công ty chính</h4>${nav(coreRows)}${otherRows.length ? `<h4>Khác</h4>${nav(otherRows)}` : ''}</nav>
  <section>
    <div class="chart-h"><div><div class="kicker">${esc(selected.role_label || 'Đối thủ')}</div><h2 class="with-logo">${logo(selected.id, 'lg')}${esc(selected.name)}</h2></div>
      <div class="cover">Có số <b>${filledOf(selected.id)}/${indicators().length}</b> chỉ số</div></div>
    ${selected.parent_note ? '<div class="preview">Ngân hàng mẹ: số liệu hợp nhất hoặc riêng ngân hàng, chỉ để tham khảo.</div>' : ''}
    <div class="matrix-wrap"><table class="history"><thead><tr><th>Chỉ số</th>${periods.length ? periods.map(period => `<th>${esc(periodText(period))}</th>`).join('') : '<th>Trạng thái</th>'}${compare ? '<th>Home Credit (kỳ gần nhất)</th>' : ''}</tr></thead><tbody>${body}</tbody></table></div>    <div class="two">
      <div><div class="section-h"><h2>Bài tổng hợp</h2><span>${articles.length}</span></div>
        <ul class="timeline">${articles.map(article => `<li><div class="when"><b>${esc(article.topic_label)}</b>${article.source.published?.at ? 'Đăng ' + esc(pubText(article.source.published)) : 'Chưa rõ ngày đăng'}</div><div><button type="button" class="h" data-article="${esc(article.id)}">${esc(article.headline)}</button><div class="meta" style="margin-top:3px"><span>${article.points.length} ý · ${esc(article.source.title)}</span></div></div></li>`).join('') || '<li><span class="note">Chưa có bài tổng hợp.</span></li>'}</ul></div>
      <aside class="rule-l"><div class="section-h"><h2>Tin báo gần đây</h2><span>${timeline.length}</span></div>
        <ul class="timeline">${timeline.map(item => `<li><div class="when"><b>${esc(item.topic_label)}</b>${item.published?.at ? 'Đăng ' + esc(pubText(item.published)) : 'Thấy ' + esc(timeOf(item.collected_at, true))}</div><div><a href="${esc(externalHref(item.url))}" target="_blank" rel="noopener noreferrer">${esc(item.title)}</a><div class="meta" style="margin-top:3px"><span>${esc(item.publisher)}</span></div></div></li>`).join('') || '<li><span class="note">Chưa có tin.</span></li>'}</ul></aside>
    </div>
    ${parked.length ? `<details class="box"><summary>Số liệu chưa đủ điều kiện (${parked.length})</summary><div>${parked.map(row => `<div class="alt"><span><b>${esc(by.indicator.get(row.indicator_id)?.label || row.indicator_id)}</b> · ${esc(row.display || '—')} <span class="note">${esc(periodText(row.period))} · ${esc(row.issue_labels.join(' · '))}</span></span><span>${sourceLink(row.source, row.page, row.page ? 'Trang ' + row.page : 'Nguồn')}</span></div>`).join('')}</div></details>` : ''}
  </section></div>`;
}

function dataView(mode, id) {
  const preview = dash.quality.approved ? '' : '<div class="preview" role="note"><b>⚠</b><div>Số liệu do AI trích từ tài liệu gốc, <b>chưa được analyst duyệt</b>. Bấm từng số để xem câu trích và trang nguồn.</div></div>';
  return `${preview}${switcher(mode, id)}${mode === 'company' ? byCompany(id) : byIndicator(id)}`;
}

// ---------- Sources & data quality ----------
function hbars(entries) {
  const max = Math.max(...entries.map(([, count]) => count), 1);
  return entries.length ? `<div class="hbars">${entries.map(([label, count]) => `<div class="hbar" style="grid-template-columns:minmax(150px,220px) minmax(0,1fr) 34px"><span title="${esc(label)}">${esc(label)}</span><i style="width:${count / max * 100}%"></i><b class="num">${count}</b></div>`).join('')}</div>` : '<p class="note">Không có.</p>';
}
// ---------- Đề xuất theo dõi: a person decides, the next run applies ----------
const runId = new URLSearchParams(location.search).get('run');
let watchMessage = '';

function watchSection() {
  const w = dash.watch;
  if (!w || window.MI_STATIC) return '';  // follow/dismiss needs the local server
  const companyCard = row => `<article class="wcard">
    <div class="wcard-h"><b>${esc(row.name)}</b><span class="chip ${row.known ? '' : 'warn'}">${esc(row.status)}</span></div>
    <p class="note">${row.insights} ý chính · ${row.documents} tài liệu · ${row.press} tin báo nhắc tới</p>
    ${row.examples.length ? `<ul class="wex">${row.examples.map(item => `<li>${esc(item.text)}${item.publisher ? ` <span class="note">· ${esc(item.publisher)}</span>` : ''}</li>`).join('')}</ul>` : ''}
    <div class="wact">
      <button type="button" data-watch="follow" data-key="${esc(row.key)}" data-name="${esc(row.name)}" data-group="core">Theo dõi · nhóm chính</button>
      <button type="button" class="ghost" data-watch="follow" data-key="${esc(row.key)}" data-name="${esc(row.name)}" data-group="other">Theo dõi · nhóm Khác</button>
      <button type="button" class="ghost" data-watch="dismiss" data-key="${esc(row.key)}" data-name="${esc(row.name)}">Bỏ qua</button>
    </div></article>`;
  const topicOptions = [...w.topics.map(topic => [topic.id, topic.label]), ['added', 'Chỉ tiêu bổ sung (nhóm mới)']]
    .map(([id, label]) => `<option value="${esc(id)}"${id === 'added' ? ' selected' : ''}>${esc(label)}</option>`).join('');
  const indicatorCard = row => `<article class="wcard">
    <div class="wcard-h"><b>${esc(row.name)}</b><span class="chip">${row.count} lần · ${row.documents} tài liệu</span></div>
    <p class="note">${row.companies.length ? 'Công ty: ' + esc(row.companies.join(', ')) : 'Chưa gắn công ty'}${row.units.length ? ' · đơn vị gặp: ' + esc(row.units.slice(0, 3).join(', ')) : ''}</p>
    <ul class="wex">${row.examples.map(item => `<li><b class="num">${esc(item.value)} ${esc(item.unit || '')}</b>${item.company ? ' · ' + esc(item.company) : ''} <span class="note">“${esc((item.quote || '').slice(0, 160))}”${item.page ? ' · trang ' + item.page : ''}</span></li>`).join('')}</ul>
    <details class="wform"><summary>Theo dõi chỉ tiêu này…</summary>
      <form data-watch-form data-key="${esc(row.key)}" data-name="${esc(row.name)}">
        <label>Tên tiếng Việt<input name="label_vi" required maxlength="80" value="${esc(row.name)}"></label>
        <label>Nhóm<select name="topic">${topicOptions}</select></label>
        <label>Đơn vị<select name="unit"><option value="%"${row.unit_guess === '%' ? ' selected' : ''}>%</option><option value="VND bn"${row.unit_guess !== '%' ? ' selected' : ''}>Tỷ đồng</option></select></label>
        <label>Chiều<select name="higher_is_better"><option value="true">Càng cao càng tốt</option><option value="false">Càng thấp càng tốt</option><option value="null">Không xác định</option></select></label>
        <button type="submit">Theo dõi</button>
      </form></details>
    <div class="wact"><button type="button" class="ghost" data-watch="dismiss" data-key="${esc(row.key)}" data-name="${esc(row.name)}">Bỏ qua</button></div></article>`;
  const followed = w.followed.map(row => `<li><b>${esc(row.name)}</b> <span class="note">· ${row.kind === 'company' ? (row.group === 'core' ? 'công ty · nhóm chính' : 'công ty · nhóm Khác') : 'chỉ tiêu'} · ${esc(timeOf(row.at, true))}</span>
    <button type="button" class="linkbtn" data-watch="undo" data-key="${esc(row.key)}">Hoàn tác</button></li>`).join('');
  return `<div class="section-h"><h2>Đề xuất theo dõi</h2></div>
    ${watchMessage ? `<p class="preview" role="status">${esc(watchMessage)}</p>` : ''}
    <div class="two watch">
      <div><h3>Công ty (${w.companies.length})</h3>${w.companies.map(companyCard).join('') || '<p class="note">Chưa có công ty nào ngoài danh sách được nhắc đủ nhiều.</p>'}</div>
      <div><h3>Chỉ tiêu (${w.indicators.length})</h3>${w.indicators.map(indicatorCard).join('') || '<p class="note">Chưa có đề xuất. AI ghi lại các chỉ tiêu ngoài danh mục (ROAA, thị phần, CIR…) khi đọc tài liệu mới, từ lượt chạy tới.</p>'}</div>
    </div>
    ${followed ? `<details class="box"><summary>Đã quyết định gần đây (${w.followed.length})</summary><ul class="wdone">${followed}</ul></details>` : ''}`;
}

async function sendWatch(body, button) {
  if (button) button.disabled = true;
  try {
    const response = await fetch('/api/watch', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-MI-Demo': 'local'},
      body: JSON.stringify({...body, run: runId})});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || 'HTTP ' + response.status);
    watchMessage = {followed: `Đã thêm "${body.label_vi || body.name}" vào danh sách theo dõi. Lượt chạy sau sẽ tìm và trích số cho mục này.`,
      dismissed: `Đã bỏ qua "${body.name}". Đề xuất này sẽ không hiện lại.`, undone: 'Đã hoàn tác.'}[data.state] || 'Đã lưu.';
    await load();
  } catch (error) {
    watchMessage = 'Không lưu được: ' + (error.message || 'cần mở bản tin qua server demo (scripts/run_live.ps1).');
    route();
  }
}

function sourcesView() {
  const o = dash.ops;
  const q = dash.quality;
  if (!o) return '<p class="note">Lô này chưa có thống kê nguồn. Chạy lại xuất dữ liệu để tạo.</p>';
  const n = value => Number(value || 0).toLocaleString('vi-VN');
  const kpi = (value, label, note = '') => `<div class="kpi"><b class="num">${n(value)}</b><span>${esc(label)}</span>${note ? `<small>${note}</small>` : ''}</div>`;
  const zero = value => value ? n(value) : '<span class="note">0</span>';
  const total = key => o.by_company.reduce((sum, row) => sum + (row[key] || 0), 0);
  const companyRows = o.by_company.map(row => `<tr class="${row.id === 'hc' ? 'hc' : ''}"><th scope="row">${row.id === 'other' ? 'Khác / thị trường' : `<a href="#data/company/${esc(row.id)}">${logo(row.id, 'sm')}${esc(row.name)}</a>`}</th>
    ${['links', 'documents', 'used', 'rejected', 'figures', 'eligible', 'approved', 'insights'].map(key => `<td class="num">${zero(row[key])}</td>`).join('')}</tr>`).join('');
  const companyTotal = `<tr class="total"><th scope="row">Tổng</th>${['links', 'documents', 'used', 'rejected', 'figures', 'eligible', 'approved', 'insights'].map(key => `<td class="num">${n(total(key))}</td>`).join('')}</tr>`;
  let lastTopic = '';
  const indicatorRows = o.by_indicator.map(row => {
    const head = row.topic !== lastTopic ? `<tr class="group"><th colspan="5">${esc(row.topic)}</th></tr>` : '';
    lastTopic = row.topic;
    return `${head}<tr><th scope="row"><a href="#data/indicator/${esc(row.id)}">${esc(row.label)}</a></th><td class="num">${zero(row.figures)}</td><td class="num">${zero(row.eligible)}</td><td class="num">${zero(row.approved)}</td>
      <td>${row.companies.length ? row.companies.map(id => esc(shortName(id))).join(', ') : '<span class="note">chưa có</span>'} <span class="note">(${row.companies.length}/${core().length})</span></td></tr>`;
  }).join('');
  const docRows = o.document_rows.map(row => `<tr><th scope="row">${newBadge('documents', row.url)}${row.url ? `<a href="${esc(externalHref(row.url))}" target="_blank" rel="noopener noreferrer">${esc(row.title)}</a>` : esc(row.title)}<small class="note" style="display:block;font-weight:400">${esc(row.publisher || '')}${row.collected_at ? ' · ' + esc(timeOf(row.collected_at, true)) : ''}</small></th>
    <td>${esc(row.company === 'other' ? 'Khác' : shortName(row.company))}</td><td>${esc(periodText(row.period))}</td>
    <td><span class="chip ${row.state === 'used' ? 'good' : row.state === 'held' ? 'warn' : row.state === 'queued' ? '' : 'bad'}">${esc(row.status_label)}</span>${row.reasons.length ? `<small class="note" style="display:block">${esc(row.reasons.join(' · '))}</small>` : ''}</td>
    <td class="num">${zero(row.figures)}</td><td class="num">${zero(row.insights)}</td></tr>`).join('');
  const hostRows = o.by_host.map(row => `<tr><th scope="row">${esc(row.publisher || row.host)}<small class="note" style="display:block;font-weight:400">${esc(row.host)}</small></th><td class="num">${n(row.links)}</td><td class="num">${zero(row.read)}</td></tr>`).join('');
  const dayRows = [...o.links.by_day].reverse().map(row => `<tr><th scope="row">${esc(dayTitle(row.day))}</th><td class="num">${n(row.count)}</td></tr>`).join('');
  const th = labels => labels.map(label => `<th${label.startsWith('#') ? ' class="num"' : ''}>${esc(label.replace(/^#/, ''))}</th>`).join('');
  return `${editionBox()}<div class="page-h"><div class="kicker">Nguồn &amp; dữ liệu</div><h1>Thống kê thu thập</h1></div>
    <div class="kpis">
      ${kpi(o.links.total, 'Link phát hiện', `${n(o.links.pdf)} PDF · ${n(o.links.articles)} bài báo · ${n(o.hosts_total)} trang web`)}
      ${kpi(o.links.waiting, 'Link chưa đọc', 'chờ các lượt sau')}
      ${kpi(o.documents.total, 'Tài liệu đã chọn đọc', `${n(o.documents.used)} đọc xong · ${n(o.documents.held)} giữ lại · ${n(o.documents.rejected + o.documents.failed)} bị loại`)}
      ${kpi(o.searches.total, 'Truy vấn tìm kiếm', `${n(o.searches.runs)} lượt chạy · ${n(o.searches.errors)} lỗi · ${n(o.searches.empty)} không kết quả`)}
      ${kpi(o.figures.total, 'Số liệu trích', `sau khi gộp trùng (AI đề xuất ${n(q.extracted)})`)}
      ${kpi(o.figures.eligible, 'Đủ điều kiện so sánh', o.figures.total ? Math.round(o.figures.eligible / o.figures.total * 100) + '% số liệu trích' : '')}
      ${kpi(o.figures.approved, 'Analyst đã duyệt', 'dùng được cho quyết định')}
      ${kpi(o.insights, 'Ý chính', 'nhận định kèm câu trích')}
    </div>
    ${watchSection()}
    <div class="section-h" style="margin-top:28px"><h2>Theo công ty</h2></div>
    <div class="matrix-wrap"><table class="history stats"><thead><tr>${th(['Công ty', '#Link', '#Tài liệu đọc', '#Đọc xong', '#Giữ / loại', '#Số liệu', '#Đủ điều kiện', '#Đã duyệt', '#Ý chính'])}</tr></thead><tbody>${companyRows}${companyTotal}</tbody></table></div>
    <div class="section-h" style="margin-top:28px"><h2>Theo chỉ số</h2></div>
    <div class="matrix-wrap"><table class="history stats"><thead><tr>${th(['Chỉ số', '#Số liệu', '#Đủ điều kiện', '#Đã duyệt', 'Công ty chính có số'])}</tr></thead><tbody>${indicatorRows}</tbody></table></div>
    <div class="section-h" style="margin-top:28px"><h2>Tài liệu đã xử lý</h2><span>${o.document_rows.length}</span></div>
    <div class="matrix-wrap"><table class="history stats"><thead><tr>${th(['Tài liệu', 'Công ty', 'Kỳ', 'Trạng thái', '#Số liệu', '#Ý chính'])}</tr></thead><tbody>${docRows || '<tr><td colspan="6" class="note">Chưa có tài liệu.</td></tr>'}</tbody></table></div>
    <div class="two" style="margin-top:28px">
      <div><div class="section-h"><h2>Theo trang web</h2><span>top ${o.by_host.length}/${o.hosts_total}</span></div>
        <table class="history stats"><thead><tr>${th(['Trang web', '#Link', '#Đã đọc'])}</tr></thead><tbody>${hostRows}</tbody></table></div>
      <aside><div class="section-h"><h2>Link theo ngày phát hiện</h2></div>
        <table class="history stats"><thead><tr>${th(['Ngày', '#Link mới'])}</tr></thead><tbody>${dayRows}</tbody></table></aside>
    </div>
    <details class="box" style="margin-top:24px"><summary>Vì sao số liệu chưa đủ điều kiện / analyst cần xác nhận gì</summary><div class="two">
      <div><h3>Lý do chưa đủ điều kiện</h3>${hbars(Object.entries(q.excluded))}</div>
      <div><h3>Analyst cần xác nhận</h3>${hbars(Object.entries(q.pending_reasons).slice(0, 8))}</div></div></details>
    <div class="section-h" style="margin-top:28px"><h2>Link đã phát hiện</h2><span>${news.briefs.length} bài báo · ${news.reports.length} tài liệu chưa đọc</span></div>
    <div class="news-search"><input type="search" id="links-q" placeholder="Tìm link theo tiêu đề, báo, công ty… (không cần gõ dấu)" aria-label="Tìm link đã phát hiện" value="${esc(state.linkQuery)}" autocomplete="off"></div>
    <div id="link-results">${linkResults()}</div>`;
}

// ---------- Drawer ----------
function openDrawer(html) {
  $('#drawer-body').innerHTML = html;
  $('#drawer').classList.add('open');
  $('#scrim').classList.add('open');
  $('#drawer').setAttribute('aria-hidden', 'false');
  $('#drawer-close').focus();
}
function closeDrawer() {
  $('#drawer').classList.remove('open');
  $('#scrim').classList.remove('open');
  $('#drawer').setAttribute('aria-hidden', 'true');
}
function storyDetail(article) {
  const press = relatedBriefs(article, 6);
  const words = tokens(state.query);
  return `<div class="kicker">Bài tổng hợp · ${esc(article.topics.join(' · '))}</div>
    <h2>${hl(article.headline, words)}</h2>
    ${articleMeta(article)}
    ${words.length ? `<p class="note">Đang tô vàng “${esc(state.query)}”.</p>` : ''}
    ${sourceBox(article, {full: true})}
    ${article.points.map((point, i) => `<section class="point${words.length && hits(words, point.headline, point.summary, point.quote) ? ' hit-point' : ''}"><div class="pt-h"><span class="n">${i + 1}</span><span>${esc(point.topic_label)} · ${esc(point.period_label)}${point.company_id !== article.company_id ? ' · ' + esc(companyName(point.company_id)) : ''}</span></div>
      <h4>${hl(point.headline, words)}</h4>${point.summary ? `<p class="body">${hl(point.summary, words)}</p>` : ''}
      ${point.quote ? `<blockquote>“${hl(point.quote, words)}”</blockquote>` : ''}<div class="note">${sourceLink({url: point.url}, point.page)}${point.also_pages?.length ? ` · cùng ý này ở ${point.also_pages.map(page => sourceLink({url: (point.url || '').split('#')[0] + '#page=' + page}, page, 'trang ' + page)).join(', ')}` : ''}</div></section>`).join('')}
    ${press.length ? `<h3>Báo chí đưa tin cùng chủ đề</h3><ul class="briefs">${press.map(item => briefItem(item, {compact: true, date: true})).join('')}</ul>` : ''}
    <p class="note" style="margin-top:18px">Bài tổng hợp tự động từ các nhận định AI trích trong cùng một tài liệu; mỗi ý kèm câu trích và trang gốc để kiểm tra.</p>`;
}
function evidenceBlock(record) {
  return record.evidence.map(item => `<div class="ev">${item.quote ? `<blockquote>“${esc(item.quote)}”</blockquote>` : ''}<div class="m">${esc(docTitle(record.source))}${item.publisher ? ' · ' + esc(item.publisher) : ''} · ${sourceLink({url: item.url}, item.page)}</div></div>`).join('');
}
function recordDetail(record, cell) {
  const item = by.indicator.get(record.indicator_id);
  const topic = by.topicOf.get(record.indicator_id);
  const alternatives = (cell?.other_ids || []).map(id => by.record.get(id)).filter(Boolean);
  return `<div class="kicker">${esc(companyName(record.company_id))} · ${esc(item?.label || record.indicator_id)}</div>
    <h2 class="num">${esc(record.display)}</h2>${statusChip(record.status)} ${cell?.conflict_ids?.length ? '<span class="chip bad">! Có giá trị khác cùng kỳ</span>' : ''}
    <dl class="facts"><dt>Kỳ</dt><dd>${esc(periodText(record.period))}${record.period_note ? ' · ' + esc(record.period_note) : ''}</dd>
      <dt>Phạm vi</dt><dd>${esc(record.scope_label || 'Chưa xác định')}</dd><dt>Chủ đề</dt><dd>${esc(topic?.label || '')}</dd>
      <dt>Số nguồn trùng khớp</dt><dd>${record.evidence.length}</dd></dl>
    ${record.review_reasons?.length ? `<h3>Analyst cần xác nhận</h3><div class="issues">${record.review_reasons.map(text => `<span class="chip warn">${esc(text)}</span>`).join('')}</div>` : ''}
    <h3>Chứng cứ</h3>${evidenceBlock(record)}
    ${cell?.history?.length > 1 ? `<h3>Theo kỳ</h3>${cell.history.map(point => `<div class="alt"><span>${esc(periodText(point.period))}</span><b class="num">${esc(point.display)}</b></div>`).join('')}` : ''}
    ${alternatives.length ? `<h3>Giá trị khác cùng kỳ</h3>${alternatives.map(row => `<div class="alt"><span><b class="num">${esc(row.display)}</b> · ${esc(row.scope_label || 'chưa rõ phạm vi')}</span><span>${sourceLink(row.source, row.page, 'Trang ' + (row.page || '?'))}</span></div>`).join('')}` : ''}
    ${topic?.rules?.length ? `<h3>Lưu ý so sánh</h3><ul class="rules">${topic.rules.map(rule => `<li><span class="mark ${rule.level === 'bad' ? 'bad' : 'warn'}">${rule.level === 'bad' ? '!' : 'i'}</span><span>${esc(rule.text)}</span></li>`).join('')}</ul>` : ''}`;
}
function gapDetail(companyId, indicatorId) {
  const rows = dash.records.filter(row => row.company_id === companyId && row.indicator_id === indicatorId);
  return `<div class="kicker">${esc(companyName(companyId))} · ${esc(by.indicator.get(indicatorId)?.label)}</div><h2 style="font-size:24px">Có số trích xuất, chưa đủ điều kiện</h2>
    <p class="note">AI đã trích các số dưới đây nhưng chưa đủ điều kiện so sánh. Analyst kiểm tra chứng cứ rồi duyệt hoặc loại.</p>
    ${rows.map(row => `<h3>${esc(row.display || '—')} · ${esc(periodText(row.period))}</h3><div class="issues">${row.issue_labels.map(text => `<span class="chip bad">${esc(text)}</span>`).join('')}${(row.review_reasons || []).slice(0, 4).map(text => `<span class="chip warn">${esc(text)}</span>`).join('')}</div><div style="margin-top:8px">${evidenceBlock(row)}</div>`).join('')}`;
}

// ---------- Routing and events ----------
function route() {
  let [view, mode, id] = location.hash.slice(1).split('/').map(part => { try { return decodeURIComponent(part); } catch { return part; } });
  // Old links (#indicators/x, #company/x) open the merged tab.
  if (view === 'indicators' || view === 'company') [view, mode, id] = ['data', view === 'company' ? 'company' : 'indicator', mode];
  const tab = ['home', 'news', 'data', 'sources'].includes(view) ? view : 'home';
  document.querySelectorAll('nav.tabs a').forEach(link => {
    if (link.dataset.tab === tab) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  closeDrawer();
  if (!dash) {
    $('#app').innerHTML = `<p role="status">${esc(failure || 'Đang tải số báo…')}</p>`;
    return;
  }
  $('#app').innerHTML = {home, news: newsView, data: () => dataView(mode === 'company' ? 'company' : 'indicator', id), sources: sourcesView}[tab]();
}

function showTip(target, event) {
  const tip = $('#tip');
  if (!target) { tip.style.display = 'none'; return; }
  const [name, value, period, status] = target.dataset.tip.split('|');
  tip.innerHTML = `<b>${esc(name)} · ${esc(value)}</b>${esc(period)} · ${esc(status)}<br>Bấm để xem chứng cứ`;
  tip.style.display = 'block';
  tip.style.left = Math.min(event.clientX + 14, innerWidth - 320) + 'px';
  tip.style.top = event.clientY + 14 + 'px';
}

document.addEventListener('click', event => {
  if (!dash) return;
  const watchButton = event.target.closest('[data-watch]');
  if (watchButton) {
    const {watch: action, key, name, group} = watchButton.dataset;
    if (action === 'undo' && !confirm('Hoàn tác quyết định này?')) return;
    sendWatch({action, key, name, group}, watchButton);
    return;
  }
  const filter = event.target.closest('[data-filter]');
  if (filter) {
    const [key, value] = filter.dataset.filter.split('|');
    state[key] = value;
    route();
    return;
  }
  if (event.target.closest('[data-clear-search]')) { setQuery(''); return; }
  const story = event.target.closest('[data-article]');
  if (story) {
    const article = by.article.get(story.dataset.article);
    if (article) { openDrawer(storyDetail(article)); $('#drawer-body .hit-point')?.scrollIntoView({block: 'start'}); }
    return;
  }
  const cellTarget = event.target.closest('[data-cell]');
  if (cellTarget) {
    const [companyId, indicatorId] = cellTarget.dataset.cell.split('|');
    const cell = cellOf(companyId, indicatorId);
    if (cell?.record_id) openDrawer(recordDetail(by.record.get(cell.record_id), cell));
    return;
  }
  const recordTarget = event.target.closest('[data-record]');
  if (recordTarget) {
    const record = by.record.get(recordTarget.dataset.record);
    if (record) openDrawer(recordDetail(record, cellOf(record.company_id, record.indicator_id)));
    return;
  }
  const gapTarget = event.target.closest('[data-gap]');
  if (gapTarget) openDrawer(gapDetail(...gapTarget.dataset.gap.split('|')));
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') closeDrawer();
  if ((event.key === 'Enter' || event.key === ' ') && event.target.matches('[role=button][data-cell],[role=button][data-gap]')) {
    event.preventDefault();
    event.target.click();
  }
});
// Search: the top bar and the front page jump to the news tab; the news tab filters as you type.
function setQuery(value) {
  state.query = value;
  document.querySelectorAll('[data-search-form] input[name=q]').forEach(input => { if (input !== document.activeElement) input.value = value; });
  if (location.hash.slice(1).split('/')[0] !== 'news') { location.hash = 'news'; return; }
  const box = $('#news-results');
  if (box) box.innerHTML = newsResults(); else route();
  const field = $('#news-q');
  if (field && field !== document.activeElement) field.value = value;
}
document.addEventListener('submit', event => {
  const form = event.target.closest('[data-watch-form]');
  if (!form) return;
  event.preventDefault();
  const data = new FormData(form);
  sendWatch({action: 'follow', key: form.dataset.key, name: form.dataset.name, label_vi: String(data.get('label_vi') || '').trim(),
    topic: data.get('topic'), unit: data.get('unit'), higher_is_better: JSON.parse(data.get('higher_is_better'))}, form.querySelector('button'));
});
document.addEventListener('submit', event => {
  const form = event.target.closest('[data-search-form]');
  if (!form || !dash) return;
  event.preventDefault();
  setQuery(form.querySelector('input[name=q]').value.trim());
});
document.addEventListener('change', event => {
  const menu = event.target.closest('[data-run-menu]');
  if (menu && /^[0-9a-f]{32}$/.test(menu.value)) location.href = '?run=' + menu.value + location.hash;
});
document.addEventListener('input', event => {
  if (event.target.id === 'news-q' && dash) setQuery(event.target.value);
  if (event.target.id === 'links-q' && dash) { state.linkQuery = event.target.value; $('#link-results').innerHTML = linkResults(); }
});
document.addEventListener('mousemove', event => showTip(event.target.closest('[data-tip]'), event));
$('#scrim').addEventListener('click', closeDrawer);
$('#drawer-close').addEventListener('click', closeDrawer);
window.addEventListener('hashchange', () => { route(); window.scrollTo(0, 0); });

function fillEdition() {
  const menu = window.MI_STATIC ? '' : runMenu();
  if (menu) $('#demo-result-info').innerHTML = menu;
  if (window.MI_STATIC) $('a[href="./index.html"]')?.remove();
  const edition = news.edition;
  const pending = dash.signals.filter(row => row.status !== 'approved' && !row.historic).length;
  $('#edition-date').innerHTML = `<b>${esc(edition.date ? dayTitle(edition.date) : 'Chưa có số báo')}</b>`;
  const run = dash.run_edition;
  if (run) {
    $('#edition-meta').innerHTML = `Lượt #${run.number} · Cập nhật lúc <b>${esc(timeOf(run.completed_at, true))}</b> (giờ Việt Nam) · +${run.counts.articles} bài mới · +${run.counts.links} link mới · ${pending} ý chờ duyệt`;
    return;
  }
  $('#edition-meta').innerHTML = `Số ${edition.number || 1} · Cập nhật lúc <b>${esc(timeOf(edition.updated_at) || '—')}</b> (giờ Việt Nam) · ${news.articles.filter(article => dayOf(article) === dayOf(news.articles[0] || {source: {}})).length} bài tổng hợp · ${edition.articles_today} link mới phát hiện · ${pending} ý chờ duyệt`;
}

async function load() {
  if (!batchUrl) return;
  route();
  try {
    if (window.MI_DATA) batch = window.MI_DATA;  // static build: data embedded, opens from file:// too
    else {
      const response = await fetch(batchUrl, {cache: 'no-store'});
      if (!response.ok) throw new Error('HTTP ' + response.status);
      batch = await response.json();
    }
    if (!batch.dashboard?.news) throw new Error('lô này được xuất trước bản cập nhật giao diện, cần chạy lại bước export');
    dash = batch.dashboard;
    news = dash.news;
    index();
    fillEdition();
  } catch (error) {
    failure = 'Không tải được dữ liệu: ' + error.message;
  }
  route();
}
load();
