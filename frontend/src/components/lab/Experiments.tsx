import clsx from "clsx";
import { Fragment, useState } from "react";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from "recharts";
import type { Evaluation } from "../../api/types";
import { count, pct } from "../../lib/format";
import { alpha, C } from "../../lib/palette";
import { axis, chartTooltip, Stat } from "../ui";
import { Block, f3, METHOD_COLORS, MiniChart } from "./shared";

export function MethodsTable({ e }: { e: Evaluation }) {
  const [k, setK] = useState(10);
  const methods = e.e1_methods.methods as Record<string, Record<string, number | string>>;
  const sig = e.e1_methods.significance_vs_hybrid_adaptive as Record<string, { mean_diff: number; ci95: [number, number]; p_holm: number; significant: boolean }>;
  const cols = ["precision", "recall", "ndcg", "map", "hit"];
  const ndcg = (key: string) => methods[key]["ndcg@10"] as number;
  const best: Record<string, number> = {};
  for (const c of cols) best[c] = Math.max(...Object.values(methods).map((m) => m[`${c}@${k}`] as number));
  const chart = Object.entries(methods).map(([key, m]) => ({ key, label: m.label as string, v: m[`ndcg@${k}`] as number }));

  return (
    <Block
      id="e1"
      eyebrow="Експеримент 1"
      title="Порівняння методів на «теплих» користувачах"
      note={<>Для кожного користувача випадкові 20 % оцінок приховано. Релевантні — приховані оцінки ≥ 4★. Значущість — парний критерій Вілкоксона за NDCG@10 відносно адаптивного гібрида з поправкою Голма на множинні порівняння; ✱ — p &lt; 0.05.</>}
    >
      <div className="mb-4 flex gap-2">
        {e.protocol.ks.map((x: number) => (
          <button key={x} onClick={() => setK(x)} className={clsx("chip", k === x && "chip-active")}>K = {x}</button>
        ))}
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full min-w-[760px] text-sm">
          <thead>
            <tr className="border-b border-ink-700 text-left text-xs text-fog-500">
              <th className="px-5 py-3 font-normal">Метод</th>
              <th className="px-3 py-3 text-right font-normal">Precision@{k}</th>
              <th className="px-3 py-3 text-right font-normal">Recall@{k}</th>
              <th className="px-3 py-3 text-right font-normal">NDCG@{k}</th>
              <th className="px-3 py-3 text-right font-normal">MAP@{k}</th>
              <th className="px-3 py-3 text-right font-normal">HitRate@{k}</th>
              <th className="px-5 py-3 text-right font-normal">p (Вілкоксон)</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(methods).map(([key, m]) => (
              <tr key={key} className={clsx("border-b border-ink-800 last:border-0", key === "hybrid_adaptive" && "bg-gold-500/5")}>
                <td className="px-5 py-3">
                  <span className="mr-2 inline-block h-2 w-2 rounded-full" style={{ background: METHOD_COLORS[key] }} />
                  <span className={key === "hybrid_adaptive" ? "text-gold-300" : "text-fog-200"}>{m.label as string}</span>
                </td>
                {cols.map((c) => {
                  const v = m[`${c}@${k}`] as number;
                  return <td key={c} className={clsx("px-3 py-3 text-right tabular-nums", v === best[c] ? "font-semibold text-fog-100" : "text-fog-400")}>{f3(v)}</td>;
                })}
                <td className="px-5 py-3 text-right text-xs tabular-nums text-fog-500">
                  {sig[key] ? (
                    <span title={`Δ NDCG@10 = ${sig[key].mean_diff.toFixed(4)}, 95% ДІ [${sig[key].ci95.map((x) => x.toFixed(4)).join("; ")}]`}>
                      {sig[key].p_holm < 1e-4 ? "< 0.0001" : sig[key].p_holm.toFixed(3)} {sig[key].significant && "✱"}
                    </span>
                  ) : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_1fr]">
        <div className="card p-6">
          <div className="eyebrow mb-3">NDCG@{k}</div>
          <div className="h-[280px]">
            <ResponsiveContainer>
              <BarChart data={chart} layout="vertical" margin={{ left: 10 }}>
                <CartesianGrid horizontal={false} stroke={C.ink800} />
                <XAxis type="number" {...axis} />
                <YAxis type="category" dataKey="label" {...axis} width={180} />
                <Tooltip {...chartTooltip} formatter={(v: number) => v.toFixed(4)} />
                <Bar dataKey="v" name="NDCG" radius={[0, 4, 4, 0]} shape={(p: { x?: number; y?: number; width?: number; height?: number; payload?: { key: string } }) => (
                  <rect x={p.x} y={p.y} width={p.width} height={p.height} rx={3} fill={METHOD_COLORS[p.payload?.key ?? ""]} />
                )} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card p-6 text-sm leading-relaxed text-fog-300">
          <div className="eyebrow mb-3">Висновки</div>
          <ul className="space-y-3">
            <li>Неявна CF (iALS) — найсильніша окрема складова; MF на явних оцінках добре прогнозує <i>значення</i> оцінки (RMSE), але погано <i>ранжує</i>: вона не враховує, які фільми людина взагалі обирає дивитися.</li>
            <li>Адаптивні ваги дають на {pct(ndcg("hybrid_adaptive") / ndcg("hybrid_report") - 1)} вищий NDCG@10, ніж фіксовані 0.45 / 0.35 з початкового проєкту: за сталих ваг слабша на «теплих» користувачах контентна складова переважає колаборативний сигнал.</li>
            <li>Різниця з чистим iALS ({(ndcg("hybrid_adaptive") - ndcg("ials")).toFixed(3)}) {sig.ials.significant ? "статистично значуща" : "статистично не значуща"}. Гібрид не точніший за iALS для користувачів з довгою історією; його перевага — холодний старт (експеримент 2), емоційний контекст і пояснення.</li>
            <li>Порівняно з варіантом, де контентна вага стала, згасання α змінює NDCG@10 на {(ndcg("hybrid_adaptive") - ndcg("hybrid_const_alpha")).toFixed(3)} ({sig.hybrid_const_alpha.significant ? "значуще" : "не значуще на тесті"}).</li>
          </ul>
        </div>
      </div>
    </Block>
  );
}

export function ColdStart({ e }: { e: Evaluation }) {
  const d = e.e2_cold_start;
  const keys = Object.keys(d["ndcg@10"]);
  const wins = (other: string) =>
    d.n_ratings.filter((n: number) => { const s = d.significance[`${other}@${n}`]; return s?.significant && s.mean_diff > 0; }).join(", ");
  const data = d.n_ratings.map((n: number, i: number) => Object.fromEntries([["n", n], ...keys.map((k) => [k, d["ndcg@10"][k][i]])]));
  return (
    <Block
      id="e2"
      eyebrow="Експеримент 2"
      title="Холодний старт: якість залежно від кількості оцінок"
      note={<>{d.n_users} тестових користувачів «стають новими»: модель бачить лише їх перші n оцінок (fold-in без перенавчання), ранжування оцінюється на решті.</>}
    >
      <div className="card p-6">
        <div className="h-[340px]">
          <ResponsiveContainer>
            <LineChart data={data} margin={{ right: 20 }}>
              <CartesianGrid stroke={C.ink800} />
              <XAxis dataKey="n" {...axis} label={{ value: "оцінок у профілі, n", position: "insideBottom", offset: 2, fill: C.fog500, fontSize: 11 }} height={44} />
              <YAxis {...axis} width={44} tickFormatter={(v) => v.toFixed(2)} />
              <Tooltip {...chartTooltip} formatter={(v: number, k: string) => [v.toFixed(4), d.labels[k] ?? k]} labelFormatter={(l) => `n = ${l}`} />
              <Legend verticalAlign="top" height={32} formatter={(k) => d.labels[k] ?? k} wrapperStyle={{ fontSize: 12 }} />
              {keys.map((k) => (
                <Line key={k} dataKey={k} stroke={METHOD_COLORS[k]} strokeWidth={k === "hybrid_adaptive" ? 3 : 1.5} dot={{ r: k === "hybrid_adaptive" ? 4 : 2 }} strokeDasharray={k === "popularity" ? "5 4" : undefined} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
        <p className="mt-5 border-t border-ink-700 pt-5 text-sm leading-relaxed text-fog-300">
          Адаптивний гібрид значуще кращий за iALS при n = {wins("ials")} і за популярність при n = {wins("popularity")} (Вілкоксон, поправка Голма).
          Для зовсім нових користувачів (n ≤ 2) він не кращий за звичайну популярність; різниця статистично не значуща.
        </p>
      </div>
    </Block>
  );
}

export function Calibration({ e }: { e: Evaluation }) {
  const c = e.e9_calibration;
  const s = e.e3_sensitivity;
  return (
    <Block
      id="e9"
      eyebrow="Експерименти 3 і 9"
      title="Калібрування та чутливість гіперпараметрів"
      note={<>Сітковий пошук ({c.n_configs} конфігурацій) на валідаційних даних; цільова функція — {c.objective}, за умови α ≥ 0.1, щоб зберегти пояснення «схоже на те, що ви оцінили». Згасання контентної ваги (κα) підвищує її з {c.best_const_alpha.objective.toFixed(4)} до {c.best_with_content.objective.toFixed(4)}.</>}
    >
      <div className="grid gap-6 lg:grid-cols-3">
        <MiniChart title="Контентна вага α" data={c.alpha_sweep.map((x: { alpha: number; objective: number }) => ({ x: x.alpha, y: x.objective }))} xLabel="α" />
        <MiniChart title="Швидкість довіри до CF, κ" data={s.kappa.map((x: { kappa: number; "ndcg@10": number }) => ({ x: x.kappa, y: x["ndcg@10"] }))} xLabel="κ" />
        <MiniChart title="Пріор якості δ" data={s.delta.map((x: { delta: number; "ndcg@10": number }) => ({ x: x.delta, y: x["ndcg@10"] }))} xLabel="δ" />
      </div>
      <div className="card mt-6 overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead>
            <tr className="border-b border-ink-700 text-left text-xs text-fog-500">
              <th className="px-5 py-3 font-normal">#</th>
              <th className="px-3 py-3 text-right font-normal">α</th>
              <th className="px-3 py-3 text-right font-normal">δ</th>
              <th className="px-3 py-3 text-right font-normal">κ</th>
              <th className="px-3 py-3 text-right font-normal">κ<sub>q</sub></th>
              <th className="px-3 py-3 text-right font-normal">κ<sub>α</sub></th>
              <th className="px-5 py-3 text-right font-normal">цільова функція</th>
            </tr>
          </thead>
          <tbody>
            {c.top.slice(0, 6).map((r: Record<string, number>, i: number) => (
              <tr key={i} className="border-b border-ink-800 tabular-nums last:border-0">
                <td className="px-5 py-2.5 text-fog-500">{i + 1}</td>
                <td className="px-3 py-2.5 text-right text-fog-300">{r.alpha}</td>
                <td className="px-3 py-2.5 text-right text-fog-300">{r.delta}</td>
                <td className="px-3 py-2.5 text-right text-fog-300">{r.kappa}</td>
                <td className="px-3 py-2.5 text-right text-fog-300">{r.kappa_prior}</td>
                <td className="px-3 py-2.5 text-right text-fog-300">{r.kappa_alpha ?? "∞"}</td>
                <td className="px-5 py-2.5 text-right text-fog-100">{r.objective.toFixed(4)}</td>
              </tr>
            ))}
            <tr className="bg-gold-500/5 tabular-nums">
              <td className="px-5 py-2.5 text-gold-300">обрано</td>
              <td className="px-3 py-2.5 text-right">{c.best_with_content.alpha}</td>
              <td className="px-3 py-2.5 text-right">{c.best_with_content.delta}</td>
              <td className="px-3 py-2.5 text-right">{c.best_with_content.kappa}</td>
              <td className="px-3 py-2.5 text-right">{c.best_with_content.kappa_prior}</td>
              <td className="px-3 py-2.5 text-right">{c.best_with_content.kappa_alpha ?? "∞"}</td>
              <td className="px-5 py-2.5 text-right text-gold-300">{c.best_with_content.objective.toFixed(4)}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </Block>
  );
}

export function Diversity({ e }: { e: Evaluation }) {
  const rows = e.e4_mmr as { lambda: number; "ndcg@10": number; "ild@10": number; "coverage@10": number; "novelty@10": number }[];
  const data = rows.map((r) => ({ lambda: r.lambda, ndcg: r["ndcg@10"], ild: r["ild@10"] }));
  return (
    <Block
      id="e4"
      eyebrow="Експеримент 4"
      title="Точність проти різноманітності (MMR)"
      note="Maximal Marginal Relevance перебудовує список: кожен наступний фільм обирається як λ·релевантність − (1−λ)·макс. схожість з уже обраними. ILD — середня попарна косинусна відстань ембедингів у топ-10. Значення λ за замовчуванням — найменше, за якого NDCG@10 на валідації втрачає не більше 5 %."
    >
      <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <div className="card p-6">
          <div className="h-[280px]">
            <ResponsiveContainer>
              <ScatterChart margin={{ right: 20, bottom: 10 }}>
                <CartesianGrid stroke={C.ink800} />
                <XAxis type="number" dataKey="ild" name="ILD@10" {...axis} domain={["auto", "auto"]} tickFormatter={(v) => v.toFixed(2)} label={{ value: "різноманітність ILD@10 →", position: "insideBottom", offset: -6, fill: C.fog500, fontSize: 11 }} height={40} />
                <YAxis type="number" dataKey="ndcg" name="NDCG@10" {...axis} domain={["auto", "auto"]} width={48} tickFormatter={(v) => v.toFixed(3)} />
                <ZAxis range={[70, 70]} />
                <Tooltip {...chartTooltip} formatter={(v: number) => v.toFixed(4)} labelFormatter={() => ""} />
                <Scatter data={data} fill={C.gold400} line={{ stroke: alpha(C.gold400, 0.33) }} />
              </ScatterChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-ink-700 text-left text-xs text-fog-500">
                <th className="px-5 py-3 font-normal">λ</th>
                <th className="px-3 py-3 text-right font-normal">NDCG</th>
                <th className="px-3 py-3 text-right font-normal">ILD</th>
                <th className="px-3 py-3 text-right font-normal">Покриття</th>
                <th className="px-5 py-3 text-right font-normal">Новизна</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.lambda} className={clsx("border-b border-ink-800 tabular-nums last:border-0", r.lambda === e.protocol.hybrid.mmr_lambda && "bg-gold-500/5")}>
                  <td className="px-5 py-2.5 text-fog-300">{r.lambda}</td>
                  <td className="px-3 py-2.5 text-right">{r["ndcg@10"].toFixed(3)}</td>
                  <td className="px-3 py-2.5 text-right">{r["ild@10"].toFixed(3)}</td>
                  <td className="px-3 py-2.5 text-right">{pct(r["coverage@10"], 1)}</td>
                  <td className="px-5 py-2.5 text-right">{r["novelty@10"].toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </Block>
  );
}

export function RatingPrediction({ e }: { e: Evaluation }) {
  const d = e.e5_rating_prediction;
  const rows = d.factors as { factors: number; rmse: number; mae: number; train_seconds: number }[];
  return (
    <Block
      id="e5"
      eyebrow="Експеримент 5"
      title="Прогноз оцінки: матрична факторизація"
      note="Biased MF з навчанням ALS-WR використовується для показу «прогнозована оцінка ★» у поясненнях. Порівняння з базовими лініями: глобальне середнє та моделі зміщень (μ + bᵤ + bᵢ)."
    >
      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <MiniChart title="RMSE на тестовій вибірці" data={rows.map((r) => ({ x: r.factors, y: r.rmse }))} xLabel="факторів" yLabel="RMSE" />
        <div className="card p-6">
          <dl className="space-y-4 text-sm">
            <Row k="Глобальне середнє" a={d.baselines.global_mean.rmse} b={d.baselines.global_mean.mae} />
            <Row k="Зміщення μ + bᵤ + bᵢ" a={d.baselines.bias_only.rmse} b={d.baselines.bias_only.mae} />
            {(() => {
              const best = rows.reduce((x, y) => (y.rmse < x.rmse ? y : x));
              return <Row k={`MF, ${best.factors} факторів`} a={best.rmse} b={best.mae} hl />;
            })()}
          </dl>
          <div className="mt-4 text-[11px] text-fog-500">RMSE / MAE у зірках, шкала 0.5–5</div>
        </div>
      </div>
    </Block>
  );
}

const Row = ({ k, a, b, hl }: { k: string; a: number; b: number; hl?: boolean }) => (
  <div className="flex items-baseline justify-between gap-4">
    <dt className={hl ? "text-gold-300" : "text-fog-400"}>{k}</dt>
    <dd className="tabular-nums text-fog-100">{a.toFixed(4)} <span className="text-fog-500">/ {b.toFixed(4)}</span></dd>
  </div>
);

export function EmotionValidation({ e }: { e: Evaluation }) {
  const d = e.e6_emotion_validation;
  const data = d.per_emotion.map((x: Record<string, number | string>) => ({ name: x.name, text: x.text, genre: x.genre_prior, fused: x.fused }));
  return (
    <Block
      id="e6"
      eyebrow="Експеримент 6"
      title="Валідація емоційних профілів фільмів"
      note={<>Емоційні профілі будуються без ручної розмітки: косинус SBERT-ембедингу опису до емоційних прототипів, злитий з жанровим пріором. Перевірка — ROC-AUC проти незалежних тегів спільноти MovieLens ({count(d.n_tagged_movies, "фільм", "фільми", "фільмів")} з тегами на кшталт «feel-good», «dark», «thought-provoking»).</>}
    >
      <div className="card p-6">
        <div className="mb-4 flex flex-wrap gap-6 text-sm">
          <span className="text-fog-400">Macro AUC: текст <b className="text-fog-100">{d.macro_auc.text.toFixed(3)}</b></span>
          <span className="text-fog-400">жанри <b className="text-fog-100">{d.macro_auc.genre_prior.toFixed(3)}</b></span>
          <span className="text-fog-400">злиття <b className="text-gold-300">{d.macro_auc.fused.toFixed(3)}</b></span>
          <span className="text-fog-500">(0.5 — випадкове вгадування)</span>
        </div>
        <div className="h-[300px]">
          <ResponsiveContainer>
            <BarChart data={data} barGap={2}>
              <CartesianGrid vertical={false} stroke={C.ink800} />
              <XAxis dataKey="name" {...axis} interval={0} tick={{ fill: C.fog500, fontSize: 10 }} />
              <YAxis {...axis} domain={[0.4, 1]} width={40} />
              <Tooltip {...chartTooltip} formatter={(v: number) => v.toFixed(3)} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar name="Текст (SBERT)" dataKey="text" fill={C.blue} radius={[3, 3, 0, 0]} />
              <Bar name="Жанровий пріор" dataKey="genre" fill={C.ink500} radius={[3, 3, 0, 0]} />
              <Bar name="Злиття 0.6 / 0.4" dataKey="fused" fill={C.gold400} radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </Block>
  );
}

export function ContextEffect({ e }: { e: Evaluation }) {
  const d = e.e10_context_effect;
  const [off, on] = d.curve as { target_share: number; avoid_share: number; "ndcg@10": number }[];
  const rows = d.per_context as { context: string; name: string; without: number; with: number }[];
  const flat = rows.filter((r) => r.with <= r.without);
  return (
    <Block
      id="e10"
      eyebrow="Експеримент 10"
      title="Чи справді настрій змінює підбірку"
      note={<>Для {d.n_users} користувачів і кожного з восьми намірів побудовано топ-10 з контекстом (γ = {d.chosen_gamma}) і без нього. Перевірка — теги спільноти MovieLens, яких модель не бачила: яка частка фільмів з тегами має тег цільової або небажаної емоції.</>}
    >
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat label="Цільові емоції" value={`${pct(off.target_share)} → ${pct(on.target_share)}`} hint={`p ${d.significance.target.p_holm < 1e-4 ? "< 0.0001" : `= ${d.significance.target.p_holm.toFixed(3)}`}`} />
        <Stat label="Небажані емоції" value={`${pct(off.avoid_share)} → ${pct(on.avoid_share)}`} />
        <Stat label="NDCG@10" value={`${f3(off["ndcg@10"])} → ${f3(on["ndcg@10"])}`} hint="відносно історичних оцінок" />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <div className="card p-6">
          <div className="eyebrow mb-3">Частка фільмів з цільовою емоцією за намірами</div>
          <div className="h-[320px]">
            <ResponsiveContainer>
              <BarChart data={rows} layout="vertical" barGap={1} margin={{ left: 10 }}>
                <CartesianGrid horizontal={false} stroke={C.ink800} />
                <XAxis type="number" {...axis} tickFormatter={(v) => pct(v)} />
                <YAxis type="category" dataKey="name" {...axis} width={160} />
                <Tooltip {...chartTooltip} formatter={(v: number) => pct(v, 1)} />
                <Legend formatter={(v) => <span style={{ color: C.fog400 }}>{v}</span>} wrapperStyle={{ fontSize: 12 }} />
                <Bar name="без контексту" dataKey="without" fill={C.ink400} radius={[0, 3, 3, 0]} />
                <Bar name="з контекстом" dataKey="with" fill={C.gold400} radius={[0, 3, 3, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card p-6 text-sm leading-relaxed text-fog-300">
          <div className="eyebrow mb-3">Висновки</div>
          <ul className="space-y-3">
            <li>Контекст працює в потрібний бік: цільових емоцій у підбірці більшає, а небажані майже зникають.</li>
            <li>Ціна — нижчий NDCG@10. Він вимірює збіг з усією історією оцінок, а не з настроєм вечора, тому падіння очікуване: підбірка свідомо відходить від «середнього» смаку.</li>
            {flat.length > 0 && <li>Виняток — {flat.map((r) => `«${r.name}»`).join(", ")}: приросту немає, бо таких фільмів багато і без контексту.</li>}
            <li>γ обрано експертно як компроміс; у пісочниці нижче його можна змінити й побачити ефект.</li>
          </ul>
        </div>
      </div>
    </Block>
  );
}

export function ContextClassifier({ e, ctxName }: { e: Evaluation; ctxName: (c: string) => string }) {
  const d = e.e7_context_classifier;
  const [model, setModel] = useState<"ensemble" | "tfidf">("ensemble");
  const m = d[model];
  const max = Math.max(...m.confusion.flat());
  return (
    <Block
      id="e7"
      eyebrow="Експеримент 7"
      title="Розпізнавання настрою з тексту"
      note={<>Користувач може описати бажаний вечір своїми словами («щось легке після важкого дня»). Класифікатор — ансамбль TF-IDF символьних n-грам із softmax-регресією та SBERT-центроїдів; додатково враховуються згадані жанри. Стратифікована 5-кратна крос-валідація на {m.n_samples} фразах (українська та англійська).</>}
    >
      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        <div className="space-y-4">
          {(["tfidf", "ensemble"] as const).map((k) => (
            <button key={k} onClick={() => setModel(k)} className={clsx("card w-full p-5 text-left transition-colors", model === k ? "border-gold-500/50" : "hover:border-ink-600")}>
              <div className="text-sm text-fog-400">{k === "tfidf" ? "Лише TF-IDF + softmax" : "Ансамбль TF-IDF + SBERT"}</div>
              <div className="font-display mt-1 text-3xl">{pct(d[k].accuracy_mean, 1)}</div>
              <div className="text-xs text-fog-500">точність ± {pct(d[k].accuracy_std, 1)} · випадкове вгадування 12.5%</div>
            </button>
          ))}
        </div>
        <div className="card overflow-x-auto p-5">
          <div className="eyebrow mb-3">Матриця помилок (рядки — істинний клас)</div>
          <div className="grid min-w-[520px] gap-1" style={{ gridTemplateColumns: `120px repeat(${m.classes.length}, 1fr)` }}>
            <span />
            {m.classes.map((c: string) => <span key={c} className="truncate text-center text-[10px] text-fog-500" title={ctxName(c)}>{ctxName(c).slice(0, 6)}</span>)}
            {m.confusion.map((row: number[], i: number) => (
              <Fragment key={i}>
                <span className="truncate self-center text-xs text-fog-400">{ctxName(m.classes[i])}</span>
                {row.map((v, j) => (
                  <div key={j} className="flex aspect-square items-center justify-center rounded text-[11px] tabular-nums"
                    style={{ background: v ? (i === j ? alpha(C.gold400, 0.15 + 0.85 * v / max) : alpha(C.rose, 0.15 + 0.85 * v / max)) : C.ink800, color: v / max > 0.5 ? C.ink950 : C.fog400 }}>
                    {v || ""}
                  </div>
                ))}
              </Fragment>
            ))}
          </div>
        </div>
      </div>
    </Block>
  );
}
