"""Configuration for Macro Arbitrage & News Intelligence Terminal."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SNAPSHOT_PATH = DATA_DIR / "snapshot.json"
HISTORY_PATH = DATA_DIR / "history.jsonl"
PM_HOT_HISTORY_PATH = DATA_DIR / "pm_hot_history.json"


def _load_local_env() -> None:
    """Load .env.local for local dev without overriding existing process env vars."""
    env_file = BASE_DIR / ".env.local"
    if not env_file.exists():
        return
    try:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v
    except Exception:
        pass


_load_local_env()

WIND_SITE_URL = os.environ.get("WIND_SITE_URL", "").strip()
WIND_EMPLOYEE_TOKEN = os.environ.get("WIND_EMPLOYEE_TOKEN", "").strip()

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
HTTP_TIMEOUT = 12

# Optional paid API keys for future expansion (not required for MVP)
X_BEARER_TOKEN = os.environ.get("X_BEARER_TOKEN", "").strip()
TRUMP_X_USER_ID = "25073877"  # @realDonaldTrump

# Polymarket Gamma API
POLYMARKET_EVENTS_URL = "https://gamma-api.polymarket.com/events"
POLYMARKET_MACRO_TAGS = ["economy", "politics", "geopolitics", "finance", "crypto", "tech"]

# Kalshi Public v2 API
KALSHI_EVENTS_URL = "https://api.elections.kalshi.com/trade-api/v2/events"
KALSHI_SERIES = ["KXFEDDECISION", "KXFED", "KXCPI", "KXBTC"]

# Deribit Public API
DERIBIT_BOOK_SUMMARY_URL = (
    "https://www.deribit.com/api/v2/public/get_book_summary_by_currency"
    "?currency=BTC&kind=option"
)
DERIBIT_BTC_INDEX_URL = (
    "https://www.deribit.com/api/v2/public/get_index_price?index_name=btc_usd"
)

# Trump feeds
TRUMP_TRUTH_RSS = "https://trumpstruth.org/feed"
TRUMP_X_GNEWS_RSS = (
    "https://news.google.com/rss/search?"
    "q=Trump+%28%22on+X%22+OR+%22posted+on+X%22+OR+%22Truth+Social%22%29+"
    "%28tariff+OR+China+OR+Fed+OR+rate+OR+Iran+OR+oil+OR+crypto+OR+market%29"
    "&hl=en-US&gl=US&ceid=US:en"
)

# China major policy sources
GOV_CN_PUSHINFO_JSON = "https://www.gov.cn/pushinfo/v150203/pushinfo.json"
CHINA_POLICY_GNEWS_RSS = (
    "https://news.google.com/rss/search?"
    "q=%28site%3Agov.cn+OR+site%3Anews.cn+OR+site%3Apbc.gov.cn+OR+site%3Andrc.gov.cn+"
    "OR+site%3Amof.gov.cn+OR+site%3Acsrc.gov.cn%29+"
    "%28%E5%9B%BD%E5%8A%A1%E9%99%A2+OR+%E5%A4%AE%E8%A1%8C+OR+%E5%8F%91%E6%94%B9%E5%A7%94+"
    "OR+%E8%B4%A2%E6%94%BF%E9%83%A8+OR+%E8%AF%81%E7%9B%91%E4%BC%9A+OR+%E5%95%86%E5%8A%A1%E9%83%A8+"
    "OR+%E6%94%BF%E6%B2%BB%E5%B1%80+OR+%E5%85%B3%E7%A8%8E%29"
    "&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
)

# Western mainstream financial news feeds
WESTERN_FEEDS = [
    {
        "source": "FT",
        "source_cn": "金融时报 FT",
        "url": "https://www.ft.com/rss/home",
        "limit": 14,
    },
    {
        "source": "Bloomberg",
        "source_cn": "彭博 Bloomberg",
        "url": "https://feeds.bloomberg.com/markets/news.rss",
        "limit": 12,
    },
    {
        "source": "Bloomberg",
        "source_cn": "彭博 Bloomberg",
        "url": "https://feeds.bloomberg.com/politics/news.rss",
        "limit": 8,
    },
    {
        "source": "The Information",
        "source_cn": "The Information",
        "url": "https://www.theinformation.com/feed",
        "limit": 12,
    },
    {
        "source": "Reuters",
        "source_cn": "路透 Reuters",
        "url": (
            "https://news.google.com/rss/search?"
            "q=site%3Areuters.com+%28markets+OR+Fed+OR+China+OR+tariff+OR+oil+OR+economy+OR+AI%29"
            "&hl=en-US&gl=US&ceid=US:en"
        ),
        "limit": 14,
    },
]

# Yahoo Finance quotes for real asset pricing benchmark
YAHOO_TICKERS = [
    # Rates & Macro
    {"symbol": "ZQ=F", "name": "Fed Funds Futures (Front)", "name_cn": "联邦基金利率期货(近月)", "group": "rates", "unit": "pts"},
    {"symbol": "^TNX", "name": "US 10Y Treasury Yield", "name_cn": "美债10Y收益率", "group": "rates", "unit": "%"},
    {"symbol": "^IRX", "name": "US 3M T-Bill Yield", "name_cn": "美债3M收益率", "group": "rates", "unit": "%"},
    {"symbol": "DX-Y.NYB", "name": "US Dollar Index (DXY)", "name_cn": "美元指数 DXY", "group": "fx_commodities", "unit": "idx"},
    # FX & Commodities
    {"symbol": "CNY=X", "name": "USD/CNY Spot", "name_cn": "美元/人民币", "group": "fx_commodities", "unit": "fx"},
    {"symbol": "JPY=X", "name": "USD/JPY Spot", "name_cn": "美元/日元", "group": "fx_commodities", "unit": "fx"},
    {"symbol": "GC=F", "name": "COMEX Gold", "name_cn": "COMEX黄金", "group": "fx_commodities", "unit": "$"},
    {"symbol": "CL=F", "name": "WTI Crude Oil", "name_cn": "WTI原油", "group": "fx_commodities", "unit": "$"},
    {"symbol": "HG=F", "name": "COMEX Copper", "name_cn": "COMEX铜", "group": "fx_commodities", "unit": "$"},
    # Equities & China/Tariff ETFs
    {"symbol": "^GSPC", "name": "S&P 500", "name_cn": "标普500", "group": "equities", "unit": "idx"},
    {"symbol": "^NDX", "name": "Nasdaq 100", "name_cn": "纳斯达克100", "group": "equities", "unit": "idx"},
    {"symbol": "^VIX", "name": "CBOE VIX", "name_cn": "恐慌指数 VIX", "group": "equities", "unit": "idx"},
    {"symbol": "KWEB", "name": "China Internet ETF", "name_cn": "中概互联 KWEB", "group": "equities", "unit": "$"},
    {"symbol": "FXI", "name": "China Large-Cap ETF", "name_cn": "中国大盘 FXI", "group": "equities", "unit": "$"},
    {"symbol": "ASHR", "name": "CSI 300 ETF", "name_cn": "沪深300 ASHR", "group": "equities", "unit": "$"},
    {"symbol": "^HSI", "name": "Hang Seng Index", "name_cn": "恒生指数", "group": "equities", "unit": "idx"},
    {"symbol": "SOXX", "name": "Semiconductor ETF", "name_cn": "费城半导体 SOXX", "group": "equities", "unit": "$"},
    # Crypto
    {"symbol": "BTC-USD", "name": "Bitcoin Spot", "name_cn": "比特币 BTC", "group": "crypto_cross", "unit": "$"},
    {"symbol": "ETH-USD", "name": "Ethereum Spot", "name_cn": "以太坊 ETH", "group": "crypto_cross", "unit": "$"},
]
