"""
Macro Arbitrage & Intelligence Terminal — Live Data Collector & Arbitrage Engine.

Zero external dependencies beyond Python 3.12+ stdlib.
Fetches live public data in parallel:
  1. Trump Feed (Truth Social verbatim RSS + X/Policy news wire + optional X API v2)
  2. Polymarket Gamma API (macro/politics/geopolitics/finance/crypto hot events)
  3. Kalshi v2 Public API (Fed decisions, CPI, BTC cross-venue comparison)
  4. China Major Policies (gov.cn official pushinfo JSON + ministry/Xinhua RSS)
  5. Western Mainstream Financial News (FT, Bloomberg, The Information, Reuters)
  6. Real Asset Pricing (Yahoo Finance live quotes + Deribit live BTC options surface)
  7. 4-Category Prediction vs Actual Market Arbitrage & Mispricing Engine
"""

from __future__ import annotations

import concurrent.futures
import email.utils
import html
import json
import math
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import (
    CHINA_POLICY_GNEWS_RSS,
    DATA_DIR,
    DERIBIT_BOOK_SUMMARY_URL,
    DERIBIT_BTC_INDEX_URL,
    GOV_CN_PUSHINFO_JSON,
    HISTORY_PATH,
    HTTP_TIMEOUT,
    KALSHI_EVENTS_URL,
    KALSHI_SERIES,
    PM_HOT_HISTORY_PATH,
    POLYMARKET_EVENTS_URL,
    POLYMARKET_MACRO_TAGS,
    SNAPSHOT_PATH,
    TRUMP_TRUTH_RSS,
    TRUMP_X_GNEWS_RSS,
    TRUMP_X_USER_ID,
    USER_AGENT,
    WESTERN_FEEDS,
    X_BEARER_TOKEN,
    YAHOO_TICKERS,
)
from translator import batch_translate
from wind_source import collect_wind_bundle

SSL_CTX = ssl.create_default_context()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def http_get_text(url: str, headers: dict[str, str] | None = None, timeout: int = HTTP_TIMEOUT) -> str:
    hdr = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if headers:
        hdr.update(headers)
    req = urllib.request.Request(url, headers=hdr)
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        raw = resp.read()
        return raw.decode("utf-8", errors="replace")


def http_get_json(url: str, headers: dict[str, str] | None = None, timeout: int = HTTP_TIMEOUT) -> Any:
    return json.loads(http_get_text(url, headers=headers, timeout=timeout))


def clean_html(text: str | None) -> str:
    if not text:
        return ""
    s = html.unescape(text)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_pub_date(raw: str | None) -> str:
    if not raw:
        return iso_now()
    raw = raw.strip()
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        pass
    for fmt in (
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(raw[:26], fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            continue
    return iso_now()


def parse_rss_or_atom(xml_text: str, limit: int = 20) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    root = ET.fromstring(xml_text)

    # RSS 2.0
    rss_items = root.findall(".//item")
    if rss_items:
        for it in rss_items[:limit]:
            title = clean_html(it.findtext("title"))
            link = (it.findtext("link") or "").strip()
            desc = clean_html(it.findtext("description"))
            pub = parse_pub_date(it.findtext("pubDate"))
            source_el = it.find("source")
            src_name = clean_html(source_el.text) if source_el is not None else ""
            if title or desc:
                items.append(
                    {
                        "title": title,
                        "link": link,
                        "summary": desc,
                        "published_at": pub,
                        "publisher": src_name,
                    }
                )
        return items

    # Atom
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall(".//atom:entry", ns) or root.findall(".//entry")
    for ent in entries[:limit]:
        title = clean_html(
            ent.findtext("atom:title", namespaces=ns) or ent.findtext("title")
        )
        link = ""
        for lk in ent.findall("atom:link", ns) + ent.findall("link"):
            href = lk.attrib.get("href", "").strip()
            rel = lk.attrib.get("rel", "alternate")
            if href and (rel == "alternate" or not link):
                link = href
        summary = clean_html(
            ent.findtext("atom:summary", namespaces=ns)
            or ent.findtext("atom:content", namespaces=ns)
            or ent.findtext("summary")
            or ent.findtext("content")
        )
        pub = parse_pub_date(
            ent.findtext("atom:published", namespaces=ns)
            or ent.findtext("atom:updated", namespaces=ns)
            or ent.findtext("published")
            or ent.findtext("updated")
        )
        if title or summary:
            items.append(
                {
                    "title": title,
                    "link": link,
                    "summary": summary,
                    "published_at": pub,
                    "publisher": "",
                }
            )
    return items


# ---------------------------------------------------------------------------
# Keyword Taggers & Impact Scorers
# ---------------------------------------------------------------------------

TOPIC_RULES: list[tuple[str, list[str], list[str]]] = [
    (
        "关税与贸易",
        ["tariff", "tariffs", "trade war", "duties", "sanction", "export control", "wto", "customs", "关税", "贸易", "出口管制", "制裁"],
        ["CNY=X", "KWEB", "FXI", "SOXX", "DX-Y.NYB"],
    ),
    (
        "中国议题",
        ["china", "chinese", "beijing", "xi jinping", "pboc", "renminbi", "yuan", "taiwan", "hong kong", "中国", "人民币", "对华"],
        ["CNY=X", "KWEB", "FXI", "ASHR", "^HSI"],
    ),
    (
        "美联储与利率",
        ["fed", "fomc", "powell", "interest rate", "rate cut", "rate hike", "inflation", "cpi", "pce", "treasury", "bond yield", "美联储", "利率", "通胀", "美债"],
        ["ZQ=F", "^TNX", "^IRX", "DX-Y.NYB", "GC=F"],
    ),
    (
        "地缘与能源",
        ["iran", "israel", "russia", "ukraine", "oil", "opec", "crude", "ceasefire", "war", "nato", "military", "energy", "原油", "地缘", "停火", "能源"],
        ["CL=F", "GC=F", "^VIX", "DX-Y.NYB"],
    ),
    (
        "加密与监管",
        ["bitcoin", "btc", "crypto", "ethereum", "eth", "sec", "stablecoin", "digital asset", "比特币", "加密"],
        ["BTC-USD", "ETH-USD"],
    ),
    (
        "科技与AI",
        ["ai", "nvidia", "openai", "anthropic", "semiconductor", "chip", "apple", "google", "meta", "tesla", "tiktok", "芯片", "人工智能", "半导体"],
        ["^NDX", "SOXX", "KWEB"],
    ),
]


def keyword_matches(low_text: str, kw: str) -> bool:
    if len(kw) <= 4 and kw.isascii() and kw.isalnum():
        return re.search(rf"\b{re.escape(kw)}\b", low_text) is not None
    return kw in low_text


def classify_text(text: str) -> tuple[list[str], str, list[str]]:
    low = text.lower()
    topics: list[str] = []
    assets: list[str] = []
    score = 0

    for label, kws, linked in TOPIC_RULES:
        hits = sum(1 for kw in kws if keyword_matches(low, kw))
        if hits > 0:
            topics.append(label)
            score += hits
            for a in linked:
                if a not in assets:
                    assets.append(a)

    high_triggers = [
        "tariff", "china", "fed", "powell", "rate cut", "rate hike", "iran", "oil",
        "sanction", "bitcoin", "recession", "emergency", "ceasefire", "trillion",
        "国务院", "政治局", "央行", "降准", "降息", "财政部", "特别国债", "关税", "证监会",
    ]
    if any(keyword_matches(low, t) for t in high_triggers) or score >= 3:
        impact = "HIGH"
    elif score >= 1:
        impact = "MEDIUM"
    else:
        impact = "LOW"
        if not topics:
            topics = ["宏观与政治"]

    return topics[:3], impact, assets[:4]


# ---------------------------------------------------------------------------
# 1. Real Asset Quotes (Yahoo Finance + Dynamic Fed Funds Futures)
# ---------------------------------------------------------------------------

FUTURES_MONTH_CODES = {
    1: "F", 2: "G", 3: "H", 4: "J", 5: "K", 6: "M",
    7: "N", 8: "Q", 9: "U", 10: "V", 11: "X", 12: "Z",
}


def build_dynamic_zq_tickers() -> list[dict[str, str]]:
    now = utc_now()
    out: list[dict[str, str]] = []
    for offset in (0, 1, 2):
        m = ((now.month - 1 + offset) % 12) + 1
        y = now.year + ((now.month - 1 + offset) // 12)
        code = f"ZQ{FUTURES_MONTH_CODES[m]}{str(y)[-2:]}.CBT"
        out.append(
            {
                "symbol": code,
                "name": f"CME 30D Fed Funds ({y}-{m:02d})",
                "name_cn": f"CME联邦基金期货 {y}-{m:02d}",
                "group": "rates",
                "unit": "pts",
                "contract_month": f"{y}-{m:02d}",
            }
        )
    return out


def fetch_single_yahoo(meta_cfg: dict[str, str]) -> dict[str, Any] | None:
    sym = meta_cfg["symbol"]
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/"
        f"{urllib.parse.quote(sym)}?range=1mo&interval=1d"
    )
    data = http_get_json(url)
    res = data["chart"]["result"][0]
    meta = res["meta"]
    closes_raw = res.get("indicators", {}).get("quote", [{}])[0].get("close", [])
    closes = [float(c) for c in closes_raw if c is not None]

    price = float(meta.get("regularMarketPrice") or (closes[-1] if closes else 0.0))
    prev_close = float(
        meta.get("previousClose")
        or (closes[-2] if len(closes) >= 2 else meta.get("chartPreviousClose") or price)
    )
    chg_1d = ((price - prev_close) / prev_close * 100.0) if prev_close else 0.0
    ref_5d = closes[-6] if len(closes) >= 6 else (closes[0] if closes else prev_close)
    chg_5d = ((price - ref_5d) / ref_5d * 100.0) if ref_5d else 0.0
    ref_20d = closes[0] if closes else prev_close
    chg_20d = ((price - ref_20d) / ref_20d * 100.0) if ref_20d else 0.0

    # Realized 20D annualized volatility (useful for options/macro divergence)
    rv_20d = None
    if len(closes) >= 6:
        rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes)) if closes[i - 1] > 0 and closes[i] > 0]
        if len(rets) >= 4:
            mean_r = sum(rets) / len(rets)
            var = sum((r - mean_r) ** 2 for r in rets) / max(len(rets) - 1, 1)
            rv_20d = round(math.sqrt(var * 252.0) * 100.0, 2)

    return {
        "symbol": sym,
        "name": meta_cfg["name"],
        "name_cn": meta_cfg["name_cn"],
        "group": meta_cfg["group"],
        "unit": meta_cfg["unit"],
        "contract_month": meta_cfg.get("contract_month"),
        "price": round(price, 4),
        "prev_close": round(prev_close, 4),
        "change_1d_pct": round(chg_1d, 2),
        "change_5d_pct": round(chg_5d, 2),
        "change_20d_pct": round(chg_20d, 2),
        "realized_vol_20d": rv_20d,
        "sparkline": [round(c, 4) for c in closes[-14:]],
    }


def collect_market_quotes() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    t0 = time.time()
    all_cfgs = list(YAHOO_TICKERS) + build_dynamic_zq_tickers()
    quotes: list[dict[str, Any]] = []
    errors = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(fetch_single_yahoo, cfg): cfg for cfg in all_cfgs}
        for fut in concurrent.futures.as_completed(futs):
            try:
                q = fut.result()
                if q:
                    quotes.append(q)
            except Exception:
                errors += 1

    # Preserve configured order
    order_map = {c["symbol"]: idx for idx, c in enumerate(all_cfgs)}
    quotes.sort(key=lambda x: order_map.get(x["symbol"], 999))
    status = {
        "source": "Yahoo Finance 行情",
        "ok": len(quotes) > 0,
        "count": len(quotes),
        "errors": errors,
        "latency_ms": int((time.time() - t0) * 1000),
    }
    return quotes, status


# ---------------------------------------------------------------------------
# 2. Deribit Live BTC Options Surface
# ---------------------------------------------------------------------------

DERIBIT_MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}


def parse_deribit_instrument(name: str) -> tuple[datetime, float, str] | None:
    # Format: BTC-18DEC26-70000-C
    m = re.match(r"^BTC-(\d{1,2})([A-Z]{3})(\d{2})-(\d+)-([CP])$", name)
    if not m:
        return None
    day = int(m.group(1))
    mon = DERIBIT_MONTHS.get(m.group(2))
    year = 2000 + int(m.group(3))
    strike = float(m.group(4))
    opt_type = m.group(5)
    if not mon:
        return None
    try:
        expiry = datetime(year, mon, day, 8, 0, tzinfo=timezone.utc)
        return expiry, strike, opt_type
    except Exception:
        return None


