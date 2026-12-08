"use client";

import React, { useMemo, useState } from "react";
import {
  Activity,
  BarChart3,
  BellRing,
  BookOpen,
  Briefcase,
  Flame,
  Globe2,
  Landmark,
  Languages,
  Layers,
  MessageSquareQuote,
  Radar,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import type {
  DailyBriefingsBundle,
  MarketQuote,
  ShadowPortfolioState,
  TerminalSnapshot,
} from "@/lib/types";
import { buildTickerNews } from "@/lib/newsRank";
import { formatBeijingTime, formatQuotePrice } from "./formatters";
import ArbitrageRadar from "./ArbitrageRadar";
import BreakingNewsBoard from "./BreakingNewsBoard";
import DailyBriefings from "./DailyBriefings";
import PmHotTrackerPanel from "./PmHotTracker";
import ShadowPortfolio from "./ShadowPortfolio";
import NewsTicker from "./NewsTicker";
import TrumpFeed from "./TrumpFeed";
import PolymarketBoard from "./PolymarketBoard";
import ChinaPolicyRadar from "./ChinaPolicyRadar";
import GlobalFinanceWire from "./GlobalFinanceWire";

type MainTabId = "breaking" | "briefings" | "pm_hot" | "arb_hub" | "news_hub";
type ArbSubTabId = "shadow_macro" | "shadow_rf" | "radar" | "polymarket";
type NewsSubTabId = "all" | "china" | "western" | "trump";

const MAIN_TABS: Array<{ id: MainTabId; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "breaking", label: "重磅快讯", icon: Flame },
  { id: "briefings", label: "深度简报", icon: BookOpen },
  { id: "pm_hot", label: "Polymarket热点Top5", icon: BellRing },
  { id: "arb_hub", label: "套利专区", icon: Radar },
  { id: "news_hub", label: "中美新闻详情", icon: Globe2 },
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

export default function TerminalApp({
  initialSnapshot,
  initialShadow = null,
  initialShadowRf = null,
  initialBriefings = null,
}: {
  initialSnapshot: TerminalSnapshot;
  initialShadow?: ShadowPortfolioState | null;
  initialShadowRf?: ShadowPortfolioState | null;
  initialBriefings?: DailyBriefingsBundle | null;
}) {
  const [snapshot, setSnapshot] = useState<TerminalSnapshot>(initialSnapshot);
  const [shadow, setShadow] = useState<ShadowPortfolioState | null>(initialShadow);
  const [shadowRf, setShadowRf] = useState<ShadowPortfolioState | null>(initialShadowRf);
  const [briefings, setBriefings] = useState<DailyBriefingsBundle | null>(initialBriefings);
  const [activeTab, setActiveTab] = useState<MainTabId>("breaking");
  const [arbSubTab, setArbSubTab] = useState<ArbSubTabId>("radar");
  const [newsSubTab, setNewsSubTab] = useState<NewsSubTabId>("all");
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

  const breakingCount = useMemo(() => buildTickerNews(snapshot, 30).length, [snapshot]);
  const totalNewsCount =
    snapshot.china_policies.length + snapshot.western_news.length + snapshot.trump_posts.length;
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
      if (data.shadow) {
        setShadow(data.shadow as ShadowPortfolioState);
      }
      if (data.shadow_ratesfx) {
        setShadowRf(data.shadow_ratesfx as ShadowPortfolioState);
      }
      if (data.briefings) {
        setBriefings(data.briefings as DailyBriefingsBundle);
      }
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
      {/* 第一栏：影响股价的重磅新闻滚动 */}
      <NewsTicker snapshot={snapshot} quotesMap={quotesMap} />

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
                  重磅快讯 · 深度简报 · Polymarket热点Top5 · 套利专区（双模拟盘 / 错价雷达 / 预测市场） · 中美新闻详情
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

          {/* Row 2: Clean 4-Tab Primary Navigation */}
          <nav className="flex items-center gap-2 overflow-x-auto border-t border-slate-800/70 pt-2">
            {MAIN_TABS.map((t) => {
              const Icon = t.icon;
              const active = activeTab === t.id;
              const pmAlertCount = snapshot.pm_hot_tracker?.summary.alert_count ?? 0;
              return (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id)}
                  className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                    active
                      ? t.id === "breaking"
                        ? "bg-rose-500/20 text-rose-200 border border-rose-500/45"
                        : t.id === "briefings"
                        ? "bg-[#b84c27]/25 text-[#f7c5b2] border border-[#b84c27]/60"
                        : t.id === "pm_hot"
                        ? "bg-fuchsia-500/20 text-fuchsia-200 border border-fuchsia-500/45"
                        : t.id === "arb_hub"
                        ? "bg-amber-500/20 text-amber-200 border border-amber-500/45"
                        : "bg-sky-500/20 text-sky-200 border border-sky-500/45"
                      : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {t.label}
                  {t.id === "breaking" && breakingCount > 0 && (
                    <span className="ml-0.5 rounded-full bg-rose-500 px-1.5 py-0.2 font-mono text-[10px] font-bold text-white">
                      {breakingCount}
                    </span>
                  )}
                  {t.id === "briefings" && briefings && briefings.stats.issue_count > 0 && (
                    <span className="ml-0.5 rounded-full bg-[#b84c27] px-1.5 py-0.2 font-mono text-[10px] font-bold text-white">
                      {briefings.stats.issue_count}期
                    </span>
                  )}
                  {t.id === "pm_hot" && pmAlertCount > 0 && (
                    <span className="ml-0.5 rounded-full bg-rose-500 px-1.5 py-0.2 font-mono text-[10px] font-bold text-white animate-pulse">
                      异动 {pmAlertCount}
                    </span>
                  )}
                  {t.id === "arb_hub" && snapshot.arbitrage.summary.actionable_count > 0 && (
                    <span className="ml-0.5 rounded-full bg-amber-500 px-1.5 py-0.2 font-mono text-[10px] font-bold text-slate-950">
                      {snapshot.arbitrage.summary.actionable_count}
                    </span>
                  )}
                  {t.id === "news_hub" && (
                    <span className="ml-0.5 rounded-full bg-slate-800 px-1.5 py-0.2 font-mono text-[10px] text-slate-300">
                      {totalNewsCount}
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

        {/* TAB 1: 重磅快讯 */}
        {activeTab === "breaking" && (
          <BreakingNewsBoard
            snapshot={snapshot}
            quotesMap={quotesMap}
            showOriginal={showOriginal}
            onJumpArbitrage={() => setActiveTab("arb_hub")}
            onJumpNewsDetail={() => setActiveTab("news_hub")}
          />
        )}

        {/* TAB 2: 深度简报（多源交叉热点 + 7段式深研 + 五层信源库） */}
        {activeTab === "briefings" && (
          <DailyBriefings
            briefings={briefings}
            sourcesHealth={snapshot.sources_health}
            onUpdateBriefings={(next) => setBriefings(next)}
          />
        )}

        {/* TAB 2: Polymarket 热点 Top 5 (地缘 / 美伊 / 科技) */}
        {activeTab === "pm_hot" && (
          <PmHotTrackerPanel tracker={snapshot.pm_hot_tracker} showOriginal={showOriginal} />
        )}

        {/* TAB 3: 套利专区 (顶部显眼双模拟盘入口 + 错价雷达 + 双模拟盘 + 预测市场定价) */}
        {activeTab === "arb_hub" && (
          <div className="space-y-4">
            {/* Prominent Paper-Trading Hero Strip at the very top of 套利专区 */}
            <div className="rounded-xl border border-emerald-500/40 bg-gradient-to-r from-emerald-950/40 via-slate-950/95 to-sky-950/35 p-3.5 sm:p-4 shadow-lg shadow-emerald-950/20">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div className="flex items-center gap-2">
                  <span className="flex h-6 w-6 items-center justify-center rounded-md bg-emerald-500/20 border border-emerald-500/40 text-emerald-300">
                    <Briefcase className="h-3.5 w-3.5" />
                  </span>
                  <span className="text-xs sm:text-sm font-bold text-emerald-200 tracking-wide">
                    实时套利模拟盘专区 · Paper Trading Desk
                  </span>
                  <span className="rounded bg-emerald-500/20 border border-emerald-500/35 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300">
                    双腿对冲 · 自动盯市
                  </span>
                </div>
                <span className="text-[11px] text-slate-400">
                  点击下方任一模拟盘卡片，立即切换完整持仓明细、净值曲线与风控审计
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {/* Macro Hedge Paper Book Card */}
                <button
                  onClick={() => setArbSubTab("shadow_macro")}
                  className={`text-left rounded-xl border p-3.5 transition ${
                    arbSubTab === "shadow_macro"
                      ? "bg-emerald-950/45 border-emerald-400 ring-1 ring-emerald-400/50"
                      : "bg-slate-950/85 border-emerald-500/30 hover:border-emerald-400/70"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-slate-50">宏观对冲模拟盘</span>
                      <span className="rounded bg-emerald-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
                        {shadow?.summary.active_positions_count ?? 0} 组在手
                      </span>
                    </div>
                    <span className="text-xs font-semibold text-emerald-300">
                      {arbSubTab === "shadow_macro" ? "当前展开中" : "查看模拟盘 →"}
                    </span>
                  </div>
                  <div className="mt-2.5 flex flex-wrap items-baseline justify-between gap-2 font-mono">
                    <div>
                      <span className="text-[10px] text-slate-400 block">实时净值 (NAV)</span>
                      <span className="text-base font-bold text-slate-50">
                        {shadow ? `$${shadow.summary.nav_usd.toLocaleString("en-US", { maximumFractionDigits: 0 })}` : "$1,000,000"}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block">累计收益</span>
                      <span
                        className={`text-sm font-bold ${
                          (shadow?.summary.total_return_pct ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {shadow
                          ? `${shadow.summary.total_return_pct >= 0 ? "+" : ""}${shadow.summary.total_return_pct.toFixed(2)}%`
                          : "0.00%"}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block">14日回测</span>
                      <span className="text-sm font-bold text-emerald-300">
                        {shadow?.backtest_14d?.available
                          ? `${(shadow.backtest_14d.metrics.total_return_pct ?? 0) >= 0 ? "+" : ""}${(
                              shadow.backtest_14d.metrics.total_return_pct ?? 0
                            ).toFixed(2)}%`
                          : "-"}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block">杠杆 / 净Beta</span>
                      <span className="text-xs text-sky-300">
                        {shadow ? `${shadow.summary.gross_leverage.toFixed(2)}x / ${shadow.summary.net_beta_pct >= 0 ? "+" : ""}${shadow.summary.net_beta_pct.toFixed(1)}%` : "-"}
                      </span>
                    </div>
                  </div>
                </button>

                {/* Rates & FX Paper Book Card */}
                <button
                  onClick={() => setArbSubTab("shadow_rf")}
                  className={`text-left rounded-xl border p-3.5 transition ${
                    arbSubTab === "shadow_rf"
                      ? "bg-emerald-950/45 border-emerald-400 ring-1 ring-emerald-400/50"
                      : "bg-slate-950/85 border-emerald-500/30 hover:border-emerald-400/70"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-slate-50">利率汇率套利模拟盘</span>
                      <span className="rounded bg-sky-500/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-sky-300">
                        {shadowRf?.summary.active_positions_count ?? 0} 组在手
                      </span>
                    </div>
                    <span className="text-xs font-semibold text-emerald-300">
                      {arbSubTab === "shadow_rf" ? "当前展开中" : "查看模拟盘 →"}
                    </span>
                  </div>
                  <div className="mt-2.5 flex flex-wrap items-baseline justify-between gap-2 font-mono">
                    <div>
                      <span className="text-[10px] text-slate-400 block">实时净值 (NAV)</span>
                      <span className="text-base font-bold text-slate-50">
                        {shadowRf ? `$${shadowRf.summary.nav_usd.toLocaleString("en-US", { maximumFractionDigits: 0 })}` : "$1,000,000"}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block">累计收益</span>
                      <span
                        className={`text-sm font-bold ${
                          (shadowRf?.summary.total_return_pct ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {shadowRf
                          ? `${shadowRf.summary.total_return_pct >= 0 ? "+" : ""}${shadowRf.summary.total_return_pct.toFixed(2)}%`
                          : "0.00%"}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block">14日回测</span>
                      <span className="text-sm font-bold text-emerald-300">
                        {shadowRf?.backtest_14d?.available
                          ? `${(shadowRf.backtest_14d.metrics.total_return_pct ?? 0) >= 0 ? "+" : ""}${(
                              shadowRf.backtest_14d.metrics.total_return_pct ?? 0
                            ).toFixed(2)}%`
                          : "-"}
                      </span>
                    </div>
                    <div>
                      <span className="text-[10px] text-slate-400 block">杠杆 / 净Beta</span>
                      <span className="text-xs text-sky-300">
                        {shadowRf ? `${shadowRf.summary.gross_leverage.toFixed(2)}x / ${shadowRf.summary.net_beta_pct >= 0 ? "+" : ""}${shadowRf.summary.net_beta_pct.toFixed(2)}%` : "-"}
                      </span>
                    </div>
                  </div>
                </button>
              </div>
            </div>

            {/* Sub-navigation bar */}
            <div className="terminal-card rounded-xl p-2.5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    {
                      id: "radar" as const,
                      label: "套利与错价雷达",
                      icon: Radar,
                      badge: snapshot.arbitrage.summary.actionable_count,
                      tone: "amber",
                    },
                    {
                      id: "shadow_macro" as const,
                      label: "宏观对冲模拟盘",
                      icon: Briefcase,
                      badge: shadow?.summary.active_positions_count ?? 0,
                      tone: "emerald",
                    },
                    {
                      id: "shadow_rf" as const,
                      label: "利率汇率模拟盘",
                      icon: Briefcase,
                      badge: shadowRf?.summary.active_positions_count ?? 0,
                      tone: "emerald",
                    },
                    {
                      id: "polymarket" as const,
                      label: "预测市场定价",
                      icon: BarChart3,
                      badge: snapshot.polymarket_events.length,
                      tone: "sky",
                    },
                  ]
                ).map((st) => {
                  const Icon = st.icon;
                  const active = arbSubTab === st.id;
                  return (
                    <button
                      key={st.id}
                      onClick={() => setArbSubTab(st.id)}
                      className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                        active
                          ? st.tone === "amber"
                            ? "bg-amber-500/20 text-amber-200 border border-amber-500/40"
                            : st.tone === "emerald"
                            ? "bg-emerald-500/20 text-emerald-200 border border-emerald-500/40"
                            : "bg-sky-500/20 text-sky-200 border border-sky-500/40"
                          : "text-slate-400 hover:text-slate-100 hover:bg-slate-900 border border-transparent"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      {st.label}
                      {st.badge > 0 && (
                        <span className="rounded-full bg-slate-800 px-1.5 py-0.2 font-mono text-[10px] text-slate-200">
                          {st.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            {arbSubTab === "radar" && (
              <ArbitrageRadar arbitrage={snapshot.arbitrage} showOriginal={showOriginal} />
            )}
            {arbSubTab === "shadow_macro" && (
              <ShadowPortfolio
                shadow={shadow}
                onUpdateShadow={(nextShadow, nextSnap) => {
                  setShadow(nextShadow);
                  if (nextSnap) setSnapshot(nextSnap);
                }}
              />
            )}
            {arbSubTab === "shadow_rf" && (
              <ShadowPortfolio
                book="ratesfx"
                shadow={shadowRf}
                onUpdateShadow={(nextShadow, nextSnap) => {
                  setShadowRf(nextShadow);
                  if (nextSnap) setSnapshot(nextSnap);
                }}
              />
            )}
            {arbSubTab === "polymarket" && (
              <PolymarketBoard events={snapshot.polymarket_events} showOriginal={showOriginal} />
            )}
          </div>
        )}

        {/* TAB 3: 中美新闻详情 (中国重大政策 + 欧美主流财经 + 特朗普动态) */}
        {activeTab === "news_hub" && (
          <div className="space-y-4">
            {/* Sub-navigation bar */}
            <div className="terminal-card rounded-xl p-2.5 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                {(
                  [
                    { id: "all" as const, label: "三源全景并览", icon: Layers, badge: totalNewsCount },
                    { id: "china" as const, label: "中国重大政策", icon: Landmark, badge: snapshot.china_policies.length },
                    { id: "western" as const, label: "欧美主流财经", icon: Globe2, badge: snapshot.western_news.length },
                    { id: "trump" as const, label: "特朗普动态", icon: MessageSquareQuote, badge: snapshot.trump_posts.length },
                  ]
                ).map((st) => {
                  const Icon = st.icon;
                  const active = newsSubTab === st.id;
                  return (
                    <button
                      key={st.id}
                      onClick={() => setNewsSubTab(st.id)}
                      className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                        active
                          ? "bg-sky-500/20 text-sky-200 border border-sky-500/40"
                          : "text-slate-400 hover:text-slate-100 hover:bg-slate-900 border border-transparent"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      {st.label}
                      <span className="rounded-full bg-slate-800 px-1.5 py-0.2 font-mono text-[10px] text-slate-300">
                        {st.badge}
                      </span>
                    </button>
                  );
                })}
              </div>
              <span className="text-[11px] text-slate-500 px-2">
                覆盖中国部委政策、路透 / 彭博 / FT / The Information 及特朗普公开表态
              </span>
            </div>

            {newsSubTab === "all" && (
              <div className="space-y-5">
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                  <div className="lg:col-span-5">
                    <ChinaPolicyRadar
                      policies={snapshot.china_policies}
                      quotesMap={quotesMap}
                      cnInstitutional={snapshot.cn_institutional}
                      compact
                      onExpandAll={() => setNewsSubTab("china")}
                    />
                  </div>
                  <div className="lg:col-span-7">
                    <GlobalFinanceWire
                      articles={snapshot.western_news}
                      compact
                      showOriginal={showOriginal}
                      onExpandAll={() => setNewsSubTab("western")}
                    />
                  </div>
                </div>
                <TrumpFeed
                  posts={snapshot.trump_posts}
                  quotesMap={quotesMap}
                  compact
                  showOriginal={showOriginal}
                  onExpandAll={() => setNewsSubTab("trump")}
                />
              </div>
            )}

            {newsSubTab === "china" && (
              <ChinaPolicyRadar
                policies={snapshot.china_policies}
                quotesMap={quotesMap}
                cnInstitutional={snapshot.cn_institutional}
              />
            )}
            {newsSubTab === "western" && (
              <GlobalFinanceWire articles={snapshot.western_news} showOriginal={showOriginal} />
            )}
            {newsSubTab === "trump" && (
              <TrumpFeed posts={snapshot.trump_posts} quotesMap={quotesMap} showOriginal={showOriginal} />
            )}
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-800/80 bg-[#05080f]/80 py-3 px-4 text-center text-[11px] text-slate-500">
        全球宏观情报与套利终端 · 仅作宏观情报聚合与定价偏差研究参考，不构成任何投资或交易建议 · 付费媒体（金融时报 / 彭博 / The Information / 路透）仅展示公开订阅标题与摘要并跳转至原发布方
      </footer>
    </div>
  );
}
