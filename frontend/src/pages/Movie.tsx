import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Bookmark, BookmarkCheck, EyeOff, ExternalLink, Star, Trash2 } from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, useParams } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { api } from "../api/client";
import { MovieCard } from "../components/MovieCard";
import { Poster } from "../components/Poster";
import { StarRating } from "../components/StarRating";
import { WhereToWatch } from "../components/WhereToWatch";
import { axis, chartTooltip, ContextIcon, ErrorState, Meter, SectionHeader, Skeleton } from "../components/ui";
import { useAuth } from "../lib/auth";
import { backdrop, plural, runtime } from "../lib/format";
import { C } from "../lib/palette";

/** Неявний зворотний зв'язок: час, проведений на сторінці фільму. */
function useDwellTracking(movieId: number, enabled: boolean) {
  const start = useRef(Date.now());
  useEffect(() => {
    start.current = Date.now();
    if (!enabled) return;
    const send = () => {
      const seconds = Math.round((Date.now() - start.current) / 1000);
      if (seconds >= 3) api.event({ event_type: "view", movie_id: movieId, value: Math.min(seconds, 1800) });
    };
    return send;
  }, [movieId, enabled]);
}

export default function MoviePage() {
  const id = Number(useParams().id);
  const { user } = useAuth();
  const qc = useQueryClient();
  const movie = useQuery({ queryKey: ["movie", id, user?.id], queryFn: () => api.movie(id) });
  const similar = useQuery({ queryKey: ["similar", id], queryFn: () => api.similar(id, 12) });
  useDwellTracking(id, Boolean(user));

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["movie", id] });
    qc.invalidateQueries({ queryKey: ["recs"] });
    qc.invalidateQueries({ queryKey: ["analytics"] });
  };
  const rate = useMutation({ mutationFn: (v: number) => api.rate(id, v), onSuccess: invalidate });
  const unrate = useMutation({ mutationFn: () => api.unrate(id), onSuccess: invalidate });
  const watch = useMutation({ mutationFn: (on: boolean) => api.setWatchlist(id, on), onSuccess: invalidate });
  const hide = useMutation({ mutationFn: (on: boolean) => api.setHidden(id, on), onSuccess: invalidate });

  if (movie.error) return <div className="container-page py-20"><ErrorState error={movie.error} /></div>;
  const m = movie.data;
  const st = m?.user_state;
  const bg = m ? backdrop(m.backdrop_path) : null;
  const hist = m?.rating_histogram.map((c, i) => ({ r: ((i + 1) / 2).toString(), c })) ?? [];

  return (
    <div>
      <section className="relative">
        {bg && <img src={bg} alt="" className="absolute inset-0 h-full w-full object-cover opacity-30" />}
        <div className="absolute inset-0 bg-gradient-to-t from-ink-950 via-ink-950/80 to-ink-950/40" />
        <div className="absolute inset-0 bg-gradient-to-r from-ink-950/90 to-transparent" />
        <div className="container-page relative grid gap-10 pb-12 pt-14 md:grid-cols-[260px_1fr]">
          {m ? <Poster path={m.poster_path} title={m.title} size="w500" className="w-48 shadow-card md:w-full" /> : <Skeleton className="aspect-[2/3] w-48 md:w-full" />}
          <div className="self-end">
            {m ? (
              <div className="animate-fade-up">
                <div className="flex flex-wrap gap-2">
                  {m.genres.map((g) => <span key={g} className="chip pointer-events-none">{g}</span>)}
                </div>
                <h1 className="h-display mt-4 text-4xl leading-tight sm:text-6xl">{m.title}</h1>
                {m.original_title && m.original_title !== m.title && <div className="mt-2 text-fog-400">{m.original_title}</div>}
                <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-fog-300">
                  <span>{m.year}</span>
                  {runtime(m.runtime) && <span>{runtime(m.runtime)}</span>}
                  <span className="flex items-center gap-1.5">
                    <Star className="h-4 w-4 fill-gold-400 text-gold-400" />
                    <span className="tabular-nums text-fog-100">{m.rating_mean.toFixed(1)}</span>
                    <span className="text-fog-500">({m.rating_count} {plural(m.rating_count, "оцінка", "оцінки", "оцінок")} спільноти)</span>
                  </span>
                  {m.directors[0] && <span className="text-fog-400">Режисер: {m.directors.join(", ")}</span>}
                </div>
                {m.tagline && <p className="mt-6 font-display text-lg italic text-fog-300">«{m.tagline}»</p>}
                {m.overview && <p className="mt-4 max-w-3xl leading-relaxed text-fog-300">{m.overview}</p>}
                {m.cast.length > 0 && <p className="mt-4 text-sm text-fog-500">У ролях: {m.cast.join(", ")}</p>}
              </div>
            ) : (
              <div className="space-y-4"><Skeleton className="h-12 w-2/3" /><Skeleton className="h-4 w-1/2" /><Skeleton className="h-24 w-full" /></div>
            )}
          </div>
        </div>
      </section>

      {m && (
        <section className="container-page grid gap-6 lg:grid-cols-3">
          <div className="card p-6">
            <div className="eyebrow">Ваша оцінка</div>
            {user ? (
              <>
                <div className="mt-4 flex items-center gap-4">
                  <StarRating value={st?.rating ?? null} onChange={(v) => rate.mutate(v)} size={28} />
                  {st?.rating && <span className="font-display text-2xl tabular-nums">{st.rating}</span>}
                </div>
                {m.prediction && !st?.rating && (
                  <p className="mt-4 text-sm text-fog-400">
                    Прогноз моделі: <span className="text-gold-300">{m.prediction.rating.toFixed(1)}★</span>
                    {m.prediction.neighbors && m.prediction.neighbors.count >= 3 && (
                      <> · {m.prediction.neighbors.count} схожих глядачів поставили в середньому {m.prediction.neighbors.mean.toFixed(1)}★</>
                    )}
                  </p>
                )}
                <div className="mt-6 flex flex-wrap gap-2">
                  <button className={clsx("btn-ghost", st?.watchlist && "border-gold-500/50 text-gold-300")} onClick={() => watch.mutate(!st?.watchlist)}>
                    {st?.watchlist ? <BookmarkCheck className="h-4 w-4" /> : <Bookmark className="h-4 w-4" />}
                    {st?.watchlist ? "У списку" : "Подивитися пізніше"}
                  </button>
                  <button className="btn-quiet" onClick={() => hide.mutate(!st?.hidden)} title="Не рекомендувати цей фільм">
                    <EyeOff className="h-4 w-4" /> {st?.hidden ? "Повернути в рекомендації" : "Не цікавить"}
                  </button>
                  {st?.rating && (
                    <button className="btn-quiet" onClick={() => unrate.mutate()} title="Видалити оцінку"><Trash2 className="h-4 w-4" /></button>
                  )}
                </div>
              </>
            ) : (
              <p className="mt-4 text-sm text-fog-400">
                <Link to="/login" className="text-gold-300 hover:underline">Увійдіть</Link>, щоб оцінити фільм і побачити прогноз своєї оцінки.
              </p>
            )}
          </div>

          <div className="card p-6">
            <div className="eyebrow">Емоційний профіль</div>
            <div className="mt-4 space-y-2.5">
              {[...m.emotions].sort((a, b) => b.value - a.value).map((e) => (
                <div key={e.code} className="grid grid-cols-[92px_1fr_34px] items-center gap-3 text-xs">
                  <span className="text-fog-300">{e.name}</span>
                  <Meter value={e.value} color={e.color} />
                  <span className="text-right tabular-nums text-fog-500">{Math.round(e.value * 100)}</span>
                </div>
              ))}
            </div>
            <p className="mt-4 text-[11px] leading-relaxed text-fog-500">
              Zero-shot аналіз опису моделлю Sentence-BERT, поєднаний із жанровим пріором.
            </p>
          </div>

          <div className="card flex flex-col p-6">
            <div className="eyebrow">Найкраще пасує до настрою</div>
            <div className="mt-4 space-y-2">
              {m.contexts.map((c) => (
                <Link key={c.code} to={user ? `/discover?context=${c.code}` : "/register"} className="flex items-center gap-3 rounded-xl bg-ink-800 px-3.5 py-2.5 text-sm transition-colors hover:bg-ink-700">
                  <ContextIcon code={c.code} className="h-4 w-4 text-gold-400" />
                  <span className="flex-1">{c.name}</span>
                  <span className="tabular-nums text-fog-500">{Math.round(c.match * 100)}%</span>
                </Link>
              ))}
            </div>
            <div className="eyebrow mt-6">Оцінки спільноти</div>
            <div className="mt-2 h-24">
              <ResponsiveContainer>
                <BarChart data={hist} margin={{ top: 4, right: 0, left: 0, bottom: 0 }}>
                  <XAxis dataKey="r" {...axis} interval={1} />
                  <Tooltip {...chartTooltip} formatter={(v: number) => [v, "оцінок"]} labelFormatter={(l) => `${l}★`} />
                  <Bar dataKey="c" fill={C.gold400} radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            {m.imdb_id && (
              <a href={`https://www.imdb.com/title/${m.imdb_id}/`} target="_blank" rel="noreferrer" className="mt-4 inline-flex items-center gap-1.5 text-xs text-fog-500 hover:text-fog-300">
                IMDb <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        </section>
      )}

      {m && <div className="container-page mt-6"><WhereToWatch movieId={id} /></div>}

      <section className="container-page mt-16">
        <SectionHeader eyebrow="Схожі за змістом і настроєм" title="Якщо сподобалось" />
        <div className="grid grid-cols-2 gap-x-5 gap-y-9 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
          {similar.data?.map((s) => (
            <div key={s.id} onClick={() => user && api.event({ event_type: "similar_click", movie_id: s.id })}>
              <MovieCard movie={s} />
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