def collect_deribit_surface() -> tuple[dict[str, Any], dict[str, Any]]:
    t0 = time.time()
    try:
        idx_data = http_get_json(DERIBIT_BTC_INDEX_URL)
        spot = float(idx_data["result"]["index_price"])
        book = http_get_json(DERIBIT_BOOK_SUMMARY_URL)
        options: list[dict[str, Any]] = []
        now = utc_now()
        for row in book.get("result", []):
            iv = float(row.get("mark_iv") or 0)
            oi = float(row.get("open_interest") or 0)
            if iv <= 1 or iv > 350:
                continue
            parsed = parse_deribit_instrument(row.get("instrument_name", ""))
            if not parsed:
                continue
            expiry, strike, opt_type = parsed
            dte = (expiry - now).total_seconds() / 86400.0
            if dte <= 0.05:
                continue
            options.append(
                {
                    "instrument": row["instrument_name"],
                    "expiry_iso": expiry.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "dte": round(dte, 2),
                    "strike": strike,
                    "type": opt_type,
                    "mark_iv": round(iv, 2),
                    "underlying": float(row.get("underlying_price") or spot),
                    "open_interest": round(oi, 2),
                }
            )
        return (
            {"btc_spot": round(spot, 2), "options": options},
            {
                "source": "Deribit BTC 期权曲面",
                "ok": len(options) > 0,
                "count": len(options),
                "latency_ms": int((time.time() - t0) * 1000),
            },
        )
    except Exception as exc:
        return (
            {"btc_spot": 0.0, "options": []},
            {
                "source": "Deribit BTC 期权曲面",
                "ok": False,
                "count": 0,
                "error": str(exc)[:120],
                "latency_ms": int((time.time() - t0) * 1000),
            },
        )


# ---------------------------------------------------------------------------
# 3. Polymarket Hot Macro/Politics/Finance/Crypto Pricing
# ---------------------------------------------------------------------------

SPORTS_NOISE_PATTERNS = [
    "counter-strike", "valorant", "dota", "league of legends", "esports",
    "nba", "nfl", "nhl", "mlb", "ncaa", "premier league", "champions league",
    "la liga", "serie a", "bundesliga", "ufc", "tennis", "bo3", "bo5",
    "super bowl", "world cup", "stanley cup", "match winner", "game 1",
    "vs.", "vs ", "fc ", "united fc",
]


def is_sports_noise(title: str, slug: str) -> bool:
    txt = f"{title} {slug}".lower()
    # Keep geopolitical "US x Iran" or "Israel x Iran"
    if any(k in txt for k in ("iran", "israel", "china", "fed ", "bitcoin", "tariff", "election", "oil", "trump", "ukraine", "russia")):
        return False
    return any(p in txt for p in SPORTS_NOISE_PATTERNS)


def parse_json_list(val: Any) -> list[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            return parsed if isinstance(parsed, list) else []
        except Exception:
            return []
    return []


def collect_polymarket() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    t0 = time.time()
    raw_by_id: dict[str, tuple[str, dict[str, Any]]] = {}

    def fetch_tag(tag: str) -> tuple[str, list[dict[str, Any]]]:
        url = (
            f"{POLYMARKET_EVENTS_URL}?active=true&closed=false"
            f"&tag_slug={urllib.parse.quote(tag)}&limit=12&order=volume24hr&ascending=false"
        )
        return tag, http_get_json(url)

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch_tag, tag) for tag in POLYMARKET_MACRO_TAGS]
        for fut in concurrent.futures.as_completed(futs):
            try:
                tag, evts = fut.result()
                for e in evts:
                    eid = str(e.get("id", ""))
                    if not eid:
                        continue
                    if eid not in raw_by_id:
                        raw_by_id[eid] = (tag, e)
            except Exception:
                continue

    events_out: list[dict[str, Any]] = []
    for eid, (primary_tag, e) in raw_by_id.items():
        title = (e.get("title") or "").strip()
        slug = (e.get("slug") or "").strip()
        if not title or is_sports_noise(title, slug):
            continue

        vol_24h = float(e.get("volume24hr") or 0.0)
        vol_total = float(e.get("volume") or 0.0)
        liquidity = float(e.get("liquidity") or 0.0)
        end_date = e.get("endDate") or ""

        parsed_mkts: list[dict[str, Any]] = []
        for m in e.get("markets", []):
            if m.get("closed"):
                continue
            prices = parse_json_list(m.get("outcomePrices"))
            outcomes = parse_json_list(m.get("outcomes"))
            if not prices:
                continue
            try:
                yes_p = float(prices[0])
                no_p = float(prices[1]) if len(prices) > 1 else max(0.0, 1.0 - yes_p)
            except Exception:
                continue
            # Skip already-settled binary extremes only if volume24h is tiny
            label = (m.get("groupItemTitle") or m.get("question") or "").strip()
            chg_1d = float(m.get("oneDayPriceChange") or 0.0)
            chg_1h = float(m.get("oneHourPriceChange") or 0.0)
            m_vol_24h = float(m.get("volume24hr") or 0.0)
            best_bid = float(m.get("bestBid") or yes_p)
            best_ask = float(m.get("bestAsk") or yes_p)
            parsed_mkts.append(
                {
                    "id": str(m.get("id", "")),
                    "label": label,
                    "question": (m.get("question") or "").strip(),
                    "yes_prob": round(yes_p * 100.0, 2),
                    "no_prob": round(no_p * 100.0, 2),
                    "best_bid": round(best_bid * 100.0, 2),
                    "best_ask": round(best_ask * 100.0, 2),
                    "change_24h_pp": round(chg_1d * 100.0, 2),
                    "change_1h_pp": round(chg_1h * 100.0, 2),
                    "volume_24h": round(m_vol_24h, 2),
                    "outcomes": [str(o) for o in outcomes[:2]],
                    "end_date": m.get("endDate") or end_date,
                }
            )

        if not parsed_mkts:
            continue

        # Sort sub-markets: prioritize active uncertain markets (between 1% and 99%) then by volume_24h & yes_prob
        parsed_mkts.sort(
            key=lambda x: (
                1 if 0.5 <= x["yes_prob"] <= 99.5 else 0,
                x["volume_24h"],
                x["yes_prob"],
            ),
            reverse=True,
        )

        topics, impact, linked_assets = classify_text(title)
        events_out.append(
            {
                "id": eid,
                "title": title,
                "slug": slug,
                "category": primary_tag,
                "url": f"https://polymarket.com/event/{slug}" if slug else "https://polymarket.com",
                "volume_24h": round(vol_24h, 2),
                "volume_total": round(vol_total, 2),
                "liquidity": round(liquidity, 2),
                "end_date": end_date,
                "topics": topics,
                "impact_level": impact,
                "linked_assets": linked_assets,
                "markets": parsed_mkts[:10],
            }
        )

    events_out.sort(key=lambda x: x["volume_24h"], reverse=True)
    events_out = events_out[:36]

    status = {
        "source": "Polymarket Gamma API",
        "ok": len(events_out) > 0,
        "count": len(events_out),
        "latency_ms": int((time.time() - t0) * 1000),
    }
    return events_out, status


# ---------------------------------------------------------------------------
# 4. Kalshi Public v2 API (Cross-Prediction Market Reference)
# ---------------------------------------------------------------------------

def safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except Exception:
        return None


def collect_kalshi() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    t0 = time.time()
    out: list[dict[str, Any]] = []

    def fetch_series(series: str) -> list[dict[str, Any]]:
        url = (
            f"{KALSHI_EVENTS_URL}?series_ticker={urllib.parse.quote(series)}"
            f"&status=open&with_nested_markets=true&limit=4"
        )
        data = http_get_json(url)
        return data.get("events", [])

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(fetch_series, s): s for s in KALSHI_SERIES}
        for fut in concurrent.futures.as_completed(futs):
            series = futs[fut]
            try:
                for ev in fut.result():
                    mkts = []
                    for m in ev.get("markets", []):
                        yb = safe_float(m.get("yes_bid_dollars"))
                        ya = safe_float(m.get("yes_ask_dollars"))
                        lp = safe_float(m.get("last_price_dollars"))
                        if yb is not None and ya is not None and ya > 0:
                            mid = (yb + ya) / 2.0
                        elif lp is not None:
                            mid = lp
                        else:
                            continue
                        mkts.append(
                            {
                                "ticker": m.get("ticker", ""),
                                "label": (m.get("yes_sub_title") or m.get("subtitle") or m.get("title") or "").strip(),
                                "yes_bid": round((yb if yb is not None else mid) * 100.0, 2),
                                "yes_ask": round((ya if ya is not None else mid) * 100.0, 2),
                                "yes_mid": round(mid * 100.0, 2),
                                "last_price": round((lp if lp is not None else mid) * 100.0, 2),
                                "volume_24h": round(safe_float(m.get("volume_24h_fp")) or 0.0, 2),
                                "close_time": m.get("close_time") or "",
                            }
                        )
                    if mkts:
                        out.append(
                            {
                                "series": series,
                                "event_ticker": ev.get("event_ticker", ""),
                                "title": ev.get("title", ""),
                                "category": ev.get("category", ""),
                                "url": f"https://kalshi.com/markets/{series.lower()}",
                                "markets": mkts,
                            }
                        )
            except Exception:
                continue

    status = {
        "source": "Kalshi v2 预测市场 API",
        "ok": len(out) > 0,
        "count": len(out),
        "latency_ms": int((time.time() - t0) * 1000),
    }
    return out, status


# ---------------------------------------------------------------------------
# 5. Trump Feed (Truth Social Verbatim + X/Policy Coverage + Optional X API)
# ---------------------------------------------------------------------------

def collect_trump_feed() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    t0 = time.time()
    posts: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    # Optional X API v2 direct pull if user configures X_BEARER_TOKEN
    if X_BEARER_TOKEN:
        try:
            x_url = (
                f"https://api.x.com/2/users/{TRUMP_X_USER_ID}/tweets"
                "?max_results=15&tweet.fields=created_at,public_metrics"
            )
            x_data = http_get_json(x_url, headers={"Authorization": f"Bearer {X_BEARER_TOKEN}"})
            for tw in x_data.get("data", []):
                text = clean_html(tw.get("text"))
                if not text:
                    continue
                key = text[:80].lower()
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                topics, impact, assets = classify_text(text)
                posts.append(
                    {
                        "id": f"x-{tw.get('id')}",
                        "channel": "X 官方原文",
                        "author": "@realDonaldTrump",
                        "title": text[:140] + ("..." if len(text) > 140 else ""),
                        "content": text,
                        "url": f"https://x.com/realDonaldTrump/status/{tw.get('id')}",
                        "published_at": parse_pub_date(tw.get("created_at")),
                        "topics": topics,
                        "impact_level": impact,
                        "linked_assets": assets,
                    }
                )
        except Exception:
            pass

    # Primary verbatim Truth Social mirror RSS
    try:
        xml_txt = http_get_text(TRUMP_TRUTH_RSS)
        for idx, it in enumerate(parse_rss_or_atom(xml_txt, limit=25)):
            body = it["summary"] or it["title"]
            # Skip empty media-only placeholders unless few items
            if re.match(r"^(Video|Image|Photo|RT) post from ", it["title"], re.I) and len(body) < 40:
                continue
            key = body[:80].lower()
            if key in seen_keys:
                continue
            seen_keys.add(key)
            topics, impact, assets = classify_text(f"{it['title']} {body}")
            raw_title = it["title"] or body
            if len(raw_title) > 155:
                cut = raw_title[:155].rsplit(" ", 1)[0].rstrip(" ,;:-")
                clean_title = (cut or raw_title[:155]) + "..."
            else:
                clean_title = raw_title
            posts.append(
                {
                    "id": f"ts-{idx}-{abs(hash(key)) % 100000}",
                    "channel": "Truth Social 原文",
                    "author": "@realDonaldTrump",
                    "title": clean_title,
                    "content": body[:700],
                    "url": it["link"] or "https://truthsocial.com/@realDonaldTrump",
                    "published_at": it["published_at"],
                    "topics": topics,
                    "impact_level": impact,
                    "linked_assets": assets,
                }
            )
    except Exception:
        pass

    # Companion X / Policy statement wire via Google News RSS
    try:
        xml_txt = http_get_text(TRUMP_X_GNEWS_RSS)
        for idx, it in enumerate(parse_rss_or_atom(xml_txt, limit=12)):
            title = it["title"]
            key = title[:70].lower()
            if key in seen_keys:
                continue
            seen_keys.add(key)
            topics, impact, assets = classify_text(f"{title} {it['summary']}")
            posts.append(
                {
                    "id": f"tx-{idx}-{abs(hash(key)) % 100000}",
                    "channel": "X / 发言快讯",
                    "author": it["publisher"] or "X / 媒体追踪",
                    "title": title,
                    "content": it["summary"][:400],
                    "url": it["link"],
                    "published_at": it["published_at"],
                    "topics": topics,
                    "impact_level": impact,
                    "linked_assets": assets,
                }
            )
    except Exception:
        pass

    posts.sort(key=lambda x: x["published_at"], reverse=True)
    posts = posts[:28]

    status = {
        "source": "Trump X / Truth Social 追踪",
        "ok": len(posts) > 0,
        "count": len(posts),
        "x_api_enabled": bool(X_BEARER_TOKEN),
        "latency_ms": int((time.time() - t0) * 1000),
    }
    return posts, status


