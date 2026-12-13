import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { ModelInfo } from "../../api/types";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { useAuth } from "../../lib/auth";
import { ContributionBar, WeightsBar } from "../Explanation";
import { Poster } from "../Poster";
import { Spinner } from "../ui";
import { Block } from "./shared";

export function Playground({ defaults }: { defaults: ModelInfo["weights"] }) {
  const { user } = useAuth();
  const [p, setP] = useState({ alpha: defaults.alpha, gamma: defaults.gamma, delta: defaults.delta, kappa: defaults.kappa, adaptive: true, context: "" });
  const tax = useQuery({ queryKey: ["taxonomy"], queryFn: api.taxonomy, staleTime: Infinity });
  const q = useQuery({
    queryKey: ["playground", p],
    queryFn: () => api.recommendations({ ...p, context: p.context || null, limit: 12, log: false }),
    enabled: !!user,
    placeholderData: keepPreviousData,
  });
  const set = (k: keyof typeof p, v: number | boolean | string) => setP((s) => ({ ...s, [k]: v }));

  return (
    <Block
      id="playground"
      eyebrow="Пісочниця"
      title="Змініть гіперпараметри — і подивіться, що станеться"
      note="Запит іде до тієї самої моделі, що й основна підбірка, але не записується в журнал і не впливає на ваш профіль."
    >
      {!user ? (
        <div className="card p-8 text-center text-fog-400">
          <Link to="/login" className="text-gold-300 hover:underline">Увійдіть</Link>, щоб експериментувати з моделлю на власному профілі.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
          <div className="card h-fit space-y-5 p-6">
            <Slider label="α — контент" value={p.alpha} min={0} max={1} step={0.05} onChange={(v) => set("alpha", v)} />
            <Slider label="γ — емоції" value={p.gamma} min={0} max={0.8} step={0.05} onChange={(v) => set("gamma", v)} />
            <Slider label="δ — пріор якості" value={p.delta} min={0} max={8} step={0.25} onChange={(v) => set("delta", v)} />
            <Slider label="κ — довіра до CF" value={p.kappa} min={0.5} max={40} step={0.5} onChange={(v) => set("kappa", v)} />
            <label className="flex items-center gap-3 text-sm text-fog-300">
              <input type="checkbox" checked={p.adaptive} onChange={(e) => set("adaptive", e.target.checked)} className="accent-gold-400" />
              Адаптивні ваги (залежно від n)
            </label>
            <div>
              <div className="mb-2 text-sm text-fog-300">Настрій</div>
              <select value={p.context} onChange={(e) => set("context", e.target.value)} className="input">
                <option value="">без контексту</option>
                {tax.data?.contexts.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
              </select>
            </div>
            {q.data && (
              <div className="border-t border-ink-700 pt-5">
                <div className="eyebrow mb-3">Ефективні ваги</div>
                <WeightsBar weights={q.data.weights} />
                <div className="mt-3 text-[11px] text-fog-500">{q.data.latency_ms.toFixed(0)} мс · {q.data.meta.n_ratings} ваших оцінок</div>
              </div>
            )}
          </div>
          <div className="relative">
            {q.isFetching && <Spinner className="absolute right-2 top-2" />}
            <ol className="space-y-2">
              {q.data?.items.map((m) => (
                <li key={m.id}>
                  <Link to={`/movie/${m.id}`} className="card flex items-center gap-4 p-3 transition-colors hover:border-ink-600">
                    <span className="w-6 text-right text-sm tabular-nums text-fog-500">{m.rank}</span>
                    <div className="w-10 shrink-0"><Poster path={m.poster_path} title={m.title} size="w185" /></div>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm text-fog-100">{m.title} <span className="text-fog-500">{m.year}</span></div>
                      <div className="mt-2 max-w-sm"><ContributionBar contributions={m.explanation.contributions} /></div>
                    </div>
                    <span className="text-sm tabular-nums text-fog-300">{m.score.toFixed(3)}</span>
                  </Link>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </Block>
  );
}

function Slider({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) {
  const [local, setLocal] = useState(value);
  return (
    <div>
      <div className="mb-2 flex justify-between text-sm"><span className="text-fog-300">{label}</span><span className="tabular-nums text-fog-100">{local}</span></div>
      <input
        type="range" min={min} max={max} step={step} value={local}
        onChange={(e) => setLocal(Number(e.target.value))}
        onMouseUp={() => onChange(local)} onTouchEnd={() => onChange(local)} onKeyUp={() => onChange(local)}
        className="w-full accent-gold-400"
      />
    </div>
  );
}
