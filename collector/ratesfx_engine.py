"""
POLYMACRO — 利率 & 汇率套利影子盘引擎 (Rates & FX Arbitrage Shadow Book).

独立于「宏观对冲影子盘」的第二本账 (data/shadow_ratesfx.json)，零第三方依赖。
四条策略篮子（均为双腿、风险等效对冲）:
  1. fx_basis      离岸-在岸人民币基差 (CNH-CNY) + 中间价偏离回归 (× 美元指数对冲)
  2. ff_basis      联邦基金期货(ZQ) 隐含利率 vs 3M 国库券 基差
  3. curve_rv      中美 10Y-2Y 收益率曲线斜率差 相对价值 (空美10Y / 多中10Y)
  4. rate_fx_link  USDJPY 相对美债10Y 的利率-汇率联动背离 (空 USDJPY + 美债久期对冲)

腿的盈亏模型:
  kind="px"   : ret = side * (cur - entry) / entry
  kind="rate" : price 为收益率(%)，ret = side * (-(cur - entry)/100) * dur   (side=+1 即多头债券/多头ZQ)
  dur 为「风险等效久期」，用于把 bp 变动换算为名义本金回报，非真实修正久期。
仅用于研究与纸面模拟，不涉及任何真实下单。
"""

from __future__ import annotations

import argparse
import json
import math
import os
from typing import Any

from config import DATA_DIR, SNAPSHOT_PATH
from shadow_engine import iso_now, _safe_float

STATE_PATH = DATA_DIR / "shadow_ratesfx.json"
NAV_PATH = DATA_DIR / "shadow_ratesfx_nav.jsonl"

DEFAULT_CONFIG: dict[str, Any] = {
    "initial_capital_usd": 1_000_000.0,
    "risk_scale": 1.0,
    "max_gross_leverage": 6.0,
    "max_single_weight": 0.14,
    "direct_arb_sleeve_cap": 0.60,
    "macro_rv_sleeve_cap": 0.40,
    "stop_loss_trade_pct": -0.028,
    "take_profit_conv_ratio": 0.60,
    "drawdown_brake_pct": 0.05,
}

SLEEVES: dict[str, dict[str, Any]] = {
    "fx_basis": {"name_cn": "人民币离在岸基差 & 中间价回归", "tier": "DIRECT_ARB", "cap": 0.30, "fee_bps": 1.5},
    "ff_basis": {"name_cn": "联邦基金期货 × 国库券基差", "tier": "DIRECT_ARB", "cap": 0.25, "fee_bps": 2.0},
    "curve_rv": {"name_cn": "中美收益率曲线相对价值", "tier": "MACRO_DIVERGENCE", "cap": 0.25, "fee_bps": 3.0},
    "rate_fx_link": {"name_cn": "利率-汇率联动背离 (日元/美债)", "tier": "MACRO_DIVERGENCE", "cap": 0.20, "fee_bps": 4.0},
}


# ----------------------------------------------------------------------------
# Pricing
# ----------------------------------------------------------------------------
def _maps(snap: dict[str, Any]):
    q = {x["symbol"]: x for x in snap.get("market_quotes", [])}
    w = {x["code"]: x for x in (snap.get("cn_institutional") or {}).get("quotes", [])}
    m = {x["key"]: x for x in (snap.get("cn_institutional") or {}).get("macro_anchors", [])}
    return q, w, m


def resolve(code: str, q: dict, w: dict, m: dict) -> float | None:
    kind, _, key = code.partition(":")
    try:
        if kind == "WIND":
            return float(w[key]["price"])
        if kind == "YF":
            return float(q[key]["price"])
        if kind == "ZQRATE":  # implied rate = 100 - price
            return 100.0 - float(q[key]["price"])
        if kind == "MA":
            return float(m[key]["value"])
    except Exception:
        return None
    return None