# ---------------------------------------------------------------------------
# 6. China Major Policy Radar
# ---------------------------------------------------------------------------

CHINA_POLICY_CATEGORIES: list[tuple[str, list[str], list[str]]] = [
    ("货币与央行", ["央行", "人民银行", "降准", "降息", "货币政策", "lpr", "mlf", "社融", "汇率", "外汇"], ["CNY=X", "ASHR", "FXI", "^HSI"]),
    ("财政与发改", ["财政部", "发改委", "国债", "专项债", "赤字", "以旧换新", "消费", "基建", "投资", "十五五"], ["ASHR", "FXI", "HG=F", "^HSI"]),
    ("资本市场监管", ["证监会", "交易所", "上市公司", "并购", "ipo", "退市", "分红", "中长期资金", "金融监管"], ["ASHR", "FXI", "KWEB", "^HSI"]),
    ("贸易与关税", ["商务部", "关税", "海关", "出口", "进口", "反制", "外贸", "自贸", "外资"], ["CNY=X", "KWEB", "FXI", "SOXX"]),
    ("产业与科技", ["人工智能", "芯片", "半导体", "算力", "新能源", "低空", "量子", "生物", "国资委", "创新联合体", "工信部"], ["KWEB", "SOXX", "ASHR"]),
]


def classify_china_policy(title: str, source: str) -> tuple[str, str, list[str]]:
    txt = f"{title} {source}".lower()
    cat = "宏观与国务院"
    assets = ["ASHR", "FXI", "CNY=X"]
    for label, kws, linked in CHINA_POLICY_CATEGORIES:
        if any(k in txt for k in kws):
            cat = label
            assets = linked
            break

    high_kw = [
        "政治局", "国务院常务", "中共中央", "国务院办公厅", "央行", "降准", "降息",
        "财政部", "发改委", "证监会", "关税", "特别国债", "十五五", "重大", "国资委",
    ]
    impact = "HIGH" if any(k in txt for k in high_kw) else "MEDIUM"
    return cat, impact, assets


def collect_china_policies() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    t0 = time.time()
    policies: list[dict[str, Any]] = []
    seen: set[str] = set()

    # 1. Official gov.cn pushinfo JSON
    try:
        rows = http_get_json(GOV_CN_PUSHINFO_JSON)
        for idx, row in enumerate(rows[:25]):
            title = clean_html(row.get("title"))
            link = (row.get("link") or "").strip()
            pub = parse_pub_date(row.get("pubDate"))
            if not title or title in seen:
                continue
            seen.add(title)
            cat, impact, assets = classify_china_policy(title, "中国政府网")
            policies.append(
                {
                    "id": f"gov-{idx}-{abs(hash(title)) % 100000}",
                    "agency": "中国政府网 / 国务院",
                    "category": cat,
                    "title": title,
                    "summary": clean_html(row.get("description") or "")[:240],
                    "url": link if link.startswith("http") else f"https://www.gov.cn{link}",
                    "published_at": pub,
                    "impact_level": impact,
                    "linked_assets": assets,
                }
            )
    except Exception:
        pass

    # 2. Ministries & Xinhua authorized releases via Google News CN RSS
    try:
        xml_txt = http_get_text(CHINA_POLICY_GNEWS_RSS)
        for idx, it in enumerate(parse_rss_or_atom(xml_txt, limit=25)):
            title = it["title"]
            # Strip trailing " - 新华网" from Google News title
            agency = it["publisher"] or "官方发布"
            if " - " in title:
                parts = title.rsplit(" - ", 1)
                title = parts[0].strip()
                if not it["publisher"]:
                    agency = parts[1].strip()
            if not title or title in seen:
                continue
            seen.add(title)
            cat, impact, assets = classify_china_policy(title, agency)
            policies.append(
                {
                    "id": f"cnp-{idx}-{abs(hash(title)) % 100000}",
                    "agency": agency,
                    "category": cat,
                    "title": title,
                    "summary": it["summary"][:240],
                    "url": it["link"],
                    "published_at": it["published_at"],
                    "impact_level": impact,
                    "linked_assets": assets,
                }
            )
    except Exception:
        pass

    policies.sort(key=lambda x: x["published_at"], reverse=True)
    policies = policies[:30]

    status = {
        "source": "中国重大政策雷达 (gov.cn/部委)",
        "ok": len(policies) > 0,
        "count": len(policies),
        "latency_ms": int((time.time() - t0) * 1000),
    }
    return policies, status


# ---------------------------------------------------------------------------
# 7. Western Mainstream Financial News (FT, Bloomberg, The Information, Reuters)
# ---------------------------------------------------------------------------

