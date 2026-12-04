"""
Batched Institutional Market & Macro Data Adapter via Wind Relay API.

Strictly respects relay concurrency limits (max 3 active jobs/user):
  - Job 1: Single batched `wsq` snapshot for 17 CN bond/equity/FX/commodity instruments
  - Job 2: Single batched `edb` query for 8 verified CN/US official macro anchors

Never prints or exposes credentials or internal host URLs in returned payloads.
Gracefully degrades to empty bundle if WIND_EMPLOYEE_TOKEN is not configured.
"""

from __future__ import annotations

import concurrent.futures
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from config import WIND_EMPLOYEE_TOKEN, WIND_SITE_URL
from wind_client import WindClient

# Verified live WSQ instruments (17 codes, single batched request)
WIND_WSQ_INSTRUMENTS: list[dict[str, str]] = [
    # China Government Bond Futures
    {"code": "TL.CFE", "name_cn": "30Y国债期货", "group": "cn_rates", "unit": "pts"},
    {"code": "T.CFE", "name_cn": "10Y国债期货", "group": "cn_rates", "unit": "pts"},
    {"code": "SHIBOR1W.IR", "name_cn": "Shibor 1周", "group": "cn_rates", "unit": "%"},
    # China Equities & Index Futures
    {"code": "000300.SH", "name_cn": "沪深300", "group": "cn_equities", "unit": "idx"},
    {"code": "IF.CFE", "name_cn": "沪深300期货 IF", "group": "cn_equities", "unit": "idx"},
    {"code": "000852.SH", "name_cn": "中证1000", "group": "cn_equities", "unit": "idx"},
    {"code": "IM.CFE", "name_cn": "中证1000期货 IM", "group": "cn_equities", "unit": "idx"},
    {"code": "000688.SH", "name_cn": "科创50", "group": "cn_equities", "unit": "idx"},
    {"code": "HSTECH.HI", "name_cn": "恒生科技", "group": "cn_equities", "unit": "idx"},
    {"code": "HSI.HI", "name_cn": "恒生指数", "group": "cn_equities", "unit": "idx"},
    # Onshore / Offshore FX
    {"code": "USDCNY.FX", "name_cn": "在岸美元/人民币", "group": "cn_fx", "unit": "fx"},
    {"code": "USDCNH.FX", "name_cn": "离岸美元/人民币", "group": "cn_fx", "unit": "fx"},
    # Domestic & Global Commodity Benchmarks
    {"code": "AU.SHF", "name_cn": "沪金主连(元/克)", "group": "cn_commodities", "unit": "¥"},
    {"code": "SC.INE", "name_cn": "上海原油(元/桶)", "group": "cn_commodities", "unit": "¥"},
    {"code": "B.IPE", "name_cn": "布伦特原油", "group": "cn_commodities", "unit": "$"},
    {"code": "CU.SHF", "name_cn": "沪铜主连(元/吨)", "group": "cn_commodities", "unit": "¥"},
    {"code": "RB.SHF", "name_cn": "螺纹钢主连", "group": "cn_commodities", "unit": "¥"},
    {"code": "I.DCE", "name_cn": "铁矿石主连", "group": "cn_commodities", "unit": "¥"},
]

# Verified CN/US official macro indicators (single batched EDB request)
WIND_EDB_INDICATORS: list[dict[str, str]] = [
    {"code": "M1001654", "key": "cn_10y", "name_cn": "中国10Y国债收益率", "unit": "%", "region": "CN"},
    {"code": "M1001647", "key": "cn_2y", "name_cn": "中国2Y国债收益率", "unit": "%", "region": "CN"},
    {"code": "G0000891", "key": "us_10y", "name_cn": "美国10Y国债收益率", "unit": "%", "region": "US"},
    {"code": "G0000886", "key": "us_2y", "name_cn": "美国2Y国债收益率", "unit": "%", "region": "US"},
    {"code": "M0017126", "key": "cn_pmi", "name_cn": "中国制造业PMI", "unit": "", "region": "CN"},
    {"code": "M0000612", "key": "cn_cpi", "name_cn": "中国CPI同比", "unit": "%", "region": "CN"},
    {"code": "G0000027", "key": "us_cpi", "name_cn": "美国CPI同比", "unit": "%", "region": "US"},
    {"code": "G0005428", "key": "us_core_pce", "name_cn": "美国核心PCE同比", "unit": "%", "region": "US"},
    {"code": "M0067855", "key": "cny_mid", "name_cn": "人民币汇率中间价", "unit": "", "region": "CN"},
]


