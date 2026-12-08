"""
POLYMACRO — Multi-Source Cross-Validated Daily Macro Briefing Engine.

Zero external dependencies beyond Python 3.12+ stdlib.
Clusters real-time items from `snapshot.json` (Western finance wire, China policies,
Trump feed, Polymarket/Kalshi odds, arbitrage radar, and live market quotes) into
2–3 high-conviction daily macro hotspots, builds a standardized 7-section auditable
intelligence brief per hotspot:
  1. 事实基线 (Fact Baseline)
  2. 市场共识 (Market Consensus)
  3. 核心分歧 (Core Divergence)
  4. 量化依据 (Quantitative Evidence)
  5. 支撑与反证 (Support & Counter-Evidence)
  6. 推演路径 (Scenario Paths)
  7. 可审计来源 (Auditable Sources with L1–L5 tier & stance tags)

Persists reverse-chronological daily issues to `data/daily_briefings.json` (up to 30 days).
Strictly grounded in live collected data; never fabricates prices, quotes, or sources.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from config import DATA_DIR, SNAPSHOT_PATH

BRIEFINGS_PATH = DATA_DIR / "daily_briefings.json"
BJ_TZ = timezone(timedelta(hours=8))

# Canonical macro themes with quadrant tags, keyword matchers, linked tickers, and scenario templates
THEME_SPECS: list[dict[str, Any]] = [
    {
        "key": "geo_oil_iran",
        "quadrant": "地缘",
        "secondary_quadrant": "原油",
        "domain_label": "地缘/原油",
        "name_cn": "美伊冲突与中东能源通道博弈",
        "keywords": re.compile(
            r"(iran|tehran|hormuz|israel|gaza|middle east|ceasefire|airstrike|missile|hezbollah|houthi|oil|crude|brent|wti|"
            r"伊朗|美伊|以色列|中东|霍尔木兹|停火|空袭|导弹|原油|油价|布伦特|航运|油轮)",
            re.I,
        ),
        "tickers": ["CL=F", "GC=F", "^VIX", "DX-Y.NYB"],
        "wind_codes": ["SC.INE", "B.IPE"],
        "arb_ids": ["fxcom-geo-oil-gold", "fxcom-wind-crude-arb"],
        "support_indicators": [
            "WTI / 布伦特原油 5 日涨幅持续扩大且恐慌指数 VIX 站上 20 以上",
            "Polymarket 美伊停火/升级盘口 24h 异动突破 10pp 且成交放量",
            "上海原油 SC 相对布伦特内外盘溢价显著走阔，反映亚洲运保溢价升温",
        ],
        "falsify_indicators": [
            "油价在突发新闻后冲高回落、日内收跌（市场对供给中断脱敏）",
            "Polymarket 停火延续概率企稳在 80% 以上且避险黄金同步走弱",
        ],
        "scenarios": [
            {"name": "基准情景（有限摩擦/拉锯）", "desc": "冲突维持在局部威慑与外交斡旋区间，原油维持风险溢价震荡，停火概率高位拉锯。", "assets": "CL=F、GC=F、SC.INE"},
            {"name": "升级情景（航道/设施受阻）", "desc": "霍尔木兹或能源设施遇袭引发油运保费飙升，原油与黄金脉冲上行、风险资产承压。", "assets": "做多 CL=F/GC=F、做多 ^VIX"},
            {"name": "缓和情景（停火协议落地）", "desc": "停火预期兑现触发地缘溢价快速回吐，原油与避险金价回撤，航空与风险偏好修复。", "assets": "空 CL=F、多停火 YES 合约"},
        ],
    },
    {
        "key": "ai_tech_semi",
        "quadrant": "AI",
        "secondary_quadrant": "宏观",
        "domain_label": "AI/科技",
        "name_cn": "AI 算力链、芯片管制与科技龙头博弈",
        "keywords": re.compile(
            r"(nvidia|jensen|chip|semiconductor|tsmc|openai|anthropic|claude|gpt|ai\b|artificial intelligence|apple|tesla|microsoft|google|meta|export control|megaspeed|deepseek|"
            r"英伟达|黄仁勋|芯片|半导体|算力|人工智能|出口管制|禁售|台积电|科技|大模型)",
            re.I,
        ),
        "tickers": ["SOXX", "^NDX", "^GSPC", "^VIX"],
        "wind_codes": ["HSTECH.HI", "000688.SH"],
        "arb_ids": ["eq-tech-pm-vs-soxx"],
        "support_indicators": [
            "费城半导体 SOXX 与纳指 100 出现明显背离或放量跳空",
            "欧美主流科技媒体（FT/彭博/The Information）与监管/国会听证密集交叉报道",
            "相关科技龙头 Polymarket 事件赔率 24h 出现 ≥5pp 重定价",
        ],
        "falsify_indicators": [
            "SOXX 维持强势多头趋势且 VIX 保持低位，说明基本面算力资本开支压倒短期监管噪音",
            "相关监管/合规报道无后续实体清单或正式罚单落地",
        ],
        "scenarios": [
            {"name": "基准情景（业绩与监管拉锯）", "desc": "AI 资本开支支撑硬件龙头估值，但对华出口合规与反垄断消息制造阶段性波动。", "assets": "SOXX、^NDX、HSTECH.HI"},
            {"name": "冲击情景（出口管制/合规升级）", "desc": "芯片禁售审查收紧引发供应链重估，半导体高估值板块回调、科创替代预期升温。", "assets": "空 SOXX、多 000688.SH"},
            {"name": "催化情景（模型/财报超预期）", "desc": "头部大模型或芯片指引超预期带动纳指与半导体突破上行。", "assets": "多 SOXX、多 ^NDX"},
        ],
    },
    {
        "key": "fed_rates_macro",
        "quadrant": "宏观",
        "secondary_quadrant": "利率",
        "domain_label": "宏观/利率",
        "name_cn": "美联储利率路径、美债曲线与美元流动性",
        "keywords": re.compile(
            r"(fed\b|fomc|powell|rate hike|rate cut|inflation|cpi|pce|treasury|yield|bond|recession|payroll|gdp|dollar|"
            r"美联储|议息|加息|降息|通胀|美债|收益率|流动性|美元|衰退|非农|利率)",
            re.I,
        ),
        "tickers": ["^TNX", "^IRX", "ZQ=F", "DX-Y.NYB", "JPY=X"],
        "wind_codes": ["TL.CFE", "T.CFE"],
        "arb_ids": ["rates-cme-zq-vs-pm", "rates-fed-cross-DEC-HIKE_25+", "rates-bond-curve-vs-pm"],
        "support_indicators": [
            "美债 10Y 收益率突破关键整数位且 10Y-3M 曲线斜率显著陡峭化",
            "Polymarket 与 Kalshi 议息赔率同步向单一决议收敛（>90%）",
            "美元指数 DXY 与 USD/JPY 随利率预期同向强化",
        ],
        "falsify_indicators": [
            "核心 PCE / CPI 或就业数据走软导致美债长端收益率快速回落",
            "CME 联邦基金期货远月斜率与预测市场预期出现实质性反向背离",
        ],
        "scenarios": [
            {"name": "基准情景（鹰派高位锚定）", "desc": "短端利率按议息共识落地，长端美债反映通胀与期限溢价高位震荡。", "assets": "^TNX、ZQ=F、DX-Y.NYB"},
            {"name": "再通胀情景（利率二次上冲）", "desc": "通胀粘性迫使远月利率路径上修，压制长久期成长股并推升美元。", "assets": "空美债久期、多 DXY"},
            {"name": "转鸽情景（增长放缓）", "desc": "经济数据转弱引发降息重定价，美债收益率回落、黄金与成长股受益。", "assets": "多美债、多 GC=F"},
        ],
    },
    {
        "key": "china_policy_fx",
        "quadrant": "宏观",
        "secondary_quadrant": "中国政策",
        "domain_label": "中国政策/汇市",
        "name_cn": "中国高频政策催化、资本市场监管与人民币锚",
        "keywords": re.compile(
            r"(china|chinese|beijing|pboc|csrc|ndrc|yuan|renminbi|tariff|trade war|stimulus|hong kong|"
            r"中国|央行|证监会|发改委|国务院|财政部|逆回购|降准|政策|人民币|关税|内幕交易|老鼠仓|中概|A股|沪深300)",
            re.I,
        ),
        "tickers": ["CNY=X", "KWEB", "FXI", "ASHR", "^HSI"],
        "wind_codes": ["USDCNH.FX", "USDCNY.FX", "IF.CFE", "000300.SH", "TL.CFE"],
        "arb_ids": ["eq-china-policy-vs-etf", "fxcom-trump-tariff-cny", "eq-wind-cn-basis-bond"],
        "support_indicators": [
            "央行/国务院/证监会核心政策高频密集落地，且离岸-在岸人民币点差收窄",
            "中概互联 KWEB / FXI 相对标普 500 的 5 日超额收益开始由负转正",
            "IF 股指期货贴水收窄且 30Y 国债期货 TL 情绪趋稳",
        ],
        "falsify_indicators": [
            "外媒对华关税/出口管制升温导致离岸 CNH 快速走贬、中概持续跑输美股",
            "股指期货贴水重新扩大至 -1.2% 以下，表明机构对冲避险需求上升",
        ],
        "scenarios": [
            {"name": "基准情景（内稳外扰结构震荡）", "desc": "国内流动性呵护与资本市场制度完善托底，外部关税言论制造波段扰动。", "assets": "KWEB、FXI、IF.CFE、USDCNH"},
            {"name": "修复情景（政策落地+预期差收敛）", "desc": "财政/货币发力带动中概相对标普补涨、IF 期现贴水快速收敛。", "assets": "多 KWEB/FXI 空 ^GSPC、多 IF 空现货"},
            {"name": "承压情景（外部关税升级）", "desc": "贸易摩擦预期升温推动美元走强、离岸人民币与周期金属承压。", "assets": "多 DXY/USDCNH、空 HG=F"},
        ],
    },
    {
        "key": "commodities_gold_copper",
        "quadrant": "大宗商品",
        "secondary_quadrant": "宏观",
        "domain_label": "大宗商品/避险",
        "name_cn": "黄金内外盘价差、铜周期定价与避险轮动",
        "keywords": re.compile(
            r"(gold|copper|commodity|commodities|metals|bullion|mining|iron ore|steel|supply|tariff|"
            r"黄金|沪金|金价|铜|沪铜|大宗商品|螺纹|铁矿|避险|通胀)",
            re.I,
        ),
        "tickers": ["GC=F", "HG=F", "DX-Y.NYB", "CL=F"],
        "wind_codes": ["AU.SHF", "CU.SHF", "RB.SHF", "I.DCE"],
        "arb_ids": ["fxcom-wind-gold-arb"],
        "support_indicators": [
            "COMEX 黄金与沪金内外盘价差突破 ±0.8% 摩擦带",
            "黄金（避险/利率锚）与铜（工业周期锚）走势显著分化",
            "实际利率预期与美元指数变动驱动贵金属仓位再平衡",
        ],
        "falsify_indicators": [
            "沪金与 COMEX 折算价差维持在 ±0.5% 内窄幅波动（无跨市套利空间）",
            "美元指数大幅飙升压制全商品板块同步回调",
        ],
        "scenarios": [
            {"name": "基准情景（高位宽幅震荡）", "desc": "避险买盘与高实际利率拉锯，黄金维持高位波动、内外盘围绕平价摆动。", "assets": "GC=F、AU.SHF、HG=F"},
            {"name": "避险情景（滞胀/冲突共振）", "desc": "地缘或信用风险驱动黄金领涨、铜金比走弱。", "assets": "多 GC=F、空 HG=F"},
            {"name": "复苏情景（工业补库）", "desc": "制造业预期回暖推动铜价跑赢黄金，顺周期商品修复。", "assets": "多 HG=F/CU.SHF"},
        ],
    },
    {
        "key": "geopolitics_global",
        "quadrant": "地缘",
        "secondary_quadrant": "宏观",
        "domain_label": "地缘/全球博弈",
        "name_cn": "俄欧安全局势、美欧贸易与大国地缘风险重定价",
        "keywords": re.compile(
            r"(russia|ukraine|nato|europe|eu\b|taiwan|north korea|military|troops|sanction|greenland|trump|white house|"
            r"俄罗斯|乌克兰|欧洲|欧盟|北约|台湾|军事|制裁|特朗普|白宫|地缘)",
            re.I,
        ),
        "tickers": ["^VIX", "GC=F", "DX-Y.NYB", "^GSPC"],
        "wind_codes": ["HSI.HI"],
        "arb_ids": ["fxcom-geo-oil-gold", "fxcom-trump-tariff-cny"],
        "support_indicators": [
            "Polymarket 地缘军事/冲突类合约 24h 出现 ≥10pp 大幅重定价",
            "欧美主流媒体与特朗普公开表态在 24 小时内形成密集交叉报道",
        ],
        "falsify_indicators": [
            "恐慌指数 VIX 维持 20 以下且标普 500 保持平稳，显示地缘事件未触发系统性去风险",
            "冲突概率在预测市场大幅回落，市场重新计价谈判/缓和窗口",
        ],
        "scenarios": [
            {"name": "基准情景（外交博弈为主）", "desc": "言辞博弈频繁但实质性军事外溢受控，市场脉冲反应后回归基本面。", "assets": "^VIX、GC=F、DX-Y.NYB"},
            {"name": "尾部情景（冲突实质升级）", "desc": "区域安全摩擦升级推升避险美元、黄金与波动率，压制欧亚风险资产。", "assets": "多 GC=F、多 ^VIX"},
            {"name": "缓和情景（谈判信号强化）", "desc": "和谈或停火预期升温，风险溢价快速消退，权益资产估值修复。", "assets": "多 ^GSPC、空 ^VIX"},
        ],
    },
]

# Source Layer & Stance Metadata (5-Layer Architecture mapped to POLYMACRO live feeds)
FIVE_LAYER_SOURCES: list[dict[str, Any]] = [
    {
        "layer": "L1",
        "layer_name": "深度分析与框架骨架",
        "role": "提供宏观传导链条、政策深层意图与产业格局分析",
        "sources": [
            {"name": "金融时报 Financial Times", "coverage": "全球宏观、欧亚政治经济、跨国资本与监管", "stance": "欧洲/伦敦金融城自由市场视角，偏重制度与合规风险"},
            {"name": "The Information", "coverage": "硅谷 AI 龙头、算力供应链与科技高管动态", "stance": "美国一线科技产业深度调查视角，对科技巨头内幕敏感"},
        ],
    },
    {
        "layer": "L2",
        "layer_name": "通讯社与实时财经快讯",
        "role": "锁定突发事件时间轴、硬事实基线与一线权威报价",
        "sources": [
            {"name": "路透 Reuters", "coverage": "全球突发地缘、央行表态、大宗商品与企业快讯", "stance": "中性通讯社事实口径，强调多方信源交叉核实"},
            {"name": "彭博 Bloomberg", "coverage": "美债利率、华尔街机构预期、科技与大宗交易动态", "stance": "华尔街买方/交易台视角，侧重资产定价与政策冲击"},
        ],
    },
    {
        "layer": "L3",
        "layer_name": "官方政策与当事方一手源",
        "role": "捕捉政策制定者与核心当事方的直接意图（必须标注立场）",
        "sources": [
            {"name": "中国政府网 / 央行 / 发改委 / 证监会 / 新华社", "coverage": "中国货币财政政策、资本市场监管与产业规划", "stance": "中国官方权威政策发布口径，代表境内政策底线与方向"},
            {"name": "特朗普 X / Truth Social 追踪", "coverage": "美国关税、对华政策、地缘斡旋、加密与美联储表态", "stance": "白宫/特朗普本人强立场表态，常引发短线风险溢价脉冲"},
        ],
    },
    {
        "layer": "L4",
        "layer_name": "跨市场真金白银概率共识",
        "role": "用真金白银交易出的隐含概率检验新闻叙事，识别共识与分歧",
        "sources": [
            {"name": "Polymarket Gamma API", "coverage": "美联储议息、美伊/俄欧地缘、AI 科技与加密关键事件", "stance": "全球链上事件交易者实时赔率，反应极快但偶有散户偏差"},
            {"name": "Kalshi v2 合规预测市场", "coverage": "美国联邦基金利率、CPI 通胀与宏观事件", "stance": "美国 CFTC 监管合规盘口，用于跨所交叉验证防伪套利"},
            {"name": "Deribit BTC 期权曲面 / CME 联邦基金期货", "coverage": "隐含波动率曲面（BS 障碍概率）与机构利率期货曲线", "stance": "专业机构做市商衍生品定价，作为纠偏预测市场的核心基准"},
        ],
    },
    {
        "layer": "L5",
        "layer_name": "全球与境内硬行情事实锚",
        "role": "用高频现货、期货、汇率与利差数据证伪或确认宏大叙事",
        "sources": [
            {"name": "Yahoo Finance 全球资产基准（22 标的）", "coverage": "美债 10Y/3M、DXY、原油、黄金、铜、标普/纳指/SOXX、中概 ETF、VIX", "stance": "全球二级市场客观价格与 20 日实现波动率，验证市场是否真金白银买单"},
            {"name": "中国债汇商与中美官方宏观库", "coverage": "30Y/10Y 国债期货、IF/IM 基差、离在岸人民币、沪金/SC 原油、中美利差与 CPI/PMI", "stance": "境内机构级实时价格与官方宏观锚，用于衡量内外盘真实价差"},
        ],
    },
]

TICKER_CN: dict[str, str] = {
    "CL=F": "WTI原油",
    "GC=F": "COMEX黄金",
    "HG=F": "COMEX铜",
    "^TNX": "美债10Y",
    "^IRX": "美债3M",
    "ZQ=F": "联储期货ZQ",
    "DX-Y.NYB": "美元DXY",
    "CNY=X": "美元/人民币",
    "JPY=X": "美元/日元",
    "^GSPC": "标普500",
    "^NDX": "纳指100",
    "SOXX": "费城半导体",
    "^VIX": "恐慌VIX",
    "KWEB": "中概KWEB",
    "FXI": "中国大盘FXI",
    "ASHR": "沪深300ETF",
    "^HSI": "恒生指数",
    "BTC-USD": "比特币",
}


def _fmt_quote_chip(q: dict[str, Any]) -> str:
    sym = q["symbol"]
    name = TICKER_CN.get(sym, q.get("name_cn") or sym)
    unit = q.get("unit", "")
    p = float(q.get("price") or 0.0)
    chg = float(q.get("change_1d_pct") or 0.0)
    if unit == "%":
        val = f"{p:.2f}%"
    elif unit == "$":
        val = f"${p:,.0f}" if p >= 1000 else f"${p:.2f}"
    elif unit == "fx":
        val = f"{p:.4f}"
    else:
        val = f"{p:,.1f}" if p >= 100 else f"{p:.2f}"
    return f"{name} {val} ({chg:+.1f}%)"


def _source_layer_tag(kind: str, source: str) -> tuple[str, str]:
    if kind == "western":
        if source in ("FT", "金融时报 FT", "The Information"):
            return ("L1 深度分析", "欧美主流深度媒体")
        return ("L2 通讯社快讯", "国际主流财经通讯社")
    if kind == "china":
        return ("L3 中国官方政策", "中国政府/部委权威发布")
    if kind == "trump":
        return ("L3 当事方表态", "特朗普公开社交/政策表态")
    if kind == "polymarket":
        return ("L4 预测市场定价", "链上真金白银赔率共识")
    return ("L5 市场硬数据", "实时行情基准")


def _load_existing_briefings() -> dict[str, Any]:
    try:
        if BRIEFINGS_PATH.exists():
            data = json.loads(BRIEFINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("issues"), list):
                return data
    except Exception:
        pass
    return {"updated_at": "", "issues": [], "source_layers": FIVE_LAYER_SOURCES}


def _save_briefings(payload: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = BRIEFINGS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, BRIEFINGS_PATH)


def build_daily_briefing(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Synthesize today's multi-source cross-validated briefing and upsert into daily archive."""
    now_utc = datetime.now(timezone.utc)
    now_bj = now_utc.astimezone(BJ_TZ)
    date_str = now_bj.strftime("%Y-%m-%d")
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    qmap = {q["symbol"]: q for q in snapshot.get("market_quotes", [])}
    wquotes = {q["code"]: q for q in (snapshot.get("cn_institutional") or {}).get("quotes", [])}
    wderived = (snapshot.get("cn_institutional") or {}).get("derived", {})
    arb_map = {s["id"]: s for s in (snapshot.get("arbitrage") or {}).get("signals", [])}
    pm_hot_top5 = (snapshot.get("pm_hot_tracker") or {}).get("top5", [])

    # Normalize all auditable items from live snapshot
    unified_items: list[dict[str, Any]] = []
    for n in snapshot.get("western_news", []):
        src = n.get("source_cn") or n.get("source") or "欧美财经"
        layer, stance = _source_layer_tag("western", n.get("source") or src)
        unified_items.append(
            {
                "kind": "western",
                "source_channel": f"western:{n.get('source', 'other')}",
                "source": src,
                "layer": layer,
                "stance": stance,
                "title": n.get("title_zh") or n.get("title") or "",
                "title_en": n.get("title") or "",
                "summary": n.get("summary_zh") or n.get("summary") or "",
                "url": n.get("url") or "",
                "published_at": n.get("published_at") or now_iso,
                "impact": n.get("impact_level") or "MEDIUM",
            }
        )
    for c in snapshot.get("china_policies", []):
        src = c.get("agency") or "中国部委"
        layer, stance = _source_layer_tag("china", src)
        unified_items.append(
            {
                "kind": "china",
                "source_channel": f"china:{src}",
                "source": src,
                "layer": layer,
                "stance": stance,
                "title": c.get("title") or "",
                "title_en": "",
                "summary": c.get("summary") or "",
                "url": c.get("url") or "",
                "published_at": c.get("published_at") or now_iso,
                "impact": c.get("impact_level") or "MEDIUM",
            }
        )
    for p in snapshot.get("trump_posts", []):
        layer, stance = _source_layer_tag("trump", "特朗普")
        unified_items.append(
            {
                "kind": "trump",
                "source_channel": "trump:feed",
                "source": "特朗普动态",
                "layer": layer,
                "stance": stance,
                "title": p.get("title_zh") or p.get("title") or "",
                "title_en": p.get("title") or "",
                "summary": p.get("content_zh") or p.get("content") or "",
                "url": p.get("url") or "",
                "published_at": p.get("published_at") or now_iso,
                "impact": p.get("impact_level") or "LOW",
            }
        )

    # Score every canonical macro theme by cross-source breadth + Polymarket + arbitrage signals
    scored_themes: list[tuple[float, dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]] = []
    for spec in THEME_SPECS:
        kw: re.Pattern[str] = spec["keywords"]
        matched_news: list[dict[str, Any]] = []
        seen_titles: set[str] = set()
        for it in unified_items:
            title_hay = f"{it['title']} {it['title_en']}"
            sum_hay = it["summary"]
            title_hit = bool(kw.search(title_hay))
            sum_hit = bool(kw.search(sum_hay))
            if not (title_hit or sum_hit):
                continue
            # Exclude obvious off-region noise from Fed/US rates theme (e.g. India RBI hike)
            if spec["key"] == "fed_rates_macro" and re.search(r"(india|rbi|印度)", title_hay, re.I) and not re.search(r"(fed|fomc|us |美联储|美债)", title_hay, re.I):
                continue
            if spec["key"] == "china_policy_fx" and not title_hit and it["kind"] != "china":
                continue
            key_t = re.sub(r"\W+", "", it["title"])[:10].lower()
            if key_t in seen_titles:
                continue
            seen_titles.add(key_t)
            item_copy = dict(it)
            item_copy["_title_hit"] = 1 if title_hit else 0
            matched_news.append(item_copy)

        matched_pm: list[dict[str, Any]] = []
        for ev in snapshot.get("polymarket_events", []):
            hay = f"{ev.get('title', '')} {ev.get('title_zh', '')} {ev.get('slug', '')}"
            if kw.search(hay) and ev.get("markets"):
                matched_pm.append(ev)
        matched_pm.sort(key=lambda e: float(e.get("volume_24h") or 0.0), reverse=True)

        matched_arbs = [arb_map[aid] for aid in spec["arb_ids"] if aid in arb_map]

        # Distinct source channels count (real cross-validation breadth)
        channels = {it["source_channel"] for it in matched_news}
        if matched_pm:
            channels.add("polymarket:gamma")
        if matched_arbs:
            channels.add("quant:arb_radar")

        high_cnt = sum(1 for it in matched_news if it["impact"] == "HIGH")
        pm_alert_bonus = 3.0 if any(
            kw.search(f"{hp.get('title', '')} {hp.get('title_zh', '')}") and hp.get("anomaly_level") == "ALERT"
            for hp in pm_hot_top5
        ) else 0.0
        arb_bonus = sum(2.5 if a["signal_level"] == "ACTIONABLE" else 1.0 for a in matched_arbs)

        score = len(channels) * 3.0 + min(len(matched_news), 8) * 0.9 + high_cnt * 1.5 + pm_alert_bonus + arb_bonus
        if len(channels) >= 2 and (matched_news or matched_pm):
            scored_themes.append((score, spec, matched_news, matched_pm, matched_arbs))

    scored_themes.sort(key=lambda x: x[0], reverse=True)
    top_themes = scored_themes[:3]

    hotspots: list[dict[str, Any]] = []
    used_lead_urls: set[str] = set()
    for idx, (_, spec, matched_news, matched_pm, matched_arbs) in enumerate(top_themes, start=1):
        # Prioritize title-matched, domain-native, HIGH impact & recent items; avoid repeating the same lead across hotspots
        matched_news.sort(
            key=lambda x: (
                1 if (spec["key"] == "china_policy_fx" and x["kind"] == "china") else 0,
                x.get("_title_hit", 0),
                1 if x["impact"] == "HIGH" else 0,
                x["published_at"],
            ),
            reverse=True,
        )
        lead_news = next((x for x in matched_news if x.get("url") not in used_lead_urls), matched_news[0] if matched_news else None)
        if lead_news and lead_news.get("url"):
            used_lead_urls.add(lead_news["url"])
        lead_pm = matched_pm[0] if matched_pm else None
        lead_arb = matched_arbs[0] if matched_arbs else None

        distinct_sources = sorted({it["source"] for it in matched_news})
        if lead_pm:
            distinct_sources.append("Polymarket")
        if lead_arb:
            distinct_sources.append("跨市场套利雷达")
        cross_count = max(len(distinct_sources), 2)

        # Build concise headline grounded in top real event
        if lead_news:
            raw_lead = lead_news["title"].split(" - ")[0].strip()
            headline = f"{spec['name_cn']}：{raw_lead[:34]}{'…' if len(raw_lead) > 34 else ''}"
        else:
            headline = spec["name_cn"]

        # Build 3–4 hard-number Fact Chips from real live quotes & PM odds
        fact_chips: list[str] = []
        for sym in spec["tickers"]:
            if sym in qmap and len(fact_chips) < 3:
                fact_chips.append(_fmt_quote_chip(qmap[sym]))
        if lead_pm and lead_pm.get("markets"):
            # Pick the most prominent active market (highest probability among 2..99% outcomes)
            active_mkts = [m for m in lead_pm["markets"] if 2.0 <= float(m.get("yes_prob") or 0) <= 99.0]
            m0 = max(active_mkts, key=lambda m: float(m.get("yes_prob") or 0)) if active_mkts else lead_pm["markets"][0]
            ev_short = (lead_pm.get("title_zh") or lead_pm["title"])[:10].rstrip("？?… ")
            lbl = (m0.get("label_zh") or m0.get("label") or "")[:10]
            chip_lbl = lbl if lbl and not lbl.startswith("202") else ev_short
            fact_chips.append(f"PM {chip_lbl} {float(m0['yes_prob']):.1f}% ({float(m0.get('change_24h_pp') or 0):+.1f}pp)")
        elif spec["key"] == "china_policy_fx" and "cnh_cny_pips" in wderived:
            fact_chips.append(f"CNH-CNY {float(wderived['cnh_cny_pips']):+.0f}点")
        elif spec["key"] == "geo_oil_iran" and "SC.INE" in wquotes:
            fact_chips.append(f"上海SC ¥{wquotes['SC.INE']['price']:.1f}")
        fact_chips = fact_chips[:4]

        # Build 3-line editorial summary
        summary_parts: list[str] = []
        if lead_news:
            summary_parts.append(f"多家信源聚焦「{lead_news['title'][:46]}」等动态（共覆盖 {len(matched_news)} 条关联情报）。")
        if lead_pm and lead_pm.get("markets"):
            m0 = lead_pm["markets"][0]
            summary_parts.append(
                f"预测市场「{lead_pm.get('title_zh') or lead_pm['title']}」当前主盘口赔率为 {float(m0['yes_prob']):.1f}%（24h {float(m0.get('change_24h_pp') or 0):+.1f}pp）。"
            )
        if lead_arb:
            unit = lead_arb.get("display_unit") or "pp"
            summary_parts.append(
                f"跨市场量化监测显示实时价差 {float(lead_arb['spread_pp']):+.2f}{unit}，{lead_arb['direction'][:48]}。"
            )
        summary = "".join(summary_parts) or f"围绕{spec['name_cn']}的多源交叉跟踪与资产定价监测。"

        # Build full 7-section auditable deep-dive report
        # 1. 事实基线
        facts_baseline: list[str] = []
        for sym in spec["tickers"][:3]:
            if sym in qmap:
                q = qmap[sym]
                facts_baseline.append(
                    f"{TICKER_CN.get(sym, sym)} 最新报价 {_fmt_quote_chip(q)}，5日变动 {float(q.get('change_5d_pct') or 0):+.2f}%。"
                )
        for it in matched_news[:2]:
            facts_baseline.append(f"[{it['source']}] {it['title']}")

        # 2. 市场共识
        if lead_pm and lead_pm.get("markets"):
            m0 = lead_pm["markets"][0]
            consensus = (
                f"预测市场当前对「{lead_pm.get('title_zh') or lead_pm['title']} ({m0.get('label_zh') or m0.get('label')})」"
                f"给出 {float(m0['yes_prob']):.1f}% 的隐含概率（24h 成交 ${float(lead_pm.get('volume_24h') or 0):,.0f}），"
                f"成为该主线最直接的真金白银共识锚。"
            )
        elif spec["tickers"] and spec["tickers"][0] in qmap:
            q0 = qmap[spec["tickers"][0]]
            consensus = (
                f"现货与期货基准中，{TICKER_CN.get(q0['symbol'], q0['symbol'])} 近 5 日变动 {float(q0.get('change_5d_pct') or 0):+.2f}%，"
                f"反映主流资金正沿{spec['name_cn']}主线进行再平衡定价。"
            )
        else:
            consensus = f"多家主流媒体与官方口径集中聚焦{spec['name_cn']}，市场短期波动率抬升。"

        # 3. 核心分歧
        if lead_arb:
            unit = lead_arb.get("display_unit") or "pp"
            divergence = (
                f"跨市场定价出现显著分歧：{lead_arb.get('title_zh') or lead_arb['title']} 实时价差为 "
                f"{float(lead_arb['spread_pp']):+.2f}{unit}（{lead_arb['signal_level']}）。"
                f"量化解读：{lead_arb['direction']}"
            )
        elif len(matched_news) >= 2:
            divergence = (
                f"不同信息层侧重点分化：一方面 {matched_news[0]['source']} 聚焦「{matched_news[0]['title'][:32]}」，"
                f"另一方面 {matched_news[1]['source']} 关注「{matched_news[1]['title'][:32]}」，资产端尚未形成单边一致性定价。"
            )
        else:
            divergence = "消息面情绪升温速度与现货资产实际涨跌幅之间存在时滞，需警惕预期抢跑或滞后补涨。"

        # 4. 量化依据
        quant_evidence: list[str] = []
        for a in matched_arbs[:2]:
            quant_evidence.append(f"{a.get('title_zh') or a['title']}：{a.get('formula') or ''}")
        if lead_pm:
            quant_evidence.append(
                f"Polymarket 流动性 ${float(lead_pm.get('liquidity') or 0):,.0f}，24h 成交量 ${float(lead_pm.get('volume_24h') or 0):,.0f}。"
            )
        if not quant_evidence:
            quant_evidence.append(f"本专题共聚合 {cross_count} 类独立信源与 {len(fact_chips)} 组实时行情锚点。")

        # 7. 可审计来源
        auditable_sources: list[dict[str, str]] = []
        for it in matched_news[:6]:
            auditable_sources.append(
                {
                    "layer": it["layer"],
                    "source": it["source"],
                    "stance": it["stance"],
                    "title": it["title"],
                    "url": it["url"],
                    "published_at": it["published_at"],
                }
            )
        if lead_pm:
            auditable_sources.append(
                {
                    "layer": "L4 预测市场定价",
                    "source": "Polymarket",
                    "stance": "链上真金白银赔率",
                    "title": lead_pm.get("title_zh") or lead_pm["title"],
                    "url": lead_pm.get("url") or "https://polymarket.com",
                    "published_at": now_iso,
                }
            )

        hotspots.append(
            {
                "id": f"{date_str}-{spec['key']}",
                "index_label": f"热点 {idx:02d}",
                "theme_key": spec["key"],
                "quadrant": spec["quadrant"],
                "secondary_quadrant": spec["secondary_quadrant"],
                "domain_label": spec["domain_label"],
                "cross_source_count": cross_count,
                "headline": headline,
                "summary": summary,
                "fact_chips": fact_chips,
                "sections": {
                    "facts_baseline": facts_baseline,
                    "consensus": consensus,
                    "divergence": divergence,
                    "quant_evidence": quant_evidence,
                    "support_indicators": spec["support_indicators"],
                    "falsify_indicators": spec["falsify_indicators"],
                    "scenarios": spec["scenarios"],
                    "auditable_sources": auditable_sources,
                },
            }
        )

    # One-sentence daily macro synthesis
    if len(hotspots) >= 2:
        daily_thesis = (
            f"{hotspots[0]['domain_label']}（{hotspots[0]['cross_source_count']}源交叉）与"
            f"{hotspots[1]['domain_label']}（{hotspots[1]['cross_source_count']}源交叉）构成今日全球资产定价与跨市场博弈的双核心主线。"
        )
    elif hotspots:
        daily_thesis = f"今日市场高度聚焦「{hotspots[0]['headline']}」，多源交叉信号密集共振。"
    else:
        daily_thesis = "今日全球宏观与跨市场信号相对平稳，维持多源监控。"

    # Upsert into archive (preserving historical daily issues!)
    archive = _load_existing_briefings()
    issues: list[dict[str, Any]] = archive.get("issues", [])
    existing_idx = next((i for i, iss in enumerate(issues) if iss.get("date") == date_str), None)

    if existing_idx is not None:
        issue_no = int(issues[existing_idx].get("issue_no") or (len(issues) - existing_idx))
    else:
        max_no = max((int(iss.get("issue_no") or 0) for iss in issues), default=0)
        issue_no = max_no + 1

    today_issue = {
        "date": date_str,
        "issue_no": issue_no,
        "issue_label": f"第 {issue_no:03d} 期",
        "updated_at": now_iso,
        "daily_thesis": daily_thesis,
        "hotspots": hotspots,
    }

    if existing_idx is not None:
        issues[existing_idx] = today_issue
    else:
        issues.insert(0, today_issue)

    issues.sort(key=lambda x: x.get("date", ""), reverse=True)
    issues = issues[:30]

    total_hotspots = sum(len(iss.get("hotspots", [])) for iss in issues)
    payload = {
        "updated_at": now_iso,
        "stats": {
            "issue_count": len(issues),
            "hotspot_count": total_hotspots,
            "source_layers_count": len(FIVE_LAYER_SOURCES),
            "source_groups_count": sum(len(l["sources"]) for l in FIVE_LAYER_SOURCES),
        },
        "issues": issues,
        "source_layers": FIVE_LAYER_SOURCES,
    }
    _save_briefings(payload)
    return payload


def run_from_disk() -> dict[str, Any]:
    if not SNAPSHOT_PATH.exists():
        raise FileNotFoundError(f"Snapshot not found: {SNAPSHOT_PATH}")
    snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    return build_daily_briefing(snap)


if __name__ == "__main__":
    res = run_from_disk()
    st = res["stats"]
    print(
        f"[OK] Daily briefings synced -> {BRIEFINGS_PATH}\n"
        f"     Issues={st['issue_count']} | Hotspots={st['hotspot_count']} | Layers={st['source_layers_count']}"
    )
    if res["issues"]:
        latest = res["issues"][0]
        print(f"  [{latest['date']} {latest['issue_label']}] {latest['daily_thesis']}")
        for h in latest["hotspots"]:
            print(f"    {h['index_label']} [{h['domain_label']} · {h['cross_source_count']}源交叉] {h['headline']}")
            print(f"       Chips: {', '.join(h['fact_chips'])}")
