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
  change_1h_pp?: number;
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
  pm_hot_tracker?: PmHotTracker;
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

export interface ShadowLeg {
  code: string;
  label: string;
  side: number;
  is_binary: boolean;
  notional_usd: number;
  entry_price: number;
  current_price: number;
  return_pct: number;
  pnl_usd: number;
}

export interface ShadowPosition {
  position_id: string;
  signal_id: string;
  title: string;
  sleeve: string;
  sleeve_cn: string;
  model_tier: "DIRECT_ARB" | "MACRO_DIVERGENCE";
  display_unit: string;
  opened_at: string;
  last_marked_at: string;
  allocated_capital_usd: number;
  weight_pct: number;
  entry_spread: number;
  current_spread: number;
  convergence_pct: number;
  expected_edge_pp: number;
  hedge_ratio: number;
  beta_factor: number;
  entry_fee_usd: number;
  gross_pnl_usd: number;
  unrealized_pnl_usd: number;
  return_on_alloc_pct: number;
  rationale: string;
  leg1: ShadowLeg;
  leg2: ShadowLeg;
}

export interface ShadowClosedTrade {
  position_id: string;
  signal_id: string;
  title: string;
  sleeve: string;
  sleeve_cn: string;
  opened_at: string;
  closed_at: string;
  allocated_capital_usd: number;
  entry_spread: number;
  exit_spread: number;
  convergence_pct: number;
  leg1_pnl_usd: number;
  leg2_pnl_usd: number;
  total_fee_usd: number;
  realized_pnl_usd: number;
  return_pct: number;
  exit_reason: string;
}

export interface ShadowExecution {
  ts: string;
  action: "OPEN" | "TAKE_PROFIT" | "STOP_LOSS" | "MANUAL_CLOSE" | "EXPIRY_CLOSE";
  signal_id: string;
  title: string;
  sleeve_cn: string;
  notional_usd: number;
  spread: number;
  fee_usd: number;
  pnl_usd: number;
  note: string;
}

export interface ShadowSignalAudit {
  signal_id: string;
  title: string;
  sleeve: string;
  sleeve_cn: string;
  model_tier: "DIRECT_ARB" | "MACRO_DIVERGENCE";
  display_unit: string;
  spread_pp: number;
  net_edge_pp: number;
  signal_level: "ACTIONABLE" | "WATCH" | "ALIGNED";
  kelly_weight_pct: number;
  decision: "OPENED" | "HOLDING" | "QUALIFIED" | "WATCH" | "CAPPED" | "REJECTED";
  reason: string;
}

export interface ShadowSleeveSummary {
  key: string;
  name_cn: string;
  tier: "DIRECT_ARB" | "MACRO_DIVERGENCE";
  budget_cap_pct: number;
  allocated_usd: number;
  allocated_pct: number;
  gross_usd: number;
  active_count: number;
  closed_count: number;
  unrealized_pnl_usd: number;
  realized_pnl_usd: number;
  total_pnl_usd: number;
}

export interface ShadowNavPoint {
  ts: string;
  nav_usd: number;
  return_pct: number;
  drawdown_pct: number;
  gross_leverage: number;
  active_positions: number;
  spx_return_pct: number;
  btc_return_pct: number;
}

export interface ShadowBacktest14D {
  available: boolean;
  window_days?: number;
  points: Array<{
    day: string;
    nav_usd: number;
    return_pct: number;
    spx_return_pct: number;
    btc_return_pct: number;
    drawdown_pct: number;
  }>;
  metrics: {
    total_return_pct?: number;
    spx_return_pct?: number;
    btc_return_pct?: number;
    ann_vol_pct?: number;
    spx_ann_vol_pct?: number;
    sharpe_ratio?: number;
    max_drawdown_pct?: number;
    spx_max_drawdown_pct?: number;
    realized_beta_to_spx?: number;
    win_days?: number;
    total_days?: number;
  };
  sleeve_attribution_pct?: Record<string, number>;
  attribution_labels?: Record<string, string>;
}

