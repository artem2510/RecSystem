import clsx from "clsx";
import { Info, Star } from "lucide-react";
import { type MouseEvent, type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { MovieCard as Movie, RecommendedMovie } from "../api/types";
import { FACTORS } from "../lib/format";
import { ExplanationPanel } from "./Explanation";
import { Poster } from "./Poster";

export function MovieCard({ movie, className, footer }: { movie: Movie; className?: string; footer?: ReactNode }) {
  return (
    <Link to={`/movie/${movie.id}`} className={clsx("group block animate-fade-up", className)}>
      <Poster path={movie.poster_path} title={movie.title} className="ring-1 ring-ink-700/60 transition duration-300 group-hover:ring-gold-500/50" />
      <div className="mt-3 space-y-1">
        <div className="line-clamp-1 text-sm font-medium text-fog-100 transition-colors group-hover:text-gold-300">{movie.title}</div>
        <div className="flex items-center gap-2 text-xs text-fog-500">
          {movie.year && <span>{movie.year}</span>}
          {movie.genres[0] && <span className="line-clamp-1">· {movie.genres.slice(0, 2).join(", ")}</span>}
        </div>
        {footer ?? (
          <div className="flex items-center gap-1 text-xs text-fog-400">
            <Star className="h-3 w-3 fill-gold-500 text-gold-500" />
            <span className="tabular-nums">{movie.rating_mean.toFixed(1)}</span>
            <span className="text-fog-500">· {movie.rating_count}</span>
          </div>
        )}
      </div>
    </Link>
  );
}

/** Картка рекомендації: відсоток збігу, головна причина та розгорнуте пояснення (FR-06). */
export function RecommendationCard({ movie, recommendationId, context }: {
  movie: RecommendedMovie; recommendationId: number | null; context: string | null;
}) {
  const [open, setOpen] = useState(false);
  const e = movie.explanation;
  const toggle = (ev: MouseEvent) => {
    ev.preventDefault();
    if (!open) api.event({ event_type: "explanation_open", movie_id: movie.id, recommendation_id: recommendationId, context });
    setOpen((o) => !o);
  };
  return (
    <div className={clsx("group relative animate-fade-up", open && "z-30")} style={{ animationDelay: `${movie.rank * 25}ms` }}>
      <Link
        to={`/movie/${movie.id}`}
        onClick={() => api.event({ event_type: "rec_click", movie_id: movie.id, recommendation_id: recommendationId, context })}
        className="block"
      >
        <div className="relative">
          <Poster path={movie.poster_path} title={movie.title} className="ring-1 ring-ink-700/60 transition duration-300 group-hover:ring-gold-500/50" />
          <div className="absolute left-2.5 top-2.5 rounded-full bg-ink-950/80 px-2 py-0.5 text-[11px] font-semibold tabular-nums text-gold-300 backdrop-blur">
            {Math.round(Math.min(Math.max(movie.match ?? movie.score, 0), 1) * 100)}% збіг
          </div>
        </div>
        <div className="mt-3">
          <div className="line-clamp-1 text-sm font-medium transition-colors group-hover:text-gold-300">{movie.title}</div>
          <div className="mt-0.5 text-xs text-fog-500">
            {movie.year} · {movie.genres.slice(0, 2).join(", ")}
          </div>
        </div>
      </Link>
      <button
        onClick={toggle}
        className="mt-2 flex w-full items-start gap-2 rounded-lg text-left text-xs leading-snug text-fog-400 transition-colors hover:text-fog-100"
        aria-expanded={open}
      >
        <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: FACTORS[e.dominant_factor].color }} />
        <span className="line-clamp-2 flex-1">{e.summary}</span>
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
      </button>
      {open && (
        <div className="absolute inset-x-0 top-full z-20 mt-2 rounded-2xl border border-ink-700 bg-ink-850 p-4 shadow-card">
          <ExplanationPanel explanation={e} score={movie.match ?? movie.score} />
        </div>
      )}
    </div>
  );
}

export function GridSkeleton({ n = 12 }: { n?: number }) {
  return (
    <div className="grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
      {Array.from({ length: n }).map((_, i) => (
        <div key={i}>
          <div className="skeleton aspect-[2/3] rounded-xl" />
          <div className="skeleton mt-3 h-3.5 w-3/4 rounded" />
          <div className="skeleton mt-2 h-3 w-1/2 rounded" />
        </div>
      ))}
    </div>
  );
}