# ----------------------------------------------------------------------------
# Opportunity builder: returns id -> opportunity dict (spread + blueprint)
# ----------------------------------------------------------------------------
def build_opportunities(snap: dict[str, Any]) -> list[dict[str, Any]]:
    q, w, m = _maps(snap)
    out: list[dict[str, Any]] = []

    def leg(code, label, side, kind, mult=1.0, dur=1.0):
        return {"code": code, "label": label, "side": side, "kind": kind, "weight_mult": mult, "dur": dur}

    # ---- 1a. CNH - CNY offshore/onshore basis ------------------------------------
    if "USDCNH.FX" in w and "USDCNY.FX" in w:
        pips = (w["USDCNH.FX"]["price"] - w["USDCNY.FX"]["price"]) * 1e4
        thr = 12.0
        hot = abs(pips) >= thr
        out.append({
            "id": "fx-cnh-cny-basis", "sleeve": "fx_basis",
            "title": f"离岸-在岸人民币基差 {pips:+.1f} 点 (CNH {w['USDCNH.FX']['price']:.4f} / CNY {w['USDCNY.FX']['price']:.4f})",
            "unit": "点", "spread": round(pips, 2), "threshold": thr, "qualified": hot,
            "weight": 0.07 + (abs(pips) - thr) * 0.002, "lev": 4.0,
            "edge": round(max(abs(pips) - 5.0, 0.0), 2), "hedge_ratio": 1.0, "beta": 0.0,
            "watch_reason": f"离在岸点差 {pips:+.1f} 点未达阈值 ±{thr:.0f} 点。",
            "ok_reason": f"离在岸点差 {pips:+.1f} 点突破摩擦带，{'卖离岸 USDCNH / 买在岸 USDCNY' if pips > 0 else '买离岸 USDCNH / 卖在岸 USDCNY'}，等待基差回归。",
            "leg1": leg("WIND:USDCNH.FX", f"{'做空' if pips > 0 else '做多'} 离岸 USDCNH", -1 if pips > 0 else 1, "px"),
            "leg2": leg("WIND:USDCNY.FX", f"{'做多' if pips > 0 else '做空'} 在岸 USDCNY (1:1 美元中性)", 1 if pips > 0 else -1, "px"),
            "rationale": "同一币种两个市场的价差必然收敛；双腿方向相反，美元与人民币方向性敞口相互抵消，只赚基差。",
        })

    # ---- 1b. onshore spot vs PBoC fixing ----------------------------------------
    if "USDCNY.FX" in w and "cny_mid" in m and "DX-Y.NYB" in q:
        dev = (w["USDCNY.FX"]["price"] - m["cny_mid"]["value"]) * 1e4
        thr = 40.0
        out.append({
            "id": "fx-cny-fixing-dev", "sleeve": "fx_basis",
            "title": f"在岸即期偏离中间价 {dev:+.0f} 点 (即期 {w['USDCNY.FX']['price']:.4f} / 中间价 {m['cny_mid']['value']:.4f})",
            "unit": "点", "spread": round(dev, 1), "threshold": thr, "qualified": abs(dev) >= thr,
            "weight": 0.06 + (abs(dev) - thr) * 0.0006, "lev": 2.0,
            "edge": round(max(abs(dev) * 0.35 - 5.0, 0.0), 2), "hedge_ratio": 0.5, "beta": 0.02,
            "watch_reason": f"即期偏离中间价 {dev:+.0f} 点，未达阈值 ±{thr:.0f} 点。",
            "ok_reason": f"即期{'弱于' if dev > 0 else '强于'}中间价 {abs(dev):.0f} 点，押注向中间价回归，并以 50% 美元指数反向对冲全球美元 Beta。",
            "leg1": leg("WIND:USDCNY.FX", f"{'做空' if dev > 0 else '做多'} 在岸 USDCNY (回归中间价)", -1 if dev > 0 else 1, "px"),
            "leg2": leg("YF:DX-Y.NYB", f"{'做多' if dev > 0 else '做空'} 美元指数 DXY (50% 对冲)", 1 if dev > 0 else -1, "px", 0.5),
            "rationale": "央行中间价为政策锚，即期偏离在日内多数回归；DXY 腿剥离全球美元波动。",
        })

    # ---- 2. ZQ implied rate vs 3M T-bill ----------------------------------------
    zq = sorted(
        [x for x in snap.get("market_quotes", []) if x["symbol"].startswith("ZQ") and x["symbol"] != "ZQ=F" and x.get("contract_month")],
        key=lambda x: x["contract_month"],
    )
    if zq and "^IRX" in q:
        far = zq[-1]
        implied = 100.0 - far["price"]
        bill = q["^IRX"]["price"]
        bp = (implied - bill) * 100.0
        thr = 8.0
        out.append({
            "id": "ff-zq-vs-bill", "sleeve": "ff_basis",
            "title": f"联邦基金期货 {far['contract_month']} 隐含 {implied:.3f}% vs 3M国库券 {bill:.3f}% 基差 {bp:+.1f}bp",
            "unit": "bp", "spread": round(bp, 1), "threshold": thr, "qualified": abs(bp) >= thr,
            "weight": 0.07 + (abs(bp) - thr) * 0.004, "lev": 3.0,
            "edge": round(max(abs(bp) - 3.0, 0.0), 2), "hedge_ratio": 1.0, "beta": 0.0,
            "watch_reason": f"ZQ-国库券基差 {bp:+.1f}bp 未达阈值 ±{thr:.0f}bp。",
            "ok_reason": f"ZQ 隐含利率{'高于' if bp > 0 else '低于'}国库券 {abs(bp):.1f}bp，{'多 ZQ / 空国库券' if bp > 0 else '空 ZQ / 多国库券'}，等待货币市场基差收敛。",
            "leg1": leg(f"ZQRATE:{far['symbol']}", f"{'做多' if bp > 0 else '做空'} CME 联邦基金期货 {far['symbol']}", 1 if bp > 0 else -1, "rate", 1.0, 4.0),
            "leg2": leg("YF:^IRX", f"{'做空' if bp > 0 else '做多'} 3M 美国国库券 (收益率腿)", -1 if bp > 0 else 1, "rate", 1.0, 4.0),
            "rationale": "ZQ 与短端国库券同属美元短端利率，期限与信用口径接近，基差偏离大概率收敛；双腿风险等效久期抵消平行移动。",
            "gate": "ZQ 选取最远月合约，避开当月 FOMC 居中带来的日历加权失真。",
        })

    # ---- 3. US vs CN curve slope differential ----------------------------------
    if all(k in m for k in ("us_10y", "us_2y", "cn_10y", "cn_2y")):
        us = (m["us_10y"]["value"] - m["us_2y"]["value"]) * 100.0
        cn = (m["cn_10y"]["value"] - m["cn_2y"]["value"]) * 100.0
        diff = us - cn
        thr = 20.0
        us_steeper = diff > 0
        out.append({
            "id": "rates-us-cn-curve", "sleeve": "curve_rv",
            "title": f"中美曲线斜率差 {diff:+.1f}bp (美 10Y-2Y {us:+.0f}bp / 中 {cn:+.0f}bp)",
            "unit": "bp", "spread": round(diff, 1), "threshold": thr, "qualified": abs(diff) >= thr,
            "weight": 0.06 + (abs(diff) - thr) * 0.002, "lev": 1.0,
            "edge": round(max(abs(diff) * 0.3 - 2.0, 0.0), 2), "hedge_ratio": 1.0, "beta": 0.0,
            "watch_reason": f"中美 10Y-2Y 斜率差仅 {diff:+.1f}bp，几乎无背离，保持观察。",
            "ok_reason": f"{'美国曲线更陡' if us_steeper else '中国曲线更陡'} {abs(diff):.0f}bp，{'空美10Y / 多中10Y' if us_steeper else '多美10Y / 空中10Y'}。",
            "leg1": leg("MA:us_10y", f"{'做空' if us_steeper else '做多'} 美国 10Y 国债 (收益率腿)", -1 if us_steeper else 1, "rate", 1.0, 8.0),
            "leg2": leg("MA:cn_10y", f"{'做多' if us_steeper else '做空'} 中国 10Y 国债 (收益率腿)", 1 if us_steeper else -1, "rate", 1.0, 8.0),
            "rationale": "两国长端久期对冲，押注曲线斜率差回归；不暴露于全球利率平行移动。",
        })

    # ---- 4. USDJPY vs US10Y rate-FX linkage ------------------------------------
    if "JPY=X" in q and "^TNX" in q:
        tnx = q["^TNX"]
        d_bp = (tnx["price"] - tnx["price"] / (1.0 + tnx["change_5d_pct"] / 100.0)) * 100.0
        jpy5 = q["JPY=X"]["change_5d_pct"]
        fair = 0.035 * d_bp  # 每 1bp 美债10Y 对应 USDJPY ~0.035%
        div = jpy5 - fair
        thr = 0.45
        short_jpy = div > 0
        out.append({
            "id": "link-jpy-vs-ust10y", "sleeve": "rate_fx_link",
            "title": f"USDJPY 5日 {jpy5:+.2f}% vs 美债10Y 隐含 {fair:+.2f}% (背离 {div:+.2f}%)",
            "unit": "%", "spread": round(div, 2), "threshold": thr, "qualified": abs(div) >= thr,
            "weight": 0.05 + (abs(div) - thr) * 0.04, "lev": 1.5,
            "edge": round(max(abs(div) * 4.0 - 1.0, 0.0), 2), "hedge_ratio": 0.5, "beta": -0.03 if short_jpy else 0.03,
            "watch_reason": f"日元相对美债背离 {div:+.2f}% 未达阈值 ±{thr:.2f}%。",
            "ok_reason": f"USDJPY {'涨幅超出' if short_jpy else '涨幅落后于'}美债收益率隐含水平 {abs(div):.2f}%，{'空 USDJPY' if short_jpy else '多 USDJPY'} 并以美债收益率腿对冲利率冲击。",
            "leg1": leg("YF:JPY=X", f"{'做空' if short_jpy else '做多'} USDJPY", -1 if short_jpy else 1, "px"),
            "leg2": leg("YF:^TNX", f"{'做空' if short_jpy else '做多'} 美国 10Y 国债 (50% 利率冲击对冲)", -1 if short_jpy else 1, "rate", 0.5, 3.0),
            "rationale": "美元兑日元与美债收益率高度联动，背离多数在数日内修复；美债腿对冲利率上行时空 USDJPY 的踏空风险。",
        })

    return out


