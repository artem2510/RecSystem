export interface User {
  id: number;
  email: string;
  display_name: string;
  onboarding_completed: boolean;
  role: "user" | "admin";
  premium: boolean;
}

export interface AuthResponse {
  access_token: string;
  user: User;
}

export interface MovieCard {
  id: number;
  title: string;
  original_title: string | null;
  year: number | null;
  poster_path: string | null;
  runtime: number | null;
  genres: string[];
  rating_mean: number;
  rating_count: number;
}

export interface EmotionValue {
  code: string;
  name: string;
  color: string;
  value: number;
}

export type Factor = "content" | "collaborative" | "emotion" | "quality";

export interface Explanation {
  summary: string;
  reasons: { type: Factor; text: string }[];
  dominant_factor: Factor;
  contributions: Record<Factor, number>;
}

export interface RecommendedMovie extends MovieCard {
  rank: number;
  score: number;
  /** Відсоток збігу ∈ [0, 1] для показу; score — оцінка для ранжування. */
  match: number;
  emotions: EmotionValue[];
  explanation: Explanation;
}

export interface Weights {
  alpha: number;
  beta: number;
  gamma: number;
  delta: number;
}

export interface RecommendationResponse {
  items: RecommendedMovie[];
  weights: Weights;
  applied_context: string | null;
  meta: { n_ratings: number; n_signals: number; adaptive: boolean; discovery?: boolean };
  recommendation_id: number | null;
  latency_ms: number;
  detection: { context: string; confidence: number } | null;
}

export interface ContextInfo {
  code: string;
  name: string;
  description: string;
}

export interface Taxonomy {
  emotions: { code: string; name: string; color: string }[];
  contexts: ContextInfo[];
  genres: { id: number; name: string; count: number }[];
}

export interface ContextDetection {
  detected_context: string;
  confidence: number;
  distribution: Record<string, number>;
  model: string;
}

export interface MovieDetail extends MovieCard {
  overview: string | null;
  tagline: string | null;
  backdrop_path: string | null;
  directors: string[];
  cast: string[];
  imdb_id: string | null;
  emotions: EmotionValue[];
  rating_histogram: number[];
  contexts: { code: string; name: string; match: number }[];
  prediction: { rating: number; neighbors: { count: number; mean: number } | null } | null;
  user_state: { rating: number | null; watchlist: boolean; hidden: boolean } | null;
}

export interface WatchProvider {
  id: number;
  name: string;
  logo_path: string | null;
}

export interface WatchInfo {
  status: "ok" | "none" | "unavailable";
  region: string;
  regions: string[];
  link: string | null;
  groups: { type: string; label: string; providers: WatchProvider[] }[];
}

export interface Page<T> {
  total: number;
  page: number;
  size: number;
  semantic: boolean;
  items: T[];
}

export interface Persona {
  id: number;
  code: string;
  name: string;
  description: string;
  share: number;
  top_genres: string[];
  distribution?: { id: number; name: string; p: number }[];
}

export interface Analytics {
  summary: {
    ratings: number;
    avg_rating: number | null;
    watchlist: number;
    hidden: number;
    recommendation_sessions: number;
    rec_clicks: number;
  };
  rating_style: {
    mean: number | null;
    std: number | null;
    strictness: number | null;
    histogram_user: number[];
    histogram_community: number[];
  };
  genres: { id: number; name: string; affinity: number; count: number; avg_rating: number | null; explicit: boolean }[];
  emotions: { code: string; name: string; color: string; user: number; catalog: number }[];
  diversity: { genre_entropy: number; mainstreamness: number; novelty_bits: number | null };
  persona: Persona | null;
  model: {
    n_ratings: number;
    weights_now: Weights;
    weights_curve: (Weights & { n: number })[];
    loo_mae: number | null;
  };
  activity: { matrix: number[][]; daily: { date: string; count: number }[] };
  contexts: {
    usage: { code: string; name: string; count: number }[];
    prediction: { code: string; name: string; probability: number; distribution: Record<string, number> };
  };
  insights: string[];
}

