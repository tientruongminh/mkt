"""Render an insight pack (Markdown) as one standalone HTML page in the bulletin's style.

Usage: .venv/bin/python docs/insight-packs/build_html.py docs/insight-packs/<pack>.md
"""
import base64
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "app" / "web"
# Story number -> (topic shown above the headline, company ids)
META = {
    1: ("Đối tác bán lẻ", ["hc", "svfc"]), 2: ("Gian lận", ["hc", "fe", "mc"]),
    3: ("Hợp tác", ["hc", "tcb", "svfc"]), 4: ("Thanh tra", ["hds"]),
    5: ("Quy định", []), 6: ("Cổ đông", ["hc", "fe", "hds"]),
    7: ("Kết quả kinh doanh", ["fe", "hds", "hc"]), 8: ("Kênh bán mới", ["svfc"]),
}
NAMES = {"hc": "Home Credit", "fe": "FE CREDIT", "hds": "HD SAISON", "mc": "Mcredit",
         "tcb": "Techcombank", "svfc": "Shinhan Finance"}
LOGOS = {"hc": "hc.svg", "fe": "fe.jpg", "hds": "hds.png", "mc": "mc.png", "tcb": "tcb.png", "svfc": "svfc.png"}
MIME = {".svg": "image/svg+xml", ".jpg": "image/jpeg", ".png": "image/png"}
esc = html.escape


