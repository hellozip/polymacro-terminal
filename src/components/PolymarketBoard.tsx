"use client";

import React, { useMemo, useState } from "react";
import { BarChart3, ExternalLink } from "lucide-react";
import type { PolymarketEvent } from "@/lib/types";
import { formatUsdCompact } from "./formatters";

interface Props {
  events: PolymarketEvent[];
  compact?: boolean;
  showOriginal?: boolean;
  onExpandAll?: () => void;
}

const CAT_LABELS: Record<string, string> = {
  ALL: "全部热门",
  economy: "宏观经济",
  politics: "政治选举",
  geopolitics: "地缘冲突",
  tech: "科技与AI",
  finance: "金融市场",
  crypto: "加密资产",
};

export default function PolymarketBoard({ events, compact = false, showOriginal = false, onExpandAll }: Props) {
  const [cat, setCat] = useState<string>("ALL");

  const filtered = useMemo(() => {
    const list = cat === "ALL" ? events : events.filter((e) => e.category === cat);
    return compact ? list.slice(0, 6) : list;
  }, [events, cat, compact]);

  return (
    <section className="terminal-card rounded-xl p-4 flex flex-col h-full">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/15 border border-sky-500/30 text-sky-400">
            <BarChart3 className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-100">Polymarket 热门宏观定价</h2>
            <p className="text-[11px] text-slate-400">按 24h 成交量排序（已自动过滤电竞/体育噪音）</p>
          </div>
        </div>
        {compact && onExpandAll && (
          <button
            onClick={onExpandAll}
            className="text-xs text-sky-400 hover:text-sky-300 font-medium"
          >
            查看全部 ({events.length}) →
          </button>
        )}
      </div>

      {!compact && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {Object.entries(CAT_LABELS).map(([k, lbl]) => (
            <button
              key={k}
              onClick={() => setCat(k)}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                cat === k
                  ? "bg-sky-500/20 text-sky-200 border border-sky-500/40"
                  : "bg-slate-900/70 text-slate-400 border border-slate-800 hover:text-slate-200"
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>
      )}

      <div className={`mt-3 grid gap-3 ${compact ? "grid-cols-1" : "grid-cols-1 md:grid-cols-2"}`}>
        {filtered.map((ev) => {
          const displayTitle = ev.title_zh || ev.title;
          return (
          <div
            key={ev.id}
            className="rounded-lg bg-slate-950/70 border border-slate-800/80 p-3 hover:border-sky-500/35 transition"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <a
                  href={ev.url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs sm:text-[13px] font-semibold text-slate-100 hover:text-sky-300 leading-snug block"
                >
                  {displayTitle}
                </a>
                {showOriginal && ev.title_zh && ev.title_zh !== ev.title && (
                  <div className="text-[10px] text-slate-500 mt-0.5 leading-snug">{ev.title}</div>
                )}
              </div>
              <a
                href={ev.url}
                target="_blank"
                rel="noreferrer"
                className="text-slate-500 hover:text-sky-400 shrink-0"
              >
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>

            <div className="mt-1.5 flex flex-wrap items-center gap-2 font-mono text-[10px] text-slate-400">
              <span className="rounded bg-slate-800/90 px-1.5 py-0.5 text-sky-300">
                {CAT_LABELS[ev.category] || ev.category}
              </span>
              <span>24h成交 {formatUsdCompact(ev.volume_24h)}</span>
              <span>总成交 {formatUsdCompact(ev.volume_total)}</span>
              <span>流动性 {formatUsdCompact(ev.liquidity)}</span>
            </div>

            <div className="mt-2.5 space-y-1.5">
              {ev.markets.slice(0, compact ? 3 : 5).map((m) => (
                <div key={m.id || m.label} className="space-y-0.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-300 truncate pr-2">{m.label_zh || m.label || m.question}</span>
                    <div className="flex items-center gap-2 shrink-0 font-mono">
                      {Math.abs(m.change_24h_pp) >= 0.1 && (
                        <span
                          className={`text-[10px] ${
                            m.change_24h_pp > 0 ? "text-emerald-400" : "text-rose-400"
                          }`}
                        >
                          {m.change_24h_pp > 0 ? "+" : ""}
                          {m.change_24h_pp.toFixed(1)}pp
                        </span>
                      )}
                      <span className="font-semibold text-slate-100 w-12 text-right">
                        {m.yes_prob.toFixed(1)}%
                      </span>
                    </div>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-slate-800/90 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-gradient-to-r from-sky-500/80 to-cyan-400"
                      style={{ width: `${Math.min(Math.max(m.yes_prob, 1), 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
          );
        })}
      </div>
    </section>
  );
}
