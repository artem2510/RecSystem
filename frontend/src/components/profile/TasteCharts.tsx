import { Fragment } from "react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, PolarAngleAxis, PolarGrid, Radar, RadarChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { Analytics } from "../../api/types";
import { count, DAYS, FACTORS, pct, plural } from "../../lib/format";
import { alpha, C } from "../../lib/palette";
import { axis, chartTooltip, ContextIcon, Meter, SectionHeader } from "../ui";

export function PersonaCard({ d }: { d: Analytics }) {
  const p = d.persona;
  return (
    <div className="card relative overflow-hidden p-6 sm:p-8">
      <div className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-gold-500/10 blur-3xl" />
      <div className="eyebrow">Кіно-персона</div>
      {p ? (
        <>
          <div className="h-display mt-3 text-4xl text-gold-300">{p.name}</div>
          <p className="mt-3 max-w-md text-fog-300">{p.description}</p>
          <p className="mt-2 text-xs text-fog-500">
            Сегмент охоплює {pct(p.share)} глядачів спільноти · типові жанри: {p.top_genres.join(", ").toLowerCase()}
          </p>
          <div className="mt-6 space-y-2">
            {p.distribution?.map((x) => (
              <div key={x.id} className="grid grid-cols-[150px_1fr_40px] items-center gap-3 text-xs">
                <span className={x.id === p.id ? "text-fog-100" : "text-fog-500"}>{x.name}</span>
                <Meter value={x.p} color={x.id === p.id ? C.gold400 : C.ink600} />
                <span className="text-right tabular-nums text-fog-500">{pct(x.p)}</span>
              </div>
            ))}
          </div>
          <p className="mt-4 text-[11px] text-fog-500">Сегментація k-means за емоційним відбитком і жанровим розподілом 610 глядачів MovieLens.</p>
        </>
      ) : (
        <p className="mt-3 text-fog-400">Оцініть щонайменше 3 фільми, щоб визначити вашу кіно-персону.</p>
      )}
    </div>
  );
}

