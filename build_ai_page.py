#!/usr/bin/env python3
"""把 data/ai_news.json 渲染成静态页 site/index.html（单文件、无外部依赖）。

用法: python3 build_ai_page.py
"""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data" / "ai_news.json"
SITE = BASE / "docs"
SITE.mkdir(parents=True, exist_ok=True)
OUT = SITE / "index.html"

TZ = timezone(timedelta(hours=8))
E = html.escape


def fmt_price(v) -> str:
    try:
        x = float(v)
    except Exception:
        x = 0.0
    if x <= 0:
        return "免费"
    if x >= 10:
        return f"${x:.0f}"
    if x >= 1:
        return f"${x:.2f}"
    return f"${x:.3f}".rstrip("0").rstrip(".") if x < 1 else f"${x:.2f}"


def fmt_ctx(n) -> str:
    try:
        n = int(n)
    except Exception:
        return "—"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
    if n >= 1000:
        return f"{n // 1000}K"
    return str(n) if n else "—"


def ago(ts) -> str:
    try:
        ts = int(ts)
    except Exception:
        return ""
    delta = int(datetime.now(TZ).timestamp()) - ts
    if delta < 3600:
        return f"{max(delta // 60, 1)} 分钟前"
    if delta < 86400:
        return f"{delta // 3600} 小时前"
    days = delta // 86400
    if days < 30:
        return f"{days} 天前"
    return datetime.fromtimestamp(ts, TZ).strftime("%Y-%m-%d")


def news_time(s: str, fallback: str = "") -> str:
    if not s:
        return fallback
    return s[5:16] if len(s) >= 16 and s.startswith("20") else s


