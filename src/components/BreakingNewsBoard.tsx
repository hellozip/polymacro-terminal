"use client";

import React, { useMemo, useState } from "react";
import {
  ArrowRight,
  Clock,
  ExternalLink,
  Flame,
  Globe2,
  Radar,
  Search,
  Zap,
} from "lucide-react";
import type { MarketQuote, TerminalSnapshot } from "@/lib/types";
import { buildTickerNews, type TickerNews } from "@/lib/newsRank";
import { formatBeijingTime, formatRelativeTime } from "./formatters";

interface Props {
  snapshot: TerminalSnapshot;
  quotesMap: Record<string, MarketQuote>;
  showOriginal?: boolean;
  onJumpArbitrage?: () => void;
  onJumpNewsDetail?: () => void;
}

const CAT_STYLE: Record<string, string> = {
  "财报/业绩": "bg-violet-500/20 text-violet-300 border-violet-500/40",
  地缘冲突: "bg-rose-500/20 text-rose-300 border-rose-500/40",
  货币政策: "bg-sky-500/20 text-sky-300 border-sky-500/40",
  "关税/制裁": "bg-amber-500/20 text-amber-300 border-amber-500/40",
  "并购/违约": "bg-fuchsia-500/20 text-fuchsia-300 border-fuchsia-500/40",
  "监管/诉讼": "bg-orange-500/20 text-orange-300 border-orange-500/40",
  大涨大跌: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  巨头动态: "bg-cyan-500/20 text-cyan-300 border-cyan-500/40",
  政策催化: "bg-teal-500/20 text-teal-300 border-teal-500/40",
};

const ASSET_SHORT: Record<string, string> = {
  "CL=F": "WTI原油",
  "GC=F": "COMEX黄金",
  "^VIX": "恐慌VIX",
  "DX-Y.NYB": "美元指数",
  "CNY=X": "美元/人民币",
  KWEB: "中概互联",
  FXI: "中国大盘",
  ASHR: "沪深300",
  "^HSI": "恒生指数",
  "^NDX": "纳斯达克100",
  "^GSPC": "标普500",
  SOXX: "费城半导体",
  "BTC-USD": "比特币",
  "ETH-USD": "以太坊",
  "ZQ=F": "联邦基金期货",
  "^TNX": "美债10Y",
  "HG=F": "COMEX铜",
};

const KIND_LABEL: Record<TickerNews["kind"], string> = {
  western: "欧美主流财经",
  china: "中国重大政策",
  trump: "特朗普动态",
};