export function EmotionRadar({ d }: { d: Analytics }) {
  return (
    <div className="card p-6">
      <SectionHeader eyebrow="Емоційний відбиток" title="Які емоції ви шукаєте в кіно" className="mb-2" />
      <div className="h-[320px]">
        <ResponsiveContainer>
          <RadarChart data={d.emotions} outerRadius="72%">
            <PolarGrid stroke={C.ink700} />
            <PolarAngleAxis dataKey="name" tick={{ fill: C.fog400, fontSize: 11 }} />
            <Radar name="Каталог у середньому" dataKey="catalog" stroke={C.fog500} fill={C.fog500} fillOpacity={0.12} />
            <Radar name="Ваші вподобання" dataKey="user" stroke={C.gold400} fill={C.gold400} fillOpacity={0.28} />
            <Legend wrapperStyle={{ fontSize: 12, color: C.fog400 }} />
            <Tooltip {...chartTooltip} formatter={(v: number) => v.toFixed(2)} />
          </RadarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function GenreAffinity({ d }: { d: Analytics }) {
  const top = d.genres.slice(0, 10);
  return (
    <div className="card p-6">
      <SectionHeader eyebrow="Жанрова схильність" title="Що вам подобається найбільше" className="mb-5" />
      <div className="space-y-3">
        {top.map((g) => (
          <div key={g.id} className="grid grid-cols-[120px_1fr_86px] items-center gap-3 text-sm">
            <span className="truncate text-fog-300">{g.name}{g.explicit && <span className="ml-1 text-gold-400" title="Обрано в профілі">•</span>}</span>
            <Meter value={g.affinity} color={g.affinity > 0.6 ? C.gold400 : g.affinity < 0.45 ? C.ink400 : C.fog400} />
            <span className="text-right text-xs tabular-nums text-fog-500">
              {g.count > 0 ? `${g.count} · ${g.avg_rating?.toFixed(1)}★` : "—"}
            </span>
          </div>
        ))}
      </div>
      <p className="mt-5 text-[11px] leading-relaxed text-fog-500">
        a<sub>g</sub> = ½ + ½·tanh(Σ(r − r̄)/(n<sub>g</sub> + m) + w<sub>g</sub>): згладжене відхилення ваших оцінок від власного середнього плюс явний вибір у профілі.
      </p>
    </div>
  );
}

export function RatingStyle({ d }: { d: Analytics }) {
  const s = d.rating_style;
  const total = s.histogram_user.reduce((x, y) => x + y, 0) || 1;
  const data = s.histogram_user.map((c, i) => ({ r: ((i + 1) / 2).toString(), you: c / total, community: s.histogram_community[i] }));
  return (
    <div className="card p-6">
      <SectionHeader eyebrow="Стиль оцінювання" title="Як ви ставите оцінки" className="mb-3" />
      <div className="mb-4 flex flex-wrap gap-x-6 gap-y-1 text-sm text-fog-400">
        {s.mean !== null && <span>Середня <span className="text-fog-100">{s.mean}★</span></span>}
        {s.std !== null && <span>Розкид <span className="text-fog-100">±{s.std}</span></span>}
        {s.strictness !== null && <span>z-оцінка щедрості <span className="text-fog-100">{s.strictness > 0 ? "+" : ""}{s.strictness}</span></span>}
      </div>
      <div className="h-[220px]">
        <ResponsiveContainer>
          <BarChart data={data} barGap={2}>
            <CartesianGrid vertical={false} stroke={C.ink800} />
            <XAxis dataKey="r" {...axis} />
            <YAxis {...axis} tickFormatter={(v) => pct(v)} width={40} />
            <Tooltip {...chartTooltip} formatter={(v: number) => pct(v, 1)} labelFormatter={(l) => `${l}★`} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            <Bar name="Ви" dataKey="you" fill={C.gold400} radius={[3, 3, 0, 0]} />
            <Bar name="Спільнота" dataKey="community" fill={C.ink500} radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function Diversity({ d }: { d: Analytics }) {
  const v = d.diversity;
  const rows = [
    { label: "Широта смаку", value: v.genre_entropy, hint: "нормована ентропія Шеннона жанрового розподілу", left: "вузький", right: "всеїдний" },
    { label: "Мейнстрімність", value: v.mainstreamness, hint: "середній перцентиль популярності оцінених фільмів", left: "нішеве кіно", right: "хіти" },
    { label: "Новизна", value: v.novelty_bits ? Math.min(v.novelty_bits / 8, 1) : 0, hint: `${v.novelty_bits ?? "—"} біт self-information (−log₂ p)`, left: "відоме", right: "рідкісне" },
  ];
  return (
    <div className="card p-6">
      <SectionHeader eyebrow="Поведінкові метрики" title="Дослідник чи консерватор?" className="mb-6" />
      <div className="space-y-7">
        {rows.map((r) => (
          <div key={r.label}>
            <div className="flex items-baseline justify-between">
              <span className="text-sm text-fog-100">{r.label}</span>
              <span className="font-display text-xl tabular-nums">{Math.round(r.value * 100)}</span>
            </div>
            <div className="relative mt-2.5 h-1.5 rounded-full bg-gradient-to-r from-ink-700 via-ink-600 to-gold-500/70">
              <div className="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink-950 bg-gold-300" style={{ left: `${r.value * 100}%` }} />
            </div>
            <div className="mt-2 flex justify-between text-[11px] text-fog-500"><span>{r.left}</span><span>{r.right}</span></div>
            <div className="mt-1 text-[11px] text-fog-500">{r.hint}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function WeightsCurve({ d }: { d: Analytics }) {
  const data = d.model.weights_curve.map((w) => ({ n: w.n, content: w.alpha, collaborative: w.beta, emotion: w.gamma, quality: w.delta }));
  return (
    <div className="card p-6">
      <SectionHeader eyebrow="Адаптивна модель" title="Як змінюються ваги з вашою історією" className="mb-2" />
      <p className="mb-4 text-sm text-fog-400">
        Зараз у вас {d.model.n_ratings} {plural(d.model.n_ratings, "оцінка", "оцінки", "оцінок")}: колаборативна складова отримує{" "}
        <span className="text-gold-300">{pct(d.model.weights_now.beta)}</span> впливу, пріор якості —{" "}
        <span className="text-fog-100">{pct(d.model.weights_now.delta)}</span>.
      </p>
      <div className="h-[240px]">
        <ResponsiveContainer>
          <AreaChart data={data} stackOffset="expand">
            <CartesianGrid vertical={false} stroke={C.ink800} />
            <XAxis dataKey="n" {...axis} label={{ value: "кількість оцінок n", position: "insideBottom", offset: -2, fill: C.fog500, fontSize: 11 }} height={36} />
            <YAxis {...axis} tickFormatter={(v) => pct(v)} width={40} />
            <Tooltip {...chartTooltip} formatter={(v: number, name: string) => [pct(v), FACTORS[name as keyof typeof FACTORS].short]} labelFormatter={(l) => `n = ${l}`} />
            {(["quality", "content", "collaborative", "emotion"] as const).map((f) => (
              <Area key={f} type="monotone" dataKey={f} stackId="1" stroke={FACTORS[f].color} fill={FACTORS[f].color} fillOpacity={0.55} />
            ))}
            <ReferenceLine x={nearest(data.map((x) => x.n), d.model.n_ratings)} stroke={C.fog100} strokeDasharray="4 4" label={{ value: "ви", fill: C.fog100, fontSize: 11, position: "top" }} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

const nearest = (xs: number[], x: number) => xs.reduce((a, b) => (Math.abs(b - x) < Math.abs(a - x) ? b : a), xs[0]);

export function ContextUsage({ d }: { d: Analytics }) {
  const max = Math.max(1, ...d.contexts.usage.map((u) => u.count));
  const p = d.contexts.prediction;
  return (
    <div className="card p-6">
      <SectionHeader eyebrow="Емоційні наміри" title="Ваші настрої перегляду" className="mb-5" />
      <div className="mb-5 rounded-xl bg-ink-800 p-4 text-sm">
        <div className="eyebrow mb-1">Прогноз наміру зараз</div>
        <div className="flex items-center gap-2">
          <ContextIcon code={p.code} className="h-4 w-4 text-gold-400" />
          <span className="text-fog-100">{p.name}</span>
          <span className="text-fog-500">· P = {p.probability.toFixed(2)}</span>
        </div>
        <div className="mt-1 text-[11px] text-fog-500">Наївна байєсівська оцінка P(c | день тижня, час доби) зі згладжуванням Лапласа</div>
      </div>
      <div className="space-y-2.5">
        {d.contexts.usage.sort((x, y) => y.count - x.count).map((u) => (
          <div key={u.code} className="grid grid-cols-[22px_1fr_1fr_28px] items-center gap-2 text-xs">
            <ContextIcon code={u.code} className="h-3.5 w-3.5 text-fog-500" />
            <span className="text-fog-300">{u.name}</span>
            <Meter value={u.count / max} color={C.blue} />
            <span className="text-right tabular-nums text-fog-500">{u.count}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ActivityHeatmap({ d }: { d: Analytics }) {
  const m = d.activity.matrix;
  const max = Math.max(1, ...m.flat());
  return (
    <div className="card p-6">
      <SectionHeader eyebrow="Активність" title="Коли ви дивитесь кіно" className="mb-5" />
      <div className="overflow-x-auto">
        <div className="min-w-[640px]">
          <div className="grid grid-cols-[32px_repeat(24,1fr)] gap-1">
            <span />
            {Array.from({ length: 24 }).map((_, h) => (
              <span key={h} className="text-center text-[10px] text-fog-500">{h % 3 === 0 ? h : ""}</span>
            ))}
            {m.map((row, day) => (
              <Fragment key={day}>
                <span className="self-center text-[11px] text-fog-500">{DAYS[day]}</span>
                {row.map((c, h) => (
                  <div
                    key={`${day}-${h}`}
                    title={`${DAYS[day]}, ${h}:00 — ${count(c, "подія", "події", "подій")}`}
                    className="aspect-square rounded-[3px]"
                    style={{ background: c ? alpha(C.gold400, 0.12 + 0.88 * (c / max)) : C.ink800 }}
                  />
                ))}
              </Fragment>
            ))}
          </div>
        </div>
      </div>
      <div className="mt-6 h-20">
        <ResponsiveContainer>
          <AreaChart data={d.activity.daily}>
            <Tooltip {...chartTooltip} formatter={(v: number) => [v, "подій"]} />
            <XAxis dataKey="date" hide />
            <Area type="monotone" dataKey="count" stroke={C.gold400} fill={C.gold400} fillOpacity={0.15} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <div className="text-[11px] text-fog-500">Подій за останні 60 днів (оцінки, перегляди карток, вибір настрою, переходи з рекомендацій)</div>
    </div>
  );
}