export interface ShadowPortfolioState {
  version: string;
  created_at: string;
  updated_at: string;
  last_snapshot_ts: string | null;
  config: {
    initial_capital_usd: number;
    risk_scale: number;
    max_gross_leverage: number;
    max_single_weight: number;
    direct_arb_sleeve_cap: number;
    macro_rv_sleeve_cap: number;
    stop_loss_trade_pct: number;
    take_profit_conv_ratio: number;
    drawdown_brake_pct: number;
  };
  summary: {
    nav_usd: number;
    initial_capital_usd: number;
    cash_usd: number;
    allocated_capital_usd: number;
    realized_pnl_usd: number;
    unrealized_pnl_usd: number;
    total_pnl_usd: number;
    total_fees_usd: number;
    total_return_pct: number;
    gross_exposure_usd: number;
    gross_leverage: number;
    net_beta_exposure_usd: number;
    net_beta_pct: number;
    peak_nav_usd: number;
    current_drawdown_pct: number;
    max_drawdown_pct: number;
    sharpe_est: number | null;
    win_rate_pct: number | null;
    profit_factor: number | null;
    active_positions_count: number;
    closed_trades_count: number;
    risk_mode: "NORMAL" | "DEFENSIVE";
  };
  sleeves: ShadowSleeveSummary[];
  positions: ShadowPosition[];
  closed_trades: ShadowClosedTrade[];
  executions: ShadowExecution[];
  signal_audit: ShadowSignalAudit[];
  nav_curve: ShadowNavPoint[];
  backtest_14d: ShadowBacktest14D;
}

export interface PmHotAlert {
  event_id: string;
  severity: "ALERT" | "WATCH";
  focus_key: "us_iran" | "geopolitics" | "tech";
  focus_cn: string;
  title_zh: string;
  lead_label_zh: string;
  yes_prob: number;
  change_24h_pp: number;
  change_1h_pp: number;
  reason: string;
  ts: string;
  url: string;
}

export interface PmHotTrackedEvent {
  rank: number;
  event_id: string;
  focus_key: "us_iran" | "geopolitics" | "tech";
  focus_cn: string;
  title: string;
  title_zh: string;
  url: string;
  volume_24h: number;
  liquidity: number;
  end_date: string;
  lead_market: {
    id: string;
    label: string;
    label_zh: string;
    yes_prob: number;
    change_24h_pp: number;
    change_1h_pp: number;
    delta_last_pp: number;
    best_bid: number;
    best_ask: number;
  };
  sub_markets: Array<{
    id: string;
    label: string;
    label_zh: string;
    yes_prob: number;
    change_24h_pp: number;
  }>;
  vol_ratio: number;
  anomaly_level: "ALERT" | "WATCH" | "NORMAL";
  anomaly_reasons: string[];
  sparkline: Array<{ ts: string; prob: number }>;
  tracked_points: number;
}

export interface PmHotTracker {
  updated_at: string;
  summary: {
    tracked_count: number;
    alert_count: number;
    watch_count: number;
    max_abs_24h_pp: number;
    breakdown: {
      us_iran: number;
      geopolitics: number;
      tech: number;
    };
  };
  alerts: PmHotAlert[];
  top5: PmHotTrackedEvent[];
}

export interface BriefingSourceItem {
  layer: string;
  source: string;
  stance: string;
  title: string;
  url: string;
  published_at: string;
}

export interface BriefingHotspot {
  id: string;
  index_label: string;
  theme_key: string;
  quadrant: string;
  secondary_quadrant: string;
  domain_label: string;
  cross_source_count: number;
  headline: string;
  summary: string;
  fact_chips: string[];
  sections: {
    facts_baseline: string[];
    consensus: string;
    divergence: string;
    quant_evidence: string[];
    support_indicators: string[];
    falsify_indicators: string[];
    scenarios: Array<{
      name: string;
      desc: string;
      assets: string;
    }>;
    auditable_sources: BriefingSourceItem[];
  };
}

export interface BriefingIssue {
  date: string;
  issue_no: number;
  issue_label: string;
  updated_at: string;
  daily_thesis: string;
  hotspots: BriefingHotspot[];
}

export interface BriefingSourceLayer {
  layer: string;
  layer_name: string;
  role: string;
  sources: Array<{
    name: string;
    coverage: string;
    stance: string;
  }>;
}

export interface DailyBriefingsBundle {
  updated_at: string;
  stats: {
    issue_count: number;
    hotspot_count: number;
    source_layers_count: number;
    source_groups_count: number;
  };
  issues: BriefingIssue[];
  source_layers: BriefingSourceLayer[];
}
