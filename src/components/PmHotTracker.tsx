"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BellRing,
  CheckCircle2,
  ExternalLink,
  Flame,
  Radar,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import type { PmHotTrackedEvent, PmHotTracker } from "@/lib/types";
import { formatBeijingTime, formatUsdCompact } from "./formatters";

interface Props {
  tracker?: PmHotTracker;
  compact?: boolean;
  showOriginal?: boolean;
  onExpandAll?: () => void;
}

const FOCUS_STYLE: Record<PmHotTrackedEvent["focus_key"], string> = {
  us_iran: "bg-rose-500/20 text-rose-300 border-rose-500/40",
  geopolitics: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  tech: "bg-sky-500/20 text-sky-300 border-sky-500/40",
};

function ProbSparkline({
  points,
  alert,
  up,
}: {
  points: Array<{ ts: string; prob: number }>;
  alert: boolean;
  up: boolean;
}) {
  if (!points || points.length < 2) return null;
  const vals = points.map((p) => p.prob);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const range = Math.max(max - min, 2);
  const w = 88;
  const h = 26;
  const pts = vals
    .map((v, i) => {
      const x = (i / (vals.length - 1)) * w;
      const y = h - ((v - min) / range) * (h - 4) - 2;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const stroke = alert ? "#fb7185" : up ? "#34d399" : "#38bdf8";

  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="overflow-visible shrink-0">
      <polyline
        fill="none"
        stroke={stroke}
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={pts}
      />
      <circle
        cx={w}
        cy={Number(pts.split(" ").pop()?.split(",")[1] || h / 2)}
        r="2.4"
        fill={stroke}
      />
    </svg>
  );
}

export default function PmHotTrackerPanel({
  tracker,
  compact = false,
  showOriginal = false,
  onExpandAll,
}: Props) {
  const [focusFilter, setFocusFilter] = useState<"ALL" | "us_iran" | "geopolitics" | "tech">("ALL");

  const items = useMemo(() => {
    const list = tracker?.top5 ?? [];
    if (focusFilter === "ALL") return list;
    return list.filter((it) => it.focus_key === focusFilter);
  }, [tracker, focusFilter]);

  if (!tracker || tracker.top5.length === 0) {
    return (
      <section className="terminal-card rounded-xl p-4">
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <Radar className="h-4 w-4 text-amber-400" />
          Polymarket 热点 Top 5 追踪（地缘 / 美伊 / 科技）暂无数据，请点击右上角「实时刷新全站」采集。
        </div>
      </section>
    );
  }

  const s = tracker.summary;

  return (
    <section className="space-y-3.5">
      {/* Header + Alert Strip */}
      <div className="terminal-card rounded-xl p-4 sm:p-5 border-amber-500/25">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-3">
            <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-amber-500/15 border border-amber-500/35 text-amber-400">
              <BellRing className={`h-5 w-5 ${s.alert_count > 0 ? "animate-pulse text-rose-400" : ""}`} />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-sm sm:text-base font-bold tracking-tight text-slate-50">
                  Polymarket 热点 Top 5 追踪 · 地缘 / 美伊 / 科技
                </h2>
                {s.alert_count > 0 ? (
                  <span className="inline-flex items-center gap-1 rounded bg-rose-500/20 border border-rose-500/45 px-2 py-0.5 text-[11px] font-semibold text-rose-300">
                    <Flame className="h-3 w-3 animate-pulse" />
                    {s.alert_count} 项异常波动提醒
                  </span>
                ) : s.watch_count > 0 ? (
                  <span className="rounded bg-amber-500/15 border border-amber-500/35 px-2 py-0.5 text-[11px] font-medium text-amber-300">
                    {s.watch_count} 项波动观察
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 border border-emerald-500/35 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                    <CheckCircle2 className="h-3 w-3" />
                    盘口平稳
                  </span>
                )}
                <span className="font-mono text-[10px] text-slate-500">
                  更新 {formatBeijingTime(tracker.updated_at)}
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                限定美伊冲突、全球地缘与前沿科技 Top 5 热门预测合约，每 10 分钟记录概率轨迹，自动监测 1h 急刺（≥3pp）、24h 大幅重定价（≥10pp）与 50% 共识反转
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {!compact && (
              <div className="flex items-center gap-1 rounded-lg bg-slate-950 border border-slate-800 p-0.5 text-[11px]">
                {(
                  [
                    ["ALL", `全部 Top ${s.tracked_count}`],
                    ["us_iran", `美伊 (${s.breakdown.us_iran})`],
                    ["geopolitics", `地缘 (${s.breakdown.geopolitics})`],
                    ["tech", `科技 (${s.breakdown.tech})`],
                  ] as const
                ).map(([k, lbl]) => (
                  <button
                    key={k}
                    onClick={() => setFocusFilter(k)}
                    className={`rounded-md px-2.5 py-1 font-medium transition ${
                      focusFilter === k
                        ? "bg-amber-500/20 text-amber-200 border border-amber-500/40"
                        : "text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            )}

            {compact && onExpandAll && (
              <button
                onClick={onExpandAll}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/20 transition"
              >
                展开 Top 5 异动详情
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>

        {/* Active Anomaly Alert Banner */}
        {tracker.alerts.length > 0 && (
          <div className="mt-3.5 space-y-1.5">
            {tracker.alerts.slice(0, compact ? 3 : 5).map((al) => {
              const isAlert = al.severity === "ALERT";
              return (
                <a
                  key={`${al.event_id}-${al.ts}`}
                  href={al.url}
                  target="_blank"
                  rel="noreferrer"
                  className={`flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs transition ${
                    isAlert
                      ? "bg-rose-950/35 border-rose-500/45 hover:border-rose-400"
                      : "bg-amber-950/25 border-amber-500/35 hover:border-amber-400"
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-2 min-w-0">
                    <span
                      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-bold shrink-0 ${
                        isAlert ? "bg-rose-500 text-white" : "bg-amber-500/90 text-slate-950"
                      }`}
                    >
                      <AlertTriangle className="h-3 w-3" />
                      {isAlert ? "异动警报" : "波动观察"}
                    </span>
                    <span
                      className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold shrink-0 ${
                        FOCUS_STYLE[al.focus_key]
                      }`}
                    >
                      {al.focus_cn}
                    </span>
                    <span className="font-semibold text-slate-100 truncate">{al.title_zh}</span>
                    <span className="text-[11px] text-slate-400 truncate">({al.lead_label_zh})</span>
                  </div>
                  <div className="flex items-center gap-2.5 font-mono text-[11px] shrink-0">
                    <span className="font-bold text-slate-50">YES {al.yes_prob.toFixed(1)}%</span>
                    <span className={isAlert ? "text-rose-300 font-semibold" : "text-amber-300"}>
                      {al.reason}
                    </span>
                    <ExternalLink className="h-3 w-3 text-slate-400" />
                  </div>
                </a>
              );
            })}
          </div>
        )}

        {/* Top 5 Cards Grid */}
        <div
          className={`mt-4 grid gap-3 ${
            compact
              ? "grid-cols-1 md:grid-cols-2 xl:grid-cols-5"
              : "grid-cols-1 lg:grid-cols-2 xl:grid-cols-3"
          }`}
        >
          {items.map((ev) => {
            const lead = ev.lead_market;
            const isAlert = ev.anomaly_level === "ALERT";
            const isWatch = ev.anomaly_level === "WATCH";
            const chg24Up = lead.change_24h_pp >= 0;

            return (
              <div
                key={ev.event_id}
                className={`rounded-xl border p-3.5 flex flex-col justify-between gap-2.5 transition ${
                  isAlert
                    ? "bg-rose-950/15 border-rose-500/45 hover:border-rose-400"
                    : isWatch
                    ? "bg-amber-950/10 border-amber-500/35 hover:border-amber-400"
                    : "bg-slate-950/75 border-slate-800/90 hover:border-slate-700"
                }`}
              >
                <div>
                  {/* Top Badges */}
                  <div className="flex items-center justify-between gap-1.5">
                    <div className="flex items-center gap-1.5">
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-200">
                        #{ev.rank}
                      </span>
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                          FOCUS_STYLE[ev.focus_key]
                        }`}
                      >
                        {ev.focus_cn}
                      </span>
                      {isAlert && (
                        <span className="rounded bg-rose-500/20 border border-rose-500/40 px-1.5 py-0.5 text-[10px] font-bold text-rose-300">
                          异动提醒
                        </span>
                      )}
                      {isWatch && (
                        <span className="rounded bg-amber-500/20 border border-amber-500/40 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                          观察
                        </span>
                      )}
                    </div>
                    <a
                      href={ev.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-slate-500 hover:text-sky-400 shrink-0"
                      title="在 Polymarket 查看盘口"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  </div>

                  {/* Title */}
                  <a
                    href={ev.url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-2 block text-xs sm:text-[13px] font-semibold text-slate-100 hover:text-sky-300 leading-snug"
                  >
                    {ev.title_zh}
                  </a>
                  {showOriginal && ev.title_zh !== ev.title && (
                    <div className="mt-0.5 text-[10px] text-slate-500 leading-snug">{ev.title}</div>
                  )}

                  {/* Lead Market Prob + Sparkline */}
                  <div className="mt-2.5 flex items-end justify-between gap-2 rounded-lg bg-slate-900/75 border border-slate-800/80 px-2.5 py-2">
                    <div className="min-w-0">
                      <div className="text-[10px] text-slate-400 truncate" title={lead.label_zh}>
                        主盘口：{lead.label_zh}
                      </div>
                      <div className="mt-0.5 flex items-baseline gap-2">
                        <span className="font-mono text-lg font-bold text-slate-50">
                          {lead.yes_prob.toFixed(1)}%
                        </span>
                        <span
                          className={`inline-flex items-center gap-0.5 font-mono text-[11px] font-semibold ${
                            chg24Up ? "text-emerald-400" : "text-rose-400"
                          }`}
                        >
                          {chg24Up ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
                          24h {chg24Up ? "+" : ""}
                          {lead.change_24h_pp.toFixed(1)}pp
                        </span>
                      </div>
                    </div>
                    <ProbSparkline points={ev.sparkline} alert={isAlert} up={chg24Up} />
                  </div>

                  {/* Anomaly Reason Box */}
                  {ev.anomaly_reasons.length > 0 && (
                    <div
                      className={`mt-2 rounded-md px-2 py-1 text-[10px] font-medium ${
                        isAlert
                          ? "bg-rose-500/15 text-rose-200 border border-rose-500/30"
                          : "bg-amber-500/15 text-amber-200 border border-amber-500/30"
                      }`}
                    >
                      {ev.anomaly_reasons.join(" · ")}
                    </div>
                  )}

                  {/* Sub-markets list in full view */}
                  {!compact && ev.sub_markets.length > 1 && (
                    <div className="mt-2.5 space-y-1 border-t border-slate-800/70 pt-2">
                      {ev.sub_markets.map((sm) => (
                        <div key={sm.id || sm.label} className="flex items-center justify-between text-[11px]">
                          <span className="text-slate-400 truncate pr-2">{sm.label_zh}</span>
                          <span className="font-mono text-slate-200 shrink-0">
                            {sm.yes_prob.toFixed(1)}%
                            {Math.abs(sm.change_24h_pp) >= 0.5 && (
                              <span
                                className={`ml-1.5 text-[10px] ${
                                  sm.change_24h_pp >= 0 ? "text-emerald-400" : "text-rose-400"
                                }`}
                              >
                                ({sm.change_24h_pp >= 0 ? "+" : ""}
                                {sm.change_24h_pp.toFixed(1)})
                              </span>
                            )}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Footer metrics */}
                <div className="flex flex-wrap items-center justify-between gap-1.5 pt-2 border-t border-slate-800/70 font-mono text-[10px] text-slate-500">
                  <span>24h成交 {formatUsdCompact(ev.volume_24h)}</span>
                  <span>
                    1h{" "}
                    <b
                      className={
                        Math.abs(lead.change_1h_pp) >= 1.5
                          ? lead.change_1h_pp >= 0
                            ? "text-emerald-400"
                            : "text-rose-400"
                          : "text-slate-400"
                      }
                    >
                      {lead.change_1h_pp >= 0 ? "+" : ""}
                      {lead.change_1h_pp.toFixed(1)}pp
                    </b>
                  </span>
                  <span>轨迹 {ev.tracked_points}点</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
