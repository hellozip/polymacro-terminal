"use client";

import React, { useMemo, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ExternalLink,
  Layers,
  Moon,
  RefreshCw,
  Search,
  ShieldAlert,
  Sun,
} from "lucide-react";
import type {
  BriefingHotspot,
  BriefingIssue,
  DailyBriefingsBundle,
  SourceHealth,
} from "@/lib/types";
import { formatBeijingTime } from "./formatters";

interface Props {
  briefings: DailyBriefingsBundle | null;
  sourcesHealth?: SourceHealth[];
  onUpdateBriefings: (next: DailyBriefingsBundle) => void;
}

const QUADRANTS = ["全部象限", "地缘", "原油", "宏观", "AI", "大宗商品"] as const;

export default function DailyBriefings({
  briefings,
  sourcesHealth = [],
  onUpdateBriefings,
}: Props) {
  const [subView, setSubView] = useState<"archive" | "sources">("archive");
  const [paperMode, setPaperMode] = useState<boolean>(true);
  const [quadrant, setQuadrant] = useState<string>("全部象限");
  const [query, setQuery] = useState<string>("");
  const [selectedRef, setSelectedRef] = useState<{ issue: BriefingIssue; hotspot: BriefingHotspot } | null>(null);
  const [rebuilding, setRebuilding] = useState<boolean>(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const handleRebuild = async () => {
    if (rebuilding) return;
    setRebuilding(true);
    setNotice(null);
    setErr(null);
    try {
      const res = await fetch("/api/briefings", { method: "POST" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "生成简报失败");
      if (data.briefings) {
        onUpdateBriefings(data.briefings as DailyBriefingsBundle);
        setSelectedRef(null);
      }
      if (data.message) {
        setNotice(String(data.message));
        setTimeout(() => setNotice(null), 5000);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "生成简报失败");
    } finally {
      setRebuilding(false);
    }
  };

  const filteredIssues = useMemo(() => {
    if (!briefings) return [];
    const q = query.trim().toLowerCase();
    return briefings.issues
      .map((iss) => {
        const hs = iss.hotspots.filter((h) => {
          if (quadrant !== "全部象限") {
            const matchQ =
              h.quadrant === quadrant ||
              h.secondary_quadrant === quadrant ||
              h.domain_label.includes(quadrant);
            if (!matchQ) return false;
          }
          if (q) {
            const hay = `${h.headline} ${h.summary} ${h.domain_label} ${h.fact_chips.join(" ")} ${h.sections.auditable_sources.map((s) => s.source + " " + s.title).join(" ")}`.toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        });
        return { ...iss, hotspots: hs };
      })
      .filter((iss) => iss.hotspots.length > 0);
  }, [briefings, quadrant, query]);

  if (!briefings) {
    return (
      <section className="terminal-card rounded-xl p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#b84c27]/20 border border-[#b84c27]/40 text-[#e07a5f]">
            <BookOpen className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-100">多源交叉深度简报尚未生成</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              点击生成按钮，将基于当前全站 9 路实时情报自动聚类并输出 7 段式交叉深度简报。
            </p>
          </div>
        </div>
        <button
          onClick={handleRebuild}
          disabled={rebuilding}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[#b84c27] hover:bg-[#c95730] px-4 py-2 text-xs font-semibold text-white transition disabled:opacity-60"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${rebuilding ? "animate-spin" : ""}`} />
          立即生成今日深度简报
        </button>
      </section>
    );
  }

  // Scoped styling tokens for Paper Editorial vs Dark Terminal mode
  const bodyBg = paperMode
    ? "bg-[#f6f4ef] text-[#1c1b18]"
    : "bg-[#0b111d] text-slate-100";
  const cardCls = paperMode
    ? "bg-white border-[#e5e0d6] hover:border-[#b84c27]/50 text-[#1c1b18] shadow-sm"
    : "bg-slate-950/85 border-slate-800 hover:border-[#c95730]/50 text-slate-100";
  const mutedText = paperMode ? "text-[#5c5850]" : "text-slate-400";
  const subtleText = paperMode ? "text-[#7a756c]" : "text-slate-500";
  const chipCls = paperMode
    ? "bg-[#f1eee7] text-[#3a3731] border-[#e2ddd3]"
    : "bg-slate-900 text-slate-300 border-slate-800";
  const dividerCls = paperMode ? "border-[#1c1b18]/80" : "border-slate-700";

  return (
    <section className="rounded-2xl overflow-hidden border border-slate-800/90 shadow-xl">
      {/* Authoritative Editorial Dark Hero (FT / Macro-Briefings Aesthetic) */}
      <div className="bg-[#151c27] text-white px-5 sm:px-8 py-6 sm:py-7 border-b-[3px] border-[#b84c27]">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="max-w-3xl">
            <div className="font-mono text-[11px] font-semibold tracking-[0.14em] text-[#d69e63] uppercase">
              MACRO · GEOPOLITICS · AI · COMMODITIES // DAILY BRIEFING
            </div>
            <h2 className="mt-2 text-xl sm:text-2xl font-bold tracking-tight text-white">
              宏观 · 地缘 · AI · 大宗商品 多源交叉深度简报
            </h2>
            <p className="mt-2 text-xs sm:text-[13px] leading-relaxed text-slate-300">
              每日自动聚合站内多源情报中被多家外媒、官方政策、预测市场与硬行情交叉覆盖的 2–3 个核心热点，按五层信源体系输出「事实基线 → 市场共识 → 核心分歧 → 量化依据 → 支撑与反证 → 推演路径 → 可审计来源」7 段式情报简报。
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-2 text-[11px] font-mono">
              <span className="rounded-md bg-white/5 border border-white/15 px-2.5 py-1 text-slate-200">
                {briefings.stats.issue_count} 期日更归档
              </span>
              <span className="rounded-md bg-white/5 border border-white/15 px-2.5 py-1 text-slate-200">
                {briefings.stats.hotspot_count} 篇交叉热点深研
              </span>
              <span className="rounded-md bg-white/5 border border-white/15 px-2.5 py-1 text-slate-200">
                {briefings.stats.source_layers_count} 层 / {briefings.stats.source_groups_count} 组信源矩阵
              </span>
              <span className="text-slate-400 ml-1">
                更新于 {formatBeijingTime(briefings.updated_at)}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              onClick={() => {
                setSubView("archive");
                setSelectedRef(null);
              }}
              className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                subView === "archive"
                  ? "bg-[#b84c27] text-white shadow"
                  : "bg-white/5 border border-white/15 text-slate-300 hover:bg-white/10"
              }`}
            >
              每日简报归档
            </button>
            <button
              onClick={() => {
                setSubView("sources");
                setSelectedRef(null);
              }}
              className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                subView === "sources"
                  ? "bg-[#b84c27] text-white shadow"
                  : "bg-white/5 border border-white/15 text-slate-300 hover:bg-white/10"
              }`}
            >
              五层信源与立场库
            </button>
            <button
              onClick={() => setPaperMode((v) => !v)}
              className="inline-flex items-center gap-1 rounded-full bg-white/5 border border-white/15 px-3 py-1.5 text-xs text-slate-300 hover:bg-white/10 transition"
              title="切换研报纸质浅色阅读面或暗色终端阅读面"
            >
              {paperMode ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
              {paperMode ? "暗色模式" : "纸质研报"}
            </button>
            <button
              onClick={handleRebuild}
              disabled={rebuilding}
              className="inline-flex items-center gap-1 rounded-full bg-white/10 border border-white/20 px-3 py-1.5 text-xs font-medium text-slate-100 hover:bg-white/15 transition disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${rebuilding ? "animate-spin" : ""}`} />
              {rebuilding ? "聚类中..." : "更新简报"}
            </button>
          </div>
        </div>

        {notice && (
          <div className="mt-3 rounded-lg bg-emerald-500/15 border border-emerald-400/35 px-3 py-1.5 text-xs text-emerald-200">
            {notice}
          </div>
        )}
        {err && (
          <div className="mt-3 rounded-lg bg-rose-500/15 border border-rose-400/35 px-3 py-1.5 text-xs text-rose-200">
            {err}
          </div>
        )}
      </div>

      {/* Main Editorial Reading Surface */}
      <div className={`${bodyBg} px-5 sm:px-8 py-6 transition-colors`}>
        {/* SUB-VIEW 1: DAILY BRIEFING ARCHIVE */}
        {subView === "archive" && !selectedRef && (
          <div className="space-y-6">
            {/* Quadrant Filters & Search */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {QUADRANTS.map((q) => {
                  const active = quadrant === q;
                  return (
                    <button
                      key={q}
                      onClick={() => setQuadrant(q)}
                      className={`rounded-full px-3.5 py-1 text-xs font-semibold transition ${
                        active
                          ? paperMode
                            ? "bg-[#1c1b18] text-white"
                            : "bg-[#b84c27] text-white"
                          : paperMode
                          ? "bg-[#ebe7de] text-[#4c4840] hover:bg-[#e1dcd0]"
                          : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200"
                      }`}
                    >
                      {q}
                    </button>
                  );
                })}
              </div>

              <div className="relative w-full sm:w-64">
                <Search
                  className={`pointer-events-none absolute left-3 top-2 h-3.5 w-3.5 ${subtleText}`}
                />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="搜索标题、关键词、机构..."
                  className={`w-full rounded-full border pl-8 pr-3.5 py-1.5 text-xs focus:outline-none ${
                    paperMode
                      ? "bg-white border-[#dcd6ca] text-[#1c1b18] placeholder:text-[#8e887d] focus:border-[#b84c27]"
                      : "bg-slate-950 border-slate-800 text-slate-200 placeholder:text-slate-500 focus:border-[#b84c27]"
                  }`}
                />
              </div>
            </div>

            {/* Chronological Issue Stream */}
            {filteredIssues.length === 0 ? (
              <div className={`rounded-xl border p-10 text-center text-sm ${cardCls}`}>
                当前筛选条件下暂无匹配的交叉热点简报，请切换象限或清空搜索词。
              </div>
            ) : (
              <div className="space-y-8">
                {filteredIssues.map((iss) => (
                  <div key={iss.date} className="space-y-4">
                    {/* Issue Header Line */}
                    <div
                      className={`flex flex-col sm:flex-row sm:items-baseline justify-between gap-2 pb-2.5 border-b-2 ${dividerCls}`}
                    >
                      <div className="flex flex-wrap items-center gap-2.5">
                        <span className="font-mono text-lg font-extrabold tracking-tight">
                          {iss.date}
                        </span>
                        <span className="rounded bg-[#b84c27] px-2 py-0.5 font-mono text-[11px] font-bold text-white">
                          {iss.issue_label}
                        </span>
                        <span className={`text-xs sm:text-[13px] ${mutedText}`}>
                          {iss.daily_thesis}
                        </span>
                      </div>
                      <button
                        onClick={() =>
                          iss.hotspots[0] && setSelectedRef({ issue: iss, hotspot: iss.hotspots[0] })
                        }
                        className="shrink-0 text-xs font-semibold text-[#b84c27] hover:underline inline-flex items-center gap-1"
                      >
                        阅读本期 7 段式深研
                        <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    {/* 2-Column Editorial Hotspot Cards */}
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                      {iss.hotspots.map((h) => (
                        <article
                          key={h.id}
                          onClick={() => setSelectedRef({ issue: iss, hotspot: h })}
                          className={`cursor-pointer rounded-xl border p-5 flex flex-col justify-between gap-4 transition ${cardCls}`}
                        >
                          <div>
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-xs font-bold text-[#b84c27]">
                                {h.index_label}
                              </span>
                              <span
                                className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${chipCls}`}
                              >
                                {h.domain_label} · {h.cross_source_count}源交叉
                              </span>
                            </div>

                            <h3 className="mt-2.5 text-base sm:text-[17px] font-bold leading-snug">
                              {h.headline}
                            </h3>

                            <p className={`mt-2 text-xs sm:text-[13px] leading-relaxed ${mutedText}`}>
                              {h.summary}
                            </p>

                            {/* Hard-Number Fact Chips */}
                            {h.fact_chips.length > 0 && (
                              <div className="mt-3.5 flex flex-wrap gap-1.5">
                                {h.fact_chips.map((chip) => (
                                  <span
                                    key={chip}
                                    className={`rounded-md border px-2 py-1 font-mono text-[11px] font-semibold ${chipCls}`}
                                  >
                                    {chip}
                                  </span>
                                ))}
                              </div>
                            )}
                          </div>

                          <div
                            className={`flex items-center justify-between pt-3 border-t text-xs ${
                              paperMode ? "border-[#eeeae1]" : "border-slate-800/80"
                            }`}
                          >
                            <span className={subtleText}>
                              交叉细读 {h.cross_source_count}+ 信源
                            </span>
                            <span className="font-semibold text-[#b84c27] inline-flex items-center gap-1">
                              进入 7 段式深研
                              <ArrowRight className="h-3.5 w-3.5" />
                            </span>
                          </div>
                        </article>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* SUB-VIEW 1B: 7-SECTION DEEP DIVE REPORT */}
        {subView === "archive" && selectedRef && (
          <div className="space-y-5">
            {/* Back bar + sibling hotspot switcher */}
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-current/15">
              <button
                onClick={() => setSelectedRef(null)}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#b84c27] hover:underline"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                返回每日简报归档
              </button>

              <div className="flex flex-wrap items-center gap-1.5">
                {selectedRef.issue.hotspots.map((sib) => {
                  const active = sib.id === selectedRef.hotspot.id;
                  return (
                    <button
                      key={sib.id}
                      onClick={() => setSelectedRef({ issue: selectedRef.issue, hotspot: sib })}
                      className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                        active
                          ? "bg-[#b84c27] text-white"
                          : paperMode
                          ? "bg-[#ebe7de] text-[#4c4840] hover:bg-[#e1dcd0]"
                          : "bg-slate-900 text-slate-400 border border-slate-800"
                      }`}
                    >
                      {sib.index_label} · {sib.domain_label}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Deep-Dive Article Header */}
            <div className={`rounded-xl border p-5 sm:p-6 ${cardCls}`}>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded bg-[#b84c27] px-2 py-0.5 font-mono font-bold text-white">
                  {selectedRef.issue.date} · {selectedRef.issue.issue_label}
                </span>
                <span className="font-mono font-bold text-[#b84c27]">
                  {selectedRef.hotspot.index_label}
                </span>
                <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${chipCls}`}>
                  {selectedRef.hotspot.domain_label} · {selectedRef.hotspot.cross_source_count}源交叉
                </span>
              </div>
              <h3 className="mt-3 text-xl sm:text-2xl font-bold leading-snug">
                {selectedRef.hotspot.headline}
              </h3>
              <p className={`mt-2 text-sm leading-relaxed ${mutedText}`}>
                {selectedRef.hotspot.summary}
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                {selectedRef.hotspot.fact_chips.map((chip) => (
                  <span
                    key={chip}
                    className={`rounded-md border px-2.5 py-1 font-mono text-xs font-semibold ${chipCls}`}
                  >
                    {chip}
                  </span>
                ))}
              </div>
            </div>

            {/* Section 1: 事实基线 */}
            <div className={`rounded-xl border p-5 ${cardCls}`}>
              <h4 className="text-xs font-bold tracking-wide text-[#b84c27] uppercase">
                01 · 事实基线（实时报价与一手动态）
              </h4>
              <ul className={`mt-3 space-y-2 text-xs sm:text-[13px] leading-relaxed list-disc pl-5 ${mutedText}`}>
                {selectedRef.hotspot.sections.facts_baseline.map((line, i) => (
                  <li key={i}>{line}</li>
                ))}
              </ul>
            </div>

            {/* Section 2 & 3: 市场共识 vs 核心分歧 */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className={`rounded-xl border p-5 ${cardCls}`}>
                <h4 className="text-xs font-bold tracking-wide text-emerald-600 dark:text-emerald-400 uppercase">
                  02 · 市场共识
                </h4>
                <p className={`mt-2.5 text-xs sm:text-[13px] leading-relaxed ${mutedText}`}>
                  {selectedRef.hotspot.sections.consensus}
                </p>
              </div>
              <div
                className={`rounded-xl border p-5 ${
                  paperMode
                    ? "bg-[#fff8f5] border-[#e8c6b8] text-[#1c1b18]"
                    : "bg-[#b84c27]/10 border-[#b84c27]/40 text-slate-100"
                }`}
              >
                <h4 className="text-xs font-bold tracking-wide text-[#b84c27] uppercase">
                  03 · 核心分歧（潜在套利与重定价来源）
                </h4>
                <p className={`mt-2.5 text-xs sm:text-[13px] leading-relaxed ${mutedText}`}>
                  {selectedRef.hotspot.sections.divergence}
                </p>
              </div>
            </div>

            {/* Section 4: 量化依据 */}
            <div className={`rounded-xl border p-5 ${cardCls}`}>
              <h4 className="text-xs font-bold tracking-wide text-[#b84c27] uppercase">
                04 · 量化依据与跨市场定价口径
              </h4>
              <div className="mt-3 space-y-2">
                {selectedRef.hotspot.sections.quant_evidence.map((ev, i) => (
                  <div
                    key={i}
                    className={`rounded-lg border px-3 py-2 font-mono text-xs leading-relaxed ${chipCls}`}
                  >
                    {ev}
                  </div>
                ))}
              </div>
            </div>

            {/* Section 5: 支撑与反证 */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className={`rounded-xl border p-5 ${cardCls}`}>
                <h4 className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-600">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  05A · 支撑与强化指标
                </h4>
                <ul className={`mt-2.5 space-y-1.5 text-xs leading-relaxed list-disc pl-4 ${mutedText}`}>
                  {selectedRef.hotspot.sections.support_indicators.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </div>
              <div className={`rounded-xl border p-5 ${cardCls}`}>
                <h4 className="inline-flex items-center gap-1.5 text-xs font-bold text-rose-600">
                  <ShieldAlert className="h-3.5 w-3.5" />
                  05B · 反证与证伪红线
                </h4>
                <ul className={`mt-2.5 space-y-1.5 text-xs leading-relaxed list-disc pl-4 ${mutedText}`}>
                  {selectedRef.hotspot.sections.falsify_indicators.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Section 6: 推演路径 */}
            <div className={`rounded-xl border p-5 ${cardCls}`}>
              <h4 className="text-xs font-bold tracking-wide text-[#b84c27] uppercase">
                06 · 三情景推演路径与资产映射
              </h4>
              <div className="mt-3 grid grid-cols-1 md:grid-cols-3 gap-3">
                {selectedRef.hotspot.sections.scenarios.map((sc) => (
                  <div key={sc.name} className={`rounded-lg border p-3.5 ${chipCls}`}>
                    <div className="text-xs font-bold">{sc.name}</div>
                    <p className={`mt-1.5 text-[11px] leading-relaxed ${mutedText}`}>{sc.desc}</p>
                    <div className="mt-2 pt-2 border-t border-current/10 font-mono text-[10px] font-semibold text-[#b84c27]">
                      联动标的：{sc.assets}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Section 7: 可审计来源 */}
            <div className={`rounded-xl border p-5 ${cardCls}`}>
              <h4 className="text-xs font-bold tracking-wide text-[#b84c27] uppercase">
                07 · 可审计原始信源（含层级与立场标注）
              </h4>
              <div className="mt-3 divide-y divide-current/10">
                {selectedRef.hotspot.sections.auditable_sources.map((src, i) => (
                  <a
                    key={i}
                    href={src.url || undefined}
                    target="_blank"
                    rel="noreferrer"
                    className="py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 group"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className="rounded bg-[#b84c27]/15 text-[#b84c27] px-1.5 py-0.5 font-mono font-bold">
                          {src.layer}
                        </span>
                        <span className="font-semibold">{src.source}</span>
                        <span className={subtleText}>· 立场：{src.stance}</span>
                      </div>
                      <div className="mt-1 text-xs sm:text-[13px] font-medium group-hover:text-[#b84c27] transition">
                        {src.title}
                      </div>
                    </div>
                    <div className={`flex items-center gap-1.5 font-mono text-[10px] shrink-0 ${subtleText}`}>
                      <span>{formatBeijingTime(src.published_at)}</span>
                      <ExternalLink className="h-3.5 w-3.5" />
                    </div>
                  </a>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* SUB-VIEW 2: 5-LAYER SOURCE & STANCE LIBRARY */}
        {subView === "sources" && (
          <div className="space-y-5">
            <div className={`rounded-xl border p-5 ${cardCls}`}>
              <div className="flex items-center gap-2 text-sm font-bold">
                <Layers className="h-4 w-4 text-[#b84c27]" />
                五层信源交叉验证方法论与立场透明规则
              </div>
              <p className={`mt-2 text-xs sm:text-[13px] leading-relaxed ${mutedText}`}>
                本简报严格遵循「L1 定分析骨架 → L2 锁事实与报价基线 → L3 采当事方与官方原声（强制标注立场）→ L4 读预测市场与衍生品真金白银概率 → L5 用全球与境内硬行情证伪叙事」。当不同信源立场或数字冲突时，并列呈现而不强行揉合成单一观点。
              </p>

              {sourcesHealth.length > 0 && (
                <div className="mt-3.5 flex flex-wrap gap-2">
                  {sourcesHealth.map((sh) => (
                    <span
                      key={sh.source}
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] ${chipCls}`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          sh.ok ? "bg-emerald-500" : "bg-rose-500"
                        }`}
                      />
                      {sh.source} ({sh.count})
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-3.5">
              {briefings.source_layers.map((layer) => (
                <div key={layer.layer} className={`rounded-xl border p-5 ${cardCls}`}>
                  <div className="flex flex-wrap items-center gap-2.5 pb-3 border-b border-current/10">
                    <span className="rounded bg-[#b84c27] px-2 py-0.5 font-mono text-xs font-bold text-white">
                      {layer.layer}
                    </span>
                    <h3 className="text-sm sm:text-base font-bold">{layer.layer_name}</h3>
                    <span className={`text-xs ${mutedText}`}>— {layer.role}</span>
                  </div>

                  <div className="mt-3.5 grid grid-cols-1 md:grid-cols-2 gap-3">
                    {layer.sources.map((src) => (
                      <div key={src.name} className={`rounded-lg border p-3.5 ${chipCls}`}>
                        <div className="text-xs sm:text-[13px] font-bold">{src.name}</div>
                        <div className={`mt-1.5 text-[11px] leading-relaxed ${mutedText}`}>
                          <b>覆盖：</b>
                          {src.coverage}
                        </div>
                        <div className={`mt-1 text-[11px] leading-relaxed ${mutedText}`}>
                          <b>视角/立场：</b>
                          {src.stance}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