CSS = """
:root{
  --bg:#070a11; --bg2:#0b101a; --panel:#111826; --panel2:#0e1420;
  --line:#1e2a3d; --line2:#182234;
  --text:#e8eef9; --muted:#96a6bd; --dim:#7e8fa7;
  --cyan:#6fe3ff; --violet:#a78bfa; --green:#34d399; --amber:#fbbf24; --pink:#fb7185;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0; color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  background:
    radial-gradient(1100px 520px at 12% -8%, rgba(111,227,255,.10), transparent 60%),
    radial-gradient(900px 480px at 88% 0%, rgba(167,139,250,.10), transparent 62%),
    var(--bg);
  line-height:1.55; font-size:14px;
}
a{color:inherit; text-decoration:none}
a:hover{color:var(--cyan)}
.wrap{max-width:1180px; margin:0 auto; padding:0 20px}
header.top{padding:34px 0 10px}
.brandrow{display:flex; align-items:flex-end; justify-content:space-between; gap:16px; flex-wrap:wrap}
.brand h1{margin:0; font-size:27px; letter-spacing:.5px; font-weight:800}
.brand h1 .dot{color:var(--cyan)}
.brand p{margin:7px 0 0; color:var(--muted); font-size:13px}
.chip-updated{
  display:inline-flex; align-items:center; gap:7px; padding:6px 12px; border:1px solid var(--line);
  border-radius:999px; color:var(--muted); font-size:12px; background:rgba(17,24,38,.7)
}
.chip-updated i{width:6px; height:6px; border-radius:50%; background:var(--green); box-shadow:0 0 10px var(--green); display:inline-block}
nav.tabs{position:sticky; top:0; z-index:20; background:rgba(7,10,17,.82); backdrop-filter:blur(10px); border-bottom:1px solid var(--line2); margin-top:18px}
nav.tabs .inner{display:flex; gap:6px; padding:9px 0; overflow-x:auto; scrollbar-width:none}
nav.tabs .inner::-webkit-scrollbar{display:none}
nav.tabs a{padding:6px 13px; border-radius:999px; color:var(--muted); font-size:13px; white-space:nowrap; border:1px solid transparent}
nav.tabs a:hover{color:var(--text); background:var(--panel); border-color:var(--line)}
nav.tabs a.active{color:#061018; background:var(--cyan); border-color:transparent; font-weight:650}
.stats{display:grid; grid-template-columns:repeat(5,1fr); gap:10px; margin:20px 0 6px}
.stat{background:linear-gradient(180deg,var(--panel),var(--panel2)); border:1px solid var(--line2); border-radius:12px; padding:12px 14px}
.stat b{display:block; font-size:20px; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; color:var(--cyan)}
.stat span{color:var(--dim); font-size:11.5px}
section{padding:30px 0 4px}
.sechead{display:flex; align-items:baseline; justify-content:space-between; gap:12px; flex-wrap:wrap; margin-bottom:14px}
.sechead h2{margin:0; font-size:18px; display:flex; align-items:center; gap:9px}
.sechead h2 .bar{display:inline-block; width:4px; height:17px; border-radius:3px; background:linear-gradient(180deg,var(--cyan),var(--violet))}
.sechead .sub{color:var(--dim); font-size:12px}
.sechead .sub a{color:var(--muted); text-decoration:underline dotted}
.grid3{display:grid; grid-template-columns:repeat(3,1fr); gap:12px}
.filters{display:flex; flex-wrap:wrap; gap:7px; margin:0 0 12px}
.filters button{cursor:pointer; font:inherit; font-size:12px; padding:5px 12px; border-radius:999px; color:var(--muted); background:var(--panel2); border:1px solid var(--line); transition:all .15s}
.filters button:hover{color:var(--text); border-color:#2a3d57}
.filters button.on{color:#061018; background:var(--cyan); border-color:transparent; font-weight:650}
.srcs{display:inline-flex; align-items:center; gap:5px}
.chip.srcdot{font-size:10px; color:#9db2cc; background:#0b111c}
.grid2{display:grid; grid-template-columns:repeat(2,1fr); gap:12px}
.card{
  background:linear-gradient(180deg,var(--panel),var(--panel2)); border:1px solid var(--line2); border-radius:14px;
  padding:14px 15px; transition:border-color .15s, transform .15s;
  min-width:0; display:flex; flex-direction:column;
}
.card:hover{border-color:#2a3d57; transform:translateY(-1px)}
.card .top{display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:6px}
.chip{display:inline-block; padding:2px 8px; border-radius:6px; font-size:11px; border:1px solid var(--line); color:var(--muted); background:#0c1320}
.chip.new{color:#06210f; background:var(--green); border-color:transparent; font-weight:700}
.chip.prov{color:var(--cyan); border-color:rgba(111,227,255,.28); background:rgba(111,227,255,.07)}
.chip.src{color:var(--violet); border-color:rgba(167,139,250,.3); background:rgba(167,139,250,.08)}
.modelname{font-size:15px; font-weight:700; line-height:1.35; margin:0 0 5px; overflow-wrap:anywhere}
.desc{color:var(--muted); font-size:12.5px; margin:0; display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden}
.meta{display:flex; flex-wrap:wrap; gap:6px 10px; margin-top:auto; padding-top:10px; color:#93a3b8; font-size:11.5px; font-variant-numeric:tabular-nums}
.meta span{white-space:nowrap}
.meta span+span::before{content:"·"; margin-right:6px; color:#465874}
.meta b{color:#e2ebf8; font-weight:650}
.dates{color:#96a6bd; font-size:11.5px; white-space:nowrap}
/* leaderboard */
.lb{background:linear-gradient(180deg,var(--panel),var(--panel2)); border:1px solid var(--line2); border-radius:14px; overflow:hidden}
.lbrow{display:grid; grid-template-columns:34px minmax(190px,1.6fr) minmax(120px,1.2fr) 86px 76px 64px; align-items:center; gap:10px; padding:9px 14px; border-bottom:1px solid var(--line2); font-size:12.5px}
.lbrow:last-child{border-bottom:none}
.lbrow.head{color:var(--dim); font-size:11px; padding:8px 14px; background:#0b1120}
.lbrank{color:var(--dim); font-family:ui-monospace,Menlo,monospace}
.lbrow:nth-child(-n+4) .lbrank{color:var(--amber); font-weight:700}
.lbname{font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap}
.lbscore{display:flex; align-items:center; gap:8px}
.lbbar{height:6px; border-radius:4px; background:linear-gradient(90deg,var(--violet),var(--cyan)); min-width:4px}
.lbscore b{font-family:ui-monospace,Menlo,monospace; color:var(--cyan)}
.lbcost,.lbtime,.lbctx{color:var(--muted); font-variant-numeric:tabular-nums; white-space:nowrap}
/* papers */
.paper{padding:13px 15px}
.paper .ptitle{font-size:14.5px; font-weight:650; margin:0 0 6px; line-height:1.42; min-height:2.85em; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden}
.paper .psum{color:var(--muted); font-size:12.3px; margin:0; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden}
/* news */
.news{background:linear-gradient(180deg,var(--panel),var(--panel2)); border:1px solid var(--line2); border-radius:14px; padding:4px 0}
.nrow{display:grid; grid-template-columns:74px 78px 1fr; gap:12px; align-items:baseline; padding:9px 16px; border-bottom:1px solid var(--line2); font-size:13px}
.nrow:last-child{border-bottom:none}
.nrow .t{color:var(--dim); font-size:11.5px; font-variant-numeric:tabular-nums}
.nrow .s{font-size:11px}
footer{margin-top:36px; padding:22px 0 40px; border-top:1px solid var(--line2); color:var(--dim); font-size:11.5px}
footer a{color:var(--muted)}
@media (max-width:980px){
  .grid3{grid-template-columns:repeat(2,1fr)}
  .stats{grid-template-columns:repeat(3,1fr)}
  .lbrow{grid-template-columns:28px minmax(150px,1.5fr) minmax(100px,1fr) 74px; }
  .lbtime,.lbctx,.lbrow.head .lbtime,.lbrow.head .lbctx{display:none}
}
@media (max-width:640px){
  .wrap{padding:0 14px}
  .grid3,.grid2{grid-template-columns:1fr}
  .stats{grid-template-columns:repeat(2,1fr)}
  .brand h1{font-size:22px}
  .nrow{grid-template-columns:66px 1fr}
  .nrow .s{display:none}
}
"""

