import type { ChinaPolicy, TerminalSnapshot, TrumpPost, WesternNewsItem } from "./types";

export interface TickerNews {
  id: string;
  kind: "western" | "trump" | "china";
  source: string;
  category: string;
  title: string;
  titleOriginal?: string;
  summary?: string;
  summaryOriginal?: string;
  impactLevel: "HIGH" | "MEDIUM" | "LOW";
  url: string;
  published_at: string;
  score: number;
  assets: string[];
}

interface Rule {
  category: string;
  weight: number;
  re: RegExp;
}

// 事件类型 -> 对股价的直接冲击权重（取最高权重 + 其余命中的 0.4 倍加成）
const RULES: Rule[] = [
  { category: "财报/业绩", weight: 9, re: /财报|业绩|盈利预警|盈利警告|营收|指引|earnings|guidance|profit warning|revenue forecast/i },
  { category: "地缘冲突", weight: 9, re: /战争|冲突|击落|袭击|空袭|导弹|停火|霍尔木兹|封锁|入侵|伊朗|iran|airstrike|missile|ceasefire|blockade|shot down/i },
  { category: "货币政策", weight: 9, re: /加息|降息|降准|利率决议|议息|美联储|鲍威尔|央行|fomc|powell|rate cut|rate hike|fed holds|fed cuts|fed raises|pboc|ecb|boj/i },
  { category: "关税/制裁", weight: 8, re: /关税|制裁|出口管制|禁令|实体清单|tariff|sanction|export control|export ban|blacklist/i },
  { category: "并购/违约", weight: 8, re: /并购|收购|合并|要约|破产|违约|退市|merger|acquisition|acquire|takeover|bankrupt|default|delist/i },
  { category: "监管/诉讼", weight: 7, re: /证监会|反垄断|调查|罚款|处罚|起诉|诉讼|禁售|sec |antitrust|probe|fine[sd]?\b|lawsuit|sues|indict/i },
  { category: "大涨大跌", weight: 7, re: /暴跌|暴涨|崩盘|跳水|飙升|大跌|大涨|熔断|plunge|surge|soar|tumble|crash|rout|rall(y|ies)|sell-?off/i },
  { category: "巨头动态", weight: 6, re: /英伟达|苹果|特斯拉|微软|谷歌|亚马逊|台积电|三星|腾讯|阿里|比亚迪|openai|nvidia|apple|tesla|microsoft|alphabet|google|amazon|meta\b|tsmc|samsung|比特币|bitcoin/i },
  { category: "政策催化", weight: 5, re: /国务院|刺激|救市|印花税|注册制|降费|减税|stimulus|bailout|tax cut/i },
];

const NOISE = /评论|专栏|观点|opinion|podcast|newsletter|访谈|如何|为什么|what to know|explainer|review:/i;

const SOURCE_BONUS: Record<string, number> = {
  Reuters: 2,
  Bloomberg: 2,
  FT: 1.5,
  "The Information": 0.5,
};

function recencyBonus(iso: string, now: number): number {
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return 0;
  const h = (now - t) / 3_600_000;
  if (h < 3) return 5;
  if (h < 8) return 4;
  if (h < 24) return 2;
  if (h < 48) return -1;
  return -4;
}

function scoreText(text: string): { score: number; category: string } | null {
  const hits = RULES.filter((r) => r.re.test(text));
  if (hits.length === 0) return null;
  hits.sort((a, b) => b.weight - a.weight);
  const extra = hits.slice(1).reduce((s, r) => s + r.weight * 0.4, 0);
  return { score: hits[0].weight + Math.min(extra, 5), category: hits[0].category };
}

function normKey(title: string): string {
  return title.replace(/[\s\p{P}]/gu, "").slice(0, 9).toLowerCase();
}

