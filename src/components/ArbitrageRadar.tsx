"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRightLeft,
  Calculator,
  CheckCircle2,
  ExternalLink,
  Radar,
  Scale,
  TrendingUp,
} from "lucide-react";
import type { ArbitrageBundle, ArbitrageSignal } from "@/lib/types";

interface Props {
  arbitrage: ArbitrageBundle;
  compact?: boolean;
  showOriginal?: boolean;
  onExpandAll?: () => void;
}

const CATEGORIES: Array<{ key: string; label: string }> = [
  { key: "ALL", label: "全部 4 类" },
  { key: "rates", label: "利率与宏观期货" },
  { key: "crypto_cross", label: "跨预测市场 & 加密期权" },
  { key: "fx_commodities", label: "外汇与大宗商品" },
  { key: "equities", label: "股市与行业 ETF" },
];

export default function ArbitrageRadar({ arbitrage, compact = false, showOriginal = false, onExpandAll }: Props) {
  const [cat, setCat] = useState<string>("ALL");
  const [tier, setTier] = useState<"ALL" | "DIRECT_ARB" | "MACRO_DIVERGENCE">("ALL");

  // Interactive Arbitrage / EV Calculator state
  const [calcPmYes, setCalcPmYes] = useState<number>(40.5);
  const [calcBenchProb, setCalcBenchProb] = useState<number>(49.7);
  const [calcFeePct, setCalcFeePct] = useState<number>(1.5);
  const [calcStake, setCalcStake] = useState<number>(1000);
  const [selectedSignalTitle, setSelectedSignalTitle] = useState<string>("手动测算 / 点击右侧卡片一键载入");

  const filtered = useMemo(() => {
    let list = arbitrage.signals;
    if (cat !== "ALL") list = list.filter((s) => s.category === cat);
    if (tier !== "ALL") list = list.filter((s) => s.model_tier === tier);
    return compact ? list.slice(0, 6) : list;
  }, [arbitrage.signals, cat, tier, compact]);

  const calcResult = useMemo(() => {
    const pPm = Math.min(Math.max(calcPmYes / 100, 0.005), 0.995);
    const pFair = Math.min(Math.max(calcBenchProb / 100, 0.005), 0.995);
    const fee = Math.max(calcFeePct / 100, 0);

    // Direction: if pFair > pPm, buy PM YES; else buy PM NO (price = 1 - pPm, fair = 1 - pFair)
    const buyYes = pFair >= pPm;
    const entryPrice = buyYes ? pPm : 1 - pPm;
    const winProb = buyYes ? pFair : 1 - pFair;
    const grossSpreadPp = (pFair - pPm) * 100;
    const shares = calcStake / entryPrice;
    const grossEv = shares * winProb - calcStake;
    const netEv = grossEv - calcStake * fee;
    const roiPct = (netEv / Math.max(calcStake, 1)) * 100;
    // Cross-book lock check if bench represents opposing venue NO cost (1 - pFair)
    const crossCost = (entryPrice + (1 - winProb)) * 100;
    const kelly = Math.max(0, (winProb - entryPrice) / Math.max(1 - entryPrice, 0.01)) * 100;

    return {
      buyYes,
      entryPriceCents: entryPrice * 100,
      grossSpreadPp,
      netEv,
      roiPct,
      crossCost,
      halfKellyPct: kelly / 2,
    };
  }, [calcPmYes, calcBenchProb, calcFeePct, calcStake]);

  const loadIntoCalc = (s: ArbitrageSignal) => {
    setCalcPmYes(s.pm_prob);
    setCalcBenchProb(s.benchmark_prob);
    setSelectedSignalTitle(s.title_zh || s.title);
  };

  return (
    <section className="space-y-4">
      {/* Header & KPI strip */}
      <div className="terminal-card rounded-xl p-4 sm:p-5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-amber-500/15 border border-amber-500/30 text-amber-400">
              <Radar className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base sm:text-lg font-semibold tracking-tight text-slate-50">
                  预测市场 vs 实际市场定价 · 套利与错价雷达
                </h2>
                <span className="rounded bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300 border border-amber-500/30">
                  实时量化引擎
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-400">
                实时对比 Polymarket 赔率与 Kalshi、CME 联邦基金期货、Deribit 期权曲面（BS 到期/首达概率）及外汇/原油/中概 ETF 实际定价
              </p>
            </div>
          </div>

          {compact && onExpandAll && (
            <button
              onClick={onExpandAll}
              className="self-start sm:self-center inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-sky-500/20 transition"
            >
              展开全部信号 & 套利计算器
              <ArrowRightLeft className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        {/* Summary KPIs */}
        <div className="mt-4 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          <div className="rounded-lg bg-slate-900/80 border border-slate-800/80 px-3 py-2.5">
            <div className="text-[11px] text-slate-400">监控对照组合</div>
            <div className="mt-1 font-mono text-xl font-bold text-slate-100">
              {arbitrage.summary.total_pairs}
              <span className="ml-1 text-xs font-normal text-slate-500">组</span>
            </div>
          </div>
          <div className="rounded-lg bg-rose-950/30 border border-rose-500/30 px-3 py-2.5">
            <div className="text-[11px] text-rose-300">高置信错价机会</div>
            <div className="mt-1 font-mono text-xl font-bold text-rose-400">
              {arbitrage.summary.actionable_count}
              <span className="ml-1 text-xs font-normal text-rose-300/70">个</span>
            </div>
          </div>
          <div className="rounded-lg bg-amber-950/25 border border-amber-500/30 px-3 py-2.5">
            <div className="text-[11px] text-amber-300">背离观察信号</div>
            <div className="mt-1 font-mono text-xl font-bold text-amber-400">
              {arbitrage.summary.watch_count}
              <span className="ml-1 text-xs font-normal text-amber-300/70">个</span>
            </div>
          </div>
          <div className="rounded-lg bg-sky-950/30 border border-sky-500/30 px-3 py-2.5">
            <div className="text-[11px] text-sky-300">当前最大绝对价差</div>
            <div className="mt-1 font-mono text-xl font-bold text-sky-300">
              {arbitrage.summary.max_abs_spread_pp.toFixed(1)}
              <span className="ml-0.5 text-xs font-normal text-sky-400/80">百分点</span>
            </div>
          </div>
        </div>

        {/* Filters */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/80 pt-3">
          <div className="flex flex-wrap gap-1.5">
            {CATEGORIES.map((c) => (
              <button
                key={c.key}
                onClick={() => setCat(c.key)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  cat === c.key
                    ? "bg-sky-500/20 text-sky-200 border border-sky-400/40"
                    : "bg-slate-900/70 text-slate-400 border border-slate-800 hover:text-slate-200"
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1.5 text-xs">
            {(
              [
                ["ALL", "全部口径"],
                ["DIRECT_ARB", "直比概率套利"],
                ["MACRO_DIVERGENCE", "宏观背离雷达"],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setTier(k)}
                className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                  tier === k
                    ? "bg-amber-500/20 text-amber-200 border border-amber-500/40"
                    : "bg-slate-900/60 text-slate-400 border border-slate-800 hover:text-slate-200"
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Main Content: Signals + Calculator (in full mode) */}
      <div className={`grid gap-4 ${compact ? "grid-cols-1 lg:grid-cols-2" : "grid-cols-1 xl:grid-cols-12"}`}>
        <div className={compact ? "contents" : "xl:col-span-8 space-y-3"}>
          {filtered.length === 0 ? (
            <div className="terminal-card rounded-xl p-8 text-center text-sm text-slate-400">
              当前筛选条件下暂无对照信号，请切换分类查看。
            </div>
          ) : (
            filtered.map((sig) => (
              <SignalCard
                key={sig.id}
                sig={sig}
                showOriginal={showOriginal}
                onLoadCalc={!compact ? () => loadIntoCalc(sig) : undefined}
              />
            ))
          )}
        </div>

        {/* Interactive Arbitrage Calculator in Full View */}
        {!compact && (
          <div className="xl:col-span-4 space-y-4">
            <div className="terminal-card rounded-xl p-4 sticky top-4">
              <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
                <Calculator className="h-4 w-4 text-sky-400" />
                <h3 className="text-sm font-semibold text-slate-100">套利期望收益 & 仓位测算器</h3>
              </div>

              <div className="mt-3 rounded-lg bg-slate-900/80 border border-slate-800 px-3 py-2 text-[11px] text-slate-400">
                当前测算标的：<span className="text-sky-300 font-medium">{selectedSignalTitle}</span>
              </div>

              <div className="mt-3 space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-2.5">
                  <label className="block">
                    <span className="text-slate-400">Polymarket YES (%)</span>
                    <input
                      type="number"
                      step="0.1"
                      min="0.5"
                      max="99.5"
                      value={calcPmYes}
                      onChange={(e) => setCalcPmYes(Number(e.target.value))}
                      className="mt-1 w-full rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1.5 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
                    />
                  </label>
                  <label className="block">
                    <span className="text-slate-400">基准真实/期权概率 (%)</span>
                    <input
                      type="number"
                      step="0.1"
                      min="0.5"
                      max="99.5"
                      value={calcBenchProb}
                      onChange={(e) => setCalcBenchProb(Number(e.target.value))}
                      className="mt-1 w-full rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1.5 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
                    />
                  </label>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <label className="block">
                    <span className="text-slate-400">拟投入本金 (USD)</span>
                    <input
                      type="number"
                      step="100"
                      min="10"
                      value={calcStake}
                      onChange={(e) => setCalcStake(Number(e.target.value))}
                      className="mt-1 w-full rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1.5 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
                    />
                  </label>
                  <label className="block">
                    <span className="text-slate-400">滑点+手续费估算 (%)</span>
                    <input
                      type="number"
                      step="0.1"
                      min="0"
                      max="15"
                      value={calcFeePct}
                      onChange={(e) => setCalcFeePct(Number(e.target.value))}
                      className="mt-1 w-full rounded-md bg-slate-950 border border-slate-700 px-2.5 py-1.5 font-mono text-slate-100 focus:border-sky-500 focus:outline-none"
                    />
                  </label>
                </div>

                <div className="rounded-lg bg-slate-950/90 border border-slate-800 p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">建议套利方向</span>
                    <span className={`font-mono font-semibold ${calcResult.buyYes ? "text-emerald-400" : "text-rose-400"}`}>
                      {calcResult.buyYes ? "买入 PM 看涨(YES)" : "买入 PM 看跌(NO)"} @ {calcResult.entryPriceCents.toFixed(1)}¢
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">理论错价空间 (基准 - PM)</span>
                    <span className="font-mono font-semibold text-amber-300">
                      {calcResult.grossSpreadPp >= 0 ? "+" : ""}
                      {calcResult.grossSpreadPp.toFixed(2)} 百分点
                    </span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">扣费后期望净收益</span>
                    <span className={`font-mono font-bold text-sm ${calcResult.netEv > 0 ? "text-emerald-400" : "text-rose-400"}`}>
                      {calcResult.netEv >= 0 ? "+" : ""}${calcResult.netEv.toFixed(1)} ({calcResult.roiPct >= 0 ? "+" : ""}
                      {calcResult.roiPct.toFixed(1)}%)
                    </span>
                  </div>
                  <div className="flex items-center justify-between border-t border-slate-800/80 pt-2">
                    <span className="text-slate-400">保守半凯利建议仓位</span>
                    <span className="font-mono text-sky-300">{calcResult.halfKellyPct.toFixed(1)}% 组合资金</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">跨所锁仓成本参考</span>
                    <span className="font-mono text-slate-200">{calcResult.crossCost.toFixed(1)}¢ / $1.00</span>
                  </div>
                </div>

                <div className="rounded-lg bg-sky-950/20 border border-sky-500/20 p-3 text-[11px] leading-relaxed text-slate-400">
                  <div className="font-medium text-sky-300 mb-1 flex items-center gap-1">
                    <Scale className="h-3.5 w-3.5" /> 口径说明（重要）
                  </div>
                  <p>
                    <strong className="text-slate-200">直比概率套利</strong>：同标的直接概率对比（如 Polymarket 对照 Kalshi、CME 利率期货、Deribit 期权曲面），具备数学定价锚。
                  </p>
                  <p className="mt-1">
                    <strong className="text-slate-200">宏观背离雷达</strong>：监测预测市场/政策情绪与真实资产价格动量的背离度，用于提示先行滞后与预期差观察，不构成无风险套利。
                  </p>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function SignalCard({
  sig,
  showOriginal,
  onLoadCalc,
}: {
  sig: ArbitrageSignal;
  showOriginal: boolean;
  onLoadCalc?: () => void;
}) {
  const badgeStyle =
    sig.signal_level === "ACTIONABLE"
      ? "bg-rose-500/15 text-rose-300 border-rose-500/40"
      : sig.signal_level === "WATCH"
      ? "bg-amber-500/15 text-amber-300 border-amber-500/40"
      : "bg-emerald-500/15 text-emerald-300 border-emerald-500/40";

  const BadgeIcon =
    sig.signal_level === "ACTIONABLE"
      ? AlertTriangle
      : sig.signal_level === "WATCH"
      ? TrendingUp
      : CheckCircle2;

  const isDirect = sig.model_tier === "DIRECT_ARB";
  const displayTitle = sig.title_zh || sig.title;
  const displayPmLabel = sig.pm_label_zh || sig.pm_label;
  const displayBenchLabel = sig.benchmark_label_zh || sig.benchmark_label;

  return (
    <div className="terminal-card rounded-xl p-4 hover:border-sky-500/40 transition">
      <div className="flex items-start justify-between gap-3">
        <div className="space-y-1 min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-semibold border ${badgeStyle}`}
            >
              <BadgeIcon className="h-3 w-3" />
              {sig.signal_level === "ACTIONABLE"
                ? "高错价机会"
                : sig.signal_level === "WATCH"
                ? "背离观察"
                : "定价收敛"}
            </span>
            <span
              className={`rounded px-1.5 py-0.5 text-[10px] font-medium border ${
                isDirect
                  ? "bg-sky-500/15 text-sky-300 border-sky-500/30"
                  : "bg-violet-500/15 text-violet-300 border-violet-500/30"
              }`}
            >
              {isDirect ? "直比概率套利" : "宏观背离雷达"}
            </span>
            <span className="rounded bg-slate-800/90 px-1.5 py-0.5 text-[10px] text-slate-300">
              {sig.category_cn}
            </span>
          </div>
          <h3 className="text-sm font-semibold text-slate-100 leading-snug">{displayTitle}</h3>
          {showOriginal && sig.title_zh && sig.title_zh !== sig.title && (
            <div className="text-[11px] text-slate-500 leading-snug">{sig.title}</div>
          )}
          <div className="text-[11px] text-slate-400">{sig.sub_type}</div>
        </div>

        {/* Spread pill */}
        <div className="text-right shrink-0">
          <div className="text-[10px] text-slate-400">
            {sig.display_unit === "%" ? "实时价差 / 溢价" : "价差 (PM - 基准)"}
          </div>
          <div
            className={`font-mono text-lg font-bold ${
              sig.spread_pp > (sig.display_unit === "%" ? 0.6 : 3)
                ? "text-rose-400"
                : sig.spread_pp < (sig.display_unit === "%" ? -0.6 : -3)
                ? "text-emerald-400"
                : "text-slate-200"
            }`}
          >
            {sig.spread_pp >= 0 ? "+" : ""}
            {sig.spread_pp.toFixed(2)}
            <span className="text-xs ml-0.5">{sig.display_unit || "pp"}</span>
          </div>
          <div className="font-mono text-[10px] text-slate-500">
            参考资产: {sig.real_asset_ref}
          </div>
        </div>
      </div>

      {/* Dual Probability Comparison Bars */}
      <div className="mt-3.5 space-y-2 rounded-lg bg-slate-950/70 border border-slate-800/80 p-3">
        <div>
          <div className="flex justify-between text-[11px] mb-1">
            <span className="text-sky-300 truncate pr-2">{displayPmLabel}</span>
            <span className="font-mono font-semibold text-sky-200 shrink-0">
              {sig.pm_value_text || `${sig.pm_prob.toFixed(1)}%`}
            </span>
          </div>
          <div className="h-2 w-full rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-sky-500 to-cyan-400 transition-all"
              style={{ width: `${Math.min(Math.max(sig.pm_prob, 1), 100)}%` }}
            />
          </div>
        </div>

        <div>
          <div className="flex justify-between text-[11px] mb-1">
            <span className="text-amber-300 truncate pr-2">{displayBenchLabel}</span>
            <span className="font-mono font-semibold text-amber-200 shrink-0">
              {sig.benchmark_value_text || `${sig.benchmark_prob.toFixed(1)}%`}
            </span>
          </div>
          <div className="h-2 w-full rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-amber-500 to-orange-400 transition-all"
              style={{ width: `${Math.min(Math.max(sig.benchmark_prob, 1), 100)}%` }}
            />
          </div>
        </div>
      </div>

      {/* Direction & Formula */}
      <div className="mt-3 space-y-1.5 text-xs">
        <div className="text-slate-200 font-medium">{sig.direction}</div>
        <div className="font-mono text-[11px] text-slate-400 bg-slate-900/60 rounded px-2.5 py-1.5 border border-slate-800/60">
          {sig.formula}
        </div>
      </div>

      {/* Footer Links */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-800/70 text-[11px]">
        <div className="flex items-center gap-3">
          <a
            href={sig.pm_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-sky-400 hover:text-sky-300"
          >
            Polymarket 盘口 <ExternalLink className="h-3 w-3" />
          </a>
          <a
            href={sig.benchmark_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-amber-400 hover:text-amber-300"
          >
            对照市场 <ExternalLink className="h-3 w-3" />
          </a>
        </div>

        {onLoadCalc && (
          <button
            onClick={onLoadCalc}
            className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-0.5 text-slate-200 hover:bg-sky-500/20 hover:text-sky-200 transition"
          >
            <Calculator className="h-3 w-3" />
            导入测算器
          </button>
        )}
      </div>
    </div>
  );
}