# ----------------------------------------------------------------------------
# Marking
# ----------------------------------------------------------------------------
def _leg_ret(leg: dict[str, Any]) -> float:
    e, c = max(leg["entry_price"], 1e-9), leg["current_price"]
    if leg["kind"] == "rate":
        return leg["side"] * (-(c - e) / 100.0) * leg["dur"]
    return leg["side"] * (c - e) / e


def mark(pos: dict[str, Any], snap: dict[str, Any], opps: dict[str, dict[str, Any]]) -> None:
    q, w, m = _maps(snap)
    for lg in (pos["leg1"], pos["leg2"]):
        px = resolve(lg["code"], q, w, m)
        if px is not None:
            lg["current_price"] = round(px, 5)
        r = _leg_ret(lg)
        lg["return_pct"] = round(r * 100.0, 3)
        lg["pnl_usd"] = round(lg["notional_usd"] * r, 2)
    op = opps.get(pos["signal_id"])
    if op:
        pos["current_spread"] = op["spread"]
    ea = max(abs(pos["entry_spread"]), 1e-6)
    if pos["entry_spread"] * pos["current_spread"] >= 0:
        conv = (ea - abs(pos["current_spread"])) / ea
    else:
        conv = 1.0 + abs(pos["current_spread"]) / ea
    pos["convergence_pct"] = round(max(min(conv * 100.0, 150.0), -100.0), 1)
    gross = pos["leg1"]["pnl_usd"] + pos["leg2"]["pnl_usd"]
    pos["gross_pnl_usd"] = round(gross, 2)
    pos["unrealized_pnl_usd"] = round(gross - pos["entry_fee_usd"], 2)
    pos["return_on_alloc_pct"] = round((gross - pos["entry_fee_usd"]) / max(pos["allocated_capital_usd"], 1.0) * 100.0, 2)
    pos["last_marked_at"] = snap.get("generated_at") or iso_now()


