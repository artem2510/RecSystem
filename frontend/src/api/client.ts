import type {
  AdminMovie,
  AdminOverview,
  AdminPage,
  AdminUser,
  Analytics,
  AuditEntry,
  AuthResponse,
  ContextDetection,
  Evaluation,
  GroupResponse,
  LoadTest,
  ModelInfo,
  MovieCard,
  MovieDetail,
  OnlineMetrics,
  Page,
  Payment,
  Plans,
  RatedMovie,
  RecommendationResponse,
  SubscriptionState,
  TasteMap,
  Taxonomy,
  User,
  WatchInfo,
} from "./types";

const BASE = "/api/v1";
const TOKEN_KEY = "rakurs.token";

export const tokenStore = {
  key: TOKEN_KEY,
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const res = await fetch(BASE + path, { ...init, headers });
  if (!res.ok) {
    let message = `Помилка ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) {
        // Помилки перевірки з поясненням від сервера (наприклад, вимоги до пароля) показуються як є
        const own = body.detail.find((d: { type?: string; msg?: string }) => d.type === "value_error")?.msg;
        message = own ? own.replace(/^Value error, /, "") : "Перевірте правильність введених даних";
      }
    } catch {
      /* відповідь без тіла */
    }
    if (res.status === 401) tokenStore.clear();
    throw new ApiError(res.status, message);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const json = (body: unknown) => JSON.stringify(body);

function qs(params: Record<string, string | number | boolean | null | undefined>) {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  const str = s.toString();
  return str ? `?${str}` : "";
}

export interface RecParams {
  limit?: number;
  context?: string | null;
  query?: string | null;
  diversity?: number | null;
  discovery?: boolean;
  alpha?: number;
  gamma?: number;
  delta?: number;
  kappa?: number;
  adaptive?: boolean;
  log?: boolean;
}

export const api = {
  login: (email: string, password: string) =>
    request<AuthResponse>("/auth/login", { method: "POST", body: json({ email, password }) }),
  register: (email: string, password: string, display_name: string) =>
    request<AuthResponse>("/auth/register", { method: "POST", body: json({ email, password, display_name }) }),
  me: () => request<User>("/auth/me"),

  taxonomy: () => request<Taxonomy>("/taxonomy"),
  movies: (p: { q?: string; genre?: number | null; emotion?: string | null; sort?: string; page?: number; size?: number }) =>
    request<Page<MovieCard>>(`/movies${qs(p)}`),
  movie: (id: number) => request<MovieDetail>(`/movies/${id}`),
  watch: (id: number, region: string) => request<WatchInfo>(`/movies/${id}/watch?region=${encodeURIComponent(region)}`),
  similar: (id: number, k = 12) => request<(MovieCard & { similarity: number })[]>(`/movies/${id}/similar?k=${k}`),

  recommendations: (p: RecParams) => request<RecommendationResponse>(`/recommendations${qs({ ...p })}`),
  detectContext: (text_query: string) =>
    request<ContextDetection>("/emotion-context", { method: "POST", body: json({ text_query }) }),

  rate: (movie_id: number, rating_value: number) =>
    request("/ratings", { method: "POST", body: json({ movie_id, rating_value }) }),
  unrate: (movie_id: number) => request(`/ratings/${movie_id}`, { method: "DELETE" }),
  myRatings: () => request<RatedMovie[]>("/me/ratings"),
  setWatchlist: (id: number, on: boolean) => request(`/me/watchlist/${id}`, { method: on ? "PUT" : "DELETE" }),
  watchlist: () => request<MovieCard[]>("/me/watchlist"),
  setHidden: (id: number, on: boolean) => request(`/me/hidden/${id}`, { method: on ? "PUT" : "DELETE" }),
  hidden: () => request<MovieCard[]>("/me/hidden"),
  preferences: () => request<{ genre_ids: number[] }>("/me/preferences"),
  setPreferences: (genre_ids: number[]) => request("/me/preferences", { method: "PUT", body: json({ genre_ids }) }),
  onboardingMovies: () => request<MovieCard[]>("/onboarding/movies"),
  completeOnboarding: () => request("/me/onboarding/complete", { method: "POST" }),
  event: (e: { event_type: string; movie_id?: number; value?: number; context?: string | null; recommendation_id?: number | null }) =>
    request("/events", { method: "POST", body: json(e) }).catch(() => undefined),

  analytics: () => request<Analytics>("/me/analytics"),
  tasteMap: () => request<TasteMap>("/me/taste-map"),
  evaluation: () => request<Evaluation>("/lab/evaluation"),
  loadTest: () => request<LoadTest>("/lab/load-test"),
  modelInfo: () => request<ModelInfo>("/lab/model"),
  online: () => request<OnlineMetrics>("/lab/online"),

  plans: () => request<Plans>("/plans"),
  subscription: () => request<SubscriptionState>("/me/subscription"),
  checkout: (plan_code: string) =>
    request<{ payment: Payment; checkout_url: string }>("/me/subscription/checkout", { method: "POST", body: json({ plan_code }) }),
  startTrial: () => request<{ plan_code: string; current_period_end: string }>("/me/subscription/trial", { method: "POST" }),
  tasteCode: () => request<{ code: string | null }>("/me/taste-code"),
  newTasteCode: () => request<{ code: string }>("/me/taste-code", { method: "POST" }),
  deleteTasteCode: () => request<void>("/me/taste-code", { method: "DELETE" }),
  groupMember: (code: string) => request<{ code: string; display_name: string }>(`/together/members/${encodeURIComponent(code)}`),
  together: (body: { codes: string[]; context: string | null; limit?: number }) =>
    request<GroupResponse>("/together/recommendations", { method: "POST", body: json(body) }),
  cancelSubscription: () => request("/me/subscription/cancel", { method: "POST" }),
  payment: (id: string) => request<Payment>(`/me/payments/${id}`),
  confirmSandboxPayment: (id: string) => request<Payment>(`/me/payments/${id}/sandbox-confirm`, { method: "POST" }),
  exportData: () => request<Record<string, unknown>>("/auth/me/export"),
  deleteAccount: (password: string) => request<void>("/auth/me/delete", { method: "POST", body: json({ password }) }),

  admin: {
    overview: () => request<AdminOverview>("/admin/overview"),
    users: (p: { q?: string; page?: number }) => request<AdminPage<AdminUser>>(`/admin/users${qs(p)}`),
    updateUser: (id: number, patch: { role?: "user" | "admin"; is_active?: boolean }) =>
      request(`/admin/users/${id}`, { method: "PATCH", body: json(patch) }),
    movies: (p: { q?: string; page?: number; only_unpublished?: boolean }) => request<AdminPage<AdminMovie>>(`/admin/movies${qs(p)}`),
    updateMovie: (id: number, patch: { title?: string; is_published?: boolean }) =>
      request(`/admin/movies/${id}`, { method: "PATCH", body: json(patch) }),
    retrain: () => request("/admin/model/retrain", { method: "POST" }),
    audit: () => request<AuditEntry[]>("/admin/audit"),
  },
};