JS = """
document.querySelectorAll('[data-ts]').forEach(function(el){
  var ts=parseInt(el.getAttribute('data-ts'),10); if(!ts) return;
  var d=Math.floor((Date.now()/1000)-ts);
  var t;
  if(d<3600) t=Math.max(Math.floor(d/60),1)+' 分钟前';
  else if(d<86400) t=Math.floor(d/3600)+' 小时前';
  else if(d<86400*30) t=Math.floor(d/86400)+' 天前';
  else { var dt=new Date(ts*1000); t=dt.getFullYear()+'-'+String(dt.getMonth()+1).padStart(2,'0')+'-'+String(dt.getDate()).padStart(2,'0'); }
  el.textContent=t;
});
(function(){
  var links=[].slice.call(document.querySelectorAll('nav.tabs a'));
  var secs=links.map(function(a){return document.querySelector(a.getAttribute('href'));});
  function upd(){
    var y=window.scrollY+130, cur=0;
    secs.forEach(function(s,i){ if(s && s.offsetTop<=y) cur=i; });
    links.forEach(function(a,i){ a.classList.toggle('active', i===cur); });
  }
  window.addEventListener('scroll', upd, {passive:true});
  window.addEventListener('resize', upd);
  upd();
})();
(function(){
  var btns=[].slice.call(document.querySelectorAll('#modelFilters button'));
  var cards=[].slice.call(document.querySelectorAll('#modelGrid .card'));
  btns.forEach(function(b){ b.addEventListener('click', function(){
    btns.forEach(function(x){ x.classList.toggle('on', x===b); });
    var f=b.getAttribute('data-f');
    cards.forEach(function(c){ c.style.display=(f==='all'||c.getAttribute('data-src')===f)?'':'none'; });
  }); });
})();
"""


def _norm_model_name(n: str) -> str:
    n = re.sub(r"\(.*?\)", "", (n or "").split(":", 1)[-1]).split("/")[-1]
    n = re.sub(r"(thinking|latest|preview)", "", n, flags=re.I)
    return re.sub(r"[^a-z0-9]+", "", n.lower())


HF_PIPE = {
    "text-generation": "文本生成", "image-text-to-text": "图文理解", "text-to-image": "文生图",
    "text-to-video": "文生视频", "image-to-text": "图像理解", "automatic-speech-recognition": "语音识别",
    "text-to-speech": "语音合成", "feature-extraction": "特征提取", "sentence-similarity": "向量相似度",
    "any-to-any": "多模态", "image-generation": "图像生成", "video-generation": "视频生成",
}


