const params = new URLSearchParams(location.search);
const run = params.get('run');
const demoInfo = document.querySelector('#demo-result-info');

if (/^[0-9a-f]{32}$/.test(run)) {
  window.MI_DATA_URL = './runs/' + run + '/latest.json';
  demoInfo.textContent = 'Lô chạy ' + run;
} else {
  // No run chosen: open the newest successful run (the ledger only lists complete exports).
  document.querySelector('#app').textContent = 'Đang mở lượt cập nhật mới nhất…';
  fetch('/api/editions', {cache: 'no-store'})
    .then(response => response.ok ? response.json() : {editions: []})
    .then(({editions}) => {
      const latest = (editions || []).filter(row => /^[0-9a-f]{32}$/.test(row.run)).pop();
      if (latest) location.replace('?run=' + latest.run + location.hash);
      else document.querySelector('#app').textContent = 'Chưa có lượt chạy thành công. Bấm Chạy trên trang demo.';
    })
    .catch(() => {
      document.querySelector('#app').textContent = location.protocol === 'file:'
        ? 'Trang này cần server: chạy scripts/run_live.ps1 rồi mở http://127.0.0.1:8765/market-intelligence.html. Bản xem không cần server: mở var/site/index.html (tạo bằng python make_site.py).'
        : 'Chọn một lượt đã chạy trên trang demo.';
    });
}
