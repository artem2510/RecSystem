import { keepPreviousData, useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { ArrowRight, Gem, RotateCcw, Sparkles, Wand2 } from "lucide-react";
import { type FormEvent, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { WeightsBar } from "../components/Explanation";
import { GridSkeleton, RecommendationCard } from "../components/MovieCard";
import { ContextIcon, EmptyState, ErrorState, Spinner } from "../components/ui";
import { useDebounced } from "../hooks/useDebounced";
import { useAuth } from "../lib/auth";
import { plural } from "../lib/format";

export default function DiscoverPage() {
  const { user } = useAuth();
  const premium = Boolean(user?.premium);
  const [params, setParams] = useSearchParams();
  const context = params.get("context");
  const query = params.get("q");
  const discovery = premium && params.get("discover") === "1";
  const [text, setText] = useState(query ?? "");
  const [diversity, setDiversity] = useState(0.05);
  const debouncedText = useDebounced(text.trim(), 450);
  const debouncedDiversity = useDebounced(diversity, 300);

  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy });
  const analytics = useQuery({ queryKey: ["analytics"], queryFn: api.analytics });
  const detection = useQuery({
    queryKey: ["detect", debouncedText],
    queryFn: () => api.detectContext(debouncedText),
    enabled: debouncedText.length >= 3 && debouncedText !== query,
  });
  const recs = useQuery({
    queryKey: ["recs", context, query, premium && debouncedDiversity, discovery],
    queryFn: () => api.recommendations({ limit: premium ? 18 : 12, context, query, diversity: premium ? debouncedDiversity : null, discovery: discovery || undefined }),
    retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status < 500),
    placeholderData: keepPreviousData,
  });

  useEffect(() => setText(query ?? ""), [query]);

  const contextName = useMemo(() => Object.fromEntries((tax.data?.contexts ?? []).map((c) => [c.code, c.name])), [tax.data]);
  const prediction = analytics.data?.contexts.prediction;
  const applied = recs.data?.applied_context ?? null;

  const choose = (code: string | null) => {
    const next = new URLSearchParams();
    if (code && code !== context) next.set("context", code);
    if (discovery) next.set("discover", "1");
    setParams(next);
  };
  const toggleDiscovery = () => {
    const next = new URLSearchParams(params);
    if (discovery) next.delete("discover");
    else next.set("discover", "1");
    setParams(next);
  };
  const submitText = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim()) setParams(discovery ? { q: text.trim(), discover: "1" } : { q: text.trim() });
  };

  const hour = new Date().getHours();
  const greeting = hour < 6 ? "Доброї ночі" : hour < 12 ? "Доброго ранку" : hour < 18 ? "Добрий день" : "Добрий вечір";

  return (
    <div className="container-page py-12">
      <div className="grid gap-10 lg:grid-cols-[1fr_340px]">
        <div>
          <div className="eyebrow">{greeting}, {user?.display_name}</div>
          <h1 className="h-display mt-3 text-4xl sm:text-5xl">Що хочеться подивитися сьогодні?</h1>

          <form onSubmit={submitText} className="relative mt-8">
            <Wand2 className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-fog-500" />
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Опишіть настрій своїми словами: «втомився, хочеться чогось теплого й смішного»"
              className="input rounded-2xl py-4 pl-11 pr-36 text-[15px]"
            />
            <button className="btn-primary absolute right-2 top-1/2 -translate-y-1/2" disabled={!text.trim()}>
              Підібрати <ArrowRight className="h-4 w-4" />
            </button>
          </form>
          <div className="mt-3 min-h-[20px] text-xs text-fog-400">
            {detection.isFetching && <span className="inline-flex items-center gap-2"><Spinner className="h-3 w-3" /> Аналізую настрій…</span>}
            {detection.data && !detection.isFetching && debouncedText === text.trim() && (
              <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1">
                <span>
                  Розпізнано: <span className="text-gold-300">{contextName[detection.data.detected_context]}</span>
                  <span className="text-fog-500"> · впевненість {Math.round(detection.data.confidence * 100)}%</span>
                </span>
                {Object.entries(detection.data.distribution).slice(1, 3).map(([c, p]) => (
                  <span key={c} className="text-fog-500">{contextName[c]} {Math.round(p * 100)}%</span>
                ))}
              </span>
            )}
          </div>

          <div className="mt-6 flex flex-wrap gap-2">
            {(tax.data?.contexts ?? []).map((c) => (
              <button
                key={c.code}
                onClick={() => choose(c.code)}
                className={clsx("chip px-3.5 py-2 text-[13px]", applied === c.code && "chip-active")}
                title={c.description}
              >
                <ContextIcon code={c.code} className="h-3.5 w-3.5" />
                {c.name}
              </button>
            ))}
            {(context || query) && (
              <button onClick={() => choose(null)} className="btn-quiet text-xs">
                <RotateCcw className="h-3.5 w-3.5" /> Без контексту
              </button>
            )}
          </div>
        </div>

        <aside className="card self-start p-5">
          {prediction && !context && !query && (
            <button
              onClick={() => choose(prediction.code)}
              className="mb-5 flex w-full items-start gap-3 rounded-xl bg-ink-800 p-3.5 text-left transition-colors hover:bg-ink-700"
            >
              <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-gold-400" />
              <span className="text-[13px] leading-snug text-fog-300">
                Зазвичай у цей час ви обираєте <span className="text-gold-300">«{prediction.name}»</span>
                <span className="text-fog-500"> · {Math.round(prediction.probability * 100)}%</span>
              </span>
            </button>
          )}
          <div className="eyebrow mb-3">Ваги моделі для цього запиту</div>
          {recs.data ? <WeightsBar weights={recs.data.weights} /> : <div className="skeleton h-8 rounded" />}
          <div className="mt-6">
            <div className="mb-2 flex items-center justify-between text-xs">
              <span className="eyebrow">Різноманітність</span>
              {premium ? <span className="tabular-nums text-fog-400">λ = {(1 - diversity).toFixed(2)}</span> : <Link to="/premium" className="text-gold-300 hover:underline">Premium</Link>}
            </div>
            <input
              type="range" aria-label="Різноманітність" disabled={!premium} min={0} max={0.6} step={0.05} value={diversity}
              onChange={(e) => setDiversity(Number(e.target.value))}
              className="w-full accent-gold-400 disabled:opacity-40"
            />
            <div className="mt-1 flex justify-between text-[11px] text-fog-500">
              <span>Точніше</span><span>Більше відкриттів</span>
            </div>
          </div>
          <div className="mt-6 border-t border-ink-700 pt-5">
            <button
              onClick={premium ? toggleDiscovery : undefined}
              disabled={!premium}
              aria-pressed={discovery}
              className={clsx("flex w-full items-start gap-3 rounded-xl border p-3.5 text-left transition-colors",
                discovery ? "border-gold-500/60 bg-gold-500/10" : "border-ink-700 enabled:hover:border-ink-600", !premium && "opacity-70")}
            >
              <Gem className={clsx("mt-0.5 h-4 w-4 shrink-0", discovery ? "text-gold-300" : "text-fog-400")} />
              <span>
                <span className="block text-sm text-fog-100">Режим «Відкриття»</span>
                <span className="mt-0.5 block text-[12px] leading-snug text-fog-500">Маловідомі фільми, які модель вважає влучними саме для вас</span>
              </span>
            </button>
            {!premium && <Link to="/premium" className="mt-2 inline-block text-xs text-gold-300 hover:underline">Доступно в Premium</Link>}
          </div>
          {recs.data && (
            <div className="mt-5 border-t border-ink-700 pt-4 text-[11px] leading-relaxed text-fog-500">
              Враховано {recs.data.meta.n_ratings} {plural(recs.data.meta.n_ratings, "оцінку", "оцінки", "оцінок")} і{" "}
              {recs.data.meta.n_signals - recs.data.meta.n_ratings} {plural(recs.data.meta.n_signals - recs.data.meta.n_ratings, "неявний сигнал", "неявні сигнали", "неявних сигналів")} ·
              відповідь за {recs.data.latency_ms.toFixed(0)} мс
            </div>
          )}
        </aside>
      </div>

      <div className="mt-14">
        <div className="mb-6 flex items-baseline justify-between">
          <h2 className="h-display text-2xl">
            {discovery ? "Відкриття" : applied ? "Для настрою" : "Ваша персональна підбірка"}{applied && <>{discovery ? " для настрою" : ""} «{contextName[applied]}»</>}
          </h2>
          {recs.isFetching && <Spinner className="text-fog-500" />}
        </div>
        {recs.isLoading && <GridSkeleton n={12} />}
        {recs.error && (recs.error instanceof ApiError && recs.error.status === 402
          ? <EmptyState title="Ліміт базового тарифу" text={recs.error.message} action={<Link to="/premium" className="btn-primary">Переглянути Premium</Link>} />
          : <ErrorState error={recs.error} />)}
        {recs.data && recs.data.items.length === 0 && (
          <EmptyState title="Нічого не знайдено" text="Схоже, ви вже оцінили все, що пасує. Спробуйте інший настрій." />
        )}
        {recs.data && !recs.error && (
          <div className={clsx("grid grid-cols-2 gap-x-5 gap-y-10 transition-opacity sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6", recs.isFetching && "opacity-60")}>
            {recs.data.items.map((m) => (
              <RecommendationCard key={m.id} movie={m} recommendationId={recs.data.recommendation_id} context={applied} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
