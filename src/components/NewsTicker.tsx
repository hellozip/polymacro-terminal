"use client";

import React, { useMemo } from "react";
import { Flame } from "lucide-react";
import type { MarketQuote, TerminalSnapshot } from "@/lib/types";
import { buildTickerNews } from "@/lib/newsRank";
import { formatRelativeTime } from "./formatters";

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
  "CL=F": "原油",
  "GC=F": "黄金",
  "^VIX": "VIX",
  "DX-Y.NYB": "美元",
  "CNY=X": "人民币",
  KWEB: "中概",
  FXI: "A50",
  ASHR: "沪深300",
  "^HSI": "恒指",
  "^NDX": "纳指",
  "^GSPC": "标普",
  SOXX: "半导体",
  "BTC-USD": "BTC",
  "ETH-USD": "ETH",
  "ZQ=F": "联储期货",
  "^TNX": "美债10Y",
  "HG=F": "铜",
};

export default function NewsTicker({
  snapshot,
  quotesMap,
}: {
  snapshot: TerminalSnapshot;
  quotesMap: Record<string, MarketQuote>;
}) {
  const items = useMemo(() => buildTickerNews(snapshot, 14), [snapshot]);

  if (items.length === 0) {
    return (
      <div className="border-b border-slate-800/90 bg-[#0a0f1a]">
        <div className="mx-auto max-w-[1600px] px-3 sm:px-5 py-1.5 text-[11px] text-slate-500 flex items-center gap-2">
          <Flame className="h-3.5 w-3.5 text-rose-400" />
          当前暂无可直接影响股价的重大新闻
        </div>
      </div>
    );
  }

  // 约每条 9 秒的滚动速度，条数越多越慢
  const duration = Math.max(60, items.length * 9);

  const row = (suffix: string) =>
    items.map((n) => (
      <a
        key={`${n.id}-${suffix}`}
        href={n.url || undefined}
        target="_blank"
        rel="noreferrer"
        className="inline-flex items-center gap-2 px-5 text-[12px] text-slate-200 hover:text-white"
      >
        <span
          className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
            CAT_STYLE[n.category] ?? "bg-slate-800 text-slate-300 border-slate-700"
          }`}
        >
          {n.category}
        </span>
        <span className="font-medium">{n.title}</span>
        {n.assets.slice(0, 3).map((a) => {
          const q = quotesMap[a];
          const label = ASSET_SHORT[a] ?? a;
          if (!q) return null;
          const up = q.change_1d_pct >= 0;
          return (
            <span
              key={a}
              className={`shrink-0 rounded bg-slate-900/80 border border-slate-800 px-1.5 py-0.5 font-mono text-[10px] ${
                up ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              {label} {up ? "+" : ""}
              {q.change_1d_pct.toFixed(2)}%
            </span>
          );
        })}
        <span className="shrink-0 font-mono text-[10px] text-slate-500">
          {n.source} · {formatRelativeTime(n.published_at)}
        </span>
        <span className="text-slate-700">◆</span>
      </a>
    ));

  return (
    <div className="border-b border-slate-800/90 bg-[#0a0f1a] ticker-wrap">
      <div className="mx-auto max-w-[1600px] flex items-center">
        <span className="z-10 inline-flex shrink-0 items-center gap-1.5 bg-[#0a0f1a] px-3 sm:px-5 py-1.5 text-[11px] font-bold tracking-wide text-rose-400 border-r border-slate-800">
          <Flame className="h-3.5 w-3.5 animate-pulse" />
          重磅快讯
        </span>
        <div className="relative flex-1 overflow-hidden py-1.5">
          <div className="ticker-track" style={{ animationDuration: `${duration}s` }}>
            <div className="inline-flex whitespace-nowrap">{row("a")}</div>
            <div className="inline-flex whitespace-nowrap" aria-hidden="true">
              {row("b")}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
