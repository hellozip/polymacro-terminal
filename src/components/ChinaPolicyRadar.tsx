"use client";

import React, { useMemo, useState } from "react";
import { ExternalLink, Landmark } from "lucide-react";
import type { ChinaPolicy, MarketQuote } from "@/lib/types";
import { formatBeijingTime, formatRelativeTime } from "./formatters";

interface Props {
  policies: ChinaPolicy[];
  quotesMap: Record<string, MarketQuote>;
  compact?: boolean;
  onExpandAll?: () => void;
}

export default function ChinaPolicyRadar({ policies, quotesMap, compact = false, onExpandAll }: Props) {
  const [cat, setCat] = useState<string>("ALL");

  const categories = useMemo(() => {
    const s = new Set<string>();
    policies.forEach((p) => s.add(p.category));
    return ["ALL", ...Array.from(s)];
  }, [policies]);

  const filtered = useMemo(() => {
    const list = cat === "ALL" ? policies : policies.filter((p) => p.category === cat);
    return compact ? list.slice(0, 7) : list;
  }, [policies, cat, compact]);

  const cnBenchmarks = ["CNY=X", "KWEB", "FXI", "ASHR", "^HSI"]
    .map((s) => quotesMap[s])
    .filter(Boolean);

  return (
    <section className="terminal-card rounded-xl p-4 flex flex-col h-full">
      <div className="flex items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-red-500/15 border border-red-500/30 text-red-400">
            <Landmark className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-slate-100 truncate">中国重大政策雷达</h2>
            <p className="text-[11px] text-slate-400 truncate">中国政府网 / 国务院 / 央行 / 发改委 / 财政部 / 证监会 / 新华社</p>
          </div>
        </div>
        {compact && onExpandAll && (
          <button
            onClick={onExpandAll}
            className="text-xs text-sky-400 hover:text-sky-300 font-medium whitespace-nowrap shrink-0"
          >
            查看全部 ({policies.length}) →
          </button>
        )}
      </div>

      {/* China Assets Live Strip */}
      {cnBenchmarks.length > 0 && (
        <div className={`mt-3 grid gap-2 ${compact ? "grid-cols-2 sm:grid-cols-3" : "grid-cols-2 sm:grid-cols-5"}`}>
          {cnBenchmarks.map((q) => (
            <div
              key={q.symbol}
              className="rounded-lg bg-slate-950/75 border border-slate-800/80 px-2.5 py-1.5 min-w-0"
            >
              <div className="text-[10px] text-slate-400 truncate">{q.name_cn}</div>
              <div className="mt-0.5 flex items-baseline justify-between gap-1">
                <span className="font-mono text-xs font-semibold text-slate-100 truncate">
                  {q.price >= 1000 ? q.price.toFixed(0) : q.price.toFixed(2)}
                </span>
                <span
                  className={`font-mono text-[10px] font-medium shrink-0 ${
                    q.change_1d_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                  }`}
                >
                  {q.change_1d_pct >= 0 ? "+" : ""}
                  {q.change_1d_pct.toFixed(2)}%
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      {!compact && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {categories.map((c) => (
            <button
              key={c}
              onClick={() => setCat(c)}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                cat === c
                  ? "bg-red-500/20 text-red-200 border border-red-500/40"
                  : "bg-slate-900/70 text-slate-400 border border-slate-800 hover:text-slate-200"
              }`}
            >
              {c === "ALL" ? "全部部委" : c}
            </button>
          ))}
        </div>
      )}

      <div className="mt-3 space-y-2 flex-1">
        {filtered.map((p) => (
          <article
            key={p.id}
            className="rounded-lg bg-slate-950/65 border border-slate-800/80 p-3 hover:border-slate-700 transition"
          >
            <div className="flex flex-wrap items-center justify-between gap-1.5 text-[11px]">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="rounded bg-red-500/15 border border-red-500/30 px-1.5 py-0.5 text-[10px] font-medium text-red-300">
                  {p.category}
                </span>
                <span className="text-slate-400 text-[11px]">{p.agency}</span>
                {p.impact_level === "HIGH" && (
                  <span className="rounded bg-amber-500/15 border border-amber-500/30 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                    重点政策
                  </span>
                )}
              </div>
              <span className="font-mono text-slate-500" title={formatBeijingTime(p.published_at)}>
                {formatRelativeTime(p.published_at)}
              </span>
            </div>

            <a
              href={p.url}
              target="_blank"
              rel="noreferrer"
              className="mt-1.5 flex items-start justify-between gap-2 text-xs sm:text-[13px] font-medium text-slate-100 hover:text-sky-300 leading-relaxed"
            >
              <span>{p.title}</span>
              <ExternalLink className="h-3.5 w-3.5 shrink-0 mt-0.5 text-slate-500" />
            </a>

            {!compact && p.summary && (
              <p className="mt-1 text-xs text-slate-400 line-clamp-2">{p.summary}</p>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}