def collect_western_news() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    t0 = time.time()
    articles: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    per_source: dict[str, int] = {"Reuters": 0, "FT": 0, "Bloomberg": 0, "The Information": 0}

    def fetch_feed(cfg: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, str]]]:
        xml_txt = http_get_text(cfg["url"])
        return cfg, parse_rss_or_atom(xml_txt, limit=cfg["limit"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(fetch_feed, cfg) for cfg in WESTERN_FEEDS]
        for fut in concurrent.futures.as_completed(futs):
            try:
                cfg, items = fut.result()
                src = cfg["source"]
                for idx, it in enumerate(items):
                    title = it["title"]
                    if src == "Reuters" and title.endswith(" - Reuters"):
                        title = title[:-10].strip()
                    key = re.sub(r"\W+", "", title.lower())[:60]
                    if not title or key in seen_titles:
                        continue
                    seen_titles.add(key)
                    summary = it["summary"]
                    # Avoid redundant Google News boilerplate summary
                    if src == "Reuters" and title[:35].lower() in summary.lower():
                        summary = ""
                    topics, impact, assets = classify_text(f"{title} {summary}")
                    per_source[src] = per_source.get(src, 0) + 1
                    articles.append(
                        {
                            "id": f"wn-{src.lower().replace(' ', '')}-{idx}-{abs(hash(key)) % 100000}",
                            "source": src,
                            "source_cn": cfg["source_cn"],
                            "title": title,
                            "summary": summary[:320],
                            "url": it["link"],
                            "published_at": it["published_at"],
                            "topics": topics,
                            "impact_level": impact,
                            "linked_assets": assets,
                        }
                    )
            except Exception:
                continue

    articles.sort(key=lambda x: x["published_at"], reverse=True)
    articles = articles[:48]

    status = {
        "source": "欧美主流财经 (Reuters/FT/BBG/TheInfo)",
        "ok": len(articles) > 0,
        "count": len(articles),
        "breakdown": per_source,
        "latency_ms": int((time.time() - t0) * 1000),
    }
    return articles, status


# ---------------------------------------------------------------------------
# 8. ★ QUANTITATIVE ARBITRAGE & MISPRICING ENGINE (All 4 Categories)
# ---------------------------------------------------------------------------

def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def bs_expiry_prob_above(spot: float, strike: float, iv_pct: float, dte: float, r: float = 0.04) -> float:
    """Black-Scholes risk-neutral probability P(S_T > K) = N(d2)."""
    if spot <= 0 or strike <= 0 or iv_pct <= 0 or dte <= 0:
        return 50.0
    sigma = iv_pct / 100.0
    t = max(dte / 365.0, 1.0 / 365.0)
    d2 = (math.log(spot / strike) + (r - 0.5 * sigma * sigma) * t) / (sigma * math.sqrt(t))
    return round(norm_cdf(d2) * 100.0, 2)


def bs_touch_prob(spot: float, barrier: float, iv_pct: float, dte: float, r: float = 0.04) -> float:
    """First-passage probability that GBM touches barrier before expiry T."""
    if spot <= 0 or barrier <= 0 or iv_pct <= 0 or dte <= 0:
        return 50.0
    if (barrier >= spot and barrier <= spot * 1.001) or (barrier <= spot and barrier >= spot * 0.999):
        return 99.0
    sigma = iv_pct / 100.0
    t = max(dte / 365.0, 1.0 / 365.0)
    mu = r - 0.5 * sigma * sigma
    b = abs(math.log(barrier / spot))
    # Direction-signed drift toward barrier
    sign = 1.0 if barrier > spot else -1.0
    drift = sign * mu
    s_rt = sigma * math.sqrt(t)
    term1 = norm_cdf((-b + drift * t) / s_rt)
    exponent = max(min(2.0 * drift * b / (sigma * sigma), 40.0), -40.0)
    term2 = math.exp(exponent) * norm_cdf((-b - drift * t) / s_rt)
    p = min(max(term1 + term2, 0.0), 1.0)
    return round(p * 100.0, 2)


def match_deribit_iv(surface: dict[str, Any], target_strike: float, target_dte: float) -> tuple[float, str] | None:
    opts = surface.get("options", [])
    if not opts:
        return None
    # Score options by DTE closeness and strike closeness (prefer calls above spot, puts below)
    spot = surface.get("btc_spot", 0.0)
    pref_type = "C" if target_strike >= spot else "P"
    best = None
    best_score = float("inf")
    for o in opts:
        dte_diff = abs(o["dte"] - target_dte) / max(target_dte, 3.0)
        strike_diff = abs(o["strike"] - target_strike) / max(target_strike, 1000.0)
        type_pen = 0.0 if o["type"] == pref_type else 0.15
        oi_bonus = -0.05 if o["open_interest"] >= 50 else 0.0
        score = dte_diff * 1.2 + strike_diff * 3.0 + type_pen + oi_bonus
        if score < best_score:
            best_score = score
            best = o
    if not best:
        return None
    return float(best["mark_iv"]), str(best["instrument"])


def normalize_fed_bucket(label: str) -> str | None:
    low = label.lower().strip()
    if any(k in low for k in ("50+ bps decrease", "cut >25", ">25bps", "50 bps decrease")):
        return "CUT_50+"
    if any(k in low for k in ("25 bps decrease", "cut 25")):
        return "CUT_25"
    if any(k in low for k in ("no change", "hike 0", "0bps", "hold", "unchanged")):
        return "HOLD"
    if any(k in low for k in ("25+ bps increase", "25 bps increase", "hike 25", "hike >25")):
        return "HIKE_25+"
    return None


FED_BUCKET_CN = {
    "CUT_50+": "降息 ≥50bp",
    "CUT_25": "降息 25bp",
    "HOLD": "维持利率不变",
    "HIKE_25+": "加息 ≥25bp",
}


def extract_month_from_title(title: str) -> str | None:
    months = [
        ("january", "JAN"), ("jan", "JAN"), ("february", "FEB"), ("feb", "FEB"),
        ("march", "MAR"), ("mar", "MAR"), ("april", "APR"), ("apr", "APR"),
        ("may", "MAY"), ("june", "JUN"), ("jun", "JUN"), ("july", "JUL"), ("jul", "JUL"),
        ("august", "AUG"), ("aug", "AUG"), ("september", "SEP"), ("sep", "SEP"),
        ("october", "OCT"), ("oct", "OCT"), ("november", "NOV"), ("nov", "NOV"),
        ("december", "DEC"), ("dec", "DEC"),
    ]
    low = title.lower()
    for word, code in months:
        if re.search(rf"\b{word}\b", low):
            return code
    return None


def parse_strike_from_label(label: str) -> float | None:
    # Matches "$65,000", "65,000", "65k", "↑ 70,000", "↓ 50,000"
    m = re.search(r"(\d{2,3}),(\d{3})", label)
    if m:
        return float(m.group(1) + m.group(2))
    m2 = re.search(r"\b(\d{2,3})k\b", label, re.I)
    if m2:
        return float(m2.group(1)) * 1000.0
    m3 = re.search(r"\$?(\d{5,6})\b", label)
    if m3:
        return float(m3.group(1))
    return None


def compute_arbitrage_signals(
    quotes: list[dict[str, Any]],
    pm_events: list[dict[str, Any]],
    kalshi_events: list[dict[str, Any]],
    deribit_surface: dict[str, Any],
    trump_posts: list[dict[str, Any]],
    china_policies: list[dict[str, Any]],
    western_news: list[dict[str, Any]],
    wind_bundle: dict[str, Any] | None = None,
) -> dict[str, Any]:
    qmap = {q["symbol"]: q for q in quotes}
    wquotes = {q["code"]: q for q in (wind_bundle or {}).get("quotes", [])}
    wmacro = {m["key"]: m for m in (wind_bundle or {}).get("macro_anchors", [])}
    wderived = (wind_bundle or {}).get("derived", {})
    signals: list[dict[str, Any]] = []

    # =========================================================================
    # CATEGORY 1: RATES & MACRO FUTURES (Polymarket vs Kalshi & CME ZQ Futures)
    # =========================================================================
    pm_fed_events = [
        e for e in pm_events
        if "fed decision" in e["title"].lower() or "fomc" in e["title"].lower()
    ]
    ks_fed_events = [e for e in kalshi_events if e["series"] == "KXFEDDECISION"]

    # 1A. Cross-Venue Polymarket vs Kalshi FOMC
    for pm_ev in pm_fed_events[:2]:
        pm_mon = extract_month_from_title(pm_ev["title"])
        if not pm_mon:
            continue
        matched_ks = None
        for ks_ev in ks_fed_events:
            if pm_mon in ks_ev["event_ticker"].upper() or extract_month_from_title(ks_ev["title"]) == pm_mon:
                matched_ks = ks_ev
                break
        if not matched_ks:
            continue

        pm_buckets = {}
        for m in pm_ev["markets"]:
            b = normalize_fed_bucket(m["label"] or m["question"])
            if b and b not in pm_buckets:
                pm_buckets[b] = m

        ks_buckets = {}
        for m in matched_ks["markets"]:
            b = normalize_fed_bucket(m["label"])
            if b and b not in ks_buckets:
                ks_buckets[b] = m

        # Pick most active / largest spread buckets
        for b in ("HOLD", "CUT_25", "HIKE_25+", "CUT_50+"):
            if b in pm_buckets and b in ks_buckets:
                pm_m = pm_buckets[b]
                ks_m = ks_buckets[b]
                pm_p = pm_m["yes_prob"]
                ks_p = ks_m["yes_mid"]
                # Skip near-zero twin buckets unless spread > 1pp
                spread = round(pm_p - ks_p, 2)
                abs_spread = abs(spread)
                if max(pm_p, ks_p) < 2.0 and abs_spread < 1.5:
                    continue

                # Executable cross-book check: buy YES on cheaper venue + buy NO on dearer venue
                pm_yes_ask = pm_m.get("best_ask", pm_p)
                ks_yes_ask = ks_m.get("yes_ask", ks_p)
                pm_no_ask = max(0.0, 100.0 - pm_m.get("best_bid", pm_p))
                ks_no_ask = max(0.0, 100.0 - ks_m.get("yes_bid", ks_p))
                combo1 = pm_yes_ask + ks_no_ask  # Buy PM YES + Buy Kalshi NO
                combo2 = ks_yes_ask + pm_no_ask  # Buy Kalshi YES + Buy PM NO
                best_combo = min(combo1, combo2)
                arb_lock_edge = round(100.0 - best_combo, 2)

                if abs_spread >= 3.0 or arb_lock_edge > 0.5:
                    signal_level = "ACTIONABLE"
                elif abs_spread >= 1.2:
                    signal_level = "WATCH"
                else:
                    signal_level = "ALIGNED"

                direction = (
                    f"Polymarket 溢价 +{spread:.1f}pp：偏空 PM YES / 偏多 Kalshi YES"
                    if spread > 0.5
                    else (
                        f"Kalshi 溢价 +{abs_spread:.1f}pp：偏多 PM YES / 偏空 Kalshi YES"
                        if spread < -0.5
                        else "双平台定价基本收敛（价差在盘口点差内）"
                    )
                )

                signals.append(
                    {
                        "id": f"rates-fed-cross-{pm_mon}-{b}",
                        "category": "rates",
                        "category_cn": "利率与宏观期货",
                        "model_tier": "DIRECT_ARB",
                        "sub_type": "跨预测市场直比 (Polymarket vs Kalshi)",
                        "title": f"美联储 {pm_mon} 议息会议：{FED_BUCKET_CN[b]}",
                        "pm_label": f"Polymarket ({pm_ev['title']})",
                        "pm_prob": pm_p,
                        "benchmark_label": f"Kalshi ({matched_ks['event_ticker']})",
                        "benchmark_prob": ks_p,
                        "spread_pp": spread,
                        "abs_spread_pp": abs_spread,
                        "net_edge_est_pp": round(max(abs_spread - 1.5, 0.0), 2),
                        "signal_level": signal_level,
                        "direction": direction,
                        "formula": (
                            f"PM YES={pm_p:.1f}% vs Kalshi Mid={ks_p:.1f}% "
                            f"(Bid/Ask {ks_m['yes_bid']:.1f}%/{ks_m['yes_ask']:.1f}%) | "
                            f"跨所锁仓成本={best_combo:.1f}¢ (理论锁仓空间 {arb_lock_edge:+.1f}¢)"
                        ),
                        "real_asset_ref": f"ZQ=F {qmap['ZQ=F']['price']:.3f}" if "ZQ=F" in qmap else "CME ZQ",
                        "pm_url": pm_ev["url"],
                        "benchmark_url": matched_ks["url"],
                    }
                )

    # 1B. Polymarket Fed Decision vs CME 30-Day Fed Funds Futures (ZQ)
    zq_quotes = [q for q in quotes if q["symbol"].startswith("ZQ") and q["symbol"] != "ZQ=F"]
    zq_front = qmap.get("ZQ=F")
    if pm_fed_events and (zq_quotes or zq_front):
        pm_ev = pm_fed_events[0]
        # Compute Polymarket probability-weighted expected rate change (in bps)
        pm_exp_bps = 0.0
        for m in pm_ev["markets"]:
            b = normalize_fed_bucket(m["label"] or m["question"])
            p = m["yes_prob"] / 100.0
            if b == "CUT_50+":
                pm_exp_bps += p * (-50.0)
            elif b == "CUT_25":
                pm_exp_bps += p * (-25.0)
            elif b == "HIKE_25+":
                pm_exp_bps += p * (25.0)

        # CME ZQ implied rate slope between nearest & next month contract (or ZQ=F vs ^IRX)
        if len(zq_quotes) >= 2:
            r0 = 100.0 - zq_quotes[0]["price"]
            r1 = 100.0 - zq_quotes[1]["price"]
            cme_exp_bps = round((r1 - r0) * 100.0, 1)
            cme_ref_label = f"CME {zq_quotes[0]['symbol']}({r0:.3f}%)→{zq_quotes[1]['symbol']}({r1:.3f}%)"
        elif zq_front and "^IRX" in qmap:
            r_zq = 100.0 - zq_front["price"]
            r_3m = qmap["^IRX"]["price"]
            cme_exp_bps = round((r_zq - r_3m) * 100.0, 1)
            cme_ref_label = f"CME ZQ=F({r_zq:.3f}%) vs 3M T-Bill({r_3m:.3f}%)"
        else:
            cme_exp_bps = 0.0
            cme_ref_label = "CME ZQ"

        # Dynamically measure dominant policy direction (hike vs cut)
        is_hike_cycle = pm_exp_bps >= 0
        if is_hike_cycle:
            pm_dir_prob = round(
                sum(
                    m["yes_prob"]
                    for m in pm_ev["markets"]
                    if normalize_fed_bucket(m["label"] or m["question"]) == "HIKE_25+"
                ),
                2,
            )
            cme_dir_prob = round(min(max((cme_exp_bps / 25.0) * 100.0, 0.0), 100.0), 2)
            dir_word = "加息 ≥25bp"
        else:
            pm_dir_prob = round(
                sum(
                    m["yes_prob"]
                    for m in pm_ev["markets"]
                    if normalize_fed_bucket(m["label"] or m["question"]) in ("CUT_25", "CUT_50+")
                ),
                2,
            )
            cme_dir_prob = round(min(max((-cme_exp_bps / 25.0) * 100.0, 0.0), 100.0), 2)
            dir_word = "降息 ≥25bp"

        spread_pp = round(pm_dir_prob - cme_dir_prob, 2)
        bps_gap = round(pm_exp_bps - cme_exp_bps, 1)

        signals.append(
            {
                "id": "rates-cme-zq-vs-pm",
                "category": "rates",
                "category_cn": "利率与宏观期货",
                "model_tier": "DIRECT_ARB",
                "sub_type": "CME 利率期货 vs Polymarket",
                "title": f"美联储利率路径：{pm_ev['title']} ({dir_word}) vs CME ZQ",
                "pm_label": f"Polymarket {dir_word} 概率 (E[Δr]={pm_exp_bps:+.1f}bp)",
                "pm_prob": pm_dir_prob,
                "benchmark_label": f"{cme_ref_label} (隐含 Δr={cme_exp_bps:+.1f}bp)",
                "benchmark_prob": cme_dir_prob,
                "spread_pp": spread_pp,
                "abs_spread_pp": abs(spread_pp),
                "net_edge_est_pp": round(max(abs(spread_pp) - 2.0, 0.0), 2),
                "signal_level": "ACTIONABLE" if abs(spread_pp) >= 8.0 else ("WATCH" if abs(spread_pp) >= 3.0 else "ALIGNED"),
                "direction": (
                    f"期货定价与预测市场存在 {abs(bps_gap):.1f}bp 路径偏差：关注 ZQ 期货与 PM {dir_word} 合约收敛"
                    if abs(spread_pp) >= 3.0
                    else f"CME ZQ 期货与 Polymarket 利率路径高度一致（偏差仅 {abs(bps_gap):.1f}bp）"
                ),
                "formula": f"ZQ 隐含利率 = 100 - 期货价；PM 期望变动={pm_exp_bps:+.1f}bp vs CME ZQ 跨月斜率={cme_exp_bps:+.1f}bp",
                "real_asset_ref": f"US10Y {qmap['^TNX']['price']:.3f}% | 3M {qmap['^IRX']['price']:.3f}%" if "^TNX" in qmap and "^IRX" in qmap else "US Rates",
                "pm_url": pm_ev["url"],
                "benchmark_url": "https://www.cmegroup.com/markets/interest-rates/cme-fedwatch-tool.html",
            }
        )

    # 1C. US Treasury Yield Curve (10Y - 3M) vs Rate Hike / Macro Tail Risk
    if "^TNX" in qmap and "^IRX" in qmap:
        y10 = qmap["^TNX"]["price"]
        y3m = qmap["^IRX"]["price"]
        curve_bps = round((y10 - y3m) * 100.0, 1)
        # Look for a Fed hike or recession PM event
        hike_ev = next((e for e in pm_events if "rate hike" in e["title"].lower() or "recession" in e["title"].lower()), None)
        if hike_ev:
            pm_p = hike_ev["markets"][0]["yes_prob"]
            # Steep positive curve with 10Y > 4.8% implies term premium/inflation risk; map to rough bond-implied hawkish score
            bond_implied = round(min(max((y10 - 3.5) / 2.5 * 50.0 + max(curve_bps, 0) / 200.0 * 25.0, 5.0), 85.0), 2)
            sp = round(pm_p - bond_implied, 2)
            signals.append(
                {
                    "id": "rates-bond-curve-vs-pm",
                    "category": "rates",
                    "category_cn": "利率与宏观期货",
                    "model_tier": "MACRO_DIVERGENCE",
                    "sub_type": "美债期限利差 vs 预测市场尾部定价",
                    "title": f"{hike_ev['title']} vs 美债 10Y-3M 收益率曲线",
                    "pm_label": f"Polymarket ({hike_ev['markets'][0]['label'][:32]})",
                    "pm_prob": pm_p,
                    "benchmark_label": f"美债10Y({y10:.2f}%) - 3M({y3m:.2f}%) 利差 {curve_bps:+.0f}bp 鹰派温度",
                    "benchmark_prob": bond_implied,
                    "spread_pp": sp,
                    "abs_spread_pp": abs(sp),
                    "net_edge_est_pp": round(max(abs(sp) - 5.0, 0.0), 2),
                    "signal_level": "WATCH" if abs(sp) >= 12.0 else "ALIGNED",
                    "direction": (
                        "美债长端收益率明显偏高（再通胀/鹰派定价），但预测市场尾部概率仍低，注意尾部重估"
                        if sp < -10
                        else ("预测市场尾部定价高于美债收益率隐含水平" if sp > 10 else "美债收益率曲线与预测市场预期基本匹配")
                    ),
                    "formula": f"10Y={y10:.3f}% (5D {qmap['^TNX']['change_5d_pct']:+.2f}%), 3M={y3m:.3f}%, 10Y-3M={curve_bps:+.1f}bp",
                    "real_asset_ref": f"^TNX {y10:.2f}% | DXY {qmap['DX-Y.NYB']['price']:.2f}" if "DX-Y.NYB" in qmap else f"^TNX {y10:.2f}%",
                    "pm_url": hike_ev["url"],
                    "benchmark_url": "https://finance.yahoo.com/quote/%5ETNX/",
                }
            )

    # =========================================================================
    # CATEGORY 2: CRYPTO DERIVATIVES & CROSS-VENUE (Polymarket vs Deribit Options)
    # =========================================================================
    btc_spot = deribit_surface.get("btc_spot") or (qmap["BTC-USD"]["price"] if "BTC-USD" in qmap else 0.0)
    if btc_spot > 0 and deribit_surface.get("options"):
        now = utc_now()
        btc_events = [
            e for e in pm_events
            if "bitcoin" in e["title"].lower() and ("above" in e["title"].lower() or "hit" in e["title"].lower())
        ]
        added_btc = 0
        for ev in btc_events:
            is_touch = "hit" in ev["title"].lower()
            # Estimate DTE from event end_date
            dte = 14.0
            if ev.get("end_date"):
                try:
                    end_dt = datetime.fromisoformat(ev["end_date"].replace("Z", "+00:00"))
                    dte = max((end_dt - now).total_seconds() / 86400.0, 0.5)
                except Exception:
                    pass
            # Filter sub-markets with active pricing (5%..95%) and parseable strike
            candidates = []
            for m in ev["markets"]:
                if not (4.0 <= m["yes_prob"] <= 96.0):
                    continue
                strike = parse_strike_from_label(m["label"] or m["question"])
                if not strike or strike < 10000 or strike > 300000:
                    continue
                # Avoid huge trivial distance
                dist_pct = abs(strike - btc_spot) / btc_spot
                candidates.append((dist_pct, strike, m))
            candidates.sort(key=lambda x: x[0])

            for _, strike, m in candidates[:2]:
                if added_btc >= 4:
                    break
                iv_match = match_deribit_iv(deribit_surface, strike, dte)
                if not iv_match:
                    continue
                iv_pct, inst_name = iv_match
                if is_touch:
                    opt_prob = bs_touch_prob(btc_spot, strike, iv_pct, dte)
                    model_name = "首达障碍概率 P(touch)"
                else:
                    opt_prob = bs_expiry_prob_above(btc_spot, strike, iv_pct, dte)
                    model_name = "BS 到期概率 N(d2)"

                pm_p = m["yes_prob"]
                spread = round(pm_p - opt_prob, 2)
                abs_sp = abs(spread)
                net_edge = round(max(abs_sp - 2.5, 0.0), 2)

                if abs_sp >= 7.0:
                    lvl = "ACTIONABLE"
                elif abs_sp >= 3.5:
                    lvl = "WATCH"
                else:
                    lvl = "ALIGNED"

                if spread > 3.5:
                    direction = f"Polymarket 高估 +{spread:.1f}pp：偏空 PM YES，可用 Deribit 看涨/看跌期权对冲尾部"
                elif spread < -3.5:
                    direction = f"Polymarket 低估 {spread:.1f}pp：偏多 PM YES（赔率优于 Deribit 期权隐含概率）"
                else:
                    direction = "Polymarket 与 Deribit 期权隐含概率基本一致（无显著统计套利空间）"

                signals.append(
                    {
                        "id": f"crypto-deribit-{ev['id']}-{int(strike)}",
                        "category": "crypto_cross",
                        "category_cn": "跨预测市场与加密衍生品",
                        "model_tier": "DIRECT_ARB",
                        "sub_type": f"Deribit 实时期权曲面 vs Polymarket ({model_name})",
                        "title": f"{ev['title']} → 关键位 ${strike:,.0f}",
                        "pm_label": f"Polymarket ({m['label']})",
                        "pm_prob": pm_p,
                        "benchmark_label": f"Deribit 期权隐含 ({inst_name}, IV {iv_pct:.1f}%)",
                        "benchmark_prob": opt_prob,
                        "spread_pp": spread,
                        "abs_spread_pp": abs_sp,
                        "net_edge_est_pp": net_edge,
                        "signal_level": lvl,
                        "direction": direction,
                        "formula": (
                            f"BTC现货=${btc_spot:,.0f}, K=${strike:,.0f}, DTE={dte:.1f}d, "
                            f"Deribit Mark IV={iv_pct:.1f}% → {model_name}={opt_prob:.1f}%"
                        ),
                        "real_asset_ref": f"BTC ${btc_spot:,.0f} (1D {qmap['BTC-USD']['change_1d_pct']:+.2f}%)" if "BTC-USD" in qmap else f"BTC ${btc_spot:,.0f}",
                        "pm_url": ev["url"],
                        "benchmark_url": "https://www.deribit.com/options/BTC",
                    }
                )
                added_btc += 1

    # =========================================================================
    # CATEGORY 3: FX & COMMODITIES (Geopolitics/Tariffs vs Oil, Gold, USDCNY, DXY)
    # =========================================================================
    # 3A. Middle East Ceasefire / Crude Oil Polymarket vs WTI Crude & Gold
    geo_ev = next(
        (
            e
            for e in pm_events
            if any(k in e["title"].lower() for k in ("crude oil", "oil all time", "ceasefire", "strike on iran", "us x iran", "israel x iran"))
            and not any(bad in e["title"].lower() for bad in ("election", "prime minister", "president"))
        ),
        None,
    )
    if geo_ev and "CL=F" in qmap and "GC=F" in qmap:
        cl = qmap["CL=F"]
        gc = qmap["GC=F"]
        # Find most informative active submarket
        active_m = next((m for m in geo_ev["markets"] if 3.0 <= m["yes_prob"] <= 97.0), geo_ev["markets"][0])
        pm_p = active_m["yes_prob"]
        is_ceasefire = "ceasefire" in geo_ev["title"].lower()
        # Risk stress proxy from WTI 5D & Gold 5D rally: higher oil + gold => higher geopolitical escalation pricing
        escalation_score = round(min(max(50.0 + cl["change_5d_pct"] * 4.0 + gc["change_5d_pct"] * 3.0, 5.0), 95.0), 2)
        # If event is ceasefire (peace), commodity-implied ceasefire prob = 100 - escalation_score
        mkt_implied = round(100.0 - escalation_score, 2) if is_ceasefire else escalation_score
        spread = round(pm_p - mkt_implied, 2)
        abs_sp = abs(spread)

        signals.append(
            {
                "id": "fxcom-geo-oil-gold",
                "category": "fx_commodities",
                "category_cn": "外汇与大宗商品",
                "model_tier": "MACRO_DIVERGENCE",
                "sub_type": "地缘/能源事件概率 vs 原油&黄金风险溢价",
                "title": f"{geo_ev['title']} vs WTI原油 & COMEX黄金",
                "pm_label": f"Polymarket ({active_m['label'][:36]})",
                "pm_prob": pm_p,
                "benchmark_label": f"原油(5D {cl['change_5d_pct']:+.1f}%)+黄金(5D {gc['change_5d_pct']:+.1f}%) 隐含定价",
                "benchmark_prob": mkt_implied,
                "spread_pp": spread,
                "abs_spread_pp": abs_sp,
                "net_edge_est_pp": round(max(abs_sp - 6.0, 0.0), 2),
                "signal_level": "ACTIONABLE" if abs_sp >= 18.0 else ("WATCH" if abs_sp >= 8.0 else "ALIGNED"),
                "direction": (
                    "预测市场相对原油/黄金更乐观（地缘溢价背离）：观察能源/避险资产回落或 PM 赔率下修"
                    if (is_ceasefire and spread > 8)
                    else (
                        "原油/黄金已计入显著地缘溢价或剧烈波动，关注预测市场盘口反应滞后"
                        if abs_sp >= 8
                        else "大宗商品避险溢价与预测市场赔率方向一致"
                    )
                ),
                "formula": f"WTI=${cl['price']:.2f} (1D {cl['change_1d_pct']:+.2f}%, 5D {cl['change_5d_pct']:+.2f}%) | Gold=${gc['price']:,.1f} (5D {gc['change_5d_pct']:+.2f}%)",
                "real_asset_ref": f"CL=F ${cl['price']:.2f} | GC=F ${gc['price']:,.0f}",
                "pm_url": geo_ev["url"],
                "benchmark_url": "https://finance.yahoo.com/quote/CL%3DF/",
            }
        )

    # 3B. Trump Tariff / China Rhetoric Intensity vs USD/CNY & DXY & Copper
    if "CNY=X" in qmap and "DX-Y.NYB" in qmap:
        cny = qmap["CNY=X"]
        dxy = qmap["DX-Y.NYB"]
        hg = qmap.get("HG=F")
        tariff_hits = sum(
            1
            for p in trump_posts[:20]
            if any(k in (p["title"] + " " + p["content"]).lower() for k in ("china", "tariff", "trade", "beijing"))
        )
        news_tariff_hits = sum(
            1
            for n in western_news[:30]
            if any(k in (n["title"] + " " + n["summary"]).lower() for k in ("tariff", "trade war", "china", "sanction"))
        )
        # Event pressure index (0-100) from Trump + Western wire tariff/China density
        rhetoric_pressure = round(min(15.0 + tariff_hits * 12.0 + news_tariff_hits * 4.0, 92.0), 2)
        # FX pressure index: higher USD/CNY (+%) and stronger DXY (+%) => FX pricing in tariff/dollar shock
        fx_pressure = round(min(max(50.0 + cny["change_5d_pct"] * 22.0 + dxy["change_5d_pct"] * 10.0, 8.0), 92.0), 2)
        spread = round(rhetoric_pressure - fx_pressure, 2)
        abs_sp = abs(spread)

        cnh_note = ""
        if "USDCNH.FX" in wquotes and "USDCNY.FX" in wquotes:
            pips = wderived.get("cnh_cny_pips", 0.0)
            cnh_note = f" | 离岸CNH={wquotes['USDCNH.FX']['price']:.4f} (CNH-CNY {pips:+.0f}bp点差)"
        spread_note = ""
        if "cn_us_10y_spread_bps" in wderived:
            spread_note = f" | 中美10Y利差 {wderived['cn_us_10y_spread_bps']:+.0f}bp"

        signals.append(
            {
                "id": "fxcom-trump-tariff-cny",
                "category": "fx_commodities",
                "category_cn": "外汇与大宗商品",
                "model_tier": "MACRO_DIVERGENCE",
                "sub_type": "特朗普/媒体关税冲击密度 vs 在岸离岸人民币 & 中美利差",
                "title": "对华关税/贸易言论强度 vs 人民币(CNH/CNY) & 中美利差定价",
                "pm_label": f"特朗普({tariff_hits}条)+欧美财经({news_tariff_hits}条) 关税热度指数",
                "pm_prob": rhetoric_pressure,
                "benchmark_label": f"USD/CNY({cny['price']:.4f}) & DXY({dxy['price']:.2f}) 汇率压力定价",
                "benchmark_prob": fx_pressure,
                "spread_pp": spread,
                "abs_spread_pp": abs_sp,
                "net_edge_est_pp": round(max(abs_sp - 8.0, 0.0), 2),
                "signal_level": "WATCH" if abs_sp >= 12.0 else "ALIGNED",
                "direction": (
                    "舆论/特朗普贸易表态升温，但人民币与美元汇率尚未充分计价（关注离岸 CNH 补贬或波动放大）"
                    if spread > 12
                    else (
                        "外汇市场波动高于当前关税消息密度（中美利差或美元流动性主导）"
                        if spread < -12
                        else "汇率市场对贸易与关税言论定价相对均衡"
                    )
                ),
                "formula": (
                    f"CNY {cny['price']:.4f} (5D {cny['change_5d_pct']:+.2f}%) | "
                    f"DXY {dxy['price']:.2f} (5D {dxy['change_5d_pct']:+.2f}%)"
                    + cnh_note
                    + spread_note
                    + (f" | Copper ${hg['price']:.2f}" if hg else "")
                ),
                "real_asset_ref": (
                    f"CNH {wquotes['USDCNH.FX']['price']:.4f} | 利差 {wderived['cn_us_10y_spread_bps']:+.0f}bp"
                    if "USDCNH.FX" in wquotes and "cn_us_10y_spread_bps" in wderived
                    else f"CNY=X {cny['price']:.4f} | DXY {dxy['price']:.2f}"
                ),
                "pm_url": "https://polymarket.com/markets?_q=tariff",
                "benchmark_url": "https://finance.yahoo.com/quote/CNY%3DX/",
            }
        )

    # 3C. ★ WIND INSTITUTIONAL: Onshore Gold (AU.SHF) vs COMEX Gold (GC=F) Arbitrage Spread
    if "AU.SHF" in wquotes and "GC=F" in qmap:
        au_rmb_g = wquotes["AU.SHF"]["price"]
        gc_usd_oz = qmap["GC=F"]["price"]
        fx_rate = (
            wquotes["USDCNH.FX"]["price"]
            if "USDCNH.FX" in wquotes
            else (wquotes["USDCNY.FX"]["price"] if "USDCNY.FX" in wquotes else qmap.get("CNY=X", {}).get("price", 7.0))
        )
        comex_rmb_g = round(gc_usd_oz * fx_rate / 31.1034768, 2)
        prem_rmb = round(au_rmb_g - comex_rmb_g, 2)
        prem_pct = round((au_rmb_g / comex_rmb_g - 1.0) * 100.0, 2) if comex_rmb_g > 0 else 0.0
        abs_prem = abs(prem_pct)
        # Visual bar normalized around 50% parity
        bar_dom = round(min(max(50.0 + prem_pct * 6.0, 8.0), 92.0), 2)

        signals.append(
            {
                "id": "fxcom-wind-gold-arb",
                "category": "fx_commodities",
                "category_cn": "外汇与大宗商品",
                "model_tier": "DIRECT_ARB",
                "display_unit": "%",
                "sub_type": "大宗商品内外盘直比 (沪金 AU.SHF vs COMEX 黄金)",
                "title": f"黄金内外盘实时价差：沪金 ¥{au_rmb_g:.1f}/克 vs COMEX 折算 ¥{comex_rmb_g:.1f}/克",
                "pm_label": f"上海沪金主连 (¥{au_rmb_g:.2f}/克, 日 {wquotes['AU.SHF']['change_1d_pct']:+.2f}%)",
                "pm_prob": bar_dom,
                "pm_value_text": f"¥{au_rmb_g:.2f}/克",
                "benchmark_label": f"COMEX 黄金按离岸汇率({fx_rate:.4f})折算",
                "benchmark_prob": 50.0,
                "benchmark_value_text": f"¥{comex_rmb_g:.2f}/克",
                "spread_pp": prem_pct,
                "abs_spread_pp": abs_prem,
                "net_edge_est_pp": round(max(abs_prem - 0.5, 0.0), 2),
                "signal_level": "ACTIONABLE" if abs_prem >= 1.5 else ("WATCH" if abs_prem >= 0.8 else "ALIGNED"),
                "direction": (
                    f"国内沪金相对外盘溢价 +{prem_pct:.2f}% (+¥{prem_rmb:.1f}/克)：反映境内避险买盘偏强，关注内外正套/溢价回落"
                    if prem_pct >= 0.8
                    else (
                        f"国内沪金相对外盘折价 {prem_pct:.2f}% (¥{prem_rmb:.1f}/克)：境内黄金显著便宜于国际金价，关注多沪金空外盘反套窗口"
                        if prem_pct <= -0.8
                        else f"沪金与 COMEX 折算价差 {prem_pct:+.2f}% (¥{prem_rmb:+.1f}/克)，处于正常波动区间"
                    )
                ),
                "formula": f"COMEX折算 = ${gc_usd_oz:,.1f}/oz × {fx_rate:.4f} ÷ 31.1035 = ¥{comex_rmb_g:.2f}/克 | 内外价差 = ¥{prem_rmb:+.2f}/克 ({prem_pct:+.2f}%)",
                "real_asset_ref": f"沪金 ¥{au_rmb_g:.1f} | COMEX ${gc_usd_oz:,.0f}",
                "pm_url": "https://finance.yahoo.com/quote/GC%3DF/",
                "benchmark_url": "https://polymarket.com/markets?_q=gold",
            }
        )

    # 3D. ★ WIND INSTITUTIONAL: Shanghai Crude (SC.INE) vs Brent Crude (B.IPE) Arbitrage Spread
    if "SC.INE" in wquotes and ("B.IPE" in wquotes or "CL=F" in qmap):
        sc_rmb = wquotes["SC.INE"]["price"]
        ref_is_brent = "B.IPE" in wquotes
        ext_usd = wquotes["B.IPE"]["price"] if ref_is_brent else qmap["CL=F"]["price"]
        ext_name = "布伦特原油" if ref_is_brent else "WTI原油"
        fx_rate = (
            wquotes["USDCNH.FX"]["price"]
            if "USDCNH.FX" in wquotes
            else (wquotes["USDCNY.FX"]["price"] if "USDCNY.FX" in wquotes else qmap.get("CNY=X", {}).get("price", 7.0))
        )
        ext_rmb = round(ext_usd * fx_rate, 2)
        prem_rmb = round(sc_rmb - ext_rmb, 2)
        prem_pct = round((sc_rmb / ext_rmb - 1.0) * 100.0, 2) if ext_rmb > 0 else 0.0
        abs_prem = abs(prem_pct)
        bar_dom = round(min(max(50.0 + prem_pct * 4.0, 8.0), 92.0), 2)

        signals.append(
            {
                "id": "fxcom-wind-crude-arb",
                "category": "fx_commodities",
                "category_cn": "外汇与大宗商品",
                "model_tier": "DIRECT_ARB",
                "display_unit": "%",
                "sub_type": f"能源内外盘直比 (上海原油 SC.INE vs {ext_name})",
                "title": f"原油内外盘价差：上海SC ¥{sc_rmb:.1f}/桶 vs {ext_name}折算 ¥{ext_rmb:.1f}/桶",
                "pm_label": f"上海国际能源 SC 主连 (日 {wquotes['SC.INE']['change_1d_pct']:+.2f}%)",
                "pm_prob": bar_dom,
                "pm_value_text": f"¥{sc_rmb:.1f}/桶",
                "benchmark_label": f"{ext_name} (${ext_usd:.2f}) 按汇率 {fx_rate:.4f} 折算",
                "benchmark_prob": 50.0,
                "benchmark_value_text": f"¥{ext_rmb:.1f}/桶",
                "spread_pp": prem_pct,
                "abs_spread_pp": abs_prem,
                "net_edge_est_pp": round(max(abs_prem - 1.5, 0.0), 2),
                "signal_level": "ACTIONABLE" if abs_prem >= 4.5 else ("WATCH" if abs_prem >= 2.2 else "ALIGNED"),
                "direction": (
                    f"上海 SC 原油相对{ext_name}溢价 +{prem_pct:.2f}% (+¥{prem_rmb:.1f}/桶)：计入运费/亚洲溢价偏高，警惕地缘缓和后溢价收敛"
                    if prem_pct >= 2.2
                    else (
                        f"上海 SC 原油相对{ext_name}贴水 {prem_pct:.2f}% (¥{prem_rmb:.1f}/桶)：内盘明显偏弱于外盘（内需担忧或贴水修复机会）"
                        if prem_pct <= -2.2
                        else f"SC 原油与{ext_name}折算价差 {prem_pct:+.2f}%，处于合理运费区间"
                    )
                ),
                "formula": f"{ext_name}折算 = ${ext_usd:.2f} × {fx_rate:.4f} = ¥{ext_rmb:.1f}/桶 | SC-外盘价差 = ¥{prem_rmb:+.1f}/桶 ({prem_pct:+.2f}%)",
                "real_asset_ref": f"SC ¥{sc_rmb:.1f} | {ext_name} ${ext_usd:.2f}",
                "pm_url": "https://polymarket.com/markets?_q=oil",
                "benchmark_url": "https://finance.yahoo.com/quote/CL%3DF/",
            }
        )

    # =========================================================================
    # CATEGORY 4: EQUITIES & SECTOR ETFs (China ETFs, SOXX, SPX, VIX)
    # =========================================================================
    # 4A. China Policy & Risk Premium vs KWEB / FXI / ASHR / SPX relative divergence
    if "KWEB" in qmap and "FXI" in qmap and "^GSPC" in qmap:
        kweb = qmap["KWEB"]
        fxi = qmap["FXI"]
        spx = qmap["^GSPC"]
        high_cn_policies = sum(1 for p in china_policies[:20] if p["impact_level"] == "HIGH")
        policy_bull_score = round(min(30.0 + high_cn_policies * 5.0, 88.0), 2)
        # Relative 5D alpha of China ETFs vs S&P 500
        cn_avg_5d = (kweb["change_5d_pct"] + fxi["change_5d_pct"]) / 2.0
        rel_alpha_5d = round(cn_avg_5d - spx["change_5d_pct"], 2)
        equity_priced_score = round(min(max(50.0 + rel_alpha_5d * 6.0, 8.0), 92.0), 2)
        spread = round(policy_bull_score - equity_priced_score, 2)
        abs_sp = abs(spread)

        signals.append(
            {
                "id": "eq-china-policy-vs-etf",
                "category": "equities",
                "category_cn": "股市与行业 ETF",
                "model_tier": "MACRO_DIVERGENCE",
                "sub_type": "中国政策催化密度 vs 中概/港股 ETF 相对定价",
                "title": "中国高频政策发布 vs KWEB/FXI 相对标普500超额收益",
                "pm_label": f"近期高影响政策密度 ({high_cn_policies}条核心政策)",
                "pm_prob": policy_bull_score,
                "benchmark_label": f"KWEB/FXI 相对 SPX 5D Alpha ({rel_alpha_5d:+.2f}%) 定价分位",
                "benchmark_prob": equity_priced_score,
                "spread_pp": spread,
                "abs_spread_pp": abs_sp,
                "net_edge_est_pp": round(max(abs_sp - 8.0, 0.0), 2),
                "signal_level": "WATCH" if abs_sp >= 15.0 else "ALIGNED",
                "direction": (
                    "国内政策催化密集但中概/港股相对美股跑输，关注预期差修复（KWEB/FXI/ASHR 左侧窗口）"
                    if spread > 15
                    else (
                        "中概/中国资产涨幅已显著领先标普500，警惕短期利好兑现"
                        if spread < -15
                        else "中国资产 ETF 定价与近期政策节奏基本同步"
                    )
                ),
                "formula": (
                    f"KWEB ${kweb['price']:.2f} (5D {kweb['change_5d_pct']:+.2f}%), "
                    f"FXI ${fxi['price']:.2f} (5D {fxi['change_5d_pct']:+.2f}%) vs "
                    f"SPX (5D {spx['change_5d_pct']:+.2f}%)"
                ),
                "real_asset_ref": f"KWEB ${kweb['price']:.2f} | FXI ${fxi['price']:.2f}",
                "pm_url": "https://polymarket.com/markets?_q=china",
                "benchmark_url": "https://finance.yahoo.com/quote/KWEB/",
            }
        )

    # 4B. Tech/AI Polymarket Pricing vs Nasdaq 100 / SOXX / VIX
    tech_ev = next(
        (e for e in pm_events if any(k in e["title"].lower() for k in ("nvidia", "largest company", "ai", "h100", "openai", "apple"))),
        None,
    )
    if tech_ev and "SOXX" in qmap and "^NDX" in qmap:
        soxx = qmap["SOXX"]
        ndx = qmap["^NDX"]
        vix = qmap.get("^VIX")
        top_m = tech_ev["markets"][0]
        pm_p = top_m["yes_prob"]
        # Semiconductor momentum strength mapped to 0-100 risk-on index
        tech_mkt_score = round(min(max(50.0 + soxx["change_5d_pct"] * 3.2 + ndx["change_5d_pct"] * 2.5, 10.0), 95.0), 2)
        spread = round(pm_p - tech_mkt_score, 2)
        abs_sp = abs(spread)
        signals.append(
            {
                "id": "eq-tech-pm-vs-soxx",
                "category": "equities",
                "category_cn": "股市与行业 ETF",
                "model_tier": "MACRO_DIVERGENCE",
                "sub_type": "AI/科技龙头预测市场 vs 半导体&纳指动量",
                "title": f"{tech_ev['title']} vs 费城半导体 SOXX & 纳指100",
                "pm_label": f"Polymarket ({top_m['label'][:32]})",
                "pm_prob": pm_p,
                "benchmark_label": f"SOXX(5D {soxx['change_5d_pct']:+.1f}%) & NDX(5D {ndx['change_5d_pct']:+.1f}%) 强势度",
                "benchmark_prob": tech_mkt_score,
                "spread_pp": spread,
                "abs_spread_pp": abs_sp,
                "net_edge_est_pp": round(max(abs_sp - 7.0, 0.0), 2),
                "signal_level": "WATCH" if abs_sp >= 14.0 else "ALIGNED",
                "direction": (
                    "预测市场对科技龙头共识极强，但半导体/纳指短线动量相对温和，关注现货补涨或赔率均值回归"
                    if spread > 14
                    else (
                        "半导体与纳指走势强劲，关注相关科技预测市场赔率滞后上修机会"
                        if spread < -14
                        else "科技预测市场赔率与纳指/半导体现货表现匹配"
                    )
                ),
                "formula": (
                    f"SOXX ${soxx['price']:.2f} (5D {soxx['change_5d_pct']:+.2f}%), "
                    f"NDX {ndx['price']:,.0f} (5D {ndx['change_5d_pct']:+.2f}%)"
                    + (f", VIX {vix['price']:.2f}" if vix else "")
                ),
                "real_asset_ref": f"SOXX ${soxx['price']:.2f} | NDX {ndx['price']:,.0f}",
                "pm_url": tech_ev["url"],
                "benchmark_url": "https://finance.yahoo.com/quote/SOXX/",
            }
        )

    # 4C. ★ WIND INSTITUTIONAL: China Equity Futures Basis (IF/IM) & 30Y CGB Futures (TL) vs Policy
    if "IF.CFE" in wquotes and "000300.SH" in wquotes:
        if_b_pct = wderived.get("if_basis_pct", 0.0)
        if_b_pts = wderived.get("if_basis_pts", 0.0)
        im_b_pct = wderived.get("im_basis_pct")
        im_b_pts = wderived.get("im_basis_pts")
        tl_q = wquotes.get("TL.CFE")
        t_q = wquotes.get("T.CFE")
        bar_fut = round(min(max(50.0 + if_b_pct * 15.0, 8.0), 92.0), 2)
        abs_basis = abs(if_b_pct)

        signals.append(
            {
                "id": "eq-wind-cn-basis-bond",
                "category": "equities",
                "category_cn": "股市与行业 ETF",
                "model_tier": "DIRECT_ARB",
                "display_unit": "%",
                "sub_type": "中国期现套利与股债定价 (IF/IM 基差 & 30Y 国债期货 TL)",
                "title": f"A股期现贴水监控：IF基差 {if_b_pts:+.1f}点 ({if_b_pct:+.2f}%)"
                + (f" | IM基差 {im_b_pct:+.2f}%" if im_b_pct is not None else ""),
                "pm_label": f"沪深300期货 IF ({wquotes['IF.CFE']['price']:.1f}, 日 {wquotes['IF.CFE']['change_1d_pct']:+.2f}%)",
                "pm_prob": bar_fut,
                "pm_value_text": f"{wquotes['IF.CFE']['price']:.1f}",
                "benchmark_label": f"沪深300现货指数 ({wquotes['000300.SH']['price']:.1f}, 日 {wquotes['000300.SH']['change_1d_pct']:+.2f}%)",
                "benchmark_prob": 50.0,
                "benchmark_value_text": f"{wquotes['000300.SH']['price']:.1f}",
                "spread_pp": if_b_pct,
                "abs_spread_pp": abs_basis,
                "net_edge_est_pp": round(max(abs_basis - 0.3, 0.0), 2),
                "signal_level": "ACTIONABLE" if abs_basis >= 1.2 else ("WATCH" if abs_basis >= 0.6 else "ALIGNED"),
                "direction": (
                    f"股指期货显著贴水 {if_b_pct:.2f}%（市场避险/对冲成本走高）：若政策面偏暖，关注多期货空现货或替代指数多头吃贴水机会"
                    if if_b_pct <= -0.6
                    else (
                        f"股指期货升水 +{if_b_pct:.2f}%：期货情绪乐观领先现货，关注正向期现套利空间"
                        if if_b_pct >= 0.6
                        else "IF 期现基差处于平水附近，股指期货与现货定价均衡"
                    )
                ),
                "formula": (
                    f"IF基差={if_b_pts:+.2f}点 ({if_b_pct:+.2f}%)"
                    + (f" | IM基差={im_b_pts:+.2f}点 ({im_b_pct:+.2f}%)" if im_b_pts is not None else "")
                    + (f" | 30Y国债期货 TL={tl_q['price']:.2f} ({tl_q['change_1d_pct']:+.2f}%)" if tl_q else "")
                    + (f" | 10Y国债 T={t_q['price']:.3f} ({t_q['change_1d_pct']:+.2f}%)" if t_q else "")
                ),
                "real_asset_ref": (
                    f"TL {tl_q['price']:.2f} | 恒科 {wquotes['HSTECH.HI']['price']:.0f}"
                    if tl_q and "HSTECH.HI" in wquotes
                    else f"IF {wquotes['IF.CFE']['price']:.1f}"
                ),
                "pm_url": "https://polymarket.com/markets?_q=china",
                "benchmark_url": "https://www.gov.cn/zhengce/zuixin/index.htm",
            }
        )

    # Sort signals: ACTIONABLE first, then WATCH, then by abs_spread_pp descending
    rank = {"ACTIONABLE": 0, "WATCH": 1, "ALIGNED": 2}
    signals.sort(key=lambda s: (rank.get(s["signal_level"], 9), -s["abs_spread_pp"]))

    actionable_cnt = sum(1 for s in signals if s["signal_level"] == "ACTIONABLE")
    watch_cnt = sum(1 for s in signals if s["signal_level"] == "WATCH")
    max_sp = max((s["abs_spread_pp"] for s in signals), default=0.0)
    avg_sp = round(sum(s["abs_spread_pp"] for s in signals) / len(signals), 2) if signals else 0.0

    return {
        "summary": {
            "total_pairs": len(signals),
            "actionable_count": actionable_cnt,
            "watch_count": watch_cnt,
            "max_abs_spread_pp": round(max_sp, 2),
            "avg_abs_spread_pp": avg_sp,
        },
        "signals": signals,
    }


def append_history(snapshot: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": snapshot["generated_at"],
        "summary": snapshot["arbitrage"]["summary"],
        "top_spreads": [
            {
                "id": s["id"],
                "spread_pp": s["spread_pp"],
                "pm_prob": s["pm_prob"],
                "benchmark_prob": s["benchmark_prob"],
            }
            for s in snapshot["arbitrage"]["signals"][:8]
        ],
    }
    with HISTORY_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def load_recent_history(limit: int = 24) -> list[dict[str, Any]]:
    if not HISTORY_PATH.exists():
        return []
    lines = HISTORY_PATH.read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except Exception:
            continue
    return out


def enrich_with_chinese_translations(
    trump_posts: list[dict[str, Any]],
    pm_events: list[dict[str, Any]],
    western_news: list[dict[str, Any]],
    arbitrage: dict[str, Any],
) -> dict[str, Any]:
    """Batch-translate all English content fields into Chinese with caching."""
    t0 = time.time()
    pool: list[str] = []

    for p in trump_posts:
        pool.append(p["title"])
        if p.get("content") and p["content"] != p["title"]:
            pool.append(p["content"][:420])

    for ev in pm_events:
        pool.append(ev["title"])
        for m in ev["markets"][:6]:
            if m.get("label"):
                pool.append(m["label"])

    for n in western_news:
        pool.append(n["title"])
        if n.get("summary"):
            pool.append(n["summary"][:280])

    for sig in arbitrage.get("signals", []):
        pool.append(sig["title"])
        pool.append(sig["pm_label"])

    tr = batch_translate(pool)

    def get_zh(text: str) -> str:
        s = (text or "").strip()
        return tr.get(s, s)

    for p in trump_posts:
        p["title_zh"] = get_zh(p["title"])
        if p.get("content") and p["content"] != p["title"]:
            p["content_zh"] = get_zh(p["content"][:420])
        else:
            p["content_zh"] = p["title_zh"]

    for ev in pm_events:
        ev["title_zh"] = get_zh(ev["title"])
        for m in ev["markets"]:
            m["label_zh"] = get_zh(m["label"]) if m.get("label") else ""

    for n in western_news:
        n["title_zh"] = get_zh(n["title"])
        n["summary_zh"] = get_zh(n["summary"][:280]) if n.get("summary") else ""

    # Cleanly localize Polymarket event names embedded in Arbitrage signal titles & labels
    pm_title_map = {ev["title"]: ev.get("title_zh", ev["title"]) for ev in pm_events}
    pm_sub_map = {}
    for ev in pm_events:
        for m in ev["markets"]:
            if m.get("label") and m.get("label_zh"):
                pm_sub_map[m["label"]] = m["label_zh"]

    def localize_mixed(s: str) -> str:
        out = s
        for en, zh in pm_title_map.items():
            if en in out and zh != en:
                out = out.replace(en, zh)
        for en, zh in pm_sub_map.items():
            if en in out and zh != en:
                out = out.replace(en, zh)
        # Replace month abbreviations in Fed decision titles
        mon_map = {
            " JAN ": " 1月 ", " FEB ": " 2月 ", " MAR ": " 3月 ", " APR ": " 4月 ",
            " MAY ": " 5月 ", " JUN ": " 6月 ", " JUL ": " 7月 ", " AUG ": " 8月 ",
            " SEP ": " 9月 ", " OCT ": " 10月 ", " NOV ": " 11月 ", " DEC ": " 12月 ",
        }
        for k, v in mon_map.items():
            out = out.replace(k, v)
        return out

    for sig in arbitrage.get("signals", []):
        sig["title_zh"] = localize_mixed(sig["title"])
        sig["pm_label_zh"] = localize_mixed(sig["pm_label"])
        sig["benchmark_label_zh"] = localize_mixed(sig["benchmark_label"])

    return {
        "source": "智能中文翻译引擎",
        "ok": True,
        "count": len(tr),
        "latency_ms": int((time.time() - t0) * 1000),
    }


_PM_US_IRAN_RE = re.compile(
    r"\b(iran|iranian|tehran|hormuz|khamenei|persian gulf|us\s*x\s*iran|israel\s*x\s*iran|strike on iran|iran nuclear)\b",
    re.I,
)
_PM_GEO_RE = re.compile(
    r"\b(war|ceasefire|ukraine|russia|taiwan|israel|gaza|nato|north korea|sanction|missile|invasion|military|"
    r"middle east|hezbollah|houthi|greenland|tariff|trade war|strait|blockade|airstrike|nuclear|troops|border)\b",
    re.I,
)
_PM_TECH_RE = re.compile(
    r"\b(ai|artificial intelligence|openai|anthropic|claude|gpt|gemini|nvidia|apple|tesla|meta|google|"
    r"microsoft|semiconductor|chip|tsmc|spacex|robot|deepseek|tiktok|largest company|tech|sam altman|"
    r"elon musk|jensen huang|ipo|starlink|quantum|autonomous|self-driving)\b",
    re.I,
)
_PM_EXCLUDE_NOISE_RE = re.compile(
    r"(\b(bitcoin|btc|ethereum|eth|solana|sol|dogecoin|xrp)\b.*\b(price|hit|above|below|reach)\b|"
    r"#\s*tweets|\btweets\b|\bpost(s)?\s+on\s+x\b|\btruth social\s+post|\bsay\s+during\b)",
    re.I,
)


def _classify_pm_focus(ev: dict[str, Any]) -> tuple[str, str] | None:
    """Strictly classify Polymarket event into US-Iran, Geopolitics, or Tech."""
    title = ev.get("title", "")
    slug = ev.get("slug", "")
    cat = (ev.get("category") or "").lower()
    hay = f"{title} {slug}"
    if _PM_EXCLUDE_NOISE_RE.search(hay):
        return None
    if _PM_US_IRAN_RE.search(hay):
        return ("us_iran", "美伊")
    if cat == "geopolitics" or _PM_GEO_RE.search(hay):
        return ("geopolitics", "地缘")
    if cat == "tech" or _PM_TECH_RE.search(hay):
        return ("tech", "科技")
    return None


def _load_pm_hot_history() -> dict[str, list[dict[str, Any]]]:
    try:
        if PM_HOT_HISTORY_PATH.exists():
            data = json.loads(PM_HOT_HISTORY_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_pm_hot_history(hist: dict[str, list[dict[str, Any]]]) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = PM_HOT_HISTORY_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, PM_HOT_HISTORY_PATH)
    except Exception:
        pass


def build_pm_hot_tracker(pm_events: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Build Top 5 Polymarket hot-topic tracker strictly limited to:
      - 美伊 (us_iran)
      - 地缘 (geopolitics)
      - 科技 (tech)
    Persists rolling probability & volume history to `data/pm_hot_history.json`
    and generates multi-level anomaly alerts (1h spike, 24h surge, 50% flip, volume spike).
    """
    now_iso = iso_now()
    candidates: list[tuple[str, str, dict[str, Any]]] = []
    for ev in pm_events:
        if not ev.get("markets"):
            continue
        cls = _classify_pm_focus(ev)
        if cls:
            candidates.append((cls[0], cls[1], ev))

    # Sort all qualifying candidates by 24h volume descending
    candidates.sort(key=lambda x: float(x[2].get("volume_24h") or 0.0), reverse=True)

    # Balanced Top 5: guarantee #1 hottest from each active focus bucket first, then fill by volume_24h
    picked: list[tuple[str, str, dict[str, Any]]] = []
    picked_ids: set[str] = set()
    for bucket in ("us_iran", "geopolitics", "tech"):
        for b_key, b_cn, ev in candidates:
            if b_key == bucket and ev["id"] not in picked_ids:
                picked.append((b_key, b_cn, ev))
                picked_ids.add(ev["id"])
                break
    for item in candidates:
        if len(picked) >= 5:
            break
        if item[2]["id"] not in picked_ids:
            picked.append(item)
            picked_ids.add(item[2]["id"])

    # Final display order: highest 24h volume first
    picked.sort(key=lambda x: float(x[2].get("volume_24h") or 0.0), reverse=True)
    picked = picked[:5]

    hist = _load_pm_hot_history()
    top5_out: list[dict[str, Any]] = []
    alerts_out: list[dict[str, Any]] = []
    breakdown = {"us_iran": 0, "geopolitics": 0, "tech": 0}

    for rank_idx, (focus_key, focus_cn, ev) in enumerate(picked, start=1):
        breakdown[focus_key] = breakdown.get(focus_key, 0) + 1
        mkts = ev["markets"]
        # Pick the most informative lead sub-market (active probability 2..98% with highest 24h vol)
        lead = next((m for m in mkts if 2.0 <= float(m.get("yes_prob", 0.0)) <= 98.0), mkts[0])
        yes_prob = round(float(lead.get("yes_prob") or 0.0), 2)
        chg_24h = round(float(lead.get("change_24h_pp") or 0.0), 2)
        chg_1h_api = round(float(lead.get("change_1h_pp") or 0.0), 2)
        vol_24h = round(float(ev.get("volume_24h") or 0.0), 2)
        liq = round(float(ev.get("liquidity") or 0.0), 2)

        h_key = f"{ev['id']}:{lead.get('id') or lead.get('label', '')[:24]}"
        series = list(hist.get(h_key, []))

        delta_last = 0.0
        vol_ratio = 1.0
        crossed_50 = False
        if series:
            prev_pt = series[-1]
            prev_prob = float(prev_pt.get("prob", yes_prob))
            delta_last = round(yes_prob - prev_prob, 2)
            if (prev_prob < 50.0 <= yes_prob) or (prev_prob > 50.0 >= yes_prob):
                crossed_50 = True
            vols = [float(p.get("vol_24h", 0.0)) for p in series[-12:] if float(p.get("vol_24h", 0.0)) > 0]
            if vols:
                avg_v = sum(vols) / len(vols)
                if avg_v > 0:
                    vol_ratio = round(vol_24h / avg_v, 2)

        # Also detect 24h 50% consensus flip
        prob_24h_ago = yes_prob - chg_24h
        if (prob_24h_ago < 50.0 <= yes_prob) or (prob_24h_ago > 50.0 >= yes_prob):
            crossed_50 = True

        # Fallback 1h delta from rolling history if API oneHourPriceChange is 0
        chg_1h = chg_1h_api
        if abs(chg_1h) < 0.05 and len(series) >= 2:
            # Find point ~60 min ago (or earliest available within recent points)
            ref_pt = series[max(0, len(series) - 6)]
            chg_1h = round(yes_prob - float(ref_pt.get("prob", yes_prob)), 2)

        # Append current point (dedup if same minute)
        if not series or series[-1].get("ts", "")[:16] != now_iso[:16]:
            series.append({"ts": now_iso, "prob": yes_prob, "vol_24h": vol_24h})
            series = series[-72:]
        else:
            series[-1] = {"ts": now_iso, "prob": yes_prob, "vol_24h": vol_24h}
        hist[h_key] = series

        # Evaluate anomaly severity & reasons
        reasons: list[str] = []
        severity = "NORMAL"

        if abs(chg_1h) >= 3.0:
            severity = "ALERT"
            reasons.append(f"近1小时急剧异动 {chg_1h:+.1f}pp")
        elif abs(delta_last) >= 2.5:
            severity = "ALERT"
            reasons.append(f"盘口短时突刺 {delta_last:+.1f}pp")

        if abs(chg_24h) >= 10.0:
            severity = "ALERT"
            reasons.append(f"24h 大幅重定价 {chg_24h:+.1f}pp")
        elif abs(chg_24h) >= 5.0:
            if severity == "NORMAL":
                severity = "WATCH"
            reasons.append(f"24h 显著波动 {chg_24h:+.1f}pp")

        if crossed_50:
            severity = "ALERT"
            reasons.append(f"突破 50% 共识反转线（现 {yes_prob:.1f}%）")

        if abs(chg_1h) >= 1.5 and abs(chg_1h) < 3.0:
            if severity == "NORMAL":
                severity = "WATCH"
            reasons.append(f"短线异动升温 {chg_1h:+.1f}pp")

        if vol_ratio >= 1.35 and len(series) >= 3:
            if severity == "NORMAL":
                severity = "WATCH"
            reasons.append(f"24h 成交放量 +{(vol_ratio - 1.0) * 100:.0f}%")

        # Build compact sparkline points for UI
        sparkline = [{"ts": p["ts"], "prob": float(p["prob"])} for p in series[-24:]]
        if len(sparkline) == 1 and abs(chg_24h) >= 0.1:
            # Anchor start with 24h-ago implied prob so first-run sparkline shows real 24h slope
            sparkline.insert(0, {"ts": "24h前", "prob": round(max(0.0, min(100.0, prob_24h_ago)), 2)})

        item_out = {
            "rank": rank_idx,
            "event_id": ev["id"],
            "focus_key": focus_key,
            "focus_cn": focus_cn,
            "title": ev["title"],
            "title_zh": ev.get("title_zh") or ev["title"],
            "url": ev["url"],
            "volume_24h": vol_24h,
            "liquidity": liq,
            "end_date": ev.get("end_date") or "",
            "lead_market": {
                "id": lead.get("id", ""),
                "label": lead.get("label") or lead.get("question") or "",
                "label_zh": lead.get("label_zh") or lead.get("label") or lead.get("question") or "",
                "yes_prob": yes_prob,
                "change_24h_pp": chg_24h,
                "change_1h_pp": chg_1h,
                "delta_last_pp": delta_last,
                "best_bid": round(float(lead.get("best_bid") or yes_prob), 2),
                "best_ask": round(float(lead.get("best_ask") or yes_prob), 2),
            },
            "sub_markets": [
                {
                    "id": sm.get("id", ""),
                    "label": sm.get("label") or sm.get("question") or "",
                    "label_zh": sm.get("label_zh") or sm.get("label") or sm.get("question") or "",
                    "yes_prob": round(float(sm.get("yes_prob") or 0.0), 2),
                    "change_24h_pp": round(float(sm.get("change_24h_pp") or 0.0), 2),
                }
                for sm in mkts[:3]
            ],
            "vol_ratio": vol_ratio,
            "anomaly_level": severity,
            "anomaly_reasons": reasons,
            "sparkline": sparkline,
            "tracked_points": len(series),
        }
        top5_out.append(item_out)

        if severity in ("ALERT", "WATCH"):
            alerts_out.append(
                {
                    "event_id": ev["id"],
                    "severity": severity,
                    "focus_key": focus_key,
                    "focus_cn": focus_cn,
                    "title_zh": item_out["title_zh"],
                    "lead_label_zh": item_out["lead_market"]["label_zh"],
                    "yes_prob": yes_prob,
                    "change_24h_pp": chg_24h,
                    "change_1h_pp": chg_1h,
                    "reason": " · ".join(reasons),
                    "ts": now_iso,
                    "url": ev["url"],
                }
            )

    # Prune stale keys not updated recently (keep at most 40 tracked keys)
    if len(hist) > 40:
        sorted_keys = sorted(hist.keys(), key=lambda k: (hist[k][-1].get("ts", "") if hist[k] else ""), reverse=True)
        hist = {k: hist[k] for k in sorted_keys[:40]}
    _save_pm_hot_history(hist)

    alerts_out.sort(key=lambda a: (0 if a["severity"] == "ALERT" else 1, -abs(a["change_24h_pp"])))
    alert_cnt = sum(1 for x in top5_out if x["anomaly_level"] == "ALERT")
    watch_cnt = sum(1 for x in top5_out if x["anomaly_level"] == "WATCH")
    max_24h = max((abs(x["lead_market"]["change_24h_pp"]) for x in top5_out), default=0.0)

    return {
        "updated_at": now_iso,
        "summary": {
            "tracked_count": len(top5_out),
            "alert_count": alert_cnt,
            "watch_count": watch_cnt,
            "max_abs_24h_pp": round(max_24h, 2),
            "breakdown": breakdown,
        },
        "alerts": alerts_out,
        "top5": top5_out,
    }


def _load_previous_snapshot() -> dict[str, Any]:
    try:
        if SNAPSHOT_PATH.exists():
            return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def run_collection() -> dict[str, Any]:
    t_start = time.time()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    prev = _load_previous_snapshot()

    source_specs = [
        ("quotes", "Yahoo Finance 行情", collect_market_quotes, prev.get("market_quotes", [])),
        ("deribit", "Deribit BTC 期权曲面", collect_deribit_surface, {"btc_spot": prev.get("deribit_btc_spot", 0.0), "options": []}),
        ("pm", "Polymarket Gamma API", collect_polymarket, prev.get("polymarket_events", [])),
        ("kalshi", "Kalshi v2 预测市场 API", collect_kalshi, prev.get("kalshi_events", [])),
        ("trump", "Trump X / Truth Social 追踪", collect_trump_feed, prev.get("trump_posts", [])),
        ("china", "中国重大政策雷达 (gov.cn/部委)", collect_china_policies, prev.get("china_policies", [])),
        ("news", "欧美主流财经 (Reuters/FT/BBG/TheInfo)", collect_western_news, prev.get("western_news", [])),
        ("wind", "中国债汇商与中美宏观库", collect_wind_bundle, prev.get("cn_institutional", {"enabled": False, "quotes": [], "macro_anchors": [], "derived": {}})),
    ]

    results: dict[str, Any] = {}
    statuses: dict[str, dict[str, Any]] = {}

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    try:
        fut_map = {ex.submit(fn): (key, label, fallback) for key, label, fn, fallback in source_specs}
        done, pending = concurrent.futures.wait(fut_map.keys(), timeout=22.0)

        for fut in done:
            key, label, fallback = fut_map[fut]
            try:
                data_val, st = fut.result()
                results[key] = data_val
                statuses[key] = st
            except Exception as exc:
                results[key] = fallback
                statuses[key] = {
                    "source": label,
                    "ok": False,
                    "count": len(fallback) if isinstance(fallback, list) else 0,
                    "error": f"降级沿用缓存({type(exc).__name__})",
                    "latency_ms": int((time.time() - t_start) * 1000),
                }

        for fut in pending:
            key, label, fallback = fut_map[fut]
            results[key] = fallback
            statuses[key] = {
                "source": label,
                "ok": False,
                "count": len(fallback) if isinstance(fallback, list) else 0,
                "error": "上游超时，已沿用上次缓存",
                "latency_ms": 22000,
            }
    finally:
        ex.shutdown(wait=False, cancel_futures=True)

    quotes = results["quotes"]
    deribit_surface = results["deribit"]
    pm_events = results["pm"]
    kalshi_events = results["kalshi"]
    trump_posts = results["trump"]
    china_policies = results["china"]
    western_news = results["news"]
    wind_bundle = results["wind"]

    st_quotes = statuses["quotes"]
    st_deribit = statuses["deribit"]
    st_pm = statuses["pm"]
    st_kalshi = statuses["kalshi"]
    st_trump = statuses["trump"]
    st_china = statuses["china"]
    st_news = statuses["news"]
    st_wind = statuses["wind"]

    arbitrage = compute_arbitrage_signals(
        quotes=quotes,
        pm_events=pm_events,
        kalshi_events=kalshi_events,
        deribit_surface=deribit_surface,
        trump_posts=trump_posts,
        china_policies=china_policies,
        western_news=western_news,
        wind_bundle=wind_bundle,
    )

    st_tr = enrich_with_chinese_translations(
        trump_posts=trump_posts,
        pm_events=pm_events,
        western_news=western_news,
        arbitrage=arbitrage,
    )

    pm_hot_tracker = build_pm_hot_tracker(pm_events)

    sources_health = [
        st_pm,
        st_kalshi,
        st_quotes,
        st_deribit,
        st_trump,
        st_china,
        st_news,
        st_tr,
    ]
    if wind_bundle.get("enabled"):
        sources_health.insert(3, st_wind)

    snapshot = {
        "generated_at": iso_now(),
        "duration_ms": int((time.time() - t_start) * 1000),
        "sources_health": sources_health,
        "market_quotes": quotes,
        "cn_institutional": wind_bundle,
        "deribit_btc_spot": deribit_surface.get("btc_spot", 0.0),
        "arbitrage": arbitrage,
        "pm_hot_tracker": pm_hot_tracker,
        "trump_posts": trump_posts,
        "polymarket_events": pm_events,
        "kalshi_events": kalshi_events,
        "china_policies": china_policies,
        "western_news": western_news,
    }

    append_history(snapshot)
    snapshot["history"] = load_recent_history(20)

    tmp_path = SNAPSHOT_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, SNAPSHOT_PATH)

    # Automatically mark-to-market & rebalance the live macro-hedge shadow portfolio
    try:
        from shadow_engine import sync_shadow_portfolio

        sync_shadow_portfolio(snapshot, rebalance=True)
    except Exception as exc:
        print(f"[WARN] shadow_engine sync skipped: {exc}", file=sys.stderr)
    try:
        from ratesfx_engine import sync as sync_ratesfx

        sync_ratesfx(snapshot, rebalance=True)
    except Exception as exc:
        print(f"[WARN] ratesfx_engine sync skipped: {exc}", file=sys.stderr)
    try:
        from briefing_engine import build_daily_briefing

        build_daily_briefing(snapshot)
    except Exception as exc:
        print(f"[WARN] briefing_engine sync skipped: {exc}", file=sys.stderr)

    return snapshot


if __name__ == "__main__":
    snap = run_collection()
    print(
        f"[OK] Snapshot generated in {snap['duration_ms']}ms -> {SNAPSHOT_PATH}\n"
        f"     Quotes={len(snap['market_quotes'])}, PM={len(snap['polymarket_events'])}, "
        f"Kalshi={len(snap['kalshi_events'])}, Trump={len(snap['trump_posts'])}, "
        f"ChinaPolicy={len(snap['china_policies'])}, WesternNews={len(snap['western_news'])}, "
        f"ArbSignals={len(snap['arbitrage']['signals'])}"
    )
    for s in snap["arbitrage"]["signals"]:
        print(
            f"  [{s['signal_level']:10s}] [{s['category']:14s}] {s['title']} | "
            f"PM={s['pm_prob']}% vs Bench={s['benchmark_prob']}% | Spread={s['spread_pp']:+.2f}pp"
        )
    sys.stdout.flush()
    os._exit(0)
