#!/usr/bin/env python3
"""AI 前沿资讯数据抓取。

数据源（全部公开、免登录）：
- OpenRouter /v1/models：最新上架的模型（created 时间戳）
- Hugging Face daily_papers：当日热门论文
- Artificial Analysis leaderboards/models：智能指数排行（服务端渲染 table）
- GitHub Trending（weekly）：本周热门项目，按 AI 关键词筛选
- 量子位 RSS、OpenAI News RSS、Google DeepMind Blog RSS：新闻快讯

每个源单独 try/except，一个挂了不影响其他；结果写到 data/ai_news.json。
用法: python3 fetch_ai_news.py
"""
from __future__ import annotations

import hashlib
import html
import html.parser
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
DATA.mkdir(parents=True, exist_ok=True)
OUT = DATA / "ai_news.json"

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TZ = timezone(timedelta(hours=8))
NOW = datetime.now(TZ)


def curl(url: str, timeout: int = 30) -> bytes:
    p = subprocess.run(
        ["curl", "-sSL", "--max-time", str(timeout), "-A", UA, url],
        capture_output=True,
        timeout=timeout + 10,
    )
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError(f"curl failed rc={p.returncode} for {url}: {p.stderr[:120]!r}")
    return p.stdout


def strip_tags(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse_rss(xml_text: str):
    """极简 RSS 解析：返回 [{title, link, pubDate, description}]。"""
    items = []
    for block in re.findall(r"<item\b.*?</item>", xml_text, flags=re.S | re.I):
        def pick(tag):
            m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", block, flags=re.S | re.I)
            if not m:
                return ""
            raw = m.group(1).strip()
            c = re.search(r"<!\[CDATA\[(.*?)\]\]>", raw, flags=re.S)
            return html.unescape(c.group(1) if c else raw).strip()

        items.append(
            {
                "title": strip_tags(pick("title")),
                "link": pick("link"),
                "pubDate": pick("pubDate") or pick("published") or pick("updated"),
                "description": strip_tags(pick("description") or pick("summary"))[:300],
            }
        )
    return items


def parse_date(s: str):
    """尽量解析 RSS 的 RFC822 / ISO 时间，返回 aware datetime。"""
    if not s:
        return None
    s = s.strip()
    for fmt in (
        "%a, %d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S %Z",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d %H:%M:%S",
    ):
        try:
            d = datetime.strptime(s.replace("GMT", "+0000"), fmt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def iso_local(d) -> str:
    if not d:
        return ""
    return d.astimezone(TZ).strftime("%Y-%m-%d %H:%M")


# ---------- 1. OpenRouter 新模型 ----------
def _clean_desc(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s or "")
    s = re.sub(r"https?://\S+", "", s)
    s = s.replace("**", "").replace("__", "")
    return re.sub(r"\s+", " ", s).strip()


def _clean_name(n: str) -> str:
    n = (n or "").strip()
    if ":" in n:
        p, rest = n.split(":", 1)
        if rest.strip().lower().startswith(p.strip().lower()):
            n = rest.strip()
    return n

def fetch_models():
    raw = json.loads(curl("https://openrouter.ai/api/v1/models") or b"{}")
    data = raw.get("data") or []
    out = []
    for m in data:
        mid = m.get("id", "")
        if mid.startswith("openrouter/") or not m.get("created"):
            continue
        try:
            created = datetime.fromtimestamp(int(m["created"]), tz=timezone.utc)
        except Exception:
            continue
        if created < NOW - timedelta(days=45):
            continue
        pricing = m.get("pricing") or {}

        def per_million(v):
            try:
                x = float(v)
                return round(x * 1_000_000, 4) if x else 0.0
            except Exception:
                return 0.0

        out.append(
            {
                "id": mid,
                "name": _clean_name(m.get("name") or mid),
                "provider": mid.split("/")[0],
                "created": int(m["created"]),
                "date": created.astimezone(TZ).strftime("%Y-%m-%d"),
                "context": m.get("context_length") or 0,
                "price_in": per_million(pricing.get("prompt")),
                "price_out": per_million(pricing.get("completion")),
                "desc": _clean_desc(m.get("description") or "")[:220],
                "url": f"https://openrouter.ai/{mid}",
            }
        )
    out.sort(key=lambda x: -x["created"])

    def norm(name: str) -> str:
        n = re.sub(r"\(.*?\)", "", (name or "").split(":", 1)[-1]).lower()
        return re.sub(r"[^a-z0-9]+", "", n)

    # 同一天/同系列可能有 free/TEE/(batch) 变体，保留前 12 条，同一系列只留最靠前的一条
    dedup, seen = [], set()
    for x in out:
        key = norm(x["name"])
        if key in seen:
            continue
        seen.add(key)
        dedup.append(x)
    return dedup[:12]


# ---------- 1b. Hugging Face 热门开源模型 ----------
NOISE_RE = re.compile(r"uncensor|abliterat|nsfw|roleplay|gguf|awq|gptq|-mlx|onnx|openvino|4bit|8bit|int4|int8", re.I)


def fetch_hf_models():
    raw = json.loads(curl("https://huggingface.co/api/models?sort=trendingScore&direction=-1&limit=14") or b"[]")
    out = []
    for m in raw[:14]:
        mid = m.get("id") or ""
        if NOISE_RE.search(mid):
            continue
        created = m.get("createdAt") or ""
        out.append({
            "id": mid,
            "name": mid,
            "author": mid.split("/")[0] if "/" in mid else "",
            "likes": m.get("likes") or 0,
            "downloads": m.get("downloads") or 0,
            "pipeline": m.get("pipeline_tag") or "",
            "created": created,
            "date": created[:10],
            "url": f"https://huggingface.co/{mid}",
        })
        if len(out) >= 10:
            break
    return out


# ---------- 1c. 官方博客发布（OpenAI / DeepMind） ----------
OFFICIAL_RE = re.compile(
    r"introduc|launch|releas|announc|unveil|preview|available|new model|open[- ]?sourc|"
    r"gpt|gemini|veo|lyria|imagen|codex|sora|o[0-9]\b|flash|pro\b",
    re.I,
)


def fetch_official():
    out = []
    feeds = [
        ("OpenAI", "https://openai.com/news/rss.xml", 35),
        ("DeepMind", "https://deepmind.google/blog/rss.xml", 20),
    ]
    for name, url, to in feeds:
        try:
            text = curl(url, timeout=to).decode("utf-8", "ignore")
            picked = 0
            for it in parse_rss(text):
                if not OFFICIAL_RE.search(it["title"]):
                    continue
                d = parse_date(it["pubDate"])
                out.append({
                    "source": name,
                    "title": it["title"],
                    "date": d.astimezone(TZ).strftime("%Y-%m-%d") if d else "",
                    "time": iso_local(d),
                    "url": it["link"],
                })
                picked += 1
                if picked >= 3:
                    break
        except Exception as e:
            print(f"[warn] official {name}: {e}", file=sys.stderr)
    out.sort(key=lambda x: x.get("time") or "", reverse=True)
    return out[:6]


# ---------- 1d. models.dev 新模型目录 ----------
def fetch_modelsdev():
    raw = json.loads(curl("https://models.dev/api.json", timeout=40) or b"{}")
    cutoff = (NOW - timedelta(days=45)).strftime("%Y-%m-%d")
    seen, out = set(), []
    for pname, prov in raw.items():
        if not isinstance(prov, dict):
            continue
        for mid, m in (prov.get("models") or {}).items():
            rd = m.get("release_date") or ""
            if not rd or rd < cutoff:
                continue
            nm = m.get("name") or mid
            if NOISE_RE.search(nm) or NOISE_RE.search(mid):
                continue
            key = re.sub(r"[^a-z0-9]+", "", nm.lower())
            if key in seen:
                continue
            seen.add(key)
            lim = m.get("limit") or {}
            cost = m.get("cost") or {}
            try:
                pin = round(float(cost.get("input") or 0), 4) if isinstance(cost, dict) else 0.0
                pout = round(float(cost.get("output") or 0), 4) if isinstance(cost, dict) else 0.0
            except Exception:
                pin = pout = 0.0
            out.append({
                "id": mid,
                "name": m.get("name") or mid,
                "provider": pname,
                "date": rd,
                "created": int(datetime.strptime(rd + " 12:00", "%Y-%m-%d %H:%M").replace(tzinfo=TZ).timestamp()),
                "context": lim.get("context") or 0,
                "price_in": pin,
                "price_out": pout,
                "desc": (m.get("description") or "").strip()[:220],
                "url": f"https://models.dev/models/{m.get('id') or mid}",
                "source": "models.dev",
            })
    out.sort(key=lambda x: (-x["created"], x["name"]))
    return out[:10]


# ---------- 2. HF 每日论文 ----------
def fetch_papers():
    raw = json.loads(curl("https://huggingface.co/api/daily_papers?limit=10") or b"[]")
    out = []
    for it in raw[:10]:
        paper = it.get("paper") or {}
        pid = paper.get("id") or it.get("id") or ""
        upvotes = paper.get("upvotes") or it.get("upvotes") or 0
        out.append(
            {
                "title": it.get("title") or paper.get("title") or "",
                "summary": strip_tags(it.get("summary") or "")[:260],
                "published": it.get("publishedAt") or "",
                "upvotes": upvotes,
                "thumbnail": it.get("thumbnail") or "",
                "url": f"https://huggingface.co/papers/{pid}" if pid else (it.get("url") or ""),
            }
        )
    return out


# ---------- 3. Artificial Analysis 排行 ----------
class TableParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_table = False
        self.in_cell = False
        self.buf = ""
        self.rows = []
        self.cur = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.in_table = True
        if self.in_table and tag == "tr":
            self.cur = []
        if self.in_table and tag in ("td", "th"):
            self.in_cell = True
            self.buf = ""

    def handle_endtag(self, tag):
        if tag == "table":
            self.in_table = False
        if self.in_table and tag in ("td", "th") and self.in_cell:
            self.in_cell = False
            self.cur.append(re.sub(r"\s+", " ", self.buf).strip())
        if self.in_table and tag == "tr" and self.cur is not None:
            self.rows.append(self.cur)
            self.cur = None

    def handle_data(self, d):
        if self.in_cell:
            self.buf += d


def fetch_leaderboard():
    page = curl("https://artificialanalysis.ai/leaderboards/models", timeout=35).decode("utf-8", "ignore")
    p = TableParser()
    p.feed(page)
    rows = []
    for r in p.rows:
        if len(r) < 6:
            continue
        # 数据行：模型名、智能指数(纯数字)、每任务成本($x)、每任务时间、首字延迟、上下文
        if not re.fullmatch(r"\d+(\.\d+)?", r[1].strip() or ""):
            continue
        rows.append(
            {
                "name": r[0],
                "score": float(r[1]),
                "cost": r[2],
                "time": r[3],
                "latency": r[4],
                "context": r[5],
            }
        )
        if len(rows) >= 12:
            break
    if not rows:
        raise RuntimeError("leaderboard parse returned 0 rows")
    return rows


# ---------- 4. GitHub Trending ----------
AI_KW = [
    "ai", "llm", "gpt", "claude", "agent", "agentic", "model", "diffusion", "rag", "mcp",
    "transformer", "neural", "openai", "deepseek", "qwen", "gemini", "copilot", "tts",
    "vision", "vlm", "embedding", "chatbot", "prompt", "inference", "machine learning",
    "deep learning", "langchain", "fine-tun", "vector", "llama", "ai coding", "coding agent",
]


def looks_ai(text: str) -> bool:
    low = (text or "").lower()
    for k in AI_KW:
        if len(k) <= 3:
            if re.search(rf"\b{re.escape(k)}\b", low):
                return True
        elif k in low:
            return True
    return False


def fetch_trending():
    page = curl("https://github.com/trending?since=weekly", timeout=30).decode("utf-8", "ignore")
    arts = re.findall(r'<article class="Box-row".*?</article>', page, flags=re.S)
    items = []
    for a in arts:
        m = re.search(r'<h2[^>]*>.*?<a[^>]*href="/([^/"]+/[^"/"]+)"', a, flags=re.S)
        if not m:
            continue
        repo = m.group(1)
        d = re.search(r'<p[^>]*class="[^"]*col-9[^"]*"[^>]*>(.*?)</p>', a, flags=re.S)
        desc = strip_tags(d.group(1)) if d else ""
        lang = ""
        lm = re.search(r'itemprop="programmingLanguage">([^<]+)<', a)
        if lm:
            lang = lm.group(1).strip()
        stars_week = ""
        sm = re.search(r'float-sm-right[^>]*>(.*?)</span>', a, flags=re.S)
        if sm:
            stars_week = strip_tags(sm.group(1))
        items.append(
            {
                "repo": repo,
                "url": f"https://github.com/{repo}",
                "desc": desc,
                "lang": lang,
                "stars_week": stars_week,
                "ai": looks_ai(repo + " " + desc + " " + lang),
            }
        )
    picked = [x for x in items if x["ai"]][:8]
    if len(picked) < 5:
        # 触发兜底：用 GitHub Search API 找近 60 天新起的高星 AI 项目
        since = (NOW - timedelta(days=60)).strftime("%Y-%m-%d")
        q = f"topic:llm created:>{since} stars:>300"
        raw = json.loads(curl(f"https://api.github.com/search/repositories?q={q.replace(' ', '+')}&sort=stars&order=desc&per_page=8") or b"{}")
        for r in raw.get("items", []):
            picked.append(
                {
                    "repo": r.get("full_name", ""),
                    "url": r.get("html_url", ""),
                    "desc": r.get("description") or "",
                    "lang": r.get("language") or "",
                    "stars_week": "",
                    "total_stars": r.get("stargazers_count", 0),
                }
            )
    for x in picked:
        x.pop("ai", None)
    return picked


# ---------- 翻译（免费模型，缓存复用） ----------
ZH_CACHE = DATA / "zh_cache.json"
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def _has_cjk(s: str) -> bool:
    return len(CJK_RE.findall(s or "")) >= 2


def _needs_zh(s: str) -> bool:
    # 中英混排且英文占大头（如 GitHub 仓库简介夹一句中文）也要翻译，
    # 不能因为含几个汉字就当作已是中文。
    cjk = len(CJK_RE.findall(s or ""))
    lat = len(re.findall(r"[A-Za-z]", s or ""))
    return cjk < 2 or (lat > 60 and lat > 3 * cjk)


def _llm_key() -> str:
    k = os.environ.get("AI_NEWS_API_KEY") or os.environ.get("HERMES_CUSTOM_NEWBP_API_KEY")
    if k:
        return k
    env = {}
    try:
        for line in Path(os.path.expanduser("~/.hermes/.env")).read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    except Exception:
        pass
    for k in ("HERMES_CUSTOM_NEWBP_API_KEY",):
        if env.get(k):
            return env[k]
    return ""


def _translate_batch(texts):
    key = _llm_key()
    if not key:
        return None
    payload = {
        "model": "opencode-go/deepseek-v4.1-flash-free",
        "messages": [
            {"role": "system", "content": (
                "你是翻译。把输入 JSON 数组里的英文逐条翻成简体中文；"
                "专有名词、产品名、模型名、机构名保留英文；agent/agentic 译为「智能体」，"
                "computer use 译为「电脑操作」，long-horizon 译为「长程」。"
                "只输出与输入等长的 JSON 字符串数组，不要解释。"
            )},
            {"role": "user", "content": json.dumps(texts, ensure_ascii=False)},
        ],
        "temperature": 0.2,
        "max_tokens": 4000,
    }
    tmp = DATA / ".zh_req.json"
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    base = os.environ.get("AI_NEWS_API_BASE", "http://127.0.0.1:3000/v1").rstrip("/")
    m_env = os.environ.get("AI_NEWS_MODELS", "")
    models = [x.strip() for x in m_env.split(",") if x.strip()] or ["opencode-go/deepseek-v4.1-flash-free", "workbuddy/hy4flash-free"]
    for model in models:
        payload["model"] = model
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        try:
            out = subprocess.run(
                ["curl", "-sS", "--max-time", "90", base + "/chat/completions",
                 "-H", f"Authorization: Bearer {key}", "-H", "Content-Type: application/json",
                 "-d", "@" + str(tmp)],
                capture_output=True, timeout=110,
            ).stdout.decode("utf-8", "ignore")
            txt = (json.loads(out).get("choices") or [{}])[0].get("message", {}).get("content", "")
            m = re.search(r"\[.*\]", txt, flags=re.S)
            arr = json.loads(m.group(0)) if m else None
            if isinstance(arr, list) and len(arr) == len(texts):
                return [str(x).strip() for x in arr]
        except Exception as e:
            print(f"[warn] translate {model}: {e}", file=sys.stderr)
    return None


def apply_translations(data):
    try:
        cache = json.loads(ZH_CACHE.read_text(encoding="utf-8"))
    except Exception:
        cache = {}
    fields = []  # (list_of_(dict, field), original)

    def reg(items, field):
        for it in items:
            s = (it.get(field) or "").strip()
            if s:
                fields.append((it, field, s))

    reg(data.get("models") or [], "desc")
    reg(data.get("modelsdev") or [], "desc")
    reg(data.get("official") or [], "title")
    for p in data.get("papers") or []:
        reg([p], "title"); reg([p], "summary")
    reg(data.get("repos") or [], "desc")
    reg(data.get("news") or [], "title")

    # 去重后只翻缺的
    need = []
    for it, field, s in fields:
        if not _needs_zh(s) or s in need or s in cache:
            continue
        need.append(s)
    for i in range(0, len(need), 20):
        batch = need[i:i + 20]
        print(f"[zh] translating {len(batch)}...")
        got = _translate_batch(batch)
        if not got:
            print("[warn] translation batch failed; keep English", file=sys.stderr)
            continue
        for src, dst in zip(batch, got):
            if dst and not dst.startswith("["):
                cache[src] = dst

    for it, field, s in fields:
        zh = cache.get(s) or (s if not _needs_zh(s) else None)
        if zh:
            it[field + "_zh"] = zh
    try:
        ZH_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    except Exception as e:
        print("[warn] zh cache write:", e, file=sys.stderr)


# ---------- 5. 快讯 ----------
def fetch_news():
    out = []
    # 量子位
    try:
        t = curl("https://www.qbitai.com/feed", timeout=20).decode("utf-8", "ignore")
        for it in parse_rss(t)[:4]:
            out.append({"source": "量子位", "title": it["title"], "url": it["link"], "time": iso_local(parse_date(it["pubDate"]))})
    except Exception as e:
        print("[warn] 量子位:", e, file=sys.stderr)
    # OpenAI News（RSS 较大，只取前 3 条标题）
    try:
        t = curl("https://openai.com/news/rss.xml", timeout=35).decode("utf-8", "ignore")
        for it in parse_rss(t)[:3]:
            out.append({"source": "OpenAI", "title": it["title"], "url": it["link"], "time": iso_local(parse_date(it["pubDate"]))})
    except Exception as e:
        print("[warn] OpenAI:", e, file=sys.stderr)
    # Google DeepMind
    try:
        t = curl("https://deepmind.google/blog/rss.xml", timeout=20).decode("utf-8", "ignore")
        for it in parse_rss(t)[:3]:
            out.append({"source": "DeepMind", "title": it["title"], "url": it["link"], "time": iso_local(parse_date(it["pubDate"]))})
    except Exception as e:
        print("[warn] DeepMind:", e, file=sys.stderr)

    def ts(x):
        d = parse_date(x.get("time") or "")
        return d.timestamp() if d else 0

    out.sort(key=ts, reverse=True)
    return out[:12]


def load_old():
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:
        return {}


def main():
    old = load_old()
    data = {"updated": NOW.strftime("%Y-%m-%d %H:%M"), "updated_epoch": int(NOW.timestamp())}
    sources = {
        "models": fetch_models,
        "hf_models": fetch_hf_models,
        "official": fetch_official,
        "modelsdev": fetch_modelsdev,
        "papers": fetch_papers,
        "leaderboard": fetch_leaderboard,
        "repos": fetch_trending,
        "news": fetch_news,
    }
    for key, fn in sources.items():
        try:
            val = fn()
            if not val:
                raise RuntimeError("empty result")
            data[key] = val
            if key != "leaderboard":
                print(f"[ok] {key}: {len(val)}")
            else:
                print(f"[ok] {key}: {len(val)} rows")
        except Exception as e:
            print(f"[warn] {key} failed: {e}; keeping old", file=sys.stderr)
            if key in old:
                data[key] = old[key]
            elif key == "leaderboard":
                data[key] = []
            else:
                data[key] = []
    apply_translations(data)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