def render_models(models, hf_models, official, modelsdev, now_ts):
    cards, seen = [], set()

    # 1) OpenRouter 上架
    for m in models:
        created = int(m.get("created") or 0)
        new = now_ts - created < 48 * 3600
        badge = '<span class="chip new">新</span>' if new else f'<span class="dates">{E(m.get("date",""))}</span>'
        ctx = fmt_ctx(m.get("context"))
        pin, pout = fmt_price(m.get("price_in")), fmt_price(m.get("price_out"))
        try:
            if float(m.get("price_in") or 0) == 0 and float(m.get("price_out") or 0) == 0 and ":free" not in (m.get("id") or ""):
                pin = pout = "另计"
        except Exception:
            pass
        desc = (m.get("desc_zh") or m.get("desc") or "").strip()
        desc_html = f'<p class="desc">{E(desc)}</p>' if desc else ""
        cards.append(("or", f'''<a class="card" data-src="or" href="{E(m.get("url","#"))}" target="_blank" rel="noopener">
  <div class="top"><span class="chip prov">{E(m.get("provider",""))}</span><span class="srcs"><span class="chip srcdot">OpenRouter</span>{badge}</span></div>
  <div class="modelname">{E(m.get("name",""))}</div>
  {desc_html}
  <div class="meta"><span>上下文 <b>{E(ctx)}</b></span><span>输入 <b>{E(pin)}</b></span><span>输出 <b>{E(pout)}</b></span></div>
</a>'''))
        seen.add(_norm_model_name(m.get("name", "")))

    # 2) Hugging Face 热门开源模型
    for m in hf_models:
        short = (m.get("name") or m.get("id") or "").split("/")[-1]
        key = _norm_model_name(short)
        if not key or key in seen:
            continue
        created = m.get("created") or ""
        if "T" in created and now_ts - int(datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()) > 14 * 86400:
            continue
        seen.add(key)
        new = bool(created) and (now_ts - int(datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()) < 48 * 3600) if "T" in created else False
        badge = '<span class="chip new">新</span>' if new else f'<span class="dates">{E(created[:10] if created else "")}</span>'
        pipe = HF_PIPE.get(m.get("pipeline") or "", "")
        likes = m.get("likes") or 0
        dl = m.get("downloads") or 0
        pipe_html = f'<p class="desc">{E(pipe)} · 开源权重</p>' if pipe else ""
        cards.append(("hf", f'''<a class="card" data-src="hf" href="{E(m.get("url","#"))}" target="_blank" rel="noopener">
  <div class="top"><span class="chip prov">{E(m.get("author","huggingface"))}</span><span class="srcs"><span class="chip srcdot">Hugging Face</span>{badge}</span></div>
  <div class="modelname">{E(short)}</div>
  {pipe_html}
  <div class="meta"><span>点赞 <b>{likes}</b></span><span>下载 <b>{dl:,}</b></span></div>
</a>'''))

    # 3) models.dev 新模型目录
    for m in modelsdev:
        nm = m.get("name") or ""
        key = _norm_model_name(nm)
        if not key or key in seen:
            continue
        seen.add(key)
        created = int(m.get("created") or 0)
        new = now_ts - created < 48 * 3600
        badge = '<span class="chip new">新</span>' if new else f'<span class="dates">{E(m.get("date",""))}</span>'
        ctx = fmt_ctx(m.get("context"))
        pi, po = float(m.get("price_in") or 0), float(m.get("price_out") or 0)
        if pi > 0 or po > 0:
            pin, pout = fmt_price(pi), fmt_price(po)
        else:
            pin = pout = "未标"
        desc = (m.get("desc_zh") or m.get("desc") or "").strip()
        desc_html = f'<p class="desc">{E(desc)}</p>' if desc else ""
        cards.append(("md", f'''<a class="card" data-src="md" href="{E(m.get("url","#"))}" target="_blank" rel="noopener">
  <div class="top"><span class="chip prov">{E(m.get("provider",""))}</span><span class="srcs"><span class="chip srcdot">models.dev</span>{badge}</span></div>
  <div class="modelname">{E(nm)}</div>
  {desc_html}
  <div class="meta"><span>上下文 <b>{E(ctx)}</b></span><span>输入 <b>{E(pin)}</b></span><span>输出 <b>{E(pout)}</b></span></div>
</a>'''))

    # 4) 官方博客发布
    for m in official:
        cards.append(("official", f'''<a class="card" data-src="official" href="{E(m.get("url","#"))}" target="_blank" rel="noopener">
  <div class="top"><span class="chip prov">{E(m.get("source",""))}</span><span class="srcs"><span class="chip srcdot">官方公告</span><span class="dates">{E(m.get("date",""))}</span></span></div>
  <div class="modelname">{E(m.get("title_zh") or m.get("title",""))}</div>
  <div class="meta"><span>官方博客</span></div>
</a>'''))

    return "\n".join(h for _, h in cards)


