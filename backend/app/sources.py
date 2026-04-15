"""数据源配置（RSS / arXiv）。"""

from __future__ import annotations

import re

# 研究：arXiv 分类（按提交时间倒序由 API 保证）
ARXIV_QUERY = "cat:cs.AI+OR+cat:cs.LG+OR+cat:cs.CL"
ARXIV_MAX = 18

# 产业：英文科技媒体 RSS
INDUSTRY_FEEDS: list[tuple[str, str]] = [
    ("TechCrunch · AI", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("VentureBeat · AI", "https://venturebeat.com/category/ai/feed/"),
]

INDUSTRY_PER_FEED = 14

# 日本前沿：多源英文 RSS（日媒科技 + 日本研究机构 + 含 Japan 标签的科技报道）
# 条目必须再命中 JAPAN_AI_KEYWORD（见下），否则丢弃
JAPAN_FEEDS: list[tuple[str, str]] = [
    ("The Japan Times · Tech", "https://www.japantimes.co.jp/news_tech/feed/"),
    ("RIKEN · News (EN)", "https://www.riken.jp/en/feed/news_feed/"),
    ("RIKEN · Research (EN)", "https://www.riken.jp/en/feed/riken_research_feed/"),
    ("TechCrunch · tag Japan", "https://techcrunch.com/tag/japan/feed/"),
]

# 目标收录条数（经 AI 过滤后；源变多后可略提高）
JAPAN_TARGET_COUNT = 18
# 过滤后仍少于该条数时，从 Japan Times Tech 补「未过关键词」的条目（避免板块空白）
JAPAN_FALLBACK_MIN = 5
JAPAN_FALLBACK_FROM_FEED = (
    "The Japan Times · Tech",
    "https://www.japantimes.co.jp/news_tech/feed/",
)
# 每个 feed 最多扫多少条 RSS 条目再找 AI 相关
JAPAN_MAX_SCAN_PER_FEED = 100

# 与 AI / 智能系统 强相关（标题+摘要任一匹配）；含日本常见「机器人·自动驾驶」等智能产业报道
JAPAN_AI_KEYWORD = re.compile(
    r"(?<![A-Za-z])AI(?![A-Za-z])|"
    r"A\.I\.|"
    r"artificial\s+intelligence|machine\s+learning|deep\s+learning|"
    r"neural\s+net(work)?s?|"
    r"\bLLMs?\b|large\s+language\s+models?|foundation\s+models?|"
    r"generative\s+AI|\bGenAI\b|"
    r"ChatGPT|OpenAI|Anthropic|DeepMind|Gemini\b|Claude\b|Copilot\b|"
    r"\bGPT-[0-9]|Llama\b|Mistral\b|"
    r"chatbot|diffusion\s+models?|"
    r"\bNLP\b|natural\s+language\s+processing|"
    r"computer\s+vision|speech\s+recognition|voice\s+synthesis|"
    r"reinforcement\s+learning|transfer\s+learning|"
    r"algorithmic\s+bias|AI\s+ethics|AI\s+governance|"
    r"RIKEN.*(AI|model|learning)|NII.*(LLM|language)|AIST.*(AI|learning)|"
    r"humanoid|autonomous\s+(vehicle|driving|cars?)|self[- ]driving|"
    r"\bGPU\b|NVIDIA|edge\s+computing",
    re.IGNORECASE,
)
