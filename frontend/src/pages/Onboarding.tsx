import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { ArrowRight, Check } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type { Weights } from "../api/types";
import { WeightsBar } from "../components/Explanation";
import { Poster } from "../components/Poster";
import { StarRating } from "../components/StarRating";
import { Skeleton, Spinner } from "../components/ui";
import { useAuth } from "../lib/auth";

/** Та сама формула адаптивних ваг, що й на сервері (app/ml/hybrid.py) — для наочності. */
function previewWeights(n: number): Weights {
  const alpha = 0.1, beta = n > 0 ? (1.0 * n) / (n + 1) : 0, delta = (4.0 * 3) / (n + 3);
  const total = alpha + beta + delta;
  return { alpha: alpha / total, beta: beta / total, gamma: 0, delta: delta / total };
}

export default function OnboardingPage() {
  const [step, setStep] = useState<1 | 2>(1);
  const [genres, setGenres] = useState<number[]>([]);
  const [ratings, setRatings] = useState<Record<number, number>>({});
  const [busy, setBusy] = useState(false);
  const { refresh, user } = useAuth();
  const navigate = useNavigate();
  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy });
  const movies = useQuery({ queryKey: ["onboarding"], queryFn: api.onboardingMovies, enabled: step === 2 });
  const n = Object.keys(ratings).length;

  const toggleGenre = (id: number) => setGenres((g) => (g.includes(id) ? g.filter((x) => x !== id) : [...g, id]));

  const rate = async (movieId: number, value: number) => {
    setRatings((r) => ({ ...r, [movieId]: value }));
    await api.rate(movieId, value);
  };

  const finish = async () => {
    setBusy(true);
    await api.completeOnboarding();
    await refresh();
    navigate("/discover");
  };

  return (
    <div className="container-page py-14">
      <div className="mb-10 flex items-center gap-3 text-xs text-fog-500">
        {[1, 2].map((s) => (
          <div key={s} className="flex items-center gap-3">
            <span className={clsx("flex h-6 w-6 items-center justify-center rounded-full border", step >= s ? "border-gold-400 text-gold-300" : "border-ink-700")}>
              {step > s ? <Check className="h-3.5 w-3.5" /> : s}
            </span>
            <span className={step === s ? "text-fog-100" : ""}>{s === 1 ? "Улюблені жанри" : "Оцініть кілька фільмів"}</span>
            {s === 1 && <span className="h-px w-10 bg-ink-700" />}
          </div>
        ))}
      </div>

      {step === 1 && (
        <div className="animate-fade-up">
          <h1 className="h-display text-4xl sm:text-5xl">Вітаємо, {user?.display_name}.</h1>
          <p className="mt-3 max-w-xl text-fog-400">
            Оберіть хоча б три жанри, які вам подобаються. Це стартова точка: далі система вчитиметься з ваших оцінок.
          </p>
          <div className="mt-10 flex flex-wrap gap-2.5">
            {tax.isLoading && Array.from({ length: 12 }).map((_, i) => <Skeleton key={i} className="h-10 w-28 rounded-full" />)}
            {tax.data?.genres.filter((g) => g.count >= 15).map((g) => (
              <button
                key={g.id}
                onClick={() => toggleGenre(g.id)}
                className={clsx("chip px-4 py-2.5 text-sm", genres.includes(g.id) && "chip-active")}
              >
                {genres.includes(g.id) && <Check className="h-3.5 w-3.5" />}
                {g.name}
              </button>
            ))}
          </div>
          <button
            className="btn-primary mt-12 px-6 py-3"
            disabled={genres.length < 3}
            onClick={async () => { await api.setPreferences(genres); setStep(2); }}
          >
            Далі <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      )}

      {step === 2 && (
        <div className="animate-fade-up">
          <div className="grid gap-10 lg:grid-cols-[1fr_320px]">
            <div>
              <h1 className="h-display text-4xl">Що з цього ви бачили?</h1>
              <p className="mt-3 max-w-xl text-fog-400">
                Ці фільми обрано методом активного навчання: їх бачило багато людей, а думки про них розходяться.
                Тому кожна оцінка найкраще розрізняє смаки. Пропускайте ті, що не дивились.
              </p>
              <div className="mt-10 grid grid-cols-2 gap-x-5 gap-y-8 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5">
                {movies.isLoading && Array.from({ length: 15 }).map((_, i) => <Skeleton key={i} className="aspect-[2/3]" />)}
                {movies.data?.map((m) => (
                  <div key={m.id}>
                    <Poster path={m.poster_path} title={m.title} className={clsx("transition", ratings[m.id] && "ring-2 ring-gold-400/70")} />
                    <div className="mt-2.5 line-clamp-1 text-sm">{m.title}</div>
                    <div className="mb-2 text-xs text-fog-500">{m.year}</div>
                    <StarRating value={ratings[m.id] ?? null} onChange={(v) => rate(m.id, v)} size={18} />
                  </div>
                ))}
              </div>
            </div>
            <aside className="lg:sticky lg:top-24 lg:self-start">
              <div className="card p-6">
                <div className="eyebrow">Оцінено</div>
                <div className="mt-2 font-display text-5xl">{n}</div>
                <p className="mt-3 text-sm text-fog-400">
                  {n < 5 ? "Порада: 5–10 оцінок достатньо для якісної першої підбірки." : "Чудово! Модель уже має добре уявлення про ваш смак."}
                </p>
                <div className="mt-6">
                  <div className="eyebrow mb-3">Як зараз зважено модель</div>
                  <WeightsBar weights={previewWeights(n)} />
                  <p className="mt-4 text-xs leading-relaxed text-fog-500">
                    З кожною оцінкою довіра до колаборативної моделі зростає (β·n/(n+κ)), а вплив загальної популярності згасає.
                  </p>
                </div>
                <button className="btn-primary mt-6 w-full py-3" onClick={finish} disabled={busy}>
                  {busy && <Spinner />}
                  {n === 0 ? "Пропустити" : "Показати мою підбірку"}
                </button>
              </div>
            </aside>
          </div>
        </div>
      )}
    </div>
  );
}
