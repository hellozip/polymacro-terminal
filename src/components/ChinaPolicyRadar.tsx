"use client";

import React, { useMemo, useState } from "react";
import { ExternalLink, Landmark } from "lucide-react";
import type { ChinaPolicy, CnInstitutionalBundle, MarketQuote } from "@/lib/types";
import { formatBeijingTime, formatRelativeTime } from "./formatters";

interface Props {
  policies: ChinaPolicy[];
  quotesMap: Record<string, MarketQuote>;
  cnInstitutional?: CnInstitutionalBundle;
  compact?: boolean;
  onExpandAll?: () => void;
}

export default function ChinaPolicyRadar({
  policies,
  quotesMap,
  cnInstitutional,
  compact = false,
  onExpandAll,
}: Props) {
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

  const cnBenchmarks = useMemo(() => {
    const wq = cnInstitutional?.enabled ? cnInstitutional.quotes : [];
    if (wq.length > 0) {
      const want = ["TL.CFE", "T.CFE", "000300.SH", "HSTECH.HI", "USDCNH.FX", "AU.SHF"];
      const map = new Map(wq.map((q) => [q.code, q]));
      const picked = want
        .map((c) => map.get(c))
        .filter((x): x is NonNullable<typeof x> => Boolean(x))
        .map((q) => ({
          symbol: q.code,
          name_cn: q.name_cn,
          price: q.price,
          change_1d_pct: q.change_1d_pct,
        }));
      if (picked.length >= 4) return picked;
    }
    return ["CNY=X", "KWEB", "FXI", "ASHR", "^HSI"]
      .map((s) => quotesMap[s])
      .filter(Boolean)
      .map((q) => ({
        symbol: q.symbol,
        name_cn: q.name_cn,
        price: q.price,
        change_1d_pct: q.change_1d_pct,
      }));
  }, [cnInstitutional, quotesMap]);

  const macroPills = useMemo(() => {
    if (!cnInstitutional?.enabled) return [];
    const pills: Array<{ label: string; value: string; tone?: "pos" | "neg" | "neutral" }> = [];
    const d = cnInstitutional.derived || {};
    const mMap = new Map(cnInstitutional.macro_anchors.map((m) => [m.key, m]));
    const cn10 = mMap.get("cn_10y");
    const us10 = mMap.get("us_10y");
    const pmi = mMap.get("cn_pmi");
    if (cn10) pills.push({ label: "中国10Y国债", value: `${cn10.value.toFixed(2)}%` });
    if (d.cn_us_10y_spread_bps !== undefined) {
      pills.push({
        label: "中美10Y利差",
        value: `${d.cn_us_10y_spread_bps > 0 ? "+" : ""}${d.cn_us_10y_spread_bps.toFixed(0)}bp`,
        tone: d.cn_us_10y_spread_bps < -200 ? "neg" : "neutral",
      });
    }
    if (d.cnh_cny_pips !== undefined) {
      pills.push({
        label: "离岸-在岸点差",
        value: `${d.cnh_cny_pips >= 0 ? "+" : ""}${d.cnh_cny_pips.toFixed(0)}点`,
      });
    }
    if (d.if_basis_pct !== undefined) {
      pills.push({
        label: "IF期现基差",
        value: `${d.if_basis_pct >= 0 ? "+" : ""}${d.if_basis_pct.toFixed(2)}%`,
        tone: d.if_basis_pct < -0.5 ? "neg" : "pos",
      });
    }
    if (pmi) {
      pills.push({
        label: "制造业PMI",
        value: pmi.value.toFixed(1),
        tone: pmi.value >= 50 ? "pos" : "neg",
      });
    }
    if (us10 && !compact) {
      pills.push({ label: "美债10Y", value: `${us10.value.toFixed(2)}%` });
    }
    return pills;
  }, [cnInstitutional, compact]);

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
        <div className={`mt-3 grid gap-2 ${compact ? "grid-cols-2 sm:grid-cols-3" : "grid-cols-2 sm:grid-cols-6"}`}>
          {cnBenchmarks.map((q) => (
            <div
              key={q.symbol}
              className="rounded-lg bg-slate-950/75 border border-slate-800/80 px-2.5 py-1.5 min-w-0"
            >
              <div className="text-[10px] text-slate-400 truncate">{q.name_cn}</div>
              <div className="mt-0.5 flex items-baseline justify-between gap-1">
                <span className="font-mono text-xs font-semibold text-slate-100 truncate">
                  {q.price >= 1000 ? q.price.toFixed(0) : q.price < 20 ? q.price.toFixed(4) : q.price.toFixed(2)}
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

      {/* CN-US Official Macro Anchors Strip */}
      {macroPills.length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 rounded-lg bg-slate-900/70 border border-slate-800/80 px-2.5 py-1.5 text-[11px]">
          {macroPills.map((p) => (
            <span key={p.label} className="inline-flex items-center gap-1 rounded bg-slate-950/80 border border-slate-800 px-2 py-0.5">
              <span className="text-slate-400">{p.label}</span>
              <span
                className={`font-mono font-semibold ${
                  p.tone === "pos"
                    ? "text-emerald-300"
                    : p.tone === "neg"
                    ? "text-amber-300"
                    : "text-slate-100"
                }`}
              >
                {p.value}
              </span>
            </span>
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