export interface TasteMap {
  points: { id: number; x: number; y: number; title: string; year: number | null; genre: string | null; rating: number | null; recommended: boolean }[];
  centroid: { x: number; y: number } | null;
}

export interface RatedMovie extends MovieCard {
  my_rating: number;
}

export interface Entitlements {
  premium: boolean;
  max_items: number;
  mood_queries_per_day: number | null;
  diversity_control: boolean;
  group_watch: boolean;
  discovery: boolean;
}

export interface Plans {
  free: Entitlements;
  premium: Entitlements;
  plans: { code: string; name: string; price: number; currency: string; days: number }[];
  trial_days: number;
  group_max_members: number;
  available: boolean;
  sandbox: boolean;
}

export interface Payment {
  id: string;
  plan_code: string;
  plan_name: string;
  amount: number;
  currency: string;
  status: "pending" | "paid" | "failed";
  sandbox: boolean;
  created_at: string;
}

export interface SubscriptionState {
  entitlements: Entitlements;
  mood_queries_used: number;
  subscription: { plan_code: string; plan_name: string; current_period_end: string; auto_renew: boolean; trial: boolean } | null;
  trial_available: boolean;
  payments: Payment[];
}

export interface GroupMember {
  name: string;
  fit: number;
  position: number;
  predicted_rating: number | null;
}

export interface GroupMovie extends MovieCard {
  rank: number;
  score: number;
  emotions: EmotionValue[];
  members: GroupMember[];
}

export interface GroupResponse {
  items: GroupMovie[];
  applied_context: string | null;
  strategy: { name: string; misery_weight: number; members: number };
}

export interface LoadTest {
  environment: { logical_cores: number; server: string; note: string };
  scenarios: Record<string, {
    label: string;
    requests: number;
    max_vus: number;
    rps: number;
    peak_rps: number;
    error_rate: number;
    latency_ms: { p50: number; p95: number; p99: number; max: number };
    cpu_percent: { mean: number; max: number };
    memory_mb: { start: number; max: number };
    timeline: { t: number; vus: number; rps: number; p95: number; cpu: number }[];
  }>;
}

export interface AdminOverview {
  users: { total: number; blocked: number; new_7d: number; active_7d: number };
  catalog: { total: number; unpublished: number };
  revenue: { active_subscriptions: number; active_trials: number; conversion: number; mrr: number; revenue_total: number; revenue_30d: number; sandbox: boolean };
  model: { trained_at: string; train_seconds: number; ratings: number; sbert: boolean };
  latency_7d: { p50: number; p95: number };
  watch_clicks_30d: number;
  group_sessions_30d: number;
}

export interface AdminUser {
  id: number;
  email: string;
  display_name: string;
  role: "user" | "admin";
  is_active: boolean;
  created_at: string;
  ratings: number;
  premium: boolean;
}

export interface AdminMovie {
  id: number;
  title: string;
  title_en: string | null;
  year: number | null;
  is_published: boolean;
}

export interface AuditEntry {
  id: number;
  admin: string | null;
  action: string;
  target: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface AdminPage<T> {
  total: number;
  page: number;
  size: number;
  items: T[];
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Evaluation = any;

export interface ModelInfo {
  items: number;
  users: number;
  ratings: number;
  density: number;
  trained_at: string;
  train_seconds: number;
  mf_factors: number;
  ials_factors: number;
  sbert_loaded: boolean;
  embedding_dim: number;
  weights: Record<string, number>;
}

export interface OnlineMetrics {
  sessions: number;
  impressions: number;
  clicks: number;
  ctr: number;
  rated_after_recommendation: number;
  mean_rating_of_recommended: number | null;
  latency_ms: { mean: number; p50: number; p95: number };
  contexts: Record<string, number>;
  app_users: number;
}