def _safe_num(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
        return f if f == f else None
    except Exception:
        return None


def collect_wind_bundle() -> tuple[dict[str, Any], dict[str, Any]]:
    t0 = time.time()
    empty_bundle: dict[str, Any] = {
        "enabled": False,
        "quotes": [],
        "macro_anchors": [],
        "derived": {},
    }

    if not WIND_EMPLOYEE_TOKEN or not WIND_SITE_URL:
        return empty_bundle, {
            "source": "中国债汇商与中美宏观库",
            "ok": False,
            "count": 0,
            "error": "未配置增强源环境变量",
            "latency_ms": 0,
        }

    client = WindClient(site=WIND_SITE_URL, token=WIND_EMPLOYEE_TOKEN)
    today = datetime.now(timezone.utc)
    start_str = (today - timedelta(days=95)).strftime("%Y-%m-%d")
    end_str = today.strftime("%Y-%m-%d")

    wsq_codes = ",".join(item["code"] for item in WIND_WSQ_INSTRUMENTS)
    edb_codes = ",".join(item["code"] for item in WIND_EDB_INDICATORS)

    def fetch_wsq() -> dict[str, Any]:
        return client.wsq(wsq_codes, "rt_last,rt_pre_close,rt_pct_chg")

    def fetch_edb() -> dict[str, Any]:
        return client.edb(edb_codes, start_str, end_str, "Fill=Previous")

    quotes_out: list[dict[str, Any]] = []
    macro_out: list[dict[str, Any]] = []
    errors: list[str] = []

    # Run at most 2 concurrent jobs (strictly <= 3 user limit)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f_wsq = ex.submit(fetch_wsq)
        f_edb = ex.submit(fetch_edb)

        try:
            r_wsq = f_wsq.result()
            data = r_wsq.get("data") or []
            last_row = data[0] if len(data) > 0 else []
            pre_row = data[1] if len(data) > 1 else []
            pct_row = data[2] if len(data) > 2 else []

            for idx, cfg in enumerate(WIND_WSQ_INSTRUMENTS):
                last_v = _safe_num(last_row[idx] if idx < len(last_row) else None)
                pre_v = _safe_num(pre_row[idx] if idx < len(pre_row) else None)
                pct_raw = _safe_num(pct_row[idx] if idx < len(pct_row) else None)
                if last_v is None or last_v <= 0:
                    continue
                if pct_raw is not None:
                    # Wind rt_pct_chg is decimal ratio (e.g. -0.0129 = -1.29%)
                    chg_pct = round(pct_raw * 100.0, 2)
                elif pre_v and pre_v > 0:
                    chg_pct = round((last_v - pre_v) / pre_v * 100.0, 2)
                else:
                    chg_pct = 0.0

                quotes_out.append(
                    {
                        "code": cfg["code"],
                        "name_cn": cfg["name_cn"],
                        "group": cfg["group"],
                        "unit": cfg["unit"],
                        "price": round(last_v, 4),
                        "prev_close": round(pre_v, 4) if pre_v else round(last_v, 4),
                        "change_1d_pct": chg_pct,
                    }
                )
        except Exception as exc:
            errors.append(f"wsq:{type(exc).__name__}")

        try:
            r_edb = f_edb.result()
            times = r_edb.get("times") or []
            edata = r_edb.get("data") or []
            for idx, cfg in enumerate(WIND_EDB_INDICATORS):
                series = edata[idx] if idx < len(edata) else []
                pts = [(t, _safe_num(v)) for t, v in zip(times, series) if _safe_num(v) is not None]
                if not pts:
                    continue
                latest_t, latest_v = pts[-1]
                # Find previous distinct value for meaningful change
                prev_v = latest_v
                for _, pv in reversed(pts[:-1]):
                    if pv is not None and abs(pv - latest_v) > 1e-6:
                        prev_v = pv
                        break
                delta = round(latest_v - prev_v, 4) if prev_v is not None else 0.0
                macro_out.append(
                    {
                        "key": cfg["key"],
                        "name_cn": cfg["name_cn"],
                        "unit": cfg["unit"],
                        "region": cfg["region"],
                        "value": round(latest_v, 4),
                        "delta": delta,
                        "as_of": str(latest_t),
                    }
                )
        except Exception as exc:
            errors.append(f"edb:{type(exc).__name__}")

    # Compute key institutional derived metrics
    qmap = {q["code"]: q for q in quotes_out}
    mmap = {m["key"]: m for m in macro_out}
    derived: dict[str, Any] = {}

    if "cn_10y" in mmap and "us_10y" in mmap:
        derived["cn_us_10y_spread_bps"] = round((mmap["cn_10y"]["value"] - mmap["us_10y"]["value"]) * 100.0, 1)
    if "cn_2y" in mmap and "us_2y" in mmap:
        derived["cn_us_2y_spread_bps"] = round((mmap["cn_2y"]["value"] - mmap["us_2y"]["value"]) * 100.0, 1)
    if "cn_10y" in mmap and "cn_2y" in mmap:
        derived["cn_10y_2y_bps"] = round((mmap["cn_10y"]["value"] - mmap["cn_2y"]["value"]) * 100.0, 1)
    if "us_10y" in mmap and "us_2y" in mmap:
        derived["us_10y_2y_bps"] = round((mmap["us_10y"]["value"] - mmap["us_2y"]["value"]) * 100.0, 1)

    if "USDCNH.FX" in qmap and "USDCNY.FX" in qmap:
        cnh = qmap["USDCNH.FX"]["price"]
        cny = qmap["USDCNY.FX"]["price"]
        derived["cnh_cny_pips"] = round((cnh - cny) * 10000.0, 1)

    if "IF.CFE" in qmap and "000300.SH" in qmap:
        basis = qmap["IF.CFE"]["price"] - qmap["000300.SH"]["price"]
        derived["if_basis_pts"] = round(basis, 2)
        derived["if_basis_pct"] = round(basis / qmap["000300.SH"]["price"] * 100.0, 2)

    if "IM.CFE" in qmap and "000852.SH" in qmap:
        basis = qmap["IM.CFE"]["price"] - qmap["000852.SH"]["price"]
        derived["im_basis_pts"] = round(basis, 2)
        derived["im_basis_pct"] = round(basis / qmap["000852.SH"]["price"] * 100.0, 2)

    total_count = len(quotes_out) + len(macro_out)
    bundle = {
        "enabled": total_count > 0,
        "quotes": quotes_out,
        "macro_anchors": macro_out,
        "derived": derived,
    }
    status = {
        "source": "中国债汇商与中美宏观库",
        "ok": total_count > 0,
        "count": total_count,
        "errors": len(errors),
        "latency_ms": int((time.time() - t0) * 1000),
    }
    return bundle, status
