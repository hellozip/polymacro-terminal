"use client";

import React, { useMemo, useState } from "react";
import {
  Activity,
  ArrowRight,
  BarChart2,
  Briefcase,
  CheckCircle2,
  History,
  Layers,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  TrendingUp,
  XCircle,
} from "lucide-react";
import type {
  ShadowPortfolioState,
  ShadowPosition,
  TerminalSnapshot,
} from "@/lib/types";
import { formatBeijingTime } from "./formatters";

interface Props {
  book?: "macro" | "ratesfx";
  shadow: ShadowPortfolioState | null;
  onUpdateShadow: (nextShadow: ShadowPortfolioState, nextSnapshot?: TerminalSnapshot) => void;
  compact?: boolean;
  onExpandAll?: () => void;
}

function fmtUsd(v: number, signed = false): string {
  if (!Number.isFinite(v)) return "$0";
  const abs = Math.abs(v);
  const str =
    abs >= 1_000_000
      ? `$${(abs / 1_000_000).toFixed(2)}M`
      : `$${abs.toLocaleString("en-US", { maximumFractionDigits: abs >= 1000 ? 0 : 2 })}`;
  if (v < 0) return `-${str}`;
  if (signed && v > 0) return `+${str}`;
  return str;
}

function fmtPrice(p: number, isBinary: boolean): string {
  if (!Number.isFinite(p)) return "-";
  if (isBinary) return `${(p * 100).toFixed(1)}¢`;
  if (p >= 1000) return p.toLocaleString("en-US", { maximumFractionDigits: 1 });
  if (p >= 10) return p.toFixed(2);
  return p.toFixed(4);
}

interface ChartSeriesPoint {
  label: string;
  port: number;
  spx: number;
  btc: number;
  dd: number;
}