def close_position(state: dict[str, Any], pos: dict[str, Any], reason: str, action: str, ts: str) -> None:
    close_fee = round(pos["entry_fee_usd"] * 0.85, 2)
    realized = round(pos["gross_pnl_usd"] - pos["entry_fee_usd"] - close_fee, 2)
    state["closed_trades"].insert(0, {
        "position_id": pos["position_id"], "signal_id": pos["signal_id"], "title": pos["title"],
        "sleeve": pos["sleeve"], "sleeve_cn": pos["sleeve_cn"], "opened_at": pos["opened_at"], "closed_at": ts,
        "allocated_capital_usd": pos["allocated_capital_usd"], "entry_spread": pos["entry_spread"],
        "exit_spread": pos["current_spread"], "convergence_pct": pos["convergence_pct"],
        "leg1_pnl_usd": pos["leg1"]["pnl_usd"], "leg2_pnl_usd": pos["leg2"]["pnl_usd"],
        "total_fee_usd": round(pos["entry_fee_usd"] + close_fee, 2), "realized_pnl_usd": realized,
        "return_pct": round(realized / max(pos["allocated_capital_usd"], 1.0) * 100.0, 2), "exit_reason": reason,
    })
    state["closed_trades"] = state["closed_trades"][:120]
    state["executions"].insert(0, {
        "ts": ts, "action": action, "signal_id": pos["signal_id"], "title": pos["title"], "sleeve_cn": pos["sleeve_cn"],
        "notional_usd": round(pos["leg1"]["notional_usd"] + pos["leg2"]["notional_usd"], 2),
        "spread": pos["current_spread"], "fee_usd": close_fee, "pnl_usd": realized, "note": reason,
    })
    state["executions"] = state["executions"][:200]


# ----------------------------------------------------------------------------
# Summary / backtest
# ----------------------------------------------------------------------------
def recompute(state: dict[str, Any]) -> None:
    cfg, pos, cl = state["config"], state["positions"], state["closed_trades"]
    init = float(cfg["initial_capital_usd"])
    unreal = sum(p["unrealized_pnl_usd"] for p in pos)
    real = sum(t["realized_pnl_usd"] for t in cl)
    fees = sum(p["entry_fee_usd"] for p in pos) + sum(t["total_fee_usd"] for t in cl)
    alloc = sum(p["allocated_capital_usd"] for p in pos)
    gross = sum(p["leg1"]["notional_usd"] + p["leg2"]["notional_usd"] for p in pos)
    beta = sum(p["allocated_capital_usd"] * p["beta_factor"] for p in pos)
    nav = init + real + unreal
    prev = state.get("summary", {})
    peak = max(_safe_float(prev.get("peak_nav_usd"), init), init, nav)
    dd = (nav / peak - 1.0) * 100.0
    mdd = min(_safe_float(prev.get("max_drawdown_pct"), 0.0), dd)
    wins = [t for t in cl if t["realized_pnl_usd"] > 0]
    losses = [t for t in cl if t["realized_pnl_usd"] <= 0]
    sl = abs(sum(t["realized_pnl_usd"] for t in losses))
    state["summary"] = {
        "nav_usd": round(nav, 2), "initial_capital_usd": init, "cash_usd": round(max(0.0, nav - alloc), 2),
        "allocated_capital_usd": round(alloc, 2), "realized_pnl_usd": round(real, 2), "unrealized_pnl_usd": round(unreal, 2),
        "total_pnl_usd": round(real + unreal, 2), "total_fees_usd": round(fees, 2),
        "total_return_pct": round((real + unreal) / init * 100.0, 3), "gross_exposure_usd": round(gross, 2),
        "gross_leverage": round(gross / max(nav, 1.0), 2), "net_beta_exposure_usd": round(beta, 2),
        "net_beta_pct": round(beta / max(nav, 1.0) * 100.0, 2), "peak_nav_usd": round(peak, 2),
        "current_drawdown_pct": round(dd, 3), "max_drawdown_pct": round(mdd, 3), "sharpe_est": None,
        "win_rate_pct": round(len(wins) / len(cl) * 100.0, 1) if cl else None,
        "profit_factor": (round(sum(t["realized_pnl_usd"] for t in wins) / sl, 2) if sl > 0 else None),
        "active_positions_count": len(pos), "closed_trades_count": len(cl),
        "risk_mode": "DEFENSIVE" if abs(dd) >= cfg["drawdown_brake_pct"] * 100.0 and dd < 0 else "NORMAL",
    }
    sl_out = []
    for k, meta in SLEEVES.items():
        sp = [p for p in pos if p["sleeve"] == k]
        sc = [t for t in cl if t["sleeve"] == k]
        a = sum(p["allocated_capital_usd"] for p in sp)
        un = sum(p["unrealized_pnl_usd"] for p in sp)
        re = sum(t["realized_pnl_usd"] for t in sc)
        sl_out.append({
            "key": k, "name_cn": meta["name_cn"], "tier": meta["tier"], "budget_cap_pct": round(meta["cap"] * 100.0, 1),
            "allocated_usd": round(a, 2), "allocated_pct": round(a / max(nav, 1.0) * 100.0, 1),
            "gross_usd": round(sum(p["leg1"]["notional_usd"] + p["leg2"]["notional_usd"] for p in sp), 2),
            "active_count": len(sp), "closed_count": len(sc), "unrealized_pnl_usd": round(un, 2),
            "realized_pnl_usd": round(re, 2), "total_pnl_usd": round(un + re, 2),
        })
    state["sleeves"] = sl_out


