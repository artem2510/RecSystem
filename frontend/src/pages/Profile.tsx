import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Lightbulb } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";
import { MovieCard } from "../components/MovieCard";
import {
  ActivityHeatmap, ContextUsage, Diversity, EmotionRadar, GenreAffinity, PersonaCard, RatingStyle, WeightsCurve,
} from "../components/profile/TasteCharts";
import { TasteMapCard } from "../components/profile/TasteMap";
import { EmptyState, ErrorState, Skeleton, Stat } from "../components/ui";
import { useAuth } from "../lib/auth";
import { count } from "../lib/format";

export default function ProfilePage() {
  const { user } = useAuth();
  const a = useQuery({ queryKey: ["analytics"], queryFn: api.analytics });
  const map = useQuery({ queryKey: ["taste-map"], queryFn: api.tasteMap });

  if (a.error) return <div className="container-page py-20"><ErrorState error={a.error} /></div>;
  const d = a.data;

  return (
    <div className="container-page py-12">
      <div className="eyebrow">Мій профіль</div>
      <h1 className="h-display mt-3 text-4xl sm:text-5xl">{user?.display_name}</h1>
      <p className="mt-2 text-sm text-fog-400">
        Усе, що система дізналася про ваш смак, — прозоро. Профіль оновлюється з кожною оцінкою та переглядом.
      </p>

      {!d ? (
        <div className="mt-10 grid gap-6 lg:grid-cols-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-64" />)}</div>
      ) : (
        <>
          <section className="mt-10 grid gap-6 lg:grid-cols-[1.2fr_1fr]">
            <PersonaCard d={d} />
            <div className="card p-6">
              <div className="flex items-center gap-2"><Lightbulb className="h-4 w-4 text-gold-400" /><span className="eyebrow">Що модель помітила</span></div>
              {d.insights.length ? (
                <ul className="mt-4 space-y-3">
                  {d.insights.map((t, i) => (
                    <li key={i} className="border-l-2 border-ink-700 pl-3 text-sm leading-relaxed text-fog-300">{t}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-4 text-sm text-fog-400">Оцініть кілька фільмів — і тут з'являться спостереження.</p>
              )}
            </div>
          </section>

          <section className="mt-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Оцінено фільмів" value={d.summary.ratings} hint={d.summary.avg_rating ? `середня ${d.summary.avg_rating.toFixed(2)}★` : undefined} />
            <Stat label="Точність прогнозу" value={d.model.loo_mae ? `±${d.model.loo_mae.toFixed(2)}★` : "—"} hint="MAE, leave-one-out" />
            <Stat label="Підбірок отримано" value={d.summary.recommendation_sessions} hint={`${count(d.summary.rec_clicks, "перехід", "переходи", "переходів")} з рекомендацій`} />
            <Stat label="У списку перегляду" value={d.summary.watchlist} hint={`${d.summary.hidden} приховано`} />
          </section>

          <section className="mt-6 grid gap-6 lg:grid-cols-2">
            <EmotionRadar d={d} />
            <GenreAffinity d={d} />
          </section>

          <section className="mt-6 grid gap-6 lg:grid-cols-2">
            <RatingStyle d={d} />
            <Diversity d={d} />
          </section>

          <section className="mt-6 grid gap-6 lg:grid-cols-[1.3fr_1fr]">
            <WeightsCurve d={d} />
            <ContextUsage d={d} />
          </section>

          <section className="mt-6">
            <ActivityHeatmap d={d} />
          </section>

          <section className="mt-6">
            <TasteMapCard data={map.data} />
          </section>
        </>
      )}

      <Lists />
    </div>
  );
}

function Lists() {
  const [tab, setTab] = useState<"ratings" | "watchlist" | "hidden">("ratings");
  const qc = useQueryClient();
  const ratings = useQuery({ queryKey: ["my-ratings"], queryFn: api.myRatings, enabled: tab === "ratings" });
  const watch = useQuery({ queryKey: ["watchlist"], queryFn: api.watchlist, enabled: tab === "watchlist" });
  const hidden = useQuery({ queryKey: ["hidden"], queryFn: api.hidden, enabled: tab === "hidden" });
  const unhide = useMutation({
    mutationFn: (id: number) => api.setHidden(id, false),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["hidden"] }); qc.invalidateQueries({ queryKey: ["recs"] }); },
  });
  const tabs = [
    { k: "ratings", l: "Мої оцінки" },
    { k: "watchlist", l: "Подивитися пізніше" },
    { k: "hidden", l: "Приховані" },
  ] as const;
  const list = tab === "ratings" ? ratings : tab === "watchlist" ? watch : hidden;

  return (
    <section className="mt-16">
      <div className="mb-6 flex gap-1 border-b border-ink-800">
        {tabs.map((t) => (
          <button key={t.k} onClick={() => setTab(t.k)} className={clsx("-mb-px border-b-2 px-4 py-3 text-sm transition-colors", tab === t.k ? "border-gold-400 text-fog-100" : "border-transparent text-fog-500 hover:text-fog-300")}>
            {t.l}
          </button>
        ))}
      </div>
      {list.isLoading && <Skeleton className="h-64" />}
      {list.data?.length === 0 && <EmptyState title="Поки що порожньо" />}
      <div className="grid grid-cols-2 gap-x-5 gap-y-9 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-7">
        {tab === "ratings" && ratings.data?.map((m) => (
          <MovieCard key={m.id} movie={m} footer={<div className="text-xs text-gold-300">Ваша оцінка: {m.my_rating}★</div>} />
        ))}
        {tab === "watchlist" && watch.data?.map((m) => <MovieCard key={m.id} movie={m} />)}
        {tab === "hidden" && hidden.data?.map((m) => (
          <div key={m.id}>
            <MovieCard movie={m} footer={<span />} />
            <button className="btn-quiet mt-1 px-0 text-xs" onClick={() => unhide.mutate(m.id)}>Повернути</button>
          </div>
        ))}
      </div>
    </section>
  );
}
