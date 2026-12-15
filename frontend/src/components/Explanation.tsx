import type { Explanation, Factor, Weights } from "../api/types";
import { FACTOR_ORDER, FACTORS, WEIGHT_TO_FACTOR } from "../lib/format";

/** Адитивна декомпозиція підсумкової оцінки на внески складових. */
export function ContributionBar({ contributions, height = 6 }: { contributions: Record<Factor, number>; height?: number }) {
  const total = FACTOR_ORDER.reduce((s, f) => s + contributions[f], 0) || 1;
  return (
    <div className="flex w-full overflow-hidden rounded-full bg-ink-700" style={{ height }}>
      {FACTOR_ORDER.map((f) =>
        contributions[f] > 0 ? (
          <div key={f} style={{ width: `${(contributions[f] / total) * 100}%`, background: FACTORS[f].color }} title={FACTORS[f].short} />
        ) : null,
      )}
    </div>
  );
}

export function WeightsBar({ weights }: { weights: Weights }) {
  const contributions = Object.fromEntries(
    (Object.keys(WEIGHT_TO_FACTOR) as (keyof Weights)[]).map((k) => [WEIGHT_TO_FACTOR[k], weights[k]]),
  ) as Record<Factor, number>;
  return (
    <div>
      <ContributionBar contributions={contributions} height={8} />
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2">
        {FACTOR_ORDER.map((f) => {
          const key = (Object.keys(WEIGHT_TO_FACTOR) as (keyof Weights)[]).find((k) => WEIGHT_TO_FACTOR[k] === f)!;
          return (
            <div key={f} className="flex items-center gap-2 text-xs text-fog-400" title={FACTORS[f].description}>
              <span className="h-2 w-2 rounded-full" style={{ background: FACTORS[f].color }} />
              {FACTORS[f].short}
              <span className="tabular-nums text-fog-100">{Math.round(weights[key] * 100)}%</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function ExplanationPanel({ explanation, score }: { explanation: Explanation; score: number }) {
  const { contributions } = explanation;
  return (
    <div className="space-y-4">
      <div>
        <div className="eyebrow mb-2">Чому цей фільм</div>
        <ul className="space-y-2">
          {explanation.reasons.map((r, i) => (
            <li key={i} className="flex gap-2.5 text-[13px] leading-snug text-fog-300">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: FACTORS[r.type].color }} />
              {r.text}
            </li>
          ))}
        </ul>
      </div>
      <div>
        <div className="mb-2 flex items-baseline justify-between">
          <span className="eyebrow">Внесок складових</span>
          <span className="shrink-0 pl-2 text-xs tabular-nums text-fog-400" title="Сума внесків складових">r̂ = {score.toFixed(3)}</span>
        </div>
        <ContributionBar contributions={contributions} />
        <div className="mt-2.5 grid grid-cols-1 gap-y-1">
          {FACTOR_ORDER.map((f) => (
            <div key={f} className="flex items-center justify-between text-[11px] text-fog-400">
              <span className="flex items-center gap-1.5">
                <span className="h-1.5 w-1.5 rounded-full" style={{ background: FACTORS[f].color }} />
                {FACTORS[f].short}
              </span>
              <span className="tabular-nums text-fog-300">{contributions[f].toFixed(3)}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