def backtest(snap: dict[str, Any], capital: float) -> dict[str, Any]:
    """14 日因果回测：3 条利率汇率策略，按到当日为止的已实现波动率做目标波动率缩放(4% 年化)。"""
    q = {x["symbol"]: x for x in snap.get("market_quotes", [])}
    req = ["CNY=X", "DX-Y.NYB", "^TNX", "^IRX", "ZQ=F", "^GSPC", "BTC-USD"]
    if not all(k in q and len(q[k].get("sparkline", [])) >= 10 for k in req):
        return {"available": False, "points": [], "metrics": {}}
    n = min(len(q[k]["sparkline"]) for k in req)
    s = {k: [float(x) for x in q[k]["sparkline"][-n:]] for k in req}

    def cum(a, i, look):  # 到 i-1 为止的 look 日累计变化
        j = max(0, i - 1 - look)
        return a[i - 1] - a[j]

    raw: dict[str, list[float]] = {"fx_rv": [], "curve_mr": [], "zq_bill": []}
    for i in range(1, n):
        # 1) USDCNY 相对 DXY 残差均值回归 (价格相对变化)
        r_cny = (s["CNY=X"][i] / s["CNY=X"][i - 1] - 1.0)
        r_dxy = (s["DX-Y.NYB"][i] / s["DX-Y.NYB"][i - 1] - 1.0)
        prev_res = (s["CNY=X"][i - 1] / s["CNY=X"][max(0, i - 4)] - 1.0) - 0.15 * (s["DX-Y.NYB"][i - 1] / s["DX-Y.NYB"][max(0, i - 4)] - 1.0)
        pos = -1.0 if prev_res > 0 else 1.0
        raw["fx_rv"].append(pos * (r_cny - 0.15 * r_dxy))
        # 2) 10Y-3M 曲线斜率变化 反转 (收益率变化 % -> 小数)
        sl_now = (s["^TNX"][i] - s["^IRX"][i]) / 100.0
        sl_prev = (s["^TNX"][i - 1] - s["^IRX"][i - 1]) / 100.0
        prev_chg = cum([a - b for a, b in zip(s["^TNX"], s["^IRX"])], i, 3)
        raw["curve_mr"].append((-1.0 if prev_chg > 0 else 1.0) * (sl_now - sl_prev))
        # 3) ZQ 隐含利率 - 3M国库券 基差 均值回归
        bas_now = (100.0 - s["ZQ=F"][i]) - s["^IRX"][i]
        bas_prev = (100.0 - s["ZQ=F"][i - 1]) - s["^IRX"][i - 1]
        prev_bas = (100.0 - s["ZQ=F"][i - 1]) - s["^IRX"][i - 1]
        raw["zq_bill"].append((-1.0 if prev_bas > 0 else 1.0) * (bas_now - bas_prev) / 100.0)

    target = 0.04 / math.sqrt(252.0)
    daily: list[float] = []
    attrib = {k: 0.0 for k in raw}
    for t in range(n - 1):
        r_tot = 0.0
        for k, series in raw.items():
            hist = series[:t]
            if len(hist) < 3:
                continue
            mu = sum(hist) / len(hist)
            sd = math.sqrt(sum((x - mu) ** 2 for x in hist) / (len(hist) - 1))
            scale = min(target / max(sd, 1e-6), 8.0)
            contrib = series[t] * scale / 3.0 * 3.0  # 三条等权，各占 1/3 风险预算后再 x3 杠杆呈现
            contrib = series[t] * scale / 3.0
            r_tot += contrib
            attrib[k] += contrib * 100.0
        daily.append(r_tot - 0.00005)

    nav = spx = btc = capital
    peak = capital
    mdd = 0.0
    pts = [{"day": f"T-{n - 1}", "nav_usd": capital, "return_pct": 0.0, "spx_return_pct": 0.0, "btc_return_pct": 0.0, "drawdown_pct": 0.0}]
    spx_rets = []
    for i in range(1, n):
        nav *= 1.0 + daily[i - 1]
        r_s = s["^GSPC"][i] / s["^GSPC"][i - 1] - 1.0
        spx_rets.append(r_s)
        spx *= 1.0 + r_s
        btc *= s["BTC-USD"][i] / s["BTC-USD"][i - 1]
        peak = max(peak, nav)
        dd = (nav / peak - 1.0) * 100.0
        mdd = min(mdd, dd)
        pts.append({"day": f"T-{n - 1 - i}" if i < n - 1 else "最新", "nav_usd": round(nav, 2),
                    "return_pct": round((nav / capital - 1.0) * 100.0, 2), "spx_return_pct": round((spx / capital - 1.0) * 100.0, 2),
                    "btc_return_pct": round((btc / capital - 1.0) * 100.0, 2), "drawdown_pct": round(dd, 2)})

    def stats(r):
        mu = sum(r) / len(r)
        sd = math.sqrt(sum((x - mu) ** 2 for x in r) / (len(r) - 1)) if len(r) > 1 else 0.0
        return sd * math.sqrt(252.0) * 100.0, (mu / sd * math.sqrt(252.0) if sd > 1e-9 else 0.0)

    vol, sh = stats(daily)
    svol, _ = stats(spx_rets)
    mp, ms = sum(daily) / len(daily), sum(spx_rets) / len(spx_rets)
    vs = sum((x - ms) ** 2 for x in spx_rets)
    beta = sum((a - mp) * (b - ms) for a, b in zip(daily, spx_rets)) / vs if vs > 1e-12 else 0.0
    return {
        "available": True, "window_days": n - 1, "points": pts,
        "metrics": {
            "total_return_pct": round((nav / capital - 1.0) * 100.0, 2), "spx_return_pct": round((spx / capital - 1.0) * 100.0, 2),
            "btc_return_pct": round((btc / capital - 1.0) * 100.0, 2), "ann_vol_pct": round(vol, 2), "spx_ann_vol_pct": round(svol, 2),
            "sharpe_ratio": round(sh, 2), "max_drawdown_pct": round(mdd, 2), "realized_beta_to_spx": round(beta, 2),
            "win_days": sum(1 for r in daily if r > 0), "total_days": len(daily),
        },
        "sleeve_attribution_pct": {k: round(v, 3) for k, v in attrib.items()},
        "attribution_labels": {"fx_rv": "人民币/美元RV", "curve_mr": "美债曲线反转", "zq_bill": "ZQ-国库券基差"},
    }