def inline(text):
    text = esc(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
                  r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>', text)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)


def parse(markdown):
    stories = []
    for block in re.split(r"^## ", markdown, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        match = re.match(r"(\d+)\. (.+)", head)
        if not match:
            continue
        paras = [p.strip() for p in body.split("\n\n") if p.strip() and p.strip() != "---"]
        source = next(p for p in paras if p.startswith("*Nguồn:"))
        stories.append({"n": int(match[1]), "title": match[2], "dek": paras[0].strip("*"),
                        "body": [p for p in paras[1:] if p != source],
                        "source": source.strip("*").replace("Nguồn:", "", 1).strip()})
    return stories


def logo(cid):
    path = WEB / "logos" / LOGOS[cid]
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<img class="logo img sm" src="data:{MIME[path.suffix]};base64,{data}" alt="">'


def tags(story):
    ids = META[story["n"]][1]
    if not ids:
        return '<div class="meta"><span class="tag peer">Thị trường</span></div>'
    return '<div class="meta">' + '<span class="dot"></span>'.join(
        f'<span class="tag{"" if c == "hc" else " peer"}">{logo(c)}{NAMES[c]}</span>' for c in ids) + "</div>"


def kicker(story):
    return f'<div class="kicker">Tin {story["n"]} · {META[story["n"]][0]}</div>'


def title(story, level):
    return f'<{level}><button type="button" data-story="{story["n"]}">{esc(story["title"])}</button></{level}>'


def count(story):
    return f'{story["source"].count("](")} nguồn'


def card(story, css):
    return (f'<article class="{css}">{kicker(story)}{title(story, "h3")}<p>{inline(story["dek"])}</p>'
            f'{tags(story)}<div class="src-line">{count(story)}</div></article>')


def lead(story):
    return (f'<article class="lead">{kicker(story)}{title(story, "h2")}{tags(story)}'
            f'<p class="dek" style="margin-top:12px">{inline(story["dek"])}</p>'
            f'<p class="lead-p">{inline(story["body"][0])}</p>'
            f'<div class="lead-foot"><button type="button" class="btn" data-story="{story["n"]}">'
            f'Đọc toàn bài · {count(story)} →</button></div></article>')


def block(text):
    """A paragraph, or a list when every line starts with '- '."""
    lines = text.split("\n")
    if all(line.startswith("- ") for line in lines):
        return "<ul>" + "".join(f"<li>{inline(line[2:])}</li>" for line in lines) + "</ul>"
    return f"<p>{inline(text)}</p>"


def detail(story):
    body = "".join(block(p) for p in story["body"])
    return (f'<template id="story-{story["n"]}">{kicker(story)}<h2>{esc(story["title"])}</h2>{tags(story)}'
            f'<p class="full-dek">{inline(story["dek"])}</p><div class="full">{body}</div>'
            f'<div class="srcbox"><span class="lbl">Nguồn</span><div class="srcs">{inline(story["source"])}</div></div>'
            f'<h3>Anh đánh giá tin này thế nào?</h3>{feedback(story)}</template>')


def feedback(story):
    def group(key, values):
        return f'<span class="fb-g">' + "".join(
            f'<button type="button" data-fb="{story["n"]}|{key}|{v}" aria-pressed="false">{v}</button>' for v in values) + "</span>"
    return (f'<div class="fb">{group("ok", ["Ổn", "Chưa ổn"])}{group("known", ["Mới", "Biết một nửa", "Đã biết"])}'
            f'<input type="text" data-note="{story["n"]}" placeholder="Góp ý (không bắt buộc)" aria-label="Góp ý cho tin {story["n"]}"></div>')


CSS = """
.lead-p{margin-top:12px;font-size:15px;color:var(--ink-2);max-width:72ch}
.full-dek{font:700 17.5px/1.5 var(--serif);margin:16px 0 14px}
.full p{font:400 16.5px/1.65 var(--serif);color:var(--ink-2);margin-bottom:14px}
.full ul{list-style:none;margin:0 0 18px;padding:0 0 0 16px;border-left:2px solid var(--line)}
.full li{font:400 15.5px/1.55 var(--serif);color:var(--ink-2);margin-bottom:10px}
.srcs{line-height:1.8}.srcs a{color:#1f4fa3;font-weight:600}
.fb{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
.fb-g{display:inline-flex;gap:6px;flex-wrap:wrap}
.fb button{border:1px solid var(--line);background:#fff;border-radius:20px;padding:5px 13px;font-size:13px;font-weight:600;color:var(--ink-2)}
.fb button:hover{border-color:var(--ink)}
.fb button[aria-pressed=true]{background:var(--ink);border-color:var(--ink);color:#fff}
.fb input{flex:1;min-width:200px;border:1px solid var(--line);border-radius:6px;padding:7px 10px;font:inherit;font-size:13.5px}
.review{margin-top:40px}
.review-row{padding:14px 0;border-bottom:1px solid var(--line-2)}
.review-row h3{font:700 16px/1.35 var(--serif);margin-bottom:8px}
.review-row h3 button{all:unset;cursor:pointer}.review-row h3 button:hover{text-decoration:underline}
.review-row h3 button:focus-visible{outline:3px solid #2e6bd6}
.review-foot{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin-top:18px}
.review textarea{width:100%;min-height:130px;margin-top:12px;font:13px/1.5 var(--sans);padding:10px;border:1px solid var(--line);border-radius:6px}
.mast h1{text-wrap:balance}
@media(max-width:600px){.mast h1{font-size:32px}.lead h2{font-size:27px}.wrap{padding:0 18px}.story+.story{margin-top:18px}}
"""

JS = """
(function(){
  var KEY='mi-pack-'+PACK, store={};
  try{store=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
  var drawer=document.getElementById('drawer'),body=document.getElementById('drawer-body'),scrim=document.getElementById('scrim'),last=null;
  function save(){try{localStorage.setItem(KEY,JSON.stringify(store))}catch(e){}}
  function item(n){return store[n]||(store[n]={})}
  function paint(){
    document.querySelectorAll('[data-fb]').forEach(function(b){var p=b.dataset.fb.split('|');b.setAttribute('aria-pressed',String((store[p[0]]||{})[p[1]]===p[2]))});
    document.querySelectorAll('[data-note]').forEach(function(i){if(i!==document.activeElement)i.value=(store[i.dataset.note]||{}).note||''});
    var done=TITLES.filter(function(t){return (store[t[0]]||{}).ok}).length;
    document.getElementById('fb-count').textContent='Đã đánh giá '+done+'/'+TITLES.length+' tin';
  }
  function open(n,from){
    body.innerHTML='';body.appendChild(document.getElementById('story-'+n).content.cloneNode(true));
    drawer.classList.add('open');scrim.classList.add('open');drawer.setAttribute('aria-hidden','false');drawer.inert=false;
    drawer.scrollTop=0;last=from;document.getElementById('drawer-close').focus();paint();
  }
  function close(){if(!drawer.classList.contains('open'))return;drawer.classList.remove('open');scrim.classList.remove('open');drawer.setAttribute('aria-hidden','true');drawer.inert=true;if(last)last.focus()}
  drawer.inert=true;
  document.addEventListener('click',function(e){
    var s=e.target.closest('[data-story]');if(s){open(s.dataset.story,s);return}
    var f=e.target.closest('[data-fb]');
    if(f){var p=f.dataset.fb.split('|'),r=item(p[0]);r[p[1]]=r[p[1]]===p[2]?'':p[2];save();paint()}
  });
  document.addEventListener('input',function(e){if(e.target.dataset&&e.target.dataset.note){item(e.target.dataset.note).note=e.target.value;save();paint()}});
  document.addEventListener('keydown',function(e){if(e.key==='Escape')close()});
  scrim.addEventListener('click',close);document.getElementById('drawer-close').addEventListener('click',close);
  document.getElementById('fb-copy').addEventListener('click',function(){
    var text='Đánh giá gói tin '+PACK+'\\n'+TITLES.map(function(t){var r=store[t[0]]||{};return t[0]+'. '+t[1]+': '+(r.ok||'chưa đánh giá')+(r.known?' | '+r.known:'')+(r.note?' | '+r.note:'')}).join('\\n');
    var out=document.getElementById('fb-out'),msg=document.getElementById('fb-msg');
    out.hidden=false;out.value=text;out.select();
    var ok=false;try{ok=document.execCommand('copy')}catch(e){}
    msg.textContent=ok?'Đã sao chép, dán vào email hoặc chat để gửi.':'Chọn đoạn chữ bên dưới rồi nhấn Ctrl+C.';
  });
  paint();
})();
"""


def build(path):
    markdown = path.read_text(encoding="utf-8")
    stories = parse(markdown)
    by = {s["n"]: s for s in stories}
    page = (WEB / "market-intelligence.html").read_text(encoding="utf-8")
    style = re.search(r"<style>(.*?)</style>", page, re.S)[1]
    mark = re.search(r'<span class="hc-mark".*?</svg></span>', page, re.S)[0]
    year, month, day = path.stem.split("-")[:3]
    date = f"{int(day)}/{int(month)}/{year}"
    rows = "".join(f'<div class="review-row"><h3><button type="button" data-story="{s["n"]}">{s["n"]}. {esc(s["title"])}</button></h3>{feedback(s)}</div>' for s in stories)
    titles = json.dumps([[s["n"], s["title"]] for s in stories], ensure_ascii=False).replace("</", "<\\/")
    out = f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light">
<title>Home Credit, đối tác và đối thủ · Market Intelligence</title>
<style>{style}{CSS}</style>
</head>
<body>
<div class="util"><div class="wrap"><span><b>{date}</b></span><span>{len(stories)} tin</span><span class="right">Bản mẫu, AI soạn ngoài hệ thống tự động</span></div></div>
<header class="mast wrap">
  <div class="eyebrow">{mark}Market Intelligence · Home Credit Vietnam</div>
  <h1>Home Credit, đối tác và đối thủ</h1>
  <div class="sub">Tổng hợp từ nguồn công khai. Bấm vào tiêu đề để đọc toàn bài và xem nguồn.</div>
</header>
<nav class="tabs" aria-label="Các mục"><div class="wrap"><a href="#tin">Tin tức</a><a href="#danh-gia">Đánh giá</a></div></nav>
<main class="wrap">
<div class="grid front" id="tin"><div>{lead(by[1])}<div class="grid stories">{"".join(card(by[n], "story") for n in (4, 8, 3))}</div></div>
<aside class="rule-l"><div class="section-h"><h2>Đáng chú ý</h2></div>{card(by[2], "side-card")}{card(by[5], "side-card")}</aside></div>
<section class="more-articles"><div class="section-h"><h2>Thị trường</h2></div><div class="arch-grid">{"".join(card(by[n], "arch") for n in (6, 7))}</div></section>
<section class="review" id="danh-gia"><div class="section-h"><h2>Đánh giá</h2><span id="fb-count"></span></div>
<p class="note">Lựa chọn được lưu trên trình duyệt này. Đánh giá xong, bấm “Sao chép kết quả” để gửi lại.</p>{rows}
<div class="review-foot"><button type="button" class="btn" id="fb-copy">Sao chép kết quả</button><span class="note" id="fb-msg" role="status"></span></div><textarea id="fb-out" aria-label="Kết quả đánh giá" readonly hidden></textarea></section>
</main>
<div class="scrim" id="scrim"></div>
<aside class="drawer" id="drawer" role="dialog" aria-label="Toàn bài" aria-hidden="true"><button class="close" id="drawer-close" type="button">Đóng ✕</button><div id="drawer-body"></div></aside>
{"".join(detail(s) for s in stories)}
<footer><div class="wrap">Bản tin nội bộ, do AI tổng hợp từ các tài liệu công khai. Link gốc nằm trong từng bài.</div></footer>
<script>var PACK={json.dumps(date)},TITLES={titles};{JS}</script>
</body>
</html>
"""
    target = path.with_suffix(".html")
    target.write_text(out, encoding="utf-8")
    return target, stories


if __name__ == "__main__":
    target, stories = build(Path(sys.argv[1]).resolve())
    print(target, len(stories), "stories", target.stat().st_size, "bytes")
