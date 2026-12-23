export type Price = { date: string; close: number };
export type History = { symbol: string; period: string; observations: number; prices: Price[] };
export type Technical = {
  symbol: string; as_of: string; observations: number; last_close: number;
  period_return_pct: number | null; sma_20: number | null; sma_50: number | null;
  sma_200: number | null; rsi_14: number | null; macd: number | null;
  macd_signal_9: number | null; macd_histogram: number | null;
  annualized_volatility_pct: number | null; note: string;
};
export type Evidence = { id: string; category: string; title: string; url: string; data: Record<string, unknown>; retrieved_on: string };
export type Component = { score: number | null; rationale: string; evidence_ids: string[] };
export type Assessment = {
  technical: Component; fundamentals: Component; analysts: Component; sentiment: Component;
  risk: 'low' | 'moderate' | 'high' | 'unknown'; risk_summary: string;
  bull_case: string; bear_case: string; catalysts: string[]; uncertainties: string[];
};
export type Research = {
  symbol: string; model: string; research_date: string; horizon: string; technical: Technical;
  evidence: Evidence[]; assessment: Assessment | null; score: number | null;
  storage?: StorageReceipt | null;
  partial_assessments?: Partial<Record<"technical" | "fundamentals" | "analysts" | "sentiment", Component>> | null;
  rating: 'BUY' | 'NO_BUY' | 'INSUFFICIENT_DATA'; rating_reasons: string[];
  weights: Record<string, number>; buy_threshold: number; disclaimer: string;
  quantitative_facts?: {
    analysts?: { positive_share_pct?: number; mean_target_upside_pct?: number; mean_target?: number;
      median_target?: number; total?: number; counts?: Record<string, number> };
    sentiment?: { news_labels?: Array<{id: string; sentiment: string}>; market_direction?: string; market_return_pct?: number };
  } | null;
};

export type StorageReceipt = { status: 'saved' | 'disabled' | 'unavailable'; run_id: number | null; saved_at: string | null; message: string };
export type StorageStatus = { status: 'ready' | 'disabled' | 'unavailable' | 'uninitialized'; message: string };
export type RunSummary = { id: number; symbol: string; created_at: string; methodology_version: string; score: number | null; rating: Research['rating'] };
export type SavedRun = RunSummary & { research: Research; history: History };
export type WatchItem = { symbol: string; added_at: string };
export type WatchQuote = {
  symbol:string; status:'available'|'stale'|'unavailable'|'deferred';
  price:number|null; change_pct:number|null; currency:string|null;
  as_of:string|null; interval:'1m'|'1d'|null; retrieved_at:string|null;
};
