# AI 前沿雷达（Kmemei/ai-news）

AI 前沿资讯页：新模型发布、评测排行、AI 技术论文、热门 AI 项目、快讯。
线上地址：https://kmemei.github.io/ai-news/ （GitHub Pages 源：main 分支 `docs/`）

## 目录
- `fetch_ai_news.py` 抓公开源写 `data/ai_news.json`，并给英文条目补中文译文（缓存 `data/zh_cache.json`）
- `build_ai_page.py` 把 `data/ai_news.json` 渲染成单文件 `docs/index.html`（无外部依赖）
- `data/ai_news.json` 最近一次抓取结果；删了会失去「某源失败保留旧数据」的兜底
- `docs/index.html` 真正上线的页面

## 手动更新
```bash
python3 fetch_ai_news.py
python3 build_ai_page.py
git add -A
git commit -m "update $(date '+%F %H:%M')"
git push origin main
```
推送后 1–2 分钟 GitHub Pages 自动刷新。

## 运行环境
- python3（只用标准库）、curl、git
- 翻译默认调用 `http://127.0.0.1:3000/v1`（酥酥 Mac 上的 new-api，外部访问不到）。
  在别处跑可设环境变量 `AI_NEWS_API_BASE`、`AI_NEWS_API_KEY`、`AI_NEWS_MODELS`（逗号分隔，OpenAI 兼容 chat completions）。
  没配也能跑：已有 `data/zh_cache.json` 继续生效，新条目保留英文（可自己往 zh_cache 补：键=英文原文，值=中文）。

## 数据源
- 新模型：OpenRouter `/api/v1/models`、Hugging Face 热门模型 API、models.dev `api.json`、OpenAI News RSS、DeepMind Blog RSS（关键词筛发布类）
- 评测排行：Artificial Analysis `/leaderboards/models`（解析页面 table，失败保留旧数据）
- 论文：Hugging Face `daily_papers`
- 热门项目：GitHub Trending weekly 页 + AI 关键词筛，兜底 GitHub Search API
- 快讯：量子位 RSS、OpenAI RSS、DeepMind RSS

## 约定
- 页面全中文（模型名/机构名保留英文），无外部 CDN / 字体。
- 单个来源失败时保留该栏上次数据，别把整页搞空。
- 之前节奏：每天 08:15、20:15（Asia/Shanghai），现在由接手方自行安排。

提交作者邮箱使用 GitHub noreply 地址，避免公开邮箱被抓取。
