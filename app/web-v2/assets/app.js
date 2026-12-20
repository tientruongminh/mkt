/* Market Intelligence v2: renders every page from reports/<id>/report.json.
   Plain browser JS, no build step. Design decisions D1–D32: co-so-khoa-hoc.html */
(function () {
  'use strict';

  var PAGES = [
    ['index.html', 'Báo cáo'],
    ['so-sanh.html', 'Bảng so sánh'],
    ['tin-tuc.html', 'Tin tức'],
    ['bao-cao.html', 'Kho báo cáo'],
    ['on-nhanh.html', 'Ôn nhanh']
  ];

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function $(sel) { return document.querySelector(sel); }
  function param(name) { return new URLSearchParams(location.search).get(name); }
  function tag(n) { return '<a class="dtag" href="co-so-khoa-hoc.html#d' + n + '" title="Quyết định thiết kế D' + n + '">D' + n + '</a>'; }
  function tags() { return Array.prototype.map.call(arguments, tag).join(''); }
  // [n] references become source chips (D19)
  var SRC = {};
  function noRefs(text) { return String(text || '').replace(/\s*\[\d+\]/g, ''); }
  function refs(text) {
    return esc(text).replace(/\[(\d+)\]/g, function (m, n) {
      var s = SRC[n];
      if (s && !s.url) return '<span class="src" title="[' + n + '] ' + esc(noRefs(s.title)) + ' (không có liên kết công khai)">' + n + '</span>';
      return s ? '<a class="src" href="' + esc(s.url) + '" target="_blank" rel="noopener" title="[' + n + '] ' + esc(noRefs(s.title)) + '">' + n + '</a>'
        : '<span class="src" title="Nguồn [' + n + ']">' + n + '</span>';
    });
  }
  function conf(n) {
    var word = n >= 3 ? 'Cao' : n === 2 ? 'Trung bình' : 'Thấp';
    var dots = [1, 2, 3].map(function (i) { return '<span class="dot' + (i <= n ? '' : ' off') + '"></span>'; }).join('');
    return '<span class="conf" aria-label="Độ tin cậy ' + word + '">' + dots + '<span style="margin-left:4px">Tin cậy: <b>' + word + '</b></span></span>';
  }
  function status(s) {
    if (s === 'Mới') return '<span class="chip new">Mới</span>';
    if (s === 'Cập nhật') return '<span class="chip upd">Cập nhật từ số trước</span>';
    return '';
  }

  /* ---------- shell ---------- */
  function shell(report) {
    var here = location.pathname.split('/').pop() || 'index.html';
    if (here === 'cau-chuyen.html') here = 'index.html';
    var q = report ? '?r=' + encodeURIComponent(report.id) : '';
    var nav = PAGES.map(function (p) {
      var cur = p[0] === here ? ' aria-current="page"' : '';
      var keep = p[0] === 'bao-cao.html' || p[0] === 'co-so-khoa-hoc.html' ? '' : q;
      return '<a href="' + p[0] + keep + '"' + cur + '>' + p[1] + '</a>';
    }).join('');
    var meta = report ? 'Số ' + report.number + ' · ' + esc(report.period_label) : '';
    // D34: on phones the same five destinations sit in a bottom tab bar (thumb zone)
    var tabs = PAGES.map(function (p, k) {
      var cur = p[0] === here ? ' aria-current="page"' : '';
      var keep = p[0] === 'bao-cao.html' ? '' : q;
      return '<a href="' + p[0] + keep + '"' + cur + '><svg viewBox="0 0 24 24" aria-hidden="true">' + ICONS[k] + '</svg>' + SHORT[k] + '</a>';
    }).join('');
    if (!$('.tabbar')) {
      var tb = document.createElement('nav');
      tb.className = 'tabbar'; tb.setAttribute('aria-label', 'Chính (di động)');
      document.body.appendChild(tb);
    }
    $('.tabbar').innerHTML = tabs;
    $('#top').innerHTML =
      '<a class="skip" href="#main">Bỏ qua tới nội dung</a>' +
      '<div class="top-in">' +
      '<a class="brand" href="index.html' + q + '"><span class="logo" aria-hidden="true">MI</span><span><b>Market Intelligence</b><span class="sub">Phân tích từ nguồn công khai</span></span></a>' +
      '<nav class="nav" aria-label="Chính">' + nav + '</nav>' +
      '<div class="top-meta">' + (meta ? '<span class="issue num">' + meta + '</span>' : '') + '</div>' +
      '</div>';
    // D49: reviewer tools (design codes) live in the footer, so the header carries only the reader's way around
    if (!$('.site-foot')) {
      var ft = document.createElement('footer');
      ft.className = 'site-foot no-print';
      document.body.insertBefore(ft, $('.tabbar'));
    }
    $('.site-foot').innerHTML = '<div class="foot-in">' +
      '<span class="brand-sm"><span class="logo sm" aria-hidden="true">MI</span>Market Intelligence · chỉ dùng nguồn công khai</span>' +
      '<nav class="foot-links" aria-label="Phụ"><a href="bao-cao.html">Kho báo cáo</a><a href="chay-pipeline.html">Chạy pipeline</a><a href="co-so-khoa-hoc.html">Cơ sở khoa học</a>' +
      '<button type="button" class="linklike" id="tagtoggle" aria-pressed="false">Hiện mã thiết kế</button></nav></div>';
    var btn = $('#tagtoggle');
    function apply(on) {
      document.body.classList.toggle('tags-off', !on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.textContent = on ? 'Ẩn mã thiết kế' : 'Hiện mã thiết kế';
    }
    // D33: design codes are for reviewers, not readers, so they start hidden
    apply(store.get('mi.tags') === '1');
    btn.addEventListener('click', function () {
      var on = document.body.classList.contains('tags-off');
      store.set('mi.tags', on ? '1' : '0');
      apply(on);
    });
  }

  // localStorage can throw (private mode, disabled storage): never let that break a page
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } }
  };
  var SHORT = ['Báo cáo', 'So sánh', 'Tin tức', 'Kho', 'Ôn nhanh'];
  var ICONS = [
    '<path d="M6 3h9l4 4v14H6z"/><path d="M9 11h7M9 15h7M9 7h4"/>',
    '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    '<path d="M4 7h16v13H4z"/><path d="M9 11h6M2 3h20v4H2z"/>',
    '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>'
  ];

  function loadIndex() {
    return fetch('reports/index.json', { cache: 'no-cache' }).then(function (r) { return r.json(); });
  }
  function loadReport() {
    return loadIndex().then(function (idx) {
      var id = param('r');
      var entry = idx.reports.filter(function (x) { return x.id === id; })[0] ||
        idx.reports.filter(function (x) { return x.kind === 'week'; })[0] || idx.reports[0];
      return fetch('reports/' + entry.id + '/report.json', { cache: 'no-cache' }).then(function (r) { return r.json(); }).then(function (R) {
        SRC = {}; (R.sources || []).forEach(function (x) { SRC[x.n] = x; });
        if (!R.pdf && entry.files) entry.files.forEach(function (f) { if (/\.pdf$/i.test(f.href)) R.pdf = f.href; });
        return R;
      });
    });
  }
  // D38: plain-language error with a way out (Nielsen heuristic #9); technical detail kept for support
  function fail(err) {
    $('#main').innerHTML = '<div class="card err"><b style="font-size:18px">Chưa mở được báo cáo này</b>' +
      '<span style="color:var(--ink-2)">Có thể mạng đang chậm, hoặc báo cáo đã được đổi tên. Thử tải lại; nếu vẫn lỗi, mở Kho báo cáo để chọn số khác.</span>' +
      '<div class="pills"><button type="button" class="btn primary" onclick="location.reload()">Tải lại</button><a class="btn" href="bao-cao.html">Mở Kho báo cáo</a></div>' +
      '<span class="small muted">Mã lỗi cho bộ phận hỗ trợ: ' + esc(err && err.message || 'không rõ') + '</span></div>';
  }
  function readKey(R, i) { return 'mi.read.' + R.id + '.' + i; }

  /* ---------- home: weekly report ---------- */
  function home(R) {
    var q = '?r=' + encodeURIComponent(R.id);
    var summary = R.summary.map(function (s, i) {
      return '<li><span class="n num">' + (i + 1) + '</span><span><b>' + refs(s.claim) + '</b> ' + refs(s.rest) + '</span><span class="owner">' + esc(s.owner) + '</span></li>';
    }).join('');
    var decisions = (R.decisions || []).map(function (d) {
      return '<div class="card"><span class="small muted" style="font-weight:600">' + esc(d.owner) + ' · ' + esc(d.due) + '</span>' +
        '<span class="q">' + esc(d.question) + '</span><span class="small" style="color:var(--ink-3)">Khuyến nghị: ' + esc(d.advice) + '</span></div>';
    }).join('');
    var nRead = 0;
    var stories = R.stories.map(function (s, i) {
      var sw = s.sowhat[0];
      var read = store.get(readKey(R, i)) === '1';
      if (read) nRead++;
      return '<article class="card story' + (read ? ' read' : '') + '">' +
        '<div class="meta"><span class="chip">' + esc(s.company) + '</span>' + status(s.status) + conf(s.confidence) +
        (read ? '<span class="readmark" style="margin-left:auto">✓ Đã đọc</span>' : '') + '</div>' +
        '<div style="display:flex;gap:8px 20px;align-items:flex-start;flex-wrap:wrap"><h3 style="flex:1 1 420px"><a href="cau-chuyen.html' + q + '&s=' + i + '">' + esc(noRefs(s.title)) + '</a></h3>' +
        '<div class="statbox" style="flex:0 0 auto;text-align:right;max-width:200px"><div class="stat num">' + esc(s.stat) + '</div><div class="small muted" style="line-height:1.35">' + esc(s.stat_label) + '</div></div></div>' +
        (sw ? '<p style="color:var(--ink-2)"><b style="color:var(--ink)">Với Home Credit:</b> ' + (sw.inference ? '<span class="inf">Đánh giá</span>' : '') + refs(sw.text) + '</p>'
          : '<p class="small muted">Bản dựng từ dữ liệu: chưa có nhận định cho Home Credit.</p>') +
        '<div class="foot"><span>' + ((s.todo || []).length ? 'Đề xuất: <b style="color:var(--ink-2)">' + esc(s.todo.map(function (t) { return t.owner; }).filter(function (v, k, a) { return a.indexOf(v) === k; }).join(' · ')) + '</b>' : '') + '</span>' +
        '<span class="num">' + (s.sources.match(/\[\d+\]/g) || []).length + ' nguồn</span>' +
        '<a class="go" href="cau-chuyen.html' + q + '&s=' + i + '">Đọc đầy đủ →</a></div></article>';
    }).join('');
    var theses = (R.theses || []).map(function (t) {
      var cls = t.trend.indexOf('▼') === 0 ? 'down' : 'up';
      return '<div><div class="h"><b>' + esc(t.company) + '</b><span class="' + cls + '">' + esc(t.trend) + '</span></div><span style="color:var(--ink-2)">' + esc(t.text) + '</span>' + (t.check ? '<span class="small muted">So với số trước: ' + esc(t.check) + '</span>' : '') + '</div>';
    }).join('');
    var cal = (R.calendar || []).map(function (c) { return '<b class="num">' + esc(c[0]) + '</b><span>' + refs(c[1]) + '</span>'; }).join('');
    var O = R.overview;
    var kpis = O && (O.kpis || []).length ? '<section class="stack" aria-labelledby="ov"><div style="display:flex;flex-wrap:wrap;gap:8px 20px;align-items:baseline;justify-content:space-between"><h2 id="ov">Toàn cảnh ngành</h2><a href="ban-day-du.html' + q + '#b" style="font-weight:600">Xu hướng, bản đồ cạnh tranh, hồ sơ đối thủ →</a></div>' +
      '<p style="color:var(--ink-2);max-width:900px">' + refs(O.headline) + '</p><div class="kpis">' + O.kpis.map(function (k) {
        return '<div class="kpi"><b class="num">' + esc(k.v) + '</b><span>' + esc(k.l) + ' ' + refs(k.src) + '</span></div>'; }).join('') + '</div></section>' : '';

    var total = R.stories.length;
    var readbar = '<div class="readbar" aria-live="polite"><span class="track" aria-hidden="true"><i style="width:' + Math.round(nRead / total * 100) + '%"></i></span><span class="num">' +
      (nRead === total ? '✓ Đã đọc hết ' + total + ' câu chuyện' : 'Đã đọc ' + nRead + '/' + total) + '</span>' + tag(37) + '</div>';
    $('#main').classList.add('enter');
    $('#main').innerHTML =
      '<section class="card bluf" aria-labelledby="bluf">' +
      '<div><span class="eyebrow">Đọc trong 60 giây · Số ' + R.number + ' · <span class="nw">' + esc(R.period_label) + '</span></span>' + tags(1, 2) + '</div>' +
      '<h1 id="bluf">' + refs(R.headline) + tag(3) + '</h1><ol>' + summary + '</ol>' + actions(R) + '</section>' +
      ((R.decisions || []).length ? '<section class="decide stack" aria-labelledby="decide"><h2 id="decide">Cần quyết định' + tag(5) + '</h2><div class="grid2">' + decisions + '</div></section>' : '') + kpis +
      '<div class="row"><section class="col-main" aria-labelledby="stories"><div style="display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center;justify-content:space-between"><h2 id="stories">Các câu chuyện, quan trọng nhất trước' + tags(15, 4, 6, 14) + '</h2>' + readbar + '</div>' + stories + '</section>' +
      '<aside class="col-side">' +
      (theses ? '<section class="card stack" aria-labelledby="th"><h2 id="th" style="font-size:17px">Luận điểm về từng đối thủ' + tag(11) + '</h2><div class="thesis">' + theses + '</div></section>' : '') +
      (cal ? '<section class="card stack" aria-labelledby="cal"><h2 id="cal" style="font-size:17px">Sắp tới' + tag(12) + '</h2><div class="cal">' + cal + '</div></section>' : '') +
      '<section class="dashed stack small" aria-labelledby="sk"><h2 id="sk" style="font-size:15px">Số này đã bỏ qua' + tag(13) + '</h2><span class="num">' + esc(R.source_log) + '</span><a href="tin-tuc.html' + q + '" style="font-weight:600">Xem tin đã lọc</a></section>' +
      '<section class="card stack small no-print" aria-labelledby="dl"><h2 id="dl" style="font-size:17px">Báo cáo này</h2>' + actions(R) + '<a href="bao-cao.html#lich-su" style="font-weight:600">Xem các số trước và lịch sử của bạn →</a></section>' +
      '</aside></div>' +
      '<p class="foot-note">Chỉ dùng nguồn công khai. Mọi con số có nguồn [n]; ý không có trong nguồn là đánh giá của người viết, gắn nhãn Đánh giá. ' + esc(R.disclaimer) + tags(7, 29) + '</p>';
    document.title = 'Báo cáo tuần · Số ' + R.number + ' · Market Intelligence';
  }

  /* ---------- one story ---------- */
  function story(R) {
    var i = Math.max(0, Math.min(R.stories.length - 1, parseInt(param('s') || '0', 10) || 0));
    var s = R.stories[i], q = '?r=' + encodeURIComponent(R.id);
    var li = function (w) { return '<li>' + refs(w) + '</li>'; };
    var ul = '<ul style="margin:0;padding-left:20px;font-size:17px;line-height:1.6;display:flex;flex-direction:column;gap:8px">';
    var ctx = (s.context || []).map(li).join('');
    var what = ctx
      ? '<h3 class="sub">Trước đó</h3>' + ul + ctx + '</ul><h3 class="sub">Mới trong kỳ</h3>' + ul + s.what.map(li).join('') + '</ul>'
      : ul + s.what.map(li).join('') + '</ul>';
    var sowhat = s.sowhat.map(function (w) { return '<p style="font-size:17px">' + (w.inference ? '<span class="inf">Đánh giá</span>' : '') + refs(w.text) + '</p>'; }).join('');
    var todo = s.todo.map(function (t) { return '<tr><th scope="row">' + esc(t.owner) + '</th><td>' + esc(t.task) + '</td><td class="num">' + esc(t.due) + '</td></tr>'; }).join('');
    var change = (s.change || []).map(function (c) { return '<li>' + esc(c) + '</li>'; }).join('');
    var calc = '';
    if (s.calc) {
      var pct = s.progress != null ? '<div role="img" aria-label="Đạt ' + s.progress + '% kế hoạch, mốc đúng tiến độ ' + s.target + '%" class="stack" style="gap:6px">' +
        '<div class="bar"><i style="width:' + s.progress + '%"></i><b style="left:' + s.target + '%"></b></div>' +
        '<div class="legend num"><span><i class="k"></i>Đã đạt <b style="color:var(--red-ink)">' + s.progress + '%</b></span><span><i class="k line"></i>Đúng tiến độ: ' + s.target + '%</span></div></div>' : '';
      calc = '<section class="card strong stack col-side" aria-labelledby="calc"><h2 id="calc" class="label" style="color:var(--ink-2)">Phép tính · tự kiểm được' + tags(16, 17) + '</h2>' +
        '<div class="calc num">' + esc(s.calc) + '</div>' + pct + '</section>';
    } else if (s.stat) {
      calc = '<section class="card stack col-side" aria-labelledby="calc"><h2 id="calc" class="label">Con số chính</h2><div class="stat num" style="font-size:40px">' + esc(s.stat) + '</div><span class="small muted">' + esc(s.stat_label) + '</span></section>';
    }
    var prev = i > 0 ? '<a class="btn" href="cau-chuyen.html' + q + '&s=' + (i - 1) + '">← Câu trước</a>' : '<span></span>';
    var next = i < R.stories.length - 1 ? '<a class="btn primary" href="cau-chuyen.html' + q + '&s=' + (i + 1) + '">Câu sau →</a>' : '<a class="btn primary" href="on-nhanh.html' + q + '">Ôn nhanh 2 phút →</a>';
    store.set(readKey(R, i), '1');
    $('#main').classList.add('enter');

    $('#main').innerHTML =
      '<div class="no-print" style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><a href="index.html' + q + '" style="font-weight:600;text-decoration:none;min-height:44px;display:flex;align-items:center">← Báo cáo tuần · Số ' + R.number + '</a><span class="small muted num">Câu chuyện ' + (i + 1) + ' / ' + R.stories.length + '</span></div>' +
      '<div class="stack" style="max-width:980px"><div class="pills" style="gap:10px"><span class="chip">' + esc(s.company) + '</span>' + status(s.status) + conf(s.confidence) + (s.confidence_note ? '<span class="small muted">· ' + esc(s.confidence_note) + '</span>' : '') + tag(6) + '</div>' +
      '<h1 class="story-h1">' + esc(noRefs(s.title)) + tag(3) + '</h1>' +
      (s.bottom_line ? '<p class="lead"><b>' + esc(s.bottom_line) + '</b>' + tag(1) + '</p>' : '') + '</div>' +
      '<div class="row"><section class="card stack col-main" aria-labelledby="what"><h2 id="what" class="label">1 · Diễn biến' + tags(4, 28, 60) + '</h2>' + what + '</section>' + calc + '</div>' +
      (sowhat ? '<section class="card stack" style="max-width:980px" aria-labelledby="sw"><h2 id="sw" class="label">2 · Tác động đến Home Credit' + tag(7) + '</h2>' + sowhat + '</section>' : '') +
      '<section class="stack" style="max-width:980px" aria-labelledby="td"><h2 id="td" class="label">3 · Đề xuất' + tag(5) + '</h2><div class="tw"><table class="t"><thead><tr><th scope="col" style="width:22%">Khối</th><th scope="col" style="width:56%">Việc</th><th scope="col" style="width:22%">Hạn</th></tr></thead><tbody>' + todo + '</tbody></table></div></section>' +
      (change ? '<section class="dashed stack" style="max-width:980px" aria-labelledby="ch"><h2 id="ch" style="font-size:16px">Khi nào cần xem lại nhận định này' + tag(8) + '</h2><ul style="margin:0;padding-left:20px;display:flex;flex-direction:column;gap:6px">' + change + '</ul></section>' : '') +
      '<section class="stack small" style="max-width:980px" aria-labelledby="sr"><h2 id="sr" style="font-size:16px">Nguồn' + tags(19, 22) + '</h2><p class="num" style="color:var(--ink-2)">' + refs(s.sources) + '</p><span class="small muted">Bấm số để mở bài gốc ở tab mới.</span></section>' +
      '<section class="card no-print" style="max-width:980px;display:flex;flex-wrap:wrap;align-items:center;gap:12px" aria-labelledby="fb"><h2 id="fb" style="font-size:16px;flex:1 1 280px">Câu chuyện này có giúp bạn ra quyết định không?' + tag(31) + '</h2>' +
      '<button type="button" class="btn" data-vote="yes" aria-pressed="false">Có, dùng được</button><button type="button" class="btn" data-vote="no" aria-pressed="false">Không, vì…</button>' +
      '<span id="fbmsg" class="small" style="flex-basis:100%;color:var(--ink-2)" aria-live="polite"></span></section>' +
      '<div class="no-print" style="display:flex;justify-content:space-between;align-items:center;gap:12px;max-width:980px">' + prev + '<span class="kbd" aria-hidden="true">Phím <kbd>←</kbd> <kbd>→</kbd> để chuyển câu</span>' + next + '</div>';
    var key = 'mi.vote.' + R.id + '.' + i;
    function mark(v) {
      document.querySelectorAll('[data-vote]').forEach(function (b) { b.setAttribute('aria-pressed', b.dataset.vote === v ? 'true' : 'false'); });
      if (v) $('#fbmsg').textContent = 'Đã ghi nhận. Phản hồi này dùng để xếp ưu tiên chủ đề ở các số sau.';
    }
    mark(store.get(key));
    document.querySelectorAll('[data-vote]').forEach(function (b) {
      b.addEventListener('click', function () { store.set(key, b.dataset.vote); mark(b.dataset.vote); });
    });
    // D40: keyboard shortcuts for frequent readers (Shneiderman's "shortcuts" rule)
    document.addEventListener('keydown', function (e) {
      if (e.altKey || e.ctrlKey || e.metaKey || /input|textarea|select/i.test(e.target.tagName)) return;
      var to = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : -1;
      if (to >= 0 && to < R.stories.length) location.href = 'cau-chuyen.html' + q + '&s=' + to;
    });
    document.title = s.company + ' · ' + s.title.slice(0, 60) + '… · Market Intelligence';
  }

  /* ---------- scorecard ---------- */
  // Home Credit is the benchmark column: by index when the report says so, by name in older reports
  function isHC(S, k) { return S.hc != null ? k === S.hc : S.companies[k] === 'Home Credit'; }
  function score(R) {
    var S = R.scorecard;
    function plot(title, note, values, labels, max, missing) {
      var rows = S.companies.map(function (c, k) {
        var hc = isHC(S, k), gap = missing && missing[k];
        return '<div class="dp-row"><span style="font-weight:' + (hc ? 700 : 500) + ';font-size:14px">' + esc(c) + '</span>' +
          '<div class="dp-track">' + (gap ? '' : '<span class="dp-dot' + (hc ? ' hc' : '') + '" style="left:' + Math.min(100, Math.max(0, values[k] / max * 100)).toFixed(1) + '%"></span>') + '</div>' +
          '<span class="v small num">' + (gap ? '<span class="na">không có trong nguồn</span>' : '<b>' + esc(labels[k][0]) + '</b> <span class="muted" style="font-size:12px">' + esc(labels[k][1]) + '</span>') + '</span></div>';
      }).join('');
      return '<div class="dp"><div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap"><b>' + esc(title) + '</b><span class="small muted">' + esc(note) + '</span></div>' + rows + '</div>';
    }
    var vn = function (x) { return String(x).replace('.', ','); };
    var charts;
    if (S.charts) {
      charts = S.charts.map(function (c) {
        return plot(c.title, c.note + ' Thang 0–' + Number(c.max).toLocaleString('vi-VN') + '.', c.values, c.labels, c.max || 1, c.missing);
      }).join('');
    } else {
      charts = plot('Tỷ lệ nợ xấu (thấp hơn là tốt hơn)', 'Thang 0–16%. Kỳ khác nhau giữa các công ty.', S.npl,
        S.npl.map(function (v, k) { return [vn(v) + '%', S.npl_period[k]]; }), 16) +
        plot('Tăng dư nợ H1/2026', 'Thang 0–20%. Cùng kỳ, cùng nguồn [2].', S.loan_growth_h1,
          S.loan_growth_h1.map(function (v) { return ['+' + vn(v) + '%', 'H1/2026']; }), 20) +
        plot('Lợi nhuận trước thuế H1/2026', 'Thang 0–1.800 tỷ đồng.', S.pbt_h1,
          S.pbt_h1.map(function (v) { return [v.toLocaleString('vi-VN') + ' tỷ', 'H1/2026']; }), 1800);
    }
    var nCharts = S.charts ? S.charts.length : 3;
    var head = '<tr><th scope="col" style="width:20%">Chỉ tiêu</th>' + S.companies.map(function (c) {
      var k = S.companies.indexOf(c);
      return '<th scope="col" style="width:20%"' + (isHC(S, k) ? ' class="hc"' : '') + '>' + esc(c) + (isHC(S, k) ? ' (mốc)' : '') + '</th>';
    }).join('') + '</tr>';
    var body = S.rows.map(function (r) {
      return '<tr><th scope="row">' + esc(r[0]) + '</th>' + r.slice(1).map(function (v, k) {
        var hc = isHC(S, k) ? ' class="hc"' : '';
        var na = /không có trong nguồn|chưa công bố/.test(v);
        return '<td' + hc + '>' + (na ? '<span class="na">' + esc(v) + '</span>' : refs(v)) + '</td>';
      }).join('') + '</tr>';
    }).join('');
    $('#main').innerHTML =
      '<div class="stack" style="max-width:920px"><span class="eyebrow">Số ' + R.number + ' · <span class="nw">' + esc(R.period_label) + '</span></span>' +
      '<h1>' + esc(S.headline) + tag(3) + '</h1><p class="lead">Mỗi ô ghi kỳ và nguồn. Số của riêng công ty tài chính, không phải số hợp nhất của ngân hàng mẹ. Kỳ khác nhau được ghi rõ, không ghép như cùng kỳ.' + tag(19) + '</p></div>' +
      '<section class="card stack" style="gap:26px" aria-labelledby="dots"><div style="display:flex;flex-wrap:wrap;gap:12px;align-items:baseline"><h2 id="dots">' + (nCharts === 3 ? 'Ba' : nCharts) + ' chỉ số trên cùng một thang' + tags(18, 20, 30) + '</h2><span class="small muted">Chấm đỏ = Home Credit (mốc). Chấm rỗng = đối thủ.</span></div>' + charts + '</section>' +
      '<section class="stack" aria-labelledby="full"><h2 id="full">Bảng đầy đủ</h2><div class="tw"><table class="t" style="min-width:900px"><thead>' + head + '</thead><tbody>' + body + '</tbody></table></div>' +
      '<p class="small muted">"Không có trong nguồn" được để trống có chủ đích: một ô trống trung thực tốt hơn một ô đoán.</p></section>';
    document.title = 'Bảng so sánh · Số ' + R.number + ' · Market Intelligence';
  }

  /* ---------- news ---------- */
  function fold(text) {
    return String(text || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  }
  function news(R) {
    var N = R.news, q = '?r=' + encodeURIComponent(R.id);
    var side = { reg: 1, ind: 1, oth: 1 };
    // Reports written before 21/12/2026 carry only one group per event: rebuild companies and topics from it.
    var core = N.companies || N.groups.filter(function (g) { return !side[g[0]]; });
    var coreIds = core.map(function (c) { return c[0]; });
    var events = N.events.map(function (e) {
      var cos = e.cos || (side[e.group] ? (e.group === 'oth' ? ['?'] : []) : [e.group]);
      return { e: e, cos: cos, topic: String(e.topic_id || e.topic), text: fold([e.title, e.publishers, e.topic, e.tag].join(' ')) };
    });
    var topics = N.topics || [];
    if (!topics.length) {
      var seen = {};
      events.forEach(function (x) { if (!seen[x.topic]) { seen[x.topic] = 1; topics.push([x.topic, x.e.topic]); } });
    }
    var companies = [['all', 'Tất cả']].concat(core, [['other', 'Công ty khác'], ['none', 'Toàn ngành']]);
    var state = { co: param('co') || 'all', topic: param('topic') || 'all', words: '' };
    function coOk(x, co) {
      if (co === 'all') return true;
      if (co === 'none') return !x.cos.length;
      if (co === 'other') return x.cos.some(function (id) { return coreIds.indexOf(id) < 0; });
      return x.cos.indexOf(co) >= 0;
    }
    function topicOk(x, topic) { return topic === 'all' || x.topic === topic; }
    function wordsOk(x) {
      return fold(state.words).split(/\s+/).filter(Boolean).every(function (w) { return x.text.indexOf(w) >= 0; });
    }
    function chips(rows, key, count) {
      return rows.map(function (g) {
        var n = count(g[0]);
        if (!n && g[0] !== 'all' && state[key] !== g[0]) return '';
        return '<button type="button" class="pill" data-' + key + '="' + esc(g[0]) + '" aria-pressed="' + (state[key] === g[0]) + '">' + esc(g[1]) + ' <span class="num" style="opacity:.75">' + n + '</span></button>';
      }).join('');
    }
    function names(x) {
      var label = x.cos.filter(function (id) { return coreIds.indexOf(id) >= 0; }).map(function (id) {
        return core.filter(function (c) { return c[0] === id; })[0][1];
      });
      if (!label.length) label = [x.e.tag];
      return label.map(function (t) { return '<span class="chip">' + esc(t) + '</span>'; }).join('');
    }
    // Every row opens the same way: the original article, then the analysis or why there is none.
    function detail(e, analysed) {
      var src = e.count != null ? (R.sources || []).filter(function (s) { return s.n === e.n; })[0] : null;
      var original = !src ? '' : src.url
        ? '<a href="' + esc(src.url) + '" target="_blank" rel="noopener noreferrer">Đọc bài gốc' + (src.publisher ? ' trên ' + esc(src.publisher) : '') + ' ↗</a>'
        : '<span class="muted">Nguồn này không được đưa đường dẫn lên trang (nguồn trả phí hoặc nội bộ).</span>';
      var more = (e.count || 1) > 1 ? '<span>Cùng sự kiện, ' + (e.count - 1) + ' bài đăng lại ở: ' + esc(e.publishers) + '.</span>' : '';
      var why = analysed
        ? '<a href="cau-chuyen.html' + q + '&s=' + e.story + '" style="font-weight:600">Đọc phân tích trong báo cáo →</a>'
        : '<span>Báo cáo kỳ này không phân tích tin này' + (src && src.read === 'Có' ? ': hệ thống đã đọc nội dung, nhưng tin không được chọn vào câu chuyện nào của số này.' : ': hệ thống mới lưu tiêu đề, chưa đọc nội dung bài.') + '</span>';
      return '<details class="evmore"><summary>Chi tiết</summary><div class="stack small" style="gap:6px;padding-top:6px">' + original + more + why + '</div></details>';
    }
    function draw() {
      var list = events.filter(function (x) { return coOk(x, state.co) && topicOk(x, state.topic) && wordsOk(x); });
      $('#f-co').innerHTML = '<span class="flabel">Công ty</span>' + chips(companies, 'co', function (id) {
        return events.filter(function (x) { return coOk(x, id) && topicOk(x, state.topic) && wordsOk(x); }).length;
      });
      $('#f-topic').innerHTML = '<span class="flabel">Chủ đề</span>' + chips([['all', 'Tất cả']].concat(topics), 'topic', function (id) {
        return events.filter(function (x) { return coOk(x, state.co) && topicOk(x, id) && wordsOk(x); }).length;
      }) + tags(10, 32, 59);
      var filtered = state.co !== 'all' || state.topic !== 'all' || state.words;
      $('#count').innerHTML = filtered ? '<b class="num">' + list.length + '</b>/' + events.length + ' tin khớp bộ lọc · <button type="button" class="linkbtn" id="clear">Bỏ lọc</button>' : '';
      $('#events').innerHTML = list.length ? list.map(function (x) {
        var e = x.e, count = e.count != null ? e.count : e.n;
        var analysed = e.story != null;
        return '<article class="card ev"><div class="num" style="display:flex;flex-direction:column"><b style="font-size:16px">' + esc(e.date) + '</b><span class="muted" style="font-size:12px">' + esc(e.ago) + '</span></div>' +
          '<div class="stack" style="gap:6px;min-width:0"><div class="pills" style="gap:8px">' + names(x) + '<span class="small muted">' + esc(e.topic) + '</span>' +
          (analysed ? '<span class="chip done">Có phân tích</span>' : '') + '</div><h3>' + esc(e.title) + '</h3><span class="small" style="color:var(--ink-3)">' + esc(e.publishers) + '</span>' +
          detail(e, analysed) + '</div>' +
          '<div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px"><span class="small num" style="font-weight:600;white-space:nowrap">' + count + ' bài</span></div></article>';
      }).join('') : '<div class="card empty">Không có tin nào khớp. Thử bỏ bớt bộ lọc.</div>';
      document.querySelectorAll('[data-co]').forEach(function (b) { b.addEventListener('click', function () { state.co = b.dataset.co; draw(); }); });
      document.querySelectorAll('[data-topic]').forEach(function (b) { b.addEventListener('click', function () { state.topic = b.dataset.topic; draw(); }); });
      var clear = $('#clear');
      if (clear) clear.addEventListener('click', function () { state.co = 'all'; state.topic = 'all'; state.words = ''; $('#news-q').value = ''; draw(); });
    }
    $('#main').innerHTML =
      '<div class="stack" style="max-width:900px"><span class="eyebrow">Tin báo chí · Số ' + R.number + ' · <span class="nw">' + esc(R.period_label) + '</span></span><h1>' + esc(N.headline) + '</h1>' +
      '<p class="lead">Đây là nguyên liệu, không phải phân tích: tin báo chí trong kỳ, các bài cùng một sự kiện gom thành một dòng, tiêu đề giữ của nơi đăng. Phần phân tích nằm ở trang Báo cáo: dòng có nhãn "Có phân tích" là tin đã được dùng, bấm "Chi tiết" để mở bài gốc hoặc phân tích.' + tags(21, 22) + '</p></div>' +
      '<div class="dashed small" style="display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center"><b>Đã lọc khỏi trang</b>' + N.filtered.map(function (f) { return '<span class="num">' + esc(f) + '</span>'; }).join('') + tag(13) + '</div>' +
      '<div class="stack" style="gap:10px"><input type="search" id="news-q" class="search" placeholder="Tìm theo từ khoá: nợ xấu, Mcredit, IPO… (không cần gõ dấu)" aria-label="Tìm tin theo từ khoá" autocomplete="off">' +
      '<div class="pills filters" id="f-co" role="group" aria-label="Lọc theo công ty"></div><div class="pills filters" id="f-topic" role="group" aria-label="Lọc theo chủ đề"></div>' +
      '<div class="small muted" id="count" aria-live="polite"></div></div><div class="stack" id="events"></div>';
    $('#news-q').addEventListener('input', function () { state.words = this.value; draw(); });
    draw();
    document.title = 'Tin tức · Số ' + R.number + ' · Market Intelligence';
  }

  /* ---------- reports archive ---------- */
  function archive() {
    loadIndex().then(function (idx) {
      var kinds = [['day', 'Ngày'], ['week', 'Tuần'], ['month', 'Tháng'], ['year', 'Năm'], ['base', 'Báo cáo nền']];
      var state = param('k') || (idx.reports.some(function (r) { return r.kind === 'week'; }) ? 'week' : (idx.reports[0] || {}).kind || 'week');
      function draw() {
        $('#kinds').innerHTML = kinds.map(function (k) {
          var n = idx.reports.filter(function (r) { return r.kind === k[0]; }).length;
          return '<button type="button" class="pill" data-k="' + k[0] + '" aria-pressed="' + (state === k[0]) + '">' + k[1] + ' <span class="num" style="opacity:.75">' + n + '</span></button>';
        }).join('');
        var list = idx.reports.filter(function (r) { return r.kind === state; });
        var note = idx.schedule[state];
        $('#list').innerHTML = list.length ? list.map(function (r) {
          var files = (r.files || []).map(function (f) {
            return '<a class="btn" href="' + esc(f.href) + '" download>' + esc(f.label) + '</a>';
          }).join('');
          var rq = '?r=' + encodeURIComponent(r.id);
          return '<article class="card rep"><div class="stack" style="gap:6px"><div class="pills" style="gap:8px"><span class="chip">' + esc(r.kind_label) + '</span><span class="small muted num">Phát hành ' + esc(r.published) + '</span></div>' +
            '<h3 style="font-size:19px">' + esc(r.title) + '</h3><span class="small" style="color:var(--ink-3)">' + esc(r.summary) + '</span></div>' +
            '<div class="pills"><a class="btn primary" href="index.html' + rq + '">Xem</a><a class="btn" href="ban-day-du.html' + rq + '">Bản đầy đủ</a>' + files + '<a class="btn" href="on-nhanh.html' + rq + '">Ôn nhanh</a></div></article>';
        }).join('') : '<div class="card empty stack" style="align-items:center"><b style="color:var(--ink-2)">Chưa có báo cáo ' + esc(kinds.filter(function (k) { return k[0] === state; })[0][1].toLowerCase()) + '</b><span>' + esc(note) + '</span></div>';
        document.querySelectorAll('[data-k]').forEach(function (b) {
          b.addEventListener('click', function () { state = b.dataset.k; history.replaceState(null, '', '?k=' + state); draw(); });
        });
      }
      $('#main').innerHTML =
        '<div class="stack" style="max-width:900px"><span class="eyebrow">Kho báo cáo</span><h1>Tải báo cáo theo ngày, tuần, tháng, năm</h1>' +
        '<p class="lead">Mọi số đã phát hành được giữ ở đây, không bị ghi đè. Mỗi số có bản web, bản đầy đủ, file PDF và phần ôn nhanh riêng; link của một số luôn mở lại đúng số đó.' + tag(10) + '</p></div>' +
        '<div class="pills" id="kinds" role="group" aria-label="Chọn kỳ báo cáo"></div><div class="stack" id="list"></div>' +
        historyBlock(idx) +
        '<div class="dashed small stack"><b>Lịch phát hành</b>' + kinds.filter(function (k) { return idx.schedule[k[0]]; }).map(function (k) { return '<span><b>' + k[1] + ':</b> ' + esc(idx.schedule[k[0]]) + '</span>'; }).join('') + '</div>';
      draw();
      $('#clearhist').onclick = function () {
        if (!confirm('Xoá toàn bộ lịch sử đọc và ôn trên trình duyệt này?')) return;
        try { Object.keys(localStorage).filter(function (k) { return /^mi\.(read|hist|cards|vote)\./.test(k); }).forEach(function (k) { localStorage.removeItem(k); }); } catch (e) { /* ignore */ }
        archive();
      };
      if (location.hash === '#lich-su') { var h = $('#lich-su'); if (h) h.scrollIntoView(); }
    }).catch(fail);
  }

  /* ---------- quiz (D23–D27, sensory layer D39–D43) ---------- */
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // D41: earcons synthesized with Web Audio (0 files). Only after a user gesture, never while the tab is hidden.
  var sound = {
    ctx: null,
    on: function () { return store.get('mi.sound') !== '0'; },
    tone: function (notes, type, dur, gain, lowpass) {
      if (!this.on() || document.hidden) return;
      try {
        var C = window.AudioContext || window.webkitAudioContext; if (!C) return;
        this.ctx = this.ctx || new C();
        var ctx = this.ctx, t0 = ctx.currentTime + 0.01, master = ctx.createGain();
        master.gain.value = 0.5; master.connect(ctx.destination);
        var out = master;
        if (lowpass) { var f = ctx.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = lowpass; f.connect(master); out = f; }
        notes.forEach(function (hz, k) {
          var o = ctx.createOscillator(), g = ctx.createGain(), t = t0 + k * dur * 0.55;
          o.type = type; o.frequency.value = hz;
          g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(gain, t + 0.005); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
          o.connect(g); g.connect(out); o.start(t); o.stop(t + dur + 0.02);
        });
      } catch (e) { /* audio is optional */ }
    },
    ok: function () { this.tone([659, 880], 'sine', 0.18, 0.25); },
    miss: function () { this.tone([220, 165], 'triangle', 0.16, 0.22, 1200); },
    end: function (ratio) {
      if (ratio >= 0.8) this.tone([523, 659, 784, 1047], 'sine', 0.28, 0.22);
      else if (ratio >= 0.5) this.tone([523, 659], 'sine', 0.3, 0.2);
      else this.tone([440], 'sine', 0.4, 0.16);
    }
  };
  // D42: vibration is an Android-only bonus; icon + colour + text carry the meaning on their own
  function buzz(p) { try { if (!reduceMotion && 'vibrate' in navigator) navigator.vibrate(p); } catch (e) { /* ignore */ } }

  function quiz(R) {
    var Q = R.quiz, i = 0, guess = null, sure = null, shown = false, log = [];
    function fmt(v, q) { return String(+(+v).toFixed(2)).replace('.', ',') + q.unit; }
    function pos(v, q) { return ((v - q.min) / (q.max - q.min) * 100).toFixed(1); }
    function progress(done) {
      var pct = Math.round(done / Q.length * 100), bar = $('#prog');
      // never moves backwards (Harrison et al. 2007)
      if (parseFloat(bar.style.width || '0') <= pct) bar.style.width = pct + '%';
      $('#progwrap').setAttribute('aria-valuenow', String(pct));
    }
    function soundBtn() {
      var b = $('#snd'), on = sound.on();
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.innerHTML = '<svg class="ic16" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9z"/>' + (on ? '<path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/>' : '<path d="m17 9 5 6M22 9l-5 6"/>') + '</svg>' + '<span>' + (on ? 'Âm thanh' : 'Đã tắt tiếng') + '</span>';
      b.setAttribute('aria-label', on ? 'Tắt âm thanh' : 'Bật âm thanh');
    }

    function results() {
      var right = log.filter(function (x) { return x.close; }).length, n = Q.length, ratio = right / n;
      var sureN = log.filter(function (x) { return x.sure === 'sure'; }), sureRight = sureN.filter(function (x) { return x.close; }).length;
      var guessN = log.filter(function (x) { return x.sure === 'guess'; }), guessRight = guessN.filter(function (x) { return x.close; }).length;
      // D44: specific feedback about judgement, not a generic "well done" (Deci, Koestner & Ryan 1999)
      var insight = sureN.length && sureRight < sureN.length
        ? 'Có ' + (sureN.length - sureRight) + ' câu bạn khá chắc mà vẫn lệch. Đó là những con số nên đọc lại: nhầm khi đang tự tin thì sửa xong nhớ lâu nhất.'
        : sureN.length && sureRight === sureN.length
          ? 'Mọi câu bạn khá chắc đều đúng: độ tự tin của bạn đang khớp với hiểu biết thật.'
          : ratio >= 0.5 ? 'Bạn nắm được phần lớn con số chính của số này.' : 'Các con số tuần này khó đoán. Đọc lại câu chuyện của những câu lệch, số sau chúng sẽ quay lại.';
      var R_ = 70, C = 2 * Math.PI * R_;
      var review = log.map(function (x) {
        var q = Q[x.k];
        return '<li><span class="ic ' + (x.close ? 'ok' : 'miss') + '" aria-hidden="true">' + (x.close ? '✓' : '✕') + '</span><span><span class="sr">' + (x.close ? 'Gần đúng: ' : 'Lệch: ') + '</span>' + esc(q.text) +
          ' <b class="num">' + fmt(q.answer, q) + '</b>' + (!x.close && q.story != null ? ' · <a href="cau-chuyen.html?r=' + encodeURIComponent(R.id) + '&s=' + q.story + '">đọc lại</a>' : '') + '</span></li>';
      }).join('');
      $('#game').innerHTML =
        '<div class="card stack" style="gap:16px;text-align:center"><h1 style="font-size:24px">Xong số ' + R.number + tag(44) + '</h1>' +
        '<div class="ring" role="img" aria-label="' + right + ' trên ' + n + ' câu gần đúng"><svg width="168" height="168" viewBox="0 0 168 168"><circle class="bg" cx="84" cy="84" r="' + R_ + '"/><circle class="fg" id="ringfg" cx="84" cy="84" r="' + R_ + '" stroke-dasharray="' + C.toFixed(1) + '" stroke-dashoffset="' + C.toFixed(1) + '"/></svg>' +
        '<div class="val"><b class="num" id="ringval">' + (reduceMotion ? right : 0) + '/' + n + '</b><span>câu gần đúng</span></div></div>' +
        '<p style="color:var(--ink-2);text-align:left">' + esc(insight) + '</p>' +
        (sureN.length || guessN.length ? '<div class="calib" style="text-align:left"><div><span>Khi “khá chắc”</span><b class="num">' + sureRight + '/' + sureN.length + ' đúng</b></div><div><span>Khi “chỉ đoán”</span><b class="num">' + guessRight + '/' + guessN.length + ' đúng</b></div></div>' : '') +
        '</div>' +
        '<section class="card stack" aria-labelledby="rv"><h2 id="rv" style="font-size:16px">Đáp án từng câu' + tag(26) + '</h2><ul class="review">' + review + '</ul>' +
        '<span class="small muted">Câu lệch nhiều sẽ quay lại ở số sau để ôn giãn cách.</span></section>' +
        '<div class="grid2" style="grid-template-columns:1fr 1fr"><button type="button" class="btn" id="again" style="min-height:52px">Chơi lại</button><a class="btn primary" style="min-height:52px" href="index.html?r=' + encodeURIComponent(R.id) + '">Về báo cáo tuần</a></div>';
      progress(n); $('#count').textContent = n + '/' + n;
      var past = hist.get(quizKey(R.id)) || [], prev = past[past.length - 1];
      past.push({ t: Date.now(), right: right, n: n }); hist.set(quizKey(R.id), past.slice(-30));
      var best = past.reduce(function (m, a) { return Math.max(m, a.right); }, 0);
      $('#game').insertAdjacentHTML('beforeend', '<div class="small muted" style="text-align:center">' + (prev ? 'Lần trước: ' + prev.right + '/' + prev.n + ' (' + fmtDate(prev.t) + ') · ' : 'Lần đầu chơi số này · ') +
        'Tốt nhất: ' + best + '/' + n + ' · <a href="bao-cao.html#lich-su">Xem lịch sử</a></div>');
      sound.end(ratio); buzz(ratio >= 0.8 ? [20, 60, 20, 60, 40] : 0);
      requestAnimationFrame(function () {
        requestAnimationFrame(function () { $('#ringfg').style.strokeDashoffset = (C * (1 - ratio)).toFixed(1); });
      });
      if (!reduceMotion) {
        var t0 = performance.now();
        (function step(t) {
          var p = Math.min(1, (t - t0) / 900), v = Math.round(right * (1 - Math.pow(1 - p, 3)));
          var el = $('#ringval'); if (!el) return;
          el.textContent = v + '/' + n; if (p < 1) requestAnimationFrame(step);
        })(t0);
      }
      $('#again').onclick = function () { i = 0; guess = null; sure = null; shown = false; log = []; $('#prog').style.width = '0'; draw(); };
    }

    function draw() {
      if (i >= Q.length) return results();
      var q = Q[i];
      var mid = Math.round((q.min + q.max) / 2 / q.step) * q.step;
      if (guess === null) guess = mid;
      $('#count').textContent = (i + 1) + '/' + Q.length;
      progress(i + (shown ? 1 : 0));
      var kind = '<div><span class="eyebrow" style="color:' + (q.review ? 'var(--blue)' : 'var(--red-ink)') + '">' + esc(q.kind) + '</span>' + tags(23, 26) + '</div><h1 style="font-size:23px;line-height:1.35">' + esc(q.text) + '</h1>';
      if (!shown) {
        $('#game').innerHTML = kind +
          '<div class="card stack" style="gap:8px"><label for="g" class="small" style="color:var(--ink-2)">Kéo để đoán' + tag(27) + '</label>' +
          '<output id="gv" for="g" class="num guess-out">' + fmt(guess, q) + '</output>' +
          '<input id="g" class="range" type="range" min="' + q.min + '" max="' + q.max + '" step="' + q.step + '" value="' + guess + '">' +
          '<div class="small muted num" style="display:flex;justify-content:space-between"><span>' + fmt(q.min, q) + '</span><span>' + fmt(q.max, q) + '</span></div></div>' +
          '<div class="stack" style="gap:8px"><span class="small" style="color:var(--ink-2)">Bạn chắc đến đâu? <span class="muted">(không bắt buộc)</span>' + tag(24) + '</span><div class="grid2" style="grid-template-columns:1fr 1fr"><button type="button" class="btn" data-s="sure" aria-pressed="' + (sure === 'sure') + '">Khá chắc</button><button type="button" class="btn" data-s="guess" aria-pressed="' + (sure === 'guess') + '">Chỉ đoán</button></div></div>' +
          '<button type="button" class="btn primary" id="reveal" style="min-height:52px">Xem đáp án</button>';
        $('#g').addEventListener('input', function (e) { guess = Number(e.target.value); $('#gv').textContent = fmt(guess, q); });
        document.querySelectorAll('[data-s]').forEach(function (b) {
          b.onclick = function () {
            sure = sure === b.dataset.s ? null : b.dataset.s; buzz(8);
            document.querySelectorAll('[data-s]').forEach(function (x) { x.setAttribute('aria-pressed', x.dataset.s === sure ? 'true' : 'false'); });
          };
        });
        $('#reveal').onclick = function () {
          var off = Math.abs(guess - q.answer), close = off <= (q.max - q.min) * 0.15;
          log.push({ k: i, close: close, sure: sure, off: off });
          shown = true; draw();
          if (close) { sound.ok(); buzz([12, 40, 18]); } else { sound.miss(); buzz([30, 40, 30]); }
        };
      } else {
        var x = log[log.length - 1], close = x.close, off = x.off;
        var verdict = close ? 'Gần đúng, lệch ' + fmt(off, q) + '.' : (x.sure === 'sure' ? 'Bạn khá chắc nhưng lệch ' + fmt(off, q) + '. Loại câu này sẽ nhớ lâu nhất.' : 'Lệch ' + fmt(off, q) + '.');
        var band = (q.max - q.min) * 0.15, lo = Math.max(q.min, q.answer - band), hi = Math.min(q.max, q.answer + band);
        $('#game').innerHTML = kind +
          '<div class="card stack">' +
          '<div class="verdict ' + (close ? 'ok' : 'miss shake') + '" role="status"><span class="ic" aria-hidden="true">' + (close ? '✓' : '✕') + '</span><span>' + esc(verdict) + '</span>' + tag(25) + '</div>' +
          '<div class="grid2" style="grid-template-columns:1fr 1fr"><div><span class="small muted">Bạn đoán</span><div class="num" style="font-size:28px;font-weight:700;color:var(--ink-2)">' + fmt(guess, q) + '</div></div><div><span class="small muted">Thực tế</span><div class="num" style="font-size:28px;font-weight:700;color:var(--red-ink)">' + fmt(q.answer, q) + '</div></div></div>' +
          '<div class="ans" role="img" aria-label="Thang ' + fmt(q.min, q) + ' đến ' + fmt(q.max, q) + ': bạn đoán ' + fmt(guess, q) + ', thực tế ' + fmt(q.answer, q) + '">' +
          '<span class="band" style="left:' + pos(lo, q) + '%;width:' + (pos(hi, q) - pos(lo, q)).toFixed(1) + '%"></span>' +
          '<span class="m real" style="left:' + pos(q.answer, q) + '%"></span><span class="m you" id="you" style="left:' + (reduceMotion ? pos(guess, q) : pos(q.answer, q)) + '%"></span></div>' +
          '<div class="ans-legend"><span><i style="background:var(--red)"></i>Thực tế</span><span><i style="border:2px solid var(--ink-2)"></i>Bạn đoán</span><span><i style="background:var(--red-tint);border-radius:3px;width:16px"></i>Vùng “gần đúng” (±15% thang)</span></div>' +
          '<p style="color:var(--ink-2)">' + esc(q.why) + '</p><span class="small muted">Nguồn ' + esc(q.src) + '</span>' +
          (q.story != null ? '<a href="cau-chuyen.html?r=' + encodeURIComponent(R.id) + '&s=' + q.story + '" style="font-weight:600;min-height:44px;display:flex;align-items:center">Đọc câu chuyện →</a>' : '') + '</div>' +
          '<button type="button" class="btn primary" id="next" style="min-height:52px">' + (i === Q.length - 1 ? 'Xem kết quả' : 'Câu tiếp →') + '</button>';
        if (!reduceMotion) requestAnimationFrame(function () { requestAnimationFrame(function () { var y = $('#you'); if (y) y.style.left = pos(guess, q) + '%'; }); });
        $('#next').onclick = function () { i++; guess = null; sure = null; shown = false; draw(); };
        $('#next').focus({ preventScroll: true });
      }
    }
    $('#mode').innerHTML =
      '<div class="stack">' +
      '<div class="quiz-head"><div><b style="font-size:18px">Ôn nhanh 2 phút</b><div class="small muted">Số ' + R.number + ' · đoán trước, xem sau</div></div>' +
      '<div style="display:flex;align-items:center;gap:10px"><b class="num" id="count"></b><button type="button" class="snd" id="snd"></button></div></div>' +
      '<div class="qprog" id="progwrap" role="progressbar" aria-label="Tiến độ ôn" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><div id="prog"></div></div>' +
      '<div id="game" class="stack" style="gap:16px" aria-live="polite"></div></div>';
    soundBtn();
    $('#snd').onclick = function () { store.set('mi.sound', sound.on() ? '0' : '1'); soundBtn(); if (sound.on()) sound.ok(); };
    draw();
    document.title = 'Ôn nhanh · Số ' + R.number + ' · Market Intelligence';
  }

  /* ---------- history kept on this device (D47) ---------- */
  var hist = {
    get: function (k) { try { return JSON.parse(store.get(k) || 'null'); } catch (e) { return null; } },
    set: function (k, v) { store.set(k, JSON.stringify(v)); }
  };
  function quizKey(id) { return 'mi.hist.quiz.' + id; }
  function cardsKey(id) { return 'mi.cards.' + id; }
  function fmtDate(t) {
    var d = new Date(t);
    function p(n) { return n < 10 ? '0' + n : '' + n; }
    return p(d.getDate()) + '/' + p(d.getMonth() + 1) + '/' + d.getFullYear() + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
  }
  function readCount(id, n) {
    var c = 0; for (var i = 0; i < n; i++) if (store.get('mi.read.' + id + '.' + i) === '1') c++; return c;
  }

  /* ---------- action bar on every report view (D45) ---------- */
  function actions(R, opts) {
    var q = '?r=' + encodeURIComponent(R.id);
    opts = opts || {};
    var pdf = R.pdf ? '<a class="btn primary" href="' + esc(R.pdf) + '" download><svg class="ic16" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12M7 10l5 5 5-5M5 21h14"/></svg>Tải PDF</a>'
      : '<button type="button" class="btn primary" onclick="window.print()">In / lưu PDF</button>';
    return '<div class="actions no-print" role="group" aria-label="Thao tác với báo cáo">' + pdf +
      (opts.full ? '' : '<a class="btn" href="ban-day-du.html' + q + '">Đọc bản đầy đủ</a>') +
      '<a class="btn" href="on-nhanh.html' + q + '"><svg class="ic16" viewBox="0 0 24 24" aria-hidden="true"><path d="M13 2 4 14h7l-1 8 9-12h-7z"/></svg>Ôn nhanh</a>' +
      (opts.full ? '<button type="button" class="btn" onclick="window.print()">In</button>' : '') + tag(45) + '</div>';
  }

  /* ---------- full report: the document of record (D46) ---------- */
  function scatter(L) {
    var W = 640, H = 360, pl = 56, pr = 24, pt = 20, pb = 48, xmax = 45, ymax = 16;
    function X(v) { return pl + v / xmax * (W - pl - pr); }
    function Y(v) { return H - pb - v / ymax * (H - pt - pb); }
    var g = '';
    [0, 10, 20, 30, 40].forEach(function (v) { g += '<line x1="' + X(v) + '" y1="' + pt + '" x2="' + X(v) + '" y2="' + (H - pb) + '" class="gl"/><text x="' + X(v) + '" y="' + (H - pb + 18) + '" text-anchor="middle" class="tk">' + v + '%</text>'; });
    [0, 4, 8, 12, 16].forEach(function (v) { g += '<line x1="' + pl + '" y1="' + Y(v) + '" x2="' + (W - pr) + '" y2="' + Y(v) + '" class="gl"/><text x="' + (pl - 8) + '" y="' + (Y(v) + 4) + '" text-anchor="end" class="tk">' + v + '%</text>'; });
    g += '<text x="' + ((W + pl - pr) / 2) + '" y="' + (H - 8) + '" text-anchor="middle" class="ax">Tăng dư nợ →</text>';
    g += '<text transform="translate(14 ' + ((H - pb + pt) / 2) + ') rotate(-90)" text-anchor="middle" class="ax">Nợ xấu ↑ (xấu hơn)</text>';
    g += '<text x="' + (W - pr - 6) + '" y="' + (H - pb - 8) + '" text-anchor="end" class="qd">tăng nhanh, nợ xấu thấp</text>';
    L.points.forEach(function (p) {
      var cx = X(p.x), cy = Y(p.y), right = p.x < 30;
      g += '<circle cx="' + cx + '" cy="' + cy + '" r="8" class="' + (p.hc ? 'pt hc' : p.other_period ? 'pt dash' : 'pt') + '"/>' +
        '<text x="' + (cx + (right ? 14 : -14)) + '" y="' + (cy + 4) + '" text-anchor="' + (right ? 'start' : 'end') + '" class="lb' + (p.hc ? ' hc' : '') + '">' + esc(p.name) +
        ' <tspan class="pv">' + String(p.x).replace('.', ',') + '% · ' + String(p.y).replace('.', ',') + '%</tspan></text>';
    });
    var alt = L.points.map(function (p) { return p.name + ': tăng ' + p.x + '%, nợ xấu ' + p.y + '%'; }).join('; ');
    return '<figure class="chart"><svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(alt) + '">' + g + '</svg><figcaption class="small muted">' + refs(L.note) + '</figcaption></figure>';
  }
  function dots(n) {
    if (!n) return '<span class="muted">không có</span>';
    return '<span class="rate" aria-label="' + n + ' trên 3">' + [1, 2, 3].map(function (k) { return k <= n ? '●' : '○'; }).join('') + '</span>';
  }
  function bullets(list) {
    return '<ul class="bl">' + list.map(function (p) { return '<li>' + (p.inference ? '<span class="inf">Đánh giá</span>' : '') + refs(p.text) + '</li>'; }).join('') + '</ul>';
  }
  function storyFull(s, i, q) {
    var what = (s.context || []).map(function (w) { return '<li class="ctx">' + refs(w) + '</li>'; }).join('') +
      s.what.map(function (w) { return '<li>' + refs(w) + '</li>'; }).join('');
    var todo = s.todo.map(function (t) { return '<tr><th scope="row">' + esc(t.owner) + '</th><td>' + esc(t.task) + '</td><td class="num">' + esc(t.due) + '</td></tr>'; }).join('');
    return '<article class="fstory" id="s' + (i + 1) + '"><div class="pills" style="gap:8px"><span class="chip">' + (i + 1) + ' · ' + esc(s.company) + '</span>' + status(s.status) + conf(s.confidence) + '</div>' +
      '<h3>' + esc(noRefs(s.title)) + '</h3>' +
      (s.bottom_line ? '<p class="bl-line"><b>' + esc(s.bottom_line) + '</b></p>' : '') +
      '<div class="fgrid"><div><h4>Diễn biến</h4><ul class="bl">' + what + '</ul></div>' +
      '<div><h4>Tác động đến Home Credit</h4>' + bullets(s.sowhat) + '</div></div>' +
      (s.calc ? '<div class="calc num"><b>Phép tính:</b> ' + refs(s.calc) + '</div>' : '') +
      '<h4>Đề xuất</h4><div class="tw"><table class="t"><thead><tr><th scope="col" style="width:24%">Khối</th><th scope="col">Việc</th><th scope="col" style="width:20%">Hạn</th></tr></thead><tbody>' + todo + '</tbody></table></div>' +
      ((s.change || []).length ? '<p class="small"><b>Khi nào cần xem lại:</b> ' + s.change.map(esc).join(' · ') + '</p>' : '') +
      '<p class="small muted"><b>Độ tin cậy:</b> ' + esc(s.confidence_note) + '. <b>Nguồn:</b> ' + refs(s.sources) +
      '<span class="no-print"> · <a href="cau-chuyen.html' + q + '&s=' + i + '">mở riêng câu chuyện này</a></span></p></article>';
  }
  /* Self-grading against the benchmark rubric (src/mi/report/score.py): five criteria, 0-2 each, per story */
  function quality(Q) {
    if (!Q || !(Q.stories || []).length) return '';
    var keys = Object.keys(Q.labels);
    return '<h3 class="sub">Tự chấm theo phiếu benchmark</h3><p class="small muted">Máy chấm bằng code, không phải người đọc chấm. ' +
      'Trung bình <b class="num">' + esc(String(Q.average).replace('.', ',')) + '/10</b> · ' + (Q.pass ? 'đạt' : 'chưa đạt') + ' chuẩn (' + esc(Q.bar) + ').</p>' +
      '<div class="tw"><table class="t"><thead><tr><th scope="col">Câu chuyện</th>' + keys.map(function (k) { return '<th scope="col" class="num">' + esc(Q.labels[k]) + '</th>'; }).join('') +
      '<th scope="col" class="num">Tổng</th><th scope="col">Cần xem</th></tr></thead><tbody>' +
      Q.stories.map(function (r) {
        return '<tr><th scope="row">' + esc(String(r.title || '').replace(/\s*\[\d+\]/g, '')) + '</th>' + keys.map(function (k) { return '<td class="num">' + r.scores[k] + '</td>'; }).join('') +
          '<td class="num"><b>' + r.total + '</b></td><td class="small">' + esc((r.notes || []).join('; ')) + '</td></tr>';
      }).join('') + '</tbody></table></div>';
  }

  function full(R) {
    var q = '?r=' + encodeURIComponent(R.id), O = R.overview || {}, L = R.landscape || {}, C = R.comparison || {}, Y = R.synthesis || {}, M = R.method || {}, S = R.scorecard || {};
    var arr = function (x) { return x || []; }, has = function (x) { return arr(x).length > 0; };
    var sec = function (id, n, title, body) { return '<section class="fsec" id="' + id + '" aria-labelledby="h' + id + '"><h2 id="h' + id + '"><span class="secno">' + n + '</span>' + esc(title) + '</h2>' + body + '</section>'; };

    var A = '<ol class="sum">' + arr(R.summary).map(function (s) { return '<li><b>' + refs(s.claim) + '</b> ' + refs(s.rest) + ' <span class="owner">' + esc(s.owner) + '</span></li>'; }).join('') + '</ol>' +
      (has(R.decisions) ? '<h3 class="sub">Cần quyết định</h3><div class="tw"><table class="t"><thead><tr><th scope="col" style="width:30%">Câu hỏi</th><th scope="col">Khuyến nghị</th><th scope="col" style="width:18%">Khối</th><th scope="col" style="width:16%">Hạn</th></tr></thead><tbody>' +
      R.decisions.map(function (d) { return '<tr><th scope="row">' + esc(d.question) + '</th><td>' + esc(d.advice) + '</td><td>' + esc(d.owner) + '</td><td class="num">' + esc(d.due) + '</td></tr>'; }).join('') + '</tbody></table></div>' : '');
    var B = '<p class="lead"><b>' + refs(O.headline || '') + '</b></p>' + (has(O.kpis) ? '<div class="kpis">' + O.kpis.map(function (k) {
      return '<div class="kpi"><b class="num">' + esc(k.v) + '</b><span>' + esc(k.l) + ' ' + refs(k.src) + '</span></div>'; }).join('') + '</div>' : '') +
      arr(O.trends).map(function (t, k) { return '<h3 class="sub">' + (k + 1) + '. ' + esc(t.title) + '</h3>' + bullets(t.points); }).join('');
    var Cc = arr(L.points).length < 2 ? '' : '<p class="lead"><b>' + refs(L.headline || '') + '</b></p>' + scatter(L) +
      '<div class="grid2">' + arr(L.groups).map(function (g) { return '<div class="card stack" style="gap:6px"><b>' + esc(g.name) + '</b><span class="small muted">' + esc(g.members) + '</span><span class="small">' + refs(g.text) + '</span></div>'; }).join('') + '</div>';
    var D = arr(R.profiles).map(function (p) {
      var cell = function (list) { return '<ul class="bl">' + list.map(function (x) { return '<li>' + (x.inference ? '<span class="inf">Đánh giá</span>' : '') + refs(x.text) + '</li>'; }).join('') + '</ul>'; };
      return '<article class="prof"><div class="prof-h"><h3>' + esc(p.company) + '</h3><span class="' + (p.trend.indexOf('▼') === 0 ? 'down' : 'up') + '">' + esc(p.trend) + '</span><span class="small muted">' + refs(p.owner) + '</span></div>' +
        '<p>' + refs(p.business) + '</p><div class="prof-g"><table class="t kv"><tbody>' + p.metrics.map(function (m) { return '<tr><th scope="row">' + esc(m[0]) + '</th><td class="num">' + refs(m[1]) + '</td></tr>'; }).join('') + '</tbody></table>' +
        '<div class="qual"><div><h4>Điểm mạnh</h4>' + cell(p.strengths) + '</div><div><h4>Điểm yếu</h4>' + cell(p.weaknesses) + '</div><div><h4>Chiến lược</h4>' + cell(p.strategy) + '</div></div></div>' +
        '<p class="small"><b>Lợi thế cạnh tranh:</b> ' + esc(p.moat) + '</p></article>';
    }).join('') + (R.benchmark && has(R.benchmark.metrics) ? '<article class="prof hcp"><div class="prof-h"><h3>' + esc(R.benchmark.company) + '</h3></div><table class="t kv"><tbody>' +
      R.benchmark.metrics.map(function (m) { return '<tr><th scope="row">' + esc(m[0]) + '</th><td class="num">' + refs(m[1]) + '</td></tr>'; }).join('') + '</tbody></table></article>' : '');
    var E = (has(C.rows) ? '<p class="lead">' + refs(C.headline || '') + '</p><div class="tw"><table class="t cmp"><thead><tr><th scope="col">Công ty</th>' + C.dims.map(function (d) { return '<th scope="col">' + esc(d) + '</th>'; }).join('') + '</tr></thead><tbody>' +
      C.rows.map(function (r) { var hc = r[0] === 'Home Credit' ? ' class="hc"' : ''; return '<tr' + hc + '><th scope="row">' + esc(r[0]) + '</th>' + r.slice(1).map(function (c) { return '<td>' + dots(c[0]) + ' <span class="num">' + esc(c[1]) + '</span></td>'; }).join('') + '</tr>'; }).join('') +
      '</tbody></table></div><p class="small muted">' + esc(C.note || '') + '</p>' : '') +
      (has(S.rows) ? '<h3 class="sub">Bảng số liệu đầy đủ</h3><div class="tw"><table class="t full-t"><thead><tr><th scope="col">Chỉ tiêu</th>' + S.companies.map(function (c, k) { return '<th scope="col"' + (isHC(S, k) ? ' class="hc"' : '') + '>' + esc(c) + '</th>'; }).join('') + '</tr></thead><tbody>' +
      S.rows.map(function (r) { return '<tr><th scope="row">' + esc(r[0]) + '</th>' + r.slice(1).map(function (v, k) { var na = /không có trong nguồn/.test(v); return '<td' + (isHC(S, k) ? ' class="hc"' : '') + '>' + (na ? '<span class="na">' + esc(v) + '</span>' : refs(v)) + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div>' : '');
    var F = arr(R.stories).map(function (s, i) { return storyFull(s, i, q); }).join('');
    var G = '<ul class="bl">' + arr(R.short_news).map(function (n) { return '<li>' + refs(n.text) + (/\[\d+\]/.test(n.text || '') ? '' : ' ' + refs(n.src)) + '</li>'; }).join('') + '</ul>';
    var H = (has(Y.rows) ? '<div class="tw"><table class="t"><thead><tr><th scope="col" style="width:14%">Công ty</th><th scope="col">Lợi thế bền vững</th><th scope="col">Điểm yếu khó sửa</th><th scope="col">Quỹ đạo</th></tr></thead><tbody>' +
      Y.rows.map(function (r) { return '<tr><th scope="row">' + esc(r.company) + '</th><td>' + esc(r.durable) + '</td><td>' + esc(r.vulnerable) + '</td><td>' + esc(r.trajectory) + '</td></tr>'; }).join('') + '</tbody></table></div>' : '') +
      (has(Y.signposts) ? '<h3 class="sub">Tín hiệu đổi nhận định</h3><div class="tw"><table class="t"><thead><tr><th scope="col" style="width:14%">Ai</th><th scope="col">Nếu thấy</th><th scope="col">Thì</th></tr></thead><tbody>' +
      Y.signposts.map(function (r) { return '<tr><th scope="row">' + esc(r.who) + '</th><td>' + refs(r.signal) + '</td><td>' + esc(r.then) + '</td></tr>'; }).join('') + '</tbody></table></div><p class="small muted"><span class="inf">Đánh giá</span>' + esc(Y.signpost_note || '') + '</p>' : '');
    var I = (has(R.calendar) ? '<div class="cal big">' + R.calendar.map(function (c) { return '<b class="num">' + esc(c[0]) + '</b><span>' + refs(c[1]) + '</span>'; }).join('') + '</div>' : '') +
      (has(R.need_more) ? '<h3 class="sub">Cần tìm thêm</h3><ul class="bl">' + R.need_more.map(function (t) { return '<li>' + refs(t) + '</li>'; }).join('') + '</ul>' : '');
    var J = '<p><b>Phạm vi.</b> ' + esc(M.scope || '') + '</p><ul class="bl">' + arr(M.process).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul><p><b>Khung.</b> ' + esc(M.frameworks || '') + '</p>' +
      '<p><b>Giới hạn.</b></p><ul class="bl">' + arr(M.limits).map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' + quality(R.quality);
    var K = '<p class="small">' + esc(R.source_log) + '</p><div class="tw"><table class="t srclog"><thead><tr><th scope="col" style="width:5%">n</th><th scope="col" style="width:44%">Nguồn</th><th scope="col" style="width:11%">Ngày</th><th scope="col" style="width:9%">Đọc được</th><th scope="col">Dùng ở đâu / lý do bỏ</th></tr></thead><tbody>' +
      arr(R.sources).map(function (s) { return '<tr id="n' + s.n + '"><th scope="row" class="num">' + s.n + '</th><td><a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(noRefs(s.title)) + '</a></td><td class="num">' + esc(s.date || '') + '</td><td>' + esc(s.read || '') + '</td><td>' + esc(s.use || '') + '</td></tr>'; }).join('') + '</tbody></table></div>';

    var parts = [
      ['a', 'Tóm tắt cho lãnh đạo', A, has(R.summary)],
      ['b', 'Toàn cảnh ngành', B, has(O.kpis) || has(O.trends)],
      ['c', 'Bản đồ cạnh tranh', Cc, arr(L.points).length >= 2],
      ['d', 'Hồ sơ đối thủ', D, has(R.profiles)],
      ['e', 'So sánh các công ty', E, has(C.rows) || has(S.rows)],
      ['f', 'Các câu chuyện, quan trọng nhất trước', F, has(R.stories)],
      ['g', 'Tin ngắn', G, has(R.short_news)],
      ['h', 'Lợi thế bền vững và tín hiệu đổi nhận định', H, has(Y.rows) || has(Y.signposts)],
      ['i', 'Cần theo dõi và cần tìm thêm', I, has(R.calendar) || has(R.need_more)],
      ['j', 'Phương pháp và giới hạn', J, !!(M.scope || has(M.process))],
      ['k', 'Nhật ký ' + arr(R.sources).length + ' nguồn', K, has(R.sources)]
    ].filter(function (p) { return p[3]; });
    var letters = 'ABCDEFGHIJK';
    var toc = parts.map(function (p, k) { return '<li><a href="#' + p[0] + '">' + esc(p[1]) + '</a></li>'; }).join('');
    var body = parts.map(function (p, k) { return sec(p[0], letters[k], p[1], p[2]); }).join('');

    $('#main').classList.add('enter');
    $('#main').innerHTML =
      '<header class="cover"><span class="eyebrow">Số ' + R.number + (R.edition ? ' · ' + esc(R.edition) : '') + ' · <span class="nw">' + esc(R.period_label) + '</span></span>' +
      '<h1>' + esc(R.title) + tag(46) + '</h1><p class="lead">' + refs(R.headline) + '</p>' +
      '<dl class="meta"><div><dt>Phát hành</dt><dd class="num">' + esc(String(R.published || '').split('-').reverse().join('/')) + '</dd></div><div><dt>Người đọc</dt><dd>' + esc(R.audience || '') + '</dd></div><div><dt>Nguồn</dt><dd>' + esc(R.source_log || '') + '</dd></div></dl>' +
      actions(R, { full: true }) + '</header>' +
      '<nav class="toc" aria-label="Mục lục"><b>Mục lục</b><ol>' + toc + '</ol></nav>' + body +
      '<p class="foot-note">' + esc(R.disclaimer) + '</p>';
    document.title = 'Bản đầy đủ · Số ' + R.number + ' · Market Intelligence';
  }

  /* ---------- practice: quiz or flashcards (D48) ---------- */
  function practice(R) {
    var q = '?r=' + encodeURIComponent(R.id);
    var mode = param('m') || store.get('mi.mode') || 'quiz';
    if (mode !== 'cards') mode = 'quiz';
    $('#main').innerHTML = '<div class="practice stack"><div class="seg" role="tablist" aria-label="Chế độ ôn">' +
      '<a role="tab" href="on-nhanh.html' + q + '&m=quiz" aria-selected="' + (mode === 'quiz') + '">Quiz đoán số <span class="num">' + R.quiz.length + '</span></a>' +
      '<a role="tab" href="on-nhanh.html' + q + '&m=cards" aria-selected="' + (mode === 'cards') + '">Thẻ ghi nhớ <span class="num">' + (R.flashcards || []).length + '</span></a>' + tag(48) + '</div>' +
      '<div id="mode" role="tabpanel"></div></div>';
    store.set('mi.mode', mode);
    if (mode === 'cards') cards(R); else quiz(R);
  }

  function cards(R) {
    var D = R.flashcards || [], key = cardsKey(R.id);
    var st = hist.get(key) || { box: {}, sessions: [] };
    var queue, cur, flipped;
    function mastered() { return D.filter(function (c, k) { return (st.box[k] || 0) >= 2; }).length; }
    function build(all) {
      queue = D.map(function (c, k) { return k; }).filter(function (k) { return all || (st.box[k] || 0) < 2; });
      queue.sort(function (a, b) { return (st.box[a] || 0) - (st.box[b] || 0); });
    }
    function save() { hist.set(key, st); }
    function head() {
      var m = mastered();
      return '<div class="quiz-head"><div><b style="font-size:18px">Thẻ ghi nhớ</b><div class="small muted">Số ' + R.number + ' · lật thẻ, tự chấm nhớ hay chưa</div></div><b class="num">' + m + '/' + D.length + ' đã nhớ chắc</b></div>' +
        '<div class="qprog" role="progressbar" aria-label="Số thẻ đã nhớ chắc" aria-valuemin="0" aria-valuemax="' + D.length + '" aria-valuenow="' + m + '"><div style="width:' + Math.round(m / D.length * 100) + '%"></div></div>';
    }
    function done() {
      st.sessions.push({ t: Date.now(), mastered: mastered(), n: D.length }); st.sessions = st.sessions.slice(-20); save();
      $('#mode').innerHTML = head() + '<div class="card stack" style="text-align:center;gap:14px"><div class="verdict ok" style="justify-content:center"><span class="ic" aria-hidden="true">✓</span><span>Bạn đã nhớ chắc cả ' + D.length + ' thẻ của số này</span></div>' +
        '<p style="color:var(--ink-2)">Thẻ nhớ chắc là thẻ bạn trả lời "Nhớ rồi" hai lần. Quay lại sau vài ngày để ôn lại: nhắc lại cách quãng giúp nhớ lâu hơn học dồn.</p>' +
        '<div class="grid2" style="grid-template-columns:1fr 1fr"><button type="button" class="btn" id="again" style="min-height:52px">Ôn lại tất cả</button><a class="btn primary" style="min-height:52px" href="on-nhanh.html?r=' + encodeURIComponent(R.id) + '&m=quiz">Chơi quiz</a></div></div>';
      $('#again').onclick = function () { st.box = {}; save(); build(true); next(); };
      sound.end(1);
    }
    function next() {
      if (!queue.length) return done();
      cur = queue.shift(); flipped = false; draw();
    }
    function draw() {
      var c = D[cur], box = st.box[cur] || 0;
      var lvl = box === 0 ? 'Thẻ mới hoặc chưa nhớ' : 'Đã nhớ 1 lần';
      $('#mode').innerHTML = head() +
        '<div class="small muted" style="display:flex;justify-content:space-between"><span>' + lvl + '</span><span class="num">còn ' + (queue.length + 1) + ' thẻ trong lượt</span></div>' +
        '<button type="button" class="flash' + (flipped ? ' on' : '') + '" id="flip" aria-pressed="' + flipped + '" aria-label="' + (flipped ? 'Mặt sau: đáp án' : 'Mặt trước: câu hỏi. Bấm để lật') + '">' +
        '<span class="face front"><span class="eyebrow">Câu hỏi</span><span class="fq">' + esc(c.q) + '</span><span class="small muted">Nghĩ ra câu trả lời trước, rồi bấm hoặc nhấn Space để lật</span></span>' +
        '<span class="face back"><span class="eyebrow" style="color:var(--blue)">Đáp án</span><span class="fa num">' + esc(c.a) + '</span><span class="fn">' + esc(c.note) + '</span><span class="small muted">Nguồn ' + esc(c.src) + '</span></span></button>' +
        (flipped ? '<div class="grid2" style="grid-template-columns:1fr 1fr"><button type="button" class="btn" id="no" style="min-height:52px">✕ Chưa nhớ <kbd class="kb">1</kbd></button><button type="button" class="btn primary" id="yes" style="min-height:52px">✓ Nhớ rồi <kbd class="kb">2</kbd></button></div>' +
          (c.story != null ? '<a href="cau-chuyen.html?r=' + encodeURIComponent(R.id) + '&s=' + c.story + '" style="font-weight:600;min-height:44px;display:flex;align-items:center">Đọc câu chuyện liên quan →</a>' : '')
          : '<button type="button" class="btn primary" id="show" style="min-height:52px">Lật thẻ</button>');
      $('#flip').onclick = flip;
      if (!flipped) $('#show').onclick = flip;
      else {
        $('#no').onclick = function () { grade(false); };
        $('#yes').onclick = function () { grade(true); };
      }
    }
    function flip() { flipped = !flipped; buzz(8); draw(); var f = $('#flip'); if (f) f.focus({ preventScroll: true }); }
    function grade(ok) {
      if (ok) { st.box[cur] = (st.box[cur] || 0) + 1; sound.ok(); buzz([12, 40, 18]); if (st.box[cur] < 2) queue.push(cur); }
      else { st.box[cur] = 0; sound.miss(); buzz([30, 40, 30]); queue.splice(Math.min(2, queue.length), 0, cur); }
      save(); next();
    }
    document.addEventListener('keydown', function (e) {
      if (!$('#flip')) return;
      if (e.key === ' ' || e.key === 'Enter') { if (document.activeElement && document.activeElement.id === 'flip') return; e.preventDefault(); if (!flipped) flip(); }
      else if (flipped && e.key === '1') grade(false);
      else if (flipped && e.key === '2') grade(true);
    });
    build(false);
    if (!D.length) { $('#mode').innerHTML = '<div class="card empty">Số này chưa có thẻ ghi nhớ.</div>'; return; }
    next();
    document.title = 'Thẻ ghi nhớ · Số ' + R.number + ' · Market Intelligence';
  }

  /* ---------- personal history (D47) ---------- */
  function historyBlock(idx) {
    var rows = idx.reports.map(function (r) {
      var qh = hist.get(quizKey(r.id)) || [], ch = hist.get(cardsKey(r.id)) || { box: {} };
      var best = qh.reduce(function (m, a) { return Math.max(m, a.right); }, 0), last = qh[qh.length - 1];
      var nc = r.counts ? r.counts.cards : 0, ns = r.counts ? r.counts.stories : 0, nq = r.counts ? r.counts.quiz : 0;
      var m = Object.keys(ch.box || {}).filter(function (k) { return ch.box[k] >= 2; }).length;
      var q = '?r=' + encodeURIComponent(r.id);
      return '<tr><th scope="row"><a href="index.html' + q + '">' + esc(r.title) + '</a></th>' +
        '<td class="num">' + readCount(r.id, ns) + '/' + ns + '</td>' +
        '<td class="num">' + (last ? last.right + '/' + nq + ' <span class="muted small">(' + fmtDate(last.t) + ')</span>' : '<span class="muted">chưa chơi</span>') + '</td>' +
        '<td class="num">' + (qh.length ? best + '/' + nq + ' · ' + qh.length + ' lần' : '–') + '</td>' +
        '<td class="num">' + m + '/' + nc + '</td></tr>';
    }).join('');
    var attempts = [];
    idx.reports.forEach(function (r) { (hist.get(quizKey(r.id)) || []).forEach(function (a) { attempts.push({ t: a.t, title: r.title, txt: 'Quiz ' + a.right + '/' + a.n }); }); });
    idx.reports.forEach(function (r) { ((hist.get(cardsKey(r.id)) || {}).sessions || []).forEach(function (a) { attempts.push({ t: a.t, title: r.title, txt: 'Thẻ ghi nhớ: nhớ chắc ' + a.mastered + '/' + a.n }); }); });
    attempts.sort(function (a, b) { return b.t - a.t; });
    var log = attempts.slice(0, 12).map(function (a) { return '<li><span class="num muted">' + fmtDate(a.t) + '</span> · ' + esc(a.txt) + ' <span class="muted">· ' + esc(a.title) + '</span></li>'; }).join('');
    return '<section class="stack" id="lich-su" aria-labelledby="hist"><h2 id="hist">Lịch sử của bạn' + tag(47) + '</h2>' +
      '<p class="small muted">Lưu trên trình duyệt này, không gửi lên máy chủ. Đổi máy hoặc xoá dữ liệu trình duyệt thì lịch sử bắt đầu lại.</p>' +
      '<div class="tw"><table class="t"><thead><tr><th scope="col">Báo cáo</th><th scope="col">Câu chuyện đã đọc</th><th scope="col">Quiz gần nhất</th><th scope="col">Quiz tốt nhất</th><th scope="col">Thẻ nhớ chắc</th></tr></thead><tbody>' + rows + '</tbody></table></div>' +
      (log ? '<h3 style="font-size:16px">Các lần ôn gần đây</h3><ul class="bl small">' + log + '</ul>' : '<p class="small muted">Chưa có lần ôn nào. Mở Ôn nhanh để bắt đầu.</p>') +
      '<div><button type="button" class="btn" id="clearhist">Xoá lịch sử trên máy này</button></div></section>';
  }


  /* ---------- pipeline checklist (served by app/server.py; read-only elsewhere) ---------- */
  var NOTE_WORDS = {
    observed: 'link thấy', already_downloaded: 'đã có', selected: 'chọn', fetched: 'đã tải', failed: 'lỗi',
    accept: 'nhận', hold: 'giữ', reject: 'loại', documents: 'tài liệu', new_figures: 'số liệu mới',
    new_insights: 'insight mới', insights: 'insight', stale: 'chưa đọc lại', number: 'bản tin số',
    previous: 'trước đó', id: 'kỳ', stories: 'câu chuyện', quiz: 'câu hỏi', cards: 'thẻ nhớ', by_model: 'AI viết',
    calls: 'lượt gọi AI', cached: 'dùng lại', seconds: 'giây', commit: 'commit', pushed: 'đã push',
    sources: 'nguồn', facts: 'dữ kiện', news: 'tin', prior_reports: 'báo cáo cũ', period: 'kỳ', kind: 'loại'
  };
  function noteText(note) {
    return String(note || '').split(' · ').map(function (part) {
      var kv = part.split(' '), k = kv.shift();
      return (NOTE_WORDS[k] || k.replace(/_/g, ' ')) + ' ' + kv.join(' ');
    }).join(' · ');
  }
  function stepTitle(t) {
    // log banners are upper case; the page uses sentence case and keeps names as written
    return (t.charAt(0) + t.slice(1).toLowerCase()).replace(/\bai\b/gi, 'AI').replace(/gitlab/i, 'GitLab').replace(/\bgold\b/, 'Gold');
  }
  function clock(sec) {
    if (sec == null) return '';
    sec = Math.max(0, Math.round(sec));
    return sec >= 60 ? Math.floor(sec / 60) + ' phút ' + ('0' + sec % 60).slice(-2) + ' giây' : sec + ' giây';
  }
  var STEP_WORD = { pending: 'Chưa chạy', running: 'Đang chạy', done: 'Xong', warning: 'Xong, cần xem', failed: 'Dừng ở đây', skipped: 'Bỏ qua' };
  var RUN_WORD = { idle: 'Chưa có lượt nào', running: 'Đang chạy', completed: 'Hoàn tất', failed: 'Dừng giữa chừng' };
  function runPage() {
    var timer = null, live = true, startedAt = 0, local = false, runId = null;
    $('#main').innerHTML =
      '<div class="stack" style="max-width:860px"><span class="eyebrow">Vận hành</span><h1>Chạy pipeline</h1>' +
      '<p class="lead small muted">Mỗi lượt đi qua các bước dưới đây theo thứ tự. Dấu tích hiện khi bước xong; bước có cảnh báo vẫn chạy tiếp và được đánh dấu để bạn xem lại trong log.' + tag(55) + '</p></div>' +
      '<section class="card runhead" aria-live="polite" id="runhead"></section>' +
      '<ol class="checklist" id="steps" aria-label="Các bước của lượt chạy"></ol>' +
      '<p class="small muted" id="runfoot"></p>';
    function head(p) {
      var st = p.status || 'idle';
      var elapsed = p.elapsed != null ? p.elapsed + (st === 'running' ? (Date.now() - startedAt) / 1000 : 0) : null;
      var done = (p.steps || []).filter(function (s) { return s.status === 'done' || s.status === 'warning' || s.status === 'skipped'; }).length;
      var total = (p.steps || []).length;
      // The report this run wrote (summary.report.id from the report step's DONE line), once the run is over.
      var fresh = st !== 'running' && p.summary && p.summary.report && /^[\w-]{4,20}$/.test(p.summary.report.id || '') ? p.summary.report.id : '';
      $('#runhead').innerHTML =
        '<div class="runhead-in"><div class="stack" style="gap:4px">' +
        '<span class="runstate ' + esc(st) + '">' + (st === 'running' ? '<span class="spin" aria-hidden="true"></span>' : '') + esc(RUN_WORD[st] || st) + '</span>' +
        (p.id ? '<span class="small muted num">Lượt ' + esc(String(p.id).slice(0, 8)) + (p.mode ? ' · ' + esc(p.mode === 'auto_collect' ? 'tự thu thập' : p.mode === 'upload' ? 'tài liệu tải lên' : p.mode) : '') +
          (p.started ? ' · bắt đầu ' + esc(String(p.started).slice(11, 16)) : '') + (elapsed != null ? ' · ' + clock(elapsed) : '') + '</span>' : '') +
        '</div><div class="runhead-act">' +
        (local ? '<button type="button" class="btn primary" id="runbtn"' + (st === 'running' ? ' disabled' : '') + '>' + (st === 'running' ? 'Đang chạy…' : 'Chạy lượt mới') + '</button>' : '') +
        (fresh ? '<a class="btn primary" href="index.html?r=' + encodeURIComponent(fresh) + '">Mở báo cáo vừa viết</a>' : '') +
        (p.id && local ? '<a class="btn" href="/runs/' + esc(p.id) + '/run.log" target="_blank" rel="noopener">Xem log</a>' : '') + '</div></div>' +
        (total ? '<div class="runbar" role="progressbar" aria-valuemin="0" aria-valuemax="' + total + '" aria-valuenow="' + done + '" aria-label="Số bước đã xong"><span style="width:' + Math.round(done * 100 / total) + '%"></span></div>' +
          '<span class="small muted num">' + done + '/' + total + ' bước</span>' : '') +
        (p.last && st === 'running' ? '<p class="small mono runlast">' + esc(p.last) + '</p>' : '');
      var btn = $('#runbtn');
      if (btn) btn.addEventListener('click', start);
    }
    function steps(p) {
      $('#steps').innerHTML = (p.steps || []).map(function (s, k) {
        var warn = Object.keys(s.warnings || {}).map(function (t) { return t + ' ' + s.warnings[t]; }).join(' · ');
        var time = s.status === 'running' && p.running_for != null ? clock(p.running_for + (Date.now() - startedAt) / 1000) : clock(s.seconds);
        return '<li class="step ' + esc(s.status) + '"' + (s.status === 'running' ? ' aria-current="step"' : '') + '>' +
          '<span class="tick" aria-hidden="true">' + (s.status === 'done' ? '✓' : s.status === 'warning' ? '!' : s.status === 'failed' ? '×' : s.status === 'skipped' ? '–' : k + 1) + '</span>' +
          '<div class="step-body"><div class="step-top"><b>' + esc(stepTitle(s.title)) + '</b>' +
          '<span class="small step-state">' + esc(STEP_WORD[s.status] || s.status) + (time ? ' · <span class="num">' + time + '</span>' : '') + '</span></div>' +
          '<span class="small muted">' + esc(s.purpose) + '</span>' +
          (s.note ? '<span class="small num step-note">' + esc(noteText(s.note)) + '</span>' : '') +
          (warn ? '<span class="small step-warn">Cần xem: ' + esc(warn) + '</span>' : '') + '</div></li>';
      }).join('');
    }
    function draw(p) {
      startedAt = Date.now();
      runId = p.id || runId;
      head(p); steps(p);
      clearTimeout(timer);
      if (live) timer = setTimeout(poll, p.status === 'running' ? 1500 : 6000);
    }
    function poll() {
      fetch('/api/progress' + (runId ? '?run=' + runId : ''), { cache: 'no-store' })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (p) { local = true; $('#runfoot').textContent = 'Tự cập nhật mỗi 1,5 giây khi đang chạy.'; draw(p); })
        .catch(function () {
          live = false;
          $('#runhead').innerHTML = '<div class="stack" style="gap:6px"><b>Trang này chỉ chạy được trên máy chạy pipeline</b>' +
            '<span class="small muted">Mở <span class="mono">python app/server.py</span> trên máy đó rồi vào địa chỉ 127.0.0.1 mà terminal in ra, đường dẫn /v2/chay-pipeline.html. Bản đăng trên GitLab Pages chỉ để đọc báo cáo.</span></div>';
          $('#steps').innerHTML = '';
        });
    }
    function start() {
      var btn = $('#runbtn');
      if (btn) { btn.disabled = true; btn.textContent = 'Đang bắt đầu…'; }
      fetch('/api/run', { method: 'POST', headers: { 'X-MI-Demo': 'local' } })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) {
          if (!res.ok && !res.j.id) throw new Error(res.j.error || 'Không bắt đầu được.');
          runId = res.j.id; live = true;
          setTimeout(poll, 400);
        })
        .catch(function (e) {
          $('#runfoot').textContent = e.message || 'Không bắt đầu được.';
          if (btn) { btn.disabled = false; btn.textContent = 'Chạy lượt mới'; }
        });
    }
    poll();
  }

  /* ---------- boot ---------- */
  var page = document.body.dataset.page;
  if (page !== 'rationale' && page !== 'run') $('#main').innerHTML = '<div class="loading" role="status"><span class="spin" aria-hidden="true"></span>Đang mở báo cáo…</div>';
  if (page === 'archive' || page === 'rationale' || page === 'run') { shell(null); if (page === 'archive') archive(); if (page === 'run') runPage(); return; }
  loadReport().then(function (R) {
    shell(R);
    ({ home: home, story: story, score: score, news: news, quiz: practice, full: full })[page](R);
    if (param('print') === '1') setTimeout(function () { window.print(); }, 600);
  }).catch(function (e) { shell(null); fail(e); });
})();
