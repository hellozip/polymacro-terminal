"use client";

import { useState } from "react";
import { RefreshCw } from "lucide-react";
import type { TerminalSnapshot } from "@/lib/types";
import { buildNewsFeed, type NewsFeed } from "@/lib/newsRank";
import BreakingNewsBoard from "./BreakingNewsBoard";
import { formatBeijingTime } from "./formatters";

interface RefreshResponse {
  snapshot?: TerminalSnapshot;
  cached?: boolean;
  message?: string;
  error?: string;
}

export default function TerminalApp({ initialFeed }: { initialFeed: NewsFeed }) {
  const [feed, setFeed] = useState(initialFeed);
  const [refreshing, setRefreshing] = useState(false);
  const [notice, setNotice] = useState("");

  async function refresh() {
    setRefreshing(true);
    setNotice("");
    try {
      const response = await fetch("/api/refresh", { method: "POST" });
      const result: RefreshResponse = await response.json();
      if (!response.ok || !result.snapshot) {
        throw new Error(result.error || "暂时无法更新快讯");
      }
      setFeed(buildNewsFeed(result.snapshot));
      setNotice(result.cached ? (result.message || "已显示最新快讯") : "快讯已更新");
    } catch {
      setNotice("刷新失败，仍可查看当前快讯。");
    } finally {
      setRefreshing(false);
    }
  }

  return (
    <div className="terminal-grid-bg min-h-screen">
      <header className="border-b border-slate-800 bg-[#070b12]">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <span className="text-sm font-bold tracking-wide text-sky-300">POLYMACRO</span>
            <h1 className="text-xl font-bold text-white">重磅快讯</h1>
          </div>
          <div className="flex items-center gap-3">
            <time dateTime={feed.generatedAt} className="text-sm tabular-nums text-slate-400">
              更新于 {formatBeijingTime(feed.generatedAt)}
            </time>
            <button type="button" onClick={refresh} disabled={refreshing}
              className="inline-flex items-center gap-2 rounded-lg border border-sky-600/60 bg-sky-950 px-3 py-2 text-sm font-semibold text-sky-100 hover:bg-sky-900 disabled:opacity-60">
              <RefreshCw aria-hidden="true" className={refreshing ? "h-4 w-4 animate-spin" : "h-4 w-4"} />
              {refreshing ? "刷新中" : "刷新"}
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-5 sm:px-6">
        <p role="status" className={notice ? "mb-4 text-sm text-slate-300" : "sr-only"}>{notice}</p>
        <BreakingNewsBoard events={feed.events} />
      </main>
    </div>
  );
}