# ----------------------------------------------------------------------------
# State handling
# ----------------------------------------------------------------------------
def load_state() -> dict[str, Any] | None:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.exists() else None
    except Exception:
        return None


def save_state(state: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_PATH)


def new_state(overrides: dict[str, Any] | None) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    for k, v in (overrides or {}).items():
        if k in cfg and v is not None:
            cfg[k] = float(v)
    now = iso_now()
    st = {
        "version": "1.0-ratesfx", "created_at": now, "updated_at": now, "last_snapshot_ts": None, "config": cfg,
        "benchmark_base": None, "summary": {"peak_nav_usd": cfg["initial_capital_usd"], "max_drawdown_pct": 0.0},
        "sleeves": [], "positions": [], "closed_trades": [], "executions": [], "signal_audit": [], "nav_curve": [],
        "backtest_14d": {"available": False, "points": [], "metrics": {}},
    }
    return st


def sync(snap: dict[str, Any], rebalance: bool = True, reset: bool = False,
         overrides: dict[str, Any] | None = None, close_id: str | None = None) -> dict[str, Any]:
    if reset and NAV_PATH.exists():
        try:
            NAV_PATH.unlink()
        except Exception:
            pass
    state = None if reset else load_state()
    if state is None:
        state = new_state(overrides)
    elif overrides:
        for k, v in overrides.items():
            if k in state["config"] and v is not None:
                state["config"][k] = float(v)
    cfg = state["config"]
    ts = snap.get("generated_at") or iso_now()
    opps_list = build_opportunities(snap)
    opps = {o["id"]: o for o in opps_list}

    for p in state["positions"]:
        mark(p, snap, opps)

    if close_id:
        keep = []
        for p in state["positions"]:
            if close_id in (p["position_id"], p["signal_id"]):
                close_position(state, p, "人工手动平仓了结", "MANUAL_CLOSE", ts)
            else:
                keep.append(p)
        state["positions"] = keep

    if rebalance:
        keep = []
        for p in state["positions"]:
            if p["convergence_pct"] / 100.0 >= cfg["take_profit_conv_ratio"]:
                close_position(state, p, f"价差收敛止盈：收敛度 {p['convergence_pct']:.1f}% ({p['entry_spread']:+.2f}→{p['current_spread']:+.2f})", "TAKE_PROFIT", ts)
            elif p["return_on_alloc_pct"] / 100.0 <= cfg["stop_loss_trade_pct"]:
                close_position(state, p, f"单笔风控止损：未实现亏损 {p['return_on_alloc_pct']:.2f}% 触及止损线", "STOP_LOSS", ts)
            elif p["signal_id"] not in opps:
                close_position(state, p, "行情源缺失，信号失效自动平仓", "EXPIRY_CLOSE", ts)
            else:
                keep.append(p)
        state["positions"] = keep

    recompute(state)
    nav = max(state["summary"]["nav_usd"], 1.0)
    dd_mult = 0.5 if state["summary"]["risk_mode"] == "DEFENSIVE" else 1.0
    held = {p["signal_id"]: p for p in state["positions"]}

    used = {k: 0.0 for k in SLEEVES}
    tier_used = {"DIRECT_ARB": 0.0, "MACRO_DIVERGENCE": 0.0}
    gross_used = state["summary"]["gross_exposure_usd"]
    for p in state["positions"]:
        used[p["sleeve"]] += p["allocated_capital_usd"]
        tier_used[p["model_tier"]] += p["allocated_capital_usd"]

    audits = []
    q, w, m = _maps(snap)
    for o in sorted(opps_list, key=lambda x: -abs(x["spread"]) / max(x["threshold"], 1e-9)):
        meta = SLEEVES[o["sleeve"]]
        a = {"signal_id": o["id"], "title": o["title"], "sleeve": o["sleeve"], "sleeve_cn": meta["name_cn"],
             "model_tier": meta["tier"], "display_unit": o["unit"], "spread_pp": o["spread"], "net_edge_pp": o["edge"],
             "signal_level": "ACTIONABLE" if o["qualified"] else "WATCH", "kelly_weight_pct": 0.0, "decision": "WATCH", "reason": o["watch_reason"]}
        if o["id"] in held:
            p = held[o["id"]]
            a.update(decision="HOLDING", kelly_weight_pct=round(p["allocated_capital_usd"] / nav * 100.0, 2),
                     reason=f"持仓盯市：入场 {p['entry_spread']:+.2f} → 当前 {p['current_spread']:+.2f}{o['unit']} (收敛 {p['convergence_pct']:.1f}%, 净盈亏 {p['unrealized_pnl_usd']:+,.0f} USD)。")
        elif o["qualified"] and rebalance:
            p1 = resolve(o["leg1"]["code"], q, w, m)
            p2 = resolve(o["leg2"]["code"], q, w, m)
            weight = min(o["weight"] * cfg["risk_scale"] * dd_mult, cfg["max_single_weight"])
            tier = meta["tier"]
            tier_cap = nav * (cfg["direct_arb_sleeve_cap"] if tier == "DIRECT_ARB" else cfg["macro_rv_sleeve_cap"])
            mult = o["leg1"]["weight_mult"] + o["leg2"]["weight_mult"]
            lev = o["lev"]
            alloc = min(nav * weight, nav * meta["cap"] - used[o["sleeve"]], tier_cap - tier_used[tier],
                        (nav * cfg["max_gross_leverage"] - gross_used) / max(mult * lev, 1e-9))
            if p1 is None or p2 is None:
                a.update(decision="REJECTED", reason="双腿实时定价缺失，跳过开仓。")
            elif alloc < nav * 0.02:
                a.update(decision="CAPPED", reason="风险预算或杠杆已满，等待既有头寸释放。")
            else:
                n1 = round(alloc * lev * o["leg1"]["weight_mult"], 2)
                n2 = round(alloc * lev * o["leg2"]["weight_mult"], 2)
                fee = round((n1 + n2) * meta["fee_bps"] / 10_000.0, 2)
                pid = f"RFX-{len(state['executions']) + len(state['positions']) + 1:04d}-{o['id'][:14]}"

                def mk(spec, n, px):
                    return {"code": spec["code"], "label": spec["label"], "side": spec["side"], "kind": spec["kind"],
                            "dur": spec["dur"], "is_binary": False, "notional_usd": n, "entry_price": round(px, 5),
                            "current_price": round(px, 5), "return_pct": 0.0, "pnl_usd": 0.0}
                pos = {
                    "position_id": pid, "signal_id": o["id"], "title": o["title"], "sleeve": o["sleeve"], "sleeve_cn": meta["name_cn"],
                    "model_tier": tier, "display_unit": o["unit"], "opened_at": ts, "last_marked_at": ts,
                    "allocated_capital_usd": round(alloc, 2), "weight_pct": round(alloc / nav * 100.0, 2),
                    "entry_spread": o["spread"], "current_spread": o["spread"], "convergence_pct": 0.0,
                    "expected_edge_pp": o["edge"], "hedge_ratio": o["hedge_ratio"], "beta_factor": o["beta"],
                    "entry_fee_usd": fee, "gross_pnl_usd": 0.0, "unrealized_pnl_usd": -fee,
                    "return_on_alloc_pct": round(-fee / alloc * 100.0, 2), "rationale": o["rationale"],
                    "leg1": mk(o["leg1"], n1, p1), "leg2": mk(o["leg2"], n2, p2),
                }
                state["positions"].append(pos)
                used[o["sleeve"]] += alloc
                tier_used[tier] += alloc
                gross_used += n1 + n2
                a.update(decision="OPENED", kelly_weight_pct=pos["weight_pct"], reason=o["ok_reason"])
                state["executions"].insert(0, {"ts": ts, "action": "OPEN", "signal_id": o["id"], "title": o["title"],
                                               "sleeve_cn": meta["name_cn"], "notional_usd": round(n1 + n2, 2), "spread": o["spread"],
                                               "fee_usd": fee, "pnl_usd": -fee,
                                               "note": f"建仓双腿对冲：{o['leg1']['label']} + {o['leg2']['label']}"})
                state["executions"] = state["executions"][:200]
        elif o["qualified"]:
            a.update(decision="QUALIFIED", reason=o["ok_reason"])
        if o.get("gate") and a["decision"] != "REJECTED":
            a["reason"] += f" 风控：{o['gate']}"
        audits.append(a)

    state["signal_audit"] = audits
    state["updated_at"] = iso_now()
    state["last_snapshot_ts"] = ts
    state["backtest_14d"] = backtest(snap, float(cfg["initial_capital_usd"]))
    recompute(state)

    # NAV curve
    q2 = _maps(snap)[0]
    spx_p = _safe_float(q2.get("^GSPC", {}).get("price"))
    btc_p = _safe_float(q2.get("BTC-USD", {}).get("price"))
    if not state.get("benchmark_base"):
        state["benchmark_base"] = {"spx": spx_p, "btc": btc_p}
    bs, bb = state["benchmark_base"]["spx"], state["benchmark_base"]["btc"]
    sm = state["summary"]
    pt = {"ts": ts, "nav_usd": sm["nav_usd"], "return_pct": sm["total_return_pct"], "drawdown_pct": sm["current_drawdown_pct"],
          "gross_leverage": sm["gross_leverage"], "active_positions": sm["active_positions_count"],
          "spx_return_pct": round((spx_p / bs - 1.0) * 100.0, 3) if bs > 0 and spx_p > 0 else 0.0,
          "btc_return_pct": round((btc_p / bb - 1.0) * 100.0, 3) if bb > 0 and btc_p > 0 else 0.0}
    curve = state["nav_curve"]
    if curve and curve[-1]["ts"] == ts:
        curve[-1] = pt
    else:
        curve.append(pt)
        state["nav_curve"] = curve[-300:]
        with NAV_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(pt, ensure_ascii=False) + "\n")
    save_state(state)
    return state