function PerformanceSvgChart({
  data,
  mode,
}: {
  data: ChartSeriesPoint[];
  mode: "live" | "backtest";
}) {
  if (!data || data.length === 0) {
    return (
      <div className="h-52 flex items-center justify-center text-xs text-slate-500">
        暂无净值序列数据
      </div>
    );
  }

  const width = 760;
  const height = 215;
  const padL = 46;
  const padR = 16;
  const padT = 16;
  const padB = 26;
  const innerW = width - padL - padR;
  const innerH = height - padT - padB;

  const allVals: number[] = [0];
  data.forEach((d) => {
    allVals.push(d.port, d.spx);
    if (mode === "backtest") {
      // Keep BTC inside sensible visual range if it crashed heavily
      allVals.push(Math.max(Math.min(d.btc, 25), -25));
    }
  });
  let minV = Math.min(...allVals);
  let maxV = Math.max(...allVals);
  const span = Math.max(maxV - minV, 1.0);
  minV -= span * 0.12;
  maxV += span * 0.12;
  const range = maxV - minV || 1;

  const xOf = (idx: number) =>
    data.length <= 1 ? padL + innerW / 2 : padL + (idx / (data.length - 1)) * innerW;
  const yOf = (val: number) => padT + innerH - ((val - minV) / range) * innerH;

  const buildPath = (vals: number[]) =>
    vals
      .map((v, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(v).toFixed(1)}`)
      .join(" ");

  const portVals = data.map((d) => d.port);
  const spxVals = data.map((d) => d.spx);
  const btcVals = data.map((d) => Math.max(Math.min(d.btc, maxV), minV));

  const zeroY = yOf(0);
  const areaPath =
    data.length >= 2
      ? `${buildPath(portVals)} L${xOf(data.length - 1).toFixed(1)},${zeroY.toFixed(1)} L${xOf(0).toFixed(1)},${zeroY.toFixed(1)} Z`
      : "";

  const ticks = 4;
  const yTicks = Array.from({ length: ticks + 1 }, (_, i) => minV + (range * i) / ticks);
  const latest = data[data.length - 1];

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-[220px] select-none"
        preserveAspectRatio="none"
      >
        <defs>
          <linearGradient id="shadowPortGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#10b981" stopOpacity="0.28" />
            <stop offset="100%" stopColor="#10b981" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {/* Horizontal grid lines */}
        {yTicks.map((tv, idx) => {
          const y = yOf(tv);
          return (
            <g key={idx}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="rgba(51,65,85,0.45)"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 6}
                y={y + 3}
                textAnchor="end"
                className="fill-slate-500 font-mono text-[10px]"
              >
                {tv >= 0 ? "+" : ""}
                {tv.toFixed(1)}%
              </text>
            </g>
          );
        })}

        {/* Zero baseline */}
        <line
          x1={padL}
          y1={zeroY}
          x2={width - padR}
          y2={zeroY}
          stroke="rgba(148,163,184,0.45)"
          strokeWidth="1"
        />

        {/* Area under portfolio */}
        {areaPath && <path d={areaPath} fill="url(#shadowPortGrad)" />}

        {/* BTC benchmark (dotted slate) */}
        {data.length >= 2 && (
          <path
            d={buildPath(btcVals)}
            fill="none"
            stroke="#64748b"
            strokeWidth="1.3"
            strokeDasharray="2 3"
          />
        )}

        {/* SPX benchmark (dashed amber) */}
        {data.length >= 2 && (
          <path
            d={buildPath(spxVals)}
            fill="none"
            stroke="#f59e0b"
            strokeWidth="1.6"
            strokeDasharray="5 3"
          />
        )}

        {/* Macro Hedge Shadow Portfolio line */}
        {data.length >= 2 ? (
          <path
            d={buildPath(portVals)}
            fill="none"
            stroke="#10b981"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        ) : (
          <circle cx={xOf(0)} cy={yOf(latest.port)} r="4.5" fill="#10b981" />
        )}

        {/* Endpoint dot */}
        <circle
          cx={xOf(data.length - 1)}
          cy={yOf(latest.port)}
          r="3.8"
          fill="#10b981"
          stroke="#05080f"
          strokeWidth="1.5"
        />

        {/* X axis labels */}
        {data.map((d, i) => {
          const step = Math.max(1, Math.floor(data.length / 6));
          if (i !== 0 && i !== data.length - 1 && i % step !== 0) return null;
          return (
            <text
              key={i}
              x={xOf(i)}
              y={height - 6}
              textAnchor="middle"
              className="fill-slate-500 font-mono text-[10px]"
            >
              {d.label}
            </text>
          );
        })}
      </svg>
    </div>
  );
}

const ATTR_FALLBACK_LABELS: Record<string, string> = {
  cn_us_rv: "中美权益RV",
  gold_oil_hedge: "油金地缘",
  fx_copper_tariff: "关税汇铜",
};

export default function ShadowPortfolio({
  book = "macro",
  shadow,
  onUpdateShadow,
  compact = false,
  onExpandAll,
}: Props) {
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState<boolean>(false);
  const [chartTab, setChartTab] = useState<"backtest" | "live">("backtest");
  const [bottomTab, setBottomTab] = useState<"audit" | "blotter" | "closed">("audit");

  const runAction = async (
    action: "rebalance" | "mtm" | "reset" | "close" | "config" | "sync_live",
    payload: Record<string, unknown> = {}
  ) => {
    if (busyAction) return;
    setBusyAction(action);
    setError(null);
    setNotice(null);
    try {
      const res = await fetch("/api/shadow", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action, book, ...payload }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "影子盘操作失败");
      }
      if (data.shadow) {
        onUpdateShadow(data.shadow as ShadowPortfolioState, data.snapshot as TerminalSnapshot | undefined);
      }
      if (data.message) {
        setNotice(String(data.message));
        setTimeout(() => setNotice(null), 5000);
      }
      setConfirmReset(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "操作异常");
    } finally {
      setBusyAction(null);
    }
  };

  const chartData = useMemo<ChartSeriesPoint[]>(() => {
    if (!shadow) return [];
    if (chartTab === "backtest" && shadow.backtest_14d?.available) {
      return shadow.backtest_14d.points.map((p) => ({
        label: p.day,
        port: p.return_pct,
        spx: p.spx_return_pct,
        btc: p.btc_return_pct,
        dd: p.drawdown_pct,
      }));
    }
    return (shadow.nav_curve || []).map((p) => ({
      label: formatBeijingTime(p.ts).slice(6),
      port: p.return_pct,
      spx: p.spx_return_pct,
      btc: p.btc_return_pct,
      dd: p.drawdown_pct,
    }));
  }, [shadow, chartTab]);

  if (!shadow) {
    return (
      <div className="terminal-card rounded-xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
            <Briefcase className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-100">宏观对冲量化影子盘尚未初始化</h2>
            <p className="text-xs text-slate-400">
              点击初始化按钮，将按当前最新错价雷达自动建仓双腿市场中性对冲组合并开始实时盯市。
            </p>
          </div>
        </div>
        <button
          onClick={() => runAction("rebalance")}
          disabled={Boolean(busyAction)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 px-3.5 py-2 text-xs font-semibold text-slate-950 transition disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${busyAction ? "animate-spin" : ""}`} />
          立即初始化 $1M 影子盘
        </button>
      </div>
    );
  }

  const s = shadow.summary;
  const rejectedCount = shadow.signal_audit.filter((a) => a.decision === "REJECTED").length;
  const bt = shadow.backtest_14d;
  const isRf = book === "ratesfx";
  const bookTitle = isRf ? "利率汇率套利影子盘 · Rates & FX Shadow Book" : "宏观对冲量化影子盘 · Live Shadow Book";
  const bookSubtitle = isRf
    ? "4大策略篮子（离在岸人民币基差 / 联邦基金期货-国库券基差 / 中美曲线相对价值 / 日元-美债联动背离），随全站行情实时更新净值"
    : "5大对冲策略篮子（BTC期权Delta对冲 / 跨市商品 / A股基差 / 中美宏观RV / 利率跨所），随全站行情实时更新净值";

  // Compact Banner for Overview Cockpit
  if (compact) {
    return (
      <section className="terminal-card rounded-xl p-4 sm:p-5 border-emerald-500/25">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
              <Briefcase className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm sm:text-base font-semibold text-slate-50">{bookTitle}</h2>
                <span className="rounded bg-emerald-500/15 border border-emerald-500/30 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
                  双腿对冲 · 自动盯市
                </span>
                {rejectedCount > 0 && (
                  <span className="rounded bg-rose-500/15 border border-rose-500/30 px-1.5 py-0.5 text-[10px] font-medium text-rose-300">
                    风控已拦截 {rejectedCount} 笔伪套利
                  </span>
                )}
              </div>
              <p className="mt-0.5 text-xs text-slate-400">{bookSubtitle}</p>
            </div>
          </div>

          {onExpandAll && (
            <button
              onClick={onExpandAll}
              className="self-start lg:self-center inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/20 transition"
            >
              进入影子盘明细 & 回测看板
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="mt-3.5 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
          <div className="rounded-lg bg-slate-950/80 border border-slate-800 px-3 py-2">
            <div className="text-[10px] text-slate-400">影子盘净值 (NAV)</div>
            <div className="mt-0.5 font-mono text-sm font-bold text-slate-100">
              ${s.nav_usd.toLocaleString("en-US", { maximumFractionDigits: 0 })}
            </div>
          </div>
          <div className="rounded-lg bg-slate-950/80 border border-slate-800 px-3 py-2">
            <div className="text-[10px] text-slate-400">实盘跟踪净盈亏</div>
            <div
              className={`mt-0.5 font-mono text-sm font-bold ${
                s.total_pnl_usd >= 0 ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              {fmtUsd(s.total_pnl_usd, true)} ({s.total_return_pct >= 0 ? "+" : ""}
              {s.total_return_pct.toFixed(2)}%)
            </div>
          </div>
          <div className="rounded-lg bg-slate-950/80 border border-slate-800 px-3 py-2">
            <div className="text-[10px] text-slate-400">在手双腿对冲策略</div>
            <div className="mt-0.5 font-mono text-sm font-bold text-sky-300">
              {s.active_positions_count} 组
              <span className="ml-1 text-[10px] font-normal text-slate-500">
                / 杠杆 {s.gross_leverage.toFixed(2)}x
              </span>
            </div>
          </div>
          <div className="rounded-lg bg-slate-950/80 border border-slate-800 px-3 py-2">
            <div className="text-[10px] text-slate-400">组合净 Beta 敞口</div>
            <div className="mt-0.5 font-mono text-sm font-bold text-amber-300">
              {s.net_beta_pct >= 0 ? "+" : ""}
              {s.net_beta_pct.toFixed(2)}%
            </div>
          </div>
          <div className="rounded-lg bg-slate-950/80 border border-slate-800 px-3 py-2">
            <div className="text-[10px] text-slate-400">14日对冲回测收益</div>
            <div
              className={`mt-0.5 font-mono text-sm font-bold ${
                (bt.metrics.total_return_pct ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              {bt.available
                ? `${(bt.metrics.total_return_pct ?? 0) >= 0 ? "+" : ""}${(
                    bt.metrics.total_return_pct ?? 0
                  ).toFixed(2)}%`
                : "-"}
            </div>
          </div>
          <div className="rounded-lg bg-slate-950/80 border border-slate-800 px-3 py-2">
            <div className="text-[10px] text-slate-400">14日回测夏普 / 回撤</div>
            <div className="mt-0.5 font-mono text-sm font-bold text-slate-100">
              {bt.available
                ? `${(bt.metrics.sharpe_ratio ?? 0).toFixed(2)} / ${(
                    bt.metrics.max_drawdown_pct ?? 0
                  ).toFixed(1)}%`
                : "-"}
            </div>
          </div>
        </div>
      </section>
    );
  }

  // Full Shadow Portfolio Tab
  return (
    <section className="space-y-4">
      {/* Header & Control Toolbar */}
      <div className="terminal-card rounded-xl p-4 sm:p-5">
        <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
              <Briefcase className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base sm:text-lg font-bold tracking-tight text-slate-50">
                  {isRf ? "利率汇率套利引擎 · 实时影子盘 (Rates & FX)" : "宏观对冲量化引擎 · 实时影子盘 (Shadow Portfolio)"}
                </h2>
                <span
                  className={`rounded px-2 py-0.5 text-[11px] font-semibold border ${
                    s.risk_mode === "DEFENSIVE"
                      ? "bg-rose-500/15 border-rose-500/40 text-rose-300"
                      : "bg-emerald-500/15 border-emerald-500/35 text-emerald-300"
                  }`}
                >
                  {s.risk_mode === "DEFENSIVE" ? "回撤降仓模式 (0.5x)" : "风控正常 · 自动盯市"}
                </span>
                <span className="font-mono text-[11px] text-slate-500">
                  最近盯市：{shadow.last_snapshot_ts ? formatBeijingTime(shadow.last_snapshot_ts) : "-"}
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-400">
                采用「伪套利风控拦截 + 双腿市场中性对冲 + 1/4凯利与反波动率配权 + 收敛60%止盈/-2.8%止损」框架，纯模拟研究不涉及实盘交易
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Risk Scale Switcher */}
            <div className="inline-flex items-center rounded-lg bg-slate-950 border border-slate-800 p-0.5 text-[11px]">
              <span className="px-2 text-slate-500 inline-flex items-center gap-1">
                <SlidersHorizontal className="h-3 w-3" />
                仓位
              </span>
              {[
                { val: 0.5, lbl: "保守 0.5x" },
                { val: 1.0, lbl: "标准 1.0x" },
                { val: 1.5, lbl: "进取 1.5x" },
              ].map((opt) => {
                const active = Math.abs(shadow.config.risk_scale - opt.val) < 0.05;
                return (
                  <button
                    key={opt.val}
                    onClick={() => runAction("config", { risk_scale: opt.val })}
                    disabled={Boolean(busyAction)}
                    className={`rounded-md px-2 py-1 font-medium transition ${
                      active
                        ? "bg-sky-500/25 text-sky-200 border border-sky-500/40"
                        : "text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {opt.lbl}
                  </button>
                );
              })}
            </div>

            <button
              onClick={() => runAction("sync_live")}
              disabled={Boolean(busyAction)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 px-3 py-1.5 text-xs font-semibold text-slate-950 transition disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${busyAction === "sync_live" ? "animate-spin" : ""}`} />
              {busyAction === "sync_live" ? "同步中..." : "同步行情并盯市调仓"}
            </button>

            <button
              onClick={() => runAction("rebalance")}
              disabled={Boolean(busyAction)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 border border-slate-700 hover:border-sky-500/50 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition disabled:opacity-60"
            >
              <Activity className="h-3.5 w-3.5 text-sky-400" />
              重扫信号
            </button>

            {!confirmReset ? (
              <button
                onClick={() => setConfirmReset(true)}
                disabled={Boolean(busyAction)}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 border border-slate-800 hover:border-rose-500/50 px-2.5 py-1.5 text-xs text-slate-400 hover:text-rose-300 transition"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                重置
              </button>
            ) : (
              <div className="inline-flex items-center gap-1.5 rounded-lg bg-rose-950/60 border border-rose-500/40 px-2.5 py-1 text-xs">
                <span className="text-rose-200">确认重置 $1M？</span>
                <button
                  onClick={() => runAction("reset", { initial_capital: 1_000_000 })}
                  className="rounded bg-rose-500 px-2 py-0.5 font-semibold text-white hover:bg-rose-400"
                >
                  确定
                </button>
                <button
                  onClick={() => setConfirmReset(false)}
                  className="text-slate-400 hover:text-slate-200"
                >
                  取消
                </button>
              </div>
            )}
          </div>
        </div>

        {notice && (
          <div className="mt-3 rounded-lg bg-emerald-950/50 border border-emerald-500/35 px-3 py-1.5 text-xs text-emerald-200">
            {notice}
          </div>
        )}
        {error && (
          <div className="mt-3 rounded-lg bg-rose-950/60 border border-rose-500/40 px-3 py-1.5 text-xs text-rose-200">
            异常：{error}
          </div>
        )}

        {/* Top 6 KPI Strip */}
        <div className="mt-4 grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-2.5">
          <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-3 py-2.5">
            <div className="text-[11px] text-slate-400">影子盘实时净值 (NAV)</div>
            <div className="mt-1 font-mono text-lg font-bold text-slate-50">
              ${s.nav_usd.toLocaleString("en-US", { maximumFractionDigits: 2 })}
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-500">
              初始本金 ${s.initial_capital_usd.toLocaleString("en-US")}
            </div>
          </div>

          <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-3 py-2.5">
            <div className="text-[11px] text-slate-400">累计净盈亏 / 收益率</div>
            <div
              className={`mt-1 font-mono text-lg font-bold ${
                s.total_pnl_usd >= 0 ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              {fmtUsd(s.total_pnl_usd, true)}
              <span className="ml-1 text-xs">
                ({s.total_return_pct >= 0 ? "+" : ""}
                {s.total_return_pct.toFixed(2)}%)
              </span>
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-500">
              已实现 {fmtUsd(s.realized_pnl_usd, true)} · 费用 {fmtUsd(s.total_fees_usd)}
            </div>
          </div>

          <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-3 py-2.5">
            <div className="text-[11px] text-slate-400">双腿总敞口 / 杠杆</div>
            <div className="mt-1 font-mono text-lg font-bold text-sky-300">
              {fmtUsd(s.gross_exposure_usd)}
              <span className="ml-1 text-xs font-normal text-sky-400/80">
                ({s.gross_leverage.toFixed(2)}x)
              </span>
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-500">
              保证金占用 {fmtUsd(s.allocated_capital_usd)} · 现金 {fmtUsd(s.cash_usd)}
            </div>
          </div>

          <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-3 py-2.5">
            <div className="text-[11px] text-slate-400">市场中性净 Beta 敞口</div>
            <div className="mt-1 font-mono text-lg font-bold text-amber-300">
              {s.net_beta_pct >= 0 ? "+" : ""}
              {s.net_beta_pct.toFixed(2)}%
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-500">
              方向性敞口 {fmtUsd(s.net_beta_exposure_usd, true)} (目标近零)
            </div>
          </div>

          <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-3 py-2.5">
            <div className="text-[11px] text-slate-400">最大回撤 / 平仓统计</div>
            <div className="mt-1 font-mono text-lg font-bold text-slate-100">
              {s.max_drawdown_pct.toFixed(2)}%
              <span className="ml-1.5 text-xs font-normal text-slate-400">
                {s.win_rate_pct !== null ? `胜率 ${s.win_rate_pct}%` : "持仓观察中"}
              </span>
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-slate-500">
              活跃 {s.active_positions_count} 组 · 已结 {s.closed_trades_count} 笔
            </div>
          </div>

          <div className="rounded-lg bg-emerald-950/25 border border-emerald-500/30 px-3 py-2.5">
            <div className="text-[11px] text-emerald-300">14日对冲回测夏普 / Beta</div>
            <div className="mt-1 font-mono text-lg font-bold text-emerald-300">
              {bt.available ? (bt.metrics.sharpe_ratio ?? 0).toFixed(2) : "-"}
              <span className="ml-1.5 text-xs font-normal text-emerald-400/80">
                β={bt.available ? (bt.metrics.realized_beta_to_spx ?? 0).toFixed(2) : "-"}
              </span>
            </div>
            <div className="mt-0.5 font-mono text-[10px] text-emerald-200/70">
              年化波动 {bt.available ? `${(bt.metrics.ann_vol_pct ?? 0).toFixed(1)}%` : "-"} vs SPX{" "}
              {bt.available ? `${(bt.metrics.spx_ann_vol_pct ?? 0).toFixed(1)}%` : "-"}
            </div>
          </div>
        </div>
      </div>

      {/* Row 2: Performance Chart + 5-Sleeve Risk Budget Attribution */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* Dual-Track Chart */}
        <div className="xl:col-span-8 terminal-card rounded-xl p-4 sm:p-5 flex flex-col justify-between">
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-emerald-400" />
                <h3 className="text-sm font-semibold text-slate-100">
                  {chartTab === "backtest"
                    ? isRf
                      ? "14日利率汇率策略因果回测曲线 (目标波动率 4%)"
                      : "14日跨资产宏观对冲样本外回测曲线 (Walk-Forward)"
                    : "实时影子盘净值曲线 (Forward Live MTM)"}
                </h3>
              </div>

              <div className="flex items-center gap-1 rounded-lg bg-slate-950 border border-slate-800 p-0.5 text-[11px]">
                <button
                  onClick={() => setChartTab("backtest")}
                  className={`rounded-md px-2.5 py-1 font-medium transition ${
                    chartTab === "backtest"
                      ? "bg-emerald-500/20 text-emerald-200 border border-emerald-500/40"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  14日跨资产回测
                </button>
                <button
                  onClick={() => setChartTab("live")}
                  className={`rounded-md px-2.5 py-1 font-medium transition ${
                    chartTab === "live"
                      ? "bg-sky-500/20 text-sky-200 border border-sky-500/40"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  实时影子盘 ({shadow.nav_curve.length}点)
                </button>
              </div>
            </div>

            <PerformanceSvgChart data={chartData} mode={chartTab} />
          </div>

          <div className="mt-3 pt-3 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <div className="flex flex-wrap items-center gap-4">
              <span className="inline-flex items-center gap-1.5 text-emerald-300 font-mono">
                <span className="h-2 w-4 rounded bg-emerald-400" />
                宏观对冲策略{" "}
                {chartData.length > 0
                  ? `${chartData[chartData.length - 1].port >= 0 ? "+" : ""}${chartData[
                      chartData.length - 1
                    ].port.toFixed(2)}%`
                  : ""}
              </span>
              <span className="inline-flex items-center gap-1.5 text-amber-300 font-mono">
                <span className="h-0.5 w-4 border-t-2 border-dashed border-amber-400" />
                标普500基准{" "}
                {chartData.length > 0
                  ? `${chartData[chartData.length - 1].spx >= 0 ? "+" : ""}${chartData[
                      chartData.length - 1
                    ].spx.toFixed(2)}%`
                  : ""}
              </span>
              <span className="inline-flex items-center gap-1.5 text-slate-400 font-mono">
                <span className="h-0.5 w-4 border-t-2 border-dotted border-slate-500" />
                BTC 基准{" "}
                {chartData.length > 0
                  ? `${chartData[chartData.length - 1].btc >= 0 ? "+" : ""}${chartData[
                      chartData.length - 1
                    ].btc.toFixed(2)}%`
                  : ""}
              </span>
            </div>

            {chartTab === "backtest" && bt.available && bt.sleeve_attribution_pct ? (
              <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] text-slate-400">
                {Object.entries(bt.sleeve_attribution_pct).map(([k, v], idx) => (
                  <React.Fragment key={k}>
                    {idx > 0 && <span>·</span>}
                    <span>
                      {bt.attribution_labels?.[k] ?? ATTR_FALLBACK_LABELS[k] ?? k}{" "}
                      <b className={v >= 0 ? "text-emerald-400" : "text-rose-400"}>
                        {v >= 0 ? "+" : ""}
                        {v.toFixed(2)}%
                      </b>
                    </span>
                  </React.Fragment>
                ))}
              </div>
            ) : (
              <span className="text-[10px] text-slate-500">
                后台每 10 分钟自动追加实时盯市点，点击右上角「同步行情并盯市调仓」可立即记录新截面
              </span>
            )}
          </div>
        </div>

        {/* 5-Sleeve Risk Budget & Attribution */}
        <div className="xl:col-span-4 terminal-card rounded-xl p-4 sm:p-5">
          <div className="flex items-center justify-between border-b border-slate-800 pb-2.5 mb-3">
            <div className="flex items-center gap-2">
              <Layers className="h-4 w-4 text-sky-400" />
              <h3 className="text-sm font-semibold text-slate-100">
                {isRf ? "四大利率汇率策略篮子 · 预算与归因" : "五大对冲策略篮子 · 预算与归因"}
              </h3>
            </div>
            <span className="font-mono text-[10px] text-slate-500">直比≤65% · RV≤35%</span>
          </div>

          <div className="space-y-3">
            {shadow.sleeves.map((sl) => {
              const utilPct = Math.min(100, (sl.allocated_pct / Math.max(sl.budget_cap_pct, 1)) * 100);
              return (
                <div
                  key={sl.key}
                  className="rounded-lg bg-slate-950/75 border border-slate-800/80 px-3 py-2"
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-medium text-slate-200 truncate">{sl.name_cn}</span>
                    <span
                      className={`font-mono font-semibold shrink-0 ${
                        sl.total_pnl_usd >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {fmtUsd(sl.total_pnl_usd, true)}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full rounded-full bg-slate-900 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        sl.tier === "DIRECT_ARB" ? "bg-sky-500" : "bg-amber-500"
                      }`}
                      style={{ width: `${Math.max(utilPct, sl.allocated_pct > 0 ? 4 : 0)}%` }}
                    />
                  </div>
                  <div className="mt-1 flex items-center justify-between font-mono text-[10px] text-slate-500">
                    <span>
                      已配 {sl.allocated_pct.toFixed(1)}% / 上限 {sl.budget_cap_pct.toFixed(0)}% ({sl.active_count}组)
                    </span>
                    <span>总敞口 {fmtUsd(sl.gross_usd)}</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Row 3: Active 2-Leg Hedged Positions Table */}
      <div className="terminal-card rounded-xl p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3.5">
          <div className="flex items-center gap-2">
            <BarChart2 className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm sm:text-base font-semibold text-slate-100">
              当前在手双腿对冲组合 ({shadow.positions.length} 组)
            </h3>
          </div>
          <span className="text-[11px] text-slate-400">
            自动平仓规则：价差收敛 ≥ {(shadow.config.take_profit_conv_ratio * 100).toFixed(0)}% 止盈 · 单笔亏损 ≤{" "}
            {(shadow.config.stop_loss_trade_pct * 100).toFixed(1)}% 止损
          </span>
        </div>

        {shadow.positions.length === 0 ? (
          <div className="rounded-lg bg-slate-950/60 border border-slate-800 p-8 text-center text-xs text-slate-400">
            当前暂无持仓，点击右上角「重扫信号」将按最新套利雷达自动建仓。
          </div>
        ) : (
          <div className="space-y-3">
            {shadow.positions.map((pos) => (
              <PositionCard
                key={pos.position_id}
                pos={pos}
                busy={Boolean(busyAction)}
                onManualClose={() => runAction("close", { position_id: pos.position_id })}
              />
            ))}
          </div>
        )}
      </div>

      {/* Row 4: Quant Risk Gate Audit / Trade Blotter / Closed Attribution */}
      <div className="terminal-card rounded-xl p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3 mb-3.5">
          <div className="flex items-center gap-1.5">
            <button
              onClick={() => setBottomTab("audit")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                bottomTab === "audit"
                  ? "bg-amber-500/20 text-amber-200 border border-amber-500/40"
                  : "text-slate-400 hover:text-slate-200 bg-slate-900/60 border border-slate-800"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              量化风控与伪套利审计 ({shadow.signal_audit.length})
              {rejectedCount > 0 && (
                <span className="rounded-full bg-rose-500 px-1.5 text-[10px] font-bold text-white">
                  拦截{rejectedCount}
                </span>
              )}
            </button>
            <button
              onClick={() => setBottomTab("blotter")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                bottomTab === "blotter"
                  ? "bg-sky-500/20 text-sky-200 border border-sky-500/40"
                  : "text-slate-400 hover:text-slate-200 bg-slate-900/60 border border-slate-800"
              }`}
            >
              <History className="h-3.5 w-3.5" />
              调仓成交流水 ({shadow.executions.length})
            </button>
            <button
              onClick={() => setBottomTab("closed")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                bottomTab === "closed"
                  ? "bg-emerald-500/20 text-emerald-200 border border-emerald-500/40"
                  : "text-slate-400 hover:text-slate-200 bg-slate-900/60 border border-slate-800"
              }`}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              已平仓归因 ({shadow.closed_trades.length})
            </button>
          </div>
          <span className="text-[11px] text-slate-500">
            所有信号均经过日历效应校验、语义极性检查、流动性摩擦扣减与相关性上限控制
          </span>
        </div>

        {/* Audit View */}
        {bottomTab === "audit" && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                  <th className="py-2 pr-3 font-medium">风控裁决</th>
                  <th className="py-2 pr-3 font-medium">信号标的 / 策略篮子</th>
                  <th className="py-2 pr-3 font-medium text-right">实时价差</th>
                  <th className="py-2 pr-3 font-medium text-right">目标权重</th>
                  <th className="py-2 font-medium">量化审核与风控逻辑</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {shadow.signal_audit.map((a) => {
                  const badgeStyle =
                    a.decision === "REJECTED"
                      ? "bg-rose-500/15 text-rose-300 border-rose-500/40"
                      : a.decision === "OPENED" || a.decision === "HOLDING"
                      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
                      : a.decision === "CAPPED"
                      ? "bg-amber-500/15 text-amber-300 border-amber-500/40"
                      : "bg-slate-800 text-slate-300 border-slate-700";
                  const badgeLabel =
                    a.decision === "REJECTED"
                      ? "风控拦截"
                      : a.decision === "OPENED"
                      ? "新开建仓"
                      : a.decision === "HOLDING"
                      ? "持仓盯市"
                      : a.decision === "CAPPED"
                      ? "相关性限额"
                      : "观察等待";

                  return (
                    <tr key={a.signal_id} className="hover:bg-slate-900/40">
                      <td className="py-2.5 pr-3 align-top whitespace-nowrap">
                        <span
                          className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[10px] font-semibold ${badgeStyle}`}
                        >
                          {a.decision === "REJECTED" && <ShieldAlert className="h-3 w-3" />}
                          {badgeLabel}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 align-top max-w-[280px]">
                        <div className="font-medium text-slate-200 leading-snug">{a.title}</div>
                        <div className="mt-0.5 text-[10px] text-slate-500">{a.sleeve_cn}</div>
                      </td>
                      <td className="py-2.5 pr-3 align-top text-right font-mono whitespace-nowrap">
                        <span
                          className={
                            a.spread_pp >= 0 ? "text-amber-300" : "text-sky-300"
                          }
                        >
                          {a.spread_pp >= 0 ? "+" : ""}
                          {a.spread_pp.toFixed(2)}
                          {a.display_unit}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 align-top text-right font-mono whitespace-nowrap text-slate-300">
                        {a.kelly_weight_pct > 0 ? `${a.kelly_weight_pct.toFixed(1)}%` : "-"}
                      </td>
                      <td className="py-2.5 align-top text-[11px] text-slate-400 leading-relaxed">
                        {a.reason}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Trade Blotter */}
        {bottomTab === "blotter" && (
          <div className="overflow-x-auto">
            {shadow.executions.length === 0 ? (
              <div className="py-6 text-center text-xs text-slate-500">暂无成交记录</div>
            ) : (
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                    <th className="py-2 pr-3 font-medium">时间 (北京)</th>
                    <th className="py-2 pr-3 font-medium">动作</th>
                    <th className="py-2 pr-3 font-medium">策略与标的</th>
                    <th className="py-2 pr-3 font-medium text-right">双腿名义</th>
                    <th className="py-2 pr-3 font-medium text-right">费用/滑点</th>
                    <th className="py-2 font-medium">执行说明</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {shadow.executions.slice(0, 40).map((ex, i) => (
                    <tr key={`${ex.ts}-${ex.signal_id}-${i}`} className="hover:bg-slate-900/40">
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-400 whitespace-nowrap">
                        {formatBeijingTime(ex.ts)}
                      </td>
                      <td className="py-2 pr-3 whitespace-nowrap">
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                            ex.action === "OPEN"
                              ? "bg-sky-500/20 text-sky-300"
                              : ex.action === "TAKE_PROFIT"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : ex.action === "STOP_LOSS"
                              ? "bg-rose-500/20 text-rose-300"
                              : "bg-slate-800 text-slate-300"
                          }`}
                        >
                          {ex.action}
                        </span>
                      </td>
                      <td className="py-2 pr-3">
                        <div className="text-slate-200 font-medium">{ex.title}</div>
                        <div className="text-[10px] text-slate-500">{ex.sleeve_cn}</div>
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-slate-200 whitespace-nowrap">
                        {fmtUsd(ex.notional_usd)}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-amber-300 whitespace-nowrap">
                        -{fmtUsd(ex.fee_usd)}
                      </td>
                      <td className="py-2 text-[11px] text-slate-400">{ex.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {/* Closed Trades */}
        {bottomTab === "closed" && (
          <div className="overflow-x-auto">
            {shadow.closed_trades.length === 0 ? (
              <div className="py-6 text-center text-xs text-slate-500">
                尚无已平仓交易；当持仓价差收敛达到 60%、触发止损或手动平仓后将在此汇总归因。
              </div>
            ) : (
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-[11px] text-slate-400">
                    <th className="py-2 pr-3 font-medium">平仓时间</th>
                    <th className="py-2 pr-3 font-medium">策略标的</th>
                    <th className="py-2 pr-3 font-medium text-right">价差变动</th>
                    <th className="py-2 pr-3 font-medium text-right">双腿贡献 (L1 / L2)</th>
                    <th className="py-2 pr-3 font-medium text-right">已实现净盈亏</th>
                    <th className="py-2 font-medium">平仓原因</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {shadow.closed_trades.map((ct) => (
                    <tr key={`${ct.position_id}-${ct.closed_at}`} className="hover:bg-slate-900/40">
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-400 whitespace-nowrap">
                        {formatBeijingTime(ct.closed_at)}
                      </td>
                      <td className="py-2 pr-3">
                        <div className="text-slate-200 font-medium">{ct.title}</div>
                        <div className="text-[10px] text-slate-500">{ct.sleeve_cn}</div>
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-slate-300 whitespace-nowrap">
                        {ct.entry_spread >= 0 ? "+" : ""}
                        {ct.entry_spread.toFixed(2)} → {ct.exit_spread >= 0 ? "+" : ""}
                        {ct.exit_spread.toFixed(2)}
                      </td>
                      <td className="py-2 pr-3 text-right font-mono text-[11px] text-slate-400 whitespace-nowrap">
                        {fmtUsd(ct.leg1_pnl_usd, true)} / {fmtUsd(ct.leg2_pnl_usd, true)}
                      </td>
                      <td
                        className={`py-2 pr-3 text-right font-mono font-bold whitespace-nowrap ${
                          ct.realized_pnl_usd >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {fmtUsd(ct.realized_pnl_usd, true)} ({ct.return_pct >= 0 ? "+" : ""}
                        {ct.return_pct.toFixed(2)}%)
                      </td>
                      <td className="py-2 text-[11px] text-slate-400">{ct.exit_reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

function PositionCard({
  pos,
  busy,
  onManualClose,
}: {
  pos: ShadowPosition;
  busy: boolean;
  onManualClose: () => void;
}) {
  const convBar = Math.min(Math.max(pos.convergence_pct, 0), 100);
  const pnlPos = pos.unrealized_pnl_usd >= 0;

  return (
    <div className="rounded-xl bg-slate-950/75 border border-slate-800/90 p-3.5 sm:p-4 hover:border-slate-700 transition">
      {/* Top row: Title + Tags + Net PnL + Manual Close */}
      <div className="flex flex-col gap-2.5 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`rounded px-1.5 py-0.5 text-[10px] font-semibold border ${
                pos.model_tier === "DIRECT_ARB"
                  ? "bg-sky-500/15 border-sky-500/35 text-sky-300"
                  : "bg-amber-500/15 border-amber-500/35 text-amber-300"
              }`}
            >
              {pos.model_tier === "DIRECT_ARB" ? "直比套利" : "宏观RV"}
            </span>
            <span className="rounded bg-slate-900 border border-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
              {pos.sleeve_cn}
            </span>
            <span className="font-mono text-[10px] text-slate-500">
              建仓 {formatBeijingTime(pos.opened_at)} · 配权 {pos.weight_pct.toFixed(1)}% (
              {fmtUsd(pos.allocated_capital_usd)})
            </span>
          </div>
          <h4 className="mt-1.5 text-sm font-semibold text-slate-100">{pos.title}</h4>
          <p className="mt-0.5 text-[11px] text-slate-400">{pos.rationale}</p>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <div className="text-right">
            <div className="text-[10px] text-slate-500">净浮盈 (已扣费 {fmtUsd(pos.entry_fee_usd)})</div>
            <div
              className={`font-mono text-base font-bold ${
                pnlPos ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              {fmtUsd(pos.unrealized_pnl_usd, true)}
              <span className="ml-1 text-xs font-medium">
                ({pos.return_on_alloc_pct >= 0 ? "+" : ""}
                {pos.return_on_alloc_pct.toFixed(2)}%)
              </span>
            </div>
          </div>

          <button
            onClick={onManualClose}
            disabled={busy}
            className="inline-flex items-center gap-1 rounded-lg bg-slate-900 border border-slate-700 hover:border-rose-500/50 hover:text-rose-300 px-2.5 py-1.5 text-[11px] text-slate-300 transition disabled:opacity-50"
            title="立即按当前盯市价格平仓了结该对冲组合"
          >
            <XCircle className="h-3.5 w-3.5" />
            平仓
          </button>
        </div>
      </div>

      {/* Dual Legs Detail Grid */}
      <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-2.5">
        {[
          { tag: "Leg 1 · Alpha 主腿", leg: pos.leg1 },
          { tag: "Leg 2 · 宏观对冲腿", leg: pos.leg2 },
        ].map(({ tag, leg }) => (
          <div
            key={tag}
            className="rounded-lg bg-slate-900/70 border border-slate-800/80 px-3 py-2 text-xs"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                {tag}
              </span>
              <span className="font-mono text-[11px] text-slate-300">
                名义 {fmtUsd(leg.notional_usd)}
              </span>
            </div>
            <div className="mt-1 font-medium text-slate-100 truncate">{leg.label}</div>
            <div className="mt-1.5 flex items-center justify-between font-mono text-[11px]">
              <span className="text-slate-400">
                {fmtPrice(leg.entry_price, leg.is_binary)} →{" "}
                <b className="text-slate-100">{fmtPrice(leg.current_price, leg.is_binary)}</b>
              </span>
              <span className={leg.pnl_usd >= 0 ? "text-emerald-400" : "text-rose-400"}>
                {fmtUsd(leg.pnl_usd, true)} ({leg.return_pct >= 0 ? "+" : ""}
                {leg.return_pct.toFixed(2)}%)
              </span>
            </div>
          </div>
        ))}
      </div>

      {/* Convergence Progress Bar */}
      <div className="mt-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[11px]">
        <div className="flex items-center gap-2 font-mono text-slate-400">
          <span>
            入场价差{" "}
            <b className="text-slate-200">
              {pos.entry_spread >= 0 ? "+" : ""}
              {pos.entry_spread.toFixed(2)}
              {pos.display_unit}
            </b>
          </span>
          <span>→</span>
          <span>
            当前价差{" "}
            <b className="text-sky-300">
              {pos.current_spread >= 0 ? "+" : ""}
              {pos.current_spread.toFixed(2)}
              {pos.display_unit}
            </b>
          </span>
          <span className="text-slate-500">
            (收敛度 {pos.convergence_pct.toFixed(1)}% / 止盈线 60%)
          </span>
        </div>

        <div className="w-full sm:w-44 h-1.5 rounded-full bg-slate-900 overflow-hidden">
          <div
            className="h-full rounded-full bg-gradient-to-r from-sky-500 to-emerald-400 transition-all"
            style={{ width: `${convBar}%` }}
          />
        </div>
      </div>
    </div>
  );
}
