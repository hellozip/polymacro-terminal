"use client";

import React, { useMemo, useState } from "react";
import { ExternalLink, Globe2, Search } from "lucide-react";
import type { WesternNewsItem } from "@/lib/types";
import { formatBeijingTime, formatRelativeTime } from "./formatters";

interface Props {
  articles: WesternNewsItem[];
  compact?: boolean;
  showOriginal?: boolean;
  onExpandAll?: () => void;
}

const SOURCE_LABELS: Record<string, string> = {
  ALL: "全部媒体",
  Reuters: "路透",
  FT: "金融时报 FT",
  Bloomberg: "彭博",
  "The Information": "The Information",
};

const SOURCE_STYLES: Record<string, string> = {
  FT: "bg-[#fcd0b1]/15 text-[#fcd0b1] border-[#fcd0b1]/35",
  Bloomberg: "bg-indigo-500/15 text-indigo-300 border-indigo-500/35",
  Reuters: "bg-orange-500/15 text-orange-300 border-orange-500/35",
  "The Information": "bg-teal-500/15 text-teal-300 border-teal-500/35",
};

export default function GlobalFinanceWire({ articles, compact = false, showOriginal = false, onExpandAll }: Props) {
  const [src, setSrc] = useState<string>("ALL");
  const [query, setQuery] = useState<string>("");

  const counts = useMemo(() => {
    const map: Record<string, number> = { ALL: articles.length, Reuters: 0, FT: 0, Bloomberg: 0, "The Information": 0 };
    articles.forEach((a) => {
      map[a.source] = (map[a.source] || 0) + 1;
    });
    return map;
  }, [articles]);

  const filtered = useMemo(() => {
    let list = articles;
    if (src !== "ALL") list = list.filter((a) => a.source === src);
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      list = list.filter(
        (a) =>
          a.title.toLowerCase().includes(q) ||
          (a.title_zh || "").toLowerCase().includes(q) ||
          a.summary.toLowerCase().includes(q) ||
          (a.summary_zh || "").toLowerCase().includes(q) ||
          a.topics.some((t) => t.toLowerCase().includes(q))
      );
    }
    return compact ? list.slice(0, 8) : list;
  }, [articles, src, query, compact]);

  return (
    <section className="terminal-card rounded-xl p-4 flex flex-col h-full">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/15 border border-indigo-500/30 text-indigo-300">
            <Globe2 className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-100">欧美主流财经快讯</h2>
            <p className="text-[11px] text-slate-400">路透 · 金融时报 FT · 彭博 · The Information（自动中译 + 原文直达）</p>
          </div>
        </div>
        {compact && onExpandAll && (
          <button
            onClick={onExpandAll}
            className="text-xs text-sky-400 hover:text-sky-300 font-medium"
          >
            查看全部 ({articles.length}) →
          </button>
        )}
      </div>

      {/* Source filter pills + search */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1.5">
          {(["ALL", "Reuters", "FT", "Bloomberg", "The Information"] as const).map((s) => (
            <button
              key={s}
              onClick={() => setSrc(s)}
              className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                src === s
                  ? "bg-sky-500/20 text-sky-200 border border-sky-400/40"
                  : "bg-slate-900/70 text-slate-400 border border-slate-800 hover:text-slate-200"
              }`}
            >
              {SOURCE_LABELS[s] || s} ({counts[s] || 0})
            </button>
          ))}
        </div>

        {!compact && (
          <div className="relative w-full sm:w-64">
            <Search className="h-3.5 w-3.5 text-slate-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="搜索关键词（关税 / 美联储 / AI）..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="w-full rounded-md bg-slate-950 border border-slate-800 pl-8 pr-3 py-1 text-xs text-slate-200 placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
        )}
      </div>

      <div className={`mt-3 grid gap-2.5 ${compact ? "grid-cols-1" : "grid-cols-1 md:grid-cols-2"}`}>
        {filtered.map((item) => {
          const displayTitle = item.title_zh || item.title;
          const displaySummary = item.summary_zh || item.summary;
          return (
          <article
            key={item.id}
            className="rounded-lg bg-slate-950/65 border border-slate-800/80 p-3 hover:border-slate-700 transition flex flex-col justify-between"
          >
            <div>
              <div className="flex items-center justify-between gap-2 text-[11px]">
                <div className="flex items-center gap-1.5">
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-semibold border ${
                      SOURCE_STYLES[item.source] || "bg-slate-800 text-slate-300 border-slate-700"
                    }`}
                  >
                    {SOURCE_LABELS[item.source] || item.source}
                  </span>
                  {item.topics.slice(0, 2).map((t) => (
                    <span key={t} className="rounded bg-slate-800/80 px-1.5 py-0.5 text-[10px] text-slate-400">
                      {t}
                    </span>
                  ))}
                </div>
                <span className="font-mono text-slate-500" title={formatBeijingTime(item.published_at)}>
                  {formatRelativeTime(item.published_at)}
                </span>
              </div>

              <a
                href={item.url}
                target="_blank"
                rel="noreferrer"
                className="mt-2 block text-xs sm:text-[13px] font-medium text-slate-100 hover:text-sky-300 leading-snug"
              >
                {displayTitle}
              </a>

              {showOriginal && item.title_zh && item.title_zh !== item.title && (
                <p className="mt-1 text-[11px] text-slate-500 leading-snug">{item.title}</p>
              )}

              {displaySummary && (
                <p className="mt-1.5 text-xs text-slate-400 line-clamp-2 leading-relaxed">
                  {displaySummary}
                </p>
              )}
            </div>

            <div className="mt-2.5 flex items-center justify-between text-[10px]">
              <div className="flex flex-wrap gap-1">
                {item.linked_assets.slice(0, 3).map((sym) => (
                  <span key={sym} className="rounded bg-slate-900 border border-slate-800 px-1.5 py-0.5 font-mono text-slate-400">
                    {sym}
                  </span>
                ))}
              </div>
              <a
                href={item.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-slate-500 hover:text-sky-400"
              >
                阅读原文 <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </article>
          );
        })}
      </div>
    </section>
  );
}