def render_lb(rows, src_url="https://artificialanalysis.ai/leaderboards/models"):
    if not rows:
        return '<div class="card">榜单暂时抓不到，稍后自动重试。</div>'
    mx = max([r["score"] for r in rows] or [1])
    out = ['<div class="lb">',
           '<div class="lbrow head"><span>#</span><span>模型</span><span>智能指数</span><span class="lbcost">每任务成本</span><span class="lbtime">耗时(分)</span><span class="lbctx">上下文</span></div>']
    for i, r in enumerate(rows, 1):
        w = max(int(r["score"] / mx * 100), 4)
        out.append(
            f'<div class="lbrow"><span class="lbrank">{i:02d}</span>'
            f'<span class="lbname" title="{E(r["name"])}">{E(r["name"])}</span>'
            f'<span class="lbscore"><span class="lbbar" style="width:{w*0.55:.0f}px"></span><b>{r["score"]:.0f}</b></span>'
            f'<span class="lbcost">{E(str(r.get("cost","")))}</span>'
            f'<span class="lbtime">{E(str(r.get("time","")))}</span>'
            f'<span class="lbctx">{E(str(r.get("context","")))}</span></div>'
        )
    out.append("</div>")
    return "\n".join(out)


def render_papers(papers):
    out = []
    for p in papers:
        out.append(
            f'''<a class="card paper" href="{E(p.get("url","#"))}" target="_blank" rel="noopener">
  <div class="ptitle">{E(p.get("title_zh") or p.get("title",""))}</div>
  <p class="psum">{E(p.get("summary_zh") or p.get("summary",""))}</p>
  <div class="meta"><span>{E((p.get("published") or "")[:10])}</span><span>HF 每日论文</span></div>
</a>'''
        )
    return "\n".join(out)


def render_repos(repos):
    out = []
    for r in repos:
        star = r.get("stars_week") or (f'{r.get("total_stars",0)} ★' if r.get("total_stars") else "")
        lang = f'<span class="chip">{E(r.get("lang",""))}</span>' if r.get("lang") else ""
        out.append(
            f'''<a class="card" href="{E(r.get("url","#"))}" target="_blank" rel="noopener">
  <div class="top"><span class="chip prov">{E(r.get("repo",""))}</span>{lang}</div>
  <p class="desc" style="-webkit-line-clamp:3">{E(r.get("desc_zh") or r.get("desc","") or "（无简介）")}</p>
  <div class="meta"><span>{E(star)}</span><span>GitHub 周榜</span></div>
</a>'''
        )
    return "\n".join(out)


def render_news(items):
    out = ['<div class="news">']
    for n in items:
        out.append(
            f'<div class="nrow"><span class="t">{E(news_time(n.get("time","")))}</span>'
            f'<span class="s"><span class="chip src">{E(n.get("source",""))}</span></span>'
            f'<a class="nt" href="{E(n.get("url","#"))}" target="_blank" rel="noopener" title="{E(n.get("title",""))}">{E(n.get("title_zh") or n.get("title",""))}</a></div>'
        )
    out.append("</div>")
    return "\n".join(out)


SNAPSHOT = BASE / "data" / "snapshot.json"
FREE_OFFERS = BASE / "data" / "free_offers.json"


def _all_priced(models, modelsdev):
    """去重后的带价模型：同名只留最便宜的一条。"""
    best = {}
    for m in list(models) + list(modelsdev):
        try:
            pi, po = float(m.get("price_in") or 0), float(m.get("price_out") or 0)
        except Exception:
            continue
        if pi <= 0 and po <= 0:
            continue
        key = _norm_model_name(m.get("name", ""))
        if not key:
            continue
        cur = best.get(key)
        if cur is None or (pi + po) < (cur[1] + cur[2]):
            best[key] = (m, pi, po)
    return best