export default function BreakingNewsBoard({
  snapshot,
  quotesMap,
  showOriginal = false,
  onJumpArbitrage,
  onJumpNewsDetail,
}: Props) {
  const [selectedCat, setSelectedCat] = useState<string>("ALL");
  const [selectedKind, setSelectedKind] = useState<"ALL" | TickerNews["kind"]>("ALL");
  const [query, setQuery] = useState<string>("");

  const allItems = useMemo(() => buildTickerNews(snapshot, 30), [snapshot]);

  const categories = useMemo(() => {
    const counts = new Map<string, number>();
    for (const it of allItems) {
      counts.set(it.category, (counts.get(it.category) ?? 0) + 1);
    }
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  }, [allItems]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return allItems.filter((it) => {
      if (selectedCat !== "ALL" && it.category !== selectedCat) return false;
      if (selectedKind !== "ALL" && it.kind !== selectedKind) return false;
      if (q) {
        const hay = `${it.title} ${it.titleOriginal || ""} ${it.summary || ""} ${it.source} ${it.category}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [allItems, selectedCat, selectedKind, query]);

  const stats = useMemo(() => {
    const now = Date.now();
    const recent24h = allItems.filter((it) => {
      const ts = Date.parse(it.published_at);
      return !Number.isNaN(ts) && now - ts <= 24 * 3_600_000;
    }).length;
    const ultraHigh = allItems.filter((it) => it.score >= 18).length;
    const uniqueAssets = new Set<string>();
    allItems.forEach((it) => it.assets.forEach((a) => uniqueAssets.add(a)));
    return {
      total: allItems.length,
      ultraHigh,
      recent24h,
      assetsCount: uniqueAssets.size,
    };
  }, [allItems]);

  return (
    <section className="space-y-4">
      {/* Header & KPI Strip */}
      <div className="terminal-card rounded-xl p-4 sm:p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-rose-500/15 border border-rose-500/35 text-rose-400">
              <Flame className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base sm:text-lg font-bold tracking-tight text-slate-50">
                  重磅快讯 · 股价直接冲击雷达
                </h2>
                <span className="rounded bg-rose-500/15 border border-rose-500/35 px-2 py-0.5 text-[11px] font-medium text-rose-300">
                  按冲击权重实时排序
                </span>
              </div>
              <p className="mt-1 text-xs text-slate-400">
                自动过滤专栏与低冲击噪音，精选欧美主流媒体、中国部委政策与特朗普发言中最具直接股价与资产冲击力的核心大新闻
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onJumpArbitrage && (
              <button
                onClick={onJumpArbitrage}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/20 transition"
              >
                <Radar className="h-3.5 w-3.5" />
                进入套利专区
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
            {onJumpNewsDetail && (
              <button
                onClick={onJumpNewsDetail}
                className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-semibold text-sky-200 hover:bg-sky-500/20 transition"
              >
                <Globe2 className="h-3.5 w-3.5" />
                查看中美新闻详情
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* KPI Cards */}
        <div className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-3 py-2.5">
            <div className="text-[11px] text-slate-400">当前入选重磅快讯</div>
            <div className="mt-1 font-mono text-xl font-bold text-slate-50">
              {stats.total}
              <span className="ml-1 text-xs font-normal text-slate-500">条</span>
            </div>
          </div>
          <div className="rounded-lg bg-rose-950/30 border border-rose-500/30 px-3 py-2.5">
            <div className="text-[11px] text-rose-300">超高冲击突发 (评分 ≥ 18)</div>
            <div className="mt-1 font-mono text-xl font-bold text-rose-400">
              {stats.ultraHigh}
              <span className="ml-1 text-xs font-normal text-rose-300/70">条</span>
            </div>
          </div>
          <div className="rounded-lg bg-amber-950/25 border border-amber-500/30 px-3 py-2.5">
            <div className="text-[11px] text-amber-300">近 24 小时新发</div>
            <div className="mt-1 font-mono text-xl font-bold text-amber-300">
              {stats.recent24h}
              <span className="ml-1 text-xs font-normal text-amber-400/70">条</span>
            </div>
          </div>
          <div className="rounded-lg bg-sky-950/25 border border-sky-500/30 px-3 py-2.5">
            <div className="text-[11px] text-sky-300">受冲击联动资产</div>
            <div className="mt-1 font-mono text-xl font-bold text-sky-300">
              {stats.assetsCount}
              <span className="ml-1 text-xs font-normal text-sky-400/70">个标的</span>
            </div>
          </div>
        </div>

        {/* Filters */}
        <div className="mt-4 flex flex-col gap-2.5 border-t border-slate-800/80 pt-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                onClick={() => setSelectedCat("ALL")}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  selectedCat === "ALL"
                    ? "bg-rose-500/20 text-rose-200 border border-rose-500/40"
                    : "bg-slate-900/70 text-slate-400 border border-slate-800 hover:text-slate-200"
                }`}
              >
                全部事件 ({allItems.length})
              </button>
              {categories.map(([cat, count]) => (
                <button
                  key={cat}
                  onClick={() => setSelectedCat(cat)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                    selectedCat === cat
                      ? "bg-sky-500/20 text-sky-200 border border-sky-400/40"
                      : "bg-slate-900/70 text-slate-400 border border-slate-800 hover:text-slate-200"
                  }`}
                >
                  {cat} ({count})
                </button>
              ))}
            </div>

            <div className="relative w-full sm:w-56">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="检索关键词 / 资产..."
                className="w-full rounded-md bg-slate-950 border border-slate-800 pl-8 pr-3 py-1.5 text-xs text-slate-200 placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="text-slate-500 mr-1">信息源：</span>
            {(
              [
                ["ALL", "全部三源"],
                ["western", "欧美主流财经"],
                ["china", "中国重大政策"],
                ["trump", "特朗普动态"],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setSelectedKind(k)}
                className={`rounded-md px-2 py-0.5 font-medium transition ${
                  selectedKind === k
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

      {/* Breaking News Grid */}
      {filtered.length === 0 ? (
        <div className="terminal-card rounded-xl p-10 text-center text-sm text-slate-400">
          当前筛选条件下暂无匹配的重磅快讯，请切换分类或清空搜索词。
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3.5">
          {filtered.map((item, idx) => {
            const isTop = idx < 3 && selectedCat === "ALL" && selectedKind === "ALL" && !query.trim();
            return (
              <article
                key={`${item.kind}-${item.id}`}
                className={`terminal-card rounded-xl p-4 flex flex-col justify-between gap-3 transition hover:border-slate-700 ${
                  isTop ? "border-rose-500/35 bg-gradient-to-b from-rose-950/15 to-slate-950/90" : ""
                }`}
              >
                <div>
                  {/* Top metadata row */}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {isTop && (
                        <span className="inline-flex items-center gap-0.5 rounded bg-rose-500 px-1.5 py-0.5 font-mono text-[10px] font-bold text-white">
                          <Zap className="h-2.5 w-2.5" />
                          TOP {idx + 1}
                        </span>
                      )}
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                          CAT_STYLE[item.category] ?? "bg-slate-800 text-slate-300 border-slate-700"
                        }`}
                      >
                        {item.category}
                      </span>
                      <span className="rounded bg-slate-900 border border-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                        {item.source}
                      </span>
                      <span className="text-[10px] text-slate-500">{KIND_LABEL[item.kind]}</span>
                    </div>

                    <div className="flex items-center gap-2 font-mono text-[10px] text-slate-400">
                      <span className="rounded bg-slate-900/90 border border-slate-800 px-1.5 py-0.5 text-amber-300">
                        冲击分 {item.score.toFixed(1)}
                      </span>
                      <span className="inline-flex items-center gap-1 text-slate-500">
                        <Clock className="h-3 w-3" />
                        {formatRelativeTime(item.published_at)} · {formatBeijingTime(item.published_at)}
                      </span>
                    </div>
                  </div>

                  {/* Headline & summary */}
                  <a
                    href={item.url || undefined}
                    target="_blank"
                    rel="noreferrer"
                    className="group mt-2.5 block"
                  >
                    <h3 className="text-sm sm:text-[15px] font-semibold leading-snug text-slate-50 group-hover:text-sky-300 transition">
                      {item.title}
                      <ExternalLink className="ml-1.5 inline h-3.5 w-3.5 text-slate-500 group-hover:text-sky-400" />
                    </h3>
                  </a>

                  {showOriginal && item.titleOriginal && (
                    <p className="mt-1 text-[11px] text-slate-500 leading-snug">{item.titleOriginal}</p>
                  )}

                  {item.summary && item.summary !== item.title && (
                    <p className="mt-2 text-xs text-slate-400 leading-relaxed line-clamp-2">
                      {item.summary}
                    </p>
                  )}
                </div>

                {/* Linked Assets */}
                {item.assets.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-2.5 border-t border-slate-800/70">
                    <span className="text-[10px] text-slate-500 mr-0.5">直接联动：</span>
                    {item.assets.slice(0, 4).map((sym) => {
                      const q = quotesMap[sym];
                      const lbl = ASSET_SHORT[sym] ?? sym;
                      if (!q) {
                        return (
                          <span
                            key={sym}
                            className="rounded bg-slate-900 border border-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-400"
                          >
                            {lbl}
                          </span>
                        );
                      }
                      const up = q.change_1d_pct >= 0;
                      return (
                        <span
                          key={sym}
                          className={`rounded bg-slate-900/90 border border-slate-800 px-1.5 py-0.5 font-mono text-[10px] ${
                            up ? "text-emerald-400" : "text-rose-400"
                          }`}
                        >
                          {lbl} {up ? "+" : ""}
                          {q.change_1d_pct.toFixed(2)}%
                        </span>
                      );
                    })}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
