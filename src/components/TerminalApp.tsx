"use client";

import React, { useMemo, useState } from "react";
import {
  Activity,
  BarChart3,
  Globe2,
  Landmark,
  Languages,
  LayoutDashboard,
  MessageSquareQuote,
  Radar,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import type { MarketQuote, TerminalSnapshot } from "@/lib/types";
import { formatBeijingTime, formatQuotePrice } from "./formatters";
import ArbitrageRadar from "./ArbitrageRadar";
import TrumpFeed from "./TrumpFeed";
import PolymarketBoard from "./PolymarketBoard";
import ChinaPolicyRadar from "./ChinaPolicyRadar";
import GlobalFinanceWire from "./GlobalFinanceWire";

type TabId = "overview" | "arbitrage" | "trump" | "polymarket" | "china" | "western";

const TABS: Array<{ id: TabId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "overview", label: "总览驾驶舱", icon: LayoutDashboard },
  { id: "arbitrage", label: "套利与错价雷达", icon: Radar },
  { id: "trump", label: "特朗普动态", icon: MessageSquareQuote },
  { id: "polymarket", label: "预测市场定价", icon: BarChart3 },
  { id: "china", label: "中国重大政策", icon: Landmark },
  { id: "western", label: "欧美主流财经", icon: Globe2 },
];

const TAPE_SYMBOLS = [
  "^TNX",
  "ZQ=F",
  "DX-Y.NYB",
  "CNY=X",
  "GC=F",
  "CL=F",
  "^GSPC",
  "KWEB",
  "FXI",
  "SOXX",
  "^VIX",
  "BTC-USD",
];

