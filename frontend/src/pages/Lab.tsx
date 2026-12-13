import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Evaluation } from "../api/types";
import {
  Calibration, ColdStart, ContextClassifier, ContextEffect, Diversity, EmotionValidation, MethodsTable, RatingPrediction,
} from "../components/lab/Experiments";
import { LoadTestBlock } from "../components/lab/LoadTest";
import { Architecture, Online } from "../components/lab/Overview";
import { Playground } from "../components/lab/Playground";
import { ErrorState, Skeleton, Stat } from "../components/ui";
import { pct } from "../lib/format";

export default function LabPage() {
  const ev = useQuery({ queryKey: ["evaluation"], queryFn: api.evaluation, staleTime: Infinity });
  const load = useQuery({ queryKey: ["load-test"], queryFn: api.loadTest, staleTime: Infinity, retry: false });
  const model = useQuery({ queryKey: ["model-info"], queryFn: api.modelInfo });
  const online = useQuery({ queryKey: ["online"], queryFn: api.online });
  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy, staleTime: Infinity });

  if (ev.error) return <div className="container-page py-20"><ErrorState error={ev.error} /></div>;
  const e: Evaluation = ev.data;
  const ctxName = (code: string) => tax.data?.contexts.find((c) => c.code === code)?.name ?? code;

  return (
    <div className="container-page py-12">
      <div className="eyebrow">Дослідження</div>
      <h1 className="h-display mt-3 max-w-3xl text-4xl sm:text-5xl">Як працює і наскільки точна модель</h1>
      <p className="mt-4 max-w-2xl text-fog-400">
        Відтворювані офлайн-експерименти на MovieLens (610 глядачів, оцінки 1996–2018) з метаданими TMDB.
        Усі числа нижче отримано скриптом <code className="text-fog-200">pipeline/evaluate.py</code> з фіксованим seed = 42. Параметри підбиралися лише на валідаційних даних, підсумкові метрики пораховано на тестових.
      </p>

      <nav className="mt-8 flex flex-wrap gap-2 text-sm">
        {[["#arch", "Архітектура"], ["#e1", "Порівняння методів"], ["#e2", "Холодний старт"], ["#e9", "Калібрування"], ["#e4", "Різноманітність"], ["#e5", "Прогноз оцінок"], ["#e6", "Емоції"], ["#e10", "Вплив контексту"], ["#e7", "Класифікатор настрою"], ["#load", "Навантаження"], ["#online", "Онлайн"], ["#playground", "Пісочниця"]].map(([h, l]) => (
          <a key={h} href={h} className="chip">{l}</a>
        ))}
      </nav>

      {!e ? (
        <div className="mt-10 space-y-6">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-72" />)}</div>
      ) : (
        <>
          <section className="mt-10 grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat label="Глядачів" value={e.dataset.users} hint="спільнота MovieLens" />
            <Stat label="Фільмів" value={e.dataset.items.toLocaleString("uk")} hint="з описами TMDB" />
            <Stat label="Оцінок" value={e.dataset.ratings.toLocaleString("uk")} hint={`щільність матриці ${pct(e.dataset.density, 1)}`} />
            <Stat label="Час експериментів" value={`${Math.round(e.total_seconds)} с`} hint={`згенеровано ${new Date(e.generated_at).toLocaleDateString("uk")}`} />
          </section>

          <Architecture model={model.data} />
          <MethodsTable e={e} />
          <ColdStart e={e} />
          <Calibration e={e} />
          <Diversity e={e} />
          <RatingPrediction e={e} />
          <EmotionValidation e={e} />
          <ContextEffect e={e} />
          <ContextClassifier e={e} ctxName={ctxName} />
        </>
      )}

      {load.data && <LoadTestBlock data={load.data} />}
      <Online data={online.data} ctxName={ctxName} />
      {model.data && <Playground defaults={model.data.weights} />}
    </div>
  );
}