def main() -> None:
    ap = argparse.ArgumentParser(description="POLYMACRO 利率汇率套利影子盘")
    ap.add_argument("--rebalance", action="store_true")
    ap.add_argument("--mtm-only", action="store_true")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--risk-scale", type=float, default=None)
    ap.add_argument("--initial-capital", type=float, default=None)
    ap.add_argument("--close", type=str, default=None)
    a = ap.parse_args()
    snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    ov = {"risk_scale": a.risk_scale, "initial_capital_usd": a.initial_capital}
    st = sync(snap, rebalance=not a.mtm_only, reset=a.reset, overrides=ov, close_id=a.close)
    s = st["summary"]
    print(f"[OK] Rates/FX shadow -> {STATE_PATH}\n     NAV=${s['nav_usd']:,.2f} ({s['total_return_pct']:+.3f}%) | "
          f"Active={s['active_positions_count']} | GrossLev={s['gross_leverage']:.2f}x | Risk={s['risk_mode']}")
    for p in st["positions"]:
        print(f"  [POS] {p['sleeve']:13s} {p['title'][:46]:46s} alloc=${p['allocated_capital_usd']:>9,.0f} "
              f"spread {p['entry_spread']:+.2f}->{p['current_spread']:+.2f} pnl=${p['unrealized_pnl_usd']:+,.2f}")
    for x in st["signal_audit"]:
        if x["decision"] not in ("OPENED", "HOLDING"):
            print(f"  [{x['decision']}] {x['signal_id']}: {x['reason'][:90]}")
    bt = st["backtest_14d"]
    if bt.get("available"):
        print(f"  [BT14] ret={bt['metrics']['total_return_pct']}% sharpe={bt['metrics']['sharpe_ratio']} mdd={bt['metrics']['max_drawdown_pct']}% attrib={bt['sleeve_attribution_pct']}")


if __name__ == "__main__":
    main()