function MiniSparkline({ data, up }: { data: number[]; up: boolean }) {
  if (!data || data.length < 2) return null;
  const min = Math.min(...data);
  const max = Math.max(...data);
  const range = max - min || 1;
  const w = 44;
  const h = 16;
  const pts = data
    .map((v, i) => {
      const x = (i / (data.length - 1)) * w;
      const y = h - ((v - min) / range) * (h - 2) - 1;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="overflow-visible">
      <polyline
        fill="none"
        stroke={up ? "#10b981" : "#f43f5e"}
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={pts}
      />
    </svg>
  );
}

export default function TerminalApp({ initialSnapshot }: { initialSnapshot: TerminalSnapshot }) {
  const [snapshot, setSnapshot] = useState<TerminalSnapshot>(initialSnapshot);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [refreshErr, setRefreshErr] = useState<string | null>(null);
  const [refreshNotice, setRefreshNotice] = useState<string | null>(null);
  const [showHealth, setShowHealth] = useState<boolean>(false);
  const [showOriginal, setShowOriginal] = useState<boolean>(false);

  const quotesMap = useMemo(() => {
    const map: Record<string, MarketQuote> = {};
    snapshot.market_quotes.forEach((q) => {
      map[q.symbol] = q;
    });
    return map;
  }, [snapshot.market_quotes]);

  const tapeQuotes = useMemo(() => {
    return TAPE_SYMBOLS.map((s) => quotesMap[s]).filter(Boolean);
  }, [quotesMap]);

  const healthyCount = snapshot.sources_health.filter((s) => s.ok).length;

  const handleRefresh = async () => {
    if (refreshing) return;
    setRefreshing(true);
    setRefreshErr(null);
    setRefreshNotice(null);
    try {
      const res = await fetch("/api/refresh", { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "刷新失败");
      }
      const nextSnap = (data.snapshot ? data.snapshot : data) as TerminalSnapshot;
      setSnapshot(nextSnap);
      if (data.message) {
        setRefreshNotice(String(data.message));
        setTimeout(() => setRefreshNotice(null), 6000);
      }
    } catch (e) {
      setRefreshErr(e instanceof Error ? e.message : "刷新失败");
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="min-h-screen terminal-grid-bg flex flex-col">
      {/* Top Global Market Tape */}
      <div className="border-b border-slate-800/90 bg-[#05080f]/95 backdrop-blur">
        <div className="mx-auto max-w-[1600px] px-3 sm:px-5 py-2 overflow-x-auto">
          <div className="flex items-center gap-3 min-w-max">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-sky-400 pr-2 border-r border-slate-800">
              <Activity className="h-3.5 w-3.5 animate-pulse" />
              实时资产基准
            </span>
            {tapeQuotes.map((q) => {
              const up = q.change_1d_pct >= 0;
              return (
                <div
                  key={q.symbol}
                  className="flex items-center gap-2 rounded-md bg-slate-900/70 border border-slate-800/80 px-2.5 py-1"
                >
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="text-[11px] font-medium text-slate-300">{q.name_cn}</span>
                      <span className="font-mono text-xs font-semibold text-slate-50">
                        {formatQuotePrice(q.price, q.unit)}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 font-mono text-[10px]">
                      <span className={up ? "text-emerald-400" : "text-rose-400"}>
                        日 {up ? "+" : ""}
                        {q.change_1d_pct.toFixed(2)}%
                      </span>
                      <span className="text-slate-500">
                        5日 {q.change_5d_pct >= 0 ? "+" : ""}
                        {q.change_5d_pct.toFixed(1)}%
                      </span>
                    </div>
                  </div>
                  <MiniSparkline data={q.sparkline} up={up} />
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Header & Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-[#070b12]/92 backdrop-blur-md">
        <div className="mx-auto max-w-[1600px] px-3 sm:px-5 pt-3 pb-2 flex flex-col gap-2.5">
          {/* Row 1: Brand + Status & Refresh */}
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-sky-500 to-indigo-600 font-mono text-sm font-black text-white shadow-lg shadow-sky-500/20">
                PM
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h1 className="text-sm sm:text-base font-bold tracking-tight text-white truncate">
                    全球宏观情报与套利终端
                  </h1>
                  <span className="hidden sm:inline shrink-0 rounded bg-emerald-500/15 border border-emerald-500/30 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
                    实时运行
                  </span>
                </div>
                <p className="text-[11px] text-slate-400 truncate">
                  特朗普言论 · Polymarket 定价 · 中国重大政策 · 欧美主流财经 · 跨市场套利观察
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <button
                onClick={() => setShowOriginal((v) => !v)}
                className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition ${
                  showOriginal
                    ? "bg-amber-500/20 border-amber-500/40 text-amber-200"
                    : "bg-slate-900/90 border-slate-800 text-slate-300 hover:border-slate-700"
                }`}
                title="切换是否在中文下方同时显示英文原文"
              >
                <Languages className="h-3.5 w-3.5" />
                <span>{showOriginal ? "中英对照：开" : "纯中文模式"}</span>
              </button>
              <button
                onClick={() => setShowHealth((v) => !v)}
                className="hidden sm:inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-slate-900/90 border border-slate-800 px-2.5 py-1.5 text-[11px] text-slate-300 hover:border-slate-700"
              >
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                <span>
                  数据源 {healthyCount}/{snapshot.sources_health.length}
                </span>
                <span className="font-mono text-slate-500">· {formatBeijingTime(snapshot.generated_at)}</span>
              </button>
              <button
                onClick={handleRefresh}
                disabled={refreshing}
                className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-sky-500 hover:bg-sky-400 px-3 py-1.5 text-xs font-semibold text-slate-950 transition disabled:opacity-60"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
                {refreshing ? "采集中..." : "实时刷新全站"}
              </button>
            </div>
          </div>

          {/* Row 2: Full-width Navigation Tabs (no clipping at 1280px) */}
          <nav className="flex items-center gap-1.5 overflow-x-auto border-t border-slate-800/70 pt-2">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = activeTab === t.id;
              return (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id)}
                  className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? t.id === "arbitrage"
                        ? "bg-amber-500/20 text-amber-200 border border-amber-500/40"
                        : "bg-sky-500/20 text-sky-200 border border-sky-500/40"
                      : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {t.label}
                  {t.id === "arbitrage" && snapshot.arbitrage.summary.actionable_count > 0 && (
                    <span className="ml-0.5 rounded-full bg-rose-500 px-1.5 py-0.2 font-mono text-[10px] font-bold text-white">
                      {snapshot.arbitrage.summary.actionable_count}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Source Health Popover Bar */}
        {showHealth && (
          <div className="border-t border-slate-800/80 bg-slate-950/95">
            <div className="mx-auto max-w-[1600px] px-3 sm:px-5 py-2.5 flex flex-wrap items-center gap-2">
              {snapshot.sources_health.map((s) => (
                <div
                  key={s.source}
                  className="inline-flex items-center gap-2 rounded-md bg-slate-900 border border-slate-800 px-2.5 py-1 text-[11px]"
                >
                  <span className={`h-2 w-2 rounded-full ${s.ok ? "bg-emerald-400" : "bg-rose-500"}`} />
                  <span className="text-slate-200">{s.source}</span>
                  <span className="font-mono text-slate-400">
                    {s.count}条 · {s.latency_ms}ms
                  </span>
                </div>
              ))}
              <span className="ml-auto font-mono text-[11px] text-slate-500">
                总采集耗时 {snapshot.duration_ms}ms
              </span>
            </div>
          </div>
        )}

        {refreshNotice && (
          <div className="bg-sky-950/85 border-t border-sky-500/40 px-4 py-1.5 text-center text-xs text-sky-200">
            {refreshNotice}
          </div>
        )}

        {refreshErr && (
          <div className="bg-rose-950/80 border-t border-rose-500/40 px-4 py-1.5 text-center text-xs text-rose-200">
            刷新异常：{refreshErr}
          </div>
        )}
      </header>

      {/* Main Workspace */}
      <main className="mx-auto w-full max-w-[1600px] flex-1 px-3 sm:px-5 py-5 space-y-5">
        {/* CN-US Institutional Macro & Cross-Market Strip */}
        {snapshot.cn_institutional?.enabled && (
          <div className="terminal-card rounded-xl px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
              <div className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                <span className="text-xs font-semibold text-slate-100">
                  中国债汇商实时基准 & 中美官方宏观锚
                </span>
              </div>
              <span className="text-[11px] text-slate-400">
                实时接入国债期货 · 股指基差 · 在岸/离岸人民币 · 沪金/SC原油 · 中美官方利差与通胀
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
              {snapshot.cn_institutional.macro_anchors.slice(0, 6).map((m) => (
                <div
                  key={m.key}
                  className="rounded-lg bg-slate-950/75 border border-slate-800/80 px-2.5 py-1.5"
                >
                  <div className="text-[10px] text-slate-400 truncate">{m.name_cn}</div>
                  <div className="mt-0.5 font-mono text-xs font-semibold text-slate-100">
                    {m.value.toFixed(m.unit === "%" ? 2 : m.key === "cny_mid" ? 4 : 1)}
                    {m.unit}
                  </div>
                </div>
              ))}
              {snapshot.cn_institutional.derived.cn_us_10y_spread_bps !== undefined && (
                <div className="rounded-lg bg-amber-950/25 border border-amber-500/30 px-2.5 py-1.5">
                  <div className="text-[10px] text-amber-300 truncate">中美10Y国债利差</div>
                  <div className="mt-0.5 font-mono text-xs font-bold text-amber-200">
                    {snapshot.cn_institutional.derived.cn_us_10y_spread_bps > 0 ? "+" : ""}
                    {snapshot.cn_institutional.derived.cn_us_10y_spread_bps.toFixed(0)}bp
                  </div>
                </div>
              )}
              {snapshot.cn_institutional.derived.cnh_cny_pips !== undefined && (
                <div className="rounded-lg bg-sky-950/25 border border-sky-500/30 px-2.5 py-1.5">
                  <div className="text-[10px] text-sky-300 truncate">离岸-在岸点差</div>
                  <div className="mt-0.5 font-mono text-xs font-bold text-sky-200">
                    {snapshot.cn_institutional.derived.cnh_cny_pips >= 0 ? "+" : ""}
                    {snapshot.cn_institutional.derived.cnh_cny_pips.toFixed(0)}点
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {activeTab === "overview" && (
          <>
            {/* Hero: Arbitrage & Mispricing Radar */}
            <ArbitrageRadar
              arbitrage={snapshot.arbitrage}
              compact
              showOriginal={showOriginal}
              onExpandAll={() => setActiveTab("arbitrage")}
            />

            {/* Row 2: Trump Feed + Polymarket Hot Board */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              <div className="lg:col-span-5">
                <TrumpFeed
                  posts={snapshot.trump_posts}
                  quotesMap={quotesMap}
                  compact
                  showOriginal={showOriginal}
                  onExpandAll={() => setActiveTab("trump")}
                />
              </div>
              <div className="lg:col-span-7">
                <PolymarketBoard
                  events={snapshot.polymarket_events}
                  compact
                  showOriginal={showOriginal}
                  onExpandAll={() => setActiveTab("polymarket")}
                />
              </div>
            </div>

            {/* Row 3: China Policy Radar + Western Mainstream Finance Wire */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
              <div className="lg:col-span-5">
                <ChinaPolicyRadar
                  policies={snapshot.china_policies}
                  quotesMap={quotesMap}
                  cnInstitutional={snapshot.cn_institutional}
                  compact
                  onExpandAll={() => setActiveTab("china")}
                />
              </div>
              <div className="lg:col-span-7">
                <GlobalFinanceWire
                  articles={snapshot.western_news}
                  compact
                  showOriginal={showOriginal}
                  onExpandAll={() => setActiveTab("western")}
                />
              </div>
            </div>
          </>
        )}

        {activeTab === "arbitrage" && <ArbitrageRadar arbitrage={snapshot.arbitrage} showOriginal={showOriginal} />}
        {activeTab === "trump" && <TrumpFeed posts={snapshot.trump_posts} quotesMap={quotesMap} showOriginal={showOriginal} />}
        {activeTab === "polymarket" && <PolymarketBoard events={snapshot.polymarket_events} showOriginal={showOriginal} />}
        {activeTab === "china" && (
          <ChinaPolicyRadar
            policies={snapshot.china_policies}
            quotesMap={quotesMap}
            cnInstitutional={snapshot.cn_institutional}
          />
        )}
        {activeTab === "western" && <GlobalFinanceWire articles={snapshot.western_news} showOriginal={showOriginal} />}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-800/80 bg-[#05080f]/80 py-3 px-4 text-center text-[11px] text-slate-500">
        全球宏观情报与套利终端 · 仅作宏观情报聚合与定价偏差研究参考，不构成任何投资或交易建议 · 付费媒体（金融时报 / 彭博 / The Information / 路透）仅展示公开订阅标题与摘要并跳转至原发布方
      </footer>
    </div>
  );
}
