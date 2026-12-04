export interface SourceHealth {
  source: string;
  ok: boolean;
  count: number;
  latency_ms: number;
  errors?: number;
  error?: string;
  x_api_enabled?: boolean;
  breakdown?: Record<string, number>;
}

export interface MarketQuote {
  symbol: string;
  name: string;
  name_cn: string;
  group: "rates" | "fx_commodities" | "equities" | "crypto_cross";
  unit: string;
  contract_month?: string | null;
  price: number;
  prev_close: number;
  change_1d_pct: number;
  change_5d_pct: number;
  change_20d_pct: number;
  realized_vol_20d?: number | null;
  sparkline: number[];
}

export interface ArbitrageSignal {
  id: string;
  category: "rates" | "crypto_cross" | "fx_commodities" | "equities";
  category_cn: string;
  model_tier: "DIRECT_ARB" | "MACRO_DIVERGENCE";
  display_unit?: "pp" | "%";
  sub_type: string;
  title: string;
  title_zh?: string;
  pm_label: string;
  pm_label_zh?: string;
  pm_prob: number;
  pm_value_text?: string;
  benchmark_label: string;
  benchmark_label_zh?: string;
  benchmark_prob: number;
  benchmark_value_text?: string;
  spread_pp: number;
  abs_spread_pp: number;
  net_edge_est_pp: number;
  signal_level: "ACTIONABLE" | "WATCH" | "ALIGNED";
  direction: string;
  formula: string;
  real_asset_ref: string;
  pm_url: string;
  benchmark_url: string;
}

export interface ArbitrageBundle {
  summary: {
    total_pairs: number;
    actionable_count: number;
    watch_count: number;
    max_abs_spread_pp: number;
    avg_abs_spread_pp: number;
  };
  signals: ArbitrageSignal[];
}

export interface TrumpPost {
  id: string;
  channel: string;
  author: string;
  title: string;
  title_zh?: string;
  content: string;
  content_zh?: string;
  url: string;
  published_at: string;
  topics: string[];
  impact_level: "HIGH" | "MEDIUM" | "LOW";
  linked_assets: string[];
}

export interface PolymarketSubMarket {
  id: string;
  label: string;
  label_zh?: string;
  question: string;
  yes_prob: number;
  no_prob: number;
  best_bid: number;
  best_ask: number;
  change_24h_pp: number;
  volume_24h: number;
  outcomes: string[];
  end_date: string;
}

export interface PolymarketEvent {
  id: string;
  title: string;
  title_zh?: string;
  slug: string;
  category: string;
  url: string;
  volume_24h: number;
  volume_total: number;
  liquidity: number;
  end_date: string;
  topics: string[];
  impact_level: "HIGH" | "MEDIUM" | "LOW";
  linked_assets: string[];
  markets: PolymarketSubMarket[];
}

export interface ChinaPolicy {
  id: string;
  agency: string;
  category: string;
  title: string;
  summary: string;
  url: string;
  published_at: string;
  impact_level: "HIGH" | "MEDIUM" | "LOW";
  linked_assets: string[];
}

export interface WesternNewsItem {
  id: string;
  source: "Reuters" | "FT" | "Bloomberg" | "The Information";
  source_cn: string;
  title: string;
  title_zh?: string;
  summary: string;
  summary_zh?: string;
  url: string;
  published_at: string;
  topics: string[];
  impact_level: "HIGH" | "MEDIUM" | "LOW";
  linked_assets: string[];
}

export interface CnInstitutionalQuote {
  code: string;
  name_cn: string;
  group: "cn_rates" | "cn_equities" | "cn_fx" | "cn_commodities";
  unit: string;
  price: number;
  prev_close: number;
  change_1d_pct: number;
}

export interface MacroAnchor {
  key: string;
  name_cn: string;
  unit: string;
  region: "CN" | "US";
  value: number;
  delta: number;
  as_of: string;
}

export interface CnInstitutionalBundle {
  enabled: boolean;
  quotes: CnInstitutionalQuote[];
  macro_anchors: MacroAnchor[];
  derived: {
    cn_us_10y_spread_bps?: number;
    cn_us_2y_spread_bps?: number;
    cn_10y_2y_bps?: number;
    us_10y_2y_bps?: number;
    cnh_cny_pips?: number;
    if_basis_pts?: number;
    if_basis_pct?: number;
    im_basis_pts?: number;
    im_basis_pct?: number;
  };
}

export interface TerminalSnapshot {
  generated_at: string;
  duration_ms: number;
  sources_health: SourceHealth[];
  market_quotes: MarketQuote[];
  cn_institutional?: CnInstitutionalBundle;
  deribit_btc_spot: number;
  arbitrage: ArbitrageBundle;
  trump_posts: TrumpPost[];
  polymarket_events: PolymarketEvent[];
  china_policies: ChinaPolicy[];
  western_news: WesternNewsItem[];
  history?: Array<{
    ts: string;
    summary: ArbitrageBundle["summary"];
    top_spreads: Array<{
      id: string;
      spread_pp: number;
      pm_prob: number;
      benchmark_prob: number;
    }>;
  }>;
}
