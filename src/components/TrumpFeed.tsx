"use client";

import React, { useMemo, useState } from "react";
import { ExternalLink, Flame, MessageSquareQuote } from "lucide-react";
import type { MarketQuote, TrumpPost } from "@/lib/types";
import { formatBeijingTime, formatRelativeTime } from "./formatters";

interface Props {
  posts: TrumpPost[];
  quotesMap: Record<string, MarketQuote>;
  compact?: boolean;
  showOriginal?: boolean;
  onExpandAll?: () => void;
}

export default function TrumpFeed({ posts, quotesMap, compact = false, showOriginal = false, onExpandAll }: Props) {
  const [topic, setTopic] = useState<string>("ALL");
  const [onlyHigh, setOnlyHigh] = useState<boolean>(false);

  const topics = useMemo(() => {
    const set = new Set<string>();
    posts.forEach((p) => p.topics.forEach((t) => set.add(t)));
    return ["ALL", ...Array.from(set)];
  }, [posts]);

  const filtered = useMemo(() => {
    let list = posts;
    if (topic !== "ALL") list = list.filter((p) => p.topics.includes(topic));
    if (onlyHigh) list = list.filter((p) => p.impact_level === "HIGH");
    return compact ? list.slice(0, 6) : list;
  }, [posts, topic, onlyHigh, compact]);

  return (
    <section className="terminal-card rounded-xl p-4 flex flex-col h-full">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-400">
            <MessageSquareQuote className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-100">特朗普发言监控 (X / Truth Social)</h2>
            <p className="text-[11px] text-slate-400">原文实时抓取 + 金融主题打标 + 关联受冲击资产</p>
          </div>
        </div>
        {compact && onExpandAll && (
          <button
            onClick={onExpandAll}
            className="text-xs text-sky-400 hover:text-sky-300 font-medium"
          >
            查看全部 ({posts.length}) →
          </button>
        )}
      </div>

      {!compact && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {topics.map((t) => (
              <button
                key={t}
                onClick={() => setTopic(t)}
                className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
                  topic === t
                    ? "bg-rose-500/20 text-rose-200 border border-rose-500/40"
                    : "bg-slate-900/70 text-slate-400 border border-slate-800 hover:text-slate-200"
                }`}
              >
                {t === "ALL" ? "全部主题" : t}
              </button>
            ))}
          </div>
          <label className="inline-flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={onlyHigh}
              onChange={(e) => setOnlyHigh(e.target.checked)}
              className="rounded border-slate-600 bg-slate-900 text-rose-500"
            />
            仅看高冲击动态
          </label>
        </div>
      )}

      <div className="mt-3 space-y-2.5 flex-1">
        {filtered.map((post) => {
          const displayTitle = post.title_zh || post.title;
          const displayContent = post.content_zh || post.content;
          return (
          <article
            key={post.id}
            className="rounded-lg bg-slate-950/65 border border-slate-800/80 p-3 hover:border-slate-700 transition"
          >
            <div className="flex flex-wrap items-center justify-between gap-1.5 text-[11px]">
              <div className="flex flex-wrap items-center gap-1.5">
                <span
                  className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                    post.channel.includes("原文")
                      ? "bg-sky-500/15 text-sky-300 border border-sky-500/30"
                      : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {post.channel}
                </span>
                {post.impact_level === "HIGH" && (
                  <span className="inline-flex items-center gap-0.5 rounded bg-rose-500/15 border border-rose-500/35 px-1.5 py-0.5 text-[10px] font-semibold text-rose-300">
                    <Flame className="h-2.5 w-2.5" /> 高冲击
                  </span>
                )}
                {post.topics.map((tp) => (
                  <span key={tp} className="rounded bg-slate-800/80 px-1.5 py-0.5 text-[10px] text-slate-400">
                    {tp}
                  </span>
                ))}
              </div>
              <span className="font-mono text-slate-500" title={formatBeijingTime(post.published_at)}>
                {formatRelativeTime(post.published_at)}
              </span>
            </div>

            <a
              href={post.url}
              target="_blank"
              rel="noreferrer"
              className="mt-2 block text-xs sm:text-[13px] font-medium text-slate-100 hover:text-sky-300 leading-relaxed"
            >
              {displayTitle}
            </a>

            {showOriginal && post.title_zh && post.title_zh !== post.title && (
              <p className="mt-1 text-[11px] text-slate-500 leading-relaxed">{post.title}</p>
            )}

            {!compact && displayContent && displayContent !== displayTitle && (
              <p className="mt-1.5 text-xs text-slate-400 leading-relaxed line-clamp-3">
                {displayContent}
              </p>
            )}

            <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-1.5">
                {post.linked_assets.map((sym) => {
                  const q = quotesMap[sym];
                  return (
                    <span
                      key={sym}
                      className="inline-flex items-center gap-1 rounded bg-slate-900 border border-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300"
                    >
                      <span>{q ? q.name_cn : sym}</span>
                      {q && (
                        <span className={q.change_1d_pct >= 0 ? "text-emerald-400" : "text-rose-400"}>
                          {q.change_1d_pct >= 0 ? "+" : ""}
                          {q.change_1d_pct.toFixed(1)}%
                        </span>
                      )}
                    </span>
                  );
                })}
              </div>
              <a
                href={post.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-[11px] text-slate-500 hover:text-sky-400"
              >
                原帖 <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          </article>
        );
        })}
      </div>
    </section>
  );
}
