import { keepPreviousData, useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { GridSkeleton, MovieCard } from "../components/MovieCard";
import { EmptyState, ErrorState, Spinner } from "../components/ui";
import { useDebounced } from "../hooks/useDebounced";
import { plural } from "../lib/format";

const SORTS = [
  { value: "popular", label: "Популярні" },
  { value: "rating", label: "Найкраще оцінені" },
  { value: "newest", label: "Новіші" },
  { value: "oldest", label: "Старіші" },
  { value: "title", label: "За назвою" },
];
const SIZE = 30;

export default function CatalogPage() {
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(params.get("q") ?? "");
  const q = useDebounced(text.trim(), 400);
  const genre = params.get("genre") ? Number(params.get("genre")) : null;
  const emotion = params.get("emotion");
  const sort = params.get("sort") ?? "popular";
  const page = Number(params.get("page") ?? 1);

  const update = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) {
      if (v === null) next.delete(k);
      else next.set(k, v);
    }
    if (!("page" in patch)) next.delete("page");
    setParams(next, { replace: true });
  };
  useEffect(() => {
    if ((params.get("q") ?? "") !== q) update({ q: q || null });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy });
  const movies = useQuery({
    queryKey: ["movies", q, genre, emotion, sort, page],
    queryFn: () => api.movies({ q, genre, emotion, sort, page, size: SIZE }),
    placeholderData: keepPreviousData,
  });
  const pages = movies.data ? Math.ceil(movies.data.total / SIZE) : 1;

  return (
    <div className="container-page py-12">
      <div className="eyebrow">Каталог</div>
      <h1 className="h-display mt-3 text-4xl sm:text-5xl">Усі фільми</h1>

      <div className="mt-8 flex flex-col gap-4 lg:flex-row lg:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-fog-500" />
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Назва або зміст: «подорож у часі», «пограбування банку», «дружба з роботом»"
            className="input rounded-2xl pl-11"
          />
        </div>
        <select value={sort} onChange={(e) => update({ sort: e.target.value })} className="input w-auto rounded-2xl pr-10" disabled={Boolean(q)}>
          {SORTS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
        </select>
      </div>

      <div className="scrollbar-none -mx-5 mt-5 flex gap-2 overflow-x-auto px-5 sm:mx-0 sm:flex-wrap sm:px-0">
        <button onClick={() => update({ genre: null })} className={clsx("chip shrink-0", !genre && "chip-active")}>Усі жанри</button>
        {tax.data?.genres.filter((g) => g.count >= 10).map((g) => (
          <button key={g.id} onClick={() => update({ genre: String(g.id) })} className={clsx("chip shrink-0", genre === g.id && "chip-active")}>
            {g.name}
          </button>
        ))}
      </div>
      <div className="scrollbar-none -mx-5 mt-3 flex gap-2 overflow-x-auto px-5 sm:mx-0 sm:flex-wrap sm:px-0">
        <span className="shrink-0 self-center pr-1 text-xs text-fog-500">Емоція:</span>
        {tax.data?.emotions.map((e) => (
          <button
            key={e.code}
            onClick={() => update({ emotion: emotion === e.code ? null : e.code })}
            className={clsx("chip shrink-0", emotion === e.code && "chip-active")}
          >
            <span className="h-2 w-2 rounded-full" style={{ background: e.color }} />
            {e.name}
          </button>
        ))}
      </div>

      <div className="mb-6 mt-8 flex items-center justify-between text-sm text-fog-400">
        <span>
          {movies.data && <>{movies.data.total} {plural(movies.data.total, "фільм", "фільми", "фільмів")}</>}
          {movies.data?.semantic && <span className="ml-2 text-xs text-gold-400/80">· включно зі смисловим пошуком за описом</span>}
        </span>
        {movies.isFetching && <Spinner className="text-fog-500" />}
      </div>

      {movies.isLoading && <GridSkeleton n={18} />}
      {movies.error && <ErrorState error={movies.error} />}
      {movies.data?.items.length === 0 && <EmptyState title="Нічого не знайдено" text="Спробуйте змінити запит або фільтри." />}
      {movies.data && (
        <div className={clsx("grid grid-cols-2 gap-x-5 gap-y-9 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-6", movies.isFetching && "opacity-60")}>
          {movies.data.items.map((m) => <MovieCard key={m.id} movie={m} />)}
        </div>
      )}

      {pages > 1 && (
        <div className="mt-14 flex items-center justify-center gap-3">
          <button className="btn-ghost" disabled={page <= 1} onClick={() => update({ page: String(page - 1) })}>
            <ChevronLeft className="h-4 w-4" /> Назад
          </button>
          <span className="text-sm tabular-nums text-fog-400">{page} / {pages}</span>
          <button className="btn-ghost" disabled={page >= pages} onClick={() => update({ page: String(page + 1) })}>
            Далі <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      )}
    </div>
  );
}