function collectNews(snapshot: TerminalSnapshot, breakingOnly: boolean, now: number): TickerNews[] {
  const pool: TickerNews[] = [];

  const push = (
    kind: TickerNews["kind"],
    id: string,
    source: string,
    title: string,
    titleOriginal: string | undefined,
    summary: string,
    summaryOriginal: string | undefined,
    searchExtra: string,
    url: string,
    published_at: string,
    impact: "HIGH" | "MEDIUM" | "LOW",
    assets: string[],
    sourceBonus: number
  ) => {
    const text = `${title} ${summary} ${searchExtra}`;
    if (breakingOnly && NOISE.test(title)) return;
    const s = scoreText(text);
    if (breakingOnly && !s) return;
    // 特朗普帖子仅在命中市场相关事件时才入选；中国政策以官方权威加分
    const impactBonus = impact === "HIGH" ? 3 : impact === "MEDIUM" ? 1 : 0;
    const total =
      (s?.score ?? 0) + impactBonus + Math.min(assets.length, 4) * 0.8 + sourceBonus + recencyBonus(published_at, now);
    if (breakingOnly && total < 13) return;
    pool.push({
      id,
      kind,
      source,
      category: s?.category ?? "其他",
      title,
      titleOriginal: titleOriginal && titleOriginal !== title ? titleOriginal : undefined,
      summary: summary || undefined,
      summaryOriginal: summaryOriginal && summaryOriginal !== summary ? summaryOriginal : undefined,
      impactLevel: impact,
      url,
      published_at,
      score: Math.round(total * 10) / 10,
      assets,
    });
  };

  for (const n of snapshot.western_news as WesternNewsItem[]) {
    push(
      "western",
      n.id,
      n.source_cn || n.source,
      n.title_zh || n.title,
      n.title,
      n.summary_zh || n.summary || "",
      n.summary,
      n.title,
      n.url,
      n.published_at,
      n.impact_level,
      n.linked_assets || [],
      SOURCE_BONUS[n.source] ?? 0
    );
  }
  for (const p of snapshot.trump_posts as TrumpPost[]) {
    push(
      "trump",
      p.id,
      "特朗普",
      p.title_zh || p.title,
      p.title,
      p.content_zh || p.content || "",
      p.content,
      p.title,
      p.url,
      p.published_at,
      p.impact_level,
      p.linked_assets || [],
      1
    );
  }
  for (const c of snapshot.china_policies as ChinaPolicy[]) {
    push(
      "china",
      c.id,
      c.agency || "中国政策",
      c.title,
      undefined,
      c.summary || "",
      undefined,
      "",
      c.url,
      c.published_at,
      c.impact_level,
      c.linked_assets || [],
      1.5
    );
  }

  return pool;
}

export function buildTickerNews(snapshot: TerminalSnapshot, limit = 16): TickerNews[] {
  const pool = collectNews(snapshot, true, Date.now()).sort((a, b) => b.score - a.score);
  const seen = new Set<string>();
  const out: TickerNews[] = [];
  for (const item of pool) {
    const k = normKey(item.title);
    if (seen.has(k)) continue;
    seen.add(k);
    out.push(item);
    if (out.length >= limit) break;
  }
  // 滚动顺序：重要度高的优先，但同分段内越新越靠前
  return out.sort((a, b) => b.score - a.score || Date.parse(b.published_at) - Date.parse(a.published_at));
}

export interface NewsFeed {
  generatedAt: string;
  events: TickerNews[];
}

export function buildNewsFeed(snapshot: TerminalSnapshot): NewsFeed {
  const stamp = Date.parse(snapshot.generated_at);
  const seen = new Set<string>();
  const events = collectNews(snapshot, false, Number.isFinite(stamp) ? stamp : 0).filter((item) => {
    const key = item.kind + ":" + item.id;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  events.sort((a, b) => b.score - a.score || (Date.parse(b.published_at) || 0) - (Date.parse(a.published_at) || 0));
  return { generatedAt: snapshot.generated_at, events };
}