def render_changes(models, modelsdev, lb, now_ts, updated=""):
    """和上次构建的快照对比：新模型、价格变化、榜单变化。"""
    priced = _all_priced(models, modelsdev)
    cur = {k: [v[1], v[2], v[0].get("name", "")] for k, v in priced.items()}
    cur_lb = {r["name"]: r["score"] for r in lb}
    prev = {}
    if SNAPSHOT.is_file():
        try:
            prev = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    if prev.get("updated") == updated and prev.get("items") is not None:
        items = prev["items"]
        rows = "".join(f'<div class="nrow"><span class="nt">{it}</span></div>' for it in items[:12])
        if not items:
            return '<div class="news"><div class="nrow"><span class="nt">自上次更新以来没有新模型、价格或榜单变化。</span></div></div>'
        return f'<div class="news">{rows}</div>'
    items = []
    if prev.get("models"):
        for k, (pi, po, name) in cur.items():
            if k not in prev["models"]:
                items.append(f'新模型 <b>{E(name)}</b>，输入 {fmt_price(pi)} / 输出 {fmt_price(po)}')
            else:
                ppi, ppo = prev["models"][k][0], prev["models"][k][1]
                if (ppi, ppo) != (pi, po):
                    items.append(f'<b>{E(name)}</b> 价格变化：{fmt_price(ppi)}/{fmt_price(ppo)} → {fmt_price(pi)}/{fmt_price(po)}')
        for name, score in cur_lb.items():
            old = (prev.get("lb") or {}).get(name)
            if old is not None and old != score:
                items.append(f'榜单 <b>{E(name)}</b> 智能指数 {old:.0f} → {score:.0f}')
    else:
        recent = [m for m in list(models) + list(modelsdev)
                  if now_ts - int(m.get("created") or 0) < 72 * 3600]
        for m in recent[:6]:
            items.append(f'近三天新模型 <b>{E(m.get("name",""))}</b>（{E(m.get("date",""))}）')
    SNAPSHOT.write_text(json.dumps({"models": cur, "lb": cur_lb, "updated": updated, "items": items}, ensure_ascii=False), encoding="utf-8")
    if not items:
        return '<div class="news"><div class="nrow"><span class="nt">自上次更新以来没有新模型、价格或榜单变化。</span></div></div>'
    rows = "".join(f'<div class="nrow"><span class="nt">{it}</span></div>' for it in items[:12])
    return f'<div class="news">{rows}</div>'


def render_value(models, modelsdev):
    """性价比：按输入+输出总价从低到高，上下文至少 128K。"""
    rows = []
    for m, pi, po in _all_priced(models, modelsdev).values():
        try:
            ctx = int(m.get("context") or 0)
        except Exception:
            ctx = 0
        if ctx and ctx < 128_000:
            continue
        rows.append((pi + po, m, pi, po))
    rows.sort(key=lambda x: x[0])
    out = []
    for _, m, pi, po in rows[:8]:
        out.append(f'''<a class="card" href="{E(m.get("url","#"))}" target="_blank" rel="noopener">
  <div class="modelname">{E(m.get("name",""))}</div>
  <div class="meta"><span>上下文 <b>{E(fmt_ctx(m.get("context")))}</b></span><span>输入 <b>{fmt_price(pi)}</b></span><span>输出 <b>{fmt_price(po)}</b></span></div>
</a>''')
    return "\n".join(out)


def render_free(now):
    if not FREE_OFFERS.is_file():
        return ""
    try:
        offers = json.loads(FREE_OFFERS.read_text(encoding="utf-8"))
    except Exception:
        return ""
    out = []
    for o in offers:
        try:
            ends = datetime.fromisoformat(o["ends"]).replace(tzinfo=TZ)
        except Exception:
            continue
        days = (ends.date() - now.date()).days
        if days < 0:
            continue
        left = "今天截止" if days == 0 else f"还剩 {days} 天"
        out.append(f'''<a class="card" href="{E(o.get("url","#"))}" target="_blank" rel="noopener">
  <div class="top"><span class="chip prov">{E(o.get("name",""))}</span><span class="chip new">{left}</span></div>
  <p class="desc" style="-webkit-line-clamp:3">{E(o.get("detail",""))}</p>
  <div class="meta"><span>截止 {E(o.get("ends",""))}</span></div>
</a>''')
    return "\n".join(out)


def main():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    now = datetime.now(TZ)
    now_ts = int(now.timestamp())
    updated = d.get("updated", now.strftime("%Y-%m-%d %H:%M"))
    models = d.get("models") or []
    hf_models = d.get("hf_models") or []
    official = d.get("official") or []
    modelsdev = d.get("modelsdev") or []
    papers = d.get("papers") or []
    lb = d.get("leaderboard") or []
    repos = d.get("repos") or []
    news = d.get("news") or []

    html_doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI 前沿雷达 · 今日变化 / 免费额度 / 性价比 / 新模型</title>
