"""
POLYMACRO — Institutional Macro Hedge Quant Strategy & Live Shadow Portfolio Engine.

Zero external dependencies beyond Python 3.12+ stdlib.
Consumes `data/snapshot.json` produced by `collector/collect.py` and manages:
  1. Quant Signal Sanitization Gate (filters mid-month ZQ calendar artifacts & inverted polarity traps)
  2. Multi-Sleeve 2-Leg Hedged Portfolio Construction (Delta-hedged BTC vol arb, cross-border commodity
     basis arb, China equity futures basis arb, market-neutral macro RV pairs, cross-venue rates arb)
  3. Half-Kelly + Inverse-Volatility Risk Budgeting & Drawdown Brake
  4. Real-Time Mark-to-Market Shadow Portfolio (`data/shadow_portfolio.json` + `data/shadow_nav.jsonl`)
  5. 14-Day Multi-Asset Walk-Forward Macro-Hedge Backtest (strictly separated from live forward book)

Research & paper-trading simulation only. Never executes live orders.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import DATA_DIR, SNAPSHOT_PATH

SHADOW_STATE_PATH = DATA_DIR / "shadow_portfolio.json"
SHADOW_NAV_PATH = DATA_DIR / "shadow_nav.jsonl"

DEFAULT_CONFIG: dict[str, Any] = {
    "initial_capital_usd": 1_000_000.0,
    "risk_scale": 1.0,  # 0.5=保守, 1.0=标准, 1.5=进取
    "max_gross_leverage": 1.80,
    "max_single_weight": 0.14,
    "direct_arb_sleeve_cap": 0.65,
    "macro_rv_sleeve_cap": 0.35,
    "stop_loss_trade_pct": -0.028,  # -2.8% on allocated capital
    "take_profit_conv_ratio": 0.60,  # close once spread converges >= 60%
    "drawdown_brake_pct": 0.05,  # halve new risk if portfolio DD >= 5%
}

SLEEVE_META: dict[str, dict[str, Any]] = {
    "crypto_vol_arb": {
        "name_cn": "加密期权曲面 × 预测市场 Delta 对冲",
        "tier": "DIRECT_ARB",
        "budget_cap": 0.30,
        "fee_bps": 65.0,  # blended PM spread/fee + perp hedge
    },
    "commodity_cross_border": {
        "name_cn": "中外大宗商品内外盘跨市套利",
        "tier": "DIRECT_ARB",
        "budget_cap": 0.22,
        "fee_bps": 14.0,
    },
    "cn_basis_bond_hedge": {
        "name_cn": "A股期现贴水收割 × 宏观对冲",
        "tier": "DIRECT_ARB",
        "budget_cap": 0.20,
        "fee_bps": 10.0,
    },
    "rates_arb": {
        "name_cn": "利率跨所套利 & 日历校验",
        "tier": "DIRECT_ARB",
        "budget_cap": 0.18,
        "fee_bps": 20.0,
    },
    "macro_rv_pair": {
        "name_cn": "中美宏观相对价值 & 地缘/汇率对冲",
        "tier": "MACRO_DIVERGENCE",
        "budget_cap": 0.35,
        "fee_bps": 18.0,
    },
}


def iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        f = float(v)
        return f if math.isfinite(f) else default
    except Exception:
        return default


def _parse_strike(text: str) -> float | None:
    m = re.search(r"\$?(\d{2,3}),(\d{3})", text)
    if m:
        return float(m.group(1) + m.group(2))
    m2 = re.search(r"\b(\d{2,3})k\b", text, re.I)
    if m2:
        return float(m2.group(1)) * 1000.0
    return None


def _extract_quote_maps(snapshot: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    qmap = {q["symbol"]: q for q in snapshot.get("market_quotes", [])}
    wquotes = {q["code"]: q for q in (snapshot.get("cn_institutional") or {}).get("quotes", [])}
    sigmap = {s["id"]: s for s in (snapshot.get("arbitrage") or {}).get("signals", [])}
    return qmap, wquotes, sigmap


def _get_fx_usdcnh(qmap: dict[str, Any], wquotes: dict[str, Any]) -> float:
    if "USDCNH.FX" in wquotes and wquotes["USDCNH.FX"]["price"] > 0:
        return float(wquotes["USDCNH.FX"]["price"])
    if "USDCNY.FX" in wquotes and wquotes["USDCNY.FX"]["price"] > 0:
        return float(wquotes["USDCNY.FX"]["price"])
    if "CNY=X" in qmap and qmap["CNY=X"]["price"] > 0:
        return float(qmap["CNY=X"]["price"])
    return 7.0


def _get_btc_spot(snapshot: dict[str, Any], qmap: dict[str, Any]) -> float:
    d_spot = _safe_float(snapshot.get("deribit_btc_spot"), 0.0)
    if d_spot > 0:
        return d_spot
    if "BTC-USD" in qmap and qmap["BTC-USD"]["price"] > 0:
        return float(qmap["BTC-USD"]["price"])
    return 0.0


def _resolve_instrument_price(code: str, snapshot: dict[str, Any], qmap: dict[str, Any], wquotes: dict[str, Any], sigmap: dict[str, Any]) -> float | None:
    """Resolve real-time mark price in USD (or probability 0..1 for PM/Kalshi legs)."""
    fx = _get_fx_usdcnh(qmap, wquotes)

    # Binary prediction market leg: "PM_YES:<signal_id>" or "PM_NO:<signal_id>"
    if code.startswith("PM_YES:"):
        sid = code.split(":", 1)[1]
        sig = sigmap.get(sid)
        if not sig:
            return None
        return max(0.01, min(0.99, _safe_float(sig.get("pm_prob"), 50.0) / 100.0))
    if code.startswith("PM_NO:"):
        sid = code.split(":", 1)[1]
        sig = sigmap.get(sid)
        if not sig:
            return None
        return max(0.01, min(0.99, (100.0 - _safe_float(sig.get("pm_prob"), 50.0)) / 100.0))
    if code.startswith("KALSHI_YES:"):
        sid = code.split(":", 1)[1]
        sig = sigmap.get(sid)
        if not sig:
            return None
        return max(0.01, min(0.99, _safe_float(sig.get("benchmark_prob"), 50.0) / 100.0))
    if code.startswith("KALSHI_NO:"):
        sid = code.split(":", 1)[1]
        sig = sigmap.get(sid)
        if not sig:
            return None
        return max(0.01, min(0.99, (100.0 - _safe_float(sig.get("benchmark_prob"), 50.0)) / 100.0))

    # Composite baskets (equal-weighted normalized index proxies)
    if code == "BASKET_CN_ETF":
        if "KWEB" in qmap and "FXI" in qmap:
            return (float(qmap["KWEB"]["price"]) + float(qmap["FXI"]["price"])) / 2.0
        return None
    if code == "BASKET_OIL_GOLD":
        if "CL=F" in qmap and "GC=F" in qmap:
            # Equal-dollar normalized composite: 1 bbl WTI + 0.025 oz Gold (~$84 + ~$92)
            return float(qmap["CL=F"]["price"]) + float(qmap["GC=F"]["price"]) * 0.025
        return None
    if code == "BASKET_USD_CNH":
        if "DX-Y.NYB" in qmap:
            return float(qmap["DX-Y.NYB"]["price"]) * 0.5 + fx * 7.5
        return fx

    # FX-converted onshore commodities (converted to USD per unit so FX beta is exact)
    if code == "SC.INE_USD":
        if "SC.INE" in wquotes and fx > 0:
            return float(wquotes["SC.INE"]["price"]) / fx
        return None
    if code == "AU.SHF_USD":
        if "AU.SHF" in wquotes and fx > 0:
            # RMB/g -> USD/oz
            return float(wquotes["AU.SHF"]["price"]) * 31.1034768 / fx
        return None

    # BTC spot (prefer Deribit spot if available for Deribit-hedged sleeve)
    if code == "BTC-SPOT":
        p = _get_btc_spot(snapshot, qmap)
        return p if p > 0 else None

    if code in qmap:
        return float(qmap[code]["price"])
    if code in wquotes:
        return float(wquotes[code]["price"])
    return None


def _map_signal_to_sleeve(sig: dict[str, Any]) -> str:
    sid = sig.get("id", "")
    cat = sig.get("category", "")
    if sid.startswith("crypto-deribit-"):
        return "crypto_vol_arb"
    if sid in ("fxcom-wind-gold-arb", "fxcom-wind-crude-arb"):
        return "commodity_cross_border"
    if sid == "eq-wind-cn-basis-bond":
        return "cn_basis_bond_hedge"
    if cat == "rates":
        return "rates_arb"
    return "macro_rv_pair"


def _evaluate_signal_blueprint(
    sig: dict[str, Any],
    snapshot: dict[str, Any],
    qmap: dict[str, Any],
    wquotes: dict[str, Any],
    sigmap: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    """
    Evaluate a single arbitrage signal through the Quant Sanitization Gate and construct
    a concrete 2-leg macro hedge trade blueprint if tradable.
    """
    sid = sig["id"]
    sleeve = _map_signal_to_sleeve(sig)
    title = sig.get("title_zh") or sig.get("title") or sid
    spread_pp = _safe_float(sig.get("spread_pp"))
    abs_spread = abs(spread_pp)
    net_edge = _safe_float(sig.get("net_edge_est_pp"))
    pm_prob = _safe_float(sig.get("pm_prob"), 50.0)
    bench_prob = _safe_float(sig.get("benchmark_prob"), 50.0)

    base_audit = {
        "signal_id": sid,
        "title": title,
        "sleeve": sleeve,
        "sleeve_cn": SLEEVE_META[sleeve]["name_cn"],
        "model_tier": sig.get("model_tier", "MACRO_DIVERGENCE"),
        "display_unit": sig.get("display_unit", "pp"),
        "spread_pp": round(spread_pp, 2),
        "net_edge_pp": round(net_edge, 2),
        "signal_level": sig.get("signal_level", "ALIGNED"),
        "kelly_weight_pct": 0.0,
        "decision": "WATCH",
        "reason": "",
        "blueprint": None,
    }

    # ------------------------------------------------------------------
    # QUANT SANITIZATION GATE 1: Mid-month CME ZQ Calendar Weighting Trap
    # ------------------------------------------------------------------
    if sid == "rates-cme-zq-vs-pm":
        # Check if Kalshi cross-venue FOMC confirms PM
        cross_sigs = [s for k, s in sigmap.items() if k.startswith("rates-fed-cross-")]
        kalshi_aligned = any(abs(_safe_float(cs.get("spread_pp"))) <= 3.0 and _safe_float(cs.get("pm_prob")) >= 80.0 for cs in cross_sigs)
        if kalshi_aligned or (pm_prob >= 85.0 and 25.0 <= bench_prob <= 65.0):
            base_audit["decision"] = "REJECTED"
            base_audit["reason"] = (
                "风控拦截（日历加权伪价差）：CME 30天联邦基金期货(ZQ)按全月日均有效利率结算，"
                "当月议息会议居中时 ZQ 近远月利差仅反映会前天数占比 (Δr≈D_pre/31×25bp)，"
                "且 Kalshi 同场次赔率与 Polymarket 偏差 <1pp，判定为非套利日历效应，严禁逆势做空。"
            )
            return base_audit

    # ------------------------------------------------------------------
    # QUANT SANITIZATION GATE 2: Inverted Polarity Governance Trap
    # ------------------------------------------------------------------
    if sid == "eq-tech-pm-vs-soxx":
        low_title = (sig.get("title", "") + " " + title).lower()
        bearish_event_kw = ("out as", "no longer", "resign", "fired", "step down", "不再担任", "离职", "下台")
        if any(k in low_title for k in bearish_event_kw):
            base_audit["decision"] = "REJECTED"
            base_audit["reason"] = (
                "风控拦截（语义极性反转）：该预测合约为负面治理事件（高管离任概率低=利好），"
                "与 SOXX/NDX 正向动量强弱方向相反，直接求差产生伪背离信号，已自动剔除。"
            )
            return base_audit

    # ------------------------------------------------------------------
    # SLEEVE 1: Crypto Options Surface vs Polymarket (Delta-Hedged)
    # ------------------------------------------------------------------
    if sleeve == "crypto_vol_arb":
        if abs_spread < 8.0 or net_edge < 5.5:
            base_audit["decision"] = "WATCH"
            base_audit["reason"] = f"价差 {spread_pp:+.2f}pp 未达 Delta 对冲入场阈值 (|spread|≥8.0pp 且净优势≥5.5pp)。"
            return base_audit

        btc_spot = _get_btc_spot(snapshot, qmap)
        strike = _parse_strike(sig.get("title", "") + " " + sig.get("pm_label", "")) or btc_spot
        if btc_spot <= 0:
            base_audit["decision"] = "REJECTED"
            base_audit["reason"] = "缺少 BTC 现货基准报价，无法构建 Delta 对冲腿。"
            return base_audit

        buy_yes = spread_pp < 0  # PM underpriced vs Deribit option surface
        entry_p = (pm_prob if buy_yes else (100.0 - pm_prob)) / 100.0
        fair_p = (bench_prob if buy_yes else (100.0 - bench_prob)) / 100.0
        entry_p = max(0.05, min(0.92, entry_p))
        fair_p = max(0.05, min(0.95, fair_p))

        # Half-Kelly binary fraction, strictly capped by sleeve & single trade risk limits
        raw_kelly = max(0.0, (fair_p - entry_p) / max(1.0 - entry_p, 0.05))
        # Binary contracts have high variance; apply 0.25x conservative fractional Kelly
        weight = min(raw_kelly * 0.25 * config["risk_scale"], config["max_single_weight"] * 0.72)
        weight = max(weight, 0.03)

        # Determine BTC directional exposure of Leg 1 to set opposing Delta hedge on BTC-USD
        is_down_barrier = ("↓" in sig.get("pm_label", "")) or (strike < btc_spot)
        # Long PM YES on down-barrier profits when BTC falls => negative BTC delta => hedge by LONG BTC-USD
        # Long PM NO on down-barrier profits when BTC rises => positive BTC delta => hedge by SHORT BTC-USD
        if is_down_barrier:
            hedge_side = 1 if buy_yes else -1
        else:
            hedge_side = -1 if buy_yes else 1

        moneyness_dist = abs(strike - btc_spot) / btc_spot
        hedge_ratio = round(min(max(0.42 * math.exp(-moneyness_dist * 3.0), 0.18), 0.45), 2)

        leg1_code = f"PM_YES:{sid}" if buy_yes else f"PM_NO:{sid}"
        leg1_label = f"做多 PM {'YES' if buy_yes else 'NO'} ({sig.get('pm_label_zh') or sig.get('pm_label')})"
        leg2_label = f"{'做多' if hedge_side > 0 else '做空'} BTC-USD 现货/永续 (Delta对冲比 {int(hedge_ratio * 100)}%)"

        base_audit["kelly_weight_pct"] = round(weight * 100.0, 2)
        base_audit["decision"] = "QUALIFIED"
        base_audit["reason"] = (
            f"通过期权曲面校验：PM 隐含概率相对 Deribit 存在 {spread_pp:+.2f}pp 错价（扣费净优势 {net_edge:.1f}pp），"
            f"构建二元合约 + {int(hedge_ratio * 100)}% BTC Delta 对冲组合。"
        )
        base_audit["blueprint"] = {
            "signal_id": sid,
            "title": title,
            "sleeve": sleeve,
            "sleeve_cn": SLEEVE_META[sleeve]["name_cn"],
            "model_tier": "DIRECT_ARB",
            "display_unit": "pp",
            "target_weight": round(weight, 4),
            "entry_spread": round(spread_pp, 2),
            "expected_edge_pp": round(net_edge, 2),
            "hedge_ratio": hedge_ratio,
            "beta_factor": 0.12 if hedge_side > 0 else -0.12,  # small residual gamma/delta
            "fee_bps": SLEEVE_META[sleeve]["fee_bps"],
            "leg1": {
                "code": leg1_code,
                "label": leg1_label,
                "side": 1,  # buying YES or NO token
                "weight_mult": 1.0,
                "is_binary": True,
            },
            "leg2": {
                "code": "BTC-SPOT",
                "label": leg2_label,
                "side": hedge_side,
                "weight_mult": hedge_ratio,
                "is_binary": False,
            },
            "rationale": f"收割 Polymarket 与 Deribit IV 曲面的概率错价，同时用 BTC 现货对冲主要方向性 Delta 风险。",
        }
        return base_audit

    # ------------------------------------------------------------------
    # SLEEVE 2: Cross-Border Commodity Arbitrage (SC Crude & AU Gold)
    # ------------------------------------------------------------------
    if sleeve == "commodity_cross_border":
        is_crude = sid == "fxcom-wind-crude-arb"
        threshold = 2.0 if is_crude else 0.85
        if abs_spread < threshold:
            base_audit["decision"] = "WATCH"
            base_audit["reason"] = f"内外盘价差 {spread_pp:+.2f}% 处于无套利摩擦区间内（阈值 ±{threshold:.2f}%）。"
            return base_audit

        # spread_pp < 0 => onshore discounted => Long onshore (USD-adjusted) + Short offshore
        long_onshore = spread_pp < 0
        if is_crude:
            onshore_code, onshore_name = "SC.INE_USD", "上海原油 SC 主连 (汇率折算USD)"
            offshore_code = "B.IPE" if "B.IPE" in wquotes else "CL=F"
            offshore_name = "布伦特原油 B.IPE" if offshore_code == "B.IPE" else "WTI 原油 CL=F"
        else:
            onshore_code, onshore_name = "AU.SHF_USD", "沪金 AU 主连 (汇率折算USD)"
            offshore_code, offshore_name = "GC=F", "COMEX 黄金 GC=F"

        p1 = _resolve_instrument_price(onshore_code, snapshot, qmap, wquotes, sigmap)
        p2 = _resolve_instrument_price(offshore_code, snapshot, qmap, wquotes, sigmap)
        if not p1 or not p2:
            base_audit["decision"] = "REJECTED"
            base_audit["reason"] = "内外盘双腿实时行情不完整，暂缓建仓。"
            return base_audit

        # Inverse-vol weighted sizing (commodities vol ~30-40%, target modest vol contribution)
        weight = min((0.06 + (abs_spread - threshold) * 0.02) * config["risk_scale"], config["max_single_weight"])
        base_audit["kelly_weight_pct"] = round(weight * 100.0, 2)
        base_audit["decision"] = "QUALIFIED"
        base_audit["reason"] = (
            f"内外盘价差 {spread_pp:+.2f}% 突破摩擦带（±{threshold:.2f}%），"
            f"建立 1:1 汇率中性跨市反套/正套（{'多内盘空外盘' if long_onshore else '空内盘多外盘'}）。"
        )
        base_audit["blueprint"] = {
            "signal_id": sid,
            "title": title,
            "sleeve": sleeve,
            "sleeve_cn": SLEEVE_META[sleeve]["name_cn"],
            "model_tier": "DIRECT_ARB",
            "display_unit": "%",
            "target_weight": round(weight, 4),
            "entry_spread": round(spread_pp, 2),
            "expected_edge_pp": round(max(abs_spread - 0.5, 0.2), 2),
            "hedge_ratio": 1.0,
            "beta_factor": 0.02,  # market-neutral cross-border pair
            "fee_bps": SLEEVE_META[sleeve]["fee_bps"],
            "leg1": {
                "code": onshore_code,
                "label": f"{'做多' if long_onshore else '做空'} {onshore_name}",
                "side": 1 if long_onshore else -1,
                "weight_mult": 1.0,
                "is_binary": False,
            },
            "leg2": {
                "code": offshore_code,
                "label": f"{'做空' if long_onshore else '做多'} {offshore_name} (1:1美元中性对冲)",
                "side": -1 if long_onshore else 1,
                "weight_mult": 1.0,
                "is_binary": False,
            },
            "rationale": "以离岸人民币 USDCNH 折算统一计价货币，对冲国际商品方向性波动与汇率风险，纯粹博弈内外盘基差均值回归。",
        }
        return base_audit

    # ------------------------------------------------------------------
    # SLEEVE 3: China Equity Index Futures Basis Arbitrage (IF vs CSI300)
    # ------------------------------------------------------------------
    if sleeve == "cn_basis_bond_hedge":
        threshold = 0.65
        if abs_spread < threshold:
            base_audit["decision"] = "WATCH"
            base_audit["reason"] = f"IF 期现基差 {spread_pp:+.2f}% 处于平水附近（阈值 ±{threshold:.2f}%）。"
            return base_audit

        p1 = _resolve_instrument_price("IF.CFE", snapshot, qmap, wquotes, sigmap)
        p2 = _resolve_instrument_price("000300.SH", snapshot, qmap, wquotes, sigmap)
        if not p1 or not p2:
            base_audit["decision"] = "REJECTED"
            base_audit["reason"] = "缺少 IF 期货或沪深300现货行情。"
            return base_audit

        long_fut = spread_pp < 0  # deep discount => Long IF futures + Short CSI300 spot
        weight = min((0.08 + (abs_spread - threshold) * 0.04) * config["risk_scale"], config["max_single_weight"])
        base_audit["kelly_weight_pct"] = round(weight * 100.0, 2)
        base_audit["decision"] = "QUALIFIED"
        base_audit["reason"] = (
            f"IF 股指期货{'深度贴水' if long_fut else '显著升水'} {spread_pp:+.2f}%（年化约 {spread_pp * 12:+.1f}%），"
            f"构建 1:1 期现中性组合吃基差收敛。"
        )
        base_audit["blueprint"] = {
            "signal_id": sid,
            "title": title,
            "sleeve": sleeve,
            "sleeve_cn": SLEEVE_META[sleeve]["name_cn"],
            "model_tier": "DIRECT_ARB",
            "display_unit": "%",
            "target_weight": round(weight, 4),
            "entry_spread": round(spread_pp, 2),
            "expected_edge_pp": round(max(abs_spread - 0.25, 0.2), 2),
            "hedge_ratio": 1.0,
            "beta_factor": 0.0,  # strict market-neutral index basis arb
            "fee_bps": SLEEVE_META[sleeve]["fee_bps"],
            "leg1": {
                "code": "IF.CFE",
                "label": f"{'做多' if long_fut else '做空'} 沪深300股指期货 IF.CFE",
                "side": 1 if long_fut else -1,
                "weight_mult": 1.0,
                "is_binary": False,
            },
            "leg2": {
                "code": "000300.SH",
                "label": f"{'做空' if long_fut else '做多'} 沪深300现货/ETF 000300.SH (Beta=0对冲)",
                "side": -1 if long_fut else 1,
                "weight_mult": 1.0,
                "is_binary": False,
            },
            "rationale": "中性锁定股指期货贴水收敛收益，完全剥离大盘涨跌方向性 Beta 风险。",
        }
        return base_audit

    # ------------------------------------------------------------------
    # SLEEVE 4: Cross-Venue Rates Arbitrage (Polymarket vs Kalshi FOMC)
    # ------------------------------------------------------------------
    if sleeve == "rates_arb":
        if sid.startswith("rates-fed-cross-"):
            if abs_spread < 2.5:
                base_audit["decision"] = "WATCH"
                base_audit["reason"] = f"Polymarket 与 Kalshi 跨所价差仅 {spread_pp:+.2f}pp，未覆盖双边盘口点差（阈值 ≥2.5pp）。"
                return base_audit
            buy_pm_yes = spread_pp < 0
            weight = min(0.10 * config["risk_scale"], config["max_single_weight"])
            base_audit["kelly_weight_pct"] = round(weight * 100.0, 2)
            base_audit["decision"] = "QUALIFIED"
            base_audit["reason"] = f"跨预测市场错价达 {spread_pp:+.2f}pp，建立 PM vs Kalshi 双边锁仓套利。"
            base_audit["blueprint"] = {
                "signal_id": sid,
                "title": title,
                "sleeve": sleeve,
                "sleeve_cn": SLEEVE_META[sleeve]["name_cn"],
                "model_tier": "DIRECT_ARB",
                "display_unit": "pp",
                "target_weight": round(weight, 4),
                "entry_spread": round(spread_pp, 2),
                "expected_edge_pp": round(max(abs_spread - 1.2, 0.3), 2),
                "hedge_ratio": 1.0,
                "beta_factor": 0.0,
                "fee_bps": SLEEVE_META[sleeve]["fee_bps"],
                "leg1": {
                    "code": f"PM_YES:{sid}" if buy_pm_yes else f"PM_NO:{sid}",
                    "label": f"做多 PM {'YES' if buy_pm_yes else 'NO'}",
                    "side": 1,
                    "weight_mult": 1.0,
                    "is_binary": True,
                },
                "leg2": {
                    "code": f"KALSHI_NO:{sid}" if buy_pm_yes else f"KALSHI_YES:{sid}",
                    "label": f"做多 Kalshi {'NO' if buy_pm_yes else 'YES'} (跨所锁仓)",
                    "side": 1,
                    "weight_mult": 1.0,
                    "is_binary": True,
                },
                "rationale": "同一美联储议息决议在两大合规/链上预测市场间的跨所无风险锁仓收敛策略。",
            }
            return base_audit
        base_audit["decision"] = "WATCH"
        base_audit["reason"] = "利率曲线信号暂作宏观环境观测因子，不单独开仓。"
        return base_audit

    # ------------------------------------------------------------------
    # SLEEVE 5: Macro Relative Value & Event Divergence Pairs (Market-Neutral)
    # ------------------------------------------------------------------
    if sid == "eq-china-policy-vs-etf":
        if abs_spread < 20.0:
            base_audit["decision"] = "WATCH"
            base_audit["reason"] = f"中国政策密度与中概超额收益背离 {spread_pp:+.1f}pp，未达宏观配对建仓阈值 (±20pp)。"
            return base_audit
        long_cn = spread_pp > 0
        # Volatility-match KWEB/FXI vs SPX
        vol_cn = max(_safe_float(qmap.get("KWEB", {}).get("realized_vol_20d"), 28.0), 12.0)
        vol_spx = max(_safe_float(qmap.get("^GSPC", {}).get("realized_vol_20d"), 14.0), 8.0)
        hedge_ratio = round(min(max(vol_cn / vol_spx, 0.8), 1.6), 2)
        weight = min(0.08 * config["risk_scale"], config["max_single_weight"] * 0.7)
        base_audit["kelly_weight_pct"] = round(weight * 100.0, 2)
        base_audit["decision"] = "QUALIFIED"
        base_audit["reason"] = (
            f"政策催化密度显著领先市场定价 ({spread_pp:+.1f}pp)，按 20日波动率比 ({hedge_ratio:.2f}x) "
            f"构建中美权益相对价值配对（多 KWEB/FXI + 空标普500）。"
        )
        base_audit["blueprint"] = {
            "signal_id": sid,
            "title": title,
            "sleeve": sleeve,
            "sleeve_cn": SLEEVE_META[sleeve]["name_cn"],
            "model_tier": "MACRO_DIVERGENCE",
            "display_unit": "pp",
            "target_weight": round(weight, 4),
            "entry_spread": round(spread_pp, 2),
            "expected_edge_pp": round(min(net_edge * 0.25, 8.0), 2),
            "hedge_ratio": hedge_ratio,
            "beta_factor": 0.05 if long_cn else -0.05,
            "fee_bps": SLEEVE_META[sleeve]["fee_bps"],
            "leg1": {
                "code": "BASKET_CN_ETF",
                "label": f"{'做多' if long_cn else '做空'} 中概/中国大盘篮子 (KWEB+FXI)",
                "side": 1 if long_cn else -1,
                "weight_mult": 1.0,
                "is_binary": False,
            },
            "leg2": {
                "code": "^GSPC",
                "label": f"{'做空' if long_cn else '做多'} 标普500 ^GSPC (波动率匹配 {hedge_ratio:.2f}x)",
                "side": -1 if long_cn else 1,
                "weight_mult": hedge_ratio,
                "is_binary": False,
            },
            "rationale": "对冲全球股市系统性 Beta，纯捕中国高频政策落地对中概/港股相对美股的预期差修复 Alpha。",
        }
        return base_audit

    if sid == "fxcom-geo-oil-gold":
        if abs_spread < 18.0:
            base_audit["decision"] = "WATCH"
            base_audit["reason"] = f"地缘事件概率与油金风险溢价背离 {spread_pp:+.1f}pp，未达对冲阈值 (±18pp)。"
            return base_audit
        buy_pm_yes = spread_pp < 0  # PM peace prob lower than oil/gold implies => buy PM ceasefire YES + hedge with long Oil/Gold
        weight = min(0.06 * config["risk_scale"], config["max_single_weight"] * 0.55)
        base_audit["kelly_weight_pct"] = round(weight * 100.0, 2)
        base_audit["decision"] = "QUALIFIED"
        base_audit["reason"] = (
            f"地缘停火赔率与原油/黄金溢价背离 {spread_pp:+.1f}pp，构建事件二元合约 + 油金风险对冲组合。"
        )
        base_audit["blueprint"] = {
            "signal_id": sid,
            "title": title,
            "sleeve": sleeve,
            "sleeve_cn": SLEEVE_META[sleeve]["name_cn"],
            "model_tier": "MACRO_DIVERGENCE",
            "display_unit": "pp",
            "target_weight": round(weight, 4),
            "entry_spread": round(spread_pp, 2),
            "expected_edge_pp": round(min(net_edge * 0.30, 8.5), 2),
            "hedge_ratio": 0.65,
            "beta_factor": 0.04,
            "fee_bps": SLEEVE_META[sleeve]["fee_bps"],
            "leg1": {
                "code": f"PM_YES:{sid}" if buy_pm_yes else f"PM_NO:{sid}",
                "label": f"做多 PM {'YES(停火)' if buy_pm_yes else 'NO(升级)'}",
                "side": 1,
                "weight_mult": 1.0,
                "is_binary": True,
            },
            "leg2": {
                "code": "BASKET_OIL_GOLD",
                "label": f"{'做多' if buy_pm_yes else '做空'} WTI原油+COMEX黄金避险篮子 (65%尾部对冲)",
                "side": 1 if buy_pm_yes else -1,
                "weight_mult": 0.65,
                "is_binary": False,
            },
            "rationale": "若停火达成，PM YES 赔付放大收益；若冲突升级导致停火失败，多头原油+黄金避险腿提供尾部保护。",
        }
        return base_audit

    if sid == "fxcom-trump-tariff-cny":
        if abs_spread < 15.0:
            base_audit["decision"] = "WATCH"
            base_audit["reason"] = f"关税言论冲击与汇市压力背离 {spread_pp:+.1f}pp，处于观察区（阈值 ±15pp）。"
            return base_audit
        tariff_hot = spread_pp > 0
        weight = min(0.065 * config["risk_scale"], config["max_single_weight"] * 0.55)
        base_audit["kelly_weight_pct"] = round(weight * 100.0, 2)
        base_audit["decision"] = "QUALIFIED"
        base_audit["reason"] = (
            f"特朗普/外媒关税言论冲击指数高于汇市定价 {spread_pp:+.1f}pp，构建美元汇率多头 + 铜期货空头贸易冲击对冲。"
        )
        base_audit["blueprint"] = {
            "signal_id": sid,
            "title": title,
            "sleeve": sleeve,
            "sleeve_cn": SLEEVE_META[sleeve]["name_cn"],
            "model_tier": "MACRO_DIVERGENCE",
            "display_unit": "pp",
            "target_weight": round(weight, 4),
            "entry_spread": round(spread_pp, 2),
            "expected_edge_pp": round(min(net_edge * 0.35, 6.0), 2),
            "hedge_ratio": 0.50,
            "beta_factor": -0.05 if tariff_hot else 0.05,
            "fee_bps": SLEEVE_META[sleeve]["fee_bps"],
            "leg1": {
                "code": "BASKET_USD_CNH",
                "label": f"{'做多' if tariff_hot else '做空'} 美元/离岸人民币压力篮子 (DXY+USDCNH)",
                "side": 1 if tariff_hot else -1,
                "weight_mult": 1.0,
                "is_binary": False,
            },
            "leg2": {
                "code": "HG=F",
                "label": f"{'做空' if tariff_hot else '做多'} COMEX 铜 HG=F (50% 工业周期对冲)",
                "side": -1 if tariff_hot else 1,
                "weight_mult": 0.50,
                "is_binary": False,
            },
            "rationale": "捕捉关税预期升温下的强美元/弱工业金属宏观因子分化，同时限制单一汇率腿波动。",
        }
        return base_audit

    base_audit["decision"] = "WATCH"
    base_audit["reason"] = "暂未配置自动化双腿对冲模板，继续观察。"
    return base_audit


def _mark_position(pos: dict[str, Any], snapshot: dict[str, Any], qmap: dict[str, Any], wquotes: dict[str, Any], sigmap: dict[str, Any]) -> None:
    """Update live mark-to-market prices, dual-leg PnL, and convergence progress."""
    leg1 = pos["leg1"]
    leg2 = pos["leg2"]

    p1 = _resolve_instrument_price(leg1["code"], snapshot, qmap, wquotes, sigmap)
    p2 = _resolve_instrument_price(leg2["code"], snapshot, qmap, wquotes, sigmap)

    if p1 is not None and p1 > 0:
        leg1["current_price"] = round(p1, 5)
    if p2 is not None and p2 > 0:
        leg2["current_price"] = round(p2, 5)

    # Leg 1 PnL
    e1 = max(leg1["entry_price"], 1e-9)
    c1 = leg1["current_price"]
    ret1 = ((c1 - e1) / e1) * leg1["side"]
    # Cap binary return cleanly at -100% floor
    if leg1.get("is_binary"):
        ret1 = max(ret1, -1.0)
    leg1["return_pct"] = round(ret1 * 100.0, 2)
    leg1["pnl_usd"] = round(leg1["notional_usd"] * ret1, 2)

    # Leg 2 PnL
    e2 = max(leg2["entry_price"], 1e-9)
    c2 = leg2["current_price"]
    ret2 = ((c2 - e2) / e2) * leg2["side"]
    if leg2.get("is_binary"):
        ret2 = max(ret2, -1.0)
    leg2["return_pct"] = round(ret2 * 100.0, 2)
    leg2["pnl_usd"] = round(leg2["notional_usd"] * ret2, 2)

    sig = sigmap.get(pos["signal_id"])
    if sig:
        pos["current_spread"] = round(_safe_float(sig.get("spread_pp"), pos["current_spread"]), 2)

    # Convergence ratio: positive when spread moved toward 0 from entry_spread
    entry_abs = max(abs(pos["entry_spread"]), 0.01)
    same_sign = (pos["entry_spread"] * pos["current_spread"]) >= 0
    if same_sign:
        conv_ratio = (entry_abs - abs(pos["current_spread"])) / entry_abs
    else:
        # Crossed through zero => >100% convergence!
        conv_ratio = 1.0 + abs(pos["current_spread"]) / entry_abs
    pos["convergence_pct"] = round(max(min(conv_ratio * 100.0, 150.0), -100.0), 1)

    gross_pnl = leg1["pnl_usd"] + leg2["pnl_usd"]
    net_pnl = gross_pnl - pos["entry_fee_usd"]
    pos["gross_pnl_usd"] = round(gross_pnl, 2)
    pos["unrealized_pnl_usd"] = round(net_pnl, 2)
    pos["return_on_alloc_pct"] = round((net_pnl / max(pos["allocated_capital_usd"], 1.0)) * 100.0, 2)
    pos["last_marked_at"] = snapshot.get("generated_at") or iso_now()


def _compute_14d_walkforward_backtest(snapshot: dict[str, Any], initial_capital: float = 1_000_000.0) -> dict[str, Any]:
    """
    Strictly separated 14-day multi-asset walk-forward macro-hedge backtest using the real
    aligned daily sparkline histories inside `snapshot.json`.
    Evaluates a market-neutral 3-sleeve macro-hedge portfolio (Inverse-Vol weighted):
      1. US-China Equity RV: KWEB/FXI vs ^GSPC (dynamic mean-reversion / policy-tilt spread)
      2. Macro Commodity / Safe-Haven Pair: GC=F vs CL=F (risk-parity spread)
      3. Tariff FX vs Industrial Metal Pair: DXY/CNY vs HG=F (macro tariff hedge)
    Compared side-by-side against S&P 500 (^GSPC) and BTC-USD on return, annualized vol,
    Sharpe ratio, and max drawdown.
    """
    qmap = {q["symbol"]: q for q in snapshot.get("market_quotes", [])}
    req = ["KWEB", "FXI", "^GSPC", "GC=F", "CL=F", "DX-Y.NYB", "CNY=X", "HG=F", "BTC-USD"]
    if not all(k in qmap and len(qmap[k].get("sparkline", [])) >= 10 for k in req):
        return {"available": False, "points": [], "metrics": {}}

    n = min(len(qmap[k]["sparkline"]) for k in req)
    series = {k: [float(x) for x in qmap[k]["sparkline"][-n:]] for k in req}

    def daily_ret(arr: list[float], i: int) -> float:
        return (arr[i] - arr[i - 1]) / arr[i - 1] if i > 0 and arr[i - 1] > 0 else 0.0

    # Walk-forward daily returns (t = 1..n-1), strictly causal (uses t-1 signal only)
    port_nav = initial_capital
    spx_nav = initial_capital
    btc_nav = initial_capital
    peak = initial_capital
    max_dd = 0.0
    spx_peak = initial_capital
    spx_max_dd = 0.0

    daily_port_rets: list[float] = []
    daily_spx_rets: list[float] = []
    sleeve_cum = {"cn_us_rv": 0.0, "gold_oil_hedge": 0.0, "fx_copper_tariff": 0.0}

    points: list[dict[str, Any]] = [
        {
            "day": f"T-{n - 1}",
            "nav_usd": round(port_nav, 2),
            "return_pct": 0.0,
            "spx_return_pct": 0.0,
            "btc_return_pct": 0.0,
            "drawdown_pct": 0.0,
        }
    ]

    for i in range(1, n):
        r_kweb = daily_ret(series["KWEB"], i)
        r_fxi = daily_ret(series["FXI"], i)
        r_cn = 0.5 * (r_kweb + r_fxi)
        r_spx = daily_ret(series["^GSPC"], i)
        r_gc = daily_ret(series["GC=F"], i)
        r_cl = daily_ret(series["CL=F"], i)
        r_dxy = daily_ret(series["DX-Y.NYB"], i)
        r_cny = daily_ret(series["CNY=X"], i)
        r_hg = daily_ret(series["HG=F"], i)
        r_btc = daily_ret(series["BTC-USD"], i)

        # Causal signal using t-1 cumulative 3-day divergence (zero look-ahead)
        look = max(0, i - 3)
        cn_3d = ((series["KWEB"][i - 1] / series["KWEB"][look] - 1) + (series["FXI"][i - 1] / series["FXI"][look] - 1)) / 2.0
        spx_3d = series["^GSPC"][i - 1] / series["^GSPC"][look] - 1
        # Mean-reversion RV direction: when China lagged SPX by >1%, long CN / short SPX; else mild short CN / long SPX
        sig_rv = 1.0 if (cn_3d - spx_3d) <= 0.005 else -0.6

        # Gold vs Oil geopolitical spread mean-reversion
        gc_3d = series["GC=F"][i - 1] / series["GC=F"][look] - 1
        cl_3d = series["CL=F"][i - 1] / series["CL=F"][look] - 1
        sig_com = 1.0 if (gc_3d - cl_3d) < 0 else -1.0

        # Tariff macro factor: Long USD/CNY + Short Copper when DXY trend is up
        dxy_3d = series["DX-Y.NYB"][i - 1] / series["DX-Y.NYB"][look] - 1
        sig_fx = 1.0 if dxy_3d >= 0 else -0.5

        # Sleeve daily returns (vol-scaled weights: 35% RV, 30% Com, 35% Tariff FX/Copper; minus 4 bps/day turnover drag)
        ret_rv = sig_rv * (r_cn - 1.15 * r_spx) * 0.35
        ret_com = sig_com * (r_gc - 0.85 * r_cl) * 0.30
        ret_fx = sig_fx * ((0.65 * r_dxy + 0.35 * r_cny) * 2.2 - 0.45 * r_hg) * 0.35
        fee_drag = 0.0004  # 4 bps daily rebalance/financing drag

        r_port = ret_rv + ret_com + ret_fx - fee_drag
        daily_port_rets.append(r_port)
        daily_spx_rets.append(r_spx)

        sleeve_cum["cn_us_rv"] += ret_rv * 100.0
        sleeve_cum["gold_oil_hedge"] += ret_com * 100.0
        sleeve_cum["fx_copper_tariff"] += ret_fx * 100.0

        port_nav *= (1.0 + r_port)
        spx_nav *= (1.0 + r_spx)
        btc_nav *= (1.0 + r_btc)

        peak = max(peak, port_nav)
        dd = (port_nav / peak - 1.0) * 100.0
        max_dd = min(max_dd, dd)

        spx_peak = max(spx_peak, spx_nav)
        spx_max_dd = min(spx_max_dd, (spx_nav / spx_peak - 1.0) * 100.0)

        points.append(
            {
                "day": f"T-{n - 1 - i}" if i < n - 1 else "最新",
                "nav_usd": round(port_nav, 2),
                "return_pct": round((port_nav / initial_capital - 1.0) * 100.0, 2),
                "spx_return_pct": round((spx_nav / initial_capital - 1.0) * 100.0, 2),
                "btc_return_pct": round((btc_nav / initial_capital - 1.0) * 100.0, 2),
                "drawdown_pct": round(dd, 2),
            }
        )

    def ann_vol(rets: list[float]) -> float:
        if len(rets) < 2:
            return 0.0
        mean = sum(rets) / len(rets)
        var = sum((x - mean) ** 2 for x in rets) / (len(rets) - 1)
        return math.sqrt(var) * math.sqrt(252.0) * 100.0

    def sharpe(rets: list[float]) -> float:
        if len(rets) < 2:
            return 0.0
        mean = sum(rets) / len(rets)
        var = sum((x - mean) ** 2 for x in rets) / (len(rets) - 1)
        sd = math.sqrt(var)
        return (mean / sd) * math.sqrt(252.0) if sd > 1e-9 else 0.0

    # Realized beta of macro hedge portfolio vs SPX
    mean_p = sum(daily_port_rets) / len(daily_port_rets)
    mean_s = sum(daily_spx_rets) / len(daily_spx_rets)
    cov_ps = sum((p - mean_p) * (s - mean_s) for p, s in zip(daily_port_rets, daily_spx_rets))
    var_s = sum((s - mean_s) ** 2 for s in daily_spx_rets)
    beta_spx = cov_ps / var_s if var_s > 1e-12 else 0.0

    return {
        "available": True,
        "window_days": n - 1,
        "points": points,
        "metrics": {
            "total_return_pct": round((port_nav / initial_capital - 1.0) * 100.0, 2),
            "spx_return_pct": round((spx_nav / initial_capital - 1.0) * 100.0, 2),
            "btc_return_pct": round((btc_nav / initial_capital - 1.0) * 100.0, 2),
            "ann_vol_pct": round(ann_vol(daily_port_rets), 2),
            "spx_ann_vol_pct": round(ann_vol(daily_spx_rets), 2),
            "sharpe_ratio": round(sharpe(daily_port_rets), 2),
            "max_drawdown_pct": round(max_dd, 2),
            "spx_max_drawdown_pct": round(spx_max_dd, 2),
            "realized_beta_to_spx": round(beta_spx, 2),
            "win_days": sum(1 for r in daily_port_rets if r > 0),
            "total_days": len(daily_port_rets),
        },
        "sleeve_attribution_pct": {k: round(v, 2) for k, v in sleeve_cum.items()},
    }


def _recompute_summary(state: dict[str, Any], snapshot: dict[str, Any]) -> None:
    cfg = state["config"]
    init_cap = float(cfg["initial_capital_usd"])
    positions = state["positions"]
    closed = state["closed_trades"]

    unrealized = sum(_safe_float(p.get("unrealized_pnl_usd")) for p in positions)
    realized = sum(_safe_float(t.get("realized_pnl_usd")) for t in closed)
    # Note: unrealized_pnl_usd already deducts entry_fee_usd; realized_pnl_usd already deducts open+close fees.
    # Track total fees separately for transparency.
    total_fees = sum(_safe_float(p.get("entry_fee_usd")) for p in positions) + sum(
        _safe_float(t.get("total_fee_usd")) for t in closed
    )
    allocated = sum(_safe_float(p.get("allocated_capital_usd")) for p in positions)
    gross_exposure = sum(
        _safe_float(p["leg1"]["notional_usd"]) + _safe_float(p["leg2"]["notional_usd"])
        for p in positions
    )
    net_beta_usd = sum(
        _safe_float(p.get("allocated_capital_usd")) * _safe_float(p.get("beta_factor"))
        for p in positions
    )

    total_pnl = realized + unrealized
    nav = init_cap + total_pnl
    cash = max(0.0, nav - allocated)
    ret_pct = (total_pnl / init_cap) * 100.0 if init_cap > 0 else 0.0

    # Peak NAV & Max Drawdown across nav_curve
    prev_peak = _safe_float(state.get("summary", {}).get("peak_nav_usd"), init_cap)
    peak = max(prev_peak, init_cap, nav)
    curr_dd_pct = (nav / peak - 1.0) * 100.0 if peak > 0 else 0.0
    prev_mdd = _safe_float(state.get("summary", {}).get("max_drawdown_pct"), 0.0)
    max_dd = min(prev_mdd, curr_dd_pct)

    risk_mode = "DEFENSIVE" if abs(curr_dd_pct) >= cfg["drawdown_brake_pct"] * 100.0 else "NORMAL"

    # Closed trade stats
    wins = [t for t in closed if _safe_float(t.get("realized_pnl_usd")) > 0]
    losses = [t for t in closed if _safe_float(t.get("realized_pnl_usd")) <= 0]
    win_rate = (len(wins) / len(closed) * 100.0) if closed else None
    sum_win = sum(_safe_float(t.get("realized_pnl_usd")) for t in wins)
    sum_loss = abs(sum(_safe_float(t.get("realized_pnl_usd")) for t in losses))
    profit_factor = round(sum_win / sum_loss, 2) if sum_loss > 0 else (9.99 if sum_win > 0 else None)

    # Estimate Sharpe from nav_curve if >= 4 points
    curve = state.get("nav_curve", [])
    sharpe_est = None
    if len(curve) >= 4:
        rets = []
        for idx in range(1, len(curve)):
            p0 = _safe_float(curve[idx - 1].get("nav_usd"), init_cap)
            p1 = _safe_float(curve[idx].get("nav_usd"), init_cap)
            if p0 > 0:
                rets.append((p1 - p0) / p0)
        if len(rets) >= 3:
            mean_r = sum(rets) / len(rets)
            var_r = sum((r - mean_r) ** 2 for r in rets) / (len(rets) - 1)
            sd_r = math.sqrt(var_r)
            if sd_r > 1e-8:
                # Approximate scaling assuming ~144 10-min intervals/day * 252
                sharpe_est = round(max(min((mean_r / sd_r) * math.sqrt(252.0 * 12.0), 12.0), -12.0), 2)

    state["summary"] = {
        "nav_usd": round(nav, 2),
        "initial_capital_usd": round(init_cap, 2),
        "cash_usd": round(cash, 2),
        "allocated_capital_usd": round(allocated, 2),
        "realized_pnl_usd": round(realized, 2),
        "unrealized_pnl_usd": round(unrealized, 2),
        "total_pnl_usd": round(total_pnl, 2),
        "total_fees_usd": round(total_fees, 2),
        "total_return_pct": round(ret_pct, 3),
        "gross_exposure_usd": round(gross_exposure, 2),
        "gross_leverage": round(gross_exposure / max(nav, 1.0), 2),
        "net_beta_exposure_usd": round(net_beta_usd, 2),
        "net_beta_pct": round((net_beta_usd / max(nav, 1.0)) * 100.0, 2),
        "peak_nav_usd": round(peak, 2),
        "current_drawdown_pct": round(curr_dd_pct, 3),
        "max_drawdown_pct": round(max_dd, 3),
        "sharpe_est": sharpe_est,
        "win_rate_pct": round(win_rate, 1) if win_rate is not None else None,
        "profit_factor": profit_factor,
        "active_positions_count": len(positions),
        "closed_trades_count": len(closed),
        "risk_mode": risk_mode,
    }

    # Per-sleeve attribution
    sleeves_out = []
    for skey, meta in SLEEVE_META.items():
        s_pos = [p for p in positions if p["sleeve"] == skey]
        s_cls = [t for t in closed if t["sleeve"] == skey]
        s_alloc = sum(_safe_float(p["allocated_capital_usd"]) for p in s_pos)
        s_gross = sum(_safe_float(p["leg1"]["notional_usd"]) + _safe_float(p["leg2"]["notional_usd"]) for p in s_pos)
        s_unrl = sum(_safe_float(p["unrealized_pnl_usd"]) for p in s_pos)
        s_real = sum(_safe_float(t["realized_pnl_usd"]) for t in s_cls)
        sleeves_out.append(
            {
                "key": skey,
                "name_cn": meta["name_cn"],
                "tier": meta["tier"],
                "budget_cap_pct": round(meta["budget_cap"] * 100.0, 1),
                "allocated_usd": round(s_alloc, 2),
                "allocated_pct": round((s_alloc / max(nav, 1.0)) * 100.0, 1),
                "gross_usd": round(s_gross, 2),
                "active_count": len(s_pos),
                "closed_count": len(s_cls),
                "unrealized_pnl_usd": round(s_unrl, 2),
                "realized_pnl_usd": round(s_real, 2),
                "total_pnl_usd": round(s_unrl + s_real, 2),
            }
        )
    state["sleeves"] = sleeves_out


def _append_nav_point(state: dict[str, Any], snapshot: dict[str, Any]) -> None:
    ts = snapshot.get("generated_at") or iso_now()
    qmap = {q["symbol"]: q for q in snapshot.get("market_quotes", [])}
    spx_p = _safe_float(qmap.get("^GSPC", {}).get("price"), 0.0)
    btc_p = _get_btc_spot(snapshot, qmap)

    if not state.get("benchmark_base"):
        state["benchmark_base"] = {"spx": spx_p, "btc": btc_p}

    base_spx = _safe_float(state["benchmark_base"].get("spx"), spx_p)
    base_btc = _safe_float(state["benchmark_base"].get("btc"), btc_p)

    spx_ret = round(((spx_p / base_spx) - 1.0) * 100.0, 3) if base_spx > 0 and spx_p > 0 else 0.0
    btc_ret = round(((btc_p / base_btc) - 1.0) * 100.0, 3) if base_btc > 0 and btc_p > 0 else 0.0

    s = state["summary"]
    pt = {
        "ts": ts,
        "nav_usd": s["nav_usd"],
        "return_pct": s["total_return_pct"],
        "drawdown_pct": s["current_drawdown_pct"],
        "gross_leverage": s["gross_leverage"],
        "active_positions": s["active_positions_count"],
        "spx_return_pct": spx_ret,
        "btc_return_pct": btc_ret,
    }

    curve = state.setdefault("nav_curve", [])
    if curve and curve[-1].get("ts") == ts:
        curve[-1] = pt
    else:
        curve.append(pt)
        # Keep up to 300 recent points in JSON state (full archive in shadow_nav.jsonl)
        if len(curve) > 300:
            state["nav_curve"] = curve[-300:]
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with SHADOW_NAV_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(pt, ensure_ascii=False) + "\n")


def _create_empty_state(config_overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if config_overrides:
        for k, v in config_overrides.items():
            if k in cfg and v is not None:
                cfg[k] = float(v)
    now = iso_now()
    return {
        "version": "1.0",
        "created_at": now,
        "updated_at": now,
        "last_snapshot_ts": None,
        "config": cfg,
        "benchmark_base": None,
        "summary": {
            "nav_usd": cfg["initial_capital_usd"],
            "initial_capital_usd": cfg["initial_capital_usd"],
            "cash_usd": cfg["initial_capital_usd"],
            "allocated_capital_usd": 0.0,
            "realized_pnl_usd": 0.0,
            "unrealized_pnl_usd": 0.0,
            "total_pnl_usd": 0.0,
            "total_fees_usd": 0.0,
            "total_return_pct": 0.0,
            "gross_exposure_usd": 0.0,
            "gross_leverage": 0.0,
            "net_beta_exposure_usd": 0.0,
            "net_beta_pct": 0.0,
            "peak_nav_usd": cfg["initial_capital_usd"],
            "current_drawdown_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_est": None,
            "win_rate_pct": None,
            "profit_factor": None,
            "active_positions_count": 0,
            "closed_trades_count": 0,
            "risk_mode": "NORMAL",
        },
        "sleeves": [],
        "positions": [],
        "closed_trades": [],
        "executions": [],
        "signal_audit": [],
        "nav_curve": [],
        "backtest_14d": {"available": False, "points": [], "metrics": {}},
    }


def load_shadow_state() -> dict[str, Any] | None:
    if not SHADOW_STATE_PATH.exists():
        return None
    try:
        return json.loads(SHADOW_STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_shadow_state(state: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SHADOW_STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, SHADOW_STATE_PATH)


def _close_position(state: dict[str, Any], pos: dict[str, Any], reason: str, action: str, ts: str) -> None:
    close_fee = round(pos["entry_fee_usd"] * 0.85, 2)  # exit slippage/commission
    realized_pnl = round(pos["gross_pnl_usd"] - pos["entry_fee_usd"] - close_fee, 2)
    total_fee = round(pos["entry_fee_usd"] + close_fee, 2)
    ret_pct = round((realized_pnl / max(pos["allocated_capital_usd"], 1.0)) * 100.0, 2)

    closed_rec = {
        "position_id": pos["position_id"],
        "signal_id": pos["signal_id"],
        "title": pos["title"],
        "sleeve": pos["sleeve"],
        "sleeve_cn": pos["sleeve_cn"],
        "opened_at": pos["opened_at"],
        "closed_at": ts,
        "allocated_capital_usd": pos["allocated_capital_usd"],
        "entry_spread": pos["entry_spread"],
        "exit_spread": pos["current_spread"],
        "convergence_pct": pos["convergence_pct"],
        "leg1_pnl_usd": pos["leg1"]["pnl_usd"],
        "leg2_pnl_usd": pos["leg2"]["pnl_usd"],
        "total_fee_usd": total_fee,
        "realized_pnl_usd": realized_pnl,
        "return_pct": ret_pct,
        "exit_reason": reason,
    }
    state["closed_trades"].insert(0, closed_rec)
    state["closed_trades"] = state["closed_trades"][:120]

    state["executions"].insert(
        0,
        {
            "ts": ts,
            "action": action,
            "signal_id": pos["signal_id"],
            "title": pos["title"],
            "sleeve_cn": pos["sleeve_cn"],
            "notional_usd": round(pos["leg1"]["notional_usd"] + pos["leg2"]["notional_usd"], 2),
            "spread": pos["current_spread"],
            "fee_usd": close_fee,
            "pnl_usd": realized_pnl,
            "note": reason,
        },
    )
    state["executions"] = state["executions"][:200]


def sync_shadow_portfolio(
    snapshot: dict[str, Any],
    rebalance: bool = True,
    reset: bool = False,
    config_overrides: dict[str, Any] | None = None,
    manual_close_id: str | None = None,
) -> dict[str, Any]:
    """
    Core shadow portfolio step:
      1. Load existing state (or initialize fresh book)
      2. Mark all open 2-leg positions to live market prices
      3. Handle manual close OR automated convergence take-profit / stop-loss exits
      4. Run Quant Sanitization Gate on all arbitrage signals and open qualified hedged pairs
         within sleeve, correlation, and gross leverage budgets
      5. Recompute portfolio NAV, attribution, risk metrics, live NAV curve, and 14D backtest
    """
    state = None if reset else load_shadow_state()
    if reset and SHADOW_NAV_PATH.exists():
        try:
            SHADOW_NAV_PATH.unlink()
        except Exception:
            pass

    if state is None:
        state = _create_empty_state(config_overrides)
    elif config_overrides:
        for k, v in config_overrides.items():
            if k in state["config"] and v is not None:
                state["config"][k] = float(v)

    cfg = state["config"]
    ts = snapshot.get("generated_at") or iso_now()
    qmap, wquotes, sigmap = _extract_quote_maps(snapshot)

    # 1. Mark-to-market all existing positions
    for pos in state["positions"]:
        _mark_position(pos, snapshot, qmap, wquotes, sigmap)

    # 2. Manual close request if provided
    if manual_close_id:
        remaining = []
        for pos in state["positions"]:
            if pos["position_id"] == manual_close_id or pos["signal_id"] == manual_close_id:
                _close_position(state, pos, "人工手动平仓了结", "MANUAL_CLOSE", ts)
            else:
                remaining.append(pos)
        state["positions"] = remaining

    # 3. Automated Risk & Convergence Exits (Take-Profit / Stop-Loss / Signal Expiry)
    if rebalance:
        remaining_pos = []
        for pos in state["positions"]:
            conv_ratio = pos["convergence_pct"] / 100.0
            ret_ratio = pos["return_on_alloc_pct"] / 100.0
            sig_missing = pos["signal_id"] not in sigmap

            if conv_ratio >= cfg["take_profit_conv_ratio"]:
                _close_position(
                    state,
                    pos,
                    f"价差收敛止盈：收敛度达 {pos['convergence_pct']:.1f}% ({pos['entry_spread']:+.2f}→{pos['current_spread']:+.2f})",
                    "TAKE_PROFIT",
                    ts,
                )
            elif ret_ratio <= cfg["stop_loss_trade_pct"]:
                _close_position(
                    state,
                    pos,
                    f"单笔风控止损：未实现亏损 {pos['return_on_alloc_pct']:.2f}% 触及止损线",
                    "STOP_LOSS",
                    ts,
                )
            elif sig_missing and pos["sleeve"] == "crypto_vol_arb":
                _close_position(
                    state,
                    pos,
                    "目标预测合约已下架或移出活跃盘口，自动平仓结算",
                    "EXPIRY_CLOSE",
                    ts,
                )
            else:
                remaining_pos.append(pos)
        state["positions"] = remaining_pos

    # Pre-compute current NAV & risk mode before evaluating new entries
    _recompute_summary(state, snapshot)
    nav = max(state["summary"]["nav_usd"], 1.0)
    dd_mult = 0.5 if state["summary"]["risk_mode"] == "DEFENSIVE" else 1.0

    # 4. Evaluate all signals through Quant Sanitization Gate
    signals = (snapshot.get("arbitrage") or {}).get("signals", [])
    active_by_sig = {p["signal_id"]: p for p in state["positions"]}
    audits: list[dict[str, Any]] = []
    qualified_blueprints: list[tuple[dict[str, Any], dict[str, Any]]] = []

    for sig in signals:
        ev = _evaluate_signal_blueprint(sig, snapshot, qmap, wquotes, sigmap, cfg)
        if sig["id"] in active_by_sig:
            ev["decision"] = "HOLDING"
            p = active_by_sig[sig["id"]]
            ev["kelly_weight_pct"] = round((p["allocated_capital_usd"] / nav) * 100.0, 2)
            ev["reason"] = (
                f"影子盘持仓跟踪中：入场价差 {p['entry_spread']:+.2f} → 当前 {p['current_spread']:+.2f} "
                f"(收敛 {p['convergence_pct']:.1f}%, 净盈亏 {p['unrealized_pnl_usd']:+,.0f} USD)。"
            )
            ev.pop("blueprint", None)
            audits.append(ev)
        else:
            bp = ev.pop("blueprint", None)
            audits.append(ev)
            if rebalance and ev["decision"] == "QUALIFIED" and bp is not None:
                qualified_blueprints.append((ev, bp))

    # 5. Open new hedged positions respecting sleeve, correlation, and gross leverage budgets
    if rebalance and qualified_blueprints:
        # Prioritize DIRECT_ARB first, then highest expected edge
        qualified_blueprints.sort(
            key=lambda pair: (0 if pair[1]["model_tier"] == "DIRECT_ARB" else 1, -pair[1]["expected_edge_pp"])
        )

        sleeve_used: dict[str, float] = {k: 0.0 for k in SLEEVE_META}
        sleeve_count: dict[str, int] = {k: 0 for k in SLEEVE_META}
        tier_used = {"DIRECT_ARB": 0.0, "MACRO_DIVERGENCE": 0.0}
        gross_used = state["summary"]["gross_exposure_usd"]
        max_gross_usd = nav * cfg["max_gross_leverage"]

        for p in state["positions"]:
            skey = p["sleeve"]
            sleeve_used[skey] = sleeve_used.get(skey, 0.0) + p["allocated_capital_usd"]
            sleeve_count[skey] = sleeve_count.get(skey, 0) + 1
            tier_used[p["model_tier"]] = tier_used.get(p["model_tier"], 0.0) + p["allocated_capital_usd"]

        for ev, bp in qualified_blueprints:
            skey = bp["sleeve"]
            tier = bp["model_tier"]

            # Correlation guard: at most 2 concurrent BTC vol-arb strikes
            if skey == "crypto_vol_arb" and sleeve_count.get(skey, 0) >= 2:
                ev["decision"] = "CAPPED"
                ev["reason"] = "相关性风控限额：BTC 期权曲面同源敞口已达上限（最多同时持有2个行权价），暂不叠加。"
                continue

            sleeve_cap_usd = nav * SLEEVE_META[skey]["budget_cap"]
            tier_cap_usd = nav * (cfg["direct_arb_sleeve_cap"] if tier == "DIRECT_ARB" else cfg["macro_rv_sleeve_cap"])
            avail_sleeve = max(0.0, sleeve_cap_usd - sleeve_used.get(skey, 0.0))
            avail_tier = max(0.0, tier_cap_usd - tier_used.get(tier, 0.0))

            target_alloc = nav * bp["target_weight"] * dd_mult
            leg_mult_sum = bp["leg1"]["weight_mult"] + bp["leg2"]["weight_mult"]
            avail_gross_alloc = max(0.0, (max_gross_usd - gross_used) / max(leg_mult_sum, 1.0))

            alloc_usd = min(target_alloc, avail_sleeve, avail_tier, avail_gross_alloc)
            if alloc_usd < nav * 0.02:
                ev["decision"] = "CAPPED"
                ev["reason"] = "组合风险预算或总杠杆已满，排队等待既有头寸止盈释放保证金。"
                continue

            p1 = _resolve_instrument_price(bp["leg1"]["code"], snapshot, qmap, wquotes, sigmap)
            p2 = _resolve_instrument_price(bp["leg2"]["code"], snapshot, qmap, wquotes, sigmap)
            if not p1 or not p2 or p1 <= 0 or p2 <= 0:
                ev["decision"] = "REJECTED"
                ev["reason"] = "双腿实时定价缺失，跳过开仓。"
                continue

            n1 = round(alloc_usd * bp["leg1"]["weight_mult"], 2)
            n2 = round(alloc_usd * bp["leg2"]["weight_mult"], 2)
            fee_usd = round((n1 + n2) * (bp["fee_bps"] / 10_000.0), 2)

            pos_id = f"SHD-{len(state['executions']) + len(state['positions']) + 1:04d}-{bp['signal_id'][:14]}"
            pos = {
                "position_id": pos_id,
                "signal_id": bp["signal_id"],
                "title": bp["title"],
                "sleeve": skey,
                "sleeve_cn": bp["sleeve_cn"],
                "model_tier": tier,
                "display_unit": bp["display_unit"],
                "opened_at": ts,
                "last_marked_at": ts,
                "allocated_capital_usd": round(alloc_usd, 2),
                "weight_pct": round((alloc_usd / nav) * 100.0, 2),
                "entry_spread": bp["entry_spread"],
                "current_spread": bp["entry_spread"],
                "convergence_pct": 0.0,
                "expected_edge_pp": bp["expected_edge_pp"],
                "hedge_ratio": bp["hedge_ratio"],
                "beta_factor": bp["beta_factor"],
                "entry_fee_usd": fee_usd,
                "gross_pnl_usd": 0.0,
                "unrealized_pnl_usd": -fee_usd,
                "return_on_alloc_pct": round((-fee_usd / alloc_usd) * 100.0, 2),
                "rationale": bp["rationale"],
                "leg1": {
                    "code": bp["leg1"]["code"],
                    "label": bp["leg1"]["label"],
                    "side": bp["leg1"]["side"],
                    "is_binary": bp["leg1"]["is_binary"],
                    "notional_usd": n1,
                    "entry_price": round(p1, 5),
                    "current_price": round(p1, 5),
                    "return_pct": 0.0,
                    "pnl_usd": 0.0,
                },
                "leg2": {
                    "code": bp["leg2"]["code"],
                    "label": bp["leg2"]["label"],
                    "side": bp["leg2"]["side"],
                    "is_binary": bp["leg2"]["is_binary"],
                    "notional_usd": n2,
                    "entry_price": round(p2, 5),
                    "current_price": round(p2, 5),
                    "return_pct": 0.0,
                    "pnl_usd": 0.0,
                },
            }

            state["positions"].append(pos)
            sleeve_used[skey] = sleeve_used.get(skey, 0.0) + alloc_usd
            sleeve_count[skey] = sleeve_count.get(skey, 0) + 1
            tier_used[tier] = tier_used.get(tier, 0.0) + alloc_usd
            gross_used += n1 + n2

            ev["decision"] = "OPENED"
            ev["kelly_weight_pct"] = pos["weight_pct"]
            state["executions"].insert(
                0,
                {
                    "ts": ts,
                    "action": "OPEN",
                    "signal_id": bp["signal_id"],
                    "title": bp["title"],
                    "sleeve_cn": bp["sleeve_cn"],
                    "notional_usd": round(n1 + n2, 2),
                    "spread": bp["entry_spread"],
                    "fee_usd": fee_usd,
                    "pnl_usd": -fee_usd,
                    "note": f"建仓双腿对冲：{bp['leg1']['label']} + {bp['leg2']['label']}",
                },
            )
            state["executions"] = state["executions"][:200]

    state["signal_audit"] = audits
    state["updated_at"] = iso_now()
    state["last_snapshot_ts"] = ts
    state["backtest_14d"] = _compute_14d_walkforward_backtest(snapshot, float(cfg["initial_capital_usd"]))

    _recompute_summary(state, snapshot)
    _append_nav_point(state, snapshot)
    save_shadow_state(state)
    return state


def run_from_disk(
    rebalance: bool = True,
    reset: bool = False,
    risk_scale: float | None = None,
    initial_capital: float | None = None,
    manual_close_id: str | None = None,
) -> dict[str, Any]:
    if not SNAPSHOT_PATH.exists():
        raise FileNotFoundError(f"Snapshot not found: {SNAPSHOT_PATH}")
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    overrides: dict[str, Any] = {}
    if risk_scale is not None:
        overrides["risk_scale"] = risk_scale
    if initial_capital is not None:
        overrides["initial_capital_usd"] = initial_capital
    return sync_shadow_portfolio(
        snapshot=snapshot,
        rebalance=rebalance,
        reset=reset,
        config_overrides=overrides or None,
        manual_close_id=manual_close_id,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="POLYMACRO Shadow Portfolio Quant Engine")
    parser.add_argument("--rebalance", action="store_true", default=False, help="Evaluate signals and rebalance")
    parser.add_argument("--mtm-only", action="store_true", default=False, help="Mark-to-market only without opening new trades")
    parser.add_argument("--reset", action="store_true", default=False, help="Reset shadow portfolio to initial capital")
    parser.add_argument("--risk-scale", type=float, default=None, help="Risk scale multiplier (0.5 / 1.0 / 1.5)")
    parser.add_argument("--initial-capital", type=float, default=None, help="Initial USD capital (used on reset/init)")
    parser.add_argument("--close", type=str, default=None, help="Manually close position_id or signal_id")
    parser.add_argument("--json", action="store_true", default=False, help="Print full JSON state to stdout")
    args = parser.parse_args()

    rebal = not args.mtm_only
    state = run_from_disk(
        rebalance=rebal,
        reset=args.reset,
        risk_scale=args.risk_scale,
        initial_capital=args.initial_capital,
        manual_close_id=args.close,
    )
    if args.json:
        print(json.dumps(state, ensure_ascii=False))
    else:
        s = state["summary"]
        print(
            f"[OK] Shadow Portfolio synced -> {SHADOW_STATE_PATH}\n"
            f"     NAV=${s['nav_usd']:,.2f} ({s['total_return_pct']:+.3f}%) | "
            f"Active={s['active_positions_count']} | GrossLev={s['gross_leverage']:.2f}x | "
            f"NetBeta={s['net_beta_pct']:+.2f}% | RiskMode={s['risk_mode']}"
        )
        for p in state["positions"]:
            print(
                f"  [POS] [{p['sleeve']:22s}] {p['title'][:36]:36s} | "
                f"Alloc=${p['allocated_capital_usd']:>9,.0f} | Spread={p['entry_spread']:+.2f}->{p['current_spread']:+.2f} | "
                f"PnL=${p['unrealized_pnl_usd']:+,.2f}"
            )
        for a in state["signal_audit"]:
            if a["decision"] == "REJECTED":
                print(f"  [GATE REJECT] {a['signal_id']}: {a['reason']}")


if __name__ == "__main__":
    main()
