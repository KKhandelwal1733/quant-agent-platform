export interface HoldingItem {
  symbol: string;
  sector: string;
  quantity: number;
  average_price: number;
  current_price: number;
  hard_stop_price: number;
  weight_pct: number;
  mtm_pnl: number;
  pnl_pct: number;
  status: 'HEALTHY' | 'STOP_BREACHED' | 'WARNING';
  source_url?: string;
  source_sha256?: string;
  flags?: string[];
}

export interface ScorecardData {
  live_equity: number;
  paper_equity: number;
  nifty_level: number;
  nifty_change_pct: number;
  liquid_cash: number;
  accrued_dividends: number;
  stcg_tax_reserve: number;
  fii_dii_strip: {
    date: string;
    fii_cash_net: number;
    dii_cash_net: number;
    combined_flow: number;
    source_url: string;
  };
  equity_curve: Array<{
    date: string;
    live: number;
    paper: number;
    nifty: number;
  }>;
}

export interface CorrelationAlert {
  symbol_a: string;
  symbol_b: string;
  correlation: number;
  threshold: number;
  alert: string;
}

export interface CorrelationPair {
  pair: string;
  correlation: number;
  status: 'EXCEEDS_CAP' | 'SAFE';
}

export interface PromoterPledgeItem {
  symbol: string;
  promoter_holding_pct: number;
  encumbered_pct: number;
  threshold_pct: number;
  alert: string;
  source_url: string;
  source_sha256: string;
}

export interface Performance60dData {
  sessions: number;
  win_rate: number;
  profit_factor: number;
  max_drawdown: number;
  sharpe_ratio: number;
  executed_setups_avg_score: number;
  rejected_setups_avg_score: number;
  rubric_breakdown: Array<{
    category: string;
    executed_avg: number;
    rejected_avg: number;
  }>;
  monte_carlo_distribution: Array<{
    percentile: string;
    pnl: number;
    label: string;
  }>;
}

export interface PaperHoldingItem {
  symbol: string;
  sector: string;
  quantity: number;
  average_price: number;
  current_price: number;
  hard_stop_price: number;
  target_price?: number;
  mtm_pnl: number;
  pnl_pct: number;
  status: 'HEALTHY' | 'STOP_BREACHED';
}

export interface PaperOrderItem {
  paper_order_id: string;
  symbol: string;
  side: 'BUY' | 'SELL';
  quantity: number;
  price: number;
  stop_loss: number;
  target_price: number;
  order_timing_status: 'FILLED_AT_CLOSE' | 'QUEUED_NEXT_OPEN';
  date: string;
  notes?: string;
}

export interface PaperPortfolioData {
  available_cash: number;
  starting_capital: number;
  total_valuation: number;
  holdings: PaperHoldingItem[];
  past_orders: PaperOrderItem[];
}

export interface CutHoldingAction {
  symbol: string;
  action: string;
  shares: number;
  current_price: number;
  hard_stop_price: number;
  loss_amount: number;
  severity: 'CRITICAL' | 'WARNING';
  reason: string;
  source_url?: string;
}

export interface AddOnSetup {
  symbol: string;
  action: string;
  entry_price: number;
  stop_loss: number;
  target_price: number;
  position_size_shares: number;
  allocated_capital: number;
  risk_pct: number;
  rr_ratio: number;
  net_ev_r: number;
  rubric_score: number;
  catalyst: string;
  source_url?: string;
}

export interface RecommendationsData {
  cut_actions: CutHoldingAction[];
  add_on_setups: AddOnSetup[];
}

export interface LatestRunResponse {
  onboarding_complete: boolean;
  status: string;
  run_id: string;
  timestamp: string;
  scorecard: ScorecardData;
  risk_matrix: {
    holdings: HoldingItem[];
    breaches_detected: number;
    sector_weights: Record<string, number>;
  };
  correlation_matrix: {
    alerts: CorrelationAlert[];
    pairs: CorrelationPair[];
  };
  promoter_pledge_snapshot: PromoterPledgeItem[];
  performance_60d: Performance60dData;
  paper_portfolio?: PaperPortfolioData;
  recommendations?: RecommendationsData;
  markdown_report: string;
}

export interface IntakeChatMessage {
  id: string;
  sender: 'user' | 'agent';
  text: string;
  timestamp: string;
  diff_preview?: {
    batch_id?: string;
    changes?: any[];
    cash_delta?: number;
    charges?: number;
    stcg_tax?: number;
    stcl_impact?: number;
  };
  batch_id?: string;
  status?: string;
  clarification_question?: string;
  hitl_token_required?: boolean;
}