<meta name="description" content="AI 前沿资讯聚合：新模型发布、AI 技术论文、评测排行、热门开源项目与快讯。">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header class="top">
  <div class="brandrow">
    <div class="brand">
      <h1>AI 前沿雷达<span class="dot">.</span></h1>
      <p>今日变化 · 免费额度 · 性价比模型 · 新模型发布 · 快讯 — 自动抓取公开来源，每天两次更新</p>
    </div>
    <div class="chip-updated"><i></i>更新于 {E(updated)}</div>
  </div>
</header>
<nav class="tabs"><div class="inner">
  <a href="#changes">今日变化</a><a href="#free">免费额度</a><a href="#value">性价比</a><a href="#models">新模型</a><a href="#leaderboard">评测排行</a><a href="#news">快讯</a>
</div></nav>

<div class="stats">
  <div class="stat"><b>{len(models) + len(modelsdev) + len(hf_models)}</b><span>多源新模型</span></div>
  <div class="stat"><b>{len(lb)}</b><span>榜单条目</span></div>
  <div class="stat"><b>{len(repos)}</b><span>本周热门项目</span></div>
  <div class="stat"><b>{len(news)}</b><span>条快讯</span></div>
</div>

<section id="changes">
  <div class="sechead"><h2><span class="bar"></span>今日变化</h2><span class="sub">与上次更新对比：新模型 · 价格变化 · 榜单变化</span></div>
  {render_changes(models, modelsdev, lb, now_ts, updated)}
</section>

<section id="free">
  <div class="sechead"><h2><span class="bar"></span>免费额度雷达</h2><span class="sub">正在进行的免费活动，过期自动下线</span></div>
  <div class="grid2">
{render_free(now)}
  </div>
</section>

<section id="value">
  <div class="sechead"><h2><span class="bar"></span>性价比模型</h2><span class="sub">上下文 ≥128K，按输入+输出总价从低到高（美元/百万 token）</span></div>
  <div class="grid2">
{render_value(models, modelsdev)}
  </div>
</section>

<section id="models">
  <div class="sechead"><h2><span class="bar"></span>新模型发布</h2><span class="sub"><a href="https://openrouter.ai/models" target="_blank" rel="noopener">OpenRouter ↗</a> · <a href="https://huggingface.co/models?sort=trending" target="_blank" rel="noopener">Hugging Face ↗</a> · <a href="https://models.dev" target="_blank" rel="noopener">models.dev ↗</a> · <a href="https://deepmind.google/blog/" target="_blank" rel="noopener">官方博客 ↗</a></span></div>
  <div class="filters" id="modelFilters">
    <button class="on" data-f="all">全部</button><button data-f="or">OpenRouter</button><button data-f="hf">Hugging Face</button><button data-f="md">models.dev</button><button data-f="official">官方公告</button>
  </div>
  <div class="grid3" id="modelGrid">
{render_models(models, hf_models, official, modelsdev, now_ts)}
  </div>
</section>

<section id="leaderboard">
  <div class="sechead"><h2><span class="bar"></span>评测排行</h2><span class="sub">Artificial Analysis 智能指数前 {len(lb)} 名 · <a href="https://artificialanalysis.ai/leaderboards/models" target="_blank" rel="noopener">来源 ↗</a></span></div>
  {render_lb(lb)}
</section>


<section id="repos">
  <div class="sechead"><h2><span class="bar"></span>热门 AI 项目</h2><span class="sub">GitHub Trending 周榜 · <a href="https://github.com/trending?since=weekly" target="_blank" rel="noopener">来源 ↗</a></span></div>
  <div class="grid2">
{render_repos(repos)}
  </div>
</section>

<section id="news">
  <div class="sechead"><h2><span class="bar"></span>快讯</h2><span class="sub">量子位 · OpenAI · DeepMind</span></div>
  {render_news(news)}
</section>

<footer>
  <div>数据为脚本自动抓取（OpenRouter、Hugging Face、Artificial Analysis、GitHub Trending、量子位、OpenAI News、Google DeepMind Blog），价格与榜单以各原始页面为准。</div>
</footer>
</div>
<script>{JS}</script>
</body>
</html>
"""
    OUT.write_text(html_doc, encoding="utf-8")
    print("built", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
